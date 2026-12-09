#!/usr/bin/env bash
# bau.sh <objdir> [ng-rtl-verzeichnis] [kern|top] - Kompilat des Prüfstands M2 (ng/tb/m2, wie ng/tb/m1/bau.sh)
#
#   <objdir>/v/     Verilator-Modell tb_m2 (zwei ng_core), Module über -y (ng/rtl vor fpga_ng/rtl)
#   <objdir>/Vtb    Rahmen m2_main.cpp + Kanalmodell + PS-Software fpga_ng/sw (Andockschicht BS und UE, Werkzeuge)
#                   mit der unveränderten HNAP-MAC (mac_bs.c, mac_ue.c als Kopie fpga_ng/sw/build/gen/mac_ue_ng.c wie
#                   im Software-Bau) und libliquid/libfec/libconfig aus fpga_ng/ref/prefix
#   <objdir>/rom/   Verweise auf fpga_ng/rtl/rom/*.hex und ng/rtl/rom/*.hex (Arbeitsverzeichnis der Läufe)
# Zweites Argument: anderes Verzeichnis für die ng_*-Module (Mutanten: Kopie von ng/rtl mit einem eingebauten Fehler).
# Drittes Argument "top": zwei ng_top (Kern + Ratenwandler, Async-FIFOs, l_clk) statt zweier ng_core.
# Viertes Argument: Zusatz für Verilator, z. B. "-GN0K_BS=2" (Parameter NG_N0_KORR_BS des BS-Kerns, Lauf takorr).
# Die MAC wird wie im Programm hnap_pl mit MAC_ENABLE_TAP_DEV übersetzt; statt H/mac/tap_dev.c bindet m2_tap.c
# (TAP-Ersatz: abgelieferte Rahmen gehen an m2_glue.c und werden dort verglichen).
# Vorlage: fpga_ng/tb/ap50/build.sh. Nur in der Slice starten (CLAUDE.md, Rechenlast); Parallelität 4.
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
for f in "$FN"/rtl/rom/*.hex "$NROM"/*.hex; do ln -s "$f" "$O/rom/$(basename "$f")"; done

# ------------------------------------------------------------------ Verilator-Modell
rm -rf "$O/v"
verilator --cc -O3 --x-assign fast --x-initial fast --noassert -Wno-fatal -Wno-lint -Wno-style \
    -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC $VDEF $VZUS --top-module tb_m2 --prefix Vtb -Mdir "$O/v" -y "$NRTL" -y "$FN/rtl" "$H/tb_m2.v" \
    >"$O/verilator.log" 2>&1
make -C "$O/v" -f Vtb.mk -j 4 OPT_FAST=-O2 OPT_SLOW=-O1 Vtb__ALL.a verilated.o verilated_threads.o \
    >>"$O/verilator.log" 2>&1
VI=$(verilator --getenv VERILATOR_ROOT)/include
CXXF="-O2 -std=gnu++17 -I$O/v -I$VI -I$VI/vltstd -I$H -I$SW -I$FN/tb/common"
g++ $CXXF $CDEF -c "$H/m2_main.cpp" -o "$O/m2_main.o"
g++ $CXXF -c "$H/pl_io_sim.cpp" -o "$O/pl_io_sim.o"
g++ $CXXF -c "$FN/tb/common/chan_model.cpp" -o "$O/chan_model.o"

# ------------------------------------------------------------------ C-Seite: PS-Software und MAC
CF="-std=gnu11 -O2 -g -fcommon -Wall -Wno-unused-variable -Wno-unused-but-set-variable -Wno-unused-function \
    -Wno-pointer-sign -Wno-misleading-indentation -Wno-stringop-truncation -Wno-format-truncation \
    -DMAC_ENABLE_TAP_DEV -I$SW -I$H -I$HN -I$S -I$S/mac -I$S/phy -I$S/platform -I$S/util -I$P/include"
[ -f "$SW/build/gen/mac_ue_ng.c" ] || { echo "bau.sh: $SW/build/gen/mac_ue_ng.c fehlt (Software-Bau fpga_ng/sw)" >&2; exit 1; }
QUELLEN="$SW/build/gen/mac_ue_ng.c $S/mac/mac_channels.c $S/mac/mac_messages.c $S/mac/mac_common.c \
    $S/mac/mac_fragmentation.c $H/m2_tap.c $S/util/log.c $S/util/ringbuf.c $S/mac/mac_bs.c \
    $SW/phy_pl_bs.c $SW/phy_pl_ue.c $SW/pl_tbs.c $SW/pl_fs_shim.c $SW/pl_common.c $SW/pl_event_loop.c \
    $SW/tools/hnap_tools.c $H/m2_glue.c"
rm -rf "$O/c"
mkdir -p "$O/c"
objs=""
for f in $QUELLEN; do
    b=$(basename "$f" .c)
    gcc $CF -c "$f" -o "$O/c/$b.o" 2>>"$O/c/cc.log"
    objs="$objs $O/c/$b.o"
done
ar rcs "$O/c/libsw.a" $objs
g++ -o "$O/Vtb" "$O/m2_main.o" "$O/pl_io_sim.o" "$O/chan_model.o" "$O/v/Vtb__ALL.a" "$O/v/verilated.o" \
    "$O/v/verilated_threads.o" "$O/c/libsw.a" -L"$P/lib" -Wl,-rpath,"$P/lib" -lliquid -lfec -lconfig -lm -ldl \
    -lpthread -latomic 2>>"$O/c/ld.log"
echo "bau ok"
