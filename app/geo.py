"""Hudud bo'yicha cheklash: tomoshabin qaysi davlatdan ekani IP manzilidan aniqlanadi.

Baza ochiq (PDDL, github.com/sapics/ip-location-db, user-country). Panel serveri uni haftada bir
yangilaydi va ixcham faylga yig'adi. Qidiruv shu serverning o'zida, tomoshabin manzili hech qayerga yuborilmaydi.
"""
import array
import bisect
import hashlib
import ipaddress
import mmap
import os
import re
import struct
import time
import urllib.request

import common as c

SITE = "https://github.com/sapics/ip-location-db/releases/download/"
FILES = ("user-country-ipv4-num.csv", "user-country-ipv6-num.csv")
PATH = os.path.join(c.DATA, "geo.bin")
WEEK = 7 * 86400
HEAD = struct.Struct("=8sII")
NONE = b"--"
MODES = ("off", "only", "except")               # hamma joyda ochiq | faqat shu davlatlarda | shulardan tashqari


# ---- bazani yig'ish -------------------------------------------------------------

def pack(lines, shift, top):
    """CSV (boshi, oxiri, davlat) -> chegaralar va ularning davlatlari. IPv6 dan birinchi 64 bit yetadi."""
    starts, names, following = array.array("I" if not shift else "Q"), bytearray(), 0

    def add(at, name):
        if names[-2:] != name:
            starts.append(at)
            names.extend(name)
    for line in lines:
        a, b, name = line.strip().split(",")
        a, b, name = int(a) >> shift, int(b) >> shift, name.encode()
        if not re.fullmatch(rb"[A-Z]{2}", name) or b > top:
            raise ValueError("the country database is damaged")
        if b < following:
            continue
        a = max(a, following)
        if a > following:
            add(following, NONE)
        add(a, name)
        following = b + 1
    if following <= top:
        add(following, NONE)
    return starts, names


def build(v4, v6, path=PATH):
    (s4, n4), (s6, n6) = pack(v4, 0, 2 ** 32 - 1), pack(v6, 64, 2 ** 64 - 1)
    with open(path + ".new", "wb") as f:
        f.write(HEAD.pack(b"TASMAGEO", len(s4), len(s6)) + s4.tobytes() + s6.tobytes() + n4 + n6)
    os.chmod(path + ".new", 0o640)
    os.replace(path + ".new", path)


def download(name, folder):
    path, h = os.path.join(folder, name + ".tmp"), hashlib.sha256()
    ask = lambda url: urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Tasma"}), timeout=60)
    with ask(SITE + "checksum/" + name + ".sha256") as r:
        want = r.read(200).split()[0].decode()
    with ask(SITE + "latest/" + name) as r, open(path, "wb") as f:
        for part in iter(lambda: r.read(1 << 18), b""):
            h.update(part)
            f.write(part)
    if h.hexdigest() != want:
        raise ValueError(name + ": the checksum does not match")
    return path


def refresh(path=PATH):
    """Yangi bazani yuklab oladi. Xato bo'lsa, avvalgisi joyida qoladi."""
    files, trial = [], path + ".sinov"
    try:
        for name in FILES:
            files.append(download(name, c.DATA))
        with open(files[0]) as v4, open(files[1]) as v6:
            build(v4, v6, trial)
        new = Base(trial)
        if new.find("8.8.8.8") != "US" or len(new.countries()) < 150:
            raise ValueError("the country database is incomplete")
        os.replace(trial, path)
    finally:
        for p in files + [trial, trial + ".new"]:
            if os.path.exists(p):
                os.remove(p)


def updater(stop):
    """Fon ishi: baza yo'q yoki eskirgan bo'lsa yangilanadi, uzilsa bir soatda qayta uriniladi."""
    pause = 3
    while not stop.wait(pause):
        pause = 3600
        try:
            if not os.path.exists(PATH) or os.path.getmtime(PATH) < time.time() - WEEK:
                refresh()
                print("The country database has been updated", flush=True)
        except Exception as e:
            pause = 3600 if os.path.exists(PATH) else 300
            print("The country database did not load:", e, flush=True)


# ---- qidirish ---------------------------------------------------------------------

class Base:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.map = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        magic, a, b = HEAD.unpack_from(self.map)
        if magic != b"TASMAGEO" or len(self.map) != HEAD.size + a * 6 + b * 10:
            raise ValueError("the country database is damaged")
        view, p, q = memoryview(self.map), HEAD.size, HEAD.size + a * 4
        self.v4, self.v6 = view[p:q].cast("I"), view[q:q + b * 8].cast("Q")
        self.names = view[q + b * 8:]
        self.shift = a

    def find(self, ip):
        """Davlat kodi (UZ), topilmasa bo'sh matn."""
        try:
            ip = ipaddress.ip_address(ip)
        except ValueError:
            return ""
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if ip.version == 4:
            i = bisect.bisect_right(self.v4, int(ip)) - 1
        else:
            i = bisect.bisect_right(self.v6, int(ip) >> 64) - 1 + self.shift
        name = bytes(self.names[i * 2:i * 2 + 2])
        return "" if name == NONE else name.decode()

    def countries(self):
        return {bytes(self.names[i:i + 2]) for i in range(0, len(self.names), 2)} - {NONE}


_base = (None, None)


def base():
    """Ochiq turgan baza; fayl yangilansa, o'zi qayta ochiladi. Hali yo'q bo'lsa – None."""
    global _base
    try:
        s = os.stat(PATH)
        key = (s.st_mtime_ns, s.st_ino)
        if _base[0] != key:
            _base = (key, Base(PATH))
        return _base[1]
    except (OSError, ValueError, struct.error):
        return None


def country(ip):
    b = base()
    return b.find(ip) if b else ""


def check(rule, ready=True):
    """Paneldan kelgan qoida. Noto'g'ri bo'lsa, ValueError."""
    if not isinstance(rule, dict) or rule.get("mode") not in MODES:
        raise ValueError("The region settings are wrong.")
    names = rule.get("list") if isinstance(rule.get("list"), list) else []
    names = list(dict.fromkeys(str(x) for x in names))
    if len(names) > 260 or not all(re.fullmatch(r"[A-Z]{2}", x) for x in names):
        raise ValueError("The list of countries is wrong.")
    if rule["mode"] != "off":
        if not names:
            raise ValueError("Choose at least one country.")
        if not ready:
            raise ValueError("The country database has not loaded yet. Try again in a minute or two.")
    return {"mode": rule["mode"], "list": names}


def closed(rule, ip):
    """Shu manzildan ko'rish yopiqmi? Davlati aniqlanmagan tomoshabin "faqat shu davlatlarda" rejimida kira olmaydi."""
    if rule["mode"] == "off" or not base():
        return False
    return (country(ip) in rule["list"]) == (rule["mode"] == "except")
