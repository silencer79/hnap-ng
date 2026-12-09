# ng/tb/vorverz/Makefile - Prüfstand der Vorverzerrung ng/rtl/ng_vorverz.v (Stand C4r) gegen ng/sim/vorverz_fest.py
#
#   make all    K1 Lint, K2 Vektoren, K3 LAT, K4 Bau (vier Übersetzer) und Lauf; schreibt ergebnis.txt (letzte Zeile
#               NG_TB_RESULT vorverz PASS|FAIL checks=<n> failed=<m>), Exit 0 nur bei PASS; danach wird der
#               Verilator-Bauordner build/obj entfernt (Logs und Vektoren bleiben)
#   make synth  Out-of-context-Synthese und Implementierung nur von ng_vorverz (Vivado 2022.2, xc7z020clg400-1, 10 ns,
#               höchstens 4 Rechenfäden, etwa 2 min): synth_ooc.tcl -> synth.txt (LUT samt LUT als Speicher und
#               Schieberegister, FF, RAMB18, DSP48, Zeit; Grenzen aus ng/fpga/c4r_naht.md §2); letzte Zeile
#               NG_SYNTH_RESULT vorverz PASS|FAIL ...; danach bleiben in build/synth nur Berichte (*.rpt) und vivado.log
#   make clean  build/ entfernen
#
# Nur in der Slice und allein starten (CLAUDE.md, Rechenlast; vorher pgrep -af '[v]ivado' und df -h /):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/vorverz all
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/vorverz synth

HERE   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
NG     := $(abspath $(HERE)/../..)
SB     := $(HERE)/build/synth
UMG    := PYTHONDONTWRITEBYTECODE=1
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all synth clean

all:
	$(UMG) python3 $(HERE)/run_vorverz.py; rc=$$?; rm -rf $(HERE)/build/obj; exit $$rc

synth:
	rm -rf $(SB) $(HERE)/synth.txt
	mkdir -p $(SB)
	cd $(SB) && $(VIVADO) -mode batch -nojournal -log $(SB)/vivado.log -source $(HERE)/synth_ooc.tcl \
	    -tclargs $(NG) $(SB) $(HERE)/synth.txt > $(SB)/stdout.txt 2>&1; rc=$$?; \
	  rm -rf $(SB)/.Xil; \
	  find $(SB) -type f \( -name '*.dcp' -o -name '*.xdc' -o -name 'usage_statistics_webtalk*' \
	       -o -name 'stdout.txt' -o -size +1M \) -delete; \
	  tail -n 1 $(HERE)/synth.txt; \
	  test $$rc -eq 0 && tail -n 1 $(HERE)/synth.txt | grep -q '^NG_SYNTH_RESULT vorverz PASS'

clean:
	rm -rf $(HERE)/build
