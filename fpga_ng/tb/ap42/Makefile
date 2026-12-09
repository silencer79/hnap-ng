# tb/ap42/Makefile - Abnahme AP-42 (Board: PTT-Vorgabe 0, ptt_ext an G15, DAC5311 an H18/F19/F20; KORREKTURPLAN AP-42)
#
#   NG: make all NG_STAND=<dir> prueft quellen.sha256 fuer seit dem Bau geaenderte ng/rtl-Dateien gegen deren Kopie in
#       <dir> (Bau Stand M1: <hnap>/ng/tb/m1/build/m1_quellen); S6/S7 im NG-Baum nur Information (run_ap42.py NG_BAUM)
#   C2.4: make all NG_RTL=<dir> [NG_STAND=<dir>] - der Bau stammt aus einem anderen Quellstand der NG-Module und
#       Tafeln (wie tb/ap41, z. B. <hnap>/ng/stand/c1b_rtl); die Quellenliste wird dann dort gebildet
#   make all      S0-S7 hart (run_ap42.py): Lint in vier Parameterkombinationen, XDC gegen TETRA, Stiftebene mit
#                 Mutanten B8-B11, Bau aktuell (tb/ap41/build/out/quellen.sha256, io.rpt, summary.txt), Gegenproben,
#                 rtl/ unveraendert, Diff gegen scratch/korrektur/basis/tree, find -newer beginn.merker.
#                 Startet nie Vivado. Fehlt quellen.sha256 oder ist sie veraltet: "make -C tb/ap41 all zuerst",
#                 Exit != 0. S7 laesst die Schreibbereiche aller Pakete des Korrekturplans zu (Schlusspruefung 3);
#                 hart auch s7_streng_w1: Dateien mit mtime in W1 (bis W1_BIS) nur in AP-42/51/52/56 (K11, seit der
#                 Nachschaerfung 2026-11-25), dazu die festen Texte in tb/ap41/RESULT.md gegen die Berichte (S3).
#                 Nachtrag 2026-11-25: s7_nur_erlaubte laesst zusaetzlich den Schlussbereich final_writes aus
#                 korrekturplan.json zu (nur dort; s7_streng, s7_streng_w1 unveraendert), hart s7_schluss_schutz:
#                 kein Eintrag unter rtl/ oder board/ oder darueber, sonst gilt der Bereich nicht.
#   make abnahme  wie all, S7 streng nach Plan K11 (nur AP-42, AP-51, AP-52 und Vorgaenger AP-56) ohne Zeitfenster;
#                 nur bis zum Beginn von W2 erfuellbar (danach liegen Dateien von AP-53/54/55 hinter dem Merker)
#   make vorab    vor dem Vivado-Bau: S3 und die Gegenproben, die einen Bau brauchen, nur informativ
#   make clean    build/ entfernen
# Protokoll des letzten Laufs: build/protokoll.md, build/summary.json; Abnahmeprotokoll RESULT.md.
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PY ?= python3

.PHONY: all abnahme vorab clean
all:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap42.py $(if $(NG_STAND),--ng-stand $(NG_STAND))

abnahme:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap42.py --abnahme

vorab:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap42.py --vorab

clean:
	rm -rf $(HERE)/build
