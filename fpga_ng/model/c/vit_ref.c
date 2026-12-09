/*
 * vit_ref.c - Viterbi-Referenzprogramm des Golden-Models (AP-M2), ohne liquid/libfec, nur libc.
 *
 * Kern: vit_model aus fpga/scratch/04_verify/v3_liquid.c (D04 §6.5) - skalares Modell der Arithmetik des
 * libfec-Forks in der SSE2-/NEON-Variante (F/viterbi27_sse2.c:142-160, F/viterbi27_neon.c:168-199):
 * 64 Pfadmetriken u8 modulo 256 (Start 63, Zustand 0 = 0), Zweigmetrik (((B0^s0)+(B1^s1)+1)>>1)>>4,
 * Entscheidung (int8)(m0-m1) > 0, Chainback ab Zustand 0 ueber den ganzen Block.
 * Depunktierung r = 3/4 wie L/src/fec/src/fec_conv_punctured.c:232-250 (Matrix [1 1 0; 1 0 1], Luecke = 127).
 * Dieselbe Rechnung steht in model/hnap_fxp/viterbi.py; die Testbench tb/apm2 prueft beide gegeneinander
 * und gegen fec_decode_soft der C-Referenz (r3/r4, b3/b4, Stressvektoren aus AP-H1).
 *
 * Aufrufe:
 *   vit_ref decode <in_soft.txt> <out_bytes.txt>
 *       Vektordatei im Format D09 §8.2 (Kopf "# ... dec_len=N len=L", dann L Softbits dezimal).
 *       N = Nutzbytes; L = 8*(2N+2) -> r = 1/2, L = 8*ceil((8N+6 + (8N+8)/3)/8) -> r = 3/4 (punktiert).
 *       Ausgabe: je Datensatz derselbe Kopf (ohne len) + " len=N" und N Bytes zweistellig hex.
 *   vit_ref gen <nblk> <seed> <ausgabe-verzeichnis>
 *       Stressbloecke fuer AP-17, solange keine Vektoren aus AP-H1 vorliegen: je Blockgroesse (MCS 0..6,
 *       Steuerkanal 3 und 6 Byte) nblk Bloecke Zufallsbytes -> eigener Faltungscodierer (0x6d/0x4f, 6 Tail-
 *       bits, Nullauffuellung) -> Softbits 200/55 + sigma*N(0,1), sigma = 40 + 12*(blk mod 10); jeder
 *       7. Block (blk mod 7 = 3) 5 % Ausloeschungen, jeder 50. reines Rauschen.
 *       Dateien vit_<set>_msg_bytes.txt, vit_<set>_in_soft.txt, vit_<set>_out_bytes.txt (out = dieses Modell).
 *   vit_ref selftest
 *       Codierer gegen die gemessenen Testvektoren aus D04 §6.1/§6.2, Dekoder auf ungestoertem Eingang.
 * Exit-Code 0 = in Ordnung, 1 = Selbsttest fehlgeschlagen, 2 = Aufruf-/Formatfehler.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>

#define MAXN 512                      /* groesster Block: 282 Byte */

static unsigned par8(unsigned x) { x ^= x >> 4; x ^= x >> 2; x ^= x >> 1; return x & 1; }

/* syms: 2*(nbits_data+6) Softbits (depunktiert); out: nbits_data/8 Bytes */
static void vit_model(const unsigned char *syms, unsigned nbits_data, unsigned char *out)
{
    unsigned steps = nbits_data + 6;
    unsigned char old[64], nw[64];
    uint64_t *dec = malloc(steps * sizeof(uint64_t));
    unsigned t, s;
    if (!dec) { fprintf(stderr, "malloc\n"); exit(2); }
    for (s = 0; s < 64; s++) old[s] = 63;
    old[0] = 0;
    for (t = 0; t < steps; t++) {
        unsigned char sym0 = syms[2 * t], sym1 = syms[2 * t + 1];
        uint64_t dd = 0;
        for (s = 0; s < 32; s++) {
            unsigned b0 = par8((2 * s) & 0x6d) ? 255 : 0, b1 = par8((2 * s) & 0x4f) ? 255 : 0;
            unsigned char metric = (((b0 ^ sym0) + (b1 ^ sym1) + 1) >> 1) >> 4;
            unsigned char mm = 15 - metric;
            unsigned char m0 = old[s] + metric, m1 = old[s + 32] + mm, m2 = old[s] + mm, m3 = old[s + 32] + metric;
            int d0 = (int8_t)(unsigned char)(m0 - m1) > 0, d1 = (int8_t)(unsigned char)(m2 - m3) > 0;
            nw[2 * s] = d0 ? m1 : m0;
            nw[2 * s + 1] = d1 ? m3 : m2;
            dd |= ((uint64_t)d0 << (2 * s)) | ((uint64_t)d1 << (2 * s + 1));
        }
        dec[t] = dd;
        memcpy(old, nw, 64);
    }
    unsigned endstate = 0, nb = nbits_data;
    memset(out, 0, nbits_data / 8);
    while (nb-- != 0) {
        unsigned k = (dec[nb + 6] >> (endstate >> 2)) & 1;
        endstate = (endstate >> 1) | (k << 7);
        out[nb >> 3] = (unsigned char)endstate;
    }
    free(dec);
}

static const int PM[2][3] = { { 1, 1, 0 }, { 1, 0, 1 } };

static unsigned enc_len(unsigned n, int r34)
{
    if (!r34) return 2 * n + 2;
    unsigned nbits = 8 * n + 6, out = nbits + (nbits + 2) / 3;
    return (out + 7) / 8;
}

/* Softbits in Sendereihenfolge -> n Bytes (wie fec_decode_soft) */
static void decode_soft(const unsigned char *soft, unsigned n, int r34, unsigned char *out)
{
    unsigned steps = 8 * n + 6;
    unsigned char *full = malloc(2 * steps);
    if (!full) { fprintf(stderr, "malloc\n"); exit(2); }
    if (!r34) memcpy(full, soft, 2 * steps);
    else {
        unsigned k = 0, pc = 0;
        for (unsigned b = 0; b < steps; b++) {
            for (int r = 0; r < 2; r++) full[2 * b + r] = PM[r][pc] ? soft[k++] : 127;
            pc = (pc + 1) % 3;
        }
    }
    vit_model(full, 8 * n, out);
    free(full);
}

/* Faltungscodierer wie L/src/fec/src/fec_conv.c:79-132 bzw. fec_conv_punctured.c:88-158; enc: Bytes MSB-first */
static void conv_encode(const unsigned char *msg, unsigned n, int r34, unsigned char *enc)
{
    unsigned el = enc_len(n, r34), sr = 0, nout = 0, pc = 0;
    memset(enc, 0, el);
    for (unsigned i = 0; i < 8 * n + 6; i++) {
        unsigned bit = i < 8 * n ? (msg[i / 8] >> (7 - i % 8)) & 1 : 0;
        sr = (sr << 1) | bit;
        static const unsigned poly[2] = { 0x6d, 0x4f };
        for (int r = 0; r < 2; r++) {
            if (r34 && !PM[r][pc]) continue;
            if (par8(sr & poly[r])) enc[nout / 8] |= 0x80 >> (nout % 8);
            nout++;
        }
        pc = (pc + 1) % 3;
    }
}

/* ---------------------------------------------------------------- decode */
static int do_decode(const char *fin, const char *fout)
{
    FILE *fi = fopen(fin, "r"), *fo = fopen(fout, "w");
    if (!fi || !fo) { fprintf(stderr, "vit_ref: kann %s nicht oeffnen\n", !fi ? fin : fout); return 2; }
    static char line[4096], head[4096];
    unsigned char *soft = malloc(8 * (2 * MAXN + 2)), out[MAXN];
    long nrec = 0;
    int have = 0;
    unsigned len = 0, n = 0, got = 0;
    for (;;) {
        char *l = fgets(line, sizeof line, fi);
        if (!l || line[0] == '#') {
            if (have) {
                if (got != len) { fprintf(stderr, "vit_ref: Datensatz %ld hat %u statt %u Zeilen\n", nrec, got, len); return 2; }
                int r34;
                if (len == 8 * enc_len(n, 0)) r34 = 0;
                else if (len == 8 * enc_len(n, 1)) r34 = 1;
                else { fprintf(stderr, "vit_ref: Datensatz %ld: len=%u passt nicht zu dec_len=%u\n", nrec, len, n); return 2; }
                decode_soft(soft, n, r34, out);
                fprintf(fo, "#%s len=%u\n", head, n);
                for (unsigned i = 0; i < n; i++) fprintf(fo, "%02x\n", out[i]);
                nrec++;
            }
            if (!l) break;
            /* Kopf zerlegen */
            have = 1; got = 0; len = 0; n = 0; head[0] = 0;
            int has_len = 0, has_n = 0;
            for (char *tok = strtok(line + 1, " \t\r\n"); tok; tok = strtok(NULL, " \t\r\n")) {
                if (!strncmp(tok, "len=", 4)) { len = (unsigned)atoi(tok + 4); has_len = 1; continue; }
                if (!strncmp(tok, "dec_len=", 8)) { n = (unsigned)atoi(tok + 8); has_n = 1; }
                strcat(head, " "); strcat(head, tok);
            }
            if (!has_len || !has_n || n == 0 || n > MAXN || len > 8 * (2 * MAXN + 2)) {
                fprintf(stderr, "vit_ref: Kopfzeile ohne gueltiges dec_len/len (Datensatz %ld)\n", nrec); return 2;
            }
        } else {
            if (!have) { fprintf(stderr, "vit_ref: Daten vor der ersten Kopfzeile\n"); return 2; }
            char *e; long v = strtol(line, &e, 10);
            if (e == line) continue;                 /* Leerzeile */
            if (v < 0 || v > 255 || got >= len) { fprintf(stderr, "vit_ref: ungueltiger Softbit-Wert/Zeilenzahl (Datensatz %ld)\n", nrec); return 2; }
            soft[got++] = (unsigned char)v;
        }
    }
    fclose(fi);
    if (fclose(fo)) return 2;
    free(soft);
    printf("vit_ref decode: %ld Datensaetze -> %s\n", nrec, fout);
    return 0;
}

/* ---------------------------------------------------------------- gen */
static uint32_t xs32(uint32_t *s) { uint32_t x = *s; x ^= x << 13; x ^= x >> 17; x ^= x << 5; return *s = x; }
static double gauss(uint32_t *s)
{
    double u1 = (xs32(s) + 1.0) / 4294967297.0, u2 = (xs32(s) + 1.0) / 4294967297.0;
    return sqrt(-2.0 * log(u1)) * cos(2.0 * M_PI * u2);
}

static const unsigned TBS[7] = { 62, 93, 125, 187, 188, 282, 251 };

static int do_gen(int nblk, uint32_t seed, const char *dir)
{
    uint32_t st = seed ? seed : 1;
    for (int cfg = 0; cfg < 9; cfg++) {
        unsigned n = cfg < 7 ? TBS[cfg] : (cfg == 7 ? 3 : 6);
        int r34 = cfg < 7 && (cfg & 1);
        unsigned el = enc_len(n, r34);
        char set[32], fn[1024];
        if (cfg < 7) snprintf(set, sizeof set, "mcs%d", cfg); else snprintf(set, sizeof set, "ctrl%u", n);
        snprintf(fn, sizeof fn, "%s/vit_%s_msg_bytes.txt", dir, set); FILE *fm = fopen(fn, "w");
        snprintf(fn, sizeof fn, "%s/vit_%s_in_soft.txt", dir, set);   FILE *fi = fopen(fn, "w");
        snprintf(fn, sizeof fn, "%s/vit_%s_out_bytes.txt", dir, set); FILE *fo = fopen(fn, "w");
        if (!fm || !fi || !fo) { fprintf(stderr, "vit_ref: kann nicht nach %s schreiben\n", dir); return 2; }
        unsigned char msg[MAXN], out[MAXN], *enc = malloc(el), *soft = malloc(8 * el);
        for (int t = 0; t < nblk; t++) {
            for (unsigned i = 0; i < n; i++) msg[i] = xs32(&st) & 0xFF;
            conv_encode(msg, n, r34, enc);
            double sigma = 40.0 + 12.0 * (t % 10);
            int noise = (t % 50 == 49), eras = (t % 7 == 3);
            for (unsigned i = 0; i < 8 * el; i++) {
                int b = (enc[i / 8] >> (7 - i % 8)) & 1;
                int v = (b ? 200 : 55) + (int)lrint(sigma * gauss(&st));
                if (v < 0) v = 0;
                if (v > 255) v = 255;
                if (noise) v = xs32(&st) & 0xFF;
                else if (eras && (xs32(&st) % 20) == 0) v = 127;
                soft[i] = (unsigned char)v;
            }
            decode_soft(soft, n, r34, out);
            char h[200];
            snprintf(h, sizeof h, "blk=%d set=%s mcs=%d sigma=%.0f noise=%d erasures=%d dec_len=%u", t, set, cfg < 7 ? cfg : -1, sigma, noise, eras, n);
            fprintf(fm, "# %s len=%u\n", h, n);       for (unsigned i = 0; i < n; i++) fprintf(fm, "%02x\n", msg[i]);
            fprintf(fi, "# %s len=%u\n", h, 8 * el);  for (unsigned i = 0; i < 8 * el; i++) fprintf(fi, "%u\n", soft[i]);
            fprintf(fo, "# %s len=%u\n", h, n);       for (unsigned i = 0; i < n; i++) fprintf(fo, "%02x\n", out[i]);
        }
        free(enc); free(soft);
        fclose(fm); fclose(fi); fclose(fo);
    }
    printf("vit_ref gen: 9 Blockgroessen x %d Bloecke -> %s\n", nblk, dir);
    return 0;
}

/* ---------------------------------------------------------------- selftest */
static int do_selftest(void)
{
    /* gemessene Testvektoren der Bibliothek, D04 §6.1 / §6.2 (ref/liquid_dump/fec_vectors.txt) */
    static const unsigned char msg[8] = { 0x80, 0x01, 0xa5, 0x5a, 0xff, 0x00, 0x12, 0x34 };
    static const unsigned char e12[18] = { 0xdf, 0x2c, 0x00, 0x03, 0xae, 0x5a, 0x43, 0xd5, 0x88, 0x4f, 0x19, 0x70, 0x03, 0x71, 0x4c, 0x79, 0xbb, 0x00 };
    static const unsigned char e34[12] = { 0xdc, 0xc0, 0x0e, 0xf6, 0x4f, 0x42, 0x5d, 0x9c, 0x0d, 0x12, 0x67, 0xa0 };
    unsigned char enc[18], soft[144], out[8];
    int bad = 0;
    for (int r34 = 0; r34 < 2; r34++) {
        unsigned el = enc_len(8, r34);
        conv_encode(msg, 8, r34, enc);
        if (el != (r34 ? 12u : 18u) || memcmp(enc, r34 ? e34 : e12, el)) { printf("selftest: Codierer r34=%d weicht ab\n", r34); bad++; }
        for (unsigned i = 0; i < 8 * el; i++) soft[i] = ((enc[i / 8] >> (7 - i % 8)) & 1) ? 255 : 0;
        decode_soft(soft, 8, r34, out);
        if (memcmp(out, msg, 8)) { printf("selftest: Dekoder r34=%d weicht ab\n", r34); bad++; }
    }
    printf("vit_ref selftest: %d Fehler\n", bad);
    return bad ? 1 : 0;
}

int main(int argc, char **argv)
{
    if (argc == 4 && !strcmp(argv[1], "decode")) return do_decode(argv[2], argv[3]);
    if (argc == 5 && !strcmp(argv[1], "gen")) return do_gen(atoi(argv[2]), (uint32_t)strtoul(argv[3], NULL, 0), argv[4]);
    if (argc == 2 && !strcmp(argv[1], "selftest")) return do_selftest();
    fprintf(stderr, "Aufruf: vit_ref decode <in_soft.txt> <out_bytes.txt>\n"
                    "        vit_ref gen <nblk> <seed> <ausgabe-verzeichnis>\n"
                    "        vit_ref selftest\n");
    return 2;
}
