#!/usr/bin/env bash
# run_ap01.sh - Abnahme AP-01 (PLAN §3 "AP-01", ROM- und Tabellengeneratoren). Aufruf ueber "make all".
#
# Ablauf:
#   V   sha256sum -c der 238 Referenzvektoren (PLAN §1 Regel 7)
#   D   Determinismus: zwei Generatorlaeufe bytegleich; rtl/rom/ bytegleich mit frischer Erzeugung
#   K   check_roms.py auf rtl/rom/ (Kriterien K1..K12, siehe dort; K12 = Sendeformat FMT_M1, Stufe 4, ARCH §17 W1)
#   L   Ladbarkeit: jede Datei per $readmemh in ein Feld der deklarierten Groesse, $writememh, Wortvergleich
#   N   Negativproben: je ein verfaelschtes Wort -> das zugehoerige Kriterium muss Exit-Code != 0 liefern;
#       N2: jede .hex-Datei kommt in mindestens einer Negativprobe vor
#   M   Symboltabelle: jede der 3072 Einzelbit-Verfaelschungen muss K6 FAIL setzen (mut_symtab.py)
# Ergebnis: build/criteria.txt (eine Zeile je Kriterium), build/check_roms.txt (Messwerte).
# Bewertet werden nur Exit-Codes und Dateivergleiche (cmp), keine Textsuche in Werkzeugausgaben.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
rom=$fpga/rtl/rom
GEN=$fpga/tools/gen_roms.py
CHK=$here/check_roms.py
COR=$fpga/tb/ap00/corrupt.py
B=$here/build

case "$B" in
    */tb/ap01/build) ;;
    *) echo "run_ap01.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" "$B/rb" || exit 99
: >"$B/criteria.txt"
nfail=0

# record <id> <ok:0|1> <text>
record() {
    if [ "$2" -eq 1 ]; then
        echo "$1 PASS $3" | tee -a "$B/criteria.txt"
    else
        echo "$1 FAIL $3" | tee -a "$B/criteria.txt"
        nfail=$((nfail + 1))
    fi
}

# ---------------------------------------------------------------- V Vektoren
( cd "$ref/vectors" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256.log" 2>&1
rc=$?
n=$(wc -l <"$ref/vectors/SHA256SUMS")
ok=0; [ $rc -eq 0 ] && [ "$n" -eq 238 ] && ok=1
record V $ok "sha256sum -c REF/vectors: rc=$rc, $n Dateien (soll 238)"

# ---------------------------------------------------------------- D Determinismus
python3 "$GEN" -o "$B/gen1" >"$B/log/gen1.log" 2>&1; rc1=$?
python3 "$GEN" -o "$B/gen2" >"$B/log/gen2.log" 2>&1; rc2=$?
nfiles=0; ndiff12=0; ndiffrom=0
if [ $rc1 -eq 0 ] && [ $rc2 -eq 0 ]; then
    for f in "$B"/gen1/*; do
        b=$(basename "$f")
        nfiles=$((nfiles + 1))
        cmp -s "$f" "$B/gen2/$b" || ndiff12=$((ndiff12 + 1))
        cmp -s "$f" "$rom/$b"    || ndiffrom=$((ndiffrom + 1))
    done
fi
n2=$(ls "$B/gen2" 2>/dev/null | wc -l)
ok=0; [ $rc1 -eq 0 ] && [ $rc2 -eq 0 ] && [ $nfiles -gt 0 ] && [ "$n2" -eq $nfiles ] && [ $ndiff12 -eq 0 ] && ok=1
record D1 $ok "Generator zweimal gelaufen (rc=$rc1/$rc2): $nfiles Dateien, $ndiff12 nicht bytegleich"
ok=0; [ $nfiles -gt 0 ] && [ $ndiffrom -eq 0 ] && ok=1
record D2 $ok "rtl/rom/ gegen frische Erzeugung: $nfiles Dateien, $ndiffrom nicht bytegleich"
( cd "$B/gen1" && sha256sum * ) >"$B/rom_sha256.txt" 2>/dev/null

# ---------------------------------------------------------------- K Pruefung der ausgelieferten ROMs
python3 "$CHK" --rom "$rom" --ref "$ref" --report "$B/check_roms.txt" >"$B/log/check_roms.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record K $ok "check_roms.py auf rtl/rom/: rc=$rc (Einzelkriterien in build/check_roms.txt)"

# ---------------------------------------------------------------- L Ladbarkeit mit $readmemh
python3 "$here/gen_readmem_tb.py" "$rom" "$B/tb_ap01_readmem.v" "$B/rb" >"$B/log/readmem_gen.log" 2>&1; rcg=$?
iverilog -g2001 -Wall -o "$B/tb_ap01_readmem.vvp" "$B/tb_ap01_readmem.v" >"$B/log/readmem_iverilog.log" 2>&1; rci=$?
vvp -n "$B/tb_ap01_readmem.vvp" >"$B/log/readmem_vvp.log" 2>&1; rcv=$?
python3 "$here/gen_readmem_tb.py" --cmp "$rom" "$B/rb" >"$B/log/readmem_cmp.log" 2>&1; rcc=$?
ok=0; [ $rcg -eq 0 ] && [ $rci -eq 0 ] && [ $rcv -eq 0 ] && [ $rcc -eq 0 ] && ok=1
record L $ok "\$readmemh/\$writememh-Rundlauf (iverilog): rc gen=$rcg iverilog=$rci vvp=$rcv cmp=$rcc; $(tail -n 1 "$B/log/readmem_cmp.log" 2>/dev/null)"

# ---------------------------------------------------------------- N Negativproben
# neg <kriterium> <datei> <wortindex> <xor-maske>
nneg=0; nnegfail=0
neg() {
    local k=$1 f=$2 idx=$3 mask=$4 d rc rcc
    d="$B/neg_${k}_${f%.hex}_$idx"
    mkdir -p "$d"
    cp "$rom"/*.hex "$rom/roms.meta" "$d/"
    python3 "$COR" hex "$rom/$f" "$d/$f" "$idx" "$mask" >"$B/log/neg_${k}_${f%.hex}_$idx.log" 2>&1; rcc=$?
    python3 "$CHK" --rom "$d" --ref "$ref" --only "$k" >>"$B/log/neg_${k}_${f%.hex}_$idx.log" 2>&1; rc=$?
    nneg=$((nneg + 1))
    if [ $rcc -eq 0 ] && [ $rc -ne 0 ]; then
        echo "N PASS $k $f Wort $idx xor $mask -> rc=$rc" >>"$B/neg.txt"
    else
        echo "N FAIL $k $f Wort $idx xor $mask -> corrupt rc=$rcc, check rc=$rc" >>"$B/neg.txt"
        nnegfail=$((nnegfail + 1))
    fi
    rm -rf -- "$d"
}
: >"$B/neg.txt"
neg K1  ilv_tab.hex      0     1
neg K1  ilv_tab.hex      16103 800
neg K1  ilv_base.hex     3     1
neg K2  const_qpsk.hex   2     1
neg K2  const_qam16.hex  9     1
neg K2  const_qam64.hex  33    200
neg K2  const_qam256.hex 255   40000
neg K3  softtab_16.hex   5     1
neg K3  softtab_64.hex   40    4
neg K3  softtab_256.hex  1     1000000
neg K4  s0_sign.hex      0     1
neg K4  s1_sign.hex      20    2
neg K5  pilot_pn.hex     254   1
neg K6  symtab_v1.hex    0     20
neg K6  symtab_v1.hex    123   10
neg K6  symtab_v1.hex    190   20
neg K6  symtab_v1.hex    245   100
neg K6  symtab_v1.hex    123   20
neg K6  symtab_v1.hex    124   20
neg K6  symtab_v1.hex    125   20
neg K6  symtab_v1.hex    242   20
neg K6  symtab_v1.hex    243   20
neg K6  symtab_v1.hex    244   20
neg K6  symtab_v1.hex    10    8
neg K6  symtab_v1.hex    70    4
neg K6  symtab_v1.hex    113   40
neg K6  symtab_v1.hex    158   40
neg K6  symtab_v1.hex    246   4
neg K6  symtab_v1.hex    200   100
neg K7  fir129.hex       64    1
neg K7  fir129.hex       128   1
neg K8  preamble_i16.hex 0     10000
neg K8  preamble_i16.hex 100   1
neg K8  preamble_i16.hex 203   1
neg K10 chest_proj.hex   57    1
neg K10 chest_proj.hex   399   1
neg K10 chest_proj.hex   402   1
neg K11 sin1024.hex      300   1
neg K11 twiddle64.hex    7     1
neg K11 pilot_fit_w.hex  3     1
neg K11 s0_weight.hex    31    1
neg K12 const_qpsk_s20p8.hex    1   1
neg K12 const_qam16_s20p8.hex   7   100000
neg K12 const_qam64_s20p8.hex   40  1
neg K12 const_qam256_s20p8.hex  255 80000
neg K12 twiddle64_tx_s20p18.hex 0   1
neg K12 twiddle64_tx_s20p18.hex 31  8000000000
ok=0; [ $nneg -gt 0 ] && [ $nnegfail -eq 0 ] && ok=1
record N $ok "Negativproben: $nneg verfaelschte Einzelworte, $nnegfail nicht erkannt (build/neg.txt)"
# jede ausgelieferte .hex-Datei muss in mindestens einer Negativprobe vorkommen
nfneg=0; nfmiss=0; missing=""
for f in "$rom"/*.hex; do
    b=$(basename "$f"); nfneg=$((nfneg + 1))
    if ! awk -v f="$b" '$2 == "PASS" && $4 == f { found = 1 } END { exit !found }' "$B/neg.txt"; then
        nfmiss=$((nfmiss + 1)); missing="$missing $b"
    fi
done
ok=0; [ $nfneg -gt 0 ] && [ $nfmiss -eq 0 ] && ok=1
record N2 $ok "Negativproben decken $((nfneg - nfmiss)) von $nfneg .hex-Dateien ab; ohne Probe:${missing:- keine}"

# ---------------------------------------------------------------- M Mutationstest Symboltabelle
python3 "$here/mut_symtab.py" --rom "$rom" --ref "$ref" --report "$B/mut_symtab.txt" >"$B/log/mut_symtab.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record M $ok "Symboltabelle, alle 3072 Einzelbit-Verfaelschungen durch K6: rc=$rc; $(tail -n 1 "$B/mut_symtab.txt" 2>/dev/null)"

echo "AP-01: $nfail nicht erfuellt" | tee -a "$B/criteria.txt"
[ $nfail -eq 0 ]
