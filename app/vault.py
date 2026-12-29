"""Panel bazasining kunlik zaxirasi: node'larda saqlanadi, panel serveri butunlay yo'qolsa, yangi serverda tiklanadi.

Ichida baza, subtitrlar va qo'lda yuklangan rasmlar bor. Videolarning o'zi yo'q, shuning uchun hajmi kichik.
Har joyda bitta nusxa turadi: yangisi to'liq kelib tekshirilgach, eskisining o'rniga o'tadi.

    vault.py restore FAYL    bo'sh panel serverida tiklash (deploy/tasma va move.sh orqali)
"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tarfile
import time

import common as c

DIR = os.path.join(c.DATA, "backup")
FILE, NOTE = os.path.join(DIR, "panel.tar.gz"), os.path.join(DIR, "panel.json")
ASK = os.path.join(DIR, "now")               # paneldagi tugma shu faylni qo'yadi
DAY = 86400
SINCE = (1, 19, 11)                          # shu versiyadan boshlab node zaxirani saqlay oladi
GONE = "Fayli bu serverda yo‘q (baza zaxiradan tiklangan). Faylni qayta yuklang, saytdagi havola o‘zgarmaydi."


def note():
    """Shu serverdagi zaxira haqida: {id, at, size, sha, videos}; yo'q bo'lsa, bo'sh."""
    try:
        with open(NOTE) as f:
            d = json.load(f)
        return d if os.path.getsize(FILE) == d["size"] else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def keep(new, d):
    """Tekshirilgan fayl eskisining o'rniga o'tadi."""
    os.replace(new, FILE)
    c.write_text(NOTE, json.dumps(d))


def extras():
    for vid in sorted(os.listdir(c.META)):
        for name in sorted(os.listdir(c.meta_path(vid))) if c.valid_name(vid) and os.path.isdir(c.meta_path(vid)) else []:
            if name.endswith((".vtt", ".json", ".bin")):
                yield "meta/%s/%s" % (vid, name)
    for vid in sorted(os.listdir(c.HLS)):
        if c.valid_name(vid) and os.path.isfile(os.path.join(c.HLS, vid, "cover.jpg")):
            yield "hls/%s/cover.jpg" % vid


def make(con):
    """Yangi zaxira. Baza birdan bo'shab qolgan bo'lsa, eskisi saqlanadi: aynan shunda kerak bo'ladi."""
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    db, new, old = os.path.join(DIR, "tasma.db"), FILE + ".new", note()
    try:
        for x in (db, new):
            if os.path.exists(x):
                os.remove(x)
        copy = sqlite3.connect(db, isolation_level=None)
        try:
            con.backup(copy)
            copy.execute("DELETE FROM login_fails")
            copy.execute("DELETE FROM slow")
            copy.execute("VACUUM")
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise c.Broken("baza butun emas")
            videos = copy.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        finally:
            copy.close()
        if not videos and old.get("videos"):
            print("Zaxira yangilanmadi: bazada video yo'q, oldingisida esa %d ta" % old["videos"], flush=True)
            return None
        with tarfile.open(new, "w:gz", compresslevel=6) as tar:
            tar.add(db, "tasma.db")
            for name in extras():
                try:
                    tar.add(os.path.join(c.DATA, name), name, recursive=False)
                except FileNotFoundError:                      # shu orada o'chirilgan
                    pass
        os.chmod(new, 0o600)
        sha = digest(new)
        d = {"id": sha[:16], "sha": sha, "size": os.path.getsize(new), "at": time.time(), "videos": videos}
        keep(new, d)
        print("Baza zaxirasi olindi: %d ta video, %.1f MB" % (videos, d["size"] / 1e6), flush=True)
        return d
    finally:
        for x in (db, new):
            if os.path.exists(x):
                os.remove(x)


def able(n):
    return c.version_key((json.loads(n["info"] or "{}")).get("version")) >= SINCE


def keeper(stop):
    """Panel serverida: kuniga bir marta yoki tugma bosilganda. Node bo'lmasa, saqlaydigan joy ham yo'q."""
    con = c.db()
    while not stop.wait(5):
        try:
            asked = os.path.exists(ASK)
            if asked or time.time() - note().get("at", 0) > DAY and any(able(n) for n in con.execute("SELECT info FROM nodes")):
                make(con)
                if asked:
                    os.remove(ASK)
                elif time.time() - note().get("at", 0) > DAY:  # yangilanmadi: har 5 soniyada urinilmaydi
                    stop.wait(3600)
        except Exception as e:                                 # zaxira olinmasa ham boshqa ishlar to'xtamaydi
            print("Baza zaxirasi olinmadi:", repr(e), flush=True)
            stop.wait(600)


def take(d, read):
    """Node'da: panel aytgan zaxirani olib, tekshirib, eskisi o'rniga qo'yadi. read – ochiq javob."""
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    new = FILE + ".new"
    try:
        if shutil.disk_usage(DIR).free < d["size"] + (200 << 20):
            raise c.Broken("diskda joy yetmaydi")
        with open(new, "wb") as f:
            shutil.copyfileobj(read, f, 1 << 20)
        os.chmod(new, 0o600)
        if os.path.getsize(new) != d["size"] or digest(new) != d["sha"]:
            raise c.Broken("fayl to'liq kelmadi")
        with tarfile.open(new) as tar:
            if "tasma.db" not in tar.getnames():
                raise c.Broken("ichida baza yo'q")
        keep(new, d)
        print("Panel bazasining zaxirasi yangilandi: %.1f MB" % (d["size"] / 1e6), flush=True)
    finally:
        if os.path.exists(new):
            os.remove(new)


def settle(con):
    """Tiklangan bazani shu serverdagi fayllarga moslaydi. Fayli yo'q videoning yozuvi va havolasi qoladi."""
    con.execute("BEGIN IMMEDIATE")
    con.execute("DELETE FROM videos WHERE replaces<>''")
    lost = 0
    for v in con.execute("SELECT * FROM videos").fetchall():
        levels = json.loads(v["levels"])
        here = v["version"] and levels and os.path.exists(os.path.join(c.HLS, v["id"], "v%d" % levels[0]["q"], "index.m3u8"))
        if v["local"] and here and v["status"] == "ready":
            continue
        there = con.execute("SELECT 1 FROM copies WHERE video_id=? AND state='ready' AND version=?", (v["id"], v["version"])).fetchone()
        if v["version"] and there:                             # node'da butun nusxasi bor: o'sha yerdan ko'rsatiladi
            con.execute("UPDATE videos SET local=0, status='ready', partial=0, error=NULL, eta=NULL WHERE id=?", (v["id"],))
        elif not os.path.exists(c.source_path(v["id"])) or v["status"] in ("uploading", "fetching"):
            con.execute("UPDATE videos SET local=0, status='error', partial=0, error=?, eta=NULL WHERE id=?", (GONE, v["id"]))
            lost += 1
    con.execute("DELETE FROM checks")
    con.execute("COMMIT")
    return lost


def restore(path):
    c.init()
    con = c.db()
    if con.execute("SELECT COUNT(*) FROM videos").fetchone()[0]:
        raise c.Broken("Bu panelda videolar bor. Tiklash ularning ro'yxatini o'chirib yuborardi, shuning uchun to'xtadim.")
    con.close()
    tmp = os.path.join(c.DATA, "restore.tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, mode=0o700)
    try:
        with tarfile.open(path) as tar:
            for m in tar.getmembers():
                p = m.name.split("/")
                if m.isfile() and (p == ["tasma.db"] or len(p) == 3 and p[0] in ("meta", "hls") and c.valid_name(p[1]) and p[2] == os.path.basename(p[2]) and not p[2].startswith(".")):
                    to = os.path.join(tmp, *p)
                    os.makedirs(os.path.dirname(to), exist_ok=True)
                    with tar.extractfile(m) as src, open(to, "wb") as f:
                        shutil.copyfileobj(src, f)
        db = os.path.join(tmp, "tasma.db")
        x = sqlite3.connect(db)
        try:
            if x.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise c.Broken("Zaxiradagi baza butun emas.")
        finally:
            x.close()
        for end in ("-wal", "-shm"):
            if os.path.exists(c.DB_PATH + end):
                os.remove(c.DB_PATH + end)
        os.replace(db, c.DB_PATH)
        for top in ("meta", "hls"):
            shutil.copytree(os.path.join(tmp, top), os.path.join(c.DATA, top), dirs_exist_ok=True) if os.path.isdir(os.path.join(tmp, top)) else None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    c.init()                                                   # zaxira eskiroq versiyada olingan bo'lishi mumkin
    con = c.db()
    lost = settle(con)
    print("Tiklandi: %d ta video, %d ta serial, %d ta node." % tuple(con.execute("SELECT COUNT(*) FROM " + t).fetchone()[0] for t in ("videos", "series", "nodes")))
    if lost:
        print("%d ta videoning fayli yo'q: panelda ochib, faylini qayta yuklang. Saytdagi havolalari o'zgarmaydi." % lost)


if __name__ == "__main__":
    try:
        if sys.argv[1:2] != ["restore"] or len(sys.argv) != 3:
            raise c.Broken("Namuna: vault.py restore FAYL")
        restore(sys.argv[2])
    except (c.Broken, OSError, tarfile.TarError, sqlite3.Error) as e:
        sys.exit("Tiklanmadi: %s" % e)
