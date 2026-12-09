# ng/tb/rx_slot/Makefile - Prüfstand des ganzen Empfängers des HNAP-NG-Datenschlitzes (ng/rtl/ng_rx_slot.v mit
#                          ng_ref_est, ng_wiener, ng_eq, ng_demap_ml, ng_softbuf; hnap_rx_ringbuf, hnap_rx_load,
#                          hnap_nco, hnap_fft64, hnap_cordic und hnap_divu aus fpga/rtl, unverändert)
#
#   make all     Lint, Tafeln, Vektoren (ng/sim/schlitz_vektoren.py und eigene Fälle über ng/sim/schlitz_fest.py),
#                Verilator-Läufe im echten Zeitmaß (128 und 390/391 Takte je Abtastwert, mit und ohne fremde
#                Auftraggeber, Fehlerfälle), Zeitverträge, Mutanten -> ergebnis.txt;
#                letzte Zeile NG_TB_RESULT rx_slot PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make kurz    wie all, ohne die Mutanten (K7)
#   make synth   Out-of-context-Synthese und Implementierung von ng_rx_slot (Vivado 2022.2, xc7z020clg400-1, 10 ns),
#                Ergebnis im Abschnitt "Synthese" von ergebnis.txt
#   make synth_physopt   wie synth, mit phys_opt_design nach dem Platzieren (eigener Abschnitt in ergebnis.txt)
#   make clean   build/ entfernen
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/rx_slot all

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all kurz synth synth_physopt clean

all:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_rx_slot.py

kurz:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_rx_slot.py --ohne-mutanten

synth:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_rx_slot.py --synth

synth_physopt:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_rx_slot.py --synth-physopt

clean:
	rm -rf $(HERE)/build
