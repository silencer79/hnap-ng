/* tbs_check.c - ARCH §9 Zeile "MAC ruft get_tbs_size": Konstantentabelle der Andockschicht (sw/pl_tbs.c,
 * hier umbenannt uebersetzt) gegen die unveraenderte Rechnung von H/phy/phy_common.c:120-134. Ausgabe je MCS. */
#include <stdio.h>
#include "phy/phy_common.h"
#include "phy/phy_config.h"
int pl_get_tbs_size(PhyCommon phy, uint mcs);
int pl_get_ulctrl_slot_size(PhyCommon phy);
int main(void)
{
    phy_config_default_64();
    PhyCommon c = phy_common_init();
    int bad = 0;
    for (uint m = 0; m < NUM_MCS_SCHEMES; m++) {
        int r = get_tbs_size(c, m), p = pl_get_tbs_size(NULL, m);
        printf("TBS mcs=%u ref=%d pl=%d %s\n", m, r, p, r == p ? "ok" : "FALSCH");
        bad += (r != p);
    }
    int r = get_ulctrl_slot_size(c), p = pl_get_ulctrl_slot_size(NULL);
    printf("ULCTRL ref=%d pl=%d %s\n", r, p, r == p ? "ok" : "FALSCH");
    bad += (r != p);
    printf("RESULT %s\n", bad ? "FAIL" : "PASS");
    return bad ? 1 : 0;
}
