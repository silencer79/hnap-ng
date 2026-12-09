#!/usr/bin/env python3
"""run_slotctl.py – Prüfstand der Ablaufsteuerung ng/rtl/ng_slotctl.v (Arbeitspaket C3.7, Lauf in C3.12) am ECHTEN
hnap_timebase, hnap_symtab, hnap_sync, hnap_rx_ringbuf, hnap_rx_load (mit hnap_nco), hnap_fft64 und hnap_cordic
(fpga_ng/rtl, unverändert), beide Rollen. Lader, FFT und CORDIC samt ihrer Zuteilung (fremd vor eigen) sind wörtlich aus
ng/rtl/ng_rx_slot.v ausgeschnitten (build/inc/lader_c3.vh, cordic_c3.vh); der Arbiter davor (Auftragsregister, wartender
Neustart) ist nach ng_rx_chain.v nachgebildet, bis C3.17 den echten schreibt.

Aufruf (schwere Läufe nur in der Slice, jeder Teil unter 500 s, nacheinander; jeder Teil schreibt ergebnis.txt aus
build/zustand.json neu; gemessen in C3.12 am 2026-11-29: all 136 s, echt 148 s, mutanten1 78 s – neuere Werte nennt
ergebnis.txt in der Zeile „Teile“):
  fpga_ng/tb/run_all.sh -d ng/tb slotctl       (= make all = run_slotctl.py: K1–K4)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/slotctl echt        (K5, K6)
  … mutanten1, mutanten2                                                                               (K7)
  python3 ng/tb/slotctl/run_slotctl.py --trocken
      Selbsttest der Python-Seite ohne Verilator: Vektoren, Kommandos (echt und Zeitraffer), Mitschrift schreiben und
      lesen, Vergleich mit Verfälschungen, Probelauf der Echt-Szenarien mit sync.py, Mutanten-Anker. Letzte Zeile
      TROCKEN PASS|FAIL.
Schalter (Umgebung): SLOTCTL_RX_SLOT=<Datei> nimmt die Ausschnitte der Lader/FFT- und CORDIC-Zuteilung aus einer anderen
  Fassung von ng_rx_slot.v als ng/rtl/ng_rx_slot.v (Vorgabe). C3.12 fuhr mit ng/stand/c2_rtl/ng_rx_slot.v, weil C3.8 die
  lebende Datei gleichzeitig umschrieb; ergebnis.txt nennt die Quelle (K2 und Kopfzeile „Sollwerte“).

Sollwerte: ng/sim/sync_ablauf.py (Rechenvorschrift von ng_slotctl nach ng/fpga/c3_naht.md §3). Der Prüfstand schreibt
jeden Stimulus am Eingang des Prüflings mit (Zeit t = t_abs[31:0] im Takt, in dem der Prüfling den Puls übernimmt; die
wirksame Epoche aus rx_jump der Zeitbasis); zu dieser Mitschrift rechnet sync_ablauf.spiele das Soll. Verglichen werden
je Ereignisart Inhalt und Reihenfolge (Symbolereignisse mit der Zeit t), die Zeitmarken der übrigen Ereignisse auf ± 1
Abtastwert und je Stimulus die Register (SYNC_ST, sync_*, Zählerstände), soweit zwischen Stimulus und Zustandszeile kein
tb_stb lag. In den Vektorfällen muss der mitgeschriebene Stimulus dem vorgegebenen gleichen.

Läufe
  Vektorfälle    ng/tb/slotctl/vek aus sync_ablauf.py --vektoren (fehlt der Satz, wird er nach build/vek erzeugt): am
                 echten hnap_timebase im Raster 128, Ausgänge von hnap_sync vom Kommandotreiber (Pulse 6 Takte nach
                 tb_stb); drei davon auch im Raster 390/391
  Zusatzfälle    ue_e10 (Epochenbefehl 12 Takte vor dem nächsten Abtastwert: die Epoche wirkt erst ab t + 2, bei t + 1
                 beginnt im alten Raster ein Symbol – E10), ue_sperre (Verlust und neuer Fang, dessen erstes Ereignis
                 dieselbe Symbolnummer trägt wie das letzte davor – E7; im Zeitraffer dazu ein zweiter Symbolbeginn im
                 selben Symbol: die Sperre gegen doppelte Ereignisse), bs_neu (ng_sync_neu an der BS ohne Wirkung);
                 nur im Zeitraffer: ue_ueberlauf (Abtastnummern über 2^32 und 2^33: Erweiterung von epoch_t nach unten
                 und oben, Suchfenster modulo 2^32), ue_halt31 (33 Rahmen ohne Akquisition bei halt = 31: kein Verlust);
                 seit C3.12: ue_spruenge (fester Zufall: 12 neue Fänge an beliebiger Lage und Neusuchen mit
                 d = −63 … +63, Meldung 1 … 70 Abtastwerte nach s, ein Teil mit Wirkung erst ab t + 2 – die Zeitlinie
                 des Modells gegen das echte hnap_timebase), ue_gleich, ue_gleich_sym, bs_gleich (Stimulus einen Takt
                 vor, im Takt von und einen Takt nach tb_stb: der Tick geht vor, sy_start_n = t + 63 zeigt die Zeit, mit
                 der der Prüfling rechnet; st_req und ra_stb hinter einer anderen Sache)
  Zeitraffer     alle Vektor- und Zusatzfälle noch einmal mit der Zeitlinie aus dem Modell (Kommando TICK statt
                 hnap_timebase, nur die Abtastwerte mit Besonderheit) – Sekunden; damit laufen auch die Mutanten
  Echtläufe      hnap_sync echt auf einem Abtaststrom mit Sync-Folgen (S0A, S0B, S1 wie hnap_ofdm_tx, Rauschen, Es/N0
                 15 dB): UE mit erstem Fang, angenommener Neusuche bei verschobener Folge (+2, −3), Rahmen ohne Folge
                 (Freilauf), Folge 9 Abtastwerte daneben (verworfen), Verlust nach halt + 1 Rahmen, Wiederfinden,
                 Vorwert des CFO-Filters aus dem Kontext, Abbruch des Stroms; BS mit RA-Bursts bei rach_timing 14, 0, 35,
                 −10, 60 (Auftrag), 100 und −40 (außerhalb) und einem Fenster ohne Burst. Raster 128 ohne und mit
                 Aufträgen des Schlitz-Nachbilds am eigenen Laderanschluss und des CORDIC-Nachbilds, Raster 390/391 kurz.
                 Akquisitionen (s, Frequenzwort, E) gegen fpga/model/hnap_fxp/sync.py (über sync_messung.Detektor),
                 Suche für Suche auf den sy_start der Mitschrift (sync_vergleich).

Prüfpunkte (jeder zählt in checks):
  K1  verilator --lint-only -Wall wie im Zusammenbau (-y ng/rtl -y fpga_ng/rtl) für ng_slotctl: Exit 0, keine Meldung
  K2  Selbsttest des Modells; Vektorsatz gelesen, Solldateien = Modell, Rechenbeispiele der Naht §15 Nr. 7; Zusatzfälle
      gebaut; Lader- und CORDIC-Zuteilung aus ng_rx_slot.v ausgeschnitten
  K3  Verilator-Bau tb_slotctl
  K4  Vektor- und Zusatzfälle am echten hnap_timebase (Raster 128) und im Zeitraffer: Summenzeile PASS (Protokoll:
      st_valid/st_ent, kein doppeltes Symbolereignis, epoch_err, Zeitgrenze), Stimulus wie vorgegeben, je Ereignisart
      Ereignisse = Modell, Register = Modell; E10 am echten hnap_timebase beobachtet; st_req genau 4 Takte nach tb_stb,
      epoch_stb/ra_stb genau 6 Takte nach sy_acq, beim Zusammentreffen im Takt höchstens ST_REQ_MAX bzw. ACQ_MAX
  K5  (Teil echt) Echtläufe UE und BS, Raster 128 und 390/391, ohne und mit Nachbar-Aufträgen: Summenzeile, Ereignisse
      und Register = Modell auf dem mitgeschriebenen Stimulus, je Suche Akquisition = sync.py, Abdeckung des Szenarios
      (angenommen, verworfen, Freilauf, Verlust, Gewinn, RA mit Auftrag und außerhalb), Nachbar-Aufträge bedient;
      Vektorfälle im Raster 390/391
  K6  (Teil echt) Zeit: Naht §11 Y5 – ra_stb nach dem Abtastwert s der RA-Akquisition, frei und hinter Nachbar-Aufträgen
      (Soll: höchstens Y5_NAHT + ACQ_MAX = 2 686 Takte, die Erwartung der Naht samt dem Ablauf von ng_slotctl; die
      Reserve bis zum vollständigen Referenzfenster s + 67 wird daneben genannt); tb_stb → st_req 4 Takte; gemessene
      Takte je Abschnitt (Abschnitt „Zeiten“ von ergebnis.txt, dazu die Tabelle aus dem Teil all)
  K7  (Teile mutanten1/mutanten2) Mutanten im Zeitraffer, der Fall ue_gleich dazu am echten hnap_timebase (nur dort
      treffen Puls und tb_stb im selben Takt zusammen): jede muss in mindestens einem Lauf erkannt werden. Eine
      Mutante, die nicht übersetzt, gilt als NICHT erkannt (bis C3.12 zählte der Baufehler als erkannt – zwei Mutanten
      mit kaputtem Ersatztext hatten deshalb nie etwas geprüft)
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT slotctl PASS checks=<n> failed=0  (bzw. FAIL).
Danach Baureste löschen: obj_dir, erzeugte Vektoren in build/, alle Dateien über 1 MB in build/.
"""
import concurrent.futures
import datetime
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
HNAP = os.path.abspath(os.path.join(NG, ".."))
FN = os.path.join(HNAP, "fpga_ng")
RTL = os.path.join(NG, "rtl")
ROM = os.path.join(RTL, "rom")
FROM = os.path.join(FN, "rtl", "rom")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(HERE, "vek")             # Vektorsatz aus C3.2 (sync_ablauf.py --vektoren)
VEKB = os.path.join(B, "vek")               # Ersatz, wenn VEK fehlt
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
ZUSTAND = os.path.join(B, "zustand.json")
TB = os.path.join(HERE, "tb_slotctl.v")
DUT = os.path.join(RTL, "ng_slotctl.v")
# Quelle der Ausschnitte (Lader/FFT- und CORDIC-Zuteilung): Vorgabe der lebende Baum; SLOTCTL_RX_SLOT=<Datei> nimmt eine
# andere Fassung von ng_rx_slot.v (C3.12: ng/stand/c2_rtl/ng_rx_slot.v, solange C3.8 die lebende Datei umschreibt)
SLOT = os.path.abspath(os.environ.get("SLOTCTL_RX_SLOT") or os.path.join(RTL, "ng_rx_slot.v"))
SYMTAB = os.path.join(ROM, "symtab_ng3.hex")
LADER_ANF = "    // ================================================================== Lader + FFT mit Zuteilung"
LADER_END = "    // Weichen: Rohwerte und der FFT-Ausgang des Referenzsymbols an ng_ref_est, Datensymbole an ng_eq"
CORDIC_ANF = "    // ================================================================== CORDIC mit Zuteilung"
CORDIC_END = "    // ================================================================== Teiler mit Zuteilung"
AUFRUF = ("fpga_ng/tb/run_all.sh -d ng/tb slotctl (= make all, K1–K4); in der Slice nacheinander: make -C ng/tb/slotctl "
          "echt (K5, K6), mutanten1, mutanten2 (K7)")
JOBS = 4                            # Verilator -j beim Hauptbau
SIM_JOBS = 2                        # Simulationen nebeneinander (Plan §5.3: höchstens zwei)
MUT_JOBS = 4                        # Mutanten nebeneinander, je -j 1 (zusammen 4 Übersetzer; Läufe im Zeitraffer)
OFF = 4                             # Kommando OFF Takte nach tb_stb ausführen: der Puls liegt 6 Takte nach tb_stb an
CW, MAXCMD, MAXSTROM = 8, 65536, 524288
DUENN = 3000                        # Zeitraffer: ab so vielen Ticks je Schritt entfallen die ohne Ereignis
ES_DB = 15.0                        # Echtläufe: Es/N0 der Sync-Folgen
VERZUG = 12                         # Probelauf: Abtastwerte vom Akzeptanzindex bis zur Meldung
Y5_NAHT = 2674                      # Naht §11 Y5: Akquisition gemeldet nach höchstens 1 707 + 967 Takten
ST_REQ_MAX = 9                      # st_req nach tb_stb, wenn der Ablauf gerade eine andere Sache bearbeitet: 4 + längste
#                                     Sache, nach der noch ein Symbolereignis kommt (verworfen ohne Verlust: Q_A0 … Q_A3,
#                                     Q_V0, Q_V1, eingetroffen einen Takt vor tb_stb) – gemessen 9 (K4, ue_gleich_sym)
ACQ_MAX = 12                        # epoch_stb/ra_stb nach sy_acq hinter einem Tick: 6 + Q_T (+ Q_S1 … Q_S3 bei sym 48,
#                                     E3) und der Sperrtakt der Vorrechnung – gemessen 9 (K4, bs_gleich), gerechnet 12
RASTER_390 = ("ue_naht15_verworfen", "ue_epoche_sf62", "bs_rx_en", "ue_e10")    # Fälle auch im Raster 390/391
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
sys.path.insert(0, os.path.join(HNAP, "fpga", "model"))
import sync_ablauf as sa            # noqa: E402

M32, M48 = sa.M32, sa.M48
SYM, RAHMEN = sa.SYM, sa.RAHMEN
OPK = {"lauf": 0, "akq": 1, "ende": 2, "det": 3, "s1fehl": 4, "neu": 5, "rx_en": 6, "reg": 7, "ktx": 8, "abbruch": 9}
C_TICK = 10
I_OP = {"LAUF": "lauf", "AKQ": "akq", "ENDE": "ende", "DET": "det", "S1F": "s1fehl", "NEU": "neu", "RXEN": "rx_en",
        "REG": "reg", "KTX": "ktx", "ABBR": "abbruch"}
OP_I = {v: k for k, v in I_OP.items()}
E_ART = {"SYM": "sym", "START": "start", "STOP": "stop", "EPO": "epoche", "RA": "ra", "AKQ": "akq", "GEW": "gewinn",
         "VERL": "verlust", "ZAEHL": "zaehl"}
ART_E = {v: k for k, v in E_ART.items()}
EREIGNISSE = ("sym", "start", "stop", "epoche", "ra", "akq", "gewinn", "verlust", "zaehl")
ARTEN = [("sym", "Symbolereignisse (t, cur_base, Rahmen, sf, sym)"),
         ("start", "sy_start (sy_start_n, sy_lim_en, sy_lim_n, sy_cfo_filt_en, sy_cfo_prev)"),
         ("stop", "sy_stop"), ("epoche", "Epochenbefehl (epoch_t, 48 bit)"),
         ("ra", "ra_stb (ra_n0, ra_frame, ra_timing, ra_cfo)"), ("akq", "ev_acq"), ("gewinn", "ev_gain"),
         ("verlust", "ev_loss"), ("zaehl", "Zählerpulse cnt_sy[0 … 4]"),
         ("zeit", "Zeitmarken der Ereignisse (außer sym) auf ± 1 Abtastwert"),
         ("zustand", "Register je Stimulus (SYNC_ST, sync_t, sync_e, sync_cfo, sync_cfo_roh, Zähler)")]
Z_FELDER = ("zustand", "synced", "synced_once", "frei", "dt", "dt_abgel", "letzte", "sync_st", "sync_t", "sync_e",
            "sync_cfo", "sync_cfo_roh", "n_akq", "n_frei", "n_abgel", "n_verlust", "n_det", "n_s1fehl")
pruef = []                          # (K, Name, ok, Messwert)


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    print("%-4s %-78s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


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


def kopf_voll(kopf):
    k = dict(sa.KOPF_VORGABE)
    k.update(kopf)
    return k


# ---------------------------------------------------------------------------------------------------- Vektoren
def fallend(schritte):
    """Zahl der Schritte, deren Zeit vor der des vorigen liegt (nach abbruch zählt die Zeit neu ab 0). Das Vektorformat
    verlangt aufsteigende Zeiten („ein Stimulus mit der Zeit t wirkt im Abtastwert t“); der Prüfstand kann nur
    vorwärts. Bis 2026-11-29 lief im Vektorfall bs_bereich eine Zeit zurück (det bei b48 + 200 vor der Akquisition
    „bei b48 + 144“; in sync_ablauf.py behoben, det jetzt bei b48 + 100) – seither ist jede fallende Zeit ein Fehler
    des Vektorsatzes (K2), der Prüfstand verschiebt nichts mehr."""
    vor, n = 0, 0
    for op, t, _ in schritte:
        if t < vor:
            n += 1
        vor = 0 if op == "abbruch" else t
    return n


def lies_vek(ordner):
    """Vektorsatz von sync_ablauf.schreibe_vektoren → Liste von Fällen (dict name, inhalt, kopf, schritte, soll);
    n_norm = Zahl der Schritte mit einer Zeit vor dem vorigen Schritt (muss 0 sein, K2)"""
    faelle = []
    for z in open(os.path.join(ordner, "faelle.txt"), encoding="utf-8"):
        w = z.split()
        if len(w) < 2 or w[0].startswith("#"):
            continue
        p = os.path.join(ordner, w[0])
        kopf, roh = sa.lies_stimulus(os.path.join(p, "stim.txt"))
        schritte, n_norm = [(op, t, tuple(a)) for op, t, a in roh], fallend(roh)
        soll = [s.strip() for s in open(os.path.join(p, "soll.txt"), encoding="utf-8")
                if s.strip() and not s.startswith("#")]
        faelle.append(dict(name=w[0], inhalt=z.split("–", 1)[1].strip() if "–" in z else "", kopf=kopf, schritte=schritte,
                           soll=soll, dups=[], nur_raffer=False, n_norm=n_norm, datei_gleich=sa.spiele(kopf, roh)[0] == soll,
                           takt={}, echt_mut=False))
    return faelle


class Bau:
    """baut einen Zusatzfall am laufenden Modell (nur über die öffentliche Schnittstelle von sync_ablauf)"""

    def __init__(self, name, inhalt, nur_raffer=False, echt_mut=False, **kopf):
        self.name, self.inhalt, self.nur_raffer, self.echt_mut = name, inhalt, nur_raffer, echt_mut
        self.kopf = kopf_voll(kopf)
        self.m = sa.Ablauf(**self.kopf)
        self.schritte = []
        self.dups = []
        self.takt = {}              # Schrittnummer → (Abtastwert des Kommandos, Takte neben dem nächsten tb_stb)

    def tu(self, op, t, *a):
        self.schritte.append((op, t, tuple(a)))
        sa.wende_an(self.m, op, t, a)
        ev = list(self.m.ereignisse)
        del self.m.ereignisse[:]
        return ev

    def tu_takt(self, op, t_cmd, dc, *a):
        """Stimulus, dessen Puls am echten hnap_timebase dc Takte neben tb_stb des Abtastwerts t_cmd + 1 liegt (0: im
        selben Takt, −1: einen Takt davor, +1: einen danach; nur im festen Raster). Seine Zeit ist t_cmd bei dc < 0,
        sonst t_cmd + 1: der Tick eines Abtastwerts geht einem Stimulus desselben Takts vor (Modell, „Zeit und
        Reihenfolge“). Im Zeitraffer ein Stimulus wie jeder andere."""
        self.takt[len(self.schritte)] = (t_cmd, dc)
        return self.tu(op, t_cmd if dc < 0 else t_cmd + 1, *a)

    def akq(self, s, verzug=5, cfo=0x00123456, e=0x12345678, wirk=None):
        t = s + verzug
        return self.tu("akq", t, s & M32, cfo, e, t + 1 if wirk is None else wirk)

    def bis48(self, nach=4):
        """bis zum nächsten Suchbeginn (sf 0, sym 48), Zustandszeile nach Abtastwerte später → Zeit des Suchbeginns"""
        m = self.m
        m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
        del m.ereignisse[:]
        assert m.z in (sa.Z_NEUSUCHE, sa.Z_RASUCHE), "kein Suchbeginn in zwei Rahmen (%s)" % self.name
        t48 = m.t
        self.tu("lauf", t48 + nach)
        return t48

    def fall(self):
        soll, _ = sa.spiele(self.kopf, self.schritte)
        assert fallend(self.schritte) == 0, "%s: Zeiten fallen" % self.name
        return dict(name=self.name, inhalt=self.inhalt, kopf=self.kopf, schritte=list(self.schritte), soll=soll,
                    dups=list(self.dups), nur_raffer=self.nur_raffer, n_norm=0, datei_gleich=True,
                    takt=dict(self.takt), echt_mut=self.echt_mut)


def zusatzfaelle():
    """Fälle, die der Vektorsatz nicht enthält (Kopf, „Zusatzfälle“)"""
    aus = []
    T = 1 << 32

    # ---- E10: der Epochenbefehl wirkt erst ab t + 2, bei t + 1 beginnt im alten Raster ein Symbol
    b = Bau("ue_e10", "erster Fang, Epoche wirkt ab t + 2: der Symbolbeginn des alten Rasters bei t + 1 wird übergangen (E10)")
    b.tu("lauf", 0)
    t = 68 * 300 - 1
    ev = b.tu("akq", t, t - 5, 0x00022222, 0x222, t + 2)
    ev += b.tu("lauf", t + 3 * SYM)
    assert [e[1] for e in ev if e[0] == "sym"][0] == t - 4 + SYM, "ue_e10: erstes Symbolereignis nicht SF0/63"
    t48 = b.bis48()
    b.akq(t48 + 951)
    b.tu("lauf", b.m.t + SYM)
    aus.append(b.fall())

    # ---- E7 und Sperre: Verlust, neuer Fang 70 Abtastwerte später – wieder SF0/63 desselben Rahmens
    b = Bau("ue_sperre", "ng_sync_neu nach SF0/63, neuer Fang: erstes Ereignis wieder SF0/63 desselben Rahmens (E7); im "
            "Zeitraffer davor ein zweiter Symbolbeginn im selben Symbol (Sperre)")
    b.tu("lauf", 0)
    ev = b.akq(20000)
    ev += b.tu("lauf", 20069 + 7)
    b.dups.append(20076)
    ev += b.tu("neu", 20078)
    ev += b.tu("akq", 20169, 20138, 0x00033333, 0x333, 20170)
    ev += b.tu("lauf", 20169 + 3 * SYM)
    sy = [e[3:] for e in ev if e[0] == "sym"]
    assert len(sy) >= 2 and sy[0] == sy[1] and sy[0][1:] == (0, 63), "ue_sperre: kein gleiches Symbolereignis nach dem Fang"
    aus.append(b.fall())

    # ---- BS: ng_sync_neu ohne Wirkung
    b = Bau("bs_neu", "ng_sync_neu an der BS in Zustand 4 und 5: ohne Wirkung", rolle="bs", rx_offset=-4576)
    b.tu("lauf", 0)
    b.tu("neu", 500)
    t48 = b.bis48()
    assert t48 == 1000, "bs_neu: b48 = %d" % t48
    b.tu("neu", t48 + 100)
    b.akq(t48 + sa.RT_OFF + 3, cfo=0x00004444)
    b.tu("lauf", b.m.t + 2 * SYM)
    aus.append(b.fall())

    # ---- Abtastnummern über 2^32 und 2^33 (nur Zeitraffer, Modell im Betrieb nur48)
    b = Bau("ue_ueberlauf", "Fang mit s vor 2^32, gemeldet danach (epoch_t[47:32] − 1), Neusuche bei t_abs[47:32] = 1, "
            "Fang mit s + 1 = 2^33 (epoch_t[47:32] + 1); nur Ereignisse von (sf 0, sym 48)", nur_raffer=True, nur48=True)
    b.tu("lauf", 0)
    b.tu("lauf", T - 40000)
    ev = b.tu("akq", T + 5, (T - 16) & M32, 0x00011111, 0x111, T + 6)
    assert ("epoche", T + 5, T - 15) in ev, "ue_ueberlauf: Epoche 1"
    for d in (1, 0):
        t48 = b.bis48()
        t = t48 + 960
        ev = b.tu("akq", t, (t48 + 951 + d) & M32, 0x00055555, 0x555, t + 1)
        assert ("epoche", t, t48 + 952 + d) in ev and t48 > T, "ue_ueberlauf: Epoche der Neusuche"
    t48 = b.bis48()
    b.tu("ende", t48 + 1040)
    b.tu("rx_en", b.m.t + 2000, 0)
    b.tu("lauf", 2 * T - 60000)
    b.tu("rx_en", 2 * T - 50000, 1)
    ev = b.tu("akq", 2 * T - 3, M32, 0x00066666, 0x666, 2 * T - 2)
    assert ("epoche", 2 * T - 3, 2 * T) in ev, "ue_ueberlauf: Epoche 3"
    t48 = b.bis48()
    b.akq(t48 + 951)
    t48 = b.bis48()
    b.tu("ende", t48 + 1040)
    aus.append(b.fall())

    # ---- E8: halt = 31 verliert nie durch Freilauf (nur Zeitraffer: 35 Rahmen)
    b = Bau("ue_halt31", "halt 31: 33 Rahmen ohne Akquisition, frei hält bei 31, kein Verlust (E8); dann angenommen",
            nur_raffer=True, halt=31)
    b.tu("lauf", 0)
    b.akq(30000)
    for _ in range(33):
        t48 = b.bis48()
        b.tu("ende", t48 + 1040)
    assert b.m.frei == 31 and b.m.synced == 1, "ue_halt31"
    t48 = b.bis48()
    b.akq(t48 + 950)
    b.tu("lauf", b.m.t + SYM)
    aus.append(b.fall())

    # ---- Zeitlinie über viele Sprünge (fester Zufall): die Empfangszeitlinie des Modells gegen das echte
    #      hnap_timebase – große Sprünge (neuer Fang an beliebiger Lage: Rahmenzählung, Symbolbeginn nur bei smp 0)
    #      und kleine (Neusuche mit d = −63 … +63, gemeldet vor, in und nach dem alten SF0/62; ein Teil der Befehle
    #      so spät im Abtastwert, dass die Epoche erst ab t + 2 wirkt)
    import random
    rng = random.Random(20261129)
    b = Bau("ue_spruenge", "fester Zufall: 12 neue Fänge an beliebiger Lage (großer Sprung) und Neusuchen mit d = −63 … "
            "+63 bei fenster 63, Meldung 1 … 70 Abtastwerte nach s, ein Teil mit Wirkung erst ab t + 2", fenster=63)
    b.tu("lauf", 0)
    n_klein = n_spaet = 0
    for _ in range(12):
        s = b.m.t + rng.randrange(600, 6000)
        tm = s + rng.randrange(8, 14)
        spaet = rng.random() < 0.3
        n_spaet += spaet
        b.tu("akq", tm, s & M32, 0x00100000 + s, 0x1000 + s, tm + (2 if spaet else 1))
        b.tu("lauf", tm + rng.randrange(1, 4) * SYM + rng.randrange(SYM))
        for _ in range(rng.choice((0, 1, 1, 2))):
            t48 = b.bis48()
            d = rng.randrange(-63, 64)
            s = t48 + 951 + d
            tm = s + rng.choice((1, 2, 5, 9, 12, 30, 70))
            spaet = d != 0 and rng.random() < 0.3
            n_spaet += spaet
            n_klein += 1
            ev = b.tu("akq", tm, s & M32, 0x00200000 + s, 0x2000 + s, tm + (2 if spaet else 1))
            assert any(e[0] == "epoche" for e in ev), "ue_spruenge: Neusuche nicht angenommen"
            b.tu("lauf", tm + 2 * SYM + rng.randrange(SYM))
        b.tu("neu", b.m.t + rng.randrange(1, 300))
    assert n_klein >= 8 and n_spaet >= 4, "ue_spruenge: %d kleine Sprünge, %d späte Befehle" % (n_klein, n_spaet)
    aus.append(b.fall())

    # ---- Zusammentreffen im Takt (nur am echten hnap_timebase im festen Raster von Bedeutung): Puls einen Takt vor,
    #      im Takt von und einen Takt nach tb_stb. Der Tick geht vor; sy_start_n der freien Suche = t + 63 zeigt, mit
    #      welcher Zeit der Prüfling den Stimulus bearbeitet hat.
    b = Bau("ue_gleich", "ng_sync_neu (Zustand 2) und rx_en = 1 (Ruhe) einen Takt vor, im Takt von und einen Takt nach "
            "tb_stb: sy_start_n = t + 63 mit der Zeit des Stimulus (der Tick geht vor)", echt_mut=True)
    b.tu("lauf", 0)
    for dc in (-1, 0, 1):
        b.akq(b.m.t + 2500)
        ev = b.tu_takt("neu", b.m.t + 700, dc)
        assert [e[2] for e in ev if e[0] == "start"] == [b.m.t + 63], "ue_gleich: neu"
    for dc in (-1, 0, 1):
        b.tu("rx_en", b.m.t + 300, 0)
        ev = b.tu_takt("rx_en", b.m.t + 200, dc, 1)
        assert [e[2] for e in ev if e[0] == "start"] == [b.m.t + 63], "ue_gleich: rx_en"
    b.akq(b.m.t + 2500)
    b.tu("lauf", b.m.t + 2 * SYM)
    aus.append(b.fall())

    b = Bau("ue_gleich_sym", "Akquisition der Neusuche einen Takt vor tb_stb von SF0/63: angenommen und verworfen ohne "
            "Verlust (das Symbolereignis wartet auf den Ablauf); bei halt 0 ENDE und verworfene Akquisition im Takt "
            "von tb_stb: Verlust, sy_start_n = t + 63")
    b.tu("lauf", 0)
    b.akq(9000)
    t48 = b.bis48()
    tt = t48 + 1020                                 # Beginn von SF0/63
    ev = b.tu_takt("akq", tt - 1, -1, (t48 + 951) & M32, 0x00300000, 0x3000, tt)            # d = 0: kein Sprung
    assert any(e[0] == "epoche" for e in ev), "ue_gleich_sym: nicht angenommen"
    ev = b.tu("lauf", tt + 2 * SYM)
    assert [e[1] for e in ev if e[0] == "sym"][0] == tt, "ue_gleich_sym: kein Symbolbeginn im Abtastwert nach der Meldung"
    t48 = b.bis48()
    tt = t48 + 1020
    ev = b.tu_takt("akq", tt - 1, -1, (t48 + 951 + 9) & M32, 0x00310000, 0x3100, tt)        # d = +9: verworfen
    assert ("zaehl", tt - 1, 1) in ev and b.m.synced, "ue_gleich_sym: nicht verworfen"
    b.tu("lauf", tt + 2 * SYM)
    b.tu("reg", b.m.t + 10, 0, 4, 1)                # halt 0
    t48 = b.bis48()
    ev = b.tu_takt("ende", t48 + 1040, 0)
    assert [e[2] for e in ev if e[0] == "start"] == [t48 + 1041 + 63], "ue_gleich_sym: ende"
    b.akq(b.m.t + 3000)
    t48 = b.bis48()
    ev = b.tu_takt("akq", t48 + 965, 0, (t48 + 951 + 9) & M32, 0x00320000, 0x3200, t48 + 967)
    assert [e[2] for e in ev if e[0] == "start"] == [t48 + 966 + 63], "ue_gleich_sym: verworfen mit Verlust"
    b.tu("lauf", b.m.t + 300)
    aus.append(b.fall())

    b = Bau("bs_gleich", "RA-Akquisition im Takt von tb_stb (ra_stb wartet auf den Tick) und einen Takt davor, ENDE im "
            "Takt von tb_stb", rolle="bs")
    b.tu("lauf", 0)
    t48 = b.bis48()
    tt = t48 + sa.RT_OFF + 20 + 5
    ev = b.tu_takt("akq", tt, 0, (t48 + sa.RT_OFF + 20) & M32, 0x00007777, 0x7700, tt + 2)
    assert any(e[0] == "ra" and e[4] == 20 for e in ev), "bs_gleich: kein Auftrag"
    b.tu("lauf", b.m.t + SYM)
    t48 = b.bis48()
    tt = t48 + sa.RT_OFF - 16 + 5
    ev = b.tu_takt("akq", tt, -1, (t48 + sa.RT_OFF - 16) & M32, 0x00008888, 0x8800, tt + 1)
    assert any(e[0] == "ra" and e[4] == -16 for e in ev), "bs_gleich: kein Auftrag am Rand"
    t48 = b.bis48()
    b.tu_takt("ende", t48 + 1040, 0)
    assert b.m.letzte == sa.L_KEINE, "bs_gleich: ende"
    b.tu("lauf", b.m.t + SYM)
    aus.append(b.fall())
    return aus


def naht15(faelle):
    """Rechenbeispiele der Naht §15 Nr. 7 in den Solldateien → Liste (Name, ok)"""
    nm = {f["name"]: soll_zerlegen(f["soll"]) for f in faelle}
    aus = []

    def hat(fall, art, test):
        return fall in nm and any(test(e) for e in nm[fall][0][art])
    aus.append(("b48 100 000 → sy_start_n 100 000, sy_lim_n 101 087",
                hat("ue_naht15_angenommen", "start", lambda e: e[1:4] == [100000, 1, 101087])))
    aus.append(("s 100 952 → epoch_t 100 953", hat("ue_naht15_angenommen", "epoche", lambda e: e[1] == 100953)))
    aus.append(("dt 1 nach der Annahme", "ue_naht15_angenommen" in nm and any(
        z[5] == 1 and z[7] == 1 for z in nm["ue_naht15_angenommen"][1].values())))
    aus.append(("s 100 990 → verworfen, dt_abgel 39, frei 1", "ue_naht15_verworfen" in nm and any(
        z[6] == 39 and z[7] == 2 and z[4] == 1 for z in nm["ue_naht15_verworfen"][1].values())))
    aus.append(("BS s 200 353 → rach_timing 14, ra_n0 200 354",
                hat("bs_naht15", "ra", lambda e: e[1] == 200354 and e[3] == 14)))
    aus.append(("BS s 200 500 → rach_timing 161, kein Auftrag", "bs_naht15" in nm and any(
        z[6] == 127 and z[7] == 2 for z in nm["bs_naht15"][1].values()) and len(nm["bs_naht15"][0]["ra"]) == 1))
    return aus


# ---------------------------------------------------------------------------------------------------- Kommandos
def kommandos(schritte, cps=128, takt=None):
    """Stimulus → Kommandos für den Lauf am echten hnap_timebase (je Kommando Art, t, Takte nach tb_stb, a0 … a3).
    Eine Akquisition mit wirk ≥ t + 2 kommt 12 Takte vor dem nächsten Abtastwert (die Epoche wirkt dann erst ab t + 2).
    takt (Bau.tu_takt): Schrittnummer → (t_cmd, dc): das Kommando wartet auf den Abtastwert t_cmd, sein Puls liegt
    cps + dc Takte nach dessen tb_stb, also dc Takte neben dem nächsten (der Treiber braucht 2 Takte)."""
    spaet = (cps or 390) - 12
    aus = []
    for nr, (op, t, a) in enumerate(schritte):
        if takt and nr in takt:
            assert cps, "Fälle mit Takt-Vorgabe laufen nur im festen Raster"
            tc, dc = takt[nr]
            f = tuple(a[:3]) if op == "akq" else tuple(a)
            aus.append((OPK[op], tc, cps - 2 + dc) + f + (0,) * (4 - len(f)))
        elif op == "akq":
            wirk = a[3] if len(a) > 3 and a[3] is not None else t + 1
            aus.append((OPK[op], t, spaet if wirk >= t + 2 else OFF, a[0], a[1], a[2], 0))
        else:
            aus.append((OPK[op], t, OFF) + tuple(a) + (0,) * (4 - len(a)))
    return aus


def raffer_kommandos(kopf, schritte, dups=()):
    """Stimulus → Kommandos für den Zeitraffer: das Modell rechnet die Zeitlinie (Zeitbasis.tick), jeder gerechnete
    Tick wird ein Kommando TICK; dazu ein Tick ohne Symbolbeginn am Abtastwert jedes Schritts (der Prüfling nimmt als
    Zeit eines Stimulus t_abs des letzten Ticks) und am Abtastwert nach jeder Akquisition (E10). Hat ein Schritt mehr
    als DUENN Ticks, entfallen die ohne Ereignis des Modells (bis auf die ersten und letzten vier).
    dups: Zeiten von lauf-Schritten, an denen der Tick einen zweiten Symbolbeginn im laufenden Symbol trägt."""
    m = sa.Ablauf(**kopf_voll(kopf))
    rec = []
    orig = m.zb.tick

    zus = dict(ab=0)                # 1: der nächste Tick ist der erste nach einem Abbruch (kommt mit ng_abbruch)

    def tick(t):
        n0 = len(m.ereignisse)
        f, p = orig(t)
        rec.append((t, 1 if f else 0, p, zus["ab"], n0))
        zus["ab"] = 0
        return f, p
    m.zb.tick = tick

    def tick_cmd(t, f, p, ab):
        rahmen, sf, sym, smp = sa.Zeitbasis.teile(p)
        return (C_TICK, 0, 0, t & M48, (ab << 1) | f, rahmen & 0xFFFF, (sf << 13) | (sym << 7) | smp)
    cmds = []
    t_dut = None                    # Zeit des letzten Ticks am Prüfling
    pflicht = None                  # Abtastwert nach einer Akquisition: braucht einen Tick
    dupset = set(dups)
    n_tick = 0
    for op, t, a in schritte:
        del rec[:]
        p_pfl = m.zb.lage(pflicht) if pflicht is not None and t >= pflicht else None
        m.lauf(t)
        n_ev = [r[4] for r in rec] + [len(m.ereignisse)]
        liste = []
        for i, r in enumerate(rec):
            if len(rec) > DUENN and not (n_ev[i + 1] > n_ev[i] or r[3] or i < 4 or i >= len(rec) - 4):
                continue
            liste.append(r[:4])
        if p_pfl is not None:
            if not any(r[0] == pflicht for r in rec):
                liste.append((pflicht, 0, p_pfl, 0))
            pflicht = None
        liste.sort(key=lambda r: r[0])
        for r in liste:
            cmds.append(tick_cmd(*r))
            t_dut = r[0]
            n_tick += 1
        assert not (t in dupset and any(r[0] == t for r in rec)), "dup fällt auf einen Tick des Modells"
        if t >= 0 and t_dut != t:
            cmds.append(tick_cmd(t, 1 if t in dupset else 0, m.zb.lage(t), 0))
            t_dut = t
            n_tick += 1
        if op == "akq":
            cmds.append((OPK[op], t & M32, 0, a[0], a[1], a[2], 0))
            pflicht = t + 1
        else:
            cmds.append((OPK[op], t & M32, 0) + tuple(a) + (0,) * (4 - len(a)))
        if op == "abbruch":
            pflicht = None
            t_dut = None
            zus["ab"] = 1
        sa.wende_an(m, op, t, a)
        del m.ereignisse[:]
    return cmds, n_tick


def schreibe_cmd(pfad, cmds):
    assert len(cmds) <= MAXCMD, "%d Kommandos (höchstens %d)" % (len(cmds), MAXCMD)
    with open(pfad, "w") as f:
        for c in cmds:
            f.write("".join("%016X\n" % (int(x) & ((1 << 64) - 1)) for x in tuple(c) + (0,) * (CW - len(c))))


# ---------------------------------------------------------------------------------------------------- Soll und Mitschrift
def soll_zerlegen(zeilen):
    """Sollzeilen (sync_ablauf.spiele oder soll.txt) → (Ereignisse je Art, Zustandszeilen je Stimulusnummer)"""
    ev = {k: [] for k in EREIGNISSE}
    zst = {}
    for z in zeilen:
        w = z.split()
        if not w or w[0].startswith("#"):
            continue
        if w[0] == "zst":
            zst[int(w[1])] = [int(x, 0) for x in w[2:]]
        else:
            ev[w[0]].append([int(x, 0) for x in w[1:]])
    return ev, zst


def lies_aus(pfad):
    """Mitschrift des Prüfstands → dict: I (Stimuli), Z {nr: (gestört, Takt, Felder)}, E {Art: [(Takt, Felder, dcyc)]},
    J [(Takt, t)], PROT [Text], folge (I und J in Dateireihenfolge)"""
    d = dict(I=[], Z={}, E={k: [] for k in EREIGNISSE}, J=[], PROT=[], folge=[])
    for z in open(pfad, encoding="utf-8", errors="replace"):
        w = z.split()
        if not w:
            continue
        if w[0] == "I":
            x = dict(nr=int(w[1]), op=w[2], cyc=int(w[3]), t=int(w[4]), a=w[5:])
            d["I"].append(x)
            d["folge"].append(("I", x))
        elif w[0] == "Z":
            f = [int(w[4]), int(w[5]), int(w[6]), int(w[7]), int(w[8]), int(w[9]), int(w[10]), int(w[11], 16),
                 int(w[12]), int(w[13], 16), int(w[14], 16), int(w[15], 16)] + [int(x) for x in w[16:22]]
            d["Z"][int(w[1])] = (int(w[2]), int(w[3]), f)
        elif w[0] == "E":
            art = E_ART[w[1]]
            cyc, t = int(w[2]), int(w[3])
            dcyc = None
            if art == "sym":
                f, dcyc = [t] + [int(x) for x in w[4:8]], int(w[8])
            elif art == "start":
                f, dcyc = [t, int(w[4]), int(w[5]), int(w[6]), int(w[7]), int(w[8], 16)], int(w[9])
            elif art == "epoche":
                f = [t, int(w[4])]
            elif art == "ra":
                f = [t, int(w[4]), int(w[5]), int(w[6]), int(w[7], 16)]
            elif art == "zaehl":
                f = [t, int(w[4])]
            else:
                f = [t]
            d["E"][art].append((cyc, f, dcyc))
        elif w[0] == "J":
            x = dict(cyc=int(w[1]), t=int(w[2]))
            d["J"].append(x)
            d["folge"].append(("J", x))
        elif w[0] == "PROT":
            d["PROT"].append(z.strip())
    return d


def schritte_aus(d, wirk_liste=None):
    """Stimulus aus der Mitschrift, in der Reihenfolge des Eintreffens → Liste (op, t, Felder). Die Zeit wird aus den
    unteren 32 bit fortlaufend ergänzt (nach abbruch neu ab 0). wirk einer Akquisition: aus den J-Zeilen (tb_stb mit
    rx_jump 1 … 3 Abtastwerte nach der Meldung), sonst t + 1; mit wirk_liste (Zeitraffer) der Reihe nach von dort."""
    aus = []
    offen = None
    vor = 0
    ia = 0
    for art, x in d["folge"]:
        if art == "J":
            if offen is not None and 1 <= ((x["t"] - aus[offen][1]) & M32) <= 3:
                o = aus[offen]
                aus[offen] = (o[0], o[1], o[2][:3] + (o[1] + ((x["t"] - o[1]) & M32),))
                offen = None
            continue
        op = I_OP[x["op"]]
        t = vor + ((x["t"] - vor) & M32)
        a = x["a"]
        if op == "akq":
            if wirk_liste is not None:
                wirk = wirk_liste[ia] if ia < len(wirk_liste) else t + 1
                ia += 1
            else:
                wirk = t + 1
                offen = len(aus)
            aus.append((op, t, (int(a[0]), int(a[1], 16), int(a[2], 16), wirk)))
        elif op == "rx_en":
            aus.append((op, t, (int(a[0]),)))
        elif op == "reg":
            aus.append((op, t, (int(a[0]), int(a[1]), int(a[2]))))
        elif op == "ktx":
            aus.append((op, t, (int(a[0]), int(a[1], 16))))
        else:
            aus.append((op, t, ()))
        vor = 0 if op == "abbruch" else t
    return aus


def vergleiche(sv, sz, d):
    """Soll (Ereignisse je Art, Zustandszeilen) gegen die Mitschrift → ({Art: [Prüfungen, Fehler, erster Fehler]},
    Zahl der gestörten Zustandszeilen)"""
    v = {k: [0, 0, ""] for k, _ in ARTEN}

    def pr(art, ok, wo):
        v[art][0] += 1
        if not ok:
            v[art][1] += 1
            v[art][2] = v[art][2] or wo
    for art in EREIGNISSE:
        a, b = sv[art], d["E"][art]
        pr(art, len(a) == len(b), "%d Ereignisse statt %d" % (len(b), len(a)))
        for i in range(min(len(a), len(b))):
            s, r = a[i], b[i][1]
            if art == "sym":
                ok = [s[0] & M32] + s[1:] == r
            elif art == "start":
                ok = (s[1] == r[1] and s[2] == r[2] and s[4] == r[4] and (not s[2] or s[3] == r[3])
                      and (not s[4] or s[5] == r[5]))
            elif art in ("epoche", "ra", "zaehl"):
                ok = s[1:] == r[1:]
            else:
                ok = True
            pr(art, ok, "Nr. %d bei t = %d: %s statt %s" % (i, r[0], r, s))
            if art != "sym":
                dt = ((r[0] - s[0] + 1) & M32)
                pr("zeit", dt <= 2, "%s Nr. %d: t = %d statt %d" % (art, i, r[0], s[0] & M32))
    gestoert = 0
    pr("zustand", len(sz) == len(d["I"]), "%d Stimuli in der Mitschrift, %d im Soll" % (len(d["I"]), len(sz)))
    for nr in sorted(sz):
        if nr not in d["Z"]:
            pr("zustand", False, "Zustandszeile %d fehlt" % nr)
            continue
        g, _, f = d["Z"][nr]
        if g:
            gestoert += 1
            continue
        s = sz[nr][1:]
        for i, name in enumerate(Z_FELDER):
            pr("zustand", s[i] == f[i], "Stimulus %d: %s = %s statt %s" % (nr, name, f[i], s[i]))
    return v, gestoert


def stimulus_gleich(vorgabe, ist):
    """mitgeschriebener Stimulus gegen den vorgegebenen; zusätzliche ende (fallende Flanke von sy_active nach sy_stop,
    ohne Wirkung) sind erlaubt → (gleich, Zahl der zusätzlichen ende, erster Unterschied)"""
    i, extra = 0, 0
    for s in ist:
        if i < len(vorgabe) and s[0] == vorgabe[i][0] and s[1] == vorgabe[i][1] and tuple(s[2]) == tuple(vorgabe[i][2]):
            i += 1
        elif s[0] == "ende":
            extra += 1
        else:
            return False, extra, "Schritt %d: %s statt %s" % (i, s, vorgabe[i] if i < len(vorgabe) else "Ende")
    return i == len(vorgabe), extra, "" if i == len(vorgabe) else "nach %d von %d Schritten zu Ende" % (i, len(vorgabe))


def soll_mitschrift(kopf, schritte, pfad):
    """Mitschrift, wie der Prüfstand sie zu diesem Stimulus bei fehlerfreiem Prüfling schriebe (für den Trockenlauf)"""
    m = sa.Ablauf(**kopf_voll(kopf))
    z = []
    cyc = 100
    for nr, (op, t, a) in enumerate(schritte):
        sa.wende_an(m, op, t, a)
        for ev in m.ereignisse:
            cyc += 3
            art, te = ev[0], ev[1] & M32
            if art == "sym":
                z.append("E SYM %d %d %d %d %d %d 4" % ((cyc, te) + tuple(ev[2:])))
            elif art == "start":
                z.append("E START %d %d %d %d %d %d %08x 7" % ((cyc, te) + tuple(ev[2:])))
            elif art == "epoche":
                z.append("E EPO %d %d %d" % (cyc, te, ev[2]))
            elif art == "ra":
                z.append("E RA %d %d %d %d %d %08x" % ((cyc, te) + tuple(ev[2:])))
            elif art == "zaehl":
                z.append("E ZAEHL %d %d %d" % (cyc, te, ev[2]))
            else:
                z.append("E %s %d %d" % (ART_E[art], cyc, te))
        del m.ereignisse[:]
        cyc += 20
        t32 = t & M32
        if op == "akq":
            z.append("I %d AKQ %d %d %d %08x %010x -1" % (nr, cyc, t32, a[0], a[1], a[2]))
            if a[3] != t + 1:
                z.append("J %d %d 1" % (cyc + 200, a[3] & M32))
        elif op == "ktx":
            z.append("I %d KTX %d %d %d %08x" % (nr, cyc, t32, a[0], a[1]))
        else:
            z.append("I %d %s %d %d%s" % (nr, OP_I[op], cyc, t32, "".join(" %d" % x for x in a)))
        q = m.zustand()
        z.append("Z %d 0 %d %d %d %d %d %d %d %d %07x %d %010x %08x %08x %d %d %d %d %d %d" % (
            nr, cyc + 16, q["zustand"], q["synced"], q["synced_once"], q["frei"], q["dt"], q["dt_abgel"], q["letzte"],
            q["sync_st"], q["sync_t"], q["sync_e"], q["sync_cfo"], q["sync_cfo_roh"], q["n_akq"], q["n_frei"],
            q["n_abgel"], q["n_verlust"], q["n_det"], q["n_s1fehl"]))
    with open(pfad, "w") as f:
        f.write("\n".join(z) + "\n")


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "-y", RTL, "-y", os.path.join(FN, "rtl"),
                       "--top-module", "ng_slotctl", DUT], os.path.join(LOG, "lint_ng_slotctl.log"))
    zeilen = [z for z in aus.splitlines() if z.strip()]
    merke("K1", "lint ng_slotctl (verilator -Wall wie im Zusammenbau)", rc == 0 and not zeilen,
          "rc=%d, %d Zeilen Ausgabe" % (rc, len(zeilen)))


def schneiden(slot, anf, end, ziel):
    """Abschnitt von der Zeile anf bis vor die Zeile end wörtlich aus ng_rx_slot.v → ziel; → Zeilenzahl"""
    txt = open(slot, encoding="utf-8").read()
    if txt.count(anf) != 1 or txt.count(end) != 1:
        return 0
    a, b = txt.index(anf), txt.index(end)
    if a >= b:
        return 0
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    open(ziel, "w", encoding="utf-8").write("// wörtlich aus %s (run_slotctl.py schneiden)\n" % slot + txt[a:b])
    return txt[a:b].count("\n")


def schnitte(inc):
    """beide Ausschnitte nach inc → (ok, Text)"""
    nl = schneiden(SLOT, LADER_ANF, LADER_END, os.path.join(inc, "lader_c3.vh"))
    nc = schneiden(SLOT, CORDIC_ANF, CORDIC_END, os.path.join(inc, "cordic_c3.vh"))
    tl = open(os.path.join(inc, "lader_c3.vh"), encoding="utf-8").read() if nl else ""
    tc = open(os.path.join(inc, "cordic_c3.vh"), encoding="utf-8").read() if nc else ""
    ok = (nl > 60 and "assign x_ld_ready  = g_x && ld_job_ready;" in tl and "hnap_rx_load #(" in tl
          and "hnap_fft64 #(" in tl and nc > 50 and "assign x_cq_ready = cor_in_ready && cg_x;" in tc
          and "hnap_cordic #(" in tc and "wire               r_cq_valid" in tc)
    return ok, "Lader %d Zeilen, CORDIC %d Zeilen" % (nl, nc)


def k2_vektoren():
    rc, aus, sek = lauf(["python3", os.path.join(NG, "sim", "sync_ablauf.py"), "--selbsttest"],
                        os.path.join(LOG, "selbsttest.log"), timeout=300)
    letzte = (aus.strip().splitlines() or [""])[-1]
    merke("K2", "Selbsttest des Ablaufmodells (sync_ablauf.py --selbsttest)", rc == 0 and letzte.startswith("SYNC_ABLAUF PASS"),
          "%s, %.0f s" % (letzte, sek))
    ordner = VEK
    if not os.path.isfile(os.path.join(VEK, "faelle.txt")):
        ordner = VEKB
        shutil.rmtree(VEKB, ignore_errors=True)
        n = sa.schreibe_vektoren(VEKB)
        merke("K2", "Vektorsatz fehlt in ng/tb/slotctl/vek – erzeugt nach build/vek (sync_ablauf.schreibe_vektoren)", n > 0,
              "%d Fälle" % n)
    try:
        vek = lies_vek(ordner)
    except (OSError, ValueError, KeyError, IndexError) as e:
        vek = []
        merke("K2", "Vektorsatz lesbar", False, "%s: %s" % (type(e).__name__, e))
    abw = [f["name"] for f in vek if not f["datei_gleich"]]
    merke("K2", "Vektorsatz %s: Solldateien = Modell" % os.path.relpath(ordner, NG),
          len(vek) >= 15 and not abw, "%d Fälle, %d abweichend%s" % (len(vek), len(abw), " (%s)" % abw[0] if abw else ""))
    nf = sum(f["n_norm"] for f in vek)
    merke("K2", "Vektorsatz: alle Stimuluszeiten aufsteigend (keine Umgehung im Prüfstand)", len(vek) >= 15 and nf == 0,
          "%d Schritte mit einer Zeit vor dem vorigen Schritt (%s)" % (
              nf, ", ".join(f["name"] for f in vek if f["n_norm"]) or "keiner"))
    n15 = naht15(vek)
    merke("K2", "Rechenbeispiele der Naht §15 Nr. 7 in den Solldateien", all(ok for _, ok in n15),
          "; ".join(nm for nm, ok in n15 if not ok) or "%d Angaben" % len(n15))
    try:
        zus = zusatzfaelle()
        merke("K2", "Zusatzfälle gebaut (E10, Sperre/E7, BS neu, Überlauf 2^32/2^33, halt 31, Sprünge, Zusammentreffen "
              "im Takt)", len(zus) == 9, ", ".join(f["name"] for f in zus))
    except AssertionError as e:
        zus = []
        merke("K2", "Zusatzfälle gebaut", False, str(e))
    ok, text = schnitte(os.path.join(B, "inc"))
    merke("K2", "Lader- und CORDIC-Zuteilung wörtlich aus ng_rx_slot.v ausgeschnitten (build/inc)", ok,
          "%s; Quelle %s" % (text, os.path.relpath(SLOT, HNAP)))
    return vek, zus


# ---------------------------------------------------------------------------------------------------- Bau und Lauf
def bau(mdir, log, quelle=None, jobs=JOBS):
    """Verilator-Bau tb_slotctl. quelle: andere Datei für ng_slotctl.v (Mutanten)"""
    os.makedirs(mdir, exist_ok=True)
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                         "-j", str(jobs), "--Mdir", mdir, "--top-module", "tb_slotctl", "-o", "tb",
                         "-I" + os.path.join(B, "inc"), "-y", os.path.join(FN, "rtl"),
                         '-GSIN_FILE="%s"' % os.path.join(FROM, "sin1024.hex"),
                         '-GTW_FILE="%s"' % os.path.join(FROM, "twiddle64.hex"),
                         '-GS0_FILE="%s"' % os.path.join(FROM, "s0_sign.hex"),
                         '-GS1_FILE="%s"' % os.path.join(FROM, "s1_sign.hex"),
                         '-GW_FILE="%s"' % os.path.join(FROM, "s0_weight.hex"),
                         '-GSYMTAB_FILE="%s"' % SYMTAB, TB, quelle or DUT], log, timeout=900)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def sim(exe, ordner, kopf, cmds, strom=None, cps=128, ersatz=1, raffer=0, sj_per=0, cq_stoer=0, seed=1, maxtakte=None,
        timeout=480):
    """ein Lauf: Dateien schreiben, simulieren → (rc, Summenzeile, Sekunden, Mitschrift oder None)"""
    os.makedirs(ordner, exist_ok=True)
    p = lambda x: os.path.join(ordner, x)       # noqa: E731
    k = kopf_voll(kopf)
    schreibe_cmd(p("cmd.hex"), cmds)
    nstrom = 0
    if strom:
        nstrom = len(strom)
        assert nstrom <= MAXSTROM
        with open(p("strom.hex"), "w") as f:
            f.write("".join("%04X%04X\n" % (i & 0xFFFF, q & 0xFFFF) for i, q in strom))
    if maxtakte is None:
        if raffer:
            maxtakte = 40 * len(cmds) + 100000
        else:
            n = sum(c[1] + 1 for c in cmds if c[0] == OPK["abbruch"]) + max([c[1] for c in cmds] or [0]) + 400
            maxtakte = n * (cps or 391) + 30 * len(cmds) + 6000 * (1 + sum(1 for c in cmds if c[0] == OPK["abbruch"]))
            maxtakte = maxtakte * 2 + 2000000       # Wartezeiten über den Sprung der Zählung nach abbruch
    args = ["+cmd=" + p("cmd.hex"), "+strom=" + p("strom.hex"), "+aus=" + p("aus.txt"), "+sum=" + p("sim.sum"),
            "+ncmd=%d" % len(cmds), "+nstrom=%d" % nstrom, "+cps=%d" % cps, "+ersatz=%d" % ersatz, "+raffer=%d" % raffer,
            "+sj_per=%d" % sj_per, "+cq_stoer=%d" % cq_stoer, "+seed=%d" % seed, "+maxtakte=%d" % maxtakte,
            "+rolle=%d" % (1 if k["rolle"] == "ue" else 0), "+rx_en=%d" % k["rx_en"], "+halt=%d" % k["halt"],
            "+fenster=%d" % k["fenster"], "+ra_vorw=%d" % k["ra_vorw"], "+rx_off=%x" % (k["rx_offset"] & 0xFFFF),
            "+ktx_n=%d" % k["ktx_n"], "+ktx_d=%x" % (k["ktx_dtheta"] & M32)]
    for fn in ("aus.txt", "sim.sum"):
        if os.path.isfile(p(fn)):
            os.remove(p(fn))
    rc, _, sek = lauf([exe] + args, p("sim.log"), timeout=timeout)
    try:
        summe = open(p("sim.sum")).read().strip()
    except OSError:
        summe = ""
    try:
        d = lies_aus(p("aus.txt"))
    except (OSError, ValueError, IndexError, KeyError):
        d = None
    return rc, summe, sek, d


STIM_NAME = {"AKQ": "sy_acq", "ENDE": "sy_active fällt", "NEU": "ng_sync_neu", "RXEN": "rx_en"}
EV_NAME = {"epoche": "epoch_stb", "ra": "ra_stb", "akq": "ev_acq", "gewinn": "ev_gain", "verlust": "ev_loss",
           "stop": "sy_stop"}


def takte_aus(d, in_=None):
    """gemessene Takte einer Mitschrift → {Text: [min, max, Zahl]} (in_: vorhandene Tabelle wird fortgeschrieben).
    Ein Ausgang gehört zu dem Stimulus (sy_acq, Ende der Suche, ng_sync_neu, rx_en), der höchstens 16 Takte vor ihm
    am Prüfling lag; sy_start ohne solchen Stimulus kommt vom Tick (Takte seit tb_stb)."""
    aus = {} if in_ is None else in_

    def merk(k, v):
        a = aus.setdefault(k, [v, v, 0])
        a[0], a[1], a[2] = min(a[0], v), max(a[1], v), a[2] + 1
    for e in d["E"]["sym"]:
        merk("tb_stb → st_req", e[2])
    stim = [(x["cyc"], x["op"]) for x in d["I"] if x["op"] in STIM_NAME]

    def vor(cyc):
        v = [s for s in stim if cyc - 16 <= s[0] < cyc]
        return v[-1] if v else None
    for e in d["E"]["start"]:
        s = vor(e[0])
        if s:
            merk("%s → sy_start" % STIM_NAME[s[1]], e[0] - s[0])
        else:
            merk("tb_stb → sy_start (%s)" % ("Suchfenster bei sym 48" if e[1][2] else "freie Suche: Ruhe, ng_abbruch"), e[2])
    for art, name in EV_NAME.items():
        for e in d["E"][art]:
            s = vor(e[0])
            if s:
                merk("%s → %s" % (STIM_NAME[s[1]], name), e[0] - s[0])
    for e in d["E"]["zaehl"]:
        s = vor(e[0])
        if s and e[1][1] < 3:
            merk("%s → cnt_sy[%d]" % (STIM_NAME[s[1]], e[1][1]), e[0] - s[0])
    return aus


def takte_zeilen(tab):
    return ["%-46s %3d … %3d Takte (%d)" % (k, v[0], v[1], v[2]) for k, v in sorted(tab.items())]


def summe_felder(summe):
    return {t.split("=")[0]: int(t.split("=")[1]) for t in summe.split() if "=" in t and t.split("=")[1].lstrip("-").isdigit()}


def fall_lauf(exe, wurzel, f, cps=128, raffer=0):
    """einen Vektor- oder Zusatzfall fahren und vergleichen → dict (name, ok_sum, summe, sek, v, gestoert, stim_ok,
    stim_text, extra, e10)"""
    name = f["name"]
    if raffer:
        if "_raffer" not in f:                  # je Fall einmal (die Mutanten fahren dieselben Kommandos)
            f["_raffer"] = raffer_kommandos(f["kopf"], f["schritte"], f["dups"])
        cmds, n_tick = f["_raffer"]
    else:
        cmds, n_tick = kommandos(f["schritte"], cps, f.get("takt")), 0
    rc, summe, sek, d = sim(exe, os.path.join(wurzel, name), f["kopf"], cmds, cps=cps, ersatz=1, raffer=raffer)
    r = dict(name=name, ok_sum=(rc == 0 and summe.startswith("NG_TB_SIM PASS")), summe=summe or "keine Summenzeile",
             sek=sek, v=None, gestoert=0, stim_ok=False, stim_text="keine Mitschrift", extra=0, e10=None, n_tick=n_tick,
             takt=bool(f.get("takt")) and not raffer, dcyc=None, acyc=None,
             prot=(d["PROT"][0] if d and d["PROT"] else ""))
    if d is None:
        return r
    wl = [a[3] for op, _, a in f["schritte"] if op == "akq"] if raffer else None
    ist = schritte_aus(d, wl)
    r["stim_ok"], r["extra"], r["stim_text"] = stimulus_gleich(f["schritte"], ist)
    if "_soll" not in f:
        f["_soll"] = soll_zerlegen(f["soll"])
    sv0, sz0 = f["_soll"]
    if ist == f["schritte"]:                    # Stimulus wie vorgegeben: das Soll der Datei gilt
        sv, sz = sv0, sz0
    else:
        sv, sz = soll_zerlegen(sa.spiele(f["kopf"], ist)[0])
    r["v"], r["gestoert"] = vergleiche(sv, sz, d)
    r["soll_gleich"] = all(sv0[k] == sv[k] for k in EREIGNISSE)     # Ereignisse der Solldatei = Soll aus der Mitschrift
    dc = [e[2] for e in d["E"]["sym"]]
    r["dcyc"] = (min(dc), max(dc)) if dc else None
    r["d"] = d
    ac = [x["cyc"] for x in d["I"] if x["op"] == "AKQ"]                 # sy_acq → epoch_stb bzw. ra_stb
    va = [e[0] - max(c for c in ac if c < e[0]) for e in d["E"]["epoche"] + d["E"]["ra"] if any(c < e[0] for c in ac)]
    r["acyc"] = (min(va), max(va)) if va else None
    if name == "ue_e10" and not raffer:
        r["e10"] = any(op == "akq" and a[3] == t + 2 for op, t, a in ist)
    return r


def faelle_fahren(exe, wurzel, faelle, cps=128, raffer=0):
    with concurrent.futures.ThreadPoolExecutor(SIM_JOBS) as ex:
        return list(ex.map(lambda f: fall_lauf(exe, wurzel, f, cps, raffer), faelle))


def melde_faelle(k, titel, erg):
    """Prüfpunkte zu einer Liste von Fall-Ergebnissen; → Zeilen für ergebnis.txt"""
    schlecht = [r for r in erg if not r["ok_sum"]]
    merke(k, "%s: Summenzeile PASS in jedem Fall (Protokoll, Zeitgrenze)" % titel, erg and not schlecht,
          "%d Fälle, %.0f s%s" % (len(erg), sum(r["sek"] for r in erg),
                                 "; %s: %s %s" % (schlecht[0]["name"], schlecht[0]["summe"][:60], schlecht[0]["prot"][:60])
                                 if schlecht else ""))
    ohne = [r for r in erg if r["v"] is None]
    if ohne:
        merke(k, "%s: Mitschrift lesbar" % titel, False, ohne[0]["name"])
    mit = [r for r in erg if r["v"] is not None]
    ns = [r for r in mit if not r["stim_ok"]]
    merke(k, "%s: Stimulus am Prüfling wie vorgegeben (Zeiten, Felder, wirk)" % titel, mit and not ns,
          "%d Fälle, %d zusätzliche ende nach sy_stop%s" % (len(mit), sum(r["extra"] for r in mit),
                                                             "; %s: %s" % (ns[0]["name"], ns[0]["stim_text"][:90]) if ns else ""))
    ng = [r for r in mit if not r.get("soll_gleich", False)]
    merke(k, "%s: Ereignisse der Solldatei = Soll aus der Mitschrift" % titel, mit and not ng,
          "%d Fälle%s" % (len(mit), "; %s" % ng[0]["name"] if ng else ""))
    for art, text in ARTEN:
        c = sum(r["v"][art][0] for r in mit)
        fz = sum(r["v"][art][1] for r in mit)
        wo = next(("%s: %s" % (r["name"], r["v"][art][2]) for r in mit if r["v"][art][1]), "")
        merke(k, "%s: %s" % (titel, text), c > 0 and fz == 0, "%d Prüfungen, %d Fehler%s" % (c, fz, ", erster: %s" % wo[:110] if fz else ""))
    return ["%-22s %s, %d Ereignisprüfungen, %d Fehler, %d gestörte Zustandszeilen, %.0f s" % (
        r["name"], r["summe"].split(" prot=")[0], sum(x[0] for x in (r["v"] or {}).values()),
        sum(x[1] for x in (r["v"] or {}).values()), r["gestoert"], r["sek"]) for r in erg]


# ---------------------------------------------------------------------------------------------------- Echtläufe
def cfo_filter(neu, prev):
    """CFO-Filter von hnap_sync (hnap_sync.v:340-342): prev + (((neu − prev) · 13107 + 2^13) >> 14)"""
    return (prev + (((sa.s32(neu) - sa.s32(prev)) * 13107 + 8192) >> 14)) & M32


def szen_ue(kurz):
    """Echt-Szenario UE: Lage der Sync-Folge je Rahmen gegen das Raster des Stroms (None = keine Folge)"""
    import numpy as np
    import sync_messung as sm
    f0 = 3000
    plan = [0, 1, None, 9, 0] if kurz else [0, 0, 2, -1, None, 8, -1, None, None, -1, -1, -1, -1]
    n = f0 + len(plan) * RAHMEN + 3000
    x = np.zeros(n, dtype=np.complex128)
    pra = np.concatenate([sm.PRAE["S0a"], sm.PRAE["S0b"], sm.PRAE["S1"]])
    for k, v in enumerate(plan):
        if v is not None:
            a = f0 + k * RAHMEN + 59 * SYM + v
            x[a:a + len(pra)] = pra
    strom = sm.kanal(x, np.random.default_rng(20261129 + (7 if kurz else 0)), ES_DB)
    kmd = [("lauf", 0, ())]
    versatz = 0
    for k in range(len(plan)):
        kmd.append(("lauf", f0 + k * RAHMEN + 20000 - versatz, ()))
        if not kurz and k == 6:
            kmd.append(("reg", f0 + k * RAHMEN + 22000, (1, 4, 1)))                 # halt 1
        if not kurz and k == 9:
            kmd.append(("ktx", f0 + k * RAHMEN + 22000, (3, 0x00040000)))           # Vorwert des CFO-Filters
        if not kurz and k == 10:
            t = f0 + k * RAHMEN + 24000
            kmd.append(("abbruch", t, ()))
            versatz = t + 1
            kmd.append(("lauf", 0, ()))
    kmd.append(("lauf", n - 500 - versatz, ()))
    return dict(name="ue", kopf=kopf_voll({}), strom=strom, kmd=kmd, plan=plan, kurz=kurz)


def szen_bs(kurz):
    """Echt-Szenario BS: rach_timing des RA-Bursts je Rahmen (None = kein Burst)"""
    import numpy as np
    import sync_messung as sm
    rts = [14, None, 100] if kurz else [14, None, 0, 35, -10, 100, 60, -40]
    b48 = (48 + sa.UL_SHIFT) * SYM                                  # rx_offset 0: (sf 0, sym 48) der BS bei 5 576
    n = b48 + len(rts) * RAHMEN - 1000                              # endet vor dem nächsten RA-Fenster
    rng = np.random.default_rng(20261130 + (7 if kurz else 0))
    x = np.zeros(n, dtype=np.complex128)
    for k, rt in enumerate(rts):
        if rt is not None:
            a = b48 + k * RAHMEN + 2 * SYM + rt
            burst = sm.symbole(rng, sm.PLAN_BURST)
            x[a:a + len(burst)] = burst
    strom = sm.kanal(x, rng, ES_DB)
    kmd = [("lauf", 0, ())] + [("lauf", b48 + k * RAHMEN + 20000, ()) for k in range(len(rts))]
    kmd.append(("lauf", n - 500, ()))
    return dict(name="bs", kopf=kopf_voll(dict(rolle="bs")), strom=strom, kmd=kmd, plan=rts, kurz=kurz)


def probe(sz):
    """Probelauf eines Echt-Szenarios ohne Verilator: fpga/model/hnap_fxp/sync.py (über sync_messung.Detektor) an Stelle
    von hnap_sync, sync_ablauf als Ablauf. → Stimulusliste, wie der Prüfstand sie mitschriebe (Zeiten der Meldungen
    VERZUG Abtastwerte nach dem Akzeptanzindex bzw. der letzten Auswertung)"""
    import sync_messung as sm
    m = sa.Ablauf(**sz["kopf"])
    det = sm.Detektor()
    smp = sz["strom"]
    st = dict(versatz=0, pend=None)
    kmd = list(sz["kmd"])
    schritte = []

    def nach_ereignissen():
        for ev in m.ereignisse:
            if ev[0] == "stop":
                st["pend"] = None
            elif ev[0] == "start":
                _, t0, start_n, lim_en, lim_n, filt_en, prev = ev
                s, dth, e0, _, _, n_letzt = det.suche(smp, -st["versatz"], start_n, lim_n if lim_en else None)
                if s is not None:
                    st["pend"] = ("akq", max(s, t0) + VERZUG, (s, cfo_filter(dth, prev) if filt_en else dth, e0))
                elif lim_en:
                    st["pend"] = ("ende", max(n_letzt, t0) + VERZUG, ())
                else:
                    st["pend"] = None
        del m.ereignisse[:]
    while kmd or st["pend"]:
        pend = st["pend"]
        nimm_p = pend is not None and (not kmd or pend[1] < kmd[0][1])
        t = pend[1] if nimm_p else kmd[0][1]
        m.lauf(t, halt_bei=("start",))
        if any(ev[0] in ("start", "stop") for ev in m.ereignisse):
            nach_ereignissen()                  # neue Suche: ihr Ergebnis bestimmen, dann neu entscheiden
            continue
        del m.ereignisse[:]
        if nimm_p:
            op, t, a = pend
            st["pend"] = None
            if op == "akq":
                a = a + (t + 1,)
        else:
            op, t, a = kmd.pop(0)
        schritte.append((op, t, tuple(a)))
        sa.wende_an(m, op, t, a)
        if op == "abbruch":
            st["versatz"] += t + 1
            st["pend"] = None
        nach_ereignissen()
    return schritte


def abdeckung(sz, schritte):
    """Abdeckung eines Echt-Szenarios aus dem Soll zum Stimulus → (Zeilen, ok)"""
    soll, _ = sa.spiele(sz["kopf"], schritte)
    sv, szs = soll_zerlegen(soll)
    z = sorted(szs)
    zl = [e[1] for e in sv["zaehl"]]
    dts = [szs[n][5] for n in z]
    dta = [szs[n][6] for n in z]
    n_akq = sum(1 for s in schritte if s[0] == "akq")
    n_ende = sum(1 for s in schritte if s[0] == "ende")
    if sz["name"] == "ue":
        if sz["kurz"]:
            ok = (len(sv["epoche"]) == 3 and len(sv["gewinn"]) == 1 and zl.count(1) == 1 and zl.count(0) == 2
                  and any(7 <= x <= 9 for x in dta) and not sv["verlust"])
            soll_text = "3 Epochenbefehle, 1 Gewinn, 1 verworfen (dt_abgel 8 ± 1), 2 Rahmen im Freilauf, kein Verlust"
        else:
            ok = (len(sv["epoche"]) == 9 and len(sv["gewinn"]) == 3 and len(sv["verlust"]) == 2 and zl.count(1) == 1
                  and zl.count(0) == 4 and zl.count(2) == 2 and any(1 <= x <= 3 for x in dts)
                  and any(-4 <= x <= -2 for x in dts) and any(8 <= x <= 10 for x in dta)
                  and any(e[4] == 1 and e[5] == 0x00040000 for e in sv["start"]))
            soll_text = ("9 Epochenbefehle (dt +2 ± 1 und −3 ± 1 dabei), 3 Gewinne, 2 Verluste (Freilauf über halt, "
                         "Abbruch), 1 verworfen (dt_abgel 9 ± 1), 4 Rahmen im Freilauf, Neusuche mit Vorwert 0x00040000")
        ist = "%d Epochenbefehle, %d Gewinne, %d Verluste, cnt_sy %s, dt %s, dt_abgel %s" % (
            len(sv["epoche"]), len(sv["gewinn"]), len(sv["verlust"]), [zl.count(i) for i in range(5)],
            sorted(set(dts)), sorted(set(dta)))
    else:
        rts = [e[3] for e in sv["ra"]]
        plan = [r for r in sz["plan"] if r is not None and -16 <= r <= 64]
        aussen = [r for r in sz["plan"] if r is not None and not -16 <= r <= 64]
        ok = (len(rts) == len(plan) and all(abs(a - b) <= 1 for a, b in zip(rts, plan)) and zl.count(1) == len(aussen)
              and n_ende == sz["plan"].count(None) and all(any(abs(sa.sat8(r) - x) <= 1 for x in dta) for r in aussen))
        soll_text = "ra_timing %s (± 1), %d außerhalb, %d Fenster ohne Burst" % (plan, len(aussen), sz["plan"].count(None))
        ist = "ra_timing %s, verworfen %d, dt_abgel %s" % (rts, zl.count(1), sorted(set(dta)))
    return ["Soll: " + soll_text, "Ist:  %s; %d Akquisitionen, %d Suchen ohne" % (ist, n_akq, n_ende)], ok


def sync_vergleich(sz, d):
    """Ergebnis jeder Suche des echten hnap_sync gegen fpga/model/hnap_fxp/sync.py (sync_messung.Detektor), Suche für
    Suche: zu jedem sy_start der Mitschrift (sy_start_n, Grenze, Filter, Vorwert – so wie der Prüfling ihn gab) rechnet
    der Detektor auf dem Abtaststrom das Ergebnis; verglichen wird mit der nächsten Meldung der Mitschrift (AKQ: s,
    Frequenzwort, E gleich; ENDE: sync.py findet bis zur Grenze nichts). Eine Suche, die vor ihrer Meldung durch
    sy_start, sy_stop oder den Abbruch des Stroms endet, zählt als abgebrochen und wird nicht verglichen; ein ENDE ohne
    offene Suche (fallende Flanke von sy_active nach sy_stop) ebenso.
    Bis 2026-11-29 lief der Vergleich gegen die Liste des Probelaufs (probe); dessen freie Suche nach einem Verlust
    beginnt aber an einer geschätzten Stelle (Meldung VERZUG Abtastwerte nach der letzten Auswertung), die des Prüflings
    bei t + 63 der wirklichen Meldung – ein anderes SEEK-Raster und damit ein anderes Frequenzwort und E bei gleichem s.
    → dict(gleich, abw, abgebrochen, akq, ende, text)"""
    import sync_messung as sm
    det = sm.Detektor()
    smp = sz["strom"]
    folge = [(e[0], 1, "start", e[1]) for e in d["E"]["start"]] + [(e[0], 1, "stop", e[1]) for e in d["E"]["stop"]]
    folge += [(x["cyc"], 0, I_OP[x["op"]], x) for x in d["I"] if x["op"] in ("AKQ", "ENDE", "ABBR")]
    folge.sort(key=lambda f: (f[0], f[1]))
    r = dict(gleich=0, abw=0, abgebrochen=0, akq=0, ende=0, text="")
    offen = None                    # (Start, Ergebnis von sync.py) der laufenden Suche
    versatz = 0                     # Abtastwerte des Stroms vor dem letzten Neubeginn der Zählung

    def abw(text):
        r["abw"] += 1
        r["text"] = r["text"] or text
    for _, _, art, x in folge:
        if art == "start":
            if offen is not None:
                r["abgebrochen"] += 1
            _, start_n, lim_en, lim_n, filt_en, prev = x
            if start_n - 63 + versatz < 0 or start_n + versatz >= len(smp):
                offen = (x, None)   # Suche beginnt außerhalb des Stroms: nicht rechenbar
                continue
            s, dth, e0, _, _, _ = det.suche(smp, -versatz, start_n, lim_n if lim_en else None)
            offen = (x, (s, (cfo_filter(dth, prev) if filt_en else dth) if s is not None else 0, e0))
        elif art == "stop":
            if offen is not None:
                r["abgebrochen"] += 1
            offen = None
        elif art == "abbruch":
            if offen is not None:
                r["abgebrochen"] += 1
            offen = None
            versatz += x["t"] + 1
        elif art == "akq":
            ist = (int(x["a"][0]), int(x["a"][1], 16), int(x["a"][2], 16))
            r["akq"] += 1
            if offen is None or offen[1] is None:
                abw("AKQ %s bei t = %d ohne rechenbare offene Suche" % (ist, x["t"]))
            elif offen[1] != ist:
                abw("Suche ab %d: hnap_sync %s, sync.py %s" % (offen[0][1], ist, offen[1]))
            else:
                r["gleich"] += 1
            offen = None
        elif art == "ende" and offen is not None:
            r["ende"] += 1
            if offen[1] is None:
                abw("ENDE bei t = %d: Suche nicht rechenbar" % x["t"])
            elif offen[1][0] is not None or not offen[0][2]:
                abw("Suche ab %d: hnap_sync endet ohne Akquisition, sync.py %s" % (offen[0][1], offen[1]))
            else:
                r["gleich"] += 1
            offen = None
    if offen is not None:
        r["abgebrochen"] += 1
    return r


def probe_mitschrift(sz, schritte):
    """Stimulusliste eines Probelaufs → Mitschrift (nur die Teile, die sync_vergleich liest), für den Trockenlauf"""
    m = sa.Ablauf(**sz["kopf"])
    d = dict(I=[], E={k: [] for k in EREIGNISSE})
    cyc = 0                                         # nur die Reihenfolge zählt
    for nr, (op, t, a) in enumerate(schritte):
        m.lauf(t)                                   # Ereignisse der Ticks vor dem Stimulus
        for teil in (0, 1):
            if teil:
                cyc += 1
                x = dict(nr=nr, op=OP_I[op], cyc=cyc, t=t & M32, a=[])
                if op == "akq":
                    x["a"] = [str(a[0]), "%08x" % a[1], "%010x" % a[2], "-1"]
                d["I"].append(x)
                sa.wende_an(m, op, t, a)
            for ev in m.ereignisse:
                if ev[0] in ("start", "stop"):
                    cyc += 1
                    d["E"][ev[0]].append((cyc, [ev[1] & M32] + list(ev[2:]), None))
            del m.ereignisse[:]
    return d


ECHT = [  # Name, Rolle, kurz, cps, sj_per, cq_stoer, seed
    ("ue_echt_128", "ue", False, 128, 0, 0, 1), ("bs_echt_128", "bs", False, 128, 0, 0, 2),
    ("ue_stoer_128", "ue", False, 128, 17, 1, 3), ("bs_stoer_128", "bs", False, 128, 17, 1, 4),
    ("ue_echt_390", "ue", True, 0, 68, 1, 5), ("bs_echt_390", "bs", True, 0, 68, 1, 6)]


def echt_lauf(exe, eintrag, szs):
    name, rolle, kurz, cps, sj_per, cq, seed = eintrag
    sz = szs[(rolle, kurz)]
    rc, summe, sek, d = sim(exe, os.path.join(B, name), sz["kopf"], kommandos(sz["kmd"], cps), strom=sz["strom"], cps=cps,
                            ersatz=0, sj_per=sj_per, cq_stoer=cq, seed=seed, timeout=480)
    return name, sz, rc, summe, sek, d


def k5_echt(exe):
    szs = {}
    for rolle in ("ue", "bs"):
        for kurz in (False, True):
            szs[(rolle, kurz)] = (szen_ue if rolle == "ue" else szen_bs)(kurz)
    with concurrent.futures.ThreadPoolExecutor(SIM_JOBS) as ex:
        erg = list(ex.map(lambda e: echt_lauf(exe, e, szs), ECHT))
    zeilen, laeufe, mess = [], {}, {}
    for (name, sz, rc, summe, sek, d), eintrag in zip(erg, ECHT):
        rolle, kurz, cps, sj_per = eintrag[1], eintrag[2], eintrag[3], eintrag[4]
        laeufe[name] = summe or "keine Summenzeile"
        merke("K5", "Lauf %s: Summenzeile PASS (Protokoll, kein doppeltes Symbolereignis, Zeitgrenze)" % name,
              rc == 0 and summe.startswith("NG_TB_SIM PASS"), "%s, %.0f s%s" % (
                  (summe or "keine Summenzeile").split(" sj_aus")[0], sek, "; " + d["PROT"][0][:70] if d and d["PROT"] else ""))
        if d is None:
            merke("K5", "Lauf %s: Mitschrift lesbar" % name, False)
            continue
        ist = schritte_aus(d)
        soll, _ = sa.spiele(sz["kopf"], ist)
        sv, szs_ = soll_zerlegen(soll)
        v, gest = vergleiche(sv, szs_, d)
        c = sum(x[0] for x in v.values())
        fz = sum(x[1] for x in v.values())
        wo = next(("%s: %s" % (a, v[a][2]) for a, _ in ARTEN if v[a][1]), "")
        merke("K5", "%s: Ereignisse und Register = Modell auf dem mitgeschriebenen Stimulus" % name, c > 0 and fz == 0,
              "%d Prüfungen, %d Fehler, %d von %d Zustandszeilen gestört%s" % (c, fz, gest, len(szs_),
                                                                              ", erster: %s" % wo[:100] if fz else ""))
        sv_ = sync_vergleich(sz, d)
        merke("K5", "%s: je Suche (sy_start der Mitschrift) Akquisition (s, Frequenzwort, E) bzw. keine = sync.py" % name,
              sv_["abw"] == 0 and sv_["gleich"] == sv_["akq"] + sv_["ende"] and sv_["akq"] > 0
              and sv_["akq"] == sum(1 for s in ist if s[0] == "akq"),
              "%d Akquisitionen, %d Suchen ohne, %d gleich, %d abweichend, %d Suchen abgebrochen%s" % (
                  sv_["akq"], sv_["ende"], sv_["gleich"], sv_["abw"], sv_["abgebrochen"],
                  "; " + sv_["text"][:120] if sv_["text"] else ""))
        ab, ok = abdeckung(sz, ist)
        merke("K5", "%s: Abdeckung des Szenarios wie geplant" % name, ok, ab[1][:110])
        sf = summe_felder(summe)
        merke("K5", "%s: hnap_sync ohne Fensterfehler (win_err; höchstens einer je Neustart der Rechenwerke)" % name,
              "winerr" in sf and sf["winerr"] <= sf.get("rest", 0), "win_err %s, Neustarts %s" % (sf.get("winerr"), sf.get("rest")))
        if sj_per:
            merke("K5", "%s: Nachbar-Aufträge an Lader und CORDIC bedient (eigener Anschluss)" % name,
                  sf.get("sjobs", 0) > 50 and sf.get("cjobs", 0) > 50 and abs(sf.get("cjobs", 0) - sf.get("cant", 0))
                  <= 1 + sf.get("rest", 0), "Lader %d (ausgelassen %d, Wartezeit ≤ %d Takte), CORDIC %d/%d" % (
                      sf.get("sjobs", 0), sf.get("sj_aus", 0), sf.get("sj_wmax", 0), sf.get("cjobs", 0), sf.get("cant", 0)))
        zeilen += ["%s (%s):" % (name, summe)] + ["  " + t for t in ab]
        mess[name] = (d, sf, cps, sj_per)
    return zeilen, laeufe, mess


def k6_zeit(mess):
    """Zeiten aus den Echtläufen → Zeilen"""
    aus = []
    for name, (d, sf, cps, sj_per) in mess.items():
        sym = [e[2] for e in d["E"]["sym"]]
        st = [e[2] for e in d["E"]["start"]]
        akq = [x for x in d["I"] if x["op"] == "AKQ" and int(x["a"][3]) >= 0]
        meld = [x["cyc"] - int(x["a"][3]) for x in akq]
        aus.append("Lauf %s (Raster %s, %s):" % (name, cps or "390/391", "Nachbar-Aufträge alle %d Abtastwerte" % sj_per
                                               if sj_per else "Lader und CORDIC frei"))
        if sym:
            aus.append("  %-58s %5d … %5d Takte (%d)" % ("tb_stb → st_req", min(sym), max(sym), len(sym)))
            merke("K6", "%s: st_req 4 Takte nach tb_stb, hinter einer anderen Sache höchstens %d" % (name, ST_REQ_MAX),
                  min(sym) == 4 and max(sym) <= ST_REQ_MAX, "%d … %d Takte, %d Symbolereignisse" % (
                      min(sym), max(sym), len(sym)))
        if st:
            aus.append("  %-58s %5d … %5d Takte (%d)" % ("letzter tb_stb → sy_start", min(st), max(st), len(st)))
        if meld:
            aus.append("  %-58s %5d … %5d Takte (%d)" % ("Abtastwert s → sy_acq (Meldung von hnap_sync)", min(meld),
                                                        max(meld), len(meld)))
        aus.append("  %-58s %5d Takte" % ("Laderauftrag von hnap_sync: längste Wartezeit", sf.get("ldw_max", -1)))
        if name.startswith("bs"):
            ra = d["E"]["ra"]
            epo = [(e[0], x) for e in ra for x in akq if x["cyc"] < e[0] and ((int(x["a"][0]) + 1) & M32) == e[1][1]]
            y5 = [c - int(x["a"][3]) for c, x in epo]
            ab = [c - x["cyc"] for c, x in epo]
            if y5:
                takt = cps or 390
                aus.append("  %-58s %5d … %5d Takte (%d)" % ("Abtastwert s → ra_stb (Naht Y5)", min(y5), max(y5), len(y5)))
                aus.append("  %-58s %5d … %5d Takte" % ("sy_acq → ra_stb (Ablauf von ng_slotctl)", min(ab), max(ab)))
                aus.append("  %-58s %5d Takte (Fenster vollständig nach %d)" % (
                    "Reserve bis zum vollständigen Referenzfenster s + 67", 67 * takt - max(y5), 67 * takt))
                merke("K6", "%s: ra_stb höchstens %d Takte nach dem Abtastwert s (Naht Y5: 1 707 + 967, dazu der Ablauf "
                      "von ng_slotctl)" % (name, Y5_NAHT + ACQ_MAX), max(y5) <= Y5_NAHT + ACQ_MAX and len(y5) == len(ra),
                      "höchstens %d Takte nach s, Reserve bis zum vollständigen Referenzfenster %d von %d Takten" % (
                          max(y5), 67 * takt - max(y5), 67 * takt))
                merke("K6", "%s: ra_stb 6 Takte nach sy_acq, hinter einer anderen Sache höchstens %d" % (name, ACQ_MAX),
                      min(ab) == 6 and max(ab) <= ACQ_MAX, "%d … %d Takte" % (min(ab), max(ab)))
            else:
                merke("K6", "%s: ra_stb zur RA-Akquisition gefunden" % name, False)
    return aus


# ---------------------------------------------------------------------------------------------------- K7
MUTANTEN = [
    # Symbolraster
    ("basis_ohne_smp", "base_r <= t_abs[31:0] - {25'd0, rx_smp};", "base_r <= t_abs[31:0];"),
    ("sperre_aus", "&& !(cv_r && gl_r);", "&& !(cv_r && 1'b0);"),
    ("sperre_ohne_rahmen", "gl_r   <= ({rx_frame, rx_sf, rx_sym} == {cur_frame, cur_sf, cur_sym});",
     "gl_r   <= ({rx_sf, rx_sym} == {cur_sf, cur_sym});"),
    ("sperre_bleibt", "cv_r <= 1'b0;                               // (E7)", "cv_r <= cv_r;"),
    ("symbol_ohne_synced", "&& (!ue || synced) &&", "&& (!ue || 1'b1) &&"),
    ("symbol_ohne_rx_en", "wire        sym_ev  = tks_r && !e10_r && en_r &&", "wire        sym_ev  = tks_r && !e10_r &&"),
    ("e10_fehlt", "e10_r   <= 1'b1;                        // (E10)", "e10_r   <= 1'b0;"),
    ("e10_bleibt", "                e10_r <= 1'b0;\n                q_r   <= Q_IDLE;", "                q_r   <= Q_IDLE;"),
    ("abbruch_ohne_vorrang", "if (tka_r) begin                            // (E1)", "if (1'b0) begin //"),
    ("ereignis_48", "is48_r <= (rx_sf == 3'd0) && (rx_sym == 6'd48);", "is48_r <= (rx_sf == 3'd0) && (rx_sym == 6'd47);"),
    # Reihenfolge Tick vor Stimulus desselben Takts (nur am echten hnap_timebase sichtbar: Fall ue_gleich)
    ("tick_vorrang", "end else if (!tk0_r) begin                  // kein Tick in der Vorrechnung",
     "end else if (1'b1) begin //"),
    # Suchfenster
    ("start_ue", "r_k = ue ? 11'd0 : K_RA;", "r_k = ue ? 11'd1 : K_RA;"),
    ("start_bs", "K_RA   = 11'd63,", "K_RA   = 11'd64,"),
    ("grenze", "K_LIM  = 11'd1087,", "K_LIM  = 11'd1088,"),
    ("soll_ue", "K_UE   = 11'd951,", "K_UE   = 11'd952,"),
    ("bezug_bs", "K_BS   = 11'd339;", "K_BS   = 11'd340;"),
    ("start_frei", "K_FREI = 11'd63,", "K_FREI = 11'd64,"),
    ("filter_bs", "sy_cfo_filt_en <= ue;", "sy_cfo_filt_en <= 1'b1;"),
    ("vorwert_kontext", "assign sy_cfo_prev = (ktx_n != 4'd0) ? ktx_dtheta : sync_cfo;", "assign sy_cfo_prev = sync_cfo;"),
    ("vorwert_sync", "assign sy_cfo_prev = (ktx_n != 4'd0) ? ktx_dtheta : sync_cfo;", "assign sy_cfo_prev = ktx_dtheta;"),
    ("rahmen_fenster", "wf_r           <= cur_frame;", "wf_r           <= 16'd0;"),
    # Akquisition
    ("epoche_ohne_plus1", "K_EINS = 11'd1,", "K_EINS = 11'd0,"),
    ("epoche_hi_ab", "edn_r <=  epoch_t[31] && !tm_r[31] && !ep_lt;", "edn_r <= 1'b0;"),
    ("epoche_hi_auf", "eup_r <= !epoch_t[31] &&  tm_r[31] &&  ep_lt;", "eup_r <= 1'b0;"),
    ("epoche_hi_null", "epoch_t[47:32] <= ep_hi;", "epoch_t[47:32] <= 16'd0;"),
    ("fenster_oben", "(ds_s <= fen_s)", "(ds_s < fen_s)"),
    ("fenster_unten", "(ds_s >= -fen_s)", "(ds_s > -fen_s)"),
    ("bereich_unten", "(ds_s >= -8'sd16)", "(ds_s >= -8'sd15)"),
    ("bereich_oben", "(ds_s <= 8'sd64)", "(ds_s <= 8'sd63)"),
    ("saettigung_fehlt", "d_sat  = d_kl ? d_r[7:0] : (d_r[31] ? 8'h80 : 8'h7F);", "d_sat  = d_r[7:0];"),
    ("saettigung_vorzeichen", "d_sat  = d_kl ? d_r[7:0] : (d_r[31] ? 8'h80 : 8'h7F);",
     "d_sat  = d_kl ? d_r[7:0] : (d_r[31] ? 8'h7F : 8'h80);"),
    ("sync_t", "sync_t   <= aq_n_r;", "sync_t   <= epoch_t[31:0];"),
    ("sync_e", "aq_e_r       <= sy_rssi_e;", "aq_e_r       <= 38'd0;"),
    ("sync_cfo", "sync_cfo <= sync_cfo_roh;", "sync_cfo <= sync_cfo;"),
    ("cfo_roh", "sync_cfo_roh <= sy_cfo;", "sync_cfo_roh <= sync_cfo_roh;"),
    ("ev_acq", "ev_acq   <= 1'b1;", "ev_acq   <= 1'b0;"),
    ("ev_gain", "ev_gain <= 1'b1;", "ev_gain <= 1'b0;"),
    ("synced_once", "synced_once    <= 1'b1;", "synced_once    <= 1'b0;"),
    ("frei_null", "frei_r         <= 5'd0;\n                    z_r            <= Z_FOLGT;",
     "frei_r         <= frei_r;\n                    z_r            <= Z_FOLGT;"),
    ("dt", "dt_r  <= ds_r;", "dt_r  <= 8'd0;"),
    ("dt_abgel", "dta_r     <= ds_r;", "dta_r     <= 8'd0;"),
    ("letzte_keine", "let_r <= 3'b100;", "let_r <= 3'b010;"),
    ("zaehl_verworfen", "cnt_sy[1] <= 1'b1;", "cnt_sy[1] <= 1'b0;"),
    # RA
    ("ra_n0", "ra_n0     <= epoch_t[31:0];", "ra_n0     <= aq_n_r;"),
    ("ra_timing", "ra_timing <= d_r[15:0];", "ra_timing <= {8'd0, d_r[7:0]};"),
    ("ra_cfo", "ra_cfo    <= sync_cfo_roh;", "ra_cfo    <= sync_cfo;"),
    ("ra_ohne_bereich", "if (inr_r) begin", "if (1'b1) begin"),
    # Freilauf, Verlust
    ("halt_vergleich", "if (frei_r > halt) begin", "if (frei_r >= halt) begin"),
    ("frei_ohne_grenze", "frei_r    <= (frei_r == 5'd31) ? 5'd31 : (frei_r + 5'd1);", "frei_r    <= frei_r + 5'd1;"),
    ("zaehl_frei", "cnt_sy[0] <= 1'b1;", "cnt_sy[0] <= 1'b0;"),
    ("zaehl_verlust", "cnt_sy[2] <= 1'b1;", "cnt_sy[2] <= 1'b0;"),
    ("ev_loss", "ev_loss   <= 1'b1;", "ev_loss   <= 1'b0;"),
    ("verlust_aus_suche", "if (synced) begin                           // (E4)", "if (1'b1) begin //"),
    ("ende_ue", "if (a_neus)\n                    q_r <= Q_V0;                            // UE: weiter wie verfehlt",
     "if (1'b0)\n                    q_r <= Q_V0;"),
    ("neu_an_bs", "q_r <= (ue && (z_r != Z_RUHE)) ? Q_L : Q_IDLE;", "q_r <= (z_r != Z_RUHE) ? Q_L : Q_IDLE;"),
    # rx_en, Zähler
    ("stop_immer", "if (suche_l)\n                            sy_stop <= 1'b1;", "if (1'b1)\n                            sy_stop <= 1'b1;"),
    ("rx_en_synced", "synced <= 1'b0;\n                        cv_r   <= 1'b0;", "cv_r   <= 1'b0;"),
    ("bs_sofort", "z_r <= Z_LAEUFT;                // BS sofort", "z_r <= Z_RUHE;"),
    ("zaehl_s1_pegel", "cnt_sy    <= {sy_ev_valid && sy_ev_reset, sy_ev_valid && (sy_ev_kind == 3'd1), 3'b000};",
     "cnt_sy    <= {sy_ev_reset, sy_ev_valid && (sy_ev_kind == 3'd1), 3'b000};"),
    ("zaehl_det_art", "cnt_sy    <= {sy_ev_valid && sy_ev_reset, sy_ev_valid && (sy_ev_kind == 3'd1), 3'b000};",
     "cnt_sy    <= {sy_ev_valid && sy_ev_reset, sy_ev_valid, 3'b000};"),
    # seit C3.12: freie Suche ohne Grenze und ohne Filter; sy_stop der BS beim Abbruch in der RA-Suche
    ("frei_mit_grenze", "sy_lim_en      <= 1'b0;\n                sy_cfo_filt_en <= 1'b0;",
     "sy_lim_en      <= sy_lim_en;\n                sy_cfo_filt_en <= sy_cfo_filt_en;"),
    ("stop_bs_abbruch", "if (z_r == Z_RASU)\n                            sy_stop <= 1'b1;                // RA-Suche der BS beenden",
     "if (1'b0)\n                            sy_stop <= 1'b1;"),
]


def anker_pruefen():
    """jeder Anker genau einmal in ng_slotctl.v, Namen eindeutig → Liste der Mängel"""
    txt = open(DUT, encoding="utf-8").read()
    maengel = ["%s: Anker %d-mal" % (nm, txt.count(alt)) for nm, alt, _ in MUTANTEN if txt.count(alt) != 1]
    maengel += ["%s: Ersatz gleich dem Anker" % nm for nm, alt, neu in MUTANTEN if alt == neu]
    if len(set(nm for nm, _, _ in MUTANTEN)) != len(MUTANTEN):
        maengel.append("Namen nicht eindeutig")
    return maengel


def mutant_lauf(m, faelle):
    """eine Mutante bauen (-j 1) und alle Fälle im Zeitraffer fahren → (Name, erkannt, Text)"""
    name, alt, neu = m
    txt = open(DUT, encoding="utf-8").read()
    if txt.count(alt) != 1:
        return name, False, "Anker %d-mal gefunden" % txt.count(alt)
    md = os.path.join(B, "mut", name)
    os.makedirs(md, exist_ok=True)
    q = os.path.join(md, "ng_slotctl.v")
    open(q, "w", encoding="utf-8").write(txt.replace(alt, neu))
    exe, rc, sek = bau(os.path.join(md, "obj_dir"), os.path.join(md, "bau.log"), q, jobs=1)
    if exe is None:                             # eine Mutante, die nicht übersetzt, prüft nichts: nicht erkannt
        return name, False, "Bau scheitert (rc=%d): Ersatztext prüfen (bau.log in build/mut/%s)" % (rc, name)
    treffer = []
    for f in faelle:
        r = fall_lauf(exe, md, f, raffer=1)
        fz = sum(x[1] for x in r["v"].values()) if r["v"] is not None else -1
        if not r["ok_sum"] or fz != 0:
            treffer.append("%s %s%s" % (f["name"], "FAIL" if not r["ok_sum"] else "PASS",
                                        " Vergleichsfehler %d" % fz if fz > 0 else ""))
        shutil.rmtree(os.path.join(md, f["name"]), ignore_errors=True)
    for f in faelle:                            # Zusammentreffen im Takt gibt es nur am echten hnap_timebase
        if not f.get("echt_mut"):
            continue
        r = fall_lauf(exe, md, f, cps=128, raffer=0)
        fz = sum(x[1] for x in r["v"].values()) if r["v"] is not None else -1
        if not r["ok_sum"] or fz != 0 or not r["stim_ok"]:
            treffer.append("%s (echtes hnap_timebase) %s%s" % (f["name"], "FAIL" if not r["ok_sum"] else "PASS",
                                                               " Vergleichsfehler %d" % fz if fz > 0 else ""))
        shutil.rmtree(os.path.join(md, f["name"]), ignore_errors=True)
    shutil.rmtree(os.path.join(md, "obj_dir"), ignore_errors=True)
    try:
        os.remove(q)                            # neu erzeugbar (Anker und Ersatz in MUTANTEN): Platte sauber
    except OSError:
        pass
    return name, bool(treffer), "%d von %d Läufen: %s (Bau %.0f s)" % (
        len(treffer), len(faelle) + sum(1 for f in faelle if f.get("echt_mut")), "; ".join(treffer[:3]), sek)


def k7_mutanten(faelle, teil):
    maengel = anker_pruefen()
    merke("K7", "Mutanten-Anker: jeder genau einmal in ng_slotctl.v (%d Mutanten)" % len(MUTANTEN), not maengel,
          "; ".join(maengel[:3]))
    ok, text = schnitte(os.path.join(B, "inc"))
    if not ok:
        merke("K7", "Lader- und CORDIC-Zuteilung ausschneidbar", False, text)
        return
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
    teile = (("pruef", "all (K1–K4)", "datum"), ("pruef_echt", "echt (K5, K6)", "datum_echt"),
             ("pruef_mut1", "mutanten1 (K7)", "datum_mut1"), ("pruef_mut2", "mutanten2 (K7)", "datum_mut2"))
    pr = []
    for k, _, _ in teile:
        pr += z.get(k, [])
    n, f = len(pr), sum(1 for p in pr if not p[2])
    zeilen = ["ng/tb/slotctl – Prüfstand ng_slotctl (Ablaufsteuerung des NG-Empfangs, C3.7) am echten hnap_timebase, "
              "hnap_symtab, hnap_sync, hnap_rx_ringbuf, hnap_rx_load, hnap_fft64 und hnap_cordic, beide Rollen",
              "Aufruf: %s" % AUFRUF,
              "Teile: " + ", ".join("%s %s%s" % (t_, z.get(d_, "nicht gelaufen"), " (%d s)" % z[d_.replace("datum", "dauer")]
                                                  if d_.replace("datum", "dauer") in z else "")
                                    for _, t_, d_ in teile),
              "Sollwerte: ng/sim/sync_ablauf.py (Rechenvorschrift nach ng/fpga/c3_naht.md §3) auf dem vom Prüfstand "
              "mitgeschriebenen Stimulus; Akquisitionen der Echtläufe gegen fpga/model/hnap_fxp/sync.py. Bestand aus "
              "fpga_ng/rtl unverändert; Lader-, FFT- und CORDIC-Zuteilung wörtlich aus ng_rx_slot.v (Quelle des letzten "
              "Teils: %s; Vorgabe ng/rtl/ng_rx_slot.v, Schalter SLOTCTL_RX_SLOT), der Arbiter davor nach ng_rx_chain.v "
              "nachgebildet (bis C3.17)." % z.get("slot_quelle", os.path.relpath(SLOT, HNAP)),
              "", "Prüfpunkte"]
    for k, name, ok, wert in pr:
        zeilen.append("  %-4s %-78s %s  %s" % (k, name, "OK  " if ok else "FAIL", wert))
    for titel, schl in (("Fälle am echten hnap_timebase, Raster 128 (Summenzeile bis vor prot=)", "faelle"),
                        ("Fälle im Zeitraffer", "faelle_raffer"), ("Vektorfälle im Raster 390/391", "faelle_390"),
                        ("Echtläufe: Summenzeilen und Abdeckung", "echt")):
        zeilen += ["", titel] + (["  " + t for t in z.get(schl, [])] or ["  nicht gelaufen"])
    zeilen += ["", "Zeiten (Takte bei 100 MHz; Raster 128 = 8 576 Takte bis zum vollständigen Referenzfenster s + 67)"]
    zeilen += ["  " + t for t in z.get("zeit", [])] or ["  Teil echt nicht gelaufen"]
    zeilen += ["  " + t for t in z.get("zeit_k4", [])] or ["  Teil all nicht gelaufen"]
    zeilen += ["", "NG_TB_RESULT slotctl %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)]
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
            if os.path.isfile(pf) and os.path.getsize(pf) > 1 << 20:
                os.remove(pf)


# ---------------------------------------------------------------------------------------------------- Trockenlauf
def trocken():
    """Python-Seite ohne Verilator"""
    import tempfile
    ok = True

    def melde(gut, text):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", text), flush=True)
    td = tempfile.mkdtemp(prefix="slotctl_trocken_")
    try:
        n = sa.schreibe_vektoren(os.path.join(td, "vek"))
        vek = lies_vek(os.path.join(td, "vek"))
        abw = [f["name"] for f in vek if not f["datei_gleich"]]
        melde(n >= 15 and len(vek) == n and not abw and not any(f["n_norm"] for f in vek),
              "Vektorsatz geschrieben, gelesen, Solldateien = Modell: %d Fälle %s; "
              "Schritte mit einer Zeit vor dem vorigen: %s" % (len(vek), abw[:2] or "", ", ".join(
                  "%s %d" % (f["name"], f["n_norm"]) for f in vek if f["n_norm"]) or "keine"))
        n15 = naht15(vek)
        melde(all(g for _, g in n15), "Rechenbeispiele der Naht §15 Nr. 7: %s" % (", ".join(nm for nm, g in n15 if not g) or
                                                                                 "%d Angaben" % len(n15)))
        zus = zusatzfaelle()
        melde(len(zus) == 9, "Zusatzfälle gebaut: %s" % ", ".join(f["name"] for f in zus))
        faelle = vek + zus
        nk = nt = 0
        gut = True
        for f in faelle:
            if not f["nur_raffer"]:
                c = kommandos(f["schritte"], 128, f["takt"])
                nk += len(c)
                gut &= len(c) == len(f["schritte"]) and all(len(x) == 7 for x in c)
                schreibe_cmd(os.path.join(td, "cmd.hex"), c)
            c, t = raffer_kommandos(f["kopf"], f["schritte"], f["dups"])
            nt += t
            gut &= len(c) <= MAXCMD and sum(1 for x in c if x[0] != C_TICK) == len(f["schritte"])
            schreibe_cmd(os.path.join(td, "cmd.hex"), c)
            gut &= sum(1 for _ in open(os.path.join(td, "cmd.hex"))) == len(c) * CW
        melde(gut, "Kommandos für %d Fälle: %d am echten hnap_timebase, %d Ticks im Zeitraffer" % (len(faelle), nk, nt))
        c = kommandos(zus[0]["schritte"])
        melde(any(x[0] == 1 and x[2] == 128 - 12 for x in c) and all(x[2] == OFF for x in c if x[0] != 1),
              "ue_e10: die Akquisition kommt 12 Takte vor dem nächsten Abtastwert, alles andere %d Takte nach tb_stb" % OFF)
        c, _ = raffer_kommandos(zus[1]["kopf"], zus[1]["schritte"], zus[1]["dups"])
        melde(any(x[0] == C_TICK and x[3] == 20076 and x[4] == 1 and (x[6] & 127) == 7 and ((x[6] >> 7) & 63) == 63
                  for x in c), "ue_sperre: Zeitraffer-Tick 20 076 mit zweitem Symbolbeginn in SF0/63, smp 7")
        c, t = raffer_kommandos(zus[3]["kopf"], zus[3]["schritte"])
        melde(t < 2000 and any(x[0] == C_TICK and x[3] > M32 for x in c),
              "ue_ueberlauf: %d Ticks (ausgedünnt), Abtastnummern über 2^32" % t)
        # Mitschrift aus dem Modell schreiben, lesen, vergleichen
        nfz = nch = 0
        gut = True
        for f in faelle:
            pfad = os.path.join(td, "aus.txt")
            soll_mitschrift(f["kopf"], f["schritte"], pfad)
            d = lies_aus(pfad)
            ist = schritte_aus(d, [a[3] for op, _, a in f["schritte"] if op == "akq"] if f["kopf"].get("nur48") else None)
            g, extra, text = stimulus_gleich(f["schritte"], ist)
            gut &= g and extra == 0
            sv, sz = soll_zerlegen(sa.spiele(f["kopf"], ist)[0])
            v, gest = vergleiche(sv, sz, d)
            nch += sum(x[0] for x in v.values())
            nfz += sum(x[1] for x in v.values())
            gut &= gest == 0 and all(sv[k] == soll_zerlegen(f["soll"])[0][k] for k in EREIGNISSE)
        melde(gut and nfz == 0 and nch > 10000, "Mitschrift aus dem Modell: Stimulus zurückgelesen, %d Prüfungen, %d Fehler"
              % (nch, nfz))
        # Verfälschungen: ein Feld einer Zeilenart → die zugehörige Art meldet Fehler
        f = next(x for x in faelle if x["name"] == "bs_naht15")
        pfad = os.path.join(td, "aus.txt")
        soll_mitschrift(f["kopf"], f["schritte"], pfad)
        zeilen = open(pfad).read().splitlines()
        sv, sz = soll_zerlegen(f["soll"])

        def faelsche(kennung, feld, art, hexa=False):
            zz = list(zeilen)
            for i, z in enumerate(zz):
                w = z.split()
                if " ".join(w[:len(kennung)]) == " ".join(kennung) and len(w) > feld:
                    w[feld] = ("%x" % (int(w[feld], 16) ^ 1)) if hexa else str(int(w[feld]) + 1)
                    zz[i] = " ".join(w)
                    break
            open(pfad, "w").write("\n".join(zz) + "\n")
            v, _ = vergleiche(sv, sz, lies_aus(pfad))
            return v[art][1] >= 1 and sum(e[1] for k, e in v.items() if k not in (art, "zeit")) == 0
        for kennung, feld, art, hexa in ((("E", "SYM"), 4, "sym", False), (("E", "SYM"), 3, "sym", False),
                                         (("E", "START"), 4, "start", False), (("E", "START"), 6, "start", False),
                                         (("E", "RA"), 6, "ra", False), (("E", "RA"), 7, "ra", True),
                                         (("E", "ZAEHL"), 4, "zaehl", False), (("Z",), 4, "zustand", False),
                                         (("Z",), 11, "zustand", True), (("Z",), 16, "zustand", False)):
            melde(faelsche(kennung, feld, art, hexa), "Verfälschung %s Feld %d erkannt als „%s“" % (" ".join(kennung), feld, art))
        zz = [z for z in zeilen if not z.startswith("E RA")]
        open(pfad, "w").write("\n".join(zz) + "\n")
        melde(vergleiche(sv, sz, lies_aus(pfad))[0]["ra"][1] == 1, "fehlendes ra_stb erkannt")
        f2 = next(x for x in faelle if x["name"] == "ue_naht15_angenommen")
        soll_mitschrift(f2["kopf"], f2["schritte"], pfad)
        zz = open(pfad).read().splitlines()
        i = next(i for i, z in enumerate(zz) if z.startswith("E EPO"))
        w = zz[i].split()
        zz[i] = " ".join(w[:4] + [str(int(w[4]) + (1 << 32))])
        open(pfad, "w").write("\n".join(zz) + "\n")
        sv2, sz2 = soll_zerlegen(f2["soll"])
        melde(vergleiche(sv2, sz2, lies_aus(pfad))[0]["epoche"][1] == 1, "verfälschte obere 16 bit von epoch_t erkannt")
        # Probelauf der Echt-Szenarien mit sync.py an Stelle von hnap_sync
        melde(cfo_filter(0x00010000, 0) == 0xCCCC and cfo_filter(0, 0x00010000) == 0x3334
              and cfo_filter(0xFFFF0000, 0) == 0xFFFF3334, "CFO-Filter wie hnap_sync (13107/16384, abgerundet nach + 2^13)")
        try:
            for bauer, kurz in ((szen_ue, False), (szen_bs, False), (szen_ue, True), (szen_bs, True)):
                t0 = time.time()
                sz_ = bauer(kurz)
                st = probe(sz_)
                ab, g = abdeckung(sz_, st)
                c = kommandos(sz_["kmd"])
                dp = probe_mitschrift(sz_, st)
                sv_ = sync_vergleich(sz_, dp)
                xa = next(x for x in dp["I"] if x["op"] == "AKQ")
                xa["a"][1] = "%08x" % (int(xa["a"][1], 16) ^ 1)
                sf_ = sync_vergleich(sz_, dp)
                melde(sv_["abw"] == 0 and sv_["akq"] > 0 and sv_["gleich"] == sv_["akq"] + sv_["ende"]
                      and sv_["ende"] == sz_["plan"].count(None) and sf_["abw"] == 1,
                      "Echt-Szenario %s%s: Vergleich je Suche mit sync.py – %d Akquisitionen, %d Suchen ohne, %d "
                      "abweichend, %d abgebrochen; verfälschtes Frequenzwort erkannt" % (
                          sz_["name"], " kurz" if kurz else "", sv_["akq"], sv_["ende"], sv_["abw"], sv_["abgebrochen"]))
                melde(g and len(sz_["strom"]) <= MAXSTROM and len(c) == len(sz_["kmd"]),
                      "Echt-Szenario %s%s mit sync.py: %s (%d Abtastwerte, %.1f s)" % (
                          sz_["name"], " kurz" if kurz else "", ab[1][6:150], len(sz_["strom"]), time.time() - t0))
        except ImportError as e:
            melde(False, "Echt-Szenarien: %s" % e)
        maengel = anker_pruefen()
        melde(not maengel, "Mutanten-Anker: %d Mutanten, jeder Anker genau einmal %s" % (len(MUTANTEN), "; ".join(maengel[:4])))
        g, text = schnitte(os.path.join(td, "inc"))
        melde(g, "Lader- und CORDIC-Zuteilung aus ng_rx_slot.v ausschneidbar (%s)" % text)
        print("%d Fälle (%d aus dem Vektorsatz, %d Zusatz), %d Mutanten" % (len(faelle), len(vek), len(zus), len(MUTANTEN)))
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print("TROCKEN %s" % ("PASS" if ok else "FAIL"))
    return ok


# ---------------------------------------------------------------------------------------------------- Hauptablauf
def main():
    if "--trocken" in sys.argv:
        return 0 if trocken() else 1
    t_anfang = time.time()
    os.makedirs(LOG, exist_ok=True)
    z = zustand_lies()
    jetzt = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    if "--mutanten" in sys.argv:
        teil = int(sys.argv[sys.argv.index("--mutanten") + 1])
        vek, zus = k2_vektoren()
        del pruef[:]
        k7_mutanten(vek + zus, teil)
        z["pruef_mut%d" % teil] = list(pruef)
        z["datum_mut%d" % teil] = jetzt
        z["dauer_mut%d" % teil] = int(time.time() - t_anfang + 0.5)
    elif "--echt" in sys.argv:
        vek, zus = k2_vektoren()
        del pruef[:]
        exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
        merke("K3", "Verilator-Bau tb_slotctl (Teil echt)", exe is not None, "rc=%d, %.0f s" % (rc, sek))
        echt, zeit, f390 = [], [], []
        if exe:
            try:
                echt, laeufe, mess = k5_echt(exe)
                zeit = k6_zeit(mess)
            except ImportError as e:
                merke("K5", "Echt-Szenarien bauen (numpy, sync_messung, hnap_fxp)", False, str(e))
            erg = faelle_fahren(exe, os.path.join(B, "r390"), [f for f in vek + zus if f["name"] in RASTER_390], cps=0)
            f390 = melde_faelle("K5", "Vektorfälle im Raster 390/391", erg)
            e10 = [r["e10"] for r in erg if r["name"] == "ue_e10"]
            merke("K5", "ue_e10 im Raster 390/391: die Epoche wirkt erst ab t + 2 (E10 gefahren)", e10 == [True],
                  "wirk = t + 2 beobachtet" if e10 == [True] else "nicht beobachtet")
        z.update(datum_echt=jetzt, pruef_echt=list(pruef), echt=echt, zeit=zeit, faelle_390=f390,
                 dauer_echt=int(time.time() - t_anfang + 0.5))
    else:
        k1_lint()
        vek, zus = k2_vektoren()
        exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
        merke("K3", "Verilator-Bau tb_slotctl", exe is not None, "rc=%d, %.0f s" % (rc, sek))
        fz, fr = [], []
        if exe:
            erg = faelle_fahren(exe, os.path.join(B, "t128"), [f for f in vek + zus if not f["nur_raffer"]])
            fz = melde_faelle("K4", "echtes hnap_timebase", erg)
            dc = [r["dcyc"] for r in erg if r.get("dcyc") and not r["takt"]]
            merke("K4", "echtes hnap_timebase: st_req genau 4 Takte nach tb_stb in jedem Fall ohne Zusammentreffen im Takt",
                  dc and all(x == (4, 4) for x in dc), "%d Fälle mit Symbolereignissen, %s … %s Takte" % (
                      len(dc), min(x[0] for x in dc) if dc else "–", max(x[1] for x in dc) if dc else "–"))
            ac = [r["acyc"] for r in erg if r.get("acyc") and not r["takt"]]
            merke("K4", "echtes hnap_timebase: epoch_stb/ra_stb genau 6 Takte nach sy_acq in jedem Fall ohne Zusammentreffen",
                  ac and all(x == (6, 6) for x in ac), "%d Fälle mit Epochenbefehl oder ra_stb, %s … %s Takte" % (
                      len(ac), min(x[0] for x in ac) if ac else "–", max(x[1] for x in ac) if ac else "–"))
            gl = {r["name"]: r for r in erg if r["takt"]}
            dg = [r["dcyc"] for r in gl.values() if r.get("dcyc")]
            ag = [r["acyc"] for r in gl.values() if r.get("acyc")]
            merke("K4", "Zusammentreffen im Takt: st_req höchstens %d Takte nach tb_stb (hinter einer verworfenen "
                  "Akquisition ohne Verlust), mehr als 4 erreicht" % ST_REQ_MAX,
                  len(gl) == 3 and dg and max(x[1] for x in dg) <= ST_REQ_MAX and max(x[1] for x in dg) > 4,
                  "%d Fälle, %s … %s Takte" % (len(gl), min(x[0] for x in dg) if dg else "–",
                                              max(x[1] for x in dg) if dg else "–"))
            merke("K4", "Zusammentreffen im Takt: epoch_stb/ra_stb höchstens %d Takte nach sy_acq (hinter dem Tick), "
                  "mehr als 6 erreicht" % ACQ_MAX,
                  ag and max(x[1] for x in ag) <= ACQ_MAX and max(x[1] for x in ag) > 6,
                  "%s … %s Takte" % (min(x[0] for x in ag) if ag else "–", max(x[1] for x in ag) if ag else "–"))
            e10 = [r["e10"] for r in erg if r["name"] == "ue_e10"]
            merke("K4", "ue_e10 am echten hnap_timebase: die Epoche wirkt erst ab t + 2 (E10 gefahren)", e10 == [True],
                  "wirk = t + 2 beobachtet" if e10 == [True] else "nicht beobachtet")
            t_ohne, t_mit = {}, {}
            for r in erg:
                if r.get("d"):
                    takte_aus(r["d"], t_mit if r["takt"] else t_ohne)
            zk4 = (["Vektor- und Zusatzfälle am echten hnap_timebase, Raster 128, Ersatz für hnap_sync (Teil all), ohne "
                    "Zusammentreffen im Takt:"] + ["  " + s for s in takte_zeilen(t_ohne)]
                   + ["Fälle mit Zusammentreffen im Takt (ue_gleich, ue_gleich_sym, bs_gleich: Puls einen Takt vor, im "
                      "Takt von oder einen Takt nach tb_stb):"] + ["  " + s for s in takte_zeilen(t_mit)])
            for r in erg:
                r.pop("d", None)
            erg = faelle_fahren(exe, os.path.join(B, "raffer"), vek + zus, raffer=1)
            fr = melde_faelle("K4", "Zeitraffer", erg)
        z.update(datum=jetzt, pruef=list(pruef), faelle=fz, faelle_raffer=fr, zeit_k4=zk4 if exe else [],
                 dauer=int(time.time() - t_anfang + 0.5))
    z["slot_quelle"] = os.path.relpath(SLOT, HNAP)
    json.dump(z, open(ZUSTAND, "w"), indent=1)
    zeile = schreibe_ergebnis(z)
    aufraeumen()
    print(zeile)
    return 0 if " PASS " in zeile else 1


if __name__ == "__main__":
    sys.exit(main())
