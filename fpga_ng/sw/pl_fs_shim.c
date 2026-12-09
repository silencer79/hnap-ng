/* pl_fs_shim.c - eigenes ofdmframesync_destroy: Nutzer entfernen ohne MAC-Patch (ARCH §9, PLAN §6 [Review])
 *
 * Die unveraenderte MAC ruft beim Entfernen eines Nutzers ofdmframesync_destroy(ue->fs)
 * (H/mac/mac_bs.c:46-55, 406-414). In der PL-Variante ist ue->fs ein Handle der Andockschicht (phy_pl_bs.c);
 * diese Definition faengt den Aufruf ab und setzt CTX_CMD "loeschen" und USERTAB.valid = 0 ab.
 *
 * Link-Reihenfolge (von tb/ap50 fuer beide Faelle geprueft):
 *   - libliquid.so: die Definition im Programm verdraengt die der Bibliothek (Symbol-Interposition); fremde
 *     Objekte (z. B. die einer mitgelinkten Referenz-PHY) reicht die Funktion ueber dlsym(RTLD_NEXT) weiter.
 *   - libliquid.a: das Archivmitglied ofdmframesync.o wird nicht gebunden, solange das PS-Programm sonst nichts
 *     daraus braucht (die PL-Variante erzeugt keine ofdmframesync-Objekte); dann gibt es kein Weiterreichen
 *     und kein Doppel-Symbol. Braucht ein Programm beides statisch, ist der Rueckfall der MAC-Patch
 *     (sw/patch/mac_bs_ctxidx.patch, ohne diese Datei bauen).
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <liquid/liquid.h>

int  pl_fs_is_own(const void *q);
void pl_fs_release(void *q);

unsigned long pl_fs_shim_calls, pl_fs_shim_forwarded;

void ofdmframesync_destroy(ofdmframesync q)
{
    pl_fs_shim_calls++;
    if (q && pl_fs_is_own(q)) {
        pl_fs_release(q);
        return;
    }
    if (!q) return;
    static void (*real)(ofdmframesync) = NULL;
    if (!real) real = (void (*)(ofdmframesync))dlsym(RTLD_NEXT, "ofdmframesync_destroy");
    if (real) { pl_fs_shim_forwarded++; real(q); }
    else fprintf(stderr, "[PL] ofdmframesync_destroy: fremdes Objekt %p ohne liquid-Definition\n", (void *)q);
}
