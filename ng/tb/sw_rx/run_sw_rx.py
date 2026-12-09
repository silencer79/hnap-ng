#!/usr/bin/env python3
"""run_sw_rx.py – Prüfstand von ng/rtl/ng_sw_rx.v (Steuerwort-Empfang, Systemblock, Anfrage; Arbeitspakete C1.8/C1.9,
C3.9) am ECHTEN T3-Dekoder ng/rtl/ng_tbv.v, mit ng/rtl/ng_rxq_pack.v (Pakete Typ 10, 11, 12 über den zweiten Eingang;
Pakete 0xA6/0xA7 und verlorene Schlitze über den ersten); dazu (Teil ctl) ng/rtl/ng_rx_ctl.v mit ng_rxq_pack, ng_sw_rx
und ng_tbv am kleinen Treiber tb_rx_ctl.v und (Teil dec) derselbe Treiber mit dem echten ng_ldpc_dec.

Aufruf (schwere Läufe nur in der Slice, jeder Teil unter 500 s, nacheinander; jeder Teil schreibt ergebnis.txt aus
build/zustand.json neu):
  fpga_ng/tb/run_all.sh -d ng/tb sw_rx          (= make all = run_sw_rx.py: K1–K6)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/sw_rx mutanten1   (K7, erste Hälfte)
  … mutanten2 (K7, zweite Hälfte), … ctl (C1–C7), … ctl3 (C9–C11: Formen 2/3, Raster, Mutanten), … dec (C8)
  python3 ng/tb/sw_rx/run_sw_rx.py --trocken
      Selbsttest der Python-Seite ohne Verilator (unter 60 s). Letzte Zeile TROCKEN PASS|FAIL.

C3 (Arbeitspaket C3.9; ng/fpga/c3_naht.md §5.1, §6, §8.1, §10, §15): ng_sw_rx dekodiert mit dem Kode T3 drei Blockarten.
ENTFALLEN sind mit der Stufe 1 „T3“ (Naht §8.1: die x-Weiche in ng_rx_chain und die Nutzung von hnap_viterbi27 durch
ng_sw_rx entfallen) alle Schritte am alten Viterbi: der Lauf ref und die Kanäle des hnap_rx_backend, die FEC-Jobs außen,
die Weiche aus ng_rx_chain.v (K2) samt ihren vier Mutanten, die Softbit-Skala u8 und die Viterbi-Bytes (sw_sb, sw_vit).
GEBLIEBEN sind – jetzt mit T3-Worten und am ng_tbv – alle übrigen Prüfpunkte: Kandidaten je Klasse, Treffer,
Doppeltreffer, Kennungsarten, Sätze, Paket Typ 10, ue_dlctrl nach dem Paket, Zähler, verloren 1/2/3, Wachhund, Stille bei
sw_en = 0, Pakete des ersten Eingangs von ng_rxq_pack, die Läufe real und stoer, Zeiten, Mutanten.

Sollwerte: ng/sim/steuer_fest.py (empfang(…, kode="T3"), empfang_block, treffer_bytes – bitgenaue Rechenvorschrift
S1, S5–S7, T1–T5; Dekoder ng/sim/tbv_fest.py) über den fertigen Vektorsatz ng/tb/sw_rx/vek_c3 (schlitz_vektoren.py
--steuer --t3 und --block: swr_, sb_, sbfolge_, swb_, bl_, blfolge_; fehlt er, wird er nach build/vek erzeugt) und
eigene Zusatzfälle; die Sollwerte jedes Vektorfalls werden gegen seine Dateien sw3_ring, sw3_soft, sw3_aus, sw_treffer
bzw. swb_ring, swb_soft, swb_aus, swb_bytes, swb_erg geprüft (K3). Schlitzsätze und ue_dlctrl nach ng/fpga/c1_naht.md
§5.3 (satz_modell = ng/sim/rahmen_fest_rx.steuer_saetze); Paketworte nach C1-Naht §7.5/§7.6 und C3-Naht §10 Nr. 2, 3
(Block aus lauter Nullen mit crc_ok = 0); CRC16 der Datenpakete aus fpga/model/hnap_fxp/crc.py.

Prüfpunkte (jeder zählt in checks):
  K1  verilator --lint-only -Wall (-y ng/rtl -y fpga_ng/rtl) für ng_sw_rx, ng_rxq_pack, ng_rx_ctl, ng_tbv: Exit 0 und
      keine Meldung (ng_rx_chain lintet erst nach dem Zusammenbau C3.15 wieder – Prüfstand ng/tb/c3)
  K2  sw_perm3.hex = steuer_fest.SW_PERM3 = Naht §10 Nr. 5 (Prüfsummen §15 Nr. 4); sw_perm.hex (T2) unverändert wie im
      Stand C2; ng/rtl/gen/steuer_rom.py --pruefe; Kandidatentafel und Konstanten je Blockart in ng_sw_rx.v = Modell;
      Softbit {z, m} nach TV E3; Rechenbeispiele der Naht §15 Nr. 1–3, 8, 9 im Modell; Mutanten-Anker eindeutig
  K3  Vektorsatz mit --pruefe zurückgerechnet; Fälle gebaut; Sollwerte = Vektordateien
  K4  Verilator-Bau tb_sw_rx
  K5  Läufe real (Tor am Auftrag offen, Softwerte ohne Lücke) und stoer (Rückstau: tv_job_ready erst 0 … 255 Takte
      nach tv_job_valid, wr_ready der RXQ zufällig, Pakete des ersten Eingangs gleichzeitig, Lücken im Softwertstrom,
      nicht gehörte SE mit Zufallswerten): Summenzeile PASS (Protokoll, Wachhund); je Fall Aufträge an ng_tbv = lesbare
      Kandidaten mit tv_job_k, Ringsumme und Softbit-Wort jedes Ringplatzes, Anforderungsfolge, Softbit-Antworten,
      Ausgabepulse, sw_fertig genau einmal mit sw_sf und Schlitzsätzen (nur Form 1), Paket Typ 10/11/12 Wort für Wort,
      ue_dlctrl genau einmal nach dem Paket (nur Form 1), ev_ra nach dem Paket (nur Form 3), Zähler, Sätze bleiben bei
      Form 2/3 stehen, Stille bei sw_en = 0; Pakete des ersten Eingangs Wort für Wort
  K6  Zeit (Lauf real) gegen Naht §5.2/§6.2: Dekoder ≤ 1 400 / 2 408 / 1 328 Takte; K0 sw_ende → sw_fertig ≤ 8 200
      (6 890 + 5 × 262); Systemblock sw_ende → letztes Paketwort ≤ 3 230, Anfrage ≤ 1 730; Wachhund 2^15; im Lauf stoer
      nur gemessen
  K7  Mutanten (Teile mutanten1/mutanten2): die Läufe real und stoer müssen jeden als FAIL erkennen
  C1–C7 (Teil ctl, ctl_teil.py): ng_rx_ctl/ng_rxq_pack/ng_sw_rx/ng_tbv am kleinen Treiber (Stand C2 mit T3-Worten);
      sw_en = 0 bitgleich zum Stand M2; ohne Steuerworte Takt für Takt = Stand C1a
  C9–C11 (Teil ctl3, ctl_teil.py): Ereignisse Systemblock und Anfrage (Formen 2/3), Pakete Typ 11/12, Ruhewerte der
      Stufe 1, Raster 128 und 390/391, Mutanten der C3-Wege von ng_rx_ctl
  C8 (Teil dec, dec_teil.py): ng_rx_ctl mit dem ECHTEN ng_ldpc_dec (H = 8)
  C4 (Schritt B2 von C4b; ng/fpga/c4_naht.md §2.3, §4.4, §7, §12 Nr. 1, 5): in K2 die Vektoren Format G (Block, Ring)
      im Modell; in K3/K5 Zusatzfälle Kennungsart 3 (Gruppe: Treffer nur bei passender Gruppe ∧ g_gilt ∧ associated,
      kein Schlitzsatz, keine UL-Maske, Doppeltreffer) und Paket Typ 9 (sr_nref: W0 0xA7900000, W5 = {nutzer,
      verloren}, Vorrang vor sr_form, Sätze bleiben, ev_sond nach dem Paket). Die Kennungsart 3 rechnet dieser
      Prüfstand selbst auf steuer_fest.empfang auf (gruppe_anwenden), das Modell kennt sie nicht.
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT sw_rx PASS checks=<n> failed=0  (bzw. FAIL).
Danach Baureste löschen: obj_dir, erzeugte Vektoren, alle Dateien über 1 MB in build/.
"""
import concurrent.futures
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
FN = os.path.abspath(os.path.join(NG, "..", "fpga_ng"))
RTL = os.path.join(NG, "rtl")
ROM = os.path.join(RTL, "rom")
FROM = os.path.join(FN, "rtl", "rom")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(B, "vek")
VEK_C3 = os.path.join(HERE, "vek_c3")             # fertiger Satz aus C3.3 (--steuer --t3 und --block im selben Ordner)
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
ZUSTAND = os.path.join(B, "zustand.json")
TB = os.path.join(HERE, "tb_sw_rx.v")
SW_RX = os.path.join(RTL, "ng_sw_rx.v")
PACK = os.path.join(RTL, "ng_rxq_pack.v")
RX_CTL = os.path.join(RTL, "ng_rx_ctl.v")
TBV = os.path.join(RTL, "ng_tbv.v")
PERM = os.path.join(ROM, "sw_perm3.hex")          # C3: Tafel T3 (war sw_perm.hex)
PERM_T2 = os.path.join(ROM, "sw_perm.hex")        # bleibt für den Stand C2 liegen
PERM_T2_C2 = os.path.join(NG, "stand", "c2_rtl", "rom", "sw_perm.hex")
AUFRUF = ("fpga_ng/tb/run_all.sh -d ng/tb sw_rx (= make all, K1–K6); in der Slice nacheinander: make -C ng/tb/sw_rx "
          "mutanten1, mutanten2, ctl, ctl3, dec")
JOBS = 4                            # Verilator -j beim Hauptbau
MUT_JOBS = 4                        # Mutanten nebeneinander, je -j 1 (zusammen 4 Übersetzer)
RW, PW, MAXF, MAXP = 768, 480, 256, 16
WACHE_W = 15
KODE = "T3"                         # C3: Kode der Steuerworte (Stufe 1 „T3“)
BA_K = (36, 64, 34)                 # Blockbit K je Blockart (Naht §1 Nr. 5)
BA_L = (108, 192, 102)              # Ring L
BA_E = (None, 720, 320)             # Softwerte der Blockarten 1, 2
BA_NUTZ = (20, 48, 26)              # Nutzbit vor der Prüfsumme
BA_TYP = (10, 11, 12)               # Pakettyp
PT_SOND = 9                         # C4: Paket Typ 9 „Sondierung“ (c4_naht.md §7 Nr. 1)
BA_LEN = (None, 8, 5)               # Nutzbytes der Pakete Typ 11, 12
FRIST_DEK = (1400, 2408, 1328)      # Naht §5.2: Zeitvorgabe des Dekoders 36·K + 104
FRIST_K0 = 5 * (240 + 1138) + 5 * 262      # 8 200 Takte: Plan §1.3 Nr. 1 (6 890) + 5 × 262 (Naht §6.2)
FRIST_SB = 3200 + 30                # Naht §6.2 „≈ 3 200 Takte von sw_ende bis zum Paket“ + Paket 30 (§11 Y4)
FRIST_RA = 1700 + 30                # Naht §6.2 „≈ 1 700“ + Paket 30
GEZAEHLT = dict(dek=(1317, 2283, 1248), k0=7457, ku=4419, kt=1461, sb_kreq=3061, ra_kreq=1604)   # Kopf ng_sw_rx.v
M32, M40 = (1 << 32) - 1, (1 << 40) - 1
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
import steuer as st                 # noqa: E402
import steuer_fest as sw            # noqa: E402
import tbv_fest as tv               # noqa: E402
import schlitz_vektoren as sv       # noqa: E402
from hnap_fxp import crc as fx_crc  # noqa: E402  (fpga/model, über steuer_fest im Pfad)
import rahmen_fest_rx as rfr        # noqa: E402  (Satzbildung steuer_saetze, verbindlich)

pruef = []                          # (K, Name, ok, Messwert)


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    print("%-4s %-70s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


def lauf(cmd, log, cwd=None, timeout=900):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        rc, aus = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, aus = 124, (e.stdout or b"") + b"\nZEITGRENZE\n"
    with open(log, "wb") as f:
        f.write(aus)
    return rc, aus.decode("utf-8", "replace"), time.time() - t0


def hex64(werte):
    return "".join("%016X\n" % (int(v) & ((1 << 64) - 1)) for v in werte)


def lies_rom(pfad):
    aus = []
    for z in open(pfad):
        z = z.split("//")[0].strip()
        if z:
            aus.append(int(z, 16))
    return aus


# ---------------------------------------------------------------------------------------------------- Modell
def norm_w4(pg, pu):
    """W4 wie ng_rxq_pack.v: beide Summen gemeinsam um max(0, bl(pg ODER pu) − 16) bit nach rechts"""
    sh = max(0, int(pg | pu).bit_length() - 16)
    return (((pg >> sh) & 0xFFFF) << 16) | ((pu >> sh) & 0xFFFF)


def w3(tau9, e):
    t = tau9 & 0x1FF
    t16 = t | 0xFE00 if t & 0x100 else t
    return (t16 << 16) | (e & 0xFFFF)


def worte_bytes(b):
    return [sum(int(b[4 * i + j]) << (8 * j) for j in range(4) if 4 * i + j < len(b)) for i in range((len(b) + 3) // 4)]


def empfang_sw(soft, maske, ek, assoc, bc, grp=0):
    """Blockart 0: steuer_fest.empfang mit dem Kode des Prüfstands (C3: T3) für einen Steuerbereich; C4: grp =
    ng_ue_grp {g_gilt, gruppe} (Kennungsart 3, gruppe_anwenden)"""
    E = sw.empfang(np.asarray(soft, dtype=np.int64).reshape(1, 240), maske, ek, assoc, bc, kode=KODE)
    return gruppe_anwenden(E, assoc, grp)


def gruppe_anwenden(E, assoc, grp):
    """C4 (c4_naht.md §2.3, §4.4): Kennungsart 3 nach den Arten 0, 1, 2 – Kennung = 0xFFF0 + gruppe ∧ g_gilt ∧ associated
    (gruppe 0 … 13; 14/15 treffen nie, Kopf ng_sw_rx.v); danach S7 (Doppeltreffer) neu"""
    g, gilt = grp & 15, (grp >> 4) & 1
    if not (gilt and assoc and g <= 13):
        return E
    art = E["art"].copy()
    art = np.where(E["aus"] & (art < 0) & (E["kenn"] == 0xFFF0 + g), 3, art)
    treffer = art >= 0
    ang = treffer.copy()
    for c in range(5):
        for c2 in range(c):
            ang[:, c] &= ~(treffer[:, c2] & (E["block"][:, c2] == E["block"][:, c]))
    E = dict(E)
    E.update(art=art, treffer=treffer, ang=ang)
    return E


def sende_soft(bits, E, betrag=31):
    """Softwerte (E,) eines Blocks (1, K) im Kode des Prüfstands: betrag·(1 − 2·Sendebit), Sendebit j = Ring[j mod L]"""
    return betrag * (1 - 2 * np.asarray(st.anpassen(st.kodiere(bits, KODE), E)[0], dtype=np.int64))


def sb_folge(ba):
    """Anforderungen von ng_tbv in ihrer Folge (ng_tbv.v E4): je Schritt t = 0 … 4K − 1 Strom 0, 1, 2 mit k = t mod K"""
    K = BA_K[ba]
    return [(i, t % K) for t in range(4 * K) for i in range(3)]


def sb_antwort(zm, ba):
    """Sollantworten {z, m}[sw_perm3[Blockart][k] + K·Strom] in der Folge der Anforderungen (Naht §6.1 S4)"""
    K = BA_K[ba]
    p = sw.SW_PERM3[ba]
    return [int(zm[int(p[k]) + K * i]) for i, k in sb_folge(ba)]


def auftrag_soll(ba, ring, zm, bits):
    """Sollwerte eines Auftrags an ng_tbv: Ringsumme (L Byte, s8), Softbit-Worte (L), Antworten (12·K), Ausgabepulse (K)"""
    return dict(K=BA_K[ba], ring=[int(v) & 0xFF for v in ring], zm=[int(v) for v in zm], sb=sb_antwort(zm, ba),
                aus=[(m << 1) | int(bits[m]) for m in sw.aus_folge(ba)])


def satz_modell(E):
    """Schlitzsätze nach C1-Naht §5.3 und Kopf von ng_sw_rx.v: angenommene Treffer mit R = 0 in Kandidatenfolge, Schlitz k
    dem ersten mit Maskenbit k und Stufe ≠ 15 (ein Treffer mit Stufe 15 teilt nicht zu und sperrt nicht – wie
    ng/sim/rahmen_fest_rx.steuer_saetze, Zusammenbau C1); art 1 Kennungsart 0, 2 Kennungsart 1/2; rv (0,2,3,1)[idx];
    prozess = erster Prozess + Maskenbits unter k; kennung = K; neu 1, platz 0. → (Wort 124 bit, arts 8 bit, ul 4 bit)"""
    s = [None] * 4
    ul = 0
    if E is not None:
        for c in range(5):
            if not E["ang"][0, c]:
                continue
            blk = int(E["block"][0, c])
            kart = int(E["art"][0, c])
            if kart == 3:                                       # C4: Gruppe – kein Satz, keine UL-Maske
                continue
            m = (blk >> 31) & 15
            if blk >> 35:
                if kart == 0:
                    ul |= m
                continue
            stufe = (blk >> 27) & 15
            if stufe == 15:                                     # teilt keinen Schlitz zu (rahmen_fest_rx.steuer_saetze)
                continue
            for k in range(4):
                if (m >> k) & 1 and s[k] is None:
                    art = 1 if kart == 0 else 2
                    rv = (0, 2, 3, 1)[(blk >> 18) & 3]
                    proz = (((blk >> 24) & 7) + bin(m & ((1 << k) - 1)).count("1")) % 8
                    s[k] = (int(E["kenn"][0, c]), proz, 0, 1, rv, stufe, art)
        # Gegenprobe mit dem verbindlichen Modell (ng/sim/rahmen_fest_rx.steuer_saetze): muss gleich sein
        Eo = dict(E, ang=E["ang"] & (E["art"] != 3))           # C4: das Modell kennt die Gruppe nicht
        ms, mdlc = rfr.steuer_saetze(Eo, 0)
        for k in range(4):
            a = None if s[k] is None else s[k]
            b = None if ms[k] is None else (ms[k]["kennung"], ms[k]["prozess"], 0, 1, ms[k]["rv"], ms[k]["stufe"],
                                            ms[k]["art"])
            if a != b:
                raise AssertionError("satz_modell weicht von rahmen_fest_rx.steuer_saetze ab (Schlitz %d)" % k)
        if (mdlc >> 8) & 15 != ul:
            raise AssertionError("UL-Maske weicht von rahmen_fest_rx.steuer_saetze ab")
    wort, arts = 0, 0
    for k in range(4):
        kenn, proz, platz, neu, rv, stufe, art = s[k] or (0, 0, 0, 1, 0, 0, 0)
        v = (kenn << 15) | (proz << 12) | (platz << 9) | (neu << 8) | (rv << 6) | (stufe << 2) | art
        wort |= v << (31 * k)
        arts |= art << (2 * k)
    return wort, arts, ul


SATZ_LEER = satz_modell(None)[0]    # Sätze nach rst bzw. nach einem verlorenen Steuerbereich (neu = 1 je Schlitz)


def erwartung(f):
    """Sollwerte eines Falls (dict aus fall_neu). form 0/1 = Steuerbereich (Blockart 0), 2 = Systemblock, 3 = Anfrage"""
    art = f["art"]
    if art == 3:
        return dict(still=True)
    verl = f["fehl"] if art == 1 else (3 if art == 2 else 0)
    if f.get("nref"):
        # C4: Paket Typ 9 (c4_naht.md §7 Nr. 1): ohne Nutzdaten, W5 = {0, nutzer, 0, verloren, 0}; ev_sond danach
        w2, w3_, w4 = (f["dth"] & M32, w3(f["tau"], f["e"]), norm_w4(f["pg"], f["pu"])) if verl == 0 else (0, 0, 0)
        w0 = (0xA7 << 24) | (PT_SOND << 20)
        w1 = (f["frame"] << 16) | (f["sf"] << 13) | (int(verl == 0) << 8) | ((f["sf"] & 1) << 7)
        w5 = (f["nutzer"] << 16) | (verl << 4)
        return dict(still=False, form=0, ba=3, verl=verl, jobs=[], satz=None, dlc=None, sf=f["sf"], nh=0, leer=0,
                    pkt=[w0, w1, w2, w3_, w4, w5], kz=0, fertig=False, cnt=[0] * 8, block=None, gut=None, evs=1)
    ba = max(f.get("form", 1), 1) - 1
    if verl == 0:
        w2, w3_, w4 = f["dth"] & M32, w3(f["tau"], f["e"]), norm_w4(f["pg"], f["pu"])
    else:
        w2 = w3_ = w4 = 0
    if ba == 0:
        E = empfang_sw(f["soft"], f["maske"], f["ek"], f["assoc"], f["bc"], f.get("grp", 0)) if verl == 0 else None
        cand = [c for c in range(5) if E is not None and E["aus"][0, c]]
        jobs = [auftrag_soll(0, E["ring"][0, c], E["zm"][0, c], E["bits"][0, c]) for c in cand]
        tb = sw.treffer_bytes(E, 0) if E is not None else []
        nh = len(tb) // 8
        wort, arts, ul = satz_modell(E)
        dlc = (f["sf"] << 24) | (1 << 16) | (ul << 8) | arts
        w0 = (0xA7 << 24) | (10 << 20) | (8 * nh)
        w1 = (f["frame"] << 16) | (f["sf"] << 13) | ((1 if nh else 0) << 8) | ((f["sf"] & 1) << 7) | len(cand)
        w5 = (f["ek"] << 16) | (verl << 4) | f["maske"]
        leer = int(verl == 0 and nh == 0)
        return dict(still=False, form=1, ba=0, verl=verl, jobs=jobs, satz=wort, dlc=dlc, sf=f["sf"], nh=nh, leer=leer,
                    pkt=[w0, w1, w2, w3_, w4, w5] + worte_bytes(tb), kz=len(cand), fertig=True,
                    cnt=[nh, leer, len(cand), 0, 0, 0, 0, 0], block=None, gut=None, evs=0,
                    kart3=int(sum(1 for c in range(5) if E is not None and E["ang"][0, c] and E["art"][0, c] == 3)))
    # Blockart 1 (Systemblock, Paket Typ 11) und 2 (Anfrage, Paket Typ 12): Naht §6.1, §10 Nr. 2, 3
    jobs, byt, gut, block = [], [], 0, None
    if verl == 0:
        R = sw.empfang_block(np.array([f["soft"]], dtype=np.int64), ba)
        jobs = [auftrag_soll(ba, R["ring"][0], R["zm"][0], R["bits"][0])]
        byt = [int(v) for v in R["nutzbytes"][0]]
        gut = int(R["gueltig"][0])
        block = int(R["block"][0])
    w0 = (0xA7 << 24) | (BA_TYP[ba] << 20) | len(byt)
    w1 = (f["frame"] << 16) | (f["sf"] << 13) | (gut << 8) | ((f["sf"] & 1) << 7) | len(jobs)
    w5 = (((f.get("timing", 0) & 0xFFFF) if ba == 2 else f["ek"]) << 16) | (verl << 4)
    aus = verl == 0
    cnt = [0, 0, len(jobs), int(ba == 1 and aus and gut), int(ba == 1 and aus and not gut),
           int(ba == 2 and aus and gut), int(ba == 2 and aus and not gut), int(ba == 2)]
    return dict(still=False, form=ba + 1, ba=ba, verl=verl, jobs=jobs, satz=None, dlc=None, sf=f["sf"], nh=0, leer=0,
                pkt=[w0, w1, w2, w3_, w4, w5] + worte_bytes(byt), kz=len(jobs), fertig=False, cnt=cnt, block=block, gut=gut,
                evs=0)


F_LEN = (26, 43, 65, 86, 97, 130, 173, 195, 216, 260, 292, 325, 346, 390, 433)


def paket_soll(p):
    """Worte eines Pakets des ersten Eingangs (ng_rxq_pack.v Kopf; Naht §7.5)"""
    magic = 0xA7 if p["c"] else 0xA6
    if p["art"] == 1:
        w = [(magic << 24) | (p["type"] << 20) | (p["userid"] << 16) | (p["stufe"] << 12),
             (p["frame"] << 16) | (p["sf"] << 13) | (p["slot"] << 11) | (p["rv"] << 9) | (p["parity"] << 7), 0, 0, 0]
        return w + ([p["w5"]] if p["c"] else [])
    ln = F_LEN[p["stufe"]]
    b = p["bytes"]
    ok = len(b) == ln and fx_crc.crc16(list(b[:ln - 2])) == ((b[ln - 2] << 8) | b[ln - 1])
    w = [(magic << 24) | (p["type"] << 20) | (p["userid"] << 16) | (p["stufe"] << 12) | ln,
         (p["frame"] << 16) | (p["sf"] << 13) | (p["slot"] << 11) | (p["rv"] << 9) | (int(ok) << 8) | (p["parity"] << 7)
         | (p["merker"] << 6) | p["its"],
         p["cfo"] & M32, w3(p["tau"], p["rssi"]), norm_w4(p["pg"], p["pu"])]
    return w + ([p["w5"]] if p["c"] else []) + worte_bytes(b[:ln])


# ---------------------------------------------------------------------------------------------------- Fälle
def schreib_von(soft):
    """Schreibfolge des Demappers {adr13, q6}: Zelle j aufsteigend, je Zelle i = 0, 1 (Softwert e = 2j + i)"""
    return [((i << 10 | j) << 6) | (int(soft[2 * j + i]) & 0x3F) for j in range(len(soft) // 2) for i in range(2)]


def fall_neu(art, soft, maske, ek, assoc, bc, n, rng, fehl=0, ref=None, schreib=None, form=1, timing=0, grp=0, nref=0,
             nutzer=0):
    """Ein Fall des Prüfstands. soft (240 | 720 | 320,) s6 oder None; schreib = Liste {adr13, q6} oder None (dann aus
    soft); form = sr_form (0/1 Steuerbereich, 2 Systemblock, 3 Anfrage), timing = sr_timing (s16)"""
    if ref is not None:
        dth, tau, pg, pu = ref
    else:
        dth, tau = int(rng.integers(0, 1 << 32)), int(rng.integers(-256, 256))
        pg, pu = int(rng.integers(0, 1 << 40)), int(rng.integers(0, 1 << 36))
    if schreib is None and soft is not None:
        schreib = schreib_von(soft)
    return dict(art=art, soft=None if soft is None else [int(v) for v in soft], maske=maske, ek=ek, assoc=assoc, bc=bc,
                fehl=fehl, frame=(0x0100 + 37 * n) & 0xFFFF, sf=n % 8, dth=dth & M32, tau=tau, e=(0x0101 * n + 7) & 0xFFFF,
                pg=pg & M40, pu=pu & M40, schreib=schreib or [], n=n, form=form, timing=timing, grp=grp, nref=nref,
                nutzer=nutzer)


def soft_von(bits):
    return 31 * (1 - 2 * np.asarray(bits, dtype=np.int64))


def wort_bits(nutz, kenn):
    """Steuerwort aus n[19:0] (Format Z, Naht §7.1) und Kennung → 36 Blockbits (b_0 = block[35])"""
    return st.steuerwort(st.bits_von([nutz], 20), np.array([kenn]))


def block_bits(nutz, ba):
    """Systemblock (ba 1, 48 Nutzbit) bzw. Anfrage (ba 2, 26 Nutzbit) als Zahl → Blockbits (1, K) mit Prüfsumme"""
    w = BA_NUTZ[ba]
    nb = np.array([[(int(nutz) >> (w - 1 - i)) & 1 for i in range(w)]], dtype=np.uint8)
    return tv.block_bits(nb, sw.BLOCKART[ba])


NAHT_SB = ((0x5A0129642000, 0x5A0129642000D9B3, "b3 d9 00 20 64 29 01 5a"),
           (0xFFA5FC0FC000, 0xFFA5FC0FC000B796, None))                      # c3_naht.md §15 Nr. 2
NAHT_RA = ((0x2AF37BC, 0x2AF37BCCD, "cd bc 37 af 02"), (0x0000005, 0x00000055A, None))     # §15 Nr. 3
NAHT_G = ((0x42108, 0, 0x4210897EF, "77 82 5f 26 f7 09 ae 9c 62 8e 2c 65 89 0f"),       # c4_naht.md §12 Nr. 1
          (0xB2364, 3, 0xB23647095, "4e 87 61 ca 72 2c 04 f9 fe 50 18 1e 68 01"),
          (0xB2364, 13, 0xB2364709B, "4e 86 65 ce 72 24 74 b9 3e d0 18 1b 6c 09"))
FUENF = (0x61CBE, 0x286A)           # Zusatzfall „5 angenommene Treffer“: Nutzbits des Worts in SE2, ek (Suche im Kopf dort)


def nz(r, maske, stufe, harq, ndi, rvi, f):
    return (r << 19) | (maske << 15) | (stufe << 11) | (harq << 8) | (ndi << 4) | (rvi << 2) | f


def zusatzfaelle(n0, rng):
    """Fälle, die der Vektorsatz nicht hat"""
    EK = 0x2A5C
    aus = []
    n = n0

    def dazu(name, f):
        nonlocal n
        aus.append((name, f))
        n += 1

    def al1(nutz, kenn, betrag):
        return sende_soft(wort_bits(nutz, kenn), 80, betrag)

    # ---- Steuerbereich (Form 1), wie C1/C2 mit T3-Worten
    for fehl, maske in ((1, 7), (2, 3), (3, 7)):                            # verloren: Fenster, Rückstau, Auftrag
        dazu("verloren %d (Maske %d)" % (fehl, maske), fall_neu(1, None, maske, EK, 1, 0, n, rng, fehl=fehl))
    dazu("verloren 5 (KTU, Maske 0)", fall_neu(1, None, 0, EK, 1, 0, n, rng, fehl=5))
    dazu("Wachhund (keine Softwerte)", fall_neu(2, None, 7, EK, 1, 1, n, rng))
    a3 = sende_soft(wort_bits(0x12345, EK), 240)
    dazu("sw_en = 0 (eigenes AL3-Wort): still", fall_neu(3, a3, 7, EK, 1, 0, n, rng))
    dazu("Maske 0 (kein SE gehört)", fall_neu(0, a3, 0, EK, 1, 0, n, rng))
    dazu("sr_form = 0 gilt wie 1 (eigenes AL3-Wort)", fall_neu(0, a3, 7, EK, 1, 0, n, rng, form=0))
    # Sätze: SE0 R = 1 UL-Maske 1010 (ek); SE1 R = 0 Maske 0110 Stufe 15 (ek); SE2 R = 0 Maske 0011 (0xFFFF, bc)
    q = np.concatenate([al1(nz(1, 0b1010, 3, 5, 0, 1, 2), EK, 31), al1(nz(0, 0b0110, 15, 7, 0, 2, 0), EK, 31),
                        al1(nz(0, 0b0011, 9, 6, 3, 3, 1), 0xFFFF, 31)])
    dazu("Sätze: UL-Maske, Stufe 15 teilt nicht zu und sperrt nicht, Rundsendung Schlitz 0 und 1",
         fall_neu(0, q, 7, EK, 1, 1, n, rng))
    # Systemblock gleich danach: Sätze und sw_sf des Steuerbereichs bleiben stehen (Kopf ng_sw_rx.v (E))
    sb1 = sende_soft(block_bits(NAHT_SB[0][0], 1), 720)
    dazu("Systemblock Naht §15 Nr. 2 rauschfrei (block 0x5A0129642000D9B3); Sätze bleiben stehen",
         fall_neu(0, sb1, 5, EK, 1, 0, n, rng, form=2))
    # zwei verschiedene DL-Worte für dieselben Schlitze: das erste gilt; Prozessfolge über die Maske
    q = np.concatenate([al1(nz(0, 0b1101, 4, 6, 15, 0, 0), EK, 31), al1(nz(0, 0b1111, 7, 1, 0, 3, 0), EK, 31),
                        al1(nz(0, 0b0010, 12, 2, 0, 1, 3), 0x5555, 31)])
    dazu("Sätze: erstes Wort gilt, Prozesse 6, –, 7, 0; fremde Kennung", fall_neu(0, q, 7, EK, 1, 0, n, rng))
    # Anfrage gleich danach, mit sr_maske ≠ 0 (wirkt nicht) und rach_timing 14 → W5 0x000E_0000 (Naht §15 Nr. 6)
    ra1 = sende_soft(block_bits(NAHT_RA[0][0], 2), 320, 2)
    dazu("Anfrage Naht §15 Nr. 3 schwach (q = ±2, block 0x2AF37BCCD), rach_timing 14; Sätze bleiben stehen",
         fall_neu(0, ra1, 7, EK, 1, 0, n, rng, form=3, timing=14))
    # Anmeldeantwort 0xFFFE als AL2 (KU), associated 0
    q = np.concatenate([sende_soft(wort_bits(nz(0, 0b0001, 0, 0, 1, 0, 0), 0xFFFE), 160), rng.integers(-31, 32, 80)])
    dazu("Anmeldeantwort 0xFFFE AL2, KU, associated 0", fall_neu(0, q, 3, EK, 0, 0, n, rng))
    # 5 Treffer, 3 angenommen: SE0 eigenes Wort stark (±31), SE1/SE2 je ein anderes AL1-Wort schwach (±3): Kandidat 1, 2
    # treffen ihre Worte, AL2/AL3 werden vom starken SE0 bestimmt und treffen dessen Block noch einmal (Doppeltreffer)
    q = np.concatenate([al1(nz(0, 0b0001, 2, 1, 1, 0, 0), EK, 31), al1(nz(0, 0b0110, 6, 3, 6, 2, 1), EK, 3),
                        al1(nz(1, 0b1000, 1, 0, 0, 0, 0), EK, 3)])
    dazu("5 Treffer (2 Doppeltreffer), AL1 schwach in SE1/SE2", fall_neu(0, q, 7, EK, 1, 0, n, rng))
    # 5 angenommene Treffer (Paket 40 Nutzbytes): SE0/SE1/SE2 je ein Rundsendewort (0xFFFF); AL2 und AL3 dekodieren
    # dann andere Blöcke X, Y; ek = Kennung von X, und das Wort in SE2 ist so gesucht, dass auch Y trifft (C3.9: Suche
    # mit tbv_fest.kette über Zufallsworte, default_rng([7, 0]), Stapel 4 000: Treffer bei Nutzbits 0x61CBE; ek 0x286A)
    q = np.concatenate([al1(nz(0, 0b0001, 3, 1, 1, 0, 0), 0xFFFF, 31), al1(nz(0, 0b0010, 5, 2, 2, 1, 0), 0xFFFF, 31),
                        al1(FUENF[0], 0xFFFF, 31)])
    dazu("5 angenommene Treffer (len 40), Rundsendung + ek", fall_neu(0, q, 7, FUENF[1], 1, 1, n, rng))
    # ---- Systemblock (Form 2) und Anfrage (Form 3)
    for form, fehl in ((2, 1), (2, 2), (2, 3), (2, 5), (3, 1), (3, 2), (3, 3)):
        dazu("Form %d verloren %d (leeres Paket Typ %d)" % (form, fehl, 9 + form),
             fall_neu(1, None, 7, EK, 1, 0, n, rng, fehl=fehl, form=form, timing=-3 if form == 3 else 0))
    dazu("Form 2 Wachhund (keine Softwerte)", fall_neu(2, None, 0, EK, 1, 0, n, rng, form=2))
    dazu("Form 3 Wachhund (keine Softwerte)", fall_neu(2, None, 0, EK, 1, 0, n, rng, form=3, timing=64))
    dazu("sw_en = 0, Form 3 (Anfrage Naht): still", fall_neu(3, sende_soft(block_bits(NAHT_RA[0][0], 2), 320), 0, EK, 1,
                                                             0, n, rng, form=3, timing=5))
    dazu("Systemblock Stille (alle Softwerte 0): Nullblock, Prüfsumme stimmt, crc_ok 0",
         fall_neu(0, np.zeros(720, dtype=np.int64), 0, EK, 1, 0, n, rng, form=2))
    dazu("Anfrage Stille (alle Softwerte 0): Nullblock, crc_ok 0, rach_timing −16",
         fall_neu(0, np.zeros(320, dtype=np.int64), 0, EK, 1, 0, n, rng, form=3, timing=-16))
    dazu("Systemblock zweiter Vektor der Naht (block 0xFFA5FC0FC000B796), schwach (q = ±2)",
         fall_neu(0, sende_soft(block_bits(NAHT_SB[1][0], 1), 720, 2), 0, 0xFFFF, 0, 0, n, rng, form=2))
    dazu("Anfrage zweiter Vektor der Naht (block 0x00000055A), rach_timing +64",
         fall_neu(0, sende_soft(block_bits(NAHT_RA[1][0], 2), 320), 0, EK, 1, 0, n, rng, form=3, timing=64))
    # Prüfsumme falsch: ein Nutzbit des gesendeten Blocks gekippt (Blockbits ohne neue Prüfsumme)
    for ba, nutz in ((1, NAHT_SB[0][0]), (2, NAHT_RA[0][0])):
        bb = block_bits(nutz, ba).copy()
        bb[0, 3] ^= 1
        dazu("%s mit falscher Prüfsumme (ein Nutzbit gekippt): crc_ok 0, Nutzbytes trotzdem" % ("Systemblock" if ba == 1
                                                                                                else "Anfrage"),
             fall_neu(0, sende_soft(bb, BA_E[ba]), 0, EK, 1, 0, n, rng, form=ba + 1, timing=7))
    # Rauschen (Softwerte gleichverteilt): der Block ist beliebig, Paket und Zähler folgen dem Modell
    dazu("Systemblock Rauschen", fall_neu(0, rng.integers(-31, 32, 720), 0, EK, 1, 0, n, rng, form=2))
    dazu("Anfrage Rauschen", fall_neu(0, rng.integers(-31, 32, 320), 0, EK, 1, 0, n, rng, form=3, timing=-1))
    # ---- C4: Kennungsart 3 (Gruppe, Format G) und Paket Typ 9 (Sondierung)
    EKG = 0x1234                                    # NG_UE_ID 0x0135_1234 (Naht §12 Nr. 4): ek 0x1234, assoc, Gruppe 3
    nG = NAHT_G[1][0]
    qg = np.concatenate([al1(nG, 0xFFF3, 31), al1(nz(0, 0b0011, 5, 1, 0, 0, 0), EKG, 31),
                         al1(nz(1, 0b0101, 0, 0, 0, 0, 0), EKG, 31)])
    for name, grp, assoc in (("C4 Gruppe 3 gilt: Wort G in SE0 trifft (Art 3), EK-Wort SE1 teilt 0/1 zu, SE2 UL-Maske", 0x13, 1),
                             ("C4 Gruppe 3, g_gilt 0: Wort G trifft nicht", 0x03, 1),
                             ("C4 Gruppe 4 gilt: Wort G 0xFFF3 trifft nicht", 0x14, 1),
                             ("C4 Gruppe 3 gilt, associated 0: Wort G trifft nicht", 0x13, 0)):
        dazu(name, fall_neu(0, qg, 7, EKG, assoc, 0, n, rng, grp=grp))
    dazu("C4 Gruppe 13 (Wort 0xFFFD als AL3, Naht §12 Nr. 1)",
         fall_neu(0, sende_soft(wort_bits(nG, 0xFFFD), 240), 7, EKG, 1, 1, n, rng, grp=0x1D))
    dazu("C4 Gruppe 0, Wort ohne Befehl 0x42108 als AL1 in SE2 (KT-fremd: Maske 4)",
         fall_neu(0, np.concatenate([rng.integers(-31, 32, 160), al1(NAHT_G[0][0], 0xFFF0, 31)]), 4, EKG, 1, 0, n, rng,
                  grp=0x10))
    dazu("C4 Gruppe 14 gilt (ungültig): Anmeldeantwort 0xFFFE bei associated 1 trifft nicht",
         fall_neu(0, sende_soft(wort_bits(nG, 0xFFFE), 240), 7, EKG, 1, 0, n, rng, grp=0x1E))
    dazu("C4 Gruppe 3 gilt: dasselbe Wort G in SE0 und SE1 (Doppeltreffer), Sätze leer",
         fall_neu(0, np.concatenate([al1(nG, 0xFFF3, 31), al1(nG, 0xFFF3, 31), rng.integers(-31, 32, 80)]), 3, EKG, 1, 0,
                  n, rng, grp=0x13))
    # Paket Typ 9 (Naht §7 Nr. 1, §12 Nr. 5); davor ein Steuerbereich mit Sätzen – sie bleiben stehen
    q = np.concatenate([al1(nz(0, 0b1111, 6, 2, 0, 1, 0), EK, 31), rng.integers(-31, 32, 160)])
    dazu("C4 Steuerbereich mit Sätzen vor den Paketen Typ 9", fall_neu(0, q, 7, EK, 1, 0, n, rng))
    dazu("C4 Typ 9 Nutzer 5 gültig (W5 0x0005_0000), sr_form 1 daneben (Vorrang sr_nref)",
         fall_neu(1, None, 7, EK, 1, 0, n, rng, fehl=0, form=1, nref=1, nutzer=5))
    dazu("C4 Typ 9 Nutzer 5 Fenster verloren (W5 0x0005_0010)",
         fall_neu(1, None, 0, EK, 1, 0, n, rng, fehl=1, form=0, nref=1, nutzer=5))
    dazu("C4 Typ 9 Nutzer 63 Auftrag verfallen, sr_form 2 daneben",
         fall_neu(1, None, 0, EK, 1, 0, n, rng, fehl=3, form=2, nref=1, nutzer=63))
    dazu("C4 Typ 9 Nutzer 0 gültig, sr_form 3 und rach_timing daneben",
         fall_neu(1, None, 0, EK, 1, 0, n, rng, fehl=0, form=3, timing=-7, nref=1, nutzer=0))
    dazu("C4 Typ 9 bei sw_en = 0: still", fall_neu(3, None, 0, EK, 1, 0, n, rng, nref=1, nutzer=9))
    return aus


def vektor_faelle(ordner, rng):
    """Fälle aus dem Vektorsatz: swr_ (Softwerte vorgegeben), sb_, sbfolge_/sSS (Form 1), swb_ (Blockempfang, Softwerte
    vorgegeben), bl_, blfolge_/sSS (Form 2/3 bzw. Form 1). Jeder Fall trägt „vek“ = seinen Ordner (Vergleich in K3)."""
    aus = []
    n = 0
    namen = sorted(os.listdir(ordner))
    wurzeln = [os.path.join(ordner, w) for w in namen if w.startswith(("swr_", "sb_", "swb_", "bl_"))]
    for w in namen:
        if w.startswith(("sbfolge_", "blfolge_")):
            p = os.path.join(ordner, w)
            wurzeln += [os.path.join(p, s) for s in sorted(os.listdir(p)) if s.startswith("s")]
    for wz in wurzeln:
        soft = sv.lies(os.path.join(wz, "soft_e.hex"), 6)
        schreib = sv.lies(os.path.join(wz, "soft_schreib.hex"))
        name = os.path.relpath(wz, ordner)
        ist = lambda d: os.path.exists(os.path.join(wz, d))
        if ist("info_swr.hex"):
            info = sv.lies(os.path.join(wz, "info_swr.hex"), 64)
            f = fall_neu(0, soft, info[0], info[1], info[2], info[3], n, rng, schreib=schreib)
        elif ist("info_sb.hex"):
            info = sv.lies(os.path.join(wz, "info_sb.hex"), 64)
            r_ = dict(zip(sv.REF_FELDER, sv.lies(os.path.join(wz, "ref.hex"), 64)))
            f = fall_neu(0, soft, info[1], info[8], info[9], info[10], n, rng, schreib=schreib,
                         ref=(r_["dtheta"], r_["tau8"], r_["PG"], r_["PU"]))
        elif ist("info_swb.hex"):
            info = sv.lies(os.path.join(wz, "info_swb.hex"), 64)
            f = fall_neu(0, soft, int(rng.integers(0, 8)), int(rng.integers(1, 0xFFF0)), 1, 0, n, rng, schreib=schreib,
                         form=info[0] + 1, timing=int(rng.integers(-16, 65)))
        elif ist("info_bl.hex"):
            info = sv.lies(os.path.join(wz, "info_bl.hex"), 64)
            r_ = dict(zip(sv.REF_FELDER, sv.lies(os.path.join(wz, "ref.hex"), 64)))
            f = fall_neu(0, soft, int(rng.integers(0, 8)), int(rng.integers(1, 0xFFF0)), 1, 0, n, rng, schreib=schreib,
                         ref=(r_["dtheta"], r_["tau8"], r_["PG"], r_["PU"]), form=info[0],
                         timing=int(rng.integers(-16, 65)))
        else:
            continue
        f["vek"] = wz
        aus.append((name, f))
        n += 1
    return aus


def vektor_gleich(f, s):
    """Sollwerte s (erwartung) eines Vektorfalls gegen seine Dateien (Formate: Kopf von ng/sim/schlitz_vektoren.py)"""
    wz = f["vek"]
    p = lambda d: os.path.join(wz, d)
    if s["ba"] == 0:
        ring = sv.lies(p("sw3_ring.hex"))
        soft = sv.lies(p("sw3_soft.hex"))
        aus = sv.lies(p("sw3_aus.hex"))
        kand = sv.lies(p("sw_kand.hex"), 64)
        E = empfang_sw(f["soft"], f["maske"], f["ek"], f["assoc"], f["bc"])
        gut = sv.lies(p("sw_treffer.hex")) == sw.treffer_bytes(E, 0)
        k = 0
        for c in range(5):
            if kand[8 * c] != int(E["aus"][0, c]):
                return False
            if not E["aus"][0, c]:
                continue
            j = s["jobs"][k]
            k += 1
            gut &= ring[108 * c:108 * (c + 1)] == j["ring"] and soft[108 * c:108 * (c + 1)] == j["zm"]
            gut &= aus[36 * c:36 * (c + 1)] == j["aus"] and (kand[8 * c + 3] & ((1 << 36) - 1)) == int(E["block"][0, c])
        return bool(gut and k == len(s["jobs"]))
    erg = [int(v) & ((1 << 64) - 1) for v in sv.lies(p("swb_erg.hex"))]
    j = s["jobs"][0]
    return (erg[0] == s["ba"] and erg[1] == j["K"] and erg[6] == s["gut"] and erg[8] == s["block"]
            and sv.lies(p("swb_ring.hex")) == j["ring"] and sv.lies(p("swb_soft.hex")) == j["zm"]
            and sv.lies(p("swb_aus.hex")) == j["aus"]
            and worte_bytes(sv.lies(p("swb_bytes.hex"))) == s["pkt"][6:])


def stoer_schreib(f, rng):
    """Modus 1: Softwerte nicht gehörter SE mit Zufall überschreiben (ng_rx_slot darf dort Beliebiges liefern, Naht §4);
    nur beim Steuerbereich – bei Form 2/3 zählen alle Softwerte"""
    if f.get("form", 1) > 1:
        return f["schreib"]
    aus = []
    for w in f["schreib"]:
        j = (w >> 6) & 0x3FF
        if not (f["maske"] >> (j // 40)) & 1:
            w = (w & ~0x3F) | int(rng.integers(0, 64))
        aus.append(w)
    return aus


def lauf_dateien(ordner, faelle, packs, modus, seed):
    os.makedirs(ordner, exist_ok=True)
    rng = np.random.default_rng([5150, seed])
    worte = []
    for n, (_, f) in enumerate(faelle):
        schreib = stoer_schreib(f, rng) if modus == 1 else f["schreib"]
        if f["art"] in (1, 2):
            schreib = []
        vor = 50 if modus == 0 else int(rng.integers(0, 400))
        abst = 30 if modus == 0 else int(rng.integers(0, 200))
        kopf = [f["art"], f["ek"] | (f["assoc"] << 16) | (f["bc"] << 17) | (f.get("grp", 0) << 20), f["fehl"], f["frame"],
                f["sf"], f["maske"], f["dth"], f["tau"] & 0x1FF, f["e"], f["pg"], f["pu"], len(schreib), n, vor, abst,
                ((f.get("timing", 0) & 0xFFFF) << 16) | (f.get("nutzer", 0) << 9) | (f.get("nref", 0) << 8)
                | f.get("form", 1)]
        assert len(schreib) <= RW - 16
        worte += kopf + schreib + [0] * (RW - 16 - len(schreib))
    open(os.path.join(ordner, "faelle.hex"), "w").write(hex64(worte))
    worte = []
    for p in packs:
        kopf = [p["art"], p["c"], p["type"], p["userid"], p["stufe"], p["frame"], p["sf"], p["slot"], p["rv"],
                p["parity"], p["cfo"], p["tau"] & 0x1FF, p["rssi"], p["pg"], p["pu"], p["w5"], len(p["bytes"]), p["its"],
                p["merker"], (20 if modus == 0 else int(rng.integers(0, 60000)))] + [0] * 12
        worte += kopf + list(p["bytes"]) + [0] * (PW - 32 - len(p["bytes"]))
    open(os.path.join(ordner, "pack.hex"), "w").write(hex64(worte or [0]))


def pack_saetze(rng):
    """Pakete des ersten Eingangs: Daten 0xA6 (M2), Daten 0xA7 mit W5, Prüfsumme falsch, verlorener Schlitz, große Summen"""
    def daten(stufe, gut):
        ln = F_LEN[stufe]
        b = [int(v) for v in rng.integers(0, 256, ln - 2)]
        c = fx_crc.crc16(b)
        b += [c >> 8, c & 255]
        if not gut:
            b[3] ^= 0x40
        return b
    aus = []
    aus.append(dict(art=0, c=0, type=0, userid=3, stufe=0, frame=0x1234, sf=5, slot=2, rv=1, parity=1, cfo=0xDEADBEEF,
                    tau=-5, rssi=0x0ABC, pg=0x12_3456_7890, pu=0x00_0001_2345, w5=0, its=7, merker=1, bytes=daten(0, True)))
    aus.append(dict(art=0, c=1, type=1, userid=1, stufe=2, frame=0xFFFF, sf=3, slot=1, rv=3, parity=1, cfo=0x01020304,
                    tau=100, rssi=0xFFFF, pg=0xFF_FFFF_FFFF, pu=0x80_0000_0000, w5=0xA5A5_1234, its=20, merker=0,
                    bytes=daten(2, False)))
    aus.append(dict(art=1, c=1, type=4, userid=5, stufe=9, frame=0x0042, sf=6, slot=3, rv=2, parity=0, cfo=0x77777777,
                    tau=-256, rssi=0x1111, pg=0x1234, pu=0x10, w5=(0x0025 << 16) | (5 << 13) | (1 << 12) | (3 << 4),
                    its=3, merker=1, bytes=[]))
    aus.append(dict(art=0, c=1, type=4, userid=9, stufe=14, frame=0x0F0F, sf=0, slot=0, rv=0, parity=0, cfo=0x80000000,
                    tau=255, rssi=0x8001, pg=0x00_0000_FFFF, pu=0x00_0000_0001, w5=(0x0009 << 16) | (1 << 12), its=1,
                    merker=0, bytes=daten(14, True)))
    aus.append(dict(art=1, c=1, type=0, userid=0, stufe=0, frame=0x7FFF, sf=7, slot=0, rv=0, parity=1, cfo=0,
                    tau=0, rssi=0, pg=0, pu=0, w5=(0x2A5C << 16) | (2 << 13) | (1 << 12) | (4 << 4), its=0, merker=0,
                    bytes=[]))
    return aus


# ---------------------------------------------------------------------------------------------------- Mitschrift
def lies_aus(pfad):
    d = dict(J={}, E={}, RS={}, ZM={}, SQ={}, SB={}, VB={}, FERTIG={}, DLC={}, PKT=[], T={}, CNT={}, SATZ={}, STILL={},
             PROT=[], WD=[], EVS={})
    for z in open(pfad, errors="replace"):
        t = z.split()
        if not t:
            continue
        try:
            if t[0] == "J":
                d["J"].setdefault(int(t[1]), []).append((int(t[2]), int(t[3]), int(t[4]), int(t[5])))
            elif t[0] == "E":
                d["E"][(int(t[1]), int(t[2]))] = int(t[3])
            elif t[0] in ("RS", "ZM"):
                d[t[0]][(int(t[1]), int(t[2]))] = (int(t[3]), list(bytes.fromhex(t[4])) if len(t) > 4 else [])
            elif t[0] in ("SQ", "SB", "VB"):
                d[t[0]][(int(t[1]), int(t[2]))] = list(bytes.fromhex(t[3])) if len(t) > 3 else []
            elif t[0] == "FERTIG":
                d["FERTIG"].setdefault(int(t[1]), []).append((int(t[2]), int(t[3]), int(t[4], 16)))
            elif t[0] == "DLC":
                d["DLC"].setdefault(int(t[1]), []).append((int(t[2]), int(t[3], 16)))
            elif t[0] == "PKT":
                d["PKT"].append((int(t[1]), [int(x, 16) for x in t[3:]]))
            elif t[0] == "T":
                d["T"][int(t[1])] = [int(x) for x in t[2:10]]
            elif t[0] == "CNT":
                d["CNT"][int(t[1])] = [int(x) for x in t[2:10]]
            elif t[0] == "SATZ":
                d["SATZ"][int(t[1])] = (int(t[2]), int(t[3], 16))
            elif t[0] == "EVS":                                 # C4
                d["EVS"][int(t[1])] = (int(t[2]), int(t[3]))
            elif t[0] == "STILL":
                d["STILL"][int(t[1])] = int(t[2])
            elif t[0] == "PROT":
                d["PROT"].append(z.strip())
            elif t[0] == "WD":
                d["WD"].append(" ".join(t[1:]))
        except (ValueError, IndexError):
            d["PROT"].append("Zeile nicht lesbar: " + z.strip()[:80])
    return d


ARTEN = (("auftrag", "Aufträge an ng_tbv je Fall = lesbare Kandidaten bzw. einer je Block, tv_job_k = 36/64/34"),
         ("ring", "Ringsumme S[r] aller L Ringplätze je Auftrag = sw3_ring/swb_ring (T2)"),
         ("soft", "Softbit-Wort {z, m} aller L Ringplätze je Auftrag = sw3_soft/swb_soft (T3, TV E3)"),
         ("anf", "Anforderungen von ng_tbv: je Schritt Strom 0, 1, 2 mit k = t mod K, 12·K je Auftrag"),
         ("sb", "Softbit-Antworten je Auftrag = {z, m}[sw_perm3[{Blockart, k}] + K·Strom] (T4)"),
         ("aus", "Ausgabepulse von ng_tbv je Auftrag = sw3_aus/swb_aus"),
         ("fertig", "sw_fertig genau einmal je Steuerbereich, vor dem Paket, mit sw_sf und Schlitzsätzen; nie bei Form 2/3"),
         ("paket", "Paket Typ 10/11/12 Wort für Wort (Kopf W0–W5, Treffer bzw. Nutzbytes, crc_ok, verloren, rach_timing)"),
         ("dlc", "ue_dlctrl genau einmal je Steuerbereich, nach dem Paket, Wert alte Form; nie bei Form 2/3"),
         ("zaehler", "Zählerpulse Treffer, leer, cnt_sb_ok/_bad, cnt_ra_ok/_bad; ev_ra je Paket Typ 12 nach dem Paket"),
         ("satz", "sw_sf und sw_satz am Ende des Falls: Form 2/3 lassen die Sätze des Steuerbereichs stehen"),
         ("still", "sw_en = 0: keine Ausgabe, kein Auftrag, nicht beschäftigt"),
         ("pack", "Pakete des ersten Eingangs (0xA6, 0xA7 mit W5, len 0 verloren)"),
         ("sond", "C4: ev_sond genau einmal je Paket Typ 9 (nach dem Paket), sonst nie"))


def ist_k(w):
    return (w[0] >> 24) == 0xA7 and ((w[0] >> 20) & 15) in BA_TYP + (PT_SOND,)      # C4: + Typ 9


def vergleiche(faelle, soll, packs, d):
    """→ dict art → [Prüfungen, Fehler, erster Fall]"""
    erg = {k: [0, 0, None] for k, _ in ARTEN}

    def zaehle(k, ok, wo):
        e = erg[k]
        e[0] += 1
        if not ok:
            e[1] += 1
            if e[2] is None:
                e[2] = wo
    kpkt = [p for p in d["PKT"] if ist_k(p[1])]
    andere = [p for p in d["PKT"] if not ist_k(p[1])]
    it = 0
    satz_letzt = (0, SATZ_LEER)                                 # sw_sf, sw_satz nach rst
    for n, ((name, f), s) in enumerate(zip(faelle, soll)):
        wo = "%d %s" % (n, name)
        if s["still"]:
            zaehle("still", d["STILL"].get(n) == 0 and n not in d["J"] and n not in d["FERTIG"] and n not in d["DLC"], wo)
            continue
        ba = s["ba"]
        jobs = d["J"].get(n, [])
        zaehle("auftrag", len(jobs) == len(s["jobs"]) and all(j[3] == BA_K[ba] for j in jobs), wo)
        for k, j in enumerate(s["jobs"]):
            wk = wo + " Auftrag %d" % k
            L = BA_L[ba]
            zaehle("ring", d["RS"].get((n, k)) == (L, j["ring"]), wk)
            zaehle("soft", d["ZM"].get((n, k)) == (L, j["zm"]), wk)
            zaehle("anf", d["SQ"].get((n, k)) == [(i << 6) | kk for i, kk in sb_folge(ba)], wk)
            zaehle("sb", d["SB"].get((n, k)) == j["sb"], wk)
            zaehle("aus", d["VB"].get((n, k)) == j["aus"], wk)
        fe = d["FERTIG"].get(n, [])
        pk = kpkt[it] if it < len(kpkt) else None
        it += 1
        t = d["T"].get(n, [0] * 8)
        if s["fertig"]:
            zaehle("fertig", len(fe) == 1 and fe[0][1] == s["sf"] and fe[0][2] == s["satz"] and pk is not None
                   and fe[0][0] < pk[0], wo)
            satz_letzt = (s["sf"], s["satz"])
        else:
            zaehle("fertig", len(fe) == 0, wo)
        zaehle("paket", pk is not None and pk[1] == s["pkt"], wo)
        dl = d["DLC"].get(n, [])
        if s["dlc"] is not None:
            zaehle("dlc", len(dl) == 1 and dl[0][1] == s["dlc"] and pk is not None and dl[0][0] > pk[0], wo)
        else:
            zaehle("dlc", len(dl) == 0, wo)
        cnt = d["CNT"].get(n)
        zaehle("zaehler", cnt is not None and cnt == s["cnt"] and (s["cnt"][7] == 0 or (pk is not None and t[7] > pk[0])),
               wo)
        zaehle("satz", d["SATZ"].get(n) == satz_letzt, wo)
        ev = d["EVS"].get(n, (0, 0))
        zaehle("sond", ev[0] == s["evs"] and (s["evs"] == 0 or (pk is not None and ev[1] > pk[0])), wo)
    zaehle("paket", it == len(kpkt), "Zahl der Pakete Typ 10/11/12: %d, Fälle %d" % (len(kpkt), it))
    for i, p in enumerate(packs):
        zaehle("pack", i < len(andere) and andere[i][1] == paket_soll(p), "Satz %d" % i)
    zaehle("pack", len(andere) == len(packs), "Zahl der Pakete des ersten Eingangs %d, Soll %d" % (len(andere), len(packs)))
    return erg


def soll_mitschrift(faelle, soll, packs, pfad):
    """Mitschrift, wie ein fehlerfreier Prüfling sie schreibt (für --trocken)"""
    z = []
    t = 1000
    satz = (0, SATZ_LEER)
    for n, ((_, f), s) in enumerate(zip(faelle, soll)):
        if s["still"]:
            z.append("STILL %d 0" % n)
            continue
        ba = s["ba"]
        for k, j in enumerate(s["jobs"]):
            z.append("J %d %d %d %d %d" % (n, k, t, t, j["K"]))
            z.append("RS %d %d %d %s" % (n, k, BA_L[ba], bytes(j["ring"]).hex()))
            z.append("ZM %d %d %d %s" % (n, k, BA_L[ba], bytes(j["zm"]).hex()))
            z.append("E %d %d %d" % (n, k, t + GEZAEHLT["dek"][ba]))
            z.append("SQ %d %d %s" % (n, k, bytes((i << 6) | kk for i, kk in sb_folge(ba)).hex()))
            z.append("SB %d %d %s" % (n, k, bytes(j["sb"]).hex()))
            z.append("VB %d %d %s" % (n, k, bytes(j["aus"]).hex()))
            t += 1400
        if s["fertig"]:
            z.append("FERTIG %d %d %d %031x" % (n, t, s["sf"], s["satz"]))
            satz = (s["sf"], s["satz"])
        t += 20
        z.append("PKT %d %d %s" % (t, len(s["pkt"]), " ".join("%08x" % w for w in s["pkt"])))
        if s["dlc"] is not None:
            z.append("DLC %d %d %08x" % (n, t + 3, s["dlc"]))
        z.append("T %d 0 0 0 0 0 %d %d %d" % (n, t - 15, t, t + 3 if s["cnt"][7] else 0))
        z.append("CNT %d %s" % (n, " ".join(str(v) for v in s["cnt"])))
        z.append("SATZ %d %d %031x" % (n, satz[0], satz[1]))
        z.append("EVS %d %d %d" % (n, s["evs"], t + 3 if s["evs"] else 0))
        t += 100
    for p in packs:
        w = paket_soll(p)
        z.append("PKT %d %d %s" % (t, len(w), " ".join("%08x" % x for x in w)))
        t += 50
    open(pfad, "w").write("\n".join(z) + "\n")


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    """Lint (verilator --lint-only -Wall -y ng/rtl -y fpga_ng/rtl --top-module m): Exit 0, keine Ausgabe"""
    for m in ("ng_sw_rx", "ng_rxq_pack", "ng_rx_ctl", "ng_tbv"):
        rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "-y", RTL, "-y", os.path.join(FN, "rtl"),
                           "--top-module", m, os.path.join(RTL, m + ".v")], os.path.join(LOG, "lint_%s.log" % m))
        zeilen = [z for z in aus.splitlines() if z.strip()]
        merke("K1", "lint %s (verilator -Wall)" % m, rc == 0 and not zeilen,
              "rc=%d, %d Zeilen Ausgabe" % (rc, len(zeilen)))


def tafel_pruefungen():
    """K2 ohne fremde Programme: → Liste (Name, ok, Wert); auch in --trocken"""
    aus = []
    perm = lies_rom(PERM)
    soll = [0] * 256
    for ba in range(3):
        for k in range(BA_K[ba]):
            soll[(ba << 6) | k] = int(sw.SW_PERM3[ba][k])
    summen = []
    for ba in range(3):
        K = BA_K[ba]
        summen.append(sum((perm[(ba << 6) | (c % K)] + K * (c // K)) * (c + 1) for c in range(3 * K)) % 65521)
    aus.append(("sw_perm3.hex = steuer_fest.SW_PERM3 = Naht §10 Nr. 5, übrige Worte 0, Prüfsummen §15 Nr. 4",
                perm == soll and all(tuple(int(v) for v in sw.SW_PERM3[ba]) == sw.NAHT_PERM3[ba] for ba in range(3))
                and summen == [15759, 6621, 16758], "%d Worte, Prüfsummen %s" % (len(perm), summen)))
    try:
        gleich = open(PERM_T2, "rb").read() == open(PERM_T2_C2, "rb").read()
    except OSError:
        gleich = False
    aus.append(("sw_perm.hex (T2) bytegleich zum Stand C2 (ng/stand/c2_rtl/rom)", gleich, ""))
    txt = open(SW_RX, encoding="utf-8").read()
    base = {int(c): int(v) for c, v in re.findall(r"3'd(\d):\s+f_base = 8'd(\d+);", txt)}
    ende = {int(c): int(v) for c, v in re.findall(r"3'd(\d):\s+f_ende = 8'd(\d+);", txt)}
    db = re.search(r"default: f_base = 8'd(\d+);", txt)
    de = re.search(r"default: f_ende = 8'd(\d+);", txt)
    gut = db is not None and de is not None
    for c, (s0, n) in enumerate(sw.KAND):
        gut &= base.get(c, int(db.group(1)) if db else -1) == 80 * s0
        gut &= ende.get(c, int(de.group(1)) if de else -1) == 80 * (s0 + n)
    aus.append(("Kandidatentafel in ng_sw_rx.v (80·s0, 80·(s0 + n)) = steuer_fest.KAND", gut, str(sw.KAND)))

    def drei(name, breite):
        m = re.search(r"wire \[\d+:0\]\s+%s\s+= \(art_r == BA_SB\) \? %d'd(\d+)\s*: \(\(art_r == BA_RA\) \? %d'd(\d+)\s*: "
                      r"%d'd(\d+)\);" % (name, breite, breite, breite), txt)
        return None if m is None else (int(m.group(3)), int(m.group(1)), int(m.group(2)))       # Blockart 0, 1, 2
    kk, km1, ll, lm1, nzz = drei("k_w", 7), drei("km1_w", 6), drei("l_w", 8), drei("lm1_w", 8), drei("nz_w", 6)
    gut = (kk == BA_K and km1 == tuple(k - 1 for k in BA_K) and ll == BA_L and lm1 == tuple(v - 1 for v in BA_L)
           and nzz == BA_NUTZ and BA_K == tuple(tv.ARTEN[a] for a in sw.BLOCKART)
           and BA_L == tuple(tv.ring_l(a) for a in sw.BLOCKART) and BA_NUTZ == tuple(tv.NUTZ[a] for a in sw.BLOCKART)
           and "E_SB   = 10'd720;" in txt and "E_RA   = 10'd320;" in txt and sw.E_BLOCK == {1: 720, 2: 320}
           and "POLY   = 16'h1021;" in txt and "POLY8  = 8'h9B;" in txt and st.CRC16 == 0x1021 and st.CRC8 == 0x9B)
    aus.append(("Konstanten je Blockart in ng_sw_rx.v (K, K − 1, L, L − 1, Nutzbit, E, Polynome) = Modell", gut,
                "K %s, L %s, Nutzbit %s" % (kk, ll, nzz)))
    S = np.arange(-124, 125)
    m = np.minimum((3 * np.abs(S) + 4) >> 3, 12)
    gut = bool(((((S < 0).astype(np.int64) << 4) | m) == sw.zm_wort(S)).all()) and tv.VORGABE.vm == 12
    gut &= "tE_r <= p3_w + 9'd4;" in txt and "M_MAX  = 4'd12;" in txt and "{1'b0, aD_r} + {aD_r, 1'b0}" in txt \
        and "wire [5:0]  mr_w     = tE_r[8:3];" in txt
    gut &= [int(v) for v in np.abs(tv.softbits(np.arange(9)))] == [0, 0, 1, 1, 2, 2, 2, 3, 3] and \
        int(tv.softbits(np.array([30]))[0]) == 11 and int(tv.softbits(np.array([31]))[0]) == 12
    aus.append(("Softbit {z, m}: z = (S < 0), m = min((3·|S| + 4) >> 3, 12) in ng_sw_rx.v = steuer_fest.zm_wort "
                "(Naht §15 Nr. 8)", gut, ""))
    # Rechenbeispiele der Naht §15 Nr. 1–3, 9 im Modell (Blöcke, Ringe, Nutzbytes, Nullblock)
    gut = True
    for n_, k_, blk, ring in ((0x8A153, 0x1234, 0x8A153FF4C, "a9 52 de f8 37 1b ee cc 1c 61 7a 89 69 03"),
                              (0x48C24, 0xFFFE, 0x48C24192D, "ad 09 f4 75 0c 00 29 b7 6c c7 a3 1d 8b 09"),
                              (0x3CA70, 0x1234, 0x3CA70CC6C, "85 4a 38 55 a5 90 7f c7 3e b7 1d 65 c9 0b")):
        w = wort_bits(n_, k_)
        gut &= tv.zahl(w[0]) == blk and " ".join("%02x" % v for v in tv.ring_bytes(tv.kodiere_ring(w, "SW"))[0]) == ring
        E = empfang_sw(sende_soft(w, 240), 7, k_, 1 if k_ != 0xFFFE else 0, 0)
        gut &= int(E["block"][0, 0]) == blk and bool(E["ang"][0, 0]) and int(E["ang"][0].sum()) == 1
    for ba, liste in ((1, NAHT_SB), (2, NAHT_RA)):
        for nutz, blk, byt in liste:
            bb = block_bits(nutz, ba)
            R = sw.empfang_block(sende_soft(bb, BA_E[ba], 31 if ba == 1 else 2)[None, :], ba)
            gut &= tv.zahl(bb[0]) == blk and int(R["block"][0]) == blk and bool(R["gueltig"][0])
            if byt is not None:
                gut &= " ".join("%02x" % int(v) for v in R["nutzbytes"][0]) == byt
        R = sw.empfang_block(np.zeros((1, BA_E[ba]), dtype=np.int64), ba)
        gut &= int(R["block"][0]) == 0 and bool(R["crc_ok"][0]) and not bool(R["gueltig"][0])
    aus.append(("Naht §15 Nr. 1–3, 9 im Modell: Blöcke, Ringe, Nutzbytes Typ 11/12; Nullblock besteht die Prüfsumme und "
                "ist ungültig", gut, ""))
    # C4: Format G (c4_naht.md §12 Nr. 1): Block, Ring; rauschfrei empfangen trifft das Wort nur als Kennungsart 3
    gut, txt = True, []
    for n_, g_, blk, ring in NAHT_G:
        w = wort_bits(n_, 0xFFF0 + g_)
        r_ = " ".join("%02x" % v for v in tv.ring_bytes(tv.kodiere_ring(w, "SW"))[0])
        gut &= tv.zahl(w[0]) == blk and r_ == ring
        E = empfang_sw(sende_soft(w, 240), 7, 0x1234, 1, 0, 0x10 | g_)
        gut &= int(E["block"][0, 0]) == blk and bool(E["ang"][0, 0]) and int(E["art"][0, 0]) == 3
        E = empfang_sw(sende_soft(w, 240), 7, 0x1234, 1, 0, g_)                # g_gilt = 0
        gut &= not bool(E["treffer"][0].any())
        txt.append("%04X %09X" % (0xFFF0 + g_, blk))
    aus.append(("C4 Naht §12 Nr. 1: Format G – Block und Ring (108 bit) der drei Vektoren; Treffer Kennungsart 3 nur mit "
                "g_gilt", gut, ", ".join(txt)))
    gut = (0xA7 << 24) | (PT_SOND << 20) == 0xA7900000 and (5 << 16) == 0x00050000 and ((5 << 16) | (1 << 4)) == 0x00050010
    aus.append(("C4 Naht §12 Nr. 5: Paket Typ 9 W0 0xA7900000, W5 Nutzer 5 gültig 0x0005_0000, Fenster verloren "
                "0x0005_0010 (Formel des Prüfstands)", gut, ""))
    for name, liste in (("K7", MUTANTEN),):
        fehl = []
        for nm, datei, alt, neu in liste:
            c = open(datei, encoding="utf-8").read().count(alt)
            if c != 1 or alt == neu:
                fehl.append("%s (%d)" % (nm, c))
        aus.append(("Mutanten-Anker %s je genau einmal in ihrer Datei (%d Mutanten)" % (name, len(liste)), not fehl,
                    ", ".join(fehl[:6])))
    return aus


def k2_tafeln():
    for name, ok, wert in tafel_pruefungen():
        merke("K2", name, ok, wert)
    rc, _, _ = lauf(["python3", os.path.join(RTL, "gen", "steuer_rom.py"), "--pruefe"], os.path.join(LOG, "rom_pruefe.log"))
    merke("K2", "ng/rtl/gen/steuer_rom.py --pruefe", rc == 0, "rc=%d" % rc)


# ---------------------------------------------------------------------------------------------------- K3
def k3_faelle():
    ordner = VEK_C3
    if not os.path.isdir(VEK_C3):                              # kein fertiger Satz: neu erzeugen (beide Teile)
        shutil.rmtree(VEK, ignore_errors=True)
        ordner = VEK
        for teil in (["--steuer", "--t3"], ["--block"]):
            rc, _, sek = lauf(["python3", os.path.join(NG, "sim", "schlitz_vektoren.py"), VEK] + teil + ["--start", "1"],
                              os.path.join(LOG, "vektoren%s.log" % teil[0]), timeout=480)
            merke("K3", "Vektorsatz schlitz_vektoren.py %s --start 1 (ng/tb/sw_rx/vek_c3 fehlt)" % " ".join(teil), rc == 0,
                  "rc=%d, %.0f s" % (rc, sek))
    rc2, aus2, sek2 = lauf(["python3", os.path.join(NG, "sim", "schlitz_vektoren.py"), "--pruefe", ordner],
                           os.path.join(LOG, "vektoren_pruefe.log"), timeout=480)
    merke("K3", "schlitz_vektoren.py --pruefe %s (alle Fälle aus ihren Dateien neu gerechnet)"
          % os.path.relpath(ordner, HERE), rc2 == 0 and "ABWEICHUNG" not in aus2, "rc=%d, %.0f s" % (rc2, sek2))
    return faelle_bauen(ordner)


def faelle_bauen(ordner, nur=None):
    """Fälle aus dem Vektorsatz und Zusatzfälle; prüft (K3) Zahl und Sollwerte = Vektordateien. nur: Auswahl (--trocken)"""
    rng = np.random.default_rng([4711, 3])
    faelle = vektor_faelle(ordner, rng) if os.path.isdir(ordner) else []
    if nur is not None:
        faelle = [x for i, x in enumerate(faelle) if nur(i, x[0])]
    faelle += zusatzfaelle(len(faelle), rng)
    for n, (_, f) in enumerate(faelle):
        f["n"] = n
    zahl = {p: sum(1 for nm, f in faelle if "vek" in f and nm.startswith(p)) for p in ("swr_", "sb", "swb_", "bl")}
    nz_ = sum(1 for _, f in faelle if "vek" not in f)
    merke("K3", "Fälle gebaut (≤ %d)" % MAXF, len(faelle) <= MAXF and (nur is not None or all(zahl.values())),
          "%d Fälle: %d swr, %d sb/sbfolge, %d swb, %d bl/blfolge, %d Zusatz" % (len(faelle), zahl["swr_"], zahl["sb"],
                                                                               zahl["swb_"], zahl["bl"], nz_))
    soll = [erwartung(f) for _, f in faelle]
    ab = [nm for (nm, f), s in zip(faelle, soll) if "vek" in f and not vektor_gleich(f, s)]
    merke("K3", "Sollwerte der Vektorfälle = ihre Dateien (sw3_ring, sw3_soft, sw3_aus, sw_treffer, swb_*)", not ab,
          "%d Fälle, %d abweichend%s" % (sum(1 for _, f in faelle if "vek" in f), len(ab), (": " + ab[0]) if ab else ""))
    # C4: Zusatzfälle Gruppe und Typ 9 so, wie sie gemeint sind (Treffer der Art 3 nur im ersten und den positiven Fällen)
    k3 = {nm: s.get("kart3", 0) for (nm, f), s in zip(faelle, soll) if nm.startswith("C4 Gruppe")}
    t9 = [s for (nm, f), s in zip(faelle, soll) if f.get("nref") and not s["still"]]
    merke("K3", "C4 Zusatzfälle: Kennungsart 3 trifft nur mit passender Gruppe ∧ g_gilt ∧ associated (Gruppe 14 nie); "
          "Typ 9 mit W5 der Naht §12 Nr. 5",
          [k3.get(nm) for nm in sorted(k3)] == [1, 1, 0, 0, 1, 1, 0, 0] and len(t9) == 4
          and t9[0]["pkt"][0] == 0xA7900000 and t9[0]["pkt"][5] == 0x00050000 and t9[1]["pkt"][5] == 0x00050010,
          "Treffer Art 3 je Fall: %s; %d Pakete Typ 9" % (", ".join("%s=%d" % (nm[3:22], v) for nm, v in sorted(k3.items())),
                                                          len(t9)))
    nb = [s for s in soll if not s["still"] and s["ba"] in (1, 2) and s["verl"] == 0]
    merke("K3", "Abdeckung: Block aus lauter Nullen (crc_ok 0), Prüfsumme falsch, gültig je Blockart; 5 angenommene "
          "Treffer; Sätze vor Form 2/3",
          all(any(s["ba"] == ba and s["block"] == 0 and not s["gut"] for s in nb)
              and any(s["ba"] == ba and s["block"] != 0 and not s["gut"] for s in nb)
              and any(s["ba"] == ba and s["gut"] for s in nb) for ba in (1, 2))
          and any(not s["still"] and s["nh"] == 5 for s in soll)
          and any(not a["still"] and a["ba"] == 0 and a["satz"] not in (None, SATZ_LEER) and not b["still"]
                  and b["ba"] > 0 for a, b in zip(soll, soll[1:])),
          "Blöcke %d gültig, %d Nullblock, %d sonst ungültig" % (sum(1 for s in nb if s["gut"]),
                                                               sum(1 for s in nb if s["block"] == 0),
                                                               sum(1 for s in nb if s["block"] != 0 and not s["gut"])))
    return faelle


# ---------------------------------------------------------------------------------------------------- K4 – K6
LAEUFE = [("real", 0, 1), ("stoer", 1, 2)]


def bau(mdir, log, quellen=None, jobs=JOBS):
    """Verilator-Bau tb_sw_rx. quellen: {SW_RX: Datei, PACK: Datei} (Mutanten)"""
    q = quellen or {}
    os.makedirs(mdir, exist_ok=True)
    dateien = [TB, q.get(SW_RX, SW_RX), q.get(PACK, PACK), q.get(TBV, TBV)]
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                         "-j", str(jobs), "--Mdir", mdir, "--top-module", "tb_sw_rx", "-o", "tb",
                         "-y", os.path.join(FN, "rtl"),
                         '-GPERM_FILE="%s"' % PERM, "-GWACHE_W=%d" % WACHE_W, "-GMAXF=%d" % MAXF, "-GRW=%d" % RW]
                        + dateien, log, timeout=480)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def sim(exe, ordner, nf, np_, modus, seed):
    p = lambda x: os.path.join(ordner, x)
    args = ["+faelle=" + p("faelle.hex"), "+pack=" + p("pack.hex"), "+aus=" + p("aus.txt"), "+sum=" + p("sim.sum"),
            "+nf=%d" % nf, "+np=%d" % np_, "+modus=%d" % modus, "+seed=%d" % seed]
    rc, _, sek = lauf([exe] + args, p("sim.log"), timeout=240)
    try:
        summe = open(p("sim.sum")).read().strip()
    except OSError:
        summe = ""
    return rc, summe, sek


def lauf_einer(exe, wurzel, name, modus, seed, faelle, packs):
    """ein Lauf: Dateien schreiben, simulieren → (rc, Summenzeile, Sekunden, Mitschrift oder None)"""
    ordner = os.path.join(wurzel, name)
    lauf_dateien(ordner, faelle, packs, modus, seed)
    rc, summe, sek = sim(exe, ordner, len(faelle), len(packs), modus, seed)
    try:
        d = lies_aus(os.path.join(ordner, "aus.txt"))
    except OSError:
        d = None
    return rc, summe, sek, d


def zeiten(faelle, d):
    """Takte aus einer Mitschrift → dict: zeilen, k0 (max sw_ende → sw_fertig bei K0), dek {Blockart: (min, max, n)},
    blk {Blockart: (max sw_ende → k_req, max sw_ende → letztes Paketwort, n)}, wach {Form: Takte}"""
    je, kand, dek, blk, wach = {}, {}, {}, {}, {}
    for n, (name, f) in enumerate(faelle):
        t = d["T"].get(n)
        if not t:
            continue
        t_mess, t_w0, t_ende, t_fertig, _, t_kreq, t_kpkt, _ = t
        form = max(f.get("form", 1), 1)
        if f["art"] == 2:
            wach[form] = (t_fertig if form == 1 else t_kreq) - t_mess
        if f["art"] != 0 or not t_ende:
            continue
        jobs = d["J"].get(n, [])
        for k, (_, t_acc, t_req, K) in enumerate(jobs):
            t_e = d["E"].get((n, k))
            if t_e is not None and K in BA_K:
                o = dek.get(BA_K.index(K), (t_e - t_acc, t_e - t_acc, 0))
                dek[BA_K.index(K)] = (min(o[0], t_e - t_acc), max(o[1], t_e - t_acc), o[2] + 1)
        if form > 1:
            o = blk.get(form - 1, (0, 0, 0))
            blk[form - 1] = (max(o[0], t_kreq - t_ende), max(o[1], t_kpkt - t_ende), o[2] + 1)
            continue
        kl = {7: "K0", 3: "KU", 4: "KT"}.get(f["maske"], "Maske %d" % f["maske"])
        a, b = t_fertig - t_ende, t_fertig - t_w0
        o = je.get(kl, (a, a, b, 0))
        je[kl] = (min(o[0], a), max(o[1], a), max(o[2], b), o[3] + 1)
        # je Kandidat: vor = Wahl + Summen (+ CRC/Vergleich des vorigen), warte = Anforderung → Annahme, dek = Dekoder
        vor_ende = t_ende
        for k, (_, t_acc, t_req, _) in enumerate(jobs):
            t_e = d["E"].get((n, k))
            if t_e is None:
                break
            for art_, wert in (("vor0" if k == 0 else "vor", t_req - vor_ende), ("warte", t_acc - t_req),
                               ("dek", t_e - t_acc)):
                kand.setdefault(art_, []).append(wert)
            vor_ende = t_e
        if jobs:
            kand.setdefault("nach", []).append(t_fertig - vor_ende)
    zeilen = ["%-8s sw_ende → sw_fertig %5d … %5d Takte, erster Softwert → sw_fertig höchstens %5d (%d Fälle)"
              % (kl, a, b, c, nn) for kl, (a, b, c, nn) in sorted(je.items())]
    texte = dict(vor0="sw_ende → Auftrag an ng_tbv, erster Kandidat (Wahl, Summen, Nachlauf)",
                 vor="tv_out_last → nächster Auftrag (CRC 20, Vergleich, Ablage, Wahl, Summen, Nachlauf)",
                 warte="tv_job_valid → Annahme (Tor des Prüfstands)", dek="Annahme → tv_out_last (K = 36)",
                 nach="letztes tv_out_last → sw_fertig (CRC, Vergleich, Ablage)")
    for art_ in ("vor0", "vor", "warte", "dek", "nach"):
        w = kand.get(art_)
        if w:
            zeilen.append("je Kandidat: %-84s %5d … %5d Takte (%d)" % (texte[art_], min(w), max(w), len(w)))
    for ba, (a, b, nn) in sorted(dek.items()):
        zeilen.append("Dekoder ng_tbv K = %d: Annahme → tv_out_last %d … %d Takte (%d Aufträge), Zeitvorgabe %d, gezählt %d"
                      % (BA_K[ba], a, b, nn, FRIST_DEK[ba], GEZAEHLT["dek"][ba]))
    for ba, (a, b, nn) in sorted(blk.items()):
        zeilen.append("%s: sw_ende → k_req höchstens %d Takte (gezählt %d), sw_ende → letztes Paketwort höchstens %d "
                      "(%d Fälle)" % (("", "Systemblock", "Anfrage")[ba], a, GEZAEHLT["sb_kreq" if ba == 1 else "ra_kreq"],
                                      b, nn))
    return dict(zeilen=zeilen, k0=je.get("K0", (None, None))[1], dek=dek, blk=blk, wach=wach, je=je)


def k5_laeufe(exe, faelle, packs):
    erg = {}
    soll = [erwartung(f) for _, f in faelle]
    for name, modus, seed in LAEUFE:
        rc, summe, sek, d = lauf_einer(exe, B, name, modus, seed, faelle, packs)
        merke("K5", "Lauf %s: Summenzeile PASS (Protokoll, Wachhund)" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%s, %.0f s" % (summe or "keine Summenzeile", sek))
        if d is None:
            merke("K5", "Lauf %s: Mitschrift lesbar" % name, False)
            continue
        if d["PROT"]:
            merke("K5", "Lauf %s: keine Protokollmeldung" % name, False, d["PROT"][0][:90])
        v = vergleiche(faelle, soll, packs, d)
        for k, text in ARTEN:
            c, fz, wo = v[k]
            merke("K5", "%s: %s" % (name, text), c > 0 and fz == 0,
                  "%d Prüfungen, %d Fehler%s" % (c, fz, "" if not fz else ", erster: %s" % wo))
        if modus == 1:
            w = [t_acc - t_req for js in d["J"].values() for _, t_acc, t_req, _ in js]
            merke("K5", "stoer: Rückstau am Auftrag gefahren (tv_job_valid steht bis zur Annahme)",
                  len(w) > 0 and max(w) >= 100 and sum(1 for x in w if x > 0) > len(w) // 2,
                  "Wartezeit 0 … %s Takte, %d von %d Aufträgen warteten" % (max(w) if w else "–",
                                                                          sum(1 for x in w if x > 0), len(w)))
        erg[name] = (summe, d, v)
    return erg


def k6_zeit(erg, faelle):
    if "real" not in erg:
        merke("K6", "Zeit: Lauf real fehlt", False)
        return []
    z = zeiten(faelle, erg["real"][1])
    for ba in range(3):
        m = z["dek"].get(ba)
        merke("K6", "Dekoder K = %d: Annahme → tv_out_last ≤ %d Takte (Naht §5.2)" % (BA_K[ba], FRIST_DEK[ba]),
              m is not None and m[1] <= FRIST_DEK[ba], "%s Takte, gezählt %d" % ("%d … %d" % m[:2] if m else "–",
                                                                                 GEZAEHLT["dek"][ba]))
    merke("K6", "K0: sw_ende → sw_fertig ≤ %d Takte (Plan §1.3 Nr. 1 + 5 × 262, Naht §6.2)" % FRIST_K0,
          z["k0"] is not None and z["k0"] <= FRIST_K0, "höchstens %s Takte, gezählt %d ohne Treffer" % (z["k0"],
                                                                                                       GEZAEHLT["k0"]))
    for ba, frist, text in ((1, FRIST_SB, "Systemblock"), (2, FRIST_RA, "Anfrage")):
        m = z["blk"].get(ba)
        merke("K6", "%s: sw_ende → letztes Paketwort ≤ %d Takte (Naht §6.2, §11)" % (text, frist),
              m is not None and m[1] <= frist, "höchstens %s Takte (k_req nach %s)" % ((m[1], m[0]) if m else ("–", "–")))
    for form in (1, 2, 3):
        w = z["wach"].get(form)
        merke("K6", "Wachhund Form %d: 2^%d Takte nach sr_mess (± 8)" % (form, WACHE_W),
              w is not None and abs(w - (1 << WACHE_W)) <= 8, "%s Takte" % w)
    aus = ["Lauf real (Tor offen, Softwerte ohne Lücke):"] + ["  " + t for t in z["zeilen"]]
    if "stoer" in erg:
        z2 = zeiten(faelle, erg["stoer"][1])
        aus += ["Lauf stoer (Rückstau am Auftrag 0 … 255 Takte, RXQ zufällig, Softwerte mit Lücken; nur gemessen):"] + \
               ["  " + t for t in z2["zeilen"]]
    return aus


# ---------------------------------------------------------------------------------------------------- K7
MUTANTEN = [
    # ---- T2 Ringsumme
    ("ring_ende", SW_RX, "wire        weiter_m = (ea_l < {1'b0, ende_r});", "wire        weiter_m = (ea_l <= {1'b0, ende_r});"),
    ("ring_laenge_sw", SW_RX, "(art_r == BA_RA) ? 8'd102 : 8'd108);     // Ring L", "(art_r == BA_RA) ? 8'd102 : 8'd72);     // Ring L"),
    ("ring_laenge_sb", SW_RX, "wire [7:0]  l_w   = (art_r == BA_SB) ? 8'd192 :", "wire [7:0]  l_w   = (art_r == BA_SB) ? 8'd128 :"),
    ("ring_laenge_ra", SW_RX, "8'd192 : ((art_r == BA_RA) ? 8'd102 :", "8'd192 : ((art_r == BA_RA) ? 8'd68 :"),
    ("ring_letzter_platz", SW_RX, "(art_r == BA_RA) ? 8'd101 : 8'd107);", "(art_r == BA_RA) ? 8'd101 : 8'd106);"),
    ("leer_nicht_null", SW_RX, "wire        leer_w   = !(ea_r < ende_r);", "wire        leer_w   = 1'b0;"),
    ("ring_adresse", SW_RX, "wire [9:0]  s_ra = {ea_r[0], ea_r[9:1]};", "wire [9:0]  s_ra = {ea_r[1], ea_r[9:2], ea_r[0]};"),
    ("schreib_adresse", SW_RX, "wire [9:0]  s_wa = {sw_w_addr[10], sw_w_addr[8:0]};", "wire [9:0]  s_wa = {sw_w_addr[11], sw_w_addr[8:0]};"),
    ("ende_sb", SW_RX, "E_SB   = 10'd720;", "E_SB   = 10'd640;"),
    ("ende_ra", SW_RX, "E_RA   = 10'd320;", "E_RA   = 10'd240;"),
    # ---- T3 Softbit
    ("m_rundung", SW_RX, "tE_r <= p3_w + 9'd4;", "tE_r <= p3_w + 9'd3;"),
    ("m_grenze", SW_RX, "M_MAX  = 4'd12;", "M_MAX  = 4'd13;"),
    ("m_skala_2", SW_RX, "wire [8:0]  p3_w     = {1'b0, aD_r} + {aD_r, 1'b0};", "wire [8:0]  p3_w     = {aD_r, 1'b0};"),
    ("z_ohne_vorzeichen", SW_RX, "zD_r <= sC_r[7];", "zD_r <= 1'b0;"),
    ("betrag_fehlt", SW_RX, "wire [7:0]  abs_w    = sC_r[7] ? (8'd0 - sC_r) : sC_r;", "wire [7:0]  abs_w    = sC_r;"),
    # ---- T4 Anschluss ng_tbv
    ("ohne_sw_perm", SW_RX, "pq_r        <= perm[{art_r, tv_sb_k}];", "pq_r        <= {2'b00, tv_sb_k};"),
    ("perm_ohne_art", SW_RX, "pq_r        <= perm[{art_r, tv_sb_k}];", "pq_r        <= perm[{2'b00, tv_sb_k}];"),
    ("strom_vertauscht", SW_RX, "((tv_sb_strom == 2'd1) ? {1'b0, k_w} : {k_w, 1'b0});", "((tv_sb_strom == 2'd1) ? {k_w, 1'b0} : {1'b0, k_w});"),
    ("antwort_1_takt", SW_RX, "tv_sb_valid <= pv_r;", "tv_sb_valid <= tv_sb_re;"),
    ("blockbit_lage", SW_RX, "wire [5:0]  bp_w = km1_w - tv_out_idx;", "wire [5:0]  bp_w = tv_out_idx;"),
    ("k_anfrage_36", SW_RX, "7'd64  : ((art_r == BA_RA) ? 7'd34  : 7'd36);", "7'd64  : ((art_r == BA_RA) ? 7'd36  : 7'd36);"),
    ("auftrag_ohne_ready", SW_RX, "if (tv_job_ready) begin", "if (1'b1) begin"),
    # ---- T5 Prüfung
    ("crc_poly", SW_RX, "POLY   = 16'h1021;", "POLY   = 16'h8005;"),
    ("crc8_poly", SW_RX, "POLY8  = 8'h9B;", "POLY8  = 8'h07;"),
    ("crc_laenge_sb", SW_RX, "wire [5:0]  nz_w  = (art_r == BA_SB) ? 6'd48  :", "wire [5:0]  nz_w  = (art_r == BA_SB) ? 6'd47  :"),
    ("crc_laenge_ra", SW_RX, "6'd48  : ((art_r == BA_RA) ? 6'd26  :", "6'd48  : ((art_r == BA_RA) ? 6'd25  :"),
    ("crc_19_bit", SW_RX, "((art_r == BA_RA) ? 6'd26  : 6'd20);", "((art_r == BA_RA) ? 6'd26  : 6'd19);"),
    ("nullblock_gueltig", SW_RX, "gut_r  <= pruef_w && !null_w;", "gut_r  <= pruef_w;"),
    ("gueltig_ohne_pruefsumme", SW_RX, "gut_r  <= pruef_w && !null_w;", "gut_r  <= !null_w;"),
    ("anfrage_crc16", SW_RX, "wire        pruef_w = (art_r == BA_RA) ? (c8_r == blk_r[7:0]) : (kenn_w == 16'd0);",
     "wire        pruef_w = (kenn_w == 16'd0);"),
    ("ohne_doppel", SW_RX, "end else if (hm_q[35:0] == blk_r[35:0]) begin", "end else if (1'b0) begin"),
    ("kennungsart", SW_RX, "wire        ka2     = (kenn_w == K_ANM) && !assoc_r;", "wire        ka2     = (kenn_w == K_ANM);"),
    ("kennung_ek", SW_RX, "wire        ka0     = (kenn_w == ek_r) && assoc_r;", "wire        ka0     = (kenn_r == ek_r) && assoc_r;"),
    ("lesbar_al2", SW_RX, "3'd3:    f_lesbar = m[0] & m[1];", "3'd3:    f_lesbar = m[0] | m[1];"),
    # ---- Sätze (Bestand C1/C2)
    ("rv_tafel", SW_RX, "f_rv = {idx[1] ^ idx[0], idx[1]};", "f_rv = idx;"),
    ("ul_maske", SW_RX, "ul_r <= ul_r | blk_r[34:31];", "ul_r <= ul_r | blk_r[33:30];"),
    ("stufe15_teilt_zu", SW_RX, "if (blk_r[31 + k] && !bel_r[k] && (blk_r[30:27] != 4'd15)) begin",
     "if (blk_r[31 + k] && !bel_r[k]) begin"),
    ("prozess_folge", SW_RX, "f_proz = h + {2'b00, (k > 0) && m[0]}", "f_proz = h + {2'b00, (k > 1) && m[0]}"),
    ("saetze_bei_block_geloescht", SW_RX, "if (!sr_form[1] && !sr_nref) begin", "if (!sr_nref) begin"),     # C4: Anker
    # ---- Pakete, Zähler, Reihenfolge
    ("dlc_vor_paket", SW_RX, "st_r <= (len_w == 6'd0) ? Z_DONE : Z_BYTE;", "st_r <= (len_w == 6'd0) ? Z_STB : Z_BYTE;"),
    ("ue_id_spaet", SW_RX, "ek_r      <= ng_ue_id[15:0];", "ek_r      <= ek_r;"),
    ("typ_sb_10", SW_RX, "assign k_type  = (art_r == BA_SB) ? 4'd11 :", "assign k_type  = (art_r == BA_SB) ? 4'd10 :"),
    ("len_ra_8", SW_RX, "((art_r == BA_SB) ? 6'd8 : 6'd5));", "((art_r == BA_SB) ? 6'd8 : 6'd8));"),
    ("len_bei_verlust", SW_RX, "((!da_w || (art_r == BA_SO)) ? 6'd0 : ((art_r == BA_SB)",
     "(((art_r == BA_SO)) ? 6'd0 : ((art_r == BA_SB)"),                                    # C4: Anker
    ("w5_ra_ohne_timing", SW_RX, ": {((art_r == BA_RA) ? tim_r : ek_r), 9'd0,", ": {ek_r, 9'd0,"),     # C4: Anker
    ("timing_spaet", SW_RX, "tim_r     <= sr_timing;", "tim_r     <= tim_r;"),
    ("block_maske_im_w5", SW_RX, "maske_r   <= (sr_form[1] || sr_nref) ? 3'd0 : sr_maske;",
     "maske_r   <= sr_nref ? 3'd0 : sr_maske;"),                                            # C4: Anker
    ("sw_maske_bei_block", SW_RX, "if (sw_start && (art_r == BA_SW))", "if (sw_start)"),
    ("its_block_null", SW_RX, "kz_r   <= 3'd1;", "kz_r   <= 3'd0;"),
    ("sb_ohne_zaehler", SW_RX, "cnt_sb_ok  <= (art_r == BA_SB) && gut_r;", "cnt_sb_ok  <= 1'b0;"),
    ("ra_zaehler_vertauscht", SW_RX, "cnt_ra_bad <= (art_r == BA_RA) && !gut_r;", "cnt_ra_bad <= (art_r == BA_RA) && gut_r;"),
    ("ev_ra_bei_sb", SW_RX, "ev_ra <= (art_r == BA_RA);", "ev_ra <= (art_r != BA_SW);"),
    ("fertig_bei_block", SW_RX, "                if (art_r == BA_SW) begin\n                    sw_fertig <= 1'b1;",
     "                if (1'b1) begin\n                    sw_fertig <= 1'b1;"),
    ("form_ohne_wirkung", SW_RX, "((sr_form == 2'd2) ? BA_SB : ((sr_form == 2'd3) ? BA_RA : BA_SW));",
     "(BA_SW);"),                                                                           # C4: Anker
    # ---- ng_rxq_pack (Bestand)
    ("w5_fehlt", PACK, "wire        hlast = (hidx_r == (c_r ? 3'd5 : 3'd4));", "wire        hlast = (hidx_r == 3'd4);"),
    ("k_paritaet", PACK, "parity_r <= k_sf[0];", "parity_r <= 1'b0;"),
    ("verloren_w2", PACK, "cfo_r    <= 32'd0;", "cfo_r    <= h_cfo;"),
]


def mutant_lauf(m, faelle, packs, soll):
    """eine Mutante bauen (-j 1) und die Läufe real und stoer fahren → (Name, erkannt, Text)"""
    name, datei, alt, neu = m
    txt = open(datei, encoding="utf-8").read()
    if txt.count(alt) != 1:
        return name, False, "Anker %d-mal gefunden" % txt.count(alt)
    md = os.path.join(B, "mut", name)
    os.makedirs(md, exist_ok=True)
    q = os.path.join(md, os.path.basename(datei))
    open(q, "w", encoding="utf-8").write(txt.replace(alt, neu))
    exe, rc, sek = bau(os.path.join(md, "obj_dir"), os.path.join(md, "bau.log"), {datei: q}, jobs=1)
    if exe is None:
        return name, True, "Bau scheitert (rc=%d)" % rc
    teile = []
    erkannt = False
    for lname, modus, seed in LAEUFE:
        rc, summe, _, d = lauf_einer(exe, md, lname, modus, seed, faelle, packs)
        fz = -1
        if d is not None:
            v = vergleiche(faelle, soll, packs, d)
            fz = sum(e[1] for e in v.values())
        e_ = not summe.startswith("NG_TB_SIM PASS") or fz != 0
        erkannt |= e_
        teile.append("%s: %s, Vergleichsfehler %d" % (lname, "FAIL" if not summe.startswith("NG_TB_SIM PASS") else "PASS", fz))
    shutil.rmtree(os.path.join(md, "obj_dir"), ignore_errors=True)
    for lname, _, _ in LAEUFE:                      # Eingaben und Mitschrift neu erzeugbar: Platte sauber halten
        for fn in ("faelle.hex", "pack.hex", "aus.txt"):
            try:
                os.remove(os.path.join(md, lname, fn))
            except OSError:
                pass
    return name, erkannt, "; ".join(teile) + " (Bau %.0f s)" % sek


def k7_mutanten(faelle, packs, teil):
    soll = [erwartung(f) for _, f in faelle]
    h = (len(MUTANTEN) + 1) // 2
    liste = MUTANTEN[:h] if teil == 1 else MUTANTEN[h:]
    with concurrent.futures.ThreadPoolExecutor(MUT_JOBS) as ex:
        erg = list(ex.map(lambda m: mutant_lauf(m, faelle, packs, soll), liste))
    for name, erkannt, text in erg:
        merke("K7", "Mutante %s erkannt" % name, erkannt, text)


# ---------------------------------------------------------------------------------------------------- Bericht
STAND = "C3.9"                      # Kennung in build/zustand.json: Ergebnisse eines älteren Prüfstands (C2) zählen nicht mit


def zustand_lies():
    try:
        z = json.load(open(ZUSTAND))
    except (OSError, ValueError):
        z = {}
    return z if z.get("stand") == STAND else {"stand": STAND}


TEILE = (("pruef", "all (K1–K6)", "datum"), ("pruef_mut1", "mutanten1 (K7)", "datum_mut1"),
         ("pruef_mut2", "mutanten2 (K7)", "datum_mut2"), ("pruef_ctl", "ctl (C1–C7)", "datum_ctl"),
         ("pruef_ctl3", "ctl3 (C9–C11)", "datum_ctl3"), ("pruef_dec", "dec (C8)", "datum_dec"),
         ("pruef_ctl4", "ctl4 (C12)", "datum_ctl4"))


def schreibe_ergebnis(z):
    pr = []
    for k, _, _ in TEILE:
        pr += z.get(k, [])
    n, f = len(pr), sum(1 for p in pr if not p[2])
    fehlt = [t_ for _, t_, d_ in TEILE if d_ not in z]
    zeilen = ["ng/tb/sw_rx – Prüfstand ng_sw_rx (Steuerwort-Empfang, Systemblock, Anfrage mit T3; C1.8/C1.9, C3.9) am echten "
              "ng_tbv, mit ng_rxq_pack; Teile ctl/ctl3: ng_rx_ctl mit ng_rxq_pack, ng_sw_rx und ng_tbv am kleinen Treiber "
              "(HARQ, Klassen KT/KTU, k_slot; C3: Formen 2/3, Pakete Typ 11/12, Raster 128 und 390/391); Teil dec: "
              "derselbe Treiber mit dem echten ng_ldpc_dec (H = 8)",
              "Aufruf: %s" % AUFRUF,
              "Teile: " + ", ".join("%s %s" % (t_, z.get(d_, "nicht gelaufen")) for _, t_, d_ in TEILE),
              "Sollwerte: ng/sim/steuer_fest.py (S1, S5–S7, T1–T5) und ng/sim/tbv_fest.py über den Vektorsatz "
              "ng/tb/sw_rx/vek_c3 (schlitz_vektoren.py --steuer --t3, --block) und Zusatzfälle; Sätze nach "
              "ng/sim/rahmen_fest_rx.steuer_saetze; Pakete nach ng/fpga/c1_naht.md §5.3, §7.5, §7.6 und "
              "ng/fpga/c3_naht.md §10 Nr. 2, 3. Entfallen mit Stufe 1 (c3_naht.md §8.1): hnap_rx_backend, hnap_viterbi27, "
              "x-Weiche, FEC-Jobs, Lauf ref.", "", "Prüfpunkte"]
    for k, name, ok, wert in pr:
        zeilen.append("  %-4s %-70s %s  %s" % (k, name, "OK  " if ok else "FAIL", wert))
    zeilen += ["", "Läufe (Summenzeilen des Prüfstands)"]
    for name, s in list(z.get("laeufe", {}).items()) + list(z.get("laeufe_ctl", {}).items()) + \
            list(z.get("laeufe_ctl3", {}).items()) + list(z.get("laeufe_dec", {}).items()) + \
            list(z.get("laeufe_ctl4", {}).items()):
        zeilen.append("  %s: %s" % (name, s))
    if z.get("info_dec"):                                                       # C2.14
        zeilen += ["", "Teil dec (C8): Dekodieraufträge am echten ng_ldpc_dec (H = 8), Sollwerte rahmen_fest_rx/ldpc_fest"]
        zeilen += ["  " + t for t in z["info_dec"]]
    zeilen += ["", "Fälle (Reihenfolge im Lauf)"] + ["  " + t for t in z.get("faelle", [])]
    zeilen += ["", "Zeiten (Takte bei 100 MHz)"]
    zeilen += ["  " + t for t in z.get("zeit", [])] or ["  nicht gelaufen"]
    if z.get("zeit_ctl"):
        zeilen += ["", "Zeiten Teil ctl"] + ["  " + t for t in z["zeit_ctl"]]
    if z.get("zeit_ctl3"):
        zeilen += ["", "Zeiten Teil ctl3 (Formen 2/3)"] + ["  " + t for t in z["zeit_ctl3"]]
    if z.get("zeit_ctl4"):
        zeilen += ["", "Zeiten Teil ctl4 (C4: Sondierung, Klasse KS)"] + ["  " + t for t in z["zeit_ctl4"]]
    if fehlt:
        zeilen += ["", "Noch nicht gelaufene Teile: " + ", ".join(fehlt)]
    zeilen += ["", "NG_TB_RESULT sw_rx %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)]
    open(ERGEBNIS, "w").write("\n".join(zeilen) + "\n")
    return zeilen[-1]


def aufraeumen():
    shutil.rmtree(VEK, ignore_errors=True)
    for w, ds, fs in os.walk(B):
        for dn in list(ds):
            if dn == "obj_dir" or dn == "obj" or dn.startswith("obj_ctl"):     # C2: + Bauordner des Teils ctl
                shutil.rmtree(os.path.join(w, dn), ignore_errors=True)
                ds.remove(dn)
        for fn in fs:
            pf = os.path.join(w, fn)
            if os.path.isfile(pf) and os.path.getsize(pf) > 1 << 20:
                os.remove(pf)


# ---------------------------------------------------------------------------------------------------- Trockenlauf
def trocken():
    """Python-Seite ohne Verilator: Tafeln und Konstanten, Fälle, Sollwerte = Vektordateien, Mitschrift schreiben/lesen,
    Vergleich; verfälscht muss scheitern"""
    import tempfile
    ok = True
    alt = len(pruef)
    for name, gut, wert in tafel_pruefungen():
        ok &= bool(gut)
        print("  %-4s %s %s" % ("gut" if gut else "FEHL", name, wert))
    # jeder dritte Vektorfall (alle Arten) und alle Zusatzfälle
    faelle = faelle_bauen(VEK_C3, nur=lambda i, nm: i % 3 == 0)
    ok &= all(p[2] for p in pruef[alt:])
    del pruef[alt:]
    packs = pack_saetze(np.random.default_rng(7))
    soll = [erwartung(f) for _, f in faelle]
    pfad = os.path.join(tempfile.gettempdir(), "sw_rx_trocken_aus_%d.txt" % os.getpid())
    soll_mitschrift(faelle, soll, packs, pfad)
    v = vergleiche(faelle, soll, packs, lies_aus(pfad))
    for k, text in ARTEN:
        c, fz, wo = v[k]
        gut = c > 0 and fz == 0
        ok &= gut
        print("  %-4s %-8s %3d Prüfungen, %d Fehler %s" % ("gut" if gut else "FEHL", k, c, fz, wo or ""))
    # Verfälschung: ein Softbit-Wort, eine Ringsumme, ein Satzbit, ein Nutzbyte eines Pakets Typ 11
    zeilen = open(pfad).read().splitlines()

    def kippe(anfang, feld, fn):
        for i, z in enumerate(zeilen):
            if anfang(z):
                t = z.split()
                t[feld] = fn(t[feld])
                zeilen[i] = " ".join(t)
                return True
        return False
    hexbit = lambda s: ("%02x" % (int(s[:2], 16) ^ 1)) + s[2:]
    gut = kippe(lambda z: z.startswith("ZM "), 4, hexbit) and kippe(lambda z: z.startswith("RS "), 4, hexbit)
    gut &= kippe(lambda z: z.startswith("FERTIG "), 4, lambda s: "%031x" % (int(s, 16) ^ (1 << 40)))
    gut &= kippe(lambda z: z.startswith("SATZ "), 3, lambda s: "%031x" % (int(s, 16) ^ (1 << 40)))
    gut &= kippe(lambda z: z.startswith("PKT ") and z.split()[3][:3] == "a7b" and z.split()[3][-1] == "8", 9,
                 lambda s: "%08x" % (int(s, 16) ^ 0x100))
    open(pfad, "w").write("\n".join(zeilen) + "\n")
    v = vergleiche(faelle, soll, packs, lies_aus(pfad))
    gut &= v["soft"][1] == 1 and v["ring"][1] == 1 and v["fertig"][1] == 1 and v["paket"][1] == 1 and v["sb"][1] == 0 \
        and v["satz"][1] == 1
    ok &= gut
    print("  %-4s Verfälschung erkannt (Softbit-Wort, Ringsumme, Satz, Nutzbyte Typ 11): soft %d, ring %d, fertig %d, "
          "paket %d, satz %d Fehler" % ("gut" if gut else "FEHL", v["soft"][1], v["ring"][1], v["fertig"][1],
                                        v["paket"][1], v["satz"][1]))
    os.remove(pfad)
    # Sätze und ue_dlctrl des Zusatzfalls „Sätze: UL-Maske …“ von Hand; Pakete der Naht §15 von Hand
    for nm, f in faelle:
        s = erwartung(f)
        if nm.startswith("Sätze: UL"):
            arts = s["dlc"] & 0xFF
            gut = ((s["dlc"] >> 8) & 15) == 0b1010 and arts == ((2 << 0) | (2 << 2)) and ((s["satz"] >> 31) & 3) == 2 and \
                ((s["satz"] >> (31 + 2)) & 15) == 9 and ((s["satz"] >> 62) & 3) == 0
            ok &= gut
            print("  %-4s Satzregel von Hand: UL-Maske 1010, Schlitz 0 und 1 art 2 (0xFFFF, Stufe 9), das Wort mit Stufe 15 "
                  "sperrt Schlitz 1 nicht, Schlitz 2 bleibt art 0" % ("gut" if gut else "FEHL"))
        if nm.startswith("Systemblock Naht §15 Nr. 2"):
            gut = s["pkt"][0] == 0xA7B00008 and s["pkt"][6:] == [0x2000D9B3, 0x5A012964] and (s["pkt"][1] >> 8) & 1 == 1 \
                and s["pkt"][1] & 0x3F == 1 and s["pkt"][5] == (f["ek"] << 16) and s["cnt"] == [0, 0, 1, 1, 0, 0, 0, 0]
            ok &= gut
            print("  %-4s Naht §15 Nr. 2 von Hand: W0 0xA7B00008, Nutzbytes b3 d9 00 20 64 29 01 5a, crc_ok 1, "
                  "durchlaeufe 1, W5 = {ek, 0}" % ("gut" if gut else "FEHL"))
        if nm.startswith("Anfrage Naht §15 Nr. 3"):
            gut = s["pkt"][0] == 0xA7C00005 and s["pkt"][6:] == [0xAF37BCCD, 0x02] and s["pkt"][5] == 0x000E0000 and \
                s["cnt"] == [0, 0, 1, 0, 0, 1, 0, 1]
            ok &= gut
            print("  %-4s Naht §15 Nr. 3, 6 von Hand: W0 0xA7C00005, Nutzbytes cd bc 37 af 02, W5 0x000E_0000 "
                  "(rach_timing 14)" % ("gut" if gut else "FEHL"))
        if nm.startswith("Anfrage Stille"):
            gut = s["pkt"][0] == 0xA7C00005 and s["pkt"][6:] == [0, 0] and (s["pkt"][1] >> 8) & 1 == 0 and \
                s["pkt"][5] == 0xFFF00000 and s["cnt"] == [0, 0, 1, 0, 0, 0, 1, 1]
            ok &= gut
            print("  %-4s Naht §15 Nr. 9 von Hand: Stille → Paket Typ 12 mit Nutzdaten 0, crc_ok 0, cnt_ra_bad; "
                  "rach_timing −16 → W5 0xFFF0_0000" % ("gut" if gut else "FEHL"))
        if nm.startswith("5 angenommene"):
            gut = s["nh"] == 5 and len(s["pkt"]) == 16
            ok &= gut
            print("  %-4s Zusatzfall „5 angenommene Treffer“: %d Treffer, Paket %d Worte" % ("gut" if gut else "FEHL",
                                                                                       s["nh"], len(s["pkt"])))
    h = (len(MUTANTEN) + 1) // 2
    print("%d Fälle, %d Pakete des ersten Eingangs, %d Mutanten (%d + %d)" % (len(faelle), len(packs), len(MUTANTEN), h,
                                                                           len(MUTANTEN) - h))
    import ctl_teil                     # noqa: E402  (Python-Seite der Teile ctl und ctl3)
    ok &= ctl_teil.trocken()
    print("TROCKEN %s" % ("PASS" if ok else "FAIL"))
    return ok


# ---------------------------------------------------------------------------------------------------- Hauptablauf
def main():
    if "--trocken" in sys.argv:
        sys.path.insert(0, HERE)        # C2: ctl_teil liegt neben diesem Skript
        return 0 if trocken() else 1
    if "--trocken-dec" in sys.argv:     # C2.14: Python-Seite des Teils dec (Blocksuche, Szenarien; rund 20 s)
        sys.path.insert(0, HERE)
        import dec_teil                 # noqa: E402
        return 0 if dec_teil.trocken() else 1
    os.makedirs(LOG, exist_ok=True)
    z = zustand_lies()
    packs = pack_saetze(np.random.default_rng(7))
    jetzt = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    if "--mutanten" in sys.argv:
        teil = int(sys.argv[sys.argv.index("--mutanten") + 1])
        faelle = faelle_bauen(VEK_C3 if os.path.isdir(VEK_C3) else VEK)
        del pruef[:]
        k7_mutanten(faelle, packs, teil)
        z["pruef_mut%d" % teil] = list(pruef)
        z["datum_mut%d" % teil] = jetzt
    elif "--ctl" in sys.argv or "--ctl3" in sys.argv or "--ctl4" in sys.argv:
        import ctl_teil                 # noqa: E402  (ng/tb/sw_rx/ctl_teil.py)
        ctl_teil.OHNE_MUT = "--ohne-mutanten" in sys.argv          # C4: Mutanten C4/C6/C10 auslassen
        c3, c4 = "--ctl3" in sys.argv, "--ctl4" in sys.argv
        erg = (ctl_teil.lauf_c4 if c4 else (ctl_teil.lauf_c3 if c3 else ctl_teil.lauf))(merke, lauf, B, LOG)
        sfx = "_ctl4" if c4 else ("_ctl3" if c3 else "_ctl")
        z["pruef" + sfx] = list(pruef)
        z["datum" + sfx] = jetzt
        z["laeufe" + sfx] = erg.get("laeufe", {})
        z["zeit" + sfx] = erg.get("zeit", [])
    elif "--dec" in sys.argv:           # C2.14: ng_rx_ctl mit dem echten ng_ldpc_dec (dec_teil.py, C8)
        import dec_teil                 # noqa: E402
        erg = dec_teil.lauf(merke, lauf, B, LOG)
        z["pruef_dec"] = list(pruef)
        z["datum_dec"] = jetzt
        z["laeufe_dec"] = erg.get("laeufe", {})
        z["info_dec"] = erg.get("info", [])
    else:
        k1_lint()
        k2_tafeln()
        faelle = k3_faelle()
        exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
        merke("K4", "Verilator-Bau tb_sw_rx (ng_sw_rx, ng_tbv, ng_rxq_pack)", exe is not None, "rc=%d, %.0f s" % (rc, sek))
        laeufe, zeit = {}, []
        if exe:
            erg = k5_laeufe(exe, faelle, packs)
            laeufe = {k: v[0] for k, v in erg.items()}
            zeit = k6_zeit(erg, faelle)
        z.update(datum=jetzt, pruef=list(pruef), laeufe=laeufe, zeit=zeit,
                 faelle=["%3d %-34s Art %d Form %d Maske %d ek %04X assoc %d bc %d" % (n, nm[:60], f["art"],
                                                                                       f.get("form", 1), f["maske"],
                                                                                       f["ek"], f["assoc"], f["bc"])
                         for n, (nm, f) in enumerate(faelle)])
    os.makedirs(B, exist_ok=True)
    json.dump(z, open(ZUSTAND, "w"), indent=1)
    zeile = schreibe_ergebnis(z)
    aufraeumen()
    print(zeile)
    return 0 if " PASS " in zeile else 1


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    sys.exit(main())
