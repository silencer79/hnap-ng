#!/usr/bin/env bash
# run_ap16.sh - Abnahme AP-16 (PLAN §3 "AP-16"). Aufruf ueber "make all".
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K0  Pruefsummen der Vektoren (PLAN §1 Regel 7)
#   K1  Zaehler ueber 3 Frames exakt (68/64/8), BS
#   K2  BS: RX = TX - 2312 - RX_OFFSET_SMP (Zaehlerstaende, auch bei Wechsel des Versatzes)
#   K3  UE: Epoche setzt (0, 62, 0); TX = RX - 2312 + UL_OFFSET_SMP + TA fuer TA 0...255
#   K4  TA-Wechsel und Epochenkorrektur wirken auf den Sendezaehler nur im sendefreien
#       Symbol; kein Sendesymbol != 68 Abtastwerte (Assertion der Testbench und des Modells);
#       Epochensprung +3/-3 waehrend eines laufenden UL-Slots; die Assertion selbst schlaegt
#       an, wenn die Sperre abgeschaltet wird
#   K5  ohne neue Epoche laeuft die Sendezeitbasis frei weiter (> 1 Frame ohne Aenderung)
#   K6  PTT (Ebene A, ul_symbol_alloc.txt): deckt jedes DATA-Symbol mit Vor-/Nachlauf, keine
#       Luecke bei UL-Slot 1 + ULCTRL 0; mit COMPAT.ptt_gap Luecke wie Referenz
#   K7  Strobe-Vertrag (PLAN §1 Regel 5): Ausgaben bei 128 fest und 390/391 identisch;
#       Budget (Regel 6): Hintergrundumrechnung und Latenz smp_stb -> tb_stb
#   K8  Drei Werkzeugstufen (iverilog, verilator, xvlog) fuer RTL und Testbench
#   K9  Negativproben liefern Exit-Code != 0
#   KI  4-wertige Gegenprobe mit iverilog (kurze Szenarien), Ausgabe gleich Verilator
#   M   Mutationstest (mut_ap16.py): jede Mutation des RTL wird erkannt
#   Z   Zusatz (nicht im PLAN verlangt): Strobe-Ausfall/Neustart, gekreuzte Rollen,
#       Random-Access-PTT gegen ul_rach
# Sollwerte: Ebene A = aus den C-Vektoren abgeleitete PTT-Folge (Strom pa), Ebene B =
# ap16_model.py (Stroeme a...d). Bewertet werden nur Exit-Codes, Berichtsdateien und
# Dateivergleiche (cmp), keine Textsuche in Ausgaben.
# Simulator: Verilator (2-wertig, alle Laeufe) und iverilog (4-wertig, KI) - die langen
# Laeufe brauchen mit iverilog rund 50 000 Takte/s und waeren zusammen ueber eine Stunde.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
rtl=$fpga/rtl
com=$fpga/tb/common
LINT=$fpga/tools/lint.sh
SIM=$here/sim.sh
COR=$here/corrupt.py
B=$here/build

case "$B" in
    */tb/ap16/build) ;;
    *) echo "run_ap16.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" || exit 99
: >"$B/checks.txt"

KS="K0 K1 K2 K3 K4 K5 K6 K7 K8 K9 KI M Z"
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
meta() {     # <szenario> <schluessel>
    sed -n "s/^$2=//p" "$B/$1.meta"
}
cfgv() {     # <schluessel> aus cfg.txt des Vektorsatzes ul_mix
    awk -v k="$1" '$1 == k {print $2}' "$ref/vectors/ul_mix/cfg.txt"
}
is() {       # <K> <name> <ist> <soll> [text]
    local ok=0
    [ "${3:-x}" = "$4" ] && ok=1
    record "$1" "$2" $ok "${5:-wert}=${3:-?}(soll:$4)"
}
ge() {       # <K> <name> <ist> <mindestens> [text]
    local ok=0
    [ "${3:-0}" -ge "$4" ] 2>/dev/null && ok=1
    record "$1" "$2" $ok "${5:-wert}=${3:-?}(soll:>=$4)"
}
le() {
    local ok=0
    [ "${3:-999999}" -le "$4" ] 2>/dev/null && ok=1
    record "$1" "$2" $ok "${5:-wert}=${3:-?}(soll:<=$4)"
}

# ---------------------------------------------------------------- K0 Pruefsummen
rc_is K0 sha256 0 sh -c "cd '$ref/vectors' && sha256sum -c --quiet SHA256SUMS"

# ---------------------------------------------------------------- K8 Lint
SRC="$here/tb_ap16.v $here/ap16_cmp.v $rtl/hnap_timebase.v $rtl/hnap_ptt.v $rtl/hnap_symtab.v $com/hnap_tb_strobe.v"
rc_is K8 lint_rtl_timebase 0 "$LINT" "$rtl/hnap_timebase.v"
rc_is K8 lint_rtl_ptt 0 "$LINT" "$rtl/hnap_ptt.v"
rc_is K8 lint_tb_ap16 0 "$LINT" --tb -t tb_ap16 $SRC

# ---------------------------------------------------------------- Kompilate, Sollwerte
VFLAGS="--binary --timing -Wall -Wno-BLKSEQ -Wno-STMTDLY -Wno-INFINITELOOP -Wno-UNUSEDPARAM -Wno-PINCONNECTEMPTY -Wno-DECLFILENAME --top-module tb_ap16 -O2"
rc_is K1 verilator_build 0 verilator $VFLAGS --Mdir "$B/vobj" -o tb_ap16_v $SRC
rc_is KI iverilog_build 0 iverilog -g2001 -Wall -o "$B/tb.vvp" $SRC
rc_is K1 modell 0 python3 "$here/ap16_model.py" "$fpga" "$B"

# Rasterwerte unabhaengig vom Modell aus cfg.txt
SYM=$(( $(cfgv nfft) + $(cfgv cp_len) ))
FR=$(( SYM * $(cfgv SUBFRAME_LEN) * $(cfgv FRAME_LEN) ))
SHIFT=$(( SYM * $(cfgv DL_UL_SHIFT) ))
is K1 raster "$SYM/$(cfgv SUBFRAME_LEN)/$(cfgv FRAME_LEN)/$FR/$SHIFT" "68/64/8/34816/2312" "smp/sym/sf/frame/shift"

# scn <K> <szenario>: beide Strobe-Raster, alle fuenf Vergleiche, Zaehler der Testbench
scn() {
    local k=$1 s=$2 m n npa r_n r_on r_gap r_ep r_lat r_rest r_err r_txj r_txb r_rxj r_lost st
    n=$(meta $s NSAMP); npa=$(meta $s NPA); [ "${npa:-0}" -eq 0 ] && npa=1
    echo "PASS $n $n 0 -1" >"$B/$s.want"
    echo "PASS $npa $npa 0 -1" >"$B/$s.pa.want"
    for m in 0 1; do
        kk=$k; [ $m -eq 1 ] && kk=K7
        rc_is $kk ${s}_strobe${m}_sim 0 "$SIM" v $s $m $s.m$m
        for st in sa sb sc sd; do
            same $kk ${s}_strobe${m}_${st}_0_abweichungen_${n}_worte "$B/$s.m$m.$st.rpt" "$B/$s.want"
        done
        same $kk ${s}_strobe${m}_pa_0_abweichungen_${npa}_worte "$B/$s.m$m.pa.rpt" "$B/$s.pa.want"
        read -r r_n r_on r_gap r_ep r_lat r_rest r_err r_txj r_txb r_rxj r_lost <"$B/$s.m$m.tb.rpt"
        is $kk ${s}_strobe${m}_zaehler "${r_n:-?}/${r_on:-?}/${r_rest:-?}/${r_err:-?}/${r_txj:-?}/${r_txb:-?}/${r_rxj:-?}/${r_lost:-?}" \
            "$n/$(meta $s ONSYM)/$(meta $s NRESTART)/$(meta $s NERR)/$(meta $s NTXJUMP)/$(meta $s NTXBIG)/$(meta $s NRXJUMP)/$(meta $s NRESTART)" \
            "abtastwerte/sendesymbole/neustarts/epoch_err/tx_jump/tx_jump_big/rx_jump/tb_lost"
        # Budget: eine Registeraenderung liegt spaetestens 19 Takte nach tb_stb an, die
        # Umrechnung braucht hoechstens (Umlauf + 11) Takte, dazu 1 Takt Vorregister, und
        # tb_stb folgt smp_stb nach 4:  19 + Umlauf + 11 + 1 + 4 <= 128  ->  Umlauf <= 93
        le K7 ${s}_strobe${m}_umlauf "${r_gap:-}" 93 "max_takte_zwischen_zwei_umrechnungen"
        le K7 ${s}_strobe${m}_epoche "${r_ep:-}" 93 "max_takte_epochenbefehl_bis_sollversatz"
        is K7 ${s}_strobe${m}_latenz "${r_lat:-}" 4 "takte_smp_stb_bis_tb_stb"
    done
    same K7 ${s}_ausgabe_strobe0_gleich_strobe1 "$B/$s.m0.out" "$B/$s.m1.out"
}

# ---------------------------------------------------------------- K1 Zaehler ueber 3 Frames
is K1 bs3f_laenge "$(meta bs3f NSAMP)" "$((3 * FR + 2 * SYM))" "abtastwerte(3_frames+2_symbole)"
scn K1 bs3f

# ---------------------------------------------------------------- K2 BS-Empfangszaehler
scn K2 bs3f9
scn K2 bsoff
is K2 bsoff_rx_spruenge "$(meta bsoff NRXJUMP)" 22 "wechsel_von_RX_OFFSET_SMP"

# ---------------------------------------------------------------- K3 UE: Epoche, TA
scn K3 ueta
is K3 ueta_ta_werte "$(meta ueta NTA)" 256 "verschiedene_TA_mit_erfuellter_beziehung"
is K3 ueta_beziehung "$(meta ueta RELOK)" 264 "geprueft:256_TA+8_UL_OFFSET/TA-paare"
is K3 ueta_epochen "$(meta ueta EPN)/$(meta ueta NERR)" "10/2" "uebernommene_epochen/abgelehnte"
ge K3 ueta_epoche_0_62_0 "$(meta ueta EPHIT)" 1 "epochen_deren_abtastwert_(0,62,0)_durchlaufen_wurde"
ge K3 ueta_epoche_abtastwerte "$(meta ueta EPOK)" 90000 "abtastwerte_mit_rx=62_symbole+abstand_zur_epoche"

# ---------------------------------------------------------------- K4/K5 Uebernahme, Freilauf
for s in uemix uemixc; do
    scn K4 $s
    ge K4 ${s}_befehle_im_sendesymbol "$(meta $s INTX)" 6 "epoche/TA/offset_waehrend_eines_sendesymbols"
    ge K4 ${s}_sendesymbole "$(meta $s ONSYM)" 2000 "gepruefte_sendesymbole_zu_68"
    is K4 ${s}_spruenge "$(meta $s NTXJUMP)/$(meta $s NTXBIG)" "8/1" "tx_jump/davon_gross(anlauf)"
    # 2. und 3. Sprung der Sendezeitbasis: die Epochenkorrekturen +3 und -3 Abtastwerte (Epoche
    # spaeter = Zaehler zurueck), jede fuer sich im naechsten sendefreien Symbol uebernommen
    is K4 ${s}_epochenspruenge "$(meta $s JUMPS | tr ',' '\n' | sed -n '2,3p' | cut -d: -f2 | tr '\n' '/')" "-3/+3/" "uebernommene_korrekturen"
    ge K5 ${s}_freilauf "$(meta $s MAXFREE)" $((FR + 1)) "abtastwerte_ohne_aenderung_von_epoche/versatz"
done
ge K5 ueta_freilauf "$(meta ueta MAXFREE)" $((FR + 1)) "abtastwerte_ohne_aenderung_von_epoche/versatz"
# Wirksamkeit der Assertion: Sperre abgeschaltet -> Sprung im Sendesymbol bzw. Symbol != 68
echo 2 >"$B/as2.want"; echo 1 >"$B/as1.want"
rc_is K4 assertion_sprung_im_sendesymbol nz "$SIM" v uemix 0 neg.fi +force_idle=1 "+assert_rpt=$B/neg.fi.as"
same K4 assertion_sprung_im_sendesymbol_marke "$B/neg.fi.as" "$B/as2.want"
rc_is K4 assertion_symbol_ungleich_68 nz "$SIM" v uemix 0 neg.fi1 +force_idle=1 +skip_jump_chk=1 "+assert_rpt=$B/neg.fi1.as"
same K4 assertion_symbol_ungleich_68_marke "$B/neg.fi1.as" "$B/as1.want"

# ---------------------------------------------------------------- K6 PTT gegen den Vektor
n_alloc=$(grep -vc '^#' "$ref/vectors/ul_mix/ul_symbol_alloc.txt")
n_data=$(awk '!/^#/ && $3 == 1' "$ref/vectors/ul_mix/ul_symbol_alloc.txt" | wc -l)
for s in pttd pttd0 pttdx pttc pttc0 pttcx; do
    scn K6 $s
    is K6 ${s}_fenster "$(meta $s NPA)" "$((n_alloc * SYM))" "abtastwerte_ebene_A(${n_alloc}_symbole)"
    is K6 ${s}_modell_gleich_vektor "$(meta $s MODEL_VS_A)" 0 "abweichungen_modell_gegen_ebene_A"
    is K6 ${s}_data_symbole "$(meta $s NDATA)" "$n_data" "DATA-symbole_in_ul_symbol_alloc"
done
for s in pttd pttd0 pttdx; do
    is K6 ${s}_gedeckt "$(meta $s NCOV)/$(meta $s UNCOV)" "$n_data/-" "mit_vor/nachlauf_gedeckte_DATA-symbole/ungedeckt(sf/sym)"
done
for s in pttc pttc0 pttcx; do
    is K6 ${s}_luecke_wie_referenz "$(meta $s NCOV)/$(meta $s UNCOV)" "$((n_data - 2))/1/30,9/30" "gedeckt/ungedeckt(sf/sym)"
done
is K6 pttc_gleich_referenzfolge "$(meta pttc REF_EQ)" 1 "lead=68,tail=0:ein_ab_PTT_UP,aus_ab_PTT_DOWN"

# ---------------------------------------------------------------- Z Zusatz
for s in rachd rachc lost lostue x01 x10 ivue; do scn Z $s; done
is Z rach_gedeckt "$(meta rachd NCOV)/$(meta rachd NDATA)/$(meta rachc NCOV)" "8/8/8" "RA-symbole_gedeckt(2_frames)"
is Z rachc_gleich_referenzfolge "$(meta rachc REF_EQ)" 1 "ein_ab_symbol_49,aus_ab_symbol_54"
is Z lost_neustarts "$(meta lost NRESTART)/$(meta lostue NRESTART)" "2/1" "tb_restart"

# ---------------------------------------------------------------- KI iverilog (4-wertig)
for s in lost ivue; do
    rc_is KI ${s}_iverilog_sim 0 "$SIM" i $s 0 iv.$s
    for st in sa sb sc sd; do same KI ${s}_iverilog_${st} "$B/iv.$s.$st.rpt" "$B/$s.want"; done
    same KI ${s}_iverilog_gleich_verilator "$B/iv.$s.out" "$B/$s.m0.out"
done

# ---------------------------------------------------------------- K9 Negativproben
neg() {      # <name> <szenario> <strom a|b|c|d|pa> <wort> <bit>
    local name=$1 s=$2 st=$3 w=$4 bit=$5 n var rp
    rc_is K9 ${name}_corrupt 0 python3 "$COR" flip "$B/$s.$st.hex" "$B/$name.hex" $w $bit
    case $st in a) var=A; rp=sa ;; b) var=B_; rp=sb ;; c) var=C; rp=sc ;; d) var=D; rp=sd ;; *) var=PA; rp=pa ;; esac
    rc_is K9 ${name}_sollbit_gekippt nz env $var="$B/$name.hex" "$SIM" v $s 0 $name
    n=$(grep -c '' "$B/$name.hex")
    echo "FAIL $n $n 1 $w" >"$B/$name.want"
    same K9 ${name}_genau_ein_fehler_bei_$w "$B/$name.$rp.rpt" "$B/$name.want"
}
neg n01 x01 a 4711 0
neg n02 x01 a 100 40
neg n03 x01 b 8999 16
neg n04 bsoff c 5000 5
neg n05 x10 c 7000 15
neg n06 x10 d 20 1
neg n07 pttd pa 1000 17
neg n08 pttc pa 69631 0
rc_is K9 n09_corrupt 0 python3 "$COR" drop "$B/x01.a.hex" "$B/n09.hex"
rc_is K9 n09_sollwerte_gekuerzt nz env A="$B/n09.hex" "$SIM" v x01 0 n09
rc_is K9 n10_corrupt 0 python3 "$COR" dup "$B/x01.c.hex" "$B/n10.hex"
rc_is K9 n10_sollwerte_verlaengert nz env C="$B/n10.hex" "$SIM" v x01 0 n10
# Standardmodus gegen die Sollfolge des Kompatibilitaetsmodus: genau die Abtastwerte der Luecke
rc_is K9 n11_standard_gegen_ptt_gap_soll nz env PA="$B/pttc.pa.hex" "$SIM" v pttd 0 n11
n_diff=$(paste -d' ' "$B/pttd.pa.hex" "$B/pttc.pa.hex" | awk '$1 != $2' | wc -l)
read -r g_res g_exp g_cmp g_err g_first <"$B/n11.pa.rpt"
ok=0; [ "${g_res:-x}" = FAIL ] && [ "${g_err:-x}" = "$n_diff" ] && [ "$n_diff" -gt 0 ] && ok=1
record K9 n11_abweichungen_gleich_luecke $ok "abweichungen=${g_err:-?},unterschied_der_sollfolgen=$n_diff(abtastwerte)"
# falsches Raster / falsche Rolle: Solldateien eines anderen Szenarios
rc_is K9 n12_bs3f_gegen_bs3f9 nz env A="$B/bs3f9.a.hex" "$SIM" v bs3f 0 n12
rc_is K9 n13_pflichtargument_fehlt nz sh -c "cd '$rtl/rom' && '$B/vobj/tb_ap16_v' +prog=$B/x01.prog.hex"

# ---------------------------------------------------------------- M Mutationstest
rc_is M mutationstest 0 python3 "$here/mut_ap16.py" "$fpga" "$B" "$B/mut.txt"
m_tot=$(grep -vc '^#\|^orig' "$B/mut.txt" 2>/dev/null)
m_kill=$(grep -v '^#\|^orig' "$B/mut.txt" 2>/dev/null | awk '$2 == 1' | wc -l)
ok=0; [ "${m_tot:-0}" -gt 0 ] && [ "$m_tot" = "$m_kill" ] && ok=1
record M mutationen_erkannt $ok "erkannt=$m_kill/$m_tot"
orig_ok=$(awk '$1 == "orig" {print $2}' "$B/mut.txt" 2>/dev/null)
is M original_besteht_alle_laeufe "${orig_ok:-}" 1 "orig"
rm -rf "$B/mut"

# grosse Zwischendateien (Ausgabemitschnitte, Kompilat) entfernen; Solldateien, Berichte,
# Protokolle und .meta bleiben fuer die Nachpruefung stehen
rm -f "$B"/*.out
rm -rf "$B/vobj"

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
    echo "HNAP_TB_RESULT ap16 PASS"
    exit 0
fi
echo "HNAP_TB_RESULT ap16 FAIL kriterien_nicht_erfuellt=$total_fail"
exit 1
