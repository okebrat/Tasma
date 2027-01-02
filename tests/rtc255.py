"""Two native browser RTC stacks, in-memory signaling, no external STUN.
Run with tests/rtc255.sh in a throwaway network namespace.
"""

import base64
import hashlib
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from meet252 import p2p
from playwright.sync_api import sync_playwright

JS = Path(__file__).resolve().parents[1] / "app/static/p2p.js"
DATA = bytes(range(256)) * 257
SUM = base64.b64encode(hashlib.sha256(DATA).digest()[:16]).decode()


class Pair(unittest.TestCase):
    room = "sample"
    live = False
    first = 0
    level = "v720"
    checksums = SUM

    def test_firefox(self):
        self.pair("firefox")

    def test_webkit(self):
        self.pair("webkit")

    def pair(self, name):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(p2p, "BOOK", d + "/p.db"),
            sync_playwright() as pw,
        ):
            stop = threading.Event()
            listener = threading.Thread(
                target=p2p.listen, args=(stop, 3478), daemon=True
            )
            listener.start()
            self.addCleanup(listener.join, 5)
            self.addCleanup(stop.set)
            pages = []
            errors = []
            for engine in ("chromium", name):
                opts = (
                    {
                        "executable_path": os.environ["CHROME"],
                        "args": ["--disable-features=WebRtcHideLocalIpsWithMdns"],
                    }
                    if engine == "chromium"
                    else {}
                )
                if engine == "firefox":
                    opts["firefox_user_prefs"] = {
                        "media.peerconnection.ice.obfuscate_host_addresses": False
                    }
                browser = getattr(pw, engine).launch(**opts)
                page = browser.new_page(service_workers="block")
                page.on("pageerror", lambda x: errors.append(type(x).__name__))
                page.route(
                    "**/*",
                    lambda r: (
                        r.fulfill(body="<body></body>", content_type="text/html")
                        if r.request.url == "https://local.test/"
                        else r.abort()
                    ),
                )
                page.goto("https://local.test/")
                page.expose_function("panel", lambda data: p2p.meet(self.room, data))
                page.add_script_tag(path=str(JS))
                self.start_peer(page)
                pages.append(page)
            a, b = pages
            self.seed(a)
            began = time.monotonic()

            while time.monotonic() - began < 60:
                if all(p.evaluate("peer.state().links===1") for p in pages):
                    break
                a.wait_for_timeout(150)
            info = [
                p.evaluate(
                    "[ice.length,window.rtc?.connectionState,peer.state().links]"
                )
                for p in pages
            ]
            print(name, info, round(time.monotonic() - began, 2), flush=True)
            self.assertEqual([x[-1] for x in info], [1, 1], errors)
            b.wait_for_timeout(500)
            self.check_transfer(a, b)
            self.assertFalse(errors)

    def start_peer(self, page):
        page.evaluate(
            """cfg=>{
          window.ice=[];window.rtc=null;
          const Native=window.RTCPeerConnection;
          window.RTCPeerConnection=class extends Native {
            constructor(opts) {
              super(opts); window.rtc=this;
              this.addEventListener('icecandidate',e=>{if(e.candidate)ice.push(e.candidate.toJSON())});
            }
          };
          window.sumRequests=[];
          window.fetch=async (url,o)=>{
            if (url.startsWith('/play/sums/')) {
              const u = new URL(url,location.href);
              sumRequests.push([u.pathname,u.searchParams.get('from')]);
              return new Response(cfg.sums);
            }
            return Response.json(await panel(JSON.parse(o.body)));
          };
          window.peer=TasmaPeers({room:cfg.room,stun:['stun:192.0.2.10:3478'],share:true,
            live:cfg.live,level:()=>cfg.level,ahead:()=>60,at:()=>cfg.first});
        }""",
            dict(sums=self.checksums, room=self.room, live=self.live, level=self.level, first=self.first),
        )

    def seed(self, a):
        a.evaluate(
            "peer.keep('v720/0',Uint8Array.from({length:65792},(_,i)=>i%256).buffer);peer.keep('v720/1',new ArrayBuffer(32))"
        )

    def check_transfer(self, a, b):
        ok = b.evaluate("""async ()=>{let x=new Uint8Array(await peer.take('v720/0').data);
          return x.length===65792 && x.every((v,i)=>v===i%256)}""")
        self.assertTrue(ok)
        self.assertEqual(b.evaluate("peer.state().got"), len(DATA))
        print(
            "received",
            len(DATA),
            "reported sent",
            a.evaluate("peer.state().gave"),
            flush=True,
        )
        self.assertEqual(a.evaluate("peer.state().gave"), len(DATA))


if __name__ == "__main__":
    unittest.main(verbosity=2)
