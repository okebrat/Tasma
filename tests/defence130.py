"""Local regression checks for service defaults and ordinary panel workflows.

Run in a separate process with Flask. No server or systemd instance is used.
"""
import configparser
import secrets
import unittest
from pathlib import Path

from almashish import app, c, regressions

ROOT = Path(__file__).resolve().parents[1]


class Units(unittest.TestCase):
    def test_runtime_service_defaults(self):
        """Check the shipped unit files, not an installed host's overrides."""
        for name in ("web", "node", "live", "worker", "stats"):
            with self.subTest(service=name):
                unit = configparser.ConfigParser(interpolation=None)
                with (ROOT / "deploy" / f"tasma-{name}.service").open(encoding="utf-8") as f:
                    unit.read_file(f)
                service = unit["Service"]
                self.assertEqual(service["User"], "tasma")
                self.assertEqual(service["Group"], "www-data")
                self.assertEqual(int(service["UMask"], 8), 0o027)
                for flag in ("NoNewPrivileges", "PrivateTmp", "ProtectHome"):
                    self.assertTrue(service.getboolean(flag), flag)
                self.assertEqual(service["ProtectSystem"], "strict")
                self.assertEqual(service["ReadWritePaths"].split(), ["/var/lib/tasma"])


class Sessions(regressions.RegressionTests):
    def setUp(self):
        super().setUp()
        self.account()
        self.login(self.client)

    def test_logout_is_local_and_upload_resumes(self):
        second = app.app.test_client()
        self.login(second)
        vid = self.partial()
        self.assertEqual(self.client.post("/logout", headers={"X-Panel": "1"}).status_code, 200)
        self.assertEqual(self.client.get("/api/stats").status_code, 401)
        self.assertEqual(second.get("/api/stats").status_code, 200)
        self.assertEqual(self.state(vid), (4, "uploading"))
        self.login(self.client)
        self.finish_upload(vid)

    def test_password_change_keeps_the_active_upload(self):
        second = app.app.test_client()
        self.login(second)
        vid = self.partial()
        new = secrets.token_urlsafe(18)
        self.api("POST", "password", old=self.password, new=new)
        self.assertEqual(second.get("/api/stats").status_code, 401)
        self.assertEqual(self.client.get("/api/stats").status_code, 200)
        self.finish_upload(vid)
        self.password = new
        self.login(app.app.test_client())

    def finish_upload(self, vid):
        resumed = self.start(resume=vid)
        self.assertEqual(resumed.status_code, 200)
        self.assertEqual((resumed.json["id"], resumed.json["received"]), (vid, 4))
        self.assertEqual(self.send(vid, 4, b"aaaa").status_code, 200)
        self.assertEqual(self.state(vid), (8, "queued"))
        self.assertEqual(Path(c.source_path(vid)).read_bytes(), b"AAAAaaaa")


def load_tests(loader, tests, pattern):
    # The inherited tests are run separately by regressions.py.
    suite = loader.loadTestsFromTestCase(Units)
    suite.addTests(Sessions(name) for name in sorted(vars(Sessions)) if name.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main(verbosity=2)
