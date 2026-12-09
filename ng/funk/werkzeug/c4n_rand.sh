#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4n_rand.sh NAME SEK D1 D2 ... : Roadmap Schritt 3 (Regelungen an den Rändern). Betrieb mit MAC läuft und ist angemeldet.
# Je TX1-Dämpfung der BS (dB, nur -25 und darunter: an der BS hängt eine PA) den Pegel direkt stellen (kein Rücksprung
# zwischen den Stufen, anders als c4e_pegel.sh), 5 s warten, dann c4_verkehr.sh NAME_<lfd>_t<D> SEK. Antwortet das UE
# nicht auf Ping, nur die Journale der letzten 30 s (kein iperf3, das ohne Verbindung minutenlang hängt).
# Vor jedem Stellen die Zeit des UE (Unix), damit sich die Zeit bis zur Wiederanmeldung aus dem Journal des UE ablesen
# lässt (c4n_rand_zeit.sh). Am Ende bleibt der letzte Pegel stehen. Mitschriften in FDIR.
S=$HNAP_ROOT/ng/funk/werkzeug
G=/sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}
N=$1; T=$2; shift 2; K=0
for D in "$@"; do
  case "$D" in -2[5-9]|-[3-8][0-9]) ;; *) echo "abgewiesen (BS höchstens -25 dB): $D"; continue;; esac
  K=$((K + 1)); L=$(printf %02d $K)
  Z=$($S/b.sh $UE "date +%s.%N" | cut -c1-14)
  echo "=== Stufe $L BS TX1 $($S/b.sh $BS "echo $D > $G; cat $G") | UE-Zeit beim Stellen $Z"
  sleep 5
  P=$($S/b.sh $UE "ping -c 5 -i 0.2 -W 1 10.123.0.1 | tail -2 | head -1")
  case "$P" in
    *" 0 received"*|"") echo "keine Verbindung: $P"; $S/c4_verkehr.sh ${N}_${L}_t${D#-} 30 nurlog | grep -a -v '^BS: Sekunde\|^[0-9]*:[0-9]*|';;
    *) $S/c4_verkehr.sh ${N}_${L}_t${D#-} $T | grep -a -v '^BS: Sekunde\|^[0-9]*:[0-9]*|';;
  esac
done
exit 0
