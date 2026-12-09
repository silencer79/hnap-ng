# synth_ooc.tcl - Out-of-context-Synthese von hnap_tx_top und hnap_tx_ctl (AP-22, nur informativ: Ressourcen und
# Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis>
# ROM-Dateien mit absolutem Pfad (ARCH §6 Konventionen; Konstellationen s20.8 und Drehfaktoren s20.18 liegen seit
# Stufe 4 in rtl/rom/, ARCH §17 W1). hnap_ilv_rom (Port a) und hnap_axil_regs (TXMEM) liegen ausserhalb von hnap_tx_top.
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
set rom $root/rtl/rom
set req $root/rtl/rom
set fd [open $out/summary.txt w]
set files {hnap_tx_top.v hnap_tx_ctl.v hnap_symtab.v hnap_tx_coder.v hnap_mapper.v hnap_ofdm_tx.v hnap_ptt.v
           hnap_cellmap.v hnap_conv_enc.v hnap_crc_liquid.v hnap_scrambler.v hnap_fft64.v hnap_mseq.v
           hnap_preamble_rom.v}
foreach {tag top} {tx_top hnap_tx_top tx_ctl hnap_tx_ctl} {
    foreach f $files {
        read_verilog $root/rtl/$f
    }
    if {$top eq "hnap_tx_top"} {
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context \
            -generic "SYMTAB_FILE=\"$rom/symtab_v1.hex\"" \
            -generic "QPSK_FILE=\"$req/const_qpsk_s20p8.hex\"" -generic "QAM16_FILE=\"$req/const_qam16_s20p8.hex\"" \
            -generic "QAM64_FILE=\"$req/const_qam64_s20p8.hex\"" -generic "QAM256_FILE=\"$req/const_qam256_s20p8.hex\"" \
            -generic "S0_FILE=\"$rom/s0_sign.hex\"" -generic "S1_FILE=\"$rom/s1_sign.hex\"" \
            -generic "TW_FILE=\"$req/twiddle64_tx_s20p18.hex\"" -generic "PRE_FILE=\"$rom/preamble_i16.hex\""
    } else {
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context
    }
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/${tag}_util.rpt
    report_utilization -hierarchical -file $out/${tag}_util_hier.rpt
    report_timing_summary -file $out/${tag}_timing.rpt
    set u [open $out/${tag}_util.rpt r]
    set txt [read $u]
    close $u
    set lut "?"; set ff "?"
    regexp {\|\s*Slice LUTs\*?\s*\|\s*(\d+)} $txt -> lut
    regexp {\|\s*Slice Registers\s*\|\s*(\d+)} $txt -> ff
    puts $fd "\[$tag\]"
    puts $fd "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
    puts $fd "WHS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -hold]]"
    puts $fd "SLICE_LUT=$lut"
    puts $fd "SLICE_REG=$ff"
    puts $fd "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DMEM || PRIMITIVE_GROUP == LUTRAM}]]"
    puts $fd "DSP=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
    puts $fd "RAMB36=[llength [get_cells -hier -filter {REF_NAME =~ RAMB36*}]]"
    puts $fd "RAMB18=[llength [get_cells -hier -filter {REF_NAME =~ RAMB18*}]]"
    puts $fd "LATCH=[llength [get_cells -hier -filter {PRIMITIVE_TYPE =~ FLOP_LATCH.latch.*}]]"
    close_design
    remove_files [get_files]
}
close $fd
