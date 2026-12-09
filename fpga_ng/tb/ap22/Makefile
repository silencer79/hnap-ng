# tb/ap22/Makefile - Abnahme AP-22 (hnap_tx_ctl, hnap_tx_top: Sendekette komplett, BS und UE)
#
#   make all     alle Kriterien pruefen, RESULT.md neu schreiben; Exit-Code 0 nur, wenn alle Einzelpruefungen
#                bestehen (Verilator, Icarus, python3, C-Empfaenger ref/build/harness/hnap_vecdump)
#   make synth   informative Out-of-context-Synthese von hnap_tx_top (Vivado 2022.2) -> synth_result.txt
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap22.py. Messwerte: build/checks.txt, RESULT.md.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado
S := $(HERE)/build_synth

.PHONY: all synth clean

all:
	PYTHONDONTWRITEBYTECODE=1 python3 $(HERE)/run_ap22.py

synth:
	rm -rf $(S) && mkdir -p $(S)
	cd $(S) && $(VIVADO) -mode batch -nojournal -log $(S)/vivado.log -source $(HERE)/synth_ooc.tcl \
	    -tclargs $(FPGA) $(S) >$(S)/stdout.txt 2>&1
	cp $(S)/summary.txt $(HERE)/synth_result.txt
	cat $(HERE)/synth_result.txt

clean:
	rm -rf $(HERE)/build $(S)
