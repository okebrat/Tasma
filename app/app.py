"""Veb qism: boshqaruv paneli API, player sahifalari, domen tekshiruvi."""
import json
import os
import ipaddress
import re
import shutil
import socket
import sqlite3
import time
from functools import wraps
from urllib.parse import quote, urlsplit

from flask import (Flask, abort, g, jsonify, make_response, redirect,
                   render_template, request, send_from_directory, session)
from werkzeug.security import check_password_hash, generate_password_hash

import common as c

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
FREE_RESERVE = 1024 ** 3  # diskda doim 1 GB bo'sh qoladi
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
    return {"asset": asset}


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
            return jsonify(error="Panelga qaytadan kiring."), 401
        if request.method != "GET" and request.headers.get("X-Panel") != "1":
            return jsonify(error="So‘rov paneldan kelmagan."), 403
        return fn(*a, **kw)
    return inner


def bad(text, code=400):
    return jsonify(error=text), code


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
    return panel_headers(make_response(render_template("panel.html")))


@app.route("/login", methods=["POST"])
def login():
    ip = request.headers.get("X-Real-IP") or request.remote_addr or "?"
    now = time.time()
    g.db.execute("DELETE FROM login_fails WHERE at<?", (now - 900,))
    n = g.db.execute("SELECT COUNT(*) FROM login_fails WHERE ip=?", (ip,)).fetchone()[0]
    error, code = None, 200
    if n >= 10:
        error, code = "Juda ko‘p noto‘g‘ri urinish. 15 daqiqadan keyin qayta kiring.", 429
    else:
        saved = c.get_settings(g.db)["password"]
        if saved and check_password_hash(saved, request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session["admin"] = saved[-16:]
            return redirect("/")
        g.db.execute("INSERT INTO login_fails VALUES(?,?)", (ip, now))
        error, code = "Parol noto‘g‘ri.", 403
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


def video_json(r, hours=6):
    d = {k: r[k] for k in ("id", "title", "filename", "size", "received", "status", "progress", "eta",
                           "error", "duration", "width", "height", "hls_size", "created")}
    d["levels"] = [l["q"] for l in json.loads(r["levels"])]
    d["audio"] = [{k: a.get(k) for k in ("n", "name", "lang", "default", "hidden")} for a in json.loads(r["audio"])]
    d["has_source"] = os.path.exists(c.source_path(r["id"]))
    if r["status"] == "ready" or r["version"]:
        d["poster"] = "%s/poster.jpg?v=%d" % (c.hls_base(r["id"], hours), r["version"])
    return d


def title_from(filename):
    t = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", os.path.basename(filename.replace("\\", "/")))
    t = re.sub(r"[._]+", " ", t).strip()
    return t[:200] or "Nomsiz video"


@app.route("/api/state")
@admin_api
def state():
    hours = c.get_settings(g.db)["link_hours"]
    videos = [video_json(r, hours) for r in g.db.execute("SELECT * FROM videos ORDER BY created DESC")]
    series = []
    eps = {}
    for e in g.db.execute("SELECT * FROM episodes ORDER BY season, episode"):
        eps.setdefault(e["series_id"], []).append(
            {k: e[k] for k in ("video_id", "season", "episode", "title")})
    for s in g.db.execute("SELECT * FROM series ORDER BY created DESC"):
        series.append({"id": s["id"], "title": s["title"], "episodes": eps.get(s["id"], [])})
    domains = [r["domain"] for r in g.db.execute("SELECT domain FROM domains ORDER BY domain")]
    st = c.get_settings(g.db)
    st.pop("password")
    disk = shutil.disk_usage(c.DATA)
    return jsonify(videos=videos, series=series, domains=domains, settings=st, server=server_info(),
                   disk={"free": disk.free, "total": disk.total})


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
        return bad("Fayl bo‘sh yoki nomi yo‘q.")
    # Uzilib qolgan yuklash davom ettiriladi
    row = g.db.execute("SELECT * FROM videos WHERE status='uploading' AND filename=? AND size=? "
                       "ORDER BY created DESC LIMIT 1", (name, size)).fetchone()
    if not row:
        free = shutil.disk_usage(c.DATA).free
        if size + FREE_RESERVE > free:
            return bad("Diskda joy yetmaydi: fayl %.1f GB, bo‘sh joy %.1f GB."
                       % (size / 1024 ** 3, free / 1024 ** 3), 507)
        vid = c.new_id()
        g.db.execute("INSERT INTO videos(id,title,filename,size,status,created) VALUES(?,?,?,?, 'uploading', ?)",
                     (vid, title_from(name), name, size, time.time()))
        open(c.source_path(vid), "wb").close()
        row = video_row(vid)
    if d.get("series_id"):
        attach(str(d["series_id"]), row["id"], name)
    return jsonify(id=row["id"], received=row["received"])


@app.route("/api/videos/<vid>/data", methods=["PUT"])
@admin_api
def upload_chunk(vid):
    row = video_row(vid)
    if row["status"] != "uploading":
        return jsonify(received=row["received"])
    offset = request.args.get("offset", type=int)
    length = request.content_length or 0
    if offset != row["received"]:
        return jsonify(error="offset", received=row["received"]), 409
    if not 0 < length <= CHUNK_MAX or offset + length > row["size"]:
        return bad("Bo‘lak hajmi noto‘g‘ri.")
    got = 0
    with open(c.source_path(vid), "r+b") as f:
        f.seek(offset)
        while got < length:
            part = request.stream.read(min(1 << 20, length - got))
            if not part:
                break
            f.write(part)
            got += len(part)
    if got != length:
        return bad("Bo‘lak to‘liq kelmadi.")
    done = offset + got
    g.db.execute("UPDATE videos SET received=? WHERE id=? AND received=? AND status='uploading'", (done, vid, offset))
    if done == row["size"]:
        g.db.execute("UPDATE videos SET status='queued', queued=? WHERE id=? AND status='uploading'", (time.time(), vid))
    return jsonify(received=done)


@app.route("/api/videos/<vid>", methods=["PATCH"])
@admin_api
def video_edit(vid):
    row, d = video_row(vid), body()
    if "title" in d:
        title = str(d["title"]).strip()[:200]
        if not title:
            return bad("Nom bo‘sh bo‘lmasin.")
        g.db.execute("UPDATE videos SET title=? WHERE id=?", (title, vid))
    if "audio" in d:
        if row["status"] != "ready":
            return bad("Ovozlarni video tayyor bo‘lgandan keyin o‘zgartirish mumkin.")
        old = {a["n"]: a for a in json.loads(row["audio"])}
        new, names = [], set()
        for a in d["audio"] if isinstance(d["audio"], list) else []:
            if not isinstance(a, dict) or a.get("n") not in old:
                return bad("Ovoz yo‘lagi topilmadi.")
            item = dict(old.pop(a["n"]))
            item["name"] = str(a.get("name") or "").strip()[:80]
            item["hidden"] = bool(a.get("hidden"))
            item["default"] = bool(a.get("default")) and not item["hidden"]
            if not item["name"] or item["name"] in names:
                return bad("Har bir ovozning nomi bo‘lsin va nomlar takrorlanmasin.")
            names.add(item["name"])
            new.append(item)
        if old:
            return bad("Ro‘yxat to‘liq emas. Sahifani yangilab, qayta urining.")
        shown = [a for a in new if not a["hidden"]]
        if new and not shown:
            return bad("Kamida bitta ovoz ko‘rinib tursin.")
        first = next((a for a in shown if a["default"]), shown[0] if shown else None)
        for a in new:
            a["default"] = a is first
        c.write_master(os.path.join(c.HLS, vid), json.loads(row["levels"]), new)
        g.db.execute("UPDATE videos SET audio=? WHERE id=?", (json.dumps(new, ensure_ascii=False), vid))
    return jsonify(video_json(video_row(vid)))


@app.route("/api/videos/<vid>/retry", methods=["POST"])
@admin_api
def video_retry(vid):
    row = video_row(vid)
    if row["status"] not in ("ready", "error"):
        return bad("Bu video hozir navbatda yoki yuklanyapti.")
    if not os.path.exists(c.source_path(vid)):
        return bad("Asl fayl o‘chirilgan. Videoni qaytadan yuklang.")
    g.db.execute("UPDATE videos SET status='queued', queued=?, error=NULL, progress=0 WHERE id=?", (time.time(), vid))
    return jsonify(ok=True)


@app.route("/api/videos/<vid>", methods=["DELETE"])
@admin_api
def video_delete(vid):
    video_row(vid)
    g.db.execute("DELETE FROM videos WHERE id=?", (vid,))
    shutil.rmtree(os.path.join(c.HLS, vid), ignore_errors=True)
    try:
        os.remove(c.source_path(vid))
    except FileNotFoundError:
        pass
    return jsonify(ok=True)


@app.route("/api/videos/<vid>/source", methods=["DELETE"])
@admin_api
def source_delete(vid):
    if video_row(vid)["status"] != "ready":
        return bad("Asl faylni faqat video tayyor bo‘lgandan keyin o‘chirish mumkin.")
    try:
        os.remove(c.source_path(vid))
    except FileNotFoundError:
        pass
    return jsonify(ok=True)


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
    for name in d.get("names") or []:
        if name not in files or not files[name]:
            continue
        vid = c.new_id()
        src = os.path.join(c.IMPORT, name)
        if not os.access(src, os.R_OK):
            return bad("“%s” faylini o‘qishga ruxsat yo‘q. Serverda: chmod 644 bilan ruxsat bering." % name)
        os.rename(src, c.source_path(vid))
        now = time.time()
        g.db.execute("INSERT INTO videos(id,title,filename,size,received,status,created,queued) "
                     "VALUES(?,?,?,?,?,'queued',?,?)",
                     (vid, title_from(name), name, files[name], files[name], now, now))
        if d.get("series_id"):
            attach(str(d["series_id"]), vid, name)
        added += 1
    return jsonify(added=added)


# ---- seriallar --------------------------------------------------------------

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


def attach(sid, vid, name):
    if not g.db.execute("SELECT 1 FROM series WHERE id=?", (sid,)).fetchone():
        return
    season, ep = guess_episode(name)
    if season is None:
        season = g.db.execute("SELECT COALESCE(MAX(season),1) FROM episodes WHERE series_id=?", (sid,)).fetchone()[0]
    if ep is None:
        ep = g.db.execute("SELECT COALESCE(MAX(episode),0)+1 FROM episodes WHERE series_id=? AND season=?",
                          (sid, season)).fetchone()[0]
    g.db.execute("INSERT OR IGNORE INTO episodes VALUES(?,?,?,?,'')", (sid, vid, season, ep))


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
        return bad("Serial nomini yozing.")
    sid = c.new_id()
    g.db.execute("INSERT INTO series VALUES(?,?,?)", (sid, title, time.time()))
    return jsonify(id=sid)


@app.route("/api/series/<sid>", methods=["PATCH", "DELETE"])
@admin_api
def series_edit(sid):
    series_row(sid)
    if request.method == "DELETE":  # videolarning o'zi qoladi
        g.db.execute("DELETE FROM series WHERE id=?", (sid,))
        return jsonify(ok=True)
    d = body()
    if "title" in d:
        title = str(d["title"]).strip()[:200]
        if not title:
            return bad("Serial nomini yozing.")
        g.db.execute("UPDATE series SET title=? WHERE id=?", (title, sid))
    if "episodes" in d:
        rows, seen = [], set()
        try:
            for e in d["episodes"]:
                s, n = int(e["season"]), int(e["episode"])
                if not (0 <= s <= 999 and 0 <= n <= 9999):
                    raise ValueError
                if (s, n) in seen:
                    return bad("%d-fasl %d-qism ikki marta yozilgan." % (s, n))
                seen.add((s, n))
                rows.append((sid, str(e["video_id"]), s, n, str(e.get("title") or "").strip()[:200]))
        except (KeyError, TypeError, ValueError):
            return bad("Fasl va qism raqamini to‘g‘ri yozing.")
        g.db.execute("BEGIN IMMEDIATE")
        try:
            g.db.execute("DELETE FROM episodes WHERE series_id=?", (sid,))
            g.db.executemany("INSERT INTO episodes VALUES(?,?,?,?,?)", rows)
            g.db.execute("COMMIT")
        except sqlite3.IntegrityError:
            g.db.execute("ROLLBACK")
            return bad("Tanlangan videolardan biri o‘chirilgan yoki takrorlangan. Sahifani yangilang.")
    return jsonify(ok=True)


@app.route("/api/series/<sid>/add", methods=["POST"])
@admin_api
def series_add(sid):
    series_row(sid)
    for vid in body().get("videos") or []:
        r = g.db.execute("SELECT * FROM videos WHERE id=?", (str(vid),)).fetchone()
        if r:
            attach(sid, r["id"], r["filename"])
    return jsonify(ok=True)


# ---- domenlar va sozlamalar -------------------------------------------------

@app.route("/api/domains", methods=["POST"])
@admin_api
def domain_add():
    d = c.clean_domain(body().get("domain"))
    if not d:
        return bad("Domenni shunday yozing: sayt.uz")
    g.db.execute("INSERT OR IGNORE INTO domains VALUES(?,?)", (d, time.time()))
    return jsonify(domain=d)


@app.route("/api/domains/<domain>", methods=["DELETE"])
@admin_api
def domain_del(domain):
    g.db.execute("DELETE FROM domains WHERE domain=?", (domain,))
    return jsonify(ok=True)


# ---- serverning o'z domeni --------------------------------------------------
# Panel root huquqisiz ishlaydi. U domenni faylga yozadi, tasma-domain xizmati
# (root) uni qayta tekshiradi, SSL sertifikat oladi va nginx'ni sozlaydi.

DOMAIN_REQUEST = os.path.join(c.DATA, "domain.request")
DOMAIN_STATUS = os.path.join(os.environ.get("TASMA_RUN", "/run/tasma"), "domain.json")


def server_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 53))  # paket yuborilmaydi, faqat manzil aniqlanadi
            ip = s.getsockname()[0]
        return ip if ipaddress.ip_address(ip).is_global else ""
    except OSError:
        return ""


def server_info():
    return {"domain": os.environ.get("TASMA_DOMAIN", ""), "https": os.environ.get("TASMA_HTTPS") == "1",
            "ip": server_ip()}


def domain_job():
    if os.path.exists(DOMAIN_REQUEST):
        return {"state": "running", "at": time.time()}
    try:
        with open(DOMAIN_STATUS, encoding="utf-8") as f:
            job = json.load(f)
    except (OSError, ValueError):
        return {"state": "none", "at": 0}
    if job.get("state") == "running" and job.get("at", 0) < time.time() - 600:
        job["state"] = "none"
    return job


@app.route("/api/server", methods=["GET", "POST"])
@admin_api
def server_domain():
    if request.method == "GET":
        return jsonify(job=domain_job(), server=server_info())
    d = c.clean_domain(body().get("domain"), keep_www=True)
    if not d or re.fullmatch(r"[\d.]+|localhost", d):
        return bad("Domenni shunday yozing: video.sayt.uz")
    email = str(body().get("email") or "").strip()
    if email and not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", email):
        return bad("Email noto‘g‘ri yozilgan.")
    now = server_info()
    if now["https"] and now["domain"] == d:
        return bad("Bu domen allaqachon ulangan.")
    if domain_job()["state"] == "running":
        return bad("Domen ulanyapti. Tugashini kuting.", 409)
    try:
        socket.getaddrinfo(d, 80, type=socket.SOCK_STREAM)
    except OSError:
        return bad("%s uchun DNS yozuvi topilmadi. A yozuvini%s qo‘shing. Yangi yozuv 10–30 daqiqada ishga tushadi."
                   % (d, " (qiymati %s)" % now["ip"] if now["ip"] else ""))
    with open(DOMAIN_REQUEST + ".new", "w") as f:
        f.write("%s\n%s\n" % (d, email))
    os.replace(DOMAIN_REQUEST + ".new", DOMAIN_REQUEST)
    return jsonify(domain=d)


@app.route("/api/settings", methods=["PATCH"])
@admin_api
def settings_save():
    d = body()
    if "qualities" in d:
        q = d["qualities"]
        if not isinstance(q, list) or not set(map(str, q)) <= set(map(str, QUALITIES)):
            return bad("Sifatlar ro‘yxati noto‘g‘ri.")
        c.set_setting(g.db, "qualities", sorted({int(x) for x in q}, reverse=True))
    if "preset" in d:
        if d["preset"] not in PRESETS:
            return bad("Tezlik noto‘g‘ri tanlangan.")
        c.set_setting(g.db, "preset", d["preset"])
    if "default_lang" in d:
        if not re.fullmatch(r"[a-z]{0,3}", str(d["default_lang"])):
            return bad("Til kodi noto‘g‘ri.")
        c.set_setting(g.db, "default_lang", str(d["default_lang"]))
    if "link_hours" in d:
        try:
            h = int(d["link_hours"])
        except (TypeError, ValueError):
            h = 0
        if not 1 <= h <= 72:
            return bad("Havola muddati 1–72 soat oralig‘ida bo‘lsin.")
        c.set_setting(g.db, "link_hours", h)
    if "keep_source" in d:
        c.set_setting(g.db, "keep_source", bool(d["keep_source"]))
    return jsonify(ok=True)


@app.route("/api/password", methods=["POST"])
@admin_api
def password_change():
    d = body()
    if not check_password_hash(c.get_settings(g.db)["password"], str(d.get("old") or "")):
        return bad("Hozirgi parol noto‘g‘ri.")
    new = str(d.get("new") or "")
    if len(new) < 10:
        return bad("Yangi parol kamida 10 ta belgidan iborat bo‘lsin.")
    saved = generate_password_hash(new, method="pbkdf2:sha256")
    c.set_setting(g.db, "password", saved)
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
    if is_admin():
        return True
    dest = request.headers.get("Sec-Fetch-Dest", "")
    if dest == "document":
        return False
    ref = request.headers.get("Referer")
    if ref:
        host = host_of(ref)
        return host == own_host() or c.host_allowed(g.db, host)
    return dest == "iframe"


def frame_policy():
    src = ["'self'"]
    for r in g.db.execute("SELECT domain FROM domains"):
        d = r["domain"]
        names = [d] if re.fullmatch(r"[\d.]+|localhost", d) else [d, "*." + d]
        src += ["%s://%s:*" % (s, n) for n in names for s in ("https", "http")]
    return "frame-ancestors " + " ".join(src)


def viewer_page(tpl, code=200, **kw):
    resp = make_response(render_template(tpl, **kw), code)
    if tpl == "player.html":  # xabar sahifasida video yo'q, u hamma joyda ko'rinadi
        resp.headers["Content-Security-Policy"] = frame_policy()
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Vary"] = "Referer, Sec-Fetch-Dest"
    return resp


def denied():
    return viewer_page("message.html", 403, title="Video bu saytda ochilmaydi",
                       text="Video faqat ruxsat berilgan saytlarda ko‘rsatiladi.")


@app.route("/v/<vid>")
def watch_video(vid):
    if not viewer_allowed():
        return denied()
    r = g.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    if not r:
        return viewer_page("message.html", 404, title="Video topilmadi", text="U o‘chirilgan bo‘lishi mumkin.")
    if not r["version"]:
        return viewer_page("message.html", 503, title="Video tayyorlanyapti", text="Birozdan keyin sahifani yangilang.")
    return viewer_page("player.html", title=r["title"], cfg={
        "title": r["title"], "token": c.page_token("v", vid),
        "items": [{"id": vid, "title": r["title"], "duration": r["duration"]}]})


@app.route("/s/<sid>")
def watch_series(sid):
    if not viewer_allowed():
        return denied()
    s = g.db.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
    if not s:
        return viewer_page("message.html", 404, title="Serial topilmadi", text="U o‘chirilgan bo‘lishi mumkin.")
    items = [{"id": e["video_id"], "season": e["season"], "episode": e["episode"], "title": e["title"],
              "duration": e["duration"]}
             for e in g.db.execute(
                 "SELECT e.*, v.duration FROM episodes e JOIN videos v ON v.id=e.video_id "
                 "WHERE e.series_id=? AND v.version>0 ORDER BY e.season, e.episode", (sid,))]
    if not items:
        return viewer_page("message.html", 503, title="Qismlar tayyorlanyapti", text="Birozdan keyin sahifani yangilang.")
    return viewer_page("player.html", title=s["title"], cfg={
        "title": s["title"], "series": sid, "token": c.page_token("s", sid), "items": items,
        "start": {"season": request.args.get("s", type=int), "episode": request.args.get("e", type=int)}})


@app.route("/play/<kind>/<ident>/<vid>")
def play(kind, ident, vid):
    """Player har bir qism uchun yangi vaqtinchalik m3u8 havola oladi."""
    if kind not in ("v", "s") or not c.check_page_token(kind, ident, request.args.get("t")):
        return bad("Sahifani yangilang.", 403)
    if kind == "v" and ident != vid:
        abort(404)
    if kind == "s" and not g.db.execute("SELECT 1 FROM episodes WHERE series_id=? AND video_id=?",
                                        (ident, vid)).fetchone():
        abort(404)
    r = video_row(vid)
    if not r["version"]:
        abort(404)
    hours = c.get_settings(g.db)["link_hours"]
    base = c.hls_base(vid, hours)
    audio = [{"name": a["name"], "lang": a["lang"], "default": a["default"]}
             for a in json.loads(r["audio"]) if not a.get("hidden")]
    resp = jsonify(src="%s/master.m3u8?v=%d" % (base, r["version"]),
                   poster="%s/poster.jpg?v=%d" % (base, r["version"]), audio=audio, ttl=hours * 3600,
                   levels=[{"q": l["q"], "w": l["w"]} for l in json.loads(r["levels"])])
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/v/<vid>.m3u8")
def direct_m3u8(vid):
    """O'z playeri bor saytlar uchun doimiy m3u8 manzil."""
    origin = request.headers.get("Origin") or request.headers.get("Referer")
    host = host_of(origin or "")
    if not (is_admin() or host == own_host() or c.host_allowed(g.db, host)):
        return bad("Bu domenga ruxsat berilmagan.", 403)
    r = g.db.execute("SELECT version FROM videos WHERE id=?", (vid,)).fetchone()
    if not r or not r["version"]:
        abort(404)
    resp = redirect(c.hls_base(vid, c.get_settings(g.db)["link_hours"]) + "/master.m3u8?v=%d" % r["version"])
    if request.headers.get("Origin"):
        resp.headers["Access-Control-Allow-Origin"] = request.headers["Origin"]
    resp.headers["Vary"] = "Origin, Referer"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.errorhandler(404)
def not_found(_):
    if request.path.startswith(("/api/", "/play/")):
        return bad("Topilmadi.", 404)
    return make_response(render_template("message.html", title="Sahifa topilmadi", text="Manzilni tekshiring."), 404)


# ---- faqat sinov uchun: nginx o'rniga bo'laklarni ilovaning o'zi beradi ------

if os.environ.get("TASMA_DEV") == "1":
    @app.route("/hls/<tok>/<int:exp>/<vid>/<path:name>")
    def dev_hls(tok, exp, vid, name):
        if tok != c.link_hash(vid, exp):
            abort(403)
        if exp < time.time():
            return "", 410
        resp = send_from_directory(os.path.join(c.HLS, vid), name, mimetype={
            "m3u8": "application/vnd.apple.mpegurl", "ts": "video/mp2t"}.get(name.rsplit(".", 1)[-1]))
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp
