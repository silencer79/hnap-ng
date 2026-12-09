# synth_ooc.tcl - Out-of-context-Synthese von hnap_eq_track und hnap_ctx_ram (AP-26, nur informativ:
# Ressourcen und Zeitabschaetzung bei 10 ns nach der Synthese; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis>
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
set rom $root/rtl/rom
set fd_all [open $out/summary.txt w]
foreach {top gen} [list hnap_eq_track [list DIV_FRAC=17 PN_FILE=\"$rom/pilot_pn.hex\" FITW_FILE=\"$rom/pilot_fit_w.hex\"] \
                        hnap_ctx_ram {}] {
    read_verilog $root/rtl/$top.v
    if {[llength $gen] > 0} {
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context -generic $gen
    } else {
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context
    }
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/${top}_util.rpt
    report_timing_summary -file $out/${top}_timing.rpt
    puts $fd_all "\[$top\]"
    puts $fd_all "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
    puts $fd_all "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
    puts $fd_all "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DMEM}]]"
    puts $fd_all "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
    puts $fd_all "DSP=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
    puts $fd_all "RAMB36=[llength [get_cells -hier -filter {REF_NAME =~ RAMB36*}]]"
    puts $fd_all "RAMB18=[llength [get_cells -hier -filter {REF_NAME =~ RAMB18*}]]"
    puts $fd_all "CARRY4=[llength [get_cells -hier -filter {REF_NAME == CARRY4}]]"
    close_design
    remove_files [get_files]
}
close $fd_all
