// Referenzvektor-Generator fuer docs/04_liquid_dsp_algorithmen.md
// Linkt gegen den HAMNET-Fork von liquid-dsp (Commit a255462) und libfec (Commit b870f83).
// Build (Beispiel, Bibliotheken ausserhalb des Quellbaums gebaut):
//   gcc -O1 -o dump_liquid_ref dump_liquid_ref.c -I<liquid>/include -I<liquid> <liquid>/libliquid.a <libfec>/libfec.a -lfftw3f -lm
// Erzeugt im aktuellen Verzeichnis: s0_s1.txt, pilot_ms8.txt, const_*.txt, softtab_*.txt, il_perm_*.txt, fec_vectors.txt
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <complex.h>
#include "liquid.internal.h"
#define M 64
static void softtab(modem m, unsigned bps, const char*fn){
  unsigned Mq=1<<bps,P=4,i,j,k,l; unsigned char *tab=malloc(Mq*P); float complex c[256];
  for(i=0;i<Mq;i++)modem_modulate(m,i,&c[i]);
  for(i=0;i<Mq;i++)for(k=0;k<P;k++)tab[i*P+k]=Mq;   // wie modem_common.c:635-638 (unsigned char!)
  for(i=0;i<Mq;i++)for(k=0;k<P;k++){float dmin=1e9f; for(j=0;j<Mq;j++){int valid=1; if(i==j)valid=0; for(l=0;l<P;l++) if(tab[i*P+l]==j)valid=0; float dd=cabsf(c[i]-c[j]); if(dd<dmin&&valid){dmin=dd;tab[i*P+k]=j;}}}
  FILE*fp=fopen(fn,"w"); for(i=0;i<Mq;i++){fprintf(fp,"%u:",i); for(k=0;k<P;k++)fprintf(fp," %u",tab[i*P+k]); fprintf(fp,"\n");} fclose(fp); free(tab);
}
int main(){
  unsigned char p[M]; int i;
  for(i=0;i<M;i++)p[i]=OFDMFRAME_SCTYPE_NULL;
  for(i=0;i<20;i++)p[i]=OFDMFRAME_SCTYPE_DATA;
  for(i=0;i<20;i++)p[M-1-i]=OFDMFRAME_SCTYPE_DATA;
  for(i=2;i<20;i+=5){p[i]=OFDMFRAME_SCTYPE_PILOT;p[M-1-i]=OFDMFRAME_SCTYPE_PILOT;}
  float complex S0[M],s0[M],S1[M],s1[M]; unsigned int M_S0,M_S1;
  ofdmframe_init_S0(p,M,S0,s0,&M_S0); ofdmframe_init_S1(p,M,S1,s1,&M_S1);
  FILE*fp=fopen("s0_s1.txt","w");
  fprintf(fp,"# M_S0=%u M_S1=%u ; Spalten: k sctype S0[k] S1[k] re(s0[k]) im(s0[k]) re(s1[k]) im(s1[k])\n",M_S0,M_S1);
  for(i=0;i<M;i++)fprintf(fp,"%2d %d %+d %+d %+.9e %+.9e %+.9e %+.9e\n",i,p[i],(int)crealf(S0[i]),(int)crealf(S1[i]),crealf(s0[i]),cimagf(s0[i]),crealf(s1[i]),cimagf(s1[i]));
  fclose(fp);
  msequence ms=msequence_create_default(8); fp=fopen("pilot_ms8.txt","w"); for(i=0;i<255;i++)fprintf(fp,"%u\n",msequence_advance(ms)); fclose(fp);
  modulation_scheme sch[4]={LIQUID_MODEM_QPSK,LIQUID_MODEM_QAM16,LIQUID_MODEM_QAM64,LIQUID_MODEM_QAM256};
  for(int q=0;q<4;q++){ modem m=modem_create(sch[q]); unsigned bps=modem_get_bps(m); char fn[64]; sprintf(fn,"const_%u.txt",1u<<bps); fp=fopen(fn,"w");
    for(i=0;i<(1<<bps);i++){float complex y; modem_modulate(m,i,&y); fprintf(fp,"%3d %+.9e %+.9e\n",i,crealf(y),cimagf(y));} fclose(fp);
    if(bps>2){ sprintf(fn,"softtab_%u.txt",1u<<bps); softtab(m,bps,fn);} }
  unsigned sizes[7]={126,125,252,251,378,377,504};
  for(int s=0;s<7;s++){ unsigned n=sizes[s]; interleaver il=interleaver_create(n); unsigned char *a=malloc(n),*b=malloc(n),*sa=malloc(8*n),*sb=malloc(8*n);
    char fn[64]; sprintf(fn,"il_perm_%u.txt",n); fp=fopen(fn,"w"); fprintf(fp,"# Zeile i: Bitposition im verschachtelten Strom, an der Eingangsbit i (MSB-first) landet (interleaver_encode)\n");
    int bad=0;
    for(unsigned bit=0;bit<8*n;bit++){ memset(a,0,n); a[bit/8]=0x80>>(bit%8); interleaver_encode(il,a,b); int pos=-1; for(unsigned j=0;j<8*n;j++) if(b[j/8]&(0x80>>(j%8))) pos=j; fprintf(fp,"%d\n",pos);
      memset(sa,0,8*n); sa[pos]=200; interleaver_decode_soft(il,sa,sb); if(sb[bit]!=200)bad++; }
    fclose(fp); printf("il n=%u: decode_soft-Konsistenzfehler=%d\n",n,bad); free(a);free(b);free(sa);free(sb); }
  fp=fopen("fec_vectors.txt","w");
  { unsigned char d[8]={0x80,0x01,0xa5,0x5a,0xff,0x00,0x12,0x34}; unsigned char e[64]; fec f=fec_create(LIQUID_FEC_CONV_V27,NULL); unsigned n=fec_get_enc_msg_length(LIQUID_FEC_CONV_V27,8); fec_encode(f,8,d,e);
    fprintf(fp,"in : 80 01 a5 5a ff 00 12 34\nV27 (%u Bytes):",n); for(i=0;i<(int)n;i++)fprintf(fp," %02x",e[i]);
    f=fec_create(LIQUID_FEC_CONV_V27P34,NULL); n=fec_get_enc_msg_length(LIQUID_FEC_CONV_V27P34,8); fec_encode(f,8,d,e); fprintf(fp,"\nV27P34 (%u Bytes):",n); for(i=0;i<(int)n;i++)fprintf(fp," %02x",e[i]);
    fprintf(fp,"\ncrc8=%02x crc16=%04x (ueber die 8 Eingangsbytes)\n",crc_generate_key(LIQUID_CRC_8,d,8),crc_generate_key(LIQUID_CRC_16,d,8));
    unsigned char sc[8]; memcpy(sc,d,8); scramble_data(sc,8); fprintf(fp,"scramble:"); for(i=0;i<8;i++)fprintf(fp," %02x",sc[i]); fprintf(fp,"\n"); }
  fclose(fp);
  return 0;
}
