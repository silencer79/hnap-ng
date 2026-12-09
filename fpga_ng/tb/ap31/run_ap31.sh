#!/usr/bin/env bash
# run_ap31.sh - Abnahme AP-31 (PLAN §3, Tabellenzeile "AP-31"). Aufruf ueber "make all".
#
# NG-Stand (HNAP-NG Stufe A, ng/fpga/einbau_plan.md §1.5): geprüft werden ng/rtl/ng_axil_regs.v und ng_usertab.v
# (mit hnap_irq, hnap_rxq, hnap_rxq_pack, hnap_txmem aus rtl/, unverändert) gegen ng/rtl/ng_regs.yaml und den Text
# von docs/ARCHITEKTUR.md §8 dieses Baums. Neu gegenüber dem HNAP-Stand: UE_ID[11:8] stufe_dl, TX_DESC0/1 je Slot
# {valid, stufe[3:0], rv[1:0], 0}, USERTAB [4:1] ul_stufe / [5] ctx_valid, NG_CFG 0x150, VERSION 0x0002_0000,
# FEATURES [5] ng / [6] trace (Parameter; Zusatzläufe "feat_*"), 15 Paketgrößen in TXMEM.
# Stand C1 (ng/fpga/c1_naht.md §2, §9; ARCH §8.2 [C1]): VERSION 0x0003_0000, FEATURES [7] sw (Zusatzläufe 0xBF, 0xA3,
# 0x40, 0x80), NG_CFG [4] sw_en / [5] harq_en / [6] ton_en (Maske 0x37F), NG_UE_ID, RX_DESCp_LO/_HI (Reset 0xF000F000),
# SW_TABp, Latches lat_sw<p>/lat_rxd<p> (lat_stb, lat_par, lat_mask[4], pending; valid-Löschung beim Latch und bei
# verworfenem COMMIT), NG_KTX/NG_KTX_ST (Schreiben und Löschen als Pulse), sechs Zähler an cnt_ng, Paketkopf 0xA7.
# Stand C2 (ng/fpga/c2_naht.md §1 Nr. 6, §6; ARCH §8.2 [C2]; Arbeitspaket C2.5, gefahren in C2.14): VERSION 0x0004_0000,
# FEATURES [8] ton_harq (Zusatzläufe 0x1BF, 0x1A3, 0x100), CNT_TON/CNT_HARQ_KOMB 0x198/0x19C an cnt_ng[7:6] (8 bit),
# UE_TON (Maske 0x3F33, Ausgang ue_ton, Eingang ue_ton_st, Puls ue_sr_done auch im selben Takt wie ein Teilschreiben),
# NG_TON (Reset 0x003C2480, Ausgang ng_ton), NG_HARQ (Eingang ng_harq_st, Puls ng_harq_clr mit WSTRB[3]), Typ 8 und
# Verlustkode 5 in YAML und ARCH, C-Header.
# Stand C3 (ng/fpga/c3_naht.md §1 Nr. 8, §9; ARCH §8.2 [C3]; Arbeitspaket C3.5, gefahren in C3.12): VERSION 0x0005_0000,
# FEATURES [10] c3 (Zusatzläufe 0x5BF, 0x5A3, 0x400, 0x59B), SYNC_CFO_ROH 0x148 (Eingang sync_cfo_roh), NG_SYNC 0x154
# (Reset 0x0001_0410, gespeichert 0x0001_3F1F, Ausgang ng_sync, Puls ng_sync_neu mit WSTRB[3]), SYNC_ST 0x158 (Eingang
# sync_st), Zähler CNT_SYNC_FREI … _S1FEHL 0x15C … 0x16C an cnt_sy[4:0], SW_TABp + sb_valid [12] (gelöscht wie valid)
# und sb_l [31:24] (Maske 0xFF7F1FFF, lat_sw<p> 28 bit), NG_UE_ID + sb_lesen [18] (Maske 0x7FFFF), Typ 11 SB und 12 RA,
# Abschnitt rxq_c im C-Header. Schlusszeile zusätzlich "NG_TB_RESULT ap31 PASS|FAIL checks=<n> failed=<m>" in
# build/ergebnis.txt.
#
# Kriterien (Exit-Code 0 nur, wenn alle erfuellt):
#   K1  jedes Register: Reset-Wert
#   K2  jedes Register: RW/RO/W1C/WO-Verhalten
#   K3  W1C mit gleichzeitigem Hardware-Set verliert kein Ereignis
#   K4  AW vor W, W vor AW, gleichzeitig
#   K5  RXQ-Paket Rundlauf im Format ARCH §8.3 inkl. Ueberlaufmarke
#   K6  TXMEM-Bytelage
#   K7  COMMIT-Latch und late_commit; COMMIT nach dem Latch-Punkt wird verworfen und
#       ueberschreibt die gelatchte Paritaet nicht
#   K8  SCHED_SNAP haelt den Zaehlerstand des SF_TICK bis zum naechsten
#   K9  SYNC_RSSI_E = E[37:6] ohne Ueberlauf bei Vollausschlag
#   K10 Registertabelle ng/rtl/ng_regs.yaml stimmt mit ARCH §8 ueberein, sw/hnap_regs.h ist daraus erzeugt
#   K11 drei Werkzeugstufen (iverilog, verilator, xvlog) je RTL-Datei
#   Z1/Z2 (zusaetzlich) USERTAB, Fensterbus
#   Z3  (NG) FEATURES liest den Parameter Bit für Bit (C1: 0xBF wie ng_core mit HNAP_DBG = 1, 0xA3 ohne, 0x40 nur
#       TRACE, 0x80 nur Steuerworte; C2: 0x1BF, 0x1A3 wie ng_core ab C2, 0x100 nur Töne/HARQ)
#   NEG Empfindlichkeit: verfaelschter Soll-Wert und RTL-Mutanten muessen scheitern
#
# Soll-Werte: ap31_model.py (aus ng/rtl/ng_regs.yaml + Referenzvektoren, ohne Kenntnis des RTL).
# Jede Einzelpruefung schreibt "<Kriterium> <PASS|FAIL> <Name> <Messwert>" nach build/checks.txt;
# build/criteria.txt fasst je Kriterium zusammen. Bewertet werden Exit-Codes und Dateivergleiche.
set -u

here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
ref=$fpga/ref
rtl=$fpga/rtl
LINT=$fpga/tools/lint.sh
B=$here/build
ngrtl=$(cd "$fpga/../ng/rtl" && pwd)              # NG: geänderte Module und Registerkarte liegen in ng/rtl
YAML=$ngrtl/ng_regs.yaml
ARCH=$fpga/docs/ARCHITEKTUR.md
NG_FILES="ng_axil_regs"                           # NG: aus ng/rtl; C3 Stufe 3: ohne ng_usertab (USERTAB entfällt)
RTL_FILES="hnap_irq hnap_rxq hnap_rxq_pack hnap_txmem"   # unverändert aus rtl/

case "$B" in
    */tb/ap31/build) ;;
    *) echo "run_ap31.sh: unerwartetes Build-Verzeichnis $B" >&2; exit 99 ;;
esac
rm -rf -- "$B"
mkdir -p "$B/log" "$B/gen" || exit 99
: >"$B/checks.txt"

KS="K1 K2 K3 K4 K5 K6 K7 K8 K9 K10 K11 Z1 Z2 Z3 NEG"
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

# ---------------------------------------------------------------- Vektoren (PLAN §1 Regel 7)
( cd "$ref/vectors" && sha256sum -c --quiet SHA256SUMS ) >"$B/log/sha256.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record K5 vektoren_sha256 $ok "rc=$rc"

# ---------------------------------------------------------------- K10 YAML <-> ARCH, C-Header
python3 "$here/check_yaml_arch.py" "$YAML" "$ARCH" "$B/yaml_arch.txt" >"$B/log/yaml_arch.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record K10 yaml_gegen_arch $ok "rc=$rc,$(tail -n 1 "$B/log/yaml_arch.log" | tr ' ' ',')"

# Empfindlichkeit des Abgleichs: ein Offset, ein Feld und eine Zugriffsart verfaelscht
# C3 Stufe 3: statt stufe_dl (UE_ID) und ul_stufe (USERTAB), die entfallen sind, UE_RA.ring_l und UE_DLCTRL.sf
n_neg=0; n_det=0
for ed in 's/^    offset: 0x04C$/    offset: 0x1F0/' \
          's/{name: tb_run,    lsb: 1,  width: 1}/{name: tb_run,    lsb: 5,  width: 1}/' \
          '/^  - name: ERR_STATUS$/,/^    access:/ s/access: w1c/access: rw/' \
          's/{name: ring_l, lsb: 0,  width: 7}/{name: ring_l, lsb: 0,  width: 6}/' \
          's/{name: stufe0, lsb: 3,  width: 4}/{name: stufe0, lsb: 4,  width: 3}/' \
          's/{name: sf,     lsb: 24, width: 3}/{name: sf,     lsb: 24, width: 2}/' \
          's/{name: txlp_en,  lsb: 9, width: 1}/{name: txlp_en,  lsb: 10, width: 1}/' \
          's/^    offset: 0x150$/    offset: 0x154/' \
          's/{name: ng,      lsb: 5, width: 1}/{name: ng,      lsb: 7, width: 1}/' \
          's/{name: CNT_SW_LEER,          offset: 0x184,/{name: CNT_SW_LEER,          offset: 0x198,/' \
          's/{name: valid1, lsb: 7,  width: 1, access: rwlc}/{name: valid1, lsb: 12, width: 1, access: rwlc}/' \
          's/{name: verloren,  lsb: 4,  width: 3}/{name: verloren,  lsb: 3,  width: 3}/' \
          's/{name: associated, lsb: 16, width: 1}/{name: associated, lsb: 18, width: 1}/' \
          's/^    reset: 0x00060000 /    reset: 0x00050000 /' \
          's/{name: sw,      lsb: 7, width: 1}/{name: sw,      lsb: 8, width: 1}/' \
          's/{name: ton_harq, lsb: 8, width: 1}/{name: ton_harq, lsb: 9, width: 1}/' \
          's/{name: CNT_TON,              offset: 0x198,/{name: CNT_TON,              offset: 0x1F8,/' \
          's/{name: srton,    lsb: 8,  width: 6}/{name: srton,    lsb: 8,  width: 5}/' \
          's/{name: sr,       lsb: 0,  width: 1, access: rwhc}/{name: sr,       lsb: 0,  width: 1}/' \
          's/^    reset: 0x003C2480 /    reset: 0x003C2481 /' \
          's/{name: clr,     lsb: 31, width: 1, access: wp}/{name: clr,     lsb: 30, width: 1, access: wp}/' \
          's/TON: 8, SOND: 9, SW: 10, SB: 11, RA: 12, TRACE/TON: 9, SOND: 9, SW: 10, SB: 11, RA: 12, TRACE/' \
          's/NICHT_HOERBAR: 5}/NICHT_HOERBAR: 6}/' \
          's/{name: c3,       lsb: 10, width: 1}/{name: c3,       lsb: 9, width: 1}/' \
          's/^    offset: 0x148$/    offset: 0x14C/' \
          's/^    reset: 0x00010410 /    reset: 0x00010411 /' \
          's/{name: fenster, lsb: 8,  width: 6}/{name: fenster, lsb: 8,  width: 5}/' \
          's/{name: neu,     lsb: 31, width: 1, access: wp}/{name: neu,     lsb: 31, width: 1}/' \
          's/{name: letzte,   lsb: 24, width: 3}/{name: letzte,   lsb: 24, width: 2}/' \
          's/{name: CNT_SYNC_DET,         offset: 0x168,/{name: CNT_SYNC_DET,         offset: 0x170,/' \
          '/^  - name: SW_TAB1$/,/sb_l/ s/{name: sb_valid, lsb: 12, width: 1, access: rwlc}/{name: sb_valid, lsb: 13, width: 1, access: rwlc}/' \
          '/^  - name: SW_TAB0$/,/sb_l/ s/{name: sb_l,   lsb: 24, width: 8}/{name: sb_l,   lsb: 25, width: 7}/' \
          's/{name: sb_lesen,   lsb: 18, width: 1}/{name: sb_lesen,   lsb: 19, width: 1}/' \
          's/SB: 11, RA: 12, TRACE/SB: 13, RA: 12, TRACE/' \
          's/SB: 11, RA: 12}/SB: 11, RA: 13}/' \
          's/^  ra_bytes: 5 /  ra_bytes: 6 /'; do
    n_neg=$((n_neg + 1))
    sed "$ed" "$YAML" >"$B/neg_$n_neg.yaml"
    if ! cmp -s "$YAML" "$B/neg_$n_neg.yaml"; then
        python3 "$here/check_yaml_arch.py" "$B/neg_$n_neg.yaml" "$ARCH" >"$B/log/yaml_neg_$n_neg.log" 2>&1
        [ $? -ne 0 ] && n_det=$((n_det + 1))
    fi
done
ok=0; [ $n_det -eq $n_neg ] && ok=1
record NEG yaml_abgleich_erkennt_fehler $ok "erkannt=$n_det/$n_neg"

python3 "$fpga/sw/tools/gen_regs_h.py" "$YAML" "$B/hnap_regs_a.h" >"$B/log/gen_h.log" 2>&1
rc1=$?
python3 "$fpga/sw/tools/gen_regs_h.py" "$YAML" "$B/hnap_regs_b.h" >>"$B/log/gen_h.log" 2>&1
rc2=$?
ok=0
[ $rc1 -eq 0 ] && [ $rc2 -eq 0 ] && cmp -s "$B/hnap_regs_a.h" "$B/hnap_regs_b.h" \
    && cmp -s "$B/hnap_regs_a.h" "$fpga/sw/hnap_regs.h" && ok=1
record K10 header_aus_yaml_aktuell $ok "rc=$rc1/$rc2,zeilen=$(wc -l <"$fpga/sw/hnap_regs.h")"

# C2: Tafeln des Arbeitspakets C2.5 gleich ihren Generatoren (symtab_ng3 samt C-Tafel; schlitz_ton.hex gegen
# ng/sim/ton_fest.py, die Naht §2.1/§2.4/§11 und die Leseregeln von ng_ofdm_tx und ng_ton_det)
PYTHONDONTWRITEBYTECODE=1 python3 "$fpga/tools/gen_symtab_ng3.py" --pruefe "$ngrtl/rom/symtab_ng3.hex" \
    --h "$fpga/sw/gen/symtab_ng3.h" >"$B/log/symtab_ng3.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record K10 symtab_ng3_aus_generator $ok "rc=$rc"
PYTHONDONTWRITEBYTECODE=1 python3 "$ngrtl/gen/ton_rom.py" --pruefe "$ngrtl/rom" >"$B/log/ton_rom.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record K10 schlitz_ton_aus_generator $ok "rc=$rc,$(tail -n 1 "$B/log/ton_rom.log" | tr ' ' '_')"

# ---------------------------------------------------------------- K11 Lint
for m in $NG_FILES; do
    "$LINT" -y "$ngrtl" -y "$rtl" -t "$m" "$ngrtl/$m.v" >"$B/log/lint_$m.log" 2>&1
    rc=$?
    ok=0; [ $rc -eq 0 ] && ok=1
    record K11 "lint_$m" $ok "fehlgeschlagene_stufen=$rc"
done
for m in $RTL_FILES; do
    "$LINT" -y "$rtl" -t "$m" "$rtl/$m.v" >"$B/log/lint_$m.log" 2>&1
    rc=$?
    ok=0; [ $rc -eq 0 ] && ok=1
    record K11 "lint_$m" $ok "fehlgeschlagene_stufen=$rc"
done
"$LINT" --tb -t axil_bfm "$fpga/tb/common/axil_bfm.v" >"$B/log/lint_axil_bfm.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record K11 lint_tb_axil_bfm $ok "fehlgeschlagene_stufen=$rc"
"$LINT" --tb -y "$ngrtl" -y "$rtl" -y "$fpga/tb/common" -t tb_ap31 "$here/tb_ap31.v" >"$B/log/lint_tb_ap31.log" 2>&1
rc=$?
ok=0; [ $rc -eq 0 ] && ok=1
record K11 lint_tb_ap31 $ok "fehlgeschlagene_stufen=$rc"

# ---------------------------------------------------------------- Modell: Programm und Soll-Werte
python3 "$here/ap31_model.py" "$YAML" "$ref/vectors" "$B/gen" >"$B/log/model.log" 2>&1
rc1=$?
python3 "$here/ap31_model.py" "$YAML" "$ref/vectors" "$B/gen2" >>"$B/log/model.log" 2>&1
rc2=$?
ok=0
[ $rc1 -eq 0 ] && [ $rc2 -eq 0 ] && cmp -s "$B/gen/prog.hex" "$B/gen2/prog.hex" \
    && cmp -s "$B/gen/exp.hex" "$B/gen2/exp.hex" && cmp -s "$B/gen/pkt.hex" "$B/gen2/pkt.hex" && ok=1
n_exp=$(wc -l <"$B/gen/exp.hex" 2>/dev/null || echo 0)
record K1 modell_erzeugt_deterministisch $ok "rc=$rc1/$rc2,sollworte=$n_exp"
rm -rf "$B/gen2"
if [ $ok -ne 1 ]; then
    cat "$B/log/model.log"
fi

# C-Header gegen die Vektoren: RXQ-Strom des Modells mit den Makros zerlegen
gcc -std=c99 -Wall -Wextra -Werror -pedantic -I "$fpga/sw" -o "$B/hdr_test" "$here/hdr_test.c" >"$B/log/hdr_cc.log" 2>&1
rc1=$?
rc2=99
if [ $rc1 -eq 0 ]; then
    "$B/hdr_test" "$B/gen/rxq_dump.txt" 76 "$B/hdr_out.txt" >"$B/log/hdr_run.log" 2>&1
    rc2=$?
fi
sed 's/^#.* len=/# len=/' "$ref/vectors/dl_mix/r4_dec_bytes.txt" >"$B/r4_norm.txt"
ok=0; [ $rc1 -eq 0 ] && [ $rc2 -eq 0 ] && cmp -s "$B/r4_norm.txt" "$B/hdr_out.txt" && ok=1
record K10 header_zerlegt_rxq_wie_vektor $ok "gcc=$rc1,lauf=$rc2,cmp:hdr_out=r4_dec_bytes(76_pakete)"

# ---------------------------------------------------------------- Simulation
SRC="$here/tb_ap31.v $fpga/tb/common/axil_bfm.v $fpga/tb/common/hnap_tb_cmp.v"
compile() {  # <ausgabe.vvp> <rtl-verzeichnis> <log> [FEATURES-Parameter des DUT]
    local files=""
    for m in $NG_FILES $RTL_FILES; do files="$files $2/$m.v"; done
    iverilog -g2001 -Wall -P "tb_ap31.FEAT=${4:-0}" -o "$1" -s tb_ap31 $SRC $files >"$3" 2>&1
}
run() {  # <vvp> <verzeichnis> <exp.hex>
    mkdir -p "$2"
    vvp -n "$1" "+prog=$B/gen/prog.hex" "+pkt=$B/gen/pkt.hex" "+info=$2/info.txt" "+act=$2/act.hex" \
        "+log_exp=$3" "+log_rpt=$2/rpt.txt" >"$2/sim.log" 2>&1
}

# NG: ein Verzeichnis mit den sechs Quelldateien des Prüflings (Kopien; die Mutanten ändern Kopien davon)
mkdir -p "$B/rtl"
for m in $NG_FILES; do cp "$ngrtl/$m.v" "$B/rtl/"; done
for m in $RTL_FILES; do cp "$rtl/$m.v" "$B/rtl/"; done
compile "$B/tb.vvp" "$B/rtl" "$B/log/iverilog.log"
rc_c=$?
rc_s=99
[ $rc_c -eq 0 ] && { run "$B/tb.vvp" "$B/main" "$B/gen/exp.hex"; rc_s=$?; }
python3 "$here/cmp_sections.py" "$B/gen/sections.txt" "$B/gen/exp.hex" "$B/main/act.hex" "$B/main/sections_result.txt" \
    >"$B/log/cmp_sections.log" 2>&1
rc_x=$?
rpt=$(cat "$B/main/rpt.txt" 2>/dev/null | tr ' ' ',')
simok=0; [ $rc_c -eq 0 ] && [ $rc_s -eq 0 ] && [ $rc_x -eq 0 ] && simok=1

# je Kriterium: Summe der Soll-Worte und Abweichungen aus sections_result.txt
for k in K1 K2 K3 K4 K5 K6 K7 K8 K9 Z1 Z2; do
    if [ -f "$B/main/sections_result.txt" ]; then
        read -r n_soll n_abw < <(awk -v k="$k" '$1==k {s+=$3; e+=$5} END {print s+0, e+0}' "$B/main/sections_result.txt")
    else
        n_soll=0; n_abw=-1
    fi
    ok=0; [ $simok -eq 1 ] && [ "$n_soll" -gt 0 ] && [ "$n_abw" -eq 0 ] && ok=1
    record "$k" simulation $ok "sollworte=$n_soll,abweichungen=$n_abw,vvp_rc=$rc_s,bericht=$rpt"
done

# Abdeckung der Gleichzeitigkeit (aus der Testbench, build/main/info.txt)
getinfo() { sed -n "s/^$1=//p" "$B/main/info.txt" 2>/dev/null; }
si=$(getinfo n_same_irq); se=$(getinfo n_same_err); sc=$(getinfo n_same_commit)
ok=0; [ "${si:-0}" -gt 0 ] && [ "${se:-0}" -gt 0 ] && ok=1
record K3 abdeckung_gleicher_takt $ok "irq=${si:-0},err=${se:-0}"
ok=0; [ "${sc:-0}" -gt 0 ] && ok=1
record K7 abdeckung_commit_im_latch_takt $ok "takte=${sc:-0}"
st=$(getinfo n_rxq_stall); ab=$(getinfo n_rxq_abort_last)
ok=0; [ "${st:-0}" -gt 0 ] && [ "${ab:-0}" -gt 0 ] && ok=1
record K5 abdeckung_marke_wr_ready_pause $ok "pausentakte=${st:-0},abbruch_am_letzten_wort=${ab:-0}"

# ---------------------------------------------------------------- Z3 (NG) FEATURES = Parameter, Bit 5 ng, Bit 6 trace
# Kurzprogramm (Reset-Abschnitt und Schreibversuche auf ID/VERSION/FEATURES) mit dem Parameter FEATURES des DUT auf
# 0xBF (ng_core ab C1, HNAP_DBG = 1), 0xA3 (HNAP_DBG = 0), 0x40 (nur TRACE) und 0x80 (nur Steuerworte), C2: 0x1BF,
# 0x1A3 (ng_core ab C2) und 0x100 (nur Töne/HARQ), C3: 0x5BF, 0x5A3 (Stufen 1 und 2), 0x400 (nur c3) und 0x59B
# (Stufe 3 mit HNAP_DBG); Soll: ap31_model.py --features.
for fv in 191 163 64 128 447 419 256 1471 1443 1024 1435 1411 1947 1923; do    # C3.19: + 0x583 (Stufe 3 ohne HNAP_DBG); C4: + 0x79B, 0x783
    d=$B/feat_$fv
    mkdir -p "$d"
    python3 "$here/ap31_model.py" "$YAML" "$ref/vectors" "$d/gen" --features "$fv" >"$d/model.log" 2>&1
    rc_m=$?
    rc_c=99; rc_s=99; rc_x=99
    if [ $rc_m -eq 0 ]; then
        compile "$d/tb.vvp" "$B/rtl" "$d/iverilog.log" "$fv"
        rc_c=$?
    fi
    if [ $rc_c -eq 0 ]; then
        vvp -n "$d/tb.vvp" "+prog=$d/gen/prog.hex" "+pkt=$d/gen/pkt.hex" "+info=$d/info.txt" "+act=$d/act.hex" \
            "+log_exp=$d/gen/exp.hex" "+log_rpt=$d/rpt.txt" "+kurz=1" >"$d/sim.log" 2>&1
        rc_s=$?
        python3 "$here/cmp_sections.py" "$d/gen/sections.txt" "$d/gen/exp.hex" "$d/act.hex" "$d/sections_result.txt" \
            >/dev/null 2>&1
        rc_x=$?
    fi
    feat_ist=$(sed -n '3p' "$d/act.hex" 2>/dev/null)
    ok=0; [ $rc_m -eq 0 ] && [ $rc_c -eq 0 ] && [ $rc_s -eq 0 ] && [ $rc_x -eq 0 ] \
        && [ "$feat_ist" = "$(printf '%08x' "$fv")" ] && ok=1
    record Z3 "features_parameter_$fv" $ok "modell=$rc_m,iverilog=$rc_c,vvp=$rc_s,cmp=$rc_x,FEATURES_gelesen=${feat_ist:-?},bericht=$(cat "$d/rpt.txt" 2>/dev/null | tr ' ' ',')"
    rm -f "$d/tb.vvp"
done
rc_c=0; [ -f "$B/tb.vvp" ] || rc_c=1

# ---------------------------------------------------------------- NEG verfaelschter Soll-Wert
if [ $rc_c -eq 0 ]; then
    python3 - "$B/gen/exp.hex" "$B/exp_bad.hex" <<'PYEOF'
import sys
lines = open(sys.argv[1]).read().split()
lines[19999] = '%08x' % ((int(lines[19999], 16) + 1) & 0xFFFFFFFF)     # ein Soll-Wort um 1 veraendert
open(sys.argv[2], 'w').write('\n'.join(lines) + '\n')
PYEOF
    run "$B/tb.vvp" "$B/neg_exp" "$B/exp_bad.hex"
    rc=$?
    # genau ein Wort weicht ab: Bericht "FAIL <n> <n> 1 19999"
    want="FAIL $n_exp $n_exp 1 19999"
    ok=0; [ $rc -ne 0 ] && [ "$(cat "$B/neg_exp/rpt.txt" 2>/dev/null)" = "$want" ] && ok=1
    record NEG sollwert_verfaelscht $ok "vvp_rc=$rc(soll:!=0),bericht=$(cat "$B/neg_exp/rpt.txt" 2>/dev/null | tr ' ' ',')"
else
    record NEG sollwert_verfaelscht 0 "nicht_kompiliert"
fi

# ---------------------------------------------------------------- NEG RTL-Mutanten
# mutant <name> <kriterium> <datei> <sed-ausdruck>: Kopie des RTL mit einem eingebauten Fehler;
# die Simulation muss scheitern und Abweichungen im genannten Kriterium zeigen.
# C1: die Mutanten laufen zu viert nebeneinander (43 Läufe zu je rund 14 s; CLAUDE.md: höchstens 4 gleichzeitige
# Prozesse, ein Vordergrundbefehl höchstens 600 s). Jeder Lauf schreibt "<ok> <messwert>" nach mut_<name>/ergebnis.txt;
# gewertet wird nach jeder Gruppe in der Reihenfolge des Aufrufs.
MUT_JOBS=4
mut_namen=()
mutant_lauf() {
    local name=$1 k=$2 file=$3 ed=$4 d=$B/mut_$1 rc n ok
    mkdir -p "$d/rtl"
    cp "$B/rtl"/*.v "$d/rtl/"
    sed -i "$ed" "$d/rtl/$file"
    if cmp -s "$B/rtl/$file" "$d/rtl/$file"; then
        echo "0 mutation_nicht_angewandt" >"$d/ergebnis.txt"
        return
    fi
    compile "$d/tb.vvp" "$d/rtl" "$d/iverilog.log" || { echo "0 nicht_kompiliert" >"$d/ergebnis.txt"; return; }
    run "$d/tb.vvp" "$d" "$B/gen/exp.hex"
    rc=$?
    python3 "$here/cmp_sections.py" "$B/gen/sections.txt" "$B/gen/exp.hex" "$d/act.hex" "$d/sections_result.txt" >/dev/null 2>&1
    n=$(awk -v k="$k" '$1==k {e+=$5} END {print e+0}' "$d/sections_result.txt" 2>/dev/null)
    ok=0; [ $rc -ne 0 ] && [ "${n:-0}" -gt 0 ] && ok=1
    echo "$ok vvp_rc=$rc(soll:!=0),abweichungen_in_$k=${n:-0}" >"$d/ergebnis.txt"
    rm -f "$d/tb.vvp" "$d/act.hex"
    rm -rf "$d/rtl"
}
mut_sammeln() {
    local nm ok wert
    wait
    for nm in ${mut_namen[@]+"${mut_namen[@]}"}; do
        if read -r ok wert <"$B/mut_$nm/ergebnis.txt" 2>/dev/null; then
            record NEG "mutant_$nm" "$ok" "$wert"
        else
            record NEG "mutant_$nm" 0 "kein_ergebnis"
        fi
    done
    mut_namen=()
}
mutant() {
    mutant_lauf "$@" &
    mut_namen+=("$1")
    if [ ${#mut_namen[@]} -ge $MUT_JOBS ]; then mut_sammeln; fi
}
mutant reset_sched        K1 ng_axil_regs.v "s/R_SCHED = 32'h0088_0228/R_SCHED = 32'h0088_0227/"
mutant role_ohne_sperre   K2 ng_axil_regs.v "s/A_ROLE:        if (!r_ctrl\[1\]) r_role/A_ROLE:        r_role/"
mutant w1c_loeschen_vor   K3 hnap_irq.v       "s/status_r <= (status_r & ~w1c) | irq_src;/status_r <= (status_r | irq_src) \& ~w1c;/"
mutant aw_ohne_w          K4 ng_axil_regs.v "s/wire       wr_avail = aw_have_r && w_have_r;/wire       wr_avail = aw_have_r;/"
mutant rxq_marke          K5 hnap_rxq.v       "s/32'hA5F0_0000/32'hA5E0_0000/"
mutant rxq_feldlage       K5 hnap_rxq_pack.v  "s/h_userid, h_mcs, h_crc_ok, h_len}/h_userid, h_crc_ok, h_mcs, h_len}/"
mutant rxq_ohne_reserve   K5 hnap_rxq.v       "s/wire        room  = (free > RSV);/wire        room  = (free != 0);/"
mutant txmem_bytelage     K6 hnap_txmem.v     "s/b_sel_r  <= b_idx\[1:0\];/b_sel_r  <= ~b_idx[1:0];/"
mutant commit_immer       K7 ng_axil_regs.v "s/commit_ok  = commit_req \& open_r \& ~lat_hit;/commit_ok  = commit_req;/"
mutant commit_im_latch    K7 ng_axil_regs.v "s/commit_ok  = commit_req \& open_r \& ~lat_hit;/commit_ok  = commit_req \& open_r;/"
mutant valid_bleibt       K7 ng_axil_regs.v "s/r_tx_desc0\[8\*k + 7\]   <= 1'b0;/r_tx_desc0[8*k + 7]   <= r_tx_desc0[8*k + 7];/"
mutant snap_laeuft_mit    K8 ng_axil_regs.v "s/if (sf_tick)\$/if (sf_tick || tb_tx[8])/"
mutant rssi_ungeschoben   K9 ng_axil_regs.v "s/reg_mux = sync_e\[37:6\];/reg_mux = sync_e[31:0];/"
mutant rssi_ueberlauf     K9 ng_axil_regs.v "s/reg_mux = sync_e\[37:6\];/reg_mux = {1'b0, sync_e[36:6]};/"
# NG: je ein Fehler in jedem Feld der neuen Karte (C3 Stufe 3: ohne UE_ID und USERTAB/ng_usertab - entfallen)
mutant ng_tx_desc_maske   K2 ng_axil_regs.v "s/M_TX_DESC = 32'hFEFE_FEFE/M_TX_DESC = 32'hF0F0_F0F0/"
mutant ng_tx_desc_bit0    K2 ng_axil_regs.v "s/M_TX_DESC = 32'hFEFE_FEFE/M_TX_DESC = 32'hFFFF_FFFF/"
mutant ng_cfg_maske       K2 ng_axil_regs.v "s/M_NG_CFG = 32'h0000_037F/M_NG_CFG = 32'h0000_017F/"
mutant ng_cfg_adresse     K2 ng_axil_regs.v "s/A_NG_CFG = 10'h054;/A_NG_CFG = 10'h055;/"
mutant ng_cfg_ausgang     K2 ng_axil_regs.v "s/assign ng_cfg         = r_ng_cfg\[9:0\];/assign ng_cfg         = {r_ng_cfg[8], r_ng_cfg[9], r_ng_cfg[7:0]};/"
mutant ng_cfg_reset       K1 ng_axil_regs.v "s/r_ng_cfg <= 32'd0; /r_ng_cfg <= 32'h0000_0302; /"
mutant ng_version         K1 ng_axil_regs.v "s/parameter \[31:0\] VERSION    = 32'h0006_0000,/parameter [31:0] VERSION    = 32'h0005_0000,/"
# C1: je ein Fehler in den neuen Registern, Latches, Pulsen und Zählern
mutant c1_sw_en_maske     K2 ng_axil_regs.v "s/M_NG_CFG = 32'h0000_037F/M_NG_CFG = 32'h0000_036F/"
mutant c1_ue_id_maske     K2 ng_axil_regs.v "s/M_NG_UE_ID = 32'h01F7_FFFF/M_NG_UE_ID = 32'h01F5_FFFF/"          # C3: Anker war 0003_FFFF -> 0001_FFFF; C4: 01F7_FFFF -> 01F5_FFFF
mutant c1_ue_id_ausgang   K2 ng_axil_regs.v "s/assign ng_ue_id       = r_ng_ue_id\[24:0\];/assign ng_ue_id       = {r_ng_ue_id[24:18], r_ng_ue_id[16], r_ng_ue_id[17], r_ng_ue_id[15:0]};/"
mutant c1_sw_tab_maske    K2 ng_axil_regs.v "s/M_SW_TAB = 32'hFF7F_1FFF/M_SW_TAB = 32'hFF3F_1FFF/"              # C3: Anker war 007F_0FFF -> 003F_0FFF
mutant c1_rx_desc_reset   K1 ng_axil_regs.v "s/R_RX_DESC = 32'hF000_F000;/R_RX_DESC = 32'h0000_0000;/"
mutant c1_lat_sw_immer    K7 ng_axil_regs.v "s/lat_sw0_r     <= lat_took ? {r_sw_tab0\[31:24\], r_sw_tab0\[12\], r_sw_tab0\[22:16\], r_sw_tab0\[11:0\]} : 28'd0;/lat_sw0_r     <= {r_sw_tab0[31:24], r_sw_tab0[12], r_sw_tab0[22:16], r_sw_tab0[11:0]};/"
mutant c1_lat_rxd_leer    K7 ng_axil_regs.v "s/lat_rxd1_r    <= lat_took ? {r_rx_desc1_hi, r_rx_desc1_lo} : RXD_KEIN;/lat_rxd1_r    <= lat_took ? {r_rx_desc1_hi, r_rx_desc1_lo} : 64'd0;/"
mutant c1_lat_rxd_halb    K7 ng_axil_regs.v "s/lat_rxd0_r    <= lat_took ? {r_rx_desc0_hi, r_rx_desc0_lo} : RXD_KEIN;/lat_rxd0_r    <= lat_took ? {r_rx_desc0_lo, r_rx_desc0_hi} : RXD_KEIN;/"
mutant c1_valid_bleibt    K7 ng_axil_regs.v "s/r_sw_tab0\[7\]  <= 1'b0;/r_sw_tab0[7]  <= r_sw_tab0[7];/"
mutant c1_valid_commit    K7 ng_axil_regs.v "s/r_sw_tab1\[3\] <= 1'b0; r_sw_tab1\[7\] <= 1'b0; r_sw_tab1\[11\] <= 1'b0;/r_sw_tab1[3] <= 1'b0; r_sw_tab1[11] <= 1'b0;/"
mutant c1_ktx_ohne_strobe K2 ng_axil_regs.v "s/if (ws != 4'd0) begin/if (1'b1) begin/"
mutant c1_ktx_clr_strobe  K2 ng_axil_regs.v "s/ng_ktx_clr    <= ws\[1\] \&\& wd\[8\];/ng_ktx_clr    <= wd[8];/"
mutant c1_ktx_lesen       K2 ng_axil_regs.v "s/A_NG_KTX:         reg_mux = ktx_dtheta;/A_NG_KTX:         reg_mux = ng_ktx_wdata;/"
mutant c1_ktx_st_lesen    K2 ng_axil_regs.v "s/| {24'd0, ktx_m, ktx_n};/| {23'd0, ktx_m, ktx_n, 1'b0};/"                 # C4: Anker mit m, idx, idx_akt
mutant c1_cnt_ng_folge    K2 ng_axil_regs.v "s/if (cnt_ng\[k\])/if (cnt_ng[7 - k])/"
mutant c1_cnt_ng_adresse  K2 ng_axil_regs.v "s/else if (ridx\[9:3\] == 7'h0C)/else if (ridx[9:3] == 7'h0D)/"
# C2: je ein Fehler in den neuen Registern, Ausgängen, Pulsen und Zählern (c2_naht.md §6)
mutant c2_cnt_ng_sechs    K2 ng_axil_regs.v "s/if (cnt_ng\[k\])/if (cnt_ng[k] \&\& k < 6)/"
mutant c2_ue_ton_maske    K2 ng_axil_regs.v "s/M_UE_TON = 32'h0000_3F37/M_UE_TON = 32'h0000_3F35/"              # C4: Anker war 3F33 -> 3F31
mutant c2_ue_ton_adresse  K2 ng_axil_regs.v "s/A_UE_TON = 10'h078/A_UE_TON = 10'h077/"
mutant c2_ue_ton_ausgang  K2 ng_axil_regs.v "s/assign ue_ton         = {r_ue_ton\[2\], r_ue_ton\[13:8\], r_ue_ton\[5:4\], r_ue_ton\[1:0\]};/assign ue_ton         = {r_ue_ton[2], r_ue_ton[13:8], r_ue_ton[5:4], r_ue_ton[0], r_ue_ton[1]};/"
mutant c2_ue_ton_lesen    K2 ng_axil_regs.v "s/reg_mux = {1'b0, ue_sond_st, ue_ton_st, 16'd0} | r_ue_ton;/reg_mux = {2'd0, ue_sond_st, ue_ton_st, 15'd0} | r_ue_ton;/"
mutant c2_sr_done_ohne    K2 ng_axil_regs.v "s/r_ue_ton\[0\] <= 1'b0;/r_ue_ton[0] <= r_ue_ton[0];/"
mutant c2_sr_done_vorrang K2 ng_axil_regs.v "s/r_ue_ton      <= wm(ue_ton_hw, wd, ws) \& M_UE_TON;/r_ue_ton      <= wm(r_ue_ton, wd, ws) \& M_UE_TON;/"
mutant c2_ng_ton_reset    K1 ng_axil_regs.v "s/R_NG_TON = 32'h003C_2480;/R_NG_TON = 32'h003C_2481;/"
mutant c2_ng_ton_maske    K2 ng_axil_regs.v "s/M_NG_TON = 32'h00FF_FFFF/M_NG_TON = 32'h007F_FFFF/"
mutant c2_ng_ton_ausgang  K2 ng_axil_regs.v "s/assign ng_ton         = r_ng_ton\[23:0\];/assign ng_ton         = {r_ng_ton[15:8], r_ng_ton[23:16], r_ng_ton[7:0]};/"
mutant c2_harq_lesen      K2 ng_axil_regs.v "s/reg_mux = {8'd0, ng_harq_st};/reg_mux = {9'd0, ng_harq_st[22:0]};/"
mutant c2_harq_clr_strobe K2 ng_axil_regs.v "s/ng_harq_clr   <= ws\[3\] \&\& wd\[31\];/ng_harq_clr   <= wd[31];/"
# C3: je ein Fehler in den neuen Registern, Ausgängen, Pulsen, Zählern und im Latch (c3_naht.md §7, §9)
mutant c3_ng_sync_reset   K1 ng_axil_regs.v "s/R_NG_SYNC = 32'h0001_0410;/R_NG_SYNC = 32'h0001_0411;/"
mutant c3_ng_sync_maske   K2 ng_axil_regs.v "s/M_NG_SYNC = 32'h0001_3F1F;/M_NG_SYNC = 32'h0001_1F1F;/"
mutant c3_ng_sync_adresse K2 ng_axil_regs.v "s/A_NG_SYNC = 10'h055,/A_NG_SYNC = 10'h053,/"
mutant c3_ng_sync_ausgang K2 ng_axil_regs.v "s/assign ng_sync        = {r_ng_sync\[16\], r_ng_sync\[13:8\], r_ng_sync\[4:0\]};/assign ng_sync        = {r_ng_sync[16], r_ng_sync[12:8], r_ng_sync[13], r_ng_sync[4:0]};/"
mutant c3_ng_sync_neu_ws  K2 ng_axil_regs.v "s/ng_sync_neu <= ws\[3\] \&\& wd\[31\];/ng_sync_neu <= wd[31];/"
mutant c3_ng_sync_neu_aus K2 ng_axil_regs.v "s/ng_sync_neu <= ws\[3\] \&\& wd\[31\];/ng_sync_neu <= 1'b0;/"
mutant c3_sync_st_lesen   K2 ng_axil_regs.v "s/reg_mux = {5'd0, sync_st};/reg_mux = {4'd0, sync_st, 1'b0};/"
mutant c3_cfo_roh_lesen   K2 ng_axil_regs.v "s/A_SYNC_CFO_ROH:   reg_mux = sync_cfo_roh;/A_SYNC_CFO_ROH:   reg_mux = sync_cfo;/"
mutant c3_cnt_sy_folge    K2 ng_axil_regs.v "s/if (cnt_sy\[k\])/if (cnt_sy[4 - k])/"
mutant c3_cnt_sy_adresse  K2 ng_axil_regs.v "s/cnts_r\[ridx\[2:0\] + 3'd1\]/cnts_r[ridx[2:0] + 3'd2]/"
mutant c3_sw_tab_maske    K2 ng_axil_regs.v "s/M_SW_TAB = 32'hFF7F_1FFF/M_SW_TAB = 32'h007F_1FFF/"
mutant c3_ue_id_maske     K2 ng_axil_regs.v "s/M_NG_UE_ID = 32'h01F7_FFFF/M_NG_UE_ID = 32'h01F3_FFFF/"          # C4: Anker war 0007_FFFF -> 0003_FFFF
mutant c3_ue_id_ausgang   K2 ng_axil_regs.v "s/assign ng_ue_id       = r_ng_ue_id\[24:0\];/assign ng_ue_id       = {r_ng_ue_id[24:19], 1'b0, r_ng_ue_id[17:0]};/"
mutant c3_lat_sw_sb       K7 ng_axil_regs.v "s/lat_sw1_r     <= lat_took ? {r_sw_tab1\[31:24\], r_sw_tab1\[12\],/lat_sw1_r     <= lat_took ? {r_sw_tab1[31:24], 1'b0,/"
mutant c3_sb_valid_latch  K7 ng_axil_regs.v "/sb_valid beim Latch löschen (Parität 0)/ s/r_sw_tab0\[12\] <= 1'b0;/r_sw_tab0[12] <= r_sw_tab0[12];/"
mutant c3_sb_valid_commit K7 ng_axil_regs.v "/sb_valid bei verworfenem COMMIT (Parität 1)/ s/r_sw_tab1\[12\] <= 1'b0;/r_sw_tab1[12] <= r_sw_tab1[12];/"
mut_sammeln

# ---------------------------------------------------------------- Zusammenfassung
: >"$B/criteria.txt"
total_fail=0
n_chk=0; n_chk_fail=0                              # C3: Einzelprüfungen für die Schlusszeile NG_TB_RESULT
for k in $KS; do
    n_chk=$((n_chk + ${kcnt[$k]})); n_chk_fail=$((n_chk_fail + ${kfail[$k]}))
    if [ ${kcnt[$k]} -gt 0 ] && [ ${kfail[$k]} -eq 0 ]; then
        echo "$k PASS pruefungen=${kcnt[$k]}" | tee -a "$B/criteria.txt"
    else
        echo "$k FAIL pruefungen=${kcnt[$k]} fehlgeschlagen=${kfail[$k]}" | tee -a "$B/criteria.txt"
        total_fail=$((total_fail + 1))
    fi
done
if [ $total_fail -eq 0 ]; then res=PASS; else res=FAIL; fi
echo "NG_TB_RESULT ap31 $res checks=$n_chk failed=$n_chk_fail" | tee "$B/ergebnis.txt"
if [ $total_fail -eq 0 ]; then
    echo "HNAP_AP31_RESULT PASS"
    exit 0
fi
echo "HNAP_AP31_RESULT FAIL kriterien_fehlgeschlagen=$total_fail"
exit 1
