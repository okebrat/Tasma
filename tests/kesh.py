"""Node diski o'zi bo'shaydi: eski versiyali haqiqiy panel va node, film keshda to'plangan, keyin yangilanadi. Docker konteynerlari: panel, n1.

    python3 tests/kesh.py https://video.tasma.test PAROL

/root/yangi - shu commitning o'zi, faqat bir soat o'rniga bir daqiqa yozilgan: qolgan hammasi haqiqiysidek.
"""
import functools
import http.server
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.parse

import e2e
from e2e import BASE, TIME, WORK, check, make, wait
from playwright.sync_api import sync_playwright

VIDEO, NODE = "cdn.tasma.test", "n1.tasma.test"
WAS = "%s-%s" % (os.environ.get("OLD", "eski"), os.environ.get("OS", ""))


def sh(box, cmd, ok=True):
    r = subprocess.run(["docker", "exec", box, "bash", "-c", cmd], capture_output=True, text=True)
    if ok and r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:], flush=True)
    return r


def main():
    names = ["Nusxasi.Bor.Film.mkv", "Faqat.Kesh.Film.mkv"]
    films = [make(names[0], 60, [("uzb", 440)], "1280x720"), make(names[1], 600, [("uzb", 880)], "1280x720")]
    rules = ["MAP %s %s" % (h, socket.gethostbyname(h)) for h in [BASE.split("/")[2], VIDEO, NODE]]
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WORK)
    handler.func.log_message = lambda *a: None
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 9000), handler).serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=e2e.CHROME, args=["--host-resolver-rules=" + ", ".join(rules + ["MAP *.test 127.0.0.1"]),
                                    "--autoplay-policy=no-user-gesture-required", "--no-proxy-server"])
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 420, "height": 900})
        page = ctx.new_page()
        page.on("dialog", lambda d: d.accept())

        def enter():
            page.goto(BASE + "/?lang=uz")
            if page.locator("input[type=password]").count():
                page.fill("input[type=password]", e2e.PASSWORD)
                page.click("button")
            page.wait_for_selector("#nav")
        enter()

        def api(method, path, data=None):
            return page.evaluate("""async ([m, u, d]) => { const r = await fetch(u, {method: m,
                headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: d ? JSON.stringify(d) : undefined});
                return r.json(); }""", [method, path, data])
        api("PATCH", "/api/settings", {"player_lang": "uz"})
        api("POST", "/api/domains", {"domain": "film.test"})

        # ---- node paneldagi buyruq bilan ulanadi
        page.click("#nav >> text=Serverlar")
        wait(lambda: page.locator("#nodes .node").count(), 10)
        page.click("text=Server qo‘shish")
        page.fill("#addnode input >> nth=0", NODE)
        page.click("#addnode button")
        page.wait_for_selector("#command textarea")
        r = sh("n1", "set -o pipefail; " + page.input_value("#command textarea"))
        check("node o‘rnatildi (%s)" % WAS, r.returncode == 0 and "✗" not in r.stdout, r.stdout[-900:] + r.stderr[-900:])
        page.click("text=Yopish >> nth=0")

        # ---- birinchi film node'ga to'liq ko'chadi, ikkinchisi faqat kesh orqali uzatiladi
        def upload(path):
            had = {v["id"] for v in api("GET", "/api/state")["videos"]}
            page.click("#nav >> text=Videolar")
            with page.expect_file_chooser() as fc:
                page.click("text=Video yuklash")
            fc.value.set_files(path)
            return wait(lambda: next((v["id"] for v in api("GET", "/api/state")["videos"] if v["id"] not in had), None), 60)
        ready = lambda vid: wait(lambda: any(v["id"] == vid and v["status"] == "ready" for v in api("GET", "/api/state")["videos"]), 420, 2)
        kept = upload(films[0])
        ready(kept)
        where = lambda vid: [x["state"] for x in api("GET", "/api/videos/%s/copies" % vid)["copies"]]
        check("to‘liq nusxa node’ga ko‘chdi", wait(lambda: where(kept) == ["ready"], 120, 2), where(kept))
        seen = upload(films[1])
        api("POST", "/api/videos/%s/copies" % seen, {"hold": True})
        ready(seen)
        time.sleep(12)
        check("ikkinchi filmning to‘liq nusxasi yo‘q", where(seen) == [], where(seen))

        def viewer(vid):
            with open(os.path.join(WORK, vid + ".html"), "w") as f:
                f.write('<!doctype html><body style="margin:0"><iframe src="https://%s/v/%s" allow="autoplay" style="width:100%%;height:560px;border:0"></iframe>' % (VIDEO, vid))
            c = browser.new_context(ignore_https_errors=True, viewport={"width": 1000, "height": 600})
            pg = c.new_page()
            pg.seg, pg.cache, pg.errs = [], [], []
            pg.on("response", lambda r: (pg.seg.append(r.url), pg.cache.append(r.headers.get("x-cache"))) if ".ts" in r.url and r.status == 200 else None)
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            pg.goto("http://film.test:9000/%s.html" % vid)
            fr = wait(lambda: next((f for f in pg.frames if f != pg.main_frame and "/v/" in f.url), None), 10)
            t = time.time()
            fr.click("#big")
            wait(lambda: fr.evaluate(TIME) > 0.1, 40, 0.02)
            pg.first = time.time() - t
            return pg, fr
        files = lambda: int(sh("n1", "find /var/lib/tasma/cache -type f | wc -l").stdout)
        taken = lambda: int(sh("n1", "du -sk /var/lib/tasma/cache | cut -f1").stdout)
        copy = lambda: sh("n1", "cd /var/lib/tasma/hls/%s && find . -type f | sort | xargs sha256sum | sha256sum; find . -name '*.ts' | wc -l" % kept).stdout
        conf = lambda: sh("n1", "grep proxy_cache_path /etc/nginx/sites-enabled/tasma").stdout

        def whole(f):                                    # filmni boshidan oxirigacha ko'rib chiqqan tomoshabindan qoladigan bo'laklar
            d = ctx.request.get("https://%s/play/v/%s/%s?w=toliq&t=%s" % (VIDEO, seen, seen, urllib.parse.quote(f.evaluate("() => CFG.token")))).json()
            names = re.findall(r"^[^#\s]+\.ts$", ctx.request.get(d["base"] + "/v720/index.m3u8").text(), re.M)
            return sum(ctx.request.get("%s/v720/%s" % (d["base"], x)).status == 200 for x in names)
        a, fa = viewer(seen)
        wait(lambda: a.seg, 30)
        check("film node keshidan", NODE in a.seg[0], a.seg[:1])
        pieces = whole(fa)
        full, size, mine = files(), taken(), copy()
        check("film keshda to‘liq to‘plandi: %d fayl, %d MB" % (full, size / 1024), pieces >= 50 and full >= pieces, (pieces, full))
        check("eski versiya: 14 kun", "inactive=14d" in conf() and "min_free" not in conf(), conf())
        time.sleep(75)                                         # nginx papkani birinchi marta o'qib bo'lsin: haqiqiy serverda u ancha oldin o'qib bo'lgan
        check("eski versiyada hech narsa o‘chmaydi", files() >= full, files())

        # ---- yangilash: film ko'rilayotgan paytda
        t = time.time()
        r = sh("n1", "tasma update /root/yangi")
        check("node yangilandi", r.returncode == 0 and "Updated: " in r.stdout, r.stdout[-900:])
        check("sozlama yangi", "keys_zone=tasma_film:50m" in conf() and "inactive=60s" in conf() and "inactive=14d" not in conf(), conf())
        old = sh("n1", "nginx -v 2>&1").stdout
        check("diskda 1 GB zaxira (%s)" % old.strip(), ("min_free=1g" in conf()) != ("/1.18." in old), conf())
        check("yangilanish keshni yo‘qotmadi", files() >= full * 0.95, (files(), full))
        line = []
        while time.time() < t + 260 and (not line or line[-1][1] > full * 0.45):
            line.append((round(time.time() - t), files(), round(fa.evaluate(TIME))))
            time.sleep(5)
        line.append((round(time.time() - t), files(), round(fa.evaluate(TIME))))
        print("  soniya, kesh fayllari, film vaqti:", *line, sep="\n    ", flush=True)
        check("keraksiz bo‘laklar o‘chdi, bitta tomoshabinniki qoldi", 0 < line[-1][1] < full * 0.45, line[-1])
        t, was = time.time(), fa.evaluate(TIME)
        time.sleep(15)
        check("ko‘rayotgan odamda film to‘xtamadi", fa.evaluate(TIME) > was + 12 and not fa.locator("#note:visible").count() and not a.errs, (was, fa.evaluate(TIME), a.errs))
        a.context.close()
        gone = time.time()
        empty = wait(lambda: files() == 0, 150, 3)
        check("hech kim qolmagach, kesh %d soniyada butunlay bo‘shadi: %d MB → %d KB" % (time.time() - gone, size / 1024, taken()), empty and taken() < 3000, (files(), taken()))
        check("to‘liq nusxaga tegilmadi", copy() == mine and where(kept) == ["ready"], (copy(), mine, where(kept)))

        # ---- panel ham yangilanadi, keyin bo'shagan film yana ochiladi
        r = sh("panel", "tasma update /root/yangi")
        check("panel yangilandi", r.returncode == 0 and "Updated: " in r.stdout, r.stdout[-900:])
        enter()
        page.click("#nav >> text=Serverlar")
        check("“Serverlar” sahifasida node ishlayapti", wait(lambda: NODE in page.inner_text("#nodes") and api("GET", "/api/nodes")["nodes"][0]["online"], 40), page.inner_text("#nodes"))
        b, fb = viewer(seen)
        check("bo‘shagan film yana ochildi", wait(lambda: fb.evaluate(TIME) > 3, 40) and NODE in b.seg[0] and b.cache[0] == "MISS", (b.seg[:1], b.cache[:3]))
        d, fd = viewer(seen)
        check("keyingi tomoshabin keshdan oldi", wait(lambda: fd.evaluate(TIME) > 3, 40) and d.cache[0] == "HIT", d.cache[:3])
        print("  film boshlanishi: keshsiz %.2f s, keshdan %.2f s" % (b.first, d.first), flush=True)
        k, fk = viewer(kept)
        check("to‘liq nusxadan ham ochiladi", wait(lambda: fk.evaluate(TIME) > 3, 40) and NODE in k.seg[0] and k.cache[0] is None, (k.seg[:1], k.cache[:3]))
        check("player xatosiz", not b.errs + d.errs + k.errs, b.errs + d.errs + k.errs)
        [x.context.close() for x in (b, d, k)]

        # ---- server o'chib yonsa ham eski bo'laklar qolib ketmaydi
        check("keshda yana bo‘lak bor", files() > 3, files())
        sh("n1", "systemctl stop nginx; systemctl start nginx")
        check("nginx qayta ishga tushgach ham kesh bo‘shadi", wait(lambda: files() == 0, 200, 3), files())

        # ---- disk to'lay deb qolsa: kesh uni oxirigacha to'ldirmaydi, film esa ochiladi
        room = lambda: int(sh("n1", "df -Pm /var/lib/tasma | awk 'NR==2{print $4}'").stdout)
        check("sinov diski alohida", room() < 6000, room())
        sh("n1", "fallocate -l %dM /var/lib/tasma/toldiruvchi" % (room() - 450))
        e, fe = viewer(seen)
        check("disk deyarli to‘la: film ochildi", wait(lambda: fe.evaluate(TIME) > 3, 40) and not fe.locator("#note:visible").count(), e.seg[:1])
        check("kesh diskni to‘ldirmadi", wait(lambda: files() <= 3, 20) and room() > 430, (files(), room()))
        sh("n1", "rm /var/lib/tasma/toldiruvchi")
        check("player xatosiz", not e.errs, e.errs)
        check("node sog‘lom", sh("n1", "tasma test").returncode == 0)
        browser.close()
    print("\n%d ta o‘tdi, %d ta xato" % (len(e2e.passed), len(e2e.failed)))
    sys.exit(1 if e2e.failed or not e2e.passed else 0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        check("sinov oxirigacha bormadi", False, e)
        raise
