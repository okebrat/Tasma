"""Offline old checkout -> this version. Only temporary paths and simulated services. The steps of the new controller are in uzilish.py."""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = {
    "1.21.4": "16e296f211da8ee081e6d12b1f278d98100caa86",
    "1.22.6": "ea72552d5224f1bc5a2cb0d7c68858cd25eb44cd",
}

NEW = (ROOT / "app/VERSION").read_text().strip()

PROBE = """
import common as c, json, sys, os
from pathlib import Path
c.init()
db = c.db()
if sys.argv[1] == "seed":
    c.set_setting(db,"link_hours",18)
    c.set_setting(db,"keep_source",True)
    if "lang" in c.DEFAULTS:
        c.set_setting(db,"lang","kk")
        c.set_setting(db,"player_lang","ru")
    db.execute("INSERT INTO videos(id,title,filename,size,status,version,duration,created) VALUES('demo000001','Qor & qor','demo.mp4',8,'ready',1,80,1)")
    db.execute("INSERT INTO domains(domain,created) VALUES('film.test',1)")
    db.execute("INSERT INTO stats_total VALUES(100,2222,6)")
    db.execute("INSERT INTO stats_past VALUES('demo000001',12345,45)")
    db.execute("INSERT INTO stats_video VALUES('demo000001',100,2222,6,11)")
    p = Path(c.HLS)/'demo000001'
    p.mkdir()
    (p/'part.ts').write_bytes(bytes(range(8)))
assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
d = {t:[dict(x) for x in db.execute('SELECT * FROM '+t)] for t in
     ('videos','stats_total','stats_past','stats_video','domains')}
d['settings'] = dict(db.execute('SELECT key,value FROM settings'))
d['part'] = list((Path(c.HLS)/'demo000001/part.ts').read_bytes())
db.close()
import app
app.server_ip=lambda:''
client=app.app.test_client()
d['off']=[]
for path in ('/v/demo000001','/v/demo000001.jpg','/s/absent'):
    for ref in ('https://film.test/item','https://other.test/item',''):
        res=client.get(path,headers={'Host':'cdn.test','Referer':ref})
        d['off'].append([res.status_code, res.headers.get('Content-Security-Policy'),
                         b'noindex' in res.data, b'VideoObject' in res.data])
print(json.dumps(d))
"""


def function(code, name):
    start = code.index("\n" + name + "() {") + 1
    return code[start : code.index("\n}", start) + 2]


class Upgrades(unittest.TestCase):
    def scenario(self, version, mode):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name).resolve()

        def old(path):
            return subprocess.check_output(["git", "show", OLD[version] + ":" + path], cwd=ROOT)

        archive = subprocess.check_output(["git", "archive", OLD[version], "app"], cwd=ROOT)
        subprocess.run(["tar", "-xf", "-", "-C", root], input=archive, check=True)
        data = root / "data"
        data.mkdir()
        env = dict(
            os.environ,
            TASMA_DATA=str(data),
            TASMA_RUN=str(root / "run"),
            TASMA_RUN_STATS=str(root / "stats"),
            PYTHONDONTWRITEBYTECODE="1",
            PATH=str(Path(sys.executable).parent) + ":" + os.environ["PATH"],
        )

        def probe(seed=False):
            output = subprocess.check_output(
                [sys.executable, "-c", PROBE, "seed" if seed else "check"], env=env, cwd=root / "app"
            )
            return json.loads(output)

        before = probe(True)
        self.assertEqual(before["off"][0][0], 200)
        shutil.copytree(ROOT / "app", root / "app.new")
        if mode == "success":
            (root / "app").rename(root / "app.old")
            (root / "app.new").rename(root / "app")
            after = probe()
            self.assertEqual(after, probe())
            self.assertEqual((root / "app/VERSION").read_text().strip(), NEW)
            if version == "1.21.4":
                before["settings"].update(lang=json.dumps("uz"), player_lang=json.dumps("uz"))
            for domain in after["domains"]:
                self.assertEqual(domain.pop("asked"), 0)
            for v in after["videos"]:
                self.assertEqual(v.pop("about"), "")
            self.assertEqual(before, after)
            return

        # Use the pre-upgrade controller, not the new one. Only the switch
        # of install.sh runs. All system paths are redirected to the sandbox.
        source = old("deploy/tasma").decode()
        functions = "\n".join(function(source, n) for n in ("make_backup", "restore_backup", "run_update"))
        functions = functions.replace("/usr/local/bin/tasma", '"$PWD/tool"').replace(
            "/run/lock/tasma-update.lock", '"$PWD/lock"'
        )
        (root / "units").mkdir()
        for f in ("env", "site", "units/tasma-web.service"):
            (root / f).touch()
        tool = root / "tool"
        tool.write_text("#!/bin/sh\ntest -s app/VERSION\n")
        tool.chmod(0o755)
        stage = root / "stage"
        stage.mkdir()
        kill = 'kill -KILL "$PPID"\nexit 1\n'
        (stage / "install.sh").write_text(
            "set -e\n"
            + function((ROOT / "install.sh").read_text(), "swap_app")
            + "\n"
            + (kill if mode == "before" else "swap_app\n" + (kill if mode == "after" else "exit 1"))
        )
        prelude = """
export APP="$PWD/app" DATA="$PWD/data" ROLE=main
BACKUPS="$PWD/backups"; UNITS="$PWD/units"; SITE="$PWD/site"; ENVF="$PWD/env"
SERVICES=()
systemctl() { :; }
nginx() { :; }
step() { :; }
wait_web() { test -s "$APP/VERSION"; }
as_app() { (cd "$APP" && "$@"); }
"""
        result = subprocess.run(
            ["bash", "-c", prelude + functions + '\nrun_update "$PWD/stage"'],
            cwd=root,
            env=env,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 1 if mode == "error" else -signal.SIGKILL)
        self.assertTrue(list(root.glob("backups/*/tasma.db")))
        self.assertTrue((root / "app/VERSION").is_file(), "No active app after interruption")
        # A whole program is in place, the old or the new one: every file of it
        want = NEW if mode == "after" else version
        self.assertEqual((root / "app/VERSION").read_text().strip(), want)
        if mode == "after":
            files = lambda d: {str(p.relative_to(d)): p.read_bytes() for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
            self.assertEqual(files(root / "app"), files(ROOT / "app"))
            self.assertEqual([v["id"] for v in probe()["videos"]], ["demo000001"])
        else:
            self.assertEqual(probe(), before)

    def test_matrix(self):
        for version in OLD:
            for mode in ("success", "error", "before", "after"):
                with self.subTest(version=version, mode=mode):
                    self.scenario(version, mode)


if __name__ == "__main__":
    unittest.main()
