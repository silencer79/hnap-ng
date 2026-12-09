# tb/apm2/Makefile - AP-M2 Festkomma-Golden-Model Empfangs-Backend
# Ziel "all": Exit-Code 0 nur, wenn alle harten Abnahmekriterien erfüllt sind (run.py); schreibt RESULT.md.
#   make all     Prüfsummen der Vektoren, C-Hilfsprogramme bauen, alle Kriterien prüfen
#   make quick   Teilmenge der Stress-/Demapper-Vektoren, kein RESULT.md (zum Entwickeln)
#   make clean   build/ entfernen
ROOT   := $(abspath ../..)
PY     ?= python3
CC     ?= gcc
PREFIX := $(ROOT)/ref/prefix
BUILD  := build

.PHONY: all quick sha tools clean

all: sha tools
	PYTHONDONTWRITEBYTECODE=1 $(PY) run.py

quick: sha tools
	PYTHONDONTWRITEBYTECODE=1 $(PY) run.py --quick

sha:
	cd $(ROOT)/ref/vectors && sha256sum -c --quiet SHA256SUMS
	cd $(ROOT)/ref/vectors_ext && sha256sum -c --quiet SHA256SUMS

tools: $(BUILD)/vit_ref $(BUILD)/demap_ref

# Golden-Model-Hilfsprogramm (nur libc/libm)
$(BUILD)/vit_ref: $(ROOT)/model/c/vit_ref.c
	mkdir -p $(BUILD)
	$(CC) -std=gnu11 -O2 -Wall -Wextra -Werror -o $@.tmp $< -lm
	mv -f $@.tmp $@

# Referenz-Demapper: unveränderte liquid-Bibliothek der C-Referenz (ref/prefix), nur gelesen
$(BUILD)/demap_ref: demap_ref.c
	mkdir -p $(BUILD)
	$(CC) -std=gnu11 -O2 -Wall -Wextra -Werror -I$(PREFIX)/include -o $@.tmp $< -L$(PREFIX)/lib -Wl,-rpath,$(PREFIX)/lib -lliquid -lfec -lm
	mv -f $@.tmp $@

clean:
	rm -rf $(BUILD)
