# tb/ap30/Makefile - Abnahme AP-30 (hnap_afifo, hnap_rate_rx, hnap_rate_tx)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap30.sh. Messwerte: build/checks.txt, build/criteria.txt,
# build/*.rpt, build/*.meas. Parallele Simulationen: AP30_JOBS (Standard 12).

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	bash $(HERE)/run_ap30.sh

clean:
	rm -rf $(HERE)/build
