# ng/tb/c1/Makefile - Prüfstand C1 (ng/fpga/einbau_plan_c.md §5.1: Quellen C1.10, Läufe C1.11): zwei Kerne ng_core (Stand
#                     C1) mit hnap_ng im Musterbetrieb (fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c) als Koroutinen; jedes RXQ-Paket
#                     beider Seiten Wort für Wort gegen ng/sim/rahmen_fest_rx.py (Stand C1), dazu Ende-zu-Ende-Prüfung des
#                     Musters (Worte, Ringe, Treffer, DL/UL-Zählmuster, Zähler der PL) und Fristen (Plan §1.3 Nr. 1, 3, 6).
#                     MAC-Läufe (Quellen C1.15, Läufe C1.16): dieselben Kerne mit der neuen MAC (ng/mac/src) über die
#                     Andockschicht mit HNAP_NG_MAC = 1, TAP-Ersatz mit Rahmenbuch (c1_tap.c), Kompilat Vtb_mac.
#
# Jeder Schritt für sich in der Slice starten (CLAUDE.md "Rechenlast"; nie zwei gleichzeitig), jeder unter 600 s:
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/c1 <schritt>
#   bau        Kompilat build/obj (Verilator -j 4); braucht fpga_ng/sw/gen/symtab_ng2.h und ng/rtl/rom/*.hex aus C1.2/C1.3
#   sw         fpga_ng/sw: hnap_pl (Regeln unverändert), hnap_ng nativ mit NG_MAC=0 und =1, hnap_ng für ARM (make -j 4)
#   teil1      Läufe muster_dl, muster_ul, muster_beide, sprung, ablage300   (4 nebeneinander, der fünfte danach; gemessen am
#              2026-11-28: je Lauf 160 … 210 s, vier nebeneinander 207 s)
#   teil2      Läufe rausch, st30, st90, muster_390                 (4 nebeneinander; gemessen: muster_390 404 s, die anderen
#              160 … 170 s)
#   abschluss  ergebnis.txt aus build/erg/*.json; letzte Zeile NG_TB_RESULT c1 PASS|FAIL checks=<n> failed=<m>;
#              löscht Kompilate und alle Dateien über 1 MB in build/
#   MAC (C1.16), nach bau:
#   bau_mac    Kompilat build/obj/Vtb_mac (bau_mac.sh: C-Seite mit HNAP_NG_MAC = 1, nur gcc, kein Verilator)
#   sw_mac     hnap_ng mit MAC für ARM (arm-static-ng NG_MAC=1)
#   teil3      Läufe anmeldung, stufen, wechsel, voll_ul            (nur Simulation, 4 nebeneinander; gemessen in C1.16 am
#   teil4      Läufe voll_dl, beide, mac_st30, mac_st90              2026-11-28: 4,0 … 4,9 s je Unterrahmen im Raster 128,
#   teil5      Läufe neustart, neustart_bs, verlust, mac_390         14,7 s im Raster 390/391 (mac_390); je Schritt 470 … 520 s)
#   werte3, werte4, werte5   Auswertung der Läufe von teil3, teil4, teil5 (je rund 1 … 2 min; getrennt von der Simulation,
#              damit kein Schritt an 600 s stößt)
#   abschluss_mac  wie abschluss, über alle Läufe samt MAC
#   Einzelne Läufe (je ein Schritt): make muster_dl, muster_ul, muster_beide, muster_390, rausch, st30, st90, sprung, ablage300,
#              anmeldung, stufen, wechsel, voll_ul, voll_dl, beide, mac_st30, mac_st90, neustart, neustart_bs, verlust, mac_390
#   all        alle Schritte des Musterbetriebs nacheinander (überschreitet 600 s); all_mac alle samt MAC
#   clean      build/ entfernen
# Laufzeiten des Musterbetriebs sind gemessen (C1.11), die der MAC-Läufe in C1.16 (build/erg/_sim_*.json); ng/tb/m2 bleibt
# unverändert. Das Kompilat braucht c1_force.vlt (Eingriff slot_halt des Laufs verlust, Kopf dort und in tb_c1.v).
# C2.4: anderer Stand der ng_*-Module mit NG_RTL=<dir> bei jedem Schritt (Vorgabe ng/rtl; z. B. <hnap>/ng/stand/c1b_rtl);
#   Kompilate, Läufe und Ergebnisse liegen dann in build_<Name des Verzeichnisses>, siehe Kopf von run_c1.py.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
export NG_RTL
PY   := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_c1.py
LAEUFE := muster_dl muster_ul muster_beide muster_390 rausch st30 st90 sprung ablage300
LAEUFE_MAC := anmeldung stufen wechsel voll_ul voll_dl beide mac_st30 mac_st90 neustart neustart_bs verlust mac_390

.PHONY: all all_mac bau sw teil1 teil2 abschluss bau_mac sw_mac teil3 teil4 teil5 werte3 werte4 werte5 abschluss_mac clean \
        $(LAEUFE) $(LAEUFE_MAC)

all: bau sw teil1 teil2 abschluss

all_mac: bau sw teil1 teil2 bau_mac sw_mac teil3 werte3 teil4 werte4 teil5 werte5 abschluss_mac

bau:
	$(PY) --bau

sw:
	$(PY) --sw

teil1:
	$(PY) --lauf muster_dl,muster_ul,muster_beide,sprung,ablage300

teil2:
	$(PY) --lauf rausch,st30,st90,muster_390

$(LAEUFE) $(LAEUFE_MAC):
	$(PY) --lauf $@

abschluss:
	$(PY) --abschluss

bau_mac:
	$(PY) --bau-mac

sw_mac:
	$(PY) --sw-mac

TEIL3 := anmeldung,stufen,wechsel,voll_ul
TEIL4 := voll_dl,beide,mac_st30,mac_st90
TEIL5 := neustart,neustart_bs,verlust,mac_390

teil3:
	$(PY) --sim $(TEIL3)

teil4:
	$(PY) --sim $(TEIL4)

teil5:
	$(PY) --sim $(TEIL5)

werte3:
	$(PY) --werte $(TEIL3)

werte4:
	$(PY) --werte $(TEIL4)

werte5:
	$(PY) --werte $(TEIL5)

abschluss_mac:
	$(PY) --abschluss-mac

clean:
	rm -rf $(HERE)/build
