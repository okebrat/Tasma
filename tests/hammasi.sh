#!/bin/bash
# Sinovlarni ketma-ket yurgizadi: bash tests/hammasi.sh tests/lang.py tests/p2p24.js ...
# O'tkazib yuborilgan yoki umuman ishlamagan sinov ham xato: yashil belgi hammasi haqiqatan tekshirilganini bildirsin
log=$(mktemp)
for t in "$@"; do
  echo "== $t"
  case $t in *.js) node "$t" ;; *) python3 "$t" ;; esac >"$log" 2>&1; code=$?
  cat "$log"
  [ $code = 0 ] || { echo "::error::$t o'tmadi"; exit 1; }
  if grep -qE 'skipped=|^Ran 0 tests|^NO TESTS RAN' "$log"; then echo "::error::$t: o'tkazib yuborilgan sinov bor"; exit 1; fi
done
