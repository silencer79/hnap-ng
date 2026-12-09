/* ap20_cref.c - Sollwerte der Sendekette s0...s4 fuer Zufallsszenarien direkt aus der
 *               Referenzbibliothek (Ebene A, wie tb/ap10/ap10_cref.c)
 *
 * Die Vektoren unter REF/vectors enthalten die Steuerkanaele nur mit festen Registerwerten
 * (Sync-Info 0x80/0x80, Association Request 07 00). Fuer "Sync-Info und Association Request aus
 * Registerwerten exakt" mit beliebigen Werten, fuer DLCTRL mit beliebigen Nibbles und fuer Datenslots
 * mit beliebigen Nutzdaten rechnet dieses Programm die Stufen mit genau den liquid-Aufrufen, die HNAP
 * an diesen Stellen macht - hier wird nichts nachgerechnet, nur die Aufrufreihenfolge der Quelle
 * uebernommen:
 *   DLCTRL     H/phy/phy_bs.c:230-261   crc_generate_key(CRC8, 5 Byte) -> Byte 5, scramble_data(6),
 *                                        fec_encode(V27), liquid_repack_bytes(8 -> 2)
 *   Sync-Info  H/phy/phy_bs.c:123-164   lchan (CRC8 ueber 2 Byte, mac_channels.c:108-125),
 *                                        scramble_data(3), fec_encode(V27), repack(2)
 *   Assoc.Req. H/phy/phy_ue.c:450-497   lchan (CRC8 ueber 2 Byte), fec_encode(V27), repack(2)
 *   ULCTRL     H/phy/phy_ue.c:601-645   3 Byte wie von der MAC uebergeben, fec_encode(V27), repack(2)
 *   Datenslot  H/phy/phy_bs.c:172-228,  CRC16 der MAC (mac_channels.c:116-119, Big-Endian) ueber
 *              H/phy/phy_ue.c:647-718   tbs-2 Byte, fec_encode(mcs_fec[mcs]), interleaver_encode
 *                                        (interleaver_create(enc_len), H/phy/phy_common.c:80-85),
 *                                        liquid_repack_bytes(8 -> bps, ceil(enc_len*8/bps))
 *   FEC-Schemata und Modems je MCS: H/phy/phy_common.c:46-70.
 *
 * Aufruf: ap20_cref <szenario> <ausgabeverzeichnis>
 * Szenario: je Zeile ein Kanal "<kind> <mcs> <n> <byte_hex> ..." mit
 *   dlctrl: 5 Klartextbytes (Nibbles gepackt), syncinfo: rxgain txgain, rach: rachuserid try,
 *   ulctrl: 3 Bytes, dlslot/ulslot: tbs-2 Nutzbytes (die CRC16 haengt dieses Programm an).
 * Ausgabe (Format D09 §8.2, Kopf "# idx=i kind=k mcs=m len=N"):
 *   cref_s0.txt  Bytes vor dem Scrambler inkl. CRC8 (nur dlctrl, syncinfo)
 *   cref_s1.txt  Bytes am Codierer-Eingang (hex)
 *   cref_s2.txt  Codebits (MSB des Bytes zuerst)
 *   cref_s3.txt  Bits nach dem Interleaver (nur Datenslots)
 *   cref_s4.txt  Symbolindizes
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <liquid/liquid.h>

static const unsigned int TBS[7] = {62, 93, 125, 187, 188, 282, 251};
static const unsigned int BPS[7] = {2, 2, 4, 4, 6, 6, 8};
static const fec_scheme FEC[7] = {LIQUID_FEC_CONV_V27, LIQUID_FEC_CONV_V27P34, LIQUID_FEC_CONV_V27,
                                  LIQUID_FEC_CONV_V27P34, LIQUID_FEC_CONV_V27, LIQUID_FEC_CONV_V27P34,
                                  LIQUID_FEC_CONV_V27};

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

static void hdr(FILE *f, unsigned int idx, const char *kind, unsigned int mcs, unsigned int len)
{
    fprintf(f, "# idx=%u kind=%s mcs=%u len=%u\n", idx, kind, mcs, len);
}

static void put_bytes(FILE *f, unsigned int idx, const char *kind, unsigned int mcs,
                      const unsigned char *b, unsigned int n)
{
    unsigned int i;
    hdr(f, idx, kind, mcs, n);
    for (i = 0; i < n; i++)
        fprintf(f, "%02x\n", b[i]);
}

static void put_bits(FILE *f, unsigned int idx, const char *kind, unsigned int mcs,
                     const unsigned char *b, unsigned int n)
{
    unsigned int i, j;
    hdr(f, idx, kind, mcs, 8 * n);
    for (i = 0; i < n; i++)
        for (j = 0; j < 8; j++)
            fprintf(f, "%u\n", (b[i] >> (7 - j)) & 1u);
}

int main(int argc, char **argv)
{
    FILE *fi, *f0, *f1, *f2, *f3, *f4;
    char kind[32];
    unsigned int mcs, n, i, idx = 0;
    unsigned char msg[512], enc[1024], ilv[1024], rep[4096];
    fec q[7];
    fec qc;

    if (argc != 3) {
        fprintf(stderr, "Aufruf: %s <szenario> <ausgabeverzeichnis>\n", argv[0]);
        return 2;
    }
    fi = fopen(argv[1], "r");
    if (!fi) {
        perror(argv[1]);
        return 1;
    }
    f0 = open_out(argv[2], "cref_s0.txt");
    f1 = open_out(argv[2], "cref_s1.txt");
    f2 = open_out(argv[2], "cref_s2.txt");
    f3 = open_out(argv[2], "cref_s3.txt");
    f4 = open_out(argv[2], "cref_s4.txt");
    for (i = 0; i < 7; i++)
        q[i] = fec_create(FEC[i], NULL);
    qc = fec_create(LIQUID_FEC_CONV_V27, NULL);      /* fec_ctrl / mcs_fec[0] */

    while (fscanf(fi, "%31s %u %u", kind, &mcs, &n) == 3) {
        unsigned int len, enc_len, bps, nrep, written = 0, data, k;
        int is_ctrl_crc = 0, scr = 0;
        fec fq;
        if (n > 300 || mcs > 6) {
            fprintf(stderr, "ap20_cref: Zeile %u ungueltig\n", idx);
            return 1;
        }
        for (i = 0; i < n; i++) {
            if (fscanf(fi, "%x", &k) != 1) {
                fprintf(stderr, "ap20_cref: Zeile %u zu kurz\n", idx);
                return 1;
            }
            msg[i] = (unsigned char)k;
        }
        data = !strcmp(kind, "dlslot") || !strcmp(kind, "ulslot");
        if (data) {
            unsigned int crc;
            if (n != TBS[mcs] - 2) {
                fprintf(stderr, "ap20_cref: Datenslot %u: %u Bytes statt %u\n", idx, n, TBS[mcs] - 2);
                return 1;
            }
            crc = crc_generate_key(LIQUID_CRC_16, msg, n);
            msg[n] = (crc >> 8) & 0xFF;
            msg[n + 1] = crc & 0xFF;
            len = n + 2;
            fq = q[mcs];
            bps = BPS[mcs];
        } else {
            fq = qc;
            bps = 2;
            if (!strcmp(kind, "dlctrl")) {
                if (n != 5) return 1;
                is_ctrl_crc = 1;
                scr = 1;
            } else if (!strcmp(kind, "syncinfo")) {
                if (n != 2) return 1;
                is_ctrl_crc = 1;
                scr = 1;
            } else if (!strcmp(kind, "rach")) {
                if (n != 2) return 1;
                is_ctrl_crc = 1;
            } else if (!strcmp(kind, "ulctrl")) {
                if (n != 3) return 1;
            } else {
                fprintf(stderr, "ap20_cref: unbekannte Art %s\n", kind);
                return 1;
            }
            len = n;
            if (is_ctrl_crc) {
                msg[n] = (unsigned char)(crc_generate_key(LIQUID_CRC_8, msg, n) & 0xFF);
                len = n + 1;
            }
            if (scr) {
                put_bytes(f0, idx, kind, 0, msg, len);
                scramble_data(msg, len);
            }
        }
        put_bytes(f1, idx, kind, data ? mcs : 0, msg, len);
        enc_len = fec_get_enc_msg_length(data ? FEC[mcs] : LIQUID_FEC_CONV_V27, len);
        fec_encode(fq, len, msg, enc);
        put_bits(f2, idx, kind, data ? mcs : 0, enc, enc_len);
        if (data) {
            interleaver il = interleaver_create(enc_len);
            interleaver_encode(il, enc, ilv);
            interleaver_destroy(il);
            put_bits(f3, idx, kind, mcs, ilv, enc_len);
            nrep = (enc_len * 8 + bps - 1) / bps;
            liquid_repack_bytes(ilv, 8, enc_len, rep, bps, nrep, &written);
        } else {
            nrep = enc_len * 8 / bps;
            liquid_repack_bytes(enc, 8, enc_len, rep, bps, nrep, &written);
        }
        hdr(f4, idx, kind, data ? mcs : 0, nrep);
        for (i = 0; i < nrep; i++)
            fprintf(f4, "%u\n", rep[i]);
        idx++;
    }
    for (i = 0; i < 7; i++)
        fec_destroy(q[i]);
    fec_destroy(qc);
    fclose(fi);
    fclose(f0);
    fclose(f1);
    fclose(f2);
    fclose(f3);
    fclose(f4);
    printf("ap20_cref: %u Kanaele\n", idx);
    return 0;
}
