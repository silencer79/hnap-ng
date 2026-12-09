# tb/apm3/Makefile - AP-M3 Festkomma-Golden-Model Empfangs-Frontend
# Ziel "all": Exit-Code 0 nur, wenn alle harten Abnahmekriterien erfüllt sind (run.py); schreibt RESULT.md.
#   make all     Prüfsummen der Vektoren, Kanal-Sätze für die PER-Messung erzeugen (falls nicht vorhanden),
#                alle Kriterien prüfen
#   make quick   Teilmenge (jeder 10. PER-Satz, jeder 8. Lauf der Pegelprüfung), kein RESULT.md
#   make per     nur die Kanal-Sätze erzeugen (ref/gen_vectors_ext.sh per, 5 Seeds = 1205 Slots je Punkt, 182 MB)
#   make expect  Erwartungsdateien der Ebene B (f0...f3, m1...m5) für dl_mix und loop_mcs0 nach build/expect
#   make clean   build/ entfernen
ROOT  := $(abspath ../..)
PY    ?= python3
BUILD := build
PER   := $(BUILD)/per
NSEED ?= 5

.PHONY: all quick sha per expect clean

all: sha per
	PYTHONDONTWRITEBYTECODE=1 $(PY) run.py

quick: sha per
	PYTHONDONTWRITEBYTECODE=1 $(PY) run.py --quick

sha:
	cd $(ROOT)/ref/vectors && sha256sum -c --quiet SHA256SUMS
	cd $(ROOT)/ref/vectors_ext && sha256sum -c --quiet SHA256SUMS

per: $(PER)/SHA256SUMS
	cd $(PER) && sha256sum -c --quiet SHA256SUMS

$(PER)/SHA256SUMS:
	mkdir -p $(BUILD)
	bash $(ROOT)/ref/gen_vectors_ext.sh per $(PER) $(NSEED) > $(BUILD)/per_gen.log 2>&1

expect:
	PYTHONDONTWRITEBYTECODE=1 $(PY) $(ROOT)/model/hnap_fxp/rx_top.py ue $(ROOT)/ref/vectors/dl_mix/r0_rxin_i12.txt \
	    $(BUILD)/expect/dl_mix --assign $(ROOT)/ref/vectors/dl_mix/dl_assign.txt
	PYTHONDONTWRITEBYTECODE=1 $(PY) $(ROOT)/model/hnap_fxp/rx_top.py bs $(ROOT)/ref/vectors/loop_mcs0/b0_bs_rxin_i12.txt \
	    $(BUILD)/expect/loop_mcs0 --mcs 0

clean:
	rm -rf $(BUILD)
