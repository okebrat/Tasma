"""Jonli statistika: kim nimani ko'ryapti va qancha kanal band.

nginx har bir uzatilgan bo'lak haqida shu xizmatga bitta qisqa xabar yuboradi (UDP,
faqat serverning o'zida). Xotirada yig'iladi: 2 soniyada bir marta live.json,
daqiqada bir marta baza yangilanadi.
"""
import collections
import json
import os
import statistics
import signal
import socket
import threading
import time

import cluster
import common as c
import geo

PORT = 8098
WINDOW = 20       # kanal tezligi shuncha soniya bo'yicha o'rtachalanadi
ACTIVE = 45       # shuncha soniya jim turgan tomoshabin ketgan hisoblanadi
VIEW_AFTER = 20   # shuncha soniya ko'rilsa, bitta ko'rish sanaladi
FORGET = 3 * 3600
PLAN_EVERY = float(os.environ.get("TASMA_PLAN", 10))


class Limit:
    """Serverning haqiqiy chegarasi: sotuvchi va'dasi yoki panelga yozilgan raqam emas, o'lchov.

    Har bir bo'lak tomoshabinga qanday tezlikda ketgani ma'lum. Bitta-ikkitasida sekinlashsa, gap ularning internetida.
    Ko'pchiligida birdan sekinlashsa, server yetishtira olmayapti: shu paytda chiqayotgan jami tezlik uning real chegarasi.
    Chegara abadiy emas: bir muddatdan keyin asta ko'tariladi, server yana qiynalsa, qaytadan o'lchanadi va uzoqroq turadi.
    """
    SPAN = 12            # tomoshabinning tezligi shuncha soniyadagi bo'laklari bo'yicha
    SMALL = 150_000      # bundan kichik bo'lak tezlikni ko'rsatmaydi (bayt)
    ENOUGH = 12e6        # tomoshabinga shuncha bit/s kelayotgan bo'lsa, sekinlashsa ham yetadi
    HOLD, HOLD_MAX = 900, 6 * 3600

    def __init__(self, saved=None):
        self.lock = threading.Lock()
        self.parts, self.best = {}, {}       # tomoshabin -> oxirgi bo'laklari; -> [eng yaxshi tezligi, vaqti]
        self.usual, self.strain, self.mark, self.calm = 0, False, None, None
        saved = saved or {}
        self.value, self.until, self.hits, self.hit = saved.get("limit") or None, saved.get("until") or 0, saved.get("hits") or 0, 0
        self.proved, self.at, self.first, self.steady = saved.get("proved") or 0, None, None, collections.deque(maxlen=15)

    def feed(self, who, size, took, at):
        if size >= self.SMALL:
            with self.lock:
                self.parts.setdefault(who, collections.deque(maxlen=60)).append((at, size * 8, max(took, 0.02)))

    def speeds(self, now):
        with self.lock:
            out = {}
            for who in list(self.parts):
                q = self.parts[who]
                while q and q[0][0] < now - self.SPAN:
                    q.popleft()
                if q:
                    out[who] = sum(x[1] for x in q) / sum(x[2] for x in q)
                else:
                    del self.parts[who]
            return out

    def tick(self, now, bps):
        """bps: serverdan shu paytda chiqayotgan jami tezlik."""
        dt, self.at, self.first = max(0, now - (self.at or now)), now, self.first or now
        fast = self.speeds(now)
        # Oldindan ko'rayotganlarning o'z odatdagi tezligi ma'lum, hukm shularga qarab chiqadi. Ular kam bo'lsa,
        # yangi kelganlar ham qo'shilib, server uchun odatdagi tezlik bilan solishtiriladi
        old = [w for w in fast if w in self.best and now - self.best[w][2] > 60]
        judge = old if len(old) >= 4 else list(fast)
        usual = {w: self.best[w][0] if w in old else max(self.usual, self.best.get(w, (0,))[0]) for w in judge}
        slow, n = sum(1 for w in judge if fast[w] < self.ENOUGH and fast[w] < usual[w] * 0.5), len(judge)
        if n >= 4 and slow >= n * (0.75 if n < 10 else 0.5):
            self.calm = None
            self.mark = self.mark or now
            if not self.strain and now - self.mark >= 3:       # bir lahzalik sakrash emas
                self.strain, self.peak = True, 0
                self.hits = self.hits + 1 if now - self.hit < 86400 else 1
                self.hit = now
        else:
            self.mark = None
            if self.strain and slow <= n * 0.25:
                self.calm = self.calm or now
                if now - self.calm >= 20:
                    self.strain, self.until = False, now + min(self.HOLD_MAX, self.HOLD * 2 ** (self.hits - 1))
            else:
                self.calm = None
        if self.strain:
            if not self.calm:                                  # yengillashgach, tezlik chegaradan emas, tomoshabinlar soniga bog'liq
                self.peak = max(self.peak * 0.995, bps)
            self.value = self.peak or bps
        else:
            self.steady.append(bps)                            # bir lahzalik sakrash emas, yarim daqiqa ushlab turilgani
            self.proved = max(self.proved * 0.5 ** (dt / 86400), min(self.steady) if now - self.first > 30 else 0)
            if self.value and min(self.steady) > self.value:
                self.value = min(self.steady)
            if self.value and now > self.until + self.HOLD:
                self.value = None
        if not self.strain and not self.mark:
            for w, v in fast.items():
                b = self.best.get(w, (0, now, now))
                self.best[w] = (max(v, b[0] * 0.5 ** ((now - b[1]) / 1800)), now, b[2])
            if len(fast) >= 3:
                mid = statistics.median(self.best[w][0] for w in fast)
                self.usual = self.usual * 0.9 + mid * 0.1 if self.usual else mid
        for w in [w for w, b in self.best.items() if b[1] < now - 3600]:
            del self.best[w]

    def report(self, now):
        v = self.value
        if v and not self.strain and now > self.until:         # asta ko'tariladi
            v *= 1 + 3 * (now - self.until) / self.HOLD
        return {"limit": int(v or 0), "strain": self.strain, "proved": int(self.proved)}

    def state(self):
        return {"limit": self.value, "until": self.until, "hits": self.hits, "proved": self.proved}


def out_speed(live, tx):
    """Serverdan chiqayotgan jami tezlik. Tarmoq kartasi boshqa saytlar va nusxalashni ham hisobga oladi."""
    return live["bps"] if cluster.DEV else max(live["bps"], tx or 0)


class Collector:
    def __init__(self):
        self.limit = Limit(saved_limit())
        self.lock = threading.Lock()
        self.seconds = {}      # soniya -> {video: bayt}
        self.people = {}       # (tomoshabin, video) -> [birinchi, oxirgi, sanaldimi]
        self.minute = {"bytes": 0, "peak": 0}
        self.hour = {}         # video yoki "s:serial" -> [bayt, eng ko'p tomoshabin, ko'rishlar]
        self.series = {}       # video -> ["s:serial", ...]

    def feed(self, line, now=None):
        """'vaqt video tomoshabin fayl bayt davomiylik status'"""
        try:
            at, vid, who, name, size, took, status = line.split()
            at, size, took = float(at), int(size), float(took)
        except ValueError:
            return
        if status not in ("200", "204", "206", "304"):
            return
        now = now or time.time()
        kind = who[:1]                      # p: o'z playerimiz, x: boshqa player, 0: panel
        with self.lock:
            if size and name not in ("ping", "bye"):
                self.minute["bytes"] += size
                if kind not in "px":          # paneldagi ko'rishlar va serverlararo nusxa faqat jamiga qo'shiladi
                    vid = ""
                else:
                    for key in (vid, *self.series.get(vid, ())):
                        self._hour(key)[0] += size
                # Sekin yuklangan bo'lak o'z davomiyligiga teng taqsimlanadi
                n = max(1, min(60, int(took + 0.5)))
                for i in range(n):
                    sec = self.seconds.setdefault(int(at) - i, {})
                    sec[vid] = sec.get(vid, 0) + size / n
                if kind == "p" and name.endswith((".ts", ".m4s")):
                    self.limit.feed(who, size, took, at)
            if name == "bye":
                p = self.people.get((who, vid))
                if p:
                    p[1] = 0
            elif (kind == "p" and name == "ping") or (kind == "x" and name.endswith((".ts", ".m4s"))):
                p = self.people.setdefault((who, vid), [now, now, False])
                p[1] = now
                if not p[2] and now - p[0] >= VIEW_AFTER:
                    p[2] = True
                    for key in (vid, *self.series.get(vid, ())):
                        self._hour(key)[2] += 1

    def _hour(self, vid):
        return self.hour.setdefault(vid, [0, 0, 0])

    def live(self, now=None):
        now = now or time.time()
        with self.lock:
            for s in [s for s in self.seconds if s < now - 90]:
                del self.seconds[s]
            speed, total = {}, 0
            for s, part in self.seconds.items():
                if now - WINDOW - 1 <= s < now - 1:
                    for vid, b in part.items():
                        if not vid.startswith("selftest"):    # o'rnatishdagi tekshiruv jamiga kirmaydi
                            total += b * 8 / WINDOW
                        if not vid:
                            continue
                        for key in (vid, *self.series.get(vid, ())):
                            speed[key] = speed.get(key, 0) + b * 8 / WINDOW
            people, everyone = {}, set()
            for (who, vid), p in self.people.items():
                if now - p[1] < ACTIVE:
                    if not vid.startswith("selftest"):
                        everyone.add(who)
                    # Serialda bir qismdan ikkinchisiga o'tgan odam bir marta sanaladi
                    for key in (vid, *self.series.get(vid, ())):
                        people.setdefault(key, set()).add(who)
            watching = {key: len(s) for key, s in people.items()}
        videos = {v: [watching.get(v, 0), int(speed.get(v, 0))] for v in set(speed) | set(watching)}
        return {"at": now, "viewers": len(everyone), "bps": int(total), "videos": videos}

    def peaks(self, live):
        """Eng ko'p tomoshabin soni: node'lar qo'shilgandan keyingi umumiy raqamdan."""
        with self.lock:
            for vid, (n, _) in live["videos"].items():
                if n:
                    h = self._hour(vid)
                    h[1] = max(h[1], n)
            self.minute["peak"] = max(self.minute["peak"], live["viewers"])

    def take(self, now=None):
        """Bazaga yoziladigan qismni olib, hisoblagichlarni nolga tushiradi."""
        now = now or time.time()
        with self.lock:
            minute, self.minute = self.minute, {"bytes": 0, "peak": 0}
            hour, self.hour = self.hour, {}
            for key in [k for k, p in self.people.items() if max(p[0], p[1]) < now - FORGET]:
                del self.people[key]
        return minute, hour


LIMIT_FILE = os.path.join(c.DATA, "limit.json")


def saved_limit():
    """Xizmat qayta ishga tushsa (masalan, yangilanishda), o'lchangan chegara yo'qolmaydi."""
    try:
        with open(LIMIT_FILE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("at", 0) > time.time() - 86400 else None
    except (OSError, ValueError):
        return None


def save_limit(limit, now):
    try:
        c.write_text(LIMIT_FILE, json.dumps(dict(limit.state(), at=now)))
    except OSError as e:
        print("Kanal chegarasi saqlanmadi:", e, flush=True)


def read_series(con):
    out = {}
    for r in con.execute("SELECT series_id, video_id FROM episodes"):
        out.setdefault(r[1], []).append("s:" + r[0])
    return out


def save(con, minute, hour, now):
    con.execute("BEGIN IMMEDIATE")
    con.execute("INSERT INTO stats_total(t,bytes,viewers) VALUES(?,?,?) ON CONFLICT(t) DO UPDATE SET "
                "bytes=bytes+excluded.bytes, viewers=MAX(viewers,excluded.viewers)",
                (int(now) // 60 * 60, minute["bytes"], minute["peak"]))
    known = {r[0] for r in con.execute("SELECT id FROM videos UNION ALL SELECT 's:' || id FROM series")}
    con.executemany("INSERT INTO stats_video(vid,t,bytes,viewers,views) VALUES(?,?,?,?,?) ON CONFLICT(vid,t) DO UPDATE SET "
                    "bytes=bytes+excluded.bytes, viewers=MAX(viewers,excluded.viewers), views=views+excluded.views",
                    [(vid, int(now) // 3600 * 3600, *h) for vid, h in hour.items() if vid in known and any(h)])
    con.execute("DELETE FROM stats_total WHERE t<?", (now - 40 * 86400,))
    con.execute("DELETE FROM stats_video WHERE t<?", (now - 400 * 86400,))
    con.execute("COMMIT")


class Network:
    """Serverning tashqi tarmoq kartasi: jami chiqish va kirish tezligi."""

    def __init__(self):
        self.last = None

    @staticmethod
    def card():
        try:
            with open("/proc/net/route") as f:
                for line in f.readlines()[1:]:
                    p = line.split()
                    if p[1] == "00000000":
                        return p[0]
        except OSError:
            pass
        return None

    def read(self):
        name = self.card()
        try:
            with open("/proc/net/dev") as f:
                for line in f:
                    head, _, rest = line.partition(":")
                    if name and head.strip() == name:
                        v = rest.split()
                        return time.time(), int(v[8]), int(v[0])
        except (OSError, IndexError, ValueError):
            pass
        return None

    def speed(self):
        new, old = self.read(), self.last
        self.last = new or old
        if not new or not old or new[0] <= old[0]:
            return None, None
        dt = new[0] - old[0]
        return max(0, int((new[1] - old[1]) * 8 / dt)), max(0, int((new[2] - old[2]) * 8 / dt))


class Load:
    """Server holati: protsessor necha foiz band, xotiraning qanchasi ishlatilyapti."""

    def __init__(self):
        self.last, self.cpu = self.ticks(), None

    @staticmethod
    def ticks():
        try:
            with open("/proc/stat") as f:
                v = [int(x) for x in f.readline().split()[1:9]]
            return sum(v), v[3] + v[4]                        # jami; bo'sh turgani va diskni kutgani
        except (OSError, IndexError, ValueError):
            return None

    def read(self):
        new, old, out = self.ticks(), self.last, {"cores": os.cpu_count() or 1}
        if new and old and new[0] > old[0]:
            now = 100 * (1 - (new[1] - old[1]) / (new[0] - old[0]))
            self.cpu = now if self.cpu is None else self.cpu * 0.6 + now * 0.4   # tebranish silliqlanadi
            self.last = new
        if self.cpu is not None:
            out["cpu"] = max(0, min(100, round(self.cpu)))
        try:
            with open("/proc/meminfo") as f:
                m = {k: int(v.split()[0]) * 1024 for k, v in (line.split(":", 1) for line in f)}
            out["total"], out["ram"] = m["MemTotal"], m["MemTotal"] - m["MemAvailable"]   # kesh band hisoblanmaydi
        except (OSError, KeyError, IndexError, ValueError):
            pass
        return out


def puller(stop):
    """Panel serverida yo'q, lekin kerak bo'lgan videolarni node'lardan qaytarib oladi."""
    con = c.db()
    while not stop.wait(5):
        try:
            while not stop.is_set() and cluster.pull(con, stop):
                pass
        except Exception as e:
            print("Panel serveriga nusxa olinmadi:", e, flush=True)
            stop.wait(20)


def writer(col, stop):
    con, net, load, out, tx, rx = c.db(), Network(), Load(), None, None, None
    planned = 0
    flushed = int(time.time()) // 60
    os.makedirs(c.RUN_STATS, exist_ok=True)
    col.series, checked = read_series(con), time.time()
    path = os.path.join(c.RUN_STATS, "live.json")
    while True:
        last = stop.wait(2)
        now = time.time()
        if now - checked > 15:
            col.series, checked = read_series(con), now
        a, b = net.speed()
        if a is not None:                     # tebranish silliqlanadi
            tx = a if tx is None else int(tx * 0.6 + a * 0.4)
            rx = b if rx is None else int(rx * 0.6 + b * 0.4)
        out = dict(col.live(now), tx=tx, rx=rx, load=load.read())
        col.limit.tick(now, out_speed(out, a))
        out.update(col.limit.report(now))
        try:
            cluster.merge(out, con.execute("SELECT * FROM nodes").fetchall(), col.series, now)
            if now - planned >= PLAN_EVERY and not last:
                planned = now
                cluster.plan(con, now)
        except Exception as e:
            print("Serverlar rejasi:", repr(e), flush=True)
        col.peaks(out)
        with open(path + ".new", "w") as f:
            json.dump(out, f)
        os.chmod(path + ".new", 0o644)
        os.replace(path + ".new", path)
        if last or int(now) // 60 != flushed:
            minute, hour = col.take(now)
            save_limit(col.limit, now)
            stamp = now if last else flushed * 60
            flushed = int(now) // 60
            try:
                save(con, minute, hour, stamp)
            except Exception as e:            # baza band bo'lsa, bir daqiqalik yozuv yo'qoladi, xizmat to'xtamaydi
                print("Statistika saqlanmadi:", e, flush=True)
                if con.in_transaction:
                    con.execute("ROLLBACK")
        if last:
            return


def listen(col, stop, t):
    """nginx xabarlarini qabul qiladi, xizmat to'xtaguncha."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8 << 20)
    sock.bind(("127.0.0.1", int(os.environ.get("TASMA_STATS_PORT", PORT))))
    sock.settimeout(1)
    while not stop.is_set() and t.is_alive():
        try:
            data = sock.recv(2048)
        except socket.timeout:
            continue
        col.feed(data.partition(b"tasma: ")[2].decode("ascii", "replace"))
    stop.set()
    t.join()


def main():
    c.init()
    col, stop = Collector(), threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    t = threading.Thread(target=writer, args=(col, stop))
    t.start()
    threading.Thread(target=puller, args=(stop,), daemon=True).start()
    threading.Thread(target=geo.updater, args=(stop,), daemon=True).start()
    listen(col, stop, t)


if __name__ == "__main__":
    main()
