#!/bin/bash
# Efir bo'limi ixtiyoriy (1.31.0): efir bor, lekin hech ishlatilmagan versiyadan (1.30.1) yangilanganda bo'lim o'chadi, MediaMTX, portlar va xizmat
# olib tashlanadi; keyingi yangilanish uni qaytarmaydi; "tasma live on" bilan yoqilib, kanal qo'shilgach, yangilanish uni o'chirmaydi.
set -euo pipefail
new=/root/yangi
fw() { command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q '^Status: active'; }
off() {
  [ "$(cat /opt/tasma/VERSION)" = "$(cat $new/app/VERSION)" ] || { echo "versiya almashmadi: $(cat /opt/tasma/VERSION)"; exit 1; }
  [ ! -e /opt/tasma-mtx ] || { echo "ishlatilmagan serverda MediaMTX qoldi"; ls -la /opt/tasma-mtx; exit 1; }
  [ ! -e /opt/tasma-livekit ] && [ ! -e /opt/tasma/static/livekit-client.umd.js ] || { echo "ishlatilmagan serverda LiveKit qoldi"; exit 1; }
  ! systemctl is-enabled --quiet tasma-live || { echo "efir xizmati yoqiq qoldi"; exit 1; }
  ! systemctl is-active --quiet tasma-live || { echo "efir xizmati ishlab turibdi"; exit 1; }
  [ ! -e /var/lib/tasma/live ] || { echo "efir papkasi qoldi"; ls -la /var/lib/tasma/live; exit 1; }
  if ss -Hlntu | grep -E ":(1935|8890|8189|8554|8889|9997) "; then echo "efir portlari ochiq"; exit 1; fi
  if fw && ufw status | grep -E "^(1935|8890|8189|7881|7882)"; then echo "ufw'da efir portlari qoldi"; exit 1; fi
  [ "$(tasma live)" = off ]
  tasma test
}
db() { (cd /opt/tasma && set -a && . /etc/tasma/env && set +a && runuser -u tasma -g www-data --preserve-environment -- python3 -c "$1"); }

echo "== 1. Ishlatilmagan server yangilandi: bo'lim o'chdi, qo'shimcha narsalar tozalandi"
if fw; then echo "ufw yoqiq: $(ufw status | grep -cE '^(1935|8890|8189)') ta efir qoidasi bor edi"; fi
off
[ "$(db 'import common as c; print(c.get_settings(c.db())["live_on"])')" = False ]
[ -d /var/lib/tasma/hls ] && [ -f /var/lib/tasma/tasma.db ] || { echo "videolar papkasi yoki baza yo'qoldi"; exit 1; }

echo "== 2. Yana yangilansa ham o'chiq qoladi, hech narsa qayta o'rnatilmaydi"
tasma update $new
off

echo "== 3. Yoqildi va kanal qo'shildi: portlar ochiladi"
tasma live on
[ -x /opt/tasma-mtx/mediamtx ] && systemctl is-active --quiet tasma-live
[ -x /opt/tasma-livekit/livekit-server ] && [ -s /opt/tasma/static/livekit-client.umd.js ] || { echo "yoqilganda LiveKit o'rnatilmadi"; exit 1; }
! pgrep -x livekit-server || { echo "mehmonli vebinar yo'q, LiveKit esa ishlab turibdi"; exit 1; }
db '
import json, time, common as c, ingest
con = c.db()
con.execute("INSERT INTO channels(id,title,sources,key,created) VALUES(?,?,?,?,?)", ("eskikanal1", "OBS", json.dumps([{"url": "push"}]), ingest.new_key(), time.time()))
con.commit()'
for _ in $(seq 40); do ss -Hlnt | grep -q ":1935 " && break; sleep 1; done
ss -Hlntu | grep -E ":(1935|8890|8189) " || { echo "qabul qilish portlari ochilmadi"; journalctl -u tasma-live --no-pager | tail -40; exit 1; }
if fw; then ufw status | grep -E "^1935" >/dev/null && ufw status | grep -E "^7882" >/dev/null || { echo "ufw'da 1935 yoki 7882 ochilmadi"; exit 1; }; fi
if tasma live off; then echo "kanali bor serverda bo'lim o'chirildi"; exit 1; fi

echo "== 4. Kanali bor server yangilansa, bo'lim joyida qoladi; mehmonlarsiz versiyadagi (1.31.0) server LiveKit'ni shu yangilanishda oladi"
rm -rf /opt/tasma-livekit /opt/tasma/static/livekit-client.umd.js
tasma update $new
[ -x /opt/tasma-mtx/mediamtx ] && systemctl is-enabled --quiet tasma-live && [ "$(tasma live)" = on ]
[ -x /opt/tasma-livekit/livekit-server ] && [ -s /opt/tasma/static/livekit-client.umd.js ] || { echo "yangilangach LiveKit yo'qoldi"; exit 1; }
for _ in $(seq 40); do ss -Hlnt | grep -q ":1935 " && break; sleep 1; done
ss -Hlntu | grep -E ":1935 " || { echo "yangilangach qabul qilish porti ochilmadi"; exit 1; }
tasma test
echo "1.30.1 dan yangilash: hammasi joyida"
