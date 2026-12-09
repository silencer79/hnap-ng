#!/usr/bin/env bash
# bau_mac.sh <objdir> - zweites Kompilat Vtb_mac des Prüfstands C3 für die MAC-Läufe (Kopie von ng/tb/c2/bau_mac.sh, geändert nur
# die Dateinamen c3_* und die Stufe; Arbeitspaket C3.14, Läufe C3.16/C3.18)
#
# Braucht das Kompilat von bau.sh im selben <objdir> (Verilator-Modell v/, c3_main.o, pl_io_sim.o, chan_model.o, Datei stufe) und
# ändert daran nichts.
#   <objdir>/cm/      C-Seite mit HNAP_NG_MAC = 1 und -DC3_STUFE=<stufe von bau.sh>: fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c,
#                     pl_common.c, pl_tbs.c, tools/hnap_tools.c, alle ng/mac/src/ngm_*.c außer ngm_tap.c (der TAP-Ersatz ist
#                     c3_tap.c), c3_glue.c, c3_tap.c
#   <objdir>/Vtb_mac  Rahmen c3_main.o + Kanal + Verilator-Modell + diese C-Seite
# Nur in der Slice starten (CLAUDE.md, Rechenlast); ein gcc nach dem anderen, kein Verilator-Lauf.
set -e
H=$(cd "$(dirname "$0")" && pwd)
NG=$(cd "$H/../.." && pwd)
FN=$(cd "$NG/../fpga_ng" && pwd)
SW=${C3_SW:-$FN/sw}          # C3: Mutanten der Software (run_c3.py MUTANTEN) bauen aus einer Kopie
HN=$(cd "$NG/../HNAP4PlutoSDR" && pwd)
S=$HN/src
P=$FN/ref/prefix
O=$1
[ -n "$O" ] || { echo "bau_mac.sh <objdir>" >&2; exit 2; }
for f in v/Vtb__ALL.a v/verilated.o v/verilated_threads.o c3_main.o pl_io_sim.o chan_model.o stufe; do
    [ -f "$O/$f" ] || { echo "bau_mac.sh: $O/$f fehlt - zuerst bau.sh (Schritt bau)" >&2; exit 1; }
done
O=$(cd "$O" && pwd)
STUFE=$(cat "$O/stufe")

CF="-std=gnu11 -O2 -g -fcommon -Wall -Wno-unused-variable -Wno-unused-but-set-variable -Wno-unused-function \
    -Wno-pointer-sign -Wno-misleading-indentation -Wno-stringop-truncation -Wno-format-truncation \
    -DMAC_ENABLE_TAP_DEV -DHNAP_NG_MAC=1 -DC3_STUFE=$STUFE -I$SW -I$H -I$NG/mac/src -I$HN -I$S -I$S/mac -I$S/phy \
    -I$S/platform -I$S/util -I$P/include"
QUELLEN="$SW/phy_ng_bs.c $SW/phy_ng_ue.c $SW/pl_common.c $SW/pl_tbs.c $SW/tools/hnap_tools.c $H/c3_glue.c $H/c3_tap.c"
for f in "$NG"/mac/src/ngm_*.c; do
    case "$f" in
        */ngm_tap.c) ;;
        *) QUELLEN="$QUELLEN $f" ;;
    esac
done
rm -rf "$O/cm"
mkdir -p "$O/cm"
objs=""
for f in $QUELLEN; do
    b=$(basename "$f" .c)
    gcc $CF -c "$f" -o "$O/cm/$b.o" 2>>"$O/cm/cc.log" || { echo "bau_mac.sh: $f übersetzt nicht:" >&2; tail -20 "$O/cm/cc.log" >&2; exit 1; }
    objs="$objs $O/cm/$b.o"
done
ar rcs "$O/cm/libsw.a" $objs
g++ -o "$O/Vtb_mac" "$O/c3_main.o" "$O/pl_io_sim.o" "$O/chan_model.o" "$O/v/Vtb__ALL.a" "$O/v/verilated.o" \
    "$O/v/verilated_threads.o" "$O/cm/libsw.a" -L"$P/lib" -Wl,-rpath,"$P/lib" -lliquid -lm -ldl -lpthread -latomic \
    2>>"$O/cm/ld.log" || { echo "bau_mac.sh: Binden von Vtb_mac gescheitert:" >&2; tail -20 "$O/cm/ld.log" >&2; exit 1; }
echo "bau mac ok (Stufe $STUFE)"
