/* fs_shim_check.c - statische Wirtspruefung von sw/pl_fs_shim.c (AP-53 Aufgabe 7, Kriterium K5)
 *
 * Gebunden mit gcc -static gegen das unveraenderte sw/pl_fs_shim.c (-I ref/prefix/include fuer <liquid/liquid.h>),
 * ohne libliquid. pl_fs_is_own und pl_fs_release sind hier Attrappen:
 *   - eigenes Handle  (&eigen): pl_fs_is_own liefert 1 -> der Shim muss pl_fs_release(&eigen) rufen;
 *   - fremdes Handle  (&fremd): pl_fs_is_own liefert 0 -> statisch liefert dlsym(RTLD_NEXT) NULL, der Shim muss
 *     "... ohne liquid-Definition" auf stderr melden (sw/pl_fs_shim.c:36), nichts weiterreichen und zurueckkehren;
 *   - NULL: nichts tun.
 * Ausgabe je Schritt eine Zeile "SCHRITT <name> released=<n> letzter=<eigen|fremd|null|-> calls=<n> forwarded=<n>"
 * auf stdout; Exit 0, wenn das Programm bis zum Ende laeuft (die Bewertung macht run_ap53.py).
 */
#include <stdio.h>
#include <liquid/liquid.h>

extern unsigned long pl_fs_shim_calls, pl_fs_shim_forwarded;

static int eigen, fremd;
static int released;
static const void *letzter;
static int is_own_calls;

int pl_fs_is_own(const void *q)
{
    is_own_calls++;
    return q == (const void *)&eigen;
}

void pl_fs_release(void *q)
{
    released++;
    letzter = q;
}

static const char *name_of(const void *p)
{
    if (p == (const void *)&eigen) return "eigen";
    if (p == (const void *)&fremd) return "fremd";
    return p ? "?" : "-";
}

static void schritt(const char *n)
{
    printf("SCHRITT %s released=%d letzter=%s calls=%lu forwarded=%lu is_own=%d\n", n, released, name_of(letzter),
           pl_fs_shim_calls, pl_fs_shim_forwarded, is_own_calls);
    fflush(stdout);
}

int main(void)
{
    schritt("start");
    ofdmframesync_destroy((ofdmframesync)(void *)&eigen);
    schritt("eigen");
    ofdmframesync_destroy((ofdmframesync)(void *)&fremd);
    schritt("fremd");
    ofdmframesync_destroy((ofdmframesync)(void *)&fremd);
    schritt("fremd2");
    ofdmframesync_destroy(NULL);
    schritt("null");
    printf("ENDE\n");
    return 0;
}
