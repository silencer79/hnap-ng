#!/bin/bash
# startreihe.sh N : HNAP an der BS N-mal über die Weboberfläche neu starten (mit den dort gespeicherten Einstellungen,
#   das Skript stellt keinen Sendepegel) und nach jedem Start den Abgleichstand des AD9361 (abgleich_lesen.sh) und den
#   Trägerrest mit dem RTL-SDR (ng/funk/pa/traeger.py, zwei Messungen) aufschreiben. Eine Zeile je Start.
H=$(dirname "$(readlink -f "$0")")
BS=${HNAP_BS:-192.168.2.156}
export PYTHONDONTWRITEBYTECODE=1
stand() { curl -s -m 5 http://$BS:8080/api/status | python3 -c 'import json,sys
d=json.load(sys.stdin); print("%s %s %s" % (d["werte"].get("angemeldet"), d["werte"].get("laufzeit"), (d.get("funk") or {}).get("tx_db")))' 2>/dev/null; }
# Nur wenn die BS schon HNAP fährt: "neu" würde ein laufendes TETRA anhalten (so geschehen 2026-12-08).
M=$(curl -s -m 5 http://$BS:8080/api/status | python3 -c 'import json,sys; print(json.load(sys.stdin).get("modus"))' 2>/dev/null)
[ "$M" = hnap ] || { echo "BS läuft nicht mit HNAP (Modus $M) - nichts gestartet"; exit 1; }
for i in $(seq 1 "${1:-5}"); do
  curl -s -m 10 -H 'Content-Type: application/json' -d '{"ziel": "neu"}' http://$BS:8080/api/modus > /dev/null
  sleep 8
  for k in $(seq 1 30); do s=$(stand); case "$s" in True*) break;; esac; sleep 2; done
  sleep 4
  r=$("$H/abgleich_lesen.sh" $BS | tr -d '\r')
  t1=$(python3 "$H/../pa/traeger.py" 15.7 | grep -o '[-0-9.]* dBc')
  t2=$(python3 "$H/../pa/traeger.py" 15.7 | grep -o '[-0-9.]* dBc')
  echo "Start $i | Stand $(stand) | Träger $t1 / $t2 | $r"
done
