# ng/tb/schlitz_synth/Makefile - Out-of-context-Synthese und Implementierung des Schlitz-RTL von HNAP-NG: Sender
# ng_tx_slot und Empfänger ng_rx_slot (BEOB = 0), je samt der eingebundenen, unveränderten Module aus fpga/rtl
# (Vivado 2022.2, xc7z020clg400-1, 10 ns, höchstens 4 Rechenfäden). Ein Vivado-Aufruf rechnet beide Tops
# nacheinander (etwa 5 min).
#
#   make all       synth_ooc.tcl -> ergebnis.txt (Fläche und Zeitreserve je Modul, Vergleich mit der Schätzung aus
#                  ng/fpga/schlitz_architektur.md §6, Belegung des Bausteins mit LDPC); letzte Zeile
#                  NG_SYNTH_RESULT schlitz PASS|FAIL checks=<n> failed=<m> ...; danach bleiben in build/ nur Berichte
#                  (*.rpt), Kurzfassungen (*_summary.txt) und vivado.log
#   make board     wie all, aber mit dem Implementierungsablauf des Board-Baus (fpga/board/scripts/build_hw.tcl:122-125:
#                  place/route mit -directive Explore, phys_opt_design -directive AggressiveExplore);
#                  Ausgabe build_board/ (dort auch ergebnis.txt)
#   make clean     build/ und build_board/ entfernen
#
# Nur in der Slice und allein starten (CLAUDE.md, Rechenlast; vorher pgrep -af '[v]ivado' und df -h /):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/schlitz_synth all

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
NG     := $(abspath $(HERE)/../..)
FPGA   := $(abspath $(NG)/../fpga)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all board clean

define LAUF
	rm -rf $(1) $(2)
	mkdir -p $(1)
	cd $(1) && $(VIVADO) -mode batch -nojournal -log $(1)/vivado.log -source $(HERE)/synth_ooc.tcl \
	    -tclargs $(NG) $(FPGA) $(1) $(2) $(3) > $(1)/stdout.txt 2>&1; rc=$$?; \
	  rm -rf $(1)/.Xil; \
	  find $(1) -type f \( -name '*.dcp' -o -name '*.hex' -o -name '*.xdc' -o -name 'usage_statistics_webtalk*' \
	       -o -name 'stdout.txt' -o -size +1M \) -delete; \
	  tail -n 1 $(2); \
	  test $$rc -eq 0 && tail -n 1 $(2) | grep -q '^NG_SYNTH_RESULT schlitz PASS'
endef

all:
	$(call LAUF,$(HERE)/build,$(HERE)/ergebnis.txt,standard)

board:
	$(call LAUF,$(HERE)/build_board,$(HERE)/build_board/ergebnis.txt,board)

clean:
	rm -rf $(HERE)/build $(HERE)/build_board
