# synth_dbg.tcl - Out-of-context-Synthese von hnap_dbg mit HNAP_DBG = 0 bzw. 1 (AP-32)
#   vivado -mode batch -source synth_dbg.tcl -tclargs <HNAP_DBG> <ausgabeverzeichnis>
# Prueft PLAN AP-32 "mit HNAP_DBG = 0 synthetisiert das Design ohne diese Module":
# Ausgabe: util_<n>.rpt (hierarchisch), cells_<n>.txt (Instanzen nach Modul), timing_<n>.rpt.
set dbg  [lindex $argv 0]
set out  [file normalize [lindex $argv 1]]
set here [file dirname [file normalize [info script]]]
set rtl  [file normalize "$here/../../rtl"]
file mkdir $out
# $readmemh mit blossem Dateinamen (ARCH §6): Arbeitsverzeichnis rtl/rom
cd "$rtl/rom"
foreach f {hnap_dbg hnap_dbg_ring hnap_loop hnap_nco hnap_trace hnap_rxq_pack hnap_fec_job
           hnap_scrambler hnap_crc_liquid} {
    read_verilog "$rtl/$f.v"
}
synth_design -top hnap_dbg -part xc7z020clg400-1 -mode out_of_context -generic HNAP_DBG=$dbg \
    -flatten_hierarchy none
create_clock -name clk -period 10.0 [get_ports clk]
report_utilization -hierarchical -file "$out/util_$dbg.rpt"
report_utilization -file "$out/util_flat_$dbg.rpt"
report_timing_summary -file "$out/timing_$dbg.rpt"
set fh [open "$out/cells_$dbg.txt" w]
foreach c [get_cells -hierarchical -filter {IS_PRIMITIVE == 0}] {
    puts $fh "[get_property REF_NAME $c] $c"
}
puts $fh "PRIMITIVE_COUNT [llength [get_cells -hierarchical -filter {IS_PRIMITIVE == 1}]]"
puts $fh "RAMB [llength [get_cells -hierarchical -filter {REF_NAME =~ RAMB*}]]"
puts $fh "DSP [llength [get_cells -hierarchical -filter {REF_NAME =~ DSP*}]]"
close $fh
