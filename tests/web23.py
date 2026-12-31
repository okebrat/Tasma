"""Playwright. All browser requests are intercepted, including third party frames."""

import os
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from search import c
from seo23 import FILM, Local, app

ROOT = Path(__file__).resolve().parents[1]
CDN = "https://cdn.test"
SITE = "https://film.test"
SERIES = "/s/serialcc11"
ENGINES = ("chromium", "firefox", "webkit")


class Web(Local):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browsers = {}

    def setUp(self):
        super().setUp()

        original = app.server_info
        self.put(app, "server_info", lambda: dict(original(), video="cdn.test", video_https=True))
        self.set(search={"on": True, "yandex": True})

    def page(self, engine, handler, **options):
        if engine not in self.browsers:
            launch = {"executable_path": os.environ["CHROME"]} if engine == "chromium" else {}
            browser = getattr(self.pw, engine).launch(**launch)
            print(engine, browser.version, flush=True)
            self.browsers[engine] = browser
            self.addClassCleanup(browser.close)
        ctx = self.browsers[engine].new_context(service_workers="block", **options)
        self.addCleanup(ctx.close)
        p = ctx.new_page()
        p.set_default_timeout(6000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))

        def route(r):
            u = urlsplit(r.request.url)
            try:
                handler(r, u)
            except Exception as e:  # noqa: BLE001 - surface every intercepted route failure in unittest
                errors.append(str(e))
                r.abort()

        ctx.route("**/*", route)
        self.addCleanup(self.assertEqual, errors, [])
        return p

    def test_frames(self):
        for engine in ENGINES:
            with self.subTest(engine=engine):
                self.frames(engine)

    def frames(self, engine):
        requests = []
        layout = """() => [document.body.scrollWidth,document.body.scrollHeight,
          ...Array.from(document.querySelectorAll('iframe,main,footer'),x=>x.getBoundingClientRect().toJSON())]"""
        frames = "".join(
            f'<iframe src="{src}"></iframe>'
            for src in (
                CDN + FILM + "?start=1",
                CDN + FILM,
                "https://other.test" + FILM,
                "https://cdn.test.other.test" + SERIES,
                CDN + FILM + "/similar",
                CDN + SERIES,
            )
        )
        doc = (
            "<!doctype html><style>iframe{width:120px;height:50px}body{margin:0}</style>"
            f"<main>{frames}</main><footer>End</footer><script>window.before=({layout})()</script>"
            f'<script src="{CDN}/sitemap/page.js"></script>'
        )

        def serve(r, u):
            if r.request.resource_type == "document":
                return r.fulfill(body=doc if u.path == "/item" else "<body></body>", content_type="text/html")
            requests.append((u.hostname, u.path))
            if u.hostname != "cdn.test" or not u.path.startswith("/sitemap/"):
                return r.abort()
            resp = self.open(u.path, Origin=SITE)
            r.fulfill(
                body=resp.data,
                status=resp.status_code,
                content_type=resp.mimetype,
                headers={"Access-Control-Allow-Origin": SITE},
            )

        p = self.page(engine, serve)
        p.goto(SITE + "/item")
        before = p.evaluate("window.before")
        p.wait_for_function("document.querySelectorAll('[itemprop=embedUrl]').length===2")
        self.assertEqual(before, p.evaluate(layout))
        insert = """src=>{let f=document.createElement('iframe');f.src=src;document.querySelector('main').appendChild(f)}"""
        p.evaluate(insert, CDN + "/v/qismbbbb11")
        p.wait_for_timeout(1300)
        p.wait_for_function("document.querySelectorAll('[itemprop=embedUrl]').length===3")
        expect = [("cdn.test", "/sitemap/page.js")] + [
            ("cdn.test", "/sitemap" + path + ".json") for path in (FILM, SERIES, "/v/qismbbbb11")
        ]
        self.assertCountEqual(requests, expect)
        print(engine, "mixed frames / early insertion / geometry OK", flush=True)
        p.wait_for_timeout(4500)
        p.evaluate(insert, CDN + "/v/qismbbbb22")
        p.wait_for_timeout(5000)
        self.assertCountEqual(requests, expect + [("cdn.test", "/sitemap/v/qismbbbb22.json")])

    def test_changes(self):
        for engine in ENGINES:
            with self.subTest(engine=engine):
                self.changes(engine)

    def changes(self, engine):
        """The player is changed without reloading the page: the words must be about the video that is there now, and the owner's own markup stays."""
        one, two, three = "/v/qismbbbb11", "/v/qismbbbb22", SERIES
        asked, late = [], []
        doc = (
            '<!doctype html><title>x</title><body><div id=own itemscope itemtype="https://schema.org/VideoObject">'
            f'<link itemprop="embedUrl" href="{CDN}{three}"></div><main><iframe id=a src="{CDN}{FILM}"></iframe></main>'
            f'<script src="{CDN}/sitemap/page.js"></script></body>'
        )

        def serve(r, u):
            if r.request.resource_type == "document":
                return r.fulfill(body=doc if u.path == "/item" else "<body></body>", content_type="text/html")
            if u.hostname != "cdn.test" or not u.path.startswith("/sitemap/"):
                return r.abort()
            asked.append(u.path)
            resp = self.open(u.path, Origin=SITE)
            go = lambda: r.fulfill(body=resp.data, status=resp.status_code, content_type=resp.mimetype, headers={"Access-Control-Allow-Origin": SITE})
            if u.path in late:
                late.append(go)
            else:
                go()

        p = self.page(engine, serve)
        p.goto(SITE + "/item")
        there = """Array.from(document.querySelectorAll('body > [itemscope]:not(#own) > [itemprop=embedUrl]'),x=>new URL(x.href).pathname)"""

        def expect(*ids):
            try:
                p.wait_for_function("ids=>JSON.stringify(%s.sort())===JSON.stringify(ids)" % there, arg=sorted(ids))
            except Exception:
                self.assertEqual(sorted(p.evaluate(there)), sorted(ids))
            self.assertEqual(p.locator("#own").count(), 1, "the owner's own markup is gone")

        put = "([id,src])=>document.getElementById(id).src=src"
        expect(FILM)
        p.evaluate(put, ["a", CDN + one])                       # the next episode in the same frame
        expect(one)
        p.evaluate(put, ["a", "https://other.test" + FILM])     # a player from another place
        expect()
        p.evaluate(put, ["a", CDN + FILM])                      # and back: nothing is asked again
        expect(FILM)
        self.assertEqual(asked.count("/sitemap" + FILM + ".json"), 1)
        p.evaluate("""src=>{let f=document.createElement('iframe');f.id='b';f.src=src;document.querySelector('main').appendChild(f)}""", CDN + FILM)
        p.evaluate(put, ["a", CDN + one])                       # another frame still shows the first one
        expect(FILM, one)
        p.evaluate("document.getElementById('b').remove()")
        expect(one)
        p.evaluate(put, ["a", CDN + three])                     # described by the owner
        expect()
        # a frame that waits: the address is in data-src until another player is put in it
        p.evaluate("""src=>{let f=document.getElementById('a');f.removeAttribute('src');f.setAttribute('data-src',src)}""", CDN + FILM)
        expect(FILM)
        p.evaluate(put, ["a", "https://other.test/x"])
        expect()
        # the next page of a site that does not reload: another address, another body
        p.evaluate("""src=>{history.pushState({},'','/next');let b=document.createElement('body');b.innerHTML='<div id=own></div><main><iframe id=a></iframe></main>';
          document.body.replaceWith(b);document.getElementById('a').src=src}""", CDN + FILM)
        expect(FILM)
        self.assertEqual(p.get_attribute("body > [itemscope] > [itemprop=url]", "href"), SITE + "/next")
        p.evaluate("""()=>{history.pushState({},'','/third');document.querySelector('main').appendChild(document.createElement('p'))}""")
        p.wait_for_function("document.querySelector('[itemprop=url]').getAttribute('href').endsWith('/third')")
        # the answer comes when the player is already another one
        late.append("/sitemap" + two + ".json")
        p.evaluate(put, ["a", CDN + two])
        for _ in range(50):
            if len(late) > 1:
                break
            p.wait_for_timeout(100)
        p.evaluate(put, ["a", CDN + one])
        expect(one)
        late.pop()()
        p.wait_for_timeout(1000)
        expect(one)
        print(engine, "changed players OK", flush=True)

    def test_busy_server(self):
        for engine in ENGINES:
            with self.subTest(engine=engine):
                self.busy(engine)

    def busy(self, engine):
        """The server did not answer once: asked again when the player comes back, not at every change of the page. 404 is an answer: not asked again."""
        one, two, gone = "/v/qismbbbb11", "/v/qismbbbb22", "/v/yoqbbbbb11"
        asked = []

        def serve(r, u):
            if r.request.resource_type == "document":
                return r.fulfill(body=f'<body><main><iframe id=a></iframe></main><script src="{CDN}/sitemap/page.js"></script></body>' if u.path == "/item" else "<body></body>",
                                 content_type="text/html")
            if u.hostname != "cdn.test" or not u.path.startswith("/sitemap/"):
                return r.abort()
            asked.append(u.path)
            if asked.count(u.path) == 1 and u.path.endswith(two + ".json"):
                return r.abort()                                # no connection at all
            resp = self.open(u.path, Origin=SITE)
            r.fulfill(body=resp.data, status=503 if asked.count(u.path) == 1 and u.path.endswith(one + ".json") else resp.status_code, content_type=resp.mimetype,
                      headers={"Access-Control-Allow-Origin": SITE})

        p = self.page(engine, serve)
        p.goto(SITE + "/item")
        there = "[itemprop=embedUrl]"
        put = "src=>document.getElementById('a').src=src"
        for path, times, found in ((one, 2, 1), (two, 2, 1), (gone, 1, 0)):
            url = "/sitemap" + path + ".json"
            p.evaluate(put, CDN + path)
            p.wait_for_timeout(700)
            for _ in range(4):                                  # the page goes on changing, the player stays
                p.evaluate("document.querySelector('main').appendChild(document.createElement('p'))")
                p.wait_for_timeout(350)
            self.assertEqual((asked.count(url), p.locator(there).count()), (1, 0), path)
            p.evaluate(put, "about:blank")
            p.wait_for_timeout(500)
            p.evaluate(put, CDN + path)
            p.wait_for_timeout(900)
            self.assertEqual((asked.count(url), p.locator(there).count()), (times, found), path)
            p.evaluate(put, "about:blank")
            p.wait_for_timeout(500)
        print(engine, "busy server OK", flush=True)

    def static(self, r, u):
        if u.path == "/static/hls.min.js":
            return r.fulfill(path=ROOT / "tests/media21.js")
        if u.path.startswith("/static/") and u.path.endswith((".css", ".js")):
            return r.fulfill(path=ROOT / "app/static" / Path(u.path).name)
        return r.abort()

    def test_guest(self):
        html = self.open(SERIES, Referer="https://ya.ru/").data

        def serve(r, u):
            if u.hostname == "cdn.test" and u.path == SERIES:
                return r.fulfill(body=html, content_type="text/html; charset=utf-8")
            if u.path == "/host":
                return r.fulfill(
                    body=f'<iframe width="800" height="450" src="{CDN + SERIES}"></iframe>',
                    content_type="text/html",
                )
            self.static(r, u)

        for host, allowed in [("other.test", False), ("ya.ru", True)]:
            with self.subTest(host=host):
                p = self.page("chromium", serve)
                p.goto("https://" + host + "/host")
                f = p.frames[1]
                f.evaluate("answer(0)")
                f.wait_for_function("!!window.h")
                f.evaluate("h.ready();window.received=0;addEventListener('message',()=>received++)")
                self.assertEqual(f.evaluate("[CFG.guest,CFG.look.next,video.paused]"), [True, False, True])
                p.evaluate("""()=>{for (let m of [{method:'play'},{method:'seek',time:45},{method:'mute'}])
                         frames[0].postMessage(m,'*')}""")
                f.wait_for_function("received===3")
                self.assertEqual(
                    f.evaluate("[video.paused,video.currentTime,video.muted]"),
                    [not allowed, 45 if allowed else 0, allowed],
                )
                if allowed:
                    f.evaluate("video.dispatchEvent(new Event('ended'))")
                    self.assertEqual(f.evaluate("pending.length"), 1)

    def test_breaks(self):
        self.set(ads={"yandex": {"on": True, "page": 1, "every": 5}, "gap": 300})
        html = self.open(SERIES, Referer="https://ya.ru/").data

        def serve(r, u):
            if u.path == SERIES:
                return r.fulfill(body=html, content_type="text/html; charset=utf-8")
            if u.hostname != "cdn.test":
                return r.fulfill(
                    content_type="application/javascript",
                    body="""
                    window.ya={videoAd:{loadModule:()=>({AdLoader:{create:()=>({
                      loadAd:()=>({createPlaybackController:()=>{let event={};return {
                        subscribe:(n,f)=>event[n]=f,playAd:()=>{window.spots.push(window.at);
                        event.AdPodStarted();event.AdPodImpression(); event.AdStopped()}}}})
                    })}})}}""",
                )
            self.static(r, u)

        p = self.page("chromium", serve)
        p.goto(CDN + SERIES)
        self.assertTrue(p.evaluate("CFG.roll.few"))
        actual = p.evaluate("""async () => {
          window.spots=[]; let ad=TasmaRoll({cfg:CFG.roll,box:player,video,duration:()=>3600});
          ad.plan(3600);
          for (window.at=0;at<3600;at+=10) {
            clock+=10000; let b=ad.due(at,at===0);
            if(b) await new Promise(resolve=>ad.run(b,resolve));
          }
          return spots;
        }""")
        self.assertEqual(actual, [0, 1800])

    def test_mobile(self):
        self.panel(True)

    def test_panel(self):
        self.panel(False)

    def panel(self, mobile):
        for code in ("uz", "en", "ru", "uk", "be", "kk"):
            c.set_setting(self.db, "lang", code)

            def serve(r, u):
                if u.hostname != "cdn.test":
                    return r.abort()
                if u.path in ("/", "/api/state", "/api/search") or u.path.startswith("/lang/"):
                    res = self.boss.get(u.path, headers={"X-Panel": "1"})
                    return r.fulfill(body=res.data, status=res.status_code, content_type=res.content_type)
                if u.path == "/api/update":
                    return r.fulfill(json={"version": "1.23.1", "newer": False, "job": {"state": "idle"}})
                self.static(r, u)

            for w in (320, 390) if mobile else (320, 390, 1366):
                with self.subTest(code=code, width=w):
                    p = self.page(
                        "chromium",
                        serve,
                        is_mobile=mobile,
                        has_touch=mobile,
                        viewport={"width": w, "height": 820},
                    )
                    p.goto(CDN + "/#sozlamalar")
                    p.wait_for_selector("#search h2")
                    self.assertEqual(p.locator("html").get_attribute("lang"), code)
                    p.wait_for_selector("#line .map", state="attached")
                    self.assertEqual(
                        p.locator("#search h2").inner_text(),
                        app.i18n.ui("Show videos in search engines", code),
                    )
                    if code != "en":
                        lines = p.locator("main").inner_text().splitlines()
                        untranslated = [
                            k
                            for k in app.i18n.BOOK[code]["ui"]
                            if len(k) > 12 and app.i18n.ui(k, code) != k and k in lines
                        ]
                        self.assertEqual(untranslated, [])
                    p.evaluate("document.fonts.ready")
                    p.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                    data = p.evaluate("""() => {
                      const bad=[...document.querySelectorAll('#search *,main button,#nav a,main h2,main label')]
                        .filter(n=>n.clientWidth && n.scrollWidth>n.clientWidth+2 && !['INPUT','TEXTAREA'].includes(n.tagName)
                          && !['auto','scroll'].includes(getComputedStyle(n).overflowX))
                        .map(n=>[n.tagName,n.textContent.slice(0,34),n.scrollWidth-n.clientWidth]);
                      window.scrollTo(100000,0);
                      const excess=Math.max(window.scrollX,document.documentElement.scrollWidth-document.documentElement.clientWidth,
                          Math.ceil(document.querySelector('#l-title').getBoundingClientRect().right-window.visualViewport.width));
                      window.scrollTo(0,0);
                      const g=document.querySelector('#nav a.gear').getBoundingClientRect();
                      if(g.right>window.visualViewport.width+1||g.left<0) bad.unshift(['GEAR',String(Math.round(g.left))+'..'+String(Math.round(g.right)),0]);
                      return [excess,bad.slice(0,5)]}""")
                    print("mobile" if mobile else "desktop", code, w, data, flush=True)
                    if data[0] > 0:
                        print(
                            p.evaluate("""() => [...document.querySelectorAll('main *')]
                            .filter(n=>n.getBoundingClientRect().right>document.documentElement.clientWidth)
                            .map(n=>[n.tagName,n.id,n.className,n.textContent.slice(0,42),
                            n.getBoundingClientRect().right]).slice(-5)"""),
                            flush=True,
                        )
                    p.close()
                    self.assertEqual(data, [0, []])


if __name__ == "__main__":
    unittest.main()
