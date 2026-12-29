#!/usr/bin/env bash
# Panelni eski serverdan shu serverga ko'chirish. "tasma move" buyrug'i shu faylni ishga tushiradi, YANGI serverda.
#
#   tasma move ESKI_IP     hamma fayllarni ko'chirib oladi; eski server bu paytda odatdagidek ishlayveradi
#   tasma move             borishi va keyingi qadam
#   tasma move finish      oxirgi o'zgarishlarni oladi va ishni shu serverga o'tkazadi
#   tasma restore NODE_IP  panel serveri yo'qolgan bo'lsa: bazaning node'dagi zaxirasidan tiklaydi (yangi, bo'sh panelda)
#   tasma move clean       DNS o'zgargach: vaqtinchalik kalit va sozlamalarni olib tashlaydi
#
# Eski serverdagi ma'lumotga tegilmaydi. O'tish paytida xato chiqsa, eski server o'z holicha qayta ishga tushadi.
set -Eeuo pipefail
APP=/opt/tasma; ENVF=/etc/tasma/env; DATA=/var/lib/tasma
NOTE=/etc/tasma/move.env; KEY=/etc/tasma/move_key; HOSTS=/etc/tasma/move_hosts; LOG=/var/log/tasma-move.log
REALIP=/etc/nginx/conf.d/tasma-move.conf; SITE=/etc/nginx/sites-available/tasma
SERVICES=(tasma-web tasma-worker tasma-stats); WATCH=(tasma-domain.path tasma-update.path)

die() { echo; echo "$*"; exit 1; }
say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
note() { sed -i "/^$1=/d" "$NOTE"; echo "$1=$2" >> "$NOTE"; printf -v "$1" %s "$2"; }

WHOM="ESKI serverning"; WHERE="Eski serverga"      # restore'da: node
OLD=""; PORT=22; STATE=""; ME=""; DOMAINS=""
if [ -f "$NOTE" ]; then . "$NOTE"; fi
SSH=(ssh -i "$KEY" -o IdentitiesOnly=no -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$HOSTS" -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=4)
for x in /root/.ssh/id_ed25519 /root/.ssh/id_ecdsa /root/.ssh/id_rsa; do if [ -f "$x" ]; then SSH+=(-i "$x"); fi; done      # serverda tayyor kalit bo'lsa, parol so'ralmaydi
old() { "${SSH[@]}" -p "$PORT" -o BatchMode=yes "root@$OLD" "$@"; }
my_ip() { ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p'; }
seen_ip() { old 'echo $SSH_CONNECTION' | cut -d' ' -f1; }          # shu server tashqaridan qaysi manzilda ko'rinadi
ip_of() { getent ahostsv4 "$1" | awk 'NR==1{print $1}'; }
COUNT='print(*[c.execute("SELECT COUNT(*) FROM " + t).fetchone()[0] for t in ("videos", "series", "episodes", "domains", "nodes")])'
count() { python3 -c "import sqlite3, sys; c = sqlite3.connect('file:%s?immutable=1' % sys.argv[1], uri=True); $COUNT" "$1"; }   # immutable: baza yonida ortiqcha fayl ochilmasin

pull() { # bir marta o'tish: faqat farqi keladi, uzilgan fayl qolgan joyidan
  rsync -a --delete --partial --no-inc-recursive -e "${SSH[*]} -p $PORT -o BatchMode=yes" \
    --exclude='/tasma.db*' --exclude='/move.db' --exclude='*.tmp' --exclude='*.new' --exclude='/*.request' --exclude='/cache' "$@" "root@$OLD:$DATA/" "$DATA/"
}
patient() { # tarmoq uzilsa, kutib davom etadi
  local rc n=0
  while :; do
    rc=0; pull "$@" || rc=$?
    case $rc in
      0|24) return 0 ;;                                  # 24: ko'chish paytida ba'zi fayllar o'chgan, keyingi o'tishda tenglashadi
      20) [ ! -t 1 ] || return 20; echo; echo "Aloqa uzildi, 20 soniyadan keyin davom etadi"; sleep 20 ;;      # eski serverdagi rsync to'xtatilgan (masalan, u qayta yonyapti). Terminalda bo'lsa, Ctrl+C bosilgan
      10|12|30|35|255) n=$((n + 1)); [ $n -lt 2000 ] || return 1; echo; echo "Aloqa uzildi, 20 soniyadan keyin davom etadi"; sleep 20 ;;
      *) return $rc ;;
    esac
  done
}

by_hand() { # parol o'tmasa: kalitni eski serverga odamning o'zi qo'yadi
  local n
  { true < /dev/tty; } 2>/dev/null || die "$WHERE kirib bo'lmadi. IP va parolni tekshiring."
  echo; echo "Parol qabul qilinmadi. Bunda parolsiz ham davom etsa bo'ladi:"
  echo "1. $WHERE ($OLD) root bo'lib kiring."
  echo "2. Shu qatorni to'liq nusxalab, o'sha yerda bering:"
  echo; echo "mkdir -p /root/.ssh; printf '\\n%s\\n' '$(cat "$KEY.pub")' >> /root/.ssh/authorized_keys; chmod 700 /root/.ssh; chmod 600 /root/.ssh/authorized_keys"; echo
  while :; do
    read -rp "3. Keyin shu yerga qaytib, Enter bosing (to'xtatish: Ctrl+C) " n < /dev/tty || exit 1
    echo "Ulanyapti…"
    # Ketma-ket xato paroldan keyin SSH kirishni bir necha daqiqagacha yopib turadi: darrov taslim bo'linmaydi
    for n in $(seq 12); do if old true 2>/dev/null; then echo "Ulandi."; return 0; fi; sleep 5; done
    echo; echo "Hali kirib bo'lmadi: $(old true 2>&1 | tail -1)"
    echo "Qator u yerda root bo'lib va to'liq berilganini tekshiring. Xato parollardan keyin kirish 10 daqiqagacha yopiq turishi mumkin."
  done
}

connect() { # connect IP[:PORT] : parolni ssh'ning o'zi so'raydi, keyin vaqtinchalik kalit bilan ishlanadi
  local to="${1#root@}"
  [[ "$to" != *@* ]] || die "$WHERE root bo'lib kiriladi, faqat IP yoziladi."
  PORT=22; if [[ "$to" =~ ^(.+):([0-9]+)$ ]]; then to="${BASH_REMATCH[1]}"; PORT="${BASH_REMATCH[2]}"; fi
  [[ "$to" =~ ^[A-Za-z0-9.-]+$ ]] || die "IP noto'g'ri yozilgan. Namuna: 203.0.113.5"
  OLD="$to"
  [ -s "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -C "tasma-move" -f "$KEY"
  if ! old true 2>/dev/null; then
    echo "$WHOM ($OLD) root paroli so'raladi: terminaldan kiradigan parol, panelniki emas."
    echo "Yozayotganda ekranda hech narsa ko'rinmaydi, bu normal. Parol saqlanmaydi."
    # Boshidagi bo'sh qator: fayl oxirida qator tugamagan bo'lsa, kalit oldingisiga yopishib qolmasin
    if ! "${SSH[@]}" -p "$PORT" "root@$OLD" 'umask 077; mkdir -p ~/.ssh; { echo; cat; } >> ~/.ssh/authorized_keys' < "$KEY.pub"; then by_hand; fi
    old true || die "Kalit qabul qilinmadi. U serverda root uchun SSH kalit bilan kirish yopilgan bo'lishi mumkin."
  fi
}

start() {
  [ "$(. "$ENVF"; echo "${TASMA_ROLE:-main}")" = main ] || die "Bu node server. Buyruq yangi panel serverida beriladi."
  if [ "$STATE" = done ]; then die "Ko'chirish allaqachon tugagan. Holati: tasma move"; fi
  if [ -z "$STATE" ] && [ -f "$DATA/tasma.db" ] && [ "$(runuser -u tasma -- python3 -c "import sqlite3; print(sqlite3.connect('$DATA/tasma.db').execute('SELECT COUNT(*) FROM videos').fetchone()[0])")" != 0 ]; then
    die "Bu serverda videolar bor. Ko'chirish ularni o'chirib yuborardi, shuning uchun to'xtadim. Buyruqni yangi, bo'sh serverda bering."
  fi
  connect "$1"
  [ "$(ip_of "$OLD")" != "$(my_ip)" ] || die "Bu shu serverning o'z manzili. Eski serverning IP manzilini yozing."
  local mine theirs need have
  theirs=$(old "cat $APP/VERSION 2>/dev/null; test -f $DATA/tasma.db && ! grep -qs '^TASMA_ROLE=node' $ENVF && echo ok") || die "Eski serverda Tasma paneli topilmadi."
  [[ "$theirs" == *ok ]] || die "Eski serverda Tasma paneli topilmadi."
  theirs=$(head -1 <<<"$theirs"); mine=$(cat "$APP/VERSION")
  [ "$(printf '%s\n%s\n' "$theirs" "$mine" | sort -V | tail -1)" = "$mine" ] || die "Eski serverdagi versiya ($theirs) bu yerdagidan ($mine) yangi. Avval shu yerda: tasma update"
  command -v rsync >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -yq rsync >/dev/null
  old 'command -v rsync >/dev/null || { apt-get update -q; DEBIAN_FRONTEND=noninteractive apt-get install -yq rsync; } >/dev/null 2>&1' || die "Eski serverga rsync o'rnatilmadi. U yerda: apt-get install rsync"
  need=$(old "du -sm --exclude=cache $DATA" | cut -f1); have=$(( $(df -Pm "$DATA" | awk 'NR==2{print $4}') + $(du -sm "$DATA" | cut -f1) ))
  [ "$have" -gt $((need + 1024)) ] || die "Bu serverda joy yetmaydi: kerak $((need / 1024 + 1)) GB, bor $((have / 1024)) GB."
  ( umask 077; touch "$NOTE" ); note OLD "$OLD"; note PORT "$PORT"; note STATE copying
  systemctl stop tasma-worker                             # bo'sh baza bilan ishlab, ko'chib kelayotgan yarim ishlarni tozalab yubormasin
  systemctl reset-failed tasma-move 2>/dev/null || true
  systemctl is-active -q tasma-move || { : > "$LOG"; systemd-run -q --unit=tasma-move --collect bash "$APP/move.sh" copy; }
  echo; echo "Ko'chirish boshlandi: taxminan $((need / 1024 + 1)) GB. Terminalni yopsangiz ham davom etadi, eski sayt ishlayveradi."
  echo "Borishini ko'rish: tasma move"
}

copy() { # orqa fonda
  exec >>"$LOG" 2>&1
  patient --info=progress2 && patient --info=progress2 || { note STATE failed; echo "Xato: nusxa olinmadi"; exit 1; }
  note STATE copied; echo; echo "Nusxa tayyor"
}

merge_env() { # maxfiy kalitlar, domenlar va email eski serverdagidek bo'ladi: havolalar, node'lar va kirish ishlayveradi
  local x
  while IFS= read -r x; do
    case "$x" in
      TASMA_DATA=*|TASMA_REF=*|TASMA_ROLE=*|GUNICORN_CMD_ARGS=*|"#"*|"") ;;
      *=*) sed -i "/^${x%%=*}=/d" "$ENVF"; echo "$x" >> "$ENVF" ;;
    esac
  done < "$1"
  chmod 600 "$ENVF"
}

relay() { # eski server uchun nginx sozlamasi: kelgan hamma so'rov shu serverga uzatiladi
  local ip="$1" d
  pass() { cat <<CONF
    client_max_body_size 40m;
    location / {
        proxy_pass $1://$ip;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_ssl_server_name on;
        proxy_ssl_name \$host;
        proxy_request_buffering off;
        proxy_read_timeout 180s;
    }
}
CONF
  }
  echo "# tasma move: panel $ip serveriga ko'chgan, DNS yangilanguncha so'rovlar shu yerdan uzatiladi"
  printf 'server {\n    listen 80 default_server;\n'; pass http
  for d in $DOMAINS; do
    printf 'server {\n    listen 443 ssl;\n    server_name %s;\n    ssl_certificate /etc/letsencrypt/live/%s/fullchain.pem;\n    ssl_certificate_key /etc/letsencrypt/live/%s/privkey.pem;\n' "$d" "$d" "$d"; pass https
  done
}

finish() {
  [ "$STATE" = copied ] || { [ "$STATE" = done ] && die "Allaqachon o'tilgan. Holati: tasma move"; die "Avval nusxa tugasin. Borishi: tasma move"; }
  old true || die "Eski server bilan aloqa yo'q."
  local began a b miss
  say "1/4 Shu orada o'zgargan fayllar olinyapti (sayt ishlab turibdi)"
  patient --info=progress2 || die "Fayllar olinmadi. Hech narsa o'zgarmadi, qayta urinib ko'ring."

  say "2/4 Eski panel to'xtatildi, oxirgi nusxa olinyapti"
  began=$(date +%s)
  undo() {
    trap - ERR INT TERM; echo; echo "Xato chiqdi. Eski server avvalgi holicha qayta ishga tushirilyapti."
    systemctl stop "${SERVICES[@]}" 2>/dev/null || true
    old "systemctl start ${SERVICES[*]} ${WATCH[*]}" && echo "Eski server ishlayapti, hech narsa yo'qolmadi. Sababini bilish uchun: tail -40 $LOG" || echo "DIQQAT: eski serverda shu buyruqni bering: systemctl start ${SERVICES[*]} ${WATCH[*]}"
    exit 1
  }
  trap undo ERR INT TERM
  old "systemctl stop ${WATCH[*]} ${SERVICES[*]}"
  b=$(old "cd $APP && runuser -u tasma -g www-data -- env PYTHONDONTWRITEBYTECODE=1 TASMA_DATA=$DATA python3 -" <<P
import sqlite3, common
c, d = common.db(), sqlite3.connect(common.DATA + "/move.db")
c.backup(d); d.close()
$COUNT
P
)
  systemctl stop "${SERVICES[@]}"
  patient
  rsync -a -e "${SSH[*]} -p $PORT -o BatchMode=yes" "root@$OLD:$DATA/move.db" "$DATA/move.db"
  rsync -a -e "${SSH[*]} -p $PORT -o BatchMode=yes" "root@$OLD:$ENVF" /etc/tasma/env.move
  if old test -d /etc/letsencrypt; then rsync -a -e "${SSH[*]} -p $PORT -o BatchMode=yes" "root@$OLD:/etc/letsencrypt/" /etc/letsencrypt/; fi

  say "3/4 Tekshirilyapti"
  [ "$(python3 -c 'import sqlite3,sys; print(sqlite3.connect("file:%s?immutable=1" % sys.argv[1], uri=True).execute("PRAGMA integrity_check").fetchone()[0])' "$DATA/move.db")" = ok ]
  a=$(count "$DATA/move.db"); [ "$a" = "$b" ] || { echo "Baza farq qiladi: $a / $b"; false; }
  # Quruq o'tish: hajmi yoki vaqti farq qiladigan bitta ham fayl qolmagan bo'lishi kerak
  miss=$(pull -n --itemize-changes | grep -vE '^[.c]d|^$' | head -5 || true)
  [ -z "$miss" ] || { echo "Farq bor: $miss"; false; }
  read -r a b _ <<<"$a"; echo "Videolar: $a, seriallar: $b, fayllar: $(find "$DATA/hls" -type f | wc -l). Farq yo'q."

  say "4/4 Yangi server ishga tushyapti"
  rm -f "$DATA"/tasma.db "$DATA"/tasma.db-wal "$DATA"/tasma.db-shm; mv "$DATA/move.db" "$DATA/tasma.db"
  chown -R tasma:www-data "$DATA"
  merge_env /etc/tasma/env.move; rm -f /etc/tasma/env.move
  printf '# tasma move: eski server uzatgan so‘rovlarda tomoshabinning o‘z manzili olinadi\nset_real_ip_from %s;\nreal_ip_header X-Forwarded-For;\n' "$(ip_of "$OLD")" > "$REALIP"
  systemctl start "${SERVICES[@]}" "${WATCH[@]}"
  tasma nginx
  for _ in $(seq 30); do if curl -fsS -o /dev/null http://127.0.0.1:8099/ 2>/dev/null; then break; fi; sleep 1; done
  tasma test

  local me; me=$(seen_ip)
  DOMAINS=$(. "$ENVF"; for d in ${TASMA_DOMAIN:-} ${TASMA_VIDEO_DOMAIN:-} ${TASMA_OLD_DOMAINS//,/ }; do if [ -s "/etc/letsencrypt/live/$d/fullchain.pem" ]; then echo "$d"; fi; done | sort -u | tr '\n' ' ')
  trap - ERR INT TERM
  note STATE done; note ME "$me"; note DOMAINS "'$DOMAINS'"; DOMAINS=${DOMAINS//\'/}
  if relay "$me" | old "cat > $SITE.relay && cp -p $SITE $SITE.move && mv $SITE.relay $SITE && { nginx -t 2>/dev/null || { mv $SITE.move $SITE; exit 1; }; } && systemctl reload nginx && systemctl disable -q ${SERVICES[*]} ${WATCH[*]}; rm -f $DATA/move.db"; then
    echo; echo "O'tdi. Sayt $(( $(date +%s) - began )) soniya to'xtab turdi. Eski server hamma so'rovni shu yerga uzatib turibdi."
  else
    echo; echo "O'tdi, lekin eski server so'rovlarni uzata olmayapti: DNS'ni hoziroq o'zgartiring."
  fi
  status
}

status() {
  case "$STATE" in
    "") echo "Panelni boshqa serverdan shu yerga ko'chirish: tasma move ESKI_IP" ;;
    copying)
      if systemctl is-active -q tasma-move; then echo "Ko'chyapti ($OLD): $(tail -c 300 "$LOG" | tr '\r' '\n' | awk '$2 ~ /%$/ {x = $2 " tayyor, tezligi " $3 ", qoldi " $4} END {print x ? x : "fayllar ro‘yxati tuzilyapti"}')"; echo "Eski sayt ishlayapti. Yana ko'rish: tasma move"
      else echo "Ko'chirish to'xtab qolgan (masalan server o'chib yongan). Davom ettirish: tasma move $OLD$([ "$PORT" = 22 ] || echo ":$PORT")"; fi ;;
    failed) echo "Nusxa olinmadi: $(tail -3 "$LOG")"; echo "Qayta urinish: tasma move $OLD$([ "$PORT" = 22 ] || echo ":$PORT")" ;;
    copied) echo "Nusxa tayyor, eski server hali ishlayapti."; echo "O'tish (sayt bir daqiqagacha to'xtaydi): tasma move finish" ;;
    done)
      local d ip me left=""; me="$ME"
      for d in $DOMAINS; do
        ip=$(ip_of "$d" || true); if [ "$ip" = "$me" ]; then echo "  ✓ $d shu serverga qarab turibdi"; else echo "  ✗ $d hali $([ -n "$ip" ] && echo "$ip ga qarab turibdi" || echo "hech qayerga qarab turmayapti")"; left=1; fi
      done
      if [ -n "$left" ]; then echo "Domenlar sotib olingan joyda A yozuvini $me ga o'zgartiring. Ungacha eski serverni o'chirmang."
      else echo "Hammasi shu serverda. Bir kundan keyin: tasma move clean. Shundan so'ng eski serverni o'chirsangiz bo'ladi."; fi ;;
  esac
}

clean() {
  [ "$STATE" = done ] || die "Ko'chirish hali tugamagan. Holati: tasma move"
  old "sed -i '/ tasma-move\$/d' ~/.ssh/authorized_keys" 2>/dev/null || echo "Eski serverga ulanib bo'lmadi (o'chirilgan bo'lsa, bu normal)."
  rm -f "$KEY" "$KEY.pub" "$HOSTS" "$REALIP" "$NOTE"; systemctl reload nginx
  echo "Vaqtinchalik kalit va sozlamalar olib tashlandi."
}

restore() {
  [ "$(. "$ENVF"; echo "${TASMA_ROLE:-main}")" = main ] || die "Bu node server. Buyruq yangi panel serverida beriladi."
  [ -z "$STATE" ] || [ "$STATE" = done ] || die "Avval ko'chirishni tugating: tasma move"
  local file="$1" got="" rc=0
  if [ ! -f "$file" ]; then
    WHOM="Node serverning"; WHERE="Node serverga"
    connect "$file"
    got=$(mktemp); file="$got"
    old "cat $DATA/backup/panel.tar.gz" > "$got" || { rm -f "$got"; die "Bu serverda panel zaxirasi topilmadi. Boshqa node bo'lsa, o'shaning IP manzilini yozing."; }
    old "sed -i '/ tasma-move\$/d' ~/.ssh/authorized_keys" || true
    if [ -z "$STATE" ]; then rm -f "$KEY" "$KEY.pub" "$HOSTS"; fi
  fi
  systemctl stop "${SERVICES[@]}"
  install -o tasma -g www-data -m 600 "$file" "$DATA/restore.tar.gz"; [ -z "$got" ] || rm -f "$got"
  ( cd "$APP" && runuser -u tasma -g www-data -- env PYTHONDONTWRITEBYTECODE=1 TASMA_DATA="$DATA" python3 vault.py restore "$DATA/restore.tar.gz" ) || rc=1
  rm -f "$DATA/restore.tar.gz"
  systemctl start "${SERVICES[@]}"
  [ $rc = 0 ] || exit 1
  echo; echo "Panel paroli ham zaxiradagidek. Endi panel va video domenlarining A yozuvini shu serverga o'zgartirib, ularni ulang:"
  echo "  sudo tasma domain PANEL_DOMENI"; echo "  sudo tasma video-domain VIDEO_DOMENI"; echo "Shundan keyin node'lar o'zi ulanadi."
}

case "${1:-}" in
  "") status ;;
  restore) [ -n "${2:-}" ] || die "Namuna: tasma restore NODE_IP"; restore "$2" ;;
  copy) copy ;;
  finish) finish 2>&1 | tee -a "$LOG"; exit "${PIPESTATUS[0]}" ;;
  clean) clean ;;
  *) start "$1" ;;
esac
