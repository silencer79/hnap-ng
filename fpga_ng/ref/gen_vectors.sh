#!/usr/bin/env bash
# gen_vectors.sh - erzeugt die Beispielvektoren unter vectors/ neu und prüft sie
# mit dem unabhängigen Python-Modell (harness/check_vectors.py).
#   Aufruf: ./gen_vectors.sh [build-dir] [vectors-dir]     (Default: build  vectors)
set -euo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
REF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
B="${1:-$REF/build}"; V="${2:-$REF/vectors}"
X="$B/harness/hnap_vecdump"
mkdir -p "$V"; cd "$V"
rm -rf tables dl_mix dl_mcs[0-6] ul_mix ul_rach loop_mcs0 loop_mcs6
"$X" tables tables
"$X" dl   dl_mix  --mcs mix --nsf 16          # 2 Frames, alle MCS, inkl. Broadcast-Slot + UE-Loopback
for m in 0 1 2 3 4 5 6; do
  "$X" dl dl_mcs$m --mcs $m --nsf 2           # Subframe 0 (mit Sync) + Subframe 1, eine MCS
done
"$X" ul   ul_mix  --mcs mix --nsf 16          # UE-TX, assoziiert (userid 2)
"$X" rach ul_rach                             # UE-TX Association Request
"$X" loop loop_mcs0 --mcs 0 --nsf 48          # geschlossene Schleife mit echtem MAC: Sync, RACH, Assoziierung,
"$X" loop loop_mcs6 --mcs 6 --nsf 48          #   UL/DL-Daten; BS-Empfangsstufen
for d in dl_mix dl_mcs[0-6] ul_mix ul_rach; do
  python3 "$REF/harness/check_vectors.py" "$d"
done
( find . -type f -name '*.txt' | sort | xargs sha256sum ) > SHA256SUMS
echo "Vektoren: $(du -sh . | cut -f1) in $V"
