# tb/ap01/Makefile - Abnahme AP-01 (ROM- und Tabellengeneratoren)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make roms    rtl/rom/ neu erzeugen (tools/gen_roms.py)
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap01.sh, check_roms.py. Messwerte: build/criteria.txt, build/check_roms.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)

.PHONY: all roms clean

all:
	bash $(HERE)/run_ap01.sh

roms:
	python3 $(FPGA)/tools/gen_roms.py -o $(FPGA)/rtl/rom

clean:
	rm -rf $(HERE)/build
