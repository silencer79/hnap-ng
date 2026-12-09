# ng/tb/spitze/Makefile - Prüfstand der Spitzenbegrenzung ng/rtl/ng_spitze.v (Stand C4q) gegen ng/sim/spitze_fest.py
#
#   make all    K1 Lint, K2 Kern-ROM, K3 Bau (vier Übersetzer) und Lauf; schreibt ergebnis.txt (letzte Zeile
#               NG_TB_RESULT spitze PASS|FAIL checks=<n> failed=<m>), Exit 0 nur bei PASS
#   make clean  build/ entfernen

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
UMG  := PYTHONDONTWRITEBYTECODE=1

.PHONY: all clean

all:
	$(UMG) python3 $(HERE)/run_spitze.py

clean:
	rm -rf $(HERE)/build
