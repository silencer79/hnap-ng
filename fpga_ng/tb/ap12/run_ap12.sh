#!/usr/bin/env bash
# run_ap12.sh - Abnahme AP-12 (PLAN §3 "AP-12"). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  Pruefsummen der Vektoren (PLAN §1 Regel 7)
#   K1  Ebene A, Senderichtung: s2_fecout_bits (kind = dlslot/ulslot) -> "TX schreibt nach
#       tab[i]" -> s3_intlv_bits, 0 Abweichungen in dl_mix, dl_mcs0..6, ul_mix
#   K2  Ebene A, Empfangsrichtung: r2_llr -> "RX liest tab[i]" -> r3_fecin_soft (Datenslots),
#       0 Abweichungen in dl_mix, dl_mcs0..6; Zusatz: b2_bs_llr -> b3_bs_fecin_soft der Saetze
#       loop_mcs0/loop_mcs6 (BS-Empfang)
#   K3  MCS 0..6 in beiden Richtungen abgedeckt (Menge der gelaufenen (Richtung, MCS, Laenge)
#       = expect/coverage.txt)
#   K4  ungerade Blocklaengen (MCS 1, 3, 5): letztes Byte bleibt - tab[i] = i fuer die letzten
#       8 Bits (Adressmitschrift) und Ausgang = Eingang an diesen Stellen, in jedem Block mit
#       ungerader MCS beider Richtungen; Zahl der Bloecke gegen die Kopfzeilen der Vektoren
#   K5  vollstaendige Tabelle ueber beide Leseports gegen tables/intlv_perm_mcs0..6.txt
#       (2 x 16 104 Worte), Permutation je MCS, Basisadressen = rtl/rom/ilv_base.hex
#   K6  Zugriffsraster: identische Ausgaben ohne Pausen / mit Zufallsluecken (Ports getauscht)
#       / ein Zugriff je smp_stb in beiden Strobe-Rastern (128 fest, 390/391); x_tab haelt
#       ohne x_en
#   K7  Negativproben (Daten, ROM-Inhalt, RTL-Mutanten) liefern Exit-Code != 0
#   K8  Drei Werkzeugstufen (iverilog, verilator, xvlog) fuer RTL und Testbenches
# Bewertet werden nur Exit-Codes und Dateivergleiche (cmp), keine Textsuche in Ausgaben.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
V=$ref/vectors
V2H=$fpga/tools/vec2hex.py
LINT=$fpga/tools/lint.sh
PREP=$here/ap12_prep.py
COR=$here/corrupt.py
B=$here/build
E=$here/expect
ROM=$fpga/rtl/rom/ilv_tab.hex
BASE=$fpga/rtl/rom/ilv_base.hex
RTL=$fpga/rtl/hnap_ilv_rom.v
COMMON="$fpga/tb/common/hnap_tb_strobe.v $fpga/tb/common/hnap_tb_cmp.v"
TB_DATA="$here/tb_ap12.v $here/ap12_feed.v $here/ap12_tx_wrap.v $here/ap12_rx_wrap.v"
TB_TAB="$here/tb_ap12_tab.v $here/ap12_feed.v"

DL_SETS="dl_mix dl_mcs0 dl_mcs1 dl_mcs2 dl_mcs3 dl_mcs4 dl_mcs5 dl_mcs6"
LOOP_SETS="loop_mcs0 loop_mcs6"
# Strobe-Betrieb (ein Zugriff je smp_stb, bis 391 Takte je Wort) fuer die Datenpfade:
# je ein Satz mit ungerader und gerader Bytezahl; die Tabelle laeuft immer vollstaendig.
STB_SETS=${AP12_STB_SETS:-"dl_mcs1 dl_mcs2"}

case "$B" in
    */tb/ap12/build) ;;
    *) echo "run_ap12.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" "$B/mut" || exit 99
: >"$B/checks.txt"

KS="K0 K1 K2 K3 K4 K5 K6 K7 K8"
declare -A kfail kcnt
for k in $KS; do kfail[$k]=0; kcnt[$k]=0; done

record() {   # <K> <name> <ok:0|1> <messwert>
    kcnt[$1]=$((${kcnt[$1]} + 1))
    if [ "$3" -eq 1 ]; then
        echo "$1 PASS $2 $4" | tee -a "$B/checks.txt"
    else
        echo "$1 FAIL $2 $4" | tee -a "$B/checks.txt"
        kfail[$1]=$((${kfail[$1]} + 1))
    fi
}
rc_is() {    # <K> <name> <erwartet: Zahl | nz> <kommando...>
    local k=$1 name=$2 want=$3 rc ok=0
    shift 3
    "$@" >"$B/log/$name.log" 2>&1
    rc=$?
    if [ "$want" = nz ]; then [ $rc -ne 0 ] && ok=1; else [ $rc -eq "$want" ] && ok=1; fi
    record "$k" "$name" $ok "rc=$rc(soll:$want)"
    return 0
}
same() {     # <K> <name> <datei_a> <datei_b>
    local ok=0
    cmp -s "$3" "$4" && ok=1
    record "$1" "$2" $ok "cmp:$(basename "$3")=$(basename "$4")"
}
differ() {   # <K> <name> <datei_a> <datei_b>   (Negativproben: Mutation hat gewirkt)
    local ok=0
    [ -s "$3" ] && [ -s "$4" ] && ! cmp -s "$3" "$4" && ok=1
    record "$1" "$2" $ok "verschieden:$(basename "$3")/$(basename "$4")"
}
waitrc() {   # <K> <name> <erwartet> <pid>     Ergebnis eines Hintergrundlaufs
    local rc ok=0
    wait "$4"; rc=$?
    if [ "$3" = nz ]; then [ $rc -ne 0 ] && ok=1; else [ $rc -eq "$3" ] && ok=1; fi
    record "$1" "$2" $ok "rc=$rc(soll:$3)"
}

# ---------------------------------------------------------------- K0 Pruefsummen
rc_is K0 sha256 0 sh -c "cd '$V' && sha256sum -c --quiet SHA256SUMS"

# ---------------------------------------------------------------- K8 Lint
rc_is K8 lint_rtl 0 "$LINT" "$RTL"
rc_is K8 lint_tb_daten 0 "$LINT" --tb -t tb_ap12 $TB_DATA "$RTL" $COMMON
rc_is K8 lint_tb_tabelle 0 "$LINT" --tb -t tb_ap12_tab $TB_TAB "$RTL" $COMMON

# ---------------------------------------------------------------- Kompilate
rc_is K1 iverilog_tb_daten 0 iverilog -g2001 -Wall "-DAP12_ROM=\"$ROM\"" -o "$B/tb_ap12.vvp" \
    $TB_DATA "$RTL" $COMMON
rc_is K5 iverilog_tb_tabelle 0 iverilog -g2001 -Wall "-DAP12_ROM=\"$ROM\"" -o "$B/tb_ap12_tab.vvp" \
    $TB_TAB "$RTL" $COMMON

# ---------------------------------------------------------------- Stimulus und Sollwerte
# Tabellen der C-Referenz (auf- und absteigend)
rc_is K5 prep_tabellen 0 python3 "$PREP" tab "$V/tables" "$B/tab_up.txt" "$B/tab_dn.txt"
rc_is K5 vec2hex_tab_auf 0 python3 "$V2H" -f u12 "$B/tab_up.txt" "$B/tab_up"
rc_is K5 vec2hex_tab_ab 0 python3 "$V2H" -f u12 "$B/tab_dn.txt" "$B/tab_dn"
# Senderichtung
for s in $DL_SETS ul_mix; do
    rc_is K1 ${s}_vec2hex_s2 0 python3 "$V2H" -f u4 "$V/$s/s2_fecout_bits.txt" "$B/$s.s2"
    rc_is K1 ${s}_vec2hex_s3 0 python3 "$V2H" -f u4 "$V/$s/s3_intlv_bits.txt" "$B/$s.s3"
done
# ul_rach: kein Datenslot, also kein Interleaver (D09 §8.3) - belegt, nicht simuliert
n=$(grep -c '' "$V/ul_rach/s3_intlv_bits.txt")
ok=0; [ "$n" -eq 0 ] && ok=1
record K1 ul_rach_ohne_datenslot $ok "zeilen_in_s3_intlv_bits=$n"
# Empfangsrichtung
for s in $DL_SETS; do
    rc_is K2 ${s}_vec2hex_r2 0 python3 "$V2H" -f u8 "$V/$s/r2_llr.txt" "$B/$s.r2"
    rc_is K2 ${s}_prep_r3 0 python3 "$PREP" rx "$V/$s/r2_llr.txt" "$V/$s/r3_fecin_soft.txt" \
        "$B/$s.r3d.txt" "$B/$s.mcs.hex" "$V/$s/s3_intlv_bits.txt"
    rc_is K2 ${s}_vec2hex_r3 0 python3 "$V2H" -f u8 "$B/$s.r3d.txt" "$B/$s.r3d"
done
for s in $LOOP_SETS; do
    rc_is K2 ${s}_vec2hex_b2 0 python3 "$V2H" -f u8 "$V/$s/b2_bs_llr.txt" "$B/$s.r2"
    rc_is K2 ${s}_prep_b3 0 python3 "$PREP" rx "$V/$s/b2_bs_llr.txt" "$V/$s/b3_bs_fecin_soft.txt" \
        "$B/$s.r3d.txt" "$B/$s.mcs.hex"
    rc_is K2 ${s}_vec2hex_b3 0 python3 "$V2H" -f u8 "$B/$s.r3d.txt" "$B/$s.r3d"
done

# sim <vvp> <name> <tx-satz> <rx-satz> <gap> <swap> [plusargs]   (Dateien duerfen ueberschrieben
# werden: spaetere Plusargs gleichen Namens gewinnen nicht - deshalb Praefixe ueber Variablen)
sim() {
    local vvpf=$1 name=$2 ts=$3 rs=$4 gap=$5 swap=$6
    shift 6
    vvp -n "$vvpf" \
        "+tx_hex=${TXH:-$B/$ts.s2.hex}" "+tx_idx=$B/$ts.s2.idx" \
        "+txc_exp=${TXE:-$B/$ts.s3.hex}" "+txe_idx=$B/$ts.s3.idx" "+txc_rpt=$B/$name.txc.rpt" \
        "+rx_hex=${RXH:-$B/$rs.r2.hex}" "+rx_idx=$B/$rs.r2.idx" "+rx_mcs=$B/$rs.mcs.hex" \
        "+rxc_exp=${RXE:-$B/$rs.r3d.hex}" "+rxe_idx=$B/$rs.r3d.idx" "+rxc_rpt=$B/$name.rxc.rpt" \
        "+len_rpt=$B/$name.len" "+txo_file=$B/$name.txo" "+rxo_file=$B/$name.rxo" \
        "+tb_rpt=$B/$name.tb.rpt" "+gap_mode=$gap" "+swap=$swap" "$@"
}
# simtab <vvp> <name> <gap> [plusargs]
simtab() {
    local vvpf=$1 name=$2 gap=$3
    shift 3
    vvp -n "$vvpf" "+a_hex=$B/tab_up.hex" "+a_idx=$B/tab_up.idx" "+ac_exp=$B/tab_up.hex" \
        "+ac_rpt=$B/$name.ac.rpt" "+b_hex=$B/tab_dn.hex" "+b_idx=$B/tab_dn.idx" \
        "+bc_exp=$B/tab_dn.hex" "+bc_rpt=$B/$name.bc.rpt" "+base_file=$BASE" \
        "+tb_rpt=$B/$name.tb.rpt" "+gap_mode=$gap" "$@"
}

# ---------------------------------------------------------------- lange Laeufe im Hintergrund
declare -A bgpid
for m in 0 1; do
    simtab "$B/tb_ap12_tab.vvp" tab.st$m 2 "+hnap_strobe_mode=$m" >"$B/log/tab_sim_strobe$m.log" 2>&1 &
    bgpid[tab$m]=$!
    for s in $STB_SETS; do
        sim "$B/tb_ap12.vvp" $s.st$m $s $s 2 0 "+hnap_strobe_mode=$m" >"$B/log/${s}_sim_strobe$m.log" 2>&1 &
        bgpid[$s$m]=$!
    done
done

# ---------------------------------------------------------------- K5 Tabelle
echo "PASS 16104 16104 0 -1" >"$B/tab.want"
for g in 0 1; do
    rc_is K5 tab_sim_gap$g 0 simtab "$B/tb_ap12_tab.vvp" tab.g$g $g
    same K5 tab_gap${g}_port_a_0_abweichungen_16104 "$B/tab.g$g.ac.rpt" "$B/tab.want"
    same K5 tab_gap${g}_port_b_0_abweichungen_16104 "$B/tab.g$g.bc.rpt" "$B/tab.want"
done
n_tab=$(cat "$V"/tables/intlv_perm_mcs[0-6].txt | grep -vc '^#')
ok=0; [ "$n_tab" -eq 16104 ] && ok=1
record K5 tabellen_worte_c_referenz $ok "zeilen=$n_tab(soll:16104)"
read -r _ _ t_na t_nb t_ma t_mb t_oa t_ob t_ha t_hb t_bc t_sum t_err t_cyc <"$B/tab.g0.tb.rpt"
ok=0; [ "${t_bc:-x}" = 7 ] && [ "${t_sum:-x}" = 16104 ] && [ "${t_err:-x}" = 0 ] && ok=1
record K5 basisadressen_und_permutation $ok "basis_geprueft=${t_bc:-?}/7,summe=${t_sum:-?},fehler=${t_err:-?},takte=${t_cyc:-?}"
ok=0; [ "${t_oa:-x}" = 24 ] && [ "${t_ob:-x}" = 24 ] && ok=1
record K4 tabelle_letztes_byte_mcs135 $ok "port_a=${t_oa:-?}/24,port_b=${t_ob:-?}/24"
read -r _ _ _ _ _ _ _ _ t_ha t_hb _ _ _ _ <"$B/tab.g1.tb.rpt"
ok=0; [ "${t_ha:-0}" -gt 1000 ] && [ "${t_hb:-0}" -gt 1000 ] && ok=1
record K6 tab_gap1_halten_ohne_en $ok "geprueft_port_a=${t_ha:-?},port_b=${t_hb:-?}"

# ---------------------------------------------------------------- K1/K2/K4/K6 Datenlaeufe
# Paarung Sende-/Empfangssatz: dl_* mit sich selbst; ul_mix (kein Empfangsvektor) laeuft
# zusammen mit dem BS-Empfang der loop-Saetze.
PAIRS="dl_mix:dl_mix dl_mcs0:dl_mcs0 dl_mcs1:dl_mcs1 dl_mcs2:dl_mcs2 dl_mcs3:dl_mcs3 dl_mcs4:dl_mcs4 dl_mcs5:dl_mcs5 dl_mcs6:dl_mcs6 ul_mix:loop_mcs0 ul_mix:loop_mcs6"
: >"$B/all.len"
tot_tx=0; tot_rx=0; tot_txb=0; tot_rxb=0; tot_odd_tx=0; tot_odd_rx=0
for p in $PAIRS; do
    ts=${p%%:*}; rs=${p##*:}; nm=$ts
    [ "$ts" != "$rs" ] && nm=$ts+$rs
    kr=K2
    case "$rs" in loop_*) llr=$V/$rs/b2_bs_llr.txt ;; *) llr=$V/$rs/r2_llr.txt ;; esac
    # Sollzahlen unabhaengig von Testbench und vec2hex.py aus den Vektordateien
    n_tx=$(grep -vc '^#' "$V/$ts/s3_intlv_bits.txt"); b_tx=$(grep -c '^#' "$V/$ts/s3_intlv_bits.txt")
    n_rx=$(grep -vc '^#' "$llr");                    b_rx=$(grep -c '^#' "$llr")
    o_tx=$(grep '^#' "$V/$ts/s3_intlv_bits.txt" | grep -c -E ' mcs=(1|3|5) ')
    o_rx=$(grep '^#' "$llr" | grep -c -E ' len=(1000|2008|3016)$')
    echo "PASS $n_tx $n_tx 0 -1" >"$B/$nm.tx.want"
    echo "PASS $n_rx $n_rx 0 -1" >"$B/$nm.rx.want"
    rc_is K1 ${nm}_sim_gap0 0 sim "$B/tb_ap12.vvp" $nm.g0 $ts $rs 0 0
    same K1 ${nm}_tx_0_abweichungen_${n_tx}_bits "$B/$nm.g0.txc.rpt" "$B/$nm.tx.want"
    same $kr ${nm}_rx_0_abweichungen_${n_rx}_softbits "$B/$nm.g0.rxc.rpt" "$B/$nm.rx.want"
    read -r _ _ _ r_txb r_txn r_txo r_txa r_txd r_txe r_rxb r_rxn r_rxo r_rxa r_rxd r_rxe r_col r_dup r_err r_cyc <"$B/$nm.g0.tb.rpt"
    ok=0; [ "${r_txb:-x}" = "$b_tx" ] && [ "${r_txn:-x}" = "$n_tx" ] && [ "${r_col:-x}" = 0 ] && [ "${r_err:-x}" = 0 ] && ok=1
    record K1 ${nm}_tx_zaehler $ok "bloecke=${r_txb:-?}/$b_tx,bits=${r_txn:-?}/$n_tx,doppelt_geschrieben=${r_col:-?},takte=${r_cyc:-?}"
    ok=0; [ "${r_rxb:-x}" = "$b_rx" ] && [ "${r_rxn:-x}" = "$n_rx" ] && [ "${r_dup:-x}" = 0 ] && [ "${r_err:-x}" = 0 ] && ok=1
    record $kr ${nm}_rx_zaehler $ok "bloecke=${r_rxb:-?}/$b_rx,softbits=${r_rxn:-?}/$n_rx,doppelt_gelesen=${r_dup:-?}"
    # K4: ungerade Bloecke - Zahl aus den Kopfzeilen, je Block 8 Adress- und 8 Datenpruefungen
    ok=0; [ "${r_txo:-x}" = "$o_tx" ] && [ "${r_txa:-x}" = $((8 * o_tx)) ] && [ "${r_txd:-x}" = $((8 * o_tx)) ] && [ "${r_err:-x}" = 0 ] && ok=1
    record K4 ${nm}_tx_letztes_byte $ok "ungerade_bloecke=${r_txo:-?}/$o_tx,tab[i]=i:${r_txa:-?}/$((8 * o_tx)),aus=ein:${r_txd:-?}/$((8 * o_tx)),gerade_bloecke_mit_festem_letzten_byte=${r_txe:-?}"
    ok=0; [ "${r_rxo:-x}" = "$o_rx" ] && [ "${r_rxa:-x}" = $((8 * o_rx)) ] && [ "${r_rxd:-x}" = $((8 * o_rx)) ] && [ "${r_err:-x}" = 0 ] && ok=1
    record K4 ${nm}_rx_letztes_byte $ok "ungerade_bloecke=${r_rxo:-?}/$o_rx,tab[i]=i:${r_rxa:-?}/$((8 * o_rx)),aus=ein:${r_rxd:-?}/$((8 * o_rx)),gerade_bloecke_mit_festem_letzten_byte=${r_rxe:-?}"
    # K6: Zufallsluecken, Ports getauscht
    rc_is K6 ${nm}_sim_gap1_ports_getauscht 0 sim "$B/tb_ap12.vvp" $nm.g1 $ts $rs 1 1
    same K6 ${nm}_gap1_tx_0_abweichungen "$B/$nm.g1.txc.rpt" "$B/$nm.tx.want"
    same K6 ${nm}_gap1_rx_0_abweichungen "$B/$nm.g1.rxc.rpt" "$B/$nm.rx.want"
    same K6 ${nm}_gap1_tx_ausgabe_identisch "$B/$nm.g0.txo" "$B/$nm.g1.txo"
    same K6 ${nm}_gap1_rx_ausgabe_identisch "$B/$nm.g0.rxo" "$B/$nm.g1.rxo"
    cat "$B/$nm.g0.len" >>"$B/all.len"
    tot_tx=$((tot_tx + n_tx)); tot_rx=$((tot_rx + n_rx)); tot_txb=$((tot_txb + b_tx)); tot_rxb=$((tot_rxb + b_rx))
    tot_odd_tx=$((tot_odd_tx + o_tx)); tot_odd_rx=$((tot_odd_rx + o_rx))
done
record K1 summe 1 "laeufe=10(ul_mix_zweimal),bloecke=$tot_txb,bits=$tot_tx"
record K2 summe 1 "laeufe=10,bloecke=$tot_rxb,softbits=$tot_rx"
ok=0; [ "$tot_odd_tx" -gt 0 ] && [ "$tot_odd_rx" -gt 0 ] && ok=1
record K4 summe $ok "ungerade_bloecke_tx=$tot_odd_tx,ungerade_bloecke_rx=$tot_odd_rx"

# ---------------------------------------------------------------- K3 Abdeckung MCS 0..6
LC_ALL=C sort -u "$B/all.len" >"$B/all.len.uniq"
same K3 abdeckung_richtung_mcs_laenge "$B/all.len.uniq" "$E/coverage.txt"
n_blk=$(wc -l <"$B/all.len")
ok=0; [ "$n_blk" -eq $((tot_txb + tot_rxb)) ] && ok=1
record K3 bloecke_gesamt $ok "bloecke=$n_blk/$((tot_txb + tot_rxb))"
for m in 0 1 2 3 4 5 6; do
    nt=$(grep -c "^T $m " "$B/all.len"); nr=$(grep -c "^R $m " "$B/all.len")
    ok=0; [ "$nt" -gt 0 ] && [ "$nr" -gt 0 ] && ok=1
    record K3 mcs$m $ok "tx_bloecke=$nt,rx_bloecke=$nr"
done

# ---------------------------------------------------------------- K6 Strobe-Raster (Hintergrund)
for m in 0 1; do
    waitrc K6 tab_sim_strobe$m 0 ${bgpid[tab$m]}
    same K6 tab_strobe${m}_port_a_0_abweichungen "$B/tab.st$m.ac.rpt" "$B/tab.want"
    same K6 tab_strobe${m}_port_b_0_abweichungen "$B/tab.st$m.bc.rpt" "$B/tab.want"
    read -r _ s_mode _ _ _ _ _ _ s_ha s_hb _ _ s_err s_cyc <"$B/tab.st$m.tb.rpt"
    ok=0; [ "${s_mode:-x}" = "$m" ] && [ "${s_err:-x}" = 0 ] && ok=1
    record K6 tab_strobe${m}_messwert $ok "modus=${s_mode:-?},halten_geprueft=${s_ha:-?}/${s_hb:-?},takte=${s_cyc:-?}"
    for s in $STB_SETS; do
        waitrc K6 ${s}_sim_strobe$m 0 ${bgpid[$s$m]}
        same K6 ${s}_strobe${m}_tx_0_abweichungen "$B/$s.st$m.txc.rpt" "$B/$s.tx.want"
        same K6 ${s}_strobe${m}_rx_0_abweichungen "$B/$s.st$m.rxc.rpt" "$B/$s.rx.want"
        same K6 ${s}_strobe${m}_tx_ausgabe_identisch "$B/$s.g0.txo" "$B/$s.st$m.txo"
        same K6 ${s}_strobe${m}_rx_ausgabe_identisch "$B/$s.g0.rxo" "$B/$s.st$m.rxo"
        read -r _ _ s_mode _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ s_cyc <"$B/$s.st$m.tb.rpt"
        ok=0; [ "${s_mode:-x}" = "$m" ] && ok=1
        record K6 ${s}_strobe${m}_messwert $ok "modus=${s_mode:-?},takte=${s_cyc:-?}"
    done
done

# ---------------------------------------------------------------- K7 Negativproben
s=dl_mcs1
n_tx=$(grep -vc '^#' "$V/$s/s3_intlv_bits.txt"); n_rx=$(grep -vc '^#' "$V/$s/r2_llr.txt")
# N1: ein Stimulusbit der Senderichtung gekippt
rc_is K7 n1_corrupt 0 python3 "$COR" flip "$B/$s.s2.hex" "$B/neg1.s2.hex" 100
TXH=$B/neg1.s2.hex rc_is K7 n1_tx_stimulusbit_gekippt nz sim "$B/tb_ap12.vvp" neg1 $s $s 0 0
# N2: ein Sollbit der Senderichtung gekippt (letztes Bit des ersten Blocks) - genau ein Fehler dort
rc_is K7 n2_corrupt 0 python3 "$COR" flip "$B/$s.s3.hex" "$B/neg2.s3.hex" 999
TXE=$B/neg2.s3.hex rc_is K7 n2_tx_sollbit_gekippt nz sim "$B/tb_ap12.vvp" neg2 $s $s 0 0
echo "FAIL $n_tx $n_tx 1 999" >"$B/neg2.want"
same K7 n2_genau_ein_fehler_bei_999 "$B/neg2.txc.rpt" "$B/neg2.want"
# N3: ein Softbit des Empfangsstimulus veraendert
rc_is K7 n3_corrupt 0 python3 "$COR" flip "$B/$s.r2.hex" "$B/neg3.r2.hex" 2500
RXH=$B/neg3.r2.hex rc_is K7 n3_rx_stimulus_veraendert nz sim "$B/tb_ap12.vvp" neg3 $s $s 0 0
# N4: ein Sollwert der Empfangsrichtung veraendert - genau ein Fehler dort
rc_is K7 n4_corrupt 0 python3 "$COR" flip "$B/$s.r3d.hex" "$B/neg4.r3d.hex" 3999
RXE=$B/neg4.r3d.hex rc_is K7 n4_rx_sollwert_veraendert nz sim "$B/tb_ap12.vvp" neg4 $s $s 0 0
echo "FAIL $n_rx $n_rx 1 3999" >"$B/neg4.want"
same K7 n4_genau_ein_fehler_bei_3999 "$B/neg4.rxc.rpt" "$B/neg4.want"
# N5/N6: falsche MCS (Tabelle der MCS 3 bzw. 0 fuer Bloecke der MCS 1)
rc_is K7 n5_tx_falsche_mcs nz sim "$B/tb_ap12.vvp" neg5 $s $s 0 0 +tx_force_mcs=3
rc_is K7 n6_rx_falsche_mcs nz sim "$B/tb_ap12.vvp" neg6 $s $s 0 0 +rx_force_mcs=0
# N7: Sollwertdatei der Senderichtung um ein Wort gekuerzt
head -n -1 "$B/$s.s3.hex" >"$B/neg7.s3.hex"
TXE=$B/neg7.s3.hex rc_is K7 n7_tx_sollwerte_gekuerzt nz sim "$B/tb_ap12.vvp" neg7 $s $s 0 0
# N8: Auswahl der Empfangs-Sollwerte gegen den falschen Sendesatz (MCS passt nicht)
rc_is K7 n8_prep_falscher_sendesatz nz python3 "$PREP" rx "$V/$s/r2_llr.txt" "$V/$s/r3_fecin_soft.txt" \
    "$B/neg8.r3d.txt" "$B/neg8.mcs.hex" "$V/dl_mcs3/s3_intlv_bits.txt"
# N9: umgekehrte Tabellenrichtung (ARCH §1.3 Nr. 1): die Senderichtung durch die Empfangshuelle
#     ("liest tab[i]") schicken - out[i] = in[tab[i]] darf s3 NICHT ergeben. Dazu s2/s3 als
#     8-bit-Worte, MCS-Liste aus den Kopfzeilen (nur Datenslots).
awk '/^#/ { keep = ($0 !~ /kind=(dlctrl|syncinfo)/) } keep' "$V/$s/s2_fecout_bits.txt" >"$B/neg9.s2d.txt"
n_sel=$(grep -c '^#' "$B/neg9.s2d.txt")
rc_is K7 n9_vec2hex_s2 0 python3 "$V2H" -f u8 "$B/neg9.s2d.txt" "$B/neg9.s2d"
rc_is K7 n9_vec2hex_s3 0 python3 "$V2H" -f u8 "$V/$s/s3_intlv_bits.txt" "$B/neg9.s3"
{ echo "// MCS 1 je Datenslot von $s"; for _ in $(seq "$n_sel"); do echo 1; done; } >"$B/neg9.mcs.hex"
rc_is K7 n9_falsche_richtung nz vvp -n "$B/tb_ap12.vvp" \
    "+tx_hex=$B/$s.s2.hex" "+tx_idx=$B/$s.s2.idx" "+txc_exp=$B/$s.s3.hex" "+txe_idx=$B/$s.s3.idx" \
    "+rx_hex=$B/neg9.s2d.hex" "+rx_idx=$B/neg9.s2d.idx" "+rx_mcs=$B/neg9.mcs.hex" \
    "+rxc_exp=$B/neg9.s3.hex" "+rxe_idx=$B/neg9.s3.idx" "+rxc_rpt=$B/neg9.rxc.rpt" \
    "+len_rpt=$B/neg9.len" "+txo_file=$B/neg9.txo" "+rxo_file=$B/neg9.rxo" "+tb_rpt=$B/neg9.tb.rpt"
# der Fehlschlag muss vom Datenvergleich kommen (Bericht FAIL mit vollstaendiger Wortzahl)
read -r n9_res n9_exp n9_cmp n9_err _ <"$B/neg9.rxc.rpt"
ok=0; [ "${n9_res:-x}" = FAIL ] && [ "${n9_exp:-x}" = "$n_tx" ] && [ "${n9_cmp:-x}" = "$n_tx" ] && [ "${n9_err:-0}" -gt 0 ] && ok=1
record K7 n9_abweichungen_bei_falscher_richtung $ok "bits=${n9_cmp:-?}/$n_tx,abweichungen=${n9_err:-?}"

# ROM-Inhalt veraendert (Kopie in build/, rtl/rom bleibt unberuehrt)
romneg() {   # <name> <corrupt-argumente...>: Kopie bauen, beide Testbenches damit uebersetzen
    local name=$1
    shift
    rc_is K7 ${name}_corrupt 0 python3 "$COR" "$1" "$ROM" "$B/$name.rom.hex" "${@:2}"
    rc_is K7 ${name}_iverilog_tab 0 iverilog -g2001 -Wall "-DAP12_ROM=\"$B/$name.rom.hex\"" \
        -o "$B/$name.tab.vvp" $TB_TAB "$RTL" $COMMON
    rc_is K7 ${name}_tabelle_erkennt nz simtab "$B/$name.tab.vvp" $name.tab 0
}
# R1: letzter Eintrag MCS 1 (Adresse 1008 + 999): 999 -> 998
romneg r1_rom_bit flip 2007
rc_is K7 r1_rom_bit_iverilog_daten 0 iverilog -g2001 -Wall "-DAP12_ROM=\"$B/r1_rom_bit.rom.hex\"" \
    -o "$B/r1.data.vvp" $TB_DATA "$RTL" $COMMON
rc_is K7 r1_rom_bit_daten_erkennt nz sim "$B/r1.data.vvp" r1.data dl_mcs1 dl_mcs1 0 0
# R2: zwei Eintraege der MCS 5 vertauscht (bleibt eine Permutation)
romneg r2_rom_tausch swap 9066 9067
# R3: die letzten zwei Eintraege der MCS 3 vertauscht (letztes Byte bleibt nicht)
romneg r3_rom_letztes_byte swap 6030 6031

# RTL-Mutanten (Kopie in build/mut/<n>/hnap_ilv_rom.v)
mutant() {   # <name> <gap> <sed-ausdruck>
    local name=$1 gap=$2 d=$B/mut/$1
    mkdir -p "$d"
    sed -e "$3" "$RTL" >"$d/hnap_ilv_rom.v"
    differ K7 ${name}_mutation_wirkt "$RTL" "$d/hnap_ilv_rom.v"
    rc_is K7 ${name}_iverilog 0 iverilog -g2001 -Wall "-DAP12_ROM=\"$ROM\"" -o "$d/tab.vvp" \
        $TB_TAB "$d/hnap_ilv_rom.v" $COMMON
    rc_is K7 ${name}_tabelle_erkennt nz simtab "$d/tab.vvp" mut_$name $gap
}
mutant m1_port_b_mit_mcs_a   0 's/base(b_mcs)/base(a_mcs)/'
mutant m2_port_a_ohne_en     1 's/if (a_en)/if (1'"'"'b1)/'
mutant m3_basis_mcs3         0 's/14'"'"'d4024/14'"'"'d4032/'
mutant m4_port_b_adresse_a   0 's/b_tab <= tab_mem\[b_addr\]/b_tab <= tab_mem[a_addr]/'
mutant m5_port_b_ohne_en     1 's/if (b_en)/if (1'"'"'b1)/'
mutant m6_basis_mcs6         0 's/14'"'"'d12072/14'"'"'d12064/'

# ---------------------------------------------------------------- Zusammenfassung
total_fail=0
: >"$B/criteria.txt"
for k in $KS; do
    if [ "${kfail[$k]}" -eq 0 ] && [ "${kcnt[$k]}" -gt 0 ]; then
        echo "$k PASS pruefungen=${kcnt[$k]} fehlgeschlagen=0" | tee -a "$B/criteria.txt"
    else
        echo "$k FAIL pruefungen=${kcnt[$k]} fehlgeschlagen=${kfail[$k]}" | tee -a "$B/criteria.txt"
        total_fail=$((total_fail + 1))
    fi
done
if [ $total_fail -eq 0 ]; then
    echo "HNAP_TB_RESULT ap12 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap12 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
