/* m2_tap.c - TAP-Ersatz des Prüfstands M2 (ersetzt H/mac/tap_dev.c im Kompilat, gleiche Schnittstelle H/mac/tap_dev.h)
 *
 * Die MAC wird im Prüfstand wie im Programm hnap_pl mit MAC_ENABLE_TAP_DEV übersetzt (fpga_ng/sw/Makefile): mac_bs_init
 * und mac_ue_init rufen tap_init("tap0"), jeder fertig zusammengesetzte Rahmen geht an tap_send. Hier gibt es kein
 * Netzgerät: tap_send reicht den Rahmen an m2_glue.c (glue_tap_rx), das ihn Byte für Byte mit dem gesendeten vergleicht
 * (Zeilen TAPRX der Mitschrift). Die Sendeseite übergibt ihre Rahmen im Scheduler-Haken direkt an mac_bs_add_txdata /
 * mac_ue_add_txdata (m2_glue.c, Aktion tap) - dieselben Aufrufe wie die TAP-Fäden mac_*_tap_rx_th, die es im Prüfstand
 * nicht gibt.
 *
 * Zuordnung: der erste Aufruf von tap_init gehört der BS (glue_init ruft mac_bs_init vor mac_ue_init), der zweite dem UE;
 * vor einem Neustart der Software einer Seite (Aktion neustart, m2_glue.c) legt m2_tap_naechster die Instanz fest.
 */
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "mac/tap_dev.h"
#include "m2_sim.h"

static struct tap_dev_s g_tap[2];
static int g_tap_n;
static int g_tap_fest = -1;

void m2_tap_naechster(int inst) { g_tap_fest = inst & 1; }

tap_dev tap_init(char *tap_name)
{
    if (g_tap_fest >= 0) { g_tap_n = g_tap_fest; g_tap_fest = -1; }
    tap_dev d = &g_tap[g_tap_n & 1];
    memset(d, 0, sizeof *d);
    strncpy(d->tap_name, tap_name, sizeof d->tap_name - 1);
    d->tapfd = 1000 + (g_tap_n & 1);          /* kein Dateideskriptor: Kennung der Instanz */
    d->buffer = malloc(MTU_SIZE);
    g_tap_n++;
    return d;
}

/* wird im Prüfstand nie aufgerufen (keine TAP-Fäden); nur für den Binder */
void tap_receive(tap_dev dev)
{
    dev->bytes_rec = 0;
    sleep(1);
}

void tap_send(tap_dev dev, uint8_t *buffer, unsigned int buflen)
{
    glue_tap_rx(dev->tapfd - 1000, buffer, buflen);
}
