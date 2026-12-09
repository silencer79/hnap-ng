# AP-22 – Sendekette komplett (`hnap_tx_ctl`, `hnap_tx_top`) – Protokoll

Erzeugt von `tb/ap22/run_ap22.py` (Aufruf `make -C tb/ap22 all`) am 2026-11-24 21:59, Laufzeit 413 s. Alle Zahlen sind in diesem Lauf gemessen; Einzelprüfungen in `build/checks.txt`.

**Gesamtergebnis: alle Kriterien erfüllt** (384 Einzelprüfungen, 0 fehlgeschlagen; Exit-Code 0)

## 1. Kriterien

| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen |
|---|---|---|---|---|
| K0 | Regel 1/7 | Vektorbestand (Prüfsummen) und HNAP-Quellbaum unverändert; C-Empfänger vorhanden; Stimulus/Sollwerte erzeugt | **erfüllt** | 18, davon 0 fehlgeschlagen |
| K1 | PLAN | Abtaststrom über alle Subframes: `s6` exakt (Ebene A, alle 10 Vektorsätze; inkl. Pilotwerte und PN-Phase über zwei Frames von `dl_mix`) | **erfüllt** | 11, davon 0 fehlgeschlagen |
| K2 | PLAN | `s7` = Model exakt (Ebene B, `tx.py`, ganzer Strom inkl. Anlauf, Zusatz-Subframes, Sättigungsmarken; alle Läufe) | **erfüllt** | 31, davon 0 fehlgeschlagen |
| K3 | PLAN | `s7` gegen C ±1 LSB (Vektorfenster), I12 ≤ 0,1 % je Satz, Präambeln exakt | **erfüllt** | 29, davon 0 fehlgeschlagen |
| K4 | PLAN | Symbol für Symbol lückenlos: jedes Symbol 68 Abtastwerte (auch `zero`), je Symbol ein Auftrag, kein Unterlauf, `tx_stb` 3 Takte nach `tb_stb` | **erfüllt** | 31, davon 0 fehlgeschlagen |
| K5 | PLAN [Stufe 1] | fehlendes COMMIT → nur Piloten/Null-DLCTRL und `late_commit`, IRQ `LATE` und `ERR`, `CNT_LATE`; verworfenes COMMIT → `CNT_COMMIT_DROP`, `valid` gelöscht | **erfüllt** | 8, davon 0 fehlgeschlagen |
| K6 | PLAN | HDL-TX → C-RX: der unveränderte C-Empfänger (`inject`) dekodiert die HDL-Abtastwerte von `dl_mix` mit 59/59 Slots CRC-richtig und bytegleich (zusätzlich `dl_mcs0…6`) | **erfüllt** | 8, davon 0 fehlgeschlagen |
| K7 | PLAN | UE-Abtastwerte von `ul_mix`/`ul_rach` gleich den Vektoren außerhalb der dokumentierten Maske | **erfüllt** | 3, davon 0 fehlgeschlagen |
| K8 | PLAN [Review] | UE: kein zweites Senden ohne erneutes COMMIT; ohne zuweisendes DLCTRL trotz gültigem Deskriptor kein Senden; vor Epoche nichts; RA-Burst nur nach `send_ra`, genau einmal, auf UL-Symbolen 50…53 von Subframe 0 | **erfüllt** | 11, davon 0 fehlgeschlagen |
| K9 | Regel 5 | Strobe-Vertrag: 128 fest und 390/391 dateigleich; Software-Pausen/AXI-Reihenfolge ohne Einfluss | **erfüllt** | 16, davon 0 fehlgeschlagen |
| K10 | Regel 6 | Budget: jeder Auftrag vor dem nächsten Symbol fertig, Antwort auf die PTT-Vorschau vor dem nächsten `tb_stb`, kein FIFO-Überlauf, Mapper nicht vor der OFDM-Annahme; PTT deckt jedes gesendete Symbol | **erfüllt** | 93, davon 0 fehlgeschlagen |
| K11 | Regel 4 | drei Werkzeugstufen (iverilog, Verilator, xvlog); Übersetzen und alle Simulationen ohne Abbruch | **erfüllt** | 39, davon 0 fehlgeschlagen |
| K12 | Regel 3 | Gegenproben: verfälschte Soll-/Istwerte, verfälschter Stimulus, verfälschter HDL-Strom am C-Empfänger und RTL-Mutanten werden erkannt | **erfüllt** | 58, davon 0 fehlgeschlagen |
| K13 | zusätzlich | zweiter Simulator: Icarus und Verilator dateigleich | **erfüllt** | 3, davon 0 fehlgeschlagen |
| K14 | zusätzlich | Übersteuerung (`CNT_TX_SAT`, `ERR_STATUS.tx_sat`, `COMPAT.tx_wrap`), Fehlkonfiguration `LATCH_LEAD = 1` (Budgetfehler ohne Hängenbleiben), übersprungener Latch-Punkt | **erfüllt** | 25, davon 0 fehlgeschlagen |

## 2. Messwerte je Vektorsatz (Lauf 128 Takte je Abtastwert, Verilator; 390/391 dateigleich)

Ebene A: `s6` gegen `round(s6_ifft_in·8196·256)` je Bin (IFFT-Eingang des RTL), `s7` gegen `s7_time_i16.txt`; Ebene B gegen `model/hnap_fxp/tx.py` über den ganzen Strom (Anlauf K < 8, Vektorfenster, Zusatz-Subframes).

| Satz | Symbole (Strom) | Vektorfenster K | s6-Bins A | Abw. | Pilot-Bins | Abw. | PN-Subframes | s7-Werte A | max \|ΔI16\| | ΔI16≠0 | I12 versch. | Anteil | maskiert Bins/Symbole | s7 B Werte | Abw. | C-RX Slots ok/erwartet |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| dl_mix | 1728 | 8…23 | 65152 | 0 | 3840 | 0 | 16 | 139264 | 1 | 1211 | 65 | 0.0467 % | 0 / 0 | 235008 | 0 | 59/59 |
| dl_mcs0 | 640 | 8…9 | 8000 | 0 | 480 | 0 | 2 | 17408 | 1 | 126 | 7 | 0.0402 % | 0 / 0 | 87040 | 0 | 4/4 |
| dl_mcs1 | 640 | 8…9 | 8000 | 0 | 480 | 0 | 2 | 17408 | 1 | 142 | 7 | 0.0402 % | 0 / 0 | 87040 | 0 | 4/4 |
| dl_mcs2 | 640 | 8…9 | 8000 | 0 | 480 | 0 | 2 | 17408 | 1 | 183 | 7 | 0.0402 % | 0 / 0 | 87040 | 0 | 4/4 |
| dl_mcs3 | 640 | 8…9 | 8000 | 0 | 480 | 0 | 2 | 17408 | 1 | 169 | 6 | 0.0345 % | 0 / 0 | 87040 | 0 | 4/4 |
| dl_mcs4 | 640 | 8…9 | 8000 | 0 | 480 | 0 | 2 | 17408 | 1 | 137 | 8 | 0.0460 % | 0 / 0 | 87040 | 0 | 4/4 |
| dl_mcs5 | 640 | 8…9 | 8000 | 0 | 480 | 0 | 2 | 17408 | 1 | 115 | 8 | 0.0460 % | 0 / 0 | 87040 | 0 | 4/4 |
| dl_mcs6 | 640 | 8…9 | 8000 | 0 | 480 | 0 | 2 | 17408 | 1 | 135 | 8 | 0.0460 % | 0 / 0 | 87040 | 0 | 4/4 |
| ul_mix | 1856 | 8…23 | 65483 | 0 | 3280 | 0 | 16 | 136272 | 1 | 1032 | 57 | 0.0418 % | 53 / 22 | 252416 | 0 | – |
| ul_rach | 1600 | 16…16 | 3776 | 0 | 8 | 0 | 1 | 8432 | 1 | 2 | 0 | 0.0000 % | 0 / 2 | 217600 | 0 | – |

**HDL-TX → C-RX (`dl_mix`):** Strom K = 8…23 (69 632 Abtastwerte, I12 = I16 >> 4) → `hnap_vecdump inject --assign dl_assign.txt --expect s1_fecin_bytes.txt`: Slots CRC ok **59** von 59 erwartet, CRC-Fehler 0, Nutzdaten abweichend 0; DLCTRL 15/0, Sync-Info 2/0, Synchronisationen 2. Verlängert um X1…X3 (K = 24…26): DLCTRL 18 ok/0 Fehler, Slots 63/63.

## 3. Registerprotokoll der Software (LOG-Befehle, je Szenario)

| Lauf | Kennung | Adresse | gelesen | Soll (Maske) |
|---|---:|---|---|---|
| dl_mix_m0 | 1 | 0x128 | 0x00000000 | 0x0 (0xFFFFFFFF) |
| dl_mix_m0 | 2 | 0x048 | 0x00000000 | 0x0 (0xFF) |
| dl_mix_m0 | 3 | 0x0B0 | 0x00000010 | 0x0 (0xFF04) |
| dl_mix_m0 | 4 | 0x048 | 0x00000001 | 0x1 (0xFF) |
| dl_mix_m0 | 5 | 0x128 | 0x00000001 | 0x1 (0xFFFFFFFF) |
| dl_mix_m0 | 6 | 0x0B0 | 0x00000124 | 0x104 (0xFF04) |
| dl_mix_m0 | 7 | 0x0B0 | 0x00000110 | 0x100 (0xFF04) |
| dl_mix_m0 | 14 | 0x0A0 | 0xC0B0A090 | 0x80808080 (0x80808080) |
| dl_mix_m0 | 8 | 0x0A0 | 0x40302010 | 0x0 (0x80808080) |
| dl_mix_m0 | 9 | 0x048 | 0x00000001 | 0x1 (0xFF) |
| dl_mix_m0 | 10 | 0x12C | 0x00000001 | 0x1 (0xFFFFFFFF) |
| dl_mix_m0 | 11 | 0x128 | 0x00000002 | 0x2 (0xFFFFFFFF) |
| dl_mix_m0 | 12 | 0x0B0 | 0x00000224 | 0x204 (0xFF04) |
| dl_mix_m0 | 13 | 0x138 | 0x00000000 | 0x0 (0xFFFFFFFF) |
| ul_mix_m0 | 1 | 0x128 | 0x00000000 | 0x0 (0xFFFFFFFF) |
| ul_mix_m0 | 2 | 0x0A0 | 0x00300010 | 0x0 (0x80808080) |
| ul_mix_m0 | 3 | 0x128 | 0x00000000 | 0x0 (0xFFFFFFFF) |
| ul_mix_m0 | 4 | 0x128 | 0x00000001 | 0x1 (0xFFFFFFFF) |
| ul_mix_m0 | 5 | 0x048 | 0x00000001 | 0x1 (0xFF) |
| ul_mix_m0 | 6 | 0x12C | 0x00000000 | 0x0 (0xFFFFFFFF) |
| ul_mix_m0 | 7 | 0x138 | 0x00000000 | 0x0 (0xFFFFFFFF) |
| ul_rach_m0 | 1 | 0x084 | 0x00000000 | 0x0 (0x10000) |
| ul_rach_m0 | 2 | 0x084 | 0x00000007 | 0x7 (0x1FFFF) |
| ul_rach_m0 | 3 | 0x128 | 0x00000000 | 0x0 (0xFFFFFFFF) |
| sat_m0 | 1 | 0x138 | 0x0000000E | 0xE (0xFFFFFFFF) |
| sat_m0 | 2 | 0x048 | 0x00000010 | 0x10 (0xFF) |
| sat_m0 | 3 | 0x138 | 0x0000001C | 0x1C (0xFFFFFFFF) |
| sat_m0 | 4 | 0x048 | 0x00000010 | 0x10 (0xFF) |
| fault_m0 | 1 | 0x048 | 0x00000080 | 0x80 (0xFF) |
| fault_m0 | 2 | 0x048 | 0x00000000 | 0x0 (0xFF) |
| fault_m0 | 3 | 0x128 | 0x00000000 | 0x0 (0xFFFFFFFF) |

## 4. Takte, Budget, Strobe-Vertrag

| Lauf | Takte je Abtastwert | Software | Takte | Symbole | IFFT | Coder | Latch | max Coder | max Mapper | max Auftrag→fertig | max Annahme nach sym_start | max la nach tb_stb | FIFO max | Laufzeit |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dl_mcs0_m0 | 128 | dicht | 5570716 | 640 | 117 | 11 | 10 | 1136 | 225 | 779 | 13 | 10 | 1 | 4.5 s |
| dl_mcs0_m1 | 390/391 | dicht | 16994978 | 640 | 117 | 11 | 10 | 1136 | 225 | 779 | 13 | 10 | 1 | 14.3 s |
| dl_mcs1_m0 | 128 | dicht | 5570716 | 640 | 117 | 11 | 10 | 1251 | 225 | 779 | 13 | 10 | 1 | 4.8 s |
| dl_mcs1_m1 | 390/391 | dicht | 16994978 | 640 | 117 | 11 | 10 | 1251 | 225 | 779 | 13 | 10 | 1 | 14.6 s |
| dl_mcs2_m0 | 128 | dicht | 5570716 | 640 | 117 | 11 | 10 | 2270 | 305 | 859 | 13 | 10 | 1 | 5.1 s |
| dl_mcs2_m1 | 390/391 | dicht | 16994978 | 640 | 117 | 11 | 10 | 2270 | 305 | 859 | 13 | 10 | 1 | 14.5 s |
| dl_mcs3_m0 | 128 | dicht | 5570716 | 640 | 117 | 11 | 10 | 2510 | 305 | 859 | 13 | 10 | 1 | 4.9 s |
| dl_mcs3_m1 | 390/391 | dicht | 16994978 | 640 | 117 | 11 | 10 | 2510 | 305 | 859 | 13 | 10 | 1 | 14.4 s |
| dl_mcs4_m0 | 128 | dicht | 5570716 | 640 | 117 | 11 | 10 | 3404 | 385 | 939 | 13 | 10 | 1 | 4.8 s |
| dl_mcs4_m1 | 390/391 | dicht | 16994978 | 640 | 117 | 11 | 10 | 3404 | 385 | 939 | 13 | 10 | 1 | 14.3 s |
| dl_mcs5_m0 | 128 | dicht | 5570716 | 640 | 117 | 11 | 10 | 3771 | 385 | 939 | 13 | 10 | 1 | 4.5 s |
| dl_mcs5_m1 | 390/391 | dicht | 16994978 | 640 | 117 | 11 | 10 | 3771 | 385 | 939 | 13 | 10 | 1 | 14.1 s |
| dl_mcs6_m0 | 128 | dicht | 5570716 | 640 | 117 | 11 | 10 | 4538 | 465 | 1019 | 13 | 10 | 1 | 4.6 s |
| dl_mcs6_m1 | 390/391 | dicht | 16994978 | 640 | 117 | 11 | 10 | 4538 | 465 | 1019 | 13 | 10 | 1 | 14.3 s |
| dl_mix_m0 | 128 | dicht | 15040668 | 1728 | 1155 | 89 | 27 | 4538 | 465 | 1019 | 13 | 10 | 1 | 12.1 s |
| dl_mix_m1 | 390/391 | dicht | 45885730 | 1728 | 1155 | 89 | 27 | 4538 | 465 | 1019 | 13 | 10 | 1 | 37.5 s |
| dl_mix_p1m0 | 128 | Pausen | 15040668 | 1728 | 1155 | 89 | 27 | 4538 | 465 | 1019 | 13 | 10 | 1 | 12.4 s |
| fault_m0 | 128 | dicht | 8913052 | 1024 | 303 | 25 | 15 | 4538 | 465 | 1019 | 13 | 10 | 1 | 7.5 s |
| fault_m1 | 390/391 | dicht | 27191714 | 1024 | 303 | 25 | 15 | 4538 | 465 | 1019 | 13 | 10 | 1 | 22.3 s |
| fault_p1m1 | 390/391 | Pausen | 27191714 | 1024 | 303 | 25 | 15 | 4538 | 465 | 1019 | 13 | 10 | 1 | 22.3 s |
| iv_dl_mcs0_m0 | 128 | dicht | 5570716 | 640 | 117 | 11 | 10 | 1136 | 225 | 779 | 13 | 10 | 1 | 260.6 s |
| iv_fault_m0 | 128 | dicht | 8913052 | 1024 | 303 | 25 | 15 | 4538 | 465 | 1019 | 13 | 10 | 1 | 390.1 s |
| iv_sat_m0 | 128 | dicht | 5570716 | 640 | 117 | 6 | 10 | 4538 | 465 | 1019 | 13 | 10 | 1 | 257.1 s |
| sat_m0 | 128 | dicht | 5570716 | 640 | 117 | 6 | 10 | 4538 | 465 | 1019 | 13 | 10 | 1 | 4.9 s |
| sat_m1 | 390/391 | dicht | 16994978 | 640 | 117 | 6 | 10 | 4538 | 465 | 1019 | 13 | 10 | 1 | 14.0 s |
| ul_mix_m0 | 128 | dicht | 16452380 | 1890 | 816 | 62 | 203 | 4538 | 465 | 1019 | 4 | 10 | 1 | 14.1 s |
| ul_mix_m1 | 390/391 | dicht | 50192555 | 1890 | 816 | 62 | 203 | 4538 | 465 | 1019 | 4 | 10 | 1 | 41.6 s |
| ul_mix_p1m1 | 390/391 | Pausen | 50192555 | 1890 | 816 | 62 | 203 | 4538 | 465 | 1019 | 4 | 10 | 1 | 41.4 s |
| ul_rach_m0 | 128 | dicht | 14224156 | 1634 | 1 | 1 | 175 | 74 | 193 | 747 | 4 | 10 | 1 | 11.9 s |
| ul_rach_m1 | 390/391 | dicht | 43394731 | 1634 | 1 | 1 | 175 | 74 | 193 | 747 | 4 | 10 | 1 | 35.6 s |
| ul_rach_p1m0 | 128 | Pausen | 14224156 | 1634 | 1 | 1 | 175 | 74 | 193 | 747 | 4 | 10 | 1 | 11.7 s |

Coder je Auftrag (Annahme → `done`, `dl_mix`): 0:0: 1136, 0:1: 1251, 0:2: 2270, 0:3: 2510, 0:4: 3404, 0:5: 3771, 0:6: 4538, 1:0: 128, 2:0: 74. Budget je Symbol bei `CPS_MIN`: 68 × 128 = 8704 Takte; Symbol-Auftrag (Annahme → `job_done`) höchstens 1019 Takte, angenommen höchstens 13 Takte nach `tx_sym_start`.

## 5. Gegenproben und Mutanten (K12)

| Probe | erkannt | Messwert |
|---|---|---|
| soll_model_s7_plus1 | ja | s7b_abw=1 |
| soll_c_s6_pilotvorzeichen | ja | s6a_abw=1,pilot_abw=1 |
| soll_c_s7_plus2 | ja | groesser1=1,max=2 |
| soll_c_praeambel_plus1 | ja | pre_abw=1 |
| soll_registerwert | ja | register_falsch=1 |
| ist_abtastwert_bit | ja | s7b_abw=1,s7a d16=127 |
| neg_nocommit | ja | s7b=7822,s6b=2034,s6a=2034 |
| neg_nibble | ja | s7b=270,s6b=17,s6a=17 |
| neg_noassign | ja | s7b=7729,s6b=2279,s6a=2279 |
| c_empfaenger_verfaelschter_slot | ja | Slots CRC ok 3, fail 1, Nutzdaten abw. 1 |

RTL-Mutanten (je eine Änderung in einer Kopie von `hnap_tx_ctl.v`; Läufe dl_mcs0, fault, ul_rach, ul_mix, 128 Takte):

| Mutant | Änderung | erkannt | wo (Lauf: Prüfung) |
|---|---|---|---|
| M1 | PN-Neubeginn nach Sendepause fehlt | ja | fault:s7b_bad+s6b_bad |
| M2 | BS: lat_need immer 1 | ja | dl_mcs0:register+N_EV_LATE; fault:register+N_EV_LATE |
| M3 | UE: Zuweisung aus dem DLCTRL ignoriert | ja | ul_rach:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+pre_bad+len_bad+zero_bad+register+N_EV_LATE; ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+len_bad+register+N_EV_LATE |
| M4 | UE: Freigabe ohne tx_pend = 0 | ja | ul_mix:s7b_bad+s6b_bad+zero_bad |
| M16 | UE: Freigabe sofort mit epoch_valid (Wettlauf mit der Sollversatz-Berechnung) | ja | ul_mix:s7b_bad+s6b_bad+zero_bad |
| M5 | Auftrag fuer Symbol p statt p + 1 | ja | dl_mcs0:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+pre_bad+ord_missing+N_ORDSEQ_BAD; fault:s7b_bad+s6b_bad+ord_missing+register+N_ERRVEC2+N_ERRVEC3+N_ORDSEQ_BAD; ul_rach:s7b_bad+s7a_gt1+pre_bad+ptt_on_bad+zero_bad+N_ORDSEQ_BAD; ul_mix:s7b_bad+s7a_gt1+ptt_on_bad+zero_bad+N_ORDSEQ_BAD |
| M6 | Mapper: sym_first nie gesetzt | ja | dl_mcs0:s7b_bad+s6b_bad+s6a_bad+s7a_gt1; fault:s7b_bad+s6b_bad; ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1 |
| M7 | MCS aus der falschen Paritaet | ja | fault:s7b_bad+s6b_bad; ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1 |
| M8 | RA-Burst ohne send_ra | ja | ul_rach:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+N_RA_DONE; ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+register+N_ERRVEC2+N_ERRVEC3+N_RA_DONE |
| M9 | ue_ra_done fehlt | ja | ul_rach:s7b_bad+s6b_bad+zero_bad+register+N_RA_DONE |
| M10 | DLCTRL-Nibbles aus der falschen Paritaet | ja | dl_mcs0:s7b_bad+s6b_bad+s6a_bad+s7a_gt1; fault:s7b_bad+s6b_bad |
| M11 | BS: Subframe-Freigabe nicht verbraucht | ja | fault:s7b_bad+s6b_bad+zero_bad+register+N_ERRVEC2 |
| M12 | verspaeteter Kanal wird nicht aufgegeben | ja | fault:s7b_bad+s6b_bad+zero_bad+N_ERRVEC2 |
| M13 | PTT-Vorschau: la_on immer 0 | ja | ul_rach:ptt_on_bad; ul_mix:ptt_on_bad |
| M14 | UE: Latch-Maske immer Slot 0 | ja | ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+register |
| M15 | Ergebnis eines aufgegebenen Coder-Auftrags wird uebernommen | ja | fault:s7b_bad+s6b_bad+zero_bad+N_ERRVEC2 |

## 6. Einzelprüfungen

```
K0 PASS sha256_vektoren rc=0
K0 PASS hnap_quellbaum_unveraendert rc=0,zeilen=0
K0 PASS c_empfaenger_vorhanden /home/kevin/claude-ralph/hnap/fpga/ref/build/harness/hnap_vecdump
K11 PASS lint_hnap_tx_ctl HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K11 PASS lint_hnap_tx_top HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K11 PASS lint_tb_ap22 HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K0 PASS prep_dl_mix dl:dl_mix -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/dl_mix: kend 27, 1728 Symbole, Vektorfenster K 8...23
K0 PASS prep_dl_mcs0 dl:dl_mcs0 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/dl_mcs0: kend 10, 640 Symbole, Vektorfenster K 8...9
K0 PASS prep_dl_mcs1 dl:dl_mcs1 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/dl_mcs1: kend 10, 640 Symbole, Vektorfenster K 8...9
K0 PASS prep_dl_mcs2 dl:dl_mcs2 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/dl_mcs2: kend 10, 640 Symbole, Vektorfenster K 8...9
K0 PASS prep_dl_mcs3 dl:dl_mcs3 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/dl_mcs3: kend 10, 640 Symbole, Vektorfenster K 8...9
K0 PASS prep_dl_mcs4 dl:dl_mcs4 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/dl_mcs4: kend 10, 640 Symbole, Vektorfenster K 8...9
K0 PASS prep_dl_mcs5 dl:dl_mcs5 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/dl_mcs5: kend 10, 640 Symbole, Vektorfenster K 8...9
K0 PASS prep_dl_mcs6 dl:dl_mcs6 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/dl_mcs6: kend 10, 640 Symbole, Vektorfenster K 8...9
K0 PASS prep_ul_mix ul:ul_mix -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/ul_mix: kend 29, 1856 Symbole, Vektorfenster K 8...23
K0 PASS prep_ul_rach rach:ul_rach -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/ul_rach: kend 25, 1600 Symbole, Vektorfenster K 16...16
K0 PASS prep_sat sat:dl -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/sat: kend 10, 640 Symbole, Vektorfenster K 8...9
K0 PASS prep_fault fault:dl_mcs6 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/fault: kend 16, 1024 Symbole, Vektorfenster K 8...7
K0 PASS prep_neg_nocommit dl:dl_mcs1 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/neg_nocommit: kend 10, 640 Symbole, Vektorfenster K 8...9
K0 PASS prep_neg_nibble dl:dl_mix -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/neg_nibble: kend 27, 1728 Symbole, Vektorfenster K 8...23
K0 PASS prep_neg_noassign ul:ul_mix -> /home/kevin/claude-ralph/hnap/fpga/tb/ap22/build/prep/neg_noassign: kend 29, 1856 Symbole, Vektorfenster K 8...23
K11 PASS verilator_binary rc=0,12s
K11 PASS iverilog_kompilat rc=0
K12 PASS mutant_M1_anwendbar Fundstellen=1
K12 PASS mutant_M2_anwendbar Fundstellen=1
K12 PASS mutant_M3_anwendbar Fundstellen=1
K12 PASS mutant_M4_anwendbar Fundstellen=1
K12 PASS mutant_M16_anwendbar Fundstellen=1
K12 PASS mutant_M5_anwendbar Fundstellen=1
K12 PASS mutant_M6_anwendbar Fundstellen=1
K12 PASS mutant_M7_anwendbar Fundstellen=1
K12 PASS mutant_M8_anwendbar Fundstellen=1
K12 PASS mutant_M9_anwendbar Fundstellen=1
K12 PASS mutant_M10_anwendbar Fundstellen=1
K12 PASS mutant_M11_anwendbar Fundstellen=1
K12 PASS mutant_M12_anwendbar Fundstellen=1
K12 PASS mutant_M13_anwendbar Fundstellen=1
K12 PASS mutant_M14_anwendbar Fundstellen=1
K12 PASS mutant_M15_anwendbar Fundstellen=1
K12 PASS mutant_M6_uebersetzt rc=0
K12 PASS mutant_M4_uebersetzt rc=0
K12 PASS mutant_M16_uebersetzt rc=0
K12 PASS mutant_M5_uebersetzt rc=0
K12 PASS mutant_M2_uebersetzt rc=0
K12 PASS mutant_M7_uebersetzt rc=0
K12 PASS mutant_M8_uebersetzt rc=0
K12 PASS mutant_M1_uebersetzt rc=0
K12 PASS mutant_M3_uebersetzt rc=0
K12 PASS mutant_M12_uebersetzt rc=0
K12 PASS mutant_M10_uebersetzt rc=0
K12 PASS mutant_M9_uebersetzt rc=0
K12 PASS mutant_M15_uebersetzt rc=0
K12 PASS mutant_M13_uebersetzt rc=0
K12 PASS mutant_M11_uebersetzt rc=0
K12 PASS mutant_M14_uebersetzt rc=0
K11 PASS sim_dl_mix_m0 rc=0,12.1s
K11 PASS sim_dl_mix_m1 rc=0,37.5s
K11 PASS sim_dl_mcs0_m0 rc=0,4.5s
K11 PASS sim_dl_mcs0_m1 rc=0,14.3s
K11 PASS sim_dl_mcs1_m0 rc=0,4.8s
K11 PASS sim_dl_mcs1_m1 rc=0,14.6s
K11 PASS sim_dl_mcs2_m0 rc=0,5.1s
K11 PASS sim_dl_mcs2_m1 rc=0,14.5s
K11 PASS sim_dl_mcs3_m0 rc=0,4.9s
K11 PASS sim_dl_mcs3_m1 rc=0,14.4s
K11 PASS sim_dl_mcs4_m0 rc=0,4.8s
K11 PASS sim_dl_mcs4_m1 rc=0,14.3s
K11 PASS sim_dl_mcs5_m0 rc=0,4.5s
K11 PASS sim_dl_mcs5_m1 rc=0,14.1s
K11 PASS sim_dl_mcs6_m0 rc=0,4.6s
K11 PASS sim_dl_mcs6_m1 rc=0,14.3s
K11 PASS sim_ul_mix_m0 rc=0,14.1s
K11 PASS sim_ul_mix_m1 rc=0,41.6s
K11 PASS sim_ul_rach_m0 rc=0,11.9s
K11 PASS sim_ul_rach_m1 rc=0,35.6s
K11 PASS sim_sat_m0 rc=0,4.9s
K11 PASS sim_sat_m1 rc=0,14.0s
K11 PASS sim_fault_m0 rc=0,7.5s
K11 PASS sim_fault_m1 rc=0,22.3s
K11 PASS sim_dl_mix_p1m0 rc=0,12.4s
K11 PASS sim_ul_mix_p1m1 rc=0,41.4s
K11 PASS sim_ul_rach_p1m0 rc=0,11.7s
K11 PASS sim_fault_p1m1 rc=0,22.3s
K11 PASS sim_neg_nocommit rc=0,4.6s
K11 PASS sim_neg_nibble rc=0,12.2s
K11 PASS sim_neg_noassign rc=0,13.6s
K11 PASS sim_iv_dl_mcs0_m0 rc=0,260.6s
K11 PASS sim_iv_sat_m0 rc=0,257.1s
K11 PASS sim_iv_fault_m0 rc=0,390.1s
K1 PASS dl_mix_s6_ebeneA bins=65152,abw=0,pilot=3840/0,pn_subframes=16,maskiert=0
K3 PASS dl_mix_s7_gegen_C werte=139264,max=1,dI16!=0:1211,>1:0
K3 PASS dl_mix_i12_anteil I12 versch.=65 (0.0467 %)
K3 PASS dl_mix_praeambel_exakt symbole=6,werte=816,abw=0
K1 PASS dl_mcs0_s6_ebeneA bins=8000,abw=0,pilot=480/0,pn_subframes=2,maskiert=0
K3 PASS dl_mcs0_s7_gegen_C werte=17408,max=1,dI16!=0:126,>1:0
K3 PASS dl_mcs0_i12_anteil I12 versch.=7 (0.0402 %)
K3 PASS dl_mcs0_praeambel_exakt symbole=3,werte=408,abw=0
K1 PASS dl_mcs1_s6_ebeneA bins=8000,abw=0,pilot=480/0,pn_subframes=2,maskiert=0
K3 PASS dl_mcs1_s7_gegen_C werte=17408,max=1,dI16!=0:142,>1:0
K3 PASS dl_mcs1_i12_anteil I12 versch.=7 (0.0402 %)
K3 PASS dl_mcs1_praeambel_exakt symbole=3,werte=408,abw=0
K1 PASS dl_mcs2_s6_ebeneA bins=8000,abw=0,pilot=480/0,pn_subframes=2,maskiert=0
K3 PASS dl_mcs2_s7_gegen_C werte=17408,max=1,dI16!=0:183,>1:0
K3 PASS dl_mcs2_i12_anteil I12 versch.=7 (0.0402 %)
K3 PASS dl_mcs2_praeambel_exakt symbole=3,werte=408,abw=0
K1 PASS dl_mcs3_s6_ebeneA bins=8000,abw=0,pilot=480/0,pn_subframes=2,maskiert=0
K3 PASS dl_mcs3_s7_gegen_C werte=17408,max=1,dI16!=0:169,>1:0
K3 PASS dl_mcs3_i12_anteil I12 versch.=6 (0.0345 %)
K3 PASS dl_mcs3_praeambel_exakt symbole=3,werte=408,abw=0
K1 PASS dl_mcs4_s6_ebeneA bins=8000,abw=0,pilot=480/0,pn_subframes=2,maskiert=0
K3 PASS dl_mcs4_s7_gegen_C werte=17408,max=1,dI16!=0:137,>1:0
K3 PASS dl_mcs4_i12_anteil I12 versch.=8 (0.0460 %)
K3 PASS dl_mcs4_praeambel_exakt symbole=3,werte=408,abw=0
K1 PASS dl_mcs5_s6_ebeneA bins=8000,abw=0,pilot=480/0,pn_subframes=2,maskiert=0
K3 PASS dl_mcs5_s7_gegen_C werte=17408,max=1,dI16!=0:115,>1:0
K3 PASS dl_mcs5_i12_anteil I12 versch.=8 (0.0460 %)
K3 PASS dl_mcs5_praeambel_exakt symbole=3,werte=408,abw=0
K1 PASS dl_mcs6_s6_ebeneA bins=8000,abw=0,pilot=480/0,pn_subframes=2,maskiert=0
K3 PASS dl_mcs6_s7_gegen_C werte=17408,max=1,dI16!=0:135,>1:0
K3 PASS dl_mcs6_i12_anteil I12 versch.=8 (0.0460 %)
K3 PASS dl_mcs6_praeambel_exakt symbole=3,werte=408,abw=0
K1 PASS ul_mix_s6_ebeneA bins=65483,abw=0,pilot=3280/0,pn_subframes=16,maskiert=53
K3 PASS ul_mix_s7_gegen_C werte=136272,max=1,dI16!=0:1032,>1:0
K3 PASS ul_mix_i12_anteil I12 versch.=57 (0.0418 %)
K1 PASS ul_rach_s6_ebeneA bins=3776,abw=0,pilot=8/0,pn_subframes=1,maskiert=0
K3 PASS ul_rach_s7_gegen_C werte=8432,max=1,dI16!=0:2,>1:0
K3 PASS ul_rach_i12_anteil I12 versch.=0 (0.0000 %)
K3 PASS ul_rach_praeambel_exakt symbole=3,werte=408,abw=0
K1 PASS dl_mix_pn_zwei_frames Subframes mit geprueften Piloten=16
K7 PASS ul_mix_maske Altzellen-Bins=53 (Soll 53), maskierte Symbole=22 (Soll 22)
K7 PASS ul_mix_ausserhalb_maske s6 65483 Bins 0 Abw., s7 136272 Werte max |dI16| 1
K7 PASS ul_rach_ausserhalb_maske unwritten-Symbole maskiert=2, Praeambel 408 Werte 0 Abw.
K2 PASS dl_mix_m0_model_exakt symbole=1728,s7 werte=235008 abw=0,s6 bins=110592 abw=0,saettigungsmarken abw=0
K4 PASS dl_mix_m0_lueckenlos symbole=1728,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mix_m0_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mix_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mix_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K5 PASS dl_mix_m0_register LOG 14 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mix_m1_model_exakt symbole=1728,s7 werte=235008 abw=0,s6 bins=110592 abw=0,saettigungsmarken abw=0
K4 PASS dl_mix_m1_lueckenlos symbole=1728,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mix_m1_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mix_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mix_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K5 PASS dl_mix_m1_register LOG 14 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs0_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs0_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs0_m0_budget Auftrag->fertig max 779 + Annahme nach sym_start max 13 < 8704; Coder max 1136; Mapper max 225; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs0_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs0_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs0_m0_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs0_m1_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs0_m1_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs0_m1_budget Auftrag->fertig max 779 + Annahme nach sym_start max 13 < 8704; Coder max 1136; Mapper max 225; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs0_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs0_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs0_m1_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs1_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs1_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs1_m0_budget Auftrag->fertig max 779 + Annahme nach sym_start max 13 < 8704; Coder max 1251; Mapper max 225; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs1_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs1_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs1_m0_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs1_m1_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs1_m1_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs1_m1_budget Auftrag->fertig max 779 + Annahme nach sym_start max 13 < 8704; Coder max 1251; Mapper max 225; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs1_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs1_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs1_m1_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs2_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs2_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs2_m0_budget Auftrag->fertig max 859 + Annahme nach sym_start max 13 < 8704; Coder max 2270; Mapper max 305; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs2_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs2_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs2_m0_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs2_m1_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs2_m1_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs2_m1_budget Auftrag->fertig max 859 + Annahme nach sym_start max 13 < 8704; Coder max 2270; Mapper max 305; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs2_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs2_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs2_m1_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs3_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs3_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs3_m0_budget Auftrag->fertig max 859 + Annahme nach sym_start max 13 < 8704; Coder max 2510; Mapper max 305; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs3_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs3_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs3_m0_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs3_m1_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs3_m1_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs3_m1_budget Auftrag->fertig max 859 + Annahme nach sym_start max 13 < 8704; Coder max 2510; Mapper max 305; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs3_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs3_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs3_m1_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs4_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs4_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs4_m0_budget Auftrag->fertig max 939 + Annahme nach sym_start max 13 < 8704; Coder max 3404; Mapper max 385; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs4_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs4_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs4_m0_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs4_m1_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs4_m1_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs4_m1_budget Auftrag->fertig max 939 + Annahme nach sym_start max 13 < 8704; Coder max 3404; Mapper max 385; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs4_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs4_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs4_m1_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs5_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs5_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs5_m0_budget Auftrag->fertig max 939 + Annahme nach sym_start max 13 < 8704; Coder max 3771; Mapper max 385; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs5_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs5_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs5_m0_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs5_m1_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs5_m1_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs5_m1_budget Auftrag->fertig max 939 + Annahme nach sym_start max 13 < 8704; Coder max 3771; Mapper max 385; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs5_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs5_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs5_m1_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs6_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs6_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs6_m0_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs6_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs6_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs6_m0_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mcs6_m1_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS dl_mcs6_m1_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mcs6_m1_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mcs6_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mcs6_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS dl_mcs6_m1_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS ul_mix_m0_model_exakt symbole=1856,s7 werte=252416 abw=0,s6 bins=118784 abw=0,saettigungsmarken abw=0
K4 PASS ul_mix_m0_lueckenlos symbole=1856,nicht 68=1 [[1, 60, 81]],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS ul_mix_m0_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 4 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS ul_mix_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=59704
K10 PASS ul_mix_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K8 PASS ul_mix_m0_register LOG 7 geprueft, 0 falsch, 0 fehlen
K2 PASS ul_mix_m1_model_exakt symbole=1856,s7 werte=252416 abw=0,s6 bins=118784 abw=0,saettigungsmarken abw=0
K4 PASS ul_mix_m1_lueckenlos symbole=1856,nicht 68=1 [[1, 60, 81]],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS ul_mix_m1_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 4 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS ul_mix_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=59704
K10 PASS ul_mix_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K8 PASS ul_mix_m1_register LOG 7 geprueft, 0 falsch, 0 fehlen
K2 PASS ul_rach_m0_model_exakt symbole=1600,s7 werte=217600 abw=0,s6 bins=102400 abw=0,saettigungsmarken abw=0
K4 PASS ul_rach_m0_lueckenlos symbole=1600,nicht 68=1 [[3, 32, 81]],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS ul_rach_m0_budget Auftrag->fertig max 747 + Annahme nach sym_start max 4 < 8704; Coder max 74; Mapper max 193; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS ul_rach_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=340
K10 PASS ul_rach_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K8 PASS ul_rach_m0_register LOG 3 geprueft, 0 falsch, 0 fehlen
K2 PASS ul_rach_m1_model_exakt symbole=1600,s7 werte=217600 abw=0,s6 bins=102400 abw=0,saettigungsmarken abw=0
K4 PASS ul_rach_m1_lueckenlos symbole=1600,nicht 68=1 [[3, 32, 81]],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS ul_rach_m1_budget Auftrag->fertig max 747 + Annahme nach sym_start max 4 < 8704; Coder max 74; Mapper max 193; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS ul_rach_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=340
K10 PASS ul_rach_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K8 PASS ul_rach_m1_register LOG 3 geprueft, 0 falsch, 0 fehlen
K2 PASS sat_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS sat_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS sat_m0_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS sat_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS sat_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS sat_m0_register LOG 4 geprueft, 0 falsch, 0 fehlen
K2 PASS sat_m1_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS sat_m1_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS sat_m1_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS sat_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS sat_m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS sat_m1_register LOG 4 geprueft, 0 falsch, 0 fehlen
K2 PASS fault_m0_model_exakt symbole=1024,s7 werte=139264 abw=0,s6 bins=65536 abw=0,saettigungsmarken abw=0
K4 PASS fault_m0_lueckenlos symbole=1024,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS fault_m0_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS fault_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS fault_m0_ablauf err_vec=[0, 0, 103, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS fault_m0_register LOG 3 geprueft, 0 falsch, 0 fehlen
K2 PASS fault_m1_model_exakt symbole=1024,s7 werte=139264 abw=0,s6 bins=65536 abw=0,saettigungsmarken abw=0
K4 PASS fault_m1_lueckenlos symbole=1024,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS fault_m1_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS fault_m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS fault_m1_ablauf err_vec=[0, 0, 103, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS fault_m1_register LOG 3 geprueft, 0 falsch, 0 fehlen
K2 PASS dl_mix_p1m0_model_exakt symbole=1728,s7 werte=235008 abw=0,s6 bins=110592 abw=0,saettigungsmarken abw=0
K4 PASS dl_mix_p1m0_lueckenlos symbole=1728,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS dl_mix_p1m0_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS dl_mix_p1m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS dl_mix_p1m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K5 PASS dl_mix_p1m0_register LOG 14 geprueft, 0 falsch, 0 fehlen
K2 PASS ul_mix_p1m1_model_exakt symbole=1856,s7 werte=252416 abw=0,s6 bins=118784 abw=0,saettigungsmarken abw=0
K4 PASS ul_mix_p1m1_lueckenlos symbole=1856,nicht 68=1 [[1, 60, 81]],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS ul_mix_p1m1_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 4 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS ul_mix_p1m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=59704
K10 PASS ul_mix_p1m1_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K8 PASS ul_mix_p1m1_register LOG 7 geprueft, 0 falsch, 0 fehlen
K2 PASS ul_rach_p1m0_model_exakt symbole=1600,s7 werte=217600 abw=0,s6 bins=102400 abw=0,saettigungsmarken abw=0
K4 PASS ul_rach_p1m0_lueckenlos symbole=1600,nicht 68=1 [[3, 32, 81]],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS ul_rach_p1m0_budget Auftrag->fertig max 747 + Annahme nach sym_start max 4 < 8704; Coder max 74; Mapper max 193; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS ul_rach_p1m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=340
K10 PASS ul_rach_p1m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K8 PASS ul_rach_p1m0_register LOG 3 geprueft, 0 falsch, 0 fehlen
K2 PASS fault_p1m1_model_exakt symbole=1024,s7 werte=139264 abw=0,s6 bins=65536 abw=0,saettigungsmarken abw=0
K4 PASS fault_p1m1_lueckenlos symbole=1024,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS fault_p1m1_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS fault_p1m1_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS fault_p1m1_ablauf err_vec=[0, 0, 103, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS fault_p1m1_register LOG 3 geprueft, 0 falsch, 0 fehlen
K2 PASS iv_dl_mcs0_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS iv_dl_mcs0_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS iv_dl_mcs0_m0_budget Auftrag->fertig max 779 + Annahme nach sym_start max 13 < 8704; Coder max 1136; Mapper max 225; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS iv_dl_mcs0_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS iv_dl_mcs0_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS iv_dl_mcs0_m0_register LOG 2 geprueft, 0 falsch, 0 fehlen
K2 PASS iv_sat_m0_model_exakt symbole=640,s7 werte=87040 abw=0,s6 bins=40960 abw=0,saettigungsmarken abw=0
K4 PASS iv_sat_m0_lueckenlos symbole=640,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS iv_sat_m0_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS iv_sat_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS iv_sat_m0_ablauf err_vec=[0, 0, 0, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS iv_sat_m0_register LOG 4 geprueft, 0 falsch, 0 fehlen
K2 PASS iv_fault_m0_model_exakt symbole=1024,s7 werte=139264 abw=0,s6 bins=65536 abw=0,saettigungsmarken abw=0
K4 PASS iv_fault_m0_lueckenlos symbole=1024,nicht 68=0 [],ohne Auftrag=0,tx_stb!=tb_stb+3:0,Auftragsfolge falsch=0,underrun=0,Auftrag verworfen=0
K10 PASS iv_fault_m0_budget Auftrag->fertig max 1019 + Annahme nach sym_start max 13 < 8704; Coder max 4538; Mapper max 465; la nach tb_stb max 10; FIFO max 1; Mapper vor Annahme 0
K10 PASS iv_fault_m0_ptt PTT fehlt in gesendeten Abtastwerten=0, PTT ohne Sendung=0, PTT-Abtastwerte=0
K10 PASS iv_fault_m0_ablauf err_vec=[0, 0, 103, 0, 0, 0, 0, 0],sw_err=0,block_verpasst=0
K14 PASS iv_fault_m0_register LOG 3 geprueft, 0 falsch, 0 fehlen
K5 PASS late_ereignisse IRQ-Quelle LATE=3, ERR=3 (Soll je 3: 2 verpasste Latch-Punkte + 1 verworfenes COMMIT), Latch ohne COMMIT=2
K5 PASS null_dlctrl_c_empfaenger Strom K 8...26 (+X1...X3): DLCTRL CRC ok 18/fail 0, Slots ok 63 von 63 erwartet, Nutzdaten abw. 0
K5 PASS x_24_gesendet gesendete Symbole=33
K5 PASS x_25_gesendet gesendete Symbole=62
K5 PASS x_26_gesendet gesendete Symbole=30
K6 PASS dl_mix_c_empfaenger Slots CRC ok 59/59, fail 0, Nutzdaten abw. 0, DLCTRL ok 15 fail 0, Sync-Info ok 2, Syncs 2
K6 PASS dl_mcs0_c_empfaenger Slots CRC ok 4/4, fail 0, Nutzdaten abw. 0, DLCTRL ok 1 fail 0, Sync-Info ok 1, Syncs 1
K6 PASS dl_mcs1_c_empfaenger Slots CRC ok 4/4, fail 0, Nutzdaten abw. 0, DLCTRL ok 1 fail 0, Sync-Info ok 1, Syncs 1
K6 PASS dl_mcs2_c_empfaenger Slots CRC ok 4/4, fail 0, Nutzdaten abw. 0, DLCTRL ok 1 fail 0, Sync-Info ok 1, Syncs 1
K6 PASS dl_mcs3_c_empfaenger Slots CRC ok 4/4, fail 0, Nutzdaten abw. 0, DLCTRL ok 1 fail 0, Sync-Info ok 1, Syncs 1
K6 PASS dl_mcs4_c_empfaenger Slots CRC ok 4/4, fail 0, Nutzdaten abw. 0, DLCTRL ok 1 fail 0, Sync-Info ok 1, Syncs 1
K6 PASS dl_mcs5_c_empfaenger Slots CRC ok 4/4, fail 0, Nutzdaten abw. 0, DLCTRL ok 1 fail 0, Sync-Info ok 1, Syncs 1
K6 PASS dl_mcs6_c_empfaenger Slots CRC ok 4/4, fail 0, Nutzdaten abw. 0, DLCTRL ok 1 fail 0, Sync-Info ok 1, Syncs 1
K8 PASS ue_vor_epoche_nichts K 1, 2 zugewiesen + COMMIT vor der Epoche; gesendet in K < 8: {}
K8 PASS ue_ohne_zuweisung_ohne_commit_nichts K [24, 25, 26, 27, 28]: ohne Zuweisung / CRC-Fehler / nur COMMIT ohne Deskriptor / ohne COMMIT; gesendet: {}
K8 PASS ue_late_genau_einmal LATE-Ereignisse=1, Latch ohne COMMIT=1 (Soll 1: K 27)
K8 PASS ue_kanaele_gesendet Coder: UL-Slots 58 (Soll 58), ULCTRL 4 (Soll 4)
K8 PASS ra_genau_einmal_50_53 gesendete Symbole (K, sym)=[[16, 50], [16, 51], [16, 52], [16, 53]], ue_ra_done=1; K 8 (ohne send_ra) und K 24 (send_ra geloescht) ohne Burst
K9 PASS dl_mix_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS dl_mcs0_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS dl_mcs1_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS dl_mcs2_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS dl_mcs3_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS dl_mcs4_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS dl_mcs5_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS dl_mcs6_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS ul_mix_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS ul_rach_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS sat_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS fault_128_gleich_390 smp, s6, lat, ord dateigleich
K9 PASS dl_mix_softwarepausen_gleich Zufallspausen der Software + zufaellige AXI-Reihenfolge
K9 PASS ul_mix_softwarepausen_gleich Zufallspausen der Software + zufaellige AXI-Reihenfolge
K9 PASS ul_rach_softwarepausen_gleich Zufallspausen der Software + zufaellige AXI-Reihenfolge
K9 PASS fault_softwarepausen_gleich Zufallspausen der Software + zufaellige AXI-Reihenfolge
K13 PASS iv_dl_mcs0_m0_gleich_verilator smp, s6, lat, cod, log, ord dateigleich
K13 PASS iv_sat_m0_gleich_verilator smp, s6, lat, cod, log, ord dateigleich
K13 PASS iv_fault_m0_gleich_verilator smp, s6, lat, cod, log, ord dateigleich
K14 PASS saettigung_cnt_tx_sat tx_stb & tx_sat=28 (Model: 14 Abtastwerte gesaettigt, 14 umgelaufen)
K14 PASS fehlkonfiguration_budget Budgetfehler (Kanalsymbole ohne Zellen)=103 (Soll 103), Ausgang = Model
K14 PASS uebersprungener_latch_nicht_gesendet gesendet je K={'8': 33, '9': 30, '12': 62, '13': 54, '15': 62}
K12 PASS gegenprobe_soll_model_s7_plus1 s7b_abw=1
K12 PASS gegenprobe_soll_c_s6_pilotvorzeichen s6a_abw=1,pilot_abw=1
K12 PASS gegenprobe_soll_c_s7_plus2 groesser1=1,max=2
K12 PASS gegenprobe_soll_c_praeambel_plus1 pre_abw=1
K12 PASS gegenprobe_soll_registerwert register_falsch=1
K12 PASS gegenprobe_ist_abtastwert_bit s7b_abw=1,s7a d16=127
K12 PASS gegenprobe_neg_nocommit s7b=7822,s6b=2034,s6a=2034
K12 PASS gegenprobe_neg_nibble s7b=270,s6b=17,s6a=17
K12 PASS gegenprobe_neg_noassign s7b=7729,s6b=2279,s6a=2279
K12 PASS gegenprobe_c_empfaenger_verfaelschter_slot Slots CRC ok 3, fail 1, Nutzdaten abw. 1
K12 PASS mutant_M1 fault:s7b_bad+s6b_bad
K12 PASS mutant_M2 dl_mcs0:register+N_EV_LATE; fault:register+N_EV_LATE
K12 PASS mutant_M3 ul_rach:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+pre_bad+len_bad+zero_bad+register+N_EV_LATE; ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+len_bad+register+N_EV_LATE
K12 PASS mutant_M4 ul_mix:s7b_bad+s6b_bad+zero_bad
K12 PASS mutant_M16 ul_mix:s7b_bad+s6b_bad+zero_bad
K12 PASS mutant_M5 dl_mcs0:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+pre_bad+ord_missing+N_ORDSEQ_BAD; fault:s7b_bad+s6b_bad+ord_missing+register+N_ERRVEC2+N_ERRVEC3+N_ORDSEQ_BAD; ul_rach:s7b_bad+s7a_gt1+pre_bad+ptt_on_bad+zero_bad+N_ORDSEQ_BAD; ul_mix:s7b_bad+s7a_gt1+ptt_on_bad+zero_bad+N_ORDSEQ_BAD
K12 PASS mutant_M6 dl_mcs0:s7b_bad+s6b_bad+s6a_bad+s7a_gt1; fault:s7b_bad+s6b_bad; ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1
K12 PASS mutant_M7 fault:s7b_bad+s6b_bad; ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1
K12 PASS mutant_M8 ul_rach:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+N_RA_DONE; ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+register+N_ERRVEC2+N_ERRVEC3+N_RA_DONE
K12 PASS mutant_M9 ul_rach:s7b_bad+s6b_bad+zero_bad+register+N_RA_DONE
K12 PASS mutant_M10 dl_mcs0:s7b_bad+s6b_bad+s6a_bad+s7a_gt1; fault:s7b_bad+s6b_bad
K12 PASS mutant_M11 fault:s7b_bad+s6b_bad+zero_bad+register+N_ERRVEC2
K12 PASS mutant_M12 fault:s7b_bad+s6b_bad+zero_bad+N_ERRVEC2
K12 PASS mutant_M13 ul_rach:ptt_on_bad; ul_mix:ptt_on_bad
K12 PASS mutant_M14 ul_mix:s7b_bad+s6b_bad+s6a_bad+s7a_gt1+register
K12 PASS mutant_M15 fault:s7b_bad+s6b_bad+zero_bad+N_ERRVEC2
```

## 7. Lieferumfang

| Datei | Inhalt |
|---|---|
| `rtl/hnap_tx_ctl.v` | Ablaufsteuerung der Sendekette: Latch-Punkte (BS je Subframe, UE je Slot/ULCTRL), Sendeentscheidung je Kanal (DLCTRL-Zuweisung, Deskriptor, `tx_enable`, Epoche/`tx_pend`, `send_ra`), Coder-FIFO mit Bereichsverwaltung des Bitspeichers (Bankregel), Symbol- und Mapper-Aufträge, Antwort auf die PTT-Vorschau, `tx_quiet`, `ue_ra_done`, Fehlervektor |
| `rtl/hnap_tx_top.v` | Zusammenbau: `hnap_tx_ctl` + Sende-Symboltabelle + `hnap_tx_coder` + `hnap_mapper` + `hnap_ofdm_tx` + `hnap_ptt`; Ports an Zeitbasis, `hnap_axil_regs`, `hnap_ilv_rom`, `hnap_rate_tx` |
| `tb/ap22/tb_ap22.v` | Testbench: Zeitbasis, Registerblock (AXI-BFM), Interleaver-ROM, `hnap_tx_top`; spielt die Software (Interrupt-Schleife) und am UE den DLCTRL-Dekoder; schreibt Abtastwerte, IFFT-Eingang, Aufträge, Latch-Punkte, Coder-Aufträge, Registerprotokoll |
| `tb/ap22/ap22_prep.py` | Szenarien (`dl:<satz>`, `ul:ul_mix`, `rach:ul_rach`, `sat`, `fault`), Software-Befehle, DLCTRL-Liste, Sollwerte (Ebene A aus `ref/vectors`, Ebene B aus `model/hnap_fxp/tx.py`), Eingaben für den C-Empfänger; Gegenproben am Stimulus (`--neg`) |
| `tb/ap22/ap22_check.py` | Vergleich je Symbol (zählt nur), C-Empfänger `hnap_vecdump inject` auf den HDL-Abtastwerten |
| `tb/ap22/run_ap22.py`, `Makefile` | Ablauf, Gegenproben, Mutanten, Bewertung, dieses Protokoll |
| `tb/ap22/synth_ooc.tcl`, `synth_result.txt` | informative Out-of-context-Synthese (`make -C tb/ap22 synth`) |
| `docs/abweichungen/ap22.md` | Schnittstelle, Verdrahtung für `hnap_top`, Festlegungen F1…F6, Offenes |

Fremde Dateien wurden nicht geändert (nur gelesen bzw. instanziiert).

## 8. Szenarien

| Szenario | Rolle | Strom (K = Subframe der Sendezeitbasis) | geprüft |
|---|---|---|---|
| `dl_mix`, `dl_mcs0…6` | BS | K 0…7 Anlauf (`tx_enable = 0`), Vektor-Subframe i = K 8 + i; `dl_mix` zusätzlich X1 = K 24 ohne COMMIT, X2 = K 25 mit Inhalt von Subframe 1, X3 = K 26 mit COMMIT nach dem Latch-Punkt | K1–K6, K9–K12 |
| `ul_mix` | UE | K 1 Zuweisung + COMMIT **vor** der Epoche; K 2 nur Slot 0 zugewiesen + COMMIT, die Software setzt die Epoche (−13 Abtastwerte) in TX-Symbol 60 von K 1, also kurz vor dem Latch-Punkt von Slot 0, der damit bei `epoch_valid = 1`, aber `tx_pend = 1` liegt; Vektor-Subframe i = K 8 + i; K 24 ohne Zuweisung, K 25 DLCTRL mit CRC-Fehler, K 26 nur COMMIT (Deskriptoren verbraucht), K 27 Zuweisung ohne COMMIT | K1–K4, K7–K12 |
| `ul_rach` | UE | Epoche bei K 4; `send_ra` beim DLCTRL-Interrupt von K 16 (Frame 2, Subframe 0); K 8 und K 24 (Subframe 0 ohne `send_ra`) | K1–K4, K7–K9 |
| `sat` | BS | K 8, 9: Datenslot 0 MCS 6 mit Nutzdaten 0x00 (256-QAM-Ecke in allen Zellen, x[0] > 32 767); K 9 mit `COMPAT.tx_wrap = 1` | K2, K9, K14 |
| `fault` | BS | `LATCH_LEAD = 1` (Fehlkonfiguration) in K 8, 9; `tx_enable = 0` in K 10, 11, `LATCH_LEAD = 2`; K 12, 13 normal; in K 13 `LATCH_LEAD = 3` während des Sendens (Latch-Punkt von K 14 fällt aus); K 15 normal | K2, K9, K14 |

## 9. Herkunft der Sollwerte (keine Prüfung gegen sich selbst)

- **Ebene A:** `ref/vectors/<satz>/s6_ifft_in.txt` (gerundet `round(s6·8196·256)`, Format s20.8) gegen den
  beobachteten Eingang der IFFT (`u_top.u_ofdm.u_fft.in_*`); `s7_time_i16.txt` gegen die Abtastwerte. Altzellen-Maske
  von `ul_mix` unabhängig aus den Vektoren (C-Wert an einem Bin, den das Model nicht belegt; 53 Bins in 22 Symbolen,
  gleich AP-M1 K5, AP-20, AP-21); `unwritten`-Symbole von `ul_rach` maskiert.
- **Ebene B:** `model/hnap_fxp/tx.py` (`run_set` für das Vektorfenster; für Anlauf, X1…X3, `sat`, `fault` die
  Model-Funktionen `encode_channel`/`place`/`OfdmTx.symbol` mit fortgesetztem PN-Zustand). Die Testbench enthält weder
  Coder noch IFFT; sie schreibt Dateien, bewertet werden Dateivergleiche und Exit-Codes.
- **C-Empfänger:** `ref/build/harness/hnap_vecdump inject` (AP-H1, unverändert) mit `dl_assign.txt` (MCS je Slot) und
  `s1_fecin_bytes.txt` (Soll-Nutzdaten) des Satzes; für X1…X3 verlängerte Dateien aus denselben Quellen.
- **Register:** Sollwerte aus ARCH §8.2/§8.4 (Bitlagen `rtl/hnap_regs.yaml`), je Szenario festgelegt.

## 10. Einordnung

- **K4 und das eine Symbol mit 81 Abtastwerten am UE:** In `ul_mix` (K 1, Symbol 60) und `ul_rach` (K 3, Symbol 32)
  ist genau ein Symbol 81 statt 68 Abtastwerte lang. Das ist die Übernahme der Epochenkorrektur (−13 Abtastwerte) in den Sendezähler, die
  ARCH §5.2/AP-16 ausdrücklich im **sendefreien** Symbol vorschreibt („d < 0 verlängert das gerade beendete
  Symbol“); es liegt vor dem ersten Senden (`ue_go = 0`), alle 81 Werte sind 0. Ab der Freigabe der Sendezeitbasis
  hat jedes Symbol 68 Abtastwerte, an der BS jedes Symbol ab dem Start. Die Prüfung verlangt genau diesen einen Fall
  (Sprungzähler der Zeitbasis = 1, außerhalb des Vektorfensters, nur Nullwerte).
- **Gefundener und behobener Fehler (Mutant M4/M16):** im ersten vollständigen Lauf erkannte der Mutationstest nicht,
  dass `tx_pend` in der UE-Freigabe fehlt, weil kein Latch-Punkt zwischen Epoche und Übernahme lag. Nach Anpassung
  des Szenarios (Epoche unmittelbar vor dem Latch-Punkt von Slot 0 in K 2) sendete das RTL selbst dort: `epoch_valid`
  steigt bis zu 33 Takte, bevor `hnap_timebase` den neuen Sollversatz und damit `tx_pend` bildet. Behoben (F7 in
  `docs/abweichungen/ap22.md`); beide Mutanten werden jetzt erkannt.
- **Pilot-PN beim Sendebeginn:** `s6` ist auch in den Symbolen 0…58 von Vektor-Subframe 0 exakt: die Sendung beginnt
  mit `tx_enable` an Vektor-Subframe 0, die PN steht dort (wie in der Referenz nach dem Start) auf dem Startwert. Nach
  einer Sendepause beginnt sie mit dem ersten gesendeten Symbol neu (Festlegung F2, `docs/abweichungen/ap22.md`;
  geprüft in `fault`, K 12 und 15, Mutant M1).
- **`hnap_rate_tx` nicht im Aufbau:** verglichen wird `tx_i/tx_q` bei 256 kS/s (Ausgang von `hnap_tx_top`). Damit gilt
  der Strobe-Vertrag mit 128 Takten je Abtastwert (Ratenwandler bräuchten 160, ARCH §6.2).

## 11. Synthese (informativ, nicht Teil von `make all`)

`make -C tb/ap22 synth` (Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, Takt 10 ns, nur
Synthese; Ergebnis `synth_result.txt`, Berichte `build_synth/`):

| Modul | LUT (davon LUTRAM/SRL) | FF | DSP | RAMB36 / RAMB18 | Latches | WNS / WHS |
|---|---:|---:|---:|---|---:|---|
| `hnap_tx_top` gesamt | 1 651 (96 / 12) | 1 256 | 4 | 1 / 5 | 0 | +2,245 / +0,252 ns |
| davon `hnap_tx_ctl` | 357 | 311 | 0 | – | 0 | – |
| davon `hnap_ofdm_tx` (mit `hnap_fft64`) | 764 | 608 | 4 | 1 / 2 | 0 | – |
| davon `hnap_tx_coder` / `hnap_mapper` | 148 / 146 | 158 / 106 | 0 | – / 1 + 2 | 0 | – |
| davon `hnap_symtab` (Sende-Instanz) / `hnap_ptt` | 162 / 60 | 37 / 36 | 0 | – | 0 | – |
| `hnap_tx_ctl` allein | 374 | 358 | 0 | – | 0 | +3,063 / +0,252 ns |

Der engste Pfad liegt wie in AP-21 in `hnap_fft64`. ARCH §7 schätzt „TX: Coder, Mapper, `hnap_ofdm_tx`, ROMs“ auf
1 100 LUT / 1 200 FF / 0 DSP / 2 RAMB36 plus die IFFT in der Zeile `hnap_fft64` und `hnap_tx_ctl` in der Gruppe
„Zeitbasis, Symboltabelle, PTT, `tx_ctl`, `slotctl`“ (1 500 LUT, davon `hnap_timebase` allein 1 054).

## 12. OFFEN

1. **ROM-Dateien s20.8/s20.18** (ARCH §17 W1): ~~zeigen bis zur Aufnahme nach `rtl/rom/` auf `tb/apm1/rom_request/`~~
   **[Stufe 4] erledigt:** `tools/gen_roms.py` erzeugt sie nach `rtl/rom/` (bitgleich, `tb/ap01` K12); `CROM_DIR` zeigt
   jetzt auf `rtl/rom/`.
2. **`COMPAT.ue_no_clear`** nicht umgesetzt (ARCH §6.4); `ul_mix` nur außerhalb der Maske gleich.
3. **Zwei ULCTRL im selben Subframe** mit einem Register `UE_ULCTRL` (AP-20 OFFEN 3): nur der passende wird gesendet;
   Entscheidung AP-31/AP-50.
4. **DLCTRL-Quelle** ist in der Testbench nachgebildet (AP-23/27 liefern sie); der Zeitabstand DLCTRL → erster
   UL-Latch-Punkt (≈ 28 Symbole) ist nicht am echten Dekoder gemessen.
5. **`CTRL.tx_enable`**, PN-Neubeginn beim Sendebeginn, Verbrauch der BS-Freigabe und die Auswertung der UE-Freigabe
   je `tb_stb` sind Festlegungen dieses Pakets (F1–F3, F7), im Konsolidierungsschritt in ARCH §8.2/§6.4/§6.8 N11
   nachzuziehen; ebenso `hnap_ptt` in `hnap_tx_top`.
6. Synthese nur außerhalb des Kontexts, nicht platziert (AP-41).

