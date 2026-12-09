# Makefile - AP-41 Board-Build (ohne Geraet)
#
#   make all      vollstaendige Abnahme: Lint, Stiftebene + Mutanten, Zeitstempelprobe /home/kevin/openwifi,
#                 Vivado-Lauf board/scripts/build_hw.tcl (frisches Projekt, ca. 10 min), Pruefung der Berichte,
#                 Gegenproben, RESULT.md. Exit 0 nur bei erfuellten Kriterien.
#   make nodbg    nach "all": Pruefung auf dem vorhandenen Bau wiederholen und (informativ) zusaetzlich einen Lauf
#                 mit HNAP_DBG = 0 (build/out_nodbg) bauen und pruefen
#   make recheck  Pruefung/Protokoll auf einem vorhandenen Vivado-Lauf (nur Entwicklung; vermerkt "wiederverwendet")
#   make clean    build/ entfernen
# NG: Bau in Abschnitten (je Befehl hoechstens 600 s, Rechnerregeln; jeden einzeln in hnap.slice starten):
#   make teil_synth   build/out neu, quellen.sha256, Kopie build/ng_quellen, Vivado bis post_synth.dcp (M1 rund 3 min)
#   make teil_place   NG (Stand M2): opt_design, place_design, phys_opt_design bis post_place.dcp
#   make teil_impl    Verdrahtung, post_route.dcp, Berichte, Zeitpruefung (seit M2 nach teil_place)
#   make teil_bit     Bitstrom, .xsa, .bit.bin                                     (rund 1 min)
#   make recheck      danach Lint, Stiftebene, Pruefung, Gegenproben, RESULT.md
#   make recheck NG_STAND=<dir>   dasselbe, Lint mit dem gebauten Stand der ng/rtl-Module aus <dir> (zuerst gesucht;
#                     Bau Stand M1: <hnap>/ng/tb/m1/build/m1_quellen, Pruefsummen = build/out/quellen.sha256)
# C2.4: anderer Quellstand der NG-Module und Tafeln mit NG_RTL=<dir> bei JEDEM Schritt (teil_synth … recheck; make gibt
#   die Variable an run_ap41.py weiter, Vorgabe <hnap>/ng/rtl), z. B. Messbau C1b:
#   make teil_synth NG_RTL=<hnap>/ng/stand/c1b_rtl … make recheck NG_RTL=<hnap>/ng/stand/c1b_rtl NG_STAND=<build>/ng_quellen
# Ergebnisse: build/ (Berichte, Bitstrom unter build/out/), Protokoll RESULT.md.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
export NG_RTL

.PHONY: all nodbg recheck clean teil_synth teil_place teil_impl teil_bit

teil_synth:
	python3 $(HERE)/run_ap41.py --teil synth

teil_place:
	python3 $(HERE)/run_ap41.py --teil place

teil_impl:
	python3 $(HERE)/run_ap41.py --teil impl

teil_bit:
	python3 $(HERE)/run_ap41.py --teil bit

all:
	python3 $(HERE)/run_ap41.py

nodbg:
	python3 $(HERE)/run_ap41.py --reuse --nodbg

recheck:
	python3 $(HERE)/run_ap41.py --reuse $(if $(NG_STAND),--ng-stand $(NG_STAND))

clean:
	rm -rf $(HERE)/build
