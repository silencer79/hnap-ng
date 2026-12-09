#!/usr/bin/env bash
# run_ap10.sh - Abnahme AP-10 (PLAN §3 "AP-10"). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  sha256sum -c der Vektoren (PLAN §1 Regel 7)
#   K1  CRC-Pruefwerte CRC8("123456789") = 0x23, CRC16 = 0xB4D3 (D01 §8)
#   K2  Golden 22 02 8a d6 c9 -> 57 und 80 80 -> 6c (D09 §10); dazu die weiteren
#       Dokumentwerte 07 00 -> e6, CRC8(5x00) = d7, CRC8(2x00) = 24, CRC16(2x00) = b001
#   K3  CRC: alle Datensaetze aller 10 TX-Saetze, 0 Abweichungen
#       (s0_prescramble_bytes: CRC8 = letztes Byte; s1_fecin_bytes: Datenslots CRC16 =
#       letzte 2 Bytes Big-Endian, ulctrl/rach CRC8, dlctrl/syncinfo nach Descrambler CRC8)
#   K4  Scrambler: s0 -> s1 fuer kind=dlctrl/syncinfo aller Saetze, tables/scramble_mask.txt
#   K5  m-Sequenz: 510 PN-Bits exakt (tables/pilot_pn.txt), nach rst und nach reset
#   K6  Zusatz Ebene A: CRC8/CRC16/Scrambler gegen die liquid-Bibliothek (REF/prefix),
#       Nachrichtenlaengen 1..64 (ap10_cref.c)
#   K7  Strobe-Vertrag (PLAN §1 Regel 5): Ausgaben bei 128 fest, 390/391 und 1 Takt je
#       Wort identisch
#   K8  Negativproben: verfaelschter Stimulus/Sollwert und RTL-Mutanten -> Exit-Code != 0
#   K9  Lint (PLAN §1 Regel 4): iverilog, verilator, xvlog fuer RTL und Testbenches
# Jede Einzelpruefung schreibt "<Kriterium> <PASS|FAIL> <Name> <Messwert>" nach
# build/checks.txt; build/criteria.txt fasst je Kriterium zusammen. Bewertet werden nur
# Exit-Codes und Dateivergleiche (cmp), keine Textsuche in Werkzeugausgaben.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
V=$ref/vectors
V2H=$fpga/tools/vec2hex.py
LINT=$fpga/tools/lint.sh
PREP=$here/ap10_prep.py
G=$here/golden
B=$here/build
RTL=$fpga/rtl
COMMON="$fpga/tb/common/hnap_tb_strobe.v $fpga/tb/common/hnap_tb_cmp.v $fpga/tb/common/hnap_tb_vecrd.v"
DLSETS="dl_mix dl_mcs0 dl_mcs1 dl_mcs2 dl_mcs3 dl_mcs4 dl_mcs5 dl_mcs6"
TXSETS="$DLSETS ul_mix ul_rach"

case "$B" in
    */tb/ap10/build) ;;
    *) echo "run_ap10.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" "$B/vec" "$B/sim" "$B/cref" "$B/mut" || exit 99
: >"$B/checks.txt"
: >"$B/measure.txt"

KS="K0 K1 K2 K3 K4 K5 K6 K7 K8 K9"
declare -A kfail kcnt
for k in $KS; do kfail[$k]=0; kcnt[$k]=0; done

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
    [ -s "$3" ] && cmp -s "$3" "$4" && ok=1
    record "$1" "$2" $ok "cmp:$(basename "$3")=$(basename "$4")"
}

meta() { sed -n "s/^$2=//p" "$1"; }      # meta <datei> <schluessel>
nwords() { grep -c -v -e '^//' -e '^$' "$1"; }

# ---------------------------------------------------------------- K0 Pruefsummen
( cd "$V" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record K0 sha256_vektoren $ok "rc=$rc,eintraege=$(wc -l <"$V/SHA256SUMS")"

# ---------------------------------------------------------------- Vorbereitung (keinem K zugeordnet, Fehler -> Abbruch)
prep_fail=0
v2h() { python3 "$V2H" -f "$1" "$2" "$3" >>"$B/log/prep.log" 2>&1 || prep_fail=1; }
for s in $TXSETS; do
    v2h h8 "$V/$s/s1_fecin_bytes.txt" "$B/vec/$s.s1"
    if [ -s "$V/$s/s0_prescramble_bytes.txt" ]; then
        v2h h8 "$V/$s/s0_prescramble_bytes.txt" "$B/vec/$s.s0"
        python3 "$PREP" crcexp "$V/$s/s0_prescramble_bytes.txt" "$B/vec/$s.s0x" >>"$B/log/prep.log" 2>&1 || prep_fail=1
        python3 "$PREP" crcexp "$V/$s/s1_fecin_bytes.txt" "$B/vec/$s.s1x" --s0 "$V/$s/s0_prescramble_bytes.txt" >>"$B/log/prep.log" 2>&1 || prep_fail=1
        python3 "$PREP" filter "$V/$s/s1_fecin_bytes.txt" "$B/vec/$s.s1ctl" dlctrl,syncinfo >>"$B/log/prep.log" 2>&1 || prep_fail=1
    else
        python3 "$PREP" crcexp "$V/$s/s1_fecin_bytes.txt" "$B/vec/$s.s1x" >>"$B/log/prep.log" 2>&1 || prep_fail=1
    fi
done
v2h h8 "$V/tables/scramble_mask.txt" "$B/vec/scramble_mask"
v2h u4 "$V/tables/pilot_pn.txt" "$B/vec/pilot_pn"
for g in chk9_msg gold8_msg gold16_msg zeros16; do v2h h8 "$G/${g}_bytes.txt" "$B/vec/$g"; done
if [ $prep_fail -ne 0 ]; then
    echo "run_ap10.sh: Vektoraufbereitung fehlgeschlagen (build/log/prep.log)" >&2
    echo "HNAP_TB_RESULT ap10 FAIL vorbereitung"
    exit 1
fi

# Zusatz-Sollwerte aus der liquid-Bibliothek (K6)
rc_is K6 cref_bauen 0 gcc -O1 -Wall -Wextra -Werror -I"$ref/prefix/include" -o "$B/cref/ap10_cref" \
    "$here/ap10_cref.c" "$ref/prefix/lib/libliquid.a" -lm
rc_is K6 cref_lauf 0 "$B/cref/ap10_cref" "$B/cref"
rc_is K6 cref_vec2hex_msg 0 python3 "$V2H" -f h8 "$B/cref/cref_msg_bytes.txt" "$B/vec/cref_msg"
rc_is K6 cref_vec2hex_scr 0 python3 "$V2H" -f h8 "$B/cref/cref_scr_bytes.txt" "$B/vec/cref_scr"

# ---------------------------------------------------------------- Simulationshelfer
# crc_run <K> <name> <stim-praefix> <c8.hex> <c16.hex> <n8> <n16> <plusargs...>
#   kompiliert einmal, faehrt die drei Raster (m0 = 128 fest, m1 = 390/391, m2 = 1 Takt je Byte)
#   und verlangt identische Ausgaben (K7)
crc_run() {
    local k=$1 name=$2 stim=$3 c8=$4 c16=$5 n8=$6 n16=$7 m
    shift 7
    local vvpf=$B/sim/$name.vvp
    rc_is "$k" "${name}_kompilieren" 0 iverilog -g2001 -Wall -o "$vvpf" \
        "-Ptb_ap10_crc.NWORDS=$(meta "$stim.meta" NWORDS)" "-Ptb_ap10_crc.NREC=$(meta "$stim.meta" NREC)" \
        "-Ptb_ap10_crc.N8=$n8" "-Ptb_ap10_crc.N16=$n16" \
        "$here/tb_ap10_crc.v" "$RTL/hnap_crc_liquid.v" "$RTL/hnap_scrambler.v" $COMMON
    for m in 0 1 2; do
        local margs="+hnap_strobe_mode=$m"
        [ $m -eq 2 ] && margs="+burst=1"
        rc_is "$k" "${name}_m$m" 0 vvp -n "$vvpf" "+vec_hex=$stim.hex" "+vec_idx=$stim.idx" \
            "+c8_exp=$c8" "+c16_exp=$c16" "+out=$B/sim/$name.m$m.out" "+tb_rpt=$B/sim/$name.m$m.rpt" $margs "$@"
        echo "crc $name m$m $(cat "$B/sim/$name.m$m.rpt" 2>/dev/null)" >>"$B/measure.txt"
    done
    same K7 "${name}_m0_gleich_m1" "$B/sim/$name.m0.out" "$B/sim/$name.m1.out"
    same K7 "${name}_m0_gleich_m2" "$B/sim/$name.m0.out" "$B/sim/$name.m2.out"
}

# scr_run <K> <name> <stim-praefix> <exp.hex> <plusargs...>
scr_run() {
    local k=$1 name=$2 stim=$3 exp=$4 m
    shift 4
    local vvpf=$B/sim/$name.vvp
    rc_is "$k" "${name}_kompilieren" 0 iverilog -g2001 -Wall -o "$vvpf" \
        "-Ptb_ap10_scr.NWORDS=$(meta "$stim.meta" NWORDS)" "-Ptb_ap10_scr.NREC=$(meta "$stim.meta" NREC)" \
        "$here/tb_ap10_scr.v" "$RTL/hnap_scrambler.v" $COMMON
    for m in 0 1 2; do
        local margs="+hnap_strobe_mode=$m"
        [ $m -eq 2 ] && margs="+burst=1"
        rc_is "$k" "${name}_m$m" 0 vvp -n "$vvpf" "+vec_hex=$stim.hex" "+vec_idx=$stim.idx" \
            "+cmp_exp=$exp" "+out=$B/sim/$name.m$m.out" "+tb_rpt=$B/sim/$name.m$m.rpt" $margs "$@"
        echo "scr $name m$m $(cat "$B/sim/$name.m$m.rpt" 2>/dev/null)" >>"$B/measure.txt"
    done
    same K7 "${name}_m0_gleich_m1" "$B/sim/$name.m0.out" "$B/sim/$name.m1.out"
    same K7 "${name}_m0_gleich_m2" "$B/sim/$name.m0.out" "$B/sim/$name.m2.out"
}

# ---------------------------------------------------------------- K1 Pruefwerte
crc_run K1 crc_chk9 "$B/vec/chk9_msg" "$G/chk9_crc8.hex" "$G/chk9_crc16.hex" 1 1 +tail=0 +sel=3

# ---------------------------------------------------------------- K2 Golden
crc_run K2 crc_gold8 "$B/vec/gold8_msg" "$G/gold8_crc8.hex" "$G/empty.hex" 5 0 +tail=0 +sel=1
crc_run K2 crc_gold16 "$B/vec/gold16_msg" "$G/empty.hex" "$G/gold16_crc16.hex" 0 1 +tail=0 +sel=2

# ---------------------------------------------------------------- K3 CRC ueber alle TX-Saetze
tot8=0; tot16=0; totrec=0
for s in $TXSETS; do
    if [ -f "$B/vec/$s.s0.meta" ]; then
        n8=$(meta "$B/vec/$s.s0x.meta" N8); n16=$(meta "$B/vec/$s.s0x.meta" N16)
        crc_run K3 "crc_${s}_s0" "$B/vec/$s.s0" "$B/vec/$s.s0x.c8.hex" "$B/vec/$s.s0x.c16.hex" "$n8" "$n16" +tail=1 +sel=0
        tot8=$((tot8 + n8)); tot16=$((tot16 + n16)); totrec=$((totrec + $(meta "$B/vec/$s.s0x.meta" NREC)))
    fi
    n8=$(meta "$B/vec/$s.s1x.meta" N8); n16=$(meta "$B/vec/$s.s1x.meta" N16)
    crc_run K3 "crc_${s}_s1" "$B/vec/$s.s1" "$B/vec/$s.s1x.c8.hex" "$B/vec/$s.s1x.c16.hex" "$n8" "$n16" +tail=1 +sel=0 +descr=1
    tot8=$((tot8 + n8)); tot16=$((tot16 + n16)); totrec=$((totrec + $(meta "$B/vec/$s.s1x.meta" NREC)))
done
# Vollstaendigkeit: jeder Datensatz der 18 Dateien hat genau einen Sollwert
nrec_src=$(cat $(for s in $TXSETS; do echo "$V/$s/s1_fecin_bytes.txt"; [ -s "$V/$s/s0_prescramble_bytes.txt" ] && echo "$V/$s/s0_prescramble_bytes.txt"; done) | grep -c '^#')
ok=0; [ "$nrec_src" -eq "$totrec" ] && [ $((tot8 + tot16)) -eq "$totrec" ] && [ "$totrec" -gt 0 ] && ok=1
record K3 crc_alle_datensaetze_erfasst $ok "kopfzeilen=$nrec_src,datensaetze=$totrec,crc8=$tot8,crc16=$tot16"

# ---------------------------------------------------------------- K4 Scrambler
for s in $DLSETS; do
    # gleiche Byte- und Datensatzzahl in s0 und der s1-Auswahl
    ok=0
    [ "$(meta "$B/vec/$s.s0.meta" NWORDS)" = "$(meta "$B/vec/$s.s1ctl.meta" NWORDS)" ] &&
        [ "$(meta "$B/vec/$s.s0.meta" NREC)" = "$(meta "$B/vec/$s.s1ctl.meta" NREC)" ] && ok=1
    record K4 "scr_${s}_umfang" $ok "s0_bytes=$(meta "$B/vec/$s.s0.meta" NWORDS),s1_bytes=$(meta "$B/vec/$s.s1ctl.meta" NWORDS),datensaetze=$(meta "$B/vec/$s.s0.meta" NREC)"
    scr_run K4 "scr_$s" "$B/vec/$s.s0" "$B/vec/$s.s1ctl.hex" +en=1
done
scr_run K4 scr_maskentabelle "$B/vec/zeros16" "$B/vec/scramble_mask.hex" +en=1
# Durchreichbetrieb (en = 0): Kanaele ohne Scrambler bleiben unveraendert (D01 §8.2)
scr_run K4 scr_durchreichen_ul_mix "$B/vec/ul_mix.s1" "$B/vec/ul_mix.s1.hex" +en=0

# ---------------------------------------------------------------- K5 m-Sequenz
ok=0; [ "$(meta "$B/vec/pilot_pn.meta" NWORDS)" = 510 ] && ok=1
record K5 pilot_pn_510_bit $ok "worte=$(meta "$B/vec/pilot_pn.meta" NWORDS)"
rc_is K5 mseq_kompilieren 0 iverilog -g2001 -Wall -o "$B/sim/mseq.vvp" \
    "$here/tb_ap10_mseq.v" "$RTL/hnap_mseq.v" "$fpga/tb/common/hnap_tb_strobe.v" "$fpga/tb/common/hnap_tb_cmp.v"
mseq_sim() {    # mseq_sim <name> <vvp> <pa_exp> <pb_exp> <modus>
    local margs="+hnap_strobe_mode=$5"
    [ "$5" -eq 2 ] && margs="+burst=1"
    vvp -n "$2" "+pa_exp=$3" "+pb_exp=$4" "+out=$B/sim/$1.out" "+tb_rpt=$B/sim/$1.rpt" $margs
}
for m in 0 1 2; do
    rc_is K5 "mseq_m$m" 0 mseq_sim "mseq.m$m" "$B/sim/mseq.vvp" "$B/vec/pilot_pn.hex" "$B/vec/pilot_pn.hex" $m
    echo "mseq mseq m$m $(cat "$B/sim/mseq.m$m.rpt" 2>/dev/null)" >>"$B/measure.txt"
done
same K7 mseq_m0_gleich_m1 "$B/sim/mseq.m0.out" "$B/sim/mseq.m1.out"
same K7 mseq_m0_gleich_m2 "$B/sim/mseq.m0.out" "$B/sim/mseq.m2.out"

# ---------------------------------------------------------------- K6 gegen die liquid-Bibliothek
ncref=$(meta "$B/vec/cref_msg.meta" NREC)
ok=0; [ "${ncref:-0}" -eq 256 ] && [ "$(nwords "$B/cref/cref_crc8.hex")" -eq 256 ] && [ "$(nwords "$B/cref/cref_crc16.hex")" -eq 256 ] && ok=1
record K6 cref_umfang $ok "nachrichten=${ncref:-0},bytes=$(meta "$B/vec/cref_msg.meta" NWORDS)"
crc_run K6 crc_cref "$B/vec/cref_msg" "$B/cref/cref_crc8.hex" "$B/cref/cref_crc16.hex" "${ncref:-0}" "${ncref:-0}" +tail=0 +sel=3
grep -v '^//' "$B/vec/cref_scr.hex" >"$B/vec/cref_scr_exp.hex"
scr_run K6 scr_cref "$B/vec/cref_msg" "$B/vec/cref_scr_exp.hex" +en=1

# ---------------------------------------------------------------- K8 Negativproben
# crc_neg <name> <vvp> <stim-praefix> <stim.hex> <c8> <c16> <plusargs...>: muss scheitern
crc_neg() {
    local name=$1 vvpf=$2 stim=$3 hex=$4 c8=$5 c16=$6
    shift 6
    rc_is K8 "$name" nz vvp -n "$vvpf" "+vec_hex=$hex" "+vec_idx=$stim.idx" "+c8_exp=$c8" "+c16_exp=$c16" \
        "+out=$B/sim/$name.out" "+tb_rpt=$B/sim/$name.rpt" "+c8_rpt=$B/sim/$name.c8.rpt" "+c16_rpt=$B/sim/$name.c16.rpt" +hnap_strobe_mode=0 "$@"
}
S1=$B/vec/dl_mcs0.s1; X1=$B/vec/dl_mcs0.s1x; S0=$B/vec/dl_mcs0.s0; X0=$B/vec/dl_mcs0.s0x
# N1: ein Nachrichtenbit eines Datenslots (Wort 100 von dl_mcs0/s1) verfaelscht -> CRC16 weicht ab
python3 "$PREP" corrupt "$S1.hex" "$B/vec/neg_s1_w100.hex" 100 01 || prep_fail=1
crc_neg neg_crc16_stimulus_bit "$B/sim/crc_dl_mcs0_s1.vvp" "$S1" "$B/vec/neg_s1_w100.hex" "$X1.c8.hex" "$X1.c16.hex" +tail=1 +sel=0 +descr=1
# N2: ein Nachrichtenbit des ersten DLCTRL (Wort 2 von dl_mcs0/s0) verfaelscht -> CRC8 weicht ab
python3 "$PREP" corrupt "$S0.hex" "$B/vec/neg_s0_w2.hex" 2 80 || prep_fail=1
crc_neg neg_crc8_stimulus_bit "$B/sim/crc_dl_mcs0_s0.vvp" "$S0" "$B/vec/neg_s0_w2.hex" "$X0.c8.hex" "$X0.c16.hex" +tail=1 +sel=0
# N3: CRC16-Sollwert verfaelscht (ein Bit)
python3 "$PREP" corrupt "$X1.c16.hex" "$B/vec/neg_c16.hex" 3 0100 || prep_fail=1
crc_neg neg_crc16_sollwert_bit "$B/sim/crc_dl_mcs0_s1.vvp" "$S1" "$S1.hex" "$X1.c8.hex" "$B/vec/neg_c16.hex" +tail=1 +sel=0 +descr=1
# N4: ohne Descrambler faellt der CRC8 der gescrambelten s1-Datensaetze durch
crc_neg neg_crc8_ohne_descrambler "$B/sim/crc_dl_mcs0_s1.vvp" "$S1" "$S1.hex" "$X1.c8.hex" "$X1.c16.hex" +tail=1 +sel=0 +descr=0
# N5/N6: RTL-Mutanten des CRC (Zahl der Bytes mit nachgeschobenen Einsen) muessen auffallen:
#   FILL8 3 -> 0 entspricht einem 8-bit-Register (Standard-CRC-Start), FILL16 2 -> 3 einem 40-bit-Register
mut() {     # mut <name> <sed-ausdruck>
    mkdir -p "$B/mut/$1"
    sed "$2" "$RTL/hnap_crc_liquid.v" >"$B/mut/$1/hnap_crc_liquid.v"
    rc_is K8 "mut_${1}_veraendert" nz cmp -s "$B/mut/$1/hnap_crc_liquid.v" "$RTL/hnap_crc_liquid.v"
}
mut_compile() { # mut_compile <name> <stim-praefix> <n8> <n16>
    rc_is K8 "mut_${1}_kompilieren" 0 iverilog -g2001 -Wall -o "$B/mut/$1/tb.vvp" \
        "-Ptb_ap10_crc.NWORDS=$(meta "$2.meta" NWORDS)" "-Ptb_ap10_crc.NREC=$(meta "$2.meta" NREC)" \
        "-Ptb_ap10_crc.N8=$3" "-Ptb_ap10_crc.N16=$4" \
        "$here/tb_ap10_crc.v" "$B/mut/$1/hnap_crc_liquid.v" "$RTL/hnap_scrambler.v" $COMMON
}
mut fill8 's/FILL8_BYTES  = 2.d3/FILL8_BYTES  = 2'"'"'d0/'
mut_compile fill8 "$S0" "$(meta "$X0.meta" N8)" "$(meta "$X0.meta" N16)"
crc_neg neg_mutant_fill8_s0 "$B/mut/fill8/tb.vvp" "$S0" "$S0.hex" "$X0.c8.hex" "$X0.c16.hex" +tail=1 +sel=0
mut fill16 's/FILL16_BYTES = 2.d2/FILL16_BYTES = 2'"'"'d3/'
mut_compile fill16 "$S1" "$(meta "$X1.meta" N8)" "$(meta "$X1.meta" N16)"
crc_neg neg_mutant_fill16_s1 "$B/mut/fill16/tb.vvp" "$S1" "$S1.hex" "$X1.c8.hex" "$X1.c16.hex" +tail=1 +sel=0 +descr=1
# N7: Scrambler-Sollwert verfaelscht
python3 "$PREP" corrupt "$B/vec/dl_mcs0.s1ctl.hex" "$B/vec/neg_s1ctl.hex" 7 10 || prep_fail=1
rc_is K8 neg_scr_sollwert_bit nz vvp -n "$B/sim/scr_dl_mcs0.vvp" "+vec_hex=$S0.hex" "+vec_idx=$S0.idx" \
    "+cmp_exp=$B/vec/neg_s1ctl.hex" "+out=$B/sim/neg_scr.out" "+tb_rpt=$B/sim/neg_scr.rpt" +hnap_strobe_mode=0 +en=1
# N8: Scrambler abgeschaltet -> s0 ist nicht s1
rc_is K8 neg_scr_abgeschaltet nz vvp -n "$B/sim/scr_dl_mcs0.vvp" "+vec_hex=$S0.hex" "+vec_idx=$S0.idx" \
    "+cmp_exp=$B/vec/dl_mcs0.s1ctl.hex" "+out=$B/sim/neg_scr2.out" "+tb_rpt=$B/sim/neg_scr2.rpt" +hnap_strobe_mode=0 +en=0
# N9/N10: ein PN-Sollbit verfaelscht (Vergleich nach rst bzw. nach reset)
python3 "$PREP" corrupt "$B/vec/pilot_pn.hex" "$B/vec/neg_pn.hex" 300 1 || prep_fail=1
rc_is K8 neg_mseq_sollbit_nach_rst nz mseq_sim neg_mseq_a "$B/sim/mseq.vvp" "$B/vec/neg_pn.hex" "$B/vec/pilot_pn.hex" 0
rc_is K8 neg_mseq_sollbit_nach_reset nz mseq_sim neg_mseq_b "$B/sim/mseq.vvp" "$B/vec/pilot_pn.hex" "$B/vec/neg_pn.hex" 0
# N11: m-Sequenz-Mutant (anderes Polynom) faellt auf
mkdir -p "$B/mut/mseq"
sed "s/\.G(8'h8E)/.G(8'h8D)/" "$here/tb_ap10_mseq.v" >"$B/mut/mseq/tb_ap10_mseq.v"
rc_is K8 mut_mseq_veraendert nz cmp -s "$B/mut/mseq/tb_ap10_mseq.v" "$here/tb_ap10_mseq.v"
rc_is K8 mut_mseq_kompilieren 0 iverilog -g2001 -Wall -o "$B/mut/mseq/tb.vvp" \
    "$B/mut/mseq/tb_ap10_mseq.v" "$RTL/hnap_mseq.v" "$fpga/tb/common/hnap_tb_strobe.v" "$fpga/tb/common/hnap_tb_cmp.v"
rc_is K8 neg_mseq_polynom nz mseq_sim neg_mseq_g "$B/mut/mseq/tb.vvp" "$B/vec/pilot_pn.hex" "$B/vec/pilot_pn.hex" 0
ok=0; [ $prep_fail -eq 0 ] && ok=1
record K8 negativ_stimuli_erzeugt $ok "prep_fail=$prep_fail"

# ---------------------------------------------------------------- K9 Lint
rc_is K9 lint_hnap_crc_liquid 0 "$LINT" "$RTL/hnap_crc_liquid.v"
rc_is K9 lint_hnap_scrambler 0 "$LINT" "$RTL/hnap_scrambler.v"
rc_is K9 lint_hnap_mseq 0 "$LINT" "$RTL/hnap_mseq.v"
rc_is K9 lint_tb_ap10_crc 0 "$LINT" --tb -t tb_ap10_crc "$here/tb_ap10_crc.v" "$RTL/hnap_crc_liquid.v" "$RTL/hnap_scrambler.v" $COMMON
rc_is K9 lint_tb_ap10_scr 0 "$LINT" --tb -t tb_ap10_scr "$here/tb_ap10_scr.v" "$RTL/hnap_scrambler.v" $COMMON
rc_is K9 lint_tb_ap10_mseq 0 "$LINT" --tb -t tb_ap10_mseq "$here/tb_ap10_mseq.v" "$RTL/hnap_mseq.v" \
    "$fpga/tb/common/hnap_tb_strobe.v" "$fpga/tb/common/hnap_tb_cmp.v"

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
    echo "HNAP_TB_RESULT ap10 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap10 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
