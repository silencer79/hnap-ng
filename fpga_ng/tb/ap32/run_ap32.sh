#!/usr/bin/env bash
# run_ap32.sh - Abnahme AP-32 (PLAN §3, Zeile "AP-32"). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt; je Einzelpruefung eine Zeile in build/checks.txt):
#   K0  Vektorbestand ref/vectors, ref/vectors_ext unveraendert (PLAN §1 Regel 7)
#   K1  Ring-Adresse = t_abs mod 8192 (RXRING-Abzug gegen Vektor bzw. Mitschrift; RING_WPTR)
#   K2  Einspeisung mit angehaltener Zeit liefert denselben Abtaststrom wie die Echtzeit-Einspeisung
#   K3  FEC-Job bytegleich zu r4 fuer alle MCS (Ebene A), crc_ok wie crc.py
#   K4  hnap_loop: Verzoegerung exakt, CFO-Dreher gegen Model (Ebene B; Frequenz Ebene C)
#   K5  mit HNAP_DBG = 0 synthetisiert das Design ohne diese Module (Vivado, OOC) und reicht durch
#   K6  drei Werkzeugstufen je RTL-Datei (PLAN §1 Regel 4), auch HNAP_DBG = 0; Testbench mit --tb
#   K7  Strobe-Vertrag: 128 fest und 390/391 identisch; FEC-Job unabhaengig von Wartezeiten
#   K8  Budget: kein err_budget, Rechenzeiten gemessen, Fensterantwort << XB_TIMEOUT
#   K9  Zusatz: TX-Abspielen/Nullen, Trigger/Einfrieren, TRACE-Paketformat
#   NEG Empfindlichkeit: RTL-Mutanten, verfaelschte Sollwerte und die Einspeisung mit angehaltener
#       Zeit ueber LOST_CLKS ohne lost_hold muessen scheitern
set -u
export PYTHONDONTWRITEBYTECODE=1        # keine Cache-Dateien unter model/ (fremde Paketdateien)

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
rtl=$fpga/rtl
B=$here/build
G=$B/gen
R=$B/run
VIVADO=${VIVADO:-/opt/Xilinx/Vivado/2022.2/bin/vivado}
NJ=${NJ:-16}

case "$B" in
    */tb/ap32/build) ;;
    *) echo "run_ap32.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" "$G" "$R" "$B/synth" "$B/patched" || exit 99
: >"$B/checks.txt"

KS="K0 K1 K2 K3 K4 K5 K6 K7 K8 K9 NEG"
declare -A kfail kcnt
for k in $KS; do kfail[$k]=0; kcnt[$k]=0; done

record() {  # <K> <name> <ok:0|1> <messwert>
    kcnt[$1]=$((${kcnt[$1]} + 1))
    if [ "$3" -eq 1 ]; then
        echo "$1 PASS $2 $4" | tee -a "$B/checks.txt"
    else
        echo "$1 FAIL $2 $4" | tee -a "$B/checks.txt"
        kfail[$1]=$((${kfail[$1]} + 1))
    fi
}

# ap32_check.py-Ausgabe uebernehmen: <K> <befehl...>; INFO-Zeilen nach build/info.txt
check() {
    local k=$1; shift
    local out rc line
    out=$(python3 "$here/ap32_check.py" "$@" 2>&1); rc=$?
    while IFS= read -r line; do
        case "$line" in
            PASS\ *) set -- $line; record "$k" "$2" 1 "${*:3}" ;;
            FAIL\ *) set -- $line; record "$k" "$2" 0 "${*:3}" ;;
            INFO\ *) echo "$k $line" >>"$B/info.txt" ;;
            *)       echo "$k ? $line" >>"$B/info.txt" ;;
        esac
    done <<<"$out"
    return $rc
}

# negative Pruefung: <K> <name> <befehl...>  -> PASS, wenn ap32_check.py scheitert
check_neg() {
    local k=$1 name=$2; shift 2
    local out rc
    out=$(python3 "$here/ap32_check.py" "$@" 2>&1); rc=$?
    local n=$(grep -c '^FAIL' <<<"$out")
    local ok=0; [ $rc -ne 0 ] && [ "$n" -gt 0 ] && ok=1
    record "$k" "$name" $ok "rc=$rc(soll:!=0),fail_zeilen=$n,$(grep -m1 '^FAIL' <<<"$out" | cut -d' ' -f2- | tr ' ' '_' | cut -c1-160)"
}

# ---------------------------------------------------------------- Synthese im Hintergrund (K5)
synth() {   # <HNAP_DBG>
    ( cd "$B/synth" && "$VIVADO" -mode batch -nojournal -nolog -source "$here/synth_dbg.tcl" \
          -tclargs "$1" "$B/synth" >"vivado_$1.log" 2>&1; echo $? >"rc_$1" )
}
synth 0 &
pid_s0=$!
synth 1 &
pid_s1=$!

# ---------------------------------------------------------------- K0 Vektoren
for d in vectors vectors_ext; do
    ( cd "$fpga/ref/$d" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256_$d.log" 2>&1
    rc=$?
    ok=0; [ $rc -eq 0 ] && ok=1
    record K0 "sha256_$d" $ok "rc=$rc,dateien=$(grep -c . "$fpga/ref/$d/SHA256SUMS")"
done

# ---------------------------------------------------------------- K6 Lint
LINT=$fpga/tools/lint.sh
for t in hnap_fec_job hnap_dbg_ring hnap_loop hnap_trace hnap_dbg; do
    "$LINT" -t $t -y "$rtl" "$rtl/$t.v" >"$B/log/lint_$t.log" 2>&1
    rc=$?
    record K6 "lint_$t" $([ $rc -eq 0 ] && echo 1 || echo 0) "$(tail -n 1 "$B/log/lint_$t.log" | cut -d' ' -f2- | tr ' ' ',')"
done
# HNAP_DBG = 0 (Parameter ueber die Werkzeuge gesetzt; xvlog parst dieselbe Datei)
iverilog -g2001 -Wall -Phnap_dbg.HNAP_DBG=0 -s hnap_dbg -y "$rtl" -o "$B/log/nodbg.vvp" "$rtl/hnap_dbg.v" \
    >"$B/log/lint_nodbg_iv.log" 2>&1
rc1=$?; n1=$(grep -c . "$B/log/lint_nodbg_iv.log")
verilator --lint-only -Wall -GHNAP_DBG=0 --top-module hnap_dbg -y "$rtl" "$rtl/hnap_dbg.v" \
    >"$B/log/lint_nodbg_vl.log" 2>&1
rc2=$?
ok=0; [ $rc1 -eq 0 ] && [ "$n1" -eq 0 ] && [ $rc2 -eq 0 ] && ok=1
record K6 lint_hnap_dbg_HNAP_DBG0 $ok "iverilog_rc=$rc1,meldungen=$n1,verilator_rc=$rc2"
"$LINT" --tb -t tb_ap32 -y "$rtl" -y "$fpga/tb/common" "$here/tb_ap32.v" "$here/tb_ap32_vithost.v" \
    >"$B/log/lint_tb.log" 2>&1
rc=$?
record K6 lint_testbench $([ $rc -eq 0 ] && echo 1 || echo 0) "$(tail -n 1 "$B/log/lint_tb.log" | cut -d' ' -f2- | tr ' ' ',')"

# ---------------------------------------------------------------- Stimuli, Sollwerte
python3 "$here/ap32_prep.py" all "$G" >"$B/log/prep.log" 2>&1
rc=$?
record K0 stimuli_sollwerte $([ $rc -eq 0 ] && echo 1 || echo 0) "rc=$rc,$(tr '\n' ';' <"$B/log/prep.log" | tr ' ' '_')"

# ---------------------------------------------------------------- Kompilate
cp "$rtl/hnap_timebase.v" "$B/patched/hnap_timebase.v"
( cd "$B/patched" && patch -s hnap_timebase.v <"$here/patch/hnap_timebase_lost_hold.diff" )
COMMON="$here/tb_ap32.v $here/tb_ap32_vithost.v $fpga/tb/common/axil_bfm.v $fpga/tb/common/hnap_tb_strobe.v"
RTLF=""
for f in hnap_axil_regs hnap_irq hnap_txmem hnap_usertab hnap_dbg hnap_dbg_ring hnap_loop hnap_nco hnap_trace \
         hnap_rxq_pack hnap_fec_job hnap_scrambler hnap_crc_liquid hnap_viterbi27 hnap_ilv_rom hnap_rxq; do
    RTLF="$RTLF $rtl/$f.v"
done
build() {  # <name> <rtl-dateiliste> <timebase-datei> [defines...]
    local name=$1 files=$2 tbf=$3; shift 3
    verilator --binary --timing -Wno-fatal -Wno-lint -Wno-style -O2 -j 4 --top-module tb_ap32 \
        --Mdir "$B/obj_$name" -o tb_ap32 "$@" $COMMON $files "$tbf" >"$B/log/vl_$name.log" 2>&1
}
build main "$RTLF" "$rtl/hnap_timebase.v" &
p1=$!
build hold "$RTLF" "$B/patched/hnap_timebase.v" -DAP32_LOST_HOLD &
p2=$!
build nodbg "$RTLF" "$rtl/hnap_timebase.v" -DAP32_NODBG &
p3=$!
# informativ: Naht ueber das echte hnap_rx_backend (AP-23, laeuft parallel; nicht Teil des Exit-Codes)
build rxbe "$RTLF" "$rtl/hnap_timebase.v" -DAP32_RXBE -y "$rtl" &
p4=$!
for p in $p1 $p2 $p3 $p4; do wait $p; done
for n in main hold nodbg; do
    ok=0; [ -x "$B/obj_$n/tb_ap32" ] && ok=1
    record K6 "kompilat_$n" $ok "verilator_$(tail -n 1 "$B/log/vl_$n.log" | tr ' ' '_' | cut -c1-60)"
done

# ---------------------------------------------------------------- Simulationen (parallel)
MAIN=$B/obj_main/tb_ap32
HOLD=$B/obj_hold/tb_ap32
NODBG=$B/obj_nodbg/tb_ap32
: >"$B/jobs.txt"
job() {  # <name> <binaer> <plusargs...>
    local name=$1 bin=$2; shift 2
    echo "cd $rtl/rom && $bin $* +log=$R/$name.log >$R/$name.stdout 2>&1; echo \$? >$R/$name.rc" >>"$B/jobs.txt"
}
for L in base ext stress; do
    job fec_$L "$MAIN" +test=fec +jobs=$G/fec_$L.hex +out=$R/fec_$L.out
done
job fec_base_d "$MAIN" +test=fec +jobs=$G/fec_base.hex +out=$R/fec_base_d.out +acc_delay_max=3000 +seed=7
NMIX=$(cat $G/inj_dl_mix.n); N3=$(cat $G/inj_dl_mcs3.n)
for m in 0 1; do
    job inj_rt$m "$MAIN" +test=inj +inj=$G/inj_dl_mix.hex +n=$NMIX +inj_mode=0 +hnap_strobe_mode=$m \
        +rxrec=$R/inj_rt$m.rx +ring=$R/inj_rt$m.ring
    job inj_st$m "$MAIN" +test=inj +inj=$G/inj_dl_mix.hex +n=$NMIX +inj_mode=1 +hnap_strobe_mode=$m \
        +chunk_max=24 +pause_max=3500 +seed=$((11 + m)) +rxrec=$R/inj_st$m.rx +ring=$R/inj_st$m.ring
    job inj3_rt$m "$MAIN" +test=inj +inj=$G/inj_dl_mcs3.hex +n=$N3 +inj_mode=0 +hnap_strobe_mode=$m \
        +rxrec=$R/inj3_rt$m.rx +ring=$R/inj3_rt$m.ring
    job inj3_st$m "$MAIN" +test=inj +inj=$G/inj_dl_mcs3.hex +n=$N3 +inj_mode=1 +hnap_strobe_mode=$m \
        +chunk_max=8 +pause_max=3800 +seed=$((31 + m)) +rxrec=$R/inj3_st$m.rx +ring=$R/inj3_st$m.ring
    for L in d1 d0 d2 d68 d1000 d4095 cfo all; do
        job loop_${L}_m$m "$MAIN" +test=loop +txsrc=$G/loop_${L}_tx.hex +n=$(cat $G/loop_$L.n) \
            +sched=$G/loop_${L}_sched.hex +hnap_strobe_mode=$m +rxrec=$R/loop_${L}_m$m.rx +txrec=$R/loop_${L}_m$m.tx
    done
    job play_m$m "$MAIN" +test=play +inj=$G/play.hex +hnap_strobe_mode=$m +txrec=$R/play_m$m.tx +rxrec=$R/play_m$m.rx
    job trig_m$m "$MAIN" +test=trig +hnap_strobe_mode=$m +rxrec=$R/trig_m$m.rx +ring=$R/trig_m$m.ring
    job trace_m$m "$MAIN" +test=trace +taps=$G/trace_taps.hex +hnap_strobe_mode=$m +out=$R/trace_m$m.out \
        +ulog=$R/trace_m$m.ulog
done
# angehaltene Zeit mit langen Pausen: mit lost_hold (Patch der Zeitbasis) und ohne (muss scheitern)
job inj_hold "$HOLD" +test=inj +inj=$G/inj_dl_mix.hex +n=$NMIX +inj_mode=1 +chunk_max=200 +pause_max=60000 \
    +seed=21 +rxrec=$R/inj_hold.rx +ring=$R/inj_hold.ring
job inj_hold_rt "$HOLD" +test=inj +inj=$G/inj_dl_mix.hex +n=$NMIX +inj_mode=0 +rxrec=$R/inj_hold_rt.rx
job inj_neg "$MAIN" +test=inj +inj=$G/inj_dl_mix.hex +n=$NMIX +inj_mode=1 +chunk_max=200 +pause_max=60000 \
    +seed=21 +rxrec=$R/inj_neg.rx +max_cycles=60000000
if [ -x "$B/obj_rxbe/tb_ap32" ]; then
    for L in base ext; do
        job fec_${L}_rxbe "$B/obj_rxbe/tb_ap32" +test=fec +jobs=$G/fec_$L.hex +out=$R/fec_${L}_rxbe.out
    done
fi
job nodbg "$NODBG" +test=nodbg +txsrc=$G/loop_d1_tx.hex +n=1500 +rxrec=$R/nodbg.rx +txrec=$R/nodbg.tx

t0=$(date +%s)
xargs -P "$NJ" -I{} bash -c '{}' <"$B/jobs.txt"
t1=$(date +%s)
echo "Simulationen: $(grep -c . "$B/jobs.txt") Laeufe in $((t1 - t0)) s" >>"$B/info.txt"

simok() {  # <name> -> 1, wenn rc = 0 und "errors=0"
    local n=$1
    [ "$(cat "$R/$n.rc" 2>/dev/null)" = 0 ] && grep -q "HNAP_TB_DONE .* errors=0" "$R/$n.log" 2>/dev/null && echo 1 || echo 0
}
for n in $(sed -n 's/.*+log=[^ ]*\/\([^ /]*\)\.log .*/\1/p' "$B/jobs.txt"); do
    case $n in
        *_rxbe) continue ;;
        inj_neg)   # Gegenbeispiel: Lauf muss nur zu Ende kommen (Abbruch nach tb_restart erwartet)
            ok=0; grep -q 'HNAP_TB_DONE' "$R/$n.log" 2>/dev/null && ok=1
            record NEG sim_inj_neg_beendet $ok "$(grep -h 'abbruch\|tb_restart=' "$R/$n.log" 2>/dev/null | tr '\n ' ';,')"
            continue ;;
        fec*) k=K3 ;; inj*) k=K2 ;; loop*) k=K4 ;; nodbg) k=K5 ;; *) k=K9 ;;
    esac
    record $k "sim_$n" "$(simok $n)" "$(grep -h 'HNAP_TB_DONE' "$R/$n.log" 2>/dev/null | tr ' ' ',')"
done

# ---------------------------------------------------------------- Auswertung
# K3 FEC-Job
for L in base ext stress; do
    check K3 fec "$G/fec_$L.exp" "$R/fec_$L.out" "$G/fec_$L.meta"
done
check K7 fec "$G/fec_base.exp" "$R/fec_base_d.out" "$G/fec_base.meta" "$R/fec_base.out"

# K2 Einspeisung: Echtzeit (128, 390/391) und angehaltene Zeit (Strom = Vektor, Laeufe gleich)
check K2 inj "$G/inj_dl_mix.hex" "$NMIX" "$R/inj_rt0.rx" "$R/inj_rt1.rx" "$R/inj_st0.rx" "$R/inj_st1.rx" \
    "$R/inj_hold.rx" "$R/inj_hold_rt.rx"
check K2 inj "$G/inj_dl_mcs3.hex" "$N3" "$R/inj3_rt0.rx" "$R/inj3_rt1.rx" "$R/inj3_st0.rx" "$R/inj3_st1.rx"
for n in inj_st0 inj_st1 inj3_st0 inj3_st1 inj_hold; do
    l=$(grep -h '^inj mode=1' "$R/$n.log" 2>/dev/null)
    st=$(sed -n 's/.*zeit_stand_n=\([0-9]*\).*/\1/p' <<<"$l"); mx=$(sed -n 's/.*max_strobe_luecke=\([0-9]*\).*/\1/p' <<<"$l")
    ok=0; [ "${st:-0}" -ge 10 ] && ok=1
    record K2 "zeit_stand_$n" $ok "$(tr ' ' ',' <<<"$l")(soll:zeit_stand_n>=10)"
    lost=$(sed -n 's/.*tb_lost=\([0-9]*\).*/\1/p' "$R/$n.log")
    echo "K2 INFO $n tb_lost_nach_ende=$lost max_luecke=$mx" >>"$B/info.txt"
done
l=$(grep -h '^inj mode=1' "$R/inj_hold.log"); mx=$(sed -n 's/.*max_strobe_luecke=\([0-9]*\).*/\1/p' <<<"$l")
ok=0; [ "${mx:-0}" -gt 4096 ] && ok=1
record K2 zeit_stand_laenger_als_LOST_CLKS $ok "max_strobe_luecke=$mx(soll:>4096),$(grep -h 'tb_lost=' "$R/inj_hold.log" | tr ' ' ',')"

# K1 Ring-Adresse
for n in inj_rt0 inj_rt1 inj_st0 inj_st1 inj_hold; do
    check K1 ring "$G/inj_dl_mix.hex" "$NMIX" "$R/$n.ring"
done
for n in inj3_rt0 inj3_rt1 inj3_st0 inj3_st1; do
    check K1 ring "$G/inj_dl_mcs3.hex" "$N3" "$R/$n.ring"
done
for m in 0 1; do
    check K1 antseq "$R/trig_m$m.rx"
done

# K4 Schleife
for m in 0 1; do
    for L in d1:1 d0:0 d2:2 d68:68 d1000:1000 d4095:4095; do
        n=${L%%:*}; d=${L##*:}
        check K4 loop "$G/loop_$n.exp" "$G/loop_${n}_tx.txt" "$R/loop_${n}_m$m.rx" "$R/loop_${n}_m$m.tx" \
            "$(cat $G/loop_$n.n)" "$d"
    done
    for n in cfo all; do
        check K4 loop "$G/loop_$n.exp" "$G/loop_${n}_tx.txt" "$R/loop_${n}_m$m.rx" "$R/loop_${n}_m$m.tx" \
            "$(cat $G/loop_$n.n)"
    done
    check K4 cfo "$G/loop_cfo.exp" "$G/loop_cfo_tx.txt" "$R/loop_cfo_m$m.rx" 3000 17 0x00C49BA6
done

# K7 Strobe-Vertrag: Mitschriften 128 / 390-391 identisch
for L in d1 d0 d2 d68 d1000 d4095 cfo all; do
    check K7 same "$R/loop_${L}_m0.rx" "$R/loop_${L}_m1.rx"
    check K7 same "$R/loop_${L}_m0.tx" "$R/loop_${L}_m1.tx"
done
check K7 same "$R/play_m0.tx" "$R/play_m1.tx"
check K7 same "$R/play_m0.rx" "$R/play_m1.rx"
check K7 same "$R/trig_m0.ring" "$R/trig_m1.ring"
check K7 same "$R/inj_rt0.ring" "$R/inj_rt1.ring"
check K7 inj "$G/inj_dl_mix.hex" "$NMIX" "$R/inj_rt0.rx" "$R/inj_rt1.rx"

# K9 Zusatz
for m in 0 1; do
    check K9 play "$G/play.hex" "$R/play_m$m.tx" "$R/play_m$m.rx"
    check K9 trig "$R/trig_m$m.log" "$R/trig_m$m.rx" "$R/trig_m$m.ring" 4096
    check K9 trace "$G/trace.exp" "$R/trace_m$m.out" "$R/trace_m$m.ulog"
done
# Fehlermeldungen der Ringe: nur dort, wo erwartet (Echtzeit: erster Unterlauf hinter dem Vektorende)
for n in inj_rt0 inj_rt1 inj3_rt0 inj3_rt1 inj_hold_rt; do
    nn=$([ "${n#inj3}" != "$n" ] && echo "$N3" || echo "$NMIX")
    t=$(sed -n 's/^erster_ring_err_t=\(-*[0-9]*\)/\1/p' "$R/$n.log")
    ok=0; { [ "${t:-x}" = -1 ] || [ "${t:--1}" -ge $((nn - 1)) ]; } && ok=1
    record K9 "ring_unterlauf_erst_nach_vektorende_$n" $ok "erster_ring_err_t=$t(soll:-1_oder_>=$((nn - 1)))"
done
# Abspielen: genau ein Unterlauf, wenn nach dem Nachschreiben (Adressen 0..99) Index 8192+100 faellig ist
for n in play_m0 play_m1; do
    t=$(sed -n 's/^erster_ring_err_t=\(-*[0-9]*\)/\1/p' "$R/$n.log")
    e=$(sed -n 's/.*ring_err=\([0-9]*\).*/\1/p' "$R/$n.log")
    ok=0; [ "$t" = 8292 ] && [ "$e" = 1 ] && ok=1
    record K9 "ring_unterlauf_abspielen_$n" $ok "ring_err=$e,erster_t=$t(soll:1_bei_8292)"
done
# TRACE: kein RXQ-Verlust (PLAN §1 Regel 6)
for n in trace_m0 trace_m1; do
    d=$(sed -n 's/^trace rxq_drop=\([0-9]*\)/\1/p' "$R/$n.log")
    record K8 "rxq_ohne_verlust_$n" $([ "${d:-1}" = 0 ] && echo 1 || echo 0) "rxq_drop=$d"
done
for n in inj_st0 inj_st1 inj3_st0 inj3_st1 inj_hold trig_m0 trig_m1; do
    e=$(sed -n 's/.*ring_err=\([0-9]*\).*/\1/p' "$R/$n.log")
    record K9 "ring_ohne_fehlermeldung_$n" $([ "${e:-1}" = 0 ] && echo 1 || echo 0) "ring_err=$e"
done

# K8 Budget
nb=0; lpmax=0; xbmax=0
for f in "$R"/*.log; do
    b=$(sed -n 's/.*budget=\([0-9]*\).*/\1/p' "$f"); nb=$((nb + ${b:-0}))
    l=$(sed -n 's/.*schleife_tbstb_bis_ausgang_max=\([0-9]*\).*/\1/p' "$f"); [ "${l:-0}" -gt $lpmax ] && lpmax=$l
    x=$(sed -n 's/.*fenster_req_bis_ack_max=\([0-9]*\).*/\1/p' "$f"); [ "${x:-0}" -gt $xbmax ] && xbmax=$x
done
record K8 err_budget_nie $([ $nb -eq 0 ] && echo 1 || echo 0) "err_budget_pulse=$nb(alle_laeufe)"
record K8 schleife_rechenzeit $([ $lpmax -gt 0 ] && [ $lpmax -le 120 ] && echo 1 || echo 0) \
    "tb_stb_bis_neuer_ausgang_max=${lpmax}_takte(grenze:120=CPS_MIN-Strobe-Vorlauf)"
record K8 fenster_antwort $([ $xbmax -gt 0 ] && [ $xbmax -le 255 ] && echo 1 || echo 0) \
    "xb_req_bis_xb_ack_max=${xbmax}_takte(grenze:XB_TIMEOUT=255)"
mx5=$(grep -h 'fec_fec_base.out_takte_max' "$B/info.txt" | sed -n 's/.*mcs5=\([0-9]*\).*/\1/p')
record K8 fec_job_mcs5 $([ "${mx5:-99999}" -le 12000 ] && echo 1 || echo 0) \
    "start_bis_done_inkl_abfrage=${mx5}_takte(viterbi_ap17:11593,grenze:12000)"

# K5 ohne Debug: Durchreichen (Simulation)
check K5 antseq "$R/nodbg.rx"
python3 - "$G/loop_d1_tx.txt" "$R/nodbg.tx" "$R/nodbg.log" >"$B/log/nodbg_chk.txt" <<'EOF'
import sys
tx = [l.split()[1] for l in open(sys.argv[1])][:1500]
got = [l.split() for l in open(sys.argv[2])]
ok = len(got) >= 1500 and all(int(got[i][0]) == i and got[i][1] == tx[i] for i in range(1500))
lg = open(sys.argv[3]).read()
slverr = 'resp=2' in lg and 'ring_wptr=00000000' in lg
print('%d %d tx_gleich=%d,fenster_slverr=%d,ring_wptr0=%d' % (ok, slverr, ok, 'resp=2' in lg, 'ring_wptr=00000000' in lg))
EOF
read a b c <"$B/log/nodbg_chk.txt"
record K5 nodbg_tx_durchreichen "$a" "$c"
record K5 nodbg_fenster_unbelegt "$b" "$c"

# ---------------------------------------------------------------- Mutanten (NEG)
mutant() {  # <name> <datei> <alt> <neu> <test-plusargs...>  (Ergebnis wird von mut_check bewertet)
    local name=$1 file=$2 old=$3 new=$4; shift 4
    local d=$B/mut/$name
    mkdir -p "$d/rtl"
    python3 - "$rtl/$file" "$d/rtl/$file" "$old" "$new" <<'EOF'
import sys
s = open(sys.argv[1]).read()
assert s.count(sys.argv[3]) == 1, ('Muster nicht eindeutig', sys.argv[3])
open(sys.argv[2], 'w').write(s.replace(sys.argv[3], sys.argv[4]))
EOF
    [ $? -eq 0 ] || { echo "MUTFAIL $name muster" >"$d/status"; return; }
    local files=""
    for f in $RTLF; do
        [ "$(basename "$f")" = "$file" ] && files="$files $d/rtl/$file" || files="$files $f"
    done
    verilator --binary --timing -Wno-fatal -Wno-lint -Wno-style -O2 -j 2 --top-module tb_ap32 \
        --Mdir "$d/obj" -o tb_ap32 $COMMON $files "$rtl/hnap_timebase.v" >"$d/vl.log" 2>&1 ||
        { echo "MUTFAIL $name kompilat" >"$d/status"; return; }
    ( cd "$rtl/rom" && "$d/obj/tb_ap32" "$@" +log="$d/sim.log" >"$d/stdout" 2>&1 )
    echo "OK" >"$d/status"
}
M=$B/mut
mpids=()
mwait() { local p; for p in "${mpids[@]}"; do wait "$p"; done; mpids=(); }
mutant ring_adresse hnap_dbg_ring.v 'rxm[t_abs[12:0]] <= {rx_i, rx_q};' 'rxm[t_abs[12:0] + 13'"'"'d1] <= {rx_i, rx_q};' \
    +test=inj +inj=$G/inj_dl_mcs3.hex +n=$N3 +inj_mode=0 +rxrec=$M/ring_adresse/rx +ring=$M/ring_adresse/ring &
mpids+=($!)
mutant einspeise_index hnap_dbg_ring.v "? (t_abs[12:0] + 13'd1) : 13'd0;" "? (t_abs[12:0]) : 13'd0;" \
    +test=inj +inj=$G/inj_dl_mcs3.hex +n=$N3 +inj_mode=0 +rxrec=$M/einspeise_index/rx &
mpids+=($!)
mutant stall_ohne_vorlauf hnap_dbg_ring.v 'wire [12:0] lvl      = wptr_d2_r - nxt;' 'wire [12:0] lvl      = wptr_r - nxt;' \
    +test=inj +inj=$G/inj_dl_mcs3.hex +n=$N3 +inj_mode=1 +chunk_max=8 +pause_max=3800 +seed=31 +rxrec=$M/stall_ohne_vorlauf/rx &
mpids+=($!)
mutant ohne_nullen hnap_dbg_ring.v 'wire        z_do     = z_pend_r && !x_start;' 'wire        z_do     = 1'"'"'b0;' \
    +test=play +inj=$G/play.hex +txrec=$M/ohne_nullen/tx +rxrec=$M/ohne_nullen/rx &
mpids+=($!)
mutant trigger_nachlauf hnap_dbg_ring.v 'pcnt_r <= POST_N;' 'pcnt_r <= POST_N - 13'"'"'d1;' \
    +test=trig +rxrec=$M/trigger_nachlauf/rx +ring=$M/trigger_nachlauf/ring &
mpids+=($!)
mwait
mutant pegel_abschneiden hnap_loop.v "(sh_r == 4'd0) ? 17'sd0 : (17'sd1 <<< (sh_r - 4'd1));" "17'sd0;" \
    +test=loop +txsrc=$G/loop_all_tx.hex +n=$(cat $G/loop_all.n) +sched=$G/loop_all_sched.hex +rxrec=$M/pegel_abschneiden/rx +txrec=$M/pegel_abschneiden/tx &
mpids+=($!)
mutant dreher_richtung hnap_loop.v '.in_up(1'"'"'b1)' '.in_up(1'"'"'b0)' \
    +test=loop +txsrc=$G/loop_cfo_tx.hex +n=3000 +sched=$G/loop_cfo_sched.hex +rxrec=$M/dreher_richtung/rx +txrec=$M/dreher_richtung/tx &
mpids+=($!)
mutant verzoegerung_minus1 hnap_loop.v "ra_r    <= wa_r + 12'd1 - d_eff;" "ra_r    <= wa_r - d_eff;" \
    +test=loop +txsrc=$G/loop_d68_tx.hex +n=$(cat $G/loop_d68.n) +sched=$G/loop_d68_sched.hex +rxrec=$M/verzoegerung_minus1/rx +txrec=$M/verzoegerung_minus1/tx &
mpids+=($!)
mutant rauschen_skala hnap_loop.v 'wire signed [23:0] nz_i  = pi_r >>> 10;' 'wire signed [23:0] nz_i  = pi_r >>> 9;' \
    +test=loop +txsrc=$G/loop_all_tx.hex +n=$(cat $G/loop_all.n) +sched=$G/loop_all_sched.hex +rxrec=$M/rauschen_skala/rx +txrec=$M/rauschen_skala/tx &
mpids+=($!)
mutant fec_descrambler_aus hnap_fec_job.v '.init(ob_first), .en(descr_r),' '.init(ob_first), .en(1'"'"'b0),' \
    +test=fec +jobs=$G/fec_base.hex +out=$M/fec_descrambler_aus/out &
mpids+=($!)
mwait
mutant fec_crc16_bytelage hnap_fec_job.v '(crc16 == {t1_r, t0_r})' '(crc16 == {t0_r, t1_r})' \
    +test=fec +jobs=$G/fec_base.hex +out=$M/fec_crc16_bytelage/out &
mpids+=($!)
mutant fec_ohne_deintlv hnap_fec_job.v "deint_r   <= fec_job[5] && !c_ctrl;" "deint_r   <= 1'b0;" \
    +test=fec +jobs=$G/fec_base.hex +out=$M/fec_ohne_deintlv/out &
mpids+=($!)
mutant trace_ohne_lost hnap_trace.v '.h_flags({5'"'"'d0, h_trunc_r, h_lost_r != 16'"'"'d0})' '.h_flags({5'"'"'d0, h_trunc_r, 1'"'"'b0})' \
    +test=trace +taps=$G/trace_taps.hex +out=$M/trace_ohne_lost/out +ulog=$M/trace_ohne_lost/ulog &
mpids+=($!)
mutant trace_ohne_kuerzung hnap_trace.v "wire        room    = bytew ? (nb_r < 13'd4095) : (nb_r < 13'd4092);" "wire        room    = 1'b1;" \
    +test=trace +taps=$G/trace_taps.hex +out=$M/trace_ohne_kuerzung/out +ulog=$M/trace_ohne_kuerzung/ulog &
mpids+=($!)
mwait

mut_rec() {  # <name> <check-befehl...>
    local name=$1; shift
    if [ "$(cat "$M/$name/status" 2>/dev/null)" != OK ]; then
        record NEG "mutant_$name" 0 "$(cat "$M/$name/status" 2>/dev/null | tr ' ' '_')"
        return
    fi
    check_neg NEG "mutant_$name" "$@"
}
mut_rec ring_adresse ring "$G/inj_dl_mcs3.hex" "$N3" "$M/ring_adresse/ring"
mut_rec einspeise_index inj "$G/inj_dl_mcs3.hex" "$N3" "$M/einspeise_index/rx"
mut_rec stall_ohne_vorlauf inj "$G/inj_dl_mcs3.hex" "$N3" "$M/stall_ohne_vorlauf/rx"
mut_rec ohne_nullen play "$G/play.hex" "$M/ohne_nullen/tx" "$M/ohne_nullen/rx"
mut_rec trigger_nachlauf trig "$M/trigger_nachlauf/sim.log" "$M/trigger_nachlauf/rx" "$M/trigger_nachlauf/ring" 4096
mut_rec pegel_abschneiden loop "$G/loop_all.exp" "$G/loop_all_tx.txt" "$M/pegel_abschneiden/rx" "$M/pegel_abschneiden/tx" "$(cat $G/loop_all.n)"
mut_rec dreher_richtung loop "$G/loop_cfo.exp" "$G/loop_cfo_tx.txt" "$M/dreher_richtung/rx" "$M/dreher_richtung/tx" 3000
mut_rec verzoegerung_minus1 loop "$G/loop_d68.exp" "$G/loop_d68_tx.txt" "$M/verzoegerung_minus1/rx" "$M/verzoegerung_minus1/tx" "$(cat $G/loop_d68.n)" 68
mut_rec rauschen_skala loop "$G/loop_all.exp" "$G/loop_all_tx.txt" "$M/rauschen_skala/rx" "$M/rauschen_skala/tx" "$(cat $G/loop_all.n)"
mut_rec fec_descrambler_aus fec "$G/fec_base.exp" "$M/fec_descrambler_aus/out" "$G/fec_base.meta"
mut_rec fec_crc16_bytelage fec "$G/fec_base.exp" "$M/fec_crc16_bytelage/out" "$G/fec_base.meta"
mut_rec fec_ohne_deintlv fec "$G/fec_base.exp" "$M/fec_ohne_deintlv/out" "$G/fec_base.meta"
mut_rec trace_ohne_lost trace "$G/trace.exp" "$M/trace_ohne_lost/out" "$M/trace_ohne_lost/ulog"
mut_rec trace_ohne_kuerzung trace "$G/trace.exp" "$M/trace_ohne_kuerzung/out" "$M/trace_ohne_kuerzung/ulog"

# verfaelschte Sollwerte bzw. Bezugsdaten
mkdir -p "$B/neg"
python3 - "$G" "$B/neg" <<'EOF'
import sys, os
g, o = sys.argv[1], sys.argv[2]
l = open(os.path.join(g, 'fec_base.exp')).read().split('\n')
p = l[100].split(); p[5] = '%02x' % (int(p[5], 16) ^ 0x10); l[100] = ' '.join(p)
open(os.path.join(o, 'fec_base.exp'), 'w').write('\n'.join(l))
w = open(os.path.join(g, 'inj_dl_mix.hex')).read().split('\n')
w[65000] = '%08x' % (int(w[65000], 16) ^ 1)      # liegt im Ringabzug (letzte 8192 Werte)
open(os.path.join(o, 'inj_dl_mix.hex'), 'w').write('\n'.join(w))
e = open(os.path.join(g, 'loop_all.exp')).read().split('\n')
t, v = e[3000].split(); e[3000] = '%s %08x' % (t, int(v, 16) ^ 0x10000)
open(os.path.join(o, 'loop_all.exp'), 'w').write('\n'.join(e))
EOF
check_neg NEG soll_fec_verfaelscht fec "$B/neg/fec_base.exp" "$R/fec_base.out" "$G/fec_base.meta"
check_neg NEG bezug_inj_verfaelscht inj "$B/neg/inj_dl_mix.hex" "$NMIX" "$R/inj_st0.rx"
check_neg NEG bezug_ring_verfaelscht ring "$B/neg/inj_dl_mix.hex" "$NMIX" "$R/inj_rt0.ring"
check_neg NEG soll_loop_verfaelscht loop "$G/../neg/loop_all.exp" "$G/loop_all_tx.txt" "$R/loop_all_m0.rx" "$R/loop_all_m0.tx" "$(cat $G/loop_all.n)"
# angehaltene Zeit ohne lost_hold, Pausen > LOST_CLKS: der Strom muss abweichen (Begruendung ap32.md §3)
check_neg NEG ohne_lost_hold_lange_pausen inj "$G/inj_dl_mix.hex" "$NMIX" "$R/inj_neg.rx"

# ---------------------------------------------------------------- K5 Synthese
wait $pid_s0 $pid_s1
for d in 0 1; do
    rc=$(cat "$B/synth/rc_$d" 2>/dev/null)
    record K5 "vivado_synthese_HNAP_DBG$d" $([ "$rc" = 0 ] && echo 1 || echo 0) "rc=$rc"
done
python3 - "$B/synth" >"$B/log/synth_chk.txt" <<'EOF'
import sys, os, re
d = sys.argv[1]
def cells(n):
    out = {}
    for l in open(os.path.join(d, 'cells_%s.txt' % n)):
        p = l.split()
        if p and p[0] not in ('PRIMITIVE_COUNT', 'RAMB', 'DSP'):
            out.setdefault(p[0], []).append(p[1] if len(p) > 1 else '')
    return out
def util(n):
    for l in open(os.path.join(d, 'util_%s.rpt' % n)):
        if l.startswith('| hnap_dbg '):
            f = [x.strip() for x in l.strip().strip('|').split('|')]
            return dict(lut=int(f[2]), ff=int(f[6]), ramb36=int(f[7]), ramb18=int(f[8]), dsp=int(f[9]))
def wns(n):
    t = open(os.path.join(d, 'timing_%s.rpt' % n)).read()
    m = re.search(r'WNS\(ns\).*?\n\s*-+.*?\n\s*(-?[0-9.]+|inf)', t)
    return m.group(1) if m else '?'
mods = ['hnap_dbg_ring', 'hnap_loop', 'hnap_trace', 'hnap_fec_job', 'hnap_nco', 'hnap_rxq_pack',
        'hnap_scrambler', 'hnap_crc_liquid']
c0, c1 = cells(0), cells(1)
u0, u1 = util(0), util(1)
none0 = all(m not in c0 for m in mods)
all1 = all(m in c1 for m in mods)
print('%d ohne_module=%d,instanzen_HNAP_DBG0=%s,LUT=%d,FF=%d,RAMB36=%d,RAMB18=%d,DSP=%d' %
      (int(none0 and u0['ramb36'] == 0 and u0['ramb18'] == 0 and u0['dsp'] == 0 and u0['lut'] < 20),
       int(none0), ';'.join(sorted(c0)) or 'keine', u0['lut'], u0['ff'], u0['ramb36'], u0['ramb18'], u0['dsp']))
print('%d mit_modulen=%d,LUT=%d,FF=%d,RAMB36=%d,RAMB18=%d,DSP=%d,WNS=%s' %
      (int(all1), int(all1), u1['lut'], u1['ff'], u1['ramb36'], u1['ramb18'], u1['dsp'], wns(1)))
EOF
{ read a b; read c e; } <"$B/log/synth_chk.txt"
record K5 synthese_HNAP_DBG0_ohne_module "${a:-0}" "${b:-keine_ausgabe}"
record K5 synthese_HNAP_DBG1_mit_modulen "${c:-0}" "${e:-keine_ausgabe}"

# ---------------------------------------------------------------- informativ: echtes hnap_rx_backend
{
    echo "Z rx_backend sha256=$(sha256sum "$rtl/hnap_rx_backend.v" | cut -c1-16) kompilat=$([ -x "$B/obj_rxbe/tb_ap32" ] && echo ja || echo nein)"
    for L in base ext; do
        if [ -f "$R/fec_${L}_rxbe.out" ]; then
            python3 "$here/ap32_check.py" fec "$G/fec_$L.exp" "$R/fec_${L}_rxbe.out" "$G/fec_$L.meta" 2>&1 | sed 's/^/Z /'
        else
            echo "Z FAIL fec_${L}_rxbe nicht_gelaufen"
        fi
    done
} >"$B/rxbe.txt"
cat "$B/rxbe.txt" >>"$B/info.txt"

# ---------------------------------------------------------------- Zusammenfassung
: >"$B/criteria.txt"
total_fail=0
for k in $KS; do
    st=PASS; [ ${kfail[$k]} -ne 0 ] && st=FAIL
    [ ${kcnt[$k]} -eq 0 ] && st=FAIL
    echo "$k $st pruefungen=${kcnt[$k]} fehlgeschlagen=${kfail[$k]}" | tee -a "$B/criteria.txt"
    [ "$st" = FAIL ] && total_fail=$((total_fail + 1))
done
n_all=$(grep -c . "$B/checks.txt"); n_bad=$(grep -c ' FAIL ' "$B/checks.txt")
echo "HNAP_TB_RESULT ap32 $([ $total_fail -eq 0 ] && echo PASS || echo FAIL) checks=$n_all failed=$n_bad" | tee -a "$B/criteria.txt"
[ $total_fail -eq 0 ] && exit 0 || exit 1
