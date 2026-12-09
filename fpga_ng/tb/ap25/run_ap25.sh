#!/usr/bin/env bash
# run_ap25.sh - Abnahme AP-25 (PLAN §3 "AP-25": hnap_chest). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle K erfuellt sind):
#   K0  Vektorbestand REF/vectors (238 Dateien) und REF/vectors_ext unveraendert (PLAN §1 Regel 7)
#   K1  Ebene B exakt (Mantissen R, Blockexponent rexp, Index/Bin) fuer alle Sync-Ereignisse der Saetze,
#       dichteste Folge; Sollwerte = chest.estimate des Models (ap25_prep.py); Gegenprobe gegen die
#       Erwartungsdateien f1_R.txt von model/hnap_fxp/rx_top.py
#   K2  NULL-Traeger R = 0 (64-Bin-Abbild des DUT-Ausgangs, nur r_valid schreibt)
#   K3  Taktzahl start -> done <= 6000 (Assertion in der Testbench, Messwert); mit dem S1-Fenster
#       (937 Takte, AP-19) <= 8704 Takte = 68 Abtastwerte bei CPS_MIN
#   K4  hnap_divu mit FRAC = 17 bitgenau gegen divu.py: allgemeine Faelle, Kehrwertbereich der
#       Kanalschaetzung, Gleichwertigkeit divu(2^17, g, 17) = divu(2^20, g, 14) (ARCH §6.8 N3)
#   K5  drei Werkzeugstufen (PLAN §1 Regel 4): RTL ohne --tb, Testbench und Synthese-Wrapper
#   K6  Raster (PLAN §1 Regel 5 fuer VR-Module): dichteste Folge, Zufallspausen/Gegendruck mit Resets
#       mitten in der Rechnung, ein Zugriff je Strobe bei 128 fest und 390/391 -> identische Ausgaben
#   K7  ROM-Annahmen des Rechenwegs von hnap_chest (ap25_prep.py romcheck)
#   K8  Negativproben: verfaelschter Sollwert/Stimulus/NULL-Sollwert, gekuerzte Datei -> Exit-Code != 0
#   P1  (nur Protokoll, PLAN AP-25) R/G des DUT gegen die C-Referenz (q2_sync_G/q3_sync_R)
# Jede Einzelpruefung schreibt "<Kriterium> <PASS|FAIL> <Name> <Messwert>" nach build/checks.txt.
# Bewertet werden nur Exit-Codes, Dateivergleiche (cmp) und Zahlen aus KEY=VALUE-Dateien.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
rom=$fpga/rtl/rom
LINT=$fpga/tools/lint.sh
B=$here/build
J=${AP25_JOBS:-$(nproc)}
CHUNK=128
export PYTHONDONTWRITEBYTECODE=1

case "$B" in
    */tb/ap25/build) ;;
    *) echo "run_ap25.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
# build/synth (make synth) bleibt erhalten
mkdir -p "$B" || exit 99
find "$B" -mindepth 1 -maxdepth 1 ! -name synth -exec rm -rf -- {} +
mkdir -p "$B/log" "$B/vec" "$B/ch" "$B/sim" "$B/neg" "$B/f1" "$B/divu" || exit 99
: >"$B/checks.txt"
date '+%Y-%m-%d %H:%M' >"$B/started.txt"

KS="K0 K1 K2 K3 K4 K5 K6 K7 K8"
declare -A kfail kcnt
for k in $KS P1; do kfail[$k]=0; kcnt[$k]=0; done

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
kv() { sed -n "s/^$2=//p" "$1" 2>/dev/null | head -n 1; }      # <datei> <KEY>
num_le() { python3 -c 'import sys; sys.exit(0 if float(sys.argv[1]) <= float(sys.argv[2]) else 1)' "$1" "$2" 2>/dev/null; }
throttle() { while [ "$(jobs -rp | wc -l)" -ge "$J" ]; do wait -n; done; }
bg() {       # <name> <kommando...>   Hintergrundlauf, Exit-Code nach build/sim/<name>.rc
    local name=$1
    shift
    throttle
    ( "$@" >"$B/log/$name.log" 2>&1; echo $? >"$B/sim/$name.rc" ) &
}
bg_rc() {    # <K> <name> <erwartet: Zahl | nz>
    local rc ok=0
    rc=$(cat "$B/sim/$2.rc" 2>/dev/null || echo 999)
    if [ "$3" = nz ]; then [ "$rc" -ne 0 ] && ok=1; else [ "$rc" -eq "$3" ] && ok=1; fi
    record "$1" "$2" $ok "rc=$rc(soll:$3)"
}

# ---------------------------------------------------------------- K0 Vektorbestand
( cd "$ref/vectors" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256.log" 2>&1
rc=$?
n_sum=$(wc -l <"$ref/vectors/SHA256SUMS")
ok=0; [ $rc -eq 0 ] && [ "$n_sum" -eq 238 ] && ok=1
record K0 sha256_vectors $ok "rc=$rc,eintraege=$n_sum"
( cd "$ref/vectors_ext" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256_ext.log" 2>&1
rc=$?
n_ext=$(wc -l <"$ref/vectors_ext/SHA256SUMS")
ok=0; [ $rc -eq 0 ] && [ "$n_ext" -ge 1 ] && ok=1
record K0 sha256_vectors_ext $ok "rc=$rc,eintraege=$n_ext"

# ---------------------------------------------------------------- Model-Sollwerte (Hintergrund)
( python3 "$here/ap25_prep.py" events "$B/vec" --jobs "$J" >"$B/log/prep_events.log" 2>&1; echo $? >"$B/sim/prep_events.rc" ) &
pid_prep=$!

# f1_R.txt ueber die Kommandozeile von rx_top.py (Hintergrund)
M=$fpga/model/hnap_fxp
F1SPECS=()
f1_ue() {    # <satz> <verzeichnis>
    local a=()
    [ -f "$2/dl_assign.txt" ] && a=(--assign "$2/dl_assign.txt")
    bg "f1_$1" python3 "$M/rx_top.py" ue "$2/r0_rxin_i12.txt" "$B/f1/$1" "${a[@]}"
    F1SPECS+=("$1=$B/f1/$1/f1_R.txt")
}
f1_bs() {    # <satz> <verzeichnis>
    local mcs
    mcs=$(awk '$1 == "mcs" && $2 ~ /^[0-9]+$/ {print $2; exit}' "$2/cfg.txt")
    bg "f1_$1_bs" python3 "$M/rx_top.py" bs "$2/b0_bs_rxin_i12.txt" "$B/f1/$1_bs" --mcs "${mcs:-0}"
    F1SPECS+=("$1:bs=$B/f1/$1_bs/f1_R.txt")
}
for n in dl_mix dl_mcs0 dl_mcs1 dl_mcs2 dl_mcs3 dl_mcs4 dl_mcs5 dl_mcs6; do f1_ue "$n" "$ref/vectors/$n"; done
for n in dlch_mix dlch_mcs0_cfon dlch_mcs0_cfop dlch_mcs1_cfon dlch_mcs1_cfop dlch_mcs2_cfon dlch_mcs2_cfop \
         dlch_mcs3_cfon dlch_mcs3_cfop dlch_mcs4_cfon dlch_mcs4_cfop dlch_mcs5_cfon dlch_mcs5_cfop \
         dlch_mcs6_cfon dlch_mcs6_cfop; do f1_ue "$n" "$ref/vectors_ext/$n"; done
for n in loop_mcs0 loop_mcs6; do f1_bs "$n" "$ref/vectors/$n"; done
for n in loop_mcs0_ext loop_mcs6_ext loop_mcs0_ta loop_mcs6_ch; do f1_bs "$n" "$ref/vectors_ext/$n"; done

# ---------------------------------------------------------------- K5 Lint
CMPV=$fpga/tb/common/hnap_tb_cmp.v
STBV=$fpga/tb/common/hnap_tb_strobe.v
rc_is K5 lint_hnap_chest 0 "$LINT" "$fpga/rtl/hnap_chest.v"
rc_is K5 lint_tb_chest 0 "$LINT" --tb -t tb_ap25_chest "$here/tb_ap25_chest.v" "$fpga/rtl/hnap_chest.v" \
    "$fpga/rtl/hnap_cordic.v" "$fpga/rtl/hnap_divu.v" "$CMPV" "$STBV"
rc_is K5 lint_chest_grp 0 "$LINT" -t hnap_chest_grp "$here/hnap_chest_grp.v" "$fpga/rtl/hnap_chest.v" \
    "$fpga/rtl/hnap_cordic.v" "$fpga/rtl/hnap_divu.v"

# ---------------------------------------------------------------- K7 ROM-Annahmen
rc_is K7 romcheck 0 python3 "$here/ap25_prep.py" romcheck "$B/romcheck.meta"
for k in ESH S_SHL_MAX A_S18 C_MAX YP_MAX ACC_MAX_BITS; do
    ok=0; [ "$(kv "$B/romcheck.meta" ${k}_OK)" = 1 ] && ok=1
    record K7 "rom_$k" $ok "$(kv "$B/romcheck.meta" $k)"
done

# ---------------------------------------------------------------- Kompilate
ivl() { iverilog -g2001 -Wall -o "$@"; }
rc_is K1 iverilog_chest 0 ivl "$B/chest.vvp" "-Ptb_ap25_chest.NMAX=$CHUNK" "$here/tb_ap25_chest.v" \
    "$fpga/rtl/hnap_chest.v" "$fpga/rtl/hnap_cordic.v" "$fpga/rtl/hnap_divu.v" "$CMPV" "$STBV"

# ---------------------------------------------------------------- K4 Dividierer FRAC = 17
NDIV=100000
rc_is K4 model_divu_gen_frac17 0 python3 "$M/divu.py" gen "$B/divu/gen17.txt" --n $NDIV --seed 18 --frac 17
rc_is K4 prep_divu_gen17 0 python3 "$fpga/tb/ap15/ap15_prep.py" divu "$B/divu/gen17.txt" "$B/divu/gen17"
rc_is K4 prep_divu_kehrwert 0 python3 "$here/ap25_prep.py" divu "$B/divu/recip" --n $NDIV
rc_is K4 prep_divu_n3 0 python3 "$here/ap25_prep.py" divu_n3 "$B/divu/n3" --n $NDIV
for s in gen17 recip n3; do
    n=$(kv "$B/divu/$s.meta" N)
    ok=0; [ "${n:-0}" -ge 100000 ] && ok=1
    if [ "$s" = recip ]; then
        extra="d=$(kv "$B/divu/$s.meta" D_MIN)..$(kv "$B/divu/$s.meta" D_MAX)"
    else
        extra="dbz=$(kv "$B/divu/$s.meta" N_DBZ),ovf=$(kv "$B/divu/$s.meta" N_OVF)"
    fi
    record K4 "abdeckung_divu_$s" $ok "faelle=${n:-0},$extra"
done
rc_is K4 iverilog_divu17 0 ivl "$B/divu17.vvp" "-Ptb_ap15_divu.N=$NDIV" "-Ptb_ap15_divu.FRAC=17" \
    "$fpga/tb/ap15/tb_ap15_divu.v" "$fpga/rtl/hnap_divu.v" "$CMPV"
for s in gen17 recip n3; do
    bg "divu_$s" vvp -n "$B/divu17.vvp" "+stim_hex=$B/divu/$s.stim.hex" "+cmp_exp=$B/divu/$s.exp.hex" \
        "+cmp_rpt=$B/sim/divu_$s.cmp.rpt" "+out_hex=$B/sim/divu_$s.out.hex" "+tb_rpt=$B/sim/divu_$s.tb.rpt" "+hs_mode=0"
done

# ---------------------------------------------------------------- Ereignisse aufteilen
wait $pid_prep
rc=$(cat "$B/sim/prep_events.rc" 2>/dev/null || echo 999)
ok=0; [ "$rc" -eq 0 ] && ok=1
record K1 prep_events $ok "rc=$rc"
EM=$B/vec/events.meta
N_EV=$(kv "$EM" N); N_EV=${N_EV:-0}
rc_is K1 split 0 python3 "$here/ap25_prep.py" split "$B/vec" "$B/ch" "$CHUNK"
rc_is K8 neg_dateien 0 python3 "$here/ap25_neg.py" "$B/vec" "$B/neg" 4

# ---------------------------------------------------------------- Simulationen (parallel)
# csim <name> <abschnitt> <anzahl> <hs_mode> <strobe_mode> <rst_every>
csim() {
    bg "$1" bash -c 'cd "$1" && shift && exec "$@"' _ "$rom" vvp -n "$B/chest.vvp" "+n_ev=$3" \
        "+stim_hex=$B/ch/$2.stim.hex" "+cmp_exp=$B/ch/$2.exp.hex" "+nul_exp=$B/ch/$2.nul.hex" \
        "+cmp_rpt=$B/sim/$1.cmp.rpt" "+nul_rpt=$B/sim/$1.nul.rpt" "+out_hex=$B/sim/$1.out.hex" \
        "+tb_rpt=$B/sim/$1.tb.rpt" "+hs_mode=$4" "+hnap_strobe_mode=$5" "+rst_every=$6"
}
# nsim <name> <stim> <exp> <nul>
nsim() {
    bg "$1" bash -c 'cd "$1" && shift && exec "$@"' _ "$rom" vvp -n "$B/chest.vvp" "+n_ev=4" \
        "+stim_hex=$2" "+cmp_exp=$3" "+nul_exp=$4" "+cmp_rpt=$B/sim/$1.cmp.rpt" "+nul_rpt=$B/sim/$1.nul.rpt" \
        "+out_hex=$B/sim/$1.out.hex" "+tb_rpt=$B/sim/$1.tb.rpt" "+hs_mode=0"
}
CHUNKS=$(awk '{print $1}' "$B/ch/chunks.txt")
declare -A CN
while read -r c m; do CN[$c]=$m; done <"$B/ch/chunks.txt"
MODES="d0 hs1 s128 s390"
# langsamste zuerst (390/391), dann die uebrigen
for c in $CHUNKS; do csim "s390_$c" "$c" "${CN[$c]}" 2 1 0; done
for c in $CHUNKS; do csim "s128_$c" "$c" "${CN[$c]}" 2 0 0; done
for c in $CHUNKS; do csim "hs1_$c" "$c" "${CN[$c]}" 1 0 7; done
for c in $CHUNKS; do csim "d0_$c" "$c" "${CN[$c]}" 0 0 0; done
N=$B/neg
nsim neg_ok        "$N/ok.stim.hex"    "$N/ok.exp.hex"       "$N/ok.nul.hex"
nsim neg_exp_re    "$N/ok.stim.hex"    "$N/bad_re.exp.hex"   "$N/ok.nul.hex"
nsim neg_exp_rexp  "$N/ok.stim.hex"    "$N/bad_rexp.exp.hex" "$N/ok.nul.hex"
nsim neg_stim_bit  "$N/bad.stim.hex"   "$N/ok.exp.hex"       "$N/ok.nul.hex"
nsim neg_stim_e    "$N/bad_e.stim.hex" "$N/ok.exp.hex"       "$N/ok.nul.hex"
nsim neg_exp_kurz  "$N/ok.stim.hex"    "$N/short.exp.hex"    "$N/ok.nul.hex"
nsim neg_null      "$N/ok.stim.hex"    "$N/ok.exp.hex"       "$N/bad_null.nul.hex"
wait

# ---------------------------------------------------------------- Auswertung je Lauf
cmp_pass() {  # <K> <name> <inst>: Vergleichsbericht "PASS n n 0 -1"
    local r ok=0
    r=$(cat "$B/sim/$2.$3.rpt" 2>/dev/null)
    set -- "$1" "$2" "$3" $r
    [ "${4:-}" = PASS ] && [ "${5:-0}" -ge 1 ] && [ "${5:-0}" = "${6:-1}" ] && [ "${7:-1}" = 0 ] && ok=1
    echo $ok
}
# Sammeln: je Modus Zahl der Laeufe ok, verglichene Worte, Taktzahlen
declare -A m_ok m_bad m_words m_null m_ev m_latmin m_latmax m_res m_ign_s m_ign_x m_stbmax m_gapmin m_gapmax m_cyc
for md in $MODES; do
    m_ok[$md]=0; m_bad[$md]=0; m_words[$md]=0; m_null[$md]=0; m_ev[$md]=0; m_latmin[$md]=999999; m_latmax[$md]=0
    m_res[$md]=0; m_ign_s[$md]=0; m_ign_x[$md]=0; m_stbmax[$md]=0; m_gapmin[$md]=999999; m_gapmax[$md]=0; m_cyc[$md]=0
    : >"$B/sim/$md.all.out.hex"
    for c in $CHUNKS; do
        nm=${md}_$c
        rc=$(cat "$B/sim/$nm.rc" 2>/dev/null || echo 999)
        a=$(cmp_pass X "$nm" cmp); b=$(cmp_pass X "$nm" nul)
        if [ "$rc" -eq 0 ] && [ "$a" = 1 ] && [ "$b" = 1 ]; then m_ok[$md]=$((${m_ok[$md]} + 1)); else m_bad[$md]=$((${m_bad[$md]} + 1)); fi
        set -- $(cat "$B/sim/$nm.cmp.rpt" 2>/dev/null); m_words[$md]=$((${m_words[$md]} + ${3:-0}))
        set -- $(cat "$B/sim/$nm.nul.rpt" 2>/dev/null); m_null[$md]=$((${m_null[$md]} + ${3:-0}))
        set -- $(cat "$B/sim/$nm.tb.rpt" 2>/dev/null)
        if [ $# -ge 10 ]; then
            [ "$1" -lt "${m_latmin[$md]}" ] && m_latmin[$md]=$1
            [ "$2" -gt "${m_latmax[$md]}" ] && m_latmax[$md]=$2
            m_ev[$md]=$((${m_ev[$md]} + $3)); m_cyc[$md]=$((${m_cyc[$md]} + $4)); m_res[$md]=$((${m_res[$md]} + $5))
            m_ign_s[$md]=$((${m_ign_s[$md]} + $6)); m_ign_x[$md]=$((${m_ign_x[$md]} + $7))
            [ "$8" -gt "${m_stbmax[$md]}" ] && m_stbmax[$md]=$8
            [ "$9" -gt 0 ] && [ "$9" -lt "${m_gapmin[$md]}" ] && m_gapmin[$md]=$9
            [ "${10}" -gt "${m_gapmax[$md]}" ] && m_gapmax[$md]=${10}
        fi
        cat "$B/sim/$nm.out.hex" >>"$B/sim/$md.all.out.hex" 2>/dev/null
    done
    {
        echo "MODE=$md"; echo "RUNS_OK=${m_ok[$md]}"; echo "RUNS_BAD=${m_bad[$md]}"; echo "EVENTS=${m_ev[$md]}"
        echo "WORDS=${m_words[$md]}"; echo "NULWORDS=${m_null[$md]}"; echo "LAT_MIN=${m_latmin[$md]}"
        echo "LAT_MAX=${m_latmax[$md]}"; echo "RESETS=${m_res[$md]}"; echo "IGN_START=${m_ign_s[$md]}"
        echo "IGN_X=${m_ign_x[$md]}"; echo "STB_MAX=${m_stbmax[$md]}"; echo "GAP_MIN=${m_gapmin[$md]}"
        echo "GAP_MAX=${m_gapmax[$md]}"; echo "CYCLES=${m_cyc[$md]}"
    } >"$B/meas_$md.txt"
done
NCH=$(echo $CHUNKS | wc -w)

# ---------------------------------------------------------------- K1 Ebene B
N_REF=$(kv "$EM" N_REF); N_PL=$(kv "$EM" N_PL); N_RA=$(kv "$EM" N_RASTER); N_ST=$(kv "$EM" N_STRESS)
ok=0; [ "${m_ok[d0]}" -eq "$NCH" ] && [ "${m_bad[d0]}" -eq 0 ] && [ "${m_ev[d0]}" -eq "$N_EV" ] && \
    [ "${m_words[d0]}" -eq $((40 * N_EV)) ] && [ "$N_EV" -ge 1 ] && ok=1
record K1 ebene_b_dicht $ok "laeufe=${m_ok[d0]}/$NCH,ereignisse=${m_ev[d0]}/$N_EV,worte=${m_words[d0]},ref=$N_REF,pl=$N_PL,raster=$N_RA,stress=$N_ST"
ok=0; [ "${N_REF:-0}" -eq 1207 ] && ok=1
record K1 alle_sync_ereignisse $ok "akquisitionen_ref=${N_REF:-0}(soll:1207=AP-M3),synctest=$(kv "$EM" N_SYNCTEST),pl_gleich_ref=$(kv "$EM" N_PL_SAME_AS_REF)/${N_PL:-0}"
for nm in $(ls "$B/sim" | sed -n 's/^\(f1_.*\)\.rc$/\1/p'); do bg_rc K1 "$nm" 0; done
rc_is K1 f1_vergleich 0 python3 "$here/ap25_f1cmp.py" "$B/vec/events.json" "$B/sim/d0.all.out.hex" "$B/meas_f1.txt" "${F1SPECS[@]}"
record K1 f1_saetze "$( [ "$(kv "$B/meas_f1.txt" F1_EQUAL)" = "$(kv "$B/meas_f1.txt" F1_RECORDS)" ] && [ "$(kv "$B/meas_f1.txt" F1_RECORDS)" -ge 1 ] && echo 1 || echo 0)" \
    "saetze=$(kv "$B/meas_f1.txt" F1_SETS),datensaetze=$(kv "$B/meas_f1.txt" F1_RECORDS),gleich=$(kv "$B/meas_f1.txt" F1_EQUAL)"

# ---------------------------------------------------------------- K2 NULL-Traeger
python3 "$here/ap25_refcmp.py" "$B/vec/events.json" "$B/sim/d0.all.out.hex" "$B/meas_ref.txt" >"$B/log/refcmp.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && [ "$(kv "$B/meas_ref.txt" NULL_NONZERO)" = 0 ] && [ "$(kv "$B/meas_ref.txt" NULL_BINS)" -eq $((24 * N_EV)) ] && \
    [ "${m_null[d0]}" -eq $((64 * N_EV)) ] && ok=1
record K2 null_traeger $ok "null_bins=$(kv "$B/meas_ref.txt" NULL_BINS),ungleich_0=$(kv "$B/meas_ref.txt" NULL_NONZERO),bin_worte_verglichen=${m_null[d0]}"

# ---------------------------------------------------------------- K3 Taktzahl
for md in d0 s128 s390; do
    ok=0; [ "${m_latmax[$md]}" -le 6000 ] && [ "${m_latmax[$md]}" -ge 1 ] && [ "${m_ok[$md]}" -eq "$NCH" ] && ok=1
    record K3 takte_$md $ok "min=${m_latmin[$md]},max=${m_latmax[$md]}(grenze:6000)"
done
ok=0; [ $((937 + ${m_latmax[d0]})) -le 8704 ] && ok=1
record K3 mit_s1_fenster $ok "937+${m_latmax[d0]}=$((937 + ${m_latmax[d0]}))(grenze:8704)"

# ---------------------------------------------------------------- K4 Dividierer
for s in gen17 recip n3; do
    bg_rc K4 "divu_$s" 0
    r=$(cat "$B/sim/divu_$s.cmp.rpt" 2>/dev/null); set -- $r
    ok=0; [ "${1:-}" = PASS ] && [ "${2:-0}" -ge 100000 ] && [ "${2:-0}" = "${3:-1}" ] && [ "${4:-1}" = 0 ] && ok=1
    record K4 "divu_${s}_vergleich" $ok "soll=${2:-?},verglichen=${3:-?},abweichungen=${4:-?}"
    set -- $(cat "$B/sim/divu_$s.tb.rpt" 2>/dev/null)
    ok=0; [ "${1:-0}" -eq 42 ] && [ "${2:-0}" -eq 42 ] && ok=1
    record K4 "divu_${s}_latenz" $ok "min=${1:-?},max=${2:-?}(soll:25+17=42)"
done

# ---------------------------------------------------------------- K6 Raster
for md in hs1 s128 s390; do
    ok=0; [ "${m_ok[$md]}" -eq "$NCH" ] && [ "${m_ev[$md]}" -eq "$N_EV" ] && ok=1
    record K6 "ebene_b_$md" $ok "laeufe=${m_ok[$md]}/$NCH,ereignisse=${m_ev[$md]}"
    ok=0; [ -s "$B/sim/d0.all.out.hex" ] && cmp -s "$B/sim/d0.all.out.hex" "$B/sim/$md.all.out.hex" && ok=1
    record K6 "ausgabe_identisch_d0_$md" $ok "cmp:d0.all.out.hex=$md.all.out.hex"
done
ok=0; [ "${m_res[hs1]}" -ge 100 ] && ok=1
record K6 resets_mitten_in_rechnung $ok "resets=${m_res[hs1]}"
ok=0; [ "${m_ign_s[hs1]}" -ge 1 ] && [ "${m_ign_x[hs1]}" -ge 100 ] && ok=1
record K6 stoerversuche_waehrend_busy $ok "start=${m_ign_s[hs1]},x_valid=${m_ign_x[hs1]}"
ok=0; [ "${m_gapmin[s128]}" -eq 128 ] && [ "${m_gapmax[s128]}" -eq 128 ] && [ "${m_gapmin[s390]}" -eq 390 ] && [ "${m_gapmax[s390]}" -eq 391 ] && ok=1
record K6 strobe_raster $ok "128er:${m_gapmin[s128]}..${m_gapmax[s128]},390er:${m_gapmin[s390]}..${m_gapmax[s390]}"
ok=0; [ "${m_latmin[d0]}" = "${m_latmin[s128]}" ] && [ "${m_latmax[d0]}" = "${m_latmax[s128]}" ] && \
    [ "${m_latmin[d0]}" = "${m_latmin[s390]}" ] && [ "${m_latmax[d0]}" = "${m_latmax[s390]}" ] && ok=1
record K6 takte_raster_unabhaengig $ok "d0=${m_latmin[d0]}..${m_latmax[d0]},s128=${m_latmin[s128]}..${m_latmax[s128]},s390=${m_latmin[s390]}..${m_latmax[s390]}"

# ---------------------------------------------------------------- K8 Negativproben
bg_rc K8 neg_ok 0
for s in neg_exp_re neg_exp_rexp neg_stim_bit neg_stim_e neg_exp_kurz neg_null; do bg_rc K8 "$s" nz; done

# ---------------------------------------------------------------- P1 Referenz (Protokoll)
ok=0; [ "$(kv "$B/meas_ref.txt" REF_1E3_OHNE_CFON)" = 1 ] && ok=1
record P1 ref_r_1e3_ohne_cfon_vorgabe $ok "synctest=$(kv "$B/meas_ref.txt" R_REL_MAX_SYNCTEST),uebrige=$(kv "$B/meas_ref.txt" R_REL_MAX_OTHER),cfon_raster=$(kv "$B/meas_ref.txt" R_REL_MAX_CFON_RASTER)"
ok=0; [ "$(kv "$B/meas_ref.txt" REF_1E3_CFON_VORGABE)" = 1 ] && ok=1
record P1 ref_r_1e3_cfon_vorgabe $ok "cfon=$(kv "$B/meas_ref.txt" R_REL_MAX_CFON)(bekannt:1.66e-3,AP-M3_C1)"

# ---------------------------------------------------------------- Ergebnis
: >"$B/criteria.txt"
total=0
for k in $KS P1; do
    if [ "${kfail[$k]}" -eq 0 ] && [ "${kcnt[$k]}" -ge 1 ]; then st=PASS; else st=FAIL; fi
    echo "$k $st pruefungen=${kcnt[$k]} fehlgeschlagen=${kfail[$k]}" | tee -a "$B/criteria.txt"
    case "$k" in P*) ;; *) [ $st = PASS ] || total=$((total + 1)) ;; esac
done
date '+%Y-%m-%d %H:%M' >"$B/finished.txt"
python3 "$here/ap25_report.py" "$here" >"$B/log/report.log" 2>&1 || echo "run_ap25.sh: RESULT.md nicht geschrieben (build/log/report.log)"
if [ $total -eq 0 ]; then
    echo "AP25_RESULT PASS"
    exit 0
fi
echo "AP25_RESULT FAIL kriterien_nicht_erfuellt=$total"
exit 1
