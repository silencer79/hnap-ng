# tb/ap50/Makefile - Abnahme AP-50 (PS-Software und Kosimulation)
#
#   make all     alle Kriterien pruefen: Vorpruefungen, Bau der PS-Software (nativ, MAC-Patch, liquid statisch, ARM),
#                Kopfdateien, Einzelpruefungen, Bezugslaeufe der C-Referenz, Kosimulation (hnap_top als Geraet gegen
#                zweites Modell bzw. unveraenderte C-Referenz), Software-Mutanten, Gegenproben; schreibt RESULT.md.
#                Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind. AP50_JOBS = gleichzeitige Simulationen
#                (Vorgabe 20); Dauer ca. 20 min.
#   make lint    tb_ap50.v mit iverilog, verilator, xvlog (tools/lint.sh)
#   make clean   build/ entfernen
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
PY ?= python3

.PHONY: all lint clean
all:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap50.py

lint:
	cd $(FPGA) && tools/lint.sh --tb -t tb_ap50 -y rtl tb/ap50/tb_ap50.v

clean:
	rm -rf $(HERE)/build
