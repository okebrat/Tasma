"""Linux private network only. No request URLs or unfiltered subprocess logs in CI."""
import contextlib
import http.client
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

from efir import BOX, ROOT, Service, c, ingest, live, until


def networks():
    from efir import push
    Service.setUpClass()
    test = Service("test_1_on_air_and_failover")
    receivers = []
    try:
        vid = "network001"
        out = Path(BOX) / "out.ts"
        xs = push.clean([dict(kind="other", url=f"rtmp://127.0.0.1:{port}/live",
                              key=ingest.new_key(), on=True) for port in (19350, 19351)], [])
        def start():
            receivers.append(subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error",
                "-listen", "1", "-i", push.target(xs[0]), "-c", "copy", "-f", "mpegts",
                str(out.with_suffix(f".{len(receivers)}.ts"))], stderr=subprocess.DEVNULL))
        def size():
            if receivers[-1].poll() is not None:
                start()
            return sum(f.stat().st_size for f in Path(BOX).glob("out.*.ts"))
        start()
        test.add(vid, ["/a.m3u8", "/b.m3u8"], pushes=json.dumps(xs))
        samples = []
        def ready(index, before):
            n = size()
            s = test.st(vid)
            states = [(s.get("pushes", {}).get(x["id"]) or {}).get("state") for x in xs]
            info = (s.get("source"), s.get("state"), *states, len(receivers))
            if not samples or samples[-1] != info:
                samples.append(info)
                print("transition", round(time.monotonic(), 1), *info, n, flush=True)
            return s.get("source") == index and states == ["on", "bad"] and n > before+50000
        assert until(lambda: ready(0, 0), 110)
        before = size()
        print("healthy receiver advancing while second offline", before, flush=True)
        Service.a.kill()
        for f in Path(BOX, "src").glob("a*"):
            f.unlink(missing_ok=True)
        assert until(lambda: ready(1, before), 150), "backup"
        second = size()
        time.sleep(8)
        print("size check", second, size(), flush=True)
        assert ready(1, second), "growth"
        assert all(x["key"] not in Path(live.STATE).read_text() for x in xs), "state"
        print("backup H265 advancing", second, size(), "connections", len(receivers), flush=True)
        assert len(receivers) == 1, "reconnected"
    finally:
        for rx in receivers:
            rx.kill()
            rx.wait()
        Service.tearDownClass()


ENGINES = ("chromium", "firefox", "webkit")


def cameras(engines=ENGINES, client=None):
    from playwright.sync_api import sync_playwright
    from werkzeug.serving import make_server
    import app
    logging.disable(logging.CRITICAL)
    c.init()
    db = c.db()
    srv = make_server("127.0.0.1", 8099, app.app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    # Observe nginx access events in memory. No log files with camera URLs.
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 18251))
    sock.setblocking(False)
    source = (ROOT / "deploy/tasma").read_text()
    block = source.split("whip_block() {", 1)[1].split("<<'CONF'\n", 1)[1].split("\nCONF", 1)[0]
    proxy = source.split("proxy_to() {", 1)[1].split("<<CONF\n", 1)[1].split("\nCONF", 1)[0]
    proxy = proxy.replace("$1", "/").replace(chr(92)+"$", "$")
    prefix = Path(BOX)
    (prefix/"logs").mkdir()
    (prefix/"nginx.conf").write_text("""
daemon off;
pid nginx.pid;
error_log /dev/null;
events {}
http {
    access_log syslog:server=127.0.0.1:18251 combined;
    client_body_temp_path body;
    proxy_temp_path proxy;
    fastcgi_temp_path fastcgi;
    uwsgi_temp_path uwsgi;
    scgi_temp_path scgi;
    server {
        listen """ + (client.server if client else "127.0.0.1") + """:18090;
        location = /log-check { return 204; }
        location @tasma_wait { return 503; }
""" + block + "\n" + proxy + "\n} }")
    nginx = subprocess.Popen([os.environ.get("NGINX", "/usr/sbin/nginx"), "-p", BOX+"/", "-c", "nginx.conf"],
                             stderr=subprocess.DEVNULL)
    worker = subprocess.Popen([sys.executable, "-u", "live.py"], cwd=ROOT/"app",
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    panel = []
    threading.Thread(target=lambda: panel.extend(iter(worker.stdout.readline, b"")), daemon=True).start()
    bad = []
    try:
        with (client or contextlib.nullcontext()), sync_playwright() as pw:
            for name in engines:
                vid, key = c.new_id(), ingest.new_key()
                db.execute("INSERT INTO channels(id,title,created,sources,key) VALUES(?,?,0,?,?)",
                           (vid, vid, '[{"url":"push"}]', key))
                browser = None
                stage = "launch"
                responses = []
                try:
                    assert until(lambda: vid in live.state(), 15)
                    opts = {}
                    if name == "chromium":
                        opts = dict(executable_path=os.environ["CHROME"], args=[
                            "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                            "--disable-features=WebRtcHideLocalIpsWithMdns"])
                    elif name == "firefox":
                        opts = dict(firefox_user_prefs={"media.navigator.streams.fake": True,
                              "media.navigator.permission.disabled": True,
                              "media.peerconnection.ice.obfuscate_host_addresses": False})
                    browser = getattr(pw, name).launch(**opts)
                    permissions = {"permissions": ["camera", "microphone"]} if name == "webkit" else {}
                    page = browser.new_page(viewport={"width": 390, "height": 780}, **permissions)
                    page.on("response", lambda r: responses.append(r.status)
                            if r.request.method == "POST" and "/whip" in r.url else None)
                    stage = "link"
                    res = page.goto("http://127.0.0.1:18090/"+ingest.path(vid, key))
                    assert res.status == 200
                    stage = "camera"
                    page.click("#wake", timeout=7000)
                    page.wait_for_function("document.querySelector('#view').videoWidth>0", timeout=14000)
                    stage = "WHIP"
                    start = time.monotonic()
                    page.click("#go", timeout=5000)
                    page.wait_for_selector("#stage.live", timeout=30000)
                    print(name, "connected", round(time.monotonic()-start, 2), flush=True)
                    stage = "HLS"
                    assert until(lambda: live.on_air(live.state().get(vid)), 65)
                    playlist = Path(live.DIR, vid, "v0", "index.m3u8")
                    stage = "viewer"
                    result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(playlist),
                        "-frames:v", "10", "-f", "framemd5", "-"], capture_output=True, timeout=25)
                    assert result.returncode == 0 and sum(x.startswith(b"0,") for x in result.stdout.splitlines()) >= 10
                    print(name, "viewer decoded", round(time.monotonic()-start, 2), flush=True)
                except Exception as exc:
                    bad.append(name)
                    print(name, stage, type(exc).__name__, "WHIP statuses", responses, flush=True)
                finally:
                    if browser:
                        browser.close()
                    db.execute("DELETE FROM channels WHERE id=?", (vid,))
                    # A silent or misconfigured collector cannot prove redaction.
                    with contextlib.closing(http.client.HTTPConnection("127.0.0.1", 18090, timeout=4)) as probe:
                        probe.request("GET", "/log-check")
                        assert probe.getresponse().status == 204
                    events = []
                    sock.settimeout(1)
                    with contextlib.suppress(TimeoutError):
                        while not any(b"GET /log-check " in x for x in events):
                            events.append(sock.recv(65535))
                    sock.setblocking(False)
                    with contextlib.suppress(BlockingIOError):
                        while True:
                            events.append(sock.recv(65535))
                    control = any(b"GET /log-check " in x for x in events)
                    print(name, "nginx control received", control, flush=True)
                    if not control:
                        bad.append("log control")
                    print(name, "key present in nginx combined, panel, state",
                          any(key.encode() in x for x in events), any(key.encode() in x for x in panel),
                          key in Path(live.STATE).read_text(), flush=True)
                    if any(key.encode() in x for x in events+panel) or key in Path(live.STATE).read_text():
                        bad.append("log")
    finally:
        worker.terminate()
        nginx.terminate()
        worker.wait(30)
        nginx.wait(10)
        srv.shutdown()
        sock.close()
    return bool(bad)


if __name__ == "__main__":
    if not any("192.0.2.10" in line for line in subprocess.check_output(["ip", "-4", "addr"], text=True).splitlines()):
        sys.exit("isolated runner required")
    if sys.argv[1:2] == ["cameras"]:
        engines = sys.argv[2:] or ENGINES
        if not all(name in ENGINES for name in engines):
            sys.exit("Expected chromium, firefox or webkit")
        sys.exit(int(cameras(engines)))
    if len(sys.argv) > 1:
        try:
            networks()
        except Exception as e:
            print("network test failed", type(e).__name__, str(e) if str(e) in ("backup", "growth", "state", "reconnected") else "", flush=True)
            sys.exit(1)
    else:
        result = subprocess.run([sys.executable, "tests/camera127.py", "networks"],
            cwd=ROOT/"preview" if (ROOT/"preview").is_dir() else ROOT, capture_output=True, timeout=330)
        for line in result.stdout.decode(errors="replace").splitlines():
            if line.startswith(("healthy receiver", "backup H265", "network test failed", "transition ", "size check")):
                print(line, flush=True)
        print("network result", result.returncode, flush=True)
        sys.exit(int(cameras() or result.returncode != 0))
