"""O'rnatilgan serverni haqiqiy Chrome orqali tekshiradi.

    python3 tests/e2e.py https://video.tasma.test PAROL

FIRST_URL (masalan http://172.17.0.2) berilsa, server domeni avval shu manzildagi panelda ulanadi.

film.test (ruxsatli) va evil.test (begona) saytlari 9000-portda ochiladi,
serverning o'zi SERVER_IP manzilida (odatda 127.0.0.1).
"""
import base64
import functools
import http.server
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright

import ads
import castfake

BASE, PASSWORD = sys.argv[1].rstrip("/"), sys.argv[2]
VIDEO = "https://" + os.environ["VIDEO_DOMAIN"] if os.environ.get("VIDEO_DOMAIN") else BASE   # tomoshabinlar domeni
CHROME = os.environ.get("CHROME", "/usr/bin/google-chrome")
CI = os.environ.get("GITHUB_ACTIONS") == "true"
WORK = tempfile.mkdtemp()
failed, passed = [], []


def check(name, good, info=""):
    (passed if good else failed).append(name)
    print("%s %s %s" % ("✓" if good else "✗", name, info), flush=True)
    if CI and not good:
        print("::error title=e2e::%s | %s" % (name, str(info).replace("\n", " ")[:600]), flush=True)


def wait(fn, secs=30, step=0.25):
    end = time.time() + secs
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return fn()


def make(name, secs, tones, size="1920x1080"):
    path = os.path.join(WORK, name)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=%s:r=24:d=%d" % (size, secs)]
    for _, hz in tones:
        cmd += ["-f", "lavfi", "-i", "sine=%d:d=%d" % (hz, secs)]
    cmd += ["-map", "0"]
    for i in range(len(tones)):
        cmd += ["-map", str(i + 1), "-metadata:s:a:%d" % i, "language=" + tones[i][0]]
    subprocess.run(cmd + ["-c:v", "libx264", "-preset", "ultrafast", *(["-crf", "33", "-vf", "setsar=640/639"] if size == "640x360" else ["-crf", "30"]), "-c:a", "aac", path], check=True)
    return path


def make_hevc(name, secs):
    """HDR10 video, HEVC Main 10."""
    path = os.path.join(WORK, name)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=24000/1001:d=%d" % secs, "-f", "lavfi", "-i", "sine=440:d=%d" % secs,
                    "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le", "-x265-params",
                    "log-level=error:keyint=72:open-gop=1:bframes=4:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc", "-c:a", "aac", path], check=True)
    return path


def blu_ray(path):
    """Eng sodda PGS subtitr: 6-9-soniyada pastda oq to'rtburchak."""
    def seg(t, kind, body):
        return b"PG" + struct.pack(">IIBH", int(t * 90000), 0, kind, len(body)) + body

    def look(n, first, on):
        return struct.pack(">HHBHBBBB", 1280, 720, 16, n, first, 0, 0, on) + (struct.pack(">HBBHH", 0, 0, 0, 490, 560) if on else b"")
    area, raw = b"\x01" + struct.pack(">BHHHH", 0, 490, 560, 300, 40), struct.pack(">HH", 300, 40) + b"\x00\xc1\x2c\x01\x00\x00" * 40
    with open(path, "wb") as f:
        f.write(b"".join(seg(t, k, b) for t, k, b in (
            (6, 0x16, look(0, 0x80, 1)), (6, 0x17, area), (6, 0x14, b"\0\0\x01\xeb\x80\x80\xff"), (6, 0x15, b"\0\0\0\xc0" + struct.pack(">I", len(raw))[1:] + raw), (6, 0x80, b""),
            (9, 0x16, look(1, 0, 0)), (9, 0x17, area), (9, 0x80, b""))))
    return path


def make_rich(name):
    """Subtitri, bo'limlari va o'ziga yozilgan qora hoshiyasi bor fayl."""
    path, srt, meta = (os.path.join(WORK, x) for x in (name, "gap.srt", "qism.txt"))
    with open(srt, "w", encoding="utf-8") as f:
        f.write("".join("%d\n00:00:%02d,000 --> 00:00:%02d,800\n<i>Gap</i> %d\n\n" % (i + 1, i * 2, i * 2 + 1, i) for i in range(28)))
    with open(meta, "w", encoding="utf-8") as f:
        f.write(";FFMETADATA1\n" + "".join("[CHAPTER]\nTIMEBASE=1/1\nSTART=%d\nEND=%d\ntitle=%s\n" % x for x in ((0, 8, "Boshi"), (8, 24, "Opening"), (24, 60, "Film"))))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=24:d=60", "-f", "lavfi", "-i", "sine=440:d=60", "-i", srt, "-i", meta,
                    "-itsoffset", "6", "-i", blu_ray(os.path.join(WORK, "rasm.sup")), "-map", "0", "-map", "1", "-map", "2", "-map", "4", "-map_metadata", "3", "-map_chapters", "3", "-vf", "drawbox=0:0:iw:72:black:fill,drawbox=0:ih-72:iw:72:black:fill",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-c:s:0", "srt", "-c:s:1", "copy", "-metadata:s:s:0", "language=uzb", "-metadata:s:s:1", "language=rus", path], check=True)
    return path


FREQ = """async () => {
  const v = document.querySelector('video');
  if (!window.__an) {
    const c = new AudioContext(); await c.resume();
    window.__an = c.createAnalyser(); __an.fftSize = 8192; __an.smoothingTimeConstant = 0;
    c.createMediaElementSource(v).connect(__an); __an.connect(c.destination);
  }
  await new Promise(r => setTimeout(r, 700));
  const d = new Float32Array(__an.frequencyBinCount); __an.getFloatFrequencyData(d);
  let k = 0; d.forEach((x, i) => { if (x > d[k]) k = i; });
  return d[k] < -90 ? 0 : Math.round(k * __an.context.sampleRate / __an.fftSize);
}"""
TIME = "() => document.querySelector('video').currentTime"
near = lambda got, want: abs(got - want) < 25


def main():
    film = make("Film.2024.1080p.mkv", 60, [("rus", 440), ("uzb", 880), ("eng", 1320)])
    # Birinchisi mp4: bitta sifatli H.264 qayta kodlanmasdan bo'laklanadi, player uni ham ijro eta olsin
    eps = [make("Serial.S0%dE0%d.%s" % (s, e, "mp4" if (s, e) == (1, 1) else "avi"), 12, [("uzb", hz)], "640x360")
           for s, e, hz in ((1, 1, 440), (1, 2, 880), (2, 1, 1320))]

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=[
            "--host-resolver-rules=" + ", ".join("MAP %s %s" % (u.split("/")[2], os.environ.get("SERVER_IP", "127.0.0.1"))
                                               for u in (BASE, VIDEO)) + ", MAP *.test 127.0.0.1", "--autoplay-policy=no-user-gesture-required", "--no-proxy-server"])
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 1000, "height": 700})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def login():
            page.fill("input[type=password]", PASSWORD)
            page.click("button")
            page.wait_for_selector("#nav")

        # ---- panel: server domenini ulash (IP orqali kirib)
        if os.environ.get("FIRST_URL"):
            page.goto(os.environ["FIRST_URL"])
            first = page.inner_text("form")
            page.click(".langs >> text=Русский")
            second = page.inner_text("form")
            page.click(".langs >> text=O‘zbekcha")
            check("birinchi kirish: inglizcha ochildi, til tanlanadi", "Password" in first and "Пароль" in second and "Parol" in page.inner_text("form"), (first, second))
            login()
            check("tanlangan til panelda qoldi", "Sozlamalar" in page.text_content("#nav") and page.get_attribute("html", "lang") == "uz", page.text_content("#nav"))
            dark = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
            page.click("#theme")
            light = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
            page.reload()
            page.wait_for_selector("#nav")
            check("mavzu almashdi va eslab qolindi", dark != light and page.evaluate("() => getComputedStyle(document.body).backgroundColor") == light, (dark, light))
            page.click("#theme")
            page.click("#nav >> text=Domenlar")

            def connect(domain):
                page.fill("#server-panel input >> nth=0", domain)
                page.click("#server-panel button")
            connect("yoq.tasma.invalid")
            check("DNS yozuvi yo‘q domen rad etildi", wait(lambda: "DNS yozuvi topilmadi" in page.inner_text("#server-panel"), 30), page.inner_text("#server-panel"))
            connect("xato.tasma.test")
            check("sertifikat xatosi tushunarli", wait(lambda: "yetib kelmayapti" in page.inner_text("#server-panel"), 60), page.inner_text("#server-panel"))
            check("xatodan keyin panel ishlayapti", page.evaluate("async () => (await fetch('/api/state')).status") == 200)
            connect(BASE.split("/")[2])
            try:
                page.wait_for_url(BASE + "/**", timeout=90000)
            except Exception:
                pass
            check("server domeni paneldan ulandi, HTTPS manzil ochildi", page.url.startswith(BASE), page.url)
            page.wait_for_selector("input[type=password]")
            login()
            page.click("#nav >> text=Domenlar")
            check("panel HTTPS holatini ko‘rsatdi", wait(lambda: "HTTPS ishlayapti" in page.inner_text("main"), 10))
            if VIDEO != BASE:
                page.fill("#server-video input", VIDEO.split("/")[2])
                page.click("#server-video button")
                check("video havolalari domeni ulandi", wait(lambda: page.evaluate(
                    "async () => { try { return (await (await fetch('/api/server')).json()).server.video_https } catch (e) { return false } }"), 60, 1))
                check("panel eski manzilida qoldi", wait(lambda: page.inner_text("main").count("HTTPS ishlayapti") == 2, 20) and page.url.startswith(BASE), page.url)
        else:
            page.goto(BASE + "/?lang=uz")
            login()
        page.evaluate("async () => { await fetch('/api/settings', {method: 'PATCH', headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: JSON.stringify({player_lang: 'uz'})}) }")

        # ---- panel: ruxsat beriladigan sayt, yuklash
        page.click("#nav >> text=Domenlar")
        page.fill("#sites input", "https://film.test/")
        page.click("#sites button.main")
        check("domen qo‘shildi", wait(lambda: "film.test" in page.inner_text("#sites"), 10))
        page.evaluate("() => { location.hash = '#sozlamalar' }")
        page.wait_for_selector("#f-split")
        check("sifatlarga bo‘lish boshida o‘chiq", not page.is_checked("#f-split"))
        page.check("#f-split")
        check("bo‘lish yoqildi, sifatlar ro‘yxati chiqdi", wait(lambda: "1440p" in page.inner_text("main"), 10))
        page.click("#nav >> text=Videolar")
        with page.expect_file_chooser() as fc:
            page.click("text=Video yuklash")
        fc.value.set_files(film)

        def api(method, path, data=None):
            return page.evaluate("""async ([m, u, d]) => { const r = await fetch(u, {method: m,
                headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: d ? JSON.stringify(d) : undefined});
                return r.json(); }""", [method, path, data])

        # ---- asl sifat darhol ochiladi, qolganlari ko'rib turganda tanlovga qo'shiladi
        film_now = lambda: next((v for v in api("GET", "/api/state")["videos"] if v["filename"].startswith("Film")), {})
        early = wait(lambda: film_now().get("playable") and film_now(), 90, 0.3) or {}
        check("video yuklangach darhol asl sifatda ochildi", early.get("levels") == [1080] and early.get("partial"), early)
        now = ctx.new_page()
        now.goto(BASE + "/v/" + early.get("id", "yoq"))
        img = wait(lambda: now.evaluate("() => (getComputedStyle(document.getElementById('cover')).backgroundImage.match(/url\\(\"(.+)\"\\)/) || [])[1]"), 10)
        check("playerda boshlashdan oldin rasm ko‘rindi", img and now.locator("#cover").is_visible() and now.evaluate(
            "async u => { const i = new Image(); i.src = u; await i.decode(); return i.naturalWidth }", img) == 1280, img)
        now.click("#big")
        check("asl sifat ijro etildi, rasm yopildi", wait(lambda: now.evaluate(TIME) > 2, 30) and not now.locator("#cover").is_visible(), now.evaluate(TIME))
        now.evaluate("() => { window.__shu = 1; document.querySelector('video').pause() }")

        sid = api("POST", "/api/series", {"title": "Sinov seriali"})["id"]
        wait(lambda: page.locator(".item:has-text('Film 2024')").count(), 30)
        page.reload()
        page.click("#nav >> text=Seriallar")
        page.click(".item")
        with page.expect_file_chooser() as fc:
            page.click("text=Qismlarni yuklash")
        fc.value.set_files(eps)
        check("qismlar serialning o‘zida yuklandi", wait(lambda: page.locator("#sheet[open] .ep [aria-label=Qism]").count() == 3, 60) and page.url.endswith("#seriallar"), page.url)
        page.click("#sheet >> text=Yopish")
        page.click("#nav >> text=Videolar")
        check("umumiy ro‘yxatda faqat alohida video", wait(lambda: "bo‘limida turadi: 3 ta" in page.inner_text("main") and page.locator(".rows .item").count() == 1, 15), page.inner_text("main")[:200])
        other = api("POST", "/api/series", {"title": "Бўри"})["id"]
        page.reload()
        page.click("#nav >> text=Seriallar")
        page.fill("#find", "bo'ri")
        got = [page.eval_on_selector_all("#found .item > b", "x => x.map(b => b.innerText)")]
        page.fill("#find", "sinov 2-qism")
        got += [page.eval_on_selector_all("#found .item > b", "x => x.map(b => b.innerText)"), page.eval_on_selector_all(".hits .link", "x => x.length")]
        check("qidiruv: kirill va lotin bir xil, qism ham topiladi", got == [["Бўри"], ["Sinov seriali"], 1], got)
        api("DELETE", "/api/series/" + other)
        page.reload()
        page.click("#nav >> text=Videolar")

        def ready():
            vs = api("GET", "/api/state")["videos"]
            bad = [v for v in vs if v["status"] == "error"]
            return vs if bad or (len(vs) >= 4 and all(v["status"] == "ready" for v in vs)) else None
        videos = wait(ready, 420, 2) or []
        cookies = ctx.storage_state()
        check("hamma video tayyorlandi", len(videos) >= 4 and all(v["status"] == "ready" for v in videos),
              [(v["filename"], v["status"], v["error"]) for v in videos])
        now.bring_to_front()
        at = now.evaluate(TIME)
        check("qolgan sifatlar playerda o‘zi chiqdi", wait(lambda: now.locator("#qual").is_visible() and now.inner_text("#qual").startswith("Avto"), 60) and now.evaluate("() => window.__shu") == 1)
        now.hover("video")
        now.click("#qual")
        names = now.eval_on_selector_all("#menu button", "x => x.map(b => b.innerText)")
        check("tanlovda hamma sifat", names[1:5] == ["1080p", "720p", "480p", "360p"] and re.fullmatch(r"Avto \(\d+p\)", names[0]), names)
        now.click("#menu button:text-is('360p')")
        h = wait(lambda: now.evaluate("() => document.querySelector('video').videoHeight") == 360, 30)
        now.evaluate("() => { document.querySelector('video').play() }")
        check("yangi sifat shu joydan davom etdi", h and wait(lambda: at + 1 < now.evaluate(TIME) < at + 15, 15), (at, now.evaluate(TIME)))
        size = now.viewport_size
        now.set_viewport_size({"width": 390, "height": 219})      # telefondagi player: hamma sifat menyuga sig'maydi
        now.hover("video")
        now.click("#qual")
        low = now.evaluate("""() => ['.extra', '.x'].map(x => { const b = document.querySelector('#menu ' + x), r = b.getBoundingClientRect();
            return r.bottom <= innerHeight && b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)) })""")
        full = now.evaluate("() => { const r = document.querySelector('#menu .rows'); return r.scrollHeight > r.clientHeight }")
        check("kichik playerda menyuning pastki qatori ko‘rinib turadi", low == [True, True] and full, (low, full))
        now.click("#menu .extra")
        check("texnik ma’lumot panelda yoqilmasdan ham ochiladi", now.locator("#tech").is_visible() and "360" in now.inner_text("#tech"), now.inner_text("#tech"))
        took = now.evaluate("() => [...document.querySelectorAll('#tech dt')].filter(x => x.textContent === 'Boshlanishi').map(x => x.nextSibling.textContent)[0] || ''")
        check("texnik ma’lumotda video necha soniyada boshlangani yozilgan", bool(re.match(r"^\d+\.\d s$", took)), took)
        now.set_viewport_size(size)
        now.close()
        page.bring_to_front()
        v = [x for x in videos if x["filename"].startswith("Film")][0]
        check("sifatlar", v["levels"] == [1080, 720, 480, 360], v["levels"])
        check("ovoz tartibi", [a["lang"] for a in v["audio"]] == ["ru", "uz", "en"], [a["name"] for a in v["audio"]])
        series = [s for s in api("GET", "/api/state")["series"] if s["id"] == sid][0]
        check("serial qismlari", [(e["season"], e["episode"]) for e in series["episodes"]] == [(1, 1), (1, 2), (2, 1)], series["episodes"])
        check("panelda xato yo‘q", not errors, errors)
        page.close()
        ctx.close()

        # ---- saytlar
        for name, path, extra in (("v", "/v/" + v["id"], ""), ("s", "/s/" + sid, ""), ("n", "/v/" + v["id"], "referrerpolicy=no-referrer")):
            with open(os.path.join(WORK, name + ".html"), "w") as f:
                f.write('<!doctype html><body style="margin:0"><iframe %s src="%s%s" allow="autoplay; fullscreen" '
                        'style="width:100%%;height:560px;border:0"></iframe>' % (extra, VIDEO, path))
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WORK)
        handler.func.log_message = lambda *a: None
        threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 9000), handler).serve_forever, daemon=True).start()

        def site(url):
            c = browser.new_context(ignore_https_errors=True, viewport={"width": 1000, "height": 600})
            castfake.fake(c)
            pg = c.new_page()
            pg.reqs, pg.errs = [], []
            pg.on("request", lambda r: pg.reqs.append(r.url))
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            pg.goto(url)
            time.sleep(2)
            fr = [f for f in pg.frames if f != pg.main_frame]
            return pg, (fr[0] if fr else None)

        def text(fr):
            try:
                return fr.inner_text("body", timeout=3000)
            except Exception as e:
                return "blok: " + str(e)[:80]

        pg, fr = site("http://evil.test:9000/v.html")
        check("begona sayt: yopiq", "bu saytda ochilmaydi" in text(fr), text(fr))
        pg.context.close()
        if BASE.startswith("https"):
            pg, fr = site("http://evil.test:9000/n.html")
            check("begona sayt, referer yashirilgan: yopiq", not fr.locator("#player").count(), text(fr)[:80])
            pg.context.close()
            pg, fr = site("http://film.test:9000/n.html")
            check("ruxsatli sayt, referer yashirilgan: ochiq", fr.locator("#player").count() == 1, text(fr)[:80])
            pg.context.close()

        # ---- statistika: panel boshqa oynada ochiq, tomoshabinlar kelib-ketadi
        admin = browser.new_context(ignore_https_errors=True, storage_state=cookies, viewport={"width": 390, "height": 900})
        panel = admin.new_page()
        perrs = []
        panel.on("pageerror", lambda e: perrs.append(str(e)))
        panel.goto(BASE + "/#statistika")
        live = lambda vid=None: (lambda d: (d["viewers"], d["bps"]) if vid is None else tuple(d["videos"].get(vid, (0, 0))))(
            panel.evaluate("async () => (await (await fetch('/api/stats')).json()).live"))
        check("hech kim ko‘rmayapti: 0", wait(lambda: live()[0] == 0, 60), live())

        # ---- player: haqiqiy hls.js
        pg, fr = site("http://film.test:9000/v.html")
        check("hls.js yuklandi", fr.evaluate("() => window.Hls && Hls.isSupported() ? Hls.version : ''"),
              fr.evaluate("() => window.Hls && Hls.version"))
        check("bosishdan oldin video yuklanmaydi", not [u for u in pg.reqs if ".ts" in u], [u[-40:] for u in pg.reqs][-3:])
        fr.click("#big")
        check("video ijro etildi", wait(lambda: fr.evaluate(TIME) > 2, 30), fr.evaluate(TIME))
        check("statistika: 1 tomoshabin", wait(lambda: live()[0] == 1 and live(v["id"])[0] == 1, 15), (live(), live(v["id"])))
        check("statistika: band kanal ko‘rindi", wait(lambda: live()[1] > 100000 and live(v["id"])[1] > 100000, 25), (live(), live(v["id"])))
        pg2, fr2 = site("http://film.test:9000/v.html")
        fr2.click("#big")
        check("statistika: 2 tomoshabin", wait(lambda: live(v["id"])[0] == 2, 25), live(v["id"]))
        check("statistika sahifasi: 2 va kanal", wait(lambda: panel.inner_text("[data-k=n]") == "2" and "bit/" in panel.inner_text("[data-k=bps]"), 12),
              (panel.inner_text(".figs"),))
        check("kontent ro‘yxatida ham bor", "Film 2024 1080p" in panel.inner_text("#content") and "\n2" in panel.inner_text("#content"), panel.inner_text("#content"))
        fr2.evaluate("() => document.querySelector('video').pause()")
        check("statistika: pauza qilgan sanalmaydi", wait(lambda: live(v["id"])[0] == 1, 12), live(v["id"]))
        pg2.context.close()
        check("boshida ruscha ovoz", near(fr.evaluate(FREQ), 440), fr.evaluate(FREQ))
        for lang, hz in (("O‘zbekcha", 880), ("English", 1320), ("Русский", 440)):
            fr.hover("video")
            fr.click("#aud")
            fr.click("#menu button:has-text('%s')" % lang)
            got = wait(lambda: near(fr.evaluate(FREQ), hz), 25)
            check("ovoz almashdi: " + lang, got and lang in fr.inner_text("#aud"), (fr.evaluate(FREQ), fr.inner_text("#aud")))
        for q in ("360p", "1080p"):
            fr.hover("video")
            fr.click("#qual")
            fr.click("#menu button:text-is('%s')" % q)
            h = wait(lambda: fr.evaluate("() => document.querySelector('video').videoHeight") == int(q[:-1]), 40)
            fr.hover("video")
            fr.click("#qual")
            check("tomoshabinga texnik ma’lumot faqat yoqilganda chiqadi", not fr.locator("#menu .extra").count())
            check("menyu: tanlangan sifat " + q, fr.inner_text("#menu [aria-checked=true]") == q and fr.inner_text("#menu button >> nth=0") == "Avto", fr.inner_text("#menu"))
            fr.click("#menu .x", force=True) if fr.locator("#menu .x").is_visible() else fr.press("#menu button >> nth=0", "Escape")
            check("sifat almashdi: " + q, h and fr.inner_text("#qual") == q,
                  (fr.evaluate("() => document.querySelector('video').videoHeight"), fr.inner_text("#qual")))
        fr.evaluate("() => { document.querySelector('video').currentTime = 45 }")
        check("oldinga surildi", wait(lambda: fr.evaluate(TIME) > 46.5, 25), fr.evaluate(TIME))
        seg = [u for u in pg.reqs if ".ts" in u][-1]
        check("player xatosiz", not pg.errs and not fr.locator("#note:visible").count(), pg.errs)
        pg.goto("about:blank")
        check("statistika: sahifa yopildi, 0 tomoshabin", wait(lambda: live(v["id"])[0] == 0, 60), live(v["id"]))
        pg.context.close()

        # ---- havola himoyasi
        c = browser.new_context(ignore_https_errors=True)
        pg = c.new_page()
        st = lambda u: pg.goto(u).status
        if VIDEO != BASE:
            check("video domenida panel va API ko‘rinmaydi", st(VIDEO + "/") == 404 and st(VIDEO + "/api/state") == 404 and st(VIDEO + "/login") == 404)
            panel.evaluate("() => { location.hash = '#videolar'; }")
            panel.click(".item:has-text('Film 2024')")
            code = panel.input_value("#sheetbody textarea >> nth=0")
            check("saytga qo‘yish kodi video domenida", 'src="%s/v/%s"' % (VIDEO, v["id"]) in code and "itemprop" not in code, code)
            panel.click("text=Yopish >> nth=0")
            # ---- qidiruv tizimlari: yoqilmaguncha hech narsa o'zgarmaydi
            chart, sent = VIDEO + "/sitemap/film.test.xml", "async d => (await fetch('/api/settings', {method: 'PATCH', headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: JSON.stringify(d)})).status"
            check("qidiruv o‘chiq: xarita yo‘q", c.request.get(chart).status == 404)
            check("qidiruv yoqildi", panel.evaluate(sent, {"search": {"on": True}}) == 200)
            panel.reload()
            panel.click(".item:has-text('Film 2024')")
            short = panel.input_value("#embed textarea")
            check("qidiruv yoqilganda ham kod qisqa", short.startswith("<iframe") and "itemprop" not in short, short)
            panel.click("#embed summary")
            check("tavsifli kod pastda alohida", wait(lambda: panel.locator("#embed details textarea").count() == 1, 10) and 'itemprop="embedUrl" href="%s/v/%s"' % (VIDEO, v["id"]) in panel.input_value("#embed details textarea"))
            panel.click("text=Yopish >> nth=0")
            # sahifada boshqa manbaning (manzili bizniki kabi) va bizning playerimiz, shablonda bitta qator
            with open(os.path.join(WORK, "kino.html"), "w") as f:
                f.write('<!doctype html><meta charset=utf-8><iframe id=boshqa src="http://evil.test:9000/v/%s"></iframe>%s<script src="%s/sitemap/page.js" async></script>' % (v["id"], short.replace("<iframe", "<iframe id=biz"), VIDEO))
            asked = []
            pg.on("request", lambda r: "/sitemap/" in r.url and asked.append(r.url))
            pg.goto("http://film.test:9000/kino.html?utm_source=x")
            pg.frame_locator("#biz").locator("#big").wait_for(timeout=15000)
            check("qator video haqidagi belgini o‘zi qo‘shdi", wait(lambda: pg.locator("body > [itemscope] > [itemprop=embedUrl]").count() == 1, 10)
                  and pg.get_attribute("[itemprop=embedUrl]", "href") == VIDEO + "/v/" + v["id"] and pg.get_attribute("[itemprop=url]", "href").startswith("http://film.test:9000/kino.html"), asked)
            time.sleep(5)
            check("boshqa manba playeriga tegilmadi", sorted(asked) == [VIDEO + "/sitemap/page.js", VIDEO + "/sitemap/v/" + v["id"] + ".json"] and pg.locator("[itemprop=embedUrl]").count() == 1, asked)
            r = c.request.get(chart)
            check("sayt xaritasida sahifa bor", r.status == 200 and "<loc>http://film.test:9000/kino.html</loc>" in r.text() and "%s/v/%s.jpg" % (VIDEO, v["id"]) in r.text(), (r.status, r.text()[:900]))
            check("rasm robotga ochiq", c.request.get(VIDEO + "/v/" + v["id"] + ".jpg").status == 200)
            fake = {"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"}
            check("soxta robotga player yopiq", c.request.get(VIDEO + "/v/" + v["id"], headers=fake).status == 403)
            # video sahifasini panelda mahkamlash: tashriflar uni almashtirmaydi
            panel.reload()
            panel.click(".item:has-text('Film 2024')")
            panel.click("#embed summary")
            box = panel.locator("#embed details input[type=url]")
            check("sahifa maydoni tashrifdan topilganini ko‘rsatadi", wait(lambda: box.count() == 1 and box.get_attribute("placeholder") == "http://film.test:9000/kino.html", 10), box.count() and box.get_attribute("placeholder"))
            box.fill("http://film.test:9000/asosiy-sahifa.html")
            panel.click("#embed details form button")
            check("mahkamlangan sahifa saqlandi", wait(lambda: "bo‘sh qoldirsangiz" in panel.inner_text("#embed details").lower() and box.input_value() == "http://film.test:9000/asosiy-sahifa.html", 10), panel.inner_text("#embed details"))
            r = c.request.get(chart)
            check("sayt xaritasida mahkamlangan sahifa", "<loc>http://film.test:9000/asosiy-sahifa.html</loc>" in r.text() and "<loc>http://film.test:9000/kino.html</loc>" not in r.text(), r.text()[:600])
            panel.click("text=Yopish >> nth=0")
            check("qidiruv o‘chirildi", panel.evaluate(sent, {"search": {"on": False}}) == 200 and c.request.get(chart).status == 404)
            pg.goto("about:blank")
            panel.reload()
        # ---- qo'lda yuklangan rasm
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=900x1350", "-frames:v", "1", os.path.join(WORK, "rasm.png")], check=True)
        panel.evaluate("() => { location.hash = '#videolar'; }")
        panel.click(".item:has-text('Film 2024')")
        with panel.expect_file_chooser() as fc:
            panel.click("text=Rasm yuklash")
        fc.value.set_files(os.path.join(WORK, "rasm.png"))
        check("rasm paneldan yuklandi", wait(lambda: panel.locator("text=Videodagi kadrga qaytarish").count() == 1, 20), panel.inner_text("#toast"))
        r = c.request.get(VIDEO + "/v/" + v["id"] + ".jpg", headers={"Referer": "https://film.test/"})
        check("rasm havolasi ishlaydi", r.status == 200 and r.headers["content-type"] == "image/jpeg" and "cover.jpg" in r.url, (r.status, r.url[-60:]))
        check("rasm havolasi begona saytga yopiq", c.request.get(VIDEO + "/v/" + v["id"] + ".jpg", headers={"Referer": "https://evil.test/"}).status == 403)
        pg3, fr3 = site("http://film.test:9000/v.html")
        check("playerda yuklangan rasm", wait(lambda: "cover.jpg" in fr3.evaluate("() => document.getElementById('cover').style.backgroundImage"), 10) and fr3.locator("#cover").is_visible())
        pg3.context.close()
        panel.click("text=Videodagi kadrga qaytarish")
        check("videodagi kadrga qaytdi", wait(lambda: panel.locator("text=Videodagi kadrga qaytarish").count() == 0, 20))
        panel.click("text=Yopish >> nth=0")

        check("to‘g‘ridan ochish yopiq", st(BASE + "/v/" + v["id"]) == 403)
        parts = seg.split("/")
        parts[4] = ("A" if parts[4][0] != "A" else "B") + parts[4][1:]
        check("soxta imzo yopiq", st("/".join(parts).replace(".ts", ".m3u8").replace(parts[-1].replace(".ts", ".m3u8"), "index.m3u8")) == 403)
        check("m3u8 begona domenga yopiq", c.request.get(VIDEO + "/v/" + v["id"] + ".m3u8", headers={"Origin": "https://evil.test"}).status == 403)
        r = c.request.get(VIDEO + "/v/" + v["id"] + ".m3u8", headers={"Origin": "https://film.test"})
        check("m3u8 ruxsatli domenga ochiq", r.status == 200 and "#EXT-X-MEDIA" in r.text() and re.search(r"/hls/", r.url) is not None, (r.status, r.url[:90]))
        c.close()

        # ---- telefon: ekranga tegilsa boshqaruv chiqadi, o'rtadagi katta tugma pauza qiladi
        m = browser.new_context(ignore_https_errors=True, viewport={"width": 390, "height": 640}, has_touch=True, is_mobile=True)
        pg = m.new_page()
        pg.goto("http://film.test:9000/v.html")
        fr = wait(lambda: [f for f in pg.frames if "/v/" in f.url] or None, 10)[0]
        stopped = lambda: fr.evaluate("() => document.querySelector('video').paused")
        fr.tap("#big")
        check("telefon: ijro boshlandi", wait(lambda: fr.evaluate(TIME) > 1, 30), fr.evaluate(TIME))
        check("telefon: tugmalar o‘zi yashirindi", wait(lambda: fr.locator("#player.idle").count(), 10))
        time.sleep(0.4)
        fr.tap("video", position={"x": 195, "y": 280})
        time.sleep(0.4)
        check("telefon: o‘rtada pauza tugmasi chiqdi", not stopped() and not fr.locator("#player.idle").count() and fr.get_attribute("#big", "aria-label") == "Pauza")
        fr.tap("#big")
        check("telefon: pauza bo‘ldi", wait(lambda: stopped() and fr.get_attribute("#big", "aria-label") == "Ko‘rish", 5), fr.get_attribute("#big", "aria-label"))
        at = fr.evaluate(TIME)
        fr.tap("#cfwd")
        fr.tap("#cfwd")
        check("telefon: 10 soniya oldinga, ikki marta", wait(lambda: abs(fr.evaluate(TIME) - at - 20) < 0.5, 10), (at, fr.evaluate(TIME)))
        fr.tap("#cback")
        check("telefon: 10 soniya orqaga", wait(lambda: abs(fr.evaluate(TIME) - at - 10) < 0.5, 10), (at, fr.evaluate(TIME)))
        fr.tap("#big")
        check("telefon: davom etdi", wait(lambda: not stopped(), 5))
        m.close()

        # ---- playerning boshqa ko'rinishlari: qism har birining o'z tugmasi bilan tanlanadi va rostdan ijro etiladi
        boss = browser.new_context(ignore_https_errors=True, storage_state=cookies)
        looks = boss.request.get(BASE + "/api/state").json()["looks"]

        def dress(name):
            r = boss.request.patch(BASE + "/api/settings", headers={"X-Panel": "1"}, data={"look": dict(looks[name], skin=name, title="on", arrows=True, next=True)})
            check("ko‘rinish saqlandi: " + name, r.status == 200, r.text()[:200])
        ways = {"lenta": ["#strip .back", "#strip button:has-text('2-fasl')", "#strip button:has-text('1-qism')"], "tanlov": ["#pseason", "#menu button:has-text('2-fasl')", "#menu button:has-text('1-qism')"],
                "yon": ["#epsbig", ".fold:has-text('2-fasl')", ".tiles button >> nth=0"], "sokin": ["#eps", "#seasons button:has-text('2-fasl')", "#items button:has-text('1-qism')"]}
        for skin, clicks in ways.items():
            dress(skin)
            lp, lf = site("http://film.test:9000/s.html?" + skin)
            lf.click("#big")
            began = wait(lambda: lf.evaluate(TIME) > 1, 30)
            for x in clicks:
                lf.hover("video", position={"x": 130, "y": 90})
                lf.click(x)
            check("ko‘rinish %s: 2-fasl 1-qism tanlandi va ijro etildi" % skin, began and wait(lambda: "2-fasl, 1-qism" in lf.text_content("#sub") and near(lf.evaluate(FREQ), 1320), 30), (began, lf.text_content("#sub"), lf.evaluate(FREQ)))
            check("player xatosiz: " + skin, not lp.errs, lp.errs)
            lp.context.close()
        dress("asosiy")
        preview21 = boss.request.get(BASE + "/korinish/serial").text()
        boss.close()

        # ---- serial: tomoshabin qismni o'zi tanlaydi
        pg, fr = site("http://film.test:9000/s.html")
        sub = lambda: fr.inner_text("#sub")
        fr.click("#epsbig")
        names = fr.eval_on_selector_all("#seasons button, #items button", "x => x.map(b => b.innerText.split('\\n')[0])")
        check("boshlashdan oldin ro‘yxat ochildi", names == ["1-fasl", "2-fasl", "1-qism", "2-qism"], names)
        fr.click("#items button:has-text('2-qism')")
        check("boshlashdan oldin 2-qism tanlandi", wait(lambda: fr.evaluate(TIME) > 1, 30) and "1-fasl, 2-qism" in sub(), sub())
        check("2-qismning o‘zi ijro etildi", near(fr.evaluate(FREQ), 880), fr.evaluate(FREQ))
        fr.hover("video")
        fr.click("#eps")
        fr.click("#seasons button:has-text('2-fasl')")
        fr.click("#items button:has-text('1-qism')")
        check("ko‘rayotib 2-fasl tanlandi", wait(lambda: "2-fasl, 1-qism" in sub() and near(fr.evaluate(FREQ), 1320), 30), (sub(), fr.evaluate(FREQ)))
        fr.hover("video")
        fr.click("#eps")
        fr.click("#seasons button:has-text('1-fasl')")
        fr.click("#items button:has-text('1-qism')")
        check("orqaga, 1-qismga qaytildi", wait(lambda: "1-fasl, 1-qism" in sub() and near(fr.evaluate(FREQ), 440), 30), (sub(), fr.evaluate(FREQ)))
        check("birinchi qismda “oldingi” tugmasi o‘chiq", fr.is_disabled("#prev") and fr.is_enabled("#next"))
        fr.hover("video")
        fr.click("#next")
        check("keyingi qism tugmasi", wait(lambda: "1-fasl, 2-qism" in sub() and near(fr.evaluate(FREQ), 880), 30), (sub(), fr.evaluate(FREQ)))
        fr.hover("video")
        fr.click("#prev")
        check("oldingi qism tugmasi", wait(lambda: "1-fasl, 1-qism" in sub() and near(fr.evaluate(FREQ), 440), 30), (sub(), fr.evaluate(FREQ)))

        # ---- serial: tanlanmasa, keyingi qism o'zi boshlanadi
        fr.evaluate("() => { document.querySelector('video').currentTime = 10.5 }")
        nxt = wait(lambda: "1-fasl, 2-qism" in sub() and fr.evaluate(TIME) > 1, 40)
        check("keyingi qism o‘zi boshlandi", nxt, (fr.inner_text("#sub"), fr.evaluate(TIME)))
        check("serial xatosiz", not pg.errs, pg.errs)
        # Yopilgan sahifaning "ketdim" xabari yetib kelmagan bo'lsa, u yana bir daqiqagacha sanaladi. Shu orada qisqa qism tugab, keyingisiga o'tib ketmasin
        stay = "() => { const v = document.querySelector('video'); if (v.currentTime > 7) v.currentTime = 2; }"
        check("statistika: serialda 1 tomoshabin", wait(lambda: (fr.evaluate(stay), live("s:" + sid))[1][0] == 1, 70), live("s:" + sid))

        # ---- Chromecast: soxta televizor. Film televizorda, player esa pult; uzilganda shu joyidan davom etadi
        tv = lambda f="() => window.__tv.loads": fr.evaluate(f)
        fr.hover("video")
        seen = wait(lambda: fr.is_visible("#tv"), 10)
        check("Chromecast tugmasi chiqdi", seen)
        if seen:
            fr.click("#tv")
            check("televizorga imzolangan havola yuborildi", wait(lambda: len(tv()) == 1 and tv()[0]["url"].startswith(VIDEO + "/hls/") and "2-qism" in tv()[0]["sub"], 10), tv())
            check("bu yerda ijro to‘xtadi", fr.evaluate("() => document.querySelector('video').paused") and "Zal televizori" in fr.inner_text("#tvbox"), fr.inner_text("#tvbox"))
            got = pg.context.request.get(tv()[0]["url"])       # televizor saytdan emas, o'zidan so'raydi: Referer va cookie yo'q
            check("televizor videoni ochadi", got.status == 200 and "#EXTM3U" in got.text() and got.headers.get("access-control-allow-origin") == "*", got.status)
            fr.click("#next")
            check("televizorda keyingi qism", wait(lambda: len(tv()) == 2 and "2-fasl, 1-qism" in tv()[1]["sub"], 10), tv())
            fr.evaluate("() => { __tv.tick(7); __tv.stop() }")
            check("televizor uzildi: shu joyidan davom etadi", wait(lambda: not fr.is_visible("#tvbox") and fr.inner_text("#time").startswith("0:07"), 10), fr.inner_text("#time"))
            fr.click("#play")
            check("bu yerda yana ijro etildi", wait(lambda: 7 <= fr.evaluate(TIME) < 12 and not fr.evaluate("() => document.querySelector('video').paused"), 20), fr.evaluate(TIME))
            check("Chromecast xatosiz", not pg.errs, pg.errs)
        pg.context.close()

        # ---- hudud cheklovi: haqiqiy baza yuklangan, keyin sinov tarmog'i "O'zbekiston" deb belgilanadi
        if CI:
            ask = lambda m, u, d=None: panel.evaluate("""async ([m, u, d]) => (await fetch(u, {method: m, headers: {'X-Panel': '1', 'Content-Type': 'application/json'},
                body: d ? JSON.stringify(d) : undefined})).json()""", [m, u, d])
            def inside(code):
                r = subprocess.run(["docker", "exec", "server", "bash", "-c", "set -a; . /etc/tasma/env; cd /opt/tasma && PYTHONDONTWRITEBYTECODE=1 python3 -c \"$1\"", "-", code], capture_output=True, text=True)
                return (r.stdout + r.stderr).strip()
            check("davlatlar bazasi o‘zi yuklandi", wait(lambda: ask("GET", "/api/state")["geo"]["ready"], 150, 2))
            check("davlat to‘g‘ri aniqlanadi", inside("import geo; print(geo.country('213.230.64.1'), geo.country('8.8.8.8'), geo.country('2a02:6b8::1'))") == "UZ US RU")
            swap = inside("import geo, shutil, os; shutil.copy(geo.PATH, '/root/geo.bin'); geo.build(['2886729728,2887778303,UZ'], []); shutil.chown(geo.PATH, 'tasma', 'www-data'); print('ok')")
            rule = lambda mode, *names: ask("PATCH", "/api/settings", {"geo": {"mode": mode, "list": list(names)}})
            check("sinov bazasi qo‘yildi", swap == "ok" and rule("only", "DE").get("ok"), swap)
            pg, fr = site("http://film.test:9000/v.html")
            check("boshqa hududda player o‘rnida xabar", "hududingizda ko‘rsatilmaydi" in text(fr) and not fr.locator("#player").count(), text(fr))
            pg.context.close()
            ask("PATCH", "/api/videos/" + v["id"], {"geo": {"mode": "only", "list": ["UZ"]}})
            pg, fr = site("http://film.test:9000/v.html")
            fr.click("#big")
            check("videoning o‘z qoidasi ustun: ochildi va ijro etildi", wait(lambda: fr.evaluate(TIME) > 1, 30))
            pg.context.close()
            ask("PATCH", "/api/videos/" + v["id"], {"geo": None})
            rule("off")
            inside("import geo, shutil; shutil.copy('/root/geo.bin', geo.PATH); shutil.chown(geo.PATH, 'tasma', 'www-data')")

        # ---- sifatlar har bir videoga tanlanadi: olib tashlash va qo'shish, tomoshabin ko'rib turganda
        change = lambda q: panel.evaluate("""async ([id, q]) => (await fetch('/api/videos/' + id, {method: 'PATCH', headers: {'X-Panel': '1', 'Content-Type': 'application/json'},
            body: JSON.stringify({qualities: q})})).json()""", [v["id"], q])
        mine = lambda: next(x for x in panel.evaluate("async () => (await (await fetch('/api/state')).json()).videos") if x["id"] == v["id"])
        pg, fr = site("http://film.test:9000/v.html")
        fr.click("#big")
        wait(lambda: fr.evaluate(TIME) > 1, 30)
        r = change([720, 480])
        check("360p olib tashlandi", r.get("levels") == [1080, 720, 480] and r.get("status") == "ready", r)
        fr.hover("video")
        fr.click("#qual")
        fr.click("#menu button:text-is('360p')")
        at = fr.evaluate(TIME)
        check("olib tashlangan sifatni tanlagan tomoshabinda film to‘xtab qolmadi", wait(lambda: fr.evaluate(TIME) > at + 4 and not fr.locator("#note:visible").count(), 40), (at, fr.evaluate(TIME), fr.inner_text("#note")))
        pg.context.close()
        r = change([720, 480, 240])
        check("240p qo‘shilyapti, video ochiq", r.get("playable") and r.get("status") in ("queued", "processing"), r)
        check("240p tayyor, qolganlari joyida", wait(lambda: mine()["status"] == "ready", 200, 1) and mine()["levels"] == [1080, 720, 480, 240], mine()["levels"])

        # ---- tarix va ko'rishlar soni bazaga yoziladi (daqiqada bir marta)
        stats = lambda: panel.evaluate("async () => (await fetch('/api/stats')).json()")
        check("ko‘rishlar sanaldi", wait(lambda: stats()["views"].get(v["id"], 0) >= 1 and stats()["day"][v["id"]][0] > 1e6, 80, 2), stats()["day"])
        hist = panel.evaluate("async () => (await fetch('/api/stats/history?range=1h')).json()")["points"]
        check("grafik ma’lumoti bor", max(p[1] for p in hist) > 0 and max(p[2] for p in hist) >= 2, hist[-6:])
        panel.evaluate("() => { location.hash = '#statistika'; }")
        wait(lambda: panel.locator(".plot svg").count() == 2, 10)
        check("statistika sahifasi xatosiz", panel.locator(".plot svg").count() == 2 and not perrs, perrs)

        # ---- havola orqali yuklash: aloqa yarmida uziladi, server qolgan joyidan davom ettiradi
        if os.environ.get("FETCH_HOST"):
            six = [440, 550, 660, 60, 1320, 1650]          # 5.1 ovoz: har bir kanalda o'z tovushi
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", make("Havola.mp4", 40, [("uzb", 440)], "640x360"), "-f", "lavfi", "-i",
                            "aevalsrc='" + "|".join("0.12*sin(2*PI*%d*t)" % f for f in six) + "':c=5.1(side):s=48000:d=40", "-map", "0:v", "-map", "1", "-c:v", "copy",
                            "-c:a", "ac3", "-b:a", "448k", "-metadata:s:a:0", "language=uzb", os.path.join(WORK, "Havola51.mp4")], check=True)
            clip, asked = open(os.path.join(WORK, "Havola51.mp4"), "rb").read(), []
            hdr = open(make_hevc("Kino.HDR.mkv", 40), "rb").read()

            class Files(http.server.BaseHTTPRequestHandler):
                log_message = lambda *a: None

                def do_GET(self):
                    page_ = self.path == "/sahifa"
                    data, rng = b"<!doctype html><p>salom</p>" if page_ else hdr if "HDR" in self.path else clip, self.headers.get("Range")
                    at = int(rng[6:-1]) if rng else 0
                    asked.append((self.path, at))
                    self.send_response(206 if at else 200)
                    self.send_header("Content-Type", "text/html" if page_ else "video/mp4")
                    self.send_header("Content-Length", str(len(data) - at))
                    if at:
                        self.send_header("Content-Range", "bytes %d-%d/%d" % (at, len(data) - 1, len(data)))
                    self.end_headers()
                    self.wfile.write(data[at:] if page_ or at else data[:len(data) // 2])
            files = http.server.ThreadingHTTPServer(("0.0.0.0", 9100), Files)
            threading.Thread(target=files.serve_forever, daemon=True).start()
            at = "http://%s:9100" % os.environ["FETCH_HOST"]
            state = lambda: panel.evaluate("async () => (await (await fetch('/api/state')).json()).videos")
            named = lambda n: next((x for x in state() if x["filename"] == n), {})
            panel.evaluate("() => { location.hash = '#videolar'; }")
            panel.click("text=Havoladan")
            panel.fill("#sheet textarea", at + "/Havola.2026.mp4\n" + at + "/sahifa")
            panel.click("text=Yuklab olish")
            check("havoladan yuklandi va tayyorlandi", wait(lambda: named("Havola.2026.mp4").get("status") == "ready", 120, 1) and named("Havola.2026.mp4")["title"] == "Havola 2026", (named("Havola.2026.mp4"), asked))
            check("havola: uzilgan joyidan davom etdi", asked.count(("/Havola.2026.mp4", 0)) == 1 and ("/Havola.2026.mp4", len(clip) // 2) in asked and named("Havola.2026.mp4")["size"] == len(clip), asked)
            check("havola: sahifa bo‘lsa, sababi aytiladi", "veb-sahifa" in (named("sahifa").get("error") or ""), named("sahifa"))
            full = panel.context.new_page()
            full.goto(BASE + "/v/" + named("Havola.2026.mp4")["id"])
            full.click("#big")
            check("5.1 ovozli video ijro etildi, belgisi bor", wait(lambda: full.evaluate(TIME) > 1.5, 30) and full.get_attribute("#aud", "data-tag") == "5.1"
                  and named("Havola.2026.mp4")["audio"][0]["ch"] == 6, named("Havola.2026.mp4")["audio"])
            got = full.evaluate("""async () => { const v = document.querySelector('video'), c = new AudioContext(); await c.resume();
                const s = c.createMediaElementSource(v), sp = c.createChannelSplitter(6), an = []; s.connect(sp);
                for (let i = 0; i < 6; i++) { const a = c.createAnalyser(); a.fftSize = 16384; a.smoothingTimeConstant = 0; sp.connect(a, i); a.connect(c.destination); an.push(a); }
                await new Promise(r => setTimeout(r, 1500));
                return an.map(a => { const d = new Float32Array(a.frequencyBinCount); a.getFloatFrequencyData(d); let k = 0; d.forEach((x, i) => { if (x > d[k]) k = i; });
                    return d[k] < -80 ? 0 : Math.round(k * c.sampleRate / a.fftSize); }); }""")
            check("oltita kanal ham brauzergacha alohida yetib keldi", all(near(a, b) for a, b in zip(got, six)), got)
            full.close()

            # ---- HEVC fayl asl holicha ham uzatiladi. Linux'dagi Chrome uni ocholmaydi: H.264 nusxa chiqishi kerak
            save = lambda d: panel.evaluate("async d => (await fetch('/api/settings', {method: 'PATCH', headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: JSON.stringify(d)})).status", d)
            save({"hevc": True})
            panel.click("text=Havoladan")
            panel.fill("#sheet textarea", at + "/Kino.HDR.mkv")
            panel.click("text=Yuklab olish")
            wait(lambda: named("Kino.HDR.mkv").get("status") == "ready", 180, 1)
            h = named("Kino.HDR.mkv")
            check("HEVC HDR fayl asl holicha ham tayyorlandi", (h.get("hevc") or {}).get("range") == "PQ" and h["codec"] == "hevc" and h["levels"] == [360], h)
            check("H.264 faylga HEVC qo‘shilmadi", named("Havola.2026.mp4")["hevc"] is None and named("Havola.2026.mp4")["codec"] == "h264")
            lie = """MediaSource.isTypeSupported = (f => t => /hvc1/.test(t) || f(t))(MediaSource.isTypeSupported.bind(MediaSource));
                navigator.mediaCapabilities.decodingInfo = async () => ({supported: true, smooth: true, powerEfficient: true});
                window.matchMedia = (f => q => /dynamic-range/.test(q) ? {matches: true} : f(q))(window.matchMedia.bind(window));"""
            for title, script in (("HEVC ocholmaydigan brauzer: H.264", ""), ("ocholaman deb ocholmagan brauzer: o‘zi H.264 ga o‘tdi", lie)):
                full, seen_ = panel.context.new_page(), []
                full.on("request", lambda r: seen_.append(r.url.split("?")[0].split("/", 8)[-1]) if "/hls/" in r.url else None)
                full.add_init_script(script)
                full.goto(BASE + "/v/" + h["id"])
                full.click("#big")
                check(title, wait(lambda: full.evaluate(TIME) > 3, 40) and "v360/00000.ts" in seen_ and ("hevc.m3u8" in seen_) == bool(script)
                      and not full.locator("#note:visible").count() and full.evaluate("() => document.querySelector('video').videoWidth") == 640, (seen_[:12], full.evaluate(TIME)))
                full.close()
            full = panel.context.new_page()
            full.goto(BASE + "/v/" + h["id"])
            got = full.evaluate("""async id => { const p = await (await fetch('/play/v/' + id + '/' + id + '?w=sinov&t=' + encodeURIComponent(CFG.token))).json(), out = [p.hevc.codec];
                for (const u of [p.hevc.src, p.base + '/h360/index.m3u8', p.base + '/h360/init.mp4', p.base + '/h360/00001.m4s']) {
                    const r = await fetch(u); out.push(r.status + ' ' + r.headers.get('content-type') + ' ' + ((await r.arrayBuffer()).byteLength > 100)); } return out; }""", h["id"])
            check("HEVC fayllari nginx’dan to‘g‘ri beriladi", got == ["hvc1.2.4.L63.90"] + ["200 application/vnd.apple.mpegurl true"] * 2 + ["200 video/mp4 true"] * 2, got)
            # ---- telefondan yuklash yarmida to'xtadi: fayl nomi boshqacha bo'lsa ham qolgan joyidan, eski fayl esa qayta ishga tushmaydi
            got = panel.evaluate("""async id => {
                const go = async (m, u, d) => { const r = await fetch(u, {method: m, headers: {'X-Panel': '1', 'Content-Type': d instanceof Blob ? 'application/octet-stream' : 'application/json'}, body: d instanceof Blob ? d : JSON.stringify(d || {})});
                    return [r.status, await r.json()]; };
                const [, a] = await go('POST', '/api/videos', {filename: 'telefon.mp4', size: 900000, replace: id});
                await go('PUT', '/api/videos/' + a.id + '/data?offset=0', new Blob([new Uint8Array(400000)]));
                const b = await go('POST', '/api/videos', {filename: 'IMG_1.mp4', size: 900000, replace: id, resume: a.id, compare: true});
                const blind = await go('POST', '/api/videos', {filename: 'IMG_1.mp4', size: 900000, replace: id, resume: a.id});
                const wrong = await go('POST', '/api/videos', {filename: 'IMG_1.mp4', size: 900001, replace: id, resume: a.id});
                const old = await go('POST', '/api/videos/' + id + '/retry');
                return [b[1].id === a.id, b[1].received, b[1].samples.length, blind[0], wrong[0], old[0]]; }""", h["id"])
            check("to‘xtagan yuklash davom etadi, almashtirishda eskisi qayta tayyorlanmaydi", got == [True, 400000, 8, 409, 404, 400], got)
            # ---- fayl almashtiriladi: tomoshabin ko'rib turibdi, havola o'sha
            full.click("#big")
            wait(lambda: full.evaluate(TIME) > 1, 30)
            old = panel.evaluate("async d => (await fetch('/api/videos/fetch', {method: 'POST', headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: JSON.stringify(d)})).status",
                                 {"urls": at + "/Togri.2026.mp4", "replace": h["id"]})
            swapped = wait(lambda: next((x for x in state() if x["id"] == h["id"] and x["filename"] == "Togri.2026.mp4" and x["status"] == "ready"), None), 120, 1) or {}
            check("fayl almashdi, video soni va nomi o‘sha", old == 200 and swapped.get("title") == h["title"] and swapped["hevc"] is None and swapped["swap"] is None
                  and not named("Kino.HDR.mkv"), swapped)
            full.evaluate("() => { document.querySelector('video').currentTime = 30 }")
            check("ko‘rib turgan odamda to‘xtab qolmadi", wait(lambda: full.evaluate(TIME) > 32, 40) and not full.locator("#note:visible").count(), full.evaluate(TIME))
            full.goto(BASE + "/v/" + h["id"])
            full.click("#big")
            check("o‘sha havolada yangi fayl", wait(lambda: full.evaluate(TIME) > 1, 30) and full.get_attribute("#aud", "data-tag") == "5.1", full.get_attribute("#aud", "data-tag"))
            full.close()
            save({"hevc": False})
            for x in state():
                if x.get("host"):
                    panel.evaluate("async u => { await fetch(u, {method: 'DELETE', headers: {'X-Panel': '1'}}) }", "/api/videos/" + x["id"])
            files.shutdown()

        # ---- davom ettirish: hajmi bir xil boshqa fayl aralashmaydi, telefon nomini almashtirgan o'sha fayl esa davom etadi
        one, two = os.urandom(3000000), os.urandom(3000000)
        for name, data in (("Yarim.mp4", one), ("Boshqa.mp4", two), ("IMG_7.mp4", one)):
            with open(os.path.join(WORK, name), "wb") as f:
                f.write(data)
        half = panel.evaluate("""async text => { const H = {'X-Panel': '1'};
            const a = await (await fetch('/api/videos', {method: 'POST', headers: {...H, 'Content-Type': 'application/json'}, body: JSON.stringify({filename: 'Yarim.mp4', size: 3000000})})).json();
            await fetch('/api/videos/' + a.id + '/data?offset=0', {method: 'PUT', headers: H, body: Uint8Array.from(atob(text), c => c.charCodeAt(0))}); return a.id; }""",
                              base64.b64encode(one[:1000000]).decode())
        now_ = lambda: next(({"status": x["status"], "received": x["received"]} for x in panel.evaluate("async () => (await (await fetch('/api/state')).json()).videos") if x["id"] == half), {})
        asked = []

        def resume(name):
            panel.goto(BASE + "/#videolar")
            panel.reload()
            panel.click(".item:has-text('Yarim')")
            with panel.expect_file_chooser() as fc:
                panel.click("text=Faylni tanlab davom ettirish")
            fc.value.set_files(os.path.join(WORK, name))
        panel.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
        resume("Boshqa.mp4")
        check("hajmi bir xil boshqa fayl aralashmadi", wait(lambda: asked, 15) and "boshqa fayl" in asked[0] and now_() == {"status": "uploading", "received": 1000000}, (asked, now_()))
        resume("IMG_7.mp4")
        check("nomi almashgan o‘sha fayl davom etdi", wait(lambda: now_().get("received") == 3000000 and now_()["status"] != "uploading", 30), now_())
        panel.evaluate("async id => { await fetch('/api/videos/' + id, {method: 'DELETE', headers: {'X-Panel': '1'}}) }", half)

        # ---- subtitr, intro, qora hoshiya, asl faylning o'zi o'chishi
        panel.goto(BASE + "/#videolar")
        with panel.expect_file_chooser() as fc:
            panel.click("text=Video yuklash")
        fc.value.set_files(make_rich("Boy.Film.mkv"))
        rich = lambda: next((x for x in panel.evaluate("async () => (await (await fetch('/api/state')).json()).videos") if x["filename"] == "Boy.Film.mkv"), {})
        r = wait(lambda: rich().get("status") == "ready" and rich().get("looked") and any(s["ready"] for s in rich().get("subs", [])) and rich(), 180, 1) or rich()
        check("fayldan subtitr va intro olindi", [(x["name"], x["ready"]) for x in r.get("subs", [])] == [("O‘zbekcha", None), ("Русский", True)] and r["skips"].get("intro") == {"a": 8, "b": 24, "by": "file"}, (r.get("subs"), r.get("skips")))
        check("qora hoshiya topildi", r.get("frame") and abs(r["frame"][1] - 0.1) < 0.006, r.get("frame"))
        check("asl fayl o‘zi o‘chdi", wait(lambda: not rich()["has_source"], 20), (r.get("lost"), r.get("looked")))
        full = admin.new_page()
        full.set_viewport_size({"width": 880, "height": 440})
        full.on("pageerror", lambda e: perrs.append(str(e)))
        full.goto(BASE + "/v/" + r["id"])
        full.click("#big")
        wait(lambda: full.evaluate(TIME) > 1, 30)
        full.click("#cc")
        full.click("#menu >> text=O‘zbekcha")
        check("subtitr ekranda", wait(lambda: "Gap" in full.inner_text("#subs"), 10) and full.locator("#subs i").count() == 1, full.inner_text("#subs"))
        check("tasvir hoshiyasiz, oynani to‘ldirdi", "scale(1.1" in full.eval_on_selector("video", "e => e.style.transform"), full.eval_on_selector("video", "e => e.style.transform"))
        full.click("#cc")
        full.click("#menu >> text=Русский")
        full.evaluate("() => { document.querySelector('video').currentTime = 6.3 }")
        got = wait(lambda: full.evaluate("() => { const m = document.querySelector('#subs img'); return m && m.naturalWidth ? [m.naturalWidth, m.naturalHeight] : null }"), 15)
        check("rasmli (Blu-ray) subtitr ekranda", got == [300, 40], got)
        check("intro tugmasi chiqdi", wait(lambda: full.is_visible("#leapgo"), 15), full.evaluate(TIME))
        solid = """id => { const b = document.getElementById(id).getBoundingClientRect(); let n = 0;
            for (let i = 1; i < 10; i++) for (let j = 1; j < 10; j++) if (document.elementFromPoint(b.left + b.width * i / 10, b.top + b.height * j / 10).closest('#' + id)) n++;
            return [n, Math.round(document.getElementById('seek').getBoundingClientRect().top - b.bottom)] }"""
        for size in ((440, 219), (360, 203), (880, 440)):        # telefondagi kichik oynada ham tugmaning ustini hech narsa yopmasin
            full.set_viewport_size({"width": size[0], "height": size[1]})
            full.evaluate("() => document.getElementById('player').classList.remove('idle')")
            full.wait_for_timeout(250)
            got = full.evaluate(solid, "leapgo")
            check("intro tugmasi butunligicha bosiladi, %dx%d" % size, got[0] == 81 and got[1] >= 12, got)
        full.click("#leapgo")
        check("intro o‘tkazildi", wait(lambda: 23 < full.evaluate(TIME) < 30, 10) and full.is_hidden("#leap"), full.evaluate(TIME))
        full.keyboard.press("c")
        check("subtitr o‘chirildi", wait(lambda: full.inner_text("#subs").strip() == "", 5), full.inner_text("#subs"))
        full.close()
        panel.evaluate("async u => { await fetch(u, {method: 'DELETE', headers: {'X-Panel': '1'}}) }", "/api/videos/" + r["id"])

        # ---- burchakdagi yozuv: player ochilgan saytning nomi
        mark_ = lambda on, text="": panel.evaluate("async m => (await fetch('/api/settings', {method: 'PATCH', headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: JSON.stringify({mark: m})})).status", {"on": on, "text": text})
        mark_(True)
        pg, fr = site("http://film.test:9000/v.html")
        fr.click("#big")
        dim = wait(lambda: float(fr.eval_on_selector("#mark", "e => getComputedStyle(e).opacity")) > 0.3, 20)
        check("burchakda sayt nomi chiqdi", dim and fr.inner_text("#mark") == "film.test", fr.inner_text("#mark"))
        own = panel.evaluate("async u => (await fetch(u)).text()", fr.url.split("?")[0].replace(fr.url.split("/v/")[0], BASE))
        check("panelning o‘zidagi playerda sayt nomi chiqmaydi", "window.CFG" in own and '"mark"' not in own.split("window.CFG")[1].split("</script>")[0], own[:300])
        pg.close()
        mark_(False)

        # ---- playerdagi reklama
        spot = ads.media(WORK)

        def ad_site(long=False, sdk=True, phone=False):
            x = browser.new_context(ignore_https_errors=True, viewport={"width": 390 if phone else 1000, "height": 620}, 
                                    **({"has_touch": True, "is_mobile": True} if phone else {}), **({"locale": "ru-RU", "timezone_id": "Europe/Moscow"} if sdk is None else {}))
            hits = ads.fake(x, spot, sdk)
            if long:                                       # Yandex 2 daqiqadan qisqa videoda so'ralmaydi
                x.route(VIDEO + "/v/" + v["id"], lambda r: (lambda q: r.fulfill(response=q, body=re.sub(r'"duration": ?[\d.]+', '"duration": %d' % (600 if long is True else long), q.text())))(r.fetch()))
            g = x.new_page()
            g.goto("http://film.test:9000/v.html")
            fr = wait(lambda: (g.evaluate("() => 1"), [f for f in g.frames if "/v/" in f.url])[1], 10)[0]
            fr.wait_for_selector("#big")
            wait(lambda: fr.evaluate("() => document.getElementById('cover').style.backgroundImage") != "", 10)
            return g, fr, hits
        ads.run(check, wait, ad_site, lambda a: panel.evaluate("""async a => (await fetch('/api/settings', {method: 'PATCH',
            headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: JSON.stringify({ads: a})})).json()""", a), spot)
        ads.fake(admin, spot)
        panel.reload()
        ads.panel(check, wait, panel)
        check("reklama: panelda xato yo‘q", not perrs, perrs)

        # iPhone yozuvi 16 pikseldan kichik maydonga tegilganda sahifani kattalashtiradi va shunday qoldiradi
        hand = browser.new_context(ignore_https_errors=True, viewport={"width": 390, "height": 760}, has_touch=True, is_mobile=True, storage_state=panel.context.storage_state())
        tel, small, fields = hand.new_page(), [], 0
        for at in ("sozlamalar", "videolar", "seriallar", "serverlar", "domenlar"):
            tel.goto(BASE + "/#" + at)
            tel.reload()
            tel.wait_for_selector("main *")
            for opened in ("", ".item"):
                if opened and not tel.locator("main " + opened).count():
                    continue
                if opened:
                    tel.click("main " + opened)
                time.sleep(.7)
                sizes = tel.evaluate("""() => [...document.querySelectorAll('input,select,textarea')].filter(x => !/^(checkbox|radio|range|color|file|hidden)$/.test(x.type) && x.getClientRects().length)
                    .map(x => [x.id || x.getAttribute('aria-label') || x.placeholder || x.tagName, parseFloat(getComputedStyle(x).fontSize)])""")
                fields += len(sizes)
                small += [(at, opened, *x) for x in sizes if x[1] < 16]
                wide = tel.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                small += [(at, opened, "sahifa eniga sig‘maydi", wide)] if wide > 0 else []
        check("telefonda maydonga tegilganda sahifa kattalashmaydi (%d ta maydon)" % fields, not small and fields > 15, small)
        hand.close()

        # ---- paneldan yangilash
        if os.environ.get("UPDATE_TO"):
            panel.goto(BASE + "/#sozlamalar")
            panel.reload()
            panel.on("dialog", lambda d: d.accept())
            check("yangi versiya ko‘rindi", wait(lambda: os.environ["UPDATE_TO"] in panel.inner_text("#version"), 20), panel.inner_text("main")[:300])
            panel.click("#version button.main")
            done = lambda: panel.evaluate("async () => { try { const r = await fetch('/api/update'); return r.ok ? r.json() : null } catch (e) { return null } }") or {}
            seen = []

            def bar():
                try:
                    t = panel.evaluate("() => { const b = document.getElementById('updbar'); return b ? [b.querySelector('b').innerText, b.querySelector('span').innerText] : null }")
                except Exception:                      # sahifa yangi versiya bilan qayta ochilyapti
                    return True
                if t and (not seen or seen[-1] != t):
                    seen.append(t)
                return t and t[0] == "100%"
            wait(bar, 240, 0.2)
            nums = [int(t[0][:-1]) for t in seen]
            check("yangilash chizig‘i yurib turdi", len(set(nums)) > 8 and nums == sorted(nums) and nums[-1] == 100 and len({t[1] for t in seen}) >= 3, seen)
            check("paneldan yangilandi", wait(lambda: done().get("version") == os.environ["UPDATE_TO"] and done()["job"]["state"] == "ok", 240, 3), done())
            check("yangilashdan keyin: videolar joyida, kirish saqlangan", len(panel.evaluate("async () => (await (await fetch('/api/state')).json()).videos") or []) == len(videos))
            check("yangilashdan keyin panel o‘zi yangilandi", wait(lambda: "bu eng yangisi" in panel.inner_text("body"), 20))
        admin.close()
        from player21 import run as run_player21
        for name, good, details in run_player21(browser, preview21, looks):
            check("player21 " + name, good, details)
        browser.close()

    print("\n%d ta o‘tdi, %d ta xato" % (len(passed), len(failed)))
    if CI:
        print("::notice title=e2e::%d ta o‘tdi, %d ta xato. %s" % (len(passed), len(failed), "; ".join(passed)))
    sys.exit(1 if failed or not passed else 0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        check("sinov oxirigacha bormadi", False, "%s | o‘tgan: %d" % (e, len(passed)))
        raise
