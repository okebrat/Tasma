"""Jonli efir xizmati: manbalar, uzluksiz ro'yxat, zaxiraga o'tish, xizmat qayta ishga tushishi. Internetsiz, haqiqiy ffmpeg bilan.

    python3 tests/efir.py
"""
import atexit
import functools
import http.server
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOX = tempfile.mkdtemp(prefix="tasma-efir-")
SHM = "/dev/shm/tasma-sinov-%d" % os.getpid()
os.environ.update(TASMA_DATA=BOX + "/data", TASMA_SHM=SHM, TASMA_LINK_SECRET="s", TASMA_SECRET_KEY="s", TASMA_DEV="1", PYTHONDONTWRITEBYTECODE="1",
                  TASMA_RUN=BOX + "/run", TASMA_RUN_STATS=BOX + "/run2")
atexit.register(lambda: subprocess.run(["rm", "-rf", SHM, BOX]))
os.makedirs(BOX + "/data")
os.makedirs(BOX + "/src")
sys.path.insert(0, str(ROOT / "app"))
import common as c
import ingest
import live

INFO = {"v": 0, "a": 1, "codec": "h264", "w": 1920, "h": 1080, "fps": 25.0, "profile": "High", "level": 40, "pix": "yuv420p", "laced": False,
        "acodec": "aac", "aprof": "LC", "ch": 2, "square": True}


def until(f, secs=40, step=0.2):
    end = time.time() + secs
    while time.time() < end:
        r = f()
        if r:
            return r
        time.sleep(step)
    return f()


class Rules(unittest.TestCase):
    def test_sources(self):
        self.assertEqual(live.clean([{"url": " http://a.uz/x.m3u8 ", "agent": " Mening  TV ", "referer": ""}, {"url": ""}]), [{"url": "http://a.uz/x.m3u8", "agent": "Mening TV"}])
        self.assertEqual(live.clean([{"url": "udp://@239.0.0.1:1234"}]), [{"url": "udp://@239.0.0.1:1234"}])
        for wrong in ([], [{"url": "file:///etc/passwd"}], [{"url": "/etc/passwd"}], [{"url": "concat:a|b"}], [{"url": "http://a b"}], [{"url": "http://a\r\nX: 1"}], [{"url": "http://"}],
                      [{"url": "http://a/%d" % i} for i in range(6)], None, "http://a"):
            with self.assertRaises(ValueError):
                live.clean(wrong)
        self.assertEqual(live.clean([{"url": "http://a/", "agent": "x\r\nCookie: 1"}])[0]["agent"], "x Cookie: 1")      # qo'shimcha sarlavha qo'shib bo'lmaydi

    def test_no_secrets_in_log(self):
        self.assertEqual(live.place("rtsp://admin:parol@10.0.0.5:554/ch1?key=abc"), "rtsp://10.0.0.5:554")
        ch = live.Channel({"id": "kanalaaaa1", "version": 1, "title": "x", "sources": '[{"url": "http://a/"}]', "qualities": "[]", "back": 0, "asis": 0, "record": 0, "key": ""}, {})
        ch.tail.append("Error opening input file rtsp://admin:parol@10.0.0.5:554/ch1?key=abc.")
        self.assertNotIn("parol", ch.last_words())
        self.assertNotIn("abc", ch.last_words("http://a.uz/live?token=abc: 403"))
        self.assertNotIn("0123456789ab", ch.last_words("Error opening srt://127.0.0.1:8890?streamid=read:efir/kanalaaaa1-0123456789ab: gone"))

    def test_push(self):
        self.assertEqual(live.clean([{"url": "push", "agent": "x"}, {"url": "push"}, {"url": "http://a/"}]), [{"url": "push"}, {"url": "http://a/"}])
        self.assertEqual(live.place("push"), "OBS, camera")
        key = ingest.new_key()
        g = ingest.Guard()
        g.keys = {"kanalaaaa1": key}
        ask = lambda path, action="publish", ip="8.8.8.8": g.allows({"action": action, "path": path, "ip": ip})
        self.assertTrue(ask(ingest.path("kanalaaaa1", key)))
        for wrong in (ingest.path("kanalaaaa1", "0" * 24), ingest.path("kanalaaaa2", key), "efir/kanalaaaa1", "efir/kanalaaaa1-", "", "x/" + ingest.path("kanalaaaa1", key), ingest.path("kanalaaaa1", key) + "\n", None, 5):
            self.assertFalse(ask(wrong), wrong)
        g.keys = {}                                        # kanal to'xtatildi
        self.assertFalse(ask(ingest.path("kanalaaaa1", key)))
        self.assertFalse(ask(ingest.path("kanalaaaa2", "")))
        self.assertTrue(ask("har/qanday", "read", "127.0.0.1"))      # faqat shu serverning o'zi o'qiydi
        self.assertFalse(ask("har/qanday", "read"))
        self.assertFalse(g.allows({"action": "api", "path": ""}))

    def test_phone(self):
        for w, h, want in ((320, 180, (1280, 720)), (1280, 720, (1280, 720)), (360, 640, (720, 1280))):
            info = dict(INFO, w=w, h=h, phone=True)
            levels = live.plan(info, [360])
            self.assertEqual((levels[0]["w"], levels[0]["h"], levels[0]["q"], levels[0]["copy"], levels[0]["fps"]), (*want, 720, False, 30.0))
            self.assertIn("pad=%d:%d" % want, " ".join(live.command({"url": "rtsp://a/"}, info, levels, "/x")))

    def test_dial(self):
        opts, url = live.dial({"url": "http://a/x.ts", "agent": "TV/1", "referer": "https://film.uz/kino"})
        self.assertEqual(opts[opts.index("-user_agent") + 1], "TV/1")
        self.assertEqual(opts[opts.index("-headers") + 1], "Referer: https://film.uz/kino\r\nOrigin: https://film.uz\r\n")
        self.assertIn(live.AGENT, live.dial({"url": "https://a/x.ts"})[0])
        self.assertEqual(live.dial({"url": "udp://@239.0.0.1:1234"})[1], "udp://@239.0.0.1:1234?fifo_size=1000000&overrun_nonfatal=1")
        self.assertEqual(live.dial({"url": "udp://@239.0.0.1:1234?fifo_size=5"})[1].count("fifo_size"), 1)

    def test_plan(self):
        self.assertEqual([(l["dir"], l["q"], l["copy"]) for l in live.plan(INFO, [1080, 720, 360])], [("v0", 1080, True), ("v1", 720, False), ("v2", 360, False)])
        for change in ({"codec": "hevc"}, {"codec": "mpeg2video"}, {"laced": True}, {"pix": "yuv420p10le"}, {"profile": "High 10"}, {"pix": "yuv422p"}):
            self.assertFalse(live.plan(dict(INFO, **change), [])[0]["copy"], change)
        self.assertTrue(live.plan(dict(INFO, laced=True), [], True)[0]["copy"])
        cmd = " ".join(live.command({"url": "http://a/"}, dict(INFO, laced=True), live.plan(dict(INFO, laced=True), []), "/x"))
        self.assertIn("yadif", cmd)

    def test_reasons(self):
        for text, want in (("HTTP error 403 Forbidden", live.SHUT), ("Server returned 404 Not Found", live.LOST), ("Connection refused", live.GONE), ("Invalid data found when processing input", live.PAGE), ("401 Unauthorized", live.SHUT), ("", live.GONE)):
            self.assertEqual(live.why(text), want)


class TapeTest(unittest.TestCase):
    """Ro'yxat: ffmpeg o'rnida bo'laklarni sinovning o'zi yozadi."""

    def setUp(self):
        self.box = tempfile.mkdtemp(dir=BOX)
        self.now = time.time()

    def tape(self, dirs=("v0",), minutes=0):
        t = live.Tape(self.box, list(dirs), minutes)
        t.begin()
        self.run_ = -1
        return t

    def feed(self, t, n=1, secs=4.0, dirs=None):
        for _ in range(n):
            self.run_ += 1
            self.now += secs
            for d in dirs or t.dirs:
                with open(os.path.join(self.box, d, "r%09d.ts" % self.run_), "wb") as f:
                    f.write(b"x" * 1000)
                with open(os.path.join(self.box, d, "run.m3u8"), "a") as f:
                    f.write("#EXTINF:%.6f,\nr%09d.ts\n" % (secs, self.run_))
            t.collect(self.now)

    def list(self, d="v0"):
        text = Path(self.box, d, "index.m3u8").read_text()
        return (int(re.search(r"MEDIA-SEQUENCE:(\d+)", text)[1]), [int(x) for x in re.findall(r"^(\d+)\.ts", text, re.M)], int(re.search(r"DISCONTINUITY-SEQUENCE:(\d+)", text)[1]),
                [int(x) for x in re.findall(r"#EXT-X-DISCONTINUITY\n(?:#.*\n)*(\d+)\.ts", text)], text)

    def test_window_and_files(self):
        t = self.tape()
        self.feed(t, 60)
        first, names, gone, cuts, text = self.list()
        self.assertEqual((names[0], len(names), gone, cuts), (first, 15, 0, []))
        self.assertEqual(names, list(range(first, first + 15)))
        left = {int(x[:-3]) for x in os.listdir(self.box + "/v0") if re.fullmatch(r"\d+\.ts", x)}
        self.assertTrue(set(names) <= left and 25 <= len(left) <= 32, len(left))       # ro'yxatdan chiqqani yana bir daqiqa turadi, keyin o'chadi
        self.assertNotIn("ENDLIST", text)
        self.assertRegex(text, r"#EXT-X-PROGRAM-DATE-TIME:\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z\n#EXTINF:4\.000000,\n\d+\.ts")

    def test_break_and_discontinuity_sequence(self):
        t = self.tape()
        self.feed(t, 5)
        n = self.list()[1][-1]
        t.begin(); self.run_ = -1
        self.feed(t, 3)
        first, names, gone, cuts, _ = self.list()
        self.assertEqual((names, cuts, gone), (list(range(n - 4, n + 4)), [n + 1], 0))
        self.feed(t, 14)                                   # uzilish joyi ro'yxatdan chiqdi: sanog'i oshadi, player adashmaydi
        first, names, gone, cuts, _ = self.list()
        self.assertEqual((cuts, gone), ([], 1))

    def test_restart_goes_on(self):
        t = self.tape()
        self.feed(t, 8)
        before = self.list()
        t = self.tape()
        self.assertEqual([x["n"] for x in t.parts], before[1])
        self.feed(t, 1)
        after = self.list()
        self.assertEqual(after[1], before[1] + [before[1][-1] + 1])
        self.assertEqual(after[3], [before[1][-1] + 1])

    def test_folder_lost(self):
        t = self.tape()
        self.feed(t, 8)
        last = self.list()[1][-1]
        for root, _, files in os.walk(self.box):
            for f in files:
                os.remove(os.path.join(root, f))
        t = self.tape()
        self.now += 60
        self.feed(t, 1)
        self.assertGreater(self.list()[1][0], last)        # raqamlar orqaga qaytmaydi: node keshidagi eski bo'lak yangisi o'rnida chiqib qolmasin

    def test_levels_together(self):
        t = self.tape(("v0", "v1"))
        self.feed(t, 3)
        self.feed(t, 1, dirs=["v0"])                       # v1 hali tayyor emas: hech biriga qo'shilmaydi
        self.assertEqual(self.list("v0")[1], self.list("v1")[1])
        self.assertEqual(len(self.list("v0")[1]), 3)

    def test_rewind(self):
        t = self.tape(minutes=30)
        self.feed(t, 500)
        self.assertEqual(len(self.list()[1]), 450)

    def test_long_break(self):
        t = self.tape()
        self.feed(t, 10)
        for x in t.parts:
            x["at"] -= 1000
        t.write()
        t = self.tape()
        self.assertFalse(t.parts)                          # o'n daqiqa oldingi bo'laklar yangi efir boshida chiqmaydi


class Recording(unittest.TestCase):
    def test_changed_picture_stays_one_video(self):
        """OBS uzilib, zaxira manba (boshqa o'lcham, ovozsiz) yozilgan bo'lsa ham, yozuv bitta video bo'ladi."""
        c.init()
        folder = os.path.join(live.REC, "kanalyozuv-1")
        os.makedirs(folder)
        kinds = [[True, "h264", 854, 480, "mp4a.40.2", 2], [False, "h264", 640, 360, "", 2], [True, "h264", 854, 480, "mp4a.40.2", 2]]
        for k, (secs, kind) in enumerate(zip((4, 3, 2), kinds)):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=%dx%d:r=25:d=%d" % (kind[2], kind[3], secs)] +
                           (["-f", "lavfi", "-i", "sine=440:r=48000:d=%d" % secs, "-c:a", "aac"] if kind[4] else []) +
                           ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-f", "mpegts", "%s/p%03d.ts" % (folder, k)], check=True)
        c.write_text(folder + "/info.json", json.dumps({"id": "kanalyozuv", "title": "Studiya", "at": time.time(), "last": 9, "secs": 9, "size": 1, "seen": 0,
                                                       "parts": [{"kind": k, "secs": s} for k, s in zip(kinds, (4, 3, 2))]}))
        con = c.db()
        before = con.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        live.finish(folder)
        rows = con.execute("SELECT * FROM videos ORDER BY created DESC").fetchall()
        self.assertEqual(len(rows) - before, 1)
        self.assertFalse(os.path.exists(folder) or os.path.exists(folder + ".xato"))
        d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_format", "-show_streams", c.source_path(rows[0]["id"])], capture_output=True, text=True).stdout)
        self.assertAlmostEqual(float(d["format"]["duration"]), 9, delta=0.6)
        self.assertEqual([(x["codec_name"], x.get("width")) for x in d["streams"]], [("h264", 854), ("aac", None)])
        self.assertTrue(rows[0]["title"].startswith("Studiya ") and "(" not in rows[0]["title"])
        con.execute("DELETE FROM videos WHERE id=?", (rows[0]["id"],))
        os.remove(c.source_path(rows[0]["id"]))


class Handler(http.server.SimpleHTTPRequestHandler):
    seen = []
    log_message = lambda *a: None

    def do_GET(self):
        Handler.seen.append((self.path, self.headers.get("User-Agent"), self.headers.get("Referer")))
        if self.path.startswith("/yopiq/"):
            if self.headers.get("User-Agent") != "MeningTV/1":
                return self.send_error(403)
            self.path = self.path[6:]
        return super().do_GET()


class Service(unittest.TestCase):
    """Haqiqiy xizmat, haqiqiy ffmpeg."""
    kids = []

    @classmethod
    def setUpClass(cls):
        c.init()
        cls.con = c.db()
        cls.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=BOX + "/src"))
        threading.Thread(target=cls.web.serve_forever, daemon=True).start()
        cls.root = "http://127.0.0.1:%d" % cls.web.server_address[1]
        cls.a = cls.cast("a")
        cls.b = cls.cast("b", codec=["-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "log-level=none:keyint=50:min-keyint=50", "-tag:v", "hvc1"], audio=["-c:a", "ac3", "-ac", "6"])
        cls.start()

    @classmethod
    def cast(cls, name, codec=("-c:v", "libx264", "-preset", "ultrafast", "-g", "50", "-bf", "2"), audio=("-c:a", "aac", "-ac", "2")):
        p = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-re", "-f", "lavfi", "-i", "testsrc2=s=854x480:r=25", "-f", "lavfi", "-i", "sine=440:r=48000", *codec, "-pix_fmt", "yuv420p",
                              *audio, "-f", "hls", "-hls_time", "2", "-hls_list_size", "6", "-hls_flags", "delete_segments", "%s/src/%s.m3u8" % (BOX, name)])
        cls.kids.append(p)
        return p

    @classmethod
    def start(cls):
        cls.p = subprocess.Popen([sys.executable, "live.py"], cwd=ROOT / "app")

    @classmethod
    def stop(cls, how=signal.SIGTERM):
        cls.p.send_signal(how)
        cls.p.wait(20)

    @classmethod
    def tearDownClass(cls):
        cls.stop()
        for p in cls.kids:
            p.kill()

    def add(self, vid, urls, **k):
        k = dict({"title": vid, "qualities": "[]", "back": 0}, **k)
        self.con.execute("INSERT INTO channels(id,sources,created,%s) VALUES(?,?,?%s)" % (",".join(k), ",?" * len(k)),
                         (vid, json.dumps([u if isinstance(u, dict) else {"url": self.root + u} for u in urls]), time.time(), *k.values()))

    def st(self, vid):
        return live.state().get(vid) or {}

    def names(self, vid, d="v0"):
        text = Path("%s/live/%s/%s/index.m3u8" % (c.DATA, vid, d)).read_text()
        return [int(x) for x in re.findall(r"^(\d+)\.ts", text, re.M)], text

    def test_1_on_air_and_failover(self):
        until(lambda: os.path.exists(BOX + "/src/a.m3u8") and os.path.exists(BOX + "/src/b.m3u8"))
        vid = "kanalaaaa1"
        self.add(vid, ["/a.m3u8", {"url": self.root + "/yopiq/b.m3u8", "agent": "MeningTV/1", "referer": "https://film.uz/"}], qualities="[240]")
        self.assertTrue(until(lambda: live.on_air(self.st(vid))), self.st(vid))
        time.sleep(9)
        s = self.st(vid)
        self.assertEqual([(l["q"], l["copy"]) for l in s["levels"]], [(480, True), (240, False)])
        self.assertTrue(os.path.islink("%s/live/%s" % (c.DATA, vid)))
        self.assertTrue(os.path.getsize("%s/live/%s/poster.jpg" % (c.DATA, vid)) > 1000)
        self.assertIn("v1/index.m3u8", live.master_text(vid))
        # Hamma sifat bitta kadrda kesilgan va vaqti bir xil
        names = self.names(vid)[0]
        self.assertEqual(names, self.names(vid, "v1")[0])
        for n in names[-2:]:
            at = []
            for d in ("v0", "v1"):
                r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", "%s/live/%s/%s/%d.ts" % (c.DATA, vid, d, n)],
                                   capture_output=True, text=True).stdout.splitlines()[0].split(",")
                self.assertIn("K", r[1])
                at.append(float(r[0]))
            self.assertAlmostEqual(at[0], at[1], delta=0.045)
        self.a.kill()
        for x in os.listdir(BOX + "/src"):
            if x.startswith("a"):
                os.remove(BOX + "/src/" + x)
        t0 = time.time()
        self.assertTrue(until(lambda: self.st(vid).get("source") == 1 and self.st(vid).get("state") == "on", 60), self.st(vid))
        took = time.time() - t0
        self.assertLess(took, 30)
        print("zaxiraga %.1f soniyada o'tdi" % took, flush=True)
        time.sleep(5)
        after, text = self.names(vid)
        self.assertEqual(after, list(range(after[0], after[0] + len(after))))
        self.assertEqual(text.count("#EXT-X-DISCONTINUITY\n"), 1)
        self.assertTrue(any(x[1:] == ("MeningTV/1", "https://film.uz/") for x in Handler.seen))
        self.assertFalse(self.st(vid)["levels"][0]["copy"])           # H.265 manba H.264 ga o'giriladi

    def test_2_service_restarts(self):
        vid = "kanalaaaa1"
        for how in (signal.SIGTERM, signal.SIGKILL):
            before = self.names(vid)[0]
            self.stop(how)
            if how == signal.SIGKILL:
                subprocess.run(["pkill", "-9", "-f", SHM])            # systemd ham xizmat guruhidagi hamma jarayonni to'xtatadi
            self.start()
            time.sleep(1.5)
            self.assertTrue(until(lambda: live.on_air(self.st(vid)), 10))
            self.assertTrue(until(lambda: self.names(vid)[0][-1] > before[-1] + 1, 40), (before, self.names(vid)[0]))
            after = self.names(vid)[0]
            self.assertEqual(after, list(range(after[0], after[0] + len(after))))
            self.assertLess(after[0], before[-1])                     # oldingi bo'laklar ro'yxatda qoldi
            self.assertEqual(self.st(vid)["source"], 1)

    def test_2b_recording(self):
        """Uzilish va xizmatning o'chib qolishi bitta videoda qoladi."""
        vid = "kanalaaaa1"
        rec = lambda: (self.st(vid).get("rec") or {}).get("secs", 0)
        self.con.execute("UPDATE channels SET record=1 WHERE id=?", (vid,))
        self.assertTrue(until(lambda: rec() >= 8), self.st(vid))
        self.stop(signal.SIGKILL)
        subprocess.run(["pkill", "-9", "-f", SHM])
        self.start()
        self.assertTrue(until(lambda: rec() >= 20, 60), self.st(vid))
        self.con.execute("UPDATE channels SET record=0 WHERE id=?", (vid,))
        row = until(lambda: self.con.execute("SELECT * FROM videos").fetchone(), 40)
        self.assertTrue(row and row["status"] == "queued" and row["title"].startswith(vid + " "))
        d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_format", "-show_streams", c.source_path(row["id"])], capture_output=True, text=True).stdout)
        self.assertGreater(float(d["format"]["duration"]), 18)
        self.assertEqual([s["codec_name"] for s in d["streams"]], ["h264", "aac"])
        self.assertTrue(until(lambda: not os.listdir(live.REC), 10), os.listdir(live.REC))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM videos").fetchone()[0], 1)

    def test_3_wrong_source_tells_why(self):
        self.add("kanalaaaa2", ["/yoq.m3u8"])
        self.add("kanalaaaa3", ["/yopiq/b.m3u8"])
        self.assertTrue(until(lambda: self.st("kanalaaaa2").get("state") == "bad" and self.st("kanalaaaa3").get("state") == "bad", 40))
        self.assertEqual(self.st("kanalaaaa2")["error"], live.LOST)
        self.assertEqual(self.st("kanalaaaa3")["error"], live.SHUT)

    def test_4_rewind_on_disk_then_off(self):
        self.add("kanalaaaa4", [{"url": self.root + "/yopiq/b.m3u8", "agent": "MeningTV/1"}], back=30)
        self.assertTrue(until(lambda: live.on_air(self.st("kanalaaaa4")), 60), self.st("kanalaaaa4"))
        path = c.DATA + "/live/kanalaaaa4"
        self.assertTrue(os.path.isdir(path) and not os.path.islink(path))
        self.con.execute("UPDATE channels SET active=0")
        self.assertTrue(until(lambda: not live.state(), 20))
        self.assertTrue(until(lambda: not [x for x in os.listdir(c.DATA + "/live") if x.startswith("kanal")] and not os.listdir(SHM), 40), (os.listdir(c.DATA + "/live"), os.listdir(SHM)))
        self.assertFalse(subprocess.run(["pgrep", "-f", SHM], capture_output=True, text=True).stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
