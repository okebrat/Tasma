"""Jonli efir xizmati: manbalar, uzluksiz ro'yxat, zaxiraga o'tish, xizmat qayta ishga tushishi. Internetsiz, haqiqiy ffmpeg bilan.

    python3 tests/efir.py
"""
import atexit
import datetime
import functools
import http.server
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
import push
import schedule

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
        ch = live.Channel({"id": "kanalaaaa1", "version": 1, "title": "x", "sources": '[{"url": "http://a/"}]', "qualities": "[]", "back": 0, "asis": 0, "record": 0, "key": "", "event": ""}, {})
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
        self.assertEqual([(l["dir"], l["q"], l["copy"], l.get("same")) for l in live.plan(INFO, [1080, 720, 360])], [("v0", 1080, True, None), ("v1", 1080, True, 0), ("v2", 720, False, None), ("v3", 360, False, None)])
        self.assertEqual([l["q"] for l in live.own(live.plan(dict(INFO, w=1024, h=576), [720, 480]))], [576, 480])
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
        self.again(t)
        return t

    def again(self, t, same=None):
        t.begin(t.space(0, [d for d in t.dirs if d not in (same or {})]), same)
        self.run_ = -1

    def feed(self, t, n=1, secs=4.0, dirs=None):
        for _ in range(n):
            self.run_ += 1
            self.now += secs
            for d in dirs or [d for d in t.dirs if d not in t.same]:
                with open(os.path.join(t.run, d, "r%09d.ts" % self.run_), "wb") as f:
                    f.write(b"x" * 1000)
                with open(os.path.join(t.run, d, "run.m3u8"), "a") as f:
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
        self.again(t)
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

    def test_same_level_twice(self):
        """Zaxira manbada pastroq sifat yo'q: u sifatning ro'yxati ham davom etadi."""
        t = self.tape(("v0", "v1"))
        self.feed(t, 3)
        self.again(t, {"v1": "v0"})
        self.feed(t, 40)
        self.assertEqual(self.list("v0")[:4], self.list("v1")[:4])
        self.assertEqual(sorted(os.listdir(self.box + "/v0")), sorted(os.listdir(self.box + "/v1")))      # eskilari ikkalasida ham o'chgan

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


class TapeBreak(TapeTest):
    def test_new_broadcast_after_a_stop(self):
        """Efir tugab, keyin yangisi boshlansa, yangi tomoshabin eskisining oxirini ko'rmaydi; qisqa uzilishda va orqaga qaytarish yoqiq kanalda eskisi qoladi."""
        for minutes, gap, kept in ((0, 40, False), (0, 6, True), (30, 40, True)):
            self.box, self.now = tempfile.mkdtemp(dir=BOX), time.time() - gap - 12
            t = self.tape(minutes=minutes)
            self.feed(t, 3)
            self.again(t)
            self.assertEqual(bool(t.parts), kept, (minutes, gap))
            self.now = time.time()
            self.feed(t, 1)
            text = Path(self.box, "v0", "index.m3u8").read_text()
            self.assertEqual(text.count(".ts"), 4 if kept else 1, text)


class Networks(unittest.TestCase):
    """Ijtimoiy tarmoqlar: kalit saqlanadi, lekin panelga ham, jurnalga ham chiqmaydi."""

    def test_clean_and_keys(self):
        one = push.clean([{"kind": "youtube", "key": "abcd-efgh-ijkl", "on": True}], [])[0]
        self.assertEqual((one["url"], one["key"], one["on"]), (push.SERVERS["youtube"], "abcd-efgh-ijkl", True))
        again = push.clean([{"id": one["id"], "kind": "youtube", "url": one["url"], "key": "", "on": False}], [one])[0]
        self.assertEqual((again["id"], again["key"], again["on"]), (one["id"], "abcd-efgh-ijkl", False))      # kalit bo'sh qoldirilsa, avvalgisi
        self.assertEqual(push.shown(one)["key"], "••••jkl")
        self.assertNotIn("abcd", json.dumps(push.shown(one)))
        for bad in ({"kind": "telegram", "url": "http://x/y", "key": "k"}, {"kind": "telegram", "url": "rtmp://x/s", "key": "a b"}, {"kind": "telegram", "url": "rtmps://x/s", "key": ""}):
            with self.assertRaises(ValueError):
                push.clean([bad], [])
        self.assertEqual(push.clean([{"kind": "other", "url": "rtmp://x/live/kalit", "key": ""}], [])[0]["key"], "")
        with self.assertRaises(ValueError):
            push.clean([{"kind": "other", "url": "rtmp://x/a"}] * 13, [])
        x = {"url": "rtmps://dc4-1.rtmp.t.me/s", "key": "123:XyZ"}
        self.assertEqual(push.target(x), "rtmps://dc4-1.rtmp.t.me/s/123:XyZ")
        self.assertEqual(push.hide("Error opening rtmps://dc4-1.rtmp.t.me/s/123:XyZ: refused 123:XyZ", x), "Error opening rtmps://dc4-1.rtmp.t.me/*** refused ***")

    def test_commands(self):
        f = push.feed("/x/v0/index.m3u8", "kanal12345", True, None)
        self.assertEqual(f[f.index("-c:v") + 1], "copy")
        self.assertTrue(f[-1].endswith("/chiqish/kanal12345"))
        f = " ".join(push.feed("/x/v0/index.m3u8", "kanal12345", False, (1280, 720, 3200)))
        self.assertIn("pad=1280:720", f)
        self.assertIn("-g 60", f)
        s = push.send("kanal12345", {"url": "rtmp://a/live", "key": "k"})
        self.assertEqual(s[-1], "rtmp://a/live/k")
        self.assertIn("copy", s)

    def test_guard_lets_only_this_server_send_inside(self):
        g = ingest.Guard()
        g.outs = {"kanal12345"}
        self.assertTrue(g.allows({"action": "publish", "path": "chiqish/kanal12345", "ip": "127.0.0.1"}))
        self.assertFalse(g.allows({"action": "publish", "path": "chiqish/kanal12345", "ip": "203.0.113.9"}))
        self.assertFalse(g.allows({"action": "publish", "path": "chiqish/boshqakanal", "ip": "127.0.0.1"}))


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


class Outgoing(unittest.TestCase):
    def test_spare_source_is_always_converted(self):
        """Zaxirasi bor kanal tarmoqlarga doim bir xil ko'rinishda ketadi: H.265 zaxiraga o'tganda tarmoqdagi efir uzilmaydi."""
        level = {"copy": True, "w": 1280, "h": 720, "fps": 25, "q": 720}
        one = type("C", (), {"state": {"levels": [level], "source": 0, "target": 5}, "sources": [{"url": "push"}]})()
        two = type("C", (), {"state": {"levels": [level], "source": 0, "target": 5}, "sources": [{"url": "push"}, {"url": "rtmp://x/hevc"}]})()
        self.assertEqual(live.Channel.outgoing(one)[0], [1280, 720, 25])
        self.assertIsNone(live.Channel.outgoing(two)[0])
        two.state["source"] = 1
        self.assertIsNone(live.Channel.outgoing(two)[0])


class Interrupted(unittest.TestCase):
    """Xizmat yozuvning o'rtasida o'ldirilsa yoki disk to'lsa: qayta ishga tushganda ikki marta qo'shilmaydi."""

    def piece(self, path, secs=2):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=%d" % secs, "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-f", "mpegts", path], check=True)

    def frames(self, path):
        return int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path],
                                  capture_output=True, text=True).stdout.split()[0])

    def test_queued_once_after_a_kill_before_cleanup(self):
        c.init()
        folder = os.path.join(live.REC, "kanaltwice-1")
        os.makedirs(folder)
        self.piece(folder + "/p000.ts")
        c.write_text(folder + "/info.json", json.dumps({"id": "kanaltwice", "title": "Ikki", "at": time.time(), "last": 1, "secs": 2, "size": 1, "seen": 0,
                                                       "parts": [{"kind": [True, "h264", 320, 180, "", 0], "secs": 2}]}))
        con = c.db()
        before = {r[0] for r in con.execute("SELECT id FROM videos")}
        real = live.shutil.rmtree
        live.shutil.rmtree = lambda *a, **k: None          # navbatga qo'yildi, papka o'chmay turib xizmat o'ldi
        try:
            live.finish(folder)
        finally:
            live.shutil.rmtree = real
        self.assertTrue(os.path.exists(folder))
        live.finish(folder)                                # qayta ishga tushganda yana
        new = [r[0] for r in con.execute("SELECT id FROM videos") if r[0] not in before]
        self.assertEqual(len(new), 1, new)
        self.assertFalse(os.path.exists(folder))
        con.execute("DELETE FROM videos WHERE id=?", (new[0],))
        os.remove(c.source_path(new[0]))

    def test_last_piece_once_after_a_failed_save(self):
        c.init()
        box = tempfile.mkdtemp(dir=BOX)
        for n in (1, 2):
            self.piece("%s/%d.ts" % (box, n))
        tape = type("T", (), {"parts": [], "path": lambda self, k, n: "%s/%d.ts" % (box, n)})()
        for n in (1, 2):
            tape.parts.append({"n": n, "cut": n == 1, "s": [2.0], "size": [os.path.getsize("%s/%d.ts" % (box, n))]})
        for why in (OSError(28, "No space left on device"), SystemExit()):
            tape.parts_ = list(tape.parts)
            tape.parts = tape.parts_[:1]
            rec = live.Recorder.begin("kanaltake1", "Kesik", 0)
            rec.take(tape, ["k"], time.time())
            tape.parts = tape.parts_
            real = live.c.write_text
            live.c.write_text = lambda path, text: (_ for _ in ()).throw(why) if path.endswith("info.json") else real(path, text)
            try:
                rec.take(tape, ["k"], time.time())         # bo'lak faylga yozildi, info.json yozilmadi
            except (OSError, SystemExit):
                pass
            finally:
                live.c.write_text = real
            rec.close()
            again = live.Recorder(rec.folder)              # xizmat qayta ishga tushdi
            again.take(tape, ["k"], time.time())
            again.close()
            self.assertEqual(self.frames(rec.folder + "/p000.ts"), 100, why)
            shutil.rmtree(rec.folder)

    def test_cleanup_does_not_shorten_a_running_recording(self):
        """Astra (record132): tozalash oqimi bo'lak faylga qo'shilib, info.json hali yozilmagan lahzada yozuvni ko'rsa, uni kesmasligi kerak."""
        c.init()
        box = tempfile.mkdtemp(dir=BOX)
        for n in (1, 2):
            self.piece("%s/%d.ts" % (box, n))
        tape = type("T", (), {"parts": [{"n": 1, "cut": True, "s": [2.0], "size": [os.path.getsize(box + "/1.ts")]}], "path": lambda self, k, n: "%s/%d.ts" % (box, n)})()
        rec = live.Recorder.begin("kanalrun01", "Davom", 0)
        rec.take(tape, ["k"], time.time())
        tape.parts.append({"n": 2, "cut": False, "s": [2.0], "size": [os.path.getsize(box + "/2.ts")]})
        real, seen = live.c.write_text, []

        def slow(path, text):                              # bo'lak faylga tushdi, info.json hali eski: shu lahzada tozalash bir marta aylanadi
            if path == rec.file and not seen:
                seen.append([x.info["secs"] for x in live.recordings(own=False)])
            real(path, text)
        live.c.write_text = slow
        try:
            rec.take(tape, ["k"], time.time())
        finally:
            live.c.write_text = real
        rec.close()
        self.assertEqual(seen, [[2.0]])
        self.assertEqual(self.frames(rec.folder + "/p000.ts"), 100)
        os.makedirs(os.path.join(live.REC, "kanalnew01-1"))    # info.json hali yozilmagan yangi yozuv: o'chirilmaydi
        live.recordings(own=False)
        self.assertTrue(os.path.isdir(os.path.join(live.REC, "kanalnew01-1")))
        shutil.rmtree(os.path.join(live.REC, "kanalnew01-1"))
        shutil.rmtree(rec.folder)


class Programme(unittest.TestCase):
    """24/7 kanal dasturi: tartib, belgilangan soat, xizmat to'xtab turgandan keyin."""
    ZONE = "Asia/Tashkent"

    def items(self, *rows):
        return [{"v": v, "title": v, "dur": d * 60.0, "at": at} for v, d, at in rows]

    def t(self, h, m=0, day=1):
        return datetime.datetime(2027, 1, day, h, m, tzinfo=schedule.ZoneInfo(self.ZONE)).timestamp()

    def show(self, rows):
        return [(x["v"], datetime.datetime.fromtimestamp(x["at"], schedule.ZoneInfo(self.ZONE)).strftime("%H:%M")) for x in rows]

    def test_order_and_fixed_time(self):
        items = self.items(("a", 60, None), ("b", 90, None), ("yangilik", 20, "20:00"), ("c", 50, None))
        i, begun = schedule.place(items, {"v": "a", "i": 0, "begun": self.t(18)}, self.t(18, 30), self.ZONE)
        self.assertEqual((i, begun), (0, self.t(18)))
        self.assertEqual(self.show(schedule.ahead(items, i, begun, self.ZONE, 6)), [("a", "18:00"), ("b", "19:00"), ("yangilik", "20:00"), ("c", "20:20"), ("a", "21:10"), ("b", "22:10")])

    def test_exact_boundary(self):
        """Oldingisi aynan belgilangan soatda tugasa, o'sha soatdagi video o'tkazib yuborilmaydi."""
        items = self.items(("a", 60, "01:00"), ("b", 30, None), ("c", 30, "02:00"))
        for last in ({"v": "a", "i": 0, "begun": self.t(1)}, None):
            i, begun = schedule.place(items, last, self.t(2), self.ZONE)
            self.assertEqual((items[i]["v"], begun), ("c", self.t(2)), last)
        self.assertEqual(self.show(schedule.ahead(items, 0, self.t(1), self.ZONE, 3)), [("a", "01:00"), ("c", "02:00"), ("b", "02:30")])

    def test_after_a_break(self):
        items = self.items(("a", 60, None), ("b", 30, None))
        i, begun = schedule.place(items, {"v": "a", "i": 0, "begun": self.t(10)}, self.t(13, 10), self.ZONE)
        self.assertEqual((items[i]["v"], begun), ("a", self.t(13)))                  # 10:00 a, 11:00 b, 11:30 a, 12:30 b, 13:00 a
        self.assertEqual(schedule.place(items, None, self.t(9), self.ZONE), (0, self.t(9)))
        self.assertEqual(schedule.place(items, {"v": "a", "i": 0, "begun": self.t(9)}, self.t(9, 0, 9), self.ZONE), (0, self.t(9, 0, 9)))      # bir haftadan keyin yangidan

    def test_first_start_with_fixed_time(self):
        items = self.items(("a", 60, None), ("kino", 120, "21:00"))
        i, begun = schedule.place(items, None, self.t(21, 30), self.ZONE)
        self.assertEqual((items[i]["v"], begun), ("kino", self.t(21)))
        only = self.items(("x", 60, "08:00"), ("y", 60, "20:00"))                   # hammasining soati bor: oralig'ini ham shular to'ldiradi
        self.assertEqual(self.show(schedule.ahead(only, 0, self.t(8), self.ZONE, 4)), [("x", "08:00"), ("y", "09:00"), ("x", "10:00"), ("y", "11:00")])

    def test_removed_video(self):
        items = self.items(("a", 60, None), ("c", 60, None))
        i, begun = schedule.place(items, {"v": "b", "i": 1, "begun": self.t(10)}, self.t(10, 20), self.ZONE)
        self.assertEqual((items[i]["v"], begun), ("c", self.t(10, 20)))

    def test_clean(self):
        c.init()
        con = c.db()
        con.execute("INSERT OR IGNORE INTO videos(id,title,filename,status,created) VALUES('dasturvid1','x','x','ready',1)")
        d = json.loads(schedule.clean(con, {"items": [{"v": "dasturvid1", "at": "9:05"}, {"v": "yo'q"}, {"v": "dasturvid1"}, {"s": "yoq"}], "tz": "Asia/Tashkent"}))
        self.assertEqual(d, {"items": [{"v": "dasturvid1", "at": "09:05"}, {"v": "dasturvid1"}], "tz": "Asia/Tashkent"})
        self.assertEqual(json.loads(schedule.clean(con, {"items": [], "tz": "Yo/q"}))["tz"], "UTC")
        with self.assertRaises(ValueError):
            schedule.clean(con, {"items": [{"v": "dasturvid1", "at": "25:00"}]})
        con.execute("DELETE FROM videos WHERE id='dasturvid1'")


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

    def film(self, vid, secs, levels=(480, 240), channels=2):
        """Tayyor video: papkalari worker yozganidek."""
        for q in levels:
            os.makedirs("%s/%s/v%d" % (c.HLS, vid, q))
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=%dx%d:r=25:d=%s" % (live.worker.even(q * 16 / 9), q, secs), "-c:v", "libx264", "-preset", "ultrafast", "-bf", "2", "-pix_fmt", "yuv420p",
                            "-force_key_frames", "expr:gte(t,n_forced*6)", "-f", "hls", "-hls_time", "6", "-hls_playlist_type", "vod", "-hls_segment_filename", "%s/%s/v%d/%%05d.ts" % (c.HLS, vid, q), "%s/%s/v%d/index.m3u8" % (c.HLS, vid, q)], check=True)
        if channels:
            os.makedirs("%s/%s/a0" % (c.HLS, vid))
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=440:r=48000:d=%s" % secs, "-ac", str(channels), "-c:a", "aac", "-f", "hls", "-hls_time", "6", "-hls_playlist_type", "vod",
                            "-hls_segment_filename", "%s/%s/a0/%%05d.ts" % (c.HLS, vid), "%s/%s/a0/index.m3u8" % (c.HLS, vid)], check=True)
        self.con.execute("INSERT INTO videos(id,title,filename,status,created,version,duration,levels,audio) VALUES(?,?,?,'ready',1,1,?,?,?)", (vid, "Film " + vid, vid, secs,
                         json.dumps([{"q": q, "w": live.worker.even(q * 16 / 9), "h": q, "fps": 25, "avg": 500000} for q in levels]), json.dumps([{"n": 0, "name": "x", "default": True, "ch": channels}] if channels else [])))

    def test_3b_ready_videos(self):
        """Videolar orasida uzilish yo'q, vaqt soatdan chetga chiqmaydi, har xil sifatli va ovozsiz video ham sig'adi."""
        self.film("videoaaaa1", 21)
        self.film("videoaaaa2", 14, (360,), 6)
        self.film("videoaaaa3", 13, (480, 240), 0)
        vid = "kanalaaaa5"
        self.add(vid, [{"url": "list"}], qualities="[240]", playlist=json.dumps({"items": [{"v": "videoaaaa1"}, {"v": "videoaaaa2"}, {"v": "videoaaaa3"}], "tz": "UTC"}))
        self.assertTrue(until(lambda: live.on_air(self.st(vid)), 20), self.st(vid))
        t0, first = time.time(), self.names(vid)[0][-1]
        self.assertEqual(self.st(vid)["now"]["v"], "videoaaaa1")
        self.assertEqual([x["v"] for x in self.st(vid)["next"][:4]], ["videoaaaa2", "videoaaaa3", "videoaaaa1", "videoaaaa2"])
        seen, gaps, last, secs = set(), [], time.time(), {}
        while time.time() - t0 < 75:                       # 48 soniyalik aylana bir yarim marta
            names, _ = self.names(vid)
            if names[-1] not in seen:
                gaps.append(time.time() - last)
                last = time.time()
                with open("%s/live/%s/tape.json" % (c.DATA, vid)) as f:
                    secs.update({x["n"]: x["s"][0] for x in json.load(f)["parts"]})
            seen |= set(names)
            time.sleep(0.2)
        names, text = self.names(vid)
        self.assertEqual(sorted(seen), list(range(min(seen), max(seen) + 1)))
        self.assertLess(max(gaps), 10, gaps)
        with open("%s/live/%s/tape.json" % (c.DATA, vid)) as f:
            tape = json.load(f)
        made = sum(s for n, s in secs.items() if n > first)
        self.assertLess(abs(made - (last - t0)), 7, (made, last - t0))      # dastur soatdan orqada qolmaydi ham, oldinga ketmaydi ham
        self.assertGreaterEqual(text.count("#EXT-X-DISCONTINUITY\n"), 2)
        self.assertEqual(names, self.names(vid, "v1")[0])
        master = live.master_text(vid)
        self.assertEqual(master.count("STREAM-INF"), 2)
        for x in tape["parts"]:                            # hamma bo'lakda tasvir ham, ovoz ham bor
            for d in ("v0", "v1"):
                got = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,channels", "-of", "csv=p=0", "%s/live/%s/%s/%d.ts" % (c.DATA, vid, d, x["n"])], capture_output=True, text=True).stdout.split()
                self.assertEqual(sorted(set(got)), ["aac,2", "h264"], (x, d, got))
        # Xizmat o'chib yonsa, dastur soat bo'yicha davom etadi
        self.stop()
        time.sleep(6)
        self.start()
        self.assertTrue(until(lambda: live.on_air(self.st(vid)) and self.st(vid)["state"] == "on", 20))
        now = self.st(vid)["now"]
        self.assertLess(abs(time.time() + live.LEAD - now["at"] - (now["end"] - now["at"]) / 2), 40)
        print("kanal: %.0f s da %.0f s tayyorlandi, eng uzun oraliq %.1f s" % (last - t0, made, max(gaps)), flush=True)
        # Ro'yxat bo'shab qolsa, sababi aytiladi
        self.con.execute("UPDATE channels SET playlist='' WHERE id=?", (vid,))
        self.assertTrue(until(lambda: self.st(vid).get("state") == "wait" and self.st(vid)["sources"] == [live.EMPTY], 60), self.st(vid))

    def test_3bb_webinar_start(self):
        """Vebinar vaqti: undan oldin efir yo'q, vaqtida birinchi videodan boshlanadi, alohida soatlar e'tiborsiz, ro'yxat bir marta ko'rsatilib efir tugaydi."""
        self.film("videoaaab1", 13)
        self.film("videoaaab2", 13)
        vid, at = "kanalaaab1", int(time.time()) + 25
        self.add(vid, [{"url": "list"}], playlist=json.dumps({"items": [{"v": "videoaaab1"}, {"v": "videoaaab2", "at": "03:00"}], "tz": "UTC"}),
                 event=json.dumps({"on": True, "at": at}))
        time.sleep(10)
        self.assertFalse(live.on_air(self.st(vid)), self.st(vid))
        self.assertEqual(self.st(vid).get("sources"), [live.SOON], self.st(vid))
        self.assertFalse(os.path.exists("%s/live/%s/v0/index.m3u8" % (c.DATA, vid)) and self.names(vid)[0])
        self.assertTrue(until(lambda: live.on_air(self.st(vid)), at - time.time() + 20), self.st(vid))
        late = time.time() - at
        now = self.st(vid)["now"]
        self.assertEqual((now["v"], now["at"]), ("videoaaab1", at), now)
        self.assertEqual([x["v"] for x in self.st(vid)["next"]], ["videoaaab2"])          # ikkinchisidan keyin hech narsa yo'q
        self.assertLess(late, 12, late)
        self.assertTrue(until(lambda: self.st(vid).get("sources") == [live.ENDED], 26 + 25), self.st(vid))
        self.assertFalse(live.on_air(self.st(vid)))
        time.sleep(5)
        self.assertEqual(self.st(vid).get("sources"), [live.ENDED])                         # qaytadan boshlanmaydi
        # Vaqt keyinga surilsa, kanal yana kutadi va yangi vaqtda boshlanadi
        later = int(time.time()) + 15
        self.con.execute("UPDATE channels SET event=? WHERE id=?", (json.dumps({"on": True, "at": later}), vid))
        self.assertTrue(until(lambda: self.st(vid).get("sources") == [live.SOON], 10), self.st(vid))
        self.assertTrue(until(lambda: live.on_air(self.st(vid)) and self.st(vid)["now"]["at"] == later, 30), self.st(vid))
        self.con.execute("DELETE FROM channels WHERE id=?", (vid,))

    @unittest.skipUnless(os.access(ingest.PROGRAM, os.X_OK), "MediaMTX is not installed")
    def test_3c_networks(self):
        """Ikki tarmoq: biri qabul qiladi, ikkinchisining serveri yo'q. Birinchisi to'xtamaydi, kalit jurnalga chiqmaydi."""
        vid, got = "kanalaaaa1", BOX + "/tarmoq.ts"
        rx = subprocess.Popen(["bash", "-c", 'while true; do ffmpeg -nostdin -loglevel error -y -listen 1 -i rtmp://127.0.0.1:19350/live/sir-kalit-2026 -c copy -f mpegts "$0"; sleep 0.3; done', got], start_new_session=True)
        self.addCleanup(lambda: (os.killpg(rx.pid, signal.SIGKILL), rx.wait()))
        nets = push.clean([{"kind": "telegram", "url": "rtmp://127.0.0.1:19350/live", "key": "sir-kalit-2026", "on": True},
                           {"kind": "youtube", "url": "rtmp://127.0.0.1:19351/live2", "key": "yoq-kalit-77", "on": True}], [])
        self.con.execute("UPDATE channels SET pushes=? WHERE id=?", (json.dumps(nets), vid))
        told = lambda: self.st(vid).get("pushes") or {}
        self.assertTrue(until(lambda: (told().get(nets[0]["id"]) or {}).get("state") == "on", 90), told())
        size = lambda: os.path.getsize(got) if os.path.exists(got) else 0
        a = size()
        time.sleep(6)
        self.assertGreater(size(), a + 50000)
        streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width", "-of", "csv=p=0", got], capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(set(streams)), ["aac", "h264,1280"], streams)
        self.assertTrue(until(lambda: (told().get(nets[1]["id"]) or {}).get("state") == "bad", 60), told())
        self.assertEqual(told()[nets[1]["id"]]["error"], push.FAR)
        self.assertEqual(told()[nets[0]["id"]]["state"], "on")
        self.assertNotIn("kalit", json.dumps(live.state()))
        self.con.execute("UPDATE channels SET pushes='' WHERE id=?", (vid,))
        self.assertTrue(until(lambda: not told(), 20), told())
        self.assertFalse(subprocess.run(["pgrep", "-f", "chiqish/" + vid], capture_output=True, text=True).stdout)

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
