"""Offline cross-device recovery using uzilish's service and install shims."""

import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import uzilish as u

DOWN = "wait_web() { return 1; }; recover"
ROLL = (
    u.CLI.split("\n  rollback)\n", 1)[1]
    .split(" ;;", 1)[0]
    .replace("/run/lock/tasma-update.lock", '"$BOX/lock"')
)


class Disk(unittest.TestCase):
    box = u.CutOff.box
    run_box = u.CutOff.run_box
    switch = u.CutOff.switch

    def prepare(self):
        box = self.box()
        second = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(second.cleanup)
        self.assertNotEqual(box.stat().st_dev, os.stat(second.name).st_dev)
        backup = box / "backups"
        shutil.move(str(backup), second.name)
        backup.symlink_to(Path(second.name) / "backups", target_is_directory=True)
        # find in the rollback command must see a directory, not a symlink.
        self.back = backup.resolve()
        r = self.run_box(box, 'run_update "$BOX/stage"', f"{self.switch()}:after")
        self.assertEqual(r.returncode, -signal.SIGKILL, r.stderr)
        self.assertTrue((backup / "unfinished").exists())
        return box, box / "data/tasma.db"

    def test_full(self):
        for dest, command, suffix in [
            ("backup", "cp", "tasma-buzilgan.db.new"),
            ("data", "install", "tasma.db.tiklash.new"),
        ]:
            with self.subTest(dest=dest):
                box, db = self.prepare()
                db.write_bytes(b"broken")
                # Produce a real ENOSPC on the selected output only.
                failure = (
                    command
                    + """() {
                  if [[ "${!#}" == *"""
                    + suffix
                    + """ ]]; then
                    echo full > "$BOX/full"
                    printf x > /dev/full
                  else command """
                    + command
                    + """ "$@"; fi
                }
"""
                )
                self.run_box(box, failure + DOWN)
                self.assertTrue((box / "full").exists())
                self.assertTrue((self.back / "unfinished").exists())
                self.assertEqual(db.read_bytes(), b"broken")
                self.run_box(box, DOWN)
                self.assertFalse((self.back / "unfinished").exists())
                with closing(sqlite3.connect(db)) as con:
                    self.assertEqual(
                        con.execute("pragma integrity_check").fetchone(), ("ok",)
                    )
                    con.execute("create table probe(n)")
                    con.execute("insert into probe values (42)")
                    con.commit()
                r = self.run_box(box, 'BACKUPS=$(realpath "$BACKUPS")\n' + ROLL)
                self.assertEqual(r.returncode, 0, r.stderr)
                with closing(sqlite3.connect(db)) as con:
                    self.assertEqual(
                        con.execute("select n from probe").fetchone(), (42,)
                    )

    def test_committed_wal(self):
        box, db = self.prepare()
        with closing(sqlite3.connect(db)) as c:
            c.execute("pragma journal_mode=wal")
            c.execute("create table probe(n)")
            c.commit()
        subprocess.run(
            [
                sys.executable,
                "-c",
                """
import sqlite3,sys,os
c=sqlite3.connect(sys.argv[1])
c.execute("pragma wal_autocheckpoint=0")
c.execute("insert into probe values (42)")
c.commit()
os._exit(0)
""",
                str(db),
            ],
            check=True,
        )
        self.assertGreater(Path(str(db) + "-wal").stat().st_size, 32)
        with closing(sqlite3.connect(f"file:{db}?immutable=1", uri=True)) as c:
            self.assertEqual(c.execute("select * from probe").fetchall(), [])
        with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as c:
            self.assertEqual(c.execute("select * from probe").fetchall(), [(42,)])
        self.run_box(box, DOWN)
        saved = next(self.back.glob("20*/tasma-buzilgan.db"))
        with closing(sqlite3.connect(saved)) as c:
            self.assertEqual(c.execute("select * from probe").fetchall(), [(42,)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
