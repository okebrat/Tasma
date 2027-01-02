"""Reproduce panel counters with a synthetic audience and a private SQLite file."""
import contextlib
import json
import tempfile
import unittest
from unittest.mock import patch

from meet252 import p2p
import cluster
import stats


class Bandwidth(unittest.TestCase):
    """Keep the per-node gauge, per-video rate and audience windows separate."""
    now = 1_800_000_037

    def setUp(self):
        with patch.object(stats, "saved_proved", return_value=0):
            self.meter = stats.Collector()

    def feed(self, age, viewer, name, size):
        at = self.now - age
        self.meter.feed(f"{at} sample {viewer} {name} {size} 0.5 200", now=at)

    def test_different_windows_for_people_and_data(self):
        for i in range(40):
            self.feed(0, f"p{i}", "ping", 0)
        self.feed(45, "pold", "ping", 0)
        self.feed(1, "pleft", "ping", 0)
        self.feed(0, "pleft", "bye", 0)
        for age in range(2, 22):
            self.feed(age, "p0", "part.ts", 10_000_000)
            self.feed(age, "0", "copy.ts", 1_000_000)
        self.feed(22, "p0", "earlier.ts", 5_000_000)
        self.feed(1, "p0", "recent.ts", 2_000_000)
        current = self.meter.live(self.now)
        self.assertEqual(current["viewers"], 40)
        self.assertEqual(current["videos"], {"sample": [40, 80_000_000]})
        self.assertEqual(current["bps"], 88_000_000)
        self.assertEqual(self.meter.live(self.now + 1)["bps"], 84_400_000)
        self.assertEqual(self.meter.live(self.now + 44)["videos"], {"sample": [40, 0]})
        self.assertEqual(self.meter.live(self.now + 45)["viewers"], 0)

    @patch.object(cluster, "DEV", False)
    def test_node_gauge_and_dashboard(self):
        self.feed(0, "plocal", "ping", 0)
        self.feed(2, "plocal", "part.ts", 5_000_000)
        main = self.meter.live(self.now)
        other = dict(viewers=40, bps=80_000_000, tx=120_000_000,
                     videos={"sample": [40, 80_000_000]})
        node = dict(id="edge", seen=self.now, live=json.dumps(other),
                    info=json.dumps({"https": True}))
        old = dict(node, id="old", seen=self.now - 20)
        result = cluster.merge(main, [node, old], {}, self.now)
        self.assertEqual(set(result["nodes"]), {"edge"})
        self.assertEqual(result["main"]["viewers"], 1)
        self.assertEqual(result["viewers"], 41)
        self.assertEqual(result["bps"], 82_000_000)
        self.assertEqual(result["videos"]["sample"], [41, 82_000_000])
        edge = result["nodes"]["edge"]
        self.assertEqual(cluster.busy(edge), 120_000_000)
        self.assertEqual(stats.out_speed(edge, edge["tx"]), 120_000_000)
        self.assertEqual(cluster.busy(dict(edge, tx=50_000_000)), 80_000_000)
        self.assertEqual(cluster.busy(dict(edge, tx=None)), 80_000_000)
        for mbps, fraction in ((200, 0.60), (1000, 0.12)):
            cap = cluster.capacity(mbps, edge)
            self.assertAlmostEqual(cluster.busy(edge) / cap, fraction)


class Metrics(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = patch.object(p2p, "BOOK", folder.name + "/p2p.db")
        db.start()
        self.addCleanup(db.stop)
        self.addCleanup(p2p._made.discard, p2p.BOOK)
        self.now = 30_000_000 * 60 + 37

    def test_linked_players_and_share_have_different_windows(self):
        minute = self.now // 60
        with contextlib.closing(p2p.book()) as db:
            # The dashboard counts reports, without deducing users from addresses.
            db.executemany("INSERT INTO peers(id,room,seen,links) VALUES(?,?,?,?)",
                           [(str(i), "sample", self.now - 10, int(i < 54)) for i in range(85)])
            db.execute("INSERT INTO peers(id,room,seen,links) VALUES(?,?,?,?)",
                       ("expired", "sample", self.now - 60, 2))
            db.executemany("INSERT INTO shared VALUES(?,?,?)", [
                (minute - 10, 0, 1000000),   # earlier than the current ten buckets
                (minute - 9, 180000, 120000),
                (minute, 100000, 600000)])
        self.assertEqual(p2p.state(self.now),
                         dict(people=85, linked=54, share=28, saved=280000, day=14))
        recent = p2p.state(self.now + 50)
        self.assertEqual((recent["people"], recent["linked"], recent["share"]), (0, 0, 14))
        self.assertEqual(p2p.state(self.now + 600)["share"], 0)
        self.assertEqual(p2p.state(self.now + 86400)["saved"], 0)

    def test_no_bytes_no_savings(self):
        with contextlib.closing(p2p.book()) as db:
            db.execute("INSERT INTO peers(id,room,seen,links) VALUES(?,?,?,?)",
                       ("connected", "sample", self.now, 4))
        self.assertEqual(p2p.state(self.now),
                         dict(people=1, linked=1, share=0, saved=0, day=0))

    def test_temporary_service_messages(self):
        def report(index, **fields):
            peer = ("%016x" % index)
            return p2p.meet("test.1-local", dict(id=peer, secret=peer * 2, level="v480", **fields),
                            now=self.now)
        recipient = "%016x" % 1
        report(1)
        report(2, send=[[recipient, s] for s in ("", "a", "b" * 12000, "c" * 12001)])
        with contextlib.closing(p2p.book()) as db:
            stored = [r[0] for r in db.execute("SELECT length(body) FROM mail ORDER BY n")]
            self.assertEqual(stored, [0, 1, 12000])
            self.assertEqual([len(msg[1]) for msg in report(1)["mail"]], stored)
            self.assertEqual(db.execute("SELECT count(*) FROM mail").fetchone()[0], 0)
            self.assertEqual(report(1)["mail"], [])
            report(2, send=[[recipient, "example"]])
            p2p.tidy(self.now + 61)
            self.assertEqual(db.execute("SELECT count(*) FROM mail").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
