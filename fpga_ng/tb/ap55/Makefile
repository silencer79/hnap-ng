# tb/ap55/Makefile - Abnahme AP-55 (ausführbare Inbetriebnahme-Checkliste für AP-60 mit H0–H12 und M1–M7,
# systemd-Vorlagen, Übertragung nach TV2/deploy/installiere.sh, DT-Hinweis)
#
#   make all     fährt run_ap55.py: K1 (Syntax unter dash, busybox sh, bash), K2 (h0_inventur.sh und messpunkte.sh
#                unter strace gegen einen nachgebildeten Baum: nur lesen), K3 (uebertrage.sh mit Attrappen für sshpass,
#                ssh, scp, sha256sum und file, Board als Verzeichnis, BOARD=192.0.2.1), K4 (systemd-analyze verify der
#                vier Instanzen an Kopien mit Stellvertretern, Inhalt, kein [Install]), K5 (ANLEITUNG.md gegen
#                sw/hnap_up.sh), K6 (dtc wie tb/ap50/run_ap50.py:122-127, DT-Knoten bytegleich), K7 (Mutanten),
#                K8 (rtl/ unverändert), S (Schnittstellen). Alles nur unter build/; kein Gerät, kein /dev/mem, kein
#                Netz (Netzwerkzeuge nur als Attrappen über absolute Pfade, Falle vorn in PATH), höchstens 8 Prozesse.
#                Protokoll build/protokoll.md, Messwerte build/summary.json; Exit 0 nur, wenn alle Prüfungen erfüllt
#                sind. AP55_OHNE_MUTANTEN=1 ist ein Entwicklungslauf und endet immer mit Exit 1.
#   make clean   build/ entfernen
# Kein AP-50-Lauf: die K12-Teilprüfung (sh -n sw/hnap_up.sh und dtc im Minimalbaum, tb/ap50/run_ap50.py:122-127)
# steht in K6; der volle AP-50-Lauf kommt im Gesamtlauf (KORREKTURPLAN.md "## AP-55" Aufgabe 10).
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PY ?= python3

.PHONY: all clean
all:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap55.py

clean:
	rm -rf $(HERE)/build
