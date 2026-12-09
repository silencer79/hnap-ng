#!/usr/bin/env bash
# run_ap15.sh - Abnahme AP-15 (PLAN §3 "AP-15": hnap_cordic, hnap_divu). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  Vektorbestand REF/vectors unveraendert (PLAN §1 Regel 7)
#   K1  hnap_cordic Ebene B exakt: >= 100 000 Faelle je Modus inkl. Achsen, 0, Vollausschlag,
#       bitgenau gegen model/hnap_fxp/cordic.py
#   K2  hnap_divu Ebene B exakt: >= 100 000 Faelle je FRAC (0, 14, 24), bitgenau gegen divu.py
#   K3  Ebene C: Phase <= 1e-4 rad (DUT-Ausgang gegen atan2 in double)
#   K4  Ebene C: Betrag <= 1e-4 relativ (DUT-Ausgang Mantisse/Exponent gegen hypot in double,
#       gesamter Bereich; ganzzahliger Betrag ab 2^14)
#   K5  Division durch 0 definiert: q = 2^24-1 (Saettigung), r = 0, ovf = 1, dbz = 1
#   K6  drei Werkzeugstufen je RTL-Datei (PLAN §1 Regel 4), Testbenches mit --tb
#   K7  Handshake-Raster (Entsprechung zu PLAN §1 Regel 5 fuer VR-Module): dichteste Folge und
#       Zufallspausen/Gegendruck liefern identische Ausgaben; Reset mitten in der Rechnung
#   K8  Taktzahlen (PLAN §1 Regel 6): Latenz datenunabhaengig und gleich dem Modulvertrag
#   K9  Negativproben: verfaelschter Sollwert bzw. Stimulus liefert Exit-Code != 0
# Jede Einzelpruefung schreibt "<Kriterium> <PASS|FAIL> <Name> <Messwert>" nach build/checks.txt.
# Bewertet werden nur Exit-Codes, Dateivergleiche (cmp) und Zahlen aus KEY=VALUE-Dateien.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
LINT=$fpga/tools/lint.sh
B=$here/build
NCASE=${AP15_NCASE:-100000}
export PYTHONDONTWRITEBYTECODE=1

case "$B" in
    */tb/ap15/build) ;;
    *) echo "run_ap15.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
# build/synth (make synth) bleibt erhalten
mkdir -p "$B" || exit 99
find "$B" -mindepth 1 -maxdepth 1 ! -name synth -exec rm -rf -- {} +
mkdir -p "$B/log" "$B/vec" "$B/sim" "$B/neg" || exit 99
: >"$B/checks.txt"

KS="K0 K1 K2 K3 K4 K5 K6 K7 K8 K9"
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
    [ -s "$3" ] && cmp -s "$3" "$4" && ok=1
    record "$1" "$2" $ok "cmp:$(basename "$3")=$(basename "$4")"
}
kv() { sed -n "s/^$2=//p" "$1" 2>/dev/null | head -n 1; }      # <datei> <KEY>
num_le() { python3 -c 'import sys; sys.exit(0 if float(sys.argv[1]) <= float(sys.argv[2]) else 1)' "$1" "$2" 2>/dev/null; }
bg() {       # <name> <kommando...>   Hintergrundlauf, Exit-Code nach build/sim/<name>.rc
    local name=$1
    shift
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
record K0 sha256_238 $ok "rc=$rc,eintraege=$n_sum"

# ---------------------------------------------------------------- K6 Lint
rc_is K6 lint_hnap_cordic 0 "$LINT" "$fpga/rtl/hnap_cordic.v"
rc_is K6 lint_hnap_divu 0 "$LINT" "$fpga/rtl/hnap_divu.v"
rc_is K6 lint_tb_cordic 0 "$LINT" --tb -t tb_ap15_cordic "$here/tb_ap15_cordic.v" \
    "$fpga/rtl/hnap_cordic.v" "$fpga/tb/common/hnap_tb_cmp.v"
rc_is K6 lint_tb_divu 0 "$LINT" --tb -t tb_ap15_divu "$here/tb_ap15_divu.v" \
    "$fpga/rtl/hnap_divu.v" "$fpga/tb/common/hnap_tb_cmp.v"

# ---------------------------------------------------------------- Model-Vektoren (Ebene B)
M=$fpga/model/hnap_fxp
rc_is K1 model_cordic_gen 0 python3 "$M/cordic.py" gen "$B/vec/cordic" --n "$NCASE" --seed 1
rc_is K1 prep_cordic 0 python3 "$here/ap15_prep.py" cordic "$B/vec/cordic_vec.txt" "$B/vec/cordic_rot.txt" \
    "$B/vec" --mix "$NCASE"
FRACS="0 14 24"
for f in $FRACS; do
    rc_is K2 model_divu_gen_frac$f 0 python3 "$M/divu.py" gen "$B/vec/divu$f.txt" --n "$NCASE" --seed $((f + 1)) --frac $f
    rc_is K2 prep_divu_frac$f 0 python3 "$here/ap15_prep.py" divu "$B/vec/divu$f.txt" "$B/vec/divu$f"
done

CM=$B/vec/cordic.meta
N_VEC=$(kv "$CM" N_VEC); N_ROT=$(kv "$CM" N_ROT); N_MIX=$(kv "$CM" N_MIX)
N_VEC=${N_VEC:-0}; N_ROT=${N_ROT:-0}; N_MIX=${N_MIX:-0}
# Abdeckung laut Plan: >= 100 000 Faelle inkl. Achsen, 0, Vollausschlag
for m in VEC ROT; do
    n=$(kv "$CM" N_$m); z=$(kv "$CM" ${m}_ZERO); a=$(kv "$CM" ${m}_AXIS); fs=$(kv "$CM" ${m}_FULLSCALE)
    ok=0; [ "${n:-0}" -ge 100000 ] && [ "${z:-0}" -ge 1 ] && [ "${a:-0}" -ge 1 ] && [ "${fs:-0}" -ge 1 ] && ok=1
    record K1 abdeckung_$m $ok "faelle=${n:-0},null=${z:-0},achsen=${a:-0},vollausschlag=${fs:-0}"
done
for f in $FRACS; do
    n=$(kv "$B/vec/divu$f.meta" N); z=$(kv "$B/vec/divu$f.meta" N_DBZ); o=$(kv "$B/vec/divu$f.meta" N_OVF)
    fs=$(kv "$B/vec/divu$f.meta" N_FULL)
    ok=0; [ "${n:-0}" -ge 100000 ] && [ "${z:-0}" -ge 1 ] && [ "${fs:-0}" -ge 1 ] && ok=1
    record K2 abdeckung_divu_frac$f $ok "faelle=${n:-0},div_durch_0=${z:-0},ueberlauf=${o:-0},vollausschlag=${fs:-0}"
done

# ---------------------------------------------------------------- Kompilate
CMPV=$fpga/tb/common/hnap_tb_cmp.v
ivl() { iverilog -g2001 -Wall -o "$@"; }
rc_is K1 iverilog_cordic_vec 0 ivl "$B/c_vec.vvp" "-Ptb_ap15_cordic.N=$N_VEC" "$here/tb_ap15_cordic.v" "$fpga/rtl/hnap_cordic.v" "$CMPV"
rc_is K1 iverilog_cordic_rot 0 ivl "$B/c_rot.vvp" "-Ptb_ap15_cordic.N=$N_ROT" "$here/tb_ap15_cordic.v" "$fpga/rtl/hnap_cordic.v" "$CMPV"
rc_is K7 iverilog_cordic_mix 0 ivl "$B/c_mix.vvp" "-Ptb_ap15_cordic.N=$N_MIX" "$here/tb_ap15_cordic.v" "$fpga/rtl/hnap_cordic.v" "$CMPV"
for f in $FRACS; do
    n=$(kv "$B/vec/divu$f.meta" N)
    rc_is K2 iverilog_divu_frac$f 0 ivl "$B/d$f.vvp" "-Ptb_ap15_divu.N=${n:-0}" "-Ptb_ap15_divu.FRAC=$f" \
        "$here/tb_ap15_divu.v" "$fpga/rtl/hnap_divu.v" "$CMPV"
done
# Negativproben: kurze Saetze (2000 Faelle)
NNEG=2000
rc_is K9 iverilog_cordic_neg 0 ivl "$B/c_neg.vvp" "-Ptb_ap15_cordic.N=$NNEG" "$here/tb_ap15_cordic.v" "$fpga/rtl/hnap_cordic.v" "$CMPV"
rc_is K9 iverilog_divu_neg 0 ivl "$B/d_neg.vvp" "-Ptb_ap15_divu.N=$NNEG" "-Ptb_ap15_divu.FRAC=14" "$here/tb_ap15_divu.v" "$fpga/rtl/hnap_divu.v" "$CMPV"
rc_is K9 neg_dateien 0 python3 "$here/ap15_neg.py" "$B/vec" "$B/neg" $NNEG

# ---------------------------------------------------------------- Simulationen (parallel)
# csim <name> <vvp> <satz> <hs_mode> <rst_every>
csim() {
    bg "$1" vvp -n "$2" "+stim_hex=$B/vec/$3.stim.hex" "+cmp_exp=$B/vec/$3.exp.hex" \
        "+cmp_rpt=$B/sim/$1.cmp.rpt" "+out_hex=$B/sim/$1.out.hex" "+tb_rpt=$B/sim/$1.tb.rpt" \
        "+hs_mode=$4" "+rst_every=$5"
}
# nsim <name> <vvp> <stim> <exp>
nsim() {
    bg "$1" vvp -n "$2" "+stim_hex=$3" "+cmp_exp=$4" "+cmp_rpt=$B/sim/$1.cmp.rpt" \
        "+out_hex=$B/sim/$1.out.hex" "+tb_rpt=$B/sim/$1.tb.rpt" "+hs_mode=0"
}
csim cordic_vec_hs0 "$B/c_vec.vvp" cordic_vec 0 0
csim cordic_vec_hs1 "$B/c_vec.vvp" cordic_vec 1 0
csim cordic_rot_hs0 "$B/c_rot.vvp" cordic_rot 0 0
csim cordic_rot_hs1 "$B/c_rot.vvp" cordic_rot 1 0
csim cordic_mix_hs0 "$B/c_mix.vvp" cordic_mix 0 0
csim cordic_mix_hs1_rst "$B/c_mix.vvp" cordic_mix 1 97
for f in $FRACS; do
    csim divu${f}_hs0 "$B/d$f.vvp" divu$f 0 0
    csim divu${f}_hs1_rst "$B/d$f.vvp" divu$f 1 101
done
nsim neg_cordic_ok       "$B/c_neg.vvp" "$B/neg/cordic.stim.hex"      "$B/neg/cordic.exp.hex"
nsim neg_cordic_exp_bit  "$B/c_neg.vvp" "$B/neg/cordic.stim.hex"      "$B/neg/cordic_bad.exp.hex"
nsim neg_cordic_stim_bit "$B/c_neg.vvp" "$B/neg/cordic_bad.stim.hex"  "$B/neg/cordic.exp.hex"
nsim neg_cordic_exp_kurz "$B/c_neg.vvp" "$B/neg/cordic.stim.hex"      "$B/neg/cordic_short.exp.hex"
nsim neg_divu_ok         "$B/d_neg.vvp" "$B/neg/divu.stim.hex"        "$B/neg/divu.exp.hex"
nsim neg_divu_exp_bit    "$B/d_neg.vvp" "$B/neg/divu.stim.hex"        "$B/neg/divu_bad.exp.hex"
nsim neg_divu_stim_bit   "$B/d_neg.vvp" "$B/neg/divu_bad.stim.hex"    "$B/neg/divu.exp.hex"
nsim neg_divu_dbz_flag   "$B/d_neg.vvp" "$B/neg/divu.stim.hex"        "$B/neg/divu_baddbz.exp.hex"
wait

# ---------------------------------------------------------------- K1/K2 Ebene B
cmp_pass() {  # <K> <name>: Vergleichsbericht "PASS n n 0 -1"
    local r ok=0
    r=$(cat "$B/sim/$2.cmp.rpt" 2>/dev/null)
    set -- "$1" "$2" $r
    [ "${3:-}" = PASS ] && [ "${4:-0}" -ge 1 ] && [ "${4:-0}" = "${5:-1}" ] && [ "${6:-1}" = 0 ] && ok=1
    record "$1" "$2_vergleich" $ok "soll=${4:-?},verglichen=${5:-?},abweichungen=${6:-?}"
}
for s in cordic_vec_hs0 cordic_rot_hs0; do bg_rc K1 $s 0; cmp_pass K1 $s; done
for f in $FRACS; do bg_rc K2 divu${f}_hs0 0; cmp_pass K2 divu${f}_hs0; done

# ---------------------------------------------------------------- K7 Handshake-Raster, Reset
for s in cordic_vec_hs1 cordic_rot_hs1 cordic_mix_hs0 cordic_mix_hs1_rst; do bg_rc K7 $s 0; cmp_pass K7 $s; done
same K7 cordic_vec_raster_identisch "$B/sim/cordic_vec_hs0.out.hex" "$B/sim/cordic_vec_hs1.out.hex"
same K7 cordic_rot_raster_identisch "$B/sim/cordic_rot_hs0.out.hex" "$B/sim/cordic_rot_hs1.out.hex"
same K7 cordic_mix_raster_identisch "$B/sim/cordic_mix_hs0.out.hex" "$B/sim/cordic_mix_hs1_rst.out.hex"
for f in $FRACS; do
    bg_rc K7 divu${f}_hs1_rst 0; cmp_pass K7 divu${f}_hs1_rst
    same K7 divu${f}_raster_identisch "$B/sim/divu${f}_hs0.out.hex" "$B/sim/divu${f}_hs1_rst.out.hex"
done
set -- $(cat "$B/sim/cordic_mix_hs1_rst.tb.rpt" 2>/dev/null)
ok=0; [ "${8:-0}" -ge 100 ] && ok=1
record K7 cordic_resets_mitten_in_rechnung $ok "resets=${8:-0}"
for f in $FRACS; do
    set -- $(cat "$B/sim/divu${f}_hs1_rst.tb.rpt" 2>/dev/null)
    ok=0; [ "${5:-0}" -ge 100 ] && ok=1
    record K7 divu${f}_resets_mitten_in_rechnung $ok "resets=${5:-0}"
done

# ---------------------------------------------------------------- K3/K4 Ebene C (DUT-Ausgang gegen double)
LC=$here/ap15_levelc.py
rc_is K3 levelc_cordic_vec 0 python3 "$LC" cordic "$B/vec/cordic_vec.case.txt" "$B/sim/cordic_vec_hs0.out.hex" "$B/meas_vec.txt"
python3 "$LC" cordic "$B/vec/cordic_rot.case.txt" "$B/sim/cordic_rot_hs0.out.hex" "$B/meas_rot.txt" >"$B/log/levelc_cordic_rot.log" 2>&1
MV=$B/meas_vec.txt
v=$(kv "$MV" PHASE_MAX_RAD); ok=0; num_le "${v:-9}" 1e-4 && ok=1
record K3 phase_max_rad $ok "max=${v:-?}rad(grenze:1e-4),faelle=$(kv "$MV" N_VEC)"
v=$(kv "$MV" BAD_ZERO); ok=0; [ "${v:-1}" = 0 ] && ok=1
record K3 eingang_null_definiert $ok "faelle=$(kv "$MV" N_ZERO),falsch=${v:-?}"
v=$(kv "$MV" MAGM_REL_MAX); ok=0; num_le "${v:-9}" 1e-4 && ok=1
record K4 betrag_mantisse_exponent_rel $ok "max=${v:-?}(grenze:1e-4),gesamter_bereich"
v=$(kv "$MV" MAG_REL_MAX_GE14); ok=0; num_le "${v:-9}" 1e-4 && ok=1
record K4 betrag_ganzzahlig_ab_2^14_rel $ok "max=${v:-?}(grenze:1e-4),faelle=$(kv "$MV" MAG_N_GE14)"

# ---------------------------------------------------------------- K5 Division durch 0
for f in $FRACS; do
    rc_is K5 divu_frac${f}_unabhaengig 0 python3 "$LC" divu "$B/vec/divu$f.stim.hex" "$B/sim/divu${f}_hs0.out.hex" $f "$B/meas_divu$f.txt"
    d=$(kv "$B/meas_divu$f.txt" N_DBZ); b=$(kv "$B/meas_divu$f.txt" BAD_DBZ)
    ok=0; [ "${d:-0}" -ge 1 ] && [ "${b:-1}" = 0 ] && ok=1
    record K5 div_durch_0_frac$f $ok "faelle=${d:-0},falsch=${b:-?},ueberlauf_faelle=$(kv "$B/meas_divu$f.txt" N_OVF)"
done

# ---------------------------------------------------------------- K8 Taktzahlen
# lat <name> <rpt> <feld_min> <feld_max> <soll>
lat() {
    local name=$1 rpt=$2 fmin=$3 fmax=$4 want=$5 ok=0
    set -- $(cat "$rpt" 2>/dev/null)
    eval "local lo=\${$fmin:-x} hi=\${$fmax:-y}"
    [ "$lo" = "$want" ] && [ "$hi" = "$want" ] && ok=1
    record K8 "$name" $ok "min=$lo,max=$hi(soll:$want)"
}
lat latenz_cordic_vektor_hs0   "$B/sim/cordic_vec_hs0.tb.rpt"     1 2 24
lat latenz_cordic_vektor_hs1   "$B/sim/cordic_vec_hs1.tb.rpt"     1 2 24
lat latenz_cordic_rotation_hs0 "$B/sim/cordic_rot_hs0.tb.rpt"     3 4 26
lat latenz_cordic_rotation_hs1 "$B/sim/cordic_rot_hs1.tb.rpt"     3 4 26
lat latenz_cordic_mix_vektor   "$B/sim/cordic_mix_hs1_rst.tb.rpt" 1 2 24
lat latenz_cordic_mix_rotation "$B/sim/cordic_mix_hs1_rst.tb.rpt" 3 4 26
for f in $FRACS; do
    lat latenz_divu_frac${f}_hs0 "$B/sim/divu${f}_hs0.tb.rpt"     1 2 $((25 + f))
    lat latenz_divu_frac${f}_hs1 "$B/sim/divu${f}_hs1_rst.tb.rpt" 1 2 $((25 + f))
done

# ---------------------------------------------------------------- K9 Negativproben
bg_rc K9 neg_cordic_ok 0
bg_rc K9 neg_cordic_exp_bit nz
bg_rc K9 neg_cordic_stim_bit nz
bg_rc K9 neg_cordic_exp_kurz nz
bg_rc K9 neg_divu_ok 0
bg_rc K9 neg_divu_exp_bit nz
bg_rc K9 neg_divu_stim_bit nz
bg_rc K9 neg_divu_dbz_flag nz
# Ebene-C-Skript muss einen Phasenfehler von 2e-4 rad (9 LSB) erkennen
rc_is K9 neg_levelc_phase nz python3 "$LC" cordic "$B/neg/cordic.case.txt" "$B/neg/cordic_phase9.out.hex" "$B/neg/meas_phase9.txt"
rc_is K9 neg_levelc_ok 0 python3 "$LC" cordic "$B/neg/cordic.case.txt" "$B/sim/neg_cordic_ok.out.hex" "$B/neg/meas_ok.txt"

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
python3 "$here/ap15_report.py" "$B" "$here/RESULT.md" >"$B/log/report.log" 2>&1 || { echo "RESULT.md nicht geschrieben"; total_fail=$((total_fail + 1)); }
if [ $total_fail -eq 0 ]; then
    echo "HNAP_TB_RESULT ap15 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap15 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
