"""Fayl almashtirishning har bir qadamida uzilish va birga yuborilgan tahrirlar: yo hammasi o'tadi, yo hech biri."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import regressions

ROOT = tempfile.TemporaryDirectory()                 # app.py papkalarni import paytida yaratadi
for key in ("DATA", "RUN", "RUN_STATS"):
    os.environ["TASMA_" + key] = os.path.join(ROOT.name, key)
import app
import common as c
import stats
import worker

regressions.app, regressions.c, regressions.stats = app, c, stats
Base = regressions.RegressionTests


class Whole(Base):
    def pair(self):
        old = self.ready()
        new = self.start("new.mp4", replace=old).json["id"]
        self.send(new, 0, b"newvideo")
        self.db.execute("UPDATE videos SET version=1,status='ready' WHERE id=?", (new,))
        for v in (old, new):
            for folder, name in ((Path(c.HLS) / v, "master.m3u8"), (Path(c.meta_path(v)), "1.vtt")):
                folder.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(v)
        self.db.execute("UPDATE videos SET subs=? WHERE id=?", (json.dumps([{"n": 1, "name": "a", "lang": "uz"}]), new))
        worker.waiting.clear()
        return old, new

    def look(self, v):
        read = lambda p: p.read_bytes() if p.exists() else None
        return read(Path(c.HLS) / v / "master.m3u8"), read(Path(c.source_path(v))), read(Path(c.meta_path(v, "1.vtt")))

    def left(self):
        return [x for d in (c.HLS, c.UPLOADS, c.META) for x in os.listdir(d) if ".old" in x or ".tmp" in x]

    def test_every_step(self):
        """Har bir fayl amali navbat bilan bir marta ishlamay qoladi."""
        steps = 0
        for call in ("rename", "replace", "copy2"):
            for nth in range(1, 6):
                old, new = self.pair()
                before, count = (self.look(old), self.look(new)), [0]
                home = worker.shutil if call == "copy2" else worker.os
                real = getattr(home, call)

                def broken(*a, **k):
                    count[0] += 1
                    if count[0] == nth:
                        raise OSError("sinov")
                    return real(*a, **k)
                with self.subTest(call=call, nth=nth):
                    with patch.object(home, call, side_effect=broken):
                        worker.swap(self.db)
                    if count[0] < nth:                          # bunday qadam yo'q: almashish o'tgan
                        self.assertEqual(self.look(old), (new.encode(), b"newvideo", new.encode()))
                    else:
                        steps += 1
                        self.assertEqual((self.look(old), self.look(new)), before)
                        self.assertEqual(self.row(old)["version"], 1)
                        worker.waiting.clear()
                        worker.swap(self.db)                    # sabab ketgach o'zi o'tadi
                        self.assertEqual(self.look(old), (new.encode(), b"newvideo", new.encode()))
                    self.assertIsNone(self.row(new))
                    self.assertEqual(self.left(), [])
        self.assertGreaterEqual(steps, 5)

    def test_database_step(self):
        old, new = self.pair()
        before = self.look(old), self.look(new)
        self.db.execute("CREATE TRIGGER t BEFORE DELETE ON videos BEGIN SELECT RAISE(ABORT,'sinov'); END")
        with self.assertRaises(Exception):
            worker.swap(self.db)
        self.assertEqual((self.look(old), self.look(new)), before)
        self.db.execute("DROP TRIGGER t")
        worker.swap(self.db)
        self.assertEqual(self.look(old)[1], b"newvideo")

    def test_spare_flag(self):
        """Panel zaxira bo'lsa, player buni node'lar o'chiq paytda ham bilishi kerak: aks holda tomoshabin qaytmaydi."""
        v = self.ready()
        self.db.execute("UPDATE videos SET version=1 WHERE id=?", (v,))
        play = lambda: self.client.get(f"/play/v/{v}/{v}", query_string={"t": c.page_token("v", v), "w": "a"}).json
        self.assertEqual((play()["node"], play()["spare"]), ("main", False))
        self.db.execute("INSERT INTO nodes(id,name,url,capacity,created,state) VALUES('nodebir1','n','https://n.test',0,1,'active')")
        self.assertEqual((play()["node"], play()["more"], play()["spare"]), ("main", 0, True))
        c.set_setting(self.db, "main_role", "stream")
        self.assertFalse(play()["spare"])

    def test_look(self):
        v = self.ready()
        self.db.execute("UPDATE videos SET version=1 WHERE id=?", (v,))
        good = dict(c.LOOKS["lenta"], skin="lenta", title="full", arrows=False, next=True)
        for wrong in (dict(skin="yoq"), dict(accent="red"), dict(bg="#fff;}</script>"), dict(alpha=101), dict(round="x"), dict(title="")):
            self.api("PATCH", "settings", 400, look=dict(good, **wrong))
        self.api("PATCH", "settings", 400, look=None)
        self.assertEqual(c.get_settings(self.db)["look"]["skin"], "asosiy")
        self.api("PATCH", "settings", look=good)
        page = self.client.get("/v/" + v).get_data(as_text=True)
        self.assertIn(good["accent"], page)
        self.assertIn('"skin": "lenta"', page.replace('":"', '": "'))
        self.assertEqual(self.client.get("/korinish/serial").status_code, 200)
        self.assertEqual(app.app.test_client().get("/korinish/serial").status_code, 404)

    def test_edit_all_or_nothing(self):
        v = self.ready()
        (Path(c.HLS) / v).mkdir(exist_ok=True)
        self.db.execute("UPDATE videos SET levels=?, audio=? WHERE id=?", (
            json.dumps([{"q": 720, "w": 1280, "h": 720, "bw": 1, "avg": 1}]), json.dumps([{"n": 0, "name": "a", "lang": "uz", "default": True, "hidden": False}]), v))
        sub = self.subtitle(v)["subs"][0]
        before = tuple(self.row(v))
        for wrong in (dict(audio=[]), dict(outro=[5, 1]), dict(qualities=[123])):
            good = dict(title="Boshqa", subs=[dict(sub, name="Boshqa")], intro=[1, 20], audio=[{"n": 0, "name": "b"}], qualities=[480])
            self.api("PATCH", "videos/" + v, 400, **dict(good, **wrong))
            self.assertEqual(tuple(self.row(v)), before, wrong)
        self.api("PATCH", "videos/" + v, title="Boshqa", subs=[dict(sub, name="Boshqa")], intro=[1, 20])
        self.assertEqual((self.row(v)["title"], json.loads(self.row(v)["subs"])[0]["name"], json.loads(self.row(v)["skips"])["intro"]["b"]), ("Boshqa", "Boshqa", 20))


for name in [x for x in dir(Base) if x.startswith("test_")]:          # meros sinovlar regressions.py ning o'zida yuradi
    setattr(Whole, name, None)
del Base

if __name__ == "__main__":
    from recovery12 import Backup, Restored, Routing, Restart
    from state21 import Appearance, Interrupted
    unittest.main()
