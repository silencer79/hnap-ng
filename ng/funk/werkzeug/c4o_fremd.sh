#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4o_fremd.sh NAME FREQ [GMAX] [TON_S] : Roadmap Schritt 5. Die BS läuft mit Obergrenze GMAX (Vorgabe 64 dB) der
# Empfangsverstärkung, das UE-Programm ist aus. Das UE sendet als Fremdsender den Testton seines Funkbausteins
# (bist_tone: FREQ 0 = +64 kHz im Kanal, 2 = +192 kHz neben dem Kanal; Pegelstufe -12 dB, TX1 bleibt -25 dB) TON_S
# Sekunden lang. Gemessen wird an der BS vor, während und nach dem Ton: Breitbandpegel und eingestellte Verstärkung
# (c4o_bsmess.sh) und der Verlauf aus dem Journal. Danach startet das UE-Programm; gezeigt wird die Zeit bis zur Anmeldung.
# BS-Sendepegel: c2_pl.sh mit der Vorgabe -25 dB (an der BS hängt eine PA).
S=$HNAP_ROOT/ng/funk/werkzeug; F=${FDIR:-$HNAP_ROOT/ng/funk/c4_2026-12-02}
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; T=/sys/kernel/debug/iio/iio:device1/bist_tone
N=$1; FR=${2:-0}; GMAX=${3:-64}; TS=${4:-15}
case "$FR" in 0|1|2|3) ;; *) echo "FREQ 0..3"; exit 1;; esac
BSARGS="--fein --ul-snr-soll 26 --erstfehler 20 --rx-gain-max $GMAX $BSZUS" $S/c2_pl.sh hnap_ng_mac --fein 2>&1 | tail -1 | cut -c1-100
$S/b.sh $UE "systemctl stop hnap-ng-pl; sleep 1; cat /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain"
sleep 12
echo "vor dem Ton:      $($S/c4o_bsmess.sh $BS 8 0.1)"
$S/b.sh $UE "echo '1 $FR 2 0' > $T"
sleep 2
echo "Ton, nach 2 s:    $($S/c4o_bsmess.sh $BS 8 0.1)"
sleep $((TS - 6))
echo "Ton, am Ende:     $($S/c4o_bsmess.sh $BS 8 0.1)"
$S/b.sh $UE "echo '0 0 0 0' > $T; cat $T"
sleep 1
echo "1 s nach dem Ton: $($S/c4o_bsmess.sh $BS 8 0.1)"
sleep 8
echo "10 s danach:      $($S/c4o_bsmess.sh $BS 8 0.1)"
$S/c2_log.sh bs $((TS + 30)) > $F/${N}_bs.txt
echo "Verlauf der BS (Sekunde: Verstärkung, Paketpegel):"
grep -a -E '^\[BS\] C4 ' $F/${N}_bs.txt | sed -E 's/.*C4 ([0-9]+) s.*RX-Gain ([0-9-]+) dB.*Paketpegel max (unter )?([0-9.-]+) dB.*/\1:\2\/\3\4/' | tr '\n' ' ' | cut -c1-900; echo
grep -a -E '^\[NG BS\] (RX-Gain|Fremd)' $F/${N}_bs.txt | cut -c1-160 | head -30
# UE-Programm starten, Zeit bis zur Anmeldung
$S/b.sh $UE "systemctl reset-failed hnap-ng-pl 2>/dev/null; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_ng_mac -r ue -d mem --no-rf-enable -g 40 -t -25 --lo-correct --fein; sleep 7; journalctl -u hnap-ng-pl --no-pager -o cat --since -8s | grep -a -E '^\[NG UE\] (bereit|angemeldet|RA-Burst)' | cut -c1-110"
echo "BS nach der Anmeldung: $($S/c4o_bsmess.sh $BS 5 0.1)"
exit 0
