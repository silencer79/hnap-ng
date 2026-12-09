# 08 – TETRA-Vorprojekt `tetra-zynq-phy` als Vorlage für das HNAP-PL-Design

Stand der Analyse: 2026-11-23. Analysiert wurde ausschließlich lesend.
Simulations-/Parser-Gegenproben liefen in einem Scratch-Verzeichnis außerhalb beider Repos; im TETRA-Repo wurde nichts angelegt (`git status --short` danach leer).

Abkürzungen für Pfade in diesem Dokument:

| Kürzel | Pfad |
|---|---|
| `T/` | `/home/kevin/claude-ralph/tetra-zynq-phy/` |
| `OW/` | `/home/kevin/claude-ralph/hnap/refs/openwifi-hw/` (Referenz-Klon) |
| `ADI/` | `/home/kevin/openwifi/openwifi-hw/adi-hdl/library/axi_ad9361/` (nur lesend) |
| `ADIL/` | `/home/kevin/openwifi/openwifi-hw/adi-hdl/library/` (nur lesend) |
| `BSDL/` | `/opt/Xilinx/Vivado/2022.2/data/parts/xilinx/zynq/public/bsdl/` (Pin-Tabellen des Herstellers) |
| `H/` | `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/` |

Belege stehen als `Datei:Zeile`. Was nicht im Code belegt ist, ist als **OFFEN** markiert.

---

## 1. Kurzfazit

1. `tetra-zynq-phy` ist ein **reines Simulationsprojekt**. Es wurde nie synthetisiert und nie auf Hardware betrieben (`T/README.md:14`, `T/README.md:148`, `T/README.md:152`). Alle Ressourcenzahlen sind Schätzungen vor der Synthese (`T/docs/resource_estimate.md:56-57`).
2. Die Git-Historie besteht aus **zwei Commits** vom 2026-04-05 (`d1d3ce1` „Initial release“, `a8e8745` „Update README.md“). Es gibt also keine Fix-Historie, aus der sich Lessons ableiten ließen; die Lessons stammen aus `T/docs/` und aus eigenen Gegenproben.
3. **9 von 28 RTL-Dateien werden vom Vivado-2022.2-Simulationsparser (`xvlog`) abgelehnt** (Bezeichner vor Deklaration benutzt, Abschnitt 8.1). `synth_design` meldet dieselbe Stelle nur als Warnung `[Synth 8-6901]` und synthetisiert weiter (Gegenprobe in 2.3); betroffen ist also xsim, nicht die Synthese. Darunter sind genau die Infrastruktur-Dateien, die sich für HNAP anbieten (`tetra_axi_lite_regs.v`, `tetra_axi_dma_bridge.v`, `tetra_zynq_top.v`). „1:1 übernehmen“ heißt daher immer: übernehmen **und** reparieren.
4. Brauchbar als **Muster** (Struktur, nicht Code-Kopie): AXI-Lite-Schreib-/Lese-Automat mit W1C-IRQ-Register, Reset-Synchronisierer, Toggle-Synchronisierer für Pulse, XPM-Async-FIFO als Sample-CDC, Top-Level mit `X_INTERFACE_INFO`-Attributen als BD-Modulreferenz, Tcl-Gerüst für das Block-Design, ILA-Einbau im Non-Project-Flow, AXI-Lite-BFM-Tasks im Testbench.
5. **Nicht** übernehmen: die Regel „keine Arrays“ (R3), die toleranzbasierten Vergleiche gegen ein Float-Modell, die textbasierte PASS/FAIL-Erkennung der Runner, das unvollständige PS7-Preset, die ereignisgetriebenen Slot-/Frame-Zähler und das Ignorieren von `dac_valid` im AD9361-Adapter.
6. Die Hardware-Basis ist im TETRA-Repo widersprüchlich angegeben (CLG484 in README/XDC-Kopf, `xc7z020clg400-1` im Build-Skript). Die Pins stimmen mit der openwifi-LibreSDR-Referenz überein, die ebenfalls `xc7z020clg400-1` verwendet. **Die Pin-Liste ist auf einem CLG484-Gehäuse nicht realisierbar**: sieben der verwendeten Pins sind dort Versorgungs- oder Konfigurationspins (Abschnitt 5.1, belegt aus den BSDL-Dateien). Die Projektvorgabe „XC7Z020-CLG484“ passt damit nicht zu den einzigen vorhandenen Constraints; alles im Code spricht für CLG400. Die Bestätigung am Gerät steht aus.
7. **Das TETRA-Block-Design taktet den Datenpfad des `axi_ad9361` falsch**: Der IP-Eingang `clk` hängt an FCLK0 statt an `l_clk` (`T/scripts/create_bd.tcl:297`). Alle Fabric-Ports `adc_*`/`dac_*` des IP sind aber `clk`-synchron (Abschnitt 3.5). Die openwifi-Referenz verbindet `l_clk` mit `clk` (`OW/boards/libresdr/src/system.bd:5894-5895`). Das Block-Design darf deshalb nicht als Verdrahtungsvorlage für den Sample-Pfad dienen.
8. Lizenz: Das TETRA-Repo enthält keine Lizenzdatei; die Lizenzangaben zur ADI-Bibliothek im TETRA-Repo sind falsch (Abschnitt 2.4).

---

## 2. Repo-Überblick und Reifegrad

### 2.1 Inhalt

| Bereich | Dateien | Beleg |
|---|---|---|
| Infrastruktur | `rtl/infra/tetra_clk_reset.v` (199 Z.), `tetra_axi_lite_regs.v` (445 Z.), `tetra_axi_dma_bridge.v` (263 Z.) | `wc -l` |
| AD9361 | `rtl/tetra_ad9361_axis_adapter.v` (191 Z., aktiv), `rtl/tetra_ad9361_interface.v` (786 Z., nur Referenz) | `T/scripts/vivado_build.tcl:89-94` |
| Summe RTL | 28 Dateien: 3 Infrastruktur, 4 im Wurzelverzeichnis `rtl/`, 7 RX, 6 TX, 8 LMAC | `find rtl -name '*.v'` |
| Tops | `rtl/tetra_zynq_top.v` (868 Z., BD-Modulreferenz), `rtl/tetra_system_top.v` (313 Z., physischer Top) | `T/scripts/create_bd.tcl:271`, `T/scripts/create_bd.tcl:623` |
| RX | `rtl/rx/` 7 Dateien | `T/scripts/vivado_build.tcl:97-105` |
| TX | `rtl/tx/` 6 Dateien | `T/scripts/vivado_build.tcl:108-115` |
| LMAC | `rtl/lmac/` 8 Dateien | `T/scripts/vivado_build.tcl:118-127` |
| Skripte | `create_bd.tcl`, `vivado_build.tcl`, `vivado_sim.tcl`, `run_build.sh`, `program_fpga.tcl`, `gen_all_vectors.sh` | `T/scripts/` |
| Constraints | `constraints/libresdr_tetra.xdc` (161 Z.) | |
| Tests | 23 Testbenches in `tb/`, Primitive-Modelle in `tb/sim_models/xilinx_prim_sim.v`, 18 Generatoren `tb/vectors/gen_*.py` plus `gen_tc2.js`, `_compute_tc2.sh` und `run_all_generators.py` | `ls` |
| Doku | `docs/register_map.md`, `resource_estimate.md`, `timing_analysis.md`, `test_results.md`, `sim_results.txt`, `test_results_raw.txt` | |

Nicht im Repo vorhanden, obwohl referenziert:

- `adi-hdl/` ist ein nicht initialisiertes Submodul (leeres Verzeichnis; `git submodule status` zeigt `-f61d970…`). Der Build nimmt die ADI-Bibliothek stattdessen aus `/home/kevin/openwifi/openwifi-hw/adi-hdl/library` (`T/scripts/run_build.sh:3`, Suchliste `T/scripts/create_bd.tcl:59-65`).
- `libresdr/` (openwifi-BD, XCI-Dateien) ist per `.gitignore` ausgeschlossen (`T/.gitignore:53-54`) und fehlt. `create_bd.tcl` verweist mehrfach darauf (`T/scripts/create_bd.tcl:43`, `:82`, `:109`, `:177`).
- `sw/` (`tetra_hal.c`, `tetra_hal.h`, `tetra_test_rx`, `sw/Makefile`) existiert nicht, wird aber genannt (`T/docs/register_map.md:8`, `:78`, `T/scripts/program_fpga.tcl:43`).
- `PROMPT.md` mit den Coding-Regeln R1–R10 existiert nicht, wird in fast jedem Dateikopf zitiert (z. B. `T/rtl/tetra_zynq_top.v:56`).
- `tb/tb_tetra_loopback.v` wird in `T/scripts/vivado_sim.tcl:110-125` gelistet, existiert aber nicht. Ein Integrations-Testbench für `tetra_zynq_top`/`tetra_system_top` fehlt (`T/README.md:156`).

### 2.2 Dokumentierter Teststand

- Letzter Lauf laut Doku: 2026-04-05, PASS=22, FAIL=0 (`T/docs/test_results.md:6`, `:29`). `T/docs/sim_results.txt:26` enthält dagegen noch einen älteren Stand mit 18 Modulen.
- `T/docs/test_results_raw.txt:644` zeigt einen Lauf mit PASS=20, FAIL=2 (`rx_frontend` mit 24 Vergleichsfehlern `:332-368`, `tx_frontend` TC2 `:633-641`). Beide wurden laut Doku behoben, indem das Python-Modell bzw. der Testbench an die RTL angepasst wurde (`T/docs/test_results.md:8-9`).
- README nennt 23 Module (`T/README.md:81-103`), der Runner startet 22 (`T/run_sims.py:85-200`); `tetra_ad9361_axis_adapter` hat einen Testbench, steht aber in keinem Runner.

### 2.3 Eigene Gegenproben (2026-11-23, iverilog 12.0, Verilator 5.020, Vivado 2022.2)

| Probe | Ergebnis |
|---|---|
| `iverilog -g2001` + `vvp` für `tb_tetra_axi_lite_regs.v` | „ALL 10 TCs PASS“ |
| dito `tb_tetra_axi_dma_bridge.v` | „ALL 7 TCs PASS“ (eine iverilog-Warnung zu `tb_tetra_axi_dma_bridge.v:371`) |
| dito `tb_tetra_ad9361_axis_adapter.v` | „RESULT: PASS — 0 errors“ |
| dito `tb_tetra_clk_reset.v` | „RESULT: PASS — 15 checks passed, 0 errors“ |
| dito `tb_tetra_frame_counter.v` | „TESTBENCH PASSED — 0 errors“ |
| `verilator --lint-only` über `tetra_zynq_top` mit allen Untermodulen | keine Fehler; Warnungen: 2× PINMISSING, 1× UNOPTFLAT, 1× UNSIGNED, 4× WIDTHEXPAND, 3× WIDTHTRUNC |
| `xvlog` (Vivado 2022.2) je RTL-Datei | 9 von 28 Dateien mit `ERROR: [VRFC 10-3380]`, siehe 8.1 |
| `synth_design -mode out_of_context` (Vivado 2022.2, `xc7z020clg400-1`) nur für `tetra_axi_dma_bridge.v` | läuft durch; die Stelle `:177` erscheint als `WARNING: [Synth 8-6901] identifier 'next_state_sys' is used before its declaration`. Ergebnis: 493 FF, 213 LUT |
| Pin-Abgleich der XDC gegen `BSDL/xc7z020_clg400.bsd` und `BSDL/xc7z020_clg484.bsd` | CLG400: alle geprüften Pins sind `IO_*`. CLG484: sieben Pins sind keine I/O, siehe 5.1 |

Die Testbenches `axi_lite_regs` und `axi_dma_bridge` schreiben ihre VCD nach `sim_out/…` relativ zum Arbeitsverzeichnis (`T/tb/tb_tetra_axi_lite_regs.v:162`, `T/tb/tb_tetra_axi_dma_bridge.v:91`); das Verzeichnis muss vorher existieren.

Die Gegenproben dieser Prüfung liegen unter `/home/kevin/claude-ralph/hnap/fpga/scratch/08_verify/` (`xv/` Parserlauf, `synth/synth_probe.tcl` mit Log und Auslastungsbericht, `iv/` Simulationen, `vl/` Lint).

### 2.4 Lizenzlage

- Das TETRA-Repo hat **keine Lizenzdatei** und keine Lizenzköpfe in den Quellen (Wurzelverzeichnis: nur `README.md`, `.gitignore`, `.gitmodules`, Skripte und Unterordner). Die README nennt Lizenzen nur für Fremdprojekte (`T/README.md:160-164`). Unter welchen Bedingungen TETRA-Code in HNAP übernommen werden darf, ist damit aus dem Repo nicht ableitbar: **OFFEN** (Klärung durch den Rechteinhaber des Repos).
- Die ADI-Bibliothek steht laut Dateikopf unter **GPLv2 oder der ADI-BSD-Lizenz** zur Wahl; die ADI-BSD-Variante erlaubt Bitfiles ohne Quelloffenlegung, solange das Design an einem ADI-Baustein hängt (`ADI/axi_ad9361.v:19-31`). Die Angaben im TETRA-Repo dazu sind falsch: „Apache-2.0“ (`T/rtl/tetra_ad9361_axis_adapter.v:72`) und „BSD-1-Clause“ (`T/README.md:163-164`).
- `openwifi-hw` steht unter AGPLv3 (`OW/LICENSE:1-2`). Die Board-Dateien `system_top.v` tragen zusätzlich den ADI-Kopf mit GPLv2/ADI-BSD (`OW/boards/libresdr/src/system_top.v:20-31`). Wer das PS7-Preset oder die Pin-Constraints von dort übernimmt, übernimmt Material aus einem AGPL-Repo; ob reine Konfigurationswerte (MIO-Belegung, DDR-Delays, Pin-Nummern) davon erfasst sind, ist eine Rechtsfrage: **OFFEN**.

---

## 3. Infrastruktur-Bausteine im Detail

### 3.1 Reset-Schema: `tetra_clk_reset.v`

- Vier identische 2-FF-Synchronisierer, je einer für `clk_sys`, `clk_sample`, `clk_axi`, `clk_lvds` (`T/rtl/infra/tetra_clk_reset.v:88-107`, `:117-136`, `:147-166`, `:176-195`).
- Asynchrones Setzen, synchrones Lösen nach zwei Takten der Zieldomäne (`:92-105`). Beide FFs tragen `ASYNC_REG = "TRUE"` (`:88-89`).
- Alle nachgelagerten Module verwenden asynchron-aktiv-low-Reset in der Sensitivitätsliste, z. B. `always @(posedge clk_axi or negedge rst_n_axi)` (`T/rtl/infra/tetra_axi_lite_regs.v:183`).
- Im Top wird `clk_sample` mit `clk_sys` belegt und `rst_n_sample` offen gelassen (`T/rtl/tetra_zynq_top.v:204`, `:208`). Die Sample-Domäne ist also eine Strobe-Domäne im 100-MHz-Takt, kein eigener langsamer Takt (`T/rtl/rx/tetra_rx_frontend.v:14-15`).
- Quelle des asynchronen Resets ist `sys_rstgen/peripheral_aresetn` (`T/scripts/create_bd.tcl:330-332`).
- XDC dazu: `set_false_path -to` auf `*rst_sync0_*` (`T/constraints/libresdr_tetra.xdc:136-139`).

Bewertung für HNAP: direkt verwendbar. Für HNAP reichen drei Domänen (`clk_sys`/`clk_axi` aus FCLK0, `l_clk` vom AD9361). Hinweis: Der Reset für `l_clk`-Logik löst sich erst, wenn `l_clk` läuft; `l_clk` existiert erst nach der AD9361-Initialisierung durch die Software. Logik in `clk_sys`, die auf die `l_clk`-Domäne wartet, darf das nicht voraussetzen (analog `T/docs/timing_analysis.md:109-112`).

### 3.2 AXI-Lite-Registerbank: `tetra_axi_lite_regs.v`

Schnittstelle und Automat:

- 32-Bit-Slave, Adressdekodierung über `addr[7:2]`, also 64 Wortadressen in 256 Byte, von denen 16 belegt sind (`0x00`–`0x3C`, `T/rtl/infra/tetra_axi_lite_regs.v:152-167`, `:285`); die Offsets `0x40`–`0xFC` lesen 0 (`:304`) und ignorieren Schreibzugriffe.
- Zeitverhalten Lesen: AR-Handshake in Takt T, `ar_en` in T+1, `RVALID`/`RDATA` ab T+2. Schreiben: letzter der beiden Handshakes (AW, W) in Takt T, `wr_en` in T+1 (Register übernimmt zur Flanke T+2), `BVALID` ab T+2.
- Bitlage `STATUS`: `[0]` `sync_locked`, `[1]` `pll_locked`, `[2]` `rx_fifo_empty`, `[3]` `rx_fifo_full`, `[7:4]` `slot_status` (`:287-289`). Bitlage `IRQ_STATUS`/`IRQ_ENABLE`: `[0]` `mac_block`, `[1]` `sync_acquired`, `[2]` `sync_lost`, `[3]` `crc_error`, `[4]` `rx_fifo_full` (`:399-403`).
- Schreibkanal: `AWREADY = !aw_latched`, `WREADY = !w_latched` (kombinatorisch, `:174-175`); AW und W werden unabhängig gelatcht (`:183-190`, `:203-210`); `wr_en` ist ein Ein-Takt-Puls, sobald beide gelatcht sind und kein `BVALID` ansteht (`:179`); danach `BVALID` bis `BREADY` (`:231-238`). `BRESP` immer OKAY (`:241-246`).
- Lesekanal: `ARREADY = !ar_latched` (`:251`); `ar_en` als Ein-Takt-Puls (`:254`); `RDATA` wird aus einem kombinatorischen Mux registriert (`:285-306`, `:319-324`); `RVALID` einen Takt nach `ar_en` (`:309-316`).
- `WSTRB` wird nur beim SCRATCH-Register byteweise ausgewertet (`:421-430`); alle anderen Register prüfen nur `wr_strb[0]` (z. B. `:344`); das W1C-Register prüft `WSTRB` gar nicht (`:405-406`).

Registertypen, die das Muster abdeckt:

| Typ | Beispiel | Beleg |
|---|---|---|
| R/W mit Reset-Default | `SYNC_THRESH` = `0xC8` | `:355-360` |
| R/W-Bitfeld → Steuerleitungen | `CTRL[3:0]` | `:341-352` |
| RO-Konstante | `VERSION = 32'h0001_0000` | `:290` |
| RO live aus der Logik | `STATUS`, `FRAME_NUM`, Zähler | `:287-301` |
| R/W1C mit Hardware-Set-Vorrang | `IRQ_STATUS` | `:399-417` |
| IRQ-Ausgang | `irq_out = |(status & enable)`, registriert | `:436-441` |
| Scratch | `SCRATCH` mit Byte-Strobes | `:421-430` |

Die Registerkarte ist in `T/docs/register_map.md:17-34` dokumentiert, Bitfelder `:40-71`.

Mängel, die bei Übernahme zu beheben sind:

1. `aw_latched_axi`, `w_latched_axi`, `ar_latched_axi` werden benutzt, bevor sie deklariert sind (`:174` vs. `:182`). iverilog akzeptiert das, `xvlog` 2022.2 nicht (8.1).
2. Statuseingänge müssen „pre-synchronized“ in der AXI-Domäne ankommen (`:98-118`); die Synchronisierung liegt im Top (3.4).
3. Steuerausgänge verlassen das Modul in der AXI-Domäne und werden im Top ohne CDC in `clk_sys` benutzt (3.4).
4. Kein Schutz gegen Zugriffe außerhalb `0x00–0xFF`: obere Adressbits werden ignoriert (`:198`), das Registerfenster spiegelt sich im 64-K-Segment.
5. Basisadresse dreifach verschieden dokumentiert: `0x4300_0000` (`T/docs/register_map.md:4`, `:79`), `0x4000_0000` (`T/rtl/tetra_zynq_top.v:115`), `0x43C0_0000` (`T/scripts/create_bd.tcl:26`, `:563`). Maßgeblich für einen Build wäre `create_bd.tcl`.

### 3.3 AXI-Stream/DMA-Brücke: `tetra_axi_dma_bridge.v`

- Nur Richtung PL→PS (S2MM). Die Gegenrichtung ist ausdrücklich nicht implementiert (`T/rtl/infra/tetra_axi_dma_bridge.v:24`).
- Paketformat: Wort 0 = Header `{slot[1:0], burst_type[1:0], 2'b00, len[9:0], frame[15:0]}` (`:116-127`); danach `ceil(len/32)` Nutzwörter (`:132`), Bit 0 des Blocks in Bit 0 von Wort 1 (`:216-217`). Im Top steht das **zuerst** dekodierte Bit wegen des Links-Schieberegisters in Blockbit 215, also in Wort 7 (Nutzwort 6), Bit 23 (`T/rtl/tetra_zynq_top.v:431`, `:505-506`; siehe 8.4).
- `TLAST` auf dem letzten Wort (`:204-205`); `TKEEP` des letzten Worts aus `len mod 32` (`:144-149`, `:208-210`).
- Zweizustands-Automat IDLE/SEND (`:173-194`); `TVALID` = Zustand SEND (`:201`); Wortzähler rückt nur bei `TVALID && TREADY` (`:166-167`).
- Kein FIFO: Der Block wird in ein 448-Bit-Register kopiert (`:107-113`). Ein `mac_valid`-Puls außerhalb von IDLE geht verloren (`:111`); `mac_ready` zeigt das an (`:230`), ist im Top aber unbeschaltet (`T/rtl/tetra_zynq_top.v:511`).
- Status: Blockzähler (`:252-259`), IRQ-Puls einen Takt nach dem letzten Wort (`:244-249`), `fifo_full` fest 0 (`:232`).
- `next_state_sys` wird vor der Deklaration benutzt (`:177` vs. `:181`), siehe 8.1.

DMA-Seite im Block-Design: Xilinx `axi_dma:7.1` mit Scatter-Gather, nur S2MM, 32 Bit, DRE, `c_sg_length_width = 14` (`T/scripts/create_bd.tcl:217-229`). 14 Bit Längenfeld begrenzen ein Paket auf weniger als 16 384 Byte.

Bewertung für HNAP: Das Paket-Muster (Header-Wort + Nutzdaten + `TLAST`/`TKEEP`) passt für dekodierte MAC-Blöcke in Richtung PS. Der Registerpuffer passt nicht: HNAP-Transportblöcke sind größer und variabel, dafür ist ein BRAM-FIFO mit Paketgrenze nötig. Ein MM2S-Gegenstück für TX-Daten muss neu entstehen.

### 3.4 CDC-Schema im Top: `tetra_zynq_top.v`

Vorhandene Muster:

| Muster | Verwendung | Beleg |
|---|---|---|
| 2-FF-Synchronisierer, 1 Bit, `ASYNC_REG` | `sync_locked` sys→axi | `T/rtl/tetra_zynq_top.v:571-581` |
| Gray-Kodierung + 2-FF + Dekodierung | `frame_num` (5 Bit), `slot_num` (2 Bit) | `:587-612`, `:615-633` |
| Toggle-Synchronisierer für Ein-Takt-Pulse (Toggle → 2-FF → XOR-Flanke) | `irq_mac_block`, `irq_crc_error` | `:637-659`, `:674-696` |
| Flankenerkennung in der Zieldomäne | `sync_acquired`/`sync_lost` | `:662-671` |
| XPM-Async-FIFO für IQ-Samples | `clk_lvds`→`clk_sys` (RX), `clk_sys`→`clk_lvds` (TX) | `T/rtl/rx/tetra_rx_frontend.v:194-239`, `T/rtl/tx/tetra_tx_frontend.v:105-147` |

Details des Sample-FIFOs (RX): 32 Bit `{I[15:0], Q[15:0]}` (`T/rtl/rx/tetra_rx_frontend.v:185`), Tiefe 16, `READ_MODE "std"`, `FIFO_READ_LATENCY 1`, `CDC_SYNC_STAGES 2` (`:195-200`); geschrieben wird mit `rx_valid_lvds` (`:186`), gelesen wird, sobald nicht leer (`:192`); das Lese-Enable wird einen Takt verzögert als Valid benutzt (`:250-256`). `full`/`overflow` sind unbeschaltet (`:215`, `:218`), ein Überlauf bliebe unbemerkt. Reset der Schreibseite: `~rst_n_lvds` (`:212`).

Schwächen, die nicht übernommen werden dürfen:

1. Steuerregister aus der AXI-Domäne gehen ohne Synchronisierung in `clk_sys`: `sync_thresh_axi` (`T/rtl/tetra_zynq_top.v:322`), `colour_code_axi` (`:367`), `ctrl_reset_counters_axi` (`:467`, `:492`, `:523`). Im Block-Design hängen `i_clk` und `s_axi_aclk` am selben FCLK0 (`T/scripts/create_bd.tcl:310-311`), praktisch ist es also eine Domäne; der Code behandelt sie aber als getrennt.
2. 16-Bit-Zähler werden als Binärwert durch zwei FFs geführt (`:721-755`). Bei wirklich getrennten Takten liefert das inkonsistente Werte.
3. `dma_fifo_empty_sys` und `lmac_stolen_sys` gehen unsynchronisiert in die Registerbank (`:787`, `:789`).
4. `frame_num` läuft 1…18 und springt 18→1 (`T/rtl/rx/tetra_frame_counter.v:115-118`); dieser Übergang ändert drei Gray-Bits (Gray(18) = `11011`, Gray(1) = `00001`), die Gray-Strecke ist dort nicht sicher. Dasselbe gilt für das Rücksetzen auf 1 bei Sync-Verlust (`T/rtl/rx/tetra_frame_counter.v:112-113`).
5. `ctrl_rx_enable`, `ctrl_tx_enable`, `ctrl_loopback_en`, `rx_gain`, `tx_att` sind deklariert und herausgeführt, werden aber von keiner Logik benutzt (`:217-224`); der Ausgangsport `irq_enable_axi` ist offen (`:811`), was folgenlos ist, weil die Maskierung innerhalb der Registerbank geschieht (`T/rtl/infra/tetra_axi_lite_regs.v:440`); `pll_locked` ist fest 1 (`:786`).
6. XDC schneidet `rx_clk` und `clk_fpga_0` vollständig auseinander (`T/constraints/libresdr_tetra.xdc:148-150`). Das verdeckt jede vergessene Synchronisierung. `report_cdc` wird im Build zwar erzeugt (`T/scripts/vivado_build.tcl:297`), aber nicht ausgewertet.
7. Die AXI-Domäne hat zwei Resets: Die Registerbank nimmt `s_axi_aresetn` direkt (`:764`), die Synchronisierer nehmen `rst_n_axi` aus `tetra_clk_reset` (`:574-581`). Im Block-Design stammen beide aus `peripheral_aresetn` (`T/scripts/create_bd.tcl:330-332`, `:348-350`), sie lösen sich aber um zwei Takte versetzt.

### 3.5 AD9361-Adapter: `tetra_ad9361_axis_adapter.v`

Trotz des Namens ist das **kein** AXI-Stream-Adapter, sondern ein dünner Umsetzer der Fabric-Ports des ADI-IP `axi_ad9361` auf interne Strobe-Signale.

RX:

- `clk_lvds = l_clk` (`T/rtl/tetra_ad9361_axis_adapter.v:140`).
- `rx_i_lvds = adc_data_i0`, `rx_q_lvds = adc_data_q0`, `rx_valid_lvds = adc_valid_i0`, rein kombinatorisch (`:141-143`).
- `adc_valid_q0`, `adc_enable_*` werden ignoriert (`:148`).

TX:

- `dac_data_i0/q0` sind Register, die bei `tx_valid_lvds` übernehmen und sonst halten (`:167-182`).
- `dac_valid_*`/`dac_enable_*` des IP werden ignoriert (`:187`). Die TX-Kette erzeugt ihr eigenes Raster: ein 7-Bit-Zähler in `clk_lvds`, Ausgabe jeden zweiten Takt (`T/rtl/tx/tetra_tx_frontend.v:156-162`, `:307`, `:438-439`). Dem liegt die feste Annahme `clk_lvds = 9,216 MHz = 2 × 4,608 MHz` zugrunde (`T/rtl/tx/tetra_tx_frontend.v:12-15`).

Im Top zusätzlich: `adc_dovf = 0`, `dac_dunf = 0` (`T/rtl/tetra_zynq_top.v:276-277`).

**Taktdomäne der IP-Ports (im Ursprungsdokument falsch vorausgesetzt):** Der `axi_ad9361` hat einen Taktausgang `l_clk` und einen Takteingang `clk` (`ADI/axi_ad9361.v:129-130`). `l_clk` taktet nur die LVDS-Erfassung; die Übergabe an den Rest des IP geschieht mit `always @(posedge clk)` (`ADI/xilinx/axi_ad9361_lvds_if.v:288-292`), und RX- wie TX-Kern laufen mit `clk` (`ADI/axi_ad9361.v:610`, `:681`). **Alle Fabric-Ports `adc_valid_*`, `adc_data_*`, `dac_valid_*`, `dac_data_*` sind also `clk`-synchron, nicht `l_clk`-synchron.** Der Übergang `l_clk`→`clk` im IP hat keinen Synchronisierer; er setzt voraus, dass `clk` derselbe Takt ist. openwifi verbindet deshalb `l_clk` direkt mit `clk` (`OW/boards/libresdr/src/system.bd:5894-5895`). Das TETRA-Block-Design legt `clk` an FCLK0 (`T/scripts/create_bd.tcl:297`) und führt `l_clk` nur in den eigenen Top (`:359-361`). Folge: Erfassung und Datenpfad des IP laufen in zwei unabhängigen Takten, und der TETRA-Adapter behandelt `clk`-synchrone Daten als `l_clk`-synchron. Das ist ein Entwurfsfehler, der ohne Hardware und ohne Integrationstest unbemerkt blieb.

Was der ADI-IP tatsächlich liefert (Quelle: ADI-Bibliothek, nur lesend):

- `adc_valid` ist kein Dauersignal. Es wird aus dem RX_FRAME-Muster erzeugt: im 2R2T-Modus (RX_FRAME zwei Takte high, zwei Takte low) einmal je vier `l_clk`-Takte, im 1R1T-Modus einmal je zwei `l_clk`-Takte (`ADI/xilinx/axi_ad9361_lvds_if.v:228-248`).
- Bitlage RX: Kanal I0 erhält `adc_data[11:0]`, Kanal Q0 `adc_data[23:12]` (`ADI/axi_ad9361_rx.v:203-204`, `:240-241`); in der LVDS-Stufe ist `[11:0] = {rx_data_0, rx_data_0_s}` und `[23:12] = {rx_data_1, rx_data_1_s}`, jeweils obere sechs Bit aus dem Vortakt, untere sechs aus dem aktuellen Takt (`ADI/xilinx/axi_ad9361_lvds_if.v:232-233`, `:243-244`).
- RX-Kette je Kanal: `ad_datafmt` (12→16 Bit) → `ad_dcfilter` → `ad_iqcor` (`ADI/axi_ad9361_rx_channel.v:144-181`). Jede Stufe ist registriert, wenn sie nicht per Parameter abgeschaltet ist (`ADIL/common/ad_datafmt.v:76-82`, `:103-106`); `adc_valid_i0` ist deshalb gegenüber dem Roh-Valid um mehrere `clk`-Takte verzögert. Die genaue Taktzahl wurde nicht ausgezählt: **OFFEN**.
- Vorzeichenerweiterung 12→16 Bit ist **nicht fest verdrahtet**, sondern hängt an zwei Registerbits: Die Bits `[15:12]` sind nur dann Kopien des Vorzeichens, wenn `dfmt_enable` und `dfmt_se` gesetzt sind, sonst 0 (`ADIL/common/ad_datafmt.v:94-96`). Beide sind nach Reset 0 (`ADIL/common/up_adc_channel.v:115-117`, `:252-254`) und werden über Bit 4 und Bit 6 des Kanal-Steuerregisters gesetzt (`:257-259`). Ohne Treiber, der das setzt, liefert der Port vorzeichenlose 12-Bit-Werte in 16 Bit.
- `dac_valid` erzeugt der IP selbst aus einem Ratenzähler (`ADI/axi_ad9361_tx.v:174-184`, `:194-200`); der Kanal übernimmt DMA-Daten als `dma_data[15:4]`, also die oberen 12 Bit des 16-Bit-Worts (`ADI/axi_ad9361_tx_channel.v:284`).
- Die Fabric-Daten erreichen den DAC **nur bei Datenquelle 2**: Der Mux wählt `dma_data` für `dac_data_sel == 4'h2`, sonst DDS, Muster oder Null (`ADI/axi_ad9361_tx_channel.v:280-287`). Das Auswahlregister ist nach Reset 0 (`ADIL/common/up_dac_channel.v:116`), ebenso der Ratenwert (`ADIL/common/up_dac_common.v:144`, `:212`). Ein Design ohne Treiber, der diese Register beschreibt, sendet die eigenen Samples nicht.
- Das TETRA-Block-Design konfiguriert `MODE_1R1T = 0`, `MIMO_ENABLE = 1` (2R2T), `CMOS_OR_LVDS_N = 0`, `TDD_DISABLE = 1`, `DAC_DDS_DISABLE = 1`, `ADC_INIT_DELAY = 30` (`T/scripts/create_bd.tcl:190-206`). Die openwifi-LibreSDR-Referenz hat für diese Parameter dieselben Werte (`OW/boards/libresdr/src/system.bd:1479-1516`). Kanal 1 (`*_i1`/`*_q1`) bleibt im TETRA-Design unbeschaltet (`T/scripts/create_bd.tcl:363-385`).

Konsequenzen für HNAP:

- RX: `adc_valid_i0` als Sample-Enable ist richtig und kann so bleiben. Alle Zeitangaben „in Samples“ müssen an diesem Strobe zählen, nicht an Takten.
- Takt: Im HNAP-Block-Design `l_clk` mit `clk` verbinden wie in openwifi und die eigene Logik an diesem Takt betreiben. Nicht das TETRA-Schema übernehmen.
- Register: Die HNAP-Software (oder der Linux-Treiber) muss Vorzeichenerweiterung, DAC-Datenquelle 2 und den DAC-Ratenwert setzen. Wer das tut und mit welchen Werten: **OFFEN**.
- TX: Das Halte-Register mit eigenem Raster ist für HNAP ungeeignet. Die TX-Kette muss von `dac_valid_i0` gezogen werden (ein Sample pro `dac_valid`), sonst ist die Sample-Position relativ zum RX-Raster nicht definiert.
- Wertebereich: Die HNAP-Referenz skaliert TX mit `(int16_t)(8196.0*…)` (`H/src/platform/pluto.c:219-220`, der Faktor ist tatsächlich 8196, nicht 8192) und RX mit `/2048.0` (`H/src/platform/pluto.c:264`). Die beiden Richtungen sind **nicht symmetrisch**: RX bildet den 12-Bit-Vollausschlag auf ±1,0 ab; TX bildet ±1,0 auf ±8196 im 16-Bit-Wort ab, das sind nach `dma_data[15:4]` etwa ±512 von ±2047, der DAC-Vollausschlag liegt also bei etwa ±4,0. Dazu passt die Übersteuerungswarnung ab Betrag 4 (`H/src/platform/pluto.c:223-225`). Zwei Details für die Bitgenauigkeit: Der C-Cast `(int16_t)` schneidet zur Null hin ab (nicht `floor`), und `8196 × 4 = 32784` liegt über 32767, Werte ab etwa 3,998 laufen also schon vor der Warnschwelle über. Auf dem Pluto liegt zwischen diesem 16-Bit-Wort und `dma_data` noch das Interpolationsfilter des dortigen HDL-Designs; dessen Verstärkung ist hier nicht belegt: **OFFEN**.
- Die Aussage im TETRA-Adapter, der IP erweitere RX immer vorzeichenrichtig von 12 auf 16 Bit (`T/rtl/tetra_ad9361_axis_adapter.v:137`), ist falsch; siehe oben (registerabhängig).
- Rate: HNAP arbeitet mit 256 kS/s (`H/src/phy/phy_config.h:38`); der AD9361 wird auf das Achtfache gestellt (`H/src/platform/pluto.c:193`), die Streaming-Kanäle auf die einfache Rate (`H/src/platform/pluto.c:363-364`), und das AD9361-FIR ist eingeschaltet (`H/src/platform/pluto.c:335-341`). Die ×8-Dezimation/-Interpolation dazwischen leistet auf dem Pluto das dortige HDL-Design. Welche Filter das genau sind und ob sie bitgenau nachzubilden sind: **OFFEN**, im TETRA-Repo gibt es dazu nichts Verwendbares (dort CIC R=64 + RRC, `T/rtl/rx/tetra_rx_frontend.v:10-11`).

### 3.6 Eigenes LVDS-Interface: `tetra_ad9361_interface.v`

Vollständige eigene LVDS-DDR-Anbindung mit `IBUFDS`/`BUFG`/`IDDR`/`ODDR`/`OBUFDS` (`T/rtl/tetra_ad9361_interface.v:163-253`, `:278-388`, `:570-771`). Sie ist nicht Teil des Builds (`T/scripts/vivado_build.tcl:90-91`), hat keine IDELAY-Kalibrierung und nimmt 1R1T-Rahmung an (`:9-20`). Für HNAP nicht verwenden; der ADI-IP ist die auf LibreSDR erprobte Lösung.

### 3.7 Slot-/Frame-Zähler: `tetra_frame_counter.v`

- Zählt Timeslot 0–3, Frame 1–18, Multiframe 1–60, Hyperframe 16 Bit (`T/rtl/rx/tetra_frame_counter.v:95-152`).
- Fortschaltung über einen **Ereignispuls** `slot_pulse`, der aus dem Burst-Demultiplexer kommt (`T/rtl/rx/tetra_rx_chain.v:220`), nicht über einen Sample-Zähler.
- Bei Verlust der Synchronisation werden alle Zähler zurückgesetzt (`:98-99`, `:112-113`).
- Kaskade über kombinatorische Flankensignale mit den Werten vor der Aktualisierung (`:78-80`); Vorausberechnung des nächsten Frame-Werts für ein Flag (`:85-87`, `:165-166`).
- Die TX-Seite hat keinen eigenen Zähler; sie hängt am RX-Slotpuls (`T/rtl/tetra_zynq_top.v:532-534`).

Für HNAP ist nur das Kaskadenmuster brauchbar. HNAP braucht einen frei laufenden Zähler auf Sample-Ebene: Subframe = 64 OFDM-Symbole, Frame = 8 Subframes, UL um 34 Symbole gegen DL versetzt (`H/src/phy/phy_config.h:45-49`), bei NFFT 64 und CP 4 (`H/src/phy/phy_config.h:36-37`). Der Zähler muss weiterlaufen, wenn die Synchronisation kurz verloren geht, und per Offset nachgeführt werden.

Aus diesen Konstanten gerechnet (unter der Annahme, dass jedes der 64 Symbole genau NFFT + CP Samples lang ist; diese Annahme ist in diesem Dokument nicht am PHY-Code belegt und in den PHY-Dokumenten zu prüfen): 68 Samples je Symbol, 4352 Samples je Subframe (17 ms bei 256 kS/s), 34 816 Samples je Frame (136 ms), UL-Versatz 34 × 68 = 2312 Samples. Zählerbreiten: Sample im Symbol 7 Bit, Symbol im Subframe 6 Bit, Subframe im Frame 3 Bit.

### 3.8 Top-Struktur: `tetra_zynq_top.v` und `tetra_system_top.v`

Zweistufig:

1. `tetra_zynq_top` ist das eigene PL-Design und wird als Modulreferenz ins Block-Design gesetzt (`T/scripts/create_bd.tcl:270-271`). Dafür tragen die Ports `X_INTERFACE_INFO`/`X_INTERFACE_PARAMETER`: Takt/Reset (`T/rtl/tetra_zynq_top.v:76-81`), AXI-Lite `s_axi` mit `ASSOCIATED_BUSIF` (`:117-160`), AXI-Stream `m_axis` (`:165-174`). Vor dem Anlegen wird `ips.enableInterfaceArrayInference` abgeschaltet, damit ADI-Interface-Definitionen nicht auf die Portnamen greifen (`T/scripts/create_bd.tcl:266-270`).
2. `tetra_system_top` ist der physische Top mit allen Pins und instanziiert den generierten Wrapper (`T/rtl/tetra_system_top.v:243-307`). Dort liegen die IOBUFs für die AD9361-GPIOs (`:184-231`), LEDs an `gpio_o[20]`/`[22]` (`:146-147`), `enable`/`txnrx` an `gpio_o[47]`/`[48]` (`:154-155`).

Auffälligkeiten:

- `m_axis` hat keinen zugeordneten Takt: `i_clk` trägt nur `ASSOCIATED_RESET`, kein `ASSOCIATED_BUSIF m_axis` (`T/rtl/tetra_zynq_top.v:77`). `l_clk` hat gar kein Takt-Attribut (`:90`). Ob `validate_bd_design` das durchlässt: **OFFEN**, das Block-Design wurde nie gebaut.
- Abweichung von der openwifi-Referenz bei `enable`/`txnrx`: Dort kommen die Pins aus dem Wrapper, also vom `axi_ad9361` (`OW/boards/libresdr/src/system_top.v:154`, `:191`), und `gpio_o[47]`/`[48]` gehen als `up_enable`/`up_txnrx` in den IP (`:192-193`). Im TETRA-Top werden die Pins direkt von den GPIOs getrieben (`T/rtl/tetra_system_top.v:154-155`), die Ausgänge `enable`/`txnrx` des IP werden im Block-Design nicht herausgeführt (`T/scripts/create_bd.tcl:538-544`). Für FDD mit dauerhaft aktivem Chip funktional vermutlich gleich, aber ungetestet.
- `gpio_i[48:47]` hat im TETRA-Top keinen Treiber (`T/rtl/tetra_system_top.v:161-163`); openwifi schleift dort `gpio_o[48:47]` zurück (`OW/boards/libresdr/src/system_top.v:123`).
- Der BD-Port `gpio_status` wird angelegt und nirgends verbunden (`T/scripts/create_bd.tcl:520-523`), im Top aber an den Wrapper gelegt (`T/rtl/tetra_system_top.v:302`).
- Der openwifi-Top hat zusätzliche Board-Ports, die im TETRA-Top fehlen: `gpio_clksel`, `clkin_40m_fpga`, `pps_in`, `clkin_10m`, `dac_sync`, `dac_sclk`, `dac_din` (`OW/boards/libresdr/src/system_top.v:84`, `:97-105`; Pins `OW/boards/libresdr/src/system.xdc:123-128`; für `gpio_clksel` enthält die openwifi-XDC keine Pin-Zuweisung).
- ILA-Sonden als registrierte `mark_debug`-Signale mit Domänen-Suffix `_lvds`/`_sys` (`T/rtl/tetra_zynq_top.v:834-865`).

---

## 4. Block-Design und Build per Tcl

### 4.1 `scripts/create_bd.tcl`

Voraussetzung: geöffnetes Projekt mit bereits hinzugefügten RTL-Quellen (`T/scripts/create_bd.tcl:10-14`). Design-Name `tetra_system` (`:103`).

Zellen:

| Zelle | IP | Konfiguration | Beleg |
|---|---|---|---|
| `sys_ps7` | `processing_system7:5.5` | siehe unten | `:114-157` |
| `sys_rstgen` | `proc_sys_reset:5.0` | je 1 Reset-Ausgang | `:164-172` |
| `axi_ad9361_0` | `analog.com:user:axi_ad9361:1.0` | LVDS, 2R2T, FDD, DDS aus | `:188-206` |
| `axi_dma_0` | `axi_dma:7.1` | SG, nur S2MM, 32 Bit | `:217-229` |
| `axi_ic_ctrl` | `axi_interconnect:2.1` | 1 Slave-Port, 3 Master-Ports | `:240-244` |
| `axi_ic_hp0` | `axi_interconnect:2.1` | 2 Slave-Ports, 1 Master-Port | `:252-256` |
| `tetra_zynq_top_0` | Modulreferenz | | `:271` |
| `xlconcat_irq` | `xlconcat:2.1` | 2 Eingänge | `:281-282` |

PS7-Einstellungen (`:116-157`): GP0-Master, HP0-Slave mit 64 Bit, Fabric-Interrupt, FCLK0 = 100 MHz, FCLK1 = 200 MHz (Referenz für IDELAYCTRL des ADI-IP, `:313-316`), SPI0 und I2C0 über EMIO, UART0 auf MIO 14–15, ENET0 auf MIO 16–27 mit MDIO 52–53, SD0 auf MIO 40–45, 64 Bit EMIO-GPIO, DDR 534 MHz mit Board-Delays.

Abgleich mit der openwifi-LibreSDR-Referenz `OW/boards/libresdr/src/system.bd`:

| Parameter | TETRA `create_bd.tcl` | openwifi `system.bd` |
|---|---|---|
| UART0 MIO 14..15 | gesetzt (`:134-135`) | gleich (`:1209-1213`) |
| ENET0 MIO 16..27, MDIO 52..53 | gesetzt (`:136-139`) | gleich (`:513-526`) |
| SD0 MIO 40..45 | gesetzt (`:140-141`) | gleich (`:1173-1177`) |
| FCLK0/FCLK1 | 100/200 (`:123-124`) | 100.0/200.0 (`:615-619`) |
| DDR-Frequenz, Board-Delay 0, DQS-Delay 0 | 534.0 / 0.241 / 0.048 (`:148-153`) | gleich (`:1254`, `:1227`, `:1242`) |
| `PCW_CRYSTAL_PERIPHERAL_FREQMHZ` | **nicht gesetzt** | `50.0000` (`:498-499`) |
| `PCW_UIPARAM_DDR_PARTNO` | **nicht gesetzt** | `MT41K256M16 RE-125` (`:1257-1258`) |
| `PCW_QSPI_PERIPHERAL_ENABLE` | **nicht gesetzt** | `1` (`:1155-1156`) |
| `PCW_PRESET_BANK1_VOLTAGE` | **nicht gesetzt** | `LVCMOS 1.8V` (`:1137-1138`) |
| AXI-Slave zum DDR | HP0 (`:118`) | HP3 und ACP (`:1296-1297`, `:1287-1288`) |
| GP-Master | nur GP0 (`:117`) | zusätzlich GP1 (`:1284-1285`) |
| I2C | PS-I2C0 über EMIO (`:132-133`) | AXI-IIC `axi_iic_main` bei `0x41600000` (`:5506`, `:6419-6421`) |
| `PCW_PACKAGE_NAME` | nicht gesetzt (folgt dem Projekt-Bauteil) | `clg400` (`:1131-1132`) |
| Takteingang `clk` des `axi_ad9361` | FCLK0 (`:297`) — **falsch**, siehe 3.5 | `l_clk` (`:5894-5895`) |

Die vier fehlenden Parameter sind kritisch: Ohne Quarzfrequenz rechnet Vivado alle PS-Takte (FCLK, UART-Baudrate, DDR) mit dem Vorgabewert statt mit 50 MHz. Das TETRA-Preset ist deshalb so voraussichtlich nicht lauffähig (nie gebaut, nie getestet). Für HNAP ist das PS7-Preset aus der openwifi-`system.bd` zu übernehmen, nicht aus dem TETRA-Skript.

Takte und Resets: Alles außer `l_clk` und `delay_clk` hängt an FCLK0 (`:291-311`), auch der Datenpfad-Takt `clk` des `axi_ad9361` (`:297`, Fehler laut 3.5); `peripheral_aresetn` geht an alle Peripherie-Resets und an `i_arst_n` (`:330-350`), `interconnect_aresetn` an die Interconnects (`:343-346`).

Datenpfade: `l_clk` und alle ADC/DAC-Signale von Kanal 0 einzeln verdrahtet (`:359-385`); GP0 → `axi_ic_ctrl` → `s_axi`, DMA-Lite, AD9361 (`:398-415`); `m_axis` → `S_AXIS_S2MM` (`:423-425`); `M_AXI_S2MM` und `M_AXI_SG` → `axi_ic_hp0` → HP0 (`:434-446`).

Interrupts: `IRQ_F2P[0]` = `axi_dma_0/s2mm_introut`, `IRQ_F2P[1]` = `tetra_zynq_top_0/o_irq` (`:455-467`). Die zugehörigen GIC-Nummern stehen nirgends im Repo: **OFFEN** (aus Zynq-TRM bzw. Device-Tree zu bestimmen).

Adresskarte (`:559-598`):

| Segment | Offset | Größe |
|---|---|---|
| `tetra_zynq_top_0/s_axi/reg0` | `0x43C0_0000` | 64 K |
| `axi_dma_0/S_AXI_LITE/Reg` | `0x4040_0000` | 64 K |
| `axi_ad9361_0/s_axi` | `0x7902_0000` | 64 K |
| HP0-DDR aus Sicht von `Data_S2MM` und `Data_SG` | `0x0000_0000` | 1 G |

`0x7902_0000` für den AD9361 stimmt mit der openwifi-Referenz überein (`OW/boards/libresdr/src/system.bd:6414-6416`); das ist wichtig, weil der Linux-Treiber des AD9361-Kerns diese Adresse aus dem Device-Tree erwartet. Die openwifi-eigenen Blöcke liegen dort unter GP1 ab `0x83C0_0000`, die DMAs bei `0x8040_0000`/`0x8041_0000` (`OW/…/system.bd:6404-6451`).

Externe Ports: DDR/FIXED_IO per Automation (`:476-477`), LVDS-Pins einzeln (`:484-498`), SPI0 und IIC0 als Interfaces (`:501-507`), GPIO I/O/T (`:510-517`), optionale TDD-Sync-Ports (`:526-536`), `up_enable`/`up_txnrx` (`:541-544`), optional `locked` (`:547-551`).

Abschluss: `validate_bd_design`, `generate_target all`, `make_wrapper`, Top auf `tetra_system_top` (`:605-624`).

Ungereimtheit: Der Wrapper bekommt laut `tetra_system_top.v` Portnamen mit Suffix `_0` (`rx_clk_in_p_0`, `SPI_0_0_sck_io`, `T/rtl/tetra_system_top.v:275-294`). Ob Vivado genau diese Namen erzeugt, wurde nie geprüft: **OFFEN**.

### 4.2 `scripts/vivado_build.tcl`

Ablauf: Projekt anlegen (`:67`), XPM-Bibliotheken aktivieren (`:74`), RTL-Quellen als explizite Liste (`:83-135`), XDC (`:138`), `create_bd.tcl` einbinden (`:155`), BD auf globale Synthese stellen (`SYNTH_CHECKPOINT_MODE None`, `:169-170`), `synth_design` (`:173-177`), `opt_design` (`:191`), ILA-Einbau (`:205-283`), Platzierung/Verdrahtung mit `AggressiveExplore` (`:285-288`), Berichte inklusive `report_clock_interaction` und `report_cdc` (`:293-297`), WNS-Prüfung nur als Warnung (`:300-306`), Bitstream und `.ltx` (`:320-321`).

Bausteine mit Wiederverwendungswert:

- ILA-Einbau im Non-Project-Flow: Netze nach Namenssuffix auf Taktdomänen verteilen (`:219-228`), Taktnetz über eine bekannte Sondenzelle finden (`:233-239`), `create_debug_core`/`connect_debug_port` in einer Hilfsprozedur (`:247-274`), `implement_debug_core` (`:279`).
- Berichte-Satz (`:293-297`).

Mängel:

- `PART` ist `xc7z020clg400-1` (`:38`), Dateikopf und README sagen etwas anderes (5.1).
- Das Skript mischt Projekt-Flow (`create_project`, `add_files`) mit Non-Project-Befehlen (`synth_design`, `opt_design`, `write_checkpoint`). Zwischendurch wird ein Checkpoint neu geöffnet (`:207-211`).
- Timing-Verletzung bricht den Build nicht ab (`:301-303`).
- `run_build.sh` schreibt per `tee` nach `build/vivado_build.log`, bevor `build/` existiert (`T/scripts/run_build.sh:4`), und setzt den ADI-Pfad fest auf `/home/kevin/openwifi/openwifi-hw/adi-hdl/library` (`:3`).

### 4.3 `scripts/program_fpga.tcl`

JTAG-Programmierung über `hw_server` auf `localhost:3121`, Gerät `xc7z020_0`, optional mit `.ltx` (`T/scripts/program_fpga.tcl:24-39`). Unverändert brauchbar, nur Dateinamen anpassen.

---

## 5. Constraints: `constraints/libresdr_tetra.xdc`

### 5.1 Bauteil und Pins

- Kopf nennt „XC7Z020-CLG484“ (`T/constraints/libresdr_tetra.xdc:4`), ebenso `T/README.md:36`, `T/docs/resource_estimate.md:3` und `T/scripts/vivado_sim.tcl:139`.
- Build-Skripte nennen „CLG400“ und setzen `xc7z020clg400-1` (`T/scripts/create_bd.tcl:4`, `T/scripts/vivado_build.tcl:4`, `:16`, `:38`).
- Die openwifi-LibreSDR-Referenz verwendet durchgehend `xc7z020clg400-1` (`OW/boards/libresdr/openwifi.tcl:108`, `:137`; `OW/boards/libresdr/ip_repo_gen.tcl:72`).
- Die Pin-Zuordnungen sind identisch mit der openwifi-XDC, z. B. `rx_clk_in_p` = N20, `rx_data_in_p[0]` = Y18, `tx_clk_out_p` = N18, `enable` = R18, `txnrx` = P14 (`T/constraints/libresdr_tetra.xdc:26`, `:44`, `:48`, `:74-75` gegen `OW/boards/libresdr/src/system.xdc:76`, `:90`, `:92`, `:68-69`).

- Die openwifi-PS7-Konfiguration nennt das Gehäuse ausdrücklich: `PCW_PACKAGE_NAME = clg400` (`OW/boards/libresdr/src/system.bd:1131-1132`).
- Der XDC-Kommentar „N20 is IO_L14P_T2_SRCC_34“ (`T/constraints/libresdr_tetra.xdc:125`) stimmt mit der CLG400-Pin-Tabelle überein (`/opt/Xilinx/Vivado/2022.2/data/parts/xilinx/zynq/public/ibis/pkg/xc7z020_clg400.pkg:169`).
- Gegenprobe gegen die Hersteller-Pin-Tabellen: Im CLG400 sind alle geprüften Pins I/O (`BSDL/xc7z020_clg400.bsd:618`, `:650`, `:654`, `:656`, `:663`, `:664`, `:666`). Im CLG484 sind sieben in der XDC benutzte Pins **keine** I/O:

| Pin | Verwendung in der XDC | Funktion im CLG484 | Beleg |
|---|---|---|---|
| P19 | `tx_clk_out_n` (`:49`) | `VCCO_34` | `BSDL/xc7z020_clg484.bsd:663` |
| P14 | `txnrx` (`:75`) | `GND` | `BSDL/xc7z020_clg484.bsd:503-507` |
| R14 | `spi_clk` (`:79`) | `VCCINT` | `BSDL/xc7z020_clg484.bsd:659` |
| T11 | `gpio_status[0]` (`:84`) | `PROGRAM_B` | `BSDL/xc7z020_clg484.bsd:515` |
| T14 | `gpio_status[1]` (`:85`) | `INIT_B` | `BSDL/xc7z020_clg484.bsd:511` |
| T10 | `gpio_ctl[0]` (`:94`) | `RSVDVCC3` | `BSDL/xc7z020_clg484.bsd:512` |
| H16 | `clkin_40m_fpga` (nur openwifi, `OW/boards/libresdr/src/system.xdc:127`) | `GND` | `BSDL/xc7z020_clg484.bsd:503-504` |

Schlussfolgerung: Die vorhandenen Pin-Constraints gehören zum CLG400-Gehäuse und können auf einem CLG484 nicht funktionieren. Da es im Material keine andere Pin-Liste für LibreSDR gibt, ist die Projektvorgabe „CLG484“ mit hoher Wahrscheinlichkeit ein Irrtum (übernommen aus README/XDC-Kopf des TETRA-Repos). Die Bestätigung am Gerät (Gehäuseaufdruck oder JTAG-IDCODE plus Schaltplan) steht aus: **OFFEN**. Bis dahin ist `xc7z020clg400-1` der einzige Bauteil-String, zu dem Constraints existieren.

### 5.2 Inhalt

| Abschnitt | Beleg |
|---|---|
| LVDS RX: Takt, Frame, 6 Datenpaare, `LVDS_25`, `DIFF_TERM TRUE` | `:26-45` |
| LVDS TX: Takt, Frame, 6 Datenpaare, `LVDS_25` | `:48-67` |
| `enable`, `txnrx`, SPI (CSN mit Pull-up), `LVCMOS25` | `:74-81` |
| `gpio_status[7:0]`, `gpio_ctl[3:0]`, `gpio_en_agc`, `gpio_sync`, `gpio_resetb` | `:84-106` |
| I2C (`LVCMOS33`, Pull-up), 2 LEDs | `:112-120` |
| `create_clock -name rx_clk -period 4` auf `rx_clk_in_p` | `:128` |
| False-Paths auf die Reset-Synchronisierer | `:136-139` |
| `set_clock_groups -asynchronous` zwischen `rx_clk` und `clk_fpga_0` | `:148-150` |
| False-Paths auf `*sync_locked_r0*`, `*pll_locked_r0*` mit `-quiet` | `:153-154` |
| `CONFIG_VOLTAGE 3.3`, `CFGBVS VCCO` | `:160-161` |

Hinweise:

- Das Muster `*sync_locked_r0*` trifft den tatsächlichen Registernamen `sync_locked_axi_r0` (`T/rtl/tetra_zynq_top.v:571`) nicht; wegen `-quiet` fällt das nicht auf.
- 4 ns Periode (250 MHz) ist aus openwifi übernommen (`OW/boards/libresdr/src/system.xdc:112`) und für HNAP-Raten sehr großzügig, aber unschädlich.
- Die Ports für VCTCXO, PPS, 10 MHz und Trimm-DAC fehlen (3.8).

---

## 6. Simulations- und Vektor-Testflow

### 6.1 Werkzeuge

| Werkzeug | Einsatz im TETRA-Repo | Beleg |
|---|---|---|
| iverilog + vvp | Hauptweg, `-g2001`, ein Testbench + eine RTL-Datei je Lauf | `T/run_sims.py:22`, `T/run_all_tests.sh:42-44` |
| Vivado xsim | Skript vorhanden, je Modul eine Dateiliste | `T/scripts/vivado_sim.tcl:56-126`, `:139`, `:173-176` |
| Verilator | kommt nicht vor | – |

`vivado_sim.tcl` kann mit dem Repo-Stand nicht vollständig funktionieren: Der Parser lehnt mehrere dort gelistete Dateien ab (8.1), `tb_tetra_loopback.v` fehlt, und die Infrastruktur-Module (`axi_lite_regs`, `axi_dma_bridge`, `rx_frontend`, `tx_frontend`) fehlen in der Liste.

### 6.2 Runner

`run_sims.py`:

- Arbeitsverzeichnis fest `/home/kevin/claude-ralph/tetra` (`T/run_sims.py:10`), das Repo liegt aber unter `…/tetra-zynq-phy`. Der Runner läuft im Repo so nicht.
- Je Test: kompilieren mit 60 s Timeout, simulieren mit 120 s Timeout (`:22-42`).
- Bewertung per Textsuche: zuerst ein Muster „N pass M fail“ (`:47-50`), sonst Suche nach „fail tc…“, „fail:“, „fatal“ bzw. „pass“ (`:56-58`). Fehlt beides, gilt Exit-Code 0 als „COMPLETED“ und zählt als Fehlschlag (`:64-65`, `:213-218`).
- Sonderfälle für Arbeitsverzeichnis (`:130-140`) und zusätzliche Modelle (`:143-146`, `:159-162`, `:197-200`).
- Das Skript endet immer mit Exit-Code 0; die Fehlerzahl wird nur gedruckt (`:209-223`). In einer CI wäre ein Fehlschlag unsichtbar.

`run_all_tests.sh`: gleiche Liste in Bash, Ausgabe nach `/tmp` (`T/run_all_tests.sh:39`), Bewertung per `grep` auf FAIL/ERROR/PASS mit Ausnahmen für „FAIL=0“ (`:69-97`). Ein Lauf ohne PASS/FAIL-Marke zählt hier als PASS (`:89-92`), also anders als im Python-Runner.

Folge der Textbewertung: `rx_frontend` galt als PASS, obwohl Sample-Vergleiche fehlschlugen (`T/docs/test_results.md:68-70`); `viterbi_decoder` gilt als PASS trotz `$error`-Meldungen in jedem Testfall (`T/docs/test_results.md:86-97`).

### 6.3 Primitive-Modelle für iverilog

`tb/sim_models/xilinx_prim_sim.v` enthält vereinfachte Modelle für `IBUFDS`, `BUFG`, `IDDR`, `ODDR`, `OBUFDS` (`:21-146`) und ein Verhaltensmodell von `xpm_fifo_async` (`:155-276`). Das FIFO-Modell hat alle Ports des echten XPM-Makros, synchronisiert die Zeiger aber nur mit einem FF und ohne Gray-Kodierung (`:232-233`), `overflow`/`underflow` sind fest 0 (`:245-246`). Die Latenz weicht damit vom echten XPM ab.

### 6.4 Vektorformat

- Generatoren liegen in `tb/vectors/gen_*.py`, nicht in `scripts/`, wie die README behauptet (`T/README.md:127-129`).
- Ausgabe: Textdateien für `$readmemh`, ein Hex-Wort pro Zeile, `//`-Kommentare erlaubt (`T/tb/vectors/gen_pi4dqpsk_vectors.py:162-174`). Erzeugte `.hex`/`.txt` sind per `.gitignore` ausgeschlossen (`T/.gitignore:99-101`); im Repo liegen nur fünf Sätze unter `tb/vectors/sync_detect/`.
- IQ-Packung ist **nicht einheitlich**: `pi4dqpsk_iq_in.hex` hat `[31:16] = Q, [15:0] = I` (`T/tb/vectors/gen_pi4dqpsk_vectors.py:9`, `T/tb/tb_tetra_pi4dqpsk_demod.v:104-105`); `rx_frontend_*.hex` hat `[31:16] = I, [15:0] = Q` (`T/tb/vectors/gen_rx_frontend_vectors.py:27-28`, `T/tb/tb_tetra_rx_frontend.v:200-201`); die Timing-Recovery-Vektoren haben 16-Bit-Wörter abwechselnd I, Q (`T/tb/tb_tetra_timing_recovery.v:181-182`).
- Pfade in `$readmemh` folgen drei verschiedenen Konventionen: `tb/vectors/…` (`T/tb/tb_tetra_timing_recovery.v:296`), `vectors/…` (`T/tb/tb_tetra_pi4dqpsk_demod.v:170`), `../tb/vectors/…` (`T/tb/vectors/README.md:11`). Deshalb die Sonderfälle im Runner.
- Größen der Speicher im Testbench müssen von Hand zum Generator passen; der Generator druckt die nötigen `localparam` aus (`T/tb/vectors/gen_rx_frontend_vectors.py:426-428`). Bei Abweichung meldet iverilog „Not enough words“ (`T/docs/test_results.md:80`).
- Viele Testbenches haben gar keine externen Vektoren, sondern ein Referenzmodell im Testbench selbst (`T/tb/vectors/README.md:49-64`).

### 6.5 Vergleichsmethode

- `rx_frontend`: Toleranz ±32 LSB (`T/tb/tb_tetra_rx_frontend.v:58`, `:241`).
- `timing_recovery`: Toleranz 60 000 bei 16-Bit-Werten (`T/tb/tb_tetra_timing_recovery.v:52`, `:231`), also praktisch keine Prüfung.
- Das Referenzmodell ist jeweils ein eigenes Python-Modell, das nachträglich an die RTL angepasst wurde („Python CIC-Modell korrigiert (RTL-exakte not-blocking-assignment Semantik + 46-Bit-Wrap)“, `T/docs/test_results.md:8`).

### 6.6 Brauchbare Testbench-Bausteine

- AXI-Lite-BFM als Tasks `axi_write(addr, data, strb)` und `axi_read(addr, data)` mit getrenntem AW/W-Handshake (`T/tb/tb_tetra_axi_lite_regs.v:171-226`), Reset-Task (`:231-258`).
- AXI-Stream-Senke mit Backpressure und Wortsammler (`T/tb/tb_tetra_axi_dma_bridge.v:140` ff., Testfälle `:252-467`).
- Watchdog-Block mit `$fatal` (`T/tb/tb_tetra_axi_lite_regs.v:495`).
- Harte Fehler per `$fatal(1, …)` statt nur `$display` (`T/tb/tb_tetra_axi_dma_bridge.v:270-294`); damit liefert `vvp` einen Exit-Code ungleich 0.

---

## 7. Linux-/Userspace-Anbindung

Im TETRA-Repo existiert **keine** Software. Belegt ist nur die Absicht:

- Zugriff auf die Register über direkte Zeiger auf die physische Adresse, also `/dev/mem`-Stil (`T/docs/register_map.md:77-94`).
- Datenweg PL→PS über Xilinx AXI-DMA mit Scatter-Gather an HP0 (`T/scripts/create_bd.tcl:217-229`, `:434-446`).
- Zwei Interrupts zur PS (`T/scripts/create_bd.tcl:455-467`).

Nicht vorhanden und damit **OFFEN**: Device-Tree, UIO-Knoten, Kernel-Treiber, DMA-Userspace-Schnittstelle, Boot-Dateien (FSBL, `BOOT.BIN`), Bitstream-Ladeweg unter Linux.

Für HNAP relevant: Die Referenz spricht den AD9361 über libiio an (`ad9361-phy`, `cf-ad9361-lpc`, `cf-ad9361-dds-core-lpc`, `H/src/platform/pluto.c:138`, `:147-148`) und schaltet PTT über einen GPIO (`H/src/platform/pluto.c:81-85`). Das TETRA-Block-Design sieht den AD9361-Kern an der dafür üblichen Adresse vor, hat aber keine DMA am ADI-Kern, sodass die IIO-Streaming-Geräte dort nicht funktionieren würden. Ob HNAP auf LibreSDR die AD9361-Konfiguration weiter über `ad9361-phy` (SPI, unabhängig vom Sample-Pfad) macht und nur der Sample-Pfad in die PL wandert, ist eine Architekturentscheidung außerhalb dieses Dokuments.

---

## 8. Fallstricke und Lessons

### 8.1 Code, der in iverilog läuft, aber nicht in Vivado

`xvlog` aus Vivado 2022.2 meldet `ERROR: [VRFC 10-3380] identifier '…' is used before its declaration` für:

| Datei | Zeile | Bezeichner |
|---|---|---|
| `T/rtl/infra/tetra_axi_lite_regs.v` | 174 | `aw_latched_axi` |
| `T/rtl/infra/tetra_axi_dma_bridge.v` | 177 | `next_state_sys` |
| `T/rtl/tetra_zynq_top.v` | 534 | `tx_slot_pulse_sys_w` |
| `T/rtl/rx/tetra_rx_frontend.v` | 549 | `mac_next_sys` |
| `T/rtl/tx/tetra_pi4dqpsk_mod.v` | 85 | `phase_inc_w` |
| `T/rtl/tx/tetra_rrc_filter.v` | 154 | `mac_next_sys` |
| `T/rtl/lmac/tetra_rcpc_encoder.v` | 79 | `flush_cnt_sys` |
| `T/rtl/lmac/tetra_scrambler.v` | 84 | `lfsr_sys` |
| `T/rtl/lmac/tetra_viterbi_decoder.v` | 430 | `tb_surv_bit_w` |

iverilog 12 und Verilator 5.020 beanstanden das nicht. `synth_design` (Vivado 2022.2) behandelt es als Warnung `[Synth 8-6901]` und synthetisiert weiter; geprüft an `tetra_axi_dma_bridge.v` (2.3). Für die übrigen acht Dateien wurde die Synthese nicht einzeln gefahren, die Meldungsklasse ist aber dieselbe. Für xsim ist es ein Fehler.

Lesson: Jede HNAP-RTL-Datei muss von Anfang an durch alle drei Parser (iverilog, Verilator-Lint, `xvlog`), nicht nur durch iverilog.

### 8.2 Regel „keine Arrays“ (R3)

Die TETRA-Regeln verbieten Speicher-Arrays; alles liegt in flachen Registern mit variablem Bit-Select. Folgen: Viterbi-Dekoder mit geschätzt ~7800 FF und ~2500 LUT statt BRAM (`T/docs/resource_estimate.md:32`, `:155-161`), Interleaver mit 432 FF und ~500 LUT (`T/rtl/lmac/tetra_interleaver.v:24-26`, `:46-48`), DMA-Brücke mit 448-Bit-Register (`T/rtl/infra/tetra_axi_dma_bridge.v:107`). Für HNAP (FFT-Puffer, Symbolspeicher, Viterbi K=7, Paket-FIFOs) ist das nicht tragbar. Speicher sind als inferierbare RAMs oder XPM-Makros zu schreiben.

### 8.3 Referenzmodell und Toleranzen

Die TETRA-Tests vergleichen gegen selbst geschriebene Python-Modelle mit Toleranz; bei Abweichung wurde das Modell an die RTL angepasst (6.5). Das beweist Selbstkonsistenz, nicht Korrektheit. Mehrere Module tragen Hinweise auf ungeprüfte Konstanten, z. B. „VERIFY against ETSI…“ (`T/docs/resource_estimate.md:123`) und „Verify against tetra-bluestation reference before field deployment“ (`T/rtl/lmac/tetra_interleaver.v:19-22`).

Lesson für HNAP: Vektoren kommen aus der C-Referenz (liquid-dsp/libfec), Vergleich ohne Toleranz, wo die HDL die Festkomma-Arithmetik definiert; wo die Referenz Gleitkomma rechnet, ist die Festkomma-Spezifikation ein eigenes, zuerst zu verifizierendes Artefakt.

### 8.4 Bit- und Wortreihenfolge nicht festgeschrieben

- Der RX-Akkumulator schiebt nach links und fügt bei Bit 0 ein (`T/rtl/tetra_zynq_top.v:431`); das erste dekodierte Bit landet damit nach 216 Schiebeschritten im höchstwertigen Bit (Bit 215). Der Kommentar direkt darüber behauptet das Gegenteil („DMA word 0 bit 0 = first decoded bit“, `:417-418`).
- IQ-Packung in den Vektordateien wechselt zwischen den Modulen (6.4).
- `tetra_burst_mux.v` beschreibt die Slot-Indizierung im selben Kopf zweimal verschieden (`T/rtl/tx/tetra_burst_mux.v:18-19` gegen `:47-49`).

Lesson: Eine einzige, projektweite Festlegung für IQ-Packung, Bitreihenfolge in Wörtern und Wortreihenfolge in Paketen, und ein Test, der genau das prüft.

### 8.5 Dokumentation und Skripte laufen auseinander

Basisadresse dreifach (3.2), Gehäuse zweifach (5.1), Modulzahl 22/23 (2.2), Vektor-Skriptpfad falsch (6.4), Runner-Pfad falsch (6.2), Tabellen in `T/tb/vectors/README.md:18-31` mit Stand „fehlen“ für Vektoren, die `T/docs/test_results.md:113` als vorhanden führt. Ressourcentabelle mit zwei verschiedenen Summen (`T/rtl/tetra_zynq_top.v:53-54` gegen `T/docs/resource_estimate.md:52`) und einer Restrechnung, die nicht zu den eigenen Zahlen passt (`T/docs/resource_estimate.md:166-168`).

Lesson: Adresskarte, Bauteil und Registerliste aus einer Quelle erzeugen (z. B. eine Registerbeschreibung → Verilog-`localparam`, C-Header, Markdown).

### 8.6 Feste Raten im Datenpfad

Der TX-Pfad nimmt `clk_lvds = 9,216 MHz` an und erzeugt daraus sein eigenes Sample-Raster (`T/rtl/tx/tetra_tx_frontend.v:12-15`), der RX-Pfad nimmt 4,608 MS/s an (`T/rtl/rx/tetra_rx_frontend.v:10`). Gleichzeitig konfiguriert das Block-Design 2R2T (`T/scripts/create_bd.tcl:192-194`), bei dem auf ein Sample vier `l_clk`-Takte kommen (3.5). Diese beiden Annahmen passen nicht zusammen; aufgefallen ist es nicht, weil es keinen Integrationstest gibt. Hinzu kommt der falsch angeschlossene IP-Takt `clk` (3.5), durch den die Annahme „`adc_*` ist `l_clk`-synchron“ im TETRA-Design gar nicht gilt.

Lesson: Datenpfad ausschließlich an `adc_valid`/`dac_valid` takten, `l_clk` mit `clk` des IP verbinden und einen Testbench bauen, der den ADI-Port mit realistischem Valid-Muster (jeder 2. oder 4. Takt) treibt.

### 8.7 Unvollständige Integration bleibt unsichtbar

Timing-Recovery ist instanziiert, ihre Ausgänge sind offen (`T/rtl/rx/tetra_rx_chain.v:163-167`); der Viterbi bekommt nur harte Entscheidungen (`T/rtl/lmac/tetra_lmac.v:20-23`); TX sendet nur Leer-Bursts (`T/rtl/tetra_zynq_top.v:546-549`); Steuerbits wirken nicht (3.4 Punkt 5). Alle Modultests bestehen trotzdem.

Lesson: Früh einen Ende-zu-Ende-Testbench (Samples rein → Bytes raus und umgekehrt) gegen die C-Referenz aufsetzen, noch bevor alle Module fertig sind.

### 8.8 PS7-Preset

Siehe 4.1: Quarzfrequenz, DDR-Typ, QSPI und Bank-1-Spannung fehlen. Preset aus der openwifi-Referenz übernehmen.

### 8.9 Textbasierte Testbewertung

Siehe 6.2. Für HNAP: Testbench endet mit `$fatal` bei Fehler, Runner wertet nur den Exit-Code und eine einzige, feste Ergebniszeile.

---

## 9. Wiederverwendungsliste

Legende „Art“: **1:1** = Datei kopieren, nur umbenennen und die genannten Punkte ändern; **Muster** = Aufbau übernehmen, Code neu schreiben; **Nein** = nicht verwenden.

| # | Quelle (TETRA) | Art | Für HNAP als | Nötige Änderungen |
|---|---|---|---|---|
| 1 | `rtl/infra/tetra_clk_reset.v` | 1:1 | `hnap_clk_reset.v` | `clk_sample`-Zweig entfernen (3 Domänen: sys, axi, `l_clk`); Hinweis zu spät anlaufendem `l_clk` beachten (3.1) |
| 2 | `rtl/infra/tetra_axi_lite_regs.v` | 1:1 Automat, Register neu | `hnap_axi_lite_regs.v` | Deklarationen vor Benutzung (`:174`/`:182` usw.); Registersatz für HNAP; `WSTRB` einheitlich auswerten; Adressbereich begrenzen oder größer dekodieren; eine einzige Basisadresse festlegen; Steuerausgänge über definierte CDC in die Datenpfad-Domäne (oder Datenpfad-Register gleich in `clk_sys` halten, da AXI und sys am selben FCLK0 hängen) |
| 3 | `docs/register_map.md` | Muster | `docs/register_map.md` für HNAP | Aus derselben Quelle wie RTL und C-Header erzeugen (8.5) |
| 4 | `rtl/infra/tetra_axi_dma_bridge.v` | Muster | `hnap_axis_rx_packer.v` (PL→PS) | Deklarationsreihenfolge; BRAM-Paket-FIFO statt 448-Bit-Register; Header für HNAP (Subframe-/Slot-Nummer, Länge in Byte, CRC-Status); Backpressure/Überlauf als Statusbit und Zähler; Bitreihenfolge schriftlich festlegen |
| 5 | – (fehlt in TETRA) | neu | `hnap_axis_tx_unpacker.v` (PS→PL, MM2S) | Gegenstück zu #4; in TETRA nur als TODO erwähnt (`T/rtl/tetra_zynq_top.v:43`, `:529`) |
| 6 | `rtl/tetra_zynq_top.v` (Port-Kopf mit `X_INTERFACE_*`, `:76-180`) | Muster | `hnap_zynq_top.v` | `ASSOCIATED_BUSIF` für alle AXI-Stream-Ports ergänzen; Takt-Attribut für `l_clk`; zweiten AXI-Stream-Port (Slave) für TX; Deklarationsreihenfolge (`:534`/`:536`) |
| 7 | `rtl/tetra_zynq_top.v` (CDC-Blöcke `:571-755`) | Muster | `hnap_cdc_bit.v`, `hnap_cdc_pulse.v`, `hnap_cdc_bus.v` als eigene Module | Toggle-Synchronisierer und 2-FF-Bit übernehmen; Mehrbit-Werte per Handshake oder XPM-CDC statt 2-FF auf Binärwerte; XDC-Muster auf die tatsächlichen Registernamen abstimmen |
| 8 | `rtl/tetra_zynq_top.v` (ILA-Sonden `:834-865`) | Muster | Debug-Sonden mit Suffix je Domäne | unverändertes Prinzip |
| 9 | `rtl/tetra_ad9361_axis_adapter.v` | Muster (RX-Teil 1:1) | `hnap_ad9361_adapter.v` | RX: `adc_valid_i0` als Sample-Enable beibehalten. TX: Halte-Register ersetzen durch von `dac_valid_i0` gezogene Ausgabe; Unterlauf als Status; Bitlage 12-in-16 gemäß 3.5 festlegen; Takt ist der IP-Eingang `clk` (= `l_clk` im Block-Design), nicht ein separat geführter `l_clk`; Vorzeichenerweiterung und DAC-Datenquelle sind Registersache (3.5) |
| 10 | `rtl/rx/tetra_rx_frontend.v` (FIFO-Abschnitt `:177-276`) | Muster | Sample-CDC `l_clk`→`clk_sys` | `full`/`overflow` auswerten; Tiefe nach HNAP-Rate; alternativ gesamte PHY in `l_clk` betreiben und nur Pakete kreuzen lassen (Architekturentscheidung, **OFFEN**) |
| 11 | `rtl/tx/tetra_tx_frontend.v` (FIFO-Abschnitt `:90-147`) | Muster | Sample-CDC `clk_sys`→`l_clk` | Lesen an `dac_valid` koppeln statt an eigenen Zähler |
| 12 | `rtl/rx/tetra_frame_counter.v` | Muster (nur Kaskade) | `hnap_frame_timer.v` | Frei laufender Sample-Zähler am Sample-Enable: Sample in Symbol, Symbol in Subframe (64), Subframe in Frame (8), UL-Versatz 34 Symbole; Nachführen per Offset statt Rücksetzen bei Sync-Verlust |
| 13 | `rtl/tetra_system_top.v` | Muster | `hnap_system_top.v` | Gegen `OW/boards/libresdr/src/system_top.v` abgleichen: `enable`/`txnrx` aus dem IP, zusätzliche Board-Ports (VCTCXO, PPS, Trimm-DAC, `gpio_clksel`), SPI-Portform |
| 14 | `rtl/tetra_ad9361_interface.v` | Nein | – | Eigenes LVDS-Interface ohne IDELAY; ADI-IP verwenden |
| 15 | `scripts/create_bd.tcl` | Muster | `scripts/create_bd.tcl` | PS7-Preset vollständig aus openwifi `system.bd` (4.1); Bauteil klären; `axi_ad9361/clk` an `l_clk` statt an FCLK0 (3.5); DMA mit MM2S+S2MM oder zwei DMAs; Adresskarte einmal festlegen; `gpio_status` verbinden oder entfernen; Wrapper-Portnamen nach erstem Lauf prüfen; `enable`/`txnrx` wie openwifi |
| 16 | `scripts/vivado_build.tcl` | Muster | `scripts/vivado_build.tcl` | Einheitlich Non-Project **oder** Projekt-Flow; `PART` aus einer Variablen, die auch XDC/Sim nutzen; Abbruch bei negativem WNS; `report_cdc` auswerten; ILA-Prozedur (`:233-274`) übernehmen |
| 17 | `scripts/run_build.sh` | Muster | `scripts/run_build.sh` | `mkdir -p build` vor `tee`; ADI-Pfad per Variable; Exit-Code von Vivado durchreichen |
| 18 | `scripts/program_fpga.tcl` | 1:1 | `scripts/program_fpga.tcl` | Dateinamen |
| 19 | `scripts/vivado_sim.tcl` | Muster | xsim-Lauf je Modul | Dateilisten aus derselben Quelle wie der iverilog-Runner; Ergebnis über Exit-Code |
| 20 | `constraints/libresdr_tetra.xdc` | 1:1 nach Klärung des Gehäuses | `constraints/libresdr_hnap.xdc` | Nur gültig für CLG400-Pinout wie openwifi, auf CLG484 nicht realisierbar (5.1); fehlende Board-Ports ergänzen; `set_clock_groups` durch gezielte Ausnahmen je CDC-Stelle ersetzen; Zellmuster auf reale Namen abstimmen; `-quiet` entfernen |
| 21 | `run_sims.py` | Muster | `run_sims.py` | Pfade relativ zum Skript; Bewertung über Exit-Code; eigener Exit-Code ungleich 0 bei Fehlschlag; Verilator-Lint und `xvlog`-Parse als eigene Stufen; Timeouts beibehalten |
| 22 | `run_all_tests.sh` | Nein | – | Doppelt zum Python-Runner, abweichende Bewertungslogik |
| 23 | `tb/sim_models/xilinx_prim_sim.v` (`xpm_fifo_async`) | Muster | iverilog-Modell für XPM-FIFO | Nur für Funktionstests; Latenz weicht vom echten XPM ab, taktgenaue Tests in xsim |
| 24 | `tb/tb_tetra_axi_lite_regs.v` (Tasks `:171-258`) | 1:1 | `tb/common/axi_lite_bfm.vh` | In eine Include-Datei auslagern, Adressbreite parametrieren |
| 25 | `tb/tb_tetra_axi_dma_bridge.v` (`:140` ff.) | Muster | `tb/common/axis_sink.vh`, `axis_source.vh` | Quelle für die TX-Richtung ergänzen |
| 26 | `tb/vectors/gen_*.py` + `$readmemh`-Format | Muster (nur Dateiformat) | Vektoren aus der C-Referenz | Generator ist die HNAP-C-Referenz, kein Python-Nachbau; einheitliche IQ-Packung; Längen-Manifest je Datei; Vergleich bitgenau |
| 27 | `tb/vectors/run_all_generators.py` | Muster | Sammel-Lauf der Vektorerzeugung | Rückgabewert auswerten |
| 28 | `rtl/lmac/tetra_viterbi_decoder.v` | Nein (nur Zustandsfolge als Idee) | – | K=5, Rate 1/3, Register statt RAM, parst nicht in Vivado; HNAP-Kodierung kommt aus libfec/liquid und ist dort zu belegen |
| 29 | `rtl/lmac/tetra_crc16.v`, `tetra_scrambler.v`, `tetra_interleaver.v` | Nein (nur bitserielles Strobe-Schnittstellenmuster) | – | Polynome, Initialwerte und Permutation sind TETRA-spezifisch und teils ungeprüft |
| 30 | `rtl/rx/*` und `rtl/tx/*` außer den genannten Abschnitten | Nein | – | π/4-DQPSK-Einträger-PHY, kein Bezug zu OFDM |
| 31 | Coding-Regeln aus den Dateiköpfen (Domänen-Suffix, `default_nettype none`, asynchroner Low-Reset, ein Register je `always`) | Muster | HNAP-Coding-Regeln | R3 (keine Arrays) streichen; „Deklaration vor Benutzung“ aufnehmen |
| 32 | `docs/timing_analysis.md` (CDC-Tabelle `T/docs/timing_analysis.md:24-34`) | Muster | CDC-Register für HNAP | Jede Kreuzung mit Methode, Modul und XDC-Zeile; Status aus `report_cdc` |

Vorbehalt zu allen Zeilen mit Art „1:1“: Das TETRA-Repo hat keine Lizenzdatei (2.4). Solange das nicht geklärt ist, gilt „1:1“ nur als technische Aussage.

---

## 10. Offene Punkte

1. Gehäuse des vorhandenen LibreSDR: Die Pin-Liste ist nur auf CLG400 realisierbar (5.1). Offen ist allein die Bestätigung am Gerät.
2. Erledigt: `synth_design` warnt nur (`[Synth 8-6901]`), `xvlog` bricht ab (8.1).
3. Erzeugt Vivado die Wrapper-Portnamen, die `tetra_system_top.v` erwartet (4.1)? Akzeptiert `validate_bd_design` `m_axis` ohne zugeordneten Takt (3.8)?
4. RX-Datenformat des `axi_ad9361`: Lage der Bits und die Registerabhängigkeit der Vorzeichenerweiterung sind geklärt (3.5). Offen: wer in der HNAP-Zielarchitektur die Register setzt (Format, DAC-Datenquelle, DAC-Rate) und die Latenz der RX-Kette des IP in Takten.
5. ×8-Ratenumsetzung zwischen AD9361 (2,048 MS/s) und HNAP-PHY (256 kS/s): Filtertyp, Koeffizienten, Gruppenlaufzeit; Bezug zu `DL_UL_SHIFT_COMP_BS/UE` (`H/src/phy/phy_config.h:60-66`).
6. 1R1T oder 2R2T für HNAP; bestimmt das Verhältnis `l_clk` zu Sample-Rate.
7. Linux-Seite vollständig: Device-Tree, Treiberwahl für die DMA, Registerzugriff (UIO oder `/dev/mem`), GIC-Nummern der beiden `IRQ_F2P`-Leitungen.
8. Ob die PHY in `clk_sys` (100 MHz, Strobe-Betrieb wie in TETRA) oder direkt in `l_clk` laufen soll.
9. `enable`/`txnrx`: direkte GPIO-Steuerung wie im TETRA-Top oder über den IP wie in openwifi; für HNAP-PTT relevant.
10. Lizenz des TETRA-Repos und Reichweite der AGPLv3 von openwifi-hw auf übernommene Konfigurationswerte (2.4).
11. Länge der OFDM-Symbole in Samples für alle Symboltypen (Annahme in 3.7) und Verstärkung des Pluto-Interpolationsfilters (3.5).

---

## Verifikationsprotokoll

Adversariale Prüfung am 2026-11-23. Jede Aussage wurde gegen die Quelle gelesen; Experimente liegen unter `/home/kevin/claude-ralph/hnap/fpga/scratch/08_verify/`. Das TETRA-Repo und `/home/kevin/openwifi` wurden nur gelesen (`git status --short` im TETRA-Repo danach leer).

### Geprüft und bestätigt

- Vollständig gelesen: `tetra_clk_reset.v`, `tetra_axi_lite_regs.v`, `tetra_axi_dma_bridge.v`, `tetra_zynq_top.v`, `tetra_ad9361_axis_adapter.v`, `tetra_frame_counter.v`, `create_bd.tcl`, `vivado_build.tcl`, `run_build.sh`, `program_fpga.tcl`, `run_sims.py`, `libresdr_tetra.xdc`, openwifi `system.xdc` und `system_top.v`, ADI `axi_ad9361_lvds_if.v` (bis Zeile 420), `axi_ad9361_rx_channel.v`, `ad_datafmt.v`. In Auszügen gelesen (zitierte Stellen und Umgebung): `tetra_rx_chain.v`, `tetra_rx_frontend.v`, `tetra_tx_frontend.v`, `tetra_system_top.v`, `run_all_tests.sh`, `vivado_sim.tcl`, Testbenches, Vektorgeneratoren, `docs/*`, openwifi `system.bd`, ADI `axi_ad9361.v`, `axi_ad9361_rx.v`, `axi_ad9361_tx.v`, `axi_ad9361_tx_channel.v`, `up_adc_channel.v`, `up_dac_channel.v`, `up_dac_common.v`, HNAP `pluto.c` und `phy_config.h`.
- Alle Zeilenangaben der Abschnitte 3.1 bis 3.8, 4.1 bis 4.3, 5.2, 6.2 bis 6.6 und 8 wurden nachgeschlagen und stimmen, soweit unten nicht als korrigiert aufgeführt.
- Registerbank: Adressdekodierung, Handshake-Automat, Reset-Werte, W1C mit Hardware-Vorrang, `WSTRB`-Behandlung.
- DMA-Brücke: Header-Aufbau `{slot, burst_type, 2'b00, len[9:0], frame[15:0]}`, Wortzahl `(len+31)>>5`, `TKEEP`-Tabelle, Bitlage der Nutzdaten, Verlust von `mac_valid` außerhalb IDLE.
- CDC-Muster im Top und ihre Schwächen; XDC-Muster `*sync_locked_r0*` trifft `sync_locked_axi_r0` nicht.
- PS7-Vergleich TETRA gegen openwifi Zeile für Zeile (UART, ENET, SD, FCLK, DDR-Werte, fehlende Quarzfrequenz, DDR-Typ, QSPI, Bank-1-Spannung, HP3/ACP/GP1, AXI-IIC).
- Adresskarte TETRA und openwifi; `0x7902_0000` für den AD9361 in beiden.
- `adc_valid`-Muster des ADI-IP: einmal je vier Takte bei 2R2T, einmal je zwei bei 1R1T; `dma_data[15:4]`.
- HNAP-Werte: 8196, `/2048.0`, `fs_hz*8`, FIR-Freigabe, Gerätenamen, `SUBFRAME_LEN 64`, `FRAME_LEN 8`, `DL_UL_SHIFT 34`, NFFT 64, CP 4, 256 kS/s.
- Experimente: `xvlog` über alle 28 RTL-Dateien ergibt genau die neun Fehler der Tabelle in 8.1 mit denselben Zeilen und Bezeichnern. iverilog-Läufe für `axi_lite_regs` (10/10), `axi_dma_bridge` (7/7), `ad9361_axis_adapter`, `clk_reset`, `frame_counter` bestehen. Verilator-Lint über `tetra_zynq_top` ohne Fehler, Warnungszahlen wie in 2.3.
- Git-Historie: zwei Commits vom 2026-04-05; Submodul `adi-hdl` nicht initialisiert; `libresdr/`, `sw/`, `PROMPT.md`, `tb_tetra_loopback.v` fehlen.

### Korrigiert

| Stelle | Vorher | Jetzt | Beleg |
|---|---|---|---|
| 1 Nr. 3, 2.3 | „9 von 30 RTL-Dateien“ | 9 von 28 | `find rtl -name '*.v'` |
| 2.1 | „20 Generatoren“ | 18 `gen_*.py` plus drei Hilfsskripte | `ls tb/vectors` |
| 2.3 | `tb_tetra_clk_reset` „läuft bis `$finish`“ | meldet PASS mit 15 Prüfungen | Lauf in `scratch/08_verify/iv` |
| 3.2 | „64 Wortregister“ | 64 Wortadressen, 16 belegt | `tetra_axi_lite_regs.v:152-167` |
| 3.4 Nr. 5 | offener Port `irq_enable_axi` als Mangel dargestellt | folgenlos, Maskierung liegt in der Registerbank | `tetra_axi_lite_regs.v:440` |
| 3.5 | Fabric-Ports des ADI-IP stillschweigend als `l_clk`-synchron behandelt | Ports sind `clk`-synchron; TETRA-Block-Design legt `clk` fälschlich an FCLK0 | `ADI/xilinx/axi_ad9361_lvds_if.v:288-292`, `create_bd.tcl:297`, `system.bd:5894-5895` |
| 3.5 | Vorzeichenerweiterung „OFFEN“ | geklärt: registerabhängig, nach Reset aus | `ad_datafmt.v:94-96`, `up_adc_channel.v:115-117` |
| 3.5 | „ergibt die Bitlage“ ohne Zahlen | TX und RX unsymmetrisch (±4,0 gegen ±1,0 Vollausschlag), Cast schneidet zur Null ab, Überlauf ab etwa 3,998 | `pluto.c:219-225`, `:264` |
| 5.1, 1 Nr. 6, 10 Nr. 1 | Gehäusefrage ganz offen | Pin-Liste auf CLG484 nicht realisierbar (sieben Pins sind Versorgung/Konfiguration) | `BSDL/xc7z020_clg484.bsd:503-515`, `:659`, `:663` |
| 8.1, 10 Nr. 2 | Verhalten von `synth_design` „OFFEN“ | nur Warnung `[Synth 8-6901]` | `scratch/08_verify/synth/synth_probe.log:30` |

### Ergänzt

- Lizenzlage (2.4): keine Lizenzdatei im TETRA-Repo; ADI-Bibliothek GPLv2 oder ADI-BSD, nicht Apache-2.0 und nicht BSD-1-Clause; openwifi-hw AGPLv3.
- Zeitverhalten und Bitlagen der Registerbank (3.2); Lage des ersten dekodierten Bits im DMA-Paket (3.3).
- ADI-IP: I/Q-Zuordnung in `adc_data`, RX-Kette mit Registerstufen, DAC-Datenquelle 2 und Reset-Werte der Steuerregister (3.5).
- Weitere CDC- und Reset-Auffälligkeiten (3.4 Nr. 3, 4, 7); fehlender Treiber für `gpio_i[48:47]` (3.8).
- Sample-Zahlen des HNAP-Rahmens als Rechnung aus den Konstanten, mit ausgewiesener Annahme (3.7).
- `run_sims.py` endet immer mit Exit-Code 0 (6.2).

### Weiter offen

1. Gehäuse am Gerät bestätigen (alles Belegte spricht für CLG400).
2. Lizenz des TETRA-Repos; Reichweite der AGPLv3 auf übernommene Konfigurationswerte.
3. Latenz der RX-Kette des ADI-IP in Takten (`ad_datafmt` → `ad_dcfilter` → `ad_iqcor`), nicht ausgezählt.
4. Wer setzt in der HNAP-Zielarchitektur die ADI-Register (Vorzeichenerweiterung, DAC-Datenquelle, DAC-Rate, 1R1T/2R2T).
5. ×8-Ratenumsetzung des Pluto-Designs: Filter, Koeffizienten, Verstärkung, Gruppenlaufzeit.
6. Symbol-Länge in Samples für alle Symboltypen (Annahme hinter den Zahlen in 3.7).
7. Wrapper-Portnamen und `validate_bd_design` des TETRA-Block-Designs: nie gebaut, hier nicht nachgeholt.
8. `synth_design` wurde nur für eine der neun betroffenen Dateien gefahren.
9. GIC-Nummern, Device-Tree, Treiberwahl, Boot-Dateien (Abschnitt 7).
10. Nicht nachgeprüft wurden die TETRA-spezifischen Signalverarbeitungsmodule (RX/TX/LMAC-Inhalte) über die zitierten Stellen hinaus; sie sind für HNAP als „Nein“ eingestuft.
