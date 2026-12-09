#!/bin/bash
# hnap_modus.sh hnap|neu|stopp|tetra - schaltet dieses Board um. Wird von hnap_web.py als Einheit hnap-modus gestartet
# (systemd-run), läuft aber auch von Hand. Meldungen stehen in /run/hnap_ng/modus.log.
#   hnap   TETRA anhalten (nur stop, nie disable), Bitstrom laden und Funkbaustein einstellen (hnap_up.sh), Programm starten.
#          Ist der Hochlauf in dieser Betriebszeit schon gelaufen, startet nur das Programm.
#   neu    wie hnap, startet das Programm aber in jedem Fall neu (Einstellungen übernehmen).
#   stopp  Programm beenden und Funk aus.
#   tetra  Programm beenden, Funk aus, Board neu starten - nach dem Neustart läuft TETRA von selbst.
# Einstellungen: /etc/hnap_ng/hnap.conf (schreibt die Weboberfläche), feste Grenzen: /etc/hnap_ng/web.conf (nur von Hand).
# Routing (gilt nur, solange das Programm läuft; nach einem Neustart des Boards ist nichts davon übrig):
#   BS, NAT=1: Verkehr, der über tap0 hereinkommt und das Board über eine andere Schnittstelle verlässt, bekommt die
#     Adresse der BS (nft, Tabelle "hnap").
#   UE, FUNK_STANDARD=1: Standardroute über die BS (10.123.0.1, Metrik 50 - vor der des LAN). Der Kernel der Boards kann
#     nicht nach Absender routen (CONFIG_IP_ADVANCED_ROUTER fehlt); deshalb geht damit auch der eigene Verkehr des UE
#     über Funk, soweit das Ziel nicht im eigenen LAN liegt.
#   UE, GERAETE_NETZ=N (0 = aus): eth0 bekommt zusätzlich 192.168.N.1/24 (Kennung eth0:hnap); Geräte dort nehmen diese
#     Adresse als Gateway, ihr Verkehr verlässt das UE mit dessen eigener Adresse (nft, Tabelle "hnap").
# Sendepegel: nichts hier stellt TX1 über TX_GRENZE_DB aus web.conf; steht in /etc/tetra/cell.conf ein höherer Wert, wird
# nicht auf TETRA umgeschaltet (die Datei wird nur gelesen).
K=/etc/hnap_ng; L=/run/hnap_ng; P=/root/hnap_ng; E=hnap-ng-pl
ZIEL=$1
mkdir -p $L
echo "$ZIEL" > $L/modus.ziel
exec > $L/modus.log 2>&1
m() { echo "$(date +%T) $*"; }
ende() { m "$1"; exit "${2:-1}"; }

wert() {   # wert DATEI SCHLUESSEL VORGABE: nur Zahlen, Buchstaben, Punkt, Strich, Unterstrich werden angenommen
  local v
  v=$(grep -E "^$2=" "$1" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d '"')
  case "$v" in ""|*[!-0-9A-Za-z._]*) echo "$3";; *) echo "$v";; esac
}
ROLLE=$(wert $K/web.conf ROLLE ue)
TX_GRENZE_DB=$(wert $K/web.conf TX_GRENZE_DB -25)
if [ "$ROLLE" = bs ]; then TAP=10.123.0.1; G0=22; else TAP=10.123.0.2; G0=40; fi
TAP=$(wert $K/web.conf TAP_IP $TAP)
TX_DB=$(wert $K/hnap.conf TX_DB -25)
HOCHLAUF_TX_DB=$(wert $K/hnap.conf HOCHLAUF_TX_DB -30)
RX_START_DB=$(wert $K/hnap.conf RX_START_DB $G0)
UL_SNR_SOLL=$(wert $K/hnap.conf UL_SNR_SOLL 26)
ERSTFEHLER=$(wert $K/hnap.conf ERSTFEHLER 20)
RX_GAIN_MAX=$(wert $K/hnap.conf RX_GAIN_MAX 34)
RX_BREIT=$(wert $K/hnap.conf RX_BREIT 1)
TAKT=$(wert $K/hnap.conf TAKT 1)
RA_LEISE=$(wert $K/hnap.conf RA_LEISE 0)
SPITZE_DB10=$(wert $K/hnap.conf SPITZE_DB10 0)
VORVERZ=$(wert $K/hnap.conf VORVERZ 0)
DL_LO_HZ=$(wert $K/hnap.conf DL_LO_HZ 439700000)
UL_LO_HZ=$(wert $K/hnap.conf UL_LO_HZ 432100000)
VCXO=$(wert $K/hnap.conf VCXO 141)
BITSTROM=$(wert $K/hnap.conf BITSTROM hnap_ng_c4r.bit.bin)
NAT=$(wert $K/hnap.conf NAT 1)
FUNK_STANDARD=$(wert $K/hnap.conf FUNK_STANDARD 1)
GERAETE_NETZ=$(wert $K/hnap.conf GERAETE_NETZ 20)
BS_FUNK=$(wert $K/web.conf BS_FUNK 10.123.0.1)

ganz() { case "$1" in -[0-9]*|[0-9]*) case "${1#-}" in *[!0-9]*) return 1;; esac; return 0;; esac; return 1; }
for v in "$TX_GRENZE_DB" "$TX_DB" "$HOCHLAUF_TX_DB" "$RX_START_DB" "$UL_SNR_SOLL" "$ERSTFEHLER" "$RX_GAIN_MAX" "$DL_LO_HZ" "$UL_LO_HZ" "$SPITZE_DB10"; do
  ganz "$v" || ende "ABBRUCH: Einstellung ist keine ganze Zahl: $v"
done
[ "$TX_DB" -le "$TX_GRENZE_DB" ] || ende "ABBRUCH: Sendepegel $TX_DB dB liegt über der Grenze $TX_GRENZE_DB dB (web.conf)"
[ "$HOCHLAUF_TX_DB" -le "$TX_GRENZE_DB" ] || HOCHLAUF_TX_DB=$TX_GRENZE_DB

hochlauf() {
  m "TETRA-Dienste anhalten"
  systemctl stop tetra-web 2>/dev/null
  systemctl stop tetra-bsd tetra-telefon tetra-hochlauf 2>/dev/null
  systemctl stop $E 2>/dev/null; systemctl reset-failed $E 2>/dev/null
  sleep 1
  rm -f $L/hochlauf_ok
  local a="-r $ROLLE -b $BITSTROM -g $RX_START_DB -t $HOCHLAUF_TX_DB --dl-lo $DL_LO_HZ --ul-lo $UL_LO_HZ"
  [ "$ROLLE" = bs ] && ganz "$VCXO" && a="$a --vcxo $VCXO"
  m "Hochlauf: Bitstrom $BITSTROM laden, Funkbaustein einstellen (rund 20 s)"
  $P/hnap_up.sh stopp > /dev/null 2>&1
  $P/hnap_up.sh start $a > /tmp/ng_up.log 2>&1
  local rc=$?
  grep 'ABBRUCH\|Hochlauf fertig' /tmp/ng_up.log | cut -c1-200
  [ $rc -eq 0 ] || ende "ABBRUCH: Hochlauf gescheitert (rc $rc), Einzelheiten in /tmp/ng_up.log"
  touch $L/hochlauf_ok
}

routing_aus() {
  nft delete table ip hnap 2>/dev/null
  ip -4 -o addr show dev eth0 label eth0:hnap 2>/dev/null | awk '{print $4}' | while read -r x; do ip addr del "$x" dev eth0; done
  ip route del default via $BS_FUNK dev tap0 2>/dev/null
  return 0
}

routing_an() {
  routing_aus
  echo 1 > /proc/sys/net/ipv4/ip_forward
  if [ "$ROLLE" = bs ]; then
    [ "$NAT" = 1 ] || { m "Routing: aus (NAT=0)"; return 0; }
    printf 'table ip hnap {\n chain nach {\n  type nat hook postrouting priority 100;\n  iifname "tap0" oifname != "tap0" masquerade\n }\n}\n' | nft -f - \
      && m "Routing: Verkehr vom Funk geht mit der Adresse der BS ins LAN" || m "Routing: Adressumsetzung ließ sich nicht einrichten"
    return 0
  fi
  if [ "$FUNK_STANDARD" = 1 ]; then
    ip route add default via $BS_FUNK dev tap0 metric 50 && m "Routing: Standardroute über Funk ($BS_FUNK)" || m "Routing: Standardroute ließ sich nicht setzen"
  fi
  ganz "$GERAETE_NETZ" && [ "$GERAETE_NETZ" -ge 1 ] && [ "$GERAETE_NETZ" -le 254 ] || return 0
  if ip -4 -o addr show | grep -q " 192\.168\.$GERAETE_NETZ\."; then
    m "Routing: Netz 192.168.$GERAETE_NETZ.0/24 gibt es auf diesem Board schon - Gerätenetz nicht eingerichtet, andere Nummer wählen"
    return 0
  fi
  ip addr add 192.168.$GERAETE_NETZ.1/24 dev eth0 label eth0:hnap || { m "Routing: Adresse des Gerätenetzes ließ sich nicht setzen"; return 0; }
  printf 'table ip hnap {\n chain nach {\n  type nat hook postrouting priority 100;\n  ip saddr 192.168.%s.0/24 ip daddr != 192.168.%s.0/24 masquerade\n }\n}\n' "$GERAETE_NETZ" "$GERAETE_NETZ" | nft -f - \
    && m "Routing: Gerätenetz 192.168.$GERAETE_NETZ.0/24, Gateway 192.168.$GERAETE_NETZ.1" || m "Routing: Adressumsetzung für das Gerätenetz ließ sich nicht einrichten"
  [ "$FUNK_STANDARD" = 1 ] || m "Routing: ohne Standardroute über Funk geht der Verkehr der Geräte über das LAN, nicht über Funk"
  return 0
}

programm() {
  local a
  if [ "$ROLLE" = bs ]; then
    a="-r bs -d mem --no-rf-enable -g $RX_START_DB -t $TX_DB --dl-lo $DL_LO_HZ --ul-lo $UL_LO_HZ --fein --ul-snr-soll $UL_SNR_SOLL --erstfehler $ERSTFEHLER --rx-gain-max $RX_GAIN_MAX --rx-breit $RX_BREIT"
  else
    a="-r ue -d mem --no-rf-enable -g $RX_START_DB -t $TX_DB --dl-lo $DL_LO_HZ --ul-lo $UL_LO_HZ --lo-correct --fein --takt $TAKT --ra-leise $RA_LEISE"
  fi
  # Spitzenbegrenzung im Sender (Stand C4q): nur mit einem Wert von 40 bis 120 (4,0 bis 12,0 dB) wird die Option gesetzt;
  # ohne sie schaltet das Programm die Begrenzung aus. Ältere Programme kennen die Option nicht.
  if [ "$SPITZE_DB10" -ge 40 ] && [ "$SPITZE_DB10" -le 120 ]; then a="$a --spitze $((SPITZE_DB10 / 10)).$((SPITZE_DB10 % 10))"; fi
  # Vorverzerrung im Sender (Stand C4r): nur mit VORVERZ=1 und vorhandener Tabelle (rechnet die Weboberfläche aus der
  # Kennlinie für den eingestellten Sendepegel); die Datei prüft das Programm selbst. Ältere Programme kennen die Option nicht.
  if [ "$VORVERZ" = 1 ]; then
    if [ -f $K/vorverz.tab ]; then a="$a --vorverz $K/vorverz.tab"; else m "Vorverzerrung: keine Tabelle ($K/vorverz.tab fehlt), bleibt aus"; fi
  fi
  pkill iperf3 2>/dev/null
  systemctl stop $E 2>/dev/null; systemctl reset-failed $E 2>/dev/null
  sleep 1
  m "Programm starten: hnap_ng_mac $a"
  systemd-run --quiet --unit=$E $P/hnap_ng_mac $a || ende "ABBRUCH: Programm ließ sich nicht starten"
  sleep 5
  ip addr add $TAP/24 dev tap0 2>/dev/null; ip link set tap0 up
  iperf3 -s -D -B $TAP > /dev/null 2>&1
  [ "$(systemctl is-active $E)" = active ] || ende "ABBRUCH: Programm läuft nicht (journalctl -u $E)"
  routing_an
  m "HNAP läuft (tap0 $TAP)"
}

# Läuft das Programm schon, ist der Hochlauf in dieser Betriebszeit gelaufen (auch wenn ihn c4b_hoch.sh gemacht hat)
[ "$(systemctl is-active $E)" = active ] && touch $L/hochlauf_ok

case "$ZIEL" in
  hnap)
    if [ "$(systemctl is-active $E)" = active ]; then ende "HNAP läuft schon" 0; fi
    [ -e $L/hochlauf_ok ] && [ "$(systemctl is-active tetra-bsd)" != active ] || hochlauf
    programm;;
  neu)
    [ -e $L/hochlauf_ok ] && [ "$(systemctl is-active tetra-bsd)" != active ] || hochlauf
    programm;;
  stopp)
    routing_aus
    systemctl stop $E 2>/dev/null; pkill iperf3 2>/dev/null
    $P/hnap_up.sh stopp > /dev/null 2>&1
    rm -f $L/hochlauf_ok
    m "Programm beendet, Funk aus";;
  tetra)
    T=$(grep -E '^TX_ATT_OP_DB' /etc/tetra/cell.conf 2>/dev/null | head -1 | cut -d= -f2 | tr -d ' "')
    ganz "$T" || ende "ABBRUCH: TX_ATT_OP_DB in /etc/tetra/cell.conf nicht lesbar - nicht umgeschaltet"
    [ "$T" -le "$TX_GRENZE_DB" ] || ende "ABBRUCH: TETRA würde mit $T dB senden, die Grenze ist $TX_GRENZE_DB dB. /etc/tetra/cell.conf ändert nur Kevin - nicht umgeschaltet"
    routing_aus
    systemctl stop $E 2>/dev/null; pkill iperf3 2>/dev/null
    $P/hnap_up.sh stopp > /dev/null 2>&1
    m "Neustart: danach läuft TETRA (Sendepegel dort $T dB)"
    sync
    systemctl reboot;;
  *) ende "Aufruf: hnap_modus.sh hnap|neu|stopp|tetra";;
esac
exit 0
