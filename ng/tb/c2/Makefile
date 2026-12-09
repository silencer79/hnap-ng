# ng/tb/c2/Makefile - Prüfstand C2 (ng/fpga/einbau_plan_c.md §5.2: Quellen C2.12, Läufe C2.15): zwei Kerne ng_core (Stand
#                     C2) mit hnap_ng als Koroutinen (fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c) – Musterbetrieb mit Tönen
#                     (--ton E|B|F, Tafel symtab_ng3) und neue MAC mit Wiederholung und Tönen (NG_CFG 0x372, ng/mac/src,
#                     TAP-Ersatz c2_tap.c). Jedes RXQ-Paket beider Seiten samt Typ 8 Wort für Wort gegen
#                     ng/sim/rahmen_fest_rx.py (Stand C2), der Sendestrom beider Seiten Wert für Wert gegen
#                     ng/sim/rahmen_fest.py, dazu Töne Ende zu Ende, Zähler CNT_TON und CNT_HARQ_KOMB, Fristen Z1, Z2, Z6,
#                     Z8 der C2-Naht §8 und das Rahmenbuch. Abgeleitet von ng/tb/c1 (dort unverändert).
#
# GELAUFEN IN C2.15 (2026-11-29) - die Laufzeiten unten sind gemessen (build/erg/_sim_*.json): Raster 128 im Musterbetrieb
# 5,0 … 5,2 s je Unterrahmen, mit MAC 5,2 … 5,7 s; Raster 390/391 14,4 s (Muster) bzw. 17,0 s (MAC) je Unterrahmen.
#
# Jeder Schritt für sich in der Slice starten (CLAUDE.md "Rechenlast"; nie zwei gleichzeitig):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/c2 <schritt>
#   bau        Kompilat build/obj (Verilator -j 4, 33 s); braucht fpga_ng/sw/gen/symtab_ng2.h, symtab_ng3.h und
#              ng/rtl/rom/*.hex
#   bau_mac    Kompilat build/obj/Vtb_mac (bau_mac.sh: C-Seite mit HNAP_NG_MAC = 1, nur gcc, 4 s; nach bau)
#   sw         fpga_ng/sw: hnap_ng nativ mit NG_MAC=0 und =1, alles für ARM (arm-static-c2), Aufrufprüfung der Schalter (10 s)
#   teil1      Simulation ton_e, ton_b, ton_f, aus                 (4 nebeneinander; 200 … 236 s)
#   teil2      Simulation ton_sr, harq_dl, harq_ul, sr              (4 nebeneinander; 229 … 439 s)
#   teil3      Simulation st90, wortschwelle, zwang, rauschsprung   (4 nebeneinander; 435 … 480 s)
#   teil4      Simulation harq_14, ton_e_390                        (Raster 390/391, 2 nebeneinander; 477 und 431 s)
#   werte1 … werte4   Auswertung der Läufe des Teils (getrennt von der Simulation; je 10 … 25 s: Modellvergleich der Pakete
#              und des Sendestroms)
#   gegenprobe liest die Ergebnisse der Gegenproben in ng/tb/c1 und ng/tb/m2 (Prüfpunkte K9). Die Läufe selbst fahren die
#              Skripte dort, jeder Befehl einzeln in der Slice (gemessen 2026-11-29):
#                make -C ng/tb/c1 bau; make -C ng/tb/c1 bau_mac                                              (31 s, 3 s)
#                python3 ng/tb/c1/run_c1.py --sim muster_dl,muster_ul,muster_beide,sprung                    (262 s)
#                python3 ng/tb/c1/run_c1.py --sim ablage300,anmeldung,beide                                  (356 s)
#                python3 ng/tb/c1/run_c1.py --werte muster_dl,muster_ul,muster_beide,sprung,ablage300,anmeldung,beide (10 s)
#                make -C ng/tb/m2 lint; bash ng/tb/m2/bau.sh ng/tb/m2/build/obj                               (11 s, 34 s)
#                python3 ng/tb/m2/run_m2.py --sim stufen,last14,last14_390,muster7                           (446 s)
#                python3 ng/tb/m2/run_m2.py --werte stufen,last14,last14_390,muster7                         (6 s)
#   mut_bau    Kompilate der drei Mutanten (run_c2.py MUTANTEN: je eine geänderte Zeile in einer Kopie von ng/rtl; 102 s)
#   mutanten   ihre Läufe nebeneinander (harq_ul, harq_dl, ton_e) und die Auswertung, Prüfpunkte K10; löscht build/mut (460 s)
#   abschluss  ergebnis.txt aus build/erg/*.json; letzte Zeile NG_TB_RESULT c2 PASS|FAIL checks=<n> failed=<m>;
#              löscht Kompilate und alle Dateien über 1 MB in build/
#   Einzelne Läufe (Simulation und Auswertung in einem Schritt): make ton_e, ton_b, ton_f, ton_sr, aus, ton_e_390, harq_dl,
#              harq_ul, harq_14, st90, wortschwelle, zwang, sr, rauschsprung
#   plan_<lauf>  nur den Ablaufplan eines Laufs ausgeben (ohne Simulation)
#   clean      build/ entfernen
# Anderer Stand der ng_*-Module mit NG_RTL=<dir> wie in ng/tb/c1 (Ergebnisse dann in build_<Name>); mit einem Stand vor C2
# baut tb_c2.v nicht (Abgriffe d_c2_*, Kopf dort).

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
export NG_RTL
PY   := PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_c2.py
LAEUFE := ton_e ton_b ton_f ton_sr aus ton_e_390 harq_dl harq_ul harq_14 st90 wortschwelle zwang sr rauschsprung
TEIL1 := ton_e,ton_b,ton_f,aus
TEIL2 := ton_sr,harq_dl,harq_ul,sr
TEIL3 := st90,wortschwelle,zwang,rauschsprung
TEIL4 := harq_14,ton_e_390

.PHONY: all bau bau_mac sw teil1 teil2 teil3 teil4 werte1 werte2 werte3 werte4 gegenprobe mut_bau mutanten abschluss clean \
        $(LAEUFE) $(addprefix plan_,$(LAEUFE))

all: bau bau_mac sw teil1 werte1 teil2 werte2 teil3 werte3 teil4 werte4 gegenprobe mut_bau mutanten abschluss

bau:
	$(PY) --bau

bau_mac:
	$(PY) --bau-mac

sw:
	$(PY) --sw

teil1:
	$(PY) --sim $(TEIL1)

teil2:
	$(PY) --sim $(TEIL2)

teil3:
	$(PY) --sim $(TEIL3)

teil4:
	$(PY) --sim $(TEIL4)

werte1:
	$(PY) --werte $(TEIL1)

werte2:
	$(PY) --werte $(TEIL2)

werte3:
	$(PY) --werte $(TEIL3)

werte4:
	$(PY) --werte $(TEIL4)

$(LAEUFE):
	$(PY) --lauf $@

$(addprefix plan_,$(LAEUFE)):
	$(PY) --plan $(patsubst plan_%,%,$@)

gegenprobe:
	$(PY) --gegenprobe

mut_bau:
	$(PY) --mutanten-bau

mutanten:
	$(PY) --mutanten

abschluss:
	$(PY) --abschluss

clean:
	rm -rf $(HERE)/build
