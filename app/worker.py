"""Konvertor: navbatdagi videolarni HLS (m3u8) ga tayyorlaydi."""
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from fractions import Fraction

import common as c

SEG = 6  # bo'lak uzunligi, soniya

# nominal balandlik -> eng yuqori bitreyt (kbit/s)
RATES = [(2160, 16000), (1440, 9000), (1080, 5000), (720, 2800),
         (576, 1900), (480, 1400), (360, 800), (240, 400), (144, 250)]
STANDARD = [4320, 2160, 1440, 1080, 720, 576, 480, 360, 240, 144]

# ISO 639-2 / 639-1 -> (qisqa kod, menyudagi nom)
LANGS = {
    "uz": ("uzb",), "ru": ("rus",), "en": ("eng",), "tr": ("tur",), "kk": ("kaz",),
    "ky": ("kir",), "tg": ("tgk",), "tk": ("tuk",), "kaa": (), "az": ("aze",),
    "ko": ("kor",), "ja": ("jpn",), "zh": ("chi", "zho"), "hi": ("hin",),
    "ar": ("ara",), "fa": ("per", "fas"), "de": ("ger", "deu"), "fr": ("fre", "fra"),
    "es": ("spa",), "it": ("ita",), "pt": ("por",), "uk": ("ukr",), "pl": ("pol",),
    "be": ("bel",), "ka": ("geo", "kat"), "hy": ("arm", "hye"), "he": ("heb",),
    "ur": ("urd",), "ta": ("tam",), "te": ("tel",), "th": ("tha",), "vi": ("vie",),
    "id": ("ind",), "cs": ("cze", "ces"), "sv": ("swe",), "nl": ("dut", "nld"),
    "tt": ("tat",), "ps": ("pus",),
}
NAMES = {
    "uz": "O‘zbekcha", "ru": "Русский", "en": "English", "tr": "Türkçe", "kk": "Қазақша",
    "ky": "Кыргызча", "tg": "Тоҷикӣ", "tk": "Türkmençe", "kaa": "Qaraqalpaqsha",
    "az": "Azərbaycanca", "ko": "한국어", "ja": "日本語", "zh": "中文", "hi": "हिन्दी",
    "ar": "العربية", "fa": "فارسی", "de": "Deutsch", "fr": "Français", "es": "Español",
    "it": "Italiano", "pt": "Português", "uk": "Українська", "pl": "Polski",
    "be": "Беларуская", "ka": "ქართული", "hy": "Հայերեն", "he": "עברית", "ur": "اردو",
    "ta": "தமிழ்", "te": "తెలుగు", "th": "ไทย", "vi": "Tiếng Việt", "id": "Indonesia",
    "cs": "Čeština", "sv": "Svenska", "nl": "Nederlands", "tt": "Татарча", "ps": "پښتو",
}
CODE = {k: k for k in LANGS}
for _short, _longs in LANGS.items():
    for _l in _longs:
        CODE[_l] = _short


class Bad(Exception):
    """Foydalanuvchiga ko'rsatiladigan xato."""


class Cancelled(Exception):
    pass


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
        raise Bad("Bu fayl video sifatida ochilmadi. U buzilgan yoki to‘liq yuklanmagan bo‘lishi mumkin.")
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
        raise Bad("Faylda tasvir topilmadi, faqat ovoz yoki boshqa ma’lumot bor.")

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
    return {"video": video, "audio": audio, "w": w, "h": h,
            "fps": pick_fps(video), "duration": duration}


def nominal(w, h):
    """1920x800 ham 1080p hisoblanadi (keng ekranli filmlar)."""
    long, short = max(w, h), min(w, h)
    n = max(short, long * 9 / 16.0)
    for s in STANDARD:
        if abs(n - s) / s < 0.06:
            return s
    return even(n)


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


def plan_audio(streams, default_lang):
    out, used = [], set()
    for n, st in enumerate(streams):
        tags = {k.lower(): v for k, v in (st.get("tags") or {}).items()}
        raw = re.split(r"[-_]", (tags.get("language") or "").strip().lower())[0]
        lang = CODE.get(raw, "" if raw in ("", "und", "unk", "mul", "zxx", "mis") else raw)
        title = (tags.get("title") or "").strip()[:60]
        name = NAMES.get(lang, lang.upper())
        if title and name and title.lower() != name.lower():
            name = "%s (%s)" % (name, title)
        name = name or title or "%d-ovoz" % (n + 1)
        base, k = name, 2
        while name in used:
            name, k = "%s %d" % (base, k), k + 1
        used.add(name)
        out.append({"n": n, "index": st["index"], "lang": lang, "name": name, "default": False,
                    "flag": bool((st.get("disposition") or {}).get("default"))})
    if out:
        pick = next((a for a in out if default_lang and a["lang"] == default_lang), None) \
            or next((a for a in out if a["flag"]), out[0])
        pick["default"] = True
    for a in out:
        a.pop("flag")
    return out


# ---- ffmpeg -----------------------------------------------------------------

def build_cmd(src, out, info, levels, audio, preset):
    v, fps = info["video"], info["fps"]
    chain = []
    if v.get("field_order") in ("tt", "bb", "tb", "bt"):
        chain.append("bwdif=mode=send_frame:deint=interlaced")
    # start_time=0: tasvir ovozdan kech boshlansa ham sinxron saqlanadi
    chain.append("fps=%s:start_time=0" % fps)
    if v.get("color_transfer") in ("smpte2084", "arib-std-b67"):  # HDR -> oddiy ekran
        chain.append("zscale=tin=%s:min=bt2020nc:pin=bt2020:rin=tv:t=linear:npl=100,format=gbrpf32le,"
                     "zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
                     "zscale=t=bt709:m=bt709:r=tv" % v["color_transfer"])
    elif v.get("color_space", "unknown") in ("unknown", "reserved") and levels[0]["q"] >= 720:
        chain.append("setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709")
    chain.append("split=%d%s" % (len(levels), "".join("[s%d]" % l["q"] for l in levels)))
    graph = ["[0:%d]%s" % (v["index"], ",".join(chain))]
    for l in levels:
        graph.append("[s%d]scale=%d:%d:flags=bicubic,setsar=1,format=yuv420p[v%d]"
                     % (l["q"], l["w"], l["h"], l["q"]))

    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
           "-progress", "pipe:1", "-stats_period", "2",
           "-analyzeduration", "50M", "-probesize", "50M", "-fflags", "+genpts",
           "-i", src, "-filter_complex", ";".join(graph)]

    def hls(folder):
        os.makedirs(os.path.join(out, folder), exist_ok=True)
        # Umumiy 1 soniyalik siljish: busiz B-kadrlar sabab tasvir ovozdan ~80 ms kech qoladi
        return ["-output_ts_offset", "1", "-max_muxing_queue_size", "9999", "-map_metadata", "-1", "-map_chapters", "-1",
                "-f", "hls", "-hls_time", str(SEG), "-hls_playlist_type", "vod",
                "-hls_list_size", "0", "-hls_flags", "independent_segments",
                "-hls_segment_filename", os.path.join(out, folder, "%05d.ts"),
                os.path.join(out, folder, "index.m3u8")]

    for l in levels:
        rate = max_rate(l["q"], fps)
        cmd += ["-map", "[v%d]" % l["q"], "-c:v", "libx264", "-preset", preset, "-crf", "22",
                "-maxrate", "%dk" % rate, "-bufsize", "%dk" % (rate * 2), "-profile:v", "high",
                "-g", str(int(fps * SEG * 2)),
                "-force_key_frames", "expr:gte(t,n_forced*%d)" % SEG] + hls("v%d" % l["q"])
    for a in audio:
        cmd += ["-map", "0:%d" % a["index"], "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "48000",
                "-af", "aresample=async=1:first_pts=0"] + hls("a%d" % a["n"])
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
        code = p.wait()
        err.seek(0, 2)
        err.seek(max(0, err.tell() - 3000))
        tail = err.read().decode("utf-8", "replace").strip()
    if code:
        if "No space left" in tail:
            raise Bad("Diskda joy tugadi. Keraksiz videolarni o‘chirib, qayta urinib ko‘ring.")
        if code in (-9, 137):
            raise Bad("Serverda operativ xotira yetmadi. Sozlamalarda sifatlar sonini kamaytiring.")
        raise Bad("Konvertatsiya to‘xtadi: " + (tail.splitlines()[-1][:300] if tail else "kod %s" % code))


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
        raise Bad("Video bo‘sh chiqdi: faylda o‘qiladigan kadr yo‘q.")
    return int(peak), int(total * 8 / secs), secs, total


def video_codec(folder):
    st = ffprobe(os.path.join(folder, "00000.ts"), "-select_streams", "v:0")["streams"][0]
    prof = {"High": "6400", "Main": "4D40", "Constrained Baseline": "42C0"}.get(st.get("profile"), "6400")
    return "avc1.%s%02X" % (prof, int(st.get("level") or 40))


def convert(src, out, settings, on_progress=lambda p: None, old_audio=None):
    info = analyse(src)
    levels = plan_levels(info, settings["qualities"])
    audio = plan_audio(info["audio"], settings["default_lang"])
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    run_ffmpeg(build_cmd(src, out, info, levels, audio, settings["preset"]),
               info["duration"], on_progress)

    total, secs = 0, 0
    for l in levels:
        folder = os.path.join(out, "v%d" % l["q"])
        l["peak"], l["avg"], secs, size = measure(folder)
        l["fps"] = float(info["fps"])
        l["codec"] = video_codec(folder)
        total += size
    good = []
    for a in audio:
        try:
            a["peak"], a["avg"], _, size = measure(os.path.join(out, "a%d" % a["n"]))
        except (OSError, Bad):
            continue  # bo'sh yo'lak
        a.pop("index")
        total += size
        good.append(a)
    if good and not any(a["default"] for a in good):
        good[0]["default"] = True

    # Qayta tayyorlashda paneldagi nomlar va tartib saqlanadi
    if old_audio and sorted(a["n"] for a in old_audio) == sorted(a["n"] for a in good):
        fresh = {a["n"]: a for a in good}
        good = [dict(o, peak=fresh[o["n"]]["peak"], avg=fresh[o["n"]]["avg"]) for o in old_audio]

    c.write_master(out, levels, good)
    at = min(secs * 0.12, 300)
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", "%.2f" % at,
                    "-i", os.path.join(out, "v%d" % levels[0]["q"], "index.m3u8"), "-frames:v", "1",
                    "-vf", "thumbnail=120,scale='min(1280,iw)':-2", "-q:v", "4", os.path.join(out, "poster.jpg")])
    c.write_files(out)
    return {"levels": levels, "audio": good, "duration": secs, "size": total,
            "w": levels[0]["w"], "h": levels[0]["h"]}


# ---- navbat -----------------------------------------------------------------

def process(con, row):
    vid, src = row["id"], c.source_path(row["id"])
    tmp, final = os.path.join(c.HLS, vid + ".tmp"), os.path.join(c.HLS, vid)
    started, last = time.time(), [0.0]

    def progress(p):
        now = time.time()
        if now - last[0] < 2:
            return
        last[0] = now
        eta = int((now - started) * (1 - p) / p) if p > 0.005 else None
        cur = con.execute("UPDATE videos SET progress=?, eta=? WHERE id=? AND status='processing'", (p, eta, vid))
        if not cur.rowcount:
            raise Cancelled()

    try:
        if not os.path.exists(src):
            raise Bad("Asl fayl serverda yo‘q. Videoni qaytadan yuklang.")
        settings = c.get_settings(con)
        r = convert(src, tmp, settings, progress, json.loads(row["audio"]))
        if not con.execute("SELECT 1 FROM videos WHERE id=? AND status='processing'", (vid,)).fetchone():
            raise Cancelled()
        shutil.rmtree(final, ignore_errors=True)
        os.rename(tmp, final)
        con.execute("UPDATE videos SET status='ready', progress=1, eta=NULL, error=NULL, duration=?, width=?, "
                    "height=?, levels=?, audio=?, hls_size=?, version=version+1, local=1 WHERE id=?",
                    (r["duration"], r["w"], r["h"], json.dumps(r["levels"]),
                     json.dumps(r["audio"], ensure_ascii=False), r["size"], vid))
        if not settings["keep_source"]:
            os.remove(src)
    except Cancelled:
        shutil.rmtree(tmp, ignore_errors=True)
    except Bad as e:
        fail(con, vid, tmp, str(e))
    except OSError as e:
        fail(con, vid, tmp, "Diskda joy tugadi. Keraksiz videolarni o‘chirib, qayta urinib ko‘ring."
             if e.errno == 28 else "Server xatosi: %s" % e)
    except Exception as e:  # bitta video xatosi navbatni to'xtatmasin
        fail(con, vid, tmp, "Kutilmagan xato: %r" % e)


def fail(con, vid, tmp, text):
    print("XATO", vid, text, flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    con.execute("UPDATE videos SET status='error', error=?, eta=NULL WHERE id=?", (text, vid))


def main():
    c.init()
    con = c.db()
    # Server o'chib-yonsa, chala qolgan video qaytadan navbatga turadi
    con.execute("UPDATE videos SET status='queued', progress=0, eta=NULL WHERE status='processing'")
    for name in os.listdir(c.HLS):
        if name.endswith(".tmp"):
            shutil.rmtree(os.path.join(c.HLS, name), ignore_errors=True)
    while True:
        row = con.execute("SELECT * FROM videos WHERE status='queued' ORDER BY queued LIMIT 1").fetchone()
        if not row:
            time.sleep(2)
            continue
        con.execute("UPDATE videos SET status='processing', progress=0, eta=NULL, error=NULL WHERE id=?", (row["id"],))
        print("Boshlandi", row["id"], row["filename"], flush=True)
        process(con, row)
        print("Tugadi", row["id"], flush=True)


if __name__ == "__main__":
    main()
