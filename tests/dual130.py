"""Real player loader on two loopback HTTP servers, controlled media clock."""
import http.server
import json
import secrets
from urllib.parse import urlsplit
import subprocess
import socketserver
import threading
import time
import unittest

import web23 as w



class Dual(w.Local):
    setUpClass = classmethod(w.Web.setUpClass.__func__)
    page = w.Web.page
    static = w.Web.static
    def setUp(self):
        super().setUp()
        original = w.app.server_info
        self.put(w.app, "server_info", lambda: dict(original(), video="cdn.test", video_https=True))

    def node(self, delay):
        log = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path==w.SERIES:
                    self.send_response(200)
                    self.send_header("Content-Type","text/html")
                    self.end_headers()
                    return self.wfile.write(parts[w.SERIES])
                log.append((self.path, time.monotonic()))
                time.sleep(delay)
                try:
                    self.send_response(200)
                    self.send_header("Access-Control-Allow-Origin","*")
                    self.end_headers()
                    self.wfile.write(parts[self.path])
                except (BrokenPipeError,ConnectionResetError):
                    pass
        parts = self.parts
        srv = socketserver.ThreadingTCPServer(("127.0.0.1",0),Handler)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return "http://127.0.0.1:%d"%srv.server_address[1],log

    def test_alt_response(self):
        vid = "qismbbbb11"
        self.db.execute("UPDATE videos SET audio=? WHERE id=?",(
            json.dumps([dict(name="Audio",lang="en",default=True,n=0)]),vid))
        servers = [dict(id=n,url="https://"+n+".test",link_secret=secrets.token_hex(24))
                   for n in ("first","second")]
        calls = []
        def pick(db, row, settings, avoid, book=True):
            calls.append((set(avoid),book))
            return next(x for x in servers if x["id"] not in avoid), 1
        self.put(w.app.cluster,"pick",pick)
        res = self.open("/play/v/"+vid+"/"+vid+"?t="+w.c.page_token("v",vid))
        self.assertEqual(res.status_code,200)
        self.assertEqual([urlsplit(res.json[x]).hostname for x in ("base","alt")],
                         ["first.test","second.test"])
        self.assertEqual(res.json["audio"][0]["dir"],"a0")
        self.assertIn("first",calls[-1][0])
        self.assertFalse(calls[-1][1])

    def test_programme(self):
        w.c.set_setting(self.db, "live_on", True)
        w.c.set_setting(self.db, "player_lang", "en")
        cid = self.boss.post("/api/channels",headers={"X-Panel":"1"},
            json=dict(title="Studio",sources=[{"url":"list"}])).json["id"]
        path = "/v/"+cid
        html = self.open(path,Referer="https://film.test/").data
        fixture = (w.ROOT/"tests/media21.js").read_text().replace('node:"main"',
            'now:{title:"First",at:1},next:[{title:"Second",at:120}],node:"main"')
        def serve(r,u):
            if u.hostname != "cdn.test":
                return r.abort()
            if u.path == path:
                return r.fulfill(body=html,content_type="text/html")
            if u.path == "/static/hls.min.js":
                return r.fulfill(body=fixture,content_type="application/javascript")
            self.static(r,u)
        p = self.page("chromium",serve,timezone_id="UTC", viewport=dict(width=900,height=540))
        p.goto(w.CDN+path)
        p.wait_for_function("pending.length>0")
        p.evaluate("answer(0)")
        p.wait_for_function("document.getElementById('sub').textContent.includes('Second')",timeout=9000)
        self.assertEqual(p.locator("#sub").text_content(),"Now: First · Next at 00:02: Second")
        p.evaluate("clock=136000")
        p.wait_for_function("document.getElementById('sub').textContent==='Now: Second'",timeout=9000)

    def test_loader(self):
        self.parts = {}
        for kind, src, opts in [("main","testsrc2=s=160x90:r=25:d=2",["-c:v","libx264"]),
                                   ("audio","sine=d=2",["-c:a","aac"])]:
            self.parts["/data/"+kind+".ts"] = subprocess.check_output(
                ["ffmpeg","-v","error","-f","lavfi","-i",src,*opts,"-f","mpegts","-"])
        first, log = self.node(1.5)
        second, backup = self.node(0)
        self.set(tech=True)
        w.c.set_setting(self.db, "player_lang", "en")
        html = self.open(w.SERIES,Referer="https://film.test/").data
        self.parts[w.SERIES]=html
        fixture = (w.ROOT/"tests/media21.js").read_text().replace('base:"/hls/"+id',
                   f'base:"{first}/data", alt:"{second}/data"')
        fixture = fixture.replace("more:0","more:1").replace(
            f'base:"{first}/data"',f'base:window.secondary || "{first}/data"')
        def serve(r,u):
            if u.hostname == "127.0.0.1" and u.path in self.parts and u.port in ports:
                return r.continue_()
            if u.hostname != "127.0.0.1":
                return r.abort()
            if u.path==w.SERIES:
                return r.fulfill(body=html,content_type="text/html")
            if u.path=="/static/hls.min.js":
                return r.fulfill(body=fixture,content_type="application/javascript")
            return self.static(r,u)
        ports = [int(x.rsplit(":",1)[1]) for x in [first, second]]
        p = self.page("chromium",serve,viewport=dict(width=900,height=540))
        p.goto(first+w.SERIES)
        p.evaluate("answer(0)")
        p.wait_for_function("!!window.h")
        p.evaluate("""() => {
          Hls.DefaultConfig={loader:class {
            constructor(){this.stats={loading:{first:0}}}
            load(ctx,a,b){
              const x=this.x=new XMLHttpRequest();
              x.open("GET",ctx.url);x.responseType="arraybuffer";
              x.onprogress=()=>this.stats.loading.first=performance.now();
              x.onerror=()=>b.onError({},ctx);
              x.onload=()=>b.onSuccess({data:x.response},this.stats,ctx);
              x.send();
            }
            abortInternal(){this.x.abort()}
            abort(){this.abortInternal()}
            destroy(){}
          }};
          h.levels=[{height:720,width:1280}];h.ready();
          const v=document.querySelector("#video");
          Object.defineProperty(v,"buffered",{get:()=>({length:1,start:()=>0,end:()=>v.currentTime+window.reserve})});
          window.getPart=(type,url)=>new Promise((ok,no)=>{
            const client=new h.config.loader({});
            client.load({url,frag:{type,sn:1}}, {},{
              onSuccess:r=>ok(r.data.byteLength),onError:()=>no(Error("part")),onTimeout:no
            });
          });
        }""")
        for reserve in [3,13]:
            log.clear()
            backup.clear()
            sizes=p.evaluate("""([root,n])=>{window.reserve=n;return Promise.all(
               ["main","audio"].map(type=>getPart(type,root+"/data/"+type+".ts"))) }""",[first,reserve])
            self.assertEqual(sizes,[len(self.parts["/data/"+k+".ts"]) for k in ("main","audio")])
            self.assertEqual(len(log),2)
            delays = {path:round((t-dict(log)[path])*1000) for path,t in backup}
            print("reserve",reserve,"backup ms",delays,flush=True)
            self.assertEqual(len(backup),2 if reserve==3 else 0)
            for d in delays.values():
                self.assertTrue(250<=d<=800,d)
        p.evaluate("""()=>{const v=document.querySelector("#video");v.play();v.dispatchEvent(new Event("waiting"));
             clock+=2000;v.dispatchEvent(new Event("playing"))}""")
        p.evaluate("""url=>{
            window.secondary=url;Hls.ErrorTypes={NETWORK_ERROR:"network"};
            h.events.ERROR.forEach(fn=>fn("ERROR",{type:"network",fatal:true,details:"fixture503",response:{code:503}}))
        }""",second+"/data")
        p.wait_for_function("pending.length>1")
        p.evaluate("answer(1)")
        p.wait_for_timeout(250)
        p.keyboard.press("i")
        self.assertTrue(p.is_visible("#tech"))
        text=p.inner_text("#tech")
        for label in ["Started in","Recent events","stalled for 2.0 s","fixture503","Server change",str(ports[1])]:
            self.assertIn(label,text)


if __name__=="__main__":
    unittest.main(verbosity=2)
