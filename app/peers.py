"""P2P: bir filmni ko'rayotganlarni bir-biri bilan tanishtiruvchi alohida dastur (nginx ortida, /play/peers/).

Panelda ham, node'da ham shu fayl ishlaydi: uni p2p.Crew ishga tushiradi va to'xtatadi. Hamma narsa xotirada turadi, tomoshabinlarning
IP manzillari diskka yozilmaydi. Nechta odam sig'ishi oldindan yozilmagan: bitta so'rovga ketayotgan vaqt va bo'sh xotiradan hisoblanadi.
Yuklama oshsa, tomoshabinlar siyrakroq so'raydi, joy tugasa, yangilari videoni odatdagidek serverdan oladi.

    python3 peers.py NECHANCHI JAMI
"""
import asyncio
import collections
import hmac
import itertools
import json
import os
import random
import re
import resource
import signal
import sys
import time

DATA = os.environ.get("TASMA_DATA", "/var/lib/tasma")
RUN = os.environ.get("TASMA_RUN_STATS", "/run/tasma-stats")
FRESH = 60                                         # shuncha soniya so'ramagan tomoshabin ketgan hisoblanadi
GONE = 90                                          # shundan keyin daftardan o'chadi: orqa fondagi sahifaga brauzer kamroq navbat beradi
HOLD = 6                                           # tanishtirilgan odam chaqiruv xatini shuncha soniyada yuborib ulguradi (odatda 1-3 soniya)
SOON = 3                                           # xatini bundan tezroq o'qiydigan odamga yangi chaqiruv ulgurmaydi
OFTEN, RARE = 10, 50                               # tomoshabin necha soniyada bir so'raydi: odam kam bo'lganda va ko'p bo'lganda
HEX, KEY = re.compile(r"[0-9a-f]{16}"), re.compile(r"[0-9a-f]{32}")
LEVEL = re.compile(r"v\d{1,4}|a\d{1,3}")          # tasvir sifatlari va alohida ovoz yo'laklari
TOP = 10 ** 11                                     # bo'lak raqami: filmda 0 dan, efirda vaqtdan olinadi (~10^9)
LIGHT, FULL, BURST = 0.05, 0.25, 0.75              # bitta yadroning qancha qismi: shungacha hamma tez-tez so'rayveradi; shundan ortiq odam olinmaydi (shu so'rovlar uchun nginx yana ikki barobar oladi); qisqa vaqtga ham bundan oshmaydi
EXTRA = 2                                          # bir davrda bitta odamdan o'rtacha nechta so'rov: yangi kelganlar va xat kutayotganlar ko'proq so'raydi
WEIGHT = 2500                                      # bitta tomoshabinning xotiradagi o'rni, bayt (xatlaridan tashqari)
BIG = 300                                          # shuncha odami bor film "katta": joy ozayganda yangi tomoshabinlari boshqa serverga boradi
FEW = 100                                          # shuncha uzatuvchi orasidan eng yaxshisi hammasini ko'rib tanlanadi
LONG = 15                                          # shuncha soniya ketma-ket qiynalgan server yangi tomoshabinlarni boshqasiga beradi; bir lahzalik band bo'lish filmni ikkiga bo'lmaydi
SHELF = 32                                         # qidiruv katagi: shuncha bo'lak


def whole(x, top):
    return max(0, min(top, int(x))) if isinstance(x, (int, float)) and x == x else 0


class Peer:
    __slots__ = ("id", "secret", "team", "cell", "seen", "first", "last", "pace", "free", "links", "mail", "calls")


class Team:
    """Bir filmni bir xil sifatda ko'rayotganlar. Uzata oladiganlari kataklarda: (oxirgi bo'lagi, qachon so'ragani). Ming kishi orasidan keraklisi
    shunda hammasini ko'rib chiqmasdan topiladi."""
    __slots__ = ("room", "level", "size", "givers", "cells", "pace")

    def __init__(self, room, level):
        self.room, self.level, self.size, self.givers, self.cells, self.pace = room, level, 0, 0, {}, 0.0

    def put(self, p):
        p.cell = (p.last // SHELF, int(p.seen) // 2)
        self.cells.setdefault(p.cell, {})[p.id] = p
        self.givers += 1

    def take(self, p):
        if p.cell:
            cell = self.cells[p.cell]
            del cell[p.id]
            if not cell:
                del self.cells[p.cell]
            p.cell = None
            self.givers -= 1


class Book:
    """Tanishtirish daftari."""

    def __init__(self, room=10 ** 9, letters=10 ** 9, cost=0.0002):
        self.peers, self.teams, self.rooms = collections.OrderedDict(), {}, collections.Counter()       # peers: eng oldin so'ragani birinchi
        self.max, self.letters, self.cost = room, letters, cost     # nechta odam va necha bayt xat sig'adi; bitta so'rovga ketadigan protsessor vaqti
        self.bytes, self.linked, self.shared = 0, 0, {}              # shared: {daqiqa: [tomoshabinlardan, serverdan]} bayt
        self.refused, self.again = 0, 60                             # sig'maganlar va ular necha soniyadan keyin qayta so'rashi

    def step(self):
        return max(OFTEN, min(RARE, int(len(self.peers) * EXTRA * self.cost / LIGHT)))

    def empty(self, p):
        for _, text, _ in p.mail or ():
            self.bytes -= len(text)
        p.mail = None

    def leave(self, p):
        """Odam daftardan o'chadi. U yuborgan xatlar egasiga berilmaydi: meet() yuboruvchisi yo'q xatni tashlab yuboradi."""
        del self.peers[p.id]
        self.linked -= p.links > 0
        self.empty(p)
        self.quit(p)

    def quit(self, p):
        t = p.team
        t.take(p)
        t.size -= 1
        self.rooms[t.room] -= 1
        if not t.size:
            del self.teams[t.room, t.level]
        if not self.rooms[t.room]:
            del self.rooms[t.room]

    def tidy(self, now):
        while self.peers:
            p = next(iter(self.peers.values()))
            if p.seen > now - GONE:
                break
            self.leave(p)

    def meet(self, room, d, now):
        """Tomoshabinning navbatdagi so'rovi: xatlarini tashlaydi, o'ziga kelganini oladi va kerakli bo'laklari bor odamlarni biladi.

        id – tasodifiy, har ochilishda yangi; secret – xatlarni faqat egasi olishi uchun. at – kerakli bo'lak raqami, first..last – unda bor bo'laklar,
        free – yana nechta odamga uzata oladi (telefonda 0). None – so'rov yaroqsiz.
        """
        me, secret, level = str(d.get("id")), str(d.get("secret")), str(d.get("level"))
        if not HEX.fullmatch(me) or not KEY.fullmatch(secret) or not LEVEL.fullmatch(level):
            return None
        secret, peers, bye = bytes.fromhex(secret), self.peers, bool(d.get("bye"))
        self.tidy(now)
        p = peers.get(me)
        if p and not hmac.compare_digest(p.secret, secret):
            return None
        got, plain = whole(d.get("peers"), 1 << 30), whole(d.get("servers"), 1 << 30)
        if got or plain:
            m = self.shared.get(int(now // 60))
            if not m:
                m = self.shared[int(now // 60)] = [0, 0]
                for old in [x for x in self.shared if x < now // 60 - 1500]:
                    del self.shared[old]
            m[0] += got
            m[1] += plain
        if bye:
            if p:
                self.leave(p)
            return {"mail": [], "peers": [], "next": self.step(), "wait": 2}
        if not p:
            if len(peers) >= self.max:
                self.refused += 1
                wait = int(self.again * random.uniform(0.7, 1.3))            # hammasi bir vaqtda qaytib kelmasin
                return {"mail": [], "peers": [], "next": wait, "wait": wait}
            p = peers[me] = Peer()
            p.id, p.secret, p.team, p.cell, p.links, p.mail, p.calls, p.seen, p.last = me, secret, None, None, 0, None, None, now, 0
        else:
            peers.move_to_end(me)
            p.team.take(p)
        t = p.team
        if t is None or t.room != room or t.level != level:
            if t:
                self.quit(p)
            t = self.teams.get((room, level))
            if not t:
                t = self.teams[room, level] = Team(room, level)
            t.size += 1
            self.rooms[room] += 1
            p.team, p.last, p.pace = t, 0, None
        links, last = whole(d.get("links"), 20), whole(d.get("last"), TOP)
        if last and p.last and now - p.seen >= 5:      # soniyasiga nechta bo'lak oldinga yuryapti: navbatdagi hisobotigacha qayerda bo'lishi shundan bilinadi
            p.pace = max(0.0, min(1.0, (last - p.last) / (now - p.seen)))
            t.pace = 0.9 * t.pace + 0.1 * p.pace if t.pace else p.pace
        self.linked += (links > 0) - (p.links > 0)
        p.seen, p.first, p.last, p.links = now, whole(d.get("first"), TOP), last, links

        for x in d["send"][:8] if isinstance(d.get("send"), list) else ():
            to, text = (peers.get(str(x[0])), str(x[1])) if isinstance(x, list) and len(x) == 2 else (None, "")
            if to and len(text) <= 12000 and to.team.room == room and to.seen > now - FRESH and len(to.mail or ()) < 20 and self.bytes + len(text) <= self.letters:
                if to.mail is None:
                    to.mail = []
                to.mail.append((me, text, now))
                self.bytes += len(text)
        mail = [m for m in p.mail or () if m[2] > now - FRESH and m[0] in peers]
        self.empty(p)

        # Hisobotdagi bo'sh joylar soni u hali bilmagan chaqiruvlarni hisobga olmaydi: biri shu javobda ketyapti, boshqasining xati hali yo'lda
        known = {str(x) for x in d["known"][:40]} if isinstance(d.get("known"), list) else set()
        asks = {m[0] for m in mail if m[1].startswith('{"o"')}
        way = {x for x, at in (p.calls or {}).items() if at > now - HOLD and x in peers}
        coming, free = len((asks | way) - known), whole(d.get("free"), 8)
        p.free = max(0, free - coming)
        left = {x: p.calls[x] for x in way - asks - known}            # keyingi hisobotida ularni o'zi sanaydi
        p.calls = left or None

        # Avval hozir kerak bo'lgan bo'lagi borlar. Filmning deyarli shu joyidagilar ham bo'ladi: ma'lumot eskirgan, u orada oldinga o'tgan bo'lishi mumkin.
        # Orqaroqdagisi esa bo'laklarni bizdan oladi, shuning uchun o'zi uzatmaydigan telefonga taklif qilinmaydi
        step, out, wait, want, at = self.step(), [], 0, whole(d.get("want"), 4), whole(d.get("at"), TOP)
        if free:                                       # o'ziga kelayotganlar joyini to'ldirsa, baribir hech kimni chaqira olmaydi: birovning joyi bekorga band bo'lmasin
            want = min(want, max(0, free - coming))
        if want and t.givers:
            out = self.find(t, me, at, at - (2 if free else 1), known, want, now, step)
            # Joyi band qilinadi: aks holda bir odamni yuzlab kishi birdan chaqirardi, u esa sakkiztasiga javob bera oladi.
            # Kim uchun bandligi ham yoziladi: uning navbatdagi hisoboti xat yetib bormasdan kelsa, joy yana bo'sh ko'rinib qolmasin
            for o in out:
                if o.calls is None:
                    o.calls = {}
                if o.calls.pop(me, None) is None:
                    o.free -= 1
                o.calls[me] = now
                if o.free <= 0:
                    o.team.take(o)
            p.free = max(0, p.free - len(out))         # o'zi chaqirganlari ham joy oladi
            wait = max((x if x >= SOON else step for x in (o.seen + step - now for o in out)), default=0) + 2      # shungacha ular xatni o'qib, javob yozib bo'ladi
        if p.free and p.last:
            t.put(p)
        return {"mail": [[m[0], m[1]] for m in mail], "peers": [o.id for o in out], "next": step, "wait": round(max(2, min(step + 2, wait)))}

    def find(self, t, me, at, near, known, want, now, step):
        """Kerakli bo'lagi bor odamlar. Tartibi: xatini tezroq oladigani birinchi. Hozir o'qiyotgani esa oxirida: chaqiruv unga ulgurmaydi va butun bir davr kutib qoladi."""
        alive, busy, top, pace, below = now - max(FRESH / 2, step + 15), now - step + SOON, at + 3, t.pace, near - 1

        def fits(o):                                   # hisoboti eskirgan: efirda 50 soniyada o'n bo'lakcha oldinga ketadi
            return o.first <= top and o.last + (pace if o.pace is None else o.pace) * (now - o.seen) > below and o.seen > alive and o.id != me and o.id not in known
        if t.givers <= FEW:                            # hammasi ko'riladi
            found = [(o.last < at, o.seen < busy, o.seen, o.id, o) for x in t.cells.values() for o in x.values() if fits(o)]
            return [x[4] for x in sorted(found)[:want]]
        found, here = [], at // SHELF                  # ko'p odam orasidan: shu joydagilardan xatini eng tez oladiganlari
        soon, late = range(int(busy) // 2 + 1, int(now) // 2 + 1), range(int(alive) // 2, int(busy) // 2 + 1)
        for times, shelves in (soon, (here, here - 1)), (soon, range(here + 1, here + 9)), (late, (here, here - 1)):
            tries = 20                                 # har katakdan sakkiztadan, ko'pi bilan yigirmata katak: qolganlari ham xuddi shunday
            for x in times:
                for k in shelves:
                    cell = t.cells.get((k, x))
                    if not cell:
                        continue
                    for o in itertools.islice(cell.values(), 8):
                        if fits(o):
                            found.append(o)
                            if len(found) == want:
                                return found
                    tries -= 1
                if tries <= 0:
                    break
        return found


# ---- dastur: nginx bilan unix soket orqali gaplashadi ------------------------------------

def free_memory():
    """Yana olsa bo'ladigan xotira va o'zi egallab turgani, bayt."""
    try:
        with open("/proc/meminfo") as f:
            can = int(re.search(r"MemAvailable:\s+(\d+)", f.read()).group(1)) * 1024
        with open("/proc/self/statm") as f:
            return can + int(f.read().split()[1]) * 4096
    except (OSError, AttributeError):
        return 1 << 30


def trial():
    """Bitta so'rov shu serverda qancha vaqt oladi: ishga tushganda o'zida sinab ko'radi, keyin haqiqiy so'rovlardan o'lchanadi."""
    book, t = Book(), time.process_time()
    for i in range(1500):
        k = i % 500
        d = {"id": "%016x" % k, "secret": "%032x" % k, "level": "v720", "at": k + 1, "first": k // 2, "last": k, "free": 4, "want": 2, "known": ["%016x" % (k + 1)] * 6}
        json.dumps(book.meet("trial", json.loads(json.dumps(d)), 1e9 + i / 10))
    return (time.process_time() - t) / 1500 * 3.5                 # qolgan qismi: soketni ochish, o'qish va yozish


class Server:
    def __init__(self, k, total):
        self.name, self.total = str(k or ""), total               # birinchisining nomi raqamsiz: avval ochilgan sahifalar shu manzilga yozadi
        self.key = (os.environ.get("TASMA_SECRET_KEY") or os.environ.get("TASMA_LINK_SECRET") or "dev-secret").encode()
        self.book, self.off, self.asked, self.held, self.hard = Book(cost=trial()), 0, 0, False, 0      # hard: necha soniyadan beri qiynalyapti
        self.past = os.path.join(DATA, "p2p%s.json" % self.name)
        try:
            with open(self.past) as f:
                self.book.shared = {int(m): [int(v[0]), int(v[1])] for m, v in json.load(f).items()}
        except (OSError, ValueError, TypeError, IndexError, AttributeError):
            pass
        self.clock, self.minute = (time.time(), time.process_time(), 0, 0), 0
        self.second = self.clock[:2]
        self.room()

    def room(self):
        """Nechta odam sig'adi: protsessor va xotiraning shu dasturga tegishli qismidan. Server qiynalayotgan bo'lsa, yangilari olinmaydi."""
        memory = free_memory() * 0.2 / self.total
        most = int(min(memory * 0.7 / WEIGHT, (FULL if (os.cpu_count() or 1) > 1 else FULL / 2) * RARE / EXTRA / self.book.cost))
        self.book.letters = int(memory * 0.3)
        self.book.max = min(most, len(self.book.peers)) if self.held else most
        return most

    def mac(self, room, exp):                                     # common.page_token("p", ...) bilan bir xil, node'da esa o'z kaliti bilan
        return hmac.new(self.key, ("p:%s:%d" % (room, exp)).encode(), "sha256").hexdigest()[:40]

    def allowed(self, room, token):
        m = re.fullmatch(r"(\d{1,12})\.([0-9a-f]{40})", token)
        return bool(m) and int(m.group(1)) > time.time() and hmac.compare_digest(m.group(2), self.mac(room, int(m.group(1))))

    def reply(self, path, body):
        """(holat, javob)"""
        m = re.fullmatch(r"/play/peers/(?:\d/)?([a-z0-9]{1,40}\.[A-Za-z0-9-]{1,60})\?t=([0-9a-f.]{1,60})", path)
        if self.off or not m or not self.allowed(*m.groups()):
            return 403, b"{}"
        try:
            d = json.loads(body)
        except (ValueError, RecursionError):
            d = None
        self.asked += 1
        found = self.book.meet(m.group(1), d, time.time()) if isinstance(d, dict) else None
        return (200, json.dumps(found, separators=(",", ":")).encode()) if found else (400, b"{}")

    def tick(self, late=0.0):
        """Soniyada bir marta: eskilarini o'chiradi, yuklamani o'lchaydi va holatini yozib qo'yadi. late – shu chaqiruv necha soniya kechikdi."""
        now, b = time.time(), self.book
        b.tidy(now)
        (was, cpu), self.second = self.second, (now, time.process_time())
        # Birdan ko'p odam kirdi yoki server band: bor tomoshabinlar kutib qolmasin, yangilari bir daqiqacha keyin qayta so'raydi
        self.held = late > 0.5 or self.second[1] - cpu > BURST * max(0.5, now - was)
        self.hard = min(2 * LONG, self.hard + 1) if self.held else max(0, self.hard - 1)
        t, cpu, asked, refused = self.clock
        if now - t >= 10:
            used, n = time.process_time() - cpu, self.asked - asked
            if n >= 500:
                b.cost = 0.7 * b.cost + 0.3 * used / n
            # Sig'maganlar ham dasturni band qilmasin: ular qancha ko'p bo'lsa, shuncha kechroq qayta so'raydi
            b.again = max(60, min(1800, b.again * max(0.5, min(2, (b.refused - refused) / (now - t) / 50))))
            self.clock = (now, time.process_time(), self.asked, b.refused)
        most = self.room()
        m, sums = int(now // 60), lambda span: [sum(v[i] for x, v in b.shared.items() if x > now // 60 - span) for i in (0, 1)]
        big = [r for r, n in b.rooms.most_common(200) if n >= BIG]
        save(os.path.join(RUN, "peers%s.json" % self.name), {"at": now, "n": len(b.peers), "max": most, "held": self.held, "long": self.hard >= LONG, "linked": b.linked, "big": big, "ten": sums(10), "day": sums(1440)})
        if m != self.minute:
            self.minute = m
            save(self.past, b.shared)


def save(path, d):
    try:
        with open(path + ".new", "w") as f:
            json.dump(d, f)
        os.chmod(path + ".new", 0o644)
        os.replace(path + ".new", path)
    except OSError as e:                                          # disk to'lgan: tanishtirish to'xtamaydi
        print("P2P state was not saved:", e, flush=True)


class Talk(asyncio.Protocol):
    """nginx bilan ulanish: u so'rovni to'liq yig'ib, keyin uzatadi. Ulanish yopilmaydi, undan navbatdagi tomoshabinning so'rovi ham keladi."""
    WORDS = {200: b"OK", 400: b"Bad Request", 403: b"Forbidden", 413: b"Payload Too Large"}

    def __init__(self, server):
        self.server, self.data = server, b""

    def connection_made(self, line):
        self.line = line

    def data_received(self, more):
        self.data += more
        while self.data:
            head, sep, body = self.data.partition(b"\r\n\r\n")
            size = re.search(rb"(?i)\r\ncontent-length: *(\d{1,9})", head) if sep else None
            size = int(size.group(1)) if size else 0
            if size > 120000 or len(head) > 32768:
                self.end(413, b"{}")
                return self.line.close()
            if not sep or len(body) < size:
                return
            self.data = body[size:]
            try:
                self.end(*self.server.reply(head.split(b" ", 2)[1].decode("ascii"), body[:size]))
            except (IndexError, ValueError):
                self.end(400, b"{}")
                return self.line.close()

    def end(self, code, text):
        self.line.write(b"HTTP/1.1 %d %s\r\nContent-Type: application/json\r\nAccess-Control-Allow-Origin: *\r\nCache-Control: no-store\r\nContent-Length: %d\r\n\r\n%s"
                        % (code, self.WORDS[code], len(text), text))


async def serve(k, total):
    parent, loop, server, done = os.getppid(), asyncio.get_running_loop(), Server(k, total), asyncio.Event()
    path = os.path.join(RUN, "peers%s.sock" % server.name)

    def off():                                                    # panelda o'chirildi: ochiq sahifalar buni bilib olguncha yana ikki daqiqa javob beradi
        server.off = server.off or time.time()
        try:
            os.remove(os.path.join(RUN, "peers%s.json" % server.name))      # eski holat qolib ketsa, qayta yoqilganda tomoshabinlar boshqa joyga ketardi
        except OSError:
            pass
    loop.add_signal_handler(signal.SIGTERM, done.set)
    loop.add_signal_handler(signal.SIGINT, done.set)
    loop.add_signal_handler(signal.SIGUSR1, off)
    await loop.create_unix_server(lambda: Talk(server), path + ".new", backlog=4096)
    os.chmod(path + ".new", 0o660)
    os.replace(path + ".new", path)
    at = loop.time()
    while not done.is_set() and os.getppid() == parent and not (server.off and time.time() - server.off > 120):
        if not server.off:
            server.tick(max(0.0, loop.time() - at))
        at = loop.time() + 1
        try:
            await asyncio.wait_for(done.wait(), 1)
        except asyncio.TimeoutError:
            pass
    save(server.past, server.book.shared)


if __name__ == "__main__":
    most = resource.getrlimit(resource.RLIMIT_NOFILE)[1]          # odatda 1024 ta ulanish: birdan ko'p odam kirsa, yetmay qoladi
    resource.setrlimit(resource.RLIMIT_NOFILE, (65536 if most == resource.RLIM_INFINITY else min(65536, most), most))
    os.nice(5)                                                    # panel va video uzatish undan oldin turadi
    asyncio.run(serve(int(sys.argv[1]), int(sys.argv[2])))
