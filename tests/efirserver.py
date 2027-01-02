"""Jonli efir haqiqiy serverda: RTSP, RTMP, SRT, HLS va UDP manbalar, haqiqiy hls.js, node, uzilishlar. Docker konteynerlari: panel, n1, manba (MediaMTX).

    python3 tests/efirserver.py https://video.tasma.test PAROL
"""
import functools
import http.server
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time

os.environ.setdefault("CHROME", "/usr/bin/google-chrome")
import e2e
from e2e import BASE, TIME, WORK, check, wait
from playwright.sync_api import sync_playwright

VIDEO, NODE, SITE = "cdn.tasma.test", "n1.tasma.test", "http://film.test:9000"
HOST = "203.0.113.1"                                           # sinov mashinasining o'zi: HLS manba shu yerda


def sh(box, cmd, ok=True):
    r = subprocess.run(["docker", "exec", box, "bash", "-c", cmd], capture_output=True, text=True)
    if ok and r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:], flush=True)
    return r


kids = {}


def cast(name, out, hz=440, video=("-c:v", "libx264", "-preset", "ultrafast", "-g", "50", "-bf", "2", "-b:v", "900k"), size="640x360", audio=("-c:a", "aac", "-ac", "2")):
    """Manba: uzilsa, o'zi qayta boshlanadi. Tasvirda manbaning nomi o'rniga ovoz balandligi farq qiladi."""
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-re", "-f", "lavfi", "-i", "testsrc2=s=%s:r=25" % size, "-f", "lavfi", "-i", "sine=%d:r=48000" % hz, *video, "-pix_fmt", "yuv420p", *audio, *out]
    kids[name] = subprocess.Popen(["bash", "-c", 'while true; do "$@"; sleep 1; done', "x"] + cmd, start_new_session=True)


def cut(name):
    p = kids.pop(name, None)
    if p:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()


class Files(http.server.SimpleHTTPRequestHandler):
    seen = []
    log_message = lambda *a: None

    def do_GET(self):
        if self.path.startswith("/yopiq/"):
            Files.seen.append((self.headers.get("User-Agent"), self.headers.get("Referer")))
            if self.headers.get("User-Agent") != "MeningTV/1":
                return self.send_error(403)
            self.path = "/hls" + self.path[6:]
        return super().do_GET()


# Player ichidan: qancha vaqt tasvir qimirlamadi (qotish) va vaqt qayerga sakradi
WATCH = """(() => { const w = window.__w = {still: 0, max: 0, last: -1}; setInterval(() => { const v = document.getElementById('video'); if (!v) return;
    if (v.paused || !v.currentTime) { w.last = -1; w.still = 0; return; } if (Math.abs(v.currentTime - w.last) > 0.01) w.still = 0; else w.max = Math.max(w.max, w.still += 0.2); w.last = v.currentTime; }, 200); })()"""


def main():
    for port, root in ((9000, WORK), (9100, WORK)):
        threading.Thread(target=http.server.ThreadingHTTPServer(("0.0.0.0", port), functools.partial(Files, directory=root)).serve_forever, daemon=True).start()
    os.makedirs(WORK + "/hls")
    cast("rtsp", ["-f", "rtsp", "-rtsp_transport", "tcp", "rtsp://manba:8554/kamera"], 300)
    cast("rtmp", ["-f", "rtsp", "-rtsp_transport", "tcp", "rtsp://manba:8554/studiya"], 400)
    cast("srt", ["-f", "rtsp", "-rtsp_transport", "tcp", "rtsp://manba:8554/uzoq"], 500)
    hls = lambda n: ["-f", "hls", "-hls_time", "2", "-hls_list_size", "6", "-hls_flags", "delete_segments+omit_endlist", "%s/hls/%s.m3u8" % (WORK, n)]
    cast("hls", hls("a"), 600, size="1280x720")
    cast("zaxira", hls("b"), 900, size="1280x720")
    cast("hevc", hls("h"), 700, video=("-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "log-level=none:keyint=50:min-keyint=50", "-tag:v", "hvc1"), audio=("-c:a", "ac3", "-ac", "6"))
    cast("udp", ["-f", "mpegts", "udp://%s:5000?pkt_size=1316" % socket.gethostbyname("panel")], 800)
    # Manbalar bir necha bo'lak yozib olguncha: aks holda birinchi tekshiruv bo'sh ro'yxatga tushib qolishi mumkin
    wait(lambda: all(len([x for x in os.listdir(WORK + "/hls") if x.startswith(n) and x.endswith(".ts")]) >= 2 for n in ("a", "b", "h")), 60, 1)

    ports = lambda: sh("panel", "ss -Hlntu | grep -E ':(1935|8890|8189|8554|8889|9997) ' | awk '{print $1,$5}'", False).stdout.split("\n")[:-1]

    with sync_playwright() as p:
        rules = ["MAP %s %s" % (h, socket.gethostbyname(h)) for h in (BASE.split("/")[2], VIDEO, NODE)]
        browser = p.chromium.launch(executable_path=e2e.CHROME, args=["--host-resolver-rules=" + ", ".join(rules + ["MAP *.test 127.0.0.1"]), "--autoplay-policy=no-user-gesture-required", "--no-proxy-server",
            "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--ignore-certificate-errors",
            "--unsafely-treat-insecure-origin-as-secure=" + SITE])          # haqiqiy saytlar https: P2P faqat shunday sahifa ichida ishlaydi
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 420, "height": 900})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(BASE + "/?lang=uz")
        page.fill("input[type=password]", e2e.PASSWORD)
        page.click("button")
        page.wait_for_selector("#nav")

        def api(method, path, data=None):
            return page.evaluate("""async ([m, u, d]) => { const r = await fetch(u, {method: m, headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: d ? JSON.stringify(d) : undefined});
                return r.json(); }""", [method, path, data])
        api("PATCH", "/api/settings", {"player_lang": "uz"})
        api("POST", "/api/domains", {"domain": "film.test"})
        channels = lambda: {x["title"]: x for x in api("GET", "/api/state")["channels"]}

        shots = os.environ.get("SHOTS")
        # ---- yangi serverda efir bo'limi o'chiq: nima o'rnatilishi aytiladi, rozilikdan keyin server o'zi o'rnatadi
        page.click("#nav >> text=Efir")
        page.wait_for_selector("#liveoffer")
        offer = page.inner_text("#liveoffer")
        check("efir bo'limi o'chiq: ikkala dastur, joy va hamma portlar yozilgan", all(x in offer for x in ("MediaMTX", "60 MB", "LiveKit", "62 MB", "1935", "8890", "8189", "7881", "7882")), offer)
        check("o'chiq paytda serverda dastur, xizmat va port yo'q", sh("panel", "test -e /opt/tasma-mtx || echo yoq", False).stdout.strip() == "yoq"
              and sh("panel", "systemctl is-active tasma-live", False).stdout.strip() != "active" and not ports(), (ports(), sh("panel", "ls /opt; systemctl is-active tasma-live", False).stdout))
        code = page.evaluate("fetch('/api/channels', {method: 'POST', headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: JSON.stringify({title: 'x', sources: [{url: 'push'}]})}).then(r => r.status)")
        check("o'chiq paytda kanal qo'shilmaydi", code == 409, code)
        if shots:
            page.screenshot(path="%s/efir-ochiq-emas.png" % shots, full_page=True)
        page.click("#liveoffer button.main")
        t0 = time.time()
        seen, bar = set(), lambda: page.evaluate("(() => { const b = document.getElementById('livebar'); return b ? [b.querySelector('span').textContent, parseInt(b.querySelector('b').textContent)] : null; })()")
        for _ in range(240):                                   # o'rnatish chizig'i: bosqich nomi va foizi, panel yangilanishidagidek
            x = bar()
            if x:
                seen.add(tuple(x))
                if shots and len(seen) == 2:
                    page.screenshot(path="%s/efir-ornatilyapti.png" % shots)
            elif page.locator("text=Kanal qo‘shish").count():
                break
            time.sleep(0.5)
        steps, took = sorted({t for t, _ in seen}), time.time() - t0
        # Sinov serverida dasturlar oldindan yuklangan bo'ladi va o'rnatish bir-ikki soniyada tugashi mumkin: unda bosqichlar server jurnalidan tekshiriladi
        said = sh("panel", "journalctl -u tasma-live-setup -o cat --no-pager | grep -E '^[0-9]+% '", False).stdout.split("\n")
        order = [x.split(" ", 1)[1] for x in said if x.strip()]
        want = ["Installation started", "Downloading MediaMTX", "Downloading LiveKit", "Downloading the LiveKit browser part", "Opening the ports", "Starting the live service"]
        check("o'rnatishda foizli chiziq: bosqichlar nomi bilan, foiz oshib boradi",
              seen and (len(steps) >= 2 and max(p for _, p in seen) > min(p for _, p in seen) or took < 10 and order[-6:] == want), (sorted(seen), round(took, 1), order))
        check("rozilikdan keyin o'rnatildi va yoqildi", wait(lambda: page.locator("text=Kanal qo‘shish").count() > 0, 240, 1), page.inner_text("main")[:400])
        check("MediaMTX o'rnatildi, efir xizmati ishlayapti", sh("panel", "cat /opt/tasma-mtx/version; systemctl is-active tasma-live", False).stdout.split() == [re.search(r"^MTX=([0-9.]+)", open("deploy/tasma").read(), re.M).group(1), "active"],
              sh("panel", "ls -la /opt/tasma-mtx; systemctl status tasma-live --no-pager | tail -5; journalctl -u tasma-live-setup --no-pager | tail -20", False).stdout)
        lk = lambda: sh("panel", "pgrep -x livekit-server >/dev/null && echo ishlayapti || echo yoq", False).stdout.strip()
        check("LiveKit va uning kutubxonasi ham o'rnatildi, lekin vebinar yo'q paytda ishlamaydi",
              sh("panel", "cat /opt/tasma-livekit/version; test -s /opt/tasma/static/livekit-client.umd.js && echo kutubxona", False).stdout.split() == [re.search(r"^LK=([0-9.]+)", open("deploy/tasma").read(), re.M).group(1), "kutubxona"] and lk() == "yoq",
              sh("panel", "ls -la /opt/tasma-livekit /opt/tasma/static | head -30", False).stdout)

        # ---- paneldan qo'shish: tekshirish, User-Agent, zaxira
        page.click("text=Kanal qo‘shish")
        page.fill("#sheetbody section input >> nth=0", "Asosiy")
        page.fill(".src > input", "http://%s:9100/hls/a.m3u8" % HOST)
        page.click(".src >> text=Tekshirish")
        said = lambda k: page.locator(".src [role=status]").nth(k).inner_text()
        check("tekshirish: manba ochildi", wait(lambda: "720p, H.264, AAC" in said(0), 40), said(0))
        page.click("text=+ Zaxira manba qo‘shish")
        page.locator(".src > input").nth(1).fill("http://%s:9100/yopiq/b.m3u8" % HOST)
        page.locator(".src").nth(1).locator("text=Tekshirish").click()
        check("yopiq manba: sababi aytildi", wait(lambda: "User-Agent" in said(1), 40), said(1))
        page.locator(".src").nth(1).locator("summary").click()
        page.locator(".src").nth(1).locator("details input").nth(0).fill("MeningTV/1")
        page.locator(".src").nth(1).locator("details input").nth(1).fill("https://film.test/kino")
        page.locator(".src").nth(1).locator("text=Tekshirish").click()
        check("User-Agent va Referer bilan ochildi", wait(lambda: "720p" in said(1), 40) and ("MeningTV/1", "https://film.test/kino") in Files.seen, (said(1), Files.seen[-2:]))
        page.click("#sheetbody > .btns >> text=Qo‘shish")
        page.wait_for_selector(".airnow")
        check("panelda “Efirda”", wait(lambda: "Efirda: 720p" in page.inner_text(".airnow"), 40), page.inner_text(".airnow"))
        page.click("text=Yopish >> nth=0")

        # ---- hamma turdagi manbalar
        for title, url, more in (("Kamera", "rtsp://manba:8554/kamera", {}), ("Studiya", "rtmp://manba:1935/studiya", {}), ("SRT", "srt://manba:8890?streamid=read:uzoq", {}), ("UDP", "udp://@:5000", {}),
                                 ("HEVC", "http://%s:9100/hls/h.m3u8" % HOST, {"qualities": [240]}), ("Orqaga", "http://%s:9100/hls/b.m3u8" % HOST, {"back": 30, "qualities": [360]}), ("Yo‘q", "http://%s:9100/yoq.m3u8" % HOST, {})):
            r = api("POST", "/api/channels", dict({"title": title, "sources": [{"url": url}]}, **more))
            check("%s: qo‘shildi" % title, r.get("id"), r)
        for title in ("Asosiy", "Kamera", "Studiya", "SRT", "UDP", "HEVC", "Orqaga"):
            check("%s: efirda" % title, wait(lambda: channels()[title]["on"], 90, 1), {k: channels()[title][k] for k in ("state", "error", "checks")})
        got = channels()
        print({k: [(l["q"], l["fps"], l["copy"]) for l in v["levels"]] for k, v in got.items()}, flush=True)
        check("ishlamaydigan manbaning sababi", got["Yo‘q"]["state"] == "bad" and "hech narsa yo‘q" in got["Yo‘q"]["error"], got["Yo‘q"]["error"])
        check("asl sifat o‘girilmaydi, H.265 esa H.264 ga o‘giriladi", got["Kamera"]["levels"][0]["copy"] and not got["HEVC"]["levels"][0]["copy"] and [l["q"] for l in got["HEVC"]["levels"]] == [360, 240], got["HEVC"]["levels"])
        ids = {k: v["id"] for k, v in got.items()}

        check("qabul qiladigan kanal yo‘q: portlar yopiq", not ports(), ports())

        # ---- tomoshabinlar
        def viewer(title, size=(1000, 600)):
            with open("%s/%s.html" % (WORK, ids[title]), "w") as f:
                f.write('<!doctype html><body style="margin:0"><iframe src="https://%s/v/%s" allow="autoplay" style="width:100%%;height:560px;border:0"></iframe>' % (VIDEO, ids[title]))
            c = browser.new_context(ignore_https_errors=True, viewport={"width": size[0], "height": size[1]})
            pg = c.new_page()
            pg.seg, pg.errs, pg.cache, pg.codes = [], [], [], []

            def note(r):
                if "/hls/" in r.url:
                    pg.codes.append((r.status, r.url.split("/", 7)[-1]))
                    if ".ts" in r.url and r.status == 200:
                        pg.seg.append((time.time(), r.url))
                        pg.cache.append(r.headers.get("x-cache"))
            pg.on("response", note)
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            pg.add_init_script(WATCH)
            pg.add_init_script("""(() => { let real; Object.defineProperty(window, 'TasmaPeers', {configurable: true, get: () => real,      // P2P holatini sinov ko'rsin
                set: f => { real = new Proxy(f, {apply: (t, me, a) => window.__peers = Reflect.apply(t, me, a)}); }}); })()""")
            pg.goto("%s/%s.html" % (SITE, ids[title]))
            fr = wait(lambda: next((f for f in pg.frames if f != pg.main_frame and "/v/" in f.url), None), 10)
            try:
                fr.click("#big", timeout=15000)
            except Exception as e:                         # vebinar vaqtigacha tugma o'rnida sanoq turadi
                print("  katta tugma bosilmadi:", str(e).splitlines()[0], flush=True)
            return pg, fr
        hosts = lambda pg, secs=9999: {u.split("/")[2] for t, u in pg.seg if t > time.time() - secs}
        still = lambda fr: fr.evaluate("window.__w.max")
        reset = lambda fr: fr.evaluate("window.__w.max = 0")
        look = lambda fr: fr.evaluate("""(() => { const v = document.getElementById('video'), s = getComputedStyle; return {t: +v.currentTime.toFixed(1), paused: v.paused, h: v.videoHeight, cls: document.getElementById('player').className,
            time: document.getElementById('time').textContent, note: document.getElementById('note').hidden ? '' : document.querySelector('#note p').textContent, line: s(document.getElementById('seek')).display !== 'none',
            live: !document.getElementById('live').hidden, buf: v.buffered.length ? +(v.buffered.end(v.buffered.length - 1) - v.currentTime).toFixed(1) : 0}; })()""")
        moves = lambda fr, secs=3: wait(lambda: fr.evaluate(TIME) > secs, 40)

        a, fa = viewer("Asosiy")
        check("saytda ochildi va ketyapti", moves(fa), look(fa))
        s = look(fa)
        check("LIVE belgisi bor, vaqt chizig‘i yo‘q", s["live"] and not s["line"] and s["time"] == "" and s["h"] == 720, s)
        for title in ("Kamera", "Studiya", "SRT", "UDP", "HEVC"):
            x, fx = viewer(title)
            check("%s playerda ketyapti" % title, moves(fx, 6) and not look(fx)["note"] and not x.errs, (look(fx), x.errs, x.codes[-5:]))
            print("  %s: qotish %.1f s" % (title, still(fx)), look(fx), flush=True)
            x.context.close()

        # ---- manba o'ldi: zaxirasiga o'tiladi, tomoshabinda to'xtamaydi
        wait(lambda: look(fa)["buf"] > 8, 30)
        reset(fa)
        cut("hls")
        for x in os.listdir(WORK + "/hls"):
            if x.startswith("a"):
                os.remove("%s/hls/%s" % (WORK, x))
        t0 = time.time()
        check("zaxira manbaga o‘tdi", wait(lambda: channels()["Asosiy"]["source"] == 1 and channels()["Asosiy"]["state"] == "on", 60, 1), channels()["Asosiy"]["state"])
        print("  %.0f soniyada" % (time.time() - t0), flush=True)
        was = fa.evaluate(TIME)
        time.sleep(25)
        s = look(fa)
        check("tomoshabinda efir davom etdi (eng uzun qotish %.1f s)" % still(fa), s["t"] > was + 18 and not s["note"] and not a.errs and still(fa) < 8, (was, s, a.errs, a.codes[-6:]))
        cast("hls", hls("a"), 600, size="1280x720")
        check("asosiy manba tiklangach, unga qaytdi", wait(lambda: channels()["Asosiy"]["source"] == 0 and channels()["Asosiy"]["state"] == "on", 240, 2), channels()["Asosiy"]["source"])
        time.sleep(12)
        check("qaytishda ham to‘xtamadi", not look(fa)["note"] and not look(fa)["paused"] and not a.errs, (look(fa), a.errs))

        # ---- xizmat qayta ishga tushsa va dastur yangilansa
        reset(fa)
        was = fa.evaluate(TIME)
        sh("panel", "systemctl restart tasma-live")
        time.sleep(25)
        check("xizmat qayta ishga tushdi, efir davom etyapti (qotish %.1f s)" % still(fa), fa.evaluate(TIME) > was + 15 and not look(fa)["note"] and still(fa) < 8, (was, look(fa), a.codes[-6:]))
        check("xotirada faqat kerakli bo‘laklar", int(sh("panel", "ls /dev/shm/tasma-live/%s/v0 | wc -l" % ids["Asosiy"]).stdout) < 45, sh("panel", "du -sh /dev/shm/tasma-live; ls /dev/shm/tasma-live").stdout)

        # ---- orqaga qaytarish
        b, fb = viewer("Orqaga")
        check("orqaga qaytariladigan kanal ochildi", moves(fb), look(fb))
        s = look(fb)
        check("vaqt chizig‘i bor, jonli nuqtada", s["line"] and "late" not in s["cls"], s)
        back = """(() => { const s = document.getElementById('seek'); s.value = 200; s.dispatchEvent(new Event('input')); s.dispatchEvent(new Event('change')); })()"""
        fb.evaluate(back)
        time.sleep(4)
        s = look(fb)
        m = re.match(r"−(\d+):(\d\d)", s["time"])
        check("orqaga qaytdi va ketyapti (%s)" % s["time"], m and int(m[1]) * 60 + int(m[2]) > 25 and "late" in s["cls"] and not s["paused"], s)
        late = lambda: (lambda m: int(m[1]) * 60 + int(m[2]) if m else 0)(re.match(r"−(\d+):(\d\d)", look(fb)["time"]))
        l0 = late()
        time.sleep(15)
        check("orqada turib ham bir tekis ketyapti", abs(late() - l0) < 6 and not look(fb)["note"], (l0, look(fb)))
        b.mouse.move(500, 300)
        fb.click("#live")
        check("LIVE bosilganda efirga qaytdi", wait(lambda: look(fb)["time"] == "" and "late" not in look(fb)["cls"], 10), look(fb))
        b.mouse.move(400, 300)
        t0 = fb.evaluate(TIME)
        fb.evaluate("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowLeft', bubbles: true}))")
        time.sleep(1)
        check("10 soniya orqaga", fb.evaluate(TIME) < t0 - 4, (t0, fb.evaluate(TIME)))
        fb.evaluate("document.getElementById('video').pause()")
        time.sleep(12)
        t0 = fb.evaluate(TIME)
        fb.evaluate("document.getElementById('play').click()")
        time.sleep(3)
        check("pauzadan keyin to‘xtagan joyidan davom etdi", t0 < fb.evaluate(TIME) < t0 + 5, (t0, look(fb)))
        check("player xatosiz", not b.errs, b.errs)
        b.context.close()

        # ---- P2P efirda: biri efirni ko'rib turibdi, ikkinchisi orqaga qaytdi va o'sha bo'laklarni undan oldi, yig'indisi bilan tekshirib
        api("PATCH", "/api/settings", {"p2p": {"on": True}})
        b, fb = viewer("Orqaga")
        check("P2P efirda yoqildi: player davraga qo'shildi", moves(fb) and wait(lambda: fb.evaluate("!!window.__peers"), 20), (look(fb), b.errs))
        time.sleep(40)                                         # birinchisi bo'laklarni yig'ib olsin
        b2, fb2 = viewer("Orqaga")
        moves(fb2)
        fb2.evaluate(back)
        peer = lambda f: f.evaluate("window.__peers ? window.__peers.state() : null")
        check("P2P efirda: orqaga qaytgan tomoshabin bo'laklarni boshqasidan oldi", wait(lambda: (peer(fb2) or {}).get("got", 0) > 0, 120, 2), (peer(fb), peer(fb2), b.errs + b2.errs))
        sums = lambda f: f.evaluate("() => performance.getEntriesByType('resource').filter(x => x.name.includes('/play/sums/')).length")
        check("P2P efirda: yig'indilar ro'yxat bilan keldi, har bo'lak uchun panel so'ralmadi", sums(fb2) <= 2, (sums(fb), sums(fb2), peer(fb2)))
        check("P2P efirda: tasvir to'xtamadi", not look(fb2)["note"] and not look(fb)["note"], (look(fb), look(fb2)))
        check("P2P efirda player xatosiz", not b.errs and not b2.errs, b.errs + b2.errs)
        t = ctx.new_page()                                     # egasi panelda nechta tomoshabinga joy borligini ko'radi
        for w in (1100, 390):
            t.set_viewport_size({"width": w, "height": 900})
            t.goto(BASE + "/?lang=uz&w=%d#sozlamalar" % w)
            t.wait_for_selector("#peers-room")
            if os.environ.get("SHOTS"):
                t.locator("#peers").screenshot(path="%s/p2p-joy-%d.png" % (os.environ["SHOTS"], w))
        d = api("GET", "/api/p2p")
        check("P2P: panelda joy soni va hozirgi tomoshabinlar", "Hozirgi joy" in t.inner_text("#peers-room") and d["room"] > 3000 and d["people"] >= 2, (t.inner_text("#peers"), d))
        t.close()
        b.context.close()
        b2.context.close()
        api("PATCH", "/api/settings", {"p2p": {"on": False}})

        # Orqaga qaytarish o'chiq kanalda pauzadan keyin hozirgi efirga o'tiladi
        fa.evaluate("document.getElementById('play').click()")
        t0 = fa.evaluate(TIME)
        time.sleep(20)
        fa.evaluate("document.getElementById('play').click()")
        time.sleep(3)
        check("qisqa kanalda pauzadan keyin hozirgi efir", fa.evaluate(TIME) > t0 + 12 and not look(fa)["paused"], (t0, look(fa)))

        # ---- to'xtatish va yoqish
        api("PATCH", "/api/channels/" + ids["Asosiy"], {"active": False})
        check("to‘xtatilgach, playerda yozuv chiqdi", wait(lambda: "Hozir efir yo‘q" in look(fa)["note"], 120), look(fa))
        r = ctx.request.get("https://%s/v/%s.m3u8" % (VIDEO, ids["Asosiy"]), headers={"Referer": SITE + "/"})
        check("havola ham yopiq", r.status == 503, r.status)
        api("PATCH", "/api/channels/" + ids["Asosiy"], {"active": True})
        check("yoqilgach, o‘zi davom etdi", wait(lambda: not look(fa)["note"] and not look(fa)["paused"] and look(fa)["t"] > 1, 90), look(fa))
        r = ctx.request.get("https://%s/v/%s.m3u8" % (VIDEO, ids["Asosiy"]), headers={"Referer": SITE + "/"})
        check("m3u8 havola: saytdan ochiq", r.status == 200 and "STREAM-INF" in r.text(), (r.status, r.text()[:200]))
        check("m3u8 havola: begona saytdan yopiq", ctx.request.get("https://%s/v/%s.m3u8" % (VIDEO, ids["Asosiy"]), headers={"Referer": "http://evil.test/"}).status == 403)
        r = ctx.request.get("https://%s/v/%s.jpg" % (VIDEO, ids["Kamera"]))
        check("rasm havolasi", r.status == 200 and r.body()[:3] == b"\xff\xd8\xff", r.status)
        count = lambda t: (api("GET", "/api/stats")["live"]["videos"].get(ids[t]) or [0, 0])
        check("statistika: 1 tomoshabin va tezlik", wait(lambda: count("Asosiy")[0] == 1 and count("Asosiy")[1] > 100000, 60, 1), count("Asosiy"))

        # ---- node orqali
        r = api("POST", "/api/nodes", {"domain": NODE})
        r = sh("n1", "set -o pipefail; " + r["command"])
        check("node o‘rnatildi", r.returncode == 0, r.stdout[-900:] + r.stderr[-900:])
        check("node ishlayapti", wait(lambda: any(n["online"] for n in api("GET", "/api/nodes")["nodes"]), 60, 1))
        x, fx = viewer("Asosiy")
        y, fy = viewer("Asosiy")
        both = lambda: hosts(x, 15) | hosts(y, 15)
        check("ikki tomoshabinga ham ketyapti", moves(fx, 6) and moves(fy, 6), (look(fx), look(fy), x.codes[-5:]))
        print("  serverlar:", hosts(x), hosts(y), flush=True)
        n1 = next(v for v in ((x, fx), (y, fy)) if NODE in hosts(v[0])) if NODE in both() else None
        check("biri node’dan oldi", n1, both())
        if n1:
            pg, fr = n1
            nid = api("GET", "/api/nodes")["nodes"][0]["id"]
            time.sleep(15)
            check("node’da bo‘laklar alohida, qisqa keshda", int(sh("n1", "find /var/lib/tasma/cache-live -type f | wc -l").stdout) > 2, sh("n1", "find /var/lib/tasma/cache* -type f | head").stdout)
            check("node’dan ham jonli: zaxira to‘la, qotish %.1f s" % still(fr), look(fr)["buf"] > 4 and not look(fr)["note"] and still(fr) < 6, look(fr))
            z, fz = viewer("Asosiy")
            wait(lambda: fz.evaluate(TIME) > 5, 30)
            check("node keshi ishlayapti", "HIT" in z.cache + pg.cache + (y if pg is x else x).cache, (z.cache[-5:], pg.cache[-5:]))
            z.context.close()
            reset(fr)
            sh("n1", "systemctl stop nginx")
            left = wait(lambda: fr.evaluate("1") and hosts(pg, 8) == {VIDEO}, 60)              # evaluate: Playwright javoblarni faqat shunda yetkazadi
            check("node o‘chdi: player panel serveriga o‘tdi, qotish %.1f s" % still(fr), left and wait(lambda: not look(fr)["note"] and look(fr)["buf"] > 2, 20) and still(fr) < 10, (hosts(pg, 15), look(fr), pg.codes[-8:]))
            check("player xatosiz", not pg.errs, pg.errs)
            sh("n1", "systemctl start nginx")
            # Panel bilan aloqasi uzilgan node: ro'yxati yangilanmaydi, tomoshabin qotib qolmaydi
            check("node qaytdi", wait(lambda: all(n["online"] for n in api("GET", "/api/nodes")["nodes"]), 60, 1), nid)
        x.context.close()
        y.context.close()

        # ---- efirni qabul qilish: OBS (RTMP), SRT va brauzer kamerasi
        api("POST", "/api/channels", {"title": "Qabul", "sources": [{"url": "push"}, {"url": "http://%s:9100/hls/b.m3u8" % HOST}], "qualities": []})
        # Faqat qabul qiladigan kanal panelning o'zidan qo'shiladi: havola so'ralmaydi
        page.keyboard.press("Escape")
        page.click("#nav >> text=Efir")
        page.click("text=Kanal qo‘shish")
        page.fill("#sheetbody section input >> nth=0", "Studiyam")
        page.check("input[name=kind][value=push]")
        check("OBS turi tanlanganda havola so'ralmaydi", page.locator("#sheetbody .src > input").count() == 0 and "Havola kerak emas" in page.locator("#sheetbody").inner_text())
        page.locator("#sheetbody > .btns button.main").click()
        page.wait_for_selector("#door", timeout=15000)
        door = page.locator("#door input").evaluate_all("x => x.map(i => i.value)")
        check("kanal oynasida OBS manzili va kalit", any(v.startswith("rtmp://") for v in door) and any(v.startswith("srt://") for v in door) and page.locator("#doorstate").count() == 0,
              (door, page.locator("#doorstate").all_inner_texts()))
        srt = page.locator("#door input[aria-label='SRT manzili']")
        check("SRT manzili darhol ko'rinadi, kaliti yopiq", srt.is_visible() and srt.input_value().startswith("srt://") and "••••" in srt.input_value()
              and re.search(r"efir/•+&", srt.input_value()), srt.input_value())
        page.keyboard.press("Escape")
        door = lambda t="Qabul": channels()[t]["door"]
        ids.update({k: channels()[k]["id"] for k in ("Qabul", "Studiyam")})
        check("qabul qilish dasturi o‘rnatilgan", door()["ready"], sh("panel", "ls -la /opt/tasma-mtx").stdout)
        check("portlar ochildi, ichkilari faqat serverning o‘ziga", wait(lambda: len(ports()) >= 6, 20, 1) and all(x.split()[1].startswith("127.0.0.1:") for x in ports() if re.search(r":(8554|8889|9997)$", x)), ports())
        check("OBS yo‘q paytda zaxira manba", wait(lambda: channels()["Qabul"]["on"] and channels()["Qabul"]["source"] == 1, 40, 1), channels()["Qabul"]["state"])
        time.sleep(3)
        check("kutib turgan kanal xato emas", channels()["Studiyam"]["state"] == "wait" and not channels()["Studiyam"]["error"], channels()["Studiyam"])
        server = door()["server"].replace("rtmp://" + door()["server"].split("/")[2], "rtmp://panel:1935")
        cast("begona", ["-f", "flv", server + "/" + ids["Qabul"] + "-" + "0" * 24], 1000)
        time.sleep(6)
        check("noto‘g‘ri kalit bilan efirga chiqib bo‘lmaydi", channels()["Qabul"]["source"] == 1)
        check("panel noto‘g‘ri kalit bilan urinishni aytadi", wait(lambda: (channels()["Qabul"].get("inbox") or {}).get("refused"), 10, 1), channels()["Qabul"].get("inbox"))
        cut("begona")
        q, fq = viewer("Qabul")
        check("zaxirasi ko‘rinyapti", moves(fq), look(fq))
        cast("obs", ["-f", "flv", server + "/" + door()["key"]], 1000, size="854x480")
        t0 = time.time()
        check("OBS ulandi: kanal unga o‘tdi", wait(lambda: channels()["Qabul"]["source"] == 0 and channels()["Qabul"]["state"] == "on" and channels()["Qabul"]["levels"][0]["q"] == 480, 60, 1), channels()["Qabul"])
        print("  %.0f soniyada" % (time.time() - t0), channels()["Qabul"]["levels"], flush=True)
        check("tasvir o‘girilmaydi", channels()["Qabul"]["levels"][0]["copy"])
        check("tomoshabinda uzilmadi (qotish %.1f s)" % still(fq), wait(lambda: look(fq)["h"] == 480, 40) and not look(fq)["note"] and not q.errs and still(fq) < 8, (look(fq), q.errs))

        # ---- yozib olish: uzilish ham, xizmat qayta ishga tushishi ham bitta videoda qoladi
        api("PATCH", "/api/channels/" + ids["Qabul"], {"record": True})
        rec = lambda: (channels()["Qabul"]["rec"] or {}).get("secs", 0)
        check("yozilyapti", wait(lambda: rec() > 10, 40, 1), channels()["Qabul"])
        sh("panel", "systemctl restart tasma-live")
        check("xizmat qayta ishga tushganda ham davom etdi", wait(lambda: rec() > 30, 90, 1), channels()["Qabul"])
        long = rec()
        api("PATCH", "/api/channels/" + ids["Qabul"], {"record": False})
        vids = lambda: api("GET", "/api/state")["videos"]
        check("yozuv “Videolar”da va tayyor", wait(lambda: vids() and vids()[0]["status"] == "ready", 120, 2), [(v["title"], v["status"], v["error"]) for v in vids()])
        check("davomiyligi to‘g‘ri", vids() and abs(vids()[0]["duration"] - long) < 14 and vids()[0]["title"].startswith("Qabul "), (long, [(v["title"], v["duration"]) for v in vids()]))
        cut("obs")
        check("OBS uzildi: zaxiraga qaytdi", wait(lambda: channels()["Qabul"]["source"] == 1 and channels()["Qabul"]["state"] == "on", 60, 1), channels()["Qabul"]["state"])
        q.context.close()

        # SRT
        cast("srtpush", ["-f", "mpegts", door("Studiyam")["srt"].replace(door("Studiyam")["srt"].split("/")[2].split(":")[0], "panel")], 1100)
        check("SRT orqali efirda", wait(lambda: channels()["Studiyam"]["on"], 60, 1), channels()["Studiyam"])
        cut("srtpush")
        check("uzatish to‘xtadi: efir tugadi", wait(lambda: channels()["Studiyam"]["state"] == "wait" and not channels()["Studiyam"]["on"], 60, 1), channels()["Studiyam"])

        # Brauzer kamerasi: telefon o'rnida Chrome'ning sinov kamerasi
        cam = browser.new_context(ignore_https_errors=True, viewport={"width": 390, "height": 780}, permissions=["camera", "microphone"])
        k = cam.new_page()
        k.errs = []
        k.on("pageerror", lambda e: k.errs.append(str(e)))
        k.on("dialog", lambda d: d.accept())
        k.goto("https://%s%s" % (VIDEO, door("Studiyam")["link"]))
        k.click("#wake")
        k.wait_for_timeout(1500)
        k.click("#go")
        mood = lambda: k.evaluate("[document.getElementById('stage').className, document.getElementById('state').textContent, document.getElementById('net').textContent]")
        check("kamera: server bilan ulandi", wait(lambda: mood()[0] == "live", 30), mood())
        check("kamera efirda", wait(lambda: channels()["Studiyam"]["on"], 60, 1), channels()["Studiyam"])
        check("kamera tasviri bir xil o‘lchamga o‘giriladi", channels()["Studiyam"]["levels"][0]["q"] == 720 and not channels()["Studiyam"]["levels"][0]["copy"], channels()["Studiyam"]["levels"])
        w, fw = viewer("Studiyam")
        check("tomoshabin kamerani ko‘ryapti", moves(fw, 8) and look(fw)["h"] == 720, (look(fw), w.errs))
        check("ovoz ham bor", fw.evaluate("async () => { const v = document.getElementById('video'); const a = v.webkitAudioDecodedByteCount; await new Promise(r => setTimeout(r, 3000)); return v.webkitAudioDecodedByteCount > a; }"))
        print("  kamera:", mood(), "tomoshabin:", look(fw), "qotish %.1f" % still(fw), flush=True)
        k.click("#go")
        check("kamera to‘xtatildi: tomoshabinga yozuv chiqdi", wait(lambda: "Hozir efir yo‘q" in look(fw)["note"], 120), look(fw))
        check("kamera sahifasi xatosiz", not k.errs, k.errs)
        w.context.close()
        cam.close()
        r = api("POST", "/api/channels/%s/key" % ids["Studiyam"])
        check("kalit almashdi: eski havola yopiq", ctx.request.get("https://%s%s" % (VIDEO, door("Studiyam")["link"])).status == 200 and ctx.request.get("https://%s/efir/%s-%s" % (VIDEO, ids["Studiyam"], "0" * 24)).status == 404, r.get("door"))
        logs = sh("panel", "journalctl -u tasma-live --no-pager; cat /var/log/nginx/access.log").stdout
        check("jurnalda kalit yo‘q", door()["key"].split("-")[1] not in logs)
        for t in ("Qabul", "Studiyam"):
            api("DELETE", "/api/channels/" + ids[t])
        check("qabul qiladigan kanal qolmadi: portlar yopildi", wait(lambda: not ports(), 60, 2), ports())

        # ---- ijtimoiy tarmoqlarga uzatish: biri qabul qiladi, ikkinchisining serveri yo'q. Kalit hech qayerda ko'rinmaydi
        got = WORK + "/tarmoq.ts"
        kids["tarmoq"] = subprocess.Popen(["bash", "-c", 'while true; do ffmpeg -nostdin -loglevel error -y -listen 1 -i rtmp://0.0.0.0:19350/live/sir-kalit-2026 -c copy -f mpegts "$0"; sleep 0.3; done', got], start_new_session=True)
        time.sleep(1)
        nets = [{"kind": "telegram", "url": "rtmp://%s:19350/live" % HOST, "key": "sir-kalit-2026", "on": True},
                {"kind": "youtube", "url": "rtmp://%s:19351/live2" % HOST, "key": "yoq-kalit-77", "on": True, "name": "Zaxira sahifa"}]
        api("PATCH", "/api/channels/" + ids["Orqaga"], {"pushes": nets})
        pushes = lambda: channels()["Orqaga"]["pushes"]
        check("tarmoqqa uzatilyapti", wait(lambda: pushes()[0]["state"] == "on" and pushes()[0]["bps"] > 0, 90, 1), pushes())
        size = lambda: os.path.getsize(got) if os.path.exists(got) else 0
        was = size()
        time.sleep(6)
        check("tarmoq tasvirni olyapti", size() > was + 100000, (was, size()))
        streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", got], capture_output=True, text=True).stdout.split()
        check("tasvir ham, ovoz ham bor", sorted(set(streams)) == ["aac", "h264"], streams)
        check("serveri yo'q tarmoq xato ko'rsatadi, boshqasi to'xtamaydi", wait(lambda: pushes()[1]["state"] == "bad" and pushes()[1]["error"] and pushes()[0]["state"] == "on", 60, 1), pushes())
        shown = json.dumps(channels()["Orqaga"])
        check("panelga kalit chiqmaydi", "sir-kalit-2026" not in shown and "yoq-kalit-77" not in shown and pushes()[0]["key"] == "••••026", pushes())
        keep = [{"id": x["id"], "kind": x["kind"], "url": x["url"], "name": x["name"], "on": False} for x in pushes()]
        api("PATCH", "/api/channels/" + ids["Orqaga"], {"pushes": keep})                 # kalit bo'sh: avvalgisi saqlanadi
        check("o'chirilgach uzatish to'xtadi", wait(lambda: all(x["state"] == "off" for x in pushes()), 20, 1), pushes())
        time.sleep(3)                                      # qabul qilgan tomon uzilganda xotirasidagini faylga yozib bo'ladi
        was = size()
        time.sleep(5)
        check("tarmoqqa endi hech narsa ketmayapti", size() - was < 20000, (was, size()))
        api("PATCH", "/api/channels/" + ids["Orqaga"], {"pushes": [dict(keep[0], on=True)]})
        check("qayta yoqilgach saqlangan kalit bilan ulandi", wait(lambda: pushes() and pushes()[0]["state"] == "on", 90, 1), pushes())
        logs = sh("panel", "journalctl -u tasma-live --no-pager; journalctl -u tasma-web --no-pager; cat /var/log/nginx/access.log").stdout
        check("jurnalda tarmoq kaliti yo'q", "sir-kalit-2026" not in logs and "yoq-kalit-77" not in logs)
        cut("tarmoq")

        # ---- foydalanuvchi yo'li olti tilda: yangi kanalning uch turi, qabul qiladigan kanal va 24/7 kanal oynasi. Rasmlar CI artefaktida qoladi
        shots = os.environ.get("SHOTS")
        film = next((v for v in vids() if v["status"] == "ready"), None)
        made = [api("POST", "/api/channels", {"title": "Studiya", "sources": [{"url": "push"}]})["id"]]
        if film:
            made.append(api("POST", "/api/channels", {"title": "Kino 24/7", "sources": [{"url": "list"}], "list": {"items": [{"v": film["id"]}], "tz": "Asia/Tashkent"}})["id"])
            check("24/7 kanal efirda", wait(lambda: channels()["Kino 24/7"]["on"] and channels()["Kino 24/7"]["now"], 90, 1), channels()["Kino 24/7"])
            ids["Kino 24/7"] = made[-1]
            kv, fk = viewer("Kino 24/7")                        # viewer() o'zi "Ko'rish"ni bosadi
            check("tomoshabin playerida hozir nima ketayotgani yozilgan", wait(lambda: "Hozir:" in fk.locator("#sub").inner_text(), 30), fk.locator("#sub").inner_text())
            kv.context.close()
        tall = browser.new_context(ignore_https_errors=True, viewport={"width": 420, "height": 2400})
        t = tall.new_page()
        t.on("pageerror", lambda e: errors.append(str(e)))
        t.goto(BASE + "/?lang=uz")
        t.fill("input[type=password]", e2e.PASSWORD)
        t.click("button")
        t.wait_for_selector("#nav")
        t.on("dialog", lambda d: d.accept())

        # ---- vebinar yangi kanal oynasining o'zidan, birinchi marta ko'rayotgan odam kabi: tur, vaqt, mavzu, qanday efirga chiqish, havola bilan ochilishi
        t.goto(BASE + "/#efir")
        t.click("main .top button.main")
        t.wait_for_selector("input[name=kind][value=webinar]")
        t.fill("#sheetbody section input >> nth=0", "Dars")
        t.check("input[name=kind][value=webinar]")
        check("vebinar turi: vaqt, mavzu va efirga chiqish yo'li so'raladi, havola so'ralmaydi", t.locator("#sheetbody input[type=datetime-local]").count() == 1 and t.locator("input[name=way]").count() == 2
              and t.locator("#sheetbody .src > input").count() == 0 and "havolasi bilan ham ochilsin" in t.inner_text("#sheetbody"), t.inner_text("#sheetbody")[:600])
        soon = (int(time.time()) + 7200) // 60 * 60
        t.fill("#sheetbody input[type=datetime-local]", t.evaluate("s => new Date(s * 1000 - new Date(s * 1000).getTimezoneOffset() * 60000).toISOString().slice(0, 16)", soon))
        t.fill("#sheetbody textarea", "Birinchi dars")
        t.locator("#sheetbody label.check", has_text="havolasi bilan ham ochilsin").locator("input").check()
        t.locator("#sheetbody > .btns button.main").click()
        t.wait_for_selector("#webinar", timeout=15000)
        dars = channels()["Dars"]
        check("vebinar qo'shildi: sahifa yoqiq, vaqt, mavzu va havola bilan ochilishi saqlandi", dars["event"]["on"] and dars["event"]["at"] == soon and dars["event"]["about"] == "Birinchi dars" and dars["event"]["public"]
              and dars["sources"] == [{"url": "push"}], (dars["event"], dars["sources"]))
        order = t.evaluate("[...document.querySelectorAll('#sheetbody section[id]')].map(s => s.id)")
        check("vebinar kanalida vebinar bo'limi tepada, OBS bo'limidan oldin", "webinar" in order and "door" in order and order.index("webinar") < order.index("door"), order)
        web = t.inner_text("#webinar")
        check("qo'shilishi bilan sahifa havolasi va joylash kodi ko'rinadi", "/e/" + dars["id"] in t.locator("#webinar textarea[readonly]").first.input_value() and "Saytga qo‘yish kodi" in web and "da boshlanadi" in web, web[:700])
        ids["Dars"] = dars["id"]
        made.append(dars["id"])
        if shots:
            t.screenshot(path="%s/uz-vebinar-qoshildi.png" % shots)
        t.keyboard.press("Escape")
        check("ro'yxatda vebinar deb belgilangan, vaqti bilan", wait(lambda: "Vebinar, " in t.locator(".item", has_text="Dars").inner_text(), 10), t.locator(".item", has_text="Dars").inner_text())

        for lang in ("en", "uz", "ru", "kk", "be", "uk"):
            api("PATCH", "/api/settings", {"lang": lang})        # panel tili sozlamada: ?lang faqat kirish sahifasida ishlaydi
            for k in range(3):                                   # oldingi oyna yopilayotganda Chrome ochishni bekor qilishi mumkin
                try:
                    t.goto(BASE + "/?lang=%s#efir" % lang)
                    break
                except Exception as e:
                    if k == 2:
                        raise
                    print("qayta ochilyapti:", str(e).splitlines()[0])
                    t.wait_for_timeout(1500)
            t.wait_for_selector("main .top button.main")
            t.click("main .top button.main")
            t.wait_for_selector("input[name=kind]")
            ok = t.locator("input[name=kind]").count() == 4
            for k in ("link", "push", "list", "webinar"):
                t.check("input[name=kind][value=%s]" % k)
                ok = ok and (t.locator("#sheetbody .src > input").count() == (1 if k == "link" else 0)) and t.locator("#sheetbody .adds button").count() == (1 if k == "link" else 0)
                ok = ok and t.locator("input[name=way]").count() == (2 if k == "webinar" else 0)
                if shots:
                    t.screenshot(path="%s/%s-yangi-%s.png" % (shots, lang, k))
            check("%s: yangi kanalda to'rt tur, havola faqat birinchisida, vebinarda efirga chiqish yo'li, panel shu tilda" % lang, ok and t.locator("html").get_attribute("lang") == lang, t.locator("html").get_attribute("lang"))
            t.keyboard.press("Escape")
            for title, part in (("Studiya", "#door"), ("Kino 24/7", "#programme"), ("Dars", "#webinar")):
                if title == "Kino 24/7" and not film:
                    continue
                t.click(".item >> text=%s" % title)
                t.wait_for_selector(part, timeout=15000)
                check("%s: “%s” oynasida %s bor" % (lang, title, part), t.locator(part).is_visible() and t.locator("#networks").is_visible()
                      and (part != "#programme" or t.locator("#programme select").input_value() == "Asia/Tashkent"))
                if shots:
                    t.wait_for_timeout(600)
                    t.screenshot(path="%s/%s-%s.png" % (shots, lang, {"#door": "obs", "#programme": "dastur", "#webinar": "vebinar"}[part]))
                check("%s: “%s” oynasida “null” yoki “undefined” yo'q" % (lang, title), not re.search(r"\b(null|undefined)\b", t.inner_text("#sheetbody")), t.inner_text("#sheetbody")[:600])
                t.keyboard.press("Escape")
        api("PATCH", "/api/settings", {"lang": "uz"})

        # ---- vebinar sahifasi: tomoshabin yozadi, savol beradi, qo'l ko'taradi, ovoz beradi; boshlovchi panelda ko'radi
        sid = made[0]
        api("PATCH", "/api/channels/" + sid, {"event": {"on": True, "public": True, "at": int(time.time()) + 3600, "about": "Sinov darsi"}})
        api("POST", "/api/channels/%s/talk" % sid, {"do": "poll", "question": "Qaysi biri?", "options": ["Birinchi", "Ikkinchi"]})
        evc = browser.new_context(ignore_https_errors=True, viewport={"width": 1280, "height": 800})
        e = evc.new_page()
        e.on("pageerror", lambda x: errors.append("vebinar: " + str(x)))
        e.goto("https://%s/e/%s" % (VIDEO, sid))
        e.wait_for_selector("#tabs button")
        note = lambda pg: pg.frame_locator("#play").locator("#note")
        check("vebinar: video o'rnida boshlanishigacha qolgan vaqt", wait(lambda: note(e).is_visible() and "Boshlanishiga" in note(e).inner_text(), 20), note(e).inner_text())
        early = e.frame_locator("#play").locator("body").evaluate("(b, s) => fetch('/play/v/' + s + '/' + s + '?w=sinov&t=' + encodeURIComponent(CFG.token)).then(r => r.json().then(j => [r.status, !!j.soon, !!j.src]))", sid)
        check("vebinar: vaqtigacha tomoshabinga efir berilmaydi (OBS kanal efirda bo'lsa ham)", early == [503, True, False], early)
        e.fill("#name", "Ali")
        e.fill("#text", "Salom hammaga")
        e.click("#send")
        check("vebinar: xabar suhbatda chiqdi", wait(lambda: "Salom hammaga" in e.inner_text("#list"), 15), e.inner_text("#side"))
        e.click("#tabs button >> nth=1")
        e.wait_for_timeout(2100)                                # bir xabardan keyin 2 soniya kutiladi
        e.fill("#text", "Yozuv qachon chiqadi?")
        e.click("#send")
        check("vebinar: savol ro'yxatda", wait(lambda: "Yozuv qachon chiqadi?" in e.inner_text("#list"), 15), e.inner_text("#side"))
        check("vebinar: o'z savoliga layk tugmasi yopiq", e.locator("#list .like").first.is_disabled(), e.inner_text("#list"))
        e.click("#hand")
        check("vebinar: qo'l ko'tarildi", wait(lambda: e.get_attribute("#hand", "aria-pressed") == "true", 10))
        e.click("#tabs button >> nth=2")
        e.click(".opt >> nth=1")
        check("vebinar: ovoz hisoblandi", wait(lambda: "100%" in e.inner_text("#poll"), 15), e.inner_text("#poll"))
        if shots:
            e.screenshot(path="%s/vebinar.png" % shots)
            e.set_viewport_size({"width": 390, "height": 1200})
            e.click("#tabs button >> nth=0")
            e.wait_for_timeout(500)
            e.screenshot(path="%s/vebinar-telefon.png" % shots)
        t.goto(BASE + "/#efir")
        t.click(".item >> text=Studiya")
        t.wait_for_selector("#talkbox .talkrow", timeout=20000)
        box = t.inner_text("#webinar")
        check("vebinar: boshlovchi panelda savol, qo'l va ovozni ko'rdi", "Yozuv qachon chiqadi?" in box and "Ali" in box and "Ikkinchi — 1" in box, box[:600])
        check("vebinar bo'limida “null” yoki “undefined” degan so'z yo'q", not re.search(r"\b(null|undefined)\b", box), box[:900])
        check("vebinar: panel ovozlar qanday sanalishini aytadi", "bitta brauzerdan bitta ovoz" in box, box[:900])
        if shots:
            t.locator("#webinar").screenshot(path="%s/vebinar-panel.png" % shots)
        t.locator("#talkbox button", has_text="Javob berildi").first.click()
        e.click("#tabs button >> nth=1")
        check("vebinar: javob berildi deb belgilangani tomoshabinda ko'rindi", wait(lambda: e.locator(".ask.answered").count() == 1, 15), e.inner_text("#list"))

        # ---- boshlovchi yozadi va savolga yozib javob beradi; vaqt o'tib, u chiqmagan bo'lsa tomoshabin buni biladi; tugatadi
        t.fill("#talkbox textarea[aria-label='Tomoshabinlarga yozish']", "Material: https://film.test/dars")
        t.locator("#talkbox button", has_text="Yuborish").first.click()
        e.click("#tabs button >> nth=0")
        check("vebinar: boshlovchining xabari belgisi bilan, havolasi bosiladi", wait(lambda: e.locator(".msg.host .badge").count() == 1 and e.locator(".msg.host a[href='https://film.test/dars']").count() == 1, 15), e.inner_text("#list"))
        t.locator("#talkbox button", has_text="Yozib javob berish").first.click()
        t.locator("#talkbox textarea[aria-label^='«Yozuv qachon']").fill("Ertaga ertalab")
        t.locator("#talkbox button", has_text="Javobni yuborish").click()
        e.click("#tabs button >> nth=1")
        check("vebinar: yozma javob savol ostida “Boshlovchining javobi” bo'lib chiqdi", wait(lambda: "Ertaga ertalab" in e.inner_text("#list") and "Boshlovchining javobi" in e.inner_text("#list"), 15), e.inner_text("#list"))
        api("PATCH", "/api/channels/" + sid, {"event": {"at": int(time.time()) - 60}})
        check("vebinar: vaqt o'tdi, boshlovchi chiqmagan — tomoshabin buni ko'radi", wait(lambda: "hali efirni boshlamadi" in note(e).inner_text(), 80), note(e).inner_text())
        t.goto(BASE + "/#efir")
        t.click(".item >> text=Studiya")
        t.wait_for_selector("#webinar button.danger")
        check("vebinar: panelda holat “Tomoshabinlar kutyapti”", "kutyapti" in t.inner_text("#webstate"), t.inner_text("#webinar")[:300])
        t.locator("#webinar button.danger", has_text="Vebinarni tugatish").click()
        check("vebinar tugatildi: tomoshabin playerda “Vebinar tugadi” ko'radi", wait(lambda: "Vebinar tugadi" in note(e).inner_text(), 90), note(e).inner_text())
        check("vebinar tugatildi: sahifada yozuv, yozish yopiq", wait(lambda: e.locator("#over").is_visible() and e.locator("#text").is_disabled(), 15), e.inner_text("#side")[:300])
        if shots:
            e.screenshot(path="%s/vebinar-tugadi.png" % shots)
            t.locator("#webinar").screenshot(path="%s/vebinar-panel-tugadi.png" % shots)

        # ---- vebinar mehmonlari: boshlovchi panelda yoqadi, studiyaga kiradi, mehmon havola bilan qo'shiladi, efir tomoshabinga boradi
        t.keyboard.press("Escape")
        t.goto(BASE + "/#efir")
        t.click(".item >> text=Dars")
        t.wait_for_selector("#webinar")
        check("LiveKit studiya ochilmaguncha ishlamaydi", lk() == "yoq", lk())
        t.locator("#webinar label.check", has_text="Mehmonlar brauzerdan gapiradi").locator("input").check()
        t.locator("#webinar button.main", has_text="Saqlash").click()
        t.wait_for_selector("#guestsbox", timeout=15000)
        gbox = t.inner_text("#guestsbox")
        glink = t.locator("#guestsbox textarea").input_value()
        check("panelda mehmonlar bo'limi: studiya tugmasi, mehmon havolasi, portlar", "Studiyani ochish" in gbox and "7881" in gbox and "7882" in gbox and "/g/%s-" % ids["Dars"] in glink, gbox[:600])
        if shots:
            t.locator("#webinar").screenshot(path="%s/vebinar-mehmonlar.png" % shots)
        api("PATCH", "/api/channels/" + ids["Dars"], {"event": {"at": int(time.time()) - 30}})    # vebinar boshlandi
        stc = browser.new_context(ignore_https_errors=True, viewport={"width": 1280, "height": 860}, permissions=["camera", "microphone"])
        stc.add_cookies(ctx.cookies())
        st = stc.new_page()
        st.errs = []
        st.on("pageerror", lambda x: st.errs.append(str(x)))
        st.on("dialog", lambda d: d.accept())
        st.goto(BASE + "/studio/" + ids["Dars"])
        st.click("#open")
        check("studiyaga kirildi (LiveKit shu zahoti ishga tushdi)", wait(lambda: st.locator("#desk").is_visible(), 60), (st.inner_text("body")[:400], lk(), st.errs))
        check("LiveKit studiya ochilgach ishlayapti", lk() == "ishlayapti", lk())
        gc = browser.new_context(ignore_https_errors=True, viewport={"width": 390, "height": 780}, permissions=["camera", "microphone"])
        gp = gc.new_page()
        gp.errs = []
        gp.on("pageerror", lambda x: gp.errs.append(str(x)))
        gp.goto(glink)
        gp.fill("#name", "Mehmon Ali")
        gp.click("#join")
        check("mehmon havola bilan qo'shildi", wait(lambda: "Siz efirdasiz" in gp.inner_text("#state"), 60), (gp.inner_text("body")[:400], gp.errs))
        check("studiyada mehmon ko'rinadi", wait(lambda: "Mehmon Ali" in st.inner_text("#people"), 30), st.inner_text("#people"))
        check("studiya mehmon kamerasini ko'ryapti, mehmon boshlovchinikini", wait(lambda: st.evaluate("[...document.querySelectorAll('#grid .cell')].filter(c => !c.classList.contains('dark')).length") >= 2
              and gp.evaluate("[...document.querySelectorAll('#grid .cell')].filter(c => !c.classList.contains('dark')).length") >= 2, 30),
              (st.inner_text("#grid"), gp.inner_text("#grid")))
        check("studiyada tugash vaqti tugmalari to'g'ri chiqdi", "+15" in st.inner_text("#end") and "object" not in st.inner_text("#end") and "null" not in st.inner_text("#end"), st.inner_text("#end"))
        look2 = lambda pg, js: pg.evaluate(js)
        check("studiya va mehmon sahifasi bezatilgan, boshlovchi o'z tilida nomlangan",
              look2(st, "getComputedStyle(document.body).backgroundColor") == "rgb(15, 17, 20)" and look2(gp, "getComputedStyle(document.getElementById('bar')).position") == "fixed"
              and look2(st, "document.getElementById('frame').getBoundingClientRect().width < innerWidth - 300") and "Boshlovchi" in gp.inner_text("#grid"),
              (look2(st, "getComputedStyle(document.body).backgroundColor"), gp.inner_text("#grid")))
        check("panelda «Kanal to'xtatilgan» deb noto'g'ri aytilmaydi", "to‘xtatilgan" not in t.inner_text("#guestsbox"), t.inner_text("#guestsbox")[:300])
        if shots:
            st.screenshot(path="%s/studiya.png" % shots)
            gp.screenshot(path="%s/mehmon.png" % shots)
        st.click("#go")
        check("studiyadan efirga chiqildi", wait(lambda: channels()["Dars"]["on"], 60, 1), (st.inner_text("#state"), channels()["Dars"]["state"]))
        w, fw = viewer("Dars")
        check("tomoshabin studiya efirini ko'ryapti, ovozi bilan", moves(fw, 6) and fw.evaluate("async () => { const v = document.getElementById('video'); const a = v.webkitAudioDecodedByteCount; await new Promise(r => setTimeout(r, 3000)); return v.webkitAudioDecodedByteCount > a; }"), (look(fw), w.errs))
        w.context.close()
        st.locator("#people button.danger").click()
        check("boshlovchi mehmonni chiqardi, mehmon buni ko'rdi", wait(lambda: "chiqardi" in gp.inner_text("#told"), 30), gp.inner_text("body")[:300])
        # qo'l ko'targan tomoshabinni efirga chaqirish
        ev = evc.new_page()
        ev.on("pageerror", lambda x: errors.append("vebinar mehmon: " + str(x)))
        ev.goto("https://%s/e/%s" % (VIDEO, ids["Dars"]))
        ev.wait_for_selector("#hand:not([hidden])")
        ev.fill("#name", "Vali")
        ev.click("#hand")
        t.goto(BASE + "/#efir")
        t.click(".item >> text=Dars")
        t.wait_for_selector("#talkbox button:has-text('Efirga chaqirish')", timeout=20000)
        t.locator("#talkbox button", has_text="Efirga chaqirish").click()
        check("tomoshabin efirga taklifni ko'rdi, tugma mehmon sahifasiga olib boradi", wait(lambda: ev.locator("#invite").is_visible(), 15) and "/g/%s-" % ids["Dars"] in (ev.get_attribute("#go", "href") or "") and "n=Vali" in ev.get_attribute("#go", "href"),
              ev.inner_text("#side")[:300])
        st.click("#go")
        api("POST", "/api/channels/%s/talk" % ids["Dars"], {"do": "finish"})
        check("vebinar tugagach mehmon havolasi yopiq, taklif yo'qoldi", ctx.request.get(glink).status == 404 and wait(lambda: not ev.locator("#invite").is_visible(), 15))
        check("studiya va mehmon sahifalari xatosiz", not st.errs and not gp.errs, (st.errs, gp.errs))
        stc.close()
        gc.close()
        ev.close()
        check("vebinar tugagach LiveKit o'zi to'xtadi", wait(lambda: lk() == "yoq", 150, 3), lk())

        # ---- vebinar vaqti panel orqali, foydalanuvchi qilgandek: tayyor videolar kanali, vaqt bir necha daqiqa keyin, sahifa va oddiy player ochiq turadi
        if film:
            kid = made[1]
            t.keyboard.press("Escape")
            t.click(".item >> text=Kino 24/7")
            t.wait_for_selector("#webinar")
            t.locator("#webinar label.check", has_text="Vebinar sahifasini yoqish").locator("input").check()
            t.locator("#webinar label.check", has_text="havolasi bilan ham ochilsin").locator("input").check()
            start = (int(time.time()) + 100) // 60 * 60 + 60      # panel vaqtni daqiqagacha oladi
            t.locator("#webinar input[type=datetime-local]").fill(t.evaluate("s => new Date(s * 1000 - new Date(s * 1000).getTimezoneOffset() * 60000).toISOString().slice(0, 16)", start))
            t.locator("#webinar button.main", has_text="Saqlash").click()
            kino = lambda: channels()["Kino 24/7"]
            check("vebinar vaqti panelda saqlandi", wait(lambda: kino()["event"]["on"] and kino()["event"]["at"] == start, 15), (kino()["event"], start))
            check("vaqtigacha tayyor videolar kanali efirga chiqmaydi", wait(lambda: not kino()["on"], 60, 1), (kino()["state"], kino()["sources"]))
            check("panelda kanal holati: vebinar qachon boshlanishi", wait(lambda: "da boshlanadi" in t.inner_text(".airnow"), 30), t.inner_text(".airnow"))
            kc = browser.new_context(ignore_https_errors=True, viewport={"width": 1280, "height": 800})
            ke = kc.new_page()
            ke.on("pageerror", lambda x: errors.append("vebinar vaqti: " + str(x)))
            ke.goto("https://%s/e/%s" % (VIDEO, kid))
            kf = wait(lambda: next((f for f in ke.frames if "/v/" in f.url), None), 15)
            check("vebinar sahifasida video o'rnida sanoq", wait(lambda: "Boshlanishiga" in look(kf)["note"], 20), look(kf))
            pv, fv = viewer("Kino 24/7")
            check("oddiy playerda ham sanoq", wait(lambda: "Boshlanishiga" in look(fv)["note"], 20), look(fv))
            time.sleep(4)
            check("vaqtigacha video ko'rsatilmaydi", look(fv)["t"] == 0 and look(kf)["t"] == 0 and not pv.seg, (look(fv), look(kf), pv.seg[:2]))
            print("  boshlanishiga %.0f soniya" % (start - time.time()), flush=True)
            check("vaqti kelganda efir o'zi boshlandi", wait(lambda: kino()["on"] and kino()["now"], start - time.time() + 40, 1), (kino()["state"], kino()["sources"]))
            check("birinchi videoning boshidan, aynan belgilangan vaqtda", kino()["now"]["v"] == film["id"] and kino()["now"]["at"] == start and not kino()["next"], (kino()["now"], kino()["next"], start))
            check("oddiy player sahifani yangilamasdan o'zi ochildi", moves(fv, 3) and not look(fv)["note"], look(fv))
            check("vebinar sahifasi ham o'zi ochildi", moves(kf, 3) and not look(kf)["note"], look(kf))
            if shots:
                ke.screenshot(path="%s/vebinar-boshlandi.png" % shots)
            check("ro'yxat bir marta ko'rsatilib, efir tugadi", wait(lambda: not kino()["on"] and kino()["state"] == "wait", film["duration"] + 60, 1), (kino()["state"], kino()["sources"]))
            check("tomoshabinga efir tugagani yozildi", wait(lambda: look(fv)["note"] != "", 30), look(fv))
            check("panelda kanal holati: vebinar tugadi", wait(lambda: "Vebinar tugadi" in t.inner_text(".airnow"), 30), t.inner_text(".airnow"))
            kc.close()
            pv.context.close()
        evc.close()
        tall.close()
        for cid in made:
            api("DELETE", "/api/channels/" + cid)

        # ---- panel oynasi: hammasi joyida, xato yo'q
        page.click("#nav >> text=Efir")
        page.click(".item >> text=Orqaga")
        page.wait_for_selector(".airnow")
        check("kanal oynasida “null” yoki “undefined” degan so'z yo'q", not re.search(r"\b(null|undefined)\b", page.inner_text("#sheetbody")), page.inner_text("#sheetbody")[:900])
        check("tarmoqlar bo'limi ko'rinadi", page.locator("#networks .netrow").count() == 1, page.locator("#networks").inner_text())
        page.set_input_files("#cover input[type=file]", files=[{"name": "r.png", "mimeType": "image/png", "buffer": subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=640x360:d=1", "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True).stdout}])
        check("rasm yuklandi", wait(lambda: channels()["Orqaga"]["cover"], 20))
        r = ctx.request.get("https://%s/v/%s.jpg" % (VIDEO, ids["Orqaga"]))
        check("rasm havolasi yangi rasmni beradi", r.status == 200, r.status)
        page.click("text=Kanalni o‘chirish")
        check("kanal o‘chirildi", wait(lambda: "Orqaga" not in channels(), 15))
        check("diskdagi yozuvi ham o‘chdi", wait(lambda: sh("panel", "ls -d /var/lib/tasma/live/%s /var/lib/tasma/hls/%s" % (ids["Orqaga"], ids["Orqaga"]), False).stdout.strip() == "", 60, 2))
        check("panel jurnalida kalit va parol yo‘q", "streamid" not in sh("panel", "journalctl -u tasma-live --no-pager").stdout)
        check("panelda xato yo‘q", not errors, errors)
        check("tasma test", sh("panel", "tasma test").returncode == 0)
        a.context.close()
        browser.close()
    for k in list(kids):
        cut(k)
    print("\n%d ta o‘tdi, %d ta xato" % (len(e2e.passed), len(e2e.failed)))
    sys.exit(1 if e2e.failed or not e2e.passed else 0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        check("sinov oxirigacha bormadi", False, repr(e))
        raise
    finally:
        for k in list(kids):
            cut(k)
