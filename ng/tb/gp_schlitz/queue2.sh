#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# gp_schlitz: zweite Reihe schwerer Läufe (nach queue1), je in hnap.slice
G=$HNAP_ROOT/ng/tb/gp_schlitz
NG=$HNAP_ROOT/ng
F=$HNAP_ROOT/fpga
S="systemd-run --user --scope --quiet --collect --slice=hnap.slice --"
E="env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1"
cd $G
df -h / | tail -1
echo "=== verlust 0 $(date +%T)"; $S $E python3 gp_verlust.py 0 40000 -0.85 -0.6 -0.35 -0.1 > log/gp_verlust_0.log 2>&1; echo rc=$?
echo "=== f2zufall $(date +%T)"; $S $E python3 gp_faelle.py f2zufall > log/gp_faelle_f2zufall.log 2>&1; echo rc=$?
echo "=== tx_zufall $(date +%T)"; $S $E python3 gp_tx_zufall.py > log/gp_tx_zufall.log 2>&1; echo rc=$?
find $G/build -name obj_dir -type d -prune -exec rm -rf {} + ; find $G/build -type f -size +1M -delete
echo "=== lint $(date +%T)"
mkdir -p log/lint
N=$NG/rtl; FR=$F/rtl
TX="$N/ng_tx_slot.v $N/ng_mapper.v $N/ng_cellmap.v $N/ng_ofdm_tx.v $N/ng_txlp.v $FR/hnap_fft64.v"
RX="$N/ng_rx_slot.v $N/ng_ref_est.v $N/ng_wiener.v $N/ng_eq.v $N/ng_demap_ml.v $N/ng_softbuf.v $FR/hnap_rx_ringbuf.v $FR/hnap_rx_load.v $FR/hnap_nco.v $FR/hnap_fft64.v $FR/hnap_cordic.v $FR/hnap_divu.v"
$S verilator --lint-only -Wall --top-module ng_tx_slot $TX > log/lint/ng_tx_slot.log 2>&1; echo "lint tx rc=$?"
for b in 0 1; do $S verilator --lint-only -Wall -GBEOB=$b --top-module ng_rx_slot $RX > log/lint/ng_rx_slot_beob$b.log 2>&1; echo "lint rx BEOB=$b rc=$?"; done
for m in ng_ref_est ng_wiener ng_eq ng_demap_ml ng_softbuf ng_mapper ng_cellmap ng_txlp; do
  case $m in ng_ref_est|ng_wiener|ng_eq|ng_demap_ml) GB="-GBEOB=0";; *) GB="";; esac
  $S verilator --lint-only -Wall $GB --top-module $m $N/$m.v > log/lint/$m.log 2>&1; echo "lint $m rc=$?"
done
echo "=== synth tx $(date +%T)"
cd $G/synth && $S /opt/Xilinx/Vivado/2022.2/bin/vivado -mode batch -nojournal -log $G/synth/tx.log -source gp_synth.tcl -tclargs $NG $F $G/synth/tx ng_tx_slot > /dev/null 2>&1; echo rc=$?
echo "=== synth rx $(date +%T)"
cd $G/synth && $S /opt/Xilinx/Vivado/2022.2/bin/vivado -mode batch -nojournal -log $G/synth/rx.log -source gp_synth.tcl -tclargs $NG $F $G/synth/rx ng_rx_slot > /dev/null 2>&1; echo rc=$?
rm -rf $G/synth/.Xil $G/synth/tx/.Xil $G/synth/rx/.Xil; find $G/synth -type f -size +1M -delete
df -h / | tail -1; echo "=== ende $(date +%T)"
