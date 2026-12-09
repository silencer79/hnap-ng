# synth_ooc.tcl - Out-of-context-Synthese von hnap_fft64 (AP-14, nur informativ: Ressourcen und
# Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis> <rom16> <rom18>
set root [lindex $argv 0]
set out  [lindex $argv 1]
set rom16 [lindex $argv 2]
set rom18 [lindex $argv 3]
file mkdir $out
foreach {tag dw inv twf rom} [list rx_dw24_fwd 24 0 16 $rom16 tx_dw25_inv 25 1 16 $rom16 tx_dw27_inv_twf18 27 1 18 $rom18] {
    read_verilog $root/rtl/hnap_fft64.v
    synth_design -top hnap_fft64 -part xc7z020clg400-1 -mode out_of_context \
        -generic DW=$dw -generic INVERSE=$inv -generic TWF=$twf -generic "TW_FILE=\"$rom\""
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/${tag}_util.rpt
    report_timing_summary -file $out/${tag}_timing.rpt
    set fd [open $out/${tag}_summary.txt w]
    puts $fd "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
    puts $fd "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
    puts $fd "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DMEM || PRIMITIVE_GROUP == LUTRAM}]]"
    puts $fd "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
    puts $fd "DSP=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
    puts $fd "RAMB36=[llength [get_cells -hier -filter {REF_NAME =~ RAMB36*}]]"
    puts $fd "RAMB18=[llength [get_cells -hier -filter {REF_NAME =~ RAMB18*}]]"
    puts $fd "CARRY4=[llength [get_cells -hier -filter {REF_NAME == CARRY4}]]"
    close $fd
    close_design
    remove_files [get_files]
}
