"""A24 during real local WebRTC playback. See audio136.py and rtc255.sh.

Run only inside a disposable test network with a 192.0.2.10 interface.
No public media, peers or STUN servers are used. P2P_RECEIVER=firefox
selects Firefox as the second browser. For Firefox use a running audio sink.
"""

import os
import subprocess
import threading
import time
import unittest
from urllib.parse import urlsplit

import audio136 as a
from stream133 import WATCH

WAIT_TIMES = """() => {
  const v = document.querySelector('#video');
  window.waitEvents = [];
  let start;
  v.addEventListener('waiting', () => {
    if (v.currentTime <= 0.25 || start !== undefined) return;
    start = performance.now();
    waitEvents.push({at:v.currentTime, ms:null, paused:v.paused, seeking:v.seeking});
  });
  v.addEventListener('playing', () => {
    if (start === undefined) return;
    waitEvents.at(-1).ms = Math.round(performance.now() - start);
    start = undefined;
  });
}"""


class Linked(a.Playback):
    seconds = 136
    missing = "a1/00046.ts"  # 92 s, beyond the 60 s maximum initial buffer
    stun = ("stun:192.0.2.10:3478",)

    def setUp(self):
        self.assertIn("192.0.2.10/", subprocess.check_output(["ip", "-4", "addr"], text=True))
        super().setUp()
        stop = threading.Event()
        listener = threading.Thread(target=a.p2p.listen, args=(stop, 3478), daemon=True)
        listener.start()
        self.addCleanup(listener.join, 5)
        self.addCleanup(stop.set)

    def viewer(self, browser, index):
        page = browser.new_page(service_workers="block", viewport={"width": 960, "height": 540})
        self.addCleanup(page.close)
        errors = []
        self.addCleanup(self.assertEqual, errors, [])
        page.on("pageerror", lambda e: errors.append(type(e).__name__))

        def serve(route):
            u = urlsplit(route.request.url)
            if u.path.endswith(".ts"):
                self.http[index].add(u.path.split("/", 3)[-1])
            try:
                self.serve(route, u)
            except Exception as e:
                errors.append(type(e).__name__)
                route.abort()

        page.route("**/*", serve)
        page.add_init_script("(" + WATCH + ")()")
        page.add_init_script("localStorage.setItem('tasma:audio', JSON.stringify({name:'O‘zbekcha',lang:'uz'}))")
        page.goto(a.w.CDN + a.PATH)
        page.wait_for_function("window.Hls && Hls.isSupported()")
        page.evaluate(a.LISTEN)
        page.evaluate(WAIT_TIMES)
        page.locator("#big").click()
        return page

    def test_switch(self):
        browser = self.pw.chromium.launch(executable_path=os.environ["CHROME"],
                                          args=["--disable-features=WebRtcHideLocalIpsWithMdns"])
        self.addCleanup(browser.close)
        kind = os.environ.get("P2P_RECEIVER", "chromium")
        self.assertIn(kind, ("chromium", "firefox"))
        receiver = browser
        if kind == "firefox":
            receiver = self.pw.firefox.launch(
                firefox_user_prefs={"media.peerconnection.ice.obfuscate_host_addresses": False})
            self.addCleanup(receiver.close)
        print("Chromium", browser.version, "to", kind, receiver.version, flush=True)
        self.http = [set(), set()]
        lead = self.viewer(browser, 0)
        lead.wait_for_function("document.querySelector('#video').currentTime >= 9", timeout=30000)
        pages = [lead, self.viewer(receiver, 1)]
        for page in pages:
            page.wait_for_function("window.tone && Math.abs(tone()-580) < 20", timeout=17000)

        end, report = time.monotonic() + 155, 0
        while time.monotonic() < end:
            states = [page.evaluate("""() => {
              const v = document.querySelector('#video'), s = window.counts?.();
              return {at:Math.floor(v.currentTime), hz:tone(), links:s?.links, got:s?.got, gave:s?.gave,
                note:!document.querySelector('#note').hidden, said:messages.length, stalls, waitEvents,
                lang:JSON.parse(localStorage.getItem('tasma:audio')).lang};
            }""") for page in pages]
            if time.monotonic() >= report:
                print("Position, Hz, links, peer bytes, notices",
                      [[s.get(k) for k in ("at", "hz", "links", "got", "said")] for s in states], flush=True)
                report = time.monotonic() + 15
            self.assertFalse(any(s["note"] for s in states), states)
            if min(s["at"] for s in states) >= 102:
                break
            lead.wait_for_timeout(500)
        for requests in self.http:
            self.assertIn(self.missing, requests)
        self.assertEqual(self.calls[a.FIRST, self.missing], 2)
        self.assertGreaterEqual(sum(s["gave"] for s in states), sum(s["got"] for s in states))
        played = set()
        for index, (page, state) in enumerate(zip(pages, states)):
            self.assertGreaterEqual(state["at"], 102)
            self.assertAlmostEqual(state["hz"], 380, delta=20)
            self.assertEqual((state["said"], state["lang"]), (1, "uz"))
            self.assertGreater(state["links"], 0)
            pieces = page.evaluate("fromPeer.slice()")
            for key, size in pieces:
                self.assertEqual(size, len(self.files[key]))
                if key not in self.http[index] and (int(key.split("/")[1].split(".")[0]) + 1) * 2 <= state["at"]:
                    played.add(key.split("/")[0])
            print("Viewer", index, state, len(pieces), "peer pieces", flush=True)
        self.assertIn("v180", played)
        self.assertTrue({"a0", "a1"} & played, played)
        for index, state in enumerate(states):
            with self.subTest(viewer=index, waits=state["waitEvents"]):
                self.assertEqual(state["stalls"], [], "Playback had to wait after startup")


if __name__ == "__main__":
    unittest.main()
