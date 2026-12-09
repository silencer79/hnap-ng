#!/usr/bin/env python3
"""run_ton.py – Prüfstand der Tonerkennung ng/rtl/ng_ton_det.v (Arbeitspaket C2.10, Lauf in C2.14) am ECHTEN
hnap_rx_ringbuf, hnap_rx_load (mit hnap_nco) und hnap_fft64 (fpga_ng/rtl, unverändert) über den Arbiter für fremde
Auftraggeber, wie er in ng/rtl/ng_rx_slot.v steht (wörtlich ausgeschnitten, Datei build/inc/lader_c2.vh), mit einem
zweiten Auftraggeber am Lader (Vertrag ng/fpga/c2_naht.md §4.3) und mit ng/rtl/ng_rxq_pack.v (Paket Typ 8 über den
k-Eingang, Datenpakete über den ersten Eingang).

Aufruf (schwere Läufe nur in der Slice, jeder Teil unter 600 s, nacheinander; jeder Teil schreibt ergebnis.txt aus
build/zustand.json neu):
  fpga_ng/tb/run_all.sh -d ng/tb ton           (= make all = run_ton.py: K1–K6)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ton mutanten1   (K7, erste Hälfte)
  … mutanten2 (K7, zweite Hälfte)
  … mutanten3 (K9, Mutanten der Regel 2; C3.25)
  python3 ng/tb/ton/run_ton.py --trocken
      Selbsttest der Python-Seite ohne Verilator (unter 10 s): Vektoren schreiben und zurücklesen, Fälle, Sollwerte,
      Mitschrift schreiben/lesen, Vergleich, Mutanten-Anker in ng_ton_det.v. Letzte Zeile TROCKEN PASS|FAIL.

Sollwerte: ng/sim/ton_fest.py (E-T1 … E-T10, bitgenaue Rechenvorschrift). Für die Fälle aus dem Vektorsatz
ng/tb/ton/vek (Arbeitspaket C2.2: ton_fest.py --vektoren; fehlt er, erzeugt ihn dieses Skript nach build/vek) gelten die
Werte aus den DATEIEN (Paket und Zwischenwerte), nachgerechnet mit dem Modell (K3); für die Zusatzfälle rechnet das
Skript mit ton_fest (empfange_ton, Rauschbezug) über die Fallfolge hinweg. Paketkopf nach Naht §7.7 (paket_worte),
Datenpakete des ersten Eingangs wie ng/tb/sw_rx (paket_soll, CRC16 aus fpga/model/hnap_fxp/crc.py).

Fälle (Reihenfolge im Lauf; Rauschring des Prüflings: „leeren“ = en-Puls 0 vor dem Fall, sonst läuft er weiter):
  Vektorsatz        je Fall Ring leeren, Referenzfolge aus bezug.hex (Abstand 51 Takte), Abtaststrom, Ereignis T1/T2 im
                    Wechsel, NG_TON des Falls
  Zusatzfälle       Folge ohne Leeren (T1, T2, Referenz mit und ohne Signal dazwischen), späte Referenz im Takt von
                    t_fft_done (zählt) und einen Takt danach (zählt erst für das nächste Symbol), dichte Referenzen
                    (Abstand 3 Takte: übergangen, solange eine wartet), Annahmegrenze mit Überlauf der Mantisse,
                    Fenster verloren (Ereignis 300 Abtastwerte zu spät: Paket len 0, verloren 1), Ereignis lange nach dem
                    Fenster, zweites Ereignis während des Auftrags (übergangen), Zusammenstoß mit dem zweiten
                    Auftraggeber im selben Takt, en = 0 (Stille, Ring danach leer), rx_en = 0, Typ 11/12/14, Tonsymbol 2
  Zusatz C2.14      späte Referenz mitten in der Tonrechnung (Durchgang A, B), höchstes Pegelbyte mit ν an der Klemme
                    −512 bei gültigem Ring, T1 ohne Rauschen zwischen U0 und U1 desselben Senders (Befund C2.11: das
                    Modell meldet dort selbst Töne), gezielte Zusammenstöße des Tonauftrags mit den Aufträgen des
                    Datenschlitzes danach
  Schlitz-Nachbild  (C2.14) In jedem Fall mit Paket stellt der Prüfstand am EIGENEN Laderanschluss des ausgeschnittenen
                    Arbiters die Aufträge der Datenschlitze neben dem Tonsymbol (Datensymbol davor, Roh- und FFT-Fenster
                    des Referenzsymbols danach, je 4 Takte nach dem vollständigen Fenster wie ng_rx_slot): jeder muss
                    bedient werden, sein Fenster gültig sein (kein Fensterfehler) und ohne gezielten Zusammenstoß ohne
                    Warten angenommen werden; im Zusammenstoß wartet er höchstens NACHBAR_FRIST Takte.

Prüfpunkte (jeder zählt in checks):
  K1  verilator --lint-only -Wall wie im Zusammenbau (-y ng/rtl -y fpga_ng/rtl) für ng_ton_det: Exit 0, keine Meldung
  K2  schlitz_ton.hex = ton_fest (gültig, Tonnummer, Amplituden) und ng/rtl/gen/ton_rom.py --pruefe; LOG2T und die
      Konstanten in ng_ton_det.v = ton_fest; Lader-Arbiter aus ng_rx_slot.v ausgeschnitten
  K3  Vektorsatz gelesen und mit dem Modell nachgerechnet (Paket, Annahme der Referenzen, Zwischenwerte); Fälle gebaut;
      Abdeckung des Fallsatzes (Ring aus weniger als 8 Referenzen, abgelehnte Referenzen, Pegelbytes an den Grenzen,
      ν an der Klemme, T1 ohne Rauschen) – Zahlen in ergebnis.txt „Abdeckung“
  K4  Verilator-Bau tb_ton
  K5  Läufe real_128, real_390 (Lader frei, wr_ready = 1) und stoer_128 (zweiter Auftraggeber zu Zufallszeiten,
      Datenpakete am ersten Eingang des Paketbaus während der Tonrechnung, wr_ready zufällig, Ereignis zufällig
      verzögert): Summenzeile PASS (Protokoll, Wachhund); je Fall Y, E, λ(E), SN, λ(SN), Δ, Kriterien A/N/M, erkannt,
      Pegel, Schwellen und Rauschpegel, Ring und Annahme der Referenzen, Paket Wort für Wort, Zähler, Stille; stoer:
      Datenpakete Wort für Wort, Lader geteilt (zweiter Auftraggeber bedient, Tonauftrag wartet), Paketbau geteilt;
      in allen Läufen die Datenschlitze daneben (Schlitz-Nachbild): bedient, kein Fensterfehler, Wartezeit
  K6  Zeit: letztes Wort des Pakets Typ 8 höchstens 3 000 Takte nach dem Takt, in dem das Fenster vollständig ist
      (Naht §4.4), in den Läufen real_128 und real_390; der Tonauftrag belegt Lader und FFT höchstens NACHBAR_FRIST
      = 1 024 Takte (8 Abtastwerte im Raster 128); Takte je Abschnitt gemessen
  K7  Mutanten (Teile mutanten1/mutanten2): der Lauf real_128 muss jeden als FAIL erkennen
  K8  (C3.25, Teil von „all“, hinter K1–K6) Tontafel 4 und Ring nach Regel 2 (ton_fest E-T11 … E-T13): schlitz_ton4.hex
      und die Konstanten der Regel 2 in ng_ton_det.v = ton_fest; Vektorsatz ng/tb/ton/vek4 (ton_fest.py --vektoren
      ORDNER --c3; fehlt er, wird er nach build/vek4 erzeugt) gelesen und nachgerechnet; eigener Bau mit TON_FILE =
      schlitz_ton4.hex und REGEL = 2 (Parameter RING_REGEL des Prüflings); Läufe c3_128, c3_390, c3_stoer mit den
      Fällen des Vektorsatzes (Tafel 4 allein, erste Referenz je Klasse, gemischte Ringe, Pegelsprung, schwacher neben
      starkem Sender, erzwungener Neubeginn, Klassengrenzen) und Folgen ohne Leeren des Rings (Pegelsprung über mehrere
      Tonsymbole, späte Referenzen, dichte Referenzen, en = 0): alle Vergleiche von K5, dazu je Referenz Klasse,
      Neubeginn und Stand des Rings (Zeilen R2) und je Tonsymbol die Merker „ohne Signal“ der Ringplätze; Zeit wie K6
  K9  (C3.25, Teil mutanten3) Mutanten der Regel 2 und die falsche Tontafel: der Lauf c3_128 muss jeden erkennen
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT ton PASS checks=<n> failed=0  (bzw. FAIL).
Danach Baureste löschen: obj_dir, erzeugte Vektoren in build/, alle Dateien über 1 MB in build/.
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
HNAP = os.path.abspath(os.path.join(NG, ".."))
FN = os.path.join(HNAP, "fpga_ng")
RTL = os.path.join(NG, "rtl")
ROM = os.path.join(RTL, "rom")
FROM = os.path.join(FN, "rtl", "rom")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(HERE, "vek")             # Vektorsatz aus C2.2 (ton_fest.py --vektoren)
VEKB = os.path.join(B, "vek")               # Ersatz, wenn VEK fehlt
VEK4 = os.path.join(HERE, "vek4")           # Vektorsatz C3.25 (ton_fest.py --vektoren ORDNER --c3: Tafel 4, Regel 2)
VEK4B = os.path.join(B, "vek4")             # Ersatz, wenn VEK4 fehlt
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
ZUSTAND = os.path.join(B, "zustand.json")
TB = os.path.join(HERE, "tb_ton.v")
TON = os.path.join(RTL, "ng_ton_det.v")
PACK = os.path.join(RTL, "ng_rxq_pack.v")
SLOT = os.path.join(RTL, "ng_rx_slot.v")
TONROM = os.path.join(ROM, "schlitz_ton.hex")
TONROM4 = os.path.join(ROM, "schlitz_ton4.hex")      # Tontafel 4 (C3.25)
LADER_ANF = "    // ================================================================== Lader + FFT mit Zuteilung"
LADER_END = "    // Weichen: Rohwerte und der FFT-Ausgang des Referenzsymbols an ng_ref_est, Datensymbole an ng_eq"
AUFRUF = ("fpga_ng/tb/run_all.sh -d ng/tb ton (= make all, K1–K6 und K8); in der Slice nacheinander: make -C "
          "ng/tb/ton mutanten1, mutanten2, mutanten3")
JOBS = 4                            # Verilator -j beim Hauptbau
MUT_JOBS = 4                        # Mutanten nebeneinander, je -j 1 (zusammen 4 Übersetzer)
FW, MAXF, MAXREF, MAXSTROM, PW, MAXP = 32, 128, 4096, 65536, 480, 16
N0K = 2                             # N0_KORR_BS des Prüflings in allen Bauten (≠ 0: der Parameter wird mitgeprüft)
FRIST = 3000                        # Naht §4.4
NACHBAR_FRIST = 1024                # Takte, die ein fremder Laderauftrag einen Datenschlitz daneben höchstens aufhalten
#                                     darf: 8 Abtastwerte im Raster 128 = der Vorhalt, den ng_rx_slot für einen fremden
#                                     Laderauftrag einrechnet (ng_rx_slot.v Kopf „Rückstau bei Form 1“, STAU_F1 = 192 − 8)
REF_ABST = 50                       # Takte zwischen zwei Referenzen (Puls + 50 = 51; Einarbeiten dauert 41)
T_REF_AN, T_REF_AB = 41, 10         # Takte, die eine angenommene bzw. abgelehnte Referenz den Eingang belegt (E4)
ST_T1, ST_T2 = 0xD0C, 0xD4C         # Tafeleinträge der Tonsymbole (symtab_ng3, Naht §1 Nr. 2)
M16, M32, M40 = (1 << 16) - 1, (1 << 32) - 1, (1 << 40) - 1
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
sys.path.insert(0, os.path.join(HNAP, "fpga", "model"))
import ton_fest as tf               # noqa: E402
from hnap_fxp import crc as fx_crc  # noqa: E402

BIN = [int(b) for b in tf.BIN]                      # Träger i → FFT-Platz b
TON_VON_I = [int(t) for t in tf.TRAEGER_TON]        # Träger i → Ton t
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
    except OSError as e:
        rc, aus = 127, ("%s\n" % e).encode()
    with open(log, "wb") as f:
        f.write(aus)
    return rc, aus.decode("utf-8", "replace"), time.time() - t0


def hex64(werte):
    return "".join("%016X\n" % (int(v) & ((1 << 64) - 1)) for v in werte)


def vz(v, w):
    """w-bit-Wort → vorzeichenbehaftete Zahl"""
    v &= (1 << w) - 1
    return v - (1 << w) if v >> (w - 1) else v


def lies_rom(pfad):
    aus = []
    for z in open(pfad):
        z = z.split("//")[0].strip()
        if z:
            aus.append(int(z, 16))
    return aus


# ---------------------------------------------------------------------------------------------------- Vektorsatz
def lies_hex(pfad, breite=0):
    """eine Hexzahl je Zeile; breite > 0: als vorzeichenbehaftete Zahl dieser Breite"""
    aus = []
    for z in open(pfad):
        z = z.strip()
        if z:
            v = int(z, 16)
            aus.append(vz(v, breite) if breite else v)
    return aus


def lies_vek(ordner):
    """Vektorsatz von ton_fest.schreibe_vektoren → Liste von Fällen (dict): name, strom_i/q, ende, bezug [(PU, e, PG)],
    zaehlt, c16, xn, xm und soll (dict wie soll_aus, aus den Dateien)"""
    faelle = []
    for z in open(os.path.join(ordner, "faelle.txt"), encoding="utf-8"):
        t = z.split()
        if len(t) < 2 or not t[0].startswith("ton_"):
            continue
        p = os.path.join(ordner, t[0])
        info = {}
        for zi in open(os.path.join(p, "info.txt"), encoding="utf-8"):
            if "=" in zi:
                k, v = zi.split("=", 1)
                info[k.strip()] = v.strip()
        gi = lambda k: int(info[k])     # noqa: E731
        bezug, zaehlt = [], []
        for zb in open(os.path.join(p, "bezug.hex")):
            tb_ = zb.split()
            if len(tb_) >= 4:
                bezug.append((int(tb_[0], 16), int(tb_[1], 16), int(tb_[2], 16)))
                zaehlt.append(int(tb_[3]))
        ring = [zr.split() for zr in open(os.path.join(p, "ring.hex")) if zr.strip()]
        anm = [[int(x) for x in za.split()] for za in open(os.path.join(p, "anm.hex")) if za.strip()]
        Z = dict(Y_r=lies_hex(os.path.join(p, "y_re.hex"), 18), Y_i=lies_hex(os.path.join(p, "y_im.hex"), 18),
                 E=lies_hex(os.path.join(p, "e.hex")), lam_e=lies_hex(os.path.join(p, "lam_e.hex")),
                 sn=lies_hex(os.path.join(p, "sn.hex")), lam_sn=lies_hex(os.path.join(p, "lam_sn.hex")),
                 delta=lies_hex(os.path.join(p, "delta.hex"), 16), A=[a[0] for a in anm], N=[a[1] for a in anm],
                 M=[a[2] for a in anm], erkannt=[a[3] for a in anm], paket=lies_hex(os.path.join(p, "paket.hex")),
                 e_t=gi("e_t"), NS=gi("NS"), Fmax=gi("F_max"), gueltig=gi("gueltig"), nu=gi("nu"), RB=gi("RB"),
                 lam_max=gi("lam_max"), LC=gi("LC"), LN=gi("LN"), LM=gi("LM"),
                 ring_m=[int(r[0], 16) for r in ring], ring_F=[vz(int(r[1], 16), 7) for r in ring])
        faelle.append(dict(name="%s %s" % (t[0], info.get("name", t[1])),
                           strom_i=lies_hex(os.path.join(p, "strom_i.hex"), 16),
                           strom_q=lies_hex(os.path.join(p, "strom_q.hex"), 16), ende=gi("ende"), bezug=bezug,
                           zaehlt=zaehlt, c16=gi("c16"), xn=gi("xn"), xm=gi("xm"), soll=soll_aus(Z)))
    return faelle


# ---------------------------------------------------------------------------------------------------- Modell
def worte_bytes(b):
    return [sum(int(b[4 * i + j]) << (8 * j) for j in range(4) if 4 * i + j < len(b)) for i in range((len(b) + 3) // 4)]


def soll_aus(Z, ring=None, tafel=3):
    """Sollwerte eines Tonsymbols aus den Feldern von ton_fest (empfange_ton/pruefvektoren oder Dateien; je Träger i)
    → dict: je (FFT-Platz b → Werte), set (Schwellen), paket (52 Byte), nd, ring ((m, F) oder None).
    C3.25: tafel = Tontafel der Tonnummern (Vorgabe 3); lns aus Z, wenn dort vorhanden (λ(NS) mit dem Zuschlag der
    Regel 2, ton_fest E-T13), sonst λ(NS)"""
    g = lambda k, i: int(Z[k][i])       # noqa: E731
    ton_von_i = TON_VON_I if tafel == 3 else [int(t) for t in tf.tontafel(tafel).traeger_ton]
    je = {}
    for i in range(tf.NT):
        d = g("delta", i)
        je[BIN[i]] = dict(y=(g("Y_r", i), g("Y_i", i)), e=g("E", i), lam_e=g("lam_e", i), sn=g("sn", i),
                          lam_sn=g("lam_sn", i), delta=d, a=g("A", i), n=g("N", i), m=g("M", i), erk=g("erkannt", i),
                          t=ton_von_i[i], peg=min(max((d * tf.KP + (1 << 15)) >> 16, 0), 255))
    ns = int(Z["NS"])
    st = dict(gt=int(bool(Z["gueltig"])), e_t=int(Z["e_t"]), ns=ns, fmax=int(Z["Fmax"]),
              lns=(int(Z["lns"]) if "lns" in Z else tf.lam1(ns)),
              nu=int(Z["nu"]), rb=int(Z["RB"]), lc=int(Z["LC"]), ln=int(Z["LN"]), lm=int(Z["LM"]), lmax=int(Z["lam_max"]))
    if ring is None and "ring_m" in Z:
        ring = ([int(v) for v in Z["ring_m"]], [int(v) for v in Z["ring_F"]])
    return dict(je=je, set=st, paket=[int(v) for v in Z["paket"]], nd=sum(v["erk"] for v in je.values()),
                ring=ring if st["gt"] else None)


def fenster_e_hi(si, sq, ende):
    """E[37:22] des Tonfensters wie hnap_rx_load: Σ i² + q² über die 64 Rohwerte"""
    e = sum(int(si[t]) ** 2 + int(sq[t]) ** 2 for t in range(ende - 63, ende + 1))
    return (e >> 22) & M16


def paket_worte(frame, sf, sym, paket, nd, e_hi, verloren):
    """Paket Typ 8 nach Naht §7.7: W0 … W5 und die 13 Nutzworte"""
    if verloren:
        return [(0xA7 << 24) | (8 << 20), (frame << 16) | (sf << 13) | (sym << 11) | ((sf & 1) << 7), 0, 0, 0, 1 << 4]
    w1 = (frame << 16) | (sf << 13) | (sym << 11) | ((1 if nd else 0) << 8) | ((sf & 1) << 7) | nd
    return [(0xA7 << 24) | (8 << 20) | 52, w1, 0, e_hi, 0, 0] + worte_bytes(paket)


def norm_w4(pg, pu):
    sh = max(0, int(pg | pu).bit_length() - 16)
    return (((pg >> sh) & 0xFFFF) << 16) | ((pu >> sh) & 0xFFFF)


def w3(tau9, e):
    t = tau9 & 0x1FF
    t16 = t | 0xFE00 if t & 0x100 else t
    return (t16 << 16) | (e & 0xFFFF)


F_LEN = (26, 43, 65, 86, 97, 130, 173, 195, 216, 260, 292, 325, 346, 390, 433)


def paket_soll(p):
    """Worte eines Datenpakets des ersten Eingangs (ng_rxq_pack.v Kopf; wie ng/tb/sw_rx/run_sw_rx.py)"""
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


def pack_saetze(rng):
    """Datenpakete des ersten Eingangs (Modus 1): der Treiber beginnt sie während einer Tonrechnung („warte“ = Zahl der
    Tonrechnungen bis dahin), sodass das Tonpaket auf den Paketbau wartet"""
    def daten(stufe, gut):
        ln = F_LEN[stufe]
        b = [int(v) for v in rng.integers(0, 256, ln - 2)]
        c = fx_crc.crc16(b)
        b += [c >> 8, c & 255]
        if not gut:
            b[3] ^= 0x40
        return b
    aus = []
    aus.append(dict(art=0, c=1, type=4, userid=9, stufe=14, frame=0x0F0F, sf=0, slot=0, rv=0, parity=0, cfo=0x80000000,
                    tau=255, rssi=0x8001, pg=0x00_0000_FFFF, pu=0x00_0000_0001, w5=(0x0009 << 16) | (1 << 12), its=1,
                    merker=0, bytes=daten(14, True), warte=2))
    aus.append(dict(art=0, c=1, type=4, userid=3, stufe=5, frame=0x1234, sf=5, slot=2, rv=1, parity=1, cfo=0xDEADBEEF,
                    tau=-5, rssi=0x0ABC, pg=0x12_3456_7890, pu=0x00_0001_2345, w5=(0x0003 << 16) | (5 << 7), its=7,
                    merker=1, bytes=daten(5, False), warte=3))
    aus.append(dict(art=1, c=1, type=4, userid=5, stufe=9, frame=0x0042, sf=6, slot=3, rv=2, parity=0, cfo=0x77777777,
                    tau=-256, rssi=0x1111, pg=0x1234, pu=0x10, w5=(0x0025 << 16) | (5 << 13) | (1 << 12) | (3 << 4),
                    its=3, merker=1, bytes=[], warte=2))
    aus.append(dict(art=0, c=1, type=4, userid=1, stufe=14, frame=0xFFFF, sf=3, slot=1, rv=3, parity=1, cfo=0x01020304,
                    tau=100, rssi=0xFFFF, pg=0xFF_FFFF_FFFF, pu=0x80_0000_0000, w5=0x0001_0580, its=20, merker=0,
                    bytes=daten(14, True), warte=4))
    return aus


# ---------------------------------------------------------------------------------------------------- Fälle
def fall_neu(name, si, sq, n, refs=(), ton=(tf.C16_VORGABE, tf.XN_VORGABE, tf.XM_VORGABE), art=0, leeren=True, sym=None,
             st_ent=None, en=1, rx_en=1, ev_idx=tf.B_SYM, base_idx=tf.B_SYM, ref_abst=REF_ABST, spaet=None, ev2=0,
             koll=False, verloren=False, soll=None, ev_verz=3, stoss=0, sj_verz=0):
    """Ein Fall des Prüfstands. si, sq: Abtaststrom (Listen s16); refs [(PU, e_ref, PG)]; spaet = ((PU, e, PG), Takt);
    base_idx = Beginn b des Tonsymbols im Strom (Fensterende b + 65); soll: Sollwerte aus Dateien (sonst Modell).
    Schlitz-Nachbild (C2.14): „nachbar“ = der Prüfstand stellt am eigenen Laderanschluss die Aufträge der Datenschlitze
    neben dem Tonsymbol (Fensterende − 68 und + 68) – bei jedem Fall mit Paket, dessen Strom beide Fenster enthält.
    stoss: 0 kein gezielter Zusammenstoß, 1 der Tonauftrag läuft, wenn das Rohfenster danach angefordert wird (sj_verz
    Takte später als üblich), 2 das Rohfenster danach läuft, wenn der Tonauftrag kommt."""
    if sym is None:
        sym = n & 1
    if st_ent is None:
        st_ent = ST_T2 if sym else ST_T1
    nachbar = art == 0 and not verloren and base_idx >= 66 and base_idx + 65 + 68 < len(si)
    assert nachbar or not stoss
    return dict(name=name, strom_i=[int(v) for v in si], strom_q=[int(v) for v in sq], n=n,
                refs=[(int(a) & M40, int(b) & 15, int(c) & M40) for a, b, c in refs], c16=int(ton[0]), xn=int(ton[1]),
                xm=int(ton[2]), art=art, leeren=bool(leeren), sym=(st_ent >> 6) & 3, st_ent=st_ent, en=en, rx_en=rx_en,
                ev_idx=ev_idx, base_idx=base_idx, ref_abst=ref_abst, spaet=spaet, ev2=ev2, koll=bool(koll),
                verloren=bool(verloren), frame=(0x0200 + 37 * n) & 0xFFFF, sf=(3 * n + 1) % 8, soll=soll, ev_verz=ev_verz,
                pause=40, nachbar=bool(nachbar), stoss=stoss, sj_verz=sj_verz)


def vektor_faelle(vek):
    """Fälle aus dem Vektorsatz. C2.14: im ersten Fall des Laufs kommt das Ereignis gleich mit der Freigabe des Stroms
    (ev_idx = −1), also VOR dem ersten Abtastwert nach dem Reset – rb_t_wr steht dann noch auf 0, und der Prüfling darf
    das Fenster nicht für vollständig halten (Merker rb_da_r; mit t0 nahe 2^32 wäre die Differenz sonst ≥ 0)."""
    return [fall_neu(v["name"] + (" [Ereignis vor dem ersten Abtastwert]" if n == 0 else ""), v["strom_i"], v["strom_q"],
                     n, refs=v["bezug"], ton=(v["c16"], v["xn"], v["xm"]), base_idx=v["ende"] - 65,
                     ev_idx=(-1 if n == 0 else v["ende"] - 65), soll=v["soll"])
            for n, v in enumerate(vek)]


def zusatzfaelle(n0):
    """Fälle, die der Vektorsatz nicht hat (fester Startwert); Sollwerte rechnet erwartungen() mit ton_fest"""
    rng = np.random.default_rng(20261128)
    wr = tf.welle_ref(rng, 8)
    aus = []
    n = [n0]

    def strom(sender, es_db):
        """Tonsymbol wie ton_fest.pruefvektoren: Sender [dict(maske, pegel_db, cfo_hz, versatz)] → (si, sq, g)"""
        teile = [dict(w=tf.welle_ton(s["maske"]), pegel_db=s.get("pegel_db", 0.0), cfo_hz=s.get("cfo_hz", 0.0),
                      versatz=s.get("versatz", 0)) for s in sender]
        g = float(tf.agc([s.get("pegel_db", 0.0) for s in sender] or [0.0], es_db))
        sr_, si_, _ = tf.kanal(teile, es_db, rng, 1, g)
        return sr_[0], si_[0], g

    def bezug(es_db, g, ref_es=10.0, signal=True):
        """PU, e_ref, PG einer UL-Referenz bei gleicher Verstärkung (signal = False: nur Rauschen)"""
        rt = [dict(w=wr, idx=rng.integers(0, 8, 1), pegel_db=ref_es - es_db,
                   cfo_hz=30.0 * (1.0 if rng.random() < 0.5 else -1.0))] if signal else []
        rr, ri, _ = tf.kanal(rt, es_db, rng, 1, g)
        PU, e, PG = tf.bezug_ref(rr, ri, tf.B_SYM, mit_pg=True)
        return int(PU[0]), int(e[0]), int(PG[0])

    def dazu(name, si, sq, **kw):
        aus.append(fall_neu(name, si, sq, n[0], **kw))
        n[0] += 1

    def maske(*toene):
        m = np.zeros(tf.NT, dtype=bool)
        m[list(toene)] = True
        return m

    es = 8.0
    # Folge ohne Leeren: T1 (Art F, Ton 2) mit 8 Referenzen, dann T2 (Art E mit SR) mit zwei weiteren, davon eine ohne
    # Signal (wird gegen den gefüllten Ring abgelehnt)
    si, sq, g = strom([dict(maske=maske(2))], es)
    dazu("folge_t1 (8 Referenzen, Ton 2)", si, sq, refs=[bezug(es, g) for _ in range(8)], sym=0)
    si, sq, _ = strom([dict(maske=tf.quittungsmaske("E", [1, 1, 1, 1], [1, 0, 1, 1], sr=True, sr_ton=22))], es)
    dazu("folge_t2 (Ring läuft weiter, Referenz ohne Signal)", si, sq, refs=[bezug(es, g), bezug(es, g, signal=False)],
         leeren=False, sym=1)
    # späte Referenz: im Takt von t_fft_done (zählt), einen Takt danach (zählt erst für das nächste Symbol)
    si, sq, _ = strom([dict(maske=maske(1), cfo_hz=40.0)], es)
    dazu("spaet_0 (Referenz im Takt von t_fft_done zählt)", si, sq, leeren=False, spaet=(bezug(es, g, ref_es=16.0), 0))
    si, sq, _ = strom([dict(maske=maske(4, 9))], es)
    dazu("spaet_1 (Referenz einen Takt danach zählt noch nicht)", si, sq, leeren=False, spaet=(bezug(es, g, ref_es=4.0), 1))
    si, sq, _ = strom([dict(maske=maske(4, 9))], es)
    dazu("nach_spaet (die späte Referenz steht jetzt im Ring)", si, sq, leeren=False)
    # dichte Referenzen: 16 Stück im Abstand von 3 Takten (gesetzte Werte mit verschiedenen e_ref). Eingearbeitet wird
    # die erste (Takt 0) und die nächste, die nach deren 41 Takten kommt (Nr. 14 bei Takt 42); alle anderen verfallen.
    si, sq, _ = strom([dict(maske=maske(0, 6, 43))], 12.0)
    dichte = [(40000 + 9973 * k, (3 * k + 2) % 7, 10 ** 7 + 12345 * k) for k in range(16)]
    dichte[14] = (3 << 22, 1, 1 << 36)
    dazu("dicht (16 Referenzen im Abstand von 3 Takten)", si, sq, refs=dichte, ref_abst=2)
    # Annahmegrenze: Ring aus PU = 2^20 (NS = 2^18, F = 5 → Grenze λ(PG) = 256·21); PG = 2^21 − 1 liegt mit dem Überlauf
    # der Mantisse genau auf der Grenze (angenommen), PG = 2^21 − 2^12 einen Schritt darunter (abgelehnt)
    si, sq, _ = strom([dict(maske=maske(5, 22))], 15.0)
    dazu("annahme_grenze (PG = 2^21 − 1 angenommen, 2^21 − 2^12 abgelehnt)", si, sq,
         refs=[(1 << 20, 0, 1 << 30), (1 << 20, 0, (1 << 21) - 1), (777, 0, (1 << 21) - (1 << 12))])
    # eine einzige Referenz ohne Signal füllt den leeren Ring
    si, sq, g = strom([dict(maske=maske(7))], 3.0)
    dazu("eine_referenz (ohne Signal, füllt den leeren Ring)", si, sq, refs=[bezug(3.0, g, signal=False)])
    # Fenster verloren: das Ereignis kommt, wenn das Fensterende 300 Abtastwerte zurückliegt (Ringpuffer 256)
    r_i = rng.integers(-3000, 3001, 520)
    r_q = rng.integers(-3000, 3001, 520)
    dazu("verloren (Fensterende 300 Abtastwerte vor dem Ereignis)", r_i, r_q, refs=[bezug(es, 1000.0)], ev_idx=450,
         base_idx=85, verloren=True)
    # Ereignis lange nach dem Fenster (150 Abtastwerte nach dem Symbolbeginn): Fenster noch im Ringpuffer
    si, sq, g = strom([dict(maske=maske(3, 12), pegel_db=3.0)], 10.0)
    dazu("ereignis_spaet (150 Abtastwerte nach dem Symbolbeginn)", si, sq, refs=[bezug(10.0, g) for _ in range(3)],
         ev_idx=250)
    # zweites Ereignis während des laufenden Auftrags (im Warten auf das Fenster bzw. später): übergangen
    si, sq, g = strom([dict(maske=maske(0, 1))], 10.0)
    dazu("zweites_ereignis_700 (übergangen)", si, sq, refs=[bezug(10.0, g) for _ in range(2)], ev2=700)
    si, sq, _ = strom([dict(maske=maske(6))], 10.0)
    dazu("zweites_ereignis_9600 (übergangen)", si, sq, leeren=False, ev2=9600)
    # Zusammenstoß: der zweite Auftraggeber fordert den Lader im selben Takt an und geht vor
    si, sq, _ = strom([dict(maske=maske(2, 3))], 10.0)
    dazu("zusammenstoss (zweiter Auftraggeber im selben Takt)", si, sq, leeren=False, koll=True)
    # Stille: en = 0 (auch die Referenzen verfallen, der Ring ist danach leer), rx_en = 0, falscher Typ, Tonsymbol 2
    si, sq, g = strom([dict(maske=maske(0))], 20.0)
    dazu("still_en_0", si, sq, refs=[bezug(20.0, g)], art=1, leeren=False, en=0)
    dazu("nach_en_0 (Ring leer: Paket ohne Rauschbezug)", si, sq, leeren=False)
    dazu("still_rx_en_0", si, sq, refs=[bezug(20.0, g)], art=1, rx_en=0)
    dazu("nach_rx_en_0 (die Referenz von eben zählt)", si, sq, leeren=False)
    for ent, text in ((0xB0C, "Typ 11"), (0xC0C, "Typ 12"), (0xE4C, "Typ 14"), (0xD8C, "Tonsymbol 2"), (0xDCC, "Tonsymbol 3")):
        dazu("still_%s" % text, si, sq, art=1, leeren=False, st_ent=ent)
    # ------------------------------------------------------------------------------------------------ Zusatz C2.14
    # (hinten angehängt: die Zufallsfolge und die Nummern der Fälle davor bleiben, wie C2.10 sie geschrieben hat)
    # späte Referenz mitten in der Tonrechnung (Durchgang A bzw. B): sie wartet das Ende der Rechnung ab, stört sie
    # nicht und steht erst im Ring des nächsten Symbols
    si, sq, g = strom([dict(maske=maske(2, 30))], es)
    dazu("spaet_300 (Referenz im Durchgang A wartet die Rechnung ab)", si, sq, refs=[bezug(es, g) for _ in range(3)],
         spaet=(bezug(es, g, ref_es=14.0), 300))
    si, sq, _ = strom([dict(maske=maske(11))], es)
    dazu("spaet_700 (Referenz im Durchgang B wartet die Rechnung ab)", si, sq, leeren=False,
         spaet=(bezug(es, g, ref_es=6.0), 700))
    si, sq, _ = strom([dict(maske=maske(11))], es)
    dazu("nach_spaet_700 (beide späten Referenzen stehen im Ring)", si, sq, leeren=False)
    # höchstes Pegelbyte und Rauschpegel an der unteren Klemme bei GÜLTIGEM Ring: reiner Ton mit Vollausschlag (Betrag
    # 32 767, e_t = 0) auf dem FFT-Platz von Ton 3; Rauschbezug aus einer winzigen Referenz (PU = 3, e_ref = 14 → F = −28,
    # ν_roh = −9 440 → ν = −512). Höher kommt ein Pegelbyte mit einem reinen Ton nicht (obere Begrenzung 255: abdeckung())
    wk = 2.0 * np.pi * BIN[int(tf.TON_TRAEGER[3])] * np.arange(tf.L_STROM) / 64.0 + 0.3
    dazu("pegel_hoechst (Vollausschlag, ν an der Klemme −512 bei gültigem Ring)", np.round(32767.0 * np.cos(wk)),
         np.round(32767.0 * np.sin(wk)), refs=[(3, 14, 1 << 30)])
    # T1 zwischen dem letzten Datensymbol von U0 und dem Referenzsymbol von U1 DESSELBEN starken Senders, OHNE Rauschen
    # (Es/N0 90 dB), kein Ton gesendet; Rauschbezug aus 8 ebenso rauschfreien Referenzen dieses Senders. Befund C2.11
    # („falsche Töne in T1 der rauschfreien Zusatzprobe“, bis 9 Töne, W3 = 0): das Modell selbst meldet hier Töne – der
    # Auslauf des Sendetiefpasses der Nachbarsymbole liegt weit über dem Rauschbezug, der ohne Rauschen nur aus Rundung
    # und Lecken besteht (C2.2, ton_c2.txt Teil D3/M; Abhilfe ist die Pegelprobe H17 der MAC). Geprüft wird: RTL = Modell.
    # Startwerte so gewählt, dass das Modell 8, 14 bzw. 1 Ton meldet (Zahlen in ergebnis.txt „Befund T1“).
    for kurz, start_, cfo in (("a", 1017, 0.0), ("b", 1001, 97.0), ("c", 1002, 0.0)):
        t1_i, t1_q, rf = t1_strom(start_, cfo)
        dazu("t1_rauschfrei_%s (T1 zwischen U0 und U1 eines Senders, %d Hz, ohne Rauschen)" % (kurz, cfo), t1_i, t1_q,
             refs=rf, sym=0)
    # Datenschlitz daneben, gezielter Zusammenstoß am Lader: das Ereignis kommt erst mit dem letzten Wert des Fensters
    # des Referenzsymbols danach (133 Abtastwerte nach dem Symbolbeginn). stoss = 1: der Tonauftrag läuft, das
    # Schlitz-Nachbild fordert sein Rohfenster 20 Takte später an und wartet; stoss = 2: das Rohfenster läuft, der
    # Tonauftrag kommt 100 Takte später, wartet und geht dann dem FFT-Auftrag des Schlitzes vor (fremd vor eigen).
    si, sq, g = strom([dict(maske=maske(4))], 10.0)
    dazu("nachbar_stoss_ton (Tonauftrag läuft, Rohfenster des Schlitzes danach wartet)", si, sq,
         refs=[bezug(10.0, g) for _ in range(2)], ev_idx=tf.B_SYM + 133, ev_verz=0, stoss=1, sj_verz=20)
    si, sq, _ = strom([dict(maske=maske(9))], 10.0)
    dazu("nachbar_stoss_schlitz (Rohfenster läuft, Tonauftrag wartet, dann wartet der FFT-Auftrag)", si, sq,
         leeren=False, ev_idx=tf.B_SYM + 133, ev_verz=100, stoss=2)
    return aus


def t1_strom(start, cfo, es=90.0):
    """Leeres T1 zwischen dem letzten Datensymbol von U0 und dem Referenzsymbol von U1 desselben Senders (Pegel 0 dB,
    Ablage cfo, tf.welle_daten) bei Es/N0 es, dazu 8 Referenzen dieses Senders bei gleicher Verstärkung
    → (strom_i, strom_q, [(PU, e_ref, PG)])"""
    r2 = np.random.default_rng(start)
    wr2 = tf.welle_ref(r2, 8)
    g2 = float(tf.agc([0.0], es))
    sr_, si_, _ = tf.kanal([dict(w=tf.welle_daten(r2, 1), pegel_db=0.0, cfo_hz=cfo)], es, r2, 1, g2)
    rf = []
    for _ in range(8):
        rr, ri, _ = tf.kanal([dict(w=wr2, idx=r2.integers(0, 8, 1), pegel_db=0.0, cfo_hz=cfo)], es, r2, 1, g2)
        PU, e_, PG = tf.bezug_ref(rr, ri, tf.B_SYM, mit_pg=True)
        rf.append((int(PU[0]), int(e_[0]), int(PG[0])))
    return sr_[0], si_[0], rf


def t1_statistik():
    """Nur das Modell ton_fest: wie oft meldet es in einem leeren T1 neben dem eigenen Sender Töne (20 Startwerte je
    Zeile, NG_TON-Vorgabe)? → Zeilen für ergebnis.txt „Befund T1“"""
    zeilen = []
    for es in (90.0, 34.0, 20.0):
        for cfo in (0.0, 97.0):
            nsym, tmax, pegel = 0, 0, []
            for start in range(1000, 1020):
                si, sq, rf = t1_strom(start, cfo, es)
                bz = tf.Rauschbezug(1)
                for a, b, c in rf:
                    bz.neu(np.array([a]), np.array([b]), np.array([c]))
                Z = tf.empfange_ton(np.array([si], dtype=np.int64), np.array([sq], dtype=np.int64), tf.ENDE, bz)
                t = np.nonzero(Z["maske"][0])[0]
                nsym += 1 if len(t) else 0
                tmax = max(tmax, len(t))
                pegel += [int(Z["pegel"][0][k]) for k in t]
            zeilen.append("Modell allein, 20 Startwerte, Es/N0 %2d dB, Ablage %2d Hz: %2d Symbole mit Tönen, höchstens %2d "
                          "Töne je Symbol, Pegelbytes %s" % (es, cfo, nsym, tmax, "%d … %d" % (min(pegel), max(pegel))
                                                              if pegel else "–"))
    return zeilen


def abdeckung(faelle, erw):
    """Was der Fallsatz abdeckt (aus den Sollwerten, also unabhängig vom Prüfling) → (Zeilen, ok, Befundzeilen T1).
    Obere Begrenzung des Pegelbytes: Δ ≤ λ(2^36 − 1) − NU_MIN = 9 216 + 512, also P ≤ (9 728·1 541 + 2^15) >> 16 = 229
    < 255 – die Klemme auf 255 ist mit E (u36) und ν ≥ −512 von keinem Eingang erreichbar (im Modell und im RTL)."""
    p_grenze = ((tf.lam1((1 << 36) - 1) - tf.NU_MIN) * tf.KP + (1 << 15)) >> 16
    n_pkt = n_kurz = n_abg = f_abg = n_ung = n_neg = n_m1 = n_0 = n_klemme = n_spr = 0
    p_max, nd_max, ets = 0, 0, set()
    befund = []
    for f, e in zip(faelle, erw):
        abg = sum(1 for a in e["refs"] if not a)
        n_abg += abg
        f_abg += 1 if abg else 0
        s = e["soll"]
        if s is None:
            continue
        n_pkt += 1
        st = s["set"]
        ets.add(st["e_t"])
        if not st["gt"]:
            n_ung += 1
            continue
        if f["leeren"] and f["spaet"] is None and 1 <= sum(e["refs"]) < tf.N_REF:
            n_kurz += 1
        roh = [(v["delta"] * tf.KP + (1 << 15)) >> 16 for v in s["je"].values()]
        n_neg += sum(1 for r in roh if r < 0)
        n_m1 += sum(1 for r in roh if r == -1)
        n_0 += sum(1 for r in roh if r == 0)
        p_max = max(p_max, max(s["paket"][6:50]))
        nd_max = max(nd_max, s["nd"])
        n_klemme += 1 if st["nu"] == tf.NU_MIN else 0
        n_spr += 1 if s["ring"] and max(s["ring"][1]) - min(s["ring"][1]) >= 16 else 0
        if f["name"].startswith("t1_rauschfrei"):
            toene = sorted(v["t"] for v in s["je"].values() if v["erk"])
            peg = [s["paket"][6 + t] for t in toene]
            befund.append("%s: %d Töne %s, Pegelbytes %s (0,5 dB), e_t %d, ν %d, Fensterenergie E[37:22] = %d"
                          % (f["name"].split(" ")[0], len(toene), toene, peg, st["e_t"], st["nu"],
                             fenster_e_hi(f["strom_i"], f["strom_q"], f["base_idx"] + 65)))
    zeilen = ["%d Fälle mit gerechnetem Paket, davon %d mit gültig = 0 (Paket 52 × 0)" % (n_pkt, n_ung),
              "Ring aus weniger als 8 angenommenen Referenzen: %d Fälle; abgelehnte Referenzen: %d in %d Fällen; "
              "Spreizung der F im Ring ≥ 16: %d Fälle" % (n_kurz, n_abg, f_abg, n_spr),
              "Pegel an der unteren Begrenzung (Wert < 0 → Byte 0): %d Träger, davon genau −1: %d; Wert genau 0: %d"
              % (n_neg, n_m1, n_0),
              "höchstes Pegelbyte in einem Paket: %d; obere Begrenzung 255 nicht erreichbar (höchstens %d bei E < 2^36 und "
              "ν ≥ %d)" % (p_max, p_grenze, tf.NU_MIN),
              "Rauschpegel an der Klemme ν = %d bei gültigem Ring: %d Fälle; e_t = %s; bis %d Töne je Symbol"
              % (tf.NU_MIN, n_klemme, ",".join(str(x) for x in sorted(ets)), nd_max)]
    ok = (n_ung >= 2 and n_kurz >= 5 and n_abg >= 5 and f_abg >= 3 and n_spr >= 1 and n_neg >= 100 and n_m1 >= 1
          and n_0 >= 1 and p_max >= 200 and p_grenze < 255 and n_klemme >= 1 and len(befund) == 3
          and all(" 0 Töne" not in b for b in befund))
    return zeilen, ok, befund


def erwartungen(faelle, regel=1, tafel=3):
    """Sollwerte je Fall über die Fallfolge (Ring des Prüflings läuft weiter): Liste von dict(still, refs (Annahmen in
    der Reihenfolge der Entscheidungen), ev (Annahme je Ereignis), pkt (Paketworte) oder None, soll (soll_aus) oder
    None, verloren). Zeitregel E4: eine Referenz wird übergangen, solange die vorige den Eingang belegt.
    C3.25: regel = 2 rechnet den Ring nach ton_fest E-T11 … E-T13 und liefert zusätzlich r2 = je entschiedener Referenz
    (ohne Signal, stark, Neubeginn, art, zs, n – die letzten drei VOR der Referenz, wie der Prüfstand sie in der Zeile R2
    mitschreibt), zustand (art, zs, n, n_os des Rings beim Tonsymbol) und soll["ring_os"]; tafel = Tontafel."""
    bz = tf.Rauschbezug(1, regel=regel)
    aus = []
    for f in faelle:
        if f["leeren"] or not f["en"]:
            bz = tf.Rauschbezug(1, regel=regel)
        r2 = []

        def neu(r):
            davor = (int(bz.art[0]), int(bz.zs[0]), int(bz.n[0]))
            an = int(bool(bz.neu(np.array([r[0]]), np.array([r[1]]), np.array([r[2]]))[0]))
            if regel == 2:
                kl = int(bz.kl[0])
                r2.append((int(kl == tf.KL_OHNE), int(kl == tf.KL_STARK), int(an and int(bz.n[0]) == 1)) + davor)
            return an
        refs = []
        if f["en"]:
            t, frei = 0, 0
            for r in f["refs"]:
                if t >= frei:
                    an = neu(r)
                    refs.append(an)
                    frei = t + (T_REF_AN if an else T_REF_AB)
                t += 1 + f["ref_abst"]
        typ13 = ((f["st_ent"] >> 8) & 15) == 13 and ((f["st_ent"] >> 6) & 3) <= 1
        ang = bool(f["en"] and f["rx_en"] and typ13)
        e = dict(still=not ang, refs=refs, ev=[int(ang)] + ([0] if f["ev2"] else []), pkt=None, soll=None,
                 verloren=f["verloren"])
        if regel == 2:
            e["r2"] = r2                                    # dieselbe Liste: späte Referenzen kommen unten noch dazu
        if ang and f["verloren"]:
            e["pkt"] = paket_worte(f["frame"], f["sf"], f["sym"], [], 0, 0, True)
        elif ang:
            if f["spaet"] is not None and f["spaet"][1] == 0:
                refs.append(neu(f["spaet"][0]))
            ende = f["base_idx"] + 65
            if f["soll"] is not None:
                s = f["soll"]
            else:
                Z = tf.empfange_ton(np.array([f["strom_i"]], dtype=np.int64), np.array([f["strom_q"]], dtype=np.int64),
                                    ende, bz, f["c16"], f["xn"], f["xm"], tafel=tafel)
                s = soll_aus({k: (v[0] if np.ndim(v) >= 1 else v) for k, v in Z.items()},
                             ring=(bz.m[0].tolist(), bz.F[0].tolist()), tafel=tafel)
                if regel == 2:
                    s["ring_os"] = [int(o) for o in bz.os[0]] if s["ring"] is not None else None
            if regel == 2:
                e["zustand"] = dict(art=int(bz.art[0]), zs=int(bz.zs[0]), n=int(bz.n[0]), n_os=int(bz.os[0].sum()))
            e["soll"] = s
            e["pkt"] = paket_worte(f["frame"], f["sf"], f["sym"], s["paket"], s["nd"],
                                   fenster_e_hi(f["strom_i"], f["strom_q"], ende), False)
            if f["spaet"] is not None and f["spaet"][1] != 0:
                refs.append(neu(f["spaet"][0]))
        aus.append(e)
    return aus


def lauf_dateien(ordner, faelle, packs, modus, seed):
    """faelle.hex, ref.hex, strom.hex, pack.hex für einen Lauf → Zahl der Abtastwerte"""
    os.makedirs(ordner, exist_ok=True)
    rng = np.random.default_rng([5160, seed])
    worte, refw, strom = [], [], []
    for f in faelle:
        s0 = len(strom)
        strom += [((int(a) & M16) << 16) | (int(b) & M16) for a, b in zip(f["strom_i"], f["strom_q"])]
        r0 = len(refw) // 4
        alle = list(f["refs"]) + ([f["spaet"][0]] if f["spaet"] is not None else [])
        for pu, er, pg in alle:
            refw += [pu, pg, er, 0]
        ev_verz = f["ev_verz"]
        # Modus 1: das Ereignis kommt zufällig verzögert (hnap_slotctl_bs beschäftigt) – nur bei schlichten Fällen
        schlicht = f["art"] == 0 and not (f["spaet"] or f["ev2"] or f["koll"] or f["verloren"]) and f["ev_idx"] == f["base_idx"]
        if modus == 1 and schlicht:
            ev_verz = int(rng.integers(0, 18000))   # bis über das Fenster des Referenzsymbols danach (17 152 Takte)
        flags = int(f["leeren"]) | (int(f["koll"]) << 1) | ((1 if f["ev2"] else 0) << 2) | (int(f["nachbar"]) << 3)
        kopf = [f["art"], flags, f["st_ent"], f["frame"], f["sf"], f["c16"] | (f["xn"] << 8) | (f["xm"] << 16), f["rx_en"],
                f["en"], s0, len(f["strom_i"]), f["ev_idx"], f["base_idx"], len(f["refs"]), r0, f["ref_abst"],
                0 if f["spaet"] is None else 1, 0 if f["spaet"] is None else f["spaet"][1], ev_verz, f["ev2"], f["n"],
                f["pause"], f["sj_verz"]]
        worte += kopf + [0] * (FW - len(kopf))
    assert len(faelle) <= MAXF and len(refw) // 4 <= MAXREF and len(strom) <= MAXSTROM
    open(os.path.join(ordner, "faelle.hex"), "w").write(hex64(worte))
    open(os.path.join(ordner, "ref.hex"), "w").write(hex64(refw or [0]))
    open(os.path.join(ordner, "strom.hex"), "w").write("".join("%08X\n" % v for v in strom))
    worte = []
    for p in packs:
        kopf = [p["art"], p["c"], p["type"], p["userid"], p["stufe"], p["frame"], p["sf"], p["slot"], p["rv"],
                p["parity"], p["cfo"], p["tau"] & 0x1FF, p["rssi"], p["pg"], p["pu"], p["w5"], len(p["bytes"]), p["its"],
                p["merker"], p["warte"]] + [0] * 12
        worte += kopf + list(p["bytes"]) + [0] * (PW - 32 - len(p["bytes"]))
    open(os.path.join(ordner, "pack.hex"), "w").write(hex64(worte or [0]))
    return len(strom)


# ---------------------------------------------------------------------------------------------------- Mitschrift
def lies_aus(pfad):
    d = dict(EV={}, REF={}, SET={}, RING={}, Y={}, E={}, LMAX={}, B={}, PKT=[], T={}, CNT={}, STILL={}, ZJ=[], PROT=[],
             WD=[], SJ={}, R2={}, RING_OS={})
    for z in open(pfad, errors="replace"):
        t = z.split()
        if not t:
            continue
        try:
            k = t[0]
            if k == "EV":
                d["EV"].setdefault(int(t[1]), []).append((int(t[2]), int(t[3])))
            elif k == "REF":
                d["REF"].setdefault(int(t[1]), []).append(int(t[3]))
            elif k == "R2":                         # C3.25: Fall → [(ohne Signal, stark, Neubeginn, art, zs, n)]
                d["R2"].setdefault(int(t[1]), []).append(tuple(int(x) for x in t[3:9]))
            elif k == "SET":
                h = [int(x, 16) for x in t[5:13]]
                d["SET"][int(t[1])] = dict(takt=int(t[2]), gt=int(t[3]), e_t=int(t[4]), ns=h[0], fmax=vz(h[1], 7), lns=h[2],
                                           nu=vz(h[3], 16), rb=h[4], lc=vz(h[5], 16), ln=h[6], lm=h[7])
            elif k == "RING":
                w = [int(x, 16) for x in t[3:11]]
                d["RING"][int(t[1])] = ([x & M16 for x in w], [vz(x >> 16, 7) for x in w])
                d["RING_OS"][int(t[1])] = [(x >> 23) & 1 for x in w]        # C3.25: Merker „ohne Signal“ (Regel 2)
            elif k == "Y":
                d["Y"].setdefault(int(t[1]), {})[int(t[2])] = (vz(int(t[3], 16), 18), vz(int(t[4], 16), 18))
            elif k == "E":
                d["E"].setdefault(int(t[1]), {})[int(t[2])] = (int(t[3], 16), int(t[4], 16))
            elif k == "LMAX":
                d["LMAX"][int(t[1])] = int(t[2], 16)
            elif k == "B":
                d["B"].setdefault(int(t[1]), {})[int(t[2])] = dict(
                    t=int(t[3]), sn=int(t[4], 16), lam_sn=int(t[5], 16), delta=vz(int(t[6], 16), 16), a=int(t[7]),
                    n=int(t[8]), m=int(t[9]), erk=int(t[10]), peg=int(t[11], 16))
            elif k == "PKT":
                d["PKT"].append((int(t[1]), [int(x, 16) for x in t[3:]]))
            elif k == "T":
                d["T"][int(t[1])] = [int(x) for x in t[2:11]]
            elif k == "CNT":
                d["CNT"][int(t[1])] = [int(x) for x in t[2:5]]
            elif k == "STILL":
                d["STILL"][int(t[1])] = int(t[2])
            elif k == "ZJ":
                d["ZJ"].append((int(t[1]), int(t[2]), int(t[3]), int(t[4])))
            elif k == "SJ":                         # Fall → [(k, t_fenster, t_anforderung, t_annahme, t_fertig, ok, werte)]
                d["SJ"].setdefault(int(t[1]), []).append(tuple(int(x) for x in t[2:9]))
            elif k == "PROT":
                d["PROT"].append(z.strip())
            elif k == "WD":
                d["WD"].append(" ".join(t[1:]))
        except (ValueError, IndexError):
            d["PROT"].append("Zeile nicht lesbar: " + z.strip()[:80])
    return d


ARTEN = (("ereignis", "Ereignis angenommen bzw. übergangen (Typ 13, Tonsymbol 0/1, en, rx_en, laufender Auftrag)"),
         ("y", "Y = sat18(rshr(X, 5)) je Träger (E-T2; Fenster, Lader ohne Mischung, FFT)"),
         ("e", "E = Yr² + Yi² und λ(E) je Träger (E-T3, E-T6)"),
         ("nachbar", "Nachbarsumme SN und λ(SN) je Träger (E-T9)"),
         ("delta", "Abstand Δ je Träger (E-T8)"),
         ("anm", "Kriterien A, N, M, erkannt, Tonnummer und Pegel je Träger (E-T9, E-T10)"),
         ("schwellen", "gültig, e_t, NS, F_max, λ(NS), ν, RB, ΛC, ΛN, ΛM, λmax (E-T5, E-T7, E-T9)"),
         ("ring", "Rauschring (8 Worte, Platz 0 zuerst) und Annahme je Referenz (E-T4)"),
         ("paket", "Paket Typ 8 Wort für Wort (Kopf W0–W5, Maske, Pegel, Rauschbezug; verloren: len 0)"),
         ("zaehler", "cnt_ton je Fall = erkannte Töne; 64 FFT-Werte je Auftrag"),
         ("still", "nicht angenommenes Ereignis: kein Auftrag, kein Paket, kein Zählerpuls"),
         ("pack", "Datenpakete des ersten Eingangs von ng_rxq_pack (stoer)"),
         ("lader", "Lader geteilt: zweiter Auftraggeber bedient, Vorrang beim Zusammenstoß"),
         ("schlitz", "Datenschlitze daneben (Nachbild am eigenen Laderanschluss): bedient, kein Fensterfehler, Wartezeit"))
ARTEN_REAL = ("ereignis", "y", "e", "nachbar", "delta", "anm", "schwellen", "ring", "paket", "zaehler", "still", "lader",
              "schlitz")


def vergleiche(faelle, erw, packs, d, stoer=False):
    """→ dict art → [Prüfungen, Fehler, erster Fall]"""
    erg = {k: [0, 0, None] for k, _ in ARTEN}

    def zaehle(k, ok, wo):
        e = erg[k]
        e[0] += 1
        if not ok:
            e[1] += 1
            if e[2] is None:
                e[2] = wo
    ton = [p for p in d["PKT"] if (p[1][0] >> 24) == 0xA7 and ((p[1][0] >> 20) & 15) == 8]
    andere = [p for p in d["PKT"] if not ((p[1][0] >> 24) == 0xA7 and ((p[1][0] >> 20) & 15) == 8)]
    it = 0
    for f, e in zip(faelle, erw):
        n = f["n"]
        wo = "%d %s" % (n, f["name"])
        zaehle("ereignis", [a for _, a in d["EV"].get(n, [])] == e["ev"], wo)
        zaehle("ring", d["REF"].get(n, []) == e["refs"], wo + " (Annahme der Referenzen)")
        if e["still"]:
            zaehle("still", d["STILL"].get(n) == 0 and d["CNT"].get(n, [None])[0] == 0 and n not in d["SET"], wo)
            continue
        pk = ton[it] if it < len(ton) else None
        it += 1
        zaehle("paket", pk is not None and pk[1] == e["pkt"], wo)
        if e["verloren"]:
            zaehle("zaehler", d["CNT"].get(n, [None])[0] == 0 and n not in d["SET"], wo)
            continue
        s = e["soll"]
        y, ee, bb = d["Y"].get(n, {}), d["E"].get(n, {}), d["B"].get(n, {})
        for b, v in s["je"].items():
            wb = wo + " Platz %d" % b
            zaehle("y", y.get(b) == v["y"], wb)
            zaehle("e", ee.get(b) == (v["e"], v["lam_e"]), wb)
            q = bb.get(b)
            zaehle("nachbar", q is not None and (q["sn"], q["lam_sn"]) == (v["sn"], v["lam_sn"]), wb)
            zaehle("delta", q is not None and q["delta"] == v["delta"], wb)
            zaehle("anm", q is not None and (q["a"], q["n"], q["m"], q["erk"], q["t"], q["peg"]) ==
                   (v["a"], v["n"], v["m"], v["erk"], v["t"], v["peg"]), wb)
        zaehle("e", len(ee) == tf.NT and len(bb) == tf.NT, wo + " (Zahl der Träger)")
        st = dict(d["SET"].get(n, {}))
        st.pop("takt", None)
        st["lmax"] = d["LMAX"].get(n)
        zaehle("schwellen", st == s["set"], wo)
        if s["ring"] is not None:
            zaehle("ring", d["RING"].get(n) == (list(s["ring"][0]), list(s["ring"][1])), wo + " (Ringinhalt)")
        c = d["CNT"].get(n, [None, None, None])
        zaehle("zaehler", c[0] == s["nd"] and c[2] == 64, wo)
        if f["nachbar"]:
            # Schlitz-Nachbild: drei Aufträge (Datensymbol davor, Rohfenster und FFT-Fenster des Referenzsymbols danach),
            # jeder bedient, Fenster gültig (kein Fensterfehler), 64 Werte
            sj = {q[0]: q for q in d["SJ"].get(n, [])}
            zaehle("schlitz", len(d["SJ"].get(n, [])) == 3 and sorted(sj) == [0, 1, 2]
                   and all(q[5] == 1 and q[6] == 64 for q in sj.values()), wo + " (bedient, Fenster gültig, 64 Werte)")
            if not stoer and sorted(sj) == [0, 1, 2]:
                # ohne Zufallsaufträge: kein Auftrag wartet (Annahme im Takt nach der Anforderung), außer dem einen, der
                # im gezielten Zusammenstoß hinter dem Tonauftrag steht – höchstens NACHBAR_FRIST Takte
                hinter = {1: 1, 2: 2}.get(f["stoss"])
                for k in (0, 1, 2):
                    wz = sj[k][3] - sj[k][2]
                    if k == hinter:
                        zaehle("schlitz", 850 < wz <= NACHBAR_FRIST, wo + " (Auftrag %d wartet %d Takte hinter dem "
                               "Tonauftrag)" % (k, wz))
                    else:
                        zaehle("schlitz", 0 < wz <= 2, wo + " (Auftrag %d wartet %d Takte)" % (k, wz))
                if f["stoss"] == 2:
                    t = d["T"].get(n, [0] * 9)
                    zaehle("schlitz", t[3] - t[2] > 300, wo + " (Tonauftrag wartet auf das Rohfenster des Schlitzes)")
        if f["koll"] and not stoer:
            # gezielter Zusammenstoß (im Modus 1 kann der zweite Auftraggeber in diesem Takt schon beschäftigt sein):
            # Z fordert im Takt von t_ld_valid an, wird zuerst bedient, der Tonauftrag wartet dessen Lauf mit FFT ab
            t = d["T"].get(n, [0] * 9)
            zj = [z for z in d["ZJ"] if z[1] == t[2]]
            zaehle("lader", len(zj) == 1 and zj[0][2] < t[3] and t[3] - t[2] > 400, wo + " (Zusammenstoß)")
    zaehle("paket", it == len(ton), "Zahl der Pakete Typ 8: %d, erwartet %d" % (len(ton), it))
    if stoer:
        for i, p in enumerate(packs):
            zaehle("pack", i < len(andere) and andere[i][1] == paket_soll(p), "Satz %d" % i)
        zaehle("pack", len(andere) == len(packs), "Zahl der Datenpakete %d, Soll %d" % (len(andere), len(packs)))
        zaehle("lader", len(d["ZJ"]) >= 20, "Aufträge des zweiten Auftraggebers: %d" % len(d["ZJ"]))
        warten = [t[3] - t[2] for t in d["T"].values() if t[2] and t[3]]
        zaehle("lader", bool(warten) and max(warten) > 100, "kein Tonauftrag wartete auf den Lader")
        wp = [t[7] - t[6] for t in d["T"].values() if t[6] and t[7]]
        zaehle("pack", bool(wp) and max(wp) > 100, "kein Tonpaket wartete auf den Paketbau")
    else:
        zaehle("paket", not andere, "%d fremde Pakete" % len(andere))
    return erg


def soll_mitschrift(faelle, erw, packs, pfad, stoer=False):
    """Mitschrift, wie ein fehlerfreier Prüfling sie schreibt (für --trocken)"""
    z = []
    t = 1000
    for f, e in zip(faelle, erw):
        n = f["n"]
        for a in e["ev"]:
            z.append("EV %d %d %d" % (n, t, a))
        for a in e["refs"]:
            z.append("REF %d %d %d" % (n, t, a))
        for x in e.get("r2", []):
            z.append("R2 %d %d %d %d %d %d %d %d" % ((n, t) + tuple(x)))
        if e["still"]:
            z.append("STILL %d 0" % n)
            z.append("T %d 0 0 0 0 0 0 0 0 0" % n)
            z.append("CNT %d 0 0 0" % n)
            continue
        if not e["verloren"]:
            s = e["soll"]
            st = s["set"]
            for b, v in s["je"].items():
                z.append("Y %d %d %05x %05x" % (n, b, v["y"][0] & 0x3FFFF, v["y"][1] & 0x3FFFF))
            z.append("SET %d %d %d %d %05x %02x %04x %04x %04x %04x %04x %04x" % (
                n, t, st["gt"], st["e_t"], st["ns"], st["fmax"] & 0x7F, st["lns"], st["nu"] & M16, st["rb"],
                st["lc"] & M16, st["ln"], st["lm"]))
            if s["ring"] is not None:
                os_ = s.get("ring_os") or [0] * 8
                z.append("RING %d 0 %s" % (n, " ".join("%06x" % ((int(o) << 23) | ((F & 0x7F) << 16) | m)
                                                        for (m, F), o in zip(zip(*s["ring"]), os_))))
            for b, v in s["je"].items():
                z.append("E %d %d %09x %04x" % (n, b, v["e"], v["lam_e"]))
            z.append("LMAX %d %04x" % (n, st["lmax"]))
            for b, v in s["je"].items():
                z.append("B %d %d %d %010x %04x %04x %d %d %d %d %02x" % (
                    n, b, v["t"], v["sn"], v["lam_sn"], v["delta"] & M16, v["a"], v["n"], v["m"], v["erk"], v["peg"]))
        tl = t + 2000 + (900 if f["koll"] else 0)
        z.append("PKT %d %d %s" % (tl, len(e["pkt"]), " ".join("%08x" % w for w in e["pkt"])))
        if f["koll"]:
            z.append("ZJ 0 %d %d 1" % (t + 3, t + 5))
        if f["nachbar"]:
            for k in (0, 1, 2):
                tq = t + 3000 + 9000 * (k > 0) + 600 * (k == 2)
                z.append("SJ %d %d %d %d %d %d 1 64" % (n, k, tq - 4, tq, tq + (920 if {1: 1, 2: 2}.get(f["stoss"]) == k
                                                                                 else 1), tq + 1400))
        z.append("T %d %d %d %d %d %d %d %d %d %d" % (n, t - 8000, t, t + 3, t + (950 if f["koll"] else
                                                                                 (360 if f["stoss"] == 2 else 6)),
                                                    t + 460, t + 945, t + 1785, t + 1785, tl))
        z.append("CNT %d %d 1 %d" % (n, 0 if e["verloren"] else e["soll"]["nd"], 64))
        t += 40000
    if stoer:
        for p in packs:
            w = paket_soll(p)
            z.append("PKT %d %d %s" % (t, len(w), " ".join("%08x" % x for x in w)))
            t += 50
    open(pfad, "w").write("\n".join(z) + "\n")


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    """Lint wie im Zusammenbau (verilator --lint-only -Wall -y ng/rtl -y fpga_ng/rtl --top-module m): Exit 0, keine Ausgabe"""
    rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "-y", RTL, "-y", os.path.join(FN, "rtl"),
                       "--top-module", "ng_ton_det", TON], os.path.join(LOG, "lint_ng_ton_det.log"))
    zeilen = [z for z in aus.splitlines() if z.strip()]
    merke("K1", "lint ng_ton_det (verilator -Wall wie im Zusammenbau)", rc == 0 and not zeilen,
          "rc=%d, %d Zeilen Ausgabe" % (rc, len(zeilen)))


def lader_schneiden(slot, ziel):
    """Abschnitt „Lader + FFT mit Zuteilung“ wörtlich aus ng_rx_slot.v (bis vor „Weichen: …“) → ziel; → Zeilenzahl"""
    txt = open(slot, encoding="utf-8").read()
    if txt.count(LADER_ANF) != 1 or txt.count(LADER_END) != 1:
        return 0
    a, b = txt.index(LADER_ANF), txt.index(LADER_END)
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    open(ziel, "w", encoding="utf-8").write("// wörtlich aus %s (run_ton.py lader_schneiden)\n" % slot + txt[a:b])
    return txt[a:b].count("\n")


def rtl_log2t(txt):
    m = re.search(r"localparam \[2047:0\] LOG2T = \{(.*?)\};", txt, re.S)
    if not m:
        return []
    return [int(x, 16) for x in re.findall(r"8'h([0-9A-Fa-f]{2})", m.group(1))][::-1]


def rtl_konstanten(txt):
    """Konstanten und Rechenschritte in ng_ton_det.v gegen ton_fest → Liste (Name, ok)"""
    def lp(name):
        m = re.search(r"localparam (?:signed )?\[\d+:0\]\s+%s\s*=\s*(-?)\d+'s?d(\d+);" % name, txt)
        return None if m is None else int(m.group(2)) * (-1 if m.group(1) else 1)
    return [("LOG2T (256 Worte)", rtl_log2t(txt) == [int(v) for v in tf.LOG2T]),
            ("KN", lp("KN") == tf.KN), ("NU_MIN", lp("NU_MIN") == tf.NU_MIN), ("KDB", lp("KDB") == tf.KDB),
            ("KP", lp("KP") == tf.KP), ("KRB", lp("KRB") == -tf.KN + 1024 + 32768), ("KLC", lp("KLC") == 1024),
            ("KAN", lp("KAN") == 512), ("LEN_TON", "LEN_TON = 6'd52;" in txt), ("Typ 13", "T_NGTON = 4'd13;" in txt),
            ("Pakettyp 8", "PT_TON  = 4'd8;" in txt),
            ("SH_T, W_T", tf.SH_T == 5 and tf.W_T == 18 and txt.count("+ 25'sd16) >>> 5;") == 2
             and txt.count("25'sd131071) ? 18'sd131071") == 2),
            ("Fensterende b + 65", "OFF_END = N0_KORR_BS + 65;" in txt and tf.ENDE == tf.B_SYM + 65)]


def k2_tafeln():
    rom = lies_rom(TONROM) if os.path.isfile(TONROM) else []
    gut = len(rom) == 80
    if gut:
        for i in range(tf.NT):
            gut &= rom[BIN[i]] == (0x80 | TON_VON_I[i])
        gut &= sum(1 for w in rom[:64] if w & 0x80) == tf.NT and all(w == 0 for b, w in enumerate(rom[:64]) if b not in BIN)
        gut &= rom[64:73] == [int(v) for v in tf.TON_AMP] and not any(rom[73:])
    merke("K2", "schlitz_ton.hex = ton_fest (gültig, Tonnummer je FFT-Platz, Amplituden)", gut, "%d Worte" % len(rom))
    rc, _, _ = lauf(["python3", os.path.join(RTL, "gen", "ton_rom.py"), "--pruefe"], os.path.join(LOG, "rom_pruefe.log"))
    merke("K2", "ng/rtl/gen/ton_rom.py --pruefe", rc == 0, "rc=%d" % rc)
    txt = open(TON, encoding="utf-8").read()
    kon = rtl_konstanten(txt)
    merke("K2", "LOG2T, Konstanten und Rundungen in ng_ton_det.v = ton_fest", all(ok for _, ok in kon),
          ", ".join(nm for nm, ok in kon if not ok) or "%d Angaben" % len(kon))
    nz_ = lader_schneiden(SLOT, os.path.join(B, "inc", "lader_c2.vh"))
    txt = open(os.path.join(B, "inc", "lader_c2.vh"), encoding="utf-8").read() if nz_ else ""
    merke("K2", "Lader-Arbiter wörtlich aus ng_rx_slot.v ausgeschnitten (build/inc/lader_c2.vh)",
          nz_ > 60 and "assign x_ld_ready  = g_x && ld_job_ready;" in txt and "hnap_rx_load #(" in txt
          and "hnap_fft64 #(" in txt, "%d Zeilen" % nz_)


# ---------------------------------------------------------------------------------------------------- K3
def nachrechnen(vek):
    """Vektorsatz mit dem Modell nachrechnen → (Zahl der Fälle, Abweichungen, erster Name)"""
    abw, erst = 0, None
    for v in vek:
        bz = tf.Rauschbezug(1)
        zl = [int(bool(bz.neu(np.array([a]), np.array([b]), np.array([c]))[0])) for a, b, c in v["bezug"]]
        Z = tf.empfange_ton(np.array([v["strom_i"]], dtype=np.int64), np.array([v["strom_q"]], dtype=np.int64), v["ende"],
                            bz, v["c16"], v["xn"], v["xm"])
        s = soll_aus({k: (w[0] if np.ndim(w) >= 1 else w) for k, w in Z.items()}, ring=(bz.m[0].tolist(), bz.F[0].tolist()))
        if zl != v["zaehlt"] or s != v["soll"]:
            abw += 1
            erst = erst or v["name"]
    return len(vek), abw, erst


def k3_faelle():
    ordner = VEK
    if not os.path.isfile(os.path.join(VEK, "faelle.txt")):
        ordner = VEKB
        shutil.rmtree(VEKB, ignore_errors=True)
        rc, _, sek = lauf(["python3", os.path.join(NG, "sim", "ton_fest.py"), "--vektoren", VEKB, "--start", "1",
                           "--zahl", "8"], os.path.join(LOG, "vektoren.log"), timeout=300)
        merke("K3", "Vektorsatz fehlt in ng/tb/ton/vek – erzeugt nach build/vek (ton_fest.py --vektoren)", rc == 0,
              "rc=%d, %.0f s" % (rc, sek))
    try:
        vek = lies_vek(ordner)
    except (OSError, ValueError, KeyError, IndexError) as e:
        vek = []
        merke("K3", "Vektorsatz lesbar", False, "%s: %s" % (type(e).__name__, e))
    nv, abw, erst = nachrechnen(vek)
    merke("K3", "Vektorsatz %s: Dateien = Modell (Paket, Annahme, Zwischenwerte, Ring)" % os.path.relpath(ordner, NG),
          nv >= 12 and abw == 0, "%d Fälle, %d abweichend%s" % (nv, abw, "" if not erst else " (%s)" % erst))
    faelle = vektor_faelle(vek)
    faelle += zusatzfaelle(len(faelle))
    nstrom = sum(len(f["strom_i"]) for f in faelle)
    merke("K3", "Fälle gebaut (≤ %d, Strom ≤ %d)" % (MAXF, MAXSTROM), len(faelle) <= MAXF and nstrom <= MAXSTROM and nv > 0,
          "%d Fälle: %d aus dem Vektorsatz, %d Zusatz; %d Abtastwerte" % (len(faelle), nv, len(faelle) - nv, nstrom))
    abd, ok, befund = abdeckung(faelle, erwartungen(faelle))
    merke("K3", "Abdeckung: Ring < 8, abgelehnte Referenzen, Pegelgrenzen, ν an der Klemme, T1 ohne Rauschen", ok,
          "%d Fälle mit Nachbarschlitzen; Einzelheiten unter „Abdeckung“" % sum(1 for f in faelle if f["nachbar"]))
    return faelle, abd, befund


# ---------------------------------------------------------------------------------------------------- K4 – K6
# t0 je Lauf: real_128 so, dass die Abtastnummer zwischen dem Ereignis und dem Fensterende von Fall 15 über 2^32 läuft
# (Strom-Index 4 165; Fall 15 beginnt bei 15 · 269 = 4 035, Ereignis bei 4 135, Fensterende 4 200) – das Warten auf
# das Fenster rechnet dort über den Überlauf; stoer_128: Fensterende von Fall 7 genau auf 0x8000_0000.
LAEUFE = [("real_128", 0, 128, 0xFFFFEFBB, 1), ("real_390", 0, 0, 0x00012345, 2), ("stoer_128", 1, 128, 0x7FFFF800, 3)]


def bau(mdir, log, quellen=None, jobs=JOBS, tonrom=TONROM, regel=1):
    """Verilator-Bau tb_ton. quellen: {TON: Datei} (Mutanten). C3.25: tonrom = Tontafel des Prüflings (TON_FILE),
    regel = RING_REGEL des Prüflings (Parameter REGEL von tb_ton; 1 = Vorgabe, dann ohne -G wie im Stand C2)"""
    q = quellen or {}
    os.makedirs(mdir, exist_ok=True)
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                         "-j", str(jobs), "--Mdir", mdir, "--top-module", "tb_ton", "-o", "tb",
                         "-I" + os.path.join(B, "inc"), "-y", os.path.join(FN, "rtl"),
                         '-GSIN_FILE="%s"' % os.path.join(FROM, "sin1024.hex"),
                         '-GTW_FILE="%s"' % os.path.join(FROM, "twiddle64.hex"), '-GTON_FILE="%s"' % tonrom,
                         "-GN0K=%d" % N0K] + (["-GREGEL=%d" % regel] if regel != 1 else [])
                        + [TB, q.get(TON, TON), PACK], log, timeout=900)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def lauf_einer(exe, wurzel, name, modus, cps, t0, seed, faelle, packs):
    """ein Lauf: Dateien schreiben, simulieren → (rc, Summenzeile, Sekunden, Mitschrift oder None)"""
    ordner = os.path.join(wurzel, name)
    nstrom = lauf_dateien(ordner, faelle, packs if modus == 1 else [], modus, seed)
    p = lambda x: os.path.join(ordner, x)       # noqa: E731
    takte = nstrom * (cps or 391) + len(faelle) * 30000 + 2000000
    args = ["+faelle=" + p("faelle.hex"), "+ref=" + p("ref.hex"), "+strom=" + p("strom.hex"), "+pack=" + p("pack.hex"),
            "+aus=" + p("aus.txt"), "+sum=" + p("sim.sum"), "+nf=%d" % len(faelle), "+nstrom=%d" % nstrom,
            "+np=%d" % (len(packs) if modus == 1 else 0), "+modus=%d" % modus, "+cps=%d" % cps, "+t0=%x" % t0,
            "+seed=%d" % seed, "+maxtakte=%d" % takte]
    rc, _, sek = lauf([exe] + args, p("sim.log"), timeout=480)
    try:
        summe = open(p("sim.sum")).read().strip()
    except OSError:
        summe = ""
    try:
        d = lies_aus(p("aus.txt"))
    except OSError:
        d = None
    return rc, summe, sek, d


def zeiten(faelle, erw, d):
    """Takte aus einer Mitschrift → (Zeilen, größter Abstand Fenster vollständig → letztes Paketwort, Zahl der Fälle)"""
    ab = {}
    frist = []
    for f, e in zip(faelle, erw):
        t = d["T"].get(f["n"])
        if not t or e["still"] or e["verloren"] or f["koll"]:
            continue
        t_ev, t_win, t_ldv, t_ldr, t_ldd, t_fftd, t_req, t_start, t_last = t
        if not (t_win and t_last) or t_ev > t_win:
            continue                                    # Ereignis erst nach dem Fenster: zählt ab dem Ereignis, nicht hier
        frist.append(t_last - t_win)
        for nm, w in (("Fenster vollständig → t_ld_valid", t_ldv - t_win), ("t_ld_valid → t_ld_ready", t_ldr - t_ldv),
                      ("t_ld_ready → t_ld_done", t_ldd - t_ldr), ("t_ld_ready → t_fft_done", t_fftd - t_ldr),
                      ("Fenster vollständig → t_fft_done", t_fftd - t_win), ("t_fft_done → k_req (Rechnung)", t_req - t_fftd),
                      ("k_req → k_start", t_start - t_req), ("k_start → letztes Paketwort", t_last - t_start),
                      ("Fenster vollständig → letztes Paketwort", t_last - t_win)):
            ab.setdefault(nm, []).append(w)
    zeilen = ["%-42s %5d … %5d Takte (%d Fälle)" % (nm, min(w), max(w), len(w)) for nm, w in ab.items()]
    return zeilen, (max(frist) if frist else None), len(frist)


def k5_laeufe(exe, faelle, packs):
    erg = {}
    erw = erwartungen(faelle)
    for name, modus, cps, t0, seed in LAEUFE:
        rc, summe, sek, d = lauf_einer(exe, B, name, modus, cps, t0, seed, faelle, packs)
        merke("K5", "Lauf %s: Summenzeile PASS (Protokoll, Wachhund)" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%s, %.0f s" % (summe or "keine Summenzeile", sek))
        if d is None:
            merke("K5", "Lauf %s: Mitschrift lesbar" % name, False)
            continue
        if d["PROT"]:
            merke("K5", "Lauf %s: keine Protokollmeldung" % name, False, d["PROT"][0][:90])
        v = vergleiche(faelle, erw, packs, d, stoer=(modus == 1))
        for k, text in ARTEN:
            if modus == 0 and k not in ARTEN_REAL:
                continue
            c, fz, wo = v[k]
            merke("K5", "%s: %s" % (name, text), c > 0 and fz == 0,
                  "%d Prüfungen, %d Fehler%s" % (c, fz, "" if not fz else ", erster: %s" % wo))
        erg[name] = (summe, d, v)
    return erg, erw


def k6_zeit(erg, faelle, erw):
    aus = []
    for name, modus, cps, _, _ in LAEUFE:
        if name not in erg:
            merke("K6", "Zeit: Lauf %s fehlt" % name, False)
            continue
        zeilen, frist, nfr = zeiten(faelle, erw, erg[name][1])
        d = erg[name][1]
        bel = [t[5] - t[3] for t in d["T"].values() if t[3] and t[5]]
        sjw = [q[3] - q[2] for l in d["SJ"].values() for q in l]
        sja = [q[3] - q[1] for l in d["SJ"].values() for q in l if q[0] < 2 and q[1]]
        if modus == 0:
            merke("K6", "%s: letztes Wort des Pakets Typ 8 ≤ %d Takte nach dem vollständigen Fenster (Naht §4.4)"
                  % (name, FRIST), frist is not None and frist <= FRIST and nfr >= 12, "höchstens %s Takte, %d Fälle" % (frist, nfr))
            merke("K6", "%s: Tonauftrag belegt Lader und FFT ≤ %d Takte (Vorhalt der Datenschlitze: 8 Abtastwerte)"
                  % (name, NACHBAR_FRIST), bool(bel) and max(bel) <= NACHBAR_FRIST,
                  "höchstens %s Takte, %d Aufträge" % (max(bel) if bel else None, len(bel)))
        aus += ["Lauf %s (%s):" % (name, "Lader und Paketbau frei" if modus == 0 else
                                   "zweiter Auftraggeber, Datenpakete, wr_ready zufällig – nur gemessen")]
        aus += ["  " + z for z in zeilen]
        if sjw:
            aus += ["  %-42s %5d … %5d Takte (%d Aufträge)" % ("Schlitz-Nachbild: Anforderung → Annahme", min(sjw), max(sjw),
                                                             len(sjw)),
                    "  %-42s %5d … %5d Takte (%d Aufträge)" % ("Schlitz-Nachbild: Fenster vollst. → Annahme", min(sja),
                                                             max(sja), len(sja))]
    return aus


# ---------------------------------------------------------------------------------------------------- K7
MUTANTEN = [
    # Fenster, Aufnahme, Energie
    ("fensterende", "OFF_END = N0_KORR_BS + 65;", "OFF_END = N0_KORR_BS + 64;"),
    ("y_rundung", "wire signed [24:0] y_sr = ($signed({fre_r[23], fre_r}) + 25'sd16) >>> 5;",
     "wire signed [24:0] y_sr = ($signed({fre_r[23], fre_r}) + 25'sd15) >>> 5;"),
    ("y_schiebung", "wire signed [24:0] y_si = ($signed({fim_r[23], fim_r}) + 25'sd16) >>> 5;",
     "wire signed [24:0] y_si = ($signed({fim_r[23], fim_r}) + 25'sd16) >>> 4;"),
    ("e_kreuzprodukt", "                o_b = yq_i;", "                o_b = yq_r;"),
    ("e_ohne_summe", "            end else if (tab_v && (cc_r == 4'd1)) begin\n                o_v = 1'b1;\n",
     "            end else if (tab_v && (cc_r == 4'd1)) begin\n                o_v = 1'b1;\n                o_f = 1'b1;\n"),
    ("et_fehlt", "exp_r <= ld_res_exp;", "exp_r <= 4'd0;"),
    # Logarithmus
    ("log_nullen", "lz40 = 6'd39 - k[5:0];", "lz40 = 6'd38 - k[5:0];"),
    ("log_grobschieber", "3'd2:    l_co = lv_r[23:1];", "3'd2:    l_co = lv_r[22:0];"),
    ("log_rundung", "wire [8:0]  l_ix  = {1'b0, nrm_r[14:7]} + {8'd0, nrm_r[6]};", "wire [8:0]  l_ix  = {1'b0, nrm_r[14:7]};"),
    ("log_ueberlauf", "wire [5:0]  l_ex  = (6'd39 - l3z_r) + {5'd0, l_ix[8]};", "wire [5:0]  l_ex  = (6'd39 - l3z_r);"),
    ("log_tafel", "8'hD4, 8'hD4, 8'hD3, 8'hD2, 8'hD1, 8'hD0, 8'hD0, 8'hCF,", "8'hD4, 8'hD4, 8'hD3, 8'hD1, 8'hD1, 8'hD0, 8'hD0, 8'hCF,"),
    ("log_null", "lam_r <= (l3z_r == 6'd40) ? 14'd0 : {l_ex, l_tab};", "lam_r <= {l_ex, l_tab};"),
    # Rauschring
    ("ring_m_klein", "wire [15:0]        m_w     = m_gross ? nrm_r : npu_r[15:0];", "wire [15:0]        m_w     = nrm_r;"),
    ("ring_x", "wire [4:0]         x_w     = m_gross ? (5'd24 - l3z_r[4:0]) : 5'd0;",
     "wire [4:0]         x_w     = m_gross ? (5'd23 - l3z_r[4:0]) : 5'd0;"),
    ("ring_annahme", "KAN    = 16'sd512;", "KAN    = 16'sd0;"),
    ("ring_erste_fuellt", "wire               ring_we = rs_r && (rc_r[5:3] == 3'd1) && (first_r || (rc_r[2:0] == 3'd0));",
     "wire               ring_we = rs_r && (rc_r[5:3] == 3'd1) && (rc_r[2:0] == 3'd0);"),
    ("ring_fmax", "if ((rc_r[5:3] == 3'd2) && (rq_f > fm_r))", "if ((rc_r[5:3] == 3'd2) && (rq_f < fm_r))"),
    ("ring_schiebung_16", "wire [15:0]        sm_sh   = (sd_r[6:4] != 3'd0) ? 16'd0 : (sm_r >> sd_r[3:0]);",
     "wire [15:0]        sm_sh   = (sm_r >> sd_r[3:0]);"),
    ("ring_dicht", "if (nr_stb && !pend_r) begin", "if (nr_stb) begin"),
    ("ring_en", "            if (!en) begin\n                pend_r <= 1'b0;", "            if (1'b0) begin\n                pend_r <= 1'b0;"),
    ("schnappschuss", "                else if (!pend_r)\n                    st_r <= T_SET;",
     "                else\n                    st_r <= T_SET;"),
    # Schwellen
    ("nu_kn", "KN     = 16'sd3446;", "KN     = 16'sd3445;"),
    ("nu_min", "NU_MIN = -16'sd512;", "NU_MIN = -16'sd511;"),
    ("nu_et", "+ $signed({3'b000, exp_r, 1'b0});", "+ $signed({4'b0000, exp_r});"),
    ("rb_konstante", "KRB    = 18'sd30346;", "KRB    = 18'sd30347;"),
    ("lc_konstante", "KLC    = 16'sd1024;", "KLC    = 16'sd1023;"),
    ("kdb", "KDB    = 18'sd10885;", "KDB    = 18'sd10884;"),
    ("ln_rundung", "wire [21:0]        kd_s  = dp_r[21:0] + 22'd128;", "wire [21:0]        kd_s  = dp_r[21:0];"),
    ("xn_xm", "xn_r    <= ng_ton[15:8];", "xn_r    <= ng_ton[23:16];"),
    # Entscheidung, Pegel
    ("krit_a", "ea_r <= (dl_r > lc_r);", "ea_r <= (dl_r > 16'sd0);"),
    ("krit_n", "wire               en_w  = (sumn_r >= {1'b0, lam_r});", "wire               en_w  = 1'b1;"),
    ("krit_m", "em_r <= (summ_r >= {1'b0, lmax_r});", "em_r <= 1'b1;"),
    ("nachbar_platz", "wire [5:0]         nb_a   = (cc_r == 4'd0) ? (bx_r - 6'd1) : (bx_r + 6'd1);",
     "wire [5:0]         nb_a   = (cc_r == 4'd0) ? (bx_r - 6'd1) : (bx_r + 6'd2);"),
    ("ohne_gueltig", "wire               erk_w = gt_r && ea_r && em_r && en_w;", "wire               erk_w = ea_r && em_r && en_w;"),
    ("kp", "KP     = 18'sd1541;", "KP     = 18'sd1540;"),
    ("pegel_rundung", "wire signed [27:0] peg_s = $signed(dp_r[27:0]) + 28'sd32768;", "wire signed [27:0] peg_s = $signed(dp_r[27:0]);"),
    ("pegel_klemme", "wire [7:0]         peg_w = peg_q[11] ? 8'd0 : ((peg_q[10:8] != 3'd0) ? 8'd255 : peg_q[7:0]);",
     "wire [7:0]         peg_w = (peg_q[10:8] != 3'd0) ? 8'd255 : peg_q[7:0];"),
    # Paket, Ereignis
    ("masken_index", "mk_r[tab_t] <= erk_w;", "mk_r[bx_r] <= erk_w;"),
    ("pegel_adresse", "wire [5:0]         pm_ra  = bi_r - 6'd6;", "wire [5:0]         pm_ra  = bi_r - 6'd5;"),
    ("rb_bytefolge", "            k_data = rb_r[7:0];", "            k_data = rb_r[15:8];"),
    ("its", "nd_r    <= nd_r + {5'd0, erk_w};", "nd_r    <= nd_r;"),
    ("zaehlerpuls", "cnt_ton <= erk_w;", "cnt_ton <= 1'b0;"),
    ("tonsymbol", "sym_r   <= st_ent[6];", "sym_r   <= st_ent[7];"),
    ("ereignis_slot", "(st_ent[11:8] == T_NGTON) && !st_ent[7];", "(st_ent[11:8] == T_NGTON);"),
    ("ereignis_typ", "wire        ev     = en && rx_en && st_valid && (st_ent[11:8] == T_NGTON)",
     "wire        ev     = en && rx_en && st_valid && (st_ent[11:10] == 2'b11)"),
    ("ereignis_rx_en", "wire        ev     = en && rx_en && st_valid", "wire        ev     = en && st_valid"),
    ("verloren_len", "assign k_len       = ok_r ? LEN_TON : 6'd0;", "assign k_len       = LEN_TON;"),
    ("verloren_w5", "assign k_w5        = {25'd0, 2'b00, !ok_r, 4'd0};", "assign k_w5        = {25'd0, 2'b00, 1'b0, 4'd0};"),
    # Zusatz C2.14
    ("verloren_w3", "assign k_rssi_e_hi = ok_r ? ehi_r : 16'd0;", "assign k_rssi_e_hi = ehi_r;"),
    ("verloren_rechnet", "                if (!ok_r)\n                    st_r <= T_PREQ;\n                else if (!pend_r)",
     "                if (1'b0)\n                    st_r <= T_PREQ;\n                else if (!pend_r)"),
    ("ok_ohne_ton", "assign k_ok        = ok_r && (nd_r != 6'd0);", "assign k_ok        = ok_r;"),
    ("ring_wartet_nicht", "                if (pend_r && !t_rech)", "                if (pend_r)"),
    ("fenster_einschwingen", "wire        win_ok = !wneg_r && (wset_r == 2'd0) && rb_da_r;",
     "wire        win_ok = !wneg_r && rb_da_r;"),
    ("fenster_vorzeichen", "        wneg_r <= wd_w[31];", "        wneg_r <= (rb_t_wr <= wend_r);"),
    ("fenster_nach_reset", "wire        win_ok = !wneg_r && (wset_r == 2'd0) && rb_da_r;",
     "wire        win_ok = !wneg_r && (wset_r == 2'd0);"),
]


def anker_pruefen():
    """jeder Anker genau einmal in ng_ton_det.v, Namen eindeutig → Liste der Mängel"""
    txt = open(TON, encoding="utf-8").read()
    maengel = ["%s: Anker %d-mal" % (nm, txt.count(alt)) for nm, alt, _ in MUTANTEN if txt.count(alt) != 1]
    maengel += ["%s: Ersatz gleich dem Anker" % nm for nm, alt, neu in MUTANTEN if alt == neu]
    if len(set(nm for nm, _, _ in MUTANTEN)) != len(MUTANTEN):
        maengel.append("Namen nicht eindeutig")
    return maengel


def mutant_lauf(m, faelle, packs, erw):
    """eine Mutante bauen (-j 1) und den Lauf real_128 fahren → (Name, erkannt, Text)"""
    name, alt, neu = m
    txt = open(TON, encoding="utf-8").read()
    if txt.count(alt) != 1:
        return name, False, "Anker %d-mal gefunden" % txt.count(alt)
    md = os.path.join(B, "mut", name)
    os.makedirs(md, exist_ok=True)
    q = os.path.join(md, "ng_ton_det.v")
    open(q, "w", encoding="utf-8").write(txt.replace(alt, neu))
    exe, rc, sek = bau(os.path.join(md, "obj_dir"), os.path.join(md, "bau.log"), {TON: q}, jobs=1)
    if exe is None:
        return name, True, "Bau scheitert (rc=%d)" % rc
    lname, modus, cps, t0, seed = LAEUFE[0]
    rc, summe, _, d = lauf_einer(exe, md, lname, modus, cps, t0, seed, faelle, packs)
    fz, wo = -1, ""
    if d is not None:
        v = vergleiche(faelle, erw, packs, d)
        fz = sum(e[1] for e in v.values())
        wo = ", ".join("%s %d" % (k, e[1]) for k, e in v.items() if e[1])
    erkannt = not summe.startswith("NG_TB_SIM PASS") or fz != 0
    shutil.rmtree(os.path.join(md, "obj_dir"), ignore_errors=True)
    for fn in (os.path.join(lname, "faelle.hex"), os.path.join(lname, "ref.hex"), os.path.join(lname, "strom.hex"),
               os.path.join(lname, "pack.hex"), os.path.join(lname, "aus.txt"), "ng_ton_det.v"):
        try:                                            # neu erzeugbar (Quelle: Anker und Ersatz in MUTANTEN): Platte sauber
            os.remove(os.path.join(md, fn))
        except OSError:
            pass
    return name, erkannt, "%s: %s, Vergleichsfehler %d%s (Bau %.0f s)" % (
        lname, "FAIL" if not summe.startswith("NG_TB_SIM PASS") else "PASS", fz, " (%s)" % wo if wo else "", sek)


def k7_mutanten(faelle, packs, teil):
    erw = erwartungen(faelle)
    maengel = anker_pruefen()
    merke("K7", "Mutanten-Anker: jeder genau einmal in ng_ton_det.v (%d Mutanten)" % len(MUTANTEN), not maengel,
          "; ".join(maengel[:3]))
    if not lader_schneiden(SLOT, os.path.join(B, "inc", "lader_c2.vh")):
        merke("K7", "Lader-Arbiter ausschneidbar", False)
        return
    h = (len(MUTANTEN) + 1) // 2
    liste = MUTANTEN[:h] if teil == 1 else MUTANTEN[h:]
    with concurrent.futures.ThreadPoolExecutor(MUT_JOBS) as ex:
        erg = list(ex.map(lambda m: mutant_lauf(m, faelle, packs, erw), liste))
    for name, erkannt, text in erg:
        merke("K7", "Mutante %s erkannt" % name, erkannt, text)


# ---------------------------------------------------------------------------------------------------- K8, K9 (C3.25)
# Tontafel 4 und Ring nach Regel 2 (ton_fest E-T11 … E-T13): eigener Bau (TON_FILE = schlitz_ton4.hex, REGEL = 2),
# eigener Vektorsatz ng/tb/ton/vek4 (ton_fest.py --vektoren ORDNER --c3), eigene Läufe und Mutanten. Die Schritte K1–K7
# oben prüfen weiter den Stand C2 (Tafel 3, Regel 1) mit denselben 113 Prüfpunkten.
LAEUFE_C3 = [("c3_128", 0, 128, 0x00000101, 4), ("c3_390", 0, 0, 0xFFFF0000, 5), ("c3_stoer", 1, 128, 0x12345678, 6)]
ART_R2 = ("ring2", "Regel 2 je Referenz: Klasse (ohne Signal, stark), Neubeginn, Art des Rings, Zähler, n; Merker „ohne "
          "Signal“ je Ringplatz (E-T11 … E-T13)")


def lies_vek_c3(ordner):
    """Vektorsatz C3 (ton_fest.schreibe_vektoren mit Fällen von pruefvektoren_c3): wie lies_vek, dazu je Fall klassen
    (5. Spalte von bezug.hex), und in soll: lns aus info.txt (λ(NS) mit Zuschlag) und ring_os (3. Spalte von ring.hex)"""
    faelle = lies_vek(ordner)
    for f in faelle:
        p = os.path.join(ordner, f["name"].split(" ")[0])
        info = {}
        for zi in open(os.path.join(p, "info.txt"), encoding="utf-8"):
            if "=" in zi:
                k, v = zi.split("=", 1)
                info[k.strip()] = v.strip()
        f["tafel"], f["regel"] = int(info["tafel"]), int(info["regel"])
        f["klassen"] = [int(zb.split()[4]) for zb in open(os.path.join(p, "bezug.hex")) if len(zb.split()) >= 5]
        ring_os = [int(zr.split()[2]) for zr in open(os.path.join(p, "ring.hex")) if len(zr.split()) >= 3]
        f["zustand"] = dict(art=int(info["art"]), zs=int(info["zs"]), n=int(info["n_ref"]), n_os=int(info["n_os"]),
                            lkorr=int(info["lkorr"]))
        s = f["soll"]
        # lies_vek hat die Tonnummern der Tafel 3 eingetragen und λ(NS) ohne Zuschlag: beides aus den Dateien richtigstellen
        tt = [int(t) for t in tf.tontafel(f["tafel"]).traeger_ton]
        for i in range(tf.NT):
            s["je"][BIN[i]]["t"] = tt[i]
        s["set"]["lns"] = int(info["lns"])
        s["ring_os"] = ring_os if s["ring"] is not None else None
    return faelle


def nachrechnen_c3(vek):
    """Vektorsatz C3 mit dem Modell nachrechnen (Tafel und Regel aus info.txt) → (Fälle, Abweichungen, erster Name)"""
    abw, erst = 0, None
    for v in vek:
        bz = tf.Rauschbezug(1, regel=v["regel"])
        zl, kl = [], []
        for a, b, c in v["bezug"]:
            zl.append(int(bool(bz.neu(np.array([a]), np.array([b]), np.array([c]))[0])))
            kl.append(int(bz.kl[0]))
        Z = tf.empfange_ton(np.array([v["strom_i"]], dtype=np.int64), np.array([v["strom_q"]], dtype=np.int64), v["ende"],
                            bz, v["c16"], v["xn"], v["xm"], tafel=v["tafel"])
        s = soll_aus({k: (w[0] if np.ndim(w) >= 1 else w) for k, w in Z.items()}, ring=(bz.m[0].tolist(), bz.F[0].tolist()),
                     tafel=v["tafel"])
        s["ring_os"] = [int(o) for o in bz.os[0]] if s["ring"] is not None else None
        zu = dict(art=int(bz.art[0]), zs=int(bz.zs[0]), n=int(bz.n[0]), n_os=int(bz.os[0].sum()), lkorr=int(bz.korrektur()[0]))
        if zl != v["zaehlt"] or kl != v["klassen"] or s != v["soll"] or zu != v["zustand"]:
            abw += 1
            erst = erst or v["name"]
    return len(vek), abw, erst


def vektor_faelle_c3(vek):
    return [fall_neu(v["name"], v["strom_i"], v["strom_q"], n, refs=v["bezug"], ton=(v["c16"], v["xn"], v["xm"]),
                     base_idx=v["ende"] - 65, ev_idx=v["ende"] - 65, soll=v["soll"]) for n, v in enumerate(vek)]


def zusatzfaelle_c3(n0):
    """Folgen ohne Leeren des Rings mit Tafel 4 und Regel 2 (fester Startwert); Sollwerte rechnet erwartungen(…, regel
    = 2, tafel = 4): Pegelsprung über mehrere Tonsymbole, schwacher neben starkem Sender, späte Referenz als erste
    schwache (Neubeginn unmittelbar vor der Rechnung), dichte Referenzen gemischter Klassen, en = 0, Fenster verloren"""
    rng = np.random.default_rng(20261129)
    wr = tf.welle_ref(rng, 8)
    aus = []
    n = [n0]
    es = 4.6

    def strom(toene, pegel_db=0.0, cfo=30.0):
        m = np.zeros(tf.NT, dtype=bool)
        m[list(toene)] = True
        g = float(tf.agc([36.4], es))
        teile = [dict(w=tf.welle_ton(m, tafel=4), pegel_db=pegel_db, cfo_hz=cfo)] if toene else []
        sr_, si_, _ = tf.kanal(teile, es, rng, 1, g)
        return sr_[0], si_[0], g

    def bezug(g, snr=None):
        """Referenz bei Es/N0 snr (None: nur Rauschen) mit dem Eigenrauschen des Senders (LP3)"""
        rt = [] if snr is None else [dict(w=wr, idx=rng.integers(0, 8, 1), pegel_db=snr - es, evm_db=tf.EVM_LP3_DB,
                                          cfo_hz=30.0 * (1.0 if rng.random() < 0.5 else -1.0))]
        rr, ri, _ = tf.kanal(rt, es, rng, 1, g)
        PU, e, PG = tf.bezug_ref(rr, ri, tf.B_SYM, mit_pg=True)
        return int(PU[0]), int(e[0]), int(PG[0])

    def dazu(name, si, sq, **kw):
        aus.append(fall_neu(name, si, sq, n[0], **kw))
        n[0] += 1

    q4 = (0, 2, 4, 6)
    si, sq, g = strom(q4, pegel_db=36.4)
    dazu("c3_folge_stark (8 starke Referenzen, vier starke Töne)", si, sq, refs=[bezug(g, 41.0) for _ in range(8)])
    si, sq, _ = strom(q4)
    dazu("c3_sprung_ohne_neue (Pegelsprung −36 dB, Ring noch aus starken: Töne bei 4,6 dB verpasst)", si, sq, leeren=False)
    si, sq, _ = strom(q4)
    dazu("c3_sprung_spaet_0 (erste schwache Referenz im Takt von t_fft_done: Neubeginn vor der Rechnung)", si, sq,
         leeren=False, spaet=(bezug(g, 4.6), 0))
    si, sq, _ = strom(q4)
    dazu("c3_nach_sprung (zwei weitere schwache Referenzen)", si, sq, leeren=False, refs=[bezug(g, 4.6), bezug(g, 4.6)])
    si, sq, _ = strom((1, 8))
    dazu("c3_stark_dazwischen (drei starke abgelehnt, eine ohne Signal rückt ein)", si, sq, leeren=False,
         refs=[bezug(g, 41.0), bezug(g, 41.0), bezug(g, 41.0), bezug(g)])
    si, sq, _ = strom((3,))
    dazu("c3_spaet_1_stark (starke Referenz einen Takt nach t_fft_done: abgelehnt, zählt)", si, sq, leeren=False,
         spaet=(bezug(g, 41.0), 1))
    si, sq, _ = strom((5, 29))
    dazu("c3_spaet_500 (schwache Referenz mitten in der Rechnung wartet)", si, sq, leeren=False, spaet=(bezug(g, 4.6), 500))
    # dichte Referenzen: Abstand 3 Takte; eine aufgenommene belegt den Eingang 41, eine abgelehnte 10 Takte (E4)
    si, sq, _ = strom((7, 16))
    dazu("c3_dicht (16 Referenzen im Abstand von 3 Takten, starke und schwache gemischt)", si, sq, leeren=False,
         refs=[bezug(g, 41.0 if k % 3 else 4.6) for k in range(16)], ref_abst=2)
    si, sq, _ = strom((2, 9))
    dazu("c3_zusammenstoss (zweiter Auftraggeber im selben Takt)", si, sq, leeren=False, koll=True)
    si, sq, _ = strom((0,))
    dazu("c3_still_en_0", si, sq, refs=[bezug(g, 4.6)], art=1, leeren=False, en=0)
    dazu("c3_nach_en_0 (Ring leer: Paket ohne Rauschbezug)", si, sq, leeren=False)
    si, sq, _ = strom((0,), pegel_db=30.0)
    dazu("c3_stark_nach_en_0 (starke Referenz füllt den leeren Ring, weitere starke rücken ein)", si, sq, leeren=False,
         refs=[bezug(g, 41.0), bezug(g, 41.0), bezug(g, 41.0)])
    r_i = rng.integers(-3000, 3001, 520)
    r_q = rng.integers(-3000, 3001, 520)
    dazu("c3_verloren (Fensterende 300 Abtastwerte vor dem Ereignis)", r_i, r_q, refs=[bezug(1000.0, 4.6)], ev_idx=450,
         base_idx=85, verloren=True, leeren=False)
    si, sq, _ = strom((2, 4))
    dazu("c3_nach_verloren (die Referenz von eben hat neu begonnen)", si, sq, leeren=False)
    return aus


def vergleiche_r2(faelle, erw, d):
    """Regel 2: je Referenz Klasse, Neubeginn und Stand davor (Zeilen R2), je Tonsymbol die Merker „ohne Signal“ der
    Ringplätze (Bit 23 der Zeile RING) → [Prüfungen, Fehler, erster Fall]"""
    e3 = [0, 0, None]
    for f, e in zip(faelle, erw):
        n = f["n"]
        ok = [tuple(x) for x in d["R2"].get(n, [])] == [tuple(x) for x in e["r2"]]
        e3[0] += 1
        if not ok:
            e3[1] += 1
            e3[2] = e3[2] or "%d %s (Klasse, Neubeginn, Stand)" % (n, f["name"])
        s = e["soll"]
        if s is not None and s.get("ring_os") is not None:
            e3[0] += 1
            if d["RING_OS"].get(n) != [int(o) for o in s["ring_os"]]:
                e3[1] += 1
                e3[2] = e3[2] or "%d %s (Merker ohne Signal)" % (n, f["name"])
    return e3


def rtl_konstanten_c3(txt):
    """Regel 2 in ng_ton_det.v gegen ton_fest → Liste (Name, ok)"""
    km = [int(x) for x in re.findall(r"4'd[1-7]:\s+km_w = 6'd(\d+);", txt)]
    return [("D_OS", "D_OS   = 15'sd%d;" % tf.D_OS in txt), ("D_STARK", "D_ST   = 15'sd%d;" % tf.D_STARK in txt),
            ("N_STARK", re.search(r"parameter integer N_STARK\s+= %d\b" % tf.N_STARK, txt) is not None),
            ("RING_REGEL Vorgabe 1", re.search(r"parameter integer RING_REGEL\s+= 1,", txt) is not None
             and tf.RING_REGEL_VORGABE == 1),
            ("KM_RING", km == list(tf.KM_RING[1:8]) and tf.KM_RING[8] == 0 and "default: km_w = 6'd0;" in txt),
            ("KOS", tf.KOS == 8 and "{nos_r, 3'b000}" in txt), ("Schritt λ(PU)", "RC_LPU = 6'd5," in txt)]


def k8_faelle():
    rom = lies_rom(TONROM4) if os.path.isfile(TONROM4) else []
    T4 = tf.TAFEL4
    gut = len(rom) == 80
    if gut:
        for i in range(tf.NT):
            gut &= rom[BIN[i]] == (0x80 | int(T4.traeger_ton[i]))
        gut &= sum(1 for w in rom[:64] if w & 0x80) == tf.NT and all(w == 0 for b, w in enumerate(rom[:64]) if b not in BIN)
        gut &= rom[64:73] == [int(v) for v in tf.TON_AMP] and not any(rom[73:])
        gut &= rom[64:] == lies_rom(TONROM)[64:]
    merke("K8", "schlitz_ton4.hex = ton_fest Tafel 4 (gültig, Tonnummer je FFT-Platz); Amplituden wie schlitz_ton.hex", gut,
          "%d Worte" % len(rom))
    kon = rtl_konstanten_c3(open(TON, encoding="utf-8").read())
    merke("K8", "Regel 2 in ng_ton_det.v = ton_fest (Klassengrenzen, N_STARK, Zuschläge, Vorgabe RING_REGEL = 1)",
          all(ok for _, ok in kon), ", ".join(nm for nm, ok in kon if not ok) or "%d Angaben" % len(kon))
    ordner = VEK4
    if not os.path.isfile(os.path.join(VEK4, "faelle.txt")):
        ordner = VEK4B
        shutil.rmtree(VEK4B, ignore_errors=True)
        rc, _, sek = lauf(["python3", os.path.join(NG, "sim", "ton_fest.py"), "--vektoren", VEK4B, "--start", "1",
                           "--zahl", "8", "--c3"], os.path.join(LOG, "vektoren_c3.log"), timeout=300)
        merke("K8", "Vektorsatz C3 fehlt in ng/tb/ton/vek4 – erzeugt nach build/vek4 (ton_fest.py --vektoren … --c3)",
              rc == 0, "rc=%d, %.0f s" % (rc, sek))
    try:
        vek = lies_vek_c3(ordner)
    except (OSError, ValueError, KeyError, IndexError) as e:
        vek = []
        merke("K8", "Vektorsatz C3 lesbar", False, "%s: %s" % (type(e).__name__, e))
    nv, abw, erst = nachrechnen_c3(vek)
    merke("K8", "Vektorsatz %s: Dateien = Modell mit Tafel 4 und Regel 2 (Paket, Aufnahme, Klassen, Ring, Zuschlag)"
          % os.path.relpath(ordner, NG), nv >= 28 and abw == 0 and all(v["tafel"] == 4 and v["regel"] == 2 for v in vek),
          "%d Fälle, %d abweichend%s" % (nv, abw, "" if not erst else " (%s)" % erst))
    faelle = vektor_faelle_c3(vek)
    faelle += zusatzfaelle_c3(len(faelle))
    nstrom = sum(len(f["strom_i"]) for f in faelle)
    nref = sum(len(f["refs"]) + (1 if f["spaet"] is not None else 0) for f in faelle)
    merke("K8", "Fälle C3 gebaut (≤ %d, Strom ≤ %d, Referenzen ≤ %d)" % (MAXF, MAXSTROM, MAXREF),
          len(faelle) <= MAXF and nstrom <= MAXSTROM and nref <= MAXREF and nv > 0,
          "%d Fälle: %d aus dem Vektorsatz, %d Zusatz; %d Abtastwerte, %d Referenzen" % (len(faelle), nv, len(faelle) - nv,
                                                                                     nstrom, nref))
    erw = erwartungen(faelle, regel=2, tafel=4)
    # Abdeckung der Regel 2 aus den Sollwerten (unabhängig vom Prüfling)
    r2 = [x for e in erw for x in e["r2"]]
    n_o, n_s = sum(1 for x in r2 if x[0]), sum(1 for x in r2 if x[1])
    n_neub = sum(1 for x in r2 if x[2])
    n_abg = sum(1 for e in erw for a in e["refs"] if not a)
    n_erzw = sum(1 for x in r2 if x[1] and x[2] and x[5] > 0)
    ns = sorted(set(e["zustand"]["n"] for e in erw if e.get("zustand")))
    nos = sorted(set(e["zustand"]["n_os"] for e in erw if e.get("zustand")))
    abd = ["%d Referenzen entschieden: %d ohne Signal, %d stark, %d normal; %d abgelehnt, %d Neubeginne (davon %d erzwungen "
           "nach %d starken in Folge)" % (len(r2), n_o, n_s, len(r2) - n_o - n_s, n_abg, n_neub, n_erzw, tf.N_STARK),
           "Ringe beim Tonsymbol: n = %s; Plätze ohne Signal %s; Ring aus starken Referenzen in %d Fällen"
           % (ns, nos, sum(1 for e in erw if e.get("zustand") and e["zustand"]["art"]))]
    merke("K8", "Abdeckung Regel 2: jede Klasse, Ablehnung, Neubeginn in beide Richtungen, erzwungener Neubeginn, n = 1 … 8, "
          "Plätze ohne Signal 0 … 8", n_o >= 20 and n_s >= 300 and n_abg >= 300 and n_erzw >= 2 and n_neub >= 30
          and set(range(1, 9)) <= set(ns) and {0, 8} <= set(nos) and len(nos) >= 4, abd[0][:90])
    return faelle, erw, abd


def k8_laeufe(faelle, erw, packs):
    """Bau mit Tafel 4 und Regel 2, Läufe c3_128, c3_390, c3_stoer; → (Summenzeilen, Zeitzeilen)"""
    # Bauordner mit dem Namen obj_dir: aufraeumen() löscht ihn nach dem Lauf wie den des Hauptbaus
    exe, rc, sek = bau(os.path.join(B, "c3", "obj_dir"), os.path.join(LOG, "bau_c3.log"), tonrom=TONROM4, regel=2)
    merke("K8", "Verilator-Bau tb_ton mit TON_FILE = schlitz_ton4.hex, REGEL = 2", exe is not None, "rc=%d, %.0f s" % (rc, sek))
    laeufe, zeit = {}, []
    if exe is None:
        return laeufe, zeit
    for name, modus, cps, t0, seed in LAEUFE_C3:
        rc, summe, sek, d = lauf_einer(exe, B, name, modus, cps, t0, seed, faelle, packs)
        merke("K8", "Lauf %s: Summenzeile PASS (Protokoll, Wachhund)" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%s, %.0f s" % (summe or "keine Summenzeile", sek))
        laeufe[name] = summe
        if d is None:
            merke("K8", "Lauf %s: Mitschrift lesbar" % name, False)
            continue
        if d["PROT"]:
            merke("K8", "Lauf %s: keine Protokollmeldung" % name, False, d["PROT"][0][:90])
        v = vergleiche(faelle, erw, packs, d, stoer=(modus == 1))
        v["ring2"] = vergleiche_r2(faelle, erw, d)
        for k, text in ARTEN + (ART_R2,):
            if modus == 0 and k not in ARTEN_REAL + ("ring2",):
                continue
            c, fz, wo = v[k]
            merke("K8", "%s: %s" % (name, text), c > 0 and fz == 0,
                  "%d Prüfungen, %d Fehler%s" % (c, fz, "" if not fz else ", erster: %s" % wo))
        zeilen, frist, nfr = zeiten(faelle, erw, d)
        if modus == 0:
            merke("K8", "%s: letztes Wort des Pakets Typ 8 ≤ %d Takte nach dem vollständigen Fenster (Naht §4.4)"
                  % (name, FRIST), frist is not None and frist <= FRIST and nfr >= 12, "höchstens %s Takte, %d Fälle" % (frist, nfr))
        zeit += ["Lauf %s (Tafel 4, Regel 2%s):" % (name, "" if modus == 0 else "; zweiter Auftraggeber, Datenpakete – nur "
                                                    "gemessen")] + ["  " + z for z in zeilen]
    return laeufe, zeit


MUTANTEN_C3 = [
    # Klassen (E-T11)
    ("r2_grenze_ohne", "D_OS   = 15'sd512;", "D_OS   = 15'sd256;"),
    ("r2_grenze_stark", "D_ST   = 15'sd2304;", "D_ST   = 15'sd2305;"),
    ("r2_vergleich_ohne", "wire               kl_o    = (kl_d < D_OS);", "wire               kl_o    = (kl_d <= D_OS);"),
    ("r2_lpu_takt", "RC_LPU = 6'd5,", "RC_LPU = 6'd6,"),
    ("r2_differenz", "wire signed [14:0] kl_d    = $signed({1'b0, lam_r}) - $signed({1'b0, lpu_r});",
     "wire signed [14:0] kl_d    = $signed({1'b0, lpu_r}) - $signed({1'b0, lam_r});"),
    # Aufnahme (E-T12)
    ("r2_stark_in_normal", "wire               an_neu  = !gl_r || !kl_s || art_r || erzw_w;",
     "wire               an_neu  = 1'b1;"),
    ("r2_neubeginn_normal", "wire               neub_w  = !gl_r || (!kl_s && art_r) || erzw_w;",
     "wire               neub_w  = !gl_r || erzw_w;"),
    ("r2_fuellen", "wire               fuell_w = R2 ? neub_w : !gl_r;", "wire               fuell_w = !gl_r;"),
    ("r2_erzwungen_frueh", "NST_M1 = N_STARK - 1;", "NST_M1 = N_STARK - 2;"),
    ("r2_zaehler_steht", "zs_r <= zs_r + 8'd1;", "zs_r <= zs_r;"),
    ("r2_zaehler_bleibt", "os_n_r <= kl_o;\n                            zs_r   <= 8'd0;",
     "os_n_r <= kl_o;\n                            zs_r   <= zs_r;"),
    ("r2_art", "art_r <= kl_s;", "art_r <= 1'b0;"),
    ("r2_regel_aus", "localparam [0:0]         R2     = (RING_REGEL == 2);", "localparam [0:0]         R2     = 1'b0;"),
    # Zuschlag (E-T13)
    ("r2_merker", "os_n_r <= kl_o;\n", "os_n_r <= 1'b0;\n"),
    ("r2_zuschlag_os", "({nos_r, 3'b000} + {1'b0, km_w})", "({1'b0, nos_r, 2'b00} + {1'b0, km_w})"),
    ("r2_km_1", "4'd1:    km_w = 6'd60;", "4'd1:    km_w = 6'd59;"),
    ("r2_km_7", "4'd7:    km_w = 6'd3;", "4'd7:    km_w = 6'd0;"),
    ("r2_n_saettigung", "n_r    <= neub_w ? 4'd1 : ((n_r == 4'd8) ? 4'd8 : (n_r + 4'd1));",
     "n_r    <= neub_w ? 4'd1 : (n_r + 4'd1);"),
    ("r2_nos_bleibt", "ns_r    <= 19'd0;\n                        nos_r   <= 4'd0;", "ns_r    <= 19'd0;"),
    ("r2_ohne_zuschlag", "lns_r  <= lam_r + {7'd0, korr_w};", "lns_r  <= lam_r;"),
]
MUT_TAFEL = "tafel_3_statt_4"           # kein Quelltextmutant: der Bau C3 mit schlitz_ton.hex (falsche Tonnummern)


def anker_pruefen_c3():
    txt = open(TON, encoding="utf-8").read()
    maengel = ["%s: Anker %d-mal" % (nm, txt.count(alt)) for nm, alt, _ in MUTANTEN_C3 if txt.count(alt) != 1]
    maengel += ["%s: Ersatz gleich dem Anker" % nm for nm, alt, neu in MUTANTEN_C3 if alt == neu]
    namen = [nm for nm, _, _ in MUTANTEN_C3] + [nm for nm, _, _ in MUTANTEN] + [MUT_TAFEL]
    if len(set(namen)) != len(namen):
        maengel.append("Namen nicht eindeutig")
    return maengel


def mutant_lauf_c3(m, faelle, packs, erw):
    """eine Mutante der Regel 2 (oder die falsche Tafel) mit dem Bau C3 (-j 1) im Lauf c3_128 → (Name, erkannt, Text)"""
    name, alt, neu = m
    md = os.path.join(B, "mut", name)
    os.makedirs(md, exist_ok=True)
    q, tonrom = None, TONROM4
    if name == MUT_TAFEL:
        tonrom = TONROM
    else:
        txt = open(TON, encoding="utf-8").read()
        if txt.count(alt) != 1:
            return name, False, "Anker %d-mal gefunden" % txt.count(alt)
        q = os.path.join(md, "ng_ton_det.v")
        open(q, "w", encoding="utf-8").write(txt.replace(alt, neu))
    exe, rc, sek = bau(os.path.join(md, "obj_dir"), os.path.join(md, "bau.log"), ({TON: q} if q else None), jobs=1,
                       tonrom=tonrom, regel=2)
    if exe is None:
        return name, True, "Bau scheitert (rc=%d)" % rc
    lname, modus, cps, t0, seed = LAEUFE_C3[0]
    rc, summe, _, d = lauf_einer(exe, md, lname, modus, cps, t0, seed, faelle, packs)
    fz, wo = -1, ""
    if d is not None:
        v = vergleiche(faelle, erw, packs, d)
        v["ring2"] = vergleiche_r2(faelle, erw, d)
        fz = sum(e[1] for e in v.values())
        wo = ", ".join("%s %d" % (k, e[1]) for k, e in v.items() if e[1])
    erkannt = not summe.startswith("NG_TB_SIM PASS") or fz != 0
    shutil.rmtree(os.path.join(md, "obj_dir"), ignore_errors=True)
    for fn in (os.path.join(lname, "faelle.hex"), os.path.join(lname, "ref.hex"), os.path.join(lname, "strom.hex"),
               os.path.join(lname, "pack.hex"), os.path.join(lname, "aus.txt"), "ng_ton_det.v"):
        try:
            os.remove(os.path.join(md, fn))
        except OSError:
            pass
    return name, erkannt, "%s: %s, Vergleichsfehler %d%s (Bau %.0f s)" % (
        lname, "FAIL" if not summe.startswith("NG_TB_SIM PASS") else "PASS", fz, " (%s)" % wo if wo else "", sek)


def k9_mutanten(faelle, erw, packs):
    maengel = anker_pruefen_c3()
    merke("K9", "Mutanten-Anker der Regel 2: jeder genau einmal in ng_ton_det.v (%d Mutanten + falsche Tafel)"
          % len(MUTANTEN_C3), not maengel, "; ".join(maengel[:3]))
    if not lader_schneiden(SLOT, os.path.join(B, "inc", "lader_c2.vh")):
        merke("K9", "Lader-Arbiter ausschneidbar", False)
        return
    liste = MUTANTEN_C3 + [(MUT_TAFEL, "", "")]
    with concurrent.futures.ThreadPoolExecutor(MUT_JOBS) as ex:
        erg = list(ex.map(lambda m: mutant_lauf_c3(m, faelle, packs, erw), liste))
    for name, erkannt, text in erg:
        merke("K9", "Mutante %s erkannt" % name, erkannt, text)


# ---------------------------------------------------------------------------------------------------- Bericht
def zustand_lies():
    try:
        return json.load(open(ZUSTAND))
    except (OSError, ValueError):
        return {}


def schreibe_ergebnis(z):
    teile = (("pruef", "all (K1–K6, K8)", "datum"), ("pruef_mut1", "mutanten1 (K7)", "datum_mut1"),
             ("pruef_mut2", "mutanten2 (K7)", "datum_mut2"), ("pruef_mut3", "mutanten3 (K9)", "datum_mut3"))
    pr = []
    for k, _, _ in teile:
        pr += z.get(k, [])
    n, f = len(pr), sum(1 for p in pr if not p[2])
    zeilen = ["ng/tb/ton – Prüfstand ng_ton_det (Tonerkennung der BS, C2.10) am echten hnap_rx_ringbuf, hnap_rx_load und "
              "hnap_fft64 über den Arbiter aus ng_rx_slot.v, mit zweitem Auftraggeber und ng_rxq_pack",
              "Aufruf: %s" % AUFRUF,
              "Teile: " + ", ".join("%s %s" % (t_, z.get(d_, "nicht gelaufen")) for _, t_, d_ in teile),
              "Sollwerte: ng/sim/ton_fest.py (E-T1 … E-T10) über den Vektorsatz (ton_fest.py --vektoren) und Zusatzfälle; "
              "Paket Typ 8 nach ng/fpga/c2_naht.md §7.7; Zeitvorgabe §4.4. N0_KORR_BS = %d in allen Bauten. Bestand aus "
              "fpga_ng/rtl unverändert (hnap_rx_ringbuf, hnap_rx_load, hnap_nco, hnap_fft64, hnap_crc_liquid)." % N0K,
              "", "Prüfpunkte"]
    for k, name, ok, wert in pr:
        zeilen.append("  %-4s %-70s %s  %s" % (k, name, "OK  " if ok else "FAIL", wert))
    zeilen += ["", "Läufe (Summenzeilen des Prüfstands)"]
    for name, s in z.get("laeufe", {}).items():
        zeilen.append("  %s: %s" % (name, s))
    zeilen += ["", "Fälle (Reihenfolge im Lauf)"] + ["  " + t for t in z.get("faelle", [])]
    zeilen += ["", "Fälle C3.25 (Läufe c3_*: Tontafel 4, Ring nach Regel 2; Reihenfolge im Lauf)"]
    zeilen += ["  " + t for t in z.get("faelle_c3", [])] or ["  nicht gelaufen"]
    zeilen += ["", "Abdeckung der Regel 2 (aus den Sollwerten von ton_fest)"]
    zeilen += ["  " + t for t in z.get("abdeckung_c3", [])] or ["  nicht gelaufen"]
    zeilen += ["", "Abdeckung des Fallsatzes (aus den Sollwerten von ton_fest; der Vergleich Fall für Fall steht oben)"]
    zeilen += ["  " + t for t in z.get("abdeckung", [])] or ["  nicht gelaufen"]
    zeilen += ["", "Befund T1 ohne Rauschen (Bericht C2.11: falsche Töne in T1 der rauschfreien Zusatzprobe). Das Modell "
               "ton_fest meldet", "in einem leeren T1 zwischen dem letzten Datensymbol von U0 und dem Referenzsymbol von "
               "U1 desselben Senders ohne Rauschen selbst", "Töne (Auslauf des Sendetiefpasses über einem Rauschbezug, der "
               "nur aus Rundung und Lecken besteht); das RTL liefert dieselben", "Pakete Bit für Bit (Fälle t1_rauschfrei_*, "
               "Prüfpunkte K5). Kein Fehler der Tonerkennung; Abhilfe ist die Pegelprobe der MAC (Naht §10 H17)."]
    zeilen += ["  " + t for t in z.get("befund", [])] or ["  nicht gelaufen"]
    zeilen += ["", "Zeiten (Takte bei 100 MHz)"]
    zeilen += ["  " + t for t in z.get("zeit", [])] or ["  nicht gelaufen"]
    zeilen += ["", "NG_TB_RESULT ton %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)]
    open(ERGEBNIS, "w").write("\n".join(zeilen) + "\n")
    return zeilen[-1]


def aufraeumen():
    shutil.rmtree(VEKB, ignore_errors=True)
    shutil.rmtree(VEK4B, ignore_errors=True)
    for w, ds, fs in os.walk(B):
        for dn in list(ds):
            if dn == "obj_dir":
                shutil.rmtree(os.path.join(w, dn), ignore_errors=True)
        for fn in fs:
            pf = os.path.join(w, fn)
            if os.path.isfile(pf) and os.path.getsize(pf) > 1 << 20:
                os.remove(pf)


# ---------------------------------------------------------------------------------------------------- Trockenlauf
def trocken():
    """Python-Seite ohne Verilator: Vektoren schreiben und lesen, Fälle, Sollwerte, Mitschrift, Vergleich, Anker"""
    import tempfile
    ok = True

    def melde(gut, text):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", text))
    td = tempfile.mkdtemp(prefix="ton_trocken_")
    try:
        fl = tf.pruefvektoren(1, 3)
        tf.schreibe_vektoren(td, fl)
        vek = lies_vek(td)
        nv, abw, erst = nachrechnen(vek)
        melde(nv == len(fl) and abw == 0, "Vektorsatz geschrieben, gelesen und nachgerechnet: %d Fälle, %d abweichend %s"
              % (nv, abw, erst or ""))
        melde(all(v["soll"]["paket"] == [int(x) for x in d["paket"]] and v["zaehlt"] == [int(x) for x in d["zaehlt"]]
                  for v, d in zip(vek, fl)), "gelesene Pakete und Annahmen = pruefvektoren()")
        faelle = vektor_faelle(vek)
        faelle += zusatzfaelle(len(faelle))
        erw = erwartungen(faelle)
        packs = pack_saetze(np.random.default_rng(7))
        nstrom = lauf_dateien(os.path.join(td, "lauf"), faelle, packs, 1, 3)
        melde(nstrom == sum(len(f["strom_i"]) for f in faelle) and len(faelle) <= MAXF,
              "Eingabedateien eines Laufs geschrieben: %d Fälle, %d Abtastwerte" % (len(faelle), nstrom))
        pfad = os.path.join(td, "aus.txt")
        soll_mitschrift(faelle, erw, packs, pfad)
        v = vergleiche(faelle, erw, packs, lies_aus(pfad))
        for k, text in ARTEN:
            if k == "pack":
                continue
            c, fz, wo = v[k]
            melde(c > 0 and fz == 0, "%-9s %5d Prüfungen, %d Fehler %s" % (k, c, fz, wo or ""))
        # Verfälschungen: je ein Wert einer Zeilenart → genau die zugehörige Art meldet Fehler
        zeilen = open(pfad).read().splitlines()

        def faelsche(kennung, feld, art):
            zz = list(zeilen)
            for i, z in enumerate(zz):
                t = z.split()
                if t[0] == kennung and len(t) > feld:
                    t[feld] = "%x" % (int(t[feld], 16) ^ 1)
                    zz[i] = " ".join(t)
                    break
            open(pfad, "w").write("\n".join(zz) + "\n")
            w = vergleiche(faelle, erw, packs, lies_aus(pfad))
            return w[art][1] >= 1 and sum(e[1] for k, e in w.items() if k != art) == 0
        for kennung, feld, art in (("Y", 3, "y"), ("E", 4, "e"), ("B", 4, "nachbar"), ("B", 6, "delta"), ("B", 9, "anm"),
                                   ("B", 11, "anm"), ("SET", 8, "schwellen"), ("LMAX", 2, "schwellen"), ("RING", 5, "ring"),
                                   ("REF", 3, "ring"), ("PKT", 8, "paket"), ("PKT", 4, "paket"), ("EV", 3, "ereignis"),
                                   ("CNT", 2, "zaehler"), ("SJ", 7, "schlitz"), ("SJ", 8, "schlitz")):
            melde(faelsche(kennung, feld, art), "Verfälschung %s Feld %d erkannt als „%s“" % (kennung, feld, art))
        # Folge von Hand: späte Referenz im Takt 0 zählt, im Takt 1 nicht; en = 0 leert den Ring; Zeitregel dicht
        nm = {f["name"].split(" ")[0]: (f, e) for f, e in zip(faelle, erw)}
        s0, s1, sn = nm["spaet_0"][1], nm["spaet_1"][1], nm["nach_spaet"][1]
        melde(len(s0["refs"]) == 1 and len(s1["refs"]) == 1 and s1["soll"]["ring"] == s0["soll"]["ring"]
              and sn["soll"]["ring"] != s1["soll"]["ring"] and sn["soll"]["ring"][0][1:] == s1["soll"]["ring"][0][:-1],
              "späte Referenz: Takt 0 im Ring dieses Symbols, Takt 1 erst im Ring des nächsten")
        melde(nm["nach_en_0"][1]["soll"]["set"]["gt"] == 0 and not any(nm["nach_en_0"][1]["soll"]["paket"])
              and nm["still_en_0"][1]["refs"] == [] and nm["nach_rx_en_0"][1]["soll"]["set"]["gt"] == 1,
              "en = 0 leert den Ring (Paket danach 52 × 0), rx_en = 0 nicht")
        melde(nm["dicht"][1]["refs"] == [1, 1] and nm["annahme_grenze"][1]["refs"] == [1, 1, 0]
              and nm["folge_t2"][1]["refs"] == [1, 0] and nm["eine_referenz"][1]["refs"] == [1],
              "Zeitregel und Annahme: dicht %s, Grenze %s, Folge %s" % (nm["dicht"][1]["refs"], nm["annahme_grenze"][1]["refs"],
                                                                   nm["folge_t2"][1]["refs"]))
        melde(nm["verloren"][1]["pkt"][0] == 0xA7800000 and nm["verloren"][1]["pkt"][5] == 0x10
              and len(nm["folge_t1"][1]["pkt"]) == 19 and (nm["folge_t1"][1]["pkt"][1] >> 11) & 3 == 0
              and (nm["folge_t2"][1]["pkt"][1] >> 11) & 3 == 1, "Paketkopf: verloren len 0/W5 0x10, 19 Worte, slot 0/1")
        # Vektor der Naht §11 Nr. 4: Töne 0, 4, 6, 22 → Maskenbytes 51 00 40 00 00 00
        m = tf.quittungsmaske("E", [1, 1, 1, 1], [1, 0, 1, 1], sr=True, sr_ton=22)
        mb = [sum(int(m[8 * b_ + j]) << j for j in range(8) if 8 * b_ + j < tf.NT) for b_ in range(6)]
        melde(mb == [0x51, 0x00, 0x40, 0, 0, 0], "Naht §11 Nr. 4: Maskenbytes 51 00 40 00 00 00")
        abd, abd_ok, befund = abdeckung(faelle, erw)
        melde(abd_ok, "Abdeckung des Fallsatzes: %s" % "; ".join(abd[1:4]))
        for b_ in befund:
            print("       " + b_)
        s3, s7, n7 = nm["spaet_300"][1], nm["spaet_700"][1], nm["nach_spaet_700"][1]
        melde(s7["soll"]["ring"][0][0] == n7["soll"]["ring"][0][1] and s3["soll"]["ring"] != s7["soll"]["ring"]
              and nm["pegel_hoechst"][1]["soll"]["set"]["nu"] == tf.NU_MIN and nm["pegel_hoechst"][1]["soll"]["set"]["gt"] == 1,
              "späte Referenz in der Rechnung zählt ab dem nächsten Symbol; pegel_hoechst: ν = −512 bei gültigem Ring")
        txt = open(TON, encoding="utf-8").read()
        kon = rtl_konstanten(txt)
        melde(all(g for _, g in kon), "Konstanten in ng_ton_det.v = ton_fest %s" % ", ".join(nm_ for nm_, g in kon if not g))
        maengel = anker_pruefen()
        melde(not maengel, "Mutanten-Anker: %d Mutanten, jeder Anker genau einmal %s" % (len(MUTANTEN), "; ".join(maengel[:4])))
        # ---- C3.25: Vektorsatz C3 schreiben und lesen, Fälle, Sollwerte mit Tafel 4 und Regel 2, Mitschrift, Vergleich
        td4 = os.path.join(td, "vek4")
        fl4 = tf.pruefvektoren_c3(1, 2)
        tf.schreibe_vektoren(td4, fl4)
        vek4 = lies_vek_c3(td4)
        nv4, abw4, erst4 = nachrechnen_c3(vek4)
        melde(nv4 == len(fl4) and abw4 == 0, "C3: Vektorsatz geschrieben, gelesen und nachgerechnet: %d Fälle, %d "
              "abweichend %s" % (nv4, abw4, erst4 or ""))
        f4 = vektor_faelle_c3(vek4)
        f4 += zusatzfaelle_c3(len(f4))
        e4 = erwartungen(f4, regel=2, tafel=4)
        ns4 = lauf_dateien(os.path.join(td, "lauf4"), f4, packs, 1, 6)
        nr4 = sum(len(f["refs"]) + (1 if f["spaet"] is not None else 0) for f in f4)
        melde(len(f4) <= MAXF and ns4 <= MAXSTROM and nr4 <= MAXREF, "C3: Eingabedateien eines Laufs: %d Fälle, %d "
              "Abtastwerte, %d Referenzen" % (len(f4), ns4, nr4))
        pf4 = os.path.join(td, "aus4.txt")
        soll_mitschrift(f4, e4, packs, pf4)
        d4 = lies_aus(pf4)
        v4 = vergleiche(f4, e4, packs, d4)
        v4["ring2"] = vergleiche_r2(f4, e4, d4)
        for k, text in ARTEN + (ART_R2,):
            if k == "pack":
                continue
            c, fz, wo = v4[k]
            melde(c > 0 and fz == 0, "C3 %-9s %5d Prüfungen, %d Fehler %s" % (k, c, fz, wo or ""))
        z4 = open(pf4).read().splitlines()

        def faelsche4(kennung, feld, art, maske=1):
            zz = list(z4)
            for i, zl in enumerate(zz):
                t = zl.split()
                if t[0] == kennung and len(t) > feld:
                    t[feld] = "%x" % (int(t[feld], 16) ^ maske)
                    zz[i] = " ".join(t)
                    break
            open(pf4, "w").write("\n".join(zz) + "\n")
            dd = lies_aus(pf4)
            w = vergleiche(f4, e4, packs, dd)
            w["ring2"] = vergleiche_r2(f4, e4, dd)
            return w[art][1] >= 1 and sum(e[1] for k, e in w.items() if k != art) == 0
        for kennung, feld, art, maske in (("R2", 3, "ring2", 1), ("R2", 5, "ring2", 1), ("R2", 8, "ring2", 1),
                                         ("RING", 4, "ring2", 1 << 23), ("SET", 7, "schwellen", 1), ("REF", 3, "ring", 1),
                                         ("B", 3, "anm", 1)):
            melde(faelsche4(kennung, feld, art, maske), "C3: Verfälschung %s Feld %d erkannt als „%s“" % (kennung, feld, art))
        nm4 = {(f["name"].split(" ")[1] if f["name"].startswith("ton_") else f["name"].split(" ")[0]): (f, e)
               for f, e in zip(f4, e4)}
        so, sp0, na = nm4["c3_sprung_ohne_neue"][1], nm4["c3_sprung_spaet_0"][1], nm4["c3_nach_sprung"][1]
        melde(so["soll"]["nd"] == 0 and so["zustand"]["art"] == 1 and sp0["zustand"] == dict(art=0, zs=0, n=1, n_os=0)
              and sp0["soll"]["nd"] >= 4 and sp0["r2"] == [(0, 0, 1, 1, 0, 8)] and na["zustand"]["n"] == 3,
              "C3: Pegelsprung über die Fallfolge: Ring aus starken verpasst die Töne (%d erkannt), die erste schwache "
              "Referenz beginnt neu (%d erkannt), danach n = 3" % (so["soll"]["nd"], sp0["soll"]["nd"]))
        melde(nm4["c3_stark_dazwischen"][1]["refs"] == [0, 0, 0, 1] and nm4["c3_stark_dazwischen"][1]["zustand"]["n_os"] == 1
              and nm4["c3_nach_en_0"][1]["soll"]["set"]["gt"] == 0 and nm4["c3_stark_nach_en_0"][1]["zustand"]["art"] == 1
              and nm4["c3_stark_nach_en_0"][1]["refs"] == [1, 1, 1] and nm4["c3_verloren"][1]["pkt"][5] == 0x10
              and nm4["c3_nach_verloren"][1]["zustand"] == dict(art=0, zs=0, n=1, n_os=0),
              "C3: starke Referenzen bleiben aus dem normalen Ring, en = 0 leert ihn, danach füllt eine starke; dicht %s"
              % nm4["c3_dicht"][1]["refs"])
        kon4 = rtl_konstanten_c3(txt)
        melde(all(g for _, g in kon4), "C3: Regel 2 in ng_ton_det.v = ton_fest %s" % ", ".join(nm_ for nm_, g in kon4 if not g))
        maengel = anker_pruefen_c3()
        melde(not maengel, "C3: Mutanten-Anker: %d Mutanten der Regel 2, jeder Anker genau einmal %s"
              % (len(MUTANTEN_C3), "; ".join(maengel[:4])))
        rom4 = lies_rom(TONROM4) if os.path.isfile(TONROM4) else []
        melde(len(rom4) == 80 and all(rom4[BIN[i]] == (0x80 | int(tf.TAFEL4.traeger_ton[i])) for i in range(tf.NT)),
              "C3: schlitz_ton4.hex = ton_fest Tafel 4")
        print("C3: %d Fälle (%d aus dem Vektorsatz)" % (len(f4), nv4))
        melde(lader_schneiden(SLOT, os.path.join(td, "inc", "lader_c2.vh")) > 60, "Lader-Arbiter aus ng_rx_slot.v ausschneidbar")
        print("%d Fälle (%d aus dem Vektorsatz), %d Datenpakete" % (len(faelle), nv, len(packs)))
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print("TROCKEN %s" % ("PASS" if ok else "FAIL"))
    return ok


# ---------------------------------------------------------------------------------------------------- Hauptablauf
def main():
    if "--trocken" in sys.argv:
        return 0 if trocken() else 1
    os.makedirs(LOG, exist_ok=True)
    z = zustand_lies()
    packs = pack_saetze(np.random.default_rng(7))
    jetzt = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    if "--mutanten" in sys.argv:
        teil = int(sys.argv[sys.argv.index("--mutanten") + 1])
        if teil == 3:                                   # C3.25: Mutanten der Regel 2 (K9)
            faelle4, erw4, _ = k8_faelle()
            del pruef[:]
            k9_mutanten(faelle4, erw4, packs)
        else:
            faelle, _, _ = k3_faelle()
            del pruef[:]
            k7_mutanten(faelle, packs, teil)
        z["pruef_mut%d" % teil] = list(pruef)
        z["datum_mut%d" % teil] = jetzt
    else:
        k1_lint()
        k2_tafeln()
        faelle, abd, befund = k3_faelle()
        exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
        merke("K4", "Verilator-Bau tb_ton", exe is not None, "rc=%d, %.0f s" % (rc, sek))
        laeufe, zeit = {}, []
        if exe:
            erg, erw = k5_laeufe(exe, faelle, packs)
            laeufe = {k: v[0] for k, v in erg.items()}
            zeit = k6_zeit(erg, faelle, erw)
        # C3.25 (K8): Tontafel 4 und Ring nach Regel 2 – eigener Vektorsatz, eigener Bau, eigene Läufe
        faelle4, erw4, abd4 = k8_faelle()
        laeufe4, zeit4 = k8_laeufe(faelle4, erw4, packs)
        laeufe.update(laeufe4)
        zeit += zeit4
        z.update(abdeckung_c3=abd4,
                 faelle_c3=["%3d %-74s %s %s" % (f["n"], f["name"][:74], "T2" if f["sym"] == 1 else "T1",
                                                 "Stille" if f["art"] else ("verloren" if f["verloren"] else "Paket"))
                            for f in faelle4])
        z.update(datum=jetzt, pruef=list(pruef), laeufe=laeufe, zeit=zeit, abdeckung=abd, befund=befund + t1_statistik(),
                 faelle=["%3d %-62s %s %s" % (f["n"], f["name"][:62], "T2" if f["sym"] == 1 else ("T1" if f["sym"] == 0 else "– "),
                                              "Stille" if f["art"] else ("verloren" if f["verloren"] else "Paket"))
                         for f in faelle])
    json.dump(z, open(ZUSTAND, "w"), indent=1)
    zeile = schreibe_ergebnis(z)
    aufraeumen()
    print(zeile)
    return 0 if " PASS " in zeile else 1


if __name__ == "__main__":
    sys.exit(main())
