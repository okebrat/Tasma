"""Panel opt-in and visible webinar identity on three independent browser engines."""
import json
from pathlib import Path
import time
import unittest

import web130
from web130 import H, talk, w


class Webinar(web130.Browser):
    def setUp(self):
        super().setUp()
        w.c.set_setting(self.db, "lang", "en")
        w.c.set_setting(self.db, "player_lang", "en")

    def serve(self, route, url):
        if url.hostname == "cdn.test" and url.path == "/api/live" and route.request.method == "POST":
            response = self.boss.post(url.path, headers=H)
            return route.fulfill(status=response.status_code, json=response.json)
        return super().serve(route, url)

    def test_install_failure_retry(self):
        w.c.set_setting(self.db, "live_on", False)
        channel = {"title": "Dars", "sources": [{"url": "push"}]}
        request = Path(w.c.DATA, "live.request")
        job = Path(w.c.RUN, "live.json")
        for engine in w.ENGINES:
            with self.subTest(engine=engine):
                job.unlink(missing_ok=True)
                request.unlink(missing_ok=True)
                self.assertEqual(self.boss.post("/api/channels", headers=H, json=channel).status_code, 409)
                page = self.page(engine, self.serve)
                page.goto(w.CDN + "/#efir")
                install = page.locator("#liveoffer button.main")
                self.assertEqual(install.inner_text(), "Install and turn on")
                self.assertFalse(request.exists())
                install.click()
                page.wait_for_selector("#liveoffer [role=status]")
                self.assertTrue(install.is_disabled())
                self.assertTrue(request.exists())
                # Simulate the job reply without starting a system service.
                request.unlink()
                reason = "MediaMTX unavailable in test"
                job.write_text(json.dumps({"state": "error", "at": time.time(), "message": reason}))
                page.reload()
                self.assertEqual(page.locator("#liveoffer [role=alert]").inner_text(), reason)
                self.assertEqual(install.inner_text(), "Try again")
                self.assertTrue(install.is_enabled())
                self.assertFalse(self.boss.get("/api/live").json["on"])
                install.click()
                page.wait_for_selector("#liveoffer [role=status]")
                self.assertTrue(request.exists())
                page.close()

    def test_webinar_form(self):
        for engine, way in (("chromium", "push"), ("firefox", "list"), ("webkit", "push")):
            with self.subTest(engine=engine):
                page = self.page(engine, self.serve, timezone_id="UTC")
                page.goto(w.CDN + "/#efir")
                page.locator("main .top button.main").first.click()
                page.fill('input[aria-label="Channel title"]', "Dars " + engine)
                page.check("input[name=kind][value=webinar]")
                page.fill('dialog input[type="datetime-local"]', "2032-01-02T03:04")
                page.fill('dialog textarea[aria-label="About the webinar"]', "Mavzu")
                page.check(f"input[name=way][value={way}]")
                page.locator("dialog label.check").filter(has_text="It also opens").locator("input").check()
                page.locator("dialog .btns button.main").last.click()
                page.wait_for_selector("#webinar", state="attached")
                row = self.db.execute("SELECT * FROM channels WHERE title=?", ("Dars " + engine,)).fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(json.loads(row["sources"])[0]["url"], way)
                ev = talk.read(row)
                self.assertTrue(all(ev[k] for k in ("on", "chat", "ask", "hands", "public")))
                self.assertEqual((ev["about"], ev["at"]),
                                 ("Mavzu", page.evaluate("Date.UTC(2032,0,2,3,4)/1000")))
                page.close()

    def test_labels_and_links(self):
        event = {"on": True, "public": True}
        data = {"title": "Dars", "sources": [{"url": "push"}], "event": event}
        created = self.boss.post("/api/channels", headers=H, json=data)
        self.assertEqual(created.status_code, 200)
        cid = created.json["id"]
        path = "/api/channels/" + cid + "/talk"
        urls = ["http://example.test/one", "https://example.test/two"]
        text = "Dars " + ", ".join(urls) + ". www.example.test <b>test</b>"
        with self.db:
            for i, kind in enumerate(("chat", "ask")):
                mid = talk.say(self.db, cid, talk.clean(event), kind, "writer000001",
                               "Host", text, "192.0.2.1", now=100000 + i * 4)
        for action in ("say", "answer"):
            reply = self.boss.post(path, headers=H, json={"do": action, "id": mid, "text": text})
            self.assertEqual(reply.status_code, 200)

        for engine in w.ENGINES:
            with self.subTest(engine=engine):
                page = self.page(engine, self.serve)
                page.goto(w.CDN + "/e/" + cid)
                for i in (0, 1):
                    page.locator("#tabs button").nth(i).click()
                    host = page.locator("#list .msg.host")
                    host.wait_for(state="visible")
                    self.assertEqual(host.locator(".badge").count(), 1)
                    self.assertEqual(host.locator(".badge").inner_text(), "Host's answer" if i else "Host")
                    self.assertEqual(host.locator("p").text_content(), text)
                    self.assertEqual(host.locator("p b").count(), 0)
                    links = host.locator("p a")
                    self.assertEqual(links.all_text_contents(), urls)
                    for j, url in enumerate(urls):
                        self.assertEqual(links.nth(j).get_attribute("href"), url)
                        self.assertTrue({"noopener", "noreferrer"}.issubset(
                            links.nth(j).get_attribute("rel").split()))
                    viewer = page.locator("#list .msg:not(.host)")
                    self.assertEqual(viewer.locator(":scope > b").inner_text(), "Host")
                    self.assertEqual(viewer.locator(":scope > .badge").count(), 0)
                    self.assertEqual(viewer.locator(":scope > p").text_content(), text)
                    self.assertEqual(viewer.locator(":scope > p *").count(), 0)
                page.close()


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(Webinar(n) for n in sorted(vars(Webinar)) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
