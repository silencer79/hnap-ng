#!/bin/bash
# pa_kalibrieren.sh [BOARD-ADRESSE] : Kennlinie der BS-Endstufe messen und als Kalibrierdaten der Vorverzerrung (C4r,
#   ng/fpga/c4r_naht.md Abschnitt 7) auf die BS laden, ein Befehl. Vorgabe BS ${HNAP_BS:-192.168.2.156}.
#   Ablauf über die Weboberfläche der BS (Port 8080): Einstellungen lesen; VORVERZ=0 und SPITZE_DB10=0 setzen und
#   übernehmen (die Messung braucht die blanke Endstufe); warten, bis das UE angemeldet ist; pa_messen.sh mit
#   Stick-Verstärkung 0,7 - TX_DB; Ergebnis mit pa_kennlinie.py kennlinie in das Format der Kalibrierdaten bringen und per
#   POST /api/kennlinie laden (die BS rechnet daraus die Tabelle für ihren Sendepegel); vorherige Werte von VORVERZ und
#   SPITZE_DB10 zurücksetzen und übernehmen (auch nach einem Abbruch); Kenngrößen der Tabelle drucken.
#   Das Skript stellt keinen Sendepegel: gemessen wird mit dem Pegel, den die BS gerade hat.
#   Ohne Anmeldung, solange auf der BS kein Passwort gesetzt ist; sonst das Passwort in HNAP_PASSWORT vorgeben.
#   Ergebnis: ergebnis/kal_DATUM.txt und .png (pa_messen.sh), ergebnis/kennlinie_kal_DATUM.txt (Kalibrierdaten).
H=$(cd "$(dirname "$0")" && pwd)
B=${1:-192.168.2.156}
U=http://$B:8080
NAME=kal_$(date +%Y%m%d_%H%M)
AUTH=()
[ -n "$HNAP_PASSWORT" ] && AUTH=(-u "hnap:$HNAP_PASSWORT")
export PYTHONDONTWRITEBYTECODE=1
# pa_messen.sh spielt und misst fest an der BS ${HNAP_BS:-192.168.2.156} (b.sh, iqplay); ein anderes Board käme zu fremden Daten
[ "$B" = ${HNAP_BS:-192.168.2.156} ] || { echo "pa_messen.sh misst fest an ${HNAP_BS:-192.168.2.156} - $B wird nicht kalibriert"; exit 2; }

feld() {   # feld JSON A.B.C : Wert dort (Text roh, sonst JSON: true, 0, -15.0, [...]), leer wenn es ihn nicht gibt
  python3 -c 'import json, sys
try:
    d = json.loads(sys.argv[1])
except ValueError:
    d = None
for k in sys.argv[2].split("."):
    d = d.get(k) if isinstance(d, dict) else None
print("" if d is None else d if isinstance(d, str) else json.dumps(d, ensure_ascii=False))' "$1" "$2"
}
status() { curl -s -m 10 "${AUTH[@]}" "$U/api/status"; }
post() {   # post PFAD JSON : Antwort auf stdout; Fehler, wenn die BS nicht mit 200 antwortet
  local a
  a=$(curl -s -m 120 "${AUTH[@]}" -H 'Content-Type: application/json' --data-binary @- -w '\n%{http_code}' "$U$1" <<< "$2") || return 1
  echo "${a%$'\n'*}"
  [ "${a##*$'\n'}" = 200 ]
}
setze() {   # setze VORVERZ SPITZE_DB10 : beide setzen und übernehmen (das Programm startet neu), Sendepegel bleibt
  local a
  a=$(post /api/einstellungen "{\"werte\": {\"VORVERZ\": $1, \"SPITZE_DB10\": $2}, \"uebernehmen\": true}") \
    || { echo "Einstellungen nicht übernommen: $(feld "$a" fehler)"; return 1; }
}
warte_programm() {   # bis das Umschalten (hnap_modus.sh neu) fertig ist; danach muss HNAP laufen
  local i s
  for i in $(seq 60); do
    sleep 2
    s=$(status)
    [ "$(feld "$s" aktion.laeuft)" = false ] || continue
    [ "$(feld "$s" modus)" = hnap ] && return 0
    echo "HNAP läuft nach dem Neustart nicht: $(feld "$s" aktion.log)"
    return 1
  done
  echo "Neustart des Programms nach 120 s nicht fertig"
  return 1
}
warte_angemeldet() {
  local i
  for i in $(seq 90); do
    [ "$(feld "$(status)" werte.angemeldet)" = true ] && return 0
    sleep 2
  done
  echo "nach 180 s ist kein UE angemeldet"
  return 1
}

S0=$(status)
[ -n "$S0" ] || { echo "Weboberfläche $U antwortet nicht"; exit 1; }
[ "$(feld "$S0" rolle)" = bs ] || { echo "$B ist keine BS"; exit 1; }
[ "$(feld "$S0" modus)" = hnap ] || { echo "auf $B läuft kein HNAP - erst HNAP starten"; exit 1; }
[ "$(feld "$S0" aktion.laeuft)" = false ] || { echo "auf $B läuft gerade ein Umschalten"; exit 1; }
VV0=$(feld "$S0" einstellungen.VORVERZ)
SP0=$(feld "$S0" einstellungen.SPITZE_DB10)
TX=$(feld "$S0" einstellungen.TX_DB)
[ -n "$VV0" ] || { echo "Weboberfläche ohne Einstellung VORVERZ (Stand vor C4r) - erst web_uebertrage.sh"; exit 1; }
ganz() { case "$1" in ""|-|*[!-0-9]*) return 1;; esac; }
ganz "$VV0" && ganz "$SP0" && ganz "$TX" \
  || { echo "Einstellungen nicht lesbar: VORVERZ '$VV0', SPITZE_DB10 '$SP0', TX_DB '$TX'"; exit 1; }
echo "BS $B: Sendepegel $TX dB, VORVERZ=$VV0, SPITZE_DB10=$SP0"

GEAENDERT=0
zurueck() {
  [ $GEAENDERT = 1 ] || return 0
  GEAENDERT=0
  echo "Einstellungen zurück: VORVERZ=$VV0, SPITZE_DB10=$SP0 (Programm startet neu)"
  setze "$VV0" "$SP0" && warte_programm
}
trap zurueck EXIT
trap 'exit 130' INT TERM
if [ "$VV0" != 0 ] || [ "$SP0" != 0 ]; then
  echo "VORVERZ=0 und SPITZE_DB10=0 setzen (blanke Endstufe), Programm startet neu"
  GEAENDERT=1
  setze 0 0 && warte_programm || exit 1
fi
echo "warten, bis das UE angemeldet ist"
warte_angemeldet || exit 1
PEGEL=$(feld "$(status)" funk.tx_db)
python3 -c 'import sys; sys.exit(abs(float(sys.argv[1]) - float(sys.argv[2])) > 0.05)' "$PEGEL" "$TX" 2>/dev/null \
  || { echo "Sendepegel am Funkbaustein '$PEGEL' dB, eingestellt $TX dB - nicht gemessen"; exit 1; }
G=$(LC_ALL=C awk -v t="$TX" 'BEGIN { printf "%.1f", 0.7 - t }')

"$H/pa_messen.sh" "$NAME" "$G" || { echo "Messung gescheitert"; exit 1; }
# Eine saubere Messung erklärt die Tabelle bis an die Messgrenze (Rest im Kanal um -47 dB). Bleibt mehr stehen, stimmt
# etwas nicht (am 2026-12-04 ein Trägerrest von -7 dBc nach einem Start des Funkbausteins): dann nichts laden.
REST=$(LC_ALL=C awk '/Rest nach Tabelle/ { print $4; exit }' "$H/ergebnis/$NAME.txt")
python3 -c 'import sys; sys.exit(not float(sys.argv[1]) <= -38.0)' "$REST" 2>/dev/null \
  || { echo "Messung unsauber: Rest nach Tabelle im Kanal '$REST' dB (erwartet unter -38 dB) - Kennlinie nicht geladen"; exit 1; }
K=$H/ergebnis/kennlinie_$NAME.txt
python3 "$H/pa_kennlinie.py" kennlinie "$H/ergebnis/$NAME.txt" "$TX" > "$K" || { echo "keine Kennlinie im Ergebnis"; exit 1; }
echo "Kalibrierdaten $K: $(grep -vc '^#' "$K") Punkte"
J=$(python3 -c 'import json, sys; print(json.dumps({"text": open(sys.argv[1]).read()}))' "$K")
A=$(post /api/kennlinie "$J") || { echo "Kennlinie nicht geladen: $(feld "$A" fehler)"; exit 1; }
zurueck
python3 -c 'import json, sys
t = json.loads(sys.argv[1]).get("tabelle") or {}
if t.get("gueltig"):
    print("Tabelle für den Sendepegel %.1f dB: Ziel %.2f dB, voll ausgeglichen bis %.1f dB über dem Mittel, Anschlag bei "
          "%.1f dB über dem Mittel" % (t["tx_db"], t["ziel_db"], t["bis_db"], t["anschlag_db"]))
else:
    print("keine Tabelle: %s" % t.get("grund"))' "$A"
[ "$VV0" = 1 ] || echo "VORVERZ ist aus: die Tabelle wirkt erst, wenn die Vorverzerrung in der Weboberfläche eingeschaltet ist"
