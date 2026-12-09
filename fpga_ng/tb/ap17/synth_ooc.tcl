# synth_ooc.tcl - Out-of-context-Synthese von hnap_viterbi27 (AP-17, nur informativ: Ressourcen und
# Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis>
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
set sum [open $out/summary.txt w]
foreach p {4 8 32} {
    read_verilog $root/rtl/hnap_viterbi27.v
    synth_design -top hnap_viterbi27 -part xc7z020clg400-1 -mode out_of_context -generic P=$p
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/p${p}_util.rpt
    report_timing_summary -file $out/p${p}_timing.rpt
    puts $sum "\[P=$p\]"
    puts $sum "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
    puts $sum "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
    puts $sum "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DMEM || PRIMITIVE_GROUP == LUTRAM}]]"
    puts $sum "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
    puts $sum "RAMB36=[llength [get_cells -hier -filter {REF_NAME =~ RAMB36*}]]"
    puts $sum "RAMB18=[llength [get_cells -hier -filter {REF_NAME =~ RAMB18*}]]"
    puts $sum "CARRY4=[llength [get_cells -hier -filter {REF_NAME == CARRY4}]]"
    close_design
    remove_files [get_files]
}
close $sum
