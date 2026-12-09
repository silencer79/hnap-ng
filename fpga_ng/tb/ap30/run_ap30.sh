#!/usr/bin/env bash
# run_ap30.sh - Abnahme AP-30 (PLAN §3 "AP-30"). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K1  FIFO: 10^6 Worte bei 8,192 : 100 MHz und 245,76 : 100 MHz (je beide Richtungen) ohne
#       Verlust/Duplikat, full/empty korrekt
#   K2  Ratenwandler exakt gegen den Python-FIR (ap30_fir.py, Koeffizienten rtl/rom/fir129.hex)
#   K3  Schleife x8 -> /8: exakt gegen den Python-FIR; Gruppenlaufzeit gemessen; Welligkeit
#       +-80 kHz <= 0,5 dB; Gleichverstaerkung laut RATE_SHIFT
#   K4  Taktbedarf je 256-kHz-Abtastwert <= 160 (RX und TX); Lauf bei 160 fest und 390/391
#       identisch; bei 128 meldet err_ovr die Verletzung
#   K5  drei Werkzeugstufen (tools/lint.sh) fuer RTL und Testbenches
#   K6  Negativproben: jede Mutation an RTL bzw. Koeffizienten-ROM faellt auf
#   K7  Verbund beider FIFOs und Ratenwandler mit zwei Takten (zusaetzlich zum PLAN)
# Jede Einzelpruefung: Zeile "<K> <PASS|FAIL> <name> <messwert>" in build/checks.txt;
# build/criteria.txt fasst zusammen. Bewertet werden Exit-Codes, Dateivergleiche (cmp) und
# KEY=VALUE-Messdateien, keine Textsuche in Werkzeugausgaben.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
rtl=$fpga/rtl
rom=$fpga/rtl/rom
C=$fpga/tb/common
LINT=$fpga/tools/lint.sh
B=$here/build
JOBS=${AP30_JOBS:-12}
NWORDS=${AP30_NWORDS:-1000000}
ADI_COE=/home/kevin/Original/ADI/hdl/library/util_fir_int/coefile_int.coe

case "$B" in
    */tb/ap30/build) ;;
    *) echo "run_ap30.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" "$B/jobs" "$B/rc" "$B/mut" || exit 99
: >"$B/checks.txt"

KS="K1 K2 K3 K4 K5 K6 K7"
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
}
same() {     # <K> <name> <a> <b>
    local ok=0
    cmp -s "$3" "$4" && ok=1
    record "$1" "$2" $ok "cmp:$(basename "$3")=$(basename "$4")"
}
val() {      # <datei> <key>  -> Wert oder leer
    [ -r "$1" ] && sed -n "s/^$2=//p" "$1" | head -n 1
}
jobrc() {    # <name> -> Exit-Code des Jobs oder 999
    if [ -r "$B/rc/$1" ]; then cat "$B/rc/$1"; else echo 999; fi
}
num_is() {   # <K> <name> <wert> <op> <grenze>
    local ok=0
    case "$3" in ''|*[!0-9-]*) ;; *) [ "$3" "$4" "$5" ] && ok=1 ;; esac
    record "$1" "$2" $ok "wert=${3:-fehlt}(soll:$4 $5)"
}
# job <name> <kommando als Text>: Skript, das seinen Exit-Code nach build/rc/<name> schreibt
job() {
    local name=$1
    shift
    {
        echo "#!/usr/bin/env bash"
        echo "cd '$rom' || exit 98"
        echo "( $* ) >'$B/log/$name.log' 2>&1"
        echo "echo \$? >'$B/rc/$name'"
    } >"$B/jobs/$name.sh"
}

# ---------------------------------------------------------------- Vorbereitung
( cd "$fpga/ref/vectors" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256.log" 2>&1
record K2 vektoren_sha256 $([ $? -eq 0 ] && echo 1 || echo 0) "PLAN_Regel_7(AP-30_nutzt_nur_fir129.hex)"
if [ -r "$ADI_COE" ]; then
    rc_is K2 koeffizienten_rom 0 python3 "$here/ap30_check.py" coef "$rom/fir129.hex" "$B/coef.meas" "$ADI_COE"
else
    rc_is K2 koeffizienten_rom 0 python3 "$here/ap30_check.py" coef "$rom/fir129.hex" "$B/coef.meas"
fi
rc_is K2 stimuli_und_sollwerte 0 python3 "$here/ap30_gen.py" "$B"
lay() { python3 -c "import json,sys; print(json.load(open('$B/layout.json'))['$1']['$2'])" 2>/dev/null; }
for x in rx_exp tx_exp loop7_exp loop0_exp; do grep -v '^//' "$B/$x.hex" >"$B/$x.dat" 2>/dev/null; done

# ---------------------------------------------------------------- K5 Lint
for m in hnap_afifo hnap_rate_rx hnap_rate_tx; do
    rc_is K5 lint_$m 0 "$LINT" -t $m "$rtl/$m.v"
done
rc_is K5 lint_tb_rx 0 "$LINT" --tb -t tb_ap30_rx "$here/tb_ap30_rx.v" "$rtl/hnap_rate_rx.v" "$C/hnap_tb_strobe.v" "$C/hnap_tb_cmp.v"
rc_is K5 lint_tb_tx 0 "$LINT" --tb -t tb_ap30_tx "$here/tb_ap30_tx.v" "$rtl/hnap_rate_tx.v" "$C/hnap_tb_strobe.v" "$C/hnap_tb_cmp.v"
rc_is K5 lint_tb_loop 0 "$LINT" --tb -t tb_ap30_loop "$here/tb_ap30_loop.v" "$rtl/hnap_rate_tx.v" "$rtl/hnap_rate_rx.v" "$C/hnap_tb_strobe.v" "$C/hnap_tb_cmp.v"
rc_is K5 lint_tb_fifo 0 "$LINT" --tb -t tb_ap30_fifo "$here/tb_ap30_fifo.v" "$rtl/hnap_afifo.v"
rc_is K5 lint_tb_sys 0 "$LINT" --tb -t tb_ap30_sys "$here/tb_ap30_sys.v" "$rtl/hnap_afifo.v" "$rtl/hnap_rate_rx.v" "$rtl/hnap_rate_tx.v"

# ---------------------------------------------------------------- Kompilate
IV="iverilog -g2001 -Wall"
TBC="$C/hnap_tb_strobe.v $C/hnap_tb_cmp.v"
nsr=$(lay rx nstim); ner=$(lay rx nexp); nst=$(lay tx nstim); net=$(lay tx nexp)
ns7=$(lay loop7 nstim); ne7=$(lay loop7 nexp); ns0=$(lay loop0 nstim); ne0=$(lay loop0 nexp)
nsys=$(lay sys nstim)
rc_is K2 iverilog_tb_rx 0 $IV -o "$B/tb_rx.vvp" -Ptb_ap30_rx.NSTIM=${nsr:-0} -Ptb_ap30_rx.NEXP=${ner:-0} \
    "$here/tb_ap30_rx.v" "$rtl/hnap_rate_rx.v" $TBC
rc_is K2 iverilog_tb_tx 0 $IV -o "$B/tb_tx.vvp" -Ptb_ap30_tx.NSTIM=${nst:-0} -Ptb_ap30_tx.NEXP=${net:-0} \
    "$here/tb_ap30_tx.v" "$rtl/hnap_rate_tx.v" $TBC
rc_is K4 iverilog_tb_rx_cps128 0 $IV -o "$B/tb_rx128.vvp" -Ptb_ap30_rx.NSTIM=${nsr:-0} -Ptb_ap30_rx.NEXP=${ner:-0} \
    -Ptb_ap30_rx.CPS=128 "$here/tb_ap30_rx.v" "$rtl/hnap_rate_rx.v" $TBC
rc_is K4 iverilog_tb_tx_cps128 0 $IV -o "$B/tb_tx128.vvp" -Ptb_ap30_tx.NSTIM=${nst:-0} -Ptb_ap30_tx.NEXP=${net:-0} \
    -Ptb_ap30_tx.CPS=128 "$here/tb_ap30_tx.v" "$rtl/hnap_rate_tx.v" $TBC
rc_is K3 iverilog_tb_loop7 0 $IV -o "$B/tb_loop7.vvp" -Ptb_ap30_loop.NSTIM=${ns7:-0} -Ptb_ap30_loop.NEXP=${ne7:-0} \
    -Ptb_ap30_loop.PHASE=7 "$here/tb_ap30_loop.v" "$rtl/hnap_rate_tx.v" "$rtl/hnap_rate_rx.v" $TBC
rc_is K3 iverilog_tb_loop0 0 $IV -o "$B/tb_loop0.vvp" -Ptb_ap30_loop.NSTIM=${ns0:-0} -Ptb_ap30_loop.NEXP=${ne0:-0} \
    -Ptb_ap30_loop.PHASE=0 "$here/tb_ap30_loop.v" "$rtl/hnap_rate_tx.v" "$rtl/hnap_rate_rx.v" $TBC
rc_is K7 iverilog_tb_sys 0 $IV -o "$B/tb_sys.vvp" -Ptb_ap30_sys.NSTIM=${nsys:-0} \
    "$here/tb_ap30_sys.v" "$rtl/hnap_afifo.v" "$rtl/hnap_rate_rx.v" "$rtl/hnap_rate_tx.v"
rc_is K1 iverilog_tb_fifo 0 $IV -o "$B/tb_fifo.vvp" "$here/tb_ap30_fifo.v" "$rtl/hnap_afifo.v"
# 10^6 Worte: Verilator-Kompilat derselben Testbench (iverilog braucht dafuer ~15 min je Lauf)
rc_is K1 verilator_tb_fifo 0 verilator --binary --timing -Wno-fatal -Wno-WIDTH -Wno-STMTDLY -Wno-INITIALDLY -O2 \
    --Mdir "$B/vl_fifo" --top-module tb_ap30_fifo -o tb_fifo "$here/tb_ap30_fifo.v" "$rtl/hnap_afifo.v"

# ---------------------------------------------------------------- Jobs
# FIFO: halbe Perioden in fs: 100 MHz 5000000; 8,192 MHz 61035156; 245,76 MHz 2034505
FCFG="l8_to_fclk:61035156:5000000 l245_to_fclk:2034505:5000000 fclk_to_l8:5000000:61035156 fclk_to_l245:5000000:2034505"
for cfg in $FCFG; do
    n=${cfg%%:*}; r=${cfg#*:}; wh=${r%%:*}; rh=${r##*:}
    job fifo_$n "'$B/vl_fifo/tb_fifo' +wr_half_fs=$wh +rd_half_fs=$rh +nwords=$NWORDS +seed=7 +rpt='$B/fifo_$n.rpt'"
    job fifo_iv_$n "vvp -n '$B/tb_fifo.vvp' +wr_half_fs=$wh +rd_half_fs=$rh +nwords=5000 +seed=3 +rpt='$B/fifo_iv_$n.rpt'"
done
for m in 0 1; do
    for t in rx tx; do
        job ${t}_m$m "vvp -n '$B/tb_$t.vvp' +stim='$B/${t}_stim.hex' +cmp_exp='$B/${t}_exp.hex' +cmp_rpt='$B/${t}_m$m.cmp' +out='$B/${t}_m$m.out' +rpt='$B/${t}_m$m.rpt' +hnap_strobe_mode=$m"
    done
    for p in 7 0; do
        job loop${p}_m$m "vvp -n '$B/tb_loop$p.vvp' +stim='$B/loop${p}_stim.hex' +cmp_exp='$B/loop${p}_exp.hex' +cmp_rpt='$B/loop${p}_m$m.cmp' +out='$B/loop${p}_m$m.out' +rpt='$B/loop${p}_m$m.rpt' +hnap_strobe_mode=$m"
    done
done
for t in rx tx; do
    job ${t}_cps128 "vvp -n '$B/tb_${t}128.vvp' +stim='$B/${t}_stim.hex' +cmp_exp='$B/${t}_exp.hex' +cmp_rpt='$B/${t}_cps128.cmp' +out='$B/${t}_cps128.out' +rpt='$B/${t}_cps128.rpt' +hnap_strobe_mode=0"
done
for h in 5000000 10000000; do
    job sys_$h "vvp -n '$B/tb_sys.vvp' +stim='$B/sys_stim.hex' +dac='$B/sys_$h.dac' +adc='$B/sys_$h.adc' +rx='$B/sys_$h.rx' +rpt='$B/sys_$h.rpt' +clk_half_fs=$h"
done

# Mutanten
python3 "$here/ap30_mut.py" list >"$B/mut/list.txt" 2>"$B/log/mut_list.log"
while read -r name tgt; do
    d=$B/mut/$name
    mkdir -p "$d"
    case "$tgt" in
        afifo)
            job mut_$name "python3 '$here/ap30_mut.py' $name '$rtl/hnap_afifo.v' '$d/hnap_afifo.v' || exit 90; $IV -o '$d/tb.vvp' '$here/tb_ap30_fifo.v' '$d/hnap_afifo.v' || exit 91; vvp -n '$d/tb.vvp' +wr_half_fs=61035156 +rd_half_fs=5000000 +nwords=3000 +stall=100000 +rpt='$d/a.rpt'; a=\$?; vvp -n '$d/tb.vvp' +wr_half_fs=5000000 +rd_half_fs=2034505 +nwords=3000 +stall=100000 +rpt='$d/b.rpt'; b=\$?; echo \"sim_a=\$a sim_b=\$b\" >'$d/result'; [ \$a -ne 0 ] && [ \$a -lt 90 ] && [ \$b -ne 0 ] && [ \$b -lt 90 ] && exit 1; exit 0"
            ;;
        rx|tx)
            if [ "$tgt" = rx ]; then pn=${nsr:-0}; pe=${ner:-0}; else pn=${nst:-0}; pe=${net:-0}; fi
            job mut_$name "python3 '$here/ap30_mut.py' $name '$rtl/hnap_rate_$tgt.v' '$d/hnap_rate_$tgt.v' || exit 90; $IV -o '$d/tb.vvp' -Ptb_ap30_$tgt.NSTIM=$pn -Ptb_ap30_$tgt.NEXP=$pe '$here/tb_ap30_$tgt.v' '$d/hnap_rate_$tgt.v' $TBC || exit 91; vvp -n '$d/tb.vvp' +stim='$B/${tgt}_stim.hex' +cmp_exp='$B/${tgt}_exp.hex' +cmp_rpt='$d/cmp' +out='$d/out' +rpt='$d/rpt' +hnap_strobe_mode=0; a=\$?; echo \"sim=\$a\" >'$d/result'; [ \$a -ne 0 ] && [ \$a -lt 90 ] && exit 1; exit 0"
            ;;
        rom)
            job mut_$name "python3 '$here/ap30_mut.py' $name '$rom/fir129.hex' '$d/fir129.hex' || exit 90; cd '$d' || exit 92; vvp -n '$B/tb_rx.vvp' +stim='$B/rx_stim.hex' +cmp_exp='$B/rx_exp.hex' +cmp_rpt='$d/rx.cmp' +out='$d/rx.out' +rpt='$d/rx.rpt' +hnap_strobe_mode=0; a=\$?; vvp -n '$B/tb_tx.vvp' +stim='$B/tx_stim.hex' +cmp_exp='$B/tx_exp.hex' +cmp_rpt='$d/tx.cmp' +out='$d/tx.out' +rpt='$d/tx.rpt' +hnap_strobe_mode=0; b=\$?; echo \"sim_rx=\$a sim_tx=\$b\" >'$d/result'; [ \$a -ne 0 ] && [ \$a -lt 90 ] && [ \$b -ne 0 ] && [ \$b -lt 90 ] && exit 1; exit 0"
            ;;
    esac
done <"$B/mut/list.txt"

echo "run_ap30.sh: $(ls "$B/jobs" | wc -l) Simulationen, $JOBS parallel ..."
ls "$B"/jobs/*.sh | xargs -P "$JOBS" -n 1 bash

# ---------------------------------------------------------------- K1 FIFO
for cfg in $FCFG; do
    n=${cfg%%:*}
    for v in fifo fifo_iv; do
        if [ $v = fifo ]; then want=$NWORDS; else want=5000; fi
        r=$B/${v}_$n.rpt
        rc=$(jobrc ${v}_$n)
        ok=0
        [ "$rc" -eq 0 ] && [ "$(val "$r" read)" = "$want" ] && [ "$(val "$r" written)" = "$want" ] &&
            [ "$(val "$r" data_err)" = 0 ] && [ "$(val "$r" check_err)" = 0 ] &&
            [ "$(val "$r" occ_max)" = 16 ] && [ "$(val "$r" full_events)" -gt 0 ] &&
            [ "$(val "$r" empty_events)" -gt 0 ] && ok=1
        record K1 ${v}_$n $ok "rc=$rc,gelesen=$(val "$r" read),datenfehler=$(val "$r" data_err),flagfehler=$(val "$r" check_err),voll_ereignisse=$(val "$r" full_events),leer_ereignisse=$(val "$r" empty_events),abgewiesen_wr=$(val "$r" wr_blocked),abgewiesen_rd=$(val "$r" rd_blocked),fuellstand_max=$(val "$r" occ_max)"
    done
done
[ "$NWORDS" -ge 1000000 ]; record K1 wortzahl_mindestens_1e6 $([ "$NWORDS" -ge 1000000 ] && echo 1 || echo 0) "nwords=$NWORDS"

# ---------------------------------------------------------------- K2 Ratenwandler exakt
printf 'PASS %s %s 0 -1\n' "${ner:-x}" "${ner:-x}" >"$B/rx_cmp.want"
printf 'PASS %s %s 0 -1\n' "${net:-x}" "${net:-x}" >"$B/tx_cmp.want"
for t in rx tx; do
    for m in 0 1; do
        rc=$(jobrc ${t}_m$m)
        record K2 ${t}_modus${m}_sim $([ "$rc" -eq 0 ] && echo 1 || echo 0) "rc=$rc"
        same K2 ${t}_modus${m}_vergleichsbericht "$B/${t}_m$m.cmp" "$B/${t}_cmp.want"
        same K2 ${t}_modus${m}_ausgabe_gleich_python "$B/${t}_m$m.out" "$B/${t}_exp.dat"
    done
    rc_is K2 ${t}_gleichverstaerkung 0 python3 "$here/ap30_check.py" dc "$B/layout.json" $t "$B/${t}_m0.out" "$B/dc_$t.meas"
done

# ---------------------------------------------------------------- K3 Schleife
for p in 7 0; do
    eval "ne=\$ne$p"
    printf 'PASS %s %s 0 -1\n' "${ne:-x}" "${ne:-x}" >"$B/loop${p}_cmp.want"
    for m in 0 1; do
        rc=$(jobrc loop${p}_m$m)
        record K3 schleife_phase${p}_modus${m}_sim $([ "$rc" -eq 0 ] && echo 1 || echo 0) "rc=$rc"
        same K3 schleife_phase${p}_modus${m}_vergleichsbericht "$B/loop${p}_m$m.cmp" "$B/loop${p}_cmp.want"
        same K3 schleife_phase${p}_modus${m}_ausgabe_gleich_python "$B/loop${p}_m$m.out" "$B/loop${p}_exp.dat"
        python3 "$here/ap30_check.py" loop "$B/layout.json" loop$p "$B/loop${p}_stim.hex" "$B/loop${p}_m$m.out" \
            "$B/loop${p}_m$m.meas" >"$B/log/loop${p}_m${m}_check.log" 2>&1
        rc=$?
        mf=$B/loop${p}_m$m.meas
        record K3 schleife_phase${p}_modus${m}_messung $([ $rc -eq 0 ] && echo 1 || echo 0) \
            "rc=$rc,welligkeit_db=$(val "$mf" welligkeit_db)(soll:<=0.5),gruppenlaufzeit=$(val "$mf" gd_toene_mittel)_abtastwerte=$(val "$mf" gd_mikrosekunden)us,impuls_schwerpunkt=$(val "$mf" gd_impuls_schwerpunkt),dc_gewinn_db=$(val "$mf" gewinn_db_dc)"
    done
done

# ---------------------------------------------------------------- K4 Taktbedarf, Strobe-Vertrag
for t in rx tx; do
    for m in 0 1; do
        num_is K4 ${t}_modus${m}_taktbedarf "$(val "$B/${t}_m$m.rpt" lat_max)" -le 160
        num_is K4 ${t}_modus${m}_err_ovr "$(val "$B/${t}_m$m.rpt" err_ovr)" -eq 0
    done
    num_is K4 ${t}_modus0_strobe_abstand "$(val "$B/${t}_m0.rpt" gap_min)" -eq 160
    num_is K4 ${t}_modus1_strobe_abstand "$(val "$B/${t}_m1.rpt" gap_min)" -eq 390
    same K4 ${t}_160_und_390_391_identisch "$B/${t}_m0.out" "$B/${t}_m1.out"
    # Gegenprobe: bei 128 Takten reicht das Budget nicht, err_ovr muss es melden
    rc=$(jobrc ${t}_cps128)
    record K4 ${t}_cps128_scheitert $([ "$rc" -ne 0 ] && [ "$rc" -lt 90 ] && echo 1 || echo 0) "rc=$rc(soll:!=0)"
    num_is K4 ${t}_cps128_err_ovr_gemeldet "$(val "$B/${t}_cps128.rpt" err_ovr)" -gt 0
done
for p in 7 0; do
    same K4 schleife_phase${p}_160_und_390_391_identisch "$B/loop${p}_m0.out" "$B/loop${p}_m1.out"
    for m in 0 1; do
        num_is K4 schleife_phase${p}_modus${m}_err_ovr "$(val "$B/loop${p}_m$m.rpt" err_ovr)" -eq 0
    done
done

# ---------------------------------------------------------------- K6 Negativproben
n_mut=0; n_det=0
while read -r name tgt; do
    n_mut=$((n_mut + 1))
    rc=$(jobrc mut_$name)
    ok=0; [ "$rc" -eq 1 ] && ok=1 && n_det=$((n_det + 1))
    record K6 mutante_$name $ok "rc=$rc(1=erkannt),$(cat "$B/mut/$name/result" 2>/dev/null | tr ' ' ',')"
done <"$B/mut/list.txt"
record K6 mutanten_erkannt $([ $n_mut -ge 20 ] && [ $n_det -eq $n_mut ] && echo 1 || echo 0) "erkannt=$n_det,von=$n_mut"

# ---------------------------------------------------------------- K7 Verbund
for h in 5000000 10000000; do
    rc=$(jobrc sys_$h)
    r=$B/sys_$h.rpt
    record K7 verbund_${h}_sim $([ "$rc" -eq 0 ] && echo 1 || echo 0) \
        "rc=$rc,strobe_periode=$(val "$r" smp_period_min)..$(val "$r" smp_period_max),afifo_tx_rd_level=$(val "$r" txf_rd_level_min)..$(val "$r" txf_rd_level_max),afifo_tx_wr_level_max=$(val "$r" txf_wr_level_max),afifo_rx_level_max=$(val "$r" rxf_rd_level_max),fehler=$(val "$r" errors)"
    python3 "$here/ap30_check.py" sys "$B/sys_stim.hex" "$B/sys_$h.dac" "$B/sys_$h.adc" "$B/sys_$h.rx" "$B/sys_$h.meas" \
        >"$B/log/sys_${h}_check.log" 2>&1
    rc=$?
    record K7 verbund_${h}_gegen_python $([ $rc -eq 0 ] && echo 1 || echo 0) \
        "rc=$rc,schleifenverzug=$(val "$B/sys_$h.meas" schleifenverzug_abtastwerte)_abtastwerte"
done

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
    echo "HNAP_TB_RESULT ap30 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap30 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
