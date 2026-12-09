# tb/ap20/Makefile - Abnahme AP-20 (hnap_tx_coder, hnap_mapper)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap20.sh. Messwerte: build/checks.txt, build/criteria.txt,
# build/measure.txt, build/mut.txt. Parallele Simulationen: AP20_JOBS=<n> (Vorgabe nproc, hoechstens 16).

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	bash $(HERE)/run_ap20.sh

clean:
	rm -rf $(HERE)/build
