# synth_ooc.tcl - Out-of-context-Synthese von hnap_rx_chain (AP-28, nur informativ: Ressourcen und
# Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   cd <dir mit rtl/rom/*.hex> && vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabe>
# Die ROM-Dateien liegen im Arbeitsverzeichnis (Vorgabe-Dateinamen der Parameter).
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
set files {hnap_rx_chain hnap_slotctl hnap_slotctl_bs hnap_rx_ringbuf hnap_rx_load hnap_nco hnap_fft64 hnap_sync hnap_chest
           hnap_eq_track hnap_ctx_ram hnap_cordic hnap_divu hnap_rx_backend hnap_cellfifo hnap_softbuf
           hnap_descr_crc hnap_demap_soft hnap_viterbi27 hnap_crc_liquid hnap_scrambler hnap_rxq_pack hnap_cellmap}
foreach f $files { read_verilog $root/rtl/$f.v }
synth_design -top hnap_rx_chain -part xc7z020clg400-1 -mode out_of_context
create_clock -name clk -period 10.000 [get_ports clk]
report_utilization -file $out/hnap_rx_chain_util.rpt
report_utilization -hierarchical -file $out/hnap_rx_chain_util_hier.rpt
report_timing_summary -max_paths 10 -file $out/hnap_rx_chain_timing.rpt
set fd [open $out/hnap_rx_chain_summary.txt w]
puts $fd "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
puts $fd "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
puts $fd "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DISTRIBUTED_RAM || PRIMITIVE_GROUP == DMEM}]]"
puts $fd "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
puts $fd "DSP=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
puts $fd "RAMB36=[llength [get_cells -hier -filter {REF_NAME =~ RAMB36*}]]"
puts $fd "RAMB18=[llength [get_cells -hier -filter {REF_NAME =~ RAMB18*}]]"
close $fd
