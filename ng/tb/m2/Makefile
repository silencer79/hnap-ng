# ng/tb/m2/Makefile - Prüfstand des NG-Empfangs im Kern, Stand M2 (ng/fpga/einbau_plan.md §4 A9-A13; abgeleitet von
#                     ng/tb/m1): zwei Kerne ng_core (Basisstation, Endgerät) mit der PS-Software fpga_ng/sw; jedes
#                     RXQ-Paket beider Seiten Wort für Wort gegen ng/sim/rahmen_fest_rx.py
#
# Der ganze Prüfstand dauert rund 110 min; ein Vordergrundbefehl darf höchstens 600 s laufen, deshalb in Schritten
# (jeder für sich in der Slice starten, CLAUDE.md "Rechenlast"; nie zwei gleichzeitig):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/m2 <schritt>
#   lint       K1: Lint ng_top, HNAP_DBG = 0, neue Module einzeln, Board-Hülle mit drei Werkzeugen, Prüfstandshülle
#   bau        Kompilat build/obj und die Varianten obj_k2/obj_km1/obj_km2 (NG_N0_KORR_BS = 2/-1/-2) und obj_t (zwei
#              Rechenfäden für den Dauerlauf); Verilator -j 4, nacheinander, rund 2,5 min
#   teil1      Läufe stufen, last14, last14_390, muster7   (4 Simulationen nebeneinander, rund 6 min)
#   teil2      Läufe rausch_p, rausch_m, leer, echt        (rund 5 min)
#   teil3      Läufe stoer, neustart, mut (Bezugslauf der Mutanten), takorr   (rund 4 min)
#   teil4      Systemprobe: sys_a, sys_b, sys_c, sys_d (alle 15 Stufen, Rahmen am TAP-Ersatz; rund 8 min)
#   teil5      Systemprobe, nur Simulation: sys_dauer (192 Unterrahmen, zwei Rechenfäden), sys_strecke, zeit_p2 (rund 9 min)
#   teil5w     Auswertung dazu (rund 5 min)
#   teil6 … teil9  Kanal wie auf der gemessenen Strecke: st30_N, st90_N (N = 0, 2, 5, 7, 10, 12, 14), dazu zeit_m1,
#              zeit_m2 (je 4 Simulationen, je rund 7 min)
#   teil10     Befund 1 des Funkversuchs M2 (m2_neustart.py): Neustart der Software einer Seite ohne Hochlauf, mit und
#              ohne Teil-Reset beim Start: neu_ue, neu_ue_alt, neu_bs, neu_bs_alt (rund 8 min)
#   teil11     Befund 2: Rückfallregel und Schonfrist, Quittung da/verloren: rf_a, rf_b, rf_c, rf_d (rund 5 min)
#   saett      Befund 5: Sendersättigung, Sendestrom der BS (rahmen_fest) und Ratenwandler x8 (ap30_fir) nachgerechnet,
#              4 Python-Prozesse (rund 3 min)
#   mut1 … mut3  je 6 Mutanten: Bau nacheinander (-j 4), Läufe 4 nebeneinander (je 6 bis 8 min; Mutant 8 läuft mit
#              dem Plan des Laufs stoer)
#   mut4       C2.4: die 4 Mutanten des Rückwegs (a) in ng_rx_chain.v (M19 … M22; gemessen am 2026-11-28 mit
#              ng/stand/c1b_rtl: Bau 110 s, Läufe 111 s). Im lebenden Baum ng/rtl erst nach dem Zusammenbau C2.11
#              anwendbar (vorher fehlen die Anker)
#   abschluss  ergebnis.txt aus build/erg/*.json; letzte Zeile NG_TB_RESULT m2 PASS|FAIL checks=<n> failed=<m>;
#              löscht Kompilate und alle Dateien über 1 MB in build/
#   all        alle Schritte nacheinander (überschreitet 600 s)
#   clean      build/ entfernen
# Einzelne Läufe zur Fehlersuche: python3 run_m2.py --lauf NAME[,NAME]   bzw. --sim / --werte NAME (getrennt)
# C2.4: anderer Stand der ng_*-Module mit NG_RTL=<dir> bei jedem Schritt (make gibt die Variable weiter; Vorgabe ng/rtl),
#   z. B.  make -C ng/tb/m2 teil1 NG_RTL=<hnap>/ng/stand/c1b_rtl  - Kompilate, Läufe und Ergebnisse liegen dann in
#   build_<Name des Verzeichnisses> (hier build_c1b_rtl), ergebnis.txt heißt ergebnis_<Name>.txt (Kopf von run_m2.py).
#   Ebenso ng/tb/m1 und ng/tb/c1.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PY   := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_m2.py
export NG_RTL

.PHONY: all lint bau teil1 teil2 teil3 teil4 teil5 teil5w teil6 teil7 teil8 teil9 teil10 teil11 saett mut1 mut2 mut3 \
        mut4 abschluss clean

all: lint bau teil1 teil2 teil3 teil4 teil5 teil5w teil6 teil7 teil8 teil9 teil10 teil11 saett mut1 mut2 mut3 mut4 abschluss

lint:
	$(PY) --lint

bau:
	$(PY) --bau

teil1:
	$(PY) --lauf stufen,last14,last14_390,muster7

teil2:
	$(PY) --lauf rausch_p,rausch_m,leer,echt

teil3:
	$(PY) --lauf stoer,neustart,mut,takorr

teil4:
	$(PY) --lauf sys_a,sys_b,sys_c,sys_d

teil5:
	$(PY) --sim sys_dauer,sys_strecke,zeit_p2

teil5w:
	$(PY) --werte sys_dauer,sys_strecke,zeit_p2

teil6:
	$(PY) --lauf st30_0,st30_2,st30_5,st30_7

teil7:
	$(PY) --lauf st30_10,st30_12,st30_14,st90_0

teil8:
	$(PY) --lauf st90_2,st90_5,st90_7,st90_10

teil9:
	$(PY) --lauf st90_12,st90_14,zeit_m1,zeit_m2

teil10:
	$(PY) --lauf neu_ue,neu_ue_alt,neu_bs,neu_bs_alt

teil11:
	$(PY) --lauf rf_a,rf_b,rf_c,rf_d

saett:
	$(PY) --saett

mut1:
	$(PY) --mutanten-bau 1-6
	$(PY) --mutanten-lauf 1-6

mut2:
	$(PY) --mutanten-bau 7-12
	$(PY) --mutanten-lauf 7-12

mut3:
	$(PY) --mutanten-bau 13-18
	$(PY) --mutanten-lauf 13-18

mut4:
	$(PY) --mutanten-bau 19-22
	$(PY) --mutanten-lauf 19-22

abschluss:
	$(PY) --abschluss

clean:
	rm -rf $(HERE)/build
