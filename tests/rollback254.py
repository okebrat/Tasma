"""One real SQLite file through 1.25.4 -> 1.25.1 -> 1.25.4; no services."""
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = "e5c369b6ad7f21ff81170b7fa3034b8dfca02282"


def exchange():
    path, phase = sys.argv[1:]
    sys.path.insert(0, str(Path(path) / "old" if phase == "old" else ROOT / "app"))
    import p2p
    p2p.BOOK = str(Path(path) / "p2p.db")
    t, data = json.load(sys.stdin)
    now = 1000 + t / 1000
    peer = "b" * 16
    report = dict(id=peer, secret=peer * 2, level="v720", free=8, last=30, at=10)
    if phase == "start":
        p2p.meet("local", dict(report, servers=123), now)
    if phase == "back":
        p2p.meet("local", dict(report, known=[data["id"]], free=7), now)
    result = p2p.meet("local", data, now)
    if phase == "old" and data["send"]:
        got = p2p.meet("local", report, now)
        assert got["mail"][0][0] == data["id"]
        p2p.meet("local", dict(report, send=[[data["id"], '{"r":"v=0"}']]), now)
    print(json.dumps(result))


def run():
    with tempfile.TemporaryDirectory() as folder:
        old = Path(folder) / "old"
        old.mkdir()
        (old / "lang").mkdir()
        for name in subprocess.check_output(["git", "ls-tree", "-r", "--name-only", OLD, "app/lang"], cwd=ROOT, text=True).splitlines():
            (old / "lang" / Path(name).name).write_bytes(subprocess.check_output(["git", "show", OLD + ":" + name], cwd=ROOT))
        for name in ("p2p.py", "static/p2p.js", "cluster.py", "common.py", "i18n.py"):
            raw = subprocess.check_output(["git", "show", OLD + ":app/" + name], cwd=ROOT)
            (old / Path(name).name).write_bytes(raw)
        for client in ("new", "old"):
            db = Path(folder) / "p2p.db"
            db.unlink(missing_ok=True)
            subprocess.run(["node", str(ROOT / "tests/open254.js"), sys.executable, folder, client], check=True)
            con = sqlite3.connect(db)
            try:
                assert con.execute("pragma integrity_check").fetchone() == ("ok",)
                assert con.execute("select sum(servers) from shared").fetchone() == (123,)
                assert con.execute("select count(*) from peers where links=1").fetchone() == (1,)
                assert con.execute("select count(*) from calls").fetchone() == (0,)
                assert con.execute("select count(*) from mail").fetchone() == (0,)
            finally:
                con.close()


if __name__ == "__main__":
    exchange() if len(sys.argv) > 1 else run()
