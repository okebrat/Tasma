"""Offline, isolated SQLite files. Run python3 tests/meet252.py."""
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import p2p


def ask(i, t, **fields):
    return p2p.meet("local", dict(id=f"{i:016x}", secret=f"{i:032x}",
                                  level="v720", at=10, want=1, **fields), t)


def host(t, free=8):
    return ask(0, t, free=free, last=30)


class Meet(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        book = patch.object(p2p, "BOOK", str(self.root / "book"))
        book.start()
        self.addCleanup(book.stop)
        made = patch.object(p2p, "_made", set())
        made.start()
        self.addCleanup(made.stop)

    def burst(self, n, now=1001):
        gate = threading.Barrier(n, timeout=15)

        def one(i):
            gate.wait()
            return ask(i, now)["peers"]

        with ThreadPoolExecutor(n) as pool:
            jobs = [pool.submit(one, i + 1) for i in range(n)]
            errors = [str(j.exception()) for j in jobs if j.exception()]
            self.assertFalse(errors, (len(errors), errors[:2]))
            return sum(len(j.result()) for j in jobs)

    def test_cold(self):
        for i in range(10):
            with self.subTest(i=i), patch.object(p2p, "BOOK", str(self.root / str(i))):
                self.assertEqual(self.burst(32), 0)

    def test_warm(self):
        for i in range(5):
            now = 1000 + 20 * i
            host(now)
            start = time.monotonic()
            self.assertEqual(self.burst(96, now + 1), 8)
            print("96 / 8 elapsed", round(time.monotonic() - start, 3))

    def test_writer_releases(self):
        host(1000)
        con = p2p.book()
        self.addCleanup(con.close)
        con.execute("BEGIN IMMEDIATE")
        with ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.burst, 32)
            time.sleep(0.4)
            try:
                self.assertFalse(job.done())
            finally:
                con.execute("ROLLBACK")
            self.assertEqual(job.result(timeout=10), 8)

    def test_busy_room(self):
        for i in range(1, 1001):
            ask(i, 1000)
        self.assertEqual(host(1000, 1)["next"], 50)
        self.assertTrue(ask(1001, 1000.1)["peers"])
        self.assertFalse(ask(1002, 1049.9)["peers"])
        host(1050, 1)
        self.assertTrue(ask(1002, 1050.1)["peers"])

    def test_disappears_before_offer(self):
        host(1000, 1)
        self.assertTrue(ask(1, 1001)["peers"])
        self.assertFalse(ask(2, 1009.99)["peers"])
        host(1010, 1)
        self.assertTrue(ask(2, 1010.01)["peers"])

    def test_pending_offer(self):
        host(1000, 1)
        target, = ask(1, 1001)["peers"]
        ask(1, 1002, send=[[target, '{"o":"local"}']], known=[target])
        self.assertEqual(len(host(1010, 1)["mail"]), 1)
        self.assertFalse(ask(2, 1011)["peers"])
        host(1020, 1)
        self.assertTrue(ask(2, 1021)["peers"])

    def test_delayed_offers_cross_report(self):
        host(1000)
        first = [ask(i, 1009.9)["peers"][0] for i in range(1, 9)]
        host(1010)
        second = [ask(i, 1010.1)["peers"] for i in range(9, 17)]
        calls = first + [peer for group in second for peer in group]
        for i, target in enumerate(calls, 1):
            ask(i, 1010.3, send=[[target, '{"o":"local"}']], known=[target])
        self.assertLessEqual(len(host(1020)["mail"]), 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
