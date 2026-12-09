#!/usr/bin/env bash
# run_ap00.sh - Abnahme AP-00 (PLAN §3 "AP-00"). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K1  sha256sum -c aller 238 Vektordateien ok
#   K2  Rundlauf s1_fecin_bytes.txt -> vec2hex.py -> $readmemh -> Testbench -> Datei bytegleich
#       (beide Strobe-Raster, identische Ausgaben)
#   K3  Negativprobe mit einem verfaelschten Byte liefert Exit-Code != 0
#   K4  run_all.sh meldet 0 bzw. 1 korrekt
#   K5  lint.sh laeuft mit iverilog, verilator und xvlog auf einer Beispieldatei
# Jede Einzelpruefung schreibt eine Zeile "<Kriterium> <PASS|FAIL> <Name> <Messwert>" nach
# build/checks.txt; build/criteria.txt fasst je Kriterium zusammen. Bewertet werden nur
# Exit-Codes und Dateivergleiche (cmp), keine Textsuche in Werkzeugausgaben.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
vec=$ref/vectors/dl_mcs0/s1_fecin_bytes.txt
vecrel=./dl_mcs0/s1_fecin_bytes.txt
V2H=$fpga/tools/vec2hex.py
LINT=$fpga/tools/lint.sh
RUNALL=$fpga/tb/run_all.sh
B=$here/build
E=$here/expect

case "$B" in
    */tb/ap00/build) ;;
    *) echo "run_ap00.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" || exit 99
: >"$B/checks.txt"

declare -A kfail=([K1]=0 [K2]=0 [K3]=0 [K4]=0 [K5]=0)
declare -A kcnt=([K1]=0 [K2]=0 [K3]=0 [K4]=0 [K5]=0)

# record <K> <name> <ok:0|1> <messwert>
record() {
    kcnt[$1]=$((${kcnt[$1]} + 1))
    if [ "$3" -eq 1 ]; then
        echo "$1 PASS $2 $4" | tee -a "$B/checks.txt"
    else
        echo "$1 FAIL $2 $4" | tee -a "$B/checks.txt"
        kfail[$1]=$((${kfail[$1]} + 1))
    fi
}

# rc_is <K> <name> <erwartet: Zahl | nz> <kommando...>   (Ausgabe nach build/log/<name>.log)
rc_is() {
    local k=$1 name=$2 want=$3 rc ok=0
    shift 3
    "$@" >"$B/log/$name.log" 2>&1
    rc=$?
    if [ "$want" = nz ]; then
        [ $rc -ne 0 ] && ok=1
    else
        [ $rc -eq "$want" ] && ok=1
    fi
    record "$k" "$name" $ok "rc=$rc(soll:$want)"
    return 0
}

# same <K> <name> <datei_a> <datei_b>
same() {
    local ok=0
    cmp -s "$3" "$4" && ok=1
    record "$1" "$2" $ok "cmp:$(basename "$3")=$(basename "$4")"
}

# ---------------------------------------------------------------- K1 Pruefsummen
n_sum=$(wc -l <"$ref/vectors/SHA256SUMS")
n_txt=$(find "$ref/vectors" -name '*.txt' | wc -l)
( cd "$ref/vectors" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && [ "$n_sum" -eq 238 ] && [ "$n_txt" -eq 238 ] && ok=1
record K1 sha256_238 $ok "rc=$rc,eintraege=$n_sum,dateien=$n_txt"

# Empfindlichkeit der Pruefung: Kopie einer Datei, 1 Byte veraendert -> muss scheitern
mkdir -p "$B/shaneg/dl_mcs0"
cp "$vec" "$B/shaneg/dl_mcs0/"
grep -F -- "  $vecrel" "$ref/vectors/SHA256SUMS" >"$B/shaneg/SHA256SUMS"
rc_is K1 sha256_kopie_ok 0 sh -c "cd '$B/shaneg' && sha256sum -c --quiet SHA256SUMS"
python3 "$here/corrupt.py" raw "$vec" "$B/shaneg/dl_mcs0/s1_fecin_bytes.txt" 300 01
rc_is K1 sha256_kopie_verfaelscht nz sh -c "cd '$B/shaneg' && sha256sum -c --quiet SHA256SUMS"

# ---------------------------------------------------------------- K2 Rundlauf
rc_is K2 vec2hex_vorwaerts 0 python3 "$V2H" "$vec" "$B/s1"
rc_is K2 vec2hex_zweiter_lauf 0 python3 "$V2H" "$vec" "$B/s1b"
for x in hex idx hdr meta; do same K2 vec2hex_deterministisch_$x "$B/s1.$x" "$B/s1b.$x"; done
# unabhaengig von vec2hex.py: Datenzeilen der Quelle == Datenworte der .hex
grep -v '^#' "$vec" >"$B/src_data.txt"
grep -v '^//' "$B/s1.hex" >"$B/s1_data.txt"
same K2 hex_gleich_quelldaten "$B/src_data.txt" "$B/s1_data.txt"
# Rueckweg ohne Simulation
rc_is K2 vec2hex_rueckwaerts 0 python3 "$V2H" --reverse "$B/s1" "$B/s1_direct.txt"
same K2 rundlauf_ohne_sim_bytegleich "$B/s1_direct.txt" "$vec"

NWORDS=$(sed -n 's/^NWORDS=//p' "$B/s1.meta")
NREC=$(sed -n 's/^NREC=//p' "$B/s1.meta")
NF=$(sed -n 's/^NF=//p' "$B/s1.meta")
rc_is K2 iverilog_tb 0 iverilog -g2001 -Wall -o "$B/tb_ap00.vvp" \
    "-Ptb_ap00.NWORDS=${NWORDS:-0}" "-Ptb_ap00.NREC=${NREC:-0}" "-Ptb_ap00.NF=${NF:-0}" \
    "$here/tb_ap00.v" "$here/ap00_passthru.v" \
    "$fpga/tb/common/hnap_tb_strobe.v" "$fpga/tb/common/hnap_tb_cmp.v" "$fpga/tb/common/hnap_tb_vecrd.v"

# sim <name> <stimulus.hex> <sollwert.hex> <strobe-modus> [weitere plusargs]
sim() {
    local name=$1 stim=$2 exp=$3 mode=$4
    shift 4
    vvp -n "$B/tb_ap00.vvp" "+vec_hex=$stim" "+vec_idx=$B/s1.idx" "+cmp_exp=$exp" \
        "+cmp_rpt=$B/$name.cmp.rpt" "+out_hex=$B/$name.out.hex" "+out_idx=$B/$name.out.idx" \
        "+tb_rpt=$B/$name.tb.rpt" "+hnap_strobe_mode=$mode" "$@"
}

for m in 0 1; do
    rc_is K2 sim_modus$m 0 sim rt$m "$B/s1.hex" "$B/s1.hex" $m
    same K2 sim_modus${m}_vergleichsbericht "$B/rt$m.cmp.rpt" "$E/cmp_pass.rpt"
    same K2 sim_modus${m}_strobe_raster "$B/rt$m.tb.rpt" "$E/tb_m$m.rpt"
    rc_is K2 sim_modus${m}_rueckwaerts 0 python3 "$V2H" --reverse --hex "$B/rt$m.out.hex" \
        --idx "$B/rt$m.out.idx" "$B/s1" "$B/rt$m.txt"
    same K2 rundlauf_modus${m}_bytegleich "$B/rt$m.txt" "$vec"
done
same K2 strobe_vertrag_hex_identisch "$B/rt0.out.hex" "$B/rt1.out.hex"
same K2 strobe_vertrag_idx_identisch "$B/rt0.out.idx" "$B/rt1.out.idx"

# Alle 238 Dateien: Datensatzdateien (D09 §8.2) muessen bytegleich rundlaufen (prueft auch
# die Formate sN/uN/f32 und mehrspaltige Zeilen); die Text-/Tabellendateien ohne
# Datensatzformat (Liste unten, D09 §8.3-8.5) muss vec2hex.py mit Exit-Code 2 ablehnen.
mkdir -p "$B/all"
n_rt=0; n_rt_bad=0; n_rej=0; n_rej_bad=0; i=0
while IFS= read -r f; do
    i=$((i + 1))
    pre="$B/all/v$i"
    case "$(basename "$f")" in
        cfg.txt|summary.txt|r5_result.txt|events.txt|dl_assign.txt)
            python3 "$V2H" "$f" "$pre" >/dev/null 2>&1
            if [ $? -eq 2 ]; then n_rej=$((n_rej + 1)); else n_rej_bad=$((n_rej_bad + 1)); echo "nicht abgelehnt: $f" >>"$B/log/all.log"; fi ;;
        *)
            if python3 "$V2H" "$f" "$pre" >>"$B/log/all.log" 2>&1 &&
               python3 "$V2H" --reverse "$pre" "$pre.txt" >>"$B/log/all.log" 2>&1 &&
               cmp -s "$pre.txt" "$f"; then
                n_rt=$((n_rt + 1))
            else
                n_rt_bad=$((n_rt_bad + 1)); echo "Rundlauf ungleich: $f" >>"$B/log/all.log"
            fi ;;
    esac
done < <(find "$ref/vectors" -name '*.txt' | sort)
ok=0; [ $n_rt_bad -eq 0 ] && [ $n_rej_bad -eq 0 ] && [ $((n_rt + n_rej)) -eq 238 ] && ok=1
record K2 rundlauf_alle_vektoren $ok "bytegleich=$n_rt,ungleich=$n_rt_bad,abgelehnt_wie_erwartet=$n_rej,falsch_behandelt=$n_rej_bad"

# ---------------------------------------------------------------- K3 Negativproben
# N1: ein Byte des Stimulus verfaelscht (Wort 100, Bit 0), Sollwerte unveraendert
rc_is K3 corrupt_xor01 0 python3 "$here/corrupt.py" hex "$B/s1.hex" "$B/neg_x01.hex" 100 01
rc_is K3 neg_sim_ein_byte nz sim neg1 "$B/neg_x01.hex" "$B/s1.hex" 0
same K3 neg_sim_bericht_wort100 "$B/neg1.cmp.rpt" "$E/cmp_fail_100.rpt"
# N2: dasselbe auf Dateiebene - Rueckwandlung der verfaelschten .hex gegen das Original
rc_is K3 neg_rueckwaerts 0 python3 "$V2H" --reverse --hex "$B/neg_x01.hex" "$B/s1" "$B/neg_x01.txt"
rc_is K3 neg_datei_cmp nz cmp -s "$B/neg_x01.txt" "$vec"
ndiff=$(cmp -l "$B/neg_x01.txt" "$vec" 2>/dev/null | wc -l)
ok=0; [ "$ndiff" -eq 1 ] && ok=1
record K3 neg_datei_genau_ein_byte $ok "abweichende_bytes=$ndiff"
# N3: Sollwertdatei um ein Wort gekuerzt
head -n -1 "$B/s1.hex" >"$B/short.hex"
rc_is K3 neg_sim_sollwerte_kurz nz sim neg3 "$B/s1.hex" "$B/short.hex" 0
same K3 neg_sim_sollwerte_kurz_bericht "$B/neg3.cmp.rpt" "$E/cmp_fail_short.rpt"
# N4/N5: Toleranz und Maske von hnap_tb_cmp (Wort 100 = 0x8d)
rc_is K3 corrupt_plus1 0 python3 "$here/corrupt.py" hex "$B/s1.hex" "$B/neg_p1.hex" 100 +1
rc_is K3 tol0_plus1_scheitert nz sim tol0 "$B/neg_p1.hex" "$B/s1.hex" 0
rc_is K3 tol1_plus1_besteht 0 sim tol1 "$B/neg_p1.hex" "$B/s1.hex" 0 +cmp_tol=1
rc_is K3 corrupt_plus2 0 python3 "$here/corrupt.py" hex "$B/s1.hex" "$B/neg_p2.hex" 100 +2
rc_is K3 tol1_plus2_scheitert nz sim tol1b "$B/neg_p2.hex" "$B/s1.hex" 0 +cmp_tol=1
rc_is K3 corrupt_xor80 0 python3 "$here/corrupt.py" hex "$B/s1.hex" "$B/neg_x80.hex" 100 80
rc_is K3 maske_ff_bit7_scheitert nz sim mskff "$B/neg_x80.hex" "$B/s1.hex" 0
rc_is K3 maske_7f_bit7_besteht 0 sim msk7f "$B/neg_x80.hex" "$B/s1.hex" 0 +cmp_mask=7f
rc_is K3 maske_7f_bit0_scheitert nz sim msk7fb "$B/neg_x01.hex" "$B/s1.hex" 0 +cmp_mask=7f
# N6/N7: vec2hex.py lehnt Dateien ab, deren Datenzeilenzahl nicht zu len=N passt
head -n -1 "$vec" >"$B/trunc.txt"
rc_is K3 vec2hex_zu_kurz 2 python3 "$V2H" "$B/trunc.txt" "$B/trunc"
{ cat "$vec"; echo "00"; } >"$B/extra.txt"
rc_is K3 vec2hex_zu_lang 2 python3 "$V2H" "$B/extra.txt" "$B/extra"

# ---------------------------------------------------------------- K4 run_all.sh
for fx in all_pass:0 one_fail:1 two_fail:2; do
    name=${fx%%:*}; want=${fx##*:}
    HNAP_RUN_LOGDIR="$B/runall_$name" "$RUNALL" -d "$here/fixture/$name" >"$B/runall_$name.out" 2>"$B/log/runall_$name.err"
    rc=$?
    ok=0; [ $rc -eq "$want" ] && ok=1
    record K4 runall_$name $ok "rc=$rc(soll:$want)"
    same K4 runall_${name}_ausgabe "$B/runall_$name.out" "$E/runall_$name.txt"
done
rc_is K4 runall_fehlendes_paket 1 env HNAP_RUN_LOGDIR="$B/runall_missing" "$RUNALL" -d "$here/fixture/all_pass" p1 gibt_es_nicht

# ---------------------------------------------------------------- K5 lint.sh
# lint <name> <erwarteter rc> <erwartete letzte Zeile> <argumente...>
lint() {
    local name=$1 want=$2 exp=$3 rc ok=0
    shift 3
    "$LINT" "$@" >"$B/log/lint_$name.log" 2>&1
    rc=$?
    [ $rc -eq "$want" ] && ok=1
    record K5 lint_$name $ok "rc=$rc(soll:$want)"
    tail -n 1 "$B/log/lint_$name.log" >"$B/lint_$name.last"
    same K5 lint_${name}_stufen "$B/lint_$name.last" "$E/$exp"
}
lint beispiel_passthru 0 lint_pass.txt "$here/ap00_passthru.v"
lint tb_strobe 0 lint_pass.txt --tb "$fpga/tb/common/hnap_tb_strobe.v"
lint tb_cmp 0 lint_pass.txt --tb "$fpga/tb/common/hnap_tb_cmp.v"
lint tb_vecrd 0 lint_pass.txt --tb "$fpga/tb/common/hnap_tb_vecrd.v"
lint tb_ap00 0 lint_pass.txt --tb -t tb_ap00 "$here/tb_ap00.v" "$here/ap00_passthru.v" \
    "$fpga/tb/common/hnap_tb_strobe.v" "$fpga/tb/common/hnap_tb_cmp.v" "$fpga/tb/common/hnap_tb_vecrd.v"
lint neg_ubd 1 lint_neg_ubd.txt "$here/lint_neg/lint_neg_ubd.v"
lint neg_width 1 lint_neg_width.txt "$here/lint_neg/lint_neg_width.v"
lint neg_syntax 3 lint_neg_syntax.txt "$here/lint_neg/lint_neg_syntax.v"
rc_is K5 lint_fehlendes_werkzeug 1 env XVLOG=/nonexistent/xvlog "$LINT" "$here/ap00_passthru.v"

# ---------------------------------------------------------------- Zusammenfassung
total_fail=0
: >"$B/criteria.txt"
for k in K1 K2 K3 K4 K5; do
    if [ "${kfail[$k]}" -eq 0 ] && [ "${kcnt[$k]}" -gt 0 ]; then
        echo "$k PASS pruefungen=${kcnt[$k]} fehlgeschlagen=0" | tee -a "$B/criteria.txt"
    else
        echo "$k FAIL pruefungen=${kcnt[$k]} fehlgeschlagen=${kfail[$k]}" | tee -a "$B/criteria.txt"
        total_fail=$((total_fail + 1))
    fi
done
if [ $total_fail -eq 0 ]; then
    echo "HNAP_TB_RESULT ap00 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap00 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
