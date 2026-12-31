"""Local, disposable recordings. Run as a separate process on Linux."""
import contextlib
import errno
import io
import os
import signal
import subprocess
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from efir import BOX, c, ingest, live


class Admission(unittest.TestCase):
    def test_rotation(self):
        a, b = "channel001", "channel002"
        door = ingest.Ingest(BOX, lambda: "")
        def row(vid):
            return dict(id=vid, active=True, pushes="[]", key=ingest.new_key(), sources='[{"url":"push"}]')
        first, other, new = row(a), row(b), row(a)
        def allowed(path, action="publish", ip="192.0.2.1"):
            return door.guard.allows(dict(action=action, path=path, ip=ip))
        path = ingest.path(a, first["key"])
        with patch.object(ingest, "here", return_value=False):
            door.tick([first, other])
            self.assertTrue(allowed(path))
            for bad in ("", "efir/" + a, "chiqish/" + a, ingest.path(a, other["key"]),
                        ingest.path(a, ingest.new_key())):
                self.assertFalse(allowed(bad))
            self.assertFalse(allowed(path, "read"))
            self.assertTrue(allowed(path, "read", "::1"))
            door.tick([new, other])
            self.assertFalse(allowed(path))
            self.assertTrue(allowed(ingest.path(a, new["key"])))
        with contextlib.redirect_stdout(io.StringIO()) as log:
            door.hear(SimpleNamespace(stdout=io.BytesIO(path.encode())))
        self.assertFalse(first["key"] in log.getvalue())


class Capture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c.init()
        cls.src = Path(BOX) / "part0.ts"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=320x180:r=25:d=4", "-c:v", "libx264",
                        "-preset", "ultrafast", "-g", "50", "-f", "segment", "-segment_time", "2", BOX+"/part%d.ts"], check=True)

    def setUp(self):
        self.vid = c.new_id()
        self.r = live.Recorder.begin(self.vid, self.vid, 0)
        self.addCleanup(self.r.close)
        self.take(self.r, 1)
        self.r.close()

    def take(self, r, n):
        src = self.src.with_name(f"part{n-1}.ts")
        part = dict(n=n, cut=False, s=[2], size=[src.stat().st_size])
        tape = SimpleNamespace(parts=[part], path=lambda *_: src)
        r.take(tape, [False, "h264", 320, 180, "", 2], time.time())

    def kill(self, fn):
        pid = os.fork()
        if not pid:
            try:
                fn()
            finally:
                os._exit(2)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), -signal.SIGKILL)

    def check_video(self, secs):
        with contextlib.closing(c.db()) as db:
            rows = db.execute("SELECT id FROM videos WHERE title LIKE ?", (self.vid+" %",)).fetchall()
        self.assertEqual(len(rows), 1)
        frames = subprocess.check_output(["ffprobe", "-v", "error", "-count_frames",
            "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames",
            "-of", "csv=p=0", c.source_path(rows[0][0])])
        self.assertEqual(int(frames), 25 * secs)
        self.assertAlmostEqual(live.probe_secs(c.source_path(rows[0][0])), secs, delta=0.3)

    def test_clean_restart(self):
        self.take(self.r, 2)
        self.r.close()
        r, = live.recordings(self.vid)
        self.take(r, 2)
        r.close()
        live.finish(r.folder)
        self.check_video(4)

    def test_kill_take(self):
        def child():
            with patch.object(c, "write_text", side_effect=lambda *_, **kw: os.kill(os.getpid(), 9)):
                self.take(self.r, 2)
        self.kill(child)
        r, = live.recordings(self.vid)
        self.take(r, 2)
        r.close()
        live.finish(r.folder)
        self.check_video(4)

    def test_disk_full(self):
        with patch.object(c, "write_text", side_effect=OSError(errno.ENOSPC, "full")):
            with self.assertRaises(OSError):
                self.take(self.r, 2)
        self.r.close()
        r, = live.recordings(self.vid)
        self.take(r, 2)
        r.close()
        live.finish(r.folder)
        self.check_video(4)

    def retry(self, hook):
        folder = self.r.folder + ".tugadi"
        os.rename(self.r.folder, folder)
        def child():
            with patch.object(*hook, side_effect=lambda *_, **kw: os.kill(os.getpid(), 9)):
                live.finish(folder)
        self.kill(child)
        live.finish(folder)
        self.check_video(2)

    def test_before_insert(self):
        self.retry((c, "source_path"))

    def test_after_insert(self):
        self.retry((live.shutil, "rmtree"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
