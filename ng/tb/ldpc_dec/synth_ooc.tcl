# synth_ooc.tcl - Out-of-context-Synthese und Implementierung von ng_ldpc_dec (Eingangsstufe, Wiederholungspuffer,
# Kern) + ng_ldpc_rom (Rahmen synth_top.v) für xc7z020clg400-1 bei 10 ns (PHY-Takt 100 MHz). Aufruf über
# "make synth" (run_ldpc_dec.py --synth):
#   vivado -mode batch -source synth_ooc.tcl -tclargs <ng-wurzel> <ausgabeverzeichnis>
# Ein- und Ausgänge mit 2 ns Verzögerung gegen den Takt (Annahme: Nachbarmodule mit Registern am Rand).
set ng  [lindex $argv 0]
set out [lindex $argv 1]
file mkdir $out
cd $out
file copy -force $ng/rtl/rom/ldpc_kanten.hex  $out/ldpc_kanten.hex
file copy -force $ng/rtl/rom/ldpc_tabelle.hex $out/ldpc_tabelle.hex
set xdc [open $out/takt.xdc w]
puts $xdc {create_clock -name clk -period 10.000 [get_ports clk]}
puts $xdc {set_input_delay -clock clk 2.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $xdc {set_output_delay -clock clk 2.000 [get_ports -filter {DIRECTION == OUT}]}
close $xdc

read_verilog [list $ng/rtl/ng_ldpc_rom.v $ng/rtl/ng_ldpc_dec_ram.v $ng/rtl/ng_ldpc_dec_vz.v $ng/rtl/ng_ldpc_dec_spur.v \
                   $ng/rtl/ng_ldpc_dec_core.v $ng/rtl/ng_ldpc_dec_harq.v $ng/rtl/ng_ldpc_dec_in.v \
                   $ng/rtl/ng_ldpc_dec.v $ng/tb/ldpc_dec/synth_top.v]
read_xdc -mode out_of_context $out/takt.xdc
synth_design -top ng_ldpc_dec_synth -part xc7z020clg400-1 -mode out_of_context
report_utilization -file $out/synth_util.rpt
report_timing_summary -file $out/synth_timing.rpt
set wns_syn [get_property SLACK [get_timing_paths -max_paths 1 -setup]]

opt_design
place_design
route_design
report_utilization -file $out/impl_util.rpt
report_utilization -hierarchical -hierarchical_depth 3 -file $out/impl_util_hier.rpt
report_timing_summary -max_paths 5 -file $out/impl_timing.rpt
report_ram_utilization -file $out/impl_ram.rpt

proc zahl {filter} { return [llength [get_cells -hier -filter $filter]] }
set p  [lindex [get_timing_paths -max_paths 1 -setup] 0]
set ph [lindex [get_timing_paths -max_paths 1 -hold] 0]
set p_int [lindex [get_timing_paths -max_paths 1 -setup -from [all_registers] -to [all_registers]] 0]
set p_in  [lindex [get_timing_paths -max_paths 1 -setup -from [all_registers] -to [all_registers] \
                   -through [get_cells -hier -filter {NAME =~ u_dec/u_in* || NAME =~ u_dec/u_harq*}]] 0]

set sum [open $out/summary.txt w]
puts $sum "Teil xc7z020clg400-1, out of context, Takt 10,000 ns, E/A-Verzögerung 2 ns"
puts $sum "WNS nach Synthese: [format %.3f $wns_syn] ns"
puts $sum "WNS nach Verdrahtung: [format %.3f [get_property SLACK $p]] ns ([get_property LOGIC_LEVELS $p] Logikstufen, [get_property STARTPOINT_PIN $p] -> [get_property ENDPOINT_PIN $p])"
puts $sum "WNS Register -> Register: [format %.3f [get_property SLACK $p_int]] ns ([get_property LOGIC_LEVELS $p_int] Logikstufen, [get_property STARTPOINT_PIN $p_int] -> [get_property ENDPOINT_PIN $p_int])"
if {$p_in ne ""} {
    puts $sum "WNS durch Eingangsstufe/Puffer: [format %.3f [get_property SLACK $p_in]] ns ([get_property LOGIC_LEVELS $p_in] Logikstufen, [get_property STARTPOINT_PIN $p_in] -> [get_property ENDPOINT_PIN $p_in])"
}
puts $sum "WHS nach Verdrahtung: [format %.3f [get_property SLACK $ph]] ns"
puts $sum "Belegung nach Verdrahtung (report_utilization -hierarchical, Tiefe 3; Total LUTs = Slice LUTs):"
set fh [open $out/impl_util_hier.rpt r]
foreach zeile [split [read $fh] "\n"] {
    if {[llength [split $zeile "|"]] >= 12} { puts $sum "  $zeile" }
}
close $fh
puts $sum "DSP-Zellen: [zahl {REF_NAME =~ DSP48*}], Latches (LDCE/LDPE): [zahl {REF_NAME =~ LD*}], SRLC32E: [zahl {REF_NAME == SRLC32E}], SRL16E: [zahl {REF_NAME == SRL16E}]"
puts $sum "Blockspeicher (Zelle: Typ, Ausgangsregister DOA_REG/DOB_REG):"
foreach c [lsort [get_cells -hier -filter {REF_NAME =~ RAMB*}]] {
    puts $sum "  $c: [get_property REF_NAME $c], DOA_REG [get_property DOA_REG $c], DOB_REG [get_property DOB_REG $c]"
}
close $sum
