"""Vebinar sahifasi: suhbat, savollar, qo'l ko'tarish, so'rovnoma va panel boshqaruvi (Flask test mijozi)."""
import os
import re
import tempfile
import unittest

import regressions

ROOT = tempfile.TemporaryDirectory()
for key in ("DATA", "RUN", "RUN_STATS"):
    os.environ["TASMA_" + key] = os.path.join(ROOT.name, key)
import app
import common as c
import stats
import talk

regressions.app, regressions.c, regressions.stats = app, c, stats
Base = regressions.RegressionTests
H = {"X-Panel": "1"}
SITE = "https://sayt.test/sahifa"


class Talk(Base):
    def channel(self, **event):
        c.set_setting(self.db, "live_on", True)
        cid = self.client.post("/api/channels", json={"title": "Dars", "sources": [{"url": "push"}]}, headers=H).json["id"]
        if event:
            r = self.client.patch("/api/channels/" + cid, json={"event": event}, headers=H)
            self.assertEqual(r.status_code, 200, r.json)
        return cid

    def viewer(self):
        """Panelga kirmagan tomoshabin, ruxsat berilgan sayt ichida."""
        self.client.post("/api/domains", json={"domain": "sayt.test"}, headers=H)
        v = app.app.test_client()
        return v

    def page(self, v, cid, **head):
        r = v.get("/e/" + cid, headers=dict({"Referer": SITE, "Sec-Fetch-Dest": "iframe"}, **head))
        token = re.search(r'"token": ?"([^"]+)"', r.get_data(as_text=True))
        return r, token and token.group(1)

    def do(self, v, cid, token, **d):
        d.update(t=token, w=d.pop("w", "tomoshabin01"))
        return v.post("/e/%s/do" % cid, json=d, headers={"Origin": "http://localhost"})

    def feed(self, v, cid, token, who="tomoshabin01", since=0):
        return v.get("/e/%s/feed?t=%s&w=%s&since=%d" % (cid, token, who, since)).json

    def test_page_only_when_on_and_allowed(self):
        cid = self.channel()
        v = self.viewer()
        self.assertEqual(self.page(v, cid)[0].status_code, 404)              # vebinar yoqilmagan
        self.client.patch("/api/channels/" + cid, json={"event": {"on": True, "at": 2000000000, "about": "Mavzu"}}, headers=H)
        r, token = self.page(v, cid)
        self.assertEqual(r.status_code, 200)
        self.assertIn("frame-ancestors", r.headers["Content-Security-Policy"])
        self.assertTrue(token)
        self.assertEqual(v.get("/e/" + cid, headers={"Sec-Fetch-Dest": "document"}).status_code, 403)   # begona joyda havola bilan
        self.client.patch("/api/channels/" + cid, json={"event": {"public": True}}, headers=H)
        self.assertEqual(v.get("/e/" + cid, headers={"Sec-Fetch-Dest": "document"}).status_code, 200)
        ev = self.client.get("/api/state").json["channels"][0]["event"]
        self.assertEqual((ev["on"], ev["at"], ev["about"], ev["public"]), (True, 2000000000, "Mavzu", True))

    def test_chat_questions_and_moderation(self):
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        self.assertEqual(v.get("/e/%s/feed?t=yomon&w=x" % cid).status_code, 404)
        self.assertEqual(self.do(v, cid, token, do="chat", name="", text="salom").status_code, 400)
        self.assertEqual(v.post("/e/%s/do" % cid, json={"t": token, "w": "tomoshabin01", "do": "chat", "name": "A", "text": "x"},
                                headers={"Origin": "https://begona.test"}).status_code, 403)      # boshqa saytdan yuborilgan
        self.assertEqual(self.do(v, cid, token, do="chat", name="Ali", text="<b>salom</b>").status_code, 200)
        self.assertEqual(self.do(v, cid, token, do="chat", name="Ali", text="yana").status_code, 429)    # juda tez
        self.assertEqual(self.do(v, cid, token, w="boshqa000001", do="ask", name="Vali", text="Savol?").status_code, 200)
        f = self.feed(v, cid, token)
        self.assertEqual([(m["kind"], m["name"], m["text"], m["mine"]) for m in f["items"]], [("chat", "Ali", "<b>salom</b>", True), ("ask", "Vali", "Savol?", False)])
        ask = f["items"][1]["id"]
        self.assertEqual(self.do(v, cid, token, do="like", id=ask).status_code, 200)
        self.do(v, cid, token, do="like", id=ask)
        f2 = self.feed(v, cid, token, since=f["rev"])
        self.assertEqual([(m["id"], m["likes"]) for m in f2["items"]], [(ask, 1)])
        self.assertEqual(f2["liked"], [ask])
        panel = self.client.get("/api/channels/%s/talk" % cid).json
        self.assertEqual(len(panel["items"]), 2)
        chat = panel["items"][0]["id"]
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "mark", "id": ask, "state": "answered"}, headers=H)
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "ban", "id": chat}, headers=H)
        f3 = self.feed(v, cid, token, who="boshqa000001", since=f2["rev"])
        self.assertIn({"id": chat, "gone": True}, f3["items"])
        self.assertEqual([m["state"] for m in f3["items"] if m["id"] == ask], ["answered"])
        own = self.feed(v, cid, token, since=f2["rev"])                    # bloklangan odam o'zinikini ko'raveradi
        self.assertEqual([m["text"] for m in own["items"] if m["id"] == chat], ["<b>salom</b>"])
        self.assertEqual(self.do(v, cid, token, do="hand", up=True, name="Ali").status_code, 403)
        self.client.patch("/api/channels/" + cid, json={"event": {"chat": False}}, headers=H)
        self.assertEqual(self.do(v, cid, token, w="uchinchi0001", do="chat", name="S", text="x").status_code, 400)

    def test_hands_and_polls(self):
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        self.assertEqual(self.do(v, cid, token, do="hand", up=True, name="Ali").status_code, 200)
        self.assertTrue(self.feed(v, cid, token)["hand"])
        self.assertEqual([h["name"] for h in self.client.get("/api/channels/%s/talk" % cid).json["hands"]], ["Ali"])
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "lower", "who": "tomoshabin01"}, headers=H)
        self.assertFalse(self.feed(v, cid, token)["hand"])
        r = self.client.post("/api/channels/%s/talk" % cid, json={"do": "poll", "question": "Qaysi?", "options": ["A", "", "B"]}, headers=H)
        self.assertEqual(r.json["polls"][0]["options"], ["A", "B"])
        self.assertEqual(self.client.post("/api/channels/%s/talk" % cid, json={"do": "poll", "question": "Q", "options": ["bitta"]}, headers=H).status_code, 400)
        pid = r.json["polls"][0]["id"]
        self.assertEqual(self.do(v, cid, token, do="vote", id=pid, choice=5).status_code, 400)
        self.do(v, cid, token, do="vote", id=pid, choice=1)
        self.do(v, cid, token, w="boshqa000001", do="vote", id=pid, choice=1)
        self.do(v, cid, token, do="vote", id=pid, choice=0)                 # fikrini o'zgartirdi
        p = self.feed(v, cid, token)["polls"][0]
        self.assertEqual((p["counts"], p["mine"], p["open"]), ([1, 1], 0, True))
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "open", "id": pid, "open": False}, headers=H)
        self.assertEqual(self.do(v, cid, token, do="vote", id=pid, choice=1).status_code, 400)
        self.client.delete("/api/channels/" + cid, headers=H)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM polls").fetchone()[0] + self.db.execute("SELECT COUNT(*) FROM votes").fetchone()[0], 0)

    def test_own_question_likes_and_one_address_are_limited(self):
        """Astra V1: o'z savoliga layk bo'lmaydi; brauzer belgisini almashtirib layk, ovoz va qo'l yig'ish bitta manzildan cheklangan."""
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        self.do(v, cid, token, do="ask", name="Ali", text="Savol?")
        ask = self.db.execute("SELECT id FROM talk").fetchone()[0]
        r = self.do(v, cid, token, do="like", id=ask)
        self.assertEqual((r.status_code, r.json["error"]), (400, "You cannot vote for your own question."))
        pid = self.client.post("/api/channels/%s/talk" % cid, json={"do": "poll", "question": "Q", "options": ["A", "B"]}, headers=H).json["polls"][0]["id"]
        old = talk.PER_IP
        talk.PER_IP = 4
        try:
            got = [self.do(v, cid, token, w="kimdir%06d" % n, do=act, **k).status_code
                   for n, (act, k) in enumerate([("like", {"id": ask}), ("vote", {"id": pid, "choice": 0}), ("hand", {"up": True, "name": "B"}), ("like", {"id": ask})])]
            self.assertEqual(got, [200, 200, 200, 200])
            self.assertEqual(self.do(v, cid, token, w="kimdir000001", do="vote", id=pid, choice=1).status_code, 200)   # fikrini o'zgartirish hisobga kirmaydi
            self.assertEqual(self.do(v, cid, token, w="kimdir000002", do="hand", up=True, name="B").status_code, 200)  # qo'li allaqachon ko'tarilgan
            self.assertEqual(self.do(v, cid, token, w="yangi0000001", do="like", id=ask).status_code, 429)
            self.assertEqual(self.do(v, cid, token, w="yangi0000002", do="vote", id=pid, choice=0).status_code, 429)
            self.db.execute("UPDATE acts SET at=at-61")
            self.assertEqual(self.do(v, cid, token, w="yangi0000002", do="vote", id=pid, choice=0).status_code, 200)   # bir daqiqadan keyin yana
        finally:
            talk.PER_IP = old
        self.assertEqual(self.client.get("/api/channels/%s/talk" % cid).json["items"][0]["likes"], 2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM acts WHERE ip LIKE '%127.0.0.1%'").fetchone()[0], 0)    # manzilning o'zi yozilmaydi

    def test_raised_hands_have_a_ceiling(self):
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        old = talk.HANDS
        talk.HANDS = 2
        try:
            self.assertEqual([self.do(v, cid, token, w="qol%09d" % n, do="hand", up=True, name="X").status_code for n in range(3)], [200, 200, 429])
            self.assertEqual(self.do(v, cid, token, w="qol000000000", do="hand", up=False, name="X").status_code, 200)
            self.assertEqual(self.do(v, cid, token, w="qol000000002", do="hand", up=True, name="X").status_code, 200)    # joy bo'shadi
        finally:
            talk.HANDS = old

    def test_login_sent_from_another_site_locks_no_one_out(self):
        """Astra V4: begona saytdan yuborilgan kirish urinishlari egasining manzilini bloklamaydi."""
        self.account()
        v = app.app.test_client()
        for _ in range(12):
            self.assertEqual(v.post("/login", data={"password": "x"}, headers={"Origin": "https://begona.test"}).status_code, 403)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM login_fails").fetchone()[0], 0)
        self.assertEqual(v.post("/login", data={"password": self.password}, headers={"Origin": "http://localhost"}).status_code, 302)
        self.assertEqual(app.app.test_client().post("/login", data={"password": self.password}).status_code, 302)      # Origin yubormaydigan eski brauzer

    def test_clear_hides_for_everyone(self):
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        self.do(v, cid, token, do="chat", name="Ali", text="bir")
        rev = self.feed(v, cid, token)["rev"]
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "clear"}, headers=H)
        self.assertTrue(all(m.get("gone") for m in self.feed(v, cid, token, who="boshqa000001", since=rev)["items"]))

    def test_bad_settings(self):
        cid = self.channel()
        self.assertEqual(self.client.patch("/api/channels/" + cid, json={"event": {"at": "ertaga"}}, headers=H).status_code, 400)
        self.assertEqual(self.client.patch("/api/channels/" + cid, json={"event": "ha"}, headers=H).status_code, 400)

    # ---- 1.30.2
    def test_hidden_message_disappears_for_its_author_too(self):
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        self.do(v, cid, token, do="chat", name="Ali", text="bir")
        f = self.feed(v, cid, token)
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "mark", "id": f["items"][0]["id"], "state": "hidden"}, headers=H)
        for who in ("tomoshabin01", "boshqa000001"):
            self.assertEqual(self.feed(v, cid, token, who=who, since=f["rev"])["items"], [{"id": f["items"][0]["id"], "gone": True}], who)
            self.assertEqual(self.feed(v, cid, token, who=who)["items"], [{"id": f["items"][0]["id"], "gone": True}], who)

    def test_open_page_learns_changed_settings(self):
        cid = self.channel(on=True, at=2000000000, chat=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        self.assertEqual(self.feed(v, cid, token)["ev"]["at"], 2000000000)
        self.client.patch("/api/channels/" + cid, json={"event": {"at": 2000003600, "chat": False, "about": "Yangi"}}, headers=H)
        ev = self.feed(v, cid, token)["ev"]
        self.assertEqual((ev["at"], ev["chat"], ev["about"]), (2000003600, False, "Yangi"))

    def test_settings_of_a_wrong_type_are_refused(self):
        cid = self.channel(on=True, chat=True)
        for bad in ({"chat": "false"}, {"chat": 0}, {"on": "yes"}, {"at": True}, {"at": []}, {"about": {}}, {"about": 5}, {"public": None}):
            self.assertEqual(self.client.patch("/api/channels/" + cid, json={"event": bad}, headers=H).status_code, 400, bad)
        r = self.client.patch("/api/channels/" + cid, json={"event": {"chat": False, "about": None, "at": 0}}, headers=H)
        self.assertEqual((r.status_code, r.json["event"]["chat"], r.json["event"]["about"]), (200, False, ""), r.json)

    def test_stream_is_not_given_before_the_start(self):
        import time
        at = int(time.time()) + 3600
        cid = self.channel(on=True, at=at)
        self.db.execute("UPDATE channels SET version=1 WHERE id=?", (cid,))
        v = self.viewer()
        r = v.get("/play/v/%s/%s" % (cid, cid), query_string={"t": c.page_token("v", cid), "w": "a"})
        self.assertEqual((r.status_code, r.json.get("soon"), r.headers.get("Cache-Control")), (503, at, "no-store"), r.json)
        r = v.get("/v/%s.m3u8" % cid, headers={"Referer": SITE})
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("Location", r.headers)
        r = self.client.get("/play/v/%s/%s" % (cid, cid), query_string={"t": c.page_token("v", cid), "w": "a"})     # boshlovchi oldindan ko'ra oladi
        self.assertNotIn("soon", r.json)
        self.client.patch("/api/channels/" + cid, json={"event": {"at": int(time.time()) - 5}}, headers=H)            # vaqti o'tgan: kutilmaydi
        r = v.get("/play/v/%s/%s" % (cid, cid), query_string={"t": c.page_token("v", cid), "w": "a"})
        self.assertNotIn("soon", r.json)
        self.client.patch("/api/channels/" + cid, json={"event": {"on": False, "at": at}}, headers=H)                 # vebinar o'chiq: vaqt e'tiborsiz
        r = v.get("/play/v/%s/%s" % (cid, cid), query_string={"t": c.page_token("v", cid), "w": "a"})
        self.assertNotIn("soon", r.json)

    def test_password_used_without_https_is_flagged_until_changed(self):
        self.account()
        far = {"X-Real-IP": "203.0.113.5"}
        self.assertEqual(self.client.post("/login", data={"password": self.password}, headers=dict(far, **{"X-Forwarded-Proto": "https"})).status_code, 302)
        self.assertFalse(self.client.get("/api/state").json["settings"]["plain_login"])
        self.assertEqual(self.client.post("/login", data={"password": self.password}, headers=dict(far, **{"X-Forwarded-Proto": "http"})).status_code, 302)
        self.assertTrue(self.client.get("/api/state").json["settings"]["plain_login"])
        r = self.client.post("/api/password", json={"old": self.password, "new": "yangi-parol-2027"}, headers=dict(H, **far, **{"X-Forwarded-Proto": "https"}))
        self.assertEqual(r.status_code, 200, r.json)
        self.assertFalse(self.client.get("/api/state").json["settings"]["plain_login"])

    # ---- 1.31.0: boshlovchi yozadi, javob beradi, vebinarni tugatadi va yangisini toza boshlaydi
    def test_host_writes_answers_finishes_and_starts_clean(self):
        import time
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        talkapi = lambda **d: self.client.post("/api/channels/%s/talk" % cid, json=d, headers=H)
        self.assertEqual(talkapi(do="say", text="  ").status_code, 400)
        self.assertEqual(talkapi(do="say", text="Salom, havola: https://sayt.test/dars").status_code, 200)
        self.do(v, cid, token, do="ask", name="Boshlovchi", text="Yozuv bo'ladimi?")                 # ism bilan boshlovchiga o'xshab bo'lmaydi
        items = self.feed(v, cid, token)["items"]
        host = [m for m in items if m["host"]]
        self.assertEqual([(m["kind"], m["text"]) for m in host], [("chat", "Salom, havola: https://sayt.test/dars")])
        ask = next(m for m in items if m["kind"] == "ask")
        self.assertFalse(ask["host"])
        self.assertEqual(talkapi(do="ban", id=host[0]["id"]).status_code, 404)                        # boshlovchining o'zi bloklanmaydi
        self.assertEqual(talkapi(do="answer", id=ask["id"], text="Ha, ertaga").status_code, 200)
        a = next(m for m in self.feed(v, cid, token)["items"] if m["id"] == ask["id"])
        self.assertEqual((a["answer"], a["state"]), ("Ha, ertaga", "answered"))
        r = v.get("/play/v/%s/%s" % (cid, cid), query_string={"t": c.page_token("v", cid), "w": "a"})
        self.assertTrue(r.json.get("host"))                                                           # boshlovchi hali chiqmagan
        self.db.execute("UPDATE channels SET version=1 WHERE id=?", (cid,))
        self.assertEqual(talkapi(do="finish").status_code, 200)
        r = v.get("/play/v/%s/%s" % (cid, cid), query_string={"t": c.page_token("v", cid), "w": "a"})
        self.assertEqual((r.status_code, r.json.get("ended")), (503, True))
        self.assertTrue(self.feed(v, cid, token)["ev"]["end"])
        time.sleep(2.1)
        self.assertEqual(self.do(v, cid, token, do="chat", name="Ali", text="yana").status_code, 400)
        self.assertNotIn("ended", self.client.get("/play/v/%s/%s" % (cid, cid), query_string={"t": c.page_token("v", cid), "w": "a"}).json)      # boshlovchi ko'ra oladi
        at = int(time.time()) + 3600
        self.client.patch("/api/channels/" + cid, json={"event": {"at": at}}, headers=H)               # yangi vebinar: tugagan emas
        self.assertFalse(self.feed(v, cid, token)["ev"]["end"])
        self.assertEqual(len(self.feed(v, cid, token)["items"]), 2)                                  # so'ralmaguncha hech narsa o'chmaydi
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "poll", "question": "Q?", "options": ["A", "B"]}, headers=H)
        f = self.feed(v, cid, token)
        self.assertEqual(talkapi(do="fresh").status_code, 200)
        f2 = self.feed(v, cid, token, since=f["rev"])
        self.assertTrue(all(m.get("gone") for m in f2["items"]) and f2["items"], f2["items"])
        self.assertEqual((f2["polls"], self.client.get("/api/channels/%s/talk" % cid).json["hands"]), ([], []))

    # ---- 1.32.0: vebinar mehmonlari
    def test_guests_link_invite_and_end(self):
        import time
        import kit
        cid = self.channel(on=True)
        v = self.viewer()
        talkapi = lambda **d: self.client.post("/api/channels/%s/talk" % cid, json=d, headers=H)
        x = self.client.get("/api/state").json["channels"][0]
        self.assertIsNone(x["guests"])                                                    # yoqilmagan: panelda bo'lim yo'q
        self.assertEqual(self.client.get("/studio/" + cid).status_code, 400)
        r = self.client.patch("/api/channels/" + cid, json={"event": {"guests": True}}, headers=H)
        gkey = r.json["event"]["gkey"]
        self.assertTrue(re.fullmatch(r"[0-9a-f]{24}", gkey))
        self.assertIn("error", self.client.get("/api/state").json["channels"][0]["guests"])   # dastur o'rnatilmagani aytiladi
        g = "/g/%s-%s" % (cid, gkey)
        self.assertEqual(v.get(g).status_code, 200)
        self.assertEqual(v.get("/g/%s-%s" % (cid, "0" * 24)).status_code, 404)
        self.assertEqual(v.post(g + "/token", json={"name": "Ali"}, headers={"Origin": "https://begona.test"}).status_code, 403)
        self.assertEqual(v.post(g + "/token", json={"name": " "}, headers={"Origin": "http://localhost"}).status_code, 400)
        self.assertEqual(v.post(g + "/token", json={"name": "Ali"}, headers={"Origin": "http://localhost"}).status_code, 200)
        self.assertEqual(v.post(g + "/alive", json={}, headers={"Origin": "http://localhost"}).status_code, 200)
        self.assertEqual(v.get("/studio/" + cid).status_code, 302)                       # studiya faqat panel egasiga
        self.assertEqual(self.client.get("/studio/" + cid).status_code, 200)
        # qo'l ko'targan tomoshabinni efirga chaqirish
        _, token = self.page(v, cid)
        self.do(v, cid, token, do="hand", up=True, name="Vali")
        self.assertNotIn("join", self.feed(v, cid, token))
        self.assertEqual(talkapi(do="invite", who="tomoshabin01").status_code, 200)
        self.assertEqual(self.feed(v, cid, token)["join"], g)
        self.assertNotIn("join", self.feed(v, cid, token, who="boshqa000001"))
        # yangi havola: eskisi ishlamaydi
        new = self.client.patch("/api/channels/" + cid, json={"event": {"newkey": True}}, headers=H).json["event"]["gkey"]
        self.assertNotEqual(new, gkey)
        self.assertEqual(v.get(g).status_code, 404)
        g = "/g/%s-%s" % (cid, new)
        # vebinar tugadi: mehmon kira olmaydi, chaqiruv ko'rinmaydi, studiya yangi vaqtni so'raydi
        talkapi(do="finish")
        self.assertEqual(v.get(g).status_code, 404)
        self.assertEqual(v.post(g + "/token", json={"name": "Ali"}, headers={"Origin": "http://localhost"}).status_code, 404)
        self.assertNotIn("join", self.feed(v, cid, token))
        self.assertEqual(self.client.get("/studio/" + cid).status_code, 400)
        time.sleep(1.1)
        r = self.client.patch("/api/channels/" + cid, json={"event": {"at": int(time.time()) + 3600, "until": int(time.time()) + 7200}}, headers=H)
        self.assertGreater(r.json["event"]["until"], 0)
        self.assertEqual(v.get(g).status_code, 200)
        r = self.client.patch("/api/channels/" + cid, json={"event": {"at": int(time.time()) + 5400}}, headers=H)
        self.assertEqual(r.json["event"]["until"], 0)                                    # yangi vebinarga eski tugash vaqti o'tmaydi

    def test_livekit_runs_only_around_a_webinar(self):
        import time
        import kit
        cid = self.channel(on=True, guests=True)
        self.db.execute("UPDATE channels SET active=1 WHERE id=?", (cid,))
        row = lambda: self.db.execute("SELECT * FROM channels WHERE id=?", (cid,)).fetchone()
        now = time.time()
        self.assertTrue(kit.needed(row(), now))                                          # vaqti yo'q: kerak bo'lishi mumkin
        self.client.patch("/api/channels/" + cid, json={"event": {"at": int(now) + 3 * 3600}}, headers=H)
        self.assertFalse(kit.needed(row(), now))                                         # 3 soat bor: ishlamaydi
        self.assertTrue(kit.needed(row(), now + 3600 + 60))                              # 2 soat qoldi
        kit.mark(cid)
        self.assertTrue(kit.needed(row(), now))                                          # boshlovchi studiyani ochdi
        self.assertFalse(kit.needed(row(), now + 16 * 60))
        self.client.patch("/api/channels/" + cid, json={"event": {"guests": False}}, headers=H)
        self.assertFalse(kit.needed(row(), now))
        self.client.patch("/api/channels/" + cid, json={"event": {"guests": True, "at": 0}}, headers=H)
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "finish"}, headers=H)
        self.assertFalse(kit.needed(row(), now + 5))                                     # tugagan vebinar
        self.db.execute("UPDATE channels SET active=0 WHERE id=?", (cid,))
        self.assertFalse(kit.needed(row(), now))

    # ---- 1.31.0: efir bo'limi sukut bo'yicha o'chiq
    def test_live_section_is_off_until_turned_on(self):
        import json as j, shutil, time
        self.db.execute("DELETE FROM channels")
        c.set_setting(self.db, "live_on", None)
        self.assertEqual(c.live_decide(), "off")                                     # yangi server yoki hech ishlatilmagan
        self.assertIs(c.get_settings(self.db)["live_on"], False)
        st = self.client.get("/api/state").json
        self.assertFalse(st["settings"]["live_on"])
        r = self.client.post("/api/channels", json={"title": "X", "sources": [{"url": "push"}]}, headers=H)
        self.assertEqual(r.status_code, 409)
        req = os.path.join(c.DATA, "live.request")
        r = self.client.post("/api/live", headers=H)
        self.assertEqual((r.json["on"], r.json["job"]["state"]), (False, "running"))
        self.assertTrue(os.path.exists(req))
        os.remove(req)
        self.assertEqual(c.live_decide(), "off")                                     # keyingi yangilanish ham o'chiq qoldiradi
        c.set_setting(self.db, "live_on", True)
        self.assertEqual(c.live_decide(), "on")                                      # rozilik berilgan: o'chirilmaydi
        self.assertTrue(self.client.get("/api/live").json["on"])
        cid = self.client.post("/api/channels", json={"title": "X", "sources": [{"url": "push"}]}, headers=H).json["id"]
        c.set_setting(self.db, "live_on", False)
        self.assertEqual(c.live_decide(), "on")                                      # kanali bor server doim yoqiq
        self.db.execute("DELETE FROM channels WHERE id=?", (cid,))
        c.set_setting(self.db, "live_on", None)
        os.makedirs(os.path.join(c.DATA, "rec", "kanal-1"), exist_ok=True)           # tugallanmagan yozuv
        self.assertEqual(c.live_decide(), "on")
        shutil.rmtree(os.path.join(c.DATA, "rec", "kanal-1"))
        real = c.get_settings
        c.get_settings = lambda con: (_ for _ in ()).throw(OSError("disk"))         # tekshirib bo'lmadi: hech narsa o'chirilmaydi
        try:
            c.set_setting(self.db, "live_on", None)
            self.assertEqual(c.live_decide(), "on")
        finally:
            c.get_settings = real

    # ---- 1.30.1: qayta ko'rib chiqishda topilganlar
    def fill(self, cid, n, who=None):
        ev = talk.read(self.db.execute("SELECT * FROM channels WHERE id=?", (cid,)).fetchone())
        for i in range(n):
            talk.say(self.db, cid, ev, "chat", who or "yozuvchi%05d" % i, "N", "x%d" % i, "ip%d" % i, now=1000 + i * 3)

    def everything(self, v, cid, token, who, since=0):
        got, rounds = {}, 0
        while True:
            f = self.feed(v, cid, token, who=who, since=since)
            for m in f["items"]:
                got[m["id"]] = m
            since, rounds = f["rev"], rounds + 1
            if not f["more"]:
                return got, since, rounds

    def test_clear_and_ban_reach_everyone_even_with_many_messages(self):
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        self.fill(cid, 700)
        self.fill(cid, 350, who="buzuvchi0001")
        got, rev, rounds = self.everything(v, cid, token, "kuzatuvchi01")
        self.assertEqual((len(got), rounds > 3), (1050, True))
        one = next(m["id"] for m in got.values() if m["text"] == "x0" and m["name"] == "N")
        bad = [m for m in self.db.execute("SELECT id FROM talk WHERE who='buzuvchi0001'")][0][0]
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "ban", "id": bad}, headers=H)
        got2, rev, _ = self.everything(v, cid, token, "kuzatuvchi01", rev)
        self.assertEqual(sum(1 for m in got2.values() if m.get("gone")), 350)
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "clear"}, headers=H)
        got3, _, _ = self.everything(v, cid, token, "kuzatuvchi01", rev)
        self.assertEqual(sum(1 for m in got3.values() if m.get("gone")), 1050)
        own, _, _ = self.everything(v, cid, token, "yozuvchi00000", rev)            # o'z xabari ham tozalanganda yo'qoladi
        self.assertTrue(own[one].get("gone"))
        self.assertEqual(self.db.execute("SELECT COUNT(*), COUNT(DISTINCT rev) FROM talk").fetchone()[:], (1050, 1050))

    def test_parallel_writers_get_their_own_numbers(self):
        import threading
        cid = self.channel(on=True)
        ev = talk.read(self.db.execute("SELECT * FROM channels WHERE id=?", (cid,)).fetchone())

        def write(k):
            con = c.db()
            for i in range(40):
                talk.say(con, cid, ev, "chat", "parallel%02d%04d" % (k, i), "N", "t", "ip%d-%d" % (k, i), now=5000 + i * 3)
            con.close()
        ts = [threading.Thread(target=write, args=(k,)) for k in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(self.db.execute("SELECT COUNT(*), COUNT(DISTINCT rev) FROM talk").fetchone()[:], (320, 320))

    def test_strange_since_is_not_an_error(self):
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        for since in ("999999999999999999999999999999", "%C2%B2", "-1", "abc"):
            self.assertEqual(v.get("/e/%s/feed?t=%s&w=tomoshabin01&since=%s" % (cid, token, since)).status_code, 200, since)

    def test_addresses_are_not_kept_and_one_block_does_not_silence_neighbours(self):
        cid = self.channel(on=True)
        v = self.viewer()
        _, token = self.page(v, cid)
        self.do(v, cid, token, do="chat", name="A", text="bir")
        self.assertNotIn("127.0.0.1", [r[0] for r in self.db.execute("SELECT ip FROM talk")])
        mid = self.db.execute("SELECT id FROM talk").fetchone()[0]
        self.client.post("/api/channels/%s/talk" % cid, json={"do": "ban", "id": mid}, headers=H)
        self.assertEqual(self.db.execute("SELECT ip FROM banned").fetchone()[0], "")
        self.assertEqual(self.do(v, cid, token, w="qoshni000001", do="chat", name="B", text="men ham shu tarmoqdaman").status_code, 200)
        self.assertEqual(self.do(v, cid, token, do="chat", name="A", text="yana").status_code, 403)
        self.db.execute("UPDATE talk SET at=at-700")
        talk.tidy(self.db)
        self.assertEqual([r[0] for r in self.db.execute("SELECT ip FROM talk")], ["", ""])

    def test_network_key_in_the_address_is_not_shown(self):
        r = self.client.patch("/api/channels/" + self.channel(), json={"pushes": [{"kind": "other", "url": "rtmp://tarmoq.test/live/sirli-kalit-123", "on": False}]}, headers=H).json
        cid = r["id"]
        self.assertNotIn("sirli-kalit", str(r["pushes"]))
        self.assertEqual(r["pushes"][0]["url"], "rtmp://tarmoq.test/live/••••123")
        again = self.client.patch("/api/channels/" + cid, json={"pushes": [dict(r["pushes"][0], name="Mening", key="")]}, headers=H).json
        self.assertNotIn("sirli-kalit", str(again))
        row = self.db.execute("SELECT pushes FROM channels WHERE id=?", (cid,)).fetchone()[0]
        self.assertIn("rtmp://tarmoq.test/live/sirli-kalit-123", row)

    def test_two_videos_at_the_same_time_are_refused(self):
        c.set_setting(self.db, "live_on", True)
        cid = self.client.post("/api/channels", json={"title": "Kino", "sources": [{"url": "list"}]}, headers=H).json["id"]
        self.db.execute("INSERT INTO videos(id,title,filename,status,created) VALUES('v1','A','a','ready',1),('v2','B','b','ready',1)")
        r = self.client.patch("/api/channels/" + cid, json={"list": {"items": [{"v": "v1", "at": "20:00"}, {"v": "v2", "at": "20:00"}]}}, headers=H)
        self.assertEqual(r.status_code, 400)
        self.assertIn("bir vaqtda", r.json["error"]) if "bir vaqtda" in r.json["error"] else self.assertIn("same", r.json["error"])
        self.assertEqual(self.client.patch("/api/channels/" + cid, json={"list": {"items": [{"v": "v1", "at": "20:00"}, {"v": "v2", "at": "21:00"}]}}, headers=H).status_code, 200)


def load_tests(loader, tests, pattern):
    """Faqat shu fayldagi sinovlar: umumiy sinovlar regressions.py da alohida ishlaydi."""
    return unittest.TestSuite(Talk(n) for n in sorted(Talk.__dict__) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
