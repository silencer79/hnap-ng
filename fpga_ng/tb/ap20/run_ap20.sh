#!/usr/bin/env bash
# run_ap20.sh - Abnahme AP-20 (PLAN §3 "AP-20": hnap_tx_coder, hnap_mapper). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  Pruefsummen der Vektoren (PLAN §1 Regel 7); HNAP-Arbeitsbaum unveraendert (Regel 1)
#   K1  Ebene A: s4 exakt (Symbolindizes) und Zellenzahl je Kanal 504/500/504/502/504/503/504,
#       56 (DLCTRL), 32 (Sync-Info, ULCTRL, RACH) - alle 10 TX-Saetze
#   K2  Ebene A: s5 exakt nach Index-Rueckrechnung (Belegung, Modulation, Symbolindex je Bin) und
#       Ausgabefolge aufsteigend (Naht N1); ul_mix ausserhalb der aus den Vektoren abgeleiteten
#       Maske (53 Altzellen, ARCH §6.4/§17 W12)
#   K3  DLCTRL aus den Nibbles (Register ASSIGNp) ergibt s0_prescramble_bytes aller Subframes von
#       dl_mix (und aller dl_mcs*)
#   K4  Sync-Info und Association Request aus Registerwerten (BS_SYNCINFO, UE_RACH) exakt: Vektoren,
#       Zufallswerte gegen die liquid-Bibliothek (ap20_cref, vorher gegen alle 10 Saetze geprueft),
#       Goldens D09 §9.3/§10
#   K5  Ebene B: Zellenwerte s20.8 = model/hnap_fxp/tx.py (FMT_M1), alle Saetze
#   K6  Ebene A: Kette s1 -> s2 -> s3 (Codierer-Eingang, Codebits, Bitspeicher nach Interleaver)
#   K7  Zeitverhalten (PLAN §1 Regel 5, [Stufe 1] fuer Module ohne smp_stb): Ausgaben identisch bei
#       dichtester Folge, Zufallspausen, einem Auftrag je Strobe (128 fest, 390/391) und mit
#       Coder parallel zum Mapper (ovl); Gleichzeitigkeit tatsaechlich aufgetreten
#   K8  Budget (Regel 6): Coder-Auftrag und Mapper-Symbol je <= 8704 Takte (68 x 128); keine
#       Protokollverletzung (sym_ovr, err, Zelle nach sym_done, Deskriptor/Latch)
#   K9  Drei Werkzeugstufen (Regel 4) fuer RTL und Testbenches
#   K10 Negativproben (Solldateien und Stimulus verfaelscht) liefern Exit-Code != 0 bzw. FAIL
#   M   Mutationstest (mut_ap20.py): jede Mutation des RTL wird erkannt
#   Z   Zusatz: Zufallsszenarien (Ebene A s0...s4 ueber ap20_cref, Ebene B s5/Zellen),
#       gerichtete Pruefungen tb_ap20_misc, Gegenprobe ap20_cref gegen alle 10 C-Saetze
# Bewertet werden nur Exit-Codes und Dateivergleiche (ap20_cmp.py, cmp), keine Textsuche in Logs.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
rtl=$fpga/rtl
com=$fpga/tb/common
hnap=$(cd "$fpga/../HNAP4PlutoSDR" && pwd)
LINT=$fpga/tools/lint.sh
PREP=$here/ap20_prep.py
CMP=$here/ap20_cmp.py
COR=$here/corrupt.py
NEGOPS=$here/ap20_negops.py
B=$here/build
NP=${AP20_JOBS:-$(nproc 2>/dev/null || echo 4)}
[ "$NP" -gt 16 ] && NP=16

case "$B" in
    */tb/ap20/build) ;;
    *) echo "run_ap20.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" "$B/cref" "$B/sets" "$B/sim" "$B/neg" || exit 99
: >"$B/checks.txt"
: >"$B/measure.txt"

KS="K0 K1 K2 K3 K4 K5 K6 K7 K8 K9 K10 M Z"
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
cmpst() {    # <K> <name> <ist> <soll> [maske] - Vergleich ueber ap20_cmp.py; leere Solldatei erlaubt
    local k=$1 name=$2 ist=$3 soll=$4 mask=${5:-} rpt ok=0
    rpt=$B/log/$name.rpt
    [ -s "$soll" ] || rpt=$B/log/$name.empty.rpt
    python3 "$CMP" "$ist" "$soll" "$rpt" $mask >/dev/null 2>&1 && ok=1
    record "$k" "$name" $ok "$(tr ' ' , <"$rpt" 2>/dev/null)"
}
cmp_fail() { # <K> <name> <ist> <soll> [maske] - Negativprobe: Vergleich muss FAIL liefern
    local k=$1 name=$2 ist=$3 soll=$4 mask=${5:-} rpt=$B/neg/$2.rpt ok=0
    python3 "$CMP" "$ist" "$soll" "$rpt" $mask >/dev/null 2>&1 || ok=1
    record "$k" "$name" $ok "erkannt:$(tr ' ' , <"$rpt" 2>/dev/null)"
}
meta() {     # <datei> <schluessel>
    sed -n "s/^$2=//p" "$1"
}

# ------------------------------------------------------------------------------ K0
rc_is K0 sha256 0 sh -c "cd '$ref/vectors' && sha256sum -c --quiet SHA256SUMS"
st=$(git -C "$hnap" status --short 2>&1)
ok=0; [ -z "$st" ] && ok=1
record K0 hnap_unveraendert $ok "git_status_zeilen=$(printf '%s' "$st" | grep -c .)"

# ------------------------------------------------------------------------------ Referenzgenerator
CREF=$B/cref/ap20_cref
rc_is Z cref_bauen 0 gcc -O1 -Wall -Wextra -Werror -I"$ref/prefix/include" -o "$CREF" "$here/ap20_cref.c" \
    "$ref/prefix/lib/libliquid.a" -L"$ref/prefix/lib" -Wl,-rpath,"$ref/prefix/lib" -lfec -lm

CSETS="dl_mix dl_mcs0 dl_mcs1 dl_mcs2 dl_mcs3 dl_mcs4 dl_mcs5 dl_mcs6 ul_mix ul_rach"
SSETS="synth_dl0 synth_dl1 synth_ul0 synth_ul1"
for s in $CSETS; do
    rc_is Z "crefchk_$s" 0 python3 "$PREP" crefchk "$ref/vectors/$s" "$CREF" "$B/cref/chk_$s"
    [ -f "$B/cref/chk_$s.crefchk" ] && echo "crefchk $s $(cat "$B/cref/chk_$s.crefchk")" >>"$B/measure.txt"
done

# ------------------------------------------------------------------------------ Stimulus/Sollwerte
for s in $CSETS; do
    rc_is Z "prep_$s" 0 python3 "$PREP" cset "$ref/vectors/$s" "$B/sets/$s"
done
rc_is Z prep_synth_dl0 0 python3 "$PREP" synth dl 11 "$CREF" "$B/sets/synth_dl0"
rc_is Z prep_synth_dl1 0 python3 "$PREP" synth dl 31 "$CREF" "$B/sets/synth_dl1"
rc_is Z prep_synth_ul0 0 python3 "$PREP" synth ul 12 "$CREF" "$B/sets/synth_ul0"
rc_is Z prep_synth_ul1 0 python3 "$PREP" synth ul 32 "$CREF" "$B/sets/synth_ul1"

# ------------------------------------------------------------------------------ Uebersetzen
RTLS="$rtl/hnap_tx_coder.v $rtl/hnap_conv_enc.v $rtl/hnap_crc_liquid.v $rtl/hnap_scrambler.v \
      $rtl/hnap_mapper.v $rtl/hnap_cellmap.v $rtl/hnap_ilv_rom.v"
REGS="$rtl/hnap_symtab.v $rtl/hnap_axil_regs.v $rtl/hnap_txmem.v $rtl/hnap_usertab.v $rtl/hnap_irq.v"
# shellcheck disable=SC2086
rc_is Z tb_uebersetzen 0 iverilog -g2001 -Wall -o "$B/tb.vvp" \
    -P "tb_ap20.ROM_DIR=\"$rtl/rom/\"" -P "tb_ap20.CROM_DIR=\"$rtl/rom/\"" \
    "$here/tb_ap20.v" "$com/hnap_tb_strobe.v" "$com/axil_bfm.v" $RTLS $REGS
# shellcheck disable=SC2086
rc_is Z misc_uebersetzen 0 iverilog -g2001 -Wall -o "$B/misc.vvp" \
    -P "tb_ap20_misc.ROM_DIR=\"$rtl/rom/\"" -P "tb_ap20_misc.CROM_DIR=\"$rtl/rom/\"" \
    "$here/tb_ap20_misc.v" $RTLS
for f in "$B/log/tb_uebersetzen.log" "$B/log/misc_uebersetzen.log"; do
    ok=0; [ ! -s "$f" ] && ok=1
    record K9 "iverilog_Wall_$(basename "$f" .log)" $ok "meldungen=$(grep -c . "$f")"
done

# ------------------------------------------------------------------------------ Simulationslaeufe
# Varianten: name ops pace ovl strobe_mode
VARS="seq0:seq:0:0:0 seq1:seq:1:0:0 stb128:seq:2:0:0 stb390:seq:2:0:1 ovl0:ovl:0:1:0 ovl1:ovl:1:1:0"
: >"$B/jobs.txt"
for s in $CSETS $SSETS; do
    for v in $VARS; do
        IFS=: read -r vn ops pace ovl stb <<<"$v"
        o=$B/sim/$s.$vn
        echo "timeout 3600 vvp -n '$B/tb.vvp' +ops='$B/sets/$s.$ops.ops' +out='$o' +pace=$pace +ovl=$ovl +seed=$((${#s} * 7 + pace + 3)) +hnap_strobe_mode=$stb >'$o.log' 2>&1; echo \$? >'$o.rc'" >>"$B/jobs.txt"
    done
done
echo "timeout 600 vvp -n '$B/misc.vvp' +out='$B/sim/misc.rpt' >'$B/sim/misc.log' 2>&1; echo \$? >'$B/sim/misc.rc'" >>"$B/jobs.txt"
t_start=$(date +%s)
xargs -P "$NP" -d '\n' -I{} bash -c '{}' <"$B/jobs.txt"
echo "simulationen $(grep -c . "$B/jobs.txt") laeufe in $(( $(date +%s) - t_start )) s (parallel $NP)" >>"$B/measure.txt"

STAGES="s0 s1 s2 s3 len s4 cnt s5 cell seq"
stage_k() {  # Kriterium je Stufe fuer die C-Saetze
    case "$1" in
        s4|cnt) echo K1 ;; s5|seq) echo K2 ;; s0) echo K3 ;; cell) echo K5 ;; *) echo K6 ;;
    esac
}
for s in $CSETS $SSETS; do
    is_c=0; case " $CSETS " in *" $s "*) is_c=1 ;; esac
    rc0=$(cat "$B/sim/$s.seq0.rc" 2>/dev/null || echo 99)
    k=Z; [ $is_c -eq 1 ] && k=K8
    record "$k" "lauf_${s}_seq0" "$([ "$rc0" -eq 0 ] && echo 1 || echo 0)" "rc=$rc0,rpt=$(tr ' ' , <"$B/sim/$s.seq0.rpt" 2>/dev/null)"
    for st in $STAGES; do
        mask=""; [ "$st" = s5 ] && mask=$B/sets/$s.s5.mask
        k=Z; [ $is_c -eq 1 ] && k=$(stage_k "$st")
        cmpst "$k" "${s}_seq0_$st" "$B/sim/$s.seq0.$st.out" "$B/sets/$s.$st.exp" "$mask"
    done
    # K7: alle Varianten bytegleich zu seq0 (ovl ohne s3)
    for v in $VARS; do
        IFS=: read -r vn ops pace ovl stb <<<"$v"
        [ "$vn" = seq0 ] && continue
        rc=$(cat "$B/sim/$s.$vn.rc" 2>/dev/null || echo 99)
        nd=0; nst=0
        for st in $STAGES; do
            [ "$ovl" = 1 ] && [ "$st" = s3 ] && continue
            nst=$((nst + 1))
            cmp -s "$B/sim/$s.seq0.$st.out" "$B/sim/$s.$vn.$st.out" || nd=$((nd + 1))
        done
        ok=0; [ "$rc" -eq 0 ] && [ $nd -eq 0 ] && ok=1
        record K7 "gleich_${s}_$vn" $ok "rc=$rc,stufen=$nst,verschieden=$nd,rpt=$(tr ' ' , <"$B/sim/$s.$vn.rpt" 2>/dev/null)"
    done
    conc=$(awk '{print $7}' "$B/sim/$s.ovl0.rpt" 2>/dev/null)
    ndata=$(grep -c "^[03] " "$B/sets/$s.len.exp")
    ok=0; [ "${conc:-0}" -gt 0 ] && ok=1; [ "$ndata" -lt 2 ] && ok=1
    record K7 "gleichzeitig_$s" $ok "takte_coder_schreibt_mapper_liest=${conc:-?},datenslots=$ndata"
done

# K1: Zellenzahlen je (Art, MCS) ueber alle C-Saetze = Tabelle aus PLAN/D09 §8.7
want="dlctrl:0:56 dlslot:0:504 dlslot:1:500 dlslot:2:504 dlslot:3:502 dlslot:4:504 dlslot:5:503 dlslot:6:504 rach:0:32 syncinfo:0:32 ulctrl:0:32 ulslot:0:504 ulslot:1:500 ulslot:2:504 ulslot:3:502 ulslot:4:504 ulslot:5:503 ulslot:6:504"
got=$(for s in $CSETS; do meta "$B/sets/$s.meta" NCELL | tr ',' '\n'; done | sort -u | tr '\n' ' ' | sed 's/ $//')
ok=0; [ "$got" = "$want" ] && ok=1
record K1 zellenzahlen_abdeckung $ok "$(echo "$got" | tr ' ' ,)"
ncnt=0; for s in $CSETS; do ncnt=$((ncnt + $(grep -c . "$B/sets/$s.cnt.exp"))); done
record K1 kanaele_gezaehlt 1 "kanaele=$ncnt"

# K2: Maske und Rueckrechnung
for s in $CSETS; do
    m=$B/sets/$s.meta
    st=$(meta "$m" STALE); su=$(meta "$m" STALE_UNVERIFIED); un=$(meta "$m" S5_UNKNOWN); sb=$(meta "$m" S5S4_BAD)
    want_st=0; [ "$s" = ul_mix ] && want_st=53
    ok=0; [ "$st" -eq $want_st ] && [ "$su" -eq 0 ] && [ "$un" -eq 0 ] && [ "$sb" -eq 0 ] && ok=1
    record K2 "rueckrechnung_$s" $ok "altzellen=$st(soll:$want_st),ungeklaert=$su,unbekannt=$un,s5_gegen_s4=$(meta "$m" S5S4_N)/$sb,symbole=$(meta "$m" NSYM)"
done

# K3: DLCTRL in dl_mix = 16 Subframes
n=$(meta "$B/sets/dl_mix.meta" N_DLCTRL)
ok=0; [ "$n" -eq 16 ] && ok=1
record K3 dlctrl_dl_mix_subframes $ok "dlctrl=$n,s0_bytes=$(meta "$B/sets/dl_mix.meta" N_S0)"

# K4: Registerwerte
for s in dl_mix dl_mcs0 ul_rach synth_dl0 synth_dl1 synth_ul0 synth_ul1; do
    ok=1
    for st in s0 s1 s2 s4; do
        python3 "$CMP" "$B/sim/$s.seq0.$st.out" "$B/sets/$s.$st.exp" "$B/log/k4_${s}_$st$([ -s "$B/sets/$s.$st.exp" ] || echo .empty).rpt" >/dev/null 2>&1 || ok=0
    done
    record K4 "register_$s" $ok "$(meta "$B/sets/$s.meta" REGS)"
done
ok=1; for s in $CSETS; do grep -q "abweichende_stufen=0 " "$B/cref/chk_$s.crefchk" 2>/dev/null || ok=0; done
record K4 cref_gegen_alle_c_saetze $ok "$(cat "$B"/cref/chk_*.crefchk 2>/dev/null | awk '{split($1,a,"=");split($3,c,"=");n+=a[2];v+=c[2]} END{print "kanaele=" n ",werte=" v}')"
rc=$(cat "$B/sim/misc.rc" 2>/dev/null || echo 99)
record K4 goldens_misc "$([ "$rc" -eq 0 ] && echo 1 || echo 0)" "rc=$rc,$(tr ' ' , <"$B/sim/misc.rpt" 2>/dev/null)"
record Z misc "$([ "$rc" -eq 0 ] && echo 1 || echo 0)" "rc=$rc,$(tr ' ' , <"$B/sim/misc.rpt" 2>/dev/null)"

# K8: Budget
LIM=8704
maxc=$(cat "$B"/sim/*.tim.out 2>/dev/null | awk '$1=="code"{if($4>m)m=$4} END{print m+0}')
maxs=$(cat "$B"/sim/*.tim.out 2>/dev/null | awk '$1=="sym_max"{if($2>m)m=$2} END{print m+0}')
ok=0; [ "$maxc" -gt 0 ] && [ "$maxc" -le $LIM ] && ok=1
record K8 coder_budget $ok "max_takte=$maxc,grenze=$LIM"
ok=0; [ "$maxs" -gt 0 ] && [ "$maxs" -le $LIM ] && ok=1
record K8 mapper_budget $ok "max_takte=$maxs,grenze=$LIM"
{
    echo "# Takte je Coder-Auftrag (Annahme bis done), Maximum ueber alle Laeufe: kind mcs takte"
    cat "$B"/sim/*.tim.out | awk '$1=="code"{k=$2" "$3; if($4>m[k])m[k]=$4} END{for(k in m)print "code",k,m[k]}' | sort -k2,2n -k3,3n
    echo "# Takte je Mapper-Symbol (sym_start bis sym_done) nach Modulation 0 QPSK ... 3 256-QAM"
    cat "$B"/sim/*.tim.out | awk '$1=="sym_mod"{k=$2; if($3>m[k])m[k]=$3} END{for(k in m)print "sym_mod",k,m[k]}' | sort -k2,2n
    echo "# je Satz (seq0): fehler auftraege symbole zellen axi rueckgelesen gleichzeitig(ovl0)"
    for s in $CSETS $SSETS; do echo "satz $s $(cat "$B/sim/$s.seq0.rpt") ovl0_gleichzeitig=$(awk '{print $7}' "$B/sim/$s.ovl0.rpt")"; done
} >>"$B/measure.txt"

# ------------------------------------------------------------------------------ K9 Lint
rc_is K9 lint_tx_coder 0 "$LINT" -t hnap_tx_coder "$rtl/hnap_tx_coder.v" "$rtl/hnap_conv_enc.v" \
    "$rtl/hnap_crc_liquid.v" "$rtl/hnap_scrambler.v"
rc_is K9 lint_mapper 0 "$LINT" -t hnap_mapper "$rtl/hnap_mapper.v" "$rtl/hnap_cellmap.v"
# shellcheck disable=SC2086
rc_is K9 lint_tb_ap20 0 "$LINT" --tb -t tb_ap20 "$here/tb_ap20.v" "$com/hnap_tb_strobe.v" "$com/axil_bfm.v" $RTLS $REGS
# shellcheck disable=SC2086
rc_is K9 lint_tb_ap20_misc 0 "$LINT" --tb -t tb_ap20_misc "$here/tb_ap20_misc.v" $RTLS

# ------------------------------------------------------------------------------ K10 Negativproben
N=$B/neg
neg_exp() {  # <name> <satz> <stufe> <corrupt-modus...>
    local name=$1 s=$2 st=$3
    shift 3
    python3 "$COR" "$@" "$B/sets/$s.$st.exp" "$N/$name.exp" "$(( $(grep -c . "$B/sets/$s.$st.exp") / 2 ))" >/dev/null 2>&1
    mask=""; [ "$st" = s5 ] && mask=$B/sets/$s.s5.mask
    cmp_fail K10 "$name" "$B/sim/$s.seq0.$st.out" "$N/$name.exp" "$mask"
}
for st in s0 s1 s2 s3 len s4 s5 cell seq; do neg_exp "N_soll_${st}_gekippt" dl_mix "$st" flip; done
python3 "$COR" drop "$B/sets/dl_mcs1.cnt.exp" "$N/N_soll_cnt_gekuerzt.exp" >/dev/null 2>&1
cmp_fail K10 N_soll_cnt_gekuerzt "$B/sim/dl_mcs1.seq0.cnt.out" "$N/N_soll_cnt_gekuerzt.exp"
sed 's/^503$/504/' "$B/sets/dl_mcs5.cnt.exp" >"$N/N_soll_cnt_503_504.exp"
cmp_fail K10 N_soll_cnt_503_504 "$B/sim/dl_mcs5.seq0.cnt.out" "$N/N_soll_cnt_503_504.exp"
# ohne Maske: genau die 53 Altzellen weichen ab
python3 "$CMP" "$B/sim/ul_mix.seq0.s5.out" "$B/sets/ul_mix.s5.exp" "$N/N_ul_mix_ohne_maske.rpt" >/dev/null 2>&1
nb=$(awk '{print $4}' "$N/N_ul_mix_ohne_maske.rpt")
ok=0; [ "$nb" -eq 53 ] && ok=1
record K10 N_ul_mix_ohne_maske $ok "abweichungen=$nb(soll:53)"
# Stimulus wie eine fehlerhafte Software
neg_ops() {  # <name> <satz> <modus> <stufe|rc>
    local name=$1 s=$2 mode=$3 st=$4 rc ok=0
    if ! python3 "$NEGOPS" "$mode" "$B/sets/$s.seq.ops" "$N/$name.ops" >/dev/null 2>&1; then
        record K10 "$name" 0 "stelle_nicht_gefunden"; return
    fi
    timeout 1800 vvp -n "$B/tb.vvp" +ops="$N/$name.ops" +out="$N/$name" +pace=0 +ovl=0 >"$N/$name.log" 2>&1
    rc=$?
    if [ "$st" = rc ]; then
        [ $rc -ne 0 ] && ok=1
        record K10 "$name" $ok "rc=$rc(soll:!=0)"
    else
        [ $rc -ne 0 ] && ok=1
        python3 "$CMP" "$N/$name.$st.out" "$B/sets/$s.$st.exp" "$N/$name.rpt" >/dev/null 2>&1 || ok=1
        record K10 "$name" $ok "rc=$rc,$st:$(tr ' ' , <"$N/$name.rpt" 2>/dev/null)"
    fi
}
neg_ops N_ops_txmem_bit dl_mcs1 txmem s1
neg_ops N_ops_assign_nibble dl_mix assign s0
neg_ops N_ops_syncinfo_bit dl_mix syncinfo s0
neg_ops N_ops_rach_bit ul_rach rach s1
neg_ops N_ops_ulctrl_bit ul_mix ulctrl s1
neg_ops N_ops_ohne_commit dl_mcs0 nocommit rc
neg_ops N_ops_falsche_rolle ul_mix role rc
# Bankregel verletzt (Coder ueberschreibt die Bank, die der Mapper liest)
for m in dl ul; do
    seedb=11; [ $m = ul ] && seedb=12
    python3 "$PREP" badbank $m $seedb "$CREF" "$N/badbank_$m" >/dev/null 2>&1
    timeout 1800 vvp -n "$B/tb.vvp" +ops="$N/badbank_$m.ovl.ops" +out="$N/badbank_$m" +pace=0 +ovl=1 \
        >"$N/badbank_$m.log" 2>&1
    rc=$?
    ok=0; [ $rc -ne 0 ] && ok=1
    python3 "$CMP" "$N/badbank_$m.s4.out" "$N/badbank_$m.s4.exp" "$N/badbank_$m.rpt" >/dev/null 2>&1 || ok=1
    record K10 "N_bankregel_verletzt_$m" $ok "rc=$rc,s4:$(tr ' ' , <"$N/badbank_$m.rpt" 2>/dev/null)"
done

# ------------------------------------------------------------------------------ M Mutationstest
rc_is M mutationslauf 0 python3 "$here/mut_ap20.py" "$fpga" "$B" "$B/mut.txt"
if [ -f "$B/mut.txt" ]; then
    hdr=$(head -1 "$B/mut.txt")
    nm=$(echo "$hdr" | sed -n 's/.*mutanten=\([0-9]*\).*/\1/p')
    ne=$(echo "$hdr" | sed -n 's/.*erkannt=\([0-9]*\).*/\1/p')
    nu=$(echo "$hdr" | sed -n 's/.*ungueltig=\([0-9]*\).*/\1/p')
    orig=$(awk '$1=="orig"{print $2}' "$B/mut.txt")
    ok=0; [ "${orig:-0}" -eq 1 ] && ok=1
    record M original_besteht $ok "orig=${orig:-?}"
    ok=0; [ "${nm:-0}" -gt 0 ] && [ "${ne:-0}" -eq "${nm:-0}" ] && [ "${nu:-1}" -eq 0 ] && ok=1
    record M alle_erkannt $ok "mutanten=${nm:-?},erkannt=${ne:-?},ungueltig=${nu:-?}"
fi

# ------------------------------------------------------------------------------ Zusammenfassung
: >"$B/criteria.txt"
nfail=0
for k in $KS; do
    if [ "${kcnt[$k]}" -gt 0 ] && [ "${kfail[$k]}" -eq 0 ]; then
        echo "$k PASS pruefungen=${kcnt[$k]}" | tee -a "$B/criteria.txt"
    else
        echo "$k FAIL pruefungen=${kcnt[$k]} fehlgeschlagen=${kfail[$k]}" | tee -a "$B/criteria.txt"
        nfail=$((nfail + 1))
    fi
done
nchk=$(grep -c . "$B/checks.txt")
nbad=$(grep -c " FAIL " "$B/checks.txt")
if [ $nfail -eq 0 ]; then
    echo "HNAP_TB_RESULT ap20 PASS pruefungen=$nchk"
else
    echo "HNAP_TB_RESULT ap20 FAIL kriterien=$nfail pruefungen=$nchk fehlgeschlagen=$nbad"
fi
exit $nfail
