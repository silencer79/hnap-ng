/* hdr_test.c - prueft sw/hnap_regs.h (AP-31): zerlegt einen RXQ-Wortstrom mit den Makros des
 * Headers und gibt die Nutzdaten im Format der Referenzvektoren aus ("# len=N", dann ein Byte
 * je Zeile). Der Aufrufer vergleicht das mit ref/vectors/dl_mix/r4_dec_bytes.txt.
 * Aufruf: hdr_test <rxq_dump.txt> <npakete> <ausgabe.txt>   Exit 0 = Strom formal in Ordnung */
#include <stdio.h>
#include <stdlib.h>
#include "hnap_regs.h"

#define MAXW 8192

int main(int argc, char **argv)
{
    static uint32_t w[MAXW];
    /* NG: die 0xA5-Pakete der Vektoren tragen HNAP-Laengen (MCS 0..6); HNAP_TBS_BYTES_INIT hat jetzt die 15 Stufen */
    static const unsigned tbs[7] = { 62, 93, 125, 187, 188, 282, 251 };
    static const unsigned tbs_ng[] = HNAP_TBS_BYTES_INIT;
    unsigned n = 0, pos = 0, pk = 0, npk;
    FILE *f, *o;

    if (argc != 4)
        return 2;
    npk = (unsigned)atoi(argv[2]);
    f = fopen(argv[1], "r");
    o = fopen(argv[3], "w");
    if (!f || !o)
        return 2;
    while (n < MAXW && fscanf(f, "%x", &w[n]) == 1)
        n++;
    fclose(f);
    while (pk < npk) {
        uint32_t w0, len, i, nw;
        if (pos + HNAP_RXQ_HEADER_WORDS > n)
            return 3;
        w0 = w[pos];
        if (HNAP_FLD_GET(w0, HNAP_RXQ_W0_MAGIC) != HNAP_RXQ_MAGIC)
            return 4;
        len = HNAP_FLD_GET(w0, HNAP_RXQ_W0_LEN);
        nw = HNAP_RXQ_HEADER_WORDS + HNAP_RXQ_PAYLOAD_WORDS(len);
        if (pos + nw > n)
            return 5;
        if (HNAP_FLD_GET(w[pos + 1], HNAP_RXQ_W1_KIND) != HNAP_RXQ_KIND_BYTES)
            return 6;
        /* Datenpakete der Vektoren haben die Transportblockgroesse ihrer MCS */
        if (HNAP_FLD_GET(w0, HNAP_RXQ_W0_TYPE) <= HNAP_RXQ_TYPE_DL_BROADCAST &&
            tbs[HNAP_FLD_GET(w0, HNAP_RXQ_W0_MCS)] != len)
            return 7;
        fprintf(o, "# len=%u\n", (unsigned)len);
        for (i = 0; i < len; i++)
            fprintf(o, "%02x\n", (unsigned)HNAP_RXQ_PAYLOAD_BYTE(&w[pos], i));
        pos += nw;
        pk++;
    }
    fclose(o);
    /* Offsets, die die Andockschicht direkt benutzt */
    if (HNAP_REG_ID != 0x000u || HNAP_ID_RESET != 0x484E4150u || HNAP_REG_RXQ_DATA != 0x0C8u ||
        HNAP_TXMEM_OFFSET(1, 3) != 0x02E00u || HNAP_WIN_TXRING_OFFSET != 0x18000u)
        return 8;
    /* NG: Felder der neuen Karte, wie sie die Software benutzt (sw/phy_pl.h, pl_common.c) */
    if (sizeof tbs_ng / sizeof tbs_ng[0] != 15u || HNAP_TBS_COUNT != 15u || tbs_ng[0] != 26u || tbs_ng[14] != 433u)
        return 9;
    if (HNAP_REG_NG_CFG != 0x150u || HNAP_NG_CFG_BC_STUFE_MASK != 0x0000000Fu || HNAP_NG_CFG_WIN_EN_MASK != 0x00000100u ||
        HNAP_NG_CFG_TXLP_EN_MASK != 0x00000200u || HNAP_VERSION_RESET != 0x00060000u ||   /* C1: war 0x00020000; C2: war 0x00030000; C3: war 0x00040000; C4: war 0x00050000 */
        HNAP_FEATURES_NG_MASK != 0x00000020u || HNAP_FEATURES_TRACE_MASK != 0x00000040u ||
        HNAP_REG_UE_RA != 0x084u || HNAP_UE_RA_RING_L_MASK != 0x0000007Fu)   /* C3 Stufe 3: UE_ID, USERTAB entfallen */
        return 10;
    /* TX_DESC-Byte {valid, stufe[3:0], rv[1:0], 0}: Stufe 14, rv 3 im Slot 0 = 0xF6; Slot 3 um 24 bit versetzt */
    if ((HNAP_TX_DESC0_VALID0_MASK | HNAP_FLD_PREP(HNAP_TX_DESC0_STUFE0, 14u) | HNAP_FLD_PREP(HNAP_TX_DESC0_RV0, 3u)) != 0xF6u ||
        HNAP_TX_DESC1_VALID3_MASK != 0x80000000u || HNAP_TX_DESC1_STUFE3_MASK != 0x78000000u ||
        HNAP_TX_DESC1_RV3_MASK != 0x06000000u)
        return 11;
    /* RXQ-Kopf der NG-Datenpakete: 0xA6, 5 Kopfworte, Feldlagen W0/W1 */
    if (HNAP_RXQ_NG_MAGIC != 0xA6u || HNAP_RXQ_NG_HEADER_WORDS != 5u ||
        HNAP_FLD_GET(0xA6412ABCu, HNAP_RXQ_NG_W0_TYPE) != 4u || HNAP_FLD_GET(0xA6412ABCu, HNAP_RXQ_NG_W0_STUFE) != 2u ||
        HNAP_FLD_GET(0xA6412ABCu, HNAP_RXQ_NG_W0_LEN) != 0xABCu || HNAP_FLD_GET(0x00000100u, HNAP_RXQ_NG_W1_CRC_OK) != 1u ||
        HNAP_FLD_GET(0x0000003Fu, HNAP_RXQ_NG_W1_DURCHLAEUFE) != 63u)
        return 12;
    /* C1: neue Register, Felder und das Kopfwort W5 der Pakete 0xA7 (ng/fpga/c1_naht.md §7; Magic 0xA7 und die
     * Kopflänge 6 gibt der Generator seit C3.5 als HNAP_RXQ_C_* aus, Prüfung unten bei return 24) */
    if (HNAP_NG_CFG_SW_EN_MASK != 0x00000010u || HNAP_FEATURES_SW_MASK != 0x00000080u ||
        HNAP_REG_CNT_SW_TREFFER != 0x180u || HNAP_REG_CNT_SW_LEER != 0x184u || HNAP_REG_CNT_VERLOREN_FENSTER != 0x188u ||
        HNAP_REG_CNT_VERLOREN_STAU != 0x18Cu || HNAP_REG_CNT_VERLOREN_AUFTRAG != 0x190u ||
        HNAP_REG_CNT_VERLOREN_DEKODER != 0x194u)
        return 13;
    if (HNAP_REG_RX_DESC0_LO != 0x1A0u || HNAP_REG_RX_DESC0_HI != 0x1A4u || HNAP_REG_RX_DESC1_LO != 0x1A8u ||
        HNAP_REG_RX_DESC1_HI != 0x1ACu || HNAP_RX_DESC0_LO_RESET != 0xF000F000u || HNAP_RX_DESC1_HI_RESET != 0xF000F000u ||
        HNAP_RX_DESC0_LO_STUFE0_MASK != 0x0000F000u || HNAP_RX_DESC0_LO_STUFE1_MASK != 0xF0000000u)
        return 14;
    if (HNAP_REG_SW_TAB0 != 0x1B0u || HNAP_REG_SW_TAB1 != 0x1B4u || HNAP_SW_TAB0_VALID0_MASK != 0x00000008u ||
        HNAP_SW_TAB0_VALID1_MASK != 0x00000080u || HNAP_SW_TAB0_VALID2_MASK != 0x00000800u ||
        HNAP_SW_TAB0_RING_L_MASK != 0x007F0000u)
        return 15;
    if (HNAP_REG_NG_UE_ID != 0x1E4u || HNAP_NG_UE_ID_EK_MASK != 0x0000FFFFu || HNAP_NG_UE_ID_ASSOCIATED_MASK != 0x00010000u ||
        HNAP_NG_UE_ID_BC_MASK != 0x00020000u || HNAP_REG_NG_KTX != 0x1E8u || HNAP_REG_NG_KTX_ST != 0x1ECu ||
        HNAP_NG_KTX_ST_CLR_MASK != 0x00000100u)
        return 16;
    /* W5 = {kennung, prozess, neu, sendungen, platz, verloren, 0, maske}: 0x1234B2D5 -> 0x1234, 5, 1, 0, 5, 5, 5 */
    if (HNAP_RXQ_TYPE_SW != 10u || HNAP_FLD_GET(0x1234B2D5u, HNAP_RXQ_NG_W5_KENNUNG) != 0x1234u ||
        HNAP_FLD_GET(0x1234B2D5u, HNAP_RXQ_NG_W5_PROZESS) != 5u || HNAP_FLD_GET(0x1234B2D5u, HNAP_RXQ_NG_W5_NEU) != 1u ||
        HNAP_FLD_GET(0x1234B2D5u, HNAP_RXQ_NG_W5_SENDUNGEN) != 0u || HNAP_FLD_GET(0x1234B2D5u, HNAP_RXQ_NG_W5_PLATZ) != 5u ||
        HNAP_FLD_GET(0x1234B2D5u, HNAP_RXQ_NG_W5_VERLOREN) != 5u || HNAP_FLD_GET(0x1234B2D5u, HNAP_RXQ_NG_W5_MASKE) != 5u)
        return 17;
    /* C2: neue Register und Felder (ng/fpga/c2_naht.md §6, §11 Nr. 2-4, 8); Typ 8 TON unter rxq.types */
    if (HNAP_FEATURES_TON_HARQ_MASK != 0x00000100u || HNAP_REG_CNT_TON != 0x198u || HNAP_REG_CNT_HARQ_KOMB != 0x19Cu ||
        HNAP_RXQ_TYPE_TON != 8u ||
        (HNAP_NG_CFG_BC_STUFE_MASK & 2u) + HNAP_NG_CFG_WIN_EN_MASK + HNAP_NG_CFG_TXLP_EN_MASK + HNAP_NG_CFG_SW_EN_MASK +
        HNAP_NG_CFG_HARQ_EN_MASK + HNAP_NG_CFG_TON_EN_MASK != 0x372u)
        return 18;
    /* UE_TON = 0x0000_1603 (Art E, SR-Ton 22, sr, sr_t1) und gelesen [23:16] = 0x51, [24] = 1 (Naht §11 Nr. 4) */
    if (HNAP_REG_UE_TON != 0x1E0u || HNAP_UE_TON_RESET != 0u ||
        (HNAP_FLD_PREP(HNAP_UE_TON_SR, 1u) | HNAP_FLD_PREP(HNAP_UE_TON_SR_T1, 1u) | HNAP_FLD_PREP(HNAP_UE_TON_QART, 0u) |
         HNAP_FLD_PREP(HNAP_UE_TON_SRTON, 22u)) != 0x00001603u ||
        HNAP_FLD_PREP(HNAP_UE_TON_QART, 1u) != 0x10u ||
        HNAP_FLD_GET(0x01511603u, HNAP_UE_TON_T2_Q) != 0x51u || HNAP_FLD_GET(0x01511603u, HNAP_UE_TON_T2_SR) != 1u ||
        HNAP_UE_TON_T1_Q_MASK != 0x1E000000u || HNAP_UE_TON_T1_SR_MASK != 0x20000000u)
        return 19;
    /* NG_TON Reset 0x003C_2480 = c16 128, xn 36, xm 60 (Vorgabe nach C2.2); NG_HARQ ndi 0x08, bekannt 0x1C, gilt 0x1C (Naht §11 Nr. 2) */
    if (HNAP_REG_NG_TON != 0x1F0u || HNAP_NG_TON_RESET != 0x003C2480u ||
        HNAP_FLD_GET(HNAP_NG_TON_RESET, HNAP_NG_TON_C16) != 128u || HNAP_FLD_GET(HNAP_NG_TON_RESET, HNAP_NG_TON_XN) != 36u ||
        HNAP_FLD_GET(HNAP_NG_TON_RESET, HNAP_NG_TON_XM) != 60u || HNAP_REG_NG_HARQ != 0x1F4u ||
        HNAP_NG_HARQ_CLR_MASK != 0x80000000u || HNAP_FLD_GET(0x001C1C08u, HNAP_NG_HARQ_NDI) != 0x08u ||
        HNAP_FLD_GET(0x001C1C08u, HNAP_NG_HARQ_BEKANNT) != 0x1Cu || HNAP_FLD_GET(0x001C1C08u, HNAP_NG_HARQ_GILT) != 0x1Cu)
        return 20;
    /* C3: neue Register und Felder (ng/fpga/c3_naht.md §9, §15 Nr. 5): FEATURES[10], SYNC_CFO_ROH, NG_SYNC nach Reset
     * 0x0001_0410 = halt 16, fenster 4, ra_vorw 1, Schreibmaske 0x8001_3F1F */
    if (HNAP_FEATURES_C3_MASK != 0x00000400u || HNAP_REG_SYNC_CFO_ROH != 0x148u || HNAP_SYNC_CFO_ROH_RESET != 0u ||
        HNAP_REG_NG_SYNC != 0x154u || HNAP_NG_SYNC_RESET != 0x00010410u ||
        HNAP_FLD_GET(HNAP_NG_SYNC_RESET, HNAP_NG_SYNC_HALT) != 16u ||
        HNAP_FLD_GET(HNAP_NG_SYNC_RESET, HNAP_NG_SYNC_FENSTER) != 4u ||
        HNAP_FLD_GET(HNAP_NG_SYNC_RESET, HNAP_NG_SYNC_RA_VORW) != 1u || HNAP_NG_SYNC_NEU_MASK != 0x80000000u ||
        (HNAP_NG_SYNC_HALT_MASK | HNAP_NG_SYNC_FENSTER_MASK | HNAP_NG_SYNC_RA_VORW_MASK | HNAP_NG_SYNC_NEU_MASK) !=
        0x80013F1Fu)
        return 21;
    /* SYNC_ST (Naht §15 Nr. 7): angenommen 0x01000140 = letzte 001, dt +1, zustand 2, frei 0; verworfen 0x02270141 =
     * letzte 010, dt_abgel 39, frei 1; Zähler 0x15C … 0x16C */
    if (HNAP_REG_SYNC_ST != 0x158u || HNAP_FLD_GET(0x01000140u, HNAP_SYNC_ST_LETZTE) != 1u ||
        HNAP_FLD_GET(0x01000140u, HNAP_SYNC_ST_DT) != 1u || HNAP_FLD_GET(0x01000140u, HNAP_SYNC_ST_ZUSTAND) != 2u ||
        HNAP_FLD_GET(0x01000140u, HNAP_SYNC_ST_FREI) != 0u || HNAP_FLD_GET(0x02270141u, HNAP_SYNC_ST_LETZTE) != 2u ||
        HNAP_FLD_GET(0x02270141u, HNAP_SYNC_ST_DT_ABGEL) != 39u || HNAP_FLD_GET(0x02270141u, HNAP_SYNC_ST_FREI) != 1u ||
        HNAP_REG_CNT_SYNC_FREI != 0x15Cu || HNAP_REG_CNT_SYNC_ABGEL != 0x160u || HNAP_REG_CNT_SYNC_VERLUST != 0x164u ||
        HNAP_REG_CNT_SYNC_DET != 0x168u || HNAP_REG_CNT_SYNC_S1FEHL != 0x16Cu)
        return 22;
    /* SW_TAB0 mit AL3-Wort und Systemblock = 0xC06C100C (sb_l 192, ring_l 108, sb_valid, Eintrag 0 valid, kand 4);
     * NG_UE_ID = 0x0005_1234 (ek 0x1234, associated, sb_lesen); Register 0x084 der Anfrage = 0x0001_0066 */
    if ((HNAP_FLD_PREP(HNAP_SW_TAB0_SB_L, 192u) | HNAP_SW_TAB0_SB_VALID_MASK | HNAP_FLD_PREP(HNAP_SW_TAB0_RING_L, 108u) |
         HNAP_SW_TAB0_VALID0_MASK | HNAP_FLD_PREP(HNAP_SW_TAB0_KAND0, 4u)) != 0xC06C100Cu ||
        HNAP_SW_TAB1_SB_VALID_MASK != 0x00001000u || HNAP_SW_TAB1_SB_L_MASK != 0xFF000000u ||
        (HNAP_FLD_PREP(HNAP_NG_UE_ID_EK, 0x1234u) | HNAP_NG_UE_ID_ASSOCIATED_MASK | HNAP_NG_UE_ID_SB_LESEN_MASK) !=
        0x00051234u ||
        (HNAP_UE_RA_SEND_MASK | HNAP_FLD_PREP(HNAP_UE_RA_RING_L, 102u)) != 0x00010066u)   /* C3 Stufe 3: UE_RA */
        return 23;
    /* Pakete 0xA7 (Naht §10 Nr. 2, 3, §15 Nr. 2, 3, 6): W0 von Typ 11 = 0xA7B00008, von Typ 12 = 0xA7C00005; W5 von
     * Typ 12 mit rach_timing 14 = 0x000E0000; Abschnitt rxq_c (Magic, Kopflänge wie sw/phy_pl.h:313-314) */
    if (HNAP_RXQ_TYPE_SB != 11u || HNAP_RXQ_TYPE_RA != 12u || HNAP_RXQ_C_MAGIC != 0xA7u || HNAP_RXQ_C_HEADER_WORDS != 6u ||
        HNAP_RXQ_C_TYPE_SB != 11u || HNAP_RXQ_C_TYPE_RA != 12u || HNAP_RXQ_C_TYPE_TON != 8u || HNAP_RXQ_C_TYPE_SW != 10u ||
        HNAP_RXQ_C_VERLOREN_NICHT_HOERBAR != 5u || HNAP_RXQ_C_SB_BYTES != 8u || HNAP_RXQ_C_RA_BYTES != 5u ||
        HNAP_RXQ_C_TON_BYTES != 52u || HNAP_RXQ_C_TREFFER_BYTES != 8u ||
        HNAP_FLD_GET(0xA7B00008u, HNAP_RXQ_C_W0_MAGIC) != HNAP_RXQ_C_MAGIC ||
        HNAP_FLD_GET(0xA7B00008u, HNAP_RXQ_C_W0_TYPE) != HNAP_RXQ_C_TYPE_SB ||
        HNAP_FLD_GET(0xA7B00008u, HNAP_RXQ_C_W0_LEN) != HNAP_RXQ_C_SB_BYTES ||
        HNAP_FLD_GET(0xA7C00005u, HNAP_RXQ_C_W0_TYPE) != HNAP_RXQ_C_TYPE_RA ||
        HNAP_FLD_GET(0xA7C00005u, HNAP_RXQ_C_W0_LEN) != HNAP_RXQ_C_RA_BYTES ||
        HNAP_FLD_GET(0x000E0000u, HNAP_RXQ_C_W5_RA_RACH_TIMING) != 14u ||
        HNAP_FLD_GET(0x000E0050u, HNAP_RXQ_C_W5_VERLOREN) != 5u ||
        HNAP_RXQ_C_TON_PEGEL_BYTE != 6u || HNAP_RXQ_C_TREFFER_KAND_WORT != 1u)
        return 24;
    /* C4 (ng/fpga/c4_naht.md §6, §7 Nr. 4): FEATURES[9], neue Register und Felder; NG_STELL_AB für frame 0x1234, sf 5,
     * scharf = 0x800091A5; RX_SOND mit Nutzer 3 in Parität 1 = 0x00008300; NG_UE_ID mit gruppe 13, g_gilt = 0x01D00000 */
    if (HNAP_FEATURES_STELL_MASK != 0x00000200u || HNAP_REG_CNT_SOND != 0x0F0u || HNAP_REG_CNT_KTX_NEU != 0x0F4u ||
        HNAP_REG_NG_KTX_CFG != 0x14Cu || HNAP_NG_KTX_CFG_RESET != 0x00000020u ||
        HNAP_FLD_GET(HNAP_NG_KTX_CFG_RESET, HNAP_NG_KTX_CFG_SH_MAX) != 2u ||
        HNAP_NG_KTX_CFG_TAU_SPRUNG_MASK != 0x00000F00u || HNAP_REG_NG_TA != 0x170u || HNAP_NG_TA_IST_MASK != 0xFFFF0000u ||
        HNAP_REG_NG_PEGEL != 0x174u || HNAP_NG_PEGEL_IST_MASK != 0x007F0000u || HNAP_REG_NG_STELL_AB != 0x17Cu ||
        (HNAP_NG_STELL_AB_SCHARF_MASK | HNAP_FLD_PREP(HNAP_NG_STELL_AB_FRAME, 0x1234u) |
         HNAP_FLD_PREP(HNAP_NG_STELL_AB_SF, 5u)) != 0x800091A5u || HNAP_NG_STELL_AB_WIRKSAM_MASK != 0x40000000u ||
        HNAP_REG_NG_MITTEL_LO != 0x1B8u || HNAP_REG_NG_MITTEL_HI != 0x1BCu || HNAP_REG_RX_SOND != 0x1C0u ||
        (HNAP_RX_SOND_VALID1_MASK | HNAP_FLD_PREP(HNAP_RX_SOND_NUTZER1, 3u)) != 0x00008300u ||
        HNAP_UE_TON_SOND_MASK != 0x00000004u || HNAP_UE_TON_SOND_ST_MASK != 0x40000000u ||
        (HNAP_FLD_PREP(HNAP_NG_UE_ID_GRUPPE, 13u) | HNAP_NG_UE_ID_G_GILT_MASK) != 0x01D00000u ||
        HNAP_NG_KTX_ST_M_MASK != 0x000000F0u || HNAP_NG_KTX_ST_HG_NEU_MASK != 0x00000200u ||
        HNAP_NG_KTX_ST_ALLE_MASK != 0x00000400u || HNAP_NG_KTX_ST_IDX_MASK != 0x003F0000u ||
        HNAP_NG_KTX_ST_IDX_AKT_MASK != 0x0FC00000u)
        return 25;
    return 0;
}
