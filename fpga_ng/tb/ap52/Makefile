# tb/ap52/Makefile - Abnahme AP-52 (Funkfaden, gain_control_mode einmal, TX2 nie, ein ADI-Codepfad, Taktwaechter C6)
#
#   make all     nur unter der Sperre aufrufen:
#                flock /home/kevin/claude-ralph/hnap/fpga/scratch/korrektur/schwer.lock make -C tb/ap52 all
#                prueft K1-K12 (R1a, R1b, R2-R10) und die Ergaenzungen (B, R11, G, dazu die E-Pruefungen der
#                Nachschaerfung 2026-11-25 in R2/R3/R4/R7 und die Mutanten M11-M14) mit run_ap52.py; schreibt
#                build/summary.json, build/protokoll.md und RESULT.md. Exit 0 nur, wenn alle harten Pruefungen erfuellt
#                sind. Ohne die Sperre (kein Vorfahr haelt schwer.lock) endet der Lauf sofort mit Exit 2.
#                R10 legt die Overlay-Kopie scratch/ap52 an (overlay.sh, ~750 MB) und baut darin sw/ nativ und fuer ARM.
#   make clean   build/ entfernen (scratch/ap52 bleibt)
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PY ?= python3

.PHONY: all clean
all:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap52.py

clean:
	rm -rf $(HERE)/build
