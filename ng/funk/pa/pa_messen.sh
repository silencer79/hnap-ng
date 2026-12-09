#!/bin/bash
# pa_messen.sh NAME [VERSTAERKUNG] [SIGNAL] : Kennlinie der BS-Endstufe messen.
#   Spielt das Testsignal über den TX-Ring der BS ab (ersetzt den DL für rund 3,6 s, das UE meldet sich danach wieder
#   an), schneidet mit dem RTL-SDR (Gerät 1, 439,7 MHz, 2,048 MS/s, feste Verstärkung) mit und wertet aus.
#   SIGNAL: Datei im Arbeitsordner, Vorgabe testsignal.txt; mit testsignal_pd.txt (pa_vorverzerrung.py) wird das
#   vorverzerrte Signal gespielt, verglichen wird immer mit dem unverzerrten Testsignal.
#   Das Skript stellt keinen Sendepegel: gespielt wird mit dem Pegel, den die BS gerade hat (er steht im Ergebnis).
#   Ergebnis: ergebnis/NAME.txt und ergebnis/NAME.png; die Aufnahme bleibt im Arbeitsordner $PA_TMP (Vorgabe /tmp/pa).
H=$(cd "$(dirname "$0")" && pwd)
W=$H/../werkzeug
BS=${HNAP_BS:-192.168.2.156}
T=${PA_TMP:-/tmp/pa}
NAME=$1
G=${2:-25.4}
SIG=${3:-testsignal.txt}
[ -n "$NAME" ] || { echo "Aufruf: pa_messen.sh NAME [VERSTAERKUNG] [SIGNAL]"; exit 2; }
mkdir -p "$T" "$H/ergebnis"
export PYTHONDONTWRITEBYTECODE=1
[ -f "$T/testsignal.txt" ] || python3 "$H/pa_kennlinie.py" signal "$T" || exit 1
[ -f "$T/$SIG" ] || { echo "$T/$SIG fehlt"; exit 1; }
SUM=$(md5sum < "$T/$SIG" | cut -d' ' -f1)
[ "$("$W/b.sh" $BS "md5sum < /tmp/$SIG 2>/dev/null | cut -d' ' -f1")" = "$SUM" ] || "$W/b.sh" -c $BS "$T/$SIG" /tmp/$SIG || exit 1
PEGEL=$("$W/b.sh" $BS 'curl -s -m 5 http://127.0.0.1:8080/api/status' | grep -o '"funk": {[^}]*' | head -1 | grep -o '"tx_db": [-0-9.]*' | grep -o '[-0-9.]*$')
echo "BS Sendepegel $PEGEL dB, Stick Verstaerkung $G dB, Signal $SIG"
rm -f "$T/$NAME.bin"
( timeout 16 rtl_sdr -d 1 -f 439700000 -s 2048000 -g "$G" -n 18432000 "$T/$NAME.bin" > "$T/rtl.log" 2>&1 & )
"$W/b.sh" $BS "sleep 2; cd /root/hnap_ng && ./iqplay -d mem -m tx /tmp/$SIG; echo \"iqplay Exit \$?\"" || exit 1
wait
while pgrep -x rtl_sdr > /dev/null; do :; done
python3 "$H/pa_kennlinie.py" auswerten "$T/$NAME.bin" "$T/testsignal_ref.npy" "$H/ergebnis/$NAME" || exit 1
sed -i "1i BS Sendepegel $PEGEL dB, Stick Verstaerkung $G dB, Signal $SIG" "$H/ergebnis/$NAME.txt"
