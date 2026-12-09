#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4i_amp_kennlinie.sh NAME L1 L2 ... : Kennlinie eines Sendeverstärkers am UE. BS mit festem kleinem RX-Gain (6 dB) und
# UL-SNR-Soll 60 dB (die Leistungsregelung will immer mehr, das UE bleibt an seiner Sendegrenze). Je Sendegrenze L (dB,
# höchstens -10) das UE-Programm neu starten, 8 s warten, an der BS 12 Rohaufnahmen: stärkste Symbole = Pegel der Bursts.
# Dazu: angemeldet ja/nein, UL-SNR und UL-Stufe an der BS. Rohdaten FDIR/NAME_<L>.txt.gz. Am Ende UE-Programm aus.
# GAIN=<dB> fester RX-Gain der BS (Vorgabe 6). ULLO=<Hz> andere UL-Frequenz (vorher mit UL_LO=<Hz> c4b_hoch.sh hochfahren):
# auf der Flanke des Duplexfilters der BS wirkt der Filter als Dämpfungsglied vor dem BS-Empfänger (434,9 MHz: 10 dB) –
# so lässt sich trennen, ob eine Stauchung im Verstärker des UE oder im Empfänger der BS entsteht.
S=$HNAP_ROOT/ng/funk/werkzeug; F=${FDIR:?}; BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; N=$1; shift
export LC_ALL=C
Q=${ULLO:+--ul-lo $ULLO}
BSARGS="--fein --ul-snr-soll 60 --rx-agc 0 -g ${GAIN:-6} $Q" UET=-60 $S/c2_pl.sh hnap_ng_mac --fein $Q 2>&1 | tail -1 | cut -c1-100
echo "BS RX-Gain $($S/b.sh $BS "cat /sys/bus/iio/devices/iio:device1/in_voltage0_hardwaregain")"
for L in "$@"; do
  case "$L" in -1[0-9]|-[2-8][0-9]) ;; *) echo "abgewiesen: $L"; continue;; esac
  $S/b.sh $UE "systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_ng_mac -r ue -d mem --no-rf-enable -g 40 -t $L --lo-correct --fein $Q; sleep 8"
  $S/b.sh $BS "cd /tmp && rm -f z.txt z.txt.gz; k=0; while [ \$k -lt 12 ]; do k=\$((k+1)); /root/hnap_ng/iqcap -d mem -t 0 -n 8192 c.txt && cat c.txt >> z.txt; done; gzip -f z.txt"
  $S/b.sh -g $BS /tmp/z.txt.gz $F/${N}_${L#-}.txt.gz
  P=$(python3 - $F/${N}_${L#-}.txt.gz <<'PY'
import gzip, sys, numpy as np
p, cur, mx = [], [], 0
def fertig(cur):
    c = np.array(cur, dtype=float); c = c[:, 0] + 1j * c[:, 1]; n = len(c) // 68
    return list((np.abs(c[:n * 68].reshape(n, 68)) ** 2).mean(axis=1)), int(np.abs(np.array(cur)).max())
for l in gzip.open(sys.argv[1], 'rt'):
    if l.startswith('#'):
        if cur: a, m = fertig(cur); p += a; mx = max(mx, m); cur = []
        continue
    a, b = l.split()[:2]; cur.append((int(a), int(b)))
if cur: a, m = fertig(cur); p += a; mx = max(mx, m)
p = np.sort(np.array(p)); db = lambda v: 10 * np.log10(max(v, 1e-9)) - 90.3
print('Burstpegel %6.1f dB (99 %%: %6.1f), Ruhe %6.1f dB, größter Abtastwert %5d' % (db(p[-1]), db(p[int(len(p) * 0.99)]), db(p[len(p) // 4]), mx))
PY
)
  A=$($S/b.sh $UE "journalctl -u hnap-ng-pl --no-pager -o cat --since -2s | grep -a 'UE\] NG ' | tail -1 | grep -ao 'angemeldet EK [0-9]*' | head -1")
  B=$($S/b.sh $BS "journalctl -u hnap-ng-pl --no-pager -o cat --since -3s | grep -a 'BS\] NG ' | tail -1 | grep -ao 'UL gut/falsch/verloren je Stufe [^(]*\|UL SNR [-0-9.]* dB' | tr '\n' ' '")
  echo "Grenze $L dB: $P | ${A:-NICHT angemeldet} | $B"
done
$S/b.sh $UE "systemctl stop hnap-ng-pl 2>/dev/null; echo UE-Programm aus"
exit 0
