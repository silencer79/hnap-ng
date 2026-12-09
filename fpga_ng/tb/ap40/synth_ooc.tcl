# synth_ooc.tcl - Out-of-context-Synthese von hnap_top (AP-40, nur informativ: Ressourcen und Zeitabschaetzung;
# kein Abnahmekriterium, nicht Teil von "make all"; Board-Build, XDC und report_cdc gehoeren zu AP-41).
#   cd <dir mit rtl/rom/*.hex (seit Stufe 4 einschliesslich FMT_M1)> && vivado -mode batch -source synth_ooc.tcl \
#       -tclargs <fpga-wurzel> <ausgabe>
# Takte: clk 10 ns (FCLK0), l_clk 4 ns (ARCH §4.4: create_clock 4 ns deckt 61,44 MS/s x 4 beim dig_tune).
# Die beiden Domaenen sind hier pauschal asynchron erklaert (nur fuer die Schaetzung; AP-41 setzt die
# Einzel-Ausnahmen nach ARCH §4.4).
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
foreach f [glob $root/rtl/hnap_*.v] {
    if {[file tail $f] ne "hnap_rx_top.v"} { read_verilog $f }
}
synth_design -top hnap_top -part xc7z020clg400-1 -mode out_of_context
create_clock -name clk -period 10.000 [get_ports clk]
create_clock -name l_clk -period 4.000 [get_ports l_clk]
set_clock_groups -asynchronous -group [get_clocks clk] -group [get_clocks l_clk]
report_utilization -file $out/util.rpt
report_utilization -hierarchical -hierarchical_depth 3 -file $out/util_hier.rpt
report_timing_summary -max_paths 10 -file $out/timing.rpt
set fd [open $out/summary.txt w]
puts $fd "hnap_top (HNAP_DBG = 1), xc7z020clg400-1, out-of-context, nur Synthese"
puts $fd "WNS_clk_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup -group clk]]"
puts $fd "WNS_l_clk_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup -group l_clk]]"
puts $fd "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
puts $fd "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DISTRIBUTED_RAM || PRIMITIVE_GROUP == DMEM}]]"
puts $fd "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
puts $fd "DSP=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
puts $fd "RAMB36=[llength [get_cells -hier -filter {REF_NAME =~ RAMB36*}]]"
puts $fd "RAMB18=[llength [get_cells -hier -filter {REF_NAME =~ RAMB18*}]]"
close $fd
