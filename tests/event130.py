"""Run directly with Flask. All viewers use the local test client."""
import runpy
import time
import unittest
from pathlib import Path

fixture = runpy.run_path(str(Path(__file__).with_name("talk.py")))
H = fixture["H"]
talk = fixture["app"].talk


class Event(fixture["Talk"]):
    def start(self):
        self.cid = self.channel(on=True)
        self.v = self.viewer()
        _, self.t = self.page(self.v, self.cid)
        self.path = "/api/channels/" + self.cid

    def admin(self, **data):
        return self.client.post(self.path + "/talk", json=data, headers=H)

    def post(self, **data):
        return self.do(self.v, self.cid, self.t, **data)

    def read(self, who="tomoshabin01", since=0):
        return self.feed(self.v, self.cid, self.t, who=who, since=since)

    def test_video_domain(self):
        self.start()
        path = "/e/"+self.cid
        for ref, code in [("https://sayt.test/",200),("https://other.test/",403)]:
            r = self.v.get(path,base_url="https://video.test",headers={
                "Referer":ref,"Sec-Fetch-Dest":"iframe"})
            self.assertEqual(r.status_code,code)

    def test_form_types(self):
        self.start()
        for field, val in [("at", -1), ("at", True), ("at", []), ("chat", "false"), ("about", {})]:
            with self.subTest(field=field, value=val):
                r = self.client.patch(self.path, json={"event": {field: val}}, headers=H)
                self.assertEqual(r.status_code, 400)

    def test_twenty(self):
        self.start()
        for i in range(21):
            r = self.post(w=f"viewer{i:05d}", do="ask" if i%2 else "chat", name="A", text="Hi")
            self.assertEqual(r.status_code, 200 if i < 20 else 429)

    def test_hide_for_author(self):
        self.start()
        self.assertEqual(self.post(do="chat", name="A", text="Hi").status_code, 200)
        f = self.read()
        mid = f["items"][0]["id"]
        self.assertEqual(self.admin(do="mark", id=mid, state="hidden").status_code, 200)
        for who in ["otherperson1", "tomoshabin01"]:
            with self.subTest(who=who):
                self.assertEqual(self.read(who, f["rev"])["items"], [{"id": mid, "gone": True}])

    def test_clear_many(self):
        self.start()
        viewer = "otherperson1"
        ev = talk.clean({"on": True})
        with self.db:
            for i in range(1001):
                talk.say(self.db, self.cid, ev, "chat", "writer000001", "A", str(i),
                         "192.0.2.1", now=100000+i*4)
        def pages(rev):
            ids = set()
            for _ in range(6):
                f = self.read(viewer, rev)
                ids.update(m["id"] for m in f["items"] if bool(m.get("gone")) == clear)
                rev = f["rev"]
                if not f["more"]:
                    return ids, rev
            self.fail("pagination did not finish")
        clear = False
        start = time.monotonic()
        ids, rev = pages(0)
        print("1001 feed ms", round((time.monotonic()-start)*1000), flush=True)
        self.assertEqual(len(ids), 1001)
        self.assertEqual(self.admin(do="clear").status_code, 200)
        clear = True
        removed, _ = pages(rev)
        self.assertEqual(len(ids-removed), 0)

    def test_poll_cleanup(self):
        self.start()
        for count in [1, 9, 2, 8]:
            r = self.admin(do="poll", question="Q", options=list("ABCDEFGHI"[:count]))
            self.assertEqual(r.status_code, 200 if count in (2,8) else 400)
        pid = self.read()["polls"][-1]["id"]
        self.assertEqual(self.post(do="vote", id=pid, choice=7).status_code, 200)
        self.assertEqual(self.post(do="ask", name="A", text="Q").status_code, 200)
        mid = self.read()["items"][0]["id"]
        self.post(do="like", w="otherperson1", id=mid)
        self.post(do="hand", name="A", up=True)
        self.admin(do="ban", id=mid)
        self.assertEqual(self.client.delete(self.path, headers=H).status_code, 200)
        for table in ("talk", "talk_likes", "votes", "hands", "banned", "polls"):
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0], 0, table)


if __name__ == "__main__":
    suite = unittest.TestSuite(Event(n) for n in dir(Event) if n.startswith("test_") and
        any(n in cls.__dict__ for cls in Event.__mro__[:2]))
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
