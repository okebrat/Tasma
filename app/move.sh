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
SERVICES=(tasma-web tasma-worker tasma-stats);      # tasma-live alohida: eski serverda hali bo'lmasligi mumkin
WATCH=(tasma-domain.path tasma-update.path)

die() { echo; echo "$*"; exit 1; }
say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
note() { sed -i "/^$1=/d" "$NOTE"; echo "$1=$2" >> "$NOTE"; printf -v "$1" %s "$2"; }

WHOM="the OLD server"; WHERE="on the old server"      # restore'da: node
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
    --exclude='/tasma.db*' --exclude='/move.db' --exclude='*.tmp' --exclude='*.new' --exclude='/*.request' --exclude='/cache' --exclude='/live' "$@" "root@$OLD:$DATA/" "$DATA/"
}
patient() { # tarmoq uzilsa, kutib davom etadi
  local rc n=0
  while :; do
    rc=0; pull "$@" || rc=$?
    case $rc in
      0|24) return 0 ;;                                  # 24: ko'chish paytida ba'zi fayllar o'chgan, keyingi o'tishda tenglashadi
      20) [ ! -t 1 ] || return 20; echo; echo "Connection lost, continuing in 20 seconds"; sleep 20 ;;      # eski serverdagi rsync to'xtatilgan (masalan, u qayta yonyapti). Terminalda bo'lsa, Ctrl+C bosilgan
      10|12|30|35|255) n=$((n + 1)); [ $n -lt 2000 ] || return 1; echo; echo "Connection lost, continuing in 20 seconds"; sleep 20 ;;
      *) return $rc ;;
    esac
  done
}

by_hand() { # parol o'tmasa: kalitni eski serverga odamning o'zi qo'yadi
  local n
  { true < /dev/tty; } 2>/dev/null || die "Could not sign in $WHERE. Check the IP and the password."
  echo; echo "The password was not accepted. You can go on without it:"
  echo "1. Sign in $WHERE ($OLD) as root."
  echo "2. Copy this whole line and run it there:"
  echo; echo "mkdir -p /root/.ssh; printf '\\n%s\\n' '$(cat "$KEY.pub")' >> /root/.ssh/authorized_keys; chmod 700 /root/.ssh; chmod 600 /root/.ssh/authorized_keys"; echo
  while :; do
    read -rp "3. Then come back here and press Enter (to stop: Ctrl+C) " n < /dev/tty || exit 1
    echo "Connecting…"
    # Ketma-ket xato paroldan keyin SSH kirishni bir necha daqiqagacha yopib turadi: darrov taslim bo'linmaydi
    for n in $(seq 12); do if old true 2>/dev/null; then echo "Connected."; return 0; fi; sleep 5; done
    echo; echo "Still cannot sign in: $(old true 2>&1 | tail -1)"
    echo "Check that the line was run there as root and in full. After wrong passwords, sign-in may stay closed for up to 10 minutes."
  done
}

connect() { # connect IP[:PORT] : parolni ssh'ning o'zi so'raydi, keyin vaqtinchalik kalit bilan ishlanadi
  local to="${1#root@}"
  [[ "$to" != *@* ]] || die "You sign in $WHERE as root, so write only the IP."
  PORT=22; if [[ "$to" =~ ^(.+):([0-9]+)$ ]]; then to="${BASH_REMATCH[1]}"; PORT="${BASH_REMATCH[2]}"; fi
  [[ "$to" =~ ^[A-Za-z0-9.-]+$ ]] || die "The IP is written incorrectly. Example: 203.0.113.5"
  OLD="$to"
  [ -s "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -C "tasma-move" -f "$KEY"
  if ! old true 2>/dev/null; then
    echo "You will be asked for the root password of $WHOM ($OLD): the terminal password, not the panel’s."
    echo "Nothing is shown while you type, this is normal. The password is not saved."
    # Boshidagi bo'sh qator: fayl oxirida qator tugamagan bo'lsa, kalit oldingisiga yopishib qolmasin
    if ! "${SSH[@]}" -p "$PORT" "root@$OLD" 'umask 077; mkdir -p ~/.ssh; { echo; cat; } >> ~/.ssh/authorized_keys' < "$KEY.pub"; then by_hand; fi
    old true || die "The key was not accepted. SSH key sign-in for root may be closed on that server."
  fi
}

start() {
  [ "$(. "$ENVF"; echo "${TASMA_ROLE:-main}")" = main ] || die "This is a node. Run the command on the new panel server."
  if [ "$STATE" = done ]; then die "The move is already finished. State: tasma move"; fi
  if [ -z "$STATE" ] && [ -f "$DATA/tasma.db" ] && [ "$(runuser -u tasma -- python3 -c "import sqlite3; print(sqlite3.connect('$DATA/tasma.db').execute('SELECT COUNT(*) FROM videos').fetchone()[0])")" != 0 ]; then
    die "This server already has videos. Moving would delete them, so it was stopped. Run the command on a new, empty server."
  fi
  connect "$1"
  [ "$(ip_of "$OLD")" != "$(my_ip)" ] || die "This is the address of this very server. Write the IP address of the old one."
  local mine theirs need have
  theirs=$(old "cat $APP/VERSION 2>/dev/null; test -f $DATA/tasma.db && ! grep -qs '^TASMA_ROLE=node' $ENVF && echo ok") || die "No Tasma panel was found on the old server."
  [[ "$theirs" == *ok ]] || die "No Tasma panel was found on the old server."
  theirs=$(head -1 <<<"$theirs"); mine=$(cat "$APP/VERSION")
  [ "$(printf '%s\n%s\n' "$theirs" "$mine" | sort -V | tail -1)" = "$mine" ] || die "The version on the old server ($theirs) is newer than here ($mine). First run here: tasma update"
  command -v rsync >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -yq rsync >/dev/null
  old 'command -v rsync >/dev/null || { apt-get update -q; DEBIAN_FRONTEND=noninteractive apt-get install -yq rsync; } >/dev/null 2>&1' || die "rsync was not installed on the old server. Run there: apt-get install rsync"
  need=$(old "du -sm --exclude=cache $DATA" | cut -f1); have=$(( $(df -Pm "$DATA" | awk 'NR==2{print $4}') + $(du -sm "$DATA" | cut -f1) ))
  [ "$have" -gt $((need + 1024)) ] || die "Not enough space on this server: $((need / 1024 + 1)) GB is needed, $((have / 1024)) GB is free."
  ( umask 077; touch "$NOTE" ); note OLD "$OLD"; note PORT "$PORT"; note STATE copying
  systemctl stop tasma-worker                             # bo'sh baza bilan ishlab, ko'chib kelayotgan yarim ishlarni tozalab yubormasin
  systemctl reset-failed tasma-move 2>/dev/null || true
  systemctl is-active -q tasma-move || { : > "$LOG"; systemd-run -q --unit=tasma-move --collect bash "$APP/move.sh" copy; }
  echo; echo "The move has started: about $((need / 1024 + 1)) GB. It continues even if you close the terminal, and the old site keeps working."
  echo "To see the progress: tasma move"
}

copy() { # orqa fonda
  exec >>"$LOG" 2>&1
  patient --info=progress2 && patient --info=progress2 || { note STATE failed; echo "Error: the copy was not made"; exit 1; }
  note STATE copied; echo; echo "The copy is ready"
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
  echo "# tasma move: the panel has moved to $ip, requests are passed on from here until DNS is updated"
  printf 'server {\n    listen 80 default_server;\n'; pass http
  for d in $DOMAINS; do
    printf 'server {\n    listen 443 ssl;\n    server_name %s;\n    ssl_certificate /etc/letsencrypt/live/%s/fullchain.pem;\n    ssl_certificate_key /etc/letsencrypt/live/%s/privkey.pem;\n' "$d" "$d" "$d"; pass https
  done
}

finish() {
  case "$STATE" in
    copied|switched) ;;
    done) die "Already switched. State: tasma move" ;;
    *) die "The copy has to finish first. Progress: tasma move" ;;
  esac
  local began a b miss
  began=$(date +%s)
  # switched: yangi panel ishga tushirilgan, uning bazasida yangi yozuvlar bo'lishi mumkin. Takrorlanganda eski baza qaytadan olinmaydi, faqat qolgan qadamlar bajariladi
  if [ "$STATE" = switched ]; then
    say "The new panel was already started, finishing the remaining steps"
    systemctl start "${SERVICES[@]}" "${WATCH[@]}"; live_here
    tasma nginx
    for _ in $(seq 30); do if curl -fsS -o /dev/null http://127.0.0.1:8099/ 2>/dev/null; then break; fi; sleep 1; done
    tasma test || die "The new panel does not pass the check. The old server is stopped and has not been changed. To see the reason: tail -40 $LOG"
    hand_over "$began"
    return
  fi
  old true || die "No connection with the old server."
  say "1/4 Getting the files changed meanwhile (the site is working)"
  patient --info=progress2 || die "The files were not copied. Nothing has changed, try again."

  say "2/4 The old panel is stopped, making the last copy"
  undo() {
    trap - ERR INT TERM; echo; echo "Something failed. The old server is being started again as it was."
    systemctl stop "${SERVICES[@]}" tasma-live tasma-ai 2>/dev/null || true
    if [ "$STATE" = switched ]; then
      # Ish yana eski serverda, keyingi finish bazani undan qaytadan oladi. Yangi panel shu orada nimadir yozgan bo'lsa, u yo'qolmaydi: alohida faylda qoladi
      local keep; keep="$DATA/tasma.db.yangi-$(date +%s)"
      python3 -c 'import sqlite3, sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect(sys.argv[2]))' "$DATA/tasma.db" "$keep" 2>/dev/null &&
        echo "What the new panel wrote meanwhile is kept in $keep." || true
      note STATE copied
    fi
    old "systemctl start tasma-live 2>/dev/null; if [ -s /opt/tasma-ai/ready.json ]; then systemctl start tasma-ai; fi; systemctl start ${SERVICES[*]} ${WATCH[*]}" && echo "The old server is working, nothing is lost. To see the reason: tail -40 $LOG" || echo "ATTENTION: run this on the old server: systemctl start ${SERVICES[*]} ${WATCH[*]}"
    exit 1
  }
  trap undo ERR INT TERM
  old "systemctl stop tasma-live 2>/dev/null; systemctl stop tasma-ai 2>/dev/null; systemctl stop ${WATCH[*]} ${SERVICES[*]}"
  b=$(old "cd $APP && runuser -u tasma -g www-data -- env PYTHONDONTWRITEBYTECODE=1 TASMA_DATA=$DATA python3 -" <<P
import sqlite3, common
c, d = common.db(), sqlite3.connect(common.DATA + "/move.db")
c.backup(d); d.close()
$COUNT
P
)
  systemctl stop "${SERVICES[@]}" tasma-live tasma-ai
  patient
  rsync -a -e "${SSH[*]} -p $PORT -o BatchMode=yes" "root@$OLD:$DATA/move.db" "$DATA/move.db"
  rsync -a -e "${SSH[*]} -p $PORT -o BatchMode=yes" "root@$OLD:$ENVF" /etc/tasma/env.move
  if old test -d /etc/letsencrypt; then rsync -a -e "${SSH[*]} -p $PORT -o BatchMode=yes" "root@$OLD:/etc/letsencrypt/" /etc/letsencrypt/; fi

  say "3/4 Checking"
  [ "$(python3 -c 'import sqlite3,sys; print(sqlite3.connect("file:%s?immutable=1" % sys.argv[1], uri=True).execute("PRAGMA integrity_check").fetchone()[0])' "$DATA/move.db")" = ok ]
  a=$(count "$DATA/move.db"); [ "$a" = "$b" ] || { echo "The database differs: $a / $b"; false; }
  # Quruq o'tish: hajmi yoki vaqti farq qiladigan bitta ham fayl qolmagan bo'lishi kerak
  miss=$(pull -n --itemize-changes | grep -vE '^[.c]d|^$' | head -5 || true)
  [ -z "$miss" ] || { echo "There is a difference: $miss"; false; }
  read -r a b _ <<<"$a"; echo "Videos: $a, series: $b, files: $(find "$DATA/hls" -type f | wc -l). No difference."

  say "4/4 Starting the new server"
  rm -f "$DATA"/tasma.db "$DATA"/tasma.db-wal "$DATA"/tasma.db-shm; mv "$DATA/move.db" "$DATA/tasma.db"
  chown -R tasma:www-data "$DATA"
  merge_env /etc/tasma/env.move; rm -f /etc/tasma/env.move
  printf '# tasma move: for requests passed on by the old server, the viewer’s own address is used\nset_real_ip_from %s;\nreal_ip_header X-Forwarded-For;\n' "$(ip_of "$OLD")" > "$REALIP"
  note STATE switched
  systemctl start "${SERVICES[@]}" "${WATCH[@]}"; live_here
  tasma nginx
  for _ in $(seq 30); do if curl -fsS -o /dev/null http://127.0.0.1:8099/ 2>/dev/null; then break; fi; sleep 1; done
  tasma test
  trap - ERR INT TERM
  hand_over "$began"
}

hand_over() { # eski server so'rovlarni shu yerga uzatadi va uning xizmatlari qayta yoqilganda ishga tushmaydi. done faqat shundan keyin yoziladi
  local me
  me=$(seen_ip || true); me="${me:-$ME}"
  DOMAINS=$(. "$ENVF"; for d in ${TASMA_DOMAIN:-} ${TASMA_VIDEO_DOMAIN:-} ${TASMA_OLD_DOMAINS//,/ }; do if [ -s "/etc/letsencrypt/live/$d/fullchain.pem" ]; then echo "$d"; fi; done | sort -u | tr '\n' ' ')
  note ME "$me"; note DOMAINS "'$DOMAINS'"; DOMAINS=${DOMAINS//\'/}
  if [ -n "$me" ] && relay "$me" | old "cat > $SITE.relay && cp -p $SITE $SITE.move && mv $SITE.relay $SITE && { nginx -t 2>/dev/null || { mv $SITE.move $SITE; exit 1; }; } && systemctl reload nginx && systemctl disable -q ${SERVICES[*]} ${WATCH[*]} && { systemctl disable -q tasma-ai 2>/dev/null || true; } && rm -f $DATA/move.db"; then
    note STATE done
    echo; echo "Switched. The site was down for $(( $(date +%s) - $1 )) seconds. The old server passes all requests here."
  else
    echo; echo "Switched, but the old server cannot pass requests on: change DNS right now."
  fi
  status
}

status() {
  case "$STATE" in
    "") echo "To move the panel from another server to this one: tasma move OLD_IP" ;;
    copying)
      if systemctl is-active -q tasma-move; then echo "Moving ($OLD): $(tail -c 300 "$LOG" | tr '\r' '\n' | awk '$2 ~ /%$/ {x = $2 " done, speed " $3 ", left " $4} END {print x ? x : "the list of files is being made"}')"; echo "The old site is working. To look again: tasma move"
      else echo "The move has stopped (for example, the server restarted). To continue: tasma move $OLD$([ "$PORT" = 22 ] || echo ":$PORT")"; fi ;;
    failed) echo "The copy was not made: $(tail -3 "$LOG")"; echo "To try again: tasma move $OLD$([ "$PORT" = 22 ] || echo ":$PORT")" ;;
    copied) echo "The copy is ready, the old server is still working."; echo "To switch (the site stops for up to a minute): tasma move finish" ;;
    switched|done)
      if [ "$STATE" = switched ]; then
        echo "The panel works on this server, but the old server has not been told to pass requests here and to stay off after a restart."
        echo "When it can be reached, run: tasma move finish. Until then do not restart the old server, or change DNS first."
      fi
      local d ip me left=""; me="$ME"
      for d in $DOMAINS; do
        ip=$(ip_of "$d" || true); if [ "$ip" = "$me" ]; then echo "  ✓ $d points to this server"; else echo "  ✗ $d still $([ -n "$ip" ] && echo "points to $ip" || echo "points nowhere")"; left=1; fi
      done
      if [ -n "$left" ]; then echo "Change the A records to $me where you bought the domains. Do not switch off the old server until then."
      else echo "Everything is on this server. In a day run: tasma move clean. After that the old server can be switched off."; fi ;;
  esac
}

clean() {
  [ "$STATE" = done ] || die "The move is not finished yet. State: tasma move"
  old "sed -i '/ tasma-move\$/d' ~/.ssh/authorized_keys" 2>/dev/null || echo "Could not connect to the old server (this is normal if it is switched off)."
  rm -f "$KEY" "$KEY.pub" "$HOSTS" "$REALIP" "$NOTE"; systemctl reload nginx
  echo "The temporary key and settings are removed."
}

live_here() { # efir bo'limi ko'chib kelgan bazaga qarab: eski serverda ishlatilgan bo'lsa (yoki yoqilgan bo'lsa), bu yerda ham o'rnatiladi
  local live; live=$(tasma live-decide | tail -1)
  [ "$live" = off ] || live=on                            # faqat aniq "off" bo'lsa o'chiriladi
  tasma live-apply "$live" || echo "Channels from OBS, cameras and phones will not receive until it is downloaded: run sudo tasma live on"
  tasma ai-apply                                          # AI subtitr dasturi ko'chmaydi: bu serverda bo'lmasa, panelda yana o'rnatiladi. Yaratilgan subtitrlar joyida
}

restore() {
  [ "$(. "$ENVF"; echo "${TASMA_ROLE:-main}")" = main ] || die "This is a node. Run the command on the new panel server."
  [ -z "$STATE" ] || [ "$STATE" = done ] || die "Finish the move first: tasma move"
  local file="$1" got="" rc=0
  if [ ! -f "$file" ]; then
    WHOM="the node"; WHERE="on the node"
    connect "$file"
    got=$(mktemp); file="$got"
    old "cat $DATA/backup/panel.tar.gz" > "$got" || { rm -f "$got"; die "No panel backup was found on this server. If there is another node, use its IP address."; }
    old "sed -i '/ tasma-move\$/d' ~/.ssh/authorized_keys" || true
    if [ -z "$STATE" ]; then rm -f "$KEY" "$KEY.pub" "$HOSTS"; fi
  fi
  systemctl stop "${SERVICES[@]}" tasma-live tasma-ai
  install -o tasma -g www-data -m 600 "$file" "$DATA/restore.tar.gz"; [ -z "$got" ] || rm -f "$got"
  ( cd "$APP" && runuser -u tasma -g www-data -- env PYTHONDONTWRITEBYTECODE=1 TASMA_DATA="$DATA" python3 vault.py restore "$DATA/restore.tar.gz" ) || rc=1
  rm -f "$DATA/restore.tar.gz"
  systemctl start "${SERVICES[@]}"; live_here
  [ $rc = 0 ] || exit 1
  echo; echo "The panel password is also as in the backup. Now change the A records of the panel and video domains to this server and connect them:"
  echo "  sudo tasma domain PANEL_DOMAIN"; echo "  sudo tasma video-domain VIDEO_DOMAIN"; echo "After that the nodes connect by themselves."
}

case "${1:-}" in
  "") status ;;
  restore) [ -n "${2:-}" ] || die "Example: tasma restore NODE_IP"; restore "$2" ;;
  copy) copy ;;
  finish) finish 2>&1 | tee -a "$LOG"; exit "${PIPESTATUS[0]}" ;;
  clean) clean ;;
  *) start "$1" ;;
esac
