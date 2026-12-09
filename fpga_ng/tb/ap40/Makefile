# tb/ap40/Makefile - Abnahme AP-40 (hnap_core, hnap_top, Systemschleifen HDL-BS <-> HDL-UE)
#
#   make all     alle Kriterien pruefen (Lint, Kompilate, Systemlaeufe, gekreuzte Rollen, Ratenwandler-Schleife,
#                Rasterpaare, Mutanten, Gegenproben), RESULT.md neu schreiben; Exit-Code 0 nur, wenn alle harten
#                Kriterien erfuellt sind (AP40_JOBS = Zahl gleichzeitiger Simulationen, Vorgabe 20; Dauer ca. 30 min)
#   make synth   informative Out-of-context-Synthese von hnap_top (Vivado 2022.2) -> synth_result.txt
#   make clean   build/ entfernen
#
# Ablauf: run_ap40.py; Auswertung je Lauf: ap40_check.py; Protokoll: ap40_report.py.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado
PY ?= python3

.PHONY: all synth clean

all:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap40.py

synth:
	rm -rf $(HERE)/build/synth && mkdir -p $(HERE)/build/synth
	cp $(FPGA)/rtl/rom/*.hex $(HERE)/build/synth/
	cd $(HERE)/build/synth && $(VIVADO) -mode batch -nojournal -log $(HERE)/build/synth/vivado.log \
	    -source $(HERE)/synth_ooc.tcl -tclargs $(FPGA) $(HERE)/build/synth/out >$(HERE)/build/synth/stdout.txt 2>&1
	cat $(HERE)/build/synth/out/summary.txt > $(HERE)/synth_result.txt
	cat $(HERE)/synth_result.txt

clean:
	rm -rf $(HERE)/build
