"""Local LiveKit studio. Use a private network as in rtc255.sh, with synthetic cameras.

Set TASMA_MTX, TASMA_LIVEKIT, LK_JS, NGINX and CHROME to the local binaries
and JS matching deploy/tasma. Browser logs, room names and URLs are not emitted.
"""
import base64
import hashlib
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import threading
import time
import unittest

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from efir import BOX, ROOT, c, ingest, live, until
import app
import kit

HOST = "http://127.0.0.1:18090"
H = {"X-Panel": "1"}
TEMP = Path(BOX)
CONTROL = (ROOT / "deploy/tasma").read_text()


def available(port):
    with socket.socket() as client:
        client.settimeout(0.5)
        return client.connect_ex(("127.0.0.1", port)) == 0


def nginx():
    def block(name):
        return CONTROL.split(name + "_block() {", 1)[1].split("<<'CONF'\n", 1)[1].split("\nCONF", 1)[0]

    proxy = CONTROL.split("proxy_to() {", 1)[1].split("<<CONF\n", 1)[1].split("\nCONF", 1)[0]
    proxy = proxy.replace("$1", "/").replace(chr(92) + "$", "$")
    (TEMP / "logs").mkdir()
    (TEMP / "nginx.conf").write_text("""
daemon off;
pid nginx.pid;
error_log /dev/null;
events {}
http {
    access_log off;
    client_body_temp_path body;
    proxy_temp_path proxy;
    fastcgi_temp_path fastcgi;
    uwsgi_temp_path uwsgi;
    scgi_temp_path scgi;
    server {
        listen 127.0.0.1:18090;
        location @tasma_wait { return 503; }
""" + block("whip") + "\n" + block("rtc") + "\n" + proxy + "\n} }")
    return [os.environ["NGINX"], "-p", BOX + "/", "-c", "nginx.conf"]


class Room(unittest.TestCase):
    def child(self, command, **options):
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, **options)

        def stop():
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

        self.addCleanup(stop)
        return process

    def setUp(self):
        self.assertIn("192.0.2.10/", subprocess.check_output(["ip", "-4", "addr"], text=True),
                      "Run inside the rtc255 test network")
        self.assertTrue(kit.here() and ingest.here())
        sdk = Path(os.environ["LK_JS"])
        pin = re.search(r"LKJS_SHA=([^\s;]+)", CONTROL)[1]
        self.assertTrue(base64.b64encode(hashlib.sha256(sdk.read_bytes()).digest()).decode() == pin)
        assets = TEMP / "static"
        shutil.copytree(app.app.static_folder, assets)
        shutil.copyfile(sdk, assets / "livekit-client.umd.js")
        self.addCleanup(setattr, app.app, "static_folder", app.app.static_folder)
        app.app.static_folder = str(assets)
        old = logging.root.manager.disable
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, old)
        c.init()
        self.db = c.db()
        self.addCleanup(self.db.close)
        for k, v in dict(live_on=True, lang="en", player_lang="en", password="local-test-session").items():
            c.set_setting(self.db, k, v)
        self.owner = app.app.test_client()
        with self.owner.session_transaction() as session:
            session["admin"] = c.get_settings(self.db)["password"][-16:]
        channel = self.owner.post("/api/channels", headers=H, json={
            "title": "Studio", "sources": [{"url": "push"}],
            "event": {"on": True, "guests": True, "at": int(time.time()) + 14400}})
        self.assertEqual(channel.status_code, 200)
        self.cid = channel.json["id"]
        self.path = "/api/channels/" + self.cid
        self.guest = "/g/" + self.cid + "-" + self.event()["gkey"]
        web = make_server("127.0.0.1", 8099, app.app, threaded=True)
        self.addCleanup(web.server_close)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.addCleanup(web.shutdown)
        self.child(nginx())
        self.assertTrue(until(lambda: available(18090), 8))
        # Explicit test interface, with no online address discovery or public STUN.
        cmd = 'import common as c; c.server_ip=lambda: "192.0.2.10"; import live; live.main()'
        self.worker = self.child([sys.executable, "-u", "-c", cmd], cwd=ROOT / "app",
                                 env=dict(os.environ, TASMA_SHM=BOX + "/live-tmp"))
        self.assertTrue(until(lambda: self.cid in live.state(), 20))
        self.assertFalse(available(7880))

    def event(self):
        row = self.db.execute("SELECT event FROM channels WHERE id=?", (self.cid,)).fetchone()
        return app.talk.read(row)

    def check_live_parts(self, playlist):
        self.step = "live P2P descriptor"
        c.set_setting(self.db, "p2p", {"on": True})
        viewer = app.app.test_client()
        res = viewer.get(f"/play/v/{self.cid}/{self.cid}",
                         query_string={"t": c.page_token("v", self.cid)})
        self.assertEqual(res.status_code, 200)
        peers = res.json["peers"]
        if c.version_key((ROOT / "app/VERSION").read_text()) < (1, 33, 0):
            self.assertIsNone(peers)
            print("No live P2P advertised before 1.33", flush=True)
            return
        version = self.db.execute("SELECT version FROM channels WHERE id=?", (self.cid,)).fetchone()[0]
        self.assertTrue(peers["live"])
        self.assertEqual(peers["room"], self.cid + ".L" + str(version))
        self.step = "live P2P checksums from actual camera media"
        def present():
            parts = re.findall(r"^(\d+)\.ts", playlist.read_text(), re.M)
            if len(parts) >= 3:
                return [int(n) for n in parts]

        numbers = until(present, 24)
        self.assertTrue(numbers)
        for start in sorted({numbers[0], numbers[-1]}):
            result = viewer.get(f"/play/sums/{peers['room']}/v0",
                                query_string={"t": peers["t"], "from": start})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.headers["Cache-Control"], "no-store")
            first, text = result.data.split(b":", 1)
            self.assertEqual(int(first), start)
            data = base64.b64decode(text, validate=True)
            self.assertGreaterEqual(len(data), 16 * (numbers[-1] - start + 1))
            self.assertEqual(len(data) % 16, 0)
            for offset in range(0, len(data), 16):
                part = playlist.parent / f"{start + offset // 16}.ts"
                self.assertEqual(hashlib.sha256(part.read_bytes()).digest()[:16],
                                 data[offset:offset + 16])
        print("Live P2P camera checksums match, playlist parts", len(numbers), flush=True)

    def test_studio(self):
        self.step = "open browser"
        try:
            with sync_playwright() as pw:
                self.broadcast(pw)
        except Exception as error:
            # Playwright exceptions can contain room URLs or local session data.
            raise self.failureException(f"{self.step} ({type(error).__name__})") from None

    def broadcast(self, pw):
        browser = pw.chromium.launch(executable_path=os.environ["CHROME"], args=[
            "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
            "--disable-features=WebRtcHideLocalIpsWithMdns"])
        errors = []

        def client(width, owner=False):
            ctx = browser.new_context(permissions=["camera", "microphone"],
                                      viewport={"width": width, "height": 820})
            if owner:
                name = app.app.config["SESSION_COOKIE_NAME"]
                token = self.owner.get_cookie(name)
                ctx.add_cookies([dict(url=HOST, name=name, value=token.value)])
            page = ctx.new_page()
            page.set_default_timeout(20000)
            page.on("dialog", lambda dialog: dialog.accept())
            page.on("pageerror", lambda error: errors.append(type(error).__name__))
            return page

        start = time.monotonic()
        st = client(1280, True)
        self.step = "open studio"
        self.assertEqual(st.goto(HOST + "/studio/" + self.cid).status, 200)
        self.step = "wait for on-demand signaling"
        self.assertTrue(until(lambda: available(7880), 25))
        for path in (Path(c.DATA, "livekit.json"), Path(live.DIR, "livekit.yaml")):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        print("Signaling ready and files private", round(time.monotonic() - start, 2), flush=True)
        self.step = "host camera"
        st.click("#open")
        st.wait_for_selector("#desk", timeout=45000)
        self.step = "guest camera"
        guest = client(390)
        self.assertEqual(guest.goto(HOST + self.guest).status, 200)
        guest.fill("#name", "Guest A")
        guest.click("#join")
        for page in (guest, st):
            page.wait_for_function("""()=>[...document.querySelectorAll('#grid .cell')]
                .filter(c=>!c.classList.contains('dark')).length >= 2""", timeout=45000)
        self.assertIn("Guest A", st.inner_text("#people"))
        print("Two participants visible on both sides", round(time.monotonic() - start, 2), flush=True)
        st.bring_to_front()
        self.step = "start and set end time"
        edit = self.owner.patch(self.path, json={"event": {"at": int(time.time()) - 5}}, headers=H)
        self.assertEqual(edit.status_code, 200)
        now = time.time()
        st.locator("#end button").filter(has_text="+15").click()
        self.assertTrue(until(lambda: self.event()["until"] > 0, 10))
        self.assertAlmostEqual(self.event()["until"] - now, 900, delta=10)
        print("End time stored", round(time.monotonic() - start, 2), flush=True)
        self.step = "broadcast over WHIP"
        st.click("#go")
        self.assertTrue(until(lambda: live.on_air(live.state().get(self.cid)), 65))
        self.step = "decode ten frames with audio"
        playlist = Path(live.DIR, self.cid, "v0", "index.m3u8")
        video = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(playlist),
                                "-map", "0:v", "-map", "0:a", "-frames:v", "10",
                                "-f", "framemd5", "-"], capture_output=True, timeout=30)
        self.assertEqual(video.returncode, 0)
        lines = video.stdout.splitlines()
        self.assertEqual(sum(x.startswith(b"0,") for x in lines), 10)
        self.assertTrue(any(x.startswith(b"1,") for x in lines))
        print("HLS video and audio decoded", round(time.monotonic() - start, 2), flush=True)
        self.check_live_parts(playlist)

        def moderate(action, button):
            self.step = action + " button"
            st.bring_to_front()
            with st.expect_response(HOST + self.path + "/guests") as reply:
                button.click()
                self.step = action + " response"
            print("Moderation", action, reply.value.status, flush=True)
            self.assertEqual(reply.value.status, 200)

        self.step = "guest microphone initially enabled"
        self.assertEqual(guest.get_attribute("#mic", "aria-pressed"), "true")
        moderate("mute", st.locator("#people button").filter(has_text="Turn off the microphone"))
        self.step = "muted microphone on guest toolbar"
        guest.wait_for_function("""()=>document.querySelector('#mic').getAttribute('aria-pressed')==='false'""",
                                polling=100)
        self.step = "moderator notification on guest screen"
        guest.wait_for_function("()=>document.querySelector('#state').textContent.includes('microphone')",
                                polling=100)
        self.step = "muted microphone on host screen"
        st.wait_for_function("()=>document.querySelector('#people').textContent.includes('microphone off')",
                             polling=100)
        moderate("kick", st.locator("#people button.danger"))
        self.step = "guest informed of removal"
        guest.wait_for_function("()=>document.querySelector('#told').textContent.includes('removed')",
                                polling=100)
        self.assertFalse(errors)
        st.click("#go")
        self.step = "close event"
        self.assertEqual(self.owner.post(self.path + "/talk", json={"do": "finish"}, headers=H).status_code, 200)
        self.assertEqual(app.app.test_client().get(self.guest).status_code, 404)
        browser.close()
        closed = time.monotonic()
        print("End timer, mute, removal and closed event verified", flush=True)
        self.step = "automatic shutdown"
        self.assertTrue(until(lambda: not available(7880), 110, 1))
        self.assertIsNone(self.worker.poll())
        print("LiveKit stopped after", round(time.monotonic() - closed, 2), flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
