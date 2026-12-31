"""Efirni qabul qilish: OBS (RTMP), kameralar va qurilmalar (SRT), telefon va kompyuter brauzeri (WebRTC). Ish MediaMTX dasturiga topshirilgan.

U faqat shunday kanal yoqilganda ishga tushadi. Kim uzata olishini shu yerdagi kichik HTTP xizmati hal qiladi: manzilda kanalning maxfiy kaliti bo'lishi kerak.
O'qish faqat shu serverning o'zidan (live.py) mumkin.
"""
import hmac
import http.server
import json
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.parse
import urllib.request

import common as c

PROGRAM = os.environ.get("TASMA_MTX", "/opt/tasma-mtx/mediamtx")
RTMP, SRT, MEDIA = 1935, 8890, 8189                              # tashqaridan ochiq portlar: TCP, UDP, UDP va TCP
RTSP, API, WHIP, GUARD = 8554, 9997, 8889, 8096                  # faqat shu serverning ichida
CONFIG = """# written by tasma, do not edit by hand
logLevel: warn
logDestinations: [stdout]
authMethod: http
authHTTPAddress: http://127.0.0.1:%(guard)d/
authHTTPExclude:
  - action: api
api: yes
apiAddress: 127.0.0.1:%(api)d
metrics: no
pprof: no
playback: no
rtsp: yes
rtspTransports: [tcp]
rtspAddress: 127.0.0.1:%(rtsp)d
rtmp: yes
rtmpAddress: :%(rtmp)d
hls: no
moq: no
srt: yes
srtAddress: :%(srt)d
webrtc: yes
webrtcAddress: 127.0.0.1:%(whip)d
webrtcLocalUDPAddress: :%(media)d
webrtcLocalTCPAddress: :%(media)d
webrtcAdditionalHosts: [%(hosts)s]
paths:
  all_others:
"""


def new_key():
    return secrets.token_hex(12)


def path(vid, key):
    return "efir/%s-%s" % (vid, key)


def here():
    """Dastur o'rnatilganmi."""
    return os.access(PROGRAM, os.X_OK)


def wants(row):
    """Kanal efirni o'zi qabul qiladimi."""
    return any(s["url"] == "push" for s in json.loads(row["sources"]))


def ask(url, timeout=3):
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:%d%s" % (API, url), timeout=timeout) as r:
        return json.load(r)


def sender(vid, key):
    """Hozir shu kanalga kim uzatyapti: "rtmp", "srt", "webrtc", "rtsp" yoki "" (hech kim)."""
    try:
        d = ask("/v3/paths/get/" + urllib.parse.quote(path(vid, key)))
    except (OSError, ValueError):
        return ""
    kind = ((d.get("source") or {}).get("type") or "").lower()
    if not kind or not d.get("ready", d.get("available", d.get("online", True))):
        return ""
    return next((k for k in ("webrtc", "rtmp", "srt", "rtsp") if k in kind), "rtsp")


def reading(vid, key, kind):
    """ffmpeg o'qiydigan ichki manzil. Kelgan yo'lining o'zi bilan: vaqt belgilari (B-kadrlar) o'zgarmaydi."""
    p = path(vid, key)
    return {"rtmp": "rtmp://127.0.0.1:%d/%s" % (RTMP, p), "srt": "srt://127.0.0.1:%d?streamid=read:%s" % (SRT, p)}.get(kind, "rtsp://127.0.0.1:%d/%s" % (RTSP, p))


class Guard:
    """MediaMTX har bir ulanishda shu yerdan so'raydi."""

    def __init__(self):
        self.keys = {}                                           # kanal -> kalit, faqat yoqiq kanallar
        self.outs = set()                                        # ijtimoiy tarmoqlarga uzatayotgan kanallar: ichki oqimni live.py beradi
        self.srv = None

    def allows(self, d):
        near = d.get("ip") in ("127.0.0.1", "::1")
        if d.get("action") == "read":
            return near
        if near and d.get("action") == "publish" and str(d.get("path") or "").startswith("chiqish/"):
            return d["path"][8:] in self.outs
        m = re.fullmatch(r"efir/([a-z0-9]{10})-([0-9a-f]{24})", str(d.get("path") or ""))
        return bool(d.get("action") == "publish" and m and hmac.compare_digest(self.keys.get(m[1], ""), m[2]))

    def serve(self):
        guard = self

        class Handler(http.server.BaseHTTPRequestHandler):
            log_message = lambda *a: None

            def do_POST(self):
                try:
                    ok = guard.allows(json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536))))
                except (ValueError, AttributeError):
                    ok = False
                self.send_response(200 if ok else 401)
                self.send_header("Content-Length", "0")
                self.end_headers()

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", GUARD), Handler)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


class Ingest:
    """MediaMTX jarayoni: kerak bo'lganda ishlaydi, o'chib qolsa, qayta ishga tushadi."""

    def __init__(self, folder, public_ip):
        self.file, self.ip = os.path.join(folder, "mediamtx.yml"), public_ip
        self.guard, self.proc, self.idle, self.again, self.wait = Guard(), None, 0, 0, 1

    def config(self):
        return CONFIG % {"guard": GUARD, "api": API, "rtsp": RTSP, "rtmp": RTMP, "srt": SRT, "whip": WHIP, "media": MEDIA, "hosts": self.ip() or ""}

    def tick(self, rows):
        """Har soniyada: rows – hamma kanallar."""
        self.guard.keys = {r["id"]: r["key"] for r in rows if r["active"] and r["key"] and wants(r)}
        self.guard.outs = {r["id"] for r in rows if r["active"] and any(x.get("on") for x in json.loads(r["pushes"] or "[]"))}
        now, need = time.time(), bool(self.guard.keys or self.guard.outs)
        if need:
            self.idle = now
        if self.proc and self.proc.poll() is not None:
            print("Receiving stopped with code %s, starting again" % self.proc.returncode, flush=True)
            self.proc, self.again, self.wait = None, now + self.wait, min(30, self.wait * 2)
        if need and not self.proc and now >= self.again and here():
            if not self.guard.srv:
                self.guard.serve()
            c.write_text(self.file, self.config())
            self.proc = subprocess.Popen([PROGRAM, self.file], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            threading.Thread(target=self.hear, args=(self.proc,), daemon=True).start()
            self.begun = now
        elif self.proc and now - self.begun > 60:
            self.wait = 1
        if self.proc and not need and now - self.idle > 30:
            self.stop()

    def hear(self, p):
        for line in iter(p.stdout.readline, b""):                # jurnalga kalitsiz yoziladi
            print("mediamtx:", re.sub(r"(efir/[a-z0-9]{10})-[0-9a-f]+", r"\1", line.decode("utf-8", "replace").strip())[:300], flush=True)

    def stop(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
