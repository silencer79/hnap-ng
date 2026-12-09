#!/usr/bin/env bash
# lint.sh - drei Werkzeugstufen fuer Verilog-2001-Dateien (PLAN §1 Regel 4, D08 §8.1)
#
#   tools/lint.sh [--tb] [-t TOP] [-I INCDIR]... [-y LIBDIR]... [-D DEFINE]... datei.v [datei.v ...]
#
#   Stufe 1  iverilog -g2001 -Wall            FAIL bei Exit-Code != 0 ODER irgendeiner Meldung
#   Stufe 2  verilator --lint-only -Wall      FAIL bei Exit-Code != 0 (Warnungen sind Fehler)
#   Stufe 3  xvlog (Vivado 2022.2, Parse)     FAIL bei Exit-Code != 0
#
# Alle Dateien eines Aufrufs bilden eine Einheit (Modul + Untermodule). -t setzt das
# Top-Modul fuer Verilator. -y nennt ein Verzeichnis, in dem iverilog und Verilator
# fehlende Untermodule als <modul>.v suchen (xvlog parst nur und braucht es nicht).
# --tb ist fuer Testbench-Dateien (tb/common, tb/<paket>):
# Verilator bekommt --timing (Verzoegerungen, Ereignissteuerung) und die fuer
# Simulationscode ueblichen Stil-Warnungen sind abgeschaltet (Liste: TB_WAIVERS unten);
# RTL unter rtl/ wird immer OHNE --tb geprueft.
# Fehlt ein Werkzeug, gilt die Stufe als FAIL (nie stillschweigend uebersprungen).
# Exit-Code = Zahl der fehlgeschlagenen Stufen (0..3), 64 bei Aufruffehler.
# Letzte Zeile: "HNAP_LINT_RESULT PASS|FAIL failed=<n> iverilog=<OK|FAIL> verilator=<..> xvlog=<..>".
#
# Umgebungsvariablen: IVERILOG, VERILATOR, XVLOG (Pfade der Werkzeuge).
set -u

IVERILOG=${IVERILOG:-iverilog}
VERILATOR=${VERILATOR:-verilator}
XVLOG=${XVLOG:-/opt/Xilinx/Vivado/2022.2/bin/xvlog}
TB_WAIVERS="-Wno-BLKSEQ -Wno-STMTDLY -Wno-INFINITELOOP -Wno-UNUSEDPARAM -Wno-PINCONNECTEMPTY -Wno-DECLFILENAME"

tb=0
top=""
incs=()
libs=()
defs=()
files=()
while [ $# -gt 0 ]; do
    case "$1" in
        --tb) tb=1; shift ;;
        -t)   [ $# -ge 2 ] || { echo "lint.sh: -t braucht ein Argument" >&2; exit 64; }
              top=$2; shift 2 ;;
        -I)   [ $# -ge 2 ] || { echo "lint.sh: -I braucht ein Argument" >&2; exit 64; }
              incs+=("$(realpath "$2")"); shift 2 ;;
        -y)   [ $# -ge 2 ] || { echo "lint.sh: -y braucht ein Argument" >&2; exit 64; }
              libs+=("$(realpath "$2")"); shift 2 ;;
        -D)   [ $# -ge 2 ] || { echo "lint.sh: -D braucht ein Argument" >&2; exit 64; }
              defs+=("$2"); shift 2 ;;
        -h|--help) sed -n '2,23p' "$0"; exit 0 ;;
        -*)   echo "lint.sh: unbekannte Option $1" >&2; exit 64 ;;
        *)    files+=("$1"); shift ;;
    esac
done
if [ ${#files[@]} -eq 0 ]; then
    echo "lint.sh: keine Datei angegeben" >&2
    exit 64
fi
abs=()
for f in "${files[@]}"; do
    if [ ! -r "$f" ]; then
        echo "lint.sh: Datei nicht lesbar: $f" >&2
        exit 64
    fi
    abs+=("$(realpath "$f")")
done

work=$(mktemp -d "${TMPDIR:-/tmp}/hnap_lint.XXXXXX") || exit 64
trap 'rm -rf "$work"' EXIT

failed=0
res_iv=FAIL; res_vl=FAIL; res_xv=FAIL

# ---- Stufe 1: iverilog ------------------------------------------------------
iv_args=(-g2001 -Wall -o "$work/iv.out")
for d in ${incs[@]+"${incs[@]}"}; do iv_args+=(-I "$d"); done
for d in ${libs[@]+"${libs[@]}"}; do iv_args+=(-y "$d"); done
for d in ${defs[@]+"${defs[@]}"}; do iv_args+=(-D "$d"); done
if command -v "$IVERILOG" >/dev/null 2>&1; then
    "$IVERILOG" "${iv_args[@]}" "${abs[@]}" >"$work/iv.log" 2>&1
    rc=$?
    if [ $rc -eq 0 ] && [ ! -s "$work/iv.log" ]; then
        res_iv=OK
    else
        echo "--- iverilog (rc=$rc) ---"; cat "$work/iv.log"
    fi
else
    echo "--- iverilog nicht gefunden: $IVERILOG ---"
fi
[ $res_iv = OK ] || failed=$((failed + 1))
echo "LINT iverilog  $res_iv"

# ---- Stufe 2: verilator -----------------------------------------------------
vl_args=(--lint-only -Wall --Mdir "$work/vl")
[ $tb -eq 1 ] && vl_args+=(--timing $TB_WAIVERS)
[ -n "$top" ] && vl_args+=(--top-module "$top")
for d in ${incs[@]+"${incs[@]}"}; do vl_args+=("-I$d"); done
for d in ${libs[@]+"${libs[@]}"}; do vl_args+=(-y "$d"); done
for d in ${defs[@]+"${defs[@]}"}; do vl_args+=("-D$d"); done
if command -v "$VERILATOR" >/dev/null 2>&1; then
    "$VERILATOR" "${vl_args[@]}" "${abs[@]}" >"$work/vl.log" 2>&1
    rc=$?
    if [ $rc -eq 0 ]; then
        res_vl=OK
    else
        echo "--- verilator (rc=$rc) ---"; cat "$work/vl.log"
    fi
else
    echo "--- verilator nicht gefunden: $VERILATOR ---"
fi
[ $res_vl = OK ] || failed=$((failed + 1))
echo "LINT verilator $res_vl"

# ---- Stufe 3: xvlog ---------------------------------------------------------
xv_args=(--nolog --work hnap_lint)
for d in ${incs[@]+"${incs[@]}"}; do xv_args+=(-i "$d"); done
for d in ${defs[@]+"${defs[@]}"}; do xv_args+=(-d "$d"); done
if [ -x "$XVLOG" ] || command -v "$XVLOG" >/dev/null 2>&1; then
    ( cd "$work" && "$XVLOG" "${xv_args[@]}" "${abs[@]}" ) >"$work/xv.log" 2>&1
    rc=$?
    if [ $rc -eq 0 ]; then
        res_xv=OK
    else
        echo "--- xvlog (rc=$rc) ---"; cat "$work/xv.log"
    fi
else
    echo "--- xvlog nicht gefunden: $XVLOG ---"
fi
[ $res_xv = OK ] || failed=$((failed + 1))
echo "LINT xvlog     $res_xv"

if [ $failed -eq 0 ]; then
    echo "HNAP_LINT_RESULT PASS failed=0 iverilog=$res_iv verilator=$res_vl xvlog=$res_xv"
else
    echo "HNAP_LINT_RESULT FAIL failed=$failed iverilog=$res_iv verilator=$res_vl xvlog=$res_xv"
fi
exit $failed
