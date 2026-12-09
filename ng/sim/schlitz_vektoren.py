#!/usr/bin/env python3
"""schlitz_vektoren.py – Prüfvektoren für die RTL-Prüfstände von Sender und Empfänger des HNAP-NG-Datenschlitzes.

Quelle aller Erwartungswerte ist das bitgenaue Modell schlitz_fest.py (Satz FEST), für die Dekodierauskunft ldpc_fest.
Deterministisch über --start.

Aufruf:
  python3 schlitz_vektoren.py ORDNER [--start N] [--klein] [--ohne-aufnahmen]
      ORDNER            wird angelegt; vorhandene Dateien gleichen Namens werden überschrieben
      --start N         Startwert aller Zufallszahlen (Vorgabe 1)
      --klein           nur je ein Sender-, Empfänger- und Folgenfall (schneller Probelauf der Prüfstände)
      --ohne-aufnahmen  keine Fälle aus ng/funk/aufnahmen (dann braucht es scipy/funkversuch nicht)
  python3 schlitz_vektoren.py ORDNER --steuer [--start N] [--klein]
                        nur der Satz des Steuerbereichs (Form 1, ng_eq/ng_rx_slot) und des Steuerwort-Empfangs
                        (ng_sw_rx): Ordner sb_NNN/, sbfolge_NNN/sSS/, swr_NNN/ und faelle_steuer.txt (Kopf „Form 1“);
                        der Standardsatz (Form 0) ändert sich dadurch nicht und entsteht ohne --steuer wie bisher
  python3 schlitz_vektoren.py ORDNER --steuer --t3 [--start N] [--klein]
                        derselbe Satz mit Steuerworten im Kode T3 (C3: Dekoder ng_tbv, Dateien sw3_* statt sw_ring/
                        sw_u8/sw_sb/sw_vit; Kopf „T3“). Der Satz ohne --t3 bleibt Byte für Byte wie bisher.
  python3 schlitz_vektoren.py ORDNER --block [--start N] [--klein]
                        Satz der Formen 2 und 3 (Systemblock, Anfrage; ng_eq/ng_rx_slot) mit den Blockarten 1 und 2
                        (ng_sw_rx): Ordner bl_NNN/, blfolge_NNN/sSS/, bleq_NNN/, swb_NNN/ und faelle_block.txt (Kopf
                        „Formen 2 und 3“)
  python3 schlitz_vektoren.py ORDNER --c4 [--start N]
                        C4-Zusatzsatz vek_c4 (ng_ref_est, ng_rx_slot): Ordner c4_NNN/ mit getrenntem Kontext
                        (ktx_ein_c4.hex/ktx_aus_c4.hex = m, tau) und c4.hex (Kopf „C4“), Liste faelle_c4.txt
  python3 schlitz_vektoren.py --pruefe ORDNER     liest jeden Empfängerfall zurück (Strom, Kontext, Schalter), rechnet
                                                  ihn mit schlitz_fest neu und vergleicht Softwerte und Kontext; Fälle
                                                  der Form 1 und des Steuerwort-Empfangs mit allen ihren Dateien,
                                                  ebenso die Fälle der Formen 2/3 und der Blockarten 1/2

Python-Schnittstelle (für eigene Erzeuger der nächsten Agenten):
  sender_fall(ordner, nr, bits_f, ausst)                       → dict wie schlitz_fest.Sender.sende
  empfaenger_fall(ordner, nr, sr, si, n0, ktx, schalter, …)    → Ergebnis-dict von schlitz_fest.empfange (ein Schlitz)
  standardsatz(ordner, start, klein, aufnahmen)
  steuer_fall(ordner, sr, si, n0, ktx, maske, ek, associated, bc, t0)   → (Z von schlitz_fest.empfange_steuer,
                                                                           E von steuer_fest.empfang)
  sw_fall(ordner, soft, maske, ek, associated, bc)             → E (nur ng_sw_rx, Softwerte vorgegeben)
  steuersatz(ordner, start, klein, kode)                       kode "T2" (Vorgabe) | "T3"
  block_fall(ordner, form, sr, si, n0, ktx, t0, gesendet)      → (Z von schlitz_fest.empfange_block, R von
                                                                  steuer_fest.empfang_block)   Formen 2/3
  swb_fall(ordner, soft, blockart, gesendet)                   → R (nur ng_sw_rx, Blockart 1/2, Softwerte vorgegeben)
  eq_fall(ordner, form, Xr, Xi, e_blk, eref, Hr, Hi, nn, PH, vorw)   → Z von schlitz_fest.block_ab_d1 (nur ng_eq)
  blocksatz(ordner, start, klein)
  vek_c4(ordner, start)                                        C4: getrennter Kontext (m, tau), Zeitlagewächter, PUS

==================================================================================================== Dateiformat
Alle .hex-Dateien: eine Hexzahl je Zeile, ohne Präfix, Großbuchstaben, feste Stellenzahl je Datei (für $readmemh).
Vorzeichenbehaftete Werte im Zweierkomplement der angegebenen Breite. Bezeichnungen und Rechenvorschriften: Kopf von
schlitz_fest.py (E0, R1–R8, K, D1, E1–E3, S1–S5).
  „Skalar"   64 bit, 16 Stellen (Zweierkomplement), ein Wert je Zeile in der unten genannten Reihenfolge
  „Paar w"   ein komplexer Wert je Zeile, {Re, Im} je w bit: Re in den oberen, Im in den unteren w bit;
             Stellen = ⌈2w/4⌉ (w = 16: 8, w = 18: 9, w = 20: 10, w = 24: 12, w = 27: 14)
faelle.txt   eine Zeile je Fall im Klartext (Ordner, Art, Stufe, Bedingungen, Ergebnis)
C4 (nur Empfängerfälle mit getrenntem Kontext oder tau_sprung > 0, sonst fehlen die Dateien):
  ktx_ein_c4.hex, ktx_aus_c4.hex  Skalar: 0 m, 1 tau (Kontext(B, getrennt=True) von schlitz_fest.py)
  c4.hex      Skalar: 0 tau_sprung, 1 PUS, 2 sprung, 3 km, 4 sh_k, 5 PUA

Sender-Fälle tx_NNN/:
  info.hex    Skalar: 0 Stufe, 1 Qm, 2 E, 3 Aussteuerung, 4 EINHEIT, 5 Zahl der Werte in vor.hex (953), 6 in nach.hex (985),
              7 Zahl der Sättigungen auf s16 vor G33, 8 nach G33 (I und Q einzeln gezählt)
  bits.hex    E Zeilen, 1 Stelle: Bits in Sendereihenfolge f (Ausgang von ng_ldpc_enc)
  zellen.hex  520 Zeilen, Paar 20: Zellen in Zellreihenfolge (S1)
  x.hex       14·64 Zeilen, Paar 20: IFFT-Eingang, Symbol 0 … 13, je Symbol FFT-Platz 0 … 63 (S2)
  roh.hex     14·64 Zeilen, Paar 27: IFFT-Ausgang x[0 … 63] je Symbol, s27.8 (S3)
  vor.hex     953 Zeilen, Paar 16: Abtastwerte nach Fenster W1 und Wandlung auf s16 (S4); der Schlitz steht allein
              (Vorgänger- und Folgeperiode leer); Wert 952 ist der Auslauf des Fensters
  nach.hex    985 Zeilen, Paar 16: Ausgang des Tiefpasses G33 (S5); Wert n gehört zum Eingang n − 16
  nutz.hex    k/8 Zeilen, 2 Stellen: Nutzbytes, aus denen bits.hex kodiert wurde (ldpc_fest, rv0)

Empfänger-Fälle rx_NNN/ (ein Schlitz) und Folgen folge_NNN/sSS/ (Schlitze derselben Verbindung nacheinander, der
Kontext aus von sSS ist der Kontext ein von sSS+1; folge_NNN/info.hex: Skalar 0 = Zahl der Schlitze):
  info.hex    Skalar: 0 Stufe, 1 Qm, 2 E, 3 n0 (Index des Schlitzbeginns in strom.hex), 4 L (Zeilen von strom.hex),
              5 t0 (Abtastnummer des ersten Werts von strom.hex am Ringpuffer; job_end = t0 + n0 + 68·s + 65 mod 2^32),
              6 mitteln, 7 sh_max, 8 gerade, 9 komplex, 10 k/8 (0: Nutzdaten unbekannt), 11 dekodiert richtig
              (ldpc_fest auf soft_e, eine Sendung rv0; 0 auch bei unbekannten Nutzdaten), 12 Durchläufe, 13 Merker
  strom.hex   L Zeilen, Paar 16: Abtaststrom s16 I/Q (Eingang hnap_rx_ringbuf)
  ktx_ein.hex, ktx_aus.hex       Skalar: 0 n, 1 dtheta, 2 e, 3 nn, 4 cf_r, 5 cf_i
  ktx_ein_hg.hex, ktx_aus_hg.hex 22 Zeilen, Paar 18: gemittelter Kanal hg
  exp.hex     14 Zeilen, 1 Stelle: Blockexponent e_s je Fenster (res_exp von hnap_rx_load), Symbol 0 … 13
  roh.hex     64 Zeilen, Paar 16: Rohfenster R1 (Ausgang des Laders mit job_fft = 0, gemischt mit ktx_ein.dtheta)
  fft.hex     14·64 Zeilen, Paar 24: FFT-Ausgang je Symbol (Symbol 0 = Referenz), Platz 0 … 63, gemischt mit dtheta
  ref.hex     Skalar, Ergebnisse von ng_ref_est (R2–R7, K): 0 kor_r, 1 kor_i (c), 2 cm_r, 3 cm_i, 4 p_c, 5 dtheta, 6 cf_r, 7 cf_i,
              8 p_g, 9 verloren, 10 PG, 11 PU, 12 ct_r, 13 ct_i, 14 p_t, 15 tau8, 16 sh, 17 p_d, 18 dr_r, 19 dr_i, 20 nn,
              21 PH, 22 mh, 23 mn, 24 vn, 25 wahl
  y0.hex      44 Zeilen, Paar 18: Y0 je Träger (aufsteigend −22 … +22)
  hg.hex      22 Zeilen, Paar 18: Hg dieses Schlitzes;   hgm.hex  22 Zeilen, Paar 18: hg nach dem Kontextfilter
  hgp.hex     22 Zeilen, Paar 18: Hg';  hp.hex  44 Zeilen, Paar 18: H';  h.hex  44 Zeilen, Paar 18: H
  gk.hex      44 Zeilen, 9 Stellen (u36): |H|²;   gs.hex  44 Zeilen, 5 Stellen (u17)
  wien.hex    Skalar: 0 nh, 1 SZ
  y.hex       13·44 Zeilen, Paar 18: Y der Datensymbole (m = 0 … 12, je Symbol Träger aufsteigend)
  z.hex       13·44 Zeilen, Paar 18: z aller Träger;   zelle.hex  520 Zeilen, Paar 18: Zellpuffer (Zelle j)
  zp.hex      13 Zeilen, Paar 18: Pilotsummen
  eq.hex      Skalar, Ergebnisse von ng_eq (E1): 0 mu, 1 s_m, 2 SHL, 3 a0, 4 b0, 5 da, 6 db, 7 a, 8 b, 9 PD, 10 nd,
              11 R13, 12 R182, 13 S0_r, 14 S0_i, 15 S1_r, 16 S1_i, 17 g0_r, 18 g0_i, 19 g1_r, 20 g1_i
  sym.hex     13·8 Zeilen Skalar, je Datensymbol m: th, w, rest, phi, p_u, gamma, Gamma, 0
  c.hex, zr.hex, u.hex, d.hex   je 13 Zeilen, Paar 18: Dreher c_m, gedrehte Pilotsummen, u_m, d_m
  xy.hex      520 Zeilen, Paar 18: gedrehte Zellen (x, y);   g.hex  520 Zeilen, 5 Stellen (u17): G
  hart.hex    520 Zeilen, 2 Stellen: {hx[3:0], hy[3:0]} harter Index je Achse
  soft_schreib.hex  E Zeilen, 5 Stellen: Schreibfolge des Demappers in den Softwertpuffer, Zelle j aufsteigend, je
              Zelle Bit i = 0 … Qm−1: Wort = {Adresse[12:0], q[5:0]}, Adresse = i·1024 + j (schlitz_fest.PUFFER_ADRESSE)
  soft_e.hex  E Zeilen, 2 Stellen (s6): Softwerte in der Reihenfolge des Decoders, sb_idx = i·520 + j
  nutz.hex    k/8 Zeilen, 2 Stellen: gesendete Nutzbytes (fehlt, wenn unbekannt);  aus.hex: von ldpc_fest dekodierte Bytes

Steuerbereich (Form 1) sb_NNN/ und Folgen sbfolge_NNN/sSS/ (Rechenvorschrift: schlitz_fest.py Kopf „Form 1“ F0–F4,
steuer_fest.py Kopf S1–S7; Kontext aus von sSS = Kontext ein von sSS+1; sbfolge_NNN/info.hex: Skalar 0 = Zahl):
  info_sb.hex Skalar: 0 Form (1), 1 maske (job_maske), 2 vorw (job_vorw = ktx_ein.n ≥ 1), 3 n0 (Index des ersten Werts der
              Schutzzeit der SREF in strom.hex), 4 L, 5 t0 (wie oben; job_end = t0 + n0 + 68·d + 65 mod 2^32 mit d = 0
              für die SREF und −2, −1, +1 für SE0, SE1, SE2), 6 mitteln (0), 7 sh_max (2), 8 ek, 9 associated, 10 bc,
              11 Zahl der angenommenen Treffer, 12 verloren, 13 0
  strom.hex, ktx_ein*.hex, ktx_aus*.hex, roh.hex, ref.hex, y0.hex, hg.hex, hgm.hex, hgp.hex, hp.hex, h.hex, gk.hex,
              gs.hex, wien.hex   wie die Empfängerfälle (R-Teil nur mit dem SREF-Fenster; ktx_aus nach F4)
  exp.hex     4 Zeilen, 1 Stelle: Blockexponent e_ref, e_SE0, e_SE1, e_SE2
  fft.hex     4·64 Zeilen, Paar 24: FFT-Ausgang SREF, SE0 (d = −2), SE1 (−1), SE2 (+1), je Platz 0 … 63
  y.hex, z.hex  3·44 Zeilen, Paar 18: Y bzw. z der SE (s = 0 … 2, je SE Träger aufsteigend);  zelle.hex 120 Zeilen, Paar
              18 (Zelle j = 40·s + Lage);  zp.hex 3 Zeilen, Paar 19 (s19, Re oben, 10 Stellen)
  eq1.hex     Skalar, F2: schlitz_fest.F1_E1_FELDER = mu, s_m, SHL, PD, nd, AS_r, AS_i, a, S0_r, S0_i, S1_r, S1_i, X0_r, X0_i,
              X1_r, X1_i, NQ22, DEN0, nb0, mD0, R0, DEN1, nb1, mD1, R1, G0_r, G0_i, G1_r, G1_i
  se.hex      3·4 Zeilen Skalar, je SE s: φ_s, γ_s, Γ_s, 0
  c.hex, zr.hex, u.hex, d.hex   je 3 Zeilen, Paar 18: c_s, zr_s, u_s, d_s
  xy.hex      120 Zeilen, Paar 18;  g.hex 120 Zeilen, 5 Stellen (u17);  hart.hex 120 Zeilen, 2 Stellen {hx, hy}
  soft_schreib.hex  240 Zeilen, 5 Stellen: Schreibfolge des Demappers (Zelle j = 0 … 119 aufsteigend, je Zelle i = 0, 1):
              {Adresse[12:0] = i·1024 + j, q[5:0]} – das ist der Strom sw_w_addr/sw_w_data an ng_sw_rx (Naht §4)
  soft_e.hex  240 Zeilen, 2 Stellen (s6): Softwert q_e, e = 2j + i (Sendebit e der Folge SE0, SE1, SE2)
              Nicht gehörte SE: im Modell d_s = 0, also q = 0; Vergleich mit dem RTL nur für gehörte SE (Naht §4)
  Steuerwort-Empfang (ng_sw_rx, auch in swr_NNN/), Kandidat c = 0 … 4 (steuer_fest.KAND):
  sw_kand.hex 5·8 Zeilen Skalar, je c: ausgewertet, s0, n, block[35:0], Kennung K, Kennungsart (−1 kein Treffer, 0 ek,
              1 0xFFFF, 2 0xFFFE), angenommen, 0
  sw_ring.hex 5·72 Zeilen, 2 Stellen (s8): Ringsumme S_c[r]       sw_u8.hex  5·72 Zeilen, 2 Stellen: Softbit u8 je Ringplatz
  sw_sb.hex   5·444 Zeilen, 2 Stellen: Antwort auf die Softbit-Anforderung i = 0 … 443 des Viterbi (u8[sw_perm[…]])
  sw_vit.hex  5·27 Zeilen, 2 Stellen: Ausgabebytes des Viterbi (hnap_viterbi27, 222 Schritte)
  sw_treffer.hex  8 Zeilen je angenommenem Treffer, 2 Stellen: Nutzbytes des Pakets Typ 10 (Naht §7.6); leer ohne Treffer
  Nicht ausgewertete Kandidaten: ausgewertet 0, Ring 0, u8 und sw_sb 127, sw_vit 0, block 0, Kennung 0, Art −1.
Nur Steuerwort-Empfang swr_NNN/ (Softwerte vorgegeben, nicht gehörte SE mit beliebigen Werten belegt):
  info_swr.hex  Skalar: 0 maske, 1 ek, 2 associated, 3 bc, 4 Zahl der angenommenen Treffer
  soft_e.hex, soft_schreib.hex, sw_*.hex  wie oben
faelle_steuer.txt  eine Zeile je Fall im Klartext

T3 (Satz --steuer --t3; Rechenvorschrift steuer_fest.py Kopf „T3 und Blockarten“ T1–T5, Dekoder tbv_fest.py): die Fälle
sb_NNN/, sbfolge_NNN/sSS/ und swr_NNN/ wie oben mit Steuerworten im Kode T3 (Ring 108). Unterschiede:
  info_sb.hex    Wert 13 = 3 (Kode T3; im T2-Satz 0);   info_swr.hex  sechster Wert 5 = 3 (im T2-Satz nur fünf Werte)
  sw_kand.hex    je c der achte Wert = bester Endzustand des Dekoders (im T2-Satz 0)
  sw3_ring.hex   5·108 Zeilen, 2 Stellen (s8): Ringsumme S_c[r], r = 0 … 107
  sw3_soft.hex   5·108 Zeilen, 2 Stellen: Softbit-Wort {z, m[3:0]} je Ringplatz (Antwort an ng_tbv auf (Strom i, Kodebit
                 k): Platz sw_perm3[k] + 36·i)
  sw3_aus.hex    5·36 Zeilen, 2 Stellen: Ausgabepulse von ng_tbv in ihrer Folge, {tv_out_idx[5:0], tv_out_bit}
  sw_treffer.hex wie oben;  sw_ring/sw_u8/sw_sb/sw_vit entfallen.  Nicht ausgewertete Kandidaten: alles 0.

Formen 2 und 3 (Satz --block; Rechenvorschrift schlitz_fest.py Kopf „Formen 2 und 3“ G0–G4, steuer_fest.py T1–T5):
bl_NNN/ = ein Auftrag Form 2 (Systemblock, N = 9, Blockart 1) oder Form 3 (Anfrage, N = 4, Blockart 2) samt Empfang des
Blocks; blfolge_NNN/sSS/ = Aufträge derselben Verbindung nacheinander (UE: Steuerbereiche Form 1 mit T3-Worten und
Systemblöcke gemischt – ein Schritt ist ein Fall der Form 1, wenn er info_sb.hex enthält, sonst ein bl-Fall; Kontext aus
von sSS = Kontext ein von sSS+1; blfolge_NNN/info.hex: Skalar 0 = Zahl):
  info_bl.hex Skalar: 0 Form (2 | 3), 1 Blockart (1 | 2), 2 vorw (job_vorw = ktx_ein.n ≥ 1), 3 n0 (Index des ersten Werts
              der Schutzzeit des Referenzsymbols in strom.hex), 4 L, 5 t0 (job_end = t0 + n0 + 68·d + 65 mod 2^32 mit
              d = 0 für die Referenz und n + 1 für das Blocksymbol n), 6 mitteln (0), 7 sh_max (2), 8 N, 9 E = 80·N,
              10 gültig (crc_ok des Pakets Typ 11/12 = Prüfsumme stimmt ∧ block ≠ 0), 11 Prüfsumme stimmt, 12 verloren,
              13 block = gesendeter Block (0 auch, wenn nichts gesendet ist), 14 x0_sat, 15 Kontext ein ist das
              „Vorwissen Ablage 0“ der BS (ktx_ein: n = 1, alles andere 0; Naht C3 §4.1 sj_vorw0)
  strom.hex, ktx_ein*.hex, ktx_aus*.hex, roh.hex, ref.hex, y0.hex, hg.hex, hgm.hex, hgp.hex, hp.hex, h.hex, gk.hex,
              gs.hex, wien.hex   wie die Empfängerfälle (R-Teil nur mit dem Fenster der Referenz; ktx_aus nach G4)
  exp.hex     N + 1 Zeilen, 1 Stelle: Blockexponent der Referenz, dann der Blocksymbole 0 … N − 1
  fft.hex     (N + 1)·64 Zeilen, Paar 24: FFT-Ausgang Referenz, Blocksymbol 0 … N − 1, je Platz 0 … 63
  y.hex, z.hex  N·44 Zeilen, Paar 18;  zelle.hex 40·N Zeilen, Paar 18 (Zelle j = 40·n + Lage);  zp.hex N Zeilen, Paar 19
  eq1.hex     Skalar, G2: schlitz_fest.FB_E1_FELDER = die 29 Felder von eq1.hex der Form 1, dann x0_sat
  se.hex      N·4 Zeilen Skalar, je Blocksymbol n: φ_n, γ_n, Γ_n, D6_n
  c.hex, zr.hex, u.hex, d.hex   je N Zeilen, Paar 18
  xy.hex      40·N Zeilen, Paar 18;  g.hex 40·N Zeilen, 5 Stellen (u17);  hart.hex 40·N Zeilen, 2 Stellen {hx, hy}
  soft_schreib.hex  80·N Zeilen, 5 Stellen: {Adresse[12:0] = i·1024 + j, q[5:0]}, Zelle j aufsteigend, je Zelle i = 0, 1 –
              der Strom sw_w_addr/sw_w_data an ng_sw_rx (Naht C3 §4.2)
  soft_e.hex  80·N Zeilen, 2 Stellen (s6): Softwert q_e, e = 2j + i (Sendebit e des Blocks)
  Empfang des Blocks (ng_sw_rx Blockart 1/2, auch in swb_NNN/):
  swb_erg.hex   Skalar: 0 Blockart, 1 K, 2 L, 3 E, 4 Prüfsumme stimmt, 5 block = 0, 6 gültig (= 4 ∧ ¬5), 7 bester
                Endzustand, 8 block (K bit, vorzeichenlos in 64 bit)
  swb_ring.hex  L Zeilen, 2 Stellen (s8): Ringsumme S[r];   swb_soft.hex  L Zeilen, 2 Stellen: Softbit-Wort {z, m[3:0]}
  swb_aus.hex   K Zeilen, 2 Stellen: Ausgabepulse von ng_tbv in ihrer Folge, {tv_out_idx[5:0], tv_out_bit}
  swb_bytes.hex 8 bzw. 5 Zeilen, 2 Stellen: Nutzbytes des Pakets Typ 11 bzw. 12 (Naht C3 §10 Nr. 2, 3)
Nur ng_eq bleq_NNN/ (Eingänge von ng_eq vorgegeben, kein Abtaststrom; für Sättigungen, die ein Strom nicht erreicht –
X0 am Anschlag (x0_sat = 1, nur Form 2), G0 und u gesättigt, DEN an der Untergrenze; gerechnet mit
schlitz_fest.block_ab_d1):
  info_bleq.hex Skalar: 0 Form, 1 vorw, 2 N, 3 x0_sat, 4 e_ref, 5 SZ, 6 nn, 7 PH
  exp.hex (N + 1 Zeilen, e_ref zuerst), fft.hex ((N + 1)·64 Zeilen, die ersten 64 = Referenz sind 0), h.hex, gk.hex, gs.hex,
  wien.hex (nh, SZ) als Eingänge; y, z, zelle, zp, eq1, se, c, zr, u, d, xy, g, hart, soft_schreib, soft_e wie bei bl_NNN
Nur Empfang des Blocks swb_NNN/ (Softwerte vorgegeben):
  info_swb.hex  Skalar: 0 Blockart, 1 E, 2 gültig, 3 block = gesendeter Block
  soft_e.hex, soft_schreib.hex, swb_*.hex  wie oben
faelle_block.txt  eine Zeile je Fall im Klartext
"""
import os
import sys

sys.dont_write_bytecode = True
import numpy as np

import ldpc_fest as lf
import schlitz_fest as sf
import stufen
from qam import QAM
from schlitz import RAND, kanal

HIER = os.path.dirname(os.path.abspath(__file__))
SL = sf._SL
REF_FELDER = ["kor_r", "kor_i", "cm_r", "cm_i", "p_c", "dtheta", "cf_r", "cf_i", "p_g", "verloren", "PG", "PU", "ct_r", "ct_i", "p_t",
              "tau8", "sh", "p_d", "dr_r", "dr_i", "nn", "PH", "mh", "mn", "vn", "wahl"]
EQ_FELDER = ["mu", "s_m", "SHL", "a0", "b0", "da", "db", "a", "b", "PD", "nd", "R13", "R182", "S0_r", "S0_i", "S1_r", "S1_i",
             "g0_r", "g0_i", "g1_r", "g1_i"]
SYM_FELDER = ["th", "w", "rest", "phi", "p_u", "gamma", "Gamma"]
KTX_FELDER = ["n", "dtheta", "e", "nn", "cfr", "cfi"]


# ---------------------------------------------------------------------------------------------------- Schreiben
def _schreibe(pfad, worte, bits):
    st = (bits + 3) // 4
    m = (1 << bits) - 1
    with open(pfad, "w") as f:
        f.write("".join("%0*X\n" % (st, int(w) & m) for w in worte))


def skalar(pfad, werte):
    _schreibe(pfad, [int(v) for v in werte], 64)


def paar(pfad, re, im, w):
    m = (1 << w) - 1
    _schreibe(pfad, [((int(a) & m) << w) | (int(b) & m) for a, b in zip(np.ravel(re), np.ravel(im))], 2 * w)


def lies(pfad, bits=None):
    aus = [int(z, 16) for z in open(pfad).read().split()]
    if bits:
        aus = [v - (1 << bits) if v >> (bits - 1) else v for v in aus]
    return aus


def lies_paar(pfad, w):
    v = lies(pfad)
    m = (1 << w) - 1

    def vz(x):
        return x - (1 << w) if x >> (w - 1) else x
    return np.array([vz((x >> w) & m) for x in v], dtype=np.int64), np.array([vz(x & m) for x in v], dtype=np.int64)


def ktx_schreibe(ordner, name, k):
    skalar(os.path.join(ordner, name + ".hex"), [int(getattr(k, f)[0]) for f in KTX_FELDER])
    if getattr(k, "m", None) is not None:                       # C4: getrennter Kontext
        skalar(os.path.join(ordner, name + "_c4.hex"), [int(k.m[0]), int(k.tau[0])])
    # Der Kontext hält hg als s(WY) (schlitz_fest.py sättigt hg' beim Schreiben, wie kout_hg in ng_ref_est.v); ein Wert
    # außerhalb liefe in der Datei um und wechselte das Vorzeichen (so bis 2026-11-27 bei +2^17) – hier abbrechen.
    g = 1 << (sf.FEST.w_y - 1)
    assert all(-g <= int(v) < g for v in np.concatenate([k.hgr[0], k.hgi[0]])), "Kontext hg außerhalb s(WY)"
    paar(os.path.join(ordner, name + "_hg.hex"), k.hgr[0], k.hgi[0], sf.FEST.w_y)


def ktx_lies(ordner, name):
    c4 = os.path.join(ordner, name + "_c4.hex")
    k = sf.Kontext(1, getrennt=os.path.isfile(c4))
    if k.m is not None:
        m, tau = lies(c4, 64)
        k.m[0], k.tau[0] = m, tau
    v = lies(os.path.join(ordner, name + ".hex"), 64)
    for f, x in zip(KTX_FELDER, v):
        setattr(k, f, np.array([x], dtype=np.int64))
    r, i = lies_paar(os.path.join(ordner, name + "_hg.hex"), sf.FEST.w_y)
    k.hgr, k.hgi = r[None, :], i[None, :]
    return k


# ---------------------------------------------------------------------------------------------------- Fälle
def sender_fall(ordner, nr, bits_f, ausst=sf.AUSSTEUERUNG, nutzbits=None):
    """Ein Sender-Fall. bits_f (E,) in Sendereihenfolge."""
    os.makedirs(ordner, exist_ok=True)
    qm, k, e = stufen.groessen(nr)
    snd = sf.Sender(ausst)
    s = snd.sende(qm, np.asarray(bits_f)[None, :])
    vr, vi = snd.fenster(s["roh_r"], s["roh_i"], begrenzen=False)
    wr, wi = snd.tiefpass(sf.sat(vr, 16), sf.sat(vi, 16), begrenzen=False)
    n_vor = int((np.abs(vr) > 32767).sum() + (np.abs(vi) > 32767).sum() - (vr == -32768).sum() - (vi == -32768).sum())
    n_nach = int((np.abs(wr) > 32767).sum() + (np.abs(wi) > 32767).sum() - (wr == -32768).sum() - (wi == -32768).sum())
    skalar(os.path.join(ordner, "info.hex"), [nr, qm, e, ausst, snd.einheit, s["vor_i"].shape[1], s["nach_i"].shape[1], n_vor, n_nach])
    _schreibe(os.path.join(ordner, "bits.hex"), bits_f, 1)
    paar(os.path.join(ordner, "zellen.hex"), s["zelle_i"][0], s["zelle_q"][0], sf.W_ZELLE)
    paar(os.path.join(ordner, "x.hex"), s["X_r"][0], s["X_i"][0], sf.W_ZELLE)
    paar(os.path.join(ordner, "roh.hex"), s["roh_r"][0], s["roh_i"][0], sf.W_IFFT)
    paar(os.path.join(ordner, "vor.hex"), s["vor_i"][0], s["vor_q"][0], 16)
    paar(os.path.join(ordner, "nach.hex"), s["nach_i"][0], s["nach_q"][0], 16)
    if nutzbits is not None:
        _schreibe(os.path.join(ordner, "nutz.hex"), lf.bits_zu_bytes(nutzbits), 8)
    s["n_vor"], s["n_nach"] = n_vor, n_nach
    return s


def empfaenger_fall(ordner, nr, sr, si, n0, ktx, schalter=None, nutzbits=None, t0=0):
    """Ein Empfänger-Fall (ein Schlitz). sr, si (L,) s16; ktx Kontext ein (B = 1). → Ergebnis von schlitz_fest.empfange"""
    os.makedirs(ordner, exist_ok=True)
    p = lambda n: os.path.join(ordner, n)
    sch = dict(mitteln=1, sh_max=2, gerade=1, komplex=1)
    sch.update(schalter or {})
    qm, k, e = stufen.groessen(nr)
    sr = np.asarray(sr, dtype=np.int64)[None, :]
    si = np.asarray(si, dtype=np.int64)[None, :]
    Z = sf.empfange(sr, si, n0, qm, ktx, **sch)
    dec, its, merker = sf.dekodiere(nr, Z["soft"])
    richtig = int(nutzbits is not None and (dec[0] == nutzbits).all())
    P = sf.FEST
    skalar(p("info.hex"), [nr, qm, e, n0, sr.shape[1], t0, sch["mitteln"], sch["sh_max"], sch["gerade"], sch["komplex"],
                           k // 8 if nutzbits is not None else 0, richtig, int(its[0]), int(merker[0])])
    paar(p("strom.hex"), sr[0], si[0], 16)
    if getattr(ktx, "m", None) is not None or sch.get("tau_sprung", 0):
        skalar(p("c4.hex"), [int(sch.get("tau_sprung", 0)), int(Z["PUS"][0]), int(Z["sprung"][0]), int(Z["km"][0]),
                             int(Z["sh_k"][0]), int(Z["PUA"][0])])
    ktx_schreibe(ordner, "ktx_ein", ktx)
    ktx_schreibe(ordner, "ktx_aus", Z["ktx"])
    _schreibe(p("exp.hex"), Z["e"][0], 4)
    paar(p("roh.hex"), Z["roh_r"][0], Z["roh_i"][0], 16)
    paar(p("fft.hex"), np.concatenate([Z["X0r"][0][None], Z["Xr"][0]]), np.concatenate([Z["X0i"][0][None], Z["Xi"][0]]), sf.W_FFT)
    skalar(p("ref.hex"), [int(Z[f][0]) for f in REF_FELDER])
    paar(p("y0.hex"), Z["Y0r"][0], Z["Y0i"][0], P.w_y)
    paar(p("hg.hex"), Z["Hg_r"][0], Z["Hg_i"][0], P.w_y)
    paar(p("hgm.hex"), Z["hg_r"][0], Z["hg_i"][0], P.w_y)
    paar(p("hgp.hex"), Z["Hgp_r"][0], Z["Hgp_i"][0], P.w_y)
    paar(p("hp.hex"), Z["Hp_r"][0], Z["Hp_i"][0], P.w_y)
    paar(p("h.hex"), Z["H_r"][0], Z["H_i"][0], P.w_y)
    _schreibe(p("gk.hex"), Z["gk"][0], 36)
    _schreibe(p("gs.hex"), Z["gs"][0], 17)
    skalar(p("wien.hex"), [int(Z["nh"][0]), int(Z["SZ"][0])])
    paar(p("y.hex"), Z["Yr"][0], Z["Yi"][0], P.w_y)
    paar(p("z.hex"), Z["z_r"][0], Z["z_i"][0], P.w_z)
    paar(p("zelle.hex"), Z["zelle_r"][0], Z["zelle_i"][0], P.w_z)
    paar(p("zp.hex"), Z["zp_r"][0], Z["zp_i"][0], P.w_z)
    skalar(p("eq.hex"), [int(Z[f][0]) for f in EQ_FELDER])
    skalar(p("sym.hex"), [v for m in range(sf.NDAT) for v in [int(Z[f][0][m]) for f in SYM_FELDER] + [0]])
    paar(p("c.hex"), Z["c_r"][0], Z["c_i"][0], sf.W_DREH)
    paar(p("zr.hex"), Z["zr_r"][0], Z["zr_i"][0], P.w_z)
    paar(p("u.hex"), Z["u_r"][0], Z["u_i"][0], sf.W_DREH)
    paar(p("d.hex"), Z["d_r"][0], Z["d_i"][0], sf.W_DREH)
    paar(p("xy.hex"), Z["x"][0], Z["y"][0], P.w_z)
    _schreibe(p("g.hex"), Z["G"][0], 17)
    _schreibe(p("hart.hex"), (Z["hx"][0] << 4) | Z["hy"][0], 8)
    soft = Z["soft"][0]
    _schreibe(p("soft_schreib.hex"), [(sf.pufferadresse(i, j) << 6) | (int(soft[i * sf.ZELLEN + j]) & 0x3F)
                                      for j in range(sf.ZELLEN) for i in range(qm)], 19)
    _schreibe(p("soft_e.hex"), soft, 6)
    _schreibe(p("aus.hex"), lf.bits_zu_bytes(dec[0]), 8)
    if nutzbits is not None:
        _schreibe(p("nutz.hex"), lf.bits_zu_bytes(nutzbits), 8)
    Z["_richtig"], Z["_its"] = richtig, int(its[0])
    return Z


def kette(rng, nr, esn0, pegel=0.0, versatz=0, cfo=0.0, wege=None, vorlauf=0, phase=None):
    """Zufallsnutzbits → Gleitkomma-Sender → schlitz.kanal → s16-Strom. → (Nutzbits, sr, si, n0)"""
    kd = sf.kode(nr)
    bits = rng.integers(0, 2, kd.k, dtype=np.uint8)
    x = SL.sende(QAM(kd.qm).moduliere(kd.sende_f(kd.kodiere(bits[None, :]), 0)))
    r, _ = kanal(x, rng, esn0, versatz=versatz, cfo_hz=cfo, wege=wege, rueck=SL.rueck, n_seite=stufen.N_SEITE)
    if phase is not None:
        r = r * np.exp(2j * np.pi * phase)
    if vorlauf:
        sig = np.sqrt(10 ** (-esn0 / 10) * 64 / 44 / 2)
        r = np.concatenate([sig * (rng.standard_normal((1, vorlauf)) + 1j * rng.standard_normal((1, vorlauf))), r], axis=1)
    sr, si = sf.strom_aus_gleit(r, pegel)
    return bits, sr[0], si[0], RAND + vorlauf


def standardsatz(ordner, start=1, klein=False, aufnahmen=True):
    os.makedirs(ordner, exist_ok=True)
    liste = []
    rng = np.random.default_rng([4242, start])
    # ------------------------------------------------------------ Sender: alle 15 Stufen, dazu Grenzfälle
    tx_faelle = [(nr, "zufall") for nr in range(15)] + [(14, "spitze"), (0, "null"), (4, "eins")]
    if klein:
        tx_faelle = [(10, "zufall")]
    for n, (nr, art) in enumerate(tx_faelle):
        kd = sf.kode(nr)
        if art == "zufall":
            bits = rng.integers(0, 2, kd.k, dtype=np.uint8)
            f = kd.sende_f(kd.kodiere(bits[None, :]), 0)[0]
        else:
            bits = None
            if art == "null":
                f = np.zeros(kd.e, dtype=np.uint8)
            elif art == "eins":
                f = np.ones(kd.e, dtype=np.uint8)
            else:                                  # alle Zellen am äußersten Punkt mit gleichem Vorzeichen: große Spitzen
                f = np.tile(np.array([0, 0, 1, 1, 1, 1, 1, 1], dtype=np.uint8), sf.ZELLEN)
        s = sender_fall(os.path.join(ordner, "tx_%03d" % n), nr, f, nutzbits=bits)
        liste.append("tx_%03d Sender Stufe %2d %-11s %-7s Sättigungen vor/nach G33 %d/%d, Spitze nach G33 %d" % (
            n, nr, stufen.STUFEN[nr][2], art, s["n_vor"], s["n_nach"], max(np.abs(s["nach_i"]).max(), np.abs(s["nach_q"]).max())))
    # ------------------------------------------------------------ Empfänger: einzelne Schlitze ohne Vorwissen
    S = sf.Kontext
    #          Stufe Es/N0 Pegel Zeit Ablage  Wege   Vorlauf Schalter                      t0
    rx_faelle = [(2, 8.0, 0.0, 0, 0.0, None, 0, {}, 0),
                 (7, 16.0, 0.0, 0, 120.0, None, 37, {}, 1000),
                 (10, 21.0, 0.0, 0, -75.0, None, 130, {}, (1 << 32) - 500),
                 (14, 28.0, 0.0, 0, 30.0, None, 5, {}, 77),
                 (0, -0.5, -6.0, 0, 210.0, None, 250, {}, 123456),
                 (0, -2.5, -6.0, 0, -330.0, None, 11, {}, 5),
                 (4, 5.5, -6.0, 0, 0.0, None, 64, {}, 9),
                 (5, 7.5, 0.0, 1, 50.0, None, 3, {}, 2 ** 31 - 300),
                 (10, 16.5, 0.0, 0, 20.0, None, 91, {}, 400),
                 (14, 23.5, 0.0, 0, -10.0, None, 17, {}, 808),
                 (13, 30.0, -24.0, 0, 0.0, None, 8, {}, 0),
                 (10, 30.0, -42.0, 0, 100.0, None, 8, {}, 0),
                 (14, 30.0, 6.0, 0, 0.0, None, 8, {}, 0),
                 (0, 3.0, 6.0, 0, 150.0, None, 8, {}, 0),
                 (7, 20.0, 0.0, -2, 0.0, None, 20, {}, 0),
                 (7, 20.0, 0.0, 2, 0.0, None, 20, {}, 0),
                 (12, 30.0, 0.0, 0, 400.0, None, 20, {}, 0),
                 (12, 30.0, 0.0, 0, -400.0, None, 20, {}, 0),
                 (2, 20.0, 0.0, 0, 3300.0, None, 20, {}, 0),
                 (2, 20.0, 0.0, 0, -3800.0, None, 20, {}, 0),
                 (10, 28.0, 0.0, 0, 60.0, [(0, 1.0), (2, 1.0)], 20, {}, 0),
                 (5, 20.0, 0.0, 1, -60.0, [(0, 1.0), (1, 0.5), (2, 0.25)], 20, {}, 0),
                 (10, 22.0, 0.0, 0, 250.0, None, 20, {"komplex": 0}, 0),
                 (10, 22.0, 0.0, 0, 250.0, None, 20, {"gerade": 0}, 0),
                 (14, 28.0, 0.0, 0, 90.0, None, 20, {"komplex": 0, "gerade": 0}, 0)]
    if klein:
        rx_faelle = rx_faelle[2:3]
    nrx = 0
    for nr, esn0, pegel, versatz, cfo, wege, vorlauf, sch, t0 in rx_faelle:
        bits, sr, si, n0 = kette(rng, nr, esn0, pegel, versatz, cfo, wege, vorlauf)
        Z = empfaenger_fall(os.path.join(ordner, "rx_%03d" % nrx), nr, sr, si, n0, S(1), sch, bits, t0)
        liste.append("rx_%03d Empfänger Stufe %2d %-11s Es/N0 %5.1f dB Pegel %+5.1f dB Zeitlage %+d Ablage %+6.0f Hz Wege %s Schalter %s"
                     " | e_ref %d tau8 %d wahl %d dekodiert %d Durchläufe %d" % (
                         nrx, nr, stufen.STUFEN[nr][2], esn0, pegel, versatz, cfo, wege or "1", sch or "Vorgabe",
                         Z["e"][0, 0], Z["tau8"][0], Z["wahl"][0], Z["_richtig"], Z["_its"]))
        nrx += 1
    if not klein:
        # Grenzfälle ohne Sendesignal: Nullstrom, kleinstes Signal, Vollausschlag (Sättigungen, Division durch 0)
        L = 1000
        for art, nr in (("null", 2), ("null", 14), ("eins", 7), ("voll", 14), ("voll", 0), ("rauschen", 10)):
            if art == "null":
                sr, si = np.zeros(L, dtype=np.int64), np.zeros(L, dtype=np.int64)
            elif art == "eins":
                sr, si = rng.integers(-1, 2, L), rng.integers(-1, 2, L)
            elif art == "voll":
                sr, si = rng.choice([-32768, 32767], L), rng.choice([-32768, 32767], L)
            else:
                sr, si = rng.integers(-32768, 32768, L), rng.integers(-32768, 32768, L)
            Z = empfaenger_fall(os.path.join(ordner, "rx_%03d" % nrx), nr, sr, si, 24, S(1), {}, None, 0)
            liste.append("rx_%03d Empfänger Stufe %2d %-11s Grenzfall %s (kein Sendesignal) | e_ref %d nh %d SZ %d SHL %d" % (
                nrx, nr, stufen.STUFEN[nr][2], art, Z["e"][0, 0], Z["nh"][0], Z["SZ"][0], Z["SHL"][0]))
            nrx += 1
        # Festkomma-Sender → Empfänger ohne Rauschen (verbindet die Sender- mit den Empfängervektoren), je Modulation
        for nr in (1, 6, 11, 14):
            kd = sf.kode(nr)
            bits = rng.integers(0, 2, kd.k, dtype=np.uint8)
            s = sf.Sender().sende(kd.qm, kd.sende_f(kd.kodiere(bits[None, :]), 0))
            sr = np.zeros(1100, dtype=np.int64)
            si = np.zeros(1100, dtype=np.int64)
            sr[40:40 + 985], si[40:40 + 985] = s["nach_i"][0], s["nach_q"][0]
            Z = empfaenger_fall(os.path.join(ordner, "rx_%03d" % nrx), nr, sr, si, 56, S(1), {}, bits, 0)
            liste.append("rx_%03d Empfänger Stufe %2d %-11s Festkomma-Sender ohne Rauschen (n0 = 40 + 16) | dekodiert %d Durchläufe %d" % (
                nrx, nr, stufen.STUFEN[nr][2], Z["_richtig"], Z["_its"]))
            nrx += 1
    # ------------------------------------------------------------ Folgen mit Kontext
    #             Stufe Es/N0  Schlitze  Schalter                 Pegel je Schlitz        Sprung bei
    folgen = [(10, 17.0, 8, {}, (0.0, -4.0, -7.0, 1.0), None),
              (0, -1.5, 8, {"sh_max": 3, "gerade": 0}, (-6.0,), None),
              (14, 24.0, 6, {"komplex": 0}, (0.0,), None),
              (7, 12.0, 6, {"mitteln": 0, "sh_max": 1}, (0.0,), None),
              (2, 12.0, 10, {}, (0.0,), 4)]
    if klein:
        folgen = folgen[:1]
    for nf, (nr, esn0, anz, sch, pegel, sprung) in enumerate(folgen):
        fo = os.path.join(ordner, "folge_%03d" % nf)
        os.makedirs(fo, exist_ok=True)
        skalar(os.path.join(fo, "info.hex"), [anz])
        k = S(1)
        cfo = float(rng.uniform(-400, 400))
        txt = []
        for t in range(anz):
            bits, sr, si, n0 = kette(rng, nr, esn0, pegel[t % len(pegel)], 0, cfo, None, int(rng.integers(0, 60)), phase=rng.random())
            if sprung is not None and t == sprung:
                k.dtheta = sf.wrap(k.dtheta + int(round((1 << 32) / sf.SYM)), 32)          # +3765 Hz: Mehrdeutigkeit
            Z = empfaenger_fall(os.path.join(fo, "s%02d" % t), nr, sr, si, n0, k, sch, bits, 0)
            k = Z["ktx"]
            txt.append("%d%s" % (Z["_richtig"], "v" if Z["verloren"][0] else ""))
        liste.append("folge_%03d Folge Stufe %2d %-11s Es/N0 %5.1f dB %d Schlitze Ablage %+.0f Hz Schalter %s Pegel %s%s | dekodiert je Schlitz"
                     " (v = verloren gemeldet): %s; Zähler am Ende %d" % (
                         nf, nr, stufen.STUFEN[nr][2], esn0, anz, cfo, sch or "Vorgabe", pegel,
                         "" if sprung is None else ", Kontext vor Schlitz %d um +3765 Hz verstellt" % sprung, " ".join(txt), k.n[0]))
    # ------------------------------------------------------------ echte Aufnahmen
    if aufnahmen and not klein:
        import json
        import funkversuch as fv
        for datei, wahl in (("flach_nennpegel", (0, 4, 7, 10, 13, 14)), ("leiter_7", (0, 2, 9, 12))):
            meta = json.load(open(os.path.join(HIER, "..", "funk", "laeufe", datei + ".json")))
            auf = fv.lade(os.path.join(HIER, "..", "funk", "aufnahmen", datei + ".txt.gz"))
            pl = fv.plan(meta)
            auf = (np.clip(np.round(auf.real - auf.real.mean(axis=1, keepdims=True)), -32768, 32767)
                   + 1j * np.clip(np.round(auf.imag - auf.imag.mean(axis=1, keepdims=True)), -32768, 32767))
            offen = list(wahl)
            for i in range(len(auf)):
                p, g = fv.zykluslage(auf[i])
                r, ganz, _ = fv.schneide(auf[i], p, 0)
                if not ganz or g <= 1.5:
                    continue
                m = fv.marke_lies(fv.empfange(0, r[None, :])[0][0])
                if m is None or m[2] >= len(pl) or pl[m[2]] != (m[0], m[1]):
                    continue
                for j in range(1, 8):
                    r, ganz, davor = fv.schneide(auf[i], p, j)
                    l = m[2] - 1 if davor else m[2]
                    if not ganz or l < 0:
                        continue
                    t, s = pl[l]
                    nr = fv.TYPEN[t][j - 1]
                    if nr in offen:
                        offen.remove(nr)
                        Z = empfaenger_fall(os.path.join(ordner, "rx_%03d" % nrx), nr, r.real, r.imag, RAND, S(1), {}, fv.nutz(t, j), 0)
                        liste.append("rx_%03d Empfänger Stufe %2d %-11s Aufnahme %s Nr. %d Schlitz %d (Gleichanteil abgezogen) | e_ref %d tau8 %d"
                                     " Ablage %+.0f Hz wahl %d dekodiert %d Durchläufe %d" % (
                                         nrx, nr, stufen.STUFEN[nr][2], datei, i, j, Z["e"][0, 0], Z["tau8"][0],
                                         float(sf.ablage_hz(Z["dtheta"][0])), Z["wahl"][0], Z["_richtig"], Z["_its"]))
                        nrx += 1
                if not offen:
                    break
    with open(os.path.join(ordner, "faelle.txt"), "w") as f:
        f.write("\n".join(liste) + "\n")
    return liste


# ---------------------------------------------------------------------------------------------------- Form 1, ng_sw_rx
def _sw_schreibe(p, E, soft):
    """Dateien des Steuerwort-Empfangs (Kopf „Dateiformat“) für Block 0 des Ergebnisses E von steuer_fest.empfang"""
    import steuer_fest as sw
    _schreibe(p("soft_e.hex"), soft, 6)
    _schreibe(p("soft_schreib.hex"), [(sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
                                      for j in range(sf.F1_ZELLEN) for i in range(2)], 19)
    if E.get("kode") == "T3":                                               # C3: Kode T3, Dekoder ng_tbv (Kopf „T3“)
        skalar(p("sw_kand.hex"), _kand_t3(E))
        _schreibe(p("sw3_ring.hex"), E["ring"][0].ravel(), 8)
        _schreibe(p("sw3_soft.hex"), E["zm"][0].ravel(), 8)
        _schreibe(p("sw3_aus.hex"), _aus_t3(E), 8)
        _schreibe(p("sw_treffer.hex"), sw.treffer_bytes(E, 0), 8)
        return
    kand = []
    for c, (s0, n) in enumerate(sw.KAND):
        kand += [int(E["aus"][0, c]), s0, n, int(E["block"][0, c]), int(E["kenn"][0, c]), int(E["art"][0, c]),
                 int(E["ang"][0, c]), 0]
    skalar(p("sw_kand.hex"), kand)
    _schreibe(p("sw_ring.hex"), E["ring"][0].ravel(), 8)
    _schreibe(p("sw_u8.hex"), E["u8"][0].ravel(), 8)
    _schreibe(p("sw_sb.hex"), E["full"][0].ravel(), 8)
    _schreibe(p("sw_vit.hex"), E["byt"][0].ravel(), 8)
    _schreibe(p("sw_treffer.hex"), sw.treffer_bytes(E, 0), 8)


def _kand_t3(E):
    """Werte von sw_kand.hex im T3-Satz (achter Wert je Kandidat = bester Endzustand)"""
    import steuer_fest as sw
    kand = []
    for c, (s0, n) in enumerate(sw.KAND):
        kand += [int(E["aus"][0, c]), s0, n, int(E["block"][0, c]), int(E["kenn"][0, c]), int(E["art"][0, c]),
                 int(E["ang"][0, c]), int(E["best"][0, c])]
    return kand


def _aus_t3(E):
    """Werte von sw3_aus.hex: je Kandidat 36 Ausgabepulse {idx, bit} in der Folge von ng_tbv (nicht ausgewertet: 0)"""
    import steuer_fest as sw
    folge = sw.aus_folge(0)
    return [((m << 1) | int(E["bits"][0, c, m])) if E["aus"][0, c] else 0 for c in range(5) for m in folge]


def steuer_fall(ordner, sr, si, n0, ktx, maske, ek, associated=1, bc=0, t0=0, kode="T2"):
    """Ein Steuerbereich (Form 1) samt Steuerwort-Empfang. sr, si (L,) s16; ktx Kontext ein (B = 1).
    → (Z von schlitz_fest.empfange_steuer, E von steuer_fest.empfang)"""
    import steuer_fest as sw
    os.makedirs(ordner, exist_ok=True)
    p = lambda n: os.path.join(ordner, n)
    sr = np.asarray(sr, dtype=np.int64)[None, :]
    si = np.asarray(si, dtype=np.int64)[None, :]
    Z = sf.empfange_steuer(sr, si, n0, ktx, maske)
    E = sw.empfang(Z["soft"], maske, ek, associated, bc, kode=kode)
    P = sf.FEST
    skalar(p("info_sb.hex"), [1, maske, int(Z["vorw"][0]), n0, sr.shape[1], t0, 0, 2, ek, associated, bc,
                              int(E["ang"][0].sum()), int(Z["verloren"][0]), 3 if kode == "T3" else 0])
    paar(p("strom.hex"), sr[0], si[0], 16)
    ktx_schreibe(ordner, "ktx_ein", ktx)
    ktx_schreibe(ordner, "ktx_aus", Z["ktx"])
    _schreibe(p("exp.hex"), Z["e"][0], 4)
    paar(p("roh.hex"), Z["roh_r"][0], Z["roh_i"][0], 16)
    paar(p("fft.hex"), np.concatenate([Z["X0r"][0][None], Z["Xr"][0]]), np.concatenate([Z["X0i"][0][None], Z["Xi"][0]]), sf.W_FFT)
    skalar(p("ref.hex"), [int(Z[f][0]) for f in REF_FELDER])
    paar(p("y0.hex"), Z["Y0r"][0], Z["Y0i"][0], P.w_y)
    paar(p("hg.hex"), Z["Hg_r"][0], Z["Hg_i"][0], P.w_y)
    paar(p("hgm.hex"), Z["hg_r"][0], Z["hg_i"][0], P.w_y)
    paar(p("hgp.hex"), Z["Hgp_r"][0], Z["Hgp_i"][0], P.w_y)
    paar(p("hp.hex"), Z["Hp_r"][0], Z["Hp_i"][0], P.w_y)
    paar(p("h.hex"), Z["H_r"][0], Z["H_i"][0], P.w_y)
    _schreibe(p("gk.hex"), Z["gk"][0], 36)
    _schreibe(p("gs.hex"), Z["gs"][0], 17)
    skalar(p("wien.hex"), [int(Z["nh"][0]), int(Z["SZ"][0])])
    paar(p("y.hex"), Z["Yr"][0], Z["Yi"][0], P.w_y)
    paar(p("z.hex"), Z["z_r"][0], Z["z_i"][0], P.w_z)
    paar(p("zelle.hex"), Z["zelle_r"][0], Z["zelle_i"][0], P.w_z)
    paar(p("zp.hex"), Z["zp_r"][0], Z["zp_i"][0], P.w_z + 1)
    skalar(p("eq1.hex"), [int(Z[f][0]) for f in sf.F1_E1_FELDER])
    skalar(p("se.hex"), [v for s in range(sf.F1_NSE) for v in (int(Z["phi"][0][s]), int(Z["gamma"][0][s]),
                                                                int(Z["Gamma"][0][s]), 0)])
    paar(p("c.hex"), Z["c_r"][0], Z["c_i"][0], sf.W_DREH)
    paar(p("zr.hex"), Z["zr_r"][0], Z["zr_i"][0], P.w_z)
    paar(p("u.hex"), Z["u_r"][0], Z["u_i"][0], sf.W_DREH)
    paar(p("d.hex"), Z["d_r"][0], Z["d_i"][0], sf.W_DREH)
    paar(p("xy.hex"), Z["x"][0], Z["y"][0], P.w_z)
    _schreibe(p("g.hex"), Z["G"][0], 17)
    _schreibe(p("hart.hex"), (Z["hx"][0] << 4) | Z["hy"][0], 8)
    _sw_schreibe(p, E, Z["soft"][0])
    return Z, E


def sw_fall(ordner, soft, maske, ek, associated=1, bc=0, kode="T2"):
    """Nur Steuerwort-Empfang: soft (240,) s6 vorgegeben. → E von steuer_fest.empfang"""
    import steuer_fest as sw
    os.makedirs(ordner, exist_ok=True)
    p = lambda n: os.path.join(ordner, n)
    soft = np.asarray(soft, dtype=np.int64)
    assert soft.shape == (240,) and np.abs(soft).max() <= sf.SOFT_MAX
    E = sw.empfang(soft[None, :], maske, ek, associated, bc, kode=kode)
    skalar(p("info_swr.hex"), [maske, ek, associated, bc, int(E["ang"][0].sum())] + ([3] if kode == "T3" else []))
    _sw_schreibe(p, E, soft)
    return E


def _sb_zellen(rng, art, kennungen, kode="T2"):
    """Sendung des Steuerbereichs → (Zellen (120,), belegt (3,), Liste (Text, Kennung, Kandidat, Block))"""
    import steuer as st
    import steuer_fest as sw
    z = np.zeros(120, dtype=np.complex128)
    bel = np.zeros(3, dtype=bool)
    worte = []

    def wort(k):
        b = st.steuerwort(rng.integers(0, 2, (1, 20), dtype=np.uint8), np.array([k]))
        return b, int(sw.block_zahl(b)[0])
    if art == "3al1":
        for s in range(3):
            b, blk = wort(kennungen[s])
            z[40 * s:40 * (s + 1)] = st.sende_bits(b, kode, 80)[0]
            bel[s] = True
            worte.append(("AL1 SE%d" % s, kennungen[s], s, blk))
    elif art == "al2+al1":
        b, blk = wort(kennungen[0])
        z[:80] = st.sende_bits(b, kode, 160)[0]
        worte.append(("AL2", kennungen[0], 3, blk))
        b, blk = wort(kennungen[1])
        z[80:] = st.sende_bits(b, kode, 80)[0]
        worte.append(("AL1 SE2", kennungen[1], 2, blk))
        bel[:] = True
    elif art == "al3":
        b, blk = wort(kennungen[0])
        z[:] = st.sende_bits(b, kode, 240)[0]
        worte.append(("AL3", kennungen[0], 4, blk))
        bel[:] = True
    elif art == "doppelt":                                                  # dasselbe Wort als AL1 in SE0 und SE1
        b, blk = wort(kennungen[0])
        z[:40] = z[40:80] = st.sende_bits(b, kode, 80)[0]
        bel[:2] = True
        worte.append(("AL1 SE0 = AL1 SE1", kennungen[0], 0, blk))
    else:
        assert art == "leer"
    return z, bel, worte


def _kontext(B, n, dtheta_hz):
    k = sf.Kontext(B)
    k.n[:] = n
    k.dtheta[:] = sf.wrap(np.round(np.asarray(dtheta_hz) / sf.FS * 4294967296.0).astype(np.int64), 32)
    return k


def steuersatz(ordner, start=1, klein=False, kode="T2"):
    """Vektorsatz Form 1 + ng_sw_rx (Kopf „Dateiformat“). → Liste der Fallzeilen. kode "T3": Steuerworte im Kode T3
    (Kopf „T3“); die Zufallsfolgen (Nutzbits, Kanal) sind dieselben wie im T2-Satz."""
    import steuer as st
    import steuer_fest as sw
    os.makedirs(ordner, exist_ok=True)
    liste = []
    rng = np.random.default_rng([4244, start])
    EK = 0x2A5C
    FR = 0x713E                                                             # fremde Kennung
    #        maske sendung   Kennungen                 Es/N0  Pegel  Ablage Versatz Schwund  n  Vorwissen-Fehler assoc bc  t0
    faelle = [(7, "3al1", (0xFFFF, EK, FR), 30.0, 0.0, 0.0, 0, 0.0, 3, 0.0, 1, 1, 0),
              (7, "al3", (EK,), 30.0, 0.0, 300.0, 1, 0.0, 0, 0.0, 1, 0, 1000),
              (3, "al2+al1", (EK, FR), 30.0, 0.0, 120.0, 0, 0.0, 5, 0.0, 1, 0, (1 << 32) - 300),
              (4, "3al1", (FR, 0xFFFF, EK), 30.0, 0.0, -60.0, 0, 0.0, 15, 0.0, 1, 0, 77),
              (4, "3al1", (FR, FR, EK), 30.0, 0.0, -250.0, -1, 0.0, 0, 0.0, 1, 0, 5),
              (7, "al3", (EK,), -0.5, -6.0, 40.0, 0, 0.0, 2, 0.0, 1, 0, 123456),
              (7, "al3", (EK,), -1.5, -6.0, -80.0, 0, 0.0, 7, 0.0, 1, 0, 9),
              (3, "al2+al1", (EK, EK), 0.5, -6.0, 0.0, 0, 0.0, 1, 0.0, 1, 0, 2 ** 31 - 100),
              (7, "3al1", (EK, FR, 0xFFFF), 3.0, -6.0, 200.0, -1, 0.0, 0, 0.0, 1, 1, 0),
              (7, "leer", (), 10.0, 0.0, 0.0, 0, 0.0, 4, 0.0, 1, 1, 0),
              (7, "3al1", (FR, FR ^ 1, 0x0001), 30.0, 0.0, 0.0, 0, 0.0, 4, 0.0, 1, 1, 0),
              (7, "al3", (0xFFFE,), 30.0, 0.0, 50.0, 0, 0.0, 6, 0.0, 0, 0, 0),
              (7, "al3", (EK,), 30.0, 6.0, 0.0, 0, 0.0, 3, 0.0, 1, 0, 0),
              (7, "al3", (EK,), 30.0, -30.0, 0.0, 0, 0.0, 3, 0.0, 1, 0, 0),
              (3, "al3", (EK,), 12.0, 0.0, -400.0, -2, 0.0, 0, 0.0, 1, 0, 0),
              (7, "al3", (EK,), 15.0, 0.0, 0.0, 0, 90.0, 3, 0.0, 1, 0, 0),
              (7, "al3", (EK,), 20.0, 0.0, 0.0, 0, 0.0, 1, 3764.7, 1, 0, 0),
              (1, "3al1", (EK, FR, FR), 30.0, 0.0, 0.0, 0, 0.0, 2, 0.0, 1, 0, 0),
              (2, "3al1", (FR, EK, FR), 30.0, 0.0, 150.0, 1, 0.0, 0, 0.0, 1, 0, 0),
              (5, "3al1", (EK, FR, EK), 30.0, 0.0, 0.0, 0, 0.0, 2, 0.0, 1, 0, 0),
              (6, "3al1", (FR, EK, 0xFFFF), 30.0, 0.0, -150.0, 0, 0.0, 0, 0.0, 1, 1, 0),
              (3, "doppelt", (EK,), 30.0, 0.0, 0.0, 0, 0.0, 2, 0.0, 1, 0, 0)]
    if klein:
        faelle = faelle[:2]
    nsb = 0
    for (maske, art, kenn, es, pegel, cfo, versatz, schwund, n, fehl, assoc, bc, t0) in faelle:
        z, bel, worte = _sb_zellen(rng, art, kenn, kode)
        x, nr = st.strom_c(z[None, :], rng, belegt=bel)
        r, _ = st.kanal(x, rng, es, versatz=versatz, cfo_hz=cfo, schwund_hz=schwund)
        sr, si = sf.strom_aus_gleit(r, pegel_db=pegel)
        k = _kontext(1, n, cfo + fehl) if n > 0 else sf.Kontext(1)
        Z, E = steuer_fall(os.path.join(ordner, "sb_%03d" % nsb), sr[0], si[0], nr, k, maske, EK, assoc, bc, t0, kode)
        ang = [(c, int(E["art"][0, c])) for c in range(5) if E["ang"][0, c]]
        richtig = all(any(int(E["block"][0, c]) == w[3] for c, _ in ang) for w in worte
                      if all((maske >> s) & 1 for s in range(sw.KAND[w[2]][0], sum(sw.KAND[w[2]])))
                      and (w[1] == EK and assoc or w[1] == 0xFFFF and bc or w[1] == 0xFFFE and not assoc))
        liste.append("sb_%03d Steuerbereich maske %d %-8s Kennungen %s Es/N0 %5.1f dB Pegel %+5.1f dB Ablage %+5.0f Hz "
                     "Versatz %+d Schwund %2.0f Hz Kontext n %d%s assoc %d bc %d | e_ref %d SZ %d a %d vorw %d verloren %d | "
                     "angenommen %s, erwartete Worte angenommen %d" % (
                         nsb, maske, art, "/".join("%04X" % v for v in kenn) or "-", es, pegel, cfo, versatz, schwund, n,
                         " (Vorwissen %+.0f Hz falsch)" % fehl if fehl else "", assoc, bc, Z["e"][0, 0], Z["SZ"][0],
                         Z["a"][0], Z["vorw"][0], Z["verloren"][0], ang or "keine", int(richtig)))
        nsb += 1
    if not klein:
        # Grenzfälle ohne Sendesignal (Division durch 0, Sättigung): Nullstrom, ±1, Vollausschlag
        L = 1500
        for art, maske, n in (("null", 7, 0), ("null", 3, 2), ("eins", 7, 1), ("voll", 7, 0), ("voll", 4, 3)):
            if art == "null":
                sr, si = np.zeros(L, dtype=np.int64), np.zeros(L, dtype=np.int64)
            elif art == "eins":
                sr, si = rng.integers(-1, 2, L), rng.integers(-1, 2, L)
            else:
                sr, si = rng.choice([-32768, 32767], L), rng.choice([-32768, 32767], L)
            k = _kontext(1, n, 0.0) if n else sf.Kontext(1)
            Z, E = steuer_fall(os.path.join(ordner, "sb_%03d" % nsb), sr, si, 300, k, maske, EK, 1, 1, 0, kode)
            liste.append("sb_%03d Steuerbereich maske %d Grenzfall %s (kein Sendesignal), Kontext n %d | e_ref %d SZ %d PD %d "
                         "DEN0 %d R0 %d a %d | angenommen %d" % (nsb, maske, art, n, Z["e"][0, 0], Z["SZ"][0], Z["PD"][0],
                                                                Z["DEN0"][0], Z["R0"][0], Z["a"][0], int(E["ang"].sum())))
            nsb += 1
    # ------------------------------------------------------------ Folgen mit Kontext (erst dreh, dann wiener)
    folgen = [(7, "al3", 250.0, 6.0, 8), (3, "3al1", -150.0, 3.0, 10), (4, "3al1", 80.0, 8.0, 6)]
    if klein:
        folgen = folgen[:1]
    for nf, (maske, art, cfo, es, anz) in enumerate(folgen):
        fo = os.path.join(ordner, "sbfolge_%03d" % nf)
        os.makedirs(fo, exist_ok=True)
        skalar(os.path.join(fo, "info.hex"), [anz])
        k = sf.Kontext(1)
        txt = []
        for t in range(anz):
            z, bel, worte = _sb_zellen(rng, art, (EK, FR, EK), kode)
            x, nr = st.strom_c(z[None, :], rng, belegt=bel)
            r, _ = st.kanal(x, rng, es, cfo_hz=cfo)
            sr, si = sf.strom_aus_gleit(r, pegel_db=-6.0)
            Z, E = steuer_fall(os.path.join(fo, "s%02d" % t), sr[0], si[0], nr, k, maske, EK, 1, 0, 0, kode)
            txt.append("%d%s%+.0f" % (int(E["ang"][0].sum()), "w" if Z["vorw"][0] else "d",
                                      float(sf.ablage_hz(Z["ktx"].dtheta[0]) - cfo)))
            k = Z["ktx"]
        liste.append("sbfolge_%03d Folge maske %d %s Ablage %+.0f Hz Es/N0 %.1f dB %d Unterrahmen | je Unterrahmen angenommene "
                     "Treffer, Zweig (d dreh, w wiener) und Restablage danach in Hz: %s" % (nf, maske, art, cfo, es, anz,
                                                                                         " ".join(txt)))
    # ------------------------------------------------------------ nur ng_sw_rx: Softwerte vorgegeben
    def soft_von(bits_e):
        return 31 * (1 - 2 * np.asarray(bits_e, dtype=np.int64))

    def ring_bits(k, E):
        b = st.steuerwort(rng.integers(0, 2, (1, 20), dtype=np.uint8), np.array([k]))
        return st.anpassen(st.kodiere(b, kode), E)[0], int(sw.block_zahl(b)[0])

    sw_faelle = []
    a, _ = ring_bits(EK, 80)
    b, _ = ring_bits(0xFFFF, 80)
    c, _ = ring_bits(FR, 80)
    sw_faelle.append(("3 × AL1 gesättigt (EK in SE1, 0xFFFF in SE0, fremd in SE2), bc 1", np.concatenate([soft_von(b), soft_von(a), soft_von(c)]), 7, 1, 1))
    a, _ = ring_bits(EK, 240)
    sw_faelle.append(("AL3 gesättigt, eigenes Wort: drei Treffer, einer angenommen", soft_von(a), 7, 1, 0))
    a, _ = ring_bits(EK, 160)
    sw_faelle.append(("KU: AL2 eigenes Wort, SE2 Zufall", np.concatenate([soft_von(a), rng.integers(-31, 32, 80)]), 3, 1, 0))
    a, _ = ring_bits(EK, 80)
    sw_faelle.append(("KT: AL1 in SE2, SE0/SE1 Zufall", np.concatenate([rng.integers(-31, 32, 160), soft_von(a)]), 4, 1, 0))
    sw_faelle.append(("Zufall gleichverteilt −31 … +31", rng.integers(-31, 32, 240), 7, 1, 1))
    sw_faelle.append(("alle Softwerte 0 (Löschung 127)", np.zeros(240, dtype=np.int64), 7, 1, 1))
    sw_faelle.append(("alle +31 (Ringsumme bis +124, u8 0)", np.full(240, 31), 7, 1, 1))
    sw_faelle.append(("alle −31 (u8 254)", np.full(240, -31), 7, 1, 1))
    a, _ = ring_bits(EK, 240)
    es_ = 10 ** (-0.1)                                                       # QPSK-Achse y = ±1/√2 + n, LLR = 2√2·Es/N0·y
    y_ = (1 - 2.0 * a) / np.sqrt(2.0) + rng.standard_normal(240) * np.sqrt(0.5 / es_)
    q = np.clip(np.round(4 * np.sqrt(2.0) * 2 * np.sqrt(2.0) * es_ * y_), -31, 31)
    sw_faelle.append(("AL3 eigenes Wort verrauscht (Gauß, Es/N0 −1 dB)", q.astype(np.int64), 7, 1, 0))
    a, _ = ring_bits(0xFFFE, 240)
    sw_faelle.append(("AL3 Anmeldeantwort 0xFFFE, associated 0", soft_von(a), 7, 0, 0))
    a, _ = ring_bits(0xFFFE, 240)
    sw_faelle.append(("AL3 Anmeldeantwort 0xFFFE, associated 1 (kein Treffer)", soft_von(a), 7, 1, 1))
    a, _ = ring_bits(EK, 80)
    sw_faelle.append(("Doppeltreffer: dasselbe AL1-Wort in SE0 und SE1, Rest Zufall",
                      np.concatenate([soft_von(a), soft_von(a), rng.integers(-31, 32, 80)]), 7, 1, 0))
    for m in (1, 2, 5, 6):
        a, _ = ring_bits(EK, 80)
        s = [s for s in range(3) if (m >> s) & 1][-1]
        q = rng.integers(-31, 32, 240)
        q[80 * s:80 * (s + 1)] = soft_von(a)
        sw_faelle.append(("maske %d: AL1 in SE%d, Rest Zufall" % (m, s), q, m, 1, 0))
    if klein:
        sw_faelle = sw_faelle[:2]
    for nw, (text, q, maske, assoc, bc) in enumerate(sw_faelle):
        E = sw_fall(os.path.join(ordner, "swr_%03d" % nw), q, maske, EK, assoc, bc, kode)
        liste.append("swr_%03d ng_sw_rx maske %d assoc %d bc %d: %s | Treffer %s, angenommen %s" % (
            nw, maske, assoc, bc, text, [(c, int(E["art"][0, c])) for c in range(5) if E["treffer"][0, c]] or "keine",
            [c for c in range(5) if E["ang"][0, c]] or "keine"))
    with open(os.path.join(ordner, "faelle_steuer.txt"), "w") as f:
        f.write("\n".join(liste) + "\n")
    return liste


# ---------------------------------------------------------------------------------------------------- Formen 2/3, Blockarten 1/2
def _u64(v):
    return int(v) & ((1 << 64) - 1)


def _swb_schreibe(p, R, soft):
    """Dateien des Blockempfangs (Kopf „Formen 2 und 3“) für Block 0 des Ergebnisses R von steuer_fest.empfang_block"""
    import steuer_fest as sw
    import tbv_fest as tv
    ba = R["blockart"]
    art = sw.BLOCKART[ba]
    K, L, E = tv.ARTEN[art], tv.ring_l(art), sw.E_BLOCK[ba]
    N = E // 80
    _schreibe(p("soft_e.hex"), soft, 6)
    _schreibe(p("soft_schreib.hex"), [(sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
                                      for j in range(40 * N) for i in range(2)], 19)
    skalar(p("swb_erg.hex"), [ba, K, L, E, int(R["crc_ok"][0]), int(R["null"][0]), int(R["gueltig"][0]), int(R["best"][0]),
                              R["block"][0]])
    _schreibe(p("swb_ring.hex"), R["ring"][0], 8)
    _schreibe(p("swb_soft.hex"), R["zm"][0], 8)
    _schreibe(p("swb_aus.hex"), [(m << 1) | int(R["bits"][0, m]) for m in sw.aus_folge(ba)], 8)
    _schreibe(p("swb_bytes.hex"), R["nutzbytes"][0], 8)


def _swb_gleich(p, R):
    import steuer_fest as sw
    import tbv_fest as tv
    ba = R["blockart"]
    art = sw.BLOCKART[ba]
    erg = [_u64(v) for v in lies(p("swb_erg.hex"))]
    return (erg == [ba, tv.ARTEN[art], tv.ring_l(art), sw.E_BLOCK[ba], int(R["crc_ok"][0]), int(R["null"][0]),
                    int(R["gueltig"][0]), int(R["best"][0]), _u64(R["block"][0])]
            and lies(p("swb_ring.hex"), 8) == [int(v) for v in R["ring"][0]]
            and lies(p("swb_soft.hex")) == [int(v) for v in R["zm"][0]]
            and lies(p("swb_aus.hex")) == [(m << 1) | int(R["bits"][0, m]) for m in sw.aus_folge(ba)]
            and lies(p("swb_bytes.hex")) == [int(v) for v in R["nutzbytes"][0]])


def block_fall(ordner, form, sr, si, n0, ktx, t0=0, gesendet=None):
    """Ein Auftrag Form 2 (Systemblock) oder 3 (Anfrage) samt Empfang des Blocks. sr, si (L,) s16; ktx Kontext ein
    (B = 1); gesendet = Block als Zahl (None: nichts gesendet). → (Z von schlitz_fest.empfange_block, R von
    steuer_fest.empfang_block)"""
    import steuer_fest as sw
    os.makedirs(ordner, exist_ok=True)
    p = lambda n: os.path.join(ordner, n)
    sr = np.asarray(sr, dtype=np.int64)[None, :]
    si = np.asarray(si, dtype=np.int64)[None, :]
    ba = sw.BLOCKART_FORM[form]
    Z = sf.empfange_block(sr, si, n0, ktx, form)
    R = sw.empfang_block(Z["soft"], ba)
    P = sf.FEST
    N = sf.fb_tafel(form)["N"]
    vorw0 = int(ktx.n[0] == 1 and not any(np.any(getattr(ktx, f)) for f in sf.Kontext.FELDER if f != "n"))
    skalar(p("info_bl.hex"), [form, ba, int(Z["vorw"][0]), n0, sr.shape[1], t0, 0, 2, N, 80 * N, int(R["gueltig"][0]),
                              int(R["crc_ok"][0]), int(Z["verloren"][0]), int(gesendet is not None and R["block"][0] == gesendet),
                              int(Z["x0_sat"][0]), vorw0])
    paar(p("strom.hex"), sr[0], si[0], 16)
    ktx_schreibe(ordner, "ktx_ein", ktx)
    ktx_schreibe(ordner, "ktx_aus", Z["ktx"])
    _schreibe(p("exp.hex"), Z["e"][0], 4)
    paar(p("roh.hex"), Z["roh_r"][0], Z["roh_i"][0], 16)
    paar(p("fft.hex"), np.concatenate([Z["X0r"][0][None], Z["Xr"][0]]), np.concatenate([Z["X0i"][0][None], Z["Xi"][0]]), sf.W_FFT)
    skalar(p("ref.hex"), [int(Z[f][0]) for f in REF_FELDER])
    paar(p("y0.hex"), Z["Y0r"][0], Z["Y0i"][0], P.w_y)
    paar(p("hg.hex"), Z["Hg_r"][0], Z["Hg_i"][0], P.w_y)
    paar(p("hgm.hex"), Z["hg_r"][0], Z["hg_i"][0], P.w_y)
    paar(p("hgp.hex"), Z["Hgp_r"][0], Z["Hgp_i"][0], P.w_y)
    paar(p("hp.hex"), Z["Hp_r"][0], Z["Hp_i"][0], P.w_y)
    paar(p("h.hex"), Z["H_r"][0], Z["H_i"][0], P.w_y)
    _schreibe(p("gk.hex"), Z["gk"][0], 36)
    _schreibe(p("gs.hex"), Z["gs"][0], 17)
    skalar(p("wien.hex"), [int(Z["nh"][0]), int(Z["SZ"][0])])
    _g_schreibe(p, Z, form)                                                 # y … hart, soft_e, soft_schreib
    _swb_schreibe(p, R, Z["soft"][0])
    return Z, R


def _g_schreibe(p, Z, form, P=None):
    """Dateien der Schritte G1–G3 (ng_eq, ng_demap_ml) eines Auftrags Form 2/3 für Block 0 von Z"""
    P = P or sf.FEST
    T = sf.fb_tafel(form)
    N = T["N"]
    paar(p("y.hex"), Z["Yr"][0], Z["Yi"][0], P.w_y)
    paar(p("z.hex"), Z["z_r"][0], Z["z_i"][0], P.w_z)
    paar(p("zelle.hex"), Z["zelle_r"][0], Z["zelle_i"][0], P.w_z)
    paar(p("zp.hex"), Z["zp_r"][0], Z["zp_i"][0], P.w_z + 1)
    skalar(p("eq1.hex"), [int(Z[f][0]) for f in sf.FB_E1_FELDER])
    skalar(p("se.hex"), [v for n in range(N) for v in (int(Z["phi"][0][n]), int(Z["gamma"][0][n]), int(Z["Gamma"][0][n]),
                                                       T["d6"][n])])
    paar(p("c.hex"), Z["c_r"][0], Z["c_i"][0], sf.W_DREH)
    paar(p("zr.hex"), Z["zr_r"][0], Z["zr_i"][0], P.w_z)
    paar(p("u.hex"), Z["u_r"][0], Z["u_i"][0], sf.W_DREH)
    paar(p("d.hex"), Z["d_r"][0], Z["d_i"][0], sf.W_DREH)
    paar(p("xy.hex"), Z["x"][0], Z["y"][0], P.w_z)
    _schreibe(p("g.hex"), Z["G"][0], 17)
    _schreibe(p("hart.hex"), (Z["hx"][0] << 4) | Z["hy"][0], 8)
    soft = Z["soft"][0]
    _schreibe(p("soft_e.hex"), soft, 6)
    _schreibe(p("soft_schreib.hex"), [(sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
                                      for j in range(40 * N) for i in range(2)], 19)


def _eq_eingang(Hr, Hi):
    """nh, SZ, gk, gs wie R8 (schlitz_fest Kopf) aus H (1, 44)"""
    gk = Hr * Hr + Hi * Hi
    nh = sf.bl(np.bitwise_or.reduce(np.abs(Hr) | np.abs(Hi), axis=1))
    SZ = np.maximum(0, 2 * nh - sf.FEST.n_z)
    return nh, SZ, gk, sf.schieb(gk, (SZ - sf.FEST.f_g)[:, None])


def eq_fall(ordner, form, Xr, Xi, e_blk, eref, Hr, Hi, nn, PH, vorw):
    """Nur ng_eq (G1–G3) für die Formen 2/3: FFT-Ausgang der N Blockfenster Xr/Xi (N, 64), e_blk (N,), eref, H (44,),
    nn, PH, vorw vorgegeben; nh, SZ, gs folgen aus H wie R8. → Z von schlitz_fest.block_ab_d1"""
    os.makedirs(ordner, exist_ok=True)
    p = lambda n: os.path.join(ordner, n)
    N = sf.fb_tafel(form)["N"]
    Xr, Xi = np.asarray(Xr, dtype=np.int64)[None], np.asarray(Xi, dtype=np.int64)[None]
    Hr, Hi = np.asarray(Hr, dtype=np.int64)[None], np.asarray(Hi, dtype=np.int64)[None]
    e_blk = np.asarray(e_blk, dtype=np.int64)[None]
    eref, nn, PH = (np.array([int(v)], dtype=np.int64) for v in (eref, nn, PH))
    nh, SZ, gk, gs = _eq_eingang(Hr, Hi)
    assert gs.max() < (1 << 17) and Xr.shape == (1, N, 64)
    Z = sf.block_ab_d1(Xr, Xi, e_blk, eref, Hr, Hi, gs, SZ, nn, PH, form, np.array([int(vorw)]))
    skalar(p("info_bleq.hex"), [form, int(vorw), N, int(Z["x0_sat"][0]), int(eref[0]), int(SZ[0]), int(nn[0]), int(PH[0])])
    _schreibe(p("exp.hex"), [int(eref[0])] + [int(v) for v in e_blk[0]], 4)
    paar(p("fft.hex"), np.concatenate([np.zeros((1, 64), dtype=np.int64), Xr[0]]),
         np.concatenate([np.zeros((1, 64), dtype=np.int64), Xi[0]]), sf.W_FFT)
    paar(p("h.hex"), Hr[0], Hi[0], sf.FEST.w_y)
    _schreibe(p("gk.hex"), gk[0], 36)
    _schreibe(p("gs.hex"), gs[0], 17)
    skalar(p("wien.hex"), [int(nh[0]), int(SZ[0])])
    _g_schreibe(p, Z, form)
    return Z


def swb_fall(ordner, soft, blockart, gesendet=None):
    """Nur Empfang des Blocks (ng_sw_rx Blockart 1/2): soft (720,) bzw. (320,) s6 vorgegeben. → R"""
    import steuer_fest as sw
    os.makedirs(ordner, exist_ok=True)
    p = lambda n: os.path.join(ordner, n)
    soft = np.asarray(soft, dtype=np.int64)
    assert soft.shape == (sw.E_BLOCK[blockart],) and np.abs(soft).max() <= sf.SOFT_MAX
    R = sw.empfang_block(soft[None, :], blockart)
    skalar(p("info_swb.hex"), [blockart, soft.shape[0], int(R["gueltig"][0]), int(gesendet is not None and R["block"][0] == gesendet)])
    _swb_schreibe(p, R, soft)
    return R


NAHT_SB = (0x5A0129642000, 0xFFA5FC0FC000)        # c3_naht.md §15 Nr. 2: 48 Nutzbit der beiden Systemblöcke
NAHT_RA = ((0xABCDEF << 2) | 0, (0x000001 << 2) | 1)   # §15 Nr. 3: 26 Nutzbit {kennung, anlass} der beiden Anfragen


def _bl_bits(rng, ba, nutz=None):
    """Blockbits (1, K) eines Systemblocks (ba = 1) bzw. einer Anfrage (2); nutz als Zahl oder zufällig (nie der Nullblock)"""
    import steuer as st
    import tbv_fest as tv
    art = ("SW", "SB", "RA")[ba]
    w = tv.NUTZ[art]
    if nutz is None:
        nb = rng.integers(0, 2, (1, w), dtype=np.uint8)
        nb[0, 0] |= int(not nb.any())
    else:
        nb = st.bits_von([nutz], w) if w < 63 else np.array([[(nutz >> (w - 1 - i)) & 1 for i in range(w)]], dtype=np.uint8)
    return tv.block_bits(nb, art)


def blocksatz(ordner, start=1, klein=False):
    """Vektorsatz Formen 2/3 + Blockarten 1/2 (Kopf „Formen 2 und 3“). → Liste der Fallzeilen"""
    import steuer as st
    import steuer_fest as sw
    import tbv_fest as tv
    os.makedirs(ordner, exist_ok=True)
    liste = []
    rng = np.random.default_rng([4248, start])
    EK = 0x2A5C
    FR = 0x713E

    def sende(ba, bits):
        art = sw.BLOCKART[ba]
        return st.strom(st.sende_bits(bits, "T3", sw.E_BLOCK[ba]), art, rng)

    #        Form Inhalt  Es/N0  Pegel  Ablage Versatz Schwund Kontext (n; −1 = Vorwissen Ablage 0)  Fehler des Vorwissens  t0
    faelle = [(2, 0, 30.0, 0.0, 0.0, 0, 0.0, 3, 0.0, 0),
              (2, 1, 30.0, 0.0, 250.0, 1, 0.0, 0, 0.0, 1000),
              (2, None, -2.5, -6.0, 60.0, 0, 0.0, 5, 0.0, (1 << 32) - 400),
              (2, None, -3.5, -6.0, -120.0, 0, 0.0, 2, 30.0, 77),
              (2, None, 0.0, -6.0, -300.0, -1, 0.0, 0, 0.0, 5),
              (2, None, 12.0, 0.0, 0.0, 0, 90.0, 3, 0.0, 123456),
              (2, None, 30.0, 6.0, 0.0, 0, 0.0, 15, 0.0, 9),
              (2, None, 30.0, -30.0, 40.0, 0, 0.0, 1, 0.0, 2 ** 31 - 300),
              (2, None, 20.0, 0.0, 0.0, 0, 0.0, 1, 3764.7, 0),
              (2, "leer", 10.0, 0.0, 0.0, 0, 0.0, 4, 0.0, 0),
              (2, "leer", 10.0, 0.0, 0.0, 0, 0.0, 0, 0.0, 0),
              (3, 0, 30.0, 0.0, 0.0, 0, 0.0, -1, 0.0, 0),
              (3, 1, 30.0, 0.0, 80.0, 1, 0.0, -1, 0.0, 1000),
              (3, None, 30.0, 0.0, -320.0, -2, 0.0, 0, 0.0, (1 << 32) - 200),
              (3, None, -2.0, -6.0, 30.0, 0, 0.0, -1, 0.0, 77),
              (3, None, -3.0, -6.0, -30.0, 0, 0.0, -1, 0.0, 5),
              (3, None, 1.0, -6.0, 150.0, 1, 0.0, 0, 0.0, 123456),
              (3, None, 0.0, -6.0, -100.0, -1, 0.0, -1, 0.0, 9),
              (3, None, 12.0, 0.0, 0.0, 0, 90.0, -1, 0.0, 2 ** 31 - 100),
              (3, None, 30.0, 6.0, 0.0, 0, 0.0, -1, 0.0, 0),
              (3, None, 30.0, -30.0, -50.0, 0, 0.0, 0, 0.0, 0),
              (3, None, 20.0, 0.0, 3000.0, 0, 0.0, -1, 0.0, 0),
              (3, "leer", 10.0, 0.0, 0.0, 0, 0.0, -1, 0.0, 0),
              (3, "leer", 10.0, 0.0, 0.0, 0, 0.0, 0, 0.0, 0)]
    if klein:
        faelle = [faelle[1], faelle[11]]
    nbl = 0
    for form, inh, es, pegel, cfo, versatz, schwund, n, fehl, t0 in faelle:
        ba = sw.BLOCKART_FORM[form]
        naht = (NAHT_SB, NAHT_RA)[ba - 1]
        bits = _bl_bits(rng, ba, naht[inh] if isinstance(inh, int) else None)
        x, nr = sende(ba, bits)
        if inh == "leer":                                                   # nichts gesendet (auch keine Referenz): nur Rauschen
            x = np.zeros_like(x)
        r, _ = st.kanal(x, rng, es, versatz=versatz, cfo_hz=cfo, schwund_hz=schwund)
        sr, si = sf.strom_aus_gleit(r, pegel_db=pegel)
        k = sf.kontext_vorw0(1) if n < 0 else (_kontext(1, n, cfo + fehl) if n > 0 else sf.Kontext(1))
        ges = None if inh == "leer" else tv.zahl(bits[0])
        Z, R = block_fall(os.path.join(ordner, "bl_%03d" % nbl), form, sr[0], si[0], nr, k, t0, ges)
        liste.append("bl_%03d Form %d %-11s %-6s Es/N0 %5.1f dB Pegel %+5.1f dB Ablage %+5.0f Hz Versatz %+d Schwund %2.0f Hz "
                     "Kontext %s%s | e_ref %d SZ %d a %d vorw %d verloren %d x0_sat %d | block %0*X Prüfsumme %d gültig %d "
                     "richtig %d" % (
                         nbl, form, "Systemblock" if form == 2 else "Anfrage", "leer" if inh == "leer" else
                         ("Naht %d" % inh if isinstance(inh, int) else "Zufall"), es, pegel, cfo, versatz, schwund,
                         "Vorwissen Ablage 0" if n < 0 else "n %d" % n, " (Vorwissen %+.0f Hz falsch)" % fehl if fehl else "",
                         Z["e"][0, 0], Z["SZ"][0], Z["a"][0], Z["vorw"][0], Z["verloren"][0], Z["x0_sat"][0],
                         (tv.ARTEN[sw.BLOCKART[ba]] + 3) // 4, R["block"][0], int(R["crc_ok"][0]), int(R["gueltig"][0]),
                         int(ges is not None and R["block"][0] == ges)))
        nbl += 1
    if not klein:
        # Grenzfälle ohne Sendesignal (Division durch 0, Sättigung): Nullstrom, ±1, Vollausschlag
        L = 1500
        for art, form, n in (("null", 2, 0), ("null", 2, 2), ("null", 3, -1), ("eins", 2, 1), ("eins", 3, 0), ("voll", 2, 0),
                             ("voll", 2, 3), ("voll", 3, -1)):
            if art == "null":
                sr, si = np.zeros(L, dtype=np.int64), np.zeros(L, dtype=np.int64)
            elif art == "eins":
                sr, si = rng.integers(-1, 2, L), rng.integers(-1, 2, L)
            else:
                sr, si = rng.choice([-32768, 32767], L), rng.choice([-32768, 32767], L)
            k = sf.kontext_vorw0(1) if n < 0 else (_kontext(1, n, 0.0) if n else sf.Kontext(1))
            Z, R = block_fall(os.path.join(ordner, "bl_%03d" % nbl), form, sr, si, 300, k, 0, None)
            liste.append("bl_%03d Form %d Grenzfall %s (kein Sendesignal), Kontext %s | e_ref %d SZ %d PD %d DEN0 %d R0 %d a %d "
                         "x0_sat %d | block %X Prüfsumme %d gültig %d" % (
                             nbl, form, art, "Vorwissen Ablage 0" if n < 0 else "n %d" % n, Z["e"][0, 0], Z["SZ"][0], Z["PD"][0],
                             Z["DEN0"][0], Z["R0"][0], Z["a"][0], Z["x0_sat"][0], R["block"][0], int(R["crc_ok"][0]),
                             int(R["gueltig"][0])))
            nbl += 1
    # ------------------------------------------------------------ Anfrage ohne Vorwissen mit dem Frequenzwort der Sync
    # als Startwert (Naht C3 §4.1: sj_vorw0 = 0 → Kontext n = 0, dtheta = ra_cfo; R3 schätzt um diesen Wert herum)
    if not klein:
        rz = np.random.default_rng([4250, start])                           # eigene Folge wie rq unten
        for es, pegel, cfo, fehl, versatz, t0 in ((20.0, 0.0, 260.0, -40.0, 0, 0), (0.0, -6.0, -700.0, 120.0, 1, 4711)):
            bits = _bl_bits(rz, 2)
            x, nr = st.strom(st.sende_bits(bits, "T3", sw.E_BLOCK[2]), "RA", rz)
            r, _ = st.kanal(x, rz, es, versatz=versatz, cfo_hz=cfo)
            sr, si = sf.strom_aus_gleit(r, pegel_db=pegel)
            k = _kontext(1, 0, cfo + fehl)
            ges = tv.zahl(bits[0])
            Z, R = block_fall(os.path.join(ordner, "bl_%03d" % nbl), 3, sr[0], si[0], nr, k, t0, ges)
            liste.append("bl_%03d Form 3 Anfrage     Zufall Es/N0 %5.1f dB Pegel %+5.1f dB Ablage %+5.0f Hz Versatz %+d Kontext n 0 "
                         "mit Startwert (Frequenzwort der Sync, %+.0f Hz daneben) | e_ref %d SZ %d a %d vorw %d verloren %d "
                         "x0_sat %d Ablage aus R3 %+.0f Hz | block %09X Prüfsumme %d gültig %d richtig %d" % (
                             nbl, es, pegel, cfo, versatz, fehl, Z["e"][0, 0], Z["SZ"][0], Z["a"][0], Z["vorw"][0],
                             Z["verloren"][0], Z["x0_sat"][0], float(sf.ablage_hz(Z["dtheta"][0])), R["block"][0],
                             int(R["crc_ok"][0]), int(R["gueltig"][0]), int(R["block"][0] == ges)))
            nbl += 1
    # ------------------------------------------------------------ nur ng_eq: Eingänge vorgegeben (Sättigungen, Grenzen)
    rq = np.random.default_rng([4249, start])                               # eigene Folge: die übrigen Fälle hängen nicht daran

    def zufall_eq(form):
        N = sf.fb_tafel(form)["N"]
        Xr = rq.integers(-(1 << 22), 1 << 22, (N, 64)) >> int(rq.integers(0, 12))
        Xi = rq.integers(-(1 << 22), 1 << 22, (N, 64)) >> int(rq.integers(0, 12))
        Hr = rq.integers(-(1 << 17), 1 << 17, 44) >> int(rq.integers(0, 8))
        Hi = rq.integers(-(1 << 17), 1 << 17, 44) >> int(rq.integers(0, 8))
        return dict(Xr=Xr, Xi=Xi, e_blk=rq.integers(0, 6, N), eref=int(rq.integers(0, 6)), Hr=Hr, Hi=Hi,
                    nn=int(rq.integers(0, 1 << 38) >> int(rq.integers(0, 38))),
                    PH=int(rq.integers(0, 1 << 39) >> int(rq.integers(0, 20))))

    def anschlag_eq(form, h, nn):
        """alle Pilotsummen +2^17: Piloten des FFT-Ausgangs am Anschlag mit dem Pilotvorzeichen, kleiner reeller Kanal"""
        N = sf.fb_tafel(form)["N"]
        Xr = np.zeros((N, 64), dtype=np.int64)
        Xr[:, sf.BIN[sf.PILOT_I]] = ((1 << 23) - 1) * sf.PIL[:N]
        Xr[:, sf.BIN[sf.DATEN_I]] = rq.integers(-(1 << 20), 1 << 20, (N, sf.ND))
        return dict(Xr=Xr, Xi=np.zeros((N, 64), dtype=np.int64), e_blk=np.zeros(N, dtype=np.int64), eref=0,
                    Hr=np.full(44, h), Hi=np.zeros(44, dtype=np.int64), nn=nn, PH=22 * h * h)

    eq_faelle = []
    if not klein:
        for form in (2, 3):
            for vorw in (1, 0):
                eq_faelle.append(("Anschlag: alle Pilotsummen +2^17 (H = 256)", form, vorw, anschlag_eq(form, 256, 1000)))
            eq_faelle.append(("Anschlag mit großem Rauschterm (H = 1024, nn = 2^30)", form, 1, anschlag_eq(form, 1024, 1 << 30)))
            for i in range(4):
                eq_faelle.append(("Zufall %d" % i, form, i & 1, zufall_eq(form)))
            x = zufall_eq(form)
            x["Hr"], x["Hi"] = np.ones(44, dtype=np.int64), np.zeros(44, dtype=np.int64)
            eq_faelle.append(("H = 1 (PD = 16, G0 am Anschlag)", form, 0, x))
            x = zufall_eq(form)
            x["Hr"][:], x["Hi"][:], x["nn"], x["PH"] = 0, 0, 0, 0
            eq_faelle.append(("H = 0, nn = 0 (PD = 0, DEN an der Untergrenze 2^(K0−1))", form, 1, x))
    for ne, (text, form, vorw, x) in enumerate(eq_faelle):
        Z = eq_fall(os.path.join(ordner, "bleq_%03d" % ne), form, x["Xr"], x["Xi"], x["e_blk"], x["eref"], x["Hr"], x["Hi"],
                    x["nn"], x["PH"], vorw)
        liste.append("bleq_%03d nur ng_eq Form %d vorw %d: %s | SZ %d PD %d a %d X0 %d/%d x0_sat %d DEN0 %d R0 %d G0 %d/%d "
                     "G1 %d/%d |u|max %d" % (
                         ne, form, vorw, text, int(_eq_eingang(x["Hr"][None], x["Hi"][None])[1][0]),
                         Z["PD"][0], Z["a"][0], Z["X0_r"][0], Z["X0_i"][0], Z["x0_sat"][0], Z["DEN0"][0], Z["R0"][0],
                         Z["G0_r"][0], Z["G0_i"][0], Z["G1_r"][0], Z["G1_i"][0],
                         int(max(np.abs(Z["u_r"]).max(), np.abs(Z["u_i"]).max()))))
    # ------------------------------------------------------------ Folgen am UE: Steuerbereiche (Form 1, T3) und Systemblöcke
    #          Ablage Es/N0  Schritte: "s" Steuerbereich maske 7 mit AL3-Wort, "b" Systemblock
    folgen = [(180.0, 6.0, "ssbsssbsb"), (-90.0, 1.0, "bbsbssb"), (300.0, 12.0, "bbb")]
    if klein:
        folgen = [(180.0, 6.0, "sbsb")]
    for nf, (cfo, es, schritte) in enumerate(folgen):
        fo = os.path.join(ordner, "blfolge_%03d" % nf)
        os.makedirs(fo, exist_ok=True)
        skalar(os.path.join(fo, "info.hex"), [len(schritte)])
        k = sf.Kontext(1)
        txt = []
        for t, was in enumerate(schritte):
            if was == "s":
                z, bel, worte = _sb_zellen(rng, "al3", (EK, FR, EK), "T3")
                x, nr = st.strom_c(z[None, :], rng, belegt=bel)
                r, _ = st.kanal(x, rng, es, cfo_hz=cfo)
                sr, si = sf.strom_aus_gleit(r, pegel_db=-6.0)
                Z, E = steuer_fall(os.path.join(fo, "s%02d" % t), sr[0], si[0], nr, k, 7, EK, 1, 0, 0, "T3")
                erg = int(E["ang"][0].sum())
            else:
                bits = _bl_bits(rng, 1)
                x, nr = sende(1, bits)
                r, _ = st.kanal(x, rng, es, cfo_hz=cfo)
                sr, si = sf.strom_aus_gleit(r, pegel_db=-6.0)
                Z, R = block_fall(os.path.join(fo, "s%02d" % t), 2, sr[0], si[0], nr, k, 0, tv.zahl(bits[0]))
                erg = int(R["gueltig"][0])
            txt.append("%s%d%s%+.0f" % (was, erg, "w" if Z["vorw"][0] else "d", float(sf.ablage_hz(Z["ktx"].dtheta[0]) - cfo)))
            k = Z["ktx"]
        liste.append("blfolge_%03d Folge am UE Ablage %+.0f Hz Es/N0 %.1f dB %d Schritte | je Schritt Art (s Steuerbereich "
                     "maske 7 mit AL3-Wort T3, b Systemblock), angenommene Treffer bzw. gültig, Zweig (d dreh, w wiener) und "
                     "Restablage danach in Hz: %s" % (nf, cfo, es, len(schritte), " ".join(txt)))
    # ------------------------------------------------------------ nur ng_sw_rx: Softwerte vorgegeben
    def soft_von(bits_e, betrag=31):
        return betrag * (1 - 2 * np.asarray(bits_e, dtype=np.int64))

    sw_faelle = []
    for ba in (1, 2):
        art = sw.BLOCKART[ba]
        E = sw.E_BLOCK[ba]
        nm = "Systemblock" if ba == 1 else "Anfrage"
        naht = (NAHT_SB, NAHT_RA)[ba - 1]
        for i in range(2):
            b = _bl_bits(rng, ba, naht[i])
            sw_faelle.append(("%s Naht %d gesättigt (q = ±31)" % (nm, i), soft_von(tv.sendebits(tv.kodiere_ring(b, art), E)[0]), ba, b))
        b = _bl_bits(rng, ba, naht[0])
        sw_faelle.append(("%s Naht 0 schwach (q = ±2)" % nm, soft_von(tv.sendebits(tv.kodiere_ring(b, art), E)[0], 2), ba, b))
        sw_faelle.append(("%s: alle Softwerte 0 (Nullblock, Prüfsumme stimmt, ungültig)" % nm, np.zeros(E, dtype=np.int64), ba, None))
        sw_faelle.append(("%s: Zufall gleichverteilt −31 … +31" % nm, rng.integers(-31, 32, E), ba, None))
        sw_faelle.append(("%s: alle +31 (Nullblock)" % nm, np.full(E, 31), ba, None))
        sw_faelle.append(("%s: alle −31" % nm, np.full(E, -31), ba, None))
        sw_faelle.append(("%s: alle +1 (Ringsumme 3 bzw. 4, m = 1 bzw. 2)" % nm, np.full(E, 1), ba, None))
        for es_db in (tv.PUNKT_1PC[art], tv.PUNKT_1PC[art] - 3.0):
            b = _bl_bits(rng, ba)
            _, q = tv.gauss_softwerte(rng, tv.sendebits(tv.kodiere_ring(b, art), E), es_db)
            sw_faelle.append(("%s Zufallsblock verrauscht (Gauß, Es/N0 %+.1f dB)" % (nm, es_db), q[0], ba, b))
    if klein:
        sw_faelle = sw_faelle[:2]
    for nw, (text, q, ba, b) in enumerate(sw_faelle):
        ges = None if b is None else tv.zahl(b[0])
        R = swb_fall(os.path.join(ordner, "swb_%03d" % nw), q, ba, ges)
        liste.append("swb_%03d ng_sw_rx Blockart %d: %s | block %0*X Prüfsumme %d gültig %d richtig %d" % (
            nw, ba, text, (tv.ARTEN[sw.BLOCKART[ba]] + 3) // 4, R["block"][0], int(R["crc_ok"][0]), int(R["gueltig"][0]),
            int(ges is not None and R["block"][0] == ges)))
    with open(os.path.join(ordner, "faelle_block.txt"), "w") as f:
        f.write("\n".join(liste) + "\n")
    return liste


def _pruefe_block(wurzel, dateien):
    """Ein Fall bl_ (Form 2/3), bleq_ (nur ng_eq) oder swb_ (nur Blockempfang) aus seinen Dateien neu gerechnet"""
    import steuer_fest as sw
    p = lambda n: os.path.join(wurzel, n)
    soft = lies(p("soft_e.hex"), 6)
    ws = lies(p("soft_schreib.hex"))
    gut = all(soft[2 * ((w >> 6) & 0x3FF) + (w >> 16)] == ((w & 0x3F) - 64 if w & 0x20 else w & 0x3F) for w in ws)
    gut &= [((w >> 6) & 0x3FF, w >> 16) for w in ws] == [(j, i) for j in range(len(soft) // 2) for i in range(2)]
    if "info_bleq.hex" in dateien:
        info = lies(p("info_bleq.hex"), 64)
        form, N = info[0], info[2]
        fr, fi = lies_paar(p("fft.hex"), sf.W_FFT)
        e = lies(p("exp.hex"))
        hr, hi = lies_paar(p("h.hex"), sf.FEST.w_y)
        nh, SZ, gk, gs = _eq_eingang(hr[None, :], hi[None, :])
        Z = sf.block_ab_d1(fr.reshape(N + 1, 64)[None, 1:], fi.reshape(N + 1, 64)[None, 1:], np.array([e[1:]], dtype=np.int64),
                           np.array([e[0]], dtype=np.int64), hr[None, :], hi[None, :], gs, SZ, np.array([info[6]]),
                           np.array([info[7]]), form, np.array([info[1]]))
        gut &= lies(p("gs.hex")) == [int(v) for v in gs[0]] and lies(p("wien.hex"), 64) == [int(nh[0]), int(SZ[0])]
        gut &= info[3] == int(Z["x0_sat"][0]) and info[5] == int(SZ[0]) and soft == [int(v) for v in Z["soft"][0]]
        gut &= lies(p("eq1.hex"), 64) == [int(Z[f][0]) for f in sf.FB_E1_FELDER]
        for n, (fa, fb) in (("d", ("d_r", "d_i")), ("u", ("u_r", "u_i")), ("c", ("c_r", "c_i")), ("xy", ("x", "y")),
                            ("zr", ("zr_r", "zr_i")), ("zelle", ("zelle_r", "zelle_i"))):
            r, i = lies_paar(p(n + ".hex"), 18)
            gut &= (r == Z[fa][0]).all() and (i == Z[fb][0]).all()
        r, i = lies_paar(p("zp.hex"), sf.FEST.w_z + 1)
        return bool(gut and (r == Z["zp_r"][0]).all() and (i == Z["zp_i"][0]).all())
    if "info_swb.hex" in dateien:
        info = lies(p("info_swb.hex"), 64)
        R = sw.empfang_block(np.array([soft], dtype=np.int64), info[0])
        return gut and info[1] == len(soft) and info[2] == int(R["gueltig"][0]) and _swb_gleich(p, R)
    info = lies(p("info_bl.hex"), 64)
    sr, si = lies_paar(p("strom.hex"), 16)
    k = ktx_lies(wurzel, "ktx_ein")
    Z = sf.empfange_block(sr[None, :], si[None, :], info[3], k, info[0], mitteln=info[6], sh_max=info[7])
    R = sw.empfang_block(Z["soft"], info[1])
    N = info[8]
    ka = ktx_lies(wurzel, "ktx_aus")
    gut &= soft == [int(v) for v in Z["soft"][0]] and int(Z["vorw"][0]) == info[2] and N == Z["zp_r"].shape[1]
    gut &= info[10:13] == [int(R["gueltig"][0]), int(R["crc_ok"][0]), int(Z["verloren"][0])] and info[14] == int(Z["x0_sat"][0])
    gut &= all(np.array_equal(getattr(ka, f), getattr(Z["ktx"], f)) for f in sf.Kontext.FELDER)
    gut &= lies(p("eq1.hex"), 64) == [int(Z[f][0]) for f in sf.FB_E1_FELDER]
    gut &= lies(p("exp.hex")) == [int(v) for v in Z["e"][0]]
    r, i = lies_paar(p("zp.hex"), sf.FEST.w_z + 1)
    gut &= (r == Z["zp_r"][0]).all() and (i == Z["zp_i"][0]).all()
    for n, (fa, fb) in (("d", ("d_r", "d_i")), ("u", ("u_r", "u_i")), ("c", ("c_r", "c_i")), ("xy", ("x", "y")),
                        ("zr", ("zr_r", "zr_i")), ("zelle", ("zelle_r", "zelle_i"))):
        r, i = lies_paar(p(n + ".hex"), 18)
        gut &= (r == Z[fa][0]).all() and (i == Z[fb][0]).all()
    d6 = sf.fb_tafel(info[0])["d6"]
    gut &= lies(p("se.hex"), 64) == [v for n in range(N) for v in (int(Z["phi"][0][n]), int(Z["gamma"][0][n]),
                                                                  int(Z["Gamma"][0][n]), d6[n])]
    return gut and _swb_gleich(p, R)


def _pruefe_sw(wurzel, E):
    """sw_*-Dateien eines Falls gegen ein neu gerechnetes E"""
    import steuer_fest as sw
    p = lambda n: os.path.join(wurzel, n)
    kand = lies(p("sw_kand.hex"), 64)
    if E.get("kode") == "T3":
        return (kand == _kand_t3(E) and lies(p("sw3_ring.hex"), 8) == [int(v) for v in E["ring"][0].ravel()]
                and lies(p("sw3_soft.hex")) == [int(v) for v in E["zm"][0].ravel()]
                and lies(p("sw3_aus.hex")) == _aus_t3(E) and lies(p("sw_treffer.hex")) == sw.treffer_bytes(E, 0)
                and not os.path.exists(p("sw_u8.hex")))
    soll = []
    for c, (s0, n) in enumerate(sw.KAND):
        soll += [int(E["aus"][0, c]), s0, n, int(E["block"][0, c]), int(E["kenn"][0, c]), int(E["art"][0, c]),
                 int(E["ang"][0, c]), 0]
    return (kand == soll and lies(p("sw_ring.hex"), 8) == [int(v) for v in E["ring"][0].ravel()]
            and lies(p("sw_u8.hex")) == [int(v) for v in E["u8"][0].ravel()]
            and lies(p("sw_sb.hex")) == [int(v) for v in E["full"][0].ravel()]
            and lies(p("sw_vit.hex")) == [int(v) for v in E["byt"][0].ravel()]
            and lies(p("sw_treffer.hex")) == sw.treffer_bytes(E, 0))


def _pruefe_steuer(wurzel, dateien):
    import steuer_fest as sw
    p = lambda n: os.path.join(wurzel, n)
    soft = lies(p("soft_e.hex"), 6)
    ws = lies(p("soft_schreib.hex"))
    gut = all(soft[2 * ((w >> 6) & 0x3FF) + (w >> 16)] == ((w & 0x3F) - 64 if w & 0x20 else w & 0x3F) for w in ws)
    if "info_swr.hex" in dateien:
        info = lies(p("info_swr.hex"), 64)
        kode = "T3" if len(info) > 5 and info[5] == 3 else "T2"
        E = sw.empfang(np.array([soft], dtype=np.int64), info[0], info[1], info[2], info[3], kode=kode)
        return gut and _pruefe_sw(wurzel, E)
    info = lies(p("info_sb.hex"), 64)
    sr, si = lies_paar(p("strom.hex"), 16)
    k = ktx_lies(wurzel, "ktx_ein")
    Z = sf.empfange_steuer(sr[None, :], si[None, :], info[3], k, info[1], mitteln=info[6], sh_max=info[7])
    E = sw.empfang(Z["soft"], info[1], info[8], info[9], info[10], kode="T3" if info[13] == 3 else "T2")
    ka = ktx_lies(wurzel, "ktx_aus")
    gut &= soft == [int(v) for v in Z["soft"][0]] and int(Z["vorw"][0]) == info[2]
    gut &= all(np.array_equal(getattr(ka, f), getattr(Z["ktx"], f)) for f in sf.Kontext.FELDER)
    gut &= lies(p("eq1.hex"), 64) == [int(Z[f][0]) for f in sf.F1_E1_FELDER]
    r, i = lies_paar(p("zp.hex"), sf.FEST.w_z + 1)
    gut &= (r == Z["zp_r"][0]).all() and (i == Z["zp_i"][0]).all()
    for n, (fa, fb) in (("d", ("d_r", "d_i")), ("u", ("u_r", "u_i")), ("c", ("c_r", "c_i")), ("xy", ("x", "y"))):
        r, i = lies_paar(p(n + ".hex"), 18)
        gut &= (r == Z[fa][0]).all() and (i == Z[fb][0]).all()
    return gut and _pruefe_sw(wurzel, E)


def c4_schalter(ordner):
    """tau_sprung eines Empfängerfalls (c4.hex, sonst 0)"""
    p = os.path.join(ordner, "c4.hex")
    return lies(p, 64)[0] if os.path.isfile(p) else 0


def vek_c4(ordner, start=1):
    """C4-Zusatzsatz (schlitz_fest.py Kopf „C4“): Empfängerfälle mit getrenntem Kontext. Je Fall ein Strom; der Kontext
    ein stammt aus einem ersten Schlitz desselben Stroms ohne Vorwissen (hg, nn, e, cf passen), n, m, tau und die
    Schalter werden je Fall gesetzt; tau relativ zur Zeitlage tau8 dieses Schlitzes. → Liste der Fallzeilen"""
    os.makedirs(ordner, exist_ok=True)
    rng = np.random.default_rng([4249, start])
    liste = []
    # (Name, Stufe, Es/N0, Pegel dB, Ablage Hz, n, m, tau (None = tau8 + d), d, tau_sprung, mitteln, sh_max, Art)
    faelle = [("mittel_m2_n6", 7, 18.0, 0.0, 120.0, 6, 2, None, 0, 4, 1, 3, "Mittelung mit m ≠ n, sh_k ≠ sh"),
              ("m15_anschlag", 5, 15.0, -20.0, -80.0, 3, 15, None, 1, 0, 1, 2, "m = 15 am Anschlag, Wächter aus"),
              ("sprung_plus", 9, 22.0, 0.0, 60.0, 5, 4, None, -6, 6, 1, 2, "Wächter löst aus, tau8 − tau = +6 = Schwelle"),
              ("sprung_minus", 9, 22.0, -6.0, -150.0, 8, 5, None, 9, 9, 1, 3,
               "Wächter löst aus, tau8 − tau = −9 = −Schwelle"),
              ("kein_sprung_plus", 4, 16.0, 0.0, 30.0, 4, 4, None, -3, 4, 1, 2, "Wächter löst nicht aus, +3 < 4"),
              ("kein_sprung_minus", 12, 26.0, 3.0, -40.0, 9, 9, None, 3, 4, 1, 2, "Wächter löst nicht aus, −3 > −4"),
              ("m0_tau_rand", 6, 18.0, 0.0, 70.0, 4, 0, -256, 0, 15, 1, 2, "m = 0 (kein Mittel), tau = −256: kein Sprung"),
              ("aus_ohne_mittel", 10, 24.0, -12.0, 90.0, 7, 7, 255, 0, 15, 0, 2,
               "Kontext aus ohne Mittelung (m' = 1), Sprung"),
              ("verloren", 2, 15.0, 0.0, 50.0, 2, 3, None, 0, 4, 1, 2, "gestörter Schlitz (Grobaufsicht verloren): m' = 0"),
              ("anfang_pegel_m30", 3, 14.0, -30.0, 20.0, 0, 0, None, 0, 4, 1, 2, "ohne Vorwissen, Pegel −30 dB")]
    for nr_f, (name, nr, esn0, pegel, cfo, n, m, tau, d, ts, mit, shm, art) in enumerate(faelle):
        bits, sr, si, n0 = kette(rng, nr, esn0, pegel, 0, cfo, None, 10 + nr_f)
        qm = stufen.groessen(nr)[0]
        k0 = sf.empfange(sr[None], si[None], n0, qm, sf.Kontext(1, getrennt=True), bis="E1")["ktx"]
        k = k0.kopie() if n else sf.Kontext(1, getrennt=True)
        k.n[0], k.m[0] = n, m
        if name == "verloren":
            k.cfr[0], k.cfi[0] = -(1 << 23), 0                 # Grobaufsicht gegen die Korrelation (wie ng/tb/ref_est Z4)
        sch = dict(mitteln=mit, sh_max=shm, tau_sprung=ts)
        if tau is None:
            t8 = int(sf.empfange(sr[None], si[None], n0, qm, k, bis="R8", **sch)["tau8"][0])
            tau = t8 + d
        k.tau[0] = tau
        dn = os.path.join(ordner, "c4_%03d" % nr_f)
        Z = empfaenger_fall(dn, nr, sr, si, n0, k, sch, bits)
        ka = Z["ktx"]
        liste.append("c4_%03d %-18s Stufe %2d n %2d m %2d tau %4d tau8 %4d tau_sprung %2d mitteln %d sh_max %d: sprung %d "
                     "sh %d sh_k %d verloren %d → n' %2d m' %2d tau' %4d; PU %d PUS %d; %s"
                     % (nr_f, name, nr, n, m, tau, int(Z["tau8"][0]), ts, mit, shm, int(Z["sprung"][0]),
                        int(Z["sh"][0]), int(Z["sh_k"][0]), int(Z["verloren"][0]), int(ka.n[0]), int(ka.m[0]),
                        int(ka.tau[0]), int(Z["PU"][0]), int(Z["PUS"][0]), art))
    open(os.path.join(ordner, "faelle_c4.txt"), "w").write("\n".join(liste) + "\n")
    return liste


def pruefe(ordner):
    """Jeden Empfängerfall aus seinen Dateien neu rechnen"""
    ok, n = True, 0
    n1 = 0
    n2 = 0
    for wurzel, _, dateien in sorted(os.walk(ordner)):
        if "info_bl.hex" in dateien or "info_swb.hex" in dateien or "info_bleq.hex" in dateien:
            gut = _pruefe_block(wurzel, dateien)
            ok &= gut
            n2 += 1
            if not gut:
                print("FEHL %s" % wurzel)
            continue
        if "info_sb.hex" in dateien or "info_swr.hex" in dateien:
            gut = _pruefe_steuer(wurzel, dateien)
            ok &= gut
            n1 += 1
            if not gut:
                print("FEHL %s" % wurzel)
            continue
        if "strom.hex" not in dateien:
            continue
        info = lies(os.path.join(wurzel, "info.hex"), 64)
        sr, si = lies_paar(os.path.join(wurzel, "strom.hex"), 16)
        k = ktx_lies(wurzel, "ktx_ein")
        Z = sf.empfange(sr[None, :], si[None, :], info[3], info[1], k, mitteln=info[6], sh_max=info[7], gerade=info[8], komplex=info[9])
        soft = lies(os.path.join(wurzel, "soft_e.hex"), 6)
        ka = ktx_lies(wurzel, "ktx_aus")
        gut = soft == [int(v) for v in Z["soft"][0]] and all(np.array_equal(getattr(ka, f), getattr(Z["ktx"], f)) for f in sf.Kontext.FELDER)
        ws = lies(os.path.join(wurzel, "soft_schreib.hex"))
        gut &= all(soft[(w >> 16) * sf.ZELLEN + ((w >> 6) & 0x3FF)] == ((w & 0x3F) - 64 if w & 0x20 else w & 0x3F) for w in ws)
        ok &= gut
        n += 1
        if not gut:
            print("FEHL %s" % wurzel)
    print("%d Empfängerfälle neu gerechnet: %s" % (n, "alle gleich" if ok else "ABWEICHUNG"))
    if n1:
        print("dazu %d Fälle Steuerbereich/ng_sw_rx (sb_, sbfolge_, swr_) mit allen sw_*-Dateien neu gerechnet" % n1)
    if n2:
        print("dazu %d Fälle Formen 2/3 und Blockarten 1/2 (bl_, blfolge_, bleq_, swb_) mit allen ihren Dateien neu gerechnet" % n2)
    return ok


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    if a[0] == "--pruefe":
        return 0 if pruefe(a[1]) else 1
    start = int(a[a.index("--start") + 1]) if "--start" in a else 1
    if "--c4" in a:
        liste = vek_c4(a[0], start)
    elif "--block" in a:
        liste = blocksatz(a[0], start, "--klein" in a)
    elif "--steuer" in a:
        liste = steuersatz(a[0], start, "--klein" in a, "T3" if "--t3" in a else "T2")
    else:
        liste = standardsatz(a[0], start, "--klein" in a, "--ohne-aufnahmen" not in a)
    for z in liste:
        print(z)
    gr = sum(os.path.getsize(os.path.join(w, d)) for w, _, ds in os.walk(a[0]) for d in ds)
    print("%d Fälle, %.1f MB in %s" % (len(liste), gr / 1e6, a[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
