"""Check A24 and the following episode with 5.1 AAC and P2P enabled.

TASMA_SRC points to an extracted 1.36 checkout with app/, tests/, install.sh.
Set CHROME and HLS_JS as for tests/ovoz.py. All requests stay in the fixture.
"""

from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from playwright.sync_api import TimeoutError as PlayTimeout

ROOT = Path(os.environ.get("TASMA_SRC", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT / "tests"))
import web23 as w
import p2p

FIRST, SECOND = "qismbbbb11", "qismbbbb22"
PATH = "/s/serialcc11"
TRACKS = [
    dict(name="English", lang="en", n=0, default=True, ch=6, avg=256000, peak=320000),
    dict(name="O‘zbekcha", lang="uz", n=1, default=False, ch=6, avg=256000, peak=320000),
]


def surround(ovoz, seconds=30):
    """Keep the standard test picture and replace both stereo tracks with 5.1."""
    if seconds == 30:
        files = ovoz.media()
    else:
        from dualhls132 import media

        files = {k.removeprefix("/local/"): v for k, v in media(seconds).items() if "/v180/" in k}
    files["master.m3u8"] = w.c.master_text(ovoz.LEVELS, TRACKS).encode()
    for index, frequency in enumerate((380, 580)):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                f"sine=frequency={frequency}:sample_rate=48000:duration={seconds}",
                "-af", "pan=5.1|FL=c0|FR=c0|FC=0.4*c0|LFE=0.1*c0|BL=0.3*c0|BR=0.3*c0",
                "-c:a", "aac", "-b:a", "256k", "-output_ts_offset", "1" if seconds == 30 else "0",
                "-hls_time", "6" if seconds == 30 else "2",
                "-hls_playlist_type", "vod", "-hls_segment_filename", "%05d.ts", "index.m3u8",
            ], cwd=tmp, check=True, timeout=60)
            probe = subprocess.check_output([
                "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                "stream=codec_name,channels", "-of", "json", "00000.ts",
            ], cwd=tmp)
            track = json.loads(probe)["streams"][0]
            if (track["codec_name"], track["channels"]) != ("aac", 6):
                raise RuntimeError("Expected real six-channel AAC")
            for item in Path(tmp).iterdir():
                files[f"a{index}/{item.name}"] = item.read_bytes()
    return files


# Observe a short message even if it goes away before playback is checked.
# A frequency measurement distinguishes decoded tracks independently of labels.
LISTEN = """() => {
  const video = document.querySelector('#video'), say = document.querySelector('#say');
  window.messages = [];
  new MutationObserver(() => {
    if (!say.hidden && say.textContent !== messages.at(-1)) messages.push(say.textContent);
  }).observe(say, {attributes:true, childList:true});
  document.addEventListener('click', () => {
    const context = new AudioContext(), source = context.createMediaElementSource(video);
    window.soundContext = context;
    const analyser = context.createAnalyser();
    analyser.fftSize = 4096;
    analyser.smoothingTimeConstant = 0;
    source.connect(analyser);
    analyser.connect(context.destination);
    context.resume();
    window.tone = () => {
      const bins = new Float32Array(analyser.frequencyBinCount);
      analyser.getFloatFrequencyData(bins);
      const peak = Math.max(...bins);
      return peak > -65 ? Math.round(context.sampleRate * bins.indexOf(peak) / analyser.fftSize) : 0;
    };
  }, {once:true, capture:true});
}"""


class Playback(w.Local):
    page = w.Web.page
    static = w.Web.static
    seconds = 30
    missing = "a1/00001.ts"
    stun = ()

    @classmethod
    def setUpClass(cls):
        if not (ROOT / "tests/ovoz.py").is_file():
            raise unittest.SkipTest("Set TASMA_SRC to the 1.36 checkout")
        import ovoz

        cls.hls = ovoz.pinned()
        cls.files = surround(ovoz, cls.seconds)
        cls.levels = ovoz.LEVELS
        w.Web.setUpClass.__func__(cls)

    def setUp(self):
        super().setUp()
        self.put(p2p, "BOOK", str(Path(w.c.DATA, "p2p.db")))
        self.put(p2p, "SUMS", str(Path(w.c.DATA, "sums")))
        self.set(p2p={"on": True}, player_lang="en")
        self.calls = Counter()
        self.rooms = {}
        for vid in (FIRST, SECOND):
            self.db.execute("UPDATE videos SET duration=?, levels=?, audio=? WHERE id=?",
                            (self.seconds, json.dumps(self.levels), json.dumps(TRACKS), vid))
            for name, payload in self.files.items():
                dest = Path(w.c.HLS, vid, name)
                dest.parent.mkdir(exist_ok=True)
                dest.write_bytes(payload)
        for _ in range(5):
            if not p2p.prepare(self.db):
                break
        self.doc = self.open(PATH, Referer=w.SITE + "/serial").data

    def serve(self, route, u):
        if u.hostname != "cdn.test":
            return route.abort()
        if u.path == PATH:
            return route.fulfill(body=self.doc, content_type="text/html; charset=utf-8")
        if u.path == "/static/hls.min.js":
            return route.fulfill(body=self.hls, content_type="application/javascript")
        if u.path.startswith("/static/"):
            return self.static(route, u)
        path = u.path + "?" + u.query
        if u.path.startswith("/play/s/"):
            data = self.open(path).get_json()
            vid = u.path.split("/")[-1]
            self.assertIn(vid, (FIRST, SECOND))
            self.assertTrue(data.get("peers"), "Missing P2P configuration")
            self.rooms[data["peers"]["room"]] = vid
            data["peers"]["stun"] = self.stun
            base = f"{w.CDN}/local/{vid}"
            data.update(base=base, src=base + "/master.m3u8", more=0, alt=None)
            return route.fulfill(json=data)
        if u.path.startswith("/play/peers/"):
            response = self.guest.post(path, data=route.request.post_data_buffer,
                                       content_type=route.request.headers.get("content-type"))
            self.assertEqual(response.status_code, 200)
            self.calls[self.rooms[u.path.split("/")[-1]], "P2P"] += 1
            return route.fulfill(json=response.get_json())
        if u.path.startswith("/play/sums/"):
            response = self.open(path)
            return route.fulfill(body=response.data, status=response.status_code, content_type=response.content_type)
        if u.path.startswith("/local/"):
            _, _, vid, name = u.path.split("/", 3)
            self.calls[vid, name] += 1
            if vid == FIRST and name == self.missing:
                return route.fulfill(status=404, body=b"")
            if name in self.files:
                kind = "video/mp2t" if name.endswith(".ts") else "application/vnd.apple.mpegurl"
                return route.fulfill(body=self.files[name], content_type=kind)
        return route.fulfill(status=204)


class Audio(Playback):
    def episode(self, page, vid, language, hz):
        # The player schedules its first P2P report 5–10 s after joining.
        try:
            page.wait_for_function("""([language,hz]) => {
              const video = document.querySelector('#video');
              return !document.querySelector('#note').hidden || (video.currentTime >= 12 &&
                document.querySelector('#aud').getAttribute('aria-label')?.includes(language) &&
                window.tone && Math.abs(tone()-hz) < 20);
            }""", arg=[language, hz], timeout=45000)
        except PlayTimeout:
            print("Timeout", page.evaluate("""() => {
              const v = document.querySelector('#video');
              return [v.currentTime, v.readyState, v.paused, v.muted, window.soundContext?.state,
                      window.tone?.(), document.querySelector('#aud').getAttribute('aria-label'), messages];
            }"""), dict(self.calls), flush=True)
            raise
        state = page.evaluate("""() => {
          const video = document.querySelector('#video');
          return [video.currentTime, video.getVideoPlaybackQuality().totalVideoFrames,
            tone(), document.querySelector('#note').hidden, messages,
            JSON.parse(localStorage.getItem('tasma:audio')).lang];
        }""")
        seconds, frames, peak, ok, messages, remembered = state
        print(vid, round(seconds, 1), frames, "frames", peak, "Hz", self.calls[vid, "P2P"],
              "P2P replies", messages, flush=True)
        self.assertTrue(ok)
        self.assertGreater(frames, 0)
        self.assertAlmostEqual(hz, peak, delta=20)
        self.assertEqual(remembered, "uz")
        self.assertGreater(self.calls[vid, "P2P"], 0)
        self.assertEqual(len(messages), 1)
        self.assertIn("English", messages[0])
        self.assertIn("O‘zbekcha", messages[0])

    def play(self, engine, mobile=False):
        options = dict(self.pw.devices["Pixel 5"]) if mobile else {"viewport": {"width": 960, "height": 540}}
        options.pop("default_browser_type", None)
        page = self.page(engine, self.serve, **options)
        page.set_default_timeout(20000)
        page.add_init_script("localStorage.setItem('tasma:audio', JSON.stringify({name:'O‘zbekcha',lang:'uz'}))")
        page.goto(w.CDN + PATH)
        page.wait_for_function("window.Hls && Hls.isSupported()")
        page.evaluate(LISTEN)
        page.locator("#big").click()
        self.episode(page, FIRST, "English", 380)
        self.assertEqual(self.calls[FIRST, "a1/00001.ts"], 1)
        self.assertGreater(self.calls[FIRST, "a0/index.m3u8"], 0)
        # Let normal autoplay select the next episode with no extra menu click.
        page.wait_for_function("""() => performance.getEntriesByType('resource')
            .some(r => r.name.includes('/qismbbbb22/a1/00000.ts'))""", timeout=47000)
        self.episode(page, SECOND, "O‘zbekcha", 580)
        self.assertEqual(self.calls[SECOND, "a0/index.m3u8"], 0)
        page.close()

    def test_chromium(self):
        self.play("chromium")

    def test_firefox(self):
        self.play("firefox")

    def test_mobile_emulation(self):
        self.play("chromium", mobile=True)


if __name__ == "__main__":
    unittest.main()
