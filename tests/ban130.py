"""Local webinar moderation checks at the feed page boundary."""
import unittest

import event130


class Ban(event130.fixture["Talk"]):
    def check_ban(self, count):
        cid = self.channel(on=True)
        client = self.viewer()
        _, token = self.page(client, cid)
        author = "writer000001"
        viewer = "otherperson1"
        talk = event130.talk
        settings = talk.clean({"on": True})
        with self.db:
            for i in range(count):
                talk.say(self.db, cid, settings, "chat", author, "A", str(i),
                         "192.0.2.1", now=100000 + i * 4)

        def pages(who, rev):
            items = []
            for _ in range(4):
                page = self.feed(client, cid, token, who=who, since=rev)
                items.extend(page["items"])
                rev = page["rev"]
                if not page["more"]:
                    return items, rev
            self.fail("Feed did not finish")

        before, rev = pages(viewer, 0)
        ids = {m["id"] for m in before if "text" in m}
        self.assertEqual(len(ids), count)
        result = self.client.post("/api/channels/%s/talk" % cid, headers=event130.H,
                                  json={"do": "ban", "id": before[-1]["id"]})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["banned"], 1)
        for who, since in [(viewer, rev), (author, 0)]:
            with self.subTest(who=who):
                updates, _ = pages(who, since)
                if who == viewer:
                    seen = {m["id"] for m in updates if m.get("gone")}
                else:
                    seen = {m["id"] for m in updates if "text" in m}
                self.assertEqual(ids, seen)

    def test_full_page(self):
        self.check_ban(300)

    def test_next_page(self):
        self.check_ban(301)


if __name__ == "__main__":
    unittest.main(defaultTest=["Ban.test_full_page", "Ban.test_next_page"])
