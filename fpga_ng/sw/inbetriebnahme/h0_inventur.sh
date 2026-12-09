#!/bin/sh
# h0_inventur.sh - H0 der Inbetriebnahme von HNAP auf dem LibreSDR: Inventur am Board, NUR LESEN
#                  (docs/11 §5 H0, KORREKTURPLAN AP-55 Aufgabe 1; Anleitung sw/inbetriebnahme/ANLEITUNG.md)
#
#   h0_inventur.sh [--dateien]
#
# Laeuft am Board unter /bin/sh (dash oder busybox sh). Vor der Uebertragung (H0) vom Host ueber die Standardeingabe:
#   sshpass -e ssh root@$BOARD 'sh -s' < sw/inbetriebnahme/h0_inventur.sh
# nach der Uebertragung (H1) als /root/hnap/h0_inventur.sh --dateien. Weil die Shell das Skript in H0 aus der
# Standardeingabe liest, bekommt jedes Werkzeug </dev/null: keines darf den Rest des Skripts verbrauchen.
#
# Fuehrt die Befehle aus docs/11:739-743 mit Ausgabe aus und prueft:
#   - /sys/class/fpga_manager/fpga0/state = operating
#   - CONFIG_AD9361=m, CONFIG_CF_AXI_ADC=y, CONFIG_DEVMEM=y, CONFIG_STRICT_DEVMEM nicht gesetzt (docs/11:653-654)
#   - CONFIG_UIO, CONFIG_UIO_PDRV_GENIRQ, CONFIG_TUN, CONFIG_OF_OVERLAY werden nur gemeldet (R7, docs/11:746-747)
#   - fuser /dev/mem meldet keinen Zugreifer
#   - systemctl is-active iiod, tetra-hochlauf, tetra-bsd, tetra-telefon, tetra-web: jeweils 'inactive' oder 'failed',
#     also weder 'active' noch im Uebergang ('activating' z. B. beim Wiederanlauf nach Restart=on-failure, TV2 15:1081)
#     und nicht ohne Antwort (docs/11:726,743). tetra-web ist die Bedienoberflaeche von TETRA (busybox httpd, TV2
#     deploy/services.tsv:21-25,33): sie haengt NICHT am Hochlauf (am_hochlauf nein), bleibt also nach 'systemctl stop
#     tetra-bsd tetra-telefon tetra-hochlauf' aktiv, und ihr Endpunkt control loest 'systemctl start|stop|restart
#     tetra-bsd.service' bzw. 'systemctl restart tetra-hochlauf.service' aus (TV2 sw/webui/tetra_webui.c:1206-1215).
#     Am Geraet ist sie aktiviert und laeuft (TV2 results/2026-11-22_auslieferung_850f9e3/board_192.168.2.156.txt:40).
#   - /root/kernel_modules32/ad9361_drv.ko vorhanden (Ort aus TV2/deploy/tetra_hochlauf.sh:43, sw/hnap_up.sh:51)
#   mit --dateien zusaetzlich (nach H1, uebertrage.sh): /lib/firmware/hnap_libresdr.bit.bin, /root/AD9361_256kSPS.ftr,
#   /root/hnap/{hnap_up.sh,hnapctl,hnap_pl} ausfuehrbar, /etc/systemd/system/{hnap-hochlauf@,hnap-pl@}.service
#
# Exit: 0 = H0 erfuellt, H1 zulaessig; 1 = Befund (die Abhilfe steht am Ende der Ausgabe); 2 = Aufruf.
# Das Skript schreibt keine Datei und aendert nichts am Board; die Ausgabe geht nur auf stdout.
#
# Pruefhaken (nur fuer tb/ap55; am Board leer bzw. Vorgabe):
#   HNAP_WURZEL  Praefix fuer /sys, /proc, /dev/mem, /lib/firmware, /root, /etc
#   HNAP_ZCAT, HNAP_UNAME, HNAP_LSMOD, HNAP_FUSER, HNAP_SYSTEMCTL  Werkzeuge (busybox fuehrt eigene Applets vor PATH
#   aus, KORREKTURPLAN K1; deshalb laufen sie nur ueber diese Variablen)
set -u

W=${HNAP_WURZEL:-}
ZCAT=${HNAP_ZCAT:-zcat}
UNAME=${HNAP_UNAME:-uname}
LSMOD=${HNAP_LSMOD:-lsmod}
FUSER=${HNAP_FUSER:-fuser}
SYSTEMCTL=${HNAP_SYSTEMCTL:-systemctl}

# Dateinamen wie in sw/hnap_up.sh (Vorgaben -b, -f, Modul) und sw/inbetriebnahme/uebertrage.sh (Ziele)
BITSTROM=/lib/firmware/hnap_libresdr.bit.bin
FTR=/root/AD9361_256kSPS.ftr
MODUL=/root/kernel_modules32/ad9361_drv.ko
# Dienste, die mit den sysfs-Schreibvorgaengen bzw. mit /dev/mem konkurrieren (docs/11:726,743; TV2 15:1259), dazu
# tetra-web, die TETRA neu starten kann (TV2 sw/webui/tetra_webui.c:1206-1215)
DIENSTE="iiod tetra-hochlauf tetra-bsd tetra-telefon tetra-web"

DATEIEN=0
case $# in
0) ;;
1) if [ "$1" = --dateien ]; then DATEIEN=1; else echo "h0_inventur: Aufruf: h0_inventur.sh [--dateien]"; exit 2; fi ;;
*) echo "h0_inventur: Aufruf: h0_inventur.sh [--dateien]"; exit 2 ;;
esac

BEFUNDE=0
AB_TETRA=0
AB_IIOD=0
AB_WEB=0
AB_MEM=0
AB_STATE=0
AB_KERNEL=0
AB_DATEIEN=0

meldung() { echo "h0_inventur: $*"; }
befund() { meldung "BEFUND: $*"; BEFUNDE=$((BEFUNDE + 1)); }

meldung "H0 Inventur (nur lesen)$( [ "$DATEIEN" = 1 ] && echo ', mit --dateien')"
_bi=$(cat "$W/proc/sys/kernel/random/boot_id" 2>/dev/null)
_up=$(cat "$W/proc/uptime" 2>/dev/null)
meldung "boot_id ${_bi:-(nicht lesbar)}, uptime ${_up:-(nicht lesbar)} (die Board-Uhr geht falsch, docs/11:505)"

# --- docs/11:739-743, mit Ausgabe --------------------------------------------------------------------------------
echo '$ uname -a'
$UNAME -a </dev/null
echo '$ cat /proc/device-tree/model'
cat "$W/proc/device-tree/model" 2>&1 </dev/null
echo
echo '$ cat /proc/cmdline'
cat "$W/proc/cmdline" 2>&1 </dev/null
echo '$ cat /sys/class/fpga_manager/fpga0/state'
STATE=$(cat "$W/sys/class/fpga_manager/fpga0/state" 2>/dev/null </dev/null)
echo "${STATE:-(nicht lesbar)}"
echo "\$ zcat /proc/config.gz | grep -E 'CONFIG_(UIO|UIO_PDRV_GENIRQ|TUN|OF_OVERLAY|CF_AXI_ADC|AD9361|DEVMEM|STRICT_DEVMEM)[= ]'"
KONFIG=$($ZCAT "$W/proc/config.gz" 2>/dev/null </dev/null)
KONFIG_RC=$?
printf '%s\n' "$KONFIG" | grep -E 'CONFIG_(UIO|UIO_PDRV_GENIRQ|TUN|OF_OVERLAY|CF_AXI_ADC|AD9361|DEVMEM|STRICT_DEVMEM)[= ]'
echo '$ lsmod'
$LSMOD </dev/null
echo "\$ ls /sys/bus/platform/drivers | grep -E 'cf_axi|uio'"
ls "$W/sys/bus/platform/drivers" 2>/dev/null </dev/null | grep -E 'cf_axi|uio'
echo '$ fuser /dev/mem'
FU=$($FUSER "$W/dev/mem" 2>/dev/null </dev/null)
echo "${FU:-(kein Zugreifer)}"
echo "\$ systemctl is-active $DIENSTE"
for _d in $DIENSTE; do
    _z=$($SYSTEMCTL is-active "$_d" 2>/dev/null </dev/null)
    echo "$_d: ${_z:-(keine Antwort)}"
    case "$_z" in
    inactive|failed) ;;
    *)
        befund "Dienst $_d ist '${_z:-(keine Antwort)}', nicht inactive/failed"
        case "$_d" in iiod) AB_IIOD=1 ;; tetra-web) AB_WEB=1 ;; *) AB_TETRA=1 ;; esac ;;
    esac
done

# --- Pruefungen ------------------------------------------------------------------------------------------------------
[ "$STATE" = operating ] || { befund "fpga0/state = '${STATE:-(nicht lesbar)}', nicht operating"; AB_STATE=1; }

# konfig NAME: Wert von CONFIG_NAME nach _kw (y, m, ein Wert oder "nicht gesetzt")
konfig() {
    _kz=$(printf '%s\n' "$KONFIG" | grep -E "^CONFIG_$1=")
    if [ -z "$_kz" ]; then _kw="nicht gesetzt"; else _kw=${_kz#*=}; fi
}
if [ "$KONFIG_RC" != 0 ] || [ -z "$KONFIG" ]; then
    befund "Kernel-Konfiguration $W/proc/config.gz nicht lesbar - CONFIG_AD9361/CF_AXI_ADC/DEVMEM/STRICT_DEVMEM ungeprueft"
    AB_KERNEL=1
else
    for _p in AD9361=m CF_AXI_ADC=y DEVMEM=y; do
        _n=${_p%%=*}
        konfig "$_n"
        if [ "$_kw" = "${_p#*=}" ]; then
            meldung "CONFIG_$_n=$_kw (erwartet ${_p#*=})"
        else
            befund "CONFIG_$_n ist '$_kw', erwartet ${_p#*=} (docs/11:653-654)"
            AB_KERNEL=1
        fi
    done
    konfig STRICT_DEVMEM
    if [ "$_kw" = "nicht gesetzt" ]; then
        meldung "CONFIG_STRICT_DEVMEM nicht gesetzt (erwartet)"
    else
        befund "CONFIG_STRICT_DEVMEM=$_kw - am Geraet belegt ist 'nicht gesetzt' (docs/11:452); -d mem ist so nicht erprobt"
        AB_KERNEL=1
    fi
    for _n in UIO UIO_PDRV_GENIRQ TUN OF_OVERLAY; do
        konfig "$_n"
        meldung "CONFIG_$_n: $_kw (nur gemeldet, R7)"
    done
fi

if [ -n "$FU" ]; then befund "/dev/mem ist belegt (fuser:$FU)"; AB_MEM=1; fi

if [ -f "$W$MODUL" ]; then
    meldung "$MODUL vorhanden"
else
    befund "$MODUL fehlt (TETRA-Erstinstallation E4, TV2 15_BUILD_DEPLOY.md:1260)"
    AB_KERNEL=1
fi

if [ "$DATEIEN" = 1 ]; then
    for _f in "$BITSTROM" "$FTR" /etc/systemd/system/hnap-hochlauf@.service /etc/systemd/system/hnap-pl@.service; do
        if [ -f "$W$_f" ]; then meldung "$_f vorhanden"; else befund "$_f fehlt"; AB_DATEIEN=1; fi
    done
    for _f in /root/hnap/hnap_up.sh /root/hnap/hnapctl /root/hnap/hnap_pl; do
        if [ -f "$W$_f" ] && [ -x "$W$_f" ]; then
            meldung "$_f vorhanden, ausfuehrbar"
        else
            befund "$_f fehlt oder ist nicht ausfuehrbar"
            AB_DATEIEN=1
        fi
    done
fi

if [ "$BEFUNDE" = 0 ]; then
    if [ "$DATEIEN" = 1 ]; then
        meldung "H0 erfuellt, Dateien vollstaendig - weiter mit H1-H10 (systemctl start hnap-hochlauf@bs bzw. @ue)"
    else
        meldung "H0 erfuellt - H1 ist zulaessig (uebertrage.sh am Host)"
    fi
    exit 0
fi
meldung "$BEFUNDE Befund(e) - H1 ist NICHT zulaessig. Abhilfe:"
[ "$AB_WEB" = 0 ] || meldung "  systemctl stop tetra-web   (TETRA-Bedienoberflaeche: ihr Endpunkt control startet tetra-bsd bzw. tetra-hochlauf neu, TV2 sw/webui/tetra_webui.c:1206-1215; anhalten, nicht deaktivieren - der Neustart in H12 bringt sie zurueck)"
[ "$AB_TETRA" = 0 ] || meldung "  systemctl stop tetra-bsd tetra-telefon tetra-hochlauf   (anhalten, nicht deaktivieren; docs/11:726)"
[ "$AB_IIOD" = 0 ] || meldung "  systemctl stop iiod   (IIO-Daemon konkurriert mit den sysfs-Schreibvorgaengen, TV2 15:1259)"
[ "$AB_MEM" = 0 ] || meldung "  Zugreifer auf /dev/mem beenden (fuser -v /dev/mem zeigt sie); danach h0_inventur.sh erneut"
[ "$AB_STATE" = 0 ] || meldung "  kein geladener Bitstrom: reboot (tetra-hochlauf laedt TETRA, docs/11:874), dann H0 erneut"
[ "$AB_KERNEL" = 0 ] || meldung "  Abbild passt nicht zur Voraussetzung (docs/11 §3.9): HNAP hier nicht starten, Befund melden"
[ "$AB_DATEIEN" = 0 ] || meldung "  uebertrage.sh am Host ausfuehren (H1), dann h0_inventur.sh --dateien erneut"
exit 1
