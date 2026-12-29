"""Imported from almashish.py after its isolated app setup."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

import app
import common as c
import vault
from recovery12 import Sandbox


class Appearance(Sandbox):
    def setUp(self):
        super().setUp()
        self.client = app.app.test_client()
        self.look = c.DEFAULTS["look"].copy()
        self.sql("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                 "password", json.dumps("local-test-session"))
        with self.client.session_transaction() as s:
            s["admin"] = "local-test-session"[-16:]

    def save(self, data):
        return self.client.patch("/api/settings", json={"look": data}, headers={"X-Panel": "1"})

    def test_preview(self):
        guest = app.app.test_client()
        for kind in ("film", "serial"):
            path = "/korinish/" + kind
            self.assertEqual(guest.get(path).status_code, 404)
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200)
            self.assertIn(b"window.CFG=", page.data)
        self.assertEqual(self.client.get("/korinish/other").status_code, 404)

    def test_boundaries(self):
        for skin, colors in c.LOOKS.items():
            for alpha, radius, title in [(0, 0, "off"), (100, 24, "full"), (50, 12, "on")]:
                data = dict(self.look, **colors)
                data.update(skin=skin, alpha=alpha, round=radius, title=title, bg="#ABCdEF")
                self.assertEqual(app.check_look(data), dict(data, bg="#abcdef"))
                self.assertEqual(self.save(data).status_code, 200)

    def test_invalid(self):
        before = self.sql("SELECT * FROM settings WHERE key='look'")
        cases = [None, [], {}, "wrong"]
        cases.extend(dict(self.look, **{k: v}) for k, vals in {
            "alpha": [-1, 101, None, "xx"], "round": [-1, 25, [], ""],
            "skin": ["other", None], "title": ["bad", False]
        }.items() for v in vals)
        for key in ("accent", "text", "btn", "bg"):
            for value in ("#fff", "#00112200", "#gggggg", "ff0000", "red", "#abcdef ",
                          "#123456\n", "var(--color)", "rgb(1,2,3)", None, 123, []):
                cases.append(dict(self.look, **{key: value}))
        for data in cases:
            with self.subTest(data=data):
                with self.assertRaises((KeyError, TypeError, ValueError)):
                    app.check_look(data)
                self.assertEqual(self.save(data).status_code, 400)
                self.assertEqual(self.sql("SELECT * FROM settings WHERE key='look'"), before)


CHILD = """
import io, json, os, signal, sys, vault
replace = os.replace
def stop(src, dst):
    replace(src, dst)
    if dst == vault.FILE:
        os.kill(os.getpid(), signal.SIGKILL)
os.replace = stop
vault.take(json.loads(sys.argv[1]), io.BytesIO(sys.stdin.buffer.read()))
"""


class Interrupted(Sandbox):
    def interrupt(self, equal):
        self.video()
        old = self.make()
        first = Path(vault.FILE).read_bytes()
        self.sql("UPDATE videos SET title='film2'")
        new = self.make()
        second = Path(vault.FILE).read_bytes()
        # Valid gzip streams with deterministic size, independent of mtime or zlib version.
        def encode(d, raw, level):
            data = gzip.compress(gzip.decompress(raw), compresslevel=level, mtime=0)
            sha = hashlib.sha256(data).hexdigest()
            d.update(sha=sha, id=sha[:16], size=len(data))
            return data
        first = encode(old, first, 0)
        second = encode(new, second, 0 if equal else 6)
        self.assertEqual(len(first) == len(second), equal)
        self.assertNotEqual(old["sha"], new["sha"])
        vault.take(old, io.BytesIO(first))
        self.assertEqual(vault.note(), old)
        child = subprocess.run([sys.executable, "-c", CHILD, json.dumps(new)],
                               env=dict(os.environ, TASMA_DATA=c.DATA), cwd=Path(vault.__file__).parent,
                               input=second, timeout=20)
        self.assertEqual(child.returncode, -signal.SIGKILL)
        self.assertEqual(Path(vault.FILE).read_bytes(), second)
        self.assertEqual(json.loads(Path(vault.NOTE).read_text()), old)
        self.assertEqual(json.loads(Path(vault.NOTE+".new").read_text()), new)
        self.assertEqual(vault.note(), new)

    def test_same_size(self):
        self.interrupt(True)

    def test_different_size(self):
        self.interrupt(False)
