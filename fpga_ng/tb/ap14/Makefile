# tb/ap14/Makefile - Abnahme AP-14 (hnap_fft64)
#
#   make all     alle Kriterien pruefen, RESULT.md neu schreiben; Exit-Code 0 nur, wenn alle
#                harten Kriterien erfuellt sind (Dauer: etwa 7 Minuten auf 24 Kernen, Simulationen parallel)
#   make synth   informative Out-of-context-Synthese (Vivado 2022.2) -> synth_result.txt
#   make clean   build/ entfernen
#
# Ablauf und Einzelpruefungen: run_ap14.sh. Messwerte: build/checks.txt, build/criteria.txt.

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado
S := $(HERE)/build/synth

.PHONY: all synth clean

all:
	bash $(HERE)/run_ap14.sh

synth:
	mkdir -p $(S)
	cd $(S) && $(VIVADO) -mode batch -nojournal -log $(S)/vivado.log -source $(HERE)/synth_ooc.tcl \
	    -tclargs $(FPGA) $(S)/out $(FPGA)/rtl/rom/twiddle64.hex $(FPGA)/rtl/rom/twiddle64_tx_s20p18.hex >$(S)/stdout.txt 2>&1
	cd $(S)/out && for f in *_summary.txt; do echo "[$${f%_summary.txt}]"; cat $$f; done >$(HERE)/synth_result.txt
	cat $(HERE)/synth_result.txt

clean:
	rm -rf $(HERE)/build
