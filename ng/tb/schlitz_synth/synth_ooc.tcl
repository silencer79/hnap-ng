# synth_ooc.tcl - Out-of-context-Synthese und Implementierung des Schlitz-RTL von HNAP-NG für den Zynq-7020 der
# LibreSDR (xc7z020clg400-1) bei 10 ns (PHY-Takt 100 MHz): Sender ng_tx_slot und Empfänger ng_rx_slot, je mit den
# eingebundenen, unveränderten Modulen aus fpga/rtl. Aufruf über das Makefile daneben (make all):
#   vivado -mode batch -nojournal -log <bau>/vivado.log -source synth_ooc.tcl -tclargs <ng-wurzel> <fpga-wurzel> <bau>
#          <ergebnis> [<ablauf>]
# Je Top: synth_design (out of context) -> opt_design -> place_design -> route_design (<ablauf> = "standard", wie die
# Prüfstände der Vorgänger); <ablauf> = "board" nimmt den Ablauf des Board-Baus (fpga/board/scripts/build_hw.tcl:122-125:
# place_design -directive Explore, phys_opt_design -directive AggressiveExplore, route_design -directive Explore). Berichte <bau>/<top>_*.rpt, Kurzfassung <bau>/<top>_summary.txt, Zwischenstand <bau>/<name>.dat;
# am Ende schreibt das Skript <ergebnis> (ng/tb/schlitz_synth/ergebnis.txt).
#
# Tops:
#   tx  ng_tx_slot: ng_mapper, ng_ofdm_tx (mit ng_cellmap und hnap_fft64), ng_txlp
#   rx  ng_rx_slot (BEOB = 0): ng_ref_est, ng_wiener, ng_eq, ng_demap_ml, ng_softbuf; hnap_rx_ringbuf,
#       hnap_rx_load (mit hnap_nco), hnap_fft64, hnap_cordic, hnap_divu
# Ein- und Ausgänge mit 2 ns Verzögerung gegen den Takt (Annahme: Nachbarmodule mit Registern am Rand).
# Höchstens 4 Rechenfäden (set_param general.maxThreads 4).
#
# Prüfpunkte (je Top; jeder zählt in checks der letzten Zeile NG_SYNTH_RESULT):
#   S1 vollständig verdrahtet (0 Netze mit Fehlern)   S2 WNS nach Verdrahtung >= +1,5 ns (Ziel, alle Wege)
#   S3 Wege mit Ziel (Register, Speicher, DSP) in einem neuen ng_-Modul oder in der Hülle >= +1,5 ns
#   S3a Wege von Zellen der neuen Module an Ausgänge des Tops >= +1,5 ns (OOC-Annahme 2 ns am Ausgang)
#   S4 WHS >= 0   S5 0 Latches
#   S6 alle DSP der neuen Module mit A-, B-, M- und P-Register   S7 Blockspeicher je Instanz wie erwartet
#   S8 kein Speicher der neuen Module als Registerfeld aufgelöst

set_param general.maxThreads 4
set ng     [file normalize [lindex $argv 0]]
set fpga   [file normalize [lindex $argv 1]]
set out    [file normalize [lindex $argv 2]]
set erg    [file normalize [lindex $argv 3]]
set ablauf [expr {[llength $argv] > 4 ? [lindex $argv 4] : "standard"}]
set teil xc7z020clg400-1
file mkdir $out
cd $out
foreach f {schlitz_map.hex schlitz_ref.hex schlitz_pilot.hex schlitz_g33.hex schlitz_vt.hex schlitz_v.hex
           schlitz_w64.hex schlitz_ab2.hex schlitz_ab4.hex schlitz_ab6.hex schlitz_ab8.hex} {
    file copy -force $ng/rtl/rom/$f $out/$f
}
foreach f {twiddle64_tx_s20p18.hex twiddle64.hex sin1024.hex} {
    file copy -force $fpga/rtl/rom/$f $out/$f
}
set f [open $out/takt.xdc w]
puts $f {create_clock -name clk -period 10.000 [get_ports clk]}
puts $f {set_input_delay -clock clk 2.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $f {set_output_delay -clock clk 2.000 [get_ports -filter {DIRECTION == OUT}]}
close $f

# Name, Top, Generics, Quellen ng/rtl, Quellen fpga/rtl, Teile {Instanz Bezeichnung neu(1)/Bestand(0)}
set TOPS {
    tx ng_tx_slot {} {ng_cellmap ng_mapper ng_ofdm_tx ng_txlp ng_tx_slot} {hnap_fft64}
        {u_map ng_mapper 1 u_ofdm ng_ofdm_tx 1 u_ofdm/u_fft hnap_fft64 0 u_lp ng_txlp 1}
    rx ng_rx_slot {BEOB=0} {ng_rx_slot ng_ref_est ng_wiener ng_eq ng_demap_ml ng_softbuf}
        {hnap_rx_ringbuf hnap_rx_load hnap_nco hnap_fft64 hnap_cordic hnap_divu}
        {u_ref ng_ref_est 1 u_wien ng_wiener 1 u_eq ng_eq 1 u_dm ng_demap_ml 1 u_sb ng_softbuf 1
         u_rb hnap_rx_ringbuf 0 u_ld hnap_rx_load 0 u_fft hnap_fft64 0 u_cor hnap_cordic 0 u_div hnap_divu 0}
}
# erwartete Blockspeicher je Instanz {RAMB36 RAMB18} (aus den Köpfen der RTL-Dateien und den Berichten der Autoren):
#   tx: hnap_fft64 Arbeitsspeicher 1 RAMB36, ng_ofdm_tx Ausgabepuffer 1 RAMB18
#   rx: ng_wiener V-Tafel 1, ng_eq Zellpuffer 1, ng_softbuf 3, hnap_fft64 1 RAMB36; hnap_rx_ringbuf 1, hnap_nco 1 RAMB18
set ERWARTET(tx) {u_ofdm/u_fft {1 0} u_ofdm {1 1} u_map {0 0} u_lp {0 0}}
set ERWARTET(rx) {u_wien {1 0} u_eq {1 0} u_sb {3 0} u_fft {1 0} u_rb {0 1} u_ld {0 1} u_ref {0 0} u_dm {0 0}}
# beschreibbare Speicher der neuen Module (RTL-Namen), die nicht als Flipflops aufgelöst sein dürfen
set SPEICHER {vrom hgp_m hp_m h_m gs_m ram obuf zbuf ybuf gsmem zpmem thmem cmem zrmem dmem gmem gammem rbuf hgbuf
              hgamem mem}

# ------------------------------------------------------------------------------------------------ Hilfen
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
        set c [get_cells -hier -quiet -filter "NAME == \"$zelle\""]
        if {[llength $c] == 0} {
            return [dict create lut 0 lutram 0 srl 0 ff 0 r36 0 r18 0 dsp 0 kachel 0.0]
        }
        set t [report_utilization -cells $c -return_string]
    }
    set d [dict create]
    foreach {k n} {lut "Slice LUTs" lutram "LUT as Distributed RAM" srl "LUT as Shift Register" ff "Slice Registers"
                   r36 "RAMB36/FIFO" r18 "RAMB18" dsp "DSPs"} {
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

proc slack {p} {
    if {$p eq ""} { return 99.0 }
    return [get_property SLACK $p]
}

set PRUEF {}
proc merke {k name ok wert} {
    global PRUEF
    lappend PRUEF [list $k $name $ok $wert]
}

# ------------------------------------------------------------------------------------------------ ein Top
proc lauf {name top gen qng qfpga teile} {
    global ng fpga out teil R ERWARTET SPEICHER ablauf
    set t0 [clock seconds]
    set qs {}
    foreach q $qng { lappend qs $ng/rtl/$q.v }
    foreach q $qfpga { lappend qs $fpga/rtl/$q.v }
    read_verilog $qs
    read_xdc -mode out_of_context $out/takt.xdc
    if {$gen eq ""} {
        synth_design -top $top -part $teil -mode out_of_context
    } else {
        synth_design -top $top -part $teil -mode out_of_context -generic $gen
    }
    report_utilization -file $out/${name}_synth_util.rpt
    set R($name,wns_syn) [slack [lindex [get_timing_paths -max_paths 1 -setup] 0]]
    set R($name,pfad_syn) [pfad [lindex [get_timing_paths -max_paths 1 -setup] 0]]

    if {$ablauf eq "board"} {
        # wie der Board-Bau des Bestands (fpga/board/scripts/build_hw.tcl:122-125)
        opt_design
        place_design -directive Explore
        phys_opt_design -directive AggressiveExplore
        route_design -directive Explore
    } else {
        opt_design
        place_design
        route_design
    }
    report_utilization -file $out/${name}_impl_util.rpt
    report_utilization -hierarchical -hierarchical_depth 2 -file $out/${name}_impl_util_hier.rpt
    report_timing_summary -max_paths 10 -file $out/${name}_impl_timing.rpt
    report_timing -max_paths 40 -nworst 1 -unique_pins -sort_by slack -file $out/${name}_impl_worst40.rpt
    set rs [report_route_status -return_string]
    set fehlnetze -1
    regexp {nets with routing errors[. ]*:\s*([0-9]+)} $rs -> fehlnetze
    set R($name,routefehler) $fehlnetze

    set p  [lindex [get_timing_paths -max_paths 1 -setup] 0]
    set pi [lindex [get_timing_paths -max_paths 1 -setup -from [all_registers] -to [all_registers]] 0]
    set ph [lindex [get_timing_paths -max_paths 1 -hold] 0]
    set R($name,wns) [slack $p]
    set R($name,pfad) [pfad $p]
    set R($name,pfad_int) [pfad $pi]
    set R($name,whs) [slack $ph]
    set R($name,top) [belegung ""]
    set R($name,topname) $top
    # Teile: Belegung und schlechtester Weg mit Ziel im Teil (in einem neuen Teil ohne die darin steckenden
    # Bestandsteile, z. B. hnap_fft64 in ng_ofdm_tx)
    set R($name,teile) {}
    set alt_filter {}
    foreach {inst bez neu} $teile { if {!$neu} { lappend alt_filter "NAME !~ $inst/*" } }
    foreach {inst bez neu} $teile {
        set R($name,bel,$inst) [belegung $inst]
        set f "IS_SEQUENTIAL && NAME =~ $inst/*"
        if {$neu} {
            foreach {i2 b2 n2} $teile { if {!$n2 && [string match $inst/* $i2]} { append f " && NAME !~ $i2/*" } }
        }
        set ziel [get_cells -hier -quiet -filter $f]
        set pp ""
        if {[llength $ziel]} { set pp [lindex [get_timing_paths -max_paths 1 -setup -to $ziel] 0] }
        set R($name,wns,$inst) [slack $pp]
        set R($name,pfad,$inst) [pfad $pp]
        lappend R($name,teile) $inst $bez $neu
    }
    # Hülle: Register des Tops selbst (kein / im Namen)
    set ziel [get_cells -hier -quiet -filter {IS_SEQUENTIAL && NAME !~ */*}]
    set pp ""
    if {[llength $ziel]} { set pp [lindex [get_timing_paths -max_paths 1 -setup -to $ziel] 0] }
    set R($name,wns,huelle) [slack $pp]
    set R($name,pfad,huelle) [pfad $pp]
    # Ausgänge, getrennt nach dem Start: aus neuen Modulen/Hülle bzw. aus dem Bestand (dort geht die Leitung im
    # Gesamtdesign an Module des Bestands, z. B. die Teilerergebnisse an hnap_sync)
    set zn [get_cells -hier -quiet -filter "IS_SEQUENTIAL && [join [concat [list {NAME =~ *}] $alt_filter] { && }]"]
    set po ""
    if {[llength $zn]} { set po [lindex [get_timing_paths -max_paths 1 -setup -from $zn -to [all_outputs]] 0] }
    set R($name,wns,aus) [slack $po]
    set R($name,pfad,aus) [pfad $po]
    set za {}
    foreach {inst bez neu} $teile {
        if {!$neu} { set za [concat $za [get_cells -hier -quiet -filter "IS_SEQUENTIAL && NAME =~ $inst/*"]] }
    }
    set po ""
    if {[llength $za]} { set po [lindex [get_timing_paths -max_paths 1 -setup -from $za -to [all_outputs]] 0] }
    set R($name,wns,aus_alt) [slack $po]
    set R($name,pfad,aus_alt) [pfad $po]
    # neue Module: alle Ziele in Teilen mit neu = 1 und in der Hülle (die Hüllen sind neu); Ausgänge getrennt (S3a)
    set wns_neu $R($name,wns,huelle)
    set pfad_neu $R($name,pfad,huelle)
    foreach {inst bez neu} $teile {
        if {$neu && $R($name,wns,$inst) < $wns_neu} {
            set wns_neu $R($name,wns,$inst)
            set pfad_neu $R($name,pfad,$inst)
        }
    }
    set R($name,wns_neu) $wns_neu
    set R($name,pfad_neu) $pfad_neu

    # DSP
    set R($name,dsp) {}
    set dsp_ohne 0
    foreach c [lsort [get_cells -hier -quiet -filter {REF_NAME =~ DSP48*}]] {
        set a [get_property AREG $c]; set b [get_property BREG $c]
        set m [get_property MREG $c]; set pr [get_property PREG $c]
        set bestand 0
        foreach {inst bez neu} $teile { if {!$neu && [string match $inst/* $c]} { set bestand 1 } }
        lappend R($name,dsp) [format "%s: A %s B %s M %s P %s%s" $c $a $b $m $pr [expr {$bestand ? " (Bestand)" : ""}]]
        if {!$bestand && ($a < 1 || $b < 1 || $m < 1 || $pr < 1)} { incr dsp_ohne }
    }
    set R($name,latch) [llength [get_cells -hier -quiet -filter {REF_NAME =~ LD*}]]
    # Blockspeicher
    set R($name,bram) {}
    foreach c [lsort [get_cells -hier -quiet -filter {REF_NAME =~ RAMB*}]] {
        lappend R($name,bram) [format "%s: %s, DOA_REG %s, DOB_REG %s" $c [get_property REF_NAME $c] \
                                   [get_property DOA_REG $c] [get_property DOB_REG $c]]
    }
    set R($name,bram_inst) {}
    set inst_ok 1
    foreach {i e} $ERWARTET($name) {
        set n36 [llength [get_cells -hier -quiet -filter "REF_NAME =~ RAMB36* && NAME =~ $i/*"]]
        set n18 [llength [get_cells -hier -quiet -filter "REF_NAME =~ RAMB18* && NAME =~ $i/*"]]
        lappend R($name,bram_inst) [format "%s: %d RAMB36 + %d RAMB18 (erwartet %d + %d)" $i $n36 $n18 \
                                        [lindex $e 0] [lindex $e 1]]
        if {$n36 != [lindex $e 0] || $n18 != [lindex $e 1]} { set inst_ok 0 }
    }
    # Speicher als Registerfeld
    set oder {}
    foreach m $SPEICHER { lappend oder "NAME =~ \"*/${m}_reg*\"" }
    set ffmem {}
    foreach c [get_cells -hier -quiet -filter "PRIMITIVE_GROUP == FLOP_LATCH && ([join $oder { || }])"] {
        set bestand 0
        foreach {inst bez neu} $teile { if {!$neu && [string match $inst/* $c]} { set bestand 1 } }
        # Freigabe-Flipflops der Stromsparoptimierung von opt_design an Blockspeichern (…_cooolgate_en_gate_…)
        # sind kein aufgelöster Speicher
        if {[string match *cooolgate* $c]} { set bestand 1 }
        if {!$bestand} { lappend ffmem $c }
    }
    set R($name,ffmem) [llength $ffmem]
    set R($name,ffmem_namen) [lrange [lsort $ffmem] 0 9]
    set R($name,t) [expr {[clock seconds] - $t0}]

    # Kurzfassung je Top (auch als Zwischenstand, falls der zweite Lauf abbricht)
    set s [open $out/${name}_summary.txt w]
    puts $s "$top, $teil, out of context, 10 ns, E/A 2 ns, Ablauf $ablauf, $R($name,t) s"
    puts $s "WNS nach Synthese:    $R($name,pfad_syn)"
    puts $s "WNS nach Verdrahtung: $R($name,pfad)"
    puts $s "Register -> Register: $R($name,pfad_int)"
    puts $s "neue Module:          $R($name,pfad_neu)"
    puts $s [format "WHS nach Verdrahtung: %+.3f ns; Netze mit Verdrahtungsfehlern: %s" $R($name,whs) $fehlnetze]
    puts $s "Top: $R($name,top)"
    foreach {inst bez neu} $teile { puts $s "$inst ($bez): $R($name,bel,$inst); $R($name,pfad,$inst)" }
    puts $s "Hülle: $R($name,pfad,huelle)"
    puts $s "Ausgänge aus neuen Zellen: $R($name,pfad,aus)"
    puts $s "Ausgänge aus dem Bestand: $R($name,pfad,aus_alt)"
    foreach z $R($name,dsp) { puts $s "  DSP $z" }
    foreach z $R($name,bram_inst) { puts $s "  $z" }
    foreach z $R($name,bram) { puts $s "  $z" }
    puts $s "Latches $R($name,latch), Speicher als Register $R($name,ffmem) FF: $R($name,ffmem_namen)"
    close $s

    merke S1 "$name vollständig verdrahtet" [expr {$fehlnetze == 0}] "$fehlnetze Netze mit Fehlern"
    merke S2 "$name WNS nach Verdrahtung >= +1,5 ns (alle Wege)" [expr {$R($name,wns) >= 1.5}] \
        [format "%+.3f ns" $R($name,wns)]
    merke S3 "$name Wege mit Ziel in neuen Modulen >= +1,5 ns" [expr {$wns_neu >= 1.5}] [format "%+.3f ns" $wns_neu]
    merke S3a "$name Wege aus neuen Modulen an Ausgänge >= +1,5 ns" [expr {$R($name,wns,aus) >= 1.5}] \
        [format "%+.3f ns" $R($name,wns,aus)]
    merke S4 "$name WHS >= 0" [expr {$R($name,whs) >= 0.0}] [format "%+.3f ns" $R($name,whs)]
    merke S5 "$name 0 Latches" [expr {$R($name,latch) == 0}] "$R($name,latch) Latches"
    merke S6 "$name DSP der neuen Module mit A/B/M/P-Register" [expr {$dsp_ohne == 0}] \
        "[llength $R($name,dsp)] DSP, $dsp_ohne neue ohne vollständige Register"
    merke S7 "$name Blockspeicher je Instanz wie erwartet" $inst_ok [join $R($name,bram_inst) "; "]
    merke S8 "$name kein Speicher als Registerfeld" [expr {$R($name,ffmem) == 0}] "$R($name,ffmem) FF"

    close_design
    remove_files -quiet [get_files -quiet]
}

foreach {name top gen qng qfpga teile} $TOPS {
    lauf $name $top $gen $qng $qfpga $teile
}

# ------------------------------------------------------------------------------------------------ ergebnis.txt
proc g {d k} { return [dict get $d $k] }
proc zeile_bel {titel d} {
    return [format "  %-36s %6d %6d %6d %6d %6d %7.1f %4d" $titel [g $d lut] [g $d lutram] [g $d ff] \
                [g $d r36] [g $d r18] [g $d kachel] [g $d dsp]]
}
proc zeile_zahl {titel lut lr ff r36 r18 k dsp} {
    return [format "  %-36s %6d %6s %6d %6s %6s %7.1f %4d" $titel $lut $lr $ff $r36 $r18 $k $dsp]
}
proc pz {a b} { return [format "%.1f %%" [expr {100.0 * $a / $b}]] }
proc rel {ist soll} {
    if {$soll == 0} { return "–" }
    return [format "%.1f×" [expr {double($ist) / $soll}]]
}
# Summe neu = Top minus Bestandsteile
proc neu_summe {name} {
    global R
    set d $R($name,top)
    foreach k {lut lutram ff r36 r18 kachel dsp} { set s($k) [g $d $k] }
    foreach {inst bez neu} $R($name,teile) {
        if {!$neu} { foreach k {lut lutram ff r36 r18 kachel dsp} { set s($k) [expr {$s($k) - [g $R($name,bel,$inst) $k]}] } }
    }
    return [dict create lut $s(lut) lutram $s(lutram) ff $s(ff) r36 $s(r36) r18 $s(r18) kachel $s(kachel) dsp $s(dsp)]
}
proc huelle {name} {
    # Top minus alle Teile der ersten Ebene (Teile mit / im Namen stecken in ihrer Elterninstanz)
    global R
    set d $R($name,top)
    foreach k {lut lutram ff r36 r18 kachel dsp} { set s($k) [g $d $k] }
    foreach {inst bez neu} $R($name,teile) {
        if {[string first / $inst] < 0} {
            foreach k {lut lutram ff r36 r18 kachel dsp} { set s($k) [expr {$s($k) - [g $R($name,bel,$inst) $k]}] }
        }
    }
    return [dict create lut $s(lut) lutram $s(lutram) ff $s(ff) r36 $s(r36) r18 $s(r18) kachel $s(kachel) dsp $s(dsp)]
}

set n_pruef [llength $PRUEF]
set n_fehl 0
foreach p $PRUEF { if {![lindex $p 2]} { incr n_fehl } }
set zeile [format "NG_SYNTH_RESULT schlitz %s checks=%d failed=%d wns_tx=%+.3f wns_rx=%+.3f wns_neu_tx=%+.3f wns_neu_rx=%+.3f wns_aus_tx=%+.3f wns_aus_rx=%+.3f" \
               [expr {$n_fehl == 0 ? "PASS" : "FAIL"}] $n_pruef $n_fehl $R(tx,wns) $R(rx,wns) $R(tx,wns_neu) $R(rx,wns_neu) \
               $R(tx,wns,aus) $R(rx,wns,aus)]

set NT [neu_summe tx]
set NR [neu_summe rx]
set HT [huelle tx]
set HR [huelle rx]
# ofdm ohne FFT
set OT $R(tx,bel,u_ofdm)
set FT $R(tx,bel,u_ofdm/u_fft)
foreach k {lut lutram ff r36 r18 kachel dsp} { set o($k) [expr {[g $OT $k] - [g $FT $k]}] }
set OOF [dict create lut $o(lut) lutram $o(lutram) ff $o(ff) r36 $o(r36) r18 $o(r18) kachel $o(kachel) dsp $o(dsp)]

set z {}
lappend z "# ng/tb/schlitz_synth – Out-of-context-Synthese und Implementierung des Schlitz-RTL von HNAP-NG: Sender"
lappend z "# ng_tx_slot und Empfänger ng_rx_slot (je samt eingebundener Module aus fpga/rtl) für xc7z020clg400-1 bei 10 ns"
lappend z "Lauf:       [clock format [clock seconds] -format {%Y-%m-%d %H:%M}], Ablauf $ablauf"
lappend z "Aufruf:     systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/schlitz_synth all"
lappend z "Werkzeug:   Vivado [version -short], set_param general.maxThreads 4; ng_rx_slot mit BEOB = 0"
lappend z "Annahmen:   out of context, Takt 10,000 ns, Ein-/Ausgangsverzögerung 2 ns gegen den Takt; Zahlen nach"
lappend z "            opt_design/place_design/route_design (report_utilization, report_timing)"
lappend z "Ergebnis:   $zeile"
lappend z ""
lappend z "Fläche nach Verdrahtung (LUT = Slice LUTs, davon LUT-RAM; Kacheln = RAMB36 + RAMB18/2) und schlechteste"
lappend z "Zeitreserve je Teil (Wege mit Ziel im Teil; Bestand = unverändert aus fpga/rtl):"
lappend z [format "  %-36s %6s %6s %6s %6s %6s %7s %4s  %s" "" LUT LUTRAM FF RAMB36 RAMB18 Kacheln DSP "WNS (Ziel im Teil)"]
foreach n {tx rx} {
    set tn [expr {$n eq "tx" ? "Top ng_tx_slot (Sender)" : "Top ng_rx_slot (Empfänger)"}]
    lappend z "[zeile_bel $tn $R($n,top)]  [format %+.3f $R($n,wns)] ns"
    foreach {inst bez neu} $R($n,teile) {
        set ein [expr {[string first / $inst] < 0 ? "    " : "      "}]
        set zus [expr {$neu ? "" : " Bestand"}]
        lappend z "[zeile_bel "$ein$bez ($inst)$zus" $R($n,bel,$inst)]  [format %+.3f $R($n,wns,$inst)] ns"
    }
    set hd [huelle $n]
    lappend z "[zeile_bel "    Hülle $R($n,topname)" $hd]  [format %+.3f $R($n,wns,huelle)] ns"
    lappend z "[format "  %-36s %6s %6s %6s %6s %6s %7s %4s" "    Ausgänge aus neuen Zellen" "" "" "" "" "" "" ""]  [format %+.3f $R($n,wns,aus)] ns"
    lappend z "[format "  %-36s %6s %6s %6s %6s %6s %7s %4s" "    Ausgänge aus dem Bestand" "" "" "" "" "" "" ""]  [format %+.3f $R($n,wns,aus_alt)] ns"
    set nn [neu_summe $n]
    lappend z "[zeile_bel "  nur neue ng_-Module ($n)" $nn]  [format %+.3f $R($n,wns_neu)] ns"
}
lappend z "  (ng_ofdm_tx enthält hnap_fft64 und ng_cellmap; „nur neue ng_-Module“ = Top minus Bestand. WNS eines neuen Teils:"
lappend z "  Ziel im Teil ohne darin steckende Bestandsteile (ng_ofdm_tx ohne hnap_fft64); WNS der neuen Module = schlechtester"
lappend z "  Weg mit Ziel in einem neuen Modul oder in der Hülle (S3); Wege von neuen Zellen an Ausgänge getrennt (S3a). Ein- und"
lappend z "  Ausgänge tragen die OOC-Annahme von 2 ns; Ausgänge aus dem Bestand gehen im Gesamtdesign an Bestandsmodule.)"
lappend z ""
lappend z "Zeit (WNS = schlechteste Reserve Setup, WHS = Hold; Pfad: Reserve, Logikstufen, Datenweg, Start -> Ziel):"
foreach n {tx rx} {
    lappend z "  $n: WNS nach Synthese [format %+.3f $R($n,wns_syn)] ns, nach Verdrahtung [format %+.3f $R($n,wns)] ns,\
WHS [format %+.3f $R($n,whs)] ns, Netze mit Verdrahtungsfehlern $R($n,routefehler), Laufzeit $R($n,t) s"
    lappend z "      schlechtester Pfad nach Synthese:     $R($n,pfad_syn)"
    lappend z "      schlechtester Pfad nach Verdrahtung:  $R($n,pfad)"
    lappend z "      schlechtester Register -> Register:   $R($n,pfad_int)"
    lappend z "      schlechtester in neue Module:         $R($n,pfad_neu)"
    foreach {inst bez neu} $R($n,teile) { lappend z "      $inst: $R($n,pfad,$inst)" }
    lappend z "      Hülle: $R($n,pfad,huelle)"
    lappend z "      Ausgänge aus neuen Zellen: $R($n,pfad,aus)"
    lappend z "      Ausgänge aus dem Bestand: $R($n,pfad,aus_alt)"
}
lappend z ""
lappend z "DSP, Blockspeicher, Latches:"
foreach n {tx rx} {
    lappend z "  $n: Latches $R($n,latch), Flipflops mit Speichernamen $R($n,ffmem) $R($n,ffmem_namen)"
    foreach x $R($n,dsp) { lappend z "      DSP $x" }
    foreach x $R($n,bram_inst) { lappend z "      $x" }
    foreach x $R($n,bram) { lappend z "      $x" }
}
lappend z ""
# ------------------------------------------------ Vergleich mit der Schätzung (ng/fpga/schlitz_architektur.md §6)
lappend z "Vergleich mit der Schätzung (ng/fpga/schlitz_architektur.md §6, Tabelle Zeilen 173-180; Schätzung LUT/FF/DSP/Kacheln):"
lappend z [format "  %-40s %18s | %6s %6s %4s %7s | %s" "Block" "Schätzung" LUT FF DSP Kacheln "LUT ist/geschätzt"]
proc vgl {titel sl sf sd sk d} {
    return [format "  %-40s %5d %5d %2d %4.1f | %6d %6d %4d %7.1f | %s" $titel $sl $sf $sd $sk [g $d lut] [g $d ff] \
                [g $d dsp] [g $d kachel] [rel [g $d lut] $sl]]
}
lappend z [vgl "ng_ref_est (R1–R7)" 450 400 1 0 $R(rx,bel,u_ref)]
lappend z [vgl "ng_wiener (R8) + V-ROM" 300 250 2 1 $R(rx,bel,u_wien)]
lappend z [vgl "ng_eq (D1, E1, Zellpuffer)" 650 700 2 1 $R(rx,bel,u_eq)]
lappend z [vgl "ng_demap_ml (E2, E3)" 400 400 4 0 $R(rx,bel,u_dm)]
lappend z [vgl "ng_softbuf 2 × 8192 × 6" 60 20 0 3 $R(rx,bel,u_sb)]
lappend z [vgl "Ablauf, Arbiter (hier: Hülle ng_rx_slot)" 250 250 0 0 $HR]
set txn [dict create lut [expr {[g $NT lut]}] lutram 0 ff [g $NT ff] r36 [g $NT r36] r18 [g $NT r18] kachel [g $NT kachel] dsp [g $NT dsp]]
lappend z [vgl "ng_txlp, Fenster, ng_cellmap/Tafeln (Sender)" 260 183 1 0 $txn]
set sl [expr {450 + 300 + 650 + 400 + 60 + 250 + 260}]
set sf [expr {400 + 250 + 700 + 400 + 20 + 250 + 183}]
set sumd [dict create lut [expr {[g $NR lut] + [g $NT lut]}] lutram 0 ff [expr {[g $NR ff] + [g $NT ff]}] \
              r36 0 r18 0 kachel [expr {[g $NR kachel] + [g $NT kachel]}] dsp [expr {[g $NR dsp] + [g $NT dsp]}]]
lappend z [vgl "Summe ohne Zuschlag" $sl $sf 10 5 $sumd]
lappend z [vgl "Summe + 25 % (Schätzung ≈ 2 950 / 2 750)" 2950 2750 10 5 $sumd]
lappend z "  Sender-Zeile ist: ng_mapper + ng_ofdm_tx ohne hnap_fft64 + ng_txlp + Hülle ng_tx_slot = Top minus hnap_fft64;"
lappend z "  ng_ofdm_tx ohne FFT allein: [g $OOF lut] LUT, [g $OOF ff] FF, [g $OOF kachel] Kacheln. Die §6-Schätzung nahm an,"
lappend z "  dass der Sender die vorhandene IFFT mitbenutzt; gebaut ist (ng/fpga/einbau_m1.md §3) ein zweiter OFDM-Sender mit"
lappend z "  eigener hnap_fft64: [g $FT lut] LUT, [g $FT ff] FF, [g $FT kachel] Kacheln, [g $FT dsp] DSP (Zeile hnap_fft64 oben)."
lappend z ""
# ------------------------------------------------ Belegung des Bausteins
# heutiger Stand (ng/fpga/schlitz_architektur.md:169; fpga/docs/ARCHITEKTUR.md:100) und Baustein
set IST_LUT 21183;  set GES_LUT 53200
set IST_FF  21557;  set GES_FF 106400
set IST_K   55.5;   set GES_K 140
set IST_DSP 35;     set GES_DSP 220
# LDPC (ng/tb/ldpc_synth/ergebnis.txt:27 Summe enc + dec + ROM einmal; :106 entfällt Viterbi + Interleaver-ROM)
set LD_LUT 2627; set LD_FF 2324; set LD_K 31.0; set LD_DSP 0
set VI_LUT 1318; set VI_FF 1137; set VI_K 11.5
# entfällt nach schlitz_architektur.md §6 (Zeilen 181-182): hnap_demap_soft, Speicher hnap_softbuf + hnap_cellfifo
set DS_LUT 1707; set DS_FF 1242; set DS_DSP 3; set DS_K 1.0
set SB_LUT 30;   set SB_FF 0;    set SB_K 2.5
set e_lut [expr {[g $NR lut] + [g $NT lut] + [g $FT lut]}]
set e_ff  [expr {[g $NR ff] + [g $NT ff] + [g $FT ff]}]
set e_k   [expr {[g $NR kachel] + [g $NT kachel] + [g $FT kachel]}]
set e_dsp [expr {[g $NR dsp] + [g $NT dsp] + [g $FT dsp]}]
set w_lut [expr {$VI_LUT + $DS_LUT + $SB_LUT}]
set w_ff  [expr {$VI_FF + $DS_FF + $SB_FF}]
set w_k   [expr {$VI_K + $DS_K + $SB_K}]
set w_dsp $DS_DSP
set b_lut [expr {$IST_LUT + $e_lut + $LD_LUT - $w_lut}]
set b_ff  [expr {$IST_FF + $e_ff + $LD_FF - $w_ff}]
set b_k   [expr {$IST_K + $e_k + $LD_K - $w_k}]
set b_dsp [expr {$IST_DSP + $e_dsp + $LD_DSP - $w_dsp}]
lappend z "Belegung des Bausteins (xc7z020: 53 200 LUT, 106 400 FF, 140 Kacheln, 220 DSP). Heutiger Stand 21 183 LUT, 21 557 FF,"
lappend z "55,5 Kacheln, 35 DSP (ng/fpga/schlitz_architektur.md:169, fpga/docs/ARCHITEKTUR.md:100). Summen aus OOC-Zahlen,"
lappend z "nicht gemeinsam implementiert; im Gesamtdesign können Optimierungen über Modulgrenzen sie etwas verschieben."
lappend z [format "  %-58s %8s %8s %8s %6s" "" LUT FF Kacheln DSP]
lappend z [format "  %-58s %8d %8d %8.1f %6d" "heute" $IST_LUT $IST_FF $IST_K $IST_DSP]
lappend z [format "  %-58s %+8d %+8d %+8.1f %+6d" "+ Empfänger, nur neue ng_-Module (dieser Lauf)" [g $NR lut] [g $NR ff] [g $NR kachel] [g $NR dsp]]
lappend z [format "  %-58s %+8d %+8d %+8.1f %+6d" "+ Sender, neue ng_-Module (dieser Lauf)" [g $NT lut] [g $NT ff] [g $NT kachel] [g $NT dsp]]
lappend z [format "  %-58s %+8d %+8d %+8.1f %+6d" "+ zweite hnap_fft64 im Sender (dieser Lauf, einbau_m1.md §3)" [g $FT lut] [g $FT ff] [g $FT kachel] [g $FT dsp]]
lappend z [format "  %-58s %+8d %+8d %+8.1f %+6d" "+ LDPC Kodierer + Decoder + ROM (ldpc_synth/ergebnis.txt:27)" $LD_LUT $LD_FF $LD_K $LD_DSP]
lappend z [format "  %-58s %+8d %+8d %+8.1f %+6d" "− hnap_viterbi27 + hnap_ilv_rom (ldpc_synth/ergebnis.txt:106)" [expr {-$VI_LUT}] [expr {-$VI_FF}] [expr {-$VI_K}] 0]
lappend z [format "  %-58s %+8d %+8d %+8.1f %+6d" "− hnap_demap_soft (schlitz_architektur.md:181, OOC)" [expr {-$DS_LUT}] [expr {-$DS_FF}] [expr {-$DS_K}] [expr {-$DS_DSP}]]
lappend z [format "  %-58s %+8d %+8d %+8.1f %+6d" "− Speicher hnap_softbuf + hnap_cellfifo (ebd. :182)" [expr {-$SB_LUT}] [expr {-$SB_FF}] [expr {-$SB_K}] 0]
lappend z [format "  %-58s %8d %8d %8.1f %6d" "danach (Summe)" $b_lut $b_ff $b_k $b_dsp]
lappend z [format "  %-58s %8s %8s %8s %6s" "Belegung danach" [pz $b_lut $GES_LUT] [pz $b_ff $GES_FF] [pz $b_k $GES_K] [pz $b_dsp $GES_DSP]]
lappend z [format "  %-58s %8s %8s %8s %6s" "heute" [pz $IST_LUT $GES_LUT] [pz $IST_FF $GES_FF] [pz $IST_K $GES_K] [pz $IST_DSP $GES_DSP]]
lappend z [format "  %-58s %8d %8d %8.1f %6d" "frei danach" [expr {$GES_LUT - $b_lut}] [expr {$GES_FF - $b_ff}] [expr {$GES_K - $b_k}] [expr {$GES_DSP - $b_dsp}]]
lappend z "  Nicht enthalten: ng_rx_chain/ng_slotctl (Schlitzsteuerung, Arbiter mit dem Bestand), Kontextspeicher, Prüfsumme,"
lappend z "  RXQ-Packer; bedingt entfallende hnap_eq_track/hnap_chest (schlitz_architektur.md:185, −3 004 LUT) nicht abgezogen."
lappend z ""
# Verlauf der Zeitkorrekturen: Messwerte früherer Läufe dieses Skripts (fester Text)
lappend z "Verlauf der Zeitkorrekturen am Empfänger (Läufe dieses Skripts am 2026-11-27, Ablauf standard; WNS mit Ziel im Teil):"
lappend z "  Ausgang: ng/tb/rx_slot/ergebnis.txt (RTL der Vorgänger) +0,747 ns in ng_eq (n2idx -> zps_r, 14 Logikstufen)."
lappend z "  Lauf 1  Pilotsumme in ng_eq (Vorzeichen als Register, Rundung im Startwert, Σ zp einen Takt später): ng_eq +1,225"
lappend z "          (hnap_cordic out_valid -> ng_eq gw_d, 6 Stufen), ng_wiener +1,540, ng_ref_est +1,600, gesamt +1,021"
lappend z "          (hnap_divu -> Ausgang div_out_r)."
lappend z "  Lauf 2  + Antwortregister am CORDIC (ng_rx_slot): ng_eq +2,034; jetzt ng_wiener +1,112 (c1_s0 -> nh_or, 12 Stufen),"
lappend z "          ng_ref_est +1,308 (Zustandsregister mit 107 Lasten -> mns, 7,2 ns Leitung)."
lappend z "  Lauf 3  + nh einen Takt später (ng_wiener), eigene Steuerregister für mh/mn (ng_ref_est): ng_wiener +2,338,"
lappend z "          ng_ref_est +2,205; jetzt ng_eq +1,318 (Operandenauswahl -> B-Eingang des DSP)."
lappend z "  Lauf 4  + Q-Stufe vor dem Rechenwerk von ng_eq: neue Module +1,873, gesamt +1,164 (x_ld_valid -> Laderwahl der"
lappend z "          Hülle -> hnap_rx_load dfrom_r, 11 Stufen); Ablauf wie der Board-Bau: neue Module +1,777, gesamt +1,148."
lappend z "  Lauf 5  + registrierte Wahl des Laderauftraggebers (ng_rx_slot): gesamt +1,088 (Reset-Eingang -> Eingangsregister"
lappend z "          von ng_ref_est über ein gemeinsames Inverternetz mit 243 Lasten), Register -> Register in ng_eq +1,495."
lappend z "  Lauf 6  + Datenregister ohne Reset (ng_ref_est, ng_wiener) = dieser Stand: Ziel in neuen Modulen ab +1,550, Wege aus"
lappend z "          neuen Zellen an Ausgänge ab +1,373, gesamt +0,899 im unveränderten hnap_rx_load; der Ablauf wie der"
lappend z "          Board-Bau (build_board/ergebnis.txt) ergibt dieselben Zahlen."
lappend z "  Bestand je Lauf (Ziel in hnap_rx_load / hnap_cordic): +1,247/+1,492, +1,294/+1,707, +1,453/+1,511, +1,164/+1,623,"
lappend z "          +1,783/+1,562, +0,899/+1,776 ns – dieselben Module schwanken mit der Platzierung um fast 0,9 ns."
lappend z "  Sender in allen Läufen unverändert: gesamt +1,532 ns (hnap_fft64), neue Module +2,184 ns."
lappend z ""
lappend z "Prüfpunkte:"
foreach p $PRUEF {
    lappend z [format "  %-3s %-52s %s %s" [lindex $p 0] [lindex $p 1] [expr {[lindex $p 2] ? "OK  " : "FAIL"}] [lindex $p 3]]
}
lappend z ""
lappend z "Belegung je Ebene (report_utilization -hierarchical, Tiefe 2; Total LUTs = Slice LUTs):"
foreach n {tx rx} {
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
