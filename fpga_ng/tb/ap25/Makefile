# tb/ap25/Makefile - Abnahme AP-25 (hnap_chest)
#
#   make all     alle Kriterien pruefen, RESULT.md neu schreiben; Exit-Code 0 nur, wenn alle
#                harten Kriterien erfuellt sind (Dauer bei 24 Kernen ca. 12 Minuten, parallel;
#                Zahl paralleler Laeufe: AP25_JOBS, Vorgabe nproc)
#   make synth   informative Out-of-context-Synthese (Vivado 2022.2) -> synth_result.txt
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap25.sh. Messwerte: build/checks.txt, build/criteria.txt, build/meas_*.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all synth clean

all:
	bash $(HERE)/run_ap25.sh

synth:
	mkdir -p $(HERE)/build/synth
	cd $(HERE)/build/synth && $(VIVADO) -mode batch -nojournal -log $(HERE)/build/synth/vivado.log \
	    -source $(HERE)/synth_ooc.tcl -tclargs $(FPGA) $(HERE)/build/synth/out >$(HERE)/build/synth/stdout.txt 2>&1
	python3 $(HERE)/ap25_report.py --synth $(HERE)/build/synth/out >$(HERE)/synth_result.txt
	cat $(HERE)/synth_result.txt

clean:
	rm -rf $(HERE)/build
