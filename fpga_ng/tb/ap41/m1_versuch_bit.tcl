# Versuchsbitstrom M1 aus dem verdrahteten Stand schreiben (ohne die Zeitprüfung von build_hw.tcl).
# Aufruf (in hnap.slice): vivado -mode batch -nojournal -log <log> -source m1_versuch_bit.tcl -tclargs <post_route.dcp> <zielordner>
# Grund: der Bau vom 2026-11-27 14:42 verfehlt rx_clk (Vorgabe 4 ns = 250 MHz) um 0,285 ns in axi_ad9361_0/i_tx/dac_rate_cnt
# (12 Endpunkte). Die Boards laufen mit 2,048 MS/s, der Schnittstellentakt liegt dabei bei wenigen MHz. clk_fpga_0 ist erfüllt.
# Nur für den Laborversuch; kein Ersatz für einen Bau mit erfüllter Zeitvorgabe.
set_param general.maxThreads 4
set dcp [lindex $argv 0]
set out [lindex $argv 1]
file mkdir $out
open_checkpoint $dcp
foreach c [lsort [get_clocks]] {
    set ps [get_timing_paths -quiet -max_paths 1 -nworst 1 -setup -to [get_clocks $c]]
    set ph [get_timing_paths -quiet -max_paths 1 -nworst 1 -hold  -to [get_clocks $c]]
    set ws [expr {[llength $ps] ? [get_property SLACK $ps] : "n/a"}]
    set wh [expr {[llength $ph] ? [get_property SLACK $ph] : "n/a"}]
    set nf [llength [get_timing_paths -quiet -max_paths 100000 -setup -slack_lesser_than 0 -to [get_clocks $c]]]
    puts "M1BIT takt $c periode [get_property PERIOD [get_clocks $c]] wns $ws whs $wh setup_verletzt $nf"
}
foreach p [get_timing_paths -quiet -max_paths 100000 -setup -slack_lesser_than 0] {
    puts "M1BIT verletzt [get_property SLACK $p] [get_property STARTPOINT_PIN $p] -> [get_property ENDPOINT_PIN $p]"
}
write_bitstream -force $out/hnap_ng_m1.bit
set bif $out/hnap_ng_m1.bif
set fh [open $bif w]
puts $fh "all:\n\{\n    $out/hnap_ng_m1.bit\n\}"
close $fh
set bootgen bootgen
if {[info exists ::env(XILINX_VIVADO)] && [file exists $::env(XILINX_VIVADO)/bin/bootgen]} {
    set bootgen $::env(XILINX_VIVADO)/bin/bootgen
}
if {[catch {exec $bootgen -image $bif -arch zynq -process_bitstream bin -w on} res]} {
    puts $res
    error "bootgen fehlgeschlagen"
}
puts $res
puts "M1BIT fertig"
