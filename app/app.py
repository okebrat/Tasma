"""Veb qism: boshqaruv paneli API, player sahifalari, domen tekshiruvi."""
import base64
import fcntl
import hashlib
import hmac
import json
import ipaddress
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import time
import zlib
import urllib.request
from functools import wraps
from urllib.parse import quote, urlsplit

from flask import (Flask, Response, abort, g, jsonify, make_response, redirect,
                   render_template, request, send_file, send_from_directory, session)
from werkzeug.security import check_password_hash, generate_password_hash

import ai
import aiset
import cluster
import p2p
import probe
import push
import schedule
import talk
import vault
import common as c
import fetch as links
import geo
import gpu
import i18n
import ingest
import kit
import live
import seo
import subs
from langs import NAMES

app = Flask(__name__)
app.secret_key = c.SECRET_KEY
app.config.update(
    SESSION_COOKIE_NAME="tasma_panel",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("TASMA_HTTPS") == "1",
    PERMANENT_SESSION_LIFETIME=30 * 86400,
)
CHUNK_MAX = 32 * 1024 * 1024
PROOF_BLOCK, PROOF_BLOCKS = 8 * 1024 * 1024, 32       # davom ettirishdan oldin solishtirish: bitta yig'indi shuncha baytdan, bitta so'rovda shuncha yig'indi
QUALITIES = [2160, 1440, 1080, 720, 480, 360, 240]
PRESETS = ["ultrafast", "veryfast", "faster", "medium"]

c.init()


@app.before_request
def open_db():
    g.db = c.db()


@app.teardown_request
def close_db(_):
    con = g.pop("db", None)
    if con:
        con.close()


@app.context_processor
def assets():
    def asset(name):
        path = os.path.join(app.static_folder, name)
        v = int(os.path.getmtime(path)) if os.path.exists(path) else 0
        return "/static/%s?v=%d" % (name, v)
    lang = tongue()
    return {"asset": asset, "lang": lang, "langs": i18n.LANGS, "t": lambda text: i18n.ui(text, lang), "say": say}


def tongue():
    """Shu so'rovga qaysi tilda javob beriladi: panelda egasi tanlagan til, playerda sozlamaga qarab yoki tomoshabinniki."""
    if "tongue" not in g:
        st, lang = c.get_settings(g.db), ""
        if request.path.startswith(("/v/", "/s/", "/play/", "/korinish/", "/e/", "/g/")):
            lang = st["player_lang"]
        else:
            asked = request.values.get("lang") if request.path in ("/", "/login") and not is_admin() else ""
            lang = asked if asked in i18n.LANGS else st["lang"]
        g.tongue = lang if lang in i18n.LANGS else i18n.best(request.accept_languages)
    return g.tongue


def say(text):
    return i18n.tr(text, tongue())


@app.template_filter("js")
def js_filter(value):
    text = json.dumps(value, ensure_ascii=False)
    return text.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


# ---- kirish -----------------------------------------------------------------

def is_admin():
    # Parol almashsa, eski kirishlar bekor bo'ladi
    mark = session.get("admin")
    return bool(mark) and mark == c.get_settings(g.db)["password"][-16:]


def admin_api(fn):
    @wraps(fn)
    def inner(*a, **kw):
        if not is_admin():
            return bad("Sign in to the panel again.", 401)
        if request.method != "GET" and request.headers.get("X-Panel") != "1":
            return bad("The request did not come from the panel.", 403)
        return fn(*a, **kw)
    return inner


def bad(text, code=400):
    return jsonify(error=say(text)), code


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def panel_headers(resp):
    resp.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/")
def panel():
    if not is_admin():
        return panel_headers(make_response(render_template("login.html", error=None)))
    path = os.path.join(i18n.HERE, "lang", tongue() + ".json")
    book = "" if tongue() == "en" else "/lang/%s.js?v=%d" % (tongue(), os.path.getmtime(path))
    return panel_headers(make_response(render_template("panel.html", book=book)))


@app.route("/lang/<code>.js")
def panel_book(code):
    """Panel matnlari bitta faylda: brauzer uni bir marta yuklab, keshda saqlaydi."""
    if code not in i18n.BOOK:
        abort(404)
    resp = make_response("window.L=" + js_filter(i18n.BOOK[code]["ui"]))
    resp.headers["Content-Type"] = "text/javascript; charset=utf-8"
    resp.headers["Cache-Control"] = "public, max-age=2592000"
    return resp


def viewer_ip():
    return request.headers.get("X-Real-IP") or request.remote_addr or "?"


def robot():
    """Qidiruv yoqilgan bo'lsa: so'rov Google, Yandex yoki Bing'ning haqiqiy robotidanmi?"""
    if "robot" not in g:
        g.robot = c.get_settings(g.db)["search"]["on"] and seo.robot(viewer_ip(), request.headers.get("User-Agent"))
    return g.robot


@app.route("/login", methods=["POST"])
def login():
    origin = request.headers.get("Origin")
    if origin and host_of(origin) != own_host():          # boshqa saytdan yuborilgan kirish: hisobga olinmaydi, egasini bloklab qo'ya olmaydi
        return panel_headers(make_response(render_template("login.html", error="Open the panel at its own address and sign in there."), 403))
    ip = viewer_ip()
    now = time.time()
    g.db.execute("DELETE FROM login_fails WHERE at<?", (now - 900,))
    n = g.db.execute("SELECT COUNT(*) FROM login_fails WHERE ip=?", (ip,)).fetchone()[0]
    error, code = None, 200
    if n >= 10:
        error, code = "Too many wrong attempts. Try again in 15 minutes.", 429
    else:
        saved = c.get_settings(g.db)["password"]
        if saved and check_password_hash(saved, request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session["admin"] = saved[-16:]
            if request.headers.get("X-Forwarded-Proto") != "https" and viewer_ip() not in ("127.0.0.1", "::1"):      # parol ochiq yo'ldan keldi
                c.set_setting(g.db, "plain_login", True)
            if request.form.get("lang") in i18n.LANGS:       # kirishda tanlangan til panelda ham qoladi
                c.set_setting(g.db, "lang", request.form["lang"])
            return redirect("/")
        g.db.execute("INSERT INTO login_fails(ip,at) VALUES(?,?)", (ip, now))
        error, code = "Wrong password.", 403
    return panel_headers(make_response(render_template("login.html", error=error), code))


@app.route("/logout", methods=["POST"])
@admin_api
def logout():
    session.clear()
    return jsonify(ok=True)


# ---- videolar ---------------------------------------------------------------

def video_row(vid):
    row = g.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    if not row:
        abort(404)
    return row


STOPPED = ("The download was stopped.", "Processing was stopped.")      # egasi o'zi to'xtatgan, xato emas


def video_json(r, hours=6):
    d = {k: r[k] for k in ("id", "title", "filename", "size", "received", "status", "progress", "eta",
                           "error", "duration", "width", "height", "hls_size", "created", "tries")}
    d["error"], d["stopped"] = say(r["error"]), i18n.tr(r["error"], "en") in STOPPED
    d["levels"] = [l["q"] for l in json.loads(r["levels"])]
    d["fps"] = max([l.get("fps") or 0 for l in json.loads(r["levels"])], default=0)
    d["audio"] = [dict({k: a.get(k) for k in ("n", "lang", "default", "hidden", "ch", "wide")}, name=say(a["name"])) for a in json.loads(r["audio"])]
    d["subs"] = [dict({k: s.get(k) for k in ("n", "lang", "default", "hidden", "own", "pic", "ready", "shift", "ai")}, name=say(s["name"])) for s in json.loads(r["subs"])]
    d["frame"], d["whole"] = json.loads(r["frame"] or "[]"), bool(r["whole"])
    d["skips"], d["chapters"], d["looked"] = json.loads(r["skips"]), len(json.loads(r["chapters"])), r["looked"]
    d["has_source"] = os.path.exists(c.source_path(r["id"]))
    d["lost"] = c.losses(r) if d["has_source"] else []          # asl fayl o'chsa, nimalar yo'qoladi
    d["redo"] = d["has_source"] or r["version"] > 0 and bool(r["local"]) and len(d["levels"]) > 1      # qayta tayyorlashga nimadir bormi
    if r["status"] == "ready" or r["version"]:
        d["poster"] = c.poster_path(r, hours)
    if r["url"]:
        d["host"] = urlsplit(r["url"]).hostname
        d["refetch"] = r["status"] == "error" and r["queued"] is None
    d["geo"] = json.loads(r["geo"]) if r["geo"] else None
    d["choice"] = json.loads(r["qualities"]) if r["qualities"] else None
    d["top"], d["version"] = max(0, r["top"]), r["version"]
    d["why"] = say(r["why"])
    d["codec"], d["keep"], h = r["codec"], r["keep"], json.loads(r["hevc"] or "{}")
    d["hevc"] = {"error": say(h["error"])} if "error" in h else dict({k: h[k] for k in ("q", "range", "avg")}, size=int(h["avg"] * (r["duration"] or 0) / 8)) if h else None
    d["sizes"] = {l["q"]: int(l.get("avg", 0) * (r["duration"] or 0) / 8) for l in json.loads(r["levels"])}
    d["cover"], d["playable"], d["partial"], d["about"] = bool(r["cover"]), r["version"] > 0, r["partial"] == 1, r["about"]
    return d


@app.route("/api/state")
@admin_api
def state():
    hours = c.get_settings(g.db)["link_hours"]
    rows = g.db.execute("SELECT * FROM videos ORDER BY created DESC").fetchall()
    fresh = {r["replaces"]: video_json(r, hours) for r in rows if r["replaces"]}      # almashtirilayotgan fayl eskisining o'zida ko'rinadi
    moving = {}                                   # boshqa serverga ko'chirilayotganlar: ro'yxatning o'zida ko'rinadi
    for k in g.db.execute("SELECT k.video_id, k.state, k.progress, k.error, n.name FROM copies k JOIN nodes n ON n.id=k.node_id WHERE k.state<>'ready' ORDER BY n.created"):
        moving.setdefault(k["video_id"], []).append({"name": k["name"], "state": k["state"], "progress": k["progress"], "error": say(k["error"])})
    heard = {}                                    # AI subtitr: ketayotgan yoki hali playerga chiqarilmagan ish ro'yxatning o'zida ko'rinadi
    for j in g.db.execute("SELECT * FROM ai WHERE state<>'stopped' AND shown=0 ORDER BY created"):
        heard[j["video_id"]] = ai_json(j)
    videos = [dict(video_json(r, hours), swap=fresh.get(r["id"]), moving=moving.get(r["id"], []), ai=heard.get(r["id"])) for r in rows if not r["replaces"]]
    series = []
    eps = {}
    for e in g.db.execute("SELECT * FROM episodes ORDER BY season, episode"):
        eps.setdefault(e["series_id"], []).append(
            {k: e[k] for k in ("video_id", "season", "episode", "title")})
    for s in g.db.execute("SELECT * FROM series ORDER BY created DESC"):
        series.append({"id": s["id"], "title": s["title"], "about": s["about"], "created": s["created"], "poster": c.series_poster(s, hours), "episodes": eps.get(s["id"], [])})
    domains = [r["domain"] for r in g.db.execute("SELECT domain FROM domains ORDER BY domain")]
    air = live.state()
    channels = [channel_json(r, air, hours) for r in g.db.execute("SELECT * FROM channels ORDER BY created DESC")]
    st = c.get_settings(g.db)
    st.pop("password")
    st.pop("update_check")
    now = live_stats()
    disk = shutil.disk_usage(c.DATA)
    st["live_on"] = live_on()
    st["ai_on"] = bool(ai.installed())
    return jsonify(videos=videos, series=series, channels=channels, air=live.alive(), domains=domains, settings=st, looks=c.LOOKS, server=server_info(), live_job=root_job("live", 900), ai_job=root_job("ai", 900),
                   geo={"ready": bool(geo.base()), "me": geo.country(viewer_ip())},
                   live=now and {"viewers": now["viewers"], "bps": now["bps"], "videos": now["videos"]},
                   disk={"free": disk.free, "total": disk.total}, vault=vault_state(), measured=(cluster.marks(g.db).get("main") or {}).get("v", 0))


def swap_target(d):
    """Fayl yangi videomi yoki mavjudining o'rnigami? (eski video yoki None, xato matni)"""
    if not d.get("replace"):
        return None, None
    old = video_row(str(d["replace"]))
    return (None, "This file is still being processed.") if old["replaces"] else (old, None)


def swap_begin(old, vid):
    """Yangi fayl (vid) eskisining o'rnini egallaydi. Eski video yangisi tayyor bo'lguncha ko'rsatilaveradi (worker.swap)."""
    for r in g.db.execute("SELECT id FROM videos WHERE replaces=? AND id<>?", (old["id"], vid)).fetchall():
        remove_video(r["id"])
    q, keep = old["qualities"], old["keep"]
    if not q and old["version"] and old["partial"] != 1:          # hozirgi sifatlari yangi faylga ham kerak
        q = json.dumps([l["q"] for l in json.loads(old["levels"])[1:]])
    if keep < 0 and c.original(old["hevc"]):
        keep = 1
    g.db.execute("UPDATE videos SET replaces=?, title=?, qualities=?, keep=? WHERE id=?", (old["id"], old["title"], q, keep, vid))
    if not old["version"] and old["status"] != "error":           # hali ochilmagan xato fayl bekorga tayyorlanmaydi
        g.db.execute("UPDATE videos SET status='error', eta=NULL, error='Fayl almashtirilyapti.' WHERE id=?", (old["id"],))
        if old["status"] in ("uploading", "fetching"):
            drop_source(old["id"])


def drop_source(vid):
    try:
        os.remove(c.source_path(vid))
    except FileNotFoundError:
        pass


def forget_stats(key):
    for table in ("stats_video", "stats_past"):
        g.db.execute("DELETE FROM %s WHERE vid=?" % table, (key,))


def remove_video(vid):
    g.db.execute("DELETE FROM videos WHERE id=?", (vid,))
    g.db.execute("DELETE FROM pages WHERE kind='v' AND ident=?", (vid,))
    g.db.execute("DELETE FROM page_pins WHERE kind='v' AND ident=?", (vid,))
    forget_stats(vid)
    shutil.rmtree(os.path.join(c.HLS, vid), ignore_errors=True)
    shutil.rmtree(os.path.join(c.HLS, vid + ".part"), ignore_errors=True)
    shutil.rmtree(c.meta_path(vid), ignore_errors=True)
    drop_source(vid)


def samples(vid, received):
    """Serverga kelgan qismning bir necha joyidan namuna: [[o'rni, base64], ...]. Brauzer davom ettirishdan oldin o'z fayli bilan solishtiradi."""
    out, n = [], min(2048, received)
    with open(c.source_path(vid), "rb") as f:
        for at in sorted({(received - n) * k // 7 for k in range(8)}):
            f.seek(at)
            out.append([at, base64.b64encode(f.read(n)).decode()])
    return out


def upload_reply(row, d, note=None):
    """Davom ettirilayotgan yuklashda brauzer (compare) namunalarni ham oladi: hajmi bir xil boshqa fayl aralashib ketmasin."""
    c.unstick(g.db)                                           # hammasi kelib bo'lgan-u, navbatga turmagan bo'lsa
    row = c.trim(g.db, video_row(row["id"]))
    return jsonify(id=row["id"], received=row["received"], note=note, samples=samples(row["id"], row["received"]) if d.get("compare") and row["received"] and row["status"] == "uploading" else [])


@app.route("/api/videos", methods=["POST"])
@admin_api
def upload_start():
    d = body()
    name = str(d.get("filename") or "")[:300]
    try:
        size = int(d.get("size"))
    except (TypeError, ValueError):
        size = 0
    if not name or size <= 0:
        return bad("The file is empty or has no name.")
    old, wrong = swap_target(d)
    if wrong:
        return bad(wrong)
    # Uzilib qolgan yuklash davom ettiriladi. Telefon fayl nomini o'zgartirib berishi mumkin, shuning uchun
    # panel qaysi yuklashligini o'zi aytsa, hajmi bir xilligi yetarli
    if d.get("resume"):
        row = g.db.execute("SELECT * FROM videos WHERE id=? AND size=?", (str(d["resume"]), size)).fetchone()
        if not row or row["status"] not in ("uploading", "queued") or row["replaces"] != (old["id"] if old else ""):
            return bad("This upload no longer exists. Upload the file from the beginning.", 404)
        if row["received"] and row["filename"] != name and not d.get("compare"):      # mazmunini solishtirmaydigan eski sahifa
            return bad("This looks like a different file: the name does not match. Refresh the panel and try again.", 409)
        return upload_reply(row, d)
    row = None if d.get("fresh") else g.db.execute(
        "SELECT * FROM videos WHERE status='uploading' AND filename=? AND size=? AND replaces=? ORDER BY created DESC LIMIT 1",
        (name, size, old["id"] if old else "")).fetchone()
    if not row:
        free, gb = shutil.disk_usage(c.DATA).free, 1024 ** 3
        rest, make = c.pending(g.db)
        if size + rest + c.FREE_RESERVE > free:
            return bad("Not enough disk space: the file is %.1f GB, free space is %.1f GB%s." % (
                size / gb, free / gb, ", of which %.1f GB is needed by unfinished uploads" % (rest / gb) if rest > 0.05 * gb else ""), 507)
        if size * 2 + rest + make + c.FREE_RESERVE > free and not d.get("anyway"):      # fayl sig'adi, tayyor nusxasi esa yo'q
            return jsonify(error=say("The file fits, but there may not be enough space to process it: %.1f GB is needed in total, %.1f GB is free on disk." % (
                (size * 2 + rest + make + c.FREE_RESERVE) / gb, free / gb)), tight=True), 507
        vid = c.new_id()
        g.db.execute("INSERT INTO videos(id,title,filename,size,status,created) VALUES(?,?,?,?, 'uploading', ?)",
                     (vid, c.title_from(name), name, size, time.time()))
        open(c.source_path(vid), "wb").close()
        row = video_row(vid)
        if old:
            swap_begin(old, vid)
    note = attach(str(d["series_id"]), row["id"], name) if d.get("series_id") and not old else None
    return upload_reply(row, d, note)


@app.route("/api/videos/fetch", methods=["POST"])
@admin_api
def upload_urls():
    """Havolalar ro'yxati, har biri yangi qatorda. Fayllarni konvertor xizmati yuklab oladi (fetch.py)."""
    d = body()
    urls = list(dict.fromkeys(str(d.get("urls") or "").split()))
    if not urls:
        return bad("Enter at least one link.")
    if len(urls) > 100:
        return bad("You can add up to 100 links at a time.")
    old, wrong = swap_target(d)
    if wrong or old and len(urls) > 1:
        return bad(wrong or "Enter one link to replace one video.")
    for u in urls:
        wrong = links.check(u)
        if wrong:
            return bad(wrong)
    now = time.time()
    for i, u in enumerate(urls):
        vid, name = c.new_id(), links.file_name(None, u) or urlsplit(u).hostname
        g.db.execute("INSERT INTO videos(id,title,filename,status,created,url) VALUES(?,?,?,'fetching',?,?)",
                     (vid, c.title_from(name), name, now + i / 1000, u))
        if old:
            swap_begin(old, vid)
        elif d.get("series_id"):
            attach(str(d["series_id"]), vid, name)
    return jsonify(added=len(urls))


def unproved(vid, at, proof):
    """Nom va hajm bir xil bo'lsa ham, boshqa fayl bo'lishi mumkin. Mavjud qismga ulanadigan har bir so'rov shu qism o'zida ham borligini isbotlaydi."""
    if at and not hmac.compare_digest(str(proof or "").encode(), c.upload_proof(vid, at).encode()):
        return jsonify(error=say("Refresh the panel page and choose the file again: it has to be compared with the part that is already uploaded."), need="proof"), 409


@app.route("/api/videos/<vid>/proof", methods=["POST"])
@admin_api
def upload_proof(vid):
    """Davom ettirishdan oldin: `at` dan `to` gacha har 8 MB ning SHA-256 yig'indisi serverdagi bilan solishtiriladi.

    Hammasi mos kelsa, `to` uchun isbot beriladi: davomini shu bilan yuklasa ham, keyingi qismini shundan boshlab solishtirsa ham bo'ladi.
    """
    d, row = body(), c.trim(g.db, video_row(vid))
    at, to, sums = d.get("at"), d.get("to"), d.get("sums")
    if type(at) is not int or type(to) is not int or not isinstance(sums, list) or not 0 <= at < to or not len(sums) == -((at - to) // PROOF_BLOCK) <= PROOF_BLOCKS:
        return bad("Wrong chunk size.")
    if row["status"] != "uploading" and row["received"] < row["size"]:
        return bad("The upload was cancelled.", 404)
    if to > row["received"]:
        return jsonify(error="offset", received=row["received"]), 409
    wrong = unproved(vid, at, d.get("proof"))
    if wrong:
        return wrong
    try:
        f = open(c.source_path(vid), "rb")
    except FileNotFoundError:                                 # tayyorlanib bo'lgan, asl fayli o'chirilgan: boshi mos kelgan bo'lsa, o'sha fayl
        return jsonify(proof=c.upload_proof(vid, to)) if at else bad("This upload no longer exists. Upload the file from the beginning.", 404)
    with f:
        f.seek(at)
        for want in sums:
            have, left = hashlib.sha256(), min(PROOF_BLOCK, to - f.tell())
            while left:
                part = f.read(min(1 << 20, left))
                if not part:
                    break
                have.update(part)
                left -= len(part)
            if left or have.hexdigest() != want:
                return jsonify(error="differs", differs=True), 409
    return jsonify(proof=c.upload_proof(vid, to))


@app.route("/api/videos/<vid>/data", methods=["PUT"])
@admin_api
def upload_chunk(vid):
    row = c.trim(g.db, video_row(vid))
    if row["status"] != "uploading" and row["received"] < row["size"]:
        return bad("The upload was cancelled.", 404)
    offset = request.args.get("offset", type=int)
    length = request.content_length or 0
    if offset != row["received"] or row["status"] != "uploading":      # hammasi kelib bo'lgan bo'lsa ham "qabul qilindi" deyilmaydi: boshqa qurilma boshqa faylni yuklagan bo'lishi mumkin
        return jsonify(error="offset", received=row["received"]), 409
    wrong = unproved(vid, offset, request.headers.get("X-Proof"))
    if wrong:
        return wrong
    if not 0 < length <= CHUNK_MAX or offset + length > row["size"]:
        return bad("Wrong chunk size.")
    got = 0
    if not offset:
        open(c.source_path(vid), "ab").close()                # fayl yo'qolgan bo'lsa, boshidan yig'iladi
    with open(c.source_path(vid), "r+b") as f:
        fcntl.flock(f, fcntl.LOCK_EX)                         # shu joyga boshqa so'rov yozayotgan bo'lsa, kutadi: qabul qilingan bo'lak ustidan yozilmaydi
        now = video_row(vid)
        if now["received"] != offset or now["status"] != "uploading":
            return jsonify(error="offset", received=now["received"]), 409
        f.seek(offset)
        while got < length:
            part = request.stream.read(min(1 << 20, length - got))
            if not part:
                break
            f.write(part)
            got += len(part)
        if got != length:
            return bad("The chunk did not arrive in full.")
        done = offset + got
        # Oxirgi bo'lakda hajmi va holati bitta yozuvda o'zgaradi: orada server o'chsa, yuklash 100% da qotib qolmaydi
        full = done == row["size"]
        f.flush()
        if full:
            os.fsync(f.fileno())                              # navbatga turgan fayl tok o'chsa ham diskda butun
        if not g.db.execute("UPDATE videos SET received=?, status=?, queued=? WHERE id=? AND received=? AND status='uploading'",
                            (done, "queued" if full else "uploading", time.time() if full else row["queued"], vid, offset)).rowcount:
            now = video_row(vid)
            return jsonify(error="offset", received=now["received"]), 409
    return jsonify(received=done, proof=c.upload_proof(vid, done))


def quality_list(q):
    if not isinstance(q, list) or not set(map(str, q)) <= set(map(str, QUALITIES)):
        return None
    return sorted({int(x) for x in q}, reverse=True)


def choose_levels(row, q, keep=None, dry=False):
    """Shu videoga asl sifatdan tashqari qaysi sifatlar kerakligi. Yo'g'i navbatga qo'yiladi, keraksizi darhol o'chadi.

    keep: HEVC fayl asl holicha ham uzatilsinmi (None – o'zgarmaydi).
    """
    q, vid = quality_list(q), row["id"]
    if q is None:
        return "The list of qualities is wrong."
    have, kept = [l["q"] for l in json.loads(row["levels"])], c.original(row["hevc"])
    ask = bool(keep) and not kept and bool(have)
    if ask and not os.path.exists(c.source_path(vid)):
        return "The original file has been deleted. To serve HEVC as is, upload the video again."
    new = {x for x in q if x <= have[0] * 0.87} - set(have) if have else set()
    if new and not row["local"] and not os.path.exists(c.source_path(vid)):
        return "This video is only on a node server and its original file is deleted. First keep a copy on the panel server too, under “Servers”."
    if dry:
        return None
    g.db.execute("UPDATE videos SET qualities=?, keep=? WHERE id=?", (json.dumps(q), row["keep"] if keep is None else int(bool(keep)), vid))
    # Hozir tayyorlanayotgan bo'lsa, konvertor to'xtaydi va yangi tanlov bilan qaytadan boshlaydi
    g.db.execute("UPDATE videos SET status='queued', progress=0, eta=NULL, tries=0 WHERE id=? AND status='processing'", (vid,))
    if not row["version"] or row["status"] in ("queued", "processing") and row["partial"] != 1:
        return None
    gone = [x for x in have[1:] if x not in q]
    if gone:
        c.drop_levels(g.db, vid, gone)
    if keep is not None and not keep and row["hevc"]:
        c.drop_hevc(g.db, vid)
    if new or ask:
        g.db.execute("UPDATE videos SET status='queued', partial=1, queued=?, progress=0, eta=NULL, error=NULL, tries=0 WHERE id=?", (time.time(), vid))
    elif row["partial"] == 1:                             # qo'shimcha sifat kerak emas ekan
        g.db.execute("UPDATE videos SET status='ready', partial=0, progress=1, eta=NULL, error=NULL WHERE id=?", (vid,))
    return None


@app.route("/api/videos/<vid>", methods=["PATCH"])
@admin_api
def video_edit(vid):
    row, d, simple = video_row(vid), body(), {}              # simple: hammasi to'g'ri chiqqandan keyin, oxirida yoziladi
    if "title" in d:
        simple["title"] = str(d["title"]).strip()[:200]
        if not simple["title"]:
            return bad("The title must not be empty.")
    if "about" in d:
        simple["about"] = " ".join(str(d["about"] or "").split())[:2000]
    if "geo" in d:
        try:
            simple["geo"] = json.dumps(geo.check(d["geo"], bool(geo.base()))) if d["geo"] else ""   # bo'sh: umumiy sozlamadagidek
        except ValueError as e:
            return bad(str(e))
    if "whole" in d:
        simple["whole"] = int(bool(d["whole"]))
    # Avval hammasi tekshiriladi, keyin yoziladi: bittasi noto'g'ri bo'lsa, hech narsa o'zgarmaydi.
    # Sifatlar oxirida: keraksizining fayllari o'chadi, buni qaytarib bo'lmaydi
    for dry in (True, False):
        error = "subs" in d and edit_subs(row, d["subs"], dry)
        for kind in ("intro", "outro"):
            error = error or kind in d and edit_skip(row, kind, d[kind], bool(d.get("season")), dry)
        error = error or "audio" in d and edit_audio(row, d["audio"], dry)
        error = error or "qualities" in d and choose_levels(row, d["qualities"], d.get("hevc"), dry)
        if error:
            return bad(error)
    for column, value in simple.items():
        g.db.execute("UPDATE videos SET %s=? WHERE id=?" % column, (value, vid))
    return jsonify(video_json(video_row(vid)))


def moment(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, 2) if -36000 < x < 360000 else None                # nan ham o'tmaydi


def edit_audio(row, wanted, dry):
    """Ovozlarning nomi, tartibi va ko'rinishi. dry: faqat tekshiriladi."""
    if row["status"] != "ready":
        return "Audio can be changed once the video is ready."
    old = {a["n"]: a for a in json.loads(row["audio"])}
    new, names = [], set()
    for a in wanted if isinstance(wanted, list) else []:
        if not isinstance(a, dict) or a.get("n") not in old:
            return "Audio track not found."
        item = dict(old.pop(a["n"]))
        item["name"] = str(a.get("name") or "").strip()[:80]
        item["hidden"] = bool(a.get("hidden"))
        item["default"] = bool(a.get("default")) and not item["hidden"]
        if not item["name"] or item["name"] in names:
            return "Every audio needs a name, and names must not repeat."
        names.add(item["name"])
        new.append(item)
    if old:
        return "The list is incomplete. Refresh the page and try again."
    shown = [a for a in new if not a["hidden"]]
    if new and not shown:
        return "At least one audio must be visible."
    first = next((a for a in shown if a["default"]), shown[0] if shown else None)
    for a in new:
        a["default"] = a is first
    if dry:
        return None
    c.write_master(os.path.join(c.HLS, row["id"]), json.loads(row["levels"]), new, row["hevc"])
    g.db.execute("UPDATE videos SET audio=? WHERE id=?", (json.dumps(new, ensure_ascii=False), row["id"]))


def edit_subs(row, new, dry=False):
    g.db.execute("BEGIN IMMEDIATE")                         # konvertor shu lahzada fayldan topganini yozayotgan bo'lishi mumkin
    try:
        return change_subs(video_row(row["id"]), new, dry)
    finally:
        g.db.execute("COMMIT")


def change_subs(row, new, dry=False):
    """Nomi, tartibi, ko'rinishi, boshidan yoqilishi va vaqt siljishi."""
    old, names, out = {s["n"]: s for s in json.loads(row["subs"])}, set(), []
    for s in new if isinstance(new, list) else []:
        if not isinstance(s, dict) or s.get("n") not in old:
            return "Subtitle not found. Refresh the page."
        item, shift = dict(old.pop(s["n"])), moment(s.get("shift") or 0)
        if not item.get("pic") or item.get("ready"):
            item["name"] = str(s.get("name") or "").strip()[:80]
            if not item["name"] or item["name"] in names:
                return "Every subtitle needs a name, and names must not repeat."
            if shift is None or abs(shift) > 3600:
                return "The shift is written in seconds, for example 1.5 or -2."
            names.add(item["name"])
            item["hidden"], item["default"], item["shift"] = bool(s.get("hidden")), bool(s.get("default")) and not s.get("hidden"), shift
        out.append(item)
    if [s for s in old.values() if not s.get("pic") or s.get("ready")]:
        return "The list is incomplete. Refresh the page and try again."
    if dry:
        return None
    first = next((s for s in out if s.get("default")), None)
    for s in out:
        s["default"] = s is first
    g.db.execute("UPDATE videos SET subs=? WHERE id=?", (json.dumps(out + list(old.values()), ensure_ascii=False), row["id"]))


def edit_skip(row, kind, new, season, dry=False):
    """new: [boshi, oxiri], None – bu qismda yo'q, "auto" – yana o'zi topsin. season: faslning hamma qismiga."""
    if new in (None, "auto"):
        value = None if new == "auto" else {"by": "none"}
    else:
        a, b = (moment(x) for x in new) if isinstance(new, list) and len(new) == 2 else (None, None)
        if a is None or b is None or not 0 <= a < b or b - a < 3 or row["duration"] and a > row["duration"]:
            return "Wrong time: the end must be at least 3 seconds after the start."
        value = {"a": a, "b": b, "by": "hand"}
    if dry:
        return None
    ids = [row["id"]]
    if season:
        ids += [r[0] for r in g.db.execute("SELECT o.video_id FROM episodes e JOIN episodes o ON o.series_id=e.series_id AND o.season=e.season WHERE e.video_id=?", (row["id"],))]
    g.db.execute("BEGIN IMMEDIATE")                         # konvertor ham shu yerga yozadi
    for vid in dict.fromkeys(ids):
        skips = json.loads(g.db.execute("SELECT skips FROM videos WHERE id=?", (vid,)).fetchone()[0])
        skips.pop(kind, None)
        if value:
            skips[kind] = value
        g.db.execute("UPDATE videos SET skips=?, version=version WHERE id=?", (json.dumps(skips), vid))
    if new == "auto":                                       # konvertor shu faslni qaytadan solishtiradi
        c.set_setting(g.db, "intro_again", time.time())
    g.db.execute("COMMIT")


@app.route("/api/videos/<vid>/subs", methods=["POST"])
@admin_api
def subs_add(vid):
    """Kompyuterdagi .srt, .ass yoki .vtt fayl. Tili fayl nomidan yoki matnidan bilinadi."""
    row = video_row(vid)
    if not row["version"]:
        return bad("Subtitles can be uploaded once the video is ready.")
    return add_subs(row, str(request.args.get("name") or "")[:200])


@app.route("/api/series/<sid>/subs", methods=["POST"])
@admin_api
def series_subs(sid):
    """Bir necha qismning subtitrlari birdaniga tanlanganda: qaysi qismniki ekani fayl nomidan bilinadi."""
    series_row(sid)
    name = str(request.args.get("name") or "")[:200]
    season, ep = c.guess_episode(name)
    rows = g.db.execute("SELECT v.*, e.season season, e.episode episode FROM episodes e JOIN videos v ON v.id=e.video_id WHERE e.series_id=? AND v.version>0", (sid,)).fetchall()
    fit = [r for r in rows if r["episode"] == ep and (season is None or r["season"] == season)]
    if ep is None or len(fit) != 1:
        return bad("The file name does not say which episode it is for. Include something like S01E05 or upload it to the episode itself.")
    return add_subs(fit[0], name, "Season %d episode %d: " % (fit[0]["season"], fit[0]["episode"]))


def add_subs(row, name, part=""):
    vid = row["id"]
    if not 0 < (request.content_length or 0) <= subs.LIMIT:
        return bad("The subtitle file is empty or too large.")
    cues = subs.parse(subs.decode(request.get_data()))
    if not cues:
        return bad("No subtitles found in this file. SRT, ASS or WebVTT is needed.")
    lang = subs.guess(name, cues)
    g.db.execute("BEGIN IMMEDIATE")
    try:
        old = json.loads(video_row(vid)["subs"])
        n = max([99] + [s["n"] for s in old]) + 1
        base = title = NAMES.get(lang) or name.rsplit(".", 1)[0][:60] or say("Subtitles")
        k = 2
        while title in {s["name"] for s in old}:
            title, k = "%s %d" % (base, k), k + 1
        os.makedirs(c.meta_path(vid), exist_ok=True)
        c.write_text(c.meta_path(vid, "%d.vtt" % n), subs.dump(cues))
        old.append({"n": n, "lang": lang, "name": title, "own": True, "v": int(time.time()), "hidden": False, "default": False, "shift": 0})
        g.db.execute("UPDATE videos SET subs=? WHERE id=?", (json.dumps(old, ensure_ascii=False), vid))
    finally:
        g.db.execute("COMMIT")
    return jsonify(dict(video_json(video_row(vid)), added=say(part) + title if part else title, count=len(cues)))


@app.route("/api/videos/<vid>/subs/<int:n>", methods=["DELETE"])
@admin_api
def subs_delete(vid, n):
    video_row(vid)
    g.db.execute("BEGIN IMMEDIATE")
    try:
        left = [s for s in json.loads(video_row(vid)["subs"]) if s["n"] != n]
        g.db.execute("UPDATE videos SET subs=? WHERE id=?", (json.dumps(left, ensure_ascii=False), vid))
        g.db.execute("UPDATE ai SET sub=0, shown=0 WHERE video_id=? AND sub=?", (vid, n))      # AI matni qoladi: uni yana chiqarish mumkin
    finally:
        g.db.execute("COMMIT")
    for x in ("vtt", "json", "bin"):
        try:
            os.remove(c.meta_path(vid, "%d.%s" % (n, x)))
        except FileNotFoundError:
            pass
    return jsonify(video_json(video_row(vid)))


# ---- AI subtitr: ovozdan matn, tahrir va playerga chiqarish (ishni ai.py bajaradi) -----------------

def ai_row(job):
    row = g.db.execute("SELECT * FROM ai WHERE id=?", (job,)).fetchone()
    if not row:
        abort(404)
    return row


def ai_json(j):
    return dict({k: j[k] for k in ("id", "video_id", "audio", "state", "why", "at", "spent", "lang", "lines", "rev", "sub", "shown", "created")},
                error=say(j["error"]), stale=say(ai.STALE) if j["stale"] else "")


@app.route("/api/ai", methods=["GET", "POST"])
@admin_api
def ai_section():
    """Dastur va modelni o'rnatish yoki olib tashlash: buni root xizmati bajaradi, faqat egasi panelda rozi bo'lgach."""
    job, box = root_job("ai", 900), ai.installed()
    if request.method == "POST" and job["state"] != "running":
        on = bool(body().get("on"))
        if on and not aiset.fits():
            return bad(aiset.SMALL)
        if on != bool(box):
            ask_root("ai", "on\n" if on else "off\n")
            job = root_job("ai", 900)
    return jsonify(on=bool(box), job=job, offer=aiset.offer(), langs=aiset.MODEL["langs"], names=NAMES,
                   queue=[dict(ai_json(j), title=j["title"], duration=j["duration"]) for j in g.db.execute(
                       "SELECT a.*, v.title, v.duration FROM ai a JOIN videos v ON v.id=a.video_id WHERE a.state IN ('queued','running') ORDER BY a.state<>'running', a.created")])


@app.route("/api/videos/<vid>/ai", methods=["GET", "POST"])
@admin_api
def video_ai(vid):
    """Shu videoning AI subtitrlari. POST: tanlangan ovozdan yangisini boshlaydi; aynan shu ish bor bo'lsa, o'sha qaytadi."""
    row = video_row(vid)
    if request.method == "POST":
        d, tracks = body(), {a["n"]: a for a in json.loads(row["audio"])}
        if not ai.installed():
            return bad("First install AI subtitles.", 409)
        if not row["version"] or row["replaces"]:
            return bad("Subtitles can be made once the video is ready.")
        if not tracks:
            return bad("This video has no audio.")
        if d.get("audio") not in tracks:
            return bad("Audio track not found.")
        old = g.db.execute("SELECT * FROM ai WHERE video_id=? AND audio=? AND stale=0 AND state<>'error' ORDER BY created DESC LIMIT 1", (vid, d["audio"])).fetchone()
        if old and (old["state"] in ("queued", "running") or not d.get("again")):
            return jsonify(job=ai_json(old), old=True)
        new = (c.new_id(), vid, d["audio"], time.time())
        try:
            g.db.execute("INSERT INTO ai(id,video_id,audio,state,created) VALUES(?,?,?,'queued',?)", new)
        except sqlite3.IntegrityError:                          # ikki oynada birdaniga bosilgan
            new = g.db.execute("SELECT id FROM ai WHERE video_id=? AND audio=? AND state IN ('queued','running')", (vid, d["audio"])).fetchone() or new
        return jsonify(job=ai_json(ai_row(new[0])), old=False)
    return jsonify(on=bool(ai.installed()), jobs=[ai_json(j) for j in g.db.execute("SELECT * FROM ai WHERE video_id=? ORDER BY created DESC", (vid,))])


@app.route("/api/ai/<job>", methods=["GET", "PUT", "DELETE"])
@admin_api
def ai_text(job):
    """Matnni o'qish, tahrirni saqlash va ishni o'chirish. rev: ikki oynadagi tahrir bir-birini jim o'chirib yubormasin."""
    row = ai_row(job)
    if request.method == "DELETE":
        ai.forget(g.db, row)                                    # ketayotgan bo'lsa, xizmat buni ikki soniyada sezadi
        return jsonify(ok=True)
    if row["state"] != "ready":
        return bad("The text is not ready yet.", 409)
    if request.method == "GET":
        cues = ai.load_text(row)
        return jsonify(job=ai_json(row), cues=cues, seems=ai.seems(cues)) if cues is not None else bad(ai.NO_TEXT, 404)
    d, v = body(), video_row(row["video_id"])
    try:
        cues = ai.check(d.get("cues"), None if row["stale"] else v["duration"])
    except ValueError as e:
        return bad(str(e))
    g.db.execute("BEGIN IMMEDIATE")
    try:
        if not g.db.execute("UPDATE ai SET rev=rev+1, lines=? WHERE id=? AND rev=?", (len(cues), job, d.get("rev"))).rowcount:
            return bad("This text was changed in another window. Open it again.", 409)
        c.write_text(ai.text_path(row), json.dumps(cues, ensure_ascii=False))
    finally:
        g.db.execute("COMMIT")
    return jsonify(job=ai_json(ai_row(job)))


@app.route("/api/ai/<job>/<any(stop,resume):what>", methods=["POST"])
@admin_api
def ai_halt(job, what):
    row = ai_row(job)
    if what == "stop":
        g.db.execute("UPDATE ai SET state='stopped', why='' WHERE id=? AND state IN ('queued','running')", (job,))
    elif row["stale"]:
        return bad("The file of this video was replaced. Start again.")
    else:
        try:                                                    # xatodan keyin ham qolgan joyidan davom etadi
            g.db.execute("UPDATE ai SET state='queued', why='', error=NULL, tries=0 WHERE id=? AND state IN ('stopped','error')", (job,))
        except sqlite3.IntegrityError:
            return bad("Subtitles are already being made from this audio.", 409)
    return jsonify(job=ai_json(ai_row(job)))


@app.route("/api/ai/<job>/publish", methods=["POST"])
@admin_api
def ai_publish(job):
    """Tekshirilgan matn playerga chiqadi: birinchi marta yangi yo'lak bo'lib, keyin o'sha yo'lakning o'zi yangilanadi. Boshqa subtitrlarga tegilmaydi."""
    row, lang = ai_row(job), str(body().get("lang") or "")
    if row["state"] != "ready" or not video_row(row["video_id"])["version"]:
        return bad("The text is not ready yet.", 409)
    if lang and lang not in NAMES:
        return bad("Choose the language of the subtitles.")
    g.db.execute("BEGIN IMMEDIATE")
    try:
        row, cues = ai_row(job), ai.load_text(row)
        if cues is None:
            return bad(ai.NO_TEXT, 404)
        if body().get("rev") != row["rev"]:
            return bad("This text was changed in another window. Open it again.", 409)
        text = subs.dump([(a, b, t, False) for a, b, t in cues])
        if not cues or len(text.encode()) > subs.LIMIT:
            return bad("There are no lines to show." if not cues else "The subtitle file is empty or too large.")
        old = json.loads(video_row(row["video_id"])["subs"])
        item, fresh = next((s for s in old if row["sub"] and s["n"] == row["sub"] and s.get("ai")), None), False
        if not item:
            fresh, item = True, {"n": max([99] + [s["n"] for s in old]) + 1, "own": True, "ai": True, "default": False, "shift": 0, "v": 0}
            old.append(item)
        if fresh or item["lang"] != lang:
            names, base = {s["name"] for s in old if s is not item}, "%s (%s)" % (NAMES.get(lang) or say("Subtitles"), ai.MARK)
            item["name"] = next(x for x in [base] + ["%s %d" % (base, k) for k in range(2, 99)] if x not in names)
        item.update(lang=lang, hidden=False, v=max(int(time.time()), item["v"] + 1))
        os.makedirs(c.meta_path(row["video_id"]), exist_ok=True)
        c.write_text(c.meta_path(row["video_id"], "%d.vtt" % item["n"]), text)
        g.db.execute("UPDATE videos SET subs=? WHERE id=?", (json.dumps(old, ensure_ascii=False), row["video_id"]))
        g.db.execute("UPDATE ai SET sub=?, shown=rev, lang=? WHERE id=?", (item["n"], lang, job))
    finally:
        g.db.execute("COMMIT")
    return jsonify(job=ai_json(ai_row(job)), name=say(item["name"]), video=video_json(video_row(row["video_id"])))


@app.route("/api/ai/<job>/file.<any(srt,vtt):kind>")
@admin_api
def ai_file(job, kind):
    row = ai_row(job)
    if row["state"] != "ready":
        return bad("The text is not ready yet.", 409)
    cues = ai.load_text(row)
    if cues is None:
        return bad(ai.NO_TEXT, 404)
    cues = [(a, b, t, False) for a, b, t in cues]
    resp = make_response(subs.srt(cues) if kind == "srt" else subs.dump(cues))
    resp.headers.update({"Content-Type": ("application/x-subrip" if kind == "srt" else "text/vtt") + "; charset=utf-8", "Cache-Control": "no-store",
                         "Content-Disposition": "attachment; filename*=UTF-8''%s" % quote("%s%s.%s" % (video_row(row["video_id"])["title"], "." + row["lang"] if row["lang"] else "", kind), safe="")})
    return resp


@app.route("/play/subs/<vid>/<int:n>.<any(json,bin):kind>")
def subs_pics(vid, n, kind):
    """Rasmli subtitr: ro'yxati va rasmlari. Rasmlarni player bir necha daqiqalik bo'laklab (Range) so'raydi."""
    if not c.check_page_token("t", "%s/%d" % (vid, n), request.args.get("t")):
        return bad("Refresh the page.", 403)
    path = c.meta_path(vid, "%d.%s" % (n, kind))
    if not os.path.isfile(path):
        abort(404)
    item = next((s for s in json.loads(video_row(vid)["subs"]) if s["n"] == n), {})
    if kind == "json" and item.get("shift"):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["list"] = [[x[0] + item["shift"], x[1] + item["shift"]] + x[2:] for x in data["list"]]
        resp = jsonify(data)
    else:
        resp = make_response(send_file(path, mimetype="application/json" if kind == "json" else "application/octet-stream", conditional=True))
    resp.headers.update({"Access-Control-Allow-Origin": "*", "Cache-Control": "private, max-age=86400"})
    return resp


@app.route("/play/subs/<vid>/<int:n>.vtt")
def subs_text(vid, n):
    """Subtitr matni. Kichik fayl, shuning uchun node'larga ko'chirilmaydi: player uni panel serveridan oladi."""
    if not c.check_page_token("t", "%s/%d" % (vid, n), request.args.get("t")):
        return bad("Refresh the page.", 403)
    item = next((s for s in json.loads(video_row(vid)["subs"]) if s["n"] == n), None)
    try:
        with open(c.meta_path(vid, "%d.vtt" % n), encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        abort(404)
    if item and item.get("shift"):
        text = subs.dump(subs.parse(text), item["shift"])
    resp = make_response(text)
    resp.headers.update({"Content-Type": "text/vtt; charset=utf-8", "Access-Control-Allow-Origin": "*", "Cache-Control": "private, max-age=86400"})
    return resp


@app.route("/api/videos/<vid>/cover", methods=["PUT", "DELETE"])
@admin_api
def video_cover(vid):
    """Playerda chiqadigan rasm. Brauzer uni JPEG qilib yuboradi, bu yerda baribir qaytadan yoziladi."""
    row = video_row(vid)
    if not row["version"]:
        return bad("A picture can be set once the video is ready.")
    path = os.path.join(c.HLS, vid, "cover.jpg")
    if request.method == "DELETE":
        g.db.execute("UPDATE videos SET cover=0 WHERE id=?", (vid,))
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        return jsonify(video_json(video_row(vid)))
    error = save_picture(path)
    if error:
        return bad(error)
    g.db.execute("UPDATE videos SET cover=? WHERE id=?", (max(int(time.time()), row["cover"] + 1), vid))
    return jsonify(video_json(video_row(vid)))


def save_picture(path):
    """So'rovdagi rasmni tekshirib, path ga JPEG qilib yozadi. Xato bo'lsa, sababini qaytaradi."""
    if not 0 < (request.content_length or 0) <= 8 << 20:
        return "The picture must not exceed 8 MB."
    data, tmp = request.get_data(), path + ".%s.new" % secrets.token_hex(4)
    try:
        ok = data[:3] == b"\xff\xd8\xff" and not subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-v", "error", "-max_pixels", "40000000", "-f", "jpeg_pipe", "-i", "pipe:0", "-frames:v", "1",
             "-map_metadata", "-1", "-vf", "scale='min(1280,iw)':-2", "-q:v", "3", "-f", "mjpeg", tmp],
            input=data, capture_output=True, timeout=30).returncode and os.path.getsize(tmp) > 0
        if not ok:
            return "This picture could not be opened. Choose a JPG or PNG."
        os.replace(tmp, path)
    except (OSError, subprocess.TimeoutExpired):
        return "The picture was not saved. Check the free disk space and try again."
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return ""


@app.route("/api/series/<sid>/cover", methods=["PUT", "DELETE"])
@admin_api
def series_cover(sid):
    """Serialning umumiy rasmi: panel ro'yxatida va serial playerida, hamma qismda ko'rinadi."""
    row, folder = series_row(sid), os.path.join(c.HLS, sid)
    if request.method == "DELETE":
        g.db.execute("UPDATE series SET cover=0 WHERE id=?", (sid,))
        shutil.rmtree(folder, ignore_errors=True)
        return jsonify(ok=True)
    os.makedirs(folder, exist_ok=True)
    error = save_picture(os.path.join(folder, "cover.jpg"))
    if error:
        return bad(error)
    g.db.execute("UPDATE series SET cover=? WHERE id=?", (max(int(time.time()), row["cover"] + 1), sid))
    return jsonify(ok=True)


@app.route("/api/videos/<vid>/retry", methods=["POST"])
@admin_api
def video_retry(vid):
    row = video_row(vid)
    if row["status"] not in ("ready", "error"):
        return bad("This video is queued or uploading now.")
    if g.db.execute("SELECT 1 FROM videos WHERE replaces=?", (vid,)).fetchone():
        return bad("The file of this video is being replaced. First finish uploading the new file or cancel the replacement.")
    if row["url"] and row["queued"] is None:              # havoladan oxirigacha yuklanmagan: qolgan joyidan
        g.db.execute("UPDATE videos SET status='fetching', error=NULL, eta=NULL WHERE id=?", (vid,))
        return jsonify(ok=True)
    if not os.path.exists(c.source_path(vid)):            # pastroq sifatlar tayyor nusxaning o'zidan yangilanadi (worker.process)
        low = [l["q"] for l in json.loads(row["levels"])[1:]]
        if not row["version"] or not low:
            return bad("The original file has been deleted. To process from scratch, upload the video again.")
        if not row["local"]:
            return bad("This video is only on a node server and its original file is deleted. First keep a copy on the panel server too, under “Servers”.")
        g.db.execute("UPDATE videos SET qualities=? WHERE id=?", (json.dumps(low), vid))
    elif not row["qualities"] and row["version"] and row["partial"] != 1:      # hozirgi sifatlari saqlanib qoladi
        g.db.execute("UPDATE videos SET qualities=? WHERE id=?", (json.dumps([l["q"] for l in json.loads(row["levels"])[1:]]), vid))
    if row["keep"] < 0 and c.original(row["hevc"]):
        g.db.execute("UPDATE videos SET keep=1 WHERE id=?", (vid,))
    g.db.execute("UPDATE videos SET status='queued', queued=?, error=NULL, progress=0, tries=0, "
                 "partial=CASE WHEN version=0 THEN 0 ELSE partial END WHERE id=?", (time.time(), vid))
    return jsonify(ok=True)


@app.route("/api/videos/<vid>/stop", methods=["POST"])
@admin_api
def video_stop(vid):
    """Tayyorlashni yoki havoladan yuklashni to'xtatadi. Ochiq video hozirgi holicha qoladi. Konvertor buni 2 soniyada sezadi."""
    row = video_row(vid)
    if row["version"]:
        have, none = [l["q"] for l in json.loads(row["levels"])], not c.original(row["hevc"])
        n = g.db.execute("UPDATE videos SET status='ready', progress=1, eta=NULL, error=NULL, tries=0, "
                         # qo'shilayotgan sifat bo'lsa, tanlov ham hozirgi holatga qaytadi
                         "qualities=CASE WHEN partial=1 THEN ? ELSE qualities END, keep=CASE WHEN partial=1 AND ? THEN 0 ELSE keep END, partial=0 "
                         "WHERE id=? AND status IN ('queued','processing')", (json.dumps(have[1:]), none, vid)).rowcount
    elif row["status"] == "fetching":
        n = g.db.execute("UPDATE videos SET status='error', eta=NULL, error=? WHERE id=? AND status='fetching'", (STOPPED[0], vid)).rowcount
    else:
        n = g.db.execute("UPDATE videos SET status='error', eta=NULL, tries=0, error=? "
                         "WHERE id=? AND version=0 AND status IN ('queued','processing')", (STOPPED[1], vid)).rowcount
    return jsonify(ok=True) if n else bad("This work has already finished.")


@app.route("/api/videos/<vid>", methods=["DELETE"])
@admin_api
def video_delete(vid):
    row = video_row(vid)
    for r in g.db.execute("SELECT id FROM videos WHERE replaces=?", (vid,)).fetchall():
        remove_video(r["id"])
    if row["replaces"]:                                # almashtirish bekor qilindi: eski video o'z holicha qoladi
        g.db.execute("UPDATE videos SET error=? WHERE id=? AND version=0 AND status='error'",
                     ("The file replacement was cancelled. Upload the right file or process this one again.", row["replaces"]))
    remove_video(vid)
    return jsonify(ok=True)


@app.route("/api/videos/<vid>/source", methods=["DELETE"])
@admin_api
def source_delete(vid):
    row = video_row(vid)
    if row["status"] != "ready":
        return bad("The original file can be deleted only once the video is ready.")
    if not row["looked"]:
        return bad("The subtitles in the file have not been extracted yet. Press again in a minute.", 409)
    try:
        os.remove(c.source_path(vid))
    except FileNotFoundError:
        pass
    return jsonify(ok=True)


@app.route("/api/sources/clean", methods=["POST"])
@admin_api
def sources_clean():
    """Tayyor videolarning asl fayllarini birdaniga o'chiradi. Ishlanayotgan, xato va almashtirilayotganlarga tegilmaydi.

    Tayyor nusxaga o'tmagan narsasi borlariga ham tegilmaydi: ular videoning o'zidan bittalab o'chiriladi.
    """
    n = freed = 0
    for r in g.db.execute("SELECT * FROM videos WHERE status='ready' AND version>0 AND partial=0 AND replaces='' AND looked<>0").fetchall():
        if c.losses(r):
            continue
        src = c.source_path(r["id"])
        if not os.path.isfile(src) or not os.path.isfile(os.path.join(c.HLS, r["id"], "master.m3u8")):
            continue
        g.db.execute("BEGIN IMMEDIATE")                   # shu orada navbatga qo'yilganiga tegilmaydi
        try:
            if g.db.execute("SELECT 1 FROM videos WHERE id=? AND status='ready'", (r["id"],)).fetchone():
                size = os.path.getsize(src)
                os.remove(src)
                n, freed = n + 1, freed + size
        finally:
            g.db.execute("COMMIT")
    return jsonify(ok=True, count=n, freed=freed)


@app.route("/api/import", methods=["GET", "POST"])
@admin_api
def import_folder():
    """SFTP orqali 'import' papkasiga tashlangan katta fayllar."""
    files = {}
    for name in sorted(os.listdir(c.IMPORT)):
        p = os.path.join(c.IMPORT, name)
        if os.path.isfile(p) and not os.path.islink(p) and not name.startswith("."):
            files[name] = os.path.getsize(p)
    if request.method == "GET":
        return jsonify(files=[{"name": n, "size": s} for n, s in files.items()], folder=c.IMPORT)
    d, added = body(), 0
    old, wrong = swap_target(d)
    names = list(dict.fromkeys(str(x) for x in d["names"])) if isinstance(d.get("names"), list) else []      # takrori bir marta olinadi
    if wrong or old and len(names) != 1:
        return bad(wrong or "Choose one file to replace one video.")
    names = [x for x in names if files.get(x)]
    for name in names:                                         # avval hammasi tekshiriladi: yarmi olinib, yarmi qolib ketmaydi
        if not os.access(os.path.join(c.IMPORT, name), os.R_OK):
            return bad("No permission to read “%s”. On the server, allow it with chmod 644." % name)
    for name in names:
        vid = c.new_id()
        src = os.path.join(c.IMPORT, name)
        os.rename(src, c.source_path(vid))
        now = time.time()
        g.db.execute("INSERT INTO videos(id,title,filename,size,received,status,created,queued) "
                     "VALUES(?,?,?,?,?,'queued',?,?)",
                     (vid, c.title_from(name), name, files[name], files[name], now, now))
        if old:
            swap_begin(old, vid)
        elif d.get("series_id"):
            attach(str(d["series_id"]), vid, name)
        added += 1
    return jsonify(added=added)


# ---- seriallar --------------------------------------------------------------

def attach(sid, vid, name):
    """Serialga qo'shadi. Raqami band bo'lsa, nima qilingani haqida matn qaytadi."""
    if g.db.execute("SELECT 1 FROM series WHERE id=?", (sid,)).fetchone():
        return say(c.place(g.db, sid, vid, name))


def series_row(sid):
    row = g.db.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
    if not row:
        abort(404)
    return row


@app.route("/api/series", methods=["POST"])
@admin_api
def series_new():
    title = str(body().get("title") or "").strip()[:200]
    if not title:
        return bad("Enter the series title.")
    sid = c.new_id()
    g.db.execute("INSERT INTO series(id,title,created) VALUES(?,?,?)", (sid, title, time.time()))
    return jsonify(id=sid)


@app.route("/api/series/<sid>", methods=["PATCH", "DELETE"])
@admin_api
def series_edit(sid):
    series_row(sid)
    if request.method == "DELETE":  # videolarning o'zi qoladi
        g.db.execute("DELETE FROM series WHERE id=?", (sid,))
        g.db.execute("DELETE FROM pages WHERE kind='s' AND ident=?", (sid,))
        g.db.execute("DELETE FROM page_pins WHERE kind='s' AND ident=?", (sid,))
        forget_stats("s:" + sid)
        shutil.rmtree(os.path.join(c.HLS, sid), ignore_errors=True)
        return jsonify(ok=True)
    d, title = body(), None
    if "title" in d:
        title = str(d["title"]).strip()[:200]
        if not title:
            return bad("Enter the series title.")
    if "about" in d:
        g.db.execute("UPDATE series SET about=? WHERE id=?", (" ".join(str(d["about"] or "").split())[:2000], sid))
    if "episodes" in d:
        rows, seen = [], set()
        try:
            for e in d["episodes"]:
                s, n = int(e["season"]), int(e["episode"])
                if not (0 <= s <= 999 and 0 <= n <= c.LAST):
                    raise ValueError
                if (s, n) in seen:
                    return bad("Season %d episode %d is entered twice." % (s, n))
                seen.add((s, n))
                rows.append((sid, str(e["video_id"]), s, n, str(e.get("title") or "").strip()[:200]))
        except (KeyError, TypeError, ValueError):
            return bad("Enter the season and episode numbers correctly.")
        g.db.execute("BEGIN IMMEDIATE")
        try:
            g.db.execute("DELETE FROM episodes WHERE series_id=?", (sid,))
            g.db.executemany("INSERT INTO episodes(series_id,video_id,season,episode,title) VALUES(?,?,?,?,?)", rows)
            g.db.execute("COMMIT")
        except sqlite3.IntegrityError:
            g.db.execute("ROLLBACK")
            return bad("One of the chosen videos has been deleted or repeats. Refresh the page.")
    if title:                                                  # qismlar rad etilsa, nom ham o'zgarmaydi
        g.db.execute("UPDATE series SET title=? WHERE id=?", (title, sid))
    return jsonify(ok=True)


@app.route("/api/series/<sid>/add", methods=["POST"])
@admin_api
def series_add(sid):
    series_row(sid)
    notes = []
    for vid in body().get("videos") or []:
        r = g.db.execute("SELECT * FROM videos WHERE id=?", (str(vid),)).fetchone()
        if r:
            notes.append(attach(sid, r["id"], r["filename"]))
    return jsonify(ok=True, note=" ".join(filter(None, notes)))


# ---- domenlar va sozlamalar -------------------------------------------------

# ---- jonli efir ------------------------------------------------------------------

def channel_row(vid):
    return g.db.execute("SELECT * FROM channels WHERE id=?", (vid,)).fetchone()


def channel_poster(r, hours, who="0"):
    """Yuklangan rasm yoki efirdan har daqiqada olinadigan kadr: manzili ham har daqiqada yangilanadi."""
    return "%s/%s.jpg?v=%d-%d-%d" % (c.hls_base(r["id"], r["version"], hours, who), "cover" if r["cover"] else "poster", r["version"], r["cover"],
                                     0 if r["cover"] else int(time.time()) // 60)


def channel_door(r):
    """Efirni qabul qiladigan kanal: OBS va kameraga kiritiladigan manzil, kalit va telefondan efirga chiqish havolasi."""
    if not ingest.wants(r):
        return None
    host, p = server_ip() or os.environ.get("TASMA_DOMAIN") or request.host.split(":")[0], ingest.path(r["id"], r["key"])
    return {"ready": ingest.here(), "server": "rtmp://%s:%d/efir" % (host, ingest.RTMP), "key": p.split("/")[1], "link": "/" + p,
            "srt": "srt://%s:%d?streamid=publish:%s&pkt_size=1316" % (host, ingest.SRT, p)}


def channel_push(x, s):
    """Tarmoqqa uzatish holati."""
    d = ((s or {}).get("pushes") or {}).get(x["id"]) if x["on"] else None
    return {"state": d["state"], "error": say(d["error"]), "bps": round(d["bps"], -5), "since": d["since"]} if d else {"state": "wait" if x["on"] else "off", "error": "", "bps": 0, "since": 0}


def channel_json(r, air, hours=6):
    s = air.get(r["id"]) if r["active"] else None
    on = live.on_air(s)
    return {"id": r["id"], "title": r["title"], "back": r["back"], "created": r["created"], "active": bool(r["active"]), "cover": bool(r["cover"]),
            "sources": json.loads(r["sources"]), "qualities": json.loads(r["qualities"]), "geo": json.loads(r["geo"]) if r["geo"] else None,
            "on": on, "state": s["state"] if s else "wait" if r["active"] else "off", "source": s["source"] if s else 0, "since": int(s["since"]) if on else 0,
            "error": say(s["error"]) if s else "", "checks": [say(x) for x in (s or {}).get("sources") or []],
            "levels": [{"q": l["q"], "fps": l["fps"], "avg": round(l.get("avg") or 0, -5), "copy": l["copy"]} for l in s["levels"]] if s else [], "info": s.get("info") if s else None, "asis": bool(r["asis"]), "slow": bool(on and s.get("slow")), "record": bool(r["record"]), "door": channel_door(r),
            "list": json.loads(r["playlist"] or '{"items": []}') if any(x["url"] == "list" for x in json.loads(r["sources"])) else None,
            "pushes": [dict(push.shown(x), **channel_push(x, s if on else None)) for x in json.loads(r["pushes"] or "[]")],
            "now": s.get("now") if on else None, "next": (s.get("next") or [])[:30] if on else [],
            "inbox": dict(s["inbox"], error=say(s["inbox"]["error"])) if s and s.get("inbox") else {"error": "" if ingest.here() else say(ingest.NOT_HERE), "said": "", "refused": None},
            "rec": s.get("rec") if s and r["record"] else None, "full": bool(s and r["record"] and s.get("full")),
            "poster": channel_poster(r, hours) if on or r["cover"] else "",
            "event": talk.read(r),
            "guests": {"error": say(s["guests"]["error"]) if s and s.get("guests") else "" if kit.here() else say(kit.NOT_HERE)} if kit.wants(r) else None}


def channel_fields(d, row=None):
    """Paneldan kelgan maydonlar tekshirilib, bazaga yoziladigan holda qaytadi. Xato bo'lsa, ValueError."""
    out = {}
    if "title" in d or not row:
        out["title"] = str(d.get("title") or "").strip()[:200]
        if not out["title"]:
            raise ValueError("The title must not be empty.")
    if "sources" in d or not row:
        out["sources"] = json.dumps(live.clean(d.get("sources")))
        if ingest.wants(out) and not (row and row["key"]):
            out["key"] = ingest.new_key()
    if "qualities" in d or not row:
        out["qualities"] = json.dumps(sorted({int(q) for q in d.get("qualities") or [] if q in QUALITIES}, reverse=True))
    if "back" in d or not row:
        out["back"] = int(d.get("back") or 0)
        if out["back"] not in live.BACK:
            raise ValueError("Wrong value.")
    if "geo" in d:
        out["geo"] = json.dumps(geo.check(d["geo"], bool(geo.base()))) if d["geo"] else ""
    if "record" in d:
        out["record"] = int(bool(d["record"]))
    if "pushes" in d:
        out["pushes"] = json.dumps(push.clean(d["pushes"], json.loads(row["pushes"] or "[]") if row else []))
    if "list" in d:
        out["playlist"] = schedule.clean(g.db, d["list"])
    if "asis" in d:
        out["asis"] = int(bool(d["asis"]))
    if "active" in d:
        out["active"] = int(bool(d["active"]))
    if "event" in d:
        out["event"] = json.dumps(talk.clean(d["event"], talk.read(row) if row else None))
    return out


def live_on():
    """Efir bo'limi yoqilganmi. Kanali bor server doim yoqiq hisoblanadi: dasturi keyingi yangilanishda qaytadan o'rnatiladi."""
    return c.get_settings(g.db)["live_on"] is True or c.live_used(g.db)


@app.route("/api/live", methods=["GET", "POST"])
@admin_api
def live_section():
    """Efir bo'limini yoqish: root xizmati dasturini yuklab oladi, portlarini ochadi va xizmatni ishga tushiradi."""
    if request.method == "POST" and not live_on() and root_job("live", 900)["state"] != "running":
        ask_root("live", "yoq\n")
    return jsonify(on=live_on(), job=root_job("live", 900))


@app.route("/api/channels", methods=["POST"])
@admin_api
def channel_new():
    if not live_on():
        return bad("Turn on the live section first.", 409)
    try:
        new = channel_fields(body())
    except (ValueError, TypeError) as e:
        return bad(str(e))
    new.update(id=c.new_id(), created=time.time())
    g.db.execute("INSERT INTO channels(%s) VALUES(%s)" % (",".join(new), ",".join("?" * len(new))), list(new.values()))
    return jsonify(channel_json(channel_row(new["id"]), {}))


@app.route("/api/channels/<cid>", methods=["PATCH", "DELETE"])
@admin_api
def channel_edit(cid):
    row = channel_row(cid)
    if not row:
        abort(404)
    if request.method == "DELETE":
        g.db.execute("DELETE FROM channels WHERE id=?", (cid,))
        talk.forget(g.db, cid)
        forget_stats(cid)
        shutil.rmtree(os.path.join(c.HLS, cid), ignore_errors=True)
        return jsonify(ok=True)
    try:
        new = channel_fields(body(), row)
    except (ValueError, TypeError) as e:
        return bad(str(e))
    # Papkasi boshqacha tuziladigan bo'lsa, versiyasi ham yangi: node'lar keshidagi eskisi bilan aralashmaydi
    if any(k in new and new[k] != row[k] for k in ("qualities", "back", "asis")) or new.get("active") and not row["active"]:
        new["version"] = row["version"] + 1
    if new:
        g.db.execute("UPDATE channels SET %s WHERE id=?" % ",".join(k + "=?" for k in new), (*new.values(), cid))
    return jsonify(channel_json(channel_row(cid), live.state()))


@app.route("/api/channels/<cid>/key", methods=["POST"])
@admin_api
def channel_key(cid):
    """Yangi kalit: eskisini bilganlar endi efirga chiqa olmaydi."""
    if not channel_row(cid):
        abort(404)
    g.db.execute("UPDATE channels SET key=? WHERE id=?", (ingest.new_key(), cid))
    return jsonify(channel_json(channel_row(cid), live.state()))


# ---- vebinar: panel tomoni ------------------------------------------------------------

@app.route("/api/channels/<cid>/talk")
@admin_api
def talk_panel(cid):
    if not channel_row(cid):
        abort(404)
    return jsonify(talk.all_for_panel(g.db, cid))


@app.route("/api/channels/<cid>/talk", methods=["POST"])
@admin_api
def talk_do(cid):
    """Bitta amal: xabarni yashirish, javob berildi deb belgilash, yozganni bloklash, qo'lni tushirish, hammasini tozalash,
    so'rovnoma qo'shish, ochish-yopish yoki o'chirish."""
    if not channel_row(cid):
        abort(404)
    d = body()
    try:
        act = d.get("do")
        if act == "mark":
            talk.mark(g.db, cid, int(d.get("id") or 0), d.get("state", ""))
        elif act == "ban":
            talk.ban(g.db, cid, int(d.get("id") or 0))
        elif act == "lower":
            talk.lower(g.db, cid, str(d.get("who") or ""))
        elif act == "invite":
            if not talk.read(channel_row(cid))["guests"]:
                return bad("Turn on guests first.")
            talk.invite(g.db, cid, str(d.get("who") or ""))
        elif act == "clear":
            talk.clear(g.db, cid)
        elif act == "poll":
            talk.new_poll(g.db, cid, d.get("question"), d.get("options"))
        elif act == "open":
            talk.set_poll(g.db, cid, int(d.get("id") or 0), d.get("open"))
        elif act == "drop":
            talk.drop_poll(g.db, cid, int(d.get("id") or 0))
        elif act == "say":
            talk.host_say(g.db, cid, d.get("text"))
        elif act == "answer":
            talk.answer(g.db, cid, int(d.get("id") or 0), d.get("text"))
        elif act == "finish":
            talk.finish(g.db, cid)
        elif act == "fresh":
            talk.fresh(g.db, cid)
        else:
            return bad("Wrong value.")
    except (ValueError, TypeError) as e:
        return bad(str(e))
    except LookupError as e:
        return bad(str(e), 404)
    return jsonify(talk.all_for_panel(g.db, cid))


@app.route("/api/channels/<cid>/cover", methods=["PUT", "DELETE"])
@admin_api
def channel_cover(cid):
    row, folder = channel_row(cid), os.path.join(c.HLS, cid)
    if not row:
        abort(404)
    if request.method == "DELETE":
        g.db.execute("UPDATE channels SET cover=0 WHERE id=?", (cid,))
        shutil.rmtree(folder, ignore_errors=True)
        return jsonify(ok=True)
    os.makedirs(folder, exist_ok=True)
    error = save_picture(os.path.join(folder, "cover.jpg"))
    if error:
        return bad(error)
    g.db.execute("UPDATE channels SET cover=? WHERE id=?", (max(int(time.time()), row["cover"] + 1), cid))
    return jsonify(ok=True)


@app.route("/api/channels/check", methods=["POST"])
@admin_api
def channel_check():
    """Manba ochiladimi va ichida nima bor: saqlashdan oldin tekshirib ko'rish uchun."""
    try:
        info = live.look(live.clean([body()])[0], 20)
    except (ValueError, live.Bad) as e:
        return bad(str(e))
    return jsonify(**{k: info[k] for k in ("codec", "w", "h", "fps", "acodec", "ch")}, q=live.worker.nominal(info["w"], info["h"]), copy=live.ready(info))


@app.route("/api/domains", methods=["POST"])
@admin_api
def domain_add():
    d = c.clean_domain(body().get("domain"))
    if not d:
        return bad("Write the domain like this: example.com")
    g.db.execute("INSERT OR IGNORE INTO domains(domain,created) VALUES(?,?)", (d, time.time()))
    return jsonify(domain=d)


@app.route("/api/domains/<domain>", methods=["DELETE"])
@admin_api
def domain_del(domain):
    g.db.execute("DELETE FROM domains WHERE domain=?", (domain,))
    return jsonify(ok=True)


# ---- serverning o'z domeni --------------------------------------------------
# Panel root huquqisiz ishlaydi. U domenni faylga yozadi, tasma-domain xizmati
# (root) uni qayta tekshiradi, SSL sertifikat oladi va nginx'ni sozlaydi.



server_ip = c.server_ip


def server_info():
    return {"domain": os.environ.get("TASMA_DOMAIN", ""), "https": os.environ.get("TASMA_HTTPS") == "1",
            "video": os.environ.get("TASMA_VIDEO_DOMAIN", ""), "video_https": os.environ.get("TASMA_VIDEO_HTTPS") == "1",
            "old": [d for d in os.environ.get("TASMA_OLD_DOMAINS", "").split(",") if d], "ip": server_ip()}


def root_job(name, limit):
    """Root xizmatiga berilgan topshiriq holati: domain yoki update."""
    if os.path.exists(os.path.join(c.DATA, name + ".request")):
        return {"state": "running", "at": time.time()}
    try:
        with open(os.path.join(c.RUN, name + ".json"), encoding="utf-8") as f:
            job = json.load(f)
    except (OSError, ValueError):
        return {"state": "none", "at": 0}
    if job.get("state") == "running" and job.get("at", 0) < time.time() - limit:
        job["state"] = "none"
    job["message"] = say(job.get("message"))
    return job


def domain_job():
    return root_job("domain", 600)


def ask_root(name, text):
    path = os.path.join(c.DATA, name + ".request")
    with open(path + ".new", "w") as f:
        f.write(text)
    os.replace(path + ".new", path)


@app.route("/api/server", methods=["GET", "POST"])
@admin_api
def server_domain():
    if request.method == "GET":
        return jsonify(job=domain_job(), server=server_info())
    d = c.clean_domain(body().get("domain"), keep_www=True)
    if not d or re.fullmatch(r"[\d.]+|localhost", d):
        return bad("Write the domain like this: panel.example.com")
    kind = "video" if body().get("kind") == "video" else "panel"
    email = str(body().get("email") or "").strip()
    if email and not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", email):
        return bad("The email is written incorrectly.")
    now = server_info()
    if (now["https"] and now["domain"] == d) or (now["video_https"] and now["video"] == d):
        return bad("This domain is already connected.")
    if kind == "video" and not now["https"]:
        return bad("First connect the panel domain.")
    if g.db.execute("SELECT 1 FROM nodes WHERE url=?", ("https://" + d,)).fetchone():
        return bad("This domain is used by a node server.")
    if domain_job()["state"] == "running":
        return bad("A domain is being connected. Wait for it to finish.", 409)
    try:
        socket.getaddrinfo(d, 80, type=socket.SOCK_STREAM)
    except OSError:
        return bad("No DNS record found for %s. Add an A record%s. A new record starts working in 10–30 minutes."
                   % (d, " (value %s)" % now["ip"] if now["ip"] else ""))
    ask_root("domain", "%s\n%s\n%s\n" % (d, email, kind))
    return jsonify(domain=d)


# ---- yangilash ---------------------------------------------------------------

REF = os.environ.get("TASMA_REF") or "main"
RAW = "https://raw.githubusercontent.com/okebrat/Tasma/%s/" % REF


NOTES = "CHANGELOG%s.md"                                       # "" inglizcha, qolganlari ".ru" kabi


def fetch(url):
    with urllib.request.urlopen(url, timeout=8) as r:
        return r.read(200000).decode("utf-8", "replace")


def changes(text):
    """CHANGELOG matni -> {versiya: [o'zgarishlar]}"""
    out = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, rest = part.partition("\n")
        out[c.version_key(head)] = [l[2:].strip() for l in rest.splitlines() if l.startswith("- ")]
    return out


def new_notes(text, have, own=""):
    """Hozirgi versiyadan keyingi o'zgarishlar. own: panel tilidagi ro'yxat, unda yo'q versiya inglizcha ko'rsatiladi."""
    mine = changes(own)
    return [l for v, lines in changes(text).items() if v > c.version_key(have) for l in mine.get(v) or lines][:30]


def own_notes(lang):
    try:
        return fetch(RAW + NOTES % ("." + lang)) if lang != "en" else ""
    except (OSError, ValueError):                             # tarjimasi hali yo'q yoki ochilmadi: inglizchasi yetadi
        return ""


@app.route("/api/update", methods=["GET", "POST"])
@admin_api
def update():
    have, now = c.app_version(), time.time()
    seen = c.get_settings(g.db)["update_check"] or {}
    if request.method == "POST":
        if root_job("update", 1800)["state"] == "running":
            return bad("An update is running. Wait for it to finish.", 409)
        ask_root("update", "yangila\n")
        return jsonify(ok=True)
    error, lang = None, tongue()
    known = seen["notes"] if isinstance(seen.get("notes"), dict) else {}
    if request.args.get("fresh") or seen.get("at", 0) < now - 6 * 3600 or seen.get("have") != have or known and lang not in known:
        try:
            latest = fetch(RAW + "app/VERSION").strip()
            if not c.version_key(latest):
                raise ValueError(latest)
            newer = c.version_key(latest) > c.version_key(have)
            text = fetch(RAW + NOTES % "") if newer else ""
            known = {"en": new_notes(text, have), lang: new_notes(text, have, own_notes(lang))} if newer else {}
            seen = {"at": now, "have": have, "latest": latest, "notes": known}
            c.set_setting(g.db, "update_check", seen)
        except (OSError, ValueError):
            error = "Could not check GitHub for a new version. Try again a little later."
    latest = seen.get("latest") or have
    return jsonify(version=have, latest=latest, newer=c.version_key(latest) > c.version_key(have),
                   notes=known.get(lang) or known.get("en") or [], checked=seen.get("at"), error=say(error), job=root_job("update", 1800))


# ---- node serverlar ------------------------------------------------------------

def main_url():
    s = server_info()
    return "https://" + s["domain"] if s["https"] and s["domain"] else \
        ("http://" + request.host if cluster.DEV else "")


def node_row(nid):
    n = g.db.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone()
    if not n:
        abort(404)
    return n


def node_command(n):
    domain = urlsplit(n["url"]).netloc
    return cluster.node_command(RAW, REF, main_url(), cluster.new_join(g.db, n["id"]), domain)


@app.route("/api/nodes", methods=["GET", "POST"])
@admin_api
def nodes():
    now = time.time()
    if request.method == "POST":
        if not main_url():
            return bad("First connect the panel server’s domain under “Domains”: servers talk to it over HTTPS.")
        d = body()
        domain = c.clean_domain(d.get("domain"), keep_www=True)
        if not domain or re.fullmatch(r"[\d.]+|localhost", domain):
            return bad("Each server needs its own domain, for example n1.example.com")
        url = "https://" + domain
        if domain in (server_info()["domain"], server_info()["video"]) or g.db.execute("SELECT 1 FROM nodes WHERE url=?", (url,)).fetchone():
            return bad("This domain is taken. Each server must have its own.")
        nid = c.new_id()                                      # tezligi so'ralmaydi: ulangach, boshqa server o'lchaydi
        g.db.execute("INSERT INTO nodes(id,name,url,created) VALUES(?,?,?,?)", (nid, domain, url, now))
        return jsonify(id=nid, command=node_command(node_row(nid)))
    st, live = c.get_settings(g.db), live_stats() or {}
    counts = {}
    for r in g.db.execute("SELECT node_id, state, COUNT(*) n, SUM(k.progress) p, MAX(error) e FROM copies k GROUP BY node_id, state"):
        counts.setdefault(r["node_id"], {})[r["state"]] = [r["n"], r["p"] or 0, r["e"]]
    unhappy, found, see = cluster.complaints(g.db, now, cluster.CROWD), cluster.marks(g.db), cluster.picture(g.db, now)
    out, mine = [], see("main", live.get("main") or {})

    def speeds(sid, cap, own):                                # server tezligi haqida panelda ko'rinadigan hamma narsa
        m = found.get(sid) or {}
        return {"real": cap, "limit": own.get("limit") or 0, "strain": bool(own.get("strain")), "far": cluster.far(sid, own, unhappy),
                "measured": own.get("measured") or 0, "measured_at": m.get("v_at", 0), "speed": m.get("speed", 0), "missed": bool(m.get("missed")), "checking": "want:" + sid in found}
    for n in g.db.execute("SELECT * FROM nodes ORDER BY created"):
        info, k = cluster.loads(n["info"], {}), counts.get(n["id"], {})
        up = cluster.online(n, now)
        own = see(n["id"], cluster.loads(n["live"], {})) if up else {}
        out.append({"id": n["id"], **speeds(n["id"], cluster.capacity(n["cap"], own), own), "name": n["name"], "domain": urlsplit(n["url"]).netloc, "capacity": n["cap"],
                    "state": n["state"], "seen": n["seen"], "online": up, "heard": n["seen"] > now - cluster.FRESH,
                    "https": bool(info.get("https")), "version": info.get("version", ""), "disk": info.get("disk") or {},
                    "load": info.get("load") if n["seen"] > now - cluster.FRESH else None,
                    "live": {k: own.get(k) or 0 for k in ("viewers", "bps", "tx", "rx")} if up else None,
                    "ready": k.get("ready", [0])[0], "coming": k.get("wait", [0])[0] + k.get("copy", [0])[0],
                    "progress": k.get("copy", [0, 0])[1], "failed": k.get("error", [0])[0],
                    "error": say(k.get("error", [0, 0, None])[2]), "sole": cluster.sole(g.db, n["id"])})
    here = g.db.execute("SELECT COUNT(*) n, COALESCE(SUM(local),0) l, COALESCE(SUM(local*hls_size),0) size FROM videos WHERE version>0").fetchone()
    back, room = cluster.returning(g.db)
    pull = live.get("pull") or {}
    row = pull and g.db.execute("SELECT v.title, s.title series, e.season, e.episode FROM videos v LEFT JOIN episodes e ON e.video_id=v.id LEFT JOIN series s ON s.id=e.series_id WHERE v.id=?", (pull["id"],)).fetchone()
    pull = {"title": say("%s, season %d episode %d") % (row["series"], row["season"], row["episode"]) if row["series"] else row["title"], "part": pull["part"]} if row else None
    return jsonify(nodes=out, main={"live": mine if live.get("main") else None, **speeds("main", cluster.main_capacity(st, mine), mine), "load": live.get("load"), "videos": here["l"], "all": here["n"], "role": st["main_role"],
                                    "capacity": 0 if mine.get("measured") else st["channel_mbps"], "alone": not any(n["online"] and c.version_key(n["version"]) >= cluster.CHECKS for n in out)}, copies=st["copies"], ready=bool(main_url()), now=now,
                   store={"here": here["size"], "back": back, "away": here["n"] - here["l"], "room": max(0, room), "pull": pull})


@app.route("/api/nodes/<nid>", methods=["PATCH", "DELETE"])
@admin_api
def node_edit(nid):
    n = node_row(nid)
    if request.method == "DELETE":
        left = cluster.sole(g.db, nid)
        if left and request.args.get("force") != "1":
            return jsonify(error=say("%d videos are only on this server." % left), sole=left), 409
        g.db.execute("DELETE FROM nodes WHERE id=?", (nid,))
        g.db.execute("DELETE FROM checks WHERE node IN (?,?)", (nid, "want:" + nid))
        return jsonify(ok=True)
    d = body()
    if "name" in d:
        g.db.execute("UPDATE nodes SET name=? WHERE id=?", (str(d["name"]).strip()[:60] or urlsplit(n["url"]).netloc, nid))
    if "capacity" in d:
        if not re.fullmatch(r"\d{0,7}", str(d["capacity"] or "")):
            return bad("Write the limit in Mbit/s, for example 500. Leave it empty if not needed.")
        g.db.execute("UPDATE nodes SET cap=? WHERE id=?", (int(d["capacity"] or 0), nid))
    if "state" in d:
        if d["state"] not in ("active", "paused", "drain") or n["state"] == "new":
            return bad("The server is not connected yet.")
        g.db.execute("UPDATE nodes SET state=? WHERE id=?", (d["state"], nid))
    return jsonify(ok=True)


@app.route("/api/nodes/<nid>/measure", methods=["POST"])
@admin_api
def node_measure(nid):
    """Server tezligini hozir o'lchash: boshqa server undan ikki soniya fayl oladi (probe.py)."""
    now, nodes = time.time(), g.db.execute("SELECT * FROM nodes WHERE state!='new'").fetchall()
    ups = [n for n in nodes if cluster.online(n, now)]
    if nid != "main" and not any(n["id"] == nid for n in ups):
        node_row(nid)
        return bad("The server is down now.")
    if nid == "main" and not any(cluster.can_check(n) for n in ups):
        return bad("The panel server is measured by another server. An updated server must be connected first.")
    if not probe.subject(g.db, nid):
        return bad("To measure, this server needs at least one finished video.")
    probe.put(g.db, "want:" + nid, now)
    return jsonify(ok=True)


@app.route("/api/nodes/<nid>/videos")
@admin_api
def node_videos(nid):
    """Shu serverdagi hamma video: ko'chirilayotgani, navbatdagisi, xatosi, tayyori va ko'chirish to'xtatilganlari."""
    node_row(nid)
    rows = g.db.execute(
        "SELECT v.id, v.title, v.hls_size, v.hold, k.state, k.progress, k.error, e.season, e.episode, s.title series FROM videos v "
        "LEFT JOIN copies k ON k.video_id=v.id AND k.node_id=? LEFT JOIN episodes e ON e.video_id=v.id LEFT JOIN series s ON s.id=e.series_id "
        "WHERE v.version>0 AND v.replaces='' AND (k.state IS NOT NULL OR v.hold=1) GROUP BY v.id ORDER BY s.title, e.season, e.episode, v.title", (nid,))
    return jsonify(videos=[{"id": r["id"], "title": r["title"], "size": r["hls_size"], "hold": bool(r["hold"]), "state": r["state"], "progress": r["progress"] or 0,
                            "error": say(r["error"]), "part": say("%s, season %d episode %d") % (r["series"], r["season"], r["episode"]) if r["series"] else ""} for r in rows])


@app.route("/api/copies", methods=["POST"])
@admin_api
def copies_all():
    """Hozir ko'chirilayotgan hamma videoni to'xtatadi yoki to'xtatilganlarini qayta yoqadi."""
    if body().get("hold"):
        n = g.db.execute("UPDATE videos SET hold=1 WHERE id IN (SELECT video_id FROM copies WHERE state<>'ready')").rowcount
        g.db.execute("DELETE FROM copies WHERE state<>'ready' AND video_id IN (SELECT id FROM videos WHERE hold=1)")
    else:
        n = g.db.execute("UPDATE videos SET hold=0 WHERE hold=1").rowcount
    return jsonify(count=n)


@app.route("/api/nodes/<nid>/command", methods=["POST"])
@admin_api
def node_rejoin(nid):
    return jsonify(command=node_command(node_row(nid)))


@app.route("/api/videos/<vid>/copies")
@admin_api
def video_copies(vid):
    v = video_row(vid)
    rows = g.db.execute("SELECT k.*, n.name, n.seen FROM copies k JOIN nodes n ON n.id=k.node_id WHERE k.video_id=? ORDER BY n.created", (vid,))
    return jsonify(local=bool(v["local"]), hold=bool(v["hold"]), nodes=g.db.execute("SELECT COUNT(*) FROM nodes").fetchone()[0], copies=[
        {"name": r["name"], "state": r["state"], "progress": r["progress"], "error": say(r["error"])} for r in rows])


@app.route("/api/videos/<vid>/copies", methods=["POST"])
@admin_api
def copies_hold(vid):
    """Boshqa serverlarga ko'chirishni to'xtatadi yoki qayta yoqadi. Tayyor nusxalarga tegilmaydi."""
    video_row(vid)
    hold = bool(body().get("hold"))
    g.db.execute("UPDATE videos SET hold=? WHERE id=?", (int(hold), vid))
    if hold:
        g.db.execute("DELETE FROM copies WHERE video_id=? AND state<>'ready'", (vid,))
    return jsonify(ok=True)


@app.route("/api/node/join", methods=["POST"])
def node_join():
    r = cluster.join(g.db, body().get("token"))
    if not r:
        return bad("The command has expired or was already used. Get a new one in the panel.", 403)
    return jsonify(r)


def node_api(fn):
    @wraps(fn)
    def inner(*a, **kw):
        n = cluster.auth(g.db, request.headers.get("Authorization"))
        return fn(n, *a, **kw) if n else bad("This server has been removed from the panel.", 401)
    return inner


@app.route("/api/node/sync", methods=["POST"])
@node_api
def node_sync(n):
    d = body()
    want, seq = cluster.ingest(g.db, n, d)
    job, done = cluster.marks(g.db).get("ask") or {}, d.get("probed")
    if job.get("by") != n["id"] or job["at"] < time.time() - 30:
        job = {}
    elif isinstance(done, dict) and done.get("id") == job["id"]:
        v = done.get("v")
        probe.put(g.db, "answer", {"id": job["id"], "v": None if v is None else cluster.number(v)})
        job = {}
    s = server_info()                         # panel domeni almashsa, node yo'qolib qolmasin
    panels = [main_url()] + ["https://" + d for d in [s["video"] if s["video_https"] else ""] + s["old"] if d]
    # Panel serverini tekshirish topshirig'i: node undan bo'laklar olib ko'rib, tezligini keyingi muloqotda aytadi
    check = {"id": job["id"], "enough": job["enough"], "base": main_url() + c.hls_base(job["vid"], job["ver"], 1, probe.WHO)} if job and main_url() else None
    return jsonify(want=want, seq=seq, app=c.app_version(), panels=[p for p in panels if p], probe=check, vault=vault.note() or None, p2p=c.get_settings(g.db)["p2p"]["on"])


@app.route("/api/node/vault")
@node_api
def node_vault(n):
    """Bazaning kunlik zaxirasi: node uni o'zida saqlab turadi."""
    if not vault.note():
        return bad("No backup has been made yet.", 404)
    return send_file(vault.FILE, mimetype="application/gzip", conditional=False, max_age=0)


@app.route("/api/vault", methods=["POST"])
@admin_api
def vault_now():
    if not any(cluster.online(n) and vault.able(n) for n in g.db.execute("SELECT * FROM nodes")):
        return bad("The backup is kept on another server. No server is working now.")
    os.makedirs(vault.DIR, mode=0o700, exist_ok=True)
    c.write_text(vault.ASK, "")
    return jsonify(ok=True)


def vault_state():
    """Zaxira qachon olingan va qaysi serverlarga yetib borgan."""
    d = vault.note()
    nodes = g.db.execute("SELECT name, info FROM nodes ORDER BY created").fetchall()
    return {"at": d.get("at", 0), "size": d.get("size", 0), "asked": os.path.exists(vault.ASK), "possible": any(vault.able(n) for n in nodes),
            "nodes": [n["name"] for n in nodes if d and cluster.loads(n["info"], {}).get("vault") == d["id"]]}


@app.route("/api/node/source/<vid>")
@node_api
def node_source(n, vid):
    out = cluster.source(g.db, vid, n["id"], main_url(), c.get_settings(g.db), request.args.get("not"))
    return jsonify(out) if out else bad("There is no such video.", 404)


# ---- statistika --------------------------------------------------------------

RANGES = {"1h": (3600, 60), "24h": (86400, 900), "7d": (7 * 86400, 7200), "30d": (30 * 86400, 21600)}


def live_stats():
    try:
        with open(os.path.join(c.RUN_STATS, "live.json")) as f:
            d = json.load(f)
        if d["at"] > time.time() - 15:
            return d
    except (OSError, ValueError, KeyError):
        pass
    return None


@app.route("/api/stats")
@admin_api
def stats():
    day = {r["vid"]: [r["b"], r["p"], r["n"]] for r in g.db.execute(
        "SELECT vid, SUM(bytes) b, MAX(viewers) p, SUM(views) n FROM stats_video WHERE t>? GROUP BY vid",
        (time.time() - 86400,))}
    views = {r[0]: r[1] for r in g.db.execute("SELECT vid, SUM(n) FROM (SELECT vid, SUM(views) n FROM stats_video GROUP BY vid "
                                              "UNION ALL SELECT vid, views FROM stats_past) GROUP BY vid")}
    st, ns = c.get_settings(g.db), g.db.execute("SELECT * FROM nodes WHERE state='active'").fetchall()
    now = live_stats()
    see = cluster.picture(g.db, time.time(), ns)
    parts = [(cluster.capacity(n["cap"], x), n["cap"] or x.get("measured")) for n in ns if cluster.online(n) for x in [see(n["id"], cluster.loads(n["live"], {}))]]
    mine = see("main", (now or {}).get("main") or {})
    if not parts or st["main_role"] == "stream":
        parts.append((cluster.main_capacity(st, mine), st["channel_mbps"] or mine.get("measured")))
    # Birortasining tezligi hali noma'lum bo'lsa, foiz ko'rsatilmaydi: taxminiy raqam chalg'itardi
    cap = sum(p[0] for p in parts) if all(p[1] for p in parts) else 0
    return jsonify(live=now, day=day, views=views, capacity=round(cap / 1e6), nodes=len(ns))


@app.route("/api/stats/history")
@admin_api
def stats_history():
    name = request.args.get("range")
    span, step = RANGES.get(name) or RANGES["24h"]
    vid = request.args.get("id")              # video yoki "s:serial"; bo'lmasa, butun server
    now = int(time.time())
    if vid:
        step = max(step, 3600)                # kontent bo'yicha soatlik yozuvlar
    first = (now - span) // step * step + step
    # Nuqta oraliqdagi eng band daqiqani ko'rsatadi (bitta videoda eng band soatni: u soatlab yoziladi), shuning uchun eng yuqori raqam davr uzaygani
    # bilan kichraymaydi. Hali tugamagan soat bazaga yozilgan daqiqasigacha hisoblanadi: joriy daqiqa unga trafiksiz vaqt bo'lib qo'shilmaydi
    saved = min(now, (g.db.execute("SELECT MAX(t) FROM stats_total").fetchone()[0] or now) + 60)
    rows = g.db.execute(
        "SELECT t/?*? b, SUM(bytes) bytes, MAX(bytes*8.0/MAX(60,MIN(?,?-t))) bps, MAX(viewers) viewers FROM %s WHERE t>=? %s GROUP BY b"
        % (("stats_video", "AND vid=?") if vid else ("stats_total", "")), (step, step, 3600 if vid else 60, saved, first, *([vid] if vid else [])))
    got = {r["b"]: r for r in rows}
    out = []
    for t in range(first, now + 1, step):
        r = got.get(t)
        out.append([t, int(r["bps"]) if r else 0, r["viewers"] if r else 0, r["bytes"] if r else 0])
    if len(out) > 1 and now - out[-1][0] < 120:
        out.pop()                             # yangi boshlangan oraliq hali bazaga yozilmagan
    return jsonify(step=step, points=out)


def check_ads(new, old):
    """Reklama sozlamalari: faqat yuborilgan bo'lim o'zgaradi. Xato bo'lsa, ValueError tushunarli matn bilan."""
    if not isinstance(new, dict):
        raise ValueError("The ad settings are wrong.")
    out = json.loads(json.dumps(old))

    def number(v, name, lo, hi):
        v = str(v if v is not None else "").strip() or "0"
        if not re.fullmatch(r"[0-9]{1,12}", v) or not lo <= int(v) <= hi:
            raise ValueError("“%s”: enter a number from %d to %d." % (name, lo, hi) if hi < 10000 else "Enter only digits in “%s”." % name)
        return int(v)

    y = new.get("yandex")
    if isinstance(y, dict):
        page, blocks = str(y.get("page") or "").strip(), {}
        m = re.fullmatch(r"R-[A-Z]+-(\d+)(?:-\d+)?", page, re.I)
        if m:
            page = m.group(1)
        for key, name in (("pre", "Blok ID"), ("mid", "Block ID for ads during the film")):
            v = str(y.get(key) or "").strip()
            m = re.fullmatch(r"R-[A-Z]+-(\d+)-(\d+)", v, re.I)          # kabinetdagi to'liq ko'rinishi: R-V-123456-1
            if m:
                if page not in ("", "0", m.group(1)):
                    raise ValueError("“%s” belongs to another Page ID: %s." % (name, m.group(1)))
                page, v = m.groups()
            blocks[key] = number(v, name, 0, 10 ** 9)
        out["yandex"] = {"on": bool(y.get("on")), "page": number(page, "Page ID", 0, 10 ** 12), "category": number(y.get("category"), "Kategoriya", 0, 10 ** 9),
                         "every": number(y.get("every"), "During the film, every how many minutes", 0, 180), **blocks}
        if out["yandex"]["on"] and not out["yandex"]["page"]:
            raise ValueError("Enter the Page ID (partnerId) to turn on Yandex ads.")
    v = new.get("vast")
    if isinstance(v, dict):
        url = str(v.get("url") or "").strip()
        if url and (len(url) > 3000 or not re.fullmatch(r"https://[^\s\"'<>]+", url)):
            raise ValueError("The VAST link must start with https:// and contain no spaces.")
        out["vast"] = {"on": bool(v.get("on")), "url": url, "pre": number(v.get("pre"), "How many before the film", 0, 4), "mid": number(v.get("mid"), "How many more during the film", 0, 10)}
        if out["vast"]["on"] and not url:
            raise ValueError("Enter the link to turn on VAST ads.")
        if out["vast"]["on"] and not out["vast"]["pre"] + out["vast"]["mid"]:
            raise ValueError("A VAST ad must play at least once, before or during the film.")
    if "gap" in new:
        out["gap"] = number(new["gap"], "Time between ads, seconds", 5, 7200)
    return out


def guest():
    """Player Yandex qidiruvining natijalarida ochilganmi? Faqat sozlamada ruxsat berilgan bo'lsa."""
    st = c.get_settings(g.db)["search"]
    return st["on"] and st["yandex"] and seo.yandex(host_of(request.headers.get("Referer") or ""))


def player_ads():
    """Playerga beriladigan reklama: faqat yoqilganlari. Panelda chiqmaydi, u yerda "Tekshirib ko'rish" bilan sinaladi."""
    if robot():                                   # robotga ko'rsatilgan reklama tarmoqda yolg'on ko'rish bo'lib hisoblanardi
        return {}
    test = request.args.get("reklama") if is_admin() else None
    if is_admin() and test not in ("yandex", "vast", "hammasi"):
        return {}
    ads, out = c.get_settings(g.db)["ads"], {}
    for kind, need in (("yandex", "page"), ("vast", "url")):
        if ads[kind][need] and (test == kind or test in (None, "hammasi") and ads[kind]["on"]):
            out[kind] = {k: x for k, x in ads[kind].items() if k != "on"}
    if test == "vast" and out:
        out["vast"]["pre"] = 1                # bittasi tekshiriladi, ketma-ketlik "hammasi" bilan ko'riladi
    return {"roll": dict(out, gap=ads["gap"], few=bool(guest())), "test": bool(test)} if out else {}


def player_extra():
    """Reklama va burchakdagi yozuv: o'z matni bo'lmasa, player ochilgan saytning nomi."""
    st = c.get_settings(g.db)
    out, mark = player_ads(), st["mark"]
    out["look"], out["lang"], out["t"] = st["look"], tongue(), i18n.player_book(tongue())
    if guest():                                   # Yandex talabi: keyingi videoga o'zi o'tmaydi, holatini sahifaga xabar qiladi
        out["guest"], out["look"] = True, dict(st["look"], next=False)
    if st["p2p"]["on"] and not guest() and not robot():
        out["p2p"] = True
    out["tech"] = st["tech"] or is_admin()        # panelda ochilganda doim: egasi uni yoqmasdan ham ko'ra oladi
    if mark["on"] and not is_admin():             # yozuv nusxa qayerdan olinganini bildiradi: panelda uni faqat egasi ko'rardi
        first = g.db.execute("SELECT domain FROM domains ORDER BY domain").fetchone()      # manzil kelmasa
        out["mark"] = mark["text"] or c.allowed_site(g.db, host_of(request.headers.get("Referer") or "")) or (first["domain"] if first else own_host())
    return out


def check_look(d):
    """Ranglar player sahifasiga yoziladi, shuning uchun faqat #rrggbb o'tadi."""
    out = {k: str(d[k]).lower() for k in ("accent", "btn", "text", "bg")}
    if d["skin"] not in c.LOOKS or d["title"] not in ("on", "full", "off") or not all(re.fullmatch(r"#[0-9a-f]{6}", x) for x in out.values()):
        raise ValueError
    out.update(skin=d["skin"], title=d["title"], arrows=bool(d["arrows"]), next=bool(d["next"]), alpha=int(d["alpha"]), round=int(d["round"]))
    if not 0 <= out["alpha"] <= 100 or not 0 <= out["round"] <= 24:
        raise ValueError
    return out


@app.route("/korinish/<kind>")
def look_demo(kind):
    """Paneldagi namuna: haqiqiy playerning o'zi, faqat videosiz."""
    if not is_admin() or kind not in ("serial", "film"):
        abort(404)
    names = {2: say("The road begins"), 3: say("A long winter in the village beyond the mountain and its unexpected guests"), 5: say("The return")}      # uzun nom ham sig'ishi ko'rinib tursin
    scene = lambda e: "data:image/svg+xml," + quote(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 9'><path fill='hsl(%d 45%% 62%%)' d='M0 0h16v9H0z'/><circle cx='%d' cy='3' r='1.2' fill='#ffd9a0'/>"
        "<path fill='#2f5361' d='M0 5l16 3v1H0z'/><path fill='#1d3340' d='M16 4L0 8v1h16z'/></svg>" % (e * 40, 3 + e % 11))
    items = [{"id": "namuna%d%d" % (s, e), "season": s, "episode": e, "title": names.get(e, "") if s == 2 else "", "duration": 2520 + 60 * e,
              "poster": scene(e)} for s in (1, 2, 3) for e in range(1, 25 if s == 1 else 9)]
    cfg = {"title": say("Series title"), "series": "namuna", "items": items, "start": {"season": 2, "episode": 3}} if kind == "serial" else \
        {"title": say("Film title"), "items": [{"id": "namuna", "title": "", "duration": 6480}]}
    return viewer_page("player.html", title="Tasma", cfg=dict(cfg, token="", demo=True, lang=tongue(), t=i18n.player_book(tongue()), look=c.get_settings(g.db)["look"]))


@app.route("/api/settings", methods=["PATCH"])
@admin_api
def settings_save():
    d = body()
    if "qualities" in d:
        q = quality_list(d["qualities"])
        if q is None:
            return bad("The list of qualities is wrong.")
        c.set_setting(g.db, "qualities", q)
    for k in ("split", "hevc"):
        if k in d:
            c.set_setting(g.db, k, bool(d[k]))
    if "preset" in d:
        if d["preset"] not in PRESETS:
            return bad("Wrong speed selected.")
        c.set_setting(g.db, "preset", d["preset"])
    if "encoder" in d:
        c.set_setting(g.db, "encoder", "cpu" if d["encoder"] == "cpu" else "auto")
    for k in ("lang", "player_lang"):
        if k in d:
            if d[k] not in i18n.LANGS and not (k == "player_lang" and d[k] == "auto"):
                return bad("Wrong language code.")
            c.set_setting(g.db, k, d[k])
    if "default_lang" in d:
        if not re.fullmatch(r"[a-z]{0,3}", str(d["default_lang"])):
            return bad("Wrong language code.")
        c.set_setting(g.db, "default_lang", str(d["default_lang"]))
    if "link_hours" in d:
        try:
            h = int(d["link_hours"])
        except (TypeError, ValueError):
            h = 0
        if not 1 <= h <= 72:
            return bad("The link lifetime must be between 1 and 72 hours.")
        c.set_setting(g.db, "link_hours", h)
    if "channel_mbps" in d:
        try:
            m = int(d["channel_mbps"] or 0)
        except (TypeError, ValueError):
            m = -1
        if not 0 <= m <= 1000000:
            return bad("Write the channel width in Mbit/s, for example 1000.")
        c.set_setting(g.db, "channel_mbps", m)
    if "copies" in d or "main_role" in d:
        st = c.get_settings(g.db)
        n, role = str(d.get("copies", st["copies"])), d.get("main_role", st["main_role"])
        if n not in ("-1", "0", "1", "2", "3"):
            return bad("Wrong number of copies selected.")
        if role not in ("backup", "stream", "none"):
            return bad("Wrong role selected for the panel server.")
        if n == "-1" and role == "none":
            if "main_role" in d:
                return bad("If videos are kept only on the panel server, they cannot be deleted from it.")
            role = "backup"
        if role != "none" and (st["main_role"] == "none" or n == "-1"):      # boshqa serverlardagi videolar panelga qaytadi
            back, room = cluster.returning(g.db)
            if back > room:
                return bad("Not enough space on the panel server’s disk: %.1f GB must come back, %.1f GB is free." % (back / 2 ** 30, max(0, room) / 2 ** 30))
        c.set_setting(g.db, "copies", int(n))
        c.set_setting(g.db, "main_role", role)
    if "ads" in d:
        try:
            c.set_setting(g.db, "ads", check_ads(d["ads"], c.get_settings(g.db)["ads"]))
        except ValueError as e:
            return bad(str(e))
    if "geo" in d:
        try:
            c.set_setting(g.db, "geo", geo.check(d["geo"], bool(geo.base())))
        except ValueError as e:
            return bad(str(e))
    if "search" in d:
        s, old = d["search"] if isinstance(d["search"], dict) else {}, c.get_settings(g.db)["search"]
        c.set_setting(g.db, "search", {k: bool(s.get(k, old[k])) for k in old})
    if "p2p" in d:
        c.set_setting(g.db, "p2p", {"on": bool(d["p2p"].get("on")) if isinstance(d["p2p"], dict) else False})
    if "tech" in d:
        c.set_setting(g.db, "tech", bool(d["tech"]))
    if "mark" in d:
        m = d["mark"] if isinstance(d["mark"], dict) else {}
        c.set_setting(g.db, "mark", {"on": bool(m.get("on")), "text": " ".join(str(m.get("text") or "").split())[:40]})
    if "look" in d:
        try:
            c.set_setting(g.db, "look", check_look(d["look"]))
        except (KeyError, TypeError, ValueError):
            return bad("Wrong player style selected.")
    if "keep_source" in d:
        c.set_setting(g.db, "keep_source", bool(d["keep_source"]))
    return jsonify(ok=True)


@app.route("/api/password", methods=["POST"])
@admin_api
def password_change():
    d = body()
    if not check_password_hash(c.get_settings(g.db)["password"], str(d.get("old") or "")):
        return bad("The current password is wrong.")
    new = str(d.get("new") or "")
    if len(new) < 10:
        return bad("The new password must have at least 10 characters.")
    saved = generate_password_hash(new, method="pbkdf2:sha256")
    c.set_setting(g.db, "password", saved)
    c.set_setting(g.db, "plain_login", request.headers.get("X-Forwarded-Proto") != "https" and viewer_ip() not in ("127.0.0.1", "::1"))
    session["admin"] = saved[-16:]
    return jsonify(ok=True)


# ---- tomoshabin sahifalari --------------------------------------------------

def host_of(url):
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def own_host():
    return host_of("//" + request.host)


def viewer_allowed():
    """Sahifa ruxsat berilgan sayt ichida (iframe) ochilganmi?

    Referer bu yerda tekshiriladi; brauzerning o'zi esa frame-ancestors
    sarlavhasi bo'yicha begona saytda ochishni bloklaydi.
    """
    if is_admin() or robot():
        return True
    dest = request.headers.get("Sec-Fetch-Dest", "")
    if dest == "document":
        return False
    ref = request.headers.get("Referer")
    if ref:
        host = host_of(ref)
        return host == own_host() or c.host_allowed(g.db, host) or guest()
    return dest == "iframe"


def frame_policy():
    src = ["'self'"]
    for r in g.db.execute("SELECT domain FROM domains"):
        d = r["domain"]
        names = [d] if re.fullmatch(r"[\d.]+|localhost", d) else [d, "*." + d]
        src += ["%s://%s:*" % (s, n) for n in names for s in ("https", "http")]
    st = c.get_settings(g.db)["search"]
    if st["on"] and st["yandex"]:
        src += ["https://" + p + d for d in seo.YANDEX for p in ("", "*.")]
    return "frame-ancestors " + " ".join(src)


def viewer_page(tpl, code=200, **kw):
    # indexifembedded: playerning o'zi alohida natija bo'lib chiqmaydi, lekin saytning sahifasidagi video sifatida ko'rinadi
    resp = make_response(render_template(tpl, found=c.get_settings(g.db)["search"]["on"], **kw), code)
    if tpl == "player.html":  # xabar sahifasida video yo'q, u hamma joyda ko'rinadi
        resp.headers["Content-Security-Policy"] = frame_policy()
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Vary"] = "Referer, Sec-Fetch-Dest, Accept-Language"
    return resp


def denied():
    return viewer_page("message.html", 403, title="This video does not open on this site",
                       text="The video is shown only on allowed sites.")


def away(row):
    """Video tomoshabin turgan davlatda yopiqmi? Panel egasi hamma videoni ko'raveradi."""
    if is_admin() or robot():
        return False
    return geo.closed(json.loads(row["geo"]) if row["geo"] else c.get_settings(g.db)["geo"], viewer_ip())


def not_here():
    return viewer_page("message.html", 451, title="This content is not available in your region", globe=True,
                       text="If a VPN is on, turn it off and refresh the page.",
                       more=[t for t in ("This content is not available in your region", "Контент недоступен в вашем регионе") if t != say("This content is not available in your region")])


def note_page(kind, ident):
    """Qidiruv yoqilgan bo'lsa, video turgan sahifa manzili eslab qolinadi: sayt xaritasi shundan tuziladi."""
    ref = request.headers.get("Referer")
    if ref and not is_admin() and c.get_settings(g.db)["search"]["on"]:
        site = c.allowed_site(g.db, host_of(ref))
        if site:
            seo.note(g.db, kind, ident, ref, site, viewer_ip())


@app.route("/v/<vid>")
def watch_video(vid):
    if not viewer_allowed():
        return denied()
    r = g.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    if not r and channel_row(vid):
        return watch_channel(channel_row(vid))
    if not r:
        return viewer_page("message.html", 404, title="Video not found", text="It may have been deleted.")
    note_page("v", vid)
    if away(r):
        return not_here()
    if not r["version"]:
        return viewer_page("message.html", 503, title="The video is being prepared", text="It will open here by itself when ready.", again=10)
    return viewer_page("player.html", title=r["title"], cfg={
        "title": r["title"], "token": c.page_token("v", vid),
        "items": [{"id": vid, "title": r["title"], "duration": r["duration"]}], **player_extra()})


def watch_channel(r):
    """Efir hozir uzilgan yoki o'chirilgan bo'lsa ham player ochiladi: u kutib turadi va efir boshlanganda o'zi davom etadi."""
    if away(r):
        return not_here()
    more = player_extra()                         # P2P efirda ham: bo'laklar vaqtdan olingan raqam bilan, yig'indisi efir yozayotganda hisoblanadi
    return viewer_page("player.html", title=r["title"], cfg={
        "title": r["title"], "token": c.page_token("v", r["id"]), "live": True, "items": [{"id": r["id"], "title": r["title"], "duration": 0}], **more})


# ---- vebinar sahifasi: tomoshabin tomoni ----------------------------------------------

def event_row(cid):
    r = channel_row(cid)
    return (r, talk.read(r)) if r and talk.read(r)["on"] else (None, None)


@app.route("/e/<cid>")
def event_page(cid):
    """Sayt ichida (iframe) ochiladi. "Havola bilan ham ochilsin" yoqilgan bo'lsa, to'g'ridan-to'g'ri havola bilan ham."""
    r, ev = event_row(cid)
    if not r:
        return viewer_page("message.html", 404, title="The page was not found", text="It may have been deleted.")
    if not (ev["public"] or viewer_allowed()):
        return denied()
    if away(r):
        return not_here()
    resp = viewer_page("event.html", title=r["title"], cfg={
        "id": cid, "title": r["title"], "at": ev["at"], "about": ev["about"], "chat": ev["chat"], "ask": ev["ask"], "hands": ev["hands"], "end": talk.ended(r),
        "t": i18n.player_book(tongue(), i18n.EVENT), "lang": tongue(), "token": c.page_token("e", cid), "look": c.get_settings(g.db)["look"]})
    resp.headers["Content-Security-Policy"] = frame_policy()
    return resp


def event_call(cid):
    """Tomoshabin so'rovi: sahifa bergan kalit va shu sahifaning o'zidan kelganmi."""
    r, ev = event_row(cid)
    if not r or not c.check_page_token("e", cid, request.values.get("t") or body().get("t")):
        abort(404)
    if request.method == "POST" and host_of(request.headers.get("Origin") or "") not in (own_host(), host_of(public_base())):
        abort(403)
    return r, ev


@app.route("/e/<cid>/feed")
def event_feed(cid):
    _, ev = event_call(cid)
    who = request.args.get("w", "")
    since = request.args.get("since", "0")
    d = talk.feed(g.db, cid, who if talk.WHO.match(who) else "", int(since) if re.fullmatch(r"[0-9]{1,15}", since) else 0)
    d["ev"] = {k: ev[k] for k in ("at", "about", "chat", "ask", "hands")}
    d["ev"]["end"] = talk.ended({"event": json.dumps(ev)})      # boshlovchi sozlamani o'zgartirsa, ochiq sahifa ham o'zgaradi
    if d.pop("invited", False) and ev["guests"] and ev["gkey"] and not d["ev"]["end"]:      # boshlovchi shu tomoshabinni efirga chaqirdi
        d["join"] = "/g/%s-%s" % (cid, ev["gkey"])
    resp = jsonify(d)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/e/<cid>/do", methods=["POST"])
def event_do(cid):
    r, ev = event_call(cid)
    # Manzilning o'zi saqlanmaydi: faqat daqiqalik cheklov uchun belgisi, u ham 10 daqiqada o'chadi
    d, ip = body(), hmac.new(c.SECRET_KEY.encode(), viewer_ip().encode(), "sha256").hexdigest()[:16]
    who = str(d.get("w") or "")
    try:
        act = d.get("do")
        if act in talk.KINDS:
            talk.say(g.db, cid, ev, act, who, d.get("name"), d.get("text"), ip)
        elif act == "like":
            talk.like(g.db, cid, who, int(d.get("id") or 0), ip)
        elif act == "hand":
            talk.hand(g.db, cid, ev, who, d.get("name"), bool(d.get("up")), ip)
        elif act == "vote":
            talk.vote(g.db, cid, who, int(d.get("id") or 0), d.get("choice"), ip)
        else:
            return bad("Wrong value.")
    except OverflowError as e:
        return bad(str(e), 429)
    except PermissionError as e:
        return bad(str(e), 403)
    except LookupError as e:
        return bad(str(e), 404)
    except (ValueError, TypeError) as e:
        return bad(str(e))
    return jsonify(ok=True)


# ---- vebinar mehmonlari (LiveKit): studiya va mehmon sahifalari ---------------------------

def rtc_url():
    return ("wss://" if request.is_secure or request.headers.get("X-Forwarded-Proto") == "https" else "ws://") + request.host      # kutubxona o'zi /rtc/v1 ni qo'shadi, nginx uni LiveKit'ga beradi


def guest_row(cid, gkey):
    r = channel_row(cid)
    ev = talk.read(r) if r else None
    if not r or not ev["on"] or not ev["guests"] or not ev["gkey"] or not hmac.compare_digest(ev["gkey"].encode(), gkey.encode()) or talk.ended(r):
        return None, None
    return r, ev


@app.route("/g/<cid>-<gkey>")
def guest_page(cid, gkey):
    """Mehmon: brauzerning o'zidan kamera, mikrofon va ekran bilan efirga qo'shiladi. Havolaning o'zi ruxsat."""
    r, ev = guest_row(cid, gkey)
    if not r:
        return viewer_page("message.html", 404, title="This link no longer works", text="Ask the owner of the channel for a new one.")
    resp = viewer_page("guest.html", title=r["title"], cfg={"title": r["title"], "token": "/g/%s-%s/token" % (cid, gkey), "rtc": rtc_url(),
                                                            "ready": kit.here() and os.path.exists(os.path.join(app.static_folder, "livekit-client.umd.js")),
                                                            "name": request.args.get("n", "")[:40], "t": i18n.player_book(tongue(), i18n.GUEST), "lang": tongue()})
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    return resp


@app.route("/g/<cid>-<gkey>/token", methods=["POST"])
def guest_token(cid, gkey):
    r, ev = guest_row(cid, gkey)
    if not r:
        abort(404)
    if host_of(request.headers.get("Origin") or "") != own_host():
        abort(403)
    name = re.sub(r"\s+", " ", str(body().get("name") or "")).strip()[:40]
    if not name:
        return bad("Write your name.")
    kit.mark(cid)
    return jsonify(token=kit.token(cid, "g-" + secrets.token_hex(6), name), rtc=rtc_url())


@app.route("/studio/<cid>")
def studio_page(cid):
    """Boshlovchi: xonadagilarni bitta tasvirga yig'ib, kanalga efir qilib beradi. Faqat panel egasi uchun."""
    if not is_admin():
        return redirect("/")
    r = channel_row(cid)
    if not r:
        abort(404)
    ev = talk.read(r)
    if not (ev["on"] and ev["guests"] and r["key"] and ingest.wants(r)):
        return panel_headers(make_response(render_template("message.html", title="Turn on guests first", text="In the channel window, under “Webinar page”."), 400))
    if talk.ended(r):
        return panel_headers(make_response(render_template("message.html", title="The webinar is over", text="To hold another one, set a new start time in the channel window and save."), 400))
    kit.mark(cid)                                          # LiveKit shu zahoti ishga tushadi
    cfg = {"id": cid, "title": r["title"], "token": kit.token(cid, "host-" + secrets.token_hex(4), say("Host"), host=True), "rtc": rtc_url(),
           "whip": "/" + ingest.path(cid, r["key"]), "guest": public_base() + "/g/%s-%s" % (cid, ev["gkey"]), "until": ev["until"], "on": bool(r["active"]),
           "ready": kit.here() and os.path.exists(os.path.join(app.static_folder, "livekit-client.umd.js")), "t": i18n.player_book(tongue(), i18n.STUDIO), "lang": tongue()}
    return panel_headers(make_response(render_template("studio.html", title=r["title"], cfg=cfg)))


@app.route("/g/<cid>-<gkey>/alive", methods=["POST"])
def guest_alive(cid, gkey):
    r, ev = guest_row(cid, gkey)
    if not r or host_of(request.headers.get("Origin") or "") != own_host():
        abort(404)
    kit.mark(cid)
    return jsonify(ok=True)


@app.route("/api/channels/<cid>/guests/alive", methods=["POST"])
@admin_api
def guests_alive(cid):
    if channel_row(cid):
        kit.mark(cid)
    return jsonify(ok=True)


@app.route("/api/channels/<cid>/guests", methods=["POST"])
@admin_api
def guests_do(cid):
    """Boshlovchining boshqaruvi: mehmon mikrofoni yoki kamerasini o'chirish, xonadan chiqarish, efir tugash vaqtini surish."""
    r = channel_row(cid)
    if not r:
        abort(404)
    d = body()
    who, act = str(d.get("identity") or ""), d.get("do")
    try:
        if act == "mute":
            kit.admin(cid, "MutePublishedTrack", {"room": cid, "identity": who, "track_sid": str(d.get("track") or ""), "muted": True})
        elif act == "kick":
            kit.admin(cid, "RemoveParticipant", {"room": cid, "identity": who})
        elif act == "until":
            ev = talk.clean({"until": int(d.get("until") or 0)}, talk.read(r))
            g.db.execute("UPDATE channels SET event=? WHERE id=?", (json.dumps(ev), cid))
            return jsonify(until=ev["until"])
        else:
            return bad("Wrong value.")
    except (ValueError, TypeError) as e:
        return bad(str(e))
    except OSError:
        return bad("The program for webinar guests is not answering.", 503)
    return jsonify(ok=True)


@app.route("/efir/<cid>-<key>")
def camera(cid, key):
    """Telefon yoki kompyuter kamerasidan efirga chiqish. Havolaning o'zi ruxsat: kaliti almashtirilsa, eskisi ishlamay qoladi."""
    r = channel_row(cid)
    if not r or not r["key"] or not ingest.wants(r) or not hmac.compare_digest(r["key"].encode(), key.encode()):
        return viewer_page("message.html", 404, title="This link no longer works", text="Ask the owner of the channel for a new one.")
    resp = viewer_page("camera.html", title=r["title"], cfg={"path": "/" + ingest.path(cid, key), "on": bool(r["active"] and ingest.here()), "t": i18n.player_book(tongue(), i18n.CAMERA)})
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    return resp


@app.route("/s/<sid>")
def watch_series(sid):
    if not viewer_allowed():
        return denied()
    s = g.db.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
    if not s:
        return viewer_page("message.html", 404, title="Series not found", text="It may have been deleted.")
    note_page("s", sid)
    rows = g.db.execute("SELECT e.*, v.id, v.version, v.cover, v.duration, v.geo FROM episodes e JOIN videos v ON v.id=e.video_id "
                        "WHERE e.series_id=? AND v.version>0 ORDER BY e.season, e.episode", (sid,)).fetchall()
    if rows and all(away(e) for e in rows):       # bir qismi yopiq bo'lsa, player o'sha qismda aytadi
        return not_here()
    hours = c.get_settings(g.db)["link_hours"]
    items = [{"id": e["video_id"], "season": e["season"], "episode": e["episode"], "title": e["title"],
              "duration": e["duration"], "poster": c.poster_path(e, hours)} for e in rows]
    if not items:
        return viewer_page("message.html", 503, title="The episodes are being prepared", text="It will open here by itself when ready.", again=10)
    return viewer_page("player.html", title=s["title"], cfg={
        "title": s["title"], "series": sid, "token": c.page_token("s", sid), "items": items,
        "start": {"season": request.args.get("s", type=int), "episode": request.args.get("e", type=int)}, **player_extra()})


def play_subs(r):
    out = []
    for s in json.loads(r["subs"]):
        if s.get("hidden") or s.get("pic") and not s.get("ready"):
            continue
        link = "/play/subs/%s/%d.%%s?v=%d%s&t=%s" % (r["id"], s["n"], s.get("v", 0), "s%d" % round(s["shift"] * 100) if s.get("shift") else "", c.page_token("t", "%s/%d" % (r["id"], s["n"])))
        out.append({"name": say(s["name"]), "lang": s["lang"], "default": bool(s.get("default")), "url": link % ("json" if s.get("pic") else "vtt"), "pics": link % "bin" if s.get("pic") else None})
    return out


@app.route("/play/<kind>/<ident>/<vid>")
def play(kind, ident, vid):
    """Player har bir qism uchun yangi vaqtinchalik m3u8 havola oladi."""
    if kind not in ("v", "s") or not c.check_page_token(kind, ident, request.args.get("t")):
        return bad("Refresh the page.", 403)
    if kind == "v" and ident != vid:
        abort(404)
    if kind == "s" and not g.db.execute("SELECT 1 FROM episodes WHERE series_id=? AND video_id=?",
                                        (ident, vid)).fetchone():
        abort(404)
    air = kind == "v" and channel_row(vid)
    r = air or video_row(vid)
    if not r["version"]:
        abort(404)
    if away(r):
        return bad("This video is not available in your region.", 451)
    hours = c.get_settings(g.db)["link_hours"]
    who = re.sub(r"[^a-z0-9]", "", request.args.get("w", ""))[:16] or secrets.token_hex(8)
    who = "0" if is_admin() else "p" + who
    # Shikoyat manzil belgisi bilan yoziladi, bitta manzildan ikkitadan ko'p emas: bitta qurilma brauzer belgisini almashtirib,
    # serverni ko'p tomoshabin nomidan "sekin" qila olmaydi (uchtasi kerak), bitta ofis yoki operator ortidagi odamlar esa ikki kishi bo'lib sanaladi
    plaint = "i%s%d" % (hmac.new(c.SECRET_KEY.encode(), viewer_ip().encode(), "sha256").hexdigest()[:15], zlib.crc32(who.encode()) % 2)
    if request.args.get("slow"):                  # player solishtirib ko'rdi: bu server sekin, boshqasi tez
        if cluster.known(g.db, request.args["slow"]):
            cluster.complain(g.db, request.args["slow"], plaint)
        return "", 204
    if cluster.known(g.db, request.args.get("try", "")):      # hozir solishtiryapti: bo'lak shu serverning o'zidan olib berilmasin
        cluster.complain(g.db, request.args["try"] + "?", plaint)
    if air:
        return play_live(r, hours, who)
    avoid = set(request.args.get("not", "").split(",")[:8])
    server, more = cluster.pick(g.db, r, c.get_settings(g.db), avoid)
    if server == "none":
        return bad("The server with this video is temporarily down. Try again a little later.", 503)
    base = cluster.base_url(server, vid, r["version"], hours, who)
    alt = None                                    # bo'lak kechiksa player o'sha bo'lakni shu ikkinchi serverdan ham so'raydi
    if more > 0:
        mine = server["id"] if server else "main"
        other, _ = cluster.pick(g.db, r, c.get_settings(g.db), avoid | {mine}, book=False)
        if other != "none" and (other["id"] if other else "main") != mine:
            alt = cluster.base_url(other, vid, r["version"], hours, who)
    audio = [{"name": say(a["name"]), "lang": a["lang"], "default": a["default"], "ch": a.get("ch", 2), "dir": "a%d" % a["n"], "wide": a.get("wide") and "a%d" % a["wide"]}
             for a in json.loads(r["audio"]) if not a.get("hidden")]
    tail, hevc = "?v=%d-%s" % (r["version"], cluster.rev(r)), c.original(r["hevc"])
    if hevc:                                      # player buni faqat qurilma ocha olsa tanlaydi
        hevc["src"] = base + "/hevc.m3u8" + tail
    poster = c.poster_path(r, hours, who)
    if kind == "s" and not r["cover"]:             # umumiy rasm hamma qismda; alohida rasm yuklangan qismda o'ziniki qoladi
        poster = c.series_poster(g.db.execute("SELECT * FROM series WHERE id=?", (ident,)).fetchone(), hours, who) or poster
    peers = None
    if c.get_settings(g.db)["p2p"]["on"] and not robot() and not guest() and p2p.able(r):
        room = "%s.%s" % (vid, p2p.mark(r))
        peers = circle(room, hours, server)
    resp = jsonify(base=base, alt=alt, src=base + "/master.m3u8" + tail, hevc=hevc, peers=peers,
                   node=server["id"] if server else "main", more=more,
                   # Zaxiradagi panel serveri: asosiysi tiklangach player qaytadi. Hozir hamma node o'chiq bo'lsa ham shunday
                   spare=not server and c.get_settings(g.db)["main_role"] != "stream" and bool(g.db.execute("SELECT 1 FROM nodes WHERE state='active'").fetchone()),
                   poster=poster, audio=audio, subs=play_subs(r), frame=None if r["whole"] else json.loads(r["frame"] or "[]") or None, skips={k: [s["a"], s["b"]] for k, s in json.loads(r["skips"]).items() if s.get("b")}, partial=r["partial"] == 1, ttl=hours * 3600,
                   levels=[{"q": l["q"], "w": l["w"], "fps": l.get("fps"), "avg": l.get("avg", 0)} for l in json.loads(r["levels"])])
    resp.headers["Cache-Control"] = "no-store"
    return resp


def play_live(r, hours, who):
    soon = talk.starts(r)
    if soon and not is_admin():                   # boshlovchi panelda tasvirni oldindan ko'ra oladi, tomoshabin esa vaqti kelguncha sanoqni ko'radi
        resp = jsonify(error=say("The broadcast has not started yet."), soon=soon)
        resp.headers["Cache-Control"] = "no-store"
        return resp, 503
    if talk.ended(r) and not is_admin():
        resp = jsonify(error=say("The webinar is over."), ended=True)
        resp.headers["Cache-Control"] = "no-store"
        return resp, 503
    st = live.state().get(r["id"])
    if not r["active"] or not live.on_air(st):
        return jsonify(error=say("The broadcast is off now."), wait=10, host=talk.read(r)["on"] and not is_admin()), 503     # host: vebinar vaqti o'tgan, boshlovchi hali efirga chiqmagan (paneldagi oldindan ko'rishda emas)
    server, more = cluster.pick(g.db, live.row(r, st), c.get_settings(g.db), set(request.args.get("not", "").split(",")[:8]), live.able)
    base = cluster.base_url(server, r["id"], r["version"], hours, who)
    peers = None
    if c.get_settings(g.db)["p2p"]["on"] and not robot() and not guest():
        room = "%s.L%d" % (r["id"], r["version"])          # efir: bo'lak raqamlari vaqtdan olinadi, qayta ulanganda ham takrorlanmaydi
        peers = dict(circle(room, hours, server), live=True)
    resp = jsonify(now=st.get("now"), next=(st.get("next") or [])[:30], base=base, src="%s/master.m3u8?v=%d" % (base, r["version"]), back=r["back"] * 60, hevc=None, peers=peers, node=server["id"] if server else "main", more=more,
                   spare=not server and c.get_settings(g.db)["main_role"] != "stream" and more > 0, poster=channel_poster(r, hours, who),
                   audio=[], subs=[], frame=None, skips={}, partial=False, ttl=hours * 3600, levels=[{k: l.get(k) for k in ("q", "w", "fps", "avg")} for l in st["levels"]])
    resp.headers["Cache-Control"] = "no-store"
    return resp


def circle(room, hours, server):
    """Player shu davraga qo'shiladi: qayerda tanishishi, qachon so'rashi va tashqi manzilini aytadigan serverlar."""
    t = c.page_token("p", room, hours)
    url, after = p2p.place(g.db, room, t, hours)
    # Panel IP'si yozilmaydi: domen proksi ortida bo'lsa, server manzili oshkor bo'lib qolmasin
    return {"room": room, "t": t, "url": url, "after": after, "stun": p2p.helpers(g.db, server, host_of(public_base()))}


def peer_room(room):
    """P2P so'rovi shu videoning ochiq sahifasidan kelganmi? -> video"""
    if not c.get_settings(g.db)["p2p"]["on"] or not c.check_page_token("p", room, request.args.get("t")):
        abort(403)
    vid, _, mark = room.partition(".")
    if mark.startswith("L"):                          # jonli efir yoki 24/7 kanal
        r = channel_row(vid)
        if not r or room != "%s.L%d" % (r["id"], r["version"]) or not r["active"]:
            abort(404)
        return r
    r = video_row(vid)
    if room != "%s.%s" % (r["id"], p2p.mark(r)) or away(r):
        abort(404)
    return r


@app.route("/play/peers/<path:room>", methods=["POST"])
def peers_meet(room):
    """Bu manzilga nginx ortidagi peers.py javob beradi. So'rov shu yergacha kelsa, yangilanish ketyapti: player birozdan keyin qayta so'raydi."""
    return bad("Refresh the page.", 503 if c.get_settings(g.db)["p2p"]["on"] else 403)


@app.route("/play/sums/<room>/<level>")
def peers_sums(room, level):
    r = peer_room(room)
    if ".L" in room:                                  # efir: ro'yxat oldinga siljiydi, shuning uchun so'ralgan raqamdan boshlab beriladi
        got = live.sums(r["id"], level, int(request.args.get("from", "0")) if re.fullmatch(r"[0-9]{1,12}", request.args.get("from", "0")) else 0) if re.fullmatch(r"v[0-9]", level) else None
        if not got:
            abort(404)
        resp = Response("%d:%s" % (got[0], base64.b64encode(got[1]).decode()), mimetype="text/plain")
        resp.headers["Cache-Control"] = "no-store"
        return resp
    text = p2p.sums(r, level)
    if not text:
        abort(404)
    resp = Response(text, mimetype="text/plain")
    resp.headers["Cache-Control"] = "private, max-age=86400"
    return resp


@app.route("/api/gpu", methods=["GET", "POST"])
@admin_api
def gpu_state():
    if request.method == "POST":
        c.write_text(gpu.ASK, "")                 # konvertor tekshiradi: bu xizmatga karta ochiq emas
    d = gpu.state()
    return jsonify(card=d.get("card", ""), kind=d.get("kind", ""), error=say(d.get("error", "")), busy=os.path.exists(gpu.ASK))


@app.route("/api/p2p")
@admin_api
def peers_state():
    done, all_ = p2p.ready(g.db)
    return jsonify(ready=done, all=all_, **p2p.state(g.db))


@app.route("/v/<vid>.m3u8")
def direct_m3u8(vid):
    """O'z playeri bor saytlar uchun doimiy m3u8 manzil."""
    origin = request.headers.get("Origin") or request.headers.get("Referer")
    host = host_of(origin or "")
    if not (is_admin() or host == own_host() or c.host_allowed(g.db, host)):
        return bad("This domain is not allowed.", 403)
    r = g.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    air = not r and channel_row(vid)
    r = r or air
    if not r or not r["version"]:
        abort(404)
    if away(r):
        return bad("This video is not available in your region.", 451)
    st = air and live.state().get(vid)
    if air and (talk.starts(air) or talk.ended(air)) and not is_admin():
        return bad("The broadcast has not started yet." if talk.starts(air) else "The webinar is over.", 503)
    if air and not (air["active"] and live.on_air(st)):
        return bad("The broadcast is off now.", 503)
    server, _ = cluster.pick(g.db, live.row(r, st) if air else r, c.get_settings(g.db), able=live.able if air else None)
    if server == "none":
        return bad("The server with this video is temporarily down.", 503)
    who = "0" if is_admin() else "x" + secrets.token_hex(8)
    resp = redirect(cluster.base_url(server, vid, r["version"], c.get_settings(g.db)["link_hours"], who)
                    + "/master.m3u8?v=%d-%s" % (r["version"], "" if air else cluster.rev(r)))
    if request.headers.get("Origin"):
        resp.headers["Access-Control-Allow-Origin"] = request.headers["Origin"]
    resp.headers["Vary"] = "Origin, Referer"
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ---- qidiruv tizimlari ---------------------------------------------------------

def public_base():
    s = server_info()
    return "https://" + s["video"] if s["video_https"] and s["video"] else main_url() or request.scheme + "://" + request.host


@app.route("/sitemap/<site>.xml")
@app.route("/sitemap/<site>/<int:part>.xml")
def video_sitemap(site, part=None):
    """Shu saytdagi videolar ro'yxati. Manzili saytning robots.txt faylida ko'rsatiladi. Videolar juda ko'p bo'lsa, u bo'laklar ro'yxatiga aylanadi."""
    st, base = c.get_settings(g.db)["search"], public_base()
    if not st["on"] or not g.db.execute("SELECT 1 FROM domains WHERE domain=?", (site,)).fetchone():
        abort(404)
    n = seo.parts(g.db, site)
    if part is not None and not 1 <= part <= n:
        abort(404)
    resp = make_response("".join(seo.index(site, base, n) if part is None and n > 1 else seo.sitemap(g.db, site, base, st["family"], part or 1)))
    resp.headers["Content-Type"] = "application/xml; charset=utf-8"
    resp.headers["Cache-Control"] = "public, max-age=600"
    return resp


asked = {}


@app.route("/sitemap/page.js")
def page_script():
    """Sayt shabloniga bir marta qo'yiladigan skript: sahifadagi o'z playerimizni topib, video haqidagi belgini qo'shadi."""
    if not c.get_settings(g.db)["search"]["on"]:
        text = ""
    else:
        s, base = server_info(), public_base()
        hosts = {h.split(":")[0].lower() for h in [host_of(base), s["domain"], s["video"], *s["old"]] if h}
        with open(os.path.join(app.root_path, "templates", "page.js"), encoding="utf-8") as f:
            text = f.read().replace("{{base}}", base).replace("{{hosts}}", json.dumps(sorted(map(seo.short, hosts))))
    resp = make_response(text)
    resp.headers["Content-Type"] = "application/javascript; charset=utf-8"
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.route("/sitemap/<any(v,s):kind>/<ident>.json")
def page_video(kind, ident):
    """page.js uchun bitta video haqidagi belgi. Faqat ruxsat etilgan sayt sahifasidan so'raladi."""
    st, origin, now = c.get_settings(g.db)["search"], request.headers.get("Origin") or "", time.time()
    site = st["on"] and c.allowed_site(g.db, host_of(origin))
    d = seo.about(g.db, kind, ident, public_base()) if site else None
    resp = jsonify(html=seo.markup(d, "", st["family"])) if d else make_response(jsonify(), 404)
    resp.headers["Vary"] = "Origin"
    if site:
        resp.headers["Access-Control-Allow-Origin"] = origin
        if asked.get(site, 0) < now - 300:
            asked[site] = now
            g.db.execute("UPDATE domains SET asked=? WHERE domain=?", (now, site))
    if d:
        resp.headers["Cache-Control"] = "public, max-age=600"
    return resp


@app.route("/api/search")
@admin_api
def search_state():
    n, base = seo.counts(g.db), public_base()
    return jsonify(https=base.startswith("https://"), script=base + "/sitemap/page.js",
                   sites=[{"site": r["domain"], "pages": n.get(r["domain"], 0), "asked": r["asked"], "map": "%s/sitemap/%s.xml" % (base, r["domain"])}
                          for r in g.db.execute("SELECT domain, asked FROM domains ORDER BY domain")])


@app.route("/api/search/<kind>/<ident>", methods=["GET", "POST"])
@admin_api
def search_markup(kind, ident):
    d = seo.about(g.db, kind, ident, public_base()) if kind in ("v", "s") else None
    if request.method == "POST":
        if kind not in ("v", "s") or not (g.db.execute("SELECT 1 FROM videos WHERE id=?", (ident,)) if kind == "v" else g.db.execute("SELECT 1 FROM series WHERE id=?", (ident,))).fetchone():
            return bad("Not found.", 404)
        raw = str(body().get("page") or "").strip()
        url = seo.clean(raw)
        site = url and c.allowed_site(g.db, host_of(url))
        if raw and not site:
            return bad("Enter the full address of a page on one of the allowed sites.")
        seo.pin(g.db, kind, ident, url, site)
    page = seo.page_of(g.db, kind, ident)
    return jsonify(page=page, pinned=seo.pinned(g.db, kind, ident), html=seo.markup(d, page, c.get_settings(g.db)["search"]["family"]) if d else "")


@app.route("/s/<sid>.jpg")
def direct_series_poster(sid):
    """Serialning umumiy rasmi, yuklanmagan bo'lsa, birinchi qismniki."""
    s = g.db.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
    first = s and g.db.execute("SELECT v.id FROM episodes e JOIN videos v ON v.id=e.video_id WHERE e.series_id=? AND v.version>0 "
                               "ORDER BY e.season, e.episode LIMIT 1", (sid,)).fetchone()
    return send_poster(s and (c.series_poster(s, c.get_settings(g.db)["link_hours"]) or first and poster_of(first["id"])))


@app.route("/v/<vid>.jpg")
def direct_poster(vid):
    """O'z playeri bor saytlar uchun doimiy rasm manzili."""
    return send_poster(poster_of(vid))


def poster_of(vid):
    r, hours = g.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone(), c.get_settings(g.db)["link_hours"]
    if not r and channel_row(vid):
        return channel_poster(channel_row(vid), hours)
    return c.poster_path(r, hours) if r and r["version"] else ""


def send_poster(path):
    """Imzolangan rasmga yo'naltiradi. Begona sayt uni o'zida ko'rsata olmaydi."""
    found = path and re.search(r"/([a-z0-9]+)\.\d+/((?:cover|poster)\.jpg)", path)
    file = found and os.path.join(c.HLS, found[1], found[2])
    if file and c.get_settings(g.db)["search"]["on"] and os.path.isfile(file):
        return send_file(file, mimetype="image/jpeg", max_age=3600)      # qidiruvga hammaga ochiq, manzili ham o'zi ham o'zgarmaydigan rasm kerak
    origin = request.headers.get("Origin") or request.headers.get("Referer")
    if origin and not is_admin():
        host = host_of(origin)
        if not (host == own_host() or c.host_allowed(g.db, host)):
            return bad("This domain is not allowed.", 403)
    if not path:
        abort(404)
    resp = redirect(path)
    resp.headers["Vary"] = "Origin, Referer"
    resp.headers["Cache-Control"] = "private, max-age=300"
    return resp


@app.errorhandler(404)
def not_found(_):
    if request.path.startswith(("/api/", "/play/")):
        return bad("Not found.", 404)
    return make_response(render_template("message.html", title="Page not found", text="Check the address."), 404)


# ---- faqat sinov uchun: nginx o'rniga bo'laklarni ilovaning o'zi beradi ------

if os.environ.get("TASMA_DEV") == "1":
    import socket as _s
    _udp = _s.socket(_s.AF_INET, _s.SOCK_DGRAM)

    @app.route("/hls/<tok>/<int:exp>/<who>/<vid>.<int:ver>/<path:name>", methods=["GET", "POST"])
    def dev_hls(tok, exp, who, vid, ver, name):
        if tok != c.link_hash("%s.%d" % (vid, ver), exp, who):
            abort(403)
        if exp < time.time():
            return "", 410
        if name in ("ping", "bye"):
            resp, size = make_response("", 204), 0
        else:
            home = next((d for d in (c.HLS, live.DIR) if os.path.exists(os.path.join(d, vid, name))), c.HLS)
            path = os.path.join(home, vid, name)
            size = os.path.getsize(path) if os.path.exists(path) else 0
            resp = send_from_directory(os.path.join(home, vid), name, mimetype={
                "m3u8": "application/vnd.apple.mpegurl", "ts": "video/mp2t", "m4s": "video/mp4", "mp4": "video/mp4"}.get(name.rsplit(".", 1)[-1]))
            if name.endswith("m3u8"):
                resp.headers["Cache-Control"] = "no-cache"
        _udp.sendto(("<190>tasma: %.3f %s %s %s %d 0.100 %d" % (time.time(), vid, who, name, size, resp.status_code)).encode(),
                    ("127.0.0.1", int(os.environ.get("TASMA_STATS_PORT", 8098))))
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp
