#!/bin/bash
# Efirsiz eski versiyadan (1.26.0) `tasma update` bilan yangilangach: versiya almashgan, MediaMTX o'rnatilgan, qabul qiladigan kanal yoqilsa portlar ochiladi.
set -euo pipefail
[ "$(cat /opt/tasma/VERSION)" = "$(cat /root/yangi/app/VERSION)" ] || { echo "versiya almashmadi: $(cat /opt/tasma/VERSION)"; exit 1; }
[ -x /opt/tasma-mtx/mediamtx ] || { echo "yangilashda MediaMTX o'rnatilmadi"; exit 1; }
cd /opt/tasma
set -a; . /etc/tasma/env; set +a
runuser -u tasma -g www-data --preserve-environment -- python3 - <<'P'
import json, time
import common as c, ingest
con = c.db()
con.execute("INSERT INTO channels(id,title,sources,key,created) VALUES(?,?,?,?,?)", ("eskikanal1", "OBS", json.dumps([{"url": "push"}]), ingest.new_key(), time.time()))
con.commit()
P
for _ in $(seq 40); do ss -Hlnt | grep -q ":1935 " && break; sleep 1; done
ss -Hlntu | grep -E ":(1935|8890|8189) " || { echo "qabul qilish portlari ochilmadi"; journalctl -u tasma-live --no-pager | tail -40; exit 1; }
tasma test
echo "1.26.0 dan yangilash: hammasi joyida"
