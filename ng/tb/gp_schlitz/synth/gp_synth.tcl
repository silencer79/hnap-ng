# gp_synth.tcl – Gegenprüfung: nur synth_design (out of context, xc7z020clg400-1) von ng_tx_slot und ng_rx_slot (BEOB = 0);
# gesucht: Latches, nicht erkannte Blockspeicher (RAM in Registern), DSP ohne A/B/M/P-Register, Meldungen Synth 8-*
#   vivado -mode batch -nojournal -source gp_synth.tcl -tclargs <ng> <fpga> <ausgabe> <top>
set ng   [lindex $argv 0]
set fpga [lindex $argv 1]
set out  [lindex $argv 2]
set top  [lindex $argv 3]
file mkdir $out
cd $out
foreach f {schlitz_ref.hex schlitz_vt.hex schlitz_v.hex schlitz_w64.hex schlitz_pilot.hex schlitz_ab2.hex schlitz_ab4.hex schlitz_ab6.hex schlitz_ab8.hex schlitz_map.hex schlitz_g33.hex} {
    file copy -force $ng/rtl/rom/$f $out/$f
}
foreach f {sin1024.hex twiddle64.hex twiddle64_tx_s20p18.hex} { file copy -force $fpga/rtl/rom/$f $out/$f }
if {$top eq "ng_rx_slot"} {
    set q {}
    foreach m {ng_rx_slot ng_ref_est ng_wiener ng_eq ng_demap_ml ng_softbuf} { lappend q $ng/rtl/$m.v }
    foreach m {hnap_rx_ringbuf hnap_rx_load hnap_nco hnap_fft64 hnap_cordic hnap_divu} { lappend q $fpga/rtl/$m.v }
    read_verilog $q
    synth_design -top $top -part xc7z020clg400-1 -mode out_of_context -generic BEOB=0
} else {
    read_verilog [list $ng/rtl/ng_cellmap.v $ng/rtl/ng_mapper.v $ng/rtl/ng_ofdm_tx.v $ng/rtl/ng_txlp.v $ng/rtl/ng_tx_slot.v $fpga/rtl/hnap_fft64.v]
    synth_design -top $top -part xc7z020clg400-1 -mode out_of_context
}
report_utilization -file $out/synth_util.rpt
report_utilization -hierarchical -file $out/synth_util_hier.rpt
set sum [open $out/gp_summary.txt w]
puts $sum "Latches: [llength [get_cells -hier -filter {REF_NAME =~ LD*}]]"
puts $sum "Blockspeicher: [llength [get_cells -hier -filter {REF_NAME =~ RAMB*}]]"
foreach c [get_cells -hier -filter {REF_NAME =~ RAMB*}] { puts $sum "  RAM $c [get_property REF_NAME $c] DOA_REG [get_property DOA_REG $c] DOB_REG [get_property DOB_REG $c]" }
puts $sum "LUT-RAM-Zellen: [llength [get_cells -hier -filter {REF_NAME =~ RAM*M* || REF_NAME =~ RAM32* || REF_NAME =~ RAM64* || REF_NAME =~ RAM128* || REF_NAME =~ RAM256*}]]"
puts $sum "DSP: [llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
foreach c [get_cells -hier -filter {REF_NAME =~ DSP48*}] { puts $sum "  DSP $c A [get_property AREG $c] B [get_property BREG $c] M [get_property MREG $c] P [get_property PREG $c] USE_MULT [get_property USE_MULT $c]" }
puts $sum "FF ohne Reset-/Setzeingang (FDRE mit R = GND) je Instanz der obersten Ebene:"
foreach i [get_cells -filter {IS_PRIMITIVE == 0}] {
    set ff [get_cells -hier -filter "REF_NAME =~ FD* && NAME =~ $i/*"]
    set ohne 0
    foreach f $ff { set n [get_nets -of [get_pins $f/R] -quiet]; if {$n eq "" || [string match "*const0*" $n] || [string match "*GND*" $n]} { incr ohne } }
    puts $sum "  $i: [llength $ff] FF, davon ohne Rücksetzeingang $ohne"
}
close $sum
