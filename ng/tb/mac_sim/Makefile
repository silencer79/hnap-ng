# ng/tb/mac_sim/Makefile - Software-Prüfstand der neuen MAC von HNAP-NG, Meilensteine C1, C2 und C3 (ng/fpga/
#                          einbau_plan_c.md §4 "Prüfung ohne Gerät" (1), §5.1 C1.14, §5.2 C2.7/C2.13, §5.3 C3.11/C3.13):
#                          reine Software, kein Verilator
#
#   make all       ein Übersetzerlauf (gcc -std=c99 -Wall -Wextra -Werror, alle Quellen von ng/mac/src außer ngm_tap.c und
#                  die des Prüfstands in einem Aufruf), dazu ngm_tap.c nur auf Übersetzbarkeit (gnu99, mit
#                  HNAP4PlutoSDR/src/mac/tap_dev.h); dann alle Teile und Szenarien → build/lauf.txt; dann die Mutanten
#                  (mutanten.py: je Mutant ein gcc-Aufruf und ein Lauf, nacheinander) → ergebnis.txt; letzte Zeile
#                  NG_TB_RESULT mac_sim PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make lauf      nur übersetzen und laufen (ohne Mutanten), Ausgabe build/lauf.txt
#   make vektoren  dci_vektoren.txt aus ng/sim/steuer.py neu erzeugen (python3, unter 1 s)
#   make clean     build/ entfernen
# Kein paralleles make nötig (CLAUDE.md: höchstens -j 4). Gemessen 2026-11-28 auf der VM im Stand C1: Lauf ohne Mutanten
# 0,87 s Wandzeit, höchstens 9,5 MB (/usr/bin/time -v); make all mit den 12 Mutanten 30,6 s (über fpga_ng/tb/run_all.sh).
# Seit C2.7 kommen 19 Szenarien mit Wiederholung und Tönen und 16 Mutanten dazu (geschätzt das Drei- bis Vierfache an
# Laufzeit, nicht gemessen – das Paket C2.7 durfte nicht übersetzen); die BS-MAC belegt jetzt rund 6 MB (Ablage der
# Umordnung je Nutzer, Schätzung aus den Strukturgrößen). C2 Teil 2 (Abgleich mit den Messungen C2.1/C2.2): 20 Szenarien
# (neu c2_pegel) und 33 Mutanten (5 neue); ebenfalls nicht übersetzt.
# C2.13 (2026-11-28, erster Übersetzer- und Prüflauf): 27 Szenarien mit Wiederholung und Tönen, 41 Mutanten. Gemessen auf
# der VM: Lauf ohne Mutanten rund 4,5 s (davon rund 2,7 s die Messreihe Teil 13), höchstens 16 MB; make all über
# fpga_ng/tb/run_all.sh rund 3,5 min (je Mutant ein gcc-Aufruf und ein Lauf mit "-k", also ohne Teil 13); sizeof der
# BS-MAC 5,42 MB. Ein Mutant, der nicht übersetzt, in die Zeitgrenze läuft oder abbricht, gilt als NICHT erkannt
# (mutanten.py).
#   build/mac_sim dci_vektoren.txt <Szenario>   nur dieses Szenario (Fehlersuche; Schlusszeile NG_TB_TEILLAUF)
# C3.11 (2026-11-29, Schreibspur: nichts übersetzt, nichts gelaufen): Teile 15 (Einzelprüfungen C3), 16 (19 Szenarien der
# Tafel SZ3: neue Anmeldung mit Systemblock und RA-Anfrage, Kode T3, Schalter aus der Luftprobe 3) und 17 (Messlauf
# Stufenwahl, nur Tabellen); 62 Mutanten (21 neue). Teil 15 liest c3_vektoren.txt aus demselben Ordner wie
# dci_vektoren.txt; "make vektoren" schreibt beide Dateien neu. Laufzeit geschätzt (nicht gemessen): der Lauf ohne
# Mutanten rund 20 s statt 4,5 s – Teil 17 fährt 236 Läufe zu 2400 Unterrahmen (Rechenweg: Teil 13 brauchte in C2.13
# 2,7 s für rund 140 Läufe zu 1000 Unterrahmen mit einem UE, also rund 19 ms je 1000 Unterrahmen; 236 · 2,4 · 19 ms =
# 11 s), Teil 16 dazu zwei Läufe mit 36 UE; die Mutanten laufen weiter mit "-k" ohne die Teile 13 und 17.
#   build/mac_sim dci_vektoren.txt stufenwahl   nur der Messlauf Teil 17 (kein Prüfpunkt)
# C3.13 (2026-11-29, erster Übersetzer- und Prüflauf von C3): 22 Szenarien in der Tafel SZ3 (neu c3_tief14, c3_rund,
# c3_schwach), 63 Mutanten (neu c3_rund_doppelt), die in bis zu vier Strängen nebeneinander laufen (mutanten.py,
# Umgebung MUT_JOBS = 1 … 4, Vorgabe 4; je Mutant ein einzelner gcc-Aufruf und ein Lauf mit "-k"). Teil 17 mittelt über
# vier Saaten und hat eine Gegenprobe ohne Schwund und im UL. Gemessen auf der VM: Lauf ohne Mutanten 53,6 s, davon
# 46 s der Messlauf Teil 17, mit "-k" 3,8 s, höchstens 15,5 MB (/usr/bin/time -v); die 63 Mutanten rund 2 min; alles
# zusammen über run_all.sh 3 min 2 s.
#   MAC_SIM_SAAT=n build/mac_sim dci_vektoren.txt <Szenario|alle5|alle11|alle16|stufenwahl>   Gegenprobe mit anderer
#                  Saat (nur im Teillauf; ohne die Variable gilt die Saat von ergebnis.txt)
# Aufruf der Bauspur: fpga_ng/tb/run_all.sh -d <…>/hnap/ng/tb mac_sim

HERE  := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
NG    := $(abspath $(HERE)/../..)
SRC   := $(NG)/mac/src
HNAP  ?= $(abspath $(NG)/../HNAP4PlutoSDR)
BUILD := $(HERE)/build
CC    := gcc
CFLAGS := -std=c99 -O2 -g -Wall -Wextra -Werror -I$(SRC) -I$(HERE)

MAC_C := ngm_dci.c ngm_pdu.c ngm_se.c ngm_plan.c ngm_harq.c ngm_bs.c ngm_ue.c ngm_regel.c ngm_tafeln.c
TB_C  := phy_ersatz.c hd_pruefer.c tap_ersatz.c main.c
MAC_H := $(wildcard $(SRC)/*.h)
TB_H  := phy_ersatz.h hd_pruefer.h tap_ersatz.h

.PHONY: all lauf clean vektoren tapcheck

all: lauf
	@cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 python3 $(HERE)/mutanten.py $(BUILD)/lauf.txt $(HERE)/ergebnis.txt

lauf: $(BUILD)/mac_sim tapcheck
	@cd $(HERE) && $(BUILD)/mac_sim $(HERE)/dci_vektoren.txt > $(BUILD)/lauf.txt; st=$$?; \
	    tail -n 1 $(BUILD)/lauf.txt; grep '^  FEHL' $(BUILD)/lauf.txt || true; \
	    tail -n 1 $(BUILD)/lauf.txt | grep -q '^NG_TB_RESULT mac_sim PASS ' || st=1; exit $$st

$(BUILD)/mac_sim: $(addprefix $(SRC)/,$(MAC_C)) $(addprefix $(HERE)/,$(TB_C)) $(MAC_H) $(addprefix $(HERE)/,$(TB_H))
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -o $@ $(addprefix $(SRC)/,$(MAC_C)) $(addprefix $(HERE)/,$(TB_C)) -lm

# ngm_tap.c braucht Linux-TAP und pthread (Gerät); geprüft wird nur die Übersetzbarkeit, mit gnu99 wie die Software
# des Geräts (fpga_ng/sw/Makefile: gnu11), weil linux/if.h aus tap_dev.h kein reines C99 verlangt
tapcheck:
	$(CC) -std=gnu99 -Wall -Wextra -Werror -fsyntax-only -I$(SRC) -I$(HNAP)/src/mac $(SRC)/ngm_tap.c

vektoren:
	PYTHONDONTWRITEBYTECODE=1 python3 $(HERE)/dci_vektoren.py $(HERE)/dci_vektoren.txt

clean:
	rm -rf $(BUILD)
