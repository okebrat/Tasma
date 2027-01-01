"""Tasma 1.33+ VOD, two playing browser contexts, local HLS and real WebRTC.

Use an isolated network like rtc255.sh. CHROME must decode H.264.
HLS_JS must match install.sh. P2P_RECEIVER can be chromium, firefox or webkit.
No session values or URLs are printed.
"""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import unittest

import dualhls132 as local
from search import c
import p2p

# Observe completion of the player's requests without supplying any pieces,
# changing buffer thresholds, speeding up signaling or replacing verification.
WATCH = """()=>{
  let current;
  window.transport = [];
  window.RTCPeerConnection = new Proxy(window.RTCPeerConnection,{
    construct(target, args) {
      const peer=new target(...args), item={state:peer.connectionState, ice:0};
      peer.addEventListener('icecandidate',e=>{ if(e.candidate) item.ice++; });
      peer.addEventListener('connectionstatechange',()=>{item.state=peer.connectionState;});
      transport.push(item);
      return peer;
    }
  });
  window.fromPeer = [];
  window.stalls = [];
  Object.defineProperty(window, "TasmaPeers", {
    configurable:true, get:()=>current,
    set:ctor=>{ current=new Proxy(ctor,{apply(target, self, args){
      const peer=Reflect.apply(target, self, args), take=peer.take;
      window.counts=peer.state;
      peer.take=function(key){
        const result=take.call(this,key);
        result.data.then(b=>fromPeer.push([key,b.byteLength]),()=>{});
        return result;
      };
      return peer;
    }}); }
  });
  document.addEventListener('waiting', e=>{
    if(e.target.id==='video' && e.target.currentTime>0.25) stalls.push(e.target.currentTime);
  },true);
}"""


class Players(local.w.Local):
    setUpClass = classmethod(local.w.Web.setUpClass.__func__)
    static = local.w.Web.static
    server = local.Playback.server

    def setUp(self):
        super().setUp()
        self.assertIn("192.0.2.10/", subprocess.check_output(["ip", "-4", "addr"], text=True))
        self.put(p2p, "BOOK", str(Path(c.DATA, "p2p.db")))
        self.put(p2p, "SUMS", str(Path(c.DATA, "sums")))
        self.set(p2p={"on": True}, player_lang="en")
        self.js = local.pinned_hls()
        self.vid = "filmaaaa11"
        self.path = "/v/" + self.vid
        self.files = {}
        for url, payload in local.media(128).items():
            url = url.replace("/a0/", "/a1/")
            if url.endswith("/master.m3u8"):
                payload = payload.replace(b"a0/index", b"a1/index")
            self.files[url] = payload
            actual = Path(c.HLS, self.vid, url[len("/local/"):])
            actual.parent.mkdir(exist_ok=True)
            actual.write_bytes(payload)
        levels = [dict(q=180, w=320, fps=25, avg=600000)]
        audio = [dict(name="Audio", lang="en", default=True, n=1)]
        self.db.execute("UPDATE videos SET duration=128, levels=?, audio=? WHERE id=?",
                        (json.dumps(levels), json.dumps(audio), self.vid))
        for _ in range(5):
            if not p2p.prepare(self.db):
                break
        doc = self.open(self.path, Referer="https://film.test/")
        self.assertEqual(doc.status_code, 200)
        self.files[self.path] = doc.data
        stop = threading.Event()
        listener = threading.Thread(target=p2p.listen, args=(stop, 3478), daemon=True)
        listener.start()
        self.addCleanup(listener.join, 5)
        self.addCleanup(stop.set)
        chrome = self.pw.chromium.launch(executable_path=os.environ["CHROME"],
            args=["--disable-features=WebRtcHideLocalIpsWithMdns"])
        self.addCleanup(chrome.close)
        self.receiver = os.getenv("P2P_RECEIVER", "chromium")
        self.assertIn(self.receiver, ("chromium", "firefox", "webkit"))
        receiver = chrome
        if self.receiver != "chromium":
            opts = {"firefox_user_prefs": {"media.peerconnection.ice.obfuscate_host_addresses": False}}
            receiver = getattr(self.pw, self.receiver).launch(**(opts if self.receiver == "firefox" else {}))
            self.addCleanup(receiver.close)
        self.pair = [chrome, receiver]
        print("chromium", chrome.version, self.receiver, receiver.version, flush=True)
        self.turns = [[], []]

    def player(self, index):
        origin, received = self.server(self.files, set())
        page = self.pair[index].new_page(service_workers="block", viewport={"width": 960, "height": 540})
        self.addCleanup(page.close)
        page.add_init_script("(" + WATCH + ")()")
        errors, sums = [], []
        page.on("pageerror", lambda e: errors.append(type(e).__name__))

        def request(route):
            req = route.request
            u = local.urlsplit(req.url)
            if "http://" + u.netloc != origin:
                return route.abort()
            if u.path in self.files or u.path == "/local/ping":
                return route.continue_()
            if u.path == "/static/hls.min.js":
                return route.fulfill(body=self.js, content_type="application/javascript")
            if u.path.startswith("/static/"):
                return self.static(route, u)
            path = u.path + "?" + u.query
            if u.path.startswith("/play/v/"):
                res = self.open(path)
                if res.status_code != 200 or not res.json.get("peers"):
                    errors.append("missing media description")
                    return route.abort()
                data = res.json
                data["peers"]["stun"] = ["stun:192.0.2.10:3478"]
                data.update(base=origin + "/local", src=origin + "/local/master.m3u8", alt=None)
                return route.fulfill(json=data)
            if u.path.startswith("/play/peers/"):
                res = self.guest.post(path, data=req.post_data_buffer,
                                      content_type=req.headers.get("content-type"))
                if res.status_code == 200:
                    report = json.loads(req.post_data_buffer)
                    self.turns[index].append([report.get(k) for k in ("level", "first", "last", "at",
                                            "free", "links")] + [len(res.json[k]) for k in ("peers", "mail")])
            elif u.path.startswith("/play/sums/"):
                res = self.open(path)
                sums.append(u.path.rsplit("/", 1)[1])
            else:
                return route.abort()
            if res.status_code != 200:
                errors.append(res.status_code)
            return route.fulfill(body=res.data, content_type=res.content_type, status=res.status_code)

        page.route("**/*", request)
        page.goto(origin + self.path)
        page.locator("#big").click(timeout=10000)
        return page, received, errors, sums

    def test_video_and_audio_from_another_player(self):
        first = self.player(0)
        first[0].wait_for_function("()=>document.querySelector('#video').currentTime>=8", timeout=24000)
        second = self.player(1)
        players = [first, second]
        target = {"v180", "a1"}
        deadline = time.monotonic() + 78
        report_at = 0
        seen = set()
        while time.monotonic() < deadline:
            observed = []
            for page, _, errors, _ in players:
                self.assertFalse(errors, errors)
                state = page.evaluate("""()=>{
                    const s=window.counts?.(), v=document.querySelector('#video');
                    return [Math.floor(v.currentTime),s?.links,s?.pieces,s?.got,s?.gave,fromPeer,stalls];
                }""")
                seen.update(key.split("/")[0] for key, size in state[5])
                observed.append(state)
            if seen == target and all(s[0] >= 12 for s in observed):
                break
            if time.monotonic() >= report_at:
                for i, (page, _, _, _) in enumerate(players):
                    print("player", i, observed[i][:5], self.turns[i][-1:],
                          page.evaluate("transport.slice(-2)"), flush=True)
                report_at = time.monotonic() + 10
            second[0].wait_for_timeout(500)
        sent = sum(p.evaluate("counts().gave") for p, *_ in players)
        for state, (page, received, errors, sums) in zip(observed, players):
            print("time, links, stored, got, gave", state[:5], "verified tracks", sorted(set(sums)),
                  "pieces", dict(Counter(x.split("/")[0] for x, size in state[5])), flush=True)
            self.assertFalse(errors, errors)
            self.assertFalse(state[6], state[6])
            self.assertGreaterEqual(state[0], 12)
            self.assertGreater(state[1], 0)
            web = {p for p, _ in received}
            self.assertTrue(any(p.startswith("/local/v180/") and p.endswith(".ts") for p in web))
            self.assertTrue(any(p.startswith("/local/a1/") and p.endswith(".ts") for p in web))
            if state[5]:
                # These pieces were fetched ahead of the playhead. Keep playing
                # through them and ensure the server did not have to resend them.
                end = max(int(Path(key).stem) * 2 + 2 for key, _ in state[5])
                page.wait_for_function("t=>document.querySelector('#video').currentTime>=t",
                                       arg=end, polling=250, timeout=85000)
                now, frames, stalls = page.evaluate("""()=>{
                    const v=document.querySelector('#video');
                    return [v.currentTime,v.getVideoPlaybackQuality().totalVideoFrames,window.stalls];
                }""")
                print("Playback through peer data", round(now, 2), frames, "frames", len(stalls),
                      "stalls", flush=True)
                self.assertFalse(stalls, stalls)
                self.assertGreater(frames, 100)
                self.assertFalse(errors, errors)
                web = {p for p, _ in received}
            for key, size in state[5]:
                self.assertIn(key.split("/")[0], sums)
                self.assertNotIn("/local/" + key, web)
                self.assertEqual(size, len(self.files["/local/" + key]))
            self.assertEqual(sum(size for _, size in state[5]), state[3])
        self.assertEqual(seen, target)
        self.assertGreaterEqual(sent, sum(s[3] for s in observed))


if __name__ == "__main__":
    unittest.main(verbosity=2)
