# ng/tb/tx_slot/Makefile - Pruefstand Sender des Datenschlitzes (ng/rtl/ng_tx_slot.v mit ng_mapper, ng_cellmap,
#                          ng_ofdm_tx, ng_txlp; hnap_fft64 und hnap_rate_tx aus fpga/rtl, unveraendert)
#
#   make all     Lint, ROM-Pruefung, Vektoren (ng/sim/schlitz_vektoren.py), Verilator-Laeufe, Mutanten -> ergebnis.txt;
#                letzte Zeile NG_TB_RESULT tx_slot PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make synth   Out-of-context-Synthese und Implementierung (Vivado 2022.2, xc7z020clg400-1, 10 ns),
#                Ergebnis im Abschnitt "Synthese" von ergebnis.txt
#   make clean   build/ entfernen
#
# Schwere Laeufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tx_slot all

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all synth clean

all:
	PYTHONDONTWRITEBYTECODE=1 python3 $(HERE)/run_tx_slot.py

synth:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_tx_slot.py --synth

clean:
	rm -rf $(HERE)/build
