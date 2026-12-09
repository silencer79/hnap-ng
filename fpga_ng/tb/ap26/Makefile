# tb/ap26/Makefile - Abnahme AP-26 (rtl/hnap_eq_track.v, rtl/hnap_ctx_ram.v)
#
#   make all     alle Kriterien pruefen; Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind
#                (Messwerte: build/checks.txt, build/run/*.rpt; Protokoll RESULT.md)
#   make synth   informative Out-of-context-Synthese (Vivado 2022.2) -> synth_result.txt
#   make clean   build/ entfernen

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA := $(abspath $(HERE)/../..)
VIVADO ?= /opt/Xilinx/Vivado/2022.2/bin/vivado

.PHONY: all synth clean

all:
	PYTHONDONTWRITEBYTECODE=1 python3 $(HERE)/run_ap26.py

synth:
	mkdir -p $(HERE)/build_synth
	cd $(HERE)/build_synth && $(VIVADO) -mode batch -nojournal -log vivado.log -source $(HERE)/synth_ooc.tcl \
	    -tclargs $(FPGA) $(HERE)/build_synth >stdout.txt 2>&1
	cat $(HERE)/build_synth/summary.txt >$(HERE)/synth_result.txt
	cat $(HERE)/synth_result.txt

clean:
	rm -rf $(HERE)/build $(HERE)/build_synth
