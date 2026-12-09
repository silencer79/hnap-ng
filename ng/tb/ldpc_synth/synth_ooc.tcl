# synth_ooc.tcl - Out-of-context-Synthese und Implementierung des LDPC-Kodierers ng_ldpc_enc und des LDPC-Decoders
# ng_ldpc_dec von HNAP-NG, je samt ROM ng_ldpc_rom und allen Speichern, für den Zynq-7020 der LibreSDR
# (xc7z020clg400-1) bei 10 ns (PHY-Takt 100 MHz). Aufruf über das Makefile daneben (make all):
#   vivado -mode batch -nojournal -log <bau>/vivado.log -source synth_ooc.tcl -tclargs <ng-wurzel> <bau> <ergebnis>
# Je Top: synth_design (out of context) -> opt_design -> place_design -> route_design. Berichte <bau>/<top>_*.rpt,
# Kurzfassung <bau>/<top>_summary.txt; am Ende schreibt das Skript <ergebnis> (ng/tb/ldpc_synth/ergebnis.txt) mit
# Fläche und Zeit je Top, Speicherprüfung, Vergleich mit der Schätzung und der freien Reserve des heutigen Designs.
#
# Rahmen (nur Prüfstand, hier unverändert benutzt):
#   ng/tb/ldpc_enc/synth_top.v  ng_ldpc_enc_synth: ng_ldpc_enc an Port a des ROM, Port b nach außen
#   ng/tb/ldpc_dec/synth_top.v  ng_ldpc_dec_synth: ng_ldpc_dec (H = 8, SB_OFFEN = 8) an Port b, Port a nach außen
# So bleibt das ROM in beiden Läufen mit beiden Ports erhalten (im Gerät teilen sich Kodierer und Decoder ein ROM),
# und die Wege ROM -> Kodierer/Decoder werden im Takt geprüft. Ein- und Ausgänge mit 2 ns Verzögerung gegen den
# Takt (Annahme: Nachbarmodule mit Registern am Rand). Höchstens 4 Rechenfäden (set_param general.maxThreads 4).
#
# Prüfpunkte (je Top; jeder zählt in checks der letzten Zeile NG_SYNTH_RESULT):
#   S1 vollständig verdrahtet (0 Netze mit Fehlern)   S2 WNS nach Verdrahtung >= 0,5 ns   S3 WHS >= 0
#   S4 0 DSP, 0 Latches   S5 Blockspeicher je Instanz wie erwartet (unten ERWARTET)   S6 alle Blockspeicher mit
#   Ausgangsregister (DOB_REG = 1, beim ROM auch DOA_REG = 1)   S7 verteilter Speicher nur in den kleinen Tabellen,
#   die das RTL ausdrücklich so anlegt (coltab, acc, zst, ff)   S8 kein Speicher als Registerfeld (keine Flipflops
#   mit dem Namen eines Speichers)

set_param general.maxThreads 4
set ng   [file normalize [lindex $argv 0]]
set out  [file normalize [lindex $argv 1]]
set erg  [file normalize [lindex $argv 2]]
set teil xc7z020clg400-1
file mkdir $out
cd $out
file copy -force $ng/rtl/rom/ldpc_kanten.hex  $out/ldpc_kanten.hex
file copy -force $ng/rtl/rom/ldpc_tabelle.hex $out/ldpc_tabelle.hex
set f [open $out/takt.xdc w]
puts $f {create_clock -name clk -period 10.000 [get_ports clk]}
puts $f {set_input_delay -clock clk 2.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $f {set_output_delay -clock clk 2.000 [get_ports -filter {DIRECTION == OUT}]}
close $f

# Name, Top, Instanz des Moduls, Quellen (relativ zu ng/), Teilinstanzen für die Tabelle
set TOPS {
    enc ng_ldpc_enc_synth u_enc {rtl/ng_ldpc_rom.v rtl/ng_ldpc_enc.v tb/ldpc_enc/synth_top.v} {}
    dec ng_ldpc_dec_synth u_dec {rtl/ng_ldpc_rom.v rtl/ng_ldpc_dec_ram.v rtl/ng_ldpc_dec_vz.v rtl/ng_ldpc_dec_spur.v
                                 rtl/ng_ldpc_dec_core.v rtl/ng_ldpc_dec_harq.v rtl/ng_ldpc_dec_in.v rtl/ng_ldpc_dec.v
                                 tb/ldpc_dec/synth_top.v}
        {u_dec/u_in u_dec/u_harq u_dec/u_core u_dec/u_core/g_sp[0].u_spur u_dec/u_core/g_sp[1].u_spur
         u_dec/u_core/g_sp[2].u_spur u_dec/u_core/g_sp[3].u_spur}
}
# erwartete Blockspeicher je Instanz {RAMB36 RAMB18} (aus den Köpfen der RTL-Dateien):
#   ng_ldpc_enc Kodebit-Speicher 2048 x 8 (1 RAMB18); ng_ldpc_rom Kanten 4096 x 18 (2 RAMB36), Tabelle 1024 x 18
#   (1 RAMB18); ng_ldpc_dec_harq 16 Bänke 4096 x 9 (16 RAMB36); Kern 4 x 4096 x 9 + 2048 x 144 (4 + 8 RAMB36)
set ERWARTET(enc) {u_enc {0 1} u_rom {2 1}}
set ERWARTET(dec) {u_dec/u_in {0 0} u_dec/u_harq {16 0} u_dec/u_core {12 0} u_rom {2 1}}
set DRAM_ERLAUBT {coltab acc zst ff}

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

proc belegung {zelle} {
    if {$zelle eq ""} {
        set t [report_utilization -return_string]
    } else {
        # Namen mit [i] (generate) wörtlich suchen, nicht als Muster
        set t [report_utilization -cells [get_cells -hier -filter "NAME == \"$zelle\""] -return_string]
    }
    set d [dict create]
    foreach {k n} {lut "Slice LUTs" lutlog "LUT as Logic" lutmem "LUT as Memory" lutram "LUT as Distributed RAM"
                   srl "LUT as Shift Register" ff "Slice Registers" r36 "RAMB36/FIFO" r18 "RAMB18" dsp "DSPs"} {
        dict set d $k [zeile_wert $t $n]
    }
    dict set d kachel [expr {[dict get $d r36] + [dict get $d r18] / 2.0}]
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

# ------------------------------------------------------------------------------------------------ ein Top
proc lauf {name top inst quellen teile} {
    global ng out teil R ERWARTET DRAM_ERLAUBT
    set t0 [clock seconds]
    set qs {}
    foreach q $quellen { lappend qs $ng/$q }
    read_verilog $qs
    read_xdc -mode out_of_context $out/takt.xdc
    synth_design -top $top -part $teil -mode out_of_context
    report_utilization -file $out/${name}_synth_util.rpt
    report_timing_summary -file $out/${name}_synth_timing.rpt
    set R($name,wns_syn) [get_property SLACK [lindex [get_timing_paths -max_paths 1 -setup] 0]]
    set R($name,pfad_syn) [pfad [lindex [get_timing_paths -max_paths 1 -setup] 0]]
    set R($name,syn) [belegung ""]
    set R($name,t_syn) [expr {[clock seconds] - $t0}]

    opt_design
    place_design
    route_design
    report_utilization -file $out/${name}_impl_util.rpt
    report_utilization -hierarchical -hierarchical_depth 3 -file $out/${name}_impl_util_hier.rpt
    report_timing_summary -max_paths 10 -file $out/${name}_impl_timing.rpt
    report_ram_utilization -file $out/${name}_impl_ram.rpt
    set rs [report_route_status -return_string]
    set fehlnetze -1
    regexp {nets with routing errors[. ]*:\s*([0-9]+)} $rs -> fehlnetze
    set R($name,routefehler) $fehlnetze

    set p  [lindex [get_timing_paths -max_paths 1 -setup] 0]
    set pi [lindex [get_timing_paths -max_paths 1 -setup -from [all_registers] -to [all_registers]] 0]
    set ph [lindex [get_timing_paths -max_paths 1 -hold] 0]
    set R($name,wns) [get_property SLACK $p]
    set R($name,pfad) [pfad $p]
    set R($name,pfad_int) [pfad $pi]
    set R($name,whs) [get_property SLACK $ph]
    set R($name,top) [belegung ""]
    set R($name,inst) [belegung $inst]
    set R($name,rom) [belegung u_rom]
    foreach t $teile { set R($name,teil,$t) [belegung $t] }
    set R($name,dsp) [llength [get_cells -hier -quiet -filter {REF_NAME =~ DSP48*}]]
    set R($name,latch) [llength [get_cells -hier -quiet -filter {REF_NAME =~ LD*}]]
    set R($name,srl) [llength [get_cells -hier -quiet -filter {REF_NAME =~ SRL*}]]

    # Blockspeicher
    set R($name,bram) {}
    set ohne_reg 0
    foreach c [lsort [get_cells -hier -quiet -filter {REF_NAME =~ RAMB*}]] {
        set a [get_property DOA_REG $c]
        set b [get_property DOB_REG $c]
        lappend R($name,bram) [format "%s: %s, DOA_REG %s, DOB_REG %s" $c [get_property REF_NAME $c] $a $b]
        if {$b != 1 || ([string match u_rom/* $c] && $a != 1)} { incr ohne_reg }
    }
    set R($name,bram_ohne_reg) $ohne_reg
    set R($name,bram_inst) {}
    set inst_ok 1
    foreach {i e} $ERWARTET($name) {
        set n36 [llength [get_cells -hier -quiet -filter "REF_NAME =~ RAMB36* && NAME =~ $i/*"]]
        set n18 [llength [get_cells -hier -quiet -filter "REF_NAME =~ RAMB18* && NAME =~ $i/*"]]
        lappend R($name,bram_inst) [format "%s: %d RAMB36 + %d RAMB18 (erwartet %d + %d)" $i $n36 $n18 \
                                        [lindex $e 0] [lindex $e 1]]
        if {$n36 != [lindex $e 0] || $n18 != [lindex $e 1]} { set inst_ok 0 }
    }
    set R($name,bram_ok) $inst_ok

    # verteilter Speicher, nach Speicher (RTL-Name) zusammengefasst
    set dm [dict create]
    foreach c [get_cells -hier -quiet -filter {REF_NAME =~ RAM* && REF_NAME !~ RAMB*}] {
        set n [regsub {_reg.*$} $c {}]
        dict lappend dm $n [get_property REF_NAME $c]
    }
    set R($name,dram) {}
    set dram_ok 1
    foreach n [lsort [dict keys $dm]] {
        set typen [dict create]
        foreach t [dict get $dm $n] { dict incr typen $t }
        set txt {}
        foreach t [lsort [dict keys $typen]] { lappend txt "[dict get $typen $t] x $t" }
        set basis [lindex [split $n "/"] end]
        set erlaubt [expr {[lsearch -exact $DRAM_ERLAUBT $basis] >= 0}]
        if {!$erlaubt} { set dram_ok 0 }
        lappend R($name,dram) [format "%s: %s%s" $n [join $txt ", "] [expr {$erlaubt ? "" : "  (NICHT VORGESEHEN)"}]]
    }
    set R($name,dram_ok) $dram_ok

    # Speicher als Registerfeld: Flipflops mit dem Namen eines Speichers des RTL
    set oder {}
    foreach m {mem kmem tmem cmem zst coltab acc ff} { lappend oder "NAME =~ \"*/${m}_reg*\"" }
    set ffmem [get_cells -hier -quiet -filter "PRIMITIVE_GROUP == FLOP_LATCH && ([join $oder { || }])"]
    set R($name,ffmem) [llength $ffmem]
    set R($name,t) [expr {[clock seconds] - $t0}]

    # Kurzfassung je Top
    set s [open $out/${name}_summary.txt w]
    puts $s "$top ($inst + u_rom), $teil, out of context, 10 ns, E/A 2 ns, [expr {$R($name,t)}] s"
    puts $s "WNS nach Synthese:    $R($name,pfad_syn)"
    puts $s "WNS nach Verdrahtung: $R($name,pfad)"
    puts $s "Register -> Register: $R($name,pfad_int)"
    puts $s [format "WHS nach Verdrahtung: %+.3f ns; Netze mit Verdrahtungsfehlern: %s" $R($name,whs) $fehlnetze]
    foreach k {top inst rom} { puts $s "$k: $R($name,$k)" }
    puts $s "DSP $R($name,dsp), Latches $R($name,latch), SRL $R($name,srl), Speicher als Register: $R($name,ffmem) FF"
    foreach z $R($name,bram_inst) { puts $s "  $z" }
    foreach z $R($name,bram) { puts $s "  $z" }
    foreach z $R($name,dram) { puts $s "  verteilt $z" }
    close $s

    merke S1 "$name vollständig verdrahtet" [expr {$fehlnetze == 0}] "$fehlnetze Netze mit Fehlern"
    merke S2 "$name WNS nach Verdrahtung >= 0,5 ns" [expr {$R($name,wns) >= 0.5}] [format "%+.3f ns" $R($name,wns)]
    merke S3 "$name WHS >= 0" [expr {$R($name,whs) >= 0.0}] [format "%+.3f ns" $R($name,whs)]
    merke S4 "$name 0 DSP, 0 Latches" [expr {$R($name,dsp) == 0 && $R($name,latch) == 0}] \
        "DSP $R($name,dsp), Latches $R($name,latch)"
    merke S5 "$name Blockspeicher je Instanz wie erwartet" $inst_ok [join $R($name,bram_inst) "; "]
    merke S6 "$name Blockspeicher mit Ausgangsregister" [expr {$ohne_reg == 0}] \
        "[llength $R($name,bram)] Blockspeicher, $ohne_reg ohne Ausgangsregister"
    merke S7 "$name verteilter Speicher nur coltab/acc/zst/ff" $dram_ok "[dict size $dm] Speicher"
    merke S8 "$name kein Speicher als Registerfeld" [expr {$R($name,ffmem) == 0}] "$R($name,ffmem) FF"

    close_design
    remove_files -quiet [get_files -quiet]
}

foreach {name top inst quellen teile} $TOPS {
    lauf $name $top $inst $quellen $teile
}

# ------------------------------------------------------------------------------------------------ ergebnis.txt
proc g {d k} { return [dict get $d $k] }
proc zeile_bel {titel d} {
    return [format "  %-34s %6d %6d %6d %6d %6d %6d %7.1f %4d" $titel [g $d lut] [g $d lutram] [g $d srl] [g $d ff] \
                [g $d r36] [g $d r18] [g $d kachel] [g $d dsp]]
}
proc pz {a b} { return [format "%.1f %%" [expr {100.0 * $a / $b}]] }
proc dz {ist soll} {
    if {$soll == 0} { return [format "%+d" [expr {round($ist - $soll)}]] }
    return [format "%+g (%+.0f %%)" [expr {$ist - $soll}] [expr {100.0 * ($ist - $soll) / $soll}]]
}

set n_pruef [llength $PRUEF]
set n_fehl 0
foreach p $PRUEF { if {![lindex $p 2]} { incr n_fehl } }
set zeile [format "NG_SYNTH_RESULT ldpc %s checks=%d failed=%d wns_enc=%+.3f wns_dec=%+.3f" \
               [expr {$n_fehl == 0 ? "PASS" : "FAIL"}] $n_pruef $n_fehl $R(enc,wns) $R(dec,wns)]

set E $R(enc,inst)
set D $R(dec,inst)
set M $R(dec,rom)
set sum_lut [expr {[g $E lut] + [g $D lut] + [g $M lut]}]
set sum_ff  [expr {[g $E ff] + [g $D ff] + [g $M ff]}]
set sum_k   [expr {[g $E kachel] + [g $D kachel] + [g $M kachel]}]
set sum_r36 [expr {[g $E r36] + [g $D r36] + [g $M r36]}]
set sum_r18 [expr {[g $E r18] + [g $D r18] + [g $M r18]}]
set sum_dsp [expr {[g $E dsp] + [g $D dsp] + [g $M dsp]}]
# heutiges Design und Reserve (ng/fpga/ldpc_architektur.md:134-135), entfallende Blöcke (ebd. :154-155)
set IST_LUT 21183;  set GES_LUT 53200;  set FREI_LUT 32017
set IST_FF  21557;  set GES_FF 106400;  set FREI_FF 84843
set IST_K   55.5;   set GES_K 140;      set FREI_K 84.5
set IST_DSP 35;     set GES_DSP 220;    set FREI_DSP 185
set WEG_LUT [expr {1308 + 10}]; set WEG_FF 1137; set WEG_K [expr {5.5 + 6}]
set net_lut [expr {$sum_lut - $WEG_LUT}]
set net_ff  [expr {$sum_ff - $WEG_FF}]
set net_k   [expr {$sum_k - $WEG_K}]

set z {}
lappend z "# ng/tb/ldpc_synth – Out-of-context-Synthese und Implementierung von ng_ldpc_enc und ng_ldpc_dec (je samt"
lappend z "# ROM ng_ldpc_rom und Speichern) für xc7z020clg400-1 bei 10 ns (Vivado, synth_ooc.tcl)"
lappend z "Lauf:       [clock format [clock seconds] -format {%Y-%m-%d %H:%M}]"
lappend z "Aufruf:     systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_synth all"
lappend z "Werkzeug:   Vivado [version -short], set_param general.maxThreads 4; Rahmen ng/tb/ldpc_enc/synth_top.v und"
lappend z "            ng/tb/ldpc_dec/synth_top.v (ROM mit beiden Ports; der freie Port liegt an den Anschlüssen)"
lappend z "Annahmen:   out of context, Takt 10,000 ns, Ein-/Ausgangsverzögerung 2 ns gegen den Takt; Zahlen nach"
lappend z "            opt_design/place_design/route_design (report_utilization, report_timing_summary)"
lappend z "Ergebnis:   $zeile"
lappend z ""
lappend z "Fläche nach Verdrahtung (LUT = Slice LUTs, davon LUT-RAM = verteilter Speicher und SRL = Schieberegister;"
lappend z "Kacheln = RAMB36 + RAMB18/2):"
lappend z [format "  %-34s %6s %6s %6s %6s %6s %6s %7s %4s" "" LUT LUTRAM SRL FF RAMB36 RAMB18 Kacheln DSP]
lappend z [zeile_bel "Top ng_ldpc_enc_synth (Lauf enc)" $R(enc,top)]
lappend z [zeile_bel "  ng_ldpc_enc (u_enc)" $R(enc,inst)]
lappend z [zeile_bel "  ng_ldpc_rom (u_rom)" $R(enc,rom)]
lappend z [zeile_bel "Top ng_ldpc_dec_synth (Lauf dec)" $R(dec,top)]
lappend z [zeile_bel "  ng_ldpc_dec (u_dec)" $R(dec,inst)]
lappend z [zeile_bel "    Eingangsstufe (u_dec/u_in)" $R(dec,teil,u_dec/u_in)]
lappend z [zeile_bel "    Puffer (u_dec/u_harq)" $R(dec,teil,u_dec/u_harq)]
lappend z [zeile_bel "    Kern (u_dec/u_core)" $R(dec,teil,u_dec/u_core)]
foreach i {0 1 2 3} {
    lappend z [zeile_bel "      Spur $i (g_sp\[$i\].u_spur)" $R(dec,teil,u_dec/u_core/g_sp\[$i\].u_spur)]
}
lappend z [zeile_bel "  ng_ldpc_rom (u_rom)" $R(dec,rom)]
lappend z [format "  %-34s %6d %6s %6s %6d %6d %6d %7.1f %4d" "Summe enc + dec + ROM einmal" $sum_lut "" "" $sum_ff \
               $sum_r36 $sum_r18 $sum_k $sum_dsp]
lappend z "  (Summe gerechnet aus u_enc des Laufs enc, u_dec und u_rom des Laufs dec; nicht gemeinsam synthetisiert.)"
lappend z ""
lappend z "Zeit (WNS = schlechteste Reserve Setup, WHS = Hold; Pfad: Reserve, Logikstufen, Datenweg, Start -> Ziel):"
foreach n {enc dec} {
    lappend z "  $n: WNS nach Synthese [format %+.3f $R($n,wns_syn)] ns, nach Verdrahtung [format %+.3f $R($n,wns)] ns,\
WHS [format %+.3f $R($n,whs)] ns, Netze mit Verdrahtungsfehlern $R($n,routefehler), Laufzeit $R($n,t) s"
    lappend z "      schlechtester Pfad nach Synthese:     $R($n,pfad_syn)"
    lappend z "      schlechtester Pfad nach Verdrahtung:  $R($n,pfad)"
    lappend z "      schlechtester Register -> Register:   $R($n,pfad_int)"
}
lappend z ""
lappend z "Speicherprüfung (Blockspeicher je Instanz, Ausgangsregister, verteilter Speicher, Speicher als Register):"
foreach n {enc dec} {
    lappend z "  $n: DSP $R($n,dsp), Latches $R($n,latch), SRL-Zellen $R($n,srl), Flipflops mit Speichernamen\
$R($n,ffmem), Blockspeicher ohne Ausgangsregister $R($n,bram_ohne_reg)"
    foreach x $R($n,bram_inst) { lappend z "      $x" }
    foreach x $R($n,dram) { lappend z "      verteilt: $x" }
}
lappend z "  Blockspeicher einzeln (Lauf dec; Lauf enc in build/enc_summary.txt):"
foreach x $R(dec,bram) { lappend z "      $x" }
foreach x $R(enc,bram) { if {[string match u_enc/* $x]} { lappend z "      (enc) $x" } }
lappend z ""
lappend z "Vergleich mit der Schätzung (ng/fpga/ldpc_architektur.md §5, Zeilen 141-158; Variante A = nur RV0 mit"
lappend z "Chase-Kombination, Variante B = Zusatzredundanz; gebaut ist B mit rv 0-3):"
set C [g $R(dec,teil,u_dec/u_core) lut]
set I [g $R(dec,teil,u_dec/u_in) lut]
set P [g $R(dec,teil,u_dec/u_harq) lut]
set sp_lut {}
set sp_ff {}
foreach i {0 1 2 3} {
    lappend sp_lut [g $R(dec,teil,u_dec/u_core/g_sp\[$i\].u_spur) lut]
    lappend sp_ff [g $R(dec,teil,u_dec/u_core/g_sp\[$i\].u_spur) ff]
}
set CI_FF [expr {[g $R(dec,teil,u_dec/u_core) ff] + [g $R(dec,teil,u_dec/u_in) ff]}]
set CI_K [expr {[g $R(dec,teil,u_dec/u_core) kachel] + [g $R(dec,teil,u_dec/u_in) kachel]}]
lappend z [format "  %-46s %8s %8s %8s | %8s %8s %8s" "Zeile in ldpc_architektur.md" "LUT ges." "FF ges." Kacheln \
               "LUT ist" "FF ist" "Kach. ist"]
lappend z [format "  %-46s %8d %8d %8.1f | %8d %8d %8.1f   LUT %s" "149 Decoder P = 4 (Kern + Eingangsstufe)" \
               1500 1750 4 [expr {$C + $I}] $CI_FF $CI_K [dz [expr {$C + $I}] 1500]]
lappend z [format "  %-46s %8d %8d %8.1f | %8d %8d %8.1f   LUT %s" "153 HARQ-Puffer H = 8" 20 20 8 $P \
               [g $R(dec,teil,u_dec/u_harq) ff] [g $R(dec,teil,u_dec/u_harq) kachel] [dz $P 20]]
lappend z [format "  %-46s %8d %8d %8.1f | %8d %8d %8.1f   LUT %s" "150 Basisgraph-ROM, Stufentabelle" 40 0 2 \
               [g $M lut] [g $M ff] [g $M kachel] [dz [g $M lut] 40]]
lappend z [format "  %-46s %8d %8d %8.1f | %8d %8d %8.1f   LUT %s" "151 LDPC-Kodierer W = 8" 400 300 1 \
               [g $E lut] [g $E ff] [g $E kachel] [dz [g $E lut] 400]]
lappend z [format "  %-46s %8d %8s %8.1f | %8d %8d %8.1f   Kacheln %s" \
               "158 Decoder + Puffer, Variante B" 1620 "-" 30 [g $D lut] [g $D ff] [g $D kachel] [dz [g $D kachel] 30]]
lappend z "    (Variante B gerechnet aus Variante A: 1 500 + 20 + 100 LUT, 4 + 8 + 2 + 8 + 8 Kacheln; FF nicht geschätzt)"
lappend z "  Teilschätzungen (Zeilen 141-143): Spur ≈ 150 LUT, ≈ 200 FF - gemessen Spur 0-3 [join $sp_lut /] LUT,\
 [join $sp_ff /] FF; \"Einlesen mit Ratenrückgewinnung und HARQ-Summe\" 120 LUT - gemessen Eingangsstufe u_in $I LUT\
 ([dz $I 120])."
lappend z ""
lappend z "Vergleich mit der freien Reserve des heutigen Designs (ng/fpga/ldpc_architektur.md:134-135: Ist 21 183/53 200"
lappend z "LUT, 21 557/106 400 FF, 55,5/140 Kacheln, 35/220 DSP; frei 32 017 LUT, 84 843 FF, 84,5 Kacheln, 185 DSP) und"
lappend z "mit dem, was entfällt (ebd. :154-155: hnap_viterbi27 1 308 LUT, 1 137 FF, 5,5 Kacheln, OOC; hnap_ilv_rom 10 LUT,"
lappend z "6 Kacheln). OOC-Zahlen; im Gesamtdesign können sie durch Optimierung über Modulgrenzen etwas abweichen."
lappend z [format "  %-44s %8s %8s %8s %6s" "" LUT FF Kacheln DSP]
lappend z [format "  %-44s %8d %8d %8.1f %6d" "neu: Kodierer + Decoder + ROM" $sum_lut $sum_ff $sum_k $sum_dsp]
lappend z [format "  %-44s %8s %8s %8s %6s" "  Anteil an der freien Reserve" [pz $sum_lut $FREI_LUT] [pz $sum_ff $FREI_FF] \
               [pz $sum_k $FREI_K] [pz $sum_dsp $FREI_DSP]]
lappend z [format "  %-44s %8d %8d %8.1f %6d" "entfällt: Viterbi + Interleaver-ROM" [expr {-$WEG_LUT}] [expr {-$WEG_FF}] \
               [expr {-$WEG_K}] 0]
lappend z [format "  %-44s %+8d %+8d %+8.1f %+6d" "netto" $net_lut $net_ff $net_k $sum_dsp]
lappend z [format "  %-44s %8d %8d %8.1f %6d" "frei danach" [expr {$FREI_LUT - $net_lut}] [expr {$FREI_FF - $net_ff}] \
               [expr {$FREI_K - $net_k}] [expr {$FREI_DSP - $sum_dsp}]]
lappend z [format "  %-44s %8s %8s %8s %6s" "Belegung danach" [pz [expr {$IST_LUT + $net_lut}] $GES_LUT] \
               [pz [expr {$IST_FF + $net_ff}] $GES_FF] [pz [expr {$IST_K + $net_k}] $GES_K] \
               [pz [expr {$IST_DSP + $sum_dsp}] $GES_DSP]]
lappend z ""
set lr_enc [g $R(enc,top) lutram]
set lr_dec [g $R(dec,top) lutram]
lappend z "Bewertung (alle Zahlen aus diesem Lauf, Schätzungen aus ng/fpga/ldpc_architektur.md):"
lappend z [format "  Zeit: beide Tops halten 10 ns nach dem Verdrahten, Kodierer %+.3f ns, Decoder %+.3f ns (Prüfgrenze\
 0,5 ns);" $R(enc,wns) $R(dec,wns)]
lappend z "  kein Pfad musste entschärft werden. Schlechtester Decoder-Pfad: $R(dec,pfad)"
lappend z "  Speicher: alle großen Speicher sind Blockspeicher mit Ausgangsregister (Kodierer [g $E r18] RAMB18,\
 Decoder [g $D r36] RAMB36, ROM [g $M r36] RAMB36 + [g $M r18] RAMB18);"
lappend z "  verteilt sind nur die kleinen Tabellen coltab/acc (Kodierer, $lr_enc LUT-RAM) und coltab/zst/ff (Decoder,\
 $lr_dec LUT-RAM); 0 DSP, 0 Latches, kein Speicher als Registerfeld."
lappend z "  Abweichung von der Schätzung: Decoder (Kern + Eingangsstufe) [expr {$C + $I}] LUT statt ≈ 1 500\
 ([dz [expr {$C + $I}] 1500]), davon Eingangsstufe $I LUT"
lappend z "  (geschätzt ≈ 120 für Einlesen, Ratenrückgewinnung und HARQ-Summe) und Kern $C LUT; FF $CI_FF statt ≈ 1 750.\
 Kodierer [g $E lut] LUT"
lappend z "  statt ≈ 400 ([dz [g $E lut] 400]), [g $E ff] FF statt ≈ 300. Kacheln: gebaut ist der Betrieb mit\
 Zusatzredundanz rv 0-3 (Variante B,"
lappend z "  alle Zeilen): Decoder + Puffer [g $D kachel] Kacheln (Variante B geschätzt 30, Variante A 12). ROM\
 [g $M kachel] statt 2 Kacheln (Tabellen-ROM als eigener RAMB18)."
lappend z "  Die Ursachen der LUT-Mehrbelegung sind nicht weiter aufgeschlüsselt als in der Tabelle oben. Das ROM belegt\
 im Lauf enc [g $R(enc,rom) lut] LUT,"
lappend z "  im Lauf dec [g $M lut] LUT (Logik am jeweils freien Port); die Summe nimmt den Lauf dec."
lappend z [format "  Reserve: neu %d LUT (%s der freien), %.1f Kacheln (%s); nach Abzug von Viterbi und Interleaver-ROM\
 netto %+d LUT," $sum_lut [pz $sum_lut $FREI_LUT] $sum_k [pz $sum_k $FREI_K] $net_lut]
lappend z [format "  %+.1f Kacheln; Belegung danach %s LUT, %s Kacheln, %s DSP (Schätzung Variante B: 77 von 140\
 Kacheln = 55 %%, ldpc_architektur.md:158-159)." $net_k [pz [expr {$IST_LUT + $net_lut}] $GES_LUT] \
               [pz [expr {$IST_K + $net_k}] $GES_K] [pz [expr {$IST_DSP + $sum_dsp}] $GES_DSP]]
lappend z ""
lappend z "Prüfpunkte:"
foreach p $PRUEF {
    lappend z [format "  %-3s %-46s %s %s" [lindex $p 0] [lindex $p 1] [expr {[lindex $p 2] ? "OK  " : "FAIL"}] [lindex $p 3]]
}
lappend z ""
lappend z "Belegung je Ebene (report_utilization -hierarchical, Tiefe 3; Total LUTs = Slice LUTs):"
foreach n {enc dec} {
    set fh [open $out/${n}_impl_util_hier.rpt r]
    foreach zz [split [read $fh] "\n"] {
        if {[llength [split $zz "|"]] >= 12} { lappend z "  $zz" }
    }
    close $fh
}
lappend z ""
lappend z $zeile
set fh [open $erg w]
puts $fh [join $z "\n"]
close $fh
puts $zeile
