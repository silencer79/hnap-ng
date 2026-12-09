# synth_ooc.tcl - Out-of-context-Synthese von hnap_sync (AP-24, nur informativ: Ressourcen und
# Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis>
# s0_sign.hex, s1_sign.hex, s0_weight.hex muessen im Arbeitsverzeichnis liegen ("make synth" kopiert sie).
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
foreach {top files} {hnap_sync {hnap_sync.v}} {
    foreach f $files { read_verilog $root/rtl/$f }
    synth_design -top $top -part xc7z020clg400-1 -mode out_of_context
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/${top}_util.rpt
    report_timing_summary -file $out/${top}_timing.rpt
    set fd [open $out/${top}_summary.txt w]
    puts $fd "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
    puts $fd "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
    puts $fd "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DISTRIBUTED_RAM || PRIMITIVE_GROUP == DMEM}]]"
    puts $fd "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
    puts $fd "DSP=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
    puts $fd "RAMB=[llength [get_cells -hier -filter {REF_NAME =~ RAMB*}]]"
    puts $fd "CARRY4=[llength [get_cells -hier -filter {REF_NAME == CARRY4}]]"
    close $fd
    close_design
    remove_files [get_files]
}
