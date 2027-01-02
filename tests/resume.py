"""An unfinished upload in the panel: another file never gets into it, the same file goes on from where it stopped. No server or network needed.

    CHROME=/path/to/chrome python3 tests/resume.py [chromium firefox webkit]

Every engine is run on http://localhost (crypto.subtle works) and on the address of this machine (plain http://, the panel counts SHA-256 itself).
"""
import io
import json
import logging
import os
import re
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

TMP = tempfile.TemporaryDirectory()
for key in ("DATA", "RUN", "RUN_STATS"):
    os.environ["TASMA_" + key] = str(Path(TMP.name) / key)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from playwright.sync_api import sync_playwright                       # noqa: E402
from werkzeug.serving import make_server                              # noqa: E402
import app                                                            # noqa: E402
import common as c                                                    # noqa: E402

MB = 1 << 20
SIZE, HALF = 24 * MB + 11, 17 * MB + 5
passed, failed, seen = [], [], []
net = {"lose": 0, "slow": 0, "cut": 0}             # nechta PUT javobi yo'qoladi; solishtirish necha soniya kutadi; nechanchi baytdan keyin disk qisqaradi


def check(name, good, info=""):
    print("%s %s %s" % ("✓" if good else "✗", name, "" if good else info), flush=True)
    (passed if good else failed).append(name)


def wire(env, start):
    """Everything the panel sends about an upload, in order; the connection is broken here on purpose."""
    m = re.fullmatch(r"/api/videos/(\w+)/(data|proof)", env["PATH_INFO"])
    if not m:
        return app.app(env, start)
    out = {}

    def keep(status, headers, *exc):
        out.update(status=int(status[:3]), headers=headers)
        return start(status, headers, *exc)
    vid, what = m.groups()
    if what == "proof":
        raw = env["wsgi.input"].read(int(env["CONTENT_LENGTH"]))
        import io
        env["wsgi.input"] = io.BytesIO(raw)
        time.sleep(net["slow"])
        got = app.app(env, keep)
        d = json.loads(raw)
        seen.append(("proof", vid, d["at"], d["to"], out["status"]))
        return got
    at = int(env["QUERY_STRING"].split("=")[1])
    body = b"".join(app.app(env, lambda s, h, *e: out.update(status=int(s[:3]), headers=h, line=s)))
    seen.append(("data", vid, at, at + int(env["CONTENT_LENGTH"]), out["status"]))
    if out["status"] == 200 and at and net["cut"]:                    # the server lost power: the disk has less than the database says
        os.truncate(c.source_path(vid), net["cut"])
        net["cut"] = 0
    if out["status"] == 200 and at and net["lose"]:                   # the chunk is accepted, the browser never learns about it
        net["lose"] -= 1
        env["werkzeug.socket"].shutdown(socket.SHUT_RDWR)
        raise ConnectionError("lost on purpose")
    start(out["line"], out["headers"])
    return [body]


def main():
    c.set_setting(con, "password", "local-test-session")
    c.set_setting(con, "lang", "en")
    with app.app.test_request_context():
        cookie = app.app.session_interface.get_signing_serializer(app.app).dumps({"admin": "local-test-session"[-16:]})
    real = app.shutil.disk_usage
    app.shutil.disk_usage = lambda p: real(p)._replace(free=100 << 30)
    server = make_server("0.0.0.0", 0, wire, threaded=True)
    logging.getLogger("werkzeug").disabled = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.200", 9))
        here = s.getsockname()[0]
    one = os.urandom(SIZE)
    gap = bytearray(one)
    gap[(HALF - 2048) // 7 + 5000] ^= 1                               # differs between the samples only
    files = Path(TMP.name) / "files"
    for folder, name, data in (("a", "Film.mp4", one), ("b", "Film.mp4", bytes(gap)), ("c", "IMG_7.mp4", one), ("d", "Film.mp4", os.urandom(SIZE))):
        (files / folder).mkdir(parents=True, exist_ok=True)
        (files / folder / name).write_bytes(data)
    film = lambda folder: str(next((files / folder).iterdir()))
    with sync_playwright() as p:
        for engine in sys.argv[1:] or ["chromium"]:
            chrome = {"executable_path": os.environ["CHROME"], "args": ["--no-sandbox"]} if engine == "chromium" and os.environ.get("CHROME") else {}
            browser = getattr(p, engine).launch(**chrome)
            for host in ("localhost", here):
                base, tag = "http://%s:%d" % (host, server.server_port), "%s %s: " % (engine, "localhost" if host == "localhost" else "http")
                run(browser, base, tag, cookie, one, bytes(gap), film)
            browser.close()
    server.shutdown()
    print("\n%d ta o‘tdi, %d ta xato" % (len(passed), len(failed)))
    sys.exit(1 if failed or not passed else 0)


def run(browser, base, tag, cookie, one, gap, film):
    asked, errors = [], []

    def opened():
        ctx = browser.new_context()
        ctx.add_cookies([{"name": "tasma_panel", "value": cookie, "url": base}])
        page = ctx.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept() if d.type == "beforeunload" else (asked.append(d.message), d.dismiss()))
        page.goto(base + "/#videolar")
        page.wait_for_selector("text=Upload video")
        return page

    def rows():
        return [dict(r) for r in con.execute("SELECT id, filename, received, status FROM videos ORDER BY created")]

    def half(data):
        """An upload that stopped at HALF."""
        con.execute("DELETE FROM videos")
        seen.clear()
        asked.clear()
        vid = c.new_id()
        con.execute("INSERT INTO videos(id,title,filename,size,received,status,created) VALUES(?,'Film','Film.mp4',?,?,'uploading',?)", (vid, SIZE, HALF, time.time()))
        Path(c.source_path(vid)).write_bytes(data[:HALF])
        return vid

    def pick(page, button, path):
        with page.expect_file_chooser() as fc:
            page.click(button)
        fc.value.set_files(path)

    def resume(page, path):
        """Every state that the video window goes through is written down: a short one would be missed from outside."""
        page.reload()
        page.click(".item:has-text('Film')")
        page.evaluate("""() => { const all = window.states = [], look = () => { const t = document.querySelector("#vstate").textContent, s = /Comparing|%, .*\\/s|Choose the file/.exec(t);
            const now = s ? s[0].slice(0, 3) : t.slice(0, 60); if (now !== all[all.length - 1]) all.push(now); };
            look(); new MutationObserver(look).observe(document.querySelector("#sheet"), { subtree: true, childList: true, characterData: true }); }""")
        pick(page, "text=Choose the file and resume", path)
    disk = lambda vid: Path(c.source_path(vid)).read_bytes()
    done = lambda vid: wait(lambda: any(r["id"] == vid and r["status"] == "queued" for r in rows()))
    sent = lambda: [x for x in seen if x[0] == "data"]
    page = opened()

    def wait(fn, secs=20):
        end = time.time() + secs
        while time.time() < end and not fn():
            page.wait_for_timeout(50)                                  # not sleep: dialogs are answered meanwhile
        return fn()
    check(tag + "crypto.subtle " + ("is there" if "localhost" in base else "is missing"), page.evaluate("() => !!(window.crypto && crypto.subtle)") == ("localhost" in base))

    # ---- the same file under another name goes on, and the page says that it is being compared
    vid = half(one)
    net["slow"] = 1.5
    resume(page, film("c"))
    check(tag + "the same file goes on", done(vid) and disk(vid) == one, (rows(), seen))
    net["slow"] = 0
    states = page.evaluate("states")
    check(tag + "the page says what it is doing until the rest is sent", states.count("Com") == 1 and states[states.index("Com") + 1][:2] == "%,", states)
    check(tag + "all of the received part was compared, only the rest was sent", seen[0] == ("proof", vid, 0, HALF, 200) and sent()[0][2] == HALF and sum(x[3] - x[2] for x in sent()) == SIZE - HALF, seen)

    # ---- another file with the same name and size: refused, not one byte is sent
    for folder, why in (("d", "another file"), ("b", "a file that differs in one byte between the samples")):
        vid = half(one)
        resume(page, film(folder))
        check(tag + why + " is refused", wait(lambda: asked, 10) and "is a different file" in asked[0], (asked, seen))
        page.wait_for_timeout(400)
        check(tag + why + " changed nothing", not sent() and rows() == [{"id": vid, "filename": "Film.mp4", "received": HALF, "status": "uploading"}] and disk(vid) == one[:HALF], (seen, rows()))

    # ---- picked with the ordinary button: a separate upload, the unfinished one stays
    vid = half(one)
    page.reload()
    pick(page, "text=Upload video", film("b"))
    check(tag + "a new video with the same name is uploaded separately", wait(lambda: len(rows()) == 2 and rows()[1]["status"] == "queued") and disk(rows()[1]["id"]) == gap
          and rows()[0]["received"] == HALF and disk(vid) == one[:HALF], (rows(), seen))

    # ---- the answer is lost on the way: the page finds out where the server is and compares only the new part
    con.execute("DELETE FROM videos")
    seen.clear()
    net["lose"] = 1
    page.reload()
    pick(page, "text=Upload video", film("a"))
    check(tag + "goes on after a lost answer", done((wait(rows) or [{"id": ""}])[0]["id"]) and disk(rows()[0]["id"]) == one, (rows(), seen))
    proofs = [x for x in seen if x[0] == "proof"]
    check(tag + "the file is not read from the beginning again", len(proofs) == 1 and proofs[0][2] > 0 and proofs[0][4] == 200, seen)

    # ---- the disk of the server has less than was confirmed
    con.execute("DELETE FROM videos")
    seen.clear()
    net["cut"] = 1 * MB + 3
    page.reload()
    pick(page, "text=Upload video", film("a"))
    check(tag + "goes on from what the disk really has", done((wait(rows) or [{"id": ""}])[0]["id"]) and disk(rows()[0]["id"]) == one and any(x[2] == 1 * MB + 3 and x[0] == "data" for x in seen), (rows(), seen))

    # ---- two devices choose different files of one name and size at the same time
    con.execute("DELETE FROM videos")
    seen.clear()
    other = opened()
    page.reload()
    for q, folder in ((page, "a"), (other, "b")):
        pick(q, "text=Upload video", film(folder))
    ok = wait(lambda: len(rows()) == 2 and all(r["status"] == "queued" for r in rows()))
    check(tag + "two devices, two files: both are whole", ok and sorted(disk(r["id"]) for r in rows()) == sorted([one, gap]), (rows(), seen, other.inner_text("body")[:500]))
    check(tag + "no errors on the page", not errors, errors)
    for x in (page, other):
        x.context.close()


if __name__ == "__main__":
    c.init()
    con = c.db()
    main()
