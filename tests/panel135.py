"""Offline panel regressions. CHROME=/path/to/chromium python3 tests/panel135.py -v

Set TASMA_ALL_BROWSERS=1 to include desktop Firefox and mobile WebKit.
Fixture videos and visits live in temporary SQLite. No media or server is moved.
"""

import os
import unittest
from xml.etree import ElementTree as ET

from playwright.sync_api import expect

import mobile255
import seo23
import web23 as w

VID = w.FILM.rsplit("/", 1)[1]
TITLE = "Sinov filmi"
HEADER = {"X-Panel": "1"}
SEARCH = "/api/search/v/" + VID
ENGINES = w.ENGINES if os.environ.get("TASMA_ALL_BROWSERS") == "1" else ("chromium",)


class Panel(w.Local):
    setUpClass = classmethod(w.Web.setUpClass.__func__)
    page = w.Web.page
    static = w.Web.static

    def setUp(self):
        super().setUp()
        self.db.execute("UPDATE videos SET title=? WHERE id=?", (TITLE, VID))
        self.node_count = 0

    def serve(self, route, url):
        if url.hostname != "cdn.test":
            return route.abort()
        if route.request.method == "POST" and url.path == SEARCH:
            res = self.boss.post(url.path, headers=HEADER, json=route.request.post_data_json)
            return route.fulfill(body=res.data, content_type=res.content_type, status=res.status_code)
        if route.request.method == "GET" and url.path == "/api/nodes" and self.node_count:
            data = self.boss.get(url.path, headers=HEADER).get_json()
            data.update(ready=True, copies=-1)
            data["main"]["role"] = "backup"
            data["nodes"] = [
                dict(
                    id=f"node{i}", name=f"Node {i}", state="active", ready=2,
                    heard=True, https=True, disk=dict(total=8_000_000_000, free=4_000_000_000),
                )
                for i in range(1, self.node_count + 1)
            ]
            data["store"].update(
                away=2, back=2_000_000_000, room=3_000_000_000, pull=dict(title=TITLE, part=0.5)
            )
            return route.fulfill(json=data)
        return mobile255.Panel.serve(self, route, url)

    def panel(self, engine, tab):
        mobile = engine == "webkit"
        lang = "uz" if mobile else "en"
        w.c.set_setting(self.db, "lang", lang)
        options = dict(is_mobile=True, has_touch=True) if mobile else {}
        viewport = {"width": 390 if mobile else 1366, "height": 844}
        p = self.page(engine, self.serve, viewport=viewport, **options)
        p.goto(w.CDN + "/#" + tab)
        expect(p.locator("html")).to_have_attribute("lang", lang)
        if tab == "videolar":
            p.locator("main .item").filter(has_text=TITLE).click()
            expect(p.locator("dialog[open]")).to_be_visible()
        return p

    def test_processing(self):
        self.db.execute("UPDATE videos SET status='processing', version=0, progress=0.42 WHERE id=?", (VID,))
        for engine in ENGINES:
            with self.subTest(engine=engine):
                p = self.panel(engine, "videolar")
                steps = p.locator("dialog[open] #vstate ol.steps")
                expect(steps.locator("li")).to_have_count(3)
                expect(steps.locator("li.done + li.now[aria-current=step] + li.next")).to_be_visible()
                current = "Tayyorlanyapti" if engine == "webkit" else "Processing"
                expect(steps.locator("li.now")).to_contain_text(current + ": 42%")
                self.assertEqual(steps.locator("li.now .lane i").evaluate("e => e.style.width"), "42%")
                p.close()

    def test_servers(self):
        for engine in ENGINES:
            for count, label in ((1, "Node 1"), (2, "Other servers")):
                with self.subTest(engine=engine, nodes=count):
                    self.node_count = count
                    p = self.panel(engine, "serverlar")
                    expect(p.locator("#nodes .nodebox")).to_have_count(count)
                    expect(p.locator("#store input[name=store]").first).to_be_checked()
                    row = p.locator("#going .copyrow")
                    expect(row).to_contain_text(TITLE)
                    expect(row.locator("span")).to_have_text("50%")
                    self.assertEqual(row.locator(".lane i").evaluate("e => e.style.width"), "50%")
                    if engine == "webkit":
                        name = "Boshqa serverlar" if count > 1 else label
                        remaining = f"{name}da hali {2 * count} ta nusxa bor."
                    else:
                        remaining = f"{label}: {2 * count} copies are still there."
                    expect(p.locator("#going p").last).to_contain_text(remaining)
                    p.close()

    def check_map(self, url):
        response = self.open(seo23.MAP)
        self.assertEqual(response.status_code, 200)
        root = ET.fromstring(response.data)
        self.assertEqual([loc.text for loc in root.findall("s:url/s:loc", seo23.NS)], [url])

    def edit_page(self, engine, old, new, normal):
        p = self.panel(engine, "videolar")
        p.locator("#embed details summary").click()
        form = p.locator("#embed details form")
        field = form.locator("input[type=url]")
        expect(field).to_have_value(old)
        if not old:
            expect(field).to_have_attribute("placeholder", normal)
        previous = field.element_handle()
        field.fill(new)
        with p.expect_response(lambda r: r.url == w.CDN + SEARCH and r.request.method == "POST") as saved:
            form.locator("button").click()
        self.assertEqual(saved.value.status, 200)
        p.wait_for_function("input => !input.isConnected", arg=previous)
        expect(field).to_have_value(new)
        if not new:
            expect(field).to_have_attribute("placeholder", normal)
        self.assertEqual(seo23.seo.pinned(self.db, "v", VID), new)
        p.close()

    def test_video_page(self):
        self.set(search={"on": True})
        normal, chosen = w.SITE + "/kino", w.SITE + "/asosiy"
        seo23.seo.note(self.db, "v", VID, normal, "film.test", "first")
        self.check_map(normal)
        for visits, engine in enumerate(ENGINES, start=2):
            with self.subTest(engine=engine):
                self.edit_page(engine, "", chosen, normal)
                seo23.seo.note(self.db, "v", VID, normal, "film.test", engine)
                hits = self.db.execute(
                    "SELECT hits FROM pages WHERE kind='v' AND ident=? AND url=?", (VID, normal)
                ).fetchone()
                self.assertEqual(hits["hits"], visits)
                self.assertEqual(seo23.seo.page_of(self.db, "v", VID), chosen)
                self.check_map(chosen)
                # Open a fresh panel to exclude an unsaved value in the input.
                self.edit_page(engine, chosen, "", normal)
                self.check_map(normal)


if __name__ == "__main__":
    unittest.main()
