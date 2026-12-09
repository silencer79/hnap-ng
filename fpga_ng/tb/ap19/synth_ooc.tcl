# synth_ooc.tcl - Out-of-context-Synthese von hnap_nco, hnap_rx_ringbuf, hnap_rx_load (AP-19, nur
# informativ: Ressourcen und Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis>
# sin1024.hex muss im Arbeitsverzeichnis liegen (ROM_FILE-Vorgabe; "make synth" kopiert sie).
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
foreach {top files} {hnap_nco {hnap_nco.v} hnap_rx_ringbuf {hnap_rx_ringbuf.v} hnap_rx_load {hnap_rx_load.v hnap_nco.v}} {
    foreach f $files { read_verilog $root/rtl/$f }
    synth_design -top $top -part xc7z020clg400-1 -mode out_of_context
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/${top}_util.rpt
    report_timing_summary -file $out/${top}_timing.rpt
    set fd [open $out/${top}_summary.txt w]
    puts $fd "WNS_NS=[get_property SLACK [get_timing_paths -max_paths 1 -setup]]"
    puts $fd "LUT=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}]]"
    puts $fd "LUTRAM=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == DISTRIBUTED_RAM || PRIMITIVE_GROUP == DMEM}]]"
    puts $fd "FF=[llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]"
    puts $fd "DSP=[llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]"
    puts $fd "RAMB=[llength [get_cells -hier -filter {REF_NAME =~ RAMB*}]]"
    puts $fd "CARRY4=[llength [get_cells -hier -filter {REF_NAME == CARRY4}]]"
    close $fd
    close_design
    remove_files [get_files]
}
