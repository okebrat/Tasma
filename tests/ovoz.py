"""The audio a viewer chose does not open: the film goes on with the main one (A24).

Real Chromium and the real hls.js, all requests are answered here, nothing goes to the network.
Needs ffmpeg, Playwright and CHROME (a build with H.264). HLS_JS is the hls.js file named in install.sh.
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import web23 as w                                                      # noqa: E402

HOST, VID = "https://cdn.test", "filmaaaa11"
TRACKS = [{"name": "English", "lang": "en", "n": 0, "default": True, "ch": 2, "avg": 100000, "peak": 140000},
          {"name": "O‘zbekcha", "lang": "uz", "n": 1, "default": False, "ch": 2, "avg": 100000, "peak": 140000}]
LEVELS = [{"q": 180, "w": 320, "h": 180, "fps": 25, "avg": 450000, "peak": 900000, "codec": "avc1.42c01e"}]
SAID = "The audio “O‘zbekcha” did not open. “English” is on."


def media():
    """30 seconds: picture and two tones, cut as Tasma does it."""
    files = {"master.m3u8": w.c.master_text(LEVELS, TRACKS).encode()}
    with tempfile.TemporaryDirectory() as base:
        for name, source, args in (
                ("v180", "testsrc2=size=320x180:rate=25:d=30", ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "150", "-sc_threshold", "0",
                                                                "-profile:v", "baseline", "-level", "3.0", "-preset", "ultrafast"]),
                ("a0", "sine=frequency=380:sample_rate=48000:duration=30", ["-ac", "2", "-c:a", "aac", "-b:a", "96k"]),
                ("a1", "sine=frequency=580:sample_rate=48000:duration=30", ["-ac", "2", "-c:a", "aac", "-b:a", "96k"])):
            box = Path(base) / name
            box.mkdir()
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", source, *args, "-output_ts_offset", "1", "-hls_time", "6",
                            "-hls_playlist_type", "vod", "-hls_flags", "independent_segments", "-hls_segment_filename", "%05d.ts", "index.m3u8"],
                           cwd=box, check=True, timeout=60)
            files.update({name + "/" + x.name: x.read_bytes() for x in box.iterdir()})
    return files


def pinned():
    js = Path(os.environ.get("HLS_JS") or w.ROOT / "app/static/hls.min.js").read_bytes()
    want = re.search(r"HLSJS_SHA=([^\s;]+)", (w.ROOT / "install.sh").read_text())[1]
    assert base64.b64encode(hashlib.sha256(js).digest()).decode() == want, "HLS_JS is not the file named in install.sh"
    return js


class Sound(w.Local):
    page, static = w.Web.page, w.Web.static

    @classmethod
    def setUpClass(cls):
        cls.hls, cls.files = pinned(), media()
        w.Web.setUpClass.__func__(cls)

    def film(self, answer=lambda server, item: None, servers=1, chosen=True):
        """answer(server, item) -> None (the file as it is), a status code, or other bytes."""
        w.c.set_setting(self.db, "player_lang", "en")
        self.db.execute("UPDATE videos SET duration=30, audio=? WHERE id=?", (json.dumps(TRACKS), VID))
        path = "/v/" + VID
        html = self.open(path, Referer="https://film.test/").data
        self.calls = calls = Counter()

        def respond(route, url):
            if url.hostname != "cdn.test":
                return route.abort()
            if url.path == path:
                return route.fulfill(body=html, content_type="text/html; charset=utf-8")
            if url.path == "/static/hls.min.js":
                return route.fulfill(body=self.hls, content_type="application/javascript")
            if url.path.startswith("/static/"):
                return self.static(route, url)
            if url.path.startswith("/play/v/"):
                calls["play"] += 1
                data = self.open(url.path + "?" + url.query).json
                skip = re.search(r"not=([^&]+)", url.query)
                skip = re.split(",|%2C", skip[1]) if skip else []
                node = next((n for n in range(1, servers + 1) if "s%d" % n not in skip), servers)
                data.update(node="s%d" % node, base="%s/s%d/v1" % (HOST, node), alt=None, more=servers - 1, levels=LEVELS, src="%s/s%d/v1/master.m3u8" % (HOST, node))
                return route.fulfill(json=data)
            m = re.match(r"/s(\d)/v1/(.+)", url.path)
            if not m or m[2] not in self.files:
                return route.fulfill(status=204)
            server, item = int(m[1]), m[2]
            calls["s%d/%s" % (server, item)] += 1
            got = answer(server, item)
            if isinstance(got, int):
                return route.fulfill(status=got, body=b"")
            return route.fulfill(body=self.files[item] if got is None else got, content_type="video/mp2t" if item.endswith(".ts") else "application/vnd.apple.mpegurl")

        p = self.page("chromium", respond, viewport={"width": 800, "height": 450})
        p.set_default_timeout(25000)
        if chosen:
            p.add_init_script("""localStorage.getItem("tasma:audio") || localStorage.setItem("tasma:audio", JSON.stringify({name: "O‘zbekcha", lang: "uz"}))""")
        p.goto(HOST + path)
        p.wait_for_function("window.Hls && Hls.isSupported()")
        p.evaluate("""() => { window.said = []; new MutationObserver(() => { const s = document.querySelector("#say"); if (!s.hidden) said.push(s.textContent); })
                      .observe(document.querySelector("#say"), {attributes: true, childList: true}); }""")
        p.locator("#big").click()
        return p

    def plays(self, p, till, name, said):
        """The film gets to this second by itself, with sound, without an error window and without going back."""
        p.evaluate("""() => { const v = document.querySelector("#video"); window.top0 = 0; window.fell = 0;
                      v.addEventListener("timeupdate", () => { if (v.currentTime < top0 - 1) fell++; top0 = Math.max(top0, v.currentTime); }); }""")
        began = time.monotonic()
        p.wait_for_function("t => document.querySelector('#video').currentTime > t || !document.querySelector('#note').hidden", arg=till, timeout=40000)
        s = p.evaluate("""() => { const v = document.querySelector("#video"); return {at: v.currentTime, heard: v.webkitAudioDecodedByteCount, fell, said: [...new Set(said)],
                          note: !document.querySelector("#note").hidden, name: document.querySelector("#aud").getAttribute("aria-label"), keep: localStorage.getItem("tasma:audio")}; }""")
        print(self._testMethodName, round(time.monotonic() - began, 1), s, dict(self.calls), flush=True)
        self.assertFalse(s["note"])
        self.assertIn(name, s["name"])
        self.assertEqual((s["fell"], s["said"]), (0, [SAID] if said else []))
        self.assertGreater(s["heard"], 0)
        return s

    def gone(self, *items, servers=(1, 2, 3, 4)):
        return lambda server, item: 404 if server in servers and item in items else None

    def test_healthy(self):
        """Nothing is wrong: the remembered audio plays, no message."""
        self.plays(self.film(), 8, "O‘zbekcha", False)
        self.assertNotIn("s1/a0/index.m3u8", self.calls)

    def test_missing(self):
        """No playlist, no first piece, no second piece: the main audio is on at once, the choice is kept for the next episode."""
        for item in ("a1/index.m3u8", "a1/00000.ts", "a1/00001.ts"):
            with self.subTest(item):
                p = self.film(self.gone(item))
                s = self.plays(p, 9, "English", True)
                self.assertIn("O‘zbekcha", s["keep"])
                self.assertEqual((self.calls["s1/" + item], self.calls["play"]), (1, 1), "a missing file is not asked for again")
                p.locator("#say").wait_for(state="hidden", timeout=12000)

    def test_picked_again(self):
        """The viewer picks it once more in the menu: it is tried again, and the film still does not stop."""
        p = self.film(self.gone("a1/00001.ts"))
        self.plays(p, 2, "English", True)
        p.evaluate("said.length = 0")
        p.locator("#player").hover()
        p.locator("#aud").click()
        p.locator("#menu button", has_text="O‘zbekcha").click()
        self.plays(p, 9, "English", True)
        self.assertEqual(self.calls["s1/a1/00001.ts"], 2)

    def test_other_server(self):
        """The file is missing on one server only: the same language goes on from the other, no message."""
        for item in ("a1/index.m3u8", "a1/00001.ts"):
            with self.subTest(item):
                self.plays(self.film(self.gone(item, servers=(1,)), servers=2), 9, "O‘zbekcha", False)
                self.assertTrue(self.calls["s2/" + item])

    def test_nowhere(self):
        """It is missing on all four servers: two others are tried, then the main audio."""
        self.plays(self.film(self.gone("a1/index.m3u8"), servers=4), 9, "English", True)
        self.assertLessEqual(self.calls["play"], 3)

    def test_failing(self):
        """The server answers with an error each time for this audio."""
        self.plays(self.film(lambda server, item: 500 if item == "a1/00001.ts" else None), 9, "English", True)

    def test_damaged(self):
        """The file is there, but it is not sound."""
        for item, junk in (("a1/00001.ts", os.urandom(70000)), ("a1/index.m3u8", b"<html>error</html>")):
            with self.subTest(item):
                self.plays(self.film(lambda server, got, item=item, junk=junk: junk if got == item else None), 9, "English", True)

    def test_all_gone(self):
        """Both audios are missing: it is not about the chosen one, so the sound is not switched and the usual message comes."""
        p = self.film(self.gone("a1/index.m3u8", "a0/index.m3u8"))
        p.wait_for_function("!document.querySelector('#note').hidden", timeout=90000)
        self.assertEqual(p.evaluate("said"), [])
        self.assertLess(self.calls["play"], 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
