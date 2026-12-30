"""Havola orqali yuklash: faylni server o'zi yuklab oladi. Aloqa uzilsa yoki server qayta yoqilsa, qolgan joyidan davom etadi."""
import base64
import http.client
import ipaddress
import json
import os
import re
import shutil
import socket
import ssl
import threading
import time
from urllib.parse import parse_qs, quote, unquote, urljoin, urlsplit

import common as c

LOCAL = os.environ.get("TASMA_FETCH_LOCAL") == "1" or os.environ.get("TASMA_DEV") == "1"   # ichki tarmoqdagi manzillarga ruxsat
AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Tasma"
TRIES = 8                                                                                # shuncha marta ketma-ket siljimasa, xato


class Refused(Exception):
    """Qayta urinish foydasiz: sababi foydalanuvchiga ko'rsatiladi."""


class Gone(Exception):
    """Video paneldan o'chirilgan."""


# ---- havolalar ------------------------------------------------------------------

def check(url):
    """Havola yaroqsiz bo'lsa, sababini qaytaradi."""
    if re.match(r"magnet:|.*\.torrent$", url, re.I):
        return "Torrent and magnet links are not supported. Use a link to the file itself."
    try:
        u = urlsplit(url)
        ok = u.scheme in ("http", "https") and u.hostname and (u.port or 1) > 0
    except ValueError:
        ok = False
    return None if ok and len(url) <= 4000 else "The link must start with http:// or https://: " + url[:80]


def direct(url):
    """Yandex Disk, Google Drive va Dropbox'ning ulashish havolasidan faylning o'ziga havola."""
    u = urlsplit(url)
    host = u.hostname or ""
    if re.fullmatch(r"(disk(\.360)?\.yandex\.[a-z.]+|yadi\.sk)", host):
        m = re.match(r"(/d/[^/]+)(/.+)$", u.path)                    # ochiq papka ichidagi bitta fayl
        ask = "public_key=" + quote("https://" + host + (m.group(1) if m else u.path), safe="")
        if m:
            ask += "&path=" + quote(unquote(m.group(2)), safe="")
        r, conn, _ = visit("https://cloud-api.yandex.net/v1/disk/public/resources/download?" + ask)
        with conn:
            try:
                d = json.loads(r.read(200000))
            except ValueError:
                d = {}
        if not d.get("href"):
            raise Refused("Yandex Disk did not give this file: check that the link is public (%s)." % d["message"] if d.get("message") else
                          "Yandex Disk did not give this file: check that the link is public.")
        return d["href"]
    if host in ("drive.google.com", "docs.google.com"):
        m = re.search(r"/d/([\w-]{10,})", u.path)
        ident = m.group(1) if m else (parse_qs(u.query).get("id") or [""])[0]
        if not ident:
            raise Refused("The Google Drive link leads to a folder. Share the file itself.")
        return "https://drive.usercontent.google.com/download?id=%s&export=download&confirm=t" % quote(ident)
    if host.endswith("dropbox.com"):
        q = re.sub(r"(^|&)dl=\d", "", u.query)
        return "https://%s%s?%s" % (host, u.path, (q + "&" if q else "") + "dl=1")
    return url


def file_name(header, url):
    """Fayl nomi: avval server aytgani, bo'lmasa havolaning oxiri."""
    m = re.search(r"filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)", header or "")
    name = unquote(m.group(1)) if m else ""
    if not name:
        m = re.search(r'filename\s*=\s*(?:"([^"]*)"|([^;]+))', header or "")
        name = (m.group(1) or m.group(2) or "").strip() if m else ""
        try:
            name = name.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    name = name or unquote(urlsplit(url).path.rstrip("/").split("/")[-1])
    return re.sub(r"[\x00-\x1f/\\]+", " ", name).strip()[:300]


# ---- ulanish ----------------------------------------------------------------------

class Conn(http.client.HTTPConnection):
    """Manzil bir marta aniqlanadi va aynan o'sha IP ga ulaniladi: havola serverning ichki xizmatlariga olib borolmaydi."""

    def __init__(self, scheme, host, port):
        super().__init__(host, port or (443 if scheme == "https" else 80), timeout=60)
        self.tls = scheme == "https"

    def connect(self):
        try:
            found = {a[4][0]: a[0] for a in socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)}
        except (OSError, UnicodeError):
            raise Refused("No such site: " + self.host)
        good = [ip for ip in sorted(found, key=lambda ip: found[ip] != socket.AF_INET) if LOCAL or ipaddress.ip_address(ip.split("%")[0]).is_global]
        if not good:
            raise Refused("The link leads to an internal network, which is not allowed.")
        for i, ip in enumerate(good):
            try:
                self.sock = socket.create_connection((ip, self.port), 20)
                break
            except OSError:
                if i == len(good) - 1:
                    raise
        self.sock.settimeout(60)
        if self.tls:
            try:
                self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=self.host)
            except ssl.SSLCertVerificationError:
                raise Refused("The site’s SSL certificate is not valid: " + self.host)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def visit(url, start=0):
    """GET so'rov, yo'naltirishlar bilan: (javob, ulanish, oxirgi manzil)."""
    jar, first = {}, urlsplit(url).hostname
    for _ in range(10):
        u = urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise Refused("The link redirected to a wrong address.")
        head = {"User-Agent": AGENT, "Accept": "*/*", "Accept-Encoding": "identity"}
        if start:
            head["Range"] = "bytes=%d-" % start
        if u.username and u.hostname == first:
            head["Authorization"] = "Basic " + base64.b64encode(("%s:%s" % (unquote(u.username), unquote(u.password or ""))).encode()).decode()
        if jar.get(u.hostname):
            head["Cookie"] = "; ".join("%s=%s" % x for x in jar[u.hostname].items())
        host = u.hostname if u.hostname.isascii() else u.hostname.encode("idna").decode()
        conn = Conn(u.scheme, host, u.port)
        try:
            conn.request("GET", quote(u.path or "/", safe="/%:=&~+!$,;'@()*[]") + ("?" + quote(u.query, safe="/%:=&~+!$,;'@()*[]?") if u.query else ""), headers=head)
            r = conn.getresponse()
        except BaseException:
            conn.close()
            raise
        for line in r.headers.get_all("Set-Cookie") or []:
            k, eq, v = line.split(";")[0].partition("=")
            if eq:
                jar.setdefault(u.hostname, {})[k.strip()] = v.strip()
        if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
            conn.close()
            url = urljoin(url, r.headers["Location"].encode("latin-1", "replace").decode("utf-8", "replace"))
            continue
        return r, conn, url
    raise Refused("The link redirects endlessly.")


# ---- yuklab olish -------------------------------------------------------------------

def download(con, vid):
    """Bitta videoni oxirigacha yuklaydi. Vaqtinchalik xatolarda kutib, qolgan joyidan davom ettiradi."""
    idle, best = 0, -1
    while True:
        row = con.execute("SELECT * FROM videos WHERE id=? AND status='fetching'", (vid,)).fetchone()
        if not row:
            raise Gone()
        if row["received"] > best:
            idle, best = 0, row["received"]
        try:
            return attempt(con, row)
        except (OSError, http.client.HTTPException) as e:            # aloqa uzildi: ssl va timeout ham shu yerda
            idle += 1
            print("The download was interrupted", vid, repr(e)[:200], flush=True)
            if idle >= TRIES:
                raise Refused("The download from the link failed: the connection keeps dropping.")
        con.execute("UPDATE videos SET eta=NULL, error=? WHERE id=? AND status='fetching'", ("Connection lost, reconnecting", vid))
        time.sleep(min(60, 3 * 2 ** idle))


def attempt(con, row):
    vid, path, have = row["id"], c.source_path(row["id"]), row["received"]
    if not os.path.exists(path):
        open(path, "wb").close()
    have = min(have, os.path.getsize(path))
    r, conn, last = visit(direct(row["url"]), have)
    with conn:
        if r.status in (408, 425, 429) or r.status >= 500:
            raise OSError("HTTP %d" % r.status)
        # Bo'lak aynan so'ralgan joydan boshlansin: boshqa joydan kelgani qo'shilsa, hajmi to'g'ri, ichi buzilgan fayl chiqadi
        part = re.match(r"bytes\s+(\d+)-", r.headers.get("Content-Range") or "", re.I)
        if r.status == 206 and (int(part.group(1)) if part else 0) != have:
            con.execute("UPDATE videos SET received=0, size=0 WHERE id=?", (vid,))
            raise OSError("the site returned a different part")
        if r.status == 416 or (r.status == 206 and row["size"] and not (r.headers.get("Content-Range") or "").endswith("/%d" % row["size"])):
            con.execute("UPDATE videos SET received=0, size=0 WHERE id=?", (vid,))    # fayl o'zgargan: boshidan
            raise OSError("the file has changed")
        if r.status not in (200, 206):
            raise Refused({401: "This link asks for a password.", 403: "The site did not give the file (403): the link may have expired or be private.",
                           404: "There is no file at this link (404).",
                           400: "The site did not accept this link (400): it may be temporary or work only on the device it was made on.",
                           410: "The link has expired or the file was deleted from the site (410)."}.get(r.status, "The site did not give the file: HTTP %d." % r.status))
        if r.status == 200:
            have = 0
        length = int(r.headers.get("Content-Length") or 0)
        size = have + length if length else 0
        kind = (r.headers.get("Content-Type") or "").lower()
        if have == 0:
            head = r.read(65536) if not length or length > 65536 else r.read()
            judge(kind, head, r.headers.get("Content-Disposition"))
            learn_name(con, row, file_name(r.headers.get("Content-Disposition"), last))
        else:
            head = b""
        room = shutil.disk_usage(c.DATA).free - c.pending(con, vid)[0]      # boshqa yuklashlarning qolgan qismi ham sig'ishi kerak
        if size and size - have + c.FREE_RESERVE > room:
            raise Refused("Not enough disk space: the file is %.1f GB, free space is %.1f GB." % (size / 1024 ** 3, max(0, room) / 1024 ** 3))
        began, mark, start = time.time(), 0.0, have
        with open(path, "r+b") as f:
            f.truncate(have)
            f.seek(have)
            part = head or r.read(1 << 18)
            while part:
                f.write(part)
                have += len(part)
                now = time.time()
                if now - mark >= 1:
                    f.flush()
                    speed = (have - start) / max(now - began, 0.5)
                    if not con.execute("UPDATE videos SET received=?, size=?, eta=?, error=NULL WHERE id=? AND status='fetching'",
                                       (have, size, int((size - have) / speed) if size and speed and now - began > 3 else None, vid)).rowcount:
                        raise Gone()
                    if not size and shutil.disk_usage(c.DATA).free < c.FREE_RESERVE:
                        raise Refused("The disk is full.")
                    mark = now
                part = r.read(1 << 18)
        con.execute("UPDATE videos SET received=?, size=? WHERE id=? AND status='fetching'", (have, size, vid))
        if size and have != size:
            raise OSError("incomplete: %d / %d" % (have, size))
    if not have:
        raise Refused("The link returned an empty file.")
    con.execute("UPDATE videos SET status='queued', size=?, received=?, queued=?, eta=NULL, error=NULL WHERE id=? AND status='fetching'",
                (have, have, time.time(), vid))
    print("Downloaded", vid, "%.1f MB" % (have / 1e6), flush=True)


def judge(kind, head, disposition):
    """Video o'rniga sahifa, ro'yxat yoki torrent kelgan bo'lsa, tushunarli xato."""
    start = head[:300].lstrip().lower()
    if start.startswith((b"<!doctype html", b"<html")) or (kind.startswith("text/html") and not disposition):
        raise Refused("The link leads to a web page, not a file. Use a direct link to the video itself.")
    if start.startswith(b"#extm3u"):
        raise Refused("This is an m3u8 playlist, not a video file. Use a link to a file such as MP4 or MKV.")
    if start.startswith((b"d8:announce", b"d13:announce")) or "bittorrent" in kind:
        raise Refused("This is a torrent file, not a video. Use a link to the file itself.")


def learn_name(con, row, name):
    """Haqiqiy fayl nomi endi ma'lum bo'ldi: sarlavha qo'lda o'zgartirilmagan bo'lsa, u ham yangilanadi."""
    if not name or name == row["filename"]:
        return
    now = con.execute("SELECT title FROM videos WHERE id=?", (row["id"],)).fetchone()
    title = c.title_from(name) if now and now["title"] == c.title_from(row["filename"]) else None
    con.execute("UPDATE videos SET filename=?, title=COALESCE(?,title) WHERE id=?", (name, title, row["id"]))
    for r in con.execute("SELECT series_id FROM episodes WHERE video_id=?", (row["id"],)).fetchall():
        c.place(con, r["series_id"], row["id"], name, again=True)


def run(threads=2):
    """Konvertor ichida ishlaydi: bir vaqtda ikkitagacha havola yuklanadi."""
    busy, lock = set(), threading.Lock()

    def loop():
        con = c.db()
        while True:
            with lock:
                row = next((r for r in con.execute("SELECT id FROM videos WHERE status='fetching' ORDER BY created, rowid") if r["id"] not in busy), None)
                if row:
                    busy.add(row["id"])
            if not row:
                time.sleep(2)
                continue
            vid = row["id"]
            try:
                download(con, vid)
            except Gone:
                if not con.execute("SELECT 1 FROM videos WHERE id=?", (vid,)).fetchone() and os.path.exists(c.source_path(vid)):
                    os.remove(c.source_path(vid))
            except Exception as e:                    # bitta havola xatosi qolganlarini to'xtatmasin
                text = str(e) if isinstance(e, Refused) else "The disk is full." if getattr(e, "errno", 0) == 28 else "Unexpected download error: %r" % e
                print("ERROR", vid, text, flush=True)
                con.execute("UPDATE videos SET status='error', error=?, eta=NULL WHERE id=? AND status='fetching'", (text[:500], vid))
            finally:
                with lock:
                    busy.discard(vid)

    for _ in range(threads):
        threading.Thread(target=loop, daemon=True).start()
