"""Videoni protsessor o'rniga videokartada siqish: NVIDIA (NVENC), Intel va AMD (VAAPI).

Karta borligining o'zi yetarli emas: drayveri yo'q, eski yoki bo'laklarni kerakli joyda bo'la olmaydigan bo'lishi mumkin. Shuning uchun
avval qisqa namuna xuddi haqiqiy videodagidek buyruq bilan siqiladi va natijasi tekshiriladi. O'tmasa, hammasi ilgarigidek protsessorda qoladi.
Natija gpu.json faylida: {"at", "card", "kind", "mode", "low", "device", "error"}. kind bo'sh – karta ishlatilmaydi.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

import common as c

FILE = os.path.join(c.DATA, "gpu.json")
ASK = os.path.join(c.DATA, "gpu.request")          # paneldagi "Qayta tekshirish"
SYS = os.environ.get("TASMA_SYS", "/sys")
DEV = os.environ.get("TASMA_DEV", "/dev")
MAKERS = {"0x10de": "NVIDIA", "0x8086": "Intel", "0x1002": "AMD"}
SPEED = {"ultrafast": "p1", "veryfast": "p4", "faster": "p5", "medium": "p6"}      # sozlamadagi tezlik -> NVENC'niki
QUALITY = {"nvenc": 25, "vaapi": 24}               # libx264'dagi 22 ga yaqin ko'rinish
NO_DRIVER = "The driver of the graphics card is not installed or does not work."
NO_FIT = "The graphics card did not pass the test: "


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def cards():
    """Serverdagi videokartalar: [ishlab chiqaruvchi]. Virtual ekran va server platasining oddiy ekrani hisobga kirmaydi."""
    out = []
    for path in sorted(glob.glob(SYS + "/bus/pci/devices/*")):
        maker = MAKERS.get(read(path + "/vendor"))
        if maker and read(path + "/class").startswith("0x03") and maker not in out:
            out.append(maker)
    return out


def nodes(maker):
    """Shu ishlab chiqaruvchi kartasining /dev/dri/renderD* fayllari."""
    return [DEV + "/dri/" + os.path.basename(p) for p in sorted(glob.glob(SYS + "/class/drm/renderD*"))
            if MAKERS.get(read(p + "/device/vendor")) == maker and os.path.exists(DEV + "/dri/" + os.path.basename(p))]


def name_of(maker):
    if maker == "NVIDIA":
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=20)
            if not r.returncode and r.stdout.strip():
                return r.stdout.strip().splitlines()[0][:80]
        except (OSError, subprocess.SubprocessError):
            pass
    return maker


# ---- ffmpeg uchun kalitlar ----------------------------------------------------------

def before(card):
    """-i dan oldin."""
    return ["-vaapi_device", card["device"]] if card and card["kind"] == "vaapi" else []


def last(card):
    """Tasvir zanjirining oxiri: VAAPI kadrni kartaning o'z xotirasida kutadi."""
    return "format=nv12,hwupload" if card and card["kind"] == "vaapi" else "format=yuv420p"


def base(card):
    return QUALITY[card["kind"]] if card else 22


def args(card, preset, quality, rate, lite=False):
    """Siqish kalitlari. rate (kbit/s) – eng yuqori bitreyt, 0 – chegarasiz namuna."""
    top = ["-maxrate", "%dk" % rate, "-bufsize", "%dk" % (rate * 2)] if rate else []
    if not card:
        return ["-c:v", "libx264", "-preset", preset, "-crf", str(quality)] + top + ["-profile:v", "high"] + (
            ["-threads", "2", "-rc-lookahead", "8", "-x264-params", "sliced-threads=1:sync-lookahead=0"] if lite else [])
    if card["kind"] == "nvenc":                    # no-scenecut: bo'lak faqat buyurilgan joyda boshlanadi
        return ["-c:v", "h264_nvenc", "-preset", SPEED.get(preset, "p4"), "-tune", "hq", "-rc", "vbr", "-cq", str(quality), "-b:v", "0"] + top + [
            "-profile:v", "high", "-spatial-aq", "1", "-rc-lookahead", "16", "-no-scenecut", "1", "-forced-idr", "1"]
    out = ["-c:v", "h264_vaapi", "-profile:v", "high", "-rc_mode", card["mode"]] + (["-low_power", "1"] if card.get("low") else [])
    if card["mode"] == "VBR":                      # sifat darajasini bilmaydi: o'rtachasi chegaraning yarmiga yaqin
        return out + ["-b:v", "%dk" % ((rate or 4000) * 0.45)] + (top or ["-maxrate", "4000k", "-bufsize", "8000k"])
    return out + ["-global_quality", str(round(quality)), "-b:v", "%dk" % ((rate or 40000) * 0.6)] + (top or ["-maxrate", "40000k", "-bufsize", "80000k"])


# ---- tekshirish --------------------------------------------------------------------

CUTS = (2.6, 7.4)                                  # namuna bir tekis bo'linmaydi: asl sifat nusxalanganda ham chegaralar shunday bo'ladi


def trial(card, folder):
    """Qisqa namuna ikki sifatda siqiladi. '' – hammasi joyida, aks holda sababi."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error"] + before(card) + [
        "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=25:d=10", "-filter_complex",
        "[0:v]split=2[a][b];[a]scale=1280:720,setsar=1,%s[v1];[b]scale=640:360,setsar=1,%s[v2]" % (last(card), last(card))]
    for n, rate in ((1, 2800), (2, 800)):
        os.makedirs(os.path.join(folder, "v%d" % n))
        cmd += ["-map", "[v%d]" % n] + args(card, "veryfast", base(card), rate) + [
            "-g", "1600", "-keyint_min", "800", "-force_key_frames", ",".join("%.3f" % (x - 0.02) for x in CUTS), "-output_ts_offset", "1",
            "-f", "hls", "-hls_time", "0.1", "-hls_playlist_type", "vod", "-hls_list_size", "0", "-hls_flags", "independent_segments",
            "-hls_segment_filename", os.path.join(folder, "v%d" % n, "%05d.ts"), os.path.join(folder, "v%d" % n, "index.m3u8")]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        return repr(e)[:200]
    if r.returncode:
        lines = [x for x in r.stderr.strip().splitlines() if x.strip()]
        return next((x for x in lines if re.search(r"libnvidia|driver|Driver|Cannot load|No capable|vaInitialize|VAAPI|not supported|permission", x)), lines[-1] if lines else "code %d" % r.returncode)[:200]
    for n in (1, 2):
        secs = [float(x) for x in re.findall(r"#EXTINF:([\d.]+)", read(os.path.join(folder, "v%d" % n, "index.m3u8")))]
        want = [CUTS[0], CUTS[1] - CUTS[0], 10 - CUTS[1]]
        if len(secs) != 3 or any(abs(a - b) > 0.05 for a, b in zip(secs, want)):
            return "the pieces are cut in the wrong places: %s" % secs
        frames = 0
        for i in range(3):                         # har bir bo'lak o'zi alohida ochilishi kerak: tomoshabin istalganidan boshlaydi
            r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0",
                                os.path.join(folder, "v%d" % n, "%05d.ts" % i)], capture_output=True, text=True, errors="replace", timeout=60)
            done = re.search(r"\d+", r.stdout)
            if r.returncode or r.stderr.strip() or not done:
                return "a piece does not open by itself"
            frames += int(done.group())
        if frames != 250:
            return "%d frames instead of 250" % frames
    return ""


def choices(maker):
    if maker == "NVIDIA":
        return [{"kind": "nvenc"}]
    return [{"kind": "vaapi", "mode": m, "low": low, "device": d} for d in nodes(maker) for m in ("QVBR", "VBR") for low in (0, 1)]


def find():
    """Ishlaydigan kartani topadi va natijani yozib qo'yadi."""
    out = {"at": time.time(), "card": "", "kind": "", "error": ""}
    for maker in cards():
        why, tries = "", choices(maker)
        for card in tries:
            folder = tempfile.mkdtemp(prefix="gpu.")
            try:
                bad = trial(card, folder)
            except (OSError, subprocess.SubprocessError) as e:
                bad = repr(e)[:200]
            finally:
                shutil.rmtree(folder, ignore_errors=True)
            if not bad:
                out.update(card, card=name_of(maker), error="")
                break
            print("Graphics card %s %s: %s" % (maker, card, bad), flush=True)
            why = why or bad
        if out["kind"]:
            break
        if not out["card"]:                        # hech biri ishlamasa, birinchisining sababi ko'rsatiladi
            lost = not tries or re.search(r"Cannot load|libnvidia|No capable|vaInitialize|Failed to initialise|No VA display", why)
            out.update(card=name_of(maker), error=NO_DRIVER if lost else NO_FIT + why)
    if out["card"]:
        print("Graphics card: %s, %s" % (out["card"], out["kind"] or out["error"]), flush=True)
    c.write_text(FILE, json.dumps(out))
    return out


def state():
    try:
        return json.loads(read(FILE))
    except ValueError:
        return {}


def chosen(settings):
    """Shu ishni qaysi karta bajaradi. None – protsessor."""
    card = state() if settings.get("encoder", "auto") == "auto" else {}
    return card if card.get("kind") in QUALITY else None


def watcher(stop):
    """Xizmat yonganda va paneldan so'ralganda tekshiradi. Alohida oqimda: uzoq ish ketayotganda ham javob kechikmaydi."""
    first = True
    while True:
        if first or os.path.exists(ASK):
            first = False
            try:
                os.remove(ASK)
            except OSError:
                pass
            try:
                find()
            except Exception as e:                 # tekshiruvdagi xato konvertatsiyani to'xtatmasin
                print("The graphics card was not checked:", repr(e), flush=True)
        if stop.wait(3):
            return
