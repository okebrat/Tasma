"""P2P: introducing viewers, checksums of the pieces, STUN and who may ask. The exchange itself is tried by real browsers in nodes.py.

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


def ask(me, room="film.1-x", **k):
    return p2p.meet(room, dict({"id": me, "secret": me * 2, "level": "v720", "at": 10, "first": 0, "last": 0, "free": 0, "want": 4}, **k))


class Meet(unittest.TestCase):
    def setUp(self):
        for name in (p2p.BOOK, p2p.BOOK + "-wal", p2p.BOOK + "-shm"):
            if os.path.exists(name):
                os.remove(name)
        p2p._made.clear()

    def test_only_those_who_have_what_is_needed(self):
        self.assertEqual(ask(A, first=5, last=30, free=8, at=31)["peers"], [])
        self.assertEqual(ask(B, at=12)["peers"], [A])
        self.assertEqual(ask(B, at=12, known=[A])["peers"], [])
        self.assertEqual(ask(B, at=30)["peers"], [A], "only one piece ahead: it is enough")
        self.assertEqual(ask(B, at=32, free=8)["peers"], [A], "nearly the same place: one of the two will be ahead")
        self.assertEqual(ask(B, at=32)["peers"], [], "a phone cannot help the one behind it")
        ask(C, first=20, last=28, free=8, at=29)
        for _ in range(9):
            self.assertEqual(ask(B, at=30, free=8, want=1)["peers"], [A], "the one who has the piece now comes first")
        ask(C, bye=1)
        for wrong in (dict(at=33, free=8), dict(at=1), dict(at=12, level="v480"), dict(at=12, room="film.2-y"), dict(at=12, want=0)):
            room = wrong.pop("room", "film.1-x")
            self.assertEqual(ask(B, room, **wrong)["peers"], [], wrong)
        ask(A, first=5, last=30, free=0, at=31)                     # a phone or a busy one
        self.assertEqual(ask(B, at=12)["peers"], [])
        ask(A, first=5, last=30, free=8, at=31)
        ask(A, bye=1)
        self.assertEqual(ask(B, at=12)["peers"], [])

    def test_addresses_are_not_kept(self):
        """The last viewers left: nobody asks any more, but their letters (with IP addresses) must not stay on the disk."""
        ask(A, free=8, last=5)
        ask(B, send=[[A, "candidate 198.51.100.77"]])
        whole = lambda: b"".join(Path(p2p.BOOK + x).read_bytes() for x in ("", "-wal") if os.path.exists(p2p.BOOK + x))
        self.assertIn(b"198.51.100.77", whole())
        p2p.tidy(time.time() + 30)
        self.assertIn(b"198.51.100.77", whole(), "the letter has not been read yet")
        p2p.tidy(time.time() + 61)
        self.assertNotIn(b"198.51.100.77", whole())
        p2p.tidy(time.time() + 200)
        self.assertEqual(p2p.state(time.time())["people"], 0)

    def test_the_gone_are_not_offered(self):
        ask(A, first=5, last=30, free=8)
        with patch.object(p2p.time, "time", lambda now=time.time(): now + 31):
            self.assertEqual(ask(B, at=12)["peers"], [])

    def test_letters(self):
        ask(A, free=8, last=5)
        ask(B, send=[[A, "hello"], [C, "nobody"], [A, "x" * 12001], "trash", [A]])
        self.assertIsNone(p2p.meet("film.1-x", {"id": A, "secret": "f" * 32, "level": "v720"}), "a stranger reads the letters")
        self.assertEqual(ask(A)["mail"], [[B, "hello"]])
        self.assertEqual(ask(A)["mail"], [], "a letter came twice")
        ask(C, "film.2-y")
        ask(B, send=[[C, "another film"]])
        self.assertEqual(ask(C, "film.2-y")["mail"], [])
        for _ in range(10):
            ask(B, send=[[A, "spam"]] * 50)
        self.assertEqual(len(ask(A)["mail"]), 20)

    def test_wrong_requests(self):
        for d in ({}, {"id": "x"}, {"id": A}, {"id": A, "secret": A}, {"id": A, "secret": A * 2, "level": "../x"}, {"id": A + "\n", "secret": A * 2, "level": "v720"}):
            self.assertIsNone(p2p.meet("film.1-x", d), d)
        for k in (dict(at="x", first=None, last=[], free={}, want="9", send={}, known=5, peers=-5, servers="1"), dict(at=float("nan"), last=1e99, peers=1e99, free=1e9)):
            self.assertIsNotNone(ask(A, **k), k)

    def test_share_for_the_panel(self):
        self.assertEqual(p2p.state(), {"people": 0, "linked": 0, "share": 0, "saved": 0, "day": 0})
        ask(A, links=1, peers=30_000_000, servers=10_000_000)
        ask(B, links=1, servers=20_000_000)
        ask(C)
        self.assertEqual(p2p.state(), {"people": 3, "linked": 2, "share": 50, "saved": 30_000_000, "day": 50})

    def test_many_viewers_ask_less_often(self):
        self.assertEqual(ask(A)["next"], 10)
        con = p2p.book()
        con.executemany("INSERT INTO peers VALUES(?,?,?,?,?,0,0,0,0)", [("%016x" % i, "", "r", "v720", time.time()) for i in range(600)])
        con.close()
        self.assertEqual(ask(A)["next"], 30)

    def test_crowd_at_once(self):
        ask(A, first=0, last=50, free=8)
        lost = []

        def one(i):
            try:
                me = "%016x" % (i + 1000)
                for _ in range(5):
                    if ask(me, at=5)["peers"] != [A]:
                        lost.append(i)
            except Exception as e:
                lost.append(repr(e))
        t = [threading.Thread(target=one, args=(i,)) for i in range(16)]
        [x.start() for x in t]
        [x.join() for x in t]
        self.assertEqual(lost, [])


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
        url = "/play/peers/%s?t=%s" % (d["room"], d["t"])
        self.assertEqual(self.guest.post(url, json={"id": A, "secret": A * 2, "level": "v720"}).json, {"mail": [], "peers": [], "next": 10})
        self.assertEqual(self.guest.post(url, data=json.dumps({"id": A, "secret": A * 2, "level": "v720", "bye": 1}), content_type="text/plain").status_code, 200)
        self.assertEqual(self.guest.post(url, json=[1]).status_code, 400)
        self.assertEqual(self.guest.post(url, data="x" * 130000, content_type="application/json").status_code, 413)
        self.assertEqual(self.guest.get("/play/sums/%s/v720?t=%s" % (d["room"], d["t"])).data.decode(), p2p.sums(self.row(), "v720"))
        self.assertEqual(self.guest.get("/play/sums/%s/v999?t=%s" % (d["room"], d["t"])).status_code, 404)
        for wrong in ("/play/peers/%s" % d["room"], "/play/peers/%s?t=1.%s" % (d["room"], "a" * 40), "/play/peers/other.1-x?t=" + d["t"]):
            self.assertEqual(self.guest.post(wrong, json={}).status_code, 403, wrong)
        self.assertEqual(self.guest.get("/api/p2p").status_code, 401)
        state = self.boss.get("/api/p2p", headers={"X-Panel": "1"}).json
        self.assertEqual((state["ready"], state["all"]), (1, 1), "videos whose pieces cannot be checked are not counted")
        self.set(p2p={"on": False})
        self.assertEqual(self.guest.post(url, json={}).status_code, 403)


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
