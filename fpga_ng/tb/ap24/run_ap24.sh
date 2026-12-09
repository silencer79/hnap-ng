#!/usr/bin/env bash
# run_ap24.sh - Abnahme AP-24 (PLAN §3 "AP-24": rtl/hnap_sync.v). Aufruf: "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  Vektorbestand REF/vectors (238) und REF/vectors_ext unveraendert (PLAN §1 Regel 7)
#   K1  drei Werkzeugstufen (iverilog, verilator, xvlog) fuer hnap_sync.v; Testbench mit --tb (Regel 4)
#   K2  Ebene B exakt gegen model/hnap_fxp in allen Laeufen: Zustandsfolge, Detektionsindex t0, tau, cfo,
#       rssi_e, Akquisitionsindex, Mantissen/Exponenten/Phasen/dtheta je Auswertung, S1-Fenster (PLAN AP-24)
#   K3  digitale Stille -> keine Detektion
#   K4  16 S1-Fehlversuche -> Reset und Neusuche, erste SEEK-Auswertung danach nach 32 Abtastwerten, dann 64er-Raster
#   K5  Re-Sync-Fenster UE (erste Auswertung beim naechsten Abtastwert, CFO-Filter) und RA-Fenster BS
#   K6  Budget-Assertion: jedes Fenster beim Laden noch im Ring (res_ok), Akquisition vor dem Abtastwert s + 68,
#       kein FFT-Ueberlauf, Protokoll der Client-Ports (Regel 6, PLAN AP-24 [Stufe 1])
#   K7  Strobe-Vertrag: 128 Takte fest und 390/391 im Wechsel liefern identische Ausgaben (Regel 5)
#   K8  Sonderregel tau' bei +pi (phase = -2^17, Im >= 0 -> +16) mit Fehlerinjektion im CORDIC-Ergebnis
#   K9  Negativproben: verfaelschte Erwartung/Stimulus/Schwelle, Budget-Verletzung -> erkannt
#   K10 Mutationstest: jede Mutation von hnap_sync.v wird erkannt
#   K11 Gegenprobe mit iverilog (Kurzsaetze identisch zu Verilator und Model)
#   K12 Abdeckung der Saetze (Zaehler aus dem Model)
# Jede Einzelpruefung schreibt "<Kriterium> <PASS|FAIL> <Name> <Messwert>" nach build/checks.txt.
# Bewertet werden nur Exit-Codes, Dateivergleiche (cmp) und Zahlen aus KEY=VALUE-Dateien.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
LINT=$fpga/tools/lint.sh
B=$here/build
JOBS=${AP24_JOBS:-20}
export PYTHONDONTWRITEBYTECODE=1

case "$B" in
    */tb/ap24/build) ;;
    *) echo "run_ap24.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
mkdir -p "$B" || exit 99
find "$B" -mindepth 1 -maxdepth 1 ! -name synth -exec rm -rf -- {} +
mkdir -p "$B/log" "$B/vec" "$B/sim" "$B/neg" "$B/mut" "$B/ivl" || exit 99
: >"$B/checks.txt"
T_START=$(date +%s)

KS="K0 K1 K2 K3 K4 K5 K6 K7 K8 K9 K10 K11 K12"
declare -A kfail kcnt
for k in $KS; do kfail[$k]=0; kcnt[$k]=0; done

record() {   # <K> <name> <ok:0|1> <messwert>
    kcnt[$1]=$((${kcnt[$1]} + 1))
    if [ "$3" -eq 1 ]; then
        echo "$1 PASS $2 $4" >>"$B/checks.txt"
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
bg() {       # <name> <kommando...>   Hintergrundlauf, Exit-Code nach build/sim/<name>.rc
    local name=$1
    shift
    while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done
    ( "$@" >"$B/log/$name.log" 2>&1; echo $? >"$B/sim/$name.rc" ) &
}
rcf() { cat "$B/sim/$1.rc" 2>/dev/null || echo 999; }

# ---------------------------------------------------------------- K0 Vektorbestand
( cd "$ref/vectors" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256_vectors.log" 2>&1
rc=$?; n_sum=$(wc -l <"$ref/vectors/SHA256SUMS")
ok=0; [ $rc -eq 0 ] && [ "$n_sum" -eq 238 ] && ok=1
record K0 sha256_vectors_238 $ok "rc=$rc,eintraege=$n_sum"
( cd "$ref/vectors_ext" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256_vectors_ext.log" 2>&1
rc=$?; n_sum=$(wc -l <"$ref/vectors_ext/SHA256SUMS")
ok=0; [ $rc -eq 0 ] && [ "$n_sum" -ge 538 ] && ok=1
record K0 sha256_vectors_ext $ok "rc=$rc,eintraege=$n_sum"

# ---------------------------------------------------------------- K1 Lint
R=$fpga/rtl
STBV=$fpga/tb/common/hnap_tb_strobe.v
DEPS="$R/hnap_rx_ringbuf.v $R/hnap_rx_load.v $R/hnap_nco.v $R/hnap_fft64.v $R/hnap_cordic.v"
rc_is K1 lint_hnap_sync 0 "$LINT" "$R/hnap_sync.v"
# shellcheck disable=SC2086
rc_is K1 lint_tb_ap24 0 "$LINT" --tb -t tb_ap24 "$here/tb_ap24.v" "$R/hnap_sync.v" $DEPS "$STBV"

# ---------------------------------------------------------------- Saetze erzeugen (Model, Ebene B)
V=$B/vec
G=$here/ap24_gen.py
X0=$ref/vectors_ext/synctest/x0_rxin_i12.txt
SETS=""          # Name[:pi]
add() { SETS="$SETS $1"; }
gen() {          # <name> <args...>
    local name=$1
    shift
    bg "gen_$name" python3 "$G" "$@"
}
for s in dl_mcs0 dl_mcs1 dl_mcs2 dl_mcs3 dl_mcs4 dl_mcs5 dl_mcs6 dl_mix; do
    gen ue_$s ue "$ref/vectors/$s/r0_rxin_i12.txt" "$V/ue_$s"; add ue_$s
done
for s in dlch_mix dlch_mcs0_cfop dlch_mcs0_cfon dlch_mcs1_cfop dlch_mcs1_cfon dlch_mcs2_cfop dlch_mcs2_cfon \
         dlch_mcs3_cfop dlch_mcs3_cfon dlch_mcs4_cfop dlch_mcs4_cfon dlch_mcs5_cfop dlch_mcs5_cfon \
         dlch_mcs6_cfop dlch_mcs6_cfon; do
    gen ue_$s ue "$ref/vectors_ext/$s/r0_rxin_i12.txt" "$V/ue_$s"; add ue_$s
done
for s in loop_mcs0_ext loop_mcs0_ta loop_mcs6_ch loop_mcs6_ext; do
    gen ue_a0_$s ue "$ref/vectors_ext/$s/a0_ue_rxin_i12.txt" "$V/ue_a0_$s"; add ue_a0_$s
done
for s in loop_mcs0 loop_mcs6; do
    gen bs_$s bs "$ref/vectors/$s/b0_bs_rxin_i12.txt" "$V/bs_$s"; add bs_$s
done
for s in loop_mcs0_ext loop_mcs0_ta loop_mcs6_ch loop_mcs6_ext; do
    gen bs_$s bs "$ref/vectors_ext/$s/b0_bs_rxin_i12.txt" "$V/bs_$s"; add bs_$s
done
# synctest: alle 1054 Laeufe bei Nennpegel, -32,6 dB (x 3/128) und -60,2 dB (x 1/1024), in Stuecken zu 62
ST_LEVELS="n:1:0 m:3:7 l:1:10"
for lv in $ST_LEVELS; do
    IFS=: read -r tag num sh <<<"$lv"
    lo=0
    while [ $lo -lt 1054 ]; do
        hi=$((lo + 62)); [ $hi -gt 1054 ] && hi=1054
        nm=$(printf 'st%s_%04d' "$tag" "$lo")
        gen $nm synctest "$X0" $lo $hi "$V/$nm" --scale "$num" "$sh"; add $nm
        lo=$hi
    done
done
# Fehlerinjektion +pi (je Variante ein Stueck)
for r in 0:124 330:454 660:784 990:1054; do
    IFS=: read -r lo hi <<<"$r"
    nm=$(printf 'pi_%04d' "$lo")
    gen $nm synctest "$X0" $lo $hi "$V/$nm" --pi; add $nm:pi
done
# Umlauf des 32-bit-Abtastindex
W32=4294967296
gen wrap_ue ue "$ref/vectors/dl_mcs0/r0_rxin_i12.txt" "$V/wrap_ue" --t0 $((W32 - 1000)); add wrap_ue
gen wrap_bs bs "$ref/vectors/loop_mcs0/b0_bs_rxin_i12.txt" "$V/wrap_bs" --t0 $((W32 - 38580)); add wrap_bs
gen wrap_st synctest "$X0" 600 662 "$V/wrap_st" --t0 $((W32 - 500)); add wrap_st
gen wrap_pi synctest "$X0" 1000 1030 "$V/wrap_pi" --t0 $((W32 - 700)) --pi; add wrap_pi:pi
# eigene Saetze
gen silence0 silence0 "$V/silence0"; add silence0
gen silence silence "$V/silence"; add silence
gen ctl ctl "$X0" "$V/ctl"; add ctl
for sd in 1 2 3 4; do gen stress$sd stress $sd "$X0" "$V/stress$sd"; add stress$sd; done
# Kurzsaetze fuer Mutationstest und Negativproben
gen m_st synctest "$X0" 0 40 "$V/m_st"
gen m_v3 synctest "$X0" 990 1010 "$V/m_v3"
gen m_pi synctest "$X0" 990 1054 "$V/m_pi" --pi
gen m_lv synctest "$X0" 330 360 "$V/m_lv" --scale 1 10
gen m_wr synctest "$X0" 0 30 "$V/m_wr" --t0 $((W32 - 500))
gen m_bs bs "$ref/vectors/loop_mcs0/b0_bs_rxin_i12.txt" "$V/m_bs" --nmax 1100
# Kurzsaetze fuer die iverilog-Gegenprobe
gen i_v3 synctest "$X0" 990 994 "$V/i_v3" --pi
gen i_wr synctest "$X0" 0 6 "$V/i_wr" --t0 $((W32 - 500))
wait
for s in $SETS m_st m_v3 m_pi m_lv m_wr m_bs i_v3 i_wr; do
    n=${s%%:*}
    r=$(rcf "gen_$n")
    record K2 "erzeugt_$n" $([ "$r" = 0 ] && [ -s "$V/$n.exp" ] && echo 1 || echo 0) "rc=$r"
done
sha256sum "$fpga"/model/hnap_fxp/{sync,rx_frontend,rx_top,cordic,nco,fft64,ringbuf,chest,eq_track,rx_backend}.py \
    "$R/hnap_sync.v" 2>/dev/null | sed "s|$fpga/||" >"$B/model_sha256.txt"

# ---------------------------------------------------------------- Kompilate
ROM=$R/rom
VL=$B/vl
# shellcheck disable=SC2086
rc_is K2 verilator_build 0 verilator --binary --timing -O3 -Wno-fatal -Wno-lint -Wno-style --top-module tb_ap24 \
    -Mdir "$VL" -o tb_ap24 -GS0_FILE="\"$ROM/s0_sign.hex\"" -GS1_FILE="\"$ROM/s1_sign.hex\"" \
    -GW_FILE="\"$ROM/s0_weight.hex\"" -GSIN_FILE="\"$ROM/sin1024.hex\"" -GTW_FILE="\"$ROM/twiddle64.hex\"" \
    "$here/tb_ap24.v" "$R/hnap_sync.v" $DEPS "$STBV"
TB=$VL/tb_ap24

# ---------------------------------------------------------------- Laeufe (beide Raster)
simrun() {   # <name> <mode> <pi>
    "$TB" +stim="$V/$1.stim" +out="$B/sim/$1.m$2.out" +stat="$B/sim/$1.m$2.stat" +hnap_strobe_mode="$2" +pi="$3"
}
for s in $SETS; do
    n=${s%%:*}; p=0; [ "${s#*:}" = pi ] && p=1
    for m in 0 1; do bg "sim_${n}_m$m" simrun "$n" $m $p; done
done
wait

# ---------------------------------------------------------------- K2, K6, K7 je Satz
for s in $SETS; do
    n=${s%%:*}
    for m in 0 1; do
        r=$(rcf "sim_${n}_m$m")
        st=$B/sim/$n.m$m.stat
        ok=0; [ "$r" = 0 ] && [ "$(kv "$st" DONE)" = 1 ] && ok=1
        record K6 "lauf_${n}_m$m" $ok "rc=$r,JOB_NOT_OK=$(kv "$st" JOB_NOT_OK),ACQ_LATE=$(kv "$st" ACQ_LATE),WIN_ERR=$(kv "$st" WIN_ERR),FFT_OVF=$(kv "$st" FFT_OVF),PROTO_ERR=$(kv "$st" PROTO_ERR),MAX_ACQ_LAG_SMP=$(kv "$st" MAX_ACQ_LAG_SMP)"
        ok=0; [ -s "$V/$n.exp" ] && cmp -s "$V/$n.exp" "$B/sim/$n.m$m.out" && ok=1
        record K2 "ebene_b_${n}_m$m" $ok "zeilen=$(wc -l <"$V/$n.exp"),cmp=$ok"
        ok=0; [ "$(kv "$st" SAMPLES)" = "$(kv "$V/$n.info" SAMPLES)" ] && ok=1
        record K2 "abtastwerte_${n}_m$m" $ok "tb=$(kv "$st" SAMPLES),model=$(kv "$V/$n.info" SAMPLES)"
    done
    ok=0; [ -s "$B/sim/$n.m0.out" ] && cmp -s "$B/sim/$n.m0.out" "$B/sim/$n.m1.out" && ok=1
    record K7 "raster_128_gleich_390_${n}" $ok "cmp=$ok"
done
python3 "$here/ap24_sum.py" "$V" "$B/sim" $SETS >"$B/summary.txt" 2>"$B/log/summary.err"
record K6 summe_budget $([ $? = 0 ] && echo 1 || echo 0) "$(grep -E '^(TOTAL_JOB_NOT_OK|TOTAL_ACQ_LATE|TOTAL_PROTO_ERR)=' "$B/summary.txt" | tr '\n' ',')"

# ---------------------------------------------------------------- K3 digitale Stille
C=$here/ap24_check.py
rc_is K3 stille_nur_seek_e0 0 python3 "$C" silence "$V/silence0.exp"
cp "$B/log/stille_nur_seek_e0.log" "$B/stille.kv"
ge K3 stille_seek_auswertungen "$B/stille.kv" SEEK_E0 150
eq K3 stille_detektionen "$B/stille.kv" DETECT 0
for n in silence0 bs_loop_mcs0 bs_loop_mcs6; do
    ok=0; cmp -s "$V/$n.exp" "$B/sim/$n.m0.out" && cmp -s "$V/$n.exp" "$B/sim/$n.m1.out" && ok=1
    record K3 "rtl_gleich_model_$n" $ok "seek_e0=$(kv "$V/$n.info" SEEK_E0),detect=$(kv "$V/$n.info" DETECT)"
done

# ---------------------------------------------------------------- K4 16 Fehlversuche
rc_is K4 raster_nach_reset 0 python3 "$C" raster "$V"/st*.exp "$V"/pi_*.exp "$V"/stress*.exp "$V"/ctl.exp "$V"/wrap_*.exp
cp "$B/log/raster_nach_reset.log" "$B/raster.kv"
ge K4 resets_nach_16_versuchen "$B/raster.kv" RESETS 64
eq K4 naechste_auswertung_plus_32 "$B/raster.kv" NEXT32 "$(kv "$B/raster.kv" RESETS)"
ge K4 danach_64er_raster "$B/raster.kv" THEN64 64
cat "$V"/stn_*.info | awk -F= '$1=="V3_RUNS"{r+=$2} $1=="V3_RESET_RUNS"{x+=$2} END{print "V3_RUNS=" r; print "V3_RESET_RUNS=" x}' >"$B/v3.kv"
eq K4 synctest_variante3_laeufe "$B/v3.kv" V3_RUNS 64
eq K4 synctest_variante3_mit_reset "$B/v3.kv" V3_RESET_RUNS 64

# ---------------------------------------------------------------- K5 Re-Sync UE / RA-Fenster BS
: >"$B/ue.kv"; : >"$B/bs.kv"
for s in $SETS; do
    n=${s%%:*}
    case $n in
        ue_*|wrap_ue)
            rc_is K5 "resync_$n" 0 python3 "$C" ue "$V/$n.stim" "$V/$n.exp"
            sed "s/^/$n./" "$B/log/resync_$n.log" >>"$B/ue.kv" ;;
        bs_*|wrap_bs)
            rc_is K5 "rafenster_$n" 0 python3 "$C" bs "$V/$n.stim" "$V/$n.exp"
            sed "s/^/$n./" "$B/log/rafenster_$n.log" >>"$B/bs.kv" ;;
    esac
done
python3 - "$B/ue.kv" "$B/bs.kv" >"$B/k5.kv" <<'EOF'
import sys
tot = {}
for fn in sys.argv[1:]:
    for l in open(fn):
        k, v = l.strip().split('=')
        key = k.split('.', 1)[1]
        tot[fn.split('/')[-1][:2] + '_' + key] = tot.get(fn.split('/')[-1][:2] + '_' + key, 0) + int(v)
for k in sorted(tot):
    print('%s=%d' % (k.upper(), tot[k]))
EOF
ge K5 ue_resync_gesamt "$B/k5.kv" UE_RESYNC 50
eq K5 ue_resync_erste_auswertung_naechster_abtastwert "$B/k5.kv" UE_RESYNC_FIRST_OK "$(kv "$B/k5.kv" UE_RESYNC)"
eq K5 ue_cfo_filter "$B/k5.kv" UE_FILT_OK "$(kv "$B/k5.kv" UE_RESYNC)"
ge K5 bs_ra_fenster "$B/k5.kv" BS_WINDOWS 30
ge K5 bs_ra_fenster_mit_akquisition "$B/k5.kv" BS_WIN_ACQ 6
eq K5 bs_ereignisse_ausserhalb "$B/k5.kv" BS_EV_OUTSIDE 0
eq K5 bs_fenster_ohne_akquisition_bis_grenze "$B/k5.kv" BS_WIN_LAST_AT_LIM "$(kv "$B/k5.kv" BS_WIN_NOACQ)"

# ---------------------------------------------------------------- K8 Sonderregel +pi
python3 - "$V" >"$B/pi.kv" <<'EOF'
import sys, glob, os
t = dict(PI_SETS=0, TAU_PI=0, TAU_MPI=0, TAU_PI_NATUR=0)
for fn in glob.glob(os.path.join(sys.argv[1], '*.info')):
    d = dict(l.strip().split('=') for l in open(fn))
    b = os.path.basename(fn)
    if b.startswith('pi_') or b.startswith('wrap_pi'):
        t['PI_SETS'] += 1
        t['TAU_PI'] += int(d['TAU_PI']); t['TAU_MPI'] += int(d['TAU_MPI'])
    elif not b.startswith(('m_', 'i_')):
        t['TAU_PI_NATUR'] += int(d['TAU_PI'])
for k in sorted(t):
    print('%s=%d' % (k, t[k]))
EOF
ge K8 pi_saetze "$B/pi.kv" PI_SETS 5
ge K8 tau_pi_im_ge_0_plus16 "$B/pi.kv" TAU_PI 50
ge K8 tau_pi_im_lt_0_minus16 "$B/pi.kv" TAU_MPI 50
ge K8 tau_pi_natuerlich "$B/pi.kv" TAU_PI_NATUR 1
for s in $SETS; do
    case $s in *:pi)
        n=${s%%:*}
        ok=0; cmp -s "$V/$n.exp" "$B/sim/$n.m0.out" && cmp -s "$V/$n.exp" "$B/sim/$n.m1.out" && ok=1
        record K8 "rtl_gleich_model_$n" $ok "tau_pi=$(kv "$V/$n.info" TAU_PI),tau_mpi=$(kv "$V/$n.info" TAU_MPI)" ;;
    esac
done

# ---------------------------------------------------------------- K9 Negativproben
N=$B/neg
negrun() {   # <name> <stim> <exp> [plusargs...] ; Exit 0 = Abweichung erkannt
    local name=$1 stim=$2 exp=$3 rc
    shift 3
    "$TB" +stim="$stim" +out="$N/$name.out" +stat="$N/$name.stat" +hnap_strobe_mode=0 "$@" >"$N/$name.log" 2>&1
    rc=$?
    if [ $rc -ne 0 ] || ! cmp -s "$exp" "$N/$name.out"; then return 0; fi
    return 1
}
python3 - "$V" "$N" <<'EOF'
import sys, os
v, n = sys.argv[1], sys.argv[2]
# a) Erwartung: Mantisse der ersten Detektion um 1 verfaelscht
L = open(os.path.join(v, 'm_st.exp')).read().split('\n')
for j, l in enumerate(L):
    f = l.split()
    if f and f[0] == 'E' and f[1] == '1':
        f[3] = str(int(f[3]) + 1); L[j] = ' '.join(f); break
open(os.path.join(n, 'exp_bit.exp'), 'w').write('\n'.join(L))
# b) Stimulus: ein Abtastwert im angenommenen S1-Fenster des ersten Laufs um 1 LSB geaendert
S = open(os.path.join(v, 'm_st.stim')).read().split('\n')
E = [l.split() for l in open(os.path.join(v, 'm_st.exp')) if l.startswith('A ')]
s = int(E[0][1])                                     # Index der ersten Akquisition (Lauf 0, Index ab 0)
idx = -1; k = 0
for j, l in enumerate(S):
    f = l.split()
    if f and f[0] == '3' and k > 0: break
    if f and f[0] == '0':
        if idx == -1 and k == s - 10:
            f[1] = str(int(f[1]) + 1 if int(f[1]) < 32767 else int(f[1]) - 1); S[j] = ' '.join(f); idx = k
        k += 1
open(os.path.join(n, 'stim_lsb.stim'), 'w').write('\n'.join(S))
# c) Schwelle thr_det = 0 statt der Vorgabe im Satz mit Stille, +-1 LSB und Impuls (dort SEEK ohne Detektion)
S = open(os.path.join(v, 'silence.stim')).read().split('\n')
S.insert(1, '2 0 1258291 0 0 0')
open(os.path.join(n, 'stim_thr_det.stim'), 'w').write('\n'.join(S))
# d) Schwelle thr_det = 2^21 - 1 (groesster Wert, 32,0) statt der Vorgabe 22,4. (thr_sync wirkt in diesen Laeufen
#    in keinem darstellbaren Wert: |Q|/E0 liegt bei Annahme zwischen 62 und 170, darstellbar sind < 32.)
S = open(os.path.join(v, 'm_st.stim')).read().split('\n')
S.insert(1, '2 2097151 1258291 0 0 0')
open(os.path.join(n, 'stim_thr_det_max.stim'), 'w').write('\n'.join(S))
EOF
record K9 neg_dateien $([ -s "$N/exp_bit.exp" ] && [ -s "$N/stim_lsb.stim" ] && echo 1 || echo 0) "-"
rc_is K9 kontrolle_unveraendert 1 negrun kontrolle "$V/m_st.stim" "$V/m_st.exp"
rc_is K9 neg_erwartung_1_lsb 0 negrun exp_bit "$V/m_st.stim" "$N/exp_bit.exp"
rc_is K9 neg_stimulus_1_lsb_im_s1_fenster 0 negrun stim_lsb "$N/stim_lsb.stim" "$V/m_st.exp"
rc_is K9 kontrolle_stille_unveraendert 1 negrun kontrolle_stille "$V/silence.stim" "$V/silence.exp"
rc_is K9 neg_schwelle_thr_det_0 0 negrun stim_thr_det "$N/stim_thr_det.stim" "$V/silence.exp"
rc_is K9 neg_schwelle_thr_det_max 0 negrun stim_thr_det_max "$N/stim_thr_det_max.stim" "$V/m_st.exp"
rc_is K9 neg_pi_injektion_ohne_model 0 negrun pi_ohne "$V/m_v3.stim" "$V/m_v3.exp" +pi=1
"$TB" +stim="$V/m_st.stim" +out="$N/stall.out" +stat="$N/stall.stat" +hnap_strobe_mode=0 +ld_stall=40000 >"$N/stall.log" 2>&1
rc=$?
ok=0; [ $rc -ne 0 ] && [ "$(kv "$N/stall.stat" JOB_NOT_OK)" -ge 1 ] 2>/dev/null && ok=1
record K9 neg_budget_lader_40000_takte_angehalten $ok "rc=$rc(soll:!=0),JOB_NOT_OK=$(kv "$N/stall.stat" JOB_NOT_OK)"

# ---------------------------------------------------------------- K10 Mutationstest
rc_is K10 mutationstest 0 python3 "$here/ap24_mut.py" "$fpga" "$B/mut" "$V" m_st m_v3 m_pi:pi m_lv m_wr m_bs \
    ctl silence0 silence stress1 ue_dl_mix -j "$JOBS"
cp "$B/log/mutationstest.log" "$B/mut.kv"
ge K10 mutationen "$B/mut.kv" MUT_TOTAL 25
eq K10 mutationen_erkannt "$B/mut.kv" MUT_DETECTED "$(kv "$B/mut.kv" MUT_TOTAL)"
eq K10 original_besteht "$B/mut.kv" MUT_ORIGINAL BESTANDEN

# ---------------------------------------------------------------- K11 iverilog-Gegenprobe
IV=$B/ivl
# shellcheck disable=SC2086
rc_is K11 iverilog_build 0 iverilog -g2001 -o "$IV/tb.vvp" -s tb_ap24 \
    "-Ptb_ap24.S0_FILE=\"$ROM/s0_sign.hex\"" "-Ptb_ap24.S1_FILE=\"$ROM/s1_sign.hex\"" \
    "-Ptb_ap24.W_FILE=\"$ROM/s0_weight.hex\"" "-Ptb_ap24.SIN_FILE=\"$ROM/sin1024.hex\"" \
    "-Ptb_ap24.TW_FILE=\"$ROM/twiddle64.hex\"" "$here/tb_ap24.v" "$R/hnap_sync.v" $DEPS "$STBV"
for s in ctl silence i_v3:pi i_wr; do
    n=${s%%:*}; p=0; [ "${s#*:}" = pi ] && p=1
    bg "ivl_$n" vvp -n "$IV/tb.vvp" +stim="$V/$n.stim" +out="$IV/$n.out" +stat="$IV/$n.stat" +hnap_strobe_mode=1 +pi=$p
done
wait
for s in ctl silence i_v3:pi i_wr; do
    n=${s%%:*}
    r=$(rcf "ivl_$n")
    ok=0; [ "$r" = 0 ] && cmp -s "$V/$n.exp" "$IV/$n.out" && ok=1
    record K11 "iverilog_390_gleich_model_$n" $ok "rc=$r,zeilen=$(wc -l <"$V/$n.exp")"
done

# ---------------------------------------------------------------- K12 Abdeckung
eq K12 alle_saetze_in_zusammenfassung "$B/summary.txt" SETS "$(echo $SETS | wc -w)"
ge K12 abtastwerte_gesamt "$B/summary.txt" SAMPLES 7000000
ge K12 auswertungen_gesamt "$B/summary.txt" EVENTS 20000
ge K12 detektionen "$B/summary.txt" DETECT 2500
ge K12 akquisitionen "$B/summary.txt" ACQ 2000
ge K12 s1_versuche "$B/summary.txt" S1 8000
ge K12 akquisitionen_mit_cfo_filter "$B/summary.txt" FILT 100
ge K12 index_umlauf_ereignisse "$B/summary.txt" IDX_WRAP 100
eq K12 blockexponent_min "$B/summary.txt" E_MIN 0
eq K12 blockexponent_max "$B/summary.txt" E_MAX 14
eq K12 dtau_min "$B/summary.txt" DTAU_MIN -16
eq K12 dtau_max "$B/summary.txt" DTAU_MAX 16
ge K12 schwellen_saetze "$B/summary.txt" THR_SETS 32
ge K12 verworfene_auswertungen "$B/summary.txt" DISCARDED 3
ge K12 grenze_abgelaufen "$B/summary.txt" LIM_EXPIRED 30

# ---------------------------------------------------------------- Ergebnis
T_END=$(date +%s)
{
    echo "DAUER_S=$((T_END - T_START))"
    for k in $KS; do echo "$k ${kcnt[$k]} ${kfail[$k]}"; done
} >"$B/criteria.txt"
nfail=0
for k in $KS; do
    if [ "${kcnt[$k]}" -eq 0 ] || [ "${kfail[$k]}" -ne 0 ]; then nfail=$((nfail + 1)); fi
    echo "$k pruefungen=${kcnt[$k]} fehlgeschlagen=${kfail[$k]}"
done
python3 "$here/ap24_report.py" "$here" >"$B/log/report.log" 2>&1 || { echo "Bericht fehlgeschlagen"; nfail=$((nfail + 1)); }
echo "run_ap24.sh: $nfail Kriterien nicht erfuellt (Dauer $((T_END - T_START)) s)"
[ $nfail -eq 0 ]
