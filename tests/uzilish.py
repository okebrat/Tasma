"""An update is cut off (kill -9, power, memory) before and after every single command. A whole program must always be in place,
and the recovery must bring back exactly the version from before. The real functions of deploy/tasma and install.sh run in a temporary folder."""
import hashlib
import os
import shutil
import signal
import subprocess
import tempfile
import unittest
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
case "${0##*/}" in
  systemctl|nginx) true ;;
  python3) if [ -n "$NOSWAP" ] && [[ "$*" == *renameat2* ]]; then false; else "$REALPY" "$@"; fi ;;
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
PARTS = "\n".join(function(CLI, n) for n in ("make_backup", "restart_worker", "swap_app", "restore_backup", "go_back", "recover", "run_update"))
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
            for f in ("common.py", "i18n.py", "langs.py"):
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

    def switch(self):
        """The number of the command that puts the new version in place."""
        box = self.box()
        self.run_box(box, 'run_update "$BOX/stage"')
        return next(int(x.split()[0]) for x in (box / "log").read_text().splitlines() if " python3 -I " in x)

    def test_both_files_switch_the_same_way(self):
        self.assertEqual(function(SETUP, "swap_app"), function(CLI, "swap_app"))


if __name__ == "__main__":
    unittest.main()
