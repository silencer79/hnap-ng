/* ngm_phy.h - schmale Schnittstelle zwischen der neuen MAC (ng/mac/src) und der PHY, Meilensteine C1, C2 und C3
 *
 * Dieselben MAC-Quellen laufen im Gerät (Andockschicht fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c) und im Software-Prüfstand
 * ng/tb/mac_sim (phy_ersatz.c). Wer was wann ruft (Plan ng/fpga/einbau_plan_c.md §1.3, §3, §4):
 *
 * BS
 *   ngm_bs_neu(cfg)                    einmal beim Start (calloc, rund 4 MB); danach kein dynamischer Speicher mehr.
 *                                      cfg aus ngm_bs_cfg_vorgabe: Anlaufsperre NGM_BS_ANLAUF_SF Unterrahmen ohne
 *                                      Anmeldung, damit Endgeräte einer vorigen Instanz ihre EK erst verlieren
 *   ngm_bs_paket(bs, p)                je UL-Datenpaket 0xA7 Typ 4 aus der RXQ (auch crc_ok = 0 und len = 0/verloren)
 *   (ngm_bs_ra für den alten RA-Burst, Paket 0xA5 Typ 6, ist mit C3.20 entfallen; Anmeldung über ngm_bs_anfrage)
 *   ngm_bs_tick(bs, K, plan)           je SF_TICK (Symbol 50, Plan §1.3 Nr. 6), nachdem die RXQ geleert ist: Plan für den
 *                                      Ziel-Unterrahmen K = Schnappschuss + 1. Die Andockschicht schreibt danach mit dem
 *                                      Zeitschutz von heute (fpga_ng/sw/phy_pl_bs.c:170-181), Folge nach c1_naht.md §8:
 *                                        je plan.sw[k] mit gueltig: pl_write_ring(dev, par, k, plan.sw[k].ring) (16 Byte
 *                                        ab ngm_sw_ring_adresse(par, k)); SW_TAB<par> = pl_sw_tab_wert(72, kand[]) mit
 *                                        kand[k] = plan.sw[k].kand bzw. −1 (= ngm_sw_tab_wort(plan));
 *                                        RX_DESC<par>: immer alle vier, d[s] = ngm_rx_desc_eintrag(&plan.ul[s])
 *                                        (= pl_rx_desc_wert(stufe, rv, neu, platz, nutzer), 0xF000 ohne Empfang);
 *                                        je plan.dl[k] mit gueltig: daten[0 … len−1] ins TXMEM (Parität, Schlitz k),
 *                                        TX_DESC-Byte k = {valid, stufe, rv} (pl_ng_desc_byte); dann COMMIT[par].
 *   ngm_bs_plan_verworfen(bs, K)       wenn der Plan K nicht mehr rechtzeitig geschrieben wurde (kein COMMIT)
 *   ngm_bs_tap_ein(bs, d, n, tag)      TAP-Lesefaden (ngm_tap.c): ein Ethernet-Rahmen vom Netz
 *   Rückruf cfg.tap_aus                jeder vollständig empfangene UL-Rahmen (an den TAP)
 *
 * UE
 *   ngm_ue_neu(cfg)                    einmal beim Start
 *   ngm_ue_steuer(ue, sp, aus)         je Unterrahmen beim Interrupt "Steuerbereich ausgewertet" (IRQ_STATUS[2]) mit dem
 *                                      Paket 0xA7 Typ 10 dieses Unterrahmens (auch ohne Treffer, n = 0; Treffer aus
 *                                      pl_pkt_sw, c1_naht.md §7.6, §8; Messwerte W2–W4 der SREF). Die MAC füllt
 *                                      aus: je aus.ul[k] mit gueltig Daten ins TXMEM (Parität K mod 2, Schlitz k), TX_DESC,
 *                                      COMMIT wie heute (phy_pl_ue.c:269-277); aus.ra_senden: C3.20 nur noch mit
 *                                      ra_neu (Ring der Anfrage, unten); ra_kennung/ra_versuch sind entfallen.
 *                                      Danach ngm_ue_register → NG_UE_ID, TIMING_ADVANCE.
 *   ngm_ue_paket(ue, p)                je DL-Datenpaket 0xA7 Typ 0/1 (Kennung aus W5); danach ngm_ue_register
 *   ngm_ue_tap_ein(ue, d, n, tag)      TAP-Lesefaden
 *   Rückruf cfg.tap_aus                jeder vollständig empfangene DL-Rahmen (Unicast und Rundsendung)
 * Die DL-Schlitze wählt das PL am UE selbst aus den Steuerworten (Schlitzsätze, Plan §2.1 Nr. 8, 9); die MAC sieht nur
 * die fertigen Pakete.
 *
 * Abgestimmt mit der Andockschicht (Arbeitspaket C1.15, fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c):
 *   - sfz: BS = Rahmen aus SCHED_SNAP (12 bit) bzw. W1 (auf 12 bit gekürzt), zum letzten Tick hin fortgesetzt – die
 *     Zeitbasis der BS läuft ohne Sprung. UE: die Rahmennummer des UE beginnt nach jeder Synchronisation neu; die
 *     Andockschicht führt deshalb einen eigenen Zähler (Rahmen aus W1 + Versatz), der bei einem Sprung um die
 *     verstrichene Zeit (17 ms je Unterrahmen, CLOCK_MONOTONIC) weiterläuft und immer sfz mod 8 = sf des Pakets hält.
 *     Die Fristen der MAC (verloren_sf, Zurückweichen) laufen so auch über einen Sync-Verlust in echter Zeit.
 *   - verpasstes COMMIT: BS – kein COMMIT gegeben (Zeitschutz) oder vom PL verworfen (CNT_COMMIT_DROP gestiegen, beim
 *     nächsten Tick gelesen) → ngm_bs_plan_verworfen(K). UE – kein COMMIT → ngm_ue_sendung_verworfen; ist es schon vor
 *     ngm_ue_steuer zu spät, gibt die Andockschicht die Treffer mit R = 1 gar nicht weiter (es wird kein UL-Block
 *     gebaut, also kein Rahmen verbraucht).
 *   - Treffer: die Andockschicht zerlegt das Paket Typ 10 mit pl_pkt_sw (c1_naht.md §8); dieselbe Bytelage wie
 *     ngm_treffer_aus_bytes (c1_naht.md §7.6), das nur der Gegenprobe dient.
 *   - ra_sperre im Paket Typ 10: kein RA-Burst, solange die LO-Nachstimmung nicht eingeschwungen ist oder der
 *     Empfangskontext NG_KTX nicht steht (Befund ng/funk/c0_2026-11-28: in den ersten Sekunden nach dem Hochlauf kam bei
 *     0,7 kHz Ablage der Großteil der Pakete falsch an).
 *
 * Fäden: alle Einstiege außer *_tap_ein laufen im Ereignisfaden; *_tap_ein im TAP-Faden. Beide nehmen die Sperre aus
 * cfg.sperren/cfg.freigeben (NULL = ohne Sperre, Prüfstand). Rückrufe (tap_aus, spur) kommen mit gehaltener Sperre.
 *
 * C2 (ng/fpga/c2_naht.md §9, §10; Arbeitspaket C2.7 – die Andockschicht folgt in C2.12). Alles Neue ist ERGÄNZT, kein
 * vorhandener Prototyp ist geändert; mit cfg.harq_en = cfg.ton_en = 0 (Vorgabe von ngm_bs_cfg_vorgabe/ngm_ue_cfg_vorgabe)
 * verhält sich die MAC wie im Stand C1 und liest keines der neuen Felder. Die Schalter müssen an BS und UE gleich stehen
 * und zu NG_CFG.harq_en/ton_en des PL passen:
 *   harq_en      Wiederholung: UL immer, DL nur zusammen mit ton_en (ohne Töne gibt es keine Quittung)
 *   ton_en       Töne T1/T2: Anforderung (SR) immer; Quittungstöne nur zusammen mit harq_en – ohne harq_en bekommt
 *                jeder Nutzer die Quittungsart "aus" (Festlegung, Kopf ngm_bs.c)
 * BS, neu:
 *   ngm_bs_ton(bs, t)                  je Paket 0xA7 Typ 8 (Tonsymbol T1/T2), in der Reihenfolge der RXQ und vor
 *                                      ngm_bs_tick; t->sfz = UL-Unterrahmen des Tonsymbols (W1 frame·8 + sf, fortlaufend
 *                                      gemacht wie bei den Datenpaketen). Pakete mit verloren ≠ 0 auch übergeben.
 *   ngm_bs_paket                       ngm_rx_paket.rv/neu/sendungen/platz aus W1.rv und W5 (nur Statistik und
 *                                      Gegenprobe; die Zuordnung zum Prozess nimmt die MAC aus ihrem Plan)
 *   Plan                               ngm_dl_eintrag.rv und ngm_ul_eintrag.{rv, neu, platz} tragen jetzt Inhalt (rv = die
 *                                      RV selbst): TX_DESC-Byte mit rv, RX_DESC mit rv/neu/platz (ngm_rx_desc_eintrag).
 *                                      Der Block einer Wiederholung steht wieder ganz in ngm_dl_eintrag.daten.
 * UE, neu:
 *   ngm_ue_paket                       ngm_rx_paket.{rv, prozess, neu, sendungen, platz} aus W1.rv und W5 (Gegenprobe;
 *                                      Prozess und NDI nimmt die MAC aus den Worten des Pakets Typ 10 desselben
 *                                      Unterrahmens, H7). Das Paket Typ 10 mit W5.verloren = 5 (Klasse KTU) kommt wie
 *                                      jedes ohne Treffer als ngm_sw_paket mit n = 0.
 *   ngm_ue_steuer                      ngm_ul_block.rv = die RV selbst (TX_DESC.rv); der Block einer Wiederholung steht
 *                                      wieder ganz in ngm_ul_block.daten.
 *   ngm_ue_register → ngm_ue_regs      sr, sr_t1, quittungsart, sr_ton → UE_TON = pl_ue_ton_wert(sr, sr_t1, quittungsart,
 *                                      sr_ton), geschrieben nur, wenn sich der Wert gegenüber dem zuletzt geschriebenen
 *                                      ändert. sr ist ein PEGEL: 1, solange die Anforderung steht; die MAC nimmt ihn
 *                                      mindestens einen Unterrahmen auf 0 zurück, bevor sie neu anfordert (so entsteht je
 *                                      Anforderung genau ein Schreibzugriff mit sr = 1; das PL löscht sein Bit nach dem
 *                                      Senden selbst). harq_ruecksetzen ist ebenfalls ein Pegel: 1 von der Anmeldung bzw.
 *                                      ngm_ue_ruecksetzen über das nächste ngm_ue_steuer hinweg bis zum übernächsten –
 *                                      die Andockschicht schreibt NG_HARQ.clr bei der Flanke 0 → 1 (einmal).
 *
 * C3 (ng/fpga/c3_naht.md §12, §13; Arbeitspaket C3.11 – die Andockschicht folgt in C3.14). Alles Neue ist ERGÄNZT, kein
 * vorhandener Prototyp ist geändert. ENTSCHEIDUNG zur Polung (Abweichung von den Namen der C3-Naht §12, Grund: jedes neue
 * Feld der Konfiguration hat die Vorgabe 0 = Verhalten wie C2, damit ng/tb/c2 und hnap_ng des Stands C2 unverändert
 * weiterlaufen): statt "ra_alt" (1 = alte Anmeldung) heißt der Schalter ra_neu (1 = neue Anmeldung, 0 = alter RA-Burst
 * wie C2 = --ra-alt der Stufe 1); statt "sb_pflicht" (Vorgabe 1) heißt er ngm_ue_cfg.ohne_sb (Vorgabe 0 = Systemblock
 * Pflicht). Der Kode der Steuerworte ist ein eigener Schalter ngm_bs_cfg.kode_t3 (0 = T2 wie C2: Ring 72 bit und die
 * Schwellen T2; 1 = T3: Ring 108 bit und die Schwellen "T3 fest", ngm_dci.c) – die Stufe 1 des Abbaus ("T3") fährt
 * kode_t3 = 1 mit ra_neu = 0. ra_neu muss an BS und UE gleich stehen.
 * BS, neu (ra_neu = 1):
 *   ngm_bs_anfrage(bs, a)              je Paket 0xA7 Typ 12 (auch crc_ok = 0 und verloren ≠ 0), in der Reihenfolge der
 *                                      RXQ und vor ngm_bs_tick. a->sfz = Rahmen des RA-Fensters · 8 (W1: sf = 0),
 *                                      fortlaufend gemacht wie bei den Datenpaketen; block aus pl_pkt_ra (34 bit),
 *                                      rach_timing = (int16_t)(W5 >> 16), tau8 aus W3, snr_db aus W4, cfo_hz aus W2.
 *   Plan                               ngm_plan.sb: bei k_sf == 0 und sb.gueltig pl_write_sb_ring(dev, plan.sb.ring) und
 *                                      SW_TAB mit sb_valid/sb_l = 192; ngm_plan.ring_l = Ringlänge der Worte dieses
 *                                      Plans (72 oder 108) für SW_TAB.ring_l (= ngm_sw_tab_wort(plan)).
 *   ngm_bs_ra                          entfällt mit C3.20 (alter RA-Burst); ngm_bs_stat.ra_fremd zählt nur noch Pakete
 *                                      Typ 12 bei ra_neu = 0.
 * UE, neu (ra_neu = 1):
 *   ngm_ue_systemblock(ue, s)          je Paket 0xA7 Typ 11 (auch crc_ok = 0 und verloren ≠ 0), VOR ngm_ue_steuer
 *                                      desselben Laufs. s->sfz = Unterrahmen des Systemblocks (Rahmen · 8, sf = 0) auf
 *                                      demselben Zähler wie ngm_sw_paket.sfz; block = die 8 Nutzbytes, Byte b =
 *                                      block[8b + 7 : 8b] (pl_pkt_sb).
 *   ngm_ue_steuer                      aus.ra_senden mit aus.ra_ring (16 Byte, Ring der Anfrage mit 102 bit): erst
 *                                      pl_write_ring(dev, 0, 0, aus.ra_ring), dann pl_write_ue_ra(dev, 102, 1).
 *                                      (aus.ra_kennung/ra_versuch des alten Bursts sind mit C3.20 entfallen.)
 *   ngm_ue_register → ngm_ue_regs      sb_lesen → NG_UE_ID[18] (1 mit ra_neu, sonst 0); ta = 0, solange das UE nicht
 *                                      angemeldet ist (N5: der RA-Burst geht mit TIMING_ADVANCE = 0).
 *   ngm_sw_paket.ra_sperre             unverändert Sache der Andockschicht (N3 a); ob ein gültiger Systemblock mit
 *                                      ra_offen = 1 vorliegt (N3 b), prüft die MAC.
 * Weitere Schalter aus der Luftprobe 3 (ng/funk/c2_2026-11-29/ergebnis.txt; alle Vorgabe 0 = wie C2, Regeln im Kopf von
 * ngm_plan.c und ngm_bs.c): ngm_bs_cfg.wdh_gemischt (Befund 3), abfrage_frei (Befund 4), ul_leer_max (Befund 6).
 * Für Befund 6 braucht die MAC KEIN neues Feld im Paket: "ohne Signal" erkennt sie selbst aus ngm_rx_paket.snr_db
 * (W4 über pl_ng_snr_db; unter −6 dB bei falscher Prüfsumme) – genau der Zähler ngm_bs_stat.ul_ohne_signal, den die
 * Andockschicht als "(ohne Signal +n)" ausgibt (fpga_ng/sw/phy_ng_bs.c:1160).
 *
 * C3-Nachtrag (C3.14n, 2026-11-29; C3-Naht "Entschieden am 2026-11-29 08:20", A2/W2): ngm_bs_cfg.tontafel am Ende (Vorgabe
 * 0 = Tafel 3 wie bisher, Zeile für Zeile; 4 = Tafel 4 für symtab_ng4/schlitz_ton4.hex ab Stufe 2) – nach ihr vergibt die BS
 * die SR-Töne (ngm_tafeln.h ngm_tafel_sr_folge). ENTSCHEIDUNG: ngm_ue_cfg bekommt das Feld NICHT – die UE-MAC kennt nur
 * Tonnummern (SR-Ton aus der Anmeldeantwort nach UE_TON, Quittungstöne 0 … 7); die Trägerlage setzt das PL (TON_FILE).
 * Die Pegelprobe H17 (ngm_bs.c ton_q) liest das Pegelbyte je Tonnummer und rechnet mit 44 Tönen – in beiden Tafeln gleich.
 *
 * C4b, Sondierung und Gruppenbefehl (C4-Naht §2.2 – §2.4, §9, §10 RS, RG; Schalter ngm_bs_cfg.sond_periode/gruppen, Vorgabe 0
 * = Verhalten wie vorher; das UE folgt allein dem Konfigurations-Element). Alle neuen Felder am Ende ihrer Strukturen.
 * BS: ngm_bs_sondierung(bs, s)       je Paket Typ 9 vor ngm_bs_tick (nutzer aus W5, snr_db aus W4, tau8 aus W3).
 *     Plan: sond_gueltig/sond_nutzer → RX_SOND<K mod 2> = {valid, nutzer} vor COMMIT (pl_write_rx_sond); ein Wort Format G
 *     steht als gewöhnliches ngm_sw_eintrag mit kennung 0xFFF0 + g im Plan (Ring wie jedes Wort).
 * UE: ngm_ue_register → sond (UE_TON.sond, einmal je sond_sfz), g_gilt/gruppe (NG_UE_ID[24], [23:20]); Treffer mit
 *     Kennungsart 3 gibt die Andockschicht unverändert in ngm_sw_paket.t weiter.
 */
#ifndef NGM_PHY_H
#define NGM_PHY_H

#include "ngm_typen.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct ngm_bs_s ngm_bs;
typedef struct ngm_ue_s ngm_ue;

/* empfangenes Datenpaket (0xA7 Typ 0, 1, 4; Plan §3) */
typedef struct {
    uint32_t       sfz;        /* Unterrahmen des Schlitzes (W1 frame·8 + sf, fortlaufend gemacht) */
    uint8_t        typ;        /* 0 DL-Unicast, 1 DL-Rundsendung oder Anmeldeantwort, 4 UL-Daten */
    uint8_t        schlitz;    /* W1.slot */
    uint8_t        stufe;      /* W0.stufe */
    uint8_t        crc_ok;     /* W1.crc_ok */
    uint8_t        verloren;   /* W5.verloren: 0 gültig, 1 Fenster, 2 Rückstau, 3 Auftrag verfallen, 4 Dekoder */
    uint16_t       kennung;    /* W5.kennung: UE getroffene Kennung, BS Nutzerindex */
    uint16_t       len;        /* W0.len (0 bei verloren) */
    const uint8_t *daten;      /* len Byte samt CRC16 */
    double         snr_db;     /* aus W4 (pl_ng_snr_db), NAN ohne Wert */
    int            tau8;       /* W3: Zeitlage in 1/8 Abtastwert, > 0 = zu spät */
    double         cfo_hz;     /* W2 */
    /* ab C2 (C2-Naht §7.5; mit harq_en = 0 nicht gelesen): */
    uint8_t        rv;         /* W1.rv: RV des Dekodierauftrags */
    uint8_t        prozess;    /* W5.prozess (UE: DL-Prozess; BS: 0) */
    uint8_t        neu;        /* W5.neu: job_neu des Dekoders */
    uint8_t        sendungen;  /* W5.sendungen: vorher auf dem Platz kombinierte Sendungen, 0 … 3 */
    uint8_t        platz;      /* W5.platz */
} ngm_rx_paket;

/* Paket 0xA7 Typ 8 "Ton" an der BS, je Tonsymbol T1/T2 eines (C2-Naht §7.7) */
typedef struct {
    uint32_t sfz;                  /* UL-Unterrahmen des Tonsymbols */
    uint8_t  symbol;               /* 0 = T1, 1 = T2 */
    uint8_t  verloren;             /* W5.verloren */
    uint64_t maske;                /* Bit t = Ton t erkannt */
    uint8_t  pegel[NGM_TON_ZAHL];  /* 0,5 dB über dem Rauschen je Platz */
    uint16_t rausch;               /* Rauschbezug RB, 0 = keiner */
} ngm_ton_paket;

/* C3: Paket 0xA7 Typ 11 "Systemblock" am UE, je Rahmen eines (C3-Naht §10 Nr. 2) */
typedef struct {
    uint32_t sfz;                  /* Unterrahmen des Systemblocks (Rahmen · 8, sf = 0) */
    uint8_t  crc_ok, verloren;     /* W1.crc_ok (0 auch beim Block aus lauter Nullen); W5.verloren (5 = nicht hörbar) */
    uint64_t block;                /* 64 bit: 48 Nutzbit in [63:16], CRC16 in [15:0] */
    double   snr_db;               /* Messwerte der Referenz DL-SF0/49 (W4, W3, W2) */
    int      tau8;
    double   cfo_hz;
} ngm_sb_paket;

/* C3: Paket 0xA7 Typ 12 "Anfrage" an der BS, je RA-Akquisition im zulässigen Bereich eines (C3-Naht §10 Nr. 3) */
typedef struct {
    uint32_t sfz;                  /* Rahmen des RA-Fensters · 8 (sf = 0) */
    uint8_t  crc_ok, verloren;
    uint64_t block;                /* 34 bit: 26 Nutzbit in [33:8], CRC8 in [7:0] */
    int      rach_timing, tau8;    /* W5[31:16] (s16, ganze Abtastwerte); W3: Zeitlage der Referenz in 1/8 */
    double   snr_db, cfo_hz;
} ngm_ra_paket;

/* Paket Typ 10 am UE: Treffer und Messwerte der SREF (W2–W4) */
typedef struct {
    uint32_t    sfz;           /* Unterrahmen K des Steuerbereichs */
    unsigned    n;             /* Zahl der Treffer 0 … NGM_TREFFER_MAX */
    ngm_treffer t[NGM_TREFFER_MAX];
    double      snr_db;        /* SNR je Datenzelle der SREF, NAN ohne Wert */
    int         tau8;
    double      cfo_hz;
    uint8_t     ra_sperre;     /* 1 = in diesem Unterrahmen keinen RA-Burst auslösen (Andockschicht: LO nicht eingeschwungen
                                * oder Empfangskontext steht nicht, Kopf); 0 im Prüfstand mac_sim (memset) */
    /* ab C4 (Naht §9; 0 = die MAC rechnet K_BS selbst aus dem Rahmenversatz des letzten Systemblocks, ngm_ue.c): */
    uint8_t     sfz_gilt;      /* 1 = k_bs gilt */
    uint32_t    k_bs;          /* K_BS dieses Unterrahmens, (8·rahmen_BS + sf) mod 2048 (Naht §2.4) */
    /* ab C4f (Kopf ngm_ue.c "ta_dl", Absatz "Raster aus dem PL"; 0 = keine Angabe, die MAC erkennt Rastersprünge selbst): */
    uint8_t     raster_gilt;   /* 1 = raster_dt gilt */
    int8_t      raster_dt;     /* um so viele Abtastwerte hat die Synchronisation das Raster des UE seit dem vorigen Paket
                                * verschoben (Summe von SYNC_ST.dt der angenommenen Akquisitionen; < 0 = früher) */
} ngm_sw_paket;

/* ab C4: Paket 0xA7 Typ 9 "Sondierung" an der BS (Naht §7 Nr. 1), je gültigem RX_SOND-Eintrag eines */
typedef struct {
    uint32_t sfz;              /* UL-Unterrahmen der Sondierung (W1 frame·8 + sf, fortlaufend gemacht) */
    uint8_t  nutzer, verloren; /* W5.nutzer (= RX_SOND.nutzer der Parität), W5.verloren */
    double   snr_db;           /* W4 (pl_ng_snr_db), NAN ohne Wert */
    int      tau8;             /* W3 */
    double   cfo_hz;           /* W2 (Hälftenschätzung; geht nicht in RF1, RS4) */
} ngm_sond_paket;

/* UL-Block am UE für einen Schlitz */
typedef struct {
    uint8_t  gueltig, stufe, rv;
    uint16_t len;              /* TBS-Bytes samt CRC16 */
    uint32_t blk_id;
    uint8_t  daten[NGM_BLOCK_MAX];
} ngm_ul_block;

typedef struct {
    uint32_t     sfz;          /* UL-Unterrahmen K (U0 beginnt bei DL K/34) */
    ngm_ul_block ul[NGM_SCHLITZE];
    uint8_t      ra_senden;    /* RA-Burst im UL-Unterrahmen 0 dieses Rahmens (ausgelöst bei sf = 1) */
    /* C3.20: ra_kennung, ra_versuch (UE_RACH des alten Bursts) entfallen */
    /* ab C3 (cfg.ra_neu; gilt mit ra_senden): Ring der Anfrage, 102 bit in 13 Byte, Bytes 13 … 15 = 0 (C3-Naht §2.3) */
    uint8_t      ra_ring[NGM_RING_BYTES];
} ngm_ue_sendung;

typedef struct {
    uint16_t ek;               /* NG_UE_ID.ek */
    uint8_t  angemeldet;       /* NG_UE_ID.associated */
    uint8_t  rund_lesen;       /* NG_UE_ID[17]: Rundsendung 0xFFFF lesen */
    int      ta;               /* TIMING_ADVANCE in Abtastwerten (C1: ganze Abtastwerte) */
    /* ab C2 (C2-Naht §9; Pegel, Kopf; alle 0 ohne ton_en bzw. harq_en): */
    uint8_t  sr;               /* UE_TON.sr: Anforderung steht */
    uint8_t  sr_t1;            /* UE_TON.sr_t1: SR in T1 erlaubt (die MAC setzt es immer, sobald sie einen SR-Ton hat) */
    uint8_t  quittungsart;     /* UE_TON.qart: NGM_QART_E/B/F/AUS; nicht angemeldet: AUS */
    uint8_t  sr_ton;           /* UE_TON.srton: 8 … 43, 0 = keiner */
    uint8_t  harq_ruecksetzen; /* NG_HARQ.clr bei der Flanke 0 → 1 schreiben */
    /* ab C3: */
    uint8_t  sb_lesen;         /* NG_UE_ID[18]: Systemblock lesen (1 mit cfg.ra_neu, sonst 0) */
    /* ab C4 (C4-Naht §2.5, §2.6, §9, §10 RZ4, RP4, RF3, RM1; ohne ngm_ue_cfg.fein alle 0): */
    uint16_t ta8;              /* NG_TA: Zeitvorhalt in 1/8 Abtastwert, 0 … 8·NGM_TA_MAX (Absolutwert) */
    uint8_t  pegel;            /* NG_PEGEL: Dämpfung in 0,25 dB, 0 … NGM_PEGEL_MAX (Absolutwert) */
    uint8_t  stell;            /* 1 = in diesem Lauf NG_TA, NG_PEGEL, dann NG_STELL_AB für UL stell_sfz schreiben */
    uint32_t stell_sfz;        /* UL-Unterrahmen, ab dem ta8 und pegel gelten (Zählung wie ngm_sw_paket.sfz) */
    uint8_t  mitteln;          /* NG_KTX_CFG[0] (RM1; nur bei Änderung schreiben) */
    uint8_t  hg_neu;           /* einmal NG_KTX_ST.hg_neu (die MAC setzt es nicht; AGC-Schritte meldet die Andockschicht
                                * selbst, Naht §9 "UE je Lauf") */
    int16_t  lo_schritt_hz;    /* einmaliger Schritt der UL-LO-Nachstimmung in Hz (RF3), positiv = Sendefrequenz höher */
    /* ab C4, Sondierung und Gruppe (Naht §9, RS2, RG4; 0 ohne Konfigurations-Element mit Plan bzw. Gruppe): */
    uint8_t  sond;             /* UE_TON.sond in diesem Lauf setzen (Sondierung in UL sond_sfz) */
    uint32_t sond_sfz;         /* UL-Unterrahmen der Sondierung (Zählung wie ngm_sw_paket.sfz): so schreibt die Andockschicht
                                * je Sondierung genau einmal (ngm_ue_register kommt je Lauf mehrmals) */
    uint8_t  g_gilt, gruppe;   /* NG_UE_ID[24], [23:20] */
} ngm_ue_regs;

typedef void (*ngm_tap_fn)(void *arg, const uint8_t *d, unsigned n);
typedef void (*ngm_sperre_fn)(void *arg);

typedef struct {
    ngm_tap_fn    tap_aus;     void *tap_arg;
    ngm_sperre_fn sperren;     ngm_sperre_fn freigeben;  void *sperre_arg;
    ngm_spur_fn   spur;        void *spur_arg;            /* NULL im Gerät */
    uint32_t      anlauf_sf;   /* Anlaufsperre: so viele Unterrahmen nach dem ersten Tick keine Anmeldung annehmen;
                                * Vorgabe NGM_BS_ANLAUF_SF (ngm_bs_cfg_vorgabe), 0 = keine (Kopf ngm_bs.c) */
    uint8_t       stufe_fest;  /* 0 = der Planer wählt die Stufe; s + 1 = jede Nutzer-Zuteilung in Stufe s
                                * (Messbetrieb wie Plan §5 C2 "erzwungene Stufe"; Prüfstand: Durchsatz je Stufe) */
    uint8_t       stufe_fest_dl, stufe_fest_ul;   /* je Richtung, gehen stufe_fest vor: 0 = wie stufe_fest, s + 1 = Stufe s
                                * (C1.15: hnap_ng --stufe-dl/--stufe-ul/--wechsel; zur Laufzeit ngm_bs_stufe_fest) */
    uint32_t      inaktiv_sf;  /* 0 = NGM_INAKTIV_SF; sonst entfernt die BS einen Nutzer schon nach so vielen Unterrahmen
                                * ohne UL-Paket (nur kürzer wirksam; Prüfstand ng/tb/c1, Lauf neustart) */
    uint8_t       rand_dl_zehntel;   /* zusätzlicher Abstand der DL-Stufenwahl in 0,1 dB (0 = wie bisher, nur der feste
                                * Abstand im Planer). Luftprobe 2 (ng/funk/c1_2026-11-28, Befund 3): ohne Quittung kennt
                                * die BS die DL-Fehlerrate nicht, und an der Strecke liegen die 1-%-Punkte rund 2,5 dB
                                * über dem Modell; hnap_ng --rand-dl, Vorgabe am Gerät 3,0 dB. Entfällt mit der
                                * äußeren Schleife in C2: wirkt nur noch für Nutzer ohne Quittung (harq_en oder ton_en
                                * aus, Quittungsart "aus"). */
    uint8_t       kg_glatt;    /* Glättung der gemeldeten DL-Kanalgüte an der BS: 0 = aus (jede Meldung gilt sofort, wie
                                * bisher); N = 1 … 5: snr_dl += (Meldung − snr_dl) / 2^N je Meldung. Luftprobe 3
                                * (ng/funk/c2_2026-11-29, Befund 3): das UE meldet ein kurzes Mittel (4 Unterrahmen), die
                                * Strecke schwankt schneller, als die Meldung ankommt – die DL-Stufe sprang über acht
                                * Stufen, eine feste Stufe zwei über der häufigsten brachte 25 % mehr Durchsatz.
                                * hnap_ng --kg-glatt N (Versuch; Vorgabe 0). */
    uint8_t       schleife_teiler;   /* äußere Schleife DL und UL (H14): Schritte durch 2^N (N = 0 … 6; 0 = wie bisher
                                * +NGM_DELTA_OK_DB / −NGM_DELTA_FALSCH_DB). Luftprobe 3, Befund 3: mit −0,9 dB je falschem
                                * Block wirft ein Schwundtal die Stufe um drei Stufen zurück. hnap_ng --schleife N. */
    uint8_t       erstfehler_ziel;   /* Ziel der äußeren Schleife in Prozent Erstfehler (5 … 40; 0 = 10 % wie bisher):
                                * Schritt richtig = S · Ziel, falsch = S · (1 − Ziel), S = 1 dB / 2^schleife_teiler.
                                * hnap_ng --erstfehler P. */
    /* ab C2 (Kopf; Vorgabe 0 = Verhalten wie C1): */
    uint8_t       harq_en;     /* 1 = Wiederholung (NG_CFG.harq_en): UL-Prozesse, Pufferplätze, RV, Umordnung; DL mit ton_en */
    uint8_t       ton_en;      /* 1 = Töne (NG_CFG.ton_en, symtab_ng3): SR-Töne, Quittungsarten, Klasse KT */
    uint8_t       quittungsart_fest;   /* 0 = Regel (h) der C2-Naht wählt E/B/F; q + 1 = jeder Nutzer fest Art q
                                * (NGM_QART_E … NGM_QART_AUS; Messbetrieb und Prüfstand) */
    uint8_t       sr_aus;      /* 1 = keine SR-Töne vergeben (jeder Nutzer wird nur abgefragt; Prüfstand) */
    /* ab C3 (Kopf; Vorgabe 0 = Verhalten wie C2 – ngm_bs_cfg_vorgabe setzt dazu nur zelle = 1): */
    uint8_t       ra_neu;      /* 1 = neue Anmeldung (C3-Naht §13 N1 – N10): Systemblock in jedem Plan mit K mod 8 = 0,
                                * Anfragen über ngm_bs_anfrage, Zeitvorhalt in Achteln, wiederholte Kennung (N9), Frist
                                * NGM_ANMELD_FRIST_SF (N10). 0 = alter RA-Burst über ngm_bs_ra wie C2 (in der Naht
                                * "ra_alt = 1"; hnap_ng --ra-alt der Stufe 1). */
    uint8_t       kode_t3;     /* 1 = Steuerworte mit Kode T3: Ring 108 bit (ngm_dci_ring_t3), Bündelung nach den
                                * Schwellen "T3 fest" (N14, Tafel AL_SCHWELLE_T3 in ngm_dci.c). 0 = T2 wie C2. Muss zum
                                * Bitstrom passen (ng_tbv ab Stufe 1) und zu SW_TAB.ring_l (ngm_plan.ring_l). */
    uint8_t       zelle;       /* Zellkennung 1 … 255 im Systemblock (Vorgabe 1). Mit ra_neu = 1 und zelle = 0 liefert
                                * ngm_bs_neu NULL (C3-Naht §0 Nr. 20: der Block aus lauter Nullen ist ungültig). */
    uint8_t       bs_tx;       /* Systemblock: TX1-Dämpfung der BS in dB, 0 … 63 (Geräteeinstellung, C3-Naht §2.2) */
    uint8_t       ra_ziel;     /* Systemblock: RX-Gain der BS in dB, 0 … 63 */
    uint8_t       b_kode;      /* Systemblock: Rückzugsfaktor B = 2^b_kode, 0 … 3 (N7; 0 = B 1, 1 = B 2 wie bisher fest) */
    uint8_t       wdh_gemischt;   /* Luftprobe 3, Befund 3: 0 = wie C2 (Wiederholung im gemischten Wort nur bis Stufe
                                * NGM_GEMISCHT_MAX_STUFE); s + 1 (1 … 15) = auch darüber bis Stufe s, dort aber nur die
                                * erste Wiederholung eines Blocks (rv 0, 0, dann eigene Worte mit rv 2, 3 – die in C2.1
                                * gemessene Folge "gemischt, dann eigene Worte"). Regel im Kopf von ngm_plan.c. */
    uint8_t       abfrage_frei;   /* Luftprobe 3, Befund 4: 0 = wie C2; N = solange höchstens N Nutzer angemeldet sind,
                                * geht je Unterrahmen eine "freie Abfrage" reihum an einen Nutzer ohne Zuteilung in
                                * diesem Unterrahmen (ein Schlitz U0 oder U1, nur wenn Wort und Schlitz sonst frei
                                * blieben). Empfehlung 2. Regel im Kopf von ngm_plan.c. */
    uint8_t       ul_leer_max; /* Luftprobe 3, Befund 6: 0 = wie C2; N = eine UL-Sendung ohne Signal zählt nicht mehr
                                * auf die Frist H5 (sie verlängert sie um die verlorene Zeit); abgebrochen wird ein Block
                                * deswegen erst nach N solchen Sendungen. Empfehlung 16. Regel im Kopf von ngm_bs.c. */
    /* ab C3-Nachtrag (C3.14n; Vorgabe 0 = Verhalten wie bisher): */
    uint8_t       tontafel;    /* Tontafel des PL (ngm_tafeln.h): 0 = NGM_TONTAFEL_3 (symtab_ng3, schlitz_ton.hex – Stand
                                * C2 und Stufe 1; SR-Töne NGM_SR_FREI, 18 Töne, Ton t auf Träger (13·t) mod 44), 4 =
                                * NGM_TONTAFEL_4 (symtab_ng4, schlitz_ton4.hex – ab Stufe 2; SR-Töne NGM_SR_FREI_K4, 22
                                * Töne, Träger NGM_TON_TRAEGER_K4); jeder andere Wert gilt wie 0. Nach dieser Tafel vergibt
                                * die BS die SR-Töne. hnap_ng setzt 4 ohne --ra-alt, sonst 0 (C3-Naht A2). */
    /* ab C4 (C4-Naht §9, §10; Vorgabe 0 = Verhalten wie C3; Sondierung und Gruppe kommen mit RS/RG): */
    uint8_t       fein;        /* 1 = Regeln RZ/RP/RF/RM: Zeitlage in 1/8, Leistung, Frequenz, Kontext */
    uint8_t       ul_snr_soll; /* Soll des UL-SNR an der BS in dB (RP1; Vorgabe am Gerät 26), 0 = keine Leistungsregelung */
    uint8_t       ktx_bs;      /* Andockschicht (RM5): NG_KTX_CFG der BS; die MAC liest es nicht */
    int8_t        mitteln_ein_db, mitteln_aus_db;   /* RM1: Mittelung ein unter ein_db, aus über aus_db; nur wirksam mit
                                * aus_db > ein_db (Vorgabe 0/0 = nie ein; Naht: +8/+10) */
    uint8_t       delta_max;   /* RD1: obere Grenze der äußeren Schleife in dB, 0 = 3 dB wie bisher */
    /* ab C4, Sondierung und Gruppe (Naht §9, §10 RS, RG; Vorgabe 0 = aus; Regeln im Kopf von ngm_bs.c): */
    uint8_t       sond_periode;/* Sondierperiode P in Unterrahmen (1, 2, 4, … 64; jeder andere Wert = aus) */
    uint8_t       gruppen;     /* 1 = Format G benutzen (wirkt nur mit fein) */
} ngm_bs_cfg;

typedef struct {
    ngm_tap_fn    tap_aus;     void *tap_arg;
    ngm_sperre_fn sperren;     ngm_sperre_fn freigeben;  void *sperre_arg;
    ngm_spur_fn   spur;        void *spur_arg;
    uint32_t      zufall;      /* Startwert des Zufallsgenerators (≠ 0), Gerät z. B. aus der Uhrzeit */
    uint32_t      verloren_sf; /* 0 = NGM_UE_VERLOREN_SF; sonst Anmeldung verloren nach so vielen Unterrahmen ohne eigenes
                                * Steuerwort (Prüfstand ng/tb/c1, Lauf neustart_bs: kürzer, damit der Lauf unter 600 s bleibt) */
    /* ab C2 (Kopf; Vorgabe 0 = Verhalten wie C1; wie an der BS und im PL gesetzt): */
    uint8_t       harq_en;     /* 1 = Wiederholung: UL-Blöcke je Prozess halten (H3), DL-Doppel verwerfen (H7), Umordnung */
    uint8_t       ton_en;      /* 1 = Töne: Anforderung (SR), Quittungsart aus Anmeldeantwort und Konfiguration */
    /* ab C3 (Kopf; Vorgabe 0 = Verhalten wie C2): */
    uint8_t       ra_neu;      /* 1 = neue Anmeldung (C3-Naht §13 N2 – N7, N11): Systemblock lesen, RA-Burst mit Anfrage
                                * (24-bit-Kennung je Serie), Zurückweichen mit B aus dem Systemblock. 0 = alter RA-Burst
                                * wie C2 (in der Naht "ra_alt = 1"). Wie an der BS gesetzt. */
    uint8_t       ohne_sb;     /* nur mit ra_neu, nur Prüfstand: 1 = Anmeldung ohne gelesenen Systemblock mit B = 2
                                * (in der Naht "sb_pflicht = 0"); 0 = ein gültiger Systemblock mit ra_offen = 1 ist
                                * Pflicht (N3 b) */
    /* ab C4 (C4-Naht §9; Vorgabe 0 = Verhalten wie C3; wie an der BS gesetzt): */
    uint8_t       fein;        /* 1 = ngm_ue_regs.ta8/pegel/stell (Stellzeitpunkt, Naht §2.6), Leistung und Frequenz */
    int8_t        mitteln_ein_db, mitteln_aus_db;   /* RM1 für das UE selbst (DL-SNR); wie an der BS */
    /* ab C4c (Luftprobe 2026-11-29; Vorgabe 0 = aus, Verhalten wie C4b; wirkt nur mit fein; Kopf ngm_ue.c "ta_dl"): */
    int8_t        ta_dl;       /* s: NG_TA = ta8 − s·(DL-Zeitlage − DL-Zeitlage beim Anmeldeburst); 0 aus, +1 (Herleitung im
                                * Kopf ngm_ue.c), −1 nur Prüfschalter für das Gerät (umgekehrtes Vorzeichen) */
    /* ab C4m (Vorgabe 0 = aus, jede Anfrage mit voller Leistung wie bisher; wirkt nur mit fein und ra_neu): */
    uint8_t       ra_leise;    /* 1 = Anfragen abwechselnd NGM_RA_LEISE_DB gedämpft und voll, beginnend leise (Kopf ngm_ue.c) */
} ngm_ue_cfg;

/* Statistik (Diagnose und Prüfstand) */
typedef struct {
    uint64_t ticks, plaene_verworfen;
    uint64_t worte_al[4];                       /* Index 1 … 3 = AL1 … AL3 */
    uint64_t worte_dl, worte_ul, worte_rund, worte_anmeld, worte_ku;
    uint64_t dl_bloecke[NGM_STUFEN], ul_ok[NGM_STUFEN], ul_falsch[NGM_STUFEN];
    uint64_t ul_ohne_signal, ul_verloren, ul_unerwartet, ul_fremd;
    uint64_t abfragen, schlitze_dl, schlitze_ul;
    uint64_t ra_ein, ra_verworfen, ra_doppelt, ra_kein_platz, ra_anlauf, anmeldungen, abmeldungen, inaktiv_entfernt;
    uint64_t ta_befehle, se_fehler, zuteilung_ohne_schlitz;
    uint64_t rahmen_ul_ok, rahmen_ul_verworfen, seg_ul_verloren;
    uint64_t rahmen_dl_ein, rahmen_dl_abgewiesen, rahmen_rund_ein;
    unsigned nutzer;
    unsigned harq_plaetze, harq_plaetze_max;
    uint64_t harq_vergeben, harq_frei, harq_verfallen, harq_voll;
    /* ab C2: */
    uint64_t ton_pakete, ton_ungueltig, ton_spaet;     /* Tonpakete; ohne Rauschbezug oder verloren; Quittung einen Tick später */
    uint64_t dl_neu, dl_wdh, dl_quittiert, dl_abgebrochen;      /* gehaltene DL-Blöcke: neu = quittiert + abgebrochen + offen */
    uint64_t dl_ohne_nachweis;                          /* DL-Sendungen ohne Ton zu ihrem Wort (H4) */
    uint64_t dl_erst_ok, dl_erst_falsch;                /* Wertungen der äußeren DL-Schleife (H14) */
    uint64_t dl_worte_verfehlt;                         /* DL-Wort mit ≥ 2 Schlitzen ganz ohne Ton (Art E) */
    uint64_t ul_neu, ul_wdh, ul_zugestellt, ul_abgebrochen;     /* UL-Blöcke: neu = zugestellt + abgebrochen + offen */
    uint64_t ul_erst_ok, ul_erst_falsch, ul_kein_paket;         /* äußere UL-Schleife; geplanter Schlitz ohne Paket */
    uint64_t ul_neuanfang;                              /* RX_DESC.neu = 1 bei einer Wiederholung (H12) */
    uint64_t sr_erkannt, sr_zuteilungen;                /* Anforderungstöne (H13) */
    uint64_t qart_wechsel, qart_wechsel_fertig;         /* Wechsel der Quittungsart begonnen / abgeschlossen (H10) */
    uint64_t qart_auffrischung;                         /* Element Konfiguration mit der geltenden Art noch einmal gesendet */
    uint64_t worte_kt, worte_wdh;                       /* Worte an Nutzer in Klasse KT; Worte nur aus Wiederholungen */
    uint64_t rv_idx[4];                                 /* Worte je RV-Index */
    uint64_t seg_ul_doppelt, seg_ul_abgelegt, ul_umordnen_frist;   /* Umordnung im UL (H11) */
    unsigned nutzer_art[4];                             /* angemeldete Nutzer je Quittungsart E, B, F, aus */
    unsigned dl_offen, ul_offen;                        /* gehaltene Blöcke jetzt (wartend oder fällig) */
    /* ab C2 Teil 2 (am Ende angefügt, nichts verschoben): */
    uint64_t ton_pegel_verworfen;                       /* Quittungston erkannt, aber unter der Pegelprobe (H17): gilt nicht */
    /* ab C2.13 (am Ende angefügt, nichts verschoben): */
    uint64_t abfragen_dringend;                         /* UL-Zuteilung vor allem anderen: Nutzer seit 64 Unterrahmen ohne
                                                         * UL-Zuteilung (Kopf ngm_plan.c, "Dringendes") */
    /* ab C3 (am Ende angefügt, nichts verschoben). Die Anfragen (Paket Typ 12) zählen in den Feldern der alten Anmeldung
     * mit: ra_ein = jedes Paket, ra_anlauf = in der Anlaufsperre, ra_verworfen = Zeitvorhalt außerhalb 0 … 8·NGM_TA_MAX,
     * ra_kein_platz = kein Nutzerplatz oder Schlange der Antworten voll, ra_doppelt = wiederholte Kennung (N9),
     * anmeldungen = neue Nutzer. */
    uint64_t sb_gesendet, sb_zu;                        /* Systemblöcke im Plan (N1); davon mit ra_offen = 0 */
    uint64_t ra_crc;                                    /* Anfrage mit crc_ok = 0 oder verloren ≠ 0 (N8) */
    uint64_t ra_fremd;                                  /* Paket der Anmeldung, die cfg.ra_neu nicht gewählt hat */
    uint64_t anmeld_frist;                              /* Nutzer NGM_ANMELD_FRIST_SF nach der Antwort ohne richtiges
                                                         * UL-Paket entfernt (N10) */
    uint64_t abfragen_erst;                             /* dringende erste Abfrage nach der Anmeldeantwort (N10) */
    uint64_t abfragen_frei;                             /* freie Abfragen (cfg.abfrage_frei) */
    uint64_t ul_leer_frist;                             /* UL-Sendungen ohne Signal, die die Frist H5 verlängert haben
                                                         * (cfg.ul_leer_max) */
    uint64_t ul_leer_abbruch;                           /* UL-Blöcke nach cfg.ul_leer_max Sendungen ohne Signal
                                                         * abgebrochen (in ul_abgebrochen enthalten) */
    uint64_t worte_gemischt_hoch;                       /* Worte mit Wiederholung und neuem Block über Stufe
                                                         * NGM_GEMISCHT_MAX_STUFE (cfg.wdh_gemischt) */
    /* ab C4 (C4-Naht §9; nur mit cfg.fein): */
    uint64_t ta_befehle8;                               /* Stellschritte der Zeitlage in 1/8 (RZ2, RZ5) */
    uint64_t tpc_schritte;                              /* Feld F ≠ "0 dB" in UL-Worten (RP2) */
    uint64_t pegel_elemente;                            /* Leistungsschritte im Nachführungs-Element (RP3) */
    uint64_t freq_befehle;                              /* Frequenzschritte im Nachführungs-Element (RF2) */
    uint64_t hg_neu_befehle;                            /* gesetzte Bits in ngm_plan.hg_neu (RM3, RM4) */
    /* ab C4, Sondierung und Gruppe (nur mit cfg.sond_periode bzw. cfg.gruppen): */
    uint64_t gw_gesendet;                               /* Worte Format G im Plan (RG) */
    uint64_t sond_erwartet, sond_gehoert, sond_stumm;   /* Pläne mit RX_SOND; Pakete Typ 9 mit Signal / ohne (RS4) */
    uint64_t sond_unerwartet;                           /* Paket Typ 9 ohne passenden Planeintrag (nicht gewertet) */
    uint64_t gw_ta, gw_tpc;                             /* Plätze im Format G mit Zeitlage- bzw. Leistungsschritt */
    uint64_t konfig_c4;                                 /* Konfigurations-Elemente mit Plan/Gruppe nach dem ersten UL (B19) */
    uint64_t ra_leise;                                  /* C4m: neue Nutzer aus einer leisen Anfrage (anlass[1] = 1) */
} ngm_bs_stat;

typedef struct {
    uint64_t steuer, treffer_ek, treffer_rund, treffer_anmeld, worte_dl, worte_ul;
    uint64_t ul_bloecke, ul_bloecke_stufe[NGM_STUFEN];
    uint64_t dl_ok, dl_falsch, dl_fremd, dl_verloren;
    uint64_t ra_gesendet, anmeldungen, anmeldung_verloren, abmeldungen;
    uint64_t kg_meldungen, nachfuehrungen;
    uint64_t rahmen_dl_ok, rahmen_dl_verworfen, rahmen_rund_ok, seg_dl_verloren;
    uint64_t rahmen_ul_ein, rahmen_ul_abgewiesen;
    uint64_t se_fehler, stufe_ungueltig, sendungen_verworfen;
    /* ab C2: */
    uint64_t ul_neu, ul_wdh;                            /* UL-Blöcke neu gebaut / noch einmal gesendet (H3) */
    uint64_t ul_stufe_abweichung;                       /* Wiederholung nicht gesendet: Stufe des Worts ≠ Stufe des Blocks */
    uint64_t ul_worte_ueberdeckt;                       /* zweites UL-Wort mit überdeckter Maske: nicht ausgeführt */
    uint64_t dl_doppelt;                                /* richtiger DL-Block mit dem NDI des schon gelieferten: verworfen (H7) */
    uint64_t dl_ohne_wort;                              /* DL-Paket ohne gemerktes Wort (keine Doppelprüfung möglich) */
    uint64_t dl_nie_richtig;                            /* NDI schaltet um, der letzte Block des Prozesses war nie richtig:
                                                         * falsche Quittung oder Abbruch an der BS (H8) */
    uint64_t dl_w5_abweichung;                          /* Gegenprobe: W5.prozess ≠ Prozess aus dem Wort */
    uint64_t sr_gesetzt;                                /* Anforderungen (Flanken von ngm_ue_regs.sr) */
    uint64_t konfig;                                    /* Elemente Konfiguration übernommen */
    uint64_t seg_dl_doppelt, seg_dl_abgelegt, dl_umordnen_frist;   /* Umordnung im DL (H11) */
    /* ab C3 (nur mit cfg.ra_neu; ra_gesendet zählt auch die Bursts der neuen Anmeldung): */
    uint64_t sb_gelesen, sb_falsch, sb_verloren;        /* Pakete Typ 11: übernommen / crc_ok = 0 / verloren ≠ 0 */
    uint64_t ra_serien;                                 /* begonnene Anmeldeserien = gezogene Kennungen (N6) */
    uint64_t ra_leise;                                  /* C4m: davon mit NGM_RA_LEISE_DB gesendete Anfragen */
    uint64_t ra_gesperrt;                               /* RA-Gelegenheiten ohne gültigen Systemblock mit ra_offen = 1
                                                         * (N3 b) */
    uint64_t zellwechsel;                               /* Anmeldung verloren: der Systemblock nennt eine andere Zelle (N2) */
    /* ab C4 (C4-Naht §9; nur mit cfg.fein): */
    uint64_t stell_geschrieben;                         /* Stellzeitpunkte (ngm_ue_regs.stell = 1) */
    /* ab C4, Sondierung und Gruppe: */
    uint64_t gw_treffer;                                /* Treffer Format G mit der eigenen Gruppe (RG4) */
    uint64_t sond_gesendet;                             /* ngm_ue_regs.sond = 1 (RS2) */
    uint64_t sond_ohne_sb;                              /* Plan da, aber kein gültiger Systemblock: keine Sondierung */
    uint64_t gw_fremd;                                  /* Treffer Kennungsart 3 mit fremder Gruppe oder ohne g_gilt: verworfen */
    /* ab C4c (nur mit cfg.ta_dl und cfg.fein; Kopf ngm_ue.c "ta_dl"): */
    uint64_t ta_dl_spruenge;                            /* übernommene Rastersprünge (± 8/8) der DL-Zeitlage */
    uint64_t ta_dl_ausreisser;                          /* verworfene SREF-Werte (Einzelausreißer, nicht bestätigte Sprünge) */
    uint64_t ta_dl_pl;                                  /* C4f: vom PL gemeldete Rasterschritte (Pakete mit raster_dt ≠ 0) */
    uint64_t ta_dl_blind;                               /* C4f: davon zeigte die SREF desselben Pakets den Schritt nicht … */
    uint64_t ta_dl_pl_vor;                              /* C4f: … und davon hatte ihn die SREF des Pakets davor schon gezeigt */
    int32_t  ta_dl_ausgleich8;                          /* jetziger Ausgleich in 1/8: NG_TA − ta8 vor der Begrenzung (= −s·a) */
} ngm_ue_stat;

/* ------------------------------------------------------------------------------------------------ BS */
void     ngm_bs_cfg_vorgabe(ngm_bs_cfg *c);
ngm_bs  *ngm_bs_neu(const ngm_bs_cfg *c);
void     ngm_bs_frei(ngm_bs *bs);                            /* wartende Rahmen gehen über cfg.spur als verworfen */
void     ngm_bs_tick(ngm_bs *bs, uint32_t sfz_ziel, ngm_plan *plan);
void     ngm_bs_plan_verworfen(ngm_bs *bs, uint32_t sfz_ziel);
void     ngm_bs_paket(ngm_bs *bs, const ngm_rx_paket *p);
/* C3.20: ngm_bs_ra (alter RA-Burst) entfällt */
int      ngm_bs_tap_ein(ngm_bs *bs, const uint8_t *d, unsigned n, uint32_t tag);   /* 1 = aufgenommen */
unsigned ngm_bs_platz(ngm_bs *bs, const uint8_t ziel[6]);   /* freie Rahmenplätze für dieses Ziel */
int      ngm_bs_nutzer_ek(const ngm_bs *bs, unsigned idx);  /* EK des Nutzers oder −1 */
int      ngm_bs_ziel_nutzer(ngm_bs *bs, const uint8_t ziel[6]);   /* Nutzerindex der Ethernet-Adresse oder −1 */
void     ngm_bs_statistik(const ngm_bs *bs, ngm_bs_stat *s);
int      ngm_bs_nutzer_info(const ngm_bs *bs, unsigned idx, double *d_sw, double *d_ul, int *ta8);  /* 0 = belegt */
/* Messbetrieb (C1.15): feste Stufe je Richtung ab dem nächsten Tick; 0 = Planer (bzw. cfg.stufe_fest), s + 1 = Stufe s */
void     ngm_bs_stufe_fest(ngm_bs *bs, unsigned dl, unsigned ul);
/* ab C2 (C2-Naht §9): je Tonpaket 0xA7 Typ 8, vor ngm_bs_tick */
void     ngm_bs_ton(ngm_bs *bs, const ngm_ton_paket *t);
/* Diagnose je Nutzer: Δ der äußeren DL-Schleife, Quittungsart (NGM_QART_*), SR-Ton, Wechsel läuft (0/1); 0 = belegt */
int      ngm_bs_nutzer_c2(const ngm_bs *bs, unsigned idx, double *d_dl, unsigned *quittungsart, unsigned *sr_ton,
                          unsigned *wechsel);
/* ab C3 (C3-Naht §12): je Paket 0xA7 Typ 12 (auch crc_ok = 0), vor ngm_bs_tick */
void     ngm_bs_anfrage(ngm_bs *bs, const ngm_ra_paket *a);
/* ab C4 (Naht §9, RS4): je Paket 0xA7 Typ 9 (auch verloren ≠ 0), in der Reihenfolge der RXQ und vor ngm_bs_tick */
void     ngm_bs_sondierung(ngm_bs *bs, const ngm_sond_paket *s);
/* Diagnose je Nutzer (Prüfstände): schon ein richtiges UL-Paket (0/1), Anmeldekennung der Anfrage, Anmeldeantwort schon
 * gesendet (0/1) und der Ziel-Unterrahmen ihrer letzten Sendung; 0 = belegt */
int      ngm_bs_nutzer_c3(const ngm_bs *bs, unsigned idx, unsigned *gehoert, uint32_t *kennung24, unsigned *antwort_da,
                          uint32_t *antwort_sfz);

/* ------------------------------------------------------------------------------------------------ UE */
void     ngm_ue_cfg_vorgabe(ngm_ue_cfg *c);
ngm_ue  *ngm_ue_neu(const ngm_ue_cfg *c);
void     ngm_ue_frei(ngm_ue *ue);                            /* wartende Rahmen gehen über cfg.spur als verworfen */
void     ngm_ue_ruecksetzen(ngm_ue *ue);                     /* Neustart der Software: Zustand weg, Schlange verworfen */
void     ngm_ue_steuer(ngm_ue *ue, const ngm_sw_paket *sp, ngm_ue_sendung *aus);
void     ngm_ue_sendung_verworfen(ngm_ue *ue, uint32_t sfz);  /* Sendung nicht rechtzeitig geschrieben */
void     ngm_ue_paket(ngm_ue *ue, const ngm_rx_paket *p);
void     ngm_ue_register(const ngm_ue *ue, ngm_ue_regs *r);
int      ngm_ue_tap_ein(ngm_ue *ue, const uint8_t *d, unsigned n, uint32_t tag);
unsigned ngm_ue_platz(ngm_ue *ue);
void     ngm_ue_abmelden(ngm_ue *ue);                        /* Abmeldung dreimal im UL senden, dann abgemeldet */
void     ngm_ue_statistik(const ngm_ue *ue, ngm_ue_stat *s);
/* ab C3 (C3-Naht §12): je Paket 0xA7 Typ 11, vor ngm_ue_steuer desselben Laufs */
void     ngm_ue_systemblock(ngm_ue *ue, const ngm_sb_paket *s);

/* ------------------------------------------------------------------------------------------------ Naht (ngm_dci.c) */
/* Bitlagen der Register und Pakete nach ng/fpga/c1_naht.md §7 (die Andockschicht nutzt ihre eigenen pl_*-Funktionen aus
 * c1_naht.md §8; diese hier dienen Prüfständen und Gegenproben) */
uint32_t ngm_sw_tab_wort(const ngm_plan *p);                  /* SW_TAB<p> */
uint32_t ngm_sw_ring_adresse(unsigned par, unsigned k);       /* Byte-Offset des Rings k im TXMEM-Fenster */
uint16_t ngm_rx_desc_eintrag(const ngm_ul_eintrag *e);        /* 16 bit je UL-Schlitz */
uint32_t ngm_rx_desc_lo(const ngm_plan *p);                   /* Schlitz 0 in [15:0], Schlitz 1 in [31:16] */
uint32_t ngm_rx_desc_hi(const ngm_plan *p);                   /* Schlitz 2, 3 */
void     ngm_treffer_aus_bytes(const uint8_t b[8], ngm_treffer *t);
void     ngm_treffer_in_bytes(const ngm_treffer *t, uint8_t b[8]);
void     ngm_w5_zerlegen(uint32_t w5, ngm_w5 *f);
/* ab C3: Zeitvorhalt der Anmeldung in 1/8 Abtastwert, 8·rach_timing + tau8 − NGM_TAU_SOLL; −1 außerhalb 0 … 8·NGM_TA_MAX
 * (C3-Naht §2.5; ngm_regel.c). Kodierung von Systemblock und Anfrage und der Ring T3: Prototypen in ngm_dci.h. */
int      ngm_ta9(int rach_timing, int tau8);

#ifdef __cplusplus
}
#endif
#endif
