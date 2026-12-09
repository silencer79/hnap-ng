#!/usr/bin/env python3
"""sync_messung.py – Messprogramm zur Synchronisation von HNAP-NG mit Freilauf (Meilenstein C3, Arbeitspaket C3.2):
Anteil der Rahmen mit Akquisition und ihre Lage gegen Es/N0, Fehlakquisition im RA-Fenster ohne Burst, daraus die
Vorgaben NG_SYNC.halt und NG_SYNC.fenster und der Anteil verlorener Rahmen mit Freilauf; Ausgabe
ng/sim/ergebnis/sync.txt (Zwischenergebnisse je Teil in ng/sim/ergebnis/sync_teil_<X>.json).

Der Detektor ist das vorhandene Festkommamodell von hnap_sync, fpga/model/hnap_fxp/sync.py (über rx_frontend.Frontend
mit Ringpuffer, Fensterlader, FFT und CORDIC – importiert, nicht nachgebaut); der Ablauf (Suchfenster, Annahme,
Freilauf, Verlust, Wiederfinden, RA mit rach_timing) ist ng/sim/sync_ablauf.py, die Rechenvorschrift von ng_slotctl.

Aufrufe (aus ng/sim, immer mit OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1):
  python3 sync_messung.py --schnell [--teile …] [--aus DATEI]    Funktionsprobe mit wenigen Rahmen, ein Prozess, unter
                                                                60 s (alle Teile zusammen 11 … 13 s gemessen);
                                                                schreibt nur mit --aus Dateien; KEINE Messung
  python3 sync_messung.py [--prozesse N] [--teile ABCDEFGRST] [--halt N] [--fenster N] [--thr DET SYNC]
                          [--thr_frei DET SYNC] [--aus DATEI]
                                                                voller Lauf (alle Teile oder die genannten)
  python3 sync_messung.py --auswertung [--aus DATEI] [--vergleich DATEI …]
                                                                nur die Ergebnisdatei aus den vorhandenen Teildateien;
                                                                --vergleich stellt weitere Ergebnissätze (andere
                                                                Schwellen) am Schluss gegenüber
  Voller Lauf auf dem Rechner der Bauspur in der Slice (CLAUDE.md), ganz oder Teil für Teil:
    cd <HNAP_ROOT>/ng/sim && OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 \\
    systemd-run --user --scope --quiet --collect --slice=hnap.slice -- python3 sync_messung.py --prozesse 4 --teile A
  --prozesse 1 … 4 (Vorgabe 4). --halt/--fenster: Einstellung des geschlossenen Ablaufs (Vorgabe 16/4 = Rücksetzwert
  NG_SYNC). --thr: Schwellen THR_DET und THR_SYNC als Vielfache von E für alle Teile außer S (Vorgabe: Bestand,
  22,4/19,2) – für den Folgelauf, wenn Teil S einen anderen Schwellensatz nahelegt; dann mit eigenem --aus, z. B.
  --thr 16,0 12,8 --teile ABCDEFG --aus ergebnis/sync_thr.txt. --thr_frei (C3.2 zweiter Teil): eigene Schwellen nur
  für die freie Suche des UE (Zustand 1) und für Teil G, --thr gilt dann für Neusuche und RA-Fenster – so misst das
  Programm die Umschaltung von SYNC_THR durch die Software (hoch ohne, tief mit Synchronisation); ohne --thr_frei
  gilt --thr überall. Jeder Teil schreibt nach seinem Ende <aus ohne
  .txt>_teil_<X>.json und danach die Ergebnisdatei neu aus allen vorhandenen Teildateien – ein abgebrochener Lauf
  verliert nur den laufenden Teil. Fester Zufallsstartwert je Folge: crc32("sync_c3|Teil|Bedingung|Es/N0|Folge"), die
  Teilergebnisse werden in Auftragsfolge zusammengeführt – das Ergebnis hängt nicht von der Zahl der Prozesse ab.

Laufzeit (eigene Zeitmessung vom 2026-11-29 auf diesem Rechner, ein Kern, je 300 Rahmen bzw. 1 500 Fenster bzw. 16
  Rahmen; im Kopf der Ergebnisdatei steht die gemessene Zeit je Teil): eine Auswertung von sync.py (Fenster laden, FFT,
  Metrik) 0,30 ms; ein Rahmen am UE (Ausschnitt, Kanal, Suchfenster mit 17 SEEK-Auswertungen und der Folge S0a/S0b/S1,
  Ablauf, Nachspiel) 5,8 ms bei +6 dB bis 11,7 ms bei −6 dB (dort laufen freie Suche und Suchfenster beide), gerechnet
  mit 8 ms; ein RA-Fenster ohne Burst 5,0 ms; ein ganzer Rahmen freie Suche 151 ms (ZEIT_MS). Ein zweiter Lauf derselben
  Probe war schneller (4,9 … 10,1 ms, 4,2 ms, 135 ms) – der Rechner war nicht frei, die Schätzung nimmt den langsameren.
  CPU-Sekunden je Teil (Schätzung = ZEIT_MS × EINHEITEN): A, B, C, D, E je 68 000 Rahmen = 544 s; F 96 000 Fenster =
  480 s; G 1 920 Rahmen = 290 s; R 18 000 Fenster = 90 s; S 54 000 Rahmen + 72 000 Fenster = 792 s; T 36 000 Rahmen =
  288 s. Zusammen rund 4 660 CPU-s = 78 min auf einem Kern, mit 4 Prozessen rund 20 bis 25 min; der größte Teil (S)
  rund 200 bis 250 s, jeder andere unter 150 s. Speicher: 51 MB je Prozess gemessen (größter Stapel 35 088 Abtastwerte).
  Gemessen im vollen Lauf am 2026-11-29 (C3.2 zweiter Teil, 4 Prozesse in der Slice, je Teil ein Befehl): A–E je 111 …
  119 s, F 106 s, G 68 s, R 15 s, S 178 s, T 73 s, zusammen 1 012 s; mit --thr gleich schnell; mit --thr_frei A–E je
  187 … 196 s (zweite Aufzeichnung für das Nachspiel); höchstens 47 MB je Lauf (größte residente Menge laut time -v).

Änderungen im zweiten Teil von C3.2 (2026-11-29, nach dem ersten vollen Lauf): (1) halt_wahl wählt halt = 31 nicht mehr
  (vorher stand „halt_vorgabe=31“ da, weil 31 ohne Drift nie verliert – Entscheidung: E8 macht 31 unbrauchbar als
  Vorgabe). (2) schwellen() bildet die Rücksetzkodes 32 113 / 23 593 wie das PL auf die Modellkonstanten ab
  (ng_core.v:614-615; vorher isqrt, 9 bzw. 0 LSB daneben – betraf keinen gefahrenen Lauf). (3) neu --thr_frei, die Wahl
  „nur Ablage 0“ im Schluss und --vergleich (Entscheidung: der Empfang nach der LO-Nachstimmung ist der Dauerzustand des
  UE, ± 700 Hz gelten nur bis dahin; beide Zahlen stehen in der Ergebnisdatei).

==================================================================================================== Bedingungen
  Signal   DL der BS nach symtab_ng4 um die Sync-Folge: Ausschnitt DL-SF0/44 … 63 und DL-SF1/0 … 3 (24 Symbole): 44 … 47
           Datensymbole (QPSK, 40 Zellen + 4 Piloten), 48 leer, 49 Referenz des Systemblocks (steuer.REF auf den 22
           geraden Trägern), 50 … 58 Blocksymbole (QPSK), 59 … 61 S0A/S0B/S1 (hnap_fxp.tx.PREAMBLE_I16, wie
           hnap_ofdm_tx sie sendet), 62/63 leer, SF1/0 … 3 SE0, SE1, SREF, SE2. Volle Symbole und Präambeln haben
           dieselbe mittlere Abtastleistung (steuer.SKAL bzw. TX_SCALE = AUSSTEUERUNG = 8196; Präambeln 0,97 … 0,98
           davon, eigene Rechnung). Ohne Sendefilter G33 und ohne Empfangsfilter.
  Kanal    Zufallsphase je Rahmen; Ablage cfo (Hz) als Drehung; „Strecke“ = periodische Verstärkung steuer.SCHWUND
           (ng/tb/m2/m2_system.py:25-27) mit 30 bzw. 90 Hz, Phase je Folge zufällig und über die Rahmen der Folge
           stetig (ein Rahmen ist 4,08 bzw. 12,24 Perioden lang – ein Schwundloch trifft die Sync-Folge deshalb
           mehrere Rahmen in Folge); Rauschen mit Es/N0 je Datenzelle wie steuer.kanal: Varianz je Abtastwert
           10^(−Es/N0/10)·64/44 bei Signalleistung 1. Eingang des Empfängers: Summe auf den Effektivwert PEGEL
           (s16-Einheiten) gebracht und auf 12 bit gerundet (I12 << 4).
  Detektor hnap_fxp.sync.Sync mit den Schwellen des Bestands (THR_DET 22,4, THR_SYNC 19,2; Teil S und --thr: andere,
           gebildet wie im PL aus dem Registerkode Schwelle²·64, hnap_core.v:22). Suchfenster wie ng_slotctl es an
           hnap_sync gibt (sync_ablauf): UE-Neusuche erste SEEK-Auswertung bei b48, Grenze b48 + 1087; BS b48 + 63 …
           b48 + 1087; freie Suche im 64er-Raster ohne Grenze.
  Offener Kreis   Die Tabelle „Detektor im Suchfenster“ misst jeden Rahmen mit dem Suchfenster an der wahren Lage
           (b48 des UE = Beginn von DL-SF0/48 im Signal), unabhängig davon, ob der Ablauf gerade synchron ist.
  Lage a   Akzeptanzindex s gegen den richtigen (letzter Abtastwert des S1-Symbols): a = s − s_richtig; a > 0 heißt,
           die Epoche liegt später als das Signal. „fern“: |a| > 8.
  Geschlossener Kreis   sync_ablauf.Ablauf (nur48): die Suchfenster liegen dort, wo das Modell sie nach seinen eigenen
           Epochenbefehlen legt. Meldung der Akquisition MELDEVERZUG Abtastwerte nach dem Akzeptanzindex (Betrieb:
           939 … 2 674 Takte bei 390,6 Takten je Abtastwert, Naht §11 Y5), die Epoche wirkt einen Abtastwert später.
           Freie Suche (Zustand 1) nur über den Ausschnitt des Rahmens; die Fehlakquisition im Rest des Rahmens misst
           Teil G für sich. Liegt das Suchfenster des Modells nicht im Ausschnitt („Fenster neben der Folge“, nur nach
           einem Fang an falscher Stelle), gilt es als Fenster ohne Akquisition.
  Verloren Rahmen (ab dem ersten Fang der Folge), nach dessen Sync-Fenster das UE nicht synchron ist oder die Epoche
           mehr als LAGE_GUT = 2 Abtastwerte neben der wahren liegt (das FFT-Fenster der Schlitze liegt 2 Abtastwerte
           in der Schutzzeit von 4, schlitz_fest.RUECK: bis ± 2 fällt kein Nachbarsymbol ins Fenster).
  Nachspiel  Für andere halt/fenster als die des geschlossenen Laufs rechnet das Ablaufmodell die im offenen Kreis
           aufgezeichneten Akquisitionen (Lage a je Rahmen oder keine) noch einmal durch. Näherung: die Lage a hängt
           nicht davon ab, um wie viele Abtastwerte das Suchfenster verschoben ist, und die freie Suche findet die
           Folge genau dann, wenn das Suchfenster sie fände. Für halt/fenster des Laufs steht daneben der geschlossene
           Lauf selbst.

==================================================================================================== Teile
  A  Rauschkanal, Ablage 0: Es/N0 −6 … +10 dB in 1-dB-Schritten, je Punkt 8 Folgen zu 500 Rahmen.
  B  Rauschkanal, Ablage +700 und −700 Hz: je Punkt und Vorzeichen 4 Folgen zu 500 Rahmen.
  C  Strecke 30 Hz, Ablage 0: wie A.                D  Strecke 90 Hz, Ablage 0: wie A.
  E  Strecke 30 und 90 Hz mit Ablage ±700 Hz: je Punkt, Strecke und Vorzeichen 2 Folgen zu 500 Rahmen.
  F  RA-Fenster der BS ohne Burst (nur Rauschen): 96 000 Fenster; Fehlakquisition, davon mit Auftrag Form 3
     (rach_timing −16 … +64), SEEK-Detektionen, S1-Reihen ohne Akquisition.
  G  Freie Suche (Zustand 1) über einen ganzen DL-Rahmen von SF1/0 bis zur Sync-Folge des nächsten Rahmens (516
     Symbole, voll belegt bzw. leer = nur Referenzen, Piloten, Sync-Folge): richtig gefunden, Fehlakquisition davor.
  R  RA-Fenster mit Burst (S0A, S0B, S1, Referenz, 4 Blocksymbole; rach_timing 0 … 35 zufällig): Anteil mit Auftrag
     Form 3 und Fehler von rach_timing gegen Es/N0 (−6 … +10 dB in 2-dB-Schritten, Rauschkanal, Ablage 0).
  S  SYNC_THR: Schwellen 19,2/16,0, 16,0/12,8 und 12,8/9,6 statt 22,4/19,2 – Rauschkanal −6 … +2 dB (je Punkt 4
     Folgen zu 500 Rahmen) und je 24 000 RA-Fenster ohne Burst.
  T  Drift des Abtasttakts 1,64 ppm (Naht §3.3) und 20 ppm, Rauschkanal, −6 … +10 dB in 2-dB-Schritten.
  Schluss: je halt der Liste der höchste Anteil verlorener Rahmen über A–E bei allen Es/N0 ab −2 dB (dem Gitterpunkt
  unter der Schwelle von AL3, −1,6 dB) und das kleinste halt unter 1 %; dasselbe je fenster; Regel für fenster
  (kleinstes w, das 99,9 % der nahen Akquisitionen ab −2 dB enthält, plus 1 für Sprung und Drift); je Schwellensatz
  aus Teil S das kleinste halt im Rauschkanal; dieselbe Wahl nur über die Bedingungen mit Ablage 0 (A, C, D: Empfang
  nach der LO-Nachstimmung des UE; ± 700 Hz in B und E steht für den Kaltstart). halt = 31 ist nie die Wahl (E8: kein
  Verlust durch Freilauf – ein falscher erster Fang würde nie verlassen). Mit --vergleich folgt eine Gegenüberstellung
  mehrerer Schwellensätze. Letzte Zeile: „SYNC_MESSUNG ERREICHT|VERFEHLT|UNVOLLSTAENDIG … verloren_max_ablage0=…
  halt_vorgabe_ablage0=…“ – ERREICHT heißt: der geschlossene Lauf mit dem halt/fenster des Laufs bleibt in A–E ab −2 dB
  unter 1 %.
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../.."))
import json
import math
import os
import sys
import time
import zlib

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
FPGA_MODEL = os.path.normpath(os.path.join(HIER, "..", "..", "fpga", "model"))
for _p in (HIER, FPGA_MODEL):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import numpy as np                                # noqa: E402

import steuer as st                               # noqa: E402  (Raster, Referenzfolge, Piloten, Schwund der Strecke)
import sync_ablauf as sa                          # noqa: E402  (Rechenvorschrift von ng_slotctl)
from hnap_fxp import rx_frontend as fx_fe         # noqa: E402  (Festkommamodelle des Bestands, nur gelesen)
from hnap_fxp import sync as fx_sync              # noqa: E402
from hnap_fxp import tx as fx_tx                  # noqa: E402

AUS_VORGABE = os.path.join(HIER, "ergebnis", "sync.txt")
FS = float(st.FS)
SYM = sa.SYM
RAHMEN = sa.RAHMEN
LIM = sa.LIM_ABSTAND
ES_GITTER = tuple(float(x) for x in range(-6, 11))
ES_GROB = tuple(float(x) for x in range(-6, 11, 2))
AL3_SCHWELLE = -1.6                               # Naht §13 N14 (S): AL3 in Klasse K0
ES_ZIEL = -2.0                                    # Gitterpunkt unter der Schwelle von AL3
ZIEL = 0.01
PEGEL = 1500.0                                    # Effektivwert von Signal + Rauschen am Eingang (s16-Einheiten)
MELDEVERZUG = 5                                   # Abtastwerte vom Akzeptanzindex bis zur Meldung (Betrieb)
A_NAH = 8                                         # |a| ≤ 8 gilt als „an der Sync-Folge“
LAGE_GUT = 2                                      # Epoche bis ±2 neben der wahren: kein Nachbarsymbol im FFT-Fenster
HALT_LISTE = (0, 1, 2, 4, 8, 12, 16, 24, 31)
FENSTER_LISTE = (1, 2, 3, 4, 6, 8)
N_FOLGE = 500                                     # Rahmen je Folge
N_FOLGE_SCHNELL = 30
VOR = 4                                           # Symbole des Ausschnitts vor (sf 0, sym 48)
TEILE = "ABCDEFGRST"
THR_SATZ = ((19.2, 16.0), (16.0, 12.8), (12.8, 9.6))          # Teil S: (THR_DET, THR_SYNC) als Vielfache von E
LISTEN_ANHAENGEN = ("rt_liste", "falsch_sym")     # Listen der Zählwerte, die beim Zusammenführen wachsen
# Zeiten je Einheit in ms (eigene Messung, ein Kern; Kopf „Laufzeit“) und Einheiten je Teil → Schätzung der Rechenzeit
ZEIT_MS = {"ue": 8.0, "ra": 5.0, "frei": 151.0}
EINHEITEN = {"A": ("ue", 68000), "B": ("ue", 68000), "C": ("ue", 68000), "D": ("ue", 68000), "E": ("ue", 68000),
             "F": ("ra", 96000), "G": ("frei", 1920), "R": ("ra", 18000), "S": ("ue", 54000, "ra", 72000),
             "T": ("ue", 36000)}

# ---------------------------------------------------------------------------------------------------- Sendesignal
BIN_D = st.BIN[st.DATEN_I]
BIN_P = st.BIN[st.PILOT_I]
PRAE = {k: np.array([complex(i, q) for i, q in fx_tx.PREAMBLE_I16[k]]) / float(fx_tx.TX_SCALE) for k in ("S0a", "S0b", "S1")}


def _zeit(X):
    """Raster (P, 64) → Zeitsignal (P, 68) mit Schutzzeit, mittlere Abtastleistung 1 je vollem Symbol"""
    x = np.fft.ifft(X, axis=1) * st.SKAL
    return np.concatenate([x[:, -st.CP:], x], axis=1)


def _ref_zeit():
    X = np.zeros((1, st.NFFT), dtype=np.complex128)
    X[0, st.BIN[st.GERADE_I]] = st.REF
    return _zeit(X)[0]


REF_ZEIT = _ref_zeit()


def sf_plan(sf0):
    """Belegung eines DL-Unterrahmens nach symtab_ng4 (Naht §2.1) → 64 Einträge: None (leer), ("ref",), ("dat",
    Pilotzeile), ("pra", Name)"""
    p = [None] * 64
    for s, z in ((0, 0), (1, 1), (3, 2)):         # SE0, SE1, SE2: Pilotzeile = Nummer des SE
        p[s] = ("dat", z)
    p[2] = ("ref",)
    for s0 in (4, 19, 34, 49):
        p[s0] = ("ref",)
        for n in range(13):
            p[s0 + 1 + n] = ("dat", n)
    if sf0:                                       # Systemblock 49 … 58, Sync-Folge 59 … 61, 62 leer
        for s in range(59, 63):
            p[s] = None
        p[59], p[60], p[61] = ("pra", "S0a"), ("pra", "S0b"), ("pra", "S1")
    return p


PLAN_SF0, PLAN_SF = sf_plan(True), sf_plan(False)
PLAN_AUSSCHNITT = PLAN_SF0[sa.SUCH_SYM - VOR:] + PLAN_SF[:4]    # DL-SF0/44 … 63, DL-SF1/0 … 3
N_AUSSCHNITT = len(PLAN_AUSSCHNITT) * SYM         # 24 Symbole = 1 632 Abtastwerte
PLAN_FREI = PLAN_SF * 7 + PLAN_SF0 + PLAN_SF[:4]  # SF1 … SF7, SF0 des nächsten Rahmens, 4 Symbole (Teil G)
PLAN_BURST = [("pra", "S0a"), ("pra", "S0b"), ("pra", "S1"), ("ref",)] + [("dat", n) for n in range(4)]


def symbole(rng, plan, voll=True):
    """Belegungsliste → Zeitsignal (len·68,) komplex; voll = False: Datensymbole tragen nur ihre Piloten"""
    x = np.zeros((len(plan), SYM), dtype=np.complex128)
    idx = [i for i, e in enumerate(plan) if e is not None and e[0] == "dat"]
    if idx:
        X = np.zeros((len(idx), st.NFFT), dtype=np.complex128)
        if voll:
            X[:, BIN_D] = st.qpsk(rng.integers(0, 2, (len(idx), 2 * st.ND)))
        X[:, BIN_P] = st.PIL[[plan[i][1] % st.PIL.shape[0] for i in idx]]
        x[idx] = _zeit(X)
    for i, e in enumerate(plan):
        if e is None:
            continue
        if e[0] == "ref":
            x[i] = REF_ZEIT
        elif e[0] == "pra":
            x[i] = PRAE[e[1]]
    return x.reshape(-1)


def kanal(x, rng, es_db, cfo_hz=0.0, schwund_hz=0.0, t0=0, p0=0.0):
    """Sendestrom x (Abtastnummern t0 …) → Liste (i, q) s16 am Eingang des Empfängers. es_db = None: nur Rauschen."""
    L = len(x)
    if es_db is None:
        r = np.zeros(L, dtype=np.complex128)
        sig2, p_sig = 1.0, 0.0
    else:
        sig2, p_sig = 10.0 ** (-es_db / 10.0) * st.NFFT / float(st.NT), 1.0
        r = x * np.exp(2j * np.pi * rng.random())
        t = t0 + np.arange(L, dtype=np.float64)
        if cfo_hz:
            r = r * np.exp(2j * np.pi * cfo_hz / FS * t)
        if schwund_hz:
            a1, am1, pm1, am2, pm2 = st.SCHWUND
            p = 2 * np.pi * schwund_hz / FS * t + p0
            g = 1 + a1 * np.exp(1j * p) + am1 * np.exp(1j * (pm1 - p)) + am2 * np.exp(1j * (pm2 - 2 * p))
            r = r * (g / math.sqrt(1 + a1 * a1 + am1 * am1 + am2 * am2))
    r = r + math.sqrt(sig2 / 2.0) * (rng.standard_normal(L) + 1j * rng.standard_normal(L))
    k = PEGEL / (16.0 * math.sqrt(p_sig + sig2))
    re = np.clip(np.rint(r.real * k), -2048, 2047).astype(np.int64) * 16
    im = np.clip(np.rint(r.imag * k), -2048, 2047).astype(np.int64) * 16
    return list(zip(re.tolist(), im.tolist()))


# ---------------------------------------------------------------------------------------------------- Detektor
def thr_code(thr):
    """(det, sync) als Vielfache von E → Registerkodes s0_thr2, s1_thr2 = Schwelle² · 64 (ng_regs.yaml:497-503)"""
    return int(round(thr[0] * thr[0] * 64)), int(round(thr[1] * thr[1] * 64))


def schwellen(thr):
    """(det, sync) → Schwellenworte u21.16, wie das PL sie aus SYNC_THR bildet: floor(sqrt(Kode · 2^26))
    (fpga_ng/rtl/hnap_core.v:22, 410); None = Konstanten des Modells (Rücksetzwert 0x5C297D71)"""
    if thr is None:
        return fx_sync.THR_DET, fx_sync.THR_SYNC
    cd, cs = thr_code(thr)
    # die Rücksetzcodes 32 113 / 23 593 bildet das PL je Feld auf die Konstanten des Modells ab (ng/rtl/ng_core.v:614-615)
    return (fx_sync.THR_DET if cd == 32113 else math.isqrt(cd << 26)), (fx_sync.THR_SYNC if cs == 23593 else
                                                                         math.isqrt(cs << 26))


def thr_name(thr):
    if thr is None:
        return "22,4/19,2"
    cd, cs = thr_code(thr)
    return "%s/%s (SYNC_THR 0x%04X%04X)" % (kz(thr[0], 1), kz(thr[1], 1), cs, cd)


class Detektor:
    """hnap_sync als Festkommamodell (hnap_fxp.sync.Sync am Ringpuffer von rx_frontend.Frontend)"""

    def __init__(self, thr=None):
        td, ts = schwellen(thr)
        self.fe = fx_fe.Frontend(td, ts)

    def suche(self, smp, t0, start_n, lim_n):
        """smp: Abtastwerte (i, q) ab der Nummer t0. Suche wie nach sy_start: erste SEEK-Auswertung beim Index start_n
        (Fenster start_n − 63 … start_n), danach wie sync.py; Auswertungen nur bis lim_n (None: bis zum Ende von smp).
        → (s oder None, Frequenzwort, E0, SEEK-Detektionen, S1-Reihen ohne Akquisition, Index der letzten Auswertung)"""
        fe = self.fe
        sy = fe.sync
        sy.reset()
        sy.timer = fx_sync.NFFT - 1               # der nächste step() wertet aus (hnap_sync: start_n)
        ende = t0 + len(smp) - 1
        if lim_n is not None and lim_n < ende:
            ende = lim_n
        assert start_n - 63 >= t0
        for n in range(start_n - 63, start_n):
            i, q = smp[n - t0]
            fe.write(n, i, q)
        n_det = n_s1 = 0
        n_letzt = start_n
        for n in range(start_n, ende + 1):
            i, q = smp[n - t0]
            fe.write(n, i, q)
            ev = sy.step(n)
            if ev is None:
                continue
            n_letzt = n
            art = ev["ev"]
            if art == "detect":
                n_det += 1
            elif art == "s1":
                if ev["acq"]:
                    return n, sy.acq["dtheta"] & sa.M32, sy.e0, n_det, n_s1, n
                n_s1 += ev["reset"]
        return None, 0, sy.e0, n_det, n_s1, n_letzt


# ---------------------------------------------------------------------------------------------------- Ablauf je Rahmen
def _freie_starts(m, st_frei):
    for ev in m.ereignisse:
        if ev[0] == "start" and ev[3] == 0:
            st_frei[0] = ev[2]
    del m.ereignisse[:]


def ablauf_rahmen(m, st_frei, t0, t_ende, suche):
    """führt das Ablaufmodell m durch das Sync-Fenster eines Rahmens, dessen Ausschnitt die Abtastwerte t0 … t_ende
    umfasst. suche(start_n, lim_n) → (s | None, Frequenzwort, E0, Index der letzten Auswertung). st_frei: [Startindex
    der freien Suche]. → (art, s): art "fenster" (Neusuche im Ausschnitt), "frei" (freie Suche), "neben" (Suchfenster
    des Modells liegt nicht im Ausschnitt), "nichts"."""
    art, s_aus = "nichts", None
    for _ in range(3):
        if m.z == sa.Z_SUCHE:
            n0 = st_frei[0]
            if n0 < t0 + 63:
                n0 += 64 * (-(-(t0 + 63 - n0) // 64))
            if n0 > t_ende:
                break
            s, cfo, e0, _ = suche(n0, None)
            art = "frei"
            if s is not None:
                m.lauf(s + MELDEVERZUG)
                m.akq(s, cfo, e0)
                s_aus = s
            break
        m.lauf(t_ende, halt_bei=("start",))
        if m.z != sa.Z_NEUSUCHE:
            break
        b48 = m.b48
        if b48 - 63 < t0 or b48 + LIM > t_ende:
            art = "neben"
            m.lauf(b48 + 1040)
            m.ende()
            _freie_starts(m, st_frei)
            if b48 - 63 < t0:
                continue
            break
        s, cfo, e0, n_letzt = suche(b48, b48 + LIM)
        art = "fenster"
        if s is not None:
            m.lauf(s + MELDEVERZUG)
            m.akq(s, cfo, e0)
            s_aus = s
        else:
            m.lauf(n_letzt + MELDEVERZUG)
            m.ende()
        break
    _freie_starts(m, st_frei)
    return art, s_aus


def lage_fehler(m, b48_wahr):
    """Epoche des Modells minus wahre Epoche in Abtastwerten (−RAHMEN/2 … RAHMEN/2)"""
    r = (b48_wahr + sa.SOLL_ABSTAND + m.zb.e_reg) % RAHMEN
    return (sa.EPOCHE_LAGE - r + RAHMEN // 2) % RAHMEN - RAHMEN // 2


class Bilanz:
    """Zustand des Ablaufs nach jedem Rahmen einer Folge → Zählwerte. verloren = nsync + daneben + fern."""

    def __init__(self, m):
        self.m = m
        self.gefangen = False
        self.z = dict(gewertet=0, nsync=0, daneben=0, fern=0, einfang_rahmen=0, einfang_folgen=0, max_luecke=0, lage={},
                      luecke={})
        self.luecke = 0
        self.akq_alt = 0

    def rahmen(self, b48_wahr):
        m, z = self.m, self.z
        if not self.gefangen:
            if m.n_akq == 0:
                z["einfang_rahmen"] += 1
                return
            self.gefangen = True
            z["einfang_folgen"] += 1
            self.akq_alt = m.n_akq
            return                                # der Rahmen des ersten Fangs zählt noch nicht
        z["gewertet"] += 1
        if not m.synced:
            z["nsync"] += 1
        else:
            d = lage_fehler(m, b48_wahr)
            if abs(d) > A_NAH:
                z["fern"] += 1
            else:
                z["lage"][str(d)] = z["lage"].get(str(d), 0) + 1
                if abs(d) > LAGE_GUT:
                    z["daneben"] += 1
        if m.n_akq != self.akq_alt:
            self.akq_alt = m.n_akq
            self._luecke_zu()
        else:
            self.luecke += 1

    def _luecke_zu(self):
        if self.luecke:
            k = str(self.luecke)
            self.z["luecke"][k] = self.z["luecke"].get(k, 0) + 1
            self.z["max_luecke"] = max(self.z["max_luecke"], self.luecke)
        self.luecke = 0

    def schluss(self):
        self._luecke_zu()
        m, z = self.m, self.z
        z.update(verworfen=m.cnt[sa.C_ABGEL], freilauf=m.cnt[sa.C_FREI], verluste=m.cnt[sa.C_VERLUST])
        return z


def nachspiel(a_liste, b48_liste, halt, fenster, a_frei_liste=None):
    """Ablaufmodell mit den aufgezeichneten Akquisitionen (Lage a gegen die Wahrheit oder None) → [gewertet, verloren,
    Verluste, verworfen, nicht synchron]. a_frei_liste: Aufzeichnung mit den Schwellen der freien Suche (--thr_frei),
    gilt für die Suche ohne Grenze (Zustand 1); None = dieselbe wie a_liste."""
    m = sa.Ablauf(rolle="ue", halt=halt, fenster=fenster, nur48=True)
    m.lauf(0)
    st_frei = [0]
    _freie_starts(m, st_frei)
    bil = Bilanz(m)
    if a_frei_liste is None:
        a_frei_liste = a_liste
    for a, a_f, b48 in zip(a_liste, a_frei_liste, b48_liste):

        def suche(start_n, lim_n, a=a, a_f=a_f, b48=b48):
            a_x = a if lim_n is not None else a_f
            s_w = None if a_x is None else b48 + 951 + a_x
            if s_w is None or s_w < start_n or (lim_n is not None and s_w > lim_n):
                return None, 0, 0, (b48 + 1024 if lim_n is not None else start_n)
            return s_w, 0, 0, s_w

        ablauf_rahmen(m, st_frei, b48 - VOR * SYM, b48 - VOR * SYM + N_AUSSCHNITT - 1, suche)
        bil.rahmen(b48)
    z = bil.schluss()
    return [z["gewertet"], z["nsync"] + z["daneben"] + z["fern"], z["verluste"], z["verworfen"], z["nsync"]]


# ---------------------------------------------------------------------------------------------------- Aufträge
def _saat(*teile):
    return zlib.crc32(("sync_c3|" + "|".join(str(t) for t in teile)).encode())


def _schluessel(teil, bed, es):
    return "%s|%s|%s" % (teil, bed, "ohne" if es is None else "%+.1f" % es)


def job_ue(a):
    """eine Folge von Rahmen am UE → {Schlüssel: Zählwerte}: Detektor im Suchfenster an der wahren Lage (offener
    Kreis, jeder Rahmen), Ablauf im geschlossenen Kreis, Nachspiel für die anderen halt/fenster"""
    teil, bed, es, folge, n, par = a
    rng = np.random.default_rng(_saat(teil, bed, es, folge))
    det = Detektor(par.get("thr"))
    det_frei = det if par.get("thr_frei") is None else Detektor(par["thr_frei"])     # Zustand 1 (--thr_frei)
    m = sa.Ablauf(rolle="ue", halt=par["halt"], fenster=par["fenster"], nur48=True)
    m.lauf(0)
    st_frei = [0]
    _freie_starts(m, st_frei)
    bil = Bilanz(m)
    cfo_hz, schwund_hz, drift = par.get("cfo", 0.0), par.get("schwund", 0.0), par.get("drift_ppm", 0.0)
    p0 = 2 * np.pi * rng.random()
    b48_0 = 100000 + int(rng.integers(0, RAHMEN))
    z = dict(rahmen=n, fenster=0, akq=0, a_fern=0, hist_a={}, n_det=0, n_s1fehl=0, cfo_n=0, cfo_sum=0.0, cfo_q=0.0,
             k_fenster=0, k_akq=0, frei_suchen=0, frei_richtig=0, frei_falsch=0, neben=0)
    a_liste, b48_liste, a_frei_liste = [], [], []
    for f in range(n):
        b48 = b48_0 + f * RAHMEN + int(math.floor(f * RAHMEN * drift * 1e-6 + 0.5))
        t0 = b48 - VOR * SYM
        smp = kanal(symbole(rng, PLAN_AUSSCHNITT), rng, es, cfo_hz, schwund_hz, t0, p0)
        mess = []

        def suche(start_n, lim_n, smp=smp, t0=t0, mess=mess):
            erg = (det_frei if lim_n is None else det).suche(smp, t0, start_n, lim_n)
            mess.append((start_n, lim_n) + erg)
            return erg[0], erg[1], erg[2], erg[5]

        # ---- geschlossener Kreis: Suchfenster dort, wo das Ablaufmodell es hinlegt
        art, s = ablauf_rahmen(m, st_frei, t0, t0 + N_AUSSCHNITT - 1, suche)
        if art == "fenster":
            z["k_fenster"] += 1
            z["k_akq"] += s is not None
        elif art == "frei":
            z["frei_suchen"] += 1
            if s is not None:
                z["frei_richtig" if abs(s - (b48 + 951)) <= A_NAH else "frei_falsch"] += 1
        elif art == "neben":
            z["neben"] += 1
        bil.rahmen(b48)
        # ---- offener Kreis: Suchfenster an der wahren Lage (dasselbe Ergebnis, wenn das Modell dort gesucht hat)
        if art == "fenster" and mess[0][0] == b48 and mess[0][1] is not None:
            erg = mess[0][2:]
        else:
            erg = det.suche(smp, t0, b48, b48 + LIM)
        if det_frei is not det:                   # Aufzeichnung für das Nachspiel der freien Suche
            s_f = det_frei.suche(smp, t0, b48, b48 + LIM)[0]
            a_frei_liste.append(None if s_f is None else s_f - (b48 + 951))
        z["fenster"] += 1
        z["n_det"] += erg[3]
        z["n_s1fehl"] += erg[4]
        a_wert = None if erg[0] is None else erg[0] - (b48 + 951)
        if a_wert is not None:
            z["akq"] += 1
            if abs(a_wert) > A_NAH:
                z["a_fern"] += 1
            else:
                z["hist_a"][str(a_wert)] = z["hist_a"].get(str(a_wert), 0) + 1
                fehl = sa.s32(erg[1]) / 4294967296.0 * FS - cfo_hz
                z["cfo_n"] += 1
                z["cfo_sum"] += fehl
                z["cfo_q"] += fehl * fehl
        a_liste.append(a_wert)
        b48_liste.append(b48)
    z["ablauf"] = bil.schluss()
    z["nachspiel"] = {}
    af = a_frei_liste if det_frei is not det else None
    for h in HALT_LISTE:
        z["nachspiel"]["%d,%d" % (h, par["fenster"])] = nachspiel(a_liste, b48_liste, h, par["fenster"], af)
    for w in FENSTER_LISTE:
        k = "%d,%d" % (par["halt"], w)
        if k not in z["nachspiel"]:
            z["nachspiel"][k] = nachspiel(a_liste, b48_liste, par["halt"], w, af)
    return {_schluessel(teil, bed, es): z}


def job_ra(a):
    """RA-Fenster der BS: ohne Burst (es = None) oder mit Burst bei zufälligem rach_timing 0 … 35"""
    teil, bed, es, folge, n, par = a
    rng = np.random.default_rng(_saat(teil, bed, es, folge))
    det = Detektor(par.get("thr"))
    m = sa.Ablauf(rolle="bs", nur48=True)
    burst_plan = PLAN_BURST
    z = dict(fenster=n, akq=0, auftrag=0, n_det=0, n_s1fehl=0, hist_rt={}, rt_fern=0, rt_liste=[])
    for _ in range(n):
        m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
        b48 = m.b48
        del m.ereignisse[:]
        if es is None:
            tau = None
            smp = kanal(np.zeros(16 * SYM), rng, None)
        else:
            tau = int(rng.integers(0, 36))
            x = np.zeros(16 * SYM, dtype=np.complex128)
            x[2 * SYM + tau:2 * SYM + tau + len(burst_plan) * SYM] = symbole(rng, burst_plan)
            smp = kanal(x, rng, es, par.get("cfo", 0.0), 0.0, b48, 0.0)
        s, cfo, e0, n_det, n_s1, n_letzt = det.suche(smp, b48, b48 + sa.BS_START, b48 + LIM)
        z["n_det"] += n_det
        z["n_s1fehl"] += n_s1
        if s is None:
            m.lauf(n_letzt + MELDEVERZUG)
            m.ende()
        else:
            n_ra = m.n_ra
            m.lauf(s + MELDEVERZUG)
            m.akq(s, cfo, e0)
            rt = s - b48 - sa.RT_OFF
            z["akq"] += 1
            z["auftrag"] += m.n_ra - n_ra
            if tau is None:
                z["rt_liste"].append(rt)
            elif abs(rt - tau) > A_NAH:
                z["rt_fern"] += 1
            else:
                z["hist_rt"][str(rt - tau)] = z["hist_rt"].get(str(rt - tau), 0) + 1
        del m.ereignisse[:]
    return {_schluessel(teil, bed, es): z}


def job_frei(a):
    """freie Suche über einen ganzen Rahmen DL-Signal bis zur Sync-Folge (Teil G)"""
    teil, bed, es, folge, n, par = a
    rng = np.random.default_rng(_saat(teil, bed, es, folge))
    det = Detektor(par.get("thr"))
    s_richtig = (7 * 64 + sa.SUCH_SYM) * SYM + 951
    z = dict(rahmen=n, richtig=0, falsch=0, keine=0, n_det=0, n_s1fehl=0, hist_a={}, falsch_sym=[])
    for _ in range(n):
        smp = kanal(symbole(rng, PLAN_FREI, par.get("voll", True)), rng, es, 0.0, 0.0, 0, 0.0)
        s, _, _, n_det, n_s1, _ = det.suche(smp, 0, 63 + int(rng.integers(0, 64)), None)
        z["n_det"] += n_det
        z["n_s1fehl"] += n_s1
        if s is None:
            z["keine"] += 1
        elif abs(s - s_richtig) <= A_NAH:
            z["richtig"] += 1
            z["hist_a"][str(s - s_richtig)] = z["hist_a"].get(str(s - s_richtig), 0) + 1
        else:
            z["falsch"] += 1
            z["falsch_sym"].append(s // SYM)
    return {_schluessel(teil, bed, es): z}


JOBS = {"ue": job_ue, "ra": job_ra, "frei": job_frei}


def _lauf(a):
    return JOBS[a[0]](a[1])


def plane(teil, schnell, halt, fenster, thr=None, thr_frei=None):
    """Aufträge eines Teils → [(Art, (teil, Bedingung, Es/N0, Folge, Zahl, Parameter))]; thr: Schwellen für alle Teile
    außer S (None = Bestand); thr_frei: Schwellen der freien Suche (Zustand 1 in A–E und T, Teil G; None = thr)"""
    nf = N_FOLGE_SCHNELL if schnell else N_FOLGE
    gitter = (-4.0, 0.0, 6.0) if schnell else ES_GITTER
    grob = (-2.0, 6.0) if schnell else ES_GROB
    grund = dict(halt=halt, fenster=fenster, thr=thr, thr_frei=thr_frei)
    thr_g = thr if thr_frei is None else thr_frei
    jobs = []

    def ue(bed, es_liste, folgen, **par):
        p = dict(grund)
        p.update(par)
        for es in es_liste:
            for k in range(1 if schnell else folgen):
                jobs.append(("ue", (teil, bed, es, k, nf, p)))

    def ra(bed, es_liste, fenster_n, je=1000, **par):
        je = 60 if schnell else je
        p = dict(thr=thr)
        p.update(par)
        for es in es_liste:
            for k in range(1 if schnell else fenster_n // je):
                jobs.append(("ra", (teil, bed, es, k, je, p)))

    if teil == "A":
        ue("Rauschkanal, Ablage 0", gitter, 8)
    elif teil == "B":
        for cfo in (700.0, -700.0):
            ue("Rauschkanal, Ablage %+d Hz" % cfo, gitter, 4, cfo=cfo)
    elif teil in "CD":
        hz = 30.0 if teil == "C" else 90.0
        ue("Strecke %d Hz, Ablage 0" % hz, gitter, 8, schwund=hz)
    elif teil == "E":
        for hz in (30.0, 90.0):
            for cfo in (700.0, -700.0):
                ue("Strecke %d Hz, Ablage %+d Hz" % (hz, cfo), gitter, 2, schwund=hz, cfo=cfo)
    elif teil == "F":
        ra("RA-Fenster ohne Burst", (None,), 96000)
    elif teil == "G":
        je = 4 if schnell else 40
        for bed, voll, es_liste in (("voll belegt", True, (-6.0, -3.0, 0.0, 3.0, 6.0, 10.0)), ("leer", False, (0.0, 10.0))):
            for es in ((0.0,) if schnell else es_liste):
                for k in range(1 if schnell else 6):
                    jobs.append(("frei", (teil, bed, es, k, je, dict(voll=voll, thr=thr_g))))
    elif teil == "R":
        ra("RA-Fenster mit Burst, Rauschkanal, Ablage 0", grob, 2000, je=500)
    elif teil == "S":
        for satz in THR_SATZ:
            ue("Rauschkanal, Ablage 0, Schwellen %s" % thr_name(satz), (-4.0, 0.0) if schnell else ES_GITTER[:9], 4, thr=satz,
               thr_frei=None)
            ra("RA-Fenster ohne Burst, Schwellen %s" % thr_name(satz), (None,), 24000, thr=satz)
    elif teil == "T":
        for ppm in (1.64, 20.0):
            ue("Rauschkanal, Ablage 0, Drift %s ppm" % kz(ppm, 2), grob, 4, drift_ppm=ppm)
    else:
        raise SystemExit("unbekannter Teil %r (möglich: %s)" % (teil, TEILE))
    return jobs


def mische(ziel, quelle):
    """Zählwerte zusammenführen: Zahlen addieren, max_* als Maximum, Listen elementweise addieren (LISTEN_ANHAENGEN:
    anhängen), Unterverzeichnisse ebenso"""
    for k, v in quelle.items():
        if isinstance(v, dict):
            mische(ziel.setdefault(k, {}), v)
        elif isinstance(v, list):
            if k not in ziel:
                ziel[k] = list(v)
            elif k in LISTEN_ANHAENGEN:
                ziel[k].extend(v)
            else:
                ziel[k] = [x + y for x, y in zip(ziel[k], v)]
        elif k.startswith("max_"):
            ziel[k] = max(ziel.get(k, 0), v)
        else:
            ziel[k] = ziel.get(k, 0) + v
    return ziel


# ---------------------------------------------------------------------------------------------------- Auswertung
def kz(x, n=2):
    """Zahl mit Komma und echtem Minuszeichen"""
    return ("%.*f" % (n, x)).replace(".", ",").replace("-", "−")


def pz(k, n, stellen=2):
    """Anteil k/n in Prozent; bei k = 0 die obere 95-%-Schranke 3/n"""
    if n <= 0:
        return "–"
    if k == 0:
        return "<" + kz(300.0 / n, stellen)
    return kz(100.0 * k / n, stellen)


def _hist(h, von, bis):
    return [h.get(str(i), 0) for i in range(von, bis + 1)]


def _es_schluessel(daten, teil, bed):
    aus = []
    for k in daten:
        t, b, e = k.split("|")
        if t == teil and b == bed:
            aus.append((-99.0 if e == "ohne" else float(e), k))
    return sorted(aus)


def _bedingungen(daten, teil):
    aus = []
    for k in daten:
        t, b, _ = k.split("|")
        if t == teil and b not in aus:
            aus.append(b)
    return aus


def _anteil(v):
    """Nachspielwert [gewertet, verloren, …] → Anteil verlorener Rahmen; ohne gewerteten Rahmen (nie gefangen) 1"""
    return v[1] / float(v[0]) if v[0] else 1.0


def _name(k):
    t, b, e = k.split("|")
    return "Teil %s, %s, %s" % (t, b, "ohne Signal" if e == "ohne" else "%s dB" % kz(float(e), 0))


def tabelle_ue(w, daten, teil, bed, halt, fenster):
    zeilen = _es_schluessel(daten, teil, bed)
    if not zeilen or "ablauf" not in daten[zeilen[0][1]]:
        return
    w("")
    w("Teil %s  %s – Detektor im Suchfenster der Neusuche an der wahren Lage (Anteile in %% der Fenster; a = Lage der "
      "Akquisition)" % (teil, bed))
    w("  Es/N0  Fenster  mit Akq.   a = 0  |a|≤1  |a|≤2  |a|≤4    fern |   a: −4    −3    −2    −1     0    +1    +2    +3"
      "    +4 | CFO-Fehler Hz Mittel/σ | DET, S1FEHL je Fenster")
    for es, k in zeilen:
        d = daten[k]
        n = d["fenster"]
        h = d["hist_a"]
        innen = lambda g: sum(_hist(h, -g, g))
        cn = d["cfo_n"]
        mw = d["cfo_sum"] / cn if cn else 0.0
        sg = math.sqrt(max(d["cfo_q"] / cn - mw * mw, 0.0)) if cn else 0.0
        w("  %5s  %7d  %7s  %6s %6s %6s %6s  %6s | %s | %9s / %-8s | %s, %s" % (
            kz(es, 0), n, pz(d["akq"], n, 1), pz(innen(0), n, 1), pz(innen(1), n, 1), pz(innen(2), n, 1),
            pz(innen(4), n, 1), pz(d["a_fern"], n, 2),
            " ".join("%5s" % (kz(100.0 * x / n, 1) if n else "–") for x in _hist(h, -4, 4)),
            kz(mw, 1) if cn else "–", kz(sg, 1) if cn else "–", kz(d["n_det"] / float(n), 3) if n else "–",
            kz(d["n_s1fehl"] / float(n), 4) if n else "–"))
    w("  Ablauf im geschlossenen Kreis mit halt = %d, fenster = %d (gewertet ab dem ersten Fang der Folge; verloren = nicht "
      "synchron oder Epoche mehr als %d neben der wahren):" % (halt, fenster, LAGE_GUT))
    w("  Es/N0  gewertet  verloren %  nicht synchron  Epoche 3 … 8 daneben  Epoche fern  Verluste  verworfen  Freilauf  "
      "längste Lücke | Epoche: −2    −1     0    +1    +2 (%) | Einfang (Rahmen)  freie Suchen richtig/falsch/alle  "
      "Fenster neben der Folge")
    for es, k in zeilen:
        d = daten[k]
        b = d["ablauf"]
        g = b["gewertet"]
        w("  %5s  %8d  %10s  %14d  %20d  %11d  %8d  %9d  %8d  %13d | %s | %16s  %30s  %d" % (
            kz(es, 0), g, pz(b["nsync"] + b["daneben"] + b["fern"], g), b["nsync"], b["daneben"], b["fern"], b["verluste"],
            b["verworfen"], b["freilauf"], b["max_luecke"],
            "        " + " ".join("%5s" % (kz(100.0 * x / g, 1) if g else "–") for x in _hist(b["lage"], -2, 2)) + "    ",
            kz(b["einfang_rahmen"] / float(b["einfang_folgen"]), 1) if b["einfang_folgen"] else "nie",
            "%d/%d/%d" % (d["frei_richtig"], d["frei_falsch"], d["frei_suchen"]), d["neben"]))
    w("  Nachspiel: verlorene Rahmen in %% je halt (fenster = %d):" % fenster)
    w("  Es/N0 " + "".join("%9s" % ("halt %d" % h) for h in HALT_LISTE))
    for es, k in zeilen:
        ns = daten[k]["nachspiel"]
        w("  %5s " % kz(es, 0) + "".join("%9s" % pz(ns["%d,%d" % (h, fenster)][1], ns["%d,%d" % (h, fenster)][0])
                                         for h in HALT_LISTE))
    w("  Nachspiel: verlorene Rahmen in %% / verworfene Akquisitionen je fenster (halt = %d):" % halt)
    w("  Es/N0 " + "".join("%16s" % ("fenster %d" % f) for f in FENSTER_LISTE))
    for es, k in zeilen:
        ns = daten[k]["nachspiel"]
        w("  %5s " % kz(es, 0) + "".join("%16s" % ("%s / %d" % (pz(ns["%d,%d" % (halt, f)][1], ns["%d,%d" % (halt, f)][0]),
                                                                ns["%d,%d" % (halt, f)][3])) for f in FENSTER_LISTE))


def tabelle_ra(w, daten, teil, bed):
    zeilen = _es_schluessel(daten, teil, bed)
    if not zeilen or "auftrag" not in daten[zeilen[0][1]]:
        return
    w("")
    w("Teil %s  %s" % (teil, bed))
    for es, k in zeilen:
        d = daten[k]
        n = d["fenster"]
        if es < -90:
            w("  %d Fenster: %d Fehlakquisitionen (%s %% je Fenster, je Stunde %s bei einem Fenster je 136 ms), davon %d mit "
              "Auftrag Form 3; SEEK-Detektionen %s je Fenster, S1-Reihen ohne Akquisition %s je Fenster; rach_timing "
              "der Fehlakquisitionen: %s" % (
                  n, d["akq"], pz(d["akq"], n, 4),
                  ("<" if d["akq"] == 0 else "") + kz(max(d["akq"], 3) / float(n) * 3600.0 / 0.136, 1),
                  d["auftrag"], kz(d["n_det"] / float(n), 4), kz(d["n_s1fehl"] / float(n), 5),
                  " ".join(str(x) for x in sorted(d["rt_liste"])[:40]) or "–"))
        else:
            h = d["hist_rt"]
            if zeilen[0][0] == es:
                w("  Es/N0  Fenster  mit Akq. %  Auftrag Form 3 %  Fehler 0 %  |Fehler|≤1 %  |Fehler|≤2 %  fern %  |  Fehler von "
                  "rach_timing: −3 −2 −1 0 +1 +2 +3 (%)")
            innen = lambda g: sum(_hist(h, -g, g))
            w("  %5s  %7d  %10s  %16s  %10s  %12s  %12s  %6s  |  %s" % (
                kz(es, 0), n, pz(d["akq"], n, 1), pz(d["auftrag"], n, 1), pz(innen(0), n, 1), pz(innen(1), n, 1),
                pz(innen(2), n, 1), pz(d["rt_fern"], n, 2), " ".join("%5s" % kz(100.0 * x / n, 1) for x in _hist(h, -3, 3))))


def tabelle_frei(w, daten, teil, bed):
    zeilen = _es_schluessel(daten, teil, bed)
    if not zeilen or "richtig" not in daten[zeilen[0][1]]:
        return
    w("")
    w("Teil %s  Freie Suche über einen ganzen Rahmen (SF1/0 bis zur Sync-Folge), DL %s" % (teil, bed))
    w("  Es/N0  Rahmen  richtig %  Fehlakquisition davor %  keine %  SEEK-Detektionen je Rahmen  S1-Reihen ohne Akq. je Rahmen"
      "  Symbol der Fehlakquisitionen (ab SF1/0)")
    for es, k in zeilen:
        d = daten[k]
        n = d["rahmen"]
        w("  %5s  %6d  %9s  %22s  %7s  %26s  %29s  %s" % (
            kz(es, 0), n, pz(d["richtig"], n, 1), pz(d["falsch"], n, 1), pz(d["keine"], n, 1), kz(d["n_det"] / float(n), 2),
            kz(d["n_s1fehl"] / float(n), 3), " ".join(str(x) for x in sorted(d["falsch_sym"])[:30]) or "–"))


def halt_wahl(w, ziel, fenster):
    """Tabelle „höchster Anteil verlorener Rahmen je halt“ über die Schlüssel ziel → kleinstes halt unter ZIEL | None.
    halt = 31 (FREI_MAX) ist nicht wählbar: dort gibt es keinen Verlust durch Freilauf (sync_ablauf E8), ohne Drift
    bleibt die Epoche damit immer „richtig“ – und ein falscher erster Fang wird nie verlassen."""
    wahl = None
    for h in HALT_LISTE:
        schlimm = max(((_anteil(d["nachspiel"]["%d,%d" % (h, fenster)]), k) for k, d in ziel), key=lambda x: x[0])
        w("    halt %2d: %s %%  (bei %s)%s" % (h, kz(100.0 * schlimm[0], 3), _name(schlimm[1]),
                                          "  – kein Verlust durch Freilauf (E8), nicht wählbar" if h >= sa.FREI_MAX else ""))
        if wahl is None and schlimm[0] < ZIEL and h < sa.FREI_MAX:
            wahl = h
    return wahl


def schluss(w, daten, halt, fenster):
    """Vorgaben aus den Teilen A–E (und je Schwellensatz aus Teil S); → Schlusszeile"""
    ue = [(k, d) for k, d in daten.items() if k[0] in "ABCDE" and "ablauf" in d]
    ziel = [(k, d) for k, d in ue if float(k.split("|")[2]) >= ES_ZIEL]
    w("")
    w("Schluss  Vorgaben aus den Teilen A–E, gewertet ab Es/N0 = %s dB (Schwelle von AL3: %s dB; Ziel: unter %s %% verlorene "
      "Rahmen)" % (kz(ES_ZIEL, 0), kz(AL3_SCHWELLE, 1), kz(100 * ZIEL, 0)))
    if not ziel:
        w("  keine Daten der Teile A–E – keine Aussage")
        return "SYNC_MESSUNG UNVOLLSTAENDIG keine Daten der Teile A-E"
    fehlend = [t for t in "ABCDE" if not any(k[0] == t for k, _ in ziel)]
    w("  höchster Anteil verlorener Rahmen über alle Bedingungen und Es/N0 ≥ %s dB, je halt (Nachspiel, fenster = %d):" % (
        kz(ES_ZIEL, 0), fenster))
    wahl = halt_wahl(w, ziel, fenster)
    w("  desgleichen je fenster (Nachspiel, halt = %d):" % halt)
    for f in FENSTER_LISTE:
        schlimm = max(((_anteil(d["nachspiel"]["%d,%d" % (halt, f)]), k) for k, d in ziel), key=lambda x: x[0])
        w("    fenster %d: %s %%  (bei %s)" % (f, kz(100.0 * schlimm[0], 3), _name(schlimm[1])))
    ges = {}
    for _, d in ziel:
        mische(ges, {"h": d["hist_a"]})
    nah = sum(ges.get("h", {}).values())
    w_fen = None
    for g in range(0, A_NAH + 1):
        if nah and sum(_hist(ges["h"], -g, g)) >= 0.999 * nah:
            w_fen = g
            break
    geschl = max(((_anteil([d["ablauf"]["gewertet"], d["ablauf"]["nsync"] + d["ablauf"]["daneben"] + d["ablauf"]["fern"]]), k)
                  for k, d in ziel), key=lambda x: x[0])
    w("  geschlossener Lauf mit halt = %d, fenster = %d: höchster Anteil verlorener Rahmen %s %% (bei %s)" % (
        halt, fenster, kz(100.0 * geschl[0], 3), _name(geschl[1])))
    if w_fen is not None:
        w("  Lage: %d nahe Akquisitionen ab %s dB, 99,9 %% davon mit |a| ≤ %d → Regel fenster = %d (+ 1 für Sprung und Drift)" % (
            nah, kz(ES_ZIEL, 0), w_fen, w_fen + 1))
    if wahl is None:
        w("  KEIN halt der Liste unter 31 hält den Anteil verlorener Rahmen unter %s %% – SYNC_THR prüfen (Teil S)" % kz(
            100 * ZIEL, 0))
    else:
        w("  kleinstes halt der Liste mit weniger als %s %% verlorenen Rahmen: %d (Freilauf über halt Rahmen verschiebt die "
          "Epoche bei 1,64 ppm um %s Abtastwerte, Naht §3.3)" % (kz(100 * ZIEL, 0), wahl, kz(wahl * RAHMEN * 1.64e-6, 2)))
    # nur Ablage 0 (A, C, D): so empfängt das UE nach der LO-Nachstimmung (hnap_ng --lo-correct, LP2 (f)); die Teile mit
    # ± 700 Hz (B, E) stehen für den Kaltstart vor der Nachstimmung
    null = [(k, d) for k, d in ziel if k.split("|")[1].endswith("Ablage 0")]
    geschl0, wahl0 = None, None
    if null and len(null) < len(ziel):
        w("  nur Ablage 0 (Teile A, C, D – Empfang nach der LO-Nachstimmung des UE; B und E mit ± 700 Hz = Kaltstart), je "
          "halt (Nachspiel, fenster = %d):" % fenster)
        wahl0 = halt_wahl(w, null, fenster)
        geschl0 = max(((_anteil([d["ablauf"]["gewertet"], d["ablauf"]["nsync"] + d["ablauf"]["daneben"]
                                 + d["ablauf"]["fern"]]), k) for k, d in null), key=lambda x: x[0])
        w("  geschlossener Lauf mit halt = %d, fenster = %d, nur Ablage 0: höchster Anteil verlorener Rahmen %s %% (bei %s); "
          "kleinstes halt der Liste unter %s %%: %s" % (halt, fenster, kz(100.0 * geschl0[0], 3), _name(geschl0[1]),
                                                       kz(100 * ZIEL, 0), "keins" if wahl0 is None else wahl0))
    rausch = [(k, d) for k, d in ziel if k[0] == "A"]
    if rausch:
        w("  Rauschkanal (unabhängige Rahmen), Rechnung p^(halt + 1) mit p = Anteil der Fenster ohne Akquisition mit |a| ≤ "
          "%d, halt = %d:" % (fenster, halt))
        for k, d in sorted(rausch, key=lambda x: float(x[0].split("|")[2])):
            p = 1.0 - sum(_hist(d["hist_a"], -fenster, fenster)) / float(max(d["fenster"], 1))
            pv = p ** (halt + 1)
            w("    %s dB: p = %s → Verlust je Rahmen %.1e%s" % (
                kz(float(k.split("|")[2]), 0), kz(p, 4), pv,
                " = einer in %s Stunden" % kz(0.136 / pv / 3600.0, 1) if pv > 1e-30 else ""))
    folge = None
    for satz in THR_SATZ:                         # vom höchsten zum niedrigsten Schwellensatz
        bed = "Rauschkanal, Ablage 0, Schwellen %s" % thr_name(satz)
        zs = [(k, daten[k]) for es, k in _es_schluessel(daten, "S", bed) if es >= ES_ZIEL and "ablauf" in daten[k]]
        if zs:
            w("  Teil S, %s – höchster Anteil verlorener Rahmen ab %s dB je halt (nur Rauschkanal):" % (bed, kz(ES_ZIEL, 0)))
            ws = halt_wahl(w, zs, fenster)
            w("    → %s" % ("kein halt der Liste reicht" if ws is None else "kleinstes halt %d" % ws))
            if ws is not None and ws <= halt and folge is None:
                folge = satz
    if folge is not None and (wahl is None or wahl > halt):
        w("  Folgelauf mit dem höchsten Schwellensatz aus Teil S, der im Rauschkanal mit halt ≤ %d auskommt (dazu die "
          "Fehlakquisitionen dieses Satzes in den Teilen S, F und G ansehen):" % halt)
        w("    python3 sync_messung.py --prozesse 4 --thr %s %s --teile ABCDEFG --aus ergebnis/sync_thr.txt" % (
            kz(folge[0], 1), kz(folge[1], 1)))
    if fehlend:
        w("  es fehlen die Teile %s – die Vorgabe gilt nur für die gemessenen Bedingungen" % " ".join(fehlend))
    stand = "UNVOLLSTAENDIG" if fehlend else ("ERREICHT" if geschl[0] < ZIEL else "VERFEHLT")
    return ("SYNC_MESSUNG %s halt_lauf=%d fenster_lauf=%d verloren_max=%.5f halt_vorgabe=%s fenster_regel=%s "
            "verloren_max_ablage0=%s halt_vorgabe_ablage0=%s" % (
                stand, halt, fenster, geschl[0], "keins" if wahl is None else wahl, "–" if w_fen is None else w_fen + 1,
                "–" if geschl0 is None else "%.5f" % geschl0[0], "–" if geschl0 is None else ("keins" if wahl0 is None
                                                                                            else wahl0)))


def auswertung(teile, aus=None, vergleich=None):
    """teile: {X: Inhalt der Teildatei} → Text der Ergebnisdatei; vergleich: weitere Ergebnisdateien (--vergleich), deren
    Teildateien in einer Gegenüberstellung am Schluss erscheinen"""
    z = []
    w = z.append
    w("sync_messung.py – Synchronisation mit Freilauf (HNAP-NG C3.2); Detektor fpga/model/hnap_fxp/sync.py, Ablauf "
      "ng/sim/sync_ablauf.py. Bedingungen und Teile im Kopf des Programms.")
    daten = {}
    halt = fenster = None
    for x in TEILE:
        if x not in teile:
            continue
        t = teile[x]
        w("Teil %s: %s, %d Aufträge, %.0f s mit %d Prozess(en) (CPU-Schätzung vorab %.0f s), halt = %d, fenster = %d, "
          "Schwellen %s%s%s" % (x, t["datum"], t["auftraege"], t["zeit"], t["prozesse"], zeit_schaetzung(x), t["halt"],
                                t["fenster"], "je Satz" if x == "S" else thr_name(t.get("thr") and tuple(t["thr"])),
                                "" if x in "FRS" or not t.get("thr_frei") else
                                ", freie Suche (Zustand 1%s) %s" % (", Teil G" if x == "G" else "",
                                                                     thr_name(tuple(t["thr_frei"]))),
                                ", SCHNELLLAUF – keine Messung" if t["schnell"] else ""))
        daten.update(t["daten"])
        if halt is None:
            halt, fenster = t["halt"], t["fenster"]
        elif (halt, fenster) != (t["halt"], t["fenster"]):
            w("  ACHTUNG: Teil %s lief mit anderem halt/fenster als die Teile davor" % x)
    fehlen = [x for x in TEILE if x not in teile]
    if fehlen:
        w("Es fehlen die Teile: %s" % " ".join(fehlen))
    if halt is None:
        w("keine Teildateien")
        return "\n".join(z) + "\n"
    for x in "ABCDEST":
        for bed in _bedingungen(daten, x):
            tabelle_ue(w, daten, x, bed, halt, fenster)
    for x in "FRS":
        for bed in _bedingungen(daten, x):
            tabelle_ra(w, daten, x, bed)
    for bed in _bedingungen(daten, "G"):
        tabelle_frei(w, daten, "G", bed)
    zeile = schluss(w, daten, halt, fenster)
    if vergleich:
        vergleich_text(w, [(AUS_VORGABE if aus is None else aus, teile)] + [(p, lies_teile(p)) for p in vergleich])
    if any(t["schnell"] for t in teile.values()):
        zeile = zeile.replace("SYNC_MESSUNG ", "SYNC_MESSUNG SCHNELLLAUF ", 1)
    w(zeile)
    return "\n".join(z) + "\n"


def _satz_name(teile):
    """Schwellen eines Ergebnissatzes (aus Teil A, sonst dem ersten Teil) als Text"""
    t = teile.get("A") or next(iter(teile.values()))
    s = thr_name(t.get("thr") and tuple(t["thr"]))
    if t.get("thr_frei"):
        s += ", freie Suche (Zustand 1) und Teil G %s" % thr_name(tuple(t["thr_frei"]))
    else:
        s += " überall"
    return s


def _verloren_geschl(d):
    b = d["ablauf"]
    return b["nsync"] + b["daneben"] + b["fern"], b["gewertet"]


def vergleich_text(w, saetze):
    """saetze: [(Ergebnisdatei, {Teil: Inhalt})] – der erste ist der dieser Datei. Gegenüberstellung der Schwellensätze:
    geschlossener Lauf je Bedingung und Es/N0, höchster Anteil ab ES_ZIEL, kleinstes halt, freie Suche (G), RA (F, R)."""
    saetze = [(p, t) for p, t in saetze if t]
    if len(saetze) < 2:
        return
    w("")
    w("Vergleich der Schwellensätze (python3 sync_messung.py --auswertung --vergleich %s; je Satz eigene Teildateien, "
      "dieselben Zufallsfolgen):" % " ".join(os.path.relpath(p, HIER) for p, _ in saetze[1:]))
    namen = []
    for i, (p, t) in enumerate(saetze):
        namen.append("S%d" % (i + 1))
        w("  S%d = %s  (%s)" % (i + 1, _satz_name(t), os.path.relpath(p, HIER)))
    daten = []
    for _, t in saetze:
        d = {}
        for x in TEILE:
            if x in t:
                d.update(t[x]["daten"])
        daten.append(d)
    t0 = saetze[0][1].get("A") or next(iter(saetze[0][1].values()))
    halt, fenster = t0["halt"], t0["fenster"]
    es_liste = [e for e in ES_GITTER if e >= -4.0]
    w("  Verlorene Rahmen in %% im geschlossenen Kreis (halt = %d, fenster = %d; verloren = nicht synchron oder Epoche mehr "
      "als %d neben der wahren):" % (halt, fenster, LAGE_GUT))
    w("  %-36s %-3s" % ("Bedingung", "") + "".join("%7s" % ("%s dB" % kz(e, 0)) for e in es_liste))
    for x in "ABCDE":
        for bed in _bedingungen(daten[0], x):
            for i, d in enumerate(daten):
                zeile = []
                for e in es_liste:
                    k = _schluessel(x, bed, e)
                    if k in d and "ablauf" in d[k]:
                        v, g = _verloren_geschl(d[k])
                        zeile.append("%7s" % (pz(v, g, 2) if g else "–"))
                    else:
                        zeile.append("%7s" % "")
                w("  %-36s %-3s" % (("%s %s" % (x, bed)) if i == 0 else "", namen[i]) + "".join(zeile))
    w("  Zusammenfassung je Satz (ab %s dB; „Ablage 0“ = Teile A, C, D, Empfang nach der LO-Nachstimmung; ± 700 Hz = "
      "Kaltstart):" % kz(ES_ZIEL, 0))
    for i, d in enumerate(daten):
        ue = [(k, v) for k, v in d.items() if k[0] in "ABCDE" and "ablauf" in v and float(k.split("|")[2]) >= ES_ZIEL]
        if not ue:
            continue
        null = [(k, v) for k, v in ue if k.split("|")[1].endswith("Ablage 0")]
        teile_txt = []
        for titel, menge in (("A–E", ue), ("Ablage 0", null)):
            if not menge:
                continue
            gs = max(((lambda vg: vg[0] / float(vg[1]) if vg[1] else 1.0)(_verloren_geschl(v)), k) for k, v in menge)
            hmin = None
            for h in HALT_LISTE:
                if h >= sa.FREI_MAX:
                    continue
                if max(_anteil(v["nachspiel"]["%d,%d" % (h, fenster)]) for _, v in menge) < ZIEL:
                    hmin = h
                    break
            teile_txt.append("%s: geschlossen höchstens %s %% (%s), kleinstes halt unter %s %% im Nachspiel %s" % (
                titel, kz(100.0 * gs[0], 3), _name(gs[1]), kz(100 * ZIEL, 0), "keins" if hmin is None else hmin))
        w("    %s  %s" % (namen[i], "; ".join(teile_txt)))
        g = [(es, d[k]) for es, k in _es_schluessel(d, "G", "voll belegt")]
        if g:
            w("        G freie Suche über einen voll belegten DL-Rahmen, Fehlakquisition vor der Sync-Folge: %s" % ", ".join(
                "%s dB %d/%d" % (kz(es, 0), v["falsch"], v["rahmen"]) for es, v in g))
        f = [d[k] for es, k in _es_schluessel(d, "F", "RA-Fenster ohne Burst")]
        if f:
            w("        F RA-Fenster ohne Burst: %d Fehlakquisitionen in %d Fenstern, davon %d mit Auftrag Form 3" % (
                f[0]["akq"], f[0]["fenster"], f[0]["auftrag"]))
        r = [(es, d[k]) for es, k in _es_schluessel(d, "R", "RA-Fenster mit Burst, Rauschkanal, Ablage 0")]
        if r:
            w("        R RA-Fenster mit Burst, Auftrag Form 3: %s" % ", ".join(
                "%s dB %s %%" % (kz(es, 0), pz(v["auftrag"], v["fenster"], 1)) for es, v in r if -4.0 <= es <= 4.0))
        fehlt = [x for x, v in (("G", g), ("F", f), ("R", r)) if not v]
        if fehlt:
            w("        (Teile %s in diesem Satz nicht gefahren – G hängt nur an den Schwellen der freien Suche, F und R nur an "
              "denen der RA-Suche)" % ", ".join(fehlt))


def zeit_schaetzung(teil):
    e = EINHEITEN[teil]
    return sum(ZEIT_MS[e[i]] * e[i + 1] for i in range(0, len(e), 2)) / 1000.0


ZEIT_SCHAETZUNG = {x: zeit_schaetzung(x) for x in TEILE}      # CPU-Sekunden je Teil (Schätzung mit Rechenweg ZEIT_MS × EINHEITEN)


# ---------------------------------------------------------------------------------------------------- Lauf
def _teildatei(aus, teil):
    return os.path.splitext(aus)[0] + "_teil_%s.json" % teil


def lies_teile(aus):
    teile = {}
    for x in TEILE:
        p = _teildatei(aus, x)
        if os.path.exists(p):
            with open(p) as f:
                teile[x] = json.load(f)
    return teile


def main(argv):
    schnell = "--schnell" in argv
    prozesse = 1 if schnell else 4
    if "--prozesse" in argv:
        prozesse = int(argv[argv.index("--prozesse") + 1])
    if prozesse < 1 or prozesse > 4:
        raise SystemExit("--prozesse 1 … 4 (CLAUDE.md: Rechenlast)")
    wahl = argv[argv.index("--teile") + 1].upper() if "--teile" in argv else TEILE
    halt = int(argv[argv.index("--halt") + 1]) if "--halt" in argv else sa.VORGABE["halt"]
    fenster = int(argv[argv.index("--fenster") + 1]) if "--fenster" in argv else sa.VORGABE["fenster"]
    aus = argv[argv.index("--aus") + 1] if "--aus" in argv else (None if schnell else AUS_VORGABE)
    thr = None
    if "--thr" in argv:
        i = argv.index("--thr")
        thr = (float(argv[i + 1].replace(",", ".")), float(argv[i + 2].replace(",", ".")))
    thr_frei = None
    if "--thr_frei" in argv:
        i = argv.index("--thr_frei")
        thr_frei = (float(argv[i + 1].replace(",", ".")), float(argv[i + 2].replace(",", ".")))
    vergleich = []
    if "--vergleich" in argv:
        for a in argv[argv.index("--vergleich") + 1:]:
            if a.startswith("--"):
                break
            vergleich.append(a)
    if "--auswertung" in argv:
        aus = aus or AUS_VORGABE
        txt = auswertung(lies_teile(aus), aus, vergleich)
        with open(aus, "w") as f:
            f.write(txt)
        print(txt, end="")
        print("geschrieben: %s" % aus)
        return
    if aus:
        os.makedirs(os.path.dirname(os.path.abspath(aus)), exist_ok=True)
    teile = lies_teile(aus) if aus else {}
    pool = None
    if prozesse > 1:
        from multiprocessing import Pool
        pool = Pool(prozesse)
    for x in TEILE:
        if x not in wahl:
            continue
        jobs = plane(x, schnell, halt, fenster, thr, thr_frei)
        t0 = time.time()
        daten = {}
        erg = map(_lauf, jobs) if pool is None else pool.imap(_lauf, jobs, chunksize=1)     # in Auftragsfolge
        for i, e in enumerate(erg):
            mische(daten, e)
            if not schnell and (i + 1) % max(1, len(jobs) // 10) == 0:
                print("  Teil %s: %d/%d Aufträge, %.0f s" % (x, i + 1, len(jobs), time.time() - t0), flush=True)
        teile[x] = dict(teil=x, datum=time.strftime("%Y-%m-%d %H:%M"), auftraege=len(jobs), zeit=time.time() - t0,
                        prozesse=prozesse, halt=halt, fenster=fenster, thr=thr, thr_frei=thr_frei, schnell=schnell,
                        daten=daten)
        print("Teil %s fertig: %d Aufträge in %.0f s" % (x, len(jobs), teile[x]["zeit"]), flush=True)
        if aus:
            with open(_teildatei(aus, x), "w") as f:
                json.dump(teile[x], f, sort_keys=True)
            with open(aus, "w") as f:
                f.write(auswertung(teile, aus, vergleich))
    if pool is not None:
        pool.close()
        pool.join()
    txt = auswertung(teile, aus, vergleich)
    print(txt, end="")
    if aus:
        print("geschrieben: %s" % aus)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--hilfe", "--help"):
        print(__doc__)
    else:
        main(sys.argv[1:])
