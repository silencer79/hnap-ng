# tb/ap27/Makefile - Abnahme AP-27 (Empfangskette UE: hnap_rx_top, hnap_slotctl)
#
#   make all     alle Kriterien pruefen, RESULT.md neu schreiben; Exit-Code 0 nur, wenn alle harten
#                Kriterien erfuellt sind (Dauer unter Last ca. 20-30 min; AP27_JOBS = Zahl gleichzeitiger
#                Prozesse, Vorgabe 16). Die PER-Saetze erzeugt ref/gen_vectors_ext.sh per nach build/per.
#   make quick   ohne PER-Saetze und Mutanten (Entwicklung; kein RESULT.md, K6 dann nicht erfuellt)
#   make synth   informative Out-of-context-Synthese (Vivado 2022.2) -> synth_result.txt
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap27.py. Messwerte: build/summary.json, build/results.json.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado
PY ?= python3

.PHONY: all quick synth clean

all:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap27.py

quick:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap27.py --quick

synth:
	mkdir -p $(HERE)/build/synth
	cp $(FPGA)/rtl/rom/*.hex $(HERE)/build/synth/
	cd $(HERE)/build/synth && $(VIVADO) -mode batch -nojournal -log $(HERE)/build/synth/vivado.log \
	    -source $(HERE)/synth_ooc.tcl -tclargs $(FPGA) $(HERE)/build/synth/out >$(HERE)/build/synth/stdout.txt 2>&1
	cat $(HERE)/build/synth/out/hnap_rx_top_summary.txt > $(HERE)/synth_result.txt
	cat $(HERE)/synth_result.txt

clean:
	rm -rf $(HERE)/build
