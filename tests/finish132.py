"""Real local recording and re-stream. Run only in the isolated camera127 network."""
import functools
import http.server
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import unittest

import efir
from efir import BOX, c, ingest, push, until


class Finish(efir.Service):
    kids = []

    @classmethod
    def setUpClass(cls):
        # A local HLS source and a single local receiver. No external URLs.
        if "192.0.2.10/" not in subprocess.check_output(["ip", "-4", "addr"], text=True):
            raise RuntimeError("Use the isolated runner from camera127")
        if not ingest.here():
            raise RuntimeError("Set TASMA_MTX to the local MediaMTX executable")
        # Two PID namespaces can have the same PID and share /dev/shm.
        os.environ["TASMA_SHM"] = str(Path(BOX, "shm"))
        c.init()
        cls.con = c.db()
        cls.addClassCleanup(cls.con.close)
        c.set_setting(cls.con, "live_on", True)
        handler = functools.partial(efir.Handler, directory=BOX + "/src")
        cls.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.addClassCleanup(cls.web.server_close)
        threading.Thread(target=cls.web.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.web.shutdown)
        cls.root = "http://127.0.0.1:%d" % cls.web.server_address[1]
        cls.a = cls.cast("source")
        cls.start()

    @staticmethod
    def cleanup_receiver(proc):
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=10)

    def test_finish_while_recording_and_sending(self):
        import app
        vid = "webinar001"
        output = Path(BOX, "received.ts")
        feeds = push.clean([dict(kind="other", url="rtmp://127.0.0.1:19350/live",
                                 key=ingest.new_key(), on=True)], [])
        receiver = subprocess.Popen([
            "ffmpeg", "-nostdin", "-loglevel", "error", "-listen", "1",
            "-i", push.target(feeds[0]), "-c", "copy", "-f", "mpegts", str(output)
        ], stderr=subprocess.DEVNULL)
        self.addCleanup(self.cleanup_receiver, receiver)
        self.add(vid, ["/source.m3u8"], record=1, event=json.dumps({"on": True}),
                 pushes=json.dumps(feeds))

        def ready():
            state = self.st(vid)
            sending = state.get("pushes", {}).get(feeds[0]["id"], {}).get("state") == "on"
            return (sending and (state.get("rec") or {}).get("secs", 0) >= 8
                    and output.exists() and output.stat().st_size > 50000 and receiver.poll() is None)

        self.assertTrue(until(ready, 90), "expected both recording and a live receiver")
        c.set_setting(self.con, "password", "local-test-session")
        owner = app.app.test_client()
        with owner.session_transaction() as session:
            session["admin"] = c.get_settings(self.con)["password"][-16:]
        path = "/api/channels/" + vid + "/talk"
        end = time.monotonic()
        self.assertEqual(owner.post(path, json={"do": "finish"},
                                    headers={"X-Panel": "1"}).status_code, 200)
        v = app.app.test_client()
        watch = v.get(f"/play/v/{vid}/{vid}", query_string={"t": c.page_token("v", vid), "w": "local"})
        self.assertEqual((watch.status_code, watch.json.get("ended")), (503, True))

        def stopped():
            state = self.st(vid)
            return state and not state.get("rec") and not state.get("pushes") and receiver.poll() is not None

        self.assertTrue(until(stopped, 30), "expected recording and RTMP to stop")
        print("Stopped recording and RTMP after %.2f s" % (time.monotonic() - end), flush=True)
        size = output.stat().st_size
        self.assertTrue(until(lambda: self.con.execute(
            "SELECT 1 FROM videos WHERE status='queued'").fetchone(), 45))
        time.sleep(4)
        self.assertTrue(stopped())
        self.assertEqual(output.stat().st_size, size)
        rows = self.con.execute("SELECT id FROM videos").fetchall()
        self.assertEqual(len(rows), 1)
        for file in (c.source_path(rows[0][0]), str(output)):
            codecs = subprocess.check_output([
                "ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                "-of", "csv=p=0", file
            ], text=True).split()
            self.assertTrue({"video", "audio"}.issubset(codecs))
        self.assertIsNone(self.a.poll(), "original input must stay available")


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([Finish("test_finish_while_recording_and_sending")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
