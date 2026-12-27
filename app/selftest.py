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
import worker

VID = "selftest00"
OUT = os.path.join(c.HLS, VID)
SRC = os.path.join(c.UPLOADS, VID)
DOMAIN = os.environ.get("TASMA_DOMAIN") or "localhost"
SCHEME = "https" if os.environ.get("TASMA_HTTPS") == "1" else "http"


def get(path):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # o'zimizga 127.0.0.1 orqali murojaat
    req = urllib.request.Request("%s://127.0.0.1%s" % (SCHEME, path), headers={"Host": DOMAIN})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
    try:
        return opener.open(req, timeout=20).status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError as e:
        return str(e)


def main():
    bad = 0

    def check(name, got, want):
        nonlocal bad
        good = got == want
        bad += not good
        print("  %s %s%s" % ("✓" if good else "✗", name, "" if good else " (kutilgan %s, chiqdi %s)" % (want, got)))

    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=1280x720:r=25:d=8",
                        "-f", "lavfi", "-i", "sine=440:d=8", "-f", "lavfi", "-i", "sine=880:d=8",
                        "-map", "0", "-map", "1", "-map", "2", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                        "-metadata:s:a:0", "language=uzb", "-metadata:s:a:1", "language=rus", "-f", "matroska", SRC], check=True)
        r = worker.convert(SRC, OUT, dict(c.DEFAULTS))
        check("konvertor: sifatlar", [l["q"] for l in r["levels"]], [720, 480, 360])
        check("konvertor: ovoz tillari", [a["lang"] for a in r["audio"]], ["uz", "ru"])
        base = c.hls_base(VID, 1)
        check("sayt ochiladi", get("/"), 200)
        check("imzoli m3u8 ochiladi", get(base + "/master.m3u8"), 200)
        check("video bo‘lagi ochiladi", get(base + "/v720/00000.ts"), 200)
        check("soxta havola yopiq", get(base.replace(VID, "selftest01") + "/master.m3u8"), 403)
        old = "/hls/%s/%d/0/%s/master.m3u8" % (c.link_hash(VID, 1000), 1000, VID)
        check("eskirgan havola yopiq", get(old), 410)
        check("begona saytdan video yopiq", get("/v/" + VID), 403)
        check("player kutubxonasi bor", get("/static/hls.min.js"), 200)
        get(c.hls_base(VID, 1, "xselftest") + "/v720/00001.ts")
        seen = None
        for _ in range(12):
            time.sleep(1)
            try:
                with open(os.path.join(c.RUN_STATS, "live.json")) as f:
                    seen = json.load(f)["videos"].get(VID)
            except (OSError, ValueError, KeyError):
                pass
            if seen and seen[0] and seen[1]:
                break
        check("statistika: tomoshabin va kanal sanaldi", bool(seen and seen[0] and seen[1]), True)
    except (worker.Bad, subprocess.CalledProcessError) as e:
        print("  ✗", e)
        bad += 1
    finally:
        shutil.rmtree(OUT, ignore_errors=True)
        if os.path.exists(SRC):
            os.remove(SRC)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
