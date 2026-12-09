#!/usr/bin/env bash
# run_ap11.sh - Abnahme AP-11 (PLAN §3 "AP-11"). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K1  Ebene A: s1_fecin_bits -> hnap_conv_enc -> s2_fecout_bits, 0 Bitabweichungen in allen
#       10 TX-Saetzen (dl_mix, dl_mcs0..6, ul_mix, ul_rach), alle Datensaetze aller kind
#   K2  Blocklaengen 1008/1000/2016/2008/3024/3016/4032 (MCS 0..6), 112 (DLCTRL), 64
#       (Sync-Info, ULCTRL, RACH): je Datensatz gegen das Laengenfeld der Sollwertdatei und
#       die Menge der vorkommenden (kind, mcs, len_ein, len_aus) gegen expect/lengths.txt
#   K3  Handshake-Vertrag: identische Ausgaben bei in_valid dauernd, mit Pseudozufallsluecken
#       und mit einem Bit je smp_stb in beiden Strobe-Rastern (128 fest, 390/391)
#   K4  Negativproben liefern Exit-Code != 0
#   K5  Drei Werkzeugstufen (iverilog, verilator, xvlog) fuer RTL und Testbench
#   K0  Pruefsummen der Vektoren (PLAN §1 Regel 7)
# Bewertet werden nur Exit-Codes und Dateivergleiche (cmp), keine Textsuche in Ausgaben.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
V2H=$fpga/tools/vec2hex.py
LINT=$fpga/tools/lint.sh
B=$here/build
E=$here/expect
SETS="dl_mix dl_mcs0 dl_mcs1 dl_mcs2 dl_mcs3 dl_mcs4 dl_mcs5 dl_mcs6 ul_mix ul_rach"
# Strobe-Betrieb (ein Bit je smp_stb) kostet bis zu 391 Takte je Bit: alle Saetze ausser
# den beiden langen Mix-Saetzen (deren kind/mcs-Kombinationen kommen in den uebrigen vor,
# bis auf ulslot/ulctrl - die laufen in den Modi 0 und 1).
STB_SETS=${AP11_STB_SETS:-"dl_mcs0 dl_mcs1 dl_mcs2 dl_mcs3 dl_mcs4 dl_mcs5 dl_mcs6 ul_rach"}

case "$B" in
    */tb/ap11/build) ;;
    *) echo "run_ap11.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" || exit 99
: >"$B/checks.txt"

KS="K0 K1 K2 K3 K4 K5"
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

# ---------------------------------------------------------------- K0 Pruefsummen
rc_is K0 sha256 0 sh -c "cd '$ref/vectors' && sha256sum -c --quiet SHA256SUMS"

# ---------------------------------------------------------------- K5 Lint
rc_is K5 lint_rtl 0 "$LINT" "$fpga/rtl/hnap_conv_enc.v"
rc_is K5 lint_tb 0 "$LINT" --tb -t tb_ap11 "$here/tb_ap11.v" "$fpga/rtl/hnap_conv_enc.v" \
    "$fpga/tb/common/hnap_tb_strobe.v" "$fpga/tb/common/hnap_tb_cmp.v"

# ---------------------------------------------------------------- Kompilat
rc_is K1 iverilog_tb 0 iverilog -g2001 -Wall -o "$B/tb_ap11.vvp" \
    "$here/tb_ap11.v" "$fpga/rtl/hnap_conv_enc.v" \
    "$fpga/tb/common/hnap_tb_strobe.v" "$fpga/tb/common/hnap_tb_cmp.v"

# sim <name> <stim-praefix> <soll.hex> <soll.idx> <gap> [plusargs]
sim() {
    local name=$1 stim=$2 exph=$3 expi=$4 gap=$5
    shift 5
    vvp -n "$B/tb_ap11.vvp" "+stim_hex=$stim.hex" "+stim_idx=$stim.idx" "+cmp_exp=$exph" \
        "+exp_idx=$expi" "+cmp_rpt=$B/$name.cmp.rpt" "+out_file=$B/$name.out" \
        "+len_rpt=$B/$name.len" "+tb_rpt=$B/$name.tb.rpt" "+gap_mode=$gap" "$@"
}

# ---------------------------------------------------------------- K1/K2/K3 je Satz
tot_in=0; tot_out=0; tot_rec=0
: >"$B/all.len"
for s in $SETS; do
    vin=$ref/vectors/$s/s1_fecin_bits.txt
    vout=$ref/vectors/$s/s2_fecout_bits.txt
    rc_is K1 ${s}_vec2hex_ein 0 python3 "$V2H" "$vin" "$B/$s.s1"
    rc_is K1 ${s}_vec2hex_soll 0 python3 "$V2H" "$vout" "$B/$s.s2"
    # Sollzahlen unabhaengig von vec2hex.py und von der Testbench aus den Vektordateien
    n_in=$(grep -vc '^#' "$vin"); n_out=$(grep -vc '^#' "$vout"); n_rec=$(grep -c '^#' "$vout")
    tot_in=$((tot_in + n_in)); tot_out=$((tot_out + n_out)); tot_rec=$((tot_rec + n_rec))
    echo "PASS $n_out $n_out 0 -1" >"$B/$s.cmp.want"
    rc_is K1 ${s}_sim_gap0 0 sim $s.g0 "$B/$s.s1" "$B/$s.s2.hex" "$B/$s.s2.idx" 0
    same K1 ${s}_gap0_0_abweichungen_${n_out}_bits "$B/$s.g0.cmp.rpt" "$B/$s.cmp.want"
    # Blockdauer bei dauerndem in_valid: jede = len + 1 Takte (letztes Feld des Berichts = 0)
    read -r _ _ r_rec r_in r_out r_max r_off <"$B/$s.g0.tb.rpt"
    ok=0; [ "${r_rec:-x}" = "$n_rec" ] && [ "${r_in:-x}" = "$n_in" ] && [ "${r_out:-x}" = "$n_out" ] && [ "${r_off:-x}" = 0 ] && ok=1
    record K1 ${s}_gap0_zaehler $ok "datensaetze=${r_rec:-?}/$n_rec,bits_ein=${r_in:-?}/$n_in,bits_aus=${r_out:-?}/$n_out,max_takte_je_block=${r_max:-?},bloecke_ungleich_len+1=${r_off:-?}"
    rc_is K3 ${s}_sim_gap1 0 sim $s.g1 "$B/$s.s1" "$B/$s.s2.hex" "$B/$s.s2.idx" 1
    same K3 ${s}_gap1_0_abweichungen "$B/$s.g1.cmp.rpt" "$B/$s.cmp.want"
    same K3 ${s}_gap1_ausgabe_identisch "$B/$s.g0.out" "$B/$s.g1.out"
    read -r _ _ _ _ _ g1max _ <"$B/$s.g1.tb.rpt"
    record K3 ${s}_gap1_messwert 1 "max_takte_je_block=${g1max:-?}"
    # Laengen: Ausgabe der Testbench (je Datensatz bereits gegen s2-Index geprueft)
    same K2 ${s}_laengen_gap0_gap1 "$B/$s.g0.len" "$B/$s.g1.len"
    n_len=$(wc -l <"$B/$s.g0.len")
    ok=0; [ "$n_len" -eq "$n_rec" ] && ok=1
    record K2 ${s}_laengen_je_datensatz $ok "datensaetze_mit_soll_laenge=$n_len/$n_rec"
    cat "$B/$s.g0.len" >>"$B/all.len"
done
record K1 summe 1 "saetze=10,datensaetze=$tot_rec,bits_ein=$tot_in,codebits=$tot_out"

for s in $STB_SETS; do
    n_out=$(grep -vc '^#' "$ref/vectors/$s/s2_fecout_bits.txt")
    for m in 0 1; do
        rc_is K3 ${s}_sim_strobe$m 0 sim $s.st$m "$B/$s.s1" "$B/$s.s2.hex" "$B/$s.s2.idx" 2 "+hnap_strobe_mode=$m"
        same K3 ${s}_strobe${m}_0_abweichungen "$B/$s.st$m.cmp.rpt" "$B/$s.cmp.want"
        same K3 ${s}_strobe${m}_ausgabe_identisch "$B/$s.g0.out" "$B/$s.st$m.out"
        read -r _ _ _ _ _ stmax _ <"$B/$s.st$m.tb.rpt"
        record K3 ${s}_strobe${m}_messwert 1 "max_takte_je_block=${stmax:-?}"
    done
done

# ---------------------------------------------------------------- K2 Laengentabelle
LC_ALL=C sort -u "$B/all.len" >"$B/all.len.uniq"
same K2 laengentabelle_alle_kind_mcs "$B/all.len.uniq" "$E/lengths.txt"
# dieselbe Tabelle unabhaengig von der Simulation direkt aus den Kopfzeilen der Vektoren
python3 "$here/hdr_lengths.py" "$ref/vectors" $SETS >"$B/hdr.len.uniq" 2>"$B/log/hdr_lengths.log"
same K2 laengentabelle_aus_kopfzeilen "$B/hdr.len.uniq" "$E/lengths.txt"

# ---------------------------------------------------------------- K4 Negativproben
COR=$here/corrupt.py
s=dl_mcs1
# N1: ein Stimulusbit gekippt (Bit 100 des ersten Slots)
rc_is K4 n1_corrupt 0 python3 "$COR" "$B/$s.s1.hex" "$B/neg1.s1.hex" 100
cp "$B/$s.s1.idx" "$B/neg1.s1.idx"
rc_is K4 n1_stimulusbit_gekippt nz sim neg1 "$B/neg1.s1" "$B/$s.s2.hex" "$B/$s.s2.idx" 0
# N2: ein Sollbit gekippt (letztes Codebit des ersten Blocks = Auffuellung/Tail-Bereich)
rc_is K4 n2_corrupt 0 python3 "$COR" "$B/$s.s2.hex" "$B/neg2.s2.hex" 999
rc_is K4 n2_sollbit_gekippt nz sim neg2 "$B/$s.s1" "$B/neg2.s2.hex" "$B/$s.s2.idx" 0
echo "FAIL $(grep -vc '^#' "$ref/vectors/$s/s2_fecout_bits.txt") $(grep -vc '^#' "$ref/vectors/$s/s2_fecout_bits.txt") 1 999" >"$B/neg2.want"
same K4 n2_genau_ein_fehler_bei_999 "$B/neg2.cmp.rpt" "$B/neg2.want"
# N3/N4: falsche Rate
rc_is K4 n3_rate12_statt_34 nz sim neg3 "$B/$s.s1" "$B/$s.s2.hex" "$B/$s.s2.idx" 0 +force_punct=0
rc_is K4 n4_rate34_statt_12 nz sim neg4 "$B/dl_mcs0.s1" "$B/dl_mcs0.s2.hex" "$B/dl_mcs0.s2.idx" 0 +force_punct=1
# N5: Sollwertdatei um ein Wort gekuerzt
head -n -1 "$B/$s.s2.hex" >"$B/neg5.s2.hex"
rc_is K4 n5_sollwerte_gekuerzt nz sim neg5 "$B/$s.s1" "$B/neg5.s2.hex" "$B/$s.s2.idx" 0
# N6: Laengenfeld eines Datensatzes im Sollwert-Index veraendert (Wort 1 = Laenge Datensatz 0)
rc_is K4 n6_corrupt 0 python3 "$COR" "$B/$s.s2.idx" "$B/neg6.s2.idx" 1
rc_is K4 n6_soll_laenge_veraendert nz sim neg6 "$B/$s.s1" "$B/$s.s2.hex" "$B/neg6.s2.idx" 0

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
    echo "HNAP_TB_RESULT ap11 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap11 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
