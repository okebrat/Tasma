"""Run directly in a new Python process with Flask installed. No worker required."""
import os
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


if __name__ == "__main__":
    # app.py initializes storage at import time, before setUp runs.
    with tempfile.TemporaryDirectory() as root:
        for key in ("DATA", "RUN", "RUN_STATS"):
            os.environ["TASMA_" + key] = str(Path(root) / key)
        import app
        import common as c
        import stats
        unittest.main(verbosity=2)
