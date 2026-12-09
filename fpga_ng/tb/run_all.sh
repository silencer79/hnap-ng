#!/usr/bin/env bash
# run_all.sh - faehrt "make all" in jedem Paketverzeichnis (PLAN §1, D08 §8.9)
#
#   tb/run_all.sh [-d TBROOT] [paket ...]
#
# Ohne Paketnamen: alle Unterverzeichnisse von TBROOT (Standard: Verzeichnis dieses
# Skripts) mit einem Makefile, alphabetisch; "common" ist kein Paket.
# Bewertet wird ausschliesslich der Exit-Code von "make -C <paket> all" (keine Textsuche).
# Ein genanntes Paket ohne Makefile zaehlt als fehlgeschlagen.
# Ausgabe: je Paket eine Zeile "HNAP_RUN <paket> PASS|FAIL rc=<n>", zuletzt
# "HNAP_RUN_ALL failed=<n> of <m>". Die Ausgabe jedes Pakets steht in
# $HNAP_RUN_LOGDIR/<paket>.log (Standard: TBROOT/.run_all/).
# HNAP_TB_TIMEOUT=<sekunden> begrenzt die Laufzeit je Paket (0/leer = unbegrenzt).
#
# Exit-Code = Zahl der fehlgeschlagenen Pakete (hoechstens 254); 255 bei Aufruffehler
# oder wenn kein Paket gefunden wurde.
set -u

# Speichergrenze (seit 2026-11-26): Alle Paketläufe laufen in der cgroup hnap.slice mit harter Obergrenze. Wird ein
# Lauf zu groß, beendet der Kernel Prozesse DIESES Laufs (Exit 137) – nicht die VM und nicht die steuernde Sitzung.
# Anlass: Absturz der VM am 2026-11-26 02:22 beim Start der AP-40-Mutantenphase (12 Builds × -j 16).
# HNAP_MEM_HIGH/HNAP_MEM_MAX ändern die Grenzen, HNAP_OHNE_GRENZE=1 schaltet sie ab (nur bewusst). Ohne
# systemd-Benutzersitzung läuft das Skript unbegrenzt weiter und meldet das auf stderr.
if [ -z "${HNAP_OHNE_GRENZE:-}" ] && ! grep -q '/hnap\.slice/' /proc/self/cgroup 2>/dev/null; then
    # Grenze 9 GB (seit 2026-11-28: VM nur noch 15,2 GB im Gast; davor 18 GB bei 24,4 GB), fest auch in
    # ~/.config/systemd/user/hnap.slice (gilt damit direkt nach einem Neustart).
    # Herkunft: Volltest am 2026-11-26 11:27 mit der auf 25000 MB verkleinerten VM – bis 18 GB Last kein Auslagern und
    # kein Speicherdruck, bei 20 GB wird es eng. Der PC hat nur 32 GB – den Wert nicht hochsetzen.
    # Kein MemoryHigh: an dieser Schwelle drosselt der Kernel einen Lauf bis zum Stillstand, statt ihn zu beenden
    # (gemessen mit 6G/8G: 2,5 min Hänger bei 6,5 GB, kein Exit 137).
    if systemctl --user set-property --runtime hnap.slice "MemoryHigh=${HNAP_MEM_HIGH:-infinity}" \
            "MemoryMax=${HNAP_MEM_MAX:-9G}" MemorySwapMax=0 >/dev/null 2>&1; then
        exec systemd-run --user --scope --quiet --collect --slice=hnap.slice -- bash "$0" "$@"
    fi
    echo "run_all.sh: WARNUNG: hnap.slice nicht einrichtbar - Lauf ohne Speichergrenze" >&2
fi

root=$(cd "$(dirname "$0")" && pwd)
while [ $# -gt 0 ]; do
    case "$1" in
        -d) [ $# -ge 2 ] || { echo "run_all.sh: -d braucht ein Argument" >&2; exit 255; }
            root=$(cd "$2" 2>/dev/null && pwd) || { echo "run_all.sh: kein Verzeichnis: $2" >&2; exit 255; }
            shift 2 ;;
        -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
        -*) echo "run_all.sh: unbekannte Option $1" >&2; exit 255 ;;
        *)  break ;;
    esac
done

pkgs=()
if [ $# -gt 0 ]; then
    pkgs=("$@")
else
    for mk in "$root"/*/Makefile; do
        [ -f "$mk" ] || continue
        name=$(basename "$(dirname "$mk")")
        [ "$name" = common ] && continue
        pkgs+=("$name")
    done
fi
if [ ${#pkgs[@]} -eq 0 ]; then
    echo "run_all.sh: kein Paket unter $root gefunden" >&2
    exit 255
fi

logdir=${HNAP_RUN_LOGDIR:-$root/.run_all}
mkdir -p "$logdir" || exit 255
tmo=${HNAP_TB_TIMEOUT:-0}

failed=0
total=0
for p in "${pkgs[@]}"; do
    total=$((total + 1))
    log="$logdir/$p.log"
    if [ ! -f "$root/$p/Makefile" ]; then
        echo "kein Makefile in $root/$p" >"$log"
        rc=127
    elif [ -n "$tmo" ] && [ "$tmo" != 0 ]; then
        timeout "$tmo" make -C "$root/$p" all >"$log" 2>&1
        rc=$?
    else
        make -C "$root/$p" all >"$log" 2>&1
        rc=$?
    fi
    if [ $rc -eq 0 ]; then
        echo "HNAP_RUN $p PASS rc=0"
    else
        echo "HNAP_RUN $p FAIL rc=$rc"
        failed=$((failed + 1))
    fi
done
echo "HNAP_RUN_ALL failed=$failed of $total"
[ $failed -gt 254 ] && failed=254
exit $failed
