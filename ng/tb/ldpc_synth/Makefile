# ng/tb/ldpc_synth/Makefile - Out-of-context-Synthese und Implementierung des LDPC-Kodierers ng_ldpc_enc und des
# LDPC-Decoders ng_ldpc_dec von HNAP-NG (je samt ROM ng_ldpc_rom und Speichern; Vivado 2022.2, xc7z020clg400-1,
# 10 ns, höchstens 4 Rechenfäden). Ein Vivado-Aufruf rechnet beide Tops nacheinander (etwa 3 min).
#
#   make all     synth_ooc.tcl -> ergebnis.txt (Fläche und Zeit je Top, Speicherprüfung, Vergleich mit Schätzung
#                und Reserve); letzte Zeile NG_SYNTH_RESULT ldpc PASS|FAIL checks=<n> failed=<m> ...; danach bleiben
#                in build/ nur Berichte (*.rpt), Kurzfassungen (*_summary.txt) und vivado.log
#   make clean   build/ entfernen
#
# Nur in der Slice und allein starten (CLAUDE.md, Rechenlast; vorher pgrep -af '[v]ivado' und df -h /):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_synth all

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
NG     := $(abspath $(HERE)/../..)
BAU    := $(HERE)/build
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all clean

all:
	rm -rf $(BAU) $(HERE)/ergebnis.txt
	mkdir -p $(BAU)
	cd $(BAU) && $(VIVADO) -mode batch -nojournal -log $(BAU)/vivado.log -source $(HERE)/synth_ooc.tcl \
	    -tclargs $(NG) $(BAU) $(HERE)/ergebnis.txt > $(BAU)/stdout.txt 2>&1; rc=$$?; \
	  rm -rf $(BAU)/.Xil; \
	  find $(BAU) -type f \( -name '*.dcp' -o -name '*.hex' -o -name '*.xdc' -o -name 'usage_statistics_webtalk*' \
	       -o -name 'stdout.txt' -o -size +1M \) -delete; \
	  tail -n 1 $(HERE)/ergebnis.txt; \
	  test $$rc -eq 0 && tail -n 1 $(HERE)/ergebnis.txt | grep -q '^NG_SYNTH_RESULT ldpc PASS'

clean:
	rm -rf $(BAU)
