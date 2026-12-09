# ng/tb/eq_demap/Makefile - Prüfstand Entzerrer, Demapper und Softwertpuffer des HNAP-NG-Empfängers
#                           (ng/rtl/ng_eq.v, ng/rtl/ng_demap_ml.v, ng/rtl/ng_softbuf.v; hnap_cordic und hnap_divu aus
#                           fpga/rtl, unverändert)
#
#   make all              Lint, Tafeln, Vektoren (ng/sim/schlitz_vektoren.py), Verilator-Läufe, Zeiten -> ergebnis.txt;
#                         letzte Zeile NG_TB_RESULT eq_demap PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make mutanten         nur die Mutanten (K7), Ergebnis in ergebnis.txt
#   make synth MODUL=ng_eq   Out-of-context-Synthese und Implementierung eines Moduls (Vivado 2022.2,
#                         xc7z020clg400-1, 10 ns); MODUL = ng_eq, ng_demap_ml oder ng_softbuf
#   make clean            build/ entfernen
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap all

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado
MODUL  ?= ng_eq

.PHONY: all mutanten synth clean

all:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_eq_demap.py

mutanten:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_eq_demap.py --mutanten

synth:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_eq_demap.py --synth $(MODUL)

clean:
	rm -rf $(HERE)/build
