#!/usr/bin/env bash
# bau.sh <objdir> [ng-rtl-verzeichnis] [kern|top] [verilator-zusatz] - Kompilat des Prüfstands C2 (ng/tb/c2; Kopie von
# ng/tb/c1/bau.sh, dort unverändert; geändert nur die Dateinamen und die Prüfung auf symtab_ng3.h)
#
#   <objdir>/v/     Verilator-Modell tb_c2 (zwei ng_core, Stand C2), Module über -y (ng/rtl vor fpga_ng/rtl)
#                   mit c2_force.vlt (C1.16: Signale des Eingriffs slot_halt bleiben im Modell, Kopf dort)
#   <objdir>/Vtb    Rahmen c2_main.cpp + Kanalmodell + hnap_ng im Musterbetrieb: fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c,
#                   pl_common.c, pl_tbs.c, tools/hnap_tools.c, ng/mac/src/ngm_dci.c (HNAP_NG_MAC = 0, keine alte MAC) und
#                   libliquid (nur die CRC) aus fpga_ng/ref/prefix
#   <objdir>/rom/   Verweise auf fpga_ng/rtl/rom/*.hex und ng/rtl/rom/*.hex (Arbeitsverzeichnis der Läufe; darin symtab_ng2.hex,
#                   sw_perm.hex, schlitz_form.hex aus den Arbeitspaketen C1.2/C1.3, symtab_ng3.hex und schlitz_ton.hex aus C2.5)
# Voraussetzung: fpga_ng/sw/gen/symtab_ng2.h (C1.3) und symtab_ng3.h (C2.5) – ohne sie bricht der Start der Software mit
# sw_en = 1 bzw. ton_en = 1 ab.
# Nur in der Slice starten (CLAUDE.md, Rechenlast); Parallelität 4 wie ng/tb/m2.
set -e
H=$(cd "$(dirname "$0")" && pwd)
NG=$(cd "$H/../.." && pwd)
FN=$(cd "$NG/../fpga_ng" && pwd)
SW=$FN/sw
HN=$(cd "$NG/../HNAP4PlutoSDR" && pwd)
S=$HN/src
P=$FN/ref/prefix
O=$1
# C2.4: ohne zweites Argument gilt die Umgebungsvariable NG_RTL (Vorgabe ng/rtl, wie die Laufskripte run_*.py).
NRTL=${2:-${NG_RTL:-$NG/rtl}}
VDEF=""; CDEF=""
if [ "${3:-kern}" = top ]; then VDEF="-DM1_TOP"; CDEF="-DMODE_TOP"; fi
VZUS=${4:-}
[ -f "$SW/gen/symtab_ng2.h" ] || { echo "bau.sh: $SW/gen/symtab_ng2.h fehlt (Arbeitspaket C1.3, gen_symtab_ng2.py)" >&2; exit 1; }
[ -f "$SW/gen/symtab_ng3.h" ] || { echo "bau.sh: $SW/gen/symtab_ng3.h fehlt (Arbeitspaket C2.5, gen_symtab_ng3.py)" >&2; exit 1; }
mkdir -p "$O"
O=$(cd "$O" && pwd)
NRTL=$(cd "$NRTL" && pwd)

# ------------------------------------------------------------------ ROM-Verzeichnis
rm -rf "$O/rom"
mkdir -p "$O/rom"
# C2.4: Tafeln der NG-Module aus dem rom/ des Modulverzeichnisses; hat es keins (Mutanten: Kopie nur der .v-Dateien),
# aus dem rom/ von NG_RTL bzw. ng/rtl. So baut ein eingefrorener Stand (ng/stand/c1b_rtl) auch mit seinen Tafeln.
NROM=$NRTL/rom
[ -d "$NROM" ] || NROM=${NG_RTL:-$NG/rtl}/rom
for f in "$FN"/rtl/rom/*.hex "$NROM"/*.hex; do ln -sf "$f" "$O/rom/$(basename "$f")"; done

# ------------------------------------------------------------------ Verilator-Modell
rm -rf "$O/v"
verilator --cc -O3 --x-assign fast --x-initial fast --noassert -Wno-fatal -Wno-lint -Wno-style \
    -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC $VDEF $VZUS --top-module tb_c2 --prefix Vtb -Mdir "$O/v" -y "$NRTL" -y "$FN/rtl" "$H/c2_force.vlt" "$H/tb_c2.v" \
    >"$O/verilator.log" 2>&1
make -C "$O/v" -f Vtb.mk -j 4 OPT_FAST=-O2 OPT_SLOW=-O1 Vtb__ALL.a verilated.o verilated_threads.o \
    >>"$O/verilator.log" 2>&1
VI=$(verilator --getenv VERILATOR_ROOT)/include
CXXF="-O2 -std=gnu++17 -I$O/v -I$VI -I$VI/vltstd -I$H -I$SW -I$FN/tb/common"
g++ $CXXF $CDEF -c "$H/c2_main.cpp" -o "$O/c2_main.o"
g++ $CXXF -c "$H/pl_io_sim.cpp" -o "$O/pl_io_sim.o"
g++ $CXXF -c "$FN/tb/common/chan_model.cpp" -o "$O/chan_model.o"

# ------------------------------------------------------------------ C-Seite: hnap_ng (Andockschicht, Musterbetrieb)
CF="-std=gnu11 -O2 -g -fcommon -Wall -Wno-unused-variable -Wno-unused-but-set-variable -Wno-unused-function \
    -Wno-pointer-sign -Wno-misleading-indentation -Wno-stringop-truncation -Wno-format-truncation \
    -DMAC_ENABLE_TAP_DEV -DHNAP_NG_MAC=0 -I$SW -I$H -I$NG/mac/src -I$HN -I$S -I$S/mac -I$S/phy -I$S/platform -I$S/util \
    -I$P/include"
QUELLEN="$SW/phy_ng_bs.c $SW/phy_ng_ue.c $SW/pl_common.c $SW/pl_tbs.c $SW/tools/hnap_tools.c $NG/mac/src/ngm_dci.c \
    $H/c2_glue.c"
rm -rf "$O/c"
mkdir -p "$O/c"
objs=""
for f in $QUELLEN; do
    b=$(basename "$f" .c)
    gcc $CF -c "$f" -o "$O/c/$b.o" 2>>"$O/c/cc.log"
    objs="$objs $O/c/$b.o"
done
ar rcs "$O/c/libsw.a" $objs
g++ -o "$O/Vtb" "$O/c2_main.o" "$O/pl_io_sim.o" "$O/chan_model.o" "$O/v/Vtb__ALL.a" "$O/v/verilated.o" \
    "$O/v/verilated_threads.o" "$O/c/libsw.a" -L"$P/lib" -Wl,-rpath,"$P/lib" -lliquid -lm -ldl -lpthread -latomic \
    2>>"$O/c/ld.log"
echo "bau ok"
