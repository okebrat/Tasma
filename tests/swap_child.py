"""Run only as a subprocess of recovery12.Restart, against that test's temporary DB."""
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import common as c
import worker


def crash():
    os.kill(os.getpid(), signal.SIGKILL)


def stop_after(module, method, nth):
    real = getattr(module, method)

    def wrap(*args, **kwargs):
        nonlocal nth
        result = real(*args, **kwargs)
        nth -= 1
        if not nth:
            crash()
        return result
    setattr(module, method, wrap)


class Connection:
    def __init__(self, db, stage):
        self.db, self.stage = db, stage

    def __getattr__(self, key):
        return getattr(self.db, key)

    def execute(self, sql, *args):
        if sql == "COMMIT" and self.stage == "before":
            crash()
        result = self.db.execute(sql, *args)
        if sql == "COMMIT" and self.stage == "after":
            crash()
        return result


def run(stage):
    if stage == "restart":
        # Real startup and one complete queue scan, no background networking.
        worker.fetch.run = lambda: None
        real = worker.open_new

        def once(db):
            real(db)
            raise SystemExit(0)
        worker.open_new = once
        worker.main()
    else:
        db = c.db()
        if stage in ("before", "after"):
            db = Connection(db, stage)
        else:
            name, nth = stage.split("-")
            stop_after(worker.shutil if name == "copy2" else worker.os, name, int(nth))
        worker.swap(db)
        raise RuntimeError("requested checkpoint not reached")


if __name__ == "__main__":
    if not (Path(c.DATA) / ".disposable-swap-test").is_file():
        raise SystemExit("Missing test fixture")
    run(sys.argv[1])
