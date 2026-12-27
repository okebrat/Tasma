#!/usr/bin/env bash
# Tasma video serveri: toza Ubuntu 22.04 / 24.04 / 26.04 uchun o'rnatuvchi.
#
#   curl -fsSL https://raw.githubusercontent.com/okebrat/Tasma/main/install.sh | sudo bash -s -- video.sayt.uz email@sayt.uz
#
# Qayta ishga tushirilsa, dastur yangilanadi: videolar, sozlamalar va parol joyida qoladi.
set -Eeuo pipefail

REPO=okebrat/Tasma; REF="${TASMA_REF:-main}"
APP=/opt/tasma; ETC=/etc/tasma; DATA=/var/lib/tasma
HLSJS=1.7.5; HLSJS_SHA=maQwL8IULTbCIas0qIoIBO/h9GcLRCDajipxL0932Fo=

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
die() { trap - ERR; echo "$*" >&2; exit 1; }
sha() { openssl dgst -sha256 -binary "$1" | base64; }

ask_domain() {
  # "curl | bash" da ham savol berish uchun terminaldan o'qiladi
  { : </dev/tty; } 2>/dev/null || return 0
  echo "Video server uchun alohida domen kerak, masalan video.sayt.uz."
  echo "Uning DNS A yozuvi shu server IP manziliga yo‘naltirilgan bo‘lsin."
  read -rp "Domen (bo‘sh qoldirsangiz, keyin panelda ulaysiz): " DOMAIN </dev/tty
  if [ -n "$DOMAIN" ]; then read -rp "SSL sertifikat xabarlari uchun email (ixtiyoriy): " EMAIL </dev/tty; fi
}

# Repo ochilishidan oldingi "videoserver" nomli o'rnatishni Tasma'ga ko'chiradi
migrate_old() {
  [ -f /etc/videoserver/env ] && [ ! -f "$ETC/env" ] || return 0
  [ ! -e "$DATA" ] || die "$DATA papkasi allaqachon bor, eski o‘rnatishni ko‘chirib bo‘lmadi."
  say "Eski o‘rnatish topildi, Tasma’ga ko‘chirilmoqda"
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
    else rm -rf "$t"; die "hls.js kutubxonasini yuklab bo‘lmadi. Serverda internet borligini tekshirib, qayta ishga tushiring."; fi
  fi
  install -m 644 "$a" "$to"; rm -rf "$t"
}

main() {
  trap 'echo; echo "O‘rnatish $LINENO-qatorda to‘xtadi. Yuqoridagi xatoni tuzatib, qayta ishga tushiring."' ERR
  [ "$(id -u)" = 0 ] || die "root sifatida ishga tushiring (sudo bilan)."
  . /etc/os-release
  [ "${ID:-}" = ubuntu ] || die "Bu o‘rnatuvchi Ubuntu uchun. Sizda: ${PRETTY_NAME:-noma’lum}"
  case "$VERSION_ID" in 22.04|24.04|26.04) ;; *) echo "Diqqat: 22.04, 24.04 yoki 26.04 tavsiya etiladi, sizda $VERSION_ID." ;; esac

  DOMAIN="${1:-}"; EMAIL="${2:-}"
  migrate_old
  local first=1
  if [ -f "$ETC/env" ]; then
    first=""
    DOMAIN="${DOMAIN:-$(sed -n 's/^TASMA_DOMAIN=//p' "$ETC/env")}"; EMAIL="${EMAIL:-$(sed -n 's/^TASMA_EMAIL=//p' "$ETC/env")}"
  elif [ -z "$DOMAIN" ]; then
    ask_domain
  fi
  DOMAIN=$(printf '%s' "$DOMAIN" | tr 'A-Z' 'a-z' | sed -E 's#^https?://##; s#/.*$##')
  [ -z "$DOMAIN" ] || [[ "$DOMAIN" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z0-9-]{2,}$ ]] || die "Domen noto‘g‘ri yozilgan: $DOMAIN"
  [ -z "$EMAIL" ] || [[ "$EMAIL" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$ ]] || die "Email noto‘g‘ri yozilgan: $EMAIL"

  if [ -n "$first" ] && ss -ltnpH 2>/dev/null | grep -v nginx | awk '{print $4}' | grep -qE ':(80|443)$'; then
    ss -ltnpH | grep -E ':(80|443) ' || true
    die "80 yoki 443-port band. Tasma toza server uchun: portni band qilgan dasturni o‘chiring yoki boshqa server oling."
  fi

  say "1/5 Kerakli dasturlar o‘rnatilmoqda"
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
  local apt=(apt-get -y -o DPkg::Lock::Timeout=600)
  local p need=()
  for p in nginx ffmpeg python3 python3-flask gunicorn certbot curl ca-certificates iproute2 openssl; do
    if [ "$(dpkg-query -W -f='${db:Status-Status}' "$p" 2>/dev/null || true)" != installed ]; then need+=("$p"); fi
  done
  if [ ${#need[@]} -gt 0 ]; then
    "${apt[@]}" update
    if ! apt-cache show ffmpeg >/dev/null 2>&1; then
      "${apt[@]}" install software-properties-common; add-apt-repository -y universe; "${apt[@]}" update
    fi
    "${apt[@]}" install "${need[@]}"
  else
    echo "Hammasi o‘rnatilgan."
  fi
  local mods; mods=$(nginx -V 2>&1)
  if [[ "$mods" != *http_secure_link_module* ]]; then "${apt[@]}" install nginx-extras; mods=$(nginx -V 2>&1); fi
  [[ "$mods" == *http_secure_link_module* ]] || die "nginx’da secure_link moduli topilmadi."

  say "2/5 Dastur fayllari joylanmoqda"
  local here="" tmp=""
  if [ -n "${BASH_SOURCE[0]:-}" ]; then here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); fi
  if [ -z "$here" ] || [ ! -f "$here/app/app.py" ]; then
    tmp=$(mktemp -d); here="$tmp"
    curl -fsSL --retry 3 "https://github.com/$REPO/archive/$REF.tar.gz" | tar -xz --strip-components=1 -C "$tmp"
  fi
  id tasma >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin tasma
  install -d -m 700 "$ETC"
  install -d -m 750 -o tasma -g www-data "$DATA" "$DATA/uploads" "$DATA/hls" "$DATA/import"
  rm -rf "$APP.new"; install -d -m 755 "$APP.new"
  cp -r "$here/app/." "$APP.new/"
  find "$APP.new" -name __pycache__ -prune -exec rm -rf {} +
  if [ -f "$APP/static/hls.min.js" ]; then cp "$APP/static/hls.min.js" "$APP.new/static/"; fi
  get_hlsjs "$APP.new/static"
  chown -R root:root "$APP.new"; chmod -R u=rwX,go=rX "$APP.new"
  rm -rf "$APP"; mv "$APP.new" "$APP"
  install -m 755 "$here/deploy/tasma" /usr/local/bin/tasma
  install -m 644 "$here"/deploy/tasma-*.service "$here"/deploy/tasma-*.path /etc/systemd/system/
  if [ -n "$tmp" ]; then rm -rf "$tmp"; fi

  if [ ! -f "$ETC/env" ]; then
    ( umask 077; printf 'TASMA_DATA=%s\nTASMA_SECRET_KEY=%s\nTASMA_LINK_SECRET=%s\nTASMA_HTTPS=0\n' \
        "$DATA" "$(openssl rand -hex 32)" "$(openssl rand -hex 24)" > "$ETC/env" )
  fi
  sed -i '/^TASMA_DOMAIN=/d;/^TASMA_EMAIL=/d' "$ETC/env"
  printf 'TASMA_DOMAIN=%s\nTASMA_EMAIL=%s\n' "$DOMAIN" "$EMAIL" >> "$ETC/env"
  chmod 600 "$ETC/env"

  say "3/5 Xizmatlar yoqilmoqda"
  local pass=""
  if [ -n "$first" ] || [ ! -f "$DATA/tasma.db" ]; then pass=$(tasma password | sed 's/.*: //'); fi
  systemctl daemon-reload
  systemctl enable tasma-web tasma-worker tasma-stats tasma-domain.path tasma-update.path nginx
  systemctl restart tasma-web tasma-worker tasma-stats tasma-domain.path tasma-update.path
  if command -v ufw >/dev/null && ufw status | grep '^Status: active' >/dev/null; then ufw allow 80/tcp; ufw allow 443/tcp; fi
  tasma nginx

  say "4/5 SSL sertifikat"
  if [ -n "$DOMAIN" ] && [ -s "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ]; then
    echo "Sertifikat bor, muddati tugashidan oldin o‘zi yangilanadi."
  elif [ -n "$DOMAIN" ]; then
    tasma ssl || true
  else
    echo "Domen kiritilmadi. Uni panelda ulaysiz: “Domenlar” bo‘limi, SSL sertifikat o‘zi olinadi."
  fi

  say "5/5 Tekshirilmoqda"
  local good=1 ip url
  for _ in $(seq 20); do if curl -fsS -o /dev/null http://127.0.0.1:8099/ 2>/dev/null; then break; fi; sleep 1; done
  tasma test || good=""
  if [ -z "$good" ] && [ -n "${TASMA_STRICT:-}" ]; then die "Tekshiruv o‘tmadi."; fi

  ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' || true)
  if grep -qx TASMA_HTTPS=1 "$ETC/env"; then url="https://$DOMAIN"; elif [ -n "$DOMAIN" ]; then url="http://$DOMAIN"; else url="http://${ip:-server-ip}"; fi
  echo
  echo "------------------------------------------------------------"
  if [ -n "$good" ]; then echo "Tayyor."; else echo "O‘rnatildi, lekin yuqoridagi ✗ belgili tekshiruv o‘tmadi. Batafsil: tasma logs"; fi
  echo "Panel:  $url"
  if [ -n "$pass" ]; then echo "Parol:  $pass   (saqlab qo‘ying)"; else echo "Parol:  avvalgisi (almashtirish: tasma password)"; fi
  echo "Katta fayllar uchun papka (SFTP):  $DATA/import"
  echo "Yangilash:  tasma update"
  echo "Boshqa buyruqlar:  tasma"
  echo "------------------------------------------------------------"
}

main "$@"
