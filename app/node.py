"""Node server xizmati: videolarni panel buyrug'i bo'yicha saqlaydi va statistikani yuboradi.

    node.py             xizmat (systemd)
    node.py join ...    o'rnatishda panelga ulanish
    node.py test        o'rnatishdan keyingi tekshiruv
"""
import json
import os
import shutil
import signal
import socket
import sys
import http.client
import http.server
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

import common as c
import p2p
import probe
import stats
import vault

PANEL = os.environ.get("TASMA_PANEL", "").rstrip("/")
PANELS = os.path.join(c.DATA, "panels.json")       # panelning boshqa manzillari: domeni almashsa kerak bo'ladi
KEY = os.environ.get("TASMA_NODE_KEY", "")
DOMAIN = os.environ.get("TASMA_DOMAIN", "")
HTTPS = os.environ.get("TASMA_HTTPS") == "1"
EVERY = float(os.environ.get("TASMA_SYNC", 4))
SLUGGISH = 8e6                                     # manba bundan sekin (bit/s) bersa, boshqasi so'raladi
GRACE = float(os.environ.get("TASMA_GC", 600))     # keraksiz nusxa shuncha soniyadan keyin o'chiriladi
TIGHT = 512 << 20                                  # diskda bundan kam joy qolsa, yangi bo'lak keshga yozilmaydi


def call(path, data=None, timeout=20, key=None):
    global PANEL
    try:
        return ask(PANEL, path, data, timeout, key)
    except (OSError, ValueError) as e:
        if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 404, 409) or not os.path.exists(PANELS):
            raise
        with open(PANELS) as f:
            others = [p for p in json.load(f) if p != PANEL]
        for p in others:
            try:
                out = ask(p, path, data, timeout, key)
            except (OSError, ValueError):
                continue
            print("The panel address has changed:", p, flush=True)
            PANEL = p
            return out
        raise


def ask(panel, path, data, timeout, key):
    req = urllib.request.Request(panel + path, data=None if data is None else json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + (key or KEY),
                                          "User-Agent": "tasma-node/" + c.app_version()})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


class Store:
    """Diskdagi nusxalar: har bir papkada copy.json ({version, rev}) bor."""

    def __init__(self):
        self.lock = threading.Lock()
        self.have, self.jobs, self.want, self.gone, self.synced = {}, {}, {}, {}, False
        for vid in os.listdir(c.HLS):
            if vid.endswith(".tmp") or vid.startswith("selftest"):      # xizmat bilan bir paytda ketayotgan tekshiruvning papkasi
                continue
            try:
                with open(os.path.join(c.HLS, vid, "copy.json")) as f:
                    d = json.load(f)
                self.have[vid] = [d["version"], d["rev"]]
            except (OSError, ValueError, KeyError):
                shutil.rmtree(os.path.join(c.HLS, vid), ignore_errors=True)

    def report(self):
        with self.lock:
            out = {v: [h[0], 1, None] for v, h in self.have.items()}
            for v, (p, err) in self.jobs.items():
                old = self.have.get(v, [0])[0]
                out[v] = [old, max(0.001, round(p, 3)), err]
            return out

    def next(self):
        with self.lock:
            for vid, (version, rev) in self.want.items():
                if self.jobs.get(vid, (0, None))[1]:
                    continue                                   # xato: panel 10 daqiqadan keyin qayta buyuradi
                if self.have.get(vid) != [version, rev]:
                    return vid
        return None

    def mark(self, vid, version, rev):
        with open(os.path.join(c.HLS, vid, "copy.json"), "w") as f:
            json.dump({"version": version, "rev": rev}, f)
        with self.lock:
            self.have[vid] = [version, rev]
            self.jobs.pop(vid, None)

    def set_want(self, want):
        now = time.time()
        with self.lock:
            self.want, self.synced = want, True
            for vid in [v for v in self.jobs if v not in want]:
                del self.jobs[vid]
            self.gone = {v: self.gone.get(v, now) for v in self.have if v not in want}
            dead = [v for v, t in self.gone.items() if now - t >= GRACE]
            for v in dead:
                del self.have[v], self.gone[v]
        for v in dead:
            shutil.rmtree(os.path.join(c.HLS, v), ignore_errors=True)
            print("Deleted:", v, flush=True)


    def sweep(self):
        """Ko'chirish to'xtatilgan bo'lsa, chala nusxasi diskda qolib ketmasin."""
        with self.lock:
            left = [n for n in os.listdir(c.HLS) if n.endswith(".tmp") and n.split(".")[0] not in self.want] if self.synced else []
        for name in left:
            shutil.rmtree(os.path.join(c.HLS, name), ignore_errors=True)


def masters(folder, src):
    """hevc.m3u8 faqat asl HEVC nusxasi bor videoda bo'ladi."""
    c.write_text(os.path.join(folder, "master.m3u8"), src["master"])
    path = os.path.join(folder, "hevc.m3u8")
    if src.get("hevc"):
        c.write_text(path, src["hevc"])
    elif os.path.exists(path):
        os.remove(path)


def fetch_one(store, vid, stop):
    try:
        src = call("/api/node/source/" + vid)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return
        raise
    folder, tmp = os.path.join(c.HLS, vid), os.path.join(c.HLS, vid + ".tmp")
    if store.have.get(vid, [None])[0] == src["version"]:        # ovoz nomi yoki tartibi o'zgargan yo biror sifat olib tashlangan
        masters(folder, src)
        extra = [d for d in os.listdir(folder) if re.fullmatch(r"[vh]\d+", d) and "\n" + d + "/" not in src["master"] + src.get("hevc", "")]
        if extra:
            for d in extra:
                shutil.rmtree(os.path.join(folder, d), ignore_errors=True)
            c.write_files(folder)
        return store.mark(vid, src["version"], src["rev"])
    if not src["base"]:
        return
    if shutil.disk_usage(c.HLS).free < src["size"] * 1.02 + 1024 ** 3:
        raise c.Broken("Not enough disk space.")

    def progress(p):
        with store.lock:
            store.jobs[vid] = (p, None)
        if vid not in store.want or store.want[vid][0] != src["version"]:
            raise c.Halted("bekor")

    progress(0)
    # Yarim qolgan nusxa davom ettiriladi, lekin versiyasi boshqa bo'lsa, noldan boshlanadi
    stamp = os.path.join(tmp, "from.txt")
    if os.path.isdir(tmp) and (not os.path.exists(stamp) or open(stamp).read() != str(src["version"])):
        shutil.rmtree(tmp)
    os.makedirs(tmp, exist_ok=True)
    c.write_text(stamp, str(src["version"]))
    c.fetch_video(src["base"], tmp, src["rate"], progress, stop)
    masters(tmp, src)
    os.remove(stamp)
    if os.path.isdir(folder):
        os.rename(folder, folder + ".old.tmp")
    os.rename(tmp, folder)
    shutil.rmtree(folder + ".old.tmp", ignore_errors=True)
    store.mark(vid, src["version"], src["rev"])
    print("Copy ready:", vid, flush=True)


class Origin:
    """Node'da yo'q bo'lakni nusxasi bor serverdan olib beradi.

    Tomoshabin nginx'ga murojaat qiladi. nginx avval diskdagi nusxaga, keyin keshga qaraydi,
    ikkalasida ham bo'lmasa, shu yerga (127.0.0.1) so'rov yuboradi va javobni keshlaydi.
    Bir vaqtda yuzta tomoshabin so'rasa ham, nginx bitta so'rov yuboradi (proxy_cache_lock).
    """

    def __init__(self):
        self.lock, self.known, self.idle, self.lag = threading.Lock(), {}, {}, {}

    def judge(self, vid, ver, base, size, took):
        """Manba bo'lakni sekin berdi: keyingilari boshqa serverdan so'raladi."""
        if size < 150000 or size * 8 / max(took, 0.01) > SLUGGISH:
            return
        with self.lock:
            s = self.known.get((vid, ver))
            if s and s["base"] == base:
                self.lag[s["from"]] = time.time()
                self.known.pop((vid, ver))

    def source(self, vid, ver, avoid=None):
        with self.lock:
            s = self.known.get((vid, ver))
        if s and not avoid and s["until"] > time.time():
            return s
        with self.lock:
            skip = {f for f, t in self.lag.items() if f and t > time.time() - 120} | ({avoid} if avoid else set())
        s = call("/api/node/source/%s%s" % (vid, "?not=" + ",".join(sorted(skip)) if skip else ""), timeout=10)
        s["until"] = time.time() + 120                         # manba band bo'lib qolishi mumkin: tez-tez qayta so'raladi
        with self.lock:
            if len(self.known) > 5000:
                self.known.clear()
            self.known[(vid, ver)] = s
        return s

    def connect(self, base, fresh=False):
        u = urlsplit(base)
        with self.lock:
            free = self.idle.get(u.netloc)
            if free and fresh:                                 # bittasi yopilgan bo'lsa, birga turganlari ham yopilgan
                free.clear()
            if free:
                return free.pop(), True
        if u.scheme == "https":
            return http.client.HTTPSConnection(u.netloc, timeout=10, context=ssl.create_default_context()), False
        return http.client.HTTPConnection(u.netloc, timeout=10), False

    def open(self, vid, ver, name):
        """(ulanish, javob) qaytaradi; manba ishlamasa, boshqasini so'raydi."""
        avoid, error, fresh = None, None, False
        for _ in range(4):
            s = self.source(vid, ver, avoid)
            if not s["base"] or s["version"] != ver:
                break
            path = urlsplit(s["base"]).path + "/" + name
            conn, reused = self.connect(s["base"], fresh)
            try:
                conn.request("GET", path, headers={"User-Agent": "tasma-node"})
                r = conn.getresponse()
                if r.status == 200:
                    return s["base"], conn, r
                r.read()
                error = "manba %d qaytardi" % r.status
            except (OSError, http.client.HTTPException) as e:
                error = e
                conn.close()
                if reused:                                     # eski ulanish yopilib qolgan: shu manbaga yangisi bilan
                    fresh = True
                    continue
            conn.close()
            avoid, fresh = s["from"], False
        raise c.Broken("Could not get a piece: %s/%s: %s" % (vid, name, error))

    def give_back(self, base, conn):
        with self.lock:
            free = self.idle.setdefault(urlsplit(base).netloc, [])
            if len(free) < 32:
                free.append(conn)
                return
        conn.close()

    def serve(self):
        origin = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            log_message = lambda *a: None

            def do_GET(self):
                m = re.fullmatch(r"/([a-z0-9]+)/(\d+)/(.+)", self.path)
                if not m or not (m.group(3) in ("master.m3u8", "hevc.m3u8") or c.FILE_RE.fullmatch(m.group(3))):
                    return self.end(404)
                vid, ver, name = m.group(1), int(m.group(2)), m.group(3)
                try:
                    if name in ("master.m3u8", "hevc.m3u8"):                  # ovoz nomlari panelda o'zgarishi mumkin
                        with origin.lock:
                            origin.known.pop((vid, ver), None)
                        text = origin.source(vid, ver).get(name[:-5])
                        return self.end(200, text.encode(), 10) if text else self.end(404)
                    base, conn, r = origin.open(vid, ver, name)
                    # Jonli efir: ro'yxat har bo'lakda yangilanadi, bo'laklarning o'zi ham bir necha daqiqadan keyin keraksiz
                    keep = 30 * 86400 if not origin.source(vid, ver).get("live") else 1 if name.endswith("m3u8") else 60 if name.endswith("jpg") else 600
                    if keep > 600 and shutil.disk_usage(c.DATA).free < TIGHT:
                        keep = 0                                              # disk to'lib qolsa, server butunlay to'xtardi
                except urllib.error.HTTPError as e:
                    return self.end(404 if e.code == 404 else 502)
                except (OSError, ValueError, KeyError, c.Broken) as e:
                    print(e, flush=True)
                    return self.end(502)
                size = int(r.headers.get("Content-Length") or 0)
                self.send_response(200)
                self.send_header("Content-Type", "application/vnd.apple.mpegurl" if name.endswith("m3u8") else
                                 "image/jpeg" if name.endswith("jpg") else "video/mp2t" if name.endswith("ts") else "video/mp4")
                self.send_header("Content-Length", str(size))
                self.send_header("X-Accel-Expires", str(keep))
                self.end_headers()
                sent, begun = 0, time.time()
                try:
                    while True:
                        part = r.read(1 << 17)
                        if not part:
                            break
                        self.wfile.write(part)
                        sent += len(part)
                except (OSError, http.client.HTTPException):
                    pass
                origin.judge(vid, ver, base, sent, time.time() - begun)
                if sent == size:
                    origin.give_back(base, conn)
                else:                                          # chala javob keshga tushmasligi uchun ulanish uziladi
                    conn.close()
                    self.close_connection = True

            def end(self, code, data=b"", keep=0):
                self.send_response(code)
                self.send_header("Content-Type", "application/vnd.apple.mpegurl" if data else "text/plain")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("X-Accel-Expires", str(keep))
                self.end_headers()
                self.wfile.write(data)

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("TASMA_ORIGIN_PORT", 8097))), Handler)
        srv.daemon_threads = True
        srv.serve_forever()


def downloader(store, stop):
    while not stop.is_set():
        vid = store.next()
        if not vid:
            store.sweep()
            stop.wait(2)
            continue
        try:
            fetch_one(store, vid, stop)
            if store.next() == vid:
                stop.wait(5)                                   # manba hozircha yo'q
        except Exception as e:
            if stop.is_set():
                return
            text = str(e) if isinstance(e, c.Broken) else "%s: %s" % (type(e).__name__, e)
            print("Copy failed:", vid, text, flush=True)
            with store.lock:
                if vid in store.want and text != "bekor":
                    store.jobs[vid] = (0, text)
            stop.wait(3)


class Check:
    """Panel buyurgan tekshiruv: panel serveridan bo'laklar olib ko'riladi, natija keyingi muloqotda ketadi."""

    def __init__(self):
        self.last, self.result = None, None

    def start(self, job):
        if self.last != job["id"]:
            self.last = job["id"]
            threading.Thread(target=self.run, args=(job,), daemon=True).start()

    def run(self, job):
        v = None
        try:
            v = probe.measure(job["base"], job["enough"])
        except (OSError, ValueError, KeyError, http.client.HTTPException, c.Broken) as e:
            print("The panel server's speed was not measured:", e, flush=True)
        self.result = {"id": job["id"], "v": v}


class Vault:
    """Panel bazasining zaxirasi: panelda yangisi chiqsa, olinadi. Olinmasa, 10 daqiqadan keyin qayta uriniladi."""

    def __init__(self):
        self.id, self.busy, self.after = vault.note().get("id", ""), False, 0

    def look(self, d):
        if isinstance(d, dict) and d.get("id") and d["id"] != self.id and not self.busy and time.time() > self.after:
            self.busy = True
            threading.Thread(target=self.run, args=(d,), daemon=True).start()

    def run(self, d):
        try:
            req = urllib.request.Request(PANEL + "/api/node/vault", headers={"Authorization": "Bearer " + KEY, "User-Agent": "tasma-node/" + c.app_version()})
            with urllib.request.urlopen(req, timeout=60) as r:
                vault.take(d, r)
            self.id = d["id"]
        except Exception as e:
            print("The panel backup was not received:", e, flush=True)
            self.after = time.time() + 600
        self.busy = False


def syncer(col, store, stop):
    check, safe = Check(), Vault()
    net, load, tx, rx = probe.Network(), stats.Load(), None, None
    pending, minute, sent, refused, panels = [], int(time.time()) // 60, None, 0, None
    asked = {"update": 0, "ssl": time.time()}
    os.makedirs(c.RUN_STATS, exist_ok=True)
    while True:
        until, last = time.time() + EVERY, False
        while not last and not check.result and time.time() < until:      # tekshiruv natijasi kutib o'tirmaydi
            last = stop.wait(min(0.5, max(0.01, until - time.time())))
        now = time.time()
        a, b = net.speed()
        if a is not None:
            tx, rx = a, b
        live = dict(col.live(now), tx=tx or 0, rx=rx or 0)
        col.doubt.tick(now, stats.out_speed(live, tx))
        live.update(col.doubt.report())
        c.write_text(os.path.join(c.RUN_STATS, "live.json"), json.dumps(live))
        os.chmod(os.path.join(c.RUN_STATS, "live.json"), 0o644)
        if last or int(now) // 60 != minute:
            m, hour = col.take(now)
            stats.save_proved(col.doubt, now)
            if m["bytes"] or hour:
                pending.append({"seq": int(now * 1000), "t": now if last else minute * 60, "bytes": m["bytes"],
                                "videos": {v: [h[0], h[2]] for v, h in hour.items() if h[0] or h[2]}})
                del pending[:-1440]                            # panel bir sutka javob bermasa ham yo'qolmaydi
            minute = int(now) // 60
        disk = shutil.disk_usage(c.DATA)
        report = store.report()
        body = {"version": c.app_version(), "domain": DOMAIN, "https": HTTPS, "live": live,
                "disk": {"free": disk.free, "total": disk.total}, "load": load.read(), "stats": pending[:60], "vault": safe.id, "p2p": p2p.report()}
        if check.result:
            body["probed"], check.result = check.result, None
        if report != sent or int(now) % 60 < EVERY:
            body["have"] = report
        try:
            r = call("/api/node/sync", body)
            if "have" in body:
                sent = report
            pending = [p for p in pending if p["seq"] > r["seq"]]
            if isinstance(r.get("want"), dict):
                store.set_want({v: list(w) for v, w in r["want"].items()})
            refused = 0
            if isinstance(r.get("probe"), dict):
                check.start(r["probe"])
            safe.look(r.get("vault"))
            (p2p.wanted_here.set if r.get("p2p") else p2p.wanted_here.clear)()
            if r.get("panels") and r["panels"] != panels:
                panels = r["panels"]
                c.write_text(PANELS, json.dumps(panels))
            if c.version_key(r.get("app")) > c.version_key(c.app_version()) and now - asked["update"] > 1800:
                asked["update"] = now                          # panel yangilangan: node ham yangilanadi
                c.write_text(os.path.join(c.DATA, "update.request"), "yangila\n")
        except urllib.error.HTTPError as e:
            refused += 1
            if refused % 15 == 1:
                print("The panel refused (%s). The server may have been removed from the panel." % e.code, flush=True)
            stop.wait(0 if last else 10 if e.code < 500 else 1)     # 5xx: panel qayta ishga tushyapti yoki ko'chyapti, tez qaytadi
        except (OSError, ValueError, KeyError) as e:
            print("The panel did not respond:", e, flush=True)
        if not HTTPS and DOMAIN and now - asked["ssl"] > 1200:  # DNS keyin to'g'rilangan bo'lishi mumkin
            asked["ssl"] = now
            c.write_text(os.path.join(c.DATA, "domain.request"), "%s\n%s\n" % (DOMAIN, os.environ.get("TASMA_EMAIL", "")))
        if last:
            return


def main():
    os.makedirs(c.HLS, exist_ok=True)
    col, store, stop = stats.Collector(), Store(), threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    threading.Thread(target=downloader, args=(store, stop), daemon=True).start()
    threading.Thread(target=Origin().serve, daemon=True).start()
    threading.Thread(target=p2p.listener, args=(stop, True), daemon=True).start()
    threading.Thread(target=p2p.crew, args=(stop, True), daemon=True).start()
    t = threading.Thread(target=syncer, args=(col, store, stop))
    t.start()
    stats.listen(col, stop, t)


def join(panel, token, domain):
    global PANEL
    PANEL = panel.rstrip("/")
    try:
        r = call("/api/node/join", {"token": token, "domain": domain}, key="-")
    except urllib.error.HTTPError as e:
        sys.exit("The panel refused the connection: %s" % (json.loads(e.read() or b"{}").get("error") or e.code))
    except (OSError, ValueError) as e:
        sys.exit("Could not connect to the panel (%s): %s" % (PANEL, e))
    print("TASMA_NODE_KEY=%s\nTASMA_LINK_SECRET=%s" % (r["key"], r["link_secret"]))


def test():
    import selftest
    sys.exit(selftest.node())


if __name__ == "__main__":
    if sys.argv[1:2] == ["join"]:
        join(*sys.argv[2:5])
    elif sys.argv[1:2] == ["test"]:
        test()
    else:
        main()
