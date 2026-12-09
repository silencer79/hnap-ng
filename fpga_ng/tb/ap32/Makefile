# tb/ap32/Makefile - Abnahme AP-32 (Debug- und Pruefinfrastruktur: hnap_dbg, hnap_dbg_ring, hnap_loop,
# hnap_trace, hnap_fec_job)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle erfuellt sind
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap32.sh. Messwerte: build/checks.txt, build/criteria.txt,
# build/info.txt. Dauer etwa 10 min (24 Kerne; Vivado-Synthese laeuft nebenher).

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	bash $(HERE)/run_ap32.sh

clean:
	rm -rf $(HERE)/build
