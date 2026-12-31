"""Mobile WebKit, local Flask responses; no destructive clicks."""

import unittest

import web23 as w

SCAN = """() => {
 const root=document.querySelector('dialog[open]') || document.body;
 const issues=[], width=innerWidth;
 if(root.scrollWidth>width+1) issues.push(['overflow',root.scrollWidth-width]);
 for(const n of root.querySelectorAll('input,select,textarea,button,a[href]')){
   if(!n.getClientRects().length || !n.offsetWidth || n.disabled)continue;
   const name=n.id||n.className||n.tagName;
   if(n.matches('select,textarea,input:not([type=checkbox],[type=radio],[type=color],[type=file],[type=range])')
     && parseFloat(getComputedStyle(n).fontSize)<16)issues.push(['font',name,getComputedStyle(n).fontSize]);
   if(!n.matches('button,a[href]'))continue;
   n.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
   const b=n.getBoundingClientRect();
   if(![...n.getClientRects()].some(r=>[.25,.5,.75].some(k=>n.contains(document.elementFromPoint(r.left+r.width*k,r.top+r.height/2)))))
     issues.push(['blocked',name,Math.round(b.x),Math.round(b.width)]);
 }
 return issues;
}"""


class Panel(w.Local):
    setUpClass = classmethod(w.Web.setUpClass.__func__)
    page = w.Web.page
    static = w.Web.static

    def serve(self, r, u):
        if u.hostname != "cdn.test" or r.request.method != "GET":
            return r.abort()
        if u.path == "/api/update":
            return r.fulfill(
                json={
                    "version": (w.ROOT / "app/VERSION").read_text().strip(),
                    "newer": False,
                    "job": {"state": "idle"},
                }
            )
        if u.path == "/api/import":
            return r.fulfill(json={"folder": "/sample", "files": []})
        if u.path == "/api/gpu":
            return r.abort()
        if u.path == "/" or u.path.startswith(("/lang/", "/api/")):
            res = self.boss.get(
                u.path + ("?" + u.query if u.query else ""), headers={"X-Panel": "1"}
            )
            if u.path == "/api/state":
                state = res.get_json()
                # Preview layout only. All iframe requests are blocked.
                state["settings"]["ads"]["yandex"]["on"] = True
                return r.fulfill(json=state)
            if u.path == "/api/nodes":
                return r.fulfill(
                    json=dict(
                        res.get_json(),
                        ready=True,
                        nodes=[{"name": "Sample", "id": "demo", "state": "new"}],
                    )
                )
            return r.fulfill(
                body=res.data, status=res.status_code, content_type=res.content_type
            )
        self.static(r, u)

    def test_kazakh_settings(self):
        w.c.set_setting(self.db, "lang", "kk")
        for width in (320, 390):
            with self.subTest(width=width):
                p = self.page(
                    "webkit",
                    self.serve,
                    is_mobile=True,
                    has_touch=True,
                    viewport={"width": width, "height": 820},
                )
                p.goto(w.CDN + "/#statistika")
                p.wait_for_selector("main h1")
                p.evaluate("document.fonts.ready")
                self.assertEqual(p.locator("html").get_attribute("lang"), "kk")
                gear = p.locator("nav a.gear")
                b = gear.bounding_box()
                center = b["x"] + b["width"] / 2
                print(
                    "kk",
                    width,
                    "button center",
                    center,
                    "visible width",
                    max(0, min(b["width"], width - b["x"])),
                    flush=True,
                )
                # Ask WebKit to tap the control through its normal hit testing.
                gear.tap(timeout=3000)
                p.wait_for_selector(
                    "#nav a.gear[aria-current]", state="attached", timeout=3000
                )
                self.assertEqual(p.evaluate("location.hash"), "#sozlamalar")
                self.assertLess(center, width)
                p.close()

    def test_panel(self):
        self.db.execute(
            "INSERT INTO channels(id,title,active,created) VALUES ('samplelive','Sample Live',0,1)"
        )
        self.db.execute(
            "INSERT INTO videos(id,title,filename,size,status,created) VALUES ('errorfile1','Sample Error','bad',1,'error',1)"
        )
        for code in ("uz", "en", "ru", "uk", "be", "kk"):
            w.c.set_setting(self.db, "lang", code)
            for width in (320, 390):
                with self.subTest(lang=code, width=width):
                    self.layout(code, width)

    def layout(self, code, width):
        p = self.page(
            "webkit",
            self.serve,
            is_mobile=True,
            has_touch=True,
            viewport={"width": width, "height": 820},
        )
        issues = {}

        def scan(name):
            p.evaluate("document.fonts.ready")
            p.evaluate(
                "()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))"
            )
            problems = p.evaluate(SCAN)
            if problems:
                issues[name] = problems[:6]

        p.goto(w.CDN + "/#statistika")
        self.assertEqual(p.locator("html").get_attribute("lang"), code)
        for tab, buttons in [
            ("statistika", []),
            ("videolar", ["From the server", "From a link", ".item", ".stuck button"]),
            ("seriallar", [".item"]),
            ("efir", ["Add a channel", ".item"]),
            ("serverlar", ["Add server", ".nodebox button.node"]),
            ("domenlar", []),
            ("sozlamalar", ["How to move", "Watch the sequence"]),
        ]:
            p.evaluate("tab=>location.hash=tab", tab)
            p.wait_for_selector(
                f'#nav a[href="#{tab}"][aria-current]', state="attached"
            )
            p.wait_for_selector("main h1")
            scan(tab)
            for btn in buttons:
                target = (
                    p.locator("main " + btn).first
                    if btn.startswith(".")
                    else p.locator("main")
                    .get_by_text(w.app.i18n.ui(btn, code), exact=True)
                    .first
                )
                if btn == ".item" and tab == "videolar":
                    target = p.locator("main .item").filter(has_text="Tog‘lar").first
                target.click()
                p.wait_for_selector("#sheet[open]")
                scan(tab + "/" + btn)
                if btn == ".item" and tab in ("videolar", "seriallar"):
                    sub = (
                        "Replace file" if tab == "videolar" else "Choose from uploaded"
                    )
                    p.locator("#sheet").get_by_text(
                        w.app.i18n.ui(sub, code), exact=True
                    ).first.click()
                    p.wait_for_timeout(150)
                    scan(tab + "/" + sub)
                p.evaluate('document.querySelector("#sheet").close()')
                p.wait_for_timeout(120)
        p.close()
        print(code, width, issues, flush=True)
        self.assertFalse(issues)


if __name__ == "__main__":
    unittest.main()
