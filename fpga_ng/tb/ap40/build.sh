#!/usr/bin/env bash
# build.sh <core|top> <objdir> [zusaetzliche Verilator-Argumente] - Verilator-Kompilat der AP-40-Testbench
set -e
H=$(cd "$(dirname "$0")" && pwd)
M=$1; O=$2; shift 2
if [ "$M" = core ]; then TOP=tb_ap40_core; DEF=""; else TOP=tb_ap40_top; DEF="-DMODE_TOP"; fi
RTL=${AP40_RTL:-$H/../../rtl}
verilator --cc --exe --build -j 4 -O3 --x-assign fast --x-initial fast --noassert \
  -Wno-fatal -Wno-lint -Wno-style -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC \
  --top-module $TOP --prefix Vtb -Mdir "$O" -y "$RTL" "$@" "$H/$TOP.v" "$H/ap40_main.cpp" "$H/../common/chan_model.cpp" \
  -CFLAGS "-O2 $DEF -I$H/../../sw -I$H/../common" -MAKEFLAGS "OPT_FAST=-O2 OPT_SLOW=-O1" -o Vtb >"$O.log" 2>&1
