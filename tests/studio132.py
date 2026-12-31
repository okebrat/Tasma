"""Local webinar controls. Flask clients, disposable databases, no LiveKit server."""
import contextlib
import io
import os
from pathlib import Path
import sqlite3
import stat
import time
import unittest
from unittest.mock import patch

import event130
from event130 import H, talk
import kit

c = event130.fixture["c"]
ORIGIN = {"Origin": "http://localhost"}


class Studio(event130.Event):
    def setUp(self):
        super().setUp()
        self.enter_patch(kit, "USED_DIR", str(self.root / "used"))

    def begin(self, **values):
        self.cid = self.channel(on=True, guests=True, **values)
        self.path = "/api/channels/" + self.cid
        self.v = self.viewer()
        _, self.t = self.page(self.v, self.cid)
        self.assertTrue(self.t)
        self.db.execute("UPDATE channels SET active=1 WHERE id=?", (self.cid,))

    def row(self):
        return self.db.execute("SELECT * FROM channels WHERE id=?", (self.cid,)).fetchone()

    def save(self, **values):
        return self.client.patch(self.path, json={"event": values}, headers=H)

    def link(self):
        return "/g/" + self.cid + "-" + talk.read(self.row())["gkey"]

    def test_restore_and_recheck(self):
        # Copy the DB through SQLite's backup API. Keep all restored files in the fixture.
        def restore(name, expected, recording=False):
            dest = self.root / name
            dest.mkdir()
            if recording:
                (dest / "rec" / "unfinished").mkdir(parents=True)
            copy = str(dest / "db.sqlite")
            with contextlib.closing(sqlite3.connect(copy)) as out:
                self.db.backup(out)
            with patch.object(c, "DB_PATH", copy), patch.object(c, "DATA", str(dest)):
                self.assertEqual(c.live_decide(), expected)
                self.assertEqual(c.live_decide(), expected)
                with contextlib.closing(c.db()) as restored:
                    self.assertIs(c.get_settings(restored)["live_on"], expected == "on")

        c.set_setting(self.db, "live_on", None)
        restore("fresh", "off")
        restore("interrupted", "on", recording=True)
        c.set_setting(self.db, "live_on", True)
        restore("opted-in", "on")
        self.channel(on=True)
        c.set_setting(self.db, "live_on", False)
        restore("existing-channel", "on")
        self.assertIs(c.get_settings(self.db)["live_on"], False)

    def test_decision_error_preserves_files_and_setting(self):
        c.set_setting(self.db, "live_on", None)
        marker = Path(c.DATA, "live", "marker")
        marker.parent.mkdir(exist_ok=True)
        marker.write_text("local")
        for name in ("init", "db", "live_used", "get_settings", "set_setting"):
            with self.subTest(name=name), patch.object(c, name, side_effect=OSError("fixture")):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(c.live_decide(), "on")
            self.assertEqual(marker.read_text(), "local")
            self.assertIsNone(c.get_settings(self.db)["live_on"])

    def test_rejected_edit_is_atomic(self):
        self.begin(about="Avvalgi dars")
        old = self.row()["event"]
        dates = (True, False, [], {}, "123", -1, 4000000001)
        invalid = dict(at=dates, until=dates, about=(False, 1, [], {}))
        for field in ("on", "chat", "ask", "hands", "public", "guests"):
            invalid[field] = ("false", 0, 1, None, [])
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    edit = dict(about="Yangi dars", chat=False)
                    edit[field] = value
                    self.assertEqual(self.save(**edit).status_code, 400)
                    self.assertTrue(self.row()["event"] == old)
        for value in (4000000000, 0, None):
            r = self.save(at=value, until=value, about=None)
            self.assertEqual(r.status_code, 200)
            e = talk.read(self.row())
            self.assertEqual((e["at"], e["until"], e["about"]), (value or 0, value or 0, ""))

    def test_guest_access_and_rotation(self):
        self.begin()
        first = self.link()
        def closed(path):
            self.assertEqual(self.v.get(path).status_code, 404)
            for suffix in ("/token", "/alive"):
                r = self.v.post(path + suffix, json={"name": "Ali"}, headers=ORIGIN)
                self.assertEqual(r.status_code, 404)
                self.assertFalse((r.get_json(silent=True) or {}).get("token"))

        closed(first.split("-", 1)[0] + "-missing")
        page = self.v.get(first)
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers.get("Referrer-Policy"), "no-referrer")
        self.assertEqual(page.headers.get("X-Frame-Options"), "DENY")
        for headers, data, expected in (
                ({}, {"name": "Ali"}, 403),
                ({"Origin": "https://other.test"}, {"name": "Ali"}, 403),
                (ORIGIN, {}, 400), (ORIGIN, {"name": " \t\n "}, 400),
                (ORIGIN, {"name": "Ali"}, 200)):
            r = self.v.post(first + "/token", headers=headers, json=data)
            self.assertEqual(r.status_code, expected)
            self.assertEqual(bool((r.get_json(silent=True) or {}).get("token")), expected == 200)
        self.assertEqual(self.save(newkey=True).status_code, 200)
        second = self.link()
        self.assertTrue(first != second)
        closed(first)
        self.assertEqual(self.v.get(second).status_code, 200)
        self.assertEqual(self.admin(do="finish").status_code, 200)
        closed(second)

    def test_studio_owner_and_panel_header(self):
        self.begin()
        studio = "/studio/" + self.cid
        self.assertEqual(self.v.get(studio).status_code, 302)
        self.assertEqual(self.client.get(studio).status_code, 200)
        url = self.path + "/guests"
        deadline = int(time.time()) + 3600
        for data, method in [
                (dict(do="mute", identity="guest", track="local"), "MutePublishedTrack"),
                (dict(do="kick", identity="guest"), "RemoveParticipant"),
                (dict(do="until", until=deadline), None)]:
            with self.subTest(action=data["do"]), patch.object(kit, "admin") as rpc:
                for client, headers, expected in ((self.v, {}, 401), (self.v, H, 401),
                                                  (self.client, {}, 403)):
                    r = client.post(url, headers=headers, json=data)
                    self.assertEqual(r.status_code, expected)
                    rpc.assert_not_called()
                    self.assertEqual(talk.read(self.row())["until"], 0)
                self.assertEqual(self.client.post(url, headers=H, json=data).status_code, 200)
                if method:
                    rpc.assert_called_once()
                    self.assertEqual(rpc.call_args.args[:2], (self.cid, method))
                else:
                    rpc.assert_not_called()
                    self.assertEqual(talk.read(self.row())["until"], deadline)

    def test_livekit_boundaries(self):
        now = int(time.time())
        self.begin(at=now + 14400)
        for offset, expected in ((0, False), (7199, False), (7200, True), (14400, True)):
            self.assertIs(kit.needed(self.row(), now + offset), expected)
        stamp = Path(kit.USED_DIR, self.cid)
        for page in ("studio", "guest"):
            with self.subTest(page=page):
                if page == "studio":
                    result = self.client.get("/studio/" + self.cid)
                else:
                    result = self.v.post(self.link() + "/alive", json={}, headers=ORIGIN)
                self.assertEqual(result.status_code, 200)
                self.assertTrue(stamp.is_file())
                os.utime(stamp, (now, now))
                self.assertTrue(kit.needed(self.row(), now + 899))
                self.assertFalse(kit.needed(self.row(), now + 900))
                stamp.unlink()
        self.assertEqual(self.save(at=0).status_code, 200)
        kit.mark(self.cid)
        self.assertTrue(kit.needed(self.row()))
        self.assertEqual(self.admin(do="finish").status_code, 200)
        self.assertFalse(kit.needed(self.row()))
        self.assertEqual(self.save(at=now + 60).status_code, 200)
        self.assertTrue(kit.needed(self.row()))
        self.assertEqual(self.save(guests=False).status_code, 200)
        self.assertFalse(kit.needed(self.row()))

    def test_local_kit_file(self):
        path = Path(c.DATA, "livekit.json")
        self.assertFalse(path.exists())
        first = kit.keys()
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertTrue(all(first) and kit.keys() == first)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_invite_two_viewers_finish_and_fresh(self):
        self.begin()
        people = ("viewer000001", "viewer000002")
        self.assertEqual(self.admin(do="say", text="Dars").status_code, 200)
        for who in people:
            r = self.post(do="hand", w=who, name="Ali", up=True)
            self.assertEqual(r.status_code, 200)
            self.assertFalse(self.read(who).get("join"))
        self.assertEqual(self.admin(do="invite", who=people[1]).status_code, 200)
        self.assertFalse(self.read(people[0]).get("join"))
        self.assertTrue(self.read(people[1]).get("join") == self.link())
        self.assertEqual(self.admin(do="finish").status_code, 200)
        for who in people:
            self.assertFalse(self.read(who).get("join"))
        self.assertEqual(self.post(do="chat", text="Dars", name="Ali").status_code, 400)
        q = {"t": c.page_token("v", self.cid), "w": "viewer000001"}
        r = self.v.get(f"/play/v/{self.cid}/{self.cid}", query_string=q)
        self.assertEqual((r.status_code, r.json.get("ended")), (503, True))
        self.assertEqual(self.save(at=int(time.time()) + 3600).status_code, 200)
        self.assertFalse(self.read()["ev"]["end"])
        self.assertEqual([m["text"] for m in self.read()["items"]], ["Dars"])
        self.assertEqual(self.admin(do="fresh").status_code, 200)
        self.assertEqual([m for m in self.read()["items"] if not m.get("gone")], [])
        self.assertEqual(self.client.get(self.path + "/talk").json["hands"], [])


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(Studio(n) for n in sorted(vars(Studio)) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
