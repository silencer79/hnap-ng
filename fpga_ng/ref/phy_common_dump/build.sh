#!/bin/sh
# Baut und startet den Referenz-Dump.
#   LIQ = Praefix mit include/liquid/liquid.h, include/fec.h, lib/libliquid.a, lib/libfec.a
#         (aus den Submodulen HNAP4PlutoSDR/liquid-dsp und HNAP4PlutoSDR/libfec gebaut, ausserhalb des Quellbaums)
#   HNAP = Pfad zu HNAP4PlutoSDR (wird nur gelesen)
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
HNAP=${HNAP:-$(cd "$(dirname "$0")/../../.." && pwd)/HNAP4PlutoSDR}
LIQ=${LIQ:?LIQ=<prefix> setzen}
OUT=${OUT:-$HERE/../../docs/data/01_phy_common}
BIN=${BIN:-$HERE/dump.bin}
mkdir -p "$OUT"
gcc -std=gnu11 -O1 -fcommon -Wall -Wno-unused-variable \
    -I"$HERE/stub" -I"$LIQ/include" -I"$HNAP/src/phy" \
    "$HERE/dump.c" "$HERE/stub/libconfig_stub.c" \
    "$HNAP/src/phy/phy_common.c" "$HNAP/src/phy/phy_config.c" \
    -L"$LIQ/lib" -lliquid -lfec -lfftw3f -lm -o "$BIN"
"$BIN" "$OUT" | tee "$OUT/dump_stdout.txt"
