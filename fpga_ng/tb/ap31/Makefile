# tb/ap31/Makefile - Abnahme AP-31 (AXI-Lite-Naht: Register, IRQ, RXQ, TXMEM, USERTAB)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap31.sh. Messwerte: build/checks.txt, build/criteria.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	bash $(HERE)/run_ap31.sh

clean:
	rm -rf $(HERE)/build
