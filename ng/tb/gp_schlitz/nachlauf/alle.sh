#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../../.." && pwd)}
# gp_schlitz: alle fünf Schlitz-Prüfstände der Autoren in Kopie neu bauen und laufen lassen (nacheinander, je in hnap.slice)
G=$HNAP_ROOT/ng/tb/gp_schlitz
for d in "$@"; do
  echo "=== $d $(date +%T)"; df -h / | tail -1
  /usr/bin/time -f "%e s" systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C $G/nachlauf/$d all > $G/log/nachlauf_$d.log 2>&1
  echo "rc=$?"; tail -1 $G/log/nachlauf_$d.log
  find $G/nachlauf/$d/build -name obj_dir -type d -prune -exec rm -rf {} + ; find $G/nachlauf/$d/build -type f -size +1M -delete
done
df -h / | tail -1
