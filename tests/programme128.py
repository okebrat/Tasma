"""Local schedule and output checks using tests/efir.py's temporary storage."""
import datetime
import json
import os
import secrets
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from efir import c, push, schedule


def item(v, at=None, secs=3600):
    return dict(v=v, title=v, dur=secs, at=at)


class Clock(unittest.TestCase):
    def test_dst(self):
        zone = "Europe/Kyiv"
        items = [item("a", "12:00"), item("b")]
        for day, gap in [("2024-03-30", 23), ("2024-10-26", 25)]:
            t = datetime.datetime.fromisoformat(day+"T12:00").replace(tzinfo=ZoneInfo(zone)).timestamp()
            expected = t + gap * 3600
            self.assertEqual(schedule.anchor(items, t, zone), (expected, 0))
            self.assertEqual(schedule.place(items, None, expected, zone), (0, expected))

    def test_overlap_and_gap(self):
        items = [item("a", "01:00"), item("b", "01:15")]
        self.assertEqual(schedule.place(items, None, 4600, "UTC"), (1, 4500))
        self.assertEqual(schedule.place(items, None, 8200, "UTC"), (0, 8100))

    def test_exact_boundary(self):
        items = [item("a", "01:00"), item("b"), item("c", "02:00")]
        last = dict(v="a", i=0, begun=3600)
        self.assertEqual(schedule.place(items, None, 7200, "UTC"), (2, 7200))
        self.assertEqual(schedule.place(items, last, 7200, "UTC"), (2, 7200))

    def test_edit_and_restart(self):
        last = dict(v="b", i=1, begun=3600)
        for ids, now, expected in [("ac", 4200, (1, 4200)), ("bac", 4200, (0, 3600)),
                                   ("abc", 8*3600+180, (2, 8*3600))]:
            self.assertEqual(schedule.place(list(map(item, ids)), last, now, "UTC"), expected)


class Output(unittest.TestCase):
    def check_api(self, embedded):
        c.init()
        from flask import g
        # Rendering channel data needs no development HLS server or UDP socket.
        with patch.dict(os.environ, TASMA_DEV="0"):
            import app
        key = secrets.token_hex(16)
        url = "rtmp://127.0.0.1:19350/live"
        x = push.clean([dict(kind="other", url=url+"/"+key if embedded else url,
                             key="" if embedded else key, on=True)], [])[0]
        self.assertFalse(key in push.hide("error "+push.target(x), x))
        db = c.db()
        self.addCleanup(db.close)
        vid = c.new_id()
        db.execute("INSERT INTO channels(id,title,created,pushes) VALUES(?,?,0,?)",
                   (vid, vid, json.dumps([x])))
        row = db.execute("SELECT * FROM channels WHERE id=?", (vid,)).fetchone()
        with app.app.test_request_context("/"):
            # test_request_context does not run the normal database setup.
            # The channel's localized status needs it even without MediaMTX.
            g.db = db
            result = app.channel_json(row, {})
        self.assertFalse(key in json.dumps(result), "channel_json returned the full marker")

    def test_separate_key(self):
        self.check_api(False)

    def test_url_with_key(self):
        self.check_api(True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
