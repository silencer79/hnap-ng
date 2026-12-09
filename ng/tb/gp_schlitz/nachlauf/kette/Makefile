# ng/tb/kette/Makefile - Prüfstand der ganzen Kette des HNAP-NG-Datenschlitzes:
#                        Nutzbytes -> ng_ldpc_enc -> ng_tx_slot -> Kanal im Prüfstand -> ng_rx_slot -> ng_ldpc_dec
#                        (ng_ldpc_rom gemeinsam; hnap_fft64, hnap_rx_ringbuf, hnap_rx_load, hnap_nco, hnap_cordic und
#                        hnap_divu aus fpga/rtl, unverändert)
#
#   make all     Modellkette (ng/sim/ldpc_fest.py + ng/sim/schlitz_fest.py), Verilator-Läufe mit 390/391 und mit 128
#                Takten je Abtastwert, Zeiten vom Schlitzende bis zu den dekodierten Bytes -> ergebnis.txt;
#                letzte Zeile NG_TB_RESULT kette PASS|FAIL checks=<n> failed=<m>; Exit-Code 0 nur bei PASS
#   make clean   build/ entfernen
#
# Schwere Läufe nur in der Slice starten (CLAUDE.md, Rechenlast):
#   systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/kette all

HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: all clean

all:
	PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 $(HERE)/run_kette.py

clean:
	rm -rf $(HERE)/build
