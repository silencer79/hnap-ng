# 07 — LibreSDR-Plattformbasis für den HNAP-PHY-Port

Stand der Analyse: 2026-11-23. Gegenstand: Board-/Plattformseite (Pinout, Takte, `axi_ad9361`,
Abtastrate, PS-Konfiguration, Linux/Boot) und die Empfehlung für die minimale HNAP-Plattform.
Der PHY selbst (OFDM, FEC, Sync) ist **nicht** Gegenstand dieses Dokuments.

**[Korrektur]** **Stand 2026-11-25:** nachgezogen nach dem Abgleich mit TETRA-V2 (`docs/11_abgleich_tetrav2_libresdr.md`) und
den Korrekturpaketen AP-42 und AP-51…AP-55 (`docs/abweichungen/ap42.md`, `ap51.md`…`ap55.md`, Abschnitte
„Dokumentabschnitte“; `scratch/korrektur/KORREKTURPLAN.md`; Gesamtsicht in `docs/ARCHITEKTUR.md` §19). Ergänzt
bzw. berichtigt sind §2.3, §4.2, §5.5, §7.2–§7.4, §8, §9.2, §9.4, §9.5 und die offenen Punkte §10 (O3–O7, O9,
O11–O15); die Stellen tragen **[Korrektur]**, der übrige Text ist der Stand vom 2026-11-23. Nichts davon ist am
HNAP-Bitstrom am Gerät gelaufen; Gerätewissen stammt aus TETRA-V2 (in docs/11 belegt). Fassung davor:
`scratch/korrektur/schluss/vorher/07_libresdr_plattform.md`.
Die Konsolidierung wurde nach einem Abbruch von außen übernommen, geprüft und fertiggestellt (ARCH §19.9).
Zeilenangaben `docs/07…:NNN` und `docs/11:NNN` in den Paketdateien und im Korrekturplan meinen die Fassungen vor
dieser Konsolidierung (`scratch/korrektur/schluss/vorher/`); hier liegen dieselben Stellen bis zu 79 Zeilen
tiefer, für docs/11 steht die Umrechnung im Statusblock dort.

## 0. Quellen und Kürzel

Alle Belege sind `Kürzel/Pfad:Zeile`. Die Kürzel:

| Kürzel | Wurzel | Stand |
|---|---|---|
| `OWHW` | `/home/kevin/claude-ralph/hnap/refs/openwifi-hw` | Zweig `libresdr`, Commit `13806b5` (pavelyazev/openwifi-hw), sauberer Klon. Submodule `adi-hdl/` und `ip/openofdm_rx/` sind dort **leer** |
| `OWHW-L` | `/home/kevin/openwifi/openwifi-hw` (**nur lesend**) | derselbe Commit, aber lokal verändert (§1.3); enthält die ausgecheckte und paketierte ADI-Bibliothek |
| `ADI` | `/home/kevin/openwifi/openwifi-hw/adi-hdl` (**nur lesend**) | Zweig `hdl_2021_r2`, Commit `d0336c0f6` |
| `LSDR` | `/home/kevin/openwifi/openwifi-libresdr` (**nur lesend**) | Commit `aad7f9d` (Tag v0.0.1); Submodule `linux/` und `u-boot-xlnx/` sind **nicht ausgecheckt** — es gibt nur `patches/` |
| `OW` | `/home/kevin/openwifi/openwifi` (**nur lesend**) | openwifi-Treiber/Userspace |
| `HNAP` | `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR` | Commit `8c70b68` |
| `TZP` | `/home/kevin/claude-ralph/tetra-zynq-phy` (nur lesend) | TETRA-Vorprojekt V1, Commit `a8e8745`, laut eigenem README nie auf Hardware geprüft (`TZP/README.md:14`) |
| `TV2` | `/home/kevin/claude-ralph/tetra-v2` (nur lesend) | Nachfolger von `TZP` auf **derselben Platine**, mit Bitstrom und Messungen am Board. Nicht in der Aufgabe genannt, aber die einzige lokale Quelle mit Board-Messwerten; als Sekundärquelle gekennzeichnet |
| `K419` | `/home/kevin/Original/ADI/kernel/linux` | ADI-Linux 4.19 (Commit `54ce9e369a38`). **Nicht** der Kernel des Boards — nur Vergleichsquelle für den AD9361-Treiber, weil `LSDR/linux` leer ist |
| `LIBAD` | `/home/kevin/Original/ADI/iio-oscilloscope/build/libad9361-iio` | libad9361-iio, Vergleichsquelle für Ratengrenzen |

Kennzeichnung: **OFFEN** = nicht im Code belegt. **[Sekundär]** = Aussage aus `TV2`-Dokumentation/Messung, hier nicht selbst nachgemessen.

---

## 1. Befund vorab: drei Abweichungen von der Aufgabenstellung

### 1.1 Die Bauform ist CLG400, nicht CLG484

Die Aufgabe nennt `XC7Z020-CLG484`. Alle Board-Quellen sagen **`xc7z020clg400-1`**:

- `OWHW/boards/libresdr/openwifi.tcl:108` (`create_project … -part xc7z020clg400-1`), `:137`, `:341`, `:433`, `:506`
- `OWHW/boards/libresdr/ip_repo_gen.tcl:72` (`set part_string xc7z020clg400-1`)
- `OWHW/ip/parse_board_name.tcl:51-53` (Zweig `libresdr`)
- `OWHW/boards/libresdr/src/system.bd:5` (`"device": "xc7z020clg400-1"`), `:1131` (`PCW_PACKAGE_NAME = clg400`)
- `TZP/scripts/vivado_build.tcl:38` (`set PART "xc7z020clg400-1"`)

`CLG484` steht nur in Kommentaren von `TZP` (`TZP/constraints/libresdr_tetra.xdc:4`, `TZP/README.md:36`); `TV2` hat das als
Drift dokumentiert und am Auslastungsbericht widerlegt [Sekundär: `TV2/docs/spec/01_PLATFORM.md:64-69`, `TV2/toolchain.conf` Zeile `PART=xc7z020clg400-1`].
Die Stiftnamen des XDC (höchste Koordinate `Y19`/`W20`, `OWHW/boards/libresdr/src/system.xdc:87,91`) passen zum 20×20-Raster des CLG400.
**Für HNAP gilt: `xc7z020clg400-1`.** Das Speedgrade `-1` ist das der Projektdatei; das tatsächlich bestückte ist OFFEN.

### 1.2 256 kS/s liefert der AD9361 nicht — auch HNAP auf dem Pluto nicht

HNAP stellt den AD9361 auf **2,048 MS/s** und lässt das Pluto-FPGA um **8** dezimieren/interpolieren (§5). Das Pluto-FPGA macht also
heute schon einen DSP-Schritt, der im LibreSDR-Design nachgebaut werden muss.

### 1.3 Der lokale openwifi-Baum ist kein Referenzstand mehr

`OWHW-L/boards/libresdr/src/system.bd` ist gegenüber dem Commit verändert (`git status`: `M boards/libresdr/src/system.bd`):
gespeichert mit Vivado **2022.2** statt 2023.2, und es enthält zwei zusätzliche Zellen `tetra_zynq_top_0`
(Modulreferenz) und `axi_fifo_mm_s` samt `axi_cpu_interconnect` mit `NUM_MI = 4` statt 2 (Vergleich per JSON-Diff beider Dateien;
Adresssegmente `SEG_tetra_zynq_top_0_reg0 @ 0x40000000/4K`, `SEG_axi_fifo_mm_s_Mem0 @ 0x43C00000/64K`).
Die Datenleitungen des `tetra_zynq_top_0` zur `axi_ad9361` sind dort **nicht** verbunden (nur `dac_valid_q0`, Takt und Reset). Es gibt
dort **kein** Bitstrom-, `.xsa`- oder `.dcp`-Ergebnis (`find OWHW-L/boards/libresdr -name '*.bit' -o -name '*.xsa'` leer); das Projekt
`openwifi_libresdr/` hat kein `.runs`-Verzeichnis. Maßgeblich für Board-Fakten ist deshalb der saubere Klon `OWHW`.

---

## 2. Pinout und Constraints

Quelle: `OWHW/boards/libresdr/src/system.xdc` (142 Zeilen) und `OWHW/boards/libresdr/src/system_top.v` (200 Zeilen).

### 2.1 AD9361-Datenschnittstelle: LVDS, nicht CMOS

| Signal | Stifte (P/N) | Norm | Beleg |
|---|---|---|---|
| `rx_clk_in_p/n` (DATA_CLK) | N20 / P20 | LVDS_25, `DIFF_TERM TRUE` | `system.xdc:76-77` |
| `rx_frame_in_p/n` | U18 / U19 | LVDS_25, `DIFF_TERM TRUE` | `system.xdc:78-79` |
| `rx_data_in_p/n[5]` | V16 / W16 | LVDS_25, `DIFF_TERM TRUE` | `system.xdc:80-81` |
| `rx_data_in_p/n[4]` | W18 / W19 | 〃 | `system.xdc:82-83` |
| `rx_data_in_p/n[3]` | R16 / R17 | 〃 | `system.xdc:84-85` |
| `rx_data_in_p/n[2]` | V20 / W20 | 〃 | `system.xdc:86-87` |
| `rx_data_in_p/n[1]` | V17 / V18 | 〃 | `system.xdc:88-89` |
| `rx_data_in_p/n[0]` | Y18 / Y19 | 〃 | `system.xdc:90-91` |
| `tx_clk_out_p/n` (FB_CLK) | N18 / P19 | LVDS_25 | `system.xdc:92-93` |
| `tx_frame_out_p/n` | Y16 / Y17 | LVDS_25 | `system.xdc:94-95` |
| `tx_data_out_p/n[5]` | V15 / W15 | LVDS_25 | `system.xdc:96-97` |
| `tx_data_out_p/n[4]` | V12 / W13 | LVDS_25 | `system.xdc:98-99` |
| `tx_data_out_p/n[3]` | T16 / U17 | LVDS_25 | `system.xdc:100-101` |
| `tx_data_out_p/n[2]` | U14 / U15 | LVDS_25 | `system.xdc:102-103` |
| `tx_data_out_p/n[1]` | T12 / U12 | LVDS_25 | `system.xdc:104-105` |
| `tx_data_out_p/n[0]` | W14 / Y14 | LVDS_25 | `system.xdc:106-107` |

6 Datenpaare + Frame + Takt je Richtung, DDR. Dazu passend `CMOS_OR_LVDS_N = 0` im Blockdesign (`system.bd:1488`) und
`adi,lvds-mode-enable` im Devicetree (`LSDR/patches/kernel.patch:227`). **Das Pluto-Design, auf dem HNAP heute läuft, ist CMOS**
(`ADI/projects/pluto/system_bd.tcl:192`: `CMOS_OR_LVDS_N 1`, Ports `rx_data_in[11:0]`, `:177`). Die Datenschnittstelle ist also eine andere.

Einzige Taktvorgabe im XDC: `create_clock -name rx_clk -period 4 [get_ports rx_clk_in_p]` (`system.xdc:112`), also 250 MHz —
für HNAP (≤ 33 MHz, §5) grob überbestimmt. `TV2` setzt 20 ns [Sekundär: `TV2/docs/spec/01_PLATFORM.md:356-364`].
Es gibt **keine** `set_input_delay`/`set_output_delay`-Vorgaben für die LVDS-Schnittstelle; das Abgleichen läuft zur Laufzeit über
die IDELAYs der IP (`ADC_INIT_DELAY = 30`, `system.bd:1479`) und das `dig_tune` des Linux-Treibers (`K419/drivers/iio/adc/ad9361_conv.c:697`).

### 2.2 AD9361-Steuerung

| Signal | Stift | Norm | Beleg | Treiber im openwifi-Design |
|---|---|---|---|---|
| `enable` | R18 | LVCMOS25 | `system.xdc:68` | `axi_ad9361/enable` (`system.bd`, Netz `axi_ad9361_enable`) |
| `txnrx` | P14 | LVCMOS25 | `system.xdc:69` | `axi_ad9361/txnrx` |
| `spi_csn` | P18 | LVCMOS25, Pull-up | `system.xdc:70` | `xpu_0/spi_csn` (!), §4.4 |
| `spi_clk` | R14 | LVCMOS25 | `system.xdc:71` | `xpu_0/spi_sclk` |
| `spi_mosi` | P15 | LVCMOS25 | `system.xdc:72` | `xpu_0/spi_mosi` |
| `spi_miso` | R19 | LVCMOS25 | `system.xdc:73` | → `sys_ps7/SPI0_MISO_I` (`system_top.v:179`) |
| `gpio_resetb` | N17 | LVCMOS25 | `system.xdc:66` | EMIO-GPIO 46 (`system_top.v:125-133`) |
| `gpio_sync` | U20 | LVCMOS25 | `system.xdc:65` | EMIO-GPIO 45 |
| `gpio_en_agc` | P16 | LVCMOS25 | `system.xdc:64` | EMIO-GPIO 44 |
| `gpio_ctl[3:0]` | U9, V10, Y11, T10 | LVCMOS25 | `system.xdc:60-63` | EMIO-GPIO 43:40 |
| `gpio_status[7:0]` | V13, U13, T20, T19, T17, T15, T14, T11 | LVCMOS25 | `system.xdc:52-59` | geht ins Blockdesign an `openwifi_ip/gpio_status` → `rx_intf_0/gpio_status_rf` (Netz `gpio_status_1`, `system.bd:5975`); die EMIO-Bits 39:32 hängen an einem **Blindnetz** `gpio_status_dummy` (`system_top.v:116,133`) |

EMIO-Zuordnung in `system_top.v`: `ad_iobuf` 15 bit an `gpio[46:32]` = `{gpio_resetb, gpio_sync, gpio_en_agc, gpio_ctl[3:0], gpio_status_dummy[7:0]}`
(`system_top.v:125-133`); `up_enable = gpio_o[47]`, `up_txnrx = gpio_o[48]` (`system_top.v:192-193`).
Der Devicetree bestätigt die Zuordnung: `en_agc-gpios = <&gpio 0x62>` (98), `sync` 99, `reset` 100, `enable` 101, `txnrx` 102
(`LSDR/patches/kernel.patch:313-317`); abzüglich der 54 MIO-Leitungen sind das EMIO 44, 45, 46, 47, 48.

Zwei Reste im openwifi-Top, die ein neuer Top **nicht** erben darf: (a) der Port `inout gpio_clksel` (`system_top.v:84`) hat weder
eine XDC-Zeile (kein Treffer in `system.xdc`) noch einen Anschluss im Modul; (b) von `gpio_i` sind nur `[63:51]`, `[48:47]`
(Rückführung von `gpio_o`, `system_top.v:122-123`) und `[46:32]` (`ad_iobuf`) getrieben — `gpio_i[50:49]` und `gpio_i[31:0]` haben
keinen Treiber.

### 2.3 Sonstige PL-Stifte

| Signal | Stift | Norm | Beleg | Bemerkung |
|---|---|---|---|---|
| `iic_scl` / `iic_sda` | M15 / K16 | LVCMOS33, Pull-up | `system.xdc:43-44` | an `axi_iic_main` (PL-IIC, `system.bd:5506`) |
| `pl_led0` | J20 | LVCMOS33 | `system.xdc:140` | `= gpio_o[20]` (`system_top.v:118`) = EMIO 20 = Linux-GPIO-Offset 74 |
| `pl_led1` | H20 | LVCMOS33 | `system.xdc:141` | `= gpio_o[22]` (`system_top.v:119`) = EMIO 22 = Linux-GPIO-Offset 76 |
| `dac_sync` / `dac_sclk` / `dac_din` | H18 / F19 / F20 | LVCMOS33 | `system.xdc:123-125` | Port ist da (`system_top.v:103-105`), im openwifi-Top aber **ohne Treiber**. Kommentar „Clock disciplining / AD5660 controls" (`system_top.v:102`); `TV2` spricht dort einen DAC5311 über EMIO 51…53 an [Sekundär: `TV2/docs/spec/01_PLATFORM.md:170-172,196-198`]. Welcher DAC bestückt ist: OFFEN. **[Korrektur]** (AP-42; docs/11 C2, R6) bestückt ist laut TETRA ein DAC5311 (8 bit) am 40-MHz-VCTCXO; HNAP treibt die Stifte jetzt wie TETRA: `dac_sync`/`dac_sclk`/`dac_din` = `gpio_o[51]`/`[52]`/`[53]` (EMIO 51…53, Linux-GPIO 1011…1013) an H18/F19/F20, LVCMOS33 (`board/hnap_board_top.v`, `libresdr_hnap.xdc`); Rahmen in `hnap_up.sh --vcxo` (Wert << 6, MSB zuerst). Wirkung am Gerät: Messpunkt M5 |
| `clkin_40m_fpga` | H16 | LVCMOS33 | `system.xdc:127` | Eingang ohne Verbraucher (`system_top.v:97`); Kommentar „clock form vctcxo" |
| `pps_in` / `clkin_10m` | K18 / K17 | LVCMOS33 | `system.xdc:126,128` | Eingänge ohne Verbraucher (`system_top.v:99-100`) |

Die auskommentierten Quelldateien `ad5640_spi.v`/`ppsloop.v` (`OWHW/boards/libresdr/openwifi.tcl:204-205,223-247`) existieren im Baum nicht.

**PTT / TX-RX-Umschalter:** Im XDC und im Top gibt es **keinen** PTT- oder Antennenschalter-Stift. HNAP schaltet auf dem Pluto
`MIO0` über sysfs-GPIO 906 (`HNAP/src/platform/pluto_gpio.h:27,29`, `HNAP/src/platform/pluto.c:477`), und zwar nur im Client
(`HNAP/src/phy/phy_ue.c:521,533,548,551`). Auf dem LibreSDR ist `MIO0` als GPIO konfiguriert (`system.bd:1128`, erstes Feld `gpio[0]`;
`system.bd:654-658`: LVCMOS 3.3V, Pull-up), ob die Leitung herausgeführt ist, ist **OFFEN** (kein Schaltplan im Baum; `LSDR/README.md:2`
verweist auf `zynqsdr_rev5.pdf` extern). Als PL-Ausgang bieten sich `enable`/`txnrx` (AD9361-ENSM, TDD) und `gpio_ctl[3:0]` an.

**[Korrektur]** (docs/11 F6; AP-42) Der Schaltplan liegt inzwischen vor (`scratch/abgleich/hz12.md:88`): `gpio_ctl[0]` (T10)
ist der Steuereingang CTRL_IN0 des AD9363, die Platine hat **keine** PTT-Leitung; frei sind nur EXT_GPIO0…3
(G15/K14/J14/N15, docs/11:689). HNAP lässt T10 als Tristate (Vorgabe `PTT_GPIO_CTL0 = 0`, openwifi-Zustand) und
führt `ptt_o` optional an `ptt_ext` = G15 (IO_L19N_T3_VREF_35, EXT_GPIO0 an CN1, Bank 35 mit 3,3 V, LVCMOS33) mit
`PTT_EXT_G15 = 1`; Vorgabe 0 hält `ptt_ext` konstant auf 0. Pegel an G15/CN1 und die Wirkung von T10 als Tristate
sind nur am Gerät klärbar.

### 2.4 Ethernet, USB, UART, SD, QSPI (alles PS-MIO, keine PL-Stifte)

| Funktion | MIO | Beleg |
|---|---|---|
| QSPI | MIO 1…6, x4, 1 SS | `system.bd:1161,1146,1185` |
| ENET0 (RGMII) | MIO 16…27, MDIO MIO 52…53, Reset MIO 9 | `system.bd:513,519,534`; DT `phy-mode = "rgmii-id"`, `reset-gpios = <&gpio 9 1>` (`LSDR/patches/kernel.patch:416,424`) |
| UART0 | MIO 14…15 | `system.bd:1212`; Konsole `ttyPS0,115200` (`kernel.patch:605`) |
| SD0 | MIO 40…45, ohne CD/WP/Power | `system.bd:1176,1164-1170` |
| USB0 | im PS **abgeschaltet** | `system.bd:1272` (`PCW_USB0_PERIPHERAL_ENABLE = 0`); DT `usb@e0002000 status = "disabled"` (`kernel.patch:562-572`); Git-Log `LSDR` „usb disabled in device tree" (`b380f24`). U-Boot-DTS hat `&usb0 status = "okay"`, `dr_mode = "host"` (`LSDR/patches/u-boot.patch:103-107`) |
| GPIO-MIO | 0, 7, 8, 10…13, 28…39, 46…51 | `system.bd:1128` (`PCW_MIO_TREE_SIGNALS`) |

MIO 28…39 (auf Zynq-Boards üblicherweise USB-ULPI) stehen hier als GPIO; der DT nennt `xlnx,phy-reset-gpio = <&gpio 47 1>` (`kernel.patch:571`).
Ob USB auf der Platine nutzbar wäre: OFFEN. Für HNAP reicht Ethernet (TAP-Brücke).

---

## 3. Taktarchitektur

### 3.1 Im openwifi-LibreSDR-Design

```
AD9361 DATA_CLK (LVDS, N20/P20)
   └─ axi_ad9361: IBUFGDS → BUFG  = l_clk          [ADI/library/xilinx/common/ad_data_clk.v:66,73;
        │                                           ADI/library/axi_ad9361/xilinx/axi_ad9361_lvds_if.v:613-619]
        ├─ axi_ad9361/clk (Kerntakt der IP)         [system.bd:5892 Netz axi_ad9361_l_clk]
        ├─ util_ad9361_adc_fifo/din_clk, axi_ad9361_dac_fifo/dout_clk
        └─ util_ad9361_divclk (BUFR ÷4 oder ÷2 → BUFGMUX)   [ADI/library/xilinx/util_clkdiv/util_clkdiv.v:36ff]
              └─ clk_out = „Abtasttakt" (40 MHz bei openwifi)  [system.bd:6351 Netz util_ad9361_divclk_clk_out]
                    ├─ adc_fifo/dout, adc_pack, dac_upack, dac_fifo/din, openwifi_ip/adc_clk
                    └─ clk_wiz_0/clk_in1 (MMCM, 40 MHz → ×25 ÷10 = 100 MHz)   [system.bd:5521-5590; openwifi.tcl:1154-1157]
                          └─ clk_out1 = Basisbandtakt 100 MHz: openwifi_ip/m_axi_mm2s_aclk,
                             S_AXI_HP3_ACLK, S_AXI_ACP_ACLK, M_AXI_GP1_ACLK      [system.bd:6147 Netz „sys_ps7_FCLK_CLK2"]

PS7 FCLK_CLK0 = 100 MHz → sys_cpu_clk: M_AXI_GP0, axi_cpu_interconnect, axi_ad9361/s_axi_aclk, axi_iic, tdd_sync, xpu ps_clk
                                                    [system.bd:615, 6119]
PS7 FCLK_CLK1 = 200 MHz → axi_ad9361/delay_clk (IDELAYCTRL-Referenz)   [system.bd:618, 6107]
PS7 FCLK_CLK2: als Port ABGESCHALTET (PCW_EN_CLK2_PORT = 0, system.bd:552); nur FCLK_RESET2_N wird benutzt (system.bd:591, 6162)
```

Wichtig und leicht zu übersehen: Das Netz heißt `sys_ps7_FCLK_CLK2`, wird aber von **`clk_wiz_0/clk_out1`** getrieben
(`system.bd:6147ff`, Portliste `clk_wiz_0/clk_out1, sys_ps7/S_AXI_HP3_ACLK, …`). Der gesamte openwifi-Basisbandteil läuft damit auf
einem Takt, der aus dem **AD9361-Takt** abgeleitet ist (RF und Basisband kohärent, `OWHW/README.md:91-95`, `bb-clk.jpg`). Der Linux-DT
trägt für diese Kerne trotzdem `clocks = <0x2 0x11>` = `fclk2` ein (`kernel.patch:702,758,770`).

Der Teiler: `clk_sel = adc_r1_mode AND dac_r1_mode` (`system.bd:5736`, `:6379`; Vorlage `ADI/projects/adrv9364z7020/common/adrv9364z7020_bd.tcl:222-236`
mit dem Kommentar „interface runs at 4x in 2r2t mode, and 2x in 1r1t mode"); `SEL_0_DIV = 4`, `SEL_1_DIV = 2`
(`ADI/library/xilinx/util_clkdiv/util_clkdiv.v`, Parameter).

### 3.2 Konsequenz für HNAP: die openwifi-Taktkette trägt bei 256 kS/s nicht

`clk_wiz_0` ist auf 40 MHz Eingang parametriert (`PRIM_IN_FREQ = 40`, `MMCM_CLKIN1_PERIOD = 25.000`, `system.bd:5582`, und
`set_property CONFIG.FREQ_HZ 40000000 … util_ad9361_divclk/clk_out`, `openwifi.tcl:1154`). Bei HNAP-Raten wäre der geteilte Takt
2,048 MHz (§5) — eine MMCM kann darauf nicht einrasten (Mindest-Eingangsfrequenz der 7-Serien-MMCM: Datenblattwert, im Baum nicht
belegt → als Zahl OFFEN, als Sachverhalt unstrittig: `locked` bliebe 0). Damit fällt genau der Baustein, der im openwifi-Design den
Basisbandtakt erzeugt. Die Kette `divclk → wfifo → cpack → rx_intf` ist zudem fest auf „40 MS/s herein, ÷2, 20 MS/s" gebaut
(`OWHW/ip/rx_intf/src/adc_intf.v:119-131`; `OWHW/ip/tx_intf/src/dac_intf.v:15,99-123` mit `COUNT_TOP_20M`, `OWHW/ip/board_def.v:9,11`).

### 3.3 Bewährtes Muster auf dieser Platine (`TV2`)

Zwei Domänen, kein PLL/MMCM im `DATA_CLK`-Pfad: `clk_lvds = l_clk` (dort 18,432 MHz) für alles Abtastsynchrone,
`clk_sys = FCLK_CLK0` 100 MHz für Register und Verarbeitung, FIFOs dazwischen; `axi_ad9361/clk` **muss** an `l_clk` hängen
(`TV2/scripts/create_bd.tcl:255-267`, mit dem dort dokumentierten Fehler der Vorfassung). In `TZP` ist genau das falsch:
`axi_ad9361_0/clk` hängt an `FCLK_CLK0` (`TZP/scripts/create_bd.tcl:291-297`) — **nicht übernehmen**. Richtig ist die ADI-Vorlage
`ad_connect axi_ad9361/l_clk axi_ad9361/clk` (`ADI/projects/adrv9364z7020/common/adrv9364z7020_bd.tcl:203`,
`ADI/projects/pluto/system_bd.tcl:240`).

---

## 4. `axi_ad9361`: Konfiguration und Datenschnittstelle

### 4.1 Parameter im openwifi-LibreSDR-Blockdesign (`system.bd:1463-1518`)

| Parameter | Wert | Bedeutung |
|---|---|---|
| `CMOS_OR_LVDS_N` | 0 | LVDS (`system.bd:1488`) → Instanz `axi_ad9361_lvds_if` (`ADI/library/axi_ad9361/axi_ad9361.v:394-462`) |
| `MODE_1R1T` | 0 | Kanäle 2/3 (RX2/TX2) existieren (`system.bd:1512`; `axi_ad9361_rx.v:268,305`) |
| `MIMO_ENABLE` | 1 | wird zu `CLK_DESKEW` der Schnittstelle (`axi_ad9361.v:407`): Übergabe `l_clk`↔`clk` über die fallende Flanke (`axi_ad9361_lvds_if.v:264-284`) |
| `TDD_DISABLE` | 1 | kein TDD-Kern; `tdd_rx_valid_s = tdd_tx_valid_s = 1` (`axi_ad9361.v:504-521`) (`system.bd:1515`) |
| `DAC_DDS_DISABLE` | 1 | kein DDS im Sendepfad (`system.bd:1494`) |
| `ADC_INIT_DELAY` | 30 | IDELAY-Startwert (`system.bd:1479`) |
| `USE_SSI_CLK` | (Vorgabe 1) | `l_clk` kommt vom AD9361 (`axi_ad9361.v:70`; `axi_ad9361_lvds_if.v:613-622`) |
| `DELAY_REFCLK_FREQUENCY` | (Vorgabe 200) | passend zu `FCLK_CLK1` (`axi_ad9361.v:71`) |
| `ADC_*_DISABLE`, `DAC_*_DISABLE` | 0 | Datenformat, DC-Filter, IQ-Korrektur, Userports alle vorhanden |

AXI-Lite-Basis `0x79020000`, 64 K (`system.bd:6416`); ADC-Teil ab Offset 0 (`cf-ad9361-lpc@79020000`, `kernel.patch:811-817`),
DAC-Teil ab `0x4000` (`cf-ad9361-dds-core-lpc@79024000`, `kernel.patch:819-826`).

### 4.2 Empfangsseite — Strobe, Bitzuordnung, Format

**Rahmung** (`ADI/library/axi_ad9361/xilinx/axi_ad9361_lvds_if.v:228-250`): je `l_clk`-Periode liefern die IDDRs 6 bit auf der einen und
6 bit auf der anderen Flanke (`rx_data_1_s` = steigende Seite `rx_data_p`, `rx_data_0_s` = fallende Seite `rx_data_n`, `:461-464`). Ein
12-bit-Wert ist `{rx_data_x (Vortakt, MSBs), rx_data_x_s (aktueller Takt, LSBs)}`:

| `{rx_r1_mode, rx_frame_s, rx_frame}` | Wirkung | `adc_valid_p` |
|---|---|---|
| `0 11 11` | `adc_data_p[23:12]`, `[11:0]` (Kanal 1) übernehmen | 0 |
| `0 00 00` | `adc_data_p[47:36]`, `[35:24]` (Kanal 2) übernehmen | **1** |
| `1 00 11` | 1R1T: `[23:12]`, `[11:0]` übernehmen, `[47:24] = 0` | **1** |

Jeder Fall überdeckt zwei `l_clk`-Perioden (Vortakt + aktueller Takt). Daraus:

- **2R2T (`r1_mode = 0`): `adc_valid` pulst 1 `l_clk`-Periode lang alle 4 `l_clk`-Perioden → `l_clk = 4 × f_s`.**
- **1R1T (`r1_mode = 1`): alle 2 `l_clk`-Perioden → `l_clk = 2 × f_s`.**

Übereinstimmend der Linux-Treiber: `data_clk = (rx2tx2 ? 4 : 2) / (LVDS ? 1 : 2) × RX_SAMPL_FREQ` (`K419/drivers/iio/adc/ad9361.c:4028-4030`)
und der ADI-Kommentar (`adrv9364z7020_bd.tcl:223`). `r1_mode` ist ein **Laufzeit-Register** der IP (`adc_r1_mode` aus `up_adc_common`,
`axi_ad9361_rx.v:354`), kein Syntheseparameter; der Linux-Treiber setzt es aus dem DT:
`axiadc_write(st, ADI_REG_CNTRL, rx2tx2 ? 0 : ADI_R1_MODE)` (`K419/…/ad9361_conv.c:665`). Der LibreSDR-DT hat
`adi,2rx-2tx-mode-enable` (`kernel.patch:233`) → **2R2T, 4 Perioden je Abtastwert.** Passt der Wert in der IP nicht zum Rahmenmuster
des Chips, pulst `adc_valid` nie [Sekundär: `TV2/docs/spec/01_PLATFORM.md:316-317,801`].

**Kanalzuordnung** (`axi_ad9361_rx.v:199-209,236-247`): `adc_data_i0` ← `adc_data[11:0]`, `adc_data_q0` ← `adc_data[23:12]`,
`adc_data_i1` ← `[35:24]`, `adc_data_q1` ← `[47:36]`. Welche Flanke I und welche Q trägt, hängt zusätzlich an
`adi,pp-rx-swap-enable`/`adi,pp-tx-swap-enable` im DT (`kernel.patch:224-225`) — für die HDL unerheblich, solange der Treiber
unverändert bleibt; für eine Simulation des LVDS-Rands OFFEN.

**Strobes:** `adc_valid_i0/q0/i1/q1` kommen aus demselben `adc_valid` durch je einen Kanalbaustein gleicher Tiefe und werden in
`axi_ad9361.v:470-475` gemeinsam registriert → I und Q sind im selben Takt gültig; ein Strobe (`adc_valid_i0`) genügt.
`adc_enable_*` sind Pegel aus dem Kanalregister (Bit 0), keine Strobes.

**Datenformat** (`ADI/library/common/ad_datafmt.v:87-106`): 12 bit → 16 bit. Die oberen 4 bit sind nur dann Vorzeichen, wenn
`dfmt_enable` **und** `dfmt_se` gesetzt sind (`:94-96`); sonst 0 (Nullerweiterung, Vorzeichen zerstört). Der Treiber setzt je Kanal
`ADI_FORMAT_SIGNEXT | ADI_FORMAT_ENABLE | ADI_ENABLE | ADI_IQCOR_ENB` (`K419/…/ad9361_conv.c:690-692`) = Bits 6, 4, 0, 9
(`K419/drivers/iio/adc/cf_axi_adc.h:102-108`) = **`0x251`** in `ADI_REG_CHAN_CNTRL(c) = 0x400 + c·0x40`; `ADI_FORMAT_TYPE` (Bit 5,
Offset-Binär) bleibt 0, das MSB wird also nicht invertiert (`ad_datafmt.v:87,100`). Wertebereich am Port also
**−2048 … +2047, rechtsbündig in 16 bit** (nicht MSB-ausgerichtet). Dazu passt HNAP: `buf_rx = int16/2048.0` (`HNAP/src/platform/pluto.c:264`).

**Die IQ-Korrektur ist im Treiberzustand eingeschaltet, aber wertneutral** (nachgerechnet): der Treiber schreibt
`ADI_REG_CHAN_CNTRL_2(i) = (i & 1) ? 0x00004000 : 0x40000000` (`K419/…/ad9361_conv.c:688-689`), also für I-Kanäle
`coeff_1 = 0x4000`, `coeff_2 = 0`, für Q-Kanäle umgekehrt. `ad_iqcor` rechnet `p = data_i·coeff_1 + data_q·coeff_2` und gibt
`p[29:14]` aus (`ADI/library/common/ad_iqcor.v:118-131,176,184`; im Q-Kanal sind `data_i`/`data_q` vertauscht, `:118-119`) —
mit `0x4000 = 2^14` ist das exakt der Eingangswert. Der DC-Filter ist aus (`dcfilt_enb` = Bit 8 nicht gesetzt,
`ADI_DCFILT_OFFSET(0)`, `K419/…/ad9361_conv.c:686-687`) und reicht `data + 0` durch (`ad_dcfilter.v:98-112`). **Folge: die 12 bit
des AD9361 erscheinen unverändert am Port — solange niemand diese Register ändert.** `TV2` schreibt stattdessen `0x51` (ohne
IQ-Korrektur) [Sekundär: `TV2/docs/spec/01_PLATFORM.md:801`]; ~~beides liefert dieselben Werte~~.
**[Korrektur]** (docs/11 R1; AP-51) „Beides liefert dieselben Werte“ gilt nur, solange der Treiber die Koeffizienten
`CHAN_CNTRL_2` schreibt; nach dem Laden stehen die Register auf ihren Rücksetzwerten (docs/11 B7), und `0x251` mit
eingeschalteter IQ-Korrektur liefert ohne Koeffizienten Nullen. HNAP schreibt deshalb wie TETRA **`0x51`** (Format,
Vorzeichenerweiterung, Enable, ohne IQ-Korrektur) in alle vier ADC-Kanäle, über `hnapctl adi-setup` (§9.4
[Korrektur]); `0x251` ist kein Sollwert mehr.

**Latenz** vom Stift bis `adc_data_i0`: konstant. Statisch aus dem Quelltext gezählt (nicht simuliert): ab dem Ausgang der
LVDS-Schnittstelle (`adc_valid_s`, `clk`-Domäne) `ad_datafmt` 1 Takt (`ad_datafmt.v:103-106`) + `ad_dcfilter` 3 Takte
(`valid_d`, `valid_2d`, `valid_int`; `ADI/library/xilinx/common/ad_dcfilter.v:98-112`) + `ad_iqcor` 5 Takte (`ad_mul` 3 Stufen,
`ADI/library/xilinx/common/ad_mul.v:65-73`; `p1_valid`; `valid_int`; `ad_iqcor.v:175-182`) + Ausgangsregister 1 Takt
(`axi_ad9361.v:470-487`) = **10 `l_clk`-Perioden von `adc_valid_s` bis `adc_valid_i0`**. Davor liegen IDDR, Register
(`axi_ad9361_lvds_if.v:210-214`), `adc_valid_p`, die fallende Flanke und die Übernahme nach `clk` (`:264-284`). Die Gesamtzahl
Stift → Port und der Anteil des AD9361 selbst bleiben **OFFEN** (Simulation der IP bzw. Messung), falls die absolute
RX/TX-Laufzeit gebraucht wird (Timing-Advance-Nullpunkt).

`adc_dovf` ist ein **Eingang** der IP (Überlaufmeldung des Verbrauchers, `axi_ad9361.v:147`), `adc_r1_mode` ein Ausgang (`:148`).

### 4.3 Sendeseite — wer taktet wen

- `dac_valid_*` sind **Ausgänge** der IP: ein Ratenzähler `dac_rate_cnt` lädt `dac_datarate` und zählt auf 0
  (`ADI/library/axi_ad9361/axi_ad9361_tx.v:174-184`), `dac_valid_int = (dac_rate_cnt == 0)` (`:195`), `dac_valid_i0_int` einen Takt
  später (`:196`), der Port `dac_valid_i0` noch einen Takt später (`axi_ad9361.v:494-499`). Periode = `dac_datarate + 1` Takte.
  Der Zähler ist **nicht rein freilaufend**: er wird auch bei `dac_data_sync = 1` neu geladen (`axi_ad9361_tx.v:178`), und
  `dac_data_sync = dac_sync & dac_sync_enable` (`:165-166,168-170`, `ID = 0`) mit `dac_sync_enable = adc_valid_s` bei
  `TDD_DISABLE = 1` (`axi_ad9361.v:520`). `dac_sync` ist ein 32 Takte langer Puls nach dem Schreiben von Bit 0 in
  `ADI_REG_CNTRL_1` (DAC-Teil `0x4044`; `ADI/library/common/up_dac_common.v:232-237,551-562`). Der Treiber schreibt `0x404c` = 3 (LVDS, 2R2T) bzw. 1 (LVDS, 1R1T)
  (`K419/…/ad9361_conv.c:668-683`) → **wie RX: alle 4 bzw. 2 `l_clk`-Perioden.**
- Datenübernahme: `dac_data_out_int <= dma_data[15:4]` bei `dac_data_sel == 2` (`axi_ad9361_tx_channel.v:279-288`) — und zwar
  **in jedem Takt**, nicht nur beim Strobe; ausgewählt wird der Wert erst dahinter, weil `ad_iqcor` und das Register `dac_data_int`
  mit `dac_valid` (= `dac_valid_int`) bzw. `dac_iqcor_valid_s` arbeiten (`:254-259,261-273`). Wirksam ist damit der Wert, der an der
  Flanke anliegt, an der `dac_valid_int` gesetzt wird — das ist **2 Takte vor** der Flanke, an der der Port `dac_valid_i0` hochgeht
  (statisch gezählt). Regel für `hnap_rate_tx`: das Datenregister genau einmal je `dac_valid_i0` weiterschalten und sonst halten; in
  2R2T (Periode 4) wird ein auf den Strobe hin gewechselter Wert dann beim nächsten Abtastzeitpunkt sicher übernommen. Der Sendewert
  ist **MSB-ausgerichtet in 16 bit**, die unteren 4 bit fallen weg. Dazu passt HNAP: `(int16_t)(8196.0 * creal(x))`
  (`HNAP/src/platform/pluto.c:219-220`, Kommentar „12-bit sample needs to be MSB aligned"). **Achtung: der Faktor ist 8196, nicht 8192**
  (so steht es im Code).
- `dac_data_sel` ist nach Reset 0 = DDS; da der DDS wegsynthetisiert ist (`DAC_DDS_DISABLE = 1`), sendet die IP ohne Umschalten Null.
  Es muss je Kanal `dac_data_sel = 2` gesetzt werden (Register `ADI_REG_CHAN_CNTRL_7(c) = 0x418 + c·0x40` im DAC-Teil, also
  `0x79024418 + c·0x40`; `K419/drivers/iio/frequency/cf_axi_dds.h:152`) [Sekundär: `TV2/docs/spec/01_PLATFORM.md:800`]. Im
  Vergleichstreiber `K419` setzt `cf_axi_dds` beim Binden `DATA_SEL_DDS` (`cf_axi_dds.c:2145`) und `DATA_SEL_DMA` nur beim
  Einschalten eines DMA-Puffers (`:864`) — den es auf dem LibreSDR-DT nicht gibt (§7.2). openwifi setzt deshalb selbst
  `cf_axi_dds_datasel(priv->dds_st, -1, DATA_SEL_DMA)` in seinem Treiber (`OW/driver/sdr.c:2314`). **Ohne `sdr.ko` muss HNAP das
  Register selbst schreiben.** Stand des Treibers auf dem Board: OFFEN (O3, O5).
- Die Phasenlage zwischen `adc_valid_i0` und `dac_valid_i0` ist nach Reset fest, aber zunächst nicht definiert (der DAC-Zähler
  läuft ab Reset-Freigabe). Sie wird definiert, sobald Software Bit 0 von `0x79024044` schreibt (Sync, siehe oben): dann lädt der
  DAC-Zähler 32 Takte lang bei jedem `adc_valid_s` neu und läuft danach phasenstarr zum RX-Strobe. Ob der Board-Treiber diesen Sync
  auslöst (`cf_axi_dds_start_sync`, `K419/…/cf_axi_dds.c:338-342`): OFFEN — im Hochlauf selbst schreiben und die Phase in Stufe 0
  (§9.5) messen. Ohne Sync ist die Unschärfe bei R-facher PL-Dezimation < 1 AD9361-Abtastwert = 1/R eines 256-kHz-Abtastwerts.
- LVDS-Serialisierung: `tx_data` wird bei `dac_valid` übernommen und über `tx_data_sel` in 2 (1R1T) bzw. 4 (2R2T) Takten ausgegeben
  (`axi_ad9361_lvds_if.v:303-356`).
- `dac_dunf` ist ein **Eingang** der IP (Unterlaufmeldung, `axi_ad9361.v:162`).

### 4.4 Zwei openwifi-Besonderheiten, die beim Entkernen sonst unbemerkt mitgehen

1. **SPI läuft durch `xpu`.** `sys_ps7/SPI0_{SS,SCLK,MOSI}_O` gehen in `openwifi_ip/spi0_*` (`system.bd:6204` u. Nachbarnetze), die
   Stifte treibt `xpu_0/spi_{csn,sclk,mosi}` (`system.bd:6029`). `xpu` multiplext eigene 24-bit-SPI-Worte (`SPI_HIGH`/`SPI_LOW`) dazwischen,
   um beim Senden den TX-LO zu schalten (`OWHW/ip/xpu/src/spi.v:45-46,62-64`; `OWHW/boards/libresdr/ip_repo_gen.tcl:49-60`).
   Fällt `xpu` weg, muss SPI0 direkt an die Stifte (wie `TV2/scripts/create_bd.tcl`, `make_bd_intf_pins_external … SPI_0`).
2. **`gpio_status` hängt nicht am PS**, sondern an `rx_intf` (§2.2). Im Minimaldesign entweder an EMIO 39:32 oder offen lassen.

### 4.5 1R1T oder 2R2T für HNAP?

HNAP braucht einen Kanal. Zwei Wege:

| Weg | DT | `l_clk` bei f_s | Aufwand | Bewertung |
|---|---|---|---|---|
| **2R2T belassen**, nur Kanal 0 benutzen | unverändert (`adi,2rx-2tx-mode-enable`) | 4 × f_s | keiner am Kernel/DT | **empfohlen**: am Board erprobter Zustand (openwifi, `TV2`) |
| 1R1T | Zeile `kernel.patch:233` entfernen, neuer DTB | 2 × f_s | DT-Änderung; `TV2` hat diesen Zustand nicht gemessen | möglich, kein Gewinn |

Der zweite Kanal kostet nichts außer der halben Taktzahl je Abtastwert; er ist später als Diversity-Empfänger verfügbar
(`adc_data_i1/q1`, gültig mit `adc_valid_i0`).

---

## 5. Abtastrate: wie sie entsteht und wie man 256 kS/s erreicht

### 5.1 Was HNAP auf dem Pluto tatsächlich einstellt

1. Startskript lädt das AD9361-FIR: `cat /root/AD9361_256kSPS.ftr > …/iio:device1/filter_fir_config`
   (`HNAP/startup_scripts/S90transceiver.sh:5,16`).
2. `filter_fir_en = 1` für RX und TX (`HNAP/src/platform/pluto.c:335-341`).
3. **`ad9361-phy` `sampling_frequency = fs_hz * 8`** = 2 048 000 (`pluto.c:193`; `fs_hz = KHZ(256)`, `:287,293`).
4. **`cf-ad9361-lpc` / `cf-ad9361-dds-core-lpc` `sampling_frequency = fs_hz`** = 256 000 (`pluto.c:362-364`, Kommentar „Enable dec/int stage").
   Das schaltet im Pluto-FPGA den 8-fach-FIR-Dezimator/-Interpolator ein: der Treiber kennt nur die Faktoren `{1, 8}`
   (`K419/drivers/iio/adc/cf_axi_adc_core.c:40,308-328`) und schaltet sie über ein GPIO-Bit der IP
   (`ADI/projects/pluto/system_bd.tcl:266-267,302-303`: `up_adc_gpio_out → decim_slice → rx_fir_decimator/active`).
5. `rf_bandwidth` RX 1 703 632 Hz, TX 1 701 126 Hz (`pluto.c:286,292,192`).

Nebenbefund (für eine 1:1-Übernahme der Konfiguration relevant): `config.txt` schreibt `rx_bandwidth` und `ptt_delay_comp_us`
(`HNAP/config.txt:56-57`), der Code liest aber `rx_bandwdith` und `ptt_delay_comp` (`pluto.c:320,322`) — diese beiden Einträge der
Konfigurationsdatei wirken **nicht**; es gelten die Vorgaben aus `pluto.c:286,297`.

### 5.2 `AD9361_256kSPS.ftr` — trotz des Namens 2,048 MS/s

`HNAP/AD9361_256kSPS.ftr:4-10`:

```
# Data Sample Frequency = 2048000 Hz
TX 3 GAIN 0 INT 4
RX 3 GAIN -6 DEC 4
RTX 1048576000 65536000 32768000 16384000 8192000 2048000
RRX 1048576000 65536000 32768000 16384000 8192000 2048000
BWTX 1701126
BWRX 1703632
```

| Stufe | Takt | Faktor |
|---|---|---|
| BBPLL | 1 048,576 MHz | — |
| ADC / DAC | 65,536 MHz | BBPLL ÷ 16 |
| nach HB3 (R2/T2) | 32,768 MHz | ÷ 2 |
| nach HB2 (R1/T1) | 16,384 MHz | ÷ 2 |
| nach HB1 (RF/TF) | 8,192 MHz | ÷ 2 |
| nach FIR (RXSAMP/TXSAMP) | **2,048 MHz** | ÷ 4 (`DEC 4` / `INT 4`) |

Gesamt-Dezimation im Chip: **×32** (HB 2·2·2, FIR 4). Das FIR hat 128 Abgriffe (Zeilen 11-138), je Zeile `TX,RX` — der Treiber
liest `sscanf(line, "%d,%d", &txc, &rxc)` (`K419/drivers/iio/adc/ad9361.c:5515`). Koeffizientensumme **TX (Spalte 1) 124 472,
RX (Spalte 2) 127 770** (nachgerechnet, `scratch/07_check/check_fir_sums.py`; beide Sätze symmetrisch), RX-Gain-Feld −6 dB, TX 0 dB.
`TX 3` / `RX 3` ist die Kanalmaske (beide Kanäle).

Danach im Pluto-PL: **×8** über `ad_add_decimation_filter "rx_fir_decimator" 8 2 1 {61.44} {61.44} coefile_int.coe`
(`ADI/projects/pluto/system_bd.tcl:220-221`) bzw. `ad_add_interpolation_filter "tx_fir_interpolator" 8 2 1 {61.44} {7.68} coefile_int.coe` (`:205-206`; beide Richtungen
benutzen dieselbe Datei `util_fir_int/coefile_int.coe`):
Xilinx `fir_compiler`, 129 ganzzahlige 16-bit-Koeffizienten (`ADI/library/util_fir_int/coefile_int.coe`, Summe 131 074, Maximum 16 384;
`coefile_dec.coe` ist identisch), `Output_Width 16`, `Symmetric_Rounding_to_Zero`, `Data_Fractional_Bits 15`
(`ADI/projects/common/xilinx/adi_fir_filter_bd.tcl:37-60,145-168`). 2 048 000 / 8 = **256 000 S/s**.
Nachgerechnet: Σ|c| = 210 634 über alle 129 Koeffizienten; je Polyphase (Index mod 8) Σc = 16 383 … 16 385 und Σ|c| = 16 384 … 31 876
(`scratch/07_check/check_fir_sums.py`). Der Dezimator hat damit die Gleichverstärkung 131 074 ≈ 2^17, der Interpolator je Phase ≈ 2^14.
Die genaue Skalierung des `fir_compiler`-Ausgangs (welche Bits des Vollbreitenergebnisses auf 16 bit abgebildet werden) ist **OFFEN** —
sie bestimmt, ob HNAPs `/2048.0` und die AGC-Schwelle `agc_desired_rssi = -15` (`HNAP/config.txt:49`) hinter dem Pluto-FIR dieselbe
Pegelreferenz sehen wie direkt am `axi_ad9361`-Port.

### 5.3 Warum der AD9361 256 kS/s nicht selbst kann

- `MIN_ADC_CLK = 25 MHz` (`K419/drivers/iio/adc/ad9361_regs.h:2795`; `LIBAD/ad9361_calculate_rf_clock_chain.c:12`).
- Größte Dezimation im Chip: HB3 ≤ 3, HB2 2, HB1 2, FIR ≤ 4 = **48** (`LIBAD/…/ad9361_calculate_rf_clock_chain.c:138-144,183`).
- Untergrenze der Datenrate: `MIN_DATA_RATE = MIN_ADC_CLK / 48` = **520 833 S/s** (`LIBAD/…:22`); der Treiber meldet als kleinsten
  Wert `MIN_ADC_CLK / (12 * int_dec)` (`K419/…/ad9361.c:7995,8011`), also 520 833 S/s mit FIR ÷4 und 2 083 333 S/s ohne FIR.
- 256 000 < 520 833 → **nicht einstellbar**; auch 512 000 nicht.

### 5.4 Die Wahl für das LibreSDR: AD9361-Rate = R × 256 kS/s, R in der PL

Zulässig ist jedes R ≥ 3 (768 kS/s ≥ 520,8 kS/s). In 2R2T-LVDS gilt `l_clk = 4 · R · 256 kHz`, und je 256-kHz-Abtastwert stehen
`4 · R` `l_clk`-Perioden zur Verfügung:

| R (PL) | AD9361 f_s | `l_clk` (2R2T) | `l_clk`-Perioden je `adc_valid` | je 256-kHz-Abtastwert | je OFDM-Symbol (68 Abtastwerte) | Bemerkung |
|---:|---:|---:|---:|---:|---:|---|
| 3 | 768 kS/s | 3,072 MHz | 4 | 12 | 816 | kleinste ganzzahlige Rate |
| 4 | 1,024 MS/s | 4,096 MHz | 4 | 16 | 1 088 | |
| **8** | **2,048 MS/s** | **8,192 MHz** | **4** | **32** | **2 176** | **wie HNAP/Pluto; `.ftr` unverändert verwendbar** |
| 16 | 4,096 MS/s | 16,384 MHz | 4 | 64 | 4 352 | |
| 32 | 8,192 MS/s | 32,768 MHz | 4 | 128 | 8 704 | |

(68 = `nfft 64 + cp_len 4`, `HNAP/config.txt:7-8`. In 1R1T halbieren sich `l_clk` und die Periodenzahlen.)

Randbedingung des Treibers: `DATA_CLK` muss in der Taktkette vorkommen — gleich `ADC/{1,2,3}` oder `R2 >> {1,2,3,4}`
(`K419/…/ad9361.c:4057-4066`). Für R = 8 mit der HNAP-`.ftr`: `DATA_CLK` = 8,192 MHz = `R2 (32,768 MHz) >> 2` ✓. Für die anderen Zeilen
ist eine passende Kette zu wählen und am Board zu prüfen (**OFFEN**).

**Empfehlung R = 8** (AD9361 2,048 MS/s, `AD9361_256kSPS.ftr`, `rf_bandwidth` wie HNAP): identische analoge und Chip-digitale
Vorfilterung wie das Referenzsystem; der PL-Teil ersetzt genau den Pluto-FIR-Block. Der ×8-Dezimator/-Interpolator ist ein eigener,
kleiner Block (`hnap_rate`), **außerhalb** des gegen die C-Referenz bitgenau zu prüfenden PHY — die C-Referenz
(`platform_simulation`) beginnt und endet bei 256 kS/s. Sein Filter ist frei wählbar; für Vergleichbarkeit mit Luftaufzeichnungen vom
Pluto bietet sich `coefile_int.coe` (129 Abgriffe) an.

**Timing in `l_clk`-Perioden bei R = 8 (2R2T):** `adc_valid_i0` alle 4 Perioden (488,28 ns); ein 256-kHz-Abtastwert = 32 Perioden
(3,90625 µs); ein OFDM-Symbol = 2 176 Perioden (265,625 µs). Ob 32 Perioden je Abtastwert für die PHY-Kette in der `l_clk`-Domäne
reichen oder die Verarbeitung nach `FCLK_CLK0` (100 MHz, 390,625 Takte je Abtastwert — **nicht ganzzahlig**, daher nie als Zeitbasis)
ausgelagert wird, entscheidet die PHY-Architektur (§9.3, OFFEN).

`l_clk` = 8,192 MHz ist auf dieser Platine nicht gemessen; gemessen sind 18,432 MHz (`TV2`) und 160 MHz (openwifi, 40 MS/s × 4).
Im Pfad liegt nur `IBUFGDS + BUFG` (keine Mindestfrequenz), die IDELAY-Referenz ist unabhängig (200 MHz). Ob der AD9361 bei
8,192 MHz `DATA_CLK` das `dig_tune` des Treibers besteht: am Board zu prüfen (**OFFEN**).

Was `dig_tune` im Vergleichstreiber `K419` tatsächlich tut (auf dem Board-Kernel zu bestätigen, O3): beim Binden von `cf_axi_adc`
läuft es mit `max_freq = 61 440 000` (weil das ID-Register der IP 0 liest) und stellt dafür nacheinander **25, 40 und 61,44 MS/s**
ein (`ad9361_conv.c:452,465-468,697-698`) — also nicht bei der HNAP-Rate; das Ergebnis wird gespeichert. Bei jedem späteren
Ratenwechsel mit eingeschaltetem FIR läuft es erneut bei der dann gültigen Rate, ohne das Ergebnis zu speichern
(`ad9361_dig_tune(phy, 0, SKIP_STORE_RESULT)`, `ad9361.c:4148-4151`); mit `max_freq = 0` gilt ein Fehlschlag nicht als Fehler
(`ad9361_conv.c:623-624`), es werden dann die gespeicherten Verzögerungen zurückgeschrieben (`:621-622,627-629`). Der LibreSDR-DT
setzt `adi,digital-interface-tune-skip-mode = <0>` (RX und TX abstimmen, `kernel.patch:223`) und die Startwerte
`adi,rx-data-delay = <4>`, `adi,tx-fb-clock-delay = <7>` (`kernel.patch:230-231`).

### 5.5 Wo die Rate im laufenden System gesetzt wird

sysfs des `ad9361-phy`: `in_voltage_sampling_frequency` / `out_voltage_sampling_frequency` (openwifi: 40 000 000,
`OW/user_space/rf_init.sh:61-63`), `filter_fir_config`, `in_voltage_filter_fir_en` (`rf_init.sh:72-76`). Die DT-Vorgabe
`adi,rx-path-clock-frequencies = <983040000 245760000 122880000 61440000 30720000 30720000>` (`kernel.patch:243`, hexadezimal dort) ist
nur der Startwert (30,72 MS/s). Reihenfolge-Falle: liegt die Rate unter 25 MHz/12, muss das FIR **vor** dem Setzen der Rate aktiv sein
(`LIBAD/ad9361_baseband_auto_rate.c:118-125,145-168`).

**[Korrektur]** (AP-54, AP-52) Der Ort der Ratensetzung bleibt `sw/hnap_up.sh` (`docs/abweichungen/ap52.md` §9): in
Konfiguration #1 und #2 (H4, H6) setzt es `filter_fir_config` und `in_out_voltage_filter_fir_en` **vor** der Rate
2 048 000 und liest jeden Wert zurück (Rate und LOs mit ±100 Hz). Ob der Treiber Rate, FIR-Schalter und
RF-Bandbreiten genau so zurückliest, ist nur am Gerät klärbar (sonst Abbruch 7 = Befund M3).

---

## 6. PS-Konfiguration (aus `OWHW/boards/libresdr/src/system.bd`, Zelle `sys_ps7`, ab Zeile 407)

| Thema | Wert | Zeile |
|---|---|---|
| Bauform | `clg400` | 1131 |
| PS-Quarz | 50,0 MHz (`PCW_CRYSTAL_PERIPHERAL_FREQMHZ`); DT `ps-clk-frequency = <50000000>` (`kernel.patch:479`, `u-boot.patch:124-126`) | 498 |
| CPU | 667 MHz Soll, 650 MHz Ist | 483, 414 |
| DDR | `MT41K256M16 RE-125`, 32 bit, 534 MHz Soll / 525 MHz Ist, Training Write-Level/Read-Gate/Data-Eye an | 1257, 1239, 1254, 1224, 1260-1266 |
| DDR-Laufzeiten | `DQS_TO_CLK_DELAY_0..3` = 0,048 / 0,050 / 0,249 / 0,249; `BOARD_DELAY0..3` = 0,241 / 0,240 / 0,216 / 0,217 | 1242-1252, 1227-1237 |
| RAM-Größe | `PCW_DDR_RAM_HIGHADDR = 0x3FFFFFFF` (1 GiB); DT `memory reg = <0x0 0x40000000>` (`kernel.patch:599-602`) | 501 |
| Bankspannungen | Bank 0 LVCMOS 3.3 V, Bank 1 LVCMOS 1.8 V | 1134, 1137 |
| FCLK0 | 100 MHz, Port an | 615, 624 |
| FCLK1 | 200 MHz, Port an, BUFG | 618, 627, 549, 612 |
| FCLK2 | Port **aus**; nur `FCLK_RESET2_N` an | 552, 591 |
| Peripherie | QSPI, ENET0, SD0, UART0, SPI0 (EMIO), GPIO (MIO + 64 EMIO); USB0, UART1, SPI1, ENET1, TTC0 aus | 585, 576, 594, 603, 597/1191, 582/564/633, 609, 606, 600, 579, 1203 |
| AXI-Master | `M_AXI_GP0` (Netz `S00_AXI_1` → `axi_cpu_interconnect`), `M_AXI_GP1` (→ `openwifi_ip/S00_AXI`) | 5622, 1284/5628 |
| AXI-Slaves | `S_AXI_HP3` (DMA 0), `S_AXI_ACP` (DMA 1); HP1/HP2 aus | 1296/5658, 1287/5652, 1290-1293 |
| Interrupts | `IRQ_F2P` 16 bit über `sys_concat_intc`; **`PCW_IRQ_F2P_MODE = REVERSE`** (wie alle ADI-Zynq-Designs, `ADI/projects/pluto/system_bd.tcl:68`, `ADI/projects/adrv9364z7020/common/adrv9364z7020_bd.tcl:89`) | 648, 651, 5593, 6113 |

Adresskarte (`system.bd:6399-6455`): `0x41600000` `axi_iic_main` (4K), `0x79020000` `axi_ad9361` (64K) — beide über GP0;
`0x80400000`/`0x80410000` AXI-DMA, `0x83C00000…0x83C50000` openwifi-Kerne — alle über GP1.

Interrupt-Belegung (`system.bd`, Netze ab 5678): `In0, In8, In9, In10, In15` = GND; `In1` `rx_pkt_intr`; `In2` `axi_dma_1/mm2s`;
`In3` `axi_dma_1/s2mm`; `In5` `tx_itrpt`; `In6` `axi_dma_0/mm2s`; `In7` `axi_dma_0/s2mm`; `In11` `gps_pps_irq`; `In14` `iic2intc_irpt`.
Der DT bildet `In1` auf `<0 30 …>` ab (`rx_intf`: `interrupts = <0 29 1 0 30 1>` mit Namen `"not_valid_anymore", "rx_pkt_intr"`,
`kernel.patch:772-774`), also **`IRQ_F2P[n]` ↔ DT-SPI-Nummer `29 + n` für n = 0…7**. Unstimmigkeit im Bestand: `axi_iic_main` hängt an
`In14`, der DT nennt `<0 0x37 4>` = 55 (`kernel.patch:619`) — in der ADI-Zählung gehörte zu `In14` die 58
(vgl. `/home/kevin/Original/ADI/system-user.dtsi`, `interrupts = <0 58 4>` für dasselbe IIC). Für HNAP ohne Belang, aber ein Hinweis,
dass der DT nicht gegen das Blockdesign geprüft ist. `In4`, `In12`, `In13` sind unbeschaltet.

**Falle für ein Design mit weniger als 16 Interrupt-Leitungen:** Die Zuordnung „`IRQ_F2P[n]` ↔ SPI `29 + n`" gilt nur, weil hier alle
16 Leitungen belegt sind. Der PS7-Wrapper legt bei `C_NUM_F2P_INTR_INPUTS == 16` die Leitungen 1:1 an; bei weniger Leitungen im Modus
`DIRECT` an die **unteren** Bits (`{null, IRQ_F2P}`), im Modus `REVERSE` an die **oberen** (`{IRQ_F2P, null}`)
(`processing_system7_v5_5_processing_system7.v:1389-1403`, gelesen in
`TV2/build/vivado/tetra_zynq_phy.gen/sources_1/bd/tetra_system/ip/tetra_system_sys_ps7_0/hdl/verilog/`). Mit dem aus openwifi
übernommenen `REVERSE` und nur einer Leitung landet `IRQ_F2P[0]` also auf internem Bit 15, mit zwei Leitungen auf Bit 14/15.
Die Bits 8…15 gehören nach den auskommentierten ADI-Knoten zu den SPI-Nummern 52…59 (`ps-13` ↔ `<0 0x39 0>` = 57, `ps-12` ↔
`<0 0x38 0>` = 56; `kernel.patch:640,663`, `ADI/projects/pluto/system_bd.tcl:341-342`). **Für HNAP deshalb entweder
`PCW_IRQ_F2P_MODE = DIRECT` setzen (dann `IRQ_F2P[0]` ↔ SPI 29) oder bei `REVERSE` mit N Leitungen `IRQ_F2P[i]` ↔ SPI `60 − N + i`
in den DT eintragen** (N = 1: 59). Die GIC-Nummern selbst (SPI 29…36 ↔ ID 61…68, SPI 52…59 ↔ ID 84…91) stehen nicht im Baum,
nur im Zynq-Handbuch → am Board mit `/proc/interrupts` gegenprüfen.

**Wichtig für ein eigenes Blockdesign:** Die PS-Parameter wirken nur über den FSBL (`ps7_init`), nicht über den Bitstrom. Wird der
Bitstrom zur Laufzeit über den FPGA-Manager geladen (§7.3), bleibt die PS-Konfiguration die des Boot-Abbilds. `TZP`/`TV2` setzen in
ihrem `create_bd.tcl` weder den 50-MHz-Quarz noch das DDR-Bauteil (`TV2/scripts/create_bd.tcl:90-130`) — das funktioniert dort nur,
weil der FSBL aus dem openwifi-Abbild stammt. Soll aus dem HNAP-`.xsa` je ein FSBL/BOOT.BIN entstehen, **muss** der vollständige
Parametersatz aus `system.bd:407-1331` übernommen werden (mindestens Zeilen 498, 1131-1137, 1224-1269, alle `PCW_MIO_*`).

---

## 7. Boot- und Linux-Seite

### 7.1 Was vorhanden ist

- `LSDR` enthält nur zwei Patches gegen leere Submodule (`analogdevicesinc/linux` @ `1bbe32f`, `Xilinx/u-boot-xlnx` @ `38eb17f`,
  `git submodule status`). Kernelversion: aus dem Baum nicht ablesbar → OFFEN [Sekundär: „OpenWiFi-Linux 5.10", `TV2/docs/spec/01_PLATFORM.md:62`].
- `kernel.patch` legt an: `arch/arm/boot/dts/zynq-libresdr.dts` (819 Zeilen, **flach, mit numerischen phandles**, kein `#include`) und
  `arch/arm/configs/zynq_libresdr_defconfig` (570 Zeilen).
- `u-boot.patch`: eigener DTS, `zynq_libresdr_defconfig`, SD-Boot: `fatload mmc 0 0x3000000 uImage`, `fatload mmc 0 0x2A00000 system.dtb`,
  `bootm`, `root=/dev/mmcblk0p2` (`u-boot.patch:303-308`).
- Fertiges SD-Abbild nur als externer Link (`LSDR/README.md:8-11`); im Baum liegt keines.

### 7.2 Relevante Devicetree-Knoten (`kernel.patch`)

| Knoten | Zeile | Inhalt |
|---|---|---|
| `fpga-full` | 52-58 | `fpga-region`, `fpga-mgr = <0x4>` (devcfg, 513-523) |
| `spi@e0006000` / `ad9361-phy@0` | 203-323 | `compatible = "adi,ad9361"` (Modell im Kopf: „LibreSDR Rev.5 (Z7020/AD9363)", Zeile 28), `spi-max-frequency = 10 MHz`, `adi,digital-interface-tune-skip-mode = 0` (223), `adi,pp-tx-swap-enable`/`adi,pp-rx-swap-enable` (224-225), `adi,rx-frame-pulse-mode-enable` (226), `adi,lvds-mode-enable` (227), `adi,rx-data-delay = 4`, `adi,tx-fb-clock-delay = 7` (230-231), `adi,2rx-2tx-mode-enable` (233), `adi,frequency-division-duplex-mode-enable` (234), `adi,rx-rf-port-input-select = 0`, `adi,tx-rf-port-input-select = 0` (235-236), Startwerte RF-Bandbreite 18 MHz, RX-LO 2,4 GHz, TX-LO 2,45 GHz, TX-Dämpfung 10 dB (237-242), GPIOs (313-317) |
| `clkc@100` | 472-482 | `fclk-enable = <0xf>` (476): alle vier FCLK bleiben an, auch ohne DT-Verbraucher — wichtig für FCLK1 (IDELAY-Referenz) |
| `clocks/ad9364_clkin` | 830-838 | Referenz **40 MHz**, `adjustable-clock` |
| `fpga-axi@0` | 609-827 | `simple-bus`; darin `i2c@41600000`, die openwifi-Kerne, zwei `xlnx,axi-dma-1.00.a`, `cf-ad9361-lpc@79020000` (811), `cf-ad9361-dds-core-lpc@79024000` (819) |
| ADI-DMA `dma@7c400000`/`7c420000` | 636-680 | **auskommentiert** — der IIO-Pufferpfad (`iio_buffer`, libiio-Streaming) existiert auf dem LibreSDR-openwifi-Abbild nicht; `cf-ad9361-lpc` hat keine `dmas` (814-815) |
| `usb@e0002000` | 562-572 | `status = "disabled"` |

Kernel-Konfiguration (`kernel.patch`): `CONFIG_AD9361=m` (1344 — der Treiber ist ein **Modul**), `CONFIG_CF_AXI_DDS=y` (1358),
`CONFIG_AXI_DMAC=y` (1307), `CONFIG_XILINX_DMA=m` (1309), `CONFIG_UIO=y`, `CONFIG_UIO_PDRV_GENIRQ=y` (1311-1312),
`CONFIG_FPGA=y`, `CONFIG_FPGA_MGR_ZYNQ_FPGA=y` (1382-1383), `CONFIG_TUN=y` (1121 — TAP für HNAP vorhanden), `CONFIG_GPIO_SYSFS=y` (1167),
`CONFIG_CMA_SIZE_MBYTES=128` (1399), `CONFIG_MAC80211=m` (1072), `CONFIG_SPI_SPIDEV=y` (1164). Ein `CONFIG_OF_OVERLAY` ist im Patch
**nicht** gesetzt (kein Treffer) → DT-Overlays zur Laufzeit: OFFEN, nicht voraussetzen. Ebenfalls **kein Treffer: `CONFIG_CF_AXI_ADC`**
— im Vergleichskernel `K419` ist das ein eigenes Kconfig-Symbol, das `CONFIG_AD9361` nicht auswählt
(`K419/drivers/iio/adc/Kconfig:281-286,314-317`), während `load_fpga_img.sh` den Treiber `cf_axi_adc` voraussetzt (§7.3). Wie der
Board-Kernel (`analogdevicesinc/linux` @ `1bbe32f`) das auflöst, ist aus dem Baum nicht ablesbar → **OFFEN**, am Board
`ls /sys/bus/platform/drivers/cf_axi_adc` prüfen.

**[Korrektur]** (docs/11 R7, :710; AP-55) Am Board-Kernel ist `CONFIG_CF_AXI_ADC=y` eingebaut (O14). `kernel.patch` passt
nicht zum Board-Kernel `5.10.0-98248-g1bbe32fa5182` (docs/11:266-268, :695); ein DT-Eintrag geht vom **laufenden DT**
des Abbilds aus (`/boot` bzw. `/proc/device-tree`), nicht von `kernel.patch`. `CONFIG_OF_OVERLAY` ist am Gerät aus
(docs/11:703). H0 (`sw/inbetriebnahme/h0_inventur.sh`) liest `CONFIG_UIO`, `CONFIG_UIO_PDRV_GENIRQ`, `CONFIG_TUN` und
`CONFIG_OF_OVERLAY` am Gerät, bevor etwas geändert wird.

Bootargumente: der Kernel-DT nennt `console=ttyPS0,115200 root=/dev/mmcblk0p2 rw earlyprintk rootfstype=ext4 rootwait`
(`kernel.patch:605`), U-Boot setzt zusätzlich `clk_ignore_unused cpuidle.off=1` (`u-boot.patch:305`).

### 7.3 Bitstrom laden

openwifi lädt zur Laufzeit: `echo 0 > /sys/class/fpga_manager/fpga0/flags`, `.bit.bin` nach `/lib/firmware`, Name nach
`fpga0/firmware` (`OW/user_space/load_fpga_img.sh:36-41`), danach `ad9361` an `spi0.0` und `cf_axi_adc` an `79020000.cf-ad9361-lpc`
neu binden (`:58-83`), weil das Laden die IP-Register zurücksetzt. Das Neu-Binden von `cf_axi_dds` ist dort **auskommentiert**
(`:67-74`); die DAC-Register `0x4048` (R1_MODE) und `0x404c` (RATE) schreibt im Vergleichstreiber ohnehin `ad9361_post_setup` über
`cf_axi_adc` (`K419/…/ad9361_conv.c:666-683`), `dac_data_sel` schreibt dabei niemand (§4.3). `.bit → .bit.bin` mit `bootgen -process_bitstream bin`
[Sekundär: `TV2/Makefile:891-892`]. `TV2` lädt den Bitstrom **zweimal** (vor und nach der AD9361-Konfiguration), weil das Board sonst
reproduzierbar hängt; Ursache dort ausdrücklich offen [Sekundär: `TV2/docs/spec/01_PLATFORM.md:794-799,823-833`].

**[Korrektur]** (docs/11 F1, F2, R2; AP-54) HNAP lädt wie TETRA **zweimal** – vor dem Treiber (H1) und nach der ersten
AD9361-Konfiguration (H5) – und bindet **nicht** neu wie `load_fpga_img.sh`: `ad9361` wird nur geladen und gebunden,
wenn kein `ad9361-phy` existiert (`insmod` idempotent, `spidev` lösen, `ad9361` binden; ein Bind-Fehler wird nur
gemeldet, Erfolg zählt nur an `ad9361-phy`); ein gebundener Treiber wird nie gelöst, der ADC-Kerntreiber
`cf_axi_adc` wird nicht gebunden. Die ADI-Kernregister (RSTN, Kanalwert, RATE, `dac_data_sel`) setzt
`hnapctl adi-setup` selbst (§9.4 [Korrektur]). Nach jedem Laden prüft `hnap_up.sh` `fpga0/state` und `hnapctl rd ID`.

### 7.4 Einen eigenen PL-Kern einbinden

Drei Wege, aufsteigend im Aufwand:

1. **`/dev/mem` + `mmap`** auf die AXI-Lite-Apertur — kein DT-Eintrag, kein Treiber; so macht es `TV2` (`TV2/sw/hal/tetra_hal.c:229-234`),
   ohne Interrupt (Abfrage). Voraussetzung: nie zugreifen, bevor `fpga0/state == operating`.
2. **UIO** (`generic-uio`): Knoten unter `fpga-axi@0`, z. B.

   ```dts
   hnap_phy@43c00000 {
       compatible = "generic-uio";
       reg = <0x43c00000 0x10000>;
       interrupt-parent = <0x1>;          /* GIC, phandle 0x1: kernel.patch:154-161 */
       interrupts = <0x0 29 0x4>;          /* IRQ_F2P[0] NUR bei PCW_IRQ_F2P_MODE = DIRECT oder 16 Leitungen;
                                              bei REVERSE und 1 Leitung: 59 (§6) */
       clocks = <0x2 0xf>;                 /* fclk0: Index 15 in clock-output-names, kernel.patch:477 */
   };
   ```

   `UIO_PDRV_GENIRQ` ist im Kernel (`kernel.patch:1312`). Dass `generic-uio` nur mit dem Bootargument
   `uio_pdrv_genirq.of_id=generic-uio` bindet, ist Kernel-Wissen und im Baum **nicht belegt** (die Bootargumente in
   `u-boot.patch:305` enthalten es nicht) → am Board zu prüfen. Vorlage für Knoten dieser Art: `/home/kevin/claude-ralph/tetra-bs/dts/tetra_pl_overlay.dtsi:53-68`.
   Weil der Board-DTS flach ist, wird der Knoten in `zynq-libresdr.dts` eingetragen und `system.dtb` neu gebaut (kein Overlay).
3. **AXI-DMA + Kerneltreiber** wie openwifi (`xlnx,axi-dma-1.00.a`-Knoten `kernel.patch:699-754`, Client-Knoten mit `dmas`/`dma-names`
   `:682-690`, Treiber `OW/driver/sdr.c`). Für HNAP **nicht nötig**: die Nutzdatenrate liegt unter 1 Mbit/s (32 Datenträger × ≤ 8 bit je
   265,625 µs), und Rohabtastwerte bei 256 kS/s sind 1 MB/s (2 × 16 bit) — beides trägt ein AXI-Stream-FIFO mit Interrupt.

Empfehlung §9.4.

**[Korrektur]** (AP-55; docs/11 R7, B13) Reihenfolge für AP-60: zuerst Weg 1 (`hnap_pl -d mem`, `/dev/mem`), UIO (Weg 2) erst nach
stabilem Betrieb (docs/11:889-890); der Knoten wird in das laufende DT eingetragen (§7.2 [Korrektur]), die
Bootpartition vorher gesichert; Kopf von `sw/dt/hnap_uio.dtsi` entsprechend, Knoten unverändert. Die IRQ-Nummer
(`/proc/interrupts`) und die UIO-Bindung sind erst in diesem Schritt am Gerät zu klären (O4, O13).

---

## 8. Build-Flow des Bestands

### 8.1 openwifi-hw (`OWHW/README.md:36-79`)

1. `./prepare_adi_lib.sh $XILINX_DIR` — Submodul `adi-hdl` auf `hdl_2021_r2`, `make` der Bibliothek mit `ADI_IGNORE_VERSION_CHECK=1`
   (`OWHW/prepare_adi_lib.sh:28,32,34`).
2. `./prepare_adi_board_ip.sh $XILINX_DIR $BOARD_NAME` — baut das ADI-Referenzprojekt an; **`libresdr` fehlt im Commit** in der
   Board-Liste (`OWHW/prepare_adi_board_ip.sh:35`), lokal nachgetragen (`git diff` in `OWHW-L`: → `adrv9364z7020/ccbob_lvds`).
3. `./get_ip_openofdm_rx.sh` — Submodul `ip/openofdm_rx`, Zweig `dot11zynq`.
4. `cd boards/libresdr; ../create_ip_repo.sh $XILINX_DIR` → `vivado -source ./ip_repo_gen.tcl`: paketiert `openofdm_rx`, `openofdm_tx`,
   `rx_intf`, `tx_intf`, `xpu`, `side_ch` nach `ip_repo/`, erzeugt `clock_speed.v` (`NUM_CLK_PER_US 100`, `SMALL_FPGA`),
   `fpga_scale.v`, `has_side_ch_flag.v`, `spi_command.v`, `openwifi_hw_git_rev.v` (`OWHW/boards/libresdr/ip_repo_gen.tcl:6-61,70-132`;
   Paketierung `OWHW/boards/package_ip.tcl`).
5. In Vivado `source ./openwifi.tcl`: Projekt `openwifi_libresdr`, IP-Pfade `../../adi-hdl/library` + `ip_repo/` (`openwifi.tcl:185`),
   Quellen `ad_iobuf.v`, `system_wrapper.v`, `system.bd`, `system_top.v` (`:192-202`), XDC (`:319`), Strategie
   `Performance_ExplorePostRoutePhysOpt` (`:506`), am Ende BD öffnen, `FREQ_HZ 40 MHz`, `clk_wiz` setzen, IP-Upgrade (`:1153-1165`).
   **Das Skript startet keine Läufe** — „Generate Bitstream" und „Export Hardware" von Hand (`README.md:67-73`).
6. `boards/sdk_update.sh` kopiert `system_top.xsa` (`OWHW/boards/sdk_update.sh:29`).

`ip/connect_openwifi_ip.tcl` wird von **keinem** dieser Skripte gelesen und passt nicht zum LibreSDR-Design (es nennt
`axi_ad9361_dac_dma`, das es dort nicht gibt; `OWHW/ip/connect_openwifi_ip.tcl:3-5`). Es ist ein Rezept für das Einhängen der Hierarchie
`openwifi_ip` in ein frisches ADI-Design, kein Teil des Baus.

Werkzeugversionen sind im Bestand uneinheitlich: README 2021.1 (`:39`), `create_vivado_proj.sh` 2021.1 (`:44`), `create_ip_repo.sh` und
`prepare_adi_lib.sh` **2023.2** (`:63`, `:32`), `system.bd` gespeichert mit 2023.2 (`system.bd:9`), ADI-Bibliothek verlangt 2021.2
(`ADI/scripts/adi_env.tcl:14`), lokal gebaut mit **2022.2** (`OWHW-L/boards/libresdr/vivado.log:2`). Lokal ist die ADI-Bibliothek
paketiert vorhanden (73 `component.xml`, darunter `ADI/library/axi_ad9361/component.xml`); `TV2` baut dagegen erfolgreich mit 2022.2 und
warnt, dass 2022.2 die Bibliothek **nicht selbst neu paketieren** kann [Sekundär: `TV2/scripts/create_bd.tcl:36-49`, `TV2/toolchain.conf`].

### 8.2 tetra-zynq-phy / tetra-v2

Skriptgeneriertes Blockdesign (kein versioniertes `.bd`), eigener Entwurf als **Modulreferenz**
(`create_bd_cell -type module -reference …`, mit `set_param ips.enableInterfaceArrayInference false`,
`TZP/scripts/create_bd.tcl:270-271`), globale Synthese (`SYNTH_CHECKPOINT_MODE None`), Batch-Lauf bis zum Bitstrom
(`TZP/scripts/vivado_build.tcl:173-320`; `TV2/scripts/build_hw.tcl`). `TV2`-Blockdesign: `sys_ps7`, `sys_rstgen`, `axi_ic_ctrl` (1→2),
`axi_ad9361_0`, Entwurf — sonst nichts (`TV2/scripts/create_bd.tcl:15-33`).

### 8.3 HNAP-Bau **[Korrektur]**

- **Board-Bau** (AP-41, neu gebaut in AP-42): `make -C tb/ap41 all` (Vivado 2022.2, `board/scripts/create_bd.tcl` und
  `build_hw.tcl` nach dem `TV2`-Muster aus §8.2), Erzeugnisse `tb/ap41/build/out/hnap_libresdr.{bit,bit.bin,xsa}`;
  Frischenachweis `tb/ap41/build/out/quellen.sha256` (der Bitstrom gilt nur, solange `sha256sum -c` besteht);
  zusätzlich `report_io` (`io.rpt`).
- **PS-Software für das Board** (AP-53; docs/11 R8): `make -C sw arm-static` baut `hnap_pl`, `hnapctl`, `iqcap`,
  `iqplay` statisch für armv7-a (`-march=armv7-a -pthread -static` wie `TV2/sw/Makefile:249`) mit dem Vitis-gcc
  `arm-xilinx-linux-gnueabi` 11.2.0; Triplett und Version werden vor jedem Übersetzen geprüft wie
  `TV2/toolchain.conf:80-87` (R-15-05). Erzeugnisse `sw/build/arm_static/`. Keine Bibliothek des Geräts nötig;
  ein Probelauf ohne Gerät ist nicht möglich (kein `qemu-arm`).
- **Übertragung** (AP-55): `sw/inbetriebnahme/uebertrage.sh` nach `TV2/deploy/installiere.sh:210-224`.

---

## 9. Empfehlung: die minimale HNAP-Plattform

### 9.1 Basis: skriptgeneriertes Minimal-Blockdesign nach `TV2`-Muster, Board-Fakten aus openwifi-libresdr

| Kandidat | Bewertung |
|---|---|
| **openwifi-libresdr `system.bd` entkernen** | **Nicht empfohlen als Blockdesign-Basis.** (a) Taktkette trägt bei HNAP-Raten nicht (§3.2); (b) `rx_intf`/`tx_intf` sind fest 40→20 MS/s und tragen 802.11-Metadaten, SPI läuft durch `xpu` (§4.4) — nach dem Entkernen bleiben PS7, `axi_ad9361`, Interconnect übrig, also genau das Minimaldesign; (c) das `.bd` ist ein Vivado-2023.2-Artefakt, lokal mit 2022.2 und Fremdzellen überschrieben (§1.3); (d) es gibt hier kein gebautes Ergebnis. **Weiterverwenden:** `system.xdc` (Stifte), PS7-Parametersatz, `system_top.v` (EMIO-Zuordnung), DT/Kernel/U-Boot aus `LSDR`; `openofdm_rx/tx` als DSP-Spender bleibt davon unberührt |
| ADI-Standarddesign (`adrv9364z7020/ccbob_lvds` bzw. Pluto-Struktur mit `axi_dmac`, cpack/upack, FIR ×8) | Als **eigene Variante für Phase P0** sinnvoll (§9.5), nicht als Träger des PHY-Kerns: `axi_dmac`/cpack/upack/`util_wfifo`/`util_clkdiv` sind für den PL-PHY Ballast |
| **`TV2`-Minimaldesign** (PS7 + `proc_sys_reset` + AXI-Interconnect + `axi_ad9361` + eigener Kern als Modulreferenz) | **Empfohlen.** Auf genau dieser Platine mit Vivado 2022.2 gebaut und betrieben, `l_clk` niedriger Frequenz erprobt, `axi_ad9361/clk = l_clk` korrekt, kein MMCM. `TZP` (V1) **nicht** als Vorlage — falscher IP-Kerntakt (§3.3), tote DMA |

### 9.2 Welche Kerne bleiben

| Zelle | Parameter / Anschluss | Herkunft |
|---|---|---|
| `sys_ps7` | vollständiger Parametersatz aus `OWHW/…/system.bd:407-1331`; zusätzlich nur `M_AXI_GP0`; HP/ACP/GP1 aus; `IRQ_F2P` 1…2 bit **mit `PCW_IRQ_F2P_MODE = DIRECT`** (abweichend von openwifi, §6); FCLK0 100 MHz, FCLK1 200 MHz; SPI0 EMIO; GPIO EMIO 64 | openwifi (Werte), `TV2` (Struktur) |
| `sys_rstgen` | `proc_sys_reset` an FCLK0 / `FCLK_RESET0_N` | beide |
| `axi_ic_ctrl` | 1 → 2 (später 3): `hnap_phy`, `axi_ad9361`, optional IQ-Mitschnitt-FIFO | `TV2` |
| `axi_ad9361_0` | `CMOS_OR_LVDS_N 0`, `MODE_1R1T 0`, `MIMO_ENABLE 1`, `USE_SSI_CLK 1`, `TDD_DISABLE 1`, `DAC_DDS_DISABLE 1`, `ADC_INIT_DELAY 30`, `IODELAY_CTRL 1`, `DELAY_REFCLK_FREQUENCY 200`; `clk = l_clk`; `delay_clk = FCLK1`; Adresse `0x79020000` (der DT erwartet sie dort, `kernel.patch:811`) | `system.bd:1463-1518`, `TV2/scripts/create_bd.tcl:164-181` |
| `hnap_top_0` | Modulreferenz, §9.3 | neu |

**Entfallen** gegenüber openwifi: `openwifi_ip` komplett (inkl. 2 × `axi_dma`, 3 Interconnects), `clk_wiz_0`, `util_ad9361_divclk*`,
`util_ad9361_adc_fifo`, `util_ad9361_adc_pack`, `axi_ad9361_dac_fifo`, `util_ad9361_dac_upack`, `util_ad9361_tdd_sync`, `axi_iic_main`
(PS-I2C0 über EMIO, falls I2C gebraucht wird — die im DT genannten `ad7291`/`eeprom` sind ADI-Referenzbausteine, ihre Existenz auf
dem LibreSDR ist OFFEN), `sys_concat_intc` (16-fach) → 1…2 Interrupts direkt.

`TDD_DISABLE = 1` bedeutet: `enable`/`txnrx` folgen `up_enable`/`up_txnrx` (`axi_ad9361_lvds_if.v:414-422`). Der DT stellt FDD ein
(`kernel.patch:234`); HNAP nutzt getrennte DL/UL-Frequenzen (439,7 / 434,9 MHz, `HNAP/config.txt:10-11`), FDD-ENSM passt also. Soll der
PHY den Sender slotgenau tasten (Halbduplex-Client, heute PTT), sind `up_txnrx`/`up_enable` oder ein `gpio_ctl`-Bit vom `hnap_top`
zu treiben statt von EMIO — Entwurfsentscheidung, **OFFEN**. **[Korrektur]** entschieden (AP-42; docs/11 F6):
`up_enable`/`up_txnrx` bleiben an EMIO 47/48 wie openwifi (keine slotgenaue Tastung des AD9361), `gpio_ctl[0]` (T10 =
CTRL_IN0) wird nicht getrieben; ein PTT für eine externe Endstufe geht nur über `ptt_ext` an G15 (§2.3 [Korrektur]).
Das Block-Design hat sich dabei nicht geändert.

### 9.3 Wo `hnap_phy` eingehängt wird

```
                       ┌──────────────── hnap_top (Modulreferenz) ────────────────────────────┐
axi_ad9361_0           │  l_clk-Domäne (8,192 MHz bei R=8)          │ FCLK0-Domäne (100 MHz)   │
  l_clk ───────────────┼─► clk_lvds                                  │                          │
  adc_data_i0/q0[15:0] ┼─► hnap_rate_rx: ×R-Dezimation ─► 256 kS/s ─┐│                          │
  adc_valid_i0 ────────┼─►   (Strobe alle 4 l_clk)                  ││  s_axi (AXI4-Lite) ◄─────┼── axi_ic_ctrl/M00
  dac_data_i0/q0[15:0]◄┼── hnap_rate_tx: ×R-Interpolation ◄─ 256 kS/s││  Registerbank, Status    │
  dac_valid_i0 ────────┼─►   (Strobe der IP = TX-Abtasttakt)        ││  TX-/RX-Paket-FIFOs      │
  adc_dovf ◄── 0       │                                             ▼│  (xpm_fifo_async)        │
  dac_dunf ◄── 0/Flag  │   hnap_phy (RX-Sync/FFT/Demod/FEC, TX-Kette, Subframe-/Slot-Zähler)   │
  up_enable/up_txnrx ◄─┼── optional: TX-Tastung                      │  irq ───────────────────┼─► IRQ_F2P[0]
                       └──────────────────────────────────────────────────────────────────────┘
```

Verbindliche Anschlussregeln (aus §4):

1. Neun Leitungen zur IP: `l_clk`, `adc_data_i0`, `adc_data_q0`, `adc_valid_i0`, `dac_data_i0`, `dac_data_q0`, `dac_valid_i0`,
   `adc_dovf`, `dac_dunf`, plus optional `adc_data_i1/q1`. `adc_enable_*`, `adc_valid_q0`, `*_r1_mode`, `dac_enable_*` offen lassen;
   `dac_data_i1/q1` auf 0. Das Sendedatenregister genau einmal je `dac_valid_i0` weiterschalten, sonst halten (§4.3).
2. **Zeitbasis = gezählte Abtast-Strobes in der `l_clk`-Domäne**, nie FCLK-Takte: Subframe-, Slot- und Symbolzähler, `DL_UL_SHIFT`
   und Timing-Advance zählen 256-kHz-Strobes aus `hnap_rate`. `l_clk` stammt aus dem 40-MHz-Referenzoszillator des AD9361
   (`kernel.patch:830-838`), FCLK aus dem 50-MHz-PS-Quarz — die beiden sind asynchron.
3. RX-Eingang des PHY: Zweierkomplement, 12 bit signifikant (±2047) am IP-Port; nach `hnap_rate_rx` Breite und Skalierung **festlegen
   und dokumentieren** (Bezug: C-Referenz arbeitet mit `int16/2048.0`, `pluto.c:264`).
4. TX-Ausgang zur IP: 16 bit, MSB-ausgerichtet, nur `[15:4]` wirken (`axi_ad9361_tx_channel.v:284`); C-Referenz
   `(int16_t)(8196.0 × x)` — Abschneiden zur Null durch den C-Cast, keine Sättigung — mit Warnung ab |x| ≥ 4 (`pluto.c:219-226`).
   Achtung: 8196 · 4 = 32 784 > 32 767, der Cast läuft also schon knapp **unter** der Warnschwelle über (ab |x| > 32 767/8196 ≈ 3,998);
   die HDL sollte sättigen und die Abweichung als gewollt dokumentieren.
5. Daten zwischen den Domänen nur über `xpm_fifo_async`/Handshake; XDC: `create_clock` auf `rx_clk_in_p` mit einer zur gewählten Rate
   passenden Periode (Vorschlag 20 ns wie `TV2`) und `set_clock_groups -asynchronous` zwischen `rx_clk` und `clk_fpga_0`
   (`TZP/constraints/libresdr_tetra.xdc:148-150`).
6. Reset: `FCLK_RESET0_N` asynchron herein, je Domäne selbst synchronisieren (`TV2/scripts/create_bd.tcl:269-296`). Achtung: `l_clk`
   steht still, solange der AD9361 nicht konfiguriert ist — Reset-Synchronisierer und Statusregister dürfen daran nicht hängen bleiben.

Ob der PHY-Kern vollständig in der `l_clk`-Domäne rechnet (32 Takte je Abtastwert bei R = 8, null CDC im Datenpfad) oder hinter einem
FIFO in FCLK0 (390 Takte je Abtastwert, aber TX-Rückweg mit Vorlauf-FIFO und sample-genauem Startbefehl), ist eine PHY-Entscheidung;
die Plattform trägt beides. Bei Taktknappheit ist R = 16 oder 32 die billigere Stellschraube als eine zweite Taktdomäne (§5.4).

### 9.4 PS-Anbindung, in Stufen

| Stufe | PL | Linux |
|---|---|---|
| A (Gerüst, P1) | AXI-Lite-Registerbank in `hnap_top` @ `0x43C00000` | `/dev/mem`, kein DT-Eintrag |
| B (Pakete, P2-P5) | zwei Paket-FIFOs (TX-Transportblöcke hinein, RX-Transportblöcke + Metadaten heraus) hinter derselben AXI-Lite-Apertur oder als `axi_fifo_mm_s`; `irq` → `IRQ_F2P[0]` | UIO-Knoten (§7.4), HNAP-MAC als Userspace-Prozess, `tap0` wie bisher (`HNAP/startup_scripts/S42network_tap.sh:7-9`) |
| C (Verifikation) | IQ-Mitschnitt/-Einspeisung bei 256 kS/s (RX nach `hnap_rate_rx`, TX vor `hnap_rate_tx`) über ein drittes FIFO | Vektoren aus/zu Dateien für den Vergleich mit `platform_simulation` |

Kein AXI-DMA, kein HP-Port, kein Kerneltreiber, solange Stufe C mit FIFO-Durchsatz auskommt (1 MB/s).

Der ad9361-Treiber bleibt unverändert: `ad9361-phy` über SPI0, `cf-ad9361-lpc` an `0x79020000` (setzt `r1_mode`, je Kanal `0x251` —
Vorzeichenerweiterung, Format, Enable, wertneutrale IQ-Korrektur, §4.2 — und stößt `dig_tune` an, `K419/…/ad9361_conv.c:665-698`). **[Korrektur]** Diese Treiberwerte stehen nur nach der Probe von `cf_axi_adc`; sie überleben das Laden des Bitstroms nicht, und `hnap_up.sh` bindet `cf_axi_adc` nicht (docs/11 R1, R2) – die Register setzt HNAP selbst, siehe unten. ~~Im Hochlauf nach jedem Bitstrom-Laden: Treiber neu binden~~
~~(§7.3), FIR laden, Rate 2 048 000, LO, Bandbreite, dann die IP-Register prüfen bzw. selbst setzen (`r1_mode` = 0 in `0x79020044` Bit 2 und `0x79024048` Bit 5, RATE = 3 in~~
~~`0x7902404C`, `dac_data_sel = 2` in `0x79024418` und `0x79024458`, optional DAC-Sync in `0x79024044` Bit 0; §4.3).~~

**[Korrektur]** überholt (docs/11 F1–F4, R1, R2; AP-51, AP-54): Im Hochlauf wird nicht neu gebunden (§7.3 [Korrektur]); die
Folge von `hnap_up.sh` ist H1–H10 (Laden #1, Treiber idempotent, TX1/TX2 −89 dB, Konfiguration #1 mit FIR vor der Rate,
Laden #2, Konfiguration #2, ADI-Kerne, VCXO, Gesundheitsgatter, Sendepegel, `rf on`). Die IP-Register setzt
`hnapctl adi-setup` nach dem am Gerät erprobten TETRA-Satz (`TV2/docs/spec/07_PS_PL_CONTRACT.md:1967-1979`), ADC-Kern
vor DAC-Kern, erst alle 11 schreiben, dann alle 11 zurücklesen: **RSTN** `0x79020040` ← 3, `r1_mode` `0x79020044` ← 0,
ADC-Kanäle 0–3 `0x79020400`/`…0440`/`…0480`/`…04C0` ← **`0x51`** (nicht `0x251`, §4.2 [Korrektur]), **RSTN**
`0x79024040` ← 3, `r1_mode` `0x79024048` ← 0, RATE `0x7902404C` ← 3, `dac_data_sel` `0x79024418` und `0x79024458` ← 2.
DAC-Sync `0x79024044` ← 1 nur mit `adi-setup --dac-sync` (O15). Registerstand vor/nach: `hnapctl adi-dump`
(Messpunkte M2/M2b).

### 9.5 Build-Flow in Schritten (Zielstruktur unter `/home/kevin/claude-ralph/hnap/fpga/`)

0. **Vorbedingungen prüfen, nicht suchen:** Vivado 2022.2 (`/opt/Xilinx/Vivado/2022.2`), paketierte ADI-Bibliothek unter
   `/home/kevin/openwifi/openwifi-hw/adi-hdl/library` (nur als `ip_repo_paths` lesen; **nichts** dort bauen oder schreiben). Fehlt
   `axi_ad9361/component.xml`, abbrechen.
1. `constraints/libresdr_hnap.xdc`: Stifte 1:1 aus `OWHW/boards/libresdr/src/system.xdc:43-141`; `create_clock` für `rx_clk_in_p`;
   Clock-Groups; `CONFIG_VOLTAGE 3.3`/`CFGBVS VCCO` (`TZP/constraints/libresdr_tetra.xdc:160-161`). Die openwifi-`set_false_path`-Zeilen
   (`system.xdc:31,36`) **nicht** übernehmen (zeigen auf `tx_intf`).
2. `rtl/hnap_board_top.v`: nach `OWHW/…/system_top.v` — `ad_iobuf` für `gpio[46:32]`, LEDs, SPI0 direkt, `up_enable`/`up_txnrx`;
   VCXO-DAC-Stifte entweder treiben (EMIO 51…53) oder weglassen, aber nicht als Port ohne Treiber stehen lassen.
   **[Korrektur]** umgesetzt als `board/hnap_board_top.v` (nicht `rtl/`), ohne `ad_iobuf` (Tristate im Modul); die
   VCXO-DAC-Stifte werden getrieben (EMIO 51…53, AP-42).
3. `scripts/create_bd.tcl`: Minimal-BD nach §9.2 (Muster `TV2/scripts/create_bd.tcl`), PS7-Parameter vollständig aus dem
   openwifi-`system.bd`; `hnap_top` als Modulreferenz; Adressen `0x43C00000` (hnap), `0x79020000` (IP).
4. `scripts/build_hw.tcl`: Projekt `-part xc7z020clg400-1`, Quellen, BD, globale Synthese, Implementierung, Abbruch bei negativem
   Slack, `write_bitstream`, `write_hw_platform` (`.xsa`).
5. `bootgen -process_bitstream bin` → `hnap_libresdr.bit.bin`.
6. **Board, Stufe 0 (ohne HNAP-Logik):** vorhandenes openwifi-LibreSDR-SD-Abbild booten, Bitstrom über den FPGA-Manager laden, Treiber
   neu binden, `.ftr` laden, 2,048 MS/s setzen; im Gerüst nur Zähler: `l_clk`-Frequenz gegen FCLK0 messen (Soll 8,192 MHz),
   `adc_valid_i0`-Periode (Soll 4), `dac_valid_i0`-Periode (Soll 4). Das beantwortet die offenen Punkte aus §5.4 am Gerät.
   **[Korrektur]** „Treiber neu binden“ überholt: Ablauf nach `sw/inbetriebnahme/ANLEITUNG.md` H0–H12 mit `hnap_up.sh`
   (§7.3, §9.4 [Korrektur]); die Messregister prüft `hnapctl gesund` (H9).
7. DT: `zynq-libresdr.dts` aus `LSDR/patches/kernel.patch` nehmen, openwifi-Knoten (`sdr`, `tx_dma`, `rx_dma`, `tx_intf` … `side_ch`,
   `axidmatest`, `kernel.patch:682-809`) entfernen, `hnap_phy`-UIO-Knoten eintragen, `system.dtb` neu bauen.
   **[Korrektur]** überholt: Ausgangspunkt ist das laufende DT des Abbilds, nicht `kernel.patch` (§7.2, §7.4 [Korrektur]);
   der Schritt kommt erst nach stabilem Betrieb mit `/dev/mem`.
8. Software: HNAP-Stack gegen eine neue `platform`-Implementierung (`HNAP/src/platform/platform.h:53-61` ist die Naht), die statt
   libiio-Puffern die FIFOs/Register des PL-PHY bedient.

**Optionale Variante „P0-Referenz"** (HNAP-Software unverändert auf dem LibreSDR, als Luft-Referenz): Pluto-Struktur
(`ADI/projects/pluto/system_bd.tcl:190-342`) mit LVDS statt CMOS: `axi_ad9361` + `rx_fir_decimator` ×8 + `util_cpack2` + `axi_dmac`
(RX) und `axi_dmac` + `util_upack2` + `tx_fir_interpolator` ×8 (TX), DT-Knoten `dma@7c400000`/`7c420000` wieder einkommentieren
(`kernel.patch:636-680`) und `adi,axi-decimation-core-available` / `adi,axi-interpolation-core-available` setzen
(`K419/drivers/iio/adc/cf_axi_adc_core.c:1053`, `K419/drivers/iio/frequency/cf_axi_dds.c:2183`). Dafür muss die 2R2T-Kanalzuordnung
des Pluto-BD (Kanäle 2/3 am FIR vorbei, `system_bd.tcl:254-257`) geprüft werden. Aufwand und Nutzen gegen die reine
Simulationsreferenz abwägen — **Entscheidung OFFEN**.

---

## 10. Offene Punkte (gesammelt)

| # | Punkt | Wie zu klären |
|---|---|---|
| O1 | Besteht der AD9361 bei `DATA_CLK` = 8,192 MHz (2,048 MS/s, 2R2T, LVDS) das `dig_tune`, und liefert die IP `adc_valid_i0` im 4er-Takt? | Stufe 0 am Board (§9.5 Schritt 6) |
| O2 | Exakte Latenz Stift → `adc_data_i0` und `dac_data_i0` → Stift in `l_clk`-Perioden | Simulation der ADI-IP |
| O3 | Kernelversion und Stand des AD9361-Treibers auf dem Board (`LSDR/linux` leer; `K419` ist nur Vergleich) | am Board `uname -a`, `modinfo ad9361_drv`. **[Korrektur]** Board-Kernel `5.10.0-98248-g1bbe32fa5182`, Modul `ad9361_drv.ko` (docs/11:695); `h0_inventur.sh` gibt `uname -a` aus (H0) |
| O4 | Bindet `generic-uio` ohne zusätzliches Bootargument; sind DT-Overlays möglich | am Board. **[Korrektur]** Overlay: nein (`OF_OVERLAY` aus, docs/11:703); UIO offen bis H0/AP-60, bis dahin `-d mem` |
| O5 | Setzt der Treiberstand des Boards RATE = 3 selbst (im Vergleichstreiber ja, über `cf_axi_adc`); `dac_data_sel = 2` setzt er nach Quelltextlage **nicht** (openwifi tut es in `sdr.c:2314`) → HNAP schreibt es selbst | Register nach dem Binden lesen. **[Korrektur]** Nach jedem Laden stehen die Register auf Rücksetzwerten (docs/11 B7); HNAP schreibt RATE und `dac_data_sel` selbst (`hnapctl adi-setup`, AP-51), Rücklesen M2/M2b |
| O6 | PTT/Antennenumschalter: gibt es eine herausgeführte Leitung (MIO0, `gpio_ctl`, Stiftleiste) | Schaltplan `zynqsdr_rev5.pdf` (nicht im Baum). **[Korrektur]** beantwortet (docs/11 F6): keine PTT-Leitung, `gpio_ctl[0]` = CTRL_IN0; PTT optional an `ptt_ext` = G15 (AP-42, §2.3) |
| O7 | VCXO-Trimm-DAC: Typ (Kommentar „AD5660" in `system_top.v:102` vs. „DAC5311" in `TV2`) und ob HNAP ihn braucht (CFO-Budget) | Schaltplan / Messung. **[Korrektur]** DAC5311 an H18/F19/F20, am Gerät von TETRA benutzt; HNAP braucht ihn (ungetrimmt ≈ −14 ppm, docs/11 R6, :706); angeschlossen über EMIO 51…53 (AP-42), Rahmen in `hnap_up.sh --vcxo`; Wirkung M5 am Gerät |
| O8 | Skalierung des Pluto-`fir_compiler`-Ausgangs (Pegelreferenz der AGC-Schwellen) | `fir_compiler`-Konfiguration nachrechnen oder am Pluto messen |
| O9 | Speedgrade des bestückten Zynq (Projekt: `-1`) | Aufdruck / `TV2`-Berichte. **[Korrektur]** −1 laut Schaltplan, ein −1-Bitstrom läuft am Board (TETRA); Aufdruck offen (docs/11 B1) |
| O10 | PHY-Taktdomäne (`l_clk` mit 4·R Takten je Abtastwert vs. FCLK0 hinter FIFO) und daraus R | PHY-Architektur-Dokumente |
| O11 | Warum das Board ohne zweites Bitstrom-Laden hängt | in `TV2` offen; Sequenz übernehmen. **[Korrektur]** Sequenz übernommen (`hnap_up.sh` H1/H5, AP-54); Ursache weiter offen |
| O12 | Ist ein AD9363 oder AD9361 bestückt (DT-Kommentar „AD9363", Treiber `adi,ad9361`); Folge für 434,9/439,7 MHz: keine, beide decken das Band (Datenblattwissen, nicht im Baum belegt) | Aufdruck. **[Korrektur]** AD9363, betrieben mit dem AD9361-Treiber; 430–440 MHz laufen (docs/11 B2) |
| O13 | `IRQ_F2P`-Zuordnung im Minimaldesign (DIRECT/REVERSE, §6) und GIC-Nummern | `/proc/interrupts` am Board. **[Korrektur]** erst im UIO-Schritt nach stabilem Betrieb mit `-d mem` (ANLEITUNG, AP-55) |
| O14 | `CONFIG_CF_AXI_ADC` fehlt im Defconfig des Patches — wie ist `cf_axi_adc` im Board-Kernel eingebunden | am Board `/sys/bus/platform/drivers/`. **[Korrektur]** `CONFIG_CF_AXI_ADC=y` im Board-Kernel (docs/11:710); H0 prüft es |
| O15 | Löst der Board-Treiber den DAC-Sync aus (feste Phase `dac_valid` ↔ `adc_valid`, §4.3) | Stufe 0: Phase zählen, sonst selbst schreiben. **[Korrektur]** nur optional über `hnapctl adi-setup --dac-sync` (AP-51); Wirkung am Gerät offen |

---

## 11. Lizenzlage der Plattform-Bausteine (nur was im Baum steht)

| Baustein | Lizenzangabe im Baum | Beleg |
|---|---|---|
| HNAP4PlutoSDR | GNU LGPL, „version 3.0" | `HNAP/LICENSE:1-2`, Dateikopf `HNAP/src/platform/pluto.c:1-17` |
| openwifi-hw (Skripte, `ip/`) | AGPL-3.0-or-later; laut README Doppellizenz (AGPLv3 oder kommerziell) | `OWHW/LICENSE:1-2`, `OWHW/README.md:20`, `OWHW/boards/libresdr/ip_repo_gen.tcl:2-3` |
| `OWHW/boards/libresdr/src/system_top.v` | ADI-Kopf: wahlweise GPLv2 **oder** ADI-BSD („as long as it attaches to an ADI device") | `system_top.v:5-33` |
| `OWHW/boards/libresdr/src/system.xdc` | kein Lizenzkopf in der Datei; es gilt die Repository-Lizenz | `system.xdc:1-142` |
| ADI-HDL-Module (`axi_ad9361`, `ad_iqcor`, `ad_data_clk` …) | je Modul wahlweise GPLv2 **oder** ADI-BSD; Bau-Skripte BSD-1-Clause | `ADI/library/axi_ad9361/axi_ad9361.v:19-33`, `ADI/LICENSE:1-20` |
| `openwifi-libresdr` (`patches/`) | keine Lizenzdatei im Repository | `ls LSDR` |

Folgerung für den Port (keine Rechtsberatung): `axi_ad9361` wird unverändert als IP eingebunden; ein eigener Top nach dem Muster von
`system_top.v` und ein eigenes XDC mit denselben Stiftnummern sind neu zu schreiben, nicht zu kopieren, wenn der HNAP-FPGA-Teil
nicht unter AGPL fallen soll. Welche Lizenz der HNAP-FPGA-Teil selbst bekommt, ist eine Projektentscheidung → **OFFEN**.

---

## Verifikationsprotokoll

Adversariale Gegenprüfung am 2026-11-23 gegen die Quellen (alle in §0 genannten Bäume selbst gelesen; `system.bd` zusätzlich als JSON
ausgewertet). Rechenskript: `fpga/scratch/07_check/check_fir_sums.py`; Fassung vor der Prüfung:
`fpga/scratch/07_check/07_vor_pruefung.md`; Änderungsskript: `fpga/scratch/07_check/apply_fixes.py`.

### Geprüft und bestätigt

- §0: Commits/Zweige aller Bäume (`13806b5`/`libresdr`, `d0336c0f6`/`hdl_2021_r2`, `aad7f9d`/`v0.0.1`, `8c70b68`, `a8e8745`,
  `54ce9e369a38`), leere Submodule.
- §1.1: `xc7z020clg400-1` an allen genannten Stellen; `CLG484` nur in `TZP`-Kommentaren.
- §1.3: Abweichungen des lokalen `system.bd` (Vivado 2022.2, `tetra_zynq_top_0`, `axi_fifo_mm_s`, `NUM_MI = 4`, Adressen), kein
  `.bit`/`.xsa`/`.dcp`.
- §2: jede Stiftzeile der Tabellen 2.1–2.3 gegen `system.xdc:43-141`; EMIO-Zuordnung gegen `system_top.v:112-133,192-193` und
  DT-GPIO 98…102; MIO-Belegung gegen `PCW_MIO_TREE_SIGNALS`.
- §3: Taktnetze (`axi_ad9361_l_clk`, `util_ad9361_divclk_clk_out`, `sys_ps7_FCLK_CLK2` ← `clk_wiz_0/clk_out1`, `sys_cpu_clk`,
  `sys_200m_clk`), `clk_wiz`-Parameter (40 MHz, ×25 ÷10), `PCW_EN_CLK2_PORT = 0`, `util_clkdiv` (÷4/÷2, BUFR + BUFGMUX),
  `ad_data_clk` (IBUFGDS + BUFG).
- §4.1/4.2: IP-Parameter; Rahmungstabelle `{rx_r1_mode, rx_frame_s, rx_frame}` (`axi_ad9361_lvds_if.v:229-250`); Strobe-Periode
  4 (2R2T) bzw. 2 (1R1T); Kanalzuordnung I0 ← `[11:0]`, Q0 ← `[23:12]`; `ad_datafmt`; Treiberformel `data_clk`.
- §4.3: RATE 3/1 für LVDS 2R2T/1R1T, `dma_data[15:4]`, Faktor 8196, TX-Serialisierung, Richtung von `adc_dovf`/`dac_dunf`.
- §4.4: SPI über `xpu_0`, `gpio_status` an `rx_intf_0`.
- §5: HNAP-Ablauf auf dem Pluto (`pluto.c:193,286-293,335-341,362-364`), Schreibfehler der Konfigurationsschlüssel
  (`config.txt:55-57` gegen `pluto.c:319-322`), `.ftr`-Kopf, Taktkette ×32, Pluto-FIR ×8 mit 129 Koeffizienten (Σ = 131 074,
  Maximum 16 384, `coefile_int.coe` ≡ `coefile_dec.coe`), `MIN_ADC_CLK`, Untergrenze 520 833 S/s, alle Zahlen der R-Tabelle,
  `DATA_CLK`-Bedingung (für R = 8: 8,192 MHz = `R2 >> 2`).
- §6: alle PS7-Parameter mit Zeilennummern, Adresskarte, Interrupt-Belegung der 16 Leitungen (inkl. Zuordnung der DMA-Kanäle über
  die Hierarchie `openwifi_ip`), DT-Unstimmigkeit beim IIC-Interrupt.
- §7: alle zitierten `kernel.patch`-/`u-boot.patch`-Zeilen, Kernel-Konfigurationssymbole, `load_fpga_img.sh`, `rf_init.sh`.
- §8: Skriptzeilen des openwifi-Bauablaufs, Werkzeugversionen, 73 `component.xml` (Tiefe 2 unter `library/`), lokaler Zusatz
  `libresdr` in `prepare_adi_board_ip.sh`.
- Stichproben der [Sekundär]-Belege aus `TV2` (Zeilen stimmen; die Messaussagen selbst sind nicht nachgemessen).

### Korrigiert

1. **§5.2 — TX/RX der FIR-Koeffizientensummen waren vertauscht.** Der Treiber liest `TX,RX` je Zeile (`ad9361.c:5515`); richtig ist
   TX 124 472, RX 127 770.
2. **§4.3 — „freilaufender Ratenzähler" und „zwei unabhängige Zähler" waren falsch.** Der DAC-Ratenzähler wird über
   `dac_sync & adc_valid_s` nachgeladen (`axi_ad9361_tx.v:165-178`, `axi_ad9361.v:520`); nach einem Sync-Schreibzugriff ist die Phase
   zum RX-Strobe definiert. Ergänzt: Port-Strobe liegt 2 Takte hinter `dac_valid_int`; Übernahmezeitpunkt von `dac_data_*`.
3. **§4.3 — Datenübernahme:** `dma_data[15:4]` wird in jedem Takt registriert, nicht nur beim Strobe; die Auswahl geschieht dahinter.
4. **§4.2/§9.4 — Kanalregisterwert:** der Treiber schreibt `0x251` (mit `ADI_IQCOR_ENB`), nicht „`0x51`-äquivalent"; nachgewiesen,
   dass die IQ-Korrektur mit den Treiberkoeffizienten wertneutral ist.
5. **§6/§7.4/§9.2 — Interrupt-Falle:** `PCW_IRQ_F2P_MODE = REVERSE` fehlte. Die Regel „`IRQ_F2P[n]` ↔ SPI 29 + n" und das
   UIO-Beispiel `interrupts = <0 29 4>` gelten nur bei 16 Leitungen oder `DIRECT`; im empfohlenen 1…2-Leitungs-Design mit
   übernommenem `REVERSE` wäre die Nummer falsch gewesen.
6. **§4.3/O5 — `dac_data_sel`:** von „OFFEN, ob der Treiber es setzt" zu belegt: Vergleichstreiber setzt DDS, openwifi setzt DMA in
   `sdr.c:2314`; HNAP muss selbst schreiben. Registeradressen ergänzt.
7. **§9.3 Regel 1:** „Zehn Leitungen" → neun (Aufzählung enthielt neun).
8. **§9.3 Regel 4:** Überlauf des `int16`-Casts liegt knapp unter der Warnschwelle |x| ≥ 4.
9. **§4.2 — Latenz:** der in der `clk`-Domäne liegende Teil ist jetzt statisch gezählt (10 Takte) statt pauschal OFFEN.

### Ergänzt

- §2.2: `gpio_clksel` ohne XDC-Zeile und unbeschaltete `gpio_i`-Bits; §2.3: EMIO-/Linux-Nummern der LEDs.
- §5.2: Parameter des Interpolators, Σ|c| und Polyphasensummen des Pluto-FIR.
- §5.4: Ablauf von `dig_tune` im Vergleichstreiber (Raten beim Binden, Wiederholung bei Ratenwechsel mit FIR).
- §7.2: weitere DT-Eigenschaften des `ad9361-phy`, `fclk-enable = <0xf>`, fehlendes `CONFIG_CF_AXI_ADC`, Bootargumente.
- §7.3: auskommentiertes Neu-Binden von `cf_axi_dds`.
- §9.4: Registeradressen für den Hochlauf; §10: O13–O15; §11: Lizenzlage.

### Weiter offen (nicht aus dem Code belegbar)

- O1–O15 in §10; insbesondere alles, was den **tatsächlichen** Kernel/Treiber des Boards betrifft — `K419` ist nur ein
  Vergleichsstand, jede darauf gestützte Aussage (dig_tune-Ablauf, `0x251`, RATE, `dac_data_sel`, Sync) ist am Board zu bestätigen.
- Welche DDR-Flanke I und welche Q trägt (abhängig von `adi,pp-*-swap-enable` im Chip) — für die HDL hinter dem IP-Port unerheblich.
- GIC-Nummern der `IRQ_F2P`-Bits (Zynq-Handbuch, nicht im Baum).
- Mindest-Eingangsfrequenz der MMCM (Datenblattwert) — betrifft nur das verworfene openwifi-Taktschema.
- Ausgangsskalierung des Xilinx-`fir_compiler` im Pluto-Design (O8).
- Gesamtlatenz Stift ↔ Port einschließlich Chip (O2); die TX-seitige Zählung ist nicht simuliert.
- Alle [Sekundär]-Aussagen aus `TV2` (Messungen, Zweifach-Laden des Bitstroms, DAC5311).
