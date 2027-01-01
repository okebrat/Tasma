"""Tasma 1.33+ live and separate-audio checksum protocol. All media is synthetic."""
import base64
import hashlib
import json
from pathlib import Path
import secrets
import time
import unittest

from seo23 import Local
from search import c
import live
import p2p

H = {"X-Panel": "1"}


def checksum(data):
    return hashlib.sha256(data).digest()[:16]


class Pieces(Local):
    def setUp(self):
        super().setUp()
        self.put(live, "DIR", str(Path(c.DATA, "live")))
        self.put(p2p, "SUMS", str(Path(c.DATA, "sums")))
        self.put(p2p, "BOOK", str(Path(c.DATA, "p2p.db")))
        self.set(p2p={"on": True})
        c.set_setting(self.db, "live_on", True)
        self.states = {}
        self.put(live, "state", lambda: self.states)

    def channel(self, way, webinar=False):
        create = self.boss.post("/api/channels", headers=H, json={
            "title": "Dars", "sources": [{"url": way}], "event": {"on": webinar}})
        self.assertEqual(create.status_code, 200)
        cid = create.json["id"]
        self.db.execute("UPDATE channels SET version=3,active=1 WHERE id=?", (cid,))
        self.states[cid] = dict(state="on", source=0, error="", fresh=time.time(), since=1,
                                levels=[dict(q=480, w=854, fps=25, avg=950000, copy=False)])
        return cid

    def player(self, vid):
        response = self.guest.get(f"/play/v/{vid}/{vid}",
                                  query_string={"t": c.page_token("v", vid), "w": "local"})
        self.assertEqual(response.status_code, 200)
        return response.json["peers"]

    def read(self, peers, level="v0", start=0):
        return self.guest.get(f"/play/sums/{peers['room']}/{level}",
                              query_string={"t": peers["t"], "from": start})

    def assert_room(self, peers, expected):
        self.assertEqual(self.read(peers).status_code, expected)
        response = self.guest.post(f"/play/peers/{peers['room']}",
                                   query_string={"t": peers["t"]},
                                   json={"level": "v0", "id": secrets.token_hex(8),
                                         "secret": secrets.token_hex(16), "want": 0})
        self.assertEqual(response.status_code, expected)
        if expected == 200:
            self.assertEqual(response.json["peers"], [])
            self.assertEqual(response.json["mail"], [])

    def tape(self, cid, numbers):
        folder = Path(live.DIR, cid)
        levels = ["v0", "v1"]
        parts = []
        expected = {}
        for n in numbers:
            hashes = []
            for level in levels:
                path = folder / level / f"{n}.ts"
                path.parent.mkdir(parents=True, exist_ok=True)
                data = f"{n}-{level}".encode() * 512
                path.write_bytes(data)
                hashes.append(live.digest(str(path)))
                expected[level, n] = checksum(data)
            parts.append({"n": n, "h": hashes, "s": [2, 2], "size": [len(data)] * 2})
        (folder / "tape.json").write_text(json.dumps({
            "dirs": levels, "gone": 0, "target": 3, "last": numbers[-1], "parts": parts}))
        return expected

    def test_live_playlist_webinar_and_sliding_window(self):
        for way, webinar in (("push", False), ("list", False), ("push", True)):
            with self.subTest(source=way, webinar=webinar):
                cid = self.channel(way, webinar)
                nums = [900000120, 900000121, 900000122, 900000124]
                data = self.tape(cid, nums)
                peers = self.player(cid)
                self.assertEqual(peers["room"], cid + ".L3")
                self.assertIs(peers["live"], True)
                for level in ("v0", "v1"):
                    for start, series in ((0, nums[:3]), (nums[1], nums[1:3]), (nums[3], nums[3:])):
                        r = self.read(peers, level, start)
                        self.assertEqual(r.status_code, 200)
                        self.assertEqual(r.headers["Cache-Control"], "no-store")
                        first, raw = r.data.split(b":", 1)
                        self.assertEqual(int(first), series[0])
                        self.assertEqual(base64.b64decode(raw, validate=True),
                                         b"".join(data[level, n] for n in series))
                self.assertEqual(self.read(peers, start=nums[-1] + 1).status_code, 404)
                self.tape(cid, nums[2:3])
                self.assertEqual(self.read(peers).data.split(b":", 1)[0], str(nums[2]).encode())

    def test_reconfigure_stop_delete(self):
        cid = self.channel("push")
        self.tape(cid, [900000123, 900000124])
        original = self.player(cid)
        self.assert_room(original, 200)
        self.assert_room(dict(original, room="missing000.L3"), 403)
        self.db.execute("UPDATE channels SET version=4 WHERE id=?", (cid,))
        self.assert_room(original, 404)
        current = self.player(cid)
        self.assertEqual(current["room"], cid + ".L4")
        self.assert_room(current, 200)
        self.set(p2p={"on": False})
        self.assert_room(current, 403)
        self.assertIsNone(self.player(cid))
        self.set(p2p={"on": True})
        self.db.execute("UPDATE channels SET active=0 WHERE id=?", (cid,))
        self.assert_room(current, 404)
        self.db.execute("UPDATE channels SET active=1 WHERE id=?", (cid,))
        self.assert_room(current, 200)
        self.assertEqual(self.boss.delete("/api/channels/" + cid, headers=H).status_code, 200)
        self.assert_room(current, 404)

    def test_two_audio_tracks_and_video(self):
        vid = "filmaaaa11"
        files = {}
        for track in ("v480", "a0", "a1"):
            folder = Path(c.HLS, vid, track)
            folder.mkdir()
            for n in range(3):
                data = (track + "-" + str(n)).encode() * 128
                (folder / f"{n:05}.ts").write_bytes(data)
                files[track, n] = checksum(data)
        self.assertIsNone(self.player(vid))
        for _ in range(5):
            if not p2p.prepare(self.db):
                break
        peers = self.player(vid)
        self.assertTrue(peers and not peers.get("live"))
        for track in ("v480", "a0", "a1"):
            response = self.read(peers, track)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(base64.b64decode(response.data, validate=True),
                             b"".join(files[track, n] for n in range(3)))
        self.assertEqual(self.read(peers, "a2").status_code, 404)
        self.db.execute("UPDATE videos SET version=version+1 WHERE id=?", (vid,))
        self.assertEqual(self.read(peers, "a1").status_code, 404)
        self.assertIsNone(self.player(vid))


if __name__ == "__main__":
    unittest.main(verbosity=2)
