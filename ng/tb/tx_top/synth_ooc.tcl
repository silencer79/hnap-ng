# synth_ooc.tcl - Out-of-context-Synthese und Implementierung von ng_tx_top (ng_tx_ctl, ng_tx_coder mit ng_ldpc_enc,
# hnap_symtab, hnap_mapper, ng_mapper, hnap_ofdm_tx und ng_ofdm_tx mit je einer hnap_fft64, ng_txlp, hnap_ptt) fuer
# xc7z020clg400-1 bei 10 ns (PHY-Takt 100 MHz). Aufruf ueber "make synth" (run_tx_top.py --synth):
#   vivado -mode batch -source synth_ooc.tcl -tclargs <ng-wurzel> <fpga_ng-wurzel> <ausgabeverzeichnis>
# Ein- und Ausgaenge mit 2 ns Verzoegerung gegen den Takt (Annahme: Nachbarmodule in ng_core mit Registern am Rand;
# TXMEM, ng_ldpc_rom und die Register liegen ausserhalb). Hoechstens 4 Rechenfaeden (CLAUDE.md).
set ng  [lindex $argv 0]
set fn  [lindex $argv 1]
set out [lindex $argv 2]
set_param general.maxThreads 4
file mkdir $out
cd $out
foreach f {symtab_ng1.hex schlitz_map.hex schlitz_ref.hex schlitz_pilot.hex schlitz_g33.hex} {
    file copy -force $ng/rtl/rom/$f $out/$f
}
foreach f {const_qpsk_s20p8.hex const_qam16_s20p8.hex const_qam64_s20p8.hex const_qam256_s20p8.hex s0_sign.hex
           s1_sign.hex twiddle64_tx_s20p18.hex preamble_i16.hex} {
    file copy -force $fn/rtl/rom/$f $out/$f
}
set xdc [open $out/takt.xdc w]
puts $xdc {create_clock -name clk -period 10.000 [get_ports clk]}
puts $xdc {set_input_delay -clock clk 2.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $xdc {set_output_delay -clock clk 2.000 [get_ports -filter {DIRECTION == OUT}]}
close $xdc

set quellen {}
foreach m {ng_tx_top ng_tx_ctl ng_tx_coder ng_ldpc_enc ng_mapper ng_cellmap ng_ofdm_tx ng_txlp} {
    lappend quellen $ng/rtl/$m.v
}
foreach m {hnap_symtab hnap_mapper hnap_cellmap hnap_ofdm_tx hnap_fft64 hnap_preamble_rom hnap_mseq hnap_ptt
           hnap_crc_liquid hnap_scrambler hnap_conv_enc} {
    lappend quellen $fn/rtl/$m.v
}
read_verilog $quellen
read_xdc -mode out_of_context $out/takt.xdc
synth_design -top ng_tx_top -part xc7z020clg400-1 -mode out_of_context
report_utilization -file $out/synth_util.rpt
report_timing_summary -file $out/synth_timing.rpt
set wns_syn [get_property SLACK [get_timing_paths -max_paths 1 -setup]]

opt_design
place_design
route_design
report_utilization -file $out/impl_util.rpt
report_utilization -hierarchical -file $out/impl_util_hier.rpt
report_timing_summary -max_paths 10 -file $out/impl_timing.rpt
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
foreach {name filt} {
    u_ctl            {NAME =~ u_ctl/*}
    u_coder_ohne_enc {NAME =~ u_coder/* && NAME !~ u_coder/u_ldpc/*}
    u_coder/u_ldpc   {NAME =~ u_coder/u_ldpc/*}
    u_ofdm_ohne_fft  {NAME =~ u_ofdm/* && NAME !~ u_ofdm/u_fft/*}
    u_ofdm/u_fft     {NAME =~ u_ofdm/u_fft/*}
    u_ngofdm_ohne_fft {NAME =~ u_ngofdm/* && NAME !~ u_ngofdm/u_fft/*}
    u_ngofdm/u_fft   {NAME =~ u_ngofdm/u_fft/*}
    u_lp             {NAME =~ u_lp/*}
    u_mapper         {NAME =~ u_mapper/*}
    u_ngmap          {NAME =~ u_ngmap/*}
    u_symtab         {NAME =~ u_symtab/*}
    u_ptt            {NAME =~ u_ptt/*}
} {
    set ziel [get_cells -hier -filter "IS_SEQUENTIAL && $filt"]
    if {[llength $ziel] == 0} { continue }
    set pp [lindex [get_timing_paths -max_paths 1 -setup -to $ziel] 0]
    puts $sum "  $name: [format %.3f [get_property SLACK $pp]] ns ([get_property LOGIC_LEVELS $pp] Logikstufen, [get_property STARTPOINT_PIN $pp] -> [get_property ENDPOINT_PIN $pp])"
}
puts $sum "DSP-Zellen: [zahl {REF_NAME =~ DSP48*}], Latches (LDCE/LDPE): [zahl {REF_NAME =~ LD*}], Blockspeicher-Zellen: [zahl {REF_NAME =~ RAMB*}]"
puts $sum "Blockspeicher (Zelle: Typ, Ausgangsregister DOA_REG/DOB_REG):"
foreach c [get_cells -hier -filter {REF_NAME =~ RAMB*}] {
    puts $sum "  $c: [get_property REF_NAME $c], DOA_REG [get_property DOA_REG $c], DOB_REG [get_property DOB_REG $c]"
}
puts $sum "Bitspeicher tx_bit_ram (u_coder/bit_mem*): [llength [get_cells -hier -filter {NAME =~ u_coder/bit_mem* && REF_NAME =~ RAMB*}]] Blockspeicher-Zelle(n), Typ [lsort -unique [get_property REF_NAME [get_cells -hier -filter {NAME =~ u_coder/bit_mem* && REF_NAME =~ RAMB*}]]]"
puts $sum "DSP48 (Zelle: AREG BREG MREG PREG):"
foreach c [get_cells -hier -filter {REF_NAME =~ DSP48*}] {
    puts $sum "  $c: A [get_property AREG $c] B [get_property BREG $c] M [get_property MREG $c] P [get_property PREG $c]"
}
puts $sum "Die 10 schlechtesten Wege (Register -> Register):"
foreach pp [get_timing_paths -max_paths 10 -nworst 1 -setup -from [all_registers] -to [all_registers]] {
    puts $sum "  [format %.3f [get_property SLACK $pp]] ns ([get_property LOGIC_LEVELS $pp] Logikstufen) [get_property STARTPOINT_PIN $pp] -> [get_property ENDPOINT_PIN $pp]"
}
close $sum
