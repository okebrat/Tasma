"""Retry the same panel move after late failures, using the local move255 harness."""

import sqlite3
import unittest
from contextlib import closing

import move255

# Model a write accepted between service start and the end of the health check.
CHECK = """
tasma() {
  if [ "$1" = test ]; then
    python3 - "$DATA/tasma.db" <<'PYTHON'
import sqlite3, sys
with sqlite3.connect(sys.argv[1]) as db:
    db.execute('insert into videos values (42)')
PYTHON
    touch committed
    FAIL_CHECK
  fi
}
"""


class Handover(unittest.TestCase):
    fixture = move255.Move.fixture

    def cycle(self, mode):
        box = self.fixture()
        script, _ = move255.program("finish")
        interrupted = script.replace(
            "tasma() { :; }", CHECK.replace("FAIL_CHECK", mode)
        )
        if mode == ":":
            interrupted = interrupted.replace("touch disabled", "return 1")
        first = move255.run(box, interrupted)
        self.assertTrue((box / "committed").exists(), first.stderr)
        db = box / "new/tasma.db"

        def records(db=db):
            with closing(sqlite3.connect(db)) as c:
                return c.execute("select n from videos order by n").fetchall()

        self.assertEqual(records(), [(1,), (42,)])
        state = (box / "state").read_text()
        self.assertNotIn("STATE=done", state)
        self.assertFalse((box / "disabled").exists())
        if mode == ":":
            self.assertIn("STATE=switched", state)
        else:
            self.assertNotEqual(first.returncode, 0)
        print(
            mode,
            "after interruption",
            [x for x in state.splitlines() if x.startswith("STATE=")],
            flush=True,
        )
        if mode != ":":
            self.assertTrue((box / "old-on").exists())
            self.assertFalse((box / "new-on").exists())
            with closing(sqlite3.connect(box / "old.db")) as old:
                old.execute("insert into videos values (77)")
                old.commit()
        second = move255.run(box, script)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("STATE=done", (box / "state").read_text())
        self.assertTrue((box / "disabled").exists())
        if mode == ":":
            self.assertEqual(records(), [(1,), (42,)])
        else:
            self.assertEqual(records(), [(1,), (77,)])
            backups = list(db.parent.glob("tasma.db.yangi-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(records(backups[0]), [(1,), (42,)])

    def test_relay_retry(self):
        self.cycle(":")

    def test_termination(self):
        self.cycle('kill -TERM "$BASHPID"')

    def test_health_failure(self):
        self.cycle("return 1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
