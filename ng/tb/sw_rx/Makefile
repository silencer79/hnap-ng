# ng/tb/sw_rx/Makefile - Prüfstand Steuerwort-Empfang, Systemblock und Anfrage von HNAP-NG (ng/rtl/ng_sw_rx.v,
#                       Arbeitspakete C1.8/C1.9, C3.9) am echten T3-Dekoder ng/rtl/ng_tbv.v, mit ng/rtl/ng_rxq_pack.v;
#                       Teile ctl/ctl3: ng/rtl/ng_rx_ctl.v mit ng_rxq_pack, ng_sw_rx und ng_tbv am kleinen Treiber
#                       tb_rx_ctl.v; Teil dec (C2.14): derselbe Treiber mit dem echten ng_ldpc_dec (H = 8)
#
# C3 (Stufe 1 „T3“, ng/fpga/c3_naht.md §8.1): hnap_rx_backend, hnap_viterbi27 und die x-Weiche aus ng_rx_chain.v sind aus
# dem Prüfstand entfallen (nur der Vergleichsbau mit dem Stand C1a im Teil ctl benutzt sie noch).
#
# In Teilen, jeder unter 500 s, nacheinander (nie zwei zugleich); jeder Teil schreibt ergebnis.txt aus build/zustand.json
# neu (letzte Zeile NG_TB_RESULT sw_rx PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS über alle gelaufenen
# Teile):
#   make all        K1–K6: Lint, Tafeln, Vektoren (fertiger Satz vek_c3 aus ng/sim/schlitz_vektoren.py --steuer --t3 und
#                   --block), Bau (-j 4), Läufe real und stoer, Zeiten gegen c3_naht.md §5.2/§6.2
#                   (Paketlauf: fpga_ng/tb/run_all.sh -d ng/tb sw_rx)
#   make mutanten1  K7, erste Hälfte der Mutanten (vier Bauten nebeneinander, je -j 1)
#   make mutanten2  K7, zweite Hälfte
#   make ctl        C1–C7: ng_rx_ctl/ng_rxq_pack/ng_sw_rx/ng_tbv mit sw_en = 1 (UE und BS, T3-Worte), sw_en = 0 gegen
#                   den Stand M2; C4/C6 Mutanten; C5 HARQ-Felder/Merker/Sendungszähler/Klassen KT, KTU/k_slot/Überlauf
#                   der Verlustvormerkung, auch gegen das Gegenmodell ng/sim/rahmen_fest_rx.py; C7 ohne Steuerworte
#                   Takt für Takt = Stand C1a (ng/stand/c1a_rtl); Verilator-Bauten nacheinander (-j 4).
#                   Gemessen 2026-11-28 (Stand C2): 178 s.
#   make ctl3       C9–C11 (C3.9): Ereignisse Systemblock (UE) und Anfrage (BS), Aufträge Form 2/3, Pakete Typ 11/12,
#                   Raster 128 und 390/391, 22 Mutanten der C3-Wege von ng_rx_ctl (je ein Bau, nacheinander, -j 4)
#   make ctl4       C12 (C4, Schritt B2): Sondierung an der BS (Typ 14, lat_sond, Auftrag „nur Referenz“, Paket
#                   Typ 9) und Klasse KS am UE; ein Bau (-j 4), drei Läufe. ARGS=--ohne-mutanten lässt in ctl/ctl3
#                   die Mutanten aus
#   make dec        C8 (C2.14): ng_rx_ctl mit dem echten ng_ldpc_dec (H = 8) und ng_ldpc_rom, BS und UE, zwei und drei
#                   Sendungen je Block in wechselnden Pufferplätzen; ein Verilator-Bau (-j 4), zwei Simulationen,
#                   5 Mutanten (je ein Bau, nacheinander). Gemessen 2026-11-28 (Stand C2): 54 s.
#   make trocken    Selbsttest der Python-Seite ohne Verilator (unter 60 s), letzte Zeile TROCKEN PASS|FAIL (samt
#                   CTL TROCKEN für die Szenarien der Teile ctl und ctl3)
#   make trocken-dec  Python-Seite des Teils dec ohne Verilator (Blocksuche, Szenarien), letzte Zeile DEC TROCKEN PASS|FAIL
#   make clean      build/ entfernen
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/sw_rx mutanten1

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
UMG  := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

.PHONY: all mutanten1 mutanten2 ctl ctl3 ctl4 dec trocken trocken-dec clean

all:
	$(UMG) python3 $(HERE)/run_sw_rx.py

mutanten1:
	$(UMG) python3 $(HERE)/run_sw_rx.py --mutanten 1

mutanten2:
	$(UMG) python3 $(HERE)/run_sw_rx.py --mutanten 2

ctl:
	$(UMG) python3 $(HERE)/run_sw_rx.py --ctl $(ARGS)

ctl3:
	$(UMG) python3 $(HERE)/run_sw_rx.py --ctl3 $(ARGS)

ctl4:
	$(UMG) python3 $(HERE)/run_sw_rx.py --ctl4

dec:
	$(UMG) python3 $(HERE)/run_sw_rx.py --dec

trocken:
	$(UMG) python3 $(HERE)/run_sw_rx.py --trocken

trocken-dec:
	$(UMG) python3 $(HERE)/run_sw_rx.py --trocken-dec

clean:
	rm -rf $(HERE)/build
