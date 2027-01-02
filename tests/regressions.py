"""Run directly in a new Python process with Flask installed. No worker required."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

BLOCK = 8 << 20


class RegressionTests(unittest.TestCase):
    def test_js_names_do_not_clash(self):
        """`var x` next to `function x` silently replaces the function; with `let` the same code does not parse."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        for path in sorted((Path(__file__).parent.parent / "app/static").glob("*.js")):
            if path.name.endswith(".min.js"):
                continue
            code = re.sub(r"\bvar\b", "let", path.read_text(encoding="utf-8"))
            with tempfile.TemporaryDirectory() as tmp:
                probe = Path(tmp) / path.name
                probe.write_text(code, encoding="utf-8")
                done = subprocess.run([node, "--check", str(probe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 0, path.name + ": " + done.stderr[:400])

    def test_js_sha256(self):
        """The panel on http:// has no crypto.subtle and counts SHA-256 itself."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        code = re.search(r"\n  function sha256js\(.*?\n  }\n", (Path(__file__).parent.parent / "app/static/panel.js").read_text(encoding="utf-8"), re.S).group(0)
        probe = code + """
            const real = b => require("crypto").createHash("sha256").update(b).digest("hex"), mine = b => Buffer.from(sha256js(new Uint8Array(b))).toString("hex");
            const all = require("crypto").randomBytes(9000001);
            for (const n of [...Array(200).keys(), 4096, 8388608, 9000001]) if (mine(all.subarray(0, n)) !== real(all.subarray(0, n))) throw new Error("length " + n);
            console.log(mine(Buffer.from("abc")));"""
        done = subprocess.run([node, "-e", probe], capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, hashlib.sha256(b"abc").hexdigest()), done.stderr[-400:])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for key in ("DATA", "UPLOADS", "HLS", "IMPORT", "META", "RUN", "RUN_STATS"):
            path = self.root / key
            path.mkdir()
            self.enter_patch(c, key, str(path))
        self.enter_patch(c, "DB_PATH", str(self.root / "test.db"))
        c.init()
        self.proofs = {}
        self.db = c.db()
        self.addCleanup(self.db.close)
        c.set_setting(self.db, "password", "local-test-session")
        self.client = app.app.test_client()
        with self.client.session_transaction() as session:
            session["admin"] = c.get_settings(self.db)["password"][-16:]

    def enter_patch(self, obj, key, value):
        change = patch.object(obj, key, value)
        change.start()
        self.addCleanup(change.stop)

    def start(self, name="A.mp4", **fields):
        return self.client.post("/api/videos", json=dict(filename=name, size=8, **fields),
                                headers={"X-Panel": "1"})

    def send(self, vid, offset, data, **other):
        """Like the panel: every answer carries the proof for the next chunk. proof=... replaces it, None sends none."""
        proof = other.get("proof", self.proofs.get(vid))
        response = self.client.put(f"/api/videos/{vid}/data?offset={offset}", data=data, content_type="application/octet-stream",
                                   headers={"X-Panel": "1", **({"X-Proof": proof} if proof else {})})
        if response.status_code == 200:
            self.proofs[vid] = response.json.get("proof")
        return response

    def prove(self, vid, data, at=0, to=None, proof=None):
        """What the panel sends before it resumes: SHA-256 of every 8 MB block of its own file."""
        to = len(data) if to is None else to
        sums = [hashlib.sha256(data[i:min(i + BLOCK, to)]).hexdigest() for i in range(at, to, BLOCK)]
        return self.client.post(f"/api/videos/{vid}/proof", json=dict(at=at, to=to, proof=proof, sums=sums), headers={"X-Panel": "1"})

    def disk(self, vid):
        return Path(c.source_path(vid)).read_bytes()

    def partial(self):
        response = self.start()
        self.assertEqual(response.status_code, 200)
        vid = response.json["id"]
        self.assertEqual(self.send(vid, 0, b"AAAA").json["received"], 4)
        return vid

    def test_changes_in_the_panel_language(self):
        """The list before an update is in the language of the panel; a version without a translation is shown in English."""
        pages = {"app/VERSION": "9.2.0\n", "CHANGELOG.md": "# C\n\n## 9.2.0\n\n- two\n\n## 9.1.0\n\n- one\n\n## 0.0.1\n\n- old\n",
                 "CHANGELOG.ru.md": "# C\n\n## 9.1.0\n\n- раз\n", "CHANGELOG.uz.md": "# C\n\n## 9.2.0\n\n- ikki\n\n## 9.1.0\n\n- bir\n"}
        asked = []

        def fetch(url):
            asked.append(url[len(app.RAW):])
            if asked[-1] not in pages:
                raise OSError("404")
            return pages[asked[-1]]
        self.enter_patch(app, "fetch", fetch)
        get = lambda: self.client.get("/api/update", headers={"X-Panel": "1"}).json
        for lang, notes in (("ru", ["two", "раз"]), ("uz", ["ikki", "bir"]), ("kk", ["two", "one"]), ("en", ["two", "one"])):
            c.set_setting(self.db, "lang", lang)
            got = get()
            self.assertEqual((got["latest"], got["newer"], got["notes"], got["error"]), ("9.2.0", True, notes, None), lang)
            before = len(asked)
            self.assertEqual(get()["notes"], notes)
            self.assertEqual(len(asked), before, "asked GitHub again: " + lang)

    def test_resume_original(self):
        vid = self.partial()
        self.assertEqual(self.start(resume=vid).json["received"], 4)
        proof = self.prove(vid, b"AAAA")
        self.assertEqual(proof.status_code, 200)
        self.assertEqual(self.send(vid, 4, b"aaaa", proof=proof.json["proof"]).status_code, 200)
        self.assertEqual(self.disk(vid), b"AAAAaaaa")
        self.assertEqual(self.state(vid), (8, "queued"))

    def state(self, vid):
        return tuple(self.db.execute("SELECT received,status FROM videos WHERE id=?", (vid,)).fetchone())

    def test_resume_without_content_proof(self):
        # Model the current client picking BBBBbbbb after sending AAAA.
        # The old protocol never transmits the new file's prefix.
        vid = self.partial()
        response = self.start("B.mp4", resume=vid)
        if response.status_code == 200 and response.json["id"] == vid and response.json["received"] == 4:
            self.send(vid, 4, b"bbbb", proof=None)
        else:
            self.assertIn(response.status_code, (200, 400, 409, 422))
        self.assertNotEqual((self.state(vid), Path(c.source_path(vid)).read_bytes()),
                            ((8, "queued"), b"AAAAbbbb"), "Ikki fayl aralashib navbatga tushdi")

    def untouched(self, vid, response, data=b"AAAA"):
        self.assertEqual(response.status_code, 409, response.get_data(as_text=True))
        self.assertEqual((self.state(vid), self.disk(vid)), ((len(data), "uploading"), data))

    def test_resume_other_file_same_name(self):
        """BBBBbbbb has the name and the size of the unfinished AAAAaaaa: whatever way it comes, nothing is written."""
        ways = {"resume": dict(resume=True), "compare asked, samples ignored": dict(resume=True, compare=True), "found by name and size": {}, "direct PUT": None}
        for way, ask in ways.items():
            with self.subTest(way):
                vid = self.partial()
                if ask is not None:
                    found = self.start(**{**ask, **({"resume": vid} if ask.get("resume") else {})})
                    self.assertEqual((found.status_code, found.json["id"], found.json["received"]), (200, vid, 4))
                self.untouched(vid, self.send(vid, 4, b"bbbb", proof=None))
                other = self.prove(vid, b"BBBB")
                self.untouched(vid, other)
                self.assertTrue(other.json["differs"])
                self.assertNotIn("proof", other.json)
                self.api("DELETE", "videos/" + vid)

    def test_resume_renamed(self):
        vid = self.partial()
        self.assertEqual(self.start("IMG_1.mp4", resume=vid, compare=True).json["received"], 4)
        self.assertEqual(self.send(vid, 4, b"aaaa", proof=self.prove(vid, b"AAAA").json["proof"]).status_code, 200)
        self.assertEqual((self.state(vid), self.disk(vid)), ((8, "queued"), b"AAAAaaaa"))

    def test_proof_is_bound(self):
        """A proof opens one upload at one offset only."""
        first, second = self.partial(), None
        self.db.execute("UPDATE videos SET filename='old.mp4' WHERE id=?", (first,))
        second = self.partial()
        self.assertNotEqual(first, second)
        good = self.prove(first, b"AAAA").json["proof"]
        self.untouched(second, self.send(second, 4, b"aaaa", proof=good))
        short = self.prove(first, b"AAAA", to=2).json["proof"]
        for wrong in (short, good[:-1] + ("0" if good[-1] != "0" else "1"), "", "x" * 40, "\u00e9"):
            self.untouched(first, self.send(first, 4, b"bbbb", proof=wrong))
        # the part that is already proved is not read again, the rest is
        self.assertEqual(self.prove(first, b"AAAA", at=2, proof=short).json["proof"], good)
        self.untouched(first, self.prove(first, b"AABB", at=2, proof=short))
        self.untouched(first, self.prove(first, b"AAAA", at=2, proof=good))
        self.untouched(first, self.prove(first, b"AAAA", at=2))
        self.assertEqual(self.send(first, 4, b"aa", proof=good).json["received"], 6)
        stale = self.send(first, 4, b"bb", proof=good)
        self.assertEqual((stale.status_code, stale.json["received"], self.disk(first)), (409, 6, b"AAAAaa"))
        self.assertEqual(self.send(first, 6, b"bb", proof=good).status_code, 409)
        self.assertEqual(self.disk(first), b"AAAAaa")

    def test_proof_wrong_request(self):
        vid = self.partial()
        ask = lambda **d: self.client.post(f"/api/videos/{vid}/proof", json=d, headers={"X-Panel": "1"})
        x = hashlib.sha256(b"AAAA").hexdigest()
        for d in ({}, dict(at=0, to=4), dict(at=0, to=4, sums=[]), dict(at=0, to=4, sums=[x, x]), dict(at=4, to=4, sums=[x]), dict(at=-4, to=4, sums=[x]),
                  dict(at="0", to=4, sums=[x]), dict(at=False, to=4, sums=[x]), dict(at=0, to=4, sums=x), dict(at=0, to=10**15, sums=[x] * 33)):
            self.assertEqual(ask(**d).status_code, 400, d)
        ahead = ask(at=0, to=8, sums=[x])
        self.assertEqual((ahead.status_code, ahead.json["received"]), (409, 4))
        self.untouched(vid, ask(at=0, to=4, sums=[None]))
        self.assertEqual(self.client.post(f"/api/videos/{vid}/proof", json=dict(at=0, to=4, sums=[x])).status_code, 403)
        self.assertEqual(app.app.test_client().post(f"/api/videos/{vid}/proof", json=dict(at=0, to=4, sums=[x]), headers={"X-Panel": "1"}).status_code, 401)

    def test_proof_covers_every_byte(self):
        """The samples cover 16 KB. One changed byte anywhere else is found too."""
        import base64
        old, size = os.urandom(2 * BLOCK + 5), 3 * BLOCK
        ask = lambda **d: self.client.post("/api/videos", json=dict(filename="G.mp4", size=size, compare=True, **d), headers={"X-Panel": "1"}).json
        vid = ask()["id"]
        self.assertEqual(self.send(vid, 0, old).json["received"], len(old))
        samples = ask(resume=vid)["samples"]
        for at in (samples[0][0] + 5000, BLOCK - 1, BLOCK, 2 * BLOCK + 2):
            new = bytearray(old)
            if at < len(old) - 2048:
                new[at] ^= 1
                self.assertTrue(all(new[a:a + 2048] == base64.b64decode(b) for a, b in samples), at)
            else:
                new[at] ^= 1
            got = self.prove(vid, bytes(new))
            self.assertEqual((got.status_code, got.json.get("differs")), (409, True), at)
        self.assertEqual(self.prove(vid, old).status_code, 200)

    def test_two_writers_at_one_offset(self):
        """While one chunk is being written, another file's chunk for the same place must not get over it."""
        import io
        from threading import Event, Thread
        vid, started, go, answers = self.start().json["id"], Event(), Event(), {}

        class Slow(io.BytesIO):
            def readinto(self, into):
                started.set()
                go.wait(10)
                return super().readinto(into)

        def put(name, stream):
            client = app.app.test_client()
            with client.session_transaction() as s:
                s["admin"] = "local-test-session"[-16:]
            answers[name] = client.put(f"/api/videos/{vid}/data?offset=0", content_length=4, headers={"X-Panel": "1"},
                                       environ_overrides={"wsgi.input": stream}).status_code
        slow = Thread(target=put, args=("slow", Slow(b"BBBB")))
        fast = Thread(target=put, args=("fast", io.BytesIO(b"AAAA")))
        slow.start()
        self.assertTrue(started.wait(10))
        fast.start()
        fast.join(1)
        go.set()
        slow.join(10)
        fast.join(10)
        self.assertEqual(sorted(answers.values()), [200, 409])
        self.assertEqual(self.disk(vid), b"BBBB" if answers["slow"] == 200 else b"AAAA")

    def test_truncated_file_is_not_queued(self):
        """The database says that everything arrived, the disk has less (power loss): the upload goes on from what is really there."""
        for left in (b"AAAA", b""):
            with self.subTest(left):
                vid = self.partial()
                self.db.execute("UPDATE videos SET received=8 WHERE id=?", (vid,))
                Path(c.source_path(vid)).write_bytes(left)
                c.init()
                self.assertEqual(self.state(vid), (len(left), "uploading"))
                self.assertEqual(self.start(resume=vid, compare=True).json["received"], len(left))
                proof = self.prove(vid, left).json["proof"] if left else None
                self.assertEqual(self.send(vid, len(left), b"AAAAaaaa"[len(left):], proof=proof).status_code, 200)
                self.assertEqual((self.state(vid), self.disk(vid)), ((8, "queued"), b"AAAAaaaa"))

    def test_lost_file_starts_again(self):
        vid = self.partial()
        self.db.execute("UPDATE videos SET received=8 WHERE id=?", (vid,))
        os.remove(c.source_path(vid))
        c.init()
        self.assertEqual(self.state(vid), (0, "uploading"))
        self.assertEqual(self.send(vid, 0, b"AAAAaaaa", proof=None).status_code, 200)
        self.assertEqual((self.state(vid), self.disk(vid)), ((8, "queued"), b"AAAAaaaa"))

    def test_short_file_gets_no_hole(self):
        vid = self.partial()
        Path(c.source_path(vid)).write_bytes(b"AA")
        got = self.send(vid, 4, b"aaaa")
        self.assertEqual((got.status_code, got.json["received"]), (409, 2))
        self.assertEqual((self.state(vid), self.disk(vid)), ((2, "uploading"), b"AA"))
        self.assertEqual(self.send(vid, 2, b"AAaaaa", proof=self.prove(vid, b"AA").json["proof"]).status_code, 200)
        self.assertEqual((self.state(vid), self.disk(vid)), ((8, "queued"), b"AAAAaaaa"))

    def test_restart_after_last_bytes(self):
        """Stopped between the disk and the database: the last chunk is sent again. Stopped in an old version after `received`: it is queued."""
        vid = self.partial()
        Path(c.source_path(vid)).write_bytes(b"AAAAaaaa")
        c.init()
        self.assertEqual(self.state(vid), (4, "uploading"))
        self.assertEqual(self.send(vid, 4, b"aaaa").status_code, 200)
        self.assertEqual((self.state(vid), self.disk(vid)), ((8, "queued"), b"AAAAaaaa"))
        self.db.execute("UPDATE videos SET status='uploading', queued=0 WHERE id=?", (vid,))
        c.init()
        self.assertEqual(self.state(vid), (8, "queued"))
        self.assertGreater(self.db.execute("SELECT queued FROM videos WHERE id=?", (vid,)).fetchone()[0], 0)

    def test_last_chunk_atomic(self):
        vid = self.partial()
        self.db.execute("""CREATE TRIGGER fail_queue BEFORE UPDATE OF status ON videos
                           WHEN NEW.status='queued' BEGIN SELECT RAISE(ABORT,'test fault'); END""")
        try:
            with patch.object(app.app, "log_exception"):
                result = self.send(vid, 4, b"aaaa")
        finally:
            self.db.execute("DROP TRIGGER fail_queue")
        self.assertGreaterEqual(result.status_code, 400)
        self.assertEqual(self.state(vid), (4, "uploading"), "Oxirgi bo‘lakni qaytarish imkonsiz")
        self.assertEqual(self.send(vid, 4, b"aaaa").status_code, 200)
        self.assertEqual(self.state(vid), (8, "queued"))

    def test_total_views_survive_cleanup(self):
        vid = self.partial()
        self.assertEqual(self.send(vid, 4, b"aaaa").status_code, 200)
        now = int(time.time())
        minute = {"bytes": 0, "peak": 0}
        stats.save(self.db, minute, {vid: [500, 1, 17]}, now - 401 * 86400)
        stats.save(self.db, minute, {vid: [500, 1, 3]}, now)
        self.assertEqual(self.client.get("/api/stats").json["views"][vid], 20,
                         "400 kunlik tozalash jami ko‘rishlarni kamaytirdi")

    def views(self):
        return self.client.get("/api/stats").json["views"]

    def old_views(self, key, days, views, size=5):
        self.db.execute("INSERT INTO stats_video(vid,t,bytes,viewers,views) VALUES(?,?,?,1,?)", (key, int(time.time()) // 3600 * 3600 - days * 86400, size, views))

    def past(self):
        return {r[0]: (r[1], r[2]) for r in self.db.execute("SELECT vid,bytes,views FROM stats_past")}

    def test_views_repeated_cleanup(self):
        """Cleaning again adds nothing twice, and what gets old later is added to what is already there."""
        vid, none = self.ready(), {"bytes": 0, "peak": 0}
        self.old_views(vid, 401, 17)
        self.old_views(vid, 500, 4)
        self.old_views(vid, 0, 3)
        for _ in range(3):
            stats.save(self.db, none, {}, time.time())
            self.assertEqual((self.views()[vid], self.past()), (24, {vid: (10, 21)}))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM stats_video").fetchone()[0], 1)
        self.old_views(vid, 402, 6)
        stats.save(self.db, none, {}, time.time())
        self.assertEqual((self.views()[vid], self.past()), (30, {vid: (15, 27)}))

    def test_views_boundary(self):
        """Exactly 400 days is still history, one hour more is archive; the sum does not depend on the side."""
        vid, now = self.ready(), int(time.time()) // 3600 * 3600
        for age, views in ((400 * 86400 - 3600, 100), (400 * 86400, 1), (400 * 86400 + 3600, 10)):
            self.db.execute("INSERT INTO stats_video(vid,t,bytes,viewers,views) VALUES(?,?,1,1,?)", (vid, now - age, views))
        stats.save(self.db, {"bytes": 0, "peak": 0}, {}, now)
        self.assertEqual((self.views()[vid], self.past()[vid][1]), (111, 10))

    def test_views_failed_cleanup(self):
        """The disk is full in the middle of the cleanup: nothing is lost or doubled, the views of this minute are written next time on the same connection."""
        from threading import Event
        vid, stop = self.ready(), Event()
        stop.set()                                        # one round of the service, then it stops
        self.old_views(vid, 401, 17)
        self.old_views(vid, 0, 2)
        col, now = stats.Collector(), int(time.time())
        for t in range(now - 40, now, 10):
            col.feed(f"{t} {vid} p1 ping 0 0 200", t)
        con = c.db()
        self.addCleanup(con.close)

        def round_():
            with patch.object(c, "db", lambda: con):
                stats.writer(col, stop)
        self.db.execute("CREATE TRIGGER full BEFORE DELETE ON stats_video BEGIN SELECT RAISE(ABORT,'disk is full'); END")
        round_()
        self.assertFalse(con.in_transaction)
        self.assertEqual((self.views()[vid], self.past()), (19, {}))
        self.db.execute("DROP TRIGGER full")
        round_()
        self.assertEqual((self.views()[vid], self.past()[vid][1]), (20, 17))
        round_()
        self.assertEqual((self.views()[vid], self.past()[vid][1]), (20, 17))

    def test_views_delete_and_replace(self):
        """A replaced file keeps the archived views, a deleted video leaves none behind, its neighbour and the series keep theirs."""
        import worker
        sid = self.series()
        one, two = self.ready("A.S01E01.mp4", series_id=sid), self.ready("A.S01E02.mp4", series_id=sid)
        self.db.execute("INSERT INTO channels(id,title,created) VALUES('kanal00001','K',1)")
        for key, views in ((one, 7), (two, 9), ("s:" + sid, 12), ("kanal00001", 5)):
            self.old_views(key, 401, views)
            self.old_views(key, 0, 1)
        stats.save(self.db, {"bytes": 0, "peak": 0}, {}, time.time())
        full = {one: 8, two: 10, "s:" + sid: 13, "kanal00001": 6}
        self.assertEqual(self.views(), full)
        self.assertEqual(len(self.past()), 4)
        new = self.start("new.mp4", replace=one).json["id"]
        self.assertEqual(self.send(new, 0, b"newvideo").status_code, 200)
        self.db.execute("UPDATE videos SET version=1,status='ready' WHERE id=?", (new,))
        for key in (one, new):
            (Path(c.HLS) / key).mkdir(exist_ok=True)
        worker.swap(self.db)
        self.assertEqual(Path(c.source_path(one)).read_bytes(), b"newvideo")
        self.assertEqual(self.views(), full)
        self.api("DELETE", "videos/" + one)
        del full[one]
        self.assertEqual(self.views(), full)
        self.assertNotIn(one, self.past())
        self.api("DELETE", "channels/kanal00001")
        self.api("DELETE", "series/" + sid)
        self.assertEqual((self.views(), set(self.past())), ({two: 10}, {two}))


    def api(self, method, path, expected=200, **fields):
        res = self.client.open("/api/" + path, method=method, json=fields, headers={"X-Panel": "1"})
        self.assertEqual(res.status_code, expected, res.get_data(as_text=True)[:240])
        return res.json

    def series(self):
        return self.api("POST", "series", title="Tog‘lar")["id"]

    def episodes(self, sid):
        return [tuple(r) for r in self.db.execute(
            "SELECT season, episode, video_id FROM episodes WHERE series_id=? ORDER BY season, episode", (sid,))]

    def ready(self, name="film.mp4", **fields):
        vid = self.start(name, **fields).json["id"]
        self.assertEqual(self.send(vid, 0, b"oldvideo").status_code, 200)
        self.db.execute("UPDATE videos SET version=1,status='ready' WHERE id=?", (vid,))
        return vid

    def test_offset_and_duplicate_chunk(self):
        v = self.partial()
        for offset in (0, 5):
            r = self.send(v, offset, b"xxx")
            self.assertEqual((r.status_code, r.json["received"]), (409, 4))
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"AAAA")

    def test_excess_chunk(self):
        v = self.partial()
        self.assertEqual(self.send(v, 4, b"extra").status_code, 400)
        self.assertEqual(self.state(v), (4, "uploading"))

    def test_final_retry(self):
        v = self.partial()
        for _ in range(2):
            self.assertEqual(self.send(v, 4, b"aaaa").json["received"], 8)
        self.assertEqual(self.state(v), (8, "queued"))
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"AAAAaaaa")

    def test_finished_upload_is_not_confirmed_to_another_file(self):
        """AAAAaaaa is in the queue. The device that has AAAAbbbb must not hear that its file has arrived."""
        v = self.partial()
        half = self.proofs[v]
        self.assertEqual(self.send(v, 4, b"aaaa").status_code, 200)
        late = self.send(v, 4, b"bbbb", proof=half)
        self.assertEqual((late.status_code, late.json["received"]), (409, 8))
        differs = self.prove(v, b"AAAAbbbb", at=4, proof=half)
        self.assertEqual((differs.status_code, differs.json["differs"]), (409, True))
        self.assertEqual(self.prove(v, b"AAAAaaaa", at=4, proof=half).status_code, 200)
        self.assertEqual((self.state(v), self.disk(v)), ((8, "queued"), b"AAAAaaaa"))
        os.remove(c.source_path(v))                       # processed, the original is deleted
        self.assertEqual(self.prove(v, b"AAAAaaaa", at=4, proof=half).status_code, 200)
        self.assertEqual(self.prove(v, b"AAAAaaaa").status_code, 404)

    def test_parallel_distinct_uploads(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        pair = [self.start(name).json["id"] for name in ("first.mp4", "second.mp4")]
        gate = Barrier(2, timeout=10)

        def upload(item):
            v, data = item
            client = app.app.test_client()
            with client.session_transaction() as s:
                s["admin"] = "local-test-session"[-16:]
            for offset in (0, 4):
                gate.wait()
                r = client.put(f"/api/videos/{v}/data?offset={offset}", data=data, content_type="application/octet-stream",
                               headers={"X-Panel": "1", **({"X-Proof": r.json["proof"]} if offset else {})})
                self.assertEqual(r.status_code, 200)
            return Path(c.source_path(v)).read_bytes()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(upload, zip(pair, (b"abcd", b"1234")))),
                             [b"abcdabcd", b"12341234"])

    def test_series_auto_numbering(self):
        s = self.series()
        first = self.ready("Tasma.S02E05.mp4", series_id=s)
        second = self.ready("next.mp4", series_id=s)
        self.assertEqual(self.episodes(s), [(2, 5, first), (2, 6, second)])

    def test_series_duplicate_on_import(self):
        s = self.series()
        self.ready("A.S01E01.mp4", series_id=s)
        self.ready("B.S01E01.mp4", series_id=s)
        slots = [(season, number) for season, number, _ in self.episodes(s)]
        self.assertEqual(len(slots), len(set(slots)), slots)

    def test_series_rejected_patch(self):
        s = self.series()
        v = self.ready(series_id=s)
        self.api("PATCH", "series/" + s, 400, title="Changed",
                 episodes=[dict(season=1, episode=1, video_id="missing")])
        self.assertEqual(self.episodes(s), [(1, 1, v)])
        self.assertEqual(self.db.execute("SELECT title FROM series WHERE id=?", (s,)).fetchone()[0], "Tog‘lar")

    def test_video_rejected_patch(self):
        v = self.ready()
        def title():
            return self.db.execute("SELECT title FROM videos WHERE id=?", (v,)).fetchone()[0]
        before = title()
        self.api("PATCH", "videos/" + v, 400, title="Changed", qualities=[123])
        self.assertEqual(title(), before)

    def test_series_delete_preserves_video(self):
        s = self.series()
        v = self.ready(series_id=s)
        self.api("DELETE", "series/" + s)
        self.assertEqual(self.episodes(s), [])
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"oldvideo")

    def test_delete_video_cleanup(self):
        s = self.series()
        v = self.ready(series_id=s)
        stats.save(self.db, {"bytes": 7, "peak": 1}, {v: [7, 1, 1]}, int(time.time()))
        self.api("DELETE", "videos/" + v)
        self.assertFalse(Path(c.source_path(v)).exists())
        self.assertEqual(self.episodes(s), [])
        self.assertNotIn(v, self.client.get("/api/stats").json["views"])

    def test_cancel_replacement(self):
        v = self.ready()
        new = self.start("new.mp4", replace=v).json["id"]
        self.api("POST", "videos/" + v + "/retry", 400)
        self.api("DELETE", "videos/" + new)
        self.assertEqual(self.state(v), (8, "ready"))
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"oldvideo")

    def test_swap_preserves_identity(self):
        import worker
        s = self.series()
        v = self.ready("A.S01E02.mp4", series_id=s)
        self.api("PATCH", "videos/" + v, title="Original")
        stats.save(self.db, {"bytes": 7, "peak": 1}, {v: [7, 1, 9]}, int(time.time()))
        new = self.start("new.mp4", replace=v).json["id"]
        self.assertEqual(self.send(new, 0, b"newvideo").status_code, 200)
        self.db.execute("UPDATE videos SET version=1,status='ready' WHERE id=?", (new,))
        for key in (v, new):
            (Path(c.HLS) / key).mkdir()
        (Path(c.HLS) / v / "cover.jpg").write_bytes(b"poster")
        worker.swap(self.db)
        worker.swap(self.db)
        self.assertEqual(self.episodes(s), [(1, 2, v)])
        self.assertEqual((Path(c.HLS) / v / "cover.jpg").read_bytes(), b"poster")
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"newvideo")
        self.assertEqual(self.client.get("/api/stats").json["views"][v], 9)
        self.assertEqual(tuple(self.db.execute("SELECT id,title,version FROM videos").fetchone()),
                         (v, "Original", 2))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM videos").fetchone()[0], 1)

    def test_view_count_and_bye(self):
        col = stats.Collector()
        col.series = {"a": ["s:x"], "b": ["s:x"]}
        for t in (1000, 1010, 1020, 1030):
            col.feed(f"{t} a p1 ping 0 0 200", t)
        col.feed("1030 b p1 ping 0 0 200", 1030)
        self.assertEqual(col.live(1030)["videos"]["s:x"][0], 1)
        for v in ("a", "b"):
            col.feed(f"1031 {v} p1 bye 0 0 200", 1031)
        self.assertEqual(col.live(1032)["viewers"], 0)
        _, hour = col.take(1032)
        self.assertEqual((hour["a"][2], hour["s:x"][2]), (1, 1))

    def test_node_merge_ignores_stale(self):
        import cluster
        import json
        live = dict(viewers=2, bps=100, videos={"v": [2, 100]})
        nodes = [dict(id=str(t), seen=t, info='{"https": true}', live=json.dumps(live))
                 for t in (1, 9999)]
        result = cluster.merge(dict(viewers=1, bps=80, videos={}), nodes, {"v": ["s:x"]}, 10000)
        self.assertEqual((result["viewers"], result["bps"]), (3, 180))
        self.assertEqual(result["videos"]["s:x"], [2, 100])

    def test_history_aggregation(self):
        now = 1800000000
        for t, size, peak in [(now-240, 600, 3), (now-180, 1200, 2)]:
            stats.save(self.db, {"bytes": size, "peak": peak}, {}, t)
        with patch.object(time, "time", return_value=now):
            for name, step in [("1h", 60), ("24h", 900), ("7d", 7200), ("30d", 21600)]:
                data = self.client.get("/api/stats/history?range=" + name).json
                self.assertEqual(data["step"], step)
                self.assertEqual(sum(p[3] for p in data["points"]), 1800)
                self.assertEqual(max(p[2] for p in data["points"]), 3)

    def test_peak_does_not_depend_on_the_period(self):
        """The busiest minute used to be lost in the average: the longer the period, the lower the peak."""
        day = 1800000000 // 86400 * 86400
        for table in ("stats_total", "stats_video"):
            self.db.execute("DELETE FROM " + table)
        self.db.executemany("INSERT INTO stats_video(vid,t,bytes,viewers,views) VALUES('birvideo',?,?,?,1)", [(day - 43200 + i * 3600, (90 if i == 7 else 10) * 450_000_000, 5) for i in range(12)])
        self.db.executemany("INSERT INTO stats_total(t,bytes,viewers) VALUES(?,?,?)",
                            [(day - 43200 + i * 60, (240 if i == 700 else 40) * 7_500_000, 200 if i == 700 else 20) for i in range(720)])
        with patch.object(time, "time", return_value=day + 30):
            for name in ("1h", "24h", "7d", "30d"):
                points = self.client.get("/api/stats/history?range=" + name).json["points"]
                self.assertEqual((max(p[1] for p in points), max(p[2] for p in points)), (240_000_000, 200), name)
                if name != "1h":
                    self.assertEqual(max(p[1] for p in self.client.get("/api/stats/history?id=birvideo&range=" + name).json["points"]), 90_000_000, name)

    def test_unfinished_interval(self):
        """Steady 40 Mbit/s: the last point used to fall to 32, because the minute not saved yet was counted as time without traffic."""
        day = 1800000000 // 86400 * 86400
        for table in ("stats_total", "stats_video"):
            self.db.execute("DELETE FROM " + table)
        self.db.execute("INSERT OR IGNORE INTO videos(id,title,filename,status,created) VALUES('sekinvideo','x','x.mp4','ready',1)")
        for now in range(day + 60, day + 1000, 7):
            while (self.db.execute("SELECT MAX(t) FROM stats_total").fetchone()[0] or day - 60) + 60 < now // 60 * 60:
                t = (self.db.execute("SELECT MAX(t) FROM stats_total").fetchone()[0] or day - 60) + 60
                stats.save(self.db, {"bytes": 300_000_000, "peak": 12}, {"sekinvideo": [300_000_000, 12, 0]}, t)
            with patch.object(time, "time", return_value=now):
                for url in ("?range=24h", "?range=7d", "?range=24h&id=sekinvideo"):
                    points = [p for p in self.client.get("/api/stats/history" + url).json["points"] if p[3]]
                    self.assertEqual({p[1] for p in points} - {40_000_000}, set(), (url, now - day, points))

    def test_subtitle_timing(self):
        import subs
        cue = "00:00:01,000 --> 00:00:03,000\r\nO‘zbekcha"
        parsed = subs.parse("1\r\n" + cue + "\r\n\r\n2\r\n" + cue)
        self.assertEqual(len(parsed), 1)
        shifted = subs.dump(parsed, -2)
        self.assertIn("00:00:00.000 --> 00:00:01.000", shifted)
        self.assertIn("O‘zbekcha", shifted)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_media_pipeline(self):
        import subprocess
        import worker
        src = self.root / "clip.mp4"
        out = self.root / "encoded"
        def ff(*args):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", *args],
                           timeout=90, check=True)
        ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=24", "-f", "lavfi", "-i",
           "sine=frequency=500", "-t", "8", "-c:v", "libx264", "-threads", "2",
           "-preset", "ultrafast", "-c:a", "aac", str(src))
        worker.convert(str(src), str(out), dict(c.get_settings(self.db), qualities=[480, 360]))
        master = (out / "master.m3u8").read_text()
        for height in (720, 480, 360):
            self.assertIn(f"v{height}/index.m3u8", master)
        self.assertIn("a0/index.m3u8", master)
        for playlist in sorted(out.rglob("*.m3u8")):
            ff("-i", str(playlist), "-f", "null", "-")


    # Subtitles and episodes
    srt = "1\n00:00:01,000 --> 00:00:03,000\nSalom, dunyo!\n".encode()

    def row(self, vid):
        return self.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()

    def subtitle(self, key, name="uz.srt", data=srt, series=False, expected=200):
        group = "series" if series else "videos"
        r = self.client.post(f"/api/{group}/{key}/subs", query_string={"name": name},
                             data=data, content_type="application/octet-stream", headers={"X-Panel": "1"})
        self.assertEqual(r.status_code, expected, r.get_data(as_text=True)[:180])
        return r.json

    def test_sub_formats(self):
        v = self.ready()
        for name, raw in [("uz.srt", self.srt), ("uz.vtt", b"WEBVTT\n\n00:01.000 --> 00:03.000\nHi\n"),
                          ("uz.ass", b"[Events]\nFormat: Start, End, Text\nDialogue: 0:00:01.00,0:00:03.00,Hi")]:
            with self.subTest(name=name):
                added = self.subtitle(v, name, raw)
                self.assertEqual(added["count"], 1)
                n = added["subs"][-1]["n"]
                self.assertTrue(Path(c.meta_path(v, f"{n}.vtt")).read_text().startswith("WEBVTT"))
        names = [s["name"] for s in json.loads(self.row(v)["subs"])]
        self.assertEqual(len(set(names)), 3)

    def test_sub_edit_play_delete(self):
        v = self.ready()
        item = self.subtitle(v)["subs"][0]
        n = item["n"]
        item.update(name="O‘zbek", default=True, shift=1.5)
        edited = self.api("PATCH", "videos/" + v, subs=[item])["subs"][0]
        self.assertEqual((edited["name"], edited["default"]), ("O‘zbek", True))
        result = self.client.get(f"/play/subs/{v}/{n}.vtt",
                                 query_string={"t": c.page_token("t", f"{v}/{n}")})
        self.assertEqual(result.status_code, 200)
        self.assertIn(b"00:00:02.500 --> 00:00:04.500", result.data)
        self.api("DELETE", f"videos/{v}/subs/{n}")
        self.assertFalse(Path(c.meta_path(v, f"{n}.vtt")).exists())
        self.assertEqual(json.loads(self.row(v)["subs"]), [])

    def test_sub_order_default(self):
        v = self.ready()
        self.subtitle(v)
        a, b = self.subtitle(v)["subs"]
        edited = self.api("PATCH", "videos/" + v, subs=[
            dict(b, default=True), dict(a, hidden=True, default=True)])["subs"]
        self.assertEqual([(s["n"], s["default"]) for s in edited], [(b["n"], True), (a["n"], False)])

    def test_sub_reject_invalid_edit(self):
        v = self.ready()
        self.subtitle(v)
        a, b = self.subtitle(v)["subs"]
        before = self.row(v)["subs"]
        for items in ([a], [a, a], [a, dict(b, name=a["name"])], [a, dict(b, shift=3601)]):
            with self.subTest(items=items):
                self.api("PATCH", "videos/" + v, 400, subs=items)
                self.assertEqual(self.row(v)["subs"], before)

    def test_sub_rejected_combined_edit(self):
        v = self.ready()
        a = self.subtitle(v)["subs"][0]
        before = self.row(v)["subs"]
        self.api("PATCH", "videos/" + v, 400, subs=[dict(a, name="Changed")], intro=[10, 9])
        self.assertEqual(self.row(v)["subs"], before)

    def test_sub_limits(self):
        v = self.ready()
        for raw in (b"", b"not subtitles", self.srt + b" " * app.subs.LIMIT):
            self.subtitle(v, data=raw, expected=400)
        self.subtitle(self.partial(), expected=400)
        self.assertEqual(json.loads(self.row(v)["subs"]), [])

    def test_sub_series_match(self):
        s = self.series()
        a, b = [self.ready(f"S0{i}E01.mp4", series_id=s) for i in (1, 2)]
        self.subtitle(s, "01.srt", series=True, expected=400)
        self.subtitle(s, "S02E01.srt", series=True)
        self.assertEqual([len(json.loads(self.row(v)["subs"])) for v in (a, b)], [0, 1])

    # Batch operations
    def test_bulk_episodes(self):
        ids = [self.ready(f"S01E{i:02}.mp4") for i in range(1, 26)]
        for _ in range(2):
            s = self.series()
            self.api("POST", f"series/{s}/add", videos=ids + ids[:3])
            self.assertEqual(self.episodes(s), [(1, i, v) for i, v in enumerate(ids, 1)])

    def test_bulk_mixed_seasons(self):
        s = self.series()
        vids = [self.ready(name) for name in ("untitled.mp4", "a.S01E01.mp4", "b.S01E01.mp4", "S02E03.mp4")]
        self.api("POST", f"series/{s}/add", videos=vids)
        rows = self.episodes(s)
        self.assertEqual({r[2] for r in rows}, set(vids))
        self.assertEqual(len({r[:2] for r in rows}), 4)
        self.assertIn((1, 1, vids[1]), rows)
        self.assertIn((2, 3, vids[3]), rows)

    def test_bulk_import(self):
        s = self.series()
        names = [f"clip.S02E{i:02}.mp4" for i in range(1, 21)]
        for name in names + [".partial"]:
            (Path(c.IMPORT) / name).write_bytes(name.encode())
        (Path(c.IMPORT) / "empty").touch()
        result = self.api("POST", "import", names=names + ["empty", ".partial", "absent"], series_id=s)
        self.assertEqual(result["added"], len(names))
        self.assertEqual(len(self.episodes(s)), len(names))
        for season, ep, v in self.episodes(s):
            self.assertEqual((season, self.row(v)["status"]), (2, "queued"))
            self.assertEqual(Path(c.source_path(v)).read_text(), names[ep-1])

    def test_bulk_import_duplicate(self):
        (Path(c.IMPORT) / "one.mp4").write_bytes(b"data")
        result = self.client.post("/api/import", json={"names": ["one.mp4", "one.mp4"]},
                                  headers={"X-Panel": "1"})
        self.assertIn(result.status_code, (200, 400, 409))
        self.assertEqual(self.db.execute("SELECT count(*) FROM videos").fetchone()[0],
                         1 if result.status_code == 200 else 0, result.get_data(as_text=True)[:180])

    def test_bulk_series_rollback(self):
        s = self.series()
        for i in range(1, 11):
            self.ready(f"S02E{i:02}.mp4", series_id=s)
        before = self.episodes(s)
        edits = [dict(season=3, episode=n, video_id=v) for _, n, v in before]
        edits[-1]["video_id"] = "absent"
        self.api("PATCH", "series/" + s, 400, episodes=edits)
        self.assertEqual(self.episodes(s), before)

    def test_bulk_urls(self):
        s = self.series()
        urls = [f"https://example.org/S02E{i:03}.mp4" for i in range(1, 101)]
        self.api("POST", "videos/fetch", 400, urls="\n".join(urls + ["https://example.org/extra"]))
        self.assertEqual(self.db.execute("SELECT count(*) FROM videos").fetchone()[0], 0)
        added = self.api("POST", "videos/fetch", urls="\n".join(urls + urls[:2]), series_id=s)
        self.assertEqual(added["added"], 100)
        self.assertEqual([(s, e) for s, e, _ in self.episodes(s)], [(2, i) for i in range(1, 101)])

    # Replace only the HTTP transport. No requests leave the test process.
    url = "https://example.org/clip.mp4"

    def remote(self, **kw):
        self.api("POST", "videos/fetch", urls=self.url, **kw)
        return self.db.execute("SELECT id FROM videos WHERE url=?", (self.url,)).fetchone()[0]

    def reply(self, status, data=b"", **headers):
        from contextlib import nullcontext
        from io import BytesIO
        stream = BytesIO(data)
        stream.status = status
        stream.headers = {"Content-Type": "video/mp4", "Content-Length": str(len(data)), **headers}
        return stream, nullcontext(), self.url

    def test_url_short_then_range(self):
        v = self.remote()
        responses = [self.reply(200, b"abcd", **{"Content-Length": "8"}),
                     self.reply(206, b"efgh", **{"Content-Range": "bytes 4-7/8"})]
        with patch.object(app.links, "visit", side_effect=responses) as visit, patch.object(time, "sleep"):
            app.links.download(self.db, v)
        self.assertEqual([call.args[1] for call in visit.call_args_list], [0, 4])
        self.assertEqual(self.state(v), (8, "queued"))
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"abcdefgh")

    def test_url_range_ignored(self):
        v = self.remote()
        Path(c.source_path(v)).write_bytes(b"abcd")
        self.db.execute("UPDATE videos SET received=4,size=8 WHERE id=?", (v,))
        with patch.object(app.links, "visit", return_value=self.reply(200, b"12345678")):
            app.links.attempt(self.db, self.row(v))
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"12345678")

    def test_url_wrong_range(self):
        v = self.remote()
        Path(c.source_path(v)).write_bytes(b"abcd")
        self.db.execute("UPDATE videos SET received=4,size=8 WHERE id=?", (v,))
        response = self.reply(206, b"abcd", **{"Content-Range": "bytes 0-3/8"})
        with patch.object(app.links, "visit", return_value=response):
            try:
                app.links.attempt(self.db, self.row(v))
            except (OSError, app.links.Refused):
                pass
        self.assertNotEqual(self.row(v)["status"], "queued", Path(c.source_path(v)).read_bytes())

    def test_url_changed_length(self):
        v = self.remote()
        Path(c.source_path(v)).write_bytes(b"abcd")
        self.db.execute("UPDATE videos SET received=4,size=8 WHERE id=?", (v,))
        responses = [self.reply(206, b"56789", **{"Content-Range": "bytes 4-8/9"}),
                     self.reply(200, b"123456789")]
        with patch.object(app.links, "visit", side_effect=responses) as visit, patch.object(time, "sleep"):
            app.links.download(self.db, v)
        self.assertEqual([call.args[1] for call in visit.call_args_list], [4, 0])
        self.assertEqual(Path(c.source_path(v)).read_bytes(), b"123456789")

    def test_url_provider_links(self):
        url = app.links.direct("https://drive.google.com/file/d/sampleFile123/view")
        self.assertIn("id=sampleFile123", url)
        url = app.links.direct("https://www.dropbox.com/s/sample/film.mp4?dl=0")
        self.assertTrue(url.endswith("dl=1"))
        self.assertNotIn("dl=0", url)

    def test_url_transient_error(self):
        v = self.remote()
        with patch.object(app.links, "visit", side_effect=[self.reply(503), self.reply(200, b"film")]), \
                patch.object(time, "sleep"):
            app.links.download(self.db, v)
        self.assertEqual(self.state(v), (4, "queued"))

    def test_url_wrong_content(self):
        v = self.remote()
        for raw in (b"<html>page", b"#EXTM3U\n", b""):
            with self.subTest(raw=raw), patch.object(app.links, "visit", return_value=self.reply(200, raw)):
                with self.assertRaises(app.links.Refused):
                    app.links.attempt(self.db, self.row(v))
                self.assertNotEqual(self.row(v)["status"], "queued")

    def test_url_invalid_batch(self):
        for bad in ("not-a-link", "https://example.org/x.torrent", self.url + "x" * 4001):
            self.api("POST", "videos/fetch", 400, urls=self.url + "\n" + bad)
        self.assertEqual(self.db.execute("SELECT count(*) FROM videos").fetchone()[0], 0)

    def test_swap_conversion_failure(self):
        import worker
        old = self.ready()
        new = self.start("new.mp4", replace=old).json["id"]
        self.send(new, 0, b"newvideo")
        self.db.execute("UPDATE videos SET status='processing' WHERE id=?", (new,))
        with patch.object(worker, "convert", side_effect=worker.Bad("test conversion error")):
            worker.process(self.db, self.row(new))
        worker.swap(self.db)
        self.assertEqual(self.row(new)["status"], "error")
        self.assertEqual(self.row(new)["error"], "test conversion error")
        self.assertEqual(self.state(old), (8, "ready"))
        self.assertEqual(Path(c.source_path(old)).read_bytes(), b"oldvideo")
        self.api("POST", f"videos/{new}/retry")
        self.assertEqual(self.state(new), (8, "queued"))

    def test_swap_rejected_batch(self):
        old = self.ready()
        self.api("POST", "videos/fetch", 400, replace=old, urls=self.url + " " + self.url + "?v=2")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM videos").fetchone()[0], 1)
        self.assertEqual(self.state(old), (8, "ready"))

    def test_swap_missing_remote(self):
        old = self.ready()
        new = self.remote(replace=old)
        with patch.object(app.links, "visit", return_value=self.reply(404)):
            with self.assertRaises(app.links.Refused):
                app.links.attempt(self.db, self.row(new))
        self.api("DELETE", "videos/" + new)
        self.assertEqual(self.state(old), (8, "ready"))
        self.assertEqual(Path(c.source_path(old)).read_bytes(), b"oldvideo")

    def test_swap_publish_failure(self):
        import worker
        old = self.ready()
        new = self.start("new.mp4", replace=old).json["id"]
        self.send(new, 0, b"newvideo")
        self.db.execute("UPDATE videos SET version=1,status='ready' WHERE id=?", (new,))
        for v in (old, new):
            folder = Path(c.HLS) / v
            folder.mkdir()
            (folder / "master.m3u8").write_text(v)
        with patch.object(worker.os, "rename", side_effect=OSError("test rename failure")):
            try:
                worker.swap(self.db)
            except OSError:
                pass
        self.assertEqual(self.row(old)["version"], 1)
        master = Path(c.HLS) / old / "master.m3u8"
        self.assertEqual((master.read_text() if master.exists() else None,
                          Path(c.source_path(old)).read_bytes()), (old, b"oldvideo"))

    def test_long_titles(self):
        title = "O‘zbekcha" * 500
        s = self.api("POST", "series", title=title)["id"]
        v = self.ready(title + ".mp4")
        self.api("PATCH", "videos/" + v, title=title)
        self.assertEqual(self.row(v)["title"], title[:200])
        self.assertEqual(len(self.row(v)["filename"]), 300)
        self.assertEqual(self.db.execute("SELECT title FROM series WHERE id=?", (s,)).fetchone()[0], title[:200])

    def test_bad_metadata(self):
        self.api("POST", "series", 400, title="    ")
        for size in (0, -1, "invalid", None):
            self.api("POST", "videos", 400, filename="test.mp4", size=size)
        self.api("POST", "videos", 400, filename="", size=1)
        s = self.series()
        v = self.ready()
        for season, episode in ((1000, 1), (1, 10000), (1, -1), ("abc", 1)):
            self.api("PATCH", "series/" + s, 400, episodes=[dict(season=season, episode=episode, video_id=v)])
        self.assertEqual(self.episodes(s), [])

    def test_episode_upper_boundary(self):
        s = self.series()
        self.ready("S01E9999.mp4", series_id=s)
        self.ready("next.mp4", series_id=s)
        rows = self.episodes(s)
        self.assertTrue(all(0 <= ep <= 9999 for _, ep, _ in rows), rows)

    # Isolated login and session lifecycle, using generated test-only credentials.
    def account(self):
        import secrets
        self.password = secrets.token_urlsafe(18)
        c.set_setting(self.db, "password", app.generate_password_hash(self.password, method="pbkdf2:sha256"))
        self.client = app.app.test_client()

    def login(self, client):
        self.assertEqual(client.post("/login", data={"password": self.password}).status_code, 302)
        self.assertEqual(client.get("/api/stats").status_code, 200)

    def test_account_login_logout(self):
        self.account()
        self.assertEqual(self.client.get("/api/stats").status_code, 401)
        self.login(self.client)
        self.assertEqual(self.client.post("/logout", headers={"X-Panel": "1"}).status_code, 200)
        self.assertEqual(self.client.get("/api/stats").status_code, 401)

    def test_account_minimum_length(self):
        import secrets
        self.account()
        self.login(self.client)
        new = secrets.token_hex(5)
        self.api("POST", "password", old=self.password, new=new)
        self.password = new
        self.login(app.app.test_client())

    def test_account_invalid_login(self):
        self.account()
        self.assertEqual(self.client.post("/login", data={"password": "incorrect"}).status_code, 403)
        self.assertEqual(self.client.get("/api/stats").status_code, 401)

    def test_account_change_and_sessions(self):
        import secrets
        self.account()
        second = app.app.test_client()
        self.login(self.client)
        self.login(second)
        new = secrets.token_urlsafe(18)
        self.api("POST", "password", old=self.password, new=new)
        self.assertEqual(second.get("/api/stats").status_code, 401)
        self.assertEqual(self.client.get("/api/stats").status_code, 200)
        self.password = new
        self.login(app.app.test_client())

    def test_account_rejected_change(self):
        self.account()
        self.login(self.client)
        before = c.get_settings(self.db)["password"]
        self.api("POST", "password", 400, old="incorrect", new="temporary-test")
        self.api("POST", "password", 400, old=self.password, new="123456789")
        self.assertEqual(c.get_settings(self.db)["password"], before)
        self.login(app.app.test_client())


if __name__ == "__main__":
    # app.py initializes storage at import time, before setUp runs.
    with tempfile.TemporaryDirectory() as root:
        for key in ("DATA", "RUN", "RUN_STATS"):
            os.environ["TASMA_" + key] = str(Path(root) / key)
        import app
        import common as c
        import stats
        unittest.main(verbosity=2)

