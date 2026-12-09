#!/usr/bin/env bash
# run_ap13.sh - Abnahme AP-13 (PLAN §3 "AP-13"). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  Pruefsummen der Vektoren (PLAN §1 Regel 7)
#   K1  Ebene A: Belegung je (Richtung, sf, sym, Bin) identisch zu s5_map_freq/s6_ifft_in
#       fuer dl_mix, ul_mix, ul_rach - 0 Abweichungen, ueber den Sende- und den
#       Empfangsport von hnap_symtab (role_ue passend), ul_mix mit dem Altzellen-Modell
#       der Testbench (D09 §10 Nr. 13)
#   K2  Ebene A: Zellenfolge und Platzzahl je Slot gegen cell_order_{dl,ul}_slot0.txt
#       (DL-Slot 512, UL-Slot 504 Plaetze), data_bin_order.txt, pilot_bin_order.txt,
#       S0_freq/S1_freq
#   K3  Schreiben/Ruecklesen der Tabelle: Fensterbus direkt und ueber hnap_axil_regs (AXI)
#   K4  Strobe-Vertrag (PLAN §1 Regel 5): Ausgaben bei 128 fest und 390/391 identisch,
#       Symbol vor dem naechsten smp_stb fertig (Budget 128 Takte)
#   K5  Drei Werkzeugstufen (iverilog, verilator, xvlog) fuer RTL und Testbenches
#   K6  Negativproben liefern Exit-Code != 0
#   K7  Abgrenzung Altzellen: ohne das Modell genau die Abweichungen, die es erklaert
#   M   Mutationstest (mut_ap13.py): jede Mutation des RTL wird erkannt
#   Z   Zusatz (nicht im PLAN verlangt): dl_mcs0...6 wie K1; vollstaendige Soll-Tabelle
#       von hnap_cellmap
# Bewertet werden nur Exit-Codes und Dateivergleiche (cmp), keine Textsuche in Ausgaben.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
rtl=$fpga/rtl
com=$fpga/tb/common
LINT=$fpga/tools/lint.sh
PREP=$here/ap13_prep.py
COR=$here/corrupt.py
B=$here/build

case "$B" in
    */tb/ap13/build) ;;
    *) echo "run_ap13.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" || exit 99
: >"$B/checks.txt"

KS="K0 K1 K2 K3 K4 K5 K6 K7 M Z"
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
meta() {     # <datei> <schluessel>
    sed -n "s/^$2=//p" "$1"
}
# Die ROM-Vorgaben (symtab_v1.hex, s0_sign.hex, s1_sign.hex) werden ueber die
# Standardparameter der Module relativ zum Arbeitsverzeichnis gelesen: vvp laeuft in rtl/rom.
vsim() {
    (cd "$rtl/rom" && vvp -n "$@")
}

# ---------------------------------------------------------------- K0 Pruefsummen
rc_is K0 sha256 0 sh -c "cd '$ref/vectors' && sha256sum -c --quiet SHA256SUMS"

# ---------------------------------------------------------------- K5 Lint
AXR="$rtl/hnap_axil_regs.v $rtl/hnap_irq.v $rtl/hnap_txmem.v $rtl/hnap_usertab.v"
rc_is K5 lint_rtl_symtab 0 "$LINT" "$rtl/hnap_symtab.v"
rc_is K5 lint_rtl_cellmap 0 "$LINT" "$rtl/hnap_cellmap.v"
rc_is K5 lint_tb_ap13 0 "$LINT" --tb -t tb_ap13 "$here/tb_ap13.v" "$rtl/hnap_symtab.v" \
    "$rtl/hnap_cellmap.v" "$com/hnap_tb_strobe.v" "$com/hnap_tb_cmp.v"
rc_is K5 lint_tb_grid 0 "$LINT" --tb -t tb_ap13_grid "$here/tb_ap13_grid.v" "$rtl/hnap_symtab.v" \
    "$rtl/hnap_cellmap.v" "$com/hnap_tb_cmp.v"
rc_is K5 lint_tb_rw 0 "$LINT" --tb -t tb_ap13_rw "$here/tb_ap13_rw.v" "$rtl/hnap_symtab.v" "$com/hnap_tb_cmp.v"
rc_is K5 lint_tb_axi 0 "$LINT" --tb -t tb_ap13_axi "$here/tb_ap13_axi.v" "$rtl/hnap_symtab.v" $AXR \
    "$com/axil_bfm.v" "$com/hnap_tb_cmp.v"

# ---------------------------------------------------------------- Kompilate
rc_is K1 iverilog_occ 0 iverilog -g2001 -Wall -o "$B/occ.vvp" "$here/tb_ap13.v" "$rtl/hnap_symtab.v" \
    "$rtl/hnap_cellmap.v" "$com/hnap_tb_strobe.v" "$com/hnap_tb_cmp.v"
rc_is K2 iverilog_grid 0 iverilog -g2001 -Wall -o "$B/grid.vvp" "$here/tb_ap13_grid.v" "$rtl/hnap_symtab.v" \
    "$rtl/hnap_cellmap.v" "$com/hnap_tb_cmp.v"
rc_is K3 iverilog_rw 0 iverilog -g2001 -Wall -o "$B/rw.vvp" "$here/tb_ap13_rw.v" "$rtl/hnap_symtab.v" \
    "$com/hnap_tb_cmp.v"
rc_is K3 iverilog_axi 0 iverilog -g2001 -Wall -o "$B/axi.vvp" "$here/tb_ap13_axi.v" "$rtl/hnap_symtab.v" \
    $AXR "$com/axil_bfm.v" "$com/hnap_tb_cmp.v"

# occ <name> <satz> <ul> <port> <stale> <strobe> [occ-soll]
occ() {
    local name=$1 s=$2 ul=$3 port=$4 stale=$5 stb=$6 exp=${7:-$B/$2.occ.hex}
    vsim "$B/occ.vvp" "+act=$B/$s.act.hex" "+nsf=$(meta "$B/$s.meta" NSF)" "+ul=$ul" "+port=$port" \
        "+stale=$stale" "+hnap_strobe_mode=$stb" "+occ_exp=$exp" "+occ_rpt=$B/$name.cmp.rpt" \
        "+out_file=$B/$name.out" "+tb_rpt=$B/$name.tb.rpt"
}

# ---------------------------------------------------------------- K1/K4/Z Belegung
# occ_set <K> <satz> <ul> <stale>
occ_set() {
    local k=$1 s=$2 ul=$3 stale=$4 nw nz5 nz6 p m n_sym r_sym r_max r_stale r_place ok
    rc_is $k ${s}_prep 0 python3 "$PREP" occ "$ref/vectors/$s" "$B/$s"
    nw=$(meta "$B/$s.meta" NWORDS); nz5=$(meta "$B/$s.meta" NNZ5); nz6=$(meta "$B/$s.meta" NNZ6)
    # Sollzahl unabhaengig von ap13_prep.py: Datenzeilen von s5 (64 je Symbol)
    n_lines=$(grep -vc '^#' "$ref/vectors/$s/s5_map_freq.txt")
    ok=0; [ "${nw:-x}" = "$n_lines" ] && ok=1
    record $k ${s}_wortzahl $ok "bins=${nw:-?}/$n_lines,s5_belegt=${nz5:-?},s6_belegt=${nz6:-?},kanaele=$(meta "$B/$s.meta" NCHAN),s4_hinter_ende=$(meta "$B/$s.meta" NSKIP)"
    echo "PASS $n_lines $n_lines 0 -1" >"$B/$s.cmp.want"
    n_sym=$((n_lines / 64))
    for p in 0 1; do
        for m in 0 1; do
            kk=$k; [ $m -eq 1 ] && [ $k = K1 ] && kk=K4
            rc_is $kk ${s}_port${p}_strobe${m}_sim 0 occ $s.p$p.m$m $s $ul $p $stale $m
            same $kk ${s}_port${p}_strobe${m}_0_abweichungen_${n_lines}_bins "$B/$s.p$p.m$m.cmp.rpt" "$B/$s.cmp.want"
            read -r r_sym r_max r_stale r_place <"$B/$s.p$p.m$m.tb.rpt"
            ok=0; [ "${r_sym:-x}" = "$n_sym" ] && [ "${r_max:-999}" -lt 128 ] && ok=1
            kb=K4; [ $k = Z ] && kb=Z
            record $kb ${s}_port${p}_strobe${m}_budget $ok "symbole=${r_sym:-?}/$n_sym,max_takte_je_symbol=${r_max:-?}(<128),altzellen=${r_stale:-?},plaetze=${r_place:-?}"
        done
    done
    kb=K4; [ $k = Z ] && kb=Z
    same $kb ${s}_ausgabe_strobe0_gleich_strobe1_sendeport "$B/$s.p0.m0.out" "$B/$s.p0.m1.out"
    same $kb ${s}_ausgabe_strobe0_gleich_strobe1_empfangsport "$B/$s.p1.m0.out" "$B/$s.p1.m1.out"
    same $k ${s}_ausgabe_sendeport_gleich_empfangsport "$B/$s.p0.m0.out" "$B/$s.p1.m0.out"
}
occ_set K1 dl_mix 0 0
occ_set K1 ul_mix 1 1
occ_set K1 ul_rach 1 0
for s in dl_mcs0 dl_mcs1 dl_mcs2 dl_mcs3 dl_mcs4 dl_mcs5 dl_mcs6; do
    occ_set Z $s 0 0
done

# ---------------------------------------------------------------- K7 Altzellen
# ul_mix ohne Altzellen-Modell: genau so viele Abweichungen, wie das Modell Altzellen nutzt
rc_is K7 ul_mix_ohne_altzellen_sim nz occ ul_mix.nostale ul_mix 1 0 0 0
read -r st_res st_exp st_cmp st_err st_first <"$B/ul_mix.nostale.cmp.rpt"
read -r _ _ st_used _ <"$B/ul_mix.p0.m0.tb.rpt"
ok=0; [ "${st_res:-x}" = FAIL ] && [ "${st_cmp:-x}" = "${st_exp:-y}" ] && [ "${st_err:-x}" = "${st_used:-y}" ] && [ "${st_err:-0}" -gt 0 ] && ok=1
record K7 ul_mix_abweichungen_ohne_modell_gleich_altzellen $ok "abweichungen_ohne_modell=${st_err:-?},altzellen_im_modell=${st_used:-?},bins=${st_cmp:-?}"
# dl_mix und ul_rach brauchen das Modell nicht (oben mit stale=0 gefahren); mit Modell darf
# sich bei ul_rach nichts aendern
rc_is K7 ul_rach_mit_altzellen_modell_sim 0 occ ul_rach.stale ul_rach 1 0 1 0
same K7 ul_rach_mit_modell_unveraendert "$B/ul_rach.stale.out" "$B/ul_rach.p0.m0.out"

# ---------------------------------------------------------------- K2 Raster
rc_is K2 grid_prep 0 python3 "$PREP" grid "$fpga" "$B"
rc_is Z truth_prep 0 python3 "$PREP" truth "$fpga" "$B"
grid() {     # <name> <truth_mask-Argument oder leer> [cell cnt bord pord pre truth]
    local name=$1 tm=$2
    vsim "$B/grid.vvp" "+cell_exp=${3:-$B/cell.hex}" "+cnt_exp=${4:-$B/cnt.hex}" "+bord_exp=${5:-$B/bord.hex}" \
        "+pord_exp=${6:-$B/pord.hex}" "+pre_exp=${7:-$B/pre.hex}" "+truth_exp=${8:-$B/truth.hex}" $tm \
        "+cell_rpt=$B/$name.cell.rpt" "+cnt_rpt=$B/$name.cnt.rpt" "+bord_rpt=$B/$name.bord.rpt" \
        "+pord_rpt=$B/$name.pord.rpt" "+pre_rpt=$B/$name.pre.rpt" "+truth_rpt=$B/$name.truth.rpt"
}
# Ebene A allein (Soll-Tabelle ausgeblendet), dann mit Soll-Tabelle
rc_is K2 grid_sim 0 grid grid +truth_mask=0
n_dl=$(grep -vc '^#' "$fpga/docs/data/01_phy_common/cell_order_dl_slot0.txt")
n_ul=$(grep -vc '^#' "$fpga/docs/data/01_phy_common/cell_order_ul_slot0.txt")
ok=0; [ "$n_dl" -eq 512 ] && [ "$n_ul" -eq 504 ] && ok=1
record K2 cell_order_zeilen $ok "dl_slot0=$n_dl(soll:512),ul_slot0=$n_ul(soll:504)"
n_cell=$((7 * n_dl + 7 * n_ul))
echo "PASS $n_cell $n_cell 0 -1" >"$B/cell.want"
same K2 zellenfolge_0_abweichungen_${n_cell}_zellen "$B/grid.cell.rpt" "$B/cell.want"
echo "PASS 16 16 0 -1" >"$B/cnt.want"
same K2 platzzahl_je_tabelle_und_slot_dl512_ul504 "$B/grid.cnt.rpt" "$B/cnt.want"
# die Sollzahlen stehen in cnt.hex (Wort = T<<12 | slot<<10 | Zahl); unabhaengig vom Skript
# nachgezaehlt: 7x DL = 512, 7x UL = 504, 2x 0 (Slot 3 der beiden Subframe-0-Tabellen)
n512=0; n504=0; n0=0
while read -r w; do
    c=$((0x$w & 0x3ff)); t=$((0x$w >> 12)); sl=$(((0x$w >> 10) & 3))
    if [ $c -eq 512 ] && [ $t -lt 2 ]; then n512=$((n512 + 1)); fi
    if [ $c -eq 504 ] && [ $t -ge 2 ]; then n504=$((n504 + 1)); fi
    if [ $c -eq 0 ] && [ $((t & 1)) -eq 1 ] && [ $sl -eq 3 ]; then n0=$((n0 + 1)); fi
done <"$B/cnt.hex"
ok=0; [ "$n512" -eq 7 ] && [ "$n504" -eq 7 ] && [ "$n0" -eq 2 ] && ok=1
record K2 platzzahl_sollwerte $ok "slots_mit_512=$n512(soll:7),slots_mit_504=$n504(soll:7),slot3_in_sf0_mit_0=$n0(soll:2)"
echo "PASS 64 64 0 -1" >"$B/bord.want"
same K2 data_bin_order_0_abweichungen_64_bins "$B/grid.bord.rpt" "$B/bord.want"
echo "PASS 8 8 0 -1" >"$B/pord.want"
same K2 pilot_bin_order_0_abweichungen_8_bins "$B/grid.pord.rpt" "$B/pord.want"
echo "PASS 192 192 0 -1" >"$B/pre.want"
same K2 praeambel_bins_0_abweichungen_192 "$B/grid.pre.rpt" "$B/pre.want"
rc_is Z grid_truth_sim 0 grid gridt ""
echo "PASS 4096 4096 0 -1" >"$B/truth.want"
same Z cellmap_soll_tabelle_0_abweichungen_4096 "$B/gridt.truth.rpt" "$B/truth.want"

# ---------------------------------------------------------------- K3 Schreiben/Ruecklesen
rc_is K3 rw_prep 0 python3 "$PREP" rw "$fpga" "$B"
rw() {       # <name> [rd lk]
    vsim "$B/rw.vvp" "+pat=$B/pat.hex" "+q=$B/q.hex" "+oor=$B/oor.hex" "+rd_exp=${2:-$B/rd.hex}" \
        "+lk_exp=${3:-$B/lk.hex}" "+rd_rpt=$B/$1.rd.rpt" "+lk_rpt=$B/$1.lk.rpt" "+tb_rpt=$B/$1.tb.rpt"
}
axi() {      # <name> [soll]
    vsim "$B/axi.vvp" "+pat=$B/pat.hex" "+axi_exp=${2:-$B/axi.hex}" "+axi_rpt=$B/$1.rpt"
}
rc_is K3 rw_sim 0 rw rw
n_rd=$(meta "$B/rw.meta" NRD); n_lk=$(meta "$B/rw.meta" NLK)
ok=0; [ "${n_rd:-x}" = 1292 ] && [ "${n_lk:-x}" = 4096 ] && ok=1
record K3 rw_sollzahlen $ok "lesen=${n_rd:-?}(soll:5x256+2x6=1292),nachschlagen=${n_lk:-?}(soll:4x2x8x64=4096)"
echo "PASS 1292 1292 0 -1" >"$B/rd.want"
same K3 fensterbus_lesen_0_abweichungen_1292_worte "$B/rw.rd.rpt" "$B/rd.want"
echo "PASS 4096 4096 0 -1" >"$B/lk.want"
same K3 nachschlagen_0_abweichungen_4096 "$B/rw.lk.rpt" "$B/lk.want"
read -r w_wr w_rd w_lk w_single <"$B/rw.tb.rpt"
ok=0; [ "${w_wr:-x}" = 518 ] && [ "${w_rd:-x}" = 1292 ] && [ "${w_lk:-x}" = 4096 ] && [ "${w_single:-x}" = 64 ] && ok=1
record K3 rw_zaehler $ok "schreibzugriffe=${w_wr:-?}(soll:518),lesezugriffe=${w_rd:-?},nachschlagen=${w_lk:-?},einzelport=${w_single:-?}"
# die Vorgabe im Lesestrom ist rtl/rom/symtab_v1.hex selbst (Worte 0...255 und 268...523)
grep -v '^//' "$rtl/rom/symtab_v1.hex" | sed 's/^/00000/' >"$B/symtab32.hex"
sed -n '1,256p' "$B/rd.hex" >"$B/rd.part1"
sed -n '269,524p' "$B/rd.hex" >"$B/rd.part2"
same K3 vorgabe_gleich_symtab_v1 "$B/rd.part1" "$B/symtab32.hex"
same K3 vorgabe_nach_schreiben_ausserhalb "$B/rd.part2" "$B/symtab32.hex"
rc_is K3 axi_sim 0 axi axi
echo "PASS 513 513 0 -1" >"$B/axi.want"
same K3 axi_lesen_0_abweichungen_513_worte "$B/axi.rpt" "$B/axi.want"

# ---------------------------------------------------------------- K6 Negativproben
s=dl_mix
rc_is K6 n01_corrupt 0 python3 "$COR" flip "$B/$s.occ.hex" "$B/neg01.occ.hex" 4711
rc_is K6 n01_sollbit_gekippt nz occ neg01 $s 0 0 0 0 "$B/neg01.occ.hex"
echo "FAIL 65536 65536 1 4711" >"$B/neg01.want"
same K6 n01_genau_ein_fehler_bei_4711 "$B/neg01.cmp.rpt" "$B/neg01.want"
rc_is K6 n02_corrupt 0 python3 "$COR" drop "$B/$s.occ.hex" "$B/neg02.occ.hex"
rc_is K6 n02_sollwerte_gekuerzt nz occ neg02 $s 0 0 0 0 "$B/neg02.occ.hex"
# Zellenzahl des ersten Slots 504 -> 503 (act-Wort 0): letzte Zelle fehlt
cp "$B/$s.meta" "$B/neg03.meta"; cp "$B/$s.occ.hex" "$B/neg03.occ.hex"
rc_is K6 n03_corrupt 0 python3 "$COR" flip "$B/$s.act.hex" "$B/neg03.act.hex" 0
rc_is K6 n03_zellenzahl_503_statt_504 nz occ neg03 neg03 0 0 0 0
# falsche Richtung / falsche Rolle
rc_is K6 n04_dl_mix_als_ul nz occ neg04 dl_mix 1 0 0 0
rc_is K6 n05_ul_mix_als_dl nz occ neg05 ul_mix 0 0 1 0
# Kanal entfernt: Sync-Info (act-Wort 6 von sf 0) = 0
cp "$B/$s.meta" "$B/neg06.meta"; cp "$B/$s.occ.hex" "$B/neg06.occ.hex"
rc_is K6 n06_corrupt 0 python3 "$COR" set "$B/$s.act.hex" "$B/neg06.act.hex" 6 0
rc_is K6 n06_syncinfo_nicht_belegt nz occ neg06 neg06 0 0 0 0
# Raster-Solldateien
rc_is K6 n07_corrupt 0 python3 "$COR" flip "$B/cell.hex" "$B/neg07.hex" 511
rc_is K6 n07_zellenfolge nz grid neg07 +truth_mask=0 "$B/neg07.hex"
rc_is K6 n08_corrupt 0 python3 "$COR" flip "$B/cnt.hex" "$B/neg08.hex" 0
rc_is K6 n08_platzzahl_513 nz grid neg08 +truth_mask=0 "" "$B/neg08.hex"
rc_is K6 n09_corrupt 0 python3 "$COR" flip "$B/bord.hex" "$B/neg09.hex" 2
rc_is K6 n09_data_bin_order nz grid neg09 +truth_mask=0 "" "" "$B/neg09.hex"
rc_is K6 n10_corrupt 0 python3 "$COR" swap "$B/pord.hex" "$B/neg10.hex" 3 4
rc_is K6 n10_pilot_bin_order_getauscht nz grid neg10 +truth_mask=0 "" "" "" "$B/neg10.hex"
rc_is K6 n11_corrupt 0 python3 "$COR" flip "$B/pre.hex" "$B/neg11.hex" 100
rc_is K6 n11_praeambel_bin nz grid neg11 +truth_mask=0 "" "" "" "" "$B/neg11.hex"
rc_is K6 n12_corrupt 0 python3 "$COR" flip "$B/truth.hex" "$B/neg12.hex" 4095
rc_is K6 n12_soll_tabelle nz grid neg12 "" "" "" "" "" "" "$B/neg12.hex"
# Schreiben/Ruecklesen
rc_is K6 n13_corrupt 0 python3 "$COR" flip "$B/rd.hex" "$B/neg13.hex" 700
rc_is K6 n13_lesestrom nz rw neg13 "$B/neg13.hex"
rc_is K6 n14_corrupt 0 python3 "$COR" flip "$B/lk.hex" "$B/neg14.hex" 4000
rc_is K6 n14_nachschlagestrom nz rw neg14 "" "$B/neg14.hex"
rc_is K6 n15_corrupt 0 python3 "$COR" flip "$B/axi.hex" "$B/neg15.hex" 300
rc_is K6 n15_axi_lesestrom nz axi neg15 "$B/neg15.hex"

# ---------------------------------------------------------------- M Mutationstest
rc_is M mutationstest 0 python3 "$here/mut_ap13.py" "$fpga" "$B" "$B/mut.txt"
m_sum=$(grep '^#' "$B/mut.txt" 2>/dev/null | tr ' ' ',')
m_tot=$(grep -vc '^#\|^orig' "$B/mut.txt" 2>/dev/null)
m_kill=$(grep -v '^#\|^orig' "$B/mut.txt" 2>/dev/null | awk '$2 == 1' | wc -l)
ok=0; [ "${m_tot:-0}" -gt 0 ] && [ "$m_tot" = "$m_kill" ] && ok=1
record M mutationen_erkannt $ok "erkannt=$m_kill/$m_tot,${m_sum:-kein_bericht}"
orig_ok=$(awk '$1 == "orig" {print $2}' "$B/mut.txt" 2>/dev/null)
ok=0; [ "${orig_ok:-0}" = 1 ] && ok=1
record M original_besteht_alle_laeufe $ok "orig=${orig_ok:-?}"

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
    echo "HNAP_TB_RESULT ap13 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap13 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
