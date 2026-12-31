#!/usr/bin/env bash
# Tasma video serveri: toza Ubuntu 22.04 / 24.04 / 26.04 uchun o'rnatuvchi.
#
#   curl -fsSL https://raw.githubusercontent.com/okebrat/Tasma/main/install.sh | sudo bash
#
# Domenlarni darhol berish ham mumkin: ... | sudo bash -s -- panel.sayt.uz video.sayt.uz email@sayt.uz
# Qayta ishga tushirilsa, dastur yangilanadi: videolar, sozlamalar va parol joyida qoladi.
# Node server uchun buyruqni panel beradi: "Serverlar" bo'limi, "Server qo'shish".
set -Eeuo pipefail

REPO=okebrat/Tasma; REF="${TASMA_REF:-main}"
APP=/opt/tasma; ETC=/etc/tasma; DATA=/var/lib/tasma
HLSJS=1.7.5; HLSJS_SHA=maQwL8IULTbCIas0qIoIBO/h9GcLRCDajipxL0932Fo=
MTX=1.23.0; MTX_AMD64=zYLFG6RQ8qSVpU46J4DGPP4G/CaG70UxcbcXWfHDC7w=; MTX_ARM64=ASAZ9KS2PztqD97RV+yEmwcx4WplDgdM4BEfZ2nbuO8=

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
step() { if [ -n "${TASMA_JOB:-}" ]; then tasma update-step "$@" || true; fi; }   # paneldagi yangilash chizig'i
die() { trap - ERR; echo "$*" >&2; exit 1; }
sha() { openssl dgst -sha256 -binary "$1" | base64; }

ask_domain() {
  # "curl | bash" da ham savol berish uchun terminaldan o'qiladi
  { : </dev/tty; } 2>/dev/null || return 0
  echo "Point the DNS A records of your domains to this server’s IP address first."
  read -rp "Domain for the panel, for example panel.example.com (leave empty to connect it later in the panel): " DOMAIN </dev/tty
  if [ -n "$DOMAIN" ]; then read -rp "Domain for video links, for example video.example.com (optional): " VIDEO </dev/tty; fi
  if [ -n "$DOMAIN" ]; then read -rp "Email for SSL certificate notices (optional): " EMAIL </dev/tty; fi
}

# Repo ochilishidan oldingi "videoserver" nomli o'rnatishni Tasma'ga ko'chiradi
migrate_old() {
  [ -f /etc/videoserver/env ] && [ ! -f "$ETC/env" ] || return 0
  [ ! -e "$DATA" ] || die "The folder $DATA already exists, the old installation could not be moved."
  say "An old installation was found, moving it to Tasma"
  systemctl disable --now videoserver-web videoserver-worker
  id tasma >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin tasma
  mv /var/lib/videoserver "$DATA"
  local x
  for x in "" -wal -shm; do
    if [ -f "$DATA/videoserver.db$x" ]; then mv "$DATA/videoserver.db$x" "$DATA/tasma.db$x"; fi
  done
  chown -R tasma:www-data "$DATA"
  install -d -m 700 "$ETC"
  ( umask 077; sed -e 's/^VS_/TASMA_/' -e "s#^TASMA_DATA=.*#TASMA_DATA=$DATA#" /etc/videoserver/env > "$ETC/env" )
  rm -f /etc/systemd/system/videoserver-{web,worker}.service /etc/nginx/sites-enabled/videoserver \
    /etc/nginx/sites-available/videoserver /etc/nginx/sites-available/videoserver.old /usr/local/bin/videoserver
  rm -rf /opt/videoserver /etc/videoserver
}

get_mediamtx() { # efirni qabul qilish dasturi (OBS, kamera, telefon; MIT). Olib bo'lmasa, qolgan hammasi ishlayveradi
  local dir=/opt/tasma-mtx arch want t
  case "$(uname -m)" in x86_64) arch=amd64; want=$MTX_AMD64 ;; aarch64|arm64) arch=arm64; want=$MTX_ARM64 ;; *) return 0 ;; esac
  if [ -x "$dir/mediamtx" ] && [ "$(cat "$dir/version" 2>/dev/null)" = "$MTX" ]; then return 0; fi
  t=$(mktemp -d)
  if curl -fsSL --retry 3 -o "$t/m.tar.gz" "https://github.com/bluenviron/mediamtx/releases/download/v$MTX/mediamtx_v${MTX}_linux_$arch.tar.gz" &&
     [ "$(sha "$t/m.tar.gz")" = "$want" ] && tar -xzf "$t/m.tar.gz" -C "$t" mediamtx LICENSE; then
    install -d -m 755 "$dir"; install -m 755 "$t/mediamtx" "$dir/mediamtx.new"; mv "$dir/mediamtx.new" "$dir/mediamtx"
    install -m 644 "$t/LICENSE" "$dir/LICENSE"; echo "$MTX" > "$dir/version"
  else
    echo "MediaMTX was not downloaded, so channels cannot receive from OBS, cameras and phones yet. It is tried again at the next update. Everything else works."
  fi
  rm -rf "$t"
}

get_hlsjs() { # get_hlsjs PAPKA : player kutubxonasi
  local to="$1/hls.min.js" t a b
  if [ -s "$to" ] && [ "$(sha "$to")" = "$HLSJS_SHA" ]; then return 0; fi
  t=$(mktemp -d); a="$t/a.js"; b="$t/b.js"
  curl -fsSL --retry 3 -o "$a" "https://cdn.jsdelivr.net/npm/hls.js@$HLSJS/dist/hls.min.js" || true
  if [ ! -s "$a" ] || [ "$(sha "$a")" != "$HLSJS_SHA" ]; then
    curl -fsSL --retry 3 -o "$b" "https://unpkg.com/hls.js@$HLSJS/dist/hls.min.js" || true
    # Nazorat yig'indisi mos kelmasa, faqat ikki manbadagi nusxa bir xil bo'lsa qabul qilinadi
    if [ -s "$b" ] && [ "$(sha "$b")" = "$HLSJS_SHA" ]; then a="$b"
    elif [ -s "$a" ] && [ -s "$b" ] && cmp -s "$a" "$b"; then :
    else rm -rf "$t"; die "Could not download the hls.js library. Check the server’s internet connection and run again."; fi
  fi
  install -m 644 "$a" "$to"; rm -rf "$t"
}

swap_app() {
  # $APP.new va $APP bitta amal bilan o'rin almashadi: tok o'chsa yoki jarayon uzilsa ham joyida butun dastur turadi, eskisi yoki yangisi
  sync -f "$APP.new" || true
  if [ -d "$APP" ] && python3 -I -c 'import ctypes, sys
a, b = (x.encode() for x in sys.argv[1:])
sys.exit(ctypes.CDLL(None).renameat2(-100, a, -100, b, 2) != 0)' "$APP.new" "$APP" 2>/dev/null; then rm -rf "$APP.new"; return 0; fi
  rm -rf "$APP.old"; if [ -d "$APP" ]; then mv "$APP" "$APP.old"; fi      # birinchi o'rnatish yoki o'rin almashtirishni bilmaydigan disk
  mv "$APP.new" "$APP"; rm -rf "$APP.old"
}

main() {
  trap 'echo; echo "The installation stopped at line $LINENO. Fix the error above and run again."' ERR
  [ "$(id -u)" = 0 ] || die "Run it as root (with sudo)."
  . /etc/os-release
  [ "${ID:-}" = ubuntu ] || die "This installer is for Ubuntu. You have: ${PRETTY_NAME:-unknown}"
  case "$VERSION_ID" in 22.04|24.04|26.04) ;; *) echo "Note: 22.04, 24.04 or 26.04 is recommended, you have $VERSION_ID." ;; esac

  local role=main panel="" token=""
  if [ -f "$ETC/env" ]; then role=$(sed -n 's/^TASMA_ROLE=//p' "$ETC/env"); role="${role:-main}"; fi
  if [ "${1:-}" = node ]; then
    [ $# -ge 4 ] || die "The command is incomplete. Copy it in full from “Servers” in the panel."
    [ ! -f "$ETC/env" ] || [ "$role" = node ] || die "The Tasma panel is installed on this server. Use another, clean server for a node."
    role=node; panel="${2%/}"; token="$3"; shift 3
    [[ "$panel" =~ ^https?://[A-Za-z0-9.:-]+$ && "$token" =~ ^[a-z0-9]+\.[a-f0-9]+$ ]] || die "The panel address or the key in the command is wrong."
  fi
  DOMAIN=""; VIDEO=""; EMAIL=""
  local x
  for x in "$@"; do
    if [[ "$x" == *@* ]]; then EMAIL="$x"; elif [ -z "$DOMAIN" ]; then DOMAIN="$x"; else VIDEO="$x"; fi
  done
  if [ "$role" = main ]; then migrate_old; fi
  local first=1
  if [ -f "$ETC/env" ]; then
    first=""
    DOMAIN="${DOMAIN:-$(sed -n 's/^TASMA_DOMAIN=//p' "$ETC/env")}"; EMAIL="${EMAIL:-$(sed -n 's/^TASMA_EMAIL=//p' "$ETC/env")}"
    VIDEO="${VIDEO:-$(sed -n 's/^TASMA_VIDEO_DOMAIN=//p' "$ETC/env")}"
  elif [ -z "$DOMAIN" ]; then
    ask_domain
  fi
  DOMAIN=$(printf '%s' "$DOMAIN" | tr 'A-Z' 'a-z' | sed -E 's#^https?://##; s#/.*$##')
  VIDEO=$(printf '%s' "$VIDEO" | tr 'A-Z' 'a-z' | sed -E 's#^https?://##; s#/.*$##')
  for x in "$DOMAIN" "$VIDEO"; do
    [ -z "$x" ] || [[ "$x" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z0-9-]{2,}$ ]] || die "The domain is written incorrectly: $x"
  done
  if [ "$VIDEO" = "$DOMAIN" ]; then VIDEO=""; fi
  [ -z "$EMAIL" ] || [[ "$EMAIL" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$ ]] || die "The email is written incorrectly: $EMAIL"

  if [ -n "$first" ] && ss -ltnpH 2>/dev/null | grep -v nginx | awk '{print $4}' | grep -qE ':(80|443)$'; then
    ss -ltnpH | grep -E ':(80|443) ' || true
    die "Port 80 or 443 is taken. Tasma needs a clean server: remove the program that uses the port or take another server."
  fi

  say "1/5 Installing the required programs"
  step 32 45 "Checking the required programs"
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
  local apt=(apt-get -y -o DPkg::Lock::Timeout=600)
  local p need=() pkgs=(nginx python3 certbot curl ca-certificates iproute2 openssl)
  if [ "$role" = main ]; then pkgs+=(ffmpeg python3-flask gunicorn); fi
  for p in "${pkgs[@]}"; do
    if [ "$(dpkg-query -W -f='${db:Status-Status}' "$p" 2>/dev/null || true)" != installed ]; then need+=("$p"); fi
  done
  if [ ${#need[@]} -gt 0 ]; then
    "${apt[@]}" update
    if ! apt-cache show ffmpeg certbot >/dev/null 2>&1; then
      "${apt[@]}" install software-properties-common; add-apt-repository -y universe; "${apt[@]}" update
    fi
    "${apt[@]}" install "${need[@]}"
  else
    echo "Everything is installed."
  fi
  local mods; mods=$(nginx -V 2>&1)
  if [[ "$mods" != *http_secure_link_module* ]]; then "${apt[@]}" install nginx-extras; mods=$(nginx -V 2>&1); fi
  [[ "$mods" == *http_secure_link_module* ]] || die "nginx has no secure_link module."

  say "2/5 Installing the files"
  step 45 58 "Installing the new files"
  local here="" tmp=""
  if [ -n "${BASH_SOURCE[0]:-}" ]; then here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); fi
  if [ -z "$here" ] || [ ! -f "$here/app/app.py" ]; then
    tmp=$(mktemp -d); here="$tmp"
    curl -fsSL --retry 3 "https://github.com/$REPO/archive/$REF.tar.gz" | tar -xz --strip-components=1 -C "$tmp"
  fi
  id tasma >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin tasma
  if [ "$role" = main ]; then       # videokarta bo'lsa, konvertor uni ishlata oladi. NVIDIA drayveri yadroga bog'liq: uni egasi o'rnatadi, buyrug'i panelda
    local g d va
    for g in render video; do if getent group "$g" >/dev/null; then usermod -aG "$g" tasma; fi; done
    for d in /sys/bus/pci/devices/*; do
      case "$(cat "$d/class" 2>/dev/null) $(cat "$d/vendor" 2>/dev/null)" in 0x03*0x8086) va=intel-media-va-driver ;; 0x03*0x1002) va=mesa-va-drivers ;; *) continue ;; esac
      if ! dpkg-query -W "$va" >/dev/null 2>&1; then "${apt[@]}" install "$va" || echo "$va was not installed: videos will be converted by the processor."; fi
    done
  fi
  install -d -m 700 "$ETC"
  install -d -m 750 -o tasma -g www-data "$DATA" "$DATA/hls"
  if [ "$role" = main ]; then install -d -m 750 -o tasma -g www-data "$DATA/uploads" "$DATA/import" "$DATA/live"
  else rmdir "$DATA/uploads" "$DATA/import" 2>/dev/null || true; fi      # node'da yuklash yo'q, bo'sh papkalar kerak emas
  rm -rf "$APP.new"; install -d -m 755 "$APP.new"
  cp -r "$here/app/." "$APP.new/"
  find "$APP.new" -name __pycache__ -prune -exec rm -rf {} +
  if [ "$role" = main ]; then
    if [ -f "$APP/static/hls.min.js" ]; then cp "$APP/static/hls.min.js" "$APP.new/static/"; fi
    get_hlsjs "$APP.new/static"
    get_mediamtx
  else                                                    # panel sahifalari va konvertor node'da ishlatilmaydi
    rm -rf "$APP.new"/{static,templates,app.py,worker.py,fetch.py,live.py,ingest.py,push.py,schedule.py}
  fi
  chown -R root:root "$APP.new"; chmod -R u=rwX,go=rX "$APP.new"
  # 1.17.1 gacha konvertorni kuzatib turgan xizmat: dastur almashayotgan lahzada u ketayotgan ishni uzib qo'yishi mumkin edi
  systemctl stop tasma-refresh 2>/dev/null || true
  swap_app
  install -m 755 "$here/deploy/tasma" /usr/local/bin/tasma.new; mv /usr/local/bin/tasma.new /usr/local/bin/tasma      # yarim yozilgan buyruq qolmasin
  local units=(tasma-web.service tasma-worker.service tasma-stats.service tasma-live.service) u
  if [ "$role" = node ]; then units=(tasma-node.service); fi
  units+=(tasma-domain.path tasma-update.path)
  for u in "${units[@]}" tasma-domain.service tasma-update.service tasma-recover.service; do install -m 644 "$here/deploy/$u" /etc/systemd/system/; done
  if [ -n "$tmp" ]; then rm -rf "$tmp"; fi

  if [ -n "$token" ]; then
    say "Connecting to the panel: $panel"
    local keys; keys=$(cd "$APP" && PYTHONDONTWRITEBYTECODE=1 python3 node.py join "$panel" "$token" "$DOMAIN") || die "$keys"
    ( umask 077; printf 'TASMA_ROLE=node\nTASMA_DATA=%s\nTASMA_PANEL=%s\n%s\nTASMA_HTTPS=0\n' "$DATA" "$panel" "$keys" > "$ETC/env" )
  elif [ ! -f "$ETC/env" ]; then
    ( umask 077; printf 'TASMA_DATA=%s\nTASMA_SECRET_KEY=%s\nTASMA_LINK_SECRET=%s\nTASMA_HTTPS=0\n' \
        "$DATA" "$(openssl rand -hex 32)" "$(openssl rand -hex 24)" > "$ETC/env" )
  fi
  sed -i '/^TASMA_DOMAIN=/d;/^TASMA_VIDEO_DOMAIN=/d;/^TASMA_EMAIL=/d' "$ETC/env"
  printf 'TASMA_DOMAIN=%s\nTASMA_VIDEO_DOMAIN=%s\nTASMA_EMAIL=%s\n' "$DOMAIN" "$VIDEO" "$EMAIL" >> "$ETC/env"
  if [ "$REF" != main ] && ! grep -q '^TASMA_REF=' "$ETC/env"; then echo "TASMA_REF=$REF" >> "$ETC/env"; fi
  chmod 600 "$ETC/env"
  # Yangi gunicorn boshqaruv soketini ochmoqchi bo'lib, jurnalga keraksiz xato yozadi
  if [ "$role" = main ] && [[ "$(gunicorn --help 2>/dev/null)" == *--no-control-socket* ]] && ! grep -q '^GUNICORN_CMD_ARGS=' "$ETC/env"; then
    echo "GUNICORN_CMD_ARGS=--no-control-socket" >> "$ETC/env"
  fi
  # Ubuntu o'zini yangilaganda xizmatlarni qayta ishga tushiradi: soatlab ketadigan konvertatsiya uzilmasin
  install -d /etc/needrestart/conf.d
  echo '$nrconf{override_rc}{qr(^tasma-(worker|live|update|domain))} = 0;' > /etc/needrestart/conf.d/tasma.conf

  say "3/5 Starting the services"
  step 58 80 "Tasma is restarting"
  local pass=""
  if [ "$role" = main ] && { [ -n "$first" ] || [ ! -f "$DATA/tasma.db" ]; }; then pass=$(tasma password | sed 's/.*: //'); fi
  systemctl daemon-reload
  systemctl enable "${units[@]}" tasma-recover.service nginx
  for u in "${units[@]}"; do
    if [ "$u" = tasma-worker.service ]; then tasma restart-worker; else systemctl restart "$u"; fi
  done
  if command -v ufw >/dev/null && ufw status | grep '^Status: active' >/dev/null; then ufw allow 80/tcp; ufw allow 443/tcp; ufw allow 3478/udp
    if [ "$role" = main ]; then ufw allow 1935/tcp; ufw allow 8890/udp; ufw allow 8189; fi      # efirni qabul qilish: shunday kanal yoqilmaguncha bu portlarda hech narsa yo'q
  fi
  tasma nginx

  say "4/5 SSL certificate"
  if [ -n "$DOMAIN" ] && [ -s "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ] &&
     { [ -z "$VIDEO" ] || [ -s "/etc/letsencrypt/live/$VIDEO/fullchain.pem" ]; }; then
    echo "The certificate is in place and renews by itself before it expires."
  elif [ -n "$DOMAIN" ]; then
    tasma ssl || true
  else
    echo "No domain was entered. Connect it in the panel under “Domains”, the SSL certificate is issued automatically."
  fi

  say "5/5 Checking"
  step 80 98 "Checking that everything works"
  local good=1 ip url
  if [ "$role" = main ]; then for _ in $(seq 20); do if curl -fsS -o /dev/null http://127.0.0.1:8099/ 2>/dev/null; then break; fi; sleep 1; done; fi
  tasma test || good=""
  if [ -z "$good" ] && [ -n "${TASMA_STRICT:-}" ]; then die "The check did not pass."; fi

  ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' || true)
  if grep -qx TASMA_HTTPS=1 "$ETC/env"; then url="https://$DOMAIN"; elif [ -n "$DOMAIN" ]; then url="http://$DOMAIN"; else url="http://${ip:-server-ip}"; fi
  echo
  echo "------------------------------------------------------------"
  if [ -n "$good" ]; then echo "Done."; else echo "Installed, but the checks marked ✗ above did not pass. Details: tasma logs"; fi
  if [ "$role" = node ]; then
    if grep -qx TASMA_HTTPS=1 "$ETC/env"; then echo "The server is connected to the panel: $url. Videos are copied by themselves, the progress is in the panel."
    else echo "The server is connected to the panel, but there is no SSL certificate. Point the A record of $DOMAIN to this server’s IP address (${ip:-?}): Tasma retries every 20 minutes, or run now: sudo tasma ssl"; fi
    echo "Other commands:  tasma"
    echo "------------------------------------------------------------"
    return 0
  fi
  echo "Panel:  $url"
  if [ -n "$VIDEO" ]; then echo "Video links:  https://$VIDEO"; fi
  if [ -n "$pass" ]; then echo "Password:  $pass   (keep it safe)"; else echo "Password:  unchanged (to change it: tasma password)"; fi
  echo "Folder for large files (SFTP):  $DATA/import"
  echo "Update:  tasma update"
  echo "Other commands:  tasma"
  echo "------------------------------------------------------------"
}

main "$@"
