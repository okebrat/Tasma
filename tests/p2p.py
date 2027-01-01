"""P2P: introducing viewers, checksums of the pieces, STUN and who may ask. The exchange itself is tried by real browsers in nodes.py.

    python3 tests/p2p.py
"""
import base64
import hashlib
import heapq
import json
import os
import random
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


def ask(me, room="film.1-x", now=None, **k):
    return p2p.meet(room, dict({"id": me, "secret": me * 2, "level": "v720", "at": 10, "first": 0, "last": 0, "free": 0, "want": 4}, **k), now)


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
        ask(A, first=5, last=30, free=8, at=31)
        for _ in range(8):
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

    def test_book_does_not_grow_without_end(self):
        """Astra V2: tanishtirish daftari va xatlar umumiy chegaradan oshmaydi; oshsa, yangi tomoshabin serverdan ko'raveradi."""
        with patch.object(p2p, "CROWD_MAX", 3), patch.object(p2p, "MAIL_MAX", 2):
            ask(A, free=8)
            ask(B)
            ask(C)
            full = ask("d" * 16)
            self.assertEqual((full["peers"], full["mail"]), ([], []))
            self.assertIsNone(p2p.book().execute("SELECT 1 FROM peers WHERE id=?", ("d" * 16,)).fetchone())
            self.assertIsNotNone(ask(A), "an old viewer is not pushed out")
            ask(B, send=[[A, "1"], [A, "2"], [A, "3"]])
            self.assertEqual(len(ask(A)["mail"]), 2)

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
        """Many requests in the same instant: no error, and the eight places go to eight different people."""
        ask(A, first=0, last=50, free=8)
        lost, given = [], []

        def one(i):
            try:
                me = "%016x" % (i + 1000)
                for _ in range(5):
                    given.extend((me, x) for x in ask(me, at=5)["peers"])
            except Exception as e:
                lost.append(repr(e))
        t = [threading.Thread(target=one, args=(i,)) for i in range(16)]
        [x.start() for x in t]
        [x.join() for x in t]
        self.assertEqual(lost, [])
        self.assertEqual(len({me for me, _ in given}), 8)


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
        ok = self.guest.post("/play/peers/%s?t=%s" % (room, t), json={"id": A, "secret": A * 2, "level": "v0", "first": 900000010, "last": 900000012, "at": 900000013, "free": 2})
        self.assertEqual(ok.status_code, 200)
        found = p2p.meet(room, {"id": B, "secret": B * 2, "level": "v0", "at": 900000012, "first": 0, "last": 0, "free": 0, "want": 4})
        self.assertEqual(found["peers"], [A], "live piece numbers are not cut")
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
        url = "/play/peers/%s?t=%s" % (d["room"], d["t"])
        self.assertEqual(self.guest.post(url, json={"id": A, "secret": A * 2, "level": "v720"}).json, {"mail": [], "peers": [], "next": 10, "wait": 2})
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


class Crowd(unittest.TestCase):
    """The real meet() in virtual time; the viewers follow the rules of p2p.js."""
    setUp = Meet.setUp

    @staticmethod
    def last(t, start, piece):                                      # the player keeps 60 seconds ahead
        return int((max(0, t - start - 1) + 60) // piece) - 1

    def test_two_are_introduced_within_a_minute(self):
        """1.24.0 looked only for those who had the next piece according to a report up to 10 seconds old: two people at nearly the same place were often not introduced at all."""
        late = []
        for i in range(120):
            r = random.Random(i)
            self.setUp()
            t0 = 1.8e9 + i * 1000
            begin = {A: t0, B: t0 + (r.uniform(0.5, 3), r.uniform(8.5, 10.5), r.uniform(12, 40))[i % 3]}
            queue, met = [(begin[x] + r.uniform(5, 10), x) for x in (A, B)], None
            while met is None and min(queue)[0] < begin[B] + 60:
                t, me = queue.pop(queue.index(min(queue)))
                n = self.last(t, begin[me], 10.34)
                x = ask(me, now=t, at=n + 1, last=n, free=8)
                met = t - begin[B] if x["peers"] else None
                queue.append((t + x["next"], me))
            late.append(met if met is not None else 999)
        self.assertLess(max(late), 21, "introduced too late or not at all")
        print("  two viewers: introduced in %.1f s on average, %.1f s at the latest" % (sum(late) / len(late), max(late)))

    def test_place_is_reserved(self):
        ask(A, now=1000, first=0, last=30, free=8, at=31)
        got = [ask("%016x" % i, now=1001, at=12)["peers"] for i in range(20)]
        self.assertEqual(sum(map(len, got)), 8, "one viewer can answer eight, the rest would wait for nothing")
        ask(A, now=1010, first=0, last=31, free=3, at=32)                    # his own next report says how many places are left
        self.assertEqual(sum(len(ask("%016x" % i, now=1011, at=12)["peers"]) for i in range(20, 40)), 3)

    def test_place_is_kept_while_the_letter_is_on_its_way(self):
        """Eight are introduced to him just before his report. The report knows nothing about them: the same places must not be given to eight more."""
        ids = ["%016x" % i for i in range(40)]
        ask(A, now=1000, last=30, free=8, at=31)
        got = [x for x in ids[:8] if ask(x, now=1009.9, at=12)["peers"]]
        self.assertEqual(ask(A, now=1010, last=31, free=8, at=32)["mail"], [])
        got += [x for x in ids[8:16] if ask(x, now=1010.1, at=12)["peers"]]
        for x in got:
            ask(x, now=1011, at=12, known=[A], want=0, send=[[A, '{"o":1}']])
        self.assertEqual(len(ask(A, now=1020, last=32, free=8, at=33)["mail"]), 8)
        self.assertEqual([ask(x, now=1021, at=12)["peers"] for x in ids[16:20]], [[]] * 4, "the eight have been delivered, but not answered yet")
        ask(A, now=1030, last=33, free=0, at=34, known=ids[:8])
        self.assertEqual(ask(ids[20], now=1031, at=12)["peers"], [])
        ask(A, now=1040, last=34, free=2, at=35, known=ids[:6])             # two have left: exactly two places are free again
        self.assertEqual(sum(len(ask(x, now=1041, at=12)["peers"]) for x in ids[21:30]), 2)

    def test_place_of_the_silent_comes_back(self):
        ask(A, now=1000, last=30, free=1, at=31)
        self.assertEqual(ask(B, now=1002, at=12)["peers"], [A])              # and closed the page without a word
        self.assertEqual(ask(C, now=1003, at=12)["peers"], [])
        ask(A, now=1010, last=31, free=1, at=32)
        self.assertEqual(ask(C, now=1011, at=12)["peers"], [A])

    def test_letters_of_the_gone_are_not_delivered(self):
        """Called and closed the page: whether the letter was sent before the goodbye or together with it, it must not take the place of others."""
        for together in (False, True):
            with self.subTest(together=together):
                self.setUp()
                ask(A, now=1000, last=30, free=1, at=31)
                self.assertEqual(ask(B, now=1001, at=12)["peers"], [A])
                letter = [[A, '{"o":1}']]
                if not together:
                    ask(B, now=1002, at=12, known=[A], want=0, send=letter)
                ask(B, now=1003, bye=1, send=letter if together else [])
                self.assertEqual(ask(A, now=1010, last=31, free=1, at=32)["mail"], [])
                self.assertEqual(ask(C, now=1011, at=12)["peers"], [A])

    def test_the_full_do_not_take_places(self):
        """Four are on their way to him and he has four places: he cannot call anybody, so he must not hold a place of others."""
        ids = ["%016x" % i for i in range(4)]
        ask(A, now=1000, last=30, free=4, at=31)
        self.assertEqual([ask(x, now=1009, at=12)["peers"] for x in ids], [[A]] * 4)
        ask(B, now=1009.5, last=40, free=1, at=41)
        self.assertEqual(ask(A, now=1010, last=31, free=4, at=32)["peers"], [])
        self.assertEqual(ask(C, now=1010.5, at=35)["peers"], [B])

    def test_who_reads_right_now_comes_last(self):
        """A letter needs a second or two: the one who writes in a second would get it only after a whole round."""
        ask(A, now=1000, last=30, free=8, at=31)
        ask(C, now=1003, last=30, free=8, at=31)
        self.assertEqual(ask(B, now=1005, at=12, want=1)["peers"], [A])
        x = ask("d" * 16, now=1009, at=12, want=1)
        self.assertEqual((x["peers"], x["wait"]), ([C], 6))
        self.assertEqual(ask("e" * 16, now=1009, at=12, known=[C])["wait"], 12, "if there is nobody else, his next round is waited for")

    def test_wait_is_when_the_other_one_reads(self):
        ask(A, now=1000, last=30, free=8, at=31)
        self.assertEqual(ask(B, now=1004, at=12)["wait"], 8)                 # he writes at 1010
        self.assertEqual(ask(C, now=1004, at=90)["wait"], 2)

    def test_many_viewers(self):
        """400 people open one film within ten minutes."""
        r, people, queue, seq = random.Random(5), {}, [], 0
        hits, calls, lost, end = {}, 0, 0, 1.8e9 + 840
        for i in range(400):
            v = {"id": "%016x" % (i + 1), "start": 1.8e9 + r.random() * 600, "links": {}, "foes": set(), "box": [], "due": 0, "share": r.random() < 0.5, "met": False}
            people[v["id"]] = v
            queue.append((v["start"] + r.uniform(5, 10), i, v["id"]))
        heapq.heapify(queue)
        while queue[0][0] < end:
            t, _, me = heapq.heappop(queue)
            v, links = people[me], people[me]["links"]
            hits[int(t) // 10] = hits.get(int(t) // 10, 0) + 1
            for k in [k for k, x in links.items() if not x["on"] and t > x["until"]]:
                lost += links.pop(k)["mine"]
                v["foes"].add(k)
            n = self.last(t, v["start"], 6)
            x = ask(me, now=t, at=n + 1, first=max(0, n - 24), last=n if v["share"] else 0, free=max(0, 8 - len(links)) if v["share"] else 0, known=[*links, *v["foes"]][-40:],
                    want=max(0, min(8 - len(links), 4 - sum(y["mine"] for y in links.values()))), send=[v["box"].pop(0) for _ in range(min(8, len(v["box"])))])
            for who, body in x["mail"]:
                kind, there = json.loads(body), links.get(who)
                if "o" in kind and there and there["mine"] and not there["on"] and me < who:
                    del links[who]
                if "o" in kind and who not in links and who not in v["foes"] and v["share"] and len(links) < 8:
                    links[who] = {"mine": False, "on": False, "until": t + 30}
                    v["box"].append([who, '{"r":1}'])
                elif "r" in kind and there and there["mine"] and t <= there["until"]:
                    there["on"] = v["met"] = people[who]["met"] = True
                    people[who]["links"].get(me, {})["on"] = True
            for who in x["peers"]:
                if who not in links and len(links) < 8:
                    links[who] = {"mine": True, "on": False, "until": t + x["wait"] + 20}
                    v["box"].append([who, '{"o":1}'])
                    v["due"], calls = t + x["wait"], calls + 1
            waiting, left, seq = any(y["mine"] and not y["on"] for y in links.values()), v["due"] - t, seq + 1
            heapq.heappush(queue, (t + (1 if v["box"] else min(x["next"], left if left > 0 else 4) if waiting else x["next"]), 1000 + seq, me))
        met, top = sum(v["met"] for v in people.values()), max(hits.values()) / 10
        print("  400 viewers: %d linked, %d calls, %d%% without an answer, at most %.0f requests a second" % (met, calls, 100 * lost / calls, top))
        self.assertGreater(met, 370)
        self.assertLess(lost / calls, 0.03)
        self.assertLess(top, 40, "P2P itself loads the panel")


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
