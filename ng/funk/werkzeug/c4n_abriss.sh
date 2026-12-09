#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4n_abriss.sh NAME AUS WARTE PEGEL... : Roadmap Schritt 3, Zeit bis zur Wiederanmeldung. Betrieb mit MAC läuft.
# Je PEGEL (TX1 der BS in dB, nur -25 und darunter: an der BS hängt eine PA): Pegel stellen, 10 s warten, dann den
# Sender-LO der BS AUS Sekunden abschalten (kein DL, die PA bekommt kein Signal), wieder einschalten, WARTE Sekunden warten.
# Ausgewertet wird das Journal des UE mit Unix-Zeit: Zeit vom Einschalten (Uhr der BS, umgerechnet auf die des UE) bis
# zur Zeile "[NG UE] angemeldet". Mitschriften in FDIR. Der letzte Pegel bleibt stehen, der Sender-LO ist am Ende an.
S=$HNAP_ROOT/ng/funk/werkzeug; F=${FDIR:-$HNAP_ROOT/ng/funk/c4_2026-12-02}
P=/sys/bus/iio/devices/iio:device1
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}
N=$1; AUS=$2; WARTE=$3; shift 3; K=0
for D in "$@"; do
  case "$D" in -2[5-9]|-[3-8][0-9]) ;; *) echo "abgewiesen (BS höchstens -25 dB): $D"; continue;; esac
  K=$((K + 1)); L=$(printf %02d $K)
  echo "=== Abriss $L bei BS TX1 $($S/b.sh $BS "echo $D > $P/out_voltage0_hardwaregain; cat $P/out_voltage0_hardwaregain")"
  sleep 10
  TB=$($S/b.sh $BS "date +%s.%N") ; TU=$($S/b.sh $UE "date +%s.%N")
  $S/b.sh $BS "echo 1 > $P/out_altvoltage1_TX_LO_powerdown; date +%s.%N; sleep $AUS; echo 0 > $P/out_altvoltage1_TX_LO_powerdown; date +%s.%N; cat $P/out_altvoltage1_TX_LO_powerdown" > $F/${N}_${L}_zeit.txt
  sleep $WARTE
  $S/b.sh $UE "journalctl -u hnap-ng-pl --no-pager -o short-unix --since -$((AUS + WARTE + 12))s" | grep -a . > $F/${N}_${L}_t${D#-}_ue.txt
  python3 - "$TB" "$TU" $F/${N}_${L}_zeit.txt $F/${N}_${L}_t${D#-}_ue.txt <<'EOF'
import sys, re, io
tb, tu = float(sys.argv[1]), float(sys.argv[2])
z = io.open(sys.argv[3]).read().split()
aus, ein = float(z[0]) - tb + tu, float(z[1]) - tb + tu          # Uhr des UE (Fehler: Laufzeit eines ssh-Aufrufs, rund 0,2 s)
erg = []
for zeile in io.open(sys.argv[4], encoding="utf-8", errors="replace"):
    m = re.match(r"(\d+\.\d+) \S+ \S+ (.*)", zeile)
    if not m:
        continue
    t, s = float(m.group(1)), m.group(2)
    if s.startswith("[NG UE]") or "RX-Gain" in s[:40]:
        erg.append((t, s))
print("LO aus %.1f s; Ereignisse des UE (Zeit ab Wiedereinschalten):" % (ein - aus))
an = None
for t, s in erg:
    if t < aus - 1:
        continue
    print("  %+7.2f s  %s" % (t - ein, s[:150]))
    if an is None and t > ein and s.startswith("[NG UE] angemeldet"):
        an = t - ein
print("WIEDERANMELDUNG nach %s" % ("%.1f s" % an if an is not None else "- (in der Wartezeit nicht)"))
EOF
done
exit 0
