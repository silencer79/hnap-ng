# tb/ap54/Makefile - Abnahme AP-54 (Hochlaufskript sw/hnap_up.sh nach der erprobten TETRA-Folge B1-B12 / H1-H10,
# POSIX und mit busybox prüfbar)
#
#   make all     fährt run_ap54.py: K1 (Syntax, verbotene Textstellen), K2 (48 Gutläufe unter strace gegen die
#                Sollfolge), K3 (Werkzeugaufrufe), K4 (VCXO-Rahmen), K5 (Abbruchpfade), K6 (pruefe im
#                Bibliotheksmodus), K7 (Integration mit dem echten, nativ gebauten hnapctl und einer HNAP_MEM-Datei),
#                K8 (stopp), K9 (Mutanten), K10 (rtl/ unverändert, sh -n) - jeweils unter dash, busybox sh und bash.
#                Nachschärfung 2026-11-25: K2T (Gutläufe mit dem Rückleseformat des ad9361-Treibers über
#                treiber_attrappe.py, Bind scheitert wie F12), K11 (Messpunkte mit Exit != 0, Inhalt der M2/M3-Filter),
#                Bind-Fehlerfälle in K2/K5, Vergleichsart je Attribut und stumm ohne Gerät in K6, in allen Läufen kein
#                Schreibzugriff außerhalb der Attrappen-Wurzel.
#                Alles nur unter build/; kein Gerät, kein /dev/mem, kein Netz, höchstens 4 Fälle gleichzeitig.
#                Protokoll build/protokoll.md, Messwerte build/summary.json; Exit 0 nur, wenn alle Prüfungen
#                erfüllt sind.
#   make clean   build/ entfernen
# Kein AP-50-Lauf: die K12-Teilprüfung 'sh -n sw/hnap_up.sh' (tb/ap50/run_ap50.py:123) ist K10; der volle AP-50-Lauf
# kommt im Gesamtlauf (KORREKTURPLAN.md "## AP-54" Aufgabe 18).
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PY ?= python3

.PHONY: all clean
all:
	cd $(HERE) && PYTHONDONTWRITEBYTECODE=1 $(PY) run_ap54.py

clean:
	rm -rf $(HERE)/build
