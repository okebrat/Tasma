"""Viewer controls, real local player and Flask settings, simulated media only."""
import unittest
import web23
from web23 import CDN, ENGINES, SERIES


class Tech(web23.Local):
    setUpClass = classmethod(web23.Web.setUpClass.__func__)
    page = web23.Web.page
    static = web23.Web.static

    def setUp(self):
        super().setUp()
        original = web23.app.server_info
        self.put(web23.app, "server_info", lambda: dict(original(), video="cdn.test", video_https=True))

    def test_viewer(self):
        for engine in ENGINES:
            for enabled, many in ((False, False), (True, False), (False, True), (True, True)):
                with self.subTest(engine=engine, enabled=enabled, many=many):
                    self.exercise(engine, enabled, many)

    def exercise(self, engine, enabled, many):
        self.set(tech=enabled)
        html = self.open(SERIES, Referer="https://film.test/").data

        def serve(r, u):
            if u.hostname != "cdn.test":
                return r.abort()
            if u.path == SERIES:
                return r.fulfill(body=html, content_type="text/html; charset=utf-8")
            if many and u.path == "/static/hls.min.js":
                fixture = (web23.ROOT / "tests/media21.js").read_text()
                return r.fulfill(body=fixture.replace("levels:[{q:720", "levels:[{q:360,w:640,avg:300000},{q:720"),
                                 content_type="application/javascript")
            return self.static(r, u)

        p = self.page(engine, serve, viewport={"width": 640, "height": 360})
        p.goto(CDN + SERIES)
        self.assertEqual(p.evaluate("CFG.tech"), enabled)
        p.evaluate("answer(0)")
        p.wait_for_function("!!window.h")
        p.evaluate("many=>{h.levels=[{height:720,width:1280}];if(many)h.levels.push({height:360,width:640});h.ready()}", many)
        p.keyboard.press("i")
        self.assertEqual(p.is_visible("#tech"), enabled)
        p.keyboard.press("Escape")
        self.assertFalse(p.is_visible("#tech"))
        p.evaluate("document.getElementById('qual').click()")
        label = p.locator("#tech b").text_content()
        self.assertEqual(label in p.inner_text("#menu"), enabled)
        if enabled:
            p.locator("#menu").get_by_text(label, exact=True).click()
            self.assertTrue(p.is_visible("#tech"))
        else:
            self.assertEqual(p.is_disabled("#qual"), not many)
            self.assertEqual(p.is_visible("#menu"), many)
            self.assertFalse(p.is_visible("#tech"))
        p.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
