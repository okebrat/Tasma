"""Playerdagi reklama sinovi: soxta VAST serveri va Yandex SDK'ning hujjatdagi ko'rinishi bilan. e2e.py chaqiradi."""
import os
import re
import subprocess
import time

AD = "https://reklama.test"
EVENTS = ("creativeView", "start", "firstQuartile", "midpoint", "thirdQuartile", "complete", "skip", "pause", "resume", "mute", "unmute")
INLINE = """<?xml version="1.0"?><VAST version="3.0"><Ad id="1"><InLine><AdSystem>s</AdSystem><AdTitle>t</AdTitle>
<Error><![CDATA[%(a)s/px/err?c=[ERRORCODE]]]></Error><Impression><![CDATA[%(a)s/px/imp?r=[CACHEBUSTING]]]></Impression><Creatives><Creative><Linear skipoffset="00:00:02">
<Duration>00:00:05</Duration><TrackingEvents>%(t)s</TrackingEvents><VideoClicks><ClickThrough><![CDATA[%(a)s/klik]]></ClickThrough><ClickTracking><![CDATA[%(a)s/px/click]]></ClickTracking></VideoClicks>
<MediaFiles><MediaFile delivery="progressive" type="application/javascript" apiFramework="VPAID" width="640" height="360">%(a)s/x.js</MediaFile>
<MediaFile delivery="progressive" type="video/mp4" width="640" height="360" bitrate="400"><![CDATA[%(a)s/%(f)s]]></MediaFile></MediaFiles></Linear></Creative></Creatives></InLine></Ad></VAST>"""
WRAP = """<VAST version="3.0"><Ad id="w"><Wrapper><AdSystem>w</AdSystem><VASTAdTagURI><![CDATA[%(a)s/inline]]></VASTAdTagURI><Error>%(a)s/px/werr</Error>
<Impression>%(a)s/px/wimp</Impression><Creatives><Creative><Linear><TrackingEvents><Tracking event="complete">%(a)s/px/wcomplete</Tracking></TrackingEvents></Linear></Creative></Creatives></Wrapper></Ad></VAST>"""
SDK = """window.ya={videoAd:{loadModule:function(n){window.__mod=n;return Promise.resolve({AdLoader:{create:function(c){window.__ycfg=c;return Promise.resolve({loadAd:function(){
 if(window.__yempty)return Promise.reject(new Error('NO_AD'));return Promise.resolve({createPlaybackController:function(v,slot){var h={};function go(e){(h[e]||[]).forEach(function(f){f()})}
 return {subscribe:function(e,f){(h[e]=h[e]||[]).push(f)},pauseAd:function(){v.pause()},resumeAd:function(){v.play()},stopAd:function(){go('AdStopped')},playAd:function(){v.src='https://reklama.test/ad.mp4';v.play();
 var b=document.createElement('b');b.id='ytest';b.textContent='Yandex reklama';slot.appendChild(b);go('AdStarted');go('AdPodStarted');go('AdPodImpression');
 if(window.__yloop){v.addEventListener('ended',function(){if(window.__yloop==='start')go('AdStarted');v.currentTime=0;v.play()});return}
 setTimeout(function(){go('AdPodStopped');go('AdStopped')},2500)}}}})}})}}})}}};"""


def media(work):
    path = os.path.join(work, "ad.mp4")
    if not os.path.exists(path):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=orange:s=640x360:r=25:d=5", "-f", "lavfi", "-i", "sine=600:d=5", "-c:v", "libx264", "-g", "25",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", path], check=True)
    return open(path, "rb").read()


def fake(ctx, mp4, sdk=True):
    """Soxta reklama serveri va SDK. Qaytadi: urilgan hisoblagichlar ro'yxati."""
    hits = []

    def serve(r):
        u, h = r.request.url, {"Access-Control-Allow-Origin": "*"}      # ko'p tarmoqlar shunday: cookie bilan so'ralsa, brauzer to'sadi
        name = u[len(AD) + 1:].split("?")[0]
        if name.startswith("px/"):
            hits.append(u[len(AD) + 4:])
            return r.fulfill(status=200, content_type="image/gif", body=b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\x00\x00\x00!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")
        if name.endswith("ad.mp4"):
            return r.fulfill(status=200, content_type="video/mp4", body=mp4, headers=h)
        hits.append("so‘rov/" + name)
        track = "".join('<Tracking event="%s"><![CDATA[%s/px/%s]]></Tracking>' % (e, AD, e) for e in EVENTS)
        body = {"wrap": WRAP % {"a": AD}, "inline": INLINE % {"a": AD, "t": track, "f": "ad.mp4"}, "buzuq": INLINE % {"a": AD, "t": track, "f": "yoq.mp4"},
                "bosh": '<VAST version="3.0"></VAST>', "vpaid": re.sub(r'<MediaFile delivery="progressive" type="video/mp4".*?</MediaFile>', "", INLINE % {"a": AD, "t": track, "f": "ad.mp4"}, flags=re.S)}.get(name)
        if name == "klik":
            return r.fulfill(status=200, content_type="text/html", body="reklama beruvchi")
        if body is None:
            return r.fulfill(status=404, body="", headers=h)
        r.fulfill(status=200, content_type="application/xml", body=body, headers=h)
    ctx.route(AD + "/**", serve)
    if sdk is not None:                                     # None – haqiqiy kutubxona yuklanadi
        ctx.route("https://yandex.ru/**", lambda r: r.fulfill(content_type="application/javascript", body=SDK) if sdk else r.abort())
    return hits


def run(check, wait, open_site, save, mp4):
    """open_site(long, sdk, phone) -> (sahifa, frame, hisoblagichlar); save(ads) -> panel javobi."""
    page = [None]

    def site(**kw):
        page[0], fr, hits = open_site(**kw)
        return page[0], fr, hits

    def count(hits, n):
        page[0].evaluate("() => 1")                        # Playwright soxta serverga so'rovlarni shu chaqiruv paytida uzatadi
        return sum(re.split(r"[?]", h)[0] == n for h in hits)
    now = lambda f: f.evaluate("() => document.querySelector('#video').currentTime")
    stopped = lambda f: f.evaluate("() => document.querySelector('#video').paused")
    rolling = lambda f: f.locator("#player.rolling").count() == 1
    VAST = lambda name, pre=1, mid=0: {"on": True, "url": AD + "/" + name + "?r={random}&u=[PAGEURL]", "pre": pre, "mid": mid}
    Y = {"on": True, "page": "123456", "category": "0", "pre": "1", "mid": "", "every": ""}

    # ---- panel qoidalari
    check("reklama: noto‘g‘ri havola rad etildi", "https://" in (save({"vast": {"on": True, "url": "salom", "pre": 1}}).get("error") or ""))
    check("reklama: hech qayerda chiqmaydigan VAST rad etildi", "kamida bir marta" in (save({"vast": VAST("inline", 0)}).get("error") or ""))
    check("reklama: raqamsiz yoqilmaydi", "partnerId" in (save({"yandex": dict(Y, page="")}).get("error") or ""))
    check("reklama: boshqa sahifaning bloki rad etildi", "Page ID" in (save({"yandex": dict(Y, pre="R-V-999-1")}).get("error") or ""))

    # ---- VAST: o'ram orqali, boshida va o'rtasida
    check("reklama: VAST saqlandi", save({"vast": VAST("wrap", 1, 2), "yandex": dict(Y, on=False), "gap": 10}).get("ok"))
    pg, fr, hits = site()
    fr.click("#big")
    check("VAST: film oldidan chiqdi, film kutib turibdi", wait(lambda: rolling(fr) and "Reklama 0:0" in fr.inner_text("#rolltext"), 15) and not fr.locator("#rollcount").is_visible() and stopped(fr) and now(fr) < 0.1, (fr.inner_text("#roll"), hits))
    check("VAST: playerning o‘z tugmalari yashirin", not fr.locator("#bar").is_visible() and not fr.locator("#top").is_visible())
    check("VAST: ko‘rsatish hisoblandi", wait(lambda: count(hits, "imp") == count(hits, "wimp") == count(hits, "start") == 1, 5) and "CACHEBUSTING" not in " ".join(hits), hits)
    check("VAST: har bir serverdan faqat bir marta so‘raldi", hits.count("so‘rov/wrap") == hits.count("so‘rov/inline") == 1, hits)
    skip = fr.locator("#rollskip")
    check("VAST: 2 soniyagacha o‘tkazib bo‘lmaydi", "O‘tkazib yuborish: " in skip.inner_text() and skip.is_disabled(), skip.inner_text())
    check("VAST: keyin o‘tkazish mumkin", wait(lambda: skip.is_enabled(), 5))
    skip.click()
    check("VAST: o‘tkazildi, film boshidan boshlandi", wait(lambda: not rolling(fr) and 0.5 < now(fr) < 5, 20) and wait(lambda: count(hits, "skip") == 1, 3) and count(hits, "complete") == 0, (now(fr), hits))
    wait(lambda: now(fr) > 12, 20)                          # reklamalar orasidagi eng kam vaqt o'tsin
    fr.evaluate("() => { document.querySelector('#video').currentTime = 21 }")
    check("VAST: film o‘rtasida ham chiqdi", wait(lambda: rolling(fr) and count(hits, "imp") == 2, 20), hits)
    check("VAST: oxirigacha ko‘rsatildi, film o‘sha joydan davom etdi", wait(lambda: not rolling(fr) and 21 < now(fr) < 27, 25) and not stopped(fr), now(fr))
    check("VAST: hamma bosqich hisoblandi", wait(lambda: all(count(hits, e) >= 1 for e in ("firstQuartile", "midpoint", "thirdQuartile", "complete", "wcomplete")), 5) and not count(hits, "err"), hits)
    pg.context.close()

    # ---- bosilganda reklama beruvchi ochiladi, reklama to'xtab turadi
    save({"vast": VAST("inline")})
    pg, fr, hits = site()
    fr.click("#big")
    wait(lambda: fr.locator("#rolllink").is_visible(), 15)
    with pg.context.expect_page() as new:
        fr.click("#rolllink", position={"x": 200, "y": 100})
    check("VAST: bosilganda reklama sayti ochildi", new.value.url == AD + "/klik" and wait(lambda: count(hits, "click") == 1, 3), new.value.url)
    new.value.close()
    check("VAST: qaytganda davom ettirish tugmasi bor", wait(lambda: fr.locator("#rollplay").is_visible(), 5))
    fr.click("#rollplay")
    check("VAST: davom etdi va film boshlandi", wait(lambda: not rolling(fr) and now(fr) > 0.5, 20) and count(hits, "imp") == 1, hits)
    pg.context.close()

    # ---- reklama bo'lmasa, film kutdirmaydi
    for name, why in (("bosh", "bo‘sh javob"), ("vpaid", "mos video yo‘q"), ("buzuq", "video ochilmadi"), ("yoq-manzil", "server xatosi")):
        save({"vast": VAST(name)})
        pg, fr, hits = site()
        fr.click("#big")
        t = time.time()
        check("reklama chiqmasa film boshlanadi: " + why, wait(lambda: not rolling(fr) and now(fr) > 0.5, 25) and count(hits, "imp") == 0 and count(hits, "so‘rov/" + name) == 1, (round(time.time() - t, 1), hits))
        pg.context.close()

    # ---- Yandex: SDK'ga to'g'ri ma'lumot boradi
    check("reklama: Yandex saqlandi", save({"yandex": Y, "vast": dict(VAST("inline"), on=False)}).get("ok"))
    pg, fr, hits = site(long=True)
    fr.click("#big")
    check("Yandex: reklama chiqdi", wait(lambda: fr.locator("#ytest").is_visible(), 15) and rolling(fr) and stopped(fr))
    cfg = fr.evaluate("() => [window.__mod, window.__ycfg]")
    check("Yandex: partnerId, category, impId, sayt manzili va davomiylik berildi", cfg[0] == "AdLoader" and {k: cfg[1].get(k) for k in ("partnerId", "category", "impId")} == {"partnerId": 123456, "category": 0, "impId": 1}
          and "film.test" in cfg[1]["targetRef"] and "/v/" in cfg[1]["videoContentUrl"] and cfg[1]["videoContentDuration"] >= 120, cfg)
    check("Yandex: tugagach film boshlandi", wait(lambda: not rolling(fr) and now(fr) > 0.5, 20) and not stopped(fr), now(fr))
    pg.context.close()

    # ---- Yandex reklamasi tugamay qayta-qayta boshlansa (AdStopped kelmaydi): bir necha martadan keyin to'xtatiladi, film boshlanadi
    for how in ("start", "quiet"):
        save({"yandex": Y, "vast": dict(VAST("inline"), on=False)})
        pg, fr, hits = site(long=True)
        fr.evaluate("(h) => { window.__yloop = h }", how)
        fr.click("#big")
        t = time.time()
        check("Yandex aylanib qolsa ham film boshlandi (%s)" % how, wait(lambda: not rolling(fr) and now(fr) > 0.5, 60), round(time.time() - t, 1))
        pg.context.close()

    # ---- Yandex ishlamasa, o'rniga VAST
    save({"yandex": Y, "vast": VAST("inline")})
    pg, fr, hits = site(long=True, sdk=False)
    fr.click("#big")
    check("Yandex to‘silgan: o‘rniga VAST chiqdi", wait(lambda: count(hits, "imp") == 1, 20), hits)
    check("  keyin film boshlandi", wait(lambda: not rolling(fr) and now(fr) > 0.5, 20))
    pg.context.close()

    # ---- boshida ketma-ket: "Reklama 1/3", 2/3, 3/3
    def watch(fr):
        """Ekranga chiqqan "Reklama 1/3" yozuvlarini tartib bilan yozib boradi."""
        fr.evaluate("""() => { window.__seen = []; new MutationObserver(function () { ['rollcount', 'rolltext'].forEach(function (i) {
            var e = document.getElementById(i), m = e.hidden ? null : /^Reklama \\d\\/\\d/.exec(e.textContent), s = window.__seen; if (m && s[s.length - 1] !== m[0]) s.push(m[0]); });
        }).observe(document.getElementById('roll'), { subtree: true, childList: true, characterData: true, attributes: true }) }""")

    def row(fr):
        """Film boshlanguncha qanday sonlar ko'rindi va film shu payt kutib turdimi."""
        still, end = True, time.time() + 60
        while time.time() < end and (rolling(fr) or now(fr) < 0.3):
            s = fr.evaluate("() => [document.querySelector('#video').paused, document.getElementById('player').classList.contains('rolling')]")
            still = still and (s[0] or not s[1])
            time.sleep(0.15)
        return fr.evaluate("() => window.__seen"), still and not rolling(fr)
    three = ["Reklama 1/3", "Reklama 2/3", "Reklama 3/3"]
    save({"yandex": Y, "vast": VAST("inline", 2)})
    pg, fr, hits = site(long=1200)
    watch(fr)
    fr.click("#big")
    wait(lambda: fr.locator("#ytest").is_visible(), 15)
    over = fr.evaluate("() => [document.getElementById('rollcount').hidden, document.getElementById('rolltext').hidden, document.getElementById('rollv').clientHeight - document.getElementById('player').clientHeight]")
    check("ketma-ket: Yandex reklamasi to‘liq o‘lchamda, ustida yozuv yo‘q", over == [True, True, 0], over)
    got = row(fr)
    check("ketma-ket: Yandex, VAST, VAST, keyin film", got == (three, True) and wait(lambda: count(hits, "imp") == count(hits, "complete") == 2, 5) and count(hits, "so‘rov/inline") == 2, (got, hits))
    pg.context.close()
    save({"vast": VAST("inline", 4)})
    pg, fr, hits = site(long=True)
    watch(fr)
    fr.click("#big")
    got = row(fr)
    check("ketma-ket: 10 daqiqagacha bo‘lgan videoda jami 2 ta", got == (["Reklama 1/2", "Reklama 2/2"], True) and count(hits, "imp") == count(hits, "so‘rov/inline") == 1, (got, hits))
    pg.context.close()
    save({"vast": VAST("bosh", 3)})
    pg, fr, hits = site(long=1200)
    watch(fr)
    fr.click("#big")
    got = row(fr)
    check("ketma-ket: VAST’da reklama yo‘q, bir marta so‘raldi, Yandex’dan keyin film", got[1] and "Reklama 2" not in " ".join(got[0]) and count(hits, "so‘rov/bosh") == 1, (got, hits))
    pg.context.close()
    save({"yandex": dict(Y, on=False), "vast": VAST("inline", 2)})
    pg, fr, hits = site(phone=True)
    fr.evaluate("() => { window.__hid = true; Object.defineProperty(document, 'hidden', { get: function () { return window.__hid; } }) }")
    watch(fr)
    fr.tap("#big")
    time.sleep(1.5)
    check("bosishda boshqa oyna ochilsa, reklama ham, film ham kutadi", rolling(fr) and stopped(fr) and not hits, hits)
    fr.evaluate("() => { window.__hid = false; document.dispatchEvent(new Event('visibilitychange')) }")
    loud = lambda: fr.evaluate("() => [!document.getElementById('rollv').muted, document.getElementById('rollsound').getAttribute('aria-label')]")
    wait(lambda: count(hits, "imp") == 1 and fr.locator("#rollsound").is_visible(), 10)
    first = loud()
    fr.tap("#rollsound")
    check("VAST: ovoz tugma bilan o‘chdi", first == [True, "Ovozni o‘chirish"] and loud() == [False, "Ovozni yoqish"] and wait(lambda: count(hits, "mute") == 1, 3) and not count(hits, "click"), (first, loud(), hits))
    wait(lambda: count(hits, "imp") == 2, 15)
    check("VAST: keyingi reklama ham ovozsiz", loud() == [False, "Ovozni yoqish"], loud())
    fr.tap("#rollsound")
    check("VAST: ovoz qayta yoqildi", loud() == [True, "Ovozni o‘chirish"] and wait(lambda: count(hits, "unmute") == 1, 3), (loud(), hits))
    fr.tap("#rollsound")
    got = row(fr)
    check("VAST ovozsiz bo‘lsa ham, film o‘z ovozida boshlandi", fr.evaluate("() => !document.querySelector('#video').muted"))
    check("qaytganda ikkala VAST ham chiqdi", got == (["Reklama 1/2", "Reklama 2/2"], True) and wait(lambda: count(hits, "imp") == 2, 5), (got, hits))
    pg.context.close()

    # ---- haqiqiy kutubxona, Yandex'ning ochiq sinov raqami bilan: reklama kelishi shart emas, film esa albatta boshlansin
    if os.environ.get("CI"):
        save({"yandex": dict(Y, page="291193", pre=""), "vast": VAST("inline")})
        pg, fr, hits = site(long=1200, sdk=None)
        fr.click("#big")
        steps, end = [], time.time() + 130
        while time.time() < end and (rolling(fr) or now(fr) < 0.5):   # Yandex reklamani rus tilidagi brauzerga beradi
            s = fr.evaluate("() => [!!(window.ya && ya.videoAd), document.getElementById('roll').className, ['rollcount', 'rolltext'].map(function (i) { var e = document.getElementById(i); return e.hidden ? '' : e.textContent.slice(0, 11); }).join(''), document.getElementById('rollslot').childElementCount, Math.floor(document.getElementById('rollv').currentTime), document.querySelector('#video').paused]")
            if not steps or steps[-1] != s:
                steps.append(s)
            time.sleep(0.3)
        print("::notice title=Haqiqiy Yandex SDK::[yuklandi, holat, hisoblagich, tugmalar, reklama soniyasi, film kutyapti]: %s" % steps)
        check("haqiqiy Yandex SDK bilan: keyin VAST, keyin film", not rolling(fr) and now(fr) > 0.5 and count(hits, "imp") == 1, steps)
        pg.context.close()

    # ---- telefon
    save({"yandex": dict(Y, on=False), "vast": VAST("inline")})
    pg, fr, hits = site(phone=True)
    fr.tap("#big")
    check("telefon: reklama ovozi bilan chiqdi", wait(lambda: count(hits, "imp") == 1, 20) and not fr.evaluate("() => document.getElementById('rollv').muted"), hits)
    wait(lambda: fr.locator("#rollskip").is_enabled(), 6)
    fr.tap("#rollskip")
    check("telefon: o‘tkazildi, film boshlandi", wait(lambda: not rolling(fr) and now(fr) > 0.5, 20))
    pg.context.close()

    # ---- o'chirilsa, umuman yuklanmaydi
    check("reklama: o‘chirildi", save({"yandex": dict(Y, on=False), "vast": dict(VAST("inline"), on=False), "gap": 300}).get("ok"))
    pg, fr, hits = site()
    fr.click("#big")
    check("o‘chiq bo‘lsa, reklama skripti ham yo‘q", wait(lambda: now(fr) > 0.5, 20) and not hits and fr.evaluate("() => !window.TasmaRoll && !document.getElementById('roll')"), hits)
    pg.context.close()


def panel(check, wait, pg):
    """Paneldagi bo'lim: saqlash, yoqish, tekshirish. pg – kirilgan panel, soxta server ulangan."""
    pg.evaluate("() => { location.hash = '#sozlamalar' }")
    pg.wait_for_selector("#roll-yandex")
    val = lambda k: pg.input_value("#r-" + k)
    pg.fill("#r-yandex-page", "123456")
    pg.fill("#r-yandex-pre", "1")
    check("panel: kategoriya o‘zi 0", val("yandex-category") == "0", val("yandex-category"))
    pg.click("#roll-yandex >> text=Saqlash")
    saved = lambda: pg.evaluate("async () => (await (await fetch('/api/state')).json()).settings.ads")
    check("panel: Yandex saqlandi, hali o‘chiq", wait(lambda: saved()["yandex"]["page"] == 123456, 5) and saved()["yandex"] == {"on": False, "page": 123456, "category": 0, "pre": 1, "mid": 0, "every": 0}, saved())
    pg.check("#roll-yandex input[type=checkbox]")
    check("panel: Yandex yoqildi", wait(lambda: saved()["yandex"]["on"] and "Yoqilgan" in pg.inner_text("#roll-yandex"), 5))
    pg.uncheck("#roll-yandex input[type=checkbox]")
    check("panel: Yandex o‘chirildi", wait(lambda: not saved()["yandex"]["on"] and "O‘chiq" in pg.inner_text("#roll-yandex"), 5))
    pg.fill("#r-vast-url", "")
    pg.click("#roll-vast input[type=checkbox]")
    check("panel: havolasiz VAST yoqilmadi", wait(lambda: "havolani yozing" in pg.inner_text("#toast"), 5) and not pg.is_checked("#roll-vast input[type=checkbox]") and not saved()["vast"]["on"])
    for name, good, words in (("inline", True, "Ishlayapti"), ("vpaid", False, "VPAID"), ("bosh", False, "reklama yo‘q")):
        pg.fill("#r-vast-url", AD + "/" + name)
        pg.click("#roll-vast >> text=Tekshirib ko‘rish")
        pg.frame_locator("#sheet iframe").locator("#big").wait_for()
        fr = next(f for f in pg.frames if "reklama=vast" in f.url)
        wait(lambda: fr.evaluate("() => document.querySelector('#cover').style.backgroundImage") != "", 10)
        fr.click("#big")
        check("panel: tekshirish natijasi (%s)" % name, wait(lambda: words in pg.inner_text("#rollresult"), 25) and pg.locator("#rollresult.good").count() == int(good)
              and "reklama.test: VAST 3.0" in pg.inner_text("#rolltrail"), (pg.inner_text("#rollresult"), pg.inner_text("#rolltrail")))
        pg.click("#sheet >> text=Yopish")
        pg.wait_for_selector("#r-vast-url")
    pg.fill("#r-vast-url", AD + "/inline")
    pg.fill("#r-vast-pre", "2")
    pg.fill("#r-vast-mid", "3")
    pg.click("#roll-vast input[type=checkbox]")
    check("panel: boshida 2 ta, davomida 3 marta saqlandi", wait(lambda: saved()["vast"] == {"on": True, "url": AD + "/inline", "pre": 2, "mid": 3}, 5), saved())
    pg.click("text=Ketma-ketlikni ko‘rish")
    pg.frame_locator("#sheet iframe").locator("#big").wait_for()
    fr = next(f for f in pg.frames if "reklama=hammasi" in f.url)
    wait(lambda: fr.evaluate("() => document.querySelector('#cover').style.backgroundImage") != "", 10)
    fr.click("#big")
    check("panel: ketma-ketlikda ikkalasining natijasi", wait(lambda: pg.locator("#rolltrail li.good").count() == 2, 30), pg.inner_text("#rolltrail"))
    pg.click("#sheet >> text=Yopish")
    pg.wait_for_selector("#r-vast-url")
    pg.uncheck("#roll-vast input[type=checkbox]")
    wait(lambda: "O‘chiq" in pg.inner_text("#roll-vast"), 5)
    pg.fill("#r-vast-url", "")
    pg.fill("#r-vast-pre", "1")
    pg.fill("#r-vast-mid", "")
    pg.click("#roll-vast >> text=Saqlash")
    check("panel: havola tozalandi", wait(lambda: saved()["vast"] == {"on": False, "url": "", "pre": 1, "mid": 0}, 5), saved())
