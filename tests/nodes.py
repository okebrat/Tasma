"""Panel va ikkita node: ulash, taqsimlash, kesh, server o'chishi. Docker konteynerlari: panel, n1, n2.

    python3 tests/nodes.py https://video.tasma.test PAROL
"""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time

os.environ.setdefault("CHROME", "/usr/bin/google-chrome")
import e2e
from e2e import BASE, TIME, WORK, check, make, wait
from playwright.sync_api import sync_playwright

VIDEO = "cdn.tasma.test"
NAMES = {"n1": "n1.tasma.test", "n2": "n2.tasma.test"}


def sh(box, cmd, ok=True):
    r = subprocess.run(["docker", "exec", box, "bash", "-c", cmd], capture_output=True, text=True)
    if ok and r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:], flush=True)
    return r


def main():
    # Player 60 soniyagacha oldindan yuklaydi: server o'chishini sinash uchun film undan ancha uzun
    film = make("Katta.Film.720p.mkv", 300, [("uzb", 440), ("rus", 880)], "1280x720")
    rules = ["MAP %s %s" % (h, socket.gethostbyname(h)) for h in [BASE.split("/")[2], VIDEO, *NAMES.values()]]
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=e2e.CHROME, args=[
            "--host-resolver-rules=" + ", ".join(rules + ["MAP *.test 127.0.0.1"]),
            "--autoplay-policy=no-user-gesture-required", "--no-proxy-server", "--disable-features=WebRtcHideLocalIpsWithMdns",
            "--unsafely-treat-insecure-origin-as-secure=http://film.test:9000"])          # haqiqiy saytlar https bilan ochiladi, P2P esa faqat shundaylarda ishlaydi
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 420, "height": 900})
        page = ctx.new_page()
        errors, said = [], []                                  # said: panel so'ragan savollar, tartib bilan

        def agree(d):                                          # bitta oynaga bitta javob beruvchi: ikkinchisi qo'shilsa, Playwright xato beradi
            said.append(d.message)
            try:
                d.accept()
            except Exception as e:
                errors.append("dialog: %s" % e)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", agree)
        page.goto(BASE + "/?lang=uz")
        page.fill("input[type=password]", e2e.PASSWORD)
        page.click("button")
        page.wait_for_selector("#nav")

        def api(method, path, data=None):
            return page.evaluate("""async ([m, u, d]) => { const r = await fetch(u, {method: m,
                headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: d ? JSON.stringify(d) : undefined});
                return r.json(); }""", [method, path, data])
        api("PATCH", "/api/settings", {"player_lang": "uz"})
        api("POST", "/api/domains", {"domain": "film.test"})
        page.click("#nav >> text=Videolar")
        with page.expect_file_chooser() as fc:
            page.click("text=Video yuklash")
        fc.value.set_files(film)

        # ---- node'larni paneldagi buyruq bilan ulash
        ids = {}
        nodes = lambda: api("GET", "/api/nodes")["nodes"]
        node = lambda k: next(n for n in nodes() if n["id"] == ids[k])
        for k, domain in NAMES.items():
            page.click("#nav >> text=Serverlar")
            wait(lambda: page.locator("#nodes .node").count(), 10)
            page.click("text=Server qo‘shish")
            page.fill("#addnode input >> nth=0", domain)
            page.click("#addnode button")
            page.wait_for_selector("#command textarea")
            command = page.input_value("#command textarea")
            ids[k] = next(n["id"] for n in nodes() if n["domain"] == domain)
            r = sh(k, "set -o pipefail; " + command)
            check("%s: paneldagi buyruq bilan o‘rnatildi" % k, r.returncode == 0 and "The server is connected to the panel: https://" + domain in r.stdout and "✗" not in r.stdout,
                  r.stdout[-900:] + r.stderr[-900:])
            check("%s: panelda “Ishlayapti”" % k, wait(lambda: "Ishlayapti" in page.inner_text("#nodestate"), 30), page.inner_text("#nodestate"))
            page.click("text=Yopish >> nth=0")
        loads = lambda: [n["load"] or {} for n in nodes()] + [api("GET", "/api/nodes")["main"]["load"] or {}]
        check("hamma server CPU va RAM holatini bildirdi", wait(lambda: all(0 <= x.get("cpu", -1) <= 100 and x["cores"] and 0 < x["ram"] < x["total"] for x in loads()), 30), loads())
        page.click("#nav >> text=Serverlar")
        check("panelda CPU va RAM ko‘rindi", wait(lambda: page.inner_text("#nodes").count("% band, ") == 3 and page.inner_text("#nodes").count("RAM") == 3, 15), page.inner_text("#nodes"))
        check("ishlatilgan buyruq ikkinchi marta o‘tmaydi", sh("n2", command, False).returncode != 0)
        check("node’da panel va ffmpeg yo‘q", sh("n1", "command -v ffmpeg gunicorn; ls -d /etc/systemd/system/tasma-web.service /opt/tasma/{app.py,worker.py,static,templates} /var/lib/tasma/uploads", False).stdout.strip() == "")
        text = sh("n1", "tasma").stdout
        check("node’da faqat o‘ziga tegishli buyruqlar", "tasma domain n1.example.com" in text and "password" not in text and "video-domain" not in text, text)
        check("panel buyruqlari node’da rad etiladi", all(sh("n1", "tasma " + x, False).returncode == 1 for x in ("password", "video-domain video.sayt.uz")))
        check("panel serverida ro‘yxat to‘liq", "tasma password" in sh("panel", "tasma").stdout and "video-domain" in sh("panel", "tasma").stdout)

        def video():
            v = api("GET", "/api/state")["videos"]
            return v[0] if v and v[0]["status"] == "ready" else None
        vid = wait(video, 420, 2)["id"]
        where = lambda: {c["name"]: c["state"] for c in api("GET", "/api/videos/%s/copies" % vid)["copies"]}
        check("doimiy nusxa bitta node’ga ko‘chdi", wait(lambda: list(where().values()) == ["ready"], 120, 2), where())
        home = next(k for k, d in NAMES.items() if d in where())
        away = "n2" if home == "n1" else "n1"

        # ---- serverlar bir-birini o'lchaydi: node'ni panel serveri, panel serverini node (haqiqiy havola, nginx va SSL orqali)
        for k in (ids[home], ids[away], "main"):               # ikkinchi node'da nusxa yo'q: kesh orqali uzatayotgani o'lchanadi
            r = api("POST", "/api/nodes/%s/measure" % k, {})
            check("o‘lchash buyurildi", r.get("ok"), r)
        speeds = lambda: (lambda d: {**{n["domain"]: n["measured"] for n in d["nodes"]}, "main": d["main"]["measured"]})(api("GET", "/api/nodes"))
        check("haqiqiy tezlik o‘lchandi", wait(lambda: min(speeds().values()) > 100e6, 90, 2), speeds())
        print("  o‘lchangan:", {k: "%d Mbit/s" % (v / 1e6) for k, v in speeds().items()}, flush=True)

        # ---- tomoshabinlar
        with open(os.path.join(WORK, "v.html"), "w") as f:
            f.write('<!doctype html><body style="margin:0"><iframe src="%s/v/%s" allow="autoplay" style="width:100%%;height:560px;border:0"></iframe>' % ("https://" + VIDEO, vid))
        import functools
        import http.server
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WORK)
        handler.func.log_message = lambda *a: None
        threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 9000), handler).serve_forever, daemon=True).start()

        def viewer():
            c = browser.new_context(ignore_https_errors=True, viewport={"width": 1000, "height": 600})
            pg = c.new_page()
            pg.seg, pg.errs, pg.cache = [], [], []
            pg.on("response", lambda r: (pg.seg.append(r.url), pg.cache.append(r.headers.get("x-cache"))) if ".ts" in r.url and r.status == 200 else None)
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            pg.add_init_script("""(() => { let real; window.__rtc = [];           // P2P ichidan: sinov yiqilsa, sababi yozuvda ko'rinsin
                Object.defineProperty(window, 'TasmaPeers', {configurable: true, get: () => real, set: f => { real = new Proxy(f, {apply: (t, me, a) => window.__peers = Reflect.apply(t, me, a)}); }});
                const R = window.RTCPeerConnection; window.RTCPeerConnection = function (c) { const p = new R(c); window.__rtc.push(p); p.addEventListener('icecandidateerror', e => p.bad = e.errorCode + ' ' + e.errorText); return p; };
                // vaqt chizig'i: o'zgargan paytdagina yoziladi. [soniya, topilgan, ulangan, tomoshabinlardan kelgan bayt, oynadagi yozuv, ulanish holati]
                window.__line = []; let was = ''; setInterval(() => { const s = window.__peers && window.__peers.state(); if (!s) return;
                    const ui = [...document.querySelectorAll('#tech dt')].filter(x => x.textContent === 'Boshqa tomoshabinlardan').map(x => x.nextSibling.textContent)[0] || '';
                    const now = [s.known, s.links, s.got, ui, window.__rtc.map(p => p.connectionState).join('+')]; if (String(now) !== was) { was = String(now); window.__line.push([+(performance.now() / 1000).toFixed(1), ...now]); } }, 200); })()""")
            pg.goto("http://film.test:9000/v.html")
            fr = wait(lambda: next((f for f in pg.frames if f != pg.main_frame and "/v/" in f.url), None), 10)
            fr.click("#big")
            return pg, fr
        hosts = lambda pg: {u.split("/")[2] for u in pg.seg}

        a, fa = viewer()
        check("havola video domenida, video node’dan", wait(lambda: fa.evaluate(TIME) > 2, 30) and hosts(a) == {NAMES[home]}, (fa.url[:60], hosts(a)))

        # Nusxa turgan server "to'ldi": keyingi tomoshabinlar kesh node'ga
        api("PATCH", "/api/nodes/" + ids[home], {"capacity": 1})
        full = lambda: (api("GET", "/api/stats")["live"]["nodes"].get(ids[home]) or {}).get("bps", 0) > 650000
        fa.evaluate("() => { document.querySelector('video').currentTime = 150 }")
        check("band kanal panelda ko‘rindi", wait(full, 40), api("GET", "/api/stats")["live"]["nodes"])
        b, fb = viewer()
        check("kanal to‘lganda ikkinchi node’ga yo‘naltirildi", wait(lambda: fb.evaluate(TIME) > 2, 40) and hosts(b) == {NAMES[away]}, hosts(b))
        check("u yerda to‘liq nusxa yo‘q, kesh bor", sh(away, "ls /var/lib/tasma/hls/%s 2>/dev/null | wc -l" % vid).stdout.strip() == "0"
              and int(sh(away, "find /var/lib/tasma/cache -type f | wc -l").stdout) > 1)
        api("PATCH", "/api/nodes/" + ids[home], {"state": "paused"})     # to'xtatilgan serverga yangi tomoshabin bormaydi
        c2, fc2 = viewer()
        check("uchinchi tomoshabin keshdan oldi", wait(lambda: fc2.evaluate(TIME) > 2, 30) and hosts(c2) == {NAMES[away]} and "HIT" in c2.cache, c2.cache[:8])
        live = lambda: api("GET", "/api/stats")["live"]
        check("statistika: jami 3, serverlar bo‘yicha 1 va 2", wait(lambda: live()["viewers"] == 3 and live()["nodes"].get(ids[home], {}).get("viewers") == 1
              and live()["nodes"].get(ids[away], {}).get("viewers") == 2, 30), live())
        wrong = b.seg[0].replace(NAMES[away], NAMES[home])
        check("bir node imzosi boshqasida o‘tmaydi", ctx.request.get(wrong).status == 403)
        b.context.close()
        c2.context.close()

        # ---- nusxa turgan server birdan o'chadi
        api("PATCH", "/api/nodes/" + ids[home], {"capacity": 1000, "state": "active"})
        fa.evaluate("() => { document.querySelector('video').currentTime = 8 }")
        wait(lambda: fa.evaluate(TIME) > 10, 20)
        subprocess.run(["docker", "kill", home], check=True, capture_output=True)
        died, was = time.time(), fa.evaluate(TIME)
        moved = wait(lambda: fa.evaluate(TIME) and len(hosts(a)) > 1, 90)
        check("server o‘chdi: player boshqasiga o‘tdi", moved, (hosts(a), round(time.time() - died)))
        check("ko‘rish davom etdi", wait(lambda: fa.evaluate(TIME) > was + 35, 100) and not fa.locator("#note:visible").count(), (was, fa.evaluate(TIME)))
        check("panel buni ko‘rsatdi", wait(lambda: not node(home)["online"], 40) and node(home)["state"] == "active", node(home)["online"])
        d, fd = viewer()
        check("yangi tomoshabin o‘chgan serverga yuborilmadi", wait(lambda: fd.evaluate(TIME) > 2, 40) and NAMES[home] not in hosts(d), hosts(d))
        check("player xatosiz", not a.errs and not d.errs, a.errs + d.errs)
        d.context.close()
        a.context.close()

        subprocess.run(["docker", "start", home], check=True, capture_output=True)
        subprocess.run(["docker", "exec", home, "true"])
        check("server qaytdi", wait(lambda: node(home)["online"], 90, 2), node(home)["online"])

        # ---- P2P: ikkinchi tomoshabin bo'laklarni serverdan emas, birinchisidan oladi
        api("PATCH", "/api/settings", {"p2p": {"on": True}, "tech": True})
        state = lambda: api("GET", "/api/p2p")
        check("P2P: hamma videoning yig‘indisi tayyor", wait(lambda: state()["ready"] == state()["all"] >= 1, 120, 2), state())

        def stun(host=BASE.split("/")[2]):                     # tomoshabinga tashqi manzilini aytadigan port faqat P2P yoqilganda ochiq
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(1)
                try:
                    s.sendto(b"\x00\x01\x00\x00\x21\x12\xa4\x42" + b"a" * 12, (socket.gethostbyname(host), 3478))
                    return s.recv(100)[:2] == b"\x01\x01"
                except OSError:
                    return False
        check("STUN javob beradi: panel va ikkala node", all(wait(lambda: stun(h), 40, 1) for h in (BASE.split("/")[2], *NAMES.values())))

        def info(f):                                           # playerdagi "Texnik ma'lumot" oynasi: {nomi: qiymati}
            return f.evaluate("""() => { const t = document.getElementById('tech'); if (t.hidden) document.dispatchEvent(new KeyboardEvent('keydown', {key: 'i'}));
                return Object.fromEntries([...t.querySelectorAll('dt')].map(x => [x.textContent, x.nextSibling.textContent])) }""")
        others = lambda f: info(f).get("Boshqa tomoshabinlardan", "")
        inside = lambda f: f.evaluate("""() => ({holat: window.__peers && window.__peers.state(), beradi: window.TasmaPeers && TasmaPeers.gives(), ulanish: window.__rtc.map(p => [p.connectionState, p.iceConnectionState, p.iceGatheringState, p.bad,
            ...(p.localDescription ? p.localDescription.sdp : '').split('\\r\\n').filter(x => /^a=candidate/.test(x)), '|', ...(p.remoteDescription ? p.remoteDescription.sdp : '').split('\\r\\n').filter(x => /^a=candidate/.test(x))])})""")
        # serverdan olingan bo'laklar: tasvir ham, alohida yo'lakdagi ovoz ham (1.33.0 dan ovoz ham tomoshabinlardan keladi)
        plain = lambda: (f2.evaluate("1"), len([u for u in h2.seg if "/v720/" in u or re.search(r"/a\d+/", u)]))[1]
        h1, f1 = viewer()
        wait(lambda: f1.evaluate(TIME) > 8, 40)
        h2, f2 = viewer()
        info(f1)                                               # birinchisining ham oynasi ochiladi: hisoblagichi vaqt chizig'iga yozilsin
        t0 = [f.evaluate("() => performance.now() / 1000") for f in (f1, f2)]
        check("P2P: ikkinchi tomoshabin birinchisiga ulandi", wait(lambda: others(f2).endswith("ulangan: 1"), 60), (inside(f1), inside(f2), h1.errs + h2.errs))
        # Oyna soniyada bir, vaqt chizig'i 0.2 soniyada bir yangilanadi: ikkalasining oxirgi yozuvi ham 5 soniya ichida ulanganini ko'rsatishi kerak
        told = lambda line: line[-1][2] == 1 and line[-1][4].endswith("ulangan: 1")
        wait(lambda: all(told(f.evaluate("() => window.__line")) for f in (f1, f2)), 5, .2)
        lines = [f.evaluate("() => window.__line") for f in (f1, f2)]
        when = [[next((round(x[0] - t, 1) for x in line if x[n]), None) for n in (1, 2)] for line, t in zip(lines, t0)]
        for i, line in enumerate(lines):
            print("  %d-tomoshabin: topildi %s s, ulandi %s s" % (i + 1, *when[i]), *line[-12:], sep="\n    ", flush=True)
        check("P2P: ikkalasi ham 60 soniyada topdi va ulandi, oynadagi son holatga mos", all(x is not None and x < 60 for w in when for x in w) and all(map(told, lines)), (when, lines))
        wait(lambda: not others(f2).startswith("0%"), 60)
        had, was, low_ = plain(), f2.evaluate(TIME), 99
        for _ in range(25):
            low_ = min(low_, f2.evaluate("() => { const v = document.querySelector('video'), b = v.buffered; return b.length ? b.end(b.length - 1) - v.currentTime : 0 }"))
            time.sleep(1)
        first = f2.evaluate("() => performance.getEntriesByType('resource').map(x => x.name).filter(x => x.includes('/play/peers/'))")
        check("P2P: panelda joy bor paytda tomoshabinlarni panel tanishtiradi", first and all(x.startswith("https://" + VIDEO + "/") for x in first), first[:3])
        check("P2P: 25 soniyada serverdan bitta ham tasvir bo‘lagi olmadi (%s)" % others(f2), plain() == had, (had, plain(), info(f2)))
        check("P2P: film to‘xtamay ketdi (eng kam zaxira %.0f s)" % low_, f2.evaluate(TIME) > was + 20 and low_ > 10, (was, f2.evaluate(TIME), low_))
        print("  texnik ma’lumot:", info(f2), flush=True)
        check("texnik ma’lumot to‘liq", info(f2).get("Server") in NAMES.values() and "×" in info(f2).get("Kadr o‘lchami", "") and "hls.js" in info(f2).get("Player", ""), info(f2))
        check("panel almashinuvni ko‘rsatadi", wait(lambda: state()["linked"] == 2 and state()["share"] > 0, 60, 2), state())
        # birinchi tomoshabin buzuq bo'lak tarqata boshladi: ikkinchisi ishlatmaydi, aloqani uzadi va serverdan oladi
        f1.evaluate("""() => { const send = RTCDataChannel.prototype.send;
            RTCDataChannel.prototype.send = function (x) { if (x instanceof ArrayBuffer) { x = x.slice(0); new Uint8Array(x)[0] ^= 1; } return send.call(this, x); } }""")
        check("P2P: buzuq bo‘lak tarqatgan tomoshabin uzildi", wait(lambda: others(f2).endswith("ulangan: 0"), 60), info(f2))
        had, was = plain(), f2.evaluate(TIME)
        check("P2P: keyingi bo‘laklar serverdan, film davom etyapti", wait(lambda: plain() > had + 1, 60) and f2.evaluate(TIME) > was and not f2.locator("#note:visible").count(), (had, plain(), info(f2)))
        check("player xatosiz", not h1.errs and not h2.errs, h1.errs + h2.errs)
        h1.context.close()
        h2.context.close()

        # ---- P2P: panelda joy qolmasa (dasturi javob bermay qo'ydi), tomoshabinlarni node tanishtiradi va ular o'sha yerda bir-birini topadi
        check("P2P: uchala server ham tanishtira oladi", wait(lambda: state()["servers"] == 3 and state()["room"] > 3000, 30), state())
        print("  P2P uchun joy:", state()["room"], {k: sh(k, "cat /run/tasma-stats/peers.json").stdout[:160] for k in ("panel", "n1", "n2")}, flush=True)
        asked = lambda f: {x.split("/play/peers/")[0] for x in f.evaluate("() => performance.getEntriesByType('resource').map(x => x.name).filter(x => x.includes('/play/peers/'))")}
        check("P2P: panel dasturi ishlab turibdi", sh("panel", "pkill -STOP -u tasma -f peers.py; pgrep -u tasma -f peers.py | wc -l").stdout.strip() != "0")
        check("panel dasturi jim qoldi: faqat node'lar hisobda", wait(lambda: state()["servers"] == 2, 30), state())
        h1, f1 = viewer()
        wait(lambda: f1.evaluate(TIME) > 8, 40)
        h2, f2 = viewer()
        check("P2P: node tanishtirgan ikki tomoshabin ulandi", wait(lambda: others(f2).endswith("ulangan: 1"), 60), (inside(f1), inside(f2), asked(f1), asked(f2), h1.errs + h2.errs))
        check("P2P: ikkalasi ham bitta node’ga murojaat qildi", asked(f1) == asked(f2) and len(asked(f1)) == 1 and asked(f1) < {"https://" + d for d in NAMES.values()}, (asked(f1), asked(f2)))
        check("P2P: bo‘laklar tomoshabindan kelyapti", wait(lambda: not others(f2).startswith("0%"), 60), info(f2))
        sh("panel", "pkill -CONT -u tasma -f peers.py")
        check("P2P: panel dasturi qaytdi", wait(lambda: state()["servers"] == 3, 30), state())
        check("player xatosiz", not h1.errs and not h2.errs, h1.errs + h2.errs)
        h1.context.close()
        h2.context.close()
        api("PATCH", "/api/settings", {"p2p": {"on": False}})
        check("P2P o‘chirilgach, port yopildi", wait(lambda: not stun() and not any(stun(h) for h in NAMES.values()), 60, 2))
        check("P2P o‘chirilgach, tanishtiruvchi dasturlar yopildi", wait(lambda: all(sh(k, "pgrep -u tasma -f peers.py | wc -l").stdout.strip() == "0" for k in ("panel", "n1", "n2")), 150, 5),
              [sh(k, "pgrep -a -u tasma -f peers.py").stdout for k in ("panel", "n1", "n2")])

        # ---- kanal panelda 1 Gbit/s deb yozilgan, amalda esa ancha tor: tomoshabin qotmaydi, yangilari boshqa serverga ketadi
        pid = subprocess.run(["docker", "inspect", "-f", "{{.State.Pid}}", home], capture_output=True, text=True).stdout.strip()

        def narrow(bps):
            tc = ["sudo", "nsenter", "-t", pid, "-n", "tc", "qdisc"]
            subprocess.run(tc + ["del", "dev", "eth0", "root"], capture_output=True)
            if bps:
                r = subprocess.run(tc + ["add", "dev", "eth0", "root", "tbf", "rate", "%dbit" % bps, "burst", "64kb", "latency", "300ms"], capture_output=True, text=True)
                check("sinov: %s kanali %.1f Mbit/s ga siqildi" % (home, bps / 1e6), r.returncode == 0, r.stderr)

        def calm():                                            # oldingi sinovning o'lchovlari keyingisiga aralashmasin
            narrow(0)
            sh("panel", """python3 -c "import sqlite3; c=sqlite3.connect('/var/lib/tasma/tasma.db', timeout=20); c.execute('delete from slow'); c.execute('delete from checks'); c.commit()" """)
            sh(home, "systemctl stop tasma-node; rm -f /var/lib/tasma/limit.json; systemctl start tasma-node")
            # Xotira tozalangach, hamma server qaytadan bir marta o'lchanadi: keyingi sinov shundan keyin boshlansin
            wait(lambda: node(home)["online"] and not node(home)["strain"] and not node(home)["limit"] and min(speeds().values()) > 100e6, 90)
        calm()
        q, fq = viewer()
        check("siqilishdan oldin: nusxasi bor serverdan", wait(lambda: fq.evaluate(TIME) > 4, 40) and hosts(q) == {NAMES[home]}, hosts(q))
        tok = fq.evaluate("() => CFG.token")
        fq.evaluate("""() => { const v = document.querySelector('video'); window.__gap = []; window.__min = 99;
            ['waiting', 'emptied', 'pause'].forEach(e => v.addEventListener(e, () => __gap.push([e, +v.currentTime.toFixed(1)])));
            setInterval(() => { const b = v.buffered; if (b.length) __min = Math.min(__min, b.end(b.length - 1) - v.currentTime) }, 250) }""")
        levels = ctx.request.get("https://%s/play/v/%s/%s" % (VIDEO, vid, vid), params={"w": "sinov", "t": tok}).json()["levels"]
        avg = levels[0]["avg"]
        # Bitta tomoshabinning interneti yomon: shikoyat tekshiriladi, tez chiqadi, server esa aybdor qilinmaydi
        r = ctx.request.get("https://%s/play/v/%s/%s" % (VIDEO, vid, vid), params={"w": "mobil", "t": tok, "slow": ids[home]})
        seen = lambda: "%s, doubt" % ids[home] in sh("panel", "journalctl -u tasma-stats -o cat --no-pager | tail -40").stdout
        check("asossiz shikoyat tekshirildi, server aybsiz", r.status == 204 and wait(seen, 30, 1) and not node(home)["strain"], (r.status, node(home)))
        check("tomoshabinlar o‘sha serverda qoldi", ctx.request.get("https://%s/play/v/%s/%s" % (VIDEO, vid, vid), params={"w": "sinov2", "t": tok}).json()["node"] == ids[home])
        sh("panel", """python3 -c "import sqlite3; c=sqlite3.connect('/var/lib/tasma/tasma.db', timeout=20); c.execute('delete from slow'); c.execute('update checks set data=json_set(data, char(36, 46)||?, 0)', ('next',)); c.commit()" """)
        narrow(avg * 0.5)
        t0, at, t_ = time.time(), fq.evaluate(TIME), fq.evaluate("() => performance.now()")
        # Player ichidagi so'rovlar: [siqilgandan keyingi soniya, server, fayl, holat]
        trail = lambda: fq.evaluate("""t => performance.getEntriesByType('resource').filter(e => /\\.ts|play\\/v/.test(e.name) && e.responseEnd > t)
            .map(e => { const u = new URL(e.name); return [+((e.startTime - t) / 1000).toFixed(1), +((e.responseEnd - t) / 1000).toFixed(1), u.host.split('.')[0],
                /play/.test(u.pathname) ? (u.search.match(/&(not|try|slow)=[^&]*/g) || ['']).join('') : u.pathname.split('/').slice(-2).join('/'), e.responseStatus] })""", t_)
        left = wait(lambda: any(x[2] == away and ".ts" in x[3] for x in trail()), 45)
        took = time.time() - t0
        fq.wait_for_timeout(20000)
        print("  so‘rovlar:", *trail(), sep="\n    ", flush=True)
        gap, low_, went = fq.evaluate("() => __gap"), fq.evaluate("() => __min"), fq.evaluate(TIME) - at
        check("sekinlashgan serverdan %d soniyada boshqasiga o‘tdi" % took, left, hosts(q))
        check("film bir lahza ham to‘xtamadi (eng kam zaxira %.0f s)" % low_, not gap and low_ > 2 and went > time.time() - t0 - 2, (gap, low_, went, time.time() - t0))
        later = lambda: [x for x in trail() if ".ts" in x[3] and x[0] > took + 5]  # o'tishdan oldin ikkala server 4 soniyagacha birga o'lchanadi
        wait(lambda: len(later()) > 2, 60, 1)                                      # oldindan yuklangani ko'p bo'lsa, player keyingisini darhol so'ramaydi
        moved = later()
        check("keyingi bo‘laklar faqat yangi serverdan", len(moved) > 2 and {x[2] for x in moved} == {away}, moved)
        check("panel bildi: server yetishtira olmayapti", wait(lambda: node(home)["strain"], 30), node(home))
        n_, fn = viewer()
        check("yangi tomoshabin darhol boshqa serverga", wait(lambda: fn.evaluate(TIME) > 2, 30) and hosts(n_) == {NAMES[away]}, hosts(n_))
        check("player xatosiz", not q.errs and not n_.errs, q.errs + n_.errs)
        q.context.close()
        n_.context.close()

        # ---- server javobni kechiktirsa: bo'lak 0.3 soniyada kela boshlamasa, o'sha bo'lak ikkinchi serverdan ham so'raladi
        calm()
        k_, fk = viewer()
        check("kechikishdan oldin: nusxasi bor serverdan", wait(lambda: fk.evaluate(TIME) > 4, 40) and hosts(k_) == {NAMES[home]}, hosts(k_))
        alt = ctx.request.get("https://%s/play/v/%s/%s" % (VIDEO, vid, vid), params={"w": "sinov3", "t": fk.evaluate("() => CFG.token")}).json()
        check("player ikkinchi server manzilini ham oldi", alt.get("alt") and NAMES[away] in alt["alt"] and NAMES[home] in alt["base"], (alt.get("base"), alt.get("alt")))
        tc = ["sudo", "nsenter", "-t", pid, "-n", "tc", "qdisc"]
        r = subprocess.run(tc + ["add", "dev", "eth0", "root", "netem", "delay", "1500ms"], capture_output=True, text=True)
        check("sinov: %s javobi 1.5 s kechikadi" % home, r.returncode == 0, r.stderr)
        fk.evaluate("() => { const v = document.querySelector('video'); window.__gap2 = 0; v.addEventListener('waiting', () => __gap2++); v.currentTime = v.currentTime + 100 }")
        got = wait(lambda: int(re.sub(r"\D", "", info(fk).get("Ikkinchi serverdan", "0")) or 0) >= 2, 60, 1)
        went = fk.evaluate(TIME)
        check("kechikkan bo‘laklar ikkinchi serverdan olindi (%s)" % info(fk).get("Ikkinchi serverdan"), got and NAMES[away] in hosts(k_), (info(fk), hosts(k_)))
        check("film davom etdi", wait(lambda: fk.evaluate(TIME) > went + 5, 20) and not fk.locator("#note:visible").count(), (went, fk.evaluate(TIME), info(fk)))
        check("player xatosiz", not k_.errs, k_.errs)
        subprocess.run(tc + ["del", "dev", "eth0", "root"], capture_output=True)
        k_.context.close()

        # Endi haqiqiy chegarani o'lchash: sakkiz tomoshabin, hech biri shikoyat qilmaydi, server buni o'zi sezishi kerak
        calm()
        import ssl
        import urllib.request
        tls, run, sizes = ssl._create_unverified_context(), [True], []

        def fetch(u):
            with urllib.request.urlopen(u, timeout=60, context=tls) as r:
                return r.read()

        def bot(i):
            d = json.loads(fetch("https://%s/play/v/%s/%s?w=bot%d&t=%s&not=%s,main" % (VIDEO, vid, vid, i, urllib.request.quote(tok), ids[away])))
            k = i * 3
            while run[0]:
                t = time.time()
                try:
                    sizes.append(len(fetch("%s/v720/%05d.ts" % (d["base"], k % 48))))
                except OSError:
                    pass
                k += 1
                time.sleep(max(0.05, 3 - (time.time() - t)))
        crowd = [threading.Thread(target=bot, args=(i,), daemon=True) for i in range(8)]
        [t.start() for t in crowd]
        time.sleep(80)
        n = node(home)
        check("server yetishtirayotganda jim turadi", not n["strain"] and not n["limit"] and n["live"]["viewers"] >= 0 and len(sizes) > 100, (n["strain"], n["limit"], len(sizes)))
        need = sum(sizes[-50:]) / len(sizes[-50:]) * 8 * 8 / 3         # sakkiz kishiga kerak bo'lgan jami tezlik
        narrow(need * 0.3)                                             # har biriga ko'rish uchun zo'rg'a yetadigan tezlik
        t0 = time.time()
        found = wait(lambda: node(home)["strain"], 75)          # sezish va boshqa serverdan tekshirib tasdiqlash
        check("server o‘z chegarasini %d soniyada sezdi" % (time.time() - t0), found, node(home))
        time.sleep(12)
        n = node(home)
        check("o‘lchangan chegara haqiqiysiga yaqin", 0.65 < n["limit"] / (need * 0.3) < 1.35 and n["real"] == n["limit"] and n["capacity"] == 1000, (n["limit"], need * 0.3))
        got = {json.loads(fetch("https://%s/play/v/%s/%s?w=yangi%d&t=%s" % (VIDEO, vid, vid, i, urllib.request.quote(tok))))["node"] for i in range(12)}
        check("12 ta yangi tomoshabindan hech biri unga yuborilmadi", got == {ids[away]}, got)
        page.click("#nav >> text=Serverlar")
        check("panelda ham ko‘rinadi", wait(lambda: "yetishtira olmayapti" in page.inner_text("#nodes"), 15), page.inner_text("#nodes"))
        run[0] = False
        narrow(0)
        [t.join(70) for t in crowd]
        check("yuklama ketgach holat tiklandi, chegara esa eslab qolindi", wait(lambda: not node(home)["strain"], 90) and node(home)["limit"] > 0, node(home))
        calm()

        # ---- node'da nusxasi bor videoga sifat qo'shiladi va olib tashlanadi
        def fix(q):
            return page.evaluate("""async ([id, q]) => (await fetch('/api/videos/' + id, {method: 'PATCH', headers: {'X-Panel': '1', 'Content-Type': 'application/json'},
                body: JSON.stringify({qualities: q})})).json()""", [vid, q])
        holder = home if where().get(NAMES[home]) == "ready" else away
        low = lambda: sh(holder, "cat /var/lib/tasma/hls/%s/v240/index.m3u8 2>/dev/null | grep -c ENDLIST; grep -c v240 /var/lib/tasma/hls/%s/master.m3u8" % (vid, vid)).stdout.split()
        r = fix([240])
        check("sifat qo‘shilyapti", r.get("status") in ("queued", "processing", "ready"), r)
        check("node’dagi nusxaga yangi sifat ham ko‘chdi", wait(lambda: low() == ["1", "1"] and where().get(NAMES[holder]) == "ready", 150, 2), (low(), where()))
        f, ff = viewer()
        check("yangi nusxadan ochildi", wait(lambda: ff.evaluate(TIME) > 2, 40), hosts(f))
        f.context.close()
        r = fix([])
        check("olib tashlangan sifat node’dan ham o‘chdi", wait(lambda: low() == ["0", "0"] and where().get(NAMES[holder]) == "ready", 60, 2), (r, low()))

        # ---- to'xtatish: tayyorlash ham, ko'chirish ham
        now_ = lambda: next(v for v in api("GET", "/api/state")["videos"] if v["id"] == vid)
        fix([480, 360])
        wait(lambda: now_()["status"] == "processing", 30)
        r = api("POST", "/api/videos/%s/stop" % vid)
        time.sleep(6)
        check("sifat qo‘shish to‘xtatildi, video o‘z holicha", r.get("ok") and now_()["status"] == "ready" and now_()["levels"] == [720] and where().get(NAMES[holder]) == "ready", (r, now_()["levels"], where()))
        api("POST", "/api/videos/%s/copies" % vid, {"hold": True})
        api("PATCH", "/api/settings", {"copies": 2})
        time.sleep(15)
        check("ko‘chirish to‘xtatilgan: ikkinchi node’ga bormadi, tayyoriga tegilmadi", where() == {NAMES[holder]: "ready"}, where())
        api("POST", "/api/videos/%s/copies" % vid, {"hold": False})
        check("qayta yoqilsa, ikkinchi node’ga ham ko‘chdi", wait(lambda: sorted(where().values()) == ["ready", "ready"], 120, 2), where())
        api("PATCH", "/api/settings", {"copies": 1})
        wait(lambda: len(where()) == 1, 60, 2)
        home = holder = next(k for k, d in NAMES.items() if d in where())      # ortiqcha nusxa qaysi biridan olingani farqsiz
        away = "n2" if home == "n1" else "n1"

        # ---- asl HEVC nusxa node'ga ham ko'chadi, nusxasi yo'q node esa uni kesh qilib beradi
        api("PATCH", "/api/settings", {"hevc": True})
        page.click("#nav >> text=Videolar")
        with page.expect_file_chooser() as fc:
            page.click("text=Video yuklash")
        fc.value.set_files(e2e.make_hevc("Kino.HDR.mkv", 40))
        hd = wait(lambda: next((v for v in api("GET", "/api/state")["videos"] if v["codec"] == "hevc" and v["status"] == "ready"), None), 180, 2) or {}
        on = lambda: [k for k, d in NAMES.items() for c in api("GET", "/api/videos/%s/copies" % hd["id"])["copies"] if c["name"] == d and c["state"] == "ready"]
        check("HEVC video tayyor va node’ga ko‘chdi", (hd.get("hevc") or {}).get("range") == "PQ" and wait(on, 90, 2), hd)
        r = sh(on()[0], "cd /var/lib/tasma/hls/%s && ls h360/init.mp4 hevc.m3u8 && ls h360/*.m4s | wc -l" % hd["id"]).stdout.split()
        check("node’da HEVC fayllari bor", r[:2] == ["h360/init.mp4", "hevc.m3u8"] and int(r[2]) >= 5, r)
        tok = json.loads(re.search(r"window\.CFG=(.*?);</script>", ctx.request.get(BASE + "/v/" + hd["id"]).text()).group(1))["token"]
        ask = lambda skip: ctx.request.get(BASE + "/play/v/%s/%s" % (hd["id"], hd["id"]), params={"w": "sinov", "t": tok, "not": skip}).json()
        one = ask("")
        two = ask(one["node"] + ",main")
        files = []
        for x in (one, two):
            files.append([ctx.request.get(u) for u in (x["hevc"]["src"], x["base"] + "/h360/init.mp4", x["base"] + "/h360/00002.m4s")])
        check("ikkala node ham HEVC’ni bir xil beradi", one["node"] != two["node"] and all(a.status == b.status == 200 and a.body() == b.body() for a, b in zip(*files))
              and files[1][2].headers["content-type"] == "video/mp4", [(x["node"], [f.status for f in fs]) for x, fs in zip((one, two), files)])
        api("PATCH", "/api/settings", {"hevc": False})

        # ---- panel diskini bo'shatish: nusxa faqat node'da
        api("PATCH", "/api/settings", {"main_role": "none"})
        check("panel serveridagi nusxa o‘chdi", wait(lambda: sh("panel", "find /var/lib/tasma/hls -name '*.ts' -o -name '*.m4s' | wc -l").stdout.strip() == "0", 60, 2))
        e, fe = viewer()
        check("video baribir ochiladi", wait(lambda: fe.evaluate(TIME) > 2, 30), hosts(e))
        e.context.close()

        # ---- teskarisi, paneldan bosib: fayllar panelga qaytadi, node'lar faqat kesh bo'lib uzatadi
        before = len(said)
        page.click("#nav >> text=Serverlar")
        page.click("#store .way >> nth=0")
        full = lambda: (lambda d: d["store"]["away"] == 0 and sum(n["ready"] for n in d["nodes"]) == 0 and d["copies"] == -1)(api("GET", "/api/nodes"))
        check("fayllar panelga qaytdi, node’lardagi nusxalar o‘chdi", wait(full, 120, 2) and "panel serveriga qaytariladi" in "".join(said[before:]), (api("GET", "/api/nodes")["store"], said[before:]))
        e, fe = viewer()
        check("video node keshidan ochiladi, paneldan emas", wait(lambda: fe.evaluate(TIME) > 2, 40) and hosts(e) <= set(NAMES.values()), hosts(e))
        # Interneti sekin tomoshabin: eng yuqori sifatga arang yetadi. Node qaytgach u ham paneldan ketishi kerak
        slow, fs = viewer()
        fs.evaluate("() => localStorage.setItem('tasma:quality', '%d')" % levels[0]["q"])
        slow.reload()
        fs = wait(lambda: next((f for f in slow.frames if f != slow.main_frame and "/v/" in f.url), None), 10)
        fs.click("#big")
        line = slow.context.new_cdp_session(fs)
        line.send("Network.enable")
        line.send("Network.emulateNetworkConditions", {"offline": False, "latency": 40, "downloadThroughput": (levels[0]["avg"] * 1.25 + 200000) / 8, "uploadThroughput": 1e6})
        check("sekin internetli tomoshabin node’dan ko‘ryapti", wait(lambda: fs.evaluate(TIME) > 2, 60) and hosts(slow) <= set(NAMES.values()), hosts(slow))
        # node'lar uzildi: panel serveri zaxira bo'lib oladi, ular qaytgach tomoshabin ham qaytadi
        [sh(k, "systemctl stop nginx tasma-node") for k in NAMES]
        fe.evaluate("() => { const v = document.querySelector('video'); v.currentTime = v.duration > 200 ? 90 : v.currentTime }")
        last = lambda: fe.evaluate("""() => { const x = performance.getEntriesByType('resource').filter(e => /\\.ts/.test(e.name)); return x.length ? new URL(x[x.length - 1].name).host : '' }""")
        check("node’lar uzildi: zaxiradagi panel serveri ko‘rsatyapti", wait(lambda: last() not in NAMES.values() and last(), 90), last())
        lasts = lambda f: f.evaluate("""() => { const x = performance.getEntriesByType('resource').filter(e => /\\.ts/.test(e.name)); return x.length ? new URL(x[x.length - 1].name).host : '' }""")
        check("sekin internetli tomoshabin ham zaxiraga o‘tdi", wait(lambda: lasts(fs) not in NAMES.values() and lasts(fs), 90), lasts(fs))
        [sh(k, "systemctl start nginx tasma-node") for k in NAMES]
        wait(lambda: all(node(k)["online"] for k in NAMES), 60)
        ready = [sh(k, "tasma test", False).returncode for k in NAMES]
        was, t_ = fe.evaluate(TIME), fe.evaluate("() => performance.now()")
        fe.evaluate("() => { const n = Date.now; Date.now = () => n() + 400000 }")
        check("node’lar qaytdi: tomoshabin ham paneldan node’ga qaytdi", wait(lambda: last() in NAMES.values(), 120), (last(), fe.evaluate(TIME), was, ready))
        print("  so‘rovlar:", *fe.evaluate("""t => performance.getEntriesByType('resource').filter(e => /\\.ts|play\\/v/.test(e.name) && e.responseEnd > t).slice(0, 40)
            .map(e => { const u = new URL(e.name); return [+((e.startTime - t) / 1000).toFixed(1), u.host.split('.')[0], u.pathname.split('/').slice(-2).join('/'), e.responseStatus] })""", t_), sep="\n    ", flush=True)
        check("sekin internetli tomoshabin ham node’ga qaytdi", wait(lambda: lasts(fs) in NAMES.values(), 240), (lasts(fs), fs.evaluate(TIME)))
        check("player xatosiz", not e.errs and not slow.errs, e.errs + slow.errs)
        e.context.close()
        slow.context.close()
        both = page.evaluate("""async () => (await fetch('/api/settings', {method: 'PATCH', headers: {'X-Panel': '1', 'Content-Type': 'application/json'},
            body: JSON.stringify({copies: -1, main_role: 'none'})})).status""")
        check("bir-biriga zid tanlov rad etiladi", both == 400, both)
        wait(lambda: page.locator("#store .way >> nth=2").count(), 10)
        page.click("#store .way >> nth=2")
        check("yana faqat node’larda, panel diski bo‘shadi", wait(lambda: sh("panel", "find /var/lib/tasma/hls -name '*.ts' -o -name '*.m4s' | wc -l").stdout.strip() == "0", 150, 2), api("GET", "/api/nodes")["store"])
        home = next(k for k, d in NAMES.items() if where().get(d) == "ready")
        away = "n2" if home == "n1" else "n1"

        # ---- node o'zi yangilanadi, keyin bo'shatib olib tashlanadi
        sh(away, "echo 0.9.0 > /opt/tasma/VERSION; systemctl restart tasma-node")
        want = open(os.path.join(os.path.dirname(__file__), "..", "app", "VERSION")).read().strip()
        check("node paneldan keyin o‘zi yangilandi", wait(lambda: sh(away, "cat /opt/tasma/VERSION").stdout.strip() == want
              and node(away)["version"] == want, 150, 3), node(away)["version"])
        check("yangilangan node sog‘lom", sh(away, "tasma test").returncode == 0)
        r = page.evaluate("async u => { const r = await fetch(u, {method: 'DELETE', headers: {'X-Panel': '1'}}); return r.status }", "/api/nodes/" + ids[home])
        check("yagona nusxasi bor serverni bilmay olib tashlab bo‘lmaydi", r == 409, r)
        api("PATCH", "/api/nodes/" + ids[home], {"state": "drain"})
        check("bo‘shatildi: video ikkinchi node’ga ko‘chdi", wait(lambda: node(home)["sole"] == 0 and where().get(NAMES[away]) == "ready", 120, 2), (where(), node(home)["sole"]))
        api("DELETE", "/api/nodes/" + ids[home])
        check("olib tashlandi", len(nodes()) == 1)
        g, fg = viewer()
        check("oxirida ham video ochiladi", wait(lambda: fg.evaluate(TIME) > 2, 30) and hosts(g) == {NAMES[away]}, hosts(g))
        check("panelda xato yo‘q", not errors, errors)
        g.context.close()

        # ---- panel domeni almashadi: node yo'qolmaydi, eski domendagi havola ishlayveradi
        r = sh("panel", "tasma domain panel2.tasma.test")
        check("panel domeni almashdi", r.returncode == 0, r.stdout[-200:])
        seen = lambda: sh("panel", """cd /opt/tasma && python3 -c "import sqlite3,time; print(time.time()-sqlite3.connect('/var/lib/tasma/tasma.db').execute('select max(seen) from nodes').fetchone()[0])" """).stdout
        time.sleep(15)
        check("node yangi domenni o‘zi topdi", wait(lambda: float(seen() or 99) < 12, 60, 3), seen())
        check("eski domenda panel yo‘q, player bor", ctx.request.get(BASE + "/login").status == 404
              and ctx.request.get(BASE + "/v/" + vid, headers={"Referer": "http://film.test/", "Sec-Fetch-Dest": "iframe"}).status == 200)
        check("yangi domenda panel bor", "panel2" in ctx.request.get("https://panel2.tasma.test/").url and ctx.request.get("https://panel2.tasma.test/").status == 200)
        browser.close()
    print("\n%d ta o‘tdi, %d ta xato" % (len(e2e.passed), len(e2e.failed)))
    sys.exit(1 if e2e.failed or not e2e.passed else 0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        check("sinov oxirigacha bormadi", False, e)
        raise
