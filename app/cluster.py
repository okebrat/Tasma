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
SLOW = 60            # tomoshabin "bu server sekin" degandan keyin shuncha soniya hisobga olinadi
CROWD = 300          # yo'l yomonligini bilish uchun shikoyatlar shuncha soniyada sanaladi
STALE = 180          # tekshiruv xulosasi shundan eski bo'lsa, unga ishonilmaydi
CHECKS = (1, 19, 6)  # shu versiyadan boshlab node panel serverini tekshira oladi
SETTLE = 20          # yangi yuborilgan tomoshabin trafigi o'lchovda to'liq ko'ringuncha
WORKERS = 2          # panel dasturi nechta jarayonda ishlaydi (tasma-web.service)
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


def busy(live):
    """Serverdan chiqayotgan jami tezlik: tomoshabinlar, nusxalash va serverdagi boshqa ishlar."""
    return live.get("bps", 0) if DEV else max(live.get("bps", 0), live.get("tx") or 0)


def capacity(mbps, live, guess=0):
    """Serverning kanali (bit/s): boshqa server o'lchagani (probe.py) yoki undan ko'p uzata olgani ko'rilgan bo'lsa, o'sha.

    mbps – admin qo'ygan cheklov, 0 bo'lsa yo'q. guess – hali o'lchanmagan bo'lsa, taxmin; u ham yo'q bo'lsa, 1 Gbit/s.
    """
    can = max(live.get("measured") or (guess or 1000) * 1e6, (live.get("proved") or 0) / 0.85)
    can = min(can, mbps * 1e6) if mbps else can
    limit = live.get("limit") or 0
    return max(1e6, limit if limit and live.get("strain") else min(limit, can) if limit else can)


def main_capacity(settings, live):
    """Panel serveriga sozlamada yozilgan raqam taxmin, cheklov emas: boshqa server o'lchagach, kerak bo'lmaydi."""
    return capacity(0, live, settings["channel_mbps"])


def main_live():
    try:
        with open(os.path.join(c.RUN_STATS, "live.json")) as f:
            d = json.load(f)
        return d if d["at"] > time.time() - 15 else None
    except (OSError, ValueError, KeyError):
        return None


# ---- server haqiqatan yetishtira olmayaptimi -------------------------------------

def marks(con):
    """probe.py xulosalari: {server: {bad, limit, v, ...}}"""
    return {r[0]: loads(r[1], {}) for r in con.execute("SELECT node, data FROM checks")}


def can_check(n):
    return c.version_key(loads(n["info"], {}).get("version")) >= CHECKS


def seen(sid, live, marks, now, alone=False):
    """Jonli ko'rsatkichlar tekshiruv xulosasi bilan. Serverning o'z gumoni va shikoyatlar hukm emas: ular tekshiruvga sabab, xolos.

    alone – tekshiradigan boshqa server yo'q: isbotlab bo'lmaydigan narsa aytilmaydi.
    """
    m, out = marks.get(sid) or {}, dict(live or {})
    if alone:
        return dict(out, strain=False, limit=0)
    out["strain"] = bool(m.get("bad")) and now - m.get("at", 0) < STALE
    out["limit"] = m.get("limit") or 0 if out["strain"] or now < m.get("until", 0) else 0
    out["measured"] = m.get("v") or 0
    if now < m.get("quiet", 0):                                # hozirgina o'lchandi: o'lchovning o'zi yuklama emas
        for k in ("tx", "bps"):
            out[k] = min(out.get(k) or 0, m.get("tx", 0) * 1.1 + 1e6)
    return out


def picture(con, now, nodes=None):
    """seen(sid, live) funksiyasi: xulosalar bazadan bir marta o'qiladi."""
    nodes = con.execute("SELECT * FROM nodes WHERE state!='new'").fetchall() if nodes is None else nodes
    found, alone = marks(con), not any(can_check(n) for n in nodes if online(n, now))
    return lambda sid, live: seen(sid, live, found, now, alone and sid == "main")


def far(sid, live, slow):
    """Serverning o'zi joyida, lekin yo'l yomon: tomoshabinlarning katta qismi boshqa serverdan ancha tez olyapti."""
    k = slow.get(sid, 0)
    return k if k >= max(3, 0.3 * (live.get("viewers", 0) + k)) else 0


# ---- tomoshabinni serverga yo'naltirish ----------------------------------------

def _room(cap, bps):
    return max(cap * 0.95 - bps, cap * 0.02), bps / cap


given = {}           # server -> [(vaqt, bit/s)]: hozirgina yuborilgan, lekin o'lchovda hali ko'rinmagan tomoshabinlar


def coming(sid, now):
    """Bir daqiqada yuz kishi kirsa, hammasi eski o'lchov bo'yicha bitta serverga tushib qolmasin."""
    fresh = [x for x in given.get(sid, ()) if x[0] > now - SETTLE]
    given[sid] = fresh[-5000:]
    return WORKERS * sum(r * (1 - (now - t) / SETTLE) for t, r in fresh)


def complaints(con, now, span=SLOW):
    """Tomoshabinlar solishtirib ko'rib, sekin deb topgan serverlar: {server: nechta tomoshabin}."""
    return dict(con.execute("SELECT node, COUNT(*) FROM slow WHERE at>? GROUP BY node", (now - span,)).fetchall())


def known(con, node):
    return node == "main" or bool(con.execute("SELECT 1 FROM nodes WHERE id=?", (node,)).fetchone())


def complain(con, node, who, now=None):
    now = now or time.time()
    con.execute("INSERT INTO slow(node,who,at) VALUES(?,?,?) ON CONFLICT(node,who) DO UPDATE SET at=excluded.at", (node, who, now))
    con.execute("DELETE FROM slow WHERE at<?", (now - 3600,))


def doubted(sid, slow):
    """Shu serverdan ko'rayotganlardan biri hozir uni boshqasi bilan solishtiryapti: kesh node'lar bo'lakni undan olmay tursin."""
    return sid + "?" in slow or sid in slow


def load_of(sid, cap, live, slow, now):
    """(bo'sh joy bit/s, bandlik 0..1). Qiynalayotgan server to'lgan hisoblanadi, raqamlari joyida bo'lsa ham.

    cap – kanali (bit/s), live – seen() dan o'tgan ko'rsatkichlar, slow – CROWD soniyadagi shikoyatlar.
    """
    room, used = _room(cap, busy(live) + coming(sid, now))
    if live.get("strain") or far(sid, live, slow):
        return cap * 0.02, max(used, 1.0)
    return room, used


def holders(con, vid, version):
    return con.execute("SELECT n.* FROM copies k JOIN nodes n ON n.id=k.node_id "
                       "WHERE k.video_id=? AND k.state='ready' AND k.version=?", (vid, version)).fetchall()


def pick(con, video, settings, avoid=(), able=None, book=True):
    """(server, boshqa serverlar soni) qaytaradi; server None bo'lsa – panel serverining o'zi. able – shu ishni qila oladigan node'lar.
    book=False – faqat zaxira manzil uchun: tanlangan serverning yuklamasiga tomoshabin qo'shilmaydi.

    Avval nusxasi bor serverlar olinadi: kesh node'dan uzatish ichki trafikni oshiradi. Ular
    band bo'lib borgani sari kesh node'lar bittadan qo'shiladi. Bitta video uchun tartib doim
    bir xil, shuning uchun uning tomoshabinlari bir xil node'larga tushadi va kesh yaxshi ishlaydi.
    """
    now = time.time()
    live, slow, nodes = main_live() or {}, complaints(con, now, CROWD), [n for n in con.execute("SELECT * FROM nodes WHERE state!='new'") if not able or able(n)]
    see = picture(con, now, nodes)
    mine = see("main", live.get("main") or live)
    mine = load_of("main", main_capacity(settings, mine), mine, slow, now)
    own = {n["id"] for n in holders(con, video["id"], video["version"]) if online(n, now)}
    me = ("main", None, mine) if video["local"] else None
    if not own and not me:
        return "none", 0                                  # nusxasi bor birorta server ishlamayapti
    ups = [(n["id"], n, load_of(n["id"], capacity(n["cap"], x), x, slow, now)) for n in nodes if online(n, now) for x in [see(n["id"], loads(n["live"], {}))]]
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
    pool = [x for x in pool if x[2][1] < 1] or pool           # to'lganiga faqat hammasi to'lgan bo'lsa
    chosen = random.choices(pool, weights=[x[2][0] for x in pool])[0]
    if book:
        given.setdefault(chosen[0], []).append((now, min(5e6, max([l.get("avg") or 0 for l in loads(video["levels"], [])] or [0]) or 3e6)))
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


def number(x, top=1e15):
    return max(0, min(top, x)) if isinstance(x, (int, float)) and x == x else 0


def ingest(con, n, body, now=None):
    now = now or time.time()
    live = body.get("live") if isinstance(body.get("live"), dict) else {}
    videos = {str(k)[:40]: [int(number(v[0])), int(number(v[1]))] for k, v in list((live.get("videos") or {}).items())[:5000]}
    live = {"viewers": int(number(live.get("viewers"))), "bps": int(number(live.get("bps"))),
            "tx": int(number(live.get("tx"))), "rx": int(number(live.get("rx"))), "videos": videos,
            "strain": live.get("strain") is True, "proved": int(number(live.get("proved"))), "pace": int(number(live.get("pace")))}
    disk = body.get("disk") or {}
    load = body.get("load") if isinstance(body.get("load"), dict) else {}
    info = {"version": str(body.get("version") or "")[:20], "https": bool(body.get("https")),
            "disk": {"free": int(number(disk.get("free"))), "total": int(number(disk.get("total")))},
            "load": {k: int(number(load[k])) for k in ("cpu", "cores", "ram", "total") if k in load},
            "error": str(body.get("error") or "")[:300], "vault": str(body.get("vault") or "")[:40]}
    if body.get("p2p"):
        import p2p                                            # p2p.py shu faylga tayanadi
        info["p2p"] = p2p.clean(body["p2p"])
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
            new = (state, int(number(version)), float(number(progress, 1)), str(error)[:300] if error else None)
            if new != (r["state"], r["version"], r["progress"], r["error"]):
                con.execute("UPDATE copies SET state=?, version=?, progress=?, error=?, changed=? WHERE video_id=? AND node_id=?",
                            (*new, now, vid, n["id"]))
    seq = n["seq"]
    series = {}
    for r in con.execute("SELECT series_id, video_id FROM episodes"):
        series.setdefault(r[1], []).append("s:" + r[0])
    known = {r[0] for r in con.execute("SELECT id FROM videos UNION SELECT id FROM channels")}
    for m in body.get("stats") or []:
        s, t = int(number(m.get("seq"))), int(number(m.get("t")))
        if s <= n["seq"] or not now - 7 * 86400 < t < now + 300:
            seq = max(seq, s)
            continue
        seq = max(seq, s)
        con.execute("INSERT INTO stats_total(t,bytes,viewers) VALUES(?,?,0) ON CONFLICT(t) DO UPDATE SET bytes=bytes+excluded.bytes",
                    (t // 60 * 60, int(number(m.get("bytes")))))
        for vid, v in (m.get("videos") or {}).items():
            if vid not in known:
                continue
            for key in (vid, *series.get(vid, ())):
                con.execute("INSERT INTO stats_video(vid,t,bytes,viewers,views) VALUES(?,?,?,0,?) ON CONFLICT(vid,t) DO UPDATE SET "
                            "bytes=bytes+excluded.bytes, views=views+excluded.views",
                            (key, t // 3600 * 3600, int(number(v[0])), int(number(v[1]))))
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
        import live                                           # node'da bu fayl yo'q, bu yer esa faqat panelda chaqiriladi
        return live.source(con, vid, node_id, main_url)
    now = time.time()
    out = {"version": v["version"], "rev": rev(v), "size": v["hls_size"],
           "master": c.master_text(json.loads(v["levels"]), json.loads(v["audio"])),
           "hevc": c.hevc_text(v["hevc"], json.loads(v["audio"])), "base": None, "rate": 0, "from": None}
    slow, lately, see = complaints(con, now, CROWD), complaints(con, now), picture(con, now)
    choices = [(n, n["url"], load_of(n["id"], capacity(n["cap"], x), x, slow, now)[0], not doubted(n["id"], lately)) for n in holders(con, vid, v["version"])
               if n["id"] != node_id and online(n, now) for x in [see(n["id"], loads(n["live"], {}))]]
    if v["local"] and main_url:
        live = main_live() or {}
        mine = see("main", live.get("main") or live)
        choices.append((None, main_url, load_of("main", main_capacity(settings, mine), mine, slow, now)[0], not doubted("main", lately)))
    avoid = set((avoid or "").split(","))
    choices = [x for x in choices if (x[0]["id"] if x[0] else "main") not in avoid] or choices
    if choices:
        n, url, room, _ = max(choices, key=lambda x: (x[3], x[2]))
        secret = n["link_secret"] if n else None
        out["base"] = url + c.hls_base(vid, v["version"], 6, "n" + (node_id or "main")[:10], secret)
        out["from"] = n["id"] if n else "main"
        # Ko'chirish bo'sh kanalning yarmidan ko'pini olmaydi: tomoshabinlarga xalaqit bermasin
        out["rate"] = int(max(room * 0.5, 20e6) / 8)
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
    see = picture(con, now, list(alive.values()))
    wide = {i: capacity(n["cap"], see(i, loads(n["live"], {}))) for i, n in alive.items()}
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
            i = min(fit, key=lambda x: ((count[x] + 1) / wide[x], -free[x]))
            count[i] += 1
            con.execute("INSERT OR IGNORE INTO copies(video_id,node_id,state,changed) VALUES(?,?,'wait',?)", (v["id"], i, now))
            free[i] -= v["hls_size"]
            taken.add(i)
        if want < 0:                                          # nusxa kerak emas: boshlangan ko'chirish ham to'xtaydi
            con.execute("DELETE FROM copies WHERE video_id=? AND state<>'ready'", (v["id"],))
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


def returning(con):
    """(panel serverida nusxasi yo'q videolar hajmi, panel diskidagi foydalansa bo'ladigan joy)"""
    back = con.execute("SELECT COALESCE(SUM(hls_size),0) FROM videos WHERE version>0 AND local=0").fetchone()[0]
    return back * 1.02, shutil.disk_usage(c.DATA).free - c.FREE_RESERVE


def to_pull(con, now=None):
    """Panel serveriga qaytarilishi kerak bo'lgan bitta video (bo'lsa)."""
    now = now or time.time()
    st = c.get_settings(con)
    others = con.execute("SELECT 1 FROM nodes WHERE state='active' AND seen>?", (now - LOST,)).fetchone()
    if st["main_role"] == "none" and others:
        return None
    room = returning(con)[1]
    for v in con.execute("SELECT * FROM videos WHERE version>0 AND local=0 ORDER BY created DESC"):
        if v["hls_size"] < room and any(online(n, now) for n in holders(con, v["id"], v["version"])):
            return v
    return None


pulling = {}         # panelga hozir qaytarilayotgan video: {id, part}. Statistika xizmati live.json ga yozadi


def pull(con, stop):
    v = to_pull(con)
    if not v:
        return False
    src = source(con, v["id"], None, None, c.get_settings(con))
    if not src or not src["base"]:
        return False
    folder = os.path.join(c.HLS, v["id"])
    try:
        pulling.update(id=v["id"], part=0)
        c.fetch_video(src["base"], folder, src["rate"], lambda p: pulling.update(part=round(p, 3)), stop)
    finally:
        pulling.clear()
    c.write_master(folder, json.loads(v["levels"]), json.loads(v["audio"]), v["hevc"])
    con.execute("UPDATE videos SET local=1 WHERE id=? AND version=?", (v["id"], v["version"]))
    print("Copied back to the panel server:", v["id"], flush=True)
    return True


def sole(con, node_id):
    """Faqat shu serverda turgan videolar soni."""
    return con.execute(
        "SELECT COUNT(*) FROM copies k JOIN videos v ON v.id=k.video_id WHERE k.node_id=? AND k.state='ready' AND v.local=0 "
        "AND NOT EXISTS(SELECT 1 FROM copies o JOIN nodes n ON n.id=o.node_id WHERE o.video_id=k.video_id AND o.node_id!=k.node_id "
        "AND o.state='ready' AND o.version=v.version AND n.state!='drain' AND n.seen>?)", (node_id, time.time() - LOST)).fetchone()[0]


def merge(base, nodes, series, now=None):
    """Panel serveri va node'larning jonli ko'rsatkichlarini qo'shadi."""
    base["main"] = {k: base.get(k) for k in ("viewers", "bps", "tx", "rx", "strain", "proved", "pace")}
    base["nodes"] = {}
    for n in nodes:
        if not online(n, now):
            continue
        d = loads(n["live"], {})
        base["nodes"][n["id"]] = {k: d.get(k, 0) for k in ("viewers", "bps", "tx", "rx", "strain", "proved")}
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
