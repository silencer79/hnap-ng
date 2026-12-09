# build_hw.tcl - Board-Build des HNAP-Bitstroms fuer das LibreSDR in EINEM Stapellauf (AP-41)
#
# Bezug: PLAN AP-41 (Vivado 2022.2 im Batch, Bitstrom ohne negativen Slack, report_cdc, report_utilization
# hierarchisch, Part als eine Variable), ARCH §4.4, §6 (ROM-Dateien), §6.2, §7; D07 §9.5 Schritte 0-5.
#
# Aufruf (Arbeitsverzeichnis beliebig):
#   vivado -mode batch -source board/scripts/build_hw.tcl -tclargs [OUT=<dir>] [PART=<part>] [HNAP_DBG=0|1]
#          [STOP_AFTER=bd|synth|impl|bit] [ADI_LIB=<dir>]
#   Vorgaben: OUT = <fpga>/board/build, PART = xc7z020clg400-1 (D07 §1.1; CLG400 am Gerät belegt, Speedgrade -1 laut Schaltplan, Aufdruck offen – docs/11:336-346), HNAP_DBG = 1,
#             STOP_AFTER = bit, ADI_LIB = Umgebung ADI_LIB, sonst <repo>/ext/adi-hdl/library (nur gelesen; ADI HDL
#             2021_R2-6-gd0336c0f mit paketiertem axi_ad9361, siehe README.md).
# Ergebnis unter OUT:
#   vivado/            Projekt (jeder Lauf legt es neu an, kein Zwischenstand)
#   reports/           Berichte (synth_*, impl_*, cdc*, clock_interaction, exceptions*, drc, methodology) und
#                      Abzuege des Block-Designs (create_bd.tcl), summary.txt (Schluessel=Wert)
#   hnap_libresdr.bit, hnap_libresdr.bit.bin (bootgen), hnap_libresdr.xsa, post_route.dcp
# Abbruch ohne Bitstrom (Exit != 0), wenn nach dem Routen Setup- oder Hold-Slack negativ ist (D07 §9.5 Schritt 4);
# die Berichte sind dann trotzdem geschrieben.

#
# NG (HNAP-NG Stufe A, Stand M1; ng/fpga/einbau_plan.md §4, ng/fpga/einbau_m1.md): zusaetzlich die benutzten Module aus
# <hnap>/ng/rtl (Liste NG_MODULE unten - NICHT der ganze Ordner; seit Stand M2 samt NG-Empfang, ohne ng_tx_slot.v)
# und alle ng/rtl/rom/*.hex als Memory File. board/hnap_top_bd.v instanziiert ng_top. Dieselbe Modulliste steht in
# tb/ap41/run_ap41.py (quellen.sha256); beide gemeinsam aendern.

#
# NG (2026-11-27): Bau in Abschnitten. Ein Vordergrundbefehl darf hoechstens 600 s laufen (Rechnerregeln), der ganze Bau
# dauert rund 10 min. START_AT=impl|bit setzt einen frueheren Lauf mit demselben OUT fort:
#   STOP_AFTER=synth           Projekt, Block-Design, Synthese, Berichte, dazu $OUT/post_synth.dcp
#   START_AT=impl STOP_AFTER=impl   oeffnet post_synth.dcp, Implementierung, post_route.dcp, Berichte, Zeitpruefung
#   START_AT=bit               oeffnet post_route.dcp (nur nach result=impl_ok), Bitstrom, .xsa, .bit.bin
# summary.txt wird dabei fortgeschrieben (seconds_<abschnitt>, seconds = Summe). Ohne START_AT laeuft alles wie bisher
# in einem Lauf. Implementierung und Bitstrom arbeiten im zweiten und dritten Abschnitt ohne Projekt auf dem Checkpoint
# (die .xsa entsteht aus der im Checkpoint mitgefuehrten Hardwarebeschreibung hnap_board_top.hwdef).
# NG (Stand M2, 2026-11-28): mit dem NG-Empfang ist der Entwurf rund 1,5-mal so gross; die Implementierung laesst sich
# deshalb zusaetzlich teilen:
#   START_AT=impl STOP_AFTER=place  oeffnet post_synth.dcp, opt_design, place_design, phys_opt_design, post_place.dcp
#   START_AT=route STOP_AFTER=impl  oeffnet post_place.dcp (nur nach result=place_ok), route_design, post_route.dcp,
#                                   Berichte, Zeitpruefung
# START_AT=impl STOP_AFTER=impl laeuft wie bisher in einem Abschnitt. Nach der Synthese und nach dem Routen schreibt
# ng_netz_bericht reports/ng_netz_synth.txt bzw. ng_netz_impl.txt (DSP-Register, Blockspeicher, Latches, Flipflops mit
# dem Namen eines Speichers); tb/ap41/ap41_check.py (d_ng_netz) wertet beide aus.

# C2.4 (Rückweg (a), Messbau C1b, 2026-11-28): neues Argument NG_RTL=<dir> - Verzeichnis der NG-Module (Liste NG_MODULE)
# und ihrer Tafeln (<dir>/rom/*.hex). Vorgabe unverändert <hnap>/ng/rtl. Damit baut ein eingefrorener Stand (z. B.
# <hnap>/ng/stand/c1b_rtl), während im lebenden Baum weitergeschrieben wird. Das Verzeichnis steht als ng_rtl in
# reports/summary.txt; tb/ap41/run_ap41.py übergibt es aus der Umgebungsvariablen NG_RTL (quellen.sha256 nennt dann
# dieselben Dateien). Wirkt nur im ersten Abschnitt (START_AT=bd): die späteren arbeiten auf den Checkpoints.

set t_start [clock seconds]
set script_dir [file dirname [file normalize [info script]]]
set FPGA [file normalize "$script_dir/../.."]
set NG   [file normalize "$FPGA/../ng"]

# ------------------------------------------------------------------------------------------- Variablen
set PART       xc7z020clg400-1
set HNAP_DBG   1
set STOP_AFTER bit
set START_AT   bd
set ADI_LIB    [expr {[info exists ::env(ADI_LIB)] ? $::env(ADI_LIB) : [file normalize "$FPGA/../ext/adi-hdl/library"]}]
set OUT        $FPGA/board/build
set NG_RTL     $NG/rtl
foreach a $argv {
    if {![regexp {^(PART|HNAP_DBG|STOP_AFTER|START_AT|ADI_LIB|OUT|NG_RTL)=(.*)$} $a -> k v]} {
        error "build_hw: unbekanntes Argument '$a'"
    }
    set $k $v
}
set NG_RTL [file normalize $NG_RTL]
if {[lsearch -exact {bd synth place impl bit} $STOP_AFTER] < 0} { error "build_hw: STOP_AFTER '$STOP_AFTER'" }
if {[lsearch -exact {bd impl route bit} $START_AT] < 0} { error "build_hw: START_AT '$START_AT'" }
if {($START_AT eq "impl" && $STOP_AFTER in {bd synth}) || ($START_AT eq "route" && $STOP_AFTER in {bd synth place})
    || ($START_AT eq "bit" && $STOP_AFTER ne "bit")} {
    error "build_hw: START_AT=$START_AT passt nicht zu STOP_AFTER=$STOP_AFTER"
}
set OUT [file normalize $OUT]
set RPT_DIR "$OUT/reports"
file mkdir $RPT_DIR

# NG: hoechstens 4 Rechenfaeden fuer place/route/phys_opt/Timing (Rechnerregeln CLAUDE.md; der Bestand lief mit der
# Vorgabe 8, synth_design schon mit 4). Aendert die Ergebnisse nicht, nur die Laufzeit.
set_param general.maxThreads 4

set ist_vivado [version -short]
if {![string match "2022.2*" $ist_vivado]} { error "build_hw: Vivado $ist_vivado, verlangt 2022.2 (PLAN AP-41)" }
puts "build_hw: Vivado $ist_vivado, PART $PART, HNAP_DBG $HNAP_DBG, OUT $OUT"

set summary [dict create part $PART hnap_dbg $HNAP_DBG vivado $ist_vivado stop_after $STOP_AFTER]
# NG: Fortsetzung - Kennzahlen des vorigen Abschnitts uebernehmen
if {$START_AT ne "bd"} {
    if {![file exists $RPT_DIR/summary.txt]} { error "build_hw: START_AT=$START_AT ohne $RPT_DIR/summary.txt" }
    set fh [open $RPT_DIR/summary.txt r]
    set alt [dict create]
    foreach z [split [read $fh] "\n"] {
        if {[regexp {^([^=]+)=(.*)$} $z -> k v]} { dict set alt $k $v }
    }
    close $fh
    foreach k {part hnap_dbg} {
        if {[dict exists $alt $k] && [dict get $alt $k] ne [dict get $summary $k]} {
            error "build_hw: START_AT=$START_AT, $k [dict get $alt $k] im vorigen Abschnitt, jetzt [dict get $summary $k]"
        }
    }
    set erwartet [dict get {impl synth_ok route place_ok bit impl_ok} $START_AT]
    if {![dict exists $alt result] || [dict get $alt result] ne $erwartet} {
        error "build_hw: START_AT=$START_AT verlangt result=$erwartet im vorigen Abschnitt"
    }
    set summary [dict merge $alt $summary]
}
dict set summary start_at $START_AT
if {$START_AT eq "bd"} { dict set summary ng_rtl $NG_RTL }
proc write_summary {} {
    global summary RPT_DIR
    set fh [open $RPT_DIR/summary.txt w]
    dict for {k v} $summary { puts $fh "$k=$v" }
    close $fh
}
# NG: Laufzeit je Abschnitt und Summe
proc abschnitt_ende {name} {
    global summary t_start
    dict set summary seconds_$name [expr {[clock seconds] - $t_start}]
    set s 0
    foreach k {seconds_synth seconds_place seconds_impl seconds_bit seconds_alles} {
        if {[dict exists $summary $k]} { incr s [dict get $summary $k] }
    }
    dict set summary seconds $s
}
write_summary

# NG (Stand M2): Netzlistenbefund fuer ap41_check d_ng_netz - je DSP48 die Pipelineregister, je Blockspeicher die
# Ausgangsregister, Zahl der Latches und jedes Flipflop, das den Namen eines beschreibbaren Speichers des RTL traegt
# (aufgeloester Speicher; Namensliste wie ng/tb/schlitz_synth und ng/tb/ldpc_synth, dazu die Speicher der M2-Module
# ng_rx_ctl meta_mem/mess_mem und ng_rxq_pack bufmem sowie ng_tx_coder bit_mem). Bewertet wird in ap41_check.
# C1: dazu die Speicher von ng_sw_rx: smem (Softwerte, Blockspeicher), u8mem und hmem (verteilter Speicher).
# C2 (Zusammenbau C2.11): dazu die Speicher von ng_ton_det (alle als verteilter Speicher gedacht, ng_ton_det.v:323-334):
# ybuf (steht schon in der Liste), emem, lmem, pmem und der Rauschring ring; cq_mem von ng_tx_ctl gab es schon in C1 und
# bleibt wie bisher außerhalb der Liste. Ob die Sollwerte in tb/ap41/ap41_check.py passen, prüft der Board-Bau C2.17.
proc ng_netz_bericht {datei} {
    set fh [open $datei w]
    foreach c [lsort [get_cells -hier -quiet -filter {REF_NAME =~ DSP48*}]] {
        puts $fh [format "DSP %s A %s B %s M %s P %s" $c [get_property AREG $c] [get_property BREG $c] \
                      [get_property MREG $c] [get_property PREG $c]]
    }
    foreach c [lsort [get_cells -hier -quiet -filter {REF_NAME =~ RAMB*}]] {
        puts $fh [format "RAMB %s %s DOA_REG %s DOB_REG %s" $c [get_property REF_NAME $c] [get_property DOA_REG $c] \
                      [get_property DOB_REG $c]]
    }
    puts $fh "LATCH [llength [get_cells -hier -quiet -filter {REF_NAME =~ LD*}]]"
    set oder {}
    foreach m {vrom hgp_m hp_m h_m gs_m ram obuf zbuf ybuf gsmem zpmem thmem cmem zrmem dmem gmem gammem rbuf hgbuf
               hgamem mem kmem tmem zst coltab acc ff meta_mem mess_mem bufmem bit_mem smem u8mem hmem
               emem lmem pmem ring} {
        lappend oder "NAME =~ \"*/${m}_reg*\""
    }
    foreach c [lsort [get_cells -hier -quiet -filter "PRIMITIVE_GROUP == FLOP_LATCH && ([join $oder { || }])"]] {
        puts $fh "FFMEM $c"
    }
    close $fh
}

if {$START_AT eq "bd"} {

# ------------------------------------------------------------------------------------------- Projekt und Quellen
create_project -force hnap_libresdr $OUT/vivado -part $PART
set_property target_language Verilog [current_project]
set_property default_lib work [current_project]

# RTL: alle rtl/hnap_*.v ausser hnap_rx_top.v (von hnap_rx_chain abgeloest, ap40.md §1), dazu die Board-Dateien
set rtl {}
foreach f [lsort [glob $FPGA/rtl/hnap_*.v]] {
    if {[file tail $f] ne "hnap_rx_top.v"} { lappend rtl $f }
}
lappend rtl $FPGA/board/hnap_top_bd.v $FPGA/board/hnap_board_top.v
# NG: Module des Stands M1 (Sendeweg, Registerkarte, Kern, Rand); die alten Gegenstuecke in rtl/ (hnap_top, hnap_core,
# hnap_tx_top, hnap_tx_ctl, hnap_tx_coder, hnap_axil_regs, hnap_usertab) bleiben in der Liste, werden aber nicht mehr
# instanziiert. Gleiche Liste: tb/ap41/run_ap41.py NG_MODULE.
# NG (Stand M2): dazu der NG-Empfang - ng_rx_chain (statt hnap_rx_chain, das in der Liste bleibt, aber nicht mehr
# instanziiert wird), ng_rx_ctl, ng_rxq_pack, Schlitzempfaenger ng_rx_slot mit ng_ref_est/ng_wiener/ng_eq/ng_demap_ml/
# ng_softbuf und LDPC-Decoder ng_ldpc_dec*. Das sind genau die Verilator-Abhaengigkeiten von ng_top (29 Module; ng/fpga/
# einbau_m2.md §7); ng_tx_slot.v (Pruefrahmen des Senders) wird nicht instanziiert und fehlt deshalb.
# C1 (Stufe C, Meilenstein C1, Board-Bau C1.12): dazu ng_sw_rx (Steuerwort-Empfang, Instanz u_rx/u_ngw) - jetzt
# 30 Module, wieder genau die Verilator-Abhängigkeiten von ng_top.
# C2 (Stufe C, Meilenstein C2, Zusammenbau C2.11): dazu ng_ton_det (Tonerkennung der BS, Instanz u_rx/u_ngt) - jetzt
# 31 Module, wieder genau die Verilator-Abhängigkeiten von ng_top. ENTSCHEIDUNG: ein eingefrorener Stand vor C2
# (NG_RTL zeigt nicht auf den lebenden Baum <hnap>/ng/rtl und hat kein ng_ton_det.v, z. B. ng/stand/c1a_rtl, c1b_rtl)
# bleibt baubar: dort entfallen ng_ton_det und die Pflichttafeln schlitz_ton.hex, symtab_ng3.hex (Schalter vor_c2).
# Im lebenden Baum sind alle drei Pflicht. Dieselbe Regel steht in tb/ap41/run_ap41.py.
# C3 (Stufe 3 „Abbau“, C3.19; c3_naht.md §8.3): ng_usertab entfällt (USERTAB), dazu ng_tbv (T3-Dekoder, u_rx/u_ntv) und
# ng_slotctl (Ablaufsteuerung, u_rx/u_nsc) - 32 Module, wieder genau die Verilator-Abhängigkeiten von ng_top.
# ENTSCHEIDUNG C3.19: ein eingefrorener Stand vor C3 (NG_RTL nicht der lebende Baum und ohne ng_tbv.v, z. B.
# ng/stand/c2_rtl) bleibt baubar mit der Liste und den Pflichttafeln des Stands C2 (Schalter vor_c3). Dieselbe Regel
# steht in tb/ap41/run_ap41.py.
set NG_MODULE {ng_top ng_core ng_axil_regs ng_tx_top ng_tx_ctl ng_tx_coder
               ng_ldpc_enc ng_ldpc_rom ng_mapper ng_cellmap ng_ofdm_tx ng_txlp
               ng_rx_chain ng_rx_ctl ng_rxq_pack ng_rx_slot ng_ref_est ng_wiener ng_eq ng_demap_ml ng_softbuf
               ng_ldpc_dec ng_ldpc_dec_in ng_ldpc_dec_harq ng_ldpc_dec_core ng_ldpc_dec_spur ng_ldpc_dec_vz
               ng_ldpc_dec_ram ng_sw_rx ng_ton_det ng_tbv ng_slotctl ng_ctx_ram ng_stell ng_spitze ng_vorverz}
# C4 (Zusammenbau C4.14, c4_naht.md §3.5, §5.3): dazu ng_ctx_ram (Kontextspeicher, u_rx/u_ctx) und ng_stell (Stellwerk,
# u_core/u_stell) - 34 Module; Pflichttafel schlitz_pegel.hex (PEGEL_FILE, ng_txlp). Ein eingefrorener Stand vor C4
# (NG_RTL nicht der lebende Baum und ohne ng_stell.v) bleibt baubar ohne diese drei (Schalter vor_c4). Dieselbe Regel
# steht in tb/ap41/run_ap41.py.
# C4q (Spitzenbegrenzung, 2026-12-03): dazu ng_spitze (ng_top/u_spitze) - 35 Module; Tafel spitze_kern.hex (KERN_FILE).
# Ein eingefrorener Stand vor C4q (NG_RTL nicht der lebende Baum und ohne ng_spitze.v, z. B. ng/stand/c4b_rtl) bleibt
# baubar ohne dieses Modul (Schalter vor_c4q). Dieselbe Regel steht in tb/ap41/run_ap41.py.
# C4r (Vorverzerrung, 2026-12-04): dazu ng_vorverz (ng_top/u_vorverz) - 36 Module; keine Tafeldatei (die Einheit steht im
# Anfangsinhalt). Ein eingefrorener Stand vor C4r (NG_RTL nicht der lebende Baum und ohne ng_vorverz.v, z. B.
# ng/stand/c4q_rtl) bleibt baubar ohne dieses Modul (Schalter vor_c4r). Dieselbe Regel steht in tb/ap41/run_ap41.py.
set vor_c4r [expr {$NG_RTL ne [file normalize $NG/rtl] && ![file exists $NG_RTL/ng_vorverz.v]}]
if {$vor_c4r} {
    set NG_MODULE [lsearch -all -inline -not -exact $NG_MODULE ng_vorverz]
    puts "build_hw: Stand vor C4r in $NG_RTL - ohne ng_vorverz"
}
set vor_c4q [expr {$NG_RTL ne [file normalize $NG/rtl] && ![file exists $NG_RTL/ng_spitze.v]}]
if {$vor_c4q} {
    set NG_MODULE [lsearch -all -inline -not -exact $NG_MODULE ng_spitze]
    puts "build_hw: Stand vor C4q in $NG_RTL - ohne ng_spitze"
}
set vor_c4 [expr {$NG_RTL ne [file normalize $NG/rtl] && ![file exists $NG_RTL/ng_stell.v]}]
if {$vor_c4} {
    set NG_MODULE [lsearch -all -inline -not -regexp $NG_MODULE {^ng_(ctx_ram|stell)$}]
    puts "build_hw: Stand vor C4 in $NG_RTL - ohne ng_ctx_ram, ng_stell, schlitz_pegel.hex"
}
set vor_c3 [expr {$NG_RTL ne [file normalize $NG/rtl] && ![file exists $NG_RTL/ng_tbv.v]}]
if {$vor_c3} {
    set NG_MODULE [concat [lsearch -all -inline -not -regexp $NG_MODULE {^ng_(tbv|slotctl)$}] ng_usertab]
    puts "build_hw: Stand vor C3 in $NG_RTL - mit ng_usertab, ohne ng_tbv, ng_slotctl"
}
set vor_c2 [expr {$NG_RTL ne [file normalize $NG/rtl] && ![file exists $NG_RTL/ng_ton_det.v]}]
if {$vor_c2} {
    set NG_MODULE [lsearch -all -inline -not -exact $NG_MODULE ng_ton_det]
    puts "build_hw: Stand vor C2 in $NG_RTL - ohne ng_ton_det, schlitz_ton.hex, symtab_ng3.hex"
}
foreach m $NG_MODULE {
    if {![file exists $NG_RTL/$m.v]} { error "build_hw: $NG_RTL/$m.v fehlt" }
    lappend rtl $NG_RTL/$m.v
}
add_files -norecurse -fileset sources_1 $rtl
puts "build_hw: [llength $rtl] Verilog-Dateien (davon [llength $NG_MODULE] aus $NG_RTL)"

# ROM-Inhalte (ARCH §6: $readmemh mit blossem Dateinamen; das Bauskript traegt die Dateien als Quellen ein).
# Alle aus rtl/rom/*.hex (tools/gen_roms.py); seit Stufe 4 einschliesslich der FMT_M1-Dateien des Sendeformats
# (ARCH §17 W1 erledigt). Pflichtdateien werden einzeln geprueft, damit ein fehlender Generatorlauf auffaellt.
set roms [lsort [glob $FPGA/rtl/rom/*.hex]]
# C3 Stufe 3: die Konstellationstafeln const_*.hex (hnap_mapper) sind keine Pflicht mehr; sie kommen über den Glob weiter
# mit, wie die übrigen Tafeln der entfernten alten Kette (softtab_*, chest_proj, pilot_pn, pilot_fit_w, ilv_tab), werden
# aber nicht mehr gelesen.
set pfl_alt {twiddle64_tx_s20p18.hex}
if {$vor_c3} { set pfl_alt {const_qpsk_s20p8.hex const_qam16_s20p8.hex const_qam64_s20p8.hex const_qam256_s20p8.hex
                            twiddle64_tx_s20p18.hex} }
foreach f $pfl_alt {
    if {![file exists $FPGA/rtl/rom/$f]} { error "build_hw: rtl/rom/$f fehlt (tools/gen_roms.py laufen lassen)" }
}
# NG: dazu alle ng/rtl/rom/*.hex (ng/rtl/gen/ldpc_rom.py, schlitz_rom.py; symtab_ng1.hex aus tools/gen_symtab_ng.py
# -o ../ng/rtl/rom). Pflichtdateien = Dateinamen-Vorgaben von ng_top (Stand M1 sieben, Stand M2 dazu die sieben Tafeln
# des Schlitzempfaengers); schlitz_konst.hex ist unbenutzt. Ohne Eintrag als Memory File bliebe ein ROM leer (ARCH §6).
# C1: dazu schlitz_form.hex (FORM_FILE, ng_rx_slot/ng_eq) und sw_perm.hex (SWPERM_FILE, ng_sw_rx). symtab_ng2.hex
# kommt über den Glob mit, wird aber nicht gelesen (SYMTAB_FILE bleibt symtab_ng1.hex; die Software lädt symtab_ng2
# über das Fenster SYMTAB, c1_naht.md §1 Nr. 5).
# C2 (Zusammenbau C2.11): dazu schlitz_ton.hex (TON_FILE; ng_ofdm_tx und ng_ton_det lesen sie - ohne Eintrag sendete das
# UE in Tonsymbolen nur Nullen und die BS erkennte keinen Träger) und symtab_ng3.hex (wird wie symtab_ng2.hex nicht
# gelesen, die Software lädt sie zusammen mit ton_en über das Fenster SYMTAB, c2_naht.md §1 Nr. 2; als Pflichtdatei
# geführt, damit ein fehlender Lauf von tools/gen_symtab_ng3.py auffällt und quellen.sha256 sie sicher nennt).
# C3 (Stufe 3, C3.19): Pflicht sind die Vorgaben von ng_top: symtab_ng4.hex (SYMTAB_FILE), sw_perm3.hex (SWPERM_FILE, Tafel
# T3) und schlitz_ton4.hex (TON_FILE, Tontafel 4) statt symtab_ng1/ng3.hex, sw_perm.hex, schlitz_ton.hex (vor_c3: diese).
set pfl_ng {symtab_ng4.hex schlitz_map.hex schlitz_ref.hex schlitz_pilot.hex schlitz_g33.hex
            ldpc_kanten.hex ldpc_tabelle.hex
            schlitz_vt.hex schlitz_v.hex schlitz_w64.hex schlitz_ab2.hex schlitz_ab4.hex schlitz_ab6.hex
            schlitz_ab8.hex schlitz_form.hex sw_perm3.hex schlitz_ton4.hex schlitz_pegel.hex symtab_ng5.hex}
# C4 (Zusammenbau C4b): dazu symtab_ng5.hex (Typ 14 Sondierung; die Software lädt sie über das Fenster SYMTAB, wie
# symtab_ng3.hex als Pflichtdatei geführt, damit ein fehlender Generatorlauf auffällt).
if {$vor_c4} { set pfl_ng [lsearch -all -inline -not -regexp $pfl_ng {^(schlitz_pegel|symtab_ng5)[.]hex$}] }
if {$vor_c3} { set pfl_ng {symtab_ng1.hex schlitz_map.hex schlitz_ref.hex schlitz_pilot.hex schlitz_g33.hex
                           ldpc_kanten.hex ldpc_tabelle.hex
                           schlitz_vt.hex schlitz_v.hex schlitz_w64.hex schlitz_ab2.hex schlitz_ab4.hex schlitz_ab6.hex
                           schlitz_ab8.hex schlitz_form.hex sw_perm.hex schlitz_ton.hex symtab_ng3.hex} }
foreach f $pfl_ng {
    if {$vor_c2 && [lsearch -exact {schlitz_ton.hex symtab_ng3.hex} $f] >= 0} { continue }
    if {![file exists $NG_RTL/rom/$f]} { error "build_hw: $NG_RTL/rom/$f fehlt (Generatoren laufen lassen)" }
}
set roms [concat $roms [lsort [glob $NG_RTL/rom/*.hex]]]
set names {}
foreach f $roms {
    set n [file tail $f]
    if {[lsearch -exact $names $n] >= 0} { error "build_hw: ROM-Dateiname $n doppelt" }
    lappend names $n
}
add_files -norecurse -fileset sources_1 $roms
set_property FILE_TYPE {Memory File} [get_files $roms]
set fh [open $RPT_DIR/rom_files.txt w]
foreach f $roms { puts $fh $f }
close $fh
puts "build_hw: [llength $roms] ROM-Dateien als Memory File"

add_files -norecurse -fileset constrs_1 $FPGA/board/constraints/libresdr_hnap.xdc
set_property top hnap_board_top [current_fileset]
update_compile_order -fileset sources_1

# ------------------------------------------------------------------------------------------- Block-Design
source $script_dir/create_bd.tcl
set_property top hnap_board_top [current_fileset]
update_compile_order -fileset sources_1
if {$STOP_AFTER eq "bd"} {
    dict set summary result bd_ok
    write_summary
    puts "build_hw: STOP_AFTER=bd"
    return
}

# ------------------------------------------------------------------------------------------- Synthese
puts "\n=== Synthese ==="
synth_design -top hnap_board_top -part $PART
report_utilization                                   -file $RPT_DIR/synth_utilization.rpt
# NG (Stand M2): Tiefe 12 statt 8, damit die Teile von u_rx/u_ngs (ng_rx_slot) und u_rx/u_ngd (Decoder) erscheinen
report_utilization -hierarchical -hierarchical_depth 12 -file $RPT_DIR/synth_utilization_hier.rpt
report_timing_summary -max_paths 20                  -file $RPT_DIR/synth_timing.rpt
ng_netz_bericht $RPT_DIR/ng_netz_synth.txt
set bb [get_cells -hier -quiet -filter {IS_BLACKBOX == 1}]
dict set summary blackboxes [llength $bb]
foreach c $bb { puts "build_hw: Black Box [get_property NAME $c]" }
write_summary
if {[llength $bb] > 0} { error "build_hw: [llength $bb] Black Box(en) in der Netzliste" }
if {$STOP_AFTER eq "synth"} {
    # NG: Checkpoint fuer den Abschnitt START_AT=impl
    write_checkpoint -force $OUT/post_synth.dcp
    dict set summary result synth_ok
    abschnitt_ende synth
    write_summary
    puts "build_hw: Abschnitt synth fertig in [dict get $summary seconds_synth] s"
    return
}
}
# NG: Ende des Abschnitts START_AT=bd (Projekt, Block-Design, Synthese)

if {$START_AT in {bd impl}} {
# ------------------------------------------------------------------------------------------- Implementierung
puts "\n=== Implementierung ==="
if {$START_AT eq "impl"} {
    # NG: Fortsetzung auf dem Checkpoint der Synthese (ohne Projekt)
    open_checkpoint $OUT/post_synth.dcp
}
opt_design
place_design    -directive Explore
phys_opt_design -directive AggressiveExplore
if {$STOP_AFTER eq "place"} {
    # NG (Stand M2): Abschnitt Platzierung endet mit post_place.dcp; START_AT=route setzt dort fort
    write_checkpoint -force $OUT/post_place.dcp
    dict set summary result place_ok
    abschnitt_ende place
    write_summary
    puts "build_hw: Abschnitt place fertig in [dict get $summary seconds_place] s"
    return
}
}
# NG: Ende des Abschnitts Platzierung

if {$START_AT ne "bit"} {
if {$START_AT eq "route"} {
    # NG (Stand M2): Fortsetzung auf dem platzierten Checkpoint
    puts "\n=== Implementierung (Verdrahtung) ==="
    open_checkpoint $OUT/post_place.dcp
}
route_design    -directive Explore
set p [get_timing_paths -quiet -max_paths 1 -nworst 1 -setup]
if {[llength $p] > 0 && [get_property SLACK $p] < 0} {
    puts "build_hw: WNS [get_property SLACK $p] nach route_design -> phys_opt_design nach dem Routen"
    phys_opt_design -directive AggressiveExplore
}
write_checkpoint -force $OUT/post_route.dcp

# ------------------------------------------------------------------------------------------- Berichte
report_timing_summary -max_paths 50 -report_unconstrained -file $RPT_DIR/impl_timing.rpt
report_utilization                                          -file $RPT_DIR/impl_utilization.rpt
report_utilization -hierarchical -hierarchical_depth 12     -file $RPT_DIR/impl_utilization_hier.rpt
ng_netz_bericht $RPT_DIR/ng_netz_impl.txt
report_cdc                                                  -file $RPT_DIR/cdc.rpt
report_cdc -details -all_checks_per_endpoint                -file $RPT_DIR/cdc_details.rpt
report_clock_interaction                                    -file $RPT_DIR/clock_interaction.rpt
report_clocks                                               -file $RPT_DIR/clocks.rpt
report_exceptions                                           -file $RPT_DIR/exceptions.rpt
if {[catch {report_exceptions -ignored -file $RPT_DIR/exceptions_ignored.rpt} err]} {
    puts "build_hw: report_exceptions -ignored: $err"
}
report_drc                                                  -file $RPT_DIR/drc.rpt
report_methodology                                          -file $RPT_DIR/methodology.rpt
report_io -file $RPT_DIR/io.rpt

# Treffer der benannten CDC-Ausnahmen (libresdr_hnap.xdc) und Lage des TX-FIFO-Speichers
set fh [open $RPT_DIR/cdc_constraint_hits.txt w]
foreach pat {
    u_afifo_rx/wr_gray_r_reg* u_afifo_rx/wr_gray_r1_r_reg* u_afifo_rx/rd_gray_r_reg* u_afifo_rx/rd_gray_w1_r_reg*
    u_afifo_rx/mem_reg* u_afifo_rx/rd_data_reg*
    u_afifo_tx/wr_gray_r_reg* u_afifo_tx/wr_gray_r1_r_reg* u_afifo_tx/rd_gray_r_reg* u_afifo_tx/rd_gray_w1_r_reg*
    u_afifo_rx/wr_bin_r_reg* u_afifo_rx/rd_bin_r_reg* u_afifo_tx/wr_bin_r_reg* u_afifo_tx/rd_bin_r_reg*
    l_gray_r_reg* l_cnt_r_reg* c_gray_s1_r_reg* l_snap_r_reg* stat_strobe_r_reg*
    fr_s_r_reg l_rst_sr_reg* l_ack_sr_reg* l_tog_ovf_r_reg c_tog_ovf_sr_reg* l_tog_unf_r_reg c_tog_unf_sr_reg*
    l_snap_tog_r_reg c_snap_sr_reg*
} {
    set c [get_cells -hier -quiet -filter "NAME =~ */u_top/$pat && IS_SEQUENTIAL"]
    set async [llength [get_cells -quiet $c -filter {ASYNC_REG == TRUE}]]
    puts $fh "$pat [llength $c] async_reg=$async [lsort -unique [get_property REF_NAME $c]]"
}
set txmem [get_cells -hier -quiet -filter {NAME =~ */u_top/u_afifo_tx/* && REF_NAME =~ RAMB*}]
puts $fh "u_afifo_tx/RAMB [llength $txmem] [lsort -unique [get_property REF_NAME $txmem]]"
set rxmem [get_cells -hier -quiet -filter {NAME =~ */u_top/u_afifo_rx/* && PRIMITIVE_GROUP == DMEM}]
puts $fh "u_afifo_rx/DMEM [llength $rxmem] [lsort -unique [get_property REF_NAME $rxmem]]"
close $fh

# Kennzahlen
proc slack_of {typ {clk ""}} {
    if {$clk eq ""} {
        set p [get_timing_paths -quiet -max_paths 1 -nworst 1 -$typ]
    } else {
        set p [get_timing_paths -quiet -max_paths 1 -nworst 1 -$typ -to [get_clocks -quiet $clk]]
    }
    if {[llength $p] == 0} { return "n/a" }
    return [get_property SLACK $p]
}
dict set summary wns [slack_of setup]
dict set summary whs [slack_of hold]
foreach c [get_clocks] {
    dict set summary wns_$c [slack_of setup $c]
    dict set summary whs_$c [slack_of hold $c]
}
dict set summary fail_setup [llength [get_timing_paths -quiet -max_paths 100000 -setup -slack_lesser_than 0]]
dict set summary fail_hold  [llength [get_timing_paths -quiet -max_paths 100000 -hold  -slack_lesser_than 0]]
dict set summary lut    [llength [get_cells -hier -quiet -filter {PRIMITIVE_GROUP == LUT}]]
dict set summary ff     [llength [get_cells -hier -quiet -filter {PRIMITIVE_GROUP == FLOP_LATCH}]]
dict set summary dsp    [llength [get_cells -hier -quiet -filter {REF_NAME =~ DSP48*}]]
dict set summary ramb36 [llength [get_cells -hier -quiet -filter {REF_NAME =~ RAMB36*}]]
dict set summary ramb18 [llength [get_cells -hier -quiet -filter {REF_NAME =~ RAMB18*}]]
dict set summary clocks [join [lsort [get_clocks]] ","]
foreach c [get_clocks] { dict set summary period_$c [get_property PERIOD [get_clocks $c]] }
write_summary

set wns [dict get $summary wns]
set whs [dict get $summary whs]
set befunde {}
if {$wns eq "n/a" || $wns < 0} { lappend befunde "WNS $wns" }
if {$whs eq "n/a" || $whs < 0} { lappend befunde "WHS $whs" }
if {[dict get $summary fail_setup] > 0} { lappend befunde "[dict get $summary fail_setup] Setup-Pfade verletzt" }
if {[dict get $summary fail_hold] > 0}  { lappend befunde "[dict get $summary fail_hold] Hold-Pfade verletzt" }
if {[llength $befunde] > 0} {
    dict set summary result timing_fail
    write_summary
    error "build_hw: kein Bitstrom - [join $befunde {; }]"
}
if {$STOP_AFTER eq "impl"} {
    dict set summary result impl_ok
    if {$START_AT ne "bd"} { abschnitt_ende impl }
    write_summary
    return
}
}
# NG: Ende des Abschnitts Implementierung

# ------------------------------------------------------------------------------------------- Bitstrom, .xsa, .bit.bin
puts "\n=== Bitstrom ==="
if {$START_AT eq "bit"} {
    # NG: Fortsetzung auf dem verdrahteten Checkpoint (summary.txt verlangt result=impl_ok, siehe oben)
    open_checkpoint $OUT/post_route.dcp
}
write_bitstream -force $OUT/hnap_libresdr.bit
# .xsa ohne eingebetteten Bitstrom: -include_bit verlangt im Projektmodus einen Implementierungslauf (launch_runs),
# dieser Bau ruft synth_design/place/route direkt auf ([Common 17-69], gemessen im zweiten Bau). Der Bitstrom liegt
# daneben als .bit und .bit.bin.
write_hw_platform -fixed -force -file $OUT/hnap_libresdr.xsa
set bif $OUT/hnap_libresdr.bif
set fh [open $bif w]
puts $fh "all:\n\{\n    $OUT/hnap_libresdr.bit\n\}"
close $fh
set bootgen bootgen
if {[info exists ::env(XILINX_VIVADO)] && [file exists $::env(XILINX_VIVADO)/bin/bootgen]} {
    set bootgen $::env(XILINX_VIVADO)/bin/bootgen
}
if {[catch {exec $bootgen -image $bif -arch zynq -process_bitstream bin -w on} out]} {
    puts $out
    error "build_hw: bootgen -process_bitstream bin fehlgeschlagen"
}
puts $out
dict set summary result bit_ok
# NG: Laufzeit des letzten Abschnitts (alles = Bau in einem Lauf), seconds = Summe aller Abschnitte
abschnitt_ende [dict get {bd alles impl impl route impl bit bit} $START_AT]
write_summary
puts "build_hw: fertig in [dict get $summary seconds] s"
