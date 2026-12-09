# ng/tb/tx_top/Makefile - Pruefstand NG-Sendekette (ng/rtl/ng_tx_top.v mit ng_tx_ctl, ng_tx_coder) im Kernaufbau
#                         (hnap_timebase, ng_axil_regs, ng_ldpc_rom, symtab_ng1/symtab_ng2/symtab_ng3) gegen
#                         ng/sim/rahmen_fest.py (C2: Toene nach ng/sim/ton_fest.py; C3: Systemblock und Anfrage mit
#                         symtab_ng4 nach ng/fpga/c3_naht.md §2.2, §2.3, §7, run_tx_top.py modell_c3)
#
# Der ganze Pruefstand dauert laenger als 600 s; deshalb in Schritten (jeder fuer sich in der Slice, nie zwei
# gleichzeitig; CLAUDE.md "Rechenlast"):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tx_top <schritt>
#   (Dauer: Stand C1 / Stand C2 mit dem C2-RTL, gemessen in C2.14 am 2026-11-28 nach dem Neustart)
#   teil1      K1 Lint, K2 Modell-Selbsttest, K3 Verilator-Bau, Laeufe K4-K7 (symtab_ng1, sw_en = 0; 93 s / 118 s)
#   teil2      C1: Laeufe sw_* (symtab_ng2, sw_en = 1; K9-K11; 64 s / 75 s)
#   teil3      Mutanten K8 (Bestand, 15; 277 s / 314 s)
#   teil4      C1: Mutanten K12 0-7 (109 s / 120 s)
#   teil5      C1: Mutanten K12 8-14 (116 s / 135 s)
#   teil6      C2: K15 Tafeln, Laeufe ton_* (symtab_ng3, sw_en = ton_en = 1; K13, K14; 149 s)
#   teil7      C2: Mutanten K16 0-8 (160 s)
#   teil8      C2: Mutanten K16 9-17 (181 s)
#   teil9      C3: K18 Prüfvektoren Naht §15, K19 Tafel symtab_ng4, Läufe sb_* (BS, Systemblock; K17) (68 s)
#   teil10     C3: Läufe ra_* (UE, Anfrage; K17) (51 s)
#   teil11     C3: Mutanten K20 0-6 (163 s)
#   teil12     C3: Mutanten K20 7-14 (175 s)
#   teil13     C3: Mutanten K20 15-21 (160 s)
#              (gemessen in C3.12 am 2026-11-29 mit dem C3-RTL; teil1-8 dort: 110/76/323/125/134/155/165/183 s)
#   Zusatz C3.12 (kein Schritt, kein Prüfpunkt): python3 vergleich_c2.py --bau, dann --laeufe <Liste> (Bestand, sw_*,
#              ton_* je ein Aufruf: 102/76/155 s), dann --zusammenfassen – dieselben Läufe mit ng/stand/c2_rtl, Mitschrift
#              Takt für Takt verglichen; der Abschluss übernimmt das Ergebnis aus build/erg/c2_vergleich.json
#   stufe3     C3.19 (Stufe 3 „Abbau“): K1 Lint, K2, K3 Bau, K18, K19 und die Läufe sb_*/ra_* außer sb_ng3, ohne Mutanten;
#              Ergebnis build/ergebnis_s3.txt, Schlusszeile NG_TB_RESULT tx_top_s3 … (die Läufe mit den alten Kanälen –
#              Bestand, sw_*, ton_*, sb_ng3 – gibt es mit Stufe 3 nicht mehr)
#              C4.9: dazu K21 Sondierung (Tafel symtab_ng5, Läufe sd_* mit UE_TON.sond; python3 run_tx_top.py --stufe3
#              --ohne-sond lässt sie aus)
#   abschluss  ergebnis.txt aus build/erg/teil*.json; letzte Zeile NG_TB_RESULT tx_top PASS|FAIL checks=<n> failed=<m>;
#              loescht Kompilate und alle Dateien ueber 1 MB in build/; Exit 0 nur bei PASS
#   all        alle Schritte nacheinander (ueberschreitet 600 s)
#   synth      Out-of-context-Synthese und Implementierung von ng_tx_top (Vivado 2022.2, xc7z020clg400-1, 10 ns),
#              Ergebnis im Abschnitt "Synthese" von ergebnis.txt
#   clean      build/ entfernen
# Einzelne Laeufe zur Fehlersuche: python3 run_tx_top.py --nur NAME[,NAME] (Bestand, sw_* oder ton_*)

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado
PY     := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_tx_top.py

.PHONY: stufe3 all teil1 teil2 teil3 teil4 teil5 teil6 teil7 teil8 teil9 teil10 teil11 teil12 teil13 abschluss synth clean

all: teil1 teil2 teil3 teil4 teil5 teil6 teil7 teil8 teil9 teil10 teil11 teil12 teil13 abschluss

teil1:
	$(PY) --teil 1

teil2:
	$(PY) --teil 2

teil3:
	$(PY) --teil 3

teil4:
	$(PY) --teil 4

teil5:
	$(PY) --teil 5

teil6:
	$(PY) --teil 6

teil7:
	$(PY) --teil 7

teil8:
	$(PY) --teil 8

teil9:
	$(PY) --teil 9

teil10:
	$(PY) --teil 10

teil11:
	$(PY) --teil 11

teil12:
	$(PY) --teil 12

teil13:
	$(PY) --teil 13

stufe3:
	$(PY) --stufe3

abschluss:
	$(PY) --abschluss

synth:
	PYTHONDONTWRITEBYTECODE=1 VIVADO=$(VIVADO) python3 $(HERE)/run_tx_top.py --synth

clean:
	rm -rf $(HERE)/build
