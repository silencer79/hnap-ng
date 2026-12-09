# ng/tb/tbv/Makefile - Prüfstand des T3-Dekoders (ng/rtl/ng_tbv.v, Arbeitspaket C3.6, Lauf in C3.12) mit dem
#                     Auftraggeber-Nachbild tb_tbv.v an Stelle von ng_sw_rx (Aufträge K = 36/64/34, Softbit-Antworten
#                     nach 1 … 3 Takten, Blockbits ohne Gegendruck, Folgeaufträge, Rücksetzen mitten im Auftrag)
#
# In Teilen, jeder unter 600 s, nacheinander (nie zwei zugleich); jeder Teil schreibt ergebnis.txt aus build/zustand.json
# neu (letzte Zeile NG_TB_RESULT tbv PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS über alle gelaufenen
# Teile):
#   make all        K1–K6: Lint (Verilator -Wall, iverilog -g2001 -Wall), Portliste und Konstanten, Vektorsatz
#                   (ng/tb/tbv/vek aus ng/sim/tbv_fest.py --vektoren, Arbeitspaket C3.1; fehlt er, wird er nach
#                   build/vek erzeugt), Bau, Läufe lat1, lat3, zufall, Zeit
#                   (Paketlauf: fpga_ng/tb/run_all.sh -d ng/tb tbv)
#   make mutanten1  K7, erste Hälfte der Mutanten (Lauf lat3)
#   make mutanten2  K7, zweite Hälfte
#   make trocken    Selbsttest der Python-Seite ohne Verilator (unter 30 s), letzte Zeile TROCKEN PASS|FAIL
#   make clean      build/ entfernen (der Vektorsatz vek/ bleibt)
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast); der Hauptbau läuft mit -j 4, die Mutanten zu viert
# mit je -j 1:
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tbv mutanten1

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
UMG  := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

.PHONY: all mutanten1 mutanten2 trocken clean

all:
	$(UMG) python3 $(HERE)/run_tbv.py

mutanten1:
	$(UMG) python3 $(HERE)/run_tbv.py --mutanten 1

mutanten2:
	$(UMG) python3 $(HERE)/run_tbv.py --mutanten 2

trocken:
	$(UMG) python3 $(HERE)/run_tbv.py --trocken

clean:
	rm -rf $(HERE)/build
