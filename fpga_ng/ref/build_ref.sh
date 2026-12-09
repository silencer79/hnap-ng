#!/usr/bin/env bash
# build_ref.sh - baut die HNAP4PlutoSDR-C-Referenz nativ (x86_64), ohne sudo.
#
#   Schritte:  src-Kopie -> libfec -> libconfig -> liquid-dsp (HNAP-Fork) ->
#              HNAP test_mac / test_cfo_estimation -> Vektor-Harness
#   Alles landet unter  $REF  (= Verzeichnis dieses Skripts):
#       src/      Kopien der Submodule (Original-Arbeitsbäume bleiben sauber)
#       prefix/   Installations-Prefix (include/, lib/)
#       build/    CMake-Build von HNAP (test_mac, test_cfo_estimation)
#       harness/  eigener Vektor-Dump (Makefile)
#
#   Aufruf:   ./build_ref.sh            (alles, inkrementell)
#             ./build_ref.sh clean      (src/ prefix/ build/ löschen)
#             LIQUID_VARIANT=native ./build_ref.sh   (FFTW + SIMD statt portabel,
#                                         eigener Prefix prefix_native/)
set -euo pipefail

# Xilinx-Tools im PATH liefern ein defektes cmake 3.3.2 (libidn.so.11 fehlt)
# -> nur System-Tools benutzen.
export PATH=/usr/bin:/bin
export LC_ALL=C

REF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HNAP="${HNAP:-$REF/../../HNAP4PlutoSDR}"
HNAP="$(cd "$HNAP" && pwd)"
VARIANT="${LIQUID_VARIANT:-portable}"          # portable | native
if [ "$VARIANT" = portable ]; then SUF=""; else SUF="_$VARIANT"; fi
SRC="$REF/src"
PREFIX="$REF/prefix$SUF"
BUILD="$REF/build$SUF"
JOBS="${JOBS:-$(nproc)}"
LIBCONFIG_VER=1.7.3
LIBCONFIG_URL="https://github.com/hyperrealm/libconfig/releases/download/v${LIBCONFIG_VER}/libconfig-${LIBCONFIG_VER}.tar.gz"
LIBCONFIG_SHA256="545166d6cac037744381d1e9cc5a5405094e7bfad16a411699bcff40bbb31ee7"

if [ "${1:-}" = clean ]; then
    rm -rf "$SRC/libfec" "$SRC/liquid-dsp" "$SRC/liquid-dsp_native" "$SRC"/libconfig-* \
           "$REF/prefix" "$REF/prefix_native" "$REF/build" "$REF/build_native"   # src/dl (Tarball) bleibt
    echo "clean ok"; exit 0
fi

mkdir -p "$SRC" "$PREFIX" "$BUILD" "$REF/logs"
echo "== REF=$REF  HNAP=$HNAP  VARIANT=$VARIANT  PREFIX=$PREFIX"

# ---------------------------------------------------------------- 1. Quellkopien
for m in libfec liquid-dsp; do
    if [ ! -d "$SRC/$m" ]; then
        echo "== kopiere $m"
        mkdir -p "$SRC/$m"
        # ohne .git (Submodul-Gitfile zeigt sonst in das HNAP-Repo)
        (cd "$HNAP/$m" && tar cf - --exclude=.git .) | (cd "$SRC/$m" && tar xf -)
    fi
done

# ---------------------------------------------------------------- 2. libfec
if [ ! -f "$PREFIX/lib/libfec.so" ]; then
    echo "== baue libfec (cmake)"
    cmake -S "$SRC/libfec" -B "$BUILD/libfec" \
          -DCMAKE_INSTALL_PREFIX="$PREFIX" -DCMAKE_BUILD_TYPE=Release \
          -DBUILD_SHARED_LIBS=ON \
          -DCMAKE_POLICY_VERSION_MINIMUM=3.5 > "$REF/logs/libfec_cmake$SUF.log" 2>&1
    make -C "$BUILD/libfec" -j"$JOBS" > "$REF/logs/libfec_make$SUF.log" 2>&1
    make -C "$BUILD/libfec" install >> "$REF/logs/libfec_make$SUF.log" 2>&1
fi

# ---------------------------------------------------------------- 3. libconfig
if ! [ -f /usr/include/libconfig.h ] && [ ! -f "$PREFIX/lib/libconfig.a" ]; then
    echo "== baue libconfig $LIBCONFIG_VER"
    mkdir -p "$SRC/dl"
    TB="$SRC/dl/libconfig-${LIBCONFIG_VER}.tar.gz"
    [ -f "$TB" ] || curl -fsSL -o "$TB" "$LIBCONFIG_URL"
    echo "$LIBCONFIG_SHA256  $TB" | sha256sum -c -
    rm -rf "$SRC/libconfig-${LIBCONFIG_VER}"
    tar xzf "$TB" -C "$SRC"
    mkdir -p "$BUILD/libconfig"
    (cd "$BUILD/libconfig" && \
       "$SRC/libconfig-${LIBCONFIG_VER}/configure" --prefix="$PREFIX" \
            --disable-cxx --disable-examples --disable-tests --disable-doc \
            --enable-static --disable-shared > "$REF/logs/libconfig_configure$SUF.log" 2>&1 && \
       make -j"$JOBS" > "$REF/logs/libconfig_make$SUF.log" 2>&1 && \
       make install >> "$REF/logs/libconfig_make$SUF.log" 2>&1)
fi

# ---------------------------------------------------------------- 4. liquid-dsp
# liquid baut in-tree (makefile.in ohne VPATH) -> je Variante eigene Arbeitskopie
LQ="$SRC/liquid-dsp$SUF"
if [ ! -f "$PREFIX/lib/libliquid.so" ]; then
    echo "== baue liquid-dsp ($VARIANT)"
    if [ ! -d "$LQ" ]; then    # frische Kopie aus dem Submodul (nicht aus einem bereits gebauten Baum:
        mkdir -p "$LQ"         #  "ar r" würde sonst Objekte beider Varianten in libliquid.a mischen)
        (cd "$HNAP/liquid-dsp" && tar cf - --exclude=.git .) | (cd "$LQ" && tar xf -)
    fi
    if [ "$VARIANT" = portable ]; then
        # reproduzierbar: interne FFT statt FFTW, portables C statt SSE/AVX-Dotprod
        LQOPTS="--enable-fftoverride --enable-simdoverride"
    else
        LQOPTS=""
    fi
    (cd "$LQ" && \
       { [ -f configure ] || ./bootstrap.sh; } > "$REF/logs/liquid_bootstrap$SUF.log" 2>&1 && \
       ./configure --prefix="$PREFIX" $LQOPTS \
            CPPFLAGS="-I$PREFIX/include" LDFLAGS="-L$PREFIX/lib -Wl,-rpath,$PREFIX/lib" \
            > "$REF/logs/liquid_configure$SUF.log" 2>&1 && \
       make -j"$JOBS" > "$REF/logs/liquid_make$SUF.log" 2>&1 && \
       make install >> "$REF/logs/liquid_make$SUF.log" 2>&1)
    grep -E "HAVE_FEC_H|HAVE_LIBFEC|HAVE_FFTW3_H|HAVE_LIBFFTW3F|LIQUID_FFTOVERRIDE|LIQUID_SIMDOVERRIDE|rpl_malloc" \
         "$LQ/config.h" | tee "$REF/logs/liquid_config_summary$SUF.txt"
fi

# ---------------------------------------------------------------- 5. HNAP test_mac / test_cfo_estimation
# HNAP-Quellen bleiben unverändert; alles über Flags:
#   -fcommon : phy_config.h definiert globale Variablen tentativ im Header (gcc>=10: -fno-common Default)
echo "== baue HNAP test_mac, test_cfo_estimation"
cmake -S "$HNAP" -B "$BUILD/hnap" \
      -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
      -DCMAKE_C_FLAGS="-fcommon -I$PREFIX/include" \
      -DCMAKE_EXE_LINKER_FLAGS="-L$PREFIX/lib -Wl,-rpath,$PREFIX/lib" \
      > "$REF/logs/hnap_cmake$SUF.log" 2>&1
make -C "$BUILD/hnap" -j"$JOBS" test_mac test_cfo_estimation > "$REF/logs/hnap_make$SUF.log" 2>&1
ls -la "$BUILD/hnap/test_mac" "$BUILD/hnap/test_cfo_estimation"

# ---------------------------------------------------------------- 6. Harness
if [ -f "$REF/harness/Makefile" ]; then
    echo "== baue Vektor-Harness"
    make -C "$REF/harness" HNAP="$HNAP" PREFIX="$PREFIX" OUT="$BUILD/harness" \
         > "$REF/logs/harness_make$SUF.log" 2>&1
    ls -la "$BUILD/harness/"
fi
echo "== fertig ($VARIANT)"
