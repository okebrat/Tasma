"""Umumiy qism: baza, sozlamalar, imzolangan havolalar."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time

DATA = os.environ.get("TASMA_DATA", "/var/lib/tasma")
UPLOADS = os.path.join(DATA, "uploads")
HLS = os.path.join(DATA, "hls")
IMPORT = os.path.join(DATA, "import")
DB_PATH = os.path.join(DATA, "tasma.db")
RUN = os.environ.get("TASMA_RUN", "/run/tasma")                    # root yozadi: domen va yangilash holati
RUN_STATS = os.environ.get("TASMA_RUN_STATS", "/run/tasma-stats")  # statistika xizmati yozadi
SECRET_KEY = os.environ.get("TASMA_SECRET_KEY", "dev-secret")
LINK_SECRET = os.environ.get("TASMA_LINK_SECRET", "devlink")

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, filename TEXT NOT NULL,
  size INTEGER NOT NULL DEFAULT 0, received INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0, eta INTEGER,
  error TEXT, duration REAL, width INTEGER, height INTEGER,
  levels TEXT NOT NULL DEFAULT '[]', audio TEXT NOT NULL DEFAULT '[]',
  hls_size INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL, queued REAL);
CREATE TABLE IF NOT EXISTS series(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS episodes(
  series_id TEXT NOT NULL REFERENCES series(id) ON DELETE CASCADE,
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  season INTEGER NOT NULL, episode INTEGER NOT NULL, title TEXT NOT NULL DEFAULT '',
  PRIMARY KEY(series_id, video_id));
CREATE TABLE IF NOT EXISTS domains(domain TEXT PRIMARY KEY, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS login_fails(ip TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS stats_total(
  t INTEGER PRIMARY KEY, bytes INTEGER NOT NULL, viewers INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS stats_video(
  vid TEXT NOT NULL, t INTEGER NOT NULL, bytes INTEGER NOT NULL,
  viewers INTEGER NOT NULL, views INTEGER NOT NULL, PRIMARY KEY(vid, t)) WITHOUT ROWID;
"""

DEFAULTS = {
    "qualities": [1080, 720, 480, 360],  # asl sifatdan pastdagi sifatlar
    "preset": "veryfast",
    "default_lang": "",                  # bo'sh = fayldagi tartib bo'yicha
    "link_hours": 6,
    "keep_source": True,
    "channel_mbps": 0,                   # server kanali kengligi, 0 = noma'lum
    "update_check": None,
    "password": "",
}


def db():
    con = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA synchronous=NORMAL")
    return con


def init():
    for d in (UPLOADS, HLS, IMPORT):
        os.makedirs(d, exist_ok=True)
    con = db()
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    con.close()


def get_settings(con):
    out = dict(DEFAULTS)
    for r in con.execute("SELECT key,value FROM settings"):
        if r["key"] in out:
            out[r["key"]] = json.loads(r["value"])
    return out


def set_setting(con, key, value):
    con.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)))


def new_id():
    abc = "abcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(abc) for _ in range(10))


def source_path(vid):
    return os.path.join(UPLOADS, vid)


# ---- imzolangan havolalar ---------------------------------------------------

def hls_base(vid, hours, who="0"):
    """nginx secure_link tekshiradigan vaqtinchalik manzil.

    who – tomoshabinning tasodifiy belgisi (statistika uchun): p... o'z playerimiz,
    x... saytning o'z playeri, 0 – panel. IP manzil yoki shaxsiy ma'lumot saqlanmaydi.
    """
    # Vaqt 5 daqiqagacha yaxlitlanadi: sahifa yangilansa ham brauzer keshi ishlaydi
    exp = (int(time.time()) // 300 + 1) * 300 + int(hours * 3600)
    return "/hls/%s/%d/%s/%s" % (link_hash(vid, exp, who), exp, who, vid)


def link_hash(vid, exp, who="0"):
    raw = hashlib.md5(("%s/%s/%s %s" % (exp, vid, who, LINK_SECRET)).encode()).digest()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def page_token(kind, ident, hours=24):
    exp = int(time.time() + hours * 3600)
    return "%d.%s" % (exp, _page_mac(kind, ident, exp))


def check_page_token(kind, ident, token):
    m = re.fullmatch(r"(\d{1,12})\.([0-9a-f]{40})", token or "")
    if not m or int(m.group(1)) < time.time():
        return False
    return hmac.compare_digest(m.group(2), _page_mac(kind, ident, int(m.group(1))))


def _page_mac(kind, ident, exp):
    msg = "%s:%s:%d" % (kind, ident, exp)
    return hmac.new(SECRET_KEY.encode(), msg.encode(), hashlib.sha256).hexdigest()[:40]


# ---- master.m3u8 ------------------------------------------------------------

def write_master(folder, levels, audio):
    """Sifatlar va ovoz yo'laklari ro'yxatidan master.m3u8 yozadi."""
    shown = [a for a in audio if not a.get("hidden")]
    lines = ["#EXTM3U", "#EXT-X-VERSION:6", "#EXT-X-INDEPENDENT-SEGMENTS"]
    for a in shown:
        attrs = ['TYPE=AUDIO', 'GROUP-ID="ovoz"', 'NAME="%s"' % _q(a["name"])]
        if a.get("lang"):
            attrs.append('LANGUAGE="%s"' % _q(a["lang"]))
        attrs.append("DEFAULT=" + ("YES" if a.get("default") else "NO"))
        attrs.append("AUTOSELECT=YES")
        attrs.append('CHANNELS="2"')
        attrs.append('URI="a%d/index.m3u8"' % a["n"])
        lines.append("#EXT-X-MEDIA:" + ",".join(attrs))
    a_peak = max([a["peak"] for a in shown], default=0)
    a_avg = max([a["avg"] for a in shown], default=0)
    for v in levels:
        attrs = ["BANDWIDTH=%d" % (v["peak"] + a_peak),
                 "AVERAGE-BANDWIDTH=%d" % (v["avg"] + a_avg),
                 "RESOLUTION=%dx%d" % (v["w"], v["h"]),
                 "FRAME-RATE=%.3f" % v["fps"],
                 'CODECS="%s"' % (v["codec"] + (",mp4a.40.2" if shown else ""))]
        if shown:
            attrs.append('AUDIO="ovoz"')
        lines.append("#EXT-X-STREAM-INF:" + ",".join(attrs))
        lines.append("v%d/index.m3u8" % v["q"])
    tmp = os.path.join(folder, "master.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, os.path.join(folder, "master.m3u8"))


def _q(s):
    return re.sub(r'["\r\n]', "'", s)


# ---- domenlar ---------------------------------------------------------------

def clean_domain(text, keep_www=False):
    """'https://www.Sayt.uz/film' -> 'sayt.uz'. Noto'g'ri bo'lsa None."""
    t = (text or "").strip().lower()
    t = re.sub(r"^[a-z][a-z0-9+.-]*://", "", t)
    t = re.split(r"[/?#]", t)[0].split("@")[-1]
    t = re.sub(r":\d+$", "", t).strip(".")
    t = re.sub(r"^\*\." if keep_www else r"^(\*\.|www\.)", "", t)
    try:
        t = t.encode("idna").decode()
    except UnicodeError:
        return None
    if t == "localhost" or re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", t):
        return t
    if re.fullmatch(r"([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]", t):
        return t
    return None


def host_allowed(con, host):
    host = (host or "").lower().rstrip(".")
    if not host:
        return False
    names = {r["domain"] for r in con.execute("SELECT domain FROM domains")}
    parts = host.split(".")
    return any(".".join(parts[i:]) in names for i in range(len(parts)))
