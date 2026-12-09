# tb/aph1/Makefile - Abnahme AP-H1 (Erweiterung des Referenz-Harness)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_aph1.sh. Messwerte: build/criteria.txt, build/selftest.log.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	bash $(HERE)/run_aph1.sh

clean:
	rm -rf $(HERE)/build
