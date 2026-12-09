#!/bin/bash
# abgleich_lesen.sh [BOARD] : Stand des Senderabgleichs (TX-Quadraturabgleich) im AD9361 lesen - nur lesend.
#   Register nach ad9361_regs.h (ADI-Linux 2021_R2): 0x0A7 Status TX1 (Bit1 LO konvergiert, Bit0 SSB konvergiert,
#   Bit7..2 Zähler), 0x08E..0x093 Korrektur Ausgang 1 (Phase, Verstärkung, -, -, Offset I, Offset Q), 0x096..0x09B
#   dasselbe für Ausgang 2, 0x0A0 NCO/Phase, 0x0A1 Steuerung, 0x0A9 Zähler, 0x0AA Verstärkungsindex, 0x0AC Dämpfung beim
#   Abgleich, 0x073/0x074 Dämpfung TX1, 0x016 laufende Abgleiche. Ausgabe eine Zeile "reg=wert ...".
B=${1:-192.168.2.156}
W=$(dirname "$(readlink -f "$0")")/../werkzeug
$W/b.sh $B 'D=""; for d in /sys/kernel/debug/iio/iio:device*; do [ "$(cat /sys/bus/iio/devices/$(basename $d)/name 2>/dev/null)" = ad9361-phy ] && D=$d; done
[ -n "$D" ] || { echo "kein ad9361-phy"; exit 1; }
z=""; for r in 0x016 0x073 0x074 0x08E 0x08F 0x092 0x093 0x096 0x097 0x09A 0x09B 0x09F 0x0A0 0x0A1 0x0A7 0x0A9 0x0AA 0x0AC 0x0AE; do
  echo $r > $D/direct_reg_access; z="$z $r=$(cat $D/direct_reg_access)"; done
P=/sys/bus/iio/devices/$(basename $D); echo "port=$(cat $P/out_voltage0_rf_port_select) tx1=$(cat $P/out_voltage0_hardwaregain | cut -d. -f1) rx_bw=$(cat $P/in_voltage_rf_bandwidth) tx_bw=$(cat $P/out_voltage_rf_bandwidth) rates=[$(cat $P/tx_path_rates)]$z"'
