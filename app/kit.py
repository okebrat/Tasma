"""Vebinar mehmonlari: LiveKit (Apache 2.0) xonasi. Boshlovchi va mehmonlar bir-birini darhol ko'radi va eshitadi.

Tomoshabinlar LiveKit'ga ulanmaydi: boshlovchining studiya sahifasi xonadagilarni bitta tasvirga yig'ib, kanalga oddiy efir
sifatida (MediaMTX, WHIP) beradi. Shu sababli yozib olish, ijtimoiy tarmoqlar va node'lar o'zgarishsiz ishlaydi.
LiveKit faqat mehmonlar yoqilgan kanal bo'lganda ishga tushadi. Signal nginx orqali (/rtc), tasvir 7881/TCP va 7882/UDP orqali.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.request

import common as c

PROGRAM = os.environ.get("TASMA_LIVEKIT", "/opt/tasma-livekit/livekit-server")
SIGNAL, TCP, UDP = 7880, 7881, 7882                       # signal nginx orqali (/rtc) keladi, tashqaridan faqat 7881 va 7882 ochiladi
NOT_HERE = "The program for webinar guests (LiveKit) is not installed: the server could not download it. Run on the server: sudo tasma live on"
USED_DIR = os.path.join(c.DATA, "livekit-used")         # bu yerdagi fayl vaqti: studiya yoki mehmon sahifasi oxirgi marta qachon ishlatilgan
BEFORE, USED = 7200, 900                                   # vebinardan 2 soat oldin va studiya yoki mehmon sahifasi ochilgach 15 daqiqa ishlaydi
FALLING = "The program for webinar guests keeps stopping. Another program may be using port 7880, 7881 or 7882: the reason is in sudo tasma logs."
CONFIG = """# written by tasma, do not edit by hand
port: %(signal)d
rtc:
  tcp_port: %(tcp)d
  udp_port: %(udp)d
%(ip)s
keys:
  %(key)s: %(secret)s
room:
  empty_timeout: 300
  departure_timeout: 20
logging:
  level: warn
"""


def here():
    return os.access(PROGRAM, os.X_OK)


def keys():
    """API kaliti va siri: bir marta yaratiladi va ma'lumotlar papkasida saqlanadi (zaxiraga ham kiradi)."""
    path = os.path.join(c.DATA, "livekit.json")
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if re.fullmatch(r"[A-Za-z0-9]{12,}", d.get("key", "")) and len(d.get("secret", "")) >= 32:
            return d["key"], d["secret"]
    except (OSError, ValueError):
        pass
    d = {"key": "tasma" + secrets.token_hex(6), "secret": secrets.token_urlsafe(36)}
    c.write_text(path, json.dumps(d))
    os.chmod(path, 0o600)
    return d["key"], d["secret"]


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def token(room, identity, name, host=False, hours=6):
    """LiveKit kirish kaliti (JWT, HS256). Boshlovchi xonani boshqaradi, mehmon faqat qatnashadi."""
    key, secret = keys()
    now = int(time.time())
    grant = {"room": room, "roomJoin": True, "canPublish": True, "canSubscribe": True, "canPublishData": True}
    if host:
        grant["roomAdmin"] = True
    body = {"iss": key, "sub": identity, "name": name, "nbf": now - 10, "exp": now + hours * 3600, "video": grant,
            "metadata": json.dumps({"host": host})}
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    load = _b64(json.dumps(body, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret.encode(), (head + "." + load).encode(), hashlib.sha256).digest())
    return head + "." + load + "." + sig


def admin(room, method, data, timeout=5):
    """Xona boshqaruvi (RoomService): mikrofonni o'chirish, chiqarib yuborish, ro'yxat."""
    key, secret = keys()
    now = int(time.time())
    body = {"iss": key, "sub": "tasma", "nbf": now - 10, "exp": now + 60, "video": {"room": room, "roomAdmin": True, "roomList": True}}
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    load = _b64(json.dumps(body).encode())
    jwt = head + "." + load + "." + _b64(hmac.new(secret.encode(), (head + "." + load).encode(), hashlib.sha256).digest())
    req = urllib.request.Request("http://127.0.0.1:%d/twirp/livekit.RoomService/%s" % (SIGNAL, method), data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + jwt})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as r:
        return json.load(r)


def wants(row):
    """Kanalda vebinar mehmonlari yoqilganmi."""
    try:
        ev = json.loads(row["event"]) if row["event"] else {}
    except (ValueError, TypeError):
        return False
    return bool(ev.get("on") and ev.get("guests"))


def mark(cid):
    """Web xizmati: studiya yoki mehmon sahifasi hozir ishlatilyapti."""
    path = os.path.join(USED_DIR, cid)
    try:
        os.makedirs(USED_DIR, mode=0o750, exist_ok=True)
        with open(path, "a"):
            pass
        os.utime(path)
    except OSError:
        pass


def needed(row, now=None):
    """LiveKit faqat vebinar paytida kerak: mehmonlar yoqilgan, vebinar tugamagan, va vaqti yaqin yoki kimdir studiyani ochgan."""
    import talk
    if not (row["active"] and wants(row)) or talk.ended(row):
        return False
    now, ev = now or time.time(), talk.read(row)
    try:
        used = os.path.getmtime(os.path.join(USED_DIR, row["id"])) > now - USED
    except OSError:
        used = False
    return used or not ev["at"] or now >= ev["at"] - BEFORE


class Kit:
    """LiveKit jarayoni: mehmonlar yoqilgan kanal bo'lsa ishlaydi, o'chib qolsa qayta ishga tushadi."""

    def __init__(self, folder, public_ip):
        self.file, self.ip = os.path.join(folder, "livekit.yaml"), public_ip
        self.proc, self.idle, self.again, self.wait, self.begun, self.fails, self.said = None, 0, 0, 1, 0, 0, ""

    def config(self):
        key, secret = keys()
        ip = self.ip()
        return CONFIG % {"signal": SIGNAL, "tcp": TCP, "udp": UDP, "key": key, "secret": secret,
                         # tashqi manzil tarmoq kartasida bo'lmasa (NAT), LiveKit uni o'zi STUN orqali aniqlaydi
                         "ip": "  use_external_ip: false\n  node_ip: %s" % ip if ip and re.fullmatch(r"[0-9a-fA-F.:]+", ip) else "  use_external_ip: true"}

    def health(self):
        if not here():
            return NOT_HERE
        if self.proc and time.time() - self.begun > 3:
            return ""
        return FALLING if self.fails else ""

    def tick(self, rows):
        now = time.time()
        need = any(needed(r, now) for r in rows)
        if need:
            self.idle = now
        if self.proc and self.proc.poll() is not None:
            print("Webinar guests stopped with code %s, starting again" % self.proc.returncode, flush=True)
            self.proc, self.again, self.wait, self.fails = None, now + self.wait, min(30, self.wait * 2), self.fails + 1
        if need and not self.proc and now >= self.again and here():
            c.write_text(self.file, self.config())
            os.chmod(self.file, 0o600)
            self.proc = subprocess.Popen([PROGRAM, "--config", self.file], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            threading.Thread(target=self.hear, args=(self.proc,), daemon=True).start()
            self.begun = now
        elif self.proc and now - self.begun > 60:
            self.wait, self.fails = 1, 0
        if self.proc and not need and now - self.idle > 60:
            self.stop()

    def hear(self, p):
        for line in iter(p.stdout.readline, b""):
            text = line.decode("utf-8", "replace").strip()[:300]
            if "ERROR" in text or "error" in text.lower():
                self.said = text
            print("livekit:", text, flush=True)

    def stop(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
