"""Qidiruv tizimlari: haqiqiy robotni tanish, video turgan sahifalar ro'yxati, sayt xaritasi va sahifaga qo'yiladigan belgi.

Yoqilmagan bo'lsa (search.on), hech narsa o'zgarmaydi: player robotlarga ham, begona saytlarga ham yopiq.
"""
import ipaddress
import json
import os
import re
import socket
import threading
import time
from html import escape
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import common as c

# Robot nomi (User-Agent) -> uning manzillari shu domenlarda bo'ladi. googleusercontent.com ataylab yo'q: u ijaraga olingan
# Google Cloud serverlarining ham nomi, ya'ni har kim o'zini robot qilib ko'rsata olardi
ROBOTS = ((re.compile(r"google", re.I), (".googlebot.com", ".google.com")),
          (re.compile(r"yandex", re.I), (".yandex.ru", ".yandex.net", ".yandex.com")),
          (re.compile(r"bingbot|bingpreview|msnbot", re.I), (".search.msn.com",)))
YANDEX = ("ya.ru", "yastatic.net", "yandex.ru", "yandex.com", "yandex.by", "yandex.kz", "yandex.uz")      # natijalar sahifasi va undagi oraliq ramka
DAY = 86400
PART = 2000                                       # bitta xaritadagi videolar soni: tavsifi eng uzun va eng ko'p joy oladigan belgilardan bo'lsa ham 50 MB dan oshmaydi
NOISE = re.compile(r"utm_\w+|yclid|ysclid|gclid|fbclid|_openstat|from|ref", re.I)
seen, noted, busy = {}, {}, threading.Lock()


# ---- robotni tanish ------------------------------------------------------------

def names_of(ip):
    return socket.gethostbyaddr(ip)[0].lower().rstrip(".")


def addresses_of(name):
    return {ipaddress.ip_address(x[4][0].split("%")[0]) for x in socket.getaddrinfo(name, None, type=socket.SOCK_STREAM)}


def robot(ip, agent):
    """Haqiqiy qidiruv robotimi? Nomini har kim yozib olishi mumkin, shuning uchun manzilning DNS nomi ikki tomondan tekshiriladi."""
    want = next((d for name, d in ROBOTS if name.search(agent or "")), None)
    if not want:
        return False
    key, now = (ip, want), time.time()
    if key in seen and seen[key][0] > now:
        return seen[key][1]
    # DNS so'rovi bir vaqtda bitta, qolganlar navbat kutmaydi. Shuning uchun haqiqiy robot ham birinchi marta aynan shu paytda kelsa, oddiy tomoshabin
    # hisoblanadi va keyingi kelishida taniladi. Bu ataylab: javob sekin kelsa, kutib turganlar panelning hamma oqimini egallab olardi va soxta
    # nomli bir nechta so'rov bilan player hammaga to'xtatib qo'yilardi. Adashish esa faqat bir tomonga: begona odamga ruxsat ortiqcha berilmaydi
    if not busy.acquire(blocking=False):
        return False
    try:
        try:
            name = names_of(ip)
            good = name.endswith(want) and ipaddress.ip_address(ip) in addresses_of(name)
        except (OSError, ValueError, UnicodeError):
            good = False
        if len(seen) > 5000:
            seen.clear()
        seen[key] = (now + (DAY if good else 600), good)
        return good
    finally:
        busy.release()


def yandex(host):
    return any(host == d or host.endswith("." + d) for d in YANDEX)


# ---- video qaysi sahifada turibdi ----------------------------------------------

def clean(url):
    """Sahifa manzili reklama belgilarisiz. Bosh sahifa yoki faqat domen kelgan bo'lsa, bo'sh matn: u videoning o'z sahifasi emas."""
    try:
        u = urlsplit(url or "")
        host = (u.hostname or "") + (":%d" % u.port if u.port else "")
    except ValueError:
        return ""
    query = urlencode([(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if not NOISE.fullmatch(k)])
    if u.scheme not in ("http", "https") or not host or u.path in ("", "/") and not query or len(url) > 1000:
        return ""
    return urlunsplit((u.scheme, host, u.path or "/", query, ""))


def note(con, kind, ident, url, site, viewer=""):
    """Player shu sahifada ochildi. Bazaga tomoshabin haqida hech narsa yozilmaydi, faqat sahifaning manzili.
    Bitta tomoshabin sahifaga yarim soatda bir marta hisoblanadi: ko'p odam ochgan haqiqiy sahifani bitta qurilmadan
    qayta-qayta yuborilgan soxta manzil ortda qoldira olmaydi. Tomoshabin belgisi faqat xotirada turadi."""
    page, now = clean(url), time.time()
    if not page or noted.get((kind, ident, page, viewer), 0) > now - 1800:      # har ko'rishda bazaga yozilmaydi
        return
    if len(noted) > 20000:
        noted.clear()
    noted[kind, ident, page, viewer] = now
    con.execute("INSERT INTO pages(kind,ident,url,site,hits,seen) VALUES(?,?,?,?,1,?) "
                "ON CONFLICT(kind,ident,url) DO UPDATE SET hits=hits+1, seen=excluded.seen, site=excluded.site", (kind, ident, page, site, now))
    con.execute("DELETE FROM pages WHERE kind=? AND ident=? AND url NOT IN "
                "(SELECT url FROM pages WHERE kind=? AND ident=? ORDER BY hits DESC, seen DESC LIMIT 10) "
                "AND url NOT IN (SELECT url FROM page_pins WHERE kind=? AND ident=?)", (kind, ident, kind, ident, kind, ident))


def pin(con, kind, ident, url, site):
    """Administrator tasdiqlagan sahifa: tashriflar uni almashtira olmaydi. Bo'sh manzil tasdiqni olib tashlaydi."""
    if not url:
        con.execute("DELETE FROM page_pins WHERE kind=? AND ident=?", (kind, ident))
        return
    con.execute("INSERT OR REPLACE INTO page_pins(kind, ident, url, site) VALUES(?,?,?,?)", (kind, ident, url, site))
    con.execute("INSERT OR IGNORE INTO pages(kind,ident,url,site,hits,seen) VALUES(?,?,?,?,0,?)", (kind, ident, url, site, time.time()))   # sayt xaritasida ko'rinsin


def pinned(con, kind, ident):
    r = con.execute("SELECT url FROM page_pins WHERE kind=? AND ident=?", (kind, ident)).fetchone()
    return r["url"] if r else ""


def page_of(con, kind, ident, site=None):
    """Shu videoning sahifasi: administrator tasdiqlagani, u bo'lmasa, eng ko'p tomoshabin ochgani."""
    r = con.execute("SELECT url FROM page_pins WHERE kind=? AND ident=? AND (? IS NULL OR site=?)", (kind, ident, site, site)).fetchone()
    if r:
        return r["url"]
    r = con.execute("SELECT url FROM pages WHERE kind=? AND ident=? AND (? IS NULL OR site=?) ORDER BY hits DESC, seen DESC LIMIT 1", (kind, ident, site, site)).fetchone()
    return r["url"] if r else ""


# ---- video haqida qidiruvga aytiladigan narsalar -------------------------------

def span(seconds):
    s = max(1, int(round(seconds or 0)))
    return "PT" + ("%dH" % (s // 3600) if s >= 3600 else "") + ("%dM" % (s // 60 % 60) if s >= 60 else "") + "%dS" % (s % 60)


def stamp(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(t))


def rule_of(rows, common):
    """Hamma qismining cheklovi bir xil bo'lsa, o'sha. Har xil bo'lsa, qidiruvga aytilmaydi: serialning bir qismi baribir ochiladi."""
    rules = [json.loads(r["geo"]) if r["geo"] else common for r in rows]
    return rules[0] if rules and all(r == rules[0] for r in rules) else {"mode": "off", "list": []}


def picture_size(path):
    """JPEG fayldan (eni, bo'yi). O'qib bo'lmasa, None."""
    try:
        with open(path, "rb") as f:
            if f.read(2) != b"\xff\xd8":
                return None
            while True:
                head = f.read(4)
                if len(head) < 4 or head[0] != 0xff:
                    return None
                if 0xc0 <= head[1] <= 0xcf and head[1] not in (0xc4, 0xc8, 0xcc):
                    body = f.read(5)
                    return (body[3] << 8) + body[4], (body[1] << 8) + body[2]
                f.seek((head[2] << 8) + head[3] - 2, 1)
    except (OSError, IndexError):
        return None


def picture(rows, ident, cover):
    """Video yoki serial rasmining fayli (send_poster ham shuni uzatadi)."""
    if cover:
        return os.path.join(c.HLS, ident, "cover.jpg")
    return os.path.join(c.HLS, rows[0]["id"], "cover.jpg" if rows[0]["cover"] else "poster.jpg")


def about(con, kind, ident, base):
    """Video yoki serial: {name, about, date, seconds, player, picture, geo, wide, high}. Hali ochilmaydigan bo'lsa, None."""
    common = c.get_settings(con)["geo"]
    if kind == "v":
        top = con.execute("SELECT * FROM videos WHERE id=? AND version>0 AND replaces=''", (ident,)).fetchone()
        rows = [top] if top else []
    else:
        top = con.execute("SELECT * FROM series WHERE id=?", (ident,)).fetchone()
        rows = con.execute("SELECT v.* FROM episodes e JOIN videos v ON v.id=e.video_id WHERE e.series_id=? AND v.version>0 ORDER BY e.season, e.episode", (ident,)).fetchall() if top else []
    if not rows:
        return None
    first, size = rows[0], picture_size(picture(rows, ident, top["cover"])) or (1280, 720)
    return {"name": top["title"], "about": top["about"] or top["title"], "date": top["created"], "seconds": first["duration"] or 0, "geo": rule_of(rows, common),
            "player": "%s/%s/%s" % (base, kind, ident), "picture": "%s/%s/%s.jpg" % (base, kind, ident), "wide": size[0], "high": size[1]}


def markup(d, page, family):
    """Player kodi bilan birga saytga qo'yiladigan belgi (schema.org, microdata: Google ham, Yandex ham o'qiydi)."""
    def meta(name, value):
        return '<meta itemprop="%s" content="%s">' % (name, escape(str(value)))

    def link(name, url):
        return '<link itemprop="%s" href="%s">' % (name, escape(url))
    out = [link("url", page or "#"), meta("name", d["name"]), meta("description", d["about"]), meta("uploadDate", stamp(d["date"])), meta("duration", span(d["seconds"])),
           meta("isFamilyFriendly", "true" if family else "false"), link("embedUrl", d["player"]), link("thumbnailUrl", d["picture"]),
           '<span itemprop="thumbnail" itemscope itemtype="https://schema.org/ImageObject">' + link("contentUrl", d["picture"]) + meta("width", d["wide"]) + meta("height", d["high"]) + "</span>"]
    lands = d["geo"]["list"]
    if d["geo"]["mode"] == "only":
        out += [meta("regionsAllowed", " ".join(lands)), meta("allowCountries", " ".join(lands))]
    elif d["geo"]["mode"] == "except":
        out += [meta("ineligibleRegion", " ".join(lands)), meta("disallowCountries", " ".join(lands))]
    return "\n".join(out)


def short(name):
    """Domenning raqami (FNV-1a). page.js o'z playerini shu bilan taniydi: panel manzili ochiq yozilmaydi."""
    h = 2166136261
    for x in name.encode():
        h = (h ^ x) * 16777619 & 0xffffffff
    return h


def counts(con):
    """{sayt: nechta sahifasi topilgan}"""
    return {r["site"]: r["n"] for r in con.execute("SELECT site, COUNT(DISTINCT url) n FROM (SELECT site, url, kind, ident, MAX(hits) FROM pages GROUP BY kind, ident, site) GROUP BY site")}


def parts(con, site):
    """Ro'yxat nechta xaritaga bo'linadi. Google bitta xaritada 50 000 manzil va 50 MB gacha oladi, uzun tavsiflar bilan 50 MB ga tezroq yetiladi."""
    n = con.execute("SELECT COUNT(*) FROM (SELECT 1 FROM pages WHERE site=? GROUP BY kind, ident)", (site,)).fetchone()[0]
    return max(1, -(-n // PART))


def index(site, base, n):
    """Xaritalar ro'yxati: robots.txt dagi manzil o'zgarmaydi, qolganini Google shundan topadi."""
    yield '<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for k in range(1, n + 1):
        yield "<sitemap><loc>%s/sitemap/%s/%d.xml</loc></sitemap>\n" % (escape(base), escape(site), k)
    yield "</sitemapindex>\n"


def sitemap(con, site, base, family, part=1):
    """Google uchun videolar ro'yxati: har bir video eng ko'p ochilgan sahifasi bilan."""
    pages = {}
    # birinchi ko'ringan tartibda: yangi video oxiriga qo'shiladi, oldingilari bir xaritadan boshqasiga ko'chib yurmaydi
    for r in con.execute("SELECT kind, ident FROM pages WHERE site=? GROUP BY kind, ident ORDER BY MIN(rowid) LIMIT ? OFFSET ?", (site, PART, (part - 1) * PART)).fetchall():
        d, page = about(con, r["kind"], r["ident"], base), page_of(con, r["kind"], r["ident"], site)
        if d:
            pages.setdefault(page, []).append(d)
    x = lambda s: escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(s)), quote=False)      # matn ichida qo'shtirnoq oddiy belgi, &quot; esa olti barobar joy oladi
    yield '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">\n'
    for page, found in sorted(pages.items()):
        yield "<url><loc>%s</loc>\n" % x(page)
        for d in found:
            yield ("<video:video><video:thumbnail_loc>%s</video:thumbnail_loc><video:title>%s</video:title><video:description>%s</video:description>"
                   "<video:player_loc>%s</video:player_loc>" % (x(d["picture"]), x(d["name"]), x(d["about"][:2048]), x(d["player"])))
            if 1 <= d["seconds"] <= 28800:
                yield "<video:duration>%d</video:duration>" % d["seconds"]
            yield "<video:publication_date>%s</video:publication_date><video:family_friendly>%s</video:family_friendly>" % (stamp(d["date"]), "yes" if family else "no")
            if d["geo"]["mode"] != "off":
                yield '<video:restriction relationship="%s">%s</video:restriction>' % ("allow" if d["geo"]["mode"] == "only" else "deny", " ".join(d["geo"]["list"]))
            yield "</video:video>\n"
        yield "</url>\n"
    yield "</urlset>\n"
