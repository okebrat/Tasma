"""Standalone with Flask + Playwright or called by the existing browser suite."""
import base64
import subprocess
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"app"))
import i18n


def run(browser, template, looks):
    results = []
    title = "Juda uzun nom " * 15 + "A" * 200
    items = [dict(id=f"v{i}", season=1, episode=i, duration=1000, title=title) for i in range(1, 121)]

    def case(name, test, skin="asosiy", width=800, clip=None):
        p = browser.new_page(viewport=dict(width=width, height=round(width*9/16)))
        p.set_default_timeout(5000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        cfg = dict(series="show", title=title, items=items, token="test", lang="uz", t=i18n.player_book("uz"),
                   look=dict(looks[skin], skin=skin, title="on", arrows=True, next=True))
        html, count = re.subn(r"window.CFG=.*?;</script>", lambda _: "window.CFG="+json.dumps(cfg)+";</script>", template, flags=re.S)
        assert count == 1

        def route(r):
            path = urlsplit(r.request.url).path
            if path == "/":
                return r.fulfill(body=html, content_type="text/html; charset=utf-8")
            if path == "/static/hls.min.js":
                return r.fulfill(path=ROOT/"tests/media21.js")
            if path in ["/static/"+x for x in ("tv.js", "player.js", "text.js", "player.css")]:
                return r.fulfill(path=ROOT/"app"/path.lstrip("/"))
            return r.abort()

        try:
            if clip:
                p.add_init_script("window.clip="+json.dumps(clip))
            p.route("**/*", route)
            p.goto("https://tasma.test/")
            p.add_style_tag(content="*{transition:none!important;animation:none!important}")
            p.evaluate("answer(0)")
            p.wait_for_function("!!window.h")
            p.evaluate("h.ready()")
            test(p)
            assert not errors, errors
            results.append((name, True, ""))
        except Exception as e:
            results.append((name, False, str(errors or e)[:320]))
        finally:
            p.close()
        print(*results[-1], flush=True)

    def switch(p):
        p.evaluate("next.click();answer(1)")
        p.wait_for_function("h.url==='/v2.m3u8'")

    def order(p, a, b):
        switch(p)
        p.evaluate("h.fire('%s')" % a)
        assert p.evaluate("calls") == 0, "early play"
        p.evaluate("h.fire('%s'); h.ready()" % b)
        assert p.evaluate("calls") == 1, "play count"

    a, b = "MEDIA_ATTACHED", "MANIFEST_PARSED"
    case("attach-first", lambda p: order(p, a, b))
    case("manifest-first", lambda p: order(p, b, a))

    def delayed(p):
        switch(p)
        p.evaluate("h.fire('MEDIA_ATTACHED');tick();tick()")
        assert p.evaluate("[calls,loads.length]") == [0, 0], p.evaluate("[calls,loads]")
        p.evaluate("h.fire('MANIFEST_PARSED')")
        assert p.evaluate("calls") == 1
    case("delayed-manifest", delayed)

    def slow(p):
        switch(p)
        p.evaluate("h.ready();h.fire('FRAG_LOADING');tick();tick();tick()")
        assert p.evaluate("[calls,loads.length]") == [1, 0]
    case("slow-fragment", slow)

    def pause(p):
        switch(p)
        p.evaluate("h.ready();play.click();tick();tick();tick();video.dispatchEvent(new Event('canplay'))")
        assert p.evaluate("[calls,video.paused]") == [1, True]
    case("manual-pause", pause)

    def blocked(p):
        switch(p)
        p.evaluate("window.denied=true;h.ready()")
        for _ in range(5):
            p.evaluate("tick()")
        n = p.evaluate("calls")
        assert 1 <= n <= 2 and p.evaluate("video.paused && player.classList.contains('paused')"), n
        p.evaluate("window.denied=false;play.click()")
        assert p.evaluate("!video.paused")
    case("play-denied", blocked)

    def rapid(p, status):
        p.evaluate("next.click();next.click();answer(2)")
        p.wait_for_function("h.url==='/v3.m3u8'")
        p.evaluate("h.ready();answer(1,%d)" % status)
        p.evaluate("() => new Promise(r=>setTimeout(r,0))")
        actual = p.evaluate("[h.url,calls,note.hidden,note.querySelector('p').textContent]")
        assert actual[:3] == ["/v3.m3u8", 1, True], actual
    for s in (200, 503):
        case("late-"+str(s), lambda p: rapid(p, s))

    def resume(p, button, start):
        p.locator("#"+button).click()
        actual = p.evaluate("[loads[0],+localStorage['tasma:pos:v1'],!resume.getClientRects().length]")
        assert actual == [start, 120 if start == 120 else 0, True], actual
    case("continue", lambda p: resume(p, "goon", 120))
    case("restart", lambda p: resume(p, "anew", 0.01))

    def memory(p, action):
        p.evaluate("goon.click();video.currentTime=183;localStorage['tasma:pos:v2']='96';next.click();"+action)
        actual = p.evaluate("['v1','v2'].map(x=>+localStorage['tasma:pos:'+x])")
        assert actual == [183, 96], actual
    case("leave-pending", lambda p: memory(p, "dispatchEvent(new Event('pagehide'))"))
    case("skip-pending", lambda p: memory(p, "next.click()"))

    if shutil.which("ffmpeg"):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"clip.webm"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=c=blue:s=64x64:r=1:d=300", "-c:v", "libvpx", str(path)], check=True)
            clip = base64.b64encode(path.read_bytes()).decode()

        def native(p):
            p.wait_for_function("video.readyState>=2")
            p.locator("#goon").click()
            p.wait_for_function("!video.paused")
            p.evaluate("video.currentTime=183")
            p.wait_for_function("!video.seeking && video.currentTime>=183")
            p.evaluate("localStorage['tasma:pos:v2']='96';next.click();next.click()")
            actual = p.evaluate("['v1','v2'].map(x=>+localStorage['tasma:pos:'+x])")
            assert actual[0] >= 183 and actual[1] == 96, actual
        case("native-skip", native, clip=clip)

    def layout(p):
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for selector in ("#goon", "#anew"):
            p.locator(selector).click(trial=True)
        p.locator("#goon").click()
        p.mouse.move(140, 78)
        if skin == "lenta":
            last = p.locator("#strip button").filter(has_text=re.compile("^120-qism")).last
        elif skin == "tanlov":
            p.locator("#pep").click()
            last = p.locator("#menu button").filter(has_text=re.compile("^120-qism")).last
        else:
            p.locator("#epsbig:visible, #eps:visible").first.click()
            last = p.locator("#items button[aria-current]").last
        last.click()
        assert p.evaluate("sub.textContent.includes('120-qism')"), p.inner_text("#sub")[:24]

    for skin in looks:
        for width in (320, 360, 480, 640, 768, 1000):
            case(f"{skin}-{width}", layout, skin, width)
    return results


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        for key in ("DATA", "RUN", "RUN_STATS"):
            os.environ["TASMA_"+key] = str(Path(tmp)/key)
        sys.path.insert(0, str(ROOT/"app"))
        import app
        app.c.init()
        with app.app.test_request_context("/"):
            app.app.preprocess_request()
            html = app.render_template("player.html", cfg={}, title="Test")
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME") or shutil.which("chromium"))
        results = run(browser, html, app.c.LOOKS)
        browser.close()
        sys.exit(int(any(not good for _, good, _ in results)))
