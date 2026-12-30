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
import zlib

import common as c

DIR = os.path.join(c.DATA, "backup")
FILE, NOTE = os.path.join(DIR, "panel.tar.gz"), os.path.join(DIR, "panel.json")
ASK = os.path.join(DIR, "now")               # paneldagi tugma shu faylni qo'yadi
DAY = 86400
SINCE = (1, 19, 11)                          # shu versiyadan boshlab node zaxirani saqlay oladi
GONE = "Its file is not on this server (the database was restored from a backup). Upload the file again; the link on your site does not change."


def note():
    """Shu serverdagi zaxira haqida: {id, at, size, sha, videos}; yo'q bo'lsa, bo'sh."""
    for path in (NOTE + ".new", NOTE):                         # .new: ikki faylni almashtirish orasida server o'chgan. Hajmi bir xil bo'lishi mumkin, shuning uchun mazmuni solishtiriladi
        try:
            with open(path) as f:
                d = json.load(f)
            if os.path.getsize(FILE) == d["size"] and (path == NOTE or digest(FILE) == d["sha"]):
                return d
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return {}


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def keep(new, d):
    """Tekshirilgan fayl eskisining o'rniga o'tadi. Joy talab qiladigan hamma ish almashtirishdan oldin tugaydi."""
    try:
        c.write_text(NOTE + ".new", json.dumps(d))
        os.replace(new, FILE)
        os.replace(NOTE + ".new", NOTE)
    except BaseException:
        if os.path.exists(new) and os.path.exists(NOTE + ".new"):      # arxiv hali almashmagan
            os.remove(NOTE + ".new")
        raise


def unpack(tar, to):
    """Arxivdagi bazani ajratib, butunligini tekshiradi: Tasma bazasi bo'lmasa, qabul qilinmaydi."""
    try:
        with tar.extractfile("tasma.db") as src, open(to, "wb") as f:
            shutil.copyfileobj(src, f, 1 << 20)
        x = sqlite3.connect(to)
        try:
            if x.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise c.Broken("The database in the backup is damaged.")
            return x.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        finally:
            x.close()
    except (KeyError, AttributeError):
        raise c.Broken("There is no Tasma database in this file.")
    except sqlite3.Error as e:
        raise c.Broken("The database in the backup is not valid: %s" % e)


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
                raise c.Broken("the database is damaged")
            videos = copy.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        finally:
            copy.close()
        if not videos and old.get("videos"):
            print("The backup was not updated: the database has no videos, while the previous one has %d" % old["videos"], flush=True)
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
        print("Database backup made: %d videos, %.1f MB" % (videos, d["size"] / 1e6), flush=True)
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
            print("The database backup was not made:", repr(e), flush=True)
            stop.wait(600)


def take(d, read):
    """Node'da: panel aytgan zaxirani olib, tekshirib, eskisi o'rniga qo'yadi. read – ochiq javob."""
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    new, db = FILE + ".new", os.path.join(DIR, "sinov.db")
    try:
        if not d.get("videos") and note().get("videos"):       # yangi, bo'sh panelga ulangan: eski ro'yxat aynan shunda kerak bo'ladi
            raise c.Broken("the new one has no videos, the one here has %d: the old one is kept" % note()["videos"])
        if shutil.disk_usage(DIR).free < d["size"] + (200 << 20):
            raise c.Broken("not enough disk space")
        with open(new, "wb") as f:
            shutil.copyfileobj(read, f, 1 << 20)
        os.chmod(new, 0o600)
        if os.path.getsize(new) != d["size"] or digest(new) != d["sha"]:
            raise c.Broken("the file did not arrive in full")
        with tarfile.open(new) as tar:
            unpack(tar, db)
        keep(new, d)
        print("The panel database backup has been updated: %.1f MB" % (d["size"] / 1e6), flush=True)
    finally:
        for x in (new, db):
            if os.path.exists(x):
                os.remove(x)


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
        raise c.Broken("This panel already has videos. Restoring would wipe their list, so it was stopped.")
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    tmp = os.path.join(c.DATA, "restore.tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, mode=0o700)
    db, real = os.path.join(tmp, "tasma.db"), c.DB_PATH
    try:
        with tarfile.open(path) as tar:
            unpack(tar, db)
            for m in tar.getmembers():
                p = m.name.split("/")
                if m.isfile() and len(p) == 3 and p[0] in ("meta", "hls") and c.valid_name(p[1]) and p[2] == os.path.basename(p[2]) and not p[2].startswith("."):
                    to = os.path.join(tmp, *p)
                    os.makedirs(os.path.dirname(to), exist_ok=True)
                    with tar.extractfile(m) as src, open(to, "wb") as f:
                        shutil.copyfileobj(src, f)
        for top in ("meta", "hls"):
            if os.path.isdir(os.path.join(tmp, top)):
                shutil.copytree(os.path.join(tmp, top), os.path.join(c.DATA, top), dirs_exist_ok=True)
        # Baza alohida joyda yangilanib, moslanadi va eng oxirida bir harakat bilan o'rniga o'tadi: undan oldin nima bo'lsa ham, qayta tiklasa bo'ladi
        c.DB_PATH = db
        try:
            c.init()                                           # zaxira eskiroq versiyada olingan bo'lishi mumkin
            con = c.db()
            lost = settle(con)
            totals = tuple(con.execute("SELECT COUNT(*) FROM " + t).fetchone()[0] for t in ("videos", "series", "nodes"))
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.execute("PRAGMA journal_mode=DELETE")
            con.close()
        finally:
            c.DB_PATH = real
        for end in ("-wal", "-shm"):
            if os.path.exists(real + end):
                os.remove(real + end)
        os.replace(db, real)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    c.init()
    print("Restored: %d videos, %d series, %d nodes." % totals)
    if lost:
        print("The files of %d videos are missing: open them in the panel and upload the files again. The links on your site do not change." % lost)


if __name__ == "__main__":
    try:
        if sys.argv[1:2] != ["restore"] or len(sys.argv) != 3:
            raise c.Broken("Usage: vault.py restore FILE")
        restore(sys.argv[2])
    except (c.Broken, OSError, EOFError, zlib.error, tarfile.TarError, sqlite3.Error) as e:
        sys.exit("Not restored: %s" % ("the file is incomplete or damaged" if isinstance(e, (EOFError, zlib.error)) else e))
