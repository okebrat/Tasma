"""Loaded by almashish.py after it has configured an isolated Flask instance."""
import errno
import io
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock

import app
import common as c
import vault
import worker

TESTS = Path(__file__).resolve().parent
LEVEL = '[{"q":720,"w":1280,"avg":1000000}]'


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"
        for key, rel in dict(DATA="", META="meta", HLS="hls", UPLOADS="uploads",
                             IMPORT="import", RUN="run", RUN_STATS="stats", DB_PATH="tasma.db").items():
            self.bind(c, key, str(self.data / rel))
        for key, rel in dict(DIR="", FILE="panel.tar.gz", NOTE="panel.json", ASK="now").items():
            self.bind(vault, key, str(self.data / "backup" / rel))
        self.bind(worker, "waiting", {})
        self.bind(app.cluster, "given", {})
        c.init()

    def bind(self, module, key, value):
        ctx = patch.object(module, key, value)
        ctx.start()
        self.addCleanup(ctx.stop)

    def sql(self, query, *args):
        with closing(c.db()) as db:
            return [tuple(row) for row in db.execute(query, args)]

    def video(self, vid="film1", status="ready", version=1):
        self.sql("INSERT INTO videos(id,title,filename,size,received,status,version,levels,created) "
                 "VALUES(?,?,?,8,?,?,?, ?,1)", vid, vid, vid + ".mp4",
                 4 if status in ("uploading", "fetching") else 8, status, version, LEVEL)

    def node(self, vid="film1", version=1, state="ready"):
        self.sql("INSERT INTO nodes(id,name,url,state,created,seen,info) VALUES "
                 "('node01','A','https://node.test','active',1,?,?)",
                 time.time(), json.dumps(dict(https=True, version="1.19.12")))
        self.sql("INSERT INTO copies(video_id,node_id,state,version) VALUES(?,'node01',?,?)",
                 vid, state, version)

    def make(self):
        with closing(c.db()) as db:
            return vault.make(db)

    def archive(self, entries):
        path = self.root / "input.tgz"
        with tarfile.open(path, "w:gz") as tar:
            for name, payload in entries.items():
                entry = tarfile.TarInfo(name)
                if isinstance(payload, str):
                    entry.type, entry.linkname = tarfile.SYMTYPE, payload
                    tar.addfile(entry)
                else:
                    entry.size = len(payload)
                    tar.addfile(entry, io.BytesIO(payload))
        return path

    def prepare(self):
        self.video()
        d = self.make()
        return d, Path(vault.FILE).read_bytes()

    def intact(self, d):
        self.assertEqual(vault.note(), d)
        self.assertEqual(vault.digest(vault.FILE), d["sha"])
        self.assertFalse(Path(vault.FILE + ".new").exists())


class Backup(Sandbox):
    def test_daily_schedule(self):
        self.video()
        self.node()
        def tick():
            stop = Mock()
            stop.wait.side_effect = [False, True]
            vault.keeper(stop)
        with patch.object(vault, "make", wraps=vault.make) as make:
            tick()
            tick()
            self.assertEqual(make.call_count, 1)
            with patch.object(time, "time", return_value=vault.note()["at"] + 86401):
                tick()
            self.assertEqual(make.call_count, 2)

    def test_empty_panel_keeps_backup(self):
        d, _ = self.prepare()
        self.sql("DELETE FROM videos")
        self.assertIsNone(self.make())
        self.intact(d)

    def test_empty_panel_first_backup(self):
        self.assertEqual(self.make()["videos"], 0)
        vault.restore(vault.FILE)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM videos"), [(0,)])

    def test_node_empty_against_nonempty(self):
        old, original = self.prepare()
        # Simulate a fresh empty panel sending its first snapshot to a populated node.
        self.sql("DELETE FROM videos")
        Path(vault.NOTE).unlink()
        Path(vault.FILE).unlink()
        empty = self.make()
        data = Path(vault.FILE).read_bytes()
        vault.take(old, io.BytesIO(original))
        try:
            vault.take(empty, io.BytesIO(data))
        except c.Broken:
            pass
        self.intact(old)

    def test_node_valid_replacement(self):
        old, payload = self.prepare()
        self.video("film2")
        new = self.make()
        data = Path(vault.FILE).read_bytes()
        vault.take(old, io.BytesIO(payload))
        self.intact(old)
        vault.take(new, io.BytesIO(data))
        self.intact(new)
        self.assertEqual(list(Path(vault.DIR).glob("*.tar.gz")), [Path(vault.FILE)])

    def test_node_short_and_corrupt(self):
        d, raw = self.prepare()
        for data in (raw[:len(raw)//2], bytes([raw[0] ^ 1]) + raw[1:]):
            with self.subTest(size=len(data)):
                with self.assertRaises(c.Broken):
                    vault.take(d, io.BytesIO(data))
                self.intact(d)

    def test_low_space_before_transfer(self):
        d, raw = self.prepare()
        with patch.object(vault.shutil, "disk_usage", return_value=SimpleNamespace(free=0)):
            with self.assertRaises(c.Broken):
                vault.take(d, io.BytesIO(raw))
        self.intact(d)

    def test_disk_full_during_transfer(self):
        d, raw = self.prepare()
        def short(src, dest, size):
            dest.write(src.read(16))
            raise OSError(errno.ENOSPC, "test")
        with patch.object(vault.shutil, "copyfileobj", short), self.assertRaises(OSError):
            vault.take(d, io.BytesIO(raw))
        self.intact(d)

    def test_disk_full_writing_note(self):
        d, raw = self.prepare()
        self.video("film2")
        newer = self.make()
        blob = Path(vault.FILE).read_bytes()
        vault.take(d, io.BytesIO(raw))
        with patch.object(c, "write_text", side_effect=OSError(errno.ENOSPC, "test")):
            with self.assertRaises(OSError):
                vault.take(newer, io.BytesIO(blob))
        self.intact(d)

    def test_node_invalid_sqlite(self):
        d, _ = self.prepare()
        path = self.archive({"tasma.db": b"invalid database" * 20})
        digest = vault.digest(path)
        meta = dict(d, sha=digest, id=digest[:16], size=path.stat().st_size)
        try:
            vault.take(meta, io.BytesIO(path.read_bytes()))
        except (c.Broken, sqlite3.DatabaseError):
            pass
        self.intact(d)

    def test_restore_no_db(self):
        self.sql("INSERT INTO series(id,title,created) VALUES('show1','Original',1)")
        path = self.archive({"readme.txt": b"empty"})
        try:
            vault.restore(path)
        except (c.Broken, sqlite3.DatabaseError, tarfile.TarError):
            pass
        self.assertEqual(self.sql("SELECT title FROM series"), [("Original",)])

    def test_restore_corrupt_db(self):
        path = self.archive({"tasma.db": b"broken" * 100})
        self.sql("INSERT INTO series(id,title,created) VALUES('show1','Original',1)")
        with self.assertRaises((sqlite3.DatabaseError, c.Broken)):
            vault.restore(path)
        self.assertEqual(self.sql("SELECT title FROM series"), [("Original",)])

    def test_restore_nonempty(self):
        self.prepare()
        self.video("film2")
        with self.assertRaises(c.Broken):
            vault.restore(vault.FILE)
        self.assertEqual(self.sql("SELECT count(*) FROM videos"), [(2,)])

    def test_restore_filters_entries(self):
        # Inert members only. All destination checks stay inside the disposable root.
        self.make()
        with tarfile.open(vault.FILE) as tar:
            db = tar.extractfile("tasma.db").read()
        archive = self.archive({"tasma.db": db, "meta/film1/1.vtt": b"WEBVTT",
                                "hls/film1/cover.jpg": b"cover", "../marker": b"inert",
                                "meta/film1/../ignored": b"inert", "meta/film1/link.vtt": "1.vtt"})
        vault.restore(archive)
        self.assertFalse((self.data / "marker").exists())
        self.assertFalse((self.data / "meta/ignored").exists())
        self.assertFalse(os.path.lexists(c.meta_path("film1", "link.vtt")))
        self.assertEqual(Path(c.meta_path("film1", "1.vtt")).read_bytes(), b"WEBVTT")
        self.assertEqual((Path(c.HLS) / "film1/cover.jpg").read_bytes(), b"cover")

    def test_truncated_restore(self):
        _, raw = self.prepare()
        self.sql("DELETE FROM videos")
        path = self.root / "cut.tgz"
        path.write_bytes(raw[:len(raw)//2])
        result = subprocess.run([sys.executable, vault.__file__, "restore", str(path)],
                                env=dict(os.environ, TASMA_DATA=c.DATA, TASMA_RUN=c.RUN,
                                         TASMA_RUN_STATS=c.RUN_STATS),
                                capture_output=True, text=True, timeout=20)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.data / "restore.tmp").exists())
        self.assertEqual(self.sql("SELECT COUNT(*) FROM videos"), [(0,)])
        self.assertNotIn("Traceback", result.stderr, result.stderr.splitlines()[-1:])

    def test_disk_full_restoring_extras(self):
        self.video()
        Path(c.meta_path("film1")).mkdir()
        Path(c.meta_path("film1", "1.vtt")).write_text("WEBVTT")
        self.make()
        self.sql("DELETE FROM videos")
        Path(c.meta_path("film1", "1.vtt")).unlink()
        with patch.object(vault.shutil, "copytree", side_effect=OSError(errno.ENOSPC, "test")):
            with self.assertRaises(OSError):
                vault.restore(vault.FILE)
        # After space is freed the same restore must still be possible.
        try:
            vault.restore(vault.FILE)
        except c.Broken as exc:
            self.fail(f"Retry refused after ENOSPC: {exc}")
        self.assertEqual(Path(c.meta_path("film1", "1.vtt")).read_text(), "WEBVTT")
        self.assertEqual(self.sql("SELECT status FROM videos"), [("error",)])

    def test_restore_incomplete_record(self):
        self.video(status="uploading", version=0)
        self.make()
        self.sql("DELETE FROM videos")
        vault.restore(vault.FILE)
        self.assertEqual(self.sql("SELECT id,status,local FROM videos"), [("film1","error",0)])

    def test_legacy_schema(self):
        # Base schema before optional columns.
        db = self.root / "legacy.db"
        with closing(sqlite3.connect(db, isolation_level=None)) as old:
            old.executescript(c.SCHEMA)
            old.execute("INSERT INTO videos(id,title,filename,status,created) "
                        "VALUES('oldid','Legacy','old.mp4','ready',1)")
        vault.restore(self.archive({"tasma.db": db.read_bytes()}))
        self.assertEqual(self.sql("SELECT id,title,local,status FROM videos"), [("oldid","Legacy",0,"error")])
        self.assertEqual(self.sql("PRAGMA integrity_check"), [("ok",)])


class Restored(Sandbox):
    def settle(self):
        with closing(c.db()) as db:
            return vault.settle(db)

    def test_partial_and_missing(self):
        self.video()
        for key in ("uploading", "fetching"):
            self.video(key, key, 0)
            Path(c.source_path(key)).write_bytes(b"half")
        self.assertEqual(self.settle(), 3)
        self.assertEqual(self.sql("SELECT DISTINCT status,local,error FROM videos"), [("error",0,vault.GONE)])

    def test_current_copy(self):
        self.video()
        self.node()
        self.assertEqual(self.settle(), 0)
        self.assertEqual(self.sql("SELECT status,local FROM videos"), [("ready",0)])

    def test_stale_copy(self):
        self.video(version=2)
        self.node(version=1)
        self.assertEqual(self.settle(), 1)
        self.assertEqual(self.sql("SELECT status FROM videos"), [("error",)])

    def test_local_hls(self):
        self.video()
        home = Path(c.HLS) / "film1/v720"
        home.mkdir(parents=True)
        (home / "index.m3u8").write_text("#EXTM3U")
        self.assertEqual(self.settle(), 0)
        self.assertEqual(self.sql("SELECT status,local FROM videos"), [("ready",1)])

    def test_partial_does_not_shadow_remote(self):
        self.video()
        self.node(state="wait")
        self.video("half1", "uploading", 0)
        self.sql("UPDATE videos SET replaces='film1' WHERE id='half1'")
        self.assertEqual(self.settle(), 1)
        self.assertEqual(self.sql("SELECT id,status FROM videos"), [("film1","error")])

    def test_reupload_keeps_episode(self):
        self.video()
        self.sql("INSERT INTO series(id,title,created) VALUES('show1','Serial',1)")
        self.sql("INSERT INTO episodes(series_id,video_id,season,episode) VALUES('show1','film1',2,5)")
        self.make()
        self.sql("DELETE FROM videos")
        vault.restore(vault.FILE)
        self.assertEqual(self.sql("SELECT error FROM videos"), [(vault.GONE,)])
        with closing(c.db()) as db:
            c.set_setting(db, "password", "test-only")
        client = app.app.test_client()
        with client.session_transaction() as session:
            session["admin"] = "test-only"
        headers = {"X-Panel": "1"}
        reply = client.post("/api/videos", headers=headers,
                            json=dict(filename="new.mp4", size=8, replace="film1"))
        new = reply.json["id"]
        sent = client.put(f"/api/videos/{new}/data?offset=0", headers=headers,
                          data=b"newvideo", content_type="application/octet-stream")
        self.assertEqual(sent.status_code, 200)
        # Conversion itself is covered by test_media_pipeline.
        self.sql("UPDATE videos SET version=1,status='ready',levels=? WHERE id=?", LEVEL, new)
        folder = Path(c.HLS) / new / "v720"
        folder.mkdir(parents=True)
        (folder / "index.m3u8").write_text("#EXTM3U")
        with closing(c.db()) as db:
            worker.swap(db)
        self.assertEqual(self.sql("SELECT id,local,status FROM videos"), [("film1",1,"ready")])
        self.assertEqual(self.sql("SELECT series_id,video_id,season,episode FROM episodes"),
                         [("show1","film1",2,5)])
        self.assertEqual(Path(c.source_path("film1")).read_bytes(), b"newvideo")


class Routing(Sandbox):
    def play(self, **params):
        client = app.app.test_client()
        response = client.get("/play/v/film1/film1", query_string=dict(
            t=c.page_token("v", "film1"), w="viewer", **params))
        self.assertEqual(response.status_code, 200)
        return response.json["node"], response.json["spare"]

    def test_node_recovers(self):
        self.video()
        self.node()
        ctime = time.time()
        self.sql("UPDATE nodes SET seen=0")
        self.assertEqual(self.play(), ("main", True))
        self.sql("UPDATE nodes SET seen=?", ctime)
        for _ in range(4):
            self.assertEqual(self.play(), ("node01", False))

    def test_avoid_node(self):
        self.video()
        self.node()
        self.assertEqual(self.play(**{"not": "node01"}), ("main", True))
        self.assertEqual(self.play(), ("node01", False))

    def test_no_active_node(self):
        self.video()
        self.node()
        self.sql("UPDATE nodes SET state='paused'")
        self.assertEqual(self.play(), ("main", False))

    def test_player(self):
        subprocess.run(["node", str(TESTS / "player12.js")], check=True, timeout=20)


class Restart(Sandbox):
    def check_crash(self, stage):
        self.video("old01")
        self.video("new01")
        self.sql("UPDATE videos SET replaces='old01',subs=? WHERE id='new01'",
                 json.dumps([{"n": 1, "lang": "uz", "name": "Uz"}]))
        for v in ("old01", "new01"):
            Path(c.source_path(v)).write_bytes((v + "src").encode())
            home = Path(c.HLS) / v
            home.mkdir()
            (home / "master.m3u8").write_text(v)
            Path(c.meta_path(v)).mkdir()
            Path(c.meta_path(v, "1.vtt")).write_text(v)
        (Path(c.HLS) / "old01/cover.jpg").write_bytes(b"poster")
        (self.data / ".disposable-swap-test").touch()
        env = dict(os.environ, TASMA_DATA=c.DATA, TASMA_RUN=c.RUN, TASMA_RUN_STATS=c.RUN_STATS)

        def child(step):
            return subprocess.run([sys.executable, str(TESTS / "swap_child.py"), step],
                                  env=env, timeout=20).returncode
        self.assertEqual(child(stage), -signal.SIGKILL)
        for _ in range(2):
            self.assertEqual(child("restart"), 0)
            self.assertEqual(self.sql("PRAGMA integrity_check"), [("ok",)])
            self.assertEqual(self.sql("SELECT id,version,status FROM videos"), [("old01",2,"ready")])
            self.assertEqual(Path(c.source_path("old01")).read_bytes(), b"new01src")
            self.assertEqual((Path(c.HLS) / "old01/master.m3u8").read_text(), "new01")
            self.assertEqual((Path(c.HLS) / "old01/cover.jpg").read_bytes(), b"poster")
            self.assertEqual(Path(c.meta_path("old01", "1.vtt")).read_text(), "new01")
        leftovers = [str(p.relative_to(self.data)) for p in self.data.rglob("*")
                     if p.name.endswith((".old", ".tmp")) or p.name == "new01"]
        self.assertEqual(leftovers, [])

    def test_old_hls_moved(self):
        self.check_crash("rename-1")

    def test_new_hls_published(self):
        self.check_crash("rename-2")

    def test_subtitle_copied(self):
        self.check_crash("copy2-2")

    def test_old_source_moved(self):
        self.check_crash("replace-1")

    def test_new_source_published(self):
        self.check_crash("replace-2")

    def test_before_commit(self):
        self.check_crash("before")

    def test_after_commit(self):
        self.check_crash("after")
