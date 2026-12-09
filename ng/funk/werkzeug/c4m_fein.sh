#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4m_fein.sh NAME SEK FALL1 FALL2 ... : Feineinstellung der BS vergleichen. Je FALL = SOLL:ERSTFEHLER (UL-SNR-Soll in dB,
# Ziel der Erstfehlerrate in %; heute im Betrieb 26:20) beide Seiten neu starten (c2_pl.sh mit dem Stand unter dem normalen
# Namen, Sendegrenzen aus BST/UET wie dort), danach c4_verkehr.sh NAME_s<SOLL>e<ERSTFEHLER> SEK (SEK 290 = 10 min).
# Mitschriften in FDIR. Ohne Anmeldung wird der Fall übersprungen. Beispiel für eine Stunde ohne Aufsicht:
#   FDIR=<ordner> c4m_fein.sh fein 290 26:20 27:20 26:10 26:30 27:10 27:30
# Zusätzliche Optionen des UE in UEARGS (z. B. UEARGS="--ra-leise 1").
S=$HNAP_ROOT/ng/funk/werkzeug
N=$1; T=$2; shift 2
for F in "$@"; do
  SOLL=${F%%:*}; EF=${F##*:}
  case "$SOLL$EF" in *[!0-9]*|"") echo "Fall abgewiesen: $F"; continue;; esac
  echo "=== UL-SNR-Soll $SOLL dB, Erstfehlerziel $EF %"
  P=$(BSARGS="--fein --ul-snr-soll $SOLL --erstfehler $EF" $S/c2_pl.sh hnap_ng_mac --fein $UEARGS 2>&1 | tail -1 | cut -c1-120)
  echo "Start: $P"
  case "$P" in *received*) ;; *) echo "kein Ping-Ergebnis, übersprungen"; continue;; esac
  case "$P" in *" 0 received"*) echo "nicht angemeldet, übersprungen"; continue;; esac
  sleep 20
  $S/c4_verkehr.sh ${N}_s${SOLL}e${EF} $T | grep -a -v '^BS: Sekunde\|^[0-9]*:[0-9]*|'
done
exit 0
