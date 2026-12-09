# ng/tb/rx_slot/Makefile - Prüfstand des ganzen Empfängers des HNAP-NG-Datenschlitzes (ng/rtl/ng_rx_slot.v mit
#                          ng_ref_est, ng_wiener, ng_eq, ng_demap_ml, ng_softbuf; hnap_rx_ringbuf, hnap_rx_load,
#                          hnap_nco, hnap_fft64, hnap_cordic und hnap_divu aus fpga/rtl, unverändert)
#
# Seit C1.9 (Form 1 „Steuerbereich“) in Teilen, seit C3.8 (Formen 2 „Systemblock“ und 3 „Anfrage“) sechs; jeder unter
# 600 s, nacheinander (nie zwei zugleich); jeder Teil schreibt ergebnis.txt aus dem Zwischenstand build/zustand.json neu:
#   make teil1   Bestand K1–K6: Lint, Tafeln, Vektoren (ng/sim/schlitz_vektoren.py und eigene Fälle über
#                ng/sim/schlitz_fest.py), Verilator-Läufe im echten Zeitmaß (128 und 390/391 Takte je Abtastwert, mit
#                und ohne fremde Auftraggeber, Fehlerfälle), Zeitverträge
#   make teil2   Form 1: Tafel, Vektoren (schlitz_vektoren.py --steuer), Läufe f1_*, Dauerlauf, Fehlerfälle, Messungen;
#                dazu der Vergleich der Form-0-Läufe von Teil 1 mit dem Stand M2
#   make teil3   Mutanten des Bestands (K7)
#   make teil4   Mutanten auf den Wegen der Form 1 (F7)
#   make teil5   Formen 2 und 3 (B2–B6): Tafel, fertiger Vektorsatz ng/tb/eq_demap/vek_c3, Läufe bl_* (Raster 128 und
#                390/391, mit und ohne fremde Auftraggeber), wechsel_* (Aufträge verschiedener Form unmittelbar
#                hintereinander), Fehlerfälle, Rückstau, Takte je Auftrag
#   make teil6   Mutanten auf den Wegen der Formen 2/3 (B7)
#   make all     alle sechs Teile in einem Aufruf (über 600 s);  make kurz  = Teile 1, 2 und 5 in einem Aufruf
#                letzte Zeile NG_TB_RESULT rx_slot PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make synth   Out-of-context-Synthese und Implementierung von ng_rx_slot (Vivado 2022.2, xc7z020clg400-1, 10 ns),
#                Ergebnis im Abschnitt "Synthese" von ergebnis.txt
#   make synth_physopt   wie synth, mit phys_opt_design nach dem Platzieren (eigener Abschnitt in ergebnis.txt)
#   make clean   build/ entfernen
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/rx_slot teil1

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado
UMG    := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

.PHONY: all kurz teil1 teil2 teil3 teil4 teil5 teil6 synth synth_physopt clean

all:
	$(UMG) python3 $(HERE)/run_rx_slot.py

kurz:
	$(UMG) python3 $(HERE)/run_rx_slot.py --ohne-mutanten

teil1:
	$(UMG) python3 $(HERE)/run_rx_slot.py --teil1

teil2:
	$(UMG) python3 $(HERE)/run_rx_slot.py --teil2

teil3:
	$(UMG) python3 $(HERE)/run_rx_slot.py --teil3

teil4:
	$(UMG) python3 $(HERE)/run_rx_slot.py --teil4

teil5:
	$(UMG) python3 $(HERE)/run_rx_slot.py --teil5

teil6:
	$(UMG) python3 $(HERE)/run_rx_slot.py --teil6

synth:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_rx_slot.py --synth

synth_physopt:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_rx_slot.py --synth-physopt

clean:
	rm -rf $(HERE)/build
