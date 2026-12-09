# AP-31 – AXI-Lite-Naht (Register, IRQ, RXQ, TXMEM, USERTAB): Ergebnis

**Stand C3 (HNAP-NG Stufe C, Meilenstein C3, Register C3.5, gefahren in C3.12), Lauf vom 2026-11-29 über
`tb/run_all.sh -d …/fpga_ng/tb ap31`: `HNAP_AP31_RESULT PASS`, `HNAP_RUN ap31 PASS rc=0`, Schlusszeile
`NG_TB_RESULT ap31 PASS checks=113 failed=0` (`build/ergebnis.txt`).** 113 Einzelprüfungen (`build/checks.txt`),
15 Kriterien (`build/criteria.txt`): 83 340 Soll-Worte ohne Abweichung, 91 968 Befehle, 746 335 Takte
(`build/main/info.txt`, `build/main/rpt.txt`: `PASS 83340 83340 0 -1`); 103 Register (`build/gen/model_info.txt`);
YAML ↔ ARCH 79 Zeilen / 254 Angaben / 0 Befunde. Registerblock und Quellen des Prüfstands (C3.5) liefen im ersten Lauf
ohne Abweichung, nichts war zu ändern. Neu geprüft (`ng/fpga/c3_naht.md` §7, §9): `VERSION` 0x0005_0000; `FEATURES`
als Parameter zusätzlich mit 0x5BF / 0x5A3 / 0x400 / 0x59B (Z3, jetzt 11 Läufe zu je 343 Soll-Worten; Bit 10 `c3`);
`SYNC_CFO_ROH` 0x148 (= Eingang), `NG_SYNC` 0x154 (Reset 0x0001_0410, gespeichert 0x0001_3F1F, Ausgang `ng_sync`,
`[31]` mit `WSTRB[3]` = Puls `ng_sync_neu`, liest 0), `SYNC_ST` 0x158 (= `{5'd0, sync_st}`), Zähler 0x15C … 0x16C an
`cnt_sy[4:0]`, `SW_TABp` mit `sb_valid` [12] und `sb_l` [31:24] (Maske 0xFF7F_1FFF, `lat_sw<p>` 28 bit; `sb_valid`
gelöscht beim Latch und bei verworfenem COMMIT), `NG_UE_ID` mit `sb_lesen` [18] (Maske 0x7FFFF, Ausgang 19 bit);
Abschnitte `c3_register` (151 Soll-Worte) und `c3_systemblock_latch` (256). K10: `hnap_regs.h` (1 615 Zeilen) gleich
der Generatorausgabe, `hdr_test.c` mit `gcc -std=c99 -Wall -Wextra -Werror -pedantic` rc 0 und Lauf rc 0 (alle
Bedingungen bis `return 24` falsch), RXQ-Strom wieder = `r4_dec_bytes.txt`. Zusätzlich (außerhalb des Pakets, C3.12):
die Quellen der Programme des Stands C2 (`hnap_pl`, `hnap_ng` mit `NG_MAC` = 0 und 1, `ng/mac/src/ngm_*.c`, Werkzeuge
`hnapctl`/`iqcap`/`iqplay`; aus `ng/stand/c2_fertig_2026-11-29.tar.gz`) übersetzen mit der neuen wie mit der alten
`hnap_regs.h` (`gcc -fsyntax-only`, Schalter wie `fpga_ng/sw/Makefile`): 37 Übersetzungseinheiten, je 0 Fehler und
0 Warnungen, Ausgaben gleich. 71 RTL-Mutanten (16 neue für C3, jede mit Abweichungen im genannten Kriterium), ein
verfälschter Soll-Wert und 36 verfälschte YAML-Zeilen werden erkannt (NEG 73 Prüfungen). Laufzeit des Pakets 385 s
(Mutanten zu viert nebeneinander). Nicht geprüft: die Wirkung der neuen Register im Kern (`ng_slotctl`, Stufe 2 –
Sache von `ng/tb/c3`).

**Stand C2 (HNAP-NG Stufe C, Meilenstein C2, Zusammenbau C2.11), Lauf vom 2026-11-28 über
`tb/run_all.sh -d …/fpga_ng/tb ap31`: `HNAP_AP31_RESULT PASS`, `HNAP_RUN ap31 PASS rc=0`.** 93 Einzelprüfungen
(`build/checks.txt`), 15 Kriterien (`build/criteria.txt`): 80 835 Soll-Worte ohne Abweichung, 89 239 Befehle,
731 203 Takte (`build/main/info.txt`, `build/main/rpt.txt`: `PASS 80835 80835 0 -1`); 95 Register
(`build/gen/model_info.txt`); YAML ↔ ARCH 71 Zeilen / 225 Angaben / 0 Befunde. Der Registerblock und die Quellen des
Prüfstands (Erweiterung C2.5) liefen im ersten Lauf ohne Abweichung; geändert ist gegenüber C2.5 nur die Vorgabe von
`NG_TON` (siehe unten). Neu geprüft (`ng/fpga/c2_naht.md` §1 Nr. 4, §6, §7):
`VERSION` 0x0004_0000; `FEATURES` als Parameter mit 0xBF / 0xA3 / 0x40 / 0x80 / 0x1BF / 0x1A3 / 0x100 (Z3, 7 Läufe;
Bit 8 `ton_harq`); `CNT_TON` 0x198 und `CNT_HARQ_KOMB` 0x19C an `cnt_ng[6]`, `cnt_ng[7]` (`cnt_ng` 8 bit);
`UE_TON` 0x1E0 (Schreibmaske 0x0000_3F33, Ausgang `ue_ton` = {srton, qart, sr_t1, sr}, lesen `[29:16]` = Eingang
`ue_ton_st`; der Puls `ue_sr_done` löscht `sr`, ein Schreibzugriff im selben Takt gewinnt nur für die Bytes, die er
schreibt – eigener Abschnitt `c2_ue_ton_gegen_sr_done`, 150 Soll-Worte); `NG_TON` 0x1F0 (Maske 0x00FF_FFFF, Ausgang
`ng_ton`, **Reset 0x003C_2480** = c16 128, xn 36, xm 60 nach der Messung C2.2 – nachgezogen in `ng_regs.yaml`,
`ng_axil_regs.v`, `hnap_regs.h`, ARCH §8.2, `check_yaml_arch.py`, `ap31_model.py`, `run_ap31.sh`, `hdr_test.c`; vorher
0x003C_2A71); `NG_HARQ` 0x1F4 (lesen `[23:0]` = Eingang `ng_harq_st`; `[31]` mit `WSTRB[3]` = Puls `ng_harq_clr`, liest
0); Abschnitt `c2_register` 136 Soll-Worte (`build/main/sections_result.txt`). K10 prüft zusätzlich
`gen_symtab_ng3.py --pruefe` und `ton_rom.py --pruefe` (beide rc 0) und den C-Header (`hdr_test.c`: neue Register,
Masken, `HNAP_NG_TON_RESET`, Typ 8). 55 RTL-Mutanten (12 neue für C2, jede mit Abweichungen im genannten Kriterium),
ein verfälschter Soll-Wert und 23 verfälschte YAML-Zeilen werden erkannt (NEG 57 Prüfungen). Laufzeit des Pakets 250 s
(Mutanten zu viert nebeneinander). Nicht geprüft: die Pakete Typ 8 und die HARQ-Felder von W5 im RTL (`ng_ton_det`,
`ng_rx_ctl` – Sache von `ng/tb/ton`, `ng/tb/sw_rx` und `ng/tb/c2`).

**Stand C1 (HNAP-NG Stufe C, Zusammenbau), Lauf vom 2026-11-28 über `tb/run_all.sh -d …/fpga_ng/tb ap31`:
`HNAP_AP31_RESULT PASS`.** 76 Einzelprüfungen (`build/checks.txt`), 15 Kriterien (`build/criteria.txt`): 78 828 Soll-Worte
ohne Abweichung, 86 912 Befehle, 718 326 Takte (`build/main/info.txt`); YAML ↔ ARCH 66 Zeilen / 195 Angaben / 0 Befunde.
Neu geprüft (`ng/fpga/c1_naht.md` §2, §9): `VERSION` 0x0003_0000, `FEATURES` als Parameter mit 0xBF / 0xA3 / 0x40 / 0x80
(Bit 7 `sw`), `NG_CFG` mit `sw_en`/`harq_en`/`ton_en` (Maske 0x37F), `NG_UE_ID` (Maske 0x3FFFF, Ausgang `ng_ue_id`),
`RX_DESCp_LO/_HI` (Reset 0xF000F000) und `SW_TABp` (Maske 0x007F0FFF) mit den Latches `lat_rxd<p>`/`lat_sw<p>` an
`lat_stb`/`lat_par`/`lat_mask[4]`/pending (ohne COMMIT: `lat_sw` = 0, `lat_rxd` = Stufe 15 in allen Schlitzen; `valid`
gelöscht beim Latch und bei verworfenem COMMIT, auch im selben Takt wie ein Schreibzugriff), `NG_KTX` (lesen = Eingang
`ktx_dtheta`; schreiben = Puls `ng_ktx_wr` mit `ng_ktx_wdata`, nicht geschriebene Bytes aus `ktx_dtheta`, ohne Byte kein
Puls), `NG_KTX_ST` (lesen `[3:0]` = `ktx_n`; `[8]` mit `WSTRB[1]` = Puls `ng_ktx_clr`, liest 0), sechs Zähler
0x180 … 0x194 an `cnt_ng[5:0]` (0x198/0x19C lesen 0), C-Header (`hdr_test.c`: neue Register, Masken, W5 der Pakete `0xA7`).
43 RTL-Mutanten (16 neue für C1), ein verfälschter Soll-Wert und 15 verfälschte YAML-Zeilen werden erkannt. Die Mutanten
laufen zu viert nebeneinander (Laufzeit des Pakets 184 s). Nicht geprüft: das Paketformat `0xA7` im RTL (`ng_rxq_pack`,
`ng_sw_rx` – Sache von `ng/tb/sw_rx` und `ng/tb/c1`).

**NG-Stand (HNAP-NG Stufe A), Lauf vom 2026-11-27 über `tb/run_all.sh ap31`: `HNAP_AP31_RESULT PASS`.** Das Paket prüft
jetzt `ng/rtl/ng_axil_regs.v` und `ng/rtl/ng_usertab.v` (mit `hnap_irq`, `hnap_rxq`, `hnap_rxq_pack`, `hnap_txmem` aus
`rtl/`) gegen `ng/rtl/ng_regs.yaml` und den Text von `docs/ARCHITEKTUR.md` §8 dieses Baums. 59 Einzelprüfungen
(`build/checks.txt`), 15 Kriterien (`build/criteria.txt`): 67 091 Soll-Worte ohne Abweichung, 74 664 Befehle,
649 504 Takte (`build/main/info.txt`); YAML ↔ ARCH 54 Zeilen / 156 Angaben / 0 Befunde. Neu geprüft: `UE_ID[11:8]
stufe_dl`, `TX_DESC0/1` je Slot `{valid, stufe[3:0], rv[1:0], 0}` (Bit 0 liest 0), USERTAB `[4:1] ul_stufe` /
`[5] ctx_valid`, `NG_CFG` 0x150 (Reset 0, Maske 0x30F, Ausgang `ng_cfg`), `VERSION` 0x0002_0000, `FEATURES` als
Parameter mit 0x3F / 0x23 / 0x40 (Kriterium Z3: Bit 5 `ng`, Bit 6 `trace`), 15 Transportblöcke der Stufen 0 … 14 in
TXMEM (26 … 433 Byte), C-Header (`hdr_test.c`: Masken der neuen Felder, Kopf `0xA6`). 27 RTL-Mutanten (13 neue für die
NG-Felder) und ein verfälschter Soll-Wert werden erkannt. Nicht geprüft: das Paketformat `0xA6` im RTL (`ng_rxq_pack`
gibt es noch nicht; nur YAML ↔ ARCH ↔ Header). Der Rest dieses Protokolls beschreibt den HNAP-Stand vom 2026-11-23.

Stand: 2026-11-23. Aufruf: `make -C tb/ap31 all` (Exit-Code 0 nur, wenn alle Kriterien erfüllt sind; Laufzeit ≈ 2,5 min,
davon ≈ 10 s Hauptlauf, der Rest sind 15 Negativläufe). Messwerte dieses Protokolls stammen aus
`tb/ap31/build/checks.txt`, `build/criteria.txt`, `build/main/info.txt` und `build/main/sections_result.txt` des
letzten Laufs. **Ergebnis: alle harten Abnahmekriterien erfüllt (`HNAP_AP31_RESULT PASS`, Exit-Code 0).**

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_regs.yaml` | Registertabelle ARCH §8.1–§8.3 maschinenlesbar: 9 Fenster, 74 Register mit Feldern, Zugriffsart, Reset; RXQ-Format; TXMEM-Lage |
| `sw/hnap_regs.h` | C-Header, erzeugt von `sw/tools/gen_regs_h.py` aus der YAML-Datei (951 Zeilen) |
| `rtl/hnap_axil_regs.v` | AXI4-Lite-Slave (18 bit Adresse), REG-Fenster, Sendeprotokoll (COMMIT/Latch/`SCHED_SNAP`), Fensterbus; instanziiert `hnap_irq` (2×), `hnap_txmem`, `hnap_usertab` |
| `rtl/hnap_irq.v` | W1C-Statusregister mit Hardware-Vorrang, Maske, `irq_o` (Pegel) |
| `rtl/hnap_rxq.v` | Paket-FIFO 4096 × 32, paketweise sichtbar, Überlaufmarke |
| `rtl/hnap_rxq_pack.v` | baut ein Paket im Format ARCH §8.3 aus Kopffeldern und Bytes (zusätzlich, siehe `docs/abweichungen/ap31.md`) |
| `rtl/hnap_txmem.v`, `rtl/hnap_usertab.v` | TXMEM (1 RAMB36, Port B byteweise für die Sendekette), USERTAB |
| `tb/common/axil_bfm.v` | AXI-Lite-Master-BFM (`write` mit Modus AW/W gleichzeitig, AW zuerst, W zuerst; `read`) |
| `tb/ap31/` | `tb_ap31.v` (Interpreter), `ap31_model.py` (Golden-Model + Stimulus), `check_yaml_arch.py`, `cmp_sections.py`, `hdr_test.c`, `run_ap31.sh`, `Makefile` |
| `docs/abweichungen/ap31.md` | Präzisierungen gegenüber ARCH (Schnittstellen, Commit-Fenster, Überlaufmarke, CNT-Belegung …) |

## Prüfverfahren

- **Soll-Werte** erzeugt `ap31_model.py` aus `rtl/hnap_regs.yaml` (Masken, Reset, Zugriffsarten) und dem in ARCH §2.3,
  §8.2–§8.4 beschriebenen Verhalten – ohne Kenntnis des RTL (Ebene B). Die Testbench ist ein Interpreter ohne eigene
  Soll-Werte: sie führt 63 676 Befehle aus (3 620 Schreib-, 52 970 Lesezugriffe über das BFM, 284 zeitgenaue
  Schreib-/Puls-Überlagerungen, 170 RXQ-Pakete, 4 352 Bytezugriffe auf TXMEM Port B) und gibt 58 997 Worte an
  `hnap_tb_cmp` (bitgenau, PASS nur bei 0 Abweichungen und gleicher Wortzahl). 617 024 Takte.
- **Nutzdaten aus den C-Vektoren** (Ebene A): TXMEM mit `dl_mcs0…6/s1_fecin_bytes.txt` (je der erste DL-Slot, Längen
  62/93/125/187/188/282/251) und einem MCS-5-Block aus `dl_mix`; RXQ mit allen 76 Datensätzen von
  `dl_mix/r4_dec_bytes.txt` und einem 4032-Softbit-Block aus `dl_mix/r3_fecin_soft.txt`. Vor dem Lauf
  `sha256sum -c` über alle 238 Vektordateien (rc = 0).
- **YAML ↔ ARCH:** `check_yaml_arch.py` liest die Tabellen in ARCH §8.1/§8.2 und prüft Offset, Name, Zugriffsart jeder
  der 53 Registerzeilen, 117 Feld-/Bit-/Vorgabeangaben und die Vollständigkeit in beiden Richtungen: 0 Befunde.
- **Empfindlichkeit:** ein um 1 verändertes Soll-Wort und 14 RTL-Mutanten (je ein eingebauter Fehler) müssen scheitern.
- PLAN §1 Regel 5 (zwei Strobe-Raster) ist nicht anwendbar: kein Modul dieses Pakets hat `smp_stb`.

Ein Fehler wurde auf diesem Weg im RTL gefunden und behoben: die Lesemaske von `UE_DLCTRL` war `0x070133FF` statt
`0x07013FFF` (Feld `ul[11:8]` halb abgeschnitten); das Modell aus der YAML-Datei meldete 2 Abweichungen.

## Abnahmekriterien (PLAN §3, Zeile AP-31)

| Nr. | Kriterium | Messwert | Ergebnis |
|---|---|---|---|
| K1 | jedes Register: Reset-Wert | 145 Soll-Worte (alle 84 Wortadressen 0x000–0x14C + 6 unbelegte Adressen, 16 USERTAB-Einträge, 39 Ausgangsbusse nach Reset), 0 Abweichungen; Reset jedes der 74 Register = YAML-Wert | **erfüllt** |
| K2 | jedes Register: RW/RO/W1C/WO-Verhalten | 14 231 Soll-Worte, 0 Abweichungen. Je Register: Schreiben von `FFFFFFFF`, `0`, `A5A5A5A5`, `5A5A5A5A`, jedes WSTRB-Byte einzeln, WSTRB = 0; nach `FFFFFFFF` und `0` Rücklesen **aller** Register (Nebenwirkungen); RO-Register mit Eingangsmustern alle-1/zufällig/0; `ROLE`-Sperre bei `tb_run = 1`; WO-Register lesen 0 und lösen aus (`TB_SET_EPOCH`, `CTX_CMD`, `FEC_JOB.start`, `COMMIT`); `T_ABS`-Latch; `send_ra`; Zähler; Ausgangsbusse = Registerinhalt | **erfüllt** |
| K3 | W1C mit gleichzeitigem Hardware-Set verliert kein Ereignis | 692 Soll-Worte, 0 Abweichungen. Für jede der 7 Puls-Quellen von `IRQ_STATUS` und der 6 Eingangs-Quellen von `ERR_STATUS`: Puls −4…+4 Takte um den Takt, in dem das Löschen wirkt, mit BREADY-Verzögerung 0 und 2; Löschen aller Bits bei gleichzeitig feuernder Quelle. Takte, in denen Löschen und Setzen desselben Bits wirklich zusammenfielen: 40 (`IRQ_STATUS`), 24 (`ERR_STATUS`) – in allen bleibt das Bit gesetzt. Der Wirkzeitpunkt wird an `irq_o` gemessen (Schreibzugriff wirkt im 3. Takt nach AWVALID/WVALID) | **erfüllt** |
| K4 | AW vor W, W vor AW, gleichzeitig | 333 Soll-Worte, 0 Abweichungen. Modi gleichzeitig / AW zuerst / W zuerst mit Abstand 0…6 Takte, je auf `SCRATCH`, TXMEM, USERTAB, Fensterbus und mit Teil-WSTRB; BREADY/RREADY-Verzögerung 0, 1, 3; zusätzlich Schreiben und Lesen gleichzeitig | **erfüllt** |
| K5 | RXQ-Paket Rundlauf im Format ARCH §8.3 inkl. Überlaufmarke | 35 275 Soll-Worte, 0 Abweichungen. Rundlauf Kopffelder + Bytes → `hnap_rxq_pack` → `hnap_rxq` → `RXQ_LEVEL`/`RXQ_DATA`: 76 Pakete aus `r4_dec_bytes` (Längen 3…282), 1 Softbit-Paket (4032), Längen 0, 1, 2, 3, 4, 5, 7, 8, 9, 4095; Lesen während des Schreibens (6 Fälle); Überlauf: 71 Pakete, davon 42 angenommen, 29 verworfen, 17 Überlaufmarken (`A5F00000`, 0, W0 des ersten verworfenen Pakets, Zähler), keine zweite Marke je Episode; Abbruch am letzten Wort 11×, `wr_ready`-Pause der Marke 15 Takte; `ERR_STATUS.rxq_ovf`, `CNT_RXQ_OVF`, `IRQ_STATUS.rxq_ne` (Pegel), `STATUS.rxq_empty`. Der C-Header zerlegt den Rundlauf-Strom wieder in genau die Bytes von `r4_dec_bytes.txt` (`cmp`) | **erfüllt** |
| K6 | TXMEM-Bytelage | 5 440 Soll-Worte, 0 Abweichungen. 8 Transportblöcke (MCS 0…6 aus den Vektoren) per AXI als Little-Endian-Worte in alle 8 Bereiche (Parität × Slot) geschrieben, letztes Teilwort mit Teil-WSTRB; alle 4096 Bytes über Port B gelesen = Vektorbytes bzw. Hintergrundmuster; alle 1024 Worte per AXI zurückgelesen; 64 Einzelbyte-Schreibzugriffe | **erfüllt** |
| K7 | `COMMIT`-Latch und `late_commit`; `COMMIT` nach dem Latch-Punkt wird verworfen und überschreibt die gelatchte Parität nicht | 2 014 Soll-Worte, 0 Abweichungen. BS: 8 Subframes tick → schreiben → COMMIT → Latch (Ausgänge = Schattenwerte, `valid` gelöscht, `pending` gelöscht); zweiter Latch ohne COMMIT liefert 0; fehlendes COMMIT → 0, `late_commit`, `CNT_LATE`, IRQ `LATE`; COMMIT nach dem Latch-Punkt (4 Fälle): gelatchte Ausgaben unverändert, `late_commit`, `CNT_COMMIT_DROP`, `valid` gelöscht, wirkt im nächsten Fenster nicht nach; COMMIT −3…+3 Takte um den Latch-Punkt (im selben Takt: 2 Fälle, verworfen); Deskriptor-Schreiben gegen Latch-Punkt; UE: Fenster über DLCTRL, Latch je Slot/ULCTRL, `lat_need` | **erfüllt** |
| K8 | `SCHED_SNAP` hält den Zählerstand des `SF_TICK` bis zum nächsten | 169 Soll-Worte, 0 Abweichungen. 12 `SF_TICK` mit zufälligem Zählerstand; dazwischen je 6 Änderungen von `TB_TX` (auch über die Subframe-Grenze), Wartezeiten bis 300 Takte, Schreibversuch auf `SCHED_SNAP` | **erfüllt** |
| K9 | `SYNC_RSSI_E` = `E[37:6]` ohne Überlauf bei Vollausschlag | 63 Werte von `E` (u38), 0 Abweichungen; `E = 2^37` (Vollausschlag, 64 × 2^31) → `0x80000000`, `E = 2^38 − 1` → `0xFFFFFFFF`, `E = 63` → 0; im RXQ-Kopf `W3[15:0] = E[37:22]` | **erfüllt** |

Zusätzliche Prüfungen (nicht im PLAN als Kriterium genannt, im Exit-Code enthalten):

| Nr. | Prüfung | Messwert | Ergebnis |
|---|---|---|---|
| K10 | `hnap_regs.yaml` = ARCH §8, `sw/hnap_regs.h` daraus erzeugt | Abgleich 53 Zeilen / 117 Angaben / 0 Befunde; Header zweimal erzeugt bitgleich und gleich der abgelegten Datei; `gcc -std=c99 -Wall -Wextra -Werror -pedantic` rc = 0 | erfüllt |
| K11 | drei Werkzeugstufen je RTL-Datei (PLAN §1 Regel 4) | 6 RTL-Dateien ohne `--tb` und 2 Testbench-Dateien mit `--tb`: je 0 fehlgeschlagene Stufen (iverilog, verilator, xvlog) | erfüllt |
| Z1 | USERTAB | 117 Soll-Worte, 0 Abweichungen (`valid`, `ul_mcs`, `ctx_valid` RO, Abfrage-Port, Adressen außerhalb der 16 Einträge) | erfüllt |
| Z2 | Fensterbus | 518 Soll-Worte, 0 Abweichungen (alle 9 Fenster und die Lücken, erste/letzte Adresse, Antwortverzögerung 0/1/7/100 Takte, ohne Antwort SLVERR nach 256 Takten) | erfüllt |
| NEG | Empfindlichkeit | verfälschtes Soll-Wort: Bericht `FAIL 58997 58997 1 19999`; YAML-Abgleich erkennt 3/3 eingebaute Fehler; 14/14 Mutanten scheitern mit Abweichungen im jeweiligen Kriterium (K1: 2, K2: 150, K3: 66, K4: 285, K5: 17 / 155 / 19 034, K6: 4 332, K7: 183 / 6 / 71, K8: 83, K9: 59 / 32) | erfüllt |

## Weitere Messwerte

- AXI-Zugriff: ein Schreibzugriff wirkt im 3. Takt nach AWVALID/WVALID (`cal_xo = 2`); kein Zugriff überschritt die
  BFM-Grenze von 5000 Takten.
- Synthese (Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, 10 ns; **nur Synthese-Schätzung, kein
  Place & Route**, nicht Teil von `make all`): `hnap_axil_regs` 1260 LUT / 1488 FF / 1 RAMB36, WNS +4,19 ns;
  `hnap_rxq` 148 LUT / 155 FF / 4 RAMB36, WNS +2,58 ns; `hnap_rxq_pack` 110 LUT / 172 FF, WNS +6,38 ns. Summe
  1518 LUT / 1815 FF / 5 RAMB36 gegenüber der Schätzung 1500 / 2000 / 5 in ARCH §7. TXMEM und RXQ werden als
  Block-RAM inferiert, keine Latches.

## OFFEN

1. **Verspätetes COMMIT nach mehr als einem Subframe-Paar.** Das Commit-Fenster einer Parität öffnet zwei Subframes
   später erneut; ein COMMIT, das so lange verspätet ist, dass es in dieses nächste Fenster fällt, kann die PL nicht von
   einem pünktlichen unterscheiden (COMMIT trägt keine Subframe-Nummer). Der Fall „COMMIT nach dem Latch-Punkt, vor dem
   nächsten `SF_TICK` dieser Parität“ ist abgedeckt und geprüft. Für den Rest muss die Andockschicht (AP-50) vor dem
   COMMIT `SCHED_SNAP` erneut lesen, oder COMMIT erhält ein Subframe-Feld (ARCH-Änderung).
2. **Latch-Schnittstelle** (`lat_stb`, `lat_par`, `lat_mask`, `lat_ucslot`, `lat_last`, `lat_need`) und die Ausgänge
   `lat_assign0/1`, `lat_desc0/1`, `lat_ulctrl` stehen nicht in ARCH §6; AP-16/AP-20/AP-22 müssen sie so bedienen, wie
   in `docs/abweichungen/ap31.md` §4 festgelegt. Wer im UE `lat_need` bildet (Zuweisung aus dem DLCTRL), ist dort zu
   entscheiden.
3. **`sync_e` ist 38 bit breit**, ARCH §6.5 nennt für `hnap_sync` `rssi_e[31:0]`; Abstimmung mit AP-24/AP-40.
4. **CNT-Belegung 0x100–0x13C** ist eine Festlegung dieses Pakets; „je Kanalart“ ist auf Daten/Steuerkanal/Sync-Info/
   RACH verdichtet (DL und UL teilen sich je nach Rolle dieselben Zähler). Löschen nur über `rst`.
5. **Vorgaben** von `RATE_SHIFT` und `PTT` (hier 0) sowie die Breite von `TRACE_SEL` (hier 8 bit) nennt ARCH nicht.
6. **Nicht geprüft:** Simulation mit einem zweiten Simulator (Verilator nur als Lint-Stufe); Timing nach Place & Route;
   Einbindung als Modulreferenz ins Block-Design (kein AWPROT/ARPROT) – AP-41; gleichzeitiges Lesen der RXQ, während
   ein Paket an der Füllgrenze verworfen wird (Lesen während des Schreibens ist nur fern der Füllgrenze geprüft).
7. **Fensterbus:** Lücken des Adressraums (0x06000–0x07FFF, 0x0A000–0x0FFFF) laufen auf den Fensterbus; ohne Antwort
   von `hnap_top` gibt es SLVERR nach 256 Takten. Ob dort OKAY/0 gewünscht ist, entscheidet AP-40.
8. Die Soll-Werte stammen aus einem Modell desselben Pakets (Ebene B); unabhängig davon sind nur die Nutzdaten
   (C-Vektoren) und die Registertabelle (Abgleich gegen den ARCH-Text).
