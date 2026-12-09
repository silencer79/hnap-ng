# tb/ap15/Makefile - Abnahme AP-15 (hnap_cordic, hnap_divu)
#
#   make all     alle Kriterien pruefen, RESULT.md neu schreiben; Exit-Code 0 nur, wenn alle
#                harten Kriterien erfuellt sind (Dauer: einige Minuten, Simulationen parallel)
#   make synth   informative Out-of-context-Synthese (Vivado 2022.2) -> synth_result.txt
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap15.sh. Messwerte: build/checks.txt, build/criteria.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all synth clean

all:
	bash $(HERE)/run_ap15.sh

synth:
	mkdir -p $(HERE)/build/synth
	cd $(HERE)/build/synth && $(VIVADO) -mode batch -nojournal -log $(HERE)/build/synth/vivado.log \
	    -source $(HERE)/synth_ooc.tcl -tclargs $(FPGA) $(HERE)/build/synth/out >$(HERE)/build/synth/stdout.txt 2>&1
	cd $(HERE)/build/synth/out && for f in *_summary.txt; do echo "[$${f%_summary.txt}]"; cat $$f; done >$(HERE)/synth_result.txt
	cat $(HERE)/synth_result.txt

clean:
	rm -rf $(HERE)/build
