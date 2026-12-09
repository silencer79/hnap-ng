# ng/tb/ton/Makefile - Prüfstand der Tonerkennung der Basisstation (ng/rtl/ng_ton_det.v, Arbeitspaket C2.10, Lauf in
#                     C2.14) am echten hnap_rx_ringbuf, hnap_rx_load (mit hnap_nco) und hnap_fft64 (fpga_ng/rtl,
#                     unverändert) über den Arbiter für fremde Auftraggeber aus ng/rtl/ng_rx_slot.v, mit einem zweiten
#                     Auftraggeber am Lader und mit ng/rtl/ng_rxq_pack.v (Paket Typ 8)
#
# In Teilen, jeder unter 600 s, nacheinander (nie zwei zugleich); jeder Teil schreibt ergebnis.txt aus build/zustand.json
# neu (letzte Zeile NG_TB_RESULT ton PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS über alle gelaufenen
# Teile):
#   make all        K1–K6: Lint, Tafeln, Vektorsatz (ng/tb/ton/vek aus ng/sim/ton_fest.py --vektoren, Arbeitspaket C2.2;
#                   fehlt er, wird er nach build/vek erzeugt), Bau, Läufe real_128, real_390, stoer_128, Zeit
#                   (Paketlauf: fpga_ng/tb/run_all.sh -d ng/tb ton);
#                   danach K8 (C3.25): Tontafel 4 und Ring nach Regel 2 – schlitz_ton4.hex, Vektorsatz ng/tb/ton/vek4
#                   (ng/sim/ton_fest.py --vektoren ORDNER --c3; fehlt er, wird er nach build/vek4 erzeugt), zweiter Bau
#                   mit TON_FILE = schlitz_ton4.hex und REGEL = 2, Läufe c3_128, c3_390, c3_stoer
#   make mutanten1  K7, erste Hälfte der Mutanten
#   make mutanten2  K7, zweite Hälfte
#   make mutanten3  K9 (C3.25): Mutanten der Regel 2 und die falsche Tontafel, Lauf c3_128
#   make trocken    Selbsttest der Python-Seite ohne Verilator (unter 10 s), letzte Zeile TROCKEN PASS|FAIL
#   make clean      build/ entfernen (die Vektorsätze vek/ und vek4/ bleiben)
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast); die Hauptbauten laufen nacheinander mit -j 4, die
# Mutanten zu viert mit je -j 1:
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ton mutanten1

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
UMG  := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

.PHONY: all mutanten1 mutanten2 mutanten3 trocken clean

all:
	$(UMG) python3 $(HERE)/run_ton.py

mutanten1:
	$(UMG) python3 $(HERE)/run_ton.py --mutanten 1

mutanten2:
	$(UMG) python3 $(HERE)/run_ton.py --mutanten 2

mutanten3:
	$(UMG) python3 $(HERE)/run_ton.py --mutanten 3

trocken:
	$(UMG) python3 $(HERE)/run_ton.py --trocken

clean:
	rm -rf $(HERE)/build
