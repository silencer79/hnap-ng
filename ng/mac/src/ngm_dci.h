/* ngm_dci.h - Steuerwort Format Z: packen/entpacken, CRC16 ⊕ Kennung, Kode T2 umlaufend, Ring (Plan §2.3); Wahl des
 * Kandidaten aus Klasse und SNR; Bitlagen der Naht (Prototypen dazu in ngm_phy.h). Einzelheiten im Kopf von ngm_dci.c.
 * C3 (C3-Naht §12): Kode T3 für Steuerwort, Systemblock und Anfrage; Schwellen der Bündelung je Kode. */
#ifndef NGM_DCI_H
#define NGM_DCI_H

#include "ngm_typen.h"
#include "ngm_phy.h"

uint32_t ngm_dci_pack(const ngm_sw *w);                          /* → 20 Nutzbit n[19:0] (c1_naht.md §7.1) */
void     ngm_dci_unpack(uint32_t n, ngm_sw *w);
uint16_t ngm_dci_crc16(uint32_t nutz);                           /* CRC16 0x1021, Register 0, MSB zuerst (SP:169-177) */
uint64_t ngm_dci_block(uint32_t nutz, uint16_t kennung);         /* 36 bit (SP:180-182) */
uint32_t ngm_dci_nutz(uint64_t block);
uint16_t ngm_dci_kennung(uint64_t block);                        /* Kennung, mit der die Prüfsumme stimmt */
void     ngm_dci_kodieren(uint64_t block, uint8_t strom[2][36]); /* T2 umlaufend (SP:219-232) */
unsigned ngm_dci_ring(uint64_t block, uint8_t ring[NGM_RING_BYTES]);   /* 16 Byte, liefert L = 72 */
unsigned ngm_dci_ringbit(const uint8_t ring[NGM_RING_BYTES], unsigned j);
const uint8_t *ngm_dci_ring_index(void);                         /* 72 Einträge: Ringplatz j ← Kodebit i·36 + k */
int      ngm_dci_selbsttest(void);                               /* 0 = Ringtafel = Formel aus SP:241-259 */

unsigned ngm_kand_al(unsigned kand);                             /* 1, 1, 1, 2, 3; 0 bei ungültig */
unsigned ngm_kand_se_maske(unsigned kand);                       /* Bit s = SE s */
unsigned ngm_klasse_lesbar(unsigned klasse);                     /* Bit c = Kandidat c lesbar (Plan §1.2) */
/* 1-%-Schwelle T2 fest (ii-n) der neuen Lage in dB je Klasse und AL (steuer_c.txt), 1e9 = für die Klasse nicht lesbar */
double   ngm_al_schwelle(unsigned klasse, unsigned al);
unsigned ngm_al_bedarf(double snr_eff_db, unsigned klasse);      /* kleinste AL mit Schwelle ≤ snr_eff, sonst 3 */
#define  NGM_SCHWELLE_KU_DB 0.8                                  /* Regel §1.2 (d): U2 (Klasse KU) erst ab KU/AL2 */
int      ngm_kand_waehlen(unsigned se_frei, unsigned klasse, unsigned al_min);   /* Kandidat oder −1 */

/* ------------------------------------------------------------------------------------------------ C3 (C3-Naht §12) */
/* Steuerwort mit Kode T3: 108 Ringbit in 14 Byte, Bytes 14, 15 = 0; liefert L = 108. ngm_dci_ring bleibt T2 (Kopf von
 * ngm_dci.c, Abweichung von der Naht); die ersten 72 Ringbit beider sind gleich. */
unsigned ngm_dci_ring_t3(uint64_t block, uint8_t ring[NGM_RING_BYTES]);
unsigned ngm_t3_ringbit(const uint8_t *ring, unsigned l, unsigned j);   /* Sendebit j = Ring[j mod l] */
/* Systemblock (Naht §2.2) */
uint64_t ngm_sb_pack(const ngm_sb *s);                                  /* → 48 Nutzbit */
void     ngm_sb_unpack(uint64_t nutz, ngm_sb *s);
uint64_t ngm_sb_block(uint64_t nutz);                                   /* {nutz, crc16(nutz)}, 64 bit */
uint64_t ngm_sb_nutz(uint64_t block);                                   /* die 48 Nutzbit eines Blocks */
int      ngm_sb_pruefen(uint64_t block);                                /* 1 = CRC16 stimmt und block != 0 (Naht §0 Nr. 20) */
unsigned ngm_sb_ring(uint64_t block, uint8_t ring[NGM_SB_RING_BYTES]);  /* T3; liefert L = 192 */
/* Anfrage (Naht §2.3) */
uint32_t ngm_ra_pack(uint32_t kennung24, unsigned anlass);              /* → 26 Nutzbit */
void     ngm_ra_unpack(uint32_t nutz, uint32_t *kennung24, unsigned *anlass);
uint64_t ngm_ra_block(uint32_t nutz);                                   /* {nutz, crc8(nutz)}, 34 bit */
uint32_t ngm_ra_nutz(uint64_t block);                                   /* die 26 Nutzbit eines Blocks */
int      ngm_ra_pruefen(uint64_t block);                                /* 1 = CRC8 stimmt und block != 0 */
unsigned ngm_ra_ring(uint64_t block, uint8_t ring[NGM_RING_BYTES]);     /* T3; 13 Byte, Bytes 13 … 15 = 0; liefert L = 102 */
/* Bündelung je Kode der Steuerworte (N14): kode = NGM_KODE_T2 (Tafel wie ngm_al_schwelle) oder NGM_KODE_T3 ("T3 fest") */
double   ngm_al_schwelle_kode(unsigned kode, unsigned klasse, unsigned al);
unsigned ngm_al_bedarf_kode(unsigned kode, double snr_eff_db, unsigned klasse);
int      ngm_dci_selbsttest_c3(void);                                   /* 0 = Tafeln T3, Ring T3 ⊃ Ring T2, Nullblock ungültig */

/* ------------------------------------------------------------------------------------------------ C4 (C4-Naht §2.3, §2.4, §9) */
uint32_t ngm_gw_pack(const ngm_gw *g);                    /* -> 20 Nutzbit (Naht §2.3); ta außerhalb −4 … +3 begrenzt */
void     ngm_gw_unpack(uint32_t n, ngm_gw *g);
uint16_t ngm_gruppe_kennung(unsigned g);                  /* 0xFFF0 + g; 0 bei g >= NGM_GRUPPEN */
int      ngm_sond_faellig(unsigned k_bs, unsigned periode, unsigned versatz);   /* 1 = sondieren; periode keine Zweierpotenz
                                                           * 1 … 64 oder versatz >= periode: 0 */

#endif
