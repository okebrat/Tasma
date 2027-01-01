"""Vebinar sahifasi: suhbat, savollar, qo'l ko'tarish va so'rovnomalar.

Tomoshabin ro'yxatdan o'tmaydi: brauzeri tasodifiy `who` belgisi va o'zi yozgan ismi bilan qatnashadi.
O'zgarishlar `rev` raqami bilan uzatiladi: player oxirgi ko'rganidan keyingilarini so'raydi, yashirilgan xabar ham shu yo'l bilan o'chadi.
"""
import json
import re
import secrets
import time
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS talk(
  id INTEGER PRIMARY KEY AUTOINCREMENT, cid TEXT NOT NULL, kind TEXT NOT NULL, who TEXT NOT NULL, name TEXT NOT NULL,
  text TEXT NOT NULL, at REAL NOT NULL, state TEXT NOT NULL DEFAULT '', likes INTEGER NOT NULL DEFAULT 0,
  ip TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS talk_rev ON talk(cid, rev);
CREATE TABLE IF NOT EXISTS talk_likes(mid INTEGER NOT NULL, who TEXT NOT NULL, PRIMARY KEY(mid, who));
CREATE TABLE IF NOT EXISTS hands(cid TEXT NOT NULL, who TEXT NOT NULL, name TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(cid, who));
CREATE TABLE IF NOT EXISTS polls(
  id INTEGER PRIMARY KEY AUTOINCREMENT, cid TEXT NOT NULL, question TEXT NOT NULL, options TEXT NOT NULL,
  open INTEGER NOT NULL DEFAULT 1, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS votes(poll INTEGER NOT NULL, who TEXT NOT NULL, choice INTEGER NOT NULL, PRIMARY KEY(poll, who));
CREATE TABLE IF NOT EXISTS banned(cid TEXT NOT NULL, who TEXT NOT NULL, ip TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(cid, who));
CREATE TABLE IF NOT EXISTS acts(cid TEXT NOT NULL, ip TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS acts_ip ON acts(cid, ip, at);
"""

KINDS = ("chat", "ask")
TEXT, NAME, OPTIONS, KEEP = 500, 40, 8, 5000
PER_IP, IP_KEEP = 60, 600            # bitta manzildan daqiqasiga (ofis, mobil operator ortida ko'p odam bo'ladi); manzil belgisi 10 daqiqadan keyin o'chadi
HANDS = 1000                         # bir kanalda bir vaqtda ko'tarilgan qo'llar: undan ko'pi boshlovchiga ham foydasiz
GONE = ("hidden", "cleared")         # cleared: suhbat tozalangan, yozganning o'zida ham yo'qoladi
WHO = re.compile(r"^[a-z0-9]{8,24}$")
DEFAULT = {"on": False, "at": 0, "about": "", "chat": True, "ask": True, "hands": True, "public": False, "end": 0,      # end: boshlovchi vebinarni tugatgan vaqt
           "guests": False, "until": 0, "gkey": ""}         # mehmonlar (kit.py): yoqilganmi, efir qachon o'zi tugaydi, taklif havolasi kaliti


def clean(new, old=None):
    """Kanal oynasidan kelgan vebinar sozlamasi. Noto'g'ri qiymat xato beradi, keraksiz kalit tashlanadi."""
    out = dict(DEFAULT, **(old or {}))
    if not isinstance(new, dict):
        raise ValueError("The webinar settings are wrong.")
    for k in ("on", "chat", "ask", "hands", "public", "guests"):
        if k in new:
            if not isinstance(new[k], bool):               # "false" matni rost bo'lib qolmasin
                raise ValueError("The webinar settings are wrong.")
            out[k] = new[k]
    if "at" in new:
        at = 0 if new["at"] is None else new["at"]
        if isinstance(at, bool) or not isinstance(at, (int, float)) or at < 0 or at > 4e9:
            raise ValueError("The start time is wrong.")
        out["at"] = int(at)
    if "about" in new:
        if new["about"] is not None and not isinstance(new["about"], str):
            raise ValueError("The webinar settings are wrong.")
        out["about"] = (new["about"] or "").strip()[:2000]
    if out["at"] != (old or DEFAULT).get("at", 0) or out["on"] and not (old or DEFAULT).get("on"):
        out["end"], out["until"] = 0, 0                    # yangi vaqt yoki qayta yoqildi: yangi vebinar, eski tugash vaqti ham ketadi
    if "until" in new:
        until = 0 if new["until"] is None else new["until"]
        if isinstance(until, bool) or not isinstance(until, (int, float)) or until < 0 or until > 4e9:
            raise ValueError("The end time is wrong.")
        out["until"] = int(until)
    if out["guests"] and not out["gkey"] or new.get("newkey") is True:    # yangi taklif havolasi: eskisi bilan endi kirib bo'lmaydi
        out["gkey"] = secrets.token_hex(12)
    return out


def read(row):
    try:
        return dict(DEFAULT, **json.loads(row["event"])) if row["event"] else dict(DEFAULT)
    except (ValueError, TypeError, KeyError, IndexError):     # eski nusxadan qolgan yoki qo'lda yozilgan qatorda ustun bo'lmasligi mumkin
        return dict(DEFAULT)


def ended(row):
    """Boshlovchi vebinarni tugatgan: yangi boshlanish vaqti qo'yilmaguncha tomoshabin "tugadi" yozuvini ko'radi -> tugagan vaqti yoki 0"""
    ev = read(row) if row else DEFAULT
    return ev["end"] if ev["on"] and ev["end"] and ev["end"] >= ev["at"] else 0


def finish(con, cid):
    """Vebinarni tugatish: efir tomoshabinga berilmaydi, yozib olish va tarmoqlar to'xtaydi, suhbatga yozilmaydi."""
    row = con.execute("SELECT event FROM channels WHERE id=?", (cid,)).fetchone()
    ev = read(row)
    if not ev["on"]:
        raise ValueError("The webinar page is off.")
    ev["end"] = int(max(time.time(), ev["at"]))
    con.execute("UPDATE channels SET event=? WHERE id=?", (json.dumps(ev), cid))


def fresh(con, cid):
    """Yangi vebinar toza boshlanadi: oldingisining suhbati, savollari, qo'llari va so'rovnomalari o'chadi. Bloklanganlar bloklangan qoladi."""
    with tx(con):
        con.execute("DELETE FROM talk_likes WHERE mid IN (SELECT id FROM talk WHERE cid=?)", (cid,))
        _restamp(con, cid, "state!='cleared'", (), "cleared")       # ochiq sahifalardan ham yo'qolsin
        con.execute("DELETE FROM hands WHERE cid=?", (cid,))
        con.execute("DELETE FROM votes WHERE poll IN (SELECT id FROM polls WHERE cid=?)", (cid,))
        con.execute("DELETE FROM polls WHERE cid=?", (cid,))


def host_say(con, cid, text):
    """Boshlovchining xabari suhbatga. Matnidagi havola sahifada bosiladigan bo'ladi."""
    text = _text(text)
    if not text:
        raise ValueError("Write a message.")
    with tx(con):
        return con.execute("INSERT INTO talk(cid,kind,who,name,text,at,ip,rev,host) VALUES(?,?,?,?,?,?,?,?,1)",
                           (cid, "chat", "host", "", text, time.time(), "", _next(con, cid))).lastrowid


def answer(con, cid, mid, text):
    """Boshlovchi savolga yozib javob beradi: savol "javob berildi" bo'ladi."""
    text = _text(text)
    with tx(con):
        if not con.execute("UPDATE talk SET answer=?, state=CASE WHEN ?='' THEN state ELSE 'answered' END, rev=? WHERE id=? AND cid=? AND kind='ask'",
                           (text, text, _next(con, cid), mid, cid)).rowcount:
            raise LookupError("The message was not found.")


def starts(row, now=None):
    """Vebinar boshlanmagan bo'lsa, boshlanish vaqti; aks holda 0. Shu vaqtgacha tomoshabinga efir berilmaydi, yozilmaydi, tarmoqqa ketmaydi."""
    ev = read(row) if row else DEFAULT
    return ev["at"] if ev["on"] and ev["at"] > (now or time.time()) else 0


def _name(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()[:NAME]


def _text(text):
    text = re.sub(r"[ \t]+", " ", str(text or "").replace("\r", "")).strip()
    return re.sub(r"\n{3,}", "\n\n", text)[:TEXT]


@contextmanager
def tx(con):
    """rev o'qish va yozish bitta qulflangan amalda: bir paytda yozganlar bir xil raqam olmasin."""
    if con.in_transaction:
        yield
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")


def _next(con, cid):
    return (con.execute("SELECT COALESCE(MAX(rev), 0) FROM talk WHERE cid=?", (cid,)).fetchone()[0] or 0) + 1


def _restamp(con, cid, where, args, state=None):
    """Ko'p qatorni o'zgartirish: har biri o'z raqamini oladi, aks holda tomoshabin bir so'rovda 300 tadan keyingisini ko'rmay qolardi."""
    ids = [r[0] for r in con.execute("SELECT id FROM talk WHERE cid=? AND " + where + " ORDER BY id", (cid, *args))]
    base = _next(con, cid)
    if state is None:
        con.executemany("UPDATE talk SET rev=? WHERE id=?", [(base + i, x) for i, x in enumerate(ids)])
    else:
        con.executemany("UPDATE talk SET state=?, rev=? WHERE id=?", [(state, base + i, x) for i, x in enumerate(ids)])


def blocked(con, cid, who, ip=""):
    """Faqat odamning o'z belgisi bo'yicha: bitta manzil ortida boshqalar ham bo'lishi mumkin."""
    return bool(con.execute("SELECT 1 FROM banned WHERE cid=? AND who=?", (cid, who)).fetchone())


def say(con, cid, ev, kind, who, name, text, ip, now=None):
    """Yangi xabar yoki savol. Ortiqcha tez yozish va o'chirilgan bo'limga yozish rad etiladi."""
    now = now or time.time()
    if kind not in KINDS or not ev[kind]:
        raise ValueError("This is turned off.")
    if ev["on"] and ev["end"] and ev["end"] >= ev["at"]:
        raise ValueError("The webinar is over.")
    if not WHO.match(who or ""):
        raise ValueError("Refresh the page and try again.")
    name, text = _name(name), _text(text)
    if not name:
        raise ValueError("Write your name.")
    if not text:
        raise ValueError("Write a message.")
    with tx(con):
        if blocked(con, cid, who):
            raise PermissionError("You cannot write here.")
        con.execute("UPDATE talk SET ip='' WHERE ip!='' AND at<?", (now - IP_KEEP,))
        last = con.execute("SELECT MAX(at) FROM talk WHERE cid=? AND who=?", (cid, who)).fetchone()[0] or 0
        many = con.execute("SELECT COUNT(*) FROM talk WHERE cid=? AND ip=? AND ip!='' AND at>?", (cid, ip, now - 60)).fetchone()[0]
        if now - last < 2 or many >= PER_IP:
            raise OverflowError("Too fast. Wait a few seconds.")
        cur = con.execute("INSERT INTO talk(cid,kind,who,name,text,at,ip,rev) VALUES(?,?,?,?,?,?,?,?)",
                          (cid, kind, who, name, text, now, ip, _next(con, cid)))
        old = con.execute("SELECT id FROM talk WHERE cid=? ORDER BY id DESC LIMIT 1 OFFSET ?", (cid, KEEP)).fetchone()
        if old:
            con.execute("DELETE FROM talk_likes WHERE mid IN (SELECT id FROM talk WHERE cid=? AND id<=?)", (cid, old[0]))
            con.execute("DELETE FROM talk WHERE cid=? AND id<=?", (cid, old[0]))
        return cur.lastrowid


def busy(con, cid, ip, now=None):
    """Layk, ovoz va qo'l: bitta manzildan daqiqasiga PER_IP tadan ko'p emas. Brauzer belgisini almashtirib ovoz yig'ish qiyinlashadi.
    Manzilning o'zi emas, belgisi yoziladi, u ham bir daqiqada o'chadi."""
    if not ip:
        return
    now = now or time.time()
    con.execute("DELETE FROM acts WHERE at<?", (now - 60,))
    if con.execute("SELECT COUNT(*) FROM acts WHERE cid=? AND ip=?", (cid, ip)).fetchone()[0] >= PER_IP:
        raise OverflowError("Too fast. Wait a few seconds.")
    con.execute("INSERT INTO acts(cid, ip, at) VALUES(?,?,?)", (cid, ip, now))


def like(con, cid, who, mid, ip=""):
    if not WHO.match(who or ""):
        raise ValueError("Refresh the page and try again.")
    with tx(con):
        row = con.execute("SELECT who FROM talk WHERE id=? AND cid=? AND kind='ask' AND state NOT IN ('hidden', 'cleared')", (mid, cid)).fetchone()
        if not row:
            raise LookupError("The question was not found.")
        if row["who"] == who:
            raise ValueError("You cannot vote for your own question.")
        busy(con, cid, ip)
        if con.execute("INSERT OR IGNORE INTO talk_likes(mid, who) VALUES(?,?)", (mid, who)).rowcount:
            con.execute("UPDATE talk SET likes=likes+1, rev=? WHERE id=?", (_next(con, cid), mid))


def mark(con, cid, mid, state):
    """Panel: yashirish, javob berildi deb belgilash yoki qaytarish."""
    if state not in ("", "hidden", "answered"):
        raise ValueError("The state is wrong.")
    with tx(con):
        if not con.execute("UPDATE talk SET state=?, rev=? WHERE id=? AND cid=?", (state, _next(con, cid), mid, cid)).rowcount:
            raise LookupError("The message was not found.")


def ban(con, cid, mid):
    """Xabar yozganini bu kanalda yozishdan to'xtatadi va uning hamma xabarini yashiradi."""
    with tx(con):
        row = con.execute("SELECT who FROM talk WHERE id=? AND cid=? AND host=0", (mid, cid)).fetchone()
        if not row:
            raise LookupError("The message was not found.")
        con.execute("INSERT OR REPLACE INTO banned(cid, who, ip, at) VALUES(?,?,'',?)", (cid, row["who"], time.time()))
        _restamp(con, cid, "who=? AND state!='cleared'", (row["who"],), "hidden")
        con.execute("DELETE FROM hands WHERE cid=? AND who=?", (cid, row["who"]))


def hand(con, cid, ev, who, name, up, ip):
    if not ev["hands"]:
        raise ValueError("This is turned off.")
    if not WHO.match(who or ""):
        raise ValueError("Refresh the page and try again.")
    if up:
        name = _name(name)
        if not name:
            raise ValueError("Write your name.")
        if blocked(con, cid, who):
            raise PermissionError("You cannot write here.")
        if not con.execute("SELECT 1 FROM hands WHERE cid=? AND who=?", (cid, who)).fetchone():
            if con.execute("SELECT COUNT(*) FROM hands WHERE cid=?", (cid,)).fetchone()[0] >= HANDS:
                raise OverflowError("Too many raised hands. Try again later.")
            busy(con, cid, ip)
        con.execute("INSERT OR REPLACE INTO hands(cid, who, name, at) VALUES(?,?,?,?)", (cid, who, name, time.time()))
    else:
        con.execute("DELETE FROM hands WHERE cid=? AND who=?", (cid, who))


def lower(con, cid, who):
    con.execute("DELETE FROM hands WHERE cid=? AND who=?", (cid, who))


def invite(con, cid, who):
    """Qo'l ko'targanni efirga chaqirish: uning sahifasida mehmon bo'lib kirish tugmasi chiqadi."""
    if not con.execute("UPDATE hands SET invited=1 WHERE cid=? AND who=?", (cid, who)).rowcount:
        raise LookupError("The person has lowered their hand.")


def new_poll(con, cid, question, options):
    question = _text(question)[:300]
    options = [o for o in (re.sub(r"\s+", " ", str(x or "")).strip()[:120] for x in (options or [])) if o]
    if not question:
        raise ValueError("Write the question.")
    if not 2 <= len(options) <= OPTIONS:
        raise ValueError("A poll needs from 2 to 8 answers.")
    return con.execute("INSERT INTO polls(cid, question, options, at) VALUES(?,?,?,?)", (cid, question, json.dumps(options, ensure_ascii=False), time.time())).lastrowid


def set_poll(con, cid, pid, opened):
    if not con.execute("UPDATE polls SET open=? WHERE id=? AND cid=?", (1 if opened else 0, pid, cid)).rowcount:
        raise LookupError("The poll was not found.")


def drop_poll(con, cid, pid):
    con.execute("DELETE FROM votes WHERE poll IN (SELECT id FROM polls WHERE id=? AND cid=?)", (pid, cid))
    con.execute("DELETE FROM polls WHERE id=? AND cid=?", (pid, cid))


def vote(con, cid, who, pid, choice, ip):
    if not WHO.match(who or ""):
        raise ValueError("Refresh the page and try again.")
    row = con.execute("SELECT options, open FROM polls WHERE id=? AND cid=?", (pid, cid)).fetchone()
    if not row:
        raise LookupError("The poll was not found.")
    if not row["open"]:
        raise ValueError("The poll is closed.")
    if not isinstance(choice, int) or not 0 <= choice < len(json.loads(row["options"])):
        raise ValueError("Choose an answer.")
    if blocked(con, cid, who):
        raise PermissionError("You cannot write here.")
    if not con.execute("SELECT 1 FROM votes WHERE poll=? AND who=?", (pid, who)).fetchone():       # fikrini o'zgartirish hisobga kirmaydi
        busy(con, cid, ip)
    con.execute("INSERT OR REPLACE INTO votes(poll, who, choice) VALUES(?,?,?)", (pid, who, choice))


def polls(con, cid, who=None):
    out = []
    for p in con.execute("SELECT * FROM polls WHERE cid=? ORDER BY id", (cid,)):
        opts = json.loads(p["options"])
        counts = [0] * len(opts)
        for v in con.execute("SELECT choice, COUNT(*) n FROM votes WHERE poll=? GROUP BY choice", (p["id"],)):
            if 0 <= v["choice"] < len(counts):
                counts[v["choice"]] = v["n"]
        mine = con.execute("SELECT choice FROM votes WHERE poll=? AND who=?", (p["id"], who)).fetchone() if who else None
        out.append({"id": p["id"], "question": p["question"], "options": opts, "counts": counts, "open": bool(p["open"]), "mine": mine[0] if mine else None})
    return out


def _row(r, admin=False):
    d = {"id": r["id"], "kind": r["kind"], "name": r["name"], "text": r["text"], "at": r["at"], "state": "hidden" if r["state"] == "cleared" else r["state"], "likes": r["likes"],
         "host": bool(r["host"]), "answer": r["answer"]}
    if admin:
        d["banned"] = r["banned"]
    return d


def feed(con, cid, who, since, ip=""):
    """Tomoshabinga: `since` dan keyingi o'zgarishlar. Yashirilgani faqat id bilan keladi, uni sahifa o'chiradi.
    Bloklangan odam o'z xabarlarini ko'raveradi: u o'zini bloklanganini sezmaydi va qaytadan kirib urinmaydi."""
    rows = con.execute("SELECT * FROM talk WHERE cid=? AND rev>? ORDER BY rev LIMIT 300", (cid, since)).fetchall()
    out, shadow = [], bool(who) and blocked(con, cid, who)    # bitta yashirilgan xabar yozganning o'zida ham yo'qoladi
    for r in rows:
        if r["state"] == "cleared" or r["state"] == "hidden" and (r["who"] != who or not shadow):
            out.append({"id": r["id"], "gone": True})
        else:
            d = _row(r)
            d["mine"] = r["who"] == who
            out.append(d)
    rev = rows[-1]["rev"] if rows else since
    liked = [m for (m,) in con.execute("SELECT mid FROM talk_likes l JOIN talk t ON t.id=l.mid WHERE t.cid=? AND l.who=?", (cid, who))] if who else []
    me = con.execute("SELECT invited FROM hands WHERE cid=? AND who=?", (cid, who)).fetchone() if who else None
    return {"items": out, "rev": rev, "more": len(rows) == 300, "liked": liked, "hand": bool(me), "invited": bool(me and me["invited"]), "polls": polls(con, cid, who)}


def all_for_panel(con, cid):
    rows = con.execute("""SELECT t.*, EXISTS(SELECT 1 FROM banned b WHERE b.cid=t.cid AND b.who=t.who) banned
                          FROM talk t WHERE t.cid=? ORDER BY t.id DESC LIMIT 500""", (cid,)).fetchall()
    hands_ = [{"who": h["who"], "name": h["name"], "at": h["at"], "invited": bool(h["invited"])} for h in con.execute("SELECT * FROM hands WHERE cid=? ORDER BY at", (cid,))]
    return {"items": [_row(r, True) for r in reversed(rows)], "hands": hands_, "polls": polls(con, cid),
            "banned": con.execute("SELECT COUNT(*) FROM banned WHERE cid=?", (cid,)).fetchone()[0]}


def clear(con, cid):
    with tx(con):
        con.execute("DELETE FROM talk_likes WHERE mid IN (SELECT id FROM talk WHERE cid=?)", (cid,))
        _restamp(con, cid, "state!='cleared'", (), "cleared")
        con.execute("DELETE FROM hands WHERE cid=?", (cid,))


def tidy(con):
    """Har ishga tushishda: eski manzil belgilari o'chadi (1.30.0 da ular muddatsiz turardi)."""
    con.execute("UPDATE banned SET ip='' WHERE ip!=''")
    con.execute("UPDATE talk SET ip='' WHERE ip!='' AND at<?", (time.time() - IP_KEEP,))


def forget(con, cid):
    """Kanal o'chirilganda."""
    con.execute("DELETE FROM talk_likes WHERE mid IN (SELECT id FROM talk WHERE cid=?)", (cid,))
    con.execute("DELETE FROM votes WHERE poll IN (SELECT id FROM polls WHERE cid=?)", (cid,))
    for t in ("talk", "hands", "polls", "banned"):
        con.execute("DELETE FROM %s WHERE cid=?" % t, (cid,))
