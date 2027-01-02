"""P2P introductions (app/peers.py): who is offered to whom, letters, limits, and the program itself behind its socket. Needs nothing but Python.

    python3 tests/peers.py
"""
import heapq
import json
import os
import random
import resource
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import peers                                                         # noqa: E402

A, B, C = "a" * 16, "b" * 16, "c" * 16
book = None


def ask(me, room="film.1-x", now=None, **k):
    return book.meet(room, dict({"id": me, "secret": me * 2, "level": "v720", "at": 10, "first": 0, "last": 0, "free": 0, "want": 4}, **k), now or time.time())


class Meet(unittest.TestCase):
    def setUp(self):
        global book
        book = peers.Book(cost=0.0001)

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

    def test_letters_are_not_kept(self):
        """The last viewers left: nobody asks any more, but their letters (with IP addresses) must not stay in the memory."""
        t = time.time()
        ask(A, now=t, free=8, last=5)
        ask(B, now=t, send=[[A, "candidate 198.51.100.77"]])
        self.assertEqual(book.bytes, 23)
        book.tidy(t + 30)
        self.assertEqual(len(book.peers), 2)
        book.tidy(t + 91)
        self.assertEqual((book.bytes, len(book.peers), book.teams, dict(book.rooms), book.linked), (0, 0, {}, {}, 0), "something is left of those who have gone")

    def test_the_gone_are_not_offered(self):
        ask(A, now=1000, first=5, last=30, free=8)
        self.assertEqual(ask(B, now=1029, at=12)["peers"], [A])
        self.assertEqual(ask(C, now=1031, at=12)["peers"], [])

    def test_letters(self):
        ask(A, free=8, last=5)
        ask(B, send=[[A, "hello"], [C, "nobody"], [A, "x" * 12001], "trash", [A]])
        self.assertIsNone(book.meet("film.1-x", {"id": A, "secret": "f" * 32, "level": "v720"}, time.time()), "a stranger reads the letters")
        self.assertEqual(ask(A)["mail"], [[B, "hello"]])
        self.assertEqual(ask(A)["mail"], [], "a letter came twice")
        ask(C, "film.2-y")
        ask(B, send=[[C, "another film"]])
        self.assertEqual(ask(C, "film.2-y")["mail"], [])
        for _ in range(10):
            ask(B, send=[[A, "spam"]] * 50)
        self.assertEqual(len(ask(A)["mail"]), 20)

    def test_book_does_not_grow_without_end(self):
        """However many fake viewers and letters come, the book stays within what the server gave it; those who did not fit watch from the server and ask again later."""
        book.max, book.letters = 3, 2
        for x in (A, B, C):
            ask(x, free=8)
        full = ask("d" * 16)
        self.assertEqual((full["peers"], full["mail"], len(book.peers), book.refused), ([], [], 3, 1))
        self.assertGreaterEqual(full["next"], 42)
        self.assertEqual(ask(A)["next"], 10, "an old viewer is not pushed out")
        ask(B, send=[[A, "1"], [A, "2"], [A, "3"]])
        self.assertEqual(len(ask(A)["mail"]), 2)
        ask(B, bye=1)
        self.assertEqual(ask("d" * 16)["next"], 10, "there is room again")

    def test_wrong_requests(self):
        for d in ({}, {"id": "x"}, {"id": A}, {"id": A, "secret": A}, {"id": A, "secret": A * 2, "level": "../x"}, {"id": A + "\n", "secret": A * 2, "level": "v720"}):
            self.assertIsNone(book.meet("film.1-x", d, time.time()), d)
        for k in (dict(at="x", first=None, last=[], free={}, want="9", send={}, known=5, peers=-5, servers="1"), dict(at=float("nan"), last=1e99, peers=1e99, free=1e9)):
            self.assertIsNotNone(ask(A, **k), k)

    def test_counts(self):
        ask(A, now=6000, links=1, peers=30_000_000, servers=10_000_000)
        ask(B, now=6000, links=1, servers=20_000_000)
        ask(C, now=6000)
        self.assertEqual((book.linked, book.shared), (2, {100: [30_000_000, 30_000_000]}))
        ask(A, now=6010, links=0)
        ask(B, now=6010, level="v480")                               # another quality: another circle of the same film
        self.assertEqual((book.linked, dict(book.rooms), len(book.teams)), (0, {"film.1-x": 3}, 2))
        ask(A, now=6000 + 1501 * 60, servers=5)
        self.assertEqual(list(book.shared), [1601], "traffic of the day before yesterday is not needed")

    def test_many_viewers_ask_less_often(self):
        """While the server has power to spare everybody asks every 10 seconds, then less and less often, but never more rarely than every 50."""
        seen = []
        for n in range(1, 30001):
            x = ask("%016x" % n, now=1000, want=0)["next"]
            if n in (100, 3100, 10000, 30000):
                seen.append(x)
        self.assertEqual(seen, [10, 12, 40, 50])

    def test_eight_places_eight_people(self):
        ask(A, now=1000, first=0, last=50, free=8)
        given = [x for _ in range(5) for i in range(16) for x in ask("%016x" % (i + 1000), now=1001, at=5, known=[A] if i < 8 and _ else [])["peers"]]
        self.assertEqual(given, [A] * 8)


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
        self.assertLess(top, 60, "P2P itself loads the panel")


    def test_a_large_crowd(self):
        """Thousands at once, in a film (everybody at another place) and on air (everybody at the same place): nearly everyone who asks is given somebody who has the piece and reads the letter in time."""
        for live in (False, True):
            with self.subTest(live=live):
                self.setUp()
                book.cost, r, n = 0.0005, random.Random(3), 20000
                start, pace = [r.random() * 50 for _ in range(n)], 0.25 if live else 0.16
                place = lambda i, now: 9e8 + int(now * pace) if live else int((i * 7919) % 1200 + (now - 1e6) * pace)
                asked = given = good = wait = 0
                for turn in range(2):
                    for i in sorted(range(n), key=lambda i: start[i]):
                        now = 1e6 + turn * 50 + start[i]
                        last, want = place(i, now), turn and i % 4 == 0
                        x = ask("%016x" % i, now=now, at=last + 1, first=max(0, last - 20), last=last, free=i % 2 * 6, want=2 if want else 0)
                        if want:
                            asked, given, wait = asked + 2, given + len(x["peers"]), wait + x["wait"]
                            good += sum(place(int(p, 16), now) >= last - 1 for p in x["peers"])
                self.assertGreater(given / asked, 0.97)
                self.assertGreater(good / given, 0.99, "offered those who do not have the piece")
                self.assertLess(wait / (asked / 2), 30, "the letters wait for a whole round")
                print("  %d viewers %s: %.0f%% of the wanted given, the answer is due in %.0f s" % (n, "on air" if live else "of a film", 100 * given / asked, wait / (asked / 2)))


class Program(unittest.TestCase):
    """The program as it runs on a server, asked the way nginx asks it."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.env = dict(os.environ, TASMA_DATA=self.dir.name, TASMA_RUN_STATS=self.dir.name, TASMA_SECRET_KEY="", TASMA_LINK_SECRET="of-the-node")
        self.path = Path(self.dir.name)
        self.start()

    def start(self, files=None):
        few = files and (lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (files, resource.getrlimit(resource.RLIMIT_NOFILE)[1])))
        self.p = subprocess.Popen([sys.executable, str(APP / "peers.py"), "1", "2"], env=self.env, preexec_fn=few)
        self.addCleanup(lambda p=self.p: (p.kill(), p.wait()))
        for _ in range(200):
            if (self.path / "peers1.sock").exists():
                return
            time.sleep(0.05)
        self.fail("did not start")

    def token(self, room, exp=None, key=b"of-the-node"):
        exp = exp or int(time.time()) + 600
        return "%d.%s" % (exp, peers.hmac.new(key, ("p:%s:%d" % (room, exp)).encode(), "sha256").hexdigest()[:40])

    def send(self, raw, cut=None):
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(5)
            s.connect(str(self.path / "peers1.sock"))
            s.sendall(raw[:cut])
            if cut:
                time.sleep(0.2)
                s.sendall(raw[cut:])
            return self.read(s)

    def read(self, s):
        out = b""
        while True:
            head, sep, body = out.partition(b"\r\n\r\n")
            if sep and len(body) >= int(head.lower().split(b"content-length: ")[1].split(b"\r\n")[0]):
                break
            out += s.recv(65536)
        self.assertIn(b"Access-Control-Allow-Origin: *", head)
        return int(head.split()[1]), json.loads(body)

    def post(self, me=A, room="film1.3-abc", token=None, body=None, cut=None):
        body = json.dumps({"id": me, "secret": me * 2, "level": "v720", "last": 9, "free": 2, "at": 5, "want": 1}) if body is None else body
        return self.send(("POST /play/peers/1/%s?t=%s HTTP/1.0\r\nHost: x\r\ncontent-length: %d\r\n\r\n%s" % (room, token or self.token(room), len(body), body)).encode(), cut)

    def test_introduces_and_refuses(self):
        self.assertEqual(self.post(A), (200, {"mail": [], "peers": [], "next": 10, "wait": 2}))
        self.assertEqual(self.post(B, cut=150)[1]["peers"], [A], "a request that came in two parts")
        for bad in (self.token("other.1-x"), self.token("film1.3-abc", 1000), self.token("film1.3-abc", key=b"of-the-panel"), "1.x"):
            self.assertEqual(self.post(token=bad)[0], 403, bad)
        for body in ("", "[1]", "{", "null", "[" * 50000, "{}"):
            self.assertEqual(self.post(body=body)[0], 400, body[:9])
        self.assertEqual(self.post(body="x" * 130000)[0], 413)
        for raw in (b"\r\n\r\n", b"GET / HTTP/1.0\r\n\r\n", b"POST \xff\xfe HTTP/1.0\r\n\r\n"):
            self.assertIn(self.send(raw)[0], (400, 403), raw)
        self.assertEqual(self.post(C)[0], 200, "a bad request broke the program")

    def test_one_connection_many_viewers(self):
        """nginx keeps the connection open and sends the requests of different viewers through it, sometimes cut in the middle."""
        raw = b""
        for i in range(50):
            body = json.dumps({"id": "%016x" % i, "secret": "%032x" % i, "level": "v720"})
            raw += ("POST /play/peers/film1.3-abc?t=%s HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n%s" % (self.token("film1.3-abc"), len(body), body)).encode()
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(5)
            s.connect(str(self.path / "peers1.sock"))
            for i in range(0, len(raw), 777):
                s.sendall(raw[i:i + 777])
            got = b""
            while got.count(b'"next":10') < 50:
                got += s.recv(65536)
            self.assertEqual(got.count(b"HTTP/1.1 200 OK"), 50)

    def test_many_connections_at_once(self):
        """A system service may open 1024 files by default. When a whole audience came at once, the program ran out of them and answered nobody."""
        self.p.send_signal(signal.SIGTERM)
        self.p.wait(5)
        (self.path / "peers1.sock").unlink()
        self.start(files=100)
        idle = [socket.socket(socket.AF_UNIX) for _ in range(300)]
        try:
            for s in idle:
                s.connect(str(self.path / "peers1.sock"))
            self.assertEqual(self.post(A)[0], 200)
        finally:
            for s in idle:
                s.close()

    def test_says_how_many_fit(self):
        self.post(body=json.dumps({"id": A, "secret": A * 2, "level": "v720", "peers": 500, "servers": 100, "links": 1}))
        for _ in range(60):
            d = json.loads((self.path / "peers1.json").read_text()) if (self.path / "peers1.json").exists() else {}
            if d.get("n"):
                break
            time.sleep(0.1)
        self.assertEqual((d["n"], d["linked"], d["big"], d["ten"], d["day"]), (1, 1, [], [500, 100], [500, 100]))
        self.assertGreater(d["max"], 3000)
        print("  this computer: one program introduces up to %d viewers at once" % d["max"])
        self.p.send_signal(signal.SIGTERM)                            # an update: the traffic of the day is not lost
        self.assertEqual(self.p.wait(5), 0)
        self.start()
        time.sleep(1.5)
        self.assertEqual(json.loads((self.path / "peers1.json").read_text())["day"], [500, 100])

    def test_turned_off(self):
        self.post(A)
        self.p.send_signal(signal.SIGUSR1)
        time.sleep(0.2)
        self.assertEqual(self.post(A)[0], 403, "open pages must learn that the exchange is off")
        self.p.send_signal(signal.SIGTERM)
        self.assertEqual(self.p.wait(5), 0)

    def test_limits_follow_the_server(self):
        with patch.dict(os.environ, self.env), patch.object(peers, "DATA", self.dir.name), patch.object(peers, "RUN", self.dir.name), patch.object(peers.os, "cpu_count", lambda: 4):
            s = peers.Server(0, 2)
            s.book.cost = 0.0001
            with patch.object(peers, "free_memory", lambda: 64 << 30):
                self.assertEqual(s.room(), 62500, "limited by the processor")
            with patch.object(peers, "free_memory", lambda: 200 << 20):
                self.assertEqual(s.room(), 5872, "limited by the memory")
                s.tick(2.0)
                self.assertEqual(s.book.max, 0, "the server is struggling: nobody new is taken")
                s.tick(0.0)
                self.assertEqual(s.book.max, 5872)

    def test_the_refused_do_not_load_the_server(self):
        """However many did not fit, all together they ask about fifty times a second."""
        with patch.dict(os.environ, self.env), patch.object(peers, "DATA", self.dir.name), patch.object(peers, "RUN", self.dir.name):
            s, now, crowd = peers.Server(0, 1), [time.time()], 100000
            with patch.object(peers.time, "time", lambda: now[0]):
                s.clock = (now[0], 0, 0, 0)
                for _ in range(200):
                    now[0] += 10
                    s.book.refused += int(crowd / s.book.again * 10)
                    s.tick()
            self.assertAlmostEqual(crowd / s.book.again, 56, delta=10)


class Place(unittest.TestCase):
    """Which server introduces the viewers of a film: the panel first, then the other servers, and the same place for everybody."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        import common, cluster, p2p
        self.c, self.cluster, self.p2p = common, cluster, p2p
        for key in ("DATA", "HLS", "UPLOADS", "IMPORT", "META", "RUN_STATS"):
            self.hold(patch.object(common, key, self.dir.name))
        self.hold(patch.object(common, "DB_PATH", self.dir.name + "/tasma.db"))
        self.hold(patch.object(p2p.os, "cpu_count", lambda: 2))
        self.hold(patch.object(cluster, "DEV", True))
        common.init()
        self.db = common.db()
        for n in ("n1", "n2"):
            self.db.execute("INSERT INTO nodes(id,name,url,state,link_secret,created) VALUES(?,?,?,'active',?,1)", (n, n, "https://%s.test" % n, "key-of-" + n))

    def hold(self, p):
        p.start()
        self.addCleanup(p.stop)

    def unit(self, k, n=0, most=1000, **more):
        return dict({"k": k, "n": n, "max": most, "held": False, "long": False, "linked": n // 2, "big": [], "ten": [30, 10], "day": [300, 100]}, **more)

    def panel(self, *units):
        for u in units:
            Path(self.dir.name, "peers%s.json" % (u["k"] or "")).write_text(json.dumps(dict(u, at=time.time())))

    def node(self, nid, *units):
        row = self.db.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone()
        self.cluster.ingest(self.db, row, {"version": "9", "https": True, "p2p": list(units)})

    def where(self, room="film.1-x"):
        return self.p2p.place(self.db, room, "T", 1)

    def test_the_same_place_from_the_first_second(self):
        """P2P has just been turned on or the server has just been updated: the programs are not running yet. Whoever opens the film now must
        meet those who open it a minute later. On a server with four cores they used to be sent to two different programs and never met."""
        rooms, self.p2p.os.cpu_count = ["film%d.1-x" % i for i in range(60)], lambda: 4
        first = [self.where(x) for x in rooms]
        self.assertEqual({x[0].split("film")[0] for x in first}, {"/play/peers/", "/play/peers/1/"})
        self.node("n1", self.unit(0))
        self.assertEqual(first, [self.where(x) for x in rooms], "a node takes the viewers while the panel is starting")
        self.panel(self.unit(1))                                             # one is running, the other is still starting
        self.assertEqual(first, [self.where(x) for x in rooms])
        self.panel(self.unit(0), self.unit(1))
        self.assertEqual(first, [self.where(x) for x in rooms])

    def test_a_busy_moment_does_not_part_a_film(self):
        self.node("n1", self.unit(0))
        self.panel(self.unit(0, 400, held=True, big=["large.1-x"]))
        at, after = self.where("small.1-x")
        self.assertTrue(at == "/play/peers/small.1-x?t=T" and 30 <= after <= 90, (at, after))
        self.assertTrue(self.where("large.1-x")[0].startswith("https://n1.test/"), "a large film finds company there too")

    def test_panel_first_then_nodes(self):
        self.assertEqual(self.where(), ("/play/peers/film.1-x?t=T", 0))
        self.node("n1", self.unit(0))
        self.node("n2", self.unit(0))
        self.panel(self.unit(0, 940), self.unit(1, 940))
        rooms = ["film%d.1-x" % i for i in range(60)]
        seen = [self.where(x)[0] for x in rooms]
        self.assertEqual(seen, [self.where(x)[0] for x in rooms], "viewers of one film are sent to different places")
        self.assertEqual({x.split("film")[0] for x in seen}, {"/play/peers/", "/play/peers/1/"})
        self.panel(self.unit(0, 960), self.unit(1, 960))
        seen = [self.where(x)[0] for x in rooms]
        self.assertEqual({x.split("film")[0] for x in seen}, {"https://n1.test/play/peers/0/", "https://n2.test/play/peers/0/"})
        self.assertEqual(seen, [self.where(x)[0] for x in rooms])
        room, token = seen[0].split("/")[-1].split("?t=")
        with patch.dict(os.environ, {"TASMA_SECRET_KEY": "", "TASMA_LINK_SECRET": "key-of-" + seen[0][8:10]}):
            self.assertEqual(peers.Server(0, 1).reply(seen[0].split(".test")[1], b"[]")[0], 400, "the node does not accept the pass")
        with patch.dict(os.environ, {"TASMA_SECRET_KEY": "", "TASMA_LINK_SECRET": "another"}):
            self.assertEqual(peers.Server(0, 1).reply(seen[0].split(".test")[1], b"[]")[0], 403)
        with patch.dict(os.environ, {"TASMA_SECRET_KEY": self.c.SECRET_KEY}):
            self.assertEqual(peers.Server(0, 1).reply("/play/peers/film.1-x?t=" + self.c.page_token("p", "film.1-x"), b"[]")[0], 400, "the panel does not accept its own pass")

    def test_a_large_film_moves_on_before_a_small_one(self):
        self.node("n1", self.unit(0))
        self.panel(self.unit(0, 800, big=["large.1-x"]))
        self.assertTrue(self.where("large.1-x")[0].startswith("https://n1.test/"))
        self.assertEqual(self.where("small.1-x")[0], "/play/peers/small.1-x?t=T", "the few viewers of a small film must not be parted")

    def test_no_room_anywhere(self):
        self.node("n1", self.unit(0, 990))
        self.panel(self.unit(0, 980), self.unit(1, 1000))
        at, after = self.where()
        self.assertTrue(at.startswith("/play/peers/film") and 300 <= after <= 900, (at, after))
        self.panel(self.unit(0, 10, held=True, long=True), self.unit(1, 1000))
        self.node("n1", self.unit(0, 10))
        self.assertTrue(self.where()[0].startswith("https://n1.test/"), "a struggling server is given new viewers")
        self.node("n1", self.unit(0, 10, held=True))
        self.assertTrue(30 <= self.where()[1] <= 90, "there is room, a wave of viewers is coming in: ask again in a minute")

    def test_a_silent_server_is_left_out(self):
        self.node("n1", self.unit(0))
        Path(self.dir.name, "peers.json").write_text(json.dumps(dict(self.unit(0), at=time.time() - 30)))
        self.assertTrue(self.where()[0].startswith("https://n1.test/"))
        self.db.execute("UPDATE nodes SET seen=seen-60")
        self.assertEqual(self.where(), ("/play/peers/film.1-x?t=T", 0))

    def test_numbers_for_the_panel(self):
        self.panel(self.unit(0, 100), self.unit(1, 20))
        self.node("n1", self.unit(0, 30, 5000))
        self.assertEqual(self.p2p.state(self.db), {"people": 150, "linked": 75, "room": 7000, "servers": 2, "share": 75, "saved": 900, "day": 75})

    def test_trash_from_a_node(self):
        for bad in ("x", {"k": 1}, [1, None, "x"], [{"k": 99}], [{"k": -1, "n": "9", "max": None, "big": 5, "ten": [1], "day": ["a", {}]}], [{"big": [{}] * 500, "n": 1e99}]):
            self.node("n1", *(bad if isinstance(bad, list) else [bad]))
            self.p2p.state(self.db)
            self.where()

    def test_crew(self):
        """Turned on in the settings: the programs start; killed: started again; turned off: they say so to the open pages and leave."""
        import threading
        con, stop = self.db, threading.Event()
        old = Path(self.dir.name, "p2p.db")
        old.write_text("1.35")
        self.hold(patch.dict(os.environ, {"TASMA_DATA": self.dir.name, "TASMA_RUN_STATS": self.dir.name, "TASMA_SECRET_KEY": self.c.SECRET_KEY}))
        self.hold(patch.object(self.p2p.os, "cpu_count", lambda: 4))
        t = threading.Thread(target=self.p2p.crew, args=(stop,))
        t.start()

        def until(what):
            for _ in range(150):
                if what():
                    return True
                time.sleep(0.1)
            return False
        try:
            time.sleep(2.5)
            self.assertEqual(self.p2p.report(), [], "works although the exchange is off")
            self.assertFalse(old.exists(), "the addresses kept by an earlier version are still on the disk")
            self.c.set_setting(con, "p2p", {"on": True})
            self.assertTrue(until(lambda: [u["k"] for u in self.p2p.report()] == [0, 1]))
            pids = lambda: subprocess.run(["pgrep", "-P", str(os.getpid()), "-f", "peers.py"], capture_output=True, text=True).stdout.split()
            first = pids()
            self.assertEqual(len(first), 2)
            os.kill(int(first[0]), signal.SIGKILL)
            self.assertTrue(until(lambda: len(set(pids()) - set(first)) == 1 and len(pids()) == 2), "a dead program is not started again")
            self.assertTrue(until(lambda: peers_answer(self.dir.name) == 403))
            self.c.set_setting(con, "p2p", {"on": False})
            self.assertTrue(until(lambda: not list(Path(self.dir.name).glob("peers*.json"))), "the old state would lead viewers astray when it is turned on again")
            good = b"a.1-x?t=" + self.c.page_token("p", "a.1-x").encode()
            self.assertTrue(until(lambda: peers_answer(self.dir.name, good) == 403), "open pages are not told that it is off")
        finally:
            stop.set()
            t.join(10)
        self.assertTrue(until(lambda: not pids()), "something is left running")


def peers_answer(folder, room=b"a.1-x?t=1." + b"0" * 40):
    with socket.socket(socket.AF_UNIX) as s:
        try:
            s.connect(folder + "/peers.sock")
        except OSError:
            return None
        s.sendall(b"POST /play/peers/%s HTTP/1.0\r\n\r\n" % room)
        return int(s.recv(100).split()[1])


if __name__ == "__main__":
    unittest.main()
