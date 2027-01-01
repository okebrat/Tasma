"""Konvertor: navbatdagi videolarni HLS (m3u8) ga tayyorlaydi."""
import array
import json
import math
import os
import re
import shutil
import signal
import struct
import subprocess
import tempfile
import threading
import time
from fractions import Fraction

import cluster
import common as c
import edges
import fetch
import gpu
import intro
import p2p
import parts
import pics
import subs
import i18n
from langs import CODE, NAMES

SEG = 6  # bo'lak uzunligi, soniya

# nominal balandlik -> eng yuqori bitreyt (kbit/s)
RATES = [(2160, 16000), (1440, 9000), (1080, 5000), (720, 2800),
         (576, 1900), (480, 1400), (360, 800), (240, 400), (144, 250)]
STANDARD = [4320, 2160, 1440, 1080, 720, 576, 480, 360, 240, 144]


class Bad(Exception):
    """Foydalanuvchiga ko'rsatiladigan xato."""


class Full(Bad):
    """Diskda joy tugadi: boshqa usulda urinishning foydasi yo'q."""


class Killed(Bad):
    """ffmpeg tizim tomonidan majburan to'xtatildi (odatda xotira yetmaydi)."""


class Cancelled(Exception):
    pass


class Stopping(BaseException):
    """Xizmat to'xtatilyapti: server o'chirilyapti yoki yangilanyapti."""


# ---- faylni o'rganish -------------------------------------------------------

def ffprobe(path, *extra):
    p = subprocess.run(["ffprobe", "-v", "error", "-of", "json",
                        "-analyzeduration", "50M", "-probesize", "50M",
                        "-show_format", "-show_streams", *extra, path],
                       capture_output=True, text=True, errors="replace")
    try:
        data = json.loads(p.stdout or "{}")
    except ValueError:
        data = {}
    if p.returncode or not data.get("streams"):
        raise Bad("This file did not open as a video. It may be damaged or not fully uploaded.")
    return data


def frac(text):
    try:
        v = Fraction(text or "0")
        return v if v > 0 else None
    except (ValueError, ZeroDivisionError):
        return None


def pick_fps(st):
    avg, base = frac(st.get("avg_frame_rate")), frac(st.get("r_frame_rate"))
    fps = avg or base or Fraction(25)
    if avg and base and base <= 61 and abs(base - avg) / avg < Fraction(1, 10):
        fps = base
    while fps > 61:
        fps = fps / 2
    if fps < 5:
        fps = Fraction(max(1, math.ceil(fps)))
    return fps.limit_denominator(1001)


def even(x):
    return max(2, int(round(x / 2.0)) * 2)


def analyse(path):
    data = ffprobe(path)
    video, audio = None, []
    for st in data["streams"]:
        kind = st.get("codec_type")
        disp = st.get("disposition") or {}
        if kind == "video" and not video and not disp.get("attached_pic") and st.get("width"):
            video = st
        elif kind == "audio" and st.get("codec_name") and int(st.get("channels") or 0) > 0:
            audio.append(st)
    if not video:
        raise Bad("There is no picture in the file, only sound or other data.")

    w, h = int(video["width"]), int(video["height"])
    sar = frac((video.get("sample_aspect_ratio") or "1:1").replace(":", "/")) or Fraction(1)
    if Fraction(1, 5) < sar < 5:
        w = float(w * sar)
    rot = (video.get("tags") or {}).get("rotate", 0)
    for sd in video.get("side_data_list") or []:
        rot = sd.get("rotation", rot)
    if int(float(rot)) % 180:
        w, h = h, w

    duration = 0.0
    for v in ((data.get("format") or {}).get("duration"), video.get("duration")):
        try:
            duration = float(v)
            break
        except (TypeError, ValueError):
            pass
    return {"video": video, "audio": audio, "w": w, "h": h, "turned": bool(int(float(rot)) % 360),
            "square": abs(sar - 1) < Fraction(1, 50),   # 852x480 da 640:639 bo'ladi, ko'zga bilinmaydi
            "format": (data.get("format") or {}).get("format_name", ""),
            "start": float((data.get("format") or {}).get("start_time") or 0),
            "fps": pick_fps(video), "duration": duration}


def nominal(w, h):
    """1920x800 ham 1080p hisoblanadi (keng ekranli filmlar)."""
    long, short = max(w, h), min(w, h)
    n = max(short, long * 9 / 16.0)
    for s in STANDARD:
        if abs(n - s) / s < 0.06:
            return s
    return int(n / 10.0 + 0.49) * 10 or even(n)


def plan_levels(info, qualities):
    top = nominal(info["w"], info["h"])
    qs = [top] + sorted((q for q in set(qualities) if q <= top * 0.87), reverse=True)
    out = []
    for q in qs:
        k = 1.0 if q == top else q / float(top)
        out.append({"q": q, "w": even(info["w"] * k), "h": even(info["h"] * k)})
    return out


def max_rate(q, fps):
    r = next((r for n, r in RATES if q >= n), 250)
    return int(r * (1.4 if fps > 31 else 1))


DENSER = {"hevc": 1.6, "av1": 1.8, "vp9": 1.4}        # bir xil sifat uchun H.264 shuncha marta ko'p bitreyt oladi


def fair_rate(info, l):
    """Asl fayl sifatini shu o'lchamda saqlashga yetadigan o'rtacha bitreyt (kbit/s), 0 – asl bitreyt noma'lum.

    Kadr kichraygani sari har bir nuqtaga ko'proq bit kerak bo'ladi, shuning uchun daraja 1 emas, 0,75.
    """
    part = min(1.0, l["w"] * l["h"] / float(info["w"] * info["h"]))
    return (info.get("rate") or 0) * DENSER.get(info["video"].get("codec_name"), 1) * part ** 0.75 * 1.15 / 1000


def tune(src, out, info, levels, preset, lite=False, on_progress=lambda p: None, card=None):
    """Har bir sifatning siqish darajasi va eng yuqori bitreyti: {sifat: (crf, kbit/s)}.

    Asl fayl past bitreytli bo'lsa, odatdagi daraja undan ham og'ir nusxa beradi, tasviri esa yaxshilanmaydi. Shuning uchun
    filmning besh joyidan qisqa namuna kodlanadi va daraja o'rtacha bitreyt fair_rate atrofida chiqadigan qilib tanlanadi.
    """
    best = gpu.base(card)
    plan, low = {l["q"]: (best, max_rate(l["q"], info["fps"])) for l in levels}, []
    for l in levels:
        fair, top = fair_rate(info, l), max_rate(l["q"], info["fps"])
        if fair and fair < top:
            plan[l["q"]] = (best, int(max(150, min(top, fair * 2.5))))
            low.append(l)
    if not low or card and card.get("mode") == "VBR":      # bu usulda daraja yo'q, bitreytning o'zi beriladi
        return plan
    size, secs, long = dict.fromkeys([l["q"] for l in low], 0), 0.0, info["duration"] > 60
    folder = os.path.join(out, "namuna")
    try:
        for part in (0.08, 0.27, 0.46, 0.65, 0.84) if long else (0,):
            for group in [[l] for l in low] if lite else [low]:
                shutil.rmtree(folder, ignore_errors=True)
                os.makedirs(folder)
                cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", "-stats_period", "2",
                       *gpu.before(card), *(["-threads", "2"] if lite else []), "-ss", "%.2f" % (part * info["duration"]), "-t", "4" if long else "12", "-i", src,
                       "-filter_complex", graph(info, group, card=card)]
                for l in group:
                    cmd += ["-map", "[v%d]" % l["q"], *gpu.args(card, preset, best, 0, lite),
                            "-g", str(int(info["fps"] * SEG)), "-f", "h264", os.path.join(folder, "%d.264" % l["q"])]
                run_ffmpeg(cmd, 0, lambda p: on_progress(0))
                for l in group:
                    size[l["q"]] += os.path.getsize(os.path.join(folder, "%d.264" % l["q"]))
            secs += 4 if long else min(12, info["duration"] or 12)
    except Killed:
        raise
    except (Bad, OSError) as e:                       # namuna olinmasa, chegaraning o'zi qoladi
        print("Sample not taken:", e, flush=True)
        return {l["q"]: (best, int(max(150, min(plan[l["q"]][1], fair_rate(info, l) * 1.3))) if l in low else plan[l["q"]][1]) for l in levels}
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    for l in low:
        over = size[l["q"]] * 8 / 1000 / secs / fair_rate(info, l)
        if over > 1:                                  # daraja shuncha oshsa, bitreyt taxminan ikki barobar kamayadi
            plan[l["q"]] = (round(min(best + 12, best + 5.5 * math.log2(over)), 1), plan[l["q"]][1])
    print("Original bitrate %d kbit/s, compression: %s" % (info["rate"] / 1000, ", ".join("%dp %s" % (l["q"], plan[l["q"]][0]) for l in levels)), flush=True)
    return plan


def source_rate(src, info):
    """Asl tasvir bitreyti (bit/s), 0 – bilib bo'lmadi."""
    v = info["video"]
    tags = {k.lower(): x for k, x in (v.get("tags") or {}).items()}
    for x in (v.get("bit_rate"), tags.get("bps"), tags.get("bps-eng")):
        if str(x or "").isdigit() and int(x) > 0:
            return int(x)
    if not info["duration"] or not os.path.isfile(src):
        return 0
    sound = sum(int(a["bit_rate"]) if str(a.get("bit_rate") or "").isdigit() else 192000 for a in info["audio"])
    total = os.path.getsize(src) * 8 / info["duration"]
    return int(max(total * 0.5, total - sound))


WIDER = 900                                          # 7.1 nusxaning papkasi: a900, a901, ...
WIDE = "aresample=async=1:first_pts=0,aformat=channel_layouts=7.1"


def plan_audio(streams, default_lang, tongue="en"):
    out, used = [], set()
    for n, st in enumerate(streams):
        tags = {k.lower(): v for k, v in (st.get("tags") or {}).items()}
        raw = re.split(r"[-_]", (tags.get("language") or "").strip().lower())[0]
        lang = CODE.get(raw, "" if raw in ("", "und", "unk", "mul", "zxx", "mis") else raw)
        title = (tags.get("title") or "").strip()[:60]
        name = NAMES.get(lang, lang.upper())
        if title and name and title.lower() != name.lower():
            name = "%s (%s)" % (name, title)
        name = name or title or i18n.tr("Audio %d" % (n + 1), tongue)
        base, k = name, 2
        while name in used:
            name, k = "%s %d" % (base, k), k + 1
        used.add(name)
        # 5.1 ovoz 5.1 holicha qoladi: stereo qurilma uni ijro paytida o'zi qo'shib oladi
        ch = 6 if int(st["channels"]) >= 5 else 2
        out.append({"n": n, "index": st["index"], "lang": lang, "name": name, "default": False, "ch": ch, "wide": int(st["channels"]) >= 8,
                    "copy": st.get("codec_name") == "aac" and st.get("profile") == "LC" and str(st.get("sample_rate")) in ("44100", "48000")
                    and (int(st["channels"]) <= 2 or st.get("channel_layout") == "5.1"),
                    "flag": bool((st.get("disposition") or {}).get("default"))})
    if out:
        pick = next((a for a in out if default_lang and a["lang"] == default_lang), None) \
            or next((a for a in out if a["flag"]), out[0])
        pick["default"] = True
    for a in out:
        a.pop("flag")
    return out


# ---- qayta kodlamasdan bo'laklash ---------------------------------------------

GOOD_TIMES = ("matroska", "mov", "mpegts", "flv")   # AVI va VOB da kadr vaqtlari ishonchsiz


CODECS = {"hevc": "H.265 (HEVC)", "av1": "AV1", "vp9": "VP9", "vp8": "VP8", "mpeg4": "MPEG-4", "mpeg2video": "MPEG-2", "vc1": "VC-1", "wmv3": "WMV", "prores": "ProRes"}


def why_not(src, info, levels):
    """Asl sifat nega qayta kodlanishi kerakligi. Bo'sh matn: H.264, brauzerlar shundayligicha ocha oladi, qayta kodlash shart emas."""
    v = info["video"]
    name = v.get("codec_name") or "?"
    if name != "h264":
        return "The file is in %s format, which does not open on every device." % CODECS.get(name, name.upper())
    if v.get("pix_fmt") != "yuv420p" or v.get("profile") not in ("Constrained Baseline", "Baseline", "Main", "High"):
        return "The file uses a kind of H.264 that browsers do not open (%s, %s)." % (v.get("profile") or "?", v.get("pix_fmt") or "?")
    fps = float(frac(v.get("avg_frame_rate")) or 0)   # fayldagi "level" yozuviga qaralmaydi: 4K 50/60 kadrda u 5.2, qayta kodlansa ham shunday chiqadi
    if fps > 61 or v["width"] * v["height"] > 4096 * 2304:
        return "The frame rate or size of the file is too large for browsers (%sx%s, %d frames)." % (v["width"], v["height"], round(fps))
    if info["turned"] or not info["square"] or v["width"] % 2 or v["height"] % 2:
        return "The picture is rotated or has unusual proportions (%sx%s, pixel %s)." % (v["width"], v["height"], v.get("sample_aspect_ratio") or "1:1")
    if v.get("field_order", "progressive") not in ("progressive", "unknown"):
        return "The picture is interlaced and has to be smoothed."
    if not any(f in info["format"] for f in GOOD_TIMES):
        return "This type of file (%s) has no exact frame times." % info["format"].split(",")[0]
    found = packets(src, info)
    if not found:
        return "The frame times in the file are broken."
    info["first"], gap, rate = found
    info["rate"] = int(rate)
    if gap > SEG * 2.5:                               # vaqtni surish sekin bo'lardi
        return "Key frames in the file are too rare (up to %d seconds apart); served as is, seeking would freeze." % round(gap)
    if rate >= max_rate(levels[0]["q"], info["fps"]) * 1000 * 2:
        return "The file is too heavy (%d Mbit/s); served as is, it would fill the channel." % round(rate / 1e6)
    return ""


def packets(src, info):
    """(tasvir fayl boshidan qancha keyin boshlanadi, kalit kadrlar orasidagi eng katta vaqt, bitreyt). Fayl faqat o'qiladi, dekodlanmaydi."""
    v = info["video"]
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", str(v["index"]), "-show_entries",
                        "packet=pts_time,size,flags", "-of", "csv=p=0", src], capture_output=True, text=True, errors="replace")
    size, keys, first, last = 0, [], None, None
    for line in p.stdout.splitlines():
        try:
            t, b, flags = line.split(",")[:3]
            t = float(t)
            size += int(b)
        except ValueError:
            return None                               # vaqti yo'q kadr bor
        first, last = t if first is None else min(first, t), t if last is None else max(last, t)
        if "K" in flags:
            keys.append(t)
    if p.returncode or not keys or last - first < 1:
        return None
    marks = [first] + sorted(keys) + [last]
    return first - info["start"], max(b - a for a, b in zip(marks, marks[1:])), size * 8 / (last - first)


# ---- HEVC (H.265) faylni asl holicha uzatish -----------------------------------
# Faqat yuklangan faylning o'zi HEVC bo'lsa. Tasvir qayta kodlanmaydi; H.264 nusxa HEVC'ni ocholmaydigan qurilmalar uchun qoladi.

RANGES = {"smpte2084": "PQ", "arib-std-b67": "HLG"}    # HDR10 va HLG
TS_DELAY = 1.4                                         # ffmpeg .ts fayllarga qo'shadigan kechikish; .m4s ham shunga tenglanadi


def hevc_problem(src, info):
    """Brauzerlar bu HEVC'ni shundayligicha ocha olmasa, sababi; ocha olsa, bo'sh matn."""
    v = info["video"]
    if v.get("pix_fmt") not in ("yuv420p", "yuv420p10le") or v.get("profile") not in ("Main", "Main 10"):
        return "Browsers cannot open this kind of HEVC (%s, %s)." % (v.get("profile") or "unknown", v.get("pix_fmt") or "unknown")
    if any(s.get("dv_profile") == 5 for s in v.get("side_data_list") or []):
        return "Dolby Vision profile 5 shows wrong colours on ordinary screens."
    if info["turned"] or not info["square"] or v.get("field_order", "progressive") not in ("progressive", "unknown"):
        return "The picture is rotated, stretched or interlaced: it cannot be served unchanged."
    if v["width"] % 2 or v["height"] % 2 or not any(f in info["format"] for f in GOOD_TIMES):
        return "This type of file (%s) does not suit it." % info["format"]
    found = packets(src, info)
    if not found:
        return "The frame times in the file are missing or broken."
    return "Key frames are too rare (one in %d seconds): seeking would not work." % found[1] if found[1] > SEG * 5 else ""


def boxes(data, at=0, end=None):
    """MP4 bo'laklari: (nomi, boshi, ichi boshlanadigan joy, oxiri)."""
    end = len(data) if end is None else end
    while at + 8 <= end:
        size, name = struct.unpack(">I4s", data[at:at + 8])
        body = at + 8
        if size == 1:
            size, body = struct.unpack(">Q", data[body:body + 8])[0], body + 8
        size = size or end - at
        if size < 8 or at + size > end:
            return
        yield name, at, body, at + size
        at += size


def box(data, path, at=0, end=None):
    for name, start, body, stop in boxes(data, at, end):
        if name == path[0]:
            return (start, body, stop) if len(path) == 1 else box(data, path[1:], body, stop)
    return None


def line_up(folder):
    """.m4s ichidagi vaqtlarni .ts fayllarnikiga tenglaydi, kodek qatorini qaytaradi.

    ffmpeg boshlanish vaqtini faqat init.mp4 dagi tahrir ro'yxatiga (edts) yozadi, playerlar esa uni o'qimaydi:
    tasvir ovozdan 2,4 soniya ajralib qolardi. Shuning uchun vaqt har bir bo'lakning o'ziga yoziladi.
    """
    path = os.path.join(folder, "init.mp4")
    with open(path, "rb") as f:
        init = bytearray(f.read())
    _, at, _ = box(init, [b"moov", b"trak", b"mdia", b"mdhd"])
    scale = struct.unpack(">I", init[at + (20 if init[at] else 12):][:4])[0]
    _, at, _ = box(init, [b"moov", b"mvhd"])
    movie = struct.unpack(">I", init[at + (20 if init[at] else 12):][:4])[0]
    delay = media = 0
    edits = box(init, [b"moov", b"trak", b"edts"])
    if edits:
        _, at, _ = box(init, [b"moov", b"trak", b"edts", b"elst"])
        row = ">QqI" if init[at] else ">IiI"
        for n in range(struct.unpack(">I", init[at + 4:at + 8])[0]):
            took, start, _ = struct.unpack_from(row, init, at + 8 + n * struct.calcsize(row))
            if start < 0:
                delay += took
            else:
                media = start
        init[edits[0] + 4:edits[0] + 8] = b"free"
        with open(path, "wb") as f:
            f.write(init)
    move = round((delay / movie + TS_DELAY) * scale) - media
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".m4s"):
            continue
        with open(os.path.join(folder, name), "r+b") as f:
            at = 0
            while True:                                       # mdat o'qilmaydi: faqat sarlavhalar
                f.seek(at)
                head = f.read(16)
                if len(head) < 8:
                    break
                size, kind = struct.unpack(">I4s", head[:8])
                size = struct.unpack(">Q", head[8:16])[0] if size == 1 else size
                if kind == b"sidx":                           # eski vaqtlar yozilgan, player uchun shart emas
                    f.seek(at + 4)
                    f.write(b"free")
                elif kind == b"moof":
                    f.seek(at)
                    moof = f.read(size)
                    _, body, _ = box(moof, [b"moof", b"traf", b"tfdt"])
                    kind = ">Q" if moof[body] else ">I"
                    t = struct.unpack_from(kind, moof, body + 4)[0] + move
                    f.seek(at + body + 4)
                    f.write(struct.pack(kind, max(0, t)))
                if size < 8:
                    break
                at += size
    k = init.find(b"hvcC") + 4
    if k < 4:
        raise Bad("The HEVC header was not found.")
    space, tier, prof = init[k + 1] >> 6, init[k + 1] >> 5 & 1, init[k + 1] & 31
    compat = int("{:032b}".format(struct.unpack(">I", init[k + 2:k + 6])[0])[::-1], 2)
    limits = bytes(init[k + 6:k + 12]).rstrip(b"\0")
    return "hvc1.%s%d.%X.%s%d%s" % (("", "A", "B", "C")[space], prof, compat, "HL"[not tier], init[k + 12], "".join(".%X" % b for b in limits))


def keep_hevc(src, out, info, q, on_progress=lambda p: None):
    """Asl HEVC tasvirni qayta kodlamasdan bo'laklaydi. (bazaga yoziladigan matn, hajm) qaytaradi; bo'lmasa, matnda sababi."""
    if info["video"].get("codec_name") != "hevc":
        return "", 0
    folder = os.path.join(out, "h%d" % q)
    try:
        problem = hevc_problem(src, info)
        if problem:
            raise Bad(problem)
        os.makedirs(folder)
        run_ffmpeg(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", "-stats_period", "2",
                    "-analyzeduration", "50M", "-probesize", "50M", "-fflags", "+genpts", "-i", src,
                    "-map", "0:%d" % info["video"]["index"], "-c:v", "copy", "-tag:v", "hvc1", "-output_ts_offset", "1",
                    "-max_muxing_queue_size", "9999", "-map_metadata", "-1", "-map_chapters", "-1",
                    "-f", "hls", "-hls_time", str(SEG), "-hls_playlist_type", "vod", "-hls_list_size", "0", "-hls_flags", "independent_segments",
                    "-hls_segment_type", "fmp4", "-hls_fmp4_init_filename", "init.mp4",
                    "-hls_segment_filename", os.path.join(folder, "%05d.m4s"), os.path.join(folder, "index.m3u8"),
                    # .ts faylda boshlanish vaqti ishlatilgan yo'laklarga qarab olinadi: ovozlar ham hisobga kirsin
                    *[x for a in info["audio"] for x in ("-map", "0:%d" % a["index"])], *(["-c", "copy", "-f", "null", "-"] if info["audio"] else [])],
                   info["duration"], lambda p: on_progress(0))
        codec = line_up(folder)
        if not healthy(folder, info["duration"], 2):
            raise Bad("The copy did not come out in full: part of the file may be damaged.")
        peak, avg, _, size = measure(folder)
    except (Bad, OSError, TypeError, struct.error) as e:
        shutil.rmtree(folder, ignore_errors=True)
        print("HEVC not added as is:", e, flush=True)
        return json.dumps({"error": str(e) if isinstance(e, Bad) else "The file could not be split."}, ensure_ascii=False), 0
    print("HEVC added as is", codec, flush=True)
    v = info["video"]
    return json.dumps({"q": q, "w": int(v["width"]), "h": int(v["height"]), "fps": float(info["fps"]), "codec": codec,
                       "range": RANGES.get(v.get("color_transfer"), ""), "peak": peak, "avg": avg}), size


# ---- ffmpeg -----------------------------------------------------------------

def cut_times(folder, first, fps):
    """Nusxalangan sifat bo'laklari qayerda boshlanadi: qolgan sifatlar ham aynan shu joylarda bo'linadi."""
    t, out = first, []
    with open(os.path.join(folder, "index.m3u8")) as f:
        for line in f:
            if line.startswith("#EXTINF:"):
                t += float(line[8:].split(",")[0])
                out.append("%.4f" % max(0, t - 0.5 / float(fps)))   # yarim kadr oldin: eng yaqin kadr tanlanadi
    return out[:-1] or ["0"]


def grid(folder, first, fps):
    """Ochiq turgan sifatning bo'lak chegaralari: cut_times ro'yxati, bir tekis bo'lsa None, bilib bo'lmasa False."""
    if first is not None:
        return cut_times(folder, first, fps)
    with open(os.path.join(folder, "index.m3u8")) as f:
        secs = [float(x[8:].split(",")[0]) for x in f if x.startswith("#EXTINF:")]
    return None if all(abs(s - SEG) < 0.15 for s in secs[:-1]) else False


def graph(info, levels, late=0, card=None):
    """Asl tasvirdan hamma sifatga: qatorlarni yig'ish, kadr tezligi, HDR, o'lcham."""
    v, fps = info["video"], info["fps"]
    chain = []
    if v.get("field_order") in ("tt", "bb", "tb", "bt"):
        chain.append("bwdif=mode=send_frame:deint=interlaced")
    # start_time=0: tasvir ovozdan kech boshlansa ham sinxron saqlanadi
    if late:                                          # davom ettirilganda kirish oldinroqdan ochiladi, ortig'i shu yerda tashlanadi
        chain.append("setpts=PTS-%.6f/TB" % late)
    chain.append("fps=%s:start_time=0" % fps)
    if v.get("color_transfer") in ("smpte2084", "arib-std-b67"):  # HDR -> oddiy ekran
        chain.append("zscale=tin=%s:min=bt2020nc:pin=bt2020:rin=tv:t=linear:npl=100,format=gbrpf32le,"
                     "zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
                     "zscale=t=bt709:m=bt709:r=tv" % v["color_transfer"])
    elif v.get("color_space", "unknown") in ("unknown", "reserved") and nominal(info["w"], info["h"]) >= 720:
        chain.append("setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709")
    chain.append("split=%d%s" % (len(levels), "".join("[s%d]" % l["q"] for l in levels)))
    out = ["[0:%d]%s" % (v["index"], ",".join(chain))]
    for l in levels:
        out.append("[s%d]scale=%d:%d:flags=bicubic,setsar=1,%s[v%d]"
                     % (l["q"], l["w"], l["h"], gpu.last(card), l["q"]))
    return ";".join(out)


def build_cmd(src, out, info, levels, audio, preset, copy=False, lite=False, cuts=None, begin=None, card=None):
    """begin: (nechta bo'lak tayyor, davomi qaysi kadrdan, undan keyingi chegaralar) – sifatlar kodlanayotganda."""
    v, fps = info["video"], info["fps"]
    n, at, marks = begin or (0, 0, [])
    late, seek, off = 1 if n else 0, info.get("shift") or 0, 1 + at / float(fps)      # bir soniya oldindan ochiladi: chegaradagi kadr yo'q bo'lsa, undan oldingisi turadi
    if n:
        cuts = ["%.4f" % ((x - at - 0.5) / float(fps)) for x in marks] or ["0"]
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
           "-progress", "pipe:1", "-stats_period", "2",
           *(gpu.before(card) if levels and not copy else []), "-analyzeduration", "50M", "-probesize", "50M", "-fflags", "+genpts"] + (["-threads", "2"] if lite else []) + [
           # tayyor sifatning o'zidan olinganda uning vaqti asl fayldagidek suriladi
           *(["-ss", "%.6f" % max(0, at / float(fps) - late - seek)] if n else ["-itsoffset", "%.6f" % seek] if seek else []), "-i", src] + (
               [] if copy or not levels else ["-filter_complex", graph(info, levels, late, card)])

    def hls(folder, seg=SEG):
        os.makedirs(os.path.join(out, folder), exist_ok=True)
        # Umumiy 1 soniyalik siljish: busiz B-kadrlar sabab tasvir ovozdan ~80 ms kech qoladi
        return ["-output_ts_offset", "%.6f" % off, "-max_muxing_queue_size", "9999", "-map_metadata", "-1", "-map_chapters", "-1",
                "-f", "hls", "-hls_time", str(seg), "-hls_playlist_type", "event" if begin and folder[0] == "v" else "vod", *(["-start_number", str(n)] if n else []),
                "-hls_list_size", "0", "-hls_flags", "independent_segments",
                "-hls_segment_filename", os.path.join(out, folder, "%05d.ts"),
                os.path.join(out, folder, "index.m3u8")]

    if copy and levels:
        cmd += ["-map", "0:%d" % v["index"], "-c:v", "copy"] + hls("v%d" % levels[0]["q"])
    for l in [] if copy else levels:
        crf, rate = (info.get("plan") or {}).get(l["q"]) or (gpu.base(card), max_rate(l["q"], fps))
        cmd += ["-map", "[v%d]" % l["q"], *gpu.args(card, preset, crf, rate, lite),
                # cuts berilsa, kalit kadr faqat o'sha joylarda bo'ladi va har biridan yangi bo'lak boshlanadi
                "-g", str(int(fps * (64 if cuts else SEG * 2))), *(["-keyint_min", str(int(fps * 32))] if cuts else []),
                "-force_key_frames", ",".join(cuts) if cuts else "expr:gte(t,n_forced*%d)" % SEG] + hls("v%d" % l["q"], 0.1 if cuts else SEG)
    for a in audio:
        cmd += ["-map", "0:%d" % a["index"]] + (["-c:a", "copy"] if copy and levels and a["copy"] else [
            "-c:a", "aac", "-b:a", "384k" if a["ch"] == 6 else "160k", "-ac", str(a["ch"]), "-ar", "48000", "-af", "aresample=async=1:first_pts=0"]) + hls("a%d" % a["n"])
        if a["wide"]:                                     # 7.1 alohida papkada: player uni faqat 8 kanalli qurilmada so'raydi
            cmd += ["-map", "0:%d" % a["index"], "-c:a", "aac", "-b:a", "512k", "-ar", "48000", "-af", WIDE] + hls("a%d" % (WIDER + a["n"]))
    return cmd


def run_ffmpeg(cmd, duration, on_progress):
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, text=True)
        try:
            for line in p.stdout:
                m = re.match(r"out_time_us=(\d+)", line)
                if m:
                    done = int(m.group(1)) / 1e6
                    on_progress(min(0.99, done / duration) if duration else 0)
        except BaseException:
            p.kill()
            p.wait()
            raise
        p.stdout.close()
        code = p.wait()
        err.seek(0, 2)
        err.seek(max(0, err.tell() - 3000))
        tail = err.read().decode("utf-8", "replace").strip()
    if code:
        if "No space left" in tail:
            raise Full(NO_ROOM)
        if code in (-9, 137):
            raise Killed("The server ran out of memory. Reduce the number of qualities in the settings or get a more powerful server.")
        raise Bad("Conversion stopped: " + (tail.splitlines()[-1][:300] if tail else "code %s" % code))


def measure(folder):
    """Bo'laklar hajmidan eng yuqori va o'rtacha bitreytni hisoblaydi."""
    peak = total = 0
    secs, dur = 0.0, None
    with open(os.path.join(folder, "index.m3u8")) as f:
        for line in f:
            line = line.strip()
            if line.startswith("#EXTINF:"):
                dur = float(line[8:].split(",")[0])
            elif line and not line.startswith("#"):
                size = os.path.getsize(os.path.join(folder, line))
                total += size
                secs += dur
                if dur >= 1 or not peak:
                    peak = max(peak, size * 8 / max(dur, 0.5))
    if not secs:
        raise Bad("The video came out empty: there are no readable frames in the file.")
    return int(peak), int(total * 8 / secs), secs, total


def healthy(folder, duration, part=5):
    """Qayta kodlanmagan natija to'liqmi va boshi hamda o'rtasi xatosiz dekodlanadimi?"""
    secs = measure(folder)[2]
    if duration and abs(secs - duration) > max(3, duration * 0.02):
        return False
    for at in (0, secs / 2):
        p = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.2f" % at, "-i", os.path.join(folder, "index.m3u8"),
                            "-t", str(part), "-f", "null", "-"], capture_output=True, text=True, errors="replace")
        if p.returncode or "error while decoding" in p.stderr or "Invalid data" in p.stderr:
            return False
    return True


def video_codec(folder):
    st = ffprobe(os.path.join(folder, "00000.ts"), "-select_streams", "v:0")["streams"][0]
    prof = {"High": "6400", "Main": "4D40", "Constrained Baseline": "42C0", "Baseline": "4200"}.get(st.get("profile"), "6400")
    return "avc1.%s%02X" % (prof, int(st.get("level") or 40))


def make_poster(folder, secs, target, box=None):
    """Videoning besh joyidan kadr olinadi va eng tiniq, tafsiloti ko'pi qoladi: qorong'i yoki bir xil rangli kadr chiqmasin."""
    best, tmp = 0, target + ".new.jpg"
    cut = "crop=iw*%s:ih*%s:iw*%s:ih*%s," % (box[2], box[3], box[0], box[1]) if box else ""
    for part in (0.06, 0.15, 0.28, 0.42, 0.6):
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", "%.2f" % (secs * part),
                        "-i", os.path.join(folder, "index.m3u8"), "-frames:v", "1",
                        "-vf", cut + "scale='min(1280,iw)':-2,thumbnail=24", "-q:v", "4", tmp])
        size = os.path.getsize(tmp) if os.path.exists(tmp) else 0     # bir xil sifatda tafsilot ko'p bo'lsa, fayl katta chiqadi
        if size > best:
            best = size
            os.replace(tmp, target)
    if os.path.exists(tmp):
        os.remove(tmp)


def tight(levels):
    """Hamma sifatni birdaniga tayyorlashga bo'sh xotira yetmaydimi? (MB, o'lchovlarga zaxira bilan)"""
    try:
        with open("/proc/meminfo") as f:
            free = next(int(x.split()[1]) for x in f if x.startswith("MemAvailable:")) / 1024
    except (OSError, StopIteration, ValueError):
        return False
    pixels = sum(l["w"] * l["h"] for l in levels) / 1e6
    return 200 + pixels * 110 * (1 + (os.cpu_count() or 1) / 8) > free


def fresh(folder):
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)


NO_ROOM = "The disk is full. Delete videos you do not need and try again."
LAST_ROOM = 300 << 20    # shundan kam qolsa, baza ham yozolmay qolishi mumkin: ish to'xtaydi


def room_for(need):
    """Tayyor nusxa taxminan asl fayldek joy oladi. Sig'maydigan ish boshlanmaydi: yarmida to'xtaguncha diskni to'ldirib qo'yardi."""
    free = shutil.disk_usage(c.HLS).free
    if need * 0.95 + LAST_ROOM > free:
        raise Full("Not enough disk space: processing needs about %.1f GB, %.1f GB is free. Free some space and try again." % (need / 1024 ** 3, free / 1024 ** 3))


def copy_top(src, out, info, levels, audio, on_progress=lambda p: None):
    """Asl sifatni qayta kodlamasdan bo'laklaydi, ovozlarni ham tayyorlaydi. Bunday qilib bo'lmasa, False."""
    info["why"] = why_not(src, info, levels)
    if info["why"]:
        print("Re-encoding:", info["why"], flush=True)
        return False
    room_for(os.path.getsize(src) if os.path.isfile(src) else 0)
    try:
        run_ffmpeg(build_cmd(src, out, info, levels[:1], audio, "", copy=True), info["duration"], on_progress)
        if not healthy(os.path.join(out, "v%d" % levels[0]["q"]), info["duration"]):
            info["why"] = "Some parts of the file are damaged, so it could not be served as is."
            return False
    except Full:                                      # disk to'lgan: qayta kodlash ham soatlab ishlab, shu yerga kelib to'xtardi
        raise
    except (Bad, OSError) as e:
        if isinstance(e, OSError) and e.errno == 28:
            raise Full(NO_ROOM)
        print("Failed without re-encoding:", e, flush=True)
        info["why"] = "The file could not be split as is."
        return False
    levels[0].update(w=int(info["video"]["width"]), h=int(info["video"]["height"]), first=info["first"])
    print("Original quality copied, encoding: " + ", ".join("%dp" % l["q"] for l in levels[1:]) if levels[1:]
          else "Not re-encoded, only split into pieces", flush=True)
    return True


def encode(src, out, info, levels, audio, preset, lite=False, on_progress=lambda p: None, cuts=None, keep=None, card=None):
    """Videokarta bo'lsa, avval o'shanda. U yarmida ishlamay qolsa yoki natijasi chala chiqsa, ish boshidan protsessorda qilinadi:
    ikki xil siquvchining bo'laklari bitta sifatda aralashsa, ba'zi qurilmalar o'tish joyida qotib qoladi."""
    if card:
        try:
            compress(src, out, info, levels, audio, preset, lite, on_progress, cuts, keep, card)
            if all(healthy(os.path.join(out, "v%d" % l["q"]), info["duration"], 2) for l in levels):
                return
            raise Bad("The copy did not come out in full: part of the file may be damaged.")
        except (Full, Killed):
            raise
        except Bad as e:
            print("The graphics card failed, converting on the processor:", e, flush=True)
            c.write_text(gpu.ASK, "")                 # karta qayta tekshiriladi: buzilgan bo'lsa, keyingi videoda ishlatilmaydi
        for name in ["v%d" % l["q"] for l in levels] + ["a%d" % n for a in audio for n in (a["n"], WIDER + a["n"])]:
            shutil.rmtree(os.path.join(out, name), ignore_errors=True)
    compress(src, out, info, levels, audio, preset, lite, on_progress, cuts, keep)


def compress(src, out, info, levels, audio, preset, lite=False, on_progress=lambda p: None, cuts=None, keep=None, card=None):
    """Sifatlarni kodlaydi. keep: yarmida uzilsa ham qoladigan papka, keyingi safar ish o'sha yerdagi bo'laklardan davom etadi."""
    info["rate"] = info.get("rate") or source_rate(src, info)
    home, fps = keep or out, info["fps"]
    marks = parts.edges(cuts, fps, info["duration"], SEG)
    st = os.stat(src)
    note = parts.begin(home, json.dumps([st.st_size, int(st.st_mtime), str(fps), info["w"], info["h"], info["turned"], info.get("shift") or 0, len(marks), marks[-1:], bool(cuts)] + ([card["kind"], card.get("mode")] if card else []))) if keep else {}
    # Boshqa turdagi fayllarda aniq kadrga o'tib bo'lmaydi, ular boshidan kodlanadi
    exact = bool(keep) and any(x in info["format"] for x in ("matroska", "mov", "hls"))
    box, cost = lambda l: os.path.join(home, "v%d" % l["q"]), lambda l: l["w"] * l["h"] + info["w"] * info["h"] * 0.25
    have, whole = {}, sum(cost(l) for l in levels) or 1

    def look_back():
        """Har bir sifatdan nechta bo'lak tayyor: have[sifat] = (soni, tugaganmi)."""
        for l in levels:
            old, end = parts.gather(box(l)) if exact else ([], False)
            n = len(old) if end else parts.usable(old[:-1], marks, fps)
            have[l["q"]] = (n, end)
            if not end:
                parts.cut(box(l), old[:n]) if n else shutil.rmtree(box(l), ignore_errors=True)

    def share(l):
        n, end = have[l["q"]]
        return cost(l) * (1 if end else min(1, marks[n - 1] / float(fps) / info["duration"]) if n and info["duration"] else 0)

    def run(lite):
        look_back()
        n = sum(x[0] for x in have.values())
        if n:
            print("Resuming: " + ", ".join("%dp %s" % (q, "ready" if x[1] else "piece %d/%d" % (x[0], len(marks))) for q, x in have.items()), flush=True)
        if keep:
            note["seen"] = parts.ready(home)
        if levels and not all(str(l["q"]) in note.get("plan", {}) for l in levels):
            note["plan"] = {str(q): x for q, x in tune(src, out, info, levels, preset, lite, on_progress if not n else lambda p: on_progress(0), card).items()}
        info["plan"] = {int(q): tuple(x) for q, x in note.get("plan", {}).items()}
        if keep:
            parts.save(os.path.join(home, parts.NOTE), note)
        left, groups = [l for l in levels if not have[l["q"]][1]], []
        for l in left:                                # tejamli usulda sifatlar bittadan: sekinroq, lekin xotira kam ketadi
            near = not lite and next((g for g in groups if abs(have[g[0]["q"]][0] - have[l["q"]][0]) < 5), None)
            groups.append([l]) if not near else near.append(l)
        sound = audio if not note.get("audio") else []
        for name in ["a%d" % a["n"] for a in sound] + ["a%d" % (WIDER + a["n"]) for a in sound if a["wide"]]:
            shutil.rmtree(os.path.join(home, name), ignore_errors=True)
        together = len(groups) == 1 and not lite and not n
        big = 1.0 if together or not sound else 0.96
        for g in groups:
            start = min(have[l["q"]][0] for l in g)
            for l in g:
                if have[l["q"]][0] > start:
                    parts.cut(box(l), parts.gather(box(l))[0][:start])
                    have[l["q"]] = (start, False)
            base, more = sum(share(l) for l in levels) / whole * big, sum(cost(l) - share(l) for l in g) / whole * big
            at = marks[start - 1] if start else 0
            run_ffmpeg(build_cmd(src, home, info, g, sound if together else [], preset, lite=lite, cuts=cuts, begin=(start, at, marks[start:]), card=card),
                       (info["duration"] or 0) - at / float(fps), lambda p: on_progress(min(0.99, base + more * p)))
            for l in g:
                parts.close(box(l))
                have[l["q"]] = (0, True)
        if sound and not together:
            run_ffmpeg(build_cmd(src, home, info, [], sound, preset, lite=lite), info["duration"], lambda p: on_progress(min(0.99, big + 0.04 * p)))
        if sound and keep:
            note["audio"] = True
            parts.save(os.path.join(home, parts.NOTE), note)

    lite = lite or (not card and len(levels) > 1 and tight(levels))
    try:
        run(lite)
    except Killed:
        if lite:
            raise
        print("Out of memory, continuing in the economical way", flush=True)
        run(True)
    if keep:
        for name in os.listdir(home):
            if re.fullmatch(r"[va]\d+", name):
                shutil.rmtree(os.path.join(out, name), ignore_errors=True)
                os.rename(os.path.join(home, name), os.path.join(out, name))
        shutil.rmtree(home, ignore_errors=True)


def measure_levels(out, info, levels):
    """Sifatlarga bitreyt va kodek ma'lumotini qo'shadi, (davomiylik, hajm) qaytaradi."""
    total = secs = 0
    for l in levels:
        folder = os.path.join(out, "v%d" % l["q"])
        l["peak"], l["avg"], took, size = measure(folder)
        l["fps"] = float(info["fps"])
        l["codec"] = video_codec(folder)
        secs = secs or took
        total += size
    return secs, total


def measure_audio(out, audio, old=None):
    total, good = 0, []
    for a in audio:
        try:
            a["peak"], a["avg"], _, size = measure(os.path.join(out, "a%d" % a["n"]))
        except (OSError, Bad):
            continue  # bo'sh yo'lak
        a.pop("index")
        a.pop("copy")
        if a.pop("wide"):
            try:
                a["wide"] = WIDER + a["n"]
                size += measure(os.path.join(out, "a%d" % a["wide"]))[3]
            except (OSError, Bad):
                a.pop("wide")
        total += size
        good.append(a)
    if good and not any(a["default"] for a in good):
        good[0]["default"] = True
    # Qayta tayyorlashda paneldagi nomlar va tartib saqlanadi
    if old and sorted(a["n"] for a in old) == sorted(a["n"] for a in good):
        now = {a["n"]: a for a in good}
        good = [dict({k: v for k, v in o.items() if k != "wide"}, **{k: now[o["n"]][k] for k in ("peak", "avg", "ch", "wide") if k in now[o["n"]]}) for o in old]
    return good, total


def black_edges(folder, levels):
    """Fayldagi qora hoshiya. Pastroq sifatdan qaraladi: tezroq ochiladi, hoshiyasi esa bir xil."""
    l = next((x for x in sorted(levels, key=lambda x: x["q"]) if x["q"] >= 360), levels[0])
    v = os.path.join(folder, "v%d" % l["q"])
    try:
        return edges.find([os.path.join(v, x) for x in sorted(os.listdir(v)) if x.endswith(".ts")])
    except (OSError, subprocess.SubprocessError) as e:
        print("Black bars not checked", folder, repr(e), flush=True)


def reframe(con):
    """Oldingi versiyada tayyorlangan videolar ham tekshiriladi. Hoshiyasi bo'lsa, afishasi ham usiz qayta olinadi. Har safar bittasi."""
    row = con.execute("SELECT * FROM videos WHERE frame='' AND version>0 AND local=1 AND status IN ('ready','queued') AND replaces='' LIMIT 1").fetchone()
    if not row:
        return False
    folder, levels = os.path.join(c.HLS, row["id"]), json.loads(row["levels"])
    box = black_edges(folder, levels)
    if box:
        make_poster(os.path.join(folder, "v%d" % levels[0]["q"]), row["duration"] or 0, os.path.join(folder, "poster.jpg"), box)
        c.write_files(folder)
        print("Black bars found", row["id"], box, flush=True)
    con.execute("UPDATE videos SET frame=? WHERE id=? AND version=?", (json.dumps(box or []), row["id"], row["version"]))
    return True


def finish(out, info, levels, audio, old_audio=None, hevc=("", 0)):
    """Tayyor bo'laklardan master.m3u8, rasm va fayllar ro'yxatini yasaydi."""
    secs, size = measure_levels(out, info, levels)
    audio, more = measure_audio(out, audio, old_audio)
    c.write_master(out, levels, audio, hevc[0])
    box = black_edges(out, levels)
    make_poster(os.path.join(out, "v%d" % levels[0]["q"]), secs, os.path.join(out, "poster.jpg"), box)
    c.write_files(out)
    return {"levels": levels, "audio": audio, "duration": secs, "size": size + more + hevc[1], "w": levels[0]["w"], "h": levels[0]["h"],
            "frame": json.dumps(box or []), "hevc": hevc[0], "codec": info["video"].get("codec_name") or "?"}


def convert(src, out, settings, on_progress=lambda p: None, old_audio=None, lite=False, on_why=lambda text: None, keep=None):
    """Hamma sifatni birga tayyorlaydi: asl sifat iloji bo'lsa nusxalanadi, faqat undan pastlari kodlanadi."""
    info = analyse(src)
    levels, audio = plan_levels(info, settings["qualities"]), plan_audio(info["audio"], settings["default_lang"], settings["lang"] or "en")
    fresh(out)
    hevc = keep_hevc(src, out, info, levels[0]["q"], on_progress) if settings["hevc"] else ("", 0)
    copied = copy_top(src, out, info, levels, audio, on_progress if len(levels) == 1 else lambda p: None)
    on_why(info["why"])
    if not copied:
        encode(src, out, info, levels, audio, settings["preset"], lite, on_progress, keep=keep, card=gpu.chosen(settings))
    elif levels[1:]:
        encode(src, out, info, levels[1:], [], settings["preset"], lite, on_progress,
               cut_times(os.path.join(out, "v%d" % levels[0]["q"]), info["first"], info["fps"]), keep, gpu.chosen(settings))
    return dict(finish(out, info, levels, audio, old_audio, hevc), copied=copied)


# ---- navbat -----------------------------------------------------------------

def wanted(row, settings):
    """Asl sifatdan tashqari qaysilari kerak: shu videoga tanlangani, bo'lmasa umumiy sozlama."""
    return json.loads(row["qualities"]) if row["qualities"] else settings["qualities"] if settings["split"] else []


def wants_hevc(row, settings):
    return row["keep"] == 1 or row["keep"] < 0 and settings["hevc"]


asked = {}


def learn(con):
    """Fayl kodeki va asl sifatini bilib oladi: panel tanlovda faqat undan pastlarini va (HEVC bo'lsa) HEVC'ni ko'rsatadi.

    Yuklanayotgan faylning boshi yetadi (oxirida ma'lumoti turadigan MP4 dan tashqari). Har safar bittasi o'qiladi.
    """
    for row in con.execute("SELECT id, status, received FROM videos WHERE (codec='' OR (version=0 AND top=0)) "
                           "AND (status NOT IN ('uploading','fetching') OR received>=2000000)").fetchall():
        src, codec, top, part = c.source_path(row["id"]), "?", -1, row["status"] in ("uploading", "fetching")
        if part and row["received"] < asked.get(row["id"], 0) * 4:
            continue
        asked[row["id"]] = row["received"]
        if os.path.exists(src):
            try:
                info = analyse(src)
                codec, top = info["video"].get("codec_name") or "?", nominal(info["w"], info["h"])
            except Bad:
                if part:
                    return
        con.execute("UPDATE videos SET codec=?, top=? WHERE id=?", (codec, top, row["id"]))
        if codec != "?":
            return


TAKEN = ("filename", "size", "received", "status", "progress", "eta", "error", "duration", "width", "height", "levels", "audio", "hls_size",
         "hevc", "codec", "top", "partial", "qualities", "keep", "queued", "url", "tries", "local", "looked", "chapters", "frame")


waiting = {}               # almashtirib bo'lmagan yangi fayl -> qachon qayta uriniladi


def swap(con):
    """Almashtirish uchun yuklangan fayl ochilgan bo'lsa, eskisining o'rnini egallaydi.

    Havola, nom, rasm, hudud, statistika va serialdagi o'rni eskisiniki bo'lib qoladi. Xato chiqsa, eskisi to'liq joyiga
    qaytadi. Server shu lahzada o'chsa, keyingi safar davom etadi: hamma qadamni takrorlasa bo'ladi.
    """
    for new in con.execute("SELECT * FROM videos WHERE replaces<>'' AND version>0").fetchall():
        if waiting.get(new["id"], 0) > time.time():
            continue
        try:
            swap_one(con, new)
        except OSError as e:
            waiting[new["id"]] = time.time() + 60
            print("The file was not replaced, the old one stays in place, retrying in a minute:", new["replaces"], e, flush=True)


def swap_one(con, new):
    old = con.execute("SELECT * FROM videos WHERE id=?", (new["replaces"],)).fetchone()
    src, folder, gained = c.source_path(new["id"]), os.path.join(c.HLS, new["id"]), c.meta_path(new["id"])
    texts, undo, junk = [], [], []                             # undo: teskari qadamlar; junk: yangisi o'tgach o'chadiganlar
    try:
        if old:
            target, final, meta = c.source_path(old["id"]), os.path.join(c.HLS, old["id"]), c.meta_path(old["id"])
            junk += [final + ".old.tmp", target + ".old", final + ".part", folder + ".part"]      # .part – almashgan faylning yarim ishi
            if os.path.exists(folder):
                cover = os.path.join(final, "cover.jpg")
                if os.path.exists(cover):
                    shutil.copy2(cover, os.path.join(folder, "cover.jpg"))
                if os.path.exists(final):
                    shutil.rmtree(final + ".old.tmp", ignore_errors=True)
                    os.rename(final, final + ".old.tmp")
                    undo.append(lambda: os.rename(final + ".old.tmp", final))
                os.rename(folder, final)
                undo.append(lambda: os.rename(final, folder))
            os.makedirs(meta, exist_ok=True)
            before = {}
            undo.append(lambda: put_back(meta, before))
            for name in os.listdir(gained) if os.path.isdir(gained) else []:
                before[name] = grab(os.path.join(meta, name))
                shutil.copy2(os.path.join(gained, name), os.path.join(meta, name))
            for kind in intro.WHERE:                          # yangi faylning ovoz izi boshidan olinadi
                before.setdefault(kind, grab(os.path.join(meta, kind)))
                drop(os.path.join(meta, kind))
            here = os.path.exists(src)
            if os.path.exists(target) and (here or os.path.getsize(target) != new["size"]):
                os.replace(target, target + ".old")
                undo.append(lambda: os.replace(target + ".old", target))
            if here:
                os.replace(src, target)
                undo.append(lambda: os.replace(target, src))
        else:                                                 # eski video shu orada o'chirilgan
            junk.append(src)
        con.execute("BEGIN IMMEDIATE")
        if old:
            now = con.execute("SELECT subs, skips FROM videos WHERE id=?", (old["id"],)).fetchone() or old
            texts = c.join_subs([s for s in json.loads(new["subs"]) if not s.get("own")], json.loads(now["subs"]))
            skips = json.loads(new["skips"])
            skips.update({k: s for k, s in json.loads(now["skips"]).items() if s["by"] in ("hand", "none")})
            con.execute("UPDATE videos SET version=MAX(version,1)+1, subs=?, skips=?, %s WHERE id=?" % ", ".join(k + "=?" for k in TAKEN),
                        (json.dumps(texts, ensure_ascii=False), json.dumps(skips), *[new[k] for k in TAKEN], old["id"]))
            # AI subtitr eski faylning ovozidan olingan: ketayotgani to'xtaydi, tayyor matn esa ogohlantirish bilan qoladi
            con.execute("UPDATE ai SET stale=1, state=CASE WHEN state IN ('queued','running') THEN 'stopped' ELSE state END WHERE video_id=?", (old["id"],))
        con.execute("DELETE FROM videos WHERE id=?", (new["id"],))
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        for step in reversed(undo):
            step()
        raise
    for path in junk + [folder, gained]:
        shutil.rmtree(path, ignore_errors=True) if os.path.isdir(path) else drop(path)
    if old:
        keep = {"%d.%s" % (s["n"], x) for s in texts for x in ("vtt", "json", "bin")} | set(intro.WHERE)
        for name in set(os.listdir(meta)) - keep:
            if not re.fullmatch(r"ai[a-z0-9]{10}\.json", name):                # AI subtitrning tahrirlangan matni
                drop(os.path.join(meta, name))
    print("File replaced", new["replaces"], new["filename"], flush=True)


def grab(path):
    """Kichik faylning ichi, bo'lmasa None."""
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()


def put_back(folder, files):
    for name, data in files.items():
        if data is None:
            drop(os.path.join(folder, name))
        else:
            with open(os.path.join(folder, name), "wb") as f:
                f.write(data)


def drop(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def sound_of(con, row):
    """Ovoz izi qayerdan olinadi: shu yerdagi tayyor nusxa, u bo'lmasa node'dagisi."""
    n = min((a["n"] for a in json.loads(row["audio"])), default=None)
    if n is None:
        return None
    path = os.path.join(c.HLS, row["id"], "a%d" % n, "index.m3u8")
    if os.path.exists(path):
        return path
    node = cluster.holders(con, row["id"], row["version"])
    return node[0]["url"] + c.hls_base(row["id"], row["version"], 2, "0", node[0]["link_secret"]) + "/a%d/index.m3u8" % n if node else None


done, deaf = {}, {}


def intros(con):
    """Fasllardagi intro va titrlarni topadi. Har chaqirilganda bitta qismning ovozi olinadi yoki bitta fasl solishtiriladi."""
    seasons, again = {}, c.get_settings(con)["intro_again"]
    if again != done.setdefault("again", again):
        done.clear()
        done["again"] = again
    for r in con.execute("SELECT e.series_id, e.season, v.id, v.version, v.duration, v.audio, v.skips FROM episodes e JOIN videos v ON v.id=e.video_id "
                         "WHERE v.version>0 AND v.duration>120 ORDER BY e.series_id, e.season, e.episode"):
        seasons.setdefault((r["series_id"], r["season"]), []).append(r)
    for key, eps in seasons.items():
        for kind in intro.WHERE:
            sign = [(e["id"], e["version"]) for e in eps]
            if len(eps) < 2 or done.get(key + (kind,)) == sign:
                continue
            prints = []
            for e in eps:
                path = c.meta_path(e["id"], kind)
                if not os.path.exists(path) and deaf.get(path, 0) > time.time() - 3600:
                    prints.append(array.array("I"))
                    continue
                if not os.path.exists(path):
                    src, got = sound_of(con, e), b""
                    if src:
                        try:
                            got = intro.listen(src, *intro.reach(kind, e["duration"])).tobytes()
                        except (OSError, subprocess.SubprocessError) as x:
                            print("Audio fingerprint not taken", e["id"], repr(x), flush=True)
                    if not got:                               # masalan node hozir ishlamayapti: keyinroq yana urinib ko'riladi
                        deaf[path] = time.time()
                        return True
                    os.makedirs(c.meta_path(e["id"]), exist_ok=True)
                    with open(path + ".new", "wb") as f:
                        f.write(got)
                    os.replace(path + ".new", path)
                    return True
                with open(path, "rb") as f:
                    prints.append(array.array("I", f.read()))
            hits = 0
            for e, hit in zip(eps, intro.season(prints)):
                hits += save_skip(con, e["id"], kind, hit and [x + intro.reach(kind, e["duration"])[0] for x in hit], e["duration"])
            done[key + (kind,)] = sign
            print("Intro" if kind == "intro" else "Credits", "found in %d of %d episodes" % (hits, len(eps)), *key, flush=True)
            return True
    return False


def save_skip(con, vid, kind, hit, duration):
    """Topilgan joyni yozadi. Panelda qo'lda qo'yilgan yoki faylning o'zida ko'rsatilganiga tegmaydi."""
    con.execute("BEGIN IMMEDIATE")
    try:
        row = con.execute("SELECT skips FROM videos WHERE id=?", (vid,)).fetchone()
        skips = json.loads(row["skips"]) if row else {}
        if row and skips.get(kind, {}).get("by") in (None, "auto"):
            if hit:
                skips[kind] = {"a": round(hit[0], 1), "b": round(min(hit[1], duration), 1), "by": "auto"}
            else:
                skips.pop(kind, None)
            con.execute("UPDATE videos SET skips=? WHERE id=?", (json.dumps(skips), vid))
        return bool(skips.get(kind, {}).get("b"))
    finally:
        con.execute("COMMIT")


tired = {}


def aside(con):
    """Asosiy ish orasidagi mayda ishlar, har safar bittasi. Ulardagi xato soatlab ketayotgan tayyorlashni to'xtatib qo'ymasin."""
    for job in (catch_up, reframe, intros, p2p.prepare):
        if tired.get(job, 0) > time.time():
            continue
        try:
            if job(con):
                return True
        except Stopping:
            raise
        except Exception as e:
            print("Extra work failed", job.__name__, repr(e), flush=True)
            tired[job] = time.time() + 600
            if con.in_transaction:
                con.execute("ROLLBACK")
    return False


def next_new(con):
    """Hali ochilmagan yangi video: uni asl sifatida darhol ochib ko'rish mumkin."""
    return con.execute("SELECT * FROM videos WHERE status='queued' AND version=0 AND partial=0 ORDER BY queued LIMIT 1").fetchone()


def open_new(con):
    """Yangi yuklangan videolarning asl sifati navbat kutmasdan ochiladi, boshqa video kodlanayotgan paytda ham."""
    row = next_new(con)
    while row:
        quick(con, row)
        row = next_new(con)
    swap(con)


def quick(con, row):
    vid, src = row["id"], c.source_path(row["id"])
    tmp, final = os.path.join(c.HLS, vid + ".tmp"), os.path.join(c.HLS, vid)
    # Yarmida uzilib qolsa yoki nusxalab bo'lmasa, video odatdagi yo'l bilan tayyorlanadi
    con.execute("UPDATE videos SET partial=-1 WHERE id=?", (vid,))
    try:
        settings = c.get_settings(con)
        settings["qualities"] = wanted(row, settings)
        info = analyse(src)
        con.execute("UPDATE videos SET codec=?, top=? WHERE id=?", (info["video"].get("codec_name") or "?", nominal(info["w"], info["h"]), vid))
        levels, audio = plan_levels(info, settings["qualities"]), plan_audio(info["audio"], settings["default_lang"], settings["lang"] or "en")
        fresh(tmp)
        if not copy_top(src, tmp, info, levels, audio):
            con.execute("UPDATE videos SET why=? WHERE id=?", (info["why"], vid))
            return
        con.execute("UPDATE videos SET why='' WHERE id=?", (vid,))
        r = finish(tmp, info, levels[:1], audio, json.loads(row["audio"]))
        if publish(con, vid, tmp, final, r, "queued", more=len(levels) > 1):
            print("Opened in the original quality, the rest are queued" if levels[1:] else "Ready in the original quality", vid, "%dp" % levels[0]["q"], flush=True)
            look(con, vid, src)
            tidy(con, vid, src, settings)
    except Stopping:
        con.execute("UPDATE videos SET partial=0 WHERE id=? AND partial=-1", (vid,))
        raise
    except Exception as e:                             # xato sababi odatdagi yo'lda aniqlanadi va panelda chiqadi
        print("Did not open at once", vid, repr(e), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def publish(con, vid, tmp, final, r, was, more=False):
    """Tayyor papkani tomoshabinlarga ochadi. more: qolgan sifatlar keyin qo'shiladi, video navbatda qoladi."""
    try:                                              # qo'lda yuklangan rasm qayta tayyorlashdan keyin ham qoladi
        shutil.copy2(os.path.join(final, "cover.jpg"), os.path.join(tmp, "cover.jpg"))
    except FileNotFoundError:
        pass
    old = final + ".old.tmp"
    shutil.rmtree(old, ignore_errors=True)
    con.execute("BEGIN IMMEDIATE")                    # paneldan "To'xtatish" bosilsa, yo undan oldin, yo keyin ulguradi: o'rtasida emas
    try:
        if not con.execute("SELECT 1 FROM videos WHERE id=? AND status=?", (vid, was)).fetchone():
            con.execute("ROLLBACK")                   # shu orada o'chirilgan yoki to'xtatilgan: eski nusxasi joyida qoladi
            return False
        if os.path.exists(final):
            os.rename(final, old)
        os.rename(tmp, final)
        put(con, vid, r, more)
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        if os.path.exists(old):
            shutil.rmtree(final, ignore_errors=True)
            os.rename(old, final)
        raise
    shutil.rmtree(old, ignore_errors=True)
    return True


def put(con, vid, r, more):
    con.execute(
        "UPDATE videos SET status=?, partial=?, progress=?, eta=NULL, error=NULL, duration=?, width=?, "
        "height=?, levels=?, audio=?, hls_size=?, hevc=?, codec=?, frame=?, version=version+1, local=1, tries=0 WHERE id=?",
        ("queued" if more else "ready", int(more), int(not more), r["duration"], r["w"], r["h"], json.dumps(r["levels"]),
         json.dumps(r["audio"], ensure_ascii=False), r["size"], r["hevc"], r["codec"], r["frame"], vid))


def add_levels(con, row, src, tmp, final, settings, progress, again=False):
    """Ochiq turgan videoga tanlangan sifatlarni qo'shadi. Ko'rayotganlarga xalaqit bermaydi: eski fayllar joyida qoladi.

    again: pastroq sifatlar bor bo'lsa ham yangidan tayyorlanadi (asl fayli o'chirilgan video qayta tayyorlanganda).
    Bo'lak chegaralarini bilib bo'lmasa, False: video boshidan tayyorlanadi.
    """
    vid, have = row["id"], json.loads(row["levels"])
    top = have[0]
    folder = os.path.join(final, "v%d" % top["q"])
    if os.path.exists(src):
        info = analyse(src)
    else:                                             # asl fayl o'chirilgan: tayyor asl sifatning o'zidan olinadi
        src = os.path.join(folder, "index.m3u8")
        info = analyse(src)
        info["shift"], info["duration"] = top.get("first") or 0, row["duration"]
        info["rate"] = top.get("avg") or 0
        if top.get("fps"):
            info["fps"] = Fraction(top["fps"]).limit_denominator(1001)
    cuts = grid(folder, top.get("first"), info["fps"])
    if cuts is False:
        return False
    if again:
        have = [top]
    ready = {l["q"] for l in have}
    todo = [l for l in plan_levels(info, settings["qualities"]) if l["q"] < top["q"] and l["q"] not in ready]
    fresh(tmp)
    size, hevc, kept = 0, row["hevc"], None
    if settings["hevc"] and not c.original(hevc):     # asl fayl bo'lmasa, info H.264 nusxadan olingan va hech narsa qo'shilmaydi
        hevc, size = keep_hevc(src, tmp, info, top["q"], progress)
        kept = c.original(hevc) and "h%d" % top["q"]
    if todo:
        encode(src, tmp, info, todo, [], settings["preset"], row["tries"] > 0, progress, cuts, final + ".part", gpu.chosen(settings))
        size += measure_levels(tmp, info, todo)[1]
    con.execute("BEGIN IMMEDIATE")
    try:
        if not con.execute("SELECT 1 FROM videos WHERE id=? AND status='processing'", (vid,)).fetchone():
            raise Cancelled()
        merge_levels(con, row, tmp, final, have, todo, kept, hevc, size, again)
        con.execute("COMMIT")
    finally:
        if con.in_transaction:
            con.execute("ROLLBACK")
    return True


def merge_levels(con, row, tmp, final, have, todo, kept, hevc, size, again=False):
    vid = row["id"]
    if again:                                         # o'rniga yangisi keladigan nusxalarning hajmi
        old = {"v%d" % l["q"] for l in json.loads(row["levels"])[1:]}
        try:
            with open(os.path.join(final, "files.json")) as f:
                size -= sum(b for n, b in json.load(f).items() if n.split("/")[0] in old and n.endswith(".ts"))
        except (OSError, ValueError):
            pass
        for name in old - {"v%d" % l["q"] for l in todo}:
            shutil.rmtree(os.path.join(final, name), ignore_errors=True)
    for name in ["v%d" % l["q"] for l in todo] + ([kept] if kept else []):
        shutil.rmtree(os.path.join(final, name), ignore_errors=True)
        os.rename(os.path.join(tmp, name), os.path.join(final, name))
    levels = sorted(have + todo, key=lambda l: -l["q"])
    c.write_files(final)
    c.write_master(final, levels, json.loads(row["audio"]), hevc)
    # Node'dagi nusxalarda yangi sifat yo'q: versiya oshsa, ular qaytadan ko'chirib oladi
    con.execute("UPDATE videos SET status='ready', partial=0, progress=1, eta=NULL, error=NULL, levels=?, hevc=?, hls_size=MAX(0,hls_size+?), tries=0, "
                "version=version+(? OR ? AND EXISTS(SELECT 1 FROM copies WHERE video_id=videos.id)) WHERE id=? AND status='processing'",
                (json.dumps(levels), hevc, size, again, bool(todo or kept), vid))


TEXTS = ("subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text")
PICTURES = {"hdmv_pgs_subtitle": "PGS", "dvd_subtitle": "VobSub", "dvb_subtitle": "DVB", "xsub": "XSUB"}


def plan_subs(streams, tongue="en"):
    """Fayldagi subtitrlar. pic bo'lsa, u rasmlardan iborat: matnga aylanmaydi, playerda chiqmaydi."""
    out, used = [], set()
    for st in streams:
        kind = st.get("codec_name")
        if st.get("codec_type") != "subtitle" or kind not in TEXTS and kind not in PICTURES:
            continue
        tags = {k.lower(): v for k, v in (st.get("tags") or {}).items()}
        raw = re.split(r"[-_]", (tags.get("language") or "").strip().lower())[0]
        lang = CODE.get(raw, "" if raw in ("", "und", "unk", "mul", "zxx", "mis") else raw)
        title, name = (tags.get("title") or "").strip()[:60], NAMES.get(lang, lang.upper())
        if title and name and title.lower() != name.lower():
            name = "%s (%s)" % (name, title)
        elif name and (st.get("disposition") or {}).get("forced"):
            name = i18n.tr("%s (signs only)" % name, tongue)
        name = name or title or i18n.tr("Subtitles %d" % (len(out) + 1), tongue)
        base, k = name, 2
        while name in used:
            name, k = "%s %d" % (base, k), k + 1
        used.add(name)
        out.append({"n": len(out), "index": st["index"], "lang": lang, "name": name, "was": name, "ass": kind in ("ass", "ssa"), "pic": PICTURES.get(kind, "")})
    return out[:60]


def pull_subs(src, folder, found):
    """Matnli subtitrlarni bitta o'qishda ajratadi; biri buzuq bo'lsa, qolganlari alohida-alohida olinadi."""
    def run(group):
        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-i", src]
        for s in group:
            cmd += ["-map", "0:%d" % s["index"]] + (["-c:s", "copy", "-f", "ass"] if s["ass"] else ["-c:s", "webvtt", "-f", "webvtt"]) + [os.path.join(folder, "%d.raw" % s["n"])]
        run_ffmpeg(cmd, 0, lambda p: None)
    try:
        run(found)
    except Bad:
        for s in found if len(found) > 1 else []:
            try:
                run([s])
            except Bad as e:
                print("Subtitles not extracted", src, s["name"], e, flush=True)


def look(con, vid, src):
    """Asl fayldan tayyor nusxaga o'tmaydigan narsalar olinadi: matnli subtitrlar va bo'limlar. Shundan keyingina u o'chirilishi mumkin."""
    row = con.execute("SELECT looked, skips, duration FROM videos WHERE id=?", (vid,)).fetchone()
    if not row or row["looked"] or not os.path.exists(src):
        return
    folder, tmp, got, parts, looked = c.meta_path(vid), c.meta_path(vid) + ".tmp", [], [], 1
    try:
        data = ffprobe(src, "-show_chapters")
        for x in data.get("chapters") or []:
            title = str({k.lower(): v for k, v in (x.get("tags") or {}).items()}.get("title") or "").strip()[:80]
            parts.append([round(float(x["start_time"]), 2), round(float(x["end_time"]), 2), title])
        found = plan_subs(data["streams"], c.get_settings(con)["lang"] or "en")
        fresh(tmp)
        os.makedirs(folder, exist_ok=True)
        texts = [s for s in found if not s["pic"]]
        if texts:
            pull_subs(src, tmp, texts)
        for s in found:
            s.pop("index")
            s.pop("ass")
            if not s["pic"]:
                s.pop("pic")
                try:
                    with open(os.path.join(tmp, "%d.raw" % s["n"]), "rb") as f:
                        cues = subs.parse(subs.decode(f.read()))
                except FileNotFoundError:
                    cues = []
                if not cues:
                    continue
                c.write_text(c.meta_path(vid, "%d.vtt" % s["n"]), subs.dump(cues))
                s["v"] = int(time.time())
            got.append(s)
    except (Bad, OSError, ValueError, KeyError) as e:
        print("Subtitles and chapters not extracted", vid, repr(e), flush=True)
        looked = -1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    skips = json.loads(row["skips"])
    for kind, (a, b) in intro.from_chapters(parts, row["duration"] or 0).items():
        if skips.get(kind, {}).get("by") != "hand":
            skips[kind] = {"a": a, "b": b, "by": "file"}
    con.execute("BEGIN IMMEDIATE")                        # panelda shu orada .srt yuklangan bo'lishi mumkin
    now = con.execute("SELECT subs FROM videos WHERE id=?", (vid,)).fetchone()
    if now:
        con.execute("UPDATE videos SET looked=?, subs=?, chapters=?, skips=? WHERE id=?",
                    (looked, json.dumps(c.join_subs(got, json.loads(now["subs"])), ensure_ascii=False), json.dumps(parts[:400], ensure_ascii=False), json.dumps(skips), vid))
    con.execute("COMMIT")
    if not now:
        shutil.rmtree(folder, ignore_errors=True)
    elif got:
        take_pics(con, vid, src)
        print("Subtitles found", vid, ", ".join(s["name"] + (" (images)" if s.get("pic") else "") for s in got), flush=True)


def take_pics(con, vid, src):
    """Rasmli subtitrlar (PGS, VobSub) rasm holida olinadi. Natija "ready" da: True – playerda chiqadi, False – o'qib bo'lmadi."""
    row = con.execute("SELECT subs FROM videos WHERE id=?", (vid,)).fetchone()
    want = {s["n"] for s in json.loads(row["subs"]) if s.get("pic") in ("PGS", "VobSub") and "ready" not in s} if row else set()
    if not want or not os.path.exists(src):
        return False
    tmp, done_ = c.meta_path(vid) + ".tmp", {}
    try:
        data = ffprobe(src)
        begin, found = float(data["format"].get("start_time") or 0), [s for s in plan_subs(data["streams"]) if s["n"] in want]
        fresh(tmp)
        sup = lambda group: run_ffmpeg(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-i", src] + [
            x for s in group for x in ("-map", "0:%d" % s["index"], "-c:s", "copy", "-f", "sup", os.path.join(tmp, "%d.sup" % s["n"]))], 0, lambda p: None)
        blu = [s for s in found if s["pic"] == "PGS"]
        if blu:
            try:
                sup(blu)
            except Bad:                               # biri buzuq bo'lsa, qolganlari alohida
                for s in blu if len(blu) > 1 else []:
                    try:
                        sup([s])
                    except Bad:
                        pass
        for s in found:
            try:
                if s["pic"] == "PGS":
                    size, items = pics.pgs(os.path.join(tmp, "%d.sup" % s["n"]))
                else:
                    d = ffprobe(src, "-select_streams", str(s["index"]), "-show_packets", "-show_data")
                    st = next(x for x in d["streams"] if x["index"] == s["index"])
                    size, items = pics.vob([(float(p["pts_time"]) - begin, float(p.get("duration_time") or 0), pics.dump(p["data"])) for p in d.get("packets") or [] if "pts_time" in p],
                                           pics.dump(st.get("extradata") or "").decode("latin-1"))
                done_[s["n"]] = pics.write(items, size, c.meta_path(vid, str(s["n"])))
            except (OSError, ValueError, KeyError, IndexError, struct.error, StopIteration) as e:
                print("Image subtitles could not be read", vid, s["name"], repr(e), flush=True)
    except (Bad, OSError, ValueError) as e:
        print("Image subtitles not extracted", vid, repr(e), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    con.execute("BEGIN IMMEDIATE")
    now = con.execute("SELECT subs FROM videos WHERE id=?", (vid,)).fetchone()
    if now:
        subs_ = json.loads(now["subs"])
        for s in subs_:
            if s["n"] in want:
                s["ready"], s["v"] = bool(done_.get(s["n"])), int(time.time())
        con.execute("UPDATE videos SET subs=? WHERE id=?", (json.dumps(subs_, ensure_ascii=False), vid))
    con.execute("COMMIT")
    print("Image subtitles", vid, ", ".join("%d: %d images" % x for x in done_.items()) or "none", flush=True)
    return True


def catch_up(con):
    """Oldingi versiyada tayyorlangan videolar: asl fayli turgan bo'lsa, u ham ko'rib chiqiladi. Har safar bittasi."""
    for row in con.execute("SELECT id, subs FROM videos WHERE looked=1 AND version>0 AND replaces='' AND subs LIKE '%\"pic\": \"%'").fetchall():
        if take_pics(con, row["id"], c.source_path(row["id"])):
            return True
    for row in con.execute("SELECT id FROM videos WHERE looked=0 AND version>0 AND replaces=''").fetchall():
        if os.path.exists(c.source_path(row["id"])):
            look(con, row["id"], c.source_path(row["id"]))
            return True
        con.execute("UPDATE videos SET looked=1 WHERE id=? AND looked=0", (row["id"],))


def tidy(con, vid, src, settings):
    """Tayyor bo'lgan videoning asl faylini o'chiradi, lekin faqat undagi hamma narsa olingan bo'lsa (common.losses).

    Shu lahzada qayta tayyorlash bosilgan bo'lsa ham tegmaydi.
    """
    if settings["keep_source"] or not os.path.exists(src):
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        row = con.execute("SELECT * FROM videos WHERE id=? AND status='ready' AND looked=1", (vid,)).fetchone()
        if row and not c.losses(row):
            os.remove(src)
    finally:
        con.execute("COMMIT")


def process(con, row):
    vid, src = row["id"], c.source_path(row["id"])
    tmp, final = os.path.join(c.HLS, vid + ".tmp"), os.path.join(c.HLS, vid)
    started, last, first = time.time(), [0.0], []

    def progress(p):
        now = time.time()
        if now - last[0] < 2:
            return
        if shutil.disk_usage(c.HLS).free < LAST_ROOM:
            raise Full(NO_ROOM)
        # Davom ettirilgan ishda tezlik shu urinishning o'zidan hisoblanadi
        if p > 0 and not first:
            first.extend((now, p) if p > 0.01 else (started, 0))
        gone = p - first[1] if first else 0
        eta = int((now - first[0]) * (1 - p) / gone) if gone > 0.002 else None
        cur = con.execute("UPDATE videos SET progress=?, eta=? WHERE id=? AND status='processing'", (p, eta, vid))
        if not cur.rowcount:
            raise Cancelled()
        open_new(con)
        learn(con)
        aside(con)
        last[0] = time.time()

    try:
        settings = c.get_settings(con)
        settings["qualities"], settings["hevc"] = wanted(row, settings), wants_hevc(row, settings)
        whole = row["version"] and row["local"] and os.path.exists(os.path.join(final, "v%d" % json.loads(row["levels"])[0]["q"], "index.m3u8"))
        again = bool(whole and row["partial"] != 1 and not os.path.exists(src))      # asl fayli o'chirilgan video qayta tayyorlanyapti
        if again and not json.loads(row["levels"])[1:]:                              # qiladigan ish yo'q: video o'zi ko'rsatilaveradi
            con.execute("UPDATE videos SET status='ready', progress=1, eta=NULL, error=NULL WHERE id=? AND status='processing'", (vid,))
        elif not (whole and (again or row["partial"] == 1) and add_levels(con, row, src, tmp, final, settings, progress, again)):
            if not os.path.exists(src):
                raise Bad("The original file is not on the server. Upload the video again.")
            # Oldingi urinish yarmida uzilgan bo'lsa (masalan xotira tugab), tejamli usul tanlanadi
            r = convert(src, tmp, settings, progress, json.loads(row["audio"]), lite=row["tries"] > 0, keep=final + ".part",
                        on_why=lambda text: con.execute("UPDATE videos SET why=? WHERE id=?", (text, vid)))
            if not con.execute("SELECT 1 FROM videos WHERE id=? AND status='processing'", (vid,)).fetchone():
                raise Cancelled()
            if not publish(con, vid, tmp, final, r, "processing"):
                raise Cancelled()
        shutil.rmtree(tmp, ignore_errors=True)
        look(con, vid, src)
        tidy(con, vid, src, settings)
    except Cancelled:                                 # to'xtatilgan, lekin hali ochilmagan video qayta boshlansa, qolgan joyidan davom etadi
        shutil.rmtree(tmp, ignore_errors=True)
        sweep(con)
    except Stopping:                                  # bu urinish hisoblanmaydi
        con.execute("UPDATE videos SET status='queued', eta=NULL, tries=MAX(0,tries-1) WHERE id=? AND status='processing'", (vid,))
        raise
    except Bad as e:
        fail(con, vid, tmp, str(e))
    except OSError as e:
        fail(con, vid, tmp, NO_ROOM if e.errno == 28 else "Server error: %s" % e)
    except Exception as e:  # bitta video xatosi navbatni to'xtatmasin
        fail(con, vid, tmp, "Unexpected error: %r" % e)


def sweep(con):
    """Yarim qolgan kodlash faqat davomi kerak bo'ladigan videolarda saqlanadi."""
    for name in os.listdir(c.HLS):
        if name.endswith(".part"):
            r = con.execute("SELECT status, version FROM videos WHERE id=?", (name[:-5],)).fetchone()
            if not r or r["status"] not in ("queued", "processing") and not (r["status"] == "error" and not r["version"]):
                shutil.rmtree(os.path.join(c.HLS, name), ignore_errors=True)


def fail(con, vid, tmp, text):
    print("ERROR", vid, text, flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    con.execute("UPDATE videos SET status='error', error=?, eta=NULL WHERE id=? AND status='processing'", (text, vid))
    sweep(con)


def stop(*_):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise Stopping()


def main():
    here = os.path.abspath(__file__)
    born = os.stat(here)
    signal.signal(signal.SIGTERM, stop)
    c.init()
    con = c.db()
    fetch.run()
    threading.Thread(target=gpu.watcher, args=(threading.Event(),), daemon=True).start()
    # Server o'chib-yonsa, chala qolgan video qaytadan navbatga turadi, lekin cheksiz emas: ish oldinga siljigan bo'lsa, davom etaveradi
    for r in con.execute("SELECT id FROM videos WHERE status='processing' AND tries>1").fetchall():
        if parts.moved(os.path.join(c.HLS, r["id"] + ".part")):
            con.execute("UPDATE videos SET tries=1 WHERE id=?", (r["id"],))
    con.execute("UPDATE videos SET status='error', eta=NULL, error=? WHERE status='processing' AND tries>=3",
                ("Processing was interrupted halfway 3 times. The usual reason is that the server runs out of memory: reduce the number of qualities and try again.",))
    con.execute("UPDATE videos SET status='queued', eta=NULL WHERE status='processing'")
    sweep(con)
    for name in os.listdir(c.HLS):
        if name.endswith(".old.tmp") and not os.path.exists(os.path.join(c.HLS, name[:-8])):      # almashish lahzasida o'chib qolgan
            os.rename(os.path.join(c.HLS, name), os.path.join(c.HLS, name[:-8]))
        elif name.endswith(".tmp"):
            shutil.rmtree(os.path.join(c.HLS, name), ignore_errors=True)
    for path in [os.path.join(c.UPLOADS, x) for x in os.listdir(c.UPLOADS) if x.endswith(".old")]:       # almashtirish yarmida server o'chgan
        os.remove(path) if os.path.exists(path[:-4]) else os.replace(path, path[:-4])
    for name in os.listdir(c.META):
        # Egasiz papka: almashtirish bazaga yozilgach, tozalashga ulgurmay server o'chgan
        if name.endswith(".tmp") or c.valid_name(name) and not con.execute("SELECT 1 FROM videos WHERE id=?", (name,)).fetchone():
            shutil.rmtree(c.meta_path(name), ignore_errors=True)
    while True:
        # Tasma yangilangan bo'lsa, ish orasida chiqadi va systemd yangi versiyani ishga tushiradi
        now = os.stat(here) if os.path.exists(here) else None
        if not now or (now.st_ino, now.st_mtime_ns) != (born.st_ino, born.st_mtime_ns):
            print("Switching to the new version", flush=True)
            return
        open_new(con)
        # Avval umuman ochilmaydiganlari, keyin qo'shimcha sifat kutayotganlari
        row = con.execute("SELECT * FROM videos WHERE status='queued' ORDER BY version>0, queued LIMIT 1").fetchone()
        learn(con)
        if not row:
            if not aside(con):
                time.sleep(2)
            continue
        if not con.execute("UPDATE videos SET status='processing', progress=0, eta=NULL, error=NULL, tries=tries+1 WHERE id=? AND status='queued'",
                           (row["id"],)).rowcount:
            continue                                  # shu lahzada to'xtatilgan
        print("Started", row["id"], row["filename"], flush=True)
        process(con, row)
        swap(con)
        print("Finished", row["id"], flush=True)


if __name__ == "__main__":
    try:
        main()
    except Stopping:
        print("Stopped, the work will continue later", flush=True)
