"""Independent 1.30.1 release checks. Run with python3 tests/release1301.py."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import event130


class Panel(event130.Event):
    def test_shared_network_minute(self):
        """Two colleagues alternate at two-second intervals on one connection."""
        self.start()
        with patch.object(event130.talk, "time") as clock:
            for i in range(60):
                clock.time.return_value = 10000 + i
                who, kind = ("student01", "chat") if i % 2 else ("student02", "ask")
                result = self.post(w=who, do=kind, name="Ali", text=str(i))
                self.assertEqual(result.status_code, 200, i)
            # An additional classmate has no personal cooldown.
            message = dict(w="student03", do="chat", name="Lola", text="next")
            clock.time.return_value = 10059.5
            self.assertEqual(self.post(**message).status_code, 429)
            self.assertEqual(len(self.read()["items"]), 60)
            clock.time.return_value = 10060.5
            self.assertEqual(self.post(**message).status_code, 200)
        self.assertEqual([m["text"] for m in self.read()["items"]],
                         [str(i) for i in range(60)] + ["next"])

    def test_restart_cleans_old_addresses_and_keeps_moderation(self):
        """Model records left by 1.30.0 in a temporary database."""
        self.start()
        self.assertEqual(self.post(do="chat", name="Ali", text="one").status_code, 200)
        mid = self.read()["items"][0]["id"]
        self.assertEqual(self.admin(do="ban", id=mid).status_code, 200)
        self.db.execute("UPDATE talk SET ip='192.0.2.1', at=10000 WHERE id=?", (mid,))
        self.db.execute("UPDATE banned SET ip='192.0.2.1' WHERE cid=?", (self.cid,))
        with patch.object(event130.talk, "time") as clock:
            clock.time.return_value = 10601
            event130.fixture["c"].init()
        row = self.db.execute("SELECT ip, text FROM talk WHERE id=?", (mid,)).fetchone()
        self.assertEqual(tuple(row), ("", "one"))
        ban = self.db.execute("SELECT ip FROM banned WHERE cid=?", (self.cid,)).fetchone()
        self.assertEqual(ban[0], "")
        self.assertEqual(self.post(do="chat", name="Ali", text="two").status_code, 403)
        other = self.post(w="classmate1", do="chat", name="Lola", text="three")
        self.assertEqual(other.status_code, 200)

    def test_clear_while_viewer_is_between_pages(self):
        self.start()
        author, viewer = "writer000001", "classmate1"
        self.fill(self.cid, 301, who=author)
        first = self.read(viewer)
        self.assertTrue(first["more"])
        self.assertEqual(len(first["items"]), 300)
        last = self.read(author, first["rev"])
        self.assertEqual(len(last["items"]), 1)
        old = {m["id"] for m in first["items"] + last["items"]}
        self.assertEqual(len(old), 301)
        self.assertEqual(self.admin(do="clear").status_code, 200)
        result = self.post(w=author, do="chat", name="Ali", text="After")
        self.assertEqual(result.status_code, 200)
        for who, cursor in ((viewer, first["rev"]), (author, last["rev"])):
            with self.subTest(who=who):
                updates = []
                for _ in range(3):
                    page = self.read(who, cursor)
                    self.assertGreater(page["rev"], cursor)
                    cursor = page["rev"]
                    updates.extend(page["items"])
                    if not page["more"]:
                        break
                self.assertFalse(page["more"])
                self.assertCountEqual([m["id"] for m in updates if m.get("gone")], old)
                visible = [m for m in updates if not m.get("gone")]
                self.assertEqual([m["text"] for m in visible], ["After"])
                self.assertNotIn(visible[0]["id"], old)
                self.assertEqual(self.read(who, cursor)["items"], [])

    def test_same_time_edit_preserves_saved_schedule(self):
        event130.fixture["c"].set_setting(self.db, "live_on", True)
        self.db.executemany(
            "INSERT INTO videos(id,title,filename,status,created) VALUES(?,?,?,'ready',1)",
            [(v, v, v + ".mp4") for v in ("film1", "film2")])
        schedule = dict(tz="Asia/Tashkent", items=[
            dict(v="film1", at="08:05"), dict(v="film2", at="08:06")])
        result = self.client.post("/api/channels", headers=event130.H, json={
            "title": "Dars", "sources": [{"url": "list"}], "list": schedule})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["list"], schedule)
        cid = result.json["id"]
        edited = dict(schedule, items=[schedule["items"][0], dict(v="film2", at="8.05")])
        result = self.client.patch("/api/channels/" + cid, headers=event130.H, json={"list": edited})
        self.assertEqual(result.status_code, 400)
        saved = self.db.execute("SELECT playlist FROM channels WHERE id=?", (cid,)).fetchone()
        self.assertEqual(json.loads(saved[0]), schedule)


class Broadcast(unittest.TestCase):
    def test_restart_with_two_quality_levels(self):
        """Read the two published playlists after rebuilding Tape from disk."""
        live = event130.fixture["app"].live
        levels = ["v0", "v1"]

        def publish(root, start, minutes, label):
            tape = live.Tape(str(root), levels, minutes)
            with patch.object(live, "time") as clock:
                clock.time.return_value = start
                tape.begin(tape.space(0, levels))
            for level in levels:
                run = Path(tape.run, level)
                (run / "r000000000.ts").write_bytes(label + level.encode())
                (run / "run.m3u8").write_text("#EXTINF:4.000,\nr000000000.ts\n")
            self.assertEqual(tape.collect(start + 4), 1)

        for gap, minutes, expected in ((6, 0, [b"old", b"new"]), (40, 0, [b"new"]),
                                       (40, 30, [b"old", b"new"])):
            with self.subTest(gap=gap, minutes=minutes), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                publish(root, 10000, minutes, b"old")
                publish(root, 10004 + gap, minutes, b"new")
                names = []
                for level in levels:
                    folder = root / level
                    lines = (folder / "index.m3u8").read_text().splitlines()
                    files = [line for line in lines if line.endswith(".ts")]
                    names.append(files)
                    self.assertEqual([(folder / f).read_bytes() for f in files],
                                     [label + level.encode() for label in expected])
                self.assertEqual(names[0], names[1])


def load_tests(loader, tests, pattern):
    # The inherited webinar cases are counted separately by event130.py.
    suite = loader.loadTestsFromTestCase(Broadcast)
    suite.addTests(Panel(n) for n in sorted(vars(Panel)) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main(verbosity=2)
