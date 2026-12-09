# ng/tb/eq_demap/Makefile - Prüfstand Entzerrer, Demapper und Softwertpuffer des HNAP-NG-Empfängers
#                           (ng/rtl/ng_eq.v, ng/rtl/ng_demap_ml.v, ng/rtl/ng_softbuf.v; hnap_cordic und hnap_divu aus
#                           fpga/rtl, unverändert)
#
#   make all              Lint, Tafeln, Vektoren (ng/sim/schlitz_vektoren.py), Verilator-Läufe, Zeiten -> ergebnis.txt;
#                         seit C1.9 dazu Form 1 „Steuerbereich“ (Tafel schlitz_form.hex, Vektoren schlitz_vektoren.py
#                         --steuer und Zusatzfälle, Läufe f1_real, f1_dicht, misch_dicht) und der Vergleich der
#                         Form-0-Läufe mit dem Stand M2; seit C3.8 dazu die Formen 2 „Systemblock“ und 3 „Anfrage“
#                         (fertiger Vektorsatz vek_c3 und Zusatzfälle, Läufe bl_real, bl_dicht, form_misch); C1.9 maß
#                         rund 45 s, mit den drei neuen Läufen etwas mehr (nicht gemessen);
#                         letzte Zeile NG_TB_RESULT eq_demap PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make mutanten         nur die Mutanten (K7 Bestand, F7 Form 1, B7 Formen 2/3), Ergebnis in ergebnis.txt; C1.9 maß
#                         rund 200 s für K7 und F7 (34 Mutanten), B7 bringt 18 Mutanten dazu (geschätzt rund 110 s)
#   make mutanten_c3      nur die Mutanten B7 der Formen 2/3; die Ergebnisse von K7 und F7 bleiben stehen
#   make mutanten_k, mutanten_f1   nur K7 bzw. nur F7 (seit C3.12: die Mutanten in drei Teilen mutanten_k,
#                         mutanten_f1, mutanten_c3 nacheinander, jeder weit unter 600 s; die übrigen Gruppen bleiben
#                         aus dem Zwischenstand build/zustand.json stehen)
#   make synth MODUL=ng_eq   Out-of-context-Synthese und Implementierung eines Moduls (Vivado 2022.2,
#                         xc7z020clg400-1, 10 ns); MODUL = ng_eq, ng_demap_ml oder ng_softbuf
#   make clean            build/ entfernen (der Vektorsatz vek_c3 liegt daneben und bleibt)
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast), nacheinander:
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap all
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap mutanten

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado
MODUL  ?= ng_eq

.PHONY: all mutanten mutanten_k mutanten_f1 mutanten_c3 synth clean

all:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_eq_demap.py

mutanten:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_eq_demap.py --mutanten

mutanten_k:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_eq_demap.py --mutanten --nur-k

mutanten_f1:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_eq_demap.py --mutanten --nur-f1

mutanten_c3:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_eq_demap.py --mutanten --nur-fb

synth:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_eq_demap.py --synth $(MODUL)

clean:
	rm -rf $(HERE)/build
