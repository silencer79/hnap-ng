#!/bin/bash
# gp_lint.sh – verilator --lint-only -Wall für jedes LDPC-Modul (alle Quellen, je Modul als Wurzel) und Suche nach
# lint_off / Simulationskonstrukten im RTL. Ausgabe log/gp_lint.txt. Start in der Slice:
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- bash ng/tb/gp_ldpc/gp_lint.sh
HIER="$(cd "$(dirname "$0")" && pwd)"
RTL="$HIER/../../rtl"
AUS="$HIER/log/gp_lint.txt"
mkdir -p "$HIER/log"
{
  echo "verilator $(verilator --version)"
  for top in ng_ldpc_enc ng_ldpc_rom ng_ldpc_dec ng_ldpc_dec_in ng_ldpc_dec_harq ng_ldpc_dec_core ng_ldpc_dec_spur \
             ng_ldpc_dec_vz ng_ldpc_dec_ram; do
    out=$(verilator --lint-only -Wall --top-module "$top" "$RTL"/ng_ldpc_*.v 2>&1)
    rc=$?
    echo "== $top rc=$rc Zeilen=$(printf '%s' "$out" | grep -c .)"
    [ -n "$out" ] && printf '%s\n' "$out" | head -40
  done
  echo "== Suche lint_off / initial / \$display / # Verzögerung / force / casex im RTL"
  grep -n "lint_off\|^\s*initial\|\$display\|\$finish\|#[0-9]\|force \|casex\|casez" "$RTL"/ng_ldpc_*.v
  echo "== Ende"
} > "$AUS" 2>&1
cat "$AUS"
