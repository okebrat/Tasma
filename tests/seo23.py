"""Offline Flask and SQLite checks. Run from the checkout with python3 tests/seo23.py -v."""

import ipaddress
import json
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

import search as fixture
from search import NS, app, seo

PAGE = "https://film.test/watch?a=1&b=2"
FILM = "/v/filmaaaa11"
MAP = "/sitemap/film.test.xml"


class Local(unittest.TestCase):
    put = fixture.Search.put
    fail_dns = fixture.Search.fail_dns
    set = fixture.Search.set
    open = fixture.Search.open

    def setUp(self):
        fixture.Search.setUp(self)
        self.put(app, "server_ip", lambda: "")
        self.put(seo.socket, "getaddrinfo", self.no_network)
        self.put(seo.socket, "gethostbyaddr", self.no_network)

    @staticmethod
    def no_network(*args, **kwargs):
        raise AssertionError("Unexpected DNS call")


class Checks(Local):
    def test_off_then_on_then_off(self):
        def sample():
            out = []
            for path in (FILM, "/s/serialcc11"):
                for ip in ("1.1.1.1", "192.0.2.33"):
                    for who in ("viewer", fixture.GOOGLE, fixture.YANDEX, "bingbot"):
                        r = self.open(path, ip, who, Referer=PAGE)
                        self.assertEqual(r.status_code, 200 if ip == "1.1.1.1" else 451)
                        out.append((r.status_code, r.headers.get("Content-Security-Policy")))
                        if r.status_code == 200:
                            self.assertIn(b'content="noindex"', r.data)
                            self.assertNotIn(b"VideoObject", r.data)
            self.assertEqual(self.open(MAP).status_code, 404)
            self.assertEqual(self.open("/sitemap/page.js").data, b"")
            self.assertEqual(
                self.open("/sitemap" + FILM + ".json", Origin="https://film.test").status_code, 404
            )
            self.assertEqual(self.open(FILM + ".jpg").status_code, 302)
            self.assertFalse(self.lookups)
            return out

        self.set(geo={"mode": "only", "list": ["UZ"]})
        before = sample()
        self.assertFalse(self.db.execute("SELECT * FROM pages").fetchall())
        self.set(search={"on": True, "yandex": True})
        self.open(FILM, Referer=PAGE)
        self.assertTrue(self.open("/sitemap/page.js").data)
        self.set(search={"on": False})
        rows = self.db.execute("SELECT * FROM pages").fetchall()
        self.assertTrue(rows)
        self.assertEqual(before, sample())
        self.assertEqual(rows, self.db.execute("SELECT * FROM pages").fetchall())

    def test_dns(self):
        self.set(search={"on": True}, geo={"mode": "only", "list": ["UZ"]})
        for i, (agent, host) in enumerate(
            zip(
                ("Googlebot", "YandexBot", "Bingbot"),
                ("crawl.googlebot.com", "crawl.yandex.net", "crawl.search.msn.com"),
            ),
            1,
        ):
            for ip in ("192.0.2." + str(i), "2001:db8::" + str(i)):
                with self.subTest(agent=agent, ip=ip):
                    for ptr, address in [("crawler.invalid", ip), (host, "192.0.2.254")]:
                        seo.seen.clear()
                        with (
                            patch.object(seo, "names_of", return_value=ptr),
                            patch.object(seo, "addresses_of", return_value={ipaddress.ip_address(address)}),
                        ):
                            self.assertFalse(seo.robot(ip, agent))
                            self.assertEqual(self.open(FILM, ip, agent, Referer=PAGE).status_code, 451)
                    seo.seen.clear()
                    with (
                        patch.object(seo, "names_of", return_value=host),
                        patch.object(seo, "addresses_of", return_value={ipaddress.ip_address(ip)}),
                    ):
                        self.assertTrue(seo.robot(ip, agent))

    def test_busy(self):
        self.set(search={"on": True}, geo={"mode": "only", "list": ["UZ"]})
        entered, release = threading.Event(), threading.Event()

        def delayed(ip):
            self.lookups.append(ip)
            entered.set()
            release.wait(8)
            raise TimeoutError()

        self.put(seo, "names_of", delayed)

        def request(n):
            with app.app.test_client() as client:
                return client.get(
                    FILM,
                    headers={
                        "X-Real-IP": f"192.0.2.{n}",
                        "User-Agent": "Googlebot",
                        "Host": "cdn.test",
                        "Referer": PAGE,
                    },
                ).status_code

        def panel():
            start = time.monotonic()
            for _ in range(5):
                self.assertEqual(self.boss.get("/").status_code, 200)
                self.assertEqual(self.boss.get("/api/state", headers={"X-Panel": "1"}).status_code, 200)
            return round(time.monotonic() - start, 3)

        panel()
        base = panel()
        with ThreadPoolExecutor(8) as pool:
            first = pool.submit(request, 1)
            try:
                self.assertTrue(entered.wait(3))
                dns_only = panel()
                others = [pool.submit(request, i) for i in range(2, 34)]
                elapsed = panel()
                self.assertEqual([f.result(timeout=4) for f in others], [451] * 32)
                self.assertFalse(first.done())
                self.assertEqual(len(self.lookups), 1)
                print(
                    "5 panel+state pairs: baseline",
                    base,
                    "s; DNS only",
                    dns_only,
                    "s; DNS + 32",
                    elapsed,
                    "s",
                )
            finally:
                release.set()
            self.assertEqual(first.result(), 451)
        self.assertFalse(seo.busy.locked())

    def test_xml(self):
        self.set(search={"on": True}, geo={"mode": "except", "list": ["US", "DE"]})
        title = "Kino <&> ' \" 🍊 O‘Z"
        self.db.execute(
            "UPDATE videos SET title=?,about=?,geo=? WHERE id='filmaaaa11'",
            (title, title + "\x02", json.dumps({"mode": "only", "list": ["UZ", "KZ"]})),
        )
        for path in (FILM, "/s/serialcc11"):
            self.open(path, Referer=PAGE)

        def read():
            r = self.open(MAP)
            self.assertEqual((r.status_code, r.mimetype), (200, "application/xml"))
            return ET.fromstring(r.data)

        root = read()
        self.assertEqual(root.findtext("s:url/s:loc", namespaces=NS), PAGE)
        entries = root.findall(".//v:video", NS)
        self.assertEqual(len(entries), 2)
        self.assertEqual(
            {(x.get("relationship"), x.text) for x in root.findall(".//v:restriction", NS)},
            {("allow", "UZ KZ"), ("deny", "US DE")},
        )
        for field in ("title", "description"):
            self.assertIn(title, [v.findtext("v:" + field, namespaces=NS) for v in entries])
        self.db.execute("DELETE FROM episodes")
        self.assertEqual(len(read().findall(".//v:video", NS)), 1)
        self.assertEqual(
            self.boss.delete("/api/videos/filmaaaa11", headers={"X-Panel": "1"}).status_code, 200
        )
        self.assertFalse(list(read()))

    def test_long_words(self):
        """The longest description, of the characters that take the most room, in every video: a map still fits in 50 MB."""
        self.set(search={"on": True})
        n = app.seo.PART + 1
        for sign in ('"', "&", "'", "\U0001f3ac", "<"):
            self.db.execute("BEGIN")
            self.db.execute("DELETE FROM videos WHERE id LIKE 'v0%'")
            self.db.execute("DELETE FROM pages WHERE ident LIKE 'v0%'")
            self.db.executemany(
                "INSERT INTO videos(id,title,about,filename,size,status,created,version,duration) VALUES(?,?,?,'a.mp4',1,'ready',1767225600,1,30)",
                ((f"v{i:08}", sign * 200, sign * 4000) for i in range(n)),
            )
            self.db.executemany(
                "INSERT INTO pages(kind,ident,url,site,hits,seen) VALUES('v',?,?,'film.test',1,1)",
                ((f"v{i:08}", f"https://film.test/{i}?" + "&a" * 480) for i in range(n)),
            )
            self.db.execute("COMMIT")
            r = self.open("/sitemap/film.test/1.xml")
            self.assertEqual(r.status_code, 200)
            self.assertLess(len(r.data), 50_000_000, repr(sign))
            first = ET.fromstring(r.data).find(".//v:video", NS)
            self.assertEqual(first.findtext("v:description", namespaces=NS), sign * 2048)
            print("XML", repr(sign), len(r.data), "bytes")

    def test_large(self):
        self.set(search={"on": True})
        n = 50001
        self.db.execute("BEGIN")
        self.db.executemany(
            "INSERT INTO videos(id,title,filename,size,status,created,version,duration) "
            "VALUES(?,?,'a.mp4',1,'ready',1767225600,1,30)",
            ((f"v{i:08}", str(i)) for i in range(n)),
        )
        self.db.executemany(
            "INSERT INTO pages(kind,ident,url,site,hits,seen) VALUES('v',?,?,'film.test',1,1)",
            ((f"v{i:08}", f"https://film.test/{i}") for i in range(n)),
        )
        self.db.execute("COMMIT")
        start, ids, size = time.monotonic(), [], 0

        def read(path):
            r = self.open(path)
            self.assertEqual((r.status_code, r.mimetype), (200, "application/xml"))
            self.assertLess(len(r.data), 50 << 20)
            return ET.fromstring(r.data), len(r.data)

        root, _ = read(MAP)
        self.assertEqual(root.tag, "{%s}sitemapindex" % NS["s"])
        maps = [urlsplit(x.text) for x in root.findall("s:sitemap/s:loc", NS)]
        self.assertGreater(len(maps), 1)
        for u in maps:
            # Google reads only the maps that lie on the same host, in the folder of the index or deeper
            self.assertEqual(u.netloc, urlsplit(root.findtext("s:sitemap/s:loc", namespaces=NS)).netloc)
            self.assertTrue(u.path.startswith("/sitemap/"))
            part, n_bytes = read(u.path)
            size += n_bytes
            self.assertLessEqual(len(part.findall("s:url", NS)), 50000)
            ids += [x.text for x in part.findall(".//v:player_loc", NS)]
        print("XML", len(maps), "maps", size, "bytes", len(set(ids)), "unique videos in", round(time.monotonic() - start, 2), "s")
        self.assertEqual((len(ids), len(set(ids))), (n, n), "a video is lost or repeated")
        for bad in ("/sitemap/film.test/0.xml", "/sitemap/film.test/%d.xml" % (len(maps) + 1), "/sitemap/other.test/1.xml"):
            self.assertEqual(self.open(bad).status_code, 404, bad)
        # a new video goes to the end, the others stay in their maps
        first = self.open(maps[0].path).data
        self.db.execute("INSERT INTO videos(id,title,filename,size,status,created,version,duration) VALUES('a00000000','new','a.mp4',1,'ready',1767225600,1,30)")
        self.open("/v/a00000000", Referer="https://film.test/new.html")
        self.assertEqual(self.open(maps[0].path).data, first)
        self.assertIn(b"a00000000", self.open(maps[-1].path).data)


if __name__ == "__main__":
    unittest.main()
