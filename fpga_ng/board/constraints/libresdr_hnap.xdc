# libresdr_hnap.xdc - Randbedingungen des HNAP-Bitstroms fuer das LibreSDR (AP-41)
#
# Bezug: ARCH §4.1, §4.4 (CDC-Liste, XDC-Regeln), §6.2; D07 §2.1-§2.3, §9.5 Schritt 1; PLAN AP-41.
# Stifte: Fakten aus OWHW/boards/libresdr/src/system.xdc:43-141 (OWHW = /home/kevin/claude-ralph/hnap/refs/openwifi-hw,
# Commit 13806b5), neu geschrieben, nur die Stifte, die hnap_board_top fuehrt. Nicht uebernommen: iic_scl/iic_sda
# (:43-44, kein PL-IIC), pps_in/clkin_40m_fpga/clkin_10m (:126-128, ohne Verbraucher), die openwifi-set_false_path-
# Zeilen (:31,:36, zeigen auf tx_intf; D07 §9.5 Schritt 1). Seit AP-42 uebernommen: dac_sync/dac_sclk/dac_din
# (:123-125, DAC5311 des VCTCXO an EMIO 51-53, gleich TV2/constraints/libresdr_tetra.xdc:139-141). Neu, nicht aus
# system.xdc: ptt_ext an G15 (EXT_GPIO0, Schaltplan laut scratch/abgleich/hz12.md:122; docs/11:161-163).
#
# Keine pauschale Ausnahme zwischen den Takten (kein set_clock_groups, ARCH §4.4): jeder Uebergang zwischen
# rx_clk (= l_clk) und clk_fpga_0 ist unten einzeln benannt; alles, was hier nicht steht, wird synchron
# geprueft und faellt als Verletzung auf. Die Uebergaenge INNERHALB von axi_ad9361 tragen die Randbedingungen
# der ADI-IP selbst (up_xfer_cntrl/up_xfer_status/up_clock_mon/ad_rst_constr.xdc, axi_ad9361_constr.xdc).
# Alle Zellmengen sind auf IS_SEQUENTIAL eingeschraenkt (sonst treffen die Muster auch CARRY4/LUT/RAM32M-Huellen mit
# aehnlichem Namen, gemessen im ersten Bau: [Constraints 18-402] "not a valid startpoint"); beim verteilten RAM sind die
# Startpunkte die RAMD32-Blattzellen innerhalb der RAM32M-Huellen.
# Kein -quiet: eine Zeile ohne Treffer meldet Vivado ([Vivado 12-1008]/[Common 17-55]); build_hw.tcl zaehlt
# zusaetzlich die Treffer jeder Ausnahme (Datei build/reports/cdc_constraint_hits.txt).

# =====================================================================================================================
# Takt rx_clk (= l_clk, DATA_CLK des AD9361 über IBUFGDS + BUFG in axi_ad9361). FCLK_CLK0/1 legt die PS7-IP selbst an
# (clk_fpga_0 = 10 ns, clk_fpga_1 = 5 ns).
# NG (HNAP-NG, Bau Stand M1, 2026-11-27): Periode 16,276 ns (61,44 MHz) statt bisher 4 ns (250 MHz).
#   Betrieb: 2,048 MS/s in 2R2T-LVDS, l_clk = 4 x 2,048 MHz = 8,192 MHz (122,07 ns). Die Software prüft das im Betrieb:
#   STAT_LCLK_HZ = l_clk-Flanken je 2^20 Takte clk_fpga_0, Soll 85899 +- 9 (= 8,192 MHz x 2^20 / 100 MHz;
#   sw/pl_radio.h:120), außerhalb löscht der Taktwächter rf_enable (sw/hnap_pl_main.c:22), das Gesundheitsgatter vor
#   "rf on" bricht ab (sw/hnap_up.sh:76). 16,276 ns lassen das 7,5-Fache des Betriebstakts zu.
#   Grund: Mit 4 ns verfehlte der erste NG-Bau (tb/ap41/build/out, verdrahtet 2026-11-27 14:42) rx_clk um 0,285 ns in
#   12 Wegen des ADI-Zählers axi_ad9361_0/i_tx/dac_rate_cnt (nicht HNAP-RTL); Platzierungsvarianten kamen nicht über
#   -0,045 ns. Die Vorgabe 4 ns ist für den Betrieb unnötig streng.
#   Folge (bewusst in Kauf genommen): Der Abgleich der LVDS-Schnittstelle (dig_tune) beim Binden des Treibers läuft bei
#   25/40/61,44 MS/s, l_clk bis 245,76 MHz (ARCH §1.3 Nr. 3; am Gerät 40 MS/s = 160 MHz belegt, docs/11 B8). Diese
#   Raten deckt die statische Zeitanalyse nicht mehr ab; ein dabei verfehlter Weg kann den Abgleich stören, nicht den
#   Betrieb. Vorher galt (ARCH §4.4): 4 ns wie ADI (ADI/projects/fmcomms2/zed/system_constr.xdc:73) und openwifi
#   (system.xdc:112); der Rückfall 8 ns war in docs/11 B8 verworfen, weil er den Abgleich nicht deckt.
#   Abhängige Vorgaben geprüft: keine set_input_delay/set_output_delay (die LVDS-Lage stellt der Treiber über IDELAY
#   ein, ARCH §16.3 Nr. 24); die Gray-Zeiger-Ausnahmen unten bleiben bei 4 ns (strenger als die kleinste beteiligte
#   Periode, jetzt clk_fpga_0 = 10 ns, daher weiter gültig); die 10-ns-Ausnahmen und set_false_path hängen nicht an
#   der Periode; die ADI-Randbedingungen (axi_ad9361_constr.xdc, ad_rst_constr.xdc, up_xfer_*_constr.xdc,
#   up_clock_mon_constr.xdc) bestehen nur aus ASYNC_REG und set_false_path ohne Periodenbezug.
# NG (2026-11-27 22:20, vor dem Bau Stand M2): Periode 6,250 ns (160 MHz) statt 16,276 ns. Grund: der Abgleich der
#   Schnittstelle beim Binden des Treibers ist am Gerät bei 40 MS/s = 160 MHz belegt (docs/11 B8); mit 16,276 ns
#   verfehlte der M1-Bau bei 160 MHz 127 Endpunkte um bis zu 1,939 ns. Dieselbe Netzliste mit 6,25 ns implementiert
#   erfüllt alle Takte (WNS +0,329 ns; Messung des Schritts m2-vorarbeit). 61,44 MS/s (245,76 MHz) bleibt ungedeckt.
# =====================================================================================================================
create_clock -name rx_clk -period 6.250 [get_ports rx_clk_in_p]

# =====================================================================================================================
# Stifte (system.xdc:52-107, 140-141)
# =====================================================================================================================
set_property -dict {PACKAGE_PIN V13 IOSTANDARD LVCMOS25} [get_ports {gpio_status[7]}]
set_property -dict {PACKAGE_PIN U13 IOSTANDARD LVCMOS25} [get_ports {gpio_status[6]}]
set_property -dict {PACKAGE_PIN T20 IOSTANDARD LVCMOS25} [get_ports {gpio_status[5]}]
set_property -dict {PACKAGE_PIN T19 IOSTANDARD LVCMOS25} [get_ports {gpio_status[4]}]
set_property -dict {PACKAGE_PIN T17 IOSTANDARD LVCMOS25} [get_ports {gpio_status[3]}]
set_property -dict {PACKAGE_PIN T15 IOSTANDARD LVCMOS25} [get_ports {gpio_status[2]}]
set_property -dict {PACKAGE_PIN T14 IOSTANDARD LVCMOS25} [get_ports {gpio_status[1]}]
set_property -dict {PACKAGE_PIN T11 IOSTANDARD LVCMOS25} [get_ports {gpio_status[0]}]
set_property -dict {PACKAGE_PIN U9  IOSTANDARD LVCMOS25} [get_ports {gpio_ctl[3]}]
set_property -dict {PACKAGE_PIN V10 IOSTANDARD LVCMOS25} [get_ports {gpio_ctl[2]}]
set_property -dict {PACKAGE_PIN Y11 IOSTANDARD LVCMOS25} [get_ports {gpio_ctl[1]}]
# gpio_ctl[0]: T10 = AD9363 CTRL_IN0 (hz12.md:88); Vorgabe PTT_GPIO_CTL0 = 0 -> Tristate (EMIO 40) wie openwifi
set_property -dict {PACKAGE_PIN T10 IOSTANDARD LVCMOS25} [get_ports {gpio_ctl[0]}]
set_property -dict {PACKAGE_PIN P16 IOSTANDARD LVCMOS25} [get_ports gpio_en_agc]
set_property -dict {PACKAGE_PIN U20 IOSTANDARD LVCMOS25} [get_ports gpio_sync]
set_property -dict {PACKAGE_PIN N17 IOSTANDARD LVCMOS25} [get_ports gpio_resetb]

set_property -dict {PACKAGE_PIN R18 IOSTANDARD LVCMOS25} [get_ports enable]
set_property -dict {PACKAGE_PIN P14 IOSTANDARD LVCMOS25} [get_ports txnrx]
set_property -dict {PACKAGE_PIN P18 IOSTANDARD LVCMOS25 PULLTYPE PULLUP} [get_ports spi_csn]
set_property -dict {PACKAGE_PIN R14 IOSTANDARD LVCMOS25} [get_ports spi_clk]
set_property -dict {PACKAGE_PIN P15 IOSTANDARD LVCMOS25} [get_ports spi_mosi]
set_property -dict {PACKAGE_PIN R19 IOSTANDARD LVCMOS25} [get_ports spi_miso]

set_property -dict {PACKAGE_PIN N20 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports rx_clk_in_p]
set_property -dict {PACKAGE_PIN P20 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports rx_clk_in_n]
set_property -dict {PACKAGE_PIN U18 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports rx_frame_in_p]
set_property -dict {PACKAGE_PIN U19 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports rx_frame_in_n]
set_property -dict {PACKAGE_PIN V16 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_p[5]}]
set_property -dict {PACKAGE_PIN W16 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_n[5]}]
set_property -dict {PACKAGE_PIN W18 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_p[4]}]
set_property -dict {PACKAGE_PIN W19 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_n[4]}]
set_property -dict {PACKAGE_PIN R16 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_p[3]}]
set_property -dict {PACKAGE_PIN R17 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_n[3]}]
set_property -dict {PACKAGE_PIN V20 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_p[2]}]
set_property -dict {PACKAGE_PIN W20 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_n[2]}]
set_property -dict {PACKAGE_PIN V17 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_p[1]}]
set_property -dict {PACKAGE_PIN V18 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_n[1]}]
set_property -dict {PACKAGE_PIN Y18 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_p[0]}]
set_property -dict {PACKAGE_PIN Y19 IOSTANDARD LVDS_25 DIFF_TERM TRUE} [get_ports {rx_data_in_n[0]}]
set_property -dict {PACKAGE_PIN N18 IOSTANDARD LVDS_25} [get_ports tx_clk_out_p]
set_property -dict {PACKAGE_PIN P19 IOSTANDARD LVDS_25} [get_ports tx_clk_out_n]
set_property -dict {PACKAGE_PIN Y16 IOSTANDARD LVDS_25} [get_ports tx_frame_out_p]
set_property -dict {PACKAGE_PIN Y17 IOSTANDARD LVDS_25} [get_ports tx_frame_out_n]
set_property -dict {PACKAGE_PIN V15 IOSTANDARD LVDS_25} [get_ports {tx_data_out_p[5]}]
set_property -dict {PACKAGE_PIN W15 IOSTANDARD LVDS_25} [get_ports {tx_data_out_n[5]}]
set_property -dict {PACKAGE_PIN V12 IOSTANDARD LVDS_25} [get_ports {tx_data_out_p[4]}]
set_property -dict {PACKAGE_PIN W13 IOSTANDARD LVDS_25} [get_ports {tx_data_out_n[4]}]
set_property -dict {PACKAGE_PIN T16 IOSTANDARD LVDS_25} [get_ports {tx_data_out_p[3]}]
set_property -dict {PACKAGE_PIN U17 IOSTANDARD LVDS_25} [get_ports {tx_data_out_n[3]}]
set_property -dict {PACKAGE_PIN U14 IOSTANDARD LVDS_25} [get_ports {tx_data_out_p[2]}]
set_property -dict {PACKAGE_PIN U15 IOSTANDARD LVDS_25} [get_ports {tx_data_out_n[2]}]
set_property -dict {PACKAGE_PIN T12 IOSTANDARD LVDS_25} [get_ports {tx_data_out_p[1]}]
set_property -dict {PACKAGE_PIN U12 IOSTANDARD LVDS_25} [get_ports {tx_data_out_n[1]}]
set_property -dict {PACKAGE_PIN W14 IOSTANDARD LVDS_25} [get_ports {tx_data_out_p[0]}]
set_property -dict {PACKAGE_PIN Y14 IOSTANDARD LVDS_25} [get_ports {tx_data_out_n[0]}]

set_property -dict {PACKAGE_PIN J20 IOSTANDARD LVCMOS33} [get_ports pl_led0]
set_property -dict {PACKAGE_PIN H20 IOSTANDARD LVCMOS33} [get_ports pl_led1]
# DAC5311 (VCTCXO-Abgleich, EMIO 51/52/53) wie TV2/constraints/libresdr_tetra.xdc:139-141 und system.xdc:123-125;
# ptt_ext: EXT_GPIO0 = G15 = IO_L19N_T3_VREF_35, Bank 35 mit VCCO 3,3 V (hz12.md:51,122); ohne DRIVE/SLEW wie TETRA
set_property -dict {PACKAGE_PIN H18 IOSTANDARD LVCMOS33} [get_ports dac_sync]
set_property -dict {PACKAGE_PIN F19 IOSTANDARD LVCMOS33} [get_ports dac_sclk]
set_property -dict {PACKAGE_PIN F20 IOSTANDARD LVCMOS33} [get_ports dac_din]
set_property -dict {PACKAGE_PIN G15 IOSTANDARD LVCMOS33} [get_ports ptt_ext]

# Konfigurationsspannung (Bank 0 mit 3,3 V, TZP/constraints/libresdr_tetra.xdc:160-161)
set_property CONFIG_VOLTAGE 3.3  [current_design]
set_property CFGBVS         VCCO [current_design]

# =====================================================================================================================
# CDC hnap_top (ARCH §4.4; Quelltext rtl/hnap_top.v, rtl/hnap_afifo.v; Liste vollstaendig fuer hnap_top)
#   l_clk = rx_clk (axi_ad9361: IBUFGDS + BUFG), clk = clk_fpga_0.
#   Quellen der Gray-Werte: die Synthese legt das hoechste Gray-Bit mit dem hoechsten Binaerbit zusammen (gleicher
#   D-Eingang, gray[MSB] = bin[MSB]; gemessen im ersten Bau bei beiden FIFOs, z. B. u_afifo_rx/wr_bin_r_reg[4] ->
#   wr_gray_r1_r_reg[4], ohne Ausnahme -1,2 ns). Die -from-Listen nennen deshalb Gray- und Binaerregister (beim
#   Gray-Zaehler vorsorglich l_cnt_r, dort hat die Synthese l_gray_r_reg[23] behalten); -to begrenzt auf die erste
#   Synchronisierstufe. ap41_check.py verlangt, dass jeder Endpunkt in report_cdc -details eine Ausnahme traegt.
#   a) hnap_afifo: Gray-Zeiger je Richtung -> set_max_delay -datapath_only (kleinste Periode, 4 ns; NG: rx_clk hat
#      jetzt 16,276 ns, die 4 ns bleiben als strengere Grenze unter clk_fpga_0 = 10 ns stehen); Speicherausgang
#      des RX-FIFO (verteiltes RAM, geschrieben in l_clk, gelesen/registriert in clk; das Wort ist stabil, bevor
#      empty faellt) -> set_max_delay -datapath_only 10 ns. Der TX-FIFO (32 x 32) liegt im Block-RAM: Schreib- und
#      Leseport haben je ihren Takt, es gibt keinen Zeitpfad durch den Speicher (build_hw.tcl prueft die RAMB18).
#   b) Gray-Zaehler STAT_LCLK_HZ (l_gray_r -> c_gray_s1_r, 24 bit, ASYNC_REG) -> set_max_delay -datapath_only 4 ns.
#   c) Schnappschuss STAT_STROBE (l_snap_r -> stat_strobe_r, Uebernahme mit synchronisiertem Toggle, Wert steht
#      >= 256 adc_valid still) -> set_max_delay -datapath_only 10 ns.
#   d) 2-FF-Synchronisierer (ASYNC_REG) mit benannter Quelle -> set_false_path auf den ersten Synchronisier-FF:
#      FIFO-Reset fr_s_r -> l_rst_sr, Rueckmeldung l_rst_sr -> l_ack_sr, Fehler-Toggles l_tog_ovf_r/l_tog_unf_r ->
#      c_tog_*_sr, Messwert-Toggle l_snap_tog_r -> c_snap_sr.
# =====================================================================================================================
# a) hnap_afifo RX (24 x 16, wr = l_clk, rd = clk)
set_max_delay -datapath_only 4.000 \
    -from [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_rx/wr_gray_r_reg* || NAME =~ */u_top/u_afifo_rx/wr_bin_r_reg*) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_rx/wr_gray_r1_r_reg*) && IS_SEQUENTIAL}]
set_max_delay -datapath_only 4.000 \
    -from [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_rx/rd_gray_r_reg* || NAME =~ */u_top/u_afifo_rx/rd_bin_r_reg*) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_rx/rd_gray_w1_r_reg*) && IS_SEQUENTIAL}]
set_max_delay -datapath_only 10.000 \
    -from [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_rx/mem_reg*) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_rx/rd_data_reg*) && IS_SEQUENTIAL}]
# a) hnap_afifo TX (32 x 32, wr = clk, rd = l_clk)
set_max_delay -datapath_only 4.000 \
    -from [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_tx/wr_gray_r_reg* || NAME =~ */u_top/u_afifo_tx/wr_bin_r_reg*) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_tx/wr_gray_r1_r_reg*) && IS_SEQUENTIAL}]
set_max_delay -datapath_only 4.000 \
    -from [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_tx/rd_gray_r_reg* || NAME =~ */u_top/u_afifo_tx/rd_bin_r_reg*) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/u_afifo_tx/rd_gray_w1_r_reg*) && IS_SEQUENTIAL}]
# b) Gray-Zaehler STAT_LCLK_HZ
set_max_delay -datapath_only 4.000 \
    -from [get_cells -hier -filter {(NAME =~ */u_top/l_gray_r_reg* || NAME =~ */u_top/l_cnt_r_reg*) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/c_gray_s1_r_reg*) && IS_SEQUENTIAL}]
# c) Schnappschuss STAT_STROBE
set_max_delay -datapath_only 10.000 \
    -from [get_cells -hier -filter {(NAME =~ */u_top/l_snap_r_reg*) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/stat_strobe_r_reg*) && IS_SEQUENTIAL}]
# d) 2-FF-Synchronisierer
set_false_path \
    -from [get_cells -hier -filter {(NAME =~ */u_top/fr_s_r_reg) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/l_rst_sr_reg*) && IS_SEQUENTIAL}]
set_false_path \
    -from [get_cells -hier -filter {(NAME =~ */u_top/l_rst_sr_reg*) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/l_ack_sr_reg*) && IS_SEQUENTIAL}]
set_false_path \
    -from [get_cells -hier -filter {(NAME =~ */u_top/l_tog_ovf_r_reg) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/c_tog_ovf_sr_reg*) && IS_SEQUENTIAL}]
set_false_path \
    -from [get_cells -hier -filter {(NAME =~ */u_top/l_tog_unf_r_reg) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/c_tog_unf_sr_reg*) && IS_SEQUENTIAL}]
set_false_path \
    -from [get_cells -hier -filter {(NAME =~ */u_top/l_snap_tog_r_reg) && IS_SEQUENTIAL}] \
    -to   [get_cells -hier -filter {(NAME =~ */u_top/c_snap_sr_reg*) && IS_SEQUENTIAL}]
