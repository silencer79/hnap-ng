# ng/tb/c3/Makefile - Prüfstand C3 (ng/fpga/einbau_plan_c.md §5.3: Quellen C3.14, Läufe C3.16 Stufe 1 "T3", C3.18 Stufe 2
#                     "Umschaltung"; später C3.21, C3.22): zwei Kerne ng_core im Stand C3 mit hnap_ng des Stands C3 als
#                     Koroutinen (fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c mit pl_cfg.c3 = 1) – Musterbetrieb und neue MAC. Jedes
#                     RXQ-Paket beider Seiten samt Typ 8, 11, 12 gegen ng/sim/rahmen_fest_rx.py mit C3-Teil (C3.4), Sendestrom
#                     gegen rahmen_fest.py, Fristen Y1 (T3) und die Zeitvorgabe von ng_tbv, Systemblock, Anfrage, Synchronisation.
#                     Abgeleitet von ng/tb/c2 (dort unverändert; run_c3.py lädt run_c2.py als Modul).
#
# GESCHRIEBEN IN C3.14, NOCH NIE GELAUFEN. Laufzeiten unten sind SCHÄTZUNGEN (run_c3.py SEK_SF: gemessene Zeiten von ng/tb/c2 plus
# 10 %); run_c3.py --selbsttest prüft, dass jeder Teil geschätzt unter 500 s bleibt (höchstens 2 Simulationen nebeneinander, Plan
# §5.3 Bauspur: bis der Speicherverlauf eines Laufs mit dem C3-Kern gemessen ist).
#
# Stufe des Abbaus: C3_STUFE=1 (Vorgabe, braucht C3.15) oder C3_STUFE=2 (braucht C3.17 und gen/symtab_ng4.h aus C3.4). Die
# Ergebnisse liegen getrennt in build_s1/ bzw. build_s2/; ergebnis.txt trägt die zuletzt abgeschlossene Stufe, ergebnis_s1.txt
# und ergebnis_s2.txt bleiben.
#
# Jeder Schritt für sich in der Slice starten (CLAUDE.md "Rechenlast"; nie zwei gleichzeitig):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/c3 <schritt> [C3_STUFE=2]
#   selbsttest Szenarien ohne Simulation prüfen (Python, < 1 s; darf ohne Slice laufen)
#   bau        Kompilat build_s<stufe>/obj (Verilator -j 4; Stufe 1 rund 35 s geschätzt nach ng/tb/c2)
#   bau_mac    Kompilat Vtb_mac (C-Seite mit HNAP_NG_MAC = 1; nach bau)
#   sw         fpga_ng/sw: hnap_ng nativ mit NG_MAC=0 und =1, ARM statisch (Stufe 1: arm-static-c3-stufe1, Stufe 2:
#              arm-static-c3), Aufrufprüfung der neuen Schalter
#   t3_teil1 … t3_teil8   Stufe 1: die Läufe von ng/tb/c2 mit T3-Worten und --ra-alt (je zwei nebeneinander) und t3_befund5
#   s2_teil1 … s2_teil8   Stufe 2 (C3_STUFE=2): sync, frei, sb, ra, Anmeldung, Neustart (Liste: make liste)
#   gegenprobe Stufe 1: liest die Ergebnisse von ng/tb/m2 (lint, teil1) und ng/tb/m1 (teil1) – deren Läufe fährt die Bauspur
#              mit den Skripten dort (Sollwerte VERSION/FEATURES vorher auf 0x00050000/0x5BF ziehen, Bericht C3.5)
#   mut_bau    Kompilate der Mutanten der Andockschicht dieser Stufe (run_c3.py MUTANTEN: Kopie von fpga_ng/sw mit einer
#              geänderten Zeile; Stufe 1: m_ring_t2, Stufe 2: m_sb_aus, m_ra_ring, m_thr_s3; Stufe 3 (seit 2026-12-02): die
#              drei der Stufe 2 auf s3_* und acht für C4 auf c4_*, Läufe mit ng_top mit eigenem Kompilat; braucht die
#              Mitschriften der Hauptläufe c4_ktx_ue0 und c4_fein in build_s3/lauf, also nach den Teilen c4_teil1 … 7)
#   mutanten   ihre Läufe (t3_ton_e bzw. s2_sync, s2_ra_v1) und die Auswertung, Prüfpunkte K10; löscht build_s<stufe>/mut
#   abschluss  ergebnis.txt aus build_s<stufe>/erg/*.json; letzte Zeile NG_TB_RESULT c3 PASS|FAIL checks=<n> failed=<m>;
#              löscht Kompilate und alle Dateien über 1 MB in build_s<stufe>/
#   Einzelne Läufe: python3 run_c3.py --lauf NAME (Simulation und Auswertung), --sim, --werte; plan_<lauf> nur der Ablaufplan
#   clean      build_s*/ entfernen
# Anderer Stand der ng_*-Module mit NG_RTL=<dir> wie in ng/tb/c2 (Ergebnisse dann in build_s<stufe>_<Name>).

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
C3_STUFE ?= 1
export NG_RTL
export C3_STUFE
PY   := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_c3.py
T3_TEILE := t3_teil1 t3_teil2 t3_teil3 t3_teil4 t3_teil5 t3_teil6 t3_teil7 t3_teil8
S2_TEILE := s2_teil1 s2_teil2 s2_teil3 s2_teil4 s2_teil5 s2_teil6 s2_teil7 s2_teil8
# Stufe 3 (C3_STUFE=3, C3.21): dieselben Läufe wie Stufe 2 unter dem Namen s3_*
S3_TEILE := s3_teil1 s3_teil2 s3_teil3 s3_teil4 s3_teil5 s3_teil6 s3_teil7 s3_teil8
# C4.16 (C3_STUFE=3): Läufe der Funktionen von C4 (run_c3.py LAEUFE_C4; c4_teil2 liest die Mitschrift von c4_teil1)
C4_TEILE := c4_teil1 c4_teil2 c4_teil3 c4_teil4 c4_teil5 c4_teil6 c4_teil7   # C4b: c4_teil6 (c4_sond, c4_gruppe; liest c4_fein); C4m: c4_teil7 (c4_leise_fern, c4_leise_nah)

.PHONY: all_s1 all_s2 all_s3 selbsttest liste bau bau_mac bau_top sw gegenprobe mut_bau mutanten abschluss clean $(T3_TEILE) $(S2_TEILE) \
        $(S3_TEILE) $(C4_TEILE)

all_s1: selbsttest bau bau_mac sw $(T3_TEILE) gegenprobe mut_bau mutanten abschluss

all_s2: selbsttest bau bau_mac sw $(S2_TEILE) mut_bau mutanten abschluss

selbsttest:
	$(PY) --selbsttest

liste:
	$(PY) --liste

bau:
	$(PY) --bau

bau_mac:
	$(PY) --bau-mac

# C4.16: Kompilat mit zwei ng_top (Bruchteil des Zeitvorhalts) für c4_ta8 und c4_fein, samt Vtb_mac
bau_top:
	$(PY) --bau-top

sw:
	$(PY) --sw

all_s3: selbsttest bau bau_mac sw $(S3_TEILE) abschluss

$(T3_TEILE) $(S2_TEILE) $(S3_TEILE) $(C4_TEILE):
	$(PY) --teil $@

plan_%:
	$(PY) --plan $*

gegenprobe:
	$(PY) --gegenprobe

mut_bau:
	$(PY) --mutanten-bau

mutanten:
	$(PY) --mutanten

abschluss:
	$(PY) --abschluss

clean:
	rm -rf $(HERE)/build_s1 $(HERE)/build_s2 $(HERE)/build_s3
