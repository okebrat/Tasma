"""Search engines: real robots pass, impostors do not; the site map and the markup are correct; off means nothing changes."""
import json
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("TASMA_DATA", tempfile.mkdtemp())
os.environ.setdefault("TASMA_SECRET_KEY", "x")
os.environ.setdefault("TASMA_LINK_SECRET", "x")
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
import app                                                           # noqa: E402
import common as c                                                   # noqa: E402
import seo                                                           # noqa: E402

GOOGLE, YANDEX = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", "Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)"
DNS = {"66.249.66.1": "crawl-66-249-66-1.googlebot.com", "5.255.253.1": "5-255-253-1.spider.yandex.com", "34.1.1.1": "1.1.1.34.bc.googleusercontent.com",
       "9.9.9.9": "crawl-9.googlebot.com", "8.7.7.7": "googlebot.com.evil.test"}
BACK = {"crawl-66-249-66-1.googlebot.com": "66.249.66.1", "5-255-253-1.spider.yandex.com": "5.255.253.1", "1.1.1.34.bc.googleusercontent.com": "34.1.1.1",
        "crawl-9.googlebot.com": "66.249.66.9", "googlebot.com.evil.test": "8.7.7.7"}
JPEG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffc0001108021c03c003012200021101031101ffd9")      # 960x540
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "v": "http://www.google.com/schemas/sitemap-video/1.1"}


class Props(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.found = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "itemprop" in a:
            self.found.append((a["itemprop"], a.get("content", a.get("href"))))


class Search(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for key in ("DATA", "UPLOADS", "HLS", "IMPORT", "META", "RUN", "RUN_STATS"):
            (root / key).mkdir()
            self.put(c, key, str(root / key))
        self.put(c, "DB_PATH", str(root / "test.db"))
        c.init()
        self.db = c.db()
        self.addCleanup(self.db.close)
        c.set_setting(self.db, "password", "local-test-session")
        for store in (seo.seen, seo.noted, app.asked):
            store.clear()
        self.lookups = []
        self.put(seo, "names_of", lambda ip: (self.lookups.append(ip), DNS.get(ip) or self.fail_dns())[1])
        self.put(seo, "addresses_of", lambda name: {__import__("ipaddress").ip_address(BACK[name])})
        self.put(app.geo, "base", lambda: True)
        self.put(app.geo, "country", lambda ip: "UZ" if ip == "1.1.1.1" else "US")
        self.db.execute("INSERT INTO domains(domain,created) VALUES('film.test',1)")
        for vid, title, geo in (("filmaaaa11", "Tog‘lar & \"vodiy\" <1>", ""), ("qismbbbb11", "Birinchi", ""), ("qismbbbb22", "Ikkinchi", "")):
            self.db.execute("INSERT INTO videos(id,title,filename,size,status,created,version,duration,width,height,geo) VALUES(?,?,?,1,'ready',1767225600,1,5405,1920,1080,?)", (vid, title, vid + ".mkv", geo))
            (Path(c.HLS) / vid).mkdir()
            (Path(c.HLS) / vid / "poster.jpg").write_bytes(JPEG)
        self.db.execute("INSERT INTO series(id,title,created) VALUES('serialcc11','Uzoq yo‘l',1767225600)")
        for n, vid in enumerate(("qismbbbb11", "qismbbbb22"), 1):
            self.db.execute("INSERT INTO episodes(series_id,video_id,season,episode) VALUES('serialcc11',?,1,?)", (vid, n))
        self.guest = app.app.test_client()
        self.boss = app.app.test_client()
        with self.boss.session_transaction() as s:
            s["admin"] = "local-test-session"[-16:]

    def fail_dns(self):
        raise OSError("no name")

    def put(self, obj, key, value):
        change = patch.object(obj, key, value)
        change.start()
        self.addCleanup(change.stop)

    def set(self, **kw):
        r = self.boss.patch("/api/settings", json=kw, headers={"X-Panel": "1"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

    def open(self, path, ip="1.1.1.1", agent="Mozilla/5.0", **headers):
        return self.guest.get(path, headers=dict({"X-Real-IP": ip, "User-Agent": agent, "Host": "cdn.test"}, **{k.replace("_", "-"): v for k, v in headers.items()}))

    # ---- robots ----
    def test_only_real_robots(self):
        for ip, agent, want in (("66.249.66.1", GOOGLE, True), ("5.255.253.1", YANDEX, True), ("34.1.1.1", GOOGLE, False), ("9.9.9.9", GOOGLE, False), ("8.7.7.7", GOOGLE, False),
                                ("66.249.66.1", YANDEX, False), ("7.7.7.7", GOOGLE, False), ("66.249.66.1", "Mozilla/5.0", False), ("66.249.66.1", None, False)):
            self.assertEqual(seo.robot(ip, agent), want, (ip, agent))
        n = len(self.lookups)
        seo.robot("66.249.66.1", GOOGLE), seo.robot("7.7.7.7", GOOGLE)
        self.assertEqual(len(self.lookups), n, "the answer is not remembered")

    def test_off_changes_nothing(self):
        self.set(geo={"mode": "only", "list": ["UZ"]})
        self.assertEqual(self.open("/v/filmaaaa11", "66.249.66.1", GOOGLE, Sec_Fetch_Dest="document").status_code, 403)
        r = self.open("/v/filmaaaa11", Referer="https://film.test/kino/1.html")
        self.assertEqual(r.status_code, 200)
        self.assertIn('content="noindex">', r.get_data(as_text=True))
        self.assertNotIn("yandex", r.headers["Content-Security-Policy"])
        self.assertEqual(self.lookups, [])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM pages").fetchone()[0], 0)
        self.assertEqual(self.open("/sitemap/film.test.xml").status_code, 404)
        self.assertEqual(self.open("/v/filmaaaa11.jpg").status_code, 302)

    def test_robot_passes_the_region_limit(self):
        self.set(geo={"mode": "only", "list": ["UZ"]}, search={"on": True}, ads={"yandex": {"on": False}, "vast": {"on": True, "url": "https://ads.test/v", "pre": 2, "mid": 1}, "gap": 300})
        page = "https://film.test/kino/1.html"
        self.assertEqual(self.open("/v/filmaaaa11", "2.2.2.2", Referer=page).status_code, 451)
        self.assertEqual(self.open("/v/filmaaaa11", "34.1.1.1", GOOGLE, Referer=page).status_code, 451)
        person = self.open("/v/filmaaaa11", "1.1.1.1", Referer=page)
        self.assertIn('content="noindex, indexifembedded"', person.get_data(as_text=True))
        self.assertIn("ads.test", person.get_data(as_text=True))
        for path in ("/v/filmaaaa11", "/s/serialcc11"):
            bot = self.open(path, "66.249.66.1", GOOGLE)
            self.assertEqual(bot.status_code, 200)
            self.assertNotIn("ads.test", bot.get_data(as_text=True))
        token = json.loads(re.search(r"window\.CFG=(.*?);</script>", self.open("/v/filmaaaa11", "66.249.66.1", GOOGLE).get_data(as_text=True))[1])["token"]
        self.assertEqual(self.open("/play/v/filmaaaa11/filmaaaa11?t=" + token, "66.249.66.1", GOOGLE).status_code, 200)
        self.assertEqual(self.open("/play/v/filmaaaa11/filmaaaa11?t=" + token, "2.2.2.2").status_code, 451)

    def test_picture_is_open_and_stable(self):
        self.set(search={"on": True})
        for headers in ({}, {"Referer": "https://www.google.com/"}):
            r = self.open("/v/filmaaaa11.jpg", "66.249.66.1", GOOGLE, **headers)
            self.assertEqual((r.status_code, r.data, r.mimetype), (200, JPEG, "image/jpeg"))
        self.assertEqual(self.open("/s/serialcc11.jpg").data, JPEG)

    # ---- pages and the site map ----
    def test_addresses(self):
        for url, want in (("https://film.test/kino/1.html?utm_source=x&yclid=5#t", "https://film.test/kino/1.html"), ("https://film.test/?newsid=12&from=tg", "https://film.test/?newsid=12"),
                          ("https://film.test/", ""), ("https://film.test", ""), ("https://film.test/?ysclid=1", ""), ("javascript:1", ""), ("https://[bad", ""), (None, ""), ("https://film.test/" + "a" * 1000, "")):
            self.assertEqual(seo.clean(url), want, url)

    def visit(self, path, page, times=1):
        for _ in range(times):
            seo.noted.clear()
            self.assertEqual(self.open(path, Referer=page).status_code, 200)

    def test_site_map(self):
        self.set(search={"on": True}, geo={"mode": "except", "list": ["US", "DE"]})
        self.boss.patch("/api/videos/filmaaaa11", json={"about": "Tog‘da  qolgan\nodam & uning iti"}, headers={"X-Panel": "1"})
        self.visit("/v/filmaaaa11", "https://film.test/kino/", 1)
        self.visit("/v/filmaaaa11", "https://film.test/kino/1.html?a=1&b=2", 3)
        self.visit("/s/serialcc11", "https://www.film.test/serial/2.html")
        self.open("/v/filmaaaa11", Referer="https://begona.test/x.html")
        r = self.open("/sitemap/film.test.xml", "66.249.66.1", GOOGLE)
        self.assertEqual((r.status_code, r.mimetype), (200, "application/xml"))
        urls = ET.fromstring(r.data).findall("s:url", NS)
        self.assertEqual([u.find("s:loc", NS).text for u in urls], ["https://film.test/kino/1.html?a=1&b=2", "https://www.film.test/serial/2.html"])
        film, serial = (u.find("v:video", NS) for u in urls)
        get = lambda x, name: x.find("v:" + name, NS).text
        self.assertEqual((get(film, "title"), get(film, "description")), ("Tog‘lar & \"vodiy\" <1>", "Tog‘da qolgan odam & uning iti"))
        self.assertEqual((get(film, "duration"), get(film, "publication_date"), get(film, "family_friendly")), ("5405", "2026-01-01T00:00:00+00:00", "yes"))
        self.assertTrue(get(film, "player_loc").endswith("/v/filmaaaa11") and get(film, "thumbnail_loc").endswith("/v/filmaaaa11.jpg"))
        self.assertEqual((film.find("v:restriction", NS).get("relationship"), get(film, "restriction")), ("deny", "US DE"))
        self.assertEqual((get(serial, "title"), get(serial, "description")), ("Uzoq yo‘l", "Uzoq yo‘l"))
        self.assertEqual(self.open("/sitemap/begona.test.xml").status_code, 404)
        sites = self.boss.get("/api/search", headers={"X-Panel": "1"}).json["sites"]
        self.assertEqual([(s["site"], s["pages"]) for s in sites], [("film.test", 2)])
        self.boss.delete("/api/videos/filmaaaa11", headers={"X-Panel": "1"})
        self.assertNotIn("filmaaaa11", self.open("/sitemap/film.test.xml").get_data(as_text=True))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM pages WHERE ident='filmaaaa11'").fetchone()[0], 0)

    def test_one_viewer_cannot_push_out_the_real_page(self):
        """Astra V6: bitta qurilmadan qayta-qayta yuborilgan manzil ko'p odam ochgan sahifani siqib chiqarmaydi; administrator tasdiqlagani esa o'zgarmaydi."""
        self.set(search={"on": True})
        real = "https://film.test/kino/haqiqiy.html"
        for n in range(5):
            self.assertEqual(self.open("/v/filmaaaa11", "1.1.1.%d" % (n + 1), Referer=real).status_code, 200)
        for _ in range(20):
            self.open("/v/filmaaaa11", "1.1.1.9", Referer="https://film.test/soxta.html")
        self.assertEqual(seo.page_of(self.db, "v", "filmaaaa11"), real)
        H = {"X-Panel": "1"}
        r = self.boss.post("/api/search/v/filmaaaa11", json={"page": "https://begona.test/x.html"}, headers=H)
        self.assertEqual(r.status_code, 400)
        r = self.boss.post("/api/search/v/filmaaaa11", json={"page": "https://film.test/tasdiq.html?utm_source=x"}, headers=H)
        self.assertEqual((r.status_code, r.json["pinned"], r.json["page"]), (200, "https://film.test/tasdiq.html", "https://film.test/tasdiq.html"))
        for n in range(30):
            seo.noted.clear()
            self.open("/v/filmaaaa11", "1.1.2.%d" % n, Referer=real)
        self.assertEqual(seo.page_of(self.db, "v", "filmaaaa11"), "https://film.test/tasdiq.html")
        self.assertIn("https://film.test/tasdiq.html</loc>", self.open("/sitemap/film.test.xml", "66.249.66.1", GOOGLE).get_data(as_text=True))
        self.assertEqual(self.guest.post("/api/search/v/filmaaaa11", json={"page": ""}, headers=H).status_code, 401)
        r = self.boss.post("/api/search/v/filmaaaa11", json={"page": ""}, headers=H)
        self.assertEqual((r.json["pinned"], r.json["page"]), ("", real))
        self.assertEqual(self.boss.post("/api/search/v/yoqvideo01", json={"page": real}, headers=H).status_code, 404)

    def test_page_list_does_not_grow(self):
        self.set(search={"on": True})
        self.visit("/v/filmaaaa11", "https://film.test/asosiy.html", 3)
        for n in range(30):
            self.visit("/v/filmaaaa11", "https://film.test/qidiruv/%d" % n)
        self.assertLessEqual(self.db.execute("SELECT COUNT(*) FROM pages").fetchone()[0], 10)
        self.assertEqual(seo.page_of(self.db, "v", "filmaaaa11"), "https://film.test/asosiy.html")

    # ---- markup ----
    def test_markup(self):
        self.set(search={"on": True, "family": False}, geo={"mode": "only", "list": ["UZ", "KZ"]})
        ask = lambda: self.boss.get("/api/search/v/filmaaaa11", headers={"X-Panel": "1"}).json["html"]
        self.assertEqual(dict(Props(ask()).found)["url"], "#")
        self.visit("/v/filmaaaa11", "https://film.test/kino/1.html?a=1&b=2")
        p = dict(Props(ask()).found)
        self.assertEqual({k: p[k] for k in ("url", "name", "description", "duration", "uploadDate", "isFamilyFriendly", "regionsAllowed", "allowCountries", "width", "height")},
                         {"url": "https://film.test/kino/1.html?a=1&b=2", "name": "Tog‘lar & \"vodiy\" <1>", "description": "Tog‘lar & \"vodiy\" <1>", "duration": "PT1H30M5S",
                          "uploadDate": "2026-01-01T00:00:00+00:00", "isFamilyFriendly": "false", "regionsAllowed": "UZ KZ", "allowCountries": "UZ KZ", "width": "960", "height": "540"})
        self.assertTrue(p["embedUrl"].endswith("/v/filmaaaa11") and p["thumbnailUrl"] == p["contentUrl"] and p["contentUrl"].endswith("/v/filmaaaa11.jpg"))
        self.db.execute("UPDATE videos SET geo=? WHERE id='qismbbbb11'", (json.dumps({"mode": "off", "list": []}),))      # one episode is open everywhere: no limit is announced
        self.assertNotIn("regionsAllowed", self.boss.get("/api/search/s/serialcc11", headers={"X-Panel": "1"}).json["html"])
        self.assertEqual(self.guest.get("/api/search/v/filmaaaa11", headers={"X-Panel": "1"}).status_code, 401)

    def test_lengths(self):
        self.assertEqual([seo.span(s) for s in (0, 5, 60, 3600, 5405.4)], ["PT1S", "PT5S", "PT1M0S", "PT1H0M0S", "PT1H30M5S"])

    # ---- the line in the template of the site ----
    def test_script(self):
        self.assertEqual(self.open("/sitemap/page.js").data, b"")
        self.assertEqual(self.open("/sitemap/v/filmaaaa11.json", Origin="https://film.test").status_code, 404)
        self.set(search={"on": True})
        with patch.dict(os.environ, TASMA_DOMAIN="yashirin-panel.test", TASMA_HTTPS="1", TASMA_VIDEO_DOMAIN="cdn.test", TASMA_VIDEO_HTTPS="1"):
            r = self.open("/sitemap/page.js")
            js = r.get_data(as_text=True)
            self.assertEqual(r.mimetype, "application/javascript")
            self.assertNotIn("{{", js)
            self.assertNotIn("yashirin", js, "viewers must not learn the address of the panel")
            self.assertIn('base = "https://cdn.test", ours = %s' % sorted((seo.short("cdn.test"), seo.short("yashirin-panel.test"))), js)
            r = self.open("/sitemap/v/filmaaaa11.json", Origin="https://www.film.test")
            self.assertEqual((r.status_code, r.headers["Access-Control-Allow-Origin"]), (200, "https://www.film.test"))
            p = dict(Props(r.json["html"]).found)
            self.assertEqual((p["name"], p["embedUrl"]), ("Tog‘lar & \"vodiy\" <1>", "https://cdn.test/v/filmaaaa11"))
            self.assertEqual(self.open("/sitemap/s/serialcc11.json", Origin="https://film.test").status_code, 200)
        for path, origin in (("/v/filmaaaa11", "https://begona.test"), ("/v/filmaaaa11", None), ("/v/yoq", "https://film.test"), ("/x/filmaaaa11", "https://film.test")):
            r = self.open("/sitemap%s.json" % path, **({"Origin": origin} if origin else {}))
            self.assertEqual(r.status_code, 404, (path, origin))
        self.assertNotIn("Access-Control-Allow-Origin", self.open("/sitemap/v/filmaaaa11.json", Origin="https://begona.test").headers)
        d = self.boss.get("/api/search", headers={"X-Panel": "1"}).json
        self.assertTrue(d["script"].endswith("/sitemap/page.js") and d["sites"][0]["asked"] > 1e9)

    # ---- playback in the results of Yandex ----
    def test_yandex_results(self):
        self.set(search={"on": True}, ads={"yandex": {"on": False}, "vast": {"on": True, "url": "https://ads.test/v", "pre": 3, "mid": 2}, "gap": 300})
        cfg = lambda r: json.loads(re.search(r"window\.CFG=(.*?);</script>", r.get_data(as_text=True))[1])
        self.assertEqual(self.open("/s/serialcc11", Referer="https://yastatic.net/").status_code, 403)
        self.set(search={"yandex": True})
        for host, code in (("yastatic.net", 200), ("ya.ru", 200), ("yandex.uz", 200), ("evil-ya.ru", 403), ("ya.ru.evil.test", 403)):
            self.assertEqual(self.open("/s/serialcc11", Referer="https://%s/" % host).status_code, code, host)
        r = self.open("/s/serialcc11", Referer="https://yastatic.net/")
        self.assertIn("https://ya.ru https://*.ya.ru https://yastatic.net", r.headers["Content-Security-Policy"])
        self.assertEqual((cfg(r)["guest"], cfg(r)["look"]["next"], cfg(r)["roll"]["few"]), (True, False, True))
        own = cfg(self.open("/s/serialcc11", Referer="https://film.test/serial/2.html"))
        self.assertEqual((own.get("guest"), own["look"]["next"], own["roll"]["few"]), (None, True, False))
        self.set(search={"on": False})
        self.assertEqual(self.open("/s/serialcc11", Referer="https://yastatic.net/").status_code, 403)


if __name__ == "__main__":
    unittest.main()
