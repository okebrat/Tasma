"""Compare live counters with all four history ranges using artificial traffic.

Run with python3 tests/stats1351.py -v. The mobile check uses Playwright WebKit.
No panel address, actual viewers, server logs or external network are needed.
"""

from contextlib import contextmanager
import datetime as dt
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch

import seo23
from search import app, c
import cluster
import stats

DAY = int(dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc).timestamp())
NOW = DAY + 86400 - 30  # 04:59:30 on January 2 in Tashkent
RANGES = {
    "1h": (60, 54, 20, "bir daqiqa"),
    "24h": (900, 240, 200, "15 daqiqa"),
    "7d": (7200, 212, 200, "2 soat"),
    "30d": (21600, 156, 200, "6 soat"),
}


def history(db):
    # 8 quarters averaging 212 Mbit/s followed by 16 averaging 128.
    # All 24 quarters together average 156. One minute has 200 viewers.
    quarters = [240] + [208] * 7 + [128] * 16
    rows = [(DAY + 43200 + i * 60, quarters[i // 15] * 7_500_000, 200 if i == 75 else 90)
            for i in range(360)]
    rows += [(DAY + 82800 + i * 60, (54 if i == 28 else 32) * 7_500_000, 20 if i == 9 else 12)
             for i in range(59)]
    db.executemany("INSERT INTO stats_total(t,bytes,viewers) VALUES(?,?,?)", rows)
    return sum(row[1] for row in rows)


def live(db):
    def source(name, mbps, people):
        col = stats.Collector()
        for i in range(people):
            col.feed(f"{NOW - 3} filmaaaa11 p{name}{i} ping 0 0.01 204", NOW)
        col.feed(f"{NOW - 2} filmaaaa11 p{name}0 00000.ts {mbps * 2_500_000} 1 200", NOW)
        return col.live(NOW)

    local = dict(source("m", 2, 1), tx=2_500_000, rx=50_000)
    remote = source("n", 38, 11)
    db.execute("INSERT INTO nodes(id,name,url,state,created,seen,live,info) VALUES(?,?,?,?,?,?,?,?)",
               ("demo", "Demo", "https://node.test", "active", NOW - 1, NOW,
                json.dumps(remote), json.dumps({"https": True})))
    db.execute("INSERT INTO checks(node,data) VALUES(?,?)", ("demo", json.dumps({"v": 6_000_000_000})))
    total = cluster.merge(local, db.execute("SELECT * FROM nodes").fetchall(), {}, NOW)
    Path(c.RUN_STATS, "live.json").write_text(json.dumps(total))


@contextmanager
def clock_at(at):
    # The panel and cluster both need the same time. Leave Flask's clock alone.
    with patch.object(app, "time", wraps=time) as clock, patch.object(cluster, "time", clock):
        clock.time.return_value = at
        yield


class History(seo23.Local):
    def request(self, path, at=NOW):
        with clock_at(at):
            response = self.boss.get(path)
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_same_bytes_different_averages(self):
        total = history(self.db)
        for name, (step, bandwidth, viewers, _) in RANGES.items():
            with self.subTest(period=name):
                data = self.request("/api/stats/history?range=" + name)
                points = data["points"]
                self.assertEqual(data["step"], step)
                self.assertEqual(max(p[1] for p in points), bandwidth * 1_000_000)
                self.assertEqual(max(p[2] for p in points), viewers)
                if name != "1h":
                    self.assertEqual(sum(p[3] for p in points), total)
                for start, bps, _, size in points:
                    if start + step <= NOW:
                        self.assertEqual(bps, size * 8 // step)
                print(name, "step", step, "peak average", bandwidth, "viewers", viewers, flush=True)

    def test_live_panel_and_node(self):
        live(self.db)
        for name in RANGES:
            self.request("/api/stats/history?range=" + name)
            item = self.request("/api/stats")
            self.assertEqual((item["nodes"], item["capacity"]), (1, 6000))
            now = item["live"]
            self.assertEqual((now["viewers"], now["bps"], now["tx"]), (12, 40_000_000, 2_500_000))
            self.assertEqual(now["main"]["bps"] + now["nodes"]["demo"]["bps"], now["bps"])

    def test_last_interval_has_unflushed_seconds(self):
        # Characterise today's partial point, not a target for future versions.
        # Two complete minutes at 40 Mbit/s. The writer has not saved minute three.
        for i in (0, 60):
            stats.save(self.db, {"bytes": 300_000_000, "peak": 12}, {}, DAY + i)
        path = "/api/stats/history?range=24h"
        self.assertLess(self.request(path, DAY + 119)["points"][-1][0], DAY)
        for elapsed, expected in ((120, 40), (150, 32)):
            last = self.request(path, DAY + elapsed)["points"][-1]
            self.assertEqual(last, [DAY, expected * 1_000_000, 12, 600_000_000])
        for i in range(120, 900, 60):
            stats.save(self.db, {"bytes": 300_000_000, "peak": 12}, {}, DAY + i)
        self.assertEqual(self.request(path, DAY + 900)["points"][-1][1], 40_000_000)


class Mobile(seo23.Local):
    @classmethod
    def setUpClass(cls):
        import web23 as w

        cls.static = w.Web.static
        w.Web.setUpClass.__func__(cls)

    def test_period_switches(self):
        from playwright.sync_api import expect
        import mobile255
        import web23 as w

        history(self.db)
        live(self.db)
        c.set_setting(self.db, "lang", "uz")

        def serve(route, url):
            if url.path in ("/api/stats", "/api/stats/history"):
                with clock_at(NOW):
                    return mobile255.Panel.serve(self, route, url)
            return mobile255.Panel.serve(self, route, url)

        page = w.Web.page(self, "webkit", serve, is_mobile=True, has_touch=True,
                          timezone_id="Asia/Tashkent", viewport={"width": 390, "height": 844})
        page.goto(w.CDN + "/#statistika")
        page.set_default_timeout(15000)
        ends = {"1h": "04:58", "24h": "04:45", "7d": "2-yan", "30d": "1-yan"}
        for name, (_, channel, peak, label) in RANGES.items():
            page.locator(f".charts button[data-r='{name}']").tap()
            expect(page.locator(".charts > p")).to_contain_text(label, timeout=15000)
            expect(page.locator(".charts figure .read b").first).to_contain_text(str(channel))
            expect(page.locator(".charts figure .read b").last).to_have_text(str(peak))
            expect(page.locator(".figs [data-k=n]")).to_have_text("12")
            expect(page.locator(".figs [data-k=bps]")).to_contain_text("40")
            expect(page.locator(".figs [data-s=bps]")).to_contain_text("1%")
            width = page.locator(".figs .meter i").evaluate("el => parseFloat(el.style.width)")
            self.assertAlmostEqual(width, 100 * 40 / 6000, places=4)
            expect(page.locator("#net")).to_contain_text("2,5")
            end = page.locator(".charts .plot.video svg text").last.text_content()
            self.assertEqual(end, ends[name])
            print(name, "last time label", end, flush=True)
            self.assertLessEqual(page.evaluate("document.body.scrollWidth - innerWidth"), 1)
        page.locator(".charts summary").tap()
        expect(page.locator(".charts table tr").nth(1)).to_contain_text("1-yan 23:00")
        page.close()


if __name__ == "__main__":
    unittest.main()
