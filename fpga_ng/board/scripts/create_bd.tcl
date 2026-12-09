# create_bd.tcl - Block-Design "hnap_system" des HNAP-Bitstroms fuer das LibreSDR (AP-41)
#
# Bezug: ARCH §6.2 (Block-Design: PS7 + Reset + AXI-Interconnect 1->2 + axi_ad9361 + hnap_top als Modulreferenz),
# ARCH §4.1/§4.3; D07 §3.3, §4.1, §6, §9.2, §9.3, §9.5 Schritt 0/3; PLAN AP-41.
# Wird von build_hw.tcl gelesen (source), nicht allein aufgerufen. Erwartete Variablen:
#   ADI_LIB   paketierte ADI-Bibliothek (nur als ip_repo_paths gelesen; nichts dort bauen oder schreiben)
#   HNAP_DBG  Generic von hnap_top (1: mit Debug-Infrastruktur, 0: ohne, ARCH §6.7)
#   RPT_DIR   Verzeichnis fuer die Abzuege (ps7_config.txt, ad9361_config.txt, hnap_config.txt, addr_map.txt,
#             bd_nets.txt), die tb/ap41/ap41_check.py gegen die Quellen prueft
#
# Zellen:
#   sys_ps7       processing_system7 5.5, Parametersatz 1:1 aus OWHW/boards/libresdr/src/system.bd:407-1331
#                 (OWHW = /home/kevin/claude-ralph/hnap/refs/openwifi-hw, Commit 13806b5; als Fakten abgeschrieben,
#                 Liste ps7_cfg unten, ohne die abgeleiteten PCW_ACT_*-Werte - die prueft ap41_check.py nach dem
#                 Bau) mit vier Abweichungen (D07 §9.2): IRQ_F2P_MODE DIRECT statt REVERSE (D07 §6: sonst landet
#                 IRQ_F2P[0] auf Bit 15), M_AXI_GP1, S_AXI_ACP, S_AXI_HP3 aus (openwifi_ip und DMA entfallen).
#   sys_rstgen    proc_sys_reset an FCLK_CLK0 / FCLK_RESET0_N
#   axi_ic_ctrl   axi_interconnect 1 -> 2: M00 hnap_top_0 (0x43C0_0000, 256 KiB), M01 axi_ad9361_0 (0x7902_0000, 64 KiB)
#   axi_ad9361_0  Parameter aus system.bd:1463-1518 plus D07 §9.2 (USE_SSI_CLK 1, IODELAY_CTRL 1,
#                 DELAY_REFCLK_FREQUENCY 200); clk = l_clk (nicht FCLK0, D07 §3.3), delay_clk = FCLK_CLK1
#   hnap_top_0    Modulreferenz hnap_top_bd (board/hnap_top_bd.v = hnap_top + Schnittstellen-Marken)
# Nach aussen (Namen wie hnap_board_top sie erwartet): DDR, FIXED_IO, LVDS-Stifte, enable/txnrx, up_enable/up_txnrx,
# gpio_i/o/t (EMIO 64), SPI0 als Einzelleitungen (spi0_*), ptt_o.

# ------------------------------------------------------------------------------------------- Bibliothek (D07 §9.5 Schritt 0)
foreach v {ADI_LIB HNAP_DBG RPT_DIR} {
    if {![info exists $v]} { error "create_bd: Variable $v fehlt" }
}
set adi_component "$ADI_LIB/axi_ad9361/component.xml"
if {![file exists $adi_component]} {
    error "create_bd: $adi_component fehlt - ADI-Bibliothek nicht paketiert, Abbruch (D07 §9.5 Schritt 0)"
}
puts "create_bd: ADI-Bibliothek $ADI_LIB (axi_ad9361/component.xml vorhanden)"
set_property ip_repo_paths [list $ADI_LIB] [current_project]
update_ip_catalog
if {[llength [get_ipdefs -quiet analog.com:user:axi_ad9361:1.0]] == 0} {
    error "create_bd: analog.com:user:axi_ad9361:1.0 nicht im IP-Katalog"
}

create_bd_design "hnap_system"
current_bd_design "hnap_system"

# ------------------------------------------------------------------------------------------- sys_ps7
# system.bd:407-1331 (sys_ps7/parameters), ohne PCW_ACT_* (abgeleitet). Reihenfolge wie in der Quelle; gesetzt wird
# alles in EINEM set_property -dict (Abhaengigkeiten wie Bankspannung -> MIO-Pegel loest Vivado nur so auf).
# R9: PCW_PRESET_BANK1_VOLTAGE bleibt LVCMOS 1.8V wie openwifi system.bd (d_ps7 vergleicht dagegen,
# tb/ap41/ap41_check.py:438-450). Der Wert wirkt nur mit eigenem FSBL; beim Laden über den FPGA-Manager gilt das
# FSBL des Abbilds (docs/11:432-437). Vor dem Bau eines eigenen FSBL Bank 1 auf LVCMOS 2.5V stellen (SCH S.13;
# scratch/abgleich/hz12.md:197-199; docs/11:293-305).
set ps7_cfg {
    PCW_APU_PERIPHERAL_FREQMHZ               {667.0}
    PCW_CLK0_FREQ                            {100000000}
    PCW_CLK1_FREQ                            {200000000}
    PCW_CLK2_FREQ                            {10000000}
    PCW_CLK3_FREQ                            {10000000}
    PCW_CRYSTAL_PERIPHERAL_FREQMHZ           {50.0000}
    PCW_DDR_RAM_HIGHADDR                     {0x3FFFFFFF}
    PCW_DM_WIDTH                             {4}
    PCW_DQS_WIDTH                            {4}
    PCW_DQ_WIDTH                             {32}
    PCW_ENET0_ENET0_IO                       {MIO 16 .. 27}
    PCW_ENET0_GRP_MDIO_ENABLE                {1}
    PCW_ENET0_GRP_MDIO_IO                    {MIO 52 .. 53}
    PCW_ENET0_PERIPHERAL_CLKSRC              {IO PLL}
    PCW_ENET0_PERIPHERAL_ENABLE              {1}
    PCW_ENET0_PERIPHERAL_FREQMHZ             {1000 Mbps}
    PCW_ENET0_RESET_ENABLE                   {1}
    PCW_ENET0_RESET_IO                       {MIO 9}
    PCW_ENET1_PERIPHERAL_CLKSRC              {IO PLL}
    PCW_ENET1_PERIPHERAL_ENABLE              {0}
    PCW_ENET_RESET_ENABLE                    {1}
    PCW_ENET_RESET_SELECT                    {Share reset pin}
    PCW_EN_CLK1_PORT                         {1}
    PCW_EN_CLK2_PORT                         {0}
    PCW_EN_EMIO_CD_SDIO0                     {0}
    PCW_EN_EMIO_ENET0                        {0}
    PCW_EN_EMIO_ENET1                        {0}
    PCW_EN_EMIO_GPIO                         {1}
    PCW_EN_EMIO_SPI0                         {1}
    PCW_EN_EMIO_SPI1                         {0}
    PCW_EN_EMIO_UART0                        {0}
    PCW_EN_ENET0                             {1}
    PCW_EN_ENET1                             {0}
    PCW_EN_GPIO                              {1}
    PCW_EN_QSPI                              {1}
    PCW_EN_RST1_PORT                         {1}
    PCW_EN_RST2_PORT                         {1}
    PCW_EN_SDIO0                             {1}
    PCW_EN_SPI0                              {1}
    PCW_EN_SPI1                              {0}
    PCW_EN_UART0                             {1}
    PCW_EN_UART1                             {0}
    PCW_EN_USB0                              {0}
    PCW_FCLK_CLK1_BUF                        {TRUE}
    PCW_FPGA0_PERIPHERAL_FREQMHZ             {100.0}
    PCW_FPGA1_PERIPHERAL_FREQMHZ             {200.0}
    PCW_FPGA2_PERIPHERAL_FREQMHZ             {200}
    PCW_FPGA_FCLK0_ENABLE                    {1}
    PCW_FPGA_FCLK1_ENABLE                    {1}
    PCW_GPIO_EMIO_GPIO_ENABLE                {1}
    PCW_GPIO_EMIO_GPIO_IO                    {64}
    PCW_GPIO_EMIO_GPIO_WIDTH                 {64}
    PCW_GPIO_MIO_GPIO_ENABLE                 {1}
    PCW_GPIO_MIO_GPIO_IO                     {MIO}
    PCW_I2C_RESET_ENABLE                     {1}
    PCW_IRQ_F2P_INTR                         {1}
    PCW_IRQ_F2P_MODE                         {REVERSE}
    PCW_MIO_0_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_0_PULLUP                         {enabled}
    PCW_MIO_0_SLEW                           {slow}
    PCW_MIO_10_IOTYPE                        {LVCMOS 3.3V}
    PCW_MIO_10_PULLUP                        {enabled}
    PCW_MIO_10_SLEW                          {slow}
    PCW_MIO_11_IOTYPE                        {LVCMOS 3.3V}
    PCW_MIO_11_PULLUP                        {enabled}
    PCW_MIO_11_SLEW                          {slow}
    PCW_MIO_12_IOTYPE                        {LVCMOS 3.3V}
    PCW_MIO_12_PULLUP                        {enabled}
    PCW_MIO_12_SLEW                          {slow}
    PCW_MIO_13_IOTYPE                        {LVCMOS 3.3V}
    PCW_MIO_13_PULLUP                        {enabled}
    PCW_MIO_13_SLEW                          {slow}
    PCW_MIO_14_IOTYPE                        {LVCMOS 3.3V}
    PCW_MIO_14_PULLUP                        {enabled}
    PCW_MIO_14_SLEW                          {slow}
    PCW_MIO_15_IOTYPE                        {LVCMOS 3.3V}
    PCW_MIO_15_PULLUP                        {enabled}
    PCW_MIO_15_SLEW                          {slow}
    PCW_MIO_16_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_16_PULLUP                        {disabled}
    PCW_MIO_16_SLEW                          {fast}
    PCW_MIO_17_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_17_PULLUP                        {disabled}
    PCW_MIO_17_SLEW                          {fast}
    PCW_MIO_18_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_18_PULLUP                        {disabled}
    PCW_MIO_18_SLEW                          {fast}
    PCW_MIO_19_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_19_PULLUP                        {disabled}
    PCW_MIO_19_SLEW                          {fast}
    PCW_MIO_1_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_1_PULLUP                         {enabled}
    PCW_MIO_1_SLEW                           {slow}
    PCW_MIO_20_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_20_PULLUP                        {disabled}
    PCW_MIO_20_SLEW                          {fast}
    PCW_MIO_21_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_21_PULLUP                        {disabled}
    PCW_MIO_21_SLEW                          {fast}
    PCW_MIO_22_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_22_PULLUP                        {disabled}
    PCW_MIO_22_SLEW                          {fast}
    PCW_MIO_23_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_23_PULLUP                        {disabled}
    PCW_MIO_23_SLEW                          {fast}
    PCW_MIO_24_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_24_PULLUP                        {disabled}
    PCW_MIO_24_SLEW                          {fast}
    PCW_MIO_25_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_25_PULLUP                        {disabled}
    PCW_MIO_25_SLEW                          {fast}
    PCW_MIO_26_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_26_PULLUP                        {disabled}
    PCW_MIO_26_SLEW                          {fast}
    PCW_MIO_27_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_27_PULLUP                        {disabled}
    PCW_MIO_27_SLEW                          {fast}
    PCW_MIO_28_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_28_PULLUP                        {enabled}
    PCW_MIO_28_SLEW                          {slow}
    PCW_MIO_29_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_29_PULLUP                        {enabled}
    PCW_MIO_29_SLEW                          {slow}
    PCW_MIO_2_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_2_SLEW                           {slow}
    PCW_MIO_30_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_30_PULLUP                        {enabled}
    PCW_MIO_30_SLEW                          {slow}
    PCW_MIO_31_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_31_PULLUP                        {enabled}
    PCW_MIO_31_SLEW                          {slow}
    PCW_MIO_32_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_32_PULLUP                        {enabled}
    PCW_MIO_32_SLEW                          {slow}
    PCW_MIO_33_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_33_PULLUP                        {enabled}
    PCW_MIO_33_SLEW                          {slow}
    PCW_MIO_34_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_34_PULLUP                        {enabled}
    PCW_MIO_34_SLEW                          {slow}
    PCW_MIO_35_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_35_PULLUP                        {enabled}
    PCW_MIO_35_SLEW                          {slow}
    PCW_MIO_36_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_36_PULLUP                        {enabled}
    PCW_MIO_36_SLEW                          {slow}
    PCW_MIO_37_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_37_PULLUP                        {enabled}
    PCW_MIO_37_SLEW                          {slow}
    PCW_MIO_38_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_38_PULLUP                        {enabled}
    PCW_MIO_38_SLEW                          {slow}
    PCW_MIO_39_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_39_PULLUP                        {enabled}
    PCW_MIO_39_SLEW                          {slow}
    PCW_MIO_3_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_3_SLEW                           {slow}
    PCW_MIO_40_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_40_PULLUP                        {enabled}
    PCW_MIO_40_SLEW                          {fast}
    PCW_MIO_41_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_41_PULLUP                        {enabled}
    PCW_MIO_41_SLEW                          {fast}
    PCW_MIO_42_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_42_PULLUP                        {enabled}
    PCW_MIO_42_SLEW                          {fast}
    PCW_MIO_43_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_43_PULLUP                        {enabled}
    PCW_MIO_43_SLEW                          {fast}
    PCW_MIO_44_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_44_PULLUP                        {enabled}
    PCW_MIO_44_SLEW                          {fast}
    PCW_MIO_45_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_45_PULLUP                        {enabled}
    PCW_MIO_45_SLEW                          {fast}
    PCW_MIO_46_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_46_PULLUP                        {enabled}
    PCW_MIO_46_SLEW                          {slow}
    PCW_MIO_47_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_47_PULLUP                        {enabled}
    PCW_MIO_47_SLEW                          {slow}
    PCW_MIO_48_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_48_PULLUP                        {enabled}
    PCW_MIO_48_SLEW                          {slow}
    PCW_MIO_49_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_49_PULLUP                        {enabled}
    PCW_MIO_49_SLEW                          {slow}
    PCW_MIO_4_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_4_SLEW                           {slow}
    PCW_MIO_50_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_50_PULLUP                        {enabled}
    PCW_MIO_50_SLEW                          {slow}
    PCW_MIO_51_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_51_PULLUP                        {enabled}
    PCW_MIO_51_SLEW                          {slow}
    PCW_MIO_52_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_52_PULLUP                        {enabled}
    PCW_MIO_52_SLEW                          {fast}
    PCW_MIO_53_IOTYPE                        {LVCMOS 1.8V}
    PCW_MIO_53_PULLUP                        {enabled}
    PCW_MIO_53_SLEW                          {fast}
    PCW_MIO_5_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_5_SLEW                           {slow}
    PCW_MIO_6_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_6_SLEW                           {slow}
    PCW_MIO_7_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_7_SLEW                           {slow}
    PCW_MIO_8_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_8_SLEW                           {slow}
    PCW_MIO_9_IOTYPE                         {LVCMOS 3.3V}
    PCW_MIO_9_PULLUP                         {enabled}
    PCW_MIO_9_SLEW                           {slow}
    PCW_MIO_PRIMITIVE                        {54}
    PCW_MIO_TREE_PERIPHERALS                 {GPIO#Quad SPI Flash#Quad SPI Flash#Quad SPI Flash#Quad SPI Flash#Quad SPI Flash#Quad SPI Flash#GPIO#GPIO#ENET Reset#GPIO#GPIO#GPIO#GPIO#UART 0#UART 0#Enet 0#Enet 0#Enet 0#Enet 0#Enet 0#Enet 0#Enet 0#Enet 0#Enet 0#Enet 0#Enet 0#Enet 0#GPIO#GPIO#GPIO#GPIO#GPIO#GPIO#GPIO#GPIO#GPIO#GPIO#GPIO#GPIO#SD 0#SD 0#SD 0#SD 0#SD 0#SD 0#GPIO#GPIO#GPIO#GPIO#GPIO#GPIO#Enet 0#Enet 0}
    PCW_MIO_TREE_SIGNALS                     {gpio[0]#qspi0_ss_b#qspi0_io[0]#qspi0_io[1]#qspi0_io[2]#qspi0_io[3]/HOLD_B#qspi0_sclk#gpio[7]#gpio[8]#reset#gpio[10]#gpio[11]#gpio[12]#gpio[13]#rx#tx#tx_clk#txd[0]#txd[1]#txd[2]#txd[3]#tx_ctl#rx_clk#rxd[0]#rxd[1]#rxd[2]#rxd[3]#rx_ctl#gpio[28]#gpio[29]#gpio[30]#gpio[31]#gpio[32]#gpio[33]#gpio[34]#gpio[35]#gpio[36]#gpio[37]#gpio[38]#gpio[39]#clk#cmd#data[0]#data[1]#data[2]#data[3]#gpio[46]#gpio[47]#gpio[48]#gpio[49]#gpio[50]#gpio[51]#mdc#mdio}
    PCW_PACKAGE_NAME                         {clg400}
    PCW_PRESET_BANK0_VOLTAGE                 {LVCMOS 3.3V}
    PCW_PRESET_BANK1_VOLTAGE                 {LVCMOS 1.8V}
    PCW_QSPI_GRP_FBCLK_ENABLE                {0}
    PCW_QSPI_GRP_IO1_ENABLE                  {0}
    PCW_QSPI_GRP_SINGLE_SS_ENABLE            {1}
    PCW_QSPI_GRP_SINGLE_SS_IO                {MIO 1 .. 6}
    PCW_QSPI_GRP_SS1_ENABLE                  {0}
    PCW_QSPI_PERIPHERAL_ENABLE               {1}
    PCW_QSPI_PERIPHERAL_FREQMHZ              {200}
    PCW_QSPI_QSPI_IO                         {MIO 1 .. 6}
    PCW_SD0_GRP_CD_ENABLE                    {0}
    PCW_SD0_GRP_POW_ENABLE                   {0}
    PCW_SD0_GRP_WP_ENABLE                    {0}
    PCW_SD0_PERIPHERAL_ENABLE                {1}
    PCW_SD0_SD0_IO                           {MIO 40 .. 45}
    PCW_SDIO_PERIPHERAL_FREQMHZ              {50}
    PCW_SDIO_PERIPHERAL_VALID                {1}
    PCW_SINGLE_QSPI_DATA_MODE                {x4}
    PCW_SPI0_PERIPHERAL_ENABLE               {1}
    PCW_SPI0_SPI0_IO                         {EMIO}
    PCW_SPI1_PERIPHERAL_ENABLE               {0}
    PCW_SPI_PERIPHERAL_FREQMHZ               {166.666666}
    PCW_SPI_PERIPHERAL_VALID                 {1}
    PCW_TTC0_PERIPHERAL_ENABLE               {0}
    PCW_UART0_GRP_FULL_ENABLE                {0}
    PCW_UART0_PERIPHERAL_ENABLE              {1}
    PCW_UART0_UART0_IO                       {MIO 14 .. 15}
    PCW_UART1_PERIPHERAL_ENABLE              {0}
    PCW_UART_PERIPHERAL_FREQMHZ              {100}
    PCW_UART_PERIPHERAL_VALID                {1}
    PCW_UIPARAM_ACT_DDR_FREQ_MHZ             {525.000000}
    PCW_UIPARAM_DDR_BOARD_DELAY0             {0.241}
    PCW_UIPARAM_DDR_BOARD_DELAY1             {0.240}
    PCW_UIPARAM_DDR_BOARD_DELAY2             {0.216}
    PCW_UIPARAM_DDR_BOARD_DELAY3             {0.217}
    PCW_UIPARAM_DDR_BUS_WIDTH                {32 Bit}
    PCW_UIPARAM_DDR_DQS_TO_CLK_DELAY_0       {0.048}
    PCW_UIPARAM_DDR_DQS_TO_CLK_DELAY_1       {0.050}
    PCW_UIPARAM_DDR_DQS_TO_CLK_DELAY_2       {0.249}
    PCW_UIPARAM_DDR_DQS_TO_CLK_DELAY_3       {0.249}
    PCW_UIPARAM_DDR_FREQ_MHZ                 {534.0}
    PCW_UIPARAM_DDR_PARTNO                   {MT41K256M16 RE-125}
    PCW_UIPARAM_DDR_TRAIN_DATA_EYE           {1}
    PCW_UIPARAM_DDR_TRAIN_READ_GATE          {1}
    PCW_UIPARAM_DDR_TRAIN_WRITE_LEVEL        {1}
    PCW_UIPARAM_DDR_USE_INTERNAL_VREF        {0}
    PCW_USB0_PERIPHERAL_ENABLE               {0}
    PCW_USB_RESET_ENABLE                     {0}
    PCW_USE_DEFAULT_ACP_USER_VAL             {1}
    PCW_USE_FABRIC_INTERRUPT                 {1}
    PCW_USE_M_AXI_GP1                        {1}
    PCW_USE_S_AXI_ACP                        {1}
    PCW_USE_S_AXI_HP1                        {0}
    PCW_USE_S_AXI_HP2                        {0}
    PCW_USE_S_AXI_HP3                        {1}
}
# Abweichungen von system.bd (D07 §9.2; ARCH §6.2)
set ps7_dev {
    PCW_IRQ_F2P_MODE                         {DIRECT}
    PCW_USE_M_AXI_GP1                        {0}
    PCW_USE_S_AXI_ACP                        {0}
    PCW_USE_S_AXI_HP3                        {0}
}
set ps7_all [dict create]
foreach {k v} $ps7_cfg { dict set ps7_all $k $v }
foreach {k v} $ps7_dev {
    if {![dict exists $ps7_all $k]} { error "create_bd: Abweichung $k steht nicht in ps7_cfg" }
    dict set ps7_all $k $v
}
set ps7_list {}
dict for {k v} $ps7_all { lappend ps7_list CONFIG.$k $v }
set sys_ps7 [create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 sys_ps7]
set_property -dict $ps7_list $sys_ps7
# Pruefen statt hoffen: jeder gesetzte Wert muss so stehen geblieben sein (Vivado ignoriert Werte fuer abgeschaltete
# Parameter nur mit einer Warnung).
dict for {k v} $ps7_all {
    set ist [get_property CONFIG.$k $sys_ps7]
    if {$ist ne $v} { error "create_bd: sys_ps7 CONFIG.$k = '$ist', gesetzt '$v'" }
}
puts "create_bd: sys_ps7 [dict size $ps7_all] Parameter gesetzt und zurueckgelesen"

# ------------------------------------------------------------------------------------------- sys_rstgen
set sys_rstgen [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 sys_rstgen]
set_property -dict [list CONFIG.C_EXT_RST_WIDTH {1}] $sys_rstgen

# ------------------------------------------------------------------------------------------- axi_ic_ctrl
set axi_ic [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 axi_ic_ctrl]
set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {2}] $axi_ic

# ------------------------------------------------------------------------------------------- axi_ad9361_0
set axi_ad9361 [create_bd_cell -type ip -vlnv analog.com:user:axi_ad9361:1.0 axi_ad9361_0]
set ad9361_cfg {
    ID                       {0}
    CMOS_OR_LVDS_N           {0}
    MODE_1R1T                {0}
    MIMO_ENABLE              {1}
    TDD_DISABLE              {1}
    ADC_INIT_DELAY           {30}
    ADC_DATAPATH_DISABLE     {0}
    ADC_DATAFORMAT_DISABLE   {0}
    ADC_DCFILTER_DISABLE     {0}
    ADC_IQCORRECTION_DISABLE {0}
    ADC_USERPORTS_DISABLE    {0}
    DAC_DATAPATH_DISABLE     {0}
    DAC_DDS_DISABLE          {1}
    DAC_IODELAY_ENABLE       {0}
    DAC_IQCORRECTION_DISABLE {0}
    DAC_USERPORTS_DISABLE    {0}
    USE_SSI_CLK              {1}
    IODELAY_CTRL             {1}
    DELAY_REFCLK_FREQUENCY   {200}
}
set ad9361_list {}
foreach {k v} $ad9361_cfg { lappend ad9361_list CONFIG.$k $v }
set_property -dict $ad9361_list $axi_ad9361
foreach {k v} $ad9361_cfg {
    set ist [get_property CONFIG.$k $axi_ad9361]
    if {$ist ne $v} { error "create_bd: axi_ad9361_0 CONFIG.$k = '$ist', gesetzt '$v'" }
}

# ------------------------------------------------------------------------------------------- hnap_top_0 (Modulreferenz)
# Ohne diese Vorgabe versucht Vivado, mehrbittige Anschluesse zu Schnittstellenfeldern zu buendeln (TV2-Befund,
# tetra-v2/scripts/create_bd.tcl); die Schnittstellen stehen als X_INTERFACE-Marken in board/hnap_top_bd.v.
set_param ips.enableInterfaceArrayInference false
set hnap [create_bd_cell -type module -reference hnap_top_bd hnap_top_0]
set_property CONFIG.HNAP_DBG $HNAP_DBG $hnap
set s_axi_pin [get_bd_intf_pins -quiet hnap_top_0/s_axi]
if {[llength $s_axi_pin] == 0} { error "create_bd: hnap_top_0/s_axi ist keine Schnittstelle" }
puts "create_bd: hnap_top_0/s_axi = [get_property VLNV $s_axi_pin]"

# ------------------------------------------------------------------------------------------- Takte und Resets
connect_bd_net [get_bd_pins sys_ps7/FCLK_CLK0] \
    [get_bd_pins sys_ps7/M_AXI_GP0_ACLK] [get_bd_pins sys_rstgen/slowest_sync_clk] \
    [get_bd_pins axi_ic_ctrl/ACLK] [get_bd_pins axi_ic_ctrl/S00_ACLK] [get_bd_pins axi_ic_ctrl/M00_ACLK] \
    [get_bd_pins axi_ic_ctrl/M01_ACLK] [get_bd_pins axi_ad9361_0/s_axi_aclk] [get_bd_pins hnap_top_0/clk]
connect_bd_net [get_bd_pins sys_ps7/FCLK_CLK1] [get_bd_pins axi_ad9361_0/delay_clk]
# l_clk der IP ist ihr Kerntakt (D07 §3.3; ADI adrv9364z7020_bd.tcl:203) und der Takt der l_clk-Seite von hnap_top
connect_bd_net [get_bd_pins axi_ad9361_0/l_clk] [get_bd_pins axi_ad9361_0/clk] [get_bd_pins hnap_top_0/l_clk]

connect_bd_net [get_bd_pins sys_ps7/FCLK_RESET0_N] [get_bd_pins sys_rstgen/ext_reset_in]
connect_bd_net [get_bd_pins sys_rstgen/interconnect_aresetn] \
    [get_bd_pins axi_ic_ctrl/ARESETN] [get_bd_pins axi_ic_ctrl/S00_ARESETN] \
    [get_bd_pins axi_ic_ctrl/M00_ARESETN] [get_bd_pins axi_ic_ctrl/M01_ARESETN]
# hnap_top synchronisiert rst_n selbst (rst_sr, ARCH §4.3); peripheral_aresetn ist FCLK0-synchron
connect_bd_net [get_bd_pins sys_rstgen/peripheral_aresetn] \
    [get_bd_pins axi_ad9361_0/s_axi_aresetn] [get_bd_pins hnap_top_0/rst_n]

# ------------------------------------------------------------------------------------------- AXI und Interrupt
connect_bd_intf_net [get_bd_intf_pins sys_ps7/M_AXI_GP0]   [get_bd_intf_pins axi_ic_ctrl/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins axi_ic_ctrl/M00_AXI] [get_bd_intf_pins hnap_top_0/s_axi]
connect_bd_intf_net [get_bd_intf_pins axi_ic_ctrl/M01_AXI] [get_bd_intf_pins axi_ad9361_0/s_axi]
connect_bd_net [get_bd_pins hnap_top_0/irq_o] [get_bd_pins sys_ps7/IRQ_F2P]

# ------------------------------------------------------------------------------------------- Datenpfad zur IP (D07 §9.3)
# Kanal 0; adc_enable_*, adc_valid_q0, *_r1_mode, dac_enable_*, Kanal 1 offen; dac_data_i1/q1, adc_dovf, dac_dunf
# liegen ueber den Vorgabewert der IP (driver_value 0, axi_ad9361_ip.tcl) auf 0.
connect_bd_net [get_bd_pins axi_ad9361_0/adc_valid_i0] [get_bd_pins hnap_top_0/adc_valid_i0]
connect_bd_net [get_bd_pins axi_ad9361_0/adc_data_i0]  [get_bd_pins hnap_top_0/adc_data_i0]
connect_bd_net [get_bd_pins axi_ad9361_0/adc_data_q0]  [get_bd_pins hnap_top_0/adc_data_q0]
connect_bd_net [get_bd_pins axi_ad9361_0/dac_valid_i0] [get_bd_pins hnap_top_0/dac_valid_i0]
connect_bd_net [get_bd_pins hnap_top_0/dac_data_i0]    [get_bd_pins axi_ad9361_0/dac_data_i0]
connect_bd_net [get_bd_pins hnap_top_0/dac_data_q0]    [get_bd_pins axi_ad9361_0/dac_data_q0]

# ------------------------------------------------------------------------------------------- nach aussen
create_bd_intf_port -mode Master -vlnv xilinx.com:interface:ddrx_rtl:1.0 DDR
create_bd_intf_port -mode Master -vlnv xilinx.com:display_processing_system7:fixedio_rtl:1.0 FIXED_IO
connect_bd_intf_net [get_bd_intf_pins sys_ps7/DDR]      [get_bd_intf_ports DDR]
connect_bd_intf_net [get_bd_intf_pins sys_ps7/FIXED_IO] [get_bd_intf_ports FIXED_IO]

foreach {name dir from to} {
    rx_clk_in_p    I {} {}   rx_clk_in_n    I {} {}   rx_frame_in_p  I {} {}   rx_frame_in_n  I {} {}
    rx_data_in_p   I 5 0     rx_data_in_n   I 5 0
    tx_clk_out_p   O {} {}   tx_clk_out_n   O {} {}   tx_frame_out_p O {} {}   tx_frame_out_n O {} {}
    tx_data_out_p  O 5 0     tx_data_out_n  O 5 0
    enable         O {} {}   txnrx          O {} {}   up_enable      I {} {}   up_txnrx       I {} {}
} {
    if {$from eq ""} {
        create_bd_port -dir $dir $name
    } else {
        create_bd_port -dir $dir -from $from -to $to $name
    }
    set pin [get_bd_pins -quiet axi_ad9361_0/$name]
    if {[llength $pin] == 0} { error "create_bd: axi_ad9361_0/$name gibt es nicht" }
    connect_bd_net [get_bd_ports $name] $pin
}

create_bd_port -dir I -from 63 -to 0 gpio_i
create_bd_port -dir O -from 63 -to 0 gpio_o
create_bd_port -dir O -from 63 -to 0 gpio_t
connect_bd_net [get_bd_ports gpio_i] [get_bd_pins sys_ps7/GPIO_I]
connect_bd_net [get_bd_ports gpio_o] [get_bd_pins sys_ps7/GPIO_O]
connect_bd_net [get_bd_ports gpio_t] [get_bd_pins sys_ps7/GPIO_T]

# SPI0 ueber EMIO direkt an die Stifte (D07 §4.4 Nr. 1); Namen wie system_top.v:173-181
foreach {name dir pin} {
    spi0_csn_i   I SPI0_SS_I
    spi0_csn_0_o O SPI0_SS_O
    spi0_clk_i   I SPI0_SCLK_I
    spi0_clk_o   O SPI0_SCLK_O
    spi0_sdo_i   I SPI0_MOSI_I
    spi0_sdo_o   O SPI0_MOSI_O
    spi0_sdi_i   I SPI0_MISO_I
} {
    create_bd_port -dir $dir $name
    connect_bd_net [get_bd_ports $name] [get_bd_pins sys_ps7/$pin]
}

create_bd_port -dir O ptt_o
connect_bd_net [get_bd_ports ptt_o] [get_bd_pins hnap_top_0/ptt_o]

# ------------------------------------------------------------------------------------------- Adressen (ARCH §6.2, §8.1)
set hnap_segs [get_bd_addr_segs -of_objects [get_bd_intf_pins hnap_top_0/s_axi]]
if {[llength $hnap_segs] != 1} { error "create_bd: hnap_top_0/s_axi hat [llength $hnap_segs] Adresssegmente" }
assign_bd_address -target_address_space [get_bd_addr_spaces sys_ps7/Data] \
    -offset 0x43C00000 -range 256K [lindex $hnap_segs 0]
set ad_segs [get_bd_addr_segs -of_objects [get_bd_intf_pins axi_ad9361_0/s_axi]]
if {[llength $ad_segs] != 1} { error "create_bd: axi_ad9361_0/s_axi hat [llength $ad_segs] Adresssegmente" }
assign_bd_address -target_address_space [get_bd_addr_spaces sys_ps7/Data] \
    -offset 0x79020000 -range 64K [lindex $ad_segs 0]

validate_bd_design
save_bd_design

# ------------------------------------------------------------------------------------------- Abzuege fuer die Pruefung
proc hnap_dump_cfg {cell file} {
    set fh [open $file w]
    foreach p [lsort [list_property $cell CONFIG.*]] {
        puts $fh "[string range $p 7 end]=[get_property $p $cell]"
    }
    close $fh
}
file mkdir $RPT_DIR
hnap_dump_cfg $sys_ps7    $RPT_DIR/ps7_config.txt
hnap_dump_cfg $axi_ad9361 $RPT_DIR/ad9361_config.txt
hnap_dump_cfg $hnap       $RPT_DIR/hnap_config.txt
set fh [open $RPT_DIR/addr_map.txt w]
foreach s [get_bd_addr_segs -of_objects [get_bd_addr_spaces sys_ps7/Data]] {
    puts $fh "[get_property NAME $s] [format 0x%08X [get_property OFFSET $s]] [get_property RANGE $s]"
}
close $fh
set fh [open $RPT_DIR/bd_nets.txt w]
foreach n [lsort [get_bd_nets]] {
    set pins {}
    foreach p [get_bd_pins -quiet -of_objects $n] { lappend pins [get_property PATH $p] }
    foreach p [get_bd_ports -quiet -of_objects $n] { lappend pins "port:[get_property NAME $p]" }
    puts $fh "[get_property NAME $n]: [lsort $pins]"
}
close $fh
set fh [open $RPT_DIR/bd_intf_nets.txt w]
foreach n [lsort [get_bd_intf_nets]] {
    set pins {}
    foreach p [get_bd_intf_pins -quiet -of_objects $n] { lappend pins [get_property PATH $p] }
    foreach p [get_bd_intf_ports -quiet -of_objects $n] { lappend pins "port:[get_property NAME $p]" }
    puts $fh "[get_property NAME $n]: [lsort $pins]"
}
close $fh

# ------------------------------------------------------------------------------------------- Erzeugen
# Global mitsynthetisiert (kein vorab gebautes Netzlisten-Abbild der IP, das still veralten koennte).
set bd_file [get_files hnap_system.bd]
set_property SYNTH_CHECKPOINT_MODE None $bd_file
generate_target all $bd_file
set wrapper [make_wrapper -files $bd_file -top]
add_files -norecurse $wrapper
puts "create_bd: Huelle $wrapper"
