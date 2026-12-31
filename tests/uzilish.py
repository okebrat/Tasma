"""An update is cut off (kill -9, power, memory) before and after every single command. A whole program must always be in place,
and the recovery must bring back exactly the version from before. The real functions of deploy/tasma and install.sh run in a temporary folder."""
import hashlib
import os
import shutil
import signal
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHIMS = ("cp", "mv", "rm", "install", "python3", "sync", "find", "cat", "date", "sort", "head", "xargs", "flock", "systemctl", "nginx", "basename")
SHIM = r"""#!/bin/bash
# counts the commands of the update and kills everything at the chosen one
exec 8>"$BOX/turn"; /usr/bin/flock 8                    # commands of one pipe start together
n=$(( $(/usr/bin/cat "$BOX/count") + 1 )); echo $n > "$BOX/count"
{ printf '%s ' "$n" "${0##*/}" "$@" | tr '\n' ' '; echo; } >> "$BOX/log"
exec 8>&-
stop() { kill -KILL $(/usr/bin/cat "$BOX/pids") $PPID 2>/dev/null; kill -KILL $$; }
[ "$n:before" != "$AT" ] || stop
[ "$n:fail" != "$AT" ] || { echo "$n ${0##*/} $*" > "$BOX/failed"; exit 1; }          # no space, no memory: the command did nothing
case "${0##*/}" in
  systemctl|nginx) true ;;
  python3) if [ -n "$NOSWAP" ] && [[ "$*" == *renameat2* ]]; then false; else "$REALPY" "$@"; fi ;;
  install) if [ "$1" = -o ]; then shift 4; fi; PATH="$REAL" install "$@" ;;      # the machine of the test has no user "tasma"
  install) if [ "$1" = -o ]; then shift 4; fi; PATH="$REAL" install "$@" ;;          # -o tasma -g www-data: the owner can be set only by root
  *) PATH="$REAL" "${0##*/}" "$@" ;;
esac
r=$?
[ "$n:after" != "$AT" ] || stop
exit $r
"""


def function(code, name):
    start = code.index("\n" + name + "() {") + 1
    line = code[start:code.index("\n", start)]
    return line if line.endswith("}") else code[start:code.index("\n}", start) + 2]


CLI, SETUP = (ROOT / "deploy/tasma").read_text(), (ROOT / "install.sh").read_text()
PARTS = "\n".join(function(CLI, n) for n in ("make_backup", "restart_worker", "swap_app", "put", "restore_files", "restore_backup", "go_back", "finish_old", "try_later", "recover", "run_update"))
PRELUDE = """
set -euo pipefail
export APP="$BOX/app" DATA="$BOX/data" ROLE=main
BACKUPS="$BOX/backups"; UNITS="$BOX/units"; SITE="$BOX/site"; ENVF="$BOX/env"; UNFINISHED="$BACKUPS/unfinished"
SERVICES=(tasma-web tasma-worker)
echo $$ >> "$BOX/pids"
step() { :; }
job_status() { echo "$*" > "$BOX/status"; }
wait_web() { [ -s "$APP/app.py" ] && ! grep -q BROKEN "$APP/app.py"; }
as_app() { ( cd "$APP" && "$@" ); }
"""


class CutOff(unittest.TestCase):
    def box(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        box = Path(tmp.name).resolve()
        for d in ("bin", "backups", "units", "data", "app", "stage/app"):
            (box / d).mkdir(parents=True)
        for name in SHIMS:
            (box / "bin" / name).write_text(SHIM)
            (box / "bin" / name).chmod(0o755)
        for d, version in (("app", "1.0.0"), ("stage/app", "2.0.0")):
            for f in ("VERSION", "app.py", "static/a.js"):
                (box / d / f).parent.mkdir(exist_ok=True)
                (box / d / f).write_text(version + "\n")
            for f in ("common.py", "i18n.py", "langs.py", "talk.py"):
                shutil.copy(ROOT / "app" / f, box / d)
            shutil.copytree(ROOT / "app/lang", box / d / "lang")
        (box / "app/only-old.py").write_text("old\n")
        for f, text in (("env", "OLD=1\n"), ("site", "old site\n"), ("units/tasma-web.service", "old unit\n"), ("tool", "#!/bin/sh\nexit 0\n"), ("count", "0"), ("log", ""), ("pids", "")):
            (box / f).write_text(text)
        (box / "tool").chmod(0o755)
        # the real switch of install.sh, then the rest of its work in short: units, command, settings
        (box / "stage/install.sh").write_text("""set -euo pipefail
echo $$ >> "$BOX/pids"
""" + function(SETUP, "swap_app") + """
rm -rf "$APP.new"; cp -r "$(dirname "$0")/app" "$APP.new"
swap_app
cp "$APP/VERSION" "$BOX/units/tasma-web.service"
cp "$APP/VERSION" "$BOX/env"
[ ! -e "$BOX/fail" ]
""")
        r = self.run_box(box, "as_app python3 -c 'import common as c; c.init()'")
        self.assertTrue((box / "data/tasma.db").exists(), r.stderr)
        (box / "count").write_text("0")
        (box / "log").write_text("")
        return box

    def run_box(self, box, what, at="", noswap=""):
        (box / "pids").write_text("")
        code = PRELUDE + PARTS.replace("/usr/local/bin/tasma", str(box / "tool")).replace("/run/lock/tasma-update.lock", str(box / "lock")) + "\n" + what
        env = dict(os.environ, BOX=str(box), AT=at, NOSWAP=noswap, REAL=os.environ["PATH"], REALPY=shutil.which("python3"), PATH="%s:%s" % (box / "bin", os.environ["PATH"]),
                   TASMA_DATA=str(box / "data"), TASMA_RUN=str(box / "run"), TASMA_RUN_STATS=str(box / "runs"), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(["bash", "-c", code], cwd=box, env=env, capture_output=True, text=True, timeout=60)

    @staticmethod
    def tree(folder):
        return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()} if folder.is_dir() else None

    def state(self, box):
        return self.tree(box / "app"), (box / "env").read_text(), (box / "site").read_text(), self.tree(box / "units")

    def every_step(self, fail=False, noswap=""):
        box = self.box()
        if fail:
            (box / "fail").touch()
        old = self.state(box)
        done = self.run_box(box, 'run_update "$BOX/stage"', noswap=noswap)
        self.assertEqual(done.returncode, 1 if fail else 0, done.stderr)
        new, steps = self.state(box), (box / "log").read_text().splitlines()
        self.assertEqual(new, old if fail else new)
        self.assertEqual((box / "app/VERSION").read_text(), "1.0.0\n" if fail else "2.0.0\n")
        self.assertFalse((box / "backups/unfinished").exists())
        self.assertGreater(len(steps), 20)
        programs, gaps = (old[0], new[0] if not fail else self.tree(box / "stage/app")), []
        for n in range(1, len(steps) + 1):
            for when in ("before", "after"):
                with self.subTest(step=steps[n - 1][:90], when=when):
                    box = self.box()
                    if fail:
                        (box / "fail").touch()
                    r = self.run_box(box, 'run_update "$BOX/stage"', "%d:%s" % (n, when), noswap)
                    self.assertEqual(r.returncode, -signal.SIGKILL, r.stderr)
                    if self.tree(box / "app") not in programs:
                        gaps.append(steps[n - 1])
                    marked = (box / "backups/unfinished").exists()
                    (box / "count").write_text("0")
                    r = self.run_box(box, "recover")
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertFalse((box / "backups/unfinished").exists())
                    # before the mark nothing had been touched; after the mark is taken away the update was complete
                    self.assertIn(self.state(box), (old,) if marked or fail else (old, new))
                    self.assertEqual((box / "status").exists(), marked)
                    self.assertEqual(subprocess.run(["python3", "-c", "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('pragma integrity_check').fetchone()[0])", box / "data/tasma.db"],
                                                    capture_output=True, text=True).stdout, "ok\n")
        return gaps

    def test_update(self):
        self.assertEqual(self.every_step(), [], "there was no whole program at these steps")

    def test_bad_version_goes_back(self):
        self.assertEqual(self.every_step(fail=True), [])

    def test_disk_without_exchange(self):
        gaps = self.every_step(noswap="1")                    # an old kind of disk: a gap is possible, the recovery closes it
        self.assertTrue(gaps and all(" mv " in g for g in gaps), gaps)      # not empty: the check itself can see a gap

    def test_recovery_is_cut_off_too(self):
        box = self.box()
        old = self.state(box)
        at = self.switch()
        for n in range(1, 60):
            for when in ("before", "after"):
                box = self.box()
                self.run_box(box, 'run_update "$BOX/stage"', "%d:after" % at)
                self.assertTrue((box / "backups/unfinished").exists())
                self.assertEqual((box / "app/VERSION").read_text(), "2.0.0\n")
                (box / "count").write_text("0")
                r = self.run_box(box, "recover", "%d:%s" % (n, when))
                if r.returncode == 0:
                    self.assertGreater(n, 10)
                    self.assertEqual(self.state(box), old)
                    return
                self.assertIsNotNone(self.tree(box / "app"))
                self.assertEqual(self.run_box(box, "recover").returncode, 0)
                self.assertEqual(self.state(box), old, (n, when))
        self.fail("the recovery never ended")

    def test_next_update_recovers_first(self):
        box = self.box()
        self.run_box(box, 'run_update "$BOX/stage"', "%d:after" % self.switch())
        (box / "count").write_text("0")
        r = self.run_box(box, 'run_update "$BOX/stage"')
        self.assertEqual((r.returncode, (box / "app/VERSION").read_text()), (0, "2.0.0\n"), r.stderr)
        self.assertFalse((box / "backups/unfinished").exists())

    def test_recovery_after_a_failed_command(self):
        """Every command of the recovery fails once. Either the previous version is back, or the mark stays and the next try brings it back."""
        at, again = self.switch(), []
        for n in range(1, 60):
            box = self.box()
            old = self.state(box)
            self.run_box(box, 'run_update "$BOX/stage"', "%d:after" % at)
            self.assertEqual((box / "app/VERSION").read_text(), "2.0.0\n")
            (box / "count").write_text("0")
            r = self.run_box(box, "recover", "%d:fail" % n)
            if not (box / "failed").exists():
                self.assertGreater(n, 15)
                break
            failed, marked = (box / "failed").read_text(), (box / "backups/unfinished").exists()
            with self.subTest(command=failed):
                self.assertIsNotNone(self.tree(box / "app"))
                self.assertEqual((box / "status").exists(), "flock" not in failed, r.stderr)
                if "flock" not in failed:
                    self.assertEqual(r.returncode, 1 if marked else 0)
                if not marked:
                    self.assertEqual(self.state(box), old, "the mark is gone, but the previous version is not back")
                    continue
                again.append(failed)
                (box / "count").write_text("0")
                self.assertEqual(self.run_box(box, "recover").returncode, 0)
                self.assertEqual(self.state(box), old)
                self.assertFalse((box / "backups/unfinished").exists())
        self.assertGreater(len(again), 5, again)

    def test_no_update_over_a_half_state(self):
        box = self.box()
        old = self.state(box)
        self.run_box(box, 'run_update "$BOX/stage"', "%d:after" % self.switch())
        copy = 'cp() { case "$*" in *"/app $APP.new") return 1 ;; *) command cp "$@" ;; esac; }; '      # the disk is full
        for what in ('run_update "$BOX/stage"', "recover"):
            (box / "count").write_text("0")
            r = self.run_box(box, copy + what)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertTrue((box / "backups/unfinished").exists())
            self.assertEqual(len(list((box / "backups").glob("20*"))), 1, "a new update began")
        self.assertIn("tried again", (box / "status").read_text())
        self.assertEqual(self.run_box(box, "recover").returncode, 0)
        self.assertEqual(self.state(box), old)

    def test_backup_is_gone(self):
        box = self.box()
        self.run_box(box, 'run_update "$BOX/stage"', "%d:after" % self.switch())
        for d in (box / "backups").glob("20*"):
            shutil.rmtree(d)
        r = self.run_box(box, 'run_update "$BOX/stage"')              # nothing to go back to: the update itself is the way out
        self.assertEqual((r.returncode, (box / "app/VERSION").read_text()), (0, "2.0.0\n"), r.stderr)

    def test_base_is_not_replaced_twice(self):
        """The files are back but the program does not start: the base is taken from the backup once, and what was there is kept."""
        box = self.box()
        self.run_box(box, 'run_update "$BOX/stage"', "%d:after" % self.switch())
        (box / "data/tasma.db").write_bytes(b"newer")
        self.run_box(box, "wait_web() { return 1; }; recover")
        self.assertFalse((box / "backups/unfinished").exists())
        kept = next((box / "backups").glob("20*/tasma-buzilgan.db"))
        self.assertEqual(kept.read_bytes(), b"newer")
        (box / "data/tasma.db").write_bytes(b"even newer")
        self.assertEqual(self.run_box(box, "recover").returncode, 0)
        self.assertEqual((box / "data/tasma.db").read_bytes(), b"even newer")

    def test_base_is_replaced_once_even_if_cut_off(self):
        """The base is broken and the recovery itself is cut off at every step. As soon as a working base is in place the site may write to it:
        whatever happens next, that row must stay, and the broken base must be kept."""
        at, found = self.switch(), 0
        row = lambda db: closing(sqlite3.connect(db))

        def broken():
            box = self.box()
            self.run_box(box, 'run_update "$BOX/stage"', "%d:after" % at)
            (box / "data/tasma.db").write_bytes(b"broken")
            (box / "data/tasma.db-wal").write_bytes(b"broken")
            (box / "count").write_text("0")
            (box / "log").write_text("")
            return box

        bad = "wait_web() { return 1; }; "
        box = broken()
        self.assertEqual(self.run_box(box, bad + "recover").returncode, 0)
        steps = (box / "log").read_text().splitlines()
        first = next(i for i, x in enumerate(steps, 1) if " stop tasma-web" in x)
        for n in range(first, len(steps) + 1):
            for how in ("before", "after", "fail"):
                with self.subTest(step=steps[n - 1][:90], how=how):
                    box = broken()
                    db = box / "data/tasma.db"
                    self.run_box(box, bad + "recover", "%d:%s" % (n, how))
                    whole = db.read_bytes() != b"broken"
                    if whole:
                        found += 1
                        with row(db) as con:
                            con.execute("INSERT INTO domains(domain,created) VALUES('new.test',42)")
                            con.commit()
                    if (box / "backups/unfinished").exists():
                        self.assertEqual(self.run_box(box, bad + "recover").returncode, 0)
                    self.assertFalse((box / "backups/unfinished").exists())
                    with row(db) as con:
                        self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                        self.assertEqual(con.execute("SELECT created FROM domains WHERE domain='new.test'").fetchall(), [(42,)] if whole else [])
                    self.assertEqual(next((box / "backups").glob("20*/tasma-buzilgan.db")).read_bytes(), b"broken")
                    self.assertFalse((box / "data/tasma.db.tiklash").exists())
        self.assertGreater(found, 3)

    def test_base_that_works_after_all_is_kept(self):
        """Cut off when the other base was ready but not yet in place. Next time the program works with its own base: nothing is replaced, neither now nor by a later rollback."""
        box = self.box()
        self.run_box(box, 'run_update "$BOX/stage"', "%d:after" % self.switch())
        db, back = box / "data/tasma.db", next((box / "backups").glob("20*"))
        mine = db.read_bytes()
        shutil.copy(back / "tasma.db", box / "data/tasma.db.tiklash")
        (back / "baza-tayyor").touch()
        self.assertEqual(self.run_box(box, "recover").returncode, 0)
        self.assertEqual((db.read_bytes(), (box / "data/tasma.db.tiklash").exists(), (back / "baza-tayyor").exists()), (mine, False, False))

    def switch(self):
        """The number of the command that puts the new version in place."""
        box = self.box()
        self.run_box(box, 'run_update "$BOX/stage"')
        return next(int(x.split()[0]) for x in (box / "log").read_text().splitlines() if " python3 -I " in x)

    def test_both_files_switch_the_same_way(self):
        self.assertEqual(function(SETUP, "swap_app"), function(CLI, "swap_app"))


if __name__ == "__main__":
    unittest.main()
