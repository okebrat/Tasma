"""Jonli efir: har bir kanal manbasidan (HTTP, HLS, UDP, RTP, RTMP, RTSP, SRT) olinib, tomoshabinlar uchun HLS bo'laklariga yoziladi.

Bo'laklarni ffmpeg kesadi, ro'yxatni esa shu xizmatning o'zi yozadi. Shuning uchun manba uzilsa, zaxirasiga o'tilsa yoki xizmat qayta ishga
tushsa ham, tomoshabindagi ro'yxat to'xtamaydi: raqamlar davom etadi, uzilgan joyga "uzilish" belgisi qo'yiladi va player o'zi davom etadi.

Papka: live/<kanal>/ (qisqa kanallarda xotiradagi diskka havola). v0 – asosiy sifat, v1, v2 ... – pastroqlari.
"""
import base64
import collections
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from urllib.parse import urlsplit

import common as c
import gpu
import cluster
import ingest
import kit
import push
import schedule
import talk
import worker

DIR = os.path.join(c.DATA, "live")
SHM = os.environ.get("TASMA_SHM", "/dev/shm/tasma-live")            # orqaga qaytarib bo'lmaydigan kanallar shu yerda: disk behuda yozilmaydi
STATE = os.path.join(DIR, "state.json")
REC = os.path.join(c.DATA, "rec")                                   # yozib olinayotgan efirlar
LONGEST = 6 * 3600                                                 # yozuv shundan uzun bo'lsa, video qilinib, yangisi boshlanadi
SCHEMES = ("http", "https", "rtmp", "rtmps", "rtsp", "rtsps", "srt", "udp", "rtp")
AGENT = "VLC/3.0.20 LibVLC/3.0.20"                                 # manbalarning ko'pi playerlarga ochiq, noma'lum dasturga yopiq
PIECE = 4                                                          # bo'lak uzunligi, soniya (manbaning kalit kadrlariga qarab biroz uzunroq bo'lishi mumkin)
WINDOW = 60                                                        # orqaga qaytarish o'chiq kanalda ro'yxatda turadigan soniyalar
KEEP = 60                                                          # ro'yxatdan chiqqan bo'lak shuncha vaqt diskda turadi: uni hozir yuklab olayotganlar bor
FIRST, SILENT = 30, 9                                              # birinchi bo'lak va keyingilari shuncha soniyada kelmasa, manba javob bermayapti (bo'laklari uzun manbada ko'proq kutiladi)
BREAK = 20                                                         # shuncha soniya bo'lak kelmay, keyin yangi efir boshlansa, oldingisining oxiri ro'yxatda qolmaydi
OLD = 90                                                           # shuncha soniyadan beri yangi bo'lak bo'lmasa, efir uzilgan
HOME = 60                                                          # zaxiradan ko'rsatilayotganda asosiy manba shuncha soniyada bir tekshiriladi
LEAD = 9                                                           # tayyor videolar shuncha soniya oldindan beriladi
BACK = (0, 30, 60, 180, 360)                                       # orqaga qaytarish uchun saqlanadigan daqiqalar
BROKE = re.compile(r"Error (?:while|initializing|opening (?:output|encoder|filter))|Conversion failed|Could not write header")

GONE = "The source does not answer. Check the link."
SHUT = "The source refused access. Check the link, User-Agent and Referer."
LOST = "There is nothing at this link."
PAGE = "There is no stream at this link. A direct link to the stream is needed, for example one ending in .m3u8, not the address of a page."
BLIND = "There is no picture in this source."
DONE = "This link is a finished recording, not a live stream. Upload it under “Videos”."
MUTE = "The source stopped sending video."
WAITING = "Waiting for the broadcast from OBS, a camera or a phone."
EMPTY = "There are no finished videos in the list of this channel yet."
SOON = "The webinar has not started yet: the videos begin at the set time."
ENDED = "The webinar is over: the list was shown once to the end."
STUCK = "The video of this source could not be processed."


class Bad(Exception):
    """Panelda chiqadigan sabab. detail – jurnal uchun ffmpeg'ning o'z so'zi."""

    def __init__(self, text, detail=""):
        super().__init__(text)
        self.detail = detail


# ---- manba ----------------------------------------------------------------------

def clean(sources):
    """Paneldan kelgan manbalar -> tekshirilgan ro'yxat. Xato bo'lsa, ValueError."""
    out = []
    for s in sources if isinstance(sources, list) else []:
        s = s if isinstance(s, dict) else {"url": s}
        url = str(s.get("url") or "").strip()
        if not url:
            continue
        if url in ("push", "list"):                        # manba emas. push – qabul qilish: OBS, kamera yoki telefon o'zi uzatadi, list – tayyor videolar
            if {"url": url} not in out:
                out.append({"url": url})
            continue
        if len(url) > 2000 or re.search(r"[\s\x00-\x1f\"'<>]", url):
            raise ValueError("The link contains a space or a forbidden character.")
        if url.partition("://")[0].lower() not in SCHEMES or not url.partition("://")[2]:
            raise ValueError("The link must start with http, https, rtmp, rtsp, srt, udp or rtp.")
        d = {"url": url}
        for k in ("agent", "referer"):
            v = " ".join(str(s.get(k) or "").split())[:400]
            if v:
                d[k] = v
        if d not in out:
            out.append(d)
    if not out:
        raise ValueError("Add at least one source.")
    if len(out) > 5:
        raise ValueError("Up to 5 sources per channel.")
    return out


def place(url):
    """Jurnal va ro'yxat uchun: parol va kalitlarsiz manzil."""
    if url == "push":
        return "OBS, camera"
    if url == "list":
        return "videos"
    try:
        u = urlsplit(url)
        return "%s://%s" % (u.scheme, (u.hostname or "") + (":%d" % u.port if u.port else ""))
    except ValueError:
        return url.partition("://")[0]


def dial(s):
    """ffmpeg va ffprobe uchun manbaga ulanish kalitlari va manzil."""
    url, kind = s["url"], s["url"].partition("://")[0].lower()
    out = ["-analyzeduration", "3000000", "-probesize", "8000000", "-fflags", "+genpts+discardcorrupt"]
    if kind in ("http", "https"):
        out += ["-user_agent", s.get("agent") or AGENT, "-rw_timeout", "15000000"]
        if s.get("referer"):
            r = urlsplit(s["referer"])
            out += ["-headers", "Referer: %s\r\n%s" % (s["referer"], "Origin: %s://%s\r\n" % (r.scheme, r.netloc) if r.scheme and r.netloc else "")]
    elif kind in ("rtmp", "rtmps"):
        out += ["-rw_timeout", "15000000", "-rtmp_live", "live"] + (["-rtmp_flashver", s["agent"]] if s.get("agent") else [])
        if s.get("referer"):
            out += ["-rtmp_pageurl", s["referer"]]
    elif kind in ("rtsp", "rtsps"):
        out += ["-rtsp_transport", "tcp"] + (["-user_agent", s["agent"]] if s.get("agent") else [])
    elif kind in ("udp", "rtp"):
        for k, v in (("fifo_size", "1000000"), ("overrun_nonfatal", "1")) if kind == "udp" else ():
            if k + "=" not in url:
                url += ("&" if "?" in url else "?") + "%s=%s" % (k, v)
    return out, url


def why(text):
    """ffmpeg xabaridan tushunarli sabab."""
    if re.search(r"\b(401|403)\b|Unauthorized|Forbidden|access denied|not authorized", text, re.I):
        return SHUT
    if re.search(r"\b(404|410)\b|Not Found|No such file|does not exist|StreamNotFound", text, re.I):
        return LOST
    if re.search(r"Invalid data found|Protocol not found|could not find codec parameters", text, re.I):
        return PAGE
    return GONE


def look(s, limit=25):
    """Manbada nima bor: tasvir, ovoz, o'lchami. Ochilmasa, Bad."""
    opts, url = dial(s)
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_format", "-show_streams", "-show_programs"] + opts + ["-i", url],
                           capture_output=True, text=True, errors="replace", timeout=limit)
    except subprocess.TimeoutExpired:
        raise Bad(GONE)
    try:
        d = json.loads(p.stdout or "{}")
    except ValueError:
        d = {}
    video, audio, size = None, [], lambda x: (x["width"] * x["height"], int((x.get("tags") or {}).get("variant_bitrate") or 0))
    for st in d.get("streams") or []:
        if st.get("codec_type") == "video" and st.get("width") and not (st.get("disposition") or {}).get("attached_pic"):
            if not video or size(st) > size(video):
                video = st
        elif st.get("codec_type") == "audio" and int(st.get("channels") or 0) > 0:
            audio.append(st)
    if not d.get("streams"):
        raise Bad(why(p.stderr), p.stderr[-600:])
    if not video:
        raise Bad(BLIND)
    try:
        if s["url"].lower().startswith("http") and float((d.get("format") or {}).get("duration") or 0) > 0:
            raise Bad(DONE)
    except ValueError:
        pass
    w, h = int(video["width"]), int(video["height"])
    sar = worker.frac((video.get("sample_aspect_ratio") or "1:1").replace(":", "/")) or 1
    if 0.2 < sar < 5:
        w = float(w * sar)
    # Bir nechta sifatli HLS yoki bir nechta kanalli oqim: ovoz tanlangan tasvirning o'zinikidan olinadi, aks holda ikkinchi oqim ham behuda yuklanadi
    own = next((ids for ids in ({x["index"] for x in p.get("streams") or []} for p in d.get("programs") or []) if video["index"] in ids), set())
    audio = [x for x in audio if x["index"] in own] or audio
    # Kanaldagi birinchi ovoz emas, asosiysi: ba'zi manbalarda birinchi turgani tiflo izoh bo'ladi
    a = max(audio, key=lambda x: ((x.get("disposition") or {}).get("default", 0), -x["index"])) if audio else None
    return {"v": video["index"], "codec": video.get("codec_name"), "w": worker.even(w), "h": h, "square": abs(sar - 1) < 0.02, "fps": round(float(worker.pick_fps(video)), 3),
            "profile": video.get("profile") or "", "level": int(video.get("level") or 0), "pix": video.get("pix_fmt") or "",
            "laced": video.get("field_order") in ("tt", "bb", "tb", "bt"),
            "a": a and a["index"], "acodec": a and a.get("codec_name"), "aprof": a and a.get("profile") or "", "ch": a and int(a["channels"])}


def ready(info, asis=False):
    """Tasvirni qayta siqmasdan uzatsa bo'ladimi: hamma qurilma ochadigan H.264 mi. Interlaced (1080i) tasvir brauzerda taroqdek chiqadi:
    asis – egasi protsessorni tejab, shundayligicha uzatishni tanlagan."""
    return info["codec"] == "h264" and (asis or not info["laced"]) and info["pix"] in ("yuv420p", "yuvj420p", "") and "10" not in info["profile"]


def plan(info, qualities, asis=False):
    """Sifatlar: birinchisi manbaning o'ziniki, qolganlari undan pasti. Manbasi pastroq bo'lsa ham papkalar soni o'zgarmaydi ("same": asosiysining o'zi):
    zaxira manbaga o'tilganda shu sifatni ko'rayotgan tomoshabinning ro'yxati to'xtab qolmaydi."""
    if info.get("phone"):                                  # brauzer o'lchamni internetga qarab o'zgartirib turadi, telefon esa burilishi mumkin: ekran o'lchami bitta turadi
        info = dict(info, laced=False, fps=30.0, **({"w": 720, "h": 1280} if info["h"] > info["w"] else {"w": 1280, "h": 720}))
    top = worker.nominal(info["w"], info["h"])
    out = [{"dir": "v0", "q": top, "w": info["w"], "h": info["h"], "fps": info["fps"], "copy": ready(info, asis) and not info.get("phone")}]
    for q in sorted({int(q) for q in qualities}, reverse=True):
        if q > top * 0.87:
            out.append(dict(out[0], dir="v%d" % len(out), same=0))
            continue
        out.append({"dir": "v%d" % len(out), "q": q, "w": worker.even(info["w"] * q / top), "h": worker.even(info["h"] * q / top), "fps": info["fps"], "copy": False})
    return out


def own(levels):
    """Takrorlanmaydigan sifatlar."""
    return [l for l in levels if l.get("same") is None]


def pieces(out):
    """Bo'laklarga kesish kalitlari."""
    return ["-max_muxing_queue_size", "4096", "-f", "hls", "-hls_time", str(PIECE), "-hls_list_size", "15", "-hls_flags", "temp_file+omit_endlist",
            "-output_ts_offset", "10",      # hamma sifatda vaqt bir xil: aks holda B-kadrli nusxa bir-ikki kadr surilib qoladi
            "-hls_segment_type", "mpegts", "-hls_segment_filename", os.path.join(out, "r%09d.ts"), os.path.join(out, "run.m3u8")]


def command(s, info, levels, folder, preset="veryfast", card=None):
    opts, url = dial(s)
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "warning"] + gpu.before(None if all(l["copy"] for l in levels) else card) + opts + ["-thread_queue_size", "1024", "-i", url]
    lead = levels[0]["copy"]
    for l in own(levels):
        out = os.path.join(folder, l["dir"])
        cmd += ["-map", "0:%d" % info["v"]] + (["-map", "0:%d" % info["a"]] if info["a"] is not None else ["-an"])
        if l["copy"]:
            cmd += ["-c:v", "copy"]
        else:
            # Pastki sifatlar aynan asosiysi kesiladigan kadrlarda kesiladi: sifat almashganda tasvir sakramaydi
            cmd += ["-vf", ",".join((["yadif=deint=interlaced"] if info["laced"] else []) + (
                ["scale=%d:%d:force_original_aspect_ratio=decrease:force_divisible_by=2" % (l["w"], l["h"]), "pad=%d:%d:(ow-iw)/2:(oh-ih)/2" % (l["w"], l["h"]), "fps=30"] if info.get("phone") else
                ["scale=%d:%d" % (l["w"], l["h"])]) + ["setsar=1", gpu.last(card)])]
            cmd += gpu.args(card, preset, gpu.base(card), worker.max_rate(l["q"], l["fps"]))
            cmd += ["-force_key_frames", "source" if lead else "expr:gte(t,n_forced*2)", "-g", "%d" % max(24, round(l["fps"] * 10))]
            if not card:
                cmd += ["-sc_threshold", "0"]
        if info["a"] is not None:
            if sings(info, l):
                cmd += ["-c:a", "copy"]
            else:                                          # vaqti sakragan ovoz tasvirdan ajralib ketmasin
                cmd += ["-c:a", "aac", "-b:a", "160k" if l is levels[0] else "96k", "-ac", "2", "-ar", "48000", "-af", "aresample=async=1000"]
        cmd += pieces(out)
    return cmd


def film(reels, sound, offset, folder):
    """Tayyor videoni o'z vaqti tezligida, qayta siqmasdan uzatish. reels – [(papka, sifat ro'yxati)], sound – (ovoz ro'yxati, kanallari) yoki None."""
    cmd, late = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "warning"], ["-ss", "%.3f" % offset] if offset else []
    for _, p in reels:
        cmd += late + ["-re", "-thread_queue_size", "1024", "-i", p]
    cmd += late + ["-re", "-thread_queue_size", "1024", "-i", sound[0]] if sound else ["-re", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    for k, (name, _) in enumerate(reels):
        cmd += ["-map", "%d:v:0" % k, "-map", "%d:a:0" % len(reels), "-c:v", "copy"]
        cmd += ["-c:a", "copy"] if sound and sound[1] <= 2 else ["-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "48000"] + ([] if sound else ["-shortest"])
        cmd += pieces(os.path.join(folder, name))
    return cmd


# ---- tomoshabinlarga beriladigan ro'yxat ---------------------------------------------

def digest(path):
    """Bo'lakning nazorat yig'indisi (SHA-256 ning boshi, 16 bayt, hex). O'qib bo'lmasa bo'sh: bu bo'lak P2P orqali berilmaydi."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).digest()[:16].hex()
    except OSError:
        return ""


def sums(vid, level, start):
    """Efir bo'laklarining yig'indilari start raqamidan boshlab, uzluksiz -> (birinchi raqam, baytlar) yoki None."""
    try:
        with open(os.path.join(DIR, vid, "tape.json"), encoding="utf-8") as f:
            d = json.load(f)
        k = d["dirs"].index(level)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    first, out = None, b""
    for x in d["parts"]:
        h = (x.get("h") or [""] * (k + 1))[k] if isinstance(x, dict) else ""
        if x["n"] < start:
            continue
        if not h or first is not None and x["n"] != first + len(out) // 16:
            if first is not None:
                break
            continue
        first = x["n"] if first is None else first
        out += bytes.fromhex(h)
    return (first, out) if first is not None else None


def fresh_sums(parts, k, n=30):
    """Oxirgi bo'laklarning yig'indilari ro'yxatning o'zida ketadi: P2P'dagi har bir tomoshabin har bir yangi bo'lak uchun panelga alohida murojaat qilmasin.
    Boshqa playerlar notanish qatorni o'tkazib yuboradi."""
    last, out = [], b""
    for x in reversed(parts):
        h = (x.get("h") or [""] * (k + 1))[k]
        if not h or len(last) >= n or last and x["n"] != last[-1] - 1:
            break
        last.append(x["n"])
        out = bytes.fromhex(h) + out
    return ["#EXT-X-TASMA-SUMS:%d:%s" % (last[-1], base64.b64encode(out).decode())] if last else []


class Tape:
    """Kanalning uzluksiz ro'yxati: tayyor bo'laklar raqamlanib qo'shiladi, eskilari chiqarib tashlanadi. Xizmat qayta ishga tushsa ham davom etadi."""

    def __init__(self, folder, dirs, minutes=0):
        self.folder, self.dirs, self.window = folder, dirs, max(WINDOW, minutes * 60)
        self.file = os.path.join(folder, "tape.json")
        self.parts, self.old, self.gone, self.target, self.cut = collections.deque(), collections.deque(), 0, PIECE + 1, False
        self.last, self.run, self.same = 0, "", {}
        for name in os.listdir(folder) if os.path.isdir(folder) else []:
            if name.startswith("run"):                     # oldingi ulanishlardan qolgan
                shutil.rmtree(os.path.join(folder, name), ignore_errors=True)
        for d in dirs:
            os.makedirs(os.path.join(folder, d), exist_ok=True)
        try:
            with open(self.file, encoding="utf-8") as f:
                d = json.load(f)
            if d["dirs"] == dirs:
                self.gone, self.target, self.last = d["gone"], d["target"], d["last"]
                for x in d["parts"]:
                    if all(os.path.exists(self.path(k, x["n"])) for k in range(len(dirs))):
                        self.parts.append(x)
                self.cut = bool(self.parts)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        known = {self.path(k, x["n"]) for x in self.parts for k in range(len(dirs))}
        for d in dirs:                                     # egasiz qolgan bo'laklar
            for name in os.listdir(os.path.join(folder, d)):
                p = os.path.join(folder, d, name)
                if name.endswith((".ts", ".tmp")) and p not in known or name == "run.m3u8":
                    os.remove(p)

    def path(self, k, n):
        return os.path.join(self.folder, self.dirs[k], "%d.ts" % n)

    def space(self, name, dirs):
        """Yangi ulanishning ffmpeg fayllari uchun alohida papka."""
        run = os.path.join(self.folder, "run" + str(name))
        shutil.rmtree(run, ignore_errors=True)
        for d in dirs:
            os.makedirs(os.path.join(run, d), mode=0o750)
        return run

    def begin(self, run, same=None):
        """Yangi ulanish: birinchi bo'lagi oldingisining davomi emas. same: {papka: aynan shundan nusxa olinadigan papka}"""
        while self.parts and self.parts[0]["at"] < time.time() - max(self.window, OLD):      # uzoq uzilishdan oldingisi yangi efir boshida chiqmasin
            self.shed(time.time())
        if self.parts and self.window <= WINDOW and time.time() - self.parts[-1]["at"] > BREAK:
            while self.parts:                              # efir tugab, yangisi boshlandi: yangi tomoshabin oldingisining oxirini ko'rmasin
                self.shed(time.time())
        self.taken, self.cut, self.run, self.same = -1, bool(self.parts) or self.cut, run, same or {}

    def runs(self, d):
        """ffmpeg yopgan, hali olinmagan bo'laklar: {raqami: uzunligi}"""
        try:
            with open(os.path.join(self.run, self.same.get(d, d), "run.m3u8"), encoding="utf-8") as f:
                text = f.read()
        except OSError:
            return {}
        return {int(n): float(secs) for secs, n in re.findall(r"#EXTINF:([\d.]+),[^\n]*\n(?:[^\n#]*/)?r(\d+)\.ts", text) if int(n) > self.taken}

    def collect(self, now=None):
        """Tayyor bo'laklarni ro'yxatga qo'shadi. Hamma sifatda bori olinadi: tomoshabin sifat almashtirsa, davomi topiladi. -> nechta qo'shildi"""
        now, found = now or time.time(), [self.runs(d) for d in self.dirs]
        new = sorted(set.intersection(*(set(f) for f in found)))
        for r in new:
            # Birinchi raqam soatdan olinadi: papka o'chib ketsa ham (server o'chib yonganda) oldingi raqamlarga qaytmaydi, node'lar keshidagi eski bo'lak bilan adashmaydi
            n = self.last + 1 if self.last else int(now) // 2
            secs = [f[r] for f in found]
            for k, d in enumerate(self.dirs):
                if d in self.same:
                    os.link(self.path(self.dirs.index(self.same[d]), n), self.path(k, n))
                else:
                    os.rename(os.path.join(self.run, d, "r%09d.ts" % r), self.path(k, n))
            size = [os.path.getsize(self.path(k, n)) for k in range(len(self.dirs))]
            self.parts.append({"n": n, "s": secs, "at": round(now - sum(f[x] for x in new if x >= r for f in found[:1]), 3), "cut": self.cut, "size": size,
                               "h": [digest(self.path(k, n)) for k in range(len(self.dirs))]})      # P2P: tomoshabin boshqasidan olgan bo'lakni shu bilan tekshiradi
            self.last, self.taken, self.cut = n, r, False
            self.target = max(self.target, math.ceil(max(secs)))
        if new:
            self.trim(now)
            self.write()
        return len(new)

    def trim(self, now):
        length = sum(x["s"][0] for x in self.parts)
        while len(self.parts) > 4 and length - self.parts[0]["s"][0] >= self.window:
            length -= self.shed(now)
        while self.old and self.old[0][0] < now - KEEP:
            n = self.old.popleft()[1]
            for k in range(len(self.dirs)):
                try:
                    os.remove(self.path(k, n))
                except OSError:
                    pass

    def shed(self, now):
        x = self.parts.popleft()
        self.gone += x["cut"]
        self.old.append((now, x["n"]))
        return x["s"][0]

    def write(self):
        for k, d in enumerate(self.dirs):
            out = ["#EXTM3U", "#EXT-X-VERSION:6", "#EXT-X-TARGETDURATION:%d" % self.target, "#EXT-X-MEDIA-SEQUENCE:%d" % self.parts[0]["n"],
                   "#EXT-X-DISCONTINUITY-SEQUENCE:%d" % self.gone, "#EXT-X-INDEPENDENT-SEGMENTS", *fresh_sums(self.parts, k)]
            for x in self.parts:
                if x["cut"]:
                    out.append("#EXT-X-DISCONTINUITY")
                out += ["#EXT-X-PROGRAM-DATE-TIME:%s.%03dZ" % (time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(x["at"])), x["at"] % 1 * 1000),
                        "#EXTINF:%.6f," % x["s"][k], "%d.ts" % x["n"]]
            c.write_text(os.path.join(self.folder, d, "index.m3u8"), "\n".join(out) + "\n")
        c.write_text(self.file, json.dumps({"dirs": self.dirs, "gone": self.gone, "target": self.target, "last": self.last, "parts": list(self.parts)}))

    def rate(self, k, n=8):
        """Oxirgi bo'laklarning haqiqiy bitreyti: (o'rtacha, eng yuqori), bit/s."""
        x = list(self.parts)[-n:]
        secs = sum(p["s"][k] for p in x)
        return (int(sum(p["size"][k] for p in x) * 8 / secs), int(max(p["size"][k] * 8 / max(p["s"][k], 0.1) for p in x))) if secs else (0, 0)

    def fresh(self, now=None):
        """Oxirgi bo'lak necha soniya oldin qo'shilgan."""
        return (now or time.time()) - (self.parts[-1]["at"] + self.parts[-1]["s"][0]) if self.parts else 1e9


def sound(info, l):
    """Ovoz kodeki: nusxalangan HE-AAC o'z nomi bilan aytiladi."""
    return "mp4a.40.%d" % ({"HE-AAC": 5, "HE-AACv2": 29}.get(info.get("aprof"), 2) if sings(info, l) else 2)


def sings(info, l):
    """Ovoz ham o'zicha uzatiladimi: stereo AAC, tasviri ham nusxalanayotgan sifatda."""
    return info["acodec"] == "aac" and info["ch"] <= 2 and l["copy"]


def avc(info, l):
    if l["copy"]:
        prof = {"High": "6400", "Main": "4D40", "Constrained Baseline": "42C0", "Baseline": "4200"}.get(info["profile"], "6400")
        return "avc1.%s%02X" % (prof, info["level"] or 40)
    return "avc1.6400%02X" % (40 if l["q"] > 720 else 31)


def master(tape, info, levels):
    out = ["#EXTM3U", "#EXT-X-VERSION:6", "#EXT-X-INDEPENDENT-SEGMENTS"]
    for k, l in enumerate(levels):
        avg, peak = tape.rate(k)
        l["avg"] = avg
        if l.get("same") is not None:
            continue
        out += ["#EXT-X-STREAM-INF:BANDWIDTH=%d,AVERAGE-BANDWIDTH=%d,RESOLUTION=%dx%d,FRAME-RATE=%.3f,CODECS=\"%s\"" % (
            max(peak, 1000), max(avg, 1000), l["w"], l["h"], l["fps"], avc(info, l) + ("," + sound(info, l) if info["a"] is not None else "")), l["dir"] + "/index.m3u8"]
    return "\n".join(out) + "\n"


# ---- yozib olish --------------------------------------------------------------------

class Recorder:
    """Efirning asosiy sifatini faylga yig'adi: har bir uzluksiz bo'lagi alohida pNNN.ts. Tugagach, ular bitta videoga birlashtirilib, navbatga qo'yiladi.
    Xizmat qayta ishga tushsa, yozish shu papkaning o'zida davom etadi."""

    def __init__(self, folder, own=True):
        """own – yozishni shu yerdan davom ettiradigan kanal oqimi. Faqat u ortiqcha qismni kesadi: tozalash oqimi yozuvni faqat o'qiydi,
        aks holda u bo'lak faylga qo'shilib, info.json hali yangilanmagan lahzada yozilayotgan efirni qisqartirib yuborardi."""
        self.folder, self.file = folder, os.path.join(folder, "info.json")
        with open(self.file, encoding="utf-8") as f:
            self.info = json.load(f)
        if own:
            trim(folder, self.info)
        self.out = None

    @classmethod
    def begin(cls, vid, title, last):
        folder = os.path.join(REC, "%s-%d" % (vid, time.time()))
        os.makedirs(folder, mode=0o750)
        c.write_text(os.path.join(folder, "info.json"), json.dumps({"id": vid, "title": title, "at": time.time(), "last": last, "secs": 0, "size": 0, "seen": time.time(), "parts": []}))
        return cls(folder)

    def take(self, tape, kind, now):
        """Yangi bo'laklarni qo'shadi. kind – tasvir va ovoz turi: o'zgarsa, davomi alohida video bo'ladi (bitta faylga sig'maydi)."""
        d = self.info
        for x in tape.parts:
            if x["n"] <= d["last"]:
                continue
            if x["cut"] or not d["parts"] or x["n"] != d["last"] + 1:
                if self.out:
                    self.out.close()
                    self.out = None
                d["parts"].append({"kind": kind, "secs": 0, "bytes": 0})
                self.out = open(os.path.join(self.folder, "p%03d.ts" % (len(d["parts"]) - 1)), "wb")       # yarmida uzilgan oldingi urinishdan qolgani bo'lsa, tashlanadi
            if not self.out:
                self.out = open(os.path.join(self.folder, "p%03d.ts" % (len(d["parts"]) - 1)), "ab")
            with open(tape.path(0, x["n"]), "rb") as f:
                shutil.copyfileobj(f, self.out, 1 << 20)
            self.out.flush()
            d["last"], d["secs"], d["size"], d["seen"] = x["n"], round(d["secs"] + x["s"][0], 3), d["size"] + x["size"][0], now
            d["parts"][-1]["secs"] += x["s"][0]
            d["parts"][-1]["bytes"] = self.out.tell()
        c.write_text(self.file, json.dumps(d))

    def close(self):
        if self.out:
            self.out.close()
            self.out = None


def trim(folder, d):
    """info.json yozilmay qolgan bo'lak faylga tushgan bo'lsa (xizmat o'ldirildi, disk to'ldi), u kesib tashlanadi: qayta qo'shilganda ikki marta chiqmaydi."""
    for k, p in enumerate(d["parts"]):
        path = os.path.join(folder, "p%03d.ts" % k)
        if "bytes" in p and os.path.exists(path) and os.path.getsize(path) > p["bytes"]:
            with open(path, "r+b") as f:
                f.truncate(p["bytes"])


def finish(folder):
    """Yozilgan bo'laklar -> video(lar) navbatda. Yarmida uzilsa, qaytadan bajarsa bo'ladi: papka faqat oxirida o'chadi."""
    try:
        with open(os.path.join(folder, "info.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        shutil.rmtree(folder, ignore_errors=True)
        return
    if d.get("vid"):                                       # oldingi urinish videoni navbatga qo'yib ulgurgan, papkani o'chira olmagan
        con = c.db()
        try:
            if not con.execute("SELECT 1 FROM videos WHERE id=?", (d["vid"],)).fetchone() and os.path.exists(c.source_path(d["vid"])):
                size = os.path.getsize(c.source_path(d["vid"]))
                con.execute("INSERT INTO videos(id,title,filename,size,received,status,created,queued) VALUES(?,?,?,?,?,'queued',?,?)",
                            (d["vid"], d["name"], d["name"] + ".mkv", size, size, time.time(), time.time()))
            if con.execute("SELECT 1 FROM videos WHERE id=?", (d["vid"],)).fetchone():
                shutil.rmtree(folder, ignore_errors=True)
                return
        finally:
            con.close()
    trim(folder, d)
    groups = []
    for k, p in enumerate(d["parts"]):
        path = os.path.join(folder, "p%03d.ts" % k)
        if p["secs"] >= 1 and os.path.exists(path):
            if not groups or groups[-1][0] != p["kind"]:
                groups.append((p["kind"], []))
            groups[-1][1].append(path)
    when, out = time.strftime("%Y-%m-%d %H.%M", time.localtime(d["at"])), os.path.join(folder, "tayyor.mkv")
    if groups:
        # Tasvir turi o'zgarmagan bo'lsa, bo'laklar siqilmasdan ulanadi. O'zgargan bo'lsa (masalan, OBS uzilib, zaxira manba ko'rsatilgan), hammasi bitta
        # o'lchamga keltirilib, bitta video bo'ladi: tomoshabin ko'rgan efir bo'linib ketmaydi
        joined = []
        for i, (_, paths) in enumerate(groups):
            joined.append(os.path.join(folder, "qism%d.mkv" % i) if len(groups) > 1 else out)
            if not os.path.exists(joined[-1]):
                c.write_text(os.path.join(folder, "list.txt"), "".join("file '%s'\n" % p for p in paths))
                if not run_quiet(folder, ["-fflags", "+genpts", "-f", "concat", "-safe", "0", "-i", os.path.join(folder, "list.txt"),
                                          "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-f", "matroska", joined[-1] + ".yarim"]):
                    return
                os.replace(joined[-1] + ".yarim", joined[-1])
        if len(groups) > 1 and not merge(folder, joined, [k for k, _ in groups], out):
            return
        vid, now, size = d.get("vid") or c.new_id(), time.time(), os.path.getsize(out)
        name = d.get("name") or "%s %s" % (d["title"], when)
        if not d.get("vid"):                               # raqami oldindan yoziladi: shundan keyin uzilsa, qayta urinishda ikkinchi video paydo bo'lmaydi
            d["vid"], d["name"] = vid, name
            c.write_text(os.path.join(folder, "info.json"), json.dumps(d))
        os.replace(out, c.source_path(vid))
        con = c.db()
        try:
            con.execute("INSERT INTO videos(id,title,filename,size,received,status,created,queued) VALUES(?,?,?,?,?,'queued',?,?)", (vid, name, name + ".mkv", size, size, now, now))
        finally:
            con.close()
        print("Recording is ready: %s, %d s" % (vid, d["secs"]), flush=True)
    shutil.rmtree(folder, ignore_errors=True)


def run_quiet(folder, args):
    p = subprocess.run(["nice", "-n", "10", "ffmpeg", "-nostdin", "-y", "-loglevel", "error"] + args, capture_output=True, text=True, errors="replace")
    if p.returncode:
        print("Recording %s: %s" % (os.path.basename(folder), p.stderr[-400:]), flush=True)
        os.rename(folder, folder + ".xato")                # yozuv yo'qolmaydi: qo'lda ko'rib chiqsa bo'ladi
    return not p.returncode


def merge(folder, parts, kinds, out):
    """Har xil tasvirli qismlar -> bitta video. O'lchami eng kattasiniki, kadr tezligi 30 dan oshmaydi. Sifat yuqori turadi: keyin baribir videodek tayyorlanadi."""
    w, h = max(k[2] for k in kinds), max(k[3] for k in kinds)
    w, h = worker.even(w), worker.even(h)
    args, chain = [], []
    for i, p in enumerate(parts):
        args += ["-i", p]
        sound = "[%d:a:0]aresample=48000,aformat=channel_layouts=stereo[a%d];" % (i, i) if kinds[i][4] else "anullsrc=r=48000:cl=stereo,atrim=duration=%.3f[a%d];" % (probe_secs(p), i)
        chain.append("[%d:v:0]scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v%d];%s" % (i, w, h, w, h, i, sound))
    graph = "".join(chain) + "".join("[v%d][a%d]" % (i, i) for i in range(len(parts))) + "concat=n=%d:v=1:a=1[v][a]" % len(parts)
    if not run_quiet(folder, args + ["-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                                     "-c:a", "aac", "-b:a", "192k", "-f", "matroska", out + ".yarim"]):
        return False
    os.replace(out + ".yarim", out)
    return True


def probe_secs(path):
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip())
    except ValueError:
        return 0.0


def space():
    """Yozish uchun diskda joy bormi: videolarni tayyorlashga ham qolsin."""
    d = shutil.disk_usage(c.DATA)
    return d.free > max(5e9, d.total * 0.05)


# ---- bitta kanal ------------------------------------------------------------------

class Channel(threading.Thread):
    def __init__(self, row, settings):
        super().__init__(daemon=True)
        self.id, self.ver, self.title = row["id"], row["version"], row["title"]
        self.sources, self.qualities, self.back = json.loads(row["sources"]), json.loads(row["qualities"]), row["back"]
        self.asis, self.settings, self.record, self.rec = bool(row["asis"]), settings, bool(row["record"]) and not talk.starts(row) and not talk.ended(row), None
        ev = talk.read(row)
        self.begins = ev["at"] if ev["on"] else 0
        self.over = bool(talk.ended(row))                  # boshlovchi vebinarni tugatgan              # vebinar vaqti: tayyor videolar shu lahzadan birinchisidan boshlanadi va bir marta ko'rsatiladi
        self.key = row["key"]
        self.quit, self.proc, self.tail = threading.Event(), None, collections.deque(maxlen=25)
        self.state = {"state": "wait", "source": 0, "since": 0, "error": "", "levels": [], "info": None, "drops": 0, "slow": False}
        self.known = {}                                    # manba -> look() natijasi: qayta ulanganda vaqt ketmaydi
        self.stale = set()                                 # shu natija bilan ulanib ko'rilgan, lekin o'xshamagan: keyingi safar qaytadan qaraladi
        self.home_ok = 0

    def programme(self, con, r, now):
        """Tayyor videolar ro'yxati bazadan yangilanadi: serialga qism qo'shilsa ham, video o'chirilsa ham."""
        self.listed, self.playlist = now, r["playlist"]
        if any(s["url"] == "list" for s in self.sources):
            self.items, self.zone = schedule.expand(con, r["playlist"])
            if self.begins:                                # vebinarda ro'yxat boshlanish vaqtidan ketma-ket bir marta: alohida soatlar e'tiborga olinmaydi
                self.items = [dict(x, at=None) for x in self.items]

    def log(self, *x):
        print("Channel %s:" % self.id, *x, flush=True)

    def set(self, **k):
        self.state = dict(self.state, **k)

    def folder(self):
        """Orqaga qaytarib bo'ladigan kanal diskda, qolganlari xotirada turadi."""
        path = os.path.join(DIR, self.id)
        if self.back or not roomy(len(self.qualities) + 1):
            if os.path.islink(path):
                os.remove(path)
            os.makedirs(path, mode=0o750, exist_ok=True)
            return path
        real = os.path.join(SHM, self.id)
        os.makedirs(real, mode=0o750, exist_ok=True)
        if os.path.islink(path) and os.readlink(path) == real:
            return real
        if os.path.islink(path):
            os.remove(path)
        elif os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        os.symlink(real, path)
        return real

    def run(self):
        n, bad = min(self.state["source"], len(self.sources) - 1), 0
        while not self.quit.is_set():
            s, t0, played, note = self.sources[n], time.time(), 0, ""
            self.set(state="wait" if not self.state["since"] else self.state["state"], source=n)
            try:
                played = self.play(n, s)
                error = MUTE
            except Bad as e:
                error, note = str(e), e.detail
            except Exception as e:                         # bitta kanaldagi kutilmagan xato boshqalarini to'xtatmaydi
                error = STUCK
                self.log(repr(e))
            if self.quit.is_set():
                break
            if played < 0:                                 # asosiy manba tiklandi
                self.log("back to the main source")
                n, bad = 0, 0
                continue
            if (n, error) != self.said:                    # har urinishda bir xil gap takrorlanmaydi
                self.said = n, error
                self.log("source %d (%s): %s" % (n + 1, place(s["url"]), error), "| " + self.last_words(note) if self.tail or note else "")
            if played > 30:
                self.set(drops=self.state["drops"] + 1)
                bad = 0
                if time.time() - t0 > 30 and played > 60:  # bir lahzalik uzilish: avval shu manbaning o'zi
                    self.set(state="again", error=error)
                    continue
            bad += 1
            # Bitta ulanishdan ortig'ini qabul qilmaydigan manba ham bor: tekshirgandan keyin darhol yana ulanib bo'lmaydi. Unda oldingi tekshiruv natijasi bilan ulaniladi
            key = json.dumps(s)
            if key in self.stale or played:
                self.known.pop(key, None)
                self.stale.discard(key)
            elif key in self.known:
                self.stale.add(key)
            seen = list(self.state.get("sources") or [""] * len(self.sources))
            seen[n] = error
            self.set(sources=seen)
            if error in (WAITING, EMPTY, SOON, ENDED):
                # OBS to'xtatilgan yoki ro'yxat hali bo'sh: qisqa uzilish emas, efir tugagan
                self.set(**({"state": "again", "error": error} if error not in (SOON, ENDED) and self.live() and time.time() - self.state["fresh"] < 25 else {"state": "wait", "error": "", "since": 0}))
            else:
                self.set(state="again" if self.live() else "bad", error=error)
            n = (n + 1) % len(self.sources)
            if bad >= len(self.sources):
                self.quit.wait(1.5 if any(x["url"] in ("push", "list") for x in self.sources) else min(30, 2 ** min(5, bad // len(self.sources))))
        self.kill()
        if self.rec:
            self.rec.close()

    def keep(self, tape, info, level, now):
        """Yozish yoqilgan bo'lsa, yangi bo'laklar yozuvga ham qo'shiladi. Boshlash, to'xtatish va tugatish ham shu yerda."""
        if self.rec and self.rec.info["seen"] < now - PAUSE:                       # uzoq uzilgan: u yozuv allaqachon videoga aylantirilyapti
            self.rec.close()
            self.rec = None
        if self.rec and (not self.record or self.rec.info["secs"] > LONGEST or not space()):
            self.done(self.rec)
        if self.record and not self.rec:
            old = [x for x in recordings(self.id) if x.info["seen"] > now - PAUSE]
            if old:
                self.rec = old[-1]
            elif space():
                self.rec = Recorder.begin(self.id, self.title, tape.last - 1)        # hozirgina kelgan bo'lakdan boshlab
        if self.rec:
            self.rec.take(tape, [level["copy"], info["codec"] if level["copy"] else "h264", level["w"], level["h"], sound(info, level) if info["a"] is not None else "", info["ch"] if sings(info, level) else 2], now)
        self.set(rec={"at": self.rec.info["at"], "secs": round(self.rec.info["secs"]), "size": self.rec.info["size"]} if self.rec else None, full=self.record and not self.rec)

    def done(self, rec):
        rec.close()
        self.rec = None
        os.rename(rec.folder, rec.folder + ".tugadi")      # shundan keyin unga hech narsa qo'shilmaydi

    def live(self):
        return bool(self.state["since"]) and time.time() - self.state.get("fresh", 0) < OLD

    def last_words(self, note=""):
        text = " / ".join((note.strip().splitlines() or list(self.tail))[-3:])
        return re.sub(r"[a-z]+://[^\s'\"]+", lambda m: place(m.group(0)), text)[-400:]

    def play(self, n, s):
        """Manbani uzilguncha ko'rsatadi. -> necha soniya ko'rsatdi; -1 – asosiy manbaga qaytish kerak"""
        if s["url"] == "list":
            return self.play_list(n)
        key, push = json.dumps(s), s["url"] == "push"
        if push:
            kind = ingest.sender(self.id, self.key)
            if not kind:
                raise Bad(WAITING)
            s = {"url": ingest.reading(self.id, self.key, kind)}
            info = look(s)
            info["phone"] = kind == "webrtc"
        else:
            info = self.known.get(key) or look(s)
            self.known[key] = info
        levels = plan(info, self.qualities, self.asis)
        card = gpu.chosen(self.settings) if not all(l["copy"] for l in levels) else None
        folder = self.folder()
        tape = Tape(folder, [l["dir"] for l in levels], self.back)
        run = tape.space(0, [l["dir"] for l in own(levels)])
        tape.begin(run, {l["dir"]: "v%d" % l["same"] for l in levels if l.get("same") is not None})
        self.counted, self.wrote = tape.last, 0
        self.tail.clear()
        self.proc = self.launch(command(s, info, levels, run, "veryfast", card))
        seen, first, checked = time.time(), 0, time.time()
        made, mark, late = 0, None, 0
        self.home_ok = 0
        try:
            while not self.quit.wait(0.4):
                now = time.time()
                if tape.collect(now):
                    seen = now
                    if not first:
                        first = now
                        self.log("on air from source %d (%s), %dp%s" % (n + 1, place(s["url"]), levels[0]["q"], "" if levels[0]["copy"] else ", converted" + (" on " + card["kind"] if card else "")))
                    self.aired(n, tape, info, levels, folder, now)
                    # O'girish jonli efirga yetishyaptimi: har yarim daqiqada tayyor bo'lgan soniyalar o'tgan vaqt bilan solishtiriladi
                    made += sum(x["s"][0] for x in tape.parts if x["n"] > self.counted)
                    self.counted = tape.last
                    mark = mark or (now, made)
                    if now - mark[0] > 30:
                        behind = made - mark[1] < (now - mark[0]) * 0.93 and not all(l["copy"] for l in levels) and os.getloadavg()[0] > (os.cpu_count() or 1) * 0.9
                        late, mark = late + 1 if behind else 0, (now, made)
                        self.set(slow=late >= 2)
                if self.proc.poll() is not None:
                    tape.collect()
                    if not first:
                        said = " ".join(self.tail)
                        raise Bad(STUCK if BROKE.search(said) else why(said))
                    return now - first
                if now - seen > (max(SILENT, 2.5 * tape.target) if first else FIRST):
                    if not first:
                        raise Bad(GONE)
                    return seen - first
                checked = self.homing(n, checked, now)
                if self.home_ok >= 2:
                    return -1
        finally:
            self.kill()
        return time.time() - first if first else 0

    def launch(self, cmd):
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
        threading.Thread(target=self.hear, args=(p,), daemon=True).start()
        return p

    def homing(self, n, checked, now):
        """Zaxiradan ko'rsatilayotganda asosiy manba tekshirib turiladi. -> oxirgi tekshirilgan vaqt"""
        if n and now - checked > (4 if self.sources[0]["url"] in ("push", "list") else HOME):
            threading.Thread(target=self.ask_home, daemon=True).start()
            return now
        return checked

    def aired(self, n, tape, info, levels, folder, now):
        """Ro'yxatga yangi bo'lak qo'shildi: holat, rasm, sifatlar ro'yxati, yozuv."""
        fresh = not self.wrote
        if fresh or now - self.wrote > 60:
            c.write_text(os.path.join(folder, "master.m3u8"), master(tape, info, levels))
            self.wrote = now
        if fresh:
            self.set(error="", since=self.state["since"] or now, info={k: info[k] for k in ("codec", "w", "h", "fps", "acodec", "ch", "laced")})
            threading.Thread(target=self.others, args=(n,), daemon=True).start()
        if fresh or now - self.shot > 60:
            self.snap(folder)
        try:
            self.keep(tape, info, levels[0], now)
        except OSError as e:                               # disk to'lgan: efir to'xtamaydi
            self.log("the recording stopped:", e)
        self.set(state="on", fresh=now, levels=[{k: l.get(k) for k in ("q", "w", "h", "fps", "avg", "copy")} for l in own(levels)], window=round(sum(x["s"][0] for x in tape.parts)), target=tape.target)

    def outgoing(self):
        """Ijtimoiy tarmoqlarga: (tasvir turi yoki None – bir xil o'lchamga siqiladi, o'lchami). Bir manbadan kelayotgan H.264 siqilmaydi.
        Zaxira manbasi bor kanal doim siqiladi: zaxiraga o'tganda tarmoqqa ketayotgan oqim uzilmaydi."""
        l = self.state["levels"][0]
        copy = l["copy"] and len(self.sources) == 1 and self.sources[0]["url"] != "list" and self.state.get("target", 99) <= 8
        return [l["w"], l["h"], l["fps"]] if copy else None, (1920, 1080, 5000) if l["q"] >= 1080 else (1280, 720, 3200)

    # ---- tayyor videolardan 24/7 kanal ----
    items, zone, wrote = (), "UTC", 0                      # items: schedule.expand natijasi, asosiy oqim yangilab turadi

    def reel(self, x):
        """Videoning kanalga beriladigan fayllari: (har bir sifatga qaysi ro'yxat, ovozi). Fayllari faqat node'da bo'lsa, o'sha yerdan olinadi."""
        r = x["row"]
        ready = [l["q"] for l in json.loads(r["levels"])]
        base = os.path.join(c.HLS, r["id"])
        if not r["local"]:
            con = c.db()
            try:
                near = [h for h in cluster.holders(con, r["id"], r["version"]) if cluster.online(h, time.time())]
            finally:
                con.close()
            if not near:
                raise Bad(GONE)
            base = cluster.base_url(near[0], r["id"], r["version"], x["dur"] / 3600 + 6, "n0live")
        want = [ready[0]] + [next((q for q in ready if q <= w), ready[-1]) for w in sorted({int(q) for q in self.qualities}, reverse=True)]
        audio = [a for a in json.loads(r["audio"]) if not a.get("hidden")] or json.loads(r["audio"])
        a = next((a for a in audio if a.get("default")), audio[0] if audio else None)
        return ["%s/v%d/index.m3u8" % (base, q) for q in want], a and ("%s/a%d/index.m3u8" % (base, a["n"]), a.get("ch") or 2)

    def face(self):
        """Tomoshabinga aytiladigan sifatlar: videolarda har xil bo'lsa ham kanal davomida bitta ro'yxat."""
        top = max((json.loads(x["row"]["levels"])[0] for x in self.items), key=lambda l: l["q"])
        qs = [top["q"]] + sorted({int(q) for q in self.qualities}, reverse=True)
        return [{"dir": "v%d" % k, "q": q, "w": worker.even(q * 16 / 9), "h": q, "fps": round(float(top.get("fps") or 25), 3), "copy": True} for k, q in enumerate(qs)]

    def upcoming(self, items, i, begun):
        """Teledastur: keyingilari. Vebinarda ro'yxat bir marta, shuning uchun oxiridan keyingisi yo'q."""
        out = schedule.ahead(items, i, begun, self.zone, 40)[1:]
        return [x for x in out if x["at"] < self.begins + sum(y["dur"] for y in items) - 1] if self.begins else out

    def play_list(self, n):
        """Ro'yxatdagi videolar ketma-ket, soat bo'yicha. Har biri vaqtidan LEAD soniya oldin tayyorlana boshlaydi, shuning uchun orasida uzilish bo'lmaydi."""
        if not self.items:
            raise Bad(EMPTY)
        file, folder, levels = os.path.join(DIR, "list-%s.json" % self.id), self.folder(), self.face()
        info = {"v": 0, "a": 1, "codec": "h264", "w": levels[0]["w"], "h": levels[0]["h"], "fps": levels[0]["fps"], "laced": False, "profile": "High",
                "level": 51 if levels[0]["q"] > 1080 or levels[0]["fps"] > 31 else 40, "acodec": "aac", "aprof": "LC", "ch": 2}
        tape = Tape(folder, [l["dir"] for l in levels], self.back)
        try:
            with open(file, encoding="utf-8") as f:
                last = json.load(f)
        except (OSError, ValueError):
            last = None
        count, first, checked, bad, old = 0, 0, time.time(), 0, None              # old: tugayotgan video, oxirgi bo'lagi olinguncha turadi
        self.tail.clear()
        self.home_ok = self.wrote = 0
        if self.over:
            raise Bad(ENDED)
        if self.begins:                                    # vebinar: vaqti kelguncha hech narsa ko'rsatilmaydi, so'ng birinchi videodan
            if time.time() + LEAD < self.begins:
                raise Bad(SOON)
            if time.time() >= self.begins + sum(x["dur"] for x in self.items):
                raise Bad(ENDED)
            last = {"v": self.items[0]["v"], "i": 0, "begun": self.begins}
        i, begun = schedule.place(self.items, last, time.time() + LEAD, self.zone)
        try:
            while not self.quit.is_set():
                items, now = self.items, time.time()
                if not items:
                    raise Bad(EMPTY)
                if self.begins and begun >= self.begins + sum(x["dur"] for x in items) - 1:     # ro'yxat oxirigacha ko'rsatildi: efir tugaydi
                    t1 = time.time()
                    while old and old.poll() is None and time.time() - t1 < LEAD + 6 and not self.quit.wait(0.2):
                        if tape.collect():
                            self.aired(n, tape, info, levels, folder, time.time())
                    if old and tape.collect():
                        self.aired(n, tape, info, levels, folder, time.time())
                    self.log("the webinar list was shown to the end")
                    raise Bad(ENDED)
                if i >= len(items) or now + LEAD - begun > items[i]["dur"]:          # xizmat to'xtab turgan yoki ro'yxat qisqargan
                    i, begun = schedule.place(items, {"v": items[i]["v"], "i": i, "begun": begun} if i < len(items) else None, now + LEAD, self.zone)
                x, count, late = items[i], count + 1, now + LEAD - begun
                end = schedule.step(items, i, begun, self.zone)[0]
                c.write_text(file, json.dumps({"v": x["v"], "i": i, "begun": begun}))
                self.set(now={"v": x["v"], "title": x["title"], "at": int(begun), "end": int(end)}, next=self.upcoming(items, i, begun))
                proc, run, twin, offset = None, "", {}, self.cutting(x, late) if late > 3 else 0
                try:
                    paths, sound = self.reel(x)
                    twin = {"v%d" % k: "v%d" % paths.index(p) for k, p in enumerate(paths) if paths.index(p) < k}
                    mine = [("v%d" % k, p) for k, p in enumerate(paths) if "v%d" % k not in twin]
                    run = tape.space(count % 2, [d for d, _ in mine])
                    proc = self.launch(film(mine, sound, offset, run))
                except (Bad, OSError, ValueError, KeyError, IndexError) as e:
                    self.log("video %s: %r" % (x["v"], e))
                if old:                                    # oldingisining oxirgi bo'lagi
                    t1 = time.time()
                    while old.poll() is None and time.time() - t1 < 4 and not self.quit.wait(0.1):
                        pass
                    self.stop(old)
                    if tape.collect():
                        self.aired(n, tape, info, levels, folder, time.time())
                old, self.proc = None, proc
                tape.begin(run, twin)
                got, seen = 0, time.time()
                while proc and not self.quit.wait(0.3):
                    now, before = time.time(), tape.last
                    if tape.collect(now):
                        got += sum(p["s"][0] for p in tape.parts if p["n"] > before)
                        seen = now
                        if not first:
                            first = now
                            self.log("on air from source %d (videos), %d in the list" % (n + 1, len(items)))
                        self.aired(n, tape, info, levels, folder, now)
                    if self.items is not items:            # ro'yxat o'zgardi: keyingisi yangisidan olinadi, belgilangan soat ham
                        items = self.items
                        i = min((k for k, y in enumerate(items) if y["v"] == x["v"]), key=lambda k: abs(k - i), default=-1)
                        if i >= 0:
                            end = schedule.step(items, i, begun, self.zone)[0]
                            self.set(now=dict(self.state["now"], end=int(end)), next=self.upcoming(items, i, begun))
                    if now + LEAD >= end - 0.3 or proc.poll() is not None or now - seen > 25:
                        break
                    checked = self.homing(n, checked, now)
                    if self.home_ok >= 2:
                        return -1
                if self.quit.is_set():
                    break
                now = time.time()
                if proc and (now + LEAD >= end - 0.3 or got > x["dur"] - offset - 15):
                    bad, old = 0, proc
                else:                                      # ochilmadi yoki yarmida uzildi: keyingisiga o'tiladi
                    self.log("video %s was skipped" % x["v"], "| " + self.last_words() if self.tail else "")
                    self.stop(proc)
                    bad, end = bad + 1, now + LEAD
                    if bad >= max(3, len(items)):
                        raise Bad(STUCK)
                    if self.quit.wait(min(bad, 5)):
                        break
                if not items:
                    raise Bad(EMPTY)
                # Ko'rsatilayotgani ro'yxatdan olib tashlangan bo'lsa (-1), yangi ro'yxat boshidan davom etadi
                i = schedule.after(items, i) if i < 0 or bad else schedule.step(items, i, begun, self.zone)[1]
                begun = end
        finally:
            self.stop(old)
            self.kill()
        return time.time() - first if first else 0

    def cutting(self, x, late):
        """Videoning o'rtasidan boshlash: shu vaqtdagi bo'lak boshi, kesish aniq kalit kadrdan bo'lsin."""
        path, at = os.path.join(c.HLS, x["v"], "v%d" % json.loads(x["row"]["levels"])[0]["q"], "index.m3u8"), 0.0
        try:
            with open(path, encoding="utf-8") as f:
                for secs in re.findall(r"#EXTINF:([\d.]+)", f.read()):
                    if at + float(secs) > late:
                        break
                    at += float(secs)
        except OSError:
            at = late // 6 * 6
        return min(at, max(0, x["dur"] - 6))

    def hear(self, p):
        for line in iter(p.stderr.readline, b""):
            self.tail.append(line.decode("utf-8", "replace").strip()[:500])

    def others(self, n):
        """Zaxira manbalar oldindan ko'rib qo'yiladi: kerak bo'lganda darhol o'tiladi, ishlamasa, panelda ko'rinadi."""
        out = list(self.state.get("sources") or [""] * len(self.sources))
        out[n] = ""
        for i, s in enumerate(self.sources):
            key = json.dumps(s)
            if s["url"] in ("push", "list"):
                out[i] = ""
            elif i != n and not self.quit.is_set() and key not in self.known:
                try:
                    self.known[key], out[i] = look(s), ""
                except (Bad, OSError) as e:
                    out[i] = str(e) if isinstance(e, Bad) else GONE
        self.set(sources=out)

    def ask_home(self):
        """Asosiy manba tiklandimi? Ikki marta ketma-ket ochilsa, qaytiladi."""
        if self.sources[0]["url"] == "push":
            self.home_ok = self.home_ok + 1 if ingest.sender(self.id, self.key) else 0
            return
        if self.sources[0]["url"] == "list":
            self.home_ok = self.home_ok + 1 if self.items else 0
            return
        try:
            self.known[json.dumps(self.sources[0])] = look(self.sources[0])
            self.home_ok += 1
        except (Bad, OSError):
            self.home_ok = 0

    shot, said = 0, None

    def snap(self, folder):
        """Efirdan rasm: ro'yxatda va player ochilguncha ko'rinadi."""
        self.shot = time.time()

        def go():
            try:
                names = sorted((x for x in os.listdir(os.path.join(folder, "v0")) if re.fullmatch(r"\d+\.ts", x)), key=lambda x: int(x[:-3]))
                tmp = os.path.join(folder, "poster.new.jpg")
                subprocess.run(["nice", "-n", "10", "ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", os.path.join(folder, "v0", names[-1]), "-frames:v", "1",
                                "-vf", "scale='min(960,iw)':-2", "-q:v", "5", tmp], timeout=30, stderr=subprocess.DEVNULL)
                if os.path.getsize(tmp):
                    os.replace(tmp, os.path.join(folder, "poster.jpg"))
            except (OSError, IndexError, subprocess.SubprocessError):
                pass
        threading.Thread(target=go, daemon=True).start()

    def kill(self):
        p, self.proc = self.proc, None
        self.stop(p)

    def stop(self, p):
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


PAUSE = 300                                # efir shuncha uzilib tursa, yozuv tugagan hisoblanadi


def recordings(vid=None, own=True):
    """Tugallanmagan yozuvlar. own=False – faqat ko'rish uchun (tozalash oqimi): fayllarga tegilmaydi."""
    out = []
    for name in sorted(os.listdir(REC)) if os.path.isdir(REC) else []:
        if re.fullmatch(r"[a-z0-9]+-\d+", name) and (not vid or name.startswith(vid + "-")):
            try:
                out.append(Recorder(os.path.join(REC, name), own))
            except (OSError, ValueError):
                try:                                      # yangi yozuvning info.json i hali yozilmagan bo'lishi mumkin: faqat eskisi buzuq deb olinadi
                    young = os.path.getmtime(os.path.join(REC, name)) > time.time() - 60
                except OSError:
                    young = True
                if not young:
                    shutil.rmtree(os.path.join(REC, name), ignore_errors=True)
    return out


def tidy_recordings(known, stop):
    """Alohida oqim: efiri tugagan, to'xtatilgan yoki kanali o'chirilgan yozuvlar videoga aylantiriladi."""
    while not stop.wait(3):
        try:
            for r in recordings(own=False):
                row = known["rows"].get(r.info["id"])
                if not row or not row["active"] or not row["record"] or r.info["seen"] < time.time() - PAUSE:
                    if r.info["seen"] < time.time() - 8:           # kanal oqimi oxirgi bo'lagini yozib ulgursin
                        os.rename(r.folder, r.folder + ".tugadi")
            for name in sorted(os.listdir(REC)):
                if name.endswith(".tugadi"):
                    finish(os.path.join(REC, name))
        except Exception as e:
            print("Recordings:", repr(e), flush=True)


def roomy(levels):
    """Xotiradagi diskda shu kanalga joy bormi: bir necha daqiqalik bo'lak va tizim uchun zaxira."""
    try:
        d = shutil.disk_usage(os.path.dirname(SHM))
    except OSError:
        return False
    return d.free > 300e6 + levels * 60e6


# ---- xizmat -----------------------------------------------------------------------

def state():
    """Kanallarning hozirgi holati {kanal: {...}}. Xizmat javob bermayotgan bo'lsa, bo'sh."""
    try:
        with open(STATE, encoding="utf-8") as f:
            d = json.load(f)
        return d["channels"] if d["at"] > time.time() - 20 else {}
    except (OSError, ValueError, KeyError):
        return {}


def alive():
    """Xizmat ishlab turibdimi: holat fayli har 5 soniyada yangilanadi."""
    try:
        return os.stat(STATE).st_mtime > time.time() - 20
    except OSError:
        return False


def on_air(st, now=None):
    """Tomoshabinga ko'rsatadigan narsa bormi. Qisqa uzilishda ha: player zaxirasini ko'rsatib, davomini kutib turadi."""
    return bool(st) and st.get("state") in ("on", "again") and (now or time.time()) - st.get("fresh", 0) < OLD


SINCE = (1, 26, 0)                         # shu versiyadan boshlab node jonli kanalni ham uzata oladi


def able(n):
    return c.version_key((json.loads(n["info"] or "{}")).get("version")) >= SINCE


def row(r, st):
    """Kanal cluster uchun video ko'rinishida: bo'laklari faqat panel serverida, node'lar kesh bo'lib uzatadi."""
    return {"id": r["id"], "version": r["version"], "local": 1, "levels": json.dumps(st["levels"])}


def source(con, vid, node_id, main_url):
    """Node kanalni qayerdan olishi. None – bunday kanal yo'q yoki o'chirilgan."""
    r = con.execute("SELECT * FROM channels WHERE id=? AND active=1", (vid,)).fetchone()
    text = r and master_text(vid)
    if not text or not main_url:
        return None
    return {"version": r["version"], "rev": "", "size": 0, "master": text, "hevc": "", "live": True, "rate": 0, "from": "main",
            "base": main_url + c.hls_base(vid, r["version"], 6, "n" + (node_id or "main")[:10])}


def master_text(vid):
    try:
        with open(os.path.join(DIR, vid, "master.m3u8"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def drop(vid):
    path = os.path.join(DIR, vid)
    if os.path.islink(path):
        os.remove(path)
    shutil.rmtree(path, ignore_errors=True)
    shutil.rmtree(os.path.join(SHM, vid), ignore_errors=True)


def main():
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    c.init()
    for d in (DIR, SHM, REC):
        os.makedirs(d, mode=0o750, exist_ok=True)
    con, channels, told, gone, before, known = c.db(), {}, 0, {}, state(), {}
    tidy, door, pushers, room = None, ingest.Ingest(DIR, c.server_ip), {}, kit.Kit(DIR, c.server_ip)
    while not stop.wait(1):
        try:
            rows = {r["id"]: r for r in con.execute("SELECT * FROM channels")}
            settings = c.get_settings(con)
        except Exception as e:                             # baza band: kanallar ishlayveradi
            print("Channels were not read:", e, flush=True)
            continue
        known["rows"], now = rows, time.time()
        door.tick(rows.values())
        room.tick(rows.values())
        tidy = tidy or threading.Thread(target=tidy_recordings, args=(known, stop), daemon=True)
        if not tidy.is_alive():
            tidy.start()
        for vid, ch in list(channels.items()):
            r = rows.get(vid)
            if r and ingest.wants(r):                      # qabul qilish holati panelda: dastur ishlamasa yoki kalit noto'g'ri bo'lsa, sababi ko'rinadi
                bad, tried = door.health(), door.guard.refused.get(vid)
                ch.set(inbox={"error": bad, "said": door.said if bad == ingest.FALLING else "", "refused": [round(tried[0]), tried[1]] if tried and now - tried[0] < 900 else None})
            if r and kit.wants(r):                         # vebinar mehmonlari dasturining holati
                ch.set(guests={"error": room.health(), "said": room.said if room.health() == kit.FALLING else ""})
            if r:                                          # bular uchun kanal qayta ulanmaydi
                ch.record, ch.title = bool(r["record"]) and not talk.starts(r, now) and not talk.ended(r), r["title"]      # vebinar boshlanmaguncha va tugagach yozilmaydi
                if now - ch.listed > 10 or ch.playlist != r["playlist"]:
                    ch.programme(con, r, now)
            if not r or not r["active"] or ch.sign != sign(r) or not ch.is_alive():
                ch.quit.set()
                ch.join(6)
                if r and ch.sign[0] == r["version"]:       # faqat manbalari almashdi: efir ko'rinib turadi, birinchi manbadan boshlanadi
                    before[vid] = dict(ch.state, source=0)
                del channels[vid]
        for vid, r in rows.items():
            if r["active"] and vid not in channels:
                ch = channels[vid] = Channel(r, settings)
                ch.programme(con, r, now)
                ch.sign, was = sign(r), before.pop(vid, None)
                if on_air(was):                            # xizmat qayta ishga tushdi: tomoshabinlar uchun efir uzilmagan
                    ch.set(state="again", **{k: was[k] for k in ("since", "fresh", "levels", "info", "source") if k in was})
                ch.start()
        for vid in set(channels) | set(pushers):
            ch = channels.get(vid)
            xs = [x for x in json.loads(rows[vid]["pushes"] or "[]") if x["on"]] if ch and vid in rows else []
            if not xs and vid not in pushers:
                continue
            p, on = pushers.setdefault(vid, push.Pusher(vid)), bool(ch and ch.state["levels"] and on_air(ch.state) and not talk.starts(rows[vid], now) and not talk.ended(rows[vid]))
            kind, size = ch.outgoing() if on else (None, None)
            try:
                p.tick(xs, on, os.path.join(DIR, vid, "v0", "index.m3u8"), kind, size, gpu.chosen(settings) if on and kind is None else None)
            except OSError as e:
                print("Channel %s: networks:" % vid, e, flush=True)
            if ch:
                ch.set(pushes=p.told())
            if not xs:
                pushers.pop(vid).stop()
        for vid in set(os.listdir(DIR)) | set(os.listdir(SHM)):
            if c.valid_name(vid) and len(vid) == 10 and vid not in channels:       # o'chirilgan kanal: hozir ko'rib turganlar bo'lagini olib ulgursin
                if now - gone.setdefault(vid, now) > 20:
                    drop(vid)
                    gone.pop(vid)
            else:
                gone.pop(vid, None)
        d = {vid: ch.state for vid, ch in channels.items()}
        if now - told > 4 or d != getattr(main, "last", None):
            told, main.last = now, d
            c.write_text(STATE, json.dumps({"at": now, "channels": d}))
    for p in pushers.values():
        p.stop()
    for ch in channels.values():
        ch.quit.set()
    for ch in channels.values():
        ch.join(6)
    door.stop()


def sign(r):
    """Shu narsalar o'zgarsa, kanal qayta ulanadi. Nomi yoki rasmi o'zgarsa, yo'q. Tayyor videolar kanalida vebinar vaqti ham: dastur shundan hisoblanadi."""
    ev = talk.read(r)
    begins = (ev["at"], bool(talk.ended(r))) if ev["on"] and any(s["url"] == "list" for s in json.loads(r["sources"])) else 0
    return r["version"], r["sources"], r["qualities"], r["back"], r["asis"], r["key"], begins


if __name__ == "__main__":
    main()
