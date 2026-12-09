#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4o_bsmess.sh BOARD N [ABSTAND_S] : Roadmap Schritt 5, Daten. N Lesungen am Funkbaustein des Boards (nur lesen):
# Breitbandpegel in_voltage0_rssi (dB), eingestellter RX-Gain, Register 0x2B8 (Übersteuerungsmelder RX1) und 0x05E.
# Ausgabe je Lesung eine Zeile; am Ende kleinster/größter Pegel und die vorkommenden Registerwerte.
S=$HNAP_ROOT/ng/funk/werkzeug
B=$1; N=${2:-20}; A=${3:-0.2}
$S/b.sh $B "P=/sys/bus/iio/devices/iio:device1; D=/sys/kernel/debug/iio/iio:device1/direct_reg_access; for i in \$(seq $N); do r=\$(cat \$P/in_voltage0_rssi); g=\$(cat \$P/in_voltage0_hardwaregain); echo 0x2B8 > \$D; a=\$(cat \$D); echo 0x05E > \$D; b=\$(cat \$D); echo \"\$r | \$g | \$a \$b\"; sleep $A; done" |
  awk -F'|' '{split($1, r, " "); v = r[1] + 0; if (NR == 1 || v < mn) mn = v; if (NR == 1 || v > mx) mx = v; s += v; g[$2]++; f[$3]++}
             END {printf "rssi %.2f … %.2f dB (Mittel %.2f, n=%d) | Gain", mn, mx, s / NR, NR; for (k in g) printf " [%s] x%d", k, g[k]; printf " | 0x2B8 0x05E:"; for (k in f) printf " [%s] x%d", k, f[k]; print ""}'
