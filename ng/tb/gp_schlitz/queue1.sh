#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# gp_schlitz: schwere Läufe nacheinander, je in hnap.slice
G=$HNAP_ROOT/ng/tb/gp_schlitz
S="systemd-run --user --scope --quiet --collect --slice=hnap.slice --"
E="env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1"
cd $G
df -h / | tail -1
echo "=== verlust 0 $(date +%T)"; $S $E python3 gp_verlust.py 0 40000 -0.85 -0.6 -0.35 -0.1 > log/gp_verlust_0.log 2>&1; echo rc=$?
echo "=== verlust 14 $(date +%T)"; $S $E python3 gp_verlust.py 14 24000 23.28 23.53 23.78 > log/gp_verlust_14.log 2>&1; echo rc=$?
echo "=== faelle eigen $(date +%T)"; $S $E python3 gp_faelle.py eigen > log/gp_faelle_eigen.log 2>&1; echo rc=$?
echo "=== faelle fehler $(date +%T)"; $S $E python3 gp_faelle.py fehler > log/gp_faelle_fehler.log 2>&1; echo rc=$?
echo "=== faelle zufall $(date +%T)"; $S $E python3 gp_faelle.py zufall > log/gp_faelle_zufall.log 2>&1; echo rc=$?
echo "=== eq_demap mutanten $(date +%T)"; $S make -C $G/nachlauf/eq_demap mutanten > log/nachlauf_eq_demap_mutanten.log 2>&1; echo rc=$?
find $G/nachlauf/eq_demap/build -name obj_dir -type d -prune -exec rm -rf {} + ; find $G/nachlauf/eq_demap/build -type f -size +1M -delete
find $G/build -name obj_dir -type d -prune -exec rm -rf {} + ; find $G/build -type f -size +1M -delete
df -h / | tail -1; echo "=== ende $(date +%T)"
