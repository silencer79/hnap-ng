# tb/ap21/Makefile - Abnahme AP-21 (hnap_ofdm_tx, hnap_preamble_rom)
#
#   make all     alle Kriterien pruefen, RESULT.md neu schreiben; Exit-Code 0 nur, wenn alle
#                Einzelpruefungen bestehen (Simulationen parallel; Verilator, Icarus, gcc, python3)
#   make synth   informative Out-of-context-Synthese (Vivado 2022.2) -> synth_result.txt
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap21.py. Messwerte: build/checks.txt, build/criteria.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado
S := $(HERE)/build_synth

.PHONY: all synth clean

all:
	PYTHONDONTWRITEBYTECODE=1 python3 $(HERE)/run_ap21.py

synth:
	rm -rf $(S) && mkdir -p $(S)
	cd $(S) && $(VIVADO) -mode batch -nojournal -log $(S)/vivado.log -source $(HERE)/synth_ooc.tcl \
	    -tclargs $(FPGA) $(S) >$(S)/stdout.txt 2>&1
	cp $(S)/summary.txt $(HERE)/synth_result.txt
	cat $(HERE)/synth_result.txt

clean:
	rm -rf $(HERE)/build $(S)
