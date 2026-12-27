#!/bin/bash
# Sinovda certbot o'rniga: Let's Encrypt kabi webroot orqali domenni tekshiradi, keyin sinov sertifikatini yozadi
while [ $# -gt 0 ]; do case "$1" in -d) d=$2;; -w) w=$2;; esac; shift; done
t=$RANDOM$RANDOM; mkdir -p "$w/.well-known/acme-challenge"; echo "$t" > "$w/.well-known/acme-challenge/sinov"
got=$(curl -s --max-time 10 "http://$d/.well-known/acme-challenge/sinov")
if [ "$got" != "$t" ] || [[ "$d" == xato.* ]]; then echo "Type: unauthorized  Detail: Invalid response from http://$d/"; exit 1; fi
l=/etc/letsencrypt/live/$d; mkdir -p "$l"
[ -s "$l/fullchain.pem" ] && exit 0
ca=(); [ -s /root/ca.key ] && ca=(-CA /root/ca.crt -CAkey /root/ca.key)   # serverlar bir-birining sertifikatini tekshiradi
if [ ${#ca[@]} -gt 0 ]; then
  openssl req -newkey rsa:2048 -nodes -subj "/CN=$d" -keyout "$l/privkey.pem" -out "$l/req.pem" 2>/dev/null
  openssl x509 -req -in "$l/req.pem" "${ca[@]}" -CAcreateserial -days 2 -extfile <(printf "subjectAltName=DNS:$d\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n") -out "$l/fullchain.pem" 2>/dev/null
else
  openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=$d" -keyout "$l/privkey.pem" -out "$l/fullchain.pem" 2>/dev/null
fi
