"""P2P: bir filmni bir paytda ko'rayotganlar tayyor bo'laklarni bir-biriga uzatadi (WebRTC), serverdan kamroq trafik chiqadi.

Server uch ishni qiladi: tomoshabinlarni tanishtiradi (meet), bo'laklarning nazorat yig'indisini beradi (sums) va tomoshabinga
o'zining tashqi manzilini aytadi (STUN). Videoning o'zi bu yerdan o'tmaydi. Yig'indi shart: usiz birov boshqalarga boshqa video tiqishtirishi mumkin edi.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import socket
import sqlite3
import struct
import threading
import time

import cluster
import common as c

SUMS = os.path.join(c.DATA, "sums")
BOOK = os.path.join(c.DATA, "p2p.db")
STUN = int(os.environ.get("TASMA_STUN_PORT", "3478"))
FRESH = 60                                         # shuncha soniya so'ramagan tomoshabin ketgan hisoblanadi
HOLD = 6                                           # tanishtirilgan odam chaqiruv xatini shuncha soniyada yuborib ulguradi (odatda 1-3 soniya)
SOON = 3                                           # xatini bundan tezroq o'qiydigan odamga yangi chaqiruv ulgurmaydi
HEX = re.compile(r"[0-9a-f]{16}")
CROWD_MAX, MAIL_MAX = 20000, 20000                         # daftar cheksiz o'smasin: undan ko'pi bo'lsa, yangilari faqat serverdan oladi
TOP = 10 ** 11                                             # bo'lak raqami: filmda 0 dan, efirda vaqtdan olinadi (~10^9)
LEVEL = re.compile(r"v\d{1,4}|a\d{1,3}")                 # tasvir sifatlari va alohida ovoz yo'laklari
_made = set()


# ---- bo'laklarning nazorat yig'indisi ------------------------------------------

def mark(row):
    """Videoning shu holati: qayta tayyorlansa yoki sifat qo'shilsa, o'zgaradi."""
    return "%d-%s" % (row["version"], cluster.rev(row))


def sums_path(row):
    return os.path.join(SUMS, "%s.%s.2.json" % (row["id"], mark(row)))      # .2: ovoz yo'laklari ham bor (1.33.0)


def count(folder):
    """{sifat: yig'indilar}. Bo'lak raqami = o'rni, har biri 16 bayt. Raqamlari uzluksiz bo'lmagan sifat olinmaydi."""
    out = {}
    for level in sorted(x for x in os.listdir(folder) if LEVEL.fullmatch(x)):
        names = sorted(x for x in os.listdir(os.path.join(folder, level)) if re.fullmatch(r"\d{5}\.(ts|m4s)", x))
        if not names or [int(x[:5]) for x in names] != list(range(len(names))):
            continue
        all_ = b""
        for x in names:
            with open(os.path.join(folder, level, x), "rb") as f:
                all_ += hashlib.file_digest(f, "sha256").digest()[:16] if hasattr(hashlib, "file_digest") else hashlib.sha256(f.read()).digest()[:16]
        out[level] = base64.b64encode(all_).decode()
    return out


def wanted(con):
    return con.execute("SELECT * FROM videos WHERE status='ready' AND version>0 AND partial<>1 AND id NOT LIKE 'selftest%'").fetchall()


def prepare(con):
    """Bo'sh paytda bitta videoning yig'indisini hisoblaydi. Hisoblangan fayl panelda qoladi: video keyin node'larga ko'chsa ham kerak bo'ladi."""
    if not c.get_settings(con)["p2p"]["on"]:
        return False
    os.makedirs(SUMS, exist_ok=True)
    have, need = set(os.listdir(SUMS)), {os.path.basename(sums_path(r)): r for r in wanted(con)}
    for name in have - set(need):
        os.remove(os.path.join(SUMS, name))
    for name, r in need.items():
        folder = os.path.join(c.HLS, r["id"])
        if name in have or not r["local"] or not os.path.isdir(folder):
            continue
        try:
            found = count(folder)
        except FileNotFoundError:                  # shu payt o'chirildi yoki almashtirildi
            continue
        c.write_text(os.path.join(SUMS, name), json.dumps(found))
        return True
    return False


def able(row):
    """Shu videoda almashish mumkinmi: yig'indisi hisoblangan va bo'sh emas ({} – raqamlari uzilgan, bo'laklarini tekshirib bo'lmaydi)."""
    try:
        return os.path.getsize(sums_path(row)) > 2
    except OSError:
        return False


def ready(con):
    """(tayyor, jami). Fayllari faqat node'da turgan videoni panel hisoblay olmaydi, u jamiga kirmaydi."""
    rows = wanted(con)
    done = sum(able(r) for r in rows)
    return done, done + sum(bool(r["local"]) and not os.path.exists(sums_path(r)) for r in rows)


def sums(row, level):
    try:
        with open(sums_path(row), encoding="utf-8") as f:
            return json.load(f).get(level)
    except (OSError, ValueError):
        return None


# ---- tanishtirish ----------------------------------------------------------------

def book():
    """Tanishtirish daftari alohida faylda: asosiy bazaga tegmaydi, yo'qolsa ham hech narsa bo'lmaydi."""
    con = sqlite3.connect(BOOK, timeout=5, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA synchronous=OFF")
    con.execute("PRAGMA secure_delete=ON")         # xatlarda tomoshabinlarning IP manzili bor: o'chirilgach faylda izi qolmaydi
    if BOOK not in _made or not con.execute("SELECT 1 FROM sqlite_master WHERE name='shared'").fetchone():
        # Yangi faylni bir vaqtda bir necha ishchi ochsa, WAL ga o'tish ulardan biriga "database is locked" beradi: qisqa tanaffus bilan qayta urinadi
        for k in range(30):
            try:
                if con.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
                    con.execute("PRAGMA journal_mode=WAL")
                break
            except sqlite3.OperationalError as e:
                if "locked" not in str(e) or k == 29:
                    raise
                time.sleep(0.02 * (k + 1))
        con.executescript("""
            CREATE TABLE IF NOT EXISTS peers(id TEXT PRIMARY KEY, secret TEXT, room TEXT, level TEXT, seen REAL, first INT, last INT, free INT, links INT);
            CREATE INDEX IF NOT EXISTS peers_room ON peers(room, level);
            CREATE TABLE IF NOT EXISTS mail(n INTEGER PRIMARY KEY, target TEXT, source TEXT, body TEXT, at REAL);
            CREATE INDEX IF NOT EXISTS mail_target ON mail(target);
            CREATE TABLE IF NOT EXISTS calls(target TEXT, source TEXT, at REAL, PRIMARY KEY(target, source)) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS shared(minute INT PRIMARY KEY, peers INT, servers INT);""")
        _made.add(BOOK)
    return con


def whole(x, top):
    return max(0, min(top, int(x))) if isinstance(x, (int, float)) and x == x else 0


def meet(room, d, now=None):
    """Tomoshabinning navbatdagi so'rovi: xatlarini tashlaydi, o'ziga kelganini oladi va kerakli bo'laklari bor odamlarni biladi.

    id – tasodifiy, har ochilishda yangi; secret – xatlarni faqat egasi olishi uchun. at – kerakli bo'lak raqami, first..last – unda bor bo'laklar,
    free – yana nechta odamga uzata oladi (telefonda 0). None – so'rov yaroqsiz.
    """
    now = now or time.time()
    me, secret, level = str(d.get("id")), str(d.get("secret")), str(d.get("level"))
    if not HEX.fullmatch(me) or not re.fullmatch(r"[0-9a-f]{32}", secret) or not LEVEL.fullmatch(level):
        return None
    known = {str(x) for x in d["known"][:40]} if isinstance(d.get("known"), list) else set()
    con = book()
    try:
        con.execute("BEGIN IMMEDIATE")
        old = con.execute("SELECT secret FROM peers WHERE id=?", (me,)).fetchone()
        if old and not secrets.compare_digest(old["secret"], secret):
            con.execute("ROLLBACK")
            return None
        if d.get("bye"):                               # yuborgan xatlari ham o'chadi: endi unga javob beradigan odam yo'q, joy esa bekorga band bo'lardi
            con.execute("DELETE FROM peers WHERE id=?", (me,))
            con.execute("DELETE FROM mail WHERE target=? OR source=?", (me, me))
            con.execute("DELETE FROM calls WHERE target=? OR source=?", (me, me))
        elif not old and con.execute("SELECT COUNT(*) FROM peers WHERE seen>?", (now - FRESH,)).fetchone()[0] >= CROWD_MAX:
            con.execute("ROLLBACK")
            return {"mail": [], "peers": [], "next": 50, "wait": 50}
        else:
            con.execute("INSERT INTO peers VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET room=excluded.room, level=excluded.level, seen=excluded.seen, "
                        "first=excluded.first, last=excluded.last, free=excluded.free, links=excluded.links",
                        (me, secret, room, level, now, whole(d.get("first"), TOP), whole(d.get("last"), TOP), whole(d.get("free"), 8), whole(d.get("links"), 20)))
        for x in d["send"][:8] if isinstance(d.get("send"), list) and not d.get("bye") else []:
            to, text = (str(x[0]), str(x[1])) if isinstance(x, list) and len(x) == 2 else ("", "")
            if len(text) <= 12000 and con.execute("SELECT 1 FROM peers WHERE id=? AND room=? AND seen>?", (to, room, now - FRESH)).fetchone() \
                    and con.execute("SELECT COUNT(*) FROM mail WHERE target=?", (to,)).fetchone()[0] < 20 \
                    and con.execute("SELECT COUNT(*) FROM mail").fetchone()[0] < MAIL_MAX:
                con.execute("INSERT INTO mail(target,source,body,at) VALUES(?,?,?,?)", (to, me, text, now))
        got, plain = whole(d.get("peers"), 1 << 30), whole(d.get("servers"), 1 << 30)
        if got or plain:
            con.execute("INSERT INTO shared VALUES(?,?,?) ON CONFLICT(minute) DO UPDATE SET peers=peers+excluded.peers, servers=servers+excluded.servers", (int(now // 60), got, plain))
        mail = con.execute("SELECT n, source, body FROM mail WHERE target=? AND at>? ORDER BY n", (me, now - FRESH)).fetchall()
        con.execute("DELETE FROM mail WHERE target=? OR at<?", (me, now - FRESH))
        # Hisobotdagi bo'sh joylar soni u hali bilmagan chaqiruvlarni hisobga olmaydi: biri shu javobda ketyapti, boshqasining xati hali yo'lda
        asks = {m["source"] for m in mail if m["body"].startswith('{"o"')}
        way = {r["source"] for r in con.execute("SELECT source FROM calls WHERE target=? AND at>?", (me, now - HOLD))}
        coming, free = len((asks | way) - known), whole(d.get("free"), 8)
        con.execute("UPDATE peers SET free=MAX(0, free-?) WHERE id=?", (coming, me))
        con.execute("DELETE FROM calls WHERE target=? AND at<=?", (me, now - HOLD))
        con.executemany("DELETE FROM calls WHERE target=? AND source=?", [(me, x) for x in asks | (way & known)])      # keyingi hisobotida ularni o'zi sanaydi
        if secrets.randbelow(50) == 0:
            con.execute("DELETE FROM peers WHERE seen<?", (now - 3 * FRESH,))
            con.execute("DELETE FROM calls WHERE at<?", (now - FRESH,))
            con.execute("DELETE FROM shared WHERE minute<?", (int(now // 60) - 1500,))
        # Ming kishida ham soniyasiga 20-30 so'rovdan oshmasin: odam ko'paygan sari har biri siyrakroq murojaat qiladi
        step = max(10, min(50, con.execute("SELECT COUNT(*) FROM peers WHERE seen>?", (now - FRESH,)).fetchone()[0] // 20))
        # Avval hozir kerak bo'lgan bo'lagi borlar. Filmning deyarli shu joyidagilar ham bo'ladi: ma'lumot eskirgan, u orada oldinga o'tgan bo'lishi mumkin.
        # Orqaroqdagisi esa bo'laklarni bizdan oladi, shuning uchun o'zi uzatmaydigan telefonga taklif qilinmaydi
        got, wait, want, at = [], 0, whole(d.get("want"), 4), whole(d.get("at"), TOP)
        if free:                                       # o'ziga kelayotganlar joyini to'ldirsa, baribir hech kimni chaqira olmaydi: birovning joyi bekorga band bo'lmasin
            want = min(want, max(0, free - coming))
        if want and not d.get("bye"):
            near = 2 if free else 1
            rows = con.execute("SELECT id, seen FROM peers WHERE room=? AND level=? AND id<>? AND seen>? AND free>0 AND first<=? AND last>=? AND last>0 "
                               "ORDER BY last<?, seen<?, seen LIMIT 48", (room, level, me, now - max(FRESH / 2, step + 15), at + 3, at - near, at, now - step + SOON)).fetchall()
            # Tartibi: xatini tezroq oladigani birinchi. Hozir o'qiyotgani esa oxirida: chaqiruv unga ulgurmaydi va butun bir davr kutib qoladi
            got = [r for r in rows if r["id"] not in known][:want]
            # Joyi band qilinadi: aks holda bir odamni yuzlab kishi birdan chaqirardi, u esa sakkiztasiga javob bera oladi.
            # Kim uchun bandligi ham yoziladi: uning navbatdagi hisoboti xat yetib bormasdan kelsa, joy yana bo'sh ko'rinib qolmasin
            for r in got:
                again = con.execute("DELETE FROM calls WHERE target=? AND source=?", (r["id"], me)).rowcount
                con.execute("INSERT INTO calls VALUES(?,?,?)", (r["id"], me, now))
                con.execute("UPDATE peers SET free=MAX(0, free-?) WHERE id=?", (0 if again else 1, r["id"]))
            con.execute("UPDATE peers SET free=MAX(0, free-?) WHERE id=?", (len(got), me))      # o'zi chaqirganlari ham joy oladi
            left = [r["seen"] + step - now for r in got]
            wait = max((x if x >= SOON else step for x in left), default=0) + 2      # shungacha ular xatni o'qib, javob yozib bo'ladi
        con.execute("COMMIT")                          # tanlash va band qilish bitta amalda: bir lahzada kelgan ikki so'rov bitta joyni olib qo'ymasin
        return {"mail": [[m["source"], m["body"]] for m in mail], "peers": [r["id"] for r in got], "next": step, "wait": round(max(2, min(step + 2, wait)))}
    finally:
        con.close()


def state(now=None):
    """Panel uchun: hozir nechta odam qatnashyapti va oxirgi 10 daqiqada videoning qancha qismi tomoshabinlardan keldi."""
    now = now or time.time()
    con = book()
    try:
        n = con.execute("SELECT COUNT(*) a, COALESCE(SUM(links>0),0) b FROM peers WHERE seen>?", (now - FRESH,)).fetchone()
        s = con.execute("SELECT COALESCE(SUM(peers),0) p, COALESCE(SUM(servers),0) s FROM shared WHERE minute>?", (int(now // 60) - 10,)).fetchone()
        day = con.execute("SELECT COALESCE(SUM(peers),0) p, COALESCE(SUM(servers),0) s FROM shared WHERE minute>?", (int(now // 60) - 1440,)).fetchone()
        part = lambda r: round(100 * r["p"] / (r["p"] + r["s"])) if r["p"] + r["s"] else 0
        return {"people": n["a"], "linked": n["b"], "share": part(s), "saved": day["p"], "day": part(day)}
    finally:
        con.close()


def tidy(now=None):
    """Bir daqiqada olinmagan xatlar va ketganlar o'chiriladi. meet() ham shunday qiladi, lekin oxirgi tomoshabin ketgach uni hech kim chaqirmaydi."""
    if not os.path.exists(BOOK):
        return
    now, con = now or time.time(), book()
    try:
        con.execute("DELETE FROM calls WHERE at<?", (now - FRESH,))
        if con.execute("DELETE FROM mail WHERE at<?", (now - FRESH,)).rowcount + con.execute("DELETE FROM peers WHERE seen<?", (now - 3 * FRESH,)).rowcount:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.OperationalError:               # shu lahzada band: keyingi safar o'chadi
        pass
    finally:
        con.close()


def helpers(con, server, own):
    """Tomoshabinga tashqi manzilini aytadigan serverlar: video kelayotgan node, u panel serveri bo'lsa, ishlab turgan boshqa node, keyin panelning o'zi.

    Node birinchi: tomoshabin unga to'g'ridan-to'g'ri ulanadi. Panel domeni esa proksi ortida bo'lishi mumkin, UDP undan o'tmaydi.
    """
    near = server or next((n for n in con.execute("SELECT * FROM nodes WHERE state='active' ORDER BY RANDOM()").fetchall() if cluster.online(n)), None)
    host = near["url"].split("//")[-1].split("/")[0].split(":")[0] if near else ""
    return ["stun:%s:%d" % (h, STUN) for h in dict.fromkeys([host, own]) if h]


# ---- STUN (RFC 8489): "tashqaridan qaraganda manziling mana bu" ------------------------

COOKIE = 0x2112A442


def answer(data, addr):
    """Bitta so'rovga javob. Boshqa har qanday paketga javob berilmaydi."""
    if len(data) < 20 or len(data) > 548:
        return None
    kind, size, cookie = struct.unpack("!HHI", data[:8])
    if kind != 0x0001 or cookie != COOKIE or size != len(data) - 20:
        return None
    ip = socket.inet_aton(addr[0])
    body = struct.pack("!HHBBH", 0x0020, 8, 0, 1, addr[1] ^ (COOKIE >> 16)) + bytes(a ^ b for a, b in zip(ip, struct.pack("!I", COOKIE)))
    return struct.pack("!HHI", 0x0101, len(body), COOKIE) + data[8:20] + body


wanted_here = threading.Event()                    # node'da: panel P2P yoqilganini aytgan


def listener(stop, node=False):
    """Alohida oqim (panelda tasma-stats, node'da tasma-node ichida): port faqat P2P yoqilgan paytda ochiq turadi."""
    con = None if node else c.db()
    on = wanted_here.is_set if node else lambda: (tidy(), c.get_settings(con)["p2p"]["on"])[1]      # yoqiq bo'lsa ham, o'chirilgandan keyin ham
    while not stop.wait(5):
        if on():
            listen(stop, STUN, on)
            stop.wait(25)                          # port band bo'lsa, tez-tez urinavermaydi


def listen(stop, port, on=lambda: True):
    """Port band bo'lsa, P2P faqat bir tarmoqdagilar orasida ishlaydi, boshqa hech narsaga ta'siri yo'q."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("0.0.0.0", port))
    except OSError as e:
        print("STUN port %d is not available: %s" % (port, e), flush=True)
        return sock.close()
    sock.settimeout(1)
    asked = time.time()
    while not stop.is_set():
        if time.time() - asked > 10:
            asked = time.time()
            if not on():
                break
        try:
            data, addr = sock.recvfrom(1024)
            reply = answer(data, addr)
            if reply:
                sock.sendto(reply, addr)
        except socket.timeout:
            continue
        except OSError:
            time.sleep(0.1)
    sock.close()
