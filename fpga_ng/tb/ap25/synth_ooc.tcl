# synth_ooc.tcl - Out-of-context-Synthese von hnap_chest (AP-25, nur informativ: Ressourcen und
# Zeitabschaetzung bei 10 ns; kein Abnahmekriterium, nicht Teil von "make all").
#   vivado -mode batch -source synth_ooc.tcl -tclargs <fpga-wurzel> <ausgabeverzeichnis>
# Die ROM-Dateien werden ueber die Parameter PROJ_FILE/S1_FILE mit absolutem Pfad gesetzt.
# Zusaetzlich: hnap_chest mit hnap_cordic und hnap_divu #(FRAC = 17) als Gruppe (Wrapper
# tb/ap25/hnap_chest_grp.v, nur fuer diese Messung) - entspricht der Zeile
# "hnap_cordic, hnap_divu, hnap_chest" in ARCH §7.
set root [lindex $argv 0]
set out  [lindex $argv 1]
file mkdir $out
set gen [list PROJ_FILE=\"$root/rtl/rom/chest_proj.hex\" S1_FILE=\"$root/rtl/rom/s1_sign.hex\"]
foreach {top files} [list hnap_chest {rtl/hnap_chest.v} \
                          hnap_chest_grp {rtl/hnap_chest.v rtl/hnap_cordic.v rtl/hnap_divu.v tb/ap25/hnap_chest_grp.v}] {
    foreach f $files { read_verilog $root/$f }
    synth_design -top $top -part xc7z020clg400-1 -mode out_of_context -generic $gen
    create_clock -name clk -period 10.000 [get_ports clk]
    report_utilization -file $out/${top}_util.rpt
    report_utilization -hierarchical -file $out/${top}_util_hier.rpt
    report_timing_summary -max_paths 10 -file $out/${top}_timing.rpt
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
