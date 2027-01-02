"""P2P: bir filmni bir paytda ko'rayotganlar tayyor bo'laklarni bir-biriga uzatadi (WebRTC), serverdan kamroq trafik chiqadi.

Server uch ishni qiladi: tomoshabinlarni tanishtiradi (peers.py), bo'laklarning nazorat yig'indisini beradi (sums) va tomoshabinga
o'zining tashqi manzilini aytadi (STUN). Videoning o'zi bu yerdan o'tmaydi. Yig'indi shart: usiz birov boshqalarga boshqa video tiqishtirishi mumkin edi.
"""
import base64
import hashlib
import json
import os
import re
import random
import signal
import socket
import sqlite3
import struct
import subprocess
import sys
import threading
import time

import cluster
import common as c

SUMS = os.path.join(c.DATA, "sums")
STUN = int(os.environ.get("TASMA_STUN_PORT", "3478"))
LEVEL = re.compile(r"v\d{1,4}|a\d{1,3}")                 # tasvir sifatlari va alohida ovoz yo'laklari
SHARDS = 8                                         # bitta serverda ko'pi bilan nechta tanishtiruvchi dastur: nginx shuncha soketni taniydi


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


# ---- tanishtirish: uni peers.py qiladi, bu yerda faqat qaysi serverga borish tanlanadi -------------------

def shards():
    """Shu serverda nechta tanishtiruvchi dastur ishlaydi: har ikki yadroga bittadan."""
    return max(1, min(SHARDS, (os.cpu_count() or 1) // 2))


def crew(stop, node=False):
    """Tanishtiruvchi dasturlarni yuritadi (panelda tasma-stats, node'da tasma-node ichida): P2P yoqiq paytdagina, har ikki yadroga bittadan."""
    for x in ("", "-wal", "-shm"):                 # 1.35 gacha daftar faylda edi
        if os.path.exists(os.path.join(c.DATA, "p2p.db" + x)):
            os.remove(os.path.join(c.DATA, "p2p.db" + x))
    con = None if node else c.db()
    on = wanted_here.is_set if node else lambda: c.get_settings(con)["p2p"]["on"]
    total = shards()
    kids, old = {}, []
    os.makedirs(c.RUN_STATS, exist_ok=True)
    while not stop.wait(2):
        old = [x for x in old if x.poll() is None]
        try:
            want = on()
        except sqlite3.OperationalError:           # baza shu lahzada band: holat o'zgarmaydi
            continue
        if want:
            for k in range(total):
                if k not in kids or kids[k].poll() is not None:
                    kids[k] = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "peers.py"), str(k), str(total)])
        else:
            for x in kids.values():
                if x.poll() is None:
                    x.send_signal(signal.SIGUSR1)  # ochiq sahifalarga "o'chirildi" deb ulguradi va o'zi yopiladi
                    old.append(x)
            kids = {}
    for x in [*kids.values(), *old]:
        x.terminate()
        x.wait()


def report(now=None):
    """Shu serverdagi tanishtiruvchilarning holati: [{k, n, max, held, linked, big, ten, day}]. Node buni panelga ham yuboradi."""
    out, now = [], now or time.time()
    for k in range(SHARDS):
        try:
            with open(os.path.join(c.RUN_STATS, "peers%s.json" % (k or "")), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        if d["at"] > now - 10:
            out.append(dict(d, k=k))
    return out


def clean(units):
    """Node yuborgan holat: faqat kutilgan shakldagi narsa olinadi."""
    num, out = lambda x: int(cluster.number(x)), []
    pair = lambda x: [num(v) for v in x[:2]] if isinstance(x, list) and len(x) == 2 else [0, 0]
    for u in units[:SHARDS] if isinstance(units, list) else []:
        if isinstance(u, dict) and num(u.get("k")) < SHARDS:
            out.append({"k": num(u.get("k")), "n": num(u.get("n")), "max": num(u.get("max")), "held": u.get("held") is True, "long": u.get("long") is True, "linked": num(u.get("linked")),
                        "big": [str(x)[:110] for x in u["big"][:200]] if isinstance(u.get("big"), list) else [], "ten": pair(u.get("ten")), "day": pair(u.get("day"))})
    return out


def units(con):
    """Ishlab turgan hamma tanishtiruvchi: [(node qatori yoki None, holati)], avval panelniki."""
    out = [(None, u) for u in report()]
    for n in con.execute("SELECT * FROM nodes WHERE state='active'"):
        if cluster.online(n):
            out += [(n, u) for u in cluster.loads(n["info"], {}).get("p2p") or []]
    return out


def starting(every=False):
    """Paneldagi hali ishga tushib ulgurmagan tanishtiruvchilar (P2P hozirgina yoqilgan, server yangilandi): ikki-uch soniyada javob bera boshlaydi.

    Ular ham hisobga olinadi. Aks holda shu lahzada filmni ochgan odam boshqa dasturga tushib, keyin kirganlar bilan hech qachon uchrashmasdi.
    """
    return [(None, {"k": k, "n": 0, "max": 1, "held": False, "long": False, "big": []}) for k in range(shards())
            if every or not os.path.exists(os.path.join(c.RUN_STATS, "peers%s.json" % (k or "")))]


def place(con, room, token, hours):
    """Shu filmni ko'rayotganlar qayerda tanishadi: (manzil, necha soniyadan keyin so'rasin).

    Bitta film uchun tartib hammada bir xil, shuning uchun tomoshabinlari bitta joyda uchrashadi. Avval panel serveri to'ladi, keyin node'lar qo'shiladi.
    Joy ozayganda yangi tomoshabinlar keyingisiga o'tadi: avval katta filmlarniki (u yerda ham bir-birini topadi), kichiklari esa bo'linmay, oxirigacha qoladi.
    """
    all_ = sorted(units(con) + starting() or starting(True), key=lambda x: (x[0] is not None, cluster.digest("%s %s %d" % (room, x[0]["id"] if x[0] else "", x[1]["k"]))))
    used = lambda u: u["n"] / u["max"] if u["max"] else 1
    free = [x for x in all_ if used(x[1]) < (0.7 if room in x[1]["big"] else 0.95)]
    # Server bir lahza band bo'lsa, kichik film o'z joyida qoladi: yangi tomoshabin boshqa joyga ketsa, qolganlarini topolmasdi. U biroz keyin so'raydi
    fit = [x for x in free if not x[1]["long"] and not (x[1]["held"] and room in x[1]["big"])]
    n, u = (fit or free or [min(all_, key=lambda x: used(x[1]))])[0]
    after = random.randint(300, 900) if not free else random.randint(30, 90) if u["held"] else 0       # birdan kirgan to'lqin bir daqiqada o'tib ketadi
    here = "/play/peers/%s?t=%s" % (room, token)
    if n:
        here = "%s/play/peers/%d/%s?t=%s" % (n["url"], u["k"], room, c.page_token("p", room, hours, n["link_secret"]))
    elif u["k"]:
        here = here.replace("/play/peers/", "/play/peers/%d/" % u["k"], 1)
    return here, after


def state(con):
    """Panel uchun: hozir nechta odam qatnashyapti, yana qancha joy bor va videoning qancha qismi tomoshabinlardan keldi."""
    all_ = units(con)
    add = lambda key, i: sum(u[key][i] for _, u in all_)
    part = lambda key: round(100 * add(key, 0) / (add(key, 0) + add(key, 1))) if add(key, 0) + add(key, 1) else 0
    return {"people": sum(u["n"] for _, u in all_), "linked": sum(u["linked"] for _, u in all_), "room": sum(max(u["max"], u["n"]) for _, u in all_),
            "servers": len({n["id"] if n else "" for n, _ in all_}), "share": part("ten"), "saved": add("day", 0), "day": part("day")}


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
    on = wanted_here.is_set if node else lambda: c.get_settings(con)["p2p"]["on"]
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
