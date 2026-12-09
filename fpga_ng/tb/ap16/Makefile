# tb/ap16/Makefile - Abnahme AP-16 (hnap_timebase, hnap_ptt)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap16.sh. Messwerte: build/checks.txt, build/criteria.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	bash $(HERE)/run_ap16.sh

clean:
	rm -rf $(HERE)/build
