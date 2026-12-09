# ng/tb/ctx_ram/Makefile - Prüfstand des Kontextspeichers ng/rtl/ng_ctx_ram.v (HNAP-NG C4.6) an einem
#                         Verhaltensmodell des Kontextanschlusses von ng_rx_slot (c4_naht.md §3.5, §3.6)
#
#   make all    K1 Lint, K2 Bau (-j 4) und Lauf der Testbench; schreibt ergebnis.txt (letzte Zeile
#               NG_TB_RESULT ctx_ram PASS|FAIL checks=<n> failed=<m>), Exit 0 nur bei PASS
#               (Paketlauf: fpga_ng/tb/run_all.sh -d ng/tb ctx_ram)
#   make clean  build/ entfernen

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
UMG  := PYTHONDONTWRITEBYTECODE=1

.PHONY: all clean

all:
	$(UMG) python3 $(HERE)/run_ctx_ram.py

clean:
	rm -rf $(HERE)/build
