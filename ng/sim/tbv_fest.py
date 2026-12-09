#!/usr/bin/env python3
"""tbv_fest.py – bitgenaues Festkommamodell des T3-Dekoders ng_tbv von HNAP-NG (Meilenstein C3, Einbauplan C §2.1 Nr. 14)
mit dem Kodierer T3 und der Ratenanpassung, wie die Software sie liefert, dem Weg der Softwerte zum Dekoder, der
Gleitkomma-Bezugsrechnung aus steuer.py und der Taktrechnung.

Verbindliche Rechenvorschrift für ng/rtl/ng_tbv.v und für den Weg Softwert → Ringsumme → Softbit (heute in ng_sw_rx,
Plan §2.1 Nr. 8). Kode und Ratenanpassung wie ng/sim/steuer.py (Abschnitte „Formate“, „Kodes“; kodiere, rm_index),
Gleitkomma-Bezug steuer.viterbi_gleit mit U = 4 (steuer.py:79-87), T2 heute = steuer_fest.py S3/S4 (hnap_viterbi27).
Messung: ng/sim/tbv_messung.py → ng/sim/ergebnis/tbv_c3.txt.

Aufrufe (immer mit OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1):
  python3 tbv_fest.py --selbsttest          Prüfungen 1–13, deterministisch, rund 5 s; Schlusszeile
                                            „TBV_FEST PASS <n> Prüfungen“ bzw. „TBV_FEST FAIL <n> Prüfungen“ (n Einzelprüfungen)
  python3 tbv_fest.py --tabelle             Tafeln (TBV_PERM, Zweigmarken, Summanden, Softbit-Tafel) und Taktrechnung
  python3 tbv_fest.py --vektoren ORDNER     Prüfvektoren als Dateien (Format unten), ein Unterordner je Fall
Funktionen für andere Programme: block_bits, kodiere_ring, sendebits, ring_bytes, ringsumme, softbits, zweigmetriken,
  dekodiere, pruefe, kette (E2–E10 in einem), gleit (Bezug), t2_heute, t3_u8, takte, fristen, pruefvektoren,
  schreibe_vektoren; Arithmetik in Par (VORGABE).

==================================================================================================== Blockarten
  art  Inhalt (Plan §2.3, PE:66-76, 109-110)       K   Ring L = 3K   gesendet E (Sendebit)                Prüfsumme
  SW   Steuerwort: 20 Nutzbit + 16 Prüfbit         36  108           AL1 80, AL2 160, AL3 240 (SE0, SE1, SE2)  CRC16 ⊕ Kennung
  SB   Systemblock: 48 Nutzbit + 16 Prüfbit        64  192           720 (DL-SF0 50 … 58, 9 × 40 Zellen)      CRC16
  RA   Anfrage: 24 + 2 Nutzbit + 8 Prüfbit         34  102           320 (UL-SF0 54 … 57, 4 × 40 Zellen)      CRC8
  Blockbit b_0 … b_{K−1}; b_0 zuerst gesendet und höchstwertig (steuer.steuerwort; in ng_sw_rx block[K − 1 − m] = b_m).
  CRC wie steuer.crc: Register 0, Nutzbits MSB zuerst, keine Spiegelung, kein Schluss-XOR; CRC16 0x1021, CRC8 0x9B.
  Steuerwort-Kandidaten c = 0 … 4 wie heute (steuer_fest.KAND): (erstes SE, Zahl) (0,1) (1,1) (2,1) (0,2) (0,3); der
  Kandidat liest die Softwerte e = 80·s0 … 80·(s0 + n) − 1 der Form 1, E = 80·n.

==================================================================================================== Sender (Software)
  K1  Kode T3 umlaufend (steuer.kodiere): Generatoren 133, 171, 165 oktal, neuestes Bit = Bit 0: POLY = 0x6D, 0x4F,
      0x57; das Schieberegister startet mit b_{K−6} … b_{K−1}; Kodebit d_i[k] = par(((Zustand << 1) | b_k) & POLY_i).
  K2  Ring = Ratenanpassung nach TS 36.212 §5.1.4.2 ohne Füllstellen (steuer.rm_index(3, K, 3K)): je Strom Teilblock-
      Verschachteler mit 32 Spalten, R = ⌈K/32⌉ Zeilen, 32R − K Füllstellen vorn, Spaltentausch P_TB; Ring = v_0, v_1,
      v_2 hintereinander, L = 3K Bit. Ringplatz r trägt Kodebit TBV_IDX[r] = i·K + k; umgekehrt TBV_PERM[i·K + k] = r.
  K3  TXMEM (Plan §3 SW_TAB): Ringbit j = Bit (j mod 8) von Byte (j div 8); SW 14 Byte, SB 24 Byte, RA 13 Byte (die
      Restbits des letzten Bytes 0). Das PL sendet e_j = Ring[j mod L], j = 0 … E − 1 (ng_tx_coder, Plan §2.1 Nr. 2).
      Die ersten 80 bzw. 160 Sendebit eines AL3-Worts sind das AL1- bzw. AL2-Wort (wie in C1/C2).

==================================================================================================== Empfang (Festkomma)
  E1  Eingang: Softwerte q_j (s6, −31 … +31, positiv = Bit 0, q ≈ 4√2·LLR wie Form 1, schlitz_fest Kopf F3), j = 0 … E−1.
  E2  Ringsumme S[r] = Σ_{j < E, j mod L = r} q_j, r = 0 … L − 1. Summanden je Platz (N_SUM): SW AL1 1 (r < 80) bzw. 0;
      AL2 2 (r < 52) bzw. 1; AL3 3 (r < 24) bzw. 2; SB 4 (r < 144) bzw. 3; RA 4 (r < 14) bzw. 3 → |S| ≤ 124 (s8).
      Nicht gesendete Plätze (SW AL1: r = 80 … 107, das sind 28 Kodebit von Strom 2) bleiben S = 0 = Löschung.
  E3  Softbit in Vorzeichen-Betrag-Form, 5 bit {z, m[3:0]}:
          z = (S < 0);   m = min((3·|S| + 4) >> 3, 12)        (VORGABE: KS = 3, SH = 3, VM = 12)
      Rundung: halbe Stelle vom Betrag weg (also symmetrisch in S, kein Vorzug eines Bitwerts); Sättigung am Betrag 12
      ab |S| ≥ 31, Totzone m = 0 für |S| ≤ 1. Wertebereich: 3·|S| ≤ 372 (u9), m u4 (0 … 12). m = 0 ist Löschung.
  E4  Zweigmetrik je Schritt t: Nutzbit k = t mod K, Softbits (z_i, m_i) der Ringplätze TBV_PERM[i·K + k], i = 0, 1, 2.
      Marke λ = 4·c_0 + 2·c_1 + c_2 (c_i Kodebit von Strom i):
          BM(λ) = Σ_i [c_i ≠ z_i]·m_i          (u6, 0 … 3·VM = 36)
          BM(7 − λ) = Σ_i m_i − BM(λ)          (Gegenzweig: alle drei Kodebit gekippt)
      Herleitung: Σ_i (1 − 2c_i)·L_i = Σ_i |L_i| − 2·Σ_{c_i ≠ z_i} |L_i|, also ist das Minimum von Σ BM genau der Pfad
      größter Korrelation (ML für die Softbits). Je Schritt nur 8 Werte; sie hängen nicht vom Zustand ab.
  E5  Zweigmarke des Schmetterlings s = 0 … 31: λ_s = 4·par(2s & 0x6D) + 2·par(2s & 0x4F) + par(2s & 0x57) (Tafel LAB).
      Die Übergänge s → 2s und s + 32 → 2s + 1 tragen λ_s, die Übergänge s → 2s + 1 und s + 32 → 2s tragen 7 − λ_s
      (alle drei Generatoren haben Bit 0 und Bit 6 gesetzt; Selbsttest 1).
  E6  ACS, Pfadmetrik PM u9 modulo 512 (W = 9). Anfang: PM[s] = 0 für alle 64 Zustände. Je Schritt und s = 0 … 31:
          a = PM[s], b = PM[s + 32];  m0 = a + BM(λ_s), m1 = b + BM(7 − λ_s), m2 = a + BM(7 − λ_s), m3 = b + BM(λ_s)
          (alle mod 512);  d0 = (1 ≤ (m0 − m1) mod 512 ≤ 255),  PM'[2s] = d0 ? m1 : m0;
                           d1 = (1 ≤ (m2 − m3) mod 512 ≤ 255),  PM'[2s + 1] = d1 ? m3 : m2.
      Entscheidungswort D[t] (64 bit): Bit 2s = d0, Bit 2s + 1 = d1 (Anordnung wie hnap_viterbi27); Gleichstand → 0
      (Vorgänger s). Vorgänger von Zustand x nach Schritt t: (x >> 1) | (D[t][x] << 5).
      NORMIERUNG (ENTSCHEIDUNG): keine – Modulo-Arithmetik wie hnap_viterbi27 und libfec. Beweis: BM ∈ [0, 36]; jeder
      Zustand ist von jedem anderen in genau 6 Schritten erreichbar, also liegen nach Schritt t alle PM in
      [min PM_{t−6}, min PM_{t−6} + 6·36] (Spanne ≤ 216) und alle Kandidaten m0 … m3 in [min PM_{t−7}, … + 7·36 = 252].
      Jede verglichene Differenz ist kleiner als 256 = 2^(W−1), der Vergleich über das Vorzeichen der 9-bit-Differenz
      ist also gleich dem der unbegrenzten Zahlen (Selbsttest 7: bitgleich). Allgemein: 7·3·VM < 2^(W−1).
      Gemessen (Selbsttest 7, eigene Läufe): Spanne rauschfrei 96/132 (AL1) bzw. 144/180 (AL3, SB, RA) für PM/Kandidaten,
      im Rauschen 34 … 90 – die größte Spanne entsteht bei sicheren Softbits, nicht im Rauschen. Deshalb reichen 8 bit
      NICHT: mit W = 8 sind rauschfreie Blöcke zu 100 % falsch (Selbsttest 7; AL1 +10 dB 997 von 1000 falsch).
  E7  Schritte T = U·K mit U = 4 Umläufen (Plan): SW 144, SB 256, RA 136; Schritt t liest das Nutzbit k = t mod K.
  E8  Bester Endzustand nach Schritt T − 1: s* = erster Zustand der Folge s = 0 … 63 mit der kleinsten PM, verglichen wie
      E6 über das Vorzeichen der 9-bit-Differenz (ersetzen nur bei „echt kleiner“, Gleichstand → kleinerer Index). Wegen
      der Spanne ≤ 216 ist die Ordnung eindeutig; ein Vergleicherbaum mit Vorzug des kleineren Index ergibt dasselbe.
  E9  Rückverfolgung ab s*: für t = T − 1, T − 2, … , t0: wenn t < t0 + K, ist b_{t mod K} = s & 1; dann
      s = (s >> 1) | (D[t][s] << 5). t0 = ⌊(U − 1)·K/2⌋: SW 54, SB 96, RA 51. Die Nutzbit liefern die Schritte t0 …
      t0 + K − 1 (SW 54 … 89: b_18 … b_35, b_0 … b_17), davor t0 Schritte Einschwingen, dahinter T − t0 − K Schritte
      Rückverfolgungstiefe (SW 54/54, SB 96/96, RA 51/51; ≥ 5·(7 − 1) = 30). Die Bits fallen rückwärts an
      (b_{(t0+K−1) mod K} zuerst) und werden auf ihren Platz k = t mod K geschrieben.
  E10 Prüfsumme: SW Kennung KN = CRC16(b_0 … b_19) ⊕ (b_20 … b_35 als Zahl, b_20 höchstwertig) → Treffer, Kennungsart
      und Doppeltreffer in ng_sw_rx wie heute (steuer_fest S5–S7); SB crc_ok = (CRC16(b_0 … b_47) = b_48 … b_63);
      RA crc_ok = (CRC8(b_0 … b_25) = b_26 … b_33).
  EIGENSCHAFT (gemeldet, Selbsttest 11): Softwerte alle 0 (keine Energie, alle Plätze Löschung) → alle BM 0, alle
      Entscheidungen 0, s* = 0, Blockbits 0 – und der Nullblock besteht CRC16/CRC8 ohne Startwert und Schluss-XOR
      (Systemblock und Anfrage „gültig“, Steuerwort mit Kennung 0). Abhilfe läge im Protokoll (Startwert oder Maske der
      Prüfsumme), nicht im Dekoder.

==================================================================================================== Entscheidungen
  (D1) Softbit statt u8 von T2: Vorzeichen-Betrag 5 bit mit Betrag ≤ 12 und minimaler Zweigmetrik (E4). Grund: mit
       9-bit-PM (Plan) darf BM höchstens 36 erreichen (E6); hnap_viterbi27 erreicht das, indem es die Summe der u8-Werte
       um 5 bit schiebt (Stufe der Zweigmetrik 32 u8 = 7,5 S = 1,33 LLR, steuer.txt Teil U: 13–29 % mehr Blockfehler als
       gleit). Hier ist die Stufe 1/0,375 = 2,67 S = 0,47 LLR, ohne Schieben. Kurzlauf (eigene Läufe, je 3000–5000
       Blöcke, AWGN, Kanal bekannt, gleiche Blöcke; Fehler gleit / fest): AL1 +1,5 dB 158/168, AL2 −1,8 dB 180/182,
       AL3 −3,5 dB 156/159, SB −5,5 dB 65/70, RA −5,0 dB 113/118 – zusammen 672/697 = +3,7 %. Mit Betrag ≤ 7 (s4) bei der
       besten Skala 5/16 zusammen 775 (+11 % gegen die Vorgabe), mit ≤ 15 (braucht W = 10) 692 … 701 (gleich).
       Zweiter Kurzlauf (je 5000 Blöcke beim Punkt „1-%-Punkt − 0,5 dB“, gepaart, tbv_messung.job_abcd), Blockfehler
       fest / gleit / gleit(q) / T3 u8 / T2 heute: AL1 +1,5 dB 141/129/135/154/247, AL2 −1,8 dB 151/147/146/171/408,
       AL3 −3,5 dB 137/129/131/145/368, SB −5,7 dB 198/185/186/224/340, RA −5,1 dB 175/167/172/172/434; zusammen
       802/757/770/866/1797. In dB (S): Steigung der Kurven eine Dekade je ≈ 1,25 dB (steuer.txt (i) T3 gleit 10 %/1 %:
       AL1 +0,84/+2,04, SB −6,42/−5,15, AL4 −5,61/−4,26), also ln 10/1,25 = 1,84 je dB: fest gegen gleit ln(802/757)/1,84
       = 0,03 dB, T3 u8 gegen fest 0,04 dB, T2 heute gegen T3 fest ln(1797/802)/1,84 = 0,44 dB. Die Messung (Teil A)
       ersetzt diese Schätzung.
  (D2) Skala 3/8 auf |S|: Die Begrenzung von T2 bleibt (u8 = 127 − rshr(17·S, 2) sättigt ab |S| = 30, hier m ab |S| =
       31, also |LLR| ≈ 5,3 bzw. 5,5, weil q = 4√2·LLR). Neu ist nur die Stufe. Kurzlauf über a = 1/4 … 1 (Fehler summiert
       über die fünf Fälle oben, gleit 672): a = 1/4 732, 5/16 691, 3/8 697, 7/16 698, 1/2 754 – 5/16 … 7/16 gleichauf,
       gewählt 3/8 (Sättigung genau bei einem vollen Softwert |q| = 31, Totzone nur |S| ≤ 1).
  (D3) W = 9 (Plan) mit Modulo-Arithmetik ohne Normierung (E6): spart den Minimum-Baum über 64 Metriken und die 8
       Subtrahierer; der Vergleich braucht nur das Vorzeichen der 9-bit-Differenz.
  (D4) Anfang alle PM = 0, Rückverfolgung ab dem besten Endzustand, U = 4 (Plan; steuer.txt Teil U: U = 3 2–11 % mehr
       Blockfehler, U = 6 1–5 % weniger). Gleiche U für alle drei Blockarten. Kurzlauf (4000 Blöcke, fest/gleit):
       AL3 −3,5 dB U2 150/141, U3 117/120, U4 113/115, U6 112/113; AL1 +1,0 dB U2 414/399, U3 349/336, U4 340/324,
       U6 333/319. Ein kleineres U für SB (K = 64, Einschwingen 96 Schritte) misst tbv_messung.py Teil C.
  (D5) Fenster der Nutzbit symmetrisch t0 = ⌊(U − 1)·K/2⌋ wie steuer.viterbi_gleit (gleiche Entscheidungen wie der
       Gleitkomma-Bezug bis auf die Arithmetik).
  (D6) Ringsumme und Softbit bleiben vor dem Dekoder (heute ng_sw_rx S2/S3, nur L = 108/192/102 statt 72); ng_tbv liest
       einen Softbit-Speicher L × 5 bit über TBV_PERM. Ob die Ringsumme in ng_sw_rx bleibt oder nach ng_tbv wandert,
       entscheidet die Naht C3; die Arithmetik ist dieselbe.

==================================================================================================== Takte (4 Schmetterlinge)
  Aufbau (Annahmen der Rechnung, takte()): Gruppe g = 0 … 7 rechnet die Schmetterlinge s = 4g … 4g + 3 (neue Zustände
  8g … 8g + 7), 8 Takte je Schritt. Gruppe g von Schritt t + 1 braucht die Gruppen ⌊g/2⌋ und 4 + ⌊g/2⌋ von Schritt t;
  mit einer ACS-Latenz ≤ 4 Takte gibt es keine Pause zwischen den Schritten (angenommen 3: PM lesen | addieren und
  vergleichen | schreiben). Die 3 Softbits und 8 Zweigmetriken eines Schritts werden im vorigen Schritt vorausgelesen.
  Bester Endzustand laufend über die 8 neuen PM des letzten Schritts (+2 Takte). Rückverfolgung 1 Schritt je Takt,
  Entscheidungsspeicher T × 64 bit (SB: 256 × 64 = 16 384 bit, ein RAMB18 als 256 × 72), Lesen 2 Takte Latenz.
      Dekoder = 1 (Auftrag) + 8·T + 3 + 2 + (T − t0) + 2:   SW 1 250 Takte, SB 2 216, RA 1 181
  Vorgabe Plan §2.1 Nr. 14: ≤ 1 400 Takte je Steuerwort-Kandidat → erfüllt (150 Takte Reserve; mit 2 Schmetterlingen
  wären es 2 402, mit 8 Schmetterlingen 674). Dazu je Auftrag Ringsumme E + 4 Takte (AL1/2/3 84/164/244, SB 724, RA 324)
  und Prüfsumme bitseriell (21 / 49 / 27 Takte). Fristen (Plan §1.3, fristen()):
      Nr. 1 Steuerworte, 5 Kandidaten, Rechnung des Plans 1 073 + 1 066 + 250 + 5 × (240 + D): T2 9 279, T3 9 839 Takte
            → Reserve 4 209 (Raster 128; T2 4 769, Plan mit 1 400 Takten 3 459) bzw. 22 642 Takte (Betrieb; T2 23 202).
      SB  (UE) muss vor dem Steuerbereich des nächsten Unterrahmens fertig sein: 9 Symbole (DL 59 … SF1/3) = 78 336
            Takte (Raster 128); gebraucht (S) 1 073 + 1 066 + 750 + 724 + 2 216 + 49 = 5 878.
      RA  (BS) bis SF_TICK (DL-Symbol 50, Plan §1.3 Nr. 6): Anfrage endet UL-SF0 57 = DL SF1/27, also 22 Symbole = 191 488
            Takte (Raster 128); gebraucht (S) 1 073 + 1 066 + 333 + 324 + 1 181 + 27 = 4 004.

==================================================================================================== Prüfvektoren
  pruefvektoren() → Liste von dict je Fall: Blockarten AL1, AL2, AL3, SB, RA, je Bedingung rauschfrei (q = ±31), schwach
  (q = ±2), 1-%-Punkt und 3 dB darunter (Gauß-Softwerte, fester Startwert), Sättigung (|q| = 31, 3 Vorzeichen gekippt),
  alle q = 0; dazu Steuerworte mit den Kennungen 0xFFFF und 0xFFFE. Felder: name, art, fall, K, L, E, T, t0, ek,
  gesendet (Blockbits als Zahl, b_0 höchstwertig), ring (L Bit), ring_bytes, q (E), S (L), z/m (L), bm (K × 8), pm {t: 64 Werte
  u9} nach den Schritten 0, 1, 7, K − 1, K, t0, t0 + K − 1, T − 1, d (T Worte zu 64 bit), best, pm_best, bits (K),
  block (Zahl), pruef (Kennung bzw. crc_ok), richtig (block = gesendet).
  schreibe_vektoren(ORDNER): je Fall ein Unterordner NN_name mit info.txt (Schlüssel = Wert), q.hex (E Zeilen, s6 als 2
  Hex-Ziffern, 6-bit-Zweierkomplement), ring.hex (Bytes des TXMEM), s.hex (L Zeilen, s8), soft.hex (L Zeilen,
  {z, m[3:0]}), bm.hex (K·8 Zeilen, Zeile 8k + λ), pm_tNNN.hex (64 Zeilen, 3 Ziffern), d.hex (T Zeilen, 16 Ziffern, Bit
  2s + x = Entscheidung von Zustand 2s + x), aus.hex (best, pm_best, block, pruef je eine Zeile); dazu faelle.txt.
"""
import hashlib
import math
import os
import sys

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import numpy as np                                # noqa: E402

import steuer as st                               # noqa: E402

# ---------------------------------------------------------------------------------------------------- Blockarten
ARTEN = {"SW": 36, "SB": 64, "RA": 34}            # Blockbit K je Blockart
NUTZ = {"SW": 20, "SB": 48, "RA": 26}             # davon Nutzbit (vor der Prüfsumme)
E_FALL = {"AL1": ("SW", 80), "AL2": ("SW", 160), "AL3": ("SW", 240), "SB": ("SB", 720), "RA": ("RA", 320)}
FAELLE = tuple(E_FALL)
KAND = ((0, 1), (1, 1), (2, 1), (0, 2), (0, 3))   # Steuerwort-Kandidaten wie steuer_fest.KAND
POLY = st.POLY["T3"]                              # (0x6D, 0x4F, 0x57)
N_STROM = 3


def ring_l(art):
    return N_STROM * ARTEN[art]


TBV_IDX = {art: st.rm_index(N_STROM, K, N_STROM * K)[0].astype(np.int64) for art, K in ARTEN.items()}
TBV_PERM = {}                                     # Kodebit i·K + k → Ringplatz
for _a, _v in TBV_IDX.items():
    _p = np.empty_like(_v)
    _p[_v] = np.arange(len(_v))
    TBV_PERM[_a] = _p

_PAR = np.array([bin(x).count("1") & 1 for x in range(128)], dtype=np.int64)
LAB = np.array([4 * _PAR[(2 * s) & POLY[0]] + 2 * _PAR[(2 * s) & POLY[1]] + _PAR[(2 * s) & POLY[2]]
                for s in range(32)], dtype=np.int64)
_LBIT = np.array([[(l >> 2) & 1, (l >> 1) & 1, l & 1] for l in range(8)], dtype=np.int64)   # (8, 3): c_i der Marke λ


def n_sum(L, E):
    """Zahl der Summanden je Ringplatz"""
    return np.bincount(np.arange(E) % L, minlength=L)


class Par:
    """Arithmetik: vm Betragsgrenze der Softbits, ks/sh Skala (m = min((|S|·ks + 2^(sh−1)) >> sh, vm)), w Breite der
    Pfadmetrik in bit (None = unbegrenzt, nur als Bezug), u Umläufe"""

    def __init__(self, vm=12, ks=3, sh=3, w=9, u=4):
        self.vm, self.ks, self.sh, self.w, self.u = vm, ks, sh, w, u

    def kopie(self, **kw):
        p = Par(self.vm, self.ks, self.sh, self.w, self.u)
        for k, v in kw.items():
            setattr(p, k, v)
        return p

    def bm_max(self):
        return N_STROM * self.vm

    def sicher(self):
        """Vergleich modulo 2^w beweisbar exakt (E6): 7·BM_max < 2^(w−1)"""
        return self.w is None or 7 * self.bm_max() < (1 << (self.w - 1))

    def name(self):
        return "VM %d, Skala %d/2^%d, W %s, U %d" % (self.vm, self.ks, self.sh, self.w, self.u)


VORGABE = Par()


# ---------------------------------------------------------------------------------------------------- Sender
def block_bits(nutz, art, ek=None):
    """Nutzbits (B, NUTZ[art]) → Blockbits (B, K) mit Prüfsumme (SW: ek (B,) nötig)"""
    if art == "SW":
        return st.steuerwort(nutz, np.asarray(ek, dtype=np.int64))
    return st.systemblock(nutz) if art == "SB" else st.ra_anfrage(nutz)


def kodiere_ring(bits, art):
    """K1/K2: Blockbits (B, K) → Ring (B, L), so wie die Software ihn liefert"""
    assert bits.shape[1] == ARTEN[art]
    d = st.kodiere(bits, "T3")                                            # (B, 3, K)
    return d.reshape(bits.shape[0], -1)[:, TBV_IDX[art]]


def sendebits(ring, E):
    """K3: e_j = Ring[j mod L]"""
    return ring[:, np.arange(E) % ring.shape[1]]


def ring_bytes(ring):
    """K3: Ring (B, L) → TXMEM-Bytes (B, ⌈L/8⌉), Ringbit j = Bit j mod 8 von Byte j div 8"""
    B, L = ring.shape
    nb = -(-L // 8)
    r = np.zeros((B, 8 * nb), dtype=np.int64)
    r[:, :L] = ring
    return (r.reshape(B, nb, 8) << np.arange(8)[None, None, :]).sum(2)

def zahl(bits):
    """Bits (K,) bzw. (B, K), b_0 höchstwertig → Python-Zahl bzw. Liste (auch für K = 64 ohne Überlauf)"""
    b = np.asarray(bits)
    if b.ndim == 1:
        return int("".join(str(int(x)) for x in b), 2)
    return [zahl(z) for z in b]


# ---------------------------------------------------------------------------------------------------- Empfang
def ringsumme(q, L):
    """E2: Softwerte (B, E) → Ringsumme (B, L), ganzzahlig"""
    q = np.asarray(q, dtype=np.int64)
    B, E = q.shape
    v = np.concatenate([q, np.zeros((B, (-E) % L), dtype=np.int64)], axis=1)
    return v.reshape(B, -1, L).sum(1)


def softbits(S, par=VORGABE):
    """E3: Ringsumme → Softbit als Zahl v = z ? −m : m (z = S < 0; bei m = 0 ist z ohne Wirkung)"""
    S = np.asarray(S, dtype=np.int64)
    a = np.abs(S) * par.ks
    m = (a + (1 << (par.sh - 1))) >> par.sh if par.sh > 0 else a
    m = np.minimum(m, par.vm)
    return np.where(S < 0, -m, m)


def zm(v, S=None):
    """Softbit → (z, m) wie im Speicher; z aus S, wenn gegeben (auch bei m = 0)"""
    v = np.asarray(v, dtype=np.int64)
    z = (np.asarray(S) < 0) if S is not None else (v < 0)
    return z.astype(np.int64), np.abs(v)


def zweigmetriken(v, art):
    """E4: Softbits (B, L) → BM (B, K, 8): Nutzbit k, Marke λ"""
    K = ARTEN[art]
    p = TBV_PERM[art]
    vi = np.stack([v[:, p[i * K:(i + 1) * K]] for i in range(N_STROM)], axis=2)   # (B, K, 3)
    kost1 = np.maximum(vi, 0)                                              # Kosten von c_i = 1 (z = 0, m > 0)
    kost0 = np.maximum(-vi, 0)                                             # Kosten von c_i = 0 (z = 1)
    return np.einsum("bki,li->bkl", kost1, _LBIT) + np.einsum("bki,li->bkl", kost0, 1 - _LBIT)


def bitfolge(art, u=VORGABE.u):
    """E7/E9: (Schrittzahl T, erster Schritt t0 der Nutzbit)"""
    K = ARTEN[art]
    return u * K, ((u - 1) * K) // 2


def dekodiere(v, art, par=VORGABE, schnapp=(), mit_d=False, spanne=False):
    """E5–E9: Softbits (B, L) → dict(bits (B, K), best (B,), pm (B, 64) nach dem letzten Schritt, schnapp {t: PM nach
    Schritt t}, T, t0; d (T, B, 64) bei mit_d; spanne = (größte Spanne der PM, der Kandidaten) nur bei w = None)"""
    B = v.shape[0]
    K = ARTEN[art]
    T, t0 = bitfolge(art, par.u)
    bm = zweigmetriken(v, art)
    bmL = np.ascontiguousarray(bm[:, :, LAB].transpose(1, 0, 2))           # (K, B, 32): BM(λ_s)
    bmG = np.ascontiguousarray(bm[:, :, 7 - LAB].transpose(1, 0, 2))       # BM(7 − λ_s)
    W = par.w
    pm = np.zeros((B, 64), dtype=np.int64)
    d = np.empty((T, B, 64), dtype=bool)
    snap = {}
    sp_pm = sp_k = 0
    if W is not None:
        MASK, HALF = (1 << W) - 1, 1 << (W - 1)
    for t in range(T):
        k = t % K
        a, b = pm[:, :32], pm[:, 32:]
        m0 = a + bmL[k]
        m1 = b + bmG[k]
        m2 = a + bmG[k]
        m3 = b + bmL[k]
        if W is None:
            if spanne:
                hi = np.maximum(np.maximum(m0, m1), np.maximum(m2, m3)).max(1)
                lo = np.minimum(np.minimum(m0, m1), np.minimum(m2, m3)).min(1)
                sp_k = max(sp_k, int((hi - lo).max()))
            d0 = m0 > m1
            d1 = m2 > m3
        else:
            m0 &= MASK
            m1 &= MASK
            m2 &= MASK
            m3 &= MASK
            x0 = (m0 - m1) & MASK
            x1 = (m2 - m3) & MASK
            d0 = (x0 >= 1) & (x0 < HALF)
            d1 = (x1 >= 1) & (x1 < HALF)
        neu = np.empty_like(pm)
        neu[:, 0::2] = np.where(d0, m1, m0)
        neu[:, 1::2] = np.where(d1, m3, m2)
        d[t, :, 0::2] = d0
        d[t, :, 1::2] = d1
        pm = neu
        if spanne and W is None:
            sp_pm = max(sp_pm, int((pm.max(1) - pm.min(1)).max()))
        if t in schnapp:
            snap[t] = pm.copy()
    best = bester(pm, W)
    aus = dict(bits=rueckverfolgung(d, best, K, t0), best=best, pm=pm, schnapp=snap, T=T, t0=t0)
    if mit_d:
        aus["d"] = d
    if spanne:
        aus["spanne"] = (sp_pm, sp_k)
    return aus


def bester(pm, W):
    """E8: Folge s = 0 … 63, ersetzen bei sgn_W(PM[s] − PM[best]) < 0"""
    if W is None:
        return np.argmin(pm, axis=1)
    MASK, HALF = (1 << W) - 1, 1 << (W - 1)
    idx = np.arange(pm.shape[0])
    best = np.zeros(pm.shape[0], dtype=np.int64)
    for s in range(1, 64):
        x = (pm[:, s] - pm[idx, best]) & MASK
        best = np.where(x >= HALF, s, best)
    return best


def rueckverfolgung(d, best, K, t0):
    """E9: Entscheidungen (T, B, 64), bester Endzustand (B,) → Blockbits (B, K)"""
    T, B = d.shape[:2]
    bits = np.empty((B, K), dtype=np.uint8)
    idx = np.arange(B)
    s = best.astype(np.int64).copy()
    for t in range(T - 1, t0 - 1, -1):
        if t < t0 + K:
            bits[:, t % K] = s & 1
        s = (s >> 1) | (d[t, idx, s].astype(np.int64) << 5)
    return bits


def pruefe(bits, art):
    """E10: SW → Kennung KN (B,), SB/RA → crc_ok (B,)"""
    return st.kennung_aus(bits) if art == "SW" else st.crc_gut(bits, art)


def kette(q, art, par=VORGABE, **kw):
    """E2–E10: Softwerte (B, E) eines Auftrags → dict (Felder von dekodiere, dazu S, v, pruef)"""
    S = ringsumme(q, ring_l(art))
    v = softbits(S, par)
    aus = dekodiere(v, art, par, **kw)
    aus.update(S=S, v=v, pruef=pruefe(aus["bits"], art))
    return aus


def kandidat_q(soft, c):
    """Softwerte (B, 240) der Form 1 → Softwerte des Steuerwort-Kandidaten c (B, 80·n)"""
    s0, n = KAND[c]
    return soft[:, 80 * s0:80 * (s0 + n)]


# ---------------------------------------------------------------------------------------------------- Bezüge
def ringsumme_f(x, L):
    x = np.asarray(x, dtype=np.float64)
    B, E = x.shape
    v = np.concatenate([x, np.zeros((B, (-E) % L))], axis=1)
    return v.reshape(B, -1, L).sum(1)


def gleit(L_e, art, u=4):
    """Gleitkomma-Bezug: steuer.viterbi_gleit (T3, U Umläufe, Anfang alle 0, bester Endzustand) auf der Summe der
    Wiederholungen der float-LLR je Sendebit L_e (B, E) → Blockbits (B, K). Gleich steuer.dekodiere(L_e, "T3", K)."""
    K = ARTEN[art]
    S = ringsumme_f(L_e, ring_l(art))
    Ld = S[:, TBV_PERM[art]].reshape(S.shape[0], N_STROM, K)
    return st.viterbi_gleit(Ld.astype(np.float32), "T3", u)


def u8_t2(S):
    """Softbit u8 von T2 heute (steuer_fest S3): min(max(127 − rshr(17·S, 2), 0), 254)"""
    return np.clip(127 - ((17 * np.asarray(S, dtype=np.int64) + 2) >> 2), 0, 254)


_PERM2 = {}


def t2_ring(bits):
    """T2-Ring (2K Bit) wie heute (steuer.anpassen(steuer.kodiere(bits, "T2"), 2K))"""
    return st.anpassen(st.kodiere(bits, "T2"), 2 * bits.shape[1])


def t2_heute(q, K, u=6):
    """T2 mit der Arithmetik von hnap_viterbi27 (steuer_fest S2–S4; für K = 36 bitgleich zu steuer_fest.vit_schnell,
    Selbsttest 10): Softwerte (B, E) des T2-Rings → Blockbits (B, K). SB/RA: Rückfall des Plans (§2.1 Nr. 14)"""
    if K not in _PERM2:
        idx = st.rm_index(2, K, 2 * K)[0]
        p = np.empty_like(idx)
        p[idx] = np.arange(2 * K)
        _PERM2[K] = p
    u8 = u8_t2(ringsumme(q, 2 * K))
    sb = u8[:, _PERM2[K]].reshape(u8.shape[0], 2, K)
    return st.viterbi_fest(sb, "T2", U=u)


def t3_u8(q, art, u=6):
    """T3 mit der Arithmetik von hnap_viterbi27 (u8 wie T2, Zweigmetrik (Σ + 1) >> 5, Anfang Zustand 0, 8m + 6
    Schritte, Rückverfolgung ab Zustand 0) – so ist „T3 fest“ in Plan §2.3 / steuer.txt gemessen"""
    K = ARTEN[art]
    u8 = u8_t2(ringsumme(q, ring_l(art)))
    sb = u8[:, TBV_PERM[art]].reshape(u8.shape[0], N_STROM, K)
    return st.viterbi_fest(sb, "T3", U=u)


def gauss_softwerte(rng, e, es_db):
    """AWGN, Kanal und N0 bekannt (Bedingung (i) von steuer.txt): Sendebits (B, E) → (LLR float, Softwerte q s6).
    LLR = 2√2·y/n0 mit y = (1 − 2e)/√2 + Rauschen (Varianz n0/2), n0 = 10^(−Es/N0/10) je Zelle; q = sat6(⌊4√2·LLR + ½⌋)"""
    n0 = 10.0 ** (-es_db / 10.0)
    y = (1.0 - 2.0 * e) / math.sqrt(2.0) + rng.standard_normal(e.shape) * math.sqrt(n0 / 2.0)
    L = 2.0 * math.sqrt(2.0) * y / n0
    q = np.clip(np.floor(4.0 * math.sqrt(2.0) * L + 0.5), -31, 31).astype(np.int64)
    return L, q


# ---------------------------------------------------------------------------------------------------- Takte, Fristen
TK = dict(start=1, lat=3, best=2, rv=2)           # Annahmen des Aufbaus (Kopf „Takte“)
SYM_128, SYM_BETRIEB = 8704, 26562.5              # Takte je Symbol (einbau_plan_c.md:4)
PLAN = dict(laden=1073, e1=1066, demap=250, summen=240, vit_t2=1138, fertig_t2=9279, res_128=4769, res_betrieb=23202,
            vorgabe=1400)                         # einbau_plan_c.md:82 (§1.3 Nr. 1), :110 (§2.1 Nr. 14)


def takte(art, E=None, P=4, par=VORGABE):
    """Takte je Auftrag für P Schmetterlinge je Takt → dict(acs, dekoder, ringsumme, crc, summe)"""
    T, t0 = bitfolge(art, par.u)
    acs = T * (32 // P)
    dek = TK["start"] + acs + TK["lat"] + TK["best"] + (T - t0) + TK["rv"]
    E = E if E is not None else E_FALL[{"SW": "AL3", "SB": "SB", "RA": "RA"}[art]][1]
    rs = E + 4
    crc = NUTZ[art] + 1
    return dict(T=T, t0=t0, acs=acs, rueck=T - t0, dekoder=dek, ringsumme=rs, crc=crc, summe=rs + dek + crc)


def fristen(par=VORGABE, P=4):
    """Plan §1.3: Steuerworte (Nr. 1), Systemblock und Anfrage → dict"""
    d_sw = takte("SW", par=par, P=P)["dekoder"]
    vor = PLAN["laden"] + PLAN["e1"] + PLAN["demap"]
    t3 = vor + 5 * (PLAN["summen"] + d_sw)
    t2 = vor + 5 * (PLAN["summen"] + PLAN["vit_t2"])
    assert t2 == PLAN["fertig_t2"]
    grenze_128 = PLAN["fertig_t2"] + PLAN["res_128"]
    grenze_b = PLAN["fertig_t2"] + PLAN["res_betrieb"]
    # genauer mit den Summen der Kandidaten (Σ 80·n = 640) und CRC 21 + Wahl/Vergleich/Ablage ≈ 10 je Kandidat
    # (ng_sw_rx.v:63-69)
    t3_genau = vor + 640 + 5 * (d_sw + 4 + 21 + 10)
    sb = takte("SB", par=par, P=P)
    ra = takte("RA", par=par, P=P)
    sb_braucht = PLAN["laden"] + PLAN["e1"] + 3 * PLAN["demap"] + sb["summe"]
    ra_braucht = PLAN["laden"] + PLAN["e1"] + round(PLAN["demap"] * 4 / 3) + ra["summe"]
    return dict(d_sw=d_sw, t2=t2, t3=t3, t3_genau=t3_genau, res_128=grenze_128 - t3, res_betrieb=grenze_b - t3,
                res_128_genau=grenze_128 - t3_genau, res_plan_1400=grenze_128 - (vor + 5 * (PLAN["summen"] + 1400)),
                sb_braucht=sb_braucht, sb_frist_128=9 * SYM_128, sb_frist_betrieb=9 * SYM_BETRIEB,
                ra_braucht=ra_braucht, ra_frist_128=22 * SYM_128, ra_frist_betrieb=22 * SYM_BETRIEB)


# ---------------------------------------------------------------------------------------------------- Prüfvektoren
PUNKT_1PC = {"AL1": 2.0, "AL2": -1.3, "AL3": -2.7, "SB": -5.2, "RA": -4.6}   # ≈ 1-%-Punkt (i), steuer.txt:10-19


def _ein_fall(name, fall, nutz, ek, q, ring, par=VORGABE):
    art, E = E_FALL[fall]
    K = ARTEN[art]
    T, t0 = bitfolge(art, par.u)
    sn = sorted({0, 1, 7, K - 1, K, t0, t0 + K - 1, T - 1})
    blk = block_bits(nutz[None, :], art, None if ek is None else np.array([ek]))
    a = kette(q[None, :], art, par, schnapp=sn, mit_d=True)
    S = a["S"][0]
    z, m = zm(a["v"][0], S)
    dw = [int(sum(int(a["d"][t, 0, s]) << s for s in range(64))) for t in range(T)]
    bits = a["bits"][0]
    blk_z = zahl(bits)
    return dict(name=name, art=art, fall=fall, K=K, L=ring_l(art), E=E, T=T, t0=t0, ek=ek,
                gesendet=zahl(blk[0]), ring=ring.tolist(), ring_bytes=ring_bytes(ring[None, :])[0].tolist(),
                q=q.tolist(), S=S.tolist(), z=z.tolist(), m=m.tolist(),
                bm=zweigmetriken(a["v"], art)[0].tolist(), pm={t: a["schnapp"][t][0].tolist() for t in sn}, d=dw,
                best=int(a["best"][0]), pm_best=int(a["pm"][0, a["best"][0]]), bits=bits.tolist(), block=blk_z,
                pruef=int(a["pruef"][0]), richtig=bool(blk_z == zahl(blk[0])))


def pruefvektoren(seed=20261128, par=VORGABE):
    """Prüfvektoren für einen RTL-Prüfstand (Kopf „Prüfvektoren“); deterministisch"""
    rng = np.random.default_rng(seed)
    aus = []
    for fall in FAELLE:
        art, E = E_FALL[fall]
        faelle = ["rauschfrei", "schwach", "1pc", "tief", "saettigung", "null"]
        if art == "SW":
            faelle += ["kennung_ffff", "kennung_fffe"]
        for f in faelle:
            nutz = rng.integers(0, 2, NUTZ[art], dtype=np.uint8)
            ek = int(rng.integers(1, 0xFFF0)) if art == "SW" else None
            if f == "kennung_ffff":
                ek = 0xFFFF
            if f == "kennung_fffe":
                ek = 0xFFFE
            blk = block_bits(nutz[None, :], art, None if ek is None else np.array([ek]))
            ring = kodiere_ring(blk, art)[0]
            e = sendebits(ring[None, :], E)[0].astype(np.int64)
            if f in ("rauschfrei", "kennung_ffff", "kennung_fffe"):
                q = 31 * (1 - 2 * e)
            elif f == "schwach":
                q = 2 * (1 - 2 * e)
            elif f in ("1pc", "tief"):
                _, q = gauss_softwerte(rng, e[None, :].astype(np.float64), PUNKT_1PC[fall] - (3.0 if f == "tief" else 0.0))
                q = q[0]
            elif f == "saettigung":
                kipp = np.ones(E, dtype=np.int64)
                kipp[rng.choice(E, 3, replace=False)] = -1
                q = 31 * (1 - 2 * e) * kipp
            else:
                q = np.zeros(E, dtype=np.int64)
            aus.append(_ein_fall("%s_%s" % (fall, f), fall, nutz, ek, np.asarray(q, dtype=np.int64), ring, par))
    return aus


def _hx(v, bits):
    return "%0*x" % (-(-bits // 4), int(v) & ((1 << bits) - 1))


def schreibe_vektoren(ordner, par=VORGABE):
    os.makedirs(ordner, exist_ok=True)
    vek = pruefvektoren(par=par)
    zeilen = []
    for i, f in enumerate(vek):
        o = os.path.join(ordner, "%02d_%s" % (i, f["name"]))
        os.makedirs(o, exist_ok=True)
        with open(os.path.join(o, "info.txt"), "w") as h:
            for k in ("name", "art", "fall", "K", "L", "E", "T", "t0", "ek", "gesendet", "best", "pm_best", "block", "pruef",
                      "richtig"):
                h.write("%s = %s\n" % (k, f[k]))
            h.write("par = %s\n" % par.name())
        w = lambda n, werte, b: open(os.path.join(o, n), "w").write("".join(_hx(x, b) + "\n" for x in werte))
        w("q.hex", f["q"], 6)
        w("ring.hex", f["ring_bytes"], 8)
        w("s.hex", f["S"], 8)
        w("soft.hex", [(z << 4) | m for z, m in zip(f["z"], f["m"])], 5)
        w("bm.hex", [x for zeile in f["bm"] for x in zeile], 6)
        for t, werte in f["pm"].items():
            w("pm_t%03d.hex" % t, werte, 9)
        w("d.hex", f["d"], 64)
        w("aus.hex", [f["best"], f["pm_best"], f["block"], f["pruef"]], 64)
        zeilen.append("%02d %-22s art %s E %3d T %3d best %2d block %0*x pruef %s richtig %d" % (
            i, f["name"], f["art"], f["E"], f["T"], f["best"], -(-f["K"] // 4), f["block"], f["pruef"], f["richtig"]))
    open(os.path.join(ordner, "faelle.txt"), "w").write("\n".join(zeilen) + "\n")
    return len(vek)


# ---------------------------------------------------------------------------------------------------- Selbsttest
RING_SOLL = {   # Regressionswerte (Selbsttest 2): Ringbytes des TXMEM für feste Blöcke, Vorbild für ngm_dci.c (C3).
    # Erzeugt mit diesem Modell am 2026-11-28 (kodiere_ring über steuer.kodiere/rm_index); die ersten 9 Bytes des
    # SW-Rings sind der T2-Ring desselben Blocks aus steuer_fest Selbsttest 1 (T3 = T2-Ströme + Strom 2).
    "SW": (0x8A153, 0x1234, "a9 52 de f8 37 1b ee cc 1c 61 7a 89 69 03"),
    "SB": (0xA5C3_0F1E_7B2D, None, "48 68 74 0d bf 45 77 71 bb 97 30 70 60 72 37 0e 06 2e d4 5c 50 f1 ad e7"),
    "RA": (0x2B7_1C9E, None, "ec 17 d7 25 d4 ee 86 66 6b ca 92 bc 30")}



def selbsttest():
    zaehler = [0, 0]

    def melde(name, gut, text=""):
        zaehler[0] += 1
        zaehler[1] += 0 if gut else 1
        print("  %-4s %s %s" % ("gut" if gut else "FEHL", name, text))

    rng = np.random.default_rng(20261128)
    print("1  Tafeln: TBV_PERM/TBV_IDX, Zweigmarken (Gegenzweige = Komplement), Summanden je Ringplatz")
    melde("TBV_PERM ∘ TBV_IDX = Identität (SW 108, SB 192, RA 102 Plätze)",
          all((TBV_PERM[a][TBV_IDX[a]] == np.arange(ring_l(a))).all() for a in ARTEN))
    direkt = True
    for s in range(32):
        lab = lambda r: 4 * _PAR[r & POLY[0]] + 2 * _PAR[r & POLY[1]] + _PAR[r & POLY[2]]
        direkt &= lab(2 * s) == LAB[s] and lab(2 * s + 1) == 7 - LAB[s] and lab(2 * s + 64) == 7 - LAB[s] \
            and lab(2 * s + 65) == LAB[s]
    melde("Marken s→2s = λ_s, s→2s+1 und s+32→2s = 7 − λ_s, s+32→2s+1 = λ_s; jede Marke kommt %s-mal vor"
          % sorted(np.bincount(LAB, minlength=8).tolist()), direkt and (np.bincount(LAB, minlength=8) == 4).all())
    soll = {"AL1": (80, 1, 28, 0), "AL2": (52, 2, 56, 1), "AL3": (24, 3, 84, 2), "SB": (144, 4, 48, 3), "RA": (14, 4, 88, 3)}
    gut = True
    for fall, (n1, w1, n2, w2) in soll.items():
        art, E = E_FALL[fall]
        ns = n_sum(ring_l(art), E)
        gut &= (ns[:n1] == w1).all() and (ns[n1:] == w2).all() and len(ns) == n1 + n2
    melde("Summanden je Ringplatz (AL1 80×1 + 28×0, AL2 52×2 + 56×1, AL3 24×3 + 84×2, SB 144×4 + 48×3, RA 14×4 + 88×3)", gut)

    print("2  Kodierer und Ring gegen steuer.py (Kode T3, Ratenanpassung), TXMEM-Bytes")
    gut = True
    for fall in FAELLE:
        art, E = E_FALL[fall]
        K = ARTEN[art]
        bits = rng.integers(0, 2, (200, K), dtype=np.uint8)
        ring = kodiere_ring(bits, art)
        gut &= (ring == st.anpassen(st.kodiere(bits, "T3"), ring_l(art))).all()
        gut &= (sendebits(ring, E) == st.anpassen(st.kodiere(bits, "T3"), E)).all()
        d = st.kodiere(bits, "T3").reshape(200, -1)
        gut &= (ring[:, TBV_PERM[art]] == d).all()
    melde("Ring = steuer.anpassen(kodiere(…, T3), 3K), Sendebit = steuer.anpassen(…, E), Ring[TBV_PERM[c]] = Kodebit c", gut)
    bits = rng.integers(0, 2, (50, 36), dtype=np.uint8)
    r = kodiere_ring(bits, "SW")
    melde("AL1 = Anfang von AL2 = Anfang von AL3", bool((sendebits(r, 240)[:, :160] == sendebits(r, 160)).all()
                                                     and (sendebits(r, 160)[:, :80] == sendebits(r, 80)).all()))
    gut = True
    txt = []
    for art, (nutz_z, ek, soll_b) in RING_SOLL.items():
        blk = block_bits(st.bits_von([nutz_z], NUTZ[art]), art, None if ek is None else np.array([ek]))
        rb = " ".join("%02x" % x for x in ring_bytes(kodiere_ring(blk, art))[0])
        gut &= rb == soll_b
        txt.append("%s %0*x → %s" % (art, -(-ARTEN[art] // 4), zahl(blk[0]), rb[:23] + " …"))
    melde("feste Ringe (Regressionswerte für ngm_dci.c): %s" % "; ".join(txt), gut)

    print("3  Ringsumme = Summe der Wiederholungen je Kodebit (steuer.zurueck)")
    gut = True
    for fall in FAELLE:
        art, E = E_FALL[fall]
        K = ARTEN[art]
        q = rng.integers(-31, 32, (100, E))
        S = ringsumme(q, ring_l(art))
        ref = st.zurueck(q.astype(np.float32), 3, K).reshape(100, -1)
        gut &= (S[:, TBV_PERM[art]] == ref).all() and np.abs(S).max() <= 124
    melde("alle fünf Fälle, |S| ≤ 124", gut)

    print("4  Softbit E3: Tafel, Symmetrie, Sättigung, Totzone")
    Sx = np.arange(-124, 125)
    v = softbits(Sx)
    gut = bool((v == -softbits(-Sx)).all() and np.abs(v).max() == 12 and (np.diff(v) >= 0).all()
               and (np.abs(v) == np.minimum(np.floor(0.375 * np.abs(Sx) + 0.5), 12)).all())
    gut &= bool(((np.abs(v) == 12) == (np.abs(Sx) >= 31)).all() and ((v == 0) == (np.abs(Sx) <= 1)).all())
    melde("m = min(⌊0,375·|S| + ½⌋, 12); v(−S) = −v(S); monoton; m = 12 ⇔ |S| ≥ 31; m = 0 ⇔ |S| ≤ 1", gut,
          "(|S| 0…8 → m %s)" % np.abs(softbits(np.arange(9))).tolist())

    print("5  Zweigmetrik E4: Gegenzweig, Bereich, Gleichwertigkeit mit der Korrelation")
    vv = rng.integers(-12, 13, (300, 108))
    bm = zweigmetriken(vv, "SW")
    summe_m = np.stack([np.abs(vv[:, TBV_PERM["SW"][i * 36:(i + 1) * 36]]) for i in range(3)], 2).sum(2)
    gut = bool((bm + bm[:, :, ::-1] == summe_m[:, :, None]).all() and bm.min() >= 0 and bm.max() <= 36)
    vi = np.stack([vv[:, TBV_PERM["SW"][i * 36:(i + 1) * 36]] for i in range(3)], 2)
    korr = np.einsum("bki,li->bkl", vi, 1 - 2 * _LBIT)
    gut &= bool((korr == summe_m[:, :, None] - 2 * bm).all())
    melde("BM(λ) + BM(7 − λ) = Σm, 0 ≤ BM ≤ 36, Σ(1 − 2c)·v = Σ|v| − 2·BM", gut)

    print("6  rauschfrei und schwach: alle Fälle fehlerfrei (q = ±31, q = ±2), U = 2 … 6")
    for fall in FAELLE:
        art, E = E_FALL[fall]
        K = ARTEN[art]
        bits = rng.integers(0, 2, (64, K), dtype=np.uint8)
        e = sendebits(kodiere_ring(bits, art), E).astype(np.int64)
        f = 0
        for amp in (31, 2):
            for u in (2, 3, 4, 6):
                f += int((kette(amp * (1 - 2 * e), art, VORGABE.kopie(u=u))["bits"] != bits).any(1).sum())
        melde("%s (E %d)" % (fall, E), f == 0, "Blockfehler %d von %d" % (f, 64 * 8))

    print("7  Modulo-Arithmetik W = 9 bitgleich zur unbegrenzten Rechnung; Spanne; W = 8 reicht nicht")
    for fall, es in (("AL1", 1.0), ("AL3", -3.5), ("SB", -5.5), ("RA", 8.0)):
        art, E = E_FALL[fall]
        K = ARTEN[art]
        B = 1500
        bits = rng.integers(0, 2, (B, K), dtype=np.uint8)
        e = sendebits(kodiere_ring(bits, art), E)
        _, q = gauss_softwerte(rng, e, es)
        q[:100] = 31 * (1 - 2 * e[:100].astype(np.int64))                  # 100 rauschfreie Blöcke dazu
        ref = kette(q, art, VORGABE.kopie(w=None), mit_d=True, spanne=True)
        a = kette(q, art, mit_d=True)
        gleich = bool((a["d"] == ref["d"]).all() and (a["bits"] == ref["bits"]).all() and (a["best"] == ref["best"]).all()
                      and ((a["pm"] - ref["pm"]) % 512 == 0).all())
        sp = ref["spanne"]
        melde("%s %+.1f dB (+ 100 rauschfrei): Entscheidungen, Endzustand, Bits gleich; Spanne PM/Kandidaten %d/%d ≤ 216/252"
              % (fall, es, sp[0], sp[1]), gleich and sp[0] <= 216 and sp[1] <= 252)
    bits = rng.integers(0, 2, (200, 36), dtype=np.uint8)
    q = 31 * (1 - 2 * sendebits(kodiere_ring(bits, "SW"), 240).astype(np.int64))
    f8 = int((kette(q, "SW", VORGABE.kopie(w=8))["bits"] != bits).any(1).sum())
    melde("W = 8 mit VM 12 (Bedingung 7·36 < 128 verletzt): rauschfreie AL3-Worte falsch", f8 > 100,
          "(%d von 200 falsch – deshalb 9 bit)" % f8)

    print("8  Festkomma gegen Gleitkomma (gleiche Blöcke, AWGN, Kanal bekannt)")
    for fall, es, B in (("AL1", 1.5, 2500), ("AL3", -3.5, 2500), ("SB", -5.5, 1500), ("RA", -5.0, 2500)):
        art, E = E_FALL[fall]
        K = ARTEN[art]
        bits = rng.integers(0, 2, (B, K), dtype=np.uint8)
        e = sendebits(kodiere_ring(bits, art), E)
        L, q = gauss_softwerte(rng, e, es)
        g = gleit(L, art)
        a = kette(q, art)
        fg, ff = int((g != bits).any(1).sum()), int((a["bits"] != bits).any(1).sum())
        gl = float((g == a["bits"]).all(1).mean())
        melde("%s %+.1f dB, %d Blöcke: Blockfehler gleit %d, fest %d, gleiche Entscheidung %.1f %%" % (
            fall, es, B, fg, ff, 100 * gl), ff <= 1.25 * fg + 8 and gl >= 0.97)

    print("9  Gleitkomma-Bezug gleit() = steuer.dekodiere(LLR, \"T3\", K) (Rückgewinnung über den Ring = über rm_index)")
    gut = True
    for fall in FAELLE:
        art, E = E_FALL[fall]
        K = ARTEN[art]
        bits = rng.integers(0, 2, (300, K), dtype=np.uint8)
        L, _ = gauss_softwerte(rng, sendebits(kodiere_ring(bits, art), E), PUNKT_1PC[fall] - 1.0)
        gut &= bool((gleit(L, art) == st.dekodiere(L.astype(np.float32), "T3", K)).all())
    melde("alle fünf Fälle, je 300 Blöcke am 1-%-Punkt − 1 dB", gut)

    print("10 T2 heute: t2_heute() bitgleich zu steuer_fest (ng_sw_rx S2–S4, hnap_viterbi27-Modell)")
    import steuer_fest as sfe
    B = 400
    bits = rng.integers(0, 2, (B, 36), dtype=np.uint8)
    e = t2_ring(bits)[:, np.arange(240) % 72]
    _, q = gauss_softwerte(rng, e, -1.0)
    a = t2_heute(q, 36)
    b = sfe.blockbits(sfe.vit_bytes(sfe.vit_eingang(sfe.softbits(sfe.ringsumme(q, 4)))))
    melde("AL3 T2 bei −1 dB, %d Blöcke: gleiche Blockbits wie decode_batch über sw_perm" % B, bool((a == b).all()),
          "(Blockfehler %d)" % int((a != bits).any(1).sum()))

    print("11 Prüfsumme E10 und Nullblock")
    nutz = rng.integers(0, 2, (300, 20), dtype=np.uint8)
    ek = rng.integers(1, 0xFFF0, 300)
    gut = bool((pruefe(block_bits(nutz, "SW", ek), "SW") == ek).all())
    for art in ("SB", "RA"):
        blk = block_bits(rng.integers(0, 2, (300, NUTZ[art]), dtype=np.uint8), art)
        kipp = blk.copy()
        kipp[np.arange(300), rng.integers(0, ARTEN[art], 300)] ^= 1
        gut &= bool(pruefe(blk, art).all() and not pruefe(kipp, art).any())
    melde("Kennung zurückgewonnen; SB/RA: richtige Blöcke bestehen, jeder Einzelbitfehler fällt durch", gut)
    null = {f: kette(np.zeros((1, E_FALL[f][1]), dtype=np.int64), E_FALL[f][0]) for f in ("AL3", "SB", "RA")}
    melde("EIGENSCHAFT Softwerte 0 → Blockbits 0, Endzustand 0; SB- und RA-Prüfsumme bestehen, Steuerwort-Kennung 0 "
          "(gemeldet, siehe Kopf)", all(int(n["bits"].sum()) == 0 and int(n["best"][0]) == 0 for n in null.values())
          and bool(null["SB"]["pruef"][0]) and bool(null["RA"]["pruef"][0]) and int(null["AL3"]["pruef"][0]) == 0)

    print("12 Prüfvektoren: deterministisch, Schnappschüsse folgerichtig, Ergebnis wie erwartet")
    v1 = pruefvektoren()
    v2 = pruefvektoren()
    h = lambda v: hashlib.sha256(repr(v).encode()).hexdigest()
    gut = h(v1) == h(v2)
    for f in v1:
        gut &= f["pm"][f["T"] - 1][f["best"]] == f["pm_best"] and min(
            ((x - f["pm_best"] + 256) % 512) - 256 for x in f["pm"][f["T"] - 1]) == 0
        if f["name"].split("_", 1)[1] in ("rauschfrei", "schwach", "saettigung", "kennung_ffff", "kennung_fffe"):
            gut &= f["richtig"]
        if f["name"].endswith("_null"):
            gut &= f["block"] == 0 and f["best"] == 0
    n_falsch = sum(1 for f in v1 if not f["richtig"])
    melde("%d Fälle, sha256 %s…, %d davon falsch dekodiert (Fälle „tief“/„1pc“/„null“)" % (len(v1), h(v1)[:12], n_falsch),
          gut and 1 <= n_falsch <= 15)

    print("13 Takte (4 Schmetterlinge je Takt) gegen Plan §2.1 Nr. 14 und §1.3")
    fr = fristen()
    tsw, tsb, tra = takte("SW"), takte("SB"), takte("RA")
    melde("Dekoder SW %d ≤ %d Takte (SB %d, RA %d); §1.3 Nr. 1: T3 %d Takte, Reserve %d (Raster 128) / %d (Betrieb)" % (
        tsw["dekoder"], PLAN["vorgabe"], tsb["dekoder"], tra["dekoder"], fr["t3"], fr["res_128"], fr["res_betrieb"]),
        tsw["dekoder"] <= PLAN["vorgabe"] and fr["res_128"] > 0 and fr["res_betrieb"] > 0)
    melde("SB %d ≤ %d, RA %d ≤ %d Takte (Raster 128)" % (fr["sb_braucht"], fr["sb_frist_128"], fr["ra_braucht"],
                                                         fr["ra_frist_128"]),
          fr["sb_braucht"] < fr["sb_frist_128"] and fr["ra_braucht"] < fr["ra_frist_128"])
    ok = zaehler[1] == 0
    print("TBV_FEST %s %d Prüfungen" % ("PASS" if ok else "FAIL", zaehler[0]))
    return ok


def tabelle():
    for art in ARTEN:
        print("TBV_PERM %s (Kodebit i·K + k → Ringplatz, i = 0 … 2): %s" % (art, TBV_PERM[art].tolist()))
    print("Zweigmarken λ_s (s = 0 … 31): %s" % LAB.tolist())
    for fall in FAELLE:
        art, E = E_FALL[fall]
        ns = n_sum(ring_l(art), E)
        print("Summanden %s (L %d, E %d): %s" % (fall, ring_l(art), E, np.bincount(ns).tolist()))
    print("Softbit m(|S|) für |S| = 0 … 32: %s" % np.abs(softbits(np.arange(33))).tolist())
    print("Arithmetik VORGABE: %s, BM ≤ %d, sicher %s" % (VORGABE.name(), VORGABE.bm_max(), VORGABE.sicher()))
    for art in ARTEN:
        for P in (2, 4, 8):
            t = takte(art, P=P)
            print("Takte %s P = %d: T %d, t0 %d, ACS %d, Rückverfolgung %d, Dekoder %d, Ringsumme %d, CRC %d, Summe %d" % (
                art, P, t["T"], t["t0"], t["acs"], t["rueck"], t["dekoder"], t["ringsumme"], t["crc"], t["summe"]))
    for k, v in fristen().items():
        print("Frist %s = %s" % (k, v))


if __name__ == "__main__":
    if "--selbsttest" in sys.argv:
        sys.exit(0 if selbsttest() else 1)
    elif "--tabelle" in sys.argv:
        tabelle()
    elif "--vektoren" in sys.argv:
        o = sys.argv[sys.argv.index("--vektoren") + 1]
        print("%d Fälle nach %s" % (schreibe_vektoren(o), o))
    else:
        print(__doc__)
