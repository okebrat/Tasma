"""Repeat the 1.30.0 offline review. Run suites in separate processes.

Use 'python3 tests/check130.py --help' to select a group. For the browser
group set CHROME to the Chromium executable and install Playwright's Firefox
and WebKit. A failed suite does not prevent the rest from running.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    "panel": ("defence130", "regressions", "almashish"),
    "recovery": ("upgrade23", "restart234", "uzilish", "disk255", "move255", "handover261"),
    "live": ("efir Rules Networks", "live127 Admission", "programme128"),
    "webinar": ("event130", "ban130"),
    "seo": ("search", "seo23"),
    "p2p": ("calls254", "meet252",
            "p2p Meet Sums Helpers.test_nodes_come_first Helpers.test_node_opens_when_told Addresses"),
    "browser": ("web130", "dual130", "web23"),
}


def run(case):
    file, *names = case.split()
    cmd = [sys.executable, f"tests/{file}.py", "-v", *names]
    print(f"\n== {case} ==", flush=True)
    # Some fixtures use setdefault for application paths at import time.
    # Never inherit TASMA_DATA or credentials from an installed instance.
    env = {k: v for k, v in os.environ.items() if not k.startswith("TASMA_")}
    with tempfile.TemporaryDirectory(prefix="tasma-check-") as tmp:
        env.update(TMPDIR=tmp, PYTHONDONTWRITEBYTECODE="1", TASMA_ALL_BROWSERS="1")
        for key in ("DATA", "RUN", "RUN_STATS"):
            path = Path(tmp) / key
            path.mkdir()
            env["TASMA_" + key] = str(path)
        return subprocess.run(cmd, cwd=ROOT, env=env).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", action="append", choices=GROUPS,
                        help="Repeat this option to select several groups. Default: all.")
    selected = parser.parse_args().group or GROUPS
    failed = []
    total = 0
    for group in dict.fromkeys(selected):
        for case in GROUPS[group]:
            total += 1
            if run(case):
                failed.append(case)
    print(f"\nSuites passed: {total - len(failed)}/{total}")
    for case in failed:
        print(f"Check the output above for {case}")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
