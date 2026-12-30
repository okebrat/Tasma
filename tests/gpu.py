"""Processing on the graphics card. There is no card in the test machines, so ffmpeg is wrapped: the keys for NVENC and VAAPI are checked and
the work itself is done by libx264. What a real card does with the picture is not tested here; Tasma itself tries it on the server first.

    python3 tests/gpu.py
"""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(tempfile.mkdtemp(prefix="gpu-test."))
REAL = shutil.which("ffmpeg")
os.environ.update(TASMA_DATA=str(WORK / "data"), TASMA_SYS=str(WORK / "sys"), TASMA_DEV=str(WORK / "dev"), PATH=str(WORK / "bin") + ":" + os.environ["PATH"])
sys.path.insert(0, str(ROOT / "app"))
import common as c                                                   # noqa: E402
import gpu                                                           # noqa: E402
import worker                                                        # noqa: E402

WRAP = '''#!%s
import json, os, sys, time
box, real = %r, %r
a = sys.argv[1:]
mode = open(box + "/mode").read().split() if os.path.exists(box + "/mode") else []
if "h264_nvenc" in a or "h264_vaapi" in a:
    with open(box + "/calls", "a") as f:
        f.write(json.dumps(a) + "\\n")
    n = sum(1 for _ in open(box + "/calls"))
    if "dead" in mode:
        sys.exit(sys.stderr.write("[h264_nvenc @ 0x1] Cannot load libnvidia-encode.so.1\\n") and 1)
    if "low" in mode and "-low_power" not in a or "noqvbr" in mode and "QVBR" in a:
        sys.exit(sys.stderr.write("[h264_vaapi @ 0x1] Driver does not support this mode\\n") and 1)
    out, i, own = [], 0, {"-tune", "-rc", "-cq", "-spatial-aq", "-rc-lookahead", "-no-scenecut", "-forced-idr", "-rc_mode", "-low_power", "-global_quality", "-vaapi_device", "-b:v"}
    while i < len(a):
        if a[i] == "-cq" or a[i] == "-global_quality": out += ["-crf", a[i + 1]]
        if a[i] in own: i += 2; continue
        if a[i] == "-preset": out += ["-preset", "ultrafast"]; i += 2; continue
        if a[i] == "-force_key_frames" and "loose" in mode: i += 2; continue      # a card that ignores the places of the cuts
        if a[i] in ("h264_nvenc", "h264_vaapi"): out += ["libx264", "-preset", "ultrafast"]; i += 1; continue
        out.append(a[i].replace("format=nv12,hwupload", "format=yuv420p")); i += 1
    if "half" in mode and "-hls_playlist_type" in a and "testsrc2=s=1280x720:r=25:d=10" not in a:      # stops in the middle of a film
        at = out.index("-i"); out[at:at] = ["-t", "8"]
        import subprocess
        subprocess.run([real] + out)
        sys.exit(sys.stderr.write("[h264_nvenc @ 0x1] EncodePicture failed!: device lost (20)\\n") and 1)
    a = out
os.execv(real, [real] + a)
''' % (sys.executable, str(WORK), REAL)


def card(slot, vendor, kind="0x030000", render=None):
    d = WORK / "sys/bus/pci/devices" / slot
    d.mkdir(parents=True)
    (d / "vendor").write_text(vendor + "\n")
    (d / "class").write_text(kind + "\n")
    if render:
        r = WORK / "sys/class/drm" / render / "device"
        r.mkdir(parents=True)
        (r / "vendor").write_text(vendor + "\n")
        (WORK / "dev/dri").mkdir(parents=True, exist_ok=True)
        (WORK / "dev/dri" / render).write_text("")


class Gpu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (WORK / "bin").mkdir(exist_ok=True)
        f = WORK / "bin/ffmpeg"
        f.write_text(WRAP)
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
        c.init()
        cls.film = WORK / "film.mkv"
        subprocess.run([REAL, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=25:d=40", "-f", "lavfi", "-i", "sine=d=40", "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", str(cls.film)], check=True)

    def setUp(self):
        for x in ("sys", "dev", "mode", "calls", "out", "film.part", "data/gpu.json", "data/gpu.request"):
            p = WORK / x
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)

    def mode(self, text):
        (WORK / "mode").write_text(text)

    def calls(self):
        return [json.loads(x) for x in (WORK / "calls").read_text().splitlines()] if (WORK / "calls").exists() else []

    def test_no_card(self):
        card("0000:00:02.0", "0x1a03")                                # the plain screen of a server board
        card("0000:00:03.0", "0x10de", "0x040300")                    # the sound part of a card
        d = gpu.find()
        self.assertEqual((d["card"], d["kind"], d["error"]), ("", "", ""))
        self.assertIsNone(gpu.chosen({"encoder": "auto"}))
        self.assertEqual(self.calls(), [])

    def test_nvidia(self):
        card("0000:01:00.0", "0x10de", "0x030200")
        d = gpu.find()
        self.assertEqual((d["kind"], d["card"], d["error"]), ("nvenc", "NVIDIA", ""))
        self.assertEqual(gpu.chosen({"encoder": "auto"})["kind"], "nvenc")
        self.assertIsNone(gpu.chosen({"encoder": "cpu"}))

    def test_no_driver(self):
        card("0000:01:00.0", "0x10de")
        self.mode("dead")
        d = gpu.find()
        self.assertEqual((d["kind"], d["error"]), ("", gpu.NO_DRIVER))
        self.assertIsNone(gpu.chosen({"encoder": "auto"}))

    def test_wrong_cuts_are_refused(self):
        card("0000:01:00.0", "0x10de")
        self.mode("loose")
        d = gpu.find()
        self.assertEqual(d["kind"], "")
        self.assertIn("wrong places", d["error"])

    def test_intel_and_amd(self):
        card("0000:00:02.0", "0x8086", render="renderD128")
        d = gpu.find()
        self.assertEqual((d["kind"], d["mode"], d["low"], d["card"]), ("vaapi", "QVBR", 0, "Intel"))
        self.assertTrue(d["device"].endswith("dri/renderD128"))
        self.mode("low")
        self.assertEqual(gpu.find()["low"], 1)
        self.mode("noqvbr")
        self.assertEqual(gpu.find()["mode"], "VBR")
        self.setUp()
        card("0000:00:02.0", "0x1002")                                # the card is there, but the system does not see it
        self.assertEqual((gpu.find()["kind"], gpu.find()["error"]), ("", gpu.NO_DRIVER))

    def test_second_card(self):
        card("0000:00:02.0", "0x8086")
        card("0000:01:00.0", "0x10de")
        self.assertEqual(gpu.find()["kind"], "nvenc")

    frames = {}                                                       # quality -> frames in the copy made by the processor: the card must give as many

    def convert(self, **k):
        card_, seen = k.get("encoder") != "cpu", []
        if card_ and not self.frames:
            self.convert(encoder="cpu")
            shutil.rmtree(WORK / "out")
        s = dict({"qualities": [480, 360], "default_lang": "", "lang": "en", "hevc": False, "preset": "veryfast", "encoder": "auto"}, **k)
        r = worker.convert(str(self.film), str(WORK / "out"), s, seen.append, keep=str(WORK / "film.part"))
        for l in r["levels"]:
            box = WORK / "out" / ("v%d" % l["q"])
            lines = (box / "index.m3u8").read_text()
            self.assertIn("#EXT-X-ENDLIST", lines)
            self.assertAlmostEqual(sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", lines)), 40, delta=0.2)
            n = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(box / "index.m3u8")], capture_output=True, text=True)
            self.assertEqual((re.search(r"\d+", n.stdout).group(), n.stderr), (self.frames.setdefault(l["q"], "none") if card_ else self.frames.setdefault(l["q"], re.search(r"\d+", n.stdout).group()), ""))
        self.assertEqual([len(r["audio"]), [l["q"] for l in r["levels"]]], [1, [720, 480, 360]])
        self.assertTrue(all(0 <= x <= 1 for x in seen))
        return r

    def test_film(self):
        card("0000:01:00.0", "0x10de")
        gpu.find()
        (WORK / "calls").unlink()
        self.convert()
        self.assertTrue(self.calls() and all("h264_nvenc" in x for x in self.calls()))
        self.assertFalse(Path(gpu.ASK).exists())
        (WORK / "calls").unlink()
        self.convert(encoder="cpu")
        self.assertEqual(self.calls(), [])

    def test_vaapi_film(self):
        card("0000:00:02.0", "0x8086", render="renderD128")
        for mode in ("", "noqvbr"):
            self.mode(mode)
            gpu.find()
            self.convert()
            last = self.calls()[-1]
            self.assertLess(last.index("-vaapi_device"), last.index("-i"))
            self.assertIn("hwupload", " ".join(last))

    def test_card_fails_in_the_middle(self):
        card("0000:01:00.0", "0x10de")
        gpu.find()
        self.mode("half")
        r = self.convert()
        self.assertTrue(Path(gpu.ASK).exists(), "the card is not checked again")
        self.assertFalse((WORK / "film.part").exists())
        head = lambda q: subprocess.run([REAL, "-v", "quiet", "-i", str(WORK / "out" / ("v%d" % q) / "00000.ts"), "-map", "0:v", "-c", "copy", "-f", "h264", "-"], capture_output=True).stdout
        self.assertIn(b"x264", head(r["levels"][0]["q"]))

    def test_keys_exist(self):
        """Every key is known to the ffmpeg of this system (Ubuntu 22.04, 24.04 and 26.04 have different ones)."""
        for one in ({"kind": "nvenc"}, {"kind": "vaapi", "mode": "QVBR", "low": 1, "device": "/dev/dri/none"}, {"kind": "vaapi", "mode": "VBR", "low": 0, "device": "/dev/dri/none"}):
            r = subprocess.run([REAL, "-hide_banner", "-v", "error", "-f", "lavfi", "-i", "testsrc2=d=1", "-pix_fmt", "yuv420p"] + gpu.args(one, "medium", 25.5, 2800) + ["-g", "100", "-f", "null", "-"], capture_output=True, text=True)
            self.assertNotRegex(r.stderr, r"Unrecognized option|Option .* not found|Unable to parse|Undefined constant|Error parsing|Unknown encoder|Possible tunes|out of range")
            self.assertNotEqual(r.returncode, 0, "a graphics card in the test machine?")
            known = subprocess.run([REAL, "-hide_banner", "-h", "encoder=h264_" + one["kind"]], capture_output=True, text=True).stdout
            for x in ("QVBR", "VBR", "-low_power") if one["kind"] == "vaapi" else ("p1", "p4", "p5", "p6", "hq", "vbr", "-cq", "-no-scenecut", "-forced-idr", "-spatial-aq", "-rc-lookahead"):
                self.assertRegex(known, r"(?m)^\s+%s\s" % re.escape(x))
            print("  ", one["kind"], one.get("mode", ""), r.stderr.strip().splitlines()[0][:140])


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
