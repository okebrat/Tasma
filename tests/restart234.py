"""Recovery interrupted after a fallback SQLite restore. Only kill sandbox processes."""
import signal
import sqlite3
import unittest
from contextlib import closing

import uzilish


class Restart(unittest.TestCase):
    box = uzilish.CutOff.box
    run_box = uzilish.CutOff.run_box
    switch = uzilish.CutOff.switch
    tree = staticmethod(uzilish.CutOff.tree)
    state = uzilish.CutOff.state

    def test_database_retry(self):
        for point in ("restart", "before_clear"):
            for healthy in (True, False):
                with self.subTest(point=point, healthy=healthy):
                    self.retry(point, healthy)

    def retry(self, point, healthy):
        box = self.box()
        original = self.state(box)
        db = box / "data/tasma.db"
        marker = box / "backups/unfinished"
        update = self.run_box(box, 'run_update "$BOX/stage"', f"{self.switch()}:after")
        self.assertEqual(update.returncode, -signal.SIGKILL)
        self.assertTrue(marker.exists())
        db.write_bytes(b"damaged")
        # No system account is needed in the sandbox. Preserve the real file copy.
        restore = """
install() {
    if [ "${1:-}" = -o ]; then
        shift 4
        command install "$@" || return 1
        echo restored >> "$BOX/restores"
    else
        command install "$@"
    fi
}
wait_web() { return 1; }
"""
        # Stop on the first service restart after SQLite has been replaced.
        cut = restore + """
systemctl() {
    if [ "$1" = restart ] && [ -f "$BOX/restores" ]; then
        kill -KILL "$BASHPID"
    fi
}
recover
"""
        if point == "before_clear":
            # Service passes its check after the fallback. Stop just before marker removal.
            cut = restore + """
wait_web() { [ -f "$BOX/restores" ]; }
rm() {
    if [ "${2:-}" = "$UNFINISHED" ] && [ -f "$BOX/restores" ]; then
        kill -KILL "$BASHPID"
    fi
    command rm "$@"
}
recover
"""
        first = self.run_box(box, cut)
        self.assertEqual(first.returncode, -signal.SIGKILL, first.stderr)
        self.assertTrue(marker.exists())
        self.assertEqual(self.state(box), original)
        self.assertEqual(next((box / "backups").glob("20*/tasma-buzilgan.db")).read_bytes(), b"damaged")
        with closing(sqlite3.connect(db)) as con:
            self.assertEqual(con.execute("pragma integrity_check").fetchone()[0], "ok")
            con.execute("INSERT INTO domains(domain,created) VALUES('new.test',42)")
            con.commit()
        check = "wait_web() { return 0; }" if healthy else ""
        retry = self.run_box(box, restore + check + "\nrecover")
        self.assertEqual(retry.returncode, 0, retry.stderr)
        with closing(sqlite3.connect(db)) as con:
            row = con.execute("SELECT created FROM domains WHERE domain='new.test'").fetchone()
        count = (box / "restores").read_text().count("restored")
        self.assertEqual((count, row), (1, (42,)), "Restored twice or lost a committed row")


if __name__ == "__main__":
    unittest.main()
