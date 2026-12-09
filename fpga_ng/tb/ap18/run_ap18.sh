#!/usr/bin/env bash
# run_ap18.sh - Abnahme AP-18 (PLAN §3 "AP-18": rtl/hnap_demap_soft.v). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  Pruefsummen ref/vectors und ref/vectors_ext (PLAN §1 Regel 7), HNAP-Arbeitsbaum unveraendert
#   K1  Ebene B: RTL-Softbits und harte Symbole bytegleich zum Golden-Model (demap.py / rx_backend.py):
#       alle Kanaele der Basis-Saetze mit und ohne Vergleichsmodus, Saetze mit Kanal (dlch_mix,
#       loop_mcs6_ch), 4 x 400 000 Demapper-Zellen aus AP-H1 (quantisiert), Zufalls-/Durchlauf-/
#       Schwellen-Zellen ueber den vollen s16-Bereich, Auftraege mit beliebigen Laengen
#   K2  Ebene C: gegen r2/b2 (r3/b3) der Basis an den geschriebenen Positionen und gegen inj_* ohne Maske:
#       QPSK exakt, QAM |d| <= 1; gegen liquid bei identischem Eingang (demap_ref): QPSK exakt, QAM |d| <= 1,
#       harte Entscheidung gleich; gegen die Demapper-Vektoren mit Float-Eingang: |d| <= 1 bei gleicher
#       harter Entscheidung, jede andere harte Entscheidung ein Schwellen-Fall
#   K3  job_lce = 1 liefert 127 an den Positionen MCS 0: 1006-1007, MCS 4: 3018-3023, MCS 5: 3012-3015,
#       MCS 6: 4024-4031 (und nur dort; alle anderen Softbits wie ohne job_lce)
#   K4  <= 24 Takte je Zelle (Periode Annahme -> Annahme und Latenz Annahme -> cell_ready), alle Laeufe
#   K5  Zugriffsraster: identische Ausgaben bei lueckenloser Zufuhr, Zufallsluecken 0..3 und Luecken bis 63
#       Takte mit Stoerpulsen auf job_start; iverilog (mit hnap_tb_cmp) = Verilator
#   K6  Konstanten im RTL (Schwellen, Stufenwerte, Quadrate) = tb/apm2/rom_request (AP-M2)
#   K7  Negativproben: RTL-Mutationen, verfaelschtes Nachbar-ROM, verfaelschte Daten -> Exit-Code != 0
#   K8  Drei Werkzeugstufen (iverilog, verilator, xvlog) fuer RTL und Testbenches
# Bewertet werden nur Exit-Codes und Dateivergleiche (cmp), keine Textsuche in Werkzeugausgaben.
# Messwerte: build/checks.txt (jede Einzelpruefung), build/criteria.txt (je Kriterium).
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
V=$ref/vectors
X=$ref/vectors_ext
LINT=$fpga/tools/lint.sh
RTL=$fpga/rtl/hnap_demap_soft.v
ROM=$fpga/rtl/rom
CMPV=$fpga/tb/common/hnap_tb_cmp.v
B=$here/build
PREP=$here/ap18_prep.py
CHK=$here/ap18_check.py
RPT=$here/ap18_rpt.py
MUT=$here/ap18_mut.py
export PYTHONDONTWRITEBYTECODE=1
PY=${PY:-python3}
JOBS=${AP18_JOBS:-8}

case "$B" in
    */tb/ap18/build) ;;
    *) echo "run_ap18.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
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
check() {    # <K> <name> <erwartet 0|nz> <ap18_check.py-Argumente...>: Messwert = Ausgabezeile des Skripts
    local k=$1 name=$2 want=$3 rc ok=0
    shift 3
    "$PY" "$@" >"$B/log/$name.log" 2>&1
    rc=$?
    if [ "$want" = nz ]; then [ $rc -ne 0 ] && ok=1; else [ $rc -eq 0 ] && ok=1; fi
    record "$k" "$name" $ok "rc=$rc(soll:$want) $(tail -n 1 "$B/log/$name.log")"
}

# ---------------------------------------------------------------- K0 Pruefsummen
rc_is K0 sha256_vectors 0 sh -c "cd '$V' && sha256sum -c --quiet SHA256SUMS"
rc_is K0 sha256_vectors_ext 0 sh -c "cd '$X' && sha256sum -c --quiet SHA256SUMS"
git -C "$fpga/../HNAP4PlutoSDR" status --short >"$B/hnap_status.txt" 2>"$B/log/hnap_status.err"
ok=0; [ $? -eq 0 ] && [ ! -s "$B/hnap_status.txt" ] && ok=1
record K0 hnap_arbeitsbaum_unveraendert $ok "git_status_zeilen=$(wc -l <"$B/hnap_status.txt")"

# ---------------------------------------------------------------- Stimulus und Sollwerte (Golden-Model)
BASE_SETS="$V/dl_mix $V/dl_mcs0 $V/dl_mcs1 $V/dl_mcs2 $V/dl_mcs3 $V/dl_mcs4 $V/dl_mcs5 $V/dl_mcs6 $V/loop_mcs0 $V/loop_mcs6"
EXT_SETS="$X/dlch_mix $X/loop_mcs6_ch"
MODS="qpsk:2 qam16:4 qam64:6 qam256:8"
(
    "$PY" "$PREP" chan "$B/chan_c1" 1 $BASE_SETS >"$B/log/prep_chan_c1.log" 2>&1 || echo chan_c1 >>"$B/prep_fail" &
    "$PY" "$PREP" chan "$B/chan_c0" 0 $BASE_SETS >"$B/log/prep_chan_c0.log" 2>&1 || echo chan_c0 >>"$B/prep_fail" &
    "$PY" "$PREP" chan "$B/chx_c1" 1 $EXT_SETS >"$B/log/prep_chx_c1.log" 2>&1 || echo chx_c1 >>"$B/prep_fail" &
    "$PY" "$PREP" chan "$B/chx_c0" 0 $EXT_SETS >"$B/log/prep_chx_c0.log" 2>&1 || echo chx_c0 >>"$B/prep_fail" &
    "$PY" "$PREP" chan "$B/ivmix" 1 "$V/dl_mix" >"$B/log/prep_ivmix.log" 2>&1 || echo ivmix >>"$B/prep_fail" &
    "$PY" "$PREP" edge "$B/edge" >"$B/log/prep_edge.log" 2>&1 || echo edge >>"$B/prep_fail" &
    "$PY" "$PREP" edge_small "$B/edge_s" >"$B/log/prep_edge_s.log" 2>&1 || echo edge_s >>"$B/prep_fail" &
    for mb in $MODS; do
        m=${mb%%:*}
        "$PY" "$PREP" dem "$B/dem_$m" "$m" "$X/demap" >"$B/log/prep_dem_$m.log" 2>&1 || echo "dem_$m" >>"$B/prep_fail" &
        "$PY" "$PREP" rand "$B/rand_$m" "$m" >"$B/log/prep_rand_$m.log" 2>&1 || echo "rand_$m" >>"$B/prep_fail" &
    done
    wait
)
ok=0; [ ! -e "$B/prep_fail" ] && ok=1
record K1 sollwerte_aus_golden_model $ok "fehlgeschlagen=$( [ -e "$B/prep_fail" ] && tr '\n' ',' <"$B/prep_fail" || echo 0)"
ALL_SETS="chan_c1 chan_c0 chx_c1 chx_c0 edge dem_qpsk dem_qam16 dem_qam64 dem_qam256 rand_qpsk rand_qam16 rand_qam64 rand_qam256"

# ---------------------------------------------------------------- K8 Lint
lint() {     # <name> <argumente...>
    local name=$1 rc ok=0
    shift
    "$LINT" "$@" >"$B/log/lint_$name.log" 2>&1
    rc=$?
    [ $rc -eq 0 ] && ok=1
    record K8 "lint_$name" $ok "rc=$rc(soll:0) $(tail -n 1 "$B/log/lint_$name.log")"
}
lint rtl "$RTL"
lint tb_ap18 --tb -t tb_ap18 "$here/tb_ap18.v" "$RTL" "$CMPV"
lint tb_ap18_const --tb -t tb_ap18_const "$here/tb_ap18_const.v" "$RTL" "$CMPV"

# ---------------------------------------------------------------- Kompilate
# vl_build <name> <rtl> [rom256]
vl_build() {
    local name=$1 rtl=$2 rom256=${3:-$ROM/softtab_256.hex}
    verilator --binary --timing -Wno-fatal -O2 +define+AP18_NOCMP \
        "-GROM16=\"$ROM/softtab_16.hex\"" "-GROM64=\"$ROM/softtab_64.hex\"" "-GROM256=\"$rom256\"" \
        --Mdir "$B/vl_$name" --top-module tb_ap18 -o tb "$here/tb_ap18.v" "$rtl" >"$B/log/vl_$name.log" 2>&1
}
vl_build main "$RTL"; rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record K1 verilator_kompilat $ok "rc=$rc"
rc_is K5 iverilog_kompilat 0 iverilog -g2001 -Wall -o "$B/tb_ap18.vvp" \
    "-Ptb_ap18.ROM16=\"$ROM/softtab_16.hex\"" "-Ptb_ap18.ROM64=\"$ROM/softtab_64.hex\"" \
    "-Ptb_ap18.ROM256=\"$ROM/softtab_256.hex\"" -Ptb_ap18.MAXSOFT=262144 -Ptb_ap18.MAXCELL=65536 \
    "$here/tb_ap18.v" "$RTL" "$CMPV"
rc_is K6 iverilog_kompilat_const 0 iverilog -g2001 -Wall -o "$B/tb_const.vvp" "$here/tb_ap18_const.v" "$RTL" "$CMPV"

# vsim <kompilat> <satz> <raster> <ausgabe-praefix>
vsim() {
    local bin=$1 n=$2 pace=$3 o=$4
    local NJOB NCELL
    NJOB=$(sed -n 's/^NJOB=//p' "$B/$n.meta"); NCELL=$(sed -n 's/^NCELL=//p' "$B/$n.meta")
    "$bin" "+njob=$NJOB" "+ncell=$NCELL" "+job_hex=$B/$n.job.hex" "+cell_hex=$B/$n.cell.hex" \
        "+out_soft=$o.out" "+out_hard=$o.outh" "+tb_rpt=$o.rpt" "+pace=$pace"
}
# isim <satz> <raster> <ausgabe-praefix> <soft-sollwerte>
isim() {
    local n=$1 pace=$2 o=$3 exp=$4
    local NJOB NCELL
    NJOB=$(sed -n 's/^NJOB=//p' "$B/$n.meta"); NCELL=$(sed -n 's/^NCELL=//p' "$B/$n.meta")
    vvp -n "$B/tb_ap18.vvp" "+njob=$NJOB" "+ncell=$NCELL" "+job_hex=$B/$n.job.hex" "+cell_hex=$B/$n.cell.hex" \
        "+soft_exp=$exp" "+hard_exp=$B/$n.hard.hex" "+soft_rpt=$o.soft.rpt" "+hard_rpt=$o.hard.rpt" \
        "+out_soft=$o.out" "+out_hard=$o.outh" "+tb_rpt=$o.rpt" "+pace=$pace"
}

# iverilog-Laeufe im Hintergrund (langsam); Auswertung unter K5
( isim ivmix 0 "$B/ivmix.iv" "$B/ivmix.soft.hex" >"$B/log/iv_ivmix.log" 2>&1; echo $? >"$B/ivmix.iv.rc" ) &
( isim edge_s 2 "$B/edge_s.iv" "$B/edge_s.soft.hex" >"$B/log/iv_edge_s.log" 2>&1; echo $? >"$B/edge_s.iv.rc" ) &

# Mutanten im Hintergrund bauen (K7)
"$PY" "$MUT" list >"$B/mut/list.txt"
while read -r name set kind; do
    mkdir -p "$B/mut/$name"
    "$PY" "$MUT" "$name" "$RTL" "$B/mut/$name/hnap_demap_soft.v" || echo "$name" >>"$B/mut/gen_fail"
done <"$B/mut/list.txt"
export -f vl_build; export B ROM here
( awk '$3 == "data" {print $1}' "$B/mut/list.txt" | xargs -P "$JOBS" -I{} bash -c 'vl_build mut_{} "$B/mut/{}/hnap_demap_soft.v"; echo $? >"$B/mut/{}/build.rc"' ) &
sed '5s/.*/01101100/' "$ROM/softtab_256.hex" >"$B/mut/softtab_256_bad.hex"     # Zeile Symbol 1: Nachbar 0x03 -> 0x00
( vl_build mut_rom "$RTL" "$B/mut/softtab_256_bad.hex"; echo $? >"$B/mut/rom_build.rc" ) &

# ---------------------------------------------------------------- K6 Konstanten
rc_is K6 sollwerte_aus_rom_request 0 "$PY" "$here/gen_consts.py" expect "$B/const"
rc_is K6 konstanten_th_lvl_lsq 0 sh -c "cd '$ROM' && vvp -n '$B/tb_const.vvp' '+th_exp=$B/const_th.hex' '+lvl_exp=$B/const_lvl.hex' '+lsq_exp=$B/const_lsq.hex' '+th_rpt=$B/const_th.rpt' '+lvl_rpt=$B/const_lvl.rpt' '+lsq_rpt=$B/const_lsq.rpt'"
echo "PASS 45 45 0 -1" >"$B/exp_45.rpt"; echo "PASS 48 48 0 -1" >"$B/exp_48.rpt"
same K6 konstanten_th_bericht "$B/const_th.rpt" "$B/exp_45.rpt"
same K6 konstanten_lvl_bericht "$B/const_lvl.rpt" "$B/exp_48.rpt"
same K6 konstanten_lsq_bericht "$B/const_lsq.rpt" "$B/exp_48.rpt"
"$PY" "$here/gen_consts.py" verilog >"$B/const_gen.v" 2>"$B/log/const_gen.err"
sed -n '/^    \/\/ Schwelle k der Achse/,/^    localparam \[45:0\] DMIN_START/p' "$RTL" | sed '$d' | sed '$d' >"$B/const_rtl.v"
same K6 rtl_konstanten_gleich_generator "$B/const_rtl.v" "$B/const_gen.v"

# ---------------------------------------------------------------- K1 Ebene B (Verilator, lueckenlose Zufuhr)
for n in $ALL_SETS; do
    rc_is K1 "sim_$n" 0 vsim "$B/vl_main/tb" "$n" 0 "$B/$n.p0"
    same K1 "softbits_$n" "$B/$n.p0.out" "$B/$n.soft.hex"
    same K1 "harte_symbole_$n" "$B/$n.p0.outh" "$B/$n.hard.hex"
    record K1 "umfang_$n" 1 "$(tr '\n' ' ' <"$B/$n.meta")"
done

# ---------------------------------------------------------------- K5 Zugriffsraster, iverilog
for n in chan_c1 chan_c0 edge rand_qpsk rand_qam16 rand_qam64 rand_qam256; do
    for p in 1 2; do
        [ "$p" = 2 ] && case "$n" in rand_*) continue ;; esac
        rc_is K5 "sim_${n}_raster$p" 0 vsim "$B/vl_main/tb" "$n" "$p" "$B/$n.p$p"
        same K5 "softbits_${n}_raster${p}_gleich_raster0" "$B/$n.p$p.out" "$B/$n.p0.out"
        same K5 "harte_symbole_${n}_raster${p}_gleich_raster0" "$B/$n.p$p.outh" "$B/$n.p0.outh"
    done
done
rc_is K5 sim_verilator_ivmix 0 vsim "$B/vl_main/tb" ivmix 0 "$B/ivmix.vl"
rc_is K5 sim_verilator_edge_s 0 vsim "$B/vl_main/tb" edge_s 2 "$B/edge_s.vl"

# ---------------------------------------------------------------- K2 Ebene C
check K2 basis_r2_b2_maskiert 0 "$CHK" base "$B/chan_c1.man" "$B/chan_c1.p0.out" "$V"
check K2 inject_ohne_maske 0 "$CHK" inj "$B/chan_c1.man" "$B/chan_c1.p0.out" "$V" "$X"
check K2 saetze_mit_kanal 0 "$CHK" ext "$B/chx_c1.man" "$B/chx_c1.p0.out" "$X"
rc_is K2 demap_ref_bauen 0 gcc -std=gnu11 -O2 -Wall -Wextra -Werror "-I$ref/prefix/include" -o "$B/demap_ref" \
    "$fpga/tb/apm2/demap_ref.c" "-L$ref/prefix/lib" "-Wl,-rpath,$ref/prefix/lib" -lliquid -lfec -lm
for mb in $MODS; do
    m=${mb%%:*}; b=${mb##*:}
    rc_is K2 "liquid_dem_$m" 0 sh -c "'$B/demap_ref' $b <'$B/dem_$m.cells.txt' >'$B/dem_$m.lq.txt'"
    rc_is K2 "liquid_rand_$m" 0 sh -c "'$B/demap_ref' $b <'$B/rand_$m.cells.txt' >'$B/rand_$m.lq.txt'"
    check K2 "demapper_vektoren_$m" 0 "$CHK" dem "$b" "$B/dem_$m.p0.out" "$B/dem_$m.p0.outh" \
        "$X/demap/dem_${m}_llr.txt" "$X/demap/dem_${m}_sym.txt" "$X/demap/dem_${m}_in.txt" "$B/dem_$m.lq.txt"
    check K2 "identischer_eingang_voller_bereich_$m" 0 "$CHK" ident "$b" "$B/rand_$m.p0.out" "$B/rand_$m.p0.outh" "$B/rand_$m.lq.txt"
done

# ---------------------------------------------------------------- K3 Positionen des Vergleichsmodus
check K3 positionen_basis 0 "$CHK" pos "$B/chan_c1.man" "$B/chan_c1.p0.out" "$B/chan_c0.man" "$B/chan_c0.p0.out"
check K3 positionen_saetze_mit_kanal 0 "$CHK" pos "$B/chx_c1.man" "$B/chx_c1.p0.out" "$B/chx_c0.man" "$B/chx_c0.p0.out"

# ---------------------------------------------------------------- K4 Budget
check K4 budget_lueckenlos 0 "$RPT" budget 24 $(for n in $ALL_SETS; do echo "$B/$n.p0.rpt"; done)
check K4 budget_raster1 0 "$RPT" budget_lat 24 "$B/chan_c1.p1.rpt" "$B/chan_c0.p1.rpt" "$B/edge.p1.rpt" \
    "$B/rand_qpsk.p1.rpt" "$B/rand_qam16.p1.rpt" "$B/rand_qam64.p1.rpt" "$B/rand_qam256.p1.rpt"
check K4 budget_raster2 0 "$RPT" budget_lat 24 "$B/chan_c1.p2.rpt" "$B/chan_c0.p2.rpt" "$B/edge.p2.rpt"

# ---------------------------------------------------------------- K5 iverilog (Hintergrundlaeufe einsammeln)
wait
for n in ivmix edge_s; do
    rc=$(cat "$B/$n.iv.rc" 2>/dev/null || echo 99)
    ok=0; [ "$rc" -eq 0 ] && ok=1
    record K5 "sim_iverilog_$n" $ok "rc=$rc(soll:0)"
    same K5 "iverilog_${n}_softbits_gleich_model" "$B/$n.iv.out" "$B/$n.soft.hex"
    same K5 "iverilog_${n}_softbits_gleich_verilator" "$B/$n.iv.out" "$B/$n.vl.out"
    same K5 "iverilog_${n}_harte_symbole_gleich_verilator" "$B/$n.iv.outh" "$B/$n.vl.outh"
    same K5 "iverilog_${n}_taktzahlen_gleich_verilator" "$B/$n.iv.rpt" "$B/$n.vl.rpt"
    echo "PASS $(sed -n 's/^NSOFT=//p' "$B/$n.meta") $(sed -n 's/^NSOFT=//p' "$B/$n.meta") 0 -1" >"$B/$n.exp_soft.rpt"
    echo "PASS $(sed -n 's/^NCELL=//p' "$B/$n.meta") $(sed -n 's/^NCELL=//p' "$B/$n.meta") 0 -1" >"$B/$n.exp_hard.rpt"
    same K5 "iverilog_${n}_tb_cmp_softbits" "$B/$n.iv.soft.rpt" "$B/$n.exp_soft.rpt"
    same K5 "iverilog_${n}_tb_cmp_harte_symbole" "$B/$n.iv.hard.rpt" "$B/$n.exp_hard.rpt"
done

# ---------------------------------------------------------------- K7 Negativproben
ok=0; [ ! -e "$B/mut/gen_fail" ] && ok=1
record K7 mutationen_erzeugt $ok "anzahl=$(wc -l <"$B/mut/list.txt")"
# detected <name> <kompilat> <satz>: erkannt, wenn Exit-Code != 0 oder eine Ausgabedatei vom Sollwert abweicht
detected() {
    local name=$1 bin=$2 n=$3 rc det=0 why
    vsim "$bin" "$n" 0 "$B/mut/$name.$n" >"$B/log/mut_$name.log" 2>&1
    rc=$?
    why="rc=$rc"
    [ $rc -ne 0 ] && det=1
    if ! cmp -s "$B/mut/$name.$n.out" "$B/$n.soft.hex"; then det=1; why="$why,softbits_ungleich"; fi
    if ! cmp -s "$B/mut/$name.$n.outh" "$B/$n.hard.hex"; then det=1; why="$why,harte_symbole_ungleich"; fi
    record K7 "mutation_${name}_erkannt_mit_$n" $det "$why"
}
while read -r name set kind; do
    if [ "$kind" = data ]; then
        rc=$(cat "$B/mut/$name/build.rc" 2>/dev/null || echo 99)
        if [ "$rc" -ne 0 ]; then
            record K7 "mutation_${name}_kompilat" 0 "rc=$rc"
        else
            detected "$name" "$B/vl_mut_$name/tb" "$set"
        fi
    else
        rc_is K7 "mutation_${name}_kompilat" 0 iverilog -g2001 -Wall -o "$B/mut/$name/tb_const.vvp" \
            "$here/tb_ap18_const.v" "$B/mut/$name/hnap_demap_soft.v" "$CMPV"
        rc_is K7 "mutation_${name}_erkannt_konstanten" nz sh -c "cd '$ROM' && vvp -n '$B/mut/$name/tb_const.vvp' '+th_exp=$B/const_th.hex' '+lvl_exp=$B/const_lvl.hex' '+lsq_exp=$B/const_lsq.hex'"
    fi
done <"$B/mut/list.txt"
rc=$(cat "$B/mut/rom_build.rc" 2>/dev/null || echo 99)
if [ "$rc" -ne 0 ]; then record K7 mutation_rom_kompilat 0 "rc=$rc"; else detected rom "$B/vl_mut_rom/tb" dem_qam256; fi
# Rueckprobe: unveraendertes RTL, gleicher Weg -> nicht "erkannt"
vsim "$B/vl_main/tb" edge 0 "$B/mut/none.edge" >"$B/log/mut_none.log" 2>&1; rc=$?
ok=0; [ $rc -eq 0 ] && cmp -s "$B/mut/none.edge.out" "$B/edge.soft.hex" && cmp -s "$B/mut/none.edge.outh" "$B/edge.hard.hex" && ok=1
record K7 rueckprobe_unveraendert_besteht $ok "rc=$rc"
# verfaelschte Daten: die Pruefskripte und hnap_tb_cmp muessen ansprechen
rc_is K7 neg_daten_qpsk_plus1 0 "$PY" "$RPT" corrupt "$B/chan_c1.p0.out" "$B/neg_qpsk.out" 0 1
check K7 neg_basis_qpsk_plus1_scheitert nz "$CHK" base "$B/chan_c1.man" "$B/neg_qpsk.out" "$V"
off=$("$PY" "$RPT" manoff "$B/chan_c1.man" dlslot 4)
rc_is K7 neg_daten_qam_plus3 0 "$PY" "$RPT" corrupt "$B/chan_c1.p0.out" "$B/neg_qam.out" "$((off + 100))" 3
check K7 neg_basis_qam_plus3_scheitert nz "$CHK" base "$B/chan_c1.man" "$B/neg_qam.out" "$V"
check K7 neg_inject_qam_plus3_scheitert nz "$CHK" inj "$B/chan_c1.man" "$B/neg_qam.out" "$V" "$X"
off=$("$PY" "$RPT" manoff "$B/chan_c1.man" dlslot 0)
rc_is K7 neg_daten_127_zu_126 0 "$PY" "$RPT" corrupt "$B/chan_c1.p0.out" "$B/neg_pos.out" "$((off + 1006))" -1
check K7 neg_position_1006_scheitert nz "$CHK" pos "$B/chan_c1.man" "$B/neg_pos.out" "$B/chan_c0.man" "$B/chan_c0.p0.out"
check K7 neg_lce0_statt_lce1_scheitert nz "$CHK" pos "$B/chan_c0.man" "$B/chan_c0.p0.out" "$B/chan_c0.man" "$B/chan_c0.p0.out"
rc_is K7 neg_daten_liquid 0 "$PY" "$RPT" corrupt "$B/rand_qpsk.p0.out" "$B/neg_ident.out" 12345 1
check K7 neg_identischer_eingang_qpsk_plus1_scheitert nz "$CHK" ident 2 "$B/neg_ident.out" "$B/rand_qpsk.p0.outh" "$B/rand_qpsk.lq.txt"
rc_is K7 neg_daten_sollwert 0 "$PY" "$RPT" corrupt "$B/edge_s.soft.hex" "$B/neg_edge_s.soft.hex" 777 1
rc_is K7 neg_tb_cmp_sollwert_plus1_scheitert nz isim edge_s 0 "$B/neg_edge_s.iv" "$B/neg_edge_s.soft.hex"
rc_is K7 neg_budget_grenze_19_scheitert nz "$PY" "$RPT" budget 19 "$B/chan_c1.p0.rpt"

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
    echo "HNAP_TB_RESULT ap18 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap18 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
