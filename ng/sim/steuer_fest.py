#!/usr/bin/env python3
"""steuer_fest.py – bitgenaues Festkommamodell des Steuerwort-Empfangs von HNAP-NG (ng_sw_rx, Arbeitspaket C1.2) und
Messung „Festkomma gegen Gleitkomma“ im Steuerbereich der neuen Lage. Seit C3.3 dazu der Kode T3 mit dem Dekoder ng_tbv
und die Blockarten 1 (Systemblock) und 2 (Anfrage) – Abschnitt „T3 und Blockarten“ unten; mit kode = "T2" (Vorgabe)
rechnet empfang() unverändert wie in C1/C2.

Verbindliche Vorgabe für ng/rtl/ng_sw_rx.v (Einbauplan C §2.1 Nr. 8, Naht ng/fpga/c1_naht.md §5). Eingang sind die
Softwerte s6 des Form-1-Empfangs (ng/sim/schlitz_fest.py, Kopf „Form 1“, F3); Kode, Ratenanpassung und CRC wie
ng/sim/steuer.py (Abschnitte „Formate“, „Kodes“, „Neue Lage“), Dekoder = vorhandener hnap_viterbi27 nach
fpga/model/hnap_fxp/viterbi.py mit zyklischer Softbit-Adresse.

Aufrufe:
  python3 steuer_fest.py --selbsttest          Prüfungen 1–8 (Stand C1, Ausgabe unverändert) und 9–15 (T3, Blockarten,
                                               Formen 2/3), letzte Zeile „STEUER_FEST PASS“ oder „… FAIL“
  python3 steuer_fest.py --tabelle             sw_perm, Kandidaten, Form-1-Konstanten je maske im Klartext
  python3 steuer_fest.py messung BED SENDUNG ES[,ES …] [MAX] [TAU]
        gepaarte Blockfehlerrate: dieselben Blöcke durch den Gleitkomma-Weg von C1.1 (steuer.empfang_c, Dekoder „fest“
        mit float-Softwerten) und den Festkomma-Weg (schlitz_fest Form 1 → Softwerte s6 → ng_sw_rx); BED ii | iii |
        iv30 | iv90 wie steuer_messung.py cbler; SENDUNG 3al1 | al3; ein Prozess je Es/N0 (höchstens 4), je Punkt MAX
        Blöcke (Vorgabe 20000) oder 540 s; TAU „t0:t1“ ändert τ der Korrektur „wiener“ in beiden Wegen (Vorgabe
        0.15:0.03; gleiche Blöcke wie die Vorgabe, also gepaart auch zwischen den τ). Zeilen (TSV) werden an die Datei
        STEUER_FEST_TSV angehängt (Umgebung, muss gesetzt sein); STEUER_FEST_LAUF (Vorgabe 0) wählt neue Zufallsfolgen.
  python3 steuer_fest.py auswertung TSV        → ng/sim/ergebnis/steuer_fest.txt (Umleitung STEUER_FEST_TXT)

==================================================================================================== Rechenvorschrift ng_sw_rx
Eingang je Steuerbereich: Softwerte q_e (s6, −31 … +31, positiv = Bit 0), e = 0 … 239 = 2j + i (Zelle j = 40·s + Lage,
  i = 0 Achse x, 1 Achse y; im Strom von ng_demap_ml an Adresse {i[2:0], j[9:0]}, j aufsteigend, je Zelle i = 0, 1);
  maske (gehörte SE), ek (NG_UE_ID[15:0]), associated (NG_UE_ID[16]), bc (NG_UE_ID[17], Rundsendung lesen).
S1  Kandidaten c = 0 … 4 in dieser Folge (KAND = (erstes SE s0, Zahl n)): (0, 1) AL1 SE0, (1, 1) AL1 SE1, (2, 1) AL1 SE2,
    (0, 2) AL2 {SE0, SE1}, (0, 3) AL3 {SE0, SE1, SE2}. Ausgewertet wird c nur, wenn alle seine SE in maske liegen
    (K0 alle fünf, KU 011: 0, 1, 3, KT 100: 2).
S2  Ringsumme (je ausgewertetem c): S_c[r] = Σ_{k = 0 … 80n − 1, k mod 72 = r} q_{80·s0 + k},  r = 0 … 71.
    Zahl der Summanden je Platz: AL1 2 (r < 8) bzw. 1; AL2 3 (r < 16) bzw. 2; AL3 4 (r < 24) bzw. 3 → |S| ≤ 124, s8.
S3  Softbit (Skala 24 bezogen auf das LLR): q = round(4√2·L) (Skala des Datenschlitzes für QPSK, KC[2] = 5 767 168),
    also 24·L = (24/(4√2))·q = 4,243·q ≈ 17/4·q:
        u8[r] = min(max(127 − rshr(17·S_c[r], 2), 0), 254),  rshr(v, 2) = (v + 2) >> 2 (arithmetisch)
    (127 = Löschung, 0 = sicher Bit 0; Gleitkomma-Vorbild steuer.softbits_fest mit Q = 24: 127 − round(24·L)).
    Wertebereich: 17·S s12; 127 − rshr(…) −400 … +654 vor der Klemme.
S4  Viterbi (hnap_viterbi27, Job job_nsteps = 222 = 8·27 + 6, job_punct = 0): Softbit-Anforderung i = 0 … 443 →
    Schritt t = i div 2, Strom i mod 2, Kodebit c = 36·(i mod 2) + (t mod 36), Antwort u8[SW_PERM[c]] (sw_perm.hex);
    Ausgabe 27 Bytes, Bit von Schritt t in Byte t div 8, Bit 7 − (t mod 8). Blockbit b_m = Bit des Schritts t für
    t = 90 … 125 mit t mod 36 = m (m = 0 … 35); block[35 − m] = b_m (Kodebit-Eingang t = block[35 − t]).
    SW_PERM[36·i + k] = Ringplatz von Kodebit k des Stroms i (TS 36.212 §5.1.4.2, steuer.rm_index(2, 36, 72)).
S5  Kennung K = CRC16(b_0 … b_19) ⊕ (b_20 … b_35 als 16-bit-Zahl, b_20 höchstwertig); CRC16 Polynom 0x1021, Register 0,
    MSB zuerst, ohne Spiegelung und Schluss-XOR (steuer.crc).
S6  Treffer: Kennungsart 0, wenn K = ek und associated = 1; sonst 1, wenn K = 0xFFFF und bc = 1; sonst 2, wenn
    K = 0xFFFE und associated = 0 (Naht §5.1 (F)); sonst kein Treffer.
S7  Annahme (Einbauplan C §2.1 Nr. 8, steuer.annahme_c): ein Treffer c zählt, wenn kein früherer Kandidat c' < c
    ein Treffer mit demselben block[35:0] ist (ein AL1-Wort in SE0 erscheint auch unter AL2/AL3). Höchstens 5.
    Ausgabe je angenommenem Treffer (Paket Typ 10, Naht §7.6) 8 Byte: block[7:0], block[15:8], block[23:16],
    block[31:24], {4'd0, block[35:32]}, {5'd0, c}, {6'd0, Kennungsart}, 0.
Rechenaufwand je Kandidat: ≤ 240 Additionen (S2), 72 Multiplikationen mit 17 (= 16·S + S, Schieben und Addieren),
  keine Division; Viterbi 222 Schritte; CRC über 20 bit.

==================================================================================================== T3 und Blockarten (C3.3)
Ab Meilenstein C3 (ng/fpga/c3_naht.md §1 Nr. 5, §5, §6; einbau_plan_c.md §5.3 C3.3, C3.9) dekodiert ng_sw_rx drei Blockarten
mit dem Kode T3 und dem Dekoder ng_tbv (Rechenvorschrift des Dekoders: ng/sim/tbv_fest.py, Schritte E2–E10):
  Blockart       Auftrag (sr_form)        tbv-Art  K   Ring L  Softwerte E                     Prüfung
  0 Steuerwort   1 (Steuerbereich)        SW       36  108     80·n je Kandidat (n = 1, 2, 3)  CRC16 ⊕ Kennung (S5–S7 wie oben)
  1 Systemblock  2 (schlitz_fest Form 2)  SB       64  192     720                             CRC16, block ≠ 0
  2 Anfrage      3 (schlitz_fest Form 3)  RA       34  102     320                             CRC8, block ≠ 0
Aufrufe: empfang(soft, maske, ek, associated, bc, kode="T3") für Blockart 0; empfang_block(soft, blockart) für 1 und 2.
T1  Kandidaten: Blockart 0 wie S1 (c = 0 … 4, lesbar nach maske). Blockart 1 und 2: einer mit allen Softwerten
    e = 0 … E − 1 des Auftrags (Softwert e = 2j + i der Zelle j = 40·n + Lage, schlitz_fest Kopf „Formen 2 und 3“ G3).
T2  Ringsumme S[r] = Σ_{e < E, e mod L = r} q_e, r = 0 … L − 1 (Blockart 0: q_e = q_{80·s0 + e} des Kandidaten).
    Summanden je Platz: AL1 1 (r < 80) bzw. 0; AL2 2 (r < 52) bzw. 1; AL3 3 (r < 24) bzw. 2; Systemblock 4 (r < 144) bzw.
    3; Anfrage 4 (r < 14) bzw. 3 → |S| ≤ 124, s8. Plätze ohne Softwert (AL1: r = 80 … 107) haben S = 0.
T3  Softbit nach TV E3 (ersetzt das u8 aus S3): z[r] = (S[r] < 0), m[r] = min((3·|S[r]| + 4) >> 3, 12); Wort {z, m[3:0]},
    5 bit. m = 0 ist Löschung (|S| ≤ 1), z dann ohne Wirkung; das Modell schreibt auch dort z = (S < 0).
T4  Dekoder ng_tbv mit tv_job_k = K: Antwort auf die Anforderung (Strom i = 0, 1, 2; Kodebit k = 0 … K − 1) ist
    {z, m}[SW_PERM3[Blockart][k] + K·i]. SW_PERM3 = perm_K der Naht §10 Nr. 5 = tbv_fest.TBV_PERM[Art][0 … K − 1]
    (Tafel sw_perm3.hex, Adresse {Blockart[1:0], k[5:0]}). Ausgabe: K Pulse (tv_out_idx = m, tv_out_bit = b_m) in der
    Folge m = (t0 + K − 1) mod K, … , t0 mod K mit t0 = ⌊3K/2⌋ (aus_folge); block[K − 1 − m] = b_m.
T5  Prüfung. Blockart 0: S5–S7 unverändert (Kennung, Kennungsart, Doppeltreffer, Paketbytes Typ 10).
    Blockart 1: crc_ok = (CRC16(b_0 … b_47) = b_48 … b_63);  Blockart 2: crc_ok = (CRC8(b_0 … b_25) = b_26 … b_33);
    gültig = crc_ok ∧ (block ≠ 0)  – Naht §0 Nr. 20: Softwerte 0 (Stille) dekodieren zum Block aus lauter Nullen,
    und der besteht CRC16 und CRC8. „gültig“ ist das crc_ok der Pakete Typ 11 und 12 (Zähler cnt_sb_ok/_bad, cnt_ra_ok/_bad).
    Nutzbytes Paket Typ 11 (len 8): Byte b = block[8b + 7 : 8b], b = 0 … 7.  Typ 12 (len 5): Byte 0 … 3 = block[7:0] …
    block[31:24], Byte 4 = {6'd0, block[33:32]} (Naht §10 Nr. 2, 3) – auch bei falscher Prüfsumme.
ENTSCHEIDUNG (C3.3): der Softwert-Maßstab der Formen 2/3 ist der des Steuerbereichs (q ≈ 4√2·LLR, KC[2]); ng_eq braucht
für T3 nichts Neues. Mit T2 liefert empfang() dieselben Felder wie bisher; mit T3 statt u8/full/byt die Felder zm
(5-bit-Worte je Ringplatz) und best (bester Endzustand), ring hat 108 Plätze.

==================================================================================================== Messung
Gleitkomma-Weg = C1.1 (ergebnis/steuer_c.txt): R-Teil schlitz_fest (Festkomma) → steuer.empfang_c ab Y, H (float:
Pilotsummen, Steigung, Korrektur, LLR) → steuer.dekodiere(…, "fest", Q = 24). Festkomma-Weg: derselbe R-Teil →
schlitz_fest.empfange_steuer (F1–F3) → empfang() hier. Beide sehen dieselben Abtastströme (gepaart); gezählt wird ein
Blockfehler, wenn die 36 dekodierten Bit vom gesendeten Wort abweichen (wie C1.1, ohne Kennungsprüfung).
"""
import math
import os
import sys
import time
import zlib

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import numpy as np                                # noqa: E402

import schlitz_fest as sf                         # noqa: E402
import steuer as st                               # noqa: E402
import tbv_fest as tv                             # noqa: E402  (T3-Dekoder ng_tbv, C3)
from hnap_fxp import viterbi as fx_vit            # noqa: E402  (fpga/model, über schlitz_fest im Pfad)

# ---------------------------------------------------------------------------------------------------- Tafeln
RING = 72                                         # Ringlänge T2 (2 Ströme × 36)
KAND = ((0, 1), (1, 1), (2, 1), (0, 2), (0, 3))   # Kandidat c → (erstes SE, Zahl der SE); steuer.KANDIDATEN_C
SCHRITTE = 222                                    # job_nsteps = 8·27 + 6 (steuer.UMLAEUFE_FEST = 6 Umläufe)
NBYTES = (SCHRITTE - 6) // 8                      # 27
T0 = 90                                           # erster ausgegebener Schritt ((6 − 1)·36) // 2
KENN_FFFF, KENN_FFFE = 0xFFFF, 0xFFFE
_idx72 = st.rm_index(2, 36, RING)[0]              # Ringplatz r → Kodebit i·36 + k
SW_PERM = np.empty(RING, dtype=np.int64)
SW_PERM[_idx72] = np.arange(RING)                 # Kodebit c = 36·i + k → Ringplatz
_I = np.arange(2 * SCHRITTE)
VIT_ADR = SW_PERM[36 * (_I & 1) + ((_I >> 1) % 36)]       # Softbit-Anforderung i → Ringplatz
NAHT_PERM0 = (25, 7, 34, 16, 18, 0, 27, 9, 22, 4, 31, 13, 20, 2, 29, 11, 24, 6, 33, 15, 19, 1, 28, 10, 23, 5, 32, 14, 21,
              3, 30, 12, 26, 8, 35, 17)       # ng/fpga/c1_naht.md §7.2 (Strom 0; Strom 1 = + 36)


def lesbar(maske):
    """Kandidaten, die eine maske lesen kann (alle ihre SE gehört)"""
    return [c for c, (s0, n) in enumerate(KAND) if all((int(maske) >> s) & 1 for s in range(s0, s0 + n))]


def ringsumme(soft, c):
    """S2: soft (B, 240) Reihenfolge e → Ringsumme (B, 72) des Kandidaten c"""
    s0, n = KAND[c]
    v = soft[:, 80 * s0:80 * (s0 + n)].astype(np.int64)
    E = v.shape[1]
    pad = (-E) % RING
    v = np.concatenate([v, np.zeros((v.shape[0], pad), dtype=np.int64)], axis=1)
    return v.reshape(v.shape[0], -1, RING).sum(1)


def softbits(S):
    """S3: Ringsumme → Softbit u8 (Skala 24 aufs LLR, 127 = Löschung)"""
    return np.clip(127 - ((17 * S + 2) >> 2), 0, 254)


def vit_eingang(u8):
    """S4: u8 (B, 72) je Ringplatz → Softbits in Anforderungsfolge i = 0 … 443 (B, 444)"""
    return u8[:, VIT_ADR]


def vit_bytes(full):
    """S4: hnap_viterbi27 (fpga/model/hnap_fxp/viterbi.decode_batch) → 27 Bytes (B, 27)"""
    return fx_vit.decode_batch(np.asarray(full, dtype=np.uint8), NBYTES).astype(np.int64)


def blockbits(byt):
    """S4: Bytes (B, 27) → Blockbits b_0 … b_35 (B, 36) (b_0 = block[35], MSB zuerst wie steuer.steuerwort)"""
    b = np.empty((byt.shape[0], 36), dtype=np.uint8)
    for t in range(T0, T0 + 36):
        b[:, t % 36] = (byt[:, t >> 3] >> (7 - (t & 7))) & 1
    return b


def vit_schnell(u8):
    """dasselbe wie blockbits(vit_bytes(vit_eingang(u8))) über steuer.viterbi_fest (Selbsttest 3: bitgleich)"""
    sb = np.stack([u8[:, SW_PERM[:36]], u8[:, SW_PERM[36:]]], axis=1)     # (B, 2, 36): Strom i, Nutzbit k
    return st.viterbi_fest(sb, "T2")


def block_zahl(b):
    return st.zahl_von(b)


def empfang(soft, maske, ek, associated=1, bc=0, voll=True, kode="T2"):
    """S1–S7 für B Steuerbereiche. soft (B, 240) s6, maske Zahl, ek (B,) oder Zahl, associated/bc 0/1.
    voll = False: nur Blockbits, Kennung, Treffer (schneller Viterbi, Messung). → dict, Felder je Kandidat (B, 5, …)
    kode = "T3" (C3, Kopf „T3 und Blockarten“): Ringsumme über 108 Plätze, Softbit {z, m}, Dekoder ng_tbv → empfang_t3"""
    if kode == "T3":
        return empfang_t3(soft, maske, ek, associated, bc)
    assert kode == "T2", kode
    B = soft.shape[0]
    ek = np.broadcast_to(np.asarray(ek, dtype=np.int64), (B,))
    aus = np.zeros((B, 5), dtype=bool)
    ring = np.zeros((B, 5, RING), dtype=np.int64)
    u8 = np.full((B, 5, RING), 127, dtype=np.int64)
    full = np.full((B, 5, 2 * SCHRITTE), 127, dtype=np.int64)
    byt = np.zeros((B, 5, NBYTES), dtype=np.int64)
    bits = np.zeros((B, 5, 36), dtype=np.uint8)
    for c in lesbar(maske):
        aus[:, c] = True
        ring[:, c] = ringsumme(soft, c)
        u8[:, c] = softbits(ring[:, c])
        if voll:
            full[:, c] = vit_eingang(u8[:, c])
            byt[:, c] = vit_bytes(full[:, c])
            bits[:, c] = blockbits(byt[:, c])
        else:
            bits[:, c] = vit_schnell(u8[:, c])
    block = np.stack([block_zahl(bits[:, c]) for c in range(5)], axis=1)
    kenn = np.stack([st.kennung_aus(bits[:, c]) for c in range(5)], axis=1)
    art = np.full((B, 5), -1, dtype=np.int64)
    a1 = np.asarray(associated, dtype=bool)
    b1 = np.asarray(bc, dtype=bool)
    art = np.where(aus & (art < 0) & (kenn == KENN_FFFE) & ~a1, 2, art)
    art = np.where(aus & (kenn == KENN_FFFF) & b1, 1, art)
    art = np.where(aus & (kenn == ek[:, None]) & a1, 0, art)
    treffer = art >= 0
    ang = treffer.copy()
    for c in range(5):
        for c2 in range(c):
            ang[:, c] &= ~(treffer[:, c2] & (block[:, c2] == block[:, c]))
    return dict(aus=aus, ring=ring, u8=u8, full=full, byt=byt, bits=bits, block=block, kenn=kenn, art=art,
                treffer=treffer, ang=ang)


def treffer_bytes(E, b=0):
    """Nutzbytes des Pakets Typ 10 (Naht §7.6) für Block b des Ergebnisses von empfang()"""
    aus = []
    for c in range(5):
        if E["ang"][b, c]:
            k = int(E["block"][b, c])
            aus += [k & 0xFF, (k >> 8) & 0xFF, (k >> 16) & 0xFF, (k >> 24) & 0xFF, (k >> 32) & 0xF, c, int(E["art"][b, c]), 0]
    return aus


# ---------------------------------------------------------------------------------------------------- T3, Blockarten (C3.3)
BLOCKART = ("SW", "SB", "RA")                     # Blockart 0, 1, 2 → Art in tbv_fest (K = 36, 64, 34)
BLOCKART_FORM = {1: 0, 2: 1, 3: 2}                # sr_form des Auftrags → Blockart (Naht C3 §6.1)
FORM_BLOCKART = {0: 1, 1: 2, 2: 3}                # Blockart → Form in schlitz_fest (0: Form 1, Steuerbereich)
RING3 = tv.ring_l("SW")                           # 108
SW_PERM3 = tuple(tv.TBV_PERM[a][:tv.ARTEN[a]].copy() for a in BLOCKART)      # Kodebit k von Strom 0 → Ringplatz
NAHT_PERM3 = ((25, 7, 34, 16, 18, 0, 27, 9, 22, 4, 31, 13, 20, 2, 29, 11, 24, 6, 33, 15, 19, 1, 28, 10, 23, 5, 32, 14, 21, 3,
               30, 12, 26, 8, 35, 17),
              (32, 0, 48, 16, 40, 8, 56, 24, 36, 4, 52, 20, 44, 12, 60, 28, 34, 2, 50, 18, 42, 10, 58, 26, 38, 6, 54, 22, 46,
               14, 62, 30, 33, 1, 49, 17, 41, 9, 57, 25, 37, 5, 53, 21, 45, 13, 61, 29, 35, 3, 51, 19, 43, 11, 59, 27, 39, 7,
               55, 23, 47, 15, 63, 31),
              (32, 15, 17, 0, 25, 8, 21, 4, 29, 12, 19, 2, 27, 10, 23, 6, 31, 14, 18, 1, 26, 9, 22, 5, 30, 13, 20, 3, 28, 11,
               24, 7, 33, 16))                    # ng/fpga/c3_naht.md §10 Nr. 5: perm_36, perm_64, perm_34
E_BLOCK = {1: 720, 2: 320}                        # Softwerte je Auftrag (Blockart 1, 2)
NBYTES_BLOCK = {1: 8, 2: 5}                       # Nutzbytes der Pakete Typ 11, 12


def zm_wort(S):
    """T3: Ringsumme → Softbit-Wort {z, m[3:0]} (5 bit) nach TV E3; z = (S < 0) auch bei m = 0"""
    S = np.asarray(S, dtype=np.int64)
    return ((S < 0).astype(np.int64) << 4) | np.abs(tv.softbits(S))


def aus_folge(blockart):
    """T4: Folge der tv_out_idx (m) der K Ausgabepulse von ng_tbv: m = (t0 + K − 1) mod K, … , t0 mod K"""
    K = tv.ARTEN[BLOCKART[blockart]]
    _, t0 = tv.bitfolge(BLOCKART[blockart])
    return [t % K for t in range(t0 + K - 1, t0 - 1, -1)]


def sw_bits_t3(soft, c):
    """nur T2–T4 für den Kandidaten c der Blockart 0: soft (B, 240) → Blockbits (B, 36) (Messung ohne Blindsuche)"""
    return tv.kette(tv.kandidat_q(soft, c), "SW")["bits"]


def empfang_t3(soft, maske, ek, associated=1, bc=0):
    """Blockart 0 mit T3 (T1–T5, S5–S7) für B Steuerbereiche; Aufruf und Felder wie empfang(), statt u8/full/byt:
    ring (B, 5, 108), zm (B, 5, 108) Softbit-Worte, best (B, 5) bester Endzustand. Nicht ausgewertete Kandidaten: 0."""
    B = soft.shape[0]
    ek = np.broadcast_to(np.asarray(ek, dtype=np.int64), (B,))
    aus = np.zeros((B, 5), dtype=bool)
    ring = np.zeros((B, 5, RING3), dtype=np.int64)
    zm = np.zeros((B, 5, RING3), dtype=np.int64)
    best = np.zeros((B, 5), dtype=np.int64)
    bits = np.zeros((B, 5, 36), dtype=np.uint8)
    for c in lesbar(maske):
        k = tv.kette(tv.kandidat_q(soft, c), "SW")
        aus[:, c] = True
        ring[:, c] = k["S"]
        zm[:, c] = zm_wort(k["S"])
        best[:, c] = k["best"]
        bits[:, c] = k["bits"]
    block = np.stack([block_zahl(bits[:, c]) for c in range(5)], axis=1)
    kenn = np.stack([st.kennung_aus(bits[:, c]) for c in range(5)], axis=1)
    art = np.full((B, 5), -1, dtype=np.int64)
    a1 = np.asarray(associated, dtype=bool)
    b1 = np.asarray(bc, dtype=bool)
    art = np.where(aus & (art < 0) & (kenn == KENN_FFFE) & ~a1, 2, art)
    art = np.where(aus & (kenn == KENN_FFFF) & b1, 1, art)
    art = np.where(aus & (kenn == ek[:, None]) & a1, 0, art)
    treffer = art >= 0
    ang = treffer.copy()
    for c in range(5):
        for c2 in range(c):
            ang[:, c] &= ~(treffer[:, c2] & (block[:, c2] == block[:, c]))
    return dict(aus=aus, ring=ring, zm=zm, best=best, bits=bits, block=block, kenn=kenn, art=art, treffer=treffer, ang=ang,
                kode="T3")


def empfang_block(soft, blockart):
    """Blockart 1 (Systemblock, soft (B, 720)) und 2 (Anfrage, soft (B, 320)): T1–T5. → dict: ring (B, L) Ringsumme,
    zm (B, L) Softbit-Worte, best (B,), bits (B, K) (b_0 … b_{K−1}, b_0 = block[K − 1]), block (Liste von B ganzen
    Zahlen), crc_ok (B,) Prüfsumme stimmt, null (B,) block = 0, gueltig (B,) = crc_ok ∧ ¬null, nutzbytes (B, 8 | 5)"""
    assert blockart in (1, 2), "empfang_block nur für die Blockarten 1 und 2 (Blockart 0: empfang(…, kode=\"T3\"))"
    a = BLOCKART[blockart]
    soft = np.asarray(soft, dtype=np.int64)
    assert soft.shape[1] == E_BLOCK[blockart] and np.abs(soft).max(initial=0) <= sf.SOFT_MAX
    k = tv.kette(soft, a)
    bits = k["bits"]
    K = bits.shape[1]
    crc_ok = np.asarray(k["pruef"], dtype=bool)
    null = ~bits.any(1)
    nb = NBYTES_BLOCK[blockart]
    byt = np.zeros((bits.shape[0], nb), dtype=np.int64)
    for b in range(nb):
        for i in range(8):
            if 8 * b + i < K:
                byt[:, b] |= bits[:, K - 1 - (8 * b + i)].astype(np.int64) << i      # block[8b + i] = b_{K−1−(8b+i)}
    return dict(ring=k["S"], zm=zm_wort(k["S"]), best=k["best"], bits=bits, block=tv.zahl(bits), crc_ok=crc_ok, null=null,
                gueltig=crc_ok & ~null, nutzbytes=byt, blockart=blockart)


def gleit_llr_block(Z, korrektur=None):
    """Gleitkomma-Weg der Formen 2/3 ab dem Festkomma-R-Teil und den Festkomma-Y (Z aus schlitz_fest.empfange_block):
    dieselben Zeilen wie steuer.empfang_geschaetzt (Selbsttest 12 prüft Gleichheit). korrektur: None = Vorgabe von
    steuer.py („wiener“ mit, „dreh“ ohne Vorwissen), eine Art von steuer._korrektur oder "dreh_ref" = „dreh“ mit der
    Steigung der Naht (Paar mit der Referenz als Stützstelle, schlitz_fest G2-3) – das Gleitkomma-Gegenstück des
    Festkomma-Zweigs ohne Vorwissen. → Softwerte (B, 80·N) float"""
    Y = Z["Yr"].astype(np.float64) + 1j * Z["Yi"].astype(np.float64)
    H = Z["H_r"].astype(np.float64) + 1j * Z["H_i"].astype(np.float64)
    n0 = np.maximum(Z["nn"].astype(np.float64), 1.0) / float(len(st.UNGERADE_I))
    B, N = Y.shape[:2]

    def eine(art):
        if art != "dreh_ref":
            return st._korrektur(Y, H, art, n0)
        Hp = H[:, st.PILOT_I]
        ph = np.maximum((np.abs(Hp) ** 2).sum(1), 1e-30)
        zp = (st.PIL[None, :N, :] * Y[:, :, st.PILOT_I] * np.conj(Hp)[:, None, :]).sum(2) / ph[:, None]
        a = np.angle(zp[:, 0] + (zp[:, 1:] * np.conj(zp[:, :-1])).sum(1))
        n = np.arange(N) - (N - 1) / 2.0
        d = np.exp(1j * a[:, None] * n[None, :])
        return d * (zp * np.conj(d)).mean(1, keepdims=True)

    if korrektur is None:
        vw = Z["vorw"] > 0
        g = np.where(vw[:, None], eine(st.KORREKTUR_VORGABE[True]), eine(st.KORREKTUR_VORGABE[False]))
    else:
        g = eine(korrektur)
    return st._llr(Y, H, g, n0)


# ---------------------------------------------------------------------------------------------------- Gleitkomma-Weg (C1.1)
def gleit_llr(Z, maske, korrektur=None):
    """Gleitkomma-Teil von steuer.empfang_c ab dem Festkomma-R-Teil und den Festkomma-Y: dieselben Zeilen
    (Selbsttest 6 prüft Gleichheit mit empfang_c). Z aus schlitz_fest.empfange_steuer. → Softwerte (B, 240) float"""
    mk = tuple(s for s in range(3) if (int(maske) >> s) & 1)
    Y = Z["Yr"].astype(np.float64) + 1j * Z["Yi"].astype(np.float64)
    H = Z["H_r"].astype(np.float64) + 1j * Z["H_i"].astype(np.float64)
    n0 = np.maximum(Z["nn"].astype(np.float64), 1.0) / float(len(st.UNGERADE_I))
    zp, ph = st.pilotsummen_c(Y, H)
    a = st.steigung_c(zp, mk)
    art = korrektur if korrektur is not None else np.where(Z["vorw"] > 0, st.KORREKTUR_VORGABE[True],
                                                          st.KORREKTUR_VORGABE[False])
    g = st.korrektur_c(zp, n0 / ph, mk, art, a)
    llr = st._llr(Y, H, g, n0)
    for s in range(3):
        if s not in mk:
            llr[:, 80 * s:80 * (s + 1)] = 0.0
    return llr, a


def gleit_dekodiere(llr, c):
    s0, n = KAND[c]
    return st.dekodiere(llr[:, 80 * s0:80 * (s0 + n)], "T2", 36, "fest", q=st.SKALA_FEST_C)


# ---------------------------------------------------------------------------------------------------- Selbsttest
def _strom(rng, B, sendung, kode="T2"):
    eks = rng.integers(1, 0xFFF0, (B, 3))
    nutz = rng.integers(0, 2, (B, 3, 20), dtype=np.uint8)
    worte = [st.steuerwort(nutz[:, s], eks[:, s]) for s in range(3)]
    if sendung == "3al1":
        z = np.concatenate([st.sende_bits(w, kode, 80) for w in worte], axis=1)
    else:
        z = st.sende_bits(worte[0], kode, 240)
    x, nr = st.strom_c(z, rng)
    return x, nr, worte, eks


def selbsttest():
    ok = True

    def melde(name, gut, text=""):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s %s" % ("gut" if gut else "FEHL", name, text))

    rng = np.random.default_rng(20261128)
    print("1  Tafeln: sw_perm gegen die Naht (c1_naht.md §7.2), Prüfvektoren der Ringe, Kandidaten")
    melde("sw_perm Strom 0 = Naht, Strom 1 = Strom 0 + 36", list(SW_PERM[:36]) == list(NAHT_PERM0)
          and list(SW_PERM[36:]) == [v + 36 for v in NAHT_PERM0])
    gut = True
    for n, k, blk, ring in ((0x8A153, 0x1234, 0x8A153FF4C, "a9 52 de f8 37 1b ee cc 1c"),
                            (0x48C24, 0xFFFE, 0x48C24192D, "ad 09 f4 75 0c 00 29 b7 6c")):
        w = st.steuerwort(st.bits_von([n], 20), np.array([k]))
        e = st.anpassen(st.kodiere(w, "T2"), RING)[0]
        rb = [sum(int(e[8 * y + b]) << b for b in range(8)) for y in range(9)]
        gut &= int(block_zahl(w)[0]) == blk and " ".join("%02x" % v for v in rb) == ring
        # Kodebit c ↔ Ringplatz: Ring[SW_PERM[c]] = Kodebit c
        d = st.kodiere(w, "T2")[0]
        gut &= all(int(e[SW_PERM[36 * i + kk]]) == int(d[i, kk]) for i in range(2) for kk in range(36))
    melde("Prüfvektoren der Naht: block, Ringbytes, Ring[sw_perm[c]] = Kodebit c", gut)
    melde("Kandidaten = steuer.KANDIDATEN_C, lesbar = steuer.lesbar_c je Klasse",
          all(tuple(range(s0, s0 + n)) == st.KANDIDATEN_C[c][1] for c, (s0, n) in enumerate(KAND))
          and all(lesbar(sum(1 << s for s in mk)) == st.lesbar_c(kl) for kl, mk in st.KLASSEN_C.items()))

    print("2  Ringsumme und Softbits gegen steuer.zurueck/softbits_fest (AL1/AL2/AL3, Gauß-Softwerte)")
    gut = True
    for c in range(5):
        s0, n = KAND[c]
        q = rng.integers(-31, 32, (200, 240))
        S = ringsumme(q, c)
        ref = st.zurueck(q[:, 80 * s0:80 * (s0 + n)].astype(np.float32), 2, 36)      # (B, 2, 36) Summe je Kodebit
        gut &= all((S[:, SW_PERM[36 * i + k]] == ref[:, i, k]).all() for i in range(2) for k in range(36))
        u = softbits(S)
        g = st.softbits_fest(S / (4 * math.sqrt(2.0)), 24.0)
        gut &= int(np.abs(u - g).max()) <= 1 and u.min() >= 0 and u.max() <= 254
    melde("Ringsumme = Summe der Wiederholungen je Kodebit; u8 höchstens 1 von 127 − round(24·S/(4√2)) entfernt", gut)

    print("3  Viterbi: decode_batch mit zyklischer Adresse über sw_perm = steuer.viterbi_fest (rauschende u8)")
    gut, nf = True, 0
    for es in (-2.0, 1.0, 4.0):
        B = 1500
        bb = rng.integers(0, 2, (B, 36), dtype=np.uint8)
        e = st.anpassen(st.kodiere(bb, "T2"), 160)
        llr = (2 * np.sqrt(2.0) * 10 ** (es / 10)) * ((1 - 2.0 * e) / np.sqrt(2) + rng.standard_normal(e.shape)
                                                      * np.sqrt(0.5 * 10 ** (-es / 10)))
        q = np.clip(np.round(4 * np.sqrt(2.0) * llr), -31, 31).astype(np.int64)
        q240 = np.concatenate([q, np.zeros((B, 80), dtype=np.int64)], axis=1)
        u = softbits(ringsumme(q240, 3))
        a = blockbits(vit_bytes(vit_eingang(u)))
        b = vit_schnell(u)
        gut &= (a == b).all()
        nf += int((a != bb).any(1).sum())
    melde("3 × 1500 Blöcke AL2 bei −2/+1/+4 dB: beide Wege bitgleich", gut, "(Blockfehler zusammen %d)" % nf)

    print("4  rauschfrei: Steuerworte über Softwerte ±31 → Treffer, Kennungsarten, Doppeltreffer, Klassen")
    B = 64
    eks = rng.integers(1, 0xFFF0, (B, 3))
    nutz = rng.integers(0, 2, (B, 3, 20), dtype=np.uint8)
    worte = [st.steuerwort(nutz[:, s], eks[:, s]) for s in range(3)]

    def soft_von(bits):
        return 31 * (1 - 2 * bits.astype(np.int64))
    s3 = np.concatenate([soft_von(st.anpassen(st.kodiere(w, "T2"), 80)) for w in worte], axis=1)
    sA = soft_von(st.anpassen(st.kodiere(worte[0], "T2"), 240))
    gut = True
    for kl, mk in st.KLASSEN_C.items():
        m = sum(1 << s for s in mk)
        for s in range(3):
            E = empfang(s3, m, eks[:, s])
            gut &= bool((E["ang"].sum(1) == (1 if s in mk else 0)).all())
            if s in mk:
                gut &= bool((E["block"][:, s] == block_zahl(worte[s])).all() and (E["art"][:, s] == 0).all())
        E = empfang(sA, m, eks[:, 0])
        n_tr = {"K0": 3, "KU": 2, "KT": 0}[kl]
        gut &= bool((E["treffer"].sum(1) == n_tr).all() and (E["ang"].sum(1) == min(n_tr, 1)).all())
    # Kennungsarten: 0xFFFF nur mit bc, 0xFFFE nur ohne associated, fremde Kennung nie
    wF = st.steuerwort(nutz[:, 0], np.full(B, KENN_FFFF))
    wE = st.steuerwort(nutz[:, 1], np.full(B, KENN_FFFE))
    sx = np.concatenate([soft_von(st.anpassen(st.kodiere(w, "T2"), 80)) for w in (wF, wE, worte[2])], axis=1)
    E00 = empfang(sx, 7, eks[:, 0] ^ 0x5A5A, associated=1, bc=0)
    E11 = empfang(sx, 7, eks[:, 0] ^ 0x5A5A, associated=1, bc=1)
    E02 = empfang(sx, 7, eks[:, 0] ^ 0x5A5A, associated=0, bc=1)
    gut &= bool((E00["ang"].sum(1) == 0).all() and (E11["art"][:, 0] == 1).all() and (E11["ang"].sum(1) == 1).all()
                and (E02["art"][:, 1] == 2).all() and (E02["art"][:, 0] == 1).all() and (E02["ang"].sum(1) == 2).all())
    tb = treffer_bytes(E11, 0)
    k = int(block_zahl(wF[:1])[0])
    gut &= tb == [k & 0xFF, (k >> 8) & 0xFF, (k >> 16) & 0xFF, (k >> 24) & 0xFF, k >> 32, 0, 1, 0]
    melde("je Klasse nur die gehörten SE; AL3 trifft K0 dreimal, KU zweimal, angenommen einmal; 0xFFFF/0xFFFE nach "
          "bc/associated; fremde Kennung nie; Paketbytes", gut)

    print("5  Form 1 rauscharm (30 dB) durch schlitz_fest → ng_sw_rx: alle Klassen, beide Zweige, Ablage ±400 Hz bei dreh")
    for sendung in ("3al1", "al3"):
        B = 48
        x, nr, worte, eks = _strom(rng, B, sendung)
        for zweig in ("wiener", "dreh"):
            kw = {} if zweig == "wiener" else dict(cfo_hz=rng.choice([-400.0, 400.0], B), versatz=rng.integers(-2, 2, B))
            r, _ = st.kanal(x, rng, 30.0, **kw)
            sr, si = sf.strom_aus_gleit(r, pegel_db=0.0)
            fehl, zahl = 0, 0
            for kl, mk in st.KLASSEN_C.items():
                m = sum(1 << s for s in mk)
                Z = sf.empfange_steuer(sr, si, nr, st.kontext_neu(B, zweig == "wiener"), m)
                for s in range(3):
                    E = empfang(Z["soft"], m, eks[:, s])
                    soll = (s in mk) if sendung == "3al1" else (s == 0 and kl != "KT")
                    zahl += B
                    fehl += int((E["ang"].sum(1) != int(soll)).sum())
                    if soll:
                        c = s if sendung == "3al1" else 0
                        fehl += int((E["block"][:, c] != block_zahl(worte[s])).sum())
            melde("%s %s" % (sendung, zweig), fehl == 0, "Abweichungen %d von %d" % (fehl, zahl))

    print("6  Gleitkomma-Weg gleit_llr = steuer.empfang_c (gleiche Softwerte, bitgleich als float)")
    B = 64
    x, nr, worte, eks = _strom(rng, B, "al3")
    gut = True
    for es, vorw in ((2.0, True), (2.0, False)):
        r, _ = st.kanal(x, rng, es, cfo_hz=0.0 if vorw else 150.0)
        for kl, mk in st.KLASSEN_C.items():
            m = sum(1 << s for s in mk)
            ktx = st.kontext_neu(B, vorw)
            sr, si = sf.strom_aus_gleit(r, pegel_db=-6.0)
            Z = sf.empfange_steuer(sr, si, nr, ktx, m)
            l1, _ = gleit_llr(Z, m)
            l2, _ = st.empfang_c(r, nr, mk, ktx=ktx, pegel_db=-6.0)
            gut &= bool(np.array_equal(l1, l2))
    melde("K0/KU/KT, wiener und dreh", gut)

    print("7  Festkomma gegen Gleitkomma bei 0 dB (gleiche Blöcke): Softwert = 4√2·LLR bis auf die Rundung, Steigung")
    B = 400
    x, nr, worte, eks = _strom(rng, B, "al3")
    for vorw in (True, False):
        r, _ = st.kanal(x, rng, 0.0, cfo_hz=0.0 if vorw else rng.choice([-200.0, 200.0], B))
        sr, si = sf.strom_aus_gleit(r, pegel_db=-6.0)
        for kl, mk in st.KLASSEN_C.items():
            m = sum(1 << s for s in mk)
            Z = sf.empfange_steuer(sr, si, nr, st.kontext_neu(B, vorw), m)
            l, a = gleit_llr(Z, m)
            sel = np.zeros(240, dtype=bool)
            for s in mk:
                sel[80 * s:80 * (s + 1)] = True
            q = Z["soft"][:, sel].astype(np.float64).ravel()
            lg = 4 * np.sqrt(2.0) * l[:, sel].ravel()
            klein = np.abs(lg) < 25
            rms = float(np.sqrt(np.mean((q[klein] - lg[klein]) ** 2)))
            dd = np.abs(np.angle(np.exp(1j * (Z["a"] * 2 * np.pi / (1 << 18) - a))))
            da, de = float(dd.max()), float(np.sqrt(np.mean(dd ** 2)))
            # Rest über 0,289: im Zweig dreh mit einem SE ist |g| bei 0 dB in 0,65 % der Blöcke ≥ 2 und u sättigt
            # (s18, F = 16 wie u_m in Form 0); die Steigung weicht nur in Blöcken mit fast verschwindendem AS spürbar ab
            melde("%s %s: |q − 4√2·L| eff. %.3f (Rundung allein 0,289; Soll < 0,45), Steigung eff. %.1e / max. %.1e rad "
                  "(Soll < 5e-4 / 1e-2)" % ("wiener" if vorw else "dreh", kl, rms, de, da), rms < 0.45 and de < 5e-4 and da < 1e-2)

    print("8  Nachführung mit dem Festkomma-Kontext (F4) über 10 Unterrahmen, +10 dB, Ablage ±400 Hz (wie steuer Prüfung 11)")
    B = 400
    for kl, mk in st.KLASSEN_C.items():
        m = sum(1 << s for s in mk)
        cfo = rng.uniform(-400.0, 400.0, B)
        ktx = sf.Kontext(B)
        for t in range(10):
            x, nr, _, _ = _strom(rng, B, "al3")
            r, _ = st.kanal(x, rng, 10.0, cfo_hz=cfo)
            sr, si = sf.strom_aus_gleit(r, pegel_db=0.0)
            Z = sf.empfange_steuer(sr, si, nr, ktx, m)
            ktx = Z["ktx"]
        rms = float(np.sqrt(np.mean((sf.ablage_hz(ktx.dtheta) - cfo) ** 2)))
        melde("%s: Rest %.1f Hz eff. (Soll < 40), n = 10 bei allen" % (kl, rms), rms < 40 and (ktx.n == 10).all())
    ok &= selbsttest_c3(melde)
    print("STEUER_FEST %s" % ("PASS" if ok else "FAIL"))
    return ok


def _block_strom(rng, B, blockart, nutz=None):
    """Sendestrom eines Systemblocks (Blockart 1) bzw. einer Anfrage (2) mit T3 → (x, n_ref, Blockbits (B, K))"""
    a = BLOCKART[blockart]
    if nutz is None:
        nutz = rng.integers(0, 2, (B, tv.NUTZ[a]), dtype=np.uint8)
    bits = tv.block_bits(nutz, a)
    x, nr = st.strom(st.sende_bits(bits, "T3", E_BLOCK[blockart]), a, rng)
    return x, nr, bits


def selbsttest_c3(melde):
    """Prüfungen 9–15: T3, Blockarten 1 und 2, Formen 2 und 3 (C3.3). Eigene Zufallsfolge, damit 1–8 gleich bleiben."""
    ok = True

    def m(name, gut, text=""):
        nonlocal ok
        ok &= bool(gut)
        melde(name, gut, text)

    rng = np.random.default_rng(20261129)
    print("9  Tafeln T3: sw_perm3 gegen die Naht (c3_naht.md §10 Nr. 5, §15 Nr. 4), Ringe der Naht §15 Nr. 1–3, Ausgabefolge")
    gut = all(list(SW_PERM3[b]) == list(NAHT_PERM3[b]) for b in range(3))
    summen = [int(sum(int(v) * (c + 1) for c, v in enumerate(tv.TBV_PERM[a])) % 65521) for a in BLOCKART]
    gut &= summen == [15759, 6621, 16758]
    gut &= all(list(tv.TBV_PERM[a][i * K + np.arange(K)]) == [int(v) + i * K for v in SW_PERM3[b]]
               for b, a in enumerate(BLOCKART) for K in (tv.ARTEN[a],) for i in range(3))
    m("perm_36, perm_64, perm_34 = Naht; Strom i = Strom 0 + i·K; Prüfsummen 15759, 6621, 16758", gut, "(%s)" % summen)
    gut = True
    w = st.steuerwort(st.bits_von([0x8A153], 20), np.array([0x1234]))
    gut &= tv.zahl(w[0]) == 0x8A153FF4C and " ".join("%02x" % v for v in tv.ring_bytes(tv.kodiere_ring(w, "SW"))[0]) == \
        "a9 52 de f8 37 1b ee cc 1c 61 7a 89 69 03"
    sbn = st.bits_von([0x5A0129642000], 48)
    wsb = st.systemblock(sbn)
    gut &= tv.zahl(wsb[0]) == 0x5A0129642000D9B3 and " ".join("%02x" % v for v in tv.ring_bytes(tv.kodiere_ring(wsb, "SB"))[0]) \
        == "dc 42 5b 5e 69 56 59 c4 84 c7 8c 19 3d 1a 12 cd 97 48 c1 9d ef db c6 82"
    ran = st.bits_von([(0xABCDEF << 2) | 0], 26)
    wra = st.ra_anfrage(ran)
    gut &= tv.zahl(wra[0]) == 0x2AF37BCCD and " ".join("%02x" % v for v in tv.ring_bytes(tv.kodiere_ring(wra, "RA"))[0]) == \
        "3e 6d ae 72 e6 34 d1 72 1e 0c 39 ed 3b"
    m("Block und Ringbytes: Steuerwort 0x8A153/0x1234, Systemblock 0x5A0129642000, Anfrage 0xABCDEF/0", gut)
    m("Ausgabefolge von ng_tbv: erster/letzter Puls 17/18, 31/32, 16/17; K Pulse",
      [(aus_folge(b)[0], aus_folge(b)[-1], len(aus_folge(b))) for b in range(3)] == [(17, 18, 36), (31, 32, 64), (16, 17, 34)])

    print("10 Softbit {z, m} (TV E3) aus der Ringsumme")
    S = np.arange(-124, 125)
    wz = zm_wort(S)
    m("m für |S| = 0 … 8: 0, 0, 1, 1, 2, 2, 2, 3, 3; m = 12 ab |S| = 31; z = (S < 0); Wort 5 bit",
      [int(v) & 15 for v in zm_wort(np.arange(9))] == [0, 0, 1, 1, 2, 2, 2, 3, 3] and int(zm_wort(np.array([30]))[0]) == 11
      and (wz[np.abs(S) >= 31] & 15 == 12).all() and ((wz >> 4) == (S < 0)).all() and wz.max() < 32
      and ((wz & 15)[::-1] == (wz & 15)).all())

    print("11 rauschfrei mit T3: Steuerworte (Klassen, Kennungsarten, Doppeltreffer), Systemblock, Anfrage, Nullblock")
    B = 64
    eks = rng.integers(1, 0xFFF0, (B, 3))
    nutz = rng.integers(0, 2, (B, 3, 20), dtype=np.uint8)
    worte = [st.steuerwort(nutz[:, s_], eks[:, s_]) for s_ in range(3)]

    def soft_von(bits_e, betrag=31):
        return betrag * (1 - 2 * bits_e.astype(np.int64))
    s3 = np.concatenate([soft_von(tv.sendebits(tv.kodiere_ring(w_, "SW"), 80)) for w_ in worte], axis=1)
    sA = soft_von(tv.sendebits(tv.kodiere_ring(worte[0], "SW"), 240))
    gut = True
    for kl, mk in st.KLASSEN_C.items():
        mz = sum(1 << s_ for s_ in mk)
        for s_ in range(3):
            E = empfang(s3, mz, eks[:, s_], kode="T3")
            gut &= bool((E["ang"].sum(1) == (1 if s_ in mk else 0)).all())
            if s_ in mk:
                gut &= bool((E["block"][:, s_] == block_zahl(worte[s_])).all() and (E["art"][:, s_] == 0).all())
        E = empfang(sA, mz, eks[:, 0], kode="T3")
        n_tr = {"K0": 3, "KU": 2, "KT": 0}[kl]
        gut &= bool((E["treffer"].sum(1) == n_tr).all() and (E["ang"].sum(1) == min(n_tr, 1)).all())
    wF = st.steuerwort(nutz[:, 0], np.full(B, KENN_FFFF))
    wE = st.steuerwort(nutz[:, 1], np.full(B, KENN_FFFE))
    sx = np.concatenate([soft_von(tv.sendebits(tv.kodiere_ring(w_, "SW"), 80)) for w_ in (wF, wE, worte[2])], axis=1)
    E00 = empfang(sx, 7, eks[:, 0] ^ 0x5A5A, associated=1, bc=0, kode="T3")
    E11 = empfang(sx, 7, eks[:, 0] ^ 0x5A5A, associated=1, bc=1, kode="T3")
    E02 = empfang(sx, 7, eks[:, 0] ^ 0x5A5A, associated=0, bc=1, kode="T3")
    gut &= bool((E00["ang"].sum(1) == 0).all() and (E11["art"][:, 0] == 1).all() and (E11["ang"].sum(1) == 1).all()
                and (E02["art"][:, 1] == 2).all() and (E02["art"][:, 0] == 1).all() and (E02["ang"].sum(1) == 2).all())
    kz = int(block_zahl(wF[:1])[0])
    gut &= treffer_bytes(E11, 0) == [kz & 0xFF, (kz >> 8) & 0xFF, (kz >> 16) & 0xFF, (kz >> 24) & 0xFF, kz >> 32, 0, 1, 0]
    E0 = empfang(np.zeros((2, 240), dtype=np.int64), 7, 0x1234, associated=1, bc=1, kode="T3")
    gut &= bool((E0["block"] == 0).all() and (E0["kenn"] == 0).all() and not E0["treffer"].any()
                and (E0["zm"] == 0).all() and (E0["best"] == 0).all())
    m("Steuerwort T3: je Klasse nur die gehörten SE; AL3 trifft K0 dreimal, KU zweimal, angenommen einmal; 0xFFFF/0xFFFE "
      "nach bc/associated; Paketbytes; Softwerte 0 → block 0, Kennung 0, kein Treffer", gut)
    gut = True
    for ba, w_, blk, byt in ((1, wsb, 0x5A0129642000D9B3, "b3 d9 00 20 64 29 01 5a"), (2, wra, 0x2AF37BCCD, "cd bc 37 af 02")):
        a = BLOCKART[ba]
        e = tv.sendebits(tv.kodiere_ring(w_, a), E_BLOCK[ba])
        for betrag in (31, 2):
            R = empfang_block(soft_von(e, betrag), ba)
            gut &= R["block"] == [blk] and bool(R["gueltig"][0]) and bool(R["crc_ok"][0]) and not R["null"][0]
            gut &= " ".join("%02x" % v for v in R["nutzbytes"][0]) == byt
        q = soft_von(e)
        q[0, :60] = -q[0, :60]                                               # 60 Softwerte gekippt: Block falsch oder nicht
        R = empfang_block(q, ba)
        gut &= bool(R["gueltig"][0]) == (R["block"] == [blk]) or not R["crc_ok"][0]
        R = empfang_block(np.zeros((3, E_BLOCK[ba]), dtype=np.int64), ba)
        gut &= R["block"] == [0, 0, 0] and bool(R["crc_ok"].all()) and bool(R["null"].all()) and not R["gueltig"].any() \
            and not R["nutzbytes"].any() and not R["zm"].any()
        bz = rng.integers(0, 2, (200, tv.NUTZ[a]), dtype=np.uint8)
        bb = tv.block_bits(bz, a)
        R = empfang_block(soft_von(tv.sendebits(tv.kodiere_ring(bb, a), E_BLOCK[ba]), 5), ba)
        gut &= bool((R["bits"] == bb).all() and R["gueltig"].all())
        gut &= all(sum(int(R["nutzbytes"][i, b]) << (8 * b) for b in range(NBYTES_BLOCK[ba])) == R["block"][i] for i in range(200))
    m("Systemblock und Anfrage: Vektoren der Naht §15 Nr. 2, 3 (q = ±31 und ±2) mit Nutzbytes b3 d9 … 5a bzw. cd bc 37 af 02; "
      "200 Zufallsblöcke; Softwerte 0 → Nullblock mit crc_ok = 1, gültig = 0", gut)

    print("12 Gleitkomma-Weg gleit_llr_block = steuer.empfang_geschaetzt (gleiche Softwerte, bitgleich als float)")
    gut = True
    B = 48
    for ba in (1, 2):
        x, nr, bits = _block_strom(rng, B, ba)
        for es, vorw, cfo in ((1.0, True, 0.0), (1.0, False, 150.0)):
            r, _ = st.kanal(x, rng, es, cfo_hz=cfo)
            sr, si = sf.strom_aus_gleit(r, pegel_db=-6.0)
            Z = sf.empfange(sr, si, nr, 2, st.kontext_neu(B, vorw), form=FORM_BLOCKART[ba])
            l2 = st.empfang_geschaetzt(r, nr, BLOCKART[ba], vorwissen=vorw, pegel_db=-6.0)
            gut &= bool(np.array_equal(gleit_llr_block(Z), l2))
    m("Systemblock und Anfrage, wiener und dreh", gut)

    print("13 Formen 2/3 rauscharm (30 dB) durch schlitz_fest → Blockart 1/2: beide Zweige, Ablage ±400 Hz und Versatz bei dreh")
    for ba in (1, 2):
        B = 64
        x, nr, bits = _block_strom(rng, B, ba)
        for zweig in ("wiener", "dreh"):
            kw = {} if zweig == "wiener" else dict(cfo_hz=rng.choice([-400.0, 400.0], B), versatz=rng.integers(-2, 2, B))
            r, _ = st.kanal(x, rng, 30.0, **kw)
            sr, si = sf.strom_aus_gleit(r, pegel_db=0.0)
            ktx = sf.kontext_vorw0(B) if zweig == "wiener" else sf.Kontext(B)
            Z = sf.empfange(sr, si, nr, 2, ktx, form=FORM_BLOCKART[ba])
            R = empfang_block(Z["soft"], ba)
            fehl = int((R["bits"] != bits).any(1).sum()) + int((~R["gueltig"]).sum()) + int(Z["x0_sat"].sum()) \
                + int(Z["verloren"].sum()) + int((Z["ktx"].n != (2 if zweig == "wiener" else 1)).sum())
            m("%s %s" % (BLOCKART[ba], zweig), fehl == 0 and Z["soft"].shape == (B, E_BLOCK[ba]),
              "Abweichungen %d von %d" % (fehl, B))

    print("14 Festkomma gegen Gleitkomma bei 0 dB (gleiche Blöcke): Softwert = 4√2·LLR bis auf die Rundung; dreh gegen die")
    print("   Gleitkomma-Fassung der Naht-Steigung (dreh_ref), dazu der Abstand zu steuer._korrektur „dreh“ (ohne Referenzpaar)")
    B = 400
    for ba in (1, 2):
        x, nr, bits = _block_strom(rng, B, ba)
        for vorw in (True, False):
            r, _ = st.kanal(x, rng, 0.0, cfo_hz=0.0 if vorw else rng.choice([-200.0, 200.0], B))
            sr, si = sf.strom_aus_gleit(r, pegel_db=-6.0)
            Z = sf.empfange(sr, si, nr, 2, st.kontext_neu(B, vorw), form=FORM_BLOCKART[ba])
            l = gleit_llr_block(Z, None if vorw else "dreh_ref")
            q = Z["soft"].astype(np.float64).ravel()
            lg = 4 * np.sqrt(2.0) * l.ravel()
            klein = np.abs(lg) < 25
            rms = float(np.sqrt(np.mean((q[klein] - lg[klein]) ** 2)))
            text = ""
            if not vorw:
                l0 = 4 * np.sqrt(2.0) * gleit_llr_block(Z).ravel()
                text = "; gegen steuer „dreh“ eff. %.2f" % float(np.sqrt(np.mean((q[klein] - l0[klein]) ** 2)))
            m("%s %s: |q − 4√2·L| eff. %.3f (Rundung allein 0,289; Soll < 0,45)%s, x0_sat %d"
              % (BLOCKART[ba], "wiener" if vorw else "dreh", rms, text, int(Z["x0_sat"].sum())), rms < 0.45
              and not Z["x0_sat"].any())

    print("15 Stille, Vollausschlag, Form 1 mit T3")
    gut = True
    L = 1500
    for ba in (1, 2):
        for ktx in (sf.Kontext(2), sf.kontext_vorw0(2)):
            Z = sf.empfange(np.zeros((2, L), dtype=np.int64), np.zeros((2, L), dtype=np.int64), 300, 2, ktx,
                            form=FORM_BLOCKART[ba])
            R = empfang_block(Z["soft"], ba)
            gut &= not Z["soft"].any() and R["block"] == [0, 0] and bool(R["crc_ok"].all()) and not R["gueltig"].any()
            v = rng.choice([-32768, 32767], (2, L))
            Z = sf.empfange(v, rng.choice([-32768, 32767], (2, L)), 300, 2, ktx, form=FORM_BLOCKART[ba])
            R = empfang_block(Z["soft"], ba)
            gut &= Z["soft"].shape == (2, E_BLOCK[ba]) and int(np.abs(Z["soft"]).max()) <= sf.SOFT_MAX
    m("Formen 2/3 mit Nullstrom: alle Softwerte 0, Nullblock, crc_ok = 1, gültig = 0; Vollausschlag rechnet ohne Abbruch", gut)
    B = 48
    for sendung in ("3al1", "al3"):
        x, nr, worte, eks = _strom(rng, B, sendung, kode="T3")
        r, _ = st.kanal(x, rng, 30.0)
        sr, si = sf.strom_aus_gleit(r, pegel_db=0.0)
        fehl, zahl = 0, 0
        for kl, mk in st.KLASSEN_C.items():
            mz = sum(1 << s_ for s_ in mk)
            Z = sf.empfange_steuer(sr, si, nr, st.kontext_neu(B, True), mz)
            for s_ in range(3):
                E = empfang(Z["soft"], mz, eks[:, s_], kode="T3")
                soll = (s_ in mk) if sendung == "3al1" else (s_ == 0 and kl != "KT")
                zahl += B
                fehl += int((E["ang"].sum(1) != int(soll)).sum())
                if soll:
                    c = s_ if sendung == "3al1" else 0
                    fehl += int((E["block"][:, c] != block_zahl(worte[s_])).sum())
                    fehl += int((sw_bits_t3(Z["soft"], c) != worte[s_]).any(1).sum())
        m("Form 1 mit T3-Worten %s, 30 dB, alle Klassen" % sendung, fehl == 0, "Abweichungen %d von %d" % (fehl, zahl))
    return ok


def tabelle():
    print("sw_perm (Kodebit c = 36·Strom + k → Ringplatz): %s" % SW_PERM.tolist())
    print("Kandidaten (erstes SE, Zahl): %s; lesbar K0 %s, KU %s, KT %s" % (KAND, lesbar(7), lesbar(3), lesbar(4)))
    for m in range(1, 8):
        t = sf.f1_tafel(m)
        print("maske %d: N %d, D6 %s, Q2 %d, DQ %s, Paare p01/p1R/pR2 %d/%d/%d, A0 %d, A1 %d, CN0 %d (K0 %d), CN1 %d (K1 %d)"
              % (m, t["N"], t["d6"], t["q2"], t["dq"], t["p01"], t["p1r"], t["pr2"], t["a0"], t["a1"], t["cn0"],
                 t["k0"], t["cn1"], t["k1"]))
    # C3.3: Formen 2 und 3, T3
    for f in sf.FB_FORMEN:
        t = sf.fb_tafel(f)
        print("Form %d: N %d, Lage %s, D2 %s, D6 %s, Q2 %d, A0 %d, A1 %d, CN0 %d (K0 %d), CN1 %d (K1 %d), W_NQ %d"
              % (f, t["N"], t["lage"], t["d2"], t["d6"], t["q2"], t["a0"], t["a1"], t["cn0"], t["k0"], t["cn1"], t["k1"],
                 t["w_nq"]))
    for b, a in enumerate(BLOCKART):
        K = tv.ARTEN[a]
        T, t0 = tv.bitfolge(a)
        print("Blockart %d (%s): K %d, Ring %d, Schritte %d, erster Ausgabeschritt %d, Ausgabefolge %d … %d; sw_perm3 "
              "(Kodebit k von Strom 0 → Ringplatz, Strom i: + %d·i): %s"
              % (b, a, K, 3 * K, T, t0, aus_folge(b)[0], aus_folge(b)[-1], K, [int(v) for v in SW_PERM3[b]]))
    print("Softbit-Wort {z, m} für S = 0 … 31: %s; für S < 0 dazu Bit 4" % [int(v) for v in zm_wort(np.arange(32))])


# ---------------------------------------------------------------------------------------------------- Messung
ZEILEN = {"3al1": (("AL1 SE0", 0, "K0", 0), ("AL1 SE0", 0, "KU", 0), ("AL1 SE1", 1, "K0", 1), ("AL1 SE1", 1, "KU", 1),
                   ("AL1 SE2", 2, "K0", 2), ("AL1 SE2", 2, "KT", 2)),
          "al3": (("AL3", 4, "K0", 0), ("AL2", 3, "K0", 0), ("AL2", 3, "KU", 0))}       # (Name, Kandidat, Klasse, Sollwort)
CFO_III = (0.0, 200.0, -200.0, 400.0, -400.0)     # wie steuer_messung.py
VERSATZ_III = (-2, -1, 0, 1)
STAPEL = 1000
FRIST = 540.0


def _punkt(a):
    bed, sendung, es, mx, tau, lauf = a
    rng = np.random.default_rng(zlib.crc32(repr(("steuer_fest", bed, sendung, es, lauf)).encode()))
    t0, t1 = tau
    korr = None if (t0, t1) == (sf.F1_TAU0, sf.F1_TAU1) else "wiener:%g:%g" % (t0, t1)
    zeilen = ZEILEN[sendung]
    klassen = sorted({z[2] for z in zeilen})
    zl = {z: [0, 0, 0, 0] for z in zeilen}                # Blöcke, Fehler gleit, Fehler fest, beide
    start = time.time()
    n = 0
    while n < mx and time.time() - start < FRIST:
        B = STAPEL
        x, nr, worte, _ = _strom(rng, B, sendung)
        if bed == "ii":
            kw, vorw = {}, True
        elif bed.startswith("iv"):
            kw, vorw = dict(schwund_hz=float(bed[2:])), True
        elif bed == "iii":
            kw, vorw = dict(cfo_hz=rng.choice(CFO_III, B), versatz=rng.choice(VERSATZ_III, B)), False
        else:
            raise ValueError(bed)
        r, _ = st.kanal(x, rng, es, **kw)
        sr, si = sf.strom_aus_gleit(r, pegel_db=0.0 if es >= 10 else -6.0)
        for kl in klassen:
            m = sum(1 << s for s in st.KLASSEN_C[kl])
            ktx = st.kontext_neu(B, vorw)
            Z = sf.empfange_steuer(sr, si, nr, ktx, m) if korr is None else _empfange_tau(sr, si, nr, ktx, m, t0, t1)
            llr, _ = gleit_llr(Z, m, korrektur=None if korr is None or not vorw else korr)
            E = empfang(Z["soft"], m, 0, voll=False)
            for z in zeilen:
                if z[2] != kl:
                    continue
                soll = worte[z[3]]
                fg = (gleit_dekodiere(llr, z[1]) != soll).any(1)
                ff = (E["bits"][:, z[1]] != soll).any(1)
                c = zl[z]
                c[0] += B
                c[1] += int(fg.sum())
                c[2] += int(ff.sum())
                c[3] += int((fg & ff).sum())
        n += B
    zeit = time.time() - start
    return ["%s\t%s\t%s\t%d\t%s\t%s\t%.2f\t%d\t%d\t%d\t%d\t%.0f\t%d\n" % (
        bed, z[0], z[2], z[1], sendung, "%g:%g" % tau, es, c[0], c[1], c[2], c[3], zeit, lauf) for z, c in zl.items()]


def _empfange_tau(sr, si, nr, ktx, m, t0, t1):
    """Form 1 mit anderen τ der Korrektur „wiener“ (nur Messung): gleiche Rechnung, Tafel mit τ0, τ1"""
    Z = sf.empfange_steuer(sr, si, nr, ktx, m, bis="R8")
    yi, yq, e = sf.lade(sr, si, nr, list(sf.F1_LAGE), Z["dtheta"])
    Xr, Xi = sf.v_fft64(yi, yq)
    Z.update(e=np.concatenate([Z["e"][:, :1], e], axis=1), Xr=Xr, Xi=Xi)
    Z.update(sf.steuer_ab_d1(Xr, Xi, e, Z["e"][:, 0], Z["H_r"], Z["H_i"], Z["gs"], Z["SZ"], Z["nn"], Z["PH"], m,
                             Z["vorw"], tafel=sf.f1_tafel(m, t0, t1)))
    return Z


def messung(argv):
    from multiprocessing import Pool
    bed, sendung = argv[0], argv[1]
    ess = [float(v) for v in argv[2].split(",")]
    mx = int(argv[3]) if len(argv) > 3 else 20000
    tau = tuple(float(v) for v in argv[4].split(":")) if len(argv) > 4 else (sf.F1_TAU0, sf.F1_TAU1)
    lauf = int(os.environ.get("STEUER_FEST_LAUF", "0"))
    tsv = os.environ["STEUER_FEST_TSV"]
    assert len(ess) <= 4
    with Pool(len(ess)) as p:
        erg = p.map(_punkt, [(bed, sendung, es, mx, tau, lauf) for es in ess])
    neu = not os.path.exists(tsv)
    with open(tsv, "a") as f:
        if neu:
            f.write("bed\tzeile\tklasse\tkand\tsendung\ttau\tesn0_db\tbloecke\tf_gleit\tf_fest\tf_beide\tzeit_s\tlauf\n")
        for zz in erg:
            f.writelines(zz)
    for zz in erg:
        sys.stdout.writelines(zz)


# ---------------------------------------------------------------------------------------------------- Auswertung
def _lies(pfade):
    d = {}
    for p in pfade:
        for z in open(p):
            if z.startswith("bed\t"):
                continue
            f = z.rstrip("\n").split("\t")
            key = (f[0], f[1], f[2], f[5], float(f[6]))
            v = [int(f[7]), int(f[8]), int(f[9]), int(f[10])]
            alt = d.get(key, [0, 0, 0, 0])
            d[key] = [a + b for a, b in zip(alt, v)]
    return d


def _schwelle(pkt, i, ziel=0.01):
    """1-%-Schwelle durch log-lineare Interpolation zwischen den einschließenden Punkten; ±1σ aus den Fehlerzahlen.
    pkt: sortierte Liste (es, [B, fg, ff, fb]); i = 1 gleit, 2 fest. → (Schwelle, σ, (es_a, es_b)) oder None"""
    for (ea, ca), (eb, cb) in zip(pkt, pkt[1:]):
        pa, pb = ca[i] / ca[0], cb[i] / cb[0]
        if pa >= ziel > pb and pb > 0:
            la, lb = math.log(pa), math.log(pb)
            s = (lb - la) / (eb - ea)
            x = ea + (math.log(ziel) - la) / s
            w = (x - ea) / (eb - ea)
            sig = math.sqrt(((1 - w) ** 2) / max(ca[i], 1) + (w ** 2) / max(cb[i], 1)) / abs(s)
            return x, sig, (ea, eb)
    return None


def _diff(pkt, sg, sf_):
    """Paardifferenz der Schwellen fest − gleit an der Stelle der Gleitkomma-Schwelle: Δ = ln(p_fest/p_gleit)/Steigung
    an den beiden einschließenden Punkten (gewichtet), σ nach McNemar aus den ungleichen Blöcken"""
    if sg is None or sf_ is None:
        return None
    ea, eb = sg[2]
    ca = [c for e, c in pkt if e == ea][0]
    cb = [c for e, c in pkt if e == eb][0]
    w = (sg[0] - ea) / (eb - ea)
    d, v = 0.0, 0.0
    s = (math.log(cb[1] / cb[0]) - math.log(ca[1] / ca[0])) / (eb - ea)
    for c, g in ((ca, 1 - w), (cb, w)):
        if c[1] == 0 or c[2] == 0:
            return None
        d += g * math.log(c[2] / c[1])
        disk = (c[1] - c[3]) + (c[2] - c[3])
        v += g * g * disk / (c[1] * c[2])
    return -d / s, math.sqrt(v) / abs(s)


def auswertung(pfade):
    d = _lies(pfade)
    txt = os.environ.get("STEUER_FEST_TXT", os.path.join(HIER, "ergebnis", "steuer_fest.txt"))
    vorgabe = "%g:%g" % (sf.F1_TAU0, sf.F1_TAU1)
    zeilen = []
    for tau in [vorgabe] + sorted({k[3] for k in d} - {vorgabe}):
        for bed in ("ii", "iii", "iv30", "iv90"):
            for name, kand, kl, _ in ZEILEN["al3"] + ZEILEN["3al1"]:
                pkt = sorted((k[4], v) for k, v in d.items() if k[0] == bed and k[1] == name and k[2] == kl and k[3] == tau)
                if not pkt:
                    continue
                sg, sf_ = _schwelle(pkt, 1), _schwelle(pkt, 2)
                zeilen.append((bed, name, kl, pkt, sg, sf_, _diff(pkt, sg, sf_), tau))
    C11 = {("ii", "AL3", "K0"): -0.90, ("ii", "AL2", "K0"): 0.61, ("ii", "AL2", "KU"): 0.59, ("ii", "AL1 SE0", "K0"): 3.30,
           ("ii", "AL1 SE0", "KU"): 3.16, ("ii", "AL1 SE1", "K0"): 3.06, ("ii", "AL1 SE1", "KU"): 3.13,
           ("ii", "AL1 SE2", "K0"): 3.37, ("ii", "AL1 SE2", "KT"): 3.29, ("iii", "AL3", "K0"): 1.32,
           ("iii", "AL2", "K0"): 2.63, ("iii", "AL2", "KU"): 2.72, ("iii", "AL1 SE0", "K0"): 4.54,
           ("iii", "AL1 SE0", "KU"): 4.80, ("iii", "AL1 SE1", "K0"): 3.77, ("iii", "AL1 SE1", "KU"): 3.68,
           ("iii", "AL1 SE2", "K0"): 5.20, ("iii", "AL1 SE2", "KT"): 5.27, ("iv90", "AL3", "K0"): 6.51,
           ("iv90", "AL2", "K0"): 8.60, ("iv90", "AL2", "KU"): 8.50, ("iv30", "AL3", "K0"): 6.59,
           ("iv30", "AL2", "K0"): 8.13, ("iv30", "AL2", "KU"): 8.10}         # ergebnis/steuer_c.txt:15-23
    out = []
    w = out.append
    w("HNAP-NG Steuerbereich Form 1 in Festkomma (C1.2) gegen das Gleitkomma-Modell von C1.1 – ng/sim/steuer_fest.py")
    w("messung/auswertung. Dieselben Abtastströme durch beide Wege (gepaart): Festkomma = schlitz_fest Form 1 (F1–F3) →")
    w("Softwerte s6 → Ringsumme → u8 = 127 − rshr(17·S, 2) → hnap_viterbi27-Modell; Gleitkomma = steuer.empfang_c ab demselben")
    w("R-Teil, Dekoder „fest“ (Q = 24). T2, 222 Schritte; (ii)/(iv) Ablage bekannt → „wiener“, (iii) Ablage 0/±200/±400 Hz und")
    w("Versatz −2…+1 unbekannt → „dreh“. 1-%-Schwelle in dB Es/N0 je Datenzelle, log-linear zwischen den einschließenden")
    w("Punkten (±1σ aus den Fehlerzahlen); Δ = fest − gleit gepaart (σ nach McNemar). C1.1 = ergebnis/steuer_c.txt:15-23.")
    w("")
    w("τ        Bed. Format  Klasse | gleit (±1σ)    | fest (±1σ)     | Δ fest−gleit (±1σ) | C1.1  | Punkte Es/N0:Fehler gleit/fest/Blöcke")
    dmax = None
    for bed, name, kl, pkt, sg, sf_, df, tau in zeilen:
        fz = lambda s: "%+.2f (±%.2f)" % (s[0], s[1]) if s else "   –          "
        dz = "%+.3f (±%.3f)" % df if df else "      –        "
        if df and tau == vorgabe and bed in ("ii", "iii"):
            if dmax is None or df[0] > dmax[0]:
                dmax = (df[0], df[1], bed, name, kl)
        w("%-8s %-4s %-7s %-6s | %-14s | %-14s | %-18s | %+.2f | %s" % (
            tau, bed, name, kl, fz(sg), fz(sf_), dz, C11.get((bed, name, kl), float("nan")),
            "  ".join("%+.1f:%d/%d/%d" % (e, c[1], c[2], c[0]) for e, c in pkt)))
    w("")
    if dmax is not None:
        w("1 Größte gepaarte Abweichung Festkomma − Gleitkomma der 1-%%-Schwelle in (ii) und (iii): %+.3f dB (±%.3f, %s %s %s);"
          " Vorgabe C1.2 höchstens +0,2 dB: %s." % (dmax[0], dmax[1], dmax[2], dmax[3], dmax[4],
                                                 "erfüllt" if dmax[0] + dmax[1] <= 0.2 else "NICHT erfüllt"))
    dc = [sg[0] - C11[(bed, name, kl)] for bed, name, kl, pkt, sg, sf_, df, tau in zeilen
          if sg and tau == vorgabe and (bed, name, kl) in C11]
    dcf = [sf_[0] - C11[(bed, name, kl)] for bed, name, kl, pkt, sg, sf_, df, tau in zeilen
           if sf_ and tau == vorgabe and bed in ("ii", "iii") and (bed, name, kl) in C11]
    if dc and dcf:
        w("2 Gegen die Zahlen von C1.1 (andere Blöcke): Festkomma (ii)/(iii) %+.2f … %+.2f dB, Gleitkomma %+.2f … %+.2f dB"
          " (%d Zeilen mit (iv90)); der Festkomma-Weg braucht drei Divisionen je Steuerbereich wie Form 0." % (
              min(dcf), max(dcf), min(dc), max(dc), len(dc)))
    andere = sorted({z[7] for z in zeilen} - {vorgabe})
    teile = []
    for t in andere:
        for bed, name, kl, pkt, sg, sf_, df, tau in zeilen:
            if tau != t:
                continue
            ref = [z for z in zeilen if z[7] == vorgabe and z[:3] == (bed, name, kl)]
            if not ref:
                continue
            r = ref[0]
            if sf_ and r[5]:
                teile.append("%s %s %s %+.2f dB" % (bed, name, kl, sf_[0] - r[5][0]))
            else:
                e, c = pkt[-1]
                cr = [cc for ee, cc in r[3] if ee == e]
                if cr:
                    teile.append("%s %s %s bei %+.1f dB %.2f %% statt %.2f %%" % (bed, name, kl, e, 100.0 * c[2] / c[0],
                                                                                 100.0 * cr[0][2] / cr[0][0]))
        w("3 τ %s statt %s (dieselben Blöcke, Schwelle fest): %s." % (t, vorgabe, "; ".join(teile)))
    open(txt, "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    if "--selbsttest" in sys.argv:
        sys.exit(0 if selbsttest() else 1)
    elif "--tabelle" in sys.argv:
        tabelle()
    elif len(sys.argv) > 1 and sys.argv[1] == "messung":
        messung(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "auswertung":
        auswertung(sys.argv[2:])
    else:
        print(__doc__)
