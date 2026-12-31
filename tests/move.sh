#!/bin/bash
# Panelni yangi serverga ko'chirish: nodes.py dan keyin, o'sha "panel" va "n2" konteynerlari bilan
set -euo pipefail
PASS=sinov-parol-2026; PANEL=panel2.tasma.test; VIDEO=cdn.tasma.test; bad=0
ok() { echo "✓ $*"; }
no() { echo "✗ $*"; echo "::error::$*"; bad=1; }
P() { docker exec panel bash -c "$1"; }
Y() { docker exec yangi bash -c "$1"; }
db() { docker exec -i "$1" runuser -u tasma -- python3 - "$2" <<'E2'
import sqlite3, sys
c = sqlite3.connect("/var/lib/tasma/tasma.db", timeout=30)
for r in c.execute(sys.argv[1]): print(*r)
c.commit()
E2
}
ip() { docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$1"; }
state() { # state IP : shu manzildagi panelga kirib, holatini oladi
  local jar; jar=$(mktemp)
  curl -sk --resolve "$PANEL:443:$1" -c "$jar" -o /dev/null -H "Origin: https://$PANEL" -d "password=$PASS" "https://$PANEL/login"
  curl -sk --resolve "$PANEL:443:$1" -b "$jar" "https://$PANEL/api/state"
}
brief() { python3 -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps([[[v[k] for k in ("id","title","filename","levels","duration","subs","skips","frame","hls_size")] for v in d["videos"] if v["id"] != "uzunvideo1"], d["series"] and [[s["id"], s["title"], s["episodes"]] for s in d["series"]], d["domains"], {k: x for k, x in d["settings"].items() if k != "update_check"}], sort_keys=True))'; }

docker build -q --build-arg VER=26.04 -t server:26.04 tests
docker run -d --name yangi --hostname yangi --network tasma --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock server:26.04
docker cp ca.crt yangi:/usr/local/share/ca-certificates/tasma.crt; docker cp tests/certbot.sh yangi:/usr/local/bin/certbot
for _ in $(seq 30); do docker exec yangi systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded' && break; sleep 1; done
Y update-ca-certificates >/dev/null
Y "set -o pipefail; curl -fsSL --retry 6 --retry-all-errors https://raw.githubusercontent.com/$GITHUB_REPOSITORY/$GITHUB_SHA/install.sh | TASMA_REF=$GITHUB_SHA bash" > /tmp/yangi.log 2>&1 || { tail -40 /tmp/yangi.log; exit 1; }
Y "apt-get install -yq openssh-client >/dev/null 2>&1"
P "apt-get install -yq openssh-server >/dev/null 2>&1; mkdir -p ~/.ssh; printf 'ssh-ed25519 AAAA oldingi-kalit' > ~/.ssh/authorized_keys; systemctl restart ssh"      # oxirida qator tugamagan
OLD=$(ip panel); NEW=$(ip yangi)

# eski serverda: katta fayl, qo'lda yuklangan subtitr va yarmida qolgan tayyorlash
P "head -c 600M /dev/urandom > /var/lib/tasma/import/katta.mkv; chown tasma:www-data /var/lib/tasma/import/katta.mkv"
vid=$(db panel "select id from videos where version>0 limit 1")
P "install -d -o tasma -g www-data /var/lib/tasma/meta/$vid; printf 'WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nSalom\n' > /var/lib/tasma/meta/$vid/100.vtt; chown -R tasma:www-data /var/lib/tasma/meta/$vid"
db panel "update videos set subs='[{\"n\":100,\"lang\":\"uz\",\"name\":\"Oz\",\"own\":true,\"v\":1}]' where id='$vid'"
docker exec panel bash -ec 'ffmpeg -v error -f lavfi -i testsrc2=s=1920x1080:r=24:d=420 -c:v libx264 -preset ultrafast -g 9999 -f matroska /var/lib/tasma/uploads/uzunvideo1; chown tasma:www-data /var/lib/tasma/uploads/uzunvideo1'
before=$(state "$OLD" | brief)

# bo'sh bo'lmagan serverga va o'ziga ko'chirilmaydi
db yangi "insert into videos(id,title,filename,status,created) values('begona','x','x','error',1)"
if Y "tasma move panel" >/tmp/m0 2>&1; then no "videosi bor server ustiga ko'chirib yubordi"; else grep -q "already has videos" /tmp/m0 && ok "videosi bor server ustiga yozmaydi"; fi
db yangi "delete from videos where id='begona'"

# Uch marta xato parol, keyin parolsiz yo'l: chiqqan qator eski serverda beriladi va Enter bosiladi
Y "rm -f /tmp/in /tmp/out; mkfifo /tmp/in; nohup sh -c 'sleep 900 > /tmp/in' >/dev/null 2>&1 & nohup script -qfc 'tasma move panel' /tmp/out < /tmp/in > /dev/null 2>&1 &"
shown() { Y "tr -d '\r' < /tmp/out" 2>/dev/null; }
for k in 1 2 3; do
  for _ in $(seq 40); do [ "$(shown | grep -o "password:" | wc -l)" -ge $k ] && break; sleep 0.5; done
  Y "echo xato-parol > /tmp/in"
done
for _ in $(seq 60); do shown | grep -q "press Enter" && break; sleep 0.5; done
line=$(shown | grep "^mkdir -p /root/.ssh" || true)
[ -n "$line" ] && ok "parol o'tmasa, parolsiz yo'li ko'rsatildi" || { no "parolsiz yo'l ko'rsatilmadi"; shown; exit 1; }
P "$line"; Y "echo > /tmp/in"
for _ in $(seq 160); do shown | grep -q "The move has started" && break; sleep 0.5; done
shown | grep -q "The move has started" && ok "parolsiz ulandi, ko'chirish boshlandi" || { no "parolsiz ulanmadi"; shown; exit 1; }
sleep 1.5
P "pkill -x rsync" || true                                      # yarmida aloqa uzildi
for _ in $(seq 180); do Y "tasma move" | tee /tmp/m1 | grep -q "The copy is ready" && break; sleep 1; done
grep -q "The copy is ready" /tmp/m1 && ok "nusxa olindi" || { no "nusxa olinmadi: $(cat /tmp/m1)"; Y "tail -30 /var/log/tasma-move.log"; exit 1; }
Y "grep -c 'Connection lost' /var/log/tasma-move.log" | grep -qv '^0' && ok "aloqa uzilsa, o'zi davom etdi" || echo "  (uzishga ulgurilmadi)"
[ "$(state "$OLD" | brief)" = "$before" ] && ok "nusxa olinayotganda eski panel ishlab turdi" || no "eski panel o'zgarib qoldi"

# Uzun video endi navbatga qo'yiladi: o'tish paytida yarmida bo'lsin (oldinroq qo'yilsa, tez serverda o'tishgacha tugab qoladi)
db panel "insert into videos(id,title,filename,size,received,status,created,queued) values('uzunvideo1','Uzun','uzun.mkv',1,1,'queued',1,1)"
# o'tish paytida xato: eski server o'zi qaytadan ishga tushadi
Y "mv /usr/local/bin/tasma /usr/local/bin/tasma.asl; printf '#!/bin/bash\n[ \"\$1\" = test ] && exit 1\nexec /usr/local/bin/tasma.asl \"\$@\"\n' > /usr/local/bin/tasma; chmod +x /usr/local/bin/tasma"
if Y "tasma move finish" > /tmp/m2 2>&1; then no "xato bo'lsa ham o'tib ketdi"; fi
for _ in $(seq 20); do [ "$(state "$OLD" | brief 2>/dev/null)" = "$before" ] && break; sleep 1; done
[ "$(state "$OLD" | brief)" = "$before" ] && grep -q "The old server is working" /tmp/m2 && ok "xatodan keyin eski server avvalgidek ishlayapti" || { no "eski server tiklanmadi"; tail -20 /tmp/m2; }
Y "mv /usr/local/bin/tasma.asl /usr/local/bin/tasma"

for _ in $(seq 200); do [ "$(P 'find /var/lib/tasma/hls/uzunvideo1.part -name "*.ts" 2>/dev/null | wc -l')" -ge 6 ] && break; sleep 1; done
Y "tasma move finish" | tee /tmp/m3 || { no "o'tish xato bilan tugadi"; exit 1; }
grep -q "No difference" /tmp/m3 && ok "$(grep 'No difference' /tmp/m3)" || no "solishtirish ko'rinmadi"
ok "$(grep "The site was down" /tmp/m3)"
[ "$(state "$NEW" | brief)" = "$before" ] && ok "yangi serverda hammasi bor: videolar, seriallar, subtitr, sozlamalar, parol" || { no "yangi serverda farq bor"; state "$NEW" | brief | head -c 1500; echo; head -c 1500 <<<"$before"; }
[ "$(state "$OLD" | brief)" = "$before" ] && ok "DNS o'zgarmasdan ham eski manzil orqali ishlayapti" || no "eski server uzatmayapti"
sum() { docker exec "$1" bash -c "cd /var/lib/tasma && find hls uploads meta import -type f ! -path '*uzunvideo1*' ! -path '*selftest*' -print0 | sort -z | xargs -0 sha256sum | sha256sum"; }
[ "$(sum panel)" = "$(sum yangi)" ] && ok "fayllar bitma-bit bir xil ($(Y 'du -sh /var/lib/tasma | cut -f1'))" || no "fayllar farq qiladi"
db yangi "delete from login_fails"; curl -sk --resolve "$PANEL:443:$OLD" -o /dev/null -H "Origin: https://$PANEL" -d password=xato "https://$PANEL/login"
got=$(db yangi "select ip from login_fails"); [ -n "$got" ] && [ "$got" != "$OLD" ] && ok "eski server orqali kelganda ham tomoshabinning o'z manzili ko'rinadi ($got)" || no "manzil yo'qoldi: $got"
for _ in $(seq 60); do Y "journalctl -u tasma-worker --no-pager | grep 'Resuming'" && break; sleep 1; done >/tmp/m4
[ -s /tmp/m4 ] && ok "yarmida qolgan tayyorlash yangi serverda davom etdi" || no "tayyorlash davom etmadi"
seen() { db yangi "select cast(strftime('%s','now') - max(seen) as int) from nodes"; }
for _ in $(seq 40); do [ "$(seen)" -lt 12 ] && break; sleep 1; done; [ "$(seen)" -lt 12 ] && ok "node o'zi ulanib turibdi" || no "node aloqasi yo'q: $(seen)"
Y "tasma move" | tee /tmp/m5; grep -q "still points to $OLD" /tmp/m5 && ok "DNS hali eskiligini aytadi" || no "DNS holati noto'g'ri"

# DNS o'zgardi, eski server o'chdi
names="$PANEL $VIDEO video.tasma.test"
for b in yangi n1 n2; do docker exec "$b" bash -c "echo '$NEW $names' >> /etc/hosts"; done
Y "tasma move" | grep -q "Everything is on this server" && ok "DNS o'zgarganini ko'rdi" || no "DNS o'zgargani ko'rinmadi"
Y "tasma move clean"; P "grep -c tasma-move ~/.ssh/authorized_keys || true" | grep -q '^0' && ok "vaqtinchalik kalit olib tashlandi" || no "kalit qoldi"
docker stop -t 5 panel >/dev/null; sleep 15
for _ in $(seq 30); do [ "$(seen)" -lt 12 ] && break; sleep 1; done
[ "$(state "$NEW" | brief)" = "$before" ] && [ "$(seen)" -lt 12 ] && ok "eski server o'chirilgandan keyin ham hammasi ishlayapti" || no "eski serversiz ishlamadi: node $(seen)"
Y "tasma test" >/dev/null && ok "yangi serverda tekshiruv o'tdi" || no "tasma test"

# panel serveri butunlay yo'qoldi: baza node'dagi kunlik zaxiradan yangi serverda tiklanadi
node=""; for x in n1 n2; do if docker exec $x test -s /var/lib/tasma/backup/panel.tar.gz; then node=$x; fi; done
Y "cd /opt/tasma && runuser -u tasma -g www-data -- touch /var/lib/tasma/backup/now"
want() { Y "python3 -c 'import json;print(json.load(open(\"/var/lib/tasma/backup/panel.json\"))[\"id\"])'"; }
was=$(want); for _ in $(seq 30); do Y "test -e /var/lib/tasma/backup/now" || break; sleep 1; done
for n in n1 n2; do for _ in $(seq 20); do if docker exec $n grep -qs "$(want)" /var/lib/tasma/backup/panel.json; then node=$n; break 2; fi; sleep 1; done; done
[ -n "$node" ] && [ "$(docker exec $node ls /var/lib/tasma/backup | tr '\n' ' ')" = "panel.json panel.tar.gz " ] && ok "zaxira node'da, bitta nusxa ($node, $was -> $(want))" || no "zaxira node'ga bormadi"
docker run -d --name tiklash --hostname tiklash --network tasma --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock server:26.04 >/dev/null
for _ in $(seq 30); do docker exec tiklash systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded' && break; sleep 1; done
T() { docker exec tiklash bash -c "$1"; }
T "set -o pipefail; curl -fsSL --retry 6 --retry-all-errors https://raw.githubusercontent.com/$GITHUB_REPOSITORY/$GITHUB_SHA/install.sh | TASMA_REF=$GITHUB_SHA bash" > /tmp/tiklash.log 2>&1 || { tail -40 /tmp/tiklash.log; exit 1; }
docker exec $node bash -c "apt-get install -yq openssh-server >/dev/null 2>&1; mkdir -p ~/.ssh; systemctl restart ssh"
T "apt-get install -yq openssh-client >/dev/null 2>&1; mkdir -p ~/.ssh; ssh-keygen -q -t ed25519 -N '' -f ~/.ssh/id_ed25519; cat ~/.ssh/id_ed25519.pub" | docker exec -i $node bash -c 'umask 077; cat >> ~/.ssh/authorized_keys'
T "tasma restore $node" | tee /tmp/m6 || true
list="select id, title from videos order by id"
[ -n "$(db tiklash "$list")" ] && [ "$(db tiklash "$list")" = "$(db yangi "$list")" ] && ok "baza zaxiradan tiklandi" || { no "tiklanmadi"; cat /tmp/m6; }
if T "tasma restore $node" >/tmp/m7 2>&1; then no "to'la panel ustiga tikladi"; else grep -q "already has videos" /tmp/m7 && ok "videosi bor panel ustiga tiklamaydi"; fi
T "tasma test" >/dev/null && ok "tiklangan panel ishlayapti" || no "tiklangan panel ishlamadi"
exit $bad
