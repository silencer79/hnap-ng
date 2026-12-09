# AP-50 – PS-Software und Kosimulation – Protokoll

Erzeugt von `tb/ap50/ap50_report.py` aus dem Lauf `make -C tb/ap50 all` vom 2026-11-24 23:41, Laufzeit 1106 s. Alle Zahlen sind in diesem Lauf gemessen (Mitschriften `tb/ap50/build/run/*.log`, Auswertungen `*.json`, Zusammenfassung `build/summary.json`); erfüllt/nicht erfüllt stammt aus `run_ap50.py`/`ap50_check.py`.

**Gesamtergebnis: NICHT alle Kriterien erfüllt** (49 Einzelprüfungen, davon 1 nicht erfüllt: K2b mac_statistik_pl_bs_gleich_summary_txt).

Lieferumfang: `sw/phy_pl_bs.c`, `sw/phy_pl_ue.c`, `sw/pl_event_loop.{c,h}`, `sw/pl_radio.{c,h}`, `sw/phy_pl.h`, `sw/pl_common.c`, `sw/pl_tbs.c`, `sw/pl_fs_shim.c`, `sw/pl_io.h`, `sw/pl_io_uio.c`, `sw/hnap_pl_main.c`, `sw/Makefile`, `sw/hnap_regs.h` (unverändert, als aktuell geprüft), `sw/gen/symtab_v1.h` + `sw/tools/gen_symtab_h.py`, `sw/patch/mac_bs_ctxidx.patch` (Rückfall), `sw/tools/{hnapctl,iqcap,iqplay,hnap_tools}.c`, `sw/hnap_up.sh`, `sw/dt/hnap_uio.dtsi`; Testbench `tb/ap50/{Makefile, build.sh, tb_ap50.v, ap50_main.cpp, pl_io_sim.cpp, sim_core.h, sim_int.h, cosim_glue.c, ref/ref_side.{c,h}, ref/refloop.c, unit/*.c, ap50_check.py, run_ap50.py, ap50_report.py}`; Festlegungen `docs/abweichungen/ap50.md`.

## 1. Kriterien

| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen (gemessen) |
|---|---|---|---|---|
| K1 | PLAN AP-50 | Assoziation und Datenverkehr in beiden Rollen ohne CRC-Fehler (PL als BS und als UE; Gegenseite (a) zweites Verilator-Modell, (b) unveraenderte C-Referenz; MCS 0…6, idealer Kanal) | erfüllt | ✔ **assoziation_und_daten_beide_rollen_ohne_crc**: 21 Laeufe (pp/pr/rp x MCS 0..6) |
| K2a | PLAN AP-50 | MAC-Statistik (chan_rx_succ/fail) wie summary.txt der loop-Saetze im idealen Kanal - PL als UE (Referenz-BS wie test_mac): exakt gleich summary.txt (MCS 0, 6) bzw. der Referenzschleife (MCS 1…5) | erfüllt | ✔ **mac_statistik_pl_ue_gleich_summary_txt**: {"loop_rp_m0": {}, "loop_rp_m1": {}, "loop_rp_m2": {}, "loop_rp_m3": {}, "loop_rp_m4": {}, "loop_rp_m5": {}, "loop_rp_m6": {}} |
| K2b | PLAN AP-50 | dieselbe Forderung woertlich fuer die PL als BS: MAC-Statistik gleich summary.txt (MCS 0, 6) | **nicht erfüllt** | ✔ **beleg_scheduler_symbol_abtastung_info**: {"symbole_30_61_mit_summary_fuer_mcs0_und_6": [], "nur_mcs6": [61], "nur_mcs0": []}<br>✘ **mac_statistik_pl_bs_gleich_summary_txt**: {"loop_pp_m0": {"ue_chan_rx_succ": [73, 75], "ue_bytes_rx": [2232, 2294], "ue_bytes_tx": [2287, 2163], "bs_user2_chan_rx_succ": [76, 74], "bs_user2_bytes_rx": [2170, 2108], "bs_user2_bytes_tx": [2289, 2294]}, "loop_pp_m6": {"ue_chan_rx_succ": [37, 38], "ue_bytes_rx": [2232, 2294], "ue_bytes_tx": [1922, 2046], "bs_user2_chan_rx_succ": [36, 38], "bs_user2_bytes_rx": [1922, 2046]}, "loop_pr_m0": {"ue_chan_rx_succ": [73, 75], "ue_bytes_rx": [2232, 2294], "ue_bytes_tx": [2287, 2163], "bs_user2_chan_r … |
| K2c | Ersatzbezug | PL als BS: MAC-Statistik exakt gleich der unveraenderten C-Referenz mit dem Scheduler-Zeitpunkt der PL (SF_TICK bei TX-Symbol 40 fuer den naechsten Subframe, ARCH §2.3), MCS 0…6, beide Gegenseiten | erfüllt | ✔ **mac_statistik_pl_bs_gleich_referenz_mac_s40**: {"loop_pp_m0": {}, "loop_pp_m1": {}, "loop_pp_m2": {}, "loop_pp_m3": {}, "loop_pp_m4": {}, "loop_pp_m5": {}, "loop_pp_m6": {}, "loop_pr_m0": {}, "loop_pr_m1": {}, "loop_pr_m2": {}, "loop_pr_m3": {}, "loop_pr_m4": {}, "loop_pr_m5": {}, "loop_pr_m6": {}} |
| K2 | Selbstprobe | Bezugsschleife refloop (unveraenderte HNAP-Quellen) mit Scheduler bei tx_symbol 0 = summary.txt | erfüllt | ✔ **refloop_s0_gleich_summary_txt**: {"0": true, "6": true} |
| K3 | PLAN AP-50 | CNT_LATE = 0 (alle regulaeren Laeufe, beide Instanzen; dazu CNT_COMMIT_DROP = 0) | erfüllt | ✔ **cnt_late_0_alle_regulaeren_laeufe**: {"laeufe": 26, "fehlerhaft": []} |
| K4 | PLAN AP-50 | HNAP-Baum unveraendert (git status von HNAP4PlutoSDR, liquid-dsp, libfec vor und nach dem Lauf) | erfüllt | ✔ **hnap_baum_nachher_unveraendert**: {".": [0, 0], "liquid-dsp": [0, 0], "libfec": [0, 0]} |
| Z1 | PLAN [Review], ARCH §9 Z1 | UL-MCS-Wechsel (mac_bs_set_mcs) erscheint vor dem naechsten UL-Slot in USERTAB und der Slot dekodiert | erfüllt | ✔ **z1_ul_mcs_wechsel**: {"set_takt": 22025048, "usertab_neu_takt": 22025258, "erster_ul_slot": {"takt": 36431482, "mcs": 4, "crc_ok": 1}, "ul_slots_danach": 39, "davon_alte_mcs": 0, "crc_fehler": 0, "mac_ul_mcs_bs": 4, "mac_ul_mcs_ue": 4} |
| Z2 | PLAN [Review], ARCH §9 Z2 | Entfernen eines Nutzers loescht Kontext und USERTAB (ohne MAC-Patch: libliquid dynamisch und statisch; Rueckfall mit Patch) | erfüllt | ✔ **z2_nutzer_entfernen_remove**: {"entfernt_g": 12968, "ctx_cmd_loeschen": [146666706], "ctx_valid_aus": [6529254, 146666708], "usertab0_geschrieben": [3750, 146666718], "usertab_ende": "00000000", "plstat_del": 1, "shim_aufrufe": 1, "variante": "ohne_patch"}<br>✔ **z2_nutzer_entfernen_remove_static**: {"entfernt_g": 12968, "ctx_cmd_loeschen": [146666706], "ctx_valid_aus": [6529254, 146666708], "usertab0_geschrieben": [3750, 146666718], "usertab_ende": "00000000", "plstat_del": 1, "shim_aufrufe": 1, "variante": "ohne_patch"}<br>✔ **z2_nutzer_entfernen_remove_patched**: {"entfernt_g": 12968, "ctx_cmd_loeschen": [146666706], "ctx_valid_aus": [6529254, 146666708], "usertab0_geschrieben": [3750, 146666718], "usertab_ende": "00000000", "plstat_del": 1, "shim_aufrufe": 0, "variante": "patch"} |
| Z3 | PLAN [Review], ARCH §9 Z3 | userid, associated, TIMING_ADVANCE stehen nach dem Associate-Response in den Registern, bevor der erste UL-Slot gelatcht wird | erfüllt | ✔ **z3_userid_assoc_ta_vor_erstem_ul_latch**: {"assoziiert_takt": 7661815, "mac": {"userid": 2, "ta": 10}, "ta_soll": 10, "ue_id_takt": [7661815, 18], "ta_takt": [7661805, 10], "erster_ul_latch_takt": 12504070, "reg_ende": {"UE_ID": "212", "TA": 10}} |
| Z4 | PLAN [Review], ARCH §9 Z4 | RA wird in jedem Frame neu ausgeloest, bis assoziiert, mit hochzaehlendem rach_try_cnt | erfüllt | ✔ **z4_ra_je_frame_bis_assoziiert**: {"versuche": [0, 1, 2, 3], "rachuserid": [7], "frames": [1, 2, 3, 4], "bursts_gesendet": 4, "angenommener_versuch": 3, "assoziiert": true, "bursts_nach_assoziation": 0} |
| Z5 | ARCH §9 Z5 | TIMING_ADVANCE nach dem MAC gespiegelt (TA != 0 wirkt), bei Verbindungsende 0 | erfüllt | ✔ **z5_ta_gespiegelt_und_0_bei_verbindungsende**: {"assoc": {"bs_ta": 10, "bs_succ": 17, "bs_fail": 0}, "remove": {"verbindungsende_takt": 147132205, "ta_soll_vorher": 6, "ta_schreibzugriffe": [[3675, 0], [7661485, 6], [147132205, 0]], "ue_id_danach": ["0"], "ra_danach": 3}} |
| Z6 | ARCH §9 Z6 | get_tbs_size/get_ulctrl_slot_size der Andockschicht = H/phy/phy_common.c | erfüllt | ✔ **z6_get_tbs_size_gleich_phy_common**: TBS mcs=0 ref=496 pl=496 ok TBS mcs=1 ref=744 pl=744 ok TBS mcs=2 ref=1000 pl=1000 ok TBS mcs=3 ref=1500 pl=1500 ok TBS mcs=4 ref=1504 pl=1504 ok TBS mcs=5 ref=2256 pl=2256 ok TBS mcs=6 ref=2008 pl=2008 ok ULCTRL ref=24 pl=24 ok |
| Z7 | ARCH §9 Z7 | UE-Scheduler nach dem DLCTRL, einmal je Subframe, mac_ue_set_assignments vorher | erfüllt | ✔ **z7_ue_scheduler_nach_dlctrl_einmal_je_subframe**: {"laeufe": 25, "fehlerhaft": []} |
| Z8 | PLAN [Review] | ein um 30 ms verzoegerter Scheduler-Lauf fuehrt zu late_commit und nicht zu einem Schreiben in die laufende Paritaet (BS: Verzoegerung vor bzw. nach dem Lesen von SCHED_SNAP; UE: im Scheduler-Lauf) | erfüllt | ✔ **z8_30ms_verzoegert_late_a**: {"kein_schreiben_in_laufende_paritaet": {"schreibzugriffe": 1688, "verletzungen": []}, "z8_kein_verspaetetes_commit": {"CNT_COMMIT_DROP": 0}, "z8_late_commit": {"verpasste_latchpunkte_waehrend": 2, "CNT_LATE": 2, "err_status_or": 1, "irq_late": 1, "sw_ausgelassen": 1, "sw_abgebrochen": 0, "stall_takte": 1228800}}<br>✔ **z8_30ms_verzoegert_late_b**: {"kein_schreiben_in_laufende_paritaet": {"schreibzugriffe": 1453, "verletzungen": []}, "z8_kein_verspaetetes_commit": {"CNT_COMMIT_DROP": 0}, "z8_late_commit": {"verpasste_latchpunkte_waehrend": 2, "CNT_LATE": 2, "err_status_or": 1, "irq_late": 1, "sw_ausgelassen": 1, "sw_abgebrochen": 1, "stall_takte": 1228800}}<br>✔ **z8_30ms_verzoegert_late_ue**: {"kein_schreiben_in_laufende_paritaet": {"schreibzugriffe": 3431, "verletzungen": []}, "z8_kein_verspaetetes_commit": {"CNT_COMMIT_DROP": 0}, "z8_late_commit": {"verpasste_latchpunkte_waehrend": 2, "CNT_LATE": 4, "err_status_or": 1, "irq_late": 3, "sw_ausgelassen": 1, "sw_abgebrochen": 1, "stall_takte": 1228800}} |
| K9 | PLAN §6 [Review] | MAC ganz ohne Patch (eigenes ofdmframesync_destroy), Link-Reihenfolge geprueft | erfüllt | ✔ **link_reihenfolge_statisch_ps_programm**: ["ofdmframesync_destroy"] |
| K10 | PLAN AP-50 [Stufe 1] | Pflichten der Software (RATE_SHIFT 0x0E0D, PTT, LATCH_LEAD >= 2, SYMTAB nur bei tb_run = 0, SCHED_SNAP vor jedem COMMIT erneut gelesen), nie Schreiben in die laufende Paritaet, kein Budget-/FIFO-/AXI-Fehler | erfüllt | ✔ **pflichten_software_alle_laeufe**: {"laeufe": 32, "fehlerhaft": []}<br>✔ **nie_in_laufende_paritaet_geschrieben**: {"laeufe": 32, "fehlerhaft": []}<br>✔ **budget_fifo_axi_alle_laeufe**: {"laeufe": 32, "fehlerhaft": []} |
| K11 | Regel 3 | Gegenproben: Software-Mutanten und verfaelschte Sollwerte/Mitschriften werden erkannt | erfüllt | ✔ **mutanten_gebaut**: {"M1": true, "M2": true, "M3": true, "M4": true, "M5": true, "M6": true, "M7": true, "M8": true, "M9": true}<br>✔ **mutant_M1**: BS: SCHED_SNAP 1:1 statt (K, 0) an die MAC gespiegelt: ['ohne_crc_fehler', 'mac_statistik_gleich_bezug']<br>✔ **mutant_M2**: BS: USERTAB nach Scheduler-Lauf und mac_bs_rx_channel nicht nachgefuehrt: ['ohne_crc_fehler', 'z1_ulmcs_usertab_vor_slot_und_dekodiert']<br>✔ **mutant_M3**: BS: keine Zeitlage-Pruefung (Schnappschuss/TB_TX): ['kein_schreiben_in_laufende_paritaet', 'pflichten_software', 'z8_kein_verspaetetes_commit']<br>✔ **mutant_M4**: UE: RA nur im ersten Frame: ['z4_ra_je_frame_bis_assoziiert']<br>✔ **mutant_M5**: BS: Entfernen ohne CTX_CMD loeschen: ['z2_kontext_und_usertab_geloescht']<br>✔ **mutant_M6**: UE: TIMING_ADVANCE nicht gespiegelt: ['ohne_crc_fehler', 'z3_register_vor_erstem_ul_latch', 'z5_ta_ungleich_0_wirkt']<br>✔ **mutant_M7**: UE: mac_ue_set_assignments erst nach dem Scheduler: ['z7_ue_scheduler_je_dlctrl', 'ohne_crc_fehler', 'mac_statistik_gleich_bezug']<br>✔ **mutant_M8**: UE: UE_ID.associated nicht gespiegelt: ['ohne_crc_fehler']<br>✔ **mutant_M9**: BS: kein erneutes Lesen von SCHED_SNAP/TB_TX vor Schreiben und COMMIT: ['pflichten_software', 'z8_kein_verspaetetes_commit']<br>✔ **gegenprobe_falscher_bezug**: ["mac_statistik_gleich_bezug"]<br>✔ **gegenprobe_crc_fehler_eingefuegt**: ["ohne_crc_fehler", "mac_statistik_gleich_bezug"]<br>✔ **gegenprobe_paritaet**: ["kein_schreiben_in_laufende_paritaet"]<br>✔ **gegenprobe_usertab_nicht_geloescht**: ["z2_kontext_und_usertab_geloescht"] |
| K12 | Regel 4, Lieferumfang | Bau (PS-Software nativ/Patch/statisch, ARM-Uebersetzung, Kosimulation), Lint der Testbench-Huelle, erzeugte Kopfdateien aktuell, Radio-Rechnungen | erfüllt | ✔ **lint_tb_ap50**: ["HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK"]<br>✔ **ps_software_baut_nativ_patch_statisch**: {"nativ": [0, 0, []], "patch": [0, 0, []], "statisch": [0, 0, []]}<br>✔ **ps_software_arm_uebersetzt_und_gelinkt**: {"compiler": "arm-linux-gnueabihf-gcc", "quellen": 22, "fehler": [], "hnap_pl_arm": "aff73bcd, for GNU/Linux 3.2.0, with debug_info, not stripped"}<br>✔ **kopfdateien_aktuell**: hnap_regs.h rc=0, symtab_v1.h rc=0<br>✔ **hnap_up_sh_und_dt_fragment_syntax**: {"sh -n": [0, ""], "dtc": [0, "/home/kevin/claude-ralph/hnap/fpga/tb/ap50/build/dt_chk.dts:3.13-5.4: Warning (unit_address_vs_reg): /fpga-axi@0: node has a unit name, but no reg or ranges pro"]}<br>✔ **radio_rechnungen_gleich_referenzformeln**: ["RESULT PASS"]<br>✔ **kosimulation_gebaut**: ["build ok"] |
| K13 | Lieferumfang | Werkzeuge (hnapctl check-clk, iqcap, FEC-Job) gegen das Modell | erfüllt | ✔ **werkzeuge_gegen_modell**: {"werkzeug_check_clk": "0 ID 0x484e4150, STAT_LCLK_HZ 209715 (Soll 209715 +- 30), STAT_STROBE adc 4 dac 4 phase 2", "werkzeug_iqcap_gleich_tb": {"n": "2048", "t0": "59056", "checked": "2048", "mismatch": "0", "sum_abs": "4480299"}, "werkzeug_fec_job_gleich_r4": {"nsoft": "1008", "nbytes": "62", "crc_ok": "1", "equal": "1"}} |
| K14 | Regel 5 sinngemaess | Taktraster wie am Geraet (390,625 clk je Abtastwert, l_clk 8,192 MHz): MAC-Statistik gleich dem 160er-Lauf | erfüllt | ✔ **raster_390_gleiche_mac_statistik**: {"c390": {"packets_offered_per_direction": 38, "ue_chan_rx_succ": 73, "ue_chan_rx_fail": 0, "ue_bytes_rx": 2232, "ue_bytes_tx": 2287, "ue_timing_advance": 0, "ue_associated": 1, "ue_userid": 2, "bs_user2_chan_rx_succ": 76, "bs_user2_chan_rx_fail": 0, "bs_user2_bytes_rx": 2170, "bs_user2_bytes_tx": 2289, "bs_user2_timingadvance": 0}, "c160_gleich": true, "sekunden": 771.5} |
| K0 | Regel 1/7 | Vektorbestand (Pruefsummen) und HNAP-Baum vor dem Lauf | erfüllt | ✔ **vektorbestand**: vectors rc=0, vectors_ext rc=0<br>✔ **hnap_baum_vorher_unveraendert**: {".": [0, 0], "liquid-dsp": [0, 0], "libfec": [0, 0]} |

## 2. MAC-Statistik der loop-Läufe (48 Subframes ab dem ersten vollständig gesendeten Frame, idealer Kanal)

Bezug je Zeile: `summary.txt` = `ref/vectors/loop_mcs<N>/summary.txt`; `ref S0` = refloop mit Scheduler bei tx_symbol 0 (= Schleife von summary.txt, Selbstprobe K2); `ref S40` = dieselben unveränderten Quellen mit dem Scheduler-Zeitpunkt der PL (SF_TICK bei Symbol 40, Ziel = nächster Subframe, der MAC (K, 0) gezeigt). `pp` = PL-BS ↔ PL-UE, `pr` = PL-BS ↔ Referenz-UE, `rp` = Referenz-BS (wie test_mac) ↔ PL-UE. Werte: ue_succ/ue_fail/ue_bytes_rx/ue_bytes_tx | bs_succ/bs_fail/bs_bytes_rx/bs_bytes_tx | TA.

| MCS | Quelle | UE succ/fail/rx/tx | BS succ/fail/rx/tx | TA UE/BS | gleich Bezug |
|---:|---|---|---|---|---|
| 0 | summary.txt | 75/0/2294/2163 | 74/0/2108/2294 | 0/0 |  |
| 0 | ref S0 | 75/0/2294/2163 | 74/0/2108/2294 | 0/0 |  |
| 0 | ref S40 | 73/0/2232/2287 | 76/0/2170/2289 | 0/0 |  |
| 0 | pp (Bezug S40) | 73/0/2232/2287 | 76/0/2170/2289 | 0/0 | ja |
| 0 | pr (Bezug S40) | 73/0/2232/2287 | 76/0/2170/2289 | 0/0 | ja |
| 0 | rp (Bezug summary/S0) | 75/0/2294/2163 | 74/0/2108/2294 | 0/0 | ja |
| 1 | ref S0 | 38/0/2294/2294 | 42/0/2294/2294 | 0/0 |  |
| 1 | ref S40 | 37/0/2232/2232 | 42/0/2232/2294 | 0/0 |  |
| 1 | pp (Bezug S40) | 37/0/2232/2232 | 42/0/2232/2294 | 0/0 | ja |
| 1 | pr (Bezug S40) | 37/0/2232/2232 | 42/0/2232/2294 | 0/0 | ja |
| 1 | rp (Bezug summary/S0) | 38/0/2294/2294 | 42/0/2294/2294 | 0/0 | ja |
| 2 | ref S0 | 38/0/2294/2294 | 42/0/2294/2294 | 0/0 |  |
| 2 | ref S40 | 37/0/2232/2170 | 40/0/2170/2294 | 0/0 |  |
| 2 | pp (Bezug S40) | 37/0/2232/2170 | 40/0/2170/2294 | 0/0 | ja |
| 2 | pr (Bezug S40) | 37/0/2232/2170 | 40/0/2170/2294 | 0/0 | ja |
| 2 | rp (Bezug summary/S0) | 38/0/2294/2294 | 42/0/2294/2294 | 0/0 | ja |
| 3 | ref S0 | 38/0/2294/2232 | 41/0/2232/2294 | 0/0 |  |
| 3 | ref S40 | 37/0/2232/2046 | 38/0/2046/2294 | 0/0 |  |
| 3 | pp (Bezug S40) | 37/0/2232/2046 | 38/0/2046/2294 | 0/0 | ja |
| 3 | pr (Bezug S40) | 37/0/2232/2046 | 38/0/2046/2294 | 0/0 | ja |
| 3 | rp (Bezug summary/S0) | 38/0/2294/2232 | 41/0/2232/2294 | 0/0 | ja |
| 4 | ref S0 | 38/0/2294/2108 | 39/0/2108/2294 | 0/0 |  |
| 4 | ref S40 | 37/0/2232/2046 | 38/0/2046/2294 | 0/0 |  |
| 4 | pp (Bezug S40) | 37/0/2232/2046 | 38/0/2046/2294 | 0/0 | ja |
| 4 | pr (Bezug S40) | 37/0/2232/2046 | 38/0/2046/2294 | 0/0 | ja |
| 4 | rp (Bezug summary/S0) | 38/0/2294/2108 | 39/0/2108/2294 | 0/0 | ja |
| 5 | ref S0 | 38/0/2294/2108 | 39/0/2108/2294 | 0/0 |  |
| 5 | ref S40 | 37/0/2232/1860 | 35/0/1860/2294 | 0/0 |  |
| 5 | pp (Bezug S40) | 37/0/2232/1860 | 35/0/1860/2294 | 0/0 | ja |
| 5 | pr (Bezug S40) | 37/0/2232/1860 | 35/0/1860/2294 | 0/0 | ja |
| 5 | rp (Bezug summary/S0) | 38/0/2294/2108 | 39/0/2108/2294 | 0/0 | ja |
| 6 | summary.txt | 38/0/2294/2046 | 38/0/2046/2294 | 0/0 |  |
| 6 | ref S0 | 38/0/2294/2046 | 38/0/2046/2294 | 0/0 |  |
| 6 | ref S40 | 37/0/2232/1922 | 36/0/1922/2294 | 0/0 |  |
| 6 | pp (Bezug S40) | 37/0/2232/1922 | 36/0/1922/2294 | 0/0 | ja |
| 6 | pr (Bezug S40) | 37/0/2232/1922 | 36/0/1922/2294 | 0/0 | ja |
| 6 | rp (Bezug summary/S0) | 38/0/2294/2046 | 38/0/2046/2294 | 0/0 | ja |

## 3. Kosimulationsläufe

| Lauf | Modus | Szenario | MCS | Sekunden | Ergebnis | nicht erfüllte Prüfungen |
|---|---|---|---:|---:|---|---|
| assoc | pp | assoc | 2 | 192.4 | ok |  |
| late_a | pp | late_a | 3 | 179.5 | ok |  |
| late_b | pp | late_b | 3 | 162.6 | ok |  |
| late_ue | pp | late_ue | 3 | 177.9 | ok |  |
| loop_pp_m0 | pp | loop | 0 | 335.0 | ok |  |
| loop_pp_m0_c390 | pp | loop | 0 | 771.5 | ok |  |
| loop_pp_m1 | pp | loop | 1 | 341.7 | ok |  |
| loop_pp_m2 | pp | loop | 2 | 351.9 | ok |  |
| loop_pp_m3 | pp | loop | 3 | 386.8 | ok |  |
| loop_pp_m4 | pp | loop | 4 | 375.7 | ok |  |
| loop_pp_m5 | pp | loop | 5 | 378.7 | ok |  |
| loop_pp_m6 | pp | loop | 6 | 369.8 | ok |  |
| loop_pr_m0 | pr | loop | 0 | 353.3 | ok |  |
| loop_pr_m1 | pr | loop | 1 | 355.5 | ok |  |
| loop_pr_m2 | pr | loop | 2 | 355.9 | ok |  |
| loop_pr_m3 | pr | loop | 3 | 364.4 | ok |  |
| loop_pr_m4 | pr | loop | 4 | 349.7 | ok |  |
| loop_pr_m5 | pr | loop | 5 | 339.6 | ok |  |
| loop_pr_m6 | pr | loop | 6 | 336.6 | ok |  |
| loop_rp_m0 | rp | loop | 0 | 324.3 | ok |  |
| loop_rp_m1 | rp | loop | 1 | 296.2 | ok |  |
| loop_rp_m2 | rp | loop | 2 | 319.7 | ok |  |
| loop_rp_m3 | rp | loop | 3 | 304.8 | ok |  |
| loop_rp_m4 | rp | loop | 4 | 319.7 | ok |  |
| loop_rp_m5 | rp | loop | 5 | 308.4 | ok |  |
| loop_rp_m6 | rp | loop | 6 | 297.0 | ok |  |
| mut_M1 | pp | loop | 0 | 387.1 | erkannt | ohne_crc_fehler, mac_statistik_gleich_bezug |
| mut_M2 | pp | ulmcs | 0 | 406.2 | erkannt | ohne_crc_fehler, z1_ulmcs_usertab_vor_slot_und_dekodiert |
| mut_M3 | pp | late_a | 3 | 214.5 | erkannt | kein_schreiben_in_laufende_paritaet, pflichten_software, z8_kein_verspaetetes_commit |
| mut_M4 | pp | raretry | 1 | 273.7 | erkannt | z4_ra_je_frame_bis_assoziiert |
| mut_M5 | pp | remove | 0 | 1023.5 | erkannt | z2_kontext_und_usertab_geloescht |
| mut_M6 | pp | assoc | 2 | 194.8 | erkannt | ohne_crc_fehler, z3_register_vor_erstem_ul_latch, z5_ta_ungleich_0_wirkt |
| mut_M7 | pp | loop | 0 | 246.2 | erkannt | z7_ue_scheduler_je_dlctrl, ohne_crc_fehler, mac_statistik_gleich_bezug |
| mut_M8 | pp | raretry | 1 | 230.5 | erkannt | ohne_crc_fehler |
| mut_M9 | pp | late_b | 3 | 138.6 | erkannt | pflichten_software, z8_kein_verspaetetes_commit |
| raretry | pp | raretry | 1 | 333.7 | ok |  |
| remove | pp | remove | 0 | 998.4 | ok |  |
| remove_patched | pp | remove | 0 | 1031.3 | ok |  |
| remove_static | pp | remove | 0 | 1047.4 | ok |  |
| tools | pp | tools | 0 | 102.5 | ok |  |
| ulmcs | pp | ulmcs | 0 | 528.9 | ok |  |

Mutanten (`mut_*`) sind veränderte Kopien von `sw/` (Beschreibung in `run_ap50.py`, MUTANTS); „erkannt“ heißt: mindestens eine Prüfung schlägt fehl.

## 4. Einzelprüfungen

```
K0 PASS vektorbestand vectors rc=0, vectors_ext rc=0
K0 PASS hnap_baum_vorher_unveraendert {".": [0, 0], "liquid-dsp": [0, 0], "libfec": [0, 0]}
K12 PASS lint_tb_ap50 ["HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK"]
K12 PASS ps_software_baut_nativ_patch_statisch {"nativ": [0, 0, []], "patch": [0, 0, []], "statisch": [0, 0, []]}
K9 PASS link_reihenfolge_statisch_ps_programm ["ofdmframesync_destroy"]
K12 PASS ps_software_arm_uebersetzt_und_gelinkt {"compiler": "arm-linux-gnueabihf-gcc", "quellen": 22, "fehler": [], "hnap_pl_arm": "aff73bcd, for GNU/Linux 3.2.0, with debug_info, not stripped"}
K12 PASS kopfdateien_aktuell hnap_regs.h rc=0, symtab_v1.h rc=0
K12 PASS hnap_up_sh_und_dt_fragment_syntax {"sh -n": [0, ""], "dtc": [0, "/home/kevin/claude-ralph/hnap/fpga/tb/ap50/build/dt_chk.dts:3.13-5.4: Warning (unit_address_vs_reg): /fpga-axi@0: node has a unit name, but no reg or ranges pro"]}
K2 PASS refloop_s0_gleich_summary_txt {"0": true, "6": true}
K2b PASS beleg_scheduler_symbol_abtastung_info {"symbole_30_61_mit_summary_fuer_mcs0_und_6": [], "nur_mcs6": [61], "nur_mcs0": []}
Z6 PASS z6_get_tbs_size_gleich_phy_common TBS mcs=0 ref=496 pl=496 ok TBS mcs=1 ref=744 pl=744 ok TBS mcs=2 ref=1000 pl=1000 ok TBS mcs=3 ref=1500 pl=1500 ok TBS mcs=4 ref=1504 pl=1504 ok TBS mcs=5 ref=2256 pl=2256 ok TBS mcs=6 ref=2008 pl=2008 ok ULCTRL ref=24 pl=24 ok
K12 PASS radio_rechnungen_gleich_referenzformeln ["RESULT PASS"]
K12 PASS kosimulation_gebaut ["build ok"]
K11 PASS mutanten_gebaut {"M1": true, "M2": true, "M3": true, "M4": true, "M5": true, "M6": true, "M7": true, "M8": true, "M9": true}
K14 PASS raster_390_gleiche_mac_statistik {"c390": {"packets_offered_per_direction": 38, "ue_chan_rx_succ": 73, "ue_chan_rx_fail": 0, "ue_bytes_rx": 2232, "ue_bytes_tx": 2287, "ue_timing_advance": 0, "ue_associated": 1, "ue_userid": 2, "bs_user2_chan_rx_succ": 76, "bs_user2_chan_rx_fail": 0, "bs_user2_bytes_rx": 2170, "bs_user2_bytes_tx": 2289, "bs_user2_timingadvance": 0}, "c160_gleich": true, "sekunden": 771.5}
K1 PASS assoziation_und_daten_beide_rollen_ohne_crc 21 Laeufe (pp/pr/rp x MCS 0..6)
K2a PASS mac_statistik_pl_ue_gleich_summary_txt {"loop_rp_m0": {}, "loop_rp_m1": {}, "loop_rp_m2": {}, "loop_rp_m3": {}, "loop_rp_m4": {}, "loop_rp_m5": {}, "loop_rp_m6": {}}
K2c PASS mac_statistik_pl_bs_gleich_referenz_mac_s40 {"loop_pp_m0": {}, "loop_pp_m1": {}, "loop_pp_m2": {}, "loop_pp_m3": {}, "loop_pp_m4": {}, "loop_pp_m5": {}, "loop_pp_m6": {}, "loop_pr_m0": {}, "loop_pr_m1": {}, "loop_pr_m2": {}, "loop_pr_m3": {}, "loop_pr_m4": {}, "loop_pr_m5": {}, "loop_pr_m6": {}}
K2b FAIL mac_statistik_pl_bs_gleich_summary_txt {"loop_pp_m0": {"ue_chan_rx_succ": [73, 75], "ue_bytes_rx": [2232, 2294], "ue_bytes_tx": [2287, 2163], "bs_user2_chan_rx_succ": [76, 74], "bs_user2_bytes_rx": [2170, 2108], "bs_user2_bytes_tx": [2289, 2294]}, "loop_pp_m6": {"ue_chan_rx_succ": [37, 38], "ue_bytes_rx": [2232, 2294], "ue_bytes_tx": [1922, 2046], "bs_user2_chan_rx_succ": [36, 38], "bs_user2_bytes_rx": [1922, 2046]}, "loop_pr_m0": {"ue_chan_rx_succ": [73, 75], "ue_bytes_rx": [2232, 2294], "ue_bytes_tx": [2287, 2163], "bs_user2_chan_rx_succ": [76, 74], "bs_user2_bytes_rx": [2170, 2108], "bs_user2_bytes_tx": [2289, 2294]}, "loop_pr_m6": {"ue_chan_rx_succ": [37, 38], "ue_bytes_rx": [2232, 2294], "ue_bytes_tx": [1922, 2046], "bs_user2_chan_rx_succ": [36, 38], "bs_user2_bytes_rx": [1922, 2046]}}
K3 PASS cnt_late_0_alle_regulaeren_laeufe {"laeufe": 26, "fehlerhaft": []}
Z1 PASS z1_ul_mcs_wechsel {"set_takt": 22025048, "usertab_neu_takt": 22025258, "erster_ul_slot": {"takt": 36431482, "mcs": 4, "crc_ok": 1}, "ul_slots_danach": 39, "davon_alte_mcs": 0, "crc_fehler": 0, "mac_ul_mcs_bs": 4, "mac_ul_mcs_ue": 4}
Z2 PASS z2_nutzer_entfernen_remove {"entfernt_g": 12968, "ctx_cmd_loeschen": [146666706], "ctx_valid_aus": [6529254, 146666708], "usertab0_geschrieben": [3750, 146666718], "usertab_ende": "00000000", "plstat_del": 1, "shim_aufrufe": 1, "variante": "ohne_patch"}
Z2 PASS z2_nutzer_entfernen_remove_static {"entfernt_g": 12968, "ctx_cmd_loeschen": [146666706], "ctx_valid_aus": [6529254, 146666708], "usertab0_geschrieben": [3750, 146666718], "usertab_ende": "00000000", "plstat_del": 1, "shim_aufrufe": 1, "variante": "ohne_patch"}
Z2 PASS z2_nutzer_entfernen_remove_patched {"entfernt_g": 12968, "ctx_cmd_loeschen": [146666706], "ctx_valid_aus": [6529254, 146666708], "usertab0_geschrieben": [3750, 146666718], "usertab_ende": "00000000", "plstat_del": 1, "shim_aufrufe": 0, "variante": "patch"}
Z3 PASS z3_userid_assoc_ta_vor_erstem_ul_latch {"assoziiert_takt": 7661815, "mac": {"userid": 2, "ta": 10}, "ta_soll": 10, "ue_id_takt": [7661815, 18], "ta_takt": [7661805, 10], "erster_ul_latch_takt": 12504070, "reg_ende": {"UE_ID": "212", "TA": 10}}
Z4 PASS z4_ra_je_frame_bis_assoziiert {"versuche": [0, 1, 2, 3], "rachuserid": [7], "frames": [1, 2, 3, 4], "bursts_gesendet": 4, "angenommener_versuch": 3, "assoziiert": true, "bursts_nach_assoziation": 0}
Z5 PASS z5_ta_gespiegelt_und_0_bei_verbindungsende {"assoc": {"bs_ta": 10, "bs_succ": 17, "bs_fail": 0}, "remove": {"verbindungsende_takt": 147132205, "ta_soll_vorher": 6, "ta_schreibzugriffe": [[3675, 0], [7661485, 6], [147132205, 0]], "ue_id_danach": ["0"], "ra_danach": 3}}
Z7 PASS z7_ue_scheduler_nach_dlctrl_einmal_je_subframe {"laeufe": 25, "fehlerhaft": []}
Z8 PASS z8_30ms_verzoegert_late_a {"kein_schreiben_in_laufende_paritaet": {"schreibzugriffe": 1688, "verletzungen": []}, "z8_kein_verspaetetes_commit": {"CNT_COMMIT_DROP": 0}, "z8_late_commit": {"verpasste_latchpunkte_waehrend": 2, "CNT_LATE": 2, "err_status_or": 1, "irq_late": 1, "sw_ausgelassen": 1, "sw_abgebrochen": 0, "stall_takte": 1228800}}
Z8 PASS z8_30ms_verzoegert_late_b {"kein_schreiben_in_laufende_paritaet": {"schreibzugriffe": 1453, "verletzungen": []}, "z8_kein_verspaetetes_commit": {"CNT_COMMIT_DROP": 0}, "z8_late_commit": {"verpasste_latchpunkte_waehrend": 2, "CNT_LATE": 2, "err_status_or": 1, "irq_late": 1, "sw_ausgelassen": 1, "sw_abgebrochen": 1, "stall_takte": 1228800}}
Z8 PASS z8_30ms_verzoegert_late_ue {"kein_schreiben_in_laufende_paritaet": {"schreibzugriffe": 3431, "verletzungen": []}, "z8_kein_verspaetetes_commit": {"CNT_COMMIT_DROP": 0}, "z8_late_commit": {"verpasste_latchpunkte_waehrend": 2, "CNT_LATE": 4, "err_status_or": 1, "irq_late": 3, "sw_ausgelassen": 1, "sw_abgebrochen": 1, "stall_takte": 1228800}}
K10 PASS pflichten_software_alle_laeufe {"laeufe": 32, "fehlerhaft": []}
K10 PASS nie_in_laufende_paritaet_geschrieben {"laeufe": 32, "fehlerhaft": []}
K10 PASS budget_fifo_axi_alle_laeufe {"laeufe": 32, "fehlerhaft": []}
K13 PASS werkzeuge_gegen_modell {"werkzeug_check_clk": "0 ID 0x484e4150, STAT_LCLK_HZ 209715 (Soll 209715 +- 30), STAT_STROBE adc 4 dac 4 phase 2", "werkzeug_iqcap_gleich_tb": {"n": "2048", "t0": "59056", "checked": "2048", "mismatch": "0", "sum_abs": "4480299"}, "werkzeug_fec_job_gleich_r4": {"nsoft": "1008", "nbytes": "62", "crc_ok": "1", "equal": "1"}}
K11 PASS mutant_M1 BS: SCHED_SNAP 1:1 statt (K, 0) an die MAC gespiegelt: ['ohne_crc_fehler', 'mac_statistik_gleich_bezug']
K11 PASS mutant_M2 BS: USERTAB nach Scheduler-Lauf und mac_bs_rx_channel nicht nachgefuehrt: ['ohne_crc_fehler', 'z1_ulmcs_usertab_vor_slot_und_dekodiert']
K11 PASS mutant_M3 BS: keine Zeitlage-Pruefung (Schnappschuss/TB_TX): ['kein_schreiben_in_laufende_paritaet', 'pflichten_software', 'z8_kein_verspaetetes_commit']
K11 PASS mutant_M4 UE: RA nur im ersten Frame: ['z4_ra_je_frame_bis_assoziiert']
K11 PASS mutant_M5 BS: Entfernen ohne CTX_CMD loeschen: ['z2_kontext_und_usertab_geloescht']
K11 PASS mutant_M6 UE: TIMING_ADVANCE nicht gespiegelt: ['ohne_crc_fehler', 'z3_register_vor_erstem_ul_latch', 'z5_ta_ungleich_0_wirkt']
K11 PASS mutant_M7 UE: mac_ue_set_assignments erst nach dem Scheduler: ['z7_ue_scheduler_je_dlctrl', 'ohne_crc_fehler', 'mac_statistik_gleich_bezug']
K11 PASS mutant_M8 UE: UE_ID.associated nicht gespiegelt: ['ohne_crc_fehler']
K11 PASS mutant_M9 BS: kein erneutes Lesen von SCHED_SNAP/TB_TX vor Schreiben und COMMIT: ['pflichten_software', 'z8_kein_verspaetetes_commit']
K11 PASS gegenprobe_falscher_bezug ["mac_statistik_gleich_bezug"]
K11 PASS gegenprobe_crc_fehler_eingefuegt ["ohne_crc_fehler", "mac_statistik_gleich_bezug"]
K11 PASS gegenprobe_paritaet ["kein_schreiben_in_laufende_paritaet"]
K11 PASS gegenprobe_usertab_nicht_geloescht ["z2_kontext_und_usertab_geloescht"]
K4 PASS hnap_baum_nachher_unveraendert {".": [0, 0], "liquid-dsp": [0, 0], "libfec": [0, 0]}
```

## 5. Befund K2b (PL als BS gegen summary.txt)

`summary.txt` entsteht mit dem BS-Scheduler bei `tx_symbol == 0` für den **laufenden** Subframe ohne Verarbeitungszeit (`H/runtime/test_mac.c:131`). Eine BS mit PL-PHY muss vor dem Latch-Punkt committen (ARCH §2.3: SF_TICK bei Symbol `SCHED_SYM` = 40 für den nächsten Subframe; auch `H/runtime/basestation.c` startet den Scheduler erst nach Symbol 47). Gemessen mit den unveränderten HNAP-Quellen (`refloop`, nur der Scheduler-Zeitpunkt variiert, Tabelle §2 und Prüfung `beleg_scheduler_symbol_abtastung_info`): kein Scheduler-Symbol 30…61 liefert für MCS 0 **und** 6 die Zahlen von `summary.txt`; Ursache sind die zum Fensterende (48 Subframes) noch nicht zugestellten Rahmen. Die PL als BS stimmt in allen 14 Läufen exakt mit dieser Referenz bei ihrem Scheduler-Zeitpunkt überein (K2c) und hat keinen CRC-Fehler (K1); die PL als UE stimmt mit `summary.txt` exakt überein (K2a). Das wörtliche Kriterium ist für die BS-Rolle mit einer PL-PHY nach ARCH §2.3 nicht erreichbar – deshalb ehrlich als nicht erfüllt geführt (Exit-Code von `make all` ≠ 0).

## 6. Entscheidungen (Einzelheiten `docs/abweichungen/ap50.md`)

- Der BS-MAC wird beim SF_TICK (tx_subframe, tx_symbol) = (Schnappschuss + 1, 0) gezeigt (F1): mit dem Schnappschuss 1:1 erzeugt die unveränderte MAC einen ULCTRL-CRC-Fehler bei jedem neuen Nutzer (gemessen, Mutant M1).
- Nutzer entfernen ohne MAC-Patch: eigenes `ofdmframesync_destroy` (`sw/pl_fs_shim.c`), Link-Reihenfolge mit libliquid.so und libliquid.a geprüft; Rückfall-Patch `sw/patch/mac_bs_ctxidx.patch` ebenfalls geprüft (F7).
- Random Access beim DLCTRL von Subframe 1 (statt 0, F2); Zeitschutz über SCHED_SNAP und TB_TX (F3/F4); USERTAB nach jedem Scheduler-Lauf und jedem `mac_bs_rx_channel` (F5); `get_tbs_size` als Bit-Tabelle inkl. 1500 bit bei MCS 3 (F8).
- Kosimulation: Zeitmaßstab HNAP-Zeit; Verkehr mit logischer Gleichzeitigkeit wie die Referenzschleife; Statistik über die Bezugszeit jedes MAC-Ereignisses; `RX_OFFSET_SMP`/`UL_OFFSET_SMP` = 183 für die Kopplung an die C-Referenz (gemessene Zusatzlaufzeit 165 + 18); Referenzseite mit `M_PERTURB` und ohne tcache (Softbits 127 wie der Harness).

## 7. OFFEN

1. Am Gerät (AP-60/61): Bindung von `generic-uio` (Bootargument `uio_pdrv_genirq.of_id=generic-uio`, D07 O4), IRQ-Nummer (SPI 29 bei DIRECT, D07 O13), ADI-Registerstand nach dem Binden (O5/O15), zweifaches Laden (O11), Echtzeit (SCHED_FIFO; `CNT_LATE` im Dauerlauf), AGC und LO-Abgleich (nur die Rechnungen geprüft), TAP-Verkehr, `hnap_up.sh` (nur Syntax).
2. `iqplay` ist gebaut, aber nicht gegen das Modell geprüft (würde den laufenden Sender überschreiben); `iqcap`, `hnapctl check-clk`/Status und der FEC-Job sind geprüft.
3. ARM: Übersetzen und Linken mit dem Xilinx-Kreuzcompiler; aus liquid nur `crc.c` + `byte_utilities.c` (Kopie `ref/src/liquid-dsp`). Die liquid-Bibliothek des Geräts ist nicht gebaut/geprüft.
4. K2b (siehe §5) bleibt nicht erfüllt; zu entscheiden in der Konsolidierung, ob das Kriterium für die BS-Rolle auf den Bezug „unveränderte Referenz mit dem Scheduler-Zeitpunkt von ARCH §2.3“ (K2c) umgestellt wird.
5. Für die Konsolidierung von ARCH: §2.3 Spiegel (K, 0); §8.4 RA bei Subframe 1; §9 Tabelle (Umsetzung F5–F9, eigenes `ofdmframesync_destroy` erspart den Patch); §11 Nr. 17 Doppel-Assoziation → neu binden.
