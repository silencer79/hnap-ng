# Makefile - Einstiegspunkte fuer den HNAP-FPGA-Baum (AP-00)
#
#   make vectors   Pruefsummen der 238 Referenzvektoren (PLAN §1 Regel 7)
#   make test      alle Pakete: tb/run_all.sh (Exit-Code = Zahl fehlgeschlagener Pakete)
#   make ap00 ...  ein Paket: make -C tb/<paket> all
#   make lint      tools/lint.sh ueber jede rtl/hnap_*.v (Untermodule aus rtl/)
#   make clean     "make clean" in jedem Paketverzeichnis
#
# Alle Pfade relativ zu diesem Verzeichnis (= /home/kevin/claude-ralph/hnap/fpga).

FPGA   := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
REF    := $(FPGA)/ref
PKGS   := $(sort $(filter-out common,$(notdir $(patsubst %/Makefile,%,$(wildcard $(FPGA)/tb/*/Makefile)))))
RTL    := $(sort $(wildcard $(FPGA)/rtl/hnap_*.v))

.PHONY: help vectors test lint clean $(PKGS)

help:
	@sed -n '2,9p' $(FPGA)/Makefile

vectors:
	cd $(REF)/vectors && sha256sum -c --quiet SHA256SUMS
	@test "$$(wc -l < $(REF)/vectors/SHA256SUMS)" = 238
	@test "$$(find $(REF)/vectors -name '*.txt' | wc -l)" = 238
	@echo "vectors: 238 Dateien ok"

test: vectors
	bash $(FPGA)/tb/run_all.sh

$(PKGS):
	$(MAKE) -C $(FPGA)/tb/$@ all

lint:
	@if [ -z "$(RTL)" ]; then echo "lint: keine rtl/hnap_*.v vorhanden"; fi
	@rc=0; for f in $(RTL); do \
	    echo "== $$f"; \
	    $(FPGA)/tools/lint.sh -I $(FPGA)/rtl -y $(FPGA)/rtl -t $$(basename $$f .v) $$f || rc=1; \
	done; exit $$rc

clean:
	@for p in $(PKGS); do $(MAKE) -C $(FPGA)/tb/$$p clean || true; done
