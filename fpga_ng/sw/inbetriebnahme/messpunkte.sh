#!/bin/sh
# messpunkte.sh - Messpunkte M1, M2, M3 und M6 der Inbetriebnahme am Board erfassen, NUR LESEN
#                 (docs/11 §5 Messpunkte :877-887, KORREKTURPLAN AP-55 Aufgabe 2; Anleitung ANLEITUNG.md)
#
#   messpunkte.sh DATEI
#
# Haengt an DATEI einen Block an (DATEI wird angelegt, wenn sie fehlt; sonst nichts ueberschrieben):
#   Kopf  boot_id (/proc/sys/kernel/random/boot_id) und uptime - die Board-Uhr geht falsch (docs/11:505), die
#         Zeit der Messung schreibt der Host dazu
#   M1    hnapctl -d mem status; hnapctl -d mem check-clk 85899 9 (STAT_LCLK_HZ, STAT_STROBE; docs/11:844,848)
#   M2    hnapctl -d mem adi-dump; dmesg | grep -E 'ad9361|cf_axi|SAMPL|Tuning' (docs/11:779,882)
#   M3    in_voltage_sampling_frequency, rx_path_rates, tx_path_rates, out_altvoltage0_RX_LO_frequency,
#         out_altvoltage1_TX_LO_frequency, xo_correction des ad9361-phy (docs/11:797-798,883)
#   M6    hnapctl -d mem rd CNT_LATE; hnapctl -d mem rd CNT_COMMIT_DROP (docs/11:886)
# Benutzt werden nur hnapctl-Unterbefehle, die nicht schreiben: status, check-clk, adi-dump, rd (sw/tools/hnapctl.c).
# Ein Fehlschlag eines Befehls bricht nicht ab; sein Kode steht im Block.
#
# Exit: 0 = alle Befehle mit Kode 0; 1 = mindestens ein Befehl mit Kode != 0 bzw. kein ad9361-phy (Block trotzdem
#       vollstaendig); 2 = Aufruf (DATEI fehlt oder ist nicht beschreibbar).
#
# Pruefhaken (nur fuer tb/ap55; am Board leer bzw. Vorgabe):
#   HNAP_WURZEL  Praefix fuer /sys und /proc
#   HNAP_BIN     Verzeichnis mit hnapctl (Vorgabe: Verzeichnis dieses Skripts, am Board /root/hnap)
#   HNAP_DMESG   dmesg (busybox fuehrt eigene Applets vor PATH aus, KORREKTURPLAN K1)
set -u

W=${HNAP_WURZEL:-}
BIN=${HNAP_BIN:-}
DMESG=${HNAP_DMESG:-dmesg}
# Takt-Soll und Toleranz wie das Gesundheitsgatter in sw/hnap_up.sh (GESUND, erste beiden Werte; docs/11:844)
CLK_SOLL=85899
CLK_TOL=9

if [ $# -ne 1 ] || [ -z "$1" ]; then
    echo "messpunkte: Aufruf: messpunkte.sh DATEI"
    exit 2
fi
DATEI=$1
# true statt ':' - ein Umleitungsfehler an einer Spezial-Builtin wie ':' beendet busybox sh sofort (POSIX 2.8.1)
if ! { true >> "$DATEI"; } 2>/dev/null; then
    echo "messpunkte: $DATEI ist nicht beschreibbar"
    exit 2
fi
if [ -z "$BIN" ]; then
    case "$0" in */*) _hier=${0%/*} ;; *) _hier=. ;; esac
    BIN=$(cd "$_hier" 2>/dev/null && pwd) || BIN=$_hier
fi

RC=0

# befehl TITEL KOMMANDO...: Titel, Ausgabe und Kode in den Block
befehl() {
    _bt=$1
    shift
    echo "--- $_bt ---"
    "$@" 2>&1
    _bk=$?
    echo "(Kode $_bk)"
    [ "$_bk" = 0 ] || RC=1
}

hnapctl() {
    "$BIN/hnapctl" -d mem "$@"
}

# ad9361-phy suchen (wie finde_iio in sw/hnap_up.sh)
IIO=""
for _d in "$W"/sys/bus/iio/devices/iio:device*; do
    [ -f "$_d/name" ] || continue
    if [ "$(cat "$_d/name")" = ad9361-phy ]; then IIO=$_d; break; fi
done

{
    echo "=== messpunkte.sh ==="
    echo "boot_id $(cat "$W/proc/sys/kernel/random/boot_id" 2>/dev/null)"
    echo "uptime $(cat "$W/proc/uptime" 2>/dev/null)"
    befehl "M1: hnapctl -d mem status" hnapctl status
    befehl "M1: hnapctl -d mem check-clk $CLK_SOLL $CLK_TOL" hnapctl check-clk "$CLK_SOLL" "$CLK_TOL"
    befehl "M2: hnapctl -d mem adi-dump" hnapctl adi-dump
    echo "--- M2: dmesg | grep -E 'ad9361|cf_axi|SAMPL|Tuning' ---"
    $DMESG 2>&1 | grep -E 'ad9361|cf_axi|SAMPL|Tuning'
    echo "--- M3: ad9361-phy ${IIO:-(nicht gefunden)} ---"
    if [ -n "$IIO" ]; then
        for _a in in_voltage_sampling_frequency rx_path_rates tx_path_rates out_altvoltage0_RX_LO_frequency \
                  out_altvoltage1_TX_LO_frequency xo_correction; do
            _v=$(cat "$IIO/$_a" 2>/dev/null) || { _v="(nicht lesbar)"; RC=1; }
            echo "$_a = $_v"
        done
    else
        echo "kein ad9361-phy unter /sys/bus/iio/devices"
        RC=1
    fi
    befehl "M6: hnapctl -d mem rd CNT_LATE" hnapctl rd CNT_LATE
    befehl "M6: hnapctl -d mem rd CNT_COMMIT_DROP" hnapctl rd CNT_COMMIT_DROP
    echo "=== Ende messpunkte.sh, Kode $RC ==="
} >> "$DATEI"

echo "messpunkte: Block an $DATEI angehaengt, Kode $RC"
exit "$RC"
