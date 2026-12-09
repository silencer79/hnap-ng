# ng/tb/m1/Makefile - Generalprobe für den Funkversuch M1 (ng/fpga/einbau_plan.md §4 A5): zwei Kerne ng_core
#                     (Basisstation, Endgerät) mit der PS-Software fpga_ng/sw, Offline-Dekoder ng/sim/m1_auswertung.py
#
#   make all     Lint, Bau, Läufe (Prüfmuster Stufe 0/2/7/10/14, 390/391 Takte, Rauschen, Frequenzsprung, UL),
#                Offline-Dekoder mit Kanal, Rechnungen zur S0-Suche und Nachführung, Mutanten -> ergebnis.txt;
#                letzte Zeile NG_TB_RESULT m1 PASS|FAIL checks=<n> failed=<m>; Exit 0 nur bei PASS (etwa 15 min)
#   make teil1 … teil4   dasselbe in vier Schritten, jeder unter 600 s (nacheinander; Stand M2: mit dem NG-Empfang
#                im Kern brauchen die 13 Simulationen zusammen 535 s): 1 = Lint, Bau, die ersten 7 Läufe; 2 = die
#                übrigen Läufe und die Auswertung aller; 3 = Rechnungen K7/K8; 4 = Mutanten, ergebnis.txt, Aufräumen
#   make clean   build/ entfernen
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/m1 teil1   (dann teil2, teil3, teil4)
# Parallelität: Verilator-Bau mit 4 Compilern, höchstens 4 Simulationen bzw. Python-Prozesse nebeneinander.
# C2.4: anderer Stand der ng_*-Module mit NG_RTL=<dir> bei jedem Schritt (Vorgabe ng/rtl; z. B. <hnap>/ng/stand/c1b_rtl);
#   Kompilate, Läufe und Zwischenstand liegen dann in build_<Name des Verzeichnisses>, siehe Kopf von run_m1.py.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
export NG_RTL
PY   := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_m1.py

.PHONY: all teil1 teil2 teil3 teil4 clean

all:
	$(PY)

teil1:
	$(PY) --teil 1

teil2:
	$(PY) --teil 2

teil3:
	$(PY) --teil 3

teil4:
	$(PY) --teil 4

clean:
	rm -rf $(HERE)/build
