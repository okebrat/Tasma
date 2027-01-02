"""P2P: checksums of the pieces, STUN, who may ask and where. Introducing viewers is tried in peers.py, the exchange itself by real browsers in nodes.py.

    python3 tests/p2p.py
"""
import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import search                                                        # noqa: E402  (test data and Flask client)
from search import app, c                                            # noqa: E402
import p2p                                                           # noqa: E402

A, B, C = "a" * 16, "b" * 16, "c" * 16


class Sums(search.Search):
    def film(self, levels=("v720", "v360"), n=5, ext="ts"):
        folder = Path(c.HLS) / "filmaaaa11"
        for level in levels:
            (folder / level).mkdir(parents=True, exist_ok=True)
            for i in range(n):
                (folder / level / ("%05d.%s" % (i, ext))).write_bytes(("%s-%d" % (level, i)).encode() * 1000)
        return folder

    def row(self):
        return self.db.execute("SELECT * FROM videos WHERE id='filmaaaa11'").fetchone()

    def finish(self):
        while p2p.prepare(self.db):
            pass

    def test_sums(self):
        import shutil
        shutil.rmtree(p2p.SUMS, ignore_errors=True)
        folder = self.film()
        self.finish()
        self.assertFalse(os.path.exists(p2p.SUMS), "work is done although the exchange is off")
        self.set(p2p={"on": True})
        self.finish()
        got = base64.b64decode(p2p.sums(self.row(), "v720"))
        self.assertEqual(len(got), 80)
        self.assertEqual(got[48:64], hashlib.sha256((folder / "v720/00003.ts").read_bytes()).digest()[:16])
        before = p2p.sums_path(self.row())
        self.db.execute("UPDATE videos SET version=version+1 WHERE id='filmaaaa11'")          # made anew: the old sums must not be used
        self.assertIsNone(p2p.sums(self.row(), "v720"))
        (folder / "v360/00002.ts").unlink()                                                   # a gap: numbers would no longer match the places
        self.finish()
        self.assertFalse(os.path.exists(before))
        self.assertIsNone(p2p.sums(self.row(), "v360"))
        self.assertTrue(p2p.sums(self.row(), "v720"))
        self.db.execute("UPDATE videos SET local=0 WHERE id='filmaaaa11'")                    # moved to another server: the sums stay
        self.finish()
        self.assertTrue(p2p.sums(self.row(), "v720"))

    def test_separate_audio_is_checked_too(self):
        shutil.rmtree(p2p.SUMS, ignore_errors=True)
        folder = self.film(levels=("v720", "a1"), n=4)
        self.set(p2p={"on": True})
        self.finish()
        got = base64.b64decode(p2p.sums(self.row(), "a1"))
        self.assertEqual(got[16:32], hashlib.sha256((folder / "a1/00001.ts").read_bytes()).digest()[:16])
        self.assertTrue(p2p.sums_path(self.row()).endswith(".2.json"), "sums made before audio was counted are made again")

    def test_live_room_and_sums(self):
        import live
        self.set(p2p={"on": True})
        c.set_setting(self.db, "live_on", True)
        cid = self.boss.post("/api/channels", json={"title": "Efir", "sources": [{"url": "push"}]}, headers={"X-Panel": "1"}).json["id"]
        self.db.execute("UPDATE channels SET version=3 WHERE id=?", (cid,))
        folder = Path(live.DIR) / cid
        (folder / "v0").mkdir(parents=True, exist_ok=True)
        parts = []
        for n in (900000010, 900000011, 900000012):
            path = folder / "v0" / ("%d.ts" % n)
            path.write_bytes(b"efir-%d" % n * 500)
            parts.append({"n": n, "s": [4.0], "at": 1, "cut": False, "size": [1], "h": [live.digest(str(path))]})
        parts.insert(0, {"n": 900000009, "s": [4.0], "at": 1, "cut": False, "size": [1]})        # older version without a sum
        (folder / "tape.json").write_text(json.dumps({"dirs": ["v0"], "gone": 0, "target": 5, "last": 900000012, "parts": parts}))
        first, raw = live.sums(cid, "v0", 900000011)
        self.assertEqual((first, raw), (900000011, bytes.fromhex(parts[2]["h"][0] + parts[3]["h"][0])))
        self.assertEqual(live.sums(cid, "v0", 0)[0], 900000010)
        self.assertIsNone(live.sums(cid, "v9", 0))
        room = "%s.L3" % cid
        t = c.page_token("p", room)
        r = self.guest.get("/play/sums/%s/v0?from=900000011&t=%s" % (room, t))
        self.assertEqual(r.data.decode(), "900000011:" + base64.b64encode(raw).decode())
        self.assertEqual(self.guest.get("/play/sums/%s/v0?from=x&t=%s" % (room, t)).status_code, 200)
        self.assertEqual(self.guest.get("/play/sums/%s.L2/v0?t=%s" % (cid, c.page_token("p", cid + ".L2"))).status_code, 404)      # old settings of the channel
        self.assertEqual(self.guest.get("/play/sums/%s/v0" % room).status_code, 403)
        self.db.execute("UPDATE channels SET active=0 WHERE id=?", (cid,))
        self.assertEqual(self.guest.get("/play/sums/%s/v0?t=%s" % (room, t)).status_code, 404)

    def test_one_address_cannot_make_a_server_slow(self):
        """Astra V3: brauzer belgisini almashtirib yuborilgan shikoyatlar bitta manzildan ikkitadan oshmaydi, server esa uchtasidan keyin shubhali."""
        self.film()
        t = c.page_token("v", "filmaaaa11")
        for n in range(40):
            r = self.guest.get("/play/v/filmaaaa11/filmaaaa11?w=%d&t=%s&slow=main" % (n, t), headers={"X-Real-IP": "5.5.5.5"})
            self.assertEqual(r.status_code, 204)
        self.assertEqual(app.cluster.complaints(self.db, __import__("time").time())["main"], 2)
        self.guest.get("/play/v/filmaaaa11/filmaaaa11?w=x&t=%s&slow=main" % t, headers={"X-Real-IP": "6.6.6.6"})
        self.assertEqual(app.cluster.complaints(self.db, __import__("time").time())["main"], 3)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM slow WHERE who LIKE '%5.5.5.5%'").fetchone()[0], 0)

    def test_who_may_ask(self):
        self.film()
        play = lambda: self.guest.get("/play/v/filmaaaa11/filmaaaa11?w=1&t=" + c.page_token("v", "filmaaaa11")).json
        self.assertIsNone(play()["peers"])
        self.assertNotIn(b"p2p.js", self.open("/v/filmaaaa11", Referer="https://film.test/1.html").data)
        self.set(p2p={"on": True})
        self.assertIn(b"p2p.js", self.open("/v/filmaaaa11", Referer="https://film.test/1.html").data)
        self.assertIsNone(play()["peers"], "no sums yet: pieces could not be checked")
        self.finish()
        d = play()["peers"]
        self.assertTrue(d["room"].startswith("filmaaaa11.") and d["stun"] and all(x.startswith("stun:") and x.endswith(":3478") for x in d["stun"]))
        # However many programs the processor allows, the address is the same before they have started and after: nobody is sent to another one and left alone
        for cores in (1, 2, 4, 16):
            with patch.object(p2p.os, "cpu_count", lambda: cores):
                d = play()["peers"]
                self.assertRegex(d["url"], r"^/play/peers/(%s/)?%s\?t=%s$" % ("[1-7]" if cores > 3 else "x", d["room"], d["t"]))
                self.assertEqual(d["after"], 0)
                files = [os.path.join(c.RUN_STATS, "peers%s.json" % (k or "")) for k in range(p2p.shards())]
                for x in files:
                    c.write_text(x, json.dumps({"at": time.time(), "n": 0, "max": 9000, "held": False, "long": False, "linked": 0, "big": [], "ten": [0, 0], "day": [0, 0]}))
                self.assertEqual(play()["peers"]["url"].split("?")[0], d["url"].split("?")[0], "%d cores" % cores)
                for x in files:
                    os.remove(x)
        self.assertEqual(self.guest.post(d["url"], json={}).status_code, 503, "an update is going on: the player must ask again later, not give up")
        self.assertEqual(self.guest.get("/play/sums/%s/v720?t=%s" % (d["room"], d["t"])).data.decode(), p2p.sums(self.row(), "v720"))
        self.assertEqual(self.guest.get("/play/sums/%s/v999?t=%s" % (d["room"], d["t"])).status_code, 404)
        for wrong in ("/play/sums/%s/v720" % d["room"], "/play/sums/%s/v720?t=1.%s" % (d["room"], "a" * 40), "/play/sums/other.1-x/v720?t=" + d["t"]):
            self.assertEqual(self.guest.get(wrong).status_code, 403, wrong)
        self.assertEqual(self.guest.get("/api/p2p").status_code, 401)
        state = self.boss.get("/api/p2p", headers={"X-Panel": "1"}).json
        self.assertEqual((state["ready"], state["all"]), (1, 1), "videos whose pieces cannot be checked are not counted")
        self.assertEqual((state["people"], state["room"], state["servers"]), (0, 0, 0))
        self.set(p2p={"on": False})
        self.assertEqual(self.guest.post(d["url"], json={}).status_code, 403)


for name in [x for x in dir(search.Search) if x.startswith("test_")]:        # the inherited tests run in search.py
    setattr(Sums, name, None)


class Helpers(Sums):
    def test_nodes_come_first(self):
        """A proxy in front of the panel passes no UDP: the address is told by the node, and the panel itself stays as the second one."""
        self.assertEqual(p2p.helpers(self.db, None, "cdn.film.test"), ["stun:cdn.film.test:3478"])
        self.assertEqual(p2p.helpers(self.db, {"url": "https://n1.film.test"}, "cdn.film.test"), ["stun:n1.film.test:3478", "stun:cdn.film.test:3478"])
        self.assertEqual(p2p.helpers(self.db, {"url": "http://cdn.film.test:8080"}, "cdn.film.test"), ["stun:cdn.film.test:3478"])

    def test_node_opens_when_told(self):
        stop, calls = threading.Event(), []
        with patch.object(p2p, "listen", lambda s, port, on: (calls.append(on()), stop.set())), patch.object(stop, "wait", lambda t: stop.is_set()):
            p2p.wanted_here.set()
            p2p.listener(stop, True)
        p2p.wanted_here.clear()
        self.assertEqual(calls, [True])


class Stun(unittest.TestCase):
    def test_answer(self):
        ask_ = struct.pack("!HHI", 1, 0, p2p.COOKIE) + b"123456789012"
        r = p2p.answer(ask_, ("203.0.113.7", 54321))
        self.assertEqual((r[:2], r[4:20]), (b"\x01\x01", ask_[4:20]))
        kind, size, _, family, port = struct.unpack("!HHBBH", r[20:28])
        self.assertEqual((kind, size, family, port ^ 0x2112), (0x20, 8, 1, 54321))
        self.assertEqual(socket.inet_ntoa(bytes(a ^ b for a, b in zip(r[28:32], struct.pack("!I", p2p.COOKIE)))), "203.0.113.7")
        for bad in (b"", b"GET / HTTP/1.1\r\n\r\n....", ask_[:19], ask_ + b"x", b"\x01\x01" + ask_[2:], ask_[:4] + b"0000" + ask_[8:], ask_ * 30):
            self.assertIsNone(p2p.answer(bad, ("1.2.3.4", 1)), bad)

    def test_open_only_when_on(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        stop, on = threading.Event(), [True, True, False]
        clock = iter(range(0, 10000, 6))
        with patch.object(p2p.time, "time", lambda: next(clock)):
            p2p.listen(stop, port, lambda: on.pop(0))
        self.assertEqual(on, [], "the port stayed open after P2P was turned off")

    def test_service(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        stop = threading.Event()
        t = threading.Thread(target=p2p.listen, args=(stop, port))
        t.start()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(5)
            time.sleep(0.2)
            s.sendto(b"trash", ("127.0.0.1", port))
            s.sendto(struct.pack("!HHI", 1, 0, p2p.COOKIE) + b"123456789012", ("127.0.0.1", port))
            self.assertEqual(s.recv(100)[8:20], b"123456789012")
        with patch("builtins.print") as said:
            p2p.listen(stop, port)                                   # the port is taken: a line in the log, the statistics go on
        self.assertIn("not available", said.call_args[0][0])
        stop.set()
        t.join(5)
        self.assertFalse(t.is_alive())


class Addresses(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "no node")
    def test_only_outside_addresses(self):
        """A viewer must never be made to knock on the devices of a home network, and the browser must not ask for the permission to do so."""
        inside = ["10.0.0.1", "127.0.0.1", "192.168.1.2", "172.16.0.1", "172.31.9.9", "169.254.1.1", "100.64.0.1", "100.127.9.9", "198.18.0.1", "224.0.0.1", "239.1.1.1", "255.255.255.255",
                  "0.0.0.0", "3f2a-1b.local", "fe80::1", "fd00::1", "::1", "::ffff:10.0.0.1", "router", "10.1", ""]
        outside = ["8.8.8.8", "203.0.113.1", "100.63.1.1", "100.128.0.1", "172.15.0.1", "172.32.0.1", "192.167.0.1", "220.1.1.1", "223.255.0.1", "2a01:4f8:c0c::1", "2001:db8::5"]
        code = """global.window = {}; new Function("window", "navigator", "matchMedia", require("fs").readFileSync(process.argv[1], "utf8"))(window, {}, () => ({}));
            console.log(JSON.stringify(JSON.parse(process.argv[2]).map(window.TasmaPeers.outside)))"""
        r = subprocess.run(["node", "-e", code, str(Path(p2p.__file__).parent / "static/p2p.js"), json.dumps(inside + outside)], capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout), [False] * len(inside) + [True] * len(outside), r.stderr)


if __name__ == "__main__":
    unittest.main()
