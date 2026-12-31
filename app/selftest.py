"""O'rnatishdan keyingi tekshiruv: konvertor + nginx himoyasi."""
import os
import shutil
import subprocess
import sys
import time
import json
import urllib.error
import urllib.request
import ssl

import common as c

VID = "selftest00"
OUT = os.path.join(c.HLS, VID)
SRC = os.path.join(c.UPLOADS, VID)
DOMAIN = os.environ.get("TASMA_DOMAIN") or "localhost"
SCHEME = "https" if os.environ.get("TASMA_HTTPS") == "1" else "http"


def get(path, host=DOMAIN):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # o'zimizga 127.0.0.1 orqali murojaat
    req = urllib.request.Request("%s://127.0.0.1%s" % (SCHEME, path), headers={"Host": host})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
    try:
        return opener.open(req, timeout=20).status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError as e:
        return str(e)


BAD = [0]


def check(name, got, want):
    good = got == want
    BAD[0] += not good
    print("  %s %s%s" % ("✓" if good else "✗", name, "" if good else " (expected %s, got %s)" % (want, got)), flush=True)


def counted():
    seen = None
    for i in range(16):
        if i % 4 == 0:                       # xizmat endigina ishga tushgan bo'lsa, birinchi xabar yo'qolishi mumkin
            get(c.hls_base(VID, 1, 1, "xselftest") + "/v720/00001.ts")
        time.sleep(1)
        try:
            with open(os.path.join(c.RUN_STATS, "live.json")) as f:
                seen = json.load(f)["videos"].get(VID)
        except (OSError, ValueError, KeyError):
            pass
        if seen and seen[0] and seen[1]:
            break
    check("statistics: viewer and bandwidth counted", bool(seen and seen[0] and seen[1]), True)


def links():
    base = c.hls_base(VID, 1, 1)
    check("a signed m3u8 opens", get(base + "/master.m3u8"), 200)
    check("a piece of video opens", get(base + "/v720/00000.ts"), 200)
    check("a forged link is closed", get(base.replace(VID, "selftest01") + "/master.m3u8"), 403)
    old = "/hls/%s/%d/0/%s.1/master.m3u8" % (c.link_hash(VID + ".1", 1000), 1000, VID)
    check("an expired link is closed", get(old), 410)


def sample():
    """Soxta bo'laklar: havola va statistikani tekshirishga yetadi."""
    os.makedirs(os.path.join(OUT, "v720"), exist_ok=True)
    c.write_text(os.path.join(OUT, "master.m3u8"), "#EXTM3U\n")
    for i in range(2):
        c.write_text(os.path.join(OUT, "v720", "0000%d.ts" % i), "x" * 400000)


def working():
    """Hozir video tayyorlanyaptimi? Bilib bo'lmasa ham "ha": sinov ffmpeg'i xotirani olib, soatlab ketgan ishni uzib qo'ymasin."""
    try:
        return bool(c.db().execute("SELECT 1 FROM videos WHERE status='processing'").fetchone())
    except Exception:
        return True


def node():
    """Node server: ffmpeg yo'q, shuning uchun tayyor fayllar bilan tekshiriladi."""
    import node as n
    try:
        sample()
        c.write_text(os.path.join(OUT, "copy.json"), '{"version":0,"rev":""}')
        links()
        counted()
        code = None
        try:
            n.call("/api/node/source/none")
        except urllib.error.HTTPError as e:
            code = e.code
        except OSError as e:
            code = str(e)
        check("connected to the panel", code, 404)
    finally:
        shutil.rmtree(OUT, ignore_errors=True)
    return 1 if BAD[0] else 0


def main():
    import live
    import worker
    try:
        if working():
            print("  – converter: a video is being processed now, so it was not tested to avoid disturbing it", flush=True)
            sample()
        else:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=1280x720:r=25:d=8",
                            "-f", "lavfi", "-i", "sine=440:d=8", "-f", "lavfi", "-i", "sine=880:d=8",
                            "-map", "0", "-map", "1", "-map", "2", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                            "-metadata:s:a:0", "language=uzb", "-metadata:s:a:1", "language=rus", "-f", "matroska", SRC], check=True)
            r = worker.convert(SRC, OUT, dict(c.DEFAULTS))
            check("converter: qualities", [l["q"] for l in r["levels"]], [720, 480, 360])
            check("converter: audio languages", [a["lang"] for a in r["audio"]], ["uz", "ru"])
        check("the site opens", get("/"), 200)
        if os.environ.get("TASMA_VIDEO_HTTPS") == "1":
            check("the panel is not visible on the video domain", get("/", os.environ["TASMA_VIDEO_DOMAIN"]), 404)
        links()
        check("the video is closed for foreign sites", get("/v/" + VID), 403)
        check("the player library is present", get("/static/hls.min.js"), 200)
        counted()
        con = c.db()
        if c.get_settings(con)["live_on"] or c.live_used(con):
            end = time.time() + 20                         # endigina ishga tushgan bo'lishi mumkin
            while not live.alive() and time.time() < end:
                time.sleep(0.5)
            check("the live channels service is running", live.alive(), True)
        else:
            print("  – live channels: the section is off, it is turned on in the panel", flush=True)
        con.close()
    except (worker.Bad, subprocess.CalledProcessError) as e:
        print("  ✗", e)
        BAD[0] += 1
    finally:
        shutil.rmtree(OUT, ignore_errors=True)
        if os.path.exists(SRC):
            os.remove(SRC)
    sys.exit(1 if BAD[0] else 0)


if __name__ == "__main__":
    main()
