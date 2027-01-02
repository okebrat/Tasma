"""Offline camera behind a router. Run on Linux with Python 3.12 and iptables.

    unshare --user --map-current-user --keep-caps --net --pid --mount-proc \\
        --fork --kill-child python3 tests/nat132.py

Set the same CHROME, TASMA_MTX and NGINX paths as for camera127.py.
Three fresh network namespaces have no link to the host. The router is the
only device that has the translated address. Only the test ports are routed.
"""
import os
from pathlib import Path
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

import camera127
from efir import BOX, c, ingest, until

PUBLIC = "198.51.100.1"
SERVER = "10.76.0.2"


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def network(test):
    os.unshare(os.CLONE_NEWNET)
    test.assertEqual([name for _, name in socket.if_nameindex()], ["lo"])
    handle = os.open("/proc/self/ns/net", os.O_RDONLY)
    test.addCleanup(os.close, handle)
    run("ip", "link", "set", "lo", "up")
    return handle


def select(handle):
    os.setns(handle, os.CLONE_NEWNET)


def wire(local, address, peer, handle):
    run("ip", "link", "add", local, "type", "veth", "peer", "name", peer,
        "netns", f"/proc/{os.getpid()}/fd/{handle}")
    run("ip", "addr", "add", address + "/24", "dev", local)
    run("ip", "link", "set", local, "up")


def connect(handle, device, ip, gateway):
    select(handle)
    run("ip", "addr", "add", ip + "/24", "dev", device)
    run("ip", "link", "set", device, "up")
    run("ip", "route", "add", "default", "via", gateway)


def router(test, panel, phone):
    handle = network(test)
    wire("wan", PUBLIC, "handset", phone)
    wire("lan", "10.76.0.1", "panel", panel)
    test.assertEqual({n for _, n in socket.if_nameindex()}, {"lo", "wan", "lan"})
    test.assertFalse(run("ip", "route", "show", "default"))
    run("iptables", "-P", "FORWARD", "DROP")
    for proto, port in (("tcp", "18090"), ("udp", "8189"), ("tcp", "8189")):
        rule = ["-i", "wan", "-p", proto, "--dport", port]
        run("iptables", "-t", "nat", "-A", "PREROUTING", *rule, "-d", PUBLIC,
            "-j", "DNAT", "--to-destination", SERVER)
        run("iptables", "-A", "FORWARD", *rule, "-o", "lan", "-d", SERVER,
            "-m", "conntrack", "--ctstate", "DNAT", "-j", "ACCEPT")
    run("iptables", "-A", "FORWARD", "-i", "lan", "-o", "wan",
        "-m", "conntrack", "--ctstate", "ESTABLISHED", "-j", "ACCEPT")
    Path("/proc/sys/net/ipv4/ip_forward").write_text("1\n")
    return handle


class Client:
    """The page and WHIP endpoint use loopback as the browser's secure origin."""
    server = SERVER

    def __init__(self, test, panel, phone):
        self.test, self.panel, self.phone = test, panel, phone

    def __enter__(self):
        select(self.phone)
        self.test.addCleanup(select, self.panel)
        with socket.socket() as direct:
            direct.settimeout(0.5)
            self.test.assertNotEqual(direct.connect_ex((SERVER, 18090)), 0)
        root = Path(BOX, "browser")
        (root / "logs").mkdir(parents=True)
        (root / "front.conf").write_text("""
daemon off;
pid nginx.pid;
error_log /dev/null;
events {}
http {
    access_log off;
    client_body_temp_path body;
    proxy_temp_path proxy;
    fastcgi_temp_path fastcgi;
    uwsgi_temp_path uwsgi;
    scgi_temp_path scgi;
    server {
        listen 127.0.0.1:18090;
        location / {
            proxy_set_header Host $http_host;
            proxy_pass http://""" + PUBLIC + """:18090;
        }
    }
}""")
        self.front = subprocess.Popen([os.environ["NGINX"], "-p", str(root) + "/", "-c", "front.conf"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.test.addCleanup(self.stop)
        self.test.assertTrue(until(ready, 6))
        return self

    def stop(self):
        if self.front.poll() is None:
            self.front.terminate()
            self.front.wait(6)

    def __exit__(self, *args):
        self.stop()
        select(self.panel)


def ready():
    with socket.socket() as client:
        client.settimeout(0.5)
        return client.connect_ex(("127.0.0.1", 18090)) == 0


class Camera(unittest.TestCase):
    def test_behind_router(self):
        self.assertTrue(ingest.here())
        original = os.open("/proc/self/ns/net", os.O_RDONLY)
        self.addCleanup(os.close, original)
        self.addCleanup(select, original)
        panel, phone = network(self), network(self)
        with patch.dict(os.environ, XTABLES_LOCKFILE=BOX + "/xtables.lock",
                        TASMA_DOMAIN="", TASMA_VIDEO_DOMAIN=PUBLIC):
            gateway = router(self, panel, phone)
            connect(phone, "handset", "198.51.100.2", PUBLIC)
            connect(panel, "panel", SERVER, "10.76.0.1")
            self.assertEqual(c.server_ip(), "")
            self.assertNotIn(PUBLIC + "/", run("ip", "-4", "addr"))
            self.assertEqual(ingest.Ingest(BOX, c.server_ip).hosts(), PUBLIC)
            self.assertFalse(camera127.cameras(ENGINES, client=Client(self, panel, phone)))
            select(gateway)
            counters = run("iptables", "-nxvL", "FORWARD").splitlines()
            media = sum(int(line.split()[1]) for line in counters if "dpt:8189" in line)
            print("Forwarded media port bytes", media, flush=True)
            self.assertGreater(media, 100000)


ENGINES = camera127.ENGINES
if __name__ == "__main__":
    if len(sys.argv) > 1 and all(s in ENGINES for s in sys.argv[1:]):
        ENGINES = tuple(sys.argv[1:])
        del sys.argv[1:]
    unittest.main(verbosity=2)
