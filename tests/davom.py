"""Yuklash yarmida brauzer yopilsa, qayta ochilganda faylni so'ramay davom etadimi: Safari dvigateli (WebKit) va Firefox'da.

    python3 tests/davom.py https://video.tasma.test PAROL webkit firefox

Internet tezligini va uzilishni brauzerdan mustaqil boshqarish uchun orada sekinlashtiruvchi proksi turadi.
"""
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright

BASE, PASSWORD, ENGINES = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3:]
WORK, passed, failed = tempfile.mkdtemp(), [], []
net = {"rate": 0, "sent": 0}                        # serverga ketayotgan bayt/s (0 – cheklanmagan) va jami ketgani


def check(name, good, info=""):
    print("%s %s %s" % ("✓" if good else "✗", name, info), flush=True)
    (passed if good else failed).append(name)
    if not good:
        if os.environ.get("GITHUB_ACTIONS"):
            print("::error title=davom::%s | %s" % (name, str(info).replace("\n", " ")[:600]), flush=True)


def wait(fn, secs=30):
    end = time.time() + secs
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.25)
    return fn()


def pipe(a, b, up):
    try:
        while True:
            d = a.recv(16384)
            if not d:
                break
            b.sendall(d)
            if up:
                net["sent"] += len(d)
                if net["rate"]:
                    time.sleep(len(d) / net["rate"])
    except OSError:
        pass
    for s in (a, b):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def client(s):
    head = b""
    while b"\r\n\r\n" not in head:
        d = s.recv(4096)
        if not d:
            return
        head += d
    how, where = head.split()[:2]
    if how == b"CONNECT":
        host, port = where.decode().rsplit(":", 1)
    else:
        host, _, port = where.decode().split("/")[2].partition(":")
    try:
        r = socket.create_connection((host, int(port or 80)), 10)
    except OSError:
        return s.close()
    if how == b"CONNECT":
        s.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
    else:
        r.sendall(head)
    threading.Thread(target=pipe, args=(s, r, True), daemon=True).start()
    pipe(r, s, False)


def proxy():
    srv = socket.create_server(("127.0.0.1", 0), backlog=64)

    def run():
        while True:
            s = srv.accept()[0]
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
            threading.Thread(target=client, args=(s,), daemon=True).start()
    threading.Thread(target=run, daemon=True).start()
    return "http://127.0.0.1:%d" % srv.getsockname()[1]


def main():
    film = os.path.join(WORK, "film.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=24:d=20", "-f", "lavfi", "-i", "sine=440:d=20",
                    "-vf", "noise=alls=90:allf=t", "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "16M", "-pix_fmt", "yuv420p", "-c:a", "aac", film], check=True)
    size = os.path.getsize(film)
    print("fayl %.1f MB" % (size / 1e6), flush=True)
    way = proxy()
    with sync_playwright() as p:
        for engine in ENGINES:
            name, home, errors = "Davom-%s.mp4" % engine, os.path.join(WORK, engine), []
            path = os.path.join(WORK, name)
            os.link(film, path)
            chrome = {"executable_path": os.environ["CHROME"]} if engine == "chromium" and os.environ.get("CHROME") else {}

            def opened():
                x = getattr(p, engine).launch_persistent_context(home, proxy={"server": way, "bypass": "<-loopback>"} if engine == "chromium" else {"server": way},
                                                                 ignore_https_errors=True, viewport={"width": 390, "height": 760}, **chrome)
                g = x.new_page()
                g.on("pageerror", lambda e: errors.append(str(e)))
                g.on("dialog", lambda d: d.accept())
                g.goto(BASE + "/#videolar")
                return x, g
            net["rate"] = 0
            x, g = opened()
            if g.locator("input[type=password]").count():
                g.fill("input[type=password]", PASSWORD)
                g.click("button")
                g.wait_for_selector("#nav")
                g.goto(BASE + "/#videolar")
            mine = lambda: g.evaluate("async n => (await (await fetch('/api/state')).json()).videos.find(v => v.filename === n) || null", name) or {}
            kept = lambda: g.evaluate("""async () => { if (!(await indexedDB.databases()).some(d => d.name === 'tasma')) return [];
                const db = await new Promise((ok, no) => { const r = indexedDB.open('tasma'); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
                const all = await new Promise((ok, no) => { const q = db.transaction('files').objectStore('files').getAll(); q.onsuccess = () => ok(q.result); q.onerror = () => no(q.error); });
                db.close(); return all.map(x => x.file.size); }""")
            net["rate"] = 1500000
            g.wait_for_selector("text=Video yuklash")
            with g.expect_file_chooser() as fc:
                g.click("text=Video yuklash")
            fc.value.set_files(path)
            check(engine + ": nusxa saqlandi", wait(lambda: kept() == [size], 30), (kept(), g.evaluate("async () => { const e = await navigator.storage.estimate(); return [e.quota, e.usage] }")))
            check(engine + ": bir qismi yuklandi", wait(lambda: size * 0.3 < mine().get("received", 0) < size, 60), mine().get("received"))
            x.close()
            time.sleep(1)
            net["rate"], net["sent"] = 1500000, 0
            x, g = opened()
            g.wait_for_selector(".item")
            half = mine().get("received", 0)
            check(engine + ": qayta ochilganda faylni so‘ramay davom etdi", 0 < half < size and wait(lambda: "%," in g.inner_text("main") and "/s" in g.inner_text("main"), 15), (half, g.inner_text("main")[:300]))
            net["rate"] = 0
            check(engine + ": tayyor bo‘ldi", wait(lambda: mine().get("status") == "ready", 120), mine())
            check(engine + ": boshidan emas, faqat qolgani ketdi", net["sent"] < size - half / 2, (net["sent"], half, size))
            check(engine + ": uzunligi to‘g‘ri", abs((mine().get("duration") or 0) - 20) < 0.5, mine().get("duration"))
            check(engine + ": nusxa o‘chirildi", wait(lambda: kept() == [], 20), kept())
            check(engine + ": sahifada xato yo‘q", not errors, errors)
            g.evaluate("async id => { await fetch('/api/videos/' + id, {method: 'DELETE', headers: {'X-Panel': '1'}}) }", mine()["id"])
            x.close()
    print("\n%d ta o‘tdi, %d ta xato" % (len(passed), len(failed)))
    sys.exit(1 if failed or not passed else 0)


if __name__ == "__main__":
    main()
