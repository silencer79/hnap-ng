#!/bin/sh
# hnap_up.sh - Hochlauf HNAP auf dem LibreSDR mit PL-PHY nach der erprobten TETRA-Folge B1-B12
#              (TV2/deploy/tetra_hochlauf.sh, docs/11 §5 H1-H10, KORREKTURPLAN AP-54)
#
#   hnap_up.sh start -r bs|ue [-b NAME] [-f FTR] [--dl-lo HZ] [--ul-lo HZ] [-g RX_DB] [-t TX1_DB]
#                    [--vcxo WERT] [--dac-sync] [-d mem|/dev/uioN]
#   hnap_up.sh stopp [-d mem|/dev/uioN]
#
# Vorgaben: -b hnap_libresdr.bit.bin (in /lib/firmware), -f /root/AD9361_256kSPS.ftr, DL 439700000, UL 434900000,
# -g 40, -t -60, ohne --vcxo, -d mem. Wertebereiche: RX -1 ... 73 dB, TX1 -89 ... 0 dB, VCXO 0 ... 255 (DAC5311,
# 8 bit), LO nur Ziffern (Hz). BS: RX-LO = UL, TX-LO = DL; UE: RX-LO = DL, TX-LO = UL.
#
# Folge von start (docs/11 §5; in Klammern der TETRA-Schritt aus tetra_hochlauf.sh:216-239):
#   H1   Laden #1 (B1): fuser /dev/mem leer, flags <- 0, firmware <- NAME, 2 s, state = operating,
#        hnapctl rd ID = 0x484e4150 (HNAP-Zusatz)
#   H2   Treiber idempotent (B2): nur ohne ad9361-phy insmod, udevadm settle, spidev loesen, binden, 3 s, settle;
#        ein gebundener Treiber wird nie geloest
#   H3   TX1 und TX2 auf -89 dB mit Ruecklesen (B3); danach Messpunkt M2 (dmesg, hnapctl adi-dump)
#   H4   Konfiguration #1 (B4): FIR zuerst (Reihenfolge-Falle D07 §5.5), dann Rate, RX-LO, TX-LO, Verstaerkung
#        manuell, RX-Verstaerkung, RX-/TX-Bandbreite, ensm, calib; jeder Wert zurueckgelesen; Messpunkt M3
#   H5   Laden #2 (B5); kein erneutes Binden
#   H6   TX1/TX2 auf -89 dB und Konfiguration #2 wie H4 (B6); M3; Messpunkt M2b (hnapctl adi-dump)
#   H7   ADI-Kerne: hnapctl adi-setup [--dac-sync] (B8/B7)
#   H8   VCXO nur mit --vcxo (B9): DAC5311-Rahmen WERT<<6 ueber GPIO 1011/1012/1013
#   H9   Gesundheitsgatter: hnapctl gesund 85899 9 3000 100 (B11)
#   H10  TX1 auf den Betriebspegel, TX2 auf -89 dB (B12); hnapctl rf on
# Den Dienst hnap_pl startet danach die systemd-Einheit (H11/B13, AP-55); "stopp" ist ihr ExecStop.
#
# Abbruchkodes (wie TETRA, TV2 docs/spec/01_PLATFORM.md:862-865): 2 Aufruf, 3 Laden/flags/firmware/ID,
# 4 Konfiguration/Datei/Wertebereich, 5 insmod, 6 kein ad9361-phy, 7 Schreiben/Ruecklesen/FIR/ADI/rf on, 8 VCXO,
# 9 /dev/mem belegt, 10 Gesundheitsgatter. Jeder Abbruch setzt vorher TX1 und TX2 auf -89 dB, sofern ad9361-phy
# existiert.
#
# Regeln (TV2 docs/spec/15_BUILD_DEPLOY.md:1014-1027): Treiberattribute nur per direktem sysfs-Schreibvorgang, nie
# mit dem Attribut-Werkzeug der IIO-Bibliothek; kein Schreibvorgang am Ende einer Pipeline. Register der PL und der
# ADI-Kerne fasst nur hnapctl an (AP-51); dieses Skript enthaelt keine Adresse.
#
# Pruefhaken (nur fuer tb/ap54; am Board leer bzw. Vorgabe, wie tetra_hochlauf.sh:30-40):
#   HNAP_WURZEL  Praefix fuer /sys, /dev/mem, /lib/firmware, /root, /proc
#   HNAP_BIN     Verzeichnis mit hnapctl (Vorgabe: Verzeichnis dieses Skripts)
#   HNAP_SCHLAF, HNAP_MODUL, HNAP_INSMOD, HNAP_LSMOD, HNAP_UDEVADM, HNAP_FUSER, HNAP_DMESG
# Die Werkzeuge laufen nur ueber diese Variablen, weil busybox eigene Applets vor PATH ausfuehrt.
# Die Dauer eines Schreibvorgangs kommt aus /proc/uptime (busybox kennt kein %N).
# HNAP_UP_BIBLIOTHEK=1: das Skript definiert nur Variablen und Funktionen und fuehrt nichts aus.
set -u

W=${HNAP_WURZEL:-}
BIN=${HNAP_BIN:-}
SCHLAF=${HNAP_SCHLAF:-sleep}
# Ort aus der TETRA-Erstinstallation (tetra_hochlauf.sh:43)
MODUL=${HNAP_MODUL:-$W/root/kernel_modules32/ad9361_drv.ko}
INSMOD=${HNAP_INSMOD:-insmod}
LSMOD=${HNAP_LSMOD:-lsmod}
UDEVADM=${HNAP_UDEVADM:-udevadm}
FUSER=${HNAP_FUSER:-fuser}
DMESG=${HNAP_DMESG:-dmesg}

FPGA=$W/sys/class/fpga_manager/fpga0
# DAC5311 des VCTCXO: GPIO 1011 CS (aktiv low), 1012 Takt, 1013 Daten (tetra_hochlauf.sh:44-49; EMIO 51-53, AP-42)
GPIO=$W/sys/class/gpio
GPIO_CS=1011
GPIO_CLK=1012
GPIO_DIN=1013
# Rueckleseabstand der Frequenzen (tetra_hochlauf.sh:50-53): Rate -1 Hz, LO -2 Hz gemessen
FREQ_TOLERANZ_HZ=100
# Anfangs- und Stummpegel beider Sendekanaele (TV2 01_PLATFORM.md:796, :2190; sw/pl_radio.h PL_TXGAIN_MIN)
TX_STUMM=-89
# hnapctl rd ID gibt "0x%08x" aus (sw/tools/hnapctl.c); Wert HNAP_ID_RESET (sw/hnap_regs.h:60)
HNAP_ID=0x484e4150
# Rate 8 x 256 kS/s und RF-Bandbreiten der FIR-Datei (sw/pl_radio.h PL_RADIO_*; AD9361_256kSPS.ftr:9-10)
RATE=2048000
BW_RX=1703632
BW_TX=1701126
# Gesundheitsgatter (hnapctl gesund SOLL TOL FRIST_MS RASTER_MS): STAT_LCLK_HZ 85 899 je Tor bei 8,192 MHz
# (ARCHITEKTUR.md:361), Toleranz 9 wie check-clk im alten Skript, Frist 3000 ms, Raster 100 ms (TV2 01_PLATFORM.md:804)
GESUND="85899 9 3000 100"

# Vorgaben der Optionen
ROLLE=""
BIT=hnap_libresdr.bit.bin
FTR=$W/root/AD9361_256kSPS.ftr
DL_LO=439700000
UL_LO=434900000
RXGAIN=40
TX1=-60
VCXO=""
VCXO_AN=0
DACSYNC=""
DEV=mem
RX_LO=""
TX_LO=""
IIO=""

meldung() { echo "hnap_up: $*"; }

# ad9361-phy suchen (tetra_hochlauf.sh:57-66); setzt IIO
finde_iio() {
    IIO=""
    for _fi_d in "$W"/sys/bus/iio/devices/iio:device*; do
        [ -f "$_fi_d/name" ] || continue
        if [ "$(cat "$_fi_d/name")" = ad9361-phy ]; then IIO=$_fi_d; return 0; fi
    done
    return 1
}

# Beide Sendekanaele auf -89 dB, ohne Ruecklesen; ohne ad9361-phy nichts (tetra_hochlauf.sh:68-76).
# TX2 wirkt auf diesem Board (docs/11 F5).
stumm() {
    finde_iio || return 0
    echo "$TX_STUMM" > "$IIO/out_voltage0_hardwaregain"
    echo "$TX_STUMM" > "$IIO/out_voltage1_hardwaregain"
}

# abbruch SCHRITT TEXT KODE (tetra_hochlauf.sh:78-82)
abbruch() {
    meldung "ABBRUCH $1: $2"
    stumm
    exit "$3"
}

# pruefe ART SOLL IST: 0 = gleich. text/zahl genau; dB ganzzahliger Anteil; freq nur Ziffern, |ist - soll| <= 100 Hz
# (tetra_hochlauf.sh:113-127). Die Ziffernpruefung kommt vor jeder Rechnung; fuehrende Nullen und mehr als 15
# Stellen gelten als Abweichung, damit die Shell-Arithmetik nie scheitert.
pruefe() {
    case "$1" in
    text|zahl) [ "$3" = "$2" ] ;;
    dB) [ "${3%%.*}" = "$2" ] ;;
    freq)
        case "$3" in ""|*[!0-9]*|0?*|????????????????*) return 1 ;; esac
        case "$2" in ""|*[!0-9]*|0?*|????????????????*) return 1 ;; esac
        if [ "$3" -gt "$2" ]; then _pr_ab=$(( $3 - $2 )); else _pr_ab=$(( $2 - $3 )); fi
        [ "$_pr_ab" -le "$FREQ_TOLERANZ_HZ" ] ;;
    *) return 1 ;;
    esac
}

# uhr: $W/proc/uptime in Hundertstelsekunden nach _cs, sonst "?"
uhr() {
    _cs="?"
    _u=""
    read -r _u _u_rest 2>/dev/null < "$W/proc/uptime" || return 0
    case "$_u" in [0-9]*.[0-9][0-9]) ;; *) return 0 ;; esac
    _u_s=${_u%.*}
    _u_h=${_u#*.}
    case "$_u_s$_u_h" in *[!0-9]*|????????????????*) return 0 ;; esac
    while :; do case "$_u_s" in 0?*) _u_s=${_u_s#0} ;; *) break ;; esac; done
    _u_h=${_u_h#0}
    _cs=$(( _u_s * 100 + _u_h ))
}

# setze ATTR SOLL ART SCHRITT: direkt schreiben, Dauer messen, zuruecklesen, pruefen (tetra_hochlauf.sh:115-128)
setze() {
    uhr; _se_t0=$_cs
    echo "$2" > "$IIO/$1" || abbruch "$4" "Schreiben $1 <- $2 scheiterte" 7
    uhr; _se_t1=$_cs
    _se_ist=$(cat "$IIO/$1" 2>/dev/null)
    _se_dauer="?"
    if [ "$_se_t0" != "?" ] && [ "$_se_t1" != "?" ] && [ "$_se_t1" -ge "$_se_t0" ]; then
        _se_dd=$(( _se_t1 - _se_t0 ))
        _se_dauer=$(( _se_dd / 100 )).$(( _se_dd % 100 / 10 ))$(( _se_dd % 10 ))
    fi
    meldung "$4: $1 <- $2  liest ${_se_ist:-(leer)}  $_se_dauer s"
    pruefe "$3" "$2" "$_se_ist" || abbruch "$4" "Ruecklesen $1: soll $2, ist ${_se_ist:-(leer)}" 7
}

# lade SCHRITT: ein Ladevorgang (tetra_hochlauf.sh:131-142), danach die ID-Pruefung (HNAP-Zusatz; die Register sind
# schon vor dem Treiber lesbar, scratch/abgleich/tetra-deploy-linux.md:316)
lade() {
    meldung "$1: Ladevorgang $BIT"
    _la_fu=$($FUSER "$W/dev/mem" 2>/dev/null)
    [ -z "$_la_fu" ] || abbruch "$1" "anderer Zugreifer auf /dev/mem: $_la_fu" 9
    echo 0 > "$FPGA/flags" || abbruch "$1" "flags nicht schreibbar" 3
    echo "$BIT" > "$FPGA/firmware" || abbruch "$1" "Ladevorgang abgewiesen" 3
    $SCHLAF 2
    _la_st=$(cat "$FPGA/state" 2>/dev/null)
    [ "$_la_st" = operating ] || abbruch "$1" "state=${_la_st:-(leer)}, nicht operating" 3
    _la_id=$("$BIN/hnapctl" -d "$DEV" rd ID)
    [ "$_la_id" = "$HNAP_ID" ] || abbruch "$1" "hnapctl rd ID liefert ${_la_id:-(nichts)} statt $HNAP_ID" 3
    meldung "$1: state=operating, ID $_la_id"
}

# treiber: H2 (tetra_hochlauf.sh:145-164) - idempotent, Erfolg nur an ad9361-phy gemessen
treiber() {
    if finde_iio; then
        meldung "H2: ad9361-phy vorhanden ($IIO) - kein erneutes Binden"
    else
        $LSMOD | grep -q '^ad9361_drv ' || $INSMOD "$MODUL" || abbruch H2 "insmod $MODUL" 5
        $UDEVADM settle --timeout=5
        echo "" > "$W/sys/bus/spi/devices/spi0.0/driver_override" 2>/dev/null
        echo spi0.0 > "$W/sys/bus/spi/drivers/spidev/unbind" 2>/dev/null
        $SCHLAF 0.5
        # insmod bindet spi0.0 selbst, der Bind endet dann mit ENODEV (F12 des TETRA-Erstkontakts); entscheidend
        # ist, ob ad9361-phy danach da ist
        echo spi0.0 > "$W/sys/bus/spi/drivers/ad9361/bind" 2>/dev/null \
            || meldung "H2: bind spi0.0 abgewiesen (F12: insmod bindet selbst)"
        $SCHLAF 3
        $UDEVADM settle --timeout=5
        finde_iio || abbruch H2 "kein ad9361-phy nach dem Binden" 6
        meldung "H2: gebunden, $IIO"
    fi
}

# daempfe SCHRITT: TX1 und TX2 auf -89 dB mit Ruecklesen (tetra_hochlauf.sh:166-169)
daempfe() {
    setze out_voltage0_hardwaregain "$TX_STUMM" dB "$1"
    setze out_voltage1_hardwaregain "$TX_STUMM" dB "$1"
}

# konfiguriere SCHRITT: FIR vor der Rate (D07 §5.5), dann wie tetra_hochlauf.sh:172-183 (ohne RX2-Regelart)
konfiguriere() {
    cat "$FTR" > "$IIO/filter_fir_config" \
        || abbruch "$1" "FIR $FTR nach filter_fir_config abgewiesen" 7
    meldung "$1: filter_fir_config <- $FTR"
    setze in_out_voltage_filter_fir_en    1            zahl "$1"
    setze in_voltage_sampling_frequency   "$RATE"      freq "$1"
    setze out_altvoltage0_RX_LO_frequency "$RX_LO"     freq "$1"
    setze out_altvoltage1_TX_LO_frequency "$TX_LO"     freq "$1"
    setze in_voltage0_gain_control_mode   manual       text "$1"
    setze in_voltage0_hardwaregain        "$RXGAIN"    dB   "$1"
    setze in_voltage_rf_bandwidth         "$BW_RX"     zahl "$1"
    setze out_voltage_rf_bandwidth        "$BW_TX"     zahl "$1"
    setze ensm_mode                       fdd          text "$1"
    setze calib_mode                      auto         text "$1"
}

# Messpunkte: nur lesen, Ausgabe auf stdout, nie ein Abbruchgrund (docs/11 §5, M2/M3; R1, R4)
messpunkt_m2() {
    meldung "M2: dmesg nach dem Binden (ad9361|cf_axi|SAMPL|Tuning, letzte 15 Zeilen)"
    $DMESG | grep -E 'ad9361|cf_axi|SAMPL|Tuning' | tail -15
    meldung "M2: ADI-Kerne vor den eigenen Schreibvorgaengen (hnapctl adi-dump)"
    "$BIN/hnapctl" -d "$DEV" adi-dump || meldung "M2: hnapctl adi-dump Kode $?"
}

messpunkt_m3() {
    meldung "M3 $1: rx_path_rates $(cat "$IIO/rx_path_rates" 2>/dev/null)"
    meldung "M3 $1: tx_path_rates $(cat "$IIO/tx_path_rates" 2>/dev/null)"
    meldung "M3 $1: dmesg (letzte 5 Zeilen)"
    $DMESG | tail -5
}

messpunkt_m2b() {
    meldung "M2b: ADI-Kerne nach Laden #2, vor adi-setup (hnapctl adi-dump)"
    "$BIN/hnapctl" -d "$DEV" adi-dump || meldung "M2b: hnapctl adi-dump Kode $?"
}

# vcxo: H8 (tetra_hochlauf.sh:186-214) - DAC5311: CS low, 16 Bit MSB zuerst, Uebernahme mit der steigenden Flanke,
# CS high; Rahmen = WERT << 6. xo_correction wird nur gelesen und gemeldet (HNAP kennt keinen Sollwert).
vcxo() {
    for _vx_g in $GPIO_CS $GPIO_CLK $GPIO_DIN; do
        [ -d "$GPIO/gpio$_vx_g" ] || echo "$_vx_g" > "$GPIO/export" \
            || abbruch H8 "GPIO $_vx_g nicht exportierbar" 8
        echo out > "$GPIO/gpio$_vx_g/direction" || abbruch H8 "GPIO $_vx_g nicht auf Ausgang" 8
    done
    _vx_rahmen=$(( VCXO << 6 ))
    echo 1 > "$GPIO/gpio$GPIO_CS/value"
    echo 0 > "$GPIO/gpio$GPIO_CLK/value"
    echo 0 > "$GPIO/gpio$GPIO_DIN/value"
    echo 0 > "$GPIO/gpio$GPIO_CS/value"
    for _vx_bit in 15 14 13 12 11 10 9 8 7 6 5 4 3 2 1 0; do
        echo $(( (_vx_rahmen >> _vx_bit) & 1 )) > "$GPIO/gpio$GPIO_DIN/value"
        echo 1 > "$GPIO/gpio$GPIO_CLK/value"
        echo 0 > "$GPIO/gpio$GPIO_CLK/value"
    done
    echo 1 > "$GPIO/gpio$GPIO_CS/value"
    meldung "H8: DAC5311 = $VCXO (Rahmen $(printf '0x%04X' "$_vx_rahmen"))"
    _vx_xo=$(cat "$IIO/xo_correction" 2>/dev/null)
    meldung "H8: xo_correction = ${_vx_xo:-(nicht lesbar)} (nur gelesen)"
}

# optionen BEFEHL ARGUMENTE...: Aufruffehler -> 2
optionen() {
    _op_bef=$1
    shift
    while [ $# -gt 0 ]; do
        case "$1" in
        --dac-sync)
            [ "$_op_bef" = start ] || abbruch Aufruf "Option $1 gibt es nur bei start" 2
            DACSYNC=--dac-sync
            shift ;;
        -r|-b|-f|--dl-lo|--ul-lo|-g|-t|--vcxo|-d)
            [ $# -ge 2 ] || abbruch Aufruf "Option $1 ohne Wert" 2
            [ "$_op_bef" = start ] || [ "$1" = -d ] || abbruch Aufruf "Option $1 gibt es nur bei start" 2
            case "$1" in
            -r) ROLLE=$2 ;;
            -b) BIT=$2 ;;
            -f) FTR=$2 ;;
            --dl-lo) DL_LO=$2 ;;
            --ul-lo) UL_LO=$2 ;;
            -g) RXGAIN=$2 ;;
            -t) TX1=$2 ;;
            --vcxo) VCXO=$2; VCXO_AN=1 ;;
            -d) DEV=$2 ;;
            esac
            shift 2 ;;
        *) abbruch Aufruf "unbekannte Option $1" 2 ;;
        esac
    done
    case "$DEV" in
    mem|/dev/uio[0-9]|/dev/uio[0-9][0-9]) ;;
    *) abbruch Vorpruefung "-d $DEV: nur mem oder /dev/uioN" 4 ;;
    esac
}

# start: H1-H10 (tetra_hochlauf.sh:216-239)
start() {
    optionen start "$@"
    case "$ROLLE" in
    bs|ue) ;;
    "") abbruch Aufruf "-r bs|ue fehlt" 2 ;;
    *) abbruch Aufruf "-r $ROLLE: nur bs oder ue" 2 ;;
    esac
    # Wertebereiche per Muster, vor jeder Rechnung (sw/pl_radio.h PL_RXGAIN_*/PL_TXGAIN_*; DAC5311 8 bit)
    case "$RXGAIN" in
    -1|[0-9]|[1-6][0-9]|7[0-3]) ;;
    *) abbruch Vorpruefung "-g $RXGAIN: RX-Verstaerkung -1 ... 73 dB" 4 ;;
    esac
    case "$TX1" in
    0|-[1-9]|-[1-7][0-9]|-8[0-9]) ;;
    *) abbruch Vorpruefung "-t $TX1: TX1 -89 ... 0 dB" 4 ;;
    esac
    if [ "$VCXO_AN" = 1 ]; then
        case "$VCXO" in
        [0-9]|[1-9][0-9]|1[0-9][0-9]|2[0-4][0-9]|25[0-5]) ;;
        *) abbruch Vorpruefung "--vcxo $VCXO: 0 ... 255" 4 ;;
        esac
    fi
    for _st_lo in "$DL_LO" "$UL_LO"; do
        case "$_st_lo" in
        ""|*[!0-9]*|0*|???????????*) abbruch Vorpruefung "LO '$_st_lo': nur Ziffern in Hz, ohne fuehrende Null, hoechstens 10 Stellen" 4 ;;
        esac
    done
    if [ "$ROLLE" = bs ]; then RX_LO=$UL_LO; TX_LO=$DL_LO; else RX_LO=$DL_LO; TX_LO=$UL_LO; fi
    [ -f "$W/lib/firmware/$BIT" ] || abbruch Vorpruefung "Bitstrom $W/lib/firmware/$BIT fehlt" 4
    [ -f "$FTR" ] || abbruch Vorpruefung "FIR-Datei $FTR fehlt" 4
    [ -x "$BIN/hnapctl" ] || abbruch Vorpruefung "hnapctl fehlt in $BIN" 4
    meldung "Hochlauf -r $ROLLE: RX-LO $RX_LO, TX-LO $TX_LO, RX $RXGAIN dB, TX1 $TX1 dB, Bitstrom $BIT, FIR $FTR, -d $DEV"

    lade H1
    treiber
    daempfe H3
    messpunkt_m2
    konfiguriere H4
    messpunkt_m3 H4
    lade H5
    finde_iio || abbruch H6 "kein ad9361-phy nach dem zweiten Ladevorgang" 6
    daempfe H6
    konfiguriere H6
    messpunkt_m3 H6
    messpunkt_m2b
    "$BIN/hnapctl" -d "$DEV" adi-setup $DACSYNC || abbruch H7 "hnapctl adi-setup: Kode $?" 7
    if [ "$VCXO_AN" = 1 ]; then vcxo; fi
    "$BIN/hnapctl" -d "$DEV" gesund $GESUND || abbruch H9 "Gesundheitsgatter nicht erfuellt (Kode $?)" 10
    # H10: nur TX1 auf den Betriebspegel, TX2 bleibt auf -89 dB (tetra_hochlauf.sh:234-237)
    setze out_voltage0_hardwaregain "$TX1" dB H10
    setze out_voltage1_hardwaregain "$TX_STUMM" dB H10
    "$BIN/hnapctl" -d "$DEV" rf on || abbruch H10 "hnapctl rf on: Kode $?" 7
    meldung "Hochlauf fertig: TX1 $TX1 dB, TX2 $TX_STUMM dB, CTRL.rf_enable = 1; weiter mit dem Dienst hnap_pl (H11)"
    exit 0
}

# stopp: ExecStop (tetra_hochlauf.sh:241-247). Erst stumm (Fehler ignoriert), dann - nur bei geladenem HNAP-Bitstrom -
# CTRL <- 0, denn SIGKILL laesst das Sendebit stehen (docs/11:502-503). Immer Exit 0, ausser bei einem Aufruffehler.
stopp() {
    optionen stopp "$@"
    stumm
    _sp_st=$(cat "$FPGA/state" 2>/dev/null)
    if [ "$_sp_st" = operating ]; then
        _sp_id=$("$BIN/hnapctl" -d "$DEV" rd ID 2>/dev/null)
        if [ "$_sp_id" = "$HNAP_ID" ]; then
            if "$BIN/hnapctl" -d "$DEV" wr CTRL 0; then
                meldung "stopp: CTRL <- 0 (rf_enable aus)"
            else
                meldung "stopp: hnapctl wr CTRL 0 Kode $?"
            fi
        else
            meldung "stopp: ID ${_sp_id:-(keine)} statt $HNAP_ID - CTRL nicht angefasst"
        fi
    else
        meldung "stopp: state=${_sp_st:-(leer)} - PL nicht angefasst"
    fi
    meldung "gestoppt: TX1/TX2 $TX_STUMM dB"
    exit 0
}

haupt() {
    if [ -z "$BIN" ]; then
        case "$0" in */*) _ha_hier=${0%/*} ;; *) _ha_hier=. ;; esac
        BIN=$(cd "$_ha_hier" 2>/dev/null && pwd) || BIN=$_ha_hier
    fi
    case "${1:-}" in
    start) shift; start "$@" ;;
    stopp) shift; stopp "$@" ;;
    "") abbruch Aufruf "Befehl fehlt - Aufruf: hnap_up.sh start -r bs|ue [Optionen] | stopp [-d mem|/dev/uioN]" 2 ;;
    *) abbruch Aufruf "unbekannter Befehl $1 - Aufruf: hnap_up.sh start -r bs|ue [Optionen] | stopp [-d mem|/dev/uioN]" 2 ;;
    esac
}

[ "${HNAP_UP_BIBLIOTHEK:-0}" = 1 ] || haupt "$@"
