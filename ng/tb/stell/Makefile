# ng/tb/stell/Makefile - Prüfstand des Stellwerks ng/rtl/ng_stell.v (HNAP-NG C4.6) am echten
#                      hnap_timebase und hnap_ptt (c4_naht.md §2.6, §5.3)
#
#   make all    K1 Lint, K2 Bau (-j 4) und Lauf der Testbench; schreibt ergebnis.txt (letzte Zeile
#               NG_TB_RESULT stell PASS|FAIL checks=<n> failed=<m>), Exit 0 nur bei PASS
#               (Paketlauf: fpga_ng/tb/run_all.sh -d ng/tb stell)
#   make clean  build/ entfernen

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
UMG  := PYTHONDONTWRITEBYTECODE=1

.PHONY: all clean

all:
	$(UMG) python3 $(HERE)/run_stell.py

clean:
	rm -rf $(HERE)/build
