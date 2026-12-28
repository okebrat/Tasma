"""Node serverlar: qaysi video qaysi serverda turadi va tomoshabin qayerga yuboriladi.

Panel – bosh server: ro'yxat, tayyorlash va rejalashtirish shu yerda. Node serverlar
panelga har bir necha soniyada o'zi murojaat qiladi (node.py), panel ularga ulanmaydi.

Doimiy nusxa bir-ikki joyda turadi. Istalgan node istalgan videoni uzata oladi: o'zida
bo'lmagan bo'lakni nusxasi bor serverdan bir marta olib, keshda saqlaydi.
"""
import hashlib
import json
import os
import random
import re
import secrets
import shutil
import time

import common as c

FRESH = 20           # shuncha soniya jim turgan server ishlamayapti deb olinadi
LOST = 900           # shundan keyin undagi nusxalar boshqa serverga qayta ko'chiriladi
SPILL = 0.6          # nusxa turgan serverlar kanali shundan oshsa, kesh node'lar ham ulanadi
DEV = os.environ.get("TASMA_DEV") == "1"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def loads(text, default):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return default


def rev(row):
    """Ovoz nomi yoki tartibi o'zgarsa, node faqat master.m3u8 ni yangilaydi."""
    return digest(row["levels"] + row["audio"] + row["hevc"])[:12]


def online(n, now=None):
    return n["seen"] > (now or time.time()) - FRESH and (DEV or bool(loads(n["info"], {}).get("https")))


def bps_of(n, now=None):
    return loads(n["live"], {}).get("bps", 0) if online(n, now) else 0


def main_live():
    try:
        with open(os.path.join(c.RUN_STATS, "live.json")) as f:
            d = json.load(f)
        return d if d["at"] > time.time() - 15 else None
    except (OSError, ValueError, KeyError):
        return None


# ---- tomoshabinni serverga yo'naltirish ----------------------------------------

def _room(capacity, bps):
    cap = (capacity or 1000) * 1e6
    return max(cap * 0.95 - bps, cap * 0.02), bps / cap


def holders(con, vid, version):
    return con.execute("SELECT n.* FROM copies k JOIN nodes n ON n.id=k.node_id "
                       "WHERE k.video_id=? AND k.state='ready' AND k.version=?", (vid, version)).fetchall()


def pick(con, video, settings, avoid=()):
    """(server, boshqa serverlar soni) qaytaradi; server None bo'lsa – panel serverining o'zi.

    Avval nusxasi bor serverlar olinadi: kesh node'dan uzatish ichki trafikni oshiradi. Ular
    band bo'lib borgani sari kesh node'lar bittadan qo'shiladi. Bitta video uchun tartib doim
    bir xil, shuning uchun uning tomoshabinlari bir xil node'larga tushadi va kesh yaxshi ishlaydi.
    """
    now = time.time()
    live = main_live() or {}
    mine = _room(settings["channel_mbps"], (live.get("main") or live).get("bps", 0))
    own = {n["id"] for n in holders(con, video["id"], video["version"]) if online(n, now)}
    me = ("main", None, mine) if video["local"] else None
    if not own and not me:
        return "none", 0                                  # nusxasi bor birorta server ishlamayapti
    ups = [(n["id"], n, _room(n["capacity"], bps_of(n, now))) for n in con.execute("SELECT * FROM nodes WHERE state!='new'")
           if online(n, now)]
    first = [x for x in ups if x[1]["state"] == "active" and x[0] in own]
    if me and settings["main_role"] == "stream":
        first.append(me)
    rest = sorted((x for x in ups if x[1]["state"] == "active" and x[0] not in own),
                  key=lambda x: digest(video["id"] + x[0]))
    weak = [x for x in ups if x[1]["state"] != "active" and x[0] in own]
    every = first + rest + weak + ([me] if me and me not in first else [])

    pool = [x for x in first if x[0] not in avoid]
    for x in rest:
        if pool and min(p[2][1] for p in pool) < SPILL:
            break
        if x[0] not in avoid:
            pool.append(x)
    if me and me not in pool and "main" not in avoid and (not pool or all(x[2][1] > 0.9 for x in pool)):
        pool.append(me)                                   # zaxira: boshqalar ishlamasa yoki to'lib qolsa
    pool = pool or [x for x in weak if x[0] not in avoid] or every
    chosen = random.choices(pool, weights=[x[2][0] for x in pool])[0]
    return chosen[1], len(every) - 1


def base_url(server, vid, ver, hours, who):
    """Tanlangan serverdagi imzolangan manzil."""
    if server is None:
        return c.hls_base(vid, ver, hours, who)
    return server["url"] + c.hls_base(vid, ver, hours, who, server["link_secret"])


# ---- node bilan muloqot ----------------------------------------------------------

def new_join(con, node_id):
    token = secrets.token_hex(16)
    con.execute("UPDATE nodes SET join_hash=?, join_until=? WHERE id=?", (digest(token), time.time() + 86400, node_id))
    return "%s.%s" % (node_id, token)


def join(con, token):
    nid, _, secret = str(token).partition(".")
    n = con.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone()
    if not n or not n["join_hash"] or n["join_until"] < time.time() \
            or not secrets.compare_digest(n["join_hash"], digest(secret)):
        return None
    key, link = secrets.token_hex(24), secrets.token_hex(24)
    con.execute("UPDATE nodes SET key_hash=?, link_secret=?, join_hash='', state=CASE state WHEN 'new' THEN 'active' ELSE state END "
                "WHERE id=?", (digest(key), link, nid))
    con.execute("UPDATE copies SET state='wait' WHERE node_id=?", (nid,))
    return {"key": "%s.%s" % (nid, key), "link_secret": link}


def auth(con, header):
    nid, _, key = (header or "").removeprefix("Bearer ").partition(".")
    n = con.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone()
    return n if n and n["key_hash"] and secrets.compare_digest(n["key_hash"], digest(key)) else None


def _num(x, top=1e15):
    return max(0, min(top, x)) if isinstance(x, (int, float)) and x == x else 0


def ingest(con, n, body, now=None):
    now = now or time.time()
    live = body.get("live") if isinstance(body.get("live"), dict) else {}
    videos = {str(k)[:40]: [int(_num(v[0])), int(_num(v[1]))] for k, v in list((live.get("videos") or {}).items())[:5000]}
    live = {"viewers": int(_num(live.get("viewers"))), "bps": int(_num(live.get("bps"))),
            "tx": int(_num(live.get("tx"))), "rx": int(_num(live.get("rx"))), "videos": videos}
    disk = body.get("disk") or {}
    load = body.get("load") if isinstance(body.get("load"), dict) else {}
    info = {"version": str(body.get("version") or "")[:20], "https": bool(body.get("https")),
            "disk": {"free": int(_num(disk.get("free"))), "total": int(_num(disk.get("total")))},
            "load": {k: int(_num(load[k])) for k in ("cpu", "cores", "ram", "total") if k in load},
            "error": str(body.get("error") or "")[:300]}
    domain = c.clean_domain(body.get("domain"), keep_www=True) if body.get("domain") else None
    url = "https://" + domain if domain and not DEV else n["url"]
    con.execute("BEGIN IMMEDIATE")
    con.execute("UPDATE nodes SET seen=?, live=?, info=?, url=? WHERE id=?",
                (now, json.dumps(live), json.dumps(info), url, n["id"]))
    if isinstance(body.get("have"), dict):
        mine = {r["video_id"]: r for r in con.execute(
            "SELECT k.*, v.version want FROM copies k JOIN videos v ON v.id=k.video_id WHERE k.node_id=?", (n["id"],))}
        for vid, r in mine.items():
            h = body["have"].get(vid)
            version, progress, error = (h + [0, 0, None])[:3] if isinstance(h, list) else (0, 0, None)
            state = "ready" if version == r["want"] else "error" if error else "copy" if progress else "wait"
            new = (state, int(_num(version)), float(_num(progress, 1)), str(error)[:300] if error else None)
            if new != (r["state"], r["version"], r["progress"], r["error"]):
                con.execute("UPDATE copies SET state=?, version=?, progress=?, error=?, changed=? WHERE video_id=? AND node_id=?",
                            (*new, now, vid, n["id"]))
    seq = n["seq"]
    series = {}
    for r in con.execute("SELECT series_id, video_id FROM episodes"):
        series.setdefault(r[1], []).append("s:" + r[0])
    known = {r[0] for r in con.execute("SELECT id FROM videos")}
    for m in body.get("stats") or []:
        s, t = int(_num(m.get("seq"))), int(_num(m.get("t")))
        if s <= n["seq"] or not now - 7 * 86400 < t < now + 300:
            seq = max(seq, s)
            continue
        seq = max(seq, s)
        con.execute("INSERT INTO stats_total(t,bytes,viewers) VALUES(?,?,0) ON CONFLICT(t) DO UPDATE SET bytes=bytes+excluded.bytes",
                    (t // 60 * 60, int(_num(m.get("bytes")))))
        for vid, v in (m.get("videos") or {}).items():
            if vid not in known:
                continue
            for key in (vid, *series.get(vid, ())):
                con.execute("INSERT INTO stats_video(vid,t,bytes,viewers,views) VALUES(?,?,?,0,?) ON CONFLICT(vid,t) DO UPDATE SET "
                            "bytes=bytes+excluded.bytes, views=views+excluded.views",
                            (key, t // 3600 * 3600, int(_num(v[0])), int(_num(v[1]))))
    if seq != n["seq"]:
        con.execute("UPDATE nodes SET seq=? WHERE id=?", (seq, n["id"]))
    con.execute("COMMIT")
    want = {r["id"]: [r["version"], rev(r)] for r in con.execute(
        "SELECT v.id, v.version, v.levels, v.audio, v.hevc FROM copies k JOIN videos v ON v.id=k.video_id "
        "WHERE k.node_id=? AND v.version>0", (n["id"],))}
    return want, seq


def source(con, vid, node_id, main_url, settings, avoid=None):
    """Node shu videoni (yoki uning bo'lagini) qayerdan olishi: nusxasi bor node yoki panel serveri."""
    v = con.execute("SELECT * FROM videos WHERE id=? AND version>0", (vid,)).fetchone()
    if not v:
        return None
    now = time.time()
    out = {"version": v["version"], "rev": rev(v), "size": v["hls_size"],
           "master": c.master_text(json.loads(v["levels"]), json.loads(v["audio"])),
           "hevc": c.hevc_text(v["hevc"], json.loads(v["audio"])), "base": None, "rate": 0, "from": None}
    choices = [(n, n["url"], n["capacity"], bps_of(n, now)) for n in holders(con, vid, v["version"])
               if n["id"] != node_id and online(n, now)]
    if v["local"] and main_url:
        live = main_live() or {}
        choices.append((None, main_url, settings["channel_mbps"], (live.get("main") or live).get("bps", 0)))
    choices = [x for x in choices if (x[0]["id"] if x[0] else "main") != avoid] or choices
    if choices:
        n, url, cap, bps = max(choices, key=lambda x: _room(x[2], x[3])[0])
        secret = n["link_secret"] if n else None
        out["base"] = url + c.hls_base(vid, v["version"], 6, "n" + (node_id or "main")[:10], secret)
        out["from"] = n["id"] if n else "main"
        # Ko'chirish bo'sh kanalning yarmidan ko'pini olmaydi: tomoshabinlarga xalaqit bermasin
        out["rate"] = int(max(_room(cap, bps)[0] * 0.5, 20e6) / 8)
    return out


# ---- rejalashtirish ---------------------------------------------------------------

def plan(con, now=None):
    """Doimiy nusxalar sonini me'yorda ushlaydi. Statistika xizmati 10 soniyada bir marta chaqiradi."""
    now = now or time.time()
    settings = c.get_settings(con)
    alive = {n["id"]: n for n in con.execute("SELECT * FROM nodes WHERE state IN ('active','paused') AND seen>?", (now - LOST,))}
    want = settings["copies"]
    target = 0 if want < 0 else min(want or 10 ** 6, len(alive))
    free = {i: loads(n["info"], {}).get("disk", {}).get("free", 0) for i, n in alive.items()}
    copies = {}
    for k in con.execute("SELECT * FROM copies"):
        copies.setdefault(k["video_id"], {})[k["node_id"]] = k
    # Sifatlari hali to'liq bo'lmagan video ko'chirilmaydi: u panel serveridan yoki node keshi orqali ko'riladi
    videos = con.execute("SELECT * FROM videos WHERE version>0 AND partial<>1 AND replaces='' ORDER BY created DESC").fetchall()
    count = dict.fromkeys(alive, 0)
    for v in videos:
        for i, k in copies.get(v["id"], {}).items():
            if i in free:
                count[i] += 1
                if k["state"] != "ready":
                    free[i] -= v["hls_size"]
    for v in videos:
        ks = copies.get(v["id"], {})
        steady = [k for i, k in ks.items() if i in alive]
        ready = [k for k in steady if k["state"] == "ready" and k["version"] == v["version"]]
        taken = set(ks)
        for _ in range(0 if v["hold"] else target - len(steady)):
            fit = [i for i in alive if i not in taken and alive[i]["state"] == "active" and online(alive[i], now)
                   and free[i] > v["hls_size"] * 1.05 + 2 * 1024 ** 3]
            if not fit:
                break
            # Tomoshabin avval nusxa turgan serverga boradi: videolar kanal kengligiga qarab bo'linadi
            i = min(fit, key=lambda x: ((count[x] + 1) / alive[x]["capacity"], -free[x]))
            count[i] += 1
            con.execute("INSERT OR IGNORE INTO copies(video_id,node_id,state,changed) VALUES(?,?,'wait',?)", (v["id"], i, now))
            free[i] -= v["hls_size"]
            taken.add(i)
        if len(ready) > target and (target or v["local"]):    # ortiqcha nusxa
            worst = min(ready, key=lambda k: (alive[k["node_id"]]["state"] == "active", free[k["node_id"]]))
            con.execute("DELETE FROM copies WHERE video_id=? AND node_id=?", (v["id"], worst["node_id"]))
        for i, k in ks.items():                               # xatodan keyin 10 daqiqada qayta uriniladi
            if k["state"] == "error" and k["changed"] < now - 600:
                con.execute("DELETE FROM copies WHERE video_id=? AND node_id=?", (v["id"], i))

        folder = os.path.join(c.HLS, v["id"])
        if v["local"]:
            if not os.path.exists(os.path.join(folder, "files.json")) and os.path.isdir(folder):
                c.write_files(folder)
            safe = [k for k in ready if alive[k["node_id"]]["state"] == "active" and online(alive[k["node_id"]], now)]
            if settings["main_role"] == "none" and v["status"] == "ready" and target and len(safe) >= target:
                con.execute("UPDATE videos SET local=0 WHERE id=?", (v["id"],))
                drop_segments(folder)


def drop_segments(folder):
    """Bo'laklar o'chadi; rasm, ro'yxatlar va master.m3u8 panelda qoladi."""
    for sub in os.listdir(folder) if os.path.isdir(folder) else []:
        p = os.path.join(folder, sub)
        if os.path.isdir(p):
            for name in os.listdir(p):
                if name.endswith((".ts", ".m4s")):
                    os.remove(os.path.join(p, name))


def to_pull(con, now=None):
    """Panel serveriga qaytarilishi kerak bo'lgan bitta video (bo'lsa)."""
    now = now or time.time()
    st = c.get_settings(con)
    others = con.execute("SELECT 1 FROM nodes WHERE state='active' AND seen>?", (now - LOST,)).fetchone()
    if st["main_role"] == "none" and st["copies"] >= 0 and others:
        return None
    for v in con.execute("SELECT * FROM videos WHERE version>0 AND local=0 ORDER BY created DESC"):
        if any(online(n, now) for n in holders(con, v["id"], v["version"])):
            return v
    return None


def pull(con, stop):
    v = to_pull(con)
    if not v:
        return False
    src = source(con, v["id"], None, None, c.get_settings(con))
    if not src or not src["base"]:
        return False
    folder = os.path.join(c.HLS, v["id"])
    c.fetch_video(src["base"], folder, src["rate"], stop=stop)
    c.write_master(folder, json.loads(v["levels"]), json.loads(v["audio"]), v["hevc"])
    con.execute("UPDATE videos SET local=1 WHERE id=? AND version=?", (v["id"], v["version"]))
    print("Panel serveriga qaytarildi:", v["id"], flush=True)
    return True


def sole(con, node_id):
    """Faqat shu serverda turgan videolar soni."""
    return con.execute(
        "SELECT COUNT(*) FROM copies k JOIN videos v ON v.id=k.video_id WHERE k.node_id=? AND k.state='ready' AND v.local=0 "
        "AND NOT EXISTS(SELECT 1 FROM copies o JOIN nodes n ON n.id=o.node_id WHERE o.video_id=k.video_id AND o.node_id!=k.node_id "
        "AND o.state='ready' AND o.version=v.version AND n.state!='drain' AND n.seen>?)", (node_id, time.time() - LOST)).fetchone()[0]


def merge(base, nodes, series, now=None):
    """Panel serveri va node'larning jonli ko'rsatkichlarini qo'shadi."""
    base["main"] = {"viewers": base["viewers"], "bps": base["bps"], "tx": base.get("tx"), "rx": base.get("rx")}
    base["nodes"] = {}
    for n in nodes:
        if not online(n, now):
            continue
        d = loads(n["live"], {})
        base["nodes"][n["id"]] = {k: d.get(k, 0) for k in ("viewers", "bps", "tx", "rx")}
        base["viewers"] += d.get("viewers", 0)
        base["bps"] += d.get("bps", 0)
        for vid, (w, b) in d.get("videos", {}).items():
            for key in (vid, *series.get(vid, ())):
                x = base["videos"].setdefault(key, [0, 0])
                base["videos"][key] = [x[0] + w, x[1] + b]
    return base


def node_command(raw, ref, main_url, token, domain, email=""):
    pre = "" if ref == "main" else "TASMA_REF=%s " % ref
    return "curl -fsSL --retry 5 %sinstall.sh | sudo %sbash -s -- node %s %s %s%s" % (raw, pre, main_url, token, domain, " " + email if email else "")


def valid_id(x):
    return bool(re.fullmatch(r"[a-z0-9]{4,20}", x or ""))


def remove_node_files(vid):
    shutil.rmtree(os.path.join(c.HLS, vid), ignore_errors=True)
