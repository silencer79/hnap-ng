# Entwurf „Maximale Wiederverwendung“ – HNAP-PHY in der PL des LibreSDR

Stand: 2026-11-23. Blickwinkel dieses Entwurfs: **so viel wie möglich wiederverwenden** – openwifi-LibreSDR-Plattform, openofdm_rx/tx, Xilinx-IP, ADI-IP, TETRA-Infrastruktur – und nur das Nötigste neu schreiben. Die Lizenz- und Anpassungskosten jeder Übernahme werden ausgewiesen, auch wenn das Ergebnis gegen die Übernahme spricht.

Grundlage sind die Spec-Dokumente `01_…10_*.md` in diesem Verzeichnis (im Folgenden `[01]`…`[10]`, mit Abschnittsnummer). Eigene Nachprüfungen für diesen Entwurf liegen unter `/home/kevin/claude-ralph/hnap/fpga/scratch/entwurf_reuse/` (Vivado-OOC-Synthese der IP-Kandidaten, Skript `ip_est.tcl`, Berichte `util_*.rpt`).

Kürzel für Belegstellen (wie in den Spec-Dokumenten):

| Kürzel | Pfad |
|---|---|
| `HNAP/` | `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/` (Commit `8c70b68`) |
| `LIQ/` | `HNAP/liquid-dsp/` |
| `RX/` | `/home/kevin/openwifi/openwifi-hw/ip/openofdm_rx/` (nur gelesen, Commit `232199c`) |
| `TX/` | `/home/kevin/claude-ralph/hnap/refs/openwifi-hw/ip/openofdm_tx/` |
| `OWHW/` | `/home/kevin/claude-ralph/hnap/refs/openwifi-hw/` |
| `ADI/` | `/home/kevin/openwifi/openwifi-hw/adi-hdl/` (nur gelesen) |
| `VIV/` | `/opt/Xilinx/Vivado/2022.2/data/ip/xilinx/` |
| `TZP/` | `/home/kevin/claude-ralph/tetra-zynq-phy/` (nur gelesen) |
| `TV2/` | `/home/kevin/claude-ralph/tetra-v2/` (nur gelesen; Sekundärquelle mit Board-Messwerten, siehe `[07]` §0) |
| `REF/` | `/home/kevin/claude-ralph/hnap/fpga/ref/` (C-Referenz-Build, Harness, Vektoren) |
| `EST/` | `/home/kevin/claude-ralph/hnap/fpga/scratch/entwurf_reuse/` |

Kennzeichnung: **OFFEN** = nicht im Code oder durch Lauf belegt. **[Schätzung]** = Ingenieurschätzung ohne Synthese.

---

## 0. Kurzfassung

1. **Die Plattform ist der große Wiederverwendungsgewinn, nicht der OFDM-Kern.** Wiederverwendet werden: `axi_ad9361` (ADI, unverändert), der PS7-Parametersatz, die Stiftbelegung und der Linux-/Boot-Stand von openwifi-LibreSDR, das Minimal-Blockdesign-Muster aus `TV2`, die AXI-Lite-/CDC-/Testbench-Muster aus `TZP`. Das spart den gesamten Board-Bring-up.
2. **openofdm ist als Code-Spender ehrlich bewertet fast wertlos:** aus `openofdm_rx` (Apache-2.0) sind 4 Hilfsmodule mit zusammen 205 Zeilen unverändert brauchbar (`delayT`, `dpram`, `calc_mean`, `complex_to_mag`; `[06]` §4.1), von rund 5 500 Zeilen der Kernmodule; aus `openofdm_tx` (AGPLv3) wird **nichts** kopiert. Übernommen werden vier *Strukturen*: Strobe-Pipeline, Ringpuffer → xfft-Anbindung, gemeinsam genutzte Phasen-/Rotationseinheit, Entzerrer-Divisionsstruktur.
3. **Xilinx-IP statt Eigenbau, wo lizenzfrei und mit bitgenauem C-Modell vorhanden:** `xfft` 9.1 (RX-FFT und TX-IFFT), `fir_compiler` 7.2 (×8-Ratenwandler mit den Pluto-Koeffizienten), `cordic` 6.0 (arg/Betrag und Drehung), `div_gen` 5.1, XPM-FIFOs/-CDC, `axi_bram_ctrl`, `axi_fifo_mm_s`. Für `xfft`, `fir_compiler`, `cordic` und `div_gen` liefert Vivado bitgenaue C-Modelle (`VIV/<kern>/cmodel/<kern>_bitacc_cmodel_lin64.zip`, Verzeichnisse von mir aufgelistet), die in das Golden-Model eingebunden werden. **Nicht** verwendbar: Xilinx-Viterbi (kostenpflichtig, `VIV/viterbi_v9_1/component.xml:1601-1604`). Preis dieser Entscheidung: alle Tests mit IP laufen in `xsim`, nicht in iverilog/verilator (die Simulationsnetzlisten der IP sind verschlüsselt, eigener Versuch in `EST/`, §9.2).
4. **Neu geschrieben werden muss alles HNAP-/liquid-Spezifische** (rund 25 Module): Rahmen-/Slot-Zeitsteuerung, liquid-`ofdmframesync` in Festkomma, Kanalschätzung mit Polynomglättung, Pilot-Nachführung, Soft-Demapper, Block-Interleaver, Block-Viterbi (bitgenau zur SSE2/NEON-Variante von libfec), Faltungscodierer, CRC (liquid-Eigenheit), Mapper, Pilot-/Präambel-Erzeugung, PS/PL-Naht.
5. **PS/PL-Schnitt:** Zielbild wird erreicht – gesamte PHY inkl. Sync/CFO/Kanalschätzung/FEC und TDMA-Zeitsteuerung in der PL; MAC (Scheduler, Nachrichten, Fragmentierung, TAP), AGC-Stellgröße, LO-/Gain-Steuerung und CRC-Erzeugung der Datenkanäle bleiben in C auf dem ARM. Abweichungen sind in §2.3 begründet.
6. **Ein Bitstrom für BS und UE** (Rollenbit im Register): die Blöcke sind dieselben, nur Rahmentabellen, Pilot-Reset-Regel und Kontextverwaltung unterscheiden sich.
7. **Ressourcen:** Plattform + HNAP-PHY ≈ 21 800 LUT / 26 500 FF / 79 DSP48 / ≈ 41 RAMB36 – 41 % der LUT, 25 % der FF, 36 % der DSP und 29 % des Block-RAM des XC7Z020 (§6; ADI-IP am Board-Build gemessen, Xilinx-IP hier synthetisiert, Eigenmodule geschätzt).

**Ehrliches Fazit zum Blickwinkel:** „openofdm als Basis umbauen“ ist nicht tragfähig; „openwifi-LibreSDR-Plattform + Xilinx-/ADI-IP als Basis, HNAP-Kern neu“ ist es. Der Wiederverwendungsgrad liegt bei der Infrastruktur nahe 100 %, beim Signalverarbeitungskern unter 10 % (gemessen in Codezeilen), bei den Rechenkernen (FFT, FIR, Dividierer, Speicher, FIFOs) bei 100 % über IP.

---

## 1. Wiederverwendungsbilanz

### 1.1 Was übernommen wird

| # | Baustein | Quelle | Art der Übernahme | Lizenz | Anpassungsaufwand |
|---|---|---|---|---|---|
| W1 | `axi_ad9361` (LVDS, 2R2T, `clk = l_clk`) | `ADI/library/axi_ad9361/` (paketiert, `component.xml` vorhanden) | unverändert als IP; Parameter wie `OWHW/boards/libresdr/src/system.bd:1463-1518` (`[07]` §4.1) | GPLv2 **oder** ADI-BSD (`ADI/library/util_fir_int/util_fir_int.v:17-31`; gleicher Kopf in `axi_ad9361.v:19-31` laut `[08]`) | keiner an der IP; Register nach dem Laden selbst setzen (§8.4) |
| W2 | PS7-Parametersatz (Quarz 50 MHz, DDR MT41K256M16 RE-125, Bankspannungen, MIO, FCLK0/1) | `OWHW/boards/libresdr/src/system.bd:407-1331` (`[07]` §6, §9.2) | Werte in eigenes `create_bd.tcl` übertragen; `PCW_IRQ_F2P_MODE` auf `DIRECT` ändern (`[07]` Risiko „Interrupt-Nummer“) | Quelle AGPL-3.0; übernommen werden Konfigurationswerte, Reichweite der AGPL darauf **OFFEN** (`[08]` Offen) | 1 Tag |
| W3 | Stiftbelegung | `OWHW/boards/libresdr/src/system.xdc:43-141` (`[07]` §2) | Stiftliste in neues XDC schreiben, `set_false_path`-Zeilen `:31,36` nicht übernehmen (`[07]` §9.5) | wie W2 | 0,5 Tage |
| W4 | EMIO-/Top-Verdrahtung | `OWHW/boards/libresdr/src/system_top.v:125-133,192-193` (`[07]` Fakten) | als Vorlage für neu geschriebenes `hnap_board_top.v` | AGPL bzw. ADI (`[07]` §11) | 1 Tag |
| W5 | Minimal-Blockdesign-Muster (PS7 + `proc_sys_reset` + Interconnect + `axi_ad9361` + Modulreferenz) | `TV2/scripts/create_bd.tcl` (`[07]` §9.1) | Muster, Skript neu | eigenes Vorprojekt, keine Lizenzdatei (`[08]` §2.4) → Eigentümerentscheidung, formal **OFFEN** | 2 Tage |
| W6 | Linux-Abbild, Devicetree, AD9361-Treiber, Bitstrom-Ladeablauf | openwifi-LibreSDR-SD-Abbild; `kernel.patch`; `load_fpga_img.sh:36-83` (`[07]` §7) | Abbild unverändert booten; DT: openwifi-Knoten entfernen, UIO-Knoten ergänzen | GPL (Kernel) | 2 Tage + Board-Klärungen O3/O4/O14 (`[07]` §10) |
| W7 | `fir_compiler` 7.2 ×8 Dezimation/Interpolation mit `coefile_int.coe` | Xilinx-IP + `ADI/library/util_fir_int/coefile_int.coe`; Konfiguration wie `ADI/projects/common/xilinx/adi_fir_filter_bd.tcl:37-60,145-168` und `ADI/projects/pluto/system_bd.tcl:205-206,220-221` | IP neu instanziiert, Pluto-Parameter, Takt 8,192 MHz | Xilinx-EULA (kein `paymentRequired`), COE-Datei ADI | 2 Tage; bitgenaues C-Modell vorhanden |
| W8 | `xfft` 9.1, 64 Punkte, unskaliert, natürliche Reihenfolge | Xilinx-IP; Konfigurationsvorlage `RX/ip_repo/xfft/xfft_v9.xci` (Pipelined Streaming, 16 Bit, unskaliert, Abschneiden – von mir ausgelesen), Anbindung `RX/verilog/sync_long.v:310-330` | 2 Instanzen (RX vorwärts, TX rückwärts) | Xilinx-EULA, kein `paymentRequired` (`VIV/xfft_v9_1/component.xml`, geprüft) | 3 Tage inkl. C-Modell-Anbindung |
| W9 | `div_gen` 5.1 (Radix-2) | Xilinx-IP; Vorlage `RX/verilog/divider.v:19-26` | 1 Instanz, zeitgeteilt | Xilinx-EULA | 1 Tag; bitgenaues C-Modell vorhanden |
| W9b | `cordic` 6.0: eine Instanz „Translate“ (Betrag + Phase), eine Instanz „Rotate“ | Xilinx-IP; ersetzt `phase.v`/`rotate.v` von openofdm, übernimmt deren Rolle als geteilte Einheit | 2 Instanzen, wortseriell, zeitgeteilt | Xilinx-EULA, kein `paymentRequired` (`VIV/cordic_v6_0/component.xml`, geprüft) | 2 Tage; bitgenaues C-Modell vorhanden (`VIV/cordic_v6_0/cmodel/`) |
| W10 | XPM (`xpm_fifo_async`, `xpm_cdc_*`, `xpm_memory_*`), `axi_bram_ctrl`, `axi_fifo_mm_s`, `proc_sys_reset`, AXI-Interconnect | Vivado | Standard | Xilinx-EULA | – |
| W11 | Hilfsmodule `delayT.v` (32 Z.), `dpram.v` (63 Z.), `calc_mean.v` (46 Z.), `complex_to_mag.v` (64 Z.) | `RX/verilog/` (`[06]` §4.1, §4.11) | 1:1-Kopie mit Lizenzvermerk; `dpram.v` trägt eigene Lizenz mit Namensnennung (`RX/verilog/dpram.v:3-16`) | Apache-2.0 (`RX/LICENSE.txt:1-2`) | 0,5 Tage |
| W12 | Strukturen aus openofdm_rx: Strobe-Schema `{I[31:16],Q[15:0]}` (`RX/verilog/sync_short.v:75-76`), Ringpuffer vor der FFT (`RX/verilog/sync_long.v:251-262`), geteilte Phaseneinheit (`RX/verilog/dot11.v:228-251`), `X·conj(H)/\|H\|²`-Division (`RX/verilog/equalizer.v:341-408`) | `RX/` | Idee, Code neu | – (Ideen sind nicht lizenzgebunden) | – |
| W13 | AXI-Lite-Registerautomat, Reset-Schema, CDC-Muster, AXI-Lite-BFM-Tasks, AXIS-Senke | `TZP/rtl/infra/tetra_axi_lite_regs.v`, `tetra_clk_reset.v`, `TZP/rtl/tetra_zynq_top.v:571-755`, `TZP/tb/tb_tetra_axi_lite_regs.v:171-258` (`[08]` §9 Nr. 1, 2, 7, 24, 25) | 1:1 bzw. Muster, mit den in `[08]` §9 genannten Korrekturen (Deklaration vor Benutzung, CDC der Steuerregister) | wie W5 | 3 Tage |
| W14 | C-Referenz-Build, Vektor-Harness, 238 Vektordateien, Python-Sendemodell | `REF/build_ref.sh`, `REF/harness/hnap_vecdump.c`, `REF/harness/check_vectors.py`, `REF/vectors/` (`[09]`) | unverändert als Golden-Quelle | HNAP LGPL-3.0, liquid MIT, libfec LGPL-2.1 | Erweiterungen in §9.5 |
| W15 | HNAP-MAC, Runtime-Gerüst, TAP | `HNAP/src/mac/*`, `HNAP/src/runtime/*` | unverändert bis auf Ersatz von `phy_bs.c`/`phy_ue.c` durch eine dünne PL-Schicht (§8) | LGPL-3.0 | 10 Tage |
| W16 | Tabellen aus der Referenz: Interleaver-Permutationen, QAM-Nachbartabellen, Konstellationen, S0/S1, Pilot-PN | `REF/vectors/tables/` (`intlv_perm_mcs0..6.txt`, `const_qam*.txt`, `s0_time.txt`, `s1_time.txt`, `pilot_pn.txt`; `[09]` §8.6) | als ROM-Inhalte (`$readmemh`) | Herkunft liquid (MIT); lizenzrechtliche Einordnung der Tabellen **OFFEN** (`[01]` Offen) | 1 Tag (Konverter) |

### 1.2 Was geprüft und verworfen wurde

| Kandidat | Befund | Entscheidung |
|---|---|---|
| openwifi-`system.bd` entkernen | Taktkette (`clk_wiz_0`, 40 MHz Eingang) trägt bei 2,048 MS/s nicht; `rx_intf`/`tx_intf` fest 40→20 MS/s; SPI läuft durch `xpu`; `.bd` ist ein 2023.2-Artefakt und lokal verändert (`[07]` §3.2, §4.4, §1.3, §9.1) | **nein**; nur W2–W4 |
| `openofdm_rx`-Datenpfad (`sync_short`, `sync_long`, `equalizer`, `demodulate`, `deinterleave`, `ofdm_decoder`, `dot11`) | 802.11 hartverdrahtet; liquid-Algorithmen strukturell anders (`[06]` §4.2–4.10, §8) | **nein** |
| `phase.v` (atan über Dividierer + ROM), `rotate.v` | Auflösung 1/512 rad ≈ 80 Hz NCO-Schritt bei 256 kS/s; `phase` hängt mit `DELAY(37)` an der Dividiererlatenz (`RX/verilog/phase.v:81`; `[06]` §4.6) | **nein**; Xilinx `cordic` (W9b) |
| Xilinx `viterbi` 9.1 | `paymentRequired true`, Lizenzschlüssel `viterbi@2014.10` (`VIV/viterbi_v9_1/component.xml:1601-1604`); lokale Evaluierungslizenz abgelaufen; 3-Bit-Soft, gleitendes Traceback – nicht referenzgenau (`[06]` §5, §4.9) | **nein**; eigener Block-Viterbi |
| Xilinx `convolution` 9.0 (Faltungscodierer) | lizenzfrei (geprüft), aber der Codierer sind 30 Zeilen; Punktierung über die Tailbits und Byte-Auffüllung (`[01]` Fakten) müssten ohnehin außen herum gebaut werden | **nein** |
| `openofdm_tx` (`dot11_tx`, `convenc`, `modulation`, `punc_interlv_lut`) | AGPLv3; 802.11-spezifisch (`[06]` §6, §7) | **nein**, nichts kopieren |
| Gisselquist-IFFT `ifftmain` aus `openofdm_tx` | LGPLv3 (`TX/src/ifftmain.v:47-67`), mit iverilog simulierbar, Faktor 1/32, Überlauf wickelt um, LSB-Rundung ungeklärt (`[06]` §6) | **nein** als Hauptweg (zweiter FFT-Typ neben `xfft`, kein C-Modell); **Rückfallebene**, falls eine reine iverilog-Simulation der Sendekette verlangt wird |
| `TZP`-Blockdesign | `axi_ad9361/clk` an FCLK0 statt `l_clk` (`TZP/scripts/create_bd.tcl:297`; `[08]` Fakten) | **nein** |
| `tetra_viterbi_decoder.v`, TETRA-CRC/-Scrambler/-Interleaver | K = 5, Rate 1/3, Register statt RAM; TETRA-spezifisch (`[08]` §9 Nr. 28–30) | **nein** |
| ADI `util_fir_int`/`util_fir_dec` (paketierte Hüllen) | fest auf 61,44 MHz Takt und `Truncate_LSBs` parametriert (`ADI/library/util_fir_int/util_fir_int_ip.tcl:8,26,30`), mit eigenem `ready_counter` (`util_fir_int.v:55-64`) | **nein**; `fir_compiler` direkt mit den Pluto-Parametern (W7) |
| ADI-Pluto-Struktur (`axi_dmac`, `cpack`, `upack`) als Träger | für PL-PHY Ballast; nur als optionale „P0-Referenz“ sinnvoll (`[07]` §9.5) | **nein** für den PHY; optional für eine Luft-Referenz |
| AXI-DMA + Kerneltreiber wie openwifi (`sdr.c`) | Nutzdatenrate < 1 Mbit/s, Rohabtastwerte 1 MB/s – trägt ein AXI-Stream-FIFO mit Interrupt (`[07]` §7.4) | **nein**; `axi_fifo_mm_s` + UIO |

### 1.3 Lizenzbewertung der Kombination (keine Rechtsberatung)

- **Zielvorschlag:** HNAP-FPGA-Quellen unter **LGPL-3.0-or-later** (wie HNAP, `HNAP/LICENSE:1-2`) oder GPL-3.0-or-later. Projektentscheidung, **OFFEN** (`[07]` Offen „Lizenz des HNAP-FPGA-Teils“).
- **ADI-IP:** Für die Kombination mit Apache-2.0- (W11) und LGPLv3-Code ist die **ADI-BSD-Option** zu wählen; sie erlaubt Bitstrom ohne Quelloffenlegung, solange er an einem ADI-Baustein hängt (Text in `ADI/library/util_fir_int/util_fir_int.v:26-31`) – AD9361/AD9363 auf dem LibreSDR erfüllt das. Die GPLv2-Option wäre mit Apache-2.0 und (L)GPLv3 nicht kombinierbar.
- **openofdm_rx (Apache-2.0):** vier Dateien, Vermerke erhalten, Lizenztext beilegen, Änderungen kennzeichnen (`[06]` §7). Unkritisch. Alternativ sind diese 205 Zeilen in einem halben Tag neu geschrieben – dann ist das Projekt frei von Fremdvermerken.
- **openwifi-hw (AGPL-3.0):** kein Quelltext wird kopiert. Übernommen werden Board-*Fakten* (Stiftnamen, PS7-Werte, EMIO-Zuordnung). Ob die AGPL solche Konfigurationswerte erfasst, ist **OFFEN** (`[08]` Offen); die risikoarme Fassung ist: XDC, Top und BD-Skript neu schreiben und die Werte als Tabelle aus `[07]` übernehmen.
- **Xilinx-IP:** im Repository liegen nur Tcl/`.xci`; erzeugte Netzlisten werden nicht verteilt. Die Vivado-EULA selbst wurde hier nicht gelesen: **OFFEN**.
- **liquid-dsp (MIT) / libfec (LGPL-2.1):** die HDL bildet Algorithmen nach, übersetzt keinen Code; Tabellen (W16) stammen aus liquid-Läufen. Einordnung **OFFEN** (`[01]`, `[04]` Offen); mit einer LGPL-3.0-Ziellizenz ist auch die strengere Lesart („abgeleitetes Werk von LGPL-2.1-or-later-Code“) verträglich, sofern libfec „or later“ erlaubt – im Dateikopf steht keine Version (`[06]` §7): **OFFEN**.
- **TETRA-Vorprojekte ohne Lizenzdatei** (`[08]` §2.4): W5/W13 setzen voraus, dass der Eigentümer sie unter die Ziellizenz stellt.

---

## 2. PS/PL-Schnitt

### 2.1 Grundsatz

Der Schnitt liegt auf der vorhandenen PHY↔MAC-Funktionsschnittstelle (`HNAP/src/phy/phy_bs.h:78-82`, `HNAP/src/phy/phy_ue.h:100-105`; Rückrichtung `mac_bs_rx_channel`, `mac_bs_add_new_ue` `HNAP/src/mac/mac_bs.h:102`, `mac_ue_set_assignments`, `mac_rx_cb`; vollständige Tabelle in `[05]` §2.2–2.5). Über die Naht laufen **Kanalbytes, Zuweisungen, Ereignisse und Messwerte** – keine Abtastwerte. Das ist zugleich die Variante mit der höchsten Wiederverwendung der C-Quellen: `src/mac/*` bleibt unverändert, ersetzt werden nur `phy_bs.c`, `phy_ue.c` und die Sample-Threads der Runtime.

### 2.2 Aufteilung

| Funktion | Ort | Begründung / Beleg |
|---|---|---|
| ×8-Ratenwandlung 2,048 MS/s ↔ 256 kS/s | PL (`fir_compiler`) | der Pluto-Baustein fehlt im LibreSDR-Design (`[05]` §5.3, `[07]` §5.1) |
| Rahmen-/Subframe-/Symbol-/Sample-Zähler TX und RX, DL/UL-Versatz, Timing Advance, PTT | PL | Zeitbasis sind gezählte 256-kHz-Strobes in der `l_clk`-Domäne (`[07]` §9.3 Regel 2) |
| S0/S1-Suche, Grob-/Fein-CFO, NCO, FFT, Kanalschätzung inkl. Polynomglättung, Pilot-Nachführung, Entzerrung | PL | Zielbild; die erste Daten-FFT (Sync-Info-Symbol) folgt 68 Samples = 266 µs nach der S1-Akquisition (`[04]` Fakten „Zeitablauf“), der Entzerrer muss kurz danach bereitstehen (§5.2) – ein Umweg über Linux wäre nur mit zusätzlicher Pufferung und ungewisser Latenz möglich |
| Soft-Demapper, Deinterleaver, Depunktierung, Viterbi, Descrambler | PL | größter Rechenzeitanteil der Software (`[10]` §9.2) |
| CRC-**Prüfung** aller empfangenen Kanäle | PL (Statusbit), Bytes gehen unverändert an die PS | `[05]` §7.3 |
| CRC8-**Erzeugung** für PHY-eigene Kanäle: DLCTRL, Sync-Info, Association Request | PL | diese Kanäle entstehen heute in der PHY (`HNAP/src/phy/phy_bs.c:123-164,230-261`, `HNAP/src/phy/phy_ue.c:450-497` laut `[02]`, `[03]`) |
| CRC16/CRC8-**Erzeugung** der MAC-Kanäle (Datenslots, ULCTRL) samt `rand()`-Füllbytes | **PS** (Abweichung vom Zielbild „gesamte PHY“) | liegt heute in der MAC (`HNAP/src/mac/mac_channels.c:108-124`); bleibt dort, damit `mac_channels.c` unverändert ist und die Füllbytes der Referenz aus dem Vektor stammen können (`[05]` §7.2) |
| FEC-Codierung, Interleaver, Mapping, Piloten, Präambeln, IFFT, CP | PL | `[05]` §7.3 |
| DLCTRL: BS baut es in der PL aus 10 Nibbles; UE decodiert und wertet es in der PL aus | PL | DL-Slot 0 beginnt 2 Symbole nach dem DLCTRL (`[05]` §7.3) |
| Empfängerkontext je Nutzer (BS, bis 14 Nutzer) | PL (Kontext-RAM) | ersetzt die `ofdmframesync`-Objekte in der MAC-Nutzerstruktur (`[05]` §2.3) |
| RSSI-Messung, CFO-Rückgabe, RACH-Zeitmessung | PL (Messwerte) | Register/Deskriptorfelder |
| MAC: Scheduler, Nachrichten, Fragmentierung, Assoziation, MCS-Wechsel, TAP | PS | `[05]` §7.2 |
| AGC-Stellgröße, TX-Gain-Regel, LO-Nachstimmung, AD9361-Konfiguration | PS | braucht den Kernel-Treiber (SPI); einmal je Frame (`[03]` §9.2, `[05]` §7.2) |
| Start-Trägersuche `phy_carrier_sync` (LO-Verstimmung, `HNAP/src/runtime/client.c:302-348` laut `[03]` §9.3) | PS, mit CFO-Messwerten aus der PL | IIO-Schreibzugriffe |

### 2.3 Abweichungen vom Zielbild und ihre Gründe

1. **CRC-Erzeugung der MAC-Kanäle bleibt in der PS** (siehe Tabelle). Folge: die PL prüft, erzeugt aber nicht – asymmetrisch, dafür bleibt die MAC-Quelle unverändert.
2. **AGC bleibt in der PS.** Der RSSI entsteht in der PL, die Gain-Einstellung läuft über den AD9361-Treiber. Eine PL-AGC über die `gpio_ctl`-Leitungen wäre ein eigenes Projekt.
3. **Zeitpunkt des Schedulers:** Die PL erzeugt den Scheduler-Interrupt an einer einstellbaren Symbolnummer und übernimmt die Zuweisungen an einer zweiten einstellbaren Symbolnummer; beide ersetzen `symbol == 48` (`[05]` §2.6) und die `DL_UL_SHIFT_COMP_*`-Konstanten (`[05]` §7.6).

### 2.4 Fristen der Software nach dem Schnitt

| Rolle | Ereignis (Interrupt) | Frist | Reserve |
|---|---|---|---|
| BS | `IRQ_SCHED` bei TX-Symbol `SCHED_SYM` (Vorgabe 32) des Subframes N | Zuweisungen und Transportblöcke für Subframe N+1 bis TX-Symbol `LATCH_SYM` (Vorgabe 56) geschrieben und per `COMMIT` freigegeben | 24 Symbole = 6,4 ms (Referenz: 16 Symbole = 4,25 ms, `[05]` §2.6) |
| UE | `IRQ_DLCTRL` nach Decodierung des DLCTRL (DL-Symbole 0–1) | UL-Transportblöcke für UL-Subframe N bis UL-Symbol `LATCH_SYM` (Vorgabe 60) des UL-Subframes N−1, das ist DL-Symbol 30 von Subframe N (UL-Symbol u liegt zeitgleich mit DL-Symbol u+34, `[01]` Fakten) | rund 27 Symbole ≈ 7,2 ms abzüglich Timing Advance (Referenz: 6,1 ms, `[05]` §2.6) |

Schreibt die Software zu spät, bleibt der Slot leer und das Bit `LATE` wird gesetzt (heute fehlt diese Rückmeldung, `[05]` §7.5).

---

## 3. Blockdiagramm

```
                                 PS (ARM, Linux)
  ┌────────────────────────────────────────────────────────────────────────────┐
  │  HNAP-MAC (unverändert)  ──  phy_bs_pl.c / phy_ue_pl.c (neu, dünn)          │
  │  TAP, Scheduler, AGC          /dev/uioN (IRQ)   /dev/mem bzw. UIO-mmap     │
  │  ad9361-Treiber (SPI0, sysfs/IIO-Attribute)                                 │
  └───────┬───────────────────────────┬──────────────────────┬────────────────┘
          │ M_AXI_GP0 (FCLK0 100 MHz) │                      │ IRQ_F2P[0]
  ┌───────▼────────┐  ┌───────────────▼──────┐  ┌────────────┴──────────────┐
  │ axi_bram_ctrl  │  │ hnap_regs (AXI-Lite) │  │ axi_fifo_mm_s (RX-Pakete)  │
  │ TB-Speicher    │  │ Steuer/Status/IRQ    │  │ axi_fifo_mm_s (IQ-Abgriff) │
  └───────┬────────┘  └───────┬──────────────┘  └────────────▲──────────────┘
 ═════════╪═══════════════════╪═════ CDC (BRAM / xpm_cdc / xpm_fifo_async) ═══╪═══
          │ Port B            │ Parameter, Befehle           │ AXI-Stream
  ┌───────▼───────────────────▼──────────────────────────────┴──────────────────┐
  │                       hnap_phy   (l_clk 8,192 MHz, Strobe 256 kHz)            │
  │                                                                               │
  │   hnap_frame_timer ── hnap_slot_table ── hnap_ptt ──► PTT / up_txnrx          │
  │        │ tx_sym, rx_sym, Symboltyp, Kontext-Nr.                               │
  │  TX ───┼──────────────────────────────────────────────────────────────────   │
  │   TB-Speicher ─► hnap_tx_ctrl ─► [hnap_crc8] ─► hnap_scramble ─► hnap_convenc │
  │        ─► hnap_interleaver(TX) ─► hnap_mapper ─► hnap_tx_grid (Zellen-RAM)    │
  │   hnap_tx_grid ─► hnap_ofdm_tx: Pegel-ROM, Pilot-LFSR ─► xfft(invers) ─► CP   │
  │                   S0a/S0b/S1-ROM ───────────────────────────► Skalierung I16  │
  │  RX ──────────────────────────────────────────────────────────────────────   │
  │   rx_iq ─► hnap_rx_buf (Ringpuffer) ─► hnap_derot (NCO 2^32, sin-ROM 1024)    │
  │        ─► xfft(vorwärts) ─┬─► hnap_sync (SEEKPLCP/S0a/S0b/S1, CFO, Timer)     │
  │                           ├─► hnap_chanest (G, Polynomglättung, R = 1/G)      │
  │                           └─► hnap_eq_pilot (X·R, Pilot-Fit, e^{-jθ}/g)       │
  │        geteilt: cordic(Translate), cordic(Rotate), div_gen, hnap_ctx_ram      │
  │   hnap_eq_pilot ─► hnap_cell_buf ─► hnap_demap ─► hnap_interleaver(RX)        │
  │        ─► hnap_depunct ─► hnap_viterbi ─► hnap_descramble ─► hnap_crc(prüfen) │
  │        ─► hnap_dlctrl_dec (UE) ─► hnap_rx_packer ─► AXI-Stream                │
  └──────▲───────────────────────────────────────────────────┬───────────────────┘
         │ rx_iq 16+16 Bit, Strobe 256 kHz                    │ tx_iq 16+16 Bit
  ┌──────┴──────────────┐                           ┌────────▼─────────────┐
  │ hnap_rate_rx        │                           │ hnap_rate_tx         │
  │ fir_compiler ÷8     │                           │ fir_compiler ×8      │
  └──────▲──────────────┘                           └────────┬─────────────┘
         │ adc_data_i0/q0, adc_valid_i0 (alle 4 l_clk)        │ dac_data_i0/q0, gehalten je dac_valid_i0
  ┌──────┴────────────────────────────────────────────────────▼─────────────┐
  │ axi_ad9361 (ADI, LVDS, 2R2T, clk = l_clk, AXI-Lite 0x7902_0000)          │
  └──────────────────────────────── AD9361 ─────────────────────────────────┘
```

Zwei Datenpfad-Klassen:

- **Sample-/Symbolpfad** (Zeitsteuerung, Ringpuffer, FFT, Entzerrung, OFDM-TX): 1-Takt-Strobes ohne Rückstau, Wortformat `{I[31:16], Q[15:0]}` – das Schema von openofdm_rx (`[06]` §3). Bei R = 8 stehen 32 `l_clk`-Takte je Abtastwert und 2 176 je OFDM-Symbol zur Verfügung (`[07]` §5.4); openofdm kommt mit 5 Takten je Abtastwert aus (`RX/Readme.rst:27-30` laut `[06]` §3).
- **Blockpfad** (Slot-weise Decodierung und Codierung): AXI-Stream-artiges `valid`/`ready`, weil hier RAM-gestützte Stapelverarbeitung läuft (Demapper → Deinterleaver → Viterbi nach Slot-Ende, wie der Slot-Thread der Software, `[05]` §2.3).

---

## 4. Modulliste

Formatangaben: `sN` = N Bit Zweierkomplement, `uN` = vorzeichenlos, `Qa.b` = a Ganzzahlbits (inkl. Vorzeichen) und b Nachkommabits. „stb“ = 1-Takt-Strobe. Alle Module außer den ausdrücklich genannten laufen in der `l_clk`-Domäne mit synchronem Reset. Spalte „Quelle“: **neu** oder **abgeleitet von …**.

Festkommaformate der Hauptsignale im Überblick:

| Signal | Format | Bezug zur C-Referenz |
|---|---|---|
| ADC am IP-Port | s12 in 16 Bit, rechtsbündig | `int16/2048.0` (`HNAP/src/platform/pluto.c:264`) |
| `rx_iq` (256 kS/s) | 2 × s16, Q2.14 | Float-Wert × 16384 |
| NCO-Phase / -Frequenz | u32 / s32, 2^32 ≙ 2π | identisch zu liquid `nco_crcf` (`[04]` §4.12) |
| FFT-Ausgang RX | 2 × s23 | unnormierte FFT des Q2.14-Signals |
| Phasen (CORDIC) | s18, ±1,0 ≙ ±π (Xilinx „Scaled Radians“) | `cargf` mit Toleranz |
| Entzerrer `R` | 2 × s18 Q1.17 + Exponent u4 je Kontext | `1/G` mit Toleranz |
| entzerrte Zelle | 2 × s16, Q4.12 | `rxdata_f` × 4096 |
| Softbit | u8 (0 = sicher 0, 255 = sicher 1, 127 = Auslöschung) | identisch (`[01]` Fakten) |
| Zelle im TX-Raster | `{valid, mod[1:0], idx[7:0]}` | Symbolindex wie `s4_modsym` |
| IFFT-Eingang TX | 2 × s16 = Pegel × α × g_data × 8196 × 16 | `s6_ifft_in` × 131 136 |
| `tx_iq` (256 kS/s) | 2 × s16 (I16), `[15:4]` wirksam | `(int16_t)(8196.0·x)` (`pluto.c:219-220`) |

### 4.1 Plattform und Naht

| Modul | Zweck | Ports / Handshake / Bitbreiten | Quelle | Aufwand |
|---|---|---|---|---|
| `hnap_board_top` | Stifte, `ad_iobuf` für `gpio[46:32]`, SPI0 direkt (ohne `xpu`), `up_enable`/`up_txnrx` | wie `system_top.v`; PTT-Ausgang auf `gpio_ctl[0]` (Stift **OFFEN**, `[07]` O6) | abgeleitet von `OWHW/boards/libresdr/src/system_top.v` (Muster, neu geschrieben) | 1 T |
| Blockdesign `system` | `sys_ps7`, `sys_rstgen`, `axi_ic_ctrl` (1→5), `axi_ad9361_0`, `axi_bram_ctrl_tb`, `axi_fifo_rx`, `axi_fifo_iq`, `hnap_top` (Modulreferenz) | Adressen §7.1 | abgeleitet von `TV2/scripts/create_bd.tcl` + PS7-Werte aus `OWHW/…/system.bd` | 3 T |
| `hnap_top` | Hülle: Domänentrennung, Instanzen | Ports: `s_axi_*` (AXI4-Lite, 32/12 Bit), `bram_*` (Port B des TB-Speichers), `m_axis_rx_*`, `m_axis_iq_*`, `s_axis_iq_*`, `l_clk`, `adc_data_i0/q0[15:0]`, `adc_valid_i0`, `dac_data_i0/q0[15:0]`, `dac_valid_i0`, `adc_dovf`, `dac_dunf`, `irq`, `ptt`, `txnrx` | Portkopf-Muster `TZP/rtl/tetra_zynq_top.v:76-180` (`[08]` §9 Nr. 6) | 2 T |
| `hnap_regs` (FCLK0) | AXI-Lite-Registerbank, IRQ-Status W1C, Shadow-Register, CDC-Übergabe | AXI4-Lite; Ausgänge über `xpm_cdc_handshake`/`xpm_cdc_array_single` nach `l_clk` | abgeleitet von `TZP/rtl/infra/tetra_axi_lite_regs.v` (Automat 1:1, Registersatz neu; Korrekturen laut `[08]` §9 Nr. 2) | 3 T |
| `hnap_clk_reset` | Reset-Synchronisierer je Domäne; `l_clk`-Aktivitätsdetektor (FCLK0 zählt `l_clk`-Flanken) | `rst_sys_n`, `rst_lclk`, `lclk_alive`, `lclk_freq[23:0]` | abgeleitet von `TZP/rtl/infra/tetra_clk_reset.v` (`[08]` §9 Nr. 1) | 1 T |
| `hnap_ad9361_if` | RX: `adc_data_i0/q0` bei `adc_valid_i0` übernehmen (s12 in 16 Bit rechtsbündig, `[07]` §4.2). TX: Ausgaberegister genau einmal je `dac_valid_i0` weiterschalten, sonst halten; Wert MSB-bündig, `[15:4]` wirksam (`[07]` §4.3) | ein: `adc_*`; aus: `rx_hi_iq[31:0]`+stb (2,048 MS/s); ein: `tx_hi_iq[31:0]`; aus: `tx_hi_rd` stb, `dac_*`, Unterlauf-Flag | abgeleitet von `TZP/rtl/tetra_ad9361_axis_adapter.v` (RX-Teil 1:1, TX neu; `[08]` §9 Nr. 9) | 1 T |
| `hnap_rate_rx` | ÷8, 129 Abgriffe `coefile_int.coe`, 2 Pfade (I, Q) | AXI-Stream der IP; ein s16 (12 Bit signifikant), aus `rx_iq` 2 × s16 **Q2.14** (1,0 der C-Referenz ≙ 16384, d. h. ADC-Wert × 8) + stb 256 kHz. Ausgangsskalierung = Vollbreitenergebnis >> 14 mit `Symmetric_Rounding_to_Zero` (Gleichverstärkung 131 074 ≈ 2^17, `[07]` §5.2); Abgleich mit der Pluto-Skalierung **OFFEN** (`[07]` O8) | Xilinx `fir_compiler` 7.2, Parameter abgeleitet von `ADI/projects/common/xilinx/adi_fir_filter_bd.tcl:37-60` | 1,5 T |
| `hnap_rate_tx` | ×8, dieselben Koeffizienten | ein `tx_iq` 2 × s16 (I16 wie `pluto.c:219-220`) + `tx_rd` stb 256 kHz; aus s16 je `dac_valid_i0` | wie oben, `:145-168` | 1,5 T |
| `hnap_iq_tap` | Prüfzugang: RX-Abgriff nach `hnap_rate_rx`, TX-Abgriff vor `hnap_rate_tx`, Einspeisung statt ADC, digitaler TX→RX-Rückschluss | AXI-Stream 32 Bit `{I,Q}`, über `xpm_fifo_async` nach FCLK0; Start/Stopp auf Rahmen-Sample-Nummer | neu (Muster FIFO-Abschnitt `TZP/rtl/rx/tetra_rx_frontend.v:177-276`) | 2 T |
| `hnap_rx_packer` | Deskriptor + Bytes → AXI-Stream, `tlast` | ein: Byte-Strom `valid/ready`, Deskriptorfelder; aus: `m_axis` 32 Bit; Überlaufzähler | abgeleitet von `TZP/rtl/infra/tetra_axi_dma_bridge.v` (Muster, BRAM-FIFO statt 448-Bit-Register; `[08]` §9 Nr. 4) | 2 T |

### 4.2 Zeitsteuerung

| Modul | Zweck | Ports / Formate | Quelle | Aufwand |
|---|---|---|---|---|
| `hnap_frame_timer` | Zwei Zählerketten (TX, RX): Sample 0…67, Symbol 0…63, Subframe 0…7 (`HNAP/src/phy/phy_config.h:36-50`). BS: RX-Kette = TX-Kette verzögert um `UL_RX_DELAY` Samples (Vorgabe 34·68 = 2312 + Pipeline-Abgleich; ersetzt `DL_UL_SHIFT_COMP_BS`). UE: RX-Kette wird vom Sync gesetzt (`rx_symbol = 62`, `rx_subframe = 0`, `HNAP/src/phy/phy_ue.c:153-154`), TX-Kette = RX-Kette + `UL_TX_ADV` − `TIMING_ADVANCE` (Samples). Erzeugt `IRQ_SCHED`, Latch-Zeitpunkt, Paritätsauswahl | ein: `rx_stb`, `tx_stb` (256 kHz), Sync-Set; aus: `tx_smp[6:0]`, `tx_sym[5:0]`, `tx_sf[2:0]`, `rx_*` analog, `frame_cnt[15:0]`, Strobes `tx_sym_start`, `rx_sym_start` | Kaskaden-Muster `TZP/rtl/rx/tetra_frame_counter.v` (`[08]` §9 Nr. 12), sonst neu | 4 T |
| `hnap_slot_table` | Symboltyp je Richtung und Rolle: DL-Tabelle (DLCTRL 0–1, Pilot-Vorsymbol 3+15k, Daten 4+15k…17+15k, S0a/S0b/S1/Sync-Info 59–62 in Subframe 0) und UL-Tabelle (Slots 0–13, 15–28, 34–47, 49–62, ULCTRL 30/32, RA 49–54) aus `[01]` §5.2/5.3; Pilot-Symbolmasken DL `0,1,3+15k+2j`, UL nach `gen_pilot_symbols` (`HNAP/src/phy/phy_common.c:193-232`) als zwei 64-Bit-Konstanten; Zellenreihenfolge Bin 0…63 | aus: `sym_type[3:0]`, `has_pilots`, `slot_nr[1:0]`, `sym_in_slot[3:0]`; rein kombinatorisch/ROM | neu | 3 T |
| `hnap_ptt` | PTT/`txnrx` aus der UL-Symbolbelegung mit Vor-/Nachlauf in Samples; ersetzt den GPIO-Thread (`[05]` §4.5). Die PTT-Lücke vor ULCTRL (`[03]` §12) wird **nicht** nachgebildet (Schalter `PTT_COMPAT` für Vergleichsläufe) | aus: `ptt`, `txnrx` | neu | 1 T |

### 4.3 Sendekette

| Modul | Zweck | Ports / Formate | Quelle | Aufwand |
|---|---|---|---|---|
| TB-Speicher | 8 KiB True-Dual-Port-BRAM: Port A `axi_bram_ctrl` (FCLK0), Port B PHY (`l_clk`) | Layout §7.3 | Xilinx `axi_bram_ctrl` + `blk_mem_gen`/XPM | 0,5 T |
| `hnap_tx_ctrl` | Beim Latch-Zeitpunkt Deskriptoren der Parität übernehmen; Codieraufträge in fester Reihenfolge abarbeiten: DLCTRL (BS; 5 Bytes aus 10 Nibbles, Byte = `slot[i+1]<<4 \| slot[i]`, `[05]` §2.2), Sync-Info (BS, Subframe 0; `rxgain`, `txgain`), Association Request (UE; `rachuserid`, `rach_try_cnt`), ULCTRL (UE), Datenslots 0…3 | Auftrag: `{kanalart[2:0], mcs[2:0], ziel-symbol, nbytes[8:0]}`; `valid/ready` | neu | 4 T |
| `hnap_crc` | liquid-CRC8/CRC16 **mit der 32-Bit-Register-Eigenheit**: w-Bit-Register, in den ersten 32−w Bitschritten nach dem Rechtsschieben MSB setzen (`[03]` Fakten; `LIQ/src/fec/src/crc.c:251-293`). Prüfwerte CRC8("123456789") = 0x23, CRC16 = 0xB4D3 (`[01]`) | Byte-seriell `valid`; aus `crc[15:0]`, `match` | neu | 1 T |
| `hnap_scramble` | XOR mit `B4 6A 8B C5` nach Byteindex mod 4 (nur DLCTRL, Sync-Info; `LIQ/src/random/src/scramble.c:33-53`); RX-Variante: Softbit → 255 − x an Maskenstellen (`:65-99`, `[06]` §4.10) | Byte bzw. Softbit durchgereicht | neu | 0,5 T |
| `hnap_convenc` | K = 7, `sr = (sr<<1)\|bit`, Ausgabe `parity(sr&0x6d)` dann `parity(sr&0x4f)`, MSB-first, 6 Tailbits, Nullen bis Bytegrenze; r = 3/4 Matrix `[1 1 0; 1 0 1]`, Zähler läuft über den Tail (`LIQ/src/fec/src/fec_conv.c:96-129`, `fec_conv_punctured.c:112-154`; `[04]` §6.1/6.2) | ein Byte `valid/ready`; aus Bit-Strom in Bit-RAM (max. 4032 Bit) | neu (30 Zeilen Kern; `TX/src/convenc.v` wird wegen AGPL **nicht** kopiert) | 1 T |
| `hnap_interleaver` | Feste Bit-Permutation je MCS: `out_bit[p] = in_bit[perm[p]]` (TX), Umkehrung auf Softbits (RX) (`[01]` Fakten). ROM 7 Tabellen, zusammen 16 128 Einträge × 12 Bit, aus `REF/vectors/tables/intlv_perm_mcs0..6.txt`; ein Dual-Port-ROM, Port A TX, Port B RX | Adresse `{mcs, p[11:0]}` → `perm[11:0]` | neu; Tabellen aus der Referenz (W16) | 2 T |
| `hnap_mapper` | Bits MSB-first in `bps`-Gruppen (`[01]` §8.5); schreibt Symbolindex je Zelle in Zellenreihenfolge (Symbol für Symbol, Bin 0…63; Bedingung „(Symbol ohne Piloten und Träger ≠ NULL) oder Träger = DATA“, `HNAP/src/phy/phy_common.c:151-166`); bricht nach `ceil(8·enc_len/bps)` Symbolen ab | aus: Schreibport `hnap_tx_grid` | neu | 2 T |
| `hnap_tx_grid` | Zellen-RAM `[Parität][Symbol 0…63][Bin 0…63]` = 8192 × 11 Bit `{valid, mod[1:0], idx[7:0]}`; entspricht `txdata_f[2]` (`[05]` §2.2). BS: Zeile nach dem Senden löschen (`HNAP/src/phy/phy_bs.c:547`); UE: Schalter `UE_NO_CLEAR` bildet das Nicht-Löschen der Referenz nach (`[03]` §10.1), Vorgabe: löschen | 2 Ports | neu | 1 T |
| `hnap_ofdm_tx` | Je Symbol: Zeile lesen; Pegel-ROM (je Modulation `round(Pegel·α·g_data·8196·16)`, s16; QPSK ±14661, Pilot ±20734 – aus g_data = 1/√40 und Faktor 8196, `[01]` §10); Pilot-LFSR m = 8, g = 0x8E, Start 0x80, je Pilot-Symbol 8 Bit in Bin-Reihenfolge 46, 51, 56, 61, 2, 7, 12, 17 (`[01]` §4.3); Reset-Regel nach Rolle: BS nur bei S0a in Subframe 0, UE vor jedem Pilot-Symbol (`HNAP/src/phy/phy_bs.c:530-532`, `HNAP/src/phy/phy_ue.c:541`); `xfft` invers, unskaliert, natürliche Reihenfolge; CP = letzte 4 Samples; Ausgabe `I16 = trunc0(y/16)` mit Sättigung und Überlauf-Flag. S0a/S0b/S1: ROM mit fertigen I16-Werten (`s0[(i+56)%64]`, `s0[(i+60)%64]`, CP+s1; `[04]` §3.2) | ein: `tx_sym_start`, Symboltyp; aus: `tx_iq` 2 × s16 mit `tx_rd`-Strobe (FIFO 2 Symbole) | neu; `xfft` (W8); ROM-Prinzip abgeleitet von `TX/src/l_ltf_rom` (nur Idee) | 5 T |

Skalierung Sender: Zielwert ist `(int16_t)(8196.0·x)` mit Abschneiden zur Null (`HNAP/src/platform/pluto.c:219-220`). Die IFFT-Eingangswerte tragen den Faktor 8196·16, der IFFT-Ausgang (s23) wird durch 16 geteilt (Abschneiden zur Null). Abweichung zur Referenz: Sättigung statt Überlauf oberhalb |x| ≈ 3,998 (`[07]` §9.3 Regel 4) – gewollt, in den Vektoren nicht erreicht (Spitze 25 100, `[09]` Fakten).

### 4.4 Empfangskette – Synchronisation und Entzerrung (Toleranzvergleich)

| Modul | Zweck | Ports / Formate | Quelle | Aufwand |
|---|---|---|---|---|
| `hnap_rx_buf` | Ringpuffer 256 × 32 Bit für rohe `rx_iq`; Lesezeiger vom Sync gesetzt | Schreiben mit `rx_stb`; Lesen als Burst von 64 Samples | `dpram.v` 1:1 aus `RX/verilog/` (W11); Struktur abgeleitet von `RX/verilog/sync_long.v:251-262` | 1 T |
| `hnap_derot` | NCO nach liquid: 32-Bit-Phase/-Frequenz, Sinustabelle 1024 Einträge, Index `((theta + 2^21) >> 22) & 0x3ff`, cos = Index + 256, `mix_down = x·conj(cos + j·sin)` (`LIQ/src/nco/…`, `[04]` §4.12). Mischung **beim Auslesen** aus dem Ringpuffer (Struktur von openofdm: Ringpuffer → Derotation → FFT, `[06]` §4.3): die Phase je Sample wird aus `theta_ref + (n − n_ref)·d_theta` gebildet, so wirken Frequenzänderungen exakt ab dem Sample, ab dem sie in der Referenz wirken | Tabelle s16 Q1.15; Ausgang 2 × s16 Q2.14; 4 Multiplikationen | neu (liquid-Formel); Struktur abgeleitet von openofdm | 3 T |
| `hnap_fft_rx` | 64-Punkt-FFT vorwärts, unskaliert, 16 Bit ein, 23 Bit aus, natürliche Reihenfolge; `valid` durchgereicht (keine gezählten Latenzen, Lehre aus `[06]` §8 Punkt 5) | AXI-Stream der IP | Xilinx `xfft` 9.1, Konfiguration wie `RX/ip_repo/xfft/xfft_v9.xci`; Anbindung abgeleitet von `RX/verilog/sync_long.v:310-330` | 2 T |
| `hnap_sync` | liquid-Zustandsautomat `ofdmframesync_find_data_start` (`LIQ/src/multichannel/src/ofdmframesync.c:411-461`): SEEKPLCP alle 64 Samples (E = Summe der Betragsquadrate von `rc[4..67]`, P über gerade Bins, Detektion `\|P\| > 22,4·E` – als `\|P\|² > 501,76·E²` ohne Division, `[04]` §4.13), S0a, S0b (Timing `tau_prime`, CFO aus 32 gewichteten Produkten / 32), S1 (`\|Q\| > 19,2·E0` und `\|arg\| < 0,1π`, max. 16 Versuche im 32-Sample-Raster) (`[04]` Fakten). Es wird die Variante „sampleweise Einspeisung“ der Referenz nachgebildet (`[03]` Fakten „Randeffekt“). Stiller Eingang (E = 0): keine Detektion, RSSI-Register auf Minimalwert (`[03]` Risiko) | ein: FFT-Bins, Fenster-Samples; aus: `sync_done`, `rx_offset`, `cfo_coarse[31:0]` (NCO-Einheiten), `rssi_e[31:0]`, Zustandsbits; nutzt `cordic`(Translate) | neu (liquid), S0/S1-Vorzeichen-ROM aus `REF/vectors/tables/S0_freq.txt`, `S1_freq.txt` | 12 T |
| `hnap_chanest` | G aus S1 (`G = FFT(x)·conj(S1)`, Normierung `[03]` Fakten), Betrag/Phase je Träger per `cordic`(Translate), Phase entrollen, Glättung als konstanter Projektor (40 × 40, Rang 5 → als 5 × 40- und 40 × 5-Konstanten-ROM, `[04]` Fakten zu 4.7), Rückwandlung per `cordic`(Rotate), `R = 1/G` per `div_gen` | Ergebnis: 40 × `R` (2 × s18 Q1.17 Mantisse + gemeinsamer Exponent u4) in `hnap_ctx_ram`; Phasen s18 (Xilinx „Scaled Radians“, ±1,0 ≙ ±π) | neu; IP W9/W9b | 8 T |
| `hnap_eq_pilot` | Je Symbol: `X·R`; in Pilot-Symbolen Phase `arg(X·pilot)` und Betrag der 8 Piloten bei x = −18, −13, −8, −3, 2, 7, 12, 17, geschlossener Geradenfit `p0 = Σ y·(1052 + 4x)/8400`, `p1 = Σ y·(8x + 4)/8400` (`[03]` Fakten), Steigungsfilter 0,3/0,7, Korrektur `e^{−jθ}/g` auf allen Nicht-NULL-Trägern, NCO-Nachstellung `0,1·dphi/(Δsym·64)` nur nach dem ersten Pilot-Symbol; pilotlose Symbole mit gespeicherten Werten (`[04]` Fakten). Pilot-Reset-Regel nach Rolle wie im Sender; `reset_soft` zu Slot-/ULCTRL-Beginn (`[05]` Fakten) | ein: FFT-Bins s23; aus: entzerrte Zellen 2 × s16 **Q4.12** (1,0 ≙ 4096) in `hnap_cell_buf`; nutzt beide `cordic` und `div_gen` | neu; Divisionsstruktur abgeleitet von `RX/verilog/equalizer.v:341-408` (Idee) | 10 T |
| `hnap_ctx_ram` | 16 Kontexte × 64 Worte × 36 Bit: `R[40]`, `theta`, `d_theta`, `phi_prime`, `p1_prime`, `g_prime`, `g1_prime`, `first_pilots_received`, letzter Pilot-Symbolindex, `valid`. Kontext 0 = Suchkontext (RA der BS bzw. einziger Kontext des UE); Befehl `CTX_BIND(userid)` kopiert Kontext 0 nach `userid` (ersetzt die Übergabe des `ofdmframesync`-Objekts in `mac_bs_add_new_ue`, `HNAP/src/mac/mac_bs.h:102`) | Auswahl je Symbol über die UL-Zuweisung der Parität (`ul_symbol_alloc`, `[02]` Fakten) | neu | 3 T |
| `hnap_rssi` | `E/64` des Detektionsfensters als Rohwert; `−10·log10` rechnet die PS (`[03]` §9.1) | `rssi_e[31:0]` | neu | 0,5 T |

### 4.5 Empfangskette – Decodierung (bitgenau)

| Modul | Zweck | Ports / Formate | Quelle | Aufwand |
|---|---|---|---|---|
| `hnap_cell_buf` | entzerrte Zellen eines Slots (bis 512 × 32 Bit) plus DLCTRL/Steuersymbol | BRAM, Schreiben im Symbolpfad, Lesen im Blockpfad | neu | 0,5 T |
| `hnap_demap` | QPSK: `soft = clip(int(127 − 185,6·Komponente))`, erstes Softbit aus Q (`LIQ/src/modem/src/modem_qpsk.c:77-108`). QAM: harte Entscheidung + 4 Nachbarn aus ROM, `dmin`-Start 8,0, `gamma = 1,2·M`, `soft = clip(int((dmin0 − dmin1)·gamma·16 + 127))` (`LIQ/src/modem/src/modem_common.c:440-515`). Nachbar-ROMs **aus der Referenz** (`const_qam256.txt` mit der Überlauf-Eigenheit, `[01]` Fakten). **Alle** Zellen werden demoduliert (die Referenz lässt die letzte aus, `HNAP/src/phy/phy_common.c:184`); für Vergleichsläufe erzwingt `LAST_CELL_ERASE` an diesen Positionen 127, wie die Vektoren (`[09]` Risiken) | ein: Zelle 2 × s16 Q4.12, `mod[1:0]`; aus: u8-Softbits `valid/ready`; sequenziell, 5 Abstandsquadrate | neu (liquid); ROM aus W16 | 6 T |
| `hnap_interleaver` (RX-Port) | Soft-Deinterleaver in Soft-RAM 4096 × 8 | siehe 4.3 | – | – |
| `hnap_depunct` | r = 3/4: an punktierten Stellen 127 einfügen (`LIQ/src/fec/src/fec_conv_punctured.c:232-267`) | Softbit-Paare `valid/ready` | neu | 1 T |
| `hnap_viterbi` | Block-Decoder K = 7, bitgenau zur SSE2/NEON-Variante von libfec: 64 Pfadmetriken u8 modulo 256, Start 63 (Zustand 0 = 0), Zweigmetrik `(((bt0^s0) + (bt1^s1) + 1) >> 1) >> 4` (0…15) und `15 − metric`, Entscheidung über vorzeichenbehafteten 8-Bit-Vergleich, vollständiges Chainback ab Zustand 0 (`HNAP/libfec/viterbi27_sse2.c:142-154`, `LIQ/src/fec/src/fec_conv.c:194-196`; skalares Modell in `fpga/scratch/04_verify/v3_liquid.c`, `[04]` Fakten). 64 ACS parallel, 1 Trellis-Schritt je Takt; Entscheidungs-RAM 2304 × 64 Bit (max. 2262 Schritte, `[06]` §2) | ein: Softbit-Paare; aus: Bytes MSB-first `valid/ready` | neu (nur Zustandsfolge als Idee aus `TZP/rtl/lmac/tetra_viterbi_decoder.v`, `[08]` §9 Nr. 28) | 8 T |
| `hnap_descramble` + `hnap_crc` (Prüfen) | Descrambling nur DLCTRL/Sync-Info; CRC8/CRC16-Status | Byte-Strom | siehe 4.3 | – |
| `hnap_dlctrl_dec` (nur UE) | 5 Bytes → 10 Nibbles; Vergleich mit `userid` und `USER_BROADCAST` (`HNAP/src/phy/phy_ue.c:212-239`); setzt RX-Freigabe/MCS je DL-Slot (Broadcast immer MCS 0, `HNAP/src/phy/phy_ue.c:264`) und UL-Sendeerlaubnis; bei CRC-Fehler alle Zuweisungen 0 (`:203-210`) | aus: `dl_assign[3:0]`, `ul_assign[3:0]`, `ulctrl_assign[1:0]`, `IRQ_DLCTRL` | neu | 2 T |
| `hnap_rx_ctrl` | Blockpfad-Ablauf je Kanal: Zellen → Demap → Deinterleave → Depunktieren → Viterbi → Bytes; BS liest die UL-MCS des Nutzers zum Decodierzeitpunkt aus der Nutzertabelle (`HNAP/src/phy/phy_bs.c:323`); RACH: `timing_diff = offset + 68·(rx_symbol − 53)` (`HNAP/src/phy/phy_bs.c:581`) | Auftragsliste wie `hnap_tx_ctrl` | neu | 4 T |

---

## 5. Takt-, Reset- und CDC-Konzept

### 5.1 Takte

| Domäne | Quelle | Frequenz | Inhalt |
|---|---|---|---|
| `l_clk` | AD9361 `DATA_CLK` über `IBUFGDS + BUFG` in `axi_ad9361` (kein MMCM; `[07]` §3.1) | 8,192 MHz bei 2,048 MS/s, 2R2T, LVDS (`[07]` §5.4) | `axi_ad9361/clk`, Ratenwandler, **gesamte PHY** |
| `clk_sys` = FCLK0 | PS | 100 MHz | AXI-Lite, `axi_bram_ctrl`, `axi_fifo_mm_s`, `hnap_regs` |
| FCLK1 | PS | 200 MHz | nur `axi_ad9361/delay_clk` (IDELAYCTRL-Referenz) |

Entscheidung **PHY vollständig in `l_clk`**: (a) die Zeitbasis sind ohnehin gezählte Strobes in `l_clk`, FCLK0 hat 390,625 Takte je Abtastwert und ist asynchron (`[07]` §5.4, §9.3); (b) im Datenpfad entsteht kein einziger Taktübergang, nur an der Byte-/Registernaht; (c) 32 Takte je Abtastwert sind mehr, als openofdm hat (5); (d) bei 122 ns Periode ist Timing-Closure unkritisch, Ressourcen können stark sequenziell geteilt werden. `axi_ad9361/clk` hängt an `l_clk` – **nicht** an FCLK0 wie im `TZP`-Blockdesign (`[08]` Fakten „KRITISCH“).

Rückfallebenen, falls sich am Board etwas anderes zeigt (`[07]` O1): R = 16 (4,096 MS/s, `l_clk` 16,384 MHz, 64 Takte je Abtastwert; AD9361-Taktkette dafür **OFFEN**, `[07]` §5.4) oder PHY hinter `xpm_fifo_async` in FCLK0 mit Strobe-Zeitbasis aus `l_clk`.

### 5.2 Rechenzeitbudget in `l_clk`-Takten (R = 8)

| Aufgabe | Takte (Größenordnung) | Grenze |
|---|---|---|
| FFT je Symbol: 64 Samples aus dem Ringpuffer mit 1 Sample/Takt + IP-Latenz | 64 + Latenz der `xfft`-Instanz (Wert aus IP/C-Modell-Doku, **OFFEN**; Pipelined Streaming) | 2 176 je Symbol; im Sync 1 024 (S1-Versuche im 32-Sample-Raster) |
| Pilot-Fit: 8 × `cordic`(Translate) wortseriell + 4 Skalarprodukte | ≈ 8·20 + 40 | muss vor dem Auslesen des nächsten Symbols fertig sein (NCO-Nachstellung wirkt dank Derotation beim Auslesen ab dem richtigen Sample) |
| Korrektur 40 Träger: `cordic`(Rotate) wortseriell | ≈ 40·20 = 800 | 2 176 (eigene Pipelinestufe) |
| 40 × Division durch g (`div_gen`, 8 Takte je Division) | ≈ 320 + Latenz | 2 176 (eigene Pipelinestufe) |
| Kanalschätzung nach S1 (einmal je Frame bzw. je RA): 40 × Translate, 2 × Projektion (400 MAC), 40 × Rotate, 40 × Division | ≈ 2 600 | darf über das erste Datensymbol hinausreichen, weil FFT-Ausgänge in einem 2-Symbol-Puffer warten |
| Slot-Decodierung MCS 6 (504 Zellen, 4032 Softbits, 2014 Trellis-Schritte): Demapper ≈ 504·16, Deinterleaver 4032, Viterbi 2014 + Chainback 2014 | ≈ 16 000 | 15 Symbole = 32 640 bis zum Ende des nächsten Slots |
| Slot-Decodierung MCS 5 (2262 Schritte, `[06]` §2) | ≈ 15 000 | wie oben |
| Slot-Codierung MCS 6: Codierer 2014, Interleaver + Mapper 4032 | ≈ 6 100 | zwischen Latch (TX-Symbol 56) und Slot 0 (Symbol 4): 12 Symbole = 26 112 |
| DLCTRL decodieren (UE): 56 Zellen, 118 Trellis-Schritte | < 1 000 | vor DL-Symbol 4 (2 Symbole = 4 352); zusätzlich puffert `hnap_cell_buf` den Slot ohnehin bis zu seinem Ende |

Die Taktzahlen der Eigenmodule sind **[Schätzung]** aus der gewählten sequenziellen Struktur; verbindlich werden sie mit der Implementierung (Abnahmekriterium P3/P4).

### 5.3 Reset

- `FCLK_RESET0_N` → `proc_sys_reset` → `clk_sys`-Domäne.
- `l_clk`-Domäne: eigener 2-FF-Synchronisierer; zusätzlich Software-Reset `CTRL.PHY_RST` (über `xpm_cdc_async_rst`).
- `l_clk` steht, solange der AD9361 nicht konfiguriert ist (`[07]` Risiken). Deshalb: alle Register liegen in `clk_sys`; `hnap_clk_reset` meldet `STATUS.LCLK_ALIVE` und die gemessene `l_clk`-Frequenz; AXI-Zugriffe hängen nie von `l_clk` ab; CDC-Handshakes in Richtung `l_clk` haben einen Timeout mit Fehlerbit.

### 5.4 Taktübergänge (vollständige Liste)

| Übergang | Signale | Verfahren |
|---|---|---|
| `clk_sys` → `l_clk` | quasistatische Parameter (Rolle, Schwellen, Offsets, `userid`, Gains) | Shadow-Register + `xpm_cdc_handshake` beim Schreiben von `CTRL.APPLY` |
| `clk_sys` → `l_clk` | Befehle (`COMMIT[p]`, `CTX_BIND`, `USER_DEL`, `SYNC_RESET`) | `xpm_cdc_pulse` je Befehl, Operanden vorher per Handshake |
| `clk_sys` ↔ `l_clk` | Transportblöcke | True-Dual-Port-BRAM (Port A `clk_sys`, Port B `l_clk`); Konsistenz über `COMMIT`: die PS schreibt nur die Parität, die die PL gerade nicht liest |
| `l_clk` → `clk_sys` | RX-Pakete, IQ-Abgriff | `xpm_fifo_async` (AXI-Stream), danach `axi_fifo_mm_s` |
| `clk_sys` → `l_clk` | IQ-Einspeisung | `xpm_fifo_async` |
| `l_clk` → `clk_sys` | Statuswerte (Zähler TX/RX, Sync-Zustand, RSSI, CFO, DLCTRL-Ergebnis, Fehlerzähler) | Momentaufnahme per `xpm_cdc_handshake`, ausgelöst je Symbolbeginn |
| `l_clk` → `clk_sys` | Interrupt-Ereignisse | `xpm_cdc_pulse` → `IRQ_STATUS` (W1C, Hardware-Set hat Vorrang, wie `TZP/rtl/infra/tetra_axi_lite_regs.v:285-324`, `[08]` Fakten) |

XDC: `create_clock` auf `rx_clk_in_p` mit der Periode der höchsten vorgesehenen Rate (Vorschlag 30 ns = 32,768 MHz, deckt R ≤ 32); **keine** pauschale `set_clock_groups`-Ausnahme, sondern Ausnahmen je XPM-Makro (die XPM-Makros bringen ihre Constraints mit) – Lehre aus `[08]` (pauschale Ausnahme verdeckt vergessene Synchronisierer). `report_cdc` ist Abnahmekriterium.

---

## 6. Ressourcenschätzung gegen XC7Z020 (CLG400, `[07]` §1.1)

Verfügbar: 53 200 LUT, 106 400 FF, 220 DSP48E1, 140 RAMB36 (Vivado-Bericht `TV2/build/reports/impl_utilization.rpt:35,40,106,121`).

| Block | LUT | FF | DSP | RAMB36 | Herkunft der Zahl |
|---|---:|---:|---:|---:|---|
| `axi_ad9361` (LVDS, 2R2T, IQ-Korrektur, DC-Filter) | 2 869 | 6 107 | 20 | 0 | gemessen: `TV2/build/reports/impl_utilization_hier.rpt:30` (dieselbe Platine, Vivado 2022.2) |
| `sys_ps7` + `sys_rstgen` | 29 | 26 | 0 | 0 | gemessen: ebd. `:229,231` |
| AXI-Interconnect 1→5 | 900 | 1 100 | 0 | 0 | [Schätzung]; 1→2 gemessen 515 / 675 (ebd. `:187`) |
| `fir_compiler` ÷8, 2 Pfade | 433 | 559 | 8 | 0 | OOC-Synthese `EST/util_fir_dec8.rpt` |
| `fir_compiler` ×8, 2 Pfade | 415 | 570 | 10 | 0 | `EST/util_fir_int8.rpt` |
| `xfft` 64, Pipelined Streaming, 16 Bit, unskaliert – 2 Instanzen | 2 752 | 5 168 | 12 | 2 | `EST/util_xfft_pipe.rpt` (je 1 376 / 2 584 / 6 / 1) |
| `cordic` Translate (24 → 18 Bit, wortseriell) | 422 | 345 | 2 | 0 | `EST/util_cordic_tr.rpt` |
| `cordic` Rotate (18 Bit, wortseriell) | 526 | 457 | 4 | 0 | `EST/util_cordic_rot.rpt` |
| `div_gen` Radix-2, 32/18 Bit, 8 Takte je Division | 367 | 992 | 0 | 0 | `EST/util_div_r2.rpt` |
| `axi_fifo_mm_s` (TX+RX je 2048 tief) – 2 Instanzen | 1 696 | 1 570 | 0 | 12 | `EST/util_fifo_mm_s.rpt` (je 848 / 785 / 6); mit kleineren Tiefen weniger |
| `axi_bram_ctrl` + TB-Speicher 8 KiB | 300 | 350 | 0 | 2 | [Schätzung] |
| `hnap_regs`, `hnap_clk_reset`, CDC | 900 | 1 500 | 0 | 0 | [Schätzung]; Vergleich: TETRA-DMA-Brücke allein 493 FF / 213 LUT (`[08]` Fakten) |
| Zeitsteuerung (`frame_timer`, `slot_table`, `ptt`) | 400 | 350 | 0 | 0 | [Schätzung] |
| TX-Codierkette (`tx_ctrl`, `crc`, `scramble`, `convenc`, `mapper`) | 900 | 800 | 0 | 0,5 | [Schätzung] |
| `hnap_tx_grid` (8192 × 11 Bit) | 50 | 50 | 0 | 3 | gerechnet: 90 kBit |
| `hnap_ofdm_tx` (ohne `xfft`) | 500 | 500 | 2 | 0,5 | [Schätzung] |
| `hnap_rx_buf` + `hnap_derot` | 400 | 400 | 3 | 1 | [Schätzung] |
| `hnap_sync` | 1 500 | 1 500 | 6 | 1 | [Schätzung] |
| `hnap_chanest` | 800 | 700 | 2 | 1 | [Schätzung] |
| `hnap_eq_pilot` | 1 200 | 1 000 | 6 | 0 | [Schätzung] |
| `hnap_ctx_ram` (16 × 64 × 36 Bit) + `hnap_cell_buf` | 150 | 100 | 0 | 3 | gerechnet: 36,9 kBit + 18 kBit |
| `hnap_demap` (Nachbar-ROM 256 × 4 × 8 Bit) | 900 | 700 | 4 | 1 | [Schätzung] |
| `hnap_interleaver` (ROM 16 128 × 12 Bit, Soft-RAM 4096 × 8, Bit-RAM) | 200 | 150 | 0 | 8 | gerechnet: 193,5 kBit + 32,8 kBit + 4 kBit |
| `hnap_viterbi` (64 ACS parallel, Entscheidungs-RAM 2304 × 64 Bit) | 2 600 | 1 000 | 0 | 5 | LUT/FF [Schätzung]; RAM gerechnet: 147,5 kBit (`[06]`: ≈ 145 kBit) |
| `hnap_rx_ctrl`, `depunct`, `descramble`, `dlctrl_dec`, `rx_packer` | 550 | 550 | 0 | 1 | [Schätzung] |
| **Summe** | **≈ 21 800** | **≈ 26 500** | **79** | **≈ 41** | |
| **Anteil XC7Z020** | **41 %** | **25 %** | **36 %** | **29 %** | |

Einordnung: selbst mit Faktor 1,5 auf alle geschätzten Eigenmodule bleibt das Design unter 55 % LUT. Zum Vergleich belegt das TETRA-v2-Design auf demselben Baustein 31 233 LUT / 32 464 FF / 52 DSP / 24 Block-RAM-Kacheln (`TV2/build/reports/impl_utilization.rpt:35,40,106,121`). Sparpotenzial ohne Funktionsverlust: `axi_fifo_mm_s` kleiner konfigurieren (−8 RAMB36), `xfft` als Radix-2-Lite (491 LUT / 1 012 FF / 2 DSP je Instanz, `EST/util_xfft_r2lite.rpt`), IQ-Abgriff nur im Prüf-Bitstrom.

---

## 7. PS/PL-Naht: Adressen, Register, Speicher- und Stream-Formate

### 7.1 Adresskarte (M_AXI_GP0)

| Basis | Größe | Kern | Zugriff |
|---|---|---|---|
| `0x43C0_0000` | 4 K | `hnap_regs` (AXI4-Lite) | UIO `hnap-regs`, Interrupt `IRQ_F2P[0]` |
| `0x43C1_0000` | 64 K | `axi_fifo_mm_s` RX-Pakete (AXI4-Lite) | UIO `hnap-rxfifo` |
| `0x43C2_0000` | 64 K | `axi_fifo_mm_s` IQ-Abgriff/-Einspeisung | UIO `hnap-iqfifo` (nur Prüfbetrieb) |
| `0x4000_0000` | 8 K | `axi_bram_ctrl` TB-Speicher | UIO `hnap-tbmem` |
| `0x7902_0000` | 64 K | `axi_ad9361` (der DT erwartet sie dort, `kernel.patch:811`, `[07]` §9.2) | Kernel-Treiber `cf_axi_adc`; einzelne Register zusätzlich per `/dev/mem` (§8.4) |

`PCW_IRQ_F2P_MODE = DIRECT`, damit `IRQ_F2P[0]` auf SPI 29 liegt (`[07]` §6, §7.4). Die Interrupts der beiden `axi_fifo_mm_s` werden nicht benutzt; `hnap_regs` meldet „Paket liegt vor“.

### 7.2 Registersatz `hnap_regs` (Offset, Zugriff, Inhalt)

Alle Register 32 Bit, Little-Endian; nicht genannte Bits lesen 0.

| Offset | Name | R/W | Inhalt |
|---|---|---|---|
| 0x000 | `ID` | R | `0x484E4150` („HNAP“) |
| 0x004 | `VERSION` | R | `{major[7:0], minor[7:0], build[15:0]}` |
| 0x008 | `CTRL` | RW | [0] `PHY_EN`, [1] `ROLE` (0 = BS, 1 = UE), [2] `TX_EN`, [3] `PHY_RST`, [4] `APPLY` (Shadow übernehmen, selbstlöschend), [8] `LOOPBACK_DIG` (TX→RX bei 256 kS/s), [9] `IQ_INJECT`, [10] `UE_NO_CLEAR`, [11] `PTT_COMPAT`, [12] `LAST_CELL_ERASE`, [13] `PILOT_MODE_V2` (reserviert für den develop-Stand, `[10]` §7; Vorgabe 0 = v1.0.0) |
| 0x00C | `STATUS` | R | [0] `LCLK_ALIVE`, [1] `SYNCED` (UE), [2] `SYNCED_ONCE`, [3] `ASSOC_TX_PEND`, [7:4] Sync-Zustand, [8] `TX_SAT` (Sättigung seit letztem Lesen), [9] `DAC_UNF`, [10] `RXFIFO_OVF`, [11] `CDC_TIMEOUT` |
| 0x010 | `IRQ_STATUS` | R/W1C | [0] `SCHED`, [1] `RX_PKT`, [2] `DLCTRL` (UE), [3] `RACH` (BS), [4] `SYNC_GAIN`, [5] `SYNC_LOSS`, [6] `LATE`, [7] `ERR` |
| 0x014 | `IRQ_ENABLE` | RW | Maske wie 0x010 |
| 0x018 | `LCLK_FREQ` | R | `l_clk`-Flanken je 2^20 FCLK0-Takte (Soll bei 8,192 MHz: 85 899) |
| 0x020 | `TX_TIME` | R | `{frame[15:0], sf[2:0], sym[5:0], smp[6:0]}` (Momentaufnahme je Symbolbeginn) |
| 0x024 | `RX_TIME` | R | wie 0x020 für die RX-Kette |
| 0x028 | `SCHED_SYM` | RW | [5:0] Symbol des `IRQ_SCHED` (BS: TX-Kette; Vorgabe 32) |
| 0x02C | `LATCH_SYM` | RW | [5:0] Übernahmezeitpunkt der Folgeparität (Vorgabe BS 56, UE 60) |
| 0x030 | `UL_RX_DELAY` | RW | BS: Verzögerung RX-Kette gegen TX-Kette in Samples, u16 (Vorgabe 2312 + Abgleichwert, ersetzt `DL_UL_SHIFT_COMP_BS`; Wert **OFFEN**, Messung P5) |
| 0x034 | `UL_TX_ADV` | RW | UE: Lage der TX-Kette gegen die RX-Kette in Samples, s17 (nominell `−34·68` plus Pipeline-Abgleich; ersetzt `DL_UL_SHIFT_COMP_UE`; Wert **OFFEN**) |
| 0x038 | `TIMING_ADVANCE` | RW | UE: Samples, u13 (13 Bit in der Timing-Advance-Nachricht, `HNAP/src/mac/mac_messages.h:63,78` laut `[03]`) |
| 0x03C | `PTT_CFG` | RW | `{polarität, nachlauf[11:0], vorlauf[11:0]}` in Samples |
| 0x040 | `USERID` | RW | UE: [3:0] `userid`, [4] `associated`, [10:8] `mcs_dl` |
| 0x044 | `RACH_CFG` | RW | UE: [7:0] `rachuserid`, [15:8] `rach_try_cnt`, [16] `RACH_SEND` (einmal im nächsten Subframe 0 senden, selbstlöschend) |
| 0x048 | `SYNCINFO_TX` | RW | BS: [7:0] `rxgain`, [15:8] `txgain` (Byte 0 = rxgain, Byte 1 = txgain, `HNAP/src/phy/phy_bs.c:135-136`) |
| 0x04C | `SYNCINFO_RX` | R | UE: [7:0] `bs_rxgain`, [15:8] `bs_txgain`, [16] `crc_ok`, [31:24] Frame-Zähler-LSB |
| 0x050 | `DLCTRL_TX0` | RW | BS, Parität 0: 8 Nibbles `{ul3, ul2, ul1, ul0, dl3, dl2, dl1, dl0}` (dl0 in [3:0]); Wert je Nibble = `userid` (0 = frei, 1 = Broadcast, `[05]` Fakten). Die PL bildet daraus die DLCTRL-Bytes `slot[i] \| slot[i+1]<<4` und benutzt dieselben Werte für den eigenen UL-Empfang (heute `ulslot_assignments`, `ul_symbol_alloc`) |
| 0x054 | `DLCTRL_TX0H` | RW | [3:0] `ulctrl0`, [7:4] `ulctrl1` |
| 0x058 / 0x05C | `DLCTRL_TX1` / `…1H` | RW | Parität 1 |
| 0x060 | `SLOT_DESC0` | RW | Parität 0: je Slot s ein Byte `[8s+7:8s]` = `{valid, mcs[2:0], 4'b0}`; BS: DL-Slots, UE: UL-Slots |
| 0x064 | `SLOT_DESC1` | RW | Parität 1 |
| 0x068 | `ULCTRL_DESC` | RW | UE: [0] Parität 0 Slot 0 gültig, [1] P0 Slot 1, [2] P1 Slot 0, [3] P1 Slot 1 |
| 0x06C | `COMMIT` | W | [0] Parität 0 freigeben, [1] Parität 1; die PL übernimmt beim nächsten `LATCH_SYM`; zu spät → `IRQ.LATE`, Slot bleibt leer |
| 0x070 | `DLCTRL_RX` | R | UE: [7:0] `dl_assign`, 2 Bit je Slot (0 = nicht zugewiesen, 1 = Unicast, 2 = Broadcast – die Werte `NOT_ASSIGNED/UE_ASSIGNED/BRCST_ASSIGNED` der Software, `[05]` §2.5); [15:8] `ul_assign`, 2 Bit je Slot; [17:16] `ulctrl_assign`; [20:18] Subframe; [31] `crc_ok` |
| 0x074 | `DLCTRL_RX_RAW0` | R | die 4 ersten decodierten DLCTRL-Bytes (nach Descrambling) |
| 0x078 | `DLCTRL_RX_RAW1` | R | Byte 4 und CRC-Byte |
| 0x080 | `USER_TBL0` | RW | BS: Nutzer 0…7 je 4 Bit `{valid, ul_mcs[2:0]}` |
| 0x084 | `USER_TBL1` | RW | BS: Nutzer 8…15 |
| 0x088 | `CTX_CMD` | W | BS: [3:0] `userid`, [8] `CTX_BIND` (Suchkontext 0 → Kontext `userid`), [9] `USER_DEL` |
| 0x08C | `SYNC_CMD` | W | [0] `SYNC_RESET` (Suche neu starten), [1] `CFO_SET` (Wert aus 0x094 in den NCO des Kontexts 0) |
| 0x090 | `CFO_MEAS` | R | NCO-Frequenz des aktiven Kontexts, s32, 2^32 ≙ 2π rad/Sample |
| 0x094 | `CFO_SET` | RW | s32, gleiche Einheit (für die gefilterte CFO beim Re-Sync, falls das Filter in der PS bleibt; siehe §13 E6) |
| 0x098 | `RSSI_E` | R | u32: E/64 des letzten Detektionsfensters, Q4.28 (1,0 ≙ Leistung 1,0 der Referenzskala) |
| 0x09C | `SYNC_THR` | RW | Schwellen S0/S1 als Q8.8 (Vorgabe 22,4 und 19,2; `[04]` Fakten) |
| 0x0A0 | `RACH_INFO` | R | BS: [15:0] `timing_diff` s16 Samples, [23:16] `rachuserid`, [31:24] `rach_try_cnt` |
| 0x0B0…0x0CC | `CNT_*` | R | Zähler: CRC-Fehler Daten/Steuerung, verspätete Commits, FIFO-Überläufe, Sync-Verluste, TX-Sättigungen, DAC-Unterläufe, RX-Pakete |
| 0x0F0 | `IQ_CTRL` | RW | Prüfzugang: [1:0] Quelle (0 = RX nach Dezimator, 1 = TX vor Interpolator), [8] Start auf Rahmen-Sample 0, [31:16] Länge in Symbolen |
| 0x0FC | `SCRATCH` | RW | Test |

### 7.3 TB-Speicher (8 KiB, Byte-adressiert, Byte i eines Kanals an Adresse Basis + i)

| Offset | Inhalt |
|---|---|
| `p·0x1000 + s·0x200` (p = Parität 0/1, s = Slot 0…3) | Transportblock des Slots, `tbs/8` Bytes **inklusive** CRC16 (62/93/125/187/188/282/251 Bytes für MCS 0…6, `[01]` Fakten); 512 Bytes reserviert |
| `p·0x1000 + 0x800 + c·0x10` (c = ULCTRL-Slot 0/1) | UE: ULCTRL, 3 Bytes inklusive CRC8 |
| `p·0x1000 + 0x900…0xFFF` | reserviert |

Die BS schreibt DL-Slots, das UE UL-Slots. DLCTRL, Sync-Info und Association Request liegen nicht im Speicher, sondern entstehen aus Registern (§7.2).

### 7.4 RX-Paket-Stream (PL → PS, AXI-Stream 32 Bit über `axi_fifo_mm_s`)

Ein Paket = 4 Kopfworte + `ceil(len/4)` Nutzworte, `tlast` auf dem letzten Wort.

| Wort | Bits | Feld |
|---|---|---|
| 0 | [3:0] | Art: 1 = UL-Daten, 2 = ULCTRL, 3 = RACH (BS); 4 = DL-Unicast, 5 = DL-Broadcast, 6 = Sync-Info (UE) |
| 0 | [6:4] / [8:7] / [12:9] / [15:13] | Subframe / Slot bzw. ULCTRL-Nr. / `userid` / MCS |
| 0 | [16] / [17] | `crc_ok` / Paritätsbit des RX-Subframes (beim Slot-Ende eingefroren, `[03]` Risiko „Race“) |
| 0 | [31:20] | Länge in Bytes (inklusive CRC-Bytes) |
| 1 | [15:0] / [31:16] | Frame-Zähler / `rx_offset` bzw. `timing_diff` (s16, Samples) |
| 2 | [31:0] | NCO-Frequenz des Kontexts nach dem Slot (s32, 2^32 ≙ 2π) |
| 3 | [15:0] / [31:16] | mittlerer Pilot-Betrag `g_prime` (Q2.14) / Fehlermaß (Summe der Pfadmetrik-Differenz, reserviert) |
| 4… | je Wort 4 Bytes | Byte i in Bits `[8·(i mod 4) + 7 : 8·(i mod 4)]` von Wort `4 + i/4` (Little-Endian, d. h. `memcpy` auf dem ARM liefert die Bytes in Kanalreihenfolge) |

Die Bytes gehen unverändert einschließlich CRC an die MAC; `lchan_verify_crc` der Software bleibt als zweite Prüfung möglich.

### 7.5 IQ-Stream (Prüfzugang)

Ein Wort je 256-kHz-Abtastwert: `{I[31:16], Q[15:0]}`, RX in Q2.14 (§4.1), TX als I16 der Referenz. Das Format entspricht `r0_rxin_i12`/`s7_time_i16` der Vektoren bis auf die Skalierung (RX-Vektor I12 × 8).

---

## 8. Linux-/Userspace-Anbindung

### 8.1 Grundidee: die PHY-API bleibt, die Implementierung dahinter wird ersetzt

Die MAC ruft die PHY nur über wenige Funktionen und greift auf wenige Felder zu (`[05]` §2.2–2.5). Diese API wird in zwei neuen Dateien gegen die PL implementiert; `src/mac/*.c` bleibt unverändert.

| Heute | Neu (`src/phy_pl/phy_bs_pl.c`, `phy_ue_pl.c`) |
|---|---|
| `phy_map_dlslot(phy, chan, subframe, slot_nr, userid, mcs)` (`HNAP/src/phy/phy_bs.h:78`) | `memcpy(chan->data)` in den TB-Speicher bei `(subframe%2)·0x1000 + slot_nr·0x200`; Byte in `SLOT_DESCp` setzen |
| `phy_assign_dlctrl_dd/ud/uc` (`phy_bs.h:80-82`) | Nibbles in ein Schattenwort schreiben |
| `phy_map_dlctrl(phy, subframe)` (`phy_bs.h:79`) – letzter Aufruf des Schedulers je Subframe (`HNAP/src/mac/mac_bs.c:628-632` laut `[05]` §2.2) | `DLCTRL_TXp`/`…H` schreiben, dann `COMMIT[p]` |
| `phy->common->tx_symbol`, `tx_subframe` (Lesezugriff der MAC, `HNAP/src/mac/mac_bs.c:517-523,530`) | werden im Interrupt-Handler aus `TX_TIME` in die vorhandene Struktur gespiegelt. Achtung: der Scheduler leitet `next_sfn` aus `tx_symbol != 0` ab; die Schicht setzt die gespiegelten Werte so, dass `next_sfn = tx_subframe + 1` gilt (wie auf der Hardware, `[05]` §2.6) |
| `phy->rxgain`, `phy->txgain` (`HNAP/src/runtime/basestation.c:319-320`) | `SYNCINFO_TX` |
| `mac_bs_rx_channel(mac, chan, userid)` aus RX-/Slot-Thread | Ereignis-Thread: Paket aus dem RX-FIFO lesen, `LogicalChannel` anlegen, Aufruf |
| `mac_bs_add_new_ue(mac, rachuserid, rach_try_cnt, fs, timing_diff)` (`HNAP/src/mac/mac_bs.h:102`) | Aufruf mit einem Platzhalter-Handle statt `fs`; danach `CTX_CMD.CTX_BIND(userid)` für die von der MAC vergebene `userid`. Das Verhalten der Referenz bei Doppel-Assoziation (alter Kontext bleibt, neuer wird verworfen, `[02]` Fakten) lässt sich hier in Software wählen |
| `mac_bs_get_receiver` (`mac_bs.h:101`), `ul_mcs`-Lesezugriff (`HNAP/src/phy/phy_bs.c:323`) | entfällt bzw. `USER_TBL` bei jeder MCS-Änderung nachführen (Aufrufstellen in `mac_bs.c`: ein Hook je Stelle, einzige Änderung an der MAC – oder zyklisches Spiegeln im Scheduler-Interrupt ohne MAC-Änderung) |
| `phy_map_ulslot`, `phy_map_ulctrl`, `phy_ue_reset_symbol_allocation` (`HNAP/src/phy/phy_ue.h:101-105`) | TB-Speicher + `SLOT_DESCp` / `ULCTRL_DESC` + `COMMIT[p]` (das Commit löst der letzte Aufruf des Client-Schedulers aus) |
| `phy_ue_set_mcs_dl`, `phy->userid`, `phy->rach_try_cnt`, `phy->rachuserid` | `USERID`, `RACH_CFG` |
| `mac_ue_set_assignments(mac, dl, ul, ulctrl)` | bei `IRQ_DLCTRL` aus `DLCTRL_RX` |
| `mac_rx_cb(mac, chan, is_broadcast)` | Ereignis-Thread, Paketart 4/5 |
| `phy->mac->timing_advance` (Lesezugriff der Runtime, `HNAP/src/runtime/client.c:208`) | bei Änderung nach `TIMING_ADVANCE` schreiben |
| `struct platform_s` (`HNAP/src/platform/platform.h:53-61`): `platform_rx`, `platform_tx_prep`, `platform_tx_push`, `ptt_set_*` | entfallen (keine Samples mehr in der PS); übrig bleibt eine kleine `radio_libresdr.c` für Gain, LO, FIR, Rate über sysfs-Attribute des `ad9361-phy` (ob libiio auf dem Abbild vorhanden ist: **OFFEN**; sysfs genügt) |

### 8.2 Prozessstruktur

Die heutigen fünf Threads je Programm (`HNAP/src/runtime/basestation.c:361-413`, `HNAP/src/runtime/client.c:520-572`: RX-Slot, RX, TX, MAC-Scheduler, TAP) schrumpfen auf drei:

1. **Ereignis-Thread** (SCHED_FIFO): blockierendes `read()` auf `/dev/uioN` (`hnap-regs`), liest `IRQ_STATUS`, verteilt: `SCHED` → Scheduler wecken; `RX_PKT` → RX-FIFO leeren und MAC-Callbacks aufrufen; `DLCTRL` → `mac_ue_set_assignments` + Client-Scheduler; `RACH` → `mac_bs_add_new_ue`; `SYNC_*` → Zustandsführung, AGC-Schritt.
2. **MAC-Scheduler-Thread** – unverändert (`thread_mac_bs_scheduler`, `thread_mac_ue_scheduler`), nur die weckende Stelle ist der Ereignis-Thread.
3. **TAP-Thread** – unverändert (`mac_bs_tap_rx_th`, `mac_ue_tap_rx_th`).

PREEMPT-RT und CPU-Isolation (`[10]` §8.5) sind nicht mehr Voraussetzung: die Fristen liegen bei 6–7 ms (§2.4) statt 531 µs. Ob der Standardkernel des Abbilds das im Dauerbetrieb hält, ist zu messen (`CNT_LATE`): **OFFEN**.

### 8.3 Devicetree und Treiber

- Basis: `zynq-libresdr.dts` aus `kernel.patch`; openwifi-Knoten (`kernel.patch:682-809`) entfernen; vier `generic-uio`-Knoten nach dem Muster in `[07]` §7.4 (`hnap-regs` mit `interrupts = <0 29 4>`, `hnap-rxfifo`, `hnap-iqfifo`, `hnap-tbmem`). `UIO_PDRV_GENIRQ` ist im Kernel (`kernel.patch:1311-1312`); ob `generic-uio` ohne Bootargument bindet: **OFFEN** (`[07]` O4). Rückfall: `/dev/mem` mit Abfrage statt Interrupt (Stufe A in `[07]` §9.4).
- Kein eigener Kerneltreiber, kein AXI-DMA.
- `ad9361`/`cf_axi_adc` bleiben unverändert und werden nach jedem Bitstrom-Laden neu gebunden (`load_fpga_img.sh:58-83`, `[07]` §7.3).

### 8.4 Hochlauf-Reihenfolge (Skript `hnap_up.sh`, abgeleitet von `load_fpga_img.sh`)

1. `hnap_libresdr.bit.bin` nach `/lib/firmware`, über `fpga0/firmware` laden (`[07]` §7.3). Das doppelte Laden aus `TV2` nur einbauen, wenn das Board ohne hängt (Ursache **OFFEN**, `[07]` O11).
2. `ad9361` und `cf_axi_adc` neu binden.
3. FIR `AD9361_256kSPS.ftr` laden und einschalten, **danach** Rate 2 048 000 setzen (Reihenfolge-Falle, `[07]` §5.5), Bandbreiten, LO DL/UL, Gain-Modus manuell.
4. IP-Register prüfen bzw. setzen (`[07]` §4.2, §4.3, §9.4): je ADC-Kanal `0x251` bzw. mindestens `0x51` (Vorzeichenerweiterung!), `r1_mode = 0`, DAC-Rate 3 in `0x7902404C`, `dac_data_sel = 2` in `0x79024418` und `0x79024458`, DAC-Sync über `0x79024044` Bit 0.
5. `STATUS.LCLK_ALIVE` und `LCLK_FREQ` prüfen (Soll 8,192 MHz), dann `CTRL.PHY_EN`.
6. HNAP-Programm (`basestation` bzw. `client`) starten; TAP-Einrichtung wie `HNAP/startup_scripts/S42network_tap.sh:7-9` (`[07]` §9.4).

---

## 9. Verifikationsstrategie

### 9.1 Vergleichsebenen

| Ebene | Abgriff (Vektordatei, `[09]` §8) | Kriterium | Betroffene Module |
|---|---|---|---|
| V1 Bytes/Bits TX | `s0_prescramble_bytes`, `s1_fecin_*`, `s2_fecout_*`, `s3_intlv_*`, `s4_modsym` | **bitgenau** | `hnap_crc`, `hnap_scramble`, `hnap_convenc`, `hnap_interleaver`, `hnap_mapper` |
| V2 Frequenzbereich TX | `s5_map_freq`, `s6_ifft_in` | **exakt** nach Abbildung auf die Pegel-ROM-Werte (Symbolindex, Pilot-Vorzeichen, Belegung je Bin) | `hnap_tx_grid`, `hnap_ofdm_tx` (bis IFFT-Eingang) |
| V3 Zeitbereich TX | `s7_time_i16` | bitgenau gegen das Festkomma-Golden-Model (C-Modell der `xfft`); gegen die Float-Referenz `\|ΔI16\| ≤ 2` (die Referenz selbst ist zwischen zwei liquid-Builds nur auf ±1 LSB stabil, `[09]` Fakten); Präambelsymbole exakt (ROM aus dem Vektor) | `hnap_ofdm_tx`, `hnap_frame_timer` |
| V4 Decoder | `r3_fecin_soft`/`b3_bs_fecin_soft` → `r4_dec_bytes`/`b4_bs_dec_bytes` | **bitgenau** (Softbits aus dem Vektor einspeisen) | `hnap_depunct`, `hnap_viterbi`, `hnap_descramble`, `hnap_crc` |
| V5 Demapper | `r1_rxfreq`/`b1_bs_rxfreq` → `r2_llr`/`b2_bs_llr` | ±1 LSB je Softbit (`[01]` Risiken); Positionen der letzten Zelle maskiert bzw. 127 (`[09]` Risiken) | `hnap_demap`, `hnap_interleaver` (RX) |
| V6 Empfänger gesamt | `r0_rxin_i12`/`b0_bs_rxin_i12` → decodierte Bytes | Bytes identisch, CRC in allen Kanälen richtig; Zwischenwerte nur mit Toleranz (EVM der entzerrten Zellen gegen `r1_rxfreq`: Grenzwert in P4 festlegen; die Referenz driftet zwischen Builds selbst um bis 1,5e-2, `[09]` Fakten) | Sync, Kanalschätzung, Entzerrung |
| V7 Ratenwandler | – (nicht Teil der C-Referenz) | bitgenau gegen das C-Modell des `fir_compiler` | `hnap_rate_rx/tx` |

### 9.2 Simulatoren und Golden-Modelle – der Preis der IP-Wiederverwendung

- **Eigenmodule ohne IP** (CRC, Scrambler, Codierer, Interleaver, Mapper, Zeitsteuerung, Demapper, Viterbi, Registerbank): iverilog + Verilator-Lint + `xvlog`-Parse als drei Stufen (`[08]` §9 Nr. 21). Der `xvlog`-Schritt ist Pflicht, weil iverilog „used before declaration“ durchlässt (`[08]` Fakten).
- **Module mit Xilinx-IP** (`hnap_fft_rx`, `hnap_ofdm_tx`, `hnap_rate_*`, `hnap_sync`, `hnap_chanest`, `hnap_eq_pilot` über `cordic`/`div_gen`): **nur `xsim`**. Geprüft: die von Vivado erzeugte `xfft_pipe_sim_netlist.v` ist IEEE-1735-verschlüsselt (`EST/ipest/ipest.gen/sources_1/ip/xfft_pipe/xfft_pipe_sim_netlist.v:148-151`), iverilog bricht mit Syntaxfehler ab (eigener Versuch). Das ist der wesentliche Nachteil dieses Entwurfs gegenüber einer reinen Verilog-Lösung (`[06]` §8 empfiehlt deshalb Eigenbau).
- **Ausgleich:** jede IP steckt in einer dünnen Hülle (`hnap_fft64`, `hnap_cordic_tr`, `hnap_cordic_rot`, `hnap_div`, `hnap_fir8`). Zu jeder Hülle gibt es (a) die IP-Fassung für Synthese und `xsim`, (b) ein nicht synthetisierbares Verhaltensmodell für iverilog, das seine Ergebnisse aus einer Datei liest, die das **bitgenaue C-Modell** der IP erzeugt hat (`VIV/<kern>/cmodel/*_bitacc_cmodel_lin64.zip`). Ein `xsim`-Lauf je Hülle belegt, dass IP und C-Modell übereinstimmen (Abnahme P1). Ob die C-Modelle die Latenz abbilden, ist **OFFEN**; deshalb werden überall `valid`-Signale durchgereicht und keine Latenzen gezählt.
- **Festkomma-Golden-Model** `REF/harness/hnap_fxp.py` (neu): bildet die HDL-Arithmetik des Empfängers Bit für Bit nach und ruft die IP-C-Modelle auf. HDL ↔ `hnap_fxp` ist bitgenau zu prüfen, `hnap_fxp` ↔ liquid-Float mit Toleranz. Damit ist die Toleranzfrage vom HDL-Debugging getrennt.
- Vorhandenes TX-Golden-Model: `REF/harness/check_vectors.py` (unabhängig von liquid, stimmt mit allen Vektoren überein, `[09]` §9.2).

### 9.3 Testbenches

| Testbench | Inhalt | Simulator |
|---|---|---|
| `tb_<modul>` je Eigenmodul | Vektoren V1/V4/V5 aus `REF/vectors/*`, Vergleich über Exit-Code (nicht Textsuche, `[08]` §8.9) | iverilog |
| `tb_tx_chain` | Register/TB-Speicher wie die Software belegen (aus `dl_assign.txt`, `s1_fecin_bytes.txt`), Vergleich V2/V3 über alle Sätze `dl_mix`, `dl_mcs0..6`, `ul_mix`, `ul_rach` | xsim |
| `tb_rx_chain` | `r0_rxin_i12` bzw. `b0_bs_rxin_i12` einspeisen, Vergleich V6 | xsim |
| `tb_loop_hdl` | zwei `hnap_phy`-Instanzen (BS, UE) mit Kanalmodell (Verzögerung, CFO, Dämpfung, AWGN aus Datei); MAC-Stimulus und Erwartung aus `loop_mcs0`/`loop_mcs6` (`events.txt`, `d1_bs_fecin_bytes`, `u1_ue_fecin_bytes`, `b4_bs_dec_bytes`) | xsim |
| `tb_axi` | AXI-Lite-BFM-Tasks aus `TZP/tb/tb_tetra_axi_lite_regs.v:171-258` (W13), AXIS-Senke | iverilog |
| Board-Tests | IQ-Einspeisung/-Abgriff (`hnap_iq_tap`) mit denselben Vektordateien; digitaler Rückschluss; HF-Kabel mit Dämpfungsglied | Gerät |

### 9.4 Schleifen

1. **HDL-TX → C-RX:** Zeitbereichsausgabe der HDL (I16 → I12) in den unveränderten C-Empfänger (`phy_ue_do_rx` bzw. `phy_bs_rx_symbol`); Kriterium: alle Kanäle CRC-richtig und bytegleich. Braucht den neuen Harness-Modus `inject` (§9.5).
2. **C-TX → HDL-RX:** vorhandene `r0`/`b0`-Vektoren (V6).
3. **HDL-BS ↔ HDL-UE** in der Simulation (`tb_loop_hdl`) und auf zwei Boards über Kabel.
4. **HDL ↔ Original-Pluto** über Kabel (Luftschnittstellen-Kompatibilität v1.0.0, `[10]` §7) – nur falls ein Pluto mit HNAP-Firmware verfügbar ist: **OFFEN** (`[10]` Offen).

### 9.5 Nötige Erweiterungen des Referenz-Harness (`REF/harness/hnap_vecdump.c`)

- Modus `inject`: I12-Datei einlesen und in `phy_ue_do_rx`/`phy_bs_rx_symbol` speisen (Schleife 1).
- Kanal im `dl`-/`loop`-Modus: Verzögerung in Samples, CFO, Dämpfung, AWGN mit festem Seed, optional Mehrweg – heute fehlen Vektoren mit Kanaleinfluss und mit `rach_timing ≠ 0` (`[09]` Offen).
- Dump der Sync-Zwischenwerte (Detektionszeitpunkt, `tau`, `nu_hat`, G/R, Pilot-Fit-Größen, NCO-Frequenz je Symbol) über weitere `--wrap`-Abgriffe bzw. den Struct-Spiegel – heute wird nur `rxdata_f` gedumpt (`[09]` Offen).
- TX-Zwischenstufen s2…s7 und Kanal↔Slot-Zuordnung im `loop`-Modus (`[09]` Offen).
- Viterbi-Stressvektoren (stark gestörte Softbits) aus dem vorhandenen Modell `fpga/scratch/04_verify/v3_liquid.c` als eigene Vektordatei.

---

## 10. BS- und UE-Rolle: ein Bitstrom

**Ein Bitstrom für beide Rollen**, Umschaltung über `CTRL.ROLE` (nur bei `PHY_EN = 0` änderbar). Begründung: jede Rolle braucht Sender und Empfänger; die Blöcke sind identisch, verschieden sind nur Tabellen und Regeln:

| Unterschied | BS | UE | Umsetzung |
|---|---|---|---|
| Sendetabelle | DL (`[01]` §5.2) | UL (`[01]` §5.3) | `hnap_slot_table`, zwei ROM-Sätze |
| Empfangstabelle | UL, nur zugewiesene Symbole (`[02]` Fakten) | DL, alle Symbole | `hnap_slot_table` + Zuweisungsregister |
| Pilot-PN-Reset TX | nur bei S0a in Subframe 0, läuft über 240 Pilot-Symbole je Frame, auch in leeren Slots (`[02]` Fakten) | vor jedem Pilot-Symbol | Rollenbit in `hnap_ofdm_tx` |
| Pilot-PN im RX | je Pilot-Symbol neu (UL) bzw. `reset_soft` zu Slotbeginn | fortlaufend ab Sync-Reset (`[03]` Fakten) | Rollenbit in `hnap_eq_pilot` |
| Sync | nur im RA-Fenster (Subframe 0 ab RX-Symbol 48), danach eingefrorene Kanalschätzung je Nutzer (`[02]` Fakten) | Re-Sync je Frame (Reset am letzten Sample von Symbol 47 in Subframe 0, `[03]` Fakten) | derselbe `hnap_sync`, anderes Freigabefenster |
| Kontexte | 16 (Nutzer 2…15 + Suchkontext) | 1 | `hnap_ctx_ram` |
| Zeitbasis | TX frei laufend, RX = TX + `UL_RX_DELAY` | RX vom Sync, TX = RX + `UL_TX_ADV` − TA | `hnap_frame_timer` |
| Präambel/Sync-Info TX | Symbole 59–62 in Subframe 0 | RA-Burst Symbole 50–53 in Subframe 0 | `hnap_tx_ctrl` |
| DLCTRL | erzeugen | decodieren, auswerten | `hnap_tx_ctrl` / `hnap_dlctrl_dec` |
| PTT | dauernd senden (`[05]` Fakten) | aus der UL-Belegung | `hnap_ptt` |
| Halbduplex | Vollduplex | TX und RX nie gleichzeitig (BS-Scheduler stellt das sicher, `[05]` Fakten) | – |

Mehraufwand gegenüber zwei getrennten Bitströmen: Kontext-RAM (2 RAMB36) und einige Multiplexer. Vorteil: ein Build, ein Regressionssatz, Schleifentest BS ↔ UE mit demselben Bitstrom auf zwei Boards.

Nicht übernommene Eigenheiten der Referenz (jeweils per `CTRL`-Bit für Vergleichsläufe zuschaltbar, Vorgabe aus): UE-Altdaten in `txdata_f` (`UE_NO_CLEAR`), PTT-Lücke vor ULCTRL (`PTT_COMPAT`). Das RA-Symbol 54 (in der Referenz Wiederholung von Pufferinhalt, `[01]` Fakten) wird stumm gesendet. Zwingend übernommen (sonst keine Luftkompatibilität zu v1.0.0, `[09]` Risiken): Ein-Symbol-Versatz des DL-Datenbereichs mit 504 von 512 Zellen, Pilot-Reset-Regeln, DLCTRL-Nibble-Lage, liquid-CRC, Faktor 8196. Nur für den Vektorvergleich (nicht für die Luftschnittstelle) nötig: QAM256-Nachbartabelle der Referenz, 4-Bit-Zweigmetrik des Viterbi.

---

## 11. Phasenplan mit Meilensteinen und Abnahmekriterien

Aufwand in Personentagen (T), **[Schätzung]**; Summe der Modulaufwände aus §4 ≈ 104 T HDL, dazu Verifikation, Software und Board-Arbeit.

| Phase | Inhalt | Wiederverwendung | Abnahmekriterien (alle messbar) | Aufwand |
|---|---|---|---|---|
| **P0 Plattform-Gerüst** | Verzeichnisstruktur unter `fpga/` (`rtl/`, `ip/`, `scripts/`, `constraints/`, `tb/`, `sw/`); ADI-Bibliothek (`axi_ad9361` + `common`) nach `fpga/third_party/adi-hdl/` **kopieren** (der Baum unter `/home/kevin/openwifi` wird nur gelesen; Vivado 2022.2 kann die Bibliothek nicht selbst neu paketieren, `[07]` Risiken; ob die paketierte IP am kopierten Ort ohne Neu-Paketieren nutzbar ist, ist **OFFEN** – sonst `ip_repo_paths` rein lesend auf den Originalpfad wie `TV2`); Minimal-BD, XDC, Top; `hnap_regs` mit `ID`, `LCLK_FREQ`, Strobe-Zählern | W1–W6, W10, W13 | (1) Bitstrom baut ohne negativen Slack, `report_cdc` ohne kritische Meldung. (2) Am Board: `ID` lesbar, `LCLK_FREQ` = 85 899 ± 2 (8,192 MHz), `adc_valid_i0`-Periode 4, `dac_valid_i0`-Periode 4 – beantwortet `[07]` O1, O5. (3) Interrupt kommt über UIO an (`[07]` O4, O13). (4) AD9361 mit `.ftr` bei 2,048 MS/s, `dig_tune` ohne Fehler | 12 T |
| **P1 Ratenwandler + IQ-Zugang** | `hnap_ad9361_if`, `hnap_rate_rx/tx`, `hnap_iq_tap`, IP-Hüllen mit C-Modell-Abgleich für `fir_compiler`, `xfft`, `cordic`, `div_gen` | W7–W9b | (1) Jede IP-Hülle: `xsim`-Ausgang = C-Modell, bitgenau, je ≥ 10 000 Zufallseingaben. (2) Board: eingespeister 256-kS/s-Ton erscheint am HF-Ausgang; RX-Mitschnitt eines Messsenders zeigt Durchlass ±80 kHz. (3) Latenz Stift ↔ 256-kS/s-Strobe gemessen (digitaler Rückschluss + Kabel) – liefert den Startwert für `UL_RX_DELAY` (`[07]` O2) | 10 T |
| **P2 Sendekette** | §4.2, §4.3 komplett, BS- und UE-Tabellen | W8, W14, W16 | (1) V1 und V2 bitgenau für **alle** Sätze `dl_mix`, `dl_mcs0..6`, `ul_mix`, `ul_rach` (`check_vectors.py` als zweiter Zeuge). (2) V3: bitgenau gegen Festkomma-Modell, `\|ΔI16\| ≤ 2` gegen `s7_time_i16`. (3) Schleife 1: unveränderter C-Empfänger decodiert die HDL-Ausgabe von `dl_mix` mit 59/59 richtigen Slots (wie die Referenz selbst, `[09]` Fakten). (4) Board: Mitschnitt des HF-Signals, vom C-Empfänger offline decodiert | 25 T |
| **P3 Empfangs-Decodierung** | §4.5 komplett | W16; Viterbi-Modell aus `[04]` | (1) V4 bitgenau für alle `r3`/`b3`-Vektoren **und** für die Stressvektoren (≥ 8 000 gestörte Blöcke, wie die Modellprüfung in `[01]`). (2) V5: Softbits ±1 LSB, maskierte Positionen ausgenommen. (3) Slot-Decodierung MCS 5 und MCS 6 jeweils < 32 640 Takte (§5.2), in der Simulation gemessen | 25 T |
| **P4 Empfangs-Frontend** | §4.4 komplett; `hnap_fxp.py`; Harness-Erweiterungen §9.5 | W8, W9, W9b, W11, W12 | (1) HDL = `hnap_fxp` bitgenau. (2) V6: alle Kanäle aller Sätze CRC-richtig und bytegleich. (3) Detektionszeitpunkt = Referenz (Akzeptanz am letzten S1-Sample, `[03]` Fakten) in ≥ 99 % von 1 000 Läufen mit Zufallsversatz bei SNR ≥ 10 dB, nie um mehr als 1 Sample daneben. (4) Sync über den Fangbereich der Referenz (Betrag der CFO ≤ 0,040 rad/Sample, `[04]` Fakten) ohne Fehlindex. (5) EVM-Grenzwert gegen `r1_rxfreq` festgelegt und eingehalten | 45 T |
| **P5 Zeitsteuerung, Mehrnutzer, RA** | `hnap_frame_timer` vollständig, Kontexte, RACH, Timing Advance, PTT, `tb_loop_hdl` | W14 | (1) `tb_loop_hdl` reproduziert `loop_mcs0`/`loop_mcs6`: gleiche Ereignisfolge wie `events.txt` (Sync, RACH, Assoziation), alle Kanäle bytegleich. (2) RACH mit Verzögerung 0…140 Samples: `timing_diff` = Verzögerung (wie der Referenzlauf in `[02]`); Verhalten bei k·68 Samples dokumentiert (Referenzfehler, §13 E3). (3) Zwei Boards über Kabel, PS-Testprogramm ohne MAC: 10 000 Slots je MCS 0…6 in beiden Richtungen, 0 CRC-Fehler bei SNR > 30 dB. (4) `UL_RX_DELAY`/`UL_TX_ADV` aus Messung bestimmt, UL trifft das BS-Raster auf ±1 Sample | 25 T |
| **P6 Linux-Integration** | `phy_bs_pl.c`, `phy_ue_pl.c`, Ereignis-Thread, `radio_libresdr.c`, DT, Startskripte | W6, W15 | (1) `basestation` und `client` assoziieren über Kabel. (2) `ping` über das TAP-Gerät 1 h ohne Verlust bei MCS 0; `iperf`-UDP-Durchsatz ≥ den Pluto-Laborwerten für MCS 0…4 (86/130/184/284/284 kbit/s, `[10]` §9.1). (3) `CNT_LATE` = 0 über 1 h. (4) MCS 5 und 6 stabil (auf dem Pluto lief MCS 5 nicht stabil, `[10]` §9.2) | 25 T |
| **P7 Feld und Härtung** | AGC-Abstimmung, DC-Träger-Messung, PTT/PA, Dauerlauf, optional Original-Pluto-Gegenstelle | – | (1) BER auf Bin 0 nicht schlechter als auf den Nachbarbins (klärt `[01]` Offen „DC“). (2) 24 h Betrieb ohne Sync-Verlust über Kabel. (3) Falls Pluto verfügbar: Assoziation und Datenverkehr HDL ↔ Pluto in beiden Rollen | 20 T |

Gesamt ≈ 185–190 T. Kritischer Pfad: P4 (`hnap_sync`, `hnap_chanest`, `hnap_eq_pilot` – dort gibt es **keine** wiederverwendbare Vorlage, `[06]` §8, und nur Toleranzvergleich).

Meilensteine: **M1** (Ende P1) Board + Raten stehen, alle offenen Board-Punkte O1/O2/O4/O5 geklärt. **M2** (Ende P2) HDL sendet, C-Referenz decodiert. **M3** (Ende P4) HDL empfängt alle Referenzvektoren. **M4** (Ende P5) HDL ↔ HDL über Kabel. **M5** (Ende P6) IP-Verkehr über TAP.

---

## 12. Risiken

| # | Risiko | Wirkung | Gegenmaßnahme |
|---|---|---|---|
| R1 | `xsim`-Bindung durch Xilinx-IP (verschlüsselte Modelle) | langsamere Regression, zwei Simulationswege, Werkzeugabhängigkeit | IP-Hüllen mit C-Modell-gestützten Verhaltensmodellen (§9.2); Rückfall je Kern auf reines Verilog (FFT: Gisselquist-LGPLv3 oder Eigenbau) ohne Architekturänderung, weil die Hüllen die Schnittstelle festlegen |
| R2 | C-Modelle der IP bilden Latenz/Handshake nicht ab oder weichen von der RTL ab | Golden-Model falsch | Abnahme P1 (1) vor jeder weiteren Nutzung; nur `valid`-gesteuerte Anbindung |
| R3 | `l_clk` = 8,192 MHz am Board nicht stabil oder `dig_tune` scheitert (`[07]` O1) | Zeitbasis fehlt | P0 klärt es zuerst; Rückfall R = 16 oder PHY in FCLK0 (§5.1) |
| R4 | Float-Pfad des Empfängers ist nur toleranzgenau nachbildbar (`[03]`, `[04]` Risiken); Rundungsgrenzen bei `tau_prime` können ±1 Sample kippen (`[04]` §4.13) | Detektionszeitpunkt weicht von der Referenz ab, bei CP 4 ohne Backoff kaum Reserve | `hnap_fxp` als bitgenaue Zwischenebene; Abnahme P4 (3); Schwellen als Register |
| R5 | Budget 2 176 Takte je Symbol bei wortseriellen CORDIC/Dividierern zu knapp | Datenverlust im Symbolpfad | Pipelinestufen je Ressource (§5.2); notfalls `cordic` parallel oder R = 16 |
| R6 | Lizenz: AGPL-Reichweite auf Board-Fakten, fehlende Lizenz der TETRA-Vorprojekte, libfec-Versionsfrage, Tabellen aus der Referenz (§1.3) | Veröffentlichung blockiert | XDC/Top/BD neu schreiben; Eigentümer lizenziert TETRA-Teile; ADI-BSD-Option wählen; Ziellizenz LGPL-3.0-or-later |
| R7 | Pegelreferenz: `fir_compiler`-Skalierung gegenüber dem Pluto ungeklärt (`[07]` O8) | AGC-Sollwert −15 dB und Sync-Schwellen verschoben | Skalierung als Parameter; am Pluto oder per C-Modell mit Pluto-Parametern nachrechnen |
| R8 | DC-Träger trägt Daten (`[01]`, `[10]` Risiken) | BER auf Bin 0 | AD9361-DC-/Quadraturkalibrierung über Treiber; Messung P7; DC-Filter der ADI-IP bleibt aus, weil er die Bitgenauigkeit ändert (`[07]` Risiken) |
| R9 | Referenz ist an mehreren Stellen undefiniert (uninitialisierte Softbits, `rand()`-Füllung, undefiniertes `nco_crcf_constrain`, pufferabhängiger NCO-Zusatzschritt; `[03]` Risiken) | bitgenauer Vergleich unmöglich | Entscheidungen E1–E4 in §13; Vergleich nach dem Viterbi; Füllbytes aus Vektoren |
| R10 | PS-Fristen (6–7 ms) unter Standard-Linux ohne RT | leere Slots | `LATE`-Meldung, Zähler; `SCHED_SYM`/`LATCH_SYM` einstellbar; SCHED_FIFO |
| R11 | `PCW_IRQ_F2P_MODE`, `dac_data_sel`, Vorzeichenerweiterung, doppelter Bitstrom-Ladevorgang – Plattformfallen (`[07]` Risiken) | Sender stumm, kein Interrupt, falsche RX-Werte | Hochlaufskript §8.4 prüft jeden Punkt und bricht mit Klartext ab |
| R12 | Protokollstand: v1.0.0 (lokaler `master`) gegen v2.0.0-rc1 on-air inkompatibel (`[10]` §7) | falscher Zielstand | `CTRL.PILOT_MODE_V2` reserviert; Tabellen in `hnap_slot_table` als ROM austauschbar; Entscheidung E7 |
| R13 | Fangbereich der Synchronisation ±1,6 kHz (`[04]` Risiken), Referenzoszillator des LibreSDR unbekannt (`[10]` Offen) | kein Sync | LO-Nachstimmung in der PS wie heute; VCXO-Trimm-DAC klären (`[07]` O7) |
| R14 | Aufwandsschätzung: 70 % des HDL-Aufwands sind Neuentwicklung ohne Vorlage | Terminrisiko | Reihenfolge P2 → P3 → P4 liefert früh messbare Zwischenergebnisse (M2, M3) |
| R15 | Gehäuse: Vorgabe nennt CLG484, alle Quellen CLG400 (`[07]` §1.1, `[08]` Fakten) | falscher Baustein im Projekt | am Gerät bestätigen (IDCODE/Aufdruck); Entwurf rechnet mit `xc7z020clg400-1` |

---

## 13. Offene Entwurfsentscheidungen (mit Vorschlag)

| # | Frage | Vorschlag dieses Entwurfs |
|---|---|---|
| E1 | Uninitialisierte Softbits der letzten Zelle (`HNAP/src/phy/phy_common.c:184`) nachbilden? | Nein – alle Zellen demodulieren (behebt den MCS-5-Fehlerboden, `[09]` Fakten); `LAST_CELL_ERASE` für den Vektorvergleich |
| E2 | Welche Variante des `find_data_start`-Randeffekts (doppeltes Sample, NCO-Zusatzschritt)? | „sampleweise Einspeisung“ (`[03]` Fakten); im Festkomma-Modell dokumentiert |
| E3 | RA-Verlust bei Verzögerung k·68 Samples (`[02]` Fakten) nachbilden? | Nein – korrigieren; `timing_diff` als s16 in Samples; Verhalten per Test festgehalten |
| E4 | `nco_crcf_constrain`-Eigenheit (negative Korrekturen im 256-LSB-Raster, kleine gehen verloren, `[04]` Fakten) nachbilden? | Ja im Modus „referenznah“ (Parameter), damit die NCO-Verläufe vergleichbar sind; für den Betrieb abschaltbar – Entscheidung nach P4 |
| E5 | TX-Überlauf: Umbruch wie der C-Cast oder Sättigung? | Sättigung + Flag (`[07]` §9.3) |
| E6 | CFO-Filter beim Re-Sync (`0,8`/`0,2`, in double gerechnet, `HNAP/src/phy/phy_ue.c:172` laut `[03]`) in PL oder PS? | PL in Festkomma (ein Multiplizierer); Register `CFO_SET` bleibt als Eingriff der PS |
| E7 | Zielstand v1.0.0 oder develop? | v1.0.0 = lokaler `master` = vorhandene Vektoren; develop erst, wenn eine Referenz dafür gebaut ist |
| E8 | `xfft`: Pipelined Streaming (wie openofdm) oder Radix-2-Lite? | Pipelined Streaming (1 376 LUT je Instanz, deterministisch, erprobte Konfiguration); Radix-2-Lite nur bei Platznot |
| E9 | Eine gemeinsame `xfft` für TX und RX (zur Laufzeit umschaltbar) oder zwei? | Zwei – die BS sendet und empfängt gleichzeitig; Kosten 1 376 LUT |
| E10 | `axi_fifo_mm_s` oder eigener Paketspeicher hinter `hnap_regs`? | `axi_fifo_mm_s` (Wiederverwendung, 848 LUT + 6 RAMB36 je Instanz bei Tiefe 2048); bei Platznot Tiefe 512 |
| E11 | PTT-Stift und Polarität (`[07]` O6) | `gpio_ctl[0]` vorläufig; Schaltplan klären |
| E12 | Zweiter RX-Kanal (`adc_data_i1/q1`) für Diversity? | nicht in diesem Entwurf; Ports bleiben frei (`[07]` §4.5) |

---

## 14. Zusammenfassung für die Entscheidung

- **Stärke des Wiederverwendungs-Ansatzes:** Board-Bring-up, Rechenkerne (FFT, FIR, CORDIC, Dividierer, FIFOs, BRAM-Zugang) und Software-Stack kosten fast keine Neuentwicklung; für vier der IP-Kerne gibt es bitgenaue C-Modelle; MAC-Code bleibt unverändert; ein Bitstrom für beide Rollen; Ressourcenbedarf unter 45 % des Bausteins.
- **Schwäche:** der Name täuscht – von openofdm bleibt fast nichts; die HNAP-spezifische Signalverarbeitung (rund 70 % des HDL-Aufwands) ist Neuentwicklung; Xilinx-IP bindet die Verifikation an `xsim` und an Vivado; die Lizenzlage der Board-Fakten und der TETRA-Vorlagen ist ungeklärt.
- **Empfehlung:** Plattform- und IP-Wiederverwendung wie hier beschrieben, HNAP-Kern neu nach liquid/libfec, mit IP-Hüllen als sauberer Austauschstelle. Wer eine reine iverilog/verilator-Verifikation höher gewichtet als gesparte FFT-/CORDIC-Entwicklung, ersetzt W8/W9/W9b durch Eigenbau (Mehraufwand **[Schätzung]** 15–20 T) – die übrige Architektur bleibt gleich.
