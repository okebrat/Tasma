"""Check the opt-in decisions from the shipped shell functions with recording fakes.

No system commands are available to the shell under test. No services, downloads
or real firewall rules are involved.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONTROL = (ROOT / "deploy/tasma").read_text()
MOVE = (ROOT / "app/move.sh").read_text()
INSTALL = (ROOT / "install.sh").read_text()
PORTS = ["1935/tcp", "8890/udp", "8189", "7881/tcp", "7882/udp"]


def function(source, name):
    start = source.index("\n" + name + "() {") + 1
    return source[start:source.index("\n}", start) + 2]


def simulate(action, decision="off", fail="", firewall="active"):
    start = INSTALL.index("    local live; live=$(tasma live-decide")
    end = INSTALL.index("\n  fi", start)
    script = "\n".join([
        "set -eu", "exec 3>&1", "APP=$PWD/app DATA=$PWD/data ROLE=main",
        next(line for line in CONTROL.splitlines() if line.startswith("LIVE_PORTS=(")),
        *(function(CONTROL, name) for name in ("live_ports", "live_apply", "live_request")),
        function(MOVE, "live_here"),
        "upgrade() {\n" + INSTALL[start:end] + "\n}",
        r"""
        log() { printf '%s\n' "$*" >&3; }
        tail() { local last=""; while read -r line; do last=$line; done; echo "$last"; }
        grep() { local value; read -r value && [[ "$value" == "Status: active" ]]; }
        ufw() { if [ "$1" = status ]; then echo "Status: $FIREWALL"; else log ufw "$@"; fi; }
        download() {
          log download "$1"
          if [[ "$FAIL" == "$1" ]]; then WHY="unavailable $1"; return 1; fi
        }
        get_mediamtx() { download mediamtx; }
        get_livekit() { download livekit; }
        get_lkjs() { download client; }
        systemctl() { log service "$@"; }
        install() { log install; }
        rm() { log cleanup "$1"; }
        job_status() { log job "$@"; }
        as_app() { [[ "$*" == *live_on* ]] && log persist; }
        tasma() {
          case "$1" in
            live-decide) echo "$DECISION";;
            live-apply) log apply "$2";;
            *) exit 99;;
          esac
        }
        """ , action])
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c", script],
                                cwd=tmp, text=True, check=True, capture_output=True,
                                env=dict(PATH=tmp, DECISION=decision, FAIL=fail, FIREWALL=firewall))
    return result.stdout.splitlines()


class Setup(unittest.TestCase):
    def test_off_skips_downloads(self):
        events = simulate("live_apply off")
        self.assertEqual(events, ["service disable --now tasma-live"] +
                         ["ufw delete allow " + port for port in PORTS] + ["cleanup -rf"])
        self.assertEqual(simulate("live_apply off", firewall="inactive"),
                         ["service disable --now tasma-live", "cleanup -rf"])

    def test_install_after_opt_in(self):
        events = simulate("live_request")
        self.assertEqual(events, ["cleanup -f", "job live running", "download mediamtx",
                                  "download livekit", "download client"] +
                         ["ufw allow " + port for port in PORTS] +
                         ["install", "service enable tasma-live", "service restart tasma-live",
                          "persist", "job live ok"])
        self.assertEqual(simulate("ROLE=node; live_request"), ["cleanup -f"])

    def test_failed_download_stays_off_and_reports_reason(self):
        for dependency in ("mediamtx", "livekit", "client"):
            with self.subTest(dependency=dependency):
                events = simulate("live_request", fail=dependency)
                self.assertEqual(events[-1], "job live error  unavailable " + dependency)
                self.assertFalse(any(x.startswith(("ufw ", "install", "service ", "persist"))
                                     for x in events))

    def test_move_restore_upgrade_preserve_decision(self):
        for action in ("upgrade", "live_here"):
            for choice in ("on", "off", "", "unknown"):
                with self.subTest(action=action, decision=choice):
                    calls = [x for x in simulate(action, decision=choice) if x.startswith("apply ")]
                    self.assertEqual(calls, ["apply off" if choice == "off" else "apply on"])
        self.assertGreaterEqual(MOVE.count("; live_here"), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
