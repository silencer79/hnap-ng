# AP-41 – Board-Build (ohne Gerät) – Protokoll

Erzeugt von `tb/ap41/ap41_report.py` aus dem Lauf `make -C tb/ap41 recheck` vom 2026-12-04 02:04, Laufzeit 16 s (Vivado-Lauf: 664 s, Exit 0, frisches Projekt, gebaut in Abschnitten ab 2026-12-04 01:53:21: synth 237 s Exit 0, place 185 s Exit 0, impl 183 s Exit 0, bit 59 s Exit 0). Alle Zahlen sind gemessen (Berichte `tb/ap41/build/out/reports/`, Vivado-Mitschrift `tb/ap41/build/vivado_dbg1.log`, Zusammenfassung `tb/ap41/build/summary.json`); erfüllt/nicht erfüllt stammt aus `run_ap41.py`/`ap41_check.py`, nicht aus diesem Skript.

**Gesamtergebnis: alle Kriterien erfüllt** (67 harte Einzelprüfungen, davon 0 nicht erfüllt).

Lieferumfang: `board/hnap_board_top.v` (Stiftebene), `board/hnap_top_bd.v` (Hülle von `hnap_top` mit Schnittstellen-Marken für die Modulreferenz), `board/constraints/libresdr_hnap.xdc`, `board/scripts/create_bd.tcl`, `board/scripts/build_hw.tcl`; Testbench `tb/ap41/{Makefile, run_ap41.py, ap41_check.py, ap41_report.py, tb_ap41_board.v, stub/hnap_system_wrapper.v}`; Abweichungen `docs/abweichungen/ap41.md`. Von AP-42 (`scratch/korrektur/KORREKTURPLAN.md` „## AP-42“) geändert: alle fünf Board-Dateien und `tb/ap41/{tb_ap41_board.v, run_ap41.py, ap41_report.py}` (Zeilen und Gründe: `docs/abweichungen/ap42.md`).

## 1. Kriterien

| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen (gemessen) |
|---|---|---|---|---|
| K1 | PLAN AP-41 | Vivado 2022.2 im Batch: Bitstrom ohne negativen Slack (Setup und Hold) | erfüllt | ✔ **k1_setup**: WNS 0.115 ns, TNS 0.000 ns, verletzt 0 von 86718<br>✔ **k1_hold**: WHS 0.024 ns, THS 0.000 ns, verletzt 0 von 86654<br>✔ **k1_pulsbreite**: WPWS 0.264 ns, verletzt 0<br>✔ **k1_alle_vorgaben**: im Bericht<br>✔ **k1_rx_clk_periode**: XDC 6.25 ns; Takte: clk_fpga_0 10.000 ns, clk_fpga_1 5.000 ns, rx_clk 6.250 ns<br>✔ **k1_bitstrom**: hnap_libresdr.bit 4045674 B, hnap_libresdr.bit.bin 4045568 B, hnap_libresdr.xsa 316947 B<br>✔ **k1_ergebnis**: result=bit_ok<br>✔ **k1_part**: part=xc7z020clg400-1 |
| K2 | PLAN AP-41 | `report_cdc` ohne kritische Meldung (mit ARCH §4.4: kein pauschales `set_clock_groups`, Ausnahmen nur benannt) | erfüllt | ✔ **k2_cdc_bericht**: 3 Zeilen<br>✔ **k2_cdc_kritisch**: Critical-Zeilen 0; Warning rx_clk->clk_fpga_0 No Common Primary Clock Max Delay Datapath Only: 173 Endpunkte (safe 173, unsafe 0, unknown 0, no ASYNC_REG 0); Warning clk_fpga_0->rx_clk No Common Primary Clock Max Delay Datapath Only: 462 Endpunkte (safe 462, unsafe 0, unknown 0, no ASYNC_REG 0); Info clk_fpga_0->clk_fpga_1 No Common Primary Clock False Path: 1 Endpunkte (safe 1, unsafe 0, unknown 0, no ASYNC_REG 0)<br>✔ **k2_cdc_unsicher**: unsafe+unknown 0<br>✔ **k2_cdc_regeln**: CDC-3 Info x47, CDC-6 Warning x5, CDC-9 Info x3, CDC-15 Warning x532, CDC-17 Warning x12<br>✔ **k2_cdc_jeder_uebergang_benannt**: 599 Endpunkte (Regeltabelle 599), davon hnap_top 56; ohne Ausnahme 0; Ausnahmen: False Path 548, Max Delay Datapath Only 51<br>✔ **k2_ausnahmen_treffer**: 22 Muster wie erwartet (z. B. l_gray_r 24, c_gray_s1_r (24, 24), TX RAMB18E1, RX RAM32M RAMD32 RAMS32)<br>✔ **k2_ausnahmen_wirksam**: 0 Zeilen mit u_top<br>✔ **k2_randbedingungen_treffen**: 0 Meldungen |
| K3 | PLAN AP-41 | `report_utilization` hierarchisch im Protokoll; Abgleich mit ARCH §7 – bei > 60 % LUT Befund | erfüllt | ✔ **k3_util_hier**: 297 Zeilen<br>✔ **d_latches**: Register as Latch 0<br>✔ **k3_lut_anteil**: Slice LUTs 31768 von 53200 = 59.71 % (unter 70 %) |
| K4 | PLAN AP-41 | Nichts unter `/home/kevin/openwifi` geschrieben (Zeitstempelprobe vor/nach) | erfüllt | ✔ **k4_openwifi_unveraendert**: 6937 Eintraege vorher, 6937 nachher, 0 verschieden |
| D | PLAN AP-41 Dateien/[Stufe 1] | Bauinhalt gegen die Quellen: PS7-Werte aus `system.bd:407-1331`, `axi_ad9361`-Parameter, Adressen, Netze, ROM-Dateien als Quellen, Part als Variable | erfüllt | ✔ **d_ps7**: 290 gleich, 4 Abweichungen wie festgelegt (APU 650.000000 MHz, FCLK0 100.000000, FCLK1 200.000000, DDR 525.000000 MHz)<br>✔ **d_ad9361**: 19 gleich<br>✔ **d_adressen**: SEG_axi_ad9361_0_axi_lite 0x79020000 0x00010000; SEG_hnap_top_0_reg0 0x43C00000 0x00040000<br>✔ **d_hnap_dbg**: HNAP_DBG=1 VERSION=0x00060000<br>✔ **d_version**: VERSION=0x00060000 FEATURES=0x1F9B (HNAP_DBG 1, /home/kevin/claude-ralph/hnap/ng/rtl/ng_core.v)<br>✔ **d_summen**: RAMB36/FIFO 67, RAMB18 22, DSPs 59<br>✔ **d_netze**: 13 Netze und 3 AXI-Verbindungen wie verlangt<br>✔ **d_rom_dateien**: 27 Soll-Dateien, gelesen 27, fehlend [], 8-4445: 0<br>✔ **d_rom_nicht_null**: 27 Dateien, 9860 Worte; nur Nullen: -; ohne Eintrag: -<br>✔ **d_blackbox**: blackboxes=0<br>✔ **d_ng_netz**: synth: 65 DSP gesamt, davon 19 im NG-Teil wie Soll; 89 Blockspeicher; Latches 0; Speicher als Flipflops im NG-Teil 0; Rückweg (a): keine Zelle unter u_rx/u_rb, u_ld, u_fft, u_cor, u_div \| impl: 59 DSP gesamt, davon 19 im NG-Teil wie Soll; 89 Blockspeicher; Latches 0; Speicher als Flipflops im NG-Teil 0; Rückweg (a): keine Zelle unter u_rx/u_rb, u_ld, u_fft, u_cor, u_div<br>✔ **d_huelle_ports**: 48 Ports, Unterschiede [] |
| L | Regel 4 | drei Werkzeugstufen für die neuen Verilog-Dateien | erfüllt | ✔ **lint_hnap_top_bd**: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK<br>✔ **lint_hnap_board_top**: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK<br>✔ **lint_tb_ap41_board**: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK |
| B | Regel 3 | Stiftebene `hnap_board_top` gegen die Belegung des openwifi-Tops, RTL-Mutanten erkannt | erfüllt | ✔ **board_tb_ptt1**: AP41_BOARD_RESULT PASS PTT=1 it=4000 errors=0 rc=0<br>✔ **board_tb_ptt0**: AP41_BOARD_RESULT PASS PTT=0 it=4000 errors=0 rc=0<br>✔ **mutant_B1**: PTT=1 scheitert, PTT=0 scheitert<br>✔ **mutant_B2**: PTT=1 scheitert, PTT=0 scheitert<br>✔ **mutant_B3**: PTT=1 scheitert, PTT=0 scheitert<br>✔ **mutant_B4**: PTT=1 scheitert, PTT=0 scheitert<br>✔ **mutant_B5**: PTT=1 scheitert, PTT=0 scheitert<br>✔ **mutant_B6**: PTT=1 scheitert, PTT=0 scheitert<br>✔ **mutant_B7**: PTT=1 scheitert, PTT=0 scheitert |
| G | Regel 3 | Gegenproben: verfälschte Berichte lassen die jeweilige Prüfung scheitern | erfüllt | ✔ **gegenprobe_wns**: gescheitert: ['k1_setup']<br>✔ **gegenprobe_whs**: gescheitert: ['k1_hold']<br>✔ **gegenprobe_cdc**: gescheitert: ['k2_cdc_kritisch']<br>✔ **gegenprobe_cdc_none**: gescheitert: ['k2_cdc_jeder_uebergang_benannt']<br>✔ **gegenprobe_ps7**: gescheitert: ['d_ps7']<br>✔ **gegenprobe_ps7_ddr**: gescheitert: ['d_ps7']<br>✔ **gegenprobe_ad9361**: gescheitert: ['d_ad9361']<br>✔ **gegenprobe_addr**: gescheitert: ['d_adressen']<br>✔ **gegenprobe_net**: gescheitert: ['d_netze']<br>✔ **gegenprobe_rom**: gescheitert: ['d_rom_dateien']<br>✔ **gegenprobe_ow**: gescheitert: ['k4_openwifi_unveraendert']<br>✔ **gegenprobe_hits**: gescheitert: ['k2_ausnahmen_treffer']<br>✔ **gegenprobe_bit**: gescheitert: ['k1_bitstrom']<br>✔ **gegenprobe_clk8**: gescheitert: ['k1_rx_clk_periode']<br>✔ **gegenprobe_rom_null**: gescheitert: ['d_rom_nicht_null']<br>✔ **gegenprobe_ng_dsp**: gescheitert: ['d_ng_netz']<br>✔ **gegenprobe_ng_ffmem**: gescheitert: ['d_ng_netz']<br>✔ **gegenprobe_xdc**: gescheitert: ['k2_randbedingungen_treffen']<br>✔ **gegenprobe_version**: gescheitert: ['d_version']<br>✔ **gegenprobe_summen**: gescheitert: ['d_summen']<br>✔ **gegenprobe_ton_dsp**: gescheitert: ['d_ng_netz']<br>✔ **gegenprobe_rueckweg_a**: gescheitert: ['d_ng_netz'] |
| K0 | Regel 1 | HNAP-Quellbaum unverändert | erfüllt | ✔ **hnap_quellbaum_unveraendert**: rc=0/0, Zeilen vorher 0, nachher 0 |

## 2. Zeitverhalten nach dem Routen

Gesamt: WNS 0.115 ns (TNS 0.000, 0 von 86718 Endpunkten verletzt), WHS 0.024 ns (THS 0.000, 0 von 86654), WPWS 0.264 ns. Vivado: „All user specified timing constraints are met.“

Clock Summary:

```
Clock       Waveform(ns)         Period(ns)      Frequency(MHz)
-----       ------------         ----------      --------------
clk_fpga_0  {0.000 5.000}        10.000          100.000         
clk_fpga_1  {0.000 2.500}        5.000           200.000         
rx_clk      {0.000 3.125}        6.250           160.000
```

Intra Clock Table:

```
Clock             WNS(ns)      TNS(ns)  TNS Failing Endpoints  TNS Total Endpoints      WHS(ns)      THS(ns)  THS Failing Endpoints  THS Total Endpoints     WPWS(ns)     TPWS(ns)  TPWS Failing Endpoints  TPWS Total Endpoints  
-----             -------      -------  ---------------------  -------------------      -------      -------  ---------------------  -------------------     --------     --------  ----------------------  --------------------  
clk_fpga_0          0.115        0.000                      0                80188        0.024        0.000                      0                80188        3.750        0.000                       0                 28150  
clk_fpga_1          3.614        0.000                      0                    4        0.122        0.000                      0                    4        0.264        0.000                       0                     7  
rx_clk              0.611        0.000                      0                 5058        0.094        0.000                      0                 5058        1.875        0.000                       0                  2993
```

Inter Clock Table:

```
From Clock    To Clock          WNS(ns)      TNS(ns)  TNS Failing Endpoints  TNS Total Endpoints      WHS(ns)      THS(ns)  THS Failing Endpoints  THS Total Endpoints  
----------    --------          -------      -------  ---------------------  -------------------      -------      -------  ---------------------  -------------------  
rx_clk        clk_fpga_0          2.698        0.000                      0                   77                                                                        
clk_fpga_0    rx_clk              2.336        0.000                      0                   11
```

Other Path Groups Table:

```
Path Group         From Clock         To Clock               WNS(ns)      TNS(ns)  TNS Failing Endpoints  TNS Total Endpoints      WHS(ns)      THS(ns)  THS Failing Endpoints  THS Total Endpoints  
----------         ----------         --------               -------      -------  ---------------------  -------------------      -------      -------  ---------------------  -------------------  
**async_default**  clk_fpga_0         clk_fpga_0               1.678        0.000                      0                  846        1.973        0.000                      0                  846  
**async_default**  rx_clk             rx_clk                   1.065        0.000                      0                  558        0.370        0.000                      0                  558
```

Takte: `rx_clk` = `create_clock` 6,250 ns (160 MHz; NG ab Stand M2, Bestand 4 ns, Bau M1 16,276 ns, Begründung in `board/constraints/libresdr_hnap.xdc`) auf `rx_clk_in_p` (= `l_clk` der IP), `clk_fpga_0` = FCLK0 10 ns, `clk_fpga_1` = FCLK1 5 ns (IDELAYCTRL). Implementierung: `opt_design`, `place_design -directive Explore`, `phys_opt_design -directive AggressiveExplore`, `route_design -directive Explore` (bei WNS < 0 nach dem Routen zusätzlich `phys_opt_design`); NG: in den Abschnitten synth, place, impl, bit gebaut.

## 3. CDC (`report_cdc`)

```
Severity  Source Clock  Destination Clock  CDC Type                 Exceptions               Endpoints  Safe  Unsafe  Unknown  No ASYNC_REG  
--------  ------------  -----------------  -----------------------  -----------------------  ---------  ----  ------  -------  ------------  
Warning   rx_clk        clk_fpga_0         No Common Primary Clock  Max Delay Datapath Only        173   173       0        0             0  
Warning   clk_fpga_0    rx_clk             No Common Primary Clock  Max Delay Datapath Only        462   462       0        0             0  
Info      clk_fpga_0    clk_fpga_1         No Common Primary Clock  False Path                       1     1       0        0             0
```

Regeln (`report_cdc -details`): CDC-3 (Info) × 47, CDC-6 (Warning) × 5, CDC-9 (Info) × 3, CDC-15 (Warning) × 532, CDC-17 (Warning) × 12.

Ausnahmen je Endpunkt (alle 599 Endpunkte von `report_cdc -details`): False Path 548, Max Delay Datapath Only 51 – jeder Endpunkt trägt eine Ausnahme (Prüfung `k2_cdc_jeder_uebergang_benannt`); die Spalte „Exceptions“ der Zusammenfassung nennt nur eine Ausnahme je Taktpaar. Kein `set_clock_groups`: alle übrigen Pfade zwischen den Takten würden synchron geprüft (so im ersten Entwicklungslauf bei vier Gray-MSB-Pfaden, `docs/abweichungen/ap41.md` §6).

Übergänge in `hnap_top` (ARCH §4.4, Ausnahmen aus `libresdr_hnap.xdc`):

| von | nach | Regel | Ausnahme | Quelle | Ziel | Zeilen |
|---|---|---|---|---|---|---:|
| clk_fpga_0 | rx_clk | CDC-3 Info | False Path | `fr_s_r_reg/C` | `l_rst_sr_reg[]/D` | 1 |
| clk_fpga_0 | rx_clk | CDC-3 Info | Max Delay Datapath Only | `u_afifo_rx/rd_bin_r_reg[]/C` | `u_afifo_rx/rd_gray_w1_r_reg[]/D` | 1 |
| clk_fpga_0 | rx_clk | CDC-3 Info | Max Delay Datapath Only | `u_afifo_tx/wr_bin_r_reg[]/C` | `u_afifo_tx/wr_gray_r1_r_reg[]/D` | 1 |
| clk_fpga_0 | rx_clk | CDC-6 Warning | Max Delay Datapath Only | `u_afifo_rx/rd_gray_r_reg[]/C` | `u_afifo_rx/rd_gray_w1_r_reg[]/D` | 1 |
| clk_fpga_0 | rx_clk | CDC-6 Warning | Max Delay Datapath Only | `u_afifo_tx/wr_gray_r_reg[]/C` | `u_afifo_tx/wr_gray_r1_r_reg[]/D` | 1 |
| rx_clk | clk_fpga_0 | CDC-15 Warning | Max Delay Datapath Only | `l_snap_r_reg[]/C` | `stat_strobe_r_reg[]/D` | 18 |
| rx_clk | clk_fpga_0 | CDC-15 Warning | Max Delay Datapath Only | `u_afifo_rx/mem_reg (RAMD32)/CLK` | `u_afifo_rx/rd_data_reg[]/D` | 24 |
| rx_clk | clk_fpga_0 | CDC-3 Info | False Path | `l_rst_sr_reg[]/C` | `l_ack_sr_reg[]/D` | 1 |
| rx_clk | clk_fpga_0 | CDC-3 Info | False Path | `l_snap_tog_r_reg/C` | `c_snap_sr_reg[]/D` | 1 |
| rx_clk | clk_fpga_0 | CDC-3 Info | False Path | `l_tog_ovf_r_reg/C` | `c_tog_ovf_sr_reg[]/D` | 1 |
| rx_clk | clk_fpga_0 | CDC-3 Info | False Path | `l_tog_unf_r_reg/C` | `c_tog_unf_sr_reg[]/D` | 1 |
| rx_clk | clk_fpga_0 | CDC-3 Info | Max Delay Datapath Only | `u_afifo_rx/wr_bin_r_reg[]/C` | `u_afifo_rx/wr_gray_r1_r_reg[]/D` | 1 |
| rx_clk | clk_fpga_0 | CDC-3 Info | Max Delay Datapath Only | `u_afifo_tx/rd_bin_r_reg[]/C` | `u_afifo_tx/rd_gray_w1_r_reg[]/D` | 1 |
| rx_clk | clk_fpga_0 | CDC-6 Warning | Max Delay Datapath Only | `l_gray_r_reg[]/C` | `c_gray_s1_r_reg[]/D` | 1 |
| rx_clk | clk_fpga_0 | CDC-6 Warning | Max Delay Datapath Only | `u_afifo_rx/wr_gray_r_reg[]/C` | `u_afifo_rx/wr_gray_r1_r_reg[]/D` | 1 |
| rx_clk | clk_fpga_0 | CDC-6 Warning | Max Delay Datapath Only | `u_afifo_tx/rd_gray_r_reg[]/C` | `u_afifo_tx/rd_gray_w1_r_reg[]/D` | 1 |

Die übrigen Endpunkte liegen in `axi_ad9361_0` (up_xfer_cntrl/up_xfer_status/up_clock_mon/ad_rst/up_delay_cntrl) und tragen die `set_false_path`-Ausnahmen der ADI-IP selbst.

Treffer der benannten Ausnahmen (`build/out/reports/cdc_constraint_hits.txt`, nur sequentielle Zellen):

```
u_afifo_rx/wr_gray_r_reg* 4 async_reg=0 FDRE
u_afifo_rx/wr_gray_r1_r_reg* 5 async_reg=5 FDRE
u_afifo_rx/rd_gray_r_reg* 4 async_reg=0 FDRE
u_afifo_rx/rd_gray_w1_r_reg* 5 async_reg=5 FDRE
u_afifo_rx/mem_reg* 32 async_reg=0 RAMD32 RAMS32
u_afifo_rx/rd_data_reg* 24 async_reg=0 FDRE
u_afifo_tx/wr_gray_r_reg* 5 async_reg=0 FDRE
u_afifo_tx/wr_gray_r1_r_reg* 6 async_reg=6 FDRE
u_afifo_tx/rd_gray_r_reg* 5 async_reg=0 FDRE
u_afifo_tx/rd_gray_w1_r_reg* 6 async_reg=6 FDRE
u_afifo_rx/wr_bin_r_reg* 5 async_reg=0 FDRE
u_afifo_rx/rd_bin_r_reg* 5 async_reg=0 FDRE
u_afifo_tx/wr_bin_r_reg* 6 async_reg=0 FDRE
u_afifo_tx/rd_bin_r_reg* 6 async_reg=0 FDRE
l_gray_r_reg* 24 async_reg=0 FDRE
l_cnt_r_reg* 24 async_reg=0 FDRE
c_gray_s1_r_reg* 24 async_reg=24 FDRE
l_snap_r_reg* 18 async_reg=0 FDRE
stat_strobe_r_reg* 18 async_reg=0 FDRE
fr_s_r_reg 1 async_reg=0 FDRE
l_rst_sr_reg* 2 async_reg=2 FDRE
l_ack_sr_reg* 2 async_reg=2 FDRE
l_tog_ovf_r_reg 1 async_reg=0 FDRE
c_tog_ovf_sr_reg* 2 async_reg=2 FDRE
l_tog_unf_r_reg 1 async_reg=0 FDRE
c_tog_unf_sr_reg* 2 async_reg=2 FDRE
l_snap_tog_r_reg 1 async_reg=0 FDRE
c_snap_sr_reg* 2 async_reg=2 FDRE
u_afifo_tx/RAMB 1 RAMB18E1
u_afifo_rx/DMEM 36 RAM32M RAMD32 RAMS32
```

## 4. Auslastung (nach dem Routen)

| Betriebsmittel | belegt | vorhanden | Anteil |
|---|---:|---:|---:|
| Slice LUTs | 31 768 | 53 200 | 59,71 % |
| LUT as Logic | 29 985 | 53 200 | 56,36 % |
| LUT as Memory | 1 783 | 17 400 | 10,25 % |
| Slice Registers | 28 433 | 106 400 | 26,72 % |
| Block RAM Tile | 78 | 140 | 55,71 % |
| RAMB36/FIFO | 67 | 140 | 47,86 % |
| RAMB18 | 22 | 280 | 7,86 % |
| DSPs | 59 | 220 | 26,82 % |
| Bonded IOB | 59 | 125 | 47,20 % |
| BUFGCTRL | 3 | 32 | 9,38 % |

**Abgleich mit ARCH §7:** LUT-Anteil 59.71 % < 60 % – kein Befund nach ARCH §7 („Schwelle für Umbau: > 60 % LUT im ersten vollständigen Synthesebericht“).

Gruppen der Schätztabelle ARCH §7 gegen die gemessenen Instanzen (LUT = „Total LUTs“, Block-RAM in RAMB36-Kacheln = RAMB36 + RAMB18/2; Schätzung / gemessen):

| Gruppe ARCH §7 | Instanzen | LUT | FF | DSP | Block-RAM |
|---|---|---:|---:|---:|---:|
| axi_ad9361 (LVDS, 2R2T) | `axi_ad9361_0` | 2 869 / **2 562** | 6 107 / **5 155** | 20 / **14** | 0 / **0** |
| PS7, Reset, AXI-Interconnect 1->2 | `sys_ps7`, `sys_rstgen`, `axi_ic_ctrl` | 550 / **540** | 700 / **701** | 0 / **0** | 0 / **0** |
| hnap_afifo x2, hnap_rate_rx/tx (+ l_clk-Logik/Messregister von hnap_top) | `(u_top)`, `u_afifo_rx`, `u_afifo_tx`, `u_rate_rx`, `u_rate_tx` | 800 / **961** | 1 100 / **917** | 4 / **4** | 1 / **2** |
| hnap_axil_regs, hnap_irq, TXMEM, USERTAB, hnap_rxq | `u_regs`, `u_rxq` | 1 500 / **2 542** | 2 000 / **2 451** | 0 / **0** | 5 / **5** |
| hnap_timebase, hnap_symtab (x2), hnap_ptt, hnap_tx_ctl, hnap_slotctl (UE + BS) | `u_tb`, `u_strx`, `u_tx/u_symtab`, `u_tx/u_ptt`, `u_tx/u_ctl`, `u_rx/u_sc`, `u_rx/u_sb` (fehlt: ['hnap_top_0/inst/u_top/u_core/u_rx/u_sc', 'hnap_top_0/inst/u_top/u_core/u_rx/u_sb']) | 1 500 / **1 752** | 1 600 / **1 175** | 0 / **0** | 1 / **0,5** |
| TX: Coder, Mapper, hnap_ofdm_tx, ROMs + TX-FFT (halbe Gruppe "hnap_fft64 x2") | `u_tx/u_coder`, `u_tx/u_mapper`, `u_tx/u_ofdm` (fehlt: ['hnap_top_0/inst/u_top/u_core/u_tx/u_mapper']) | 1 550 / **1 257** | 1 800 / **1 154** | 3 / **4** | 2,5 / **3** |
| hnap_ilv_rom | `u_ilv` (fehlt: ['hnap_top_0/inst/u_top/u_core/u_ilv']) | 50 / **0** | 50 / **0** | 0 / **0** | 6 / **0** |
| RX-FFT (halbe Gruppe "hnap_fft64 x2") | `u_rx/u_fft` (fehlt: ['hnap_top_0/inst/u_top/u_core/u_rx/u_fft']) | 450 / **0** | 600 / **0** | 3 / **0** | 0,5 / **0** |
| hnap_rx_ringbuf, hnap_rx_load, hnap_nco, hnap_sync | `u_rx/u_rb`, `u_rx/u_ld`, `u_rx/u_sync` (fehlt: ['hnap_top_0/inst/u_top/u_core/u_rx/u_rb', 'hnap_top_0/inst/u_top/u_core/u_rx/u_ld']) | 1 800 / **2 146** | 2 000 / **1 327** | 5 / **2** | 1 / **0** |
| hnap_cordic, hnap_divu, hnap_chest | `u_rx/u_cor`, `u_rx/u_div`, `u_rx/u_chest` (fehlt: ['hnap_top_0/inst/u_top/u_core/u_rx/u_cor', 'hnap_top_0/inst/u_top/u_core/u_rx/u_div', 'hnap_top_0/inst/u_top/u_core/u_rx/u_chest']) | 1 300 / **0** | 1 400 / **0** | 2 / **0** | 1 / **0** |
| hnap_eq_track, hnap_ctx_ram (hnap_cellfifo steckt im Backend) | `u_rx/u_eq`, `u_rx/u_ctx` (fehlt: ['hnap_top_0/inst/u_top/u_core/u_rx/u_eq']) | 1 500 / **562** | 1 800 / **391** | 5 / **0** | 2 / **2** |
| Backend: hnap_demap_soft, hnap_softbuf, hnap_viterbi27, hnap_descr_crc, CRC, m-Seq. (hnap_rx_backend) | `u_rx/u_be` (fehlt: ['hnap_top_0/inst/u_top/u_core/u_rx/u_be']) | 2 700 / **0** | 2 400 / **0** | 3 / **0** | 8 / **0** |
| Debug: Ringe, hnap_loop, TRACE, FEC-Job (hnap_dbg) | `u_dbg` | 900 / **743** | 1 000 / **723** | 2 / **1** | 18 / **23** |
| Differenz Summe − Gruppen (Hüllen, eigene Logik von `hnap_core`/`hnap_rx_chain`/`hnap_tx_top`, hierarchieübergreifend zusammengelegte LUTs) | – | – / **18 703** | – / **14 439** | – / **34** | – / **42,5** |
| **Summe** | `hnap_board_top` | 17 500 / **31 768** | 22 600 / **28 433** | 47 / **59** | 46 / **78** |

Hierarchische Auslastung (`report_utilization -hierarchical`, Auszug bis `hnap_top`-Ebene 3 und die übrigen Zellen des Block-Designs bis Ebene 5; vollständig in `build/out/reports/impl_utilization_hier.rpt`):

| Instanz | Modul | Total LUTs | Logic LUTs | LUTRAMs | SRLs | FFs | RAMB36 | RAMB18 | DSP Blocks |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| hnap_board_top | (top) | 31768 | 29985 | 1482 | 301 | 28433 | 67 | 22 | 59 |
| &nbsp;&nbsp;(hnap_board_top) | (top) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| &nbsp;&nbsp;i_system_wrapper | hnap_system_wrapper | 31768 | 29985 | 1482 | 301 | 28433 | 67 | 22 | 59 |
| &nbsp;&nbsp;&nbsp;&nbsp;hnap_system_i | hnap_system | 31768 | 29985 | 1482 | 301 | 28433 | 67 | 22 | 59 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;axi_ad9361_0 | hnap_system_axi_ad9361_0_0 | 2562 | 2512 | 0 | 50 | 5155 | 0 | 0 | 14 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;inst | axi_ad9361 | 2562 | 2512 | 0 | 50 | 5155 | 0 | 0 | 14 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(inst) | axi_ad9361 | 0 | 0 | 0 | 0 | 60 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;i_dev_if | axi_ad9361_lvds_if | 68 | 68 | 0 | 0 | 277 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;i_rx | axi_ad9361_rx | 1005 | 988 | 0 | 17 | 2589 | 0 | 0 | 6 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;i_tx | axi_ad9361_tx | 819 | 786 | 0 | 33 | 2076 | 0 | 0 | 8 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;i_up_axi | up_axi | 673 | 673 | 0 | 0 | 153 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;axi_ic_ctrl | hnap_system_axi_ic_ctrl_0 | 518 | 457 | 0 | 61 | 675 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;s00_couplers | s00_couplers_imp_KP378D | 403 | 342 | 0 | 61 | 550 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;auto_pc | hnap_system_auto_pc_0 | 403 | 342 | 0 | 61 | 550 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;xbar | hnap_system_xbar_0 | 115 | 115 | 0 | 0 | 125 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;inst | axi_crossbar_v2_1_28_axi_crossbar | 115 | 115 | 0 | 0 | 125 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;hnap_top_0 | hnap_system_hnap_top_0_0 | 28667 | 26996 | 1482 | 189 | 22577 | 67 | 22 | 45 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(hnap_top_0) | hnap_system_hnap_top_0_0 | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;inst | hnap_top_bd | 28661 | 26990 | 1482 | 189 | 22577 | 67 | 22 | 45 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_top | ng_top | 28661 | 26990 | 1482 | 189 | 22577 | 67 | 22 | 45 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(u_top) | ng_top | 147 | 147 | 0 | 0 | 418 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_afifo_rx | hnap_afifo | 39 | 23 | 16 | 0 | 65 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_afifo_tx | hnap_afifo__parameterized0 | 52 | 52 | 0 | 0 | 49 | 0 | 1 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_core | ng_core | 27371 | 25716 | 1466 | 189 | 21205 | 67 | 14 | 30 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(u_core) | ng_core | 198 | 168 | 30 | 0 | 274 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_dbg | hnap_dbg | 743 | 743 | 0 | 0 | 723 | 22 | 2 | 1 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(u_dbg) | hnap_dbg | 4 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;g_dbg.u_fec | hnap_fec_job | 36 | 36 | 0 | 0 | 38 | 1 | 1 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;g_dbg.u_loop | hnap_loop | 444 | 444 | 0 | 0 | 369 | 4 | 1 | 1 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;g_dbg.u_ring | hnap_dbg_ring | 171 | 171 | 0 | 0 | 243 | 16 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;g_dbg.u_trace | hnap_trace | 88 | 88 | 0 | 0 | 73 | 1 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ldpc_rom | ng_ldpc_rom | 15 | 15 | 0 | 0 | 2 | 2 | 1 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_regs | ng_axil_regs | 2412 | 2412 | 0 | 0 | 2296 | 1 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(u_regs) | ng_axil_regs | 2256 | 2256 | 0 | 0 | 2274 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_err | hnap_irq__parameterized0 | 41 | 41 | 0 | 0 | 8 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_irq | hnap_irq | 40 | 40 | 0 | 0 | 11 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_txmem | hnap_txmem | 76 | 76 | 0 | 0 | 3 | 1 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_rx | ng_rx_chain | 19744 | 18364 | 1216 | 164 | 14369 | 36 | 5 | 20 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(u_rx) | ng_rx_chain | 26 | 26 | 0 | 0 | 217 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ctx | ng_ctx_ram | 562 | 562 | 0 | 0 | 391 | 2 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ngc | ng_rx_ctl | 763 | 631 | 132 | 0 | 603 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ngd | ng_ldpc_dec | 2034 | 1832 | 84 | 118 | 1834 | 28 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ngp | ng_rxq_pack | 421 | 421 | 0 | 0 | 363 | 0 | 1 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ngs | ng_rx_slot | 11117 | 10465 | 610 | 42 | 7117 | 6 | 2 | 17 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ngt | ng_ton_det | 1060 | 922 | 138 | 0 | 731 | 0 | 0 | 1 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ngw | ng_sw_rx | 641 | 577 | 60 | 4 | 625 | 0 | 1 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_nsc | ng_slotctl | 308 | 308 | 0 | 0 | 694 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ntv | ng_tbv | 688 | 624 | 64 | 0 | 467 | 0 | 1 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_sync | hnap_sync | 2146 | 2018 | 128 | 0 | 1327 | 0 | 0 | 2 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_rxq | hnap_rxq | 130 | 130 | 0 | 0 | 155 | 4 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_stell | ng_stell | 15 | 15 | 0 | 0 | 70 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_strx | hnap_symtab | 36 | 36 | 0 | 0 | 15 | 0 | 1 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_tb | hnap_timebase | 1119 | 1119 | 0 | 0 | 786 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_tx | ng_tx_top | 3008 | 2763 | 220 | 25 | 2515 | 2 | 5 | 9 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_coder | ng_tx_coder | 680 | 673 | 0 | 7 | 654 | 0 | 2 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ctl | ng_tx_ctl | 377 | 377 | 0 | 0 | 313 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_lp | ng_txlp | 200 | 156 | 44 | 0 | 156 | 0 | 0 | 1 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ngmap | ng_mapper | 59 | 59 | 0 | 0 | 87 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ngofdm | ng_ofdm_tx | 899 | 810 | 80 | 9 | 744 | 1 | 1 | 4 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ofdm | hnap_ofdm_tx | 577 | 568 | 0 | 9 | 500 | 1 | 2 | 4 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_ptt | hnap_ptt | 65 | 65 | 0 | 0 | 34 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_symtab | hnap_symtab_4 | 155 | 59 | 96 | 0 | 27 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_rate_rx | hnap_rate_rx | 363 | 363 | 0 | 0 | 196 | 0 | 2 | 2 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_rate_tx | hnap_rate_tx | 360 | 360 | 0 | 0 | 189 | 0 | 1 | 2 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_spitze | ng_spitze | 298 | 298 | 0 | 0 | 319 | 0 | 3 | 6 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;u_vorverz | ng_vorverz | 35 | 35 | 0 | 0 | 136 | 0 | 1 | 5 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;sys_ps7 | hnap_system_sys_ps7_0 | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;inst | processing_system7_v5_5_processing_system7 | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;sys_rstgen | hnap_system_sys_rstgen_0 | 16 | 15 | 0 | 1 | 26 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;U0 | proc_sys_reset | 16 | 15 | 0 | 1 | 26 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(U0) | proc_sys_reset | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;EXT_LPF | lpf | 3 | 2 | 0 | 1 | 6 | 0 | 0 | 0 |
| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;SEQ | sequence_psr | 13 | 13 | 0 | 0 | 18 | 0 | 0 | 0 |

### DRC und Methodik (informativ, kein Abnahmekriterium)

`report_drc`: CHECK-3 (Warning, Report rule limit reached) × 1, DPIP-1 (Warning, Input pipelining) × 33, DPOP-1 (Warning, PREG Output pipelining) × 5, DPOP-2 (Warning, MREG Output pipelining) × 12, REQP-1839 (Warning, RAMB36 async control check) × 10, REQP-1840 (Warning, RAMB18 async control check) × 20, AVAL-4 (Advisory, enum_USE_DPORT_FALSE_enum_DREG_ADREG_0_connects_CED_CEAD_RSTD_GND) × 12.

`report_methodology`: TIMING-18 (Warning, Missing input or output delay) × 32, ULMTCS-1 (Warning, Control Sets use limits recommend reduction) × 1.

Einordnung: REQP-1839/1840 – Steuereingänge von Block-RAMs an `hnap_top/rst_sr_reg[1]` (Register mit asynchronem Preset aus `rst_n`; `rst_n` ist hier FCLK0-synchron und wirkt nur beim PS-Reset; Hinweis an AP-40, `docs/abweichungen/ap41.md` §8); CHECK-3 – Berichtsgrenze von 20 Treffern je Regel bei REQP-1840 erreicht; HPDR-1/RPBF-3 – nur im Bau vor AP-42 (je 1 × `gpio_ctl[0]`, mit `PTT_GPIO_CTL0 = 1` nur als Ausgang benutzt); mit der Vorgabe `PTT_GPIO_CTL0 = 0` ist `gpio_ctl[0]` ein echter Tristate-Stift (EMIO 40), im Neubau oben ohne diese Regeln; TIMING-18 × 32 laut `methodology.rpt`: LVDS-Stifte `rx_data_in_n[5:0]`, `rx_data_in_p[5:0]`, `rx_frame_in_n`, `rx_frame_in_p`, `tx_clk_out_n`, `tx_clk_out_p`, `tx_data_out_n[5:0]`, `tx_data_out_p[5:0]`, `tx_frame_out_n`, `tx_frame_out_p`; dazu `enable`, `txnrx` ohne Ein-/Ausgangsverzögerung (wie openwifi/ADI; Abgleich der LVDS-Schnittstelle zur Laufzeit über IDELAY/`dig_tune`, D07 §2.1); DPIP/DPOP/AVAL – DSP-Pipelining-Hinweise.

## 5. Ergebnisdateien

- `tb/ap41/build/out/hnap_libresdr.bit`: 4045674 Byte, SHA-256 `524d4277b215a605`
- `tb/ap41/build/out/hnap_libresdr.bit.bin`: 4045568 Byte, SHA-256 `bd7ab79f974f579f`
- `tb/ap41/build/out/hnap_libresdr.xsa`: 316947 Byte, SHA-256 `bd2edfc617b4c153`
- Der Bitstrom wird nicht eingecheckt; `make -C tb/ap41 all` erzeugt ihn neu (frisches Projekt, kein Zwischenstand). Gleichwertig von Hand: `vivado -mode batch -source board/scripts/build_hw.tcl -tclargs OUT=<dir>` (Vorgabe `board/build`).

## 6. Gegenproben am Prüfer

| Gegenprobe | Verfälschung | erwartet scheitert | tatsächlich gescheitert |
|---|---|---|---|
| wns | negativer Setup-Slack | `k1_setup` | `k1_setup` |
| whs | negativer Hold-Slack | `k1_hold` | `k1_hold` |
| cdc | report_cdc mit Critical-Zeile | `k2_cdc_kritisch` | `k2_cdc_kritisch` |
| cdc_none | CDC-Endpunkt ohne Ausnahme | `k2_cdc_jeder_uebergang_benannt` | `k2_cdc_jeder_uebergang_benannt` |
| ps7 | PS7 IRQ_F2P_MODE = REVERSE | `d_ps7` | `d_ps7` |
| ps7_ddr | PS7 DDR-Laufzeit verfaelscht | `d_ps7` | `d_ps7` |
| ad9361 | axi_ad9361 MODE_1R1T = 1 | `d_ad9361` | `d_ad9361` |
| addr | hnap_top an falscher Adresse | `d_adressen` | `d_adressen` |
| net | IP-Kerntakt an FCLK0 statt l_clk (TZP-Fehler, D07 §3.3) | `d_netze` | `d_netze` |
| rom | ROM-Datei nicht gelesen | `d_rom_dateien` | `d_rom_dateien` |
| ow | Zeitstempel unter /home/kevin/openwifi veraendert | `k4_openwifi_unveraendert` | `k4_openwifi_unveraendert` |
| hits | Synchronisierstufe ohne ASYNC_REG | `k2_ausnahmen_treffer` | `k2_ausnahmen_treffer` |
| bit | Bitstrom fehlt | `k1_bitstrom` | `k1_bitstrom` |
| clk8 | rx_clk mit 8 ns statt 6,250 ns | `k1_rx_clk_periode` | `k1_rx_clk_periode` |
| rom_null | gelesene ROM-Datei nur aus Nullen | `d_rom_nicht_null` | `d_rom_nicht_null` |
| ng_dsp | DSP des NG-Empfangs ohne M-Register | `d_ng_netz` | `d_ng_netz` |
| ng_ffmem | Speicher des NG-Empfangs als Flipflops | `d_ng_netz` | `d_ng_netz` |
| xdc | XDC-Zeile ohne Objekt | `k2_randbedingungen_treffen` | `k2_randbedingungen_treffen` |
| version | Modulreferenz mit der VERSION des Vorgängerstands (C2: 0x0003_0000, C1: 0x0002_0000) | `d_version` | `d_version` |
| summen | ein DSP mehr als die 53 der C2-Naht §12 | `d_summen` | `d_summen` |
| ton_dsp | DSP der Tonerkennung u_rx/u_ngt fehlt nach dem Routen | `d_ng_netz` | `d_ng_netz` |
| rueckweg_a | Blockspeicher einer mit Rückweg (a) entfallenen Instanz | `d_ng_netz` | `d_ng_netz` |

## 7. OFFEN

1. **Am Gerät nicht geprüft** (AP-60): Bitstrom laden, `ID` lesen, `STAT_LCLK_HZ`, `STAT_STROBE`, Interrupt über UIO, DAC-/ADC-Register der IP. Bauform und Speedgrade (CLG400, −1) sind aus den Board-Quellen übernommen, am Gerät nicht bestätigt (ARCH §16 Nr. 1–3).
2. **PTT-Stift:** T10 = AD9363 CTRL_IN0 laut Schaltplan, keine PTT-Leitung auf der Platine; Vorgabe `PTT_GPIO_CTL0 = 0`; optionaler PTT-Ausgang `ptt_ext` an G15 mit `PTT_EXT_G15 = 1` (docs/11:148-164; AP-42, `docs/abweichungen/ap42.md`). Die Wirkung von T10 als Tristate und der Pegel an G15 sind nur am Gerät prüfbar.
3. **ARCH §17 W1** (FMT_M1-ROMs nach `rtl/rom/`, `tools/gen_roms.py`) ist **[Stufe 4] erledigt**: das Bauskript trägt `rtl/rom/*.hex` und (NG) `../ng/rtl/rom/*.hex` als Memory Files ein (Liste `reports/rom_files.txt`); `d_rom_dateien` prüft, dass Vivado jede ROM-Datei der `ng_top`-Parameter gelesen hat, `d_rom_nicht_null`, dass keine gelesene Datei nur Nullen enthält.
4. **Linux-Seite** (DT-Knoten `hnap_phy@43c00000` als UIO mit `interrupts = <0 29 4>` bei `DIRECT`, Entfernen der openwifi-Knoten inkl. `i2c@41600000` – im HNAP-Entwurf gibt es kein PL-IIC –, Laden über den FPGA-Manager): AP-50/AP-60. Die PS7-Parameter wirken nur über einen FSBL aus dieser `.xsa` (D07 §6); beim Laden zur Laufzeit gilt die PS-Konfiguration des Boot-Abbilds (identisch bis auf die vier Abweichungen, die nur PL-seitige Ports betreffen).
5. **Eingangs-/Ausgangsverzögerungen** der LVDS-Schnittstelle sind wie im openwifi- und ADI-Entwurf nicht vorgegeben (Abgleich zur Laufzeit über IDELAY/`dig_tune`, D07 §2.1); `report_timing_summary` führt diese Stifte als „unconstrained“.
6. **Zeitreserve klein:** WNS `clk_fpga_0` +0,115 ns, `rx_clk` +0,611 ns, WHS +0,024 ns (§2, `build/out/reports/summary.txt`). Spätere RTL-Änderungen können den Bau kippen; dann zuerst die Pfade in `impl_timing.rpt` lesen. NG: `rx_clk` ist ab Stand M2 mit 6,250 ns (160 MHz) vorgegeben statt 4 ns (Betrieb 8,192 MHz); den Abgleich `dig_tune` beim Binden deckt die Zeitanalyse damit bis 40 MS/s (am Gerät belegt, docs/11 B8), nicht bei 61,44 MS/s (`l_clk` 245,76 MHz).
7. Der Lauf mit `HNAP_DBG = 0` (Produktiv-Bitstrom ohne Debug-Infrastruktur) ist kein Abnahmekriterium; Ergebnis nur, wenn mit `make -C tb/ap41 nodbg` gefahren (Zeile N in §1).

## 8. Einzelprüfungen

```
L PASS lint_hnap_top_bd HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
L PASS lint_hnap_board_top HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
L PASS lint_tb_ap41_board HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
B PASS board_tb_ptt1 AP41_BOARD_RESULT PASS PTT=1 it=4000 errors=0 rc=0
B PASS board_tb_ptt0 AP41_BOARD_RESULT PASS PTT=0 it=4000 errors=0 rc=0
B PASS mutant_B1 PTT=1 scheitert, PTT=0 scheitert
B PASS mutant_B2 PTT=1 scheitert, PTT=0 scheitert
B PASS mutant_B3 PTT=1 scheitert, PTT=0 scheitert
B PASS mutant_B4 PTT=1 scheitert, PTT=0 scheitert
B PASS mutant_B5 PTT=1 scheitert, PTT=0 scheitert
B PASS mutant_B6 PTT=1 scheitert, PTT=0 scheitert
B PASS mutant_B7 PTT=1 scheitert, PTT=0 scheitert
K1 PASS k1_setup WNS 0.115 ns, TNS 0.000 ns, verletzt 0 von 86718
K1 PASS k1_hold WHS 0.024 ns, THS 0.000 ns, verletzt 0 von 86654
K1 PASS k1_pulsbreite WPWS 0.264 ns, verletzt 0
K1 PASS k1_alle_vorgaben im Bericht
K1 PASS k1_rx_clk_periode XDC 6.25 ns; Takte: clk_fpga_0 10.000 ns, clk_fpga_1 5.000 ns, rx_clk 6.250 ns
K1 PASS k1_bitstrom hnap_libresdr.bit 4045674 B, hnap_libresdr.bit.bin 4045568 B, hnap_libresdr.xsa 316947 B
K1 PASS k1_ergebnis result=bit_ok
K1 PASS k1_part part=xc7z020clg400-1
K2 PASS k2_cdc_bericht 3 Zeilen
K2 PASS k2_cdc_kritisch Critical-Zeilen 0; Warning rx_clk->clk_fpga_0 No Common Primary Clock Max Delay Datapath Only: 173 Endpunkte (safe 173, unsafe 0, unknown 0, no ASYNC_REG 0); Warning clk_fpga_0->rx_clk No Common Primary Clock Max Delay Datapath Only: 462 Endpunkte (safe 462, unsafe 0, unknown 0, no ASYNC_REG 0); Info clk_fpga_0->clk_fpga_1 No Common Primary Clock False Path: 1 Endpunkte (safe 1, unsafe 0, unknown 
K2 PASS k2_cdc_unsicher unsafe+unknown 0
K2 PASS k2_cdc_regeln CDC-3 Info x47, CDC-6 Warning x5, CDC-9 Info x3, CDC-15 Warning x532, CDC-17 Warning x12
K2 PASS k2_cdc_jeder_uebergang_benannt 599 Endpunkte (Regeltabelle 599), davon hnap_top 56; ohne Ausnahme 0; Ausnahmen: False Path 548, Max Delay Datapath Only 51
K2 PASS k2_ausnahmen_treffer 22 Muster wie erwartet (z. B. l_gray_r 24, c_gray_s1_r (24, 24), TX RAMB18E1, RX RAM32M RAMD32 RAMS32)
K2 PASS k2_ausnahmen_wirksam 0 Zeilen mit u_top
K2 PASS k2_randbedingungen_treffen 0 Meldungen
K3 PASS k3_util_hier 297 Zeilen
K3 PASS d_latches Register as Latch 0
K3 PASS k3_lut_anteil Slice LUTs 31768 von 53200 = 59.71 % (unter 70 %)
K4 PASS k4_openwifi_unveraendert 6937 Eintraege vorher, 6937 nachher, 0 verschieden
D PASS d_ps7 290 gleich, 4 Abweichungen wie festgelegt (APU 650.000000 MHz, FCLK0 100.000000, FCLK1 200.000000, DDR 525.000000 MHz)
D PASS d_ad9361 19 gleich
D PASS d_adressen SEG_axi_ad9361_0_axi_lite 0x79020000 0x00010000; SEG_hnap_top_0_reg0 0x43C00000 0x00040000
D PASS d_hnap_dbg HNAP_DBG=1 VERSION=0x00060000
D PASS d_version VERSION=0x00060000 FEATURES=0x1F9B (HNAP_DBG 1, /home/kevin/claude-ralph/hnap/ng/rtl/ng_core.v)
D PASS d_summen RAMB36/FIFO 67, RAMB18 22, DSPs 59
D PASS d_netze 13 Netze und 3 AXI-Verbindungen wie verlangt
D PASS d_rom_dateien 27 Soll-Dateien, gelesen 27, fehlend [], 8-4445: 0
D PASS d_rom_nicht_null 27 Dateien, 9860 Worte; nur Nullen: -; ohne Eintrag: -
D PASS d_blackbox blackboxes=0
D PASS d_ng_netz synth: 65 DSP gesamt, davon 19 im NG-Teil wie Soll; 89 Blockspeicher; Latches 0; Speicher als Flipflops im NG-Teil 0; Rückweg (a): keine Zelle unter u_rx/u_rb, u_ld, u_fft, u_cor, u_div | impl: 59 DSP gesamt, davon 19 im NG-Teil wie Soll; 89 Blockspeicher; Latches 0; Speicher als Flipflops im NG-Teil 0; Rückweg (a): keine Zelle unter u_rx/u_rb, u_ld, u_fft, u_cor, u_div
D PASS d_huelle_ports 48 Ports, Unterschiede []
G PASS gegenprobe_wns gescheitert: ['k1_setup']
G PASS gegenprobe_whs gescheitert: ['k1_hold']
G PASS gegenprobe_cdc gescheitert: ['k2_cdc_kritisch']
G PASS gegenprobe_cdc_none gescheitert: ['k2_cdc_jeder_uebergang_benannt']
G PASS gegenprobe_ps7 gescheitert: ['d_ps7']
G PASS gegenprobe_ps7_ddr gescheitert: ['d_ps7']
G PASS gegenprobe_ad9361 gescheitert: ['d_ad9361']
G PASS gegenprobe_addr gescheitert: ['d_adressen']
G PASS gegenprobe_net gescheitert: ['d_netze']
G PASS gegenprobe_rom gescheitert: ['d_rom_dateien']
G PASS gegenprobe_ow gescheitert: ['k4_openwifi_unveraendert']
G PASS gegenprobe_hits gescheitert: ['k2_ausnahmen_treffer']
G PASS gegenprobe_bit gescheitert: ['k1_bitstrom']
G PASS gegenprobe_clk8 gescheitert: ['k1_rx_clk_periode']
G PASS gegenprobe_rom_null gescheitert: ['d_rom_nicht_null']
G PASS gegenprobe_ng_dsp gescheitert: ['d_ng_netz']
G PASS gegenprobe_ng_ffmem gescheitert: ['d_ng_netz']
G PASS gegenprobe_xdc gescheitert: ['k2_randbedingungen_treffen']
G PASS gegenprobe_version gescheitert: ['d_version']
G PASS gegenprobe_summen gescheitert: ['d_summen']
G PASS gegenprobe_ton_dsp gescheitert: ['d_ng_netz']
G PASS gegenprobe_rueckweg_a gescheitert: ['d_ng_netz']
K0 PASS hnap_quellbaum_unveraendert rc=0/0, Zeilen vorher 0, nachher 0
```
