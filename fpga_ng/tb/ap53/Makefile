# tb/ap53/Makefile - Abnahme AP-53 (statischer ARM-Bau der PS-Programme: make -C sw arm-static)
#
#   make all     prüft K1–K7 und die Ergänzungen Z mit run_ap53.py: baut sw/build/arm_static neu (make -B), prüft die
#                vier Programme (file, readelf mit LC_ALL=C, nm, DWARF), die Gegenproben (ohne -static, fremder und
#                Attrappen-Compiler, Makefile-Mutanten; Ausgaben nur unter tb/ap53/build), die statische Wirts-
#                prüfung von sw/pl_fs_shim.c, rtl/ gegen sha_quellen_nach.txt und das native Bauen in der eigenen
#                Overlay-Kopie /home/kevin/claude-ralph/hnap/fpga/scratch/ap53/k6 (overlay.sh, ~720 MB).
#                Seit der Nachschärfung 2026-11-25 auch die Planaufgaben 2–5 als Befehle (make -n, Reihenfolge im Lauf,
#                Bau mit PATCHED=1 … bytegleich, liquid-Objekte armv7-a) mit Selbsttests für die Mutanten B, C, D, E, H.
#                Protokoll build/protokoll.md, build/summary.json; Exit 0 nur, wenn alle harten Prüfungen erfüllt sind.
#                Kein Gerät, kein Netz, kein schwerer Lauf, kein natives Bauen im geprüften Baum.
#   make k8      bewertet den AP-50-Vollauf aus scratch/ap53/lauf_ap50.sh (K8) und dessen native Bauten in
#                scratch/ap53/tree (K6 im Wortlaut); startet keinen Lauf. Protokoll build/protokoll_k8.md.
#   make clean   build/ entfernen (sw/build/arm_static und scratch/ap53 bleiben)
# Der AP-50-Vollauf selbst gehört nicht in "all" (KORREKTURPLAN.md "## AP-53" Aufgabe 8):
#   scratch/ap53/lauf_ap50.sh  (overlay.sh scratch/ap53 …, make -C scratch/ap53/tree/sw -B …, ap50_lauf.sh scratch/ap53)
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PY ?= python3

.PHONY: all k8 clean
all:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap53.py

k8:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap53.py --k8

clean:
	rm -rf $(HERE)/build
