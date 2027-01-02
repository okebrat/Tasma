"""AI subtitles: words into lines, the queue, pauses and crashes, the panel API, the installer. The speech program is replaced with a small stand-in.

python3 tests/ai.py        needs Flask and ffmpeg
"""
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
HOME = Path(tempfile.mkdtemp())
os.environ.update(TASMA_AI=str(HOME / "box"), TASMA_RUN=str(HOME / "run"), TASMA_SECRET_KEY="x", TASMA_LINK_SECRET="x", TASMA_DATA=str(HOME / "data"))
import ai                                                            # noqa: E402
import aiset                                                         # noqa: E402
import app                                                           # noqa: E402
import common as c                                                   # noqa: E402
import subs                                                          # noqa: E402
import worker                                                        # noqa: E402

# the stand-in hears tones: 300 Hz is "Gap3.", 400 Hz is "Gap4." and so on. Files next to it make it slow or make it die
FAKE = '''
import os, time
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class Any: pass
class VadModelConfig:
    def __init__(self): self.silero_vad, self.sample_rate = Any(), 0; self.silero_vad.window_size = 512
class Part:
    def __init__(self, start, samples): self.start, self.samples = start, samples
class VoiceActivityDetector:
    def __init__(self, conf, buffer_size_in_seconds=0):
        assert os.path.getsize(conf.silero_vad.model) and conf.sample_rate == 16000
        self.n, self.open, self.quiet, self.out = 0, None, 0, []
    def accept_waveform(self, x):
        assert len(x) == 512
        loud = max(x) > 0.02
        if loud and self.open is None: self.open = Part(self.n, [])
        if self.open:
            self.open.samples += x
            self.quiet = 0 if loud else self.quiet + 1
            if self.quiet >= 9: self.close(9 * 512)
        self.n += len(x)
    def close(self, cut):
        self.open.samples = self.open.samples[:-cut] if cut else self.open.samples
        self.out.append(self.open); self.open, self.quiet = None, 0
    def is_speech_detected(self): return self.open is not None
    current_segment = property(lambda self: self.open or Part(-1, []))
    front = property(lambda self: self.out[0])
    def empty(self): return not self.out
    def pop(self): self.out.pop(0)
    def flush(self): self.open and self.close(0)
class Stream:
    def accept_waveform(self, rate, x): self.x = x
class OfflineRecognizer:
    @classmethod
    def from_transducer(cls, **k):
        assert all(os.path.getsize(k[n]) for n in ("encoder", "decoder", "joiner", "tokens")) and k["feature_dim"] == 64
        if os.path.exists(os.path.join(HERE, "broken")): os.kill(os.getpid(), 9)
        return cls()
    def create_stream(self): return Stream()
    def decode_stream(self, s):
        if os.path.exists(os.path.join(HERE, "slow")): time.sleep(0.7)
        die = os.path.join(HERE, "die")
        if os.path.exists(die):
            left = int(open(die).read())
            if not left: os.kill(os.getpid(), 9)
            open(die, "w").write(str(left - 1))
        s.result, words, at = Any(), [], None
        x, k = s.x, 0
        while k + 1600 <= len(x):                                   # every 0.1 s: which tone is it
            piece = x[k:k + 1600]
            if max(piece) > 0.02 and min(abs(v) for v in (max(piece), min(piece))) > 0.02:
                tone = round(sum(1 for a, b in zip(piece, piece[1:]) if a <= 0 < b) / 10)
                if at is None: at = k / 16000; seen = []
                seen.append(tone)
            elif at is not None: words.append((at, k / 16000, max(seen, key=seen.count))); at = None
            k += 1600
        if at is not None: words.append((at, len(x) / 16000, max(seen, key=seen.count)))
        s.result.tokens = [t for a, b, n in words for t in (" ", "Ga", "p%d" % n, ".")]
        s.result.timestamps = [v for a, b, n in words for v in (a, a, a + 0.1, b)]
'''
NO_LIMITS = {"ram": 1}


def put_program(box=HOME / "box"):
    shutil.rmtree(box, ignore_errors=True)
    (box / "engine").mkdir(parents=True)
    (box / "model").mkdir()
    (box / "engine/sherpa_onnx.py").write_text(FAKE)
    for n in ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt", "vad.onnx"):
        (box / "model" / n).write_text("x")
    (box / "ready.json").write_text(json.dumps(dict(NO_LIMITS, engine="engine", model="model", name="Test", dim=64, langs=["uz"])))


def film(folder, seconds, tones, late=0.0, tracks=1):
    """An HLS copy like the one the converter makes: v360 and a0. tones: {second: number}, each lasts 1 s; late: the audio starts later than the picture."""
    sound = "+".join("between(t,%s,%s)*0.3*sin(2*PI*%d*t)" % (a, a + 1, n * 100) for a, n in tones.items()) or "0"
    for k in range(tracks):
        (folder / ("a%d" % k)).mkdir(parents=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "aevalsrc='%s':s=48000:d=%s" % (sound, seconds), "-c:a", "aac", "-output_ts_offset", str(1 + late),
                        "-hls_time", "6", "-hls_playlist_type", "vod", str(folder / ("a%d" % k) / "index.m3u8")], check=True)
    (folder / "v360").mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=160x90:r=5:d=%s" % seconds, "-c:v", "libx264", "-bf", "0", "-preset", "ultrafast", "-output_ts_offset", "1",
                    "-hls_time", "6", "-hls_playlist_type", "vod", str(folder / "v360/index.m3u8")], check=True)


class Lines(unittest.TestCase):
    def test_words(self):
        """The model's pieces become words; the punctuation mark does not stretch the word, a separate space piece starts a new one."""
        got = ai.spread([" Sa", "lom", ",", " ", "du", "nyo", "!"], [0.5, 0.7, 2.0, 2.1, 2.2, 2.4, 3.9], 10, 14)
        self.assertEqual([w for _, _, w in got], ["Salom,", "dunyo!"])
        self.assertEqual(got[0][:2], (10.5, 11.0))
        self.assertEqual(got[1][:2], (12.2, 12.7))
        self.assertEqual(ai.spread([], [], 0, 1), [])
        self.assertEqual([w for _, _, w in ai.spread(["▁a", "b", "▁c"], [0, .1, .2], 0, 1)], ["ab", "c"])

    def test_compose(self):
        """No line is longer than it can be read, nothing is lost, the order and the times are right."""
        words, t = [], 0
        text = ("Bugun ertalab biz bozorga bordik, u yerda juda ko‘p odam bor edi. Keyin uyga qaytdik. " * 12 + "Supercalifragilisticexpialidocious" * 3).split()
        for k, w in enumerate(text):
            words.append((round(t, 2), round(t + 0.3, 2), w))
            t += 0.34 + (1.5 if k % 23 == 22 else 0)
        cues = ai.compose(words)
        self.assertEqual(" ".join(x[2] for x in cues).split(), text)
        for k, (a, b, body) in enumerate(cues):
            self.assertLess(a, b)
            self.assertLessEqual(body.count("\n"), 1)
            if "Super" not in body:
                self.assertTrue(all(len(x) <= ai.WIDE for x in body.split("\n")), body)
            self.assertLessEqual(b - a, ai.LAST + 1)
            if k:
                self.assertLessEqual(cues[k - 1][1], a)
        self.assertEqual(ai.compose([]), [])
        ends = sum(1 for x in cues if x[2][-1] in ".,")
        self.assertGreater(ends / len(cues), 0.6, "lines break in the middle of sentences")

    def test_check(self):
        ok = ai.check([[5, 6, "  b \r\n\r\n c "], ["1", 2.00049, "a"]], 10)
        self.assertEqual(ok, [[1.0, 2.0, "a"], [5.0, 6.0, "b\nc"]])
        for bad, word in ((None, "list"), ([[1]], "Line 1"), ([[0, 1, "a"], [float("nan"), 2, "a"]], "Line 2"), ([[2, 1, "a"]], "after the start"), ([[0, 1, " "]], "empty"),
                          ([[0, 1, "a" * 501]], "too long"), ([[99, 100, "a"]], "after the end"), ([[-1, 1, "a"]], "time"), ([[0, float("inf"), "a"]], "time"), ([{}], "Line 1"),
                          ([[0, 1, "a"]] * (subs.CUES + 1), "too many")):
            with self.assertRaises(ValueError, msg=word) as e:
                ai.check(bad, 10)
            self.assertIn(word, str(e.exception))
        ai.check([[99, 100, "a"]], None)

    def test_language(self):
        uz = [[0, 1, "Men bugun uyga bordim va u yerda o‘tirdim, lekin hech kim yo‘q edi. Bu juda yaxshi bo‘ldi."]] * 5
        ru = [[0, 1, "Я сегодня пошёл домой, но там никого не было. Это было очень хорошо."]] * 5
        self.assertEqual(ai.language(uz, ""), "uz")
        self.assertEqual(ai.language(uz, "ru"), "uz", "the dub is in Uzbek, the mark in the file is wrong")
        self.assertEqual(ai.language(ru, ""), "ru")
        self.assertEqual(ai.language(ru, "be"), "be")
        self.assertEqual(ai.language([], "kk"), "kk")
        # the panel warns when the chosen name does not fit the text; close languages with the same letters are not a mistake
        self.assertEqual(ai.seems(uz), ["uz"])
        self.assertIn("kk", ai.seems(ru))
        self.assertEqual(ai.seems([]), [])

    def test_shift(self):
        words = [(1.0, 1.5, "a"), (9.0, 9.9, "b")]
        self.assertEqual([x[0] for x in ai.finish(words, 2, 20)], [3.0, 11.0])
        self.assertEqual([x[0] for x in ai.finish(words, -5, 20)], [4.0])
        self.assertEqual([x[2] for x in ai.finish(words, 0, 5)], ["a"])


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for key in ("DATA", "UPLOADS", "HLS", "IMPORT", "META", "RUN", "RUN_STATS"):
            (self.root / key).mkdir()
            self.put(c, key, str(self.root / key))
        self.put(c, "DB_PATH", str(self.root / "test.db"))
        c.init()
        self.db = c.db()
        self.addCleanup(self.db.close)
        c.set_setting(self.db, "password", "local-test-session")
        c.set_setting(self.db, "lang", "en")
        self.client = app.app.test_client()
        with self.client.session_transaction() as s:
            s["admin"] = c.get_settings(self.db)["password"][-16:]
        put_program()
        self.put(aiset, "memory", lambda: 3800)

    def put(self, obj, key, value):
        change = patch.object(obj, key, value)
        change.start()
        self.addCleanup(change.stop)

    def video(self, vid="film000001", seconds=60, tones=None, late=0.0, tracks=1, files=True):
        names = ("O‘zbekcha", "Русский")
        self.db.execute("INSERT INTO videos(id,title,filename,status,duration,levels,audio,version,created) VALUES(?,?,?,'ready',?,?,?,1,?)",
                        (vid, "Film", "f.mkv", seconds, json.dumps([{"q": 360, "w": 640, "h": 360}]), json.dumps(
                            [{"n": k, "name": names[k], "lang": ("uz", "ru")[k], "default": not k, "ch": 2} for k in range(tracks)]), time.time()))
        if files:
            film(Path(c.HLS) / vid, seconds, tones or {}, late, tracks)
        return vid

    def call(self, method, url, want=200, **data):
        r = self.client.open(url, method=method, headers={"X-Panel": "1"}, **({"json": data} if method != "GET" else {}))
        self.assertEqual(r.status_code, want, "%s %s: %s" % (method, url, r.get_data(as_text=True)[:300]))
        return r.json

    def begin(self, vid, audio=0, **more):
        return self.call("POST", "/api/videos/%s/ai" % vid, audio=audio, **more)["job"]["id"]

    def row(self, job):
        return dict(self.db.execute("SELECT * FROM ai WHERE id=?", (job,)).fetchone())

    def run_one(self, job, stop=lambda: False):
        return ai.work(self.db, self.row(job), ai.installed(), stop)

    def words(self, job):
        return [(round(a), t) for a, _, body in ai.load_text(self.row(job)) for t in [body.replace("\n", " ")]]

    def write(self, job, cues):
        self.db.execute("UPDATE ai SET state='ready', lines=?, rev=1, lang='uz' WHERE id=?", (len(cues), job))
        os.makedirs(os.path.dirname(ai.text_path(self.row(job))), exist_ok=True)
        c.write_text(ai.text_path(self.row(job)), json.dumps(cues))


class Queue(Base):
    TONES = {3: 3, 9: 4, 15: 5, 27: 6, 41: 7, 55: 8}

    def test_whole(self):
        """Every phrase is found, and the times are the player's: here the audio starts two seconds after the picture."""
        job = self.begin(self.video(tones=self.TONES, late=2.0))
        self.assertTrue(self.run_one(job))
        row = self.row(job)
        self.assertEqual((row["state"], row["lines"], row["lang"], row["rev"]), ("ready", 6, "uz", 1))
        self.assertEqual(self.words(job), [(a + 2, "Gap%d." % n) for a, n in self.TONES.items()])
        self.assertFalse(os.path.exists(ai.raw_path(row)))
        for a, b, _ in ai.load_text(row):
            self.assertAlmostEqual(a, round(a), delta=0.25)

    def test_silence(self):
        job = self.begin(self.video(seconds=20))
        self.run_one(job)
        self.assertEqual((self.row(job)["state"], self.row(job)["lines"]), ("ready", 0))

    def test_pause_for_a_video(self):
        """A video came in: the work steps aside at once and later goes on from the same place, nothing twice and nothing lost."""
        job = self.begin(self.video(tones=self.TONES))
        (HOME / "box/slow").write_text("")
        calls = []
        real = ai.hindrance

        def busy(con, box):
            calls.append(1)
            return ai.BUSY if os.path.exists(ai.raw_path({"video_id": "film000001", "id": job})) and os.path.getsize(ai.raw_path({"video_id": "film000001", "id": job})) else real(con, box)
        with patch.object(ai, "hindrance", busy):
            self.run_one(job)
        row = self.row(job)
        self.assertEqual((row["state"], row["why"]), ("queued", "video"))
        before = len(ai.read_raw(row)[0])
        self.assertTrue(0 < before < 6, before)
        with patch.object(ai, "hindrance", lambda con, box: ""):
            self.run_one(job)
        self.assertEqual(self.words(job), [(a, "Gap%d." % n) for a, n in self.TONES.items()])

    def test_order(self):
        """What may start now: not during video processing, with too little memory or a full disk."""
        box = dict(ai.installed(), ram=1200)
        with patch.object(ai, "free_memory", lambda: 1700), patch.object(ai.shutil, "disk_usage", lambda p: type("U", (), {"free": 9e9})):
            self.assertEqual(ai.hindrance(self.db, box), "")
            self.video(files=False)
            self.db.execute("UPDATE videos SET status='queued'")
            self.assertEqual(ai.hindrance(self.db, box), ai.BUSY)
            self.db.execute("UPDATE videos SET status='ready'")
            with patch.object(ai, "free_memory", lambda: 1500):
                self.assertEqual(ai.hindrance(self.db, box), ai.MEMORY)
        with patch.object(ai, "free_memory", lambda: 9000), patch.object(ai.shutil, "disk_usage", lambda p: type("U", (), {"free": 1e6})):
            self.assertEqual(ai.hindrance(self.db, box), ai.DISK)

    def test_killed(self):
        """The program died three times in the same place (usually memory): an error with a button, not an endless circle. Then it goes on from there."""
        job = self.begin(self.video(tones=self.TONES))
        for k in range(ai.TRIES):
            self.assertEqual(self.row(job)["state"], "queued")
            (HOME / "box/die").write_text("2" if not k else "0")
            self.run_one(job)
        row = self.row(job)
        self.assertEqual(row["state"], "error")
        self.assertIn("halfway 3 times", row["error"])
        self.assertEqual(len(ai.read_raw(row)[0]), 2)
        (HOME / "box/die").unlink()
        self.assertEqual(self.call("POST", "/api/ai/%s/resume" % job)["job"]["state"], "queued")
        self.run_one(job)
        self.assertEqual(self.words(job), [(a, "Gap%d." % n) for a, n in self.TONES.items()])

    def test_half_line(self):
        """The power went off in the middle of writing: the torn line is dropped and heard again."""
        job = self.begin(self.video(files=False))
        row = self.row(job)
        os.makedirs(os.path.dirname(ai.raw_path(row)))
        good = json.dumps({"to": 4.2, "words": [[3, 4, "a"]]}) + "\n"
        for tail in ('{"to": 9, "wor', '{"to": 9, "words": [[8, 9, "b"]]}', "\0\0\0"):
            Path(ai.raw_path(row)).write_text(good + tail)
            self.assertEqual(ai.read_raw(row), ([[3, 4, "a"]], 4.2))
            self.assertEqual(Path(ai.raw_path(row)).read_text(), good)

    def test_restored(self):
        """The database came from a backup, the unfinished text did not: it is heard from the start, not from the time in the database."""
        job = self.begin(self.video(tones=self.TONES))
        self.db.execute("UPDATE ai SET at=40, state='queued'")
        self.run_one(job)
        self.assertEqual(self.words(job), [(a, "Gap%d." % n) for a, n in self.TONES.items()])

    def test_silence_is_not_heard_twice(self):
        job = self.begin(self.video(seconds=60))
        with patch.object(ai, "finish", side_effect=ai.Halt):
            self.run_one(job)
        self.assertGreater(ai.read_raw(self.row(job))[1], 30)

    def test_stop_delete_replace(self):
        """Stop, delete and a new file all work while the audio is being listened to."""
        for what in ("stop", "delete", "replace"):
            vid = self.video("film%s" % what.ljust(6, "0"), tones=self.TONES)
            job = self.begin(vid)
            (HOME / "box/slow").write_text("")
            path = ai.raw_path(self.row(job))

            def act():
                con = c.db()
                while not (os.path.exists(path) and os.path.getsize(path)):
                    time.sleep(0.02)
                if what == "stop":
                    con.execute("UPDATE ai SET state='stopped' WHERE id=?", (job,))
                elif what == "delete":
                    ai.forget(con, con.execute("SELECT * FROM ai WHERE id=?", (job,)).fetchone())
                else:
                    con.execute("UPDATE ai SET stale=1, state='stopped' WHERE video_id=?", (vid,))
                con.close()
            side = threading.Thread(target=act)
            side.start()
            self.run_one(job)
            side.join()
            left = self.db.execute("SELECT state FROM ai WHERE id=?", (job,)).fetchone()
            self.assertEqual(left and left[0], None if what == "delete" else "stopped", what)
            if what == "delete":
                ai.tidy(self.db)
                self.assertFalse(os.path.exists(path))
            if what == "replace":
                self.call("POST", "/api/ai/%s/resume" % job, 400)

    def test_no_sound(self):
        """A broken audio track is an error, not a 'no speech found'."""
        vid = self.video(tones=self.TONES)
        for f in (Path(c.HLS) / vid / "a0").glob("*.ts"):
            f.write_bytes(b"")
        job = self.begin(vid)
        for _ in range(ai.TRIES):
            self.run_one(job)
        self.assertEqual((self.row(job)["state"], self.row(job)["error"]), ("error", ai.NO_SOUND))

    def test_away(self):
        """The copy is on a server that is off: this work waits and does not hold up the next one."""
        first, second = self.begin(self.video("film00away", files=False)), self.begin(self.video("film00here", 20, {3: 3}))
        self.assertFalse(self.run_one(first))
        self.assertEqual((self.row(first)["state"], self.row(first)["why"]), ("queued", "source"))
        self.assertTrue(self.run_one(second))
        self.assertEqual(self.row(second)["state"], "ready")

    def test_service(self):
        """The service itself: picks up what was left running, stops on a signal within seconds and keeps what it found."""
        job = self.begin(self.video(tones=self.TONES))
        self.db.execute("UPDATE ai SET state='running', tries=1")
        (HOME / "box/slow").write_text("")
        env = dict(os.environ, TASMA_DATA=str(self.root), PYTHONPATH=str(ROOT / "app"))
        code = "import common as c\nfor k in ('UPLOADS','HLS','IMPORT','META'): setattr(c,k,%r+'/'+k)\nc.DB_PATH=%r\nimport ai\nai.hindrance=lambda *a:''\nai.main()" % (str(self.root), c.DB_PATH)
        for turn in range(2):
            p = subprocess.Popen([sys.executable, "-c", code], env=env, stdout=subprocess.PIPE, text=True)
            end = time.time() + 30
            while time.time() < end and not (os.path.exists(ai.raw_path(self.row(job))) and os.path.getsize(ai.raw_path(self.row(job))) if not turn else self.row(job)["state"] == "ready"):
                time.sleep(0.05)
            t = time.time()
            p.send_signal(signal.SIGTERM)
            p.wait(15)
            p.stdout.close()
            self.assertLess(time.time() - t, 8)
            (HOME / "box/slow").unlink(missing_ok=True)
            self.assertEqual(self.row(job)["state"], ("queued", "ready")[turn])
        self.assertEqual(self.words(job), [(a, "Gap%d." % n) for a, n in self.TONES.items()])


class Api(Base):
    def test_only_the_owner(self):
        self.video(files=False)
        guest = app.app.test_client()
        for method, url in (("GET", "/api/ai"), ("POST", "/api/ai"), ("GET", "/api/videos/film000001/ai"), ("POST", "/api/videos/film000001/ai"), ("GET", "/api/ai/x"), ("PUT", "/api/ai/x"),
                            ("DELETE", "/api/ai/x"), ("POST", "/api/ai/x/stop"), ("POST", "/api/ai/x/publish"), ("GET", "/api/ai/x/file.srt")):
            self.assertIn(guest.open(url, method=method, headers={"X-Panel": "1"}, json={}).status_code, (401, 403), url)
        self.assertEqual(self.client.post("/api/ai", json={"on": True}).status_code, 403, "without the panel's own mark")
        for method, url in (("GET", "/api/ai/none"), ("DELETE", "/api/ai/none"), ("POST", "/api/ai/none/publish"), ("GET", "/api/ai/none/file.vtt"), ("GET", "/api/videos/none/ai")):
            self.call(method, url, 404)

    def test_installing(self):
        """Nothing is installed until the owner agrees; the request goes to the root service as one word."""
        ask = Path(c.DATA) / "ai.request"
        shutil.rmtree(HOME / "box")
        d = self.call("GET", "/api/ai")
        self.assertEqual((d["on"], d["job"]["state"], d["offer"]["fits"]), (False, "none", True))
        self.assertTrue(4e8 < d["offer"]["usual"] < 6e8 < d["offer"]["size"] < 1e9, d["offer"])
        self.assertFalse(ask.exists())
        self.assertTrue(all(x in d["names"] for x in d["langs"]))
        self.video(files=False)
        self.call("POST", "/api/videos/film000001/ai", 409, audio=0)
        with patch.object(aiset, "memory", lambda: 1990):
            self.assertIn("4 GB", self.call("POST", "/api/ai", 400, on=True)["error"])
        self.assertFalse(ask.exists())
        self.assertEqual(self.call("POST", "/api/ai", on=True)["job"]["state"], "running")
        self.assertEqual(ask.read_text(), "on\n")
        ask.unlink()
        put_program()
        self.assertTrue(self.call("GET", "/api/ai")["on"])
        self.call("POST", "/api/ai", on=False)
        self.assertEqual(ask.read_text(), "off\n")
        box = json.loads((HOME / "box/ready.json").read_text())
        (HOME / "box/ready.json").write_text(json.dumps(dict(box, py="cp39")))
        self.assertIsNone(ai.installed(), "Ubuntu was upgraded: the program part no longer fits this Python")

    def test_start(self):
        """Two presses make one piece of work; another audio track makes its own; a finished one is not touched by a new one."""
        vid = self.video(files=False, tracks=2)
        one = self.begin(vid)
        self.assertEqual(self.begin(vid), one)
        self.assertEqual(self.begin(vid, again=True), one)
        self.assertNotEqual(self.begin(vid, 1), one)
        self.call("POST", "/api/videos/%s/ai" % vid, 400, audio=7)
        self.call("POST", "/api/videos/%s/ai" % vid, 400, audio="0")
        self.write(one, [[1, 2, "a"]])
        self.assertEqual(self.begin(vid), one)
        two = self.begin(vid, again=True)
        self.assertNotEqual(two, one)
        self.assertEqual(ai.load_text(self.row(one)), [[1, 2, "a"]])
        self.call("POST", "/api/ai/%s/stop" % two)
        three = self.begin(vid, again=True)
        self.call("POST", "/api/ai/%s/resume" % two, 409)
        self.assertEqual(len(self.call("GET", "/api/videos/%s/ai" % vid)["jobs"]), 4)
        self.assertEqual(self.call("GET", "/api/state")["videos"][0]["ai"]["id"] in (three, one, two), True)
        self.db.execute("UPDATE videos SET version=0")
        self.call("POST", "/api/videos/%s/ai" % vid, 400, audio=0)

    def test_edit_and_show(self):
        vid = self.video(files=False)
        os.makedirs(c.meta_path(vid))
        own = [{"n": 100, "own": True, "name": "O‘zbekcha", "lang": "uz", "default": True, "shift": 0, "v": 5, "hidden": False}]
        Path(c.meta_path(vid, "100.vtt")).write_text("WEBVTT\n\n00:01.000 --> 00:02.000\nown\n")
        self.db.execute("UPDATE videos SET subs=?", (json.dumps(own),))
        job = self.begin(vid)
        for method, url in (("GET", ""), ("PUT", ""), ("POST", "/publish"), ("GET", "/file.srt")):
            self.call(method, "/api/ai/%s%s" % (job, url), 409)
        self.write(job, [[1, 2.5, "Salom"], [3, 4, "dunyo"]])
        self.assertEqual(self.call("GET", "/api/ai/" + job)["cues"], [[1, 2.5, "Salom"], [3, 4, "dunyo"]])
        self.assertIsNone(self.call("GET", "/api/state")["videos"][0]["subs"][1:] or None, "nothing is shown before the owner presses the button")
        # two windows: the second one does not silently overwrite the first
        self.assertEqual(self.call("PUT", "/api/ai/" + job, rev=1, cues=[[1, 2.5, "Salom <b>&"], [3, 4, "-->"]])["job"]["rev"], 2)
        self.call("PUT", "/api/ai/" + job, 409, rev=1, cues=[[1, 2, "x"]])
        self.assertIn("Line 1", self.call("PUT", "/api/ai/" + job, 400, rev=2, cues=[[1, 1, "x"]])["error"])
        self.call("POST", "/api/ai/%s/publish" % job, 409, rev=1, lang="uz")
        self.call("POST", "/api/ai/%s/publish" % job, 400, rev=2, lang="../x")
        d = self.call("POST", "/api/ai/%s/publish" % job, rev=2, lang="uz")
        self.assertEqual(d["name"], "O‘zbekcha (AI)")
        now = json.loads(self.db.execute("SELECT subs FROM videos").fetchone()[0])
        self.assertEqual(now[0], own[0])
        self.assertEqual((now[1]["n"], now[1]["lang"], now[1]["default"]), (101, "uz", False))
        vtt = Path(c.meta_path(vid, "101.vtt")).read_text()
        self.assertEqual([x[2] for x in subs.parse(vtt)], ["Salom <b>&", "→"])
        self.assertIn("own", Path(c.meta_path(vid, "100.vtt")).read_text())
        # shown again: the same track with a new address, so that a phone does not keep the old text
        old = now[1]["v"]
        self.call("PUT", "/api/ai/" + job, rev=2, cues=[[1, 2, "Yangi"]])
        self.assertNotIn("Yangi", Path(c.meta_path(vid, "101.vtt")).read_text())
        d = self.call("POST", "/api/ai/%s/publish" % job, rev=3, lang="ru")
        self.assertEqual(d["name"], "Русский (AI)")
        now = json.loads(self.db.execute("SELECT subs FROM videos").fetchone()[0])
        self.assertEqual(len(now), 2)
        self.assertGreater(now[1]["v"], old)
        # files
        r = self.client.get("/api/ai/%s/file.srt" % job)
        self.assertEqual(r.get_data(as_text=True), "1\n00:00:01,000 --> 00:00:02,000\nYangi\n")
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertTrue(self.client.get("/api/ai/%s/file.vtt" % job).get_data(as_text=True).startswith("WEBVTT"))
        # the track is deleted in the list of subtitles: the text stays and can be shown again
        self.call("DELETE", "/api/videos/%s/subs/101" % vid)
        self.assertEqual((self.row(job)["sub"], self.row(job)["shown"]), (0, 0))
        self.call("POST", "/api/ai/%s/publish" % job, rev=3, lang="uz")
        # the text is deleted: what the viewers see stays
        self.call("DELETE", "/api/ai/" + job)
        self.call("GET", "/api/ai/" + job, 404)
        self.assertEqual(len(json.loads(self.db.execute("SELECT subs FROM videos").fetchone()[0])), 2)
        self.assertFalse([x for x in os.listdir(c.meta_path(vid)) if x.startswith("ai")])

    def test_empty(self):
        vid = self.video(files=False)
        job = self.begin(vid)
        self.write(job, [])
        self.assertIn("no lines", self.call("POST", "/api/ai/%s/publish" % job, 400, rev=1, lang="uz")["error"])

    def test_errors_in_the_panel_language(self):
        job = self.begin(self.video(files=False))
        self.db.execute("UPDATE ai SET state='error', error=?", (ai.LOST % 3,))
        for lang, word in (("uz", "3 marta"), ("ru", "3 раза"), ("en", "3 times")):
            c.set_setting(self.db, "lang", lang)
            self.assertIn(word, self.call("GET", "/api/videos/film000001/ai")["jobs"][0]["error"])
        self.assertTrue(job)

    def test_video_deleted(self):
        vid = self.video(files=False)
        job = self.begin(vid)
        self.write(job, [[1, 2, "a"]])
        self.call("DELETE", "/api/videos/" + vid)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM ai").fetchone()[0], 0)
        self.assertFalse(os.path.exists(c.meta_path(vid)))

    def test_old_database(self):
        """A database without this table gets it at the first start."""
        self.db.execute("DROP TABLE ai")
        c.init()
        c.init()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM ai").fetchone()[0], 0)


class Shop(http.server.BaseHTTPRequestHandler):
    files, log, cut = {}, [], {}

    def do_GET(self):
        data = self.files.get(self.path)
        self.log.append((self.path, self.headers.get("Range")))
        if data is None:
            return self.send_error(404)
        m = re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range") or "")
        part = data[int(m.group(1)) if m else 0:]
        self.send_response(206 if m else 200)
        self.send_header("Content-Length", str(len(part)))
        self.end_headers()
        left = self.cut.pop(self.path, None)
        self.wfile.write(part[:left])
        if left is not None:
            self.close_connection = True

    def log_message(self, *a):
        pass


class Install(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(HOME / "box", ignore_errors=True)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Shop)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.base = "http://127.0.0.1:%d/" % srv.server_port
        Shop.files, Shop.log, Shop.cut = {}, [], {}
        wheel = io.BytesIO()
        with zipfile.ZipFile(wheel, "w") as z:
            z.writestr("sherpa_onnx.py", FAKE)
        extra = io.BytesIO()
        with zipfile.ZipFile(extra, "w") as z:
            z.writestr("sherpa_onnx.libs/x.so", "x" * 5000)
        self.model = {n: [self.file(n, os.urandom(300000) if n == "encoder.onnx" else n.encode() * 10)] for n in ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt", "vad.onnx")}
        wheels = [self.file("a.whl", wheel.getvalue()), self.file("b.whl", extra.getvalue())]
        self.wheels = aiset.wheels
        for key, value in (("MODEL", dict(aiset.MODEL, files=list(self.model.items()))), ("wheels", lambda: wheels), ("memory", lambda: 3800)):
            p = patch.object(aiset, key, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(aiset.time, "sleep", lambda s: None)
        p.start()
        self.addCleanup(p.stop)

    def file(self, name, data):
        Shop.files["/" + name] = data
        return self.base + name, len(data), hashlib.sha256(data).hexdigest()

    def go(self, what="on", code=0):
        try:
            aiset.main(what)
            got = 0
        except SystemExit as e:
            got = e.code
        job = json.loads((HOME / "run/ai.json").read_text())
        self.assertEqual(got, code, job)
        return job

    def test_install_and_remove(self):
        self.assertEqual(self.go()["state"], "ok")
        box = ai.installed()
        self.assertEqual((box["name"], box["py"], box["ram"]), (aiset.MODEL["name"], ai.TAG, aiset.MODEL["ram"]))
        self.assertEqual(sorted(os.listdir(HOME / "box")), sorted(["ready.json", box["engine"], box["model"]]))
        self.assertEqual(os.stat(HOME / "box" / box["model"] / "encoder.onnx").st_mode & 0o777, 0o644)
        seen = len(Shop.log)
        self.assertEqual(self.go()["state"], "ok")
        self.assertEqual(len(Shop.log), seen, "nothing is downloaded the second time")
        self.assertEqual(self.go("off")["state"], "none")
        self.assertFalse((HOME / "box").exists())

    def test_goes_on(self):
        """The connection breaks at 200 000 bytes: the rest comes from there, not from the start."""
        Shop.cut = {"/encoder.onnx": 200000}
        self.go()
        ranges = [r for p, r in Shop.log if p == "/encoder.onnx"]
        self.assertEqual(ranges[0], None)
        self.assertRegex(ranges[1], r"bytes=[1-9]\d+-")

    def test_no_connection(self):
        """The network is gone for long: a clear message; the next try downloads only what is missing."""
        good = Shop.files.pop("/vad.onnx")
        job = self.go(code=1)
        self.assertEqual((job["state"], job["message"]), ("error", aiset.NO_NET))
        self.assertIsNone(ai.installed())
        Shop.files["/vad.onnx"] = good
        Shop.log.clear()
        self.go()
        self.assertTrue(ai.installed())
        self.assertEqual({p for p, _ in Shop.log}, {"/vad.onnx"})

    def test_wrong_file(self):
        """Another file under the same address is never installed."""
        Shop.files["/encoder.onnx"] = os.urandom(300000)
        job = self.go(code=1)
        self.assertEqual(job["message"], aiset.WRONG)
        self.assertIsNone(ai.installed())

    def test_second_source(self):
        """The first source is gone or spoiled: the same model is taken from the second one, whose file has its own size and checksum."""
        for spoil in (None, b"z" * 300000):
            shutil.rmtree(HOME / "box", ignore_errors=True)
            spare = self.file("spare.onnx", os.urandom(400000))
            Shop.files["/encoder.onnx"] = spoil
            with patch.object(aiset, "MODEL", dict(aiset.MODEL, files=[(n, p + [spare] if n == "encoder.onnx" else p) for n, p in self.model.items()])):
                self.go()
            box = ai.installed()
            self.assertEqual((HOME / "box" / box["model"] / "encoder.onnx").read_bytes(), Shop.files["/spare.onnx"])

    def test_spare_needs_more_room(self):
        """The spare copy is larger: its room is counted before it is taken, the half of the first one gives way if needed."""
        spare = self.file("spare.onnx", os.urandom(900000))
        real, asked = shutil.disk_usage, []

        def disk(free):
            def usage(path):
                box = HOME / "box"
                used = sum(x.stat().st_size for x in box.rglob("*") if x.is_file())
                asked.append(used)
                return type("U", (), {"free": aiset.RESERVE + (60 << 20) + free - used})
            return usage
        files = [(n, p + [spare] if n == "encoder.onnx" else p) for n, p in self.model.items()]
        with patch.object(aiset, "MODEL", dict(aiset.MODEL, files=files)):
            for free, fine in ((700000, False), (950000, True)):
                shutil.rmtree(HOME / "box", ignore_errors=True)
                Shop.cut = {"/encoder.onnx": 200000}
                whole, Shop.files["/encoder.onnx"] = Shop.files["/encoder.onnx"], Shop.files["/encoder.onnx"][:200000]
                Shop.log.clear()
                with patch.object(aiset.shutil, "disk_usage", disk(free)):
                    job = self.go(code=0 if fine else 1)
                Shop.files["/encoder.onnx"] = whole
                self.assertEqual("/spare.onnx" in {p for p, _ in Shop.log}, fine)
                self.assertEqual(bool(ai.installed()), fine)
                if not fine:
                    self.assertIn("Not enough disk space", job["message"])
        self.assertGreater(len(asked), 3)
        self.assertIs(shutil.disk_usage, real)

    def test_offer_holds(self):
        """The size shown before the consent is not exceeded for any supported server, and after the installation the real size is shown."""
        for tag, arch in aiset.WHEELS:
            with patch.object(aiset, "TAG", tag), patch.object(aiset, "ARCH", arch), patch.object(aiset, "wheels", self.wheels):
                o, program = aiset.offer(), sum(x[1] for x in aiset.wheels())
                self.assertEqual(o["usual"], program + sum(p[0][1] for _, p in aiset.MODEL["files"]))
                self.assertGreaterEqual(o["size"], program + sum(max(x[1] for x in p) for _, p in aiset.MODEL["files"]))
        self.go()
        self.assertEqual(aiset.offer()["taken"], sum(x.stat().st_size for x in (HOME / "box").rglob("*") if x.is_file()))

    def test_no_room_and_small_server(self):
        with patch.object(aiset.shutil, "disk_usage", lambda p: type("U", (), {"free": 5e8})):
            self.assertIn("Not enough disk space", self.go(code=1)["message"])
        with patch.object(aiset, "memory", lambda: 1990):
            self.assertEqual(self.go(code=1)["message"], aiset.SMALL)
        self.assertEqual(Shop.log, [])

    def test_does_not_start(self):
        """The program is killed or does not run on this processor: it is not marked as installed."""
        os.makedirs(HOME / "box", exist_ok=True)
        (HOME / "box/broken").write_text("")
        job = self.go(code=1)
        self.assertIn(job["message"], (aiset.OLD_CPU, aiset.SMALL))
        self.assertIsNone(ai.installed())

    def test_pinned(self):
        """Every address leads to one fixed version, and every file has a size and a checksum."""
        with patch.stopall() or patch.object(aiset, "ARCH", "x86_64"):
            places = [p for _, q in aiset.MODEL["files"] for p in q] + [(aiset.PYPI + u, n, h) for u, n, h in [*aiset.CORE.values(), *aiset.WHEELS.values()]]
        self.assertGreater(len(places), 15)
        for url, size, sha in places:
            self.assertRegex(url, r"^https://(huggingface\.co/[\w.-]+/[\w.-]+/resolve/[0-9a-f]{40}/|files\.pythonhosted\.org/packages/|github\.com/k2-fsa/sherpa-onnx/releases/download/)")
            self.assertRegex(sha, r"^[0-9a-f]{64}$")
            self.assertGreater(size, 1000)
        for tag in ("cp310", "cp312", "cp314"):                     # Ubuntu 22.04, 24.04, 26.04
            for arch in ("x86_64", "aarch64"):
                self.assertIn((tag, arch), aiset.WHEELS)


class Replaced(Base):
    def test_new_file(self):
        """The film's file is replaced: the text stays with a warning, unfinished work stops, what viewers see is not touched."""
        old, new = self.video(files=False, tracks=2), self.video("film000002", files=False)
        for v in (old, new):
            for folder, name in ((Path(c.HLS) / v, "master.m3u8"), (Path(c.meta_path(v)), "1.vtt")):
                folder.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(v)
        done, going = self.begin(old), self.begin(old, 1)
        self.write(done, [[1, 2, "a"]])
        self.call("POST", "/api/ai/%s/publish" % done, rev=1, lang="uz")
        self.db.execute("UPDATE videos SET replaces=? WHERE id=?", (old, new))
        self.assertEqual(self.call("GET", "/api/state")["videos"][0]["id"], old)
        self.call("POST", "/api/videos/%s/ai" % new, 400, audio=0)
        worker.waiting.clear()
        worker.swap(self.db)
        self.assertEqual((Path(c.HLS) / old / "master.m3u8").read_text(), new, "the replacement itself did not go through")
        self.assertEqual([(self.row(x)["state"], self.row(x)["stale"]) for x in (done, going)], [("ready", 1), ("stopped", 1)])
        self.assertEqual(self.call("GET", "/api/ai/" + done)["cues"], [[1, 2, "a"]])
        self.assertIn("replaced", next(j for j in self.call("GET", "/api/videos/%s/ai" % old)["jobs"] if j["id"] == done)["stale"])
        self.assertIn("(AI)", json.loads(self.db.execute("SELECT subs FROM videos WHERE id=?", (old,)).fetchone()[0])[0]["name"])
        self.call("PUT", "/api/ai/" + done, rev=1, cues=[[1, 2, "b"]])
        self.assertNotEqual(self.begin(old), done)


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(HOME, ignore_errors=True)
