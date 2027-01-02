"""Konteyner ichida: P2P yoqiladi, soxta tayyor video qo'shiladi, manzil chiqariladi."""
import json, os, sys, time
sys.path.insert(0, "/opt/tasma")
import common as c, p2p
con = c.db()
con.execute("INSERT OR REPLACE INTO videos(id,title,filename,size,status,version,levels,audio,created) VALUES('yuksinovi1','Yuk','a.mp4',1,'ready',1,?, '[]',?)", (json.dumps([{"q": 720, "w": 1280, "h": 720, "avg": 3000000}]), time.time()))
c.set_setting(con, "p2p", {"on": True})
row = con.execute("SELECT * FROM videos WHERE id='yuksinovi1'").fetchone()
os.makedirs(p2p.SUMS, exist_ok=True)
open(p2p.sums_path(row), "w").write('{"v720": "AAAA"}')
room = "yuksinovi1." + p2p.mark(row)
t = c.page_token("p", room, 24)
print("/play/peers/%s?t=%s" % (room, t))
