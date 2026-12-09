#!/usr/bin/env bash
# run_ap14.sh - Abnahme AP-14 (PLAN §3 "AP-14": hnap_fft64). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  Vektorbestand REF/vectors unveraendert (PLAN §1 Regel 7)
#   K1  Ebene B exakt, DW 24 vorwaerts (TWF 16): >= 10 000 Bloecke inkl. Vollausschlag,
#       bitgenau gegen model/hnap_fxp/fft64.py                                   [PLAN]
#   K2  Ebene B exakt, DW 25 invers (TWF 16): >= 10 000 Bloecke inkl. Vollausschlag [PLAN]
#   K3  Ebene B exakt, DW 27 invers, TWF 18 (Sendeformat FMT_M1 aus AP-M1): >= 10 000 Bloecke
#       inkl. Vollausschlag                                    [zusaetzlich, docs/abweichungen/apm1.md]
#   K4  s6_ifft_in -> s7 ueber das Model (tx.py), alle 10 Vektorsaetze, beide Sendeformate, exakt [PLAN]
#   K5  Ebene C: DUT-Ausgang gegen naive DFT in double, relativ (zum Blockmaximum) <= 2^-14   [PLAN]
#   K6  <= 700 Takte je Transformation (start -> done und erstes in_valid -> done bei dichtester
#       Eingabe), datenunabhaengig                                                            [PLAN]
#   K7  Ueberlauf: Umlauf und Flag ovf bitgenau wie das Model (Eingaenge ueber den ganzen DW-Bereich)
#   K8  Raster (PLAN §1 Regel 5): dichteste Eingabe, Zufallsraster (permutierte Folge, Pausen,
#       Stoerpulse, Reset mitten in der Rechnung) und Strobe-Raster 128 fest bzw. 390/391 liefern
#       identische Ausgaben
#   K9  drei Werkzeugstufen (PLAN §1 Regel 4): RTL ohne --tb, Testbench mit --tb
#   K10 Drehfaktor-ROM: Datei = Model = unabhaengige Rechnung; jedes gekippte ROM-Bit wird erkannt
#   K11 Negativproben: verfaelschter Sollwert/Stimulus/Parameter liefert Exit-Code != 0
# Jede Einzelpruefung schreibt "<Kriterium> <PASS|FAIL> <Name> <Messwert>" nach build/checks.txt.
# Bewertet werden nur Exit-Codes, Dateivergleiche (cmp) und Zahlen aus KEY=VALUE-Dateien.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
LINT=$fpga/tools/lint.sh
B=$here/build
M=$fpga/model/hnap_fxp
NBLK=${AP14_NBLK:-10000}       # Bloecke je Zufallssatz (Kriterium: >= 10 000)
NSTB=300                       # Bloecke der Strobe-Laeufe
NOVF=1000                      # Bloecke je Quelle im Ueberlaufsatz (verschraenkt: 2 * NOVF)
NNEG=40                        # Bloecke der Negativproben und des Mutationstests
JOBS=${AP14_JOBS:-$(nproc)}
export PYTHONDONTWRITEBYTECODE=1

case "$B" in
    */tb/ap14/build) ;;
    *) echo "run_ap14.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
mkdir -p "$B" || exit 99
find "$B" -mindepth 1 -maxdepth 1 ! -name synth -exec rm -rf -- {} +
mkdir -p "$B/log" "$B/vec" "$B/sim" "$B/neg" "$B/tx" "$B/rom" || exit 99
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
num_le() { python3 -c 'import sys; sys.exit(0 if float(sys.argv[1]) <= float(sys.argv[2]) else 1)' "$1" "$2" 2>/dev/null; }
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
cmp_pass() {  # <K> <name>: Vergleichsberichte Daten und Flag "PASS n n 0 -1"
    local k=$1 n=$2 ok=0 r o
    r=$(cat "$B/sim/$n.cmp.rpt" 2>/dev/null)
    o=$(cat "$B/sim/$n.ovf.rpt" 2>/dev/null)
    set -- $r
    local d1=${1:-} d2=${2:-0} d3=${3:-1} d4=${4:-1}
    set -- $o
    [ "$d1" = PASS ] && [ "$d2" -ge 64 ] && [ "$d2" = "$d3" ] && [ "$d4" = 0 ] && \
        [ "${1:-}" = PASS ] && [ "${2:-0}" -ge 1 ] && [ "${2:-0}" = "${3:-1}" ] && [ "${4:-1}" = 0 ] && ok=1
    record "$k" "${n}_vergleich" $ok "sollworte=$d2,verglichen=$d3,abweichungen=$d4;flags=${2:-?},abweichungen=${4:-?}"
}

# ---------------------------------------------------------------- K0 Vektorbestand
( cd "$ref/vectors" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256.log" 2>&1
rc=$?
n_sum=$(wc -l <"$ref/vectors/SHA256SUMS")
ok=0; [ $rc -eq 0 ] && [ "$n_sum" -eq 238 ] && ok=1
record K0 sha256_238 $ok "rc=$rc,eintraege=$n_sum"

# ---------------------------------------------------------------- K9 Lint
TBSRC="$here/tb_ap14.v $fpga/rtl/hnap_fft64.v $fpga/tb/common/hnap_tb_cmp.v $fpga/tb/common/hnap_tb_strobe.v"
rc_is K9 lint_hnap_fft64 0 "$LINT" "$fpga/rtl/hnap_fft64.v"
rc_is K9 lint_tb_ap14 0 "$LINT" --tb -t tb_ap14 $TBSRC

# ---------------------------------------------------------------- K10 Drehfaktor-ROM (Dateien)
ROM16=$fpga/rtl/rom/twiddle64.hex
# Stufe 4 (ARCH §17 W1 erledigt): das s20.18-ROM kommt aus rtl/rom/ (tools/gen_roms.py); die hier aus dem Model
# erzeugte Fassung ROM18GEN dient nur noch als Vergleich.
ROM18=$fpga/rtl/rom/twiddle64_tx_s20p18.hex
ROM18GEN=$B/rom/twiddle64_tx_s20p18.hex
rc_is K10 rom18_aus_model 0 python3 "$here/ap14_tw.py" gen "$ROM18GEN" 18
rc_is K10 rom16_datei_model_unabhaengig 0 python3 "$here/ap14_tw.py" check "$ROM16" 16 "$B/rom/check16.txt"
rc_is K10 rom18_datei_model_unabhaengig 0 python3 "$here/ap14_tw.py" check "$ROM18" 18 "$B/rom/check18.txt"
ok=0
if [ -r "$ROM18" ] && cmp -s <(grep -v '^//' "$ROM18GEN") <(grep -v '^//' "$ROM18"); then ok=1; fi
record K10 rom18_rtlrom_gleich_model $ok "datei=rtl/rom/twiddle64_tx_s20p18.hex"
# Vorschlag aus AP-M1 (fremdes Paket, nur gelesen): gleicher Inhalt wie das ausgelieferte ROM
REQ18=$fpga/tb/apm1/rom_request/twiddle64_tx_s20p18.hex
ok=0
if [ -r "$REQ18" ] && cmp -s <(grep -v '^//' "$REQ18") <(grep -v '^//' "$ROM18"); then ok=1; fi
record K10 rom18_gleich_vorschlag_apm1 $ok "datei=tb/apm1/rom_request/twiddle64_tx_s20p18.hex"

# ---------------------------------------------------------------- Model-Vektoren (Ebene B)
# Konfigurationen: <name> <DW> <TWF> <INVERSE> <IW> <ROM> <Kriterium>
CFGS="fwd24:24:16:0:16:$ROM16:K1 inv25:25:16:1:18:$ROM16:K2 inv27:27:18:1:20:$ROM18:K3"
for c in $CFGS; do
    IFS=: read -r name dw twf inv iw rom kk <<<"$c"
    invopt=""; [ "$inv" = 1 ] && invopt="--inverse"
    rc_is $kk model_gen_$name 0 python3 "$M/fft64.py" gen "$B/vec/m_$name" --dw $dw --twf $twf $invopt --n "$NBLK" --seed 1
    rc_is $kk prep_$name 0 python3 "$here/ap14_prep.py" blocks "$B/vec/$name" --dw $dw --iw $iw \
        --src "$B/vec/m_${name}_in.txt" "$B/vec/m_${name}_out.txt"
    # Ueberlaufsatz: Eingaenge ueber den ganzen DW-Bereich, verschraenkt mit Bloecken ohne Ueberlauf
    rc_is K7 model_gen_ovf_$name 0 python3 "$M/fft64.py" gen "$B/vec/m_${name}_full" --dw $dw --twf $twf $invopt \
        --n "$NOVF" --seed 2 --iw $dw
    rc_is K7 prep_ovf_$name 0 python3 "$here/ap14_prep.py" blocks "$B/vec/${name}_ovf" --dw $dw --iw $dw \
        --src "$B/vec/m_${name}_full_in.txt" "$B/vec/m_${name}_full_out.txt" \
        --src "$B/vec/m_${name}_in.txt" "$B/vec/m_${name}_out.txt" --limit "$NOVF"
    rc_is K8 prep_stb_$name 0 python3 "$here/ap14_prep.py" blocks "$B/vec/${name}_stb" --dw $dw --iw $iw \
        --src "$B/vec/m_${name}_in.txt" "$B/vec/m_${name}_out.txt" --limit "$NSTB"
    rc_is K11 prep_neg_$name 0 python3 "$here/ap14_prep.py" blocks "$B/vec/${name}_neg" --dw $dw --iw $iw \
        --src "$B/vec/m_${name}_in.txt" "$B/vec/m_${name}_out.txt" --first 100 --limit "$NNEG"
    # Abdeckung laut Plan: >= 10 000 Bloecke inkl. Vollausschlag
    mt=$B/vec/$name.meta
    n=$(kv "$mt" NBLK); fs=$(kv "$mt" N_FULLSCALE); o=$(kv "$mt" N_OVF); z=$(kv "$mt" N_ZERO)
    ok=0; [ "${n:-0}" -ge 10000 ] && [ "${fs:-0}" -ge 1 ] && [ "${o:-1}" = 0 ] && ok=1
    record $kk abdeckung_$name $ok "bloecke=${n:-0},nur_vollausschlag=${fs:-0},null=${z:-0},ueberlauf=${o:-?},eingang_max=$(kv "$mt" IN_MAXABS),ausgang_max=$(kv "$mt" OUT_MAXABS)"
    mt=$B/vec/${name}_ovf.meta
    n=$(kv "$mt" NBLK); o=$(kv "$mt" N_OVF)
    ok=0; [ "${o:-0}" -ge 100 ] && [ $((${n:-0} - ${o:-0})) -ge 100 ] && ok=1
    record K7 abdeckung_ovf_$name $ok "bloecke=${n:-0},mit_ueberlauf=${o:-0}"
done

# s6 -> s7 ueber das Model der Sendekette (alle 10 Vektorsaetze, beide Formate)
SETS="dl_mcs0 dl_mcs1 dl_mcs2 dl_mcs3 dl_mcs4 dl_mcs5 dl_mcs6 dl_mix ul_mix ul_rach"
for f in arch m1; do
    opt=""; [ $f = arch ] && opt="--arch-format"
    dirs=""
    for s in $SETS; do
        bg tx_${f}_$s python3 "$M/tx.py" "$ref/vectors/$s" "$B/tx/$f/$s" $opt
        dirs="$dirs --dir $B/tx/$f/$s"
    done
    eval "dirs_$f=\$dirs"
done
wait
nfail=0
for f in arch m1; do for s in $SETS; do [ "$(cat "$B/sim/tx_${f}_$s.rc" 2>/dev/null)" = 0 ] || nfail=$((nfail + 1)); done; done
ok=0; [ $nfail -eq 0 ] && ok=1
record K4 model_tx_20_laeufe $ok "fehlgeschlagen=$nfail"
rc_is K4 prep_tx_arch 0 python3 "$here/ap14_prep.py" tx "$B/vec/tx_arch" --dw 25 --twf 16 $dirs_arch
rc_is K4 prep_tx_m1 0 python3 "$here/ap14_prep.py" tx "$B/vec/tx_m1" --dw 27 --twf 18 $dirs_m1
for f in arch m1; do
    mt=$B/vec/tx_$f.meta
    n=$(kv "$mt" NBLK); ns=$(kv "$mt" N_SETS)
    # alle 10 Saetze; ap14_prep.py bricht ab, wenn ein s7-Datensatz keinem s6-Symbol zugeordnet ist
    ok=0; [ "${n:-0}" -ge 2000 ] && [ "${ns:-0}" = 10 ] && ok=1
    record K4 abdeckung_tx_$f $ok "saetze=${ns:-0},symbole_s6=$(kv "$mt" N_SYM_S6),symbole_mit_ifft=${n:-0},zellbetrag_max=$(kv "$mt" IN_MAXABS)"
done

# ---------------------------------------------------------------- Kompilate
ivl() {      # <ausgabe> <NBLK> <DW> <TWF> <INVERSE> <ROM>
    iverilog -g2001 -Wall -o "$1" "-Ptb_ap14.NBLK=$2" "-Ptb_ap14.DW=$3" "-Ptb_ap14.TWF=$4" "-Ptb_ap14.INVERSE=$5" \
        "-Ptb_ap14.TW_FILE=\"$6\"" $TBSRC
}
nb() { local v; v=$(kv "$B/vec/$1.meta" NBLK); echo "${v:-1}"; }
for c in $CFGS; do
    IFS=: read -r name dw twf inv iw rom kk <<<"$c"
    rc_is $kk iverilog_$name 0 ivl "$B/$name.vvp" "$(nb $name)" $dw $twf $inv "$rom"
    rc_is K7 iverilog_${name}_ovf 0 ivl "$B/${name}_ovf.vvp" "$(nb ${name}_ovf)" $dw $twf $inv "$rom"
    rc_is K8 iverilog_${name}_stb 0 ivl "$B/${name}_stb.vvp" "$(nb ${name}_stb)" $dw $twf $inv "$rom"
    rc_is K11 iverilog_${name}_neg 0 ivl "$B/${name}_neg.vvp" "$(nb ${name}_neg)" $dw $twf $inv "$rom"
done
rc_is K4 iverilog_tx_arch 0 ivl "$B/tx_arch.vvp" "$(nb tx_arch)" 25 16 1 "$ROM16"
rc_is K4 iverilog_tx_m1 0 ivl "$B/tx_m1.vvp" "$(nb tx_m1)" 27 18 1 "$ROM18"
# Negativprobe "falsche Richtung": Vorwaertssatz auf einem invers parametrierten DUT
rc_is K11 iverilog_neg_richtung 0 ivl "$B/neg_dir.vvp" "$(nb fwd24_neg)" 24 16 1 "$ROM16"
# Negativprobe "falsches ROM": TWF 18 mit dem s18.16-ROM
rc_is K11 iverilog_neg_rom 0 ivl "$B/neg_rom.vvp" "$(nb inv27_neg)" 27 18 1 "$ROM16"
rc_is K11 neg_dateien 0 python3 "$here/ap14_neg.py" files "$B/vec/fwd24_neg" "$B/neg"

# ---------------------------------------------------------------- Simulationen (parallel)
# sim <name> <vvp> <satz> <hs_mode> <rst_every> [weitere Plusargs]
sim() {
    local name=$1 vvp=$2 set=$3 hs=$4 re=$5
    shift 5
    bg "$name" vvp -n "$vvp" "+stim_hex=$B/vec/$set.stim.hex" "+cmp_exp=$B/vec/$set.exp.hex" \
        "+ovf_exp=$B/vec/$set.ovf.hex" "+cmp_rpt=$B/sim/$name.cmp.rpt" "+ovf_rpt=$B/sim/$name.ovf.rpt" \
        "+out_hex=$B/sim/$name.out.hex" "+ovf_hex=$B/sim/$name.ovfout.hex" "+tb_rpt=$B/sim/$name.tb.rpt" \
        "+hs_mode=$hs" "+rst_every=$re" "$@"
}
# nsim <name> <vvp> <stim> <exp> <ovf>
nsim() {
    bg "$1" vvp -n "$2" "+stim_hex=$3" "+cmp_exp=$4" "+ovf_exp=$5" "+cmp_rpt=$B/sim/$1.cmp.rpt" \
        "+ovf_rpt=$B/sim/$1.ovf.rpt" "+out_hex=$B/sim/$1.out.hex" "+ovf_hex=$B/sim/$1.ovfout.hex" \
        "+tb_rpt=$B/sim/$1.tb.rpt" "+hs_mode=0"
}
for c in $CFGS; do
    IFS=: read -r name dw twf inv iw rom kk <<<"$c"
    sim ${name}_hs0 "$B/$name.vvp" $name 0 0
    sim ${name}_hs1 "$B/$name.vvp" $name 1 0
    sim ${name}_ovf_hs0 "$B/${name}_ovf.vvp" ${name}_ovf 0 0
    sim ${name}_ovf_hs1_rst "$B/${name}_ovf.vvp" ${name}_ovf 1 5
    sim ${name}_stb_hs0 "$B/${name}_stb.vvp" ${name}_stb 0 0
    sim ${name}_stb_128 "$B/${name}_stb.vvp" ${name}_stb 2 0 +hnap_strobe_mode=0
    sim ${name}_stb_390 "$B/${name}_stb.vvp" ${name}_stb 2 0 +hnap_strobe_mode=1
done
sim tx_arch_hs0 "$B/tx_arch.vvp" tx_arch 0 0
sim tx_m1_hs0 "$B/tx_m1.vvp" tx_m1 0 0
V=$B/vec/fwd24_neg
nsim neg_ok        "$B/fwd24_neg.vvp" "$V.stim.hex"           "$V.exp.hex"            "$V.ovf.hex"
nsim neg_exp_bit   "$B/fwd24_neg.vvp" "$V.stim.hex"           "$B/neg/exp_bit.hex"    "$V.ovf.hex"
nsim neg_stim_bit  "$B/fwd24_neg.vvp" "$B/neg/stim_bit.hex"   "$V.exp.hex"            "$V.ovf.hex"
nsim neg_exp_kurz  "$B/fwd24_neg.vvp" "$V.stim.hex"           "$B/neg/exp_short.hex"  "$V.ovf.hex"
nsim neg_ovf_flag  "$B/fwd24_neg.vvp" "$V.stim.hex"           "$V.exp.hex"            "$B/neg/ovf_flip.hex"
nsim neg_richtung  "$B/neg_dir.vvp"   "$V.stim.hex"           "$V.exp.hex"            "$V.ovf.hex"
nsim neg_rom       "$B/neg_rom.vvp"   "$B/vec/inv27_neg.stim.hex" "$B/vec/inv27_neg.exp.hex" "$B/vec/inv27_neg.ovf.hex"
nsim neg_ok_inv27  "$B/inv27_neg.vvp" "$B/vec/inv27_neg.stim.hex" "$B/vec/inv27_neg.exp.hex" "$B/vec/inv27_neg.ovf.hex"
# Mutationstest der ROMs (eigene Parallelitaet, laeuft neben den langen Simulationen)
MJ=$((JOBS / 3)); [ $MJ -lt 2 ] && MJ=2
bg mut_rom16_fwd24 python3 "$here/ap14_tw.py" mut "$ROM16" 16 "$B/fwd24_neg.vvp" "$B/vec/fwd24_neg" "$B/rom/mut16f" "$B/rom/mut16_fwd24.txt" --jobs $MJ
bg mut_rom16_inv25 python3 "$here/ap14_tw.py" mut "$ROM16" 16 "$B/inv25_neg.vvp" "$B/vec/inv25_neg" "$B/rom/mut16i" "$B/rom/mut16_inv25.txt" --jobs $MJ
bg mut_rom18_inv27 python3 "$here/ap14_tw.py" mut "$ROM18" 18 "$B/inv27_neg.vvp" "$B/vec/inv27_neg" "$B/rom/mut18i" "$B/rom/mut18_inv27.txt" --jobs $MJ
wait

# ---------------------------------------------------------------- K1/K2/K3 Ebene B, K4, K7
for c in $CFGS; do
    IFS=: read -r name dw twf inv iw rom kk <<<"$c"
    bg_rc $kk ${name}_hs0 0; cmp_pass $kk ${name}_hs0
    bg_rc K7 ${name}_ovf_hs0 0; cmp_pass K7 ${name}_ovf_hs0
done
for f in arch m1; do bg_rc K4 tx_${f}_hs0 0; cmp_pass K4 tx_${f}_hs0; done

# ---------------------------------------------------------------- K8 Raster
for c in $CFGS; do
    IFS=: read -r name dw twf inv iw rom kk <<<"$c"
    for s in ${name}_hs1 ${name}_ovf_hs1_rst ${name}_stb_hs0 ${name}_stb_128 ${name}_stb_390; do
        bg_rc K8 $s 0; cmp_pass K8 $s
    done
    same K8 ${name}_zufallsraster_identisch "$B/sim/${name}_hs0.out.hex" "$B/sim/${name}_hs1.out.hex"
    same K8 ${name}_ovf_raster_reset_identisch "$B/sim/${name}_ovf_hs0.out.hex" "$B/sim/${name}_ovf_hs1_rst.out.hex"
    same K8 ${name}_ovf_flags_identisch "$B/sim/${name}_ovf_hs0.ovfout.hex" "$B/sim/${name}_ovf_hs1_rst.ovfout.hex"
    same K8 ${name}_strobe_128_gleich_390 "$B/sim/${name}_stb_128.out.hex" "$B/sim/${name}_stb_390.out.hex"
    same K8 ${name}_strobe_gleich_dicht "$B/sim/${name}_stb_hs0.out.hex" "$B/sim/${name}_stb_128.out.hex"
    set -- $(cat "$B/sim/${name}_ovf_hs1_rst.tb.rpt" 2>/dev/null)
    ok=0; [ "${7:-0}" -ge 100 ] && [ "${8:-0}" -ge 1000 ] && ok=1
    record K8 ${name}_resets_und_stoerpulse $ok "resets=${7:-0},stoerpulse_bei_busy=${8:-0}"
    set -- $(cat "$B/sim/${name}_hs1.tb.rpt" 2>/dev/null)
    ok=0; [ "${8:-0}" -ge 1000 ] && ok=1
    record K8 ${name}_stoerpulse $ok "stoerpulse_bei_busy=${8:-0}"
done

# ---------------------------------------------------------------- K5 Ebene C (DUT-Ausgang gegen double)
LC=$here/ap14_levelc.py
lc() {       # <name> <satz> <DW> [--inverse]
    local name=$1 set=$2 dw=$3 v ok=0
    shift 3
    rc_is K5 levelc_$name 0 python3 "$LC" "$B/vec/$set.stim.hex" "$B/sim/${set}_hs0.out.hex" "$B/meas_$name.txt" --dw $dw "$@"
    v=$(kv "$B/meas_$name.txt" REL_BLKMAX_MAX)
    num_le "${v:-9}" 6.103515625e-05 && [ "$(kv "$B/meas_$name.txt" ZERO_BAD)" = 0 ] && ok=1
    record K5 rel_blockmax_$name $ok "max=${v:-?}(grenze:2^-14=6.1035e-05),bloecke=$(kv "$B/meas_$name.txt" N_BLK),nullbloecke_falsch=$(kv "$B/meas_$name.txt" ZERO_BAD),abs_max_lsb=$(kv "$B/meas_$name.txt" ABS_MAX_LSB),rel_vollausschlag=$(kv "$B/meas_$name.txt" REL_FULLSCALE_MAX)"
}
lc fwd24 fwd24 24
lc inv25 inv25 25 --inverse
lc inv27 inv27 27 --inverse
lc tx_arch tx_arch 25 --inverse
lc tx_m1 tx_m1 27 --inverse

# ---------------------------------------------------------------- K6 Taktzahlen
# Bericht: lat_min lat_max tot_min tot_max nblk takte n_reset n_stoer
for c in $CFGS; do
    IFS=: read -r name dw twf inv iw rom kk <<<"$c"
    set -- $(cat "$B/sim/${name}_hs0.tb.rpt" 2>/dev/null)
    ok=0; [ "${1:-x}" = "${2:-y}" ] && [ "${2:-9999}" -le 700 ] && ok=1
    record K6 ${name}_start_bis_done $ok "min=${1:-?},max=${2:-?}(grenze:700)"
    ok=0; [ "${3:-x}" = "${4:-y}" ] && [ "${4:-9999}" -le 700 ] && ok=1
    record K6 ${name}_laden_bis_done_dicht $ok "min=${3:-?},max=${4:-?}(grenze:700)"
    for s in ${name}_hs1 ${name}_ovf_hs0 ${name}_ovf_hs1_rst ${name}_stb_128 ${name}_stb_390; do
        set -- $(cat "$B/sim/$s.tb.rpt" 2>/dev/null)
        ok=0; [ "${1:-x}" = "${2:-y}" ] && [ "${2:-9999}" -le 700 ] && ok=1
        record K6 ${s}_start_bis_done $ok "min=${1:-?},max=${2:-?}(grenze:700)"
    done
done
for f in arch m1; do
    set -- $(cat "$B/sim/tx_${f}_hs0.tb.rpt" 2>/dev/null)
    ok=0; [ "${1:-x}" = "${2:-y}" ] && [ "${4:-9999}" -le 700 ] && ok=1
    record K6 tx_${f}_laden_bis_done_dicht $ok "start_bis_done=${1:-?}..${2:-?},laden_bis_done=${3:-?}..${4:-?}(grenze:700)"
done

# ---------------------------------------------------------------- K10 Mutationstest
for m in mut16_fwd24:mut_rom16_fwd24 mut16_inv25:mut_rom16_inv25 mut18_inv27:mut_rom18_inv27; do
    f=${m%%:*}; j=${m##*:}
    bg_rc K10 $j 0
    n=$(kv "$B/rom/$f.txt" N_MUT); u=$(kv "$B/rom/$f.txt" N_UNDETECTED)
    ok=0; [ "${n:-0}" -ge 1152 ] && [ "${u:-1}" = 0 ] && [ "$(kv "$B/rom/$f.txt" BASE_RC)" = 0 ] && ok=1
    record K10 ${f}_jedes_bit_erkannt $ok "mutationen=${n:-0},unerkannt=${u:-?}"
done

# ---------------------------------------------------------------- K11 Negativproben
bg_rc K11 neg_ok 0
bg_rc K11 neg_ok_inv27 0
for s in neg_exp_bit neg_stim_bit neg_exp_kurz neg_ovf_flag neg_richtung neg_rom; do bg_rc K11 $s nz; done
# Ebene-C-Skript muss einen Fehler von 2^-11 des Vollausschlags erkennen
rc_is K11 neg_levelc_ok 0 python3 "$LC" "$V.stim.hex" "$B/sim/neg_ok.out.hex" "$B/neg/meas_ok.txt" --dw 24
rc_is K11 neg_levelc_datei 0 python3 "$here/ap14_neg.py" out "$B/sim/neg_ok.out.hex" "$B/neg/out_bad.hex" 24
rc_is K11 neg_levelc_fehler nz python3 "$LC" "$V.stim.hex" "$B/neg/out_bad.hex" "$B/neg/meas_bad.txt" --dw 24
# falsche Richtung im Ebene-C-Skript
rc_is K11 neg_levelc_richtung nz python3 "$LC" "$V.stim.hex" "$B/sim/neg_ok.out.hex" "$B/neg/meas_dir.txt" --dw 24 --inverse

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
python3 "$here/ap14_report.py" "$B" "$here/RESULT.md" >"$B/log/report.log" 2>&1 || { echo "RESULT.md nicht geschrieben"; total_fail=$((total_fail + 1)); }
# grosse Zwischendateien entfernen (Messwerte, Berichte und Logs bleiben)
rm -rf "$B/tx" "$B"/vec/m_*.txt
if [ $total_fail -eq 0 ]; then
    echo "HNAP_TB_RESULT ap14 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap14 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
