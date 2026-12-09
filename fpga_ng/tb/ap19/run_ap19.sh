#!/usr/bin/env bash
# run_ap19.sh - Abnahme AP-19 (PLAN §3 "AP-19": hnap_nco, hnap_rx_ringbuf, hnap_rx_load). Aufruf: "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  Vektorbestand REF/vectors unveraendert (PLAN §1 Regel 7)
#   K1  hnap_nco Ebene B exakt gegen model/hnap_fxp/nco.py (sin/cos, mix_down, mix_up, Akkumulator)
#   K2  NCO-Index bitgenau zur Formel ((theta + 2^21) >> 22) & 0x3ff ueber einen vollen Umlauf und
#       negative Frequenzworte (Model-Vektoren + vom Model unabhaengige Nachrechnung am DUT-Ausgang)
#   K3  hnap_rx_ringbuf + hnap_rx_load Ebene B exakt gegen ringbuf.py/nco.py/fft64.py: amtlicher Satz
#       (ringbuf.py gen, Rohdaten r0_rxin_i12.txt), Satz "basic", Echtzeit-Satz "rt"
#   K4  Fenster mit beliebigem Endindex inkl. Ringueberlauf (Abdeckung gezaehlt, ungueltige Fenster)
#   K5  Energie E exakt (inkl. E = 0 und Vollausschlag 2^37; unabhaengige Nachrechnung)
#   K6  drei Werkzeugstufen je RTL-Datei (PLAN §1 Regel 4), Testbenches mit --tb
#   K7  Strobe-Vertrag (PLAN §1 Regel 5): 128 fest und 390/391 liefern identische Ausgaben; NCO mit
#       dichtester Folge und Zufallspausen; Reset mitten im Auftrag
#   K8  Taktzahlen/Budget (PLAN §1 Regel 6)
#   K9  Negativproben: verfaelschter Sollwert bzw. Stimulus liefert Exit-Code != 0
#   K10 Mutationstest: jede Mutation des RTL wird erkannt
#   K11 Ergaenzungen des Laders (Blockexponent, mix_from) exakt gegen rx_frontend.load_window (AP-M3)
# Jede Einzelpruefung schreibt "<Kriterium> <PASS|FAIL> <Name> <Messwert>" nach build/checks.txt.
# Bewertet werden nur Exit-Codes, Dateivergleiche (cmp) und Zahlen aus KEY=VALUE-Dateien.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
LINT=$fpga/tools/lint.sh
B=$here/build
JOBS=${AP19_JOBS:-12}
export PYTHONDONTWRITEBYTECODE=1

case "$B" in
    */tb/ap19/build) ;;
    *) echo "run_ap19.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
mkdir -p "$B" || exit 99
find "$B" -mindepth 1 -maxdepth 1 ! -name synth -exec rm -rf -- {} +
mkdir -p "$B/log" "$B/vec" "$B/sim" "$B/neg" "$B/mut" || exit 99
: >"$B/checks.txt"

KS="K0 K1 K2 K3 K4 K5 K6 K7 K8 K9 K10 K11"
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
ge() {       # <K> <name> <datei> <KEY> <mindestwert>
    local v ok=0
    v=$(kv "$3" "$4"); v=${v:-0}
    [ "$v" -ge "$5" ] 2>/dev/null && ok=1
    record "$1" "$2" $ok "$4=$v(soll:>=$5)"
}
eq() {       # <K> <name> <datei> <KEY> <wert>
    local v ok=0
    v=$(kv "$3" "$4"); v=${v:-?}
    [ "$v" = "$5" ] && ok=1
    record "$1" "$2" $ok "$4=$v(soll:$5)"
}
le() {       # <K> <name> <datei> <KEY> <hoechstwert>
    local v ok=0
    v=$(kv "$3" "$4"); v=${v:-999999999}
    [ "$v" -le "$5" ] 2>/dev/null && ok=1
    record "$1" "$2" $ok "$4=$v(soll:<=$5)"
}
bg() {       # <name> <kommando...>   Hintergrundlauf, Exit-Code nach build/sim/<name>.rc
    local name=$1
    shift
    while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done
    ( "$@" >"$B/log/$name.log" 2>&1; echo $? >"$B/sim/$name.rc" ) &
}
bg_rc() {    # <K> <name> <erwartet: Zahl | nz>
    local rc ok=0
    rc=$(cat "$B/sim/$2.rc" 2>/dev/null || echo 999)
    if [ "$3" = nz ]; then [ "$rc" -ne 0 ] && ok=1; else [ "$rc" -eq "$3" ] && ok=1; fi
    record "$1" "$2" $ok "rc=$rc(soll:$3)"
}
cmp_pass() { # <K> <lauf> <strom>: Vergleichsbericht "PASS n n 0 -1"
    local k=$1 name=$2 st=$3 r ok=0
    r=$(cat "$B/sim/$name.$st.rpt" 2>/dev/null)
    set -- $r
    [ "${1:-}" = PASS ] && [ "${2:-0}" -ge 1 ] && [ "${2:-0}" = "${3:-1}" ] && [ "${4:-1}" = 0 ] && ok=1
    record "$k" "${name}_vergleich_$st" $ok "soll=${2:-?},verglichen=${3:-?},abweichungen=${4:-?}"
}

# ---------------------------------------------------------------- K0 Vektorbestand
( cd "$ref/vectors" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256.log" 2>&1
rc=$?
n_sum=$(wc -l <"$ref/vectors/SHA256SUMS")
ok=0; [ $rc -eq 0 ] && [ "$n_sum" -eq 238 ] && ok=1
record K0 sha256_238 $ok "rc=$rc,eintraege=$n_sum"

# ---------------------------------------------------------------- K6 Lint
R=$fpga/rtl
CMPV=$fpga/tb/common/hnap_tb_cmp.v
STBV=$fpga/tb/common/hnap_tb_strobe.v
rc_is K6 lint_hnap_nco 0 "$LINT" "$R/hnap_nco.v"
rc_is K6 lint_hnap_rx_ringbuf 0 "$LINT" "$R/hnap_rx_ringbuf.v"
rc_is K6 lint_hnap_rx_load 0 "$LINT" "$R/hnap_rx_load.v" "$R/hnap_nco.v"
rc_is K6 lint_tb_nco 0 "$LINT" --tb -t tb_ap19_nco "$here/tb_ap19_nco.v" "$R/hnap_nco.v" "$CMPV"
rc_is K6 lint_tb_load 0 "$LINT" --tb -t tb_ap19_load "$here/tb_ap19_load.v" "$R/hnap_rx_load.v" \
    "$R/hnap_rx_ringbuf.v" "$R/hnap_nco.v" "$R/hnap_fft64.v" "$CMPV" "$STBV"

# ---------------------------------------------------------------- Model-Vektoren (Ebene B)
M=$fpga/model/hnap_fxp
V=$B/vec
P=$here/ap19_prep.py
rc_is K1 model_nco_gen 0 python3 "$M/nco.py" gen "$V/nco" --n 20000 --seed 1
rc_is K1 prep_nco 0 python3 "$P" nco "$V/nco_idx.txt" "$V/nco_mix.txt" "$V/nco"
rc_is K3 model_ringbuf_gen 0 python3 "$M/ringbuf.py" gen "$V/rb" --n 500 --seed 1 --raw "$ref/vectors/dl_mcs0/r0_rxin_i12.txt"
rc_is K3 prep_win 0 python3 "$P" win "$V/rb_smp.txt" "$V/rb_win.txt" "$V/win"
rc_is K3 prep_basic 0 python3 "$P" gen basic "$V/basic" --raw "$ref/vectors/dl_mix/r0_rxin_i12.txt" --nraw 6000 --nwin 500 --seed 11
rc_is K3 prep_rt 0 python3 "$P" gen rt "$V/rt" --raw "$ref/vectors/dl_mcs6/r0_rxin_i12.txt" --nraw 6000 --nwin 500 --seed 12
rc_is K11 prep_ext 0 python3 "$P" gen ext "$V/ext" --raw "$ref/vectors/dl_mcs3/r0_rxin_i12.txt" --nraw 6000 --nwin 500 --seed 13
# Kurzsaetze fuer Negativproben und Mutationstest
rc_is K9 prep_sbasic 0 python3 "$P" gen basic "$V/sbasic" --raw "$ref/vectors/dl_mcs6/r0_rxin_i12.txt" --nraw 600 --nwin 280 --seed 5
rc_is K10 prep_srt 0 python3 "$P" gen rt "$V/srt" --raw "$ref/vectors/dl_mcs6/r0_rxin_i12.txt" --nraw 600 --nwin 280 --seed 5
rc_is K10 prep_sext 0 python3 "$P" gen ext "$V/sext" --raw "$ref/vectors/dl_mcs6/r0_rxin_i12.txt" --nraw 600 --nwin 280 --seed 5
sha256sum "$M/nco.py" "$M/ringbuf.py" "$M/fft64.py" "$M/rx_frontend.py" 2>/dev/null | sed "s|$fpga/||" >"$B/model_sha256.txt"

# ---------------------------------------------------------------- K2/K4/K5 Abdeckung der Saetze
NM=$V/nco.meta
ge K1 nco_faelle "$NM" N 60000
ge K1 nco_mix_down_faelle "$NM" N_MIX 20000
ge K1 nco_mix_up_faelle "$NM" N_UP 20000
ge K1 nco_saettigung_faelle "$NM" N_SAT 1
ge K1 nco_phase_laden_ohne_abtastwert "$NM" N_PRE 1000
ge K2 index_faelle "$NM" N_IDX 20000
eq K2 index_formel_gegen_model_abweichungen "$NM" N_IDX_FORMULA_BAD 0
eq K2 index_alle_1024_werte "$NM" N_IDX_DISTINCT 1024
ge K2 voller_umlauf_positives_frequenzwort "$NM" N_REC_POS_FULL 1
ge K2 voller_umlauf_negatives_frequenzwort "$NM" N_REC_NEG_FULL 1
ge K2 negative_frequenzworte_datensaetze "$NM" N_REC_NEG 5
ge K2 phasenumlauf_aufwaerts "$NM" N_WRAP_UP 1
ge K2 phasenumlauf_abwaerts "$NM" N_WRAP_DOWN 1
ge K2 umschaltpunkte "$NM" N_EDGE 3072
for s in win basic; do
    ge K4 ${s}_fenster "$V/$s.meta" N_JOB 400
    ge K4 ${s}_ueberlauf_8bit_adresse "$V/$s.meta" N_ADDR_WRAP 50
    ge K4 ${s}_umlauf_32bit_index "$V/$s.meta" N_T32_WRAP 1
    ge K4 ${s}_rand_aeltestes_fenster "$V/$s.meta" N_EDGE_OLD 20
    ge K4 ${s}_rand_juengstes_fenster "$V/$s.meta" N_EDGE_NEW 20
done
ge K4 basic_ungueltige_fenster "$V/basic.meta" N_INVALID 100
ge K4 basic_ohne_mischen "$V/basic.meta" N_NOMIX 50
ge K4 basic_rohausgabe_ohne_fft "$V/basic.meta" N_RAW 50
ge K4 basic_mehrere_fenster_je_abtastwert "$V/basic.meta" N_SAME_JW 10
ge K5 basic_energie_null "$V/basic.meta" N_E_ZERO 1
ge K5 basic_energie_vollausschlag_2^37 "$V/basic.meta" N_E_MAX 1
eq K5 basic_energie_maximum "$V/basic.meta" E_MAX 137438953472
ge K11 ext_fenster "$V/ext.meta" N_JOB 400
ge K11 ext_blockexponent "$V/ext.meta" N_NORM 200
eq K11 ext_exponent_min "$V/ext.meta" EXP_MIN 0
eq K11 ext_exponent_max "$V/ext.meta" EXP_MAX 14
ge K11 ext_mix_from "$V/ext.meta" N_FROM 100
ge K11 ext_mix_from_im_fenster "$V/ext.meta" N_FROM_INSIDE 30
ge K3 rt_fenster "$V/rt.meta" N_JOB 400
ge K3 rt_auftraege_auf_folgeabtastwerten "$V/rt.meta" N_CONSEC 50

# ---------------------------------------------------------------- Kompilate
ROMP="\"$R/rom/sin1024.hex\""
TWP="\"$R/rom/twiddle64.hex\""
ivl() { iverilog -g2001 -Wall -o "$@"; }
ivl_nco() {  # <vvp> <n>
    ivl "$1" "-Ptb_ap19_nco.N=$2" "-Ptb_ap19_nco.ROM_FILE=$ROMP" "$here/tb_ap19_nco.v" "$R/hnap_nco.v" "$CMPV"
}
ivl_load() { # <vvp> <meta>
    ivl "$1" "-Ptb_ap19_load.NSMP=$(kv "$2" NSMP)" "-Ptb_ap19_load.NJOB=$(kv "$2" N_JOB)" \
        "-Ptb_ap19_load.NLD=$(kv "$2" N_LD)" "-Ptb_ap19_load.NFO=$(kv "$2" N_FO)" \
        "-Ptb_ap19_load.ROM_FILE=$ROMP" "-Ptb_ap19_load.TW_FILE=$TWP" \
        "$here/tb_ap19_load.v" "$R/hnap_rx_load.v" "$R/hnap_rx_ringbuf.v" "$R/hnap_nco.v" "$R/hnap_fft64.v" "$CMPV" "$STBV"
}
rc_is K1 iverilog_nco 0 ivl_nco "$B/nco.vvp" "$(kv "$NM" N)"
rc_is K9 iverilog_nco_neg 0 ivl_nco "$B/nco_neg.vvp" 3000
for s in win basic rt; do rc_is K3 iverilog_$s 0 ivl_load "$B/$s.vvp" "$V/$s.meta"; done
rc_is K11 iverilog_ext 0 ivl_load "$B/ext.vvp" "$V/ext.meta"
rc_is K9 iverilog_sbasic 0 ivl_load "$B/sbasic.vvp" "$V/sbasic.meta"
rc_is K9 neg_dateien 0 python3 "$here/ap19_neg.py" "$V" "$B/neg"

# ---------------------------------------------------------------- Simulationen (parallel)
# nsim <name> <vvp> <stim> <exp> <hs_mode> <rst_every>
nsim() {
    bg "$1" vvp -n "$2" "+stim_hex=$3" "+cmp_exp=$4" "+cmp_rpt=$B/sim/$1.cmp.rpt" \
        "+out_hex=$B/sim/$1.out.hex" "+tb_rpt=$B/sim/$1.tb.rpt" "+hs_mode=$5" "+rst_every=$6"
}
# lsim <name> <vvp> <meta> <smp> <job> <ld> <fo> <rs> <strobe_mode> <gate> <rst_every>
lsim() {
    bg "$1" vvp -n "$2" "+smp_hex=$4" "+job_hex=$5" "+ld_exp=$6" "+fo_exp=$7" "+rs_exp=$8" \
        "+ld_rpt=$B/sim/$1.ld.rpt" "+fo_rpt=$B/sim/$1.fo.rpt" "+rs_rpt=$B/sim/$1.rs.rpt" \
        "+out_pre=$B/sim/$1" "+tb_rpt=$B/sim/$1.tb.rpt" "+t0=$(kv "$3" T0_HEX)" \
        "+hnap_strobe_mode=$9" "+gate=${10}" "+rst_every=${11}"
}
# fsim <name> <satz> <strobe_mode> <gate> <rst_every>: unverfaelschter Satz
fsim() {
    lsim "$1" "$B/$2.vvp" "$V/$2.meta" "$V/$2.smp.hex" "$V/$2.job.hex" "$V/$2.ld.exp.hex" "$V/$2.fo.exp.hex" \
        "$V/$2.rs.exp.hex" "$3" "$4" "$5"
}
# die langen Laeufe (390/391) zuerst
fsim basic_m1 basic 1 1 0
fsim ext_m1 ext 1 1 0
fsim rt_m1 rt 1 0 0
fsim win_m1 win 1 1 0
fsim ext_m1_rst ext 1 1 7
fsim basic_m0 basic 0 1 0
fsim basic_m0_rst basic 0 1 5
fsim ext_m0 ext 0 1 0
fsim rt_m0 rt 0 0 0
fsim win_m0 win 0 1 0
nsim nco_hs0 "$B/nco.vvp" "$V/nco.stim.hex" "$V/nco.exp.hex" 0 0
nsim nco_hs1 "$B/nco.vvp" "$V/nco.stim.hex" "$V/nco.exp.hex" 1 0
nsim nco_hs1_rst "$B/nco.vvp" "$V/nco.stim.hex" "$V/nco.exp.hex" 1 97
# Negativproben
N=$B/neg
nsim neg_nco_ok       "$B/nco_neg.vvp" "$N/nco.stim.hex"          "$N/nco.exp.hex"         0 0
nsim neg_nco_exp_y    "$B/nco_neg.vvp" "$N/nco.stim.hex"          "$N/nco_exp_y.exp.hex"   0 0
nsim neg_nco_exp_idx  "$B/nco_neg.vvp" "$N/nco.stim.hex"          "$N/nco_exp_idx.exp.hex" 0 0
nsim neg_nco_stim_dth "$B/nco_neg.vvp" "$N/nco_stim_dth.stim.hex" "$N/nco.exp.hex"         0 0
nsim neg_nco_exp_kurz "$B/nco_neg.vvp" "$N/nco.stim.hex"          "$N/nco_short.exp.hex"   0 0
SB=$V/sbasic
# neg <name> <smp> <job> <ld> <fo> <rs>
neg() { lsim "$1" "$B/sbasic.vvp" "$SB.meta" "$2" "$3" "$4" "$5" "$6" 0 1 0; }
neg neg_ld_ok        "$SB.smp.hex"        "$SB.job.hex"         "$SB.ld.exp.hex"        "$SB.fo.exp.hex"        "$SB.rs.exp.hex"
neg neg_ld_exp_bit   "$SB.smp.hex"        "$SB.job.hex"         "$N/ld_bit.ld.exp.hex"  "$SB.fo.exp.hex"        "$SB.rs.exp.hex"
neg neg_fo_exp_bit   "$SB.smp.hex"        "$SB.job.hex"         "$SB.ld.exp.hex"        "$N/fo_bit.fo.exp.hex"  "$SB.rs.exp.hex"
neg neg_rs_energie   "$SB.smp.hex"        "$SB.job.hex"         "$SB.ld.exp.hex"        "$SB.fo.exp.hex"        "$N/rs_energy.rs.exp.hex"
neg neg_rs_ok_flag   "$SB.smp.hex"        "$SB.job.hex"         "$SB.ld.exp.hex"        "$SB.fo.exp.hex"        "$N/rs_ok.rs.exp.hex"
neg neg_rs_theta     "$SB.smp.hex"        "$SB.job.hex"         "$SB.ld.exp.hex"        "$SB.fo.exp.hex"        "$N/rs_theta.rs.exp.hex"
neg neg_smp_bit      "$N/smp_bit.smp.hex" "$SB.job.hex"         "$SB.ld.exp.hex"        "$SB.fo.exp.hex"        "$SB.rs.exp.hex"
neg neg_job_end      "$SB.smp.hex"        "$N/job_end.job.hex"  "$SB.ld.exp.hex"        "$SB.fo.exp.hex"        "$SB.rs.exp.hex"
neg neg_job_nref     "$SB.smp.hex"        "$N/job_nref.job.hex" "$SB.ld.exp.hex"        "$SB.fo.exp.hex"        "$SB.rs.exp.hex"
wait

# ---------------------------------------------------------------- K1/K2 NCO
bg_rc K1 nco_hs0 0; cmp_pass K1 nco_hs0 cmp
CK=$here/ap19_check.py
rc_is K2 dut_index_gegen_formel 0 python3 "$CK" nco_idx "$B/sim/nco_hs0.out.hex" "$R/rom/sin1024.hex" "$B/meas_nco_idx.txt"
ge K2 dut_index_faelle "$B/meas_nco_idx.txt" N 60000
eq K2 dut_index_abweichungen "$B/meas_nco_idx.txt" BAD_IDX 0
eq K2 dut_sinus_gegen_rom_abweichungen "$B/meas_nco_idx.txt" BAD_SIN 0
eq K2 dut_cosinus_gegen_rom_abweichungen "$B/meas_nco_idx.txt" BAD_COS 0
eq K2 dut_index_alle_1024_werte "$B/meas_nco_idx.txt" IDX_DISTINCT 1024

# ---------------------------------------------------------------- K3 Lader Ebene B
for s in win_m0 basic_m0 rt_m0; do
    bg_rc K3 $s 0
    for st in ld fo rs; do cmp_pass K3 $s $st; done
done

# ---------------------------------------------------------------- K5 Energie, unabhaengig nachgerechnet
for s in win basic ext; do
    rc_is K5 energie_${s}_unabhaengig 0 python3 "$CK" energy "$V/$s.smp.hex" "$V/$s.job.hex" "$B/sim/${s}_m0.rs.hex" \
        "$(kv "$V/$s.meta" T0_HEX)" "$B/meas_energy_$s.txt"
    eq K5 energie_${s}_abweichungen "$B/meas_energy_$s.txt" BAD_E 0
done
ge K5 energie_vollausschlag_am_dut "$B/meas_energy_basic.txt" N_E_FULL 1
ge K5 energie_null_am_dut "$B/meas_energy_basic.txt" N_E_ZERO 1

# ---------------------------------------------------------------- K7 Strobe-Vertrag, Handshake, Reset
for s in win_m1 basic_m1 rt_m1 basic_m0_rst; do
    bg_rc K7 $s 0
    for st in ld fo rs; do cmp_pass K7 $s $st; done
done
for s in win basic rt; do
    for st in ld fo rs; do same K7 ${s}_128_gleich_390_$st "$B/sim/${s}_m0.$st.hex" "$B/sim/${s}_m1.$st.hex"; done
done
for st in ld fo rs; do same K7 basic_reset_gleich_$st "$B/sim/basic_m0.$st.hex" "$B/sim/basic_m0_rst.$st.hex"; done
ge K7 basic_resets_mitten_im_auftrag "$B/sim/basic_m0_rst.tb.rpt" N_RESET 100
eq K7 rt_strobe_128 "$B/sim/rt_m0.tb.rpt" CPS_MIN 128
eq K7 rt_strobe_390 "$B/sim/rt_m1.tb.rpt" CPS_MIN 390
eq K7 rt_strobe_391 "$B/sim/rt_m1.tb.rpt" CPS_MAX 391
ge K7 rt_strobes_waehrend_kopierphase "$B/sim/rt_m0.tb.rpt" N_STB_IN_COPY 1
for s in nco_hs1 nco_hs1_rst; do bg_rc K7 $s 0; cmp_pass K7 $s cmp; done
same K7 nco_raster_identisch "$B/sim/nco_hs0.out.hex" "$B/sim/nco_hs1.out.hex"
same K7 nco_reset_identisch "$B/sim/nco_hs0.out.hex" "$B/sim/nco_hs1_rst.out.hex"
set -- $(cat "$B/sim/nco_hs1_rst.tb.rpt" 2>/dev/null)
ok=0; [ "${5:-0}" -ge 100 ] && ok=1
record K7 nco_resets_mitten_in_rechnung $ok "resets=${5:-0}"

# ---------------------------------------------------------------- K8 Taktzahlen / Budget
for s in nco_hs0 nco_hs1; do
    set -- $(cat "$B/sim/$s.tb.rpt" 2>/dev/null)
    ok=0; [ "${1:-x}" = 7 ] && [ "${2:-y}" = 7 ] && ok=1
    record K8 latenz_${s} $ok "min=${1:-?},max=${2:-?}(soll:7)"
done
set -- $(cat "$B/sim/nco_hs0.tb.rpt" 2>/dev/null)
ok=0; [ "${6:-x}" = 6 ] && ok=1
record K8 nco_takte_je_abtastwert $ok "abstand_min=${6:-?}(soll:6)"
for s in win_m0 win_m1 basic_m0 basic_m1 rt_m0 rt_m1 ext_m0 ext_m1; do
    eq K8 ${s}_auftrag_takte_min "$B/sim/$s.tb.rpt" JOB_CLK_MIN 454
    eq K8 ${s}_auftrag_takte_max "$B/sim/$s.tb.rpt" JOB_CLK_MAX 454
    # Lader + FFT je Fenster muss in ein Symbol passen: 68 Abtastwerte x CPS_MIN 128 = 8704 Takte
    le K8 ${s}_lader_plus_fft_takte "$B/sim/$s.tb.rpt" TOT_CLK_MAX 8704
done
# Echtzeit: kein Fenster geht verloren (res_ok = 1 ist Teil des Vergleichs); Rueckstau in Abtastwerten
le K8 rt_m0_rueckstau_abtastwerte "$B/sim/rt_m0.tb.rpt" QWAIT_MAX_SMP 128
le K8 rt_m1_rueckstau_abtastwerte "$B/sim/rt_m1.tb.rpt" QWAIT_MAX_SMP 128
eq K8 rt_ungueltige_fenster "$V/rt.meta" N_INVALID 0

# ---------------------------------------------------------------- K9 Negativproben
bg_rc K9 neg_nco_ok 0
for s in neg_nco_exp_y neg_nco_exp_idx neg_nco_stim_dth neg_nco_exp_kurz; do bg_rc K9 $s nz; done
bg_rc K9 neg_ld_ok 0
for s in neg_ld_exp_bit neg_fo_exp_bit neg_rs_energie neg_rs_ok_flag neg_rs_theta neg_smp_bit neg_job_end neg_job_nref; do
    bg_rc K9 $s nz
done
# die unabhaengige Nachrechnung muss einen Fehler ebenfalls melden
python3 - "$B/sim/basic_m0.rs.hex" "$B/neg/rs_dut_bad.hex" <<'PYEOF'
import sys
l = open(sys.argv[1]).read().split()
l[7] = '%020x' % (int(l[7], 16) ^ (1 << 32))
open(sys.argv[2], 'w').write('\n'.join(l) + '\n')
PYEOF
rc_is K9 neg_energie_nachrechnung nz python3 "$CK" energy "$V/basic.smp.hex" "$V/basic.job.hex" "$B/neg/rs_dut_bad.hex" \
    "$(kv "$V/basic.meta" T0_HEX)" "$B/neg/meas_energy_bad.txt"
python3 - "$B/sim/nco_hs0.out.hex" "$B/neg/nco_dut_bad.hex" <<'PYEOF'
import sys
l = open(sys.argv[1]).read().split()
l[123] = '%027x' % (int(l[123], 16) ^ (1 << 64))
open(sys.argv[2], 'w').write('\n'.join(l) + '\n')
PYEOF
rc_is K9 neg_index_nachrechnung nz python3 "$CK" nco_idx "$B/neg/nco_dut_bad.hex" "$R/rom/sin1024.hex" "$B/neg/meas_idx_bad.txt"

# ---------------------------------------------------------------- K11 Ergaenzungen gegen AP-M3
for s in ext_m0 ext_m1 ext_m1_rst; do
    bg_rc K11 $s 0
    for st in ld fo rs; do cmp_pass K11 $s $st; done
done
for st in ld fo rs; do
    same K11 ext_128_gleich_390_$st "$B/sim/ext_m0.$st.hex" "$B/sim/ext_m1.$st.hex"
    same K11 ext_reset_gleich_$st "$B/sim/ext_m0.$st.hex" "$B/sim/ext_m1_rst.$st.hex"
done
ge K11 ext_resets_mitten_im_auftrag "$B/sim/ext_m1_rst.tb.rpt" N_RESET 100

# ---------------------------------------------------------------- K10 Mutationstest
rc_is K10 mutationstest 0 python3 "$here/ap19_mut.py" "$fpga" "$B/mut" "$V" "$B/meas_mut.txt" "$JOBS"
eq K10 unveraendertes_rtl_besteht "$B/meas_mut.txt" BASE_OK 1
ge K10 mutationen "$B/meas_mut.txt" N_MUT 30
eq K10 mutationen_unerkannt "$B/meas_mut.txt" N_SURVIVED 0
eq K10 mutationen_fehler "$B/meas_mut.txt" N_ERROR 0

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
python3 "$here/ap19_report.py" "$B" "$here/RESULT.md" >"$B/log/report.log" 2>&1 || { echo "RESULT.md nicht geschrieben"; total_fail=$((total_fail + 1)); }
if [ $total_fail -eq 0 ]; then
    echo "HNAP_TB_RESULT ap19 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap19 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
