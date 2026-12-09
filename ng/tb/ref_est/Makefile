# ng/tb/ref_est/Makefile - Prüfstand Referenzschätzer und Kanalfilter des HNAP-NG-Empfängers
#                          (ng/rtl/ng_ref_est.v, ng/rtl/ng_wiener.v; hnap_rx_ringbuf, hnap_rx_load, hnap_nco,
#                          hnap_fft64 und hnap_cordic aus fpga/rtl, unverändert)
#
#   make all     Lint, Tafeln, Vektoren (ng/sim/schlitz_vektoren.py), Verilator-Läufe, Zeiten, Mutanten -> ergebnis.txt;
#                letzte Zeile NG_TB_RESULT ref_est PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make synth   Out-of-context-Synthese und Implementierung je Modul (Vivado 2022.2, xc7z020clg400-1, 10 ns),
#                Ergebnis im Abschnitt "Synthese" von ergebnis.txt
#   make clean   build/ entfernen
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ref_est all

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all synth clean

all:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_ref_est.py

synth:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_ref_est.py --synth

clean:
	rm -rf $(HERE)/build
