# tb/ap12/Makefile - Abnahme AP-12 (hnap_ilv_rom: Interleaver-Vorwaertstabelle, 2 Leseports)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap12.sh. Messwerte: build/checks.txt, build/criteria.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	bash $(HERE)/run_ap12.sh

clean:
	rm -rf $(HERE)/build
