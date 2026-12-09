#!/usr/bin/env bash
# bau.sh <objdir> [ng-rtl-verzeichnis] [kern|top] [verilator-zusatz] - Kompilat des Prüfstands C3 (ng/tb/c3, Arbeitspaket C3.14,
# Läufe C3.16/C3.18; Kopie von ng/tb/c2/bau.sh, dort unverändert; geändert: Dateinamen c3_*, Stufe des Abbaus, Tafelprüfung)
#
#   <objdir>/v/     Verilator-Modell tb_c3 (zwei ng_core im Stand C3), Module über -y (ng/rtl vor fpga_ng/rtl)
#                   mit c3_force.vlt (C1.16: Signale des Eingriffs slot_halt bleiben im Modell, Kopf dort)
#   <objdir>/Vtb    Rahmen c3_main.cpp + Kanalmodell + hnap_ng im Musterbetrieb: fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c,
#                   pl_common.c, pl_tbs.c, tools/hnap_tools.c, ng/mac/src/ngm_dci.c (HNAP_NG_MAC = 0) und libliquid (nur die
#                   CRC) aus fpga_ng/ref/prefix
#   <objdir>/rom/   Verweise auf fpga_ng/rtl/rom/*.hex und ng/rtl/rom/*.hex (Arbeitsverzeichnis der Läufe; darin symtab_ng3.hex,
#                   sw_perm3.hex (C3.3), ab Stufe 2 symtab_ng4.hex (C3.4))
# Stufe des Abbaus (c3_naht.md §8): Umgebungsvariable C3_STUFE = 1 (Vorgabe; C3.15/C3.16) oder 2 (C3.17/C3.18) oder 3 (C3.19).
#   Stufe >= 2: Verilator mit -DC3_STUFE2 (Abgriffe von ng_slotctl u_nsc, ohne die Abgriffe von hnap_slotctl u_sc), C-Seite mit
#   -DC3_STUFE=2 (Vorgabe der Einstellung in c3_glue.c: neue Anmeldung, symtab_ng4). Stufe 3: dazu -DC3_STUFE3 (ohne die
#   Abgriffe des alten Empfangs, tb_c3.v Kopf). Die Ergebnisse stehen je Stufe getrennt (run_c3.py: build_s<stufe>).
# Voraussetzung: fpga_ng/sw/gen/symtab_ng3.h (C2.5), ab Stufe 2 fpga_ng/sw/gen/symtab_ng4.h (C3.4); ng/rtl/rom/sw_perm3.hex (C3.3).
# Nur in der Slice starten (CLAUDE.md, Rechenlast); Parallelität 4 wie ng/tb/c2.
set -e
H=$(cd "$(dirname "$0")" && pwd)
NG=$(cd "$H/../.." && pwd)
FN=$(cd "$NG/../fpga_ng" && pwd)
SW=${C3_SW:-$FN/sw}          # C3: Mutanten der Software (run_c3.py MUTANTEN) bauen aus einer Kopie
HN=$(cd "$NG/../HNAP4PlutoSDR" && pwd)
S=$HN/src
P=$FN/ref/prefix
O=$1
[ -n "$O" ] || { echo "bau.sh <objdir> [ng-rtl] [kern|top] [verilator-zusatz]" >&2; exit 2; }
NRTL=${2:-${NG_RTL:-$NG/rtl}}
STUFE=${C3_STUFE:-1}
case "$STUFE" in 1|2|3) ;; *) echo "bau.sh: C3_STUFE $STUFE (1, 2 oder 3)" >&2; exit 2 ;; esac
VDEF=""; CDEF="-DC3_STUFE=$STUFE"
if [ "${3:-kern}" = top ]; then VDEF="-DM1_TOP"; CDEF="$CDEF -DMODE_TOP"; fi
if [ "$STUFE" -ge 2 ]; then VDEF="$VDEF -DC3_STUFE2"; fi
if [ "$STUFE" -ge 3 ]; then VDEF="$VDEF -DC3_STUFE3"; fi
VZUS=${4:-}
[ -f "$SW/gen/symtab_ng3.h" ] || { echo "bau.sh: $SW/gen/symtab_ng3.h fehlt (Arbeitspaket C2.5, gen_symtab_ng3.py)" >&2; exit 1; }
if [ "$STUFE" -ge 2 ]; then
    [ -f "$SW/gen/symtab_ng4.h" ] || { echo "bau.sh: $SW/gen/symtab_ng4.h fehlt (Arbeitspaket C3.4, gen_symtab_ng4.py)" >&2; exit 1; }
fi
mkdir -p "$O"
O=$(cd "$O" && pwd)
NRTL=$(cd "$NRTL" && pwd)

# ------------------------------------------------------------------ ROM-Verzeichnis
rm -rf "$O/rom"
mkdir -p "$O/rom"
# wie ng/tb/c2: Tafeln der NG-Module aus dem rom/ des Modulverzeichnisses, sonst aus NG_RTL bzw. ng/rtl
NROM=$NRTL/rom
[ -d "$NROM" ] || NROM=${NG_RTL:-$NG/rtl}/rom
[ -f "$NROM/sw_perm3.hex" ] || { echo "bau.sh: $NROM/sw_perm3.hex fehlt (Arbeitspaket C3.3, steuer_rom.py)" >&2; exit 1; }
for f in "$FN"/rtl/rom/*.hex "$NROM"/*.hex; do ln -sf "$f" "$O/rom/$(basename "$f")"; done

# ------------------------------------------------------------------ Verilator-Modell
rm -rf "$O/v"
verilator --cc -O3 --x-assign fast --x-initial fast --noassert -Wno-fatal -Wno-lint -Wno-style \
    -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC $VDEF $VZUS --top-module tb_c3 --prefix Vtb -Mdir "$O/v" -y "$NRTL" -y "$FN/rtl" "$H/c3_force.vlt" "$H/tb_c3.v" \
    >"$O/verilator.log" 2>&1
make -C "$O/v" -f Vtb.mk -j 4 OPT_FAST=-O2 OPT_SLOW=-O1 Vtb__ALL.a verilated.o verilated_threads.o \
    >>"$O/verilator.log" 2>&1
VI=$(verilator --getenv VERILATOR_ROOT)/include
CXXF="-O2 -std=gnu++17 -I$O/v -I$VI -I$VI/vltstd -I$H -I$SW -I$FN/tb/common"
g++ $CXXF $CDEF -c "$H/c3_main.cpp" -o "$O/c3_main.o"
g++ $CXXF -c "$H/pl_io_sim.cpp" -o "$O/pl_io_sim.o"
g++ $CXXF -c "$FN/tb/common/chan_model.cpp" -o "$O/chan_model.o"

# ------------------------------------------------------------------ C-Seite: hnap_ng (Andockschicht, Musterbetrieb)
CF="-std=gnu11 -O2 -g -fcommon -Wall -Wno-unused-variable -Wno-unused-but-set-variable -Wno-unused-function \
    -Wno-pointer-sign -Wno-misleading-indentation -Wno-stringop-truncation -Wno-format-truncation \
    -DMAC_ENABLE_TAP_DEV -DHNAP_NG_MAC=0 $CDEF -I$SW -I$H -I$NG/mac/src -I$HN -I$S -I$S/mac -I$S/phy -I$S/platform -I$S/util \
    -I$P/include"
QUELLEN="$SW/phy_ng_bs.c $SW/phy_ng_ue.c $SW/pl_common.c $SW/pl_tbs.c $SW/tools/hnap_tools.c $NG/mac/src/ngm_dci.c \
    $H/c3_glue.c"
rm -rf "$O/c"
mkdir -p "$O/c"
objs=""
for f in $QUELLEN; do
    b=$(basename "$f" .c)
    gcc $CF -c "$f" -o "$O/c/$b.o" 2>>"$O/c/cc.log" || { echo "bau.sh: $f übersetzt nicht:" >&2; tail -20 "$O/c/cc.log" >&2; exit 1; }
    objs="$objs $O/c/$b.o"
done
ar rcs "$O/c/libsw.a" $objs
g++ -o "$O/Vtb" "$O/c3_main.o" "$O/pl_io_sim.o" "$O/chan_model.o" "$O/v/Vtb__ALL.a" "$O/v/verilated.o" \
    "$O/v/verilated_threads.o" "$O/c/libsw.a" -L"$P/lib" -Wl,-rpath,"$P/lib" -lliquid -lm -ldl -lpthread -latomic \
    2>>"$O/c/ld.log"
echo "$STUFE" > "$O/stufe"
echo "bau ok (Stufe $STUFE)"
