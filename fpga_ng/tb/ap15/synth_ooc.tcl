# synth_ooc.tcl - Out-of-context-Synthese von hnap_cordic und hnap_divu (AP-15, nur informativ:
# Ressourcen und Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis>
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
foreach {top gen} {hnap_cordic {} hnap_divu {FRAC=0} hnap_divu {FRAC=24}} {
    set tag $top
    if {$gen ne ""} { set tag "${top}_[string map {= {}} $gen]" }
    read_verilog $root/rtl/$top.v
    if {$gen ne ""} {
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context -generic $gen
    } else {
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context
    }
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/${tag}_util.rpt
    report_timing_summary -file $out/${tag}_timing.rpt
    set fd [open $out/${tag}_summary.txt w]
    puts $fd "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
    puts $fd "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
    puts $fd "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
    puts $fd "DSP=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
    puts $fd "CARRY4=[llength [get_cells -hier -filter {REF_NAME == CARRY4}]]"
    close $fd
    close_design
    remove_files [get_files]
}
