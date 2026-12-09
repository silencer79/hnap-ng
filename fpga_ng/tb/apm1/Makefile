# tb/apm1/Makefile - AP-M1 Festkomma-Golden-Model Sendekette + Grundbausteine
# Ziel "all": Exit-Code 0 nur, wenn alle harten Abnahmekriterien erfüllt sind (run.py).
ROOT := $(abspath ../..)
PY   ?= python3

.PHONY: all quick sha clean

all: sha
	$(PY) run.py

quick: sha
	$(PY) run.py --quick

sha:
	cd $(ROOT)/ref/vectors && sha256sum -c --quiet SHA256SUMS

clean:
	rm -rf build
