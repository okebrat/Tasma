"""Serverlar bir-birining tezligini tekshiradi.

Bo'lak tomoshabinga sekin borsa, sabab uning internetidami yoki serverda, bir tomondan qarab bilib bo'lmaydi. Shuning uchun
gumon bo'lganda boshqa server shu serverdan bir-ikki soniya haqiqiy bo'laklarni olib ko'radi: tez kelsa, server joyida.
Doimiy test emas: gumon bo'lmasa, haftada bir marta, server bo'sh paytida o'lchanadi, xolos.

Node'larni panel serveri tekshiradi, panel serverini esa node'lardan biri: topshiriq unga navbatdagi muloqotda beriladi.
Xulosa checks jadvalida turadi, undan cluster.seen foydalanadi.
"""
import http.client
import json
import random
import re
import secrets
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit

import cluster
import common as c

WHO = "nsinov"           # havoladagi belgi: bu trafik statistikaga qo'shilmaydi
STREAMS = 8
RAMP = 0.4               # ulanish tezlashib olgunicha o'tgan vaqt hisobga olinmaydi
TOP = 400e6              # bitta o'lchovda bundan ko'p bayt olinmaydi
LEAST = 30e6             # boshqa server shuncha bit/s ham ola olmasa, tomoshabinga joy qolmagan
WEEK = 7 * 86400
AGAIN = 30               # qiynalayotgan server shuncha soniyada qayta tekshiriladi
HOLD, HOLD_MAX = 900, 6 * 3600      # tiklangan server chegarasi shuncha soniya eslab turiladi


# ---- o'lchash ---------------------------------------------------------------------

class Network:
    """Serverning tashqi tarmoq kartasi: jami chiqish va kirish tezligi."""

    def __init__(self):
        self.last = None

    @staticmethod
    def card():
        try:
            with open("/proc/net/route") as f:
                for line in f.readlines()[1:]:
                    p = line.split()
                    if p[1] == "00000000":
                        return p[0]
        except OSError:
            pass
        return None

    def read(self):
        name = self.card()
        try:
            with open("/proc/net/dev") as f:
                for line in f:
                    head, _, rest = line.partition(":")
                    if name and head.strip() == name:
                        v = rest.split()
                        return time.time(), int(v[8]), int(v[0])
        except (OSError, IndexError, ValueError):
            pass
        return None

    def speed(self):
        new, old = self.read(), self.last
        self.last = new or old
        if not new or not old or new[0] <= old[0]:
            return None, None
        dt = new[0] - old[0]
        return max(0, int((new[1] - old[1]) * 8 / dt)), max(0, int((new[2] - old[2]) * 8 / dt))


def receiving():
    """Shu serverning o'zi hozir qancha tezlikda fayl qabul qilyapti (bit/s)."""
    net = Network()
    time.sleep(1)                                              # o'lchovning oxirgi baytlari kelib bo'lsin
    net.speed()
    time.sleep(1)
    return net.speed()[1] or 0


def _connect(u, timeout):
    if u.scheme == "https":
        return http.client.HTTPSConnection(u.netloc, timeout=timeout, context=ssl.create_default_context())
    return http.client.HTTPConnection(u.netloc, timeout=timeout)


def segments(base):
    """O'lchash uchun bo'laklar: eng yirik uchdan biri."""
    u = urlsplit(base)
    conn = _connect(u, 10)
    try:
        conn.request("GET", u.path + "/files.json", headers={"User-Agent": "tasma-node"})
        r = conn.getresponse()
        text = r.read()
        if r.status != 200:
            raise c.Broken("Fayllar ro'yxati: server %d qaytardi" % r.status)
    finally:
        conn.close()
    files = sorted(((s, n) for n, s in json.loads(text).items() if re.fullmatch(r"[vh]\d+/\d+\.(ts|m4s)", n)), reverse=True)
    return [n for _, n in files[:max(4, len(files) // 3)]]


def once(base, files, secs, enough=0):
    """Bir necha ulanishda bo'laklarni oladi. Tezlik (bit/s) yoki o'lchab bo'lmagan bo'lsa, None qaytaradi."""
    u, stop, lock, got, conns, fails = urlsplit(base), threading.Event(), threading.Lock(), [0], [], []

    def one():
        conn = None
        try:
            conn = _connect(u, 8)
            conns.append(conn)
            while not stop.is_set():
                conn.request("GET", u.path + "/" + random.choice(files), headers={"User-Agent": "tasma-node"})
                r = conn.getresponse()
                if r.status != 200:
                    raise c.Broken("server %d qaytardi" % r.status)
                while not stop.is_set():
                    part = r.read1(1 << 18)
                    if not part:
                        break
                    with lock:
                        got[0] += len(part)
        except (OSError, http.client.HTTPException, ValueError, AttributeError, c.Broken) as e:
            if not stop.is_set():
                fails.append(e)
        finally:
            if conn:
                conn.close()

    threads = [threading.Thread(target=one, daemon=True) for _ in range(STREAMS)]
    [t.start() for t in threads]
    begun, first, marks = time.time(), None, []
    while True:
        time.sleep(0.05)
        now, n = time.time(), got[0]
        if first is None:
            if n:
                first = now
            elif len(fails) == STREAMS or now - begun > 8:
                break
            continue
        marks.append((now, n))
        if now - first >= RAMP + secs or n > TOP or len(fails) == STREAMS:
            break
        if enough and now - first >= 0.8:                    # yetarli ekani ko'rinib turibdi: ortiqcha yuklanmaydi
            a = next(x for x in marks if x[0] >= now - 0.5)
            if now > a[0] and (n - a[1]) * 8 / (now - a[0]) > enough * 1.25:
                break
    stop.set()
    for conn in list(conns):
        try:
            conn.sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass
    if first is None:                                          # ulanib, hech narsa olmagan bo'lsa, server javob bermayapti
        return None if len(fails) == STREAMS else 0
    a = next((x for x in marks if x[0] >= first + RAMP), marks[0])
    b = marks[-1]
    if b[0] - a[0] < 0.2:
        a = (first - 0.05, 0)
    return (b[1] - a[1]) * 8 / max(b[0] - a[0], 0.05)


def measure(base, enough=0, few=None):
    """enough berilsa, shu tezlik chiqqan zahoti to'xtaydi; chiqmasa, bir lahzalik emasligini bilish uchun yana bir uriniladi.

    few – serverda to'liq nusxa yo'q, u faqat keshlab uzatadi: aynan shu bo'laklar olinadi, birinchi urinishda keshga tushadi.
    """
    files, best = few or segments(base), None
    if not files:
        return None
    for k in range(2 if enough or few else 1):
        if k:
            time.sleep(1)
        v = once(base, files, 2, enough)
        if v is not None:
            best = max(best or 0, v)
        if enough and (best or 0) >= enough:
            return best
    # O'lchayotganning o'zi shu payt fayl qabul qilayotgan bo'lsa (masalan, film yuklanyapti), past natija hech narsani isbotlamaydi
    if enough and best is not None and receiving() > max(best, 20e6):
        return None
    return best


# ---- qachon tekshiriladi va natijadan qanday xulosa chiqadi ---------------------------

def need(m, tx):
    """Boshqa server kamida shuncha ola olsa, tekshirilayotgan serverda joy bor: unga yana tomoshabin yuborsa bo'ladi."""
    x = max(LEAST, tx * 0.25)
    return min(x, m["v"] * 0.5) if m.get("v") else x


def due(m, live, doubt, calm, now, told=0):
    """'doubt' – gumon tekshiriladi, 'again' – qiynalayotgani qayta ko'riladi, 'full' – to'liq o'lchov, None – shart emas.

    Kechqurun mobil internetda gumon soatlab turishi mumkin, shuning uchun asossiz chiqqan sari tekshiruv siyraklashadi. Lekin
    ahvol oldingi tekshiruvdagidan yomonlashsa (trafik, tezlik yoki shikoyatlar bo'yicha), navbati kutilmaydi. told – shikoyatlar soni.
    """
    if m.get("bad"):
        return "again" if now - m["at"] >= AGAIN else None
    if doubt:
        worse = cluster.busy(live) > max(50e6, 2 * m.get("tx", 0)) or 0 < live.get("pace", 0) < 0.5 * m.get("pace", 0) or told > 2 * m.get("told", 0) + 2
        if now >= m.get("next", 0) or worse and now - m.get("at", 0) > 60:
            return "doubt"
    if calm and now - m.get("v_at", 0) > WEEK and now - m.get("tried", 0) > 1800:
        return "full"
    return None


def settle(m, kind, v, tx, now, pace=0, told=0):
    """O'lchov natijasini xulosaga aylantiradi. tx – o'lchashdan oldin serverdan chiqayotgan tezlik."""
    m["quiet"] = now + 10                                      # o'lchash trafigi yuklama deb olinmasin
    m["tried" if kind == "full" else "next"] = now if kind == "full" else now + 120
    if v is None:
        return m
    was, low = m.get("bad"), v < need(m, tx)
    if kind == "full":
        m["v"], m["v_at"] = int(v + tx), now
        if not was:
            m["tx"] = tx
            return m
        low = v < need({}, tx)
    last, m["at"], m["speed"] = m.get("at", 0), now, int(v)
    if low:
        if not was:
            m["hits"] = m.get("hits", 0) + 1 if now - m.get("hit", 0) < 86400 else 1
            m["hit"], m["bad"] = now, True
        m["limit"] = int(max(v, tx, m.get("limit", 0) * 0.9 if was else 0))
    elif was:
        m.update(bad=False, tries=0, limit=int(max(m["limit"], v + tx)), next=now + 60, until=now + min(HOLD_MAX, HOLD * 2 ** (m.get("hits", 1) - 1)))
    else:
        m["tries"] = m.get("tries", 0) + 1 if now - last < 7200 else 1
        m["next"] = now + min(900, 120 * 2 ** (m["tries"] - 1))
    m.update(tx=tx, pace=pace, told=told)
    return m


def put(con, key, data):
    con.execute("INSERT INTO checks(node,data) VALUES(?,?) ON CONFLICT(node) DO UPDATE SET data=excluded.data", (key, json.dumps(data)))


def subject(con, sid):
    """(video, versiya, bo'laklar): tekshiriladigan serverda turgan video. Nusxasi yo'q bo'lsa, boshidagi to'rtta bo'lak aytiladi."""
    if sid == "main":
        rows = con.execute("SELECT id, version FROM videos WHERE local=1 AND version>0 ORDER BY hls_size DESC LIMIT 5").fetchall()
    else:
        rows = con.execute("SELECT v.id, v.version FROM copies k JOIN videos v ON v.id=k.video_id AND v.version=k.version "
                           "WHERE k.node_id=? AND k.state='ready' ORDER BY v.hls_size DESC LIMIT 5", (sid,)).fetchall()
    if rows:
        return (*random.choice(rows), None)
    row = con.execute("SELECT id, version, levels FROM videos WHERE version>0 AND duration>30 ORDER BY hls_size DESC LIMIT 1").fetchone() if sid != "main" else None
    if not row:
        return None
    top = max((l["q"] for l in json.loads(row["levels"])), default=0)
    return (row["id"], row["version"], ["v%d/%05d.ts" % (top, k) for k in range(4)]) if top else None


def ask(con, by, what, enough, stop):
    """Panel serverini node tekshiradi: topshiriq node_sync orqali boradi, javob ham shunday qaytadi."""
    job = {"id": secrets.token_hex(6), "by": by, "at": time.time(), "vid": what[0], "ver": what[1], "enough": enough}
    put(con, "ask", job)
    try:
        while time.time() < job["at"] + 30 and not stop.wait(0.5):
            a = cluster.marks(con).get("answer") or {}
            if a.get("id") == job["id"]:
                return a.get("v")
    finally:
        con.execute("DELETE FROM checks WHERE node IN ('ask','answer')")
    return None


def look(con, stop, now=None):
    """Bittadan: bir vaqtda ikkita server tekshirilmaydi. Tekshirgan bo'lsa, server nomini qaytaradi."""
    now = now or time.time()
    nodes = [n for n in con.execute("SELECT * FROM nodes WHERE state!='new'") if cluster.online(n, now)]
    if not nodes:
        return None
    marks, slow, settings = cluster.marks(con), cluster.complaints(con, now), c.get_settings(con)
    base = cluster.main_live() or {}
    mine, my_cpu = base.get("main") or base, (base.get("load") or {}).get("cpu", 0)
    peers = [n for n in nodes if cluster.can_check(n)]
    todo = [(n["id"], n["capacity"], cluster.loads(n["live"], {}), cluster.loads(n["info"], {}).get("load", {}).get("cpu", 0)) for n in nodes]
    if peers and settings["main_role"] != "none":
        todo.append(("main", settings["channel_mbps"], mine, my_cpu))
    jobs = []
    for sid, mbps, live, cpu in todo:
        m = marks.get(sid) or {}
        live = dict(cluster.seen(sid, live, marks, now), strain=live.get("strain"))      # oldingi o'lchovning trafigi hisobga olinmaydi
        calm = cluster.busy(live) < 0.3 * cluster.capacity(mbps, live) and max(cpu, my_cpu) < 70
        want = "want:" + sid in marks                          # panelda tugma bosilgan: eng birinchi
        kind = "full" if want else due(m, live, bool(live.get("strain") or slow.get(sid)), calm, now, slow.get(sid, 0))
        if kind:
            jobs.append((0 if want else 2 if kind == "full" else 1, sid, kind, live, m))
    if not jobs:
        return None
    _, sid, kind, live, m = min(jobs, key=lambda j: j[:2])
    what, tx, v = subject(con, sid), cluster.busy(live), None
    enough = 0 if kind == "full" else need(m, tx)
    other = random.choice(peers) if sid == "main" else None
    if what:
        put(con, sid, dict(m, quiet=now + 40, tx=tx))
        try:
            if other:
                v = ask(con, other["id"], what, enough, stop)
            else:
                n = next(n for n in nodes if n["id"] == sid)
                v = measure(cluster.base_url(n, what[0], what[1], 1, WHO), enough, what[2])
        except (OSError, ValueError, http.client.HTTPException, c.Broken) as e:
            print("Tezlik o'lchanmadi:", sid, e, flush=True)
    if stop.is_set():
        return None
    # Haftalik o'lchov birdan ikki barobar past chiqdi: tasodif bo'lishi mumkin, yarim soatdan keyin yana bir ko'riladi
    if kind == "full" and "want:" + sid not in marks and v is not None and v + tx < 0.5 * m.get("v", 0) and not m.get("fell"):
        m.update(fell=True, tried=time.time(), quiet=time.time() + 10)
    else:
        m = settle(dict(m, fell=False) if kind == "full" else m, kind, v, tx, time.time(), live.get("pace") or 0, slow.get(sid, 0))
    if kind == "full":
        m["missed"] = v is None
    put(con, sid, m)
    con.execute("DELETE FROM checks WHERE node=?", ("want:" + sid,))
    print("Tezlik tekshirildi: %s, %s, %s Mbit/s, trafik %d Mbit/s%s" % (
        sid, kind, "?" if v is None else round(v / 1e6), tx / 1e6, ", yetishtira olmayapti" if m.get("bad") else ""), flush=True)
    return sid


def watcher(stop):
    con = c.db()
    while not stop.wait(2):
        try:
            look(con, stop)
        except Exception as e:                                 # tekshiruv ishlamasa ham statistika va ko'rish to'xtamaydi
            print("Tezlik tekshiruvi:", repr(e), flush=True)
            stop.wait(20)
