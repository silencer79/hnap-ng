#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4m_probe.sh [N] : Luftprobe für Stand C4m (Anmeldung mit leisem Beginn, --ra-leise am UE).
# Voraussetzung: beide Boards mit Stand C4m (c4m_uebertrage.sh), Hochlauf mit c4b_hoch.sh bs|ue, die BS-MAC läuft
# (BSARGS="--fein --ul-snr-soll 26" c2_pl.sh hnap_ng_mac --fein). Sendegrenzen wie c3_neu_ue.sh (UET, Vorgabe -25).
# Fährt je N Neustarts des UE-Programms ohne und mit --ra-leise 1 und zeigt je Start, nach wie vielen Anfragen das UE
# angemeldet war und welche Anfangsdämpfung die BS in die Antwort eingetragen hat. Erwartung: nah (im selben Raum) mit
# --ra-leise 1 eine Anfrage, davon eine leise; fern zwei Anfragen (die leise kommt nicht an), Anfangsdämpfung klein.
# Mitschriften in FDIR (Vorgabe ng/funk/c4_<heute>): c4m_leise0_{ue,bs}.txt, c4m_leise1_{ue,bs}.txt.
S=$HNAP_ROOT/ng/funk/werkzeug
F=${FDIR:-$HNAP_ROOT/ng/funk/c4_$(date +%F)}
mkdir -p "$F"
N=${1:-8}
for V in 0 1; do
  echo "=== --ra-leise $V: $N Neustarts"
  FDIR=$F $S/c3_neu_ue.sh c4m_leise$V $N --fein --ra-leise $V > $F/c4m_leise${V}_lauf.txt 2>&1
  grep -a -c 'angemeldet: EK' $F/c4m_leise${V}_ue.txt | sed 's/^/Anmeldungen: /'
  grep -a 'Anfangsdämpfung aus der Anmeldeantwort' $F/c4m_leise${V}_ue.txt | grep -ao 'Anfangsdämpfung.*' | cut -c1-120
done
exit 0
