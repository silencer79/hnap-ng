# synth_ooc.tcl - Out-of-context-Synthese und Implementierung nur der Vorverzerrung ng_vorverz (Stand C4r) für den
# Zynq-7020 der LibreSDR (xc7z020clg400-1 wie fpga_ng/board/scripts/build_hw.tcl) bei 10 ns (PHY-Takt 100 MHz).
# Aufruf über das Makefile daneben (make synth):
#   vivado -mode batch -nojournal -log <bau>/vivado.log -source synth_ooc.tcl -tclargs <ng-wurzel> <bau> <synth.txt>
# synth_design -mode out_of_context (sonst Vorgaben wie build_hw.tcl) -> opt_design -> place_design -> route_design.
# Ein- und Ausgänge mit 2 ns Verzögerung gegen den Takt (Annahme: Nachbarn mit Registern am Rand; der Weg en/in -> out
# ist kombinatorisch). Höchstens 4 Rechenfäden (set_param general.maxThreads 4).
#
# Prüfpunkte (Grenzen aus ng/fpga/c4r_naht.md §2; V1 ... V4 nach Synthese und nach Verdrahtung):
#   V1 höchstens 130 LUT (Slice LUTs)   V2 genau 1 RAMB18, kein RAMB36   V3 höchstens 6 DSP48
#   V4 kein LUT als Speicher (kein verteilter Speicher, kein Schieberegister)
#   V5 vollständig verdrahtet, WNS >= 0, WHS >= 0 (nur nach Verdrahtung)
#   V6 Anfangsinhalt des Blockspeichers im Netz = Einheit (jedes Wort 16384 / 0, nach dem Laden des Bitstroms)

set_param general.maxThreads 4
set ng   [file normalize [lindex $argv 0]]
set out  [file normalize [lindex $argv 1]]
set erg  [file normalize [lindex $argv 2]]
set teil xc7z020clg400-1
set LUT_MAX 130
set DSP_MAX 6
file mkdir $out
cd $out
set f [open $out/takt.xdc w]
puts $f {create_clock -name clk -period 10.000 [get_ports clk]}
puts $f {set_input_delay -clock clk 2.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $f {set_output_delay -clock clk 2.000 [get_ports -filter {DIRECTION == OUT}]}
close $f

set fh [open $ng/rtl/ng_vorverz.v r]
set lat "?"
regexp {localparam\s+integer\s+LAT\s*=\s*([0-9]+)} [read $fh] -> lat
close $fh

# ------------------------------------------------------------------------------------------------ Hilfen
# Spalte "Used" der Zeile name aus report_utilization (Sternchen am Namen werden übergangen)
proc zeile_wert {txt name} {
    foreach z [split $txt "\n"] {
        set f [split $z "|"]
        if {[llength $f] >= 4 && [string trimright [string trim [lindex $f 1]] "*"] eq $name} {
            return [string trim [lindex $f 2]]
        }
    }
    return 0
}

proc belegung {} {
    set t [report_utilization -return_string]
    set d [dict create]
    foreach {k n} {lut "Slice LUTs" lutlog "LUT as Logic" lutmem "LUT as Memory" lutram "LUT as Distributed RAM"
                   srl "LUT as Shift Register" ff "Slice Registers" r36 "RAMB36/FIFO" r18 "RAMB18" dsp "DSPs"} {
        dict set d $k [zeile_wert $t $n]
    }
    return $d
}

proc pfad {p} {
    if {$p eq ""} { return "kein Pfad" }
    return [format "%+.3f ns, %d Logikstufen, Datenweg %.3f ns: %s -> %s" [get_property SLACK $p] \
                [get_property LOGIC_LEVELS $p] [get_property DATAPATH_DELAY $p] [get_property STARTPOINT_PIN $p] \
                [get_property ENDPOINT_PIN $p]]
}

set PRUEF {}
proc merke {k name ok wert} {
    global PRUEF
    lappend PRUEF [list $k $name $ok $wert]
}

proc grenzen {stufe d} {
    global LUT_MAX DSP_MAX
    set lut [dict get $d lut]
    set r18 [dict get $d r18]
    set r36 [dict get $d r36]
    set dsp [dict get $d dsp]
    set lr  [dict get $d lutram]
    set srl [dict get $d srl]
    merke V1 "$stufe: höchstens $LUT_MAX LUT" [expr {$lut <= $LUT_MAX}] "$lut LUT"
    merke V2 "$stufe: 1 RAMB18, kein RAMB36" [expr {$r18 == 1 && $r36 == 0}] "$r18 RAMB18, $r36 RAMB36"
    merke V3 "$stufe: höchstens $DSP_MAX DSP48" [expr {$dsp <= $DSP_MAX}] "$dsp DSP48"
    merke V4 "$stufe: kein LUT-RAM, kein SRL" [expr {$lr == 0 && $srl == 0}] "LUT-RAM $lr, SRL $srl"
}

# ------------------------------------------------------------------------------------------------ Lauf
set t0 [clock seconds]
read_verilog $ng/rtl/ng_vorverz.v
read_xdc -mode out_of_context $out/takt.xdc
synth_design -top ng_vorverz -part $teil -mode out_of_context
report_utilization -file $out/synth_util.rpt
set SYN [belegung]
set wns_syn [get_property SLACK [lindex [get_timing_paths -max_paths 1 -setup] 0]]
grenzen "Synthese" $SYN
set t_syn [expr {[clock seconds] - $t0}]

opt_design
place_design
route_design
report_utilization -file $out/impl_util.rpt
report_timing_summary -max_paths 10 -file $out/impl_timing.rpt
set IMP [belegung]
grenzen "Verdrahtung" $IMP
set rs [report_route_status -return_string]
set fehlnetze -1
regexp {nets with routing errors[. ]*:\s*([0-9]+)} $rs -> fehlnetze
set p   [lindex [get_timing_paths -max_paths 1 -setup] 0]
set pi  [lindex [get_timing_paths -max_paths 1 -setup -from [all_registers] -to [all_registers]] 0]
set ph  [lindex [get_timing_paths -max_paths 1 -hold] 0]
set wns [get_property SLACK $p]
set whs [get_property SLACK $ph]
merke V5 "Verdrahtung: vollständig, WNS >= 0, WHS >= 0" \
    [expr {$fehlnetze == 0 && $wns >= 0.0 && $whs >= 0.0}] \
    [format "%s Netze mit Fehlern, WNS %+.3f ns, WHS %+.3f ns" $fehlnetze $wns $whs]

# LUT nach Art, Blockspeicher, DSP-Register (nach Verdrahtung)
set arten [dict create]
foreach c [get_cells -hier -quiet -filter {PRIMITIVE_GROUP == LUT}] { dict incr arten [get_property REF_NAME $c] }
set lut_arten {}
foreach k [lsort [dict keys $arten]] { lappend lut_arten "$k [dict get $arten $k]" }
set bram {}
foreach c [lsort [get_cells -hier -quiet -filter {REF_NAME =~ RAMB*}]] {
    lappend bram [format "%s: %s, Lesebreite %s, Schreibbreite %s, DOA_REG %s, DOB_REG %s" $c [get_property REF_NAME $c] \
                      [get_property READ_WIDTH_A $c] [get_property WRITE_WIDTH_B $c] [get_property DOA_REG $c] \
                      [get_property DOB_REG $c]]
}
set dsps {}
foreach c [lsort [get_cells -hier -quiet -filter {REF_NAME =~ DSP48*}]] {
    lappend dsps [format "%s: AREG %s BREG %s CREG %s DREG %s ADREG %s MREG %s PREG %s, Voraddierer %s" $c \
                      [get_property AREG $c] [get_property BREG $c] [get_property CREG $c] [get_property DREG $c] \
                      [get_property ADREG $c] [get_property MREG $c] [get_property PREG $c] [get_property USE_DPORT $c]]
}
# Anfangsinhalt der Tafel im Netz: INIT_00 ... INIT_3F je acht Worte 4000_0000, INITP_00 ... INITP_07 null
set init_ok 0
set init_txt "kein Blockspeicher"
set rb [lindex [get_cells -hier -quiet -filter {REF_NAME =~ RAMB18*}] 0]
if {$rb ne ""} {
    set init_ok 1
    set n_falsch 0
    for {set i 0} {$i < 64} {incr i} {
        set v [string tolower [get_property [format "INIT_%02X" $i] $rb]]
        regsub {^256'h} $v {} v
        if {$v ne [string repeat "40000000" 8]} { set init_ok 0; incr n_falsch }
    }
    for {set i 0} {$i < 8} {incr i} {
        set v [string tolower [get_property [format "INITP_%02X" $i] $rb]]
        regsub {^256'h} $v {} v
        if {[string trim $v "0"] ne ""} { set init_ok 0; incr n_falsch }
    }
    set init_txt "$n_falsch von 72 INIT-Werten abweichend"
}
merke V6 "Verdrahtung: Tafel anfangs Einheit (16384 / 0)" $init_ok $init_txt
set t_ges [expr {[clock seconds] - $t0}]

# ------------------------------------------------------------------------------------------------ synth.txt
proc zeile_bel {titel d} {
    return [format "  %-22s %5d %6d %8d %5d %5d %7d %7d %6d" $titel [dict get $d lut] [dict get $d lutlog] \
                [dict get $d lutram] [dict get $d srl] [dict get $d ff] [dict get $d r36] [dict get $d r18] \
                [dict get $d dsp]]
}
set n_pruef [llength $PRUEF]
set n_fehl 0
foreach q $PRUEF { if {![lindex $q 2]} { incr n_fehl } }
set zeile [format "NG_SYNTH_RESULT vorverz %s checks=%d failed=%d lut=%d ff=%d ramb18=%d dsp=%d wns=%+.3f" \
               [expr {$n_fehl == 0 ? "PASS" : "FAIL"}] $n_pruef $n_fehl [dict get $IMP lut] [dict get $IMP ff] \
               [dict get $IMP r18] [dict get $IMP dsp] $wns]

set z {}
lappend z "# ng/tb/vorverz/synth.txt – Out-of-context-Synthese und Implementierung nur von ng_vorverz (Stand C4r) für"
lappend z "# xc7z020clg400-1 bei 10 ns (Vivado, synth_ooc.tcl)"
lappend z "Lauf:       [clock format [clock seconds] -format {%Y-%m-%d %H:%M}], $t_ges s (Synthese $t_syn s)"
lappend z "Aufruf:     systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/vorverz synth"
lappend z "Werkzeug:   Vivado [version -short], set_param general.maxThreads 4, synth_design -mode out_of_context"
lappend z "Annahmen:   Takt 10,000 ns, Ein-/Ausgangsverzögerung 2 ns gegen den Takt; LAT = $lat (ng/rtl/ng_vorverz.v)"
lappend z "Ergebnis:   $zeile"
lappend z ""
lappend z "Belegung (LUT = Slice LUTs = Logik + LUT als Speicher; LUT als Speicher = LUT-RAM + SRL):"
lappend z [format "  %-22s %5s %6s %8s %5s %5s %7s %7s %6s" "" LUT Logik LUT-RAM SRL FF RAMB36 RAMB18 DSP48]
lappend z [zeile_bel "nach Synthese" $SYN]
lappend z [zeile_bel "nach Verdrahtung" $IMP]
lappend z "  LUT as Memory: Synthese [dict get $SYN lutmem], Verdrahtung [dict get $IMP lutmem]\
 (davon LUT as Distributed RAM [dict get $IMP lutram], LUT as Shift Register [dict get $IMP srl])"
lappend z "  LUT nach Art (Verdrahtung): [join $lut_arten {, }]"
lappend z "  Grenzen (ng/fpga/c4r_naht.md §2): höchstens $LUT_MAX LUT, 1 RAMB18, höchstens $DSP_MAX DSP48, kein LUT-RAM,\
 kein Schieberegister in LUT"
lappend z ""
lappend z "Blockspeicher und DSP48 (nach Verdrahtung):"
foreach x $bram { lappend z "  $x" }
foreach x $dsps { lappend z "  $x" }
lappend z ""
lappend z "Zeit (WNS = schlechteste Reserve Setup, WHS = Hold; Pfad: Reserve, Logikstufen, Datenweg, Start -> Ziel):"
lappend z [format "  WNS nach Synthese %+.3f ns, nach Verdrahtung %+.3f ns, WHS %+.3f ns, Netze mit Verdrahtungsfehlern %s" \
               $wns_syn $wns $whs $fehlnetze]
lappend z "  schlechtester Pfad:                 [pfad $p]"
lappend z "  schlechtester Register -> Register: [pfad $pi]"
lappend z ""
lappend z "Prüfpunkte:"
foreach q $PRUEF {
    lappend z [format "  %-3s %-48s %s %s" [lindex $q 0] [lindex $q 1] [expr {[lindex $q 2] ? "OK  " : "FAIL"}] [lindex $q 3]]
}
lappend z ""
lappend z $zeile
set fh [open $erg w]
puts $fh [join $z "\n"]
close $fh
puts $zeile
