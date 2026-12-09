# ng/tb/slotctl/Makefile - Prüfstand der Ablaufsteuerung des NG-Empfangs (ng/rtl/ng_slotctl.v, Arbeitspaket C3.7, Lauf
#                         in C3.12) am echten hnap_timebase, hnap_symtab, hnap_sync, hnap_rx_ringbuf, hnap_rx_load (mit
#                         hnap_nco), hnap_fft64 und hnap_cordic (fpga_ng/rtl, unverändert), beide Rollen; Lader-, FFT- und
#                         CORDIC-Zuteilung wörtlich aus ng/rtl/ng_rx_slot.v, der Arbiter davor nach ng_rx_chain.v
#
# In Teilen, jeder unter 500 s, nacheinander (nie zwei zugleich); jeder Teil schreibt ergebnis.txt aus build/zustand.json
# neu (letzte Zeile NG_TB_RESULT slotctl PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS über alle gelaufenen
# Teile):
#   make all        K1–K4: Lint, Selbsttest des Modells, Vektorsatz (ng/tb/slotctl/vek aus ng/sim/sync_ablauf.py
#                   --vektoren, Arbeitspaket C3.2; fehlt er, wird er nach build/vek erzeugt), Zusatzfälle, Bau (-j 4),
#                   Vektor- und Zusatzfälle am echten hnap_timebase im Raster 128 (22 Läufe, je zwei nebeneinander,
#                   zusammen rund 400 Mio. Takte) und im Zeitraffer (24 Läufe, Sekunden) – gemessen 136 s
#                   (C3.12, 2026-11-29)   (Paketlauf: fpga_ng/tb/run_all.sh -d ng/tb slotctl)
#   make echt       K5, K6: sechs Läufe mit dem echten hnap_sync auf Abtastströmen mit Sync-Folgen (UE und BS, Raster
#                   128 ohne und mit Nachbar-Aufträgen an Lader und CORDIC, Raster 390/391 kurz; je zwei nebeneinander,
#                   zusammen rund 303 Mio. Takte), jede Suche gegen fpga/model/hnap_fxp/sync.py, Zeiten (Naht §11
#                   Y5); dazu vier Fälle im Raster 390/391 (rund 143 Mio. Takte). Braucht numpy. Gemessen 148 s mit
#                   drei Fällen im Raster 390/391 (C3.12) – wird ein Teil zu lang, RASTER_390 oder ECHT in
#                   run_slotctl.py kürzen.
#   make mutanten1  K7, erste Hälfte der Mutanten (je ein Bau mit -j 1, vier nebeneinander; Läufe im Zeitraffer, der
#                   Fall ue_gleich dazu am echten hnap_timebase) – gemessen 78 s
#   make mutanten2  K7, zweite Hälfte
#   make vektoren   Vektorsatz nach vek/ schreiben (sync_ablauf.py --vektoren; sonst Sache von C3.2)
#   make trocken    Selbsttest der Python-Seite ohne Verilator (unter 10 s), letzte Zeile TROCKEN PASS|FAIL
#   make clean      build/ entfernen (der Vektorsatz vek/ bleibt)
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/slotctl echt
# Schalter: SLOTCTL_RX_SLOT=<Datei> (Umgebung) nimmt die Ausschnitte der Lader/FFT- und CORDIC-Zuteilung aus einer anderen
# Fassung von ng_rx_slot.v als ng/rtl/ng_rx_slot.v, z. B. SLOTCTL_RX_SLOT=/…/hnap/ng/stand/c2_rtl/ng_rx_slot.v vor
# fpga_ng/tb/run_all.sh bzw. vor systemd-run (so gefahren in C3.12, solange C3.8 die lebende Datei umschrieb).

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
UMG  := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

.PHONY: all echt mutanten1 mutanten2 vektoren trocken clean

all:
	$(UMG) python3 $(HERE)/run_slotctl.py

echt:
	$(UMG) python3 $(HERE)/run_slotctl.py --echt

mutanten1:
	$(UMG) python3 $(HERE)/run_slotctl.py --mutanten 1

mutanten2:
	$(UMG) python3 $(HERE)/run_slotctl.py --mutanten 2

vektoren:
	$(UMG) python3 $(HERE)/../../sim/sync_ablauf.py --vektoren $(HERE)/vek

trocken:
	$(UMG) python3 $(HERE)/run_slotctl.py --trocken

clean:
	rm -rf $(HERE)/build
