"""Exercise actual playback and delayed segments on two loopback HTTP origins.

Use HLS_JS matching install.sh and CHROME with H.264 support. No external URLs.
The browser plays a generated test pattern with a separate silent AAC track.
"""
import http.server
import json
import os
from pathlib import Path
import socketserver
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit

import web23 as w
from countdown1302 import pinned_hls


def media(seconds=28):
    master = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="Audio",LANGUAGE="en",DEFAULT=YES,AUTOSELECT=YES,URI="a0/index.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=750000,RESOLUTION=320x180,CODECS="avc1.42c01e,mp4a.40.2",AUDIO="audio"
v180/index.m3u8
"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "master.m3u8").write_text(master)
        for track, source, codec in (
                ("v180", f"testsrc2=s=320x180:r=25:d={seconds}",
                 ["-c:v", "libx264", "-threads", "2", "-preset", "ultrafast", "-g", "50",
                  "-sc_threshold", "0", "-profile:v", "baseline", "-level", "3.0", "-pix_fmt", "yuv420p"]),
                ("a0", f"anullsrc=r=48000:cl=stereo:d={seconds}", ["-c:a", "aac", "-b:a", "96k"])):
            (root / track).mkdir()
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", source,
                            *codec, "-f", "hls", "-hls_time", "2", "-hls_playlist_type", "vod",
                            "-hls_segment_filename", "%05d.ts", "index.m3u8"],
                           cwd=root / track, check=True)
        return {"/local/" + p.relative_to(root).as_posix(): p.read_bytes()
                for p in root.rglob("*") if p.is_file()}


class Playback(w.Local):
    setUpClass = classmethod(w.Web.setUpClass.__func__)
    page = w.Web.page
    static = w.Web.static

    def server(self, files, delay):
        events = []

        class Media(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                path = urlsplit(self.path).path
                if path == "/local/ping":
                    self.send_response(204)
                    return self.end_headers()
                if path not in files:
                    return self.send_error(404)
                events.append((path, time.monotonic()))
                if path in delay:
                    time.sleep(1.5)
                try:
                    self.send_response(200)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Content-Type", "text/html" if path.startswith("/v/") else
                                     "video/mp2t" if path.endswith(".ts") else "application/vnd.apple.mpegurl")
                    self.send_header("Content-Length", str(len(files[path])))
                    self.end_headers()
                    self.wfile.write(files[path])
                except (BrokenPipeError, ConnectionResetError):
                    pass  # the player's faster request won

        server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Media)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return "http://127.0.0.1:%d" % server.server_address[1], events

    def test_delayed_video_and_separate_audio(self):
        files, js = media(), pinned_hls()
        low, high = (["/local/" + track + f"/{n:05}.ts" for track in ("v180", "a0")]
                     for n in (2, 10))
        first, main = self.server(files, set(low + high))
        second, alternate = self.server(files, set())
        w.c.set_setting(self.db, "player_lang", "en")
        vid = "filmaaaa11"
        self.db.execute("UPDATE videos SET duration=?, audio=? WHERE id=?",
                        (28, json.dumps([{"name": "Audio", "lang": "en", "default": True, "n": 0}]), vid))
        path = "/v/" + vid
        # The document must come from the actual HTTP server as well. A
        # synthetic document can have a different local network classification.
        files[path] = self.open(path, Referer="https://film.test/").data
        calls = []

        def serve(route, url):
            if "http://" + url.netloc not in (first, second):
                return route.abort()
            if url.path in files or url.path == "/local/ping":
                return route.continue_()
            if url.path == "/static/hls.min.js":
                return route.fulfill(body=js, content_type="application/javascript")
            if url.path.startswith("/play/v/"):
                response = self.open(url.path + "?" + url.query)
                calls.append(response.status_code)
                data = response.json
                data.update(base=first + "/local", alt=second + "/local", more=1,
                            src=first + "/local/master.m3u8", node="main",
                            levels=[dict(q=180, w=320, fps=25, avg=600000)])
                return route.fulfill(json=data)
            if url.path.startswith("/static/"):
                return self.static(route, url)
            return route.abort()

        engine = os.environ.get("DUAL_BROWSER", "chromium")
        page = self.page(engine, serve, viewport=dict(width=960, height=540))
        page.goto(first + path)
        page.wait_for_function("window.Hls && Hls.isSupported()")
        page.evaluate(r"""()=>{
          const v=document.querySelector('#video');
          window.stalls=[]; window.samples=[]; window.sent=[];
          // Measure the decision at the player. Browser routing and delivery
          // to two different HTTP servers add different scheduling delays.
          const xhr=XMLHttpRequest.prototype, open=xhr.open, send=xhr.send, urls=new WeakMap();
          xhr.open=function(method,url,...rest) {
            urls.set(this,new URL(url,location.href));
            return open.call(this,method,url,...rest);
          };
          xhr.send=function(...args) {
            const u=urls.get(this);
            if(u && u.pathname.endsWith(".ts"))
              sent.push([u.pathname,u.origin===location.origin,performance.now()]);
            return send.apply(this,args);
          };
          v.addEventListener("waiting",()=>{ if (v.currentTime>0.25) stalls.push(v.currentTime); });
          setInterval(()=>{
            const b=v.buffered,t=v.currentTime;
            let n=0;
            for(let i=0;i<b.length;i++)
              if(b.start(i)<=t+0.5 && b.end(i)>t) n=b.end(i)-t;
            samples.push([performance.now(),n]);
          },25);
        }""")
        page.locator("#big").click()
        page.wait_for_function("""()=>{
            const v=document.querySelector('#video');
            return v.videoWidth>0 && v.currentTime>23;
        }""", timeout=42000)
        samples, sent, stalls, frames, audio = page.evaluate("""()=>{
            const v=document.querySelector('#video');
            return [samples,sent,stalls,v.getVideoPlaybackQuality().totalVideoFrames,
                    v.webkitAudioDecodedByteCount ?? null];
        }""")
        page.close()
        self.assertEqual(calls, [200])
        self.assertGreater(frames, 100)
        if audio is not None:
            self.assertGreater(audio, 0)
        self.assertEqual(stalls, [])
        self.assertCountEqual([path for path, _ in alternate], low)
        for path in low + high:
            starts = [t for p, t in main if p == path]
            self.assertEqual(len(starts), 1, path)
            times = [(local, t) for p, local, t in sent if p == path]
            self.assertEqual([local for local, _ in times], [True, False] if path in low else [True])
            target = times[0][1] + 300
            sample, ahead = min(samples, key=lambda s: abs(s[0] - target))
            self.assertLess(abs(sample - target), 200)
            delay = arrival = None
            if path in low:
                self.assertLessEqual(ahead, 12)
                delay = round(times[1][1] - times[0][1])
                arrival = round((dict(alternate)[path] - starts[0]) * 1000)
                self.assertTrue(250 <= delay <= 800, delay)
            else:
                self.assertGreater(ahead, 12)
            print(engine, path, "buffer (s)", round(ahead, 2), "sent/arrival (ms)", delay, arrival, flush=True)
        print(engine, "frames", frames, "audio bytes", audio, "stalls", len(stalls), flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
