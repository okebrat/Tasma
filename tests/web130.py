"""Local Flask. Set TASMA_ALL_BROWSERS=1 for text checks in all three engines."""
import os
import time
import unittest
from unittest.mock import patch

import web23 as w
import mobile255
from web23 import CDN
import ingest
import talk

H = {"X-Panel": "1"}


class Browser(w.Local):
    setUpClass = classmethod(w.Web.setUpClass.__func__)
    page = w.Web.page
    static = w.Web.static

    def setUp(self):
        super().setUp()
        # These cases exercise a channel after the owner enabled the live section.
        w.c.set_setting(self.db, "live_on", True)

    def serve(self, r, u):
        if u.hostname != "cdn.test":
            return r.abort()
        if u.path.startswith("/e/"):
            res = self.open(u.path + "?" + u.query)
        elif u.path.startswith("/api/channels"):
            res = self.boss.open(u.path, method=r.request.method, headers=H, json=r.request.post_data_json)
        elif u.path.startswith("/v/"):
            return r.fulfill(body="<body></body>", content_type="text/html")
        else:
            return mobile255.Panel.serve(self, r, u)
        return r.fulfill(body=res.data, content_type=res.content_type, status=res.status_code)

    def test_viewer_and_moderator_text(self):
        """Compare the same two messages in the viewer and moderator interfaces."""
        channel = self.boss.post("/api/channels", headers=H, json={
            "title": "Dars", "sources": [{"url": "push"}]})
        self.assertEqual(channel.status_code, 200)
        cid = channel.json["id"]
        event = dict(on=True, public=True)
        saved = self.boss.patch("/api/channels/" + cid, json={"event": event}, headers=H)
        self.assertEqual(saved.status_code, 200)
        samples = [
            ("chat", "Ali & <b>B</b>", "Darsda <b>salom</b> yozdik"),
            ("ask", "O‘g‘iloy <i>A</i>", "2 < 3 va 4 > 1 to‘g‘rimi?"),
        ]
        with self.db:
            for i, (kind, name, text) in enumerate(samples):
                talk.say(self.db, cid, talk.clean(event), kind, "writer000001",
                         name, text, "192.0.2.1", now=100000 + i * 4)

        def check(row, name, text):
            row.wait_for(state="visible")
            for tag, expected in (("b", name), ("p", text)):
                field = row.locator(tag).first
                self.assertEqual(field.text_content(), expected)
                self.assertEqual(field.locator("*").count(), 0)

        engines = w.ENGINES if os.environ.get("TASMA_ALL_BROWSERS") == "1" else ("chromium",)
        for engine in engines:
            with self.subTest(engine=engine):
                page = self.page(engine, self.serve)
                page.goto(CDN + "/e/" + cid)
                for i, (_, name, text) in enumerate(samples):
                    page.locator("#tabs button").nth(i).click()
                    check(page.locator("#list .msg"), name, text)

                page.goto(CDN + "/#efir")
                page.locator("main button.item").first.click()
                rows = page.locator("#talkbox .talklist.all .talkrow")
                for _, name, text in samples:
                    check(rows.filter(has_text=text), name, text)
                page.close()

    def test_event(self):
        cid = self.boss.post("/api/channels", json=dict(title="Dars", sources=[dict(url="push")]), headers=H).json["id"]
        ev = dict(on=True, public=True, about="A"*500, at=2000000000)
        res = self.boss.patch("/api/channels/"+cid, json={"event": ev}, headers=H)
        self.assertEqual(res.status_code, 200)
        data = talk.clean(ev)
        pid = talk.new_poll(self.db, cid, "Q", ["A","B"])
        for i in range(4):
            talk.vote(self.db, cid, f"person000{i}", pid, int(i>0), "192.0.2.1")
        talk.set_poll(self.db, cid, pid, False)
        with self.db:
            for i in range(1001):
                talk.say(self.db, cid, data, "chat", "writer000001", "A", "<b>Hi</b>",
                         "192.0.2.1", now=100000+i*4)
        for code in ("uz","en","ru","uk","be","kk"):
            w.c.set_setting(self.db, "lang", code)
            # Viewer pages now use the player language, independently of the panel.
            w.c.set_setting(self.db, "player_lang", code)
            for width in (320,390):
                with self.subTest(code=code,width=width):
                    p = self.page("chromium", self.serve, viewport=dict(width=width,height=800),
                                  is_mobile=True, has_touch=True)
                    p.goto(CDN+"/#statistika")
                    p.wait_for_selector("nav a.gear")
                    p.evaluate("document.fonts.ready")
                    b = p.locator("nav a.gear").bounding_box()
                    self.assertGreaterEqual(b["x"], 0)
                    self.assertLessEqual(b["x"]+b["width"], width+0.1)
                    p.tap("nav a.gear")
                    p.wait_for_function("location.hash==='#sozlamalar'")
                    p.goto(CDN+"/e/"+cid)
                    p.wait_for_function("document.querySelectorAll('#list .msg').length===1001", timeout=13000)
                    self.assertEqual(p.evaluate("document.documentElement.lang"), code)
                    self.assertEqual(p.locator(".msg p").first.text_content(), "<b>Hi</b>")
                    self.assertEqual(p.locator(".msg p b").count(), 0)
                    print(code, width, "ms", round(p.evaluate("performance.now()")), flush=True)
                    self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), width)
                    p.locator("#tabs button").last.tap()
                    self.assertEqual(p.locator(".opt em").all_text_contents(), ["25%","75%"])
                    if code == "kk" and width == 390:
                        p.locator("#tabs button").first.tap()
                        talk.clear(self.db, cid)
                        p.wait_for_timeout(5600)
                        self.assertEqual(p.locator(".msg").count(), 0)
                    p.close()

    def test_channel(self):
        w.c.set_setting(self.db,"lang","en")
        p = self.page("chromium", self.serve)
        p.goto(CDN+"/#efir")
        p.locator("main .top button.main").first.click()
        p.fill('input[aria-label="Channel title"]',"Lessons")
        for kind in ("link","list","push"):
            p.check(f'input[name=kind][value={kind}]')
            count = p.locator("dialog input:not([type=radio]):visible").count()
            self.assertEqual(count > 1, kind=="link")
        p.locator("dialog .btns button.main").last.click()
        p.wait_for_selector("#webinar",state="attached")
        self.assertTrue(p.evaluate("""() => {
          const xs=[...document.querySelectorAll('dialog input[readonly]')];
          return ['rtmp:', 'srt:'].every(s=>xs.some(x=>x.value.startsWith(s))) &&
           xs.some(x=>x.getAttribute('aria-label')==='Stream key' && x.value.length>20)
        }"""))
        p.locator("#webinar input").first.check()
        p.fill("#webinar textarea","Test 130")
        p.fill('#webinar input[type=datetime-local]',"2032-01-02T03:04")
        # Guest access has its own checkbox after public access in the new form.
        p.locator("#webinar label.check").filter(has_text="It also opens by its link").locator("input").check()
        p.locator("#webinar .btns button.main").first.click()
        p.wait_for_selector("#talkbox",state="attached")
        ev = self.boss.get("/api/state").json["channels"][0]["event"]
        self.assertTrue(ev["on"] and ev["public"] and ev["at"] and ev["about"]=="Test 130")
        p.reload()
        p.locator("main .top button.main").first.click()
        p.fill('input[aria-label="Channel title"]',"Schedule")
        p.check('input[name=kind][value=list]')
        p.locator("dialog .btns button.main").last.click()
        zone = p.locator('select[aria-label="Time zone of the programme"]')
        zone.select_option("Asia/Tashkent")
        self.assertEqual(zone.input_value(),"Asia/Tashkent")

    def test_srt_visible(self):
        w.c.set_setting(self.db,"lang","en")
        p = self.page("chromium", self.serve)
        p.goto(CDN+"/#efir")
        p.locator("main .top button.main").first.click()
        p.fill('input[aria-label="Channel title"]',"SRT")
        p.check('input[name=kind][value=push]')
        p.locator("dialog .btns button.main").last.click()
        p.wait_for_selector("#door")
        self.assertTrue(p.evaluate("""() => [...document.querySelectorAll('#door input')].some(
            x=>x.value.startsWith('srt:') && x.getClientRects().length && x.type!=='password')"""),
            "SRT address must be visible immediately")
        # Compare the visible and revealed values in the browser. Keep both out of logs.
        self.assertTrue(p.evaluate("""() => {
            const input = document.querySelector('#door input[aria-label="SRT address"]');
            const key = document.querySelector('#door input[aria-label="Stream key"]');
            if (!input || !key || key.type !== 'password' || !key.value) return false;
            const button = input.closest("details").querySelector("button.link");
            const masked = input.value;
            if (!button || !masked.startsWith('srt://') || masked.includes(key.value)) return false;
            button.click();
            const revealed = input.value;
            button.click();
            return revealed.includes(key.value) && input.value === masked &&
                   revealed.replace(key.value, '••••••••') === masked && key.type === 'password';
        }"""), "SRT must start masked, reveal on request, and return to the masked value")

    def test_inbox(self):
        ip, vid = "192.0.2.15", "channel001"
        door = ingest.Ingest(".", lambda: "")
        door.guard.keys = {vid: ingest.new_key()}
        self.assertFalse(door.guard.allows(dict(action="publish", path=ingest.path(vid,ingest.new_key()),ip=ip)))
        at, actual = door.guard.refused[vid]
        self.assertLess(abs(time.time()-at),2)
        self.assertEqual(actual,ip)
        w.c.set_setting(self.db,"lang","en")
        cid = self.boss.post("/api/channels",json=dict(title="Inbox",sources=[dict(url="push")]),headers=H).json["id"]
        def air():
            return {cid:dict(state="wait",source=0,levels=[],error="",inbox={
                "error":"","said":"","refused":[round(at),actual]})}
        self.put(w.app.live,"state",air)
        page = self.page("chromium",self.serve,timezone_id="UTC")
        page.goto(CDN+"/#efir")
        page.locator("main button.item").first.click()
        message = page.locator("#doorstate").inner_text()
        self.assertIn(ip,message)
        self.assertIn(time.strftime("%H:%M",time.gmtime(round(at))),message)
        with patch.object(ingest,"here",return_value=False):
            self.assertEqual(door.health(),ingest.NOT_HERE)
        with patch.object(ingest,"here",return_value=True):
            door.fails = 1
            self.assertEqual(door.health(),ingest.FALLING)
        with patch.dict(os.environ,TASMA_DOMAIN="panel.test",TASMA_VIDEO_DOMAIN="video.test"):
            self.assertEqual(door.hosts(),"video.test, panel.test")


if __name__=="__main__":
    unittest.main(verbosity=2)
