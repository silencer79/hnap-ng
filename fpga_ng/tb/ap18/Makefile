# tb/ap18/Makefile - Abnahme AP-18 (hnap_demap_soft: Soft-Demapper QPSK/16/64/256-QAM)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap18.sh. Messwerte: build/checks.txt, build/criteria.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	bash $(HERE)/run_ap18.sh

clean:
	rm -rf $(HERE)/build
