"""Countdown to real, silent HLS playback. No external browser requests.

Point CHROME at a Chromium build with H.264 playback, HLS_JS at the hls.min.js
specified by install.sh. Use a separate process for this Playwright suite.
"""
import base64
import hashlib
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unittest
from urllib.parse import urlsplit

import web23 as w


def pinned_hls():
    lib = Path(os.getenv("HLS_JS", w.ROOT / "app/static/hls.min.js"))
    js = lib.read_bytes()
    pin = re.search(r"HLSJS_SHA=(\S+)", (w.ROOT / "install.sh").read_text())[1]
    if base64.b64encode(hashlib.sha256(js).digest()).decode() != pin:
        raise ValueError("HLS_JS does not match install.sh")
    return js


class Countdown(w.Local):
    page = w.Web.page
    static = w.Web.static

    @classmethod
    def setUpClass(cls):
        cls.js = pinned_hls()
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([
                "ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                "testsrc2=s=320x180:r=25:d=16", "-c:v", "libx264", "-threads", "2",
                "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-g", "50",
                "-hls_time", "2", "-hls_list_size", "0", "master.m3u8"
            ], cwd=folder, check=True)
            cls.media = {p.name: p.read_bytes() for p in Path(folder).iterdir()}
        w.Web.setUpClass.__func__(cls)

    def test_webinar(self):
        self.watch(True)

    def test_embedded_player(self):
        self.watch(False)

    def watch(self, webinar):
        engine = os.getenv("COUNTDOWN_BROWSER", "chromium")
        w.c.set_setting(self.db, "live_on", True)
        w.c.set_setting(self.db, "player_lang", "en")
        created = self.boss.post("/api/channels", headers={"X-Panel": "1"}, json={
            "title": "Dars", "sources": [{"url": "push"}]})
        self.assertEqual(created.status_code, 200)
        cid = created.json["id"]
        self.db.execute("UPDATE channels SET version=1 WHERE id=?", (cid,))
        # Simulate a ready source so the scheduled start is the only wait.
        self.put(w.app.live, "state", lambda: {cid: dict(
            state="on", source=0, error="", fresh=time.time(), since=1,
            levels=[dict(q=180, w=320, fps=25, avg=350000, copy=False)])})
        requests, pieces = [], []
        allowed = set()

        def serve(route, url):
            if url.hostname == "film.test" and url.path == "/watch":
                return route.fulfill(content_type="text/html", body=(
                    f'<iframe width="640" height="360" allow="autoplay" src="{w.CDN}/v/{cid}"></iframe>'))
            if url.hostname != "cdn.test":
                return route.abort()
            path = url.path
            if path == "/static/hls.min.js":
                return route.fulfill(body=self.js, content_type="application/javascript")
            if path in allowed:
                name = path.rsplit("/", 1)[-1]
                pieces.append((time.time(), name))
                mime = "video/mp2t" if name.endswith(".ts") else "application/vnd.apple.mpegurl"
                return route.fulfill(body=self.media[name], content_type=mime)
            if path.startswith(("/v/", "/e/", "/play/")):
                headers = route.request.headers
                response = self.open(path + "?" + url.query, Referer=headers.get("referer", ""))
                if path.startswith("/play/"):
                    requests.append((time.time(), response.status_code))
                    if response.status_code == 200:
                        folder = urlsplit(response.json["src"]).path.rsplit("/", 1)[0]
                        allowed.update(folder + "/" + name for name in self.media)
                return route.fulfill(status=response.status_code, body=response.data,
                                     content_type=response.content_type)
            return self.static(route, url)

        page = self.page(engine, serve, viewport=dict(width=980, height=720))
        at = math.ceil(time.time()) + 6
        saved = self.boss.patch("/api/channels/" + cid, headers={"X-Panel": "1"},
                                json={"event": dict(on=True, public=True, at=at)})
        self.assertEqual(saved.status_code, 200)
        page.goto(w.CDN + "/e/" + cid if webinar else w.SITE + "/watch")
        player = page.locator("iframe").element_handle().content_frame()
        note = player.locator("#note p")
        note.wait_for(state="visible")
        text = note.inner_text()
        self.assertRegex(text, r"\d\d:\d\d:\d\d")
        self.assertEqual(requests[0][1], 503)
        self.assertLess(requests[0][0], at)
        self.assertEqual(pieces, [])
        # Browsers may disallow autoplay with sound. No click or play() in this test.
        player.eval_on_selector("#video", "v => { v.muted = true; }")
        player.wait_for_function("t => document.querySelector('#note p').textContent !== t",
                                 arg=text, timeout=3500)
        player.wait_for_function("""() => {
            const v = document.querySelector('#video');
            return !v.paused && v.videoWidth > 0 && v.currentTime > 0.25;
        }""", timeout=18000)
        self.assertFalse(note.is_visible())
        self.assertTrue(any(code == 200 for _, code in requests))
        self.assertTrue(all(t >= at for t, code in requests if code == 200))
        self.assertTrue(any(name.endswith(".ts") for _, name in pieces))
        self.assertTrue(all(t >= at for t, _ in pieces))
        print(engine, "webinar" if webinar else "embed", "first HLS request after start (s)",
              round(pieces[0][0] - at, 2), flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
