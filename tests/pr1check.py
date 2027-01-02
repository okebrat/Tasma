"""Follow up the three original PR #1 cases with local storage and real panel JS."""
import http.server
from pathlib import Path
import socketserver
import threading
import time
import unittest
from urllib.parse import urlsplit

import mobile255
import web23 as w
import stats

H = {"X-Panel": "1"}


class Storage(w.Local):
    def partial(self, name):
        r = self.boss.post("/api/videos", json={"filename": name, "size": 8}, headers=H)
        self.assertEqual(r.status_code, 200)
        vid = r.json["id"]
        r = self.boss.put(f"/api/videos/{vid}/data?offset=0", data=b"AAAA", headers=H)
        self.assertEqual(r.status_code, 200)
        return vid

    def state(self, vid):
        return tuple(self.db.execute(
            "SELECT received,status FROM videos WHERE id=?", (vid,)).fetchone())

    def test_completed_legacy_row_after_two_restarts(self):
        full, half = self.partial("full.mp4"), self.partial("half.mp4")
        Path(w.c.source_path(full)).write_bytes(b"AAAAaaaa")
        self.db.execute("UPDATE videos SET received=8 WHERE id=?", (full,))
        self.assertEqual(self.state(full), (8, "uploading"))
        for _ in range(2):
            w.c.init()
            self.assertEqual(self.state(full), (8, "queued"))
            self.assertEqual(self.state(half), (4, "uploading"))
            self.assertEqual(Path(w.c.source_path(full)).read_bytes(), b"AAAAaaaa")
            self.assertEqual(Path(w.c.source_path(half)).read_bytes(), b"AAAA")

    def test_cleanup_does_not_double_count_after_restart(self):
        vid = "filmaaaa11"
        hour = int(time.time()) // 3600 * 3600
        cutoff = hour - 400 * 86400

        def save(when, views):
            stats.save(self.db, dict(bytes=0, peak=0),
                       {vid: [10 * views, 1, views]} if views else {}, when)

        def check(past, total):
            rows = self.db.execute("SELECT bytes,views FROM stats_past WHERE vid=?", (vid,))
            self.assertEqual([tuple(r) for r in rows], [(past * 10, past)])
            self.assertEqual(self.boss.get("/api/stats").json["views"][vid], total)

        save(cutoff - 3600, 17)
        save(cutoff, 2)  # equality stays in the hourly table until the next hour
        save(hour, 1)
        check(17, 20)
        for _ in range(2):
            w.c.init()
            save(hour, 0)
            check(17, 20)
        save(hour + 3600, 3)
        check(19, 23)
        save(hour + 3600, 0)
        check(19, 23)


class Resume(mobile255.Panel):
    partial = Storage.partial
    state = Storage.state

    def setUp(self):
        super().setUp()
        case = self

        # WebKit does not always expose the body of a file-backed PUT to
        # Playwright. Let a loopback receiver read the browser's actual bytes.
        class Receiver(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_PUT(self):
                url = urlsplit(self.path)
                if url.path != f"/api/videos/{case.vid}/data":
                    return self.send_error(404)
                data = self.rfile.read(int(self.headers["Content-Length"]))
                response = case.boss.put(self.path, data=data, headers=H)
                case.chunks.append((url.query, data))
                self.send_response(response.status_code)
                self.send_header("Content-Type", response.content_type)
                self.send_header("Content-Length", str(len(response.data)))
                self.end_headers()
                self.wfile.write(response.data)

        server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Receiver)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.host = "127.0.0.1:%d" % server.server_address[1]

    def serve(self, route, url):
        req = route.request
        if url.netloc != self.host:
            return route.abort()
        if url.path == "/api/videos" and req.method == "POST":
            response = self.boss.post(url.path, json=req.post_data_json, headers=H)
            self.proofs.append(bool(response.json.get("samples")))
        elif url.path == f"/api/videos/{self.vid}/data" and req.method == "PUT":
            return route.continue_()
        else:
            return super().serve(route, url._replace(netloc="cdn.test"))
        return route.fulfill(status=response.status_code, body=response.data,
                             content_type=response.content_type)

    def check_file(self, engine, name, data):
        self.vid = self.partial("original.mp4")
        self.proofs, self.chunks = [], []
        w.c.set_setting(self.db, "lang", "en")
        page = self.page(engine, self.serve)
        page.goto("http://" + self.host + "/#videolar")
        dialogs = []

        def cancel(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        page.on("dialog", cancel)
        try:
            page.locator("main button.item").filter(has_text="original").first.click()
            button = page.get_by_role("button", name="Choose the file and resume", exact=True)
            with page.expect_file_chooser() as chosen:
                button.first.click()
            chosen.value.set_files({"name": name, "mimeType": "video/mp4", "buffer": data})
            limit = time.monotonic() + 6
            while not dialogs and not self.chunks and time.monotonic() < limit:
                page.wait_for_timeout(50)
            self.assertEqual(self.proofs, [True])
            path = Path(w.c.source_path(self.vid))
            if data == b"AAAAaaaa":
                self.assertEqual(dialogs, [])
                self.assertEqual(self.chunks, [("offset=4", b"aaaa")])
                self.assertEqual(self.state(self.vid), (8, "queued"))
                self.assertEqual(path.read_bytes(), data)
            else:
                self.assertEqual(len(dialogs), 1)
                self.assertIn("different file", dialogs[0])
                self.assertEqual(self.chunks, [])
                self.assertEqual(self.state(self.vid), (4, "uploading"))
                self.assertEqual(path.read_bytes(), b"AAAA")
        finally:
            page.close()
            self.boss.delete("/api/videos/" + self.vid, headers=H)

    def test_renamed_and_unrelated_files(self):
        for engine in w.ENGINES:
            for name, data in (("renamed.mp4", b"AAAAaaaa"),
                               ("other.mp4", b"BBBBbbbb"),
                               ("original.mp4", b"BBBBbbbb")):
                with self.subTest(engine=engine, filename=name):
                    self.check_file(engine, name, data)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([loader.loadTestsFromTestCase(Storage),
                               Resume("test_renamed_and_unrelated_files")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
