/* ap10_cref.c - Zusatz-Sollwerte fuer AP-10 direkt aus der Referenzbibliothek (Ebene A)
 *
 * Ruft crc_generate_key(LIQUID_CRC_8 / LIQUID_CRC_16) und scramble_data() der unter
 * REF/prefix gebauten liquid-dsp-Bibliothek auf - dieselben Funktionen, die HNAP benutzt
 * (mac/mac_channels.c:116-122, phy/phy_bs.c:141,240-243) - fuer Nachrichten der Laengen
 * 1..MAXLEN (je REPS Stueck). Die Vektoren unter REF/vectors enthalten nur die Laengen
 * 2, 5 (CRC8) und 60..280 (CRC16); der Nachweis, dass hnap_crc_liquid fuer JEDE Laenge
 * dem 32-bit-Register der Referenz entspricht (insbesondere 1..4 Bytes), braucht diese
 * Zusatzwerte. Hier wird nichts nachgerechnet: alle Sollwerte kommen aus der Bibliothek.
 *
 * Aufruf: ap10_cref <ausgabeverzeichnis>
 * Schreibt (Format D09 §8.2 bzw. $readmemh):
 *   cref_msg_bytes.txt   Nachrichten, je Datensatz "# idx=i len=N"
 *   cref_scr_bytes.txt   scramble_data(Nachricht), gleiche Datensatzfolge
 *   cref_crc8.hex        je Nachricht ein Wort: crc_generate_key(LIQUID_CRC_8)
 *   cref_crc16.hex       je Nachricht ein Wort: crc_generate_key(LIQUID_CRC_16)
 * Die Nachrichtenbytes stammen aus einem festen LCG (kein rand(), reproduzierbar);
 * je Laenge ist die erste Nachricht 00..00 und die zweite ff..ff.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <liquid/liquid.h>

#define MAXLEN 64
#define REPS   4

static unsigned int lcg_state = 0x484e4150u; /* "HNAP" */

static unsigned char lcg_byte(void)
{
    lcg_state = lcg_state * 1664525u + 1013904223u;
    return (unsigned char)(lcg_state >> 24);
}

static FILE *open_out(const char *dir, const char *name)
{
    char path[4096];
    FILE *f;
    snprintf(path, sizeof path, "%s/%s", dir, name);
    f = fopen(path, "w");
    if (!f) {
        perror(path);
        exit(1);
    }
    return f;
}

int main(int argc, char **argv)
{
    unsigned char msg[MAXLEN], scr[MAXLEN];
    unsigned int n, r, i, idx = 0;
    FILE *fm, *fs, *f8, *f16;

    if (argc != 2) {
        fprintf(stderr, "Aufruf: %s <ausgabeverzeichnis>\n", argv[0]);
        return 2;
    }
    fm  = open_out(argv[1], "cref_msg_bytes.txt");
    fs  = open_out(argv[1], "cref_scr_bytes.txt");
    f8  = open_out(argv[1], "cref_crc8.hex");
    f16 = open_out(argv[1], "cref_crc16.hex");
    fprintf(f8,  "// crc_generate_key(LIQUID_CRC_8, msg, len) je Datensatz von cref_msg_bytes.txt\n");
    fprintf(f16, "// crc_generate_key(LIQUID_CRC_16, msg, len) je Datensatz von cref_msg_bytes.txt\n");
    for (n = 1; n <= MAXLEN; n++) {
        for (r = 0; r < REPS; r++) {
            for (i = 0; i < n; i++)
                msg[i] = (r == 0) ? 0x00 : (r == 1) ? 0xff : lcg_byte();
            memcpy(scr, msg, n);
            scramble_data(scr, n);
            fprintf(fm, "# idx=%u len=%u\n", idx, n);
            fprintf(fs, "# idx=%u len=%u\n", idx, n);
            for (i = 0; i < n; i++) {
                fprintf(fm, "%02x\n", msg[i]);
                fprintf(fs, "%02x\n", scr[i]);
            }
            fprintf(f8,  "%02x\n", crc_generate_key(LIQUID_CRC_8, msg, n) & 0xffu);
            fprintf(f16, "%04x\n", crc_generate_key(LIQUID_CRC_16, msg, n) & 0xffffu);
            idx++;
        }
    }
    if (fclose(fm) || fclose(fs) || fclose(f8) || fclose(f16)) {
        perror("fclose");
        return 1;
    }
    return 0;
}
