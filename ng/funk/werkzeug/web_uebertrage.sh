#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# web_uebertrage.sh BOARD bs|ue [GEGENSTELLE] : Weboberfläche (ng/web) auf ein Board bringen und als Dienst hnap-web
# einrichten (Port 8080, startet mit dem Board). /etc/hnap_ng/web.conf wird nur angelegt, wenn sie fehlt - dort stehen
# die Rolle und die Grenze des Sendepegels (TX_GRENZE_DB, Vorgabe -25); ändern nur von Hand. GEGENSTELLE (LAN-Adresse
# des anderen Boards) darf fehlen: die Boards fragen sich über die Funkstrecke ab und lernen die LAN-Adresse dabei.
# vorverz_tab.py (C4r, Rechnung der Vorverzerrung) liegt neben hnap_web.py, das es einbindet.
S=$HNAP_ROOT/ng/funk/werkzeug; Q=$HNAP_ROOT/ng/web
B=$1; R=$2; G=$3
case "$R" in bs|ue) ;; *) echo "Aufruf: web_uebertrage.sh BOARD bs|ue [GEGENSTELLE]"; exit 1;; esac
$S/b.sh $B "mkdir -p /root/hnap_ng/web /etc/hnap_ng" || exit 1
for f in hnap_web.py hnap_modus.sh index.html vorverz_tab.py; do $S/b.sh -c $B $Q/$f /root/hnap_ng/web/$f.neu || exit 1; done
$S/b.sh -c $B $Q/hnap-web.service /etc/systemd/system/hnap-web.service || exit 1
( cd $Q && sha256sum hnap_web.py hnap_modus.sh index.html vorverz_tab.py ) > $S/web_soll.txt
$S/b.sh $B "set -e; cd /root/hnap_ng/web; $(while read h f; do echo "echo '$h  $f.neu' | sha256sum -c - >/dev/null;"; done < $S/web_soll.txt) for f in hnap_web.py hnap_modus.sh index.html vorverz_tab.py; do mv \$f.neu \$f; done; chmod 755 hnap_web.py hnap_modus.sh vorverz_tab.py; [ -e /etc/hnap_ng/web.conf ] || printf 'ROLLE=$R\nPORT=8080\nTX_GRENZE_DB=-25\nGEGENSTELLE=$G\nPASSWORT=\n' > /etc/hnap_ng/web.conf; systemctl daemon-reload; systemctl enable hnap-web >/dev/null 2>&1; systemctl restart hnap-web; sleep 2; echo \"hnap-web \$(systemctl is-active hnap-web), \$(grep -c . /etc/hnap_ng/web.conf) Zeilen in web.conf\"; cat /etc/hnap_ng/web.conf | tr '\n' ' '"
