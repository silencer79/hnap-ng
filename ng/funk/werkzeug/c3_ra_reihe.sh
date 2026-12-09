#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c3_ra_reihe.sh PRAEFIX T1 T2 ... : BS läuft mit MAC; je TX1-Dämpfung des UE (dB, höchstens -10) das UE neu starten,
# 13 s warten: angemeldet? Anfragen des UE, Eingang an der BS (gültig/falsch/verloren, Referenz-SNR der gültigen)
S=$HNAP_ROOT/ng/funk/werkzeug
F=$HNAP_ROOT/ng/funk/c3_2026-11-29
UE=${HNAP_UE:-192.168.2.36}; P=$1; shift
for T in "$@"; do
  case "$T" in -1[0-9]|-[2-8][0-9]) ;; *) echo "abgewiesen: $T"; continue;; esac
  $S/b.sh $UE "systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_ng_mac -r ue -d mem --no-rf-enable -g 40 -t $T --lo-correct"
  sleep 14
  $S/c2_log.sh ue 18 > $F/${P}_t${T#-}_ue.txt; $S/c2_log.sh bs 18 > $F/${P}_t${T#-}_bs.txt
  echo "=== UE TX1 $T dB"
  a=$(grep -a -c "angemeldet:" $F/${P}_t${T#-}_ue.txt)
  r=$(grep -a "\[UE\] C3 MAC" $F/${P}_t${T#-}_ue.txt | grep -o "Anfragen +[0-9]*" | cut -d+ -f2 | paste -sd+ | bc)
  echo "   UE: Anmeldungen $a, Anfragen gesendet $r; $(grep -a 'angemeldet:' $F/${P}_t${T#-}_ue.txt | head -1 | grep -o '([0-9]*\. Anmeldung, [0-9]* RA-Bursts)')"
  grep -a "\[BS\] C3 [0-9]* s" $F/${P}_t${T#-}_bs.txt | grep -o "Anfragen Typ 12 +[0-9]* (gültig +[0-9]*, falsch +[0-9]*, verloren +[0-9]*" | sed 's/[^0-9+]/ /g' | awk '{for(i=1;i<=NF;i++){gsub(/\+/,"",$i)} n+=$2; g+=$3; f+=$4; v+=$5} END{printf "   BS: Anfragen gesehen %d, gültig %d, falsch %d, verloren %d\n", n, g, f, v}'
  grep -a "\[BS\] C3 [0-9]* s" $F/${P}_t${T#-}_bs.txt | grep -o "Referenz SNR [-0-9.]* dB" | cut -d' ' -f3 | paste -sd' ' | sed 's/^/   BS: Referenz-SNR der Anfragen je s: /'
  grep -a "\[BS\] NG [0-9]* s" $F/${P}_t${T#-}_bs.txt | tail -3 | grep -o "UL SNR [-0-9.]* dB" | cut -d' ' -f3 | paste -sd' ' | sed 's/^/   BS: UL-SNR der letzten 3 s: /'
done
