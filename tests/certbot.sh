#!/bin/bash
# Sinovda certbot o'rniga: Let's Encrypt kabi webroot orqali domenni tekshiradi, keyin sinov sertifikatini yozadi
while [ $# -gt 0 ]; do case "$1" in -d) d=$2;; -w) w=$2;; esac; shift; done
t=$RANDOM$RANDOM; mkdir -p "$w/.well-known/acme-challenge"; echo "$t" > "$w/.well-known/acme-challenge/sinov"
got=$(curl -s --max-time 10 "http://$d/.well-known/acme-challenge/sinov")
if [ "$got" != "$t" ] || [[ "$d" == xato.* ]]; then echo "Type: unauthorized  Detail: Invalid response from http://$d/"; exit 1; fi
l=/etc/letsencrypt/live/$d; mkdir -p "$l"
[ -s "$l/fullchain.pem" ] || openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=$d" -keyout "$l/privkey.pem" -out "$l/fullchain.pem" 2>/dev/null
