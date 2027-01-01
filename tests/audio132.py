"""Local playback checks for a remembered alternate HLS track.

Run with python3 tests/audio132.py -v in a separate Python process.
Requires Flask, FFmpeg, Playwright, CHROME with H.264 and HLS_JS matching install.sh.
Requests are fulfilled locally. See tests/AI_REJA.md, A24 for the proposed behavior.
"""
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from playwright.sync_api import TimeoutError as PlayTimeout

import web23 as w
from countdown1302 import pinned_hls


ORIGIN = "https://cdn.test"
VID = "filmaaaa11"
TRACKS = [
    dict(name="Original", lang="en", n=0, default=True, ch=2, avg=100000, peak=140000),
    dict(name="Alternate", lang="uz", n=1, default=False, ch=2, avg=100000, peak=140000),
]
LEVELS = [dict(q=180, w=320, h=180, fps=25, avg=450000, peak=900000, codec="avc1.42c01e")]


def media():
    """24 seconds, separate video and two different synthetic audio tones."""
    files = {"master.m3u8": w.c.master_text(LEVELS, TRACKS).encode()}
    with tempfile.TemporaryDirectory() as base:
        for name, source, args in (
            ("v180", "testsrc2=size=320x180:rate=25:d=24", [
                "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p", "-g", "150",
                "-sc_threshold", "0", "-profile:v", "baseline", "-level", "3.0", "-preset", "ultrafast"]),
            ("a0", "sine=frequency=380:sample_rate=48000:duration=24", ["-ac", "2", "-c:a", "aac", "-b:a", "96k"]),
            ("a1", "sine=frequency=580:sample_rate=48000:duration=24", ["-ac", "2", "-c:a", "aac", "-b:a", "96k"]),
        ):
            folder = Path(base) / name
            folder.mkdir()
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", source, *args,
                "-output_ts_offset", "1", "-hls_time", "6", "-hls_playlist_type", "vod",
                "-hls_flags", "independent_segments", "-hls_segment_filename", "%05d.ts", "index.m3u8"
            ], cwd=folder, check=True, timeout=60)
            for item in folder.iterdir():
                files[name + "/" + item.name] = item.read_bytes()
    return files


class AudioFallback(w.Local):
    page = w.Web.page
    static = w.Web.static

    @classmethod
    def setUpClass(cls):
        cls.hls = pinned_hls()
        cls.files = media()
        w.Web.setUpClass.__func__(cls)

    def play(self, remembered, unavailable=None):
        w.c.set_setting(self.db, "player_lang", "en")
        self.db.execute("UPDATE videos SET duration=24, audio=? WHERE id=?", (json.dumps(TRACKS), VID))
        path = "/v/" + VID
        html = self.open(path, Referer="https://film.test/").data
        calls = Counter()
        self.assertIn("a0/index.m3u8", self.files)
        if unavailable:
            self.assertIn(unavailable, self.files)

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
                reply = self.open(url.path + "?" + url.query)
                self.assertEqual(reply.status_code, 200)
                data = reply.json
                data.update(node="main", base=ORIGIN + "/local", alt=None, more=0,
                            levels=LEVELS, src=ORIGIN + "/local/master.m3u8")
                return route.fulfill(json=data)
            if url.path in ("/local/ping", "/local/bye"):
                return route.fulfill(status=204)
            if url.path.startswith("/local/"):
                item = url.path[len("/local/"):]
                calls[item] += 1
                if item == unavailable:
                    return route.fulfill(status=404, body=b"")
                mime = "video/mp2t" if item.endswith(".ts") else "application/vnd.apple.mpegurl"
                return route.fulfill(body=self.files[item], content_type=mime)
            return route.abort()

        page = self.page("chromium", respond, viewport=dict(width=800, height=480))
        page.set_default_timeout(20000)
        if remembered:
            page.add_init_script("""localStorage.setItem("tasma:audio",
                JSON.stringify({name:"Alternate",lang:"uz"}))""")
        page.goto(ORIGIN + path)
        page.wait_for_function("window.Hls && Hls.isSupported()")
        # A media reload can reset currentTime before we sample it at the timeout.
        page.locator("#video").evaluate("""v => {
          v.maxObservedTime = 0;
          const recordTime = () => { v.maxObservedTime = Math.max(v.maxObservedTime, v.currentTime); };
          for (const event of ["timeupdate", "waiting", "pause"]) v.addEventListener(event, recordTime);
        }""")
        page.locator("#big").click()
        start = time.monotonic()
        try:
            page.wait_for_function("""() => {
              const video = document.querySelector("#video");
              return video.currentTime > 10 || !document.querySelector("#note").hidden;
            }""", timeout=65000)
        except PlayTimeout:
            # Report the actual position, requests and media state before asserting.
            pass
        state = page.evaluate("""() => {
          const v = document.querySelector("#video"), note = document.querySelector("#note");
          return {time: v.currentTime, maxTime: Math.max(v.currentTime, v.maxObservedTime),
                  frames: v.getVideoPlaybackQuality().totalVideoFrames,
                  audio: v.webkitAudioDecodedByteCount,
                  label: document.querySelector("#aud").getAttribute("aria-label"),
                  note: note.hidden ? "" : note.querySelector("p").textContent};
        }""")
        print(json.dumps(dict(remembered=remembered, missing=unavailable, elapsed=round(time.monotonic()-start, 2),
                              state=state, calls=dict(calls))), flush=True)
        if unavailable:
            self.assertGreater(calls[unavailable], 0, "The missing resource was never requested")
        goal = 0 if not remembered or unavailable else 1
        self.assertGreater(calls[f"a{goal}/index.m3u8"], 0, "No playlist request for the usable track")
        self.assertTrue(any(k.startswith(f"a{goal}/") and k.endswith(".ts") for k in calls))
        self.assertIn(TRACKS[goal]["name"], state["label"])
        self.assertFalse(state["note"])
        self.assertGreater(state["frames"], 0)
        self.assertGreater(state["audio"], 0)
        self.assertGreater(state["time"], 10)

    def test_default(self):
        self.play(False)

    def test_remembered(self):
        self.play(True)

    def test_missing_playlist(self):
        self.play(True, "a1/index.m3u8")

    def test_missing_first_segment(self):
        self.play(True, "a1/00000.ts")

    def test_missing_second_segment(self):
        self.play(True, "a1/00001.ts")


if __name__ == "__main__":
    unittest.main(verbosity=2)
