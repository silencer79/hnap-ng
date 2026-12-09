# LDPC-Basisgraphen (5G NR, 3GPP TS 38.212)

`5G_bg1.csv` und `5G_bg2.csv` stammen aus NVIDIA Sionna (https://github.com/NVlabs/sionna) und stehen unter der
Apache License 2.0 (`LICENSE-Apache-2.0`). Sie enthalten die Basisgraphen 1 und 2 aus 3GPP TS 38.212, Tabellen 5.3.2-2
und 5.3.2-3. Gelesen werden sie von `ng/sim/nrldpc.py` (`lade_sionna`), daraus erzeugt `ng/rtl/gen/ldpc_rom.py` die
ROM-Inhalte des LDPC-Wegs.

Die Gegenprobe mit einer zweiten Quelle (`lade_srsran`, `ng/ext/srsran_bg/base_graph.c` aus srsRAN, AGPL-3.0) ist
nicht im Repo. Wer sie braucht, legt die Datei aus srsRAN selbst dort ab.

---

`5G_bg1.csv` and `5G_bg2.csv` are taken from NVIDIA Sionna (Apache License 2.0, see `LICENSE-Apache-2.0`) and hold the
5G NR LDPC base graphs of 3GPP TS 38.212.
