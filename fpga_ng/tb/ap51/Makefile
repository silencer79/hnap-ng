# tb/ap51/Makefile - Abnahme AP-51 (hnapctl: ADI-Kernregister nach tetra_hal_trx_kerne, adi-dump, Gesundheitsgatter,
# rf mit Rücklesen, fpga0-/ID-Gatter, SLVERR-Schutz)
#
#   make all     baut die Prüfprogramme (gcc -std=gnu11 -Wall -Wextra -Werror), hnapctl nativ wie sw/Makefile:64 und
#                für ARM wie tb/ap50/run_ap50.py:93-95/111-113 (nur in build/), fährt T1–T10 und die Mutanten M1–M11
#                aus dem Plan sowie M12–M19 aus der Nacharbeit und M20–M24 aus der Nachschärfung (run_ap51.py).
#                Protokoll build/protokoll.md, build/summary.json; Exit 0 nur, wenn alle Prüfungen
#                erfüllt sind. Kein Gerät, kein /dev/mem, kein Netz, kein schwerer Lauf. Braucht strace (Prüfung
#                t5_strace_open_o_rdwr_o_sync_mmap_wie_aufgabe_4_10 scheitert ohne strace).
#   make clean   build/ entfernen
# Der AP-50-Neulauf (Kriterium K11) gehört nicht hierher: scratch/korrektur/overlay.sh scratch/ap51 … und
# scratch/korrektur/ap50_lauf.sh scratch/ap51 (KORREKTURPLAN.md "## AP-51" Aufgabe 14).
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PY ?= python3

.PHONY: all clean
all:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap51.py

clean:
	rm -rf $(HERE)/build
