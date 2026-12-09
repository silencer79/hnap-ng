# tb/ap24/Makefile - Abnahme AP-24 (hnap_sync)
#
#   make all     alle Kriterien pruefen, RESULT.md neu schreiben; Exit-Code 0 nur, wenn alle
#                harten Kriterien erfuellt sind (Dauer: einige Minuten; AP24_JOBS = Zahl
#                gleichzeitiger Prozesse, Vorgabe 20)
#   make synth   informative Out-of-context-Synthese (Vivado 2022.2) -> synth_result.txt
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap24.sh. Messwerte: build/checks.txt, build/summary.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all synth clean

all:
	bash $(HERE)/run_ap24.sh

synth:
	mkdir -p $(HERE)/build/synth
	cp $(FPGA)/rtl/rom/s0_sign.hex $(FPGA)/rtl/rom/s1_sign.hex $(FPGA)/rtl/rom/s0_weight.hex $(HERE)/build/synth/
	cd $(HERE)/build/synth && $(VIVADO) -mode batch -nojournal -log $(HERE)/build/synth/vivado.log \
	    -source $(HERE)/synth_ooc.tcl -tclargs $(FPGA) $(HERE)/build/synth/out >$(HERE)/build/synth/stdout.txt 2>&1
	cd $(HERE)/build/synth/out && for f in *_summary.txt; do echo "[$${f%_summary.txt}]"; cat $$f; done >$(HERE)/synth_result.txt
	cat $(HERE)/synth_result.txt

clean:
	rm -rf $(HERE)/build
