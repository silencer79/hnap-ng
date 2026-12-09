# synth_ooc.tcl - Out-of-context-Synthese und Implementierung von ng_tx_slot (ng_mapper, ng_cellmap, ng_ofdm_tx mit
# hnap_fft64 aus fpga/rtl, ng_txlp) fuer xc7z020clg400-1 bei 10 ns (PHY-Takt 100 MHz). Nur informativ, Aufruf ueber
# "make synth" (run_tx_slot.py --synth):
#   vivado -mode batch -source synth_ooc.tcl -tclargs <ng-wurzel> <fpga-wurzel> <ausgabeverzeichnis>
# Ein- und Ausgaenge mit 2 ns Verzoegerung gegen den Takt (Annahme: Nachbarmodule mit Registern am Rand).
set ng   [lindex $argv 0]
set fpga [lindex $argv 1]
set out  [lindex $argv 2]
file mkdir $out
cd $out
foreach f {schlitz_map.hex schlitz_ref.hex schlitz_pilot.hex schlitz_g33.hex} {
    file copy -force $ng/rtl/rom/$f $out/$f
}
file copy -force $fpga/rtl/rom/twiddle64_tx_s20p18.hex $out/twiddle64_tx_s20p18.hex
set xdc [open $out/takt.xdc w]
puts $xdc {create_clock -name clk -period 10.000 [get_ports clk]}
puts $xdc {set_input_delay -clock clk 2.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $xdc {set_output_delay -clock clk 2.000 [get_ports -filter {DIRECTION == OUT}]}
close $xdc

read_verilog [list $ng/rtl/ng_cellmap.v $ng/rtl/ng_mapper.v $ng/rtl/ng_ofdm_tx.v $ng/rtl/ng_txlp.v \
                   $ng/rtl/ng_tx_slot.v $fpga/rtl/hnap_fft64.v]
read_xdc -mode out_of_context $out/takt.xdc
synth_design -top ng_tx_slot -part xc7z020clg400-1 -mode out_of_context
report_utilization -file $out/synth_util.rpt
report_timing_summary -file $out/synth_timing.rpt
set wns_syn [get_property SLACK [get_timing_paths -max_paths 1 -setup]]

opt_design
place_design
route_design
report_utilization -file $out/impl_util.rpt
report_utilization -hierarchical -file $out/impl_util_hier.rpt
report_timing_summary -max_paths 5 -file $out/impl_timing.rpt
report_ram_utilization -file $out/impl_ram.rpt

proc zahl {filter} { return [llength [get_cells -hier -filter $filter]] }
set p  [lindex [get_timing_paths -max_paths 1 -setup] 0]
set ph [lindex [get_timing_paths -max_paths 1 -hold] 0]
set p_int [lindex [get_timing_paths -max_paths 1 -setup -from [all_registers] -to [all_registers]] 0]

set sum [open $out/summary.txt w]
puts $sum "Teil xc7z020clg400-1, out of context, Takt 10,000 ns, E/A-Verzoegerung 2 ns"
puts $sum "WNS nach Synthese: [format %.3f $wns_syn] ns"
puts $sum "WNS nach Verdrahtung: [format %.3f [get_property SLACK $p]] ns ([get_property LOGIC_LEVELS $p] Logikstufen, [get_property STARTPOINT_PIN $p] -> [get_property ENDPOINT_PIN $p])"
puts $sum "WNS Register -> Register: [format %.3f [get_property SLACK $p_int]] ns ([get_property LOGIC_LEVELS $p_int] Logikstufen, [get_property STARTPOINT_PIN $p_int] -> [get_property ENDPOINT_PIN $p_int])"
puts $sum "WHS nach Verdrahtung: [format %.3f [get_property SLACK $ph]] ns"
puts $sum "Belegung nach Verdrahtung (report_utilization -hierarchical; Total LUTs = Slice LUTs):"
set fh [open $out/impl_util_hier.rpt r]
foreach zeile [split [read $fh] "\n"] {
    if {[llength [split $zeile "|"]] >= 12} { puts $sum "  $zeile" }
}
close $fh
puts $sum "Schlechtester Weg je Teil (Ziel = Register, Speicher oder DSP des Teils):"
foreach {name filt} {u_ofdm_ohne_fft {NAME =~ u_ofdm/* && NAME !~ u_ofdm/u_fft/*} u_ofdm/u_fft {NAME =~ u_ofdm/u_fft/*} u_lp {NAME =~ u_lp/*} u_map {NAME =~ u_map/*} oben {NAME !~ */*}} {
    set ziel [get_cells -hier -filter "IS_SEQUENTIAL && $filt"]
    if {[llength $ziel] == 0} { continue }
    set pp [lindex [get_timing_paths -max_paths 1 -setup -to $ziel] 0]
    puts $sum "  $name: [format %.3f [get_property SLACK $pp]] ns ([get_property LOGIC_LEVELS $pp] Logikstufen, [get_property STARTPOINT_PIN $pp] -> [get_property ENDPOINT_PIN $pp])"
}
puts $sum "DSP-Zellen: [zahl {REF_NAME =~ DSP48*}], Latches (LDCE/LDPE): [zahl {REF_NAME =~ LD*}], Blockspeicher: [zahl {REF_NAME =~ RAMB*}]"
puts $sum "DSP48 (Zelle: AREG BREG MREG PREG, OPMODEREG):"
foreach c [get_cells -hier -filter {REF_NAME =~ DSP48*}] {
    puts $sum "  $c: A [get_property AREG $c] B [get_property BREG $c] M [get_property MREG $c] P [get_property PREG $c], OPMODEREG [get_property OPMODEREG $c]"
}
puts $sum "Blockspeicher (Zelle: Typ, Ausgangsregister DOA_REG/DOB_REG):"
foreach c [get_cells -hier -filter {REF_NAME =~ RAMB*}] {
    puts $sum "  $c: [get_property REF_NAME $c], DOA_REG [get_property DOA_REG $c], DOB_REG [get_property DOB_REG $c]"
}
close $sum
