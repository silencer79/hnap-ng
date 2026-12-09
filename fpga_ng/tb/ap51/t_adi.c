/* t_adi.c - Pruefprogramm T1-T3 (tb/ap51): hnap_adi_setup / hnap_adi_dump gegen ein Registermodell
 *
 *   t_adi <07_PS_PL_CONTRACT.md> <zeile_von> <zeile_bis> <fall>
 *     fall: soll | T1 | T1basis | T1dump | T2:<k> (k = 1..11) | T2paare | T3a | T3b | T3c
 *
 * Die Sollfolge liest das Programm selbst aus der TETRA-Tabelle (TV2/docs/spec/07_PS_PL_CONTRACT.md:1967-1979):
 * jede Tabellenzeile mit einem Schreibwert ungleich '—', in Tabellenreihenfolge, Unterstriche entfernt. Sie stammt
 * damit nicht aus dem Pruefling (sw/tools/hnap_tools.c).
 * Registermodell: Ruecklesen liefert den zuletzt geschriebenen Wert, Ruecksetzwert 0, jeder Zugriff wird
 * aufgezeichnet; fuer T2/T3 liefert es an gewaehlten Positionen beim Lesen einen falschen Wert.
 * Ausgabe: eine JSON-Zeile mit den Messwerten. Exit 0 = Fall erfuellt, 1 = nicht erfuellt, 2 = Aufruf/Quelle.
 */
#define _GNU_SOURCE
#include "hnap_tools.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TV2_ADI_BASE 0x79020000u    /* TV2 07:1955 "Basis 0x7902_0000, Laenge 64 KiB" */
#define TV2_ADI_SIZE 0x00010000u
#define DAC_SYNC_OFF 0x4044u        /* ARCHITEKTUR.md:312 (0x79024044 Bit 0) */
#define FALSCH_XOR   0x5A000000u    /* falscher Ruecklesewert = gespeichert ^ FALSCH_XOR */
#define MAXSOLL      32
#define MAXLOG       256

/* ---------------------------------------------------------------- Sollfolge aus der TETRA-Tabelle */
static uint32_t soll_off[MAXSOLL], soll_val[MAXSOLL];
static int nsoll, nzeilen;

static char *trim(char *s)
{
    while (*s == ' ' || *s == '\t') s++;
    char *e = s + strlen(s);
    while (e > s && (e[-1] == ' ' || e[-1] == '\t' || e[-1] == '\n' || e[-1] == '\r')) *--e = '\0';
    return s;
}

/* "`0x0000_0003`" -> 3; -1 bei Formfehler */
static int hexwert(char *s, uint32_t *v)
{
    char buf[64];
    size_t n = strlen(s), k = 0;
    if (n < 4 || s[0] != '`' || s[n - 1] != '`') return -1;
    for (size_t i = 1; i + 1 < n && k + 1 < sizeof buf; i++)
        if (s[i] != '_') buf[k++] = s[i];
    buf[k] = '\0';
    if (strncmp(buf, "0x", 2) || !buf[2]) return -1;
    char *e;
    unsigned long long x = strtoull(buf + 2, &e, 16);
    if (*e || x > 0xFFFFFFFFull) return -1;
    *v = (uint32_t)x;
    return 0;
}

static int lies_soll(const char *pfad, int von, int bis)
{
    FILE *f = fopen(pfad, "r");
    if (!f) { perror(pfad); return -1; }
    char *zeile = NULL;
    size_t cap = 0;
    int nr = 0;
    nsoll = 0;
    nzeilen = 0;
    while (getline(&zeile, &cap, f) >= 0) {
        nr++;
        if (nr < von || nr > bis) continue;
        if (strncmp(zeile, "| `0x", 5)) { fprintf(stderr, "Zeile %d ist keine Registerzeile\n", nr); goto fehler; }
        nzeilen++;
        char *feld[8];
        int nf = 0;
        char *p = zeile + 1;                       /* erstes '|' ueberspringen */
        while (nf < 8) {
            char *q = strchr(p, '|');
            if (!q) break;
            *q = '\0';
            feld[nf++] = trim(p);
            p = q + 1;
        }
        if (nf < 5) { fprintf(stderr, "Zeile %d: %d Spalten\n", nr, nf); goto fehler; }
        uint32_t off, val;
        if (hexwert(feld[0], &off)) { fprintf(stderr, "Zeile %d: Offset '%s'\n", nr, feld[0]); goto fehler; }
        if (!strcmp(feld[3], "\xE2\x80\x94")) continue;          /* '—': nur gelesen */
        if (hexwert(feld[3], &val)) { fprintf(stderr, "Zeile %d: Schreibwert '%s'\n", nr, feld[3]); goto fehler; }
        if (nsoll >= MAXSOLL) goto fehler;
        soll_off[nsoll] = off;
        soll_val[nsoll] = val;
        nsoll++;
    }
    free(zeile);
    fclose(f);
    return 0;
fehler:
    free(zeile);
    fclose(f);
    return -1;
}

/* ---------------------------------------------------------------- Registermodell */
static uint32_t mem[TV2_ADI_SIZE / 4];
static struct { char typ; uint32_t off, val; } logz[MAXLOG];
static unsigned nlog, ausserhalb;
static uint32_t falsch[2];
static int nfalsch;

static void modell_ruecksetzen(void)
{
    memset(mem, 0, sizeof mem);
    nlog = 0;
    ausserhalb = 0;
    nfalsch = 0;
}

static void aufzeichnen(char typ, uint32_t off, uint32_t val)
{
    if (nlog < MAXLOG) { logz[nlog].typ = typ; logz[nlog].off = off; logz[nlog].val = val; }
    nlog++;
}

static uint32_t m_rd(void *ctx, uint32_t off)
{
    (void)ctx;
    if (off >= TV2_ADI_SIZE || (off & 3u)) { ausserhalb++; aufzeichnen('R', off, 0); return 0; }
    uint32_t v = mem[off >> 2];
    for (int i = 0; i < nfalsch; i++)
        if (falsch[i] == off) v ^= FALSCH_XOR;
    aufzeichnen('R', off, v);
    return v;
}

static void m_wr(void *ctx, uint32_t off, uint32_t val)
{
    (void)ctx;
    aufzeichnen('W', off, val);
    if (off >= TV2_ADI_SIZE || (off & 3u)) { ausserhalb++; return; }
    mem[off >> 2] = val;
}

static hnap_adi modell(void)
{
    hnap_adi a;
    memset(&a, 0, sizeof a);
    a.rd = m_rd;
    a.wr = m_wr;
    a.ctx = NULL;
    a.fd = -1;
    return a;
}

/* ---------------------------------------------------------------- Hilfen */
static void log_json(void)
{
    printf("\"zugriffe\":%u,\"ausserhalb\":%u,\"folge\":[", nlog, ausserhalb);
    for (unsigned i = 0; i < nlog && i < MAXLOG; i++)
        printf("%s\"%c 0x%04x 0x%x\"", i ? "," : "", logz[i].typ, (unsigned)logz[i].off, (unsigned)logz[i].val);
    printf("]");
}

static void json_str(const char *k, const char *s)
{
    printf("\"%s\":\"", k);
    for (; *s; s++) {
        if (*s == '\n') printf("\\n");
        else if (*s == '"' || *s == '\\') printf("\\%c", *s);
        else putchar(*s);
    }
    printf("\"");
}

/* die ersten n Zugriffe sind die n Schreibzugriffe der Sollfolge */
static int schreibfolge_ok(void)
{
    if (nlog < (unsigned)nsoll) return 0;
    for (int i = 0; i < nsoll; i++)
        if (logz[i].typ != 'W' || logz[i].off != soll_off[i] || logz[i].val != soll_val[i]) return 0;
    return 1;
}

static int lesefolge_ok(void)
{
    if (nlog < 2u * (unsigned)nsoll) return 0;
    for (int i = 0; i < nsoll; i++)
        if (logz[nsoll + i].typ != 'R' || logz[nsoll + i].off != soll_off[i]) return 0;
    return 1;
}

static int dac_sync_geschrieben(void)
{
    int n = 0;
    for (unsigned i = 0; i < nlog && i < MAXLOG; i++)
        if (logz[i].typ == 'W' && logz[i].off == DAC_SYNC_OFF) n++;
    return n;
}

static int zeile_in_msg(const char *msg, int k)
{
    char z[96];
    snprintf(z, sizeof z, "0x%08x soll 0x%08x ist 0x%08x\n", (unsigned)(TV2_ADI_BASE + soll_off[k]),
             (unsigned)soll_val[k], (unsigned)(soll_val[k] ^ FALSCH_XOR));
    return strstr(msg, z) != NULL;
}

static int zeilen(const char *s)
{
    int n = 0;
    for (; *s; s++) n += (*s == '\n');
    return n;
}

/* ---------------------------------------------------------------- Faelle */
int main(int argc, char **argv)
{
    if (argc != 5) { fprintf(stderr, "t_adi <07.md> <von> <bis> <fall>\n"); return 2; }
    if (lies_soll(argv[1], atoi(argv[2]), atoi(argv[3])) != 0) return 2;
    const char *fall = argv[4];
    char msg[2048];
    int ok = 0;
    hnap_adi a = modell();

    if (!strcmp(fall, "soll")) {
        printf("{\"zeilen\":%d,\"soll\":[", nzeilen);
        for (int i = 0; i < nsoll; i++) printf("%s[%u,%u]", i ? "," : "", (unsigned)soll_off[i], (unsigned)soll_val[i]);
        printf("]}\n");
        return 0;
    }
    if (!strcmp(fall, "T1basis")) {
        ok = HNAP_ADI_BASE == TV2_ADI_BASE && HNAP_ADI_SIZE == TV2_ADI_SIZE;
        printf("{\"HNAP_ADI_BASE\":\"0x%08x\",\"HNAP_ADI_SIZE\":\"0x%08x\"}\n", (unsigned)HNAP_ADI_BASE,
               (unsigned)HNAP_ADI_SIZE);
        return ok ? 0 : 1;
    }
    if (!strcmp(fall, "T1")) {
        modell_ruecksetzen();
        int r = hnap_adi_setup(&a, 0, msg, sizeof msg);
        ok = r == 0 && nsoll == 11 && nlog == 2u * (unsigned)nsoll && ausserhalb == 0 && schreibfolge_ok() &&
             lesefolge_ok() && msg[0] == '\0';
        printf("{\"rueckgabe\":%d,\"nsoll\":%d,\"schreibfolge_ok\":%d,\"lesefolge_ok\":%d,", r, nsoll, schreibfolge_ok(),
               lesefolge_ok());
        json_str("msg", msg);
        printf(",");
        log_json();
        printf("}\n");
        return ok ? 0 : 1;
    }
    if (!strcmp(fall, "T1dump")) {
        /* Messpunkt M2/M2b: genau diese 16 Adressen, nur lesen (KORREKTURPLAN AP-51 Aufgabe 6; docs/11:882) */
        static const uint32_t liste[16] = { 0x0040, 0x0044, 0x005C, 0x0400, 0x0414, 0x0440, 0x0454, 0x0480, 0x04C0,
                                            0x4040, 0x4044, 0x4048, 0x404C, 0x405C, 0x4418, 0x4458 };
        modell_ruecksetzen();
        for (unsigned i = 0; i < 16; i++) mem[liste[i] >> 2] = 0x1000u + i;
        char *buf = NULL;
        size_t blen = 0;
        FILE *o = open_memstream(&buf, &blen);
        if (!o) return 2;
        hnap_adi_dump(&a, o);
        fclose(o);
        ok = nlog == 16 && ausserhalb == 0;
        for (unsigned i = 0; ok && i < 16; i++) {
            char z[48];
            snprintf(z, sizeof z, "0x%04x = 0x%08x\n", (unsigned)liste[i], 0x1000u + i);
            ok = logz[i].typ == 'R' && logz[i].off == liste[i] && strstr(buf, z) != NULL;
        }
        ok = ok && zeilen(buf) == 16 && dac_sync_geschrieben() == 0;
        printf("{");
        json_str("ausgabe", buf);
        printf(",");
        log_json();
        printf("}\n");
        free(buf);
        return ok ? 0 : 1;
    }
    if (!strncmp(fall, "T2:", 3)) {
        int k = atoi(fall + 3);
        if (k < 1 || k > nsoll) return 2;
        modell_ruecksetzen();
        falsch[0] = soll_off[k - 1];
        nfalsch = 1;
        int r = hnap_adi_setup(&a, 0, msg, sizeof msg);
        ok = r == 1 && schreibfolge_ok() && lesefolge_ok() && zeile_in_msg(msg, k - 1) && zeilen(msg) == 1;
        printf("{\"k\":%d,\"adresse\":\"0x%08x\",\"rueckgabe\":%d,\"alle_11_geschrieben\":%d,", k,
               (unsigned)(TV2_ADI_BASE + soll_off[k - 1]), r, schreibfolge_ok());
        json_str("msg", msg);
        printf("}\n");
        return ok ? 0 : 1;
    }
    if (!strcmp(fall, "T2paare")) {
        int paare = 0, schlecht = 0, erstes_i = -1, erstes_j = -1, erstes_r = 0;
        for (int i = 0; i < nsoll; i++)
            for (int j = i + 1; j < nsoll; j++) {
                modell_ruecksetzen();
                falsch[0] = soll_off[i];
                falsch[1] = soll_off[j];
                nfalsch = 2;
                int r = hnap_adi_setup(&a, 0, msg, sizeof msg);
                int g = r == 2 && schreibfolge_ok() && zeile_in_msg(msg, i) && zeile_in_msg(msg, j) && zeilen(msg) == 2;
                paare++;
                if (!g && schlecht++ == 0) { erstes_i = i + 1; erstes_j = j + 1; erstes_r = r; }
            }
        ok = paare == nsoll * (nsoll - 1) / 2 && schlecht == 0;
        printf("{\"paare\":%d,\"abweichend\":%d,\"erstes\":[%d,%d,%d]}\n", paare, schlecht, erstes_i, erstes_j, erstes_r);
        return ok ? 0 : 1;
    }
    if (!strcmp(fall, "T3a")) {
        /* ohne dac_sync: 0x4044 nie geschrieben, im Gutfall und bei jeder einzelnen Abweichung */
        int n4044 = 0;
        modell_ruecksetzen();
        int r0 = hnap_adi_setup(&a, 0, msg, sizeof msg);
        n4044 += dac_sync_geschrieben();
        for (int k = 0; k < nsoll; k++) {
            modell_ruecksetzen();
            falsch[0] = soll_off[k];
            nfalsch = 1;
            (void)hnap_adi_setup(&a, 0, msg, sizeof msg);
            n4044 += dac_sync_geschrieben();
        }
        ok = r0 == 0 && n4044 == 0;
        printf("{\"rueckgabe_gutfall\":%d,\"schreibzugriffe_0x4044\":%d}\n", r0, n4044);
        return ok ? 0 : 1;
    }
    if (!strcmp(fall, "T3b")) {
        /* mit dac_sync im Gutfall: (0x4044, 0x1) ist der letzte Schreibzugriff */
        modell_ruecksetzen();
        int r = hnap_adi_setup(&a, 1, msg, sizeof msg);
        int letzter = -1;
        for (unsigned i = 0; i < nlog && i < MAXLOG; i++)
            if (logz[i].typ == 'W') letzter = (int)i;
        ok = r == 0 && letzter >= 0 && logz[letzter].off == DAC_SYNC_OFF && logz[letzter].val == 1u &&
             dac_sync_geschrieben() == 1 && schreibfolge_ok() && lesefolge_ok();
        printf("{\"rueckgabe\":%d,\"letzter_schreibzugriff\":\"0x%04x 0x%x\",\"index\":%d,", r,
               letzter >= 0 ? (unsigned)logz[letzter].off : 0u, letzter >= 0 ? (unsigned)logz[letzter].val : 0u, letzter);
        json_str("msg", msg);
        printf(",");
        log_json();
        printf("}\n");
        return ok ? 0 : 1;
    }
    if (!strcmp(fall, "T3c")) {
        /* mit dac_sync und einer Abweichung (jede Position): 0x4044 nicht geschrieben */
        int n4044 = 0, rf = 0;
        for (int k = 0; k < nsoll; k++) {
            modell_ruecksetzen();
            falsch[0] = soll_off[k];
            nfalsch = 1;
            int r = hnap_adi_setup(&a, 1, msg, sizeof msg);
            if (r != 1) rf++;
            n4044 += dac_sync_geschrieben();
        }
        ok = n4044 == 0 && rf == 0;
        printf("{\"faelle\":%d,\"schreibzugriffe_0x4044\":%d,\"rueckgabe_ungleich_1\":%d}\n", nsoll, n4044, rf);
        return ok ? 0 : 1;
    }
    fprintf(stderr, "unbekannter Fall %s\n", fall);
    return 2;
}
