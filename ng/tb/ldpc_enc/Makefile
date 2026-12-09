# ng/tb/ldpc_enc/Makefile - Pruefstand LDPC-Kodierer (ng/rtl/ng_ldpc_enc.v mit ng/rtl/ng_ldpc_rom.v)
#
#   make all     Lint, ROM-Pruefung, Vektoren (ng/sim/ldpc_vektoren.py), Verilator-Laeufe -> ergebnis.txt;
#                letzte Zeile NG_TB_RESULT ldpc_enc PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make synth   Out-of-context-Synthese und Implementierung (Vivado 2022.2, xc7z020clg400-1, 10 ns),
#                Ergebnis im Abschnitt "Synthese" von ergebnis.txt
#   make clean   build/ entfernen
#
# Schwere Laeufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_enc all

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all synth clean

all:
	PYTHONDONTWRITEBYTECODE=1 python3 $(HERE)/run_ldpc_enc.py

synth:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_ldpc_enc.py --synth

clean:
	rm -rf $(HERE)/build
