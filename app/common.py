"""Umumiy qism: baza, sozlamalar, imzolangan havolalar."""
import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import re
import secrets
import shutil
import sys
import socket
import sqlite3
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import i18n
import talk

DATA = os.environ.get("TASMA_DATA", "/var/lib/tasma")
UPLOADS = os.path.join(DATA, "uploads")
HLS = os.path.join(DATA, "hls")
IMPORT = os.path.join(DATA, "import")
META = os.path.join(DATA, "meta")                                  # subtitrlar va intro topish uchun ovoz izlari: <video>/...
DB_PATH = os.path.join(DATA, "tasma.db")
RUN = os.environ.get("TASMA_RUN", "/run/tasma")                    # root yozadi: domen va yangilash holati
RUN_STATS = os.environ.get("TASMA_RUN_STATS", "/run/tasma-stats")  # statistika xizmati yozadi
SECRET_KEY = os.environ.get("TASMA_SECRET_KEY", "dev-secret")
LINK_SECRET = os.environ.get("TASMA_LINK_SECRET", "devlink")

FREE_RESERVE = 1024 ** 3                                           # diskda doim 1 GB bo'sh qoladi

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
CREATE TABLE IF NOT EXISTS channels(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, sources TEXT NOT NULL DEFAULT '[]',
  qualities TEXT NOT NULL DEFAULT '[]', back INTEGER NOT NULL DEFAULT 0, geo TEXT NOT NULL DEFAULT '', cover INTEGER NOT NULL DEFAULT 0,
  asis INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS domains(domain TEXT PRIMARY KEY, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS slow(node TEXT NOT NULL, who TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(node, who));
CREATE TABLE IF NOT EXISTS checks(node TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS login_fails(ip TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS stats_total(
  t INTEGER PRIMARY KEY, bytes INTEGER NOT NULL, viewers INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS stats_past(vid TEXT PRIMARY KEY, bytes INTEGER NOT NULL, views INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS stats_video(
  vid TEXT NOT NULL, t INTEGER NOT NULL, bytes INTEGER NOT NULL,
  viewers INTEGER NOT NULL, views INTEGER NOT NULL, PRIMARY KEY(vid, t)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pages(
  kind TEXT NOT NULL, ident TEXT NOT NULL, url TEXT NOT NULL, site TEXT NOT NULL,
  hits INTEGER NOT NULL DEFAULT 0, seen REAL NOT NULL DEFAULT 0, PRIMARY KEY(kind, ident, url));
CREATE TABLE IF NOT EXISTS page_pins(kind TEXT NOT NULL, ident TEXT NOT NULL, url TEXT NOT NULL, site TEXT NOT NULL, PRIMARY KEY(kind, ident));
CREATE TABLE IF NOT EXISTS nodes(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'new',
  capacity INTEGER NOT NULL DEFAULT 1000, link_secret TEXT NOT NULL DEFAULT '', key_hash TEXT NOT NULL DEFAULT '',
  join_hash TEXT NOT NULL DEFAULT '', join_until REAL NOT NULL DEFAULT 0, created REAL NOT NULL,
  seen REAL NOT NULL DEFAULT 0, live TEXT NOT NULL DEFAULT '{}', info TEXT NOT NULL DEFAULT '{}',
  seq INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS copies(
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  node_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
  state TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0, progress REAL NOT NULL DEFAULT 0, error TEXT,
  changed REAL NOT NULL DEFAULT 0,
  PRIMARY KEY(video_id, node_id));
CREATE TABLE IF NOT EXISTS ai(
  id TEXT PRIMARY KEY, video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  audio INTEGER NOT NULL, state TEXT NOT NULL, why TEXT NOT NULL DEFAULT '', error TEXT,
  at REAL NOT NULL DEFAULT 0, spent REAL NOT NULL DEFAULT 0, tries INTEGER NOT NULL DEFAULT 0,
  lang TEXT NOT NULL DEFAULT '', lines INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 0,
  sub INTEGER NOT NULL DEFAULT 0, shown INTEGER NOT NULL DEFAULT 0, stale INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL, finished REAL NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS ai_one ON ai(video_id, audio) WHERE state IN ('queued','running');
"""

# Eski bazaga qo'shiladigan ustunlar: (jadval, ustun, turi)
COLUMNS = [("channels", "event", "TEXT NOT NULL DEFAULT ''"),        # vebinar sahifasi: talk.py
           ("talk", "host", "INTEGER NOT NULL DEFAULT 0"),          # boshlovchining xabari: tomoshabin ismini tanlab buni soxtalashtira olmaydi
           ("talk", "answer", "TEXT NOT NULL DEFAULT ''"),          # boshlovchining savolga yozgan javobi
           ("channels", "pushes", "TEXT NOT NULL DEFAULT ''"),       # ijtimoiy tarmoqlar: push.py
           ("hands", "invited", "INTEGER NOT NULL DEFAULT 0"),     # qo'l ko'targan efirga chaqirilgan: talk.py
           ("channels", "playlist", "TEXT NOT NULL DEFAULT ''"),     # tayyor videolardan kanal: schedule.py
           ("channels", "key", "TEXT NOT NULL DEFAULT ''"),          # efirni qabul qilish kaliti (OBS, kamera, telefon)
           ("channels", "record", "INTEGER NOT NULL DEFAULT 0"),   # efir videoga yozib borilyaptimi
           ("videos", "why", "TEXT NOT NULL DEFAULT ''"),       # asl sifat nega qayta kodlanyapti
           ("videos", "local", "INTEGER NOT NULL DEFAULT 1"),  # bo'laklar panel serverida ham bormi
           ("videos", "tries", "INTEGER NOT NULL DEFAULT 0"),  # nechta urinish yarmida uzildi
           ("videos", "cover", "INTEGER NOT NULL DEFAULT 0"),  # qo'lda yuklangan rasm vaqti, 0 = videodan olingan kadr
           ("videos", "partial", "INTEGER NOT NULL DEFAULT 0"),  # 1 = hozircha faqat asl sifat ochilgan, -1 = darhol ochib bo'lmadi
           ("videos", "url", "TEXT NOT NULL DEFAULT ''"),          # havola orqali yuklangan bo'lsa, manbasi
           ("videos", "geo", "TEXT NOT NULL DEFAULT ''"),          # hudud cheklovi (JSON), bo'sh = umumiy sozlamadagidek
           ("videos", "qualities", "TEXT NOT NULL DEFAULT ''"),    # shu video uchun tanlangan sifatlar (JSON), bo'sh = umumiy sozlamadagidek
           ("videos", "keep", "INTEGER NOT NULL DEFAULT -1"),      # HEVC fayl asl holicha ham uzatilsinmi: 1 ha, 0 yo'q, -1 = umumiy sozlamadagidek
           ("videos", "hevc", "TEXT NOT NULL DEFAULT ''"),         # asl HEVC nusxa (JSON) yoki nega bo'lmagani ({"error"})
           ("videos", "codec", "TEXT NOT NULL DEFAULT ''"),        # yuklangan fayl tasvirining kodeki: h264, hevc, ...
           ("videos", "top", "INTEGER NOT NULL DEFAULT 0"),        # uning o'z sifati (1080, 720, ...): 0 hali noma'lum, -1 aniqlab bo'lmadi
           ("videos", "replaces", "TEXT NOT NULL DEFAULT ''"),     # shu videoning yangi fayli: tayyor bo'lgach, uning o'rnini egallaydi
           ("series", "cover", "INTEGER NOT NULL DEFAULT 0"),      # serialning umumiy rasmi yuklangan vaqt, 0 = yo'q
           ("videos", "looked", "INTEGER NOT NULL DEFAULT 0"),     # asl fayldan subtitr va bo'limlar olinganmi: 1 ha, -1 o'xshamadi
           ("videos", "subs", "TEXT NOT NULL DEFAULT '[]'"),       # subtitrlar ro'yxati (JSON), matni META papkasida
           ("videos", "chapters", "TEXT NOT NULL DEFAULT '[]'"),   # fayldagi bo'limlar: [[boshi, oxiri, nomi], ...]
           ("videos", "skips", "TEXT NOT NULL DEFAULT '{}'"),      # {"intro": {"a","b","by"}, "outro": {...}}; by: auto | file | hand | none
           ("videos", "frame", "TEXT NOT NULL DEFAULT ''"),        # fayldagi qora hoshiyasiz tasvir: [x, y, eni, bo'yi] ulushlarda, [] = hoshiya yo'q
           ("videos", "whole", "INTEGER NOT NULL DEFAULT 0"),      # 1 = hoshiya kesilmasin, kadr butun ko'rsatilsin
           ("videos", "hold", "INTEGER NOT NULL DEFAULT 0"),       # 1 = boshqa serverlarga ko'chirish to'xtatilgan
           ("episodes", "auto", "INTEGER NOT NULL DEFAULT 0"),     # 1 = raqamini dastur o'zi bergan (fayl nomida yo'q yoki band edi)
           ("videos", "about", "TEXT NOT NULL DEFAULT ''"),        # qidiruv tizimlari uchun tavsif, bo'sh = nomi
           ("series", "about", "TEXT NOT NULL DEFAULT ''"),
           ("domains", "asked", "REAL NOT NULL DEFAULT 0"),        # shu saytdagi page.js oxirgi marta so'ragan vaqt
           ("nodes", "cap", "INTEGER NOT NULL DEFAULT 0")]         # admin qo'ygan cheklov (Mbit/s), 0 = o'lchangan tezlikkacha. capacity: 1.19.7 gacha qo'lda yozilgan taxmin

# Player ko'rinishlari va ularning o'z ranglari: faol rang, tugmalar, yozuv, fon, fonning zichligi (%), burchak (px)
LOOKS = {
    "asosiy": {"accent": "#6f8bff", "btn": "#ffffff", "text": "#ffffff", "bg": "#11181e", "alpha": 96, "round": 6},
    "lenta": {"accent": "#ffb020", "btn": "#ffffff", "text": "#ffffff", "bg": "#1d232b", "alpha": 94, "round": 4},
    "tanlov": {"accent": "#2fd4a7", "btn": "#ffffff", "text": "#ffffff", "bg": "#14181c", "alpha": 88, "round": 14},
    "yon": {"accent": "#ff6b9d", "btn": "#ffffff", "text": "#ffffff", "bg": "#1c1826", "alpha": 95, "round": 2},
    "sokin": {"accent": "#8fd3c8", "btn": "#ffffff", "text": "#ffffff", "bg": "#101416", "alpha": 62, "round": 20},
}
DEFAULTS = {
    # title: film nomi doim (on), faqat to'liq ekranda (full) yoki umuman ko'rinmaydi (off); arrows: oldingi/keyingi qism tugmalari; next: keyingi qism o'zi boshlanadi
    "look": dict(LOOKS["asosiy"], skin="asosiy", title="on", arrows=True, next=True),
    "split": False,                      # yangi videolar o'zi sifatlarga bo'linsinmi; yo'q bo'lsa, har bir videoga paneldan tanlanadi
    "qualities": [1080, 720, 480, 360],  # bo'linadigan bo'lsa, asl sifatdan pastdagi sifatlar
    "preset": "veryfast",
    "encoder": "auto",                   # auto – videokarta (GPU) bo'lsa va tekshiruvdan o'tsa o'shanda, bo'lmasa protsessorda; cpu – faqat protsessorda
    "lang": "",                          # panel tili; bo'sh = hali tanlanmagan, brauzerniki
    "player_lang": "auto",               # auto = tomoshabinning brauzeri tilida
    "default_lang": "",                  # bo'sh = fayldagi tartib bo'yicha
    "hevc": False,                       # HEVC (H.265) fayllar H.264 nusxadan tashqari asl holicha ham uzatilsinmi
    "link_hours": 6,
    "keep_source": False,                # tayyor bo'lgach yuklangan fayl diskda ikkinchi nusxa bo'lib turmaydi
    "channel_mbps": 0,                   # panel serveri kanalining kengligi, taxmin: boshqa server o'lchaguncha kerak bo'ladi, 0 = noma'lum
    "update_check": None,
    "intro_again": 0,                    # panelda "yana o'zi topsin" bosilgan payt
    "copies": 1,                         # doimiy nusxa nechta node'da turadi, 0 = hammasida, -1 = faqat kesh
    "main_role": "backup",               # panel serveri: backup | stream | none
    # Playerdagi reklama. yandex: РСЯ (Video Ads SDK), vast: istalgan tarmoqning VAST havolasi, pre: film boshida ketma-ket nechta,
    # mid: film davomida yana necha marta, gap: ular orasi, soniya
    "ads": {"yandex": {"on": False, "page": 0, "category": 0, "pre": 0, "mid": 0, "every": 0},
            "vast": {"on": False, "url": "", "pre": 1, "mid": 0}, "gap": 300},
    "geo": {"mode": "off", "list": []},  # hudud cheklovi: off | only (faqat shu davlatlarda) | except (shulardan tashqari)
    # Qidiruv tizimlari (seo.py). family: 18+ video yo'q; yandex: Yandex natijalarining o'zida ham ijro etilsin
    "search": {"on": False, "family": True, "yandex": False},
    "p2p": {"on": False},                # bir filmni ko'rayotganlar bo'laklarni bir-biriga uzatadi (p2p.py)
    "tech": False,                       # sifat menyusidagi "Texnik ma'lumot" hamma tomoshabinga ko'rinadi (panelda o'zi doim bor)
    "mark": {"on": False, "text": ""},   # player burchagidagi xira yozuv; matn bo'sh = player qo'yilgan sayt nomi
    "password": "",
    "plain_login": False,
    "live_on": None,                     # efir bo'limi: None – hali qaror qilinmagan (yangi o'rnatish yoki undan oldingi versiya), True/False – rozilik berilgan yoki yo'q                # parol HTTPS ulanmasdan oldin ishlatilgan: panel uni almashtirishni maslahat beradi
}


def db():
    con = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA synchronous=NORMAL")
    return con


def init():
    for d in (UPLOADS, HLS, IMPORT, META):
        os.makedirs(d, exist_ok=True)
    con = db()
    con.execute("PRAGMA journal_mode=WAL")
    old = con.execute("SELECT 1 FROM sqlite_master WHERE name='settings'").fetchone()
    con.executescript(SCHEMA + talk.SCHEMA)
    # 1.22 gacha faqat o'zbekcha edi: yangilangan (yoki eski zaxiradan tiklangan) panel va player o'z tilida qoladi
    for key, value in (("lang", "uz"), ("player_lang", "uz")) if old else (("lang", ""), ("player_lang", "auto")):
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (key, json.dumps(value)))
    for table, column, kind in COLUMNS:
        if column not in {r["name"] for r in con.execute("PRAGMA table_info(%s)" % table)}:
            try:
                con.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, column, kind))
            except sqlite3.OperationalError as e:      # boshqa xizmat shu zahoti qo'shib ulgurgan
                if "duplicate" not in str(e):
                    raise
    unstick(con)
    talk.tidy(con)
    con.close()


def unstick(con):
    """To'liq kelgan, lekin navbatga turmay qolgan yuklash (1.19.9 gacha aynan shu lahzada server o'chsa, shunday bo'lardi)."""
    for row in con.execute("SELECT * FROM videos WHERE status='uploading' AND size>0 AND received>=size").fetchall():
        if trim(con, row)["received"] >= row["size"]:
            con.execute("UPDATE videos SET status='queued', queued=? WHERE id=? AND status='uploading' AND received>=size", (time.time(), row["id"]))


def trim(con, row):
    """Diskdagi fayl bazada yozilganidan qisqa bo'lsa (tok o'chgan), yuklash bor joyidan davom etadi: chala fayl navbatga turmaydi, orasi nol bilan to'lmaydi."""
    if row["status"] != "uploading" or not row["received"]:
        return row
    try:
        real = os.path.getsize(source_path(row["id"]))
    except FileNotFoundError:
        real = 0
    if real >= row["received"]:
        return row
    con.execute("UPDATE videos SET received=? WHERE id=? AND received=? AND status='uploading'", (real, row["id"], row["received"]))
    return con.execute("SELECT * FROM videos WHERE id=?", (row["id"],)).fetchone() or row


def pending(con, but=""):
    """(hali kelmagan qismlar, tayyorlashga ketadigan joy): ochiq turgan ishlarga kerak bo'ladigan baytlar.

    Tayyor nusxa taxminan asl fayldek joy oladi, asl fayl esa ish tugagandan keyingina o'chadi.
    """
    rows = con.execute("SELECT status, size, received, progress FROM videos WHERE status IN ('uploading','fetching','queued','processing') AND id<>?", (but,)).fetchall()
    return (sum(max(0, r["size"] - r["received"]) for r in rows if r["status"] in ("uploading", "fetching")),
            int(sum(r["size"] * (1 - (r["progress"] or 0) if r["status"] == "processing" else 1) for r in rows)))


def get_settings(con):
    out = dict(DEFAULTS)
    for r in con.execute("SELECT key,value FROM settings"):
        if r["key"] in out:
            out[r["key"]] = json.loads(r["value"])
    v = out["ads"]["vast"]
    if "count" in v:                          # 1.6.0 gacha: bir videoda jami necha marta, birinchisi boshida
        v["pre"], v["mid"] = 1, max(0, v.pop("count") - 1)
    if out["copies"] < 0 and out["main_role"] == "none":      # 1.19.6 gacha ikkalasini birga tanlab bo'lardi: nusxa faqat panelda, u yerdan o'chmaydi
        out["main_role"] = "backup"
    return out


def set_setting(con, key, value):
    con.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)))


def live_used(con):
    """Efir bo'limi ishlatilganmi: kanal bor yoki tugallanmagan yozuv bor. Videoga aylangan yozuvlar hisobga olinmaydi."""
    if con.execute("SELECT 1 FROM channels LIMIT 1").fetchone():
        return True
    rec = os.path.join(DATA, "rec")
    return os.path.isdir(rec) and any(not x.startswith(".") for x in os.listdir(rec))


def live_decide():
    """Yangilash va o'rnatishda: efir bo'limi yoqiq qoladimi. Ishlatilgan bo'lsa doim yoqiq (ko'chirish va tiklashda ham),
    hali qaror qilinmagan bo'lsa o'chiq, aks holda egasi tanlagani. Tekshirib bo'lmasa, yoqiq qoldiriladi -> "on" yoki "off" """
    con = None
    try:
        init()
        con = db()
        on = live_used(con) or get_settings(con)["live_on"] is True
        set_setting(con, "live_on", on)
        return "on" if on else "off"
    except Exception as e:                    # bazani o'qib bo'lmadi: hech narsa o'chirilmaydi
        print("live: %s" % e, file=sys.stderr)
        return "on"
    finally:
        if con:
            con.close()


def server_ip():
    """Shu serverning tashqi manzili. Aniqlanmasa (NAT ortida), bo'sh."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 53))                         # paket yuborilmaydi, faqat manzil aniqlanadi
            ip = s.getsockname()[0]
        return ip if ipaddress.ip_address(ip).is_global else ""
    except OSError:
        return ""


def new_id():
    abc = "abcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(abc) for _ in range(10))


def valid_name(x):
    return bool(re.fullmatch(r"[a-z0-9]{4,20}", x or ""))


def meta_path(vid, name=""):
    return os.path.join(META, vid, name) if name else os.path.join(META, vid)


def source_path(vid):
    return os.path.join(UPLOADS, vid)


def title_from(filename):
    t = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", os.path.basename(filename.replace("\\", "/")))
    t = re.sub(r"[._]+", " ", t).strip()
    return t[:200] or "Untitled video"


def guess_episode(name):
    """'Serial.S02E05.mkv', '2x05', '5-qism', 'qism 5', '05.mp4' -> (fasl, qism)"""
    t = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", name).lower()
    t = re.sub(r"\b(2160|1440|1080|720|576|480|360)[pi]?\b|\b[xh]\.?26[45]\b|\b(19|20)\d\d\b", " ", t)
    m = re.search(r"s(\d{1,2})[ ._-]*e(\d{1,4})", t) or re.search(r"\b(\d{1,2})x(\d{1,3})\b", t)
    if m:
        return int(m.group(1)), int(m.group(2))
    season = None
    m = re.search(r"(\d{1,2})[ ._-]*(?:fasl|mavsum|sezon|season|сезон|фасл)", t) \
        or re.search(r"(?:fasl|mavsum|sezon|season|сезон|фасл)[ ._-]*(\d{1,2})", t)
    if m:
        season = int(m.group(1))
        t = t[:m.start()] + " " + t[m.end():]
    m = re.search(r"(\d{1,4})[ ._-]*(?:qism|кисм|қисм|серия|seriya|bolum|bölüm|episode|ep)\b", t) \
        or re.search(r"(?:qism|кисм|қисм|серия|seriya|bolum|bölüm|episode|ep|e)[ ._-]*(\d{1,4})\b", t)
    if not m:
        nums = re.findall(r"\d{1,4}", t)
        return season, int(nums[-1]) if nums else None
    return season, int(m.group(1))


LAST = 9999                # qism raqamining chegarasi: panelda ham shundan kattasi yozilmaydi


def place(con, sid, vid, name, again=False):
    """Videoni serialga fayl nomidagi raqam bilan qo'shadi. Bitta raqamda ikki qism turmaydi.

    Raqam band bo'lsa, yangisi fasl oxiriga qo'yiladi va shu haqda matn qaytadi. O'rnini dastur o'zi bergan qism egallab
    turgan bo'lsa, u yon beradi: fayllar aralash tartibda kelganda ham nomida raqami borlari o'z o'rniga tushadi.
    again – fayl nomi keyin ma'lum bo'ldi, raqami yangilanadi.
    """
    season, ep = guess_episode(name)
    con.execute("BEGIN IMMEDIATE")
    try:
        here = con.execute("SELECT * FROM episodes WHERE series_id=? AND video_id=?", (sid, vid)).fetchone()
        if here and not (again and ep is not None):
            return None
        if season is None:
            season = here["season"] if here else con.execute("SELECT COALESCE(MAX(season),1) FROM episodes WHERE series_id=?", (sid,)).fetchone()[0]
        end = con.execute("SELECT COALESCE(MAX(episode),0)+1 FROM episodes WHERE series_id=? AND season=? AND video_id<>?", (sid, season, vid)).fetchone()[0]
        there = con.execute("SELECT * FROM episodes WHERE series_id=? AND season=? AND episode=? AND video_id<>?", (sid, season, ep, vid)).fetchone()
        if end > LAST:                                          # chegaradan oshmaydi: fasldagi birinchi bo'sh raqam
            taken = {r[0] for r in con.execute("SELECT episode FROM episodes WHERE series_id=? AND season=? AND video_id<>?", (sid, season, vid))} | {ep}
            end = next(n for n in range(1, LAST + 2) if n not in taken)
        note, auto = None, ep is None or bool(there and not there["auto"])
        if there and there["auto"]:
            con.execute("UPDATE episodes SET episode=? WHERE series_id=? AND video_id=?", (end, sid, there["video_id"]))
        elif there:
            note = "Season %d episode %d already exists. “%s” was added as episode %d; you can change the number in the series window." % (season, ep, title_from(name), end)
        con.execute("INSERT INTO episodes(series_id,video_id,season,episode,auto) VALUES(?,?,?,?,?) "
                    "ON CONFLICT(series_id,video_id) DO UPDATE SET season=excluded.season, episode=excluded.episode, auto=excluded.auto",
                    (sid, vid, season, end if auto else ep, int(auto)))
        return note
    finally:
        con.execute("COMMIT")


# ---- imzolangan havolalar ---------------------------------------------------

def hls_base(vid, ver, hours, who="0", secret=None):
    """nginx secure_link tekshiradigan vaqtinchalik manzil.

    who – tomoshabinning tasodifiy belgisi (statistika uchun): p... o'z playerimiz,
    x... saytning o'z playeri, 0 – panel, n... – serverlararo. ver – video versiyasi:
    qayta tayyorlangan video node'lar keshidagi eskisi bilan aralashmaydi. IP manzil yoki shaxsiy ma'lumot saqlanmaydi.
    """
    # Vaqt 5 daqiqagacha yaxlitlanadi: sahifa yangilansa ham brauzer keshi ishlaydi
    exp = (int(time.time()) // 300 + 1) * 300 + int(hours * 3600)
    name = "%s.%d" % (vid, ver)
    return "/hls/%s/%d/%s/%s" % (link_hash(name, exp, who, secret), exp, who, name)


def series_poster(s, hours, who="0"):
    """Serialga yuklangan umumiy rasm (hls/<serial>/cover.jpg), yuklanmagan bo'lsa, bo'sh matn."""
    return "%s/cover.jpg?v=1-%d" % (hls_base(s["id"], 1, hours, who), s["cover"]) if s["cover"] else ""


def poster_path(r, hours, who="0"):
    """Playerda va panelda chiqadigan rasm. Qo'lda yuklangani (cover.jpg) node'larga ko'chmaydi, uni panel serveri uzatadi."""
    return "%s/%s.jpg?v=%d-%d" % (hls_base(r["id"], r["version"], hours, who), "cover" if r["cover"] else "poster", r["version"], r["cover"])


def link_hash(name, exp, who="0", secret=None):
    raw = hashlib.md5(("%s/%s/%s %s" % (exp, name, who, secret or LINK_SECRET)).encode()).digest()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def page_token(kind, ident, hours=24, key=None):
    """key – boshqa server tekshiradigan belgi uchun: o'sha node'ning kaliti."""
    exp = int(time.time() + hours * 3600)
    return "%d.%s" % (exp, _page_mac(kind, ident, exp, key))


def check_page_token(kind, ident, token):
    m = re.fullmatch(r"(\d{1,12})\.([0-9a-f]{40})", token or "")
    if not m or int(m.group(1)) < time.time():
        return False
    return hmac.compare_digest(m.group(2), _page_mac(kind, ident, int(m.group(1))))


def upload_proof(vid, at):
    """Yuklayotgan tomonda shu yuklashning birinchi `at` bayti bor degan belgi. Kelgan baytlar o'zgarmaydi, shuning uchun eskirmaydi."""
    return _page_mac("upload", vid, at)


def _page_mac(kind, ident, exp, key=None):
    msg = "%s:%s:%d" % (kind, ident, exp)
    return hmac.new((key or SECRET_KEY).encode(), msg.encode(), hashlib.sha256).hexdigest()[:40]


# ---- master.m3u8 ------------------------------------------------------------

def write_text(path, text):
    """Yarim yozilgan fayl ko'rinib qolmasligi uchun avval yoniga yozadi."""
    tmp = "%s.%d.new" % (path, threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def write_master(folder, levels, audio, hevc=""):
    """master.m3u8 hamma qurilma uchun, hevc.m3u8 esa asl HEVC'ni ocha oladiganlar uchun. hevc – bazadagi matn."""
    write_text(os.path.join(folder, "master.m3u8"), master_text(levels, audio))
    path, text = os.path.join(folder, "hevc.m3u8"), hevc_text(hevc, audio)
    if text:
        write_text(path, text)
    elif os.path.exists(path):
        os.remove(path)


def join_subs(found, old):
    """Fayldan olingan subtitrlar va qo'lda yuklanganlari. Paneldagi nom, ko'rinish va yoqilish saqlanadi."""
    def key(s):
        return s["n"], i18n.tr(s.get("was"), "en")          # nom panel tiliga qarab yozilgan bo'lishi mumkin
    was = {key(s): s for s in old if not s.get("own")}
    out = [dict(s, **{k: v for k, v in was.get(key(s), {}).items() if k in ("name", "hidden", "default")}) for s in found]
    return out + [s for s in old if s.get("own")]


def losses(r):
    """Asl faylda bor, tayyor nusxada yo'q narsalar. Bo'sh bo'lsa, asl fayl bemalol o'chirilaveradi."""
    out = sorted({s["pic"] for s in json.loads(r["subs"]) if s.get("pic") and not s.get("ready")})
    if r["codec"] == "hevc" and not original(r["hevc"]) and r["keep"] != 0:
        out.append("hevc")
    return out


def original(hevc):
    """Bazadagi yozuvdan tayyor HEVC nusxa ma'lumoti; yo'q yoki bo'lmagan bo'lsa None."""
    d = json.loads(hevc) if hevc else None
    return d if d and "error" not in d else None


def hevc_text(hevc, audio):
    h = original(hevc)
    return master_text([dict(h, dir="h%d" % h["q"])], audio) if h else ""


def master_text(levels, audio):
    """Sifatlar va ovoz yo'laklari ro'yxatidan master.m3u8 matni."""
    shown = [a for a in audio if not a.get("hidden")]
    lines = ["#EXTM3U", "#EXT-X-VERSION:6", "#EXT-X-INDEPENDENT-SEGMENTS"]
    for a in shown:
        attrs = ['TYPE=AUDIO', 'GROUP-ID="ovoz"', 'NAME="%s"' % _q(a["name"])]
        if a.get("lang"):
            attrs.append('LANGUAGE="%s"' % _q(a["lang"]))
        attrs.append("DEFAULT=" + ("YES" if a.get("default") else "NO"))
        attrs.append("AUTOSELECT=YES")
        attrs.append('CHANNELS="%d"' % a.get("ch", 2))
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
        if v.get("range"):
            attrs.append("VIDEO-RANGE=" + v["range"])
        if shown:
            attrs.append('AUDIO="ovoz"')
        lines.append("#EXT-X-STREAM-INF:" + ",".join(attrs))
        lines.append("%s/index.m3u8" % v.get("dir", "v%d" % v["q"]))
    return "\n".join(lines) + "\n"


def _q(s):
    return re.sub(r'["\r\n]', "'", s)


# ---- serverlararo nusxa -------------------------------------------------------
# Har bir video papkasida files.json bor: fayl nomi -> hajmi. Boshqa server shu
# ro'yxat bo'yicha oddiy imzolangan havolalar orqali ko'chirib oladi.

FILE_RE = re.compile(r"(?:[va]\d{1,4}/(?:index\.m3u8|\d{5,10}\.ts)|h\d{1,4}/(?:index\.m3u8|init\.mp4|\d{5,6}\.m4s)|poster\.jpg)")


class Broken(Exception):
    pass


class Halted(Broken):
    """Ko'chirish endi kerak emas (to'xtatilgan yoki versiyasi almashgan): qayta urinilmaydi."""


def write_files(folder):
    out = {}
    for sub in sorted(os.listdir(folder)):
        p = os.path.join(folder, sub)
        for name in ([sub + "/" + x for x in sorted(os.listdir(p))] if os.path.isdir(p) else [sub]):
            if FILE_RE.fullmatch(name):
                out[name] = os.path.getsize(os.path.join(folder, name))
    write_text(os.path.join(folder, "files.json"), json.dumps(out))


def drop_levels(con, vid, gone):
    """Keraksiz sifatlarni olib tashlaydi. Avval ro'yxatdan chiqadi, keyin fayllari o'chadi."""
    r = con.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    folder, levels = os.path.join(HLS, vid), [l for l in json.loads(r["levels"]) if l["q"] not in gone]
    write_master(folder, levels, json.loads(r["audio"]), r["hevc"])
    con.execute("UPDATE videos SET levels=? WHERE id=?", (json.dumps(levels), vid))
    _drop(con, r, ["v%d" % q for q in gone])


def drop_hevc(con, vid):
    r = con.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    h = original(r["hevc"])
    write_master(os.path.join(HLS, vid), json.loads(r["levels"]), json.loads(r["audio"]))
    con.execute("UPDATE videos SET hevc='' WHERE id=?", (vid,))
    if h:
        _drop(con, r, ["h%d" % h["q"]])


def _drop(con, r, dirs):
    folder, size = os.path.join(HLS, r["id"]), 0
    try:
        with open(os.path.join(folder, "files.json")) as f:
            size = sum(b for n, b in json.load(f).items() if n.split("/")[0] in dirs and n.endswith((".ts", ".m4s")))
    except (OSError, ValueError):
        pass
    con.execute("UPDATE videos SET hls_size=MAX(0, hls_size-?) WHERE id=?", (size, r["id"]))
    for d in dirs:
        shutil.rmtree(os.path.join(folder, d), ignore_errors=True)
    if r["local"]:
        write_files(folder)


def fetch_video(base, folder, rate=0, progress=lambda p: None, stop=None, workers=6):
    """base manzildagi videoni papkaga ko'chiradi. Uzilsa, keyingi safar qolganini oladi."""
    host = urlsplit(base)
    local, lock, state = threading.local(), threading.Lock(), {"at": time.time(), "done": 0}

    def get(path, target=None, want=None):
        for attempt in range(5):
            if stop is not None and stop.is_set():
                raise Broken("stopped")
            conn, got = getattr(local, "conn", None), 0
            try:
                if conn is None:
                    conn = local.conn = (http.client.HTTPSConnection(host.netloc, timeout=30, context=ssl.create_default_context())
                                         if host.scheme == "https" else http.client.HTTPConnection(host.netloc, timeout=30))
                conn.request("GET", host.path + "/" + path, headers={"User-Agent": "tasma-node"})
                r = conn.getresponse()
                if r.status != 200:
                    r.read()
                    raise Broken("%s: the source returned %d" % (path, r.status))
                if target is None:
                    return r.read()
                with open(target + ".part", "wb") as f:
                    while True:
                        part = r.read(1 << 18)
                        if not part:
                            break
                        f.write(part)
                        got += len(part)
                        count(len(part))
                        pace(len(part))
                if os.path.getsize(target + ".part") != want:
                    raise Broken("%s: the size does not match" % path)
                os.replace(target + ".part", target)
                return None
            except Halted:
                conn.close()                                  # javob oxirigacha o'qilmagan
                local.conn = None
                raise
            except (OSError, http.client.HTTPException, Broken) as e:
                with lock:
                    state["done"] -= got                      # qaytadan olinadi
                if conn is not None:
                    conn.close()
                local.conn = None
                if attempt == 4 or (stop is not None and stop.is_set()):
                    raise e if isinstance(e, Broken) else Broken("%s: %s" % (path, e))
                time.sleep(1 + attempt * 2)

    def count(n):                                  # foiz yuklangan hajm bo'yicha yuradi
        with lock:
            state["done"] += n
            p = state["done"] / total
        progress(min(0.999, p))

    def pace(n):                                   # kanalni to'ldirib qo'ymaslik uchun tezlik cheklanadi
        if not rate:
            return
        with lock:
            state["at"] = max(state["at"], time.time() - 0.5) + n / rate
            rest = state["at"] - time.time()
        if rest > 0:
            time.sleep(rest)

    files = json.loads(get("files.json"))
    if not files or not all(FILE_RE.fullmatch(n) and isinstance(s, int) for n, s in files.items()):
        raise Broken("The list of files is wrong")
    total = sum(files.values()) or 1
    for sub in {n.split("/")[0] for n in files if "/" in n}:
        os.makedirs(os.path.join(folder, sub), exist_ok=True)

    def one(item):
        name, size = item
        target = os.path.join(folder, name)
        if os.path.exists(target) and os.path.getsize(target) == size:
            count(size)
        else:
            get(name, target, size)

    pool = ThreadPoolExecutor(workers)
    try:
        # Ro'yxatlar (index.m3u8) oxirida olinadi
        for _ in pool.map(one, sorted(files.items(), key=lambda x: (x[0].endswith(".m3u8"), x[0]))):
            pass
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    write_text(os.path.join(folder, "files.json"), json.dumps(files))


def app_version():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERSION")) as f:
            return f.read().strip()
    except OSError:
        return "0"


def version_key(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4])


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


def allowed_site(con, host):
    """Shu manzil ruxsat etilgan saytlardan qaysi biriga tegishli (m.sayt.uz ham sayt.uz niki). Hech biriga bo'lmasa, None."""
    names = {r["domain"] for r in con.execute("SELECT domain FROM domains")}
    parts = (host or "").lower().rstrip(".").split(".")
    return next((n for n in (".".join(parts[i:]) for i in range(len(parts))) if n in names), None)


def host_allowed(con, host):
    return bool(host) and allowed_site(con, host) is not None
