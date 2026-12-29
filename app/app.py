"""Veb qism: boshqaruv paneli API, player sahifalari, domen tekshiruvi."""
import base64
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
import urllib.request
from functools import wraps
from urllib.parse import quote, urlsplit

from flask import (Flask, abort, g, jsonify, make_response, redirect,
                   render_template, request, send_file, send_from_directory, session)
from werkzeug.security import check_password_hash, generate_password_hash

import cluster
import probe
import vault
import common as c
import fetch as links
import geo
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


def viewer_ip():
    return request.headers.get("X-Real-IP") or request.remote_addr or "?"


@app.route("/login", methods=["POST"])
def login():
    ip = viewer_ip()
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
        g.db.execute("INSERT INTO login_fails(ip,at) VALUES(?,?)", (ip, now))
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
                           "error", "duration", "width", "height", "hls_size", "created", "tries")}
    d["levels"] = [l["q"] for l in json.loads(r["levels"])]
    d["fps"] = max([l.get("fps") or 0 for l in json.loads(r["levels"])], default=0)
    d["audio"] = [{k: a.get(k) for k in ("n", "name", "lang", "default", "hidden", "ch", "wide")} for a in json.loads(r["audio"])]
    d["subs"] = [{k: s.get(k) for k in ("n", "name", "lang", "default", "hidden", "own", "pic", "ready", "shift")} for s in json.loads(r["subs"])]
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
    d["why"] = r["why"]
    d["codec"], d["keep"], h = r["codec"], r["keep"], json.loads(r["hevc"] or "{}")
    d["hevc"] = {"error": h["error"]} if "error" in h else dict({k: h[k] for k in ("q", "range", "avg")}, size=int(h["avg"] * (r["duration"] or 0) / 8)) if h else None
    d["sizes"] = {l["q"]: int(l.get("avg", 0) * (r["duration"] or 0) / 8) for l in json.loads(r["levels"])}
    d["cover"], d["playable"], d["partial"] = bool(r["cover"]), r["version"] > 0, r["partial"] == 1
    return d


@app.route("/api/state")
@admin_api
def state():
    hours = c.get_settings(g.db)["link_hours"]
    rows = g.db.execute("SELECT * FROM videos ORDER BY created DESC").fetchall()
    fresh = {r["replaces"]: video_json(r, hours) for r in rows if r["replaces"]}      # almashtirilayotgan fayl eskisining o'zida ko'rinadi
    moving = {}                                   # boshqa serverga ko'chirilayotganlar: ro'yxatning o'zida ko'rinadi
    for k in g.db.execute("SELECT k.video_id, k.state, k.progress, k.error, n.name FROM copies k JOIN nodes n ON n.id=k.node_id WHERE k.state<>'ready' ORDER BY n.created"):
        moving.setdefault(k["video_id"], []).append({"name": k["name"], "state": k["state"], "progress": k["progress"], "error": k["error"]})
    videos = [dict(video_json(r, hours), swap=fresh.get(r["id"]), moving=moving.get(r["id"], [])) for r in rows if not r["replaces"]]
    series = []
    eps = {}
    for e in g.db.execute("SELECT * FROM episodes ORDER BY season, episode"):
        eps.setdefault(e["series_id"], []).append(
            {k: e[k] for k in ("video_id", "season", "episode", "title")})
    for s in g.db.execute("SELECT * FROM series ORDER BY created DESC"):
        series.append({"id": s["id"], "title": s["title"], "created": s["created"], "poster": c.series_poster(s, hours), "episodes": eps.get(s["id"], [])})
    domains = [r["domain"] for r in g.db.execute("SELECT domain FROM domains ORDER BY domain")]
    st = c.get_settings(g.db)
    st.pop("password")
    st.pop("update_check")
    live = live_stats()
    disk = shutil.disk_usage(c.DATA)
    return jsonify(videos=videos, series=series, domains=domains, settings=st, looks=c.LOOKS, server=server_info(),
                   geo={"ready": bool(geo.base()), "me": geo.country(viewer_ip())},
                   live=live and {"viewers": live["viewers"], "bps": live["bps"], "videos": live["videos"]},
                   disk={"free": disk.free, "total": disk.total}, vault=vault_state(), measured=(cluster.marks(g.db).get("main") or {}).get("v", 0))


def swap_target(d):
    """Fayl yangi videomi yoki mavjudining o'rnigami? (eski video yoki None, xato matni)"""
    if not d.get("replace"):
        return None, None
    old = video_row(str(d["replace"]))
    return (None, "Bu fayl hali tayyorlanyapti.") if old["replaces"] else (old, None)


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
        return bad("Fayl bo‘sh yoki nomi yo‘q.")
    old, wrong = swap_target(d)
    if wrong:
        return bad(wrong)
    # Uzilib qolgan yuklash davom ettiriladi. Telefon fayl nomini o'zgartirib berishi mumkin, shuning uchun
    # panel qaysi yuklashligini o'zi aytsa, hajmi bir xilligi yetarli
    if d.get("resume"):
        row = g.db.execute("SELECT * FROM videos WHERE id=? AND size=?", (str(d["resume"]), size)).fetchone()
        if not row or row["status"] not in ("uploading", "queued") or row["replaces"] != (old["id"] if old else ""):
            return bad("Bu yuklash endi yo‘q. Faylni boshidan yuklang.", 404)
        if row["received"] and row["filename"] != name and not d.get("compare"):      # mazmunini solishtirmaydigan eski sahifa
            return bad("Bu boshqa faylga o‘xshaydi: nomi mos emas. Panel sahifasini yangilab, qayta urinib ko‘ring.", 409)
        return upload_reply(row, d)
    row = None if d.get("fresh") else g.db.execute(
        "SELECT * FROM videos WHERE status='uploading' AND filename=? AND size=? AND replaces=? ORDER BY created DESC LIMIT 1",
        (name, size, old["id"] if old else "")).fetchone()
    if not row:
        free, gb = shutil.disk_usage(c.DATA).free, 1024 ** 3
        rest, make = c.pending(g.db)
        if size + rest + c.FREE_RESERVE > free:
            return bad("Diskda joy yetmaydi: fayl %.1f GB, bo‘sh joy %.1f GB%s." % (
                size / gb, free / gb, ", shundan %.1f GB yarmida turgan yuklashlarga kerak" % (rest / gb) if rest > 0.05 * gb else ""), 507)
        if size * 2 + rest + make + c.FREE_RESERVE > free and not d.get("anyway"):      # fayl sig'adi, tayyor nusxasi esa yo'q
            return jsonify(error="Fayl sig‘adi, lekin uni tayyorlashga joy yetmasligi mumkin: jami %.1f GB kerak, diskda %.1f GB bo‘sh." % (
                (size * 2 + rest + make + c.FREE_RESERVE) / gb, free / gb), tight=True), 507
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
        return bad("Kamida bitta havola qo‘ying.")
    if len(urls) > 100:
        return bad("Bir martada ko‘pi bilan 100 ta havola qo‘shish mumkin.")
    old, wrong = swap_target(d)
    if wrong or old and len(urls) > 1:
        return bad(wrong or "Bitta video o‘rniga bitta havola qo‘ying.")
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


@app.route("/api/videos/<vid>/data", methods=["PUT"])
@admin_api
def upload_chunk(vid):
    row = video_row(vid)
    if row["status"] != "uploading":
        return jsonify(received=row["received"]) if row["received"] >= row["size"] else bad("Yuklash bekor qilindi.", 404)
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
    # Oxirgi bo'lakda hajmi va holati bitta yozuvda o'zgaradi: orada server o'chsa, yuklash 100% da qotib qolmaydi
    full = done == row["size"]
    if not g.db.execute("UPDATE videos SET received=?, status=?, queued=? WHERE id=? AND received=? AND status='uploading'",
                        (done, "queued" if full else "uploading", time.time() if full else row["queued"], vid, offset)).rowcount:
        now = video_row(vid)
        return jsonify(error="offset", received=now["received"]), 409
    return jsonify(received=done)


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
        return "Sifatlar ro‘yxati noto‘g‘ri."
    have, kept = [l["q"] for l in json.loads(row["levels"])], c.original(row["hevc"])
    ask = bool(keep) and not kept and bool(have)
    if ask and not os.path.exists(c.source_path(vid)):
        return "Asl fayl o‘chirilgan. HEVC’ni asl holicha uzatish uchun videoni qaytadan yuklang."
    new = {x for x in q if x <= have[0] * 0.87} - set(have) if have else set()
    if new and not row["local"] and not os.path.exists(c.source_path(vid)):
        return "Bu video faqat node serverda, asl fayli esa o‘chirilgan. Avval “Serverlar” bo‘limida panel serveriga ham nusxa qo‘ying."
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
            return bad("Nom bo‘sh bo‘lmasin.")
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
        return "Ovozlarni video tayyor bo‘lgandan keyin o‘zgartirish mumkin."
    old = {a["n"]: a for a in json.loads(row["audio"])}
    new, names = [], set()
    for a in wanted if isinstance(wanted, list) else []:
        if not isinstance(a, dict) or a.get("n") not in old:
            return "Ovoz yo‘lagi topilmadi."
        item = dict(old.pop(a["n"]))
        item["name"] = str(a.get("name") or "").strip()[:80]
        item["hidden"] = bool(a.get("hidden"))
        item["default"] = bool(a.get("default")) and not item["hidden"]
        if not item["name"] or item["name"] in names:
            return "Har bir ovozning nomi bo‘lsin va nomlar takrorlanmasin."
        names.add(item["name"])
        new.append(item)
    if old:
        return "Ro‘yxat to‘liq emas. Sahifani yangilab, qayta urining."
    shown = [a for a in new if not a["hidden"]]
    if new and not shown:
        return "Kamida bitta ovoz ko‘rinib tursin."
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
            return "Subtitr topilmadi. Sahifani yangilang."
        item, shift = dict(old.pop(s["n"])), moment(s.get("shift") or 0)
        if not item.get("pic") or item.get("ready"):
            item["name"] = str(s.get("name") or "").strip()[:80]
            if not item["name"] or item["name"] in names:
                return "Har bir subtitrning nomi bo‘lsin va nomlar takrorlanmasin."
            if shift is None or abs(shift) > 3600:
                return "Surish vaqti soniyada yoziladi, masalan 1.5 yoki -2."
            names.add(item["name"])
            item["hidden"], item["default"], item["shift"] = bool(s.get("hidden")), bool(s.get("default")) and not s.get("hidden"), shift
        out.append(item)
    if [s for s in old.values() if not s.get("pic") or s.get("ready")]:
        return "Ro‘yxat to‘liq emas. Sahifani yangilab, qayta urining."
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
            return "Vaqt noto‘g‘ri: oxiri boshidan kamida 3 soniya keyin bo‘lsin."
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
        return bad("Subtitrni video tayyor bo‘lgandan keyin yuklash mumkin.")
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
        return bad("Qaysi qismniki ekani fayl nomidan bilinmadi. Nomida S01E05 kabi yozuv bo‘lsin yoki uni qismning o‘ziga yuklang.")
    return add_subs(fit[0], name, "%d-fasl %d-qism: " % (fit[0]["season"], fit[0]["episode"]))


def add_subs(row, name, part=""):
    vid = row["id"]
    if not 0 < (request.content_length or 0) <= subs.LIMIT:
        return bad("Subtitr fayli bo‘sh yoki juda katta.")
    cues = subs.parse(subs.decode(request.get_data()))
    if not cues:
        return bad("Bu faylda subtitr topilmadi. SRT, ASS yoki WebVTT fayl kerak.")
    lang = subs.guess(name, cues)
    g.db.execute("BEGIN IMMEDIATE")
    try:
        old = json.loads(video_row(vid)["subs"])
        n = max([99] + [s["n"] for s in old]) + 1
        base = title = NAMES.get(lang) or name.rsplit(".", 1)[0][:60] or "Subtitr"
        k = 2
        while title in {s["name"] for s in old}:
            title, k = "%s %d" % (base, k), k + 1
        os.makedirs(c.meta_path(vid), exist_ok=True)
        c.write_text(c.meta_path(vid, "%d.vtt" % n), subs.dump(cues))
        old.append({"n": n, "lang": lang, "name": title, "own": True, "v": int(time.time()), "hidden": False, "default": False, "shift": 0})
        g.db.execute("UPDATE videos SET subs=? WHERE id=?", (json.dumps(old, ensure_ascii=False), vid))
    finally:
        g.db.execute("COMMIT")
    return jsonify(dict(video_json(video_row(vid)), added=part + title, count=len(cues)))


@app.route("/api/videos/<vid>/subs/<int:n>", methods=["DELETE"])
@admin_api
def subs_delete(vid, n):
    video_row(vid)
    g.db.execute("BEGIN IMMEDIATE")
    try:
        left = [s for s in json.loads(video_row(vid)["subs"]) if s["n"] != n]
        g.db.execute("UPDATE videos SET subs=? WHERE id=?", (json.dumps(left, ensure_ascii=False), vid))
    finally:
        g.db.execute("COMMIT")
    for x in ("vtt", "json", "bin"):
        try:
            os.remove(c.meta_path(vid, "%d.%s" % (n, x)))
        except FileNotFoundError:
            pass
    return jsonify(video_json(video_row(vid)))


@app.route("/play/subs/<vid>/<int:n>.<any(json,bin):kind>")
def subs_pics(vid, n, kind):
    """Rasmli subtitr: ro'yxati va rasmlari. Rasmlarni player bir necha daqiqalik bo'laklab (Range) so'raydi."""
    if not c.check_page_token("t", "%s/%d" % (vid, n), request.args.get("t")):
        return bad("Sahifani yangilang.", 403)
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
        return bad("Sahifani yangilang.", 403)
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
        return bad("Rasmni video tayyor bo‘lgandan keyin qo‘yish mumkin.")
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
        return "Rasm hajmi 8 MB dan oshmasin."
    data, tmp = request.get_data(), path + ".%s.new" % secrets.token_hex(4)
    try:
        ok = data[:3] == b"\xff\xd8\xff" and not subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-v", "error", "-max_pixels", "40000000", "-f", "jpeg_pipe", "-i", "pipe:0", "-frames:v", "1",
             "-map_metadata", "-1", "-vf", "scale='min(1280,iw)':-2", "-q:v", "3", "-f", "mjpeg", tmp],
            input=data, capture_output=True, timeout=30).returncode and os.path.getsize(tmp) > 0
        if not ok:
            return "Bu rasm ochilmadi. JPG yoki PNG rasm tanlang."
        os.replace(tmp, path)
    except (OSError, subprocess.TimeoutExpired):
        return "Rasm saqlanmadi. Diskda joy borligini tekshirib, qayta urining."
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
        return bad("Bu video hozir navbatda yoki yuklanyapti.")
    if g.db.execute("SELECT 1 FROM videos WHERE replaces=?", (vid,)).fetchone():
        return bad("Bu videoning fayli almashtirilyapti. Avval yangi faylni yuklab bo‘ling yoki almashtirishni bekor qiling.")
    if row["url"] and row["queued"] is None:              # havoladan oxirigacha yuklanmagan: qolgan joyidan
        g.db.execute("UPDATE videos SET status='fetching', error=NULL, eta=NULL WHERE id=?", (vid,))
        return jsonify(ok=True)
    if not os.path.exists(c.source_path(vid)):            # pastroq sifatlar tayyor nusxaning o'zidan yangilanadi (worker.process)
        low = [l["q"] for l in json.loads(row["levels"])[1:]]
        if not row["version"] or not low:
            return bad("Asl fayl o‘chirilgan. Boshidan tayyorlash uchun videoni qaytadan yuklang.")
        if not row["local"]:
            return bad("Bu video faqat node serverda, asl fayli esa o‘chirilgan. Avval “Serverlar” bo‘limida panel serveriga ham nusxa qo‘ying.")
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
        n = g.db.execute("UPDATE videos SET status='error', eta=NULL, error='Yuklash to‘xtatildi.' WHERE id=? AND status='fetching'", (vid,)).rowcount
    else:
        n = g.db.execute("UPDATE videos SET status='error', eta=NULL, tries=0, error='Tayyorlash to‘xtatildi.' "
                         "WHERE id=? AND version=0 AND status IN ('queued','processing')", (vid,)).rowcount
    return jsonify(ok=True) if n else bad("Bu ish allaqachon tugagan.")


@app.route("/api/videos/<vid>", methods=["DELETE"])
@admin_api
def video_delete(vid):
    row = video_row(vid)
    for r in g.db.execute("SELECT id FROM videos WHERE replaces=?", (vid,)).fetchall():
        remove_video(r["id"])
    if row["replaces"]:                                # almashtirish bekor qilindi: eski video o'z holicha qoladi
        g.db.execute("UPDATE videos SET error='Fayl almashtirish bekor qilindi. To‘g‘ri faylni yuklang yoki shu faylni qayta tayyorlang.' "
                     "WHERE id=? AND version=0 AND status='error'", (row["replaces"],))
    remove_video(vid)
    return jsonify(ok=True)


@app.route("/api/videos/<vid>/source", methods=["DELETE"])
@admin_api
def source_delete(vid):
    row = video_row(vid)
    if row["status"] != "ready":
        return bad("Asl faylni faqat video tayyor bo‘lgandan keyin o‘chirish mumkin.")
    if not row["looked"]:
        return bad("Fayldagi subtitrlar hali olinmadi. Bir daqiqadan keyin qayta bosing.", 409)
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
        return bad(wrong or "Bitta video o‘rniga bitta fayl tanlang.")
    names = [x for x in names if files.get(x)]
    for name in names:                                         # avval hammasi tekshiriladi: yarmi olinib, yarmi qolib ketmaydi
        if not os.access(os.path.join(c.IMPORT, name), os.R_OK):
            return bad("“%s” faylini o‘qishga ruxsat yo‘q. Serverda: chmod 644 bilan ruxsat bering." % name)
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
        return c.place(g.db, sid, vid, name)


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
    g.db.execute("INSERT INTO series(id,title,created) VALUES(?,?,?)", (sid, title, time.time()))
    return jsonify(id=sid)


@app.route("/api/series/<sid>", methods=["PATCH", "DELETE"])
@admin_api
def series_edit(sid):
    series_row(sid)
    if request.method == "DELETE":  # videolarning o'zi qoladi
        g.db.execute("DELETE FROM series WHERE id=?", (sid,))
        forget_stats("s:" + sid)
        shutil.rmtree(os.path.join(c.HLS, sid), ignore_errors=True)
        return jsonify(ok=True)
    d, title = body(), None
    if "title" in d:
        title = str(d["title"]).strip()[:200]
        if not title:
            return bad("Serial nomini yozing.")
    if "episodes" in d:
        rows, seen = [], set()
        try:
            for e in d["episodes"]:
                s, n = int(e["season"]), int(e["episode"])
                if not (0 <= s <= 999 and 0 <= n <= c.LAST):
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
            g.db.executemany("INSERT INTO episodes(series_id,video_id,season,episode,title) VALUES(?,?,?,?,?)", rows)
            g.db.execute("COMMIT")
        except sqlite3.IntegrityError:
            g.db.execute("ROLLBACK")
            return bad("Tanlangan videolardan biri o‘chirilgan yoki takrorlangan. Sahifani yangilang.")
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

@app.route("/api/domains", methods=["POST"])
@admin_api
def domain_add():
    d = c.clean_domain(body().get("domain"))
    if not d:
        return bad("Domenni shunday yozing: sayt.uz")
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
        return bad("Domenni shunday yozing: panel.sayt.uz")
    kind = "video" if body().get("kind") == "video" else "panel"
    email = str(body().get("email") or "").strip()
    if email and not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", email):
        return bad("Email noto‘g‘ri yozilgan.")
    now = server_info()
    if (now["https"] and now["domain"] == d) or (now["video_https"] and now["video"] == d):
        return bad("Bu domen allaqachon ulangan.")
    if kind == "video" and not now["https"]:
        return bad("Avval panel domenini ulang.")
    if g.db.execute("SELECT 1 FROM nodes WHERE url=?", ("https://" + d,)).fetchone():
        return bad("Bu domen node serverga berilgan.")
    if domain_job()["state"] == "running":
        return bad("Domen ulanyapti. Tugashini kuting.", 409)
    try:
        socket.getaddrinfo(d, 80, type=socket.SOCK_STREAM)
    except OSError:
        return bad("%s uchun DNS yozuvi topilmadi. A yozuvini%s qo‘shing. Yangi yozuv 10–30 daqiqada ishga tushadi."
                   % (d, " (qiymati %s)" % now["ip"] if now["ip"] else ""))
    ask_root("domain", "%s\n%s\n%s\n" % (d, email, kind))
    return jsonify(domain=d)


# ---- yangilash ---------------------------------------------------------------

REF = os.environ.get("TASMA_REF") or "main"
RAW = "https://raw.githubusercontent.com/okebrat/Tasma/%s/" % REF


def fetch(url):
    with urllib.request.urlopen(url, timeout=8) as r:
        return r.read(200000).decode("utf-8", "replace")


def new_notes(text, have):
    """CHANGELOG.md dan hozirgi versiyadan keyingi o'zgarishlar."""
    out = []
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, rest = part.partition("\n")
        if c.version_key(head) <= c.version_key(have):
            continue
        out += [l[2:].strip() for l in rest.splitlines() if l.startswith("- ")]
    return out[:30]


@app.route("/api/update", methods=["GET", "POST"])
@admin_api
def update():
    have, now = c.app_version(), time.time()
    seen = c.get_settings(g.db)["update_check"] or {}
    if request.method == "POST":
        if root_job("update", 1800)["state"] == "running":
            return bad("Yangilash ketyapti. Tugashini kuting.", 409)
        ask_root("update", "yangila\n")
        return jsonify(ok=True)
    error = None
    if request.args.get("fresh") or seen.get("at", 0) < now - 6 * 3600 or seen.get("have") != have:
        try:
            latest = fetch(RAW + "app/VERSION").strip()
            if not c.version_key(latest):
                raise ValueError(latest)
            newer = c.version_key(latest) > c.version_key(have)
            seen = {"at": now, "have": have, "latest": latest,
                    "notes": new_notes(fetch(RAW + "CHANGELOG.md"), have) if newer else []}
            c.set_setting(g.db, "update_check", seen)
        except (OSError, ValueError):
            error = "GitHub’dan yangi versiyani bilib bo‘lmadi. Birozdan keyin qayta tekshiring."
    latest = seen.get("latest") or have
    return jsonify(version=have, latest=latest, newer=c.version_key(latest) > c.version_key(have),
                   notes=seen.get("notes") or [], checked=seen.get("at"), error=error, job=root_job("update", 1800))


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
            return bad("Avval “Domenlar” bo‘limida panel serverining domenini ulang: serverlar u bilan HTTPS orqali gaplashadi.")
        d = body()
        domain = c.clean_domain(d.get("domain"), keep_www=True)
        if not domain or re.fullmatch(r"[\d.]+|localhost", domain):
            return bad("Har bir server uchun alohida domen kerak, masalan n1.sayt.uz")
        url = "https://" + domain
        if domain in (server_info()["domain"], server_info()["video"]) or g.db.execute("SELECT 1 FROM nodes WHERE url=?", (url,)).fetchone():
            return bad("Bu domen band. Har bir serverning o‘z domeni bo‘lsin.")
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
                    "error": k.get("error", [0, 0, None])[2], "sole": cluster.sole(g.db, n["id"])})
    here = g.db.execute("SELECT COUNT(*) n, COALESCE(SUM(local),0) l, COALESCE(SUM(local*hls_size),0) size FROM videos WHERE version>0").fetchone()
    back, room = cluster.returning(g.db)
    pull = live.get("pull") or {}
    row = pull and g.db.execute("SELECT v.title, s.title series, e.season, e.episode FROM videos v LEFT JOIN episodes e ON e.video_id=v.id LEFT JOIN series s ON s.id=e.series_id WHERE v.id=?", (pull["id"],)).fetchone()
    pull = {"title": "%s, %d-fasl %d-qism" % (row["series"], row["season"], row["episode"]) if row["series"] else row["title"], "part": pull["part"]} if row else None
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
            return jsonify(error="%d ta video faqat shu serverda turibdi." % left, sole=left), 409
        g.db.execute("DELETE FROM nodes WHERE id=?", (nid,))
        g.db.execute("DELETE FROM checks WHERE node IN (?,?)", (nid, "want:" + nid))
        return jsonify(ok=True)
    d = body()
    if "name" in d:
        g.db.execute("UPDATE nodes SET name=? WHERE id=?", (str(d["name"]).strip()[:60] or urlsplit(n["url"]).netloc, nid))
    if "capacity" in d:
        if not re.fullmatch(r"\d{0,7}", str(d["capacity"] or "")):
            return bad("Cheklovni Mbit/s da yozing, masalan 500. Kerak bo‘lmasa, bo‘sh qoldiring.")
        g.db.execute("UPDATE nodes SET cap=? WHERE id=?", (int(d["capacity"] or 0), nid))
    if "state" in d:
        if d["state"] not in ("active", "paused", "drain") or n["state"] == "new":
            return bad("Server hali ulanmagan.")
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
        return bad("Server hozir ishlamayapti.")
    if nid == "main" and not any(cluster.can_check(n) for n in ups):
        return bad("Panel serverini boshqa server o‘lchaydi. Avval yangilangan server ulangan bo‘lishi kerak.")
    if not probe.subject(g.db, nid):
        return bad("O‘lchash uchun bu serverda kamida bitta tayyor video turishi kerak.")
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
                            "error": r["error"], "part": "%s, %d-fasl %d-qism" % (r["series"], r["season"], r["episode"]) if r["series"] else ""} for r in rows])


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
        {"name": r["name"], "state": r["state"], "progress": r["progress"], "error": r["error"]} for r in rows])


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
        return bad("Buyruq eskirgan yoki allaqachon ishlatilgan. Panelda yangi buyruq oling.", 403)
    return jsonify(r)


def node_api(fn):
    @wraps(fn)
    def inner(*a, **kw):
        n = cluster.auth(g.db, request.headers.get("Authorization"))
        return fn(n, *a, **kw) if n else bad("Bu server paneldan olib tashlangan.", 401)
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
    return jsonify(want=want, seq=seq, app=c.app_version(), panels=[p for p in panels if p], probe=check, vault=vault.note() or None)


@app.route("/api/node/vault")
@node_api
def node_vault(n):
    """Bazaning kunlik zaxirasi: node uni o'zida saqlab turadi."""
    if not vault.note():
        return bad("Zaxira hali olinmagan.", 404)
    return send_file(vault.FILE, mimetype="application/gzip", conditional=False, max_age=0)


@app.route("/api/vault", methods=["POST"])
@admin_api
def vault_now():
    if not any(cluster.online(n) and vault.able(n) for n in g.db.execute("SELECT * FROM nodes")):
        return bad("Zaxira boshqa serverda saqlanadi. Hozir ishlab turgan server yo‘q.")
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
    return jsonify(out) if out else bad("Bunday video yo‘q.", 404)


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
    live = live_stats()
    see = cluster.picture(g.db, time.time(), ns)
    parts = [(cluster.capacity(n["cap"], x), n["cap"] or x.get("measured")) for n in ns if cluster.online(n) for x in [see(n["id"], cluster.loads(n["live"], {}))]]
    mine = see("main", (live or {}).get("main") or {})
    if not parts or st["main_role"] == "stream":
        parts.append((cluster.main_capacity(st, mine), st["channel_mbps"] or mine.get("measured")))
    # Birortasining tezligi hali noma'lum bo'lsa, foiz ko'rsatilmaydi: taxminiy raqam chalg'itardi
    cap = sum(p[0] for p in parts) if all(p[1] for p in parts) else 0
    return jsonify(live=live, day=day, views=views, capacity=round(cap / 1e6), nodes=len(ns))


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
    rows = g.db.execute(
        "SELECT t/?*? b, SUM(bytes) bytes, MAX(viewers) viewers FROM %s WHERE t>=? %s GROUP BY b"
        % (("stats_video", "AND vid=?") if vid else ("stats_total", "")), (step, step, first, *([vid] if vid else [])))
    got = {r["b"]: r for r in rows}
    out = []
    for t in range(first, now + 1, step):
        r = got.get(t)
        secs = max(60, min(step, now - t))    # oxirgi, hali tugamagan oraliq
        out.append([t, int(r["bytes"] * 8 / secs) if r else 0, r["viewers"] if r else 0, r["bytes"] if r else 0])
    if len(out) > 1 and now - out[-1][0] < 120:
        out.pop()                             # yangi boshlangan oraliq hali bazaga yozilmagan
    return jsonify(step=step, points=out)


def check_ads(new, old):
    """Reklama sozlamalari: faqat yuborilgan bo'lim o'zgaradi. Xato bo'lsa, ValueError tushunarli matn bilan."""
    if not isinstance(new, dict):
        raise ValueError("Reklama sozlamasi noto‘g‘ri.")
    out = json.loads(json.dumps(old))

    def number(v, name, lo, hi):
        v = str(v if v is not None else "").strip() or "0"
        if not re.fullmatch(r"[0-9]{1,12}", v) or not lo <= int(v) <= hi:
            raise ValueError("“%s” maydoniga %s yozing." % (name, "%d dan %d gacha son" % (lo, hi) if hi < 10000 else "faqat raqam"))
        return int(v)

    y = new.get("yandex")
    if isinstance(y, dict):
        page, blocks = str(y.get("page") or "").strip(), {}
        m = re.fullmatch(r"R-[A-Z]+-(\d+)(?:-\d+)?", page, re.I)
        if m:
            page = m.group(1)
        for key, name in (("pre", "Blok ID"), ("mid", "Film orasidagi blok ID")):
            v = str(y.get(key) or "").strip()
            m = re.fullmatch(r"R-[A-Z]+-(\d+)-(\d+)", v, re.I)          # kabinetdagi to'liq ko'rinishi: R-V-123456-1
            if m:
                if page not in ("", "0", m.group(1)):
                    raise ValueError("“%s” boshqa Page ID ga tegishli: %s." % (name, m.group(1)))
                page, v = m.groups()
            blocks[key] = number(v, name, 0, 10 ** 9)
        out["yandex"] = {"on": bool(y.get("on")), "page": number(page, "Page ID", 0, 10 ** 12), "category": number(y.get("category"), "Kategoriya", 0, 10 ** 9),
                         "every": number(y.get("every"), "Film orasida, har necha daqiqada", 0, 180), **blocks}
        if out["yandex"]["on"] and not out["yandex"]["page"]:
            raise ValueError("Yandex reklamasini yoqish uchun Page ID (partnerId) ni yozing.")
    v = new.get("vast")
    if isinstance(v, dict):
        url = str(v.get("url") or "").strip()
        if url and (len(url) > 3000 or not re.fullmatch(r"https://[^\s\"'<>]+", url)):
            raise ValueError("VAST havolasi https:// bilan boshlansin va ichida bo‘sh joy bo‘lmasin.")
        out["vast"] = {"on": bool(v.get("on")), "url": url, "pre": number(v.get("pre"), "Film boshida nechta", 0, 4), "mid": number(v.get("mid"), "Film davomida yana necha marta", 0, 10)}
        if out["vast"]["on"] and not url:
            raise ValueError("VAST reklamasini yoqish uchun havolani yozing.")
        if out["vast"]["on"] and not out["vast"]["pre"] + out["vast"]["mid"]:
            raise ValueError("VAST film boshida yoki davomida kamida bir marta chiqsin.")
    if "gap" in new:
        out["gap"] = number(new["gap"], "Reklamalar orasi, soniya", 5, 7200)
    return out


def player_ads():
    """Playerga beriladigan reklama: faqat yoqilganlari. Panelda chiqmaydi, u yerda "Tekshirib ko'rish" bilan sinaladi."""
    test = request.args.get("reklama") if is_admin() else None
    if is_admin() and test not in ("yandex", "vast", "hammasi"):
        return {}
    ads, out = c.get_settings(g.db)["ads"], {}
    for kind, need in (("yandex", "page"), ("vast", "url")):
        if ads[kind][need] and (test == kind or test in (None, "hammasi") and ads[kind]["on"]):
            out[kind] = {k: x for k, x in ads[kind].items() if k != "on"}
    if test == "vast" and out:
        out["vast"]["pre"] = 1                # bittasi tekshiriladi, ketma-ketlik "hammasi" bilan ko'riladi
    return {"roll": dict(out, gap=ads["gap"]), "test": bool(test)} if out else {}


def player_extra():
    """Reklama va burchakdagi yozuv: o'z matni bo'lmasa, player ochilgan saytning nomi."""
    st = c.get_settings(g.db)
    out, mark = player_ads(), st["mark"]
    out["look"] = st["look"]
    if mark["on"]:
        first = g.db.execute("SELECT domain FROM domains ORDER BY domain").fetchone()      # panelda yoki manzil kelmasa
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
    names = {2: "Yo‘l boshi", 3: "Tog‘ ortidagi qishloqda o‘tgan uzun qish va kutilmagan mehmonlar haqida", 5: "Qaytish"}      # uzun nom ham sig'ishi ko'rinib tursin
    scene = lambda e: "data:image/svg+xml," + quote(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 9'><path fill='hsl(%d 45%% 62%%)' d='M0 0h16v9H0z'/><circle cx='%d' cy='3' r='1.2' fill='#ffd9a0'/>"
        "<path fill='#2f5361' d='M0 5l16 3v1H0z'/><path fill='#1d3340' d='M16 4L0 8v1h16z'/></svg>" % (e * 40, 3 + e % 11))
    items = [{"id": "namuna%d%d" % (s, e), "season": s, "episode": e, "title": names.get(e, "") if s == 2 else "", "duration": 2520 + 60 * e,
              "poster": scene(e)} for s in (1, 2, 3) for e in range(1, 25 if s == 1 else 9)]
    cfg = {"title": "Serial nomi", "series": "namuna", "items": items, "start": {"season": 2, "episode": 3}} if kind == "serial" else \
        {"title": "Film nomi", "items": [{"id": "namuna", "title": "", "duration": 6480}]}
    return viewer_page("player.html", title="Namuna", cfg=dict(cfg, token="", demo=True, look=c.get_settings(g.db)["look"]))


@app.route("/api/settings", methods=["PATCH"])
@admin_api
def settings_save():
    d = body()
    if "qualities" in d:
        q = quality_list(d["qualities"])
        if q is None:
            return bad("Sifatlar ro‘yxati noto‘g‘ri.")
        c.set_setting(g.db, "qualities", q)
    for k in ("split", "hevc"):
        if k in d:
            c.set_setting(g.db, k, bool(d[k]))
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
    if "channel_mbps" in d:
        try:
            m = int(d["channel_mbps"] or 0)
        except (TypeError, ValueError):
            m = -1
        if not 0 <= m <= 1000000:
            return bad("Kanal kengligini Mbit/s da yozing, masalan 1000.")
        c.set_setting(g.db, "channel_mbps", m)
    if "copies" in d or "main_role" in d:
        st = c.get_settings(g.db)
        n, role = str(d.get("copies", st["copies"])), d.get("main_role", st["main_role"])
        if n not in ("-1", "0", "1", "2", "3"):
            return bad("Nusxalar soni noto‘g‘ri tanlangan.")
        if role not in ("backup", "stream", "none"):
            return bad("Panel serverining vazifasi noto‘g‘ri tanlangan.")
        if n == "-1" and role == "none":
            if "main_role" in d:
                return bad("Videolar faqat panel serverida tursa, ularni u yerdan o‘chirib bo‘lmaydi.")
            role = "backup"
        if role != "none" and (st["main_role"] == "none" or n == "-1"):      # boshqa serverlardagi videolar panelga qaytadi
            back, room = cluster.returning(g.db)
            if back > room:
                return bad("Panel serverining diskida joy yetmaydi: %.1f GB qaytishi kerak, %.1f GB joy bor." % (back / 2 ** 30, max(0, room) / 2 ** 30))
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
    if "mark" in d:
        m = d["mark"] if isinstance(d["mark"], dict) else {}
        c.set_setting(g.db, "mark", {"on": bool(m.get("on")), "text": " ".join(str(m.get("text") or "").split())[:40]})
    if "look" in d:
        try:
            c.set_setting(g.db, "look", check_look(d["look"]))
        except (KeyError, TypeError, ValueError):
            return bad("Player ko‘rinishi noto‘g‘ri tanlangan.")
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


def away(row):
    """Video tomoshabin turgan davlatda yopiqmi? Panel egasi hamma videoni ko'raveradi."""
    if is_admin():
        return False
    return geo.closed(json.loads(row["geo"]) if row["geo"] else c.get_settings(g.db)["geo"], viewer_ip())


def not_here():
    return viewer_page("message.html", 451, title="Kontent sizning hududingizda ko‘rsatilmaydi", globe=True,
                       text="VPN yoqilgan bo‘lsa, uni o‘chirib, sahifani yangilang.",
                       more=["Контент недоступен в вашем регионе", "This content is not available in your region"])


@app.route("/v/<vid>")
def watch_video(vid):
    if not viewer_allowed():
        return denied()
    r = g.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    if not r:
        return viewer_page("message.html", 404, title="Video topilmadi", text="U o‘chirilgan bo‘lishi mumkin.")
    if away(r):
        return not_here()
    if not r["version"]:
        return viewer_page("message.html", 503, title="Video tayyorlanyapti", text="Tayyor bo‘lishi bilan shu yerda o‘zi ochiladi.", again=10)
    return viewer_page("player.html", title=r["title"], cfg={
        "title": r["title"], "token": c.page_token("v", vid),
        "items": [{"id": vid, "title": r["title"], "duration": r["duration"]}], **player_extra()})


@app.route("/s/<sid>")
def watch_series(sid):
    if not viewer_allowed():
        return denied()
    s = g.db.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
    if not s:
        return viewer_page("message.html", 404, title="Serial topilmadi", text="U o‘chirilgan bo‘lishi mumkin.")
    rows = g.db.execute("SELECT e.*, v.id, v.version, v.cover, v.duration, v.geo FROM episodes e JOIN videos v ON v.id=e.video_id "
                        "WHERE e.series_id=? AND v.version>0 ORDER BY e.season, e.episode", (sid,)).fetchall()
    if rows and all(away(e) for e in rows):       # bir qismi yopiq bo'lsa, player o'sha qismda aytadi
        return not_here()
    hours = c.get_settings(g.db)["link_hours"]
    items = [{"id": e["video_id"], "season": e["season"], "episode": e["episode"], "title": e["title"],
              "duration": e["duration"], "poster": c.poster_path(e, hours)} for e in rows]
    if not items:
        return viewer_page("message.html", 503, title="Qismlar tayyorlanyapti", text="Tayyor bo‘lishi bilan shu yerda o‘zi ochiladi.", again=10)
    return viewer_page("player.html", title=s["title"], cfg={
        "title": s["title"], "series": sid, "token": c.page_token("s", sid), "items": items,
        "start": {"season": request.args.get("s", type=int), "episode": request.args.get("e", type=int)}, **player_extra()})


def play_subs(r):
    out = []
    for s in json.loads(r["subs"]):
        if s.get("hidden") or s.get("pic") and not s.get("ready"):
            continue
        link = "/play/subs/%s/%d.%%s?v=%d%s&t=%s" % (r["id"], s["n"], s.get("v", 0), "s%d" % round(s["shift"] * 100) if s.get("shift") else "", c.page_token("t", "%s/%d" % (r["id"], s["n"])))
        out.append({"name": s["name"], "lang": s["lang"], "default": bool(s.get("default")), "url": link % ("json" if s.get("pic") else "vtt"), "pics": link % "bin" if s.get("pic") else None})
    return out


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
    if away(r):
        return bad("Video sizning hududingizda ko‘rsatilmaydi.", 451)
    hours = c.get_settings(g.db)["link_hours"]
    who = re.sub(r"[^a-z0-9]", "", request.args.get("w", ""))[:16] or secrets.token_hex(8)
    who = "0" if is_admin() else "p" + who
    if request.args.get("slow"):                  # player solishtirib ko'rdi: bu server sekin, boshqasi tez
        if cluster.known(g.db, request.args["slow"]):
            cluster.complain(g.db, request.args["slow"], who)
        return "", 204
    if cluster.known(g.db, request.args.get("try", "")):      # hozir solishtiryapti: bo'lak shu serverning o'zidan olib berilmasin
        cluster.complain(g.db, request.args["try"] + "?", who)
    server, more = cluster.pick(g.db, r, c.get_settings(g.db), set(request.args.get("not", "").split(",")[:8]))
    if server == "none":
        return bad("Video turgan server vaqtincha ishlamayapti. Birozdan keyin qayta urining.", 503)
    base = cluster.base_url(server, vid, r["version"], hours, who)
    audio = [{"name": a["name"], "lang": a["lang"], "default": a["default"], "ch": a.get("ch", 2), "dir": "a%d" % a["n"], "wide": a.get("wide") and "a%d" % a["wide"]}
             for a in json.loads(r["audio"]) if not a.get("hidden")]
    tail, hevc = "?v=%d-%s" % (r["version"], cluster.rev(r)), c.original(r["hevc"])
    if hevc:                                      # player buni faqat qurilma ocha olsa tanlaydi
        hevc["src"] = base + "/hevc.m3u8" + tail
    poster = c.poster_path(r, hours, who)
    if kind == "s" and not r["cover"]:             # umumiy rasm hamma qismda; alohida rasm yuklangan qismda o'ziniki qoladi
        poster = c.series_poster(g.db.execute("SELECT * FROM series WHERE id=?", (ident,)).fetchone(), hours, who) or poster
    resp = jsonify(base=base, src=base + "/master.m3u8" + tail, hevc=hevc,
                   node=server["id"] if server else "main", more=more,
                   # Zaxiradagi panel serveri: asosiysi tiklangach player qaytadi. Hozir hamma node o'chiq bo'lsa ham shunday
                   spare=not server and c.get_settings(g.db)["main_role"] != "stream" and bool(g.db.execute("SELECT 1 FROM nodes WHERE state='active'").fetchone()),
                   poster=poster, audio=audio, subs=play_subs(r), frame=None if r["whole"] else json.loads(r["frame"] or "[]") or None, skips={k: [s["a"], s["b"]] for k, s in json.loads(r["skips"]).items() if s.get("b")}, partial=r["partial"] == 1, ttl=hours * 3600,
                   levels=[{"q": l["q"], "w": l["w"], "fps": l.get("fps"), "avg": l.get("avg", 0)} for l in json.loads(r["levels"])])
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/v/<vid>.m3u8")
def direct_m3u8(vid):
    """O'z playeri bor saytlar uchun doimiy m3u8 manzil."""
    origin = request.headers.get("Origin") or request.headers.get("Referer")
    host = host_of(origin or "")
    if not (is_admin() or host == own_host() or c.host_allowed(g.db, host)):
        return bad("Bu domenga ruxsat berilmagan.", 403)
    r = g.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    if not r or not r["version"]:
        abort(404)
    if away(r):
        return bad("Video sizning hududingizda ko‘rsatilmaydi.", 451)
    server, _ = cluster.pick(g.db, r, c.get_settings(g.db))
    if server == "none":
        return bad("Video turgan server vaqtincha ishlamayapti.", 503)
    who = "0" if is_admin() else "x" + secrets.token_hex(8)
    resp = redirect(cluster.base_url(server, vid, r["version"], c.get_settings(g.db)["link_hours"], who)
                    + "/master.m3u8?v=%d-%s" % (r["version"], cluster.rev(r)))
    if request.headers.get("Origin"):
        resp.headers["Access-Control-Allow-Origin"] = request.headers["Origin"]
    resp.headers["Vary"] = "Origin, Referer"
    resp.headers["Cache-Control"] = "no-store"
    return resp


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
    r = g.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    return c.poster_path(r, c.get_settings(g.db)["link_hours"]) if r and r["version"] else ""


def send_poster(path):
    """Imzolangan rasmga yo'naltiradi. Begona sayt uni o'zida ko'rsata olmaydi."""
    origin = request.headers.get("Origin") or request.headers.get("Referer")
    if origin and not is_admin():
        host = host_of(origin)
        if not (host == own_host() or c.host_allowed(g.db, host)):
            return bad("Bu domenga ruxsat berilmagan.", 403)
    if not path:
        abort(404)
    resp = redirect(path)
    resp.headers["Vary"] = "Origin, Referer"
    resp.headers["Cache-Control"] = "private, max-age=300"
    return resp


@app.errorhandler(404)
def not_found(_):
    if request.path.startswith(("/api/", "/play/")):
        return bad("Topilmadi.", 404)
    return make_response(render_template("message.html", title="Sahifa topilmadi", text="Manzilni tekshiring."), 404)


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
            path = os.path.join(c.HLS, vid, name)
            size = os.path.getsize(path) if os.path.exists(path) else 0
            resp = send_from_directory(os.path.join(c.HLS, vid), name, mimetype={
                "m3u8": "application/vnd.apple.mpegurl", "ts": "video/mp2t", "m4s": "video/mp4", "mp4": "video/mp4"}.get(name.rsplit(".", 1)[-1]))
        _udp.sendto(("<190>tasma: %.3f %s %s %s %d 0.100 %d" % (time.time(), vid, who, name, size, resp.status_code)).encode(),
                    ("127.0.0.1", int(os.environ.get("TASMA_STATS_PORT", 8098))))
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp
