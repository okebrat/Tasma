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
                json={"version": "1.25.5", "newer": False, "job": {"state": "idle"}}
            )
        if u.path == "/api/import":
            return r.fulfill(json={"folder": "/sample", "files": []})
        if u.path == "/api/gpu":
            return r.abort()
        if u.path == "/" or u.path.startswith(("/lang/", "/api/")):
            res = self.boss.get(
                u.path + ("?" + u.query if u.query else ""), headers={"X-Panel": "1"}
            )
            if u.path == "/api/nodes":
                return r.fulfill(json=dict(res.get_json(), ready=True))
            return r.fulfill(
                body=res.data, status=res.status_code, content_type=res.content_type
            )
        self.static(r, u)

    def test_panel(self):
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
            ("videolar", ["From the server", "From a link", ".item"]),
            ("seriallar", [".item"]),
            ("serverlar", ["Add server"]),
            ("domenlar", []),
            ("sozlamalar", ["How to move"]),
        ]:
            p.evaluate("tab=>location.hash=tab", tab)
            p.wait_for_selector(
                f'#nav a[href="#{tab}"][aria-current]', state="attached"
            )
            p.wait_for_selector("main h1")
            scan(tab)
            for btn in buttons:
                target = (
                    p.locator("main .item").first
                    if btn == ".item"
                    else p.locator("main")
                    .get_by_text(w.app.i18n.ui(btn, code), exact=True)
                    .first
                )
                target.click()
                p.wait_for_selector("#sheet[open]")
                scan(tab + "/" + btn)
                if btn == ".item":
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
