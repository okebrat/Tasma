"""Run directly in a new Python process with Flask installed. No worker required."""
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))


class RegressionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for key in ("DATA", "UPLOADS", "HLS", "IMPORT", "META", "RUN", "RUN_STATS"):
            path = self.root / key
            path.mkdir()
            self.enter_patch(c, key, str(path))
        self.enter_patch(c, "DB_PATH", str(self.root / "test.db"))
        c.init()
        self.db = c.db()
        self.addCleanup(self.db.close)
        c.set_setting(self.db, "password", "local-test-session")
        self.client = app.app.test_client()
        with self.client.session_transaction() as session:
            session["admin"] = c.get_settings(self.db)["password"][-16:]

    def enter_patch(self, obj, key, value):
        change = patch.object(obj, key, value)
        change.start()
        self.addCleanup(change.stop)

    def start(self, name="A.mp4", **fields):
        return self.client.post("/api/videos", json=dict(filename=name, size=8, **fields),
                                headers={"X-Panel": "1"})

    def send(self, vid, offset, data):
        return self.client.put(f"/api/videos/{vid}/data?offset={offset}", data=data,
                               headers={"X-Panel": "1"}, content_type="application/octet-stream")

    def partial(self):
        response = self.start()
        self.assertEqual(response.status_code, 200)
        vid = response.json["id"]
        self.assertEqual(self.send(vid, 0, b"AAAA").json["received"], 4)
        return vid

    def test_resume_original(self):
        vid = self.partial()
        self.assertEqual(self.start(resume=vid).json["received"], 4)
        self.assertEqual(self.send(vid, 4, b"aaaa").status_code, 200)
        self.assertEqual(Path(c.source_path(vid)).read_bytes(), b"AAAAaaaa")
        self.assertEqual(self.state(vid), (8, "queued"))

    def state(self, vid):
        return tuple(self.db.execute("SELECT received,status FROM videos WHERE id=?", (vid,)).fetchone())

    def test_resume_without_content_proof(self):
        # Model the current client picking BBBBbbbb after sending AAAA.
        # The old protocol never transmits the new file's prefix.
        vid = self.partial()
        response = self.start("B.mp4", resume=vid)
        if response.status_code == 200 and response.json["id"] == vid and response.json["received"] == 4:
            self.send(vid, 4, b"bbbb")
        else:
            self.assertIn(response.status_code, (200, 400, 409, 422))
        self.assertNotEqual((self.state(vid), Path(c.source_path(vid)).read_bytes()),
                            ((8, "queued"), b"AAAAbbbb"), "Ikki fayl aralashib navbatga tushdi")

    def test_last_chunk_atomic(self):
        vid = self.partial()
        self.db.execute("""CREATE TRIGGER fail_queue BEFORE UPDATE OF status ON videos
                           WHEN NEW.status='queued' BEGIN SELECT RAISE(ABORT,'test fault'); END""")
        try:
            with patch.object(app.app, "log_exception"):
                result = self.send(vid, 4, b"aaaa")
        finally:
            self.db.execute("DROP TRIGGER fail_queue")
        self.assertGreaterEqual(result.status_code, 400)
        self.assertEqual(self.state(vid), (4, "uploading"), "Oxirgi bo‘lakni qaytarish imkonsiz")
        self.assertEqual(self.send(vid, 4, b"aaaa").status_code, 200)
        self.assertEqual(self.state(vid), (8, "queued"))

    def test_total_views_survive_cleanup(self):
        vid = self.partial()
        self.assertEqual(self.send(vid, 4, b"aaaa").status_code, 200)
        now = int(time.time())
        minute = {"bytes": 0, "peak": 0}
        stats.save(self.db, minute, {vid: [500, 1, 17]}, now - 401 * 86400)
        stats.save(self.db, minute, {vid: [500, 1, 3]}, now)
        self.assertEqual(self.client.get("/api/stats").json["views"][vid], 20,
                         "400 kunlik tozalash jami ko‘rishlarni kamaytirdi")


    def api(self, method, path, expected=200, **fields):
        res = self.client.open("/api/" + path, method=method, json=fields, headers={"X-Panel": "1"})
        self.assertEqual(res.status_code, expected, res.get_data(as_text=True)[:240])
        return res.json

    def series(self):
        return self.api("POST", "series", title="Tog‘lar")["id"]

    def episodes(self, sid):
        return [tuple(r) for r in self.db.execute(
            "SELECT season, episode, video_id FROM episodes WHERE series_id=? ORDER BY season, episode", (sid,))]

    def ready(self, name="film.mp4", **fields):
        vid = self.start(name, **fields).json["id"]
        self.assertEqual(self.send(vid, 0, b"oldvideo").status_code, 200)
        self.db.execute("UPDATE videos SET version=1,status='ready' WHERE id=?", (vid,))
        return vid

    def test_offset_and_duplicate_chunk(self):
        v = self.partial()
        for offset in (0, 5):
            r = self.send(v, offset, b"xxx")
            self.assertEqual((r.status_code, r.json["received"]), (409, 4))
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"AAAA")

    def test_excess_chunk(self):
        v = self.partial()
        self.assertEqual(self.send(v, 4, b"extra").status_code, 400)
        self.assertEqual(self.state(v), (4, "uploading"))

    def test_final_retry(self):
        v = self.partial()
        for _ in range(2):
            self.assertEqual(self.send(v, 4, b"aaaa").json["received"], 8)
        self.assertEqual(self.state(v), (8, "queued"))
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"AAAAaaaa")

    def test_parallel_distinct_uploads(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        pair = [self.start(name).json["id"] for name in ("first.mp4", "second.mp4")]
        gate = Barrier(2, timeout=10)

        def upload(item):
            v, data = item
            client = app.app.test_client()
            with client.session_transaction() as s:
                s["admin"] = "local-test-session"[-16:]
            for offset in (0, 4):
                gate.wait()
                r = client.put(f"/api/videos/{v}/data?offset={offset}", data=data,
                               headers={"X-Panel": "1"}, content_type="application/octet-stream")
                self.assertEqual(r.status_code, 200)
            return Path(c.source_path(v)).read_bytes()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(upload, zip(pair, (b"abcd", b"1234")))),
                             [b"abcdabcd", b"12341234"])

    def test_series_auto_numbering(self):
        s = self.series()
        first = self.ready("Tasma.S02E05.mp4", series_id=s)
        second = self.ready("next.mp4", series_id=s)
        self.assertEqual(self.episodes(s), [(2, 5, first), (2, 6, second)])

    def test_series_duplicate_on_import(self):
        s = self.series()
        self.ready("A.S01E01.mp4", series_id=s)
        self.ready("B.S01E01.mp4", series_id=s)
        slots = [(season, number) for season, number, _ in self.episodes(s)]
        self.assertEqual(len(slots), len(set(slots)), slots)

    def test_series_rejected_patch(self):
        s = self.series()
        v = self.ready(series_id=s)
        self.api("PATCH", "series/" + s, 400, title="Changed",
                 episodes=[dict(season=1, episode=1, video_id="missing")])
        self.assertEqual(self.episodes(s), [(1, 1, v)])
        self.assertEqual(self.db.execute("SELECT title FROM series WHERE id=?", (s,)).fetchone()[0], "Tog‘lar")

    def test_video_rejected_patch(self):
        v = self.ready()
        def title():
            return self.db.execute("SELECT title FROM videos WHERE id=?", (v,)).fetchone()[0]
        before = title()
        self.api("PATCH", "videos/" + v, 400, title="Changed", qualities=[123])
        self.assertEqual(title(), before)

    def test_series_delete_preserves_video(self):
        s = self.series()
        v = self.ready(series_id=s)
        self.api("DELETE", "series/" + s)
        self.assertEqual(self.episodes(s), [])
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"oldvideo")

    def test_delete_video_cleanup(self):
        s = self.series()
        v = self.ready(series_id=s)
        stats.save(self.db, {"bytes": 7, "peak": 1}, {v: [7, 1, 1]}, int(time.time()))
        self.api("DELETE", "videos/" + v)
        self.assertFalse(Path(c.source_path(v)).exists())
        self.assertEqual(self.episodes(s), [])
        self.assertNotIn(v, self.client.get("/api/stats").json["views"])

    def test_cancel_replacement(self):
        v = self.ready()
        new = self.start("new.mp4", replace=v).json["id"]
        self.api("POST", "videos/" + v + "/retry", 400)
        self.api("DELETE", "videos/" + new)
        self.assertEqual(self.state(v), (8, "ready"))
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"oldvideo")

    def test_swap_preserves_identity(self):
        import worker
        s = self.series()
        v = self.ready("A.S01E02.mp4", series_id=s)
        self.api("PATCH", "videos/" + v, title="Original")
        stats.save(self.db, {"bytes": 7, "peak": 1}, {v: [7, 1, 9]}, int(time.time()))
        new = self.start("new.mp4", replace=v).json["id"]
        self.assertEqual(self.send(new, 0, b"newvideo").status_code, 200)
        self.db.execute("UPDATE videos SET version=1,status='ready' WHERE id=?", (new,))
        for key in (v, new):
            (Path(c.HLS) / key).mkdir()
        (Path(c.HLS) / v / "cover.jpg").write_bytes(b"poster")
        worker.swap(self.db)
        worker.swap(self.db)
        self.assertEqual(self.episodes(s), [(1, 2, v)])
        self.assertEqual((Path(c.HLS) / v / "cover.jpg").read_bytes(), b"poster")
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"newvideo")
        self.assertEqual(self.client.get("/api/stats").json["views"][v], 9)
        self.assertEqual(tuple(self.db.execute("SELECT id,title,version FROM videos").fetchone()),
                         (v, "Original", 2))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM videos").fetchone()[0], 1)

    def test_view_count_and_bye(self):
        col = stats.Collector()
        col.series = {"a": ["s:x"], "b": ["s:x"]}
        for t in (1000, 1010, 1020, 1030):
            col.feed(f"{t} a p1 ping 0 0 200", t)
        col.feed("1030 b p1 ping 0 0 200", 1030)
        self.assertEqual(col.live(1030)["videos"]["s:x"][0], 1)
        for v in ("a", "b"):
            col.feed(f"1031 {v} p1 bye 0 0 200", 1031)
        self.assertEqual(col.live(1032)["viewers"], 0)
        _, hour = col.take(1032)
        self.assertEqual((hour["a"][2], hour["s:x"][2]), (1, 1))

    def test_node_merge_ignores_stale(self):
        import cluster
        import json
        live = dict(viewers=2, bps=100, videos={"v": [2, 100]})
        nodes = [dict(id=str(t), seen=t, info='{"https": true}', live=json.dumps(live))
                 for t in (1, 9999)]
        result = cluster.merge(dict(viewers=1, bps=80, videos={}), nodes, {"v": ["s:x"]}, 10000)
        self.assertEqual((result["viewers"], result["bps"]), (3, 180))
        self.assertEqual(result["videos"]["s:x"], [2, 100])

    def test_history_aggregation(self):
        now = 1800000000
        for t, size, peak in [(now-240, 600, 3), (now-180, 1200, 2)]:
            stats.save(self.db, {"bytes": size, "peak": peak}, {}, t)
        with patch.object(time, "time", return_value=now):
            for name, step in [("1h", 60), ("24h", 900), ("7d", 7200), ("30d", 21600)]:
                data = self.client.get("/api/stats/history?range=" + name).json
                self.assertEqual(data["step"], step)
                self.assertEqual(sum(p[3] for p in data["points"]), 1800)
                self.assertEqual(max(p[2] for p in data["points"]), 3)

    def test_subtitle_timing(self):
        import subs
        cue = "00:00:01,000 --> 00:00:03,000\r\nO‘zbekcha"
        parsed = subs.parse("1\r\n" + cue + "\r\n\r\n2\r\n" + cue)
        self.assertEqual(len(parsed), 1)
        shifted = subs.dump(parsed, -2)
        self.assertIn("00:00:00.000 --> 00:00:01.000", shifted)
        self.assertIn("O‘zbekcha", shifted)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_media_pipeline(self):
        import subprocess
        import worker
        src = self.root / "clip.mp4"
        out = self.root / "encoded"
        def ff(*args):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", *args],
                           timeout=90, check=True)
        ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=24", "-f", "lavfi", "-i",
           "sine=frequency=500", "-t", "8", "-c:v", "libx264", "-threads", "2",
           "-preset", "ultrafast", "-c:a", "aac", str(src))
        worker.convert(str(src), str(out), dict(c.get_settings(self.db), qualities=[480, 360]))
        master = (out / "master.m3u8").read_text()
        for height in (720, 480, 360):
            self.assertIn(f"v{height}/index.m3u8", master)
        self.assertIn("a0/index.m3u8", master)
        for playlist in sorted(out.rglob("*.m3u8")):
            ff("-i", str(playlist), "-f", "null", "-")


if __name__ == "__main__":
    # app.py initializes storage at import time, before setUp runs.
    with tempfile.TemporaryDirectory() as root:
        for key in ("DATA", "RUN", "RUN_STATS"):
            os.environ["TASMA_" + key] = str(Path(root) / key)
        import app
        import common as c
        import stats
        unittest.main(verbosity=2)

