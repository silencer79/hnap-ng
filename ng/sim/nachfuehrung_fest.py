#!/usr/bin/env python3
"""nachfuehrung_fest.py – Nachführung über Unterrahmen in Festkomma: wer wann welchen Kontext liest und schreibt.

HNAP-NG, Meilenstein C4, Arbeitspaket C4.1 (ng/fpga/einbau_plan_c.md §5.4; verbindlich ng/fpga/c4_naht.md §3.3, §3.4,
§3.6, §12 Nr. 9, §13). Die Rechnung je Schlitz steht bitgenau in ng/sim/schlitz_fest.py (Kopf „K“, „R7“, „Kontext aus“
und der Abschnitt „C4“: eigener Zähler m des Kanalmittels, Zeitlagewächter, zweite Rauschsumme PUS). Diese Datei legt
den ABLAUF darüber fest – die Reihenfolge der Aufträge auf einem Kontext, die Befehle der Software an den Kontext – und
misst ihn mit Sender, Strecke und Dekodern. Vorgänger in Gleitkomma: ng/sim/nachfuehrung.py (ergebnis/nachfuehrung.txt).

Aufrufe (jeder ein Prozess, unter 60 s; OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1):
  python3 nachfuehrung_fest.py --selbsttest   Prüfpunkte K2 … K8 der C4-Naht §13 und zwei Eigenprüfungen (S1, S2); Exit 0
                                              nur, wenn alle bestehen; letzte Zeile „NACHFUEHRUNG_FEST PASS <n> Prüfungen“
                                              bzw. „NACHFUEHRUNG_FEST FAIL <n> Prüfungen (<k> fehlgeschlagen: …)“.
                                              Stand 2026-11-29: FAIL wegen K7 b, c (Zielwerte des Wächters, Befund B2)
  python3 nachfuehrung_fest.py --tabelle      Lage der Aufträge im Unterrahmen, Schalter, Ereignisse, Rückgabefelder
  python3 nachfuehrung_fest.py --k2-summe     Prüfsumme der K2-Folge mit dem jetzigen schlitz_fest.py (nur zur Pflege von
                                              K2_SUMME, wenn das Modell des Stands C3 absichtlich geändert wird)

================================================================================================== Ablauf (Rechenvorschrift)
Verbindlich für ng_ctx_ram / ng_rx_chain (C4.6, C4.14) und rahmen_fest_rx.py (C4.5). Ein Kontext ist
schlitz_fest.Kontext(B, getrennt=True): n, dtheta, e, hg (22 × 2 × s18), nn, cf wie bis C3, dazu m (u4) und tau (s9).
A1  UE (eine Verbindung, Index 0). Aufträge eines DL-Unterrahmens in dieser Reihenfolge; jeder liest den Kontext, den
    der vorige geschrieben hat („Kontext aus“ des einen ist „Kontext ein“ des nächsten, auch über die Unterrahmen):
        Steuerbereich   Form 1, n0 = SREF (DL 2), maske nach der Klasse (K0 111, KU 011, KT 100)
        D0 … D3         Form 0, Referenz in DL 4, 19, 34, 49 (nur die Schlitze, die das UE empfängt)
        Systemblock     Form 2, Referenz in DL 49 (nur DL-SF0, an der Stelle von D3)
    Jeder Auftrag bekommt dieselben Schalter: mitteln (NG_KTX_CFG.mitteln → job_mitteln), sh_max, tau_sprung.
    Einen eigenen Schalter für die SREF gibt es nicht (C4-Naht §0 Nr. 8): Steuerbereich und Datenschlitze teilen den
    Kontext. vorw der Formen 1 und 2 ist wie bisher ktx.n ≥ 1.
A2  BS (je Nutzer ein Kontext, Schalter ktx = 1 ↔ NG_KTX_CFG.ktx_bs): ein UL-Schlitz (Form 0) liest und schreibt den
    Kontext seines Nutzers; mitteln je Nutzer (NG_MITTEL). Ohne ktx_bs (ktx = 0) läuft jeder Schlitz wie bis C3 mit
    einem leeren Kontext (n = 0, m = 0, mitteln = 0, Wächter aus) und schreibt nichts zurück.
A3  Befehle der Software (C4-Naht §3.6), wirksam vor dem nächsten Auftrag der Verbindung:
        hg_neu     m ← 0                    (das Kanalmittel beginnt neu; n, dtheta, cf bleiben)
        loeschen   n ← 0, m ← 0, cf ← 0     (NG_KTX_ST.clr; der nächste Schlitz ist ein Anfangsschlitz)
    Der Wächter im PL (tau_sprung > 0) setzt im Schlitz selbst m_e = 0, wenn |tau8 − tau| ≥ tau_sprung.
A4  Zähler nach einem Schlitz (schlitz_fest Kopf „C4“ C4): n' = verloren ? 0 : min(n + 1, 15);
    m' = verloren ? 0 : (mitteln ? min(m_e + 1, 15) : 1);  tau' = tau8.

Festkomma (alles in schlitz_fest.py, dort im Kopf „C4“ begründet; hier wird nichts gerechnet außer m ← 0, n ← 0):
    m u4 (sättigt bei 15; Index von SHTAB und VT wie bisher n);  tau s9 (tau8 liegt in −144 … +112);
    Wächter: |tau8 − tau| (u9, 0 … 256) ≥ tau_sprung (u4) – ein Subtrahierer und ein Vergleicher;
    PUS = usat_40(PUA + (PUA >> 2) + (PUA >> 3)) – Schieben und Addieren. Kein neuer Multiplizierer, keine neue Tafel.

================================================================================================== Strecke (Gleitkomma, nur Messhilfe)
Sender wie steuer_messung.punkt_c3sw (Steuerworte: steuer.steuerwort → sende_bits „T3“ → Raster wie steuer.strom_c) und
punkt_stufe0 (Datenschlitz: ldpc_fest-Kode → QAM → Raster wie schlitz.Schlitz.sende), Systemblock wie punkt_c3blk.
Ein Strom je Unterrahmen (Symbole 0 … letztes belegtes + 1, davor und dahinter RAND = 12 leere Abtastwerte):
    Zeitlage     versatz8 in 1/8 Abtastwert (positiv = später), ganze Abtastwerte durch Verschieben des Stroms, der
                 Bruchteil je Symbol als Phasenrampe e^{−j2πk·f/512} vor der IFFT (zyklisch je Symbol, also exakt für
                 jedes FFT-Fenster; gültig für −16 … +16 Achtel, das Fenster ist um 2 Abtastwerte vorgezogen)
    Pegel        pegel_db nur das Signal (Sendeleistung, Streckendämpfung); agc_db Signal und Rauschen (Verstärkung
                 des Empfängers). Grundpegel wie steuer_messung._pegel: −6 dB unter 10 dB Es/N0, sonst 0 dB.
    Ablage       cfo_hz je Verbindung (dazu cfo_streu_hz: gleichverteilt ± diesen Wert, einmal je Verbindung); die
                 Trägerphase läuft über die Unterrahmen durch, phase_frei = 1 (Vorgabe) gibt jedem Unterrahmen dazu
                 eine zufällige gemeinsame Phase (wie nachfuehrung_messung.py je Schlitz).
    Schwund      schwund_hz 0 | 30 | 90: periodische Verstärkung steuer.SCHWUND, Phase p = 2π·f·t/FS + p0 mit der
                 durchlaufenden Zeit t über alle Unterrahmen (p0 einmal je Verbindung).
    Rauschen     weiß mit Es/N0 je Datenzelle (bezogen auf den Pegel 0 dB); buckel = True: dazu das farbige Rauschen
                 der Bandmitte ton_fest.BUCKEL_LP3 nach der Rechnung von ton_fest.rausch_buckel (hier für jede Länge).
Dekoder: Steuerwort steuer_fest.sw_bits_t3 (ein Kandidat, ohne Blindsuche), Datenblock schlitz_fest.dekodiere
(ldpc_fest, eine Sendung), Systemblock steuer_fest.empfang_block. Halbduplex prüft das Modell nicht: was eine Klasse
im Unterrahmen hören kann, verantwortet der Aufrufer mit plan und klasse.

================================================================================================== Schnittstellen
  kontext(B)                         → schlitz_fest.Kontext(B, getrennt=True)
  hg_neu(ktx, wahl=None)             m ← 0 für die Verbindungen wahl (None = alle; Index- oder Wahrheitsfeld); → ktx
  loeschen(ktx, wahl=None)           n ← 0, m ← 0, cf ← 0; → ktx        (beide ändern ktx an Ort und Stelle)
  ue_folge(rng, B, es, T, plan, kanal, schalter, ereignisse=None)
        B Verbindungen, T Unterrahmen, es = Es/N0 in dB. plan: Folge, plan[t mod len(plan)] = Tupel der Datenschlitze
        0 … 3 des Unterrahmens t, dazu wahlweise "SB" (Systemblock statt D3). kanal: dict (KANAL_VORGABE).
        schalter: dict (SCHALTER_VORGABE: mitteln, sh_max, tau_sprung, stufe, klasse, buendelung, dek_ab, dek_daten,
        befehle, sonde) oder Liste solcher dicts = mehrere Empfänger auf DENSELBEN Strömen, jeder mit eigenem Kontext
        (stufe und die Sendung – 3 AL1-Worte bei buendelung AL1, sonst ein AL3-Wort – müssen dann übereinstimmen).
        dek_ab: dekodiert wird erst ab diesem Unterrahmen (davor steht −1); dek_daten = 0: die Datenschlitze werden
        empfangen (der Kontext läuft mit), aber nicht dekodiert. sonde: Funktion (Z, Kontext ein) → (B,) Zahlen je
        Auftrag, landet im Rückgabefeld "sonde" (nur Messung). ereignisse: dict {t: dict} oder Folge; vor dem Unterrahmen t:
            versatz8 / versatz (Schritt in Achteln / ganzen Abtastwerten), pegel_db, agc_db, cfo_hz (Schritte) – Strecke;
            hg_neu, loeschen (1), mitteln, sh_max, tau_sprung (neuer Wert) – Befehle an alle Empfänger.
        schalter["befehle"] = {t: dict} gibt dieselben Befehle nur diesem Empfänger.
        → dict (bei einer Liste: Liste von dicts) mit je Unterrahmen t und Auftrag j (JOBS: 0 Steuerbereich, 1 … 4
        D0 … D3, 5 Systemblock):
            wortfehler (T, B), blockfehler (T, 4, B), sbfehler (T, B):  1 falsch, 0 richtig, −1 nicht gesendet oder nicht
                                                                         dekodiert
            da (T, 6) Auftrag hat stattgefunden;  tau8, dtheta, verloren, sprung, km, n, m (T, 6, B): Zeitlage und
            Frequenzwort des Schlitzes, Grobaufsicht, Wächter, Zähler m am Eingang, Zähler n und m im Kontext aus
            cfo_hz, versatz8, pegel_db (T, B): wahrer Zustand der Strecke;  schalter: die benutzten Schalter
  bs_folge(rng, B, es, T, abstand, kanal, schalter, ereignisse=None)
        ein Nutzer (B Verbindungen nebeneinander), T UL-Schlitze (Form 0, Stufe schalter["stufe"]), Schlitz t im
        Unterrahmen t·abstand. schalter: dict → zwei Empfänger auf denselben Strömen, Rückgabe dict(ohne=…, mit=…):
        „ohne“ = ohne Kontext (ktx = 0, Stand C3), „mit“ = Kontext je Nutzer mit den Schaltern; Liste von dicts (jeder
        mit ktx = 0 | 1) → Liste. ereignisse wie oben, t zählt die Schlitze.
        → je Empfänger dict: blockfehler (T, B), tau8, dtheta, verloren, sprung, km, n, m (T, B), cfo_hz, versatz8,
        pegel_db (T, B), schalter
  pus_probe(rng, B, es, buckel=None, signal=False, cfo_hz=0.0, vorwissen=True)   B Referenzfenster → dict(PU, PUS, PUA, PG)
  rausch_buckel(rng, B, L, es_db, buckel=None)                  Zusatzrauschen der Bandmitte, komplex (B, L)
  Strecke(rng, B, es, kanal)         Zustand der Strecke: weiter(t), ereignis(e), strom(rng, X) → (sr, si) s16
  selbsttest(), tabelle()

================================================================================================== Befunde (Selbsttest, Stand 2026-11-29)
Zahlen aus „--selbsttest“ (feste Saaten; ergebnis/nachfuehrung_fest_selbsttest.log) und aus der Kurzprobe des
Messprogramms (ergebnis/nachfuehrung_fest_probe.txt); die volle Messung ist C4.2.
B1  K2 … K6 und K8 bestehen. Bitgleich zum Stand vor C4.1: 21 744 Felder in 192 Aufträgen (Formen 0 … 3, Mittelung 0/1,
    Kontextstände n = 0 … 15). Stufe 0 bei −1,5 dB: Blockfehler 3,96 % ohne gegen 0,17 % mit Kanalmittelung (2400 Blöcke
    je Fall). AL3 bei −2,0 dB, Kontext nur aus der SREF: Wortfehler 2,07 % ohne gegen 0,23 % mit Mittelung der SREF
    (3000 Worte je Fall; Bezug steuer_c3.txt 2,32 % ohne).
B2  K7 BESTEHT NICHT: der Zeitlagewächter der Naht (|tau8 − tau| ≥ tau_sprung) taugt bei kleinem Rauschabstand nicht.
    tau8 aus EINER Referenz streut bei −2 dB mit rund 7 Achteln, bei 0 dB mit 4, bei +8 dB mit 1 Achtel. Mit
    tau_sprung = 4 lösen bei −2 dB 67,4 % der Schlitze ohne Sprung aus (Ziel höchstens 1 %), ein Sprung um +8 Achtel
    wird bei 0 dB nur in 80,6 % der Verbindungen erkannt (Ziel mindestens 99 %). Kein Wert des Schalters (u4) hilft:
    bei −2 dB mit 6 noch 50,8 %, mit 15 noch 10,7 % Fehlauslösungen (Probe G.fa). Unter rund 1 % bleibt die Regel mit 4
    erst ab +8 dB (60 von 4500) – dort schaltet die Regel RM1 der MAC die Mittelung ohnehin ab. Jede Auslösung setzt
    m_e = 0: mit tau_sprung = 3, 4 oder 6 ist der Gewinn der Mittelung bei −1,5 dB fast weg (Probe G.preis: 12 … 14
    von 600 Blöcken, ohne Wächter 2, ganz ohne Mittelung 19). Bis die Naht die Regel ändert: tau_sprung = 0 lassen.
B3  Der Schutz wird aber gebraucht: ein Sprung um einen ganzen Abtastwert kostet mit Mittelung und ohne Befehl den
    Unterrahmen des Sprungs (Probe E „s0 zeit8“ bei −1,5 dB: 98 von 100 Blöcken und 83 von 100 AL3-Worten falsch, im
    nächsten Unterrahmen noch 8 und 6); mit hg_neu zum Sprung dort 0 von 100. Am UE kennt die Software den Zeitpunkt
    (Epochenbefehl nach einer Neusuche) und kann hg_neu selbst geben – dafür braucht es keinen Wächter.
B4  VORSCHLAG für einen Wächter im PL (nur gemessen, nicht in schlitz_fest.py; nachfuehrung_fest_messung.halbband): die
    Zeitlage des neuen Kanals GEGEN DAS KANALMITTEL aus den zwei Bandhälften der ohnehin gebildeten Summe Σ Hg·conj(hgA):
    S− über die Träger −22 … −2, S+ über +2 … +22, w = arg(S+·conj(S−)); ein Achtel Versatz dreht w um 16,9°, die
    Streuung ist bei −2 dB 1,2 Achtel statt 7. Probe: Fehlauslösungen bei −2 dB 0,2 % (Schwelle 4 Achtel, 9 von 4500),
    Sprung um +8 Achtel bei 0 dB in 499 von 500 Verbindungen erkannt – beide Ziele von K7. Aufwand im RTL (Schätzung):
    Zwischenstand der vorhandenen Summe nach 11 Trägern, ein komplexes Produkt auf den vorhandenen Multiplizierern,
    ein CORDIC-Auftrag, ein Vergleich. C4.2 Teil G misst beide Regeln nebeneinander (Spalten w<s> und H<s>).
B5  Dieselbe Streuung trifft die Regel RZ5 der MAC (C4-Naht §10: Befehl nach EINER Messung mit mehr als 12/8 Abstand):
    bei −2 dB liegen 5,9 % der einzelnen Messungen weiter als 12 Achtel neben der wahren Zeitlage.
B6  Zweite Rauschsumme: Mittel(PUS)/Mittel(PU) = 1,0005 auf weißem Rauschen; mit dem Buckel 0,8245 bei einem Kontext
    mit Vorwissen (kein Mischen; 1/1,24 = 0,8065 – das Fenster der FFT verschmiert den Buckel etwas). Im Anfangsschlitz
    OHNE Signal (leerer Kontext: die Hälftenschätzung im reinen Rauschen ist eine zufällige Ablage bis ± ein
    Trägerabstand, mit der gemischt wird) nur 0,888: der Buckel wandert dann auf Nachbarplätze. An einer BS ohne
    Kontext je Nutzer ist der Unterschied zwischen PU und PUS in Referenzen ohne Sender also kleiner.
"""
import hashlib
import math
import os
import sys
import time

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import numpy as np                                # noqa: E402

import schlitz_fest as sf                         # noqa: E402
import steuer as st                               # noqa: E402  (nur gelesen)
import steuer_fest as sw                          # noqa: E402  (nur gelesen)
from qam import QAM                               # noqa: E402

assert hasattr(sf, "UNGERADE_AUSSEN_I"), "schlitz_fest.py ist noch der Stand vor C4.1 (Kopf „C4“ fehlt)"

# ---------------------------------------------------------------------------------------------------- Raster
NFFT, CP, SYM, FS = sf.NFFT, sf.CP, sf.SYM, sf.FS
NT, ND = sf.NT, sf.ND
RAND = st.RAND                                    # 12 leere Abtastwerte vor und hinter jedem Strom
SYM_JE_SF = 64
L_SF = SYM_JE_SF * SYM                            # 4352 Abtastwerte = 17 ms je Unterrahmen
SYM_SE = (0, 1, 3)                                # DL: SE0, SE1, SE2 (einbau_plan_c.md §1.1)
SYM_SREF = 2                                      # DL: Steuerreferenz
SYM_REF_DL = (4, 19, 34, 49)                      # DL: Referenzsymbol von D0 … D3
SYM_REF_UL = (0, 15, 34, 49)                      # UL: Referenzsymbol von U0 … U3
SYM_REF_SB = 49                                   # DL-SF0: Referenz des Systemblocks, Blocksymbole 50 … 58
N_SB = len(sf.FORMEN[2][0])                       # 9
JOBS = ("S", "D0", "D1", "D2", "D3", "SB")        # Auftrag j der Rückgabefelder von ue_folge
KLASSE_MASKE = {k: sum(1 << s for s in v) for k, v in st.KLASSEN_C.items()}       # K0 7, KU 3, KT 4
# (Bündelung, Klasse) → (Sendung, Kandidat c wie steuer_fest.KAND, Nummer des Sollworts); Zeilen wie steuer_messung.ZEILEN_C3
WORT = {("AL3", "K0"): ("al3", 4, 0), ("AL2", "K0"): ("al3", 3, 0), ("AL2", "KU"): ("al3", 3, 0),
        ("AL1", "K0"): ("3al1", 0, 0), ("AL1", "KU"): ("3al1", 0, 0), ("AL1", "KT"): ("3al1", 2, 2)}
VERSATZ8_MAX = 16                                 # Zeitlage der Strecke −16 … +16 Achtel (Fenster um 2 Abtastwerte vorgezogen)

KANAL_VORGABE = dict(cfo_hz=0.0, cfo_streu_hz=0.0, versatz8=0, pegel_db=0.0, agc_db=0.0, schwund_hz=0.0, buckel=None,
                     phase_frei=True)
SCHALTER_VORGABE = dict(mitteln=0, sh_max=2, tau_sprung=0, stufe=0, klasse="K0", buendelung="AL3", ktx=1, dek_ab=0,
                        dek_daten=1, befehle=None, sonde=None)     # mitteln, sh_max, tau_sprung: Rücksetzwerte = Stand C3
EREIGNIS_STRECKE = ("versatz8", "versatz", "pegel_db", "agc_db", "cfo_hz")
EREIGNIS_BEFEHL = ("hg_neu", "loeschen", "mitteln", "sh_max", "tau_sprung")
FELDER_JE_AUFTRAG = ("tau8", "dtheta", "verloren", "sprung", "km", "n", "m")

# K2: Prüfsumme über alle Ergebnisfelder des Stands vor C4.1 (schlitz_fest.py sha256 b9610eb1…6302b6 vom 2026-11-29
# 03:55) auf der Folge _k2_felder – gebildet mit dem Original, bevor die Erweiterung eingesetzt wurde.
K2_SUMME = "3917031b47b4bfbaa3acc66ffa41f07aa0ad8f93affe39d2d64fc32b296ebce5"
K2_SAAT = 20261129
K2_T = 24                                         # Schlitze je Kette: n = 0 … 15, dreimal 15, dann erzwungener Neuanfang
K2_NEU = ("PUA", "PUS", "km", "sprung", "sh_k")   # Ergebnisfelder, die es erst seit C4.1 gibt
_QAM = {}


# ---------------------------------------------------------------------------------------------------- Kontext, Befehle
def kontext(B):
    """Kontext einer Verbindung im Stand C4 (B nebeneinander): schlitz_fest.Kontext mit m und tau"""
    return sf.Kontext(B, getrennt=True)


def hg_neu(ktx, wahl=None):
    """Befehl hg_neu (NG_KTX_ST.hg_neu, Naht §3.6): m ← 0 – das Kanalmittel beginnt mit dem nächsten Schlitz neu, die
    Frequenzkenntnis (n, dtheta, cf) bleibt. wahl: None = alle Verbindungen, sonst Index- oder Wahrheitsfeld. Ändert ktx
    an Ort und Stelle; → ktx"""
    assert ktx.m is not None, "hg_neu braucht einen Kontext mit eigenem Zähler: kontext(B)"
    ktx.m[slice(None) if wahl is None else wahl] = 0
    return ktx


def loeschen(ktx, wahl=None):
    """Befehl clr (NG_KTX_ST.clr, Naht §3.6): n ← 0, m ← 0, cf ← 0 – der nächste Schlitz ist ein Anfangsschlitz.
    Ändert ktx an Ort und Stelle; → ktx"""
    w = slice(None) if wahl is None else wahl
    ktx.n[w] = 0
    ktx.cfr[w] = 0
    ktx.cfi[w] = 0
    if ktx.m is not None:
        ktx.m[w] = 0
    return ktx


# ---------------------------------------------------------------------------------------------------- Strecke
def grundpegel(es):
    """Pegel des Stroms gegen den Nennpegel wie steuer_messung._pegel: unter 10 dB Es/N0 −6 dB (sonst übersteuert das
    Rauschen den s16-Eingang)"""
    return 0.0 if es >= 10 else -6.0


def _buckel_lp3():
    import ton_fest                               # nur gelesen; erst hier, weil die Datei groß ist
    return dict(ton_fest.BUCKEL_LP3)


def rausch_buckel(rng, B, L, es_db, buckel=None):
    """Zusatzrauschen des Empfängers um die Bandmitte wie ton_fest.rausch_buckel (dieselbe Rechnung, dieselbe Folge der
    Zufallszahlen), aber für jede Länge L und als komplexes Gleitkommafeld (B, L) vor der Wandlung nach s16: weißes
    Rauschen (Es/N0 es_db), im Frequenzbereich je Stützstelle mit √(m − 1) des nächsten FFT-Platzes k gewichtet
    (m = buckel[|k|], sonst 0). buckel None = ton_fest.BUCKEL_LP3."""
    bk = _buckel_lp3() if buckel is None else buckel
    sig2 = 10 ** (-es_db / 10.0) * NFFT / float(NT)
    w = math.sqrt(sig2 / 2) * (rng.standard_normal((B, L)) + 1j * rng.standard_normal((B, L)))
    kn = np.rint(np.fft.fftfreq(L) * NFFT).astype(np.int64)
    gew = np.array([math.sqrt(max(bk.get(abs(int(k)), 1.0) - 1.0, 0.0)) for k in kn])
    return np.fft.ifft(np.fft.fft(w, axis=1) * gew[None, :], axis=1)


def _zeit(X, frac8):
    """Raster (B, P, 64) → Zeitsignal (B, 68·P) mit Schutzzeit und mittlerer Abtastleistung 1 je vollem Symbol (wie
    steuer._symbol_zeit); frac8 (B,) Bruchteil der Verzögerung in Achteln 0 … 7 als Phasenrampe je Träger"""
    if np.any(frac8 != 0):
        k = np.fft.fftfreq(NFFT) * NFFT
        X = X * np.exp(-2j * np.pi * k[None, None, :] * (frac8[:, None, None] / (8.0 * NFFT)))
    x = np.fft.ifft(X, axis=2) * st.SKAL
    return np.concatenate([x[:, :, -CP:], x], axis=2).reshape(X.shape[0], -1)


class Strecke:
    """Zustand der Strecke je Verbindung über die Unterrahmen (Kopf „Strecke“). Folge je Strom: weiter(t) –
    ereignis(e) – strom(rng, X). Die Zahl der gezogenen Zufallszahlen hängt nicht von den Schaltern der Empfänger ab."""

    def __init__(self, rng, B, es, kanal=None):
        k = dict(KANAL_VORGABE)
        for name, wert in (kanal or {}).items():
            assert name in KANAL_VORGABE, "kanal: den Schlüssel %r gibt es nicht (%s)" % (name, ", ".join(KANAL_VORGABE))
            k[name] = wert
        self.B, self.es = B, float(es)
        self.cfo = np.broadcast_to(np.asarray(k["cfo_hz"], dtype=np.float64), (B,)).copy()
        streu = float(k["cfo_streu_hz"])
        self.cfo += rng.uniform(-streu, streu, B)
        self.v8 = np.broadcast_to(np.asarray(k["versatz8"], dtype=np.int64), (B,)).copy()
        self.pegel = np.broadcast_to(np.asarray(k["pegel_db"], dtype=np.float64), (B,)).copy()
        self.agc = float(k["agc_db"])
        self.fs = float(k["schwund_hz"])
        b = k["buckel"]
        self.buckel = None if not b else (_buckel_lp3() if b is True else dict(b))
        self.frei = bool(k["phase_frei"])
        self.phi = 2 * np.pi * rng.random(B)      # Trägerphase zum Zeitpunkt self.t
        self.p0 = 2 * np.pi * rng.random(B)       # Phase des Schwunds zum Zeitpunkt 0
        self.t = 0                                # Abtastnummer des nächsten Stroms (sein Symbol 0, Abtastwert 0)
        assert np.abs(self.v8).max() <= VERSATZ8_MAX

    def weiter(self, t_abs):
        """Zeit auf die Abtastnummer t_abs stellen: die Trägerphase läuft mit der Ablage weiter"""
        self.phi = self.phi + 2 * np.pi * self.cfo * ((int(t_abs) - self.t) / FS)
        self.t = int(t_abs)

    def ereignis(self, e):
        """Schritte der Strecke aus einem Ereignis-dict (EREIGNIS_STRECKE; Befehle an den Kontext überliest sie)"""
        for name in e:
            assert name in EREIGNIS_STRECKE + EREIGNIS_BEFEHL, "ereignisse: den Schlüssel %r gibt es nicht" % (name,)
        self.v8 = self.v8 + np.asarray(e.get("versatz8", 0), dtype=np.int64) + 8 * np.asarray(e.get("versatz", 0), dtype=np.int64)
        self.pegel = self.pegel + np.asarray(e.get("pegel_db", 0.0), dtype=np.float64)
        self.agc += float(e.get("agc_db", 0.0))
        self.cfo = self.cfo + np.asarray(e.get("cfo_hz", 0.0), dtype=np.float64)
        assert np.abs(self.v8).max() <= VERSATZ8_MAX, "Zeitlage der Strecke außerhalb ±%d Achtel" % VERSATZ8_MAX

    def strom(self, rng, X):
        """Raster X (B, P, 64) komplex (Symbol 0 beginnt zur Abtastnummer self.t) → Empfangsstrom (sr, si) s16
        (B, RAND + 68·P + RAND); der Abtastwert RAND gehört zur Abtastnummer self.t"""
        B = self.B
        ganz = np.floor_divide(self.v8, 8)
        x = _zeit(X, self.v8 - 8 * ganz)
        L = x.shape[1] + 2 * RAND
        r = np.zeros((B, L), dtype=np.complex128)
        r[:, RAND:RAND + x.shape[1]] = x
        for w in np.unique(ganz):
            if w:
                sel = ganz == w
                r[sel] = np.roll(r[sel], int(w), axis=1)
        tt = np.arange(L) - RAND
        frei = 2 * np.pi * rng.random(B)          # immer gezogen (gleiche Zufallsfolge mit und ohne freie Phase)
        ph = self.phi + (frei if self.frei else 0.0)
        r *= (10 ** (self.pegel / 20.0))[:, None] * np.exp(1j * (ph[:, None] + (2 * np.pi / FS) * self.cfo[:, None] * tt[None, :]))
        if self.fs:
            a1, am1, pm1, am2, pm2 = st.SCHWUND
            p = (2 * np.pi * self.fs / FS) * (self.t + tt)[None, :] + self.p0[:, None]
            g = 1 + a1 * np.exp(1j * p) + am1 * np.exp(1j * (pm1 - p)) + am2 * np.exp(1j * (pm2 - 2 * p))
            r *= g / math.sqrt(1 + a1 * a1 + am1 * am1 + am2 * am2)
        sig2 = 10 ** (-self.es / 10.0) * (NFFT / float(NT))
        r += math.sqrt(sig2 / 2) * (rng.standard_normal((B, L)) + 1j * rng.standard_normal((B, L)))
        if self.buckel:
            r += rausch_buckel(rng, B, L, self.es, self.buckel)
        g = sf.AUSSTEUERUNG * 10 ** ((grundpegel(self.es) + self.agc) / 20.0)
        return (np.clip(np.round(r.real * g), -32768, 32767).astype(np.int64),
                np.clip(np.round(r.imag * g), -32768, 32767).astype(np.int64))


# ---------------------------------------------------------------------------------------------------- Sender
def _qam(qm):
    if qm not in _QAM:
        _QAM[qm] = QAM(qm)
    return _QAM[qm]


def _raster_steuer(X, zellen):
    """Steuerbereich wie steuer.strom_c: zellen (B, 120) der drei SE → Symbole 0, 1, 3; SREF in Symbol 2"""
    X[:, SYM_SREF, st.BIN[st.GERADE_I]] = st.REF
    for s, p in enumerate(SYM_SE):
        X[:, p] = st.datensymbol(zellen[:, ND * s:ND * (s + 1)], st.ZEILE_C[s])


def _raster_schlitz(X, p, zellen):
    """Referenzsymbol in Symbol p, dahinter die Blocksymbole aus zellen (B, 40·N) mit den Pilotzeilen 0 … N − 1 (wie
    schlitz.Schlitz.sende für N = 13 und steuer.strom für den Systemblock, N = 9)"""
    X[:, p, st.BIN[st.GERADE_I]] = st.REF
    for m in range(zellen.shape[1] // ND):
        X[:, p + 1 + m] = st.datensymbol(zellen[:, ND * m:ND * (m + 1)], m)


def _sende_wort(rng, B, sendung):
    """wie steuer_fest._strom: drei Steuerworte mit Zufallskennungen; "3al1" = je eines in SE0, SE1, SE2, sonst das erste
    als AL3-Wort (seine ersten 80 / 160 Sendebit sind das AL1- / AL2-Wort). → Zellen (B, 120), [Worte (B, 36)] × 3"""
    eks = rng.integers(1, 0xFFF0, (B, 3))
    nutz = rng.integers(0, 2, (B, 3, 20), dtype=np.uint8)
    worte = [st.steuerwort(nutz[:, s], eks[:, s]) for s in range(3)]
    if sendung == "3al1":
        return np.concatenate([st.sende_bits(w, "T3", 80) for w in worte], axis=1), worte
    return st.sende_bits(worte[0], "T3", 240), worte


def _sende_block(rng, B, stufe):
    """wie steuer_messung.punkt_stufe0: Zufallsblock der Stufe → Zellen (B, 520), Nutzbits (B, k)"""
    kd = sf.kode(stufe)
    bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
    return _qam(kd.qm).moduliere(kd.sende_f(kd.kodiere(bits), 0)), bits


def _sende_sb(rng, B):
    """wie steuer_messung.punkt_c3blk (ART SB): Systemblock → Zellen (B, 360), Blockbits (B, 64)"""
    bits = st.block_bits(st.zufall_nutz(rng, B, "SB"), "SB")
    return st.sende_bits(bits, "T3", sw.E_BLOCK[1]), bits


# ---------------------------------------------------------------------------------------------------- Ablauf
def _schalter(s):
    """Schalter eines Empfängers mit den Vorgaben; unbekannte Schlüssel sind ein Fehler. → eigenes dict"""
    aus = dict(SCHALTER_VORGABE)
    for name, wert in s.items():
        assert name in SCHALTER_VORGABE, "schalter: den Schlüssel %r gibt es nicht (%s)" % (name, ", ".join(SCHALTER_VORGABE))
        aus[name] = wert
    aus["befehle"] = _ereignisse(aus["befehle"])
    assert aus["mitteln"] in (0, 1) and 0 <= aus["sh_max"] <= 3 and 0 <= aus["tau_sprung"] <= sf.TAU_SPRUNG_MAX
    assert aus["ktx"] in (0, 1) and (aus["buendelung"], aus["klasse"]) in WORT, \
        "Bündelung %s kann die Klasse %s nicht lesen" % (aus["buendelung"], aus["klasse"])
    return aus


def _ereignisse(e):
    """None | dict {t: dict} | Folge (Eintrag t, None = nichts) → dict {t: dict}"""
    if e is None:
        return {}
    if isinstance(e, dict):
        return {int(t): dict(v) for t, v in e.items() if v}
    return {t: dict(v) for t, v in enumerate(e) if v}


def _befehle(s, ktx, e):
    """Befehle eines Ereignisses an einen Empfänger: Kontext (hg_neu, loeschen) und Schalter (mitteln, sh_max, tau_sprung)"""
    if e.get("loeschen"):
        loeschen(ktx)
    if e.get("hg_neu"):
        hg_neu(ktx)
    for name in ("mitteln", "sh_max", "tau_sprung"):
        if name in e:
            s[name] = int(e[name])


def _mitschrift(form, B, s):
    """leere Rückgabefelder: form (T, 6) bei ue_folge, (T,) bei bs_folge"""
    T = form[0]
    R = {f: np.zeros(form + (B,), dtype=np.int64) for f in FELDER_JE_AUFTRAG}
    R.update(cfo_hz=np.zeros((T, B)), versatz8=np.zeros((T, B), dtype=np.int64), pegel_db=np.zeros((T, B)),
             schalter={k: v for k, v in s.items() if k not in ("befehle", "sonde")})
    if s["sonde"] is not None:
        R["sonde"] = np.zeros(form + (B,))
    return R


def _merke(R, wo, Z, ktx_ein, sonde):
    R["tau8"][wo], R["dtheta"][wo], R["verloren"][wo] = Z["tau8"], Z["dtheta"], Z["verloren"]
    R["sprung"][wo], R["km"][wo] = Z["sprung"], Z["km"]
    R["n"][wo], R["m"][wo] = Z["ktx"].n, Z["ktx"].m
    if sonde is not None:
        R["sonde"][wo] = sonde(Z, ktx_ein)


def _strecke_merken(R, t, strecke):
    R["cfo_hz"][t], R["versatz8"][t], R["pegel_db"][t] = strecke.cfo, strecke.v8, strecke.pegel


def ue_folge(rng, B, es, T, plan, kanal, schalter, ereignisse=None):
    """UE: T DL-Unterrahmen, je Unterrahmen der Steuerbereich und die Datenschlitze aus plan auf EINEM Kontext
    (Kopf A1, „Schnittstellen“). → dict bzw. Liste von dicts (ein Empfänger je Eintrag von schalter)"""
    einzeln = isinstance(schalter, dict)
    emp = [_schalter(s) for s in ([schalter] if einzeln else schalter)]
    wort = [WORT[(s["buendelung"], s["klasse"])] for s in emp]
    sendung, stufe = wort[0][0], emp[0]["stufe"]
    assert all(w[0] == sendung for w in wort), "alle Empfänger eines Aufrufs brauchen dieselbe Sendung (AL1 oder AL2/AL3)"
    assert all(s["stufe"] == stufe for s in emp), "alle Empfänger eines Aufrufs brauchen dieselbe Stufe"
    plan = [tuple(p) for p in plan]
    assert len(plan) >= 1
    ereignisse = _ereignisse(ereignisse)
    qm = sf.kode(stufe).qm
    strecke = Strecke(rng, B, es, kanal)
    K = [kontext(B) for _ in emp]
    erg = []
    for s in emp:
        R = _mitschrift((T, len(JOBS)), B, s)
        R.update(wortfehler=np.full((T, B), -1, dtype=np.int8), blockfehler=np.full((T, 4, B), -1, dtype=np.int8),
                 sbfehler=np.full((T, B), -1, dtype=np.int8), da=np.zeros((T, len(JOBS)), dtype=bool))
        erg.append(R)
    for t in range(T):
        strecke.weiter(t * L_SF)
        ev = ereignisse.get(t, {})
        strecke.ereignis(ev)
        eintrag = plan[t % len(plan)]
        schlitze = sorted(int(i) for i in eintrag if i != "SB")
        sb = "SB" in eintrag
        assert all(0 <= i <= 3 for i in schlitze) and not (sb and 3 in schlitze), "plan[%d] = %r" % (t, eintrag)
        letztes = max([SYM_SE[-1]] + [SYM_REF_DL[i] + sf.NDAT for i in schlitze] + ([SYM_REF_SB + N_SB] if sb else []))
        # ------------------------------------------------------------ Sender und Strecke (für alle Empfänger gleich)
        X = np.zeros((B, letztes + 2, NFFT), dtype=np.complex128)
        zl, worte = _sende_wort(rng, B, sendung)
        _raster_steuer(X, zl)
        bits = {}
        for i in schlitze:
            zl, bits[i] = _sende_block(rng, B, stufe)
            _raster_schlitz(X, SYM_REF_DL[i], zl)
        if sb:
            zl, bits_sb = _sende_sb(rng, B)
            _raster_schlitz(X, SYM_REF_SB, zl)
        sr, si = strecke.strom(rng, X)
        # ------------------------------------------------------------ Empfänger: Aufträge in der Reihenfolge A1
        for e, s in enumerate(emp):
            R = erg[e]
            _befehle(s, K[e], ev)
            _befehle(s, K[e], s["befehle"].get(t, {}))
            kw = dict(mitteln=s["mitteln"], sh_max=s["sh_max"], tau_sprung=s["tau_sprung"])
            dek = t >= s["dek_ab"]
            _strecke_merken(R, t, strecke)
            Z = sf.empfange_steuer(sr, si, RAND + SYM * SYM_SREF, K[e], KLASSE_MASKE[s["klasse"]], **kw)
            _merke(R, (t, 0), Z, K[e], s["sonde"])
            K[e] = Z["ktx"]
            R["da"][t, 0] = True
            if dek:
                R["wortfehler"][t] = (sw.sw_bits_t3(Z["soft"], wort[e][1]) != worte[wort[e][2]]).any(1)
            for i in schlitze:
                Z = sf.empfange(sr, si, RAND + SYM * SYM_REF_DL[i], qm, K[e], **kw)
                _merke(R, (t, 1 + i), Z, K[e], s["sonde"])
                K[e] = Z["ktx"]
                R["da"][t, 1 + i] = True
                if dek and s["dek_daten"]:
                    R["blockfehler"][t, i] = (sf.dekodiere(stufe, Z["soft"])[0] != bits[i]).any(1)
            if sb:
                Z = sf.empfange_block(sr, si, RAND + SYM * SYM_REF_SB, K[e], 2, **kw)
                _merke(R, (t, 5), Z, K[e], s["sonde"])
                K[e] = Z["ktx"]
                R["da"][t, 5] = True
                if dek:
                    R["sbfehler"][t] = (sw.empfang_block(Z["soft"], 1)["bits"] != bits_sb).any(1)
    return erg[0] if einzeln else erg


def bs_folge(rng, B, es, T, abstand, kanal, schalter, ereignisse=None):
    """BS: ein Nutzer, T UL-Schlitze (Form 0) im Abstand von abstand Unterrahmen, mit und ohne Kontext je Nutzer
    (Kopf A2, „Schnittstellen“). → dict(ohne=…, mit=…) bzw. Liste von dicts"""
    einzeln = isinstance(schalter, dict)
    if einzeln:
        emp = [_schalter(dict(schalter, ktx=0)), _schalter(dict(schalter, ktx=1))]
    else:
        emp = [_schalter(s) for s in schalter]
    stufe = emp[0]["stufe"]
    assert all(s["stufe"] == stufe for s in emp), "alle Empfänger eines Aufrufs brauchen dieselbe Stufe"
    assert int(abstand) >= 1
    ereignisse = _ereignisse(ereignisse)
    qm = sf.kode(stufe).qm
    strecke = Strecke(rng, B, es, kanal)
    K = [kontext(B) for _ in emp]
    erg = []
    for s in emp:
        R = _mitschrift((T,), B, s)
        R.update(blockfehler=np.full((T, B), -1, dtype=np.int8))
        erg.append(R)
    for t in range(T):
        strecke.weiter(t * int(abstand) * L_SF)
        ev = ereignisse.get(t, {})
        strecke.ereignis(ev)
        X = np.zeros((B, sf.NSYM + 1, NFFT), dtype=np.complex128)
        zl, bits = _sende_block(rng, B, stufe)
        _raster_schlitz(X, 0, zl)
        sr, si = strecke.strom(rng, X)
        for e, s in enumerate(emp):
            R = erg[e]
            _befehle(s, K[e], ev)
            _befehle(s, K[e], s["befehle"].get(t, {}))
            _strecke_merken(R, t, strecke)
            if s["ktx"]:
                Z = sf.empfange(sr, si, RAND, qm, K[e], mitteln=s["mitteln"], sh_max=s["sh_max"], tau_sprung=s["tau_sprung"])
                _merke(R, t, Z, K[e], s["sonde"])
                K[e] = Z["ktx"]
            else:                                 # Stand C3 (a_ohne): leerer Kontext, nichts wird zurückgeschrieben
                Z = sf.empfange(sr, si, RAND, qm, kontext(B), mitteln=0, sh_max=s["sh_max"], tau_sprung=0)
                _merke(R, t, Z, None, None)
            if t >= s["dek_ab"]:
                R["blockfehler"][t] = (sf.dekodiere(stufe, Z["soft"])[0] != bits).any(1)
    return dict(ohne=erg[0], mit=erg[1]) if einzeln else erg


def pus_probe(rng, B, es, buckel=None, signal=False, cfo_hz=0.0, vorwissen=True):
    """B einzelne Referenzfenster für die zweite Rauschsumme: nur Rauschen (signal = False; es legt nur den Pegel des
    Rauschens fest) oder ein Referenzsymbol mit Rauschen. vorwissen = True: Kontext n = 1 mit dtheta = 0 – es wird nicht
    gemischt, PU und PUS sehen die FFT-Plätze der Strecke. False: leerer Kontext – der Anfangsschlitz mischt mit der
    Hälftenschätzung, im reinen Rauschen also mit einer zufälligen Ablage bis ±4000 Hz (ein Trägerabstand), die den
    Buckel zwischen geraden und ungeraden Plätzen verschmiert. → dict(PU, PUS, PUA, PG) je (B,)"""
    X = np.zeros((B, 3, NFFT), dtype=np.complex128)
    if signal:
        X[:, 1, st.BIN[st.GERADE_I]] = st.REF
    sr, si = Strecke(rng, B, es, dict(buckel=buckel, cfo_hz=cfo_hz)).strom(rng, X)
    ktx = kontext(B)
    if vorwissen:
        ktx.n[:] = 1
    Z = sf.empfange_steuer(sr, si, RAND + SYM, ktx, 7, mitteln=0, bis="R8")
    return {k: Z[k] for k in ("PU", "PUS", "PUA", "PG")}


# ---------------------------------------------------------------------------------------------------- Selbsttest
def _k2_strom(sfm, rng, snd, form, t, B):
    """K2: ein ganzzahliger Abtaststrom (ohne Gleitkomma: Festkomma-Sender, Rechtsschieben, Vierteldrehungen, der NCO
    des Modells als Ablage, Summen gleichverteilter ganzer Zahlen als Rauschen) → sr, si, n0, qm"""
    qm = (2, 4, 6, 8)[t % 4] if form == 0 else 2
    if form == 1:                                 # SE0, SE1, SREF, SE2 mit den Pilotzeilen 0, 1, 2
        Xr = np.zeros((B, 4, sfm.NFFT), dtype=np.int64)
        Xi = np.zeros((B, 4, sfm.NFFT), dtype=np.int64)
        for p, zeile in ((0, 0), (1, 1), (3, 2)):
            Xr[:, p, sfm.BIN[sfm.PILOT_I]] = sfm.PIL[zeile] * snd.einheit
            Xr[:, p, sfm.BIN[sfm.DATEN_I]] = snd.map[2][rng.integers(0, 2, (B, sfm.ND))]
            Xi[:, p, sfm.BIN[sfm.DATEN_I]] = snd.map[2][rng.integers(0, 2, (B, sfm.ND))]
        Xr[:, 2, sfm.BIN[sfm.GERADE_I]] = sfm.REF_A * snd.einheit
        Xi[:, 2, sfm.BIN[sfm.GERADE_I]] = sfm.REF_B * snd.einheit
        wr, wi = snd.tiefpass(*snd.fenster(*snd.ifft(Xr, Xi)))
        ref = 2
    else:                                         # Datenschlitz; die Formen 2 und 3 nehmen seine ersten 9 bzw. 4 Symbole
        s = snd.sende(qm, rng.integers(0, 2, (B, sfm.ZELLEN * qm), dtype=np.uint8))
        wr, wi = s["nach_i"], s["nach_q"]
        ref = 0
    L = wr.shape[1] + 120
    a0 = 40 + (0, 1, -1, 0, 2, -2)[t % 6]         # Zeitlage in ganzen Abtastwerten
    pg = (0, 1, 3, 0, 2)[t % 5]                   # Pegel: Rechtsschieben (der Blockexponent wechselt)
    sr = np.zeros((B, L), dtype=np.int64)
    si = np.zeros((B, L), dtype=np.int64)
    sr[:, a0:a0 + wr.shape[1]] = wr >> pg
    si[:, a0:a0 + wi.shape[1]] = wi >> pg
    for _ in range(t % 4):                        # gemeinsame Phase in Vierteldrehungen
        sr, si = -si, sr
    dth = np.array([0, 2516582, -5200937, 671089, -1677722, 3355443][:B], dtype=np.int64)     # 0, +150, −310, +40, −100, +200 Hz
    sr, si = sfm.v_mix_down(sr, si, (-(dth[:, None] * np.arange(L)[None, :])) & sfm.M32)
    a = (40, 400, 1800)[(t // 2) % 3]
    sr = np.clip(sr + rng.integers(-a, a + 1, (4, B, L)).sum(0), -32768, 32767)
    si = np.clip(si + rng.integers(-a, a + 1, (4, B, L)).sum(0), -32768, 32767)
    return sr, si, 40 + 16 + sfm.SYM * ref, qm


def _k2_felder(sfm, getrennt=False):
    """K2: feste Folge durch das Modul sfm (schlitz_fest): Formen 0 … 3 × Mittelung 0/1, je eine Kette von K2_T
    Schlitzen auf einem Kontext (Kontextstände n = 0 … 15, Pegel-, Zeitlage- und Phasenwechsel, bei t = 18 ein um
    3765 Hz falsches Frequenzwort → Grobaufsicht). Liefert (Fall, Feldname, Wert) für jedes Ergebnisfeld des Stands
    vor C4 und jedes Feld des Kontexts aus (Kontext.FELDER); mit getrennt = True rechnet die Kette auf Kontext(B,
    getrennt=True) und liefert zusätzlich die Felder "c4.m", "c4.n", "c4.verloren", "c4.mitteln" (nicht in der Summe)."""
    rng = np.random.default_rng(K2_SAAT)
    snd = sfm.Sender()
    B = 3
    for form in (0, 1, 2, 3):
        for mi in (0, 1):
            shm = (2, 3, 1, 2)[form]
            K = sfm.Kontext(B, getrennt=True) if getrennt else sfm.Kontext(B)
            for t in range(K2_T):
                sr, si, n0, qm = _k2_strom(sfm, rng, snd, form, t, B)
                if t == 18:
                    K.dtheta = sfm.wrap(K.dtheta + int(round((1 << 32) / sfm.SYM)), 32)
                kin = sfm.kontext_vorw0(B) if (form == 3 and t % 8 == 7) else K
                if form == 0:
                    Z = sfm.empfange(sr, si, n0, qm, kin, mitteln=mi, sh_max=shm)
                elif form == 1:
                    Z = sfm.empfange_steuer(sr, si, n0, kin, (7, 3, 4, 5, 6, 1, 2)[t % 7], mitteln=mi, sh_max=shm)
                else:
                    Z = sfm.empfange_block(sr, si, n0, kin, form, mitteln=mi, sh_max=shm)
                fall = "F%d m%d t%02d" % (form, mi, t)
                yield fall, "ein.n", kin.n
                for k in sorted(Z):
                    if k in K2_NEU:
                        continue
                    if k == "ktx":
                        for f in sfm.Kontext.FELDER:
                            yield fall, "ktx." + f, getattr(Z["ktx"], f)
                    else:
                        yield fall, k, Z[k]
                if kin is K:
                    if getrennt:
                        yield fall, "c4.m", Z["ktx"].m
                        yield fall, "c4.n", Z["ktx"].n
                        yield fall, "c4.verloren", Z["verloren"]
                        yield fall, "c4.mitteln", mi
                    K = Z["ktx"]


def _k2_summe(sfm, getrennt=False):
    """→ (sha256 über Fall, Feldname und Wert (int64) aller Felder der K2-Folge, Zahl der Felder, Menge der
    Kontextstände n am Eingang, C4-Regel für m' erfüllt)"""
    h = hashlib.sha256()
    zahl, staende, m_gut = 0, set(), True
    c4 = {}
    for fall, feld, wert in _k2_felder(sfm, getrennt):
        if feld.startswith("c4."):
            c4[feld] = np.asarray(wert)
            if feld == "c4.mitteln":              # letzter der vier: m' = verloren ? 0 : (mitteln ? n' : 1)
                soll = np.where(c4["c4.verloren"], 0, c4["c4.n"] if int(wert) else 1)
                m_gut &= bool((c4["c4.m"] == soll).all())
            continue
        if feld == "ein.n":
            staende |= set(int(v) for v in np.asarray(wert))
        h.update(("%s %s " % (fall, feld)).encode())
        h.update(np.ascontiguousarray(np.asarray(wert, dtype=np.int64)).tobytes())
        zahl += 1
    return h.hexdigest(), zahl, staende, m_gut


def selbsttest():
    t_anfang = time.time()
    erg = []

    def melde(punkt, name, gut, text=""):
        erg.append((punkt, bool(gut)))
        print("  %-4s %s %s" % ("gut" if gut else "FEHL", name, text), flush=True)

    def zeit(t0):
        return "(%.1f s)" % (time.time() - t0)

    print("S1 Sender dieser Datei gegen die Vorbilder (ohne Strecke): Steuerbereich = steuer.strom_c, Datenschlitz =")
    print("   schlitz.Schlitz.sende, Systemblock = steuer.strom; Bruchteil der Zeitlage gegen die Phasenrampe am FFT-Fenster")
    rng = np.random.default_rng(1)
    B = 4
    zl, _ = _sende_wort(rng, B, "al3")
    X = np.zeros((B, 20, NFFT), dtype=np.complex128)
    _raster_steuer(X, zl)
    xv, nr = st.strom_c(zl, np.random.default_rng(2))
    x = _zeit(X, np.zeros(B, dtype=np.int64))
    d1 = float(np.abs(x[:, :4 * SYM] - xv[:, nr - 2 * SYM:nr + 2 * SYM]).max())      # SE0 liegt 2 Symbole vor der SREF
    zd, _ = _sende_block(rng, B, 5)
    X = np.zeros((B, 15, NFFT), dtype=np.complex128)
    _raster_schlitz(X, 0, zd)
    d2 = float(np.abs(_zeit(X, np.zeros(B, dtype=np.int64))[:, :14 * SYM] - sf._SL.sende(zd)).max())
    zs, _ = _sende_sb(rng, B)
    X = np.zeros((B, 11, NFFT), dtype=np.complex128)
    _raster_schlitz(X, 0, zs)
    xs, ns = st.strom(zs, "SB", np.random.default_rng(3))
    d3 = float(np.abs(_zeit(X, np.zeros(B, dtype=np.int64))[:, :10 * SYM] - xs[:, ns:ns + 10 * SYM]).max())
    f8 = np.array([1, 3, 5, 7])
    xf = _zeit(X, f8)[:, CP - sf.RUECK:CP - sf.RUECK + NFFT]            # FFT-Fenster des Referenzsymbols
    x0 = _zeit(X, np.zeros(B, dtype=np.int64))[:, CP - sf.RUECK:CP - sf.RUECK + NFFT]
    k = np.fft.fftfreq(NFFT) * NFFT
    d4 = float(np.abs(np.fft.fft(xf, axis=1) - np.fft.fft(x0, axis=1) * np.exp(-2j * np.pi * k[None, :] * f8[:, None] / 512.0)).max())
    melde("S1", "Sender und Bruchteil der Zeitlage", max(d1, d2, d3, d4) < 1e-9,
          "größte Abweichung Steuerbereich %.1e, Datenschlitz %.1e, Systemblock %.1e, Phasenrampe %.1e" % (d1, d2, d3, d4))

    print("S2 Zusatzrauschen der Bandmitte gegen ton_fest.rausch_buckel (gleiche Saat, Länge L_STROM)")
    import ton_fest
    dr, di = ton_fest.rausch_buckel(np.random.default_rng(5), 6, 0.0, 3000.0)
    z = rausch_buckel(np.random.default_rng(5), 6, ton_fest.L_STROM, 0.0) * 3000.0
    melde("S2", "rausch_buckel", np.array_equal(np.round(z.real).astype(np.int64), dr)
          and np.array_equal(np.round(z.imag).astype(np.int64), di), "(%d × %d Werte gleich)" % dr.shape)

    print("K2 Stand vor C4.1 bleibt bitgleich: feste ganzzahlige Folge (Formen 0 … 3 × Mittelung 0/1, Ketten von %d" % K2_T)
    print("   Schlitzen), alle Ergebnisfelder des Stands C3 und der Kontext aus")
    t0 = time.time()
    s_alt, zahl, staende, _ = _k2_summe(sf, False)
    s_neu, zahl2, _, m_gut = _k2_summe(sf, True)
    melde("K2", "a) Kontext ohne m gegen die Prüfsumme des Originals vom 2026-11-29", s_alt == K2_SUMME,
          "%d Felder, Kontextstände n am Eingang %s; sha256 %s…" % (zahl, sorted(staende), s_alt[:16]))
    melde("K2", "b) Kontext mit m = n und Wächter aus: dieselben Felder, m' = verloren ? 0 : (mitteln ? n' : 1)",
          s_neu == s_alt and zahl2 == zahl and m_gut, zeit(t0))

    print("K3 Zählerfolgen (C4-Naht §12 Nr. 9), BS-Ablauf mit Kontext, Stufe 2 bei 20 dB, 8 Verbindungen")
    t0 = time.time()
    B = 8
    R = bs_folge(np.random.default_rng(31), B, 20.0, 12, 1, dict(cfo_streu_hz=200.0), [dict(stufe=2, mitteln=1)],
                 {5: dict(hg_neu=1)})[0]
    folge = ["%d-%d" % (R["n"][t, 0], R["m"][t, 0]) for t in range(12)]
    soll = ["1-1", "2-2", "3-3", "4-4", "5-5", "6-1", "7-2", "8-3", "9-4", "10-5", "11-6", "12-7"]
    einig = all((R["n"][t] == R["n"][t, 0]).all() and (R["m"][t] == R["m"][t, 0]).all() for t in range(12))
    melde("K3", "a) Mittelung ein, hg_neu nach dem 5. Schlitz", folge == soll and einig and not R["blockfehler"].any(),
          "n-m: %s" % " ".join(folge))
    R = bs_folge(np.random.default_rng(32), B, 20.0, 10, 1, dict(cfo_streu_hz=200.0),
                 [dict(stufe=2, mitteln=1, tau_sprung=4)], {6: dict(versatz8=8)})[0]
    me = np.where(R["sprung"] != 0, 0, R["km"])
    melde("K3", "b) Sprung um +8 Achtel im 7. Schlitz, tau_sprung = 4",
          (R["sprung"][6] == 1).all() and R["sprung"].sum() == B and (R["km"][6] == 6).all() and (me[6] == 0).all()
          and (R["m"][6] == 1).all() and (R["n"][6] == 7).all() and (R["m"][7] == 2).all(),
          "Schlitz 7: km %d, sprung %d, m_e %d, danach n-m %d-%d; Schlitz 8: %d-%d; tau8 Schlitz 6/7/8: %d/%d/%d" % (
              R["km"][6, 0], R["sprung"][6, 0], me[6, 0], R["n"][6, 0], R["m"][6, 0], R["n"][7, 0], R["m"][7, 0],
              R["tau8"][5, 0], R["tau8"][6, 0], R["tau8"][7, 0]))
    R = bs_folge(np.random.default_rng(33), B, 20.0, 8, 1, dict(cfo_streu_hz=200.0), [dict(stufe=2, mitteln=0)])[0]
    melde("K3", "c) Mittelung aus: m bleibt 1", (R["m"] == 1).all() and (R["n"][:, 0] == np.arange(1, 9)).all(),
          "n-m: %s" % " ".join("%d-%d" % (R["n"][t, 0], R["m"][t, 0]) for t in range(8)))
    R = bs_folge(np.random.default_rng(34), B, 20.0, 12, 1, dict(cfo_streu_hz=100.0), [dict(stufe=2, mitteln=1)],
                 {4: dict(cfo_hz=FS / SYM)})[0]                         # +3765 Hz = 1/Symboldauer: Mehrdeutigkeit der Steigung
    v = R["verloren"] != 0
    melde("K3", "d) nach „verloren“ m = 0 und n = 0 (Ablage springt im 5. Schlitz um 3765 Hz)",
          (v.sum(0) == 1).all() and (R["m"][v] == 0).all() and (R["n"][v] == 0).all() and (R["m"][-1] >= 3).all(),
          "verloren je Schlitz %s, n-m danach (Verbindung 0): %s %s" % (
              v.sum(1).tolist(), " ".join("%d-%d" % (R["n"][t, 0], R["m"][t, 0]) for t in range(12)), zeit(t0)))
    k1 = kontext(4)
    k1.n[:], k1.m[:], k1.cfr[:], k1.dtheta[:] = 7, 5, 99, 1234
    hg_neu(k1, [1, 2])
    k2 = loeschen(k1.kopie(), np.array([False, False, True, True]))
    melde("K3", "e) Befehle hg_neu, loeschen und kopie()", k1.m.tolist() == [5, 0, 0, 5] and k1.n.tolist() == [7] * 4
          and k2.n.tolist() == [7, 7, 0, 0] and k2.m.tolist() == [5, 0, 0, 0] and k2.cfr.tolist() == [99, 99, 0, 0]
          and k2.dtheta.tolist() == [1234] * 4 and k1.kopie().tau is not k1.tau and sf.Kontext(2).kopie().m is None)

    print("K4 zweite Rauschsumme: Mittel(PUS)/Mittel(PU) auf weißem Rauschen 1 ± 0,02, mit dem Buckel 1/1,24 ± 0,03")
    print("   (Kontext mit Vorwissen n = 1, dtheta = 0: ohne Mischen; zur Auskunft auch der Anfangsschlitz n = 0)")
    t0 = time.time()
    P = pus_probe(np.random.default_rng(41), 4000, 0.0)
    v1 = float(P["PUS"].mean() / P["PU"].mean())
    genau = int(np.abs(P["PUS"] - (11 * P["PUA"]) // 8).max())
    melde("K4", "a) weißes Rauschen, 4000 Referenzen", abs(v1 - 1.0) <= 0.02 and genau <= 2 and (P["PUA"] <= P["PU"]).all(),
          "Verhältnis %.4f; |PUS − ⌊11·PUA/8⌋| höchstens %d" % (v1, genau))
    P = pus_probe(np.random.default_rng(42), 4000, 0.0, buckel=True)
    v2 = float(P["PUS"].mean() / P["PU"].mean())
    P0 = pus_probe(np.random.default_rng(42), 4000, 0.0, buckel=True, vorwissen=False)
    melde("K4", "b) mit dem Buckel BUCKEL_LP3, 4000 Referenzen", abs(v2 - 1 / 1.24) <= 0.03,
          "Verhältnis %.4f (1/1,24 = %.4f); im Anfangsschlitz ohne Signal (zufällige Ablage) %.4f %s" % (
              v2, 1 / 1.24, float(P0["PUS"].mean() / P0["PU"].mean()), zeit(t0)))

    print("K5 Stufe 0 bei −1,5 dB, ruhender Kanal, Ablage je Verbindung ±400 Hz, Steuerbereich und D0 in jedem Unterrahmen")
    print("   auf einem Kontext, 14 Unterrahmen, gezählt ab dem 9.; beide Empfänger auf denselben Strömen")
    t0 = time.time()
    B = 400
    Ro, Rm = ue_folge(np.random.default_rng(51), B, -1.5, 14, [(0,)], dict(cfo_streu_hz=400.0),
                      [dict(mitteln=0, dek_ab=8), dict(mitteln=1, dek_ab=8)])
    fo, fm = int((Ro["blockfehler"][8:, 0] == 1).sum()), int((Rm["blockfehler"][8:, 0] == 1).sum())
    nb = int((Ro["blockfehler"][8:, 0] >= 0).sum())
    melde("K5", "Blockfehler mit Mittelung höchstens ein Drittel", nb >= 600 and 3 * fm <= fo and fo > 0,
          "ohne %d von %d (%.2f %%), mit %d (%.2f %%); Bezug nachfuehrung.tsv: 7,07 %% gegen 0,56 %% %s" % (
              fo, nb, 100.0 * fo / nb, fm, 100.0 * fm / nb, zeit(t0)))

    print("K6 AL3 bei −2,0 dB, Klasse K0, Kontext nur aus der SREF (kein Datenschlitz), 14 Unterrahmen, gezählt ab dem 9.")
    t0 = time.time()
    B = 500
    Ro, Rm = ue_folge(np.random.default_rng(61), B, -2.0, 14, [()], dict(cfo_streu_hz=400.0),
                      [dict(mitteln=0, dek_ab=8), dict(mitteln=1, dek_ab=8)])
    fo, fm = int((Ro["wortfehler"][8:] == 1).sum()), int((Rm["wortfehler"][8:] == 1).sum())
    nb = int((Ro["wortfehler"][8:] >= 0).sum())
    melde("K6", "Wortfehler mit Mittelung der SREF kleiner als ohne", nb >= 2000 and fm < fo,
          "ohne %d von %d (%.2f %%), mit %d (%.2f %%); Bezug steuer_c3.txt: 2781 von 120000 = 2,32 %% ohne %s" % (
              fo, nb, 100.0 * fo / nb, fm, 100.0 * fm / nb, zeit(t0)))

    print("K7 Zeitlagewächter tau_sprung = 4 am UE (nur Steuerbereich), Sprung um +8 Achtel im 9. Unterrahmen")
    t0 = time.time()
    R = ue_folge(np.random.default_rng(71), 200, 25.0, 10, [()], dict(cfo_streu_hz=400.0), dict(mitteln=1, tau_sprung=4),
                 {8: dict(versatz8=8)})
    sp = R["sprung"][:, 0] != 0
    melde("K7", "a) Funktion bei 25 dB: jeder Sprung im selben Schlitz erkannt, sonst keine Auslösung",
          sp[8].all() and sp.sum() == 200 and (R["m"][8, 0] == 1).all(), "(%d von 200)" % int(sp[8].sum()))
    B = 2000
    R = ue_folge(np.random.default_rng(72), B, 0.0, 10, [()], dict(cfo_streu_hz=400.0),
                 dict(mitteln=1, tau_sprung=4, dek_ab=99), {8: dict(versatz8=8)})
    erk = float((R["sprung"][8, 0] != 0).mean())
    melde("K7", "b) Zielwert: bei 0 dB in mindestens 99 % der Verbindungen im selben Schlitz erkannt", erk >= 0.99,
          "erkannt %.1f %% von %d" % (100 * erk, B))
    R = ue_folge(np.random.default_rng(73), B, -2.0, 10, [()], dict(cfo_streu_hz=400.0),
                 dict(mitteln=1, tau_sprung=4, dek_ab=99))
    fa = float((R["sprung"][1:, 0] != 0).mean())
    d = np.abs(np.diff(R["tau8"][:, 0], axis=0))
    melde("K7", "c) Zielwert: ohne Sprung bei −2 dB höchstens 1 % der Schlitze", fa <= 0.01,
          "Fehlauslösungen %.1f %% von %d Schlitzen; Streuung von tau8 %.1f Achtel; Anteil |Differenz| ≥ 6: %.1f %%, ≥ 12:"
          " %.1f %%; einzelne Messung |tau8| > 12 (wahre Zeitlage 0): %.1f %% %s" % (
              100 * fa, 9 * B, float(R["tau8"][:, 0].std()), 100 * float((d >= 6).mean()), 100 * float((d >= 12).mean()),
              100 * float((np.abs(R["tau8"][:, 0]) > 12).mean()), zeit(t0)))

    dauer = time.time() - t_anfang
    print("K8 Laufzeit dieses Selbsttests in einem Prozess")
    melde("K8", "unter 60 s", dauer < 60.0, "%.1f s" % dauer)
    fehl = sorted({p for p, g in erg if not g})
    print("NACHFUEHRUNG_FEST %s %d Prüfungen%s" % ("PASS" if not fehl else "FAIL", len(erg),
                                                    "" if not fehl else " (%d fehlgeschlagen: %s)" % (
                                                        sum(1 for _, g in erg if not g), ", ".join(fehl))))
    return not fehl


def tabelle():
    print("Unterrahmen: %d Symbole × %d = %d Abtastwerte; Strom je Unterrahmen mit RAND = %d davor und dahinter" % (
        SYM_JE_SF, SYM, L_SF, RAND))
    print("DL: SE0, SE1, SE2 in Symbol %s, SREF in %d; Referenz von D0 … D3 in %s; Systemblock: Referenz %d, %d Blocksymbole"
          % (SYM_SE, SYM_SREF, SYM_REF_DL, SYM_REF_SB, N_SB))
    print("UL: Referenz von U0 … U3 in %s (bs_folge sendet U0)" % (SYM_REF_UL,))
    print("Aufträge je DL-Unterrahmen in dieser Reihenfolge auf einem Kontext (Index j der Rückgabefelder): %s" % (
        ", ".join("%d %s" % (j, n) for j, n in enumerate(JOBS))))
    print("  Abtastnummer n0 im Strom: Steuerbereich %d; D0 … D3 %s; Systemblock %d" % (
        RAND + SYM * SYM_SREF, [RAND + SYM * p for p in SYM_REF_DL], RAND + SYM * SYM_REF_SB))
    print("Klassen (maske job_maske[2:0]): %s" % ", ".join("%s %d" % kv for kv in sorted(KLASSE_MASKE.items())))
    print("Steuerwort (Bündelung, Klasse) → (Sendung, Kandidat, Sollwort): %s" % (
        "; ".join("%s %s → %s" % (k[0], k[1], v) for k, v in WORT.items())))
    print("Schalter (Vorgabe = Stand C3): %s" % ", ".join("%s=%r" % kv for kv in SCHALTER_VORGABE.items()))
    print("Strecke (Vorgabe): %s" % ", ".join("%s=%r" % kv for kv in KANAL_VORGABE.items()))
    print("Ereignisse vor einem Unterrahmen: Strecke %s; Befehle %s" % (EREIGNIS_STRECKE, EREIGNIS_BEFEHL))
    print("Felder je Auftrag: %s; je Unterrahmen: wortfehler, blockfehler, sbfehler, da, cfo_hz, versatz8, pegel_db" % (
        ", ".join(FELDER_JE_AUFTRAG)))
    print("Kontext (C4): n u%d, m u%d (sättigt bei %d), tau s%d, tau_sprung 0 … %d Achtel (0 = aus); SHTAB %s" % (
        sf.W_KTX_N, sf.W_KTX_M, sf.KTX_M_MAX, sf.W_KTX_TAU, sf.TAU_SPRUNG_MAX, sf.SHTAB))
    print("  Rauschanteil des Kanalmittels VT[sh_max][m]/256 nach dem Schlitz mit dem Zählerstand m:")
    for s in range(4):
        print("    sh_max %d: %s" % (s, sf.VT[s].tolist()))
    print("zweite Rauschsumme: PUA über die Träger k = %s; PUS = PUA + (PUA >> 2) + (PUA >> 3)" % (
        [sf.TRAEGER[i] for i in sf.UNGERADE_AUSSEN_I],))
    print("K2: Saat %d, %d Schlitze je Kette, Prüfsumme %s" % (K2_SAAT, K2_T, K2_SUMME))


if __name__ == "__main__":
    if "--selbsttest" in sys.argv:
        sys.exit(0 if selbsttest() else 1)
    elif "--tabelle" in sys.argv:
        tabelle()
    elif "--k2-summe" in sys.argv:
        print("%s %d Felder" % _k2_summe(sf, False)[:2])
    else:
        print(__doc__)
