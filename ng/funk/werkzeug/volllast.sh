#!/bin/bash
# volllast.sh dl|ul|beide|aus|stand [KBIT] : UDP-Last über die Funkstrecke (BS 10.123.0.1 <-> UE 10.123.0.2).
#   dl    : Last von der BS zum UE - der Sender der BS ist voll belegt (rund 200 Schlitze/s).
#   ul    : Last vom UE zur BS (rund 220 Schlitze/s).
#   beide : Last in beiden Richtungen. Gemessen 2026-12-04: die Richtungen teilen sich dann rund 200 bis 220 Schlitze/s,
#           und die Aufteilung schwankt (DL zwischen 1 und 97 Schlitzen/s) - der Sender der BS ist dabei nicht voll belegt.
#   Auf beiden Boards läuft dazu der Dienst hnap-dauerlast (volllast.py, KBIT kbit/s Angebot, Vorgabe 1200 - mehr als die
#   Strecke trägt, damit alle Schlitze belegt sind). Er übersteht Neustarts des HNAP-Programms, aber keinen des Boards.
#   aus   : den Dienst auf beiden Boards beenden.
#   stand : Dienst und Belegung je Sekunde (rund 200 Schlitze je Richtung = voll).
S=$(dirname "$(readlink -f "$0")")
BS=${HNAP_BS:-192.168.2.156}
UE=${HNAP_UE:-192.168.2.36}
K=${2:-1200}

starte() {   # BOARD ZIEL KBIT (0 = nur entgegennehmen)
  $S/b.sh -c $1 $S/volllast.py /tmp/volllast.py || return 1
  $S/b.sh $1 "systemctl stop hnap-dauerlast 2>/dev/null; systemctl reset-failed hnap-dauerlast 2>/dev/null; systemd-run --quiet --unit=hnap-dauerlast --description='HNAP Volllast (UDP $3 kbit/s nach $2)' python3 /tmp/volllast.py $2 5202 $3; sleep 1; echo \"$1: \$(systemctl is-active hnap-dauerlast)\""
}

stand() {
  for B in $BS $UE; do echo "$B: $($S/b.sh $B 'systemctl is-active hnap-dauerlast')"; done
  curl -s -m 5 http://$BS:8080/api/status | python3 -c 'import json, sys
w = json.load(sys.stdin)["werte"]
print("angemeldet %s | DL: %s Schlitze/s gesendet, Stufe %s, falsch %s %% | UL: %s Schlitze/s empfangen, Stufe %s, falsch %s %%" % (
    w.get("angemeldet"), w.get("dl_gesendet"), w.get("dl_stufe"), w.get("dl_fehler60"),
    w.get("ul_gut"), w.get("ul_stufe"), w.get("ul_fehler60")))'
}

case "$1" in
  dl)    starte $UE 10.123.0.1 0 && starte $BS 10.123.0.2 $K && sleep 8 && stand ;;
  ul)    starte $UE 10.123.0.1 $K && starte $BS 10.123.0.2 0 && sleep 8 && stand ;;
  beide) starte $UE 10.123.0.1 $K && starte $BS 10.123.0.2 $K && sleep 8 && stand ;;
  aus)   for B in $BS $UE; do $S/b.sh $B "systemctl stop hnap-dauerlast 2>/dev/null; systemctl reset-failed hnap-dauerlast 2>/dev/null; echo \"$B: \$(systemctl is-active hnap-dauerlast)\""; done ;;
  stand) stand ;;
  *)     echo "Aufruf: volllast.sh dl|ul|beide|aus|stand [KBIT]"; exit 2 ;;
esac
