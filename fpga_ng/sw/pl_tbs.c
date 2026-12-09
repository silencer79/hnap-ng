/* pl_tbs.c - get_tbs_size/get_ulctrl_slot_size ohne liquid-Modem/FEC (ARCH §9, Zeile "MAC ruft get_tbs_size")
 *            und Index-Tafel MAC-Index -> Stufe von HNAP-NG Stufe A (ng/fpga/einbau_plan.md §1.6, §1.7)
 *
 * Die MAC ruft get_tbs_size(mac->phy->common, mcs) (H/mac/mac_bs.c:371,546,618, H/mac/mac_ue.c:184) und
 * get_ulctrl_slot_size (H/mac/mac_ue.c:266). Der Wert "mcs" der unveränderten MAC ist hier ein INDEX 0 ... 14 in die
 * Index-Tafel; an die PL (TX_DESC.stufe, USERTAB.ul_stufe, UE_ID.stufe_dl) geht immer die STUFE.
 *
 * Index-Tafel: Index 0 -> Stufe 2, 1 -> 0, 2 -> 1, n >= 3 -> n. Grund: die MAC nimmt Index 0 für Broadcast
 * (H/mac/mac_bs.c:546,556) und für jeden neuen Nutzer (:36-37), und eine Nachricht von MTU-Größe muss in höchstens 32
 * Fragmente passen (fragNr 5 bit, H/mac/mac_fragmentation.c:25; Kopf + CRC 5 Byte, H/mac/mac_bs.c:618; MTU 1550,
 * H/mac/mac_config.h:39-41): 32·(TBS − 5) = 672 / 1216 / 1920 Byte für Stufe 0 / 1 / 2. Stufe 2 (QPSK 1/2, 65 Byte,
 * mehr als die bisherigen 62) ist die kleinste, die ohne kleinere TAP-MTU auskommt; Stufe 0 / 1 nur mit TAP-MTU
 * <= 658 / 1202 (hnap_pl warnt). NG_CFG.bc_stufe ist pl_ng_stufe(0) (pl_ng_cfg_default), damit der Broadcast der BS
 * (Index 0) und der Broadcast-Empfang des UE (bc_stufe) dieselbe Stufe haben.
 *
 * Paketgrößen: k in Bit je Stufe inkl. CRC16 aus ng/sim/stufen.py (groessen(): E = 520·Qm, k = floor(Rate·E/8)·8),
 * alle ganze Bytes. Dieselben Werte stehen als Bytes in ng/rtl/ng_regs.yaml (txmem.tbs_bytes -> HNAP_TBS_BYTES_INIT);
 * pl_ng_tafel_pruefen() vergleicht beim Start (pl_init_common).
 *
 * Kosimulation mit der unveränderten Referenz im selben Programm: diese Datei entfällt dort (phy_common.c liefert
 * get_tbs_size), pl_common_alloc kommt dann aus der Testbench - die NG-Funktionen pl_ng_* müssen dann mitgebunden
 * werden (Prüfstand ap50-NG).
 */
#include "phy_pl.h"

#include <stdlib.h>

/*                                           QPSK 1/5  1/3  1/2  2/3  3/4  16QAM 1/2  2/3   3/4   5/6 */
static const int TBS_BITS[PL_NG_STUFEN] = {      208, 344, 520, 688, 776,      1040, 1384, 1560, 1728,
/*                                          64QAM 2/3   3/4   5/6  256QAM 2/3   3/4   5/6 */
                                                 2080, 2336, 2600,       2768, 3120, 3464 };
_Static_assert(sizeof TBS_BITS / sizeof TBS_BITS[0] == 15, "15 Stufen (ng/sim/stufen.py)");

static const uint8_t STUFE_VON_INDEX[PL_NG_STUFEN] = { 2, 0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14 };

unsigned pl_ng_stufe(unsigned idx)
{
    return (idx < PL_NG_STUFEN) ? STUFE_VON_INDEX[idx] : PL_NG_KEINE;
}

unsigned pl_ng_index(unsigned stufe)
{
    for (unsigned i = 0; i < PL_NG_STUFEN; i++)
        if (STUFE_VON_INDEX[i] == stufe) return i;
    return PL_NG_KEINE;
}

unsigned pl_ng_tbs_bytes(unsigned stufe)
{
    return (stufe < PL_NG_STUFEN) ? (unsigned)TBS_BITS[stufe] / 8u : 0u;
}

int pl_ng_tafel_pruefen(void)
{
    static const unsigned YAML[] = HNAP_TBS_BYTES_INIT;
    int ndiff = 0;
    if (sizeof YAML / sizeof YAML[0] != PL_NG_STUFEN) return -1;
    for (unsigned s = 0; s < PL_NG_STUFEN; s++) {
        if (TBS_BITS[s] % 8 != 0 || (unsigned)TBS_BITS[s] / 8u != YAML[s]) ndiff++;
        if (pl_ng_stufe(pl_ng_index(s)) != s) ndiff++;          /* Tafel ist eine Vertauschung von 0 ... 14 */
    }
    return ndiff;
}

int get_tbs_size(PhyCommon phy, uint mcs)
{
    (void)phy;
    unsigned st = pl_ng_stufe(mcs);
    return (st < PL_NG_STUFEN) ? TBS_BITS[st] : 0;
}

int get_ulctrl_slot_size(PhyCommon phy)
{
    (void)phy;
    return 8 * 3;
}

PhyCommon pl_common_alloc(void)
{
    return calloc(1, sizeof(PhyCommon_s));
}
