"""Offline 30 s Uzbek subtitle check with real voices and real recognition.

Use the same TASMA_SRC and TASMA_VOICE_FIXTURES as tts136.py. The two tracks
contain the same speech. Only the second one has 5.1 audio and a two-second
delay. No subtitle file is supplied. Run as a standalone test.
"""

import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import unittest
from unittest.mock import patch
import wave

from tts136 import WEIGHTS

LINES = (
    ("O‘sha kuni bekatga juda erta keldim.", "Ўша куни бекатга жуда эрта келдим."),
    ("Atrof jim, hali ko‘chada hech kim yo‘q edi.", "Атроф жим, ҳали кўчада ҳеч ким йўқ эди."),
    ("Birdan orqamdan tanish ovoz eshitildi.", "Бирдан орқамдан таниш овоз эшитилди."),
    ("Siz ham Samarqandga ketyapsizmi?", "Сиз ҳам Самарқандга кетяпсизми?"),
    ("Burilib qarasam, eski do‘stim ekan!", "Бурилиб қарасам, эски дўстим экан!"),
)
STARTS = (1, 6, 11, 16, 21)
RATE = 48000
MODEL = "v5_cis_base_nostress"
VID = "filmaaaa11"
SOURCE = Path(os.environ.get("TASMA_SRC", Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0, str(SOURCE / "tests"))
from seo23 import Local
from search import c
import subs


def voice(cache):
    import torch

    torch.set_num_threads(2)
    filename = cache / (MODEL + ".pt")
    with filename.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != WEIGHTS[MODEL]:
            raise ValueError("Unexpected Silero model")
    return torch.package.PackageImporter(str(filename)).load_pickle("tts_models", "model")


def render(model, output, script=1, delay=0):
    """Make a mono fixture. Leave gaps between lines so timing is observable."""
    sound = bytearray(2 * RATE * 30)
    lengths = []
    for start, pair in zip(STARTS, LINES, strict=True):
        x = model.apply_tts(text=pair[script], speaker="uzb_saida", sample_rate=RATE)
        raw = (x * 32767).clamp(-32768, 32767).short().numpy().tobytes()
        if not (RATE // 2 < len(raw) < 9 * RATE and x.abs().max().item() > 0.001):
            raise ValueError("Unexpected length or empty recording")
        offset = (start + delay) * RATE * 2
        sound[offset:offset + len(raw)] = raw
        lengths.append(round(len(raw) / (2 * RATE), 2))
    with wave.open(str(output), "wb") as dst:
        dst.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        dst.writeframes(sound)
    return lengths


def tracks(root, audio):
    def encode(directory, offset, *args):
        out = root / directory
        out.mkdir()
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", *args, "-output_ts_offset", str(offset),
            "-hls_time", "6", "-hls_playlist_type", "vod", str(out / "index.m3u8"),
        ], check=True, timeout=60)

    encode("v360", 1, "-f", "lavfi", "-i", "color=s=640x360:r=5:d=30", "-c:v",
           "libx264", "-g", "30", "-bf", "0", "-preset", "ultrafast")
    encode("a0", 1, "-i", str(audio), "-ac", "2", "-c:a", "aac", "-b:a", "160k")
    encode("a1", 3, "-i", str(audio), "-t", "28", "-af", "pan=5.1|FC=c0",
           "-c:a", "aac", "-b:a", "256k")


@unittest.skipUnless(os.environ.get("TASMA_VOICE_FIXTURES") and (SOURCE / "app/ai.py").is_file(),
                     "Set TASMA_SRC and TASMA_VOICE_FIXTURES for the 1.36 test")
class Preview(Local):
    def call(self, method, path, **values):
        res = self.boss.open(path, method=method, json=values or None, headers={"X-Panel": "1"})
        self.assertEqual(res.status_code, 200, res.status)
        return res

    def check_file(self, text, cues):
        # SRT and WebVTT encode integer milliseconds. Ignore only sub-ms
        # floating-point representation differences introduced during parsing.
        def comparable(a, b, line):
            return round(a * 1000), round(b * 1000), line

        self.assertEqual([comparable(a, b, line) for a, b, line, _ in subs.parse(text)],
                         [comparable(*cue) for cue in cues])

    def draft(self, ai, track, shift):
        path = "/api/videos/" + VID + "/ai"
        job = self.call("POST", path, audio=track).json["job"]
        self.assertEqual(job["state"], "queued")
        self.assertEqual(self.call("POST", path, audio=track).json["job"]["id"], job["id"])
        row = self.db.execute("SELECT * FROM ai WHERE id=?", (job["id"],)).fetchone()
        self.assertTrue(ai.work(self.db, dict(row), ai.installed()))
        url = "/api/ai/" + job["id"]
        result = self.call("GET", url).json
        info, cues = result["job"], result["cues"]
        print("Track", track, info["lang"], len(cues), "cues,", round(info["spent"], 2),
              "s elapsed, intervals", [(a, b) for a, b, _ in cues], flush=True)
        self.assertEqual((info["state"], info["lang"], info["shown"]), ("ready", "uz", 0))
        self.assertEqual(info["lines"], len(cues))
        self.assertTrue(all(0 <= a < b <= 30 and text.strip() for a, b, text in cues))
        self.assertTrue(all(x[1] <= y[0] for x, y in zip(cues, cues[1:])))
        for start in STARTS:
            self.assertTrue(any(abs(a - start - shift) <= 1.0 for a, _, _ in cues), start)
        for ext in ("srt", "vtt"):
            text = self.call("GET", url + "/file." + ext).get_data(as_text=True)
            self.check_file(text, cues)
        return url, info, cues

    def test_subtitle_preview(self):
        import ai

        cache = Path(os.environ["TASMA_VOICE_FIXTURES"]).resolve()
        self.put(ai, "BOX", str(cache / "asr"))
        with patch.dict(os.environ, TASMA_AI=ai.BOX):
            self.assertEqual(ai.installed()["id"], "gigaam-multilingual-v2")
            print("Recognition threads", ai.threads(), flush=True)
            root = Path(c.HLS, VID)
            wav = root / "uz.wav"
            print("Voice lengths", render(voice(cache), wav), flush=True)
            tracks(root, wav)
            audio = [dict(n=n, lang="uz", name="O‘zbekcha", default=n == 0, ch=k)
                     for n, k in enumerate((2, 6))]
            self.db.execute("UPDATE videos SET duration=30, levels=?, audio=? WHERE id=?",
                            (json.dumps([{"q": 360}]), json.dumps(audio), VID))
            results = []
            for i, shift in enumerate((0, 2)):
                path = str(root / f"a{i}" / "index.m3u8")
                channels = subprocess.check_output([
                    "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                    "stream=channels", "-of", "json", path,
                ])
                self.assertEqual(json.loads(channels)["streams"][0]["channels"], audio[i]["ch"])
                offset = ai.starts(path) - ai.starts(str(root / "v360/index.m3u8"))
                self.assertAlmostEqual(offset, shift, delta=0.05)
                results.append(self.draft(ai, i, shift))
            self.assertNotEqual(results[0][0], results[1][0])
            stereo, surround = results[0][2], results[1][2]
            self.assertEqual(len(stereo), len(surround))
            for (a, b, _), (x, y, _) in zip(stereo, surround):
                self.assertAlmostEqual(x - a, 2, delta=0.25)
                self.assertAlmostEqual(y - b, 2, delta=0.25)
            hidden = self.db.execute("SELECT subs FROM videos WHERE id=?", (VID,)).fetchone()
            self.assertEqual(json.loads(hidden[0]), [])
            url, info, cues = results[1]
            data = self.call("POST", url + "/publish", rev=info["rev"], lang="uz").json
            self.assertEqual(data["job"]["shown"], info["rev"])
            published = Path(c.meta_path(VID, "%d.vtt" % data["job"]["sub"])).read_text()
            self.check_file(published, cues)
            print("Max child RSS (MiB)", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024)


if __name__ == "__main__":
    unittest.main()
