"""A cleanup pass must not shorten a running recording. Local FFmpeg only.

Run as a separate Linux process, like live127.py. The writer publishes the
real metadata, and the cleanup thread runs one real iteration. Only their
relative timing is controlled.
"""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

import live127
from efir import c, live


class OnePass:
    def __init__(self):
        self.started = threading.Event()
        self.done = threading.Event()

    def wait(self, seconds):
        if not self.started.is_set():
            self.started.set()
            return False
        self.done.set()
        return True


class Recording(live127.Capture):
    def setUp(self):
        # Keep the first part open as in a live channel.
        self.begin_recording()

    def exercise(self, when):
        known = {"rows": {self.vid: {"active": 1, "record": 1}}}
        tick = OnePass()
        write = c.write_text
        media = Path(self.r.folder, "p000.ts")
        before = media.stat().st_size
        passes = []

        with ThreadPoolExecutor(max_workers=1) as executor:
            def sweep():
                job = executor.submit(live.tidy_recordings, known, tick)
                passes.append(job)
                self.assertTrue(tick.started.wait(2))
                try:
                    job.result(timeout=1)
                except TimeoutError:
                    # A synchronized implementation may wait for the writer.
                    pass

            def publish(path, text):
                if path == self.r.file and when == "during":
                    self.assertGreater(media.stat().st_size, before)
                    sweep()
                write(path, text)

            if when == "before":
                sweep()
            with patch.object(c, "write_text", side_effect=publish):
                self.take(self.r, 2)
            if when == "after":
                sweep()
            self.r.close()
            self.assertEqual(len(passes), 1)
            passes[0].result(timeout=5)
            self.assertTrue(tick.done.is_set())

        info = json.loads(Path(self.r.file).read_text())
        self.assertEqual(info["secs"], 4)
        self.assertEqual(len(info["parts"]), 1)
        actual = media.stat().st_size
        print(when, "bytes initial, declared, on disk", before, info["size"], actual,
              flush=True)
        with self.subTest(check="complete transport stream"):
            self.assertEqual(actual, info["size"])
        live.finish(self.r.folder)
        with self.subTest(check="one complete video"):
            self.check_video(4)

    def test_before_append(self):
        self.exercise("before")

    def test_cleanup_between_append_and_metadata(self):
        self.exercise("during")

    def test_after_metadata(self):
        self.exercise("after")


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(Recording(name) for name in (
        "test_before_append", "test_cleanup_between_append_and_metadata", "test_after_metadata"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
