#!/bin/sh
# uebertrage.sh - H1 der Inbetriebnahme: Lieferstand von HNAP auf ein LibreSDR uebertragen. Laeuft am HOST.
#                 (KORREKTURPLAN AP-55 Aufgabe 3; Ablauf nach TV2/deploy/installiere.sh:210-226)
#
#   BOARD=<adresse> SSHPASS=<passwort> sw/inbetriebnahme/uebertrage.sh
#
# BOARD und SSHPASS kommen aus der Umgebung, das Passwort nie aus einer Datei und nie als Argument: jeder Netzaufruf
# geht ueber 'sshpass -e' (TV2 docs/spec/15_BUILD_DEPLOY.md:1508-1514). Fehlt eines, endet das Skript mit 2, bevor
# irgendetwas geprueft oder uebertragen wird.
#
# Vorpruefung am Host (vor jedem Netzaufruf; Kode 3, am Board ist dann nichts geaendert):
#   Bitstrom   tb/ap41/build/out/hnap_libresdr.bit.bin nur, wenn reports/summary.txt 'result=bit_ok' enthaelt, die
#              .bit.bin nicht aelter als die .bit ist (docs/11:762-764) und 'sha256sum -c
#              tb/ap41/build/out/quellen.sha256' im Baum besteht (Frischenachweis aus AP-42)
#   Programme  sw/build/arm_static/{hnap_pl,hnapctl,iqcap,iqplay} nur, wenn file 'ARM', 'ELF 32-bit LSB ... , ARM,
#              EABI5 ...' und 'statically linked' meldet (AP-53, make -C sw arm-static). 32 bit, weil der Zynq-7020
#              zwei Cortex-A9 hat (TV2 docs/spec/01_PLATFORM.md:75, sw/Makefile:70-71 -march=armv7-a); am Geraet
#              gemessen ist genau diese Form (TV2 docs/spec/15_BUILD_DEPLOY.md:62 'ELF 32-bit LSB executable, ARM,
#              EABI5 ... statically linked'). Ein statisches AArch64-Programm ('ELF 64-bit ..., ARM aarch64') wird
#              abgewiesen.
#   Skripte    sw/hnap_up.sh, sw/inbetriebnahme/*.sh; FIR-Datei ../HNAP4PlutoSDR/AD9361_256kSPS.ftr (neben dem Baum);
#              Einheiten sw/deploy/hnap-*.service; sw/deploy/hnap.env.beispiel. Liegt in sw/deploy eine andere
#              Einheit (*.service ohne den Namensanfang hnap-), endet das Skript mit 3: sie koennte am Board eine
#              Einheit von TETRA (tetra-*.service) ueberschreiben.
#
# Am Board (installiere.sh:210-226):
#   1. einmal 'mkdir -p /root/hnap /etc/hnap'
#   2. je Datei: scp nach ZIEL.neu; sha256 lokal und am Board vergleichen - bei Abweichung Abbruch ohne chmod und
#      ohne mv; sonst am Board 'chmod MODUS ZIEL.neu && mv -f ZIEL.neu ZIEL' (eine laufende Datei wird so nie
#      ueberschrieben, TV2 15:1133-1134). sha256 statt MD5, wie TETRA.
#        /lib/firmware/hnap_libresdr.bit.bin                      644
#        /root/hnap/{hnap_pl,hnapctl,iqcap,iqplay}                755
#        /root/hnap/hnap_up.sh, /root/hnap/<sw/inbetriebnahme/*.sh> 755
#        /root/AD9361_256kSPS.ftr                                 644
#        /etc/systemd/system/<sw/deploy/hnap-*.service>           644
#        /etc/hnap/hnap.env.beispiel                              644 (/etc/hnap/hnap.env legt der Betreiber an)
#   3. zum Schluss genau einmal 'systemctl daemon-reload'.
# Nie systemctl enable, start oder reboot: die Einheiten haben keinen [Install]-Abschnitt, gestartet wird von Hand
# (ANLEITUNG.md H1-H12), und ein Neustart bringt TETRA zurueck (docs/11:874).
#
# Exit: 0 uebertragen; 1 Fehler am Board bzw. bei der Uebertragung (mkdir, scp, sha256 abweichend, chmod/mv,
#       daemon-reload); 2 Aufruf (BOARD oder SSHPASS fehlt, Argument); 3 Quelle abgewiesen (Vorpruefung).
#
# Pruefhaken (nur fuer tb/ap55; am Host leer bzw. Vorgabe):
#   HNAP_BAUM  Baum F (Vorgabe: zwei Ebenen ueber diesem Skript)
#   HNAP_SSHPASS, HNAP_SSH, HNAP_SCP, HNAP_SHA256SUM, HNAP_FILE  Werkzeuge (KORREKTURPLAN K1, K15)
set -u

meldung() { echo "uebertrage: $*"; }
halt() { meldung "ABBRUCH: $1"; exit "$2"; }

[ $# -eq 0 ] || halt "keine Argumente erwartet (BOARD und SSHPASS kommen aus der Umgebung): $*" 2
[ -n "${BOARD:-}" ] || halt "BOARD setzen (Adresse des Boards)" 2
[ -n "${SSHPASS:-}" ] || halt "SSHPASS setzen (Passwort nur in der Umgebung, nie in einer Datei)" 2

SSHPASS_PROG=${HNAP_SSHPASS:-sshpass}
SSH_PROG=${HNAP_SSH:-ssh}
SCP_PROG=${HNAP_SCP:-scp}
SHA256SUM=${HNAP_SHA256SUM:-sha256sum}
FILE=${HNAP_FILE:-file}
if [ -n "${HNAP_BAUM:-}" ]; then
    BAUM=$HNAP_BAUM
else
    case "$0" in */*) _hier=${0%/*} ;; *) _hier=. ;; esac
    BAUM=$(cd "$_hier/../.." && pwd) || halt "Baum zu $0 nicht gefunden" 2
fi
# ssh-Optionen wie TETRA (installiere.sh:33)
OPT="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=10"

am_board() { $SSHPASS_PROG -e $SSH_PROG $OPT "root@$BOARD" "$1"; }
kopiere() { $SSHPASS_PROG -e $SCP_PROG $OPT "$1" "root@$BOARD:$2"; }

# --- Vorpruefung am Host (Kode 3) ------------------------------------------------------------------------------------
quelle() { halt "Quelle abgewiesen: $1 - am Board ist nichts geaendert" 3; }
OUT=$BAUM/tb/ap41/build/out
BIT=$OUT/hnap_libresdr.bit
BITBIN=$OUT/hnap_libresdr.bit.bin
for _f in "$BIT" "$BITBIN" "$OUT/reports/summary.txt" "$OUT/quellen.sha256"; do
    [ -f "$_f" ] || quelle "$_f fehlt (make -C tb/ap41 all)"
done
grep -qx 'result=bit_ok' "$OUT/reports/summary.txt" \
    || quelle "$OUT/reports/summary.txt meldet nicht result=bit_ok"
if [ "$BIT" -nt "$BITBIN" ]; then quelle "$BITBIN ist aelter als $BIT (docs/11:762-764)"; fi
_q=$(cd "$BAUM" && $SHA256SUM -c tb/ap41/build/out/quellen.sha256 2>&1) \
    || quelle "Quellen weichen von tb/ap41/build/out/quellen.sha256 ab, der Bitstrom ist veraltet: $(printf '%s\n' "$_q" | grep -v ': OK$' | head -3 | tr '\n' ' ')"
meldung "Bitstrom: result=bit_ok, .bit.bin nicht aelter als .bit, quellen.sha256 besteht"

PROGRAMME="hnap_pl hnapctl iqcap iqplay"
for _p in $PROGRAMME; do
    _f=$BAUM/sw/build/arm_static/$_p
    [ -f "$_f" ] || quelle "$_f fehlt (make -C sw arm-static)"
    _art=$($FILE -b "$_f") || quelle "file $_f scheiterte"
    case "$_art" in *ARM*) ;; *) quelle "$_p ist kein ARM-Programm: $_art" ;; esac
    # 32-Bit-ARM, EABI5 (Cortex-A9); 'executable' wie 'pie executable' - die Bindeart prueft die naechste Zeile
    case "$_art" in "ELF 32-bit LSB "*", ARM, EABI5 "*) ;; *) quelle "$_p ist kein 32-Bit-ARM-Programm (ELF 32-bit LSB, ARM, EABI5): $_art" ;; esac
    case "$_art" in *"statically linked"*) ;; *) quelle "$_p ist nicht statisch gebunden: $_art" ;; esac
done
meldung "Programme: $PROGRAMME - 32-Bit-ARM (EABI5), statisch gebunden"

FTR=$BAUM/../HNAP4PlutoSDR/AD9361_256kSPS.ftr
for _f in "$BAUM/sw/hnap_up.sh" "$FTR" "$BAUM/sw/deploy/hnap.env.beispiel" "$BAUM/sw/deploy/hnap-hochlauf@.service" \
          "$BAUM/sw/deploy/hnap-pl@.service" "$BAUM"/sw/inbetriebnahme/*.sh "$BAUM"/sw/deploy/*.service; do
    [ -f "$_f" ] || quelle "$_f fehlt"
done
# nur Einheiten hnap-*: eine andere Datei *.service in sw/deploy (z. B. tetra-bsd.service) wuerde am Board die
# gleichnamige Einheit von TETRA ueberschreiben
for _f in "$BAUM"/sw/deploy/*.service; do
    case "${_f##*/}" in hnap-*.service) ;; *) quelle "$_f: uebertragen werden nur Einheiten hnap-*.service" ;; esac
done

# --- Uebertragung (installiere.sh:210-226) ---------------------------------------------------------------------------
am_board "mkdir -p /root/hnap /etc/hnap" || halt "mkdir -p /root/hnap /etc/hnap am Board" 1

# uebertrage QUELLE ZIEL MODUS (installiere.sh:215-223)
uebertrage() {
    kopiere "$1" "$2.neu" || halt "scp $1 nach $2.neu" 1
    _soll=$($SHA256SUM "$1") || halt "sha256 lokal $1" 1
    _soll=${_soll%% *}
    case "$_soll" in ""|*[!0-9a-f]*) halt "sha256 lokal $1 unlesbar: '$_soll'" 1 ;; esac
    [ "${#_soll}" -eq 64 ] || halt "sha256 lokal $1 unlesbar: '$_soll'" 1
    _ist=$(am_board "sha256sum $2.neu") || halt "sha256 am Board $2.neu" 1
    _ist=${_ist%% *}
    [ "$_ist" = "$_soll" ] || halt "$2.neu sha256 ${_ist:-(leer)}, lokal $_soll - weder chmod noch mv" 1
    am_board "chmod $3 $2.neu && mv -f $2.neu $2" || halt "chmod/mv $2" 1
    meldung "$2  $3  sha256 $_soll"
}

uebertrage "$BITBIN" /lib/firmware/hnap_libresdr.bit.bin 644
for _p in $PROGRAMME; do uebertrage "$BAUM/sw/build/arm_static/$_p" "/root/hnap/$_p" 755; done
uebertrage "$BAUM/sw/hnap_up.sh" /root/hnap/hnap_up.sh 755
for _f in "$BAUM"/sw/inbetriebnahme/*.sh; do uebertrage "$_f" "/root/hnap/${_f##*/}" 755; done
uebertrage "$FTR" /root/AD9361_256kSPS.ftr 644
for _f in "$BAUM"/sw/deploy/hnap-*.service; do uebertrage "$_f" "/etc/systemd/system/${_f##*/}" 644; done
uebertrage "$BAUM/sw/deploy/hnap.env.beispiel" /etc/hnap/hnap.env.beispiel 644
am_board "systemctl daemon-reload" || halt "systemctl daemon-reload am Board" 1
meldung "fertig - gestartet, aktiviert oder neu gestartet ist nichts. Weiter: /root/hnap/h0_inventur.sh --dateien (H1)"
exit 0
