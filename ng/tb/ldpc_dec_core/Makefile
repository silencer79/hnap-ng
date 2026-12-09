# ng/tb/ldpc_dec_core/Makefile - Prüfstand LDPC-Decoderkern (ng/rtl/ng_ldpc_dec_core.v mit ng_ldpc_dec_spur.v,
# ng_ldpc_dec_vz.v, ng_ldpc_dec_ram.v und ng_ldpc_rom.v) gegen das Festkommamodell ng/sim/ldpc_fest.py
#
#   make all       Lint, Grenzen, Vektoren (ng/sim/ldpc_vektoren.py + Zusatzblöcke), Verilator-Läufe -> ergebnis.txt;
#                  letzte Zeile NG_TB_RESULT ldpc_dec_core PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make mutanten  veränderte Kerne müssen als FAIL erkannt werden; Abschnitt "Mutanten" von ergebnis.txt
#   make icarus    derselbe Prüfstand mit Icarus Verilog (kleine Blockliste); Abschnitt "Icarus" von ergebnis.txt
#   make synth     Out-of-context-Synthese und Implementierung (Vivado 2022.2, xc7z020clg400-1, 10 ns);
#                  Abschnitt "Synthese" von ergebnis.txt
#   make clean     build/ entfernen
#
# Schwere Läufe nur in der Slice und nacheinander starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec_core all

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all mutanten icarus synth clean

all:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_ldpc_dec_core.py

mutanten:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_ldpc_dec_core.py --mutanten

icarus:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_ldpc_dec_core.py --icarus

synth:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_ldpc_dec_core.py --synth

clean:
	rm -rf $(HERE)/build
