# synth_ooc.tcl - Out-of-context-Synthese des Empfangs-Backends (AP-23, nur informativ: Ressourcen und
# Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis>
# Synthetisiert werden hnap_rx_backend (mit Demapper, Viterbi, Softbuf, Zellen-FIFO, Descrambler/CRC,
# Paketbau; ohne hnap_ilv_rom und hnap_rxq) und die vier Moduldateien von AP-23 einzeln.
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
set sum [open $out/summary.txt w]
set rtl $root/rtl
set all [list $rtl/hnap_rx_backend.v $rtl/hnap_cellfifo.v $rtl/hnap_softbuf.v $rtl/hnap_descr_crc.v \
             $rtl/hnap_scrambler.v $rtl/hnap_crc_liquid.v $rtl/hnap_rxq_pack.v $rtl/hnap_demap_soft.v \
             $rtl/hnap_viterbi27.v]
foreach top {hnap_rx_backend hnap_cellfifo hnap_softbuf hnap_descr_crc} {
    read_verilog $all
    if {$top eq "hnap_rx_backend"} {
        # ROM-Dateien des Demappers (Nachbar-Tabellen) liegen in rtl/rom
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context \
            -generic "SOFTTAB16_FILE=\"$rtl/rom/softtab_16.hex\"" \
            -generic "SOFTTAB64_FILE=\"$rtl/rom/softtab_64.hex\"" \
            -generic "SOFTTAB256_FILE=\"$rtl/rom/softtab_256.hex\""
    } else {
        synth_design -top $top -part xc7z020clg400-1 -mode out_of_context
    }
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/${top}_util.rpt
    report_utilization -hierarchical -file $out/${top}_util_hier.rpt
    report_timing_summary -file $out/${top}_timing.rpt
    puts $sum "\[$top\]"
    puts $sum "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
    puts $sum "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
    puts $sum "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DMEM || PRIMITIVE_GROUP == LUTRAM}]]"
    puts $sum "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
    puts $sum "DSP48=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
    puts $sum "RAMB36=[llength [get_cells -hier -filter {REF_NAME =~ RAMB36*}]]"
    puts $sum "RAMB18=[llength [get_cells -hier -filter {REF_NAME =~ RAMB18*}]]"
    close_design
    remove_files [get_files]
}
close $sum
