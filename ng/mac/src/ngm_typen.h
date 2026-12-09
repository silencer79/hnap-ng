/* ngm_typen.h - Typen und Konstanten der neuen MAC von HNAP-NG, Meilensteine C1 und C2 (ng/fpga/einbau_plan_c.md §4,
 *               ng/fpga/c2_naht.md §9, §10)
 *
 * Kürzel wie im Plan: PE = ng/mac/protokoll_entwurf.md, Plan = ng/fpga/einbau_plan_c.md, LT = ng/sim/ergebnis/leiter.txt,
 * ST = ng/sim/ergebnis/steuer.txt, SP = ng/sim/steuer.py, C2-Naht = ng/fpga/c2_naht.md (H1 … H17 = MAC-Regeln §10).
 * UE = Endgerät, BS = Basisstation, EK = 16-bit-Kennung des UE.
 * sfz = fortlaufender Unterrahmenzähler (Rahmen·8 + Unterrahmen), von der Andockschicht über den 16-bit-Rahmenzähler der
 * PL hinaus fortgezählt; verglichen wird immer über (int32_t)(a − b).
 *
 * Festlegungen dieser Datei über den Plan hinaus (Kopfkommentar der Datei, Plan §4 verlangt die Struktur, nicht die Lage):
 *   - Nutzerindex 0 … 63 ohne Sonderwerte (RX_DESC.nutzer 6 bit, Plan §7 Nr. 11); "kein Nutzer" = NGM_NUTZER_KEIN.
 *   - Blockkennung blk_id = sfz·8 + Richtung·4 + Schlitz (NGM_BLK_ID); dient nur der Spur (Prüfstand) und der Statistik.
 *     Ab C2: eine Wiederholung trägt die Kennung der Erstsendung des Blocks (beim Sender gezählt).
 *   - Rahmenschlange je Nutzer und Richtung 32 Rahmen wie die alte MAC (MAC_DATA_BUF_SIZE, H/mac/mac_config.h:23), Rahmen
 *     bis 1536 Byte (TAP liefert höchstens 1514, H/mac/tap_dev.h:31).
 *   - Zeitvorhalt am UE höchstens 35 Abtastwerte: Vorlauf = UL_OFFSET_SMP 35 + TA ≤ 70. Nur bis dahin hält die
 *     Halbduplex-Lage der Datenschlitze in den Zeiten des PL (Rechnung im Kopf von ngm_plan.c); rach_timing > 35 weist die
 *     BS ab (ngm_bs.c), der Sollbereich der Andockschicht ist ohnehin 0 … 32 (fpga_ng/sw/phy_pl.h:67).
 * C2 (Entscheidungen dieser Datei, wo Plan und C2-Naht die Lage offen lassen):
 *   - Alle neuen Felder stehen am Ende ihrer Struktur; mit ngm_bs_cfg/ngm_ue_cfg.harq_en = ton_en = 0 (Vorgabe) liest
 *     und schreibt die MAC keines davon mit Wirkung – Verhalten wie C1.
 *   - Spur der Blöcke (nur mit Wiederholung): der Sender meldet das Ende eines gehaltenen Blocks über denselben Rückruf
 *     ngm_spur_fn mit tag = NGM_TAG_BLK_ZUGESTELLT (BS-DL: Quittung da) bzw. NGM_TAG_BLK_ABGEBROCHEN (Abbruch H5, Nutzer
 *     entfernt, UE: Prozess neu vergeben oder Zustand zurückgesetzt); blk_id = Kennung des Blocks, ende = 0.
 *   - Umordnung (H11): Ablage NGM_ABLAGE = 64 Segmente je Empfänger, je Segment bis NGM_BLOCK_MAX Byte (ein Segment ist
 *     nie länger als die Nutzlast eines Blocks abzüglich seines Kopfs).
 * C3 (C3-Naht ng/fpga/c3_naht.md §12; Arbeitspaket C3.11 – Entscheidungen dieser Datei, wo Plan und Naht die Lage offen
 * lassen oder der Bestand etwas anderes erzwingt):
 *   - ABWEICHUNG von C3-Naht §12 ("#define NGM_RING_BITS 108u"): NGM_RING_BITS bleibt 72 (Kode T2), der Ring T3 hat die
 *     eigenen Namen NGM_RING_BITS_T3 = 108 und NGM_RING_LEN_T3 = 14. Grund: die Andockschicht des Stands C2 prüft beim
 *     Übersetzen PL_RING_L == NGM_RING_BITS (fpga_ng/sw/phy_ng_bs.c:89) und schreibt SW_TAB mit der Ringlänge 72 – mit
 *     108 übersetzten ng/tb/c2 und hnap_ng des Stands C2 nicht mehr. Welcher Kode gilt, wählt ngm_bs_cfg.kode_t3
 *     (0 = T2 wie C2); der Plan nennt die Ringlänge seiner Worte in ngm_plan.ring_l.
 *   - NGM_TAU_SOLL und NGM_RA_ANTWORT_RAHMEN stehen jetzt hier (vorher ngm_regel.h bzw. ngm_ue.h, Werte unverändert).
 *   - NGM_SR_PLAETZE entfällt: die Zahl der vergebbaren SR-Töne ist die Länge der Tafel NGM_SR_FREI und steht nur noch in
 *     ngm_tafeln.c (NGM_SR_FREI_ZAHL) – so ersetzt das Tontafel-Paket die Tafel an einer Stelle (Luftprobe 3, Befund 1).
 *   - Alle neuen Felder stehen am Ende ihrer Struktur. Mit den Vorgaben der Konfiguration (ngm_bs_cfg/ngm_ue_cfg.ra_neu =
 *     kode_t3 = 0 …) liest und schreibt die MAC keines davon mit Wirkung – Verhalten wie C2.
 */
#ifndef NGM_TYPEN_H
#define NGM_TYPEN_H

#include <stddef.h>
#include <stdint.h>

/* ------------------------------------------------------------------------------------------------ Grenzen */
#define NGM_NUTZER_MAX     64u            /* Nutzerindex 6 bit (RX_DESC, W5; Plan §3, §7 Nr. 11) */
#define NGM_NUTZER_KEIN    0xFFu
#define NGM_STUFEN         15u            /* Stufen 0 … 14 (LT:4-18) */
#define NGM_STUFE_KEINE    15u            /* RX_DESC.stufe 15 = kein Empfang (Plan §3) */
#define NGM_SCHLITZE       4u             /* D0 … D3 bzw. U0 … U3 */
#define NGM_SE_ZAHL        3u             /* SE0 = DL 0, SE1 = DL 1, SE2 = DL 3 (Plan §0 Nr. 1, §1.1) */
#define NGM_SW_MAX         3u             /* höchstens 3 Steuerworte je Unterrahmen (Plan §4 ngm_plan.c) */
#define NGM_KAND_ZAHL      5u             /* Kandidaten 0 SE0, 1 SE1, 2 SE2, 3 SE0+1, 4 SE0+1+2 (Plan §3 SW_TAB) */
#define NGM_RING_BITS      72u            /* T2: 36 bit Rate 1/2 = 72 Kodebit (Plan §2.3) */
#define NGM_RING_LEN       9u             /* Bytes des Rings aus 72 bit */
#define NGM_RING_BYTES     16u            /* Platz je Ring im TXMEM, Bytes 9 … 15 = 0 (ng/fpga/c1_naht.md §7.2, §8) */
#define NGM_BLOCK_MAX      433u           /* größte TBS samt CRC16 (Stufe 14, LT:18) */
#define NGM_RAHMEN_MAX     1536u
#define NGM_SCHLANGE       32u
#define NGM_HARQ_N         8u             /* Prozesse je Nutzer und Richtung (PE:13) */
#define NGM_HARQ_PLAETZE   8u             /* Pufferplätze der BS (Plan §2.2) */
#define NGM_SF_JE_RAHMEN   8u
#define NGM_TREFFER_MAX    5u             /* je Kandidat höchstens ein Treffer */
#define NGM_SE_LEN_MAX     8u             /* längstes Steuerelement: Anmeldeantwort 8 Byte (PE:117) */
#define NGM_SE_SCHLANGE    8u
#define NGM_ETH_JE_NUTZER  4u
#define NGM_ANMELD_SCHLANGE 8u

/* Kennungen (PE:78, 175) */
#define NGM_EK_RUND        0xFFFFu
#define NGM_EK_ANMELD      0xFFFEu
#define NGM_EK_MIN         0x0001u
#define NGM_EK_MAX         0xFFEFu

/* Zeiten in Unterrahmen */
#define NGM_INAKTIV_SF     200u           /* H/mac/mac_config.h:33 (Plan §4 ngm_bs.c) */
#define NGM_UE_VERLOREN_SF 100u           /* UE: so lange kein eigenes Steuerwort → Anmeldung verloren (Kopf ngm_ue.c) */
#define NGM_BS_ANLAUF_SF   120u           /* BS: nach dem Start so lange keine Anmeldung annehmen (Kopf ngm_bs.c) */
#define NGM_UL_OFFSET_SMP  35             /* Gerät (fpga_ng/sw/phy_pl.h:71) */
#define NGM_TA_MAX         35             /* siehe Kopf */

/* Spur: Block, der kein Block ist (Rahmen aus der Schlange verworfen) */
#define NGM_BLK_VERWORFEN  0xFFFFFFFFu
#define NGM_BLK_ID(sfz, richtung, schlitz) ((uint32_t)(sfz) * 8u + (uint32_t)(richtung) * 4u + (uint32_t)(schlitz))

/* ------------------------------------------------------------------------------------------------ C2 (C2-Naht §9) */
#define NGM_TON_ZAHL        44u
#define NGM_QART_E 0u       /* einzeln (T2) */
#define NGM_QART_B 1u       /* gebündelt (T2) */
#define NGM_QART_F 2u       /* früh (T1, nur D0/D1) */
#define NGM_QART_AUS 3u     /* keine Quittung: DL ohne Wiederholung wie C1 */
#define NGM_HARQ_SEND_MAX   4u     /* Sendungen je Block (PE:126) */
#define NGM_HARQ_FRIST_SF   12u    /* Unterrahmen von der Erstsendung bis zum Abbruch (PE:111: 204 ms) */
#define NGM_UMORDNEN_SF     12u    /* so lange wartet der Empfänger auf eine fehlende Folgenummer */
#define NGM_SR_WARTEN_SF    4u     /* UE: SR erneut setzen, wenn so lange kein UL-Wort kam */
#define NGM_PROZESS_RUND    7u     /* HARQ-Feld der Worte an 0xFFFF/0xFFFE */

#define NGM_ABLAGE          64u    /* Umordnung: abgelegte Segmente je Empfänger (H11, (F) der C2-Naht) */
#define NGM_SR_TON_MIN      8u     /* SR-Töne 8 … 43 (C2-Naht §2.2); 0 = keiner */
#define NGM_SR_TON_MAX      43u
/* die Zahl der vergebbaren SR-Töne ist die Länge der Tafel NGM_SR_FREI: NGM_SR_FREI_ZAHL in ngm_tafeln.c (Kopf, C3) */
#define NGM_TON_T1          0u     /* ngm_ton_paket.symbol */
#define NGM_TON_T2          1u

/* Spur eines gehaltenen Blocks (Kopf): Sonderwerte von tag */
#define NGM_TAG_BLK_ZUGESTELLT  0xFFFFFFFEu
#define NGM_TAG_BLK_ABGEBROCHEN 0xFFFFFFFDu

/* ------------------------------------------------------------------------------------------------ C3 (C3-Naht §12) */
#define NGM_KODE_T2           0u     /* Steuerworte mit Kode T2: Ring NGM_RING_BITS = 72 bit (Stand C2) */
#define NGM_KODE_T3           1u     /* Steuerworte mit Kode T3: Ring NGM_RING_BITS_T3 = 108 bit (C3-Naht §2.4) */
#define NGM_RING_BITS_T3      108u   /* T3: 36 bit Rate 1/3; die ersten 72 Ringbit sind der Ring T2 desselben Blocks */
#define NGM_RING_LEN_T3       14u    /* Bytes des Rings aus 108 bit; der Platz im TXMEM bleibt NGM_RING_BYTES = 16 */
#define NGM_SB_RING_BITS      192u   /* Systemblock: 64 bit Rate 1/3 (C3-Naht §1 Nr. 5) */
#define NGM_SB_RING_BYTES     24u
#define NGM_RA_RING_BITS      102u   /* Anfrage: 34 bit Rate 1/3 = 13 Byte im 16-Byte-Platz */
#define NGM_TAU_SOLL          (-4)   /* Sollzeitlage an der BS in 1/8 Abtastwert (einbau_m2.md:84, phy_pl.h:82) */
#define NGM_SB_GILT_RAHMEN    16u    /* so lange gilt ein gelesener Systemblock für die Anmeldung (N2) */
#define NGM_RA_ANTWORT_RAHMEN 2u     /* Antwortfrist: "Die BS antwortet binnen 2 Rahmen" (PE:173) */
#define NGM_RA_SERIE_MAX      8u     /* Bursts je Anmeldeserie, danach neue Kennung (N6) */
/* ab C4m (Anmeldung mit leisem Beginn, Kopf ngm_ue.c "ra_leise"): */
#define NGM_RA_LEISE_DB       36u    /* Dämpfung der leisen Anfrage in dB (Anfrage.anlass[1] = 1); BS und UE gleich */
#define NGM_RA_LEISE_RUHE_RAHMEN 2u  /* so viele Rahmen liegt ein Wechsel der Leistung vor der nächsten Anfrage */
/* ab C4 (C4-Naht §9, Arbeitspaket C4.11; ohne Sondierung und Gruppe – die kommen mit RS/RG): */
#define NGM_PEGEL_MAX         239    /* Dämpfung d4 des UE: 0 … −59,75 dB in 0,25 dB. Bis C4i 127 (−31,75 dB): mit
                                     * Sendeverstärker am UE im Nahbereich zu wenig (Luftprobe 16). Der digitale Teil im
                                     * PL bleibt 0 … 48, der Rest ist die grobe Stufe des Funkbausteins (RP5). */
#define NGM_TAU_TOTBAND       2      /* Stellbefehl ab |Mittel − Soll| > 2/8 (PE:157) */
#define NGM_STELL_VORLAUF_SF  2u     /* Befehl aus DL n gilt ab UL n + 2 */
#define NGM_HG_ALT_SF         8u     /* BS: Kanalmittel älter als so viele Unterrahmen -> hg_neu (RM3) */
#define NGM_ANMELD_FRIST_SF   32u    /* BS: Nutzer ohne richtiges UL-Paket so lange nach der Antwort -> entfernt (N10) */
#define NGM_KENNUNG24_MAX     0xFFFFFFu   /* Anmeldekennung 1 … 2^24 − 1; 0 ist nicht zulässig (C3-Naht §0 Nr. 20) */
/* ab C4, Sondierung und Gruppenbefehl (C4-Naht §2.2 – §2.4, §9, §10 RS, RG; Arbeitspaket C4b/B3): */
#define NGM_EK_GRUPPE0        0xFFF0u     /* Kennung der Gruppe g = NGM_EK_GRUPPE0 + g (Format G, PE:78) */
#define NGM_GRUPPEN           14u         /* g = 0 … 13; Nutzer u < 56 hat Gruppe u div 4, Platz u mod 4 */
#define NGM_GRUPPE_PLAETZE    4u
#define NGM_GW_NICHTS         0x42108u    /* Format G ohne Befehl: je Platz {tpc 1, ta 0} = 01000 */
#define NGM_SOND_PERIODE      64u         /* Vorgabe der Sondierperiode (PE:161) */
#define NGM_K_BS_UMLAUF       2048u       /* K_BS = (8·rahmen_BS + sf) mod 2048 (Naht §2.4) */
/* Format G: Platz i in n[19 − 5i : 15 − 5i] = {tpc[1:0], ta[2:0]}; tpc 0 … 3 wie Feld F, ta −4 … +3 Achtel (s3) */
typedef struct { uint8_t tpc[NGM_GRUPPE_PLAETZE]; int8_t ta[NGM_GRUPPE_PLAETZE]; } ngm_gw;

/* Inhalt des Systemblocks (C3-Naht §2.2; 48 Nutzbit, Lage in ngm_dci.c) */
typedef struct { uint8_t rahmen, zelle, bs_tx, ra_ziel, b_kode, si_stand, sr_periode, ra_offen; } ngm_sb;
/* Systemblock im Plan der BS: Ring fertig für pl_write_sb_ring; gilt nur in Plänen mit k_sf == 0 */
typedef struct { uint8_t gueltig; uint64_t nutz; uint8_t ring[NGM_SB_RING_BYTES]; } ngm_sb_eintrag;

/* ------------------------------------------------------------------------------------------------ Aufzählungen */
enum ngm_klasse { NGM_K0 = 0, NGM_KT = 1, NGM_KU = 2, NGM_KTU = 3, NGM_KS = 4 };    /* Plan §1.2 */
enum ngm_richtung { NGM_DL = 0, NGM_UL = 1 };
enum ngm_kennungsart { NGM_KA_EK = 0, NGM_KA_RUND = 1, NGM_KA_ANMELD = 2, NGM_KA_GRUPPE = 3 };   /* Plan §3 Typ 10 */
enum ngm_kand { NGM_KAND_SE0 = 0, NGM_KAND_SE1 = 1, NGM_KAND_SE2 = 2, NGM_KAND_SE01 = 3, NGM_KAND_SE012 = 4 };
/* Zustand eines HARQ-Prozesses (ngm_harq.zustand): frei, gesendet und offen bis zur Quittung, Wiederholung fällig */
enum ngm_hz { NGM_HZ_FREI = 0, NGM_HZ_WARTET = 1, NGM_HZ_FAELLIG = 2 };

/* Spur eines Segments: Rahmen tag liegt (ganz oder zum Teil) im Block blk_id; ende = letztes Segment des Rahmens.
 * blk_id = NGM_BLK_VERWORFEN: der Rahmen wurde aus der Schlange verworfen (Nutzer entfernt, Neustart).
 * tag = NGM_TAG_BLK_ZUGESTELLT / NGM_TAG_BLK_ABGEBROCHEN (ab C2, nur mit Wiederholung): Ende des Blocks blk_id (Kopf). */
typedef void (*ngm_spur_fn)(void *arg, uint32_t blk_id, uint32_t tag, int ende);

/* ------------------------------------------------------------------------------------------------ Steuerwort */
/* Format Z (PE:66-76): 20 Nutzbit, Nutzbit 0 = höchstwertiges Bit der Zahl (zuerst gesendet). Lage in ngm_dci.c;
 * Name und Felder nach ng/fpga/c1_naht.md §8 (rv = RV-Index). */
typedef struct {
    uint8_t r;        /* 0 DL-Schlitze dieses Unterrahmens, 1 UL-Schlitze von UL m */
    uint8_t maske;    /* Bit k = Schlitz k */
    uint8_t stufe;    /* 0 … 14, 15 reserviert */
    uint8_t harq;     /* Prozess des ersten Schlitzes, die weiteren fortlaufend mod 8 */
    uint8_t ndi;      /* Bit k = NDI des Schlitzes k */
    uint8_t rv;       /* Index auf (0, 2, 3, 1) */
    uint8_t f;        /* UL: TPC 0 −1 dB, 1 0 dB, 2 +1 dB, 3 +3 dB; DL: Bit 0 "Kanalgüte melden" */
} ngm_sw;

/* ein Treffer der Blindsuche am UE (Paket Typ 10, Plan §3, ng/fpga/c1_naht.md §7.6) */
typedef struct {
    uint8_t  kand;    /* 0 … 4 */
    uint8_t  art;     /* enum ngm_kennungsart */
    uint64_t block;   /* 36 bit: Nutzbit 0 in Bit 35, Prüfbits ⊕ Kennung in [15:0] */
} ngm_treffer;

/* W5 der Pakete 0xA7 (Plan §3, ng/fpga/c1_naht.md §7.5) */
typedef struct {
    uint16_t kennung;     /* UE: getroffene Kennung; BS: Nutzerindex */
    uint8_t  prozess, neu, sendungen, platz, verloren, maske;
} ngm_w5;

/* ------------------------------------------------------------------------------------------------ Plan der BS */
typedef struct {
    uint8_t  gueltig;
    uint8_t  kand;                         /* enum ngm_kand */
    uint16_t kennung;                      /* Diagnose: EK, 0xFFFF, 0xFFFE (steckt im Ring) */
    uint32_t nutz;                         /* Diagnose: 20 Nutzbit Format Z */
    uint8_t  ring[NGM_RING_BYTES];         /* Ringbit j = Bit (j mod 8) von Byte (j div 8) (Plan §3 SW_TAB) */
} ngm_sw_eintrag;

typedef struct {
    uint8_t  gueltig;
    uint8_t  stufe;
    uint8_t  rv;                           /* die RV selbst (TX_DESC.rv), nicht der Index */
    uint8_t  nutzer;                       /* Nutzerindex oder NGM_NUTZER_KEIN (Rundsendung, Anmeldeantwort) */
    uint16_t kennung;                      /* Diagnose */
    uint16_t len;                          /* TBS-Bytes der Stufe samt CRC16 = TXMEM-Länge */
    uint32_t blk_id;
    uint8_t  daten[NGM_BLOCK_MAX];
    /* ab C2 (Diagnose, Prüfstand): */
    uint8_t  prozess;                      /* DL-Prozess des Schlitzes (Worte an 0xFFFF/0xFFFE: 7 bei harq_en, sonst 0) */
    uint8_t  wdh;                          /* 1 = Wiederholung eines gehaltenen Blocks (blk_id = die der Erstsendung) */
    uint8_t  harq;                         /* 1 = die BS hält den Block bis zur Quittung oder zum Abbruch */
} ngm_dl_eintrag;

typedef struct {
    uint8_t  gueltig;                      /* 0: RX_DESC-Eintrag mit stufe 15 (kein Empfang) */
    uint8_t  stufe, rv, neu, platz, nutzer;   /* rv = die RV selbst; neu, platz wirken im PL ab C2 (harq_en) */
    uint16_t kennung;                      /* Diagnose: EK des Nutzers */
    /* ab C2 (Diagnose, Prüfstand, Zuordnung des Pakets zum Prozess): */
    uint8_t  prozess;                      /* UL-Prozess des Nutzers */
    uint8_t  wdh;                          /* 1 = Wiederholung (kein neuer Block) */
} ngm_ul_eintrag;

typedef struct {
    uint32_t       sfz;                    /* Ziel-Unterrahmen K */
    uint8_t        k_sf;                   /* K mod 8 */
    ngm_sw_eintrag sw[NGM_SW_MAX];
    ngm_dl_eintrag dl[NGM_SCHLITZE];
    ngm_ul_eintrag ul[NGM_SCHLITZE];
    /* ab C3 (C3-Naht §12; am Ende angefügt): */
    ngm_sb_eintrag sb;                     /* Systemblock (N1): gueltig nur bei k_sf == 0 und ngm_bs_cfg.ra_neu */
    uint8_t        ring_l;                 /* Ringlänge der Worte dieses Plans: NGM_RING_BITS (T2) oder NGM_RING_BITS_T3;
                                            * 0 (von Hand gebaute Pläne der Prüfstände) gilt als NGM_RING_BITS */
    /* ab C4 (C4-Naht §9; am Ende angefügt; ohne ngm_bs_cfg.fein alle 0; Bit i = Nutzerindex i): */
    uint64_t       mitteln;                /* -> NG_MITTEL (RM1) */
    uint64_t       hg_neu, ktx_clr;        /* Befehle an den Kontext vor COMMIT (RM2 – RM4) */
    /* ab C4, Sondierung (Naht §9, RS3; ohne ngm_bs_cfg.sond_periode 0): in UL K erwartete Sondierung -> RX_SOND<K mod 2> */
    uint8_t        sond_gueltig, sond_nutzer;
} ngm_plan;

/* ------------------------------------------------------------------------------------------------ Schlangen */
typedef struct {
    uint16_t len;
    uint32_t tag;                          /* vom Einspeiser (Prüfstand: Rahmennummer), nur für die Spur */
    uint8_t  d[NGM_RAHMEN_MAX];
} ngm_rahmen;

/* Segmentschlange eines Senders (Plan §4 ngm_pdu.c) */
typedef struct {
    ngm_rahmen r[NGM_SCHLANGE];
    unsigned   kopf, zahl;                 /* Ringpuffer */
    unsigned   off;                        /* schon gesendete Bytes des Kopfrahmens */
    uint16_t   sn;                         /* nächste Folgenummer, 10 bit */
    uint32_t   bytes;                      /* noch zu sendende Nutzbytes */
    uint64_t   ein, abgewiesen, gesendet, verworfen;
} ngm_sender;

/* ein abgelegtes Segment der Umordnung (H11) */
typedef struct {
    uint8_t  belegt, anfang, ende;
    uint16_t sn, len;
    uint32_t sfz;                          /* Ankunft (Unterrahmen des Blocks) */
    uint8_t  d[NGM_BLOCK_MAX];
} ngm_ablage_seg;

/* Zusammenbau eines Empfängers */
typedef struct {
    uint8_t  d[NGM_RAHMEN_MAX];
    unsigned fuell;
    uint8_t  sn_gueltig, im_rahmen, ueberspringen, anfang_fehlt;
    uint16_t sn_erw;
    uint64_t rahmen_ok, rahmen_verworfen, seg_verloren, fehler;
    /* ab C2: Umordnung über die Folgenummer (H11); umordnen = 0: wie C1 (eine Lücke verwirft den Rahmen) */
    uint8_t  umordnen;
    unsigned abl_n;                        /* belegte Plätze der Ablage */
    uint32_t jetzt;                        /* Ankunfts-Unterrahmen des Blocks, der gerade zerlegt wird (ngm_empf_ankunft) */
    uint64_t seg_doppelt, seg_abgelegt, frist_abgelaufen, ablage_voll;
    ngm_ablage_seg abl[NGM_ABLAGE];
} ngm_empfaenger;

/* ------------------------------------------------------------------------------------------------ HARQ */
typedef struct {                           /* Plan §4 ngm_typen.h; Regeln im Kopf von ngm_harq.c */
    uint8_t  zustand;                      /* enum ngm_hz */
    uint8_t  ndi, rv_idx, stufe, versuche, platz;   /* rv_idx = RV-Index des Worts der letzten Sendung (ab C2: BS, H4);
                                            * versuche = Sendungen dieses Blocks; platz = Pufferplatz (BS-UL) */
    uint16_t len;
    uint32_t sfz;                          /* Unterrahmen der letzten Sendung */
    uint8_t  block[NGM_BLOCK_MAX];         /* BS-DL und UE-UL: der Block, wie er gesendet wurde (geweißt, mit CRC16) */
    /* ab C2: */
    uint8_t  n_s;                          /* Sendungen mit Nachweis ohne Erfolg: Zähler für den Abbruch (H5) */
    uint8_t  bekannt;                      /* UE-UL: NDI dieses Prozesses bekannt (H2, H3) */
    uint8_t  schlitz;                      /* Schlitz der letzten Sendung */
    uint8_t  q_symbol;                     /* BS-DL: Tonsymbol der Quittung, NGM_TON_T1 / NGM_TON_T2 */
    uint8_t  qart, qart2;                  /* BS-DL: Quittungsart bei der letzten Sendung; qart2 = Ziel des Wechsels beim
                                            * Block mit dem Element Konfiguration, sonst = qart */
    uint8_t  beide;                        /* BS-DL: Block mit dem Element Konfiguration – Quittung nach beiden Arten
                                            * suchen (Ton 2q oder 2q + 1 in T1 oder T2 seines Unterrahmens, H10) */
    uint8_t  gezaehlt;                     /* die äußere Schleife hat diesen Block schon gewertet (H14) */
    uint8_t  vorab;                        /* BS-DL, Schlitz D3: das Wort hatte schon einen Ton für D0–D2 (Nachweis) */
    uint8_t  spaet;                        /* BS-DL: die Quittung war beim ersten Tick nicht da (H6) */
    uint8_t  platz_da;                     /* BS-UL: der Prozess hält den Pufferplatz platz */
    uint8_t  platz_neu;                    /* BS-UL: die nächste Sendung beginnt den Platz neu (H12) */
    uint8_t  signal;                       /* BS-UL: sfz_signal gilt */
    uint32_t sfz_erst;                     /* Unterrahmen der Erstsendung (H5) */
    uint32_t sfz_signal;                   /* BS-UL: erste Sendung mit Signal (da hatte das UE den Block spätestens) */
    uint32_t q_sfz;                        /* BS-DL: UL-Unterrahmen des Tonsymbols der Quittung */
    uint32_t blk_id;                       /* Kennung des Blocks = die seiner Erstsendung */
    /* ab C2 Teil 2 (Messung C2.1, C2-Naht H4): */
    uint8_t  pos;                          /* BS: Zahl der verschiedenen RV, die der Empfänger nachweislich hat = Index in
                                            * NGM_RV_FOLGE für das nächste Wort nur aus Wiederholungen; 0 bei der
                                            * Erstsendung und nach jedem Neuanfang des Pufferplatzes (H12) */
    /* ab C3 (Luftprobe 3, Befund 6; nur mit ngm_bs_cfg.ul_leer_max, Kopf ngm_bs.c): */
    uint8_t  n_leer;                       /* BS-UL: Sendungen dieses Blocks, in deren Schlitz die BS kein Signal sah */
    uint16_t leer_sf;                      /* BS-UL: Unterrahmen, um die diese Sendungen die Frist H5 verlängern */
} ngm_harq;

typedef struct {
    ngm_harq p[NGM_HARQ_N];
    uint8_t  naechster;
    uint64_t neu, wiederholt, abgebrochen;
    uint64_t zugestellt;                   /* ab C2 */
} ngm_harq_satz;

typedef struct {                           /* Pufferplätze der BS für den UL-Empfang (Plan §2.2) */
    uint8_t  belegt[NGM_HARQ_PLAETZE];
    uint32_t sfz[NGM_HARQ_PLAETZE];
    uint8_t  naechster;
    unsigned zahl, max;
    uint64_t vergeben, frei, verfallen, voll;
} ngm_harq_plaetze;

/* ------------------------------------------------------------------------------------------------ Steuerelemente */
typedef struct {
    uint8_t art, len, rest;                /* rest = noch so viele Sendungen (C1: Plan §4 ngm_se.c) */
    uint8_t jetzt;                         /* in diesem Unterrahmen schon in einen Block gelegt */
    uint8_t d[NGM_SE_LEN_MAX];
    uint8_t prozess;                       /* ab C2: 0 = wartet; p + 1 = liegt im gehaltenen Block des DL-Prozesses p und
                                            * bleibt, bis der Block quittiert ist (PE:176) */
} ngm_se_eintrag;

typedef struct {
    ngm_se_eintrag e[NGM_SE_SCHLANGE];
    unsigned       zahl;
    uint64_t       voll;
} ngm_se_schlange;

/* Zeitlagefilter je Nutzer an der BS (Plan §4 ngm_regel.c) */
typedef struct {
    int      gueltig;
    double   mittel;                       /* tau in 1/8 Abtastwert, Gewicht 1/4 */
    unsigned n;                            /* Messungen seit dem letzten Stellbefehl */
    uint32_t sperre_bis;                   /* sfz: bis dahin wird nicht gemessen (Befehl noch nicht wirksam) */
    int      ta8;                          /* Zeitvorhalt des UE nach Kenntnis der BS, 1/8 Abtastwert */
    uint64_t befehle;
    int      kand;                         /* C4e (ngm_regel_messung8): letzte Messung weit ab vom Mittel … */
    unsigned kand_n;                       /* … und wie viele solche in Folge zueinander passen (0 = keine Reihe; RZ5) */
    uint32_t kand_sfz;                     /* … Unterrahmen der ersten dieser Reihe */
} ngm_zeitlage;

/* ab C4 (C4-Naht §9, §10 RP, RF): Leistungs- und Frequenzfilter je Nutzer an der BS (ngm_regel.c) */
typedef struct {
    uint8_t  gueltig;
    double   mittel, soll;                 /* UL-SNR in dB, Gewicht 1/4; Soll = ngm_bs_cfg.ul_snr_soll */
    unsigned n;
    uint32_t sperre_bis;                   /* sfz: Messungen davor verwerfen (Schritt noch nicht wirksam) */
    int      daempfung4;                   /* Dämpfung d4 des UE nach Kenntnis der BS in 0,25 dB (0 … NGM_PEGEL_MAX) */
    uint64_t befehle;
} ngm_pegel;

typedef struct {
    uint8_t  gueltig;
    double   mittel;                       /* UL-Ablage in Hz, Gewicht 1/8 */
    unsigned n;
    uint32_t sperre_bis;
    uint64_t befehle;
} ngm_freq;

/* ------------------------------------------------------------------------------------------------ Nutzer der BS */
typedef struct {                           /* Plan §4 ngm_typen.h */
    uint8_t  belegt;
    uint8_t  gehoert;                      /* schon ein UL-Paket mit richtiger Prüfsumme */
    uint8_t  abmelden;                     /* Abmeldung empfangen: beim nächsten Tick entfernen */
    uint8_t  konfig;                       /* Konfiguration schon in die Schlange gelegt */
    uint8_t  sr_ton, quittungsart;         /* ab C2: SR-Ton 8 … 43 (0 = keiner), Quittungsart NGM_QART_* (wie das UE sie hat) */
    uint16_t ek;
    uint16_t anmeldekennung;               /* C1: {rachuserid[15:8], rach_try_cnt[7:0]} = 16 Zufallsbit des UE */
    uint32_t angemeldet_sfz, zuletzt_gehoert, letzte_ul, kg_sfz;
    double   snr_dl, snr_ul;               /* gemeldet / an der BS gemessen, dB je Datenzelle */
    uint8_t  snr_dl_ok, snr_ul_ok;
    double   d_dl, d_ul, d_sw;             /* Δ der äußeren Schleifen (PE:149): DL, UL, Steuerworte */
    uint32_t puffer;                       /* gemeldeter Pufferstand in Byte */
    ngm_sender      dl;
    ngm_empfaenger  ul;
    ngm_harq_satz   harq_dl, harq_ul;
    ngm_se_schlange se;
    ngm_zeitlage    zl;
    uint8_t  eth[NGM_ETH_JE_NUTZER][6];
    uint8_t  eth_n;
    uint64_t ul_ok, ul_falsch, ul_leer, dl_bloecke, worte_verfehlt;
    /* ab C2 (Abläufe im Kopf von ngm_bs.c): */
    uint8_t  qart_neu;                     /* Ziel eines laufenden Wechsels der Quittungsart (H10) */
    uint8_t  qart_wechsel;                 /* 0 keiner, 1 Element Konfiguration wartet, 2 gesendet, 3 quittiert (Nachlauf) */
    uint8_t  qart_prozess;                 /* DL-Prozess des Blocks mit dem Element (Zustand 2) */
    uint8_t  sr_offen;                     /* Anforderungston erkannt, UL-Zuteilung steht aus (H13) */
    uint8_t  q_folge;                      /* quittierte DL-Blöcke in Folge (Lebenszeichen, Kopf ngm_bs.c) */
    uint8_t  q_stumm;                      /* DL-Gruppen in Folge ganz ohne Ton (Auffrischen der Quittungsart, Kopf ngm_bs.c) */
    uint32_t qart_ab_sfz;                  /* Zustand 3: ab diesem Ziel-Unterrahmen gilt die neue Art */
    uint32_t qart_sfz;                     /* Ziel-Unterrahmen des letzten Wechsels (Sperre gegen Flattern) */
    uint64_t dl_quittiert, dl_wdh, dl_abgebrochen, ul_wdh, ul_abgebrochen, sr_erkannt, qart_wechsel_n;
    /* ab C3 (C3-Naht §13 N8 – N10; nur mit ngm_bs_cfg.ra_neu): */
    uint32_t kennung24;                    /* Anmeldekennung der Anfrage, 24 bit je Anmeldeserie (N6, N9) */
    uint32_t antwort_sfz;                  /* Ziel-Unterrahmen des Plans, der die Anmeldeantwort zuletzt trug (N10) */
    uint8_t  antwort_da;                   /* antwort_sfz gilt (die Antwort wurde mindestens einmal gesendet) */
    /* ab C4 (C4-Naht §10 RZ, RP, RF, RM; nur mit ngm_bs_cfg.fein): */
    ngm_pegel pg;                          /* RP: UL-SNR und Dämpfung */
    ngm_freq  fq;                          /* RF: UL-Ablage */
    uint8_t  nachf_wartet;                 /* ein Nachführungs-Element stand im letzten Tick unquittiert in der Schlange */
    uint8_t  mitteln;                      /* RM1: Mittelung der Verbindung ein */
    uint8_t  kg_streu;                     /* Streuungskode der letzten Kanalgüte-Meldung (0 … 3, ngm_se.c) */
    uint8_t  hg_offen;                     /* RM4: hg_neu ab hg_ab fällig */
    uint32_t hg_ab;
    uint32_t ul_schlitz_sfz;               /* RM3: Ziel-Unterrahmen des letzten UL-Schlitzes */
    uint8_t  ul_schlitz_da;
    /* ab C4, Sondierung und Gruppe (Naht §10 RS1, RS4, RG1 – RG3; Kopf ngm_bs.c): */
    uint8_t  konfig_c4;                    /* Konfigurations-Element mit Plan und Gruppe ist eingereiht (B19) */
    uint8_t  gw_frisch;                    /* RG3: seit dem letzten Gruppenbefehl eine eigene Messung (Sondierung) */
} ngm_nutzer;

#endif
