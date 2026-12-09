/* hnap_pl_main.c - HNAP-Programm fuer den LibreSDR mit PL-PHY (BS oder UE), ersetzt basestation.c/client.c
 *
 *   hnap_pl -r bs|ue [-d /dev/uioN|mem] [-g rxgain] [-t txgain] [-u ul_stufe] [-m dl_stufe] [-l log]
 *           [--sched-sym N] [--latch-lead N] [--rx-offset N] [--ul-offset N] [--agc] [--lo-correct]
 *           [--dl-lo HZ] [--ul-lo HZ] [--no-rf-enable] [--no-tap] [--ng-muster STUFE] [--ta-korr N]
 *
 * HNAP-NG Stufe A (ng/fpga/einbau_plan.md §1.6, §1.7): -u/-m nehmen die Stufe 0 ... 14 (ng/sim/stufen.py; 0 = QPSK 1/5
 * ... 14 = 256QAM 5/6), das Programm rechnet sie über die Index-Tafel (pl_tbs.c) in den MAC-Index um und fordert
 * sie wie bisher über mac_ue_req_mcs_change an (nur UE, nur wenn sie von der Vorgabe Stufe 2 = Index 0 abweicht).
 * --ng-muster STUFE (nur BS): statt des MAC-Schedulers belegt die BS alle DL-Schlitze mit Zählermuster + CRC16 in
 * dieser Stufe (pl_ng_muster; Meilenstein M1: am UE mit iqcap aufzeichnen, offline mit ng/sim dekodieren); ohne TAP.
 * Stand M2 (NG-Empfang im PL): Vorgaben ohne Zusatzschalter PTT = lead 68 / tail 34 (Auslauf des Sendetiefpasses) und
 * RX_OFFSET_SMP = UL_OFFSET_SMP = 35 (Laufzeit Ratenwandler + Sendetiefpass je Richtung; --rx-offset/--ul-offset
 * überschreiben). Am Gerät nachzumessen: rach_timing (Zeile "[PL BS] RA ..." bzw. "[PL UE] angemeldet ..."), Soll
 * 0 ... 32. Alle 10 s eine Zeile "[BS|UE] NG: ..." mit den Paketen 0xA6 seit der letzten Zeile (Stufe, falsche
 * Prüfsummen, Durchläufe, SNR, Ablage, Zeitlage) und den Zählern CNT_CRC_OK_DATA/CNT_CRC_BAD_DATA der PL; beim Ende
 * die ganze Statistik.
 * --ta-korr N (nur UE; am Gerät gefunden, AP-60): Zuschlag zum Zeitvorhalt der MAC in Abtastwerten, wirkt nach der
 * Anmeldung (negativ = später senden). Ebenfalls aus AP-60: mit -t bleibt TX1 fest, die Frequenz wird nachgestimmt,
 * solange der Rest über 30 Hz liegt, und die Stufenanfrage wird alle 16 Rahmen wiederholt.
 * Der Bitstrom muss FEATURES[5] (NG) melden, sonst bricht der Start mit Kode 1 ab (pl_init_common).
 * Nach dem Funkversuch M2: der Start setzt einmal alle Teil-Resets der PL (pl_init_common), ein Neustart des Programms
 * braucht keinen neuen Hochlauf mehr; die NG-Zeile nennt die ERR_STATUS-Bits seit der letzten Zeile, CNT_TX_SAT und
 * CNT_AFIFO_ERR; die BS warnt, wenn tau eines Nutzers 10 s lang im Mittel außerhalb -12 ... +4 Achtel liegt.
 *
 * Voraussetzung: sw/hnap_up.sh hat Bitstrom, Treiber, FIR, Rate, LO und Gain eingestellt und CTRL.rf_enable
 * gesetzt (ARCH §9). Das Programm stellt die PL ein (pl_init_common), startet den TAP-Thread der unveraenderten
 * MAC (mac_*_tap_rx_th) und laeuft dann in der Ereignis-Schleife (pl_event_loop) mit SCHED_FIFO.
 * AD9361: gain_control_mode = manual einmal beim Start, -g/-t synchron vor der Echtzeit; danach schreibt nur noch der
 * Funkfaden (pl_radio_worker, SCHED_OTHER) die AGC- und LO-Auftraege (docs/11 R5, AP-52). TX2 wird nie geschrieben.
 * Taktwaechter (C6): STAT_LCLK_HZ alle 100 ms; ausserhalb 85899 +- 9 werden CTRL.rf_enable geloescht, TX1 auf -89 dB
 * beauftragt und das Programm mit Kode 3 beendet.
 *
 * Exit-Code: 0 Ende (SIGINT/SIGTERM), 1 PL-Geraet bzw. Start, 2 Aufruf, 3 Taktwaechter (STAT_LCLK_HZ ausserhalb).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <getopt.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "pl_event_loop.h"
#include "pl_radio.h"

static volatile int g_stop = 0;
static void on_sig(int s) { (void)s; g_stop = 1; }

static const struct option OPTS[] = {
    {"role", required_argument, NULL, 'r'}, {"dev", required_argument, NULL, 'd'},
    {"rxgain", required_argument, NULL, 'g'}, {"txgain", required_argument, NULL, 't'},
    {"ul-mcs", required_argument, NULL, 'u'}, {"dl-mcs", required_argument, NULL, 'm'},
    {"log", required_argument, NULL, 'l'}, {"sched-sym", required_argument, NULL, 1},
    {"latch-lead", required_argument, NULL, 2}, {"rx-offset", required_argument, NULL, 3},
    {"ul-offset", required_argument, NULL, 4}, {"agc", no_argument, NULL, 5}, {"lo-correct", no_argument, NULL, 6},
    {"dl-lo", required_argument, NULL, 7}, {"ul-lo", required_argument, NULL, 8},
    {"no-rf-enable", no_argument, NULL, 9}, {"no-tap", no_argument, NULL, 10}, {"help", no_argument, NULL, 'h'},
    {"ng-muster", required_argument, NULL, 11}, {"ta-korr", required_argument, NULL, 12},
    {NULL, 0, NULL, 0}};

static void usage(void)
{
    printf("hnap_pl -r bs|ue [-d /dev/uioN|mem] [-g rxgain] [-t txgain] [-u ul_stufe] [-m dl_stufe] [-l loglevel]\n"
           "        [--sched-sym N] [--latch-lead N] [--rx-offset N] [--ul-offset N] [--agc] [--lo-correct]\n"
           "        [--dl-lo HZ] [--ul-lo HZ] [--no-rf-enable] [--no-tap] [--ng-muster STUFE] [--ta-korr N]\n"
           "HNAP-NG: -u/-m/--ng-muster nehmen die Stufe 0 ... %u (0 = QPSK 1/5 ... 14 = 256QAM 5/6), Vorgabe 2;\n"
           "      --ng-muster nur BS: alle DL-Schlitze mit Zählermuster + CRC16 statt MAC-Daten\n"
           "      --ta-korr N nur UE: Zuschlag zum Zeitvorhalt in Abtastwerten (negativ = später senden); Ausgangswert 0.\n"
           "         Die Zeitlage liest man an der BS ab: tau in ihrer Zeile \"[BS] NG: ...\" (1/8 Abtastwert, gut %d ... %+d,\n"
           "         Mitte %d; +1 in --ta-korr verschiebt tau um -8). Liegt tau 10 s lang im Mittel außerhalb %d ... %+d,\n"
           "         schreibt die BS eine Warnzeile mit dem passenden --ta-korr.\n"
           "      Vorgaben: PTT lead %u tail %u, --rx-offset %d (BS), --ul-offset %d (UE); alle 10 s eine Zeile \"NG: ...\"\n"
           "Exit: 0 Ende, 1 PL-Geraet/Start (auch: Bitstrom ohne NG), 2 Aufruf, 3 Taktwaechter (STAT_LCLK_HZ ausserhalb %u +- %u,\n"
           "      CTRL.rf_enable geloescht, TX1 auf %d dB beauftragt)\n", PL_NG_STUFEN - 1u, PL_TAU_GUT_MIN, PL_TAU_GUT_MAX,
           PL_TAU_MITTE, PL_TAU_WARN_MIN, PL_TAU_WARN_MAX, PL_PTT_LEAD, PL_PTT_TAIL,
           PL_OFFSET_GERAET, PL_OFFSET_GERAET, PL_LCLK_HZ_SOLL, PL_LCLK_HZ_TOL, PL_TXGAIN_MIN);
}

/* Stufe aus dem Aufruf: 0 ... 14, sonst -1 */
static int stufe_arg(const char *s)
{
    char *e;
    long v = strtol(s, &e, 10);
    if (!*s || *e || v < 0 || v >= (long)PL_NG_STUFEN) return -1;
    return (int)v;
}

/* Stufen 0/1 tragen keine Nachricht von MTU-Größe in 32 Fragmenten (einbau_plan.md §1.7) */
static void mtu_hinweis(const char *wer, unsigned stufe)
{
    unsigned rahmen = 32u * (pl_ng_tbs_bytes(stufe) - 5u);       /* fragNr 5 bit, Kopf + CRC 5 Byte */
    if (rahmen < MAC_MTU)
        printf("[PL] Hinweis %s-Stufe %u: größter MAC-Rahmen 32*(%u - 5) = %u Byte < MAC_MTU %u - TAP-MTU höchstens %u "
               "einstellen\n", wer, stufe, pl_ng_tbs_bytes(stufe), rahmen, (unsigned)MAC_MTU, rahmen - 14u);
}

static void radio_stats(pl_radio_worker *w)
{
    static const char *const NAME[PL_RW_KINDS] = { "rxgain", "txgain", "lo" };
    for (int k = 0; k < PL_RW_KINDS; k++) {
        pl_radio_job_stat s;
        pl_radio_worker_get(w, k, &s);
        printf("[RADIO] Funkfaden %-6s: %u Auftraege angenommen, %u ausgefuehrt, %u mit Fehler, letzte %.3f ms, "
               "groesste %.3f ms\n", NAME[k], s.req_seq, s.n, s.err, s.last_ns / 1e6, s.max_ns / 1e6);
    }
}

int main(int argc, char **argv)
{
    const char *role = NULL, *devname = NULL;
    int rxgain = -100, txgain = -100, ul_stufe = -1, dl_stufe = -1, agc = 0, lo_corr = 0, use_tap = 1;
    long long dl_lo = 439700000LL, ul_lo = 434900000LL;     /* DEFAULT_LO_FREQ_DL/UL */
    pl_cfg cfg;
    pl_cfg_default(&cfg);
    int c;
    while ((c = getopt_long(argc, argv, "r:d:g:t:u:m:l:h", OPTS, NULL)) != -1) {
        switch (c) {
        case 'r': role = optarg; break;
        case 'd': devname = optarg; break;
        case 'g': rxgain = atoi(optarg); break;
        case 't': txgain = atoi(optarg); break;
        case 'u':
        case 'm': {
            int v = stufe_arg(optarg);
            if (v < 0) {
                fprintf(stderr, "-%c %s: Stufe 0 ... %u erwartet\n", c, optarg, PL_NG_STUFEN - 1u);
                return 2;
            }
            if (c == 'u') ul_stufe = v; else dl_stufe = v;
            break;
        }
        case 'l': global_log_level = atoi(optarg); break;
        case 1: cfg.sched_sym = (unsigned)atoi(optarg); break;
        case 2: cfg.latch_lead = (unsigned)atoi(optarg); break;
        case 3: cfg.rx_offset_smp = atoi(optarg); break;
        case 4: cfg.ul_offset_smp = atoi(optarg); break;
        case 5: agc = 1; break;
        case 6: lo_corr = 1; break;
        case 7: dl_lo = atoll(optarg); break;
        case 8: ul_lo = atoll(optarg); break;
        case 9: cfg.set_rf_enable = 0; break;
        case 10: use_tap = 0; break;
        case 11:
            cfg.ng_muster = stufe_arg(optarg);
            if (cfg.ng_muster < 0) {
                fprintf(stderr, "--ng-muster %s: Stufe 0 ... %u erwartet\n", optarg, PL_NG_STUFEN - 1u);
                return 2;
            }
            break;
        case 12: cfg.ta_korr = atoi(optarg); break;              /* AP-60 */
        default: usage(); return c == 'h' ? 0 : 2;
        }
    }
    if (!role || (strcmp(role, "bs") && strcmp(role, "ue"))) { usage(); return 2; }
    int is_bs = !strcmp(role, "bs");
    if (!is_bs && cfg.ng_muster >= 0) { fprintf(stderr, "--ng-muster gibt es nur für -r bs\n"); return 2; }
    if (is_bs && (ul_stufe >= 0 || dl_stufe >= 0))                  /* wie bisher: an der BS ohne Wirkung */
        printf("[PL] -u/-m wirken nur am UE (es fordert die Stufe bei der BS an) - hier ohne Wirkung\n");
    if (cfg.ng_muster >= 0) use_tap = 0;                            /* kein MAC-Verkehr im Prüfmuster */
    printf("[PL] HNAP-NG Stufe A: Index-Tafel 0->%u 1->%u 2->%u n->n, NG_CFG 0x%03x%s\n", pl_ng_stufe(0), pl_ng_stufe(1),
           pl_ng_stufe(2), (unsigned)cfg.ng_cfg, cfg.ng_muster >= 0 ? ", Prüfmuster in allen DL-Schlitzen" : "");
    if (cfg.ng_muster >= 0)
        printf("[PL] Prüfmuster: Stufe %d, %u Byte je Schlitz inkl. CRC16\n", cfg.ng_muster,
               pl_ng_tbs_bytes((unsigned)cfg.ng_muster));
    printf("[PL] PTT 0x%05x (lead %u, tail %u), RX_OFFSET_SMP %d (BS), UL_OFFSET_SMP %d (UE), ta_korr %+d\n",
           (unsigned)cfg.ptt, (unsigned)HNAP_FLD_GET(cfg.ptt, HNAP_PTT_LEAD), (unsigned)HNAP_FLD_GET(cfg.ptt, HNAP_PTT_TAIL),
           cfg.rx_offset_smp, cfg.ul_offset_smp, cfg.ta_korr);
    if (is_bs)
        printf("[PL BS] Zeitlage des UL: tau in der Zeile \"[BS] NG: ...\" (1/8 Abtastwert), gut %d ... %+d, Mitte %d; "
               "liegt das Mittel über 10 s außerhalb %d ... %+d, folgt eine Warnzeile mit dem passenden --ta-korr des UE\n",
               PL_TAU_GUT_MIN, PL_TAU_GUT_MAX, PL_TAU_MITTE, PL_TAU_WARN_MIN, PL_TAU_WARN_MAX);
    else
        printf("[PL UE] --ta-korr %+d (Ausgangswert 0; die Zeitlage zeigt die BS als tau in ihrer Zeile \"[BS] NG: ...\", "
               "gut %d ... %+d Achtel, +1 hier = -8 dort; bei Abweichung nennt die BS den passenden Wert)\n", cfg.ta_korr,
               PL_TAU_GUT_MIN, PL_TAU_GUT_MAX);

    pl_dev *dev = pl_open(devname);
    if (!dev) { fprintf(stderr, "PL-Geraet %s nicht zu oeffnen: %s\n", devname ? devname : "(uio hnap)", strerror(errno)); return 1; }
    signal(SIGINT, on_sig);
    signal(SIGTERM, on_sig);

    pl_radio radio;
    int have_radio = (pl_radio_open(&radio, NULL) == 0);
    if (have_radio) pl_radio_set_manual(&radio);                  /* gain_control_mode einmal (docs/11 R5) */
    if (have_radio && rxgain != -100) pl_radio_set_rxgain(&radio, rxgain);
    if (have_radio && txgain != -100) pl_radio_set_txgain(&radio, txgain);

    pthread_t tap_th;
    pl_bs *bs = NULL;
    pl_ue *ue = NULL;
    MacUE ue_mac = NULL;                           /* AP-60: fuer die wiederholte MCS-Anfrage */
    if (is_bs) {
        cfg.rxgain = (int8_t)rxgain;
        cfg.txgain = (int8_t)txgain;
        MacBS mac = mac_bs_init();
        bs = pl_bs_create(dev, mac, &cfg);
        mac_bs_set_phy_interface(mac, pl_bs_phy(bs));
        if (pl_bs_start(bs) < 0) return 1;
        if (use_tap) pthread_create(&tap_th, NULL, mac_bs_tap_rx_th, mac);
    } else {
        MacUE mac = mac_ue_init();
        ue = pl_ue_create(dev, mac, &cfg);
        ue_mac = mac;
        mac_ue_set_phy_interface(mac, pl_ue_phy(ue));
        /* wie client.c thread_mac_ue_scheduler; die MAC erhält den Index, Stufe 2 (Index 0) ist Vorgabe */
        if (ul_stufe >= 0) {
            mtu_hinweis("UL", (unsigned)ul_stufe);
            if (pl_ng_index((unsigned)ul_stufe) != 0) mac_ue_req_mcs_change(mac, pl_ng_index((unsigned)ul_stufe), 1);
        }
        if (dl_stufe >= 0) {
            mtu_hinweis("DL", (unsigned)dl_stufe);
            if (pl_ng_index((unsigned)dl_stufe) != 0) mac_ue_req_mcs_change(mac, pl_ng_index((unsigned)dl_stufe), 0);
        }
        if (pl_ue_start(ue) < 0) return 1;
        if (use_tap) pthread_create(&tap_th, NULL, mac_ue_tap_rx_th, mac);
    }

    /* Funkfaden (SCHED_OTHER) fuer alle sysfs-Schreibvorgaenge ab hier; AGC/LO-Rechnung; Taktwaechter */
    pl_radio_worker w;
    pl_frame_ctl fc;
    pl_clk_guard cg;
    if (have_radio && pl_radio_worker_start(&w, &radio) < 0) {
        fprintf(stderr, "[RADIO] Funkfaden nicht zu starten (%s): ohne AGC, LO-Nachstimmung und TX1-Daempfung "
                        "im Waechter weiter\n", strerror(errno));
        have_radio = 0;
    }
    pl_frame_ctl_init(&fc, agc, lo_corr, rxgain, dl_lo, ul_lo);
    if (txgain > -100) { fc.tx_max = txgain; fc.tx_fest = 1; }         /* AP-60: die AGC-Regel hebt TX1 nie ueber den Wert von -t */
    pl_clk_guard_init(&cg, pl_time_us(dev));

    /* Ereignis-Thread = Hauptthread, SCHED_FIFO (ARCH §9 "Echtzeit") */
    struct sched_param sp = { .sched_priority = 50 };
    if (sched_setscheduler(0, SCHED_FIFO, &sp) < 0) perror("sched_setscheduler (ohne Echtzeit weiter)");

    int rc = 0, lo_reported = 0;
    uint64_t last_dlc = 0, t_stat = pl_time_us(dev), t_lo_req = 0, t_ng = t_stat;
    pl_ng_merk ng_merk;
    memset(&ng_merk, 0, sizeof ng_merk);
    while (!g_stop) {
        if (pl_event_loop_step(dev, bs, ue, 100) < 0) { perror("pl_wait_irq"); break; }
        if (ue && ue->st.irq_dlctrl != last_dlc) {
            last_dlc = ue->st.irq_dlctrl;
            unsigned sf = HNAP_FLD_GET(pl_rd(dev, HNAP_REG_UE_DLCTRL), HNAP_UE_DLCTRL_SF);
            if (sf == 0 && ue->synced) {
                /* AP-60, 2026-11-26: die Stufenanfrage ging am Gerät mehrfach verloren (einmal gesendet, nie
                 * wiederholt), die Strecke blieb dann auf dem Index 0. Alle 16 Rahmen erneut anfragen, bis die MAC
                 * den gewünschten Index führt (Index 0 = Vorgabe braucht keine Anfrage). */
                static unsigned mcs_frames;
                if (ue_mac && (++mcs_frames % 16u) == 0 && mac_ue_is_associated(ue_mac)) {
                    unsigned ul_idx = ul_stufe >= 0 ? pl_ng_index((unsigned)ul_stufe) : 0u;
                    unsigned dl_idx = dl_stufe >= 0 ? pl_ng_index((unsigned)dl_stufe) : 0u;
                    if (ul_idx != 0 && ue_mac->ul_mcs != (uint8_t)ul_idx) mac_ue_req_mcs_change(ue_mac, ul_idx, 1);
                    if (dl_idx != 0 && ue_mac->dl_mcs != (uint8_t)dl_idx) mac_ue_req_mcs_change(ue_mac, dl_idx, 0);
                }
                /* einmal je Frame nach dem Re-Sync: AGC (client.c:142-153) und LO-Abgleich (client.c:302-348);
                 * hier nur die Rechnung, die Schreibvorgaenge macht der Funkfaden */
                double r = pl_rssi_db(pl_rd(dev, HNAP_REG_SYNC_RSSI_E));
                double cfo = 0.0;
                if (have_radio && lo_corr)                     /* AP-60: weiter messen, auch nach dem ersten Abgleich */
                    cfo = pl_cfo_hz((int32_t)pl_rd(dev, HNAP_REG_SYNC_CFO), 256000.0);
                if (have_radio) {
                    int k = pl_radio_frame_ctl(&fc, &w, r, cfo, ue->phy.bs_txgain, ue->phy.bs_rxgain);
                    if (k & 2) {
                        t_lo_req = pl_time_us(dev);
                        lo_reported = 0;
                        printf("[CLIENT] LO-Nachstimmung Runde %d: Rest %.0f Hz, gesamt %lld Hz beauftragt, RX-Gain %d, CNT_LATE %u\n",
                               fc.lo_runden, fc.lo_rest, fc.lo_d, fc.agc.rxgain, pl_rd(dev, HNAP_REG_CNT_LATE));
                        fflush(stdout);
                    }
                }
            }
        }
        if (have_radio && fc.lo_done && !lo_reported) {
            pl_radio_job_stat js;
            pl_radio_worker_get(&w, PL_RW_LO, &js);
            if (js.done_seq != 0 && js.done_seq == js.req_seq) {      /* Messpunkt M6 (docs/11:886) */
                lo_reported = 1;
                printf("[CLIENT] LO nachgestimmt um %lld Hz nach %u ms, CNT_LATE %u\n", fc.lo_d,
                       (unsigned)((pl_time_us(dev) - t_lo_req) / 1000u), pl_rd(dev, HNAP_REG_CNT_LATE));
                fflush(stdout);
            }
        }
        /* Taktwaechter (C6): STAT_LCLK_HZ alle 100 ms, ausserhalb des Fensters Sender sperren und beenden */
        if (pl_clk_guard_due(&cg, pl_time_us(dev))) {
            uint32_t hz = pl_rd(dev, HNAP_REG_STAT_LCLK_HZ);
            if (!pl_clk_guard_ok(hz)) {
                pl_wr(dev, HNAP_REG_CTRL, pl_rd(dev, HNAP_REG_CTRL) & ~HNAP_CTRL_RF_ENABLE_MASK);
                printf("[WAECHTER] STAT_LCLK_HZ %u ausserhalb %u +- %u: rf_enable geloescht\n", hz, PL_LCLK_HZ_SOLL,
                       PL_LCLK_HZ_TOL);
                if (have_radio) pl_radio_req_txgain(&w, PL_TXGAIN_MIN);
                rc = 3;
                break;
            }
        }
        /* M2: alle 10 s eine Zeile zum NG-Empfang (Pakete 0xA6 seit der letzten Zeile) und die Zähler der PL */
        if (pl_time_us(dev) - t_ng > 10000000ull) {
            char z[768];
            t_ng = pl_time_us(dev);
            pl_stats_ng_zeile(bs ? &bs->st : &ue->st, &ng_merk, bs ? "BS" : "UE", z, sizeof z);
            /* Zähler der PL (seit dem Laden des Bitstroms): CNT_TX_SAT zählt begrenzte Sendewerte (Sendekette 256 kS/s und
             * Ratenwandler 2,048 MS/s), CNT_AFIFO_ERR Unter-/Überläufe der Async-FIFOs (auch in der Pause zwischen zwei
             * Programmläufen, solange rf_enable steht) */
            printf("%s; PL CNT_CRC_OK_DATA %u CNT_CRC_BAD_DATA %u CNT_TX_SAT %u CNT_AFIFO_ERR %u\n", z,
                   pl_rd(dev, HNAP_REG_CNT_CRC_OK_DATA), pl_rd(dev, HNAP_REG_CNT_CRC_BAD_DATA), pl_rd(dev, HNAP_REG_CNT_TX_SAT),
                   pl_rd(dev, HNAP_REG_CNT_AFIFO_ERR));
            if (bs) {
                char t[1024];
                if (pl_bs_tau_pruefen(bs, t, sizeof t)) printf("%s", t);
            }
            fflush(stdout);
        }
        if (pl_time_us(dev) - t_stat > 60000000ull) {
            t_stat = pl_time_us(dev);
            if (bs) {
                pl_stats_print(&bs->st, "BS");
                for (int u = 0; u < MAX_USER; u++)
                    if (bs->mac->UE[u]) {
                        char b[512];
                        mac_stats_print(b, sizeof b, &bs->mac->UE[u]->stats);
                        printf("User %2d stats:\n%s", u, b);
                    }
            } else {
                pl_stats_print(&ue->st, "UE");
                char b[512];
                mac_stats_print(b, sizeof b, &ue->mac->stats);
                printf("%s", b);
            }
            printf("CNT_LATE %u COMMIT_DROP %u\n", pl_rd(dev, HNAP_REG_CNT_LATE), pl_rd(dev, HNAP_REG_CNT_COMMIT_DROP));
        }
    }
    if (have_radio) {
        pl_radio_worker_stop(&w);                                  /* fuehrt offene Auftraege noch aus */
        radio_stats(&w);
    }
    /* M2: Abschlussstatistik (auch nach Strg-C), damit ein kurzer Versuch seine Zahlen zeigt */
    if (bs) pl_stats_print(&bs->st, "BS");
    if (ue) pl_stats_print(&ue->st, "UE");
    printf("CNT_CRC_OK_DATA %u CNT_CRC_BAD_DATA %u CNT_LATE %u COMMIT_DROP %u\n", pl_rd(dev, HNAP_REG_CNT_CRC_OK_DATA),
           pl_rd(dev, HNAP_REG_CNT_CRC_BAD_DATA), pl_rd(dev, HNAP_REG_CNT_LATE), pl_rd(dev, HNAP_REG_CNT_COMMIT_DROP));
    pl_wr(dev, HNAP_REG_CTRL, pl_rd(dev, HNAP_REG_CTRL) & HNAP_CTRL_RF_ENABLE_MASK);   /* Sender aus */
    pl_close(dev);
    return rc;
}
