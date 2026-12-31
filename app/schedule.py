"""Tayyor videolardan 24/7 kanal: ro'yxat tartib bilan aylanadi, ayrim videolar esa belgilangan soatda chiqadi.

Hisob faqat soatga qaraydi: xizmat o'chib yonsa ham dastur o'z vaqtidan davom etadi. Ro'yxat bandi: {"v": video} yoki {"s": serial}, videoda ixtiyoriy "at": "20:00".
Soati belgilangan band faqat o'z vaqtida chiqadi (oldingisini kesib), qolganlari orasida aylanmaydi.
"""
import datetime
import json
import re
from zoneinfo import ZoneInfo

DAY = 86400


def clean(con, d):
    """Paneldan kelgan ro'yxat -> saqlanadigan holi. Xato bo'lsa, ValueError."""
    out, times = [], set()
    items = d.get("items") if isinstance(d, dict) else None
    for x in items if isinstance(items, list) else []:
        if not isinstance(x, dict):
            continue
        kind = "s" if x.get("s") else "v"
        if not con.execute("SELECT 1 FROM %s WHERE id=?" % ("series" if kind == "s" else "videos"), (str(x.get(kind)),)).fetchone():
            continue                                           # shu orada o'chirilgan
        one, at = {kind: str(x[kind])}, str(x.get("at") or "").strip()
        if at and kind == "v":                                 # serial faqat navbat bilan: soati belgilangani har kuni birinchi qismdan boshlanib qolardi
            m = re.fullmatch(r"([01]?\d|2[0-3])[:.]([0-5]\d)", at)
            if not m:
                raise ValueError("The time must look like 20:00.")
            one["at"] = "%02d:%s" % (int(m[1]), m[2])
            if one["at"] in times:                             # bir paytda faqat bittasi ko'rsatila oladi: ikkinchisi hech qachon chiqmasdi
                raise ValueError("Two videos cannot start at the same exact time. Choose different times.")
            times.add(one["at"])
        out.append(one)
    if len(out) > 2000:
        raise ValueError("The list is too long.")
    zone = str(d.get("tz") or "UTC") if isinstance(d, dict) else "UTC"
    try:
        ZoneInfo(zone)
    except Exception:
        zone = "UTC"
    return json.dumps({"items": out, "tz": zone})


def expand(con, text):
    """Saqlangan ro'yxat -> ko'rsatiladigan videolar: serial o'rniga uning hamma qismlari. Hali tayyor bo'lmaganlari chiqmaydi. -> (videolar, vaqt mintaqasi)"""
    try:
        d = json.loads(text or "{}")
    except ValueError:
        d = {}
    out, rows = [], {}
    for r in con.execute("SELECT * FROM videos WHERE version>0 AND duration>5 AND replaces=''"):
        rows[r["id"]] = r

    def put(vid, title, at=None):
        r = rows.get(vid)
        if r:
            out.append({"v": vid, "title": title or r["title"], "dur": float(r["duration"]), "at": at, "row": r})
    for x in d.get("items") or []:
        if x.get("v"):
            put(x["v"], "", x.get("at"))
        elif x.get("s"):
            s = con.execute("SELECT title FROM series WHERE id=?", (x["s"],)).fetchone()
            for e in con.execute("SELECT video_id, season, episode FROM episodes WHERE series_id=? ORDER BY season, episode", (x["s"],)).fetchall() if s else ():
                put(e["video_id"], "%s, S%d E%d" % (s["title"], e["season"], e["episode"]))
    return out, d.get("tz") or "UTC"


def _stamp(day, at, zone):
    h, m = at.split(":")
    return datetime.datetime(day.year, day.month, day.day, int(h), int(m), tzinfo=ZoneInfo(zone)).timestamp()


def anchor(items, t, zone, back=False):
    """t dan keyingi (back: t va undan oldingi oxirgi) belgilangan vaqt: (vaqt, band) yoki None."""
    day, best = datetime.datetime.fromtimestamp(t, ZoneInfo(zone)).date(), None
    for i, x in enumerate(items):
        if x["at"]:
            for shift in (-1, 0, 1):
                at = _stamp(day + datetime.timedelta(shift), x["at"], zone)
                if (at <= t if back else at > t) and (not best or (at > best[0] if back else at < best[0])):
                    best = (at, i)
    return best


def after(items, i):
    """Tartibdagi keyingisi. Soati belgilanganlari tashlab o'tiladi; hammasi shunday bo'lsa, oraliqni ular ham to'ldiradi."""
    free = [k for k, x in enumerate(items) if not x["at"]] or list(range(len(items)))
    return next((k for k in free if k > i), free[0])


def step(items, i, begun, zone):
    """i-band begun da boshlandi: (tugashi, keyingi band)."""
    end, a = begun + items[i]["dur"], anchor(items, begun, zone)
    return (a[0], a[1]) if a and a[0] <= end else (end, after(items, i))      # aynan tugagan lahzaga qo'yilgani ham o'tkazib yuborilmaydi


def place(items, last, now, zone):
    """Hozir nima chiqishi kerak: (band, boshlangan vaqti). last – oxirgi ma'lum holat {"v", "i", "begun"} yoki None."""
    i = begun = None
    if last and now - last["begun"] < 2 * DAY and last["begun"] <= now + 60:
        same = [k for k, x in enumerate(items) if x["v"] == last["v"]]
        if same:
            i, begun = min(same, key=lambda k: abs(k - last["i"])), last["begun"]
        else:                                                  # ko'rsatilayotgani ro'yxatdan olib tashlandi: o'rnidagisi boshidan
            i, begun = after(items, min(last["i"], len(items)) - 1), now
    if i is None:
        a = anchor(items, now, zone, back=True)
        i, begun = (a[1], a[0]) if a else (after(items, -1), now)
    for _ in range(100000):
        end, nxt = step(items, i, begun, zone)
        if end > now:
            break
        i, begun = nxt, end
    return i, begun


def ahead(items, i, begun, zone, count=60, span=DAY):
    """Teledastur: hozirgisidan boshlab keyingilari [{"title", "v", "at"}]."""
    out, first = [], begun
    while len(out) < count and begun < first + span:
        out.append({"title": items[i]["title"], "v": items[i]["v"], "at": int(begun)})
        begun, i = step(items, i, begun, zone)
    return out
