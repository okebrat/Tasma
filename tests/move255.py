"""SIGKILL at move/restore boundaries. Two local directories model hosts.
No SSH, real services, certificates, external requests or production paths.
"""

import os
import signal
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from uzilish import ROOT, function

SRC = (ROOT / "app/move.sh").read_text()
# Only functions are extracted. Replace all host actions at the process boundary.
BASE = (
    """
set -Eeuo pipefail
DATA=$PWD/new; ENVF=$PWD/env; NOTE=$PWD/state; LOG=$PWD/log; REALIP=$PWD/real
SITE=$PWD/site; OLD=old; PORT=22; SSH=(false); STATE=""
SERVICES=(panel); WATCH=(watch)
. "$NOTE"
"""
    + next(line for line in SRC.splitlines() if line.startswith("COUNT="))
    + "\n"
    + "\n".join(
        function(SRC, f)
        for f in (
            "say",
            "die",
            "note",
            "count",
            "merge_env",
            "start",
            "copy",
            "finish",
            "hand_over",
            "live_here",
            "restore",
        )
    )
)
MOCK = """
old() {
 case "$1" in
 true) : ;;
 "cat $APP/VERSION"*) echo 1.25.5; echo ok ;;
 "command "*) : ;;
 "du "*) echo 1 ;;
 "systemctl stop"*) rm -f old-on ;;
 "systemctl start"*) touch old-on ;;
 "cd "*) cat >/dev/null; cp old.db snap; count snap ;;
 test) return 1 ;;
 "cat >"*) cat >/dev/null; touch disabled ;;
 *) exit 12 ;;
 esac
}
connect() { :; }
my_ip() { echo 192.0.2.2; }
df() { printf 'disk\n1 2 3 8192\n'; }
systemd-run() { touch scheduled; }
patient() { cp old-segment new/hls/segment; }
pull() { cmp old-segment new/hls/segment; }
rsync() { case "${!#}" in */move.db) cp snap "${!#}";; *) cp env "${!#}";; esac; }
systemctl() { case "$1" in is-active) return 1;; start) touch new-on;; stop) rm -f new-on;; esac; }
runuser() { while [ "$1" != -- ]; do shift; done; shift; "$@"; }
install() { shift 4; command install "$@"; }
ip_of() { echo 192.0.2.1; }
seen_ip() { echo 192.0.2.2; }
relay() { echo relay; }
chown() { :; }
status() { :; }
tasma() { :; }
curl() { :; }
cut_here() { if [ "$CUT" = "$1" ]; then kill -KILL "$BASHPID"; fi; }
"""
POINTS = {
    "start": [
        'connect "$1"',
        "theirs=$(old",
        "old 'command",
        "need=$(old",
        "( umask",
        "systemctl stop",
        "systemctl reset",
        "systemctl is-active",
    ],
    "copy": ["patient --info=progress2 &&", "note STATE copied"],
    "finish": [
        "patient --info=progress2 ||",
        'old "systemctl stop',
        ")",
        'systemctl stop "${SERVICES[@]}"',
        "patient",
        "rsync -a -e",
        "if old test",
        '[ "$(python3',
        "a=$(count",
        "miss=$(pull",
        '[ -z "$miss"',
        'rm -f "$DATA"/tasma.db',
        "chown -R",
        "merge_env /etc",
        "printf '# tasma",
        "systemctl start",
        "tasma nginx",
        "for _ in",
        "tasma test",
        "trap - ERR INT TERM",
        "hand_over",
        "note STATE switched",
    ],
    "hand_over": [
        "me=$(seen_ip",
        "DOMAINS=$",
        "note ME",
        "if [ -n",
        "note STATE done",
    ],
    "restore": [
        "systemctl stop",
        "install -o",
        '( cd "$APP"',
        'rm -f "$DATA/restore',
        "systemctl start",
    ],
}


def program(action):
    body = BASE.replace("/etc/tasma/env.move", '"$PWD/env.move"').replace(
        "/etc/letsencrypt", '"$PWD/certs"'
    )
    out, marks, active, inside = [], [], False, action
    for line in body.splitlines():
        # finish oxirida hand_over chaqiriladi: uning qadamlarida ham uziladi
        for f in [action] + (["hand_over"] if action == "finish" else []):
            if line.startswith(f + "() {"):
                active, inside = True, f
        if line == "}":
            active = False
        if (
            active
            and line.startswith("  ")
            and not line.startswith("   ")
            and line.strip().startswith(tuple(POINTS[inside]))
        ):
            if line.strip().startswith('rm -f "$DATA"/tasma.db'):
                a, line = line.split("; ", 1)
                out += [a, "cut_here removed"]
                marks.append("removed")
            out.append(line)
            marks.append(str(len(marks) + 1))
            out.append("cut_here " + marks[-1])
        else:
            out.append(line)
    return "\n".join(out) + MOCK + "\n" + action + (
        ' "$PWD/archive"'
        if action == "restore"
        else " old"
        if action == "start"
        else ""
    ), marks


def run(d, script, cut=""):
    return subprocess.run(
        ["bash", "-c", script],
        check=False,
        cwd=d,
        env=dict(
            os.environ,
            CUT=cut,
            APP=str(ROOT / "app"),
            TASMA_DATA=str(d / "new"),
            TASMA_RUN=str(d / "run"),
            TASMA_RUN_STATS=str(d / "stats"),
        ),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        timeout=25,
    )


class Move(unittest.TestCase):
    def fixture(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        (d / "new/hls").mkdir(parents=True)
        (d / "env").write_text("TASMA_OLD_DOMAINS=\n")
        (d / "old-segment").write_text("frame")
        (d / "old-on").touch()
        (d / "state").write_text("STATE=copied\n")
        with closing(sqlite3.connect(d / "old.db")) as c:
            for name in ("videos", "series", "episodes", "domains", "nodes"):
                c.execute(f"create table {name}(n int)")
            c.execute("insert into videos values(1)")
            c.commit()
        return d

    def test_start(self):
        script, points = program("start")
        for cut in [""] + points:
            with self.subTest(cut=cut):
                d = self.fixture()
                (d / "state").write_text("STATE=\n")
                (d / "VERSION").write_text("1.25.5\n")
                script_local = "APP=$PWD\n" + script
                if cut:
                    r = run(d, script_local, cut)
                    self.assertEqual(r.returncode, -signal.SIGKILL, r.stderr)
                r = run(d, script_local)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertTrue((d / "old-on").exists() and (d / "scheduled").exists())

    def test_copy_and_finish(self):
        for action in ["copy", "finish"]:
            script, points = program(action)
            print(action, len(points), flush=True)
            for cut in [""] + points:
                with self.subTest(action=action, cut=cut):
                    d = self.fixture()
                    if action == "copy":
                        (d / "state").write_text("STATE=copying\n")
                    db = d / "new/tasma.db"
                    if cut:
                        r = run(d, script, cut)
                        self.assertEqual(r.returncode, -signal.SIGKILL, r.stderr)
                    live = (d / "new-on").exists()
                    if live:
                        with closing(sqlite3.connect(db)) as c:
                            c.execute("insert into videos values(42)")
                            c.commit()
                    if "STATE=done" not in (d / "state").read_text():
                        r = run(d, script)
                        self.assertEqual(r.returncode, 0, r.stderr)
                    if action == "copy":
                        self.assertIn("STATE=copied", (d / "state").read_text())
                        self.assertEqual((d / "new/hls/segment").read_text(), "frame")
                        continue
                    self.assertTrue((d / "new-on").exists())
                    self.assertFalse((d / "old-on").exists())
                    with closing(sqlite3.connect(db)) as c:
                        self.assertEqual(
                            c.execute("select n from videos order by n").fetchall(),
                            [(1,), (42,)] if live else [(1,)],
                        )
                    self.assertTrue(
                        (d / "disabled").exists(),
                        "old services still enabled at reboot",
                    )

    def test_restore(self):
        script, points = program("restore")
        for cut in [""] + points:
            with self.subTest(cut=cut):
                d = self.fixture()
                (d / "state").write_text("STATE=\n")
                make = """cd "$APP"; python3 - <<'MAKE'
import common as c, vault
c.init()
db=c.db()
db.execute("insert into videos(id,title,filename,size,created,status) values('filmtest01','sample','sample.mp4',8,1,'ready')")
vault.make(db)
MAKE"""
                r = run(d, make)
                self.assertEqual(r.returncode, 0, r.stderr)
                (d / "new/backup/panel.tar.gz").rename(d / "archive")
                db = d / "new/tasma.db"
                db.unlink()
                if cut:
                    r = run(d, script, cut)
                    self.assertEqual(r.returncode, -signal.SIGKILL, r.stderr)
                r = run(d, script)
                self.assertTrue((d / "new-on").exists(), r.stderr)
                with closing(sqlite3.connect(db)) as c:
                    self.assertEqual(
                        c.execute("select id from videos").fetchall(), [("filmtest01",)]
                    )
                if not cut:
                    self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
