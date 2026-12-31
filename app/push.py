"""Efirni ijtimoiy tarmoqlarga uzatish: Telegram, YouTube, VK, OK, Instagram, TikTok, Rutube, Twitch, Facebook va boshqa har qanday RTMP manzil.

Har kanalda bitta "tasma" (feed) ishlaydi: u kanalning tayyor ro'yxatidan o'qib, uzluksiz oqimni ichki manzilga beradi. Har bir tarmoq uchun esa undan
nusxa olib uzatadigan alohida yengil jarayon bor: bittasi uzilsa, qolganlariga tegmaydi. Tasvir faqat kerak bo'lganda va hammasi uchun bir marta siqiladi.
Kalitlar jurnalga ham, panelga ham chiqmaydi.
"""
import collections
import re
import secrets
import subprocess
import threading
import time

import gpu
import ingest

KINDS = {"telegram": "Telegram", "youtube": "YouTube", "vk": "VK Video", "ok": "OK", "instagram": "Instagram", "tiktok": "TikTok", "rutube": "Rutube", "twitch": "Twitch",
         "facebook": "Facebook", "other": ""}
SERVERS = {"youtube": "rtmp://a.rtmp.youtube.com/live2", "twitch": "rtmp://live.twitch.tv/app", "facebook": "rtmps://live-api-s.facebook.com:443/rtmp"}
MOST = 12
REFUSED = "The network closed the connection. Check the server address and the key."
FAR = "The network’s server does not answer. Check the server address."
SLOW = "The network does not accept the video in time: the server’s outgoing internet is not enough."


def clean(new, old):
    """Paneldan kelgan ro'yxat -> saqlanadigan holi. Kalit bo'sh qoldirilsa, avvalgisi saqlanadi. Xato bo'lsa, ValueError."""
    was, out = {x["id"]: x for x in old}, []
    for d in new if isinstance(new, list) else []:
        if not isinstance(d, dict):
            continue
        prev = was.get(str(d.get("id") or "")) or {}
        kind = d.get("kind") if d.get("kind") in KINDS else "other"
        url, key = str(d.get("url") or "").strip().rstrip("/") or SERVERS.get(kind, ""), str(d.get("key") or "").strip() or prev.get("key", "")
        if prev and url == cut(prev["url"]):                  # panel yashirilgan manzilni qaytardi: o'zgartirilmagan
            url = prev["url"]
        if not re.fullmatch(r"rtmps?://[^\s/\"'<>]+(/[^\s\"'<>]*)?", url):
            raise ValueError("The server address must start with rtmp:// or rtmps://.")
        if re.search(r"[\s\"'<>\\]", key) or len(key) > 1000:
            raise ValueError("The key contains a space or a forbidden character.")
        if not key and kind != "other":
            raise ValueError("Enter the stream key.")
        out.append({"id": prev.get("id") or secrets.token_hex(4), "kind": kind, "name": str(d.get("name") or "").strip()[:80], "url": url, "key": key, "on": bool(d.get("on"))})
    if len(out) > MOST:
        raise ValueError("Up to 12 networks per channel.")
    return out


def cut(url):
    """Server manzilining birinchi bo'limidan keyingisi yashiriladi: kalitni ko'pincha manzil oxiriga qo'shib qo'yishadi."""
    m = re.match(r"(rtmps?://[^/]+(?:/[^/]*)?)(/.+)?$", url)
    return url if not m or not m.group(2) else m.group(1) + "/••••" + url[-3:]


def shown(x):
    """Panelga: kalitning o'zi emas, faqat oxirgi belgilari. Manzilga qo'shib yozilgan kalit ham."""
    return dict({k: x[k] for k in ("id", "kind", "name", "on")}, url=cut(x["url"]), key="••••" + x["key"][-3:] if len(x["key"]) > 8 else "••••" if x["key"] else "")


def target(x):
    return x["url"] + ("/" + x["key"] if x["key"] else "")


def inner(vid):
    return "chiqish/" + vid


def feed(source, vid, copy, size, card=None):
    """Kanal -> ichki uzluksiz oqim. copy bo'lmasa, hamma tarmoq qabul qiladigan ko'rinishda: 16:9, 30 kadr, har 2 soniyada kalit kadr, bir tekis tezlik."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "warning"] + gpu.before(None if copy else card) + [
        "-fflags", "+genpts+discardcorrupt", "-re", "-live_start_index", "-3", "-i", source, "-map", "0:v:0", "-map", "0:a:0?"]
    if copy:
        cmd += ["-c:v", "copy"]
    else:
        w, h, rate = size
        cmd += ["-vf", ",".join([x for x in ["scale=%d:%d:force_original_aspect_ratio=decrease:force_divisible_by=2" % (w, h), "pad=%d:%d:(ow-iw)/2:(oh-ih)/2" % (w, h), "setsar=1", "fps=30", gpu.last(card)] if x])]
        cmd += gpu.args(card, "veryfast", gpu.base(card), rate) + ["-g", "60", "-keyint_min", "60"] + ([] if card else ["-sc_threshold", "0"])
    # Ovoz doim qayta yoziladi: manbalar almashganda vaqti ham, turi ham bir tekis bo'lib turadi
    return cmd + ["-c:a", "aac", "-b:a", "128k", "-ac", "2", "-ar", "44100", "-af", "aresample=async=1000", "-max_muxing_queue_size", "4096",
                  "-f", "flv", "-flvflags", "no_duration_filesize", "rtmp://127.0.0.1:%d/%s" % (ingest.RTMP, inner(vid))]


def send(vid, x):
    return ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "warning", "-progress", "pipe:1", "-stats_period", "2", "-rw_timeout", "20000000",
            "-i", "rtmp://127.0.0.1:%d/%s" % (ingest.RTMP, inner(vid)), "-map", "0", "-c", "copy", "-rw_timeout", "20000000", "-f", "flv", "-flvflags", "no_duration_filesize", target(x)]


def hide(text, x):
    """Jurnal uchun: manzildan faqat server nomi qoladi."""
    if x["key"]:
        text = text.replace(x["key"], "***")
    return re.sub(r"(rtmps?://[^/\s'\"]+)/[^\s'\"]*", r"\1/***", text)


class Job:
    """Bitta ffmpeg jarayoni: o'chsa, tanaffus bilan qayta ishga tushadi."""

    def __init__(self):
        self.p, self.tail, self.wait, self.again, self.begun = None, collections.deque(maxlen=12), 3, 0, 0

    def start(self, cmd, out=None):
        self.tail.clear()
        self.begun = time.time()
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE if out else subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
        threading.Thread(target=self.hear, args=(self.p,), daemon=True).start()
        if out:
            threading.Thread(target=out, args=(self.p,), daemon=True).start()

    def hear(self, p):
        for line in iter(p.stderr.readline, b""):
            self.tail.append(line.decode("utf-8", "replace").strip()[:400])

    def running(self):
        return bool(self.p and self.p.poll() is None)

    def fell(self):
        """Jarayon o'zi tugadi: keyingi urinish vaqti belgilanadi."""
        self.wait = 3 if time.time() - self.begun > 60 else min(60, self.wait * 2)
        self.again, self.p = time.time() + self.wait, None

    def stop(self):
        p, self.p = self.p, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


class Out(Job):
    """Bitta tarmoqqa uzatish."""

    def __init__(self, x):
        super().__init__()
        self.x, self.state, self.error, self.since, self.bps, self.moved, self.mark = x, "wait", "", 0, 0, 0, None

    def progress(self, p):
        size = 0
        for line in iter(p.stdout.readline, b""):
            k, _, v = line.decode("utf-8", "replace").strip().partition("=")
            if k == "total_size" and v.isdigit():
                size = int(v)
            elif k == "progress" and p is self.p:
                now = time.time()
                if self.mark and size > self.mark[1]:
                    self.bps = int((size - self.mark[1]) * 8 / max(0.1, now - self.mark[0]))
                    self.moved = now
                    if self.state != "on" and now - self.begun > 6:       # noto'g'ri kalitda ham server bir-ikki soniya qabul qilib turadi
                        self.state, self.error, self.since = "on", "", self.since or now
                self.mark = (now, size)

    def why(self):
        text = " ".join(self.tail)
        if re.search(r"Connection refused|timed out|Failed to resolve|Name or service|No route|Network is unreachable|Cannot open connection", text, re.I):
            return FAR
        return REFUSED

    def told(self):
        return {"state": self.state, "error": self.error, "since": int(self.since), "bps": self.bps if self.state == "on" else 0}


class Pusher:
    """Bitta kanalning hamma tarmoqlari. tick – live.py asosiy oqimidan har soniyada."""

    def __init__(self, vid):
        self.vid, self.feed, self.outs, self.kind, self.fed = vid, Job(), {}, None, 0

    def log(self, *x):
        print("Channel %s:" % self.vid, *x, flush=True)

    def tick(self, xs, on, source, kind, size, card):
        """xs – yoqilgan tarmoqlar, on – kanal efirdami, kind – tasvir turi: o'zgarsa, tasma qaytadan boshlanadi (None – tasvir siqiladi)."""
        now = time.time()
        for i in [i for i, o in self.outs.items() if i not in {x["id"] for x in xs} or not on or any(o.x[k] != x[k] for x in xs if x["id"] == i for k in ("url", "key"))]:
            self.outs.pop(i).stop()
        if not on or not xs:
            self.feed.stop()
            return
        if self.feed.p and not self.feed.running():
            self.log("sending to networks stopped:", re.sub(r"rtmp://\S+", "", " / ".join(list(self.feed.tail)[-2:]))[-300:])
            self.feed.fell()
        if self.feed.running() and kind != self.kind:
            self.feed.stop()
        if not self.feed.p and now >= self.feed.again:
            self.kind = kind
            self.feed.start(feed(source, self.vid, kind is not None, size, card))
            self.fed = now
        for x in xs:
            o = self.outs.get(x["id"])
            if not o:
                o = self.outs[x["id"]] = Out(x)
            if o.p and not o.running():
                error = o.why()
                if o.error != error or o.state == "on":
                    self.log("%s: %s" % (KINDS[x["kind"]] or "RTMP", error), "|", hide(" / ".join(list(o.tail)[-3:]), x)[-400:])
                o.state, o.error, o.since = "bad", error, 0
                o.fell()
            elif o.running() and o.state == "on" and now - o.moved > 25:
                o.state, o.error, o.since = "bad", SLOW, 0
                o.stop()
                o.fell()
            if not o.p and now >= o.again and self.feed.running() and now - self.fed > 4:
                if o.state != "bad":
                    o.state = "wait"
                o.mark = None
                o.start(send(self.vid, x), o.progress)

    def told(self):
        return {i: o.told() for i, o in self.outs.items()}

    def stop(self):
        for o in self.outs.values():
            o.stop()
        self.outs.clear()
        self.feed.stop()
