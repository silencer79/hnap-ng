# synth_ooc.tcl - Out-of-context-Synthese von hnap_ofdm_tx (AP-21, nur informativ: Ressourcen und
# Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis>
# ROM-Dateien mit absolutem Pfad (ARCH §6 Konventionen; TW_FILE liegt seit Stufe 4 in rtl/rom/, §17 W1).
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
set rom $root/rtl/rom
set tw  $root/rtl/rom/twiddle64_tx_s20p18.hex
set fd [open $out/summary.txt w]
foreach {tag top} {ofdm_tx hnap_ofdm_tx preamble_rom hnap_preamble_rom} {
    foreach f {hnap_ofdm_tx.v hnap_preamble_rom.v hnap_fft64.v hnap_cellmap.v hnap_mseq.v} {
        read_verilog $root/rtl/$f
    }
    if {$top eq "hnap_ofdm_tx"} {
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context \
            -generic "TW_FILE=\"$tw\"" -generic "PRE_FILE=\"$rom/preamble_i16.hex\"" \
            -generic "S0_FILE=\"$rom/s0_sign.hex\"" -generic "S1_FILE=\"$rom/s1_sign.hex\""
    } else {
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context \
            -generic "ROM_FILE=\"$rom/preamble_i16.hex\""
    }
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/${tag}_util.rpt
    report_utilization -hierarchical -file $out/${tag}_util_hier.rpt
    report_timing_summary -file $out/${tag}_timing.rpt
    puts $fd "\[$tag\]"
    puts $fd "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
    puts $fd "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
    puts $fd "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DMEM || PRIMITIVE_GROUP == LUTRAM}]]"
    puts $fd "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
    puts $fd "DSP=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
    puts $fd "RAMB36=[llength [get_cells -hier -filter {REF_NAME =~ RAMB36*}]]"
    puts $fd "RAMB18=[llength [get_cells -hier -filter {REF_NAME =~ RAMB18*}]]"
    close_design
    remove_files [get_files]
}
close $fd
