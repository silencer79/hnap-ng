/*
 * phy_common_dump.c - Referenz-Dump fuer fpga/docs/01_phy_common.md
 *
 * Uebersetzt die UNVERAENDERTEN HNAP-Quellen src/phy/phy_common.c und
 * src/phy/phy_config.c gegen den liquid-dsp-/libfec-Fork des Projekts und
 * gibt alle fuer den HDL-Entwurf relevanten Tabellen aus. Zusaetzlich werden
 * unabhaengige "HDL-nahe" Modelle (Faltungscodierer, CRC, Scrambler,
 * Interleaver-Permutation, Soft-Demapper) gegen die C-Referenz geprueft.
 *
 * Aufruf: ./dump <ausgabeverzeichnis>
 */
#include "phy_common.h"
#include <complex.h>
#include <assert.h>

int global_log_level = 2;

/* interne liquid-Funktionen (liquid.internal.h) */
void ofdmframe_init_S0(unsigned char*, unsigned int, float complex*, float complex*, unsigned int*);
void ofdmframe_init_S1(unsigned char*, unsigned int, float complex*, float complex*, unsigned int*);

static const char* outdir;
static FILE* fopen_out(const char* name)
{
    char path[512];
    snprintf(path, sizeof path, "%s/%s", outdir, name);
    FILE* f = fopen(path, "w");
    if (!f) { perror(path); exit(1); }
    return f;
}

/* reproduzierbarer Pseudozufall (kein rand()) */
static uint32_t lcg_state = 1;
static uint8_t lcg8(void) { lcg_state = lcg_state*1664525u + 1013904223u; return (uint8_t)(lcg_state >> 24); }

static const char* fecname(fec_scheme s) { return s == LIQUID_FEC_CONV_V27 ? "V27(r=1/2)" : "V27P34(r=3/4)"; }

/* ---------- Modell 1: Faltungscodierer in 802.11-Notation ---------- */
/* g0 = 133 oct, g1 = 171 oct, K=7, Ausgabe A(g0) vor B(g1), MSB-first,
 * 6 Null-Tailbits, Punktierung 3/4: Periode 3 -> A0 B0 A1 B2, laeuft ueber Tail weiter,
 * Auffuellen auf Bytegrenze mit Nullen. */
static unsigned model_conv_encode(int punct34, const uint8_t* in, unsigned nbytes, uint8_t* out)
{
    unsigned d[7] = {0}; /* d[0] = aktuelles Bit, d[1..6] = Vergangenheit */
    unsigned n = 0, p = 0;
    unsigned total = 8*nbytes + 6;
    memset(out, 0, 2*nbytes + 4);
    for (unsigned i = 0; i < total; i++) {
        unsigned bit = (i < 8*nbytes) ? (in[i/8] >> (7 - i%8)) & 1 : 0;
        for (int k = 6; k > 0; k--) d[k] = d[k-1];
        d[0] = bit;
        unsigned a = d[0]^d[2]^d[3]^d[5]^d[6];      /* 133 oct */
        unsigned b = d[0]^d[1]^d[2]^d[3]^d[6];      /* 171 oct */
        int keepA = !punct34 || (p != 2);
        int keepB = !punct34 || (p != 1);
        if (keepA) { out[n/8] |= a << (7 - n%8); n++; }
        if (keepB) { out[n/8] |= b << (7 - n%8); n++; }
        p = (p + 1) % 3;
    }
    return (n + 7)/8;
}

/* ---------- Modell 2: CRC wie liquid (32-bit-Register!) ---------- */
static unsigned model_crc(unsigned poly_reflected, unsigned width_mask, const uint8_t* msg, unsigned n)
{
    uint32_t key = 0xFFFFFFFFu;
    for (unsigned i = 0; i < n; i++) {
        key ^= msg[i];
        for (int j = 0; j < 8; j++) {
            uint32_t lsb = key & 1;
            key >>= 1;
            if (lsb) key ^= poly_reflected;
        }
    }
    return (~key) & width_mask;
}

/* ---------- Modell 3: Soft-Demapper QAM (Nachbau modem_demodulate_soft_table) ---------- */
typedef struct {
    unsigned bps, M;
    float alpha_ref[8];
    float complex map[256];
    unsigned char nbr[256*4];
} qam_model_t;

static void qam_model_init(qam_model_t* q, modem m, double alpha)
{
    q->bps = modem_get_bps(m);
    q->M = 1u << q->bps;
    for (unsigned k = 0; k < q->bps; k++) q->alpha_ref[k] = (1 << k) * alpha;
    for (unsigned i = 0; i < q->M; i++) modem_modulate(m, i, &q->map[i]);
    /* Nachbau modem_demodsoft_gentab(q,4) */
    unsigned p = 4;
    for (unsigned i = 0; i < q->M; i++) for (unsigned k = 0; k < p; k++) q->nbr[i*p+k] = (unsigned char)q->M;
    for (unsigned i = 0; i < q->M; i++) {
        for (unsigned k = 0; k < p; k++) {
            float dmin = 1e9f;
            for (unsigned j = 0; j < q->M; j++) {
                int valid = 1;
                if (i == j) valid = 0;
                for (unsigned l = 0; l < p; l++) if (q->nbr[i*p+l] == j) valid = 0;
                float d = cabsf(q->map[i] - q->map[j]);
                if (d < dmin && valid) { dmin = d; q->nbr[i*p+k] = j; }
            }
        }
    }
}

static void lin_ref(float v, unsigned m, const float* ref, unsigned* s, float* res)
{
    unsigned r = 0;
    for (unsigned i = 0; i < m; i++) {
        r <<= 1;
        if (v > 0) { r |= 1; v -= ref[m-i-1]; } else { v += ref[m-i-1]; }
    }
    *s = r; *res = v;
}

static void qam_model_soft(const qam_model_t* q, float complex r, unsigned* sym, unsigned char* soft)
{
    unsigned bps = q->bps, mh = bps/2, si, sq; float ri, rq;
    lin_ref(crealf(r), mh, q->alpha_ref, &si, &ri);
    lin_ref(cimagf(r), mh, q->alpha_ref, &sq, &rq);
    si ^= si >> 1; sq ^= sq >> 1;                  /* gray_encode */
    unsigned s = (si << mh) + sq;
    float complex x_hat = r - (ri + _Complex_I*rq);
    float gamma = 1.2f*q->M;
    float d0[8], d1[8];
    for (unsigned k = 0; k < bps; k++) { d0[k] = 8.0f; d1[k] = 8.0f; }
    float d = crealf((r - x_hat)*conjf(r - x_hat));
    for (unsigned k = 0; k < bps; k++) { if ((s >> (bps-k-1)) & 1) d1[k] = d; else d0[k] = d; }
    for (unsigned i = 0; i < 4; i++) {
        unsigned n = q->nbr[s*4+i];
        float complex e = r - q->map[n];
        d = crealf(e)*crealf(e) + cimagf(e)*cimagf(e);
        for (unsigned k = 0; k < bps; k++) {
            if ((n >> (bps-k-1)) & 1) { if (d < d1[k]) d1[k] = d; }
            else                      { if (d < d0[k]) d0[k] = d; }
        }
    }
    for (unsigned k = 0; k < bps; k++) {
        int sb = ((d0[k] - d1[k])*gamma)*16 + 127;
        if (sb > 255) sb = 255;
        if (sb < 0) sb = 0;
        soft[k] = (unsigned char)sb;
    }
    *sym = s;
}

static void qpsk_model_soft(float complex r, unsigned char* soft)
{
    float gamma = 5.8f, llr; int sb;
    llr = -2.0f*cimagf(r)*gamma; sb = llr*16 + 127; if (sb > 255) sb = 255; if (sb < 0) sb = 0; soft[0] = sb;
    llr = -2.0f*crealf(r)*gamma; sb = llr*16 + 127; if (sb > 255) sb = 255; if (sb < 0) sb = 0; soft[1] = sb;
}

int main(int argc, char** argv)
{
    if (argc < 2) { fprintf(stderr, "usage: %s outdir\n", argv[0]); return 1; }
    outdir = argv[1];
    FILE* f;

    /* ================= 1. Konfiguration ================= */
    phy_config_default_64();
    printf("== CONFIG (phy_config_default_64) ==\n");
    printf("nfft=%d cp_len=%d samplerate=%d num_data_sc=%d num_pilot_sc=%d pilot_symbols_per_slot=%d\n",
           nfft, cp_len, samplerate, num_data_sc, num_pilot_sc, pilot_symbols_per_slot);
    printf("subcarrier_alloc[liquid idx 0..63]:");
    for (int i = 0; i < nfft; i++) printf("%s%d", (i%16) ? " " : "\n  ", subcarrier_alloc[i]);
    printf("\npilot_symbols[0..%d]:", SLOT_LEN-1);
    for (int i = 0; i < SLOT_LEN; i++) printf(" %d", pilot_symbols[i]);
    printf("\n");

    f = fopen_out("subcarrier_alloc.txt");
    fprintf(f, "# liquid_idx  fft_bin_signed  fftshift_pos(0=-32)  type(0=NULL,1=PILOT,2=DATA)  data_cell_idx_pilotsym  data_cell_idx_nopilotsym\n");
    { int dp = 0, dn = 0;
      for (int i = 0; i < nfft; i++) {
        int t = subcarrier_alloc[i];
        int a = (t == OFDMFRAME_SCTYPE_DATA) ? dp++ : -1;
        int b = (t != OFDMFRAME_SCTYPE_NULL) ? dn++ : -1;
        fprintf(f, "%2d %3d %2d %d %2d %2d\n", i, (i < nfft/2) ? i : i - nfft, (i + nfft/2) % nfft, t, a, b);
      } }
    fclose(f);

    /* ================= 2. PhyCommon, MCS-Tabelle ================= */
    PhyCommon bs = phy_common_init();
    gen_pilot_symbols(bs, 1);
    PhyCommon ue = phy_common_init();
    gen_pilot_symbols(ue, 0);

    printf("\n== MCS TABLE ==\n");
    printf("cells_per_slot=%d\n", (SLOT_LEN-pilot_symbols_per_slot)*(num_data_sc+num_pilot_sc)+pilot_symbols_per_slot*num_data_sc);
    printf("mcs bps fec            tbs_bits tbs_bytes enc_bytes enc_bits num_repacked used_cells unused_cells ilv_M ilv_N pad_bits_last_sym\n");
    unsigned enc_len_mcs[NUM_MCS_SCHEMES];
    for (int mcs = 0; mcs < NUM_MCS_SCHEMES; mcs++) {
        unsigned bps = modem_get_bps(bs->mcs_modem[mcs]);
        int tbs = get_tbs_size(bs, mcs);
        unsigned enc = fec_get_enc_msg_length(bs->mcs_fec_scheme[mcs], tbs/8);
        enc_len_mcs[mcs] = enc;
        int num_repacked = ceil(enc*8.0/bps);
        unsigned M = 1 + (unsigned)floorf(sqrtf(enc));
        unsigned N = enc / M; while (enc >= M*N) N++;
        printf("%3d %3u %-14s %8d %9d %9u %8u %12d %10d %12d %5u %5u %d\n", mcs, bps, fecname(bs->mcs_fec_scheme[mcs]),
               tbs, tbs/8, enc, enc*8, num_repacked, num_repacked, 504 - num_repacked, M, N, num_repacked*bps - enc*8);
    }
    { int t = get_ulctrl_slot_size(bs);
      printf("ulctrl_slot_size_bits=%d bytes=%d enc_bytes=%u\n", t, t/8, fec_get_enc_msg_length(LIQUID_FEC_CONV_V27, t/8));
      unsigned dl = (2*NUM_SLOT+NUM_ULCTRL_SLOT)/2 + 1;
      printf("dlctrl_bytes_incl_crc=%u enc_bytes=%u qpsk_syms=%u\n", dl, fec_get_enc_msg_length(LIQUID_FEC_CONV_V27, dl),
             fec_get_enc_msg_length(LIQUID_FEC_CONV_V27, dl)*4); }

    /* ================= 3. Pilot-Symbol-Tabellen ================= */
    printf("\n== PILOT SYMBOL TABLES (1=PILOT) ==\n");
    printf("DL (BS tx / UE rx):");
    for (int i = 0; i < SUBFRAME_LEN; i++) { assert(bs->pilot_symbols_tx[i] == ue->pilot_symbols_rx[i]); printf("%s%d", (i%16)?" ":"\n  ", bs->pilot_symbols_tx[i]); }
    printf("\nUL (UE tx / BS rx):");
    for (int i = 0; i < SUBFRAME_LEN; i++) { assert(bs->pilot_symbols_rx[i] == ue->pilot_symbols_tx[i]); printf("%s%d", (i%16)?" ":"\n  ", bs->pilot_symbols_rx[i]); }
    printf("\n");
    f = fopen_out("pilot_symbols_subframe.txt");
    fprintf(f, "# symbol_idx  dl_pilot  ul_pilot   (1 = OFDM-Symbol mit Piloten, 0 = ohne)\n");
    for (int i = 0; i < SUBFRAME_LEN; i++) fprintf(f, "%2d %d %d\n", i, bs->pilot_symbols_tx[i], bs->pilot_symbols_rx[i]);
    fclose(f);

    /* ================= 4. Sync-Sequenzen S0/S1, Pilot-m-Sequenz ================= */
    { float complex S0[64], s0[64], S1[64], s1[64]; unsigned M_S0, M_S1;
      ofdmframe_init_S0((unsigned char*)subcarrier_alloc, nfft, S0, s0, &M_S0);
      ofdmframe_init_S1((unsigned char*)subcarrier_alloc, nfft, S1, s1, &M_S1);
      printf("\n== SYNC SEQUENCES ==\nM_S0=%u M_S1=%u\n", M_S0, M_S1);
      printf("S0[liquid idx]:"); for (int i = 0; i < 64; i++) printf("%s%+d", (i%16)?" ":"\n  ", (int)crealf(S0[i]));
      printf("\nS1[liquid idx]:"); for (int i = 0; i < 64; i++) printf("%s%+d", (i%16)?" ":"\n  ", (int)crealf(S1[i]));
      printf("\n");
      f = fopen_out("sync_S0_S1.txt");
      fprintf(f, "# idx  S0_freq  S1_freq  s0_time_re s0_time_im  s1_time_re s1_time_im   (M_S0=%u, M_S1=%u; s0/s1 = IFFT(unnormiert)/sqrt(M_Sx))\n", M_S0, M_S1);
      for (int i = 0; i < 64; i++)
          fprintf(f, "%2d %+d %+d % .9e % .9e % .9e % .9e\n", i, (int)crealf(S0[i]), (int)crealf(S1[i]),
                  crealf(s0[i]), cimagf(s0[i]), crealf(s1[i]), cimagf(s1[i]));
      fclose(f);
      /* unabhaengige Kontrolle: LFSR-Modell */
      for (int which = 0; which < 2; which++) {
          unsigned m = which ? 7 : 6, g = which ? 0x44 : 0x21, v = 1u << (m-1), n = (1u << m) - 1;
          for (int i = 0; i < 64; i++) {
              unsigned s = 0;
              for (int k = 0; k < 3; k++) { unsigned b = __builtin_parity(v & g); v = ((v << 1) | b) & n; s = (s << 1) | b; }
              s &= 1;
              int expect = (subcarrier_alloc[i] == 0) ? 0 : (which ? (s ? 1 : -1) : ((i%2) ? 0 : (s ? 1 : -1)));
              int got = (int)crealf(which ? S1[i] : S0[i]);
              if (expect != got) { printf("S%d LFSR-MODELL FEHLER idx %d\n", which, i); return 1; }
          }
      }
      printf("S0/S1 LFSR-Modell: OK\n");
    }
    { msequence ms = msequence_create_default(8);
      f = fopen_out("pilot_msequence_m8.txt");
      fprintf(f, "# 255 Bits der Pilot-m-Sequenz (msequence_create_default(8)), Reihenfolge der Erzeugung; Bit 1 -> +1, Bit 0 -> -1\n");
      unsigned bits[255];
      for (int i = 0; i < 255; i++) { bits[i] = msequence_advance(ms); fprintf(f, "%u%s", bits[i], ((i+1)%32) ? "" : "\n"); }
      fprintf(f, "\n"); fclose(f);
      /* LFSR-Modell */
      unsigned v = 0x80; int ok = 1;
      for (int i = 0; i < 255; i++) { unsigned b = __builtin_parity(v & 0x8E); v = ((v << 1) | b) & 0xFF; if (b != bits[i]) ok = 0; }
      printf("\n== PILOT M-SEQUENCE (m=8, g=0x8E, a=0x80) ==\nLFSR-Modell: %s\nerste 32 Bits:", ok ? "OK" : "FEHLER");
      for (int i = 0; i < 32; i++) printf("%s%u", (i%8)?"":" ", bits[i]);
      printf("\nPilot-Reihenfolge je Symbol (liquid idx k=(i+32)%%64, i aufsteigend):");
      for (int i = 0; i < 64; i++) { int k = (i+32)%64; if (subcarrier_alloc[k] == OFDMFRAME_SCTYPE_PILOT) printf(" %d", k); }
      printf("\n");
      for (int sym = 0; sym < 4; sym++) {
          printf("Pilotsymbol #%d nach Reset:", sym); int n = 0;
          for (int i = 0; i < 64; i++) { int k = (i+32)%64; if (subcarrier_alloc[k] == OFDMFRAME_SCTYPE_PILOT) { printf(" X[%2d]=%+d", k, bits[sym*8+n] ? 1 : -1); n++; } }
          printf("\n");
      }
      msequence_destroy(ms);
      /* Kontrolle gegen ofdmframegen: Symbol mit Null-Daten erzeugen, FFT, Pilot-Bins ansehen */
      ofdmframegen fg = ofdmframegen_create(nfft, cp_len, 0, (unsigned char*)subcarrier_alloc);
      ofdmframegen_reset(fg);
      float complex X[64] = {0}, y[68], Y[64]; int ok2 = 1; float mag = 0;
      for (int sym = 0; sym < 40; sym++) {
          ofdmframegen_writesymbol(fg, X, y);
          fft_run(64, y + cp_len, Y, LIQUID_FFT_FORWARD, 0);
          int n = 0;
          for (int i = 0; i < 64; i++) { int k = (i+32)%64; if (subcarrier_alloc[k] == OFDMFRAME_SCTYPE_PILOT) {
              int e = bits[(sym*8+n) % 255] ? 1 : -1; n++;
              if ((crealf(Y[k]) > 0 ? 1 : -1) != e || fabsf(cimagf(Y[k])) > 1e-3) ok2 = 0; mag = fabsf(crealf(Y[k])); } }
      }
      printf("ofdmframegen-Pilotkontrolle (40 Symbole, Sequenz laeuft ohne Reset weiter): %s; |FFT64(Pilot)|=%.6f (=64/sqrt(40)=%.6f)\n",
             ok2 ? "OK" : "FEHLER", mag, 64.0/sqrt(40.0));
      ofdmframegen_destroy(fg);
    }

    /* ================= 5. Modem-Tabellen ================= */
    printf("\n== MODEM ==\n");
    { int list[4] = {0, 2, 4, 6}; const char* nm[4] = {"qpsk", "qam16", "qam64", "qam256"};
      double alpha[4] = {0, 1./sqrt(10), 1./sqrt(42), 1./sqrt(170)};
      for (int t = 0; t < 4; t++) {
          modem m = bs->mcs_modem[list[t]]; unsigned bps = modem_get_bps(m), M = 1u << bps;
          char name[64]; snprintf(name, sizeof name, "const_%s.txt", nm[t]);
          f = fopen_out(name);
          qam_model_t q; if (t) qam_model_init(&q, m, alpha[t]);
          fprintf(f, "# sym(dez) bits(MSB zuerst = zuerst gesendetes Bit)  I_level Q_level (ganzzahlig, x alpha)  re im%s\n", t ? "  nachbar0..3 (Soft-Demapper)" : "");
          for (unsigned s = 0; s < M; s++) {
              float complex c; modem_modulate(m, s, &c);
              double a = t ? alpha[t] : M_SQRT1_2;
              fprintf(f, "%3u ", s);
              for (int b = bps-1; b >= 0; b--) fprintf(f, "%u", (s >> b) & 1);
              fprintf(f, " %+3d %+3d % .9f % .9f", (int)lround(crealf(c)/a), (int)lround(cimagf(c)/a), crealf(c), cimagf(c));
              if (t) fprintf(f, "  %3u %3u %3u %3u", q.nbr[s*4], q.nbr[s*4+1], q.nbr[s*4+2], q.nbr[s*4+3]);
              fprintf(f, "\n");
          }
          fclose(f);
          /* Soft-Demapper-Modell gegen liquid pruefen */
          unsigned long mism = 0, total = 0;
          for (int it = 0; it < 400000; it++) {
              float re = ((int)lcg8() - 128)/90.0f + ((int)lcg8() - 128)/30000.0f;
              float im = ((int)lcg8() - 128)/90.0f + ((int)lcg8() - 128)/30000.0f;
              float complex r = re + _Complex_I*im;
              unsigned s1 = 0, s2 = 0; unsigned char a1[8], a2[8];
              modem_demodulate_soft(m, r, &s1, a1);
              if (t) qam_model_soft(&q, r, &s2, a2); else qpsk_model_soft(r, a2);
              for (unsigned k = 0; k < bps; k++) { total++; if (a1[k] != a2[k]) mism++; }
          }
          printf("%-6s bps=%u  Soft-Demapper-Modell vs. liquid: %lu Abweichungen in %lu Softbits\n", nm[t], bps, mism, total);
      }
    }

    /* ================= 6. Faltungscode, CRC, Scrambler ================= */
    printf("\n== FEC/CRC/SCRAMBLER MODEL CHECKS ==\n");
    { int bad = 0;
      for (int it = 0; it < 2000; it++) {
          unsigned n = 1 + lcg8() % 200; uint8_t in[256], e1[600], e2[600];
          for (unsigned i = 0; i < n; i++) in[i] = lcg8();
          for (int p = 0; p < 2; p++) {
              fec_scheme fs = p ? LIQUID_FEC_CONV_V27P34 : LIQUID_FEC_CONV_V27;
              unsigned l1 = fec_get_enc_msg_length(fs, n);
              memset(e1, 0, sizeof e1);
              fec_encode(bs->mcs_fec[p], n, in, e1);
              unsigned l2 = model_conv_encode(p, in, n, e2);
              if (l1 != l2 || memcmp(e1, e2, l1)) bad++;
          }
      }
      printf("Faltungscodierer-Modell (g0=133o,g1=171o, A vor B, Punktierung A0 B0 A1 B2): %s\n", bad ? "FEHLER" : "OK (2000 Zufallsbloecke je Rate)");
      bad = 0;
      for (int it = 0; it < 5000; it++) {
          unsigned n = 1 + lcg8() % 200; uint8_t in[256];
          for (unsigned i = 0; i < n; i++) in[i] = lcg8();
          if (crc_generate_key(LIQUID_CRC_8, in, n) != model_crc(0xE0, 0xFF, in, n)) bad++;
          if (crc_generate_key(LIQUID_CRC_16, in, n) != model_crc(0xA001, 0xFFFF, in, n)) bad++;
      }
      printf("CRC-Modell (32-bit-Register, init 0xFFFFFFFF, reflektiert, CRC8 poly 0xE0, CRC16 poly 0xA001, Ausgang invertiert): %s\n", bad ? "FEHLER" : "OK");
      uint8_t tv[9] = {'1','2','3','4','5','6','7','8','9'};
      printf("CRC8 (\"123456789\")=0x%02x  CRC16(\"123456789\")=0x%04x\n", crc_generate_key(LIQUID_CRC_8, tv, 9), crc_generate_key(LIQUID_CRC_16, tv, 9));
      uint8_t z5[5] = {0}, z2[2] = {0};
      printf("CRC8 (5x 0x00)=0x%02x  CRC8(2x 0x00)=0x%02x  CRC16(2x 0x00)=0x%04x\n", crc_generate_key(LIQUID_CRC_8, z5, 5), crc_generate_key(LIQUID_CRC_8, z2, 2), crc_generate_key(LIQUID_CRC_16, z2, 2));
      uint8_t sc[10] = {0}; scramble_data(sc, 10);
      printf("scramble_data(10x 0x00):"); for (int i = 0; i < 10; i++) printf(" %02x", sc[i]); printf("\n");
      uint8_t one[1] = {0x80}, eo[8] = {0};
      fec_encode(bs->mcs_fec[0], 1, one, eo);
      printf("fec V27 (0x80) ->"); for (int i = 0; i < 4; i++) printf(" %02x", eo[i]); printf("\n");
      memset(eo, 0, sizeof eo); fec_encode(bs->mcs_fec[1], 1, one, eo);
      printf("fec V27P34 (0x80) ->"); for (unsigned i = 0; i < fec_get_enc_msg_length(LIQUID_FEC_CONV_V27P34, 1); i++) printf(" %02x", eo[i]); printf("\n");
    }

    /* ================= 7. Interleaver-Permutation je MCS ================= */
    printf("\n== INTERLEAVER ==\n");
    static int perm[NUM_MCS_SCHEMES][4096];
    for (int mcs = 0; mcs < NUM_MCS_SCHEMES; mcs++) {
        unsigned n = enc_len_mcs[mcs], nb = 8*n;
        uint8_t* in = calloc(n, 1); uint8_t* out = calloc(n, 1);
        for (unsigned b = 0; b < nb; b++) perm[mcs][b] = -1;
        for (unsigned b = 0; b < nb; b++) {            /* b = Eingangs-Bitindex (8*byte + k, k=0 ist MSB) */
            memset(in, 0, n); in[b/8] = 0x80 >> (b%8);
            interleaver_encode(bs->mcs_interlvr[mcs], in, out);
            int found = -1, cnt = 0;
            for (unsigned o = 0; o < nb; o++) if (out[o/8] & (0x80 >> (o%8))) { found = o; cnt++; }
            assert(cnt == 1 && perm[mcs][found] == -1);
            perm[mcs][found] = b;                      /* out_bit[found] = in_bit[b] */
        }
        /* Kontrolle 1: Zufallsdaten */
        int bad = 0;
        for (int it = 0; it < 20; it++) {
            for (unsigned i = 0; i < n; i++) in[i] = lcg8();
            interleaver_encode(bs->mcs_interlvr[mcs], in, out);
            for (unsigned o = 0; o < nb; o++) {
                unsigned ib = perm[mcs][o];
                if (((out[o/8] >> (7 - o%8)) & 1) != ((in[ib/8] >> (7 - ib%8)) & 1)) bad++;
            }
        }
        /* Kontrolle 2: interleaver_decode_soft ist die inverse Permutation auf dem Softbit-Feld */
        uint8_t* si = malloc(nb); uint8_t* so = malloc(nb);
        for (unsigned i = 0; i < nb; i++) si[i] = lcg8();
        interleaver_decode_soft(bs->mcs_interlvr[mcs], si, so);
        for (unsigned o = 0; o < nb; o++) if (so[perm[mcs][o]] != si[o]) bad++;
        unsigned fixed = 0; for (unsigned o = 0; o < nb; o++) if ((unsigned)perm[mcs][o] == o) fixed++;
        printf("mcs %d: n=%u Bytes, %u Bits, Bit-Permutation %s, Fixpunkte=%u\n", mcs, n, nb, bad ? "FEHLER" : "OK (encode + decode_soft)", fixed);
        char name[64]; snprintf(name, sizeof name, "interleaver_perm_mcs%d.txt", mcs);
        f = fopen_out(name);
        fprintf(f, "# MCS %d: interleaver_create(%u). Zeile p (0-basiert): Eingangs-Bitindex perm[p]; out_bit[p] = in_bit[perm[p]].\n"
                   "# Bitindex = 8*Byte + k, k=0 ist das MSB (= zuerst gesendetes Bit). Deinterleaver (Softbits): deint[perm[p]] = llr[p].\n", mcs, n);
        for (unsigned o = 0; o < nb; o++) fprintf(f, "%d\n", perm[mcs][o]);
        fclose(f);
        free(in); free(out); free(si); free(so);
    }

    /* ================= 8. Zellen-Reihenfolge (Mapping) ================= */
    /* DL: phy_map_dlslot/phy_ue_proc_slot benutzen first_symb = DLCTRL_LEN+2+(SLOT_LEN+1)*slot (= 4+15*slot),
     *     das Pilotmuster (gen_pilot_symbols) beginnt aber bei DLCTRL_LEN+SLOT_GUARD_INTERVAL+15*slot (= 3+15*slot).
     * UL: phy_map_ulslot/phy_bs_proc_slot: first_symb = 15*slot (+4 fuer slot>=2), deckungsgleich mit dem Pilotmuster. */
    printf("\n== CELL ORDER ==\n");
    for (int dir = 0; dir < 2; dir++) {
        f = fopen_out(dir ? "cell_order_ul_slot0.txt" : "cell_order_dl_slot0.txt");
        const uint8_t* ps = dir ? bs->pilot_symbols_rx : bs->pilot_symbols_tx;
        int first = dir ? 0 : DLCTRL_LEN+2, last = dir ? SLOT_LEN-1 : DLCTRL_LEN+2+(SLOT_LEN+1)-2;
        fprintf(f, "# Reihenfolge, in der phy_mod()/phy_demod_soft() die Zellen von %s-Daten-Slot 0 belegen (Symbole %d..%d).\n"
                   "# Andere Slots: Symbolindex + Slot-Offset (DL: +15*slot; UL: +15*slot, ab slot 2 zusaetzlich +4).\n"
                   "# cell_idx  subframe_symbol  liquid_sc_idx  pilot_symbol(1/0)\n", dir ? "UL" : "DL", first, last);
        int c = 0, np = 0, nn = 0;
        for (int s = first; s <= last; s++) {
            if (ps[s] == PILOT) np++; else nn++;
            for (int i = 0; i < nfft; i++)
                if ((ps[s] == NO_PILOT && subcarrier_alloc[i] != OFDMFRAME_SCTYPE_NULL) || subcarrier_alloc[i] == OFDMFRAME_SCTYPE_DATA)
                    fprintf(f, "%3d %2d %2d %d\n", c++, s, i, ps[s]);
        }
        fclose(f);
        printf("%s slot 0: Symbole %d..%d, davon %d Pilot-Symbole und %d Nicht-Pilot-Symbole -> %d verfuegbare Zellen (get_tbs_size rechnet mit 504)\n",
               dir ? "UL" : "DL", first, last, np, nn, c);
    }

    /* ================= 8b. Golden-Vektoren Steuerkanaele ================= */
    printf("\n== CONTROL CHANNEL GOLDEN VECTORS ==\n");
    { /* DLCTRL wie phy_assign_dlctrl_* + phy_map_dlctrl */
      uint8_t dd[4] = {2, 3, 0, 1}, ud[4] = {4, 0, 5, 0}, uc[2] = {6, 7};
      dlctrl_alloc_t buf[10]; memset(buf, 0, sizeof buf);
      for (int i = 0; i < NUM_SLOT; i += 2) { buf[i/2].h4 = dd[i]; buf[i/2].l4 = dd[i+1]; }
      for (int i = 0; i < NUM_SLOT; i += 2) { buf[NUM_SLOT/2+i/2].h4 = ud[i]; buf[NUM_SLOT/2+i/2].l4 = ud[i+1]; }
      for (int i = 0; i < NUM_ULCTRL_SLOT; i += 2) { buf[NUM_SLOT+i/2].h4 = uc[i]; buf[NUM_SLOT+i/2].l4 = uc[i+1]; }
      unsigned bsz = (2*NUM_SLOT+NUM_ULCTRL_SLOT)/2;
      buf[bsz].byte = crc_generate_key(LIQUID_CRC_8, (uint8_t*)buf, bsz);
      printf("DLCTRL dd={2,3,0,1} ud={4,0,5,0} uc={6,7}\n  roh+crc8  :"); for (unsigned i = 0; i <= bsz; i++) printf(" %02x", buf[i].byte);
      scramble_data((uint8_t*)buf, bsz+1);
      printf("\n  scrambled :"); for (unsigned i = 0; i <= bsz; i++) printf(" %02x", buf[i].byte);
      unsigned el = fec_get_enc_msg_length(LIQUID_FEC_CONV_V27, bsz+1); uint8_t e[32] = {0}, rp[64]; unsigned bw;
      fec_encode(bs->mcs_fec[0], bsz+1, (uint8_t*)buf, e);
      printf("\n  encoded   :"); for (unsigned i = 0; i < el; i++) printf(" %02x", e[i]);
      liquid_repack_bytes(e, 8, el, rp, 2, el*4, &bw);
      printf("\n  qpsk syms :"); for (unsigned i = 0; i < bw; i++) printf(" %u", rp[i]);
      unsigned total = 0;
      for (int s = 0; s < SUBFRAME_LEN; s++) memset(bs->txdata_f[0][s], 0, sizeof(float complex)*nfft);
      phy_mod(bs, 0, 0, nfft-1, 0, DLCTRL_LEN-1, 0, rp, el*4, &total);
      int z = 0; for (int s = 0; s < DLCTRL_LEN; s++) for (int i = 0; i < nfft; i++) if (subcarrier_alloc[i] == OFDMFRAME_SCTYPE_DATA && bs->txdata_f[0][s][i] == 0) z++;
      printf("\n  phy_mod: %u Zellen belegt, %d Daten-Zellen in Symbol 0..1 bleiben Null\n", total, z);
      for (int s = 0; s < SUBFRAME_LEN; s++) memset(bs->txdata_f[0][s], 0, sizeof(float complex)*nfft);
    }
    { /* Sync-Info wie phy_bs_write_sync_info: [rxgain, txgain, crc8], scrambled, V27, QPSK */
      uint8_t d[3] = {70, 0, 0}; d[2] = crc_generate_key(LIQUID_CRC_8, d, 2) & 0xFF;
      printf("SYNC-INFO rxgain=70 txgain=0\n  roh+crc8  : %02x %02x %02x", d[0], d[1], d[2]);
      scramble_data(d, 3);
      printf("\n  scrambled : %02x %02x %02x", d[0], d[1], d[2]);
      uint8_t e[8] = {0}, rp[32]; unsigned bw; fec_encode(bs->mcs_fec[0], 3, d, e);
      printf("\n  encoded   :"); for (int i = 0; i < 8; i++) printf(" %02x", e[i]);
      liquid_repack_bytes(e, 8, 8, rp, 2, 32, &bw);
      printf("\n  qpsk syms :"); for (unsigned i = 0; i < bw; i++) printf(" %u", rp[i]);
      printf("\n");
    }

    /* ================= 9. Golden-Vektoren TX-Kette DL-Slot 0 + Demap-Rueckweg ================= */
    printf("\n== TX CHAIN GOLDEN VECTORS (DL slot 0, subframe-buffer 0) ==\n");
    for (int mcs = 0; mcs < NUM_MCS_SCHEMES; mcs++) {
        unsigned bps = modem_get_bps(bs->mcs_modem[mcs]);
        unsigned tbs = get_tbs_size(bs, mcs)/8, enc_len = fec_get_enc_msg_length(bs->mcs_fec_scheme[mcs], tbs);
        uint8_t* pl = malloc(tbs); uint8_t* enc = calloc(enc_len, 1); uint8_t* il = malloc(enc_len);
        lcg_state = 0x1234 + mcs;
        for (unsigned i = 0; i < tbs - 2; i++) pl[i] = lcg8();
        unsigned crc = crc_generate_key(LIQUID_CRC_16, pl, tbs - 2);
        pl[tbs-2] = crc >> 8; pl[tbs-1] = crc & 0xFF;
        fec_encode(bs->mcs_fec[mcs], tbs, pl, enc);
        interleaver_encode(bs->mcs_interlvr[mcs], enc, il);
        int num_repacked = ceil(enc_len*8.0/bps); unsigned bw = 0;
        uint8_t* rp = malloc(num_repacked);
        liquid_repack_bytes(il, 8, enc_len, rp, bps, num_repacked, &bw);
        unsigned first_symb = DLCTRL_LEN+2+(SLOT_LEN+1)*0, last_symb = DLCTRL_LEN+2+(SLOT_LEN+1)*1-2, total = 0;
        for (int s = 0; s < SUBFRAME_LEN; s++) memset(bs->txdata_f[0][s], 0, sizeof(float complex)*nfft);
        phy_mod(bs, 0, 0, nfft-1, first_symb, last_symb, mcs, rp, num_repacked, &total);

        /* Rueckweg: ideale Zellen in den UE-rx-Puffer, phy_demod_soft wie phy_ue_proc_slot */
        for (int s = 0; s < SUBFRAME_LEN; s++) memcpy(ue->rxdata_f[s], bs->txdata_f[0][s], sizeof(float complex)*nfft);
        unsigned buf_len = 8*enc_len, wr = 0;
        uint8_t* llr = malloc(buf_len); uint8_t* marker = malloc(buf_len);
        memset(llr, 0x11, buf_len);
        phy_demod_soft(ue, 0, nfft-1, first_symb, last_symb, mcs, llr, buf_len, &wr);
        memcpy(marker, llr, buf_len);
        memset(llr, 0xEE, buf_len);
        phy_demod_soft(ue, 0, nfft-1, first_symb, last_symb, mcs, llr, buf_len, &wr);
        unsigned untouched = 0, first_unt = buf_len;
        for (unsigned i = 0; i < buf_len; i++) if (marker[i] == 0x11 && llr[i] == 0xEE) { untouched++; if (i < first_unt) first_unt = i; }
        printf("mcs %d: tbs=%u B enc=%u B repacked=%d (bw=%u) phy_mod written=%u | phy_demod_soft: written=%u von %u LLR, NICHT beschrieben: %u (ab Index %u)\n",
               mcs, tbs, enc_len, num_repacked, bw, total, wr, buf_len, untouched, first_unt);

        char name[64]; snprintf(name, sizeof name, "tv_dlslot0_mcs%d.txt", mcs);
        f = fopen_out(name);
        fprintf(f, "# Golden-Vektor TX-Kette (wie phy_map_dlslot, slot_nr=0), MCS %d\n", mcs);
        fprintf(f, "payload_incl_crc16 %u\n", tbs); for (unsigned i = 0; i < tbs; i++) fprintf(f, "%02x%s", pl[i], ((i+1)%32 && i+1 < tbs) ? "" : "\n");
        fprintf(f, "fec_encoded %u\n", enc_len); for (unsigned i = 0; i < enc_len; i++) fprintf(f, "%02x%s", enc[i], ((i+1)%32 && i+1 < enc_len) ? "" : "\n");
        fprintf(f, "interleaved %u\n", enc_len); for (unsigned i = 0; i < enc_len; i++) fprintf(f, "%02x%s", il[i], ((i+1)%32 && i+1 < enc_len) ? "" : "\n");
        fprintf(f, "repacked_symbols %d\n", num_repacked); for (int i = 0; i < num_repacked; i++) fprintf(f, "%u%s", rp[i], ((i+1)%32 && i+1 < num_repacked) ? " " : "\n");
        fprintf(f, "cells subframe_symbol liquid_sc re im   (txdata_f vor g_data-Skalierung; nur Nicht-NULL-Traeger)\n");
        for (unsigned s = first_symb; s <= last_symb; s++) for (int i = 0; i < nfft; i++)
            if (subcarrier_alloc[i] != OFDMFRAME_SCTYPE_NULL)
                fprintf(f, "%2u %2d % .9f % .9f\n", s, i, crealf(bs->txdata_f[0][s][i]), cimagf(bs->txdata_f[0][s][i]));
        fprintf(f, "llr_ideal %u   (phy_demod_soft auf ideale Zellen; 'xx' = von der C-Referenz NICHT beschrieben)\n", buf_len);
        for (unsigned i = 0; i < buf_len; i++) {
            if (marker[i] == 0x11 && llr[i] == 0xEE) fprintf(f, "xx"); else fprintf(f, "%02x", llr[i]);
            fprintf(f, "%s", ((i+1)%32 && i+1 < buf_len) ? " " : "\n");
        }
        fclose(f);
        free(pl); free(enc); free(il); free(rp); free(llr); free(marker);
    }
    return 0;
}
