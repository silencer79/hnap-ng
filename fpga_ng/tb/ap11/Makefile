# tb/ap11/Makefile - Abnahme AP-11 (hnap_conv_enc: K = 7, Punktierung 3/4, Tail, Auffuellung)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap11.sh. Messwerte: build/checks.txt, build/criteria.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	bash $(HERE)/run_ap11.sh

clean:
	rm -rf $(HERE)/build
