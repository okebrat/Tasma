"""Full body replacements. Every browser request is served locally or aborted."""
import unittest

import web23
from seo23 import Local, app
from web23 import CDN, ENGINES, FILM, SERIES, SITE


class Body(Local):
    setUpClass = classmethod(web23.Web.setUpClass.__func__)
    page = web23.Web.page

    def setUp(self):
        super().setUp()
        original = app.server_info
        self.put(app, "server_info", lambda: dict(original(), video="cdn.test", video_https=True))
        self.set(search={"on": True})

    def test_swap(self):
        for engine in ENGINES:
            with self.subTest(engine=engine):
                self.swap(engine)

    def swap(self, engine):
        retry = "/v/qismbbbb11"
        delayed = "/v/qismbbbb22"
        pending, asked = [], []

        def serve(route, u):
            if route.request.resource_type == "document":
                doc = f'<body><script src="{CDN}/sitemap/page.js"></script></body>' if u.hostname == "film.test" else "<body></body>"
                return route.fulfill(body=doc, content_type="text/html")
            if u.hostname != "cdn.test" or not u.path.startswith("/sitemap/"):
                return route.abort()
            asked.append(u.path)
            data = self.open(u.path, Origin=SITE)
            status = data.status_code
            if u.path.endswith(retry + ".json") and asked.count(u.path) == 1:
                status = 503

            def respond():
                route.fulfill(body=data.data, status=status, content_type=data.mimetype,
                              headers={"Access-Control-Allow-Origin": SITE})

            if u.path.endswith(delayed + ".json"):
                pending.append(respond)
            else:
                respond()

        p = self.page(engine, serve)
        p.goto(SITE + "/start")
        meta = '[itemprop="embedUrl"]'

        def replace(name, path="", own=False):
            html = '<main>Content</main>'
            if path:
                html += f'<iframe src="{CDN}{path}"></iframe>'
            if own:
                html += f'<div id="own" itemscope><link itemprop="embedUrl" href="{CDN}{path}"></div>'
            p.evaluate("""([name,html])=>{
              history.pushState({},'',name);
              const next=document.createElement('body');
              next.innerHTML=html;
              document.body.replaceWith(next);
            }""", ["/"+name, html])
            p.wait_for_timeout(750)

        def expect(name, path):
            p.wait_for_selector(meta, state="attached")
            self.assertEqual(p.locator(meta).evaluate_all("a=>a.map(x=>x.href)"), [CDN+path])
            self.assertEqual(p.locator('[itemprop="url"]').get_attribute("href"), SITE+"/"+name)

        replace("first", FILM)
        expect("first", FILM)
        replace("same", FILM)
        expect("same", FILM)
        replace("owner", FILM, True)
        self.assertEqual(p.locator("#own "+meta).count(), 1)
        self.assertEqual(p.locator(meta).count(), 1)
        replace("empty")
        self.assertEqual(p.locator(meta).count(), 0)
        replace("slow", delayed)
        self.assertEqual(len(pending), 1)
        replace("series", SERIES)
        pending.pop()()
        p.wait_for_timeout(650)
        expect("series", SERIES)
        self.assertEqual(asked.count("/sitemap"+FILM+".json"), 1)
        print(engine, "body swap, owner, removal and late response OK", flush=True)
        replace("offline", retry)
        self.assertEqual(p.locator(meta).count(), 0)
        replace("away")
        replace("back", retry)
        p.wait_for_timeout(1500)
        url = "/sitemap"+retry+".json"
        self.assertEqual((asked.count(url), p.locator(meta).count()), (2, 1),
                         "A transient 503 prevented a fresh body from obtaining metadata")
        expect("back", retry)


if __name__ == "__main__":
    unittest.main()
