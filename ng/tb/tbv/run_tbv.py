#!/usr/bin/env python3
"""run_tbv.py – Prüfstand des T3-Dekoders ng/rtl/ng_tbv.v (Arbeitspaket C3.6, Lauf in C3.12) mit dem Auftraggeber-
Nachbild tb_tbv.v (an Stelle von ng_sw_rx: Aufträge, Softbit-Antworten nach 1 … 3 Takten, Blockbits ohne Gegendruck).

Aufruf (schwere Läufe nur in der Slice, jeder Teil unter 600 s, nacheinander; jeder Teil schreibt ergebnis.txt aus
build/zustand.json neu):
  fpga_ng/tb/run_all.sh -d ng/tb tbv           (= make all = run_tbv.py: K1–K6)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tbv mutanten1   (K7, erste Hälfte)
  … mutanten2 (K7, zweite Hälfte)
  python3 ng/tb/tbv/run_tbv.py --trocken
      Selbsttest der Python-Seite ohne Verilator (unter 30 s): Vektoren schreiben, lesen und nachrechnen, Fälle,
      Eingabedateien, Soll-Mitschrift, Vergleich, Verfälschungen, Portliste und Mutanten-Anker in ng_tbv.v.
      Letzte Zeile TROCKEN PASS|FAIL.

Sollwerte: ng/sim/tbv_fest.py (E4 … E9). Für die 36 Fälle des Vektorsatzes ng/tb/tbv/vek (Arbeitspaket C3.1:
tbv_fest.py --vektoren; fehlt er, erzeugt ihn dieses Skript nach build/vek) gelten die Werte aus den DATEIEN (soft.hex,
bm.hex, pm_tNNN.hex, d.hex, aus.hex), nachgerechnet mit dem Modell (K3); für die Zusatzfälle rechnet das Skript mit
tbv_fest.dekodiere. Antwort auf die Anforderung (Strom i, Kodebit k) = soft[TBV_PERM[i·K + k]] (C3-Naht §6.1 S4).

Fälle (Reihenfolge im Lauf)
  Vektorsatz   36 Fälle (AL1, AL2, AL3, SB, RA × rauschfrei, schwach, 1-%-Punkt, 3 dB darunter, Sättigung, alle 0;
               Steuerworte mit Kennung 0xFFFF/0xFFFE); einige als Folgeauftrag („Rückstau“: tv_job_valid steht schon
               während des vorigen Auftrags, angenommen erst im Takt nach dessen tv_out_last)
  Zusatzfälle  je Blockart: zufällige Softbits (z auch bei m = 0 zufällig – m = 0 ist Löschung), halb gelöscht, alle
               |m| = 12 mit zufälligem z (größter Zuwachs der Pfadmetriken, Überlauf modulo 512), fast alles gelöscht
               (Gleichstände in ACS und Endzustand), alle {z = 1, m = 12}; dazu je Blockart ein mit dem Modell gesuchter
               Fall, in dem ein falsch gewähltes Entscheidungswort im Vorlauf der Rückverfolgung (Schritt T − 2) die
               Zustandsfolge ändert (in den 36 Vektoren sind dort die Entscheidungen beider Geschwisterzustände gleich)
  Abbrüche     rst einen Takt lang mitten im Auftrag: bei der ersten Anforderung, im ACS (SB, RA), in der Suche, in der
               Rückverfolgung nach den ersten Blockbits; am Anforderungstakt stellt der Prüfling im Rücksetztakt noch
               eine Anforderung; die Antworten des abgebrochenen Versuchs kommen verfälscht weiter. Derselbe Fall läuft
               sofort noch einmal.
Läufe: lat1 (Antwort nach 1 Takt), lat3 (nach 3 Takten = Zeitvorgabe der Naht), zufall (1 … 3 Takte); gleiche Fälle.

Prüfpunkte (jeder zählt in checks):
  K1  verilator --lint-only -Wall wie im Zusammenbau (-y ng/rtl -y fpga_ng/rtl) für ng_tbv: Exit 0, keine Meldung;
      dazu iverilog -g2001 -Wall (Stufe 1 von fpga_ng/tools/lint.sh): Exit 0, keine Meldung
  K2  Portliste von ng_tbv = C3-Naht §5.1 (Namen, Richtungen, Breiten); Polynome = tbv_fest.POLY, Zweigmarken daraus =
      tbv_fest.LAB; RUHE ≥ 2 (Antwortlatenz 3 nach dem Rücksetztakt)
  K3  Vektorsatz gelesen (36 Fälle) und mit dem Modell nachgerechnet (soft aus q über E2/E3, BM, Pfadmetriken an den
      Schnappschüssen, Entscheidungen, bester Endzustand, Blockbits); Fälle gebaut; Abdeckung (Überlauf modulo 512,
      Gleichstand beim Endzustand, Endzustand mit s*[0] ≠ s*[1])
  K4  Verilator-Bau tb_tbv
  K5  Läufe lat1, lat3, zufall: Summenzeile PASS (Protokoll im Prüfstand, Wachhund); je Fall Blockbits, Entscheidungsworte
      aller Schritte, Pfadmetriken an den Schnappschüssen, Zweigmetriken (Schritte t < K), bester Endzustand und seine
      Metrik, Zustandsfolge der Rückverfolgung, Dauer ≤ 36·K + 104, Abbruch (Ausgabe davor = Anfang der Sollfolge, kein Ende, Annahme frühestens RUHE + 1
      Takte nach dem Rücksetztakt), Folgeauftrag (Annahme im Takt nach tv_out_last), jeder Fall beendet
  K6  Zeit: größte Dauer Annahme → tv_out_last je Blockart ≤ 1 400 / 2 408 / 1 328 Takte (C3-Naht §5.2) im Lauf lat3;
      Tabelle aller Läufe
  K7  Mutanten (Teile mutanten1/mutanten2): der Lauf lat3 muss jeden als FAIL erkennen
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT tbv PASS checks=<n> failed=0  (bzw. FAIL).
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
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(HERE, "vek")             # Vektorsatz aus C3.1 (tbv_fest.py --vektoren)
VEKB = os.path.join(B, "vek")               # Ersatz, wenn VEK fehlt
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
ZUSTAND = os.path.join(B, "zustand.json")
TB = os.path.join(HERE, "tb_tbv.v")
TBV = os.path.join(RTL, "ng_tbv.v")
AUFRUF = ("fpga_ng/tb/run_all.sh -d ng/tb tbv (= make all, K1–K6); in der Slice nacheinander: make -C ng/tb/tbv "
          "mutanten1, mutanten2")
JOBS = 4                            # Verilator -j beim Hauptbau
MUT_JOBS = 4                        # Mutanten nebeneinander, je -j 1 (zusammen 4 Übersetzer)
MAXF, FW = 128, 16
RUHE = 3                            # ng_tbv.v RUHE: Takte nach rst ohne Annahme (Entscheidung E5)
VORGABE = {36: 1400, 64: 2408, 34: 1328}   # 36·K + 104 (C3-Naht §5.2)
ART_K = {"SW": 36, "SB": 64, "RA": 34}
LAEUFE = [("lat1", 1, 11), ("lat3", 3, 12), ("zufall", 0, 13)]   # (Name, modus, seed)
MUT_LAUF = 1                        # Index in LAEUFE für die Mutanten (lat3)
# Ports nach C3-Naht §5.1 (dazu clk, rst wie jedes NG-Modul): (Richtung, Name, Breite)
PORTS = [("input", "clk", 1), ("input", "rst", 1), ("input", "tv_job_valid", 1), ("output", "tv_job_ready", 1),
         ("input", "tv_job_k", 7), ("output", "tv_sb_re", 1), ("output", "tv_sb_strom", 2), ("output", "tv_sb_k", 6),
         ("input", "tv_sb_valid", 1), ("input", "tv_sb_data", 5), ("output", "tv_out_valid", 1),
         ("output", "tv_out_idx", 6), ("output", "tv_out_bit", 1), ("output", "tv_out_last", 1), ("output", "tv_busy", 1)]
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
import tbv_fest as tv               # noqa: E402

LAB = [int(x) for x in tv.LAB]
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


def lies_hex(pfad):
    return [int(z, 16) for z in open(pfad) if z.strip()]


# ---------------------------------------------------------------------------------------------------- Sollwerte
def schnapp_liste(K, T, t0):
    """Schnappschuss-Schritte wie tbv_fest._ein_fall"""
    return sorted({0, 1, 7, K - 1, K, t0, t0 + K - 1, T - 1})


def v_aus_soft(soft):
    """Antwortworte {z, m} → Softbit als Zahl (TV: v = z ? −m : m; m = 0 Löschung)"""
    s = np.asarray(soft, dtype=np.int64)
    z, m = (s >> 4) & 1, s & 15
    return np.where(z == 1, -m, m)


def d_worte(d):
    """Entscheidungen (T, 64) bool → T Zahlen, Bit 2s + x = Entscheidung von Zustand 2s + x"""
    w = d.astype(np.uint64) << np.arange(64, dtype=np.uint64)[None, :]
    return [int(x) for x in np.bitwise_or.reduce(w, axis=1)]


def erwartung(soft, art):
    """Sollwerte eines Auftrags aus dem Modell (E4–E9)"""
    K = tv.ARTEN[art]
    T, t0 = tv.bitfolge(art)
    sn = schnapp_liste(K, T, t0)
    v = v_aus_soft(soft)[None, :]
    a = tv.dekodiere(v, art, schnapp=sn, mit_d=True)
    bm = tv.zweigmetriken(v, art)[0]
    best = int(a["best"][0])
    return dict(K=K, T=T, t0=t0, sn=sn, bits=[int(x) for x in a["bits"][0]], d=d_worte(a["d"][:, 0, :]),
                pm={t: [int(x) for x in a["schnapp"][t][0]] for t in sn},
                bm=[[int(bm[k, lam]) for lam in range(8)] for k in range(K)], best=best, pm_best=int(a["pm"][0, best]))


def lies_vek(ordner):
    """Vektorsatz von tbv_fest.schreibe_vektoren → Liste von Fällen (name, art, soft, soll aus den Dateien, q)"""
    faelle = []
    for z in open(os.path.join(ordner, "faelle.txt"), encoding="utf-8"):
        t = z.split()
        if len(t) < 2 or not t[0].isdigit():
            continue
        p = os.path.join(ordner, "%s_%s" % (t[0], t[1]))
        info = {}
        for zi in open(os.path.join(p, "info.txt"), encoding="utf-8"):
            if "=" in zi:
                k, v = zi.split("=", 1)
                info[k.strip()] = v.strip()
        art = info["art"]
        K, T, t0 = int(info["K"]), int(info["T"]), int(info["t0"])
        sn = schnapp_liste(K, T, t0)
        aus = lies_hex(os.path.join(p, "aus.hex"))
        bml = lies_hex(os.path.join(p, "bm.hex"))
        soll = dict(K=K, T=T, t0=t0, sn=sn, bits=[(aus[2] >> (K - 1 - m)) & 1 for m in range(K)],
                    d=lies_hex(os.path.join(p, "d.hex")),
                    pm={s: lies_hex(os.path.join(p, "pm_t%03d.hex" % s)) for s in sn},
                    bm=[bml[8 * k:8 * k + 8] for k in range(K)], best=aus[0], pm_best=aus[1])
        q = [v - 64 if v >= 32 else v for v in lies_hex(os.path.join(p, "q.hex"))]
        faelle.append(dict(name="%s_%s" % (t[0], t[1]), fall=t[1], art=art, soft=lies_hex(os.path.join(p, "soft.hex")),
                           soll=soll, q=q, info=info))
    return faelle


def nachrechnen(vek):
    """Vektorsatz mit dem Modell nachrechnen → (Zahl, Abweichungen, erster Name)"""
    abw, erst = 0, None
    for f in vek:
        art = f["art"]
        L = tv.ring_l(art)
        S = tv.ringsumme(np.array([f["q"]], dtype=np.int64), L)
        v = tv.softbits(S)
        z, m = tv.zm(v[0], S[0])
        soft = [int((a << 4) | b) for a, b in zip(z, m)]
        e = erwartung(f["soft"], art)
        gut = soft == f["soft"] and int(f["info"]["K"]) == tv.ARTEN[art] and (e["T"], e["t0"]) == (
            int(f["info"]["T"]), int(f["info"]["t0"]))
        for k in ("bits", "d", "pm", "bm", "best", "pm_best"):
            gut &= e[k] == f["soll"][k]
        if not gut:
            abw += 1
            erst = erst or f["name"]
    return len(vek), abw, erst


def zusatzfaelle():
    rng = np.random.default_rng(20261129)
    aus = []
    for art in ("SW", "SB", "RA"):
        L = tv.ring_l(art)
        gleich_m = np.zeros(L, dtype=np.int64)
        gleich_m[rng.choice(L, 3, replace=False)] = 1
        muster = (("zufall", rng.integers(0, 2, L), rng.integers(0, 13, L)),
                  ("loesch", rng.integers(0, 2, L), 12 * rng.integers(0, 2, L)),
                  ("stark", rng.integers(0, 2, L), np.full(L, 12)),
                  ("gleich", rng.integers(0, 2, L), gleich_m),
                  ("eins", np.ones(L, dtype=np.int64), np.full(L, 12)))
        for nm, z, m in muster:
            soft = [int((a << 4) | b) for a, b in zip(z, m)]
            aus.append(dict(name="zus_%s_%s" % (art, nm), fall=nm, art=art, soft=soft, soll=erwartung(soft, art)))
        # gezielt gesucht: ein falsch gewähltes Wort im Vorlauf der Rückverfolgung (Schritt T − 2) wird sichtbar
        for _ in range(400):
            soft = [int((a << 4) | b) for a, b in zip(rng.integers(0, 2, L), rng.integers(0, 13, L))]
            e = erwartung(soft, art)
            if vorlauf_sichtbar(e):
                aus.append(dict(name="zus_%s_vorlauf" % art, fall="vorlauf", art=art, soft=soft, soll=e))
                break
    return aus


def vorlauf_sichtbar(s):
    """s*[0] ≠ s*[1] und D[T − 2][x] ≠ D[T − 2][x ^ 1] mit x = s_(T−2): liest die Rückverfolgung für Schritt T − 2 das
    Wort s*[0] statt s*[1], ändert sich die Zustandsfolge (Prüfpunkt „rueck“)"""
    b, T, d = s["best"], s["T"], s["d"]
    x = (b >> 1) | (((d[T - 1] >> b) & 1) << 5)
    return (b & 1) != ((b >> 1) & 1) and ((d[T - 2] >> x) & 1) != ((d[T - 2] >> (x ^ 1)) & 1)


# Abbrüche: (Name, Vektorfall, Flags, Takt); Flag 2 Abbruch, 4 am Anforderungstakt
ABBRUECHE = [("abb_start", "AL3_1pc", 6, 1), ("abb_acs_sb", "SB_1pc", 6, 700), ("abb_acs_ra", "RA_tief", 6, 333),
             ("abb_such", "AL2_1pc", 2, 1172), ("abb_rueck", "AL1_rauschfrei", 2, 1290)]
FOLGE = ("AL1_schwach", "AL1_1pc", "AL1_tief", "AL2_schwach", "SB_schwach", "RA_schwach")


def faelle_bauen(vek):
    rng = np.random.default_rng(7)
    faelle = []
    for f in vek:
        g = dict(f, flags=1 if f["fall"] in FOLGE else 0, takt=0, pause=int(rng.integers(0, 13)))
        faelle.append(g)
    for f in zusatzfaelle():
        faelle.append(dict(f, flags=0, takt=0, pause=int(rng.integers(0, 4))))
    nach_name = {f["fall"]: f for f in vek}
    for nm, quelle, flags, takt in ABBRUECHE:
        if quelle in nach_name:
            q = nach_name[quelle]
            faelle.append(dict(name=nm, fall=quelle, art=q["art"], soft=q["soft"], soll=q["soll"], flags=flags, takt=takt,
                               pause=2))
    for i, f in enumerate(faelle):
        f["n"] = i
    return faelle


def abdeckung(faelle):
    """→ (Zeilen, ok): Überlauf modulo 512, Gleichstand beim Endzustand, s*[0] ≠ s*[1], Fälle je Blockart"""
    ueber = gleich = bits01 = vorl = 0
    je = {}
    for f in faelle:
        if f.get("flags", 0) & 2:
            continue
        art = f["art"]
        je[art] = je.get(art, 0) + 1
        a = tv.dekodiere(v_aus_soft(f["soft"])[None, :], art, tv.VORGABE.kopie(w=None))
        ueber += int(a["pm"].max() >= 512)
        pm = np.array(f["soll"]["pm"][f["soll"]["T"] - 1])
        gleich += int((pm == f["soll"]["pm_best"]).sum() >= 2)
        bits01 += int((f["soll"]["best"] & 1) != ((f["soll"]["best"] >> 1) & 1))
        vorl += int(vorlauf_sichtbar(f["soll"]))
    zeilen = ["Fälle je Blockart (ohne Abbrüche): %s" % ", ".join("%s %d" % kv for kv in sorted(je.items())),
              "Pfadmetrik ≥ 512 in unbegrenzter Rechnung (Überlauf modulo 512 geprüft): %d Fälle" % ueber,
              "mehrere Zustände mit der kleinsten Endmetrik (Gleichstand in E8): %d Fälle" % gleich,
              "bester Endzustand mit s*[0] ≠ s*[1] (Vorlauf der Rückverfolgung): %d Fälle" % bits01,
              "davon falsches Vorlaufwort für Schritt T − 2 in der Zustandsfolge sichtbar: %d Fälle" % vorl]
    return zeilen, (ueber >= 3 and gleich >= 3 and bits01 >= 3 and vorl >= 3 and len(je) == 3)


def lauf_dateien(ordner, faelle):
    """faelle.hex (FW Worte je Fall), antw.hex (192 Antworten je Fall) → Zahl der Fälle"""
    os.makedirs(ordner, exist_ok=True)
    zf, za = [], []
    for n, f in enumerate(faelle):
        s = f["soll"]
        K = s["K"]
        w = [K, f["flags"], f["takt"], f["pause"]] + list(s["sn"]) + [n, 0, 0, 0]
        assert len(w) == FW
        zf += ["%016X" % x for x in w]
        perm = tv.TBV_PERM[f["art"]]
        for i in range(3):
            for k in range(64):
                za.append("%02X" % (f["soft"][int(perm[i * K + k])] if k < K else 0))
    open(os.path.join(ordner, "faelle.hex"), "w").write("\n".join(zf) + "\n")
    open(os.path.join(ordner, "antw.hex"), "w").write("\n".join(za) + "\n")
    return len(faelle)


# ---------------------------------------------------------------------------------------------------- Mitschrift
def lies_aus(pfad):
    d = dict(JOB={}, END={}, ABB={}, BM={}, PM={}, D={}, TS={}, OUT={}, BEST={}, PROT=[], WD=[])
    for z in open(pfad, encoding="utf-8", errors="replace"):
        t = z.split()
        if not t:
            continue
        k = t[0]
        try:
            if k == "PROT":
                d["PROT"].append(" ".join(t[1:]))
            elif k == "WD":
                d["WD"].append(int(t[1]))
            elif k == "ABB":
                d["ABB"][int(t[1])] = int(t[2])
            else:
                key = (int(t[1]), int(t[2]))
                if k == "JOB":
                    d["JOB"][key] = int(t[3])
                elif k == "END":
                    d["END"][key] = (int(t[3]), int(t[4]))
                elif k == "BM":
                    d["BM"].setdefault(key, {})[(int(t[3]), int(t[4]))] = ([int(x, 16) for x in t[5:9]],
                                                                          [int(x, 16) for x in t[9:13]])
                elif k == "PM":
                    d["PM"].setdefault(key, {}).setdefault(int(t[3]), {})[int(t[4])] = [int(x, 16) for x in t[5:13]]
                elif k == "D":
                    d["D"].setdefault(key, {}).setdefault(int(t[3], 16), []).append(int(t[4], 16))
                elif k == "TS":
                    d["TS"].setdefault(key, []).append((int(t[3]), int(t[4])))
                elif k == "OUT":
                    d["OUT"].setdefault(key, []).append((int(t[3]), int(t[4]), int(t[5]), int(t[6])))
                elif k == "BEST":
                    d["BEST"][key] = (int(t[3]), int(t[4], 16))
        except (ValueError, IndexError):
            d["PROT"].append("Mitschrift unlesbar: %s" % z.strip()[:60])
    return d


def verschraenkt(w0, w1):
    """Worte 0 (gerade Zustände) und 1 (ungerade) → D[t] mit Bit 2s + x"""
    return sum((((w0 >> s) & 1) << (2 * s)) | (((w1 >> s) & 1) << (2 * s + 1)) for s in range(32))


def soll_folge(s):
    K, t0 = s["K"], s["t0"]
    return [(t % K, s["bits"][t % K]) for t in range(t0 + K - 1, t0 - 1, -1)]


def soll_zustaende(s):
    """Rückverfolgung (E9): [(t, s_t)] für t = T − 1 … t0 aus dem besten Endzustand und den Soll-Entscheidungen"""
    st, aus = s["best"], []
    for t in range(s["T"] - 1, s["t0"] - 1, -1):
        aus.append((t, st))
        st = (st >> 1) | (((s["d"][t] >> st) & 1) << 5)
    return aus


ARTEN = (("bits", "Blockbits: K Pulse, idx-Folge, last am K-ten, Block = Soll (E9)"),
         ("entscheidung", "Entscheidungsworte D[t] aller T Schritte, je Adresse einmal geschrieben (E6, E1)"),
         ("pm", "Pfadmetriken an den Schnappschüssen (E6, modulo 512)"),
         ("bm", "Zweigmetriken BM(λ_s), BM(7 − λ_s) je Schmetterling, Schritte t < K (E4, E5)"),
         ("best", "bester Endzustand und seine Pfadmetrik (E8)"),
         ("rueck", "Zustandsfolge der Rückverfolgung s_t, t = T − 1 … t0 (E9, Vorauslesen E1)"),
         ("zeit", "Dauer Annahme → tv_out_last ≤ 36·K + 104 je Fall (C3-Naht §5.2)"),
         ("abbruch", "rst im Auftrag: Ausgabe davor = Anfang der Sollfolge, kein Ende, Annahme ≥ RUHE + 1 Takte danach"),
         ("folge", "Folgeauftrag (Rückstau): angenommen im Takt nach tv_out_last des vorigen"),
         ("vollst", "jeder Fall beendet, kein Wachhund"))


def vergleiche(faelle, d):
    v = {k: [0, 0, ""] for k, _ in ARTEN}

    def pr(k, ok, wo):
        v[k][0] += 1
        if not ok:
            v[k][1] += 1
            v[k][2] = v[k][2] or wo
    for n, f in enumerate(faelle):
        s = f["soll"]
        K, T = s["K"], s["T"]
        abg = n in d["ABB"]
        key = (n, 1 if abg else 0)
        nm = "%d %s" % (n, f["name"])
        fertig = key in d["END"]
        pr("vollst", fertig and n not in d["WD"], nm)
        if not fertig:
            continue
        folge = soll_folge(s)
        outs = d["OUT"].get(key, [])
        pr("bits", [(o[0], o[1]) for o in outs] == folge and [o[2] for o in outs] == [0] * (K - 1) + [1], nm)
        dw = d["D"].get(key, {})
        ok = sorted(dw) == list(range(2 * T)) and all(len(x) == 1 for x in dw.values())
        if ok:
            ok = all(verschraenkt(dw[2 * t][0], dw[2 * t + 1][0]) == s["d"][t] for t in range(T))
        pr("entscheidung", ok, nm)
        pmd = d["PM"].get(key, {})
        ok = sorted(pmd) == list(s["sn"])
        if ok:
            ok = all(sorted(pmd[t]) == list(range(8)) and [x for g in range(8) for x in pmd[t][g]] == s["pm"][t]
                     for t in s["sn"])
        pr("pm", ok, nm)
        bmd = d["BM"].get(key, {})
        ok = sorted(bmd) == [(t, g) for t in range(K) for g in range(8)]
        if ok:
            for (t, g), (lw, gw) in bmd.items():
                for j in range(4):
                    lam = LAB[4 * g + j]
                    ok &= lw[j] == s["bm"][t % K][lam] and gw[j] == s["bm"][t % K][7 - lam]
        pr("bm", ok, nm)
        pr("best", d["BEST"].get(key) == (s["best"], s["pm_best"]), nm)
        pr("rueck", d["TS"].get(key, []) == soll_zustaende(s), nm)
        dauer = d["END"][key][1]
        pr("zeit", dauer <= 36 * K + 104, "%s: %d Takte" % (nm, dauer))
        if f["flags"] & 2:
            if abg and (n, 1) in d["JOB"]:
                pre = d["OUT"].get((n, 0), [])
                ok = [(o[0], o[1], o[2]) for o in pre] == [(a, b, 0) for a, b in folge[:len(pre)]]
                ok &= (n, 0) not in d["END"] and len(pre) < K
                abst = d["JOB"][(n, 1)] - d["ABB"][n]
                ok &= abst >= RUHE + 1
                pr("abbruch", ok, "%s: Annahme %d Takte nach dem Rücksetztakt, %d Blockbits davor" % (nm, abst, len(pre)))
            else:
                pr("abbruch", False, "%s: kein Abbruch ausgelöst" % nm)
        if (f["flags"] & 1) and n > 0:
            vk = (n - 1, 1 if (n - 1) in d["ABB"] else 0)
            ok = vk in d["END"] and d["JOB"].get((n, 0)) == d["END"][vk][0] + 1
            pr("folge", ok, nm)
    return v


def dauer_tafel(faelle, d):
    """→ {art: (min, max, Zahl)} der Dauer Annahme → tv_out_last (letzter Versuch je Fall)"""
    je = {}
    for n, f in enumerate(faelle):
        key = (n, 1 if n in d["ABB"] else 0)
        if key in d["END"]:
            je.setdefault(f["art"], []).append(d["END"][key][1])
    return {a: (min(w), max(w), len(w)) for a, w in je.items()}


def soll_mitschrift(faelle, pfad, lat=3):
    """Mitschrift, wie sie ein fehlerfreier Lauf schreibt (für den Trockenlauf); Dauer nach der Taktrechnung in ng_tbv.v"""
    z = []
    takt = 12
    for n, f in enumerate(faelle):
        s = f["soll"]
        K, T, t0 = s["K"], s["T"], s["t0"]
        dauer = 8 * T + 73 + lat + (T - t0)
        folge = soll_folge(s)
        versuche = [0, 1] if f["flags"] & 2 else [0]
        for v in versuche:
            z.append("JOB %d %d %d" % (n, v, takt))
            if v == 0 and len(versuche) == 2:
                for i, (a, b) in enumerate(folge[:5]):
                    z.append("OUT %d 0 %d %d 0 %d" % (n, a, b, takt + 100 + i))
                z.append("ABB %d %d" % (n, takt + 200))
                takt += 200 + RUHE + 1
                continue
            for t in range(K):
                for g in range(8):
                    lw = [s["bm"][t % K][LAB[4 * g + j]] for j in range(4)]
                    gw = [s["bm"][t % K][7 - LAB[4 * g + j]] for j in range(4)]
                    z.append("BM %d %d %d %d %s" % (n, v, t, g, " ".join("%02x" % x for x in lw + gw)))
            for t in s["sn"]:
                for g in range(8):
                    z.append("PM %d %d %d %d %s" % (n, v, t, g, " ".join("%03x" % x for x in s["pm"][t][8 * g:8 * g + 8])))
            for t in range(T):
                dt = s["d"][t]
                w0 = sum(((dt >> (2 * q)) & 1) << q for q in range(32))
                w1 = sum(((dt >> (2 * q + 1)) & 1) << q for q in range(32))
                z.append("D %d %d %03x %08x" % (n, v, 2 * t, w0))
                z.append("D %d %d %03x %08x" % (n, v, 2 * t + 1, w1))
            for t, st in soll_zustaende(s):
                z.append("TS %d %d %d %d" % (n, v, t, st))
            for i, (a, b) in enumerate(folge):
                z.append("OUT %d %d %d %d %d %d" % (n, v, a, b, int(i == K - 1), takt + dauer - K + 1 + i))
            z.append("BEST %d %d %d %03x" % (n, v, s["best"], s["pm_best"]))
            z.append("END %d %d %d %d" % (n, v, takt + dauer, dauer))
            takt += dauer + 1
    open(pfad, "w").write("\n".join(z) + "\n")


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "-y", RTL, "-y", os.path.join(FN, "rtl"),
                       "--top-module", "ng_tbv", TBV], os.path.join(LOG, "lint_ng_tbv.log"))
    zeilen = [z for z in aus.splitlines() if z.strip()]
    merke("K1", "lint ng_tbv (verilator -Wall wie im Zusammenbau)", rc == 0 and not zeilen,
          "rc=%d, %d Zeilen Ausgabe" % (rc, len(zeilen)))
    rc, aus, _ = lauf(["iverilog", "-g2001", "-Wall", "-o", os.path.join(B, "ivl_ng_tbv.vvp"), TBV],
                      os.path.join(LOG, "lint_iverilog.log"))
    zeilen = [z for z in aus.splitlines() if z.strip()]
    merke("K1", "iverilog -g2001 -Wall ng_tbv (Stufe 1 von fpga_ng/tools/lint.sh)", rc == 0 and not zeilen,
          "rc=%d, %d Zeilen Ausgabe" % (rc, len(zeilen)))


def portliste(txt):
    """Ports aus dem Modulkopf von ng_tbv.v → Liste (Richtung, Name, Breite)"""
    m = re.search(r"module ng_tbv \((.*?)\);", txt, re.S)
    if not m:
        return []
    aus = []
    for z in m.group(1).splitlines():
        z = z.split("//")[0]
        q = re.match(r"\s*(input|output)\s+(?:wire|reg)\s*(?:\[(\d+):0\])?\s*(\w+)", z)
        if q:
            aus.append((q.group(1), q.group(3), int(q.group(2)) + 1 if q.group(2) else 1))
    return aus


def rtl_konstanten(txt):
    """Polynome, Zweigmarken, RUHE in ng_tbv.v → Liste (Name, ok)"""
    pol = [re.search(r"localparam \[6:0\] POLY%d = 7'h([0-9A-Fa-f]{2});" % i, txt) for i in range(3)]
    pv = [int(p.group(1), 16) if p else -1 for p in pol]
    par = lambda x: bin(x).count("1") & 1          # noqa: E731
    lab = [4 * par((2 * s) & pv[0]) + 2 * par((2 * s) & pv[1]) + par((2 * s) & pv[2]) for s in range(32)]
    m = re.search(r"localparam \[1:0\] RUHE  = 2'd(\d);", txt)
    ruhe = int(m.group(1)) if m else -1
    return [("Polynome 0x6D, 0x4F, 0x57 = tbv_fest.POLY", tuple(pv) == tuple(int(x) for x in tv.POLY)),
            ("Zweigmarken λ_s aus den Polynomen = tbv_fest.LAB", lab == LAB),
            ("RUHE = %d (≥ 2, Prüfstand nimmt %d an)" % (ruhe, RUHE), ruhe == RUHE and ruhe >= 2)]


def k2_konstanten():
    txt = open(TBV, encoding="utf-8").read()
    pl = portliste(txt)
    merke("K2", "Portliste ng_tbv = C3-Naht §5.1 (Namen, Richtungen, Breiten, Reihenfolge)", pl == PORTS,
          "%d Ports" % len(pl) if pl == PORTS else "abweichend: %s" % [p for p in pl if p not in PORTS][:3])
    kon = rtl_konstanten(txt)
    merke("K2", "Polynome, Zweigmarken, RUHE in ng_tbv.v = tbv_fest", all(ok for _, ok in kon),
          ", ".join(nm for nm, ok in kon if not ok) or "%d Angaben" % len(kon))


# ---------------------------------------------------------------------------------------------------- K3
def k3_faelle():
    ordner = VEK
    if not os.path.isfile(os.path.join(VEK, "faelle.txt")):
        ordner = VEKB
        shutil.rmtree(VEKB, ignore_errors=True)
        rc, _, sek = lauf(["python3", os.path.join(NG, "sim", "tbv_fest.py"), "--vektoren", VEKB],
                          os.path.join(LOG, "vektoren.log"), timeout=300)
        merke("K3", "Vektorsatz fehlt in ng/tb/tbv/vek – erzeugt nach build/vek (tbv_fest.py --vektoren)", rc == 0,
              "rc=%d, %.0f s" % (rc, sek))
    try:
        vek = lies_vek(ordner)
    except (OSError, ValueError, KeyError, IndexError) as e:
        vek = []
        merke("K3", "Vektorsatz lesbar", False, "%s: %s" % (type(e).__name__, e))
    nv, abw, erst = nachrechnen(vek)
    merke("K3", "Vektorsatz %s: Dateien = Modell (soft, BM, PM, D, Endzustand, Blockbits)" % os.path.relpath(ordner, NG),
          nv == 36 and abw == 0, "%d Fälle, %d abweichend%s" % (nv, abw, "" if not erst else " (%s)" % erst))
    faelle = faelle_bauen(vek)
    merke("K3", "Fälle gebaut (≤ %d)" % MAXF, nv > 0 and len(faelle) <= MAXF and sum(1 for f in faelle if f["flags"] & 2)
          == len(ABBRUECHE), "%d Fälle: %d Vektorsatz, %d Zusatz, %d Abbrüche, %d Folgeaufträge" % (
              len(faelle), nv, sum(1 for f in faelle if f["name"].startswith("zus_")),
              sum(1 for f in faelle if f["flags"] & 2), sum(1 for f in faelle if f["flags"] & 1)))
    abd, ok = abdeckung(faelle)
    merke("K3", "Abdeckung: Überlauf modulo 512, Gleichstand in E8, s*[0] ≠ s*[1], Vorlaufwort sichtbar (je ≥ 3)", ok,
          "; ".join(abd[1:]))
    return faelle, abd


# ---------------------------------------------------------------------------------------------------- K4 – K6
def bau(mdir, log, quelle=None, jobs=JOBS):
    os.makedirs(mdir, exist_ok=True)
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                         "-j", str(jobs), "--Mdir", mdir, "--top-module", "tb_tbv", "-o", "tb", TB, quelle or TBV],
                        log, timeout=900)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def lauf_einer(exe, wurzel, name, modus, seed, faelle):
    ordner = os.path.join(wurzel, name)
    nf = lauf_dateien(ordner, faelle)
    p = lambda x: os.path.join(ordner, x)       # noqa: E731
    maxt = 20000 + sum(36 * f["soll"]["K"] + 104 + f["pause"] + (3000 if f["flags"] & 2 else 0) for f in faelle)
    args = ["+faelle=" + p("faelle.hex"), "+antw=" + p("antw.hex"), "+aus=" + p("aus.txt"), "+sum=" + p("sim.sum"),
            "+nf=%d" % nf, "+modus=%d" % modus, "+seed=%d" % seed, "+maxtakte=%d" % maxt]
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


def k5_laeufe(exe, faelle):
    erg = {}
    for name, modus, seed in LAEUFE:
        rc, summe, sek, d = lauf_einer(exe, B, name, modus, seed, faelle)
        merke("K5", "Lauf %s: Summenzeile PASS (Protokoll, Wachhund)" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%s, %.0f s" % (summe or "keine Summenzeile", sek))
        if d is None:
            merke("K5", "Lauf %s: Mitschrift lesbar" % name, False)
            continue
        if d["PROT"]:
            merke("K5", "Lauf %s: keine Protokollmeldung" % name, False, d["PROT"][0][:90])
        v = vergleiche(faelle, d)
        for k, text in ARTEN:
            c, fz, wo = v[k]
            merke("K5", "%s: %s" % (name, text), c > 0 and fz == 0,
                  "%d Prüfungen, %d Fehler%s" % (c, fz, "" if not fz else ", erster: %s" % wo))
        erg[name] = (summe, d)
    return erg


def k6_zeit(erg, faelle):
    aus = []
    for name, _, _ in LAEUFE:
        if name not in erg:
            merke("K6", "Zeit: Lauf %s fehlt" % name, False)
            continue
        tafel = dauer_tafel(faelle, erg[name][1])
        if name == LAEUFE[MUT_LAUF][0]:
            for art in ("SW", "SB", "RA"):
                lo, hi, n = tafel.get(art, (None, None, 0))
                K = ART_K[art]
                merke("K6", "%s: Dauer %s (K = %d) ≤ %d Takte (36·K + 104), Antwort nach 3 Takten" % (name, art, K, VORGABE[K]),
                      hi is not None and hi <= VORGABE[K] and n > 0, "höchstens %s Takte, %d Fälle" % (hi, n))
        aus.append("Lauf %s: %s" % (name, "; ".join("%s %d … %d Takte (%d Fälle, Vorgabe %d)" % (
            a, tafel[a][0], tafel[a][1], tafel[a][2], VORGABE[ART_K[a]]) for a in ("SW", "SB", "RA") if a in tafel)))
        d = erg[name][1]
        ab = ["%s %d" % (faelle[n]["name"], d["JOB"][(n, 1)] - t) for n, t in sorted(d["ABB"].items()) if (n, 1) in d["JOB"]]
        aus.append("  Annahme nach dem Rücksetztakt (Takte): %s" % (", ".join(ab) or "–"))
    return aus


# ---------------------------------------------------------------------------------------------------- K7
MUTANTEN = [
    # Zweigmetriken, Marken
    ("polynom2", "localparam [6:0] POLY2 = 7'h57;", "localparam [6:0] POLY2 = 7'h55;"),
    ("bm_strom", "((f_l[1] ^ f_sb[9])  ? f_sb[8:5]   : 4'd0)", "((f_l[1] ^ f_sb[4])  ? f_sb[8:5]   : 4'd0)"),
    ("bm_loeschung", "((f_l[0] ^ f_sb[14]) ? f_sb[13:10] : 4'd0)", "((f_l[0] ^ f_sb[14]) ? f_sb[13:10] : 4'd1)"),
    ("bm_gegenzweig", "bg_q <= f_bm(~lam, sbc_r);", "bg_q <= f_bm(lam, sbc_r);"),
    ("antwort_folge", "2'd1:    sbn_r[9:5]   <= tv_sb_data;", "2'd1:    sbn_r[14:10] <= tv_sb_data;"),
    ("k_umlauf", "rq_k_r <= (rq_k_r == km1_r) ? 6'd0 : rq_k_r + 6'd1;",
     "rq_k_r <= (rq_k_r == km1_r) ? 6'd1 : rq_k_r + 6'd1;"),
    ("uebergabe_frueh", "wire   tr_w        = cmpl_r && (wt_r || (go_r && (g_r == 3'd7) && !ls_r));",
     "wire   tr_w        = cmpl_r && (wt_r || (go_r && (g_r == 3'd6) && !ls_r));"),
    # ACS
    ("acs_gleichstand", "wire       d0 = ~x0[8] & (|x0[7:0]);", "wire       d0 = ~x0[8];"),
    ("acs_8bit", "wire       d1 = ~x1[8] & (|x1[7:0]);", "wire       d1 = ~x1[7] & (|x1[6:0]);"),
    ("acs_wahl", "n1_q <= d1 ? m3 : m2;", "n1_q <= d1 ? m2 : m3;"),
    ("acs_marke", "wire [8:0] m3 = b_q + {3'd0, bl_q};", "wire [8:0] m3 = b_q + {3'd0, bg_q};"),
    ("anfang_null", "a_q  <= fs_r ? 9'd0 : rd_a;", "a_q  <= rd_a;"),
    # Pfadmetrik-Bänke
    ("haelfte_lesen", "wire        rp0 = t_r[0];", "wire        rp0 = ~t_r[0];"),
    ("kreuz_lesen", "wire [8:0] rd_a = g0[0] ? pq_w[9*(2*gj+1) +: 9] : pq_w[9*(2*gj) +: 9];",
     "wire [8:0] rd_a = g0[1] ? pq_w[9*(2*gj+1) +: 9] : pq_w[9*(2*gj) +: 9];"),
    ("kreuz_schreiben", "wire [8:0] wd = (C ^ g2_r[2]) ? nv_w[9*(U+4) +: 9] : nv_w[9*U +: 9];",
     "wire [8:0] wd = (C ^ g2_r[1]) ? nv_w[9*(U+4) +: 9] : nv_w[9*U +: 9];"),
    ("bankadresse", "wire [3:0] ra = {rp0, g0[0] ^ C, g0[2:1]};", "wire [3:0] ra = {rp0, g0[0] ^ C, g0[1], g0[2]};"),
    # Entscheidungsspeicher
    ("wort_letzte_gruppe", "wire        dw0 = v2_r && (g2_r == 3'd7);", "wire        dw0 = v2_r && (g2_r == 3'd6);"),
    ("wort_adresse", "wire [8:0]  dwa = hw_r ? {ht_r, 1'b1} : {ts2_r, 1'b0};",
     "wire [8:0]  dwa = hw_r ? {ht_r, 1'b0} : {ts2_r, 1'b1};"),
    ("wort_bitfolge", "c0_r <= {d0_w, c0_r[31:4]};", "c0_r <= {c0_r[27:0], d0_w};"),
    ("wort1_halten", "h1_r <= c1_r;", "h1_r <= c0_r;"),
    # Suche
    ("such_gleichstand", "if (sc1_r && ((x1_r == 6'd0) || sd_w[8])) begin",
     "if (sc1_r && ((x1_r == 6'd0) || sd_w[8] || (sd_w == 9'd0))) begin"),
    ("such_haelfte", "wire [8:0]  sv_w = x1_r[5] ? f_sel4(bq_w, x1_r[1:0]) : f_sel4(aq_w, x1_r[1:0]);",
     "wire [8:0]  sv_w = x1_r[4] ? f_sel4(bq_w, x1_r[1:0]) : f_sel4(aq_w, x1_r[1:0]);"),
    ("such_paritaet", "t_r <= t_r + 8'd1;", "t_r <= t_r + 8'd0;"),
    # Rückverfolgung, Ausgabe
    ("rueck_vorlauf", "(pf_r == 2'd1) ? bss_r[1] :", "(pf_r == 2'd1) ? bss_r[0] :"),
    ("rueck_voraus", "(pf_r == 2'd2) ? bss_r[2] : tbs_r[3];", "(pf_r == 2'd2) ? bss_r[2] : tbs_r[2];"),
    ("rueck_bit", "wire        tb_d = dq2_r[tbs_r[5:1]];", "wire        tb_d = dq2_r[tbs_r[4:0]];"),
    ("rueck_zustand", "tbs_r      <= {tb_d, tbs_r[5:1]};", "tbs_r      <= {tbs_r[4:0], tb_d};"),
    ("rueck_ende", "if (ia_on_r && (ia_r == ta_r))", "if (ia_on_r && (ia_r == te_r))"),
    ("ausgabe_bereich", "if (ct_r <= te_r) begin", "if (ct_r < te_r) begin"),
    ("ausgabe_index", "ix_r <= km1_r;", "ix_r <= 6'd0;"),
    ("ausgabe_letzt", "tv_out_last  <= (ct_r == ta_r);", "tv_out_last  <= (ct_r == te_r);"),
    # Auftrag, Ablauf
    ("t0_rechnung", "wire [7:0]  jt0     = {1'b0, jk3[7:1]};", "wire [7:0]  jt0     = {2'b00, jk3[7:2]};"),
    ("schrittzahl", "wire [7:0]  jtl     = {tv_job_k[5:0], 2'b00} - 8'd1;",
     "wire [7:0]  jtl     = {tv_job_k[5:0], 2'b00} - 8'd2;"),
    ("ruhe", "localparam [1:0] RUHE  = 2'd3;", "localparam [1:0] RUHE  = 2'd0;"),
    ("ready_im_auftrag", "assign tv_job_ready = (st_r == S_IDLE) && (ruhe_r == 2'd0) && !rst;",
     "assign tv_job_ready = (st_r != S_ACS) && (ruhe_r == 2'd0) && !rst;"),
    ("busy_ende", "assign tv_busy      = (st_r != S_IDLE);", "assign tv_busy      = (st_r != S_IDLE) && (st_r != S_ENDE);"),
]


def anker_pruefen():
    """jeder Anker genau einmal in ng_tbv.v, Namen eindeutig → Liste der Mängel"""
    txt = open(TBV, encoding="utf-8").read()
    maengel = ["%s: Anker %d-mal" % (nm, txt.count(alt)) for nm, alt, _ in MUTANTEN if txt.count(alt) != 1]
    maengel += ["%s: Ersatz gleich dem Anker" % nm for nm, alt, neu in MUTANTEN if alt == neu]
    if len(set(nm for nm, _, _ in MUTANTEN)) != len(MUTANTEN):
        maengel.append("Namen nicht eindeutig")
    return maengel


def mutant_lauf(m, faelle):
    """eine Mutante bauen (-j 1) und den Lauf lat3 fahren → (Name, erkannt, Text)"""
    name, alt, neu = m
    txt = open(TBV, encoding="utf-8").read()
    if txt.count(alt) != 1:
        return name, False, "Anker %d-mal gefunden" % txt.count(alt)
    md = os.path.join(B, "mut", name)
    os.makedirs(md, exist_ok=True)
    q = os.path.join(md, "ng_tbv.v")
    open(q, "w", encoding="utf-8").write(txt.replace(alt, neu))
    exe, rc, sek = bau(os.path.join(md, "obj_dir"), os.path.join(md, "bau.log"), q, jobs=1)
    if exe is None:
        return name, True, "Bau scheitert (rc=%d)" % rc
    lname, modus, seed = LAEUFE[MUT_LAUF]
    rc, summe, _, d = lauf_einer(exe, md, lname, modus, seed, faelle)
    fz, wo = -1, ""
    if d is not None:
        v = vergleiche(faelle, d)
        fz = sum(e[1] for e in v.values())
        wo = ", ".join("%s %d" % (k, e[1]) for k, e in v.items() if e[1])
    erkannt = not summe.startswith("NG_TB_SIM PASS") or fz != 0
    shutil.rmtree(os.path.join(md, "obj_dir"), ignore_errors=True)
    for fn in (os.path.join(lname, "faelle.hex"), os.path.join(lname, "antw.hex"), os.path.join(lname, "aus.txt"),
               "ng_tbv.v"):
        try:                                            # neu erzeugbar (Anker und Ersatz in MUTANTEN): Platte sauber
            os.remove(os.path.join(md, fn))
        except OSError:
            pass
    return name, erkannt, "%s: %s, Vergleichsfehler %d%s (Bau %.0f s)" % (
        lname, "FAIL" if not summe.startswith("NG_TB_SIM PASS") else "PASS", fz, " (%s)" % wo if wo else "", sek)


def k7_mutanten(faelle, teil):
    maengel = anker_pruefen()
    merke("K7", "Mutanten-Anker: jeder genau einmal in ng_tbv.v (%d Mutanten)" % len(MUTANTEN), not maengel,
          "; ".join(maengel[:3]))
    h = (len(MUTANTEN) + 1) // 2
    liste = MUTANTEN[:h] if teil == 1 else MUTANTEN[h:]
    with concurrent.futures.ThreadPoolExecutor(MUT_JOBS) as ex:
        erg = list(ex.map(lambda m: mutant_lauf(m, faelle), liste))
    for name, erkannt, text in erg:
        merke("K7", "Mutante %s erkannt" % name, erkannt, text)


# ---------------------------------------------------------------------------------------------------- Bericht
def zustand_lies():
    try:
        return json.load(open(ZUSTAND))
    except (OSError, ValueError):
        return {}


def schreibe_ergebnis(z):
    teile = (("pruef", "all (K1–K6)", "datum"), ("pruef_mut1", "mutanten1 (K7)", "datum_mut1"),
             ("pruef_mut2", "mutanten2 (K7)", "datum_mut2"))
    pr = []
    for k, _, _ in teile:
        pr += z.get(k, [])
    n, f = len(pr), sum(1 for p in pr if not p[2])
    zeilen = ["ng/tb/tbv – Prüfstand ng_tbv (T3-Dekoder, C3.6) mit dem Auftraggeber-Nachbild tb_tbv.v (an Stelle von "
              "ng_sw_rx)",
              "Aufruf: %s" % AUFRUF,
              "Teile: " + ", ".join("%s %s" % (t_, z.get(d_, "nicht gelaufen")) for _, t_, d_ in teile),
              "Sollwerte: ng/sim/tbv_fest.py (E4 … E9) über den Vektorsatz (tbv_fest.py --vektoren, 36 Fälle) und "
              "Zusatzfälle; Schnittstelle und Zeitvorgabe nach ng/fpga/c3_naht.md §5.1, §5.2.",
              "", "Prüfpunkte"]
    for k, name, ok, wert in pr:
        zeilen.append("  %-4s %-70s %s  %s" % (k, name, "OK  " if ok else "FAIL", wert))
    zeilen += ["", "Läufe (Summenzeilen des Prüfstands)"]
    for name, s in z.get("laeufe", {}).items():
        zeilen.append("  %s: %s" % (name, s))
    zeilen += ["", "Fälle (Reihenfolge im Lauf)"] + ["  " + t for t in z.get("faelle", [])]
    zeilen += ["", "Abdeckung des Fallsatzes (aus den Sollwerten von tbv_fest)"]
    zeilen += ["  " + t for t in z.get("abdeckung", [])] or ["  nicht gelaufen"]
    zeilen += ["", "Zeiten (Takte bei 100 MHz, vom Takt der Annahme bis zum Takt mit tv_out_last)"]
    zeilen += ["  " + t for t in z.get("zeit", [])] or ["  nicht gelaufen"]
    zeilen += ["", "NG_TB_RESULT tbv %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)]
    open(ERGEBNIS, "w").write("\n".join(zeilen) + "\n")
    return zeilen[-1]


def aufraeumen():
    shutil.rmtree(VEKB, ignore_errors=True)
    for w, ds, fs in os.walk(B):
        for dn in list(ds):
            if dn == "obj_dir":
                shutil.rmtree(os.path.join(w, dn), ignore_errors=True)
        for fn in fs:
            pf = os.path.join(w, fn)
            if os.path.isfile(pf) and (os.path.getsize(pf) > 1 << 20 or fn.endswith(".vvp")):
                os.remove(pf)


# ---------------------------------------------------------------------------------------------------- Trockenlauf
def trocken():
    """Python-Seite ohne Verilator: Vektoren, Fälle, Dateien, Soll-Mitschrift, Vergleich, Verfälschungen, Anker"""
    import tempfile
    ok = True

    def melde(gut, text):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", text))
    td = tempfile.mkdtemp(prefix="tbv_trocken_")
    try:
        n = tv.schreibe_vektoren(os.path.join(td, "vek"))
        vek = lies_vek(os.path.join(td, "vek"))
        nv, abw, erst = nachrechnen(vek)
        melde(n == 36 and nv == 36 and abw == 0, "Vektorsatz geschrieben, gelesen und nachgerechnet: %d Fälle, %d abweichend %s"
              % (nv, abw, erst or ""))
        if os.path.isfile(os.path.join(VEK, "faelle.txt")):
            vb = lies_vek(VEK)
            nb, ab, eb = nachrechnen(vb)
            melde(nb == 36 and ab == 0 and [f["soft"] for f in vb] == [f["soft"] for f in vek],
                  "Vektorsatz ng/tb/tbv/vek = Modell und = frisch erzeugter Satz: %d Fälle, %d abweichend %s" % (nb, ab, eb or ""))
        faelle = faelle_bauen(vek)
        nf = lauf_dateien(os.path.join(td, "lauf"), faelle)
        zf = lies_hex(os.path.join(td, "lauf", "faelle.hex"))
        za = lies_hex(os.path.join(td, "lauf", "antw.hex"))
        melde(nf == len(faelle) and len(zf) == FW * nf and len(za) == 192 * nf and nf <= MAXF,
              "Eingabedateien: %d Fälle, %d Fallworte, %d Antworten" % (nf, len(zf), len(za)))
        # Antworttafel: BM aus den Antworten (wie das RTL sie bildet) = Soll-BM
        gut = True
        for i_f, f in enumerate(faelle):
            K = f["soll"]["K"]
            for k in range(K):
                sb = [za[192 * i_f + 64 * i + k] for i in range(3)]
                for lam in range(8):
                    c = ((lam >> 2) & 1, (lam >> 1) & 1, lam & 1)
                    bmv = sum((sb[i] & 15) for i in range(3) if c[i] != ((sb[i] >> 4) & 1))
                    gut &= bmv == f["soll"]["bm"][k][lam]
        melde(gut, "Antworttafel {z, m}[TBV_PERM[i·K + k]] ergibt die Soll-Zweigmetriken (E4) aller Fälle")
        abd, abd_ok = abdeckung(faelle)
        melde(abd_ok, "Abdeckung: %s" % "; ".join(abd[1:]))
        pfad = os.path.join(td, "aus.txt")
        soll_mitschrift(faelle, pfad)
        d = lies_aus(pfad)
        v = vergleiche(faelle, d)
        for k, _ in ARTEN:
            c, fz, wo = v[k]
            melde(c > 0 and fz == 0, "%-12s %5d Prüfungen, %d Fehler %s" % (k, c, fz, wo or ""))
        tafel = dauer_tafel(faelle, d)
        melde(tafel.get("SW", (0, 0))[1] <= 1400 and tafel.get("SB", (0, 0))[1] <= 2408 and tafel.get("RA", (0, 0))[1] <= 1328,
              "Taktrechnung des Moduls (Antwort nach 3 Takten): %s" % ", ".join(
                  "%s %d" % (a, tafel[a][1]) for a in ("SW", "SB", "RA") if a in tafel))
        zeilen = open(pfad).read().splitlines()

        def faelsche(kennung, feld, art, nr=0):
            zz = list(zeilen)
            treffer = 0
            for i, z in enumerate(zz):
                t = z.split()
                if t[0] == kennung and len(t) > feld:
                    if treffer == nr:
                        t[feld] = "%x" % (int(t[feld], 16) ^ 1)
                        zz[i] = " ".join(t)
                        break
                    treffer += 1
            open(pfad, "w").write("\n".join(zz) + "\n")
            w = vergleiche(faelle, lies_aus(pfad))
            return w[art][1] >= 1 and sum(e[1] for k, e in w.items() if k != art) == 0
        for kennung, feld, art in (("OUT", 4, "bits"), ("OUT", 5, "bits"), ("D", 4, "entscheidung"), ("PM", 7, "pm"),
                                   ("BM", 6, "bm"), ("BM", 11, "bm"), ("BEST", 3, "best"), ("BEST", 4, "best"),
                                   ("TS", 4, "rueck")):
            melde(faelsche(kennung, feld, art), "Verfälschung %s Feld %d erkannt als „%s“" % (kennung, feld, art))
        # Zeit, Abbruch, Folge von Hand
        zz = list(zeilen)
        for i, z in enumerate(zz):
            t = z.split()
            if t[0] == "END" and t[1] == "0":
                zz[i] = "END 0 0 %s 1401" % t[3]
        open(pfad, "w").write("\n".join(zz) + "\n")
        w = vergleiche(faelle, lies_aus(pfad))
        melde(w["zeit"][1] == 1, "Dauer 1 401 Takte für K = 36 als Fehler „zeit“ erkannt")
        # Abbruch nicht ausgelöst: keine ABB-Zeile, Versuch 0 fehlt, der vollständige Lauf ist Versuch 0
        nab = [i for i, f in enumerate(faelle) if f["flags"] & 2][0]
        zz = []
        for z in zeilen:
            t = z.split()
            if t[0] == "ABB" and int(t[1]) == nab:
                continue
            if t[0] not in ("ABB", "PROT", "WD") and int(t[1]) == nab:
                if t[2] == "0":
                    continue
                t[2] = "0"
                z = " ".join(t)
            zz.append(z)
        open(pfad, "w").write("\n".join(zz) + "\n")
        w = vergleiche(faelle, lies_aus(pfad))
        melde(w["abbruch"][1] == 1 and sum(e[1] for k, e in w.items() if k != "abbruch") == 0,
              "nicht ausgelöster Abbruch als Fehler „abbruch“ erkannt")
        nfo = [i for i, f in enumerate(faelle) if f["flags"] & 1][0]
        zz = []
        for z in zeilen:
            t = z.split()
            if t[0] == "JOB" and int(t[1]) == nfo:
                z = "JOB %d 0 %d" % (nfo, int(t[3]) + 5)
            zz.append(z)
        open(pfad, "w").write("\n".join(zz) + "\n")
        w = vergleiche(faelle, lies_aus(pfad))
        melde(w["folge"][1] >= 1, "Folgeauftrag 5 Takte zu spät als Fehler „folge“ erkannt")
        txt = open(TBV, encoding="utf-8").read()
        pl = portliste(txt)
        melde(pl == PORTS, "Portliste ng_tbv = C3-Naht §5.1 (%d Ports)" % len(pl))
        kon = rtl_konstanten(txt)
        melde(all(g for _, g in kon), "Konstanten in ng_tbv.v = tbv_fest %s" % ", ".join(nm for nm, g in kon if not g))
        maengel = anker_pruefen()
        melde(not maengel, "Mutanten-Anker: %d Mutanten, jeder Anker genau einmal %s" % (len(MUTANTEN), "; ".join(maengel[:4])))
        tbtxt = open(TB, encoding="utf-8").read()
        beob = ("u_dut.v1_r", "u_dut.ts1_r", "u_dut.g1_r", "u_dut.bml_w", "u_dut.bmg_w", "u_dut.v2_r", "u_dut.ts2_r",
                "u_dut.g2_r", "u_dut.nv_w", "u_dut.dwe", "u_dut.dwa", "u_dut.dwd", "u_dut.bss_r", "u_dut.bsv_r",
                "u_dut.q2v_r", "u_dut.ct_r", "u_dut.tbs_r")
        fehlt = [b for b in beob if b not in tbtxt or not re.search(r"\b%s\b" % re.escape(b.split(".")[1]), txt)]
        melde(not fehlt, "Beobachtungsnamen in tb_tbv.v und ng_tbv.v vorhanden %s" % fehlt)
        print("%d Fälle (%d aus dem Vektorsatz)" % (len(faelle), nv))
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
    jetzt = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    if "--mutanten" in sys.argv:
        teil = int(sys.argv[sys.argv.index("--mutanten") + 1])
        faelle, _ = k3_faelle()
        del pruef[:]
        k7_mutanten(faelle, teil)
        z["pruef_mut%d" % teil] = list(pruef)
        z["datum_mut%d" % teil] = jetzt
    else:
        k1_lint()
        k2_konstanten()
        faelle, abd = k3_faelle()
        exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
        merke("K4", "Verilator-Bau tb_tbv", exe is not None, "rc=%d, %.0f s" % (rc, sek))
        laeufe, zeit = {}, []
        if exe:
            erg = k5_laeufe(exe, faelle)
            laeufe = {k: v[0] for k, v in erg.items()}
            zeit = k6_zeit(erg, faelle)
        z.update(datum=jetzt, pruef=list(pruef), laeufe=laeufe, zeit=zeit, abdeckung=abd,
                 faelle=["%3d %-26s %s K %2d %s" % (f["n"], f["name"][:26], f["art"], f["soll"]["K"],
                                                    ("Abbruch (Takt %d%s)" % (f["takt"], ", Anforderung" if f["flags"] & 4 else ""))
                                                    if f["flags"] & 2 else ("Folgeauftrag" if f["flags"] & 1 else
                                                                            "Pause %d" % f["pause"])) for f in faelle])
    json.dump(z, open(ZUSTAND, "w"), indent=1)
    zeile = schreibe_ergebnis(z)
    aufraeumen()
    print(zeile)
    return 0 if " PASS " in zeile else 1


if __name__ == "__main__":
    sys.exit(main())
