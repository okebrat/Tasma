"""Simulated SDK only. No real advertisement host is contacted."""
import os
import tempfile
import unittest
from pathlib import Path

import ads
from playwright.sync_api import sync_playwright


class Loop(unittest.TestCase):
    def test_resume(self):
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            clip = ads.media(tmp)
            b = pw.chromium.launch(executable_path=os.environ["CHROME"])
            for mode in ("quiet", "start"):
                with self.subTest(mode=mode):
                    page = b.new_page(service_workers="block")
                    page.context.route("**/*", lambda r: r.abort())
                    ads.fake(page.context, clip)
                    page.route("https://local.test/", lambda r: r.fulfill(content_type="text/html",
                        body='<video muted id="film"></video><div id="roll"><video muted id="rollv"></video>'+
                        "".join(f'<span id="roll{x}"></span>' for x in
                                ("text","link","slot","skip","count","sound","play"))+'</div>'))
                    page.goto("https://local.test/")
                    page.add_script_tag(path=Path(__file__).resolve().parents[1]/"app/static/roll.js")
                    page.evaluate("""([mode,src])=>{
                      window.tr=s=>s; window.__yloop=mode; window.loops=0;
                      rollv.addEventListener("ended",()=>loops++);
                      film.src=src;
                      const r=TasmaRoll({cfg:{yandex:{}}, box:document.body, video:film,
                          duration:()=>1200,icon:{on:"",off:""}});
                      document.body.style.height="500px";
                      r.plan(1200);
                      r.run(r.due(0,true),()=>film.play());
                    }""", [mode,ads.AD+"/ad.mp4"])
                    page.wait_for_function("film.currentTime>0.5",timeout=60000)
                    n = page.evaluate("loops")
                    print(mode, n, page.evaluate("Math.round(performance.now())"), flush=True)
                    self.assertEqual(n,4)
                    page.close()
            b.close()


if __name__ == "__main__":
    unittest.main()
