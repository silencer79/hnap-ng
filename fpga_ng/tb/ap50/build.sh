#!/usr/bin/env bash
# build.sh <objdir>                       - Kompilate der AP-50-Kosimulation
# build.sh <objdir> mut <name> <sw-kopie>  - nur Variante pp mit einer veraenderten Kopie von sw/ (Mutant)
#
#   <objdir>/v/           Verilator-Modell tb_ap50 (hnap_top x 2), einmal uebersetzt
#   <objdir>/Vtb_pp       PL-BS + PL-UE        (Andockschicht, unveraenderte MAC, libliquid.so)
#   <objdir>/Vtb_pp_static  wie pp, libliquid.a statisch (Link-Reihenfolge, ARCH §9 / PLAN §6)
#   <objdir>/Vtb_pp_patched wie pp, MAC mit sw/patch/mac_bs_ctxidx.patch, ohne pl_fs_shim.c (Rueckfall)
#   <objdir>/Vtb_pr       PL-BS + unveraenderte Referenz-UE (phy_ue.c, mac_ue.c)
#   <objdir>/Vtb_rp       unveraenderte Referenz-BS (phy_bs.c, mac_bs.c) + PL-UE
# Der HNAP-Baum wird nur gelesen (der Patch wird auf eine Kopie angewandt).
set -e
H=$(cd "$(dirname "$0")" && pwd)
FPGA=$(cd "$H/../.." && pwd)
SW=$FPGA/sw
HN=$(cd "$FPGA/../HNAP4PlutoSDR" && pwd)
S=$HN/src
P=$FPGA/ref/prefix
RTL=${AP50_RTL:-$FPGA/rtl}
O=$1
mkdir -p "$O"
O=$(cd "$O" && pwd)
MUT=""
if [ "${2:-}" = mut ]; then MUT=$3; SW=$(cd "$4" && pwd); fi
JOBS=${AP50_BUILD_JOBS:-16}

# ------------------------------------------------------------------ Verilator-Modell
if [ -z "$MUT" ] && { [ ! -f "$O/v/Vtb__ALL.a" ] || [ "$H/tb_ap50.v" -nt "$O/v/Vtb__ALL.a" ]; }; then
    rm -rf "$O/v"
    verilator --cc -O3 --x-assign fast --x-initial fast --noassert -Wno-fatal -Wno-lint -Wno-style \
        -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC --top-module tb_ap50 --prefix Vtb -Mdir "$O/v" -y "$RTL" "$H/tb_ap50.v" \
        >"$O/verilator.log" 2>&1
    make -C "$O/v" -f Vtb.mk -j "$JOBS" OPT_FAST=-O2 OPT_SLOW=-O1 Vtb__ALL.a verilated.o verilated_threads.o \
        >>"$O/verilator.log" 2>&1
fi
VI=$(verilator --getenv VERILATOR_ROOT)/include
CXXF="-O2 -std=gnu++17 -I$O/v -I$VI -I$VI/vltstd -I$H -I$SW -I$FPGA/tb/common"
if [ -z "$MUT" ]; then
    g++ $CXXF -c "$H/ap50_main.cpp" -o "$O/ap50_main.o"
    g++ $CXXF -c "$H/pl_io_sim.cpp" -o "$O/pl_io_sim.o"
    g++ $CXXF -c "$FPGA/tb/common/chan_model.cpp" -o "$O/chan_model.o"
fi

# ------------------------------------------------------------------ C-Seite je Variante
CF="-std=gnu11 -O2 -g -fcommon -Wall -Wno-unused-variable -Wno-unused-but-set-variable -Wno-unused-function \
    -Wno-pointer-sign -Wno-misleading-indentation -Wno-stringop-truncation -Wno-format-truncation \
    -I$SW -I$H -I$HN -I$S -I$S/mac -I$S/phy -I$S/platform -I$S/util -I$P/include"
MAC="$S/mac/mac_ue.c $S/mac/mac_channels.c $S/mac/mac_messages.c $S/mac/mac_common.c $S/mac/mac_fragmentation.c \
     $S/mac/tap_dev.c $S/util/log.c $S/util/ringbuf.c"
REFPHY="$S/phy/phy_common.c $S/phy/phy_config.c $S/platform/platform_simulation.c"
LIBS_DYN="-L$P/lib -Wl,-rpath,$P/lib -lliquid -lfec -lconfig -lm -ldl -lpthread"
LIBS_STA="$P/lib/libliquid.a -L$P/lib -Wl,-rpath,$P/lib -lfec -lconfig -lm -ldl -lpthread"

variant() {   # name defs libs quellen...
    local n=$1 defs=$2 libs=$3
    shift 3
    local d="$O/c_$n"
    rm -rf "$d"
    mkdir -p "$d"
    local objs=""
    for f in "$@"; do
        local b
        b=$(basename "$f" .c)
        gcc $CF $defs -c "$f" -o "$d/$b.o" 2>>"$d/cc.log"
        objs="$objs $d/$b.o"
    done
    ar rcs "$d/libcosim.a" $objs
    g++ -o "$O/Vtb_$n" "$O/ap50_main.o" "$O/pl_io_sim.o" "$O/chan_model.o" "$O/v/Vtb__ALL.a" "$O/v/verilated.o" \
        "$O/v/verilated_threads.o" "$d/libcosim.a" $libs -lpthread -latomic 2>>"$d/ld.log"
}

PL_COMMON="$SW/pl_common.c $SW/pl_event_loop.c $SW/tools/hnap_tools.c"
if [ -n "$MUT" ]; then
    variant "mut_$MUT" "-DGLUE_PP -DREF_NO_BS -DREF_NO_UE" "$LIBS_DYN" \
        $MAC $S/mac/mac_bs.c $SW/phy_pl_bs.c $SW/phy_pl_ue.c $SW/pl_tbs.c $SW/pl_fs_shim.c $PL_COMMON \
        "$H/ref/ref_side.c" "$H/cosim_glue.c"
    echo "build ok"
    exit 0
fi
variant pp "-DGLUE_PP -DREF_NO_BS -DREF_NO_UE" "$LIBS_DYN" \
    $MAC $S/mac/mac_bs.c $SW/phy_pl_bs.c $SW/phy_pl_ue.c $SW/pl_tbs.c $SW/pl_fs_shim.c $PL_COMMON \
    "$H/ref/ref_side.c" "$H/cosim_glue.c"
variant pp_static "-DGLUE_PP -DREF_NO_BS -DREF_NO_UE" "$LIBS_STA" \
    $MAC $S/mac/mac_bs.c $SW/phy_pl_bs.c $SW/phy_pl_ue.c $SW/pl_tbs.c $SW/pl_fs_shim.c $PL_COMMON \
    "$H/ref/ref_side.c" "$H/cosim_glue.c"
# Rueckfall: gepatchte Kopie von mac_bs.c, ohne eigenes ofdmframesync_destroy
mkdir -p "$O/patched"
cp "$S/mac/mac_bs.c" "$O/patched/mac_bs.c"
patch -s "$O/patched/mac_bs.c" "$SW/patch/mac_bs_ctxidx.patch"
sed -i 's|#include "mac_bs.h"|#include "mac/mac_bs.h"|; s|#include "../util/log.h"|#include "util/log.h"|' "$O/patched/mac_bs.c"
cat > "$O/patched/no_shim.c" <<'EOF'
/* Rueckfall-Variante: es gibt kein eigenes ofdmframesync_destroy; Zaehler fuer die Mitschrift */
unsigned long pl_fs_shim_calls, pl_fs_shim_forwarded;
EOF
variant pp_patched "-DGLUE_PP -DREF_NO_BS -DREF_NO_UE" "$LIBS_STA" \
    $MAC "$O/patched/mac_bs.c" "$O/patched/no_shim.c" $SW/phy_pl_bs.c $SW/phy_pl_ue.c $SW/pl_tbs.c $PL_COMMON \
    "$H/ref/ref_side.c" "$H/cosim_glue.c"
variant pr "-DGLUE_PR -DUSE_SIM -DREF_NO_BS" "$LIBS_DYN" \
    $MAC $S/mac/mac_bs.c $SW/phy_pl_bs.c $SW/pl_fs_shim.c $PL_COMMON $S/phy/phy_ue.c $REFPHY \
    "$H/ref/ref_side.c" "$H/cosim_glue.c"
variant rp "-DGLUE_RP -DUSE_SIM -DREF_NO_UE" "$LIBS_DYN" \
    $MAC $S/mac/mac_bs.c $SW/phy_pl_ue.c $PL_COMMON $S/phy/phy_bs.c $REFPHY \
    "$H/ref/ref_side.c" "$H/cosim_glue.c"
echo "build ok"
