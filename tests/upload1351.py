"""Offline 1.35.1 uploads. CHROME=/path/to/chromium python3 tests/upload1351.py -v

The server is a disposable localhost child. Set UPLOAD_MIB=1024 to compare
1 GiB instead of 272 MiB. Firefox and Chromium use separate browser processes.
"""

from contextlib import closing
import filecmp
import logging
import multiprocessing as mp
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs

from playwright.sync_api import sync_playwright

MIB = 1 << 20
SPAWN = mp.get_context("spawn")


class PauseInput:
    """Pause before the second read, after the app wrote part of the chunk."""

    def __init__(self, source, paused):
        self.source = source
        self.paused = paused
        self.read_once = False

    def readinto(self, buf):
        if self.read_once:
            self.paused.set()
            threading.Event().wait(60)
            raise TimeoutError("Test did not stop its child")
        self.read_once = True
        return self.source.readinto(buf)


def server(root, password, mode, pipe, checkpoint):
    for name in ("DATA", "RUN", "RUN_STATS"):
        os.environ["TASMA_" + name] = str(root / name)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
    from werkzeug.security import generate_password_hash
    from werkzeug.serving import make_server
    import app
    import common as c

    logging.getLogger("werkzeug").disabled = True
    with closing(c.db()) as db:
        c.set_setting(db, "lang", "en")
        c.set_setting(db, "password", generate_password_hash(password))
    both = threading.Barrier(2, action=checkpoint.set, timeout=45)

    def wire(env, start):
        if env["PATH_INFO"].endswith("/data") and env["REQUEST_METHOD"] == "PUT":
            offset = int(parse_qs(env["QUERY_STRING"])["offset"][0])
            if mode == "interrupt" and offset:
                env["wsgi.input"] = PauseInput(env["wsgi.input"], checkpoint)
            # Only synchronize the first pair. A separate retry after the
            # panel identifies the second file has no partner to wait for.
            if mode == "parallel" and offset == 0 and not checkpoint.is_set():
                both.wait()
        return app.app(env, start)

    with make_server("127.0.0.1", 0, wire, threaded=True) as http:
        pipe.send(http.server_port)
        http.serve_forever()


def stop(child):
    if child.is_alive():
        child.terminate()
    child.join(10)
    if child.is_alive():
        child.kill()
        child.join(10)


class Upload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browsers = {}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.password = secrets.token_hex(16)

    def start(self, mode="normal"):
        receive, send = SPAWN.Pipe(duplex=False)
        self.checkpoint = SPAWN.Event()
        self.child = SPAWN.Process(target=server, args=(self.root, self.password, mode, send, self.checkpoint))
        self.child.start()
        self.addCleanup(stop, self.child)
        send.close()
        with receive:
            self.assertTrue(receive.poll(30), "Local test server did not start")
            self.site = "http://127.0.0.1:%d" % receive.recv()

    def panel(self, engine="chromium"):
        if engine not in self.browsers:
            opts = {"executable_path": os.environ["CHROME"]} if engine == "chromium" else {}
            browser = getattr(self.pw, engine).launch(**opts)
            self.browsers[engine] = browser
            self.addClassCleanup(browser.close)
        ctx = self.browsers[engine].new_context(service_workers="block")
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        page.goto(self.site)
        page.locator('input[name="password"]').fill(self.password)
        page.locator('form[action="/login"] button').click()
        page.locator('#nav a[href="#videolar"]').click()
        page.get_by_text("Upload video", exact=True).first.wait_for()
        return page

    def rows(self):
        with closing(sqlite3.connect(self.root / "DATA/tasma.db")) as con:
            return con.execute("SELECT id, received, status FROM videos").fetchall()

    def disk(self, vid):
        return self.root / "DATA/uploads" / vid

    def pick(self, page, file, resume=False):
        if resume:
            page.locator("main .item").first.click()
        label = "Choose the file and resume" if resume else "Upload video"
        with page.expect_file_chooser() as fc:
            page.get_by_text(label, exact=True).first.click()
        fc.value.set_files(file)

    def queued(self, page, count):
        end = time.monotonic() + 90
        while time.monotonic() < end:
            rows = self.rows()
            if len(rows) == count and all(row[2] == "queued" for row in rows):
                return rows
            page.wait_for_timeout(60)
        self.fail(f"Did not queue {count} uploads: {self.rows()}")

    def test_restart_in_second_chunk(self):
        self.start("interrupt")
        src = self.root / "Film.mp4"
        src.write_bytes(os.urandom(18 * MIB + 13))
        page = self.panel()
        self.pick(page, src)
        self.assertTrue(self.checkpoint.wait(30), "No in-flight chunk")
        self.child.kill()
        self.child.join(10)
        self.assertFalse(self.child.is_alive())
        page.close()
        (vid, received, status), = self.rows()
        partial = self.disk(vid).stat().st_size
        self.assertEqual(status, "uploading")
        self.assertTrue(0 < received < partial < src.stat().st_size)
        self.start()
        self.assertEqual(self.rows(), [(vid, received, "uploading")])
        src = src.rename(self.root / "Renamed.mp4")
        page = self.panel()
        self.pick(page, src, resume=True)
        self.assertEqual(self.queued(page, 1), [(vid, src.stat().st_size, "queued")])
        self.assertTrue(filecmp.cmp(src, self.disk(vid), shallow=False))
        print("Restart: committed, on disk, complete", received, partial, src.stat().st_size, flush=True)

    def test_two_browsers(self):
        self.start("parallel")
        sources = []
        pages = [self.panel(engine) for engine in ("chromium", "firefox")]
        for i, page in enumerate(pages):
            src = self.root / str(i) / "Film.mp4"
            src.parent.mkdir()
            src.write_bytes(os.urandom(12 * MIB + 29))
            sources.append(src)
            self.pick(page, src)
        self.assertTrue(self.checkpoint.wait(50), "First chunks did not overlap")
        rows = self.queued(pages[0], 2)
        self.assertEqual(len({row[0] for row in rows}), 2)
        for src in sources:
            self.assertEqual(sum(filecmp.cmp(src, self.disk(row[0]), shallow=False) for row in rows), 1)

    def test_large(self):
        self.start()
        prefix = int(os.environ.get("UPLOAD_MIB", "272")) * MIB
        self.assertGreater(prefix, 256 * MIB)
        vid = "filmtest01"
        src = self.root / "Renamed.mp4"
        with src.open("wb") as a, self.disk(vid).open("wb") as b:
            for i in range(prefix // MIB):
                block = i.to_bytes(4, "little") * (MIB // 4)
                a.write(block)
                b.write(block)
            a.write(os.urandom(2 * MIB + 31))
        with closing(sqlite3.connect(self.root / "DATA/tasma.db")) as con:
            con.execute("INSERT INTO videos(id,title,filename,size,received,status,created) "
                        "VALUES(?, 'Film', 'Film.mp4', ?, ?, 'uploading', ?)",
                        (vid, src.stat().st_size, prefix, time.time()))
            con.commit()
        p = self.panel()
        p.evaluate("""() => {
          window.compare = [];
          new MutationObserver(() => {
            const t = document.querySelector('#vstate')?.textContent || '';
            const match = /Comparing with the uploaded part: (\\d+)%/.exec(t);
            if (match && +match[1] !== compare.at(-1)?.[0]) compare.push([+match[1], performance.now()]);
          }).observe(document.body, {childList:true, characterData:true, subtree:true});
        }""")
        self.pick(p, src, resume=True)
        self.assertEqual(self.queued(p, 1), [(vid, src.stat().st_size, "queued")])
        p.wait_for_function("""() => performance.getEntriesByType('resource')
            .some(r => r.name.includes('/data?offset='))""")
        self.assertTrue(filecmp.cmp(src, self.disk(vid), shallow=False))
        points, calls, offsets = p.evaluate("""() => {
          const items = performance.getEntriesByType('resource');
          return [compare, items.filter(r => r.name.endsWith('/proof')).map(r => [r.duration, r.responseEnd]),
                  items.filter(r => r.name.includes('/data?offset=')).map(r => +new URL(r.name).searchParams.get('offset'))];
        }""")
        self.assertEqual(len(calls), (prefix + 256 * MIB - 1) // (256 * MIB))
        self.assertTrue(offsets and min(offsets) == prefix)
        percents = [point[0] for point in points]
        self.assertTrue(percents and percents[0] == 0 and 95 <= percents[-1] <= 100, percents)
        self.assertEqual(percents, sorted(set(percents)))
        print("Compared MiB", prefix // MIB, "percent", percents[0], percents[-1], "steps", len(points),
              "request ms", [round(r[0], 1) for r in calls],
              "first progress to last response ms", round(calls[-1][1] - points[0][1], 1), flush=True)


if __name__ == "__main__":
    unittest.main()
