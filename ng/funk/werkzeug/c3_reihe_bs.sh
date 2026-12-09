#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c3_reihe_bs.sh PRAEFIX T1 T2 ... : Musterbetrieb läuft (Zeilen alle 10 s); je TX1-Dämpfung der BS (dB, höchstens -10)
# 23 s warten, dann die letzte volle 10-s-Zeile des UE auswerten; Mitschrift PRAEFIX_t<T>_ue.txt; am Ende BS wieder -10
S=$HNAP_ROOT/ng/funk/werkzeug
F=$HNAP_ROOT/ng/funk/c3_2026-11-29
P=$1; shift
for T in "$@" -10; do
  case "$T" in -1[0-9]|-1[0-9].*|-[2-8][0-9]|-[2-8][0-9].*) ;; *) echo "abgewiesen: $T"; continue;; esac
  $S/b.sh ${HNAP_BS:-192.168.2.156} "echo $T > /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain; cat /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain" | tr '\n' ' '
  sleep 23
  $S/c2_log.sh ue 21 > $F/${P}_t${T#-}_ue.txt
  echo "=== BS TX1 $T dB"
  grep -a "C1 Muster" $F/${P}_t${T#-}_ue.txt | tail -1 | grep -o "Typ 10 +[0-9]* ([^)]*)\|Quote AL1[^;]*;\|DL Stufe:richtig/falsch/verloren [^;]*;\|SREF SNR [^,]*" | tr '\n' ' '; echo
  grep -a "C3 [0-9]* s" $F/${P}_t${T#-}_ue.txt | tail -1 | grep -o "zustand [0-9]\|CNT_SYNC +[0-9]*\|FREI/ABGEL/VERLUST/DET/S1FEHL [+0-9/]*\|Neusuche erzwungen +[0-9]*\|Systemblock Typ 11 +[0-9]* ([^)]*)\|Referenz SNR [^,]*" | tr '\n' ' '; echo
done
