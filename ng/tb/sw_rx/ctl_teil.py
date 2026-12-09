"""ctl_teil.py – Teil ctl des Prüfstands ng/tb/sw_rx (C1.9): ng/rtl/ng_rx_ctl.v mit ng/rtl/ng_rxq_pack.v und ng_sw_rx am
kleinen Treiber tb_rx_ctl.v (Nachbild ng_rx_slot und ng_ldpc_dec, Befehlsstrom aus diesem Skript).

Aufruf über run_sw_rx.py --ctl (make ctl). Prüfpunkte:
  C1  Bau tb_rx_ctl mit den Quellen C1 und mit denen des Stands M2 (ng/stand/m2_c0_2026-11-28.tar.gz, `define M2)
  C2  sw_en = 1, Szenarien ue (Klassen K0/KU, Halten von D0 bis sw_fertig, Schlitzwahl aus sw_satz nur bei gleichem
      Unterrahmen, Verlust Fenster/Rückstau/Auftrag/Dekoder je für Datenschlitz und Steuerbereich, verfallener
      Form-1-Auftrag → sr_fehl 3, verfallener Datenschlitz → Verlustpaket) und bs (Wahl aus lat_rxd mit rv aus [11:10],
      Nutzer und W5.kennung, Stufe 15 → kein Auftrag, Art-1-Eintrag an der BS → kein Auftrag): Aufträge an ng_rx_slot
      (n0, Stufe, Kennung, Startwert, Form, Maske), Dekodieraufträge (Stufe, rv, neu, Platz), Pakete 0xA7 Wort für Wort
      (Kopf W0–W5, Nutzbytes, Verlustpakete len 0), Paket Typ 10 und Sätze über ng_sw_rx, Zählerpulse cnt_verl je
      Ursache, sr_*; D0 wird erst nach sw_fertig vergeben
  C4  11 Mutanten auf den C1-Wegen von ng_rx_ctl (rv der BS, Halten von D0, sf-Vergleich, W5.kennung, Verlustursache,
      Magic, Klasse, Art-Prüfung, Marke beim Verfall, Prozess, Verlustpaket nur bei sw_en = 1): jede muss einen Prüfpunkt
      von C2/C3 scheitern lassen
  C3  sw_en = 0, Szenario alt (UE mit DLCTRL-Schatten, BS mit Zuweisung/USERTAB/ctx_valid, Fensterfehler): Mitschrift
      (Aufträge, Dekodieraufträge, Pakete 0xA6, err_slot, r_frei – jeweils mit Takt) bitgleich zum Stand M2; dazu die
      Sollwerte von Hand; Art-1-Eintrag bei sw_en = 0 wie LEER (nur C1)
Entscheidungen (Prüfstand): Ereignisse, Messwerte, Bänke kommen zu festen Zeiten aus dem Befehlsstrom; die Bezüge auf
„Auftrag j“ (Kennung, Stufe, Maske) löst der Treiber aus den angenommenen Aufträgen auf. Die Nutzbytes je
Dekodierauftrag liegen fest (Stufenlänge, CRC16 gut).

C2 (Arbeitspaket C2.9; ng/fpga/c2_naht.md §5.2–§5.4, §11 Nr. 2, 3, 7). Die Prüfpunkte C1–C4 bleiben unverändert (harq_en =
ue_t2_akt = 0, k_slot = 0; Stand C1: 33 Prüfpunkte im Teil ctl, 103 im ganzen Prüfstand). Neu:
  C1  dazu Bau tb_rx_ctl mit den eingefrorenen Quellen des Stands C1a (ng/stand/c1a_rtl, `define C1A)
  C5  Szenarien ue_harq (UE, harq_en = 1, Kennung 0x1234: Vektoren V1, V2, V3 der Naht, Rundsendung auf Prozess 7,
      Fensterfehler und dj_err einer Wiederholung, NG_HARQ.clr), bs_harq (BS, harq_en = 1: RX_DESC 0x9943 = Naht §11 Nr. 3,
      Sendungszähler bis zur Sättigung), ue_klasse (KT → job_maske 100, KTU → kein Auftrag und Paket Typ 10 mit
      verloren 5, KU, K0; k_slot → W1.slot des k-Pakets), bs_stau1/bs_stau0 (6 Rückstauverluste bei stehendem Paketbau:
      harq_en = 1 → 5 Verlustpakete aus Überlauf und Vormerkplatz, harq_en = 0 → 1 wie C1): Aufträge, Dekodieraufträge
      (rv, neu, Platz), Pakete Wort für Wort samt W5 (neu, sendungen, platz), Sätze (platz = Prozess, neu = NDI), Paket
      Typ 10, sr_*, cnt_verl, cnt_komb, ng_harq_st je Änderung gegen das Merker-Modell (Klasse Merker nach Naht §5.3),
      dazu die Zahlen der Naht von Hand
  C6  Mutanten auf den C2-Wegen von ng_rx_ctl, ng_sw_rx, ng_rxq_pack: jede muss einen Prüfpunkt von C5 scheitern lassen
  C7  harq_en = ton_en = 0: Mitschrift (alle Zeilen mit Takt) der Szenarien ue, bs, alt, alt_art1, bs_stau0 mit den
      Quellen von C2 = mit den Quellen des Stands C1a (Grundregel C2-Naht §1 Nr. 1)

C2.14 (Einzelprüfung PL): zu C5 ein GEGENMODELL aus dem verbindlichen Modell ng/sim/rahmen_fest_rx.py, unabhängig vom
Merker-Modell dieses Skripts: Schlitzsätze = rahmen_fest_rx.steuer_saetze (harq_en wie im Szenario), HARQ-Zustand =
rahmen_fest_rx._Harq (entscheid, neu_ue, sendungen, annahme, abgelehnt, clr), W5 = rahmen_fest_rx.w5_wort, Paket Typ 10
bei KTU = rahmen_fest_rx.sw_paket(…, VERL_NICHT_HOERBAR). Verglichen wird die RTL-Mitschrift damit (Prüfpunkte
„Gegenmodell“ in C5): Dekodieraufträge (Stufe, rv, neu, Platz), W5 jedes Daten-/Verlustpakets, NG_HARQ je Änderung,
cnt_komb, Sätze bei sw_fertig, Typ 10 bei KTU. ENTSCHEIDUNG (C2-Naht §5.3, §0 Nr. 17): NG_HARQ.ndi wird nur für Prozesse
mit bekannt = 1 verglichen (nach NG_HARQ.clr löscht das RTL n, das Modell nicht – beides zulässig); die Folge der
Werte wird nach dieser Maske neu gebildet (gleiche Nachbarn zusammengefasst). --trocken prüft, dass Gegenmodell und
Merker-Modell dieselben Sollwerte liefern.

C3 (Arbeitspaket C3.9; ng/fpga/c3_naht.md §1 Nr. 8, §4.1, §6, §8.1, §10 Nr. 2, 3). Der Treiber baut mit den Quellen von C3:
ng_rx_ctl mit cur_base/cur_frame/cur_sf (verdrahtet wie in Stufe 1: cur_base = role_ue ? cur_n − 67 : cur_n), ng_sw_rx am
ECHTEN ng_tbv. Die Steuerworte aller Szenarien sind jetzt T3-Worte (run_sw_rx.KODE), die Sollwerte kommen aus
steuer_fest.empfang(…, kode="T3"); sonst sind die Szenarien und Prüfpunkte C1–C6 unverändert.
  C1  dazu wie bisher die Bauten mit den Quellen der Stände M2 und C1a (alte Portlisten; C1a mit Weiche und hnap_rx_backend)
  C7  neue Eingänge in Ruhe (Stufe 1), harq_en = ton_en = 0: Mitschrift mit Takt = Stand C1a für die Szenarien OHNE
      Steuerworte (bs, alt, alt_art1, bs_stau0). Das Szenario ue ist aus C7 ENTFALLEN: seine Worte sind T3-Worte, der
      Stand C1a dekodiert T2 (Naht §8.1) – es bleibt in C2 gegen das Modell geprüft.
Neu, Teil ctl3 (run_sw_rx.py --ctl3, make ctl3; Funktion lauf_c3):
  C9  Szenarien im Raster 128 (8 704 Takte je Symbol): ue_sb (UE: Ereignis Typ 11 Art 2 mit sb_lesen → Auftrag Form 2
      und Begleitung sr_form 2, Paket Typ 11 gültig = Naht §15 Nr. 2, Block aus lauter Nullen mit crc_ok 0, nicht hörbar
      unter ue_u1_akt → sr_fehl 5 einen Takt nach dem Ereignis und Paket verloren 5, ohne sb_lesen nichts, Art 3 am UE
      nichts, Auftrag verfallen/abgelehnt → verloren 3, Fenster/Rückstau → verloren 1/2 ohne Verlustpaket von ng_rx_ctl,
      ein Datenschlitz wartet nicht auf Form 2, der Steuerbereich danach läuft unverändert) und bs_ra (BS: ra_stb →
      Auftrag Form 3 mit n0 = ra_n0, sj_vorw0 = ra_vorw, Startwert 0 bzw. ra_cfo, Begleitung sr_form 3 mit sr_timing,
      Paket Typ 12 = Naht §15 Nr. 3, 6 mit rach_timing in W5, ev_ra nach dem Paket, Nullblock, verfallen, Fensterfehler,
      ra_stb bei sw_en = 0, rx_en = 0 und am UE ohne Wirkung, Art 2/3 an der BS ohne Wirkung)
  C10 Mutanten auf den C3-Wegen von ng_rx_ctl: jede muss einen Prüfpunkt von C9 scheitern lassen
  C11 dieselben Szenarien im Raster 390/391 (26 562,5 Takte je Symbol)
"""
import os
import subprocess
import tarfile

import numpy as np

import run_sw_rx as r

rfx = r.rfr                                              # C2.14: ng/sim/rahmen_fest_rx.py (Gegenmodell)

CW = 8
EK = 0x2A5C
DTH = 0x01234567
TB = os.path.join(r.HERE, "tb_rx_ctl.v")
M2_TAR = os.path.join(r.NG, "stand", "m2_c0_2026-11-28.tar.gz")
C1A = os.path.join(r.NG, "stand", "c1a_rtl")             # C2: eingefrorener RTL-Stand C1a (nicht ändern)
EK2 = 0x1234                                             # C2: Kennung der Vektoren C2-Naht §11
WEICHE_ANF = "    // C1: Weiche am x-Anschluss des Viterbi (Naht §5.2)"       # C3: nur noch im Stand C1a vorhanden
WEICHE_END = "    hnap_rx_backend #("
OHNE_MUT = False                                          # C4: run_sw_rx.py --ohne-mutanten lässt C4/C6/C10 aus
MAXSB_TB = 16                                            # C3: tb_rx_ctl.v MAXSB (Softwertsätze der Blöcke)
MAXTAKTE_C3 = 12000000                                   # C3: Zeitgrenze der Läufe des Teils ctl3 (Raster 390/391)
SBK_W = 4160                                             # C2.14: Worte je Dekodierauftrag in sbk.hex (tb_rx_ctl.v)
DEC_QUELLEN = [os.path.join(r.RTL, m + ".v") for m in ("ng_ldpc_dec", "ng_ldpc_dec_in", "ng_ldpc_dec_harq",
                                                        "ng_ldpc_dec_core", "ng_ldpc_dec_spur", "ng_ldpc_dec_vz",
                                                        "ng_ldpc_dec_ram", "ng_ldpc_rom")]
LDPC_H = 8                                               # C2.14: wie ng_rx_chain.v (C2-Naht §5.1)
HOP_KEIN, HOP_SETZ, HOP_LOES = 0, 1, 2                   # C2: wie ng_rx_ctl.v (Wirkung auf den Merker g)


def f_e(st):
    return 1040 if st <= 4 else (2080 if st <= 8 else (3120 if st <= 11 else 4160))


def weiche_schneiden(chain, ziel):
    """Weiche am x-Anschluss wörtlich aus ng_rx_chain.v eines alten Stands (Kommentar WEICHE_ANF bis vor WEICHE_END) →
    ziel; → Zeilenzahl (C3: aus run_sw_rx.py hierher gezogen, gebraucht nur noch für den Bau mit dem Stand C1a)"""
    txt = open(chain).read()
    if txt.count(WEICHE_ANF) != 1 or txt.count(WEICHE_END) != 1:
        return 0
    a = txt.index(WEICHE_ANF)
    b = txt.index(WEICHE_END)
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    open(ziel, "w").write("// wörtlich aus %s (ctl_teil.py weiche_schneiden)\n" % chain + txt[a:b])
    return txt[a:b].count("\n")


class Szenario:
    def __init__(self, name):
        self.name = name
        self.cmd = []
        self.soft = []          # Sätze zu 240 Worten {adr13, q6}
        self.dec = []           # je Dekodierauftrag: Bytes
        self.tag = 0            # nächste Marke in ng_rx_ctl
        self.jobs = []          # angenommene Aufträge: dict
        self.sj = []            # Soll SJ: (n0, stufe, kenn, dtheta, form, maske)
        self.dj = []            # Soll DJ: (stufe, rv, neu, platz, maxit)
        self.pkt = []           # Soll Pakete (Daten/Verlust), Worte
        self.typ10 = []         # Soll Pakete Typ 10
        self.sr = []            # Soll sr_*: (fehl, frame, sf, maske)
        self.cv = [0, 0, 0, 0]  # Soll Zählerpulse je Bit
        self.fertig = []        # Soll (sf, satz)
        self.dlc = []           # Soll ue_dlctrl
        self.halten = []        # (Index SJ des D0, Index FERTIG): SJ nach FERTIG
        self.es = 0             # Soll err_slot-Pulse (mindestens)
        self.hq = []            # C2: Soll ng_harq_st je Änderung (Werte)
        self.hq_letzt = 0       # C2
        self.kb = 0             # C2: Soll cnt_komb-Pulse
        self.hand = []          # C2: (Name, Funktion(x) → (ok, Text)) – Zahlen der Naht von Hand
        self.marke = {}         # C2: Name → Index in pkt/dj/typ10/hq
        self.gm = None          # C2.14: Sollwerte aus dem Gegenmodell rahmen_fest_rx (gm_an), sonst None
        self.sbk = []           # C2.14 (dec_teil): Softwerte je Dekodierauftrag für den echten Decoder (+sbk=)
        self.softb = []         # C3: Softwertsätze der Blöcke (Form 2/3), je bis 720 Worte {adr13, q6}
        self.kpkt = []          # C3: Soll Pakete Typ 10/11/12 in ihrer Folge (Szenarien des Teils ctl3)
        self.sfz = []           # C3: Soll SF-Zeilen (sr_form, sr_timing) je sr_mess mit sr_form ≠ 1
        self.sv = []            # C3: Soll Aufträge (Index) mit sj_vorw0 = 1
        self.cb = [0, 0, 0, 0]  # C3: Soll Zählerpulse cnt_sb_ok, cnt_sb_bad, cnt_ra_ok, cnt_ra_bad
        self.ra = 0             # C3: Soll ev_ra-Pulse
        self.sn = []            # C4: Soll (Auftrag j, sj_idx) der Aufträge „nur Referenz“
        self.snr = []           # C4: Soll Begleitung mit sr_nref: (fehl, nutzer, frame, sf)

    def gm_an(self, ue_harq):
        """C2.14: Gegenmodell einschalten; ue_harq = NG_HARQ und cnt_komb vergleichen (UE mit harq_en = 1)"""
        self.gm = dict(w5=[], dj=[], hq=[], hq_letzt=0, kb=0, fertig=[], t10={}, ue_harq=ue_harq)

    def c(self, op, dt, *a):
        a = list(a) + [0] * (6 - len(a))
        self.cmd.append([op, dt] + [int(v) & ((1 << 64) - 1) for v in a])

    def set(self, sel, wert, dt=2):
        self.c(2, dt, sel, wert)

    def ev(self, ent, n, frame, sf, dt=10, rach=0):
        self.c(1, dt, ent, n, frame, sf, rach)

    def mess(self, j, fehl, dth, tau, pg, pu, dt=10):
        self.c(3, dt, j, fehl, dth & r.M32, tau & 0x1FF, pg, pu)

    def bytes_neu(self, stufe, seed):
        ln = r.F_LEN[stufe]
        rng = np.random.default_rng([77, seed])
        b = [int(v) for v in rng.integers(0, 256, ln - 2)]
        cr = r.fx_crc.crc16(b)
        return b + [cr >> 8, cr & 255]

    def schreib(self):
        dateien = {}
        w = []
        for x in self.cmd:
            w += x
        w += [0, 0, 0, 0, 3000, 0, 0, 0]
        dateien["cmd.hex"] = r.hex64(w)
        w = []
        for s in self.soft:
            w += s
        dateien["soft.hex"] = r.hex64(w or [0])
        w = []
        for b in self.dec:
            w += [len(b)] + b + [0] * (511 - len(b))
        dateien["dec.hex"] = r.hex64(w or [0])
        w = []
        for s in self.softb:    # C3: je Satz 720 Worte
            w += list(s) + [0] * (720 - len(s))
        dateien["softb.hex"] = r.hex64(w or [0])
        if self.sbk:            # C2.14: je Auftrag SBK_W Worte zu 6 bit (Zweierkomplement), Strom e
            z = []
            for q in self.sbk:
                v = [int(x) & 0x3F for x in q]
                z += ["%02X" % x for x in v + [0] * (SBK_W - len(v))]
            dateien["sbk.hex"] = "\n".join(z) + "\n"
        return dateien


def soft_satz(worte):
    """Softwerte (240, s6) aus drei AL1-Worten je SE [(n, kennung) | None], None = Zufall → (soft, schreib)"""
    rng = np.random.default_rng([31, len(worte)])
    q = []
    for w in worte:
        if w is None:
            q.append(rng.integers(-31, 32, 80))
        else:
            q.append(r.sende_soft(r.wort_bits(w[0], w[1]), 80))        # C3: Kode des Prüfstands (T3)
    soft = np.concatenate(q)
    schreib = [((i << 10 | j) << 6) | (int(soft[2 * j + i]) & 0x3F) for j in range(120) for i in range(2)]
    return [int(v) for v in soft], schreib


def nz(rr, maske, stufe, harq, ndi, rvi, f):
    return (rr << 19) | (maske << 15) | (stufe << 11) | (harq << 8) | (ndi << 4) | (rvi << 2) | f


def daten_paket(c, typ, user, stufe, frame, sf, slot, rv, cfo, tau, e, pg, pu, w5, byt):
    ln = r.F_LEN[stufe]
    ok = r.fx_crc.crc16(byt[:ln - 2]) == ((byt[ln - 2] << 8) | byt[ln - 1])
    w = [((0xA7 if c else 0xA6) << 24) | (typ << 20) | (user << 16) | (stufe << 12) | ln,
         (frame << 16) | (sf << 13) | (slot << 11) | (rv << 9) | (int(ok) << 8) | ((sf & 1) << 7) | (1 << 6) | 7,
         cfo & r.M32, r.w3(tau, e), r.norm_w4(pg, pu)]
    return w + ([w5] if c else []) + r.worte_bytes(byt)


def verlust_paket(typ, user, stufe, frame, sf, slot, rv, w5):
    return [(0xA7 << 24) | (typ << 20) | (user << 16) | (stufe << 12),
            (frame << 16) | (sf << 13) | (slot << 11) | (rv << 9) | ((sf & 1) << 7), 0, 0, 0, w5]


def w5_daten(kenn, proz, verl):
    return (kenn << 16) | (proz << 13) | (1 << 12) | (verl << 4)


class Mess:
    """Messwerte eines Auftrags (fest aus j abgeleitet)"""
    def __init__(self, j):
        rng = np.random.default_rng([99, j])
        self.dth = int(rng.integers(0, 1 << 32))
        self.tau = int(rng.integers(-256, 256))
        self.pg = int(rng.integers(0, 1 << 40))
        self.pu = int(rng.integers(0, 1 << 36))
        self.e = (0x0101 * (j + 1)) & 0xFFFF


# ---------------------------------------------------------------------------------------------------- Szenario ue
def szenario_ue():
    S = Szenario("ue")
    S.set(1, 1)
    S.set(2, 1)
    S.set(0, 1)
    S.set(10, DTH)
    S.set(3, 0)
    S.set(6, EK | (1 << 16) | (1 << 17))                    # ek, associated, bc
    F = 0x0123

    def form1(sf, n, maske, dt=20):
        S.ev(0xB01, n + 67, F, sf, dt=dt)
        j = len(S.jobs)
        S.jobs.append(dict(form=1, stufe=0, kenn=S.tag, maske=maske, sf=sf))
        S.sj.append((n, 0, S.tag, DTH, 1, maske))
        S.tag += 1
        return j

    def daten(slot, sf, n, satz, dt=20):
        """Datenschlitz-Ereignis; satz = dict aus steuer_saetze oder None (kein Auftrag) → j oder None"""
        S.ev(0xB00 | (slot << 6), n + 67, F, sf, dt=dt)
        if satz is None:
            return None
        j = len(S.jobs)
        S.jobs.append(dict(form=0, stufe=satz["stufe"], kenn=S.tag, satz=satz, sf=sf, slot=slot))
        S.sj.append((n, satz["stufe"], S.tag, DTH, 0, 0))
        S.tag += 1
        return j

    def steuer(j, worte, sf, maske):
        """Messwerte und Softwerte des Steuerbereichs j; → Sätze (Modell)"""
        M = Mess(j)
        S.mess(j, 0, M.dth, M.tau, M.pg, M.pu, dt=400)
        S.sr.append((0, F, sf, maske))
        soft, schreib = soft_satz(worte)
        S.soft.append(schreib)
        S.c(4, 20, j, len(S.soft) - 1)
        f = dict(art=0, soft=soft, maske=maske, ek=EK, assoc=1, bc=1, fehl=0, frame=F, sf=sf, dth=M.dth, tau=M.tau,
                 e=M.e, pg=M.pg, pu=M.pu)
        s = r.erwartung(f)
        S.typ10.append(s["pkt"])
        S.dlc.append(s["dlc"])
        S.fertig.append((sf, s["satz"]))
        E = r.empfang_sw(soft, maske, EK, 1, 1)
        satz, _ = r.rfr.steuer_saetze(E, sf)
        return satz

    def steuer_verloren(sf, maske, fehl):
        f = dict(art=1, soft=None, maske=maske, ek=EK, assoc=1, bc=1, fehl=fehl, frame=F, sf=sf, dth=0, tau=0, e=0,
                 pg=0, pu=0)
        s = r.erwartung(f)
        S.typ10.append(s["pkt"])
        S.dlc.append(s["dlc"])
        S.fertig.append((sf, s["satz"]))
        S.sr.append((fehl, F, sf, maske))

    def bank_ok(j, dt=40):
        J = S.jobs[j]
        M = Mess(j)
        S.mess(j, 0, M.dth, M.tau, M.pg, M.pu, dt=dt)
        S.c(5, 30, j)
        st_ = J["stufe"]
        sa = J["satz"]
        S.dj.append((st_, sa["rv"], 1, 0, 20))
        byt = S.bytes_neu(st_, len(S.dec))
        S.dec.append(byt)
        S.pkt.append(daten_paket(1, 0 if sa["art"] == 1 else 1, 0, st_, F, J["sf"], J["slot"], sa["rv"], M.dth, M.tau,
                                 M.e, M.pg, M.pu, w5_daten(sa["kennung"], sa["prozess"], 0), byt))

    def verlust(j, verl):
        J = S.jobs[j]
        sa = J["satz"]
        S.pkt.append(verlust_paket(0 if sa["art"] == 1 else 1, 0, J["stufe"], F, J["sf"], J["slot"], sa["rv"],
                                   w5_daten(sa["kennung"], sa["prozess"], verl)))
        S.cv[verl - 1] += 1

    # ---- Unterrahmen 3, Klasse K0: SE0 eigenes Wort (Schlitze 0, 2), SE1 Rundsendung (Schlitze 0, 1), SE2 UL-Wort
    n = 10000
    j0 = form1(3, n, 7)
    satz = steuer(j0, [(nz(0, 0b0101, 4, 2, 0, 1, 0), EK), (nz(0, 0b0011, 6, 5, 0, 2, 0), 0xFFFF),
                       (nz(1, 0b1001, 3, 0, 0, 0, 0), EK)], 3, 7)
    # D0 kommt, während der Steuerbereich noch ausgewertet wird: muss bis sw_fertig warten
    jd0 = daten(0, 3, n + 136, satz[0], dt=300)
    S.halten.append((len(S.sj) - 1, len(S.fertig) - 1))
    S.c(0 + 2, 9000, 99, 0)                                 # Wartebefehl (SET auf unbenutzte Auswahl)
    bank_ok(jd0)
    jd1 = daten(1, 3, n + 4 * 68, satz[1], dt=200)
    M = Mess(jd1)
    S.mess(jd1, 1, M.dth, M.tau, M.pg, M.pu, dt=100)        # Fensterfehler → Verlustpaket verloren 1
    verlust(jd1, 1)
    jd2 = daten(2, 3, n + 4 * 68 + 14 * 68, satz[2], dt=3000)
    S.set(16, 1)                                            # Dekoder lehnt ab → verloren 4
    M = Mess(jd2)
    S.mess(jd2, 0, M.dth, M.tau, M.pg, M.pu, dt=50)
    S.c(5, 30, jd2)
    S.dj.append((satz[2]["stufe"], satz[2]["rv"], 1, 0, 20))
    S.dec.append([])
    verlust(jd2, 4)
    daten(3, 3, n + 4 * 68 + 28 * 68, None, dt=3000)        # Schlitz 3: kein Satz → kein Auftrag
    # D0 eines Unterrahmens (4), dessen Steuerbereich-Ereignis fehlt: die Sätze von Unterrahmen 3 (Schlitz 0 belegt)
    # gelten nicht, weil sw_sf = 3 ≠ 4 → kein Auftrag
    daten(0, 4, n + 64 * 68 + 136, None, dt=2000)

    # ---- Unterrahmen 4, Klasse KU: AL2-Wort (eigen) in SE0+SE1 für Schlitz 3; D3 wird gesperrt und verfällt
    S.set(3, 1, dt=3000)
    n = 30000
    j1 = form1(4, n, 3)
    w = (nz(0, 0b1000, 1, 7, 0, 3, 0), EK)
    soft, schreib = None, None
    # AL2: Ring über 160 Bit in SE0+SE1, SE2 Zufall
    q = np.concatenate([r.sende_soft(r.wort_bits(*w), 160), np.random.default_rng(5).integers(-31, 32, 80)])
    M = Mess(j1)
    S.mess(j1, 0, M.dth, M.tau, M.pg, M.pu, dt=400)
    S.sr.append((0, F, 4, 3))
    S.soft.append([((i << 10 | jj) << 6) | (int(q[2 * jj + i]) & 0x3F) for jj in range(120) for i in range(2)])
    S.c(4, 20, j1, len(S.soft) - 1)
    f = dict(art=0, soft=[int(v) for v in q], maske=3, ek=EK, assoc=1, bc=1, fehl=0, frame=F, sf=4, dth=M.dth,
             tau=M.tau, e=M.e, pg=M.pg, pu=M.pu)
    s = r.erwartung(f)
    S.typ10.append(s["pkt"])
    S.dlc.append(s["dlc"])
    S.fertig.append((4, s["satz"]))
    E = r.empfang_sw(q, 3, EK, 1, 1)
    satz4, _ = r.rfr.steuer_saetze(E, 4)
    S.c(2, 9000, 99, 0)
    for k in range(3):
        daten(k, 4, n + (4 + 14 * k) * 68, satz4[k], dt=500)
    S.set(15, 1)                                            # Sperre: der Auftrag für D3 wird nicht angenommen
    # D3 wird angeordnet (Marke vergeben beim Verfall) – kein SJ-Eintrag, aber Verlustpaket verloren 3
    S.ev(0xB00 | (3 << 6), n + 46 * 68 + 67, F, 4, dt=500)
    J3 = dict(form=0, stufe=satz4[3]["stufe"], kenn=S.tag, satz=satz4[3], sf=4, slot=3)
    S.tag += 1                                              # verf_dat vergibt die Marke
    # ---- Unterrahmen 5: SREF-Auftrag (gesperrt) verfällt mit D0 → sr_fehl 3; D0 wartet auf sw_fertig, Satz art 0
    S.set(3, 0, dt=500)
    n = 50000
    S.ev(0xB01, n + 67, F, 5, dt=200)                       # verfällt D3 (Verlustpaket 3); Form-1-Auftrag gesperrt
    S.pkt.append(verlust_paket(0, 0, J3["stufe"], F, 4, 3, J3["satz"]["rv"],
                               w5_daten(J3["satz"]["kennung"], J3["satz"]["prozess"], 3)))
    S.cv[2] += 1
    S.ev(0xB00, n + 136 + 67, F, 5, dt=500)                 # verfällt den Form-1-Auftrag → sr_fehl 3, Typ 10 verloren 3
    S.cv[2] += 1
    S.tag += 0                                              # Form-1-Verfall vergibt keine Marke
    steuer_verloren(5, 7, 3)
    S.set(15, 0, dt=500)                                    # D0 dieses Unterrahmens hat Satz art 0 → kein Auftrag
    # ---- Unterrahmen 6: Rückstau im Steuerbereich (sr_fehl 2); D1 mit sf 7 (kein eigener Steuerbereich) → kein Auftrag
    n = 70000
    j6 = form1(6, n, 7, dt=500)
    M = Mess(j6)
    S.mess(j6, 2, M.dth, M.tau, M.pg, M.pu, dt=400)
    S.cv[1] += 1
    steuer_verloren(6, 7, 2)
    daten(0, 6, n + 136, None, dt=500)
    daten(1, 7, n + 136 + 14 * 68, None, dt=500)
    # ---- Unterrahmen 7 (sf 0): Fensterfehler im Steuerbereich (sr_fehl 1)
    n = 90000
    j7 = form1(0, n, 7, dt=500)
    M = Mess(j7)
    S.mess(j7, 1, M.dth, M.tau, M.pg, M.pu, dt=400)
    S.cv[0] += 1
    steuer_verloren(0, 7, 1)
    daten(0, 0, n + 136, None, dt=500)
    # ---- Unterrahmen sf 1: ng_rx_slot lehnt den Form-1-Auftrag ab (sj_err) → sr_fehl 3, Typ 10 verloren 3
    n = 110000
    form1(1, n, 7, dt=500)
    S.c(7, 20)
    S.cv[2] += 1
    steuer_verloren(1, 7, 3)
    daten(0, 1, n + 136, None, dt=500)
    return S


# ---------------------------------------------------------------------------------------------------- Szenario bs
def szenario_bs():
    S = Szenario("bs")
    S.set(1, 0)
    S.set(2, 1)
    S.set(0, 1)
    S.set(10, DTH)                                          # wirkt an der BS nicht (Startwert 0)

    def rxd(stufe, rv, nutzer, neu=1, platz=0):
        return (stufe << 12) | (rv << 10) | (neu << 9) | (platz << 6) | nutzer
    d0 = [rxd(2, 3, 0x2B), 0xF000, rxd(9, 1, 0x05), rxd(14, 0, 0x3F, neu=0, platz=5)]
    d1 = [rxd(0, 2, 0x11), rxd(3, 1, 0x02), rxd(5, 0, 0x07), 0xF000]
    S.set(4, sum(v << (16 * k) for k, v in enumerate(d0)))
    S.set(5, sum(v << (16 * k) for k, v in enumerate(d1)))
    G = 0x4321

    def bs_ev(slot, sf, base, d, dt=200):
        S.ev(0xB00 | (slot << 6), base, G, sf, dt=dt)
        e = d[slot]
        if (e >> 12) == 15:
            return None
        j = len(S.jobs)
        S.jobs.append(dict(stufe=e >> 12, kenn=((e & 15) << 4) | S.tag, rv=(e >> 10) & 3, nutzer=e & 0x3F, sf=sf,
                           slot=slot))
        S.sj.append((base, e >> 12, ((e & 15) << 4) | S.tag, 0, 0, 0))
        S.tag += 1
        return j

    def bank(j, fehl=0):
        J = S.jobs[j]
        M = Mess(j)
        S.mess(j, fehl, M.dth, M.tau, M.pg, M.pu, dt=50)
        if fehl:
            S.pkt.append(verlust_paket(4, J["nutzer"] & 15, J["stufe"], G, J["sf"], J["slot"], J["rv"],
                                       w5_daten(J["nutzer"], 0, fehl)))
            S.cv[fehl - 1] += 1
            return
        S.c(5, 30, j)
        S.dj.append((J["stufe"], J["rv"], 1, 0, 20))
        byt = S.bytes_neu(J["stufe"], 100 + len(S.dec))
        S.dec.append(byt)
        S.pkt.append(daten_paket(1, 4, J["nutzer"] & 15, J["stufe"], G, J["sf"], J["slot"], J["rv"], M.dth, M.tau, M.e,
                                 M.pg, M.pu, w5_daten(J["nutzer"], 0, 0), byt))

    S.ev(0xB01, 5000, G, 2, dt=100)                         # Art 1 an der BS: kein Auftrag
    j = bs_ev(0, 2, 6000, d0)
    bank(j)
    S.c(2, 4000, 99, 0)
    bs_ev(1, 2, 7000, d0)                                   # 0xF000: kein Empfang
    j = bs_ev(2, 2, 8000, d0)
    bank(j, fehl=1)
    S.c(2, 500, 99, 0)
    j = bs_ev(3, 2, 9000, d0)
    bank(j)
    S.c(2, 12000, 99, 0)
    j = bs_ev(0, 3, 20000, d1)                              # Parität 1: lat_rxd1
    bank(j)
    S.c(2, 4000, 99, 0)
    j = bs_ev(1, 3, 21000, d1)                              # ng_rx_slot lehnt ab (sj_err) → Verlustpaket verloren 3
    J = S.jobs[j]
    S.c(7, 20)
    S.pkt.append(verlust_paket(4, J["nutzer"] & 15, J["stufe"], G, 3, 1, J["rv"], w5_daten(J["nutzer"], 0, 3)))
    S.cv[2] += 1
    S.c(2, 500, 99, 0)
    j = bs_ev(2, 3, 22000, d1)                              # Rückstau → Verlustpaket verloren 2
    bank(j, fehl=2)
    S.c(2, 2000, 99, 0)
    return S


# ---------------------------------------------------------------------------------------------------- Szenario alt
def szenario_alt():
    """sw_en = 0: nur Art-0-Ereignisse (symtab_ng1 hat keine Art-1-Einträge); Vergleich C1 gegen M2"""
    S = Szenario("alt")
    F = 0x0777
    S.set(0, 1)
    S.set(1, 1)
    S.set(2, 0)
    S.set(9, 3)
    S.set(7, 5)
    S.set(8, 2)
    S.set(10, DTH)
    S.c(6, 100, 0b01001001, 50)                             # DLCTRL: Schlitz 0 Unicast, 1 Rundsendung, 2 –, 3 Unicast
    plan = [(0, 5, 0, 3), (1, 2, 1, 1), (3, 5, 0, 3)]       # (Schlitz, Stufe, Typ, userid)
    for k, (slot, st_, typ, user) in enumerate(plan):
        n = 3000 + 2000 * k
        S.ev(0xB00 | (slot << 6), n + 67, F, 1, dt=300)
        j = len(S.jobs)
        S.jobs.append(dict(stufe=st_, kenn=S.tag))
        S.sj.append((n, st_, S.tag, DTH, 0, 0))
        S.tag += 1
        M = Mess(j)
        fehl = 1 if k == 1 else 0
        S.mess(j, fehl, M.dth, M.tau, M.pg, M.pu, dt=50)
        if fehl:
            S.es += 1
            continue
        S.c(5, 30, j)
        S.dj.append((st_, 0, 1, 0, 20))
        byt = S.bytes_neu(st_, 200 + len(S.dec))
        S.dec.append(byt)
        S.pkt.append(daten_paket(0, typ, user, st_, F, 1, slot, 0, M.dth, M.tau, M.e, M.pg, M.pu, 0, byt))
        S.c(2, 3000, 99, 0)
    S.ev(0xB00 | (2 << 6), 12000, F, 1, dt=300)             # Schlitz 2: keine Zuweisung
    # DLCTRL steht aus: der Schlitz wartet, bis ue_dlctrl_stb kommt (neue Zuweisung Schlitz 2 Unicast)
    S.c(6, 300, 0, 0)                                       # DLCTRL-Auftrag angenommen, Ergebnis steht aus
    S.ev(0xB00 | (2 << 6), 14000, F, 1, dt=20)              # Schlitz 2 wartet in J_ENT auf das DLCTRL
    S.c(9, 400, 0b00010000)                                 # DLCTRL: Schlitz 2 → Unicast; jetzt erst der Auftrag
    j = len(S.jobs)
    S.jobs.append(dict(stufe=5, kenn=S.tag))
    S.sj.append((14000 - 67, 5, S.tag, DTH, 0, 0))
    S.tag += 1
    M = Mess(j)
    S.mess(j, 0, M.dth, M.tau, M.pg, M.pu, dt=50)
    S.c(5, 30, j)
    S.dj.append((5, 0, 1, 0, 20))
    byt = S.bytes_neu(5, 200 + len(S.dec))
    S.dec.append(byt)
    S.pkt.append(daten_paket(0, 0, 3, 5, F, 1, 2, 0, M.dth, M.tau, M.e, M.pg, M.pu, 0, byt))
    S.c(2, 3000, 99, 0)
    # BS, sw_en = 0: Zuweisung LO[16 + 4·Schlitz], ctx_valid, USERTAB (Stufe 15 → kein Auftrag)
    S.set(1, 0, dt=200)
    S.set(11, (2 << 16) | (0 << 20) | (5 << 24) | (7 << 28))
    S.set(12, (4 << 16))
    S.set(13, (1 << 2) | (1 << 5) | (1 << 4))
    S.set(14, (2 << 5) | (1 << 4) | 3)
    S.set(14, (5 << 5) | (1 << 4) | 15)
    S.set(14, (7 << 5) | (1 << 4) | 1)
    S.set(14, (4 << 5) | (1 << 4) | 6)
    G = 0x0888
    for slot, sf, base in ((0, 2, 30000), (1, 2, 31000), (2, 2, 32000), (3, 2, 33000), (0, 3, 34000)):
        S.ev(0xB00 | (slot << 6), base, G, sf, dt=300)
        user = {(0, 2): 2, (1, 2): 0, (2, 2): 5, (3, 2): 7, (0, 3): 4}[(slot, sf)]
        st_ = {2: 3, 5: 15, 7: 1, 4: 6, 0: 15}[user]
        if user == 0 or st_ == 15 or user == 7:             # 7: ctx_valid fehlt
            continue
        j = len(S.jobs)
        S.jobs.append(dict(stufe=st_, kenn=(user << 4) | S.tag))
        S.sj.append((base, st_, (user << 4) | S.tag, 0, 0, 0))
        S.tag += 1
        M = Mess(j)
        S.mess(j, 0, M.dth, M.tau, M.pg, M.pu, dt=50)
        S.c(5, 30, j)
        S.dj.append((st_, 0, 1, 0, 20))
        byt = S.bytes_neu(st_, 300 + len(S.dec))
        S.dec.append(byt)
        S.pkt.append(daten_paket(0, 4, user, st_, G, sf, slot, 0, M.dth, M.tau, M.e, M.pg, M.pu, 0, byt))
        S.c(2, 6000, 99, 0)
    return S


def szenario_alt_art1():
    """nur C1: sw_en = 0 und ein Art-1-Eintrag (SREF) am UE und an der BS → wie LEER, kein Auftrag"""
    S = Szenario("alt_art1")
    S.set(0, 1)
    S.set(1, 1)
    S.set(2, 0)
    S.c(6, 100, 0xFF, 50)                                   # alle DL-Schlitze zugewiesen
    S.set(9, 3)
    S.set(7, 5)
    S.ev(0xB01, 5067, 1, 1, dt=300)
    S.set(1, 0, dt=200)
    S.set(11, (2 << 16) | (2 << 20) | (2 << 24) | (2 << 28))
    S.set(13, 1 << 2)
    S.set(14, (2 << 5) | (1 << 4) | 3)
    S.ev(0xB01, 9000, 1, 2, dt=300)
    S.c(2, 2000, 99, 0)
    return S


# ---------------------------------------------------------------------------------------------------- C2: Modelle
def rxd(stufe, rv, nutzer, neu=1, platz=0):
    """RX_DESC-Eintrag {stufe[15:12], rv[11:10], neu[9], platz[8:6], nutzer[5:0]} (C1-Naht §7.4, C2-Naht §7 Nr. 3)"""
    return (stufe << 12) | (rv << 10) | (neu << 9) | (platz << 6) | nutzer


def w5c2(kenn, proz, neu, send, platz, verl):
    """W5 = {kennung[31:16], prozess[15:13], neu[12], sendungen[11:10], platz[9:7], verloren[6:4], 0, maske 000}"""
    return (kenn << 16) | (proz << 13) | (neu << 12) | (send << 10) | (platz << 7) | (verl << 4)


def block_von(nutz, kenn):
    """36-bit-Block {n, CRC16(n) ⊕ Kennung} eines Steuerworts (Bit 0 von wort_bits = block[35])"""
    b = [int(v) for v in np.asarray(r.wort_bits(nutz, kenn)).reshape(-1)]
    return sum(v << (35 - i) for i, v in enumerate(b))


def saetze(E, harq):
    """Schlitzsätze wie ng_sw_rx.v (C1-Naht §5.3; C2-Naht §5.2): der erste angenommene Treffer mit R = 0, Maskenbit k und
    Stufe ≠ 15 teilt Schlitz k zu. harq = 1: platz = Prozess, neu = NDI-Bit n[4 + k] = block[20 + k] des Treffers (nicht
    zugeteilt: 0, 0); harq = 0: platz 0, neu 1 wie C1. → (Liste je Schlitz dict | None, Wort 124 bit)"""
    s = [None] * 4
    if E is not None:
        for c in range(5):
            if not E["ang"][0, c]:
                continue
            blk, kart = int(E["block"][0, c]), int(E["art"][0, c])
            m = (blk >> 31) & 15
            if blk >> 35:
                continue
            stufe = (blk >> 27) & 15
            if stufe == 15:
                continue
            for k in range(4):
                if (m >> k) & 1 and s[k] is None:
                    s[k] = dict(art=1 if kart == 0 else 2, stufe=stufe, rv=(0, 2, 3, 1)[(blk >> 18) & 3],
                                prozess=(((blk >> 24) & 7) + bin(m & ((1 << k) - 1)).count("1")) % 8,
                                kennung=int(E["kenn"][0, c]), ndi=(blk >> (20 + k)) & 1)
    wort = 0
    for k in range(4):
        x = s[k]
        if x is None:
            v = 0 if harq else (1 << 8)
        else:
            platz, neu = (x["prozess"], x["ndi"]) if harq else (0, 1)
            v = (x["kennung"] << 15) | (x["prozess"] << 12) | (platz << 9) | (neu << 8) | (x["rv"] << 6) | \
                (x["stufe"] << 2) | x["art"]
        wort |= v << (31 * k)
    if not harq and wort != r.satz_modell(E)[0]:
        raise AssertionError("saetze(harq = 0) weicht von run_sw_rx.satz_modell ab")
    return s, wort


class Merker:
    """HARQ-Merker des UE je DL-Prozess (b bekannt, n NDI, g Platz trägt den laufenden Block) und Sendungszähler s je
    Pufferplatz – Rechenvorschrift C2-Naht §5.3 mit den Entscheidungen E2, E3 aus dem Kopf von ng_rx_ctl.v"""
    def __init__(self):
        self.b, self.n, self.g, self.s = [0] * 8, [0] * 8, [0] * 8, [0] * 8

    def ent(self, p, d):
        """Entscheidung eines Schlitzes mit art 1: Wechsel = !b ∨ n ≠ d"""
        if not self.b[p] or self.n[p] != d:
            self.n[p], self.b[p], self.g[p] = d, 1, 0

    def neu(self, hop, p, neu_t):
        return int(not self.g[p]) if hop == HOP_SETZ else neu_t

    def send(self, neu, p):
        return 0 if neu else self.s[p]

    def ann(self, hop, p, neu):
        """Annahme des Dekodierauftrags"""
        self.s[p] = 1 if neu else min(self.s[p] + 1, 3)
        if hop == HOP_SETZ:
            self.g[p] = 1
        elif hop == HOP_LOES:
            self.g[p] = 0

    def djerr(self, hop, p):
        if hop == HOP_SETZ:                                 # E3
            self.g[p] = 0

    def clr(self):
        self.b, self.n, self.g = [0] * 8, [0] * 8, [0] * 8   # E2

    def st(self):
        bits = lambda v: sum(x << i for i, x in enumerate(v))
        return (bits(self.g) << 16) | (bits(self.b) << 8) | bits(self.n)


# ---------------------------------------------------------------------------------------------------- C2.14: Gegenmodell
def hq_maske(v):
    """NG_HARQ[23:0] mit ndi nur für bekannte Prozesse (C2-Naht §5.3: nach clr ist n ohne b ohne Bedeutung)"""
    return (v & 0xFFFF00) | (v & (v >> 8) & 0xFF)


def hq_folge(werte):
    """Folge der Werte nach hq_maske, gleiche Nachbarn zusammengefasst, ab dem Rücksetzwert 0"""
    aus, letzt = [], 0
    for v in werte:
        m = hq_maske(v)
        if m != letzt:
            aus.append(m)
            letzt = m
    return aus


def satz_wort(satz, harq):
    """124-bit-Wort sw_satz aus den Sätzen von rahmen_fest_rx.steuer_saetze (nicht zugeteilt: harq 0 → platz 0, neu 1
    wie C1; harq 1 → 0, C2-Naht §5.2)"""
    wort = 0
    for k in range(4):
        x = satz[k]
        if x is None:
            v = 0 if harq else (1 << 8)
        else:
            v = (x["kennung"] << 15) | (x["prozess"] << 12) | (x["platz"] << 9) | (x["neu"] << 8) | (x["rv"] << 6) | \
                (x["stufe"] << 2) | x["art"]
        wort |= v << (31 * k)
    return wort


class UeBau:
    """Bausteine eines UE-Szenarios mit sw_en = 1 (Ereignisse, Steuerbereich, Datenschlitze, Bänke) samt Sollwerten"""
    def __init__(self, S, ek, F, harq):
        self.S, self.ek, self.F, self.harq = S, ek, F, harq
        self.m = Merker()
        self.H = rfx._Harq()                                # C2.14: Gegenmodell
        self.rsatz = {}                                     # C2.14: sf → Sätze nach rahmen_fest_rx.steuer_saetze

    def hq(self):
        v = self.m.st()
        if v != self.S.hq_letzt:
            self.S.hq.append(v)
            self.S.hq_letzt = v

    def gm_hq(self):
        """C2.14: NG_HARQ des Gegenmodells (Maske hq_maske) bei Änderung"""
        g = self.S.gm
        if g is not None:
            v = hq_maske(self.H.st())
            if v != g["hq_letzt"]:
                g["hq"].append(v)
                g["hq_letzt"] = v

    def form1(self, sf, n, maske, dt=20):
        S = self.S
        S.ev(0xB01, n + 67, self.F, sf, dt=dt)
        j = len(S.jobs)
        S.jobs.append(dict(form=1, stufe=0, maske=maske, sf=sf))
        S.sj.append((n, 0, S.tag & 15, DTH, 1, maske))
        S.tag += 1
        return j

    def steuer(self, j, worte, sf, maske, k_slot=0):
        """Messwerte und Softwerte des Steuerbereichs j → Sätze (Modell, harq wie eingestellt)"""
        S = self.S
        M = Mess(j)
        S.mess(j, 0, M.dth, M.tau, M.pg, M.pu, dt=400)
        S.sr.append((0, self.F, sf, maske))
        soft, schreib = soft_satz(worte)
        S.soft.append(schreib)
        S.c(4, 20, j, len(S.soft) - 1)
        f = dict(art=0, soft=soft, maske=maske, ek=self.ek, assoc=1, bc=1, fehl=0, frame=self.F, sf=sf, dth=M.dth,
                 tau=M.tau, e=M.e, pg=M.pg, pu=M.pu)
        s = r.erwartung(f)
        pk = list(s["pkt"])
        pk[1] |= (k_slot & 3) << 11                         # W1.slot = k_slot (C2-Naht §5.4)
        S.typ10.append(pk)
        S.dlc.append(s["dlc"])
        E = r.empfang_sw(soft, maske, self.ek, 1, 1)
        satz, wort = saetze(E, self.harq)
        S.fertig.append((sf, wort))
        rs, _ = rfx.steuer_saetze(E, sf, 0, harq_en=self.harq)                     # C2.14: Gegenmodell
        self.rsatz[sf] = rs
        if S.gm is not None:
            S.gm["fertig"].append((sf, satz_wort(rs, self.harq)))
        return satz

    def ktu(self, sf, n, dt=20):
        """Ereignis Steuerbereich in Klasse KTU: kein Auftrag, sr_fehl 5, Paket Typ 10 len 0 mit verloren 5"""
        S = self.S
        S.ev(0xB01, n + 67, self.F, sf, dt=dt)
        S.sr.append((5, self.F, sf, 0))
        f = dict(art=1, soft=None, maske=0, ek=self.ek, assoc=1, bc=1, fehl=5, frame=self.F, sf=sf, dth=0, tau=0, e=0,
                 pg=0, pu=0)
        s = r.erwartung(f)
        S.typ10.append(s["pkt"])
        S.dlc.append(s["dlc"])
        S.fertig.append((sf, saetze(None, self.harq)[1]))
        self.rsatz[sf] = [None] * 4                                                 # C2.14: Gegenmodell
        if S.gm is not None:
            S.gm["fertig"].append((sf, satz_wort([None] * 4, self.harq)))
            S.gm["t10"][len(S.typ10) - 1] = rfx.sw_paket(self.F, sf, self.ek, 0, 0, [], rfx.VERL_NICHT_HOERBAR)

    def daten(self, slot, sf, n, x, dt=20):
        """Datenschlitz-Ereignis; x = Satz des Schlitzes (saetze) oder None → Auftrag j oder None"""
        S = self.S
        S.ev(0xB00 | (slot << 6), n + 67, self.F, sf, dt=dt)
        if x is None:
            return None
        rs = self.rsatz.get(sf, [None] * 4)[slot]          # C2.14: Satz des Gegenmodells
        if self.harq and rs is not None and rs["art"] == 1:
            self.H.entscheid(rs["platz"], rs["neu"])
            self.gm_hq()
        hop, platz = HOP_KEIN, 0
        if self.harq:
            platz = x["prozess"]
            hop = HOP_SETZ if x["art"] == 1 else HOP_LOES
            if x["art"] == 1:
                self.m.ent(platz, x["ndi"])
                self.hq()
        j = len(S.jobs)
        S.jobs.append(dict(form=0, stufe=x["stufe"], satz=x, sf=sf, slot=slot, hop=hop, platz=platz, rsatz=rs))
        S.sj.append((n, x["stufe"], S.tag & 15, DTH, 0, 0))
        S.tag += 1
        return j

    def gm_auftrag(self, J, fehl, djerr):
        """C2.14: Gegenmodell zum Dekodierauftrag bzw. Verlustpaket des Auftrags J (rahmen_fest_rx._Harq, w5_wort)"""
        S, g, H, x = self.S, self.S.gm, self.H, J["rsatz"]
        if g is None or x is None:
            return
        art = x["art"] if self.harq else None
        neu = H.neu_ue(x["art"], x["platz"]) if self.harq else 1                     # harq_en = 0: neu 1 wie C1
        platz = x["platz"] if self.harq else 0
        if fehl:
            g["w5"].append(rfx.w5_wort(x["kennung"], x["prozess"], neu, H.sendungen(platz, neu), platz, fehl))
            return
        snd = H.annahme(platz, neu, art)
        g["dj"].append((x["stufe"], x["rv"], neu, platz, 20))
        self.gm_hq()
        if djerr:
            H.abgelehnt(platz, art)
            self.gm_hq()
        g["w5"].append(rfx.w5_wort(x["kennung"], x["prozess"], neu, snd, platz, 4 if djerr else 0))
        g["kb"] = H.komb

    def bank(self, j, fehl=0, djerr=False, dt=40, name=None):
        """Messwerte (fehl ≠ 0: Verlustpaket), sonst Bank und Dekodierauftrag (djerr: abgelehnt, Verlustpaket 4)"""
        S = self.S
        J = S.jobs[j]
        x = J["satz"]
        M = Mess(j)
        typ = 0 if x["art"] == 1 else 1                     # Pakettyp 0 (EK) bzw. 1 (Rundsendung, Anmeldeantwort)
        hop, platz = J["hop"], J["platz"]
        neu = self.m.neu(hop, platz, 1)
        send = self.m.send(neu, platz)
        self.gm_auftrag(J, fehl, djerr)                     # C2.14: Gegenmodell (vor dem Merker-Modell gleichwertig)
        S.mess(j, fehl, M.dth, M.tau, M.pg, M.pu, dt=dt)
        if fehl:
            S.pkt.append(verlust_paket(typ, 0, J["stufe"], self.F, J["sf"], J["slot"], x["rv"],
                                       w5c2(x["kennung"], x["prozess"], neu, send, platz, fehl)))
            S.cv[fehl - 1] += 1
        else:
            if djerr:
                S.set(16, 1)
            S.c(5, 30, j)
            S.dj.append((J["stufe"], x["rv"], neu, platz, 20))
            self.m.ann(hop, platz, neu)
            S.kb += int(neu == 0)
            self.hq()
            if djerr:
                self.m.djerr(hop, platz)
                self.hq()
                S.dec.append([])
                S.pkt.append(verlust_paket(typ, 0, J["stufe"], self.F, J["sf"], J["slot"], x["rv"],
                                           w5c2(x["kennung"], x["prozess"], neu, send, platz, 4)))
                S.cv[3] += 1
            else:
                byt = S.bytes_neu(J["stufe"], 500 + len(S.dec))
                S.dec.append(byt)
                S.pkt.append(daten_paket(1, typ, 0, J["stufe"], self.F, J["sf"], J["slot"], x["rv"], M.dth, M.tau, M.e,
                                         M.pg, M.pu, w5c2(x["kennung"], x["prozess"], neu, send, platz, 0), byt))
        if name:
            S.marke[name] = (len(S.pkt) - 1, len(S.dj) - 1)
        return neu, send

    def clr(self):
        self.S.c(10, 20)
        self.m.clr()
        self.hq()
        self.H.clr()                                        # C2.14: Gegenmodell
        self.gm_hq()


class BsBau:
    """Bausteine eines BS-Szenarios mit sw_en = 1 (Ereignisse aus RX_DESC, Bänke, Verluste) samt Sollwerten"""
    def __init__(self, S, harq):
        self.S, self.harq = S, harq
        self.m = Merker()
        self.H = rfx._Harq()                                # C2.14: Gegenmodell (BS: nur Sendungszähler)
        self.d = {0: [0xF000] * 4, 1: [0xF000] * 4}

    def gm_w5(self, J, verl):
        """C2.14: W5 und (ohne Verlust) Dekodierauftrag nach dem Gegenmodell; RX_DESC-Felder wie rahmen_fest_rx
        (neu [9], platz [8:6] nur bei harq_en, sonst 1 und 0)"""
        g, H = self.S.gm, self.H
        e = J["rxd"]
        neu, platz = (((e >> 9) & 1), ((e >> 6) & 7)) if self.harq else (1, 0)
        if verl:
            snd = H.sendungen(platz, neu)
        else:
            snd = H.annahme(platz, neu)
            if g is not None:
                g["dj"].append((e >> 12, (e >> 10) & 3, neu, platz, 20))
                g["kb"] = H.komb
        return rfx.w5_wort(e & 0x3F, 0, neu, snd, platz, verl)

    def rxd(self, par, liste, dt=2):
        self.S.set(4 + par, sum(v << (16 * k) for k, v in enumerate(liste)), dt=dt)
        self.d[par] = list(liste)

    def ev(self, slot, sf, base, frame, dt=200):
        S = self.S
        S.ev(0xB00 | (slot << 6), base, frame, sf, dt=dt)
        e = self.d[sf & 1][slot]
        if (e >> 12) == 15:
            return None
        j = len(S.jobs)
        S.jobs.append(dict(stufe=e >> 12, rv=(e >> 10) & 3, nutzer=e & 0x3F, sf=sf, slot=slot, frame=frame,
                           neu_t=((e >> 9) & 1) if self.harq else 1, platz=((e >> 6) & 7) if self.harq else 0,
                           rxd=e))                          # C2.14: Eintrag für das Gegenmodell
        S.sj.append((base, e >> 12, ((e & 15) << 4) | (S.tag & 15), 0, 0, 0))
        S.tag += 1
        return j

    def w5(self, J, neu, send, verl):
        return w5c2(J["nutzer"], 0, neu, send, J["platz"], verl)

    def bank(self, j, dt=50, name=None):
        S = self.S
        J = S.jobs[j]
        M = Mess(j)
        S.mess(j, 0, M.dth, M.tau, M.pg, M.pu, dt=dt)
        S.c(5, 30, j)
        if S.gm is not None:
            S.gm["w5"].append(self.gm_w5(J, 0))            # C2.14: Gegenmodell
        neu = J["neu_t"]
        send = self.m.send(neu, J["platz"])
        S.dj.append((J["stufe"], J["rv"], neu, J["platz"], 20))
        self.m.ann(HOP_KEIN, J["platz"], neu)
        S.kb += int(neu == 0)
        byt = S.bytes_neu(J["stufe"], 700 + len(S.dec))
        S.dec.append(byt)
        S.pkt.append(daten_paket(1, 4, J["nutzer"] & 15, J["stufe"], J["frame"], J["sf"], J["slot"], J["rv"], M.dth,
                                 M.tau, M.e, M.pg, M.pu, self.w5(J, neu, send, 0), byt))
        if name:
            S.marke[name] = (len(S.pkt) - 1, len(S.dj) - 1)

    def verlust(self, j, fehl, dt=10):
        """Messwerte mit Fehler → Worte des Verlustpakets (der Aufrufer legt fest, ob es kommt); C2.14: das W5 des
        Gegenmodells steht in J["gm_w5"]"""
        S = self.S
        J = S.jobs[j]
        M = Mess(j)
        S.mess(j, fehl, M.dth, M.tau, M.pg, M.pu, dt=dt)
        S.cv[fehl - 1] += 1
        neu = J["neu_t"]
        J["gm_w5"] = self.gm_w5(J, fehl)
        return verlust_paket(4, J["nutzer"] & 15, J["stufe"], J["frame"], J["sf"], J["slot"], J["rv"],
                             self.w5(J, neu, self.m.send(neu, J["platz"]), fehl))


def _hand_pkt(name, i, wert):
    """Prüfung von Hand: W5 des Daten-/Verlustpakets Nr. i = wert"""
    return (name, lambda x: (i < len(x["dat"]) and len(x["dat"][i]) > 5 and x["dat"][i][5] == wert,
                             "W5 %s, Soll %08X" % ("%08X" % x["dat"][i][5] if i < len(x["dat"]) and len(x["dat"][i]) > 5
                                                    else "fehlt", wert)))


def _hand_dj(name, i, soll):
    return (name, lambda x: (i < len(x["dj"]) and x["dj"][i] == soll,
                             "DJ %s, Soll %s" % (x["dj"][i] if i < len(x["dj"]) else "fehlt", soll)))


# ---------------------------------------------------------------------------------------------------- C2: Szenarien
V1 = nz(0, 0b0111, 9, 2, 0b0111, 0, 0)                  # C2-Naht §11 Nr. 1: n = 0x3CA70
V2 = nz(0, 0b0111, 9, 2, 0b0010, 0, 0)                  # n = 0x3CA20
V3 = nz(0, 0b0010, 9, 3, 0b0010, 1, 0)                  # n = 0x14B24
V4 = nz(1, 0b0010, 4, 5, 0b0000, 2, 1)                  # n = 0x92509 (UL, nur nachgerechnet)
NAHT_V = ((V1, 0x3CA70, 0x3CA70CC6C), (V2, 0x3CA20, 0x3CA209699), (V3, 0x14B24, 0x14B2490D4),
          (V4, 0x92509, 0x92509E49F))


def szenario_ue_harq():
    """UE, harq_en = 1, Kennung 0x1234 (C2-Naht §5.2, §5.3, §11 Nr. 2): sieben Unterrahmen"""
    S = Szenario("ue_harq")
    S.set(1, 1)
    S.set(2, 1)
    S.set(0, 1)
    S.set(10, DTH)
    S.set(3, 0)
    S.set(17, 1)                                            # harq_en
    S.set(6, EK2 | (1 << 16) | (1 << 17))
    S.gm_an(True)                                           # C2.14: Gegenmodell rahmen_fest_rx
    U = UeBau(S, EK2, 0x0456, 1)
    U.clr()                                                 # nach der Anmeldung: NG_HARQ.clr (Naht §9)

    def unterrahmen(sf, n, worte, plan, maske=7):
        """plan: [(Schlitz, Aktion, Name)], Aktion 'ok' | 'fenster' | 'djerr'; der erste Eintrag hält bis sw_fertig"""
        j = U.form1(sf, n, maske, dt=500)
        satz = U.steuer(j, worte, sf, maske)
        for i, (k, akt, name) in enumerate(plan):
            jd = U.daten(k, sf, n + 136 + 15 * 68 * k, satz[k], dt=300 if i == 0 else 200)
            if i == 0:
                S.c(2, 9000, 99, 0)
            if jd is None:
                continue
            U.bank(jd, fehl=1 if akt == "fenster" else 0, djerr=(akt == "djerr"), name=name)
        S.c(2, 3000, 99, 0)
        return satz

    # a: V1 – Prozesse 2, 3, 4 unbekannt → neu 1, Platz 2, 3, 4, rv 0; W5 von D1 = 0x1234_7180
    unterrahmen(3, 10000, [(V1, EK2), None, None], [(0, "ok", None), (1, "ok", "V1_D1"), (2, "ok", None)])
    # b: V2 – Prozess 3 Wiederholung (neu 0, sendungen 1, W5 0x1234_6580), 2 und 4 neu; NG_HARQ danach 0x1C1C08
    unterrahmen(5, 40000, [(V2, EK2), None, None], [(0, "ok", None), (1, "ok", "V2_D1"), (2, "ok", None)])
    S.marke["hq_v2"] = len(S.hq) - 1
    # c: V3 – dieselbe Wiederholung als eigenes Wort mit Index 1 → rv 2, neu 0, sendungen 2
    unterrahmen(6, 70000, [None, (V3, EK2), None], [(0, "ok", None), (1, "ok", "V3_D1")])
    # d: Prozess 7 neu (D0), Rundsendung auf Prozess 7 (D1, art 2: Platz 7, neu 1, löscht g[7]); Wiederholung von
    #    Prozess 3 mit Fensterfehler (D2): Verlustpaket mit neu 0, sendungen 3, Merker unverändert
    unterrahmen(7, 100000, [(nz(0, 0b0001, 4, 7, 0b0001, 0, 0), EK2), (nz(0, 0b0010, 2, 7, 0, 0, 0), 0xFFFF),
                            (nz(0, 0b0100, 9, 3, 0b0100, 0, 0), EK2)],
                [(0, "ok", None), (1, "ok", "rund_D1"), (2, "fenster", "fenster_D2")])
    # e: Prozess 7 wiederholt (NDI gleich) – nach der Rundsendung auf Platz 7 wieder neu (H7); Prozess 3 wiederholt,
    #    der Decoder lehnt ab (dj_err): Verlustpaket 4 mit neu 0, sendungen 3, danach g[3] = 0 (E3)
    unterrahmen(0, 130000, [(nz(0, 0b0001, 4, 7, 0b0001, 1, 0), EK2), None, (nz(0, 0b0100, 9, 3, 0b0100, 2, 0), EK2)],
                [(0, "ok", "nachrund_D0"), (2, "djerr", "djerr_D2")])
    # f: Prozess 3 noch einmal (NDI gleich): nach der Ablehnung beginnt der Platz neu
    unterrahmen(1, 160000, [None, None, (nz(0, 0b0100, 9, 3, 0b0100, 0, 0), EK2)],
                [(0, "ok", None), (2, "ok", "nachdjerr_D2")])
    U.clr()
    S.marke["hq_clr"] = len(S.hq) - 1
    # g: nach NG_HARQ.clr ist Prozess 3 unbekannt → neu 1 trotz gleichem NDI
    unterrahmen(2, 190000, [(nz(0, 0b0001, 2, 3, 0b0001, 0, 0), EK2), None, None], [(0, "ok", "nachclr_D0")])

    mk = S.marke
    S.hand += [
        _hand_pkt("Naht §11 Nr. 2, V1: W5 von D1 = 0x1234_7180 (Prozess 3, neu 1, sendungen 0, Platz 3)",
                  mk["V1_D1"][0], 0x12347180),
        _hand_pkt("Naht §11 Nr. 2, V2: W5 von D1 = 0x1234_6580 (Wiederholung, sendungen 1)", mk["V2_D1"][0], 0x12346580),
        _hand_dj("Naht §11 Nr. 2, V2: Dekodierauftrag D1 (Stufe 9, rv 0, neu 0, Platz 3)", mk["V2_D1"][1],
                 (9, 0, 0, 3, 20)),
        ("Naht §11 Nr. 2: NG_HARQ nach V2 = gilt 0x1C, bekannt 0x1C, ndi 0x08",
         lambda x: (len(x["hq"]) > mk["hq_v2"] and x["hq"][mk["hq_v2"]] == 0x1C1C08,
                    "%s, Soll 1C1C08" % ("%06X" % x["hq"][mk["hq_v2"]] if len(x["hq"]) > mk["hq_v2"] else "fehlt"))),
        _hand_dj("V3 (eigenes Wort, RV-Index 1): Dekodierauftrag rv 2, neu 0, Platz 3", mk["V3_D1"][1], (9, 2, 0, 3, 20)),
        _hand_pkt("V3: W5 = 0x1234_6980 (sendungen 2)", mk["V3_D1"][0], 0x12346980),
        _hand_pkt("Rundsendung (art 2) auf Prozess 7: W5 = 0xFFFF_F380 (Platz 7, neu 1), Paket Typ 1",
                  mk["rund_D1"][0], 0xFFFFF380),
        _hand_pkt("Fensterfehler einer Wiederholung: Verlustpaket W5 = 0x1234_6D90 (neu 0, sendungen 3, verloren 1)",
                  mk["fenster_D2"][0], 0x12346D90),
        _hand_dj("nach der Rundsendung auf Platz 7: Wiederholung von Prozess 7 als neu (H7)", mk["nachrund_D0"][1],
                 (4, 2, 1, 7, 20)),
        _hand_pkt("dj_err: Verlustpaket W5 = 0x1234_6DC0 (neu 0, sendungen 3, verloren 4)", mk["djerr_D2"][0],
                  0x12346DC0),
        _hand_dj("nach dj_err beginnt der Platz neu (E3): Prozess 3 mit neu 1", mk["nachdjerr_D2"][1], (9, 0, 1, 3, 20)),
        ("NG_HARQ.clr: ng_harq_st = 0",
         lambda x: (len(x["hq"]) > mk["hq_clr"] and x["hq"][mk["hq_clr"]] == 0,
                    "%s" % ("%06X" % x["hq"][mk["hq_clr"]] if len(x["hq"]) > mk["hq_clr"] else "fehlt"))),
        _hand_dj("nach NG_HARQ.clr: Prozess 3 trotz gleichem NDI neu (Platz 3, neu 1)", mk["nachclr_D0"][1],
                 (2, 0, 1, 3, 20)),
    ]
    return S


def szenario_bs_harq():
    """BS, harq_en = 1: neu/Platz/rv aus RX_DESC, Sendungszähler bis zur Sättigung (C2-Naht §5.3, §11 Nr. 3)"""
    S = Szenario("bs_harq")
    S.set(1, 0)
    S.set(2, 1)
    S.set(0, 1)
    S.set(17, 1)
    S.gm_an(False)                                          # C2.14: Gegenmodell rahmen_fest_rx
    B = BsBau(S, 1)
    B.rxd(0, [rxd(9, 0, 3, 1, 5), rxd(9, 3, 3, 0, 5), rxd(9, 1, 3, 0, 5), 0xF000])
    B.rxd(1, [0x9943, rxd(9, 0, 3, 0, 5), 0xF000, 0xF000])
    folge = [(0, 2, None), (0, 3, "d9943"), (1, 2, "s2"), (2, 2, "s3"), (1, 3, "s3b"), (0, 2, "neu1")]
    for i, (slot, sf, name) in enumerate(folge):
        j = B.ev(slot, sf, 6000 + 1000 * i, 0x4242 + i, dt=300)
        B.bank(j, name=name)
        S.c(2, 4000, 99, 0)
    mk = S.marke
    S.hand += [
        _hand_dj("Naht §11 Nr. 3: RX_DESC 0x9943 → Decoder Stufe 9, rv 2, neu 0, Platz 5", mk["d9943"][1],
                 (9, 2, 0, 5, 20)),
        _hand_pkt("Naht §11 Nr. 3: W5 = 0x0003_0680 (sendungen 1)", mk["d9943"][0], 0x00030680),
        ("Naht §11 Nr. 3: W1.rv = 2",
         lambda x: (mk["d9943"][0] < len(x["dat"]) and (x["dat"][mk["d9943"][0]][1] >> 9) & 3 == 2,
                    "W1 %s" % ("%08X" % x["dat"][mk["d9943"][0]][1] if mk["d9943"][0] < len(x["dat"]) else "fehlt"))),
        _hand_pkt("Sendungszähler: dritte Sendung sendungen 2", mk["s2"][0], w5c2(3, 0, 0, 2, 5, 0)),
        _hand_pkt("Sendungszähler: vierte Sendung sendungen 3", mk["s3"][0], w5c2(3, 0, 0, 3, 5, 0)),
        _hand_pkt("Sendungszähler sättigt: fünfte Sendung sendungen 3", mk["s3b"][0], w5c2(3, 0, 0, 3, 5, 0)),
        _hand_pkt("neu = 1 beginnt den Platz neu: sendungen 0", mk["neu1"][0], w5c2(3, 0, 1, 0, 5, 0)),
    ]
    return S


def szenario_bs_stau(harq):
    """BS: sechs Rückstauverluste, während der Paketbau ein Paket der Stufe 14 abgibt. harq_en = 1: Überlauf (E5) →
    Verlustpakete 2 … 6 (der älteste verdrängt); harq_en = 0: nur der letzte (Überschreiben wie C1)"""
    S = Szenario("bs_stau%d" % harq)
    S.set(1, 0)
    S.set(2, 1)
    S.set(0, 1)
    S.set(17, harq)
    B = BsBau(S, harq)
    S.gm_an(False)                                          # C2.14: Gegenmodell rahmen_fest_rx
    B.rxd(0, [rxd(14, 0, 0x2C, 1, 2), rxd(3, 1, 0x07, 1, 1), 0xF000, 0xF000])
    jx = B.ev(0, 2, 6000, 0x1000)
    B.bank(jx)                                              # kehrt mit r_frei zurück; Bytes und Paket laufen noch
    verl, jv = [], []
    for i in range(6):
        j = B.ev(1, 2, 7000 + 100 * i, 0x1001 + i, dt=10)
        verl.append(B.verlust(j, 2, dt=10))
        jv.append(j)
    S.pkt += verl[1:] if harq else verl[-1:]
    S.gm["w5"] += [S.jobs[j]["gm_w5"] for j in (jv[1:] if harq else jv[-1:])]
    S.c(2, 5000, 99, 0)
    S.hand.append(("Rückstau: %d Verlustpakete bei 6 Pulsen cnt_verl[1] (%s)"
                   % (5 if harq else 1, "Überlauf, ältester verdrängt" if harq else "C1: Platz überschrieben"),
                   lambda x, n=(5 if harq else 1): (sum(1 for w in x["dat"] if (w[0] & 0xFFF) == 0) == n,
                                                    "%d Verlustpakete" % sum(1 for w in x["dat"] if (w[0] & 0xFFF) == 0))))
    return S


def szenario_ue_klasse():
    """UE, harq_en = 0: Klassen aus ue_u2_akt/ue_t2_akt (C2-Naht §5.3, §11 Nr. 7) und k_slot → W1.slot (§5.4)"""
    S = Szenario("ue_klasse")
    F = 0x0789
    S.set(1, 1)
    S.set(2, 1)
    S.set(0, 1)
    S.set(10, DTH)
    S.set(3, 0)
    S.set(6, EK | (1 << 16) | (1 << 17))
    S.gm_an(False)                                          # C2.14: Gegenmodell rahmen_fest_rx (harq_en = 0)
    U = UeBau(S, EK, F, 0)
    # KT: ue_t2_akt = 1 → job_maske 100, nur Kandidat 2 (SE2)
    S.set(18, 1)
    n = 10000
    j = U.form1(2, n, 4)
    S.marke["kt_sj"] = len(S.sj) - 1
    satz = U.steuer(j, [None, None, (nz(0, 0b0001, 3, 1, 0, 0, 0), EK)], 2, 4)
    S.marke["kt_t10"] = len(S.typ10) - 1
    jd = U.daten(0, 2, n + 136, satz[0], dt=300)
    S.c(2, 9000, 99, 0)
    U.bank(jd)
    S.c(2, 3000, 99, 0)
    # KTU: dazu ue_u2_akt = 1 → kein Auftrag, sr_fehl 5, Paket Typ 10 len 0 mit verloren 5, D0 ohne Auftrag
    S.set(3, 1)
    n = 40000
    U.ktu(3, n, dt=500)
    S.marke["ktu_t10"] = len(S.typ10) - 1
    U.daten(0, 3, n + 136, None, dt=300)
    S.c(2, 2000, 99, 0)
    # KU (ue_t2_akt wieder 0) mit k_slot = 2 am Paketbau: W1.slot des Pakets Typ 10 = 2
    S.set(18, 0)
    S.set(19, 2)
    n = 70000
    j = U.form1(4, n, 3, dt=200)
    satz = U.steuer(j, [(nz(0, 0b0001, 5, 2, 0, 1, 0), EK), None, None], 4, 3, k_slot=2)
    S.marke["kslot_t10"] = len(S.typ10) - 1
    jd = U.daten(0, 4, n + 136, satz[0], dt=300)
    S.c(2, 9000, 99, 0)
    S.set(19, 0)
    U.bank(jd)
    S.c(2, 3000, 99, 0)
    # K0: Rundsendung in SE1
    S.set(3, 0)
    n = 100000
    j = U.form1(5, n, 7, dt=200)
    satz = U.steuer(j, [None, (nz(0, 0b0001, 2, 4, 0, 0, 0), 0xFFFF), None], 5, 7)
    jd = U.daten(0, 5, n + 136, satz[0], dt=300)
    S.c(2, 9000, 99, 0)
    U.bank(jd)
    S.c(2, 3000, 99, 0)

    mk = S.marke
    S.hand += [
        ("Naht §11 Nr. 7, KT: Form-1-Auftrag mit job_maske 100",
         lambda x: (mk["kt_sj"] < len(x["sj"]) and x["sj"][mk["kt_sj"]][4:] == (1, 4),
                    str(x["sj"][mk["kt_sj"]] if mk["kt_sj"] < len(x["sj"]) else "fehlt"))),
        ("Naht §11 Nr. 7, KT: Paket Typ 10 mit W5.maske 100 und einem Kandidaten",
         lambda x: (mk["kt_t10"] < len(x["t10"]) and x["t10"][mk["kt_t10"]][5] & 7 == 4
                    and x["t10"][mk["kt_t10"]][1] & 0x3F == 1, "")),
        ("Naht §11 Nr. 7, KTU: Paket Typ 10 len 0, W5 = {ek, 9'd0, 3'd5, 1'b0, 3'd0} = 0x2A5C_0050",
         lambda x: (mk["ktu_t10"] < len(x["t10"]) and x["t10"][mk["ktu_t10"]][5] == ((EK << 16) | 0x50)
                    and x["t10"][mk["ktu_t10"]][0] & 0xFFF == 0,
                    "%s" % ("W5 %08X" % x["t10"][mk["ktu_t10"]][5] if mk["ktu_t10"] < len(x["t10"]) else "fehlt"))),
        ("KTU: sr_mess (sr_fehl 5) einen Takt nach dem Ereignis Steuerbereich",
         lambda x: _ktu_takt(x)),
        ("C2-Naht §5.4: k_slot = 2 → W1.slot des Pakets Typ 10 = 2",
         lambda x: (mk["kslot_t10"] < len(x["t10"]) and (x["t10"][mk["kslot_t10"]][1] >> 11) & 3 == 2, "")),
    ]
    return S


def _ktu_takt(x):
    """Abstand SR (fehl 5) zum letzten Ereignis Steuerbereich (st_ent Art 1) davor"""
    sr = [t for t, v in x["sr"] if v[0] == 5]
    if len(sr) != 1:
        return False, "%d Meldungen mit sr_fehl 5" % len(sr)
    ev = [t for t, e in x["ev"] if (e >> 8) == 11 and (e & 3) == 1 and t < sr[0]]
    if not ev:
        return False, "kein Ereignis davor"
    return sr[0] - ev[-1] == 1, "%d Takt(e)" % (sr[0] - ev[-1])


# ---------------------------------------------------------------------------------------------------- Lauf und Vergleich
def bau(mdir, log, m2, inc, q=None, sw=None, c1a=False, dec=False):
    """Verilator-Bau tb_rx_ctl. q: Ordner mit ng_rx_ctl.v/ng_rxq_pack.v; sw: ng_sw_rx.v (C2: Mutanten, Stand C1a);
    c1a: `define C1A (Portlisten des Stands C1a); dec (C2.14): `define ECHT_DEC mit ng_ldpc_dec (H = LDPC_H) und
    ng_ldpc_rom aus ng/rtl"""
    q = q or (os.path.join(r.B, "m2src", "ng", "rtl") if m2 else r.RTL)
    alt = m2 or c1a                                         # C3: Quellen eines alten Stands (alte Portlisten)
    dateien = [TB, os.path.join(q, "ng_rx_ctl.v"), os.path.join(q, "ng_rxq_pack.v")]
    if not m2:
        dateien.append(sw or r.SW_RX)
    if not alt:
        dateien.append(r.TBV)                               # C3: echter T3-Dekoder (im Stand C1a: Backend über -y)
    if dec:
        dateien += DEC_QUELLEN
    os.makedirs(inc, exist_ok=True)
    cmd = (["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-Wno-lint", "-Wno-style", "-j", str(r.JOBS),
            "--Mdir", mdir, "--top-module", "tb_rx_ctl", "-o", "tb", "-I" + inc, "-y", os.path.join(r.FN, "rtl"),
            '-GPERM_FILE="%s"' % (os.path.join(C1A, "rom", "sw_perm.hex") if alt else r.PERM)]
           + ['-GSOFTTAB%s_FILE="%s"' % (w, os.path.join(r.FROM, "softtab_%s.hex" % w)) for w in ("16", "64", "256")]
           + (["-DM2"] if m2 else []) + (["-DC1A"] if c1a else [])
           + (["-DECHT_DEC", '-GKANTEN_DATEI="%s"' % os.path.join(r.ROM, "ldpc_kanten.hex"),
               '-GTABELLE_DATEI="%s"' % os.path.join(r.ROM, "ldpc_tabelle.hex"), "-GLDPC_H=%d" % LDPC_H] if dec else [])
           + dateien)
    rc, aus, sek = r.lauf(cmd, log, timeout=600)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def fahre(exe, S, ordner, extra=()):
    """extra (C2.14): weitere Plusargumente (+sbk=, +maxtakte=); Zeilen DE (letztes Decoderbyte) in d["DE"]"""
    os.makedirs(ordner, exist_ok=True)
    for name, txt in S.schreib().items():
        open(os.path.join(ordner, name), "w").write(txt)
    p = lambda x: os.path.join(ordner, x)
    rc, _, sek = r.lauf([exe, "+cmd=" + p("cmd.hex"), "+soft=" + p("soft.hex"), "+dec=" + p("dec.hex"),
                         "+softb=" + p("softb.hex"),
                         "+aus=" + p("aus.txt")] + [a.replace("{ORDNER}", ordner) for a in extra], p("sim.log"),
                        timeout=240)
    d = dict(SJ=[], DJ=[], PKT=[], CV=[0, 0, 0, 0], CVL=[], ES=[], SR=[], FERTIG=[], DLC=[], RF=[], ENDE=None, roh=[],
             EV=[], HQ=[], KB=[], alle=[], DE=[],           # C2: EV, HQ, KB; alle Zeilen (Vergleich C7); C2.14: DE
             SV=[], SF=[], RAS=[], CB=[0, 0, 0, 0], RA=[], PROT=[],     # C3: Zeilen der neuen Ereignisse
             SN=[], SNR=[], SO=[])                                      # C4: Sondierung
    try:
        zeilen = open(p("aus.txt")).read().splitlines()
    except OSError:
        zeilen = []
    d["alle"] = [z for z in zeilen if z.strip()]
    for z in zeilen:
        t = z.split()
        if not t:
            continue
        if t[0] == "EV":                                    # C2
            d["EV"].append((int(t[1]), int(t[2], 16)))
        elif t[0] == "HQ":
            d["HQ"].append((int(t[1]), int(t[2], 16)))
        elif t[0] == "KB":
            d["KB"].append(int(t[1]))
        elif t[0] == "DE":                                  # C2.14
            d["DE"].append(int(t[1]))
        elif t[0] == "SV":                                  # C3: Auftrag j mit sj_vorw0
            d["SV"].append((int(t[1]), int(t[2])))
        elif t[0] == "SF":                                  # C3: sr_mess mit sr_form ≠ 1 (Takt, Form, sr_timing)
            d["SF"].append((int(t[1]), (int(t[2]), int(t[3]))))
        elif t[0] == "RS":                                  # C3: ra_stb (Takt, ra_n0)
            d["RAS"].append((int(t[1]), int(t[2], 16)))
        elif t[0] == "CB":                                  # C3: Zählerpulse der Blöcke
            for k in range(4):
                d["CB"][k] += (int(t[2]) >> k) & 1
        elif t[0] == "RA":                                  # C3: ev_ra
            d["RA"].append(int(t[1]))
        elif t[0] == "PROT":
            d["PROT"].append(z.strip())
        elif t[0] == "SN":                                  # C4: Auftrag j mit sj_nref (j, Takt, sj_idx)
            d["SN"].append((int(t[1]), int(t[2]), int(t[3])))
        elif t[0] == "SNR":                                 # C4: sr_mess mit sr_nref (Takt, fehl, nutzer, frame, sf)
            d["SNR"].append((int(t[1]), (int(t[2]), int(t[3]), int(t[4], 16), int(t[5]))))
        elif t[0] == "SO":                                  # C4: ev_sond
            d["SO"].append(int(t[1]))
        if t[0] in ("SJ", "DJ", "PKT", "ES", "RF"):
            d["roh"].append(z)
        if t[0] == "SJ":
            d["SJ"].append((int(t[2]), (int(t[3], 16), int(t[4]), int(t[5], 16), int(t[6], 16), int(t[7]), int(t[8]))))
        elif t[0] == "DJ":
            d["DJ"].append((int(t[2]), tuple(int(x) for x in t[3:8])))
        elif t[0] == "PKT":
            d["PKT"].append((int(t[1]), [int(x, 16) for x in t[3:]]))
        elif t[0] == "CV":
            b = int(t[2])
            d["CVL"].append((int(t[1]), b))
            for k in range(4):
                d["CV"][k] += (b >> k) & 1
        elif t[0] == "ES":
            d["ES"].append(int(t[1]))
        elif t[0] == "SR":
            d["SR"].append((int(t[1]), (int(t[2]), int(t[3], 16), int(t[4]), int(t[5]))))
        elif t[0] == "FERTIG":
            d["FERTIG"].append((int(t[1]), (int(t[2]), int(t[3], 16))))
        elif t[0] == "DLC":
            d["DLC"].append((int(t[1]), int(t[2], 16)))
        elif t[0] == "RF":
            d["RF"].append(int(t[1]))
        elif t[0] in ("ENDE", "ZEITGRENZE"):
            d["ENDE"] = z
    return rc, sek, d


def vergleich_c1(merke, S, d, rc, k="C2"):
    """Vergleich eines Szenarios mit den Sollwerten; k = Gruppe der Prüfpunkte (C2: Stand C1, C5: Szenarien von C2)"""
    nm = S.name
    merke(k, "%s: Lauf endet regulär (ENDE, keine Zeitgrenze)" % nm, rc == 0 and d["ENDE"] is not None
          and d["ENDE"].startswith("ENDE"), str(d["ENDE"]))
    ist = [x for _, x in d["SJ"]]
    merke(k, "%s: Aufträge an ng_rx_slot (n0, Stufe, Kennung, Startwert, Form, Maske)" % nm, ist == S.sj,
          "%d Aufträge, Soll %d%s" % (len(ist), len(S.sj), "" if ist == S.sj else "; erster Unterschied bei %d"
                                      % next((i for i in range(max(len(ist), len(S.sj)))
                                              if i >= len(ist) or i >= len(S.sj) or ist[i] != S.sj[i]), -1)))
    ist = [x for _, x in d["DJ"]]
    merke(k, "%s: Dekodieraufträge (Stufe, rv, neu, Platz, Durchläufe)" % nm, ist == S.dj,
          "%d, Soll %d" % (len(ist), len(S.dj)))
    t10 = [w for _, w in d["PKT"] if (w[0] >> 24) == 0xA7 and ((w[0] >> 20) & 15) == 10]
    dat = [w for _, w in d["PKT"] if not ((w[0] >> 24) == 0xA7 and ((w[0] >> 20) & 15) == 10)]
    merke(k, "%s: Daten- und Verlustpakete 0xA7 Wort für Wort (W0–W5, Nutzbytes, len 0)" % nm, dat == S.pkt,
          "%d Pakete, Soll %d%s" % (len(dat), len(S.pkt), "" if dat == S.pkt else "; erster Unterschied bei %d"
                                    % next((i for i in range(max(len(dat), len(S.pkt)))
                                            if i >= len(dat) or i >= len(S.pkt) or dat[i] != S.pkt[i]), -1)))
    if S.typ10 or t10:
        merke(k, "%s: Pakete Typ 10 (ng_sw_rx über ng_rxq_pack.k_*) Wort für Wort" % nm, t10 == S.typ10,
              "%d, Soll %d" % (len(t10), len(S.typ10)))
        ist = [x for _, x in d["FERTIG"]]
        merke(k, "%s: sw_fertig mit sw_sf und Schlitzsätzen" % nm, ist == S.fertig, "%d, Soll %d" % (len(ist),
                                                                                                      len(S.fertig)))
        ist = [x for _, x in d["DLC"]]
        merke(k, "%s: ue_dlctrl je Steuerbereich (alte Form)" % nm, ist == S.dlc, "%d, Soll %d" % (len(ist),
                                                                                                    len(S.dlc)))
        ist = [x for _, x in d["SR"]]
        merke(k, "%s: Begleitung sr_mess (fehl, frame, sf, maske)" % nm, ist == S.sr, "%s, Soll %s" % (ist, S.sr))
    merke(k, "%s: Zählerpulse cnt_verl je Ursache (Fenster, Rückstau, Auftrag, Dekoder)" % nm, d["CV"] == S.cv,
          "%s, Soll %s" % (d["CV"], S.cv))
    for isj, ifer in S.halten:
        ok = isj < len(d["SJ"]) and ifer < len(d["FERTIG"]) and d["SJ"][isj][0] > d["FERTIG"][ifer][0]
        merke(k, "%s: D0 erst nach sw_fertig vergeben (Halten)" % nm, ok,
              "SJ Takt %s, sw_fertig Takt %s" % (d["SJ"][isj][0] if isj < len(d["SJ"]) else None,
                                                  d["FERTIG"][ifer][0] if ifer < len(d["FERTIG"]) else None))


def vergleich_c5(merke, S, d, rc):
    """C2: Szenario von C2 – alles aus vergleich_c1, dazu ng_harq_st je Änderung, cnt_komb und die Zahlen von Hand"""
    vergleich_c1(merke, S, d, rc, k="C5")
    nm = S.name
    hq = [v for _, v in d["HQ"]]
    merke("C5", "%s: ng_harq_st (gilt, bekannt, ndi) je Änderung = Merker-Modell" % nm, hq == S.hq,
          "%d Änderungen, Soll %d" % (len(hq), len(S.hq)))
    merke("C5", "%s: Pulse cnt_komb (CNT_HARQ_KOMB) = Dekodieraufträge mit neu 0" % nm, len(d["KB"]) == S.kb,
          "%d, Soll %d" % (len(d["KB"]), S.kb))
    x = dict(dat=[w for _, w in d["PKT"] if not ((w[0] >> 24) == 0xA7 and ((w[0] >> 20) & 15) == 10)],
             t10=[w for _, w in d["PKT"] if (w[0] >> 24) == 0xA7 and ((w[0] >> 20) & 15) == 10],
             dj=[v for _, v in d["DJ"]], sj=[v for _, v in d["SJ"]], hq=hq, sr=d["SR"], ev=d["EV"])
    for name, fn in S.hand:
        try:
            ok, wert = fn(x)
        except (IndexError, KeyError, TypeError) as e:
            ok, wert = False, "Auswertung: %s" % e
        merke("C5", "%s: %s" % (nm, name), ok, wert)
    vergleich_gm(merke, S, x, d)


def vergleich_gm(merke, S, x, d):
    """C2.14: RTL-Mitschrift gegen das Gegenmodell rahmen_fest_rx (Kopf, Abschnitt C2.14)"""
    g, nm = S.gm, S.name
    if g is None:
        return
    ist = [tuple(v) for v in x["dj"]]
    merke("C5", "%s: Gegenmodell rahmen_fest_rx: Dekodieraufträge (Stufe, rv, neu, Platz)" % nm, ist == g["dj"],
          "%d, Modell %d" % (len(ist), len(g["dj"])))
    ist = [w[5] if len(w) > 5 else None for w in x["dat"]]
    merke("C5", "%s: Gegenmodell rahmen_fest_rx: W5 je Daten-/Verlustpaket (neu, sendungen, Platz, verloren)" % nm,
          ist == g["w5"], "%d Pakete, Modell %d%s" % (len(ist), len(g["w5"]), "" if ist == g["w5"] else
                                                       "; erster Unterschied bei %d" % next(
                                                           (i for i in range(max(len(ist), len(g["w5"])))
                                                            if i >= len(ist) or i >= len(g["w5"]) or ist[i] != g["w5"][i]),
                                                           -1)))
    merke("C5", "%s: Gegenmodell rahmen_fest_rx: cnt_komb = _Harq.komb" % nm, len(d["KB"]) == g["kb"],
          "%d, Modell %d" % (len(d["KB"]), g["kb"]))
    if g["ue_harq"]:
        ist = hq_folge(x["hq"])
        merke("C5", "%s: Gegenmodell rahmen_fest_rx: NG_HARQ je Änderung (ndi nur bei bekannt = 1)" % nm, ist == g["hq"],
              "%d Änderungen, Modell %d" % (len(ist), len(g["hq"])))
    if g["fertig"]:
        ist = [v for _, v in d["FERTIG"]]
        merke("C5", "%s: Gegenmodell rahmen_fest_rx: Schlitzsätze bei sw_fertig = steuer_saetze" % nm,
              ist == g["fertig"], "%d, Modell %d" % (len(ist), len(g["fertig"])))
    for i, soll in sorted(g["t10"].items()):
        merke("C5", "%s: Gegenmodell rahmen_fest_rx: Paket Typ 10 bei KTU = sw_paket(…, verloren 5)" % nm,
              i < len(x["t10"]) and x["t10"][i] == soll, "Paket %d" % i)


def szenarien_c2():
    return [szenario_ue_harq(), szenario_bs_harq(), szenario_ue_klasse(), szenario_bs_stau(1), szenario_bs_stau(0)]


def lauf(merke, lauf_, B, LOG):
    """Teil ctl → dict(laeufe, zeit)"""
    erg = dict(laeufe={}, zeit=[])
    inc = os.path.join(B, "inc")                            # C3: leer – der Bau mit den Quellen von C3 hat keine Weiche
    m2d = os.path.join(B, "m2src")
    os.makedirs(m2d, exist_ok=True)
    with tarfile.open(M2_TAR) as tf:
        for nm in ("ng/rtl/ng_rx_ctl.v", "ng/rtl/ng_rxq_pack.v"):
            tf.extract(tf.getmember(nm), m2d)
    exe1, rc1, s1 = bau(os.path.join(B, "obj_ctl"), os.path.join(LOG, "bau_ctl.log"), False, inc)
    merke("C1", "Bau tb_rx_ctl mit ng_rx_ctl/ng_rxq_pack/ng_sw_rx/ng_tbv (Quellen C3)", exe1 is not None,
          "rc=%d, %.0f s" % (rc1, s1))
    exe2, rc2, s2 = bau(os.path.join(B, "obj_ctl_m2"), os.path.join(LOG, "bau_ctl_m2.log"), True, inc)
    merke("C1", "Bau tb_rx_ctl mit ng_rx_ctl/ng_rxq_pack Stand M2 (Archiv m2_c0)", exe2 is not None,
          "rc=%d, %.0f s" % (rc2, s2))
    d_c2 = {}                                               # C2: Mitschriften mit den Quellen von C2 (für C7)
    if exe1:
        for S in (szenario_ue(), szenario_bs()):
            rc, sek, d = fahre(exe1, S, os.path.join(B, "ctl_" + S.name))
            d_c2[S.name] = (rc, d)
            erg["laeufe"]["ctl_" + S.name] = "%s, %d Aufträge, %d Pakete, %.1f s" % (d["ENDE"], len(d["SJ"]), len(d["PKT"]),
                                                                                 sek)
            vergleich_c1(merke, S, d, rc)
            if S.name == "ue":
                # Zeit: Halten von D0 (Ereignis → Auftrag) und sw_fertig → Auftrag
                isj, ifer = S.halten[0]
                if isj < len(d["SJ"]) and ifer < len(d["FERTIG"]):
                    erg["zeit"].append("UE: sw_fertig → Auftrag D0 an ng_rx_slot %d Takte (D0 hielt in J_ENT)"
                                       % (d["SJ"][isj][0] - d["FERTIG"][ifer][0]))
        S = szenario_alt_art1()
        rc, sek, d = fahre(exe1, S, os.path.join(B, "ctl_alt_art1"))
        d_c2[S.name] = (rc, d)
        merke("C3", "sw_en = 0: Art-1-Eintrag (SREF) an UE und BS wie LEER – kein Auftrag, kein Paket",
              rc == 0 and d["ENDE"] is not None and d["ENDE"].startswith("ENDE") and not d["SJ"] and not d["PKT"],
              "%d Aufträge, %d Pakete" % (len(d["SJ"]), len(d["PKT"])))
    if exe1 and exe2:
        S = szenario_alt()
        rc_a, _, da = fahre(exe1, S, os.path.join(B, "ctl_alt_c1"))
        d_c2[S.name] = (rc_a, da)
        rc_b, _, db = fahre(exe2, S, os.path.join(B, "ctl_alt_m2"))
        erg["laeufe"]["ctl_alt"] = "C1: %s, M2: %s, %d/%d Zeilen" % (da["ENDE"], db["ENDE"], len(da["roh"]),
                                                                       len(db["roh"]))
        merke("C3", "sw_en = 0: Mitschrift C1 = Stand M2 (Aufträge, Dekodieraufträge, Pakete 0xA6, err_slot, r_frei, "
              "je mit Takt)", da["roh"] == db["roh"] and len(da["roh"]) > 0 and rc_a == 0 and rc_b == 0,
              "%d Zeilen, %d gleich" % (len(da["roh"]), sum(1 for a, b in zip(da["roh"], db["roh"]) if a == b)))
        ist = [x for _, x in da["SJ"]]
        merke("C3", "sw_en = 0: Aufträge von Hand (UE DLCTRL-Schatten, Warten auf das DLCTRL, BS Zuweisung/USERTAB/ctx)",
              ist == S.sj, "%d, Soll %d" % (len(ist), len(S.sj)))
        dat = [w for _, w in da["PKT"]]
        merke("C3", "sw_en = 0: Pakete 0xA6 von Hand (5 Kopfworte, Nutzbytes)", dat == S.pkt and len(dat) > 0,
              "%d, Soll %d" % (len(dat), len(S.pkt)))
        merke("C3", "sw_en = 0: Zählerpuls cnt_verl[0] beim Fensterfehler, kein Verlustpaket", da["CV"] == [1, 0, 0, 0]
              and len(da["ES"]) >= 1, "cnt_verl %s, err_slot %d" % (da["CV"], len(da["ES"])))
    if exe1 and exe2 and not OHNE_MUT:                      # C4: --ohne-mutanten
        mutanten(merke, B, LOG, inc, db)

    # ---- C2 (Arbeitspaket C2.9): Szenarien von C2 (C5), Stand C1a (C1, C7), Mutanten auf den C2-Wegen (C6)
    inc_c1a = os.path.join(B, "inc_c1a")
    ok_w = weiche_schneiden(os.path.join(C1A, "ng_rx_chain.v"), os.path.join(inc_c1a, "weiche_c1.vh")) > 0
    exe3, rc3, s3 = (bau(os.path.join(B, "obj_ctl_c1a"), os.path.join(LOG, "bau_ctl_c1a.log"), False, inc_c1a, q=C1A,
                         sw=os.path.join(C1A, "ng_sw_rx.v"), c1a=True) if ok_w else (None, -1, 0.0))
    merke("C1", "Bau tb_rx_ctl mit ng_rx_ctl/ng_rxq_pack/ng_sw_rx des Stands C1a (ng/stand/c1a_rtl, `define C1A)",
          exe3 is not None, "rc=%d, %.0f s%s" % (rc3, s3, "" if ok_w else ", Weiche nicht ausschneidbar"))
    if exe1:
        for S in szenarien_c2():
            rc, sek, d = fahre(exe1, S, os.path.join(B, "ctl_" + S.name))
            if S.name == "bs_stau0":
                d_c2[S.name] = (rc, d)
            erg["laeufe"]["ctl_" + S.name] = "%s, %d Aufträge, %d Pakete, %d HQ, %.1f s" % (
                d["ENDE"], len(d["SJ"]), len(d["PKT"]), len(d["HQ"]), sek)
            vergleich_c5(merke, S, d, rc)
    if exe1 and exe3:
        # C3: ohne das Szenario ue (T3-Worte; der Stand C1a dekodiert T2) – Kopf, Abschnitt C3
        for S in (szenario_bs(), szenario_alt(), szenario_alt_art1(), szenario_bs_stau(0)):
            rc_c, dc = d_c2.get(S.name, (None, None))
            rc_a, _, da = fahre(exe3, S, os.path.join(B, "ctl_c1a_" + S.name))
            gleich = dc is not None and rc_c == 0 and rc_a == 0 and len(da["alle"]) > 0 and \
                sorted(dc["alle"]) == sorted(da["alle"])
            merke("C7", "neue Eingänge in Ruhe, harq_en = ton_en = 0, Szenario %s: Mitschrift mit Takt = Stand C1a" % S.name,
                  gleich,
                  "%d/%d Zeilen, %d gleich" % (len(dc["alle"]) if dc else 0, len(da["alle"]),
                                               len(set(dc["alle"]) & set(da["alle"])) if dc else 0))
    if exe1 and not OHNE_MUT:
        mutanten_c2(merke, B, LOG, inc)
    for o in ("obj_ctl", "obj_ctl_m2", "obj_ctl_c1a"):
        subprocess.run(["rm", "-rf", os.path.join(B, o)])
    return erg


# ---------------------------------------------------------------------------------------------------- Mutanten (C4)
MUTANTEN = [
    ("bs_rv_null", "ng_rx_ctl.v", "jb_rv_r    <= ev_rxd_r[11:10];", "jb_rv_r    <= 2'd0;"),
    ("d0_ohne_halten", "ng_rx_ctl.v", "if (!sw_offen_r) begin", "if (1'b1) begin"),
    ("sf_ungeprueft", "ng_rx_ctl.v", "if (sw_gilt_r && (sw_sf == ev_sf_r) && (s_w[1:0] != 2'd0)) begin",
     "if (sw_gilt_r && (s_w[1:0] != 2'd0)) begin"),
    ("bs_kennung_4bit", "ng_rx_ctl.v", "jb_kenn_r  <= {10'd0, ev_rxd_r[5:0]};", "jb_kenn_r  <= {12'd0, ev_rxd_r[3:0]};"),
    ("verlust_code", "ng_rx_ctl.v", "pend_mf_code <= mess_fehl[0] ? 3'd1 : 3'd2;", "pend_mf_code <= mess_fehl[0] ? 3'd2 : 3'd1;"),
    ("magic_a6", "ng_rx_ctl.v", "pk_c         <= sw_en;", "pk_c         <= 1'b0;"),
    # C2: Anker nachgezogen (Klasse jetzt {!ue_u2_akt, !ue_t2_akt, !ue_t2_akt}); die Mutante vertauscht wie in C1 K0 und KU
    ("klasse_vertauscht", "ng_rx_ctl.v", "ev_maske_r <= ue_sond_akt ? 3'd0 : {!ue_u2_akt, !ue_t2_akt, !ue_t2_akt};",
     "ev_maske_r <= ue_sond_akt ? 3'd0 : {ue_u2_akt, !ue_t2_akt, !ue_t2_akt};"),        # C4: Anker mit Klasse KS
    ("art_ungeprueft", "ng_rx_ctl.v", "wire        ev_hit = ev_ng && (st_ent[1:0] == 2'd0) && (role_ue || !bs_cur_rach)",
     "wire        ev_hit = ev_ng && (role_ue || !bs_cur_rach)"),          # C3: Anker ohne das Zeilenende (… && !ev_anf)
    ("verfall_ohne_marke", "ng_rx_ctl.v", "if (verf_dat)", "if (1'b0)"),
    ("prozess_null", "ng_rx_ctl.v", "jb_proz_r  <= s_w[14:12];", "jb_proz_r  <= 3'd0;"),
    ("verlust_bei_sw0", "ng_rx_ctl.v", "wire        set_mf   = sw_en && mess_valid && (mess_fehl != 2'd0) && !mf_f1;",
     "wire        set_mf   = mess_valid && (mess_fehl != 2'd0) && !mf_f1;"),
]


def mutanten(merke, B, LOG, inc, d_m2):
    """C4: Mutanten auf den C1-Wegen von ng_rx_ctl; erkannt, wenn ein Prüfpunkt von C2/C3 scheitert"""
    for name, datei, alt, neu in MUTANTEN:
        txt = open(os.path.join(r.RTL, datei)).read()
        if txt.count(alt) != 1:
            merke("C4", "Mutante %s: Anker eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        md = os.path.join(B, "mutctl", name)
        os.makedirs(md, exist_ok=True)
        for dn in ("ng_rx_ctl.v", "ng_rxq_pack.v"):
            q = open(os.path.join(r.RTL, dn)).read()
            open(os.path.join(md, dn), "w").write(q.replace(alt, neu) if dn == datei else q)
        exe, rc, _ = bau(os.path.join(md, "obj"), os.path.join(md, "bau.log"), False, inc, q=md)
        if exe is None:
            merke("C4", "Mutante %s erkannt (Bau scheitert)" % name, True, "rc=%d" % rc)
            continue
        fehl = []
        lok = lambda k, n, ok, w="": fehl.append(n) if not ok else None
        for S in (szenario_ue(), szenario_bs()):
            rc_, _, d = fahre(exe, S, os.path.join(md, S.name))
            vergleich_c1(lok, S, d, rc_)
        S = szenario_alt()
        rc_, _, d = fahre(exe, S, os.path.join(md, "alt"))
        if d["roh"] != d_m2["roh"]:
            fehl.append("alt != M2")
        S = szenario_alt_art1()
        rc_, _, d = fahre(exe, S, os.path.join(md, "alt_art1"))
        if d["SJ"] or d["PKT"]:
            fehl.append("Art 1 bei sw_en = 0")
        merke("C4", "Mutante %s (ng_rx_ctl) erkannt" % name, len(fehl) > 0,
              "%d Prüfpunkte scheitern%s" % (len(fehl), (", z. B. " + fehl[0][:60]) if fehl else ""))
        subprocess.run(["rm", "-rf", os.path.join(md, "obj")])
        for sd in ("ue", "bs", "alt", "alt_art1"):      # Eingaben neu erzeugbar
            for fn in ("cmd.hex", "soft.hex", "dec.hex"):
                try:
                    os.remove(os.path.join(md, sd, fn))
                except OSError:
                    pass


# ---------------------------------------------------------------------------------------------------- Mutanten (C6, C2)
MUTANTEN_C2 = [
    # ng_sw_rx: Satzfelder bei harq_en (C2-Naht §5.2)
    ("ndi_bitlage_naht", "ng_sw_rx.v", "s_ndi_r[k]          <= blk_r[20 + k];", "s_ndi_r[k]          <= blk_r[4 + k];"),
    ("satz_platz_null", "ng_sw_rx.v", "(harq_en ? s_proz_r[3*gk +: 3] : 3'd0)", "3'd0"),
    ("satz_neu_fest", "ng_sw_rx.v", "(harq_en ? s_ndi_r[gk] : 1'b1)", "1'b1"),
    # ng_rx_ctl: Merker und Dekodierauftrag (§5.3)
    ("wechsel_ohne_ndi", "ng_rx_ctl.v", "if (hm_set_r && (!hb_r[hm_p_r] || (hn_r[hm_p_r] != hm_d_r))) begin",
     "if (hm_set_r && !hb_r[hm_p_r]) begin"),
    ("neu_ohne_gilt", "ng_rx_ctl.v", "wire        neu_w   = (mq_hop == HOP_SETZ) ? !mq_g : meta_q[34];",
     "wire        neu_w   = meta_q[34];"),
    ("gilt_nie_gesetzt", "ng_rx_ctl.v", "hg_r[dj_platz] <= 1'b1;", "hg_r[dj_platz] <= 1'b0;"),
    ("rund_ohne_loeschen", "ng_rx_ctl.v", "else if (mq_hop == HOP_LOES)", "else if (1'b0)"),
    ("djerr_ohne_loeschen", "ng_rx_ctl.v", "if (dj_abl && (mq_hop == HOP_SETZ))", "if (1'b0)"),
    ("clr_wirkungslos", "ng_rx_ctl.v", "if (ng_harq_clr) begin", "if (1'b0) begin"),
    ("ohne_saettigung", "ng_rx_ctl.v", "((dj_s == 2'd3) ? 2'd3 : (dj_s + 2'd1))", "(dj_s + 2'd1)"),
    ("komb_puls_neu", "ng_rx_ctl.v", "cnt_komb  <= dj_fire && !dj_neu;", "cnt_komb  <= dj_fire && dj_neu;"),
    ("verlust4_neu_frisch", "ng_rx_ctl.v", "wire        v_neu   = (vcode_r == 3'd4) ? dj_neu : neu_w;",
     "wire        v_neu   = neu_w;"),
    ("bs_neu_fest", "ng_rx_ctl.v", "jb_neu_r   <= harq_en ? ev_rxd_r[9] : 1'b1;", "jb_neu_r   <= 1'b1;"),
    ("bs_platz_null", "ng_rx_ctl.v", "jb_platz_r <= harq_en ? ev_rxd_r[8:6] : 3'd0;", "jb_platz_r <= 3'd0;"),
    # Klassen KT/KTU
    ("klasse_ohne_t2", "ng_rx_ctl.v", "ev_maske_r <= ue_sond_akt ? 3'd0 : {!ue_u2_akt, !ue_t2_akt, !ue_t2_akt};",
     "ev_maske_r <= ue_sond_akt ? 3'd0 : {!ue_u2_akt, 1'b1, 1'b1};"),                   # C4: Anker mit Klasse KS
    ("ktu_mit_auftrag", "ng_rx_ctl.v", "if (ev_maske_r != 3'd0) begin", "if (1'b1) begin"),
    ("ktu_kode_3", "ng_rx_ctl.v", "assign sr_fehl  = srx_r ? 3'd3 : (srk_r ? 3'd5 :",
     "assign sr_fehl  = srx_r ? 3'd3 : (srk_r ? 3'd3 :"),
    # C3: Anker um die Folgezeile erweitert (dieselbe Zuweisung steht jetzt auch bei „Systemblock nicht hörbar“)
    ("ktu_ohne_meldung", "ng_rx_ctl.v", "srk_r      <= 1'b1;\n                    f1_form_r  <= 2'd1;",
     "srk_r      <= 1'b0;\n                    f1_form_r  <= 2'd1;"),
    # Überlauf der Verlustvormerkung (E5)
    ("ueberlauf_aus", "ng_rx_ctl.v", "wire        ub_pmf  = harq_en && set_mf && pend_mf_v && !tk_mf;",
     "wire        ub_pmf  = 1'b0;"),
    ("ueberlauf_ohne_verdraengen", "ng_rx_ctl.v", "ub_rp_r <= ub_rp1 + 2'd1;", "ub_rp_r <= ub_rp1;"),
    ("ueberlauf_ohne_harq", "ng_rx_ctl.v", "wire        ub_pmf  = harq_en && set_mf && pend_mf_v && !tk_mf;",
     "wire        ub_pmf  = set_mf && pend_mf_v && !tk_mf;"),
    # ng_rxq_pack: k_slot (§5.4)
    ("k_slot_null", "ng_rxq_pack.v", "slot_r   <= k_slot;", "slot_r   <= 2'd0;"),
]


def mutanten_c2(merke, B, LOG, inc):
    """C6: Mutanten auf den C2-Wegen von ng_rx_ctl, ng_sw_rx, ng_rxq_pack; erkannt, wenn ein Prüfpunkt von C5 scheitert"""
    dateien = ("ng_rx_ctl.v", "ng_rxq_pack.v", "ng_sw_rx.v")
    for name, datei, alt, neu in MUTANTEN_C2:
        txt = open(os.path.join(r.RTL, datei)).read()
        if txt.count(alt) != 1:
            merke("C6", "Mutante %s: Anker eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        md = os.path.join(B, "mutctl2", name)
        os.makedirs(md, exist_ok=True)
        for dn in dateien:
            q = open(os.path.join(r.RTL, dn)).read()
            open(os.path.join(md, dn), "w").write(q.replace(alt, neu) if dn == datei else q)
        exe, rc, _ = bau(os.path.join(md, "obj"), os.path.join(md, "bau.log"), False, inc, q=md,
                         sw=os.path.join(md, "ng_sw_rx.v"))
        if exe is None:
            merke("C6", "Mutante %s erkannt (Bau scheitert)" % name, True, "rc=%d" % rc)
            continue
        fehl = []
        lok = lambda k, n, ok, w="": fehl.append(n) if not ok else None
        namen = []
        for S in szenarien_c2():
            rc_, _, d = fahre(exe, S, os.path.join(md, S.name))
            vergleich_c5(lok, S, d, rc_)
            namen.append(S.name)
        merke("C6", "Mutante %s (%s) erkannt" % (name, datei), len(fehl) > 0,
              "%d Prüfpunkte scheitern%s" % (len(fehl), (", z. B. " + fehl[0][:60]) if fehl else ""))
        subprocess.run(["rm", "-rf", os.path.join(md, "obj")])
        for sd in namen:                                  # Eingaben neu erzeugbar
            for fn in ("cmd.hex", "soft.hex", "dec.hex"):
                try:
                    os.remove(os.path.join(md, sd, fn))
                except OSError:
                    pass


# ---------------------------------------------------------------------------------------------------- C3 (C3.9): Formen 2/3
def symtakt(raster, k):
    """Takt des Beginns von Symbol k: Raster 128 → 68·128·k = 8 704·k; Raster 390/391 → round(68·390,625·k)"""
    return 8704 * k if raster == 128 else int(round(26562.5 * k))


class Plan:
    """Befehle zu absoluten Takten (ab dem ersten Befehl des Plans): dt = Sollzeit − Ende des vorigen Befehls.
    Dauer der Befehle im Treiber tb_rx_ctl.v: EV, MESS, SJERR, RA 1 Takt, SET 0, SW 242, SWB n + 2."""
    DAUER = {1: 1, 2: 0, 3: 1, 4: 242, 7: 1, 12: 1}

    def __init__(self, S):
        self.S, self.t = S, 0

    def um(self, t, op, *a):
        dt = int(t) - self.t
        assert dt >= 0, "Plan %s: Befehl %d bei Takt %d liegt vor dem Ende des vorigen (%d)" % (self.S.name, op, t, self.t)
        self.S.c(op, dt, *a)
        self.t = int(t) + (int(a[2]) + 2 if op == 11 else self.DAUER[op])


def _block_soll(S, form, soft, fehl, frame, M, timing=0, ek=EK):
    """Sollpaket Typ 11/12 und Zählerpulse eines Auftrags der Form 2/3 (soft None: verloren mit fehl)"""
    f = dict(art=0 if fehl == 0 else 1, form=form, soft=soft, maske=0, ek=ek, assoc=1, bc=1, fehl=fehl, frame=frame,
             sf=0, dth=M.dth if M else 0, tau=M.tau if M else 0, e=M.e if M else 0, pg=M.pg if M else 0,
             pu=M.pu if M else 0, timing=timing)
    s = r.erwartung(f)
    S.kpkt.append(s["pkt"])
    for k in range(4):
        S.cb[k] += s["cnt"][3 + k]
    S.ra += s["cnt"][7]
    return s


def szenario_ue_sb(raster=128):
    """UE, sw_en = 1: Ereignis Systemblock (Typ 11 Art 2), Auftrag Form 2, Begleitung, Paket Typ 11 (C3-Naht §4.1, §6.1)"""
    S = Szenario("ue_sb" if raster == 128 else "ue_sb_%d" % raster)
    F = 0x0C30
    for sel, wert in ((1, 1), (2, 1), (0, 1), (10, DTH), (3, 0), (6, EK | (1 << 16) | (1 << 17)), (20, 1)):
        S.set(sel, wert)
    P = Plan(S)
    N0 = 500000                                             # Abtastnummer des Beginns von Symbol 0
    sy = lambda k: 2000 + symtakt(raster, k)                # Takt des Beginns von Symbol k
    nv = lambda k: (N0 + 68 * k) & r.M32                    # Abtastnummer des Beginns von Symbol k (= n0 des Auftrags)

    def ev(k, ent, sf, frame):
        P.um(sy(k), 1, ent, nv(k) + 67, frame, sf, 0)       # cur_n = Symbolbeginn + 67 (der Treiber zieht 67 ab)

    def auftrag(k, form, stufe=0, maske=0):
        j = len(S.jobs)
        S.jobs.append(dict(form=form, stufe=stufe, kenn=S.tag & 15, maske=maske))
        S.sj.append((nv(k), stufe, S.tag & 15, DTH, form, maske))
        S.tag += 1
        return j

    def mess(t, j, fehl=0):
        M = Mess(j)
        P.um(t, 3, j, fehl, M.dth & r.M32, M.tau & 0x1FF, M.pg, M.pu)
        return M

    def steuer(k, sf, frame, worte, maske=7, fehl=0):
        """Steuerbereich mit der SREF in Symbol k: Ereignis, Auftrag Form 1, Messwerte, Softwerte → Sätze"""
        ev(k, 0xB01, sf, frame)
        j = auftrag(k, 1, maske=maske)
        t = sy(k + 2) + 1500                                # nach dem Fenster von SE2 (Symbol k + 1) und E1
        M = mess(t, j, fehl)
        S.sr.append((fehl, frame, sf, maske))
        if fehl:
            S.cv[fehl - 1] += 1
            s = r.erwartung(dict(art=1, soft=None, maske=maske, ek=EK, assoc=1, bc=1, fehl=fehl, frame=frame, sf=sf,
                                 dth=0, tau=0, e=0, pg=0, pu=0))
            S.kpkt.append(s["pkt"])
            S.dlc.append(s["dlc"])
            S.fertig.append((sf, s["satz"]))
            return [None] * 4
        soft, schreib = soft_satz(worte)
        S.soft.append(schreib)
        P.um(t + 120, 4, j, len(S.soft) - 1)
        s = r.erwartung(dict(art=0, soft=soft, maske=maske, ek=EK, assoc=1, bc=1, fehl=0, frame=frame, sf=sf,
                             dth=M.dth, tau=M.tau, e=M.e, pg=M.pg, pu=M.pu))
        S.kpkt.append(s["pkt"])
        S.dlc.append(s["dlc"])
        S.fertig.append((sf, s["satz"]))
        return r.rfr.steuer_saetze(r.empfang_sw(soft, maske, EK, 1, 1), sf)[0]

    def sb(k, frame, soft=None, fehl=0, sjerr=False):
        """Systemblock mit der Referenz in Symbol k: Ereignis, Auftrag Form 2, dann Messwerte und Softwerte (soft),
        Fenster-/Staufehler (fehl 1, 2) oder Ablehnung durch ng_rx_slot (sjerr)"""
        ev(k, 0xB0A, 0, frame)
        j = auftrag(k, 2)
        if sjerr:
            P.um(sy(k) + 40, 7)
            S.sr.append((3, frame, 0, 0))
            S.sfz.append((2, 0))
            S.cv[2] += 1
            _block_soll(S, 2, None, 3, frame, None)
            return j
        t = sy(k + 10) + 1700                               # nach dem Fenster des neunten Blocksymbols (k + 9) und E1
        M = mess(t, j, fehl)
        S.sr.append((fehl, frame, 0, 0))
        S.sfz.append((2, 0))
        if fehl:
            S.cv[fehl - 1] += 1
            _block_soll(S, 2, None, fehl, frame, None)
            return j
        S.softb.append(r.schreib_von(soft))
        P.um(t + 620, 11, j, len(S.softb) - 1, 720)
        _block_soll(S, 2, [int(v) for v in soft], 0, frame, M)
        return j

    # ---- A: Steuerbereich von SF0 (eigenes Wort für die Schlitze 2 und 3, Rundsendung in SE1), D2, Systemblock nach
    #         Naht §15 Nr. 2; ein Datenschlitz (Schlitz 3) während des offenen Auftrags Form 2 wartet nicht; danach der
    #         Steuerbereich von SF1 (Sätze und Paket Typ 10 unverändert)
    satz = steuer(2, 0, F, [(nz(0, 0b1100, 4, 2, 0, 1, 0), EK), (nz(0, 0b0001, 6, 5, 0, 2, 0), 0xFFFF), None])
    assert satz[2] is not None and satz[3] is not None
    ev(34, 0xB00 | (2 << 6), 0, F)
    auftrag(34, 0, stufe=satz[2]["stufe"])
    ev(49, 0xB0A, 0, F)
    jsb = auftrag(49, 2)
    S.marke["sb_sj"] = len(S.sj) - 1
    ev(52, 0xB00 | (3 << 6), 0, F)                          # Datenschlitz bei offenem Systemblock: sofort vergeben
    auftrag(52, 0, stufe=satz[3]["stufe"])
    S.marke["d3_sj"] = len(S.sj) - 1
    M = mess(sy(59) + 1700, jsb)
    S.sr.append((0, F, 0, 0))
    S.sfz.append((2, 0))
    soft = r.sende_soft(r.block_bits(r.NAHT_SB[0][0], 1), 720)
    S.softb.append(r.schreib_von(soft))
    P.um(sy(59) + 2320, 11, jsb, len(S.softb) - 1, 720)
    _block_soll(S, 2, [int(v) for v in soft], 0, F, M)
    S.marke["sb_naht"] = len(S.kpkt) - 1
    steuer(66, 1, F, [(nz(0, 0b0001, 3, 1, 0, 0, 0), EK), None, None])
    # ---- B: Systemblock nicht hörbar (ue_u1_akt): kein Auftrag, sr_fehl 5 einen Takt nach dem Ereignis, Paket verloren 5
    kb = 100
    P.um(sy(kb) - 50, 2, 21, 1)
    ev(kb, 0xB0A, 0, F + 1)
    S.sr.append((5, F + 1, 0, 0))
    S.sfz.append((2, 0))
    _block_soll(S, 2, None, 5, F + 1, None)
    S.marke["nh_pkt"] = len(S.kpkt) - 1
    P.um(sy(kb) + 100, 2, 21, 0)
    # ---- C: ohne sb_lesen ist Art 2 wie LEER; Art 3 löst am UE nichts aus
    kb = 110
    P.um(sy(kb) - 50, 2, 20, 0)
    ev(kb, 0xB0A, 0, F + 2)
    P.um(sy(kb) + 100, 2, 20, 1)
    ev(kb + 1, 0xB0B, 0, F + 2)
    # ---- D: der Auftrag Form 2 wird nicht angenommen und verfällt mit dem Ereignis Steuerbereich von SF1 → sr_fehl 3
    #         (Form 2), Paket Typ 11 verloren 3; der Auftrag Form 1 danach bekommt einen Fensterfehler → Typ 10 verloren 1
    kb = 120
    P.um(sy(kb) - 50, 2, 15, 1)
    ev(kb, 0xB0A, 0, F + 3)
    ev(kb + 17, 0xB01, 1, F + 3)
    S.sr.append((3, F + 3, 0, 0))
    S.sfz.append((2, 0))
    S.cv[2] += 1
    _block_soll(S, 2, None, 3, F + 3, None)
    P.um(sy(kb + 17) + 6, 2, 15, 0)                         # nicht im Takt der ersten Annahmeprüfung (Wettlauf)
    j = auftrag(kb + 17, 1, maske=7)
    mess(sy(kb + 19) + 1500, j, 1)
    S.sr.append((1, F + 3, 1, 7))
    S.cv[0] += 1
    s = r.erwartung(dict(art=1, soft=None, maske=7, ek=EK, assoc=1, bc=1, fehl=1, frame=F + 3, sf=1, dth=0, tau=0, e=0,
                         pg=0, pu=0))
    S.kpkt.append(s["pkt"])
    S.dlc.append(s["dlc"])
    S.fertig.append((1, s["satz"]))
    # ---- E: Rückstau im Auftrag Form 2 (mess_fehl[1]) → Paket Typ 11 verloren 2, kein Verlustpaket von ng_rx_ctl
    sb(150, F + 4, fehl=2)
    # ---- F: ng_rx_slot lehnt den Auftrag Form 2 ab (sj_err) → verloren 3
    sb(170, F + 5, sjerr=True)
    # ---- G: Stille → Block aus lauter Nullen, Paket Typ 11 mit crc_ok 0, cnt_sb_bad
    sb(180, F + 6, soft=np.zeros(720, dtype=np.int64))
    S.marke["sb_null"] = len(S.kpkt) - 1
    # ---- H: zweiter Vektor der Naht, schwach (q = ±2)
    sb(200, F + 7, soft=r.sende_soft(r.block_bits(r.NAHT_SB[1][0], 1), 720, 2))
    S.c(2, 6000, 99, 0)

    mk = S.marke
    S.hand += [
        ("Naht §15 Nr. 2: Paket Typ 11 W0 0xA7B00008, Nutzbytes b3 d9 00 20 64 29 01 5a, crc_ok 1, durchlaeufe 1, "
         "W5 = {ek, 0}",
         lambda x: (mk["sb_naht"] < len(x["kpkt"]) and x["kpkt"][mk["sb_naht"]][0] == 0xA7B00008
                    and x["kpkt"][mk["sb_naht"]][6:] == [0x2000D9B3, 0x5A012964]
                    and x["kpkt"][mk["sb_naht"]][1] & 0x13F == 0x101 and x["kpkt"][mk["sb_naht"]][5] == (EK << 16), "")),
        ("Systemblock nicht hörbar: Paket Typ 11 len 0, W5 = {ek, 9'd0, 3'd5, 4'd0} = 0x2A5C_0050",
         lambda x: (mk["nh_pkt"] < len(x["kpkt"]) and x["kpkt"][mk["nh_pkt"]][0] == 0xA7B00000
                    and x["kpkt"][mk["nh_pkt"]][5] == ((EK << 16) | 0x50), "")),
        ("Systemblock nicht hörbar: sr_mess (sr_fehl 5, sr_form 2) einen Takt nach dem Ereignis",
         lambda x: _nh_takt(x)),
        ("Naht §0 Nr. 20: Stille → Paket Typ 11 mit Nutzdaten 0, len 8, crc_ok 0",
         lambda x: (mk["sb_null"] < len(x["kpkt"]) and x["kpkt"][mk["sb_null"]][0] == 0xA7B00008
                    and x["kpkt"][mk["sb_null"]][6:] == [0, 0] and x["kpkt"][mk["sb_null"]][1] & 0x100 == 0, "")),
        ("ein Datenschlitz wartet nicht auf den offenen Auftrag Form 2 (Auftrag ≤ 4 Takte nach seinem Ereignis)",
         lambda x: _sofort(x, mk["d3_sj"], 0xBC0)),
        ("Auftrag Form 2: sj_form 2, Stufe 0, Maske 0, Startwert dth_ue",
         lambda x: (mk["sb_sj"] < len(x["sj"]) and x["sj"][mk["sb_sj"]][1:] == (0, x["sj"][mk["sb_sj"]][2], DTH, 2, 0),
                    str(x["sj"][mk["sb_sj"]] if mk["sb_sj"] < len(x["sj"]) else "fehlt"))),
    ]
    return S


def szenario_bs_ra(raster=128):
    """BS, sw_en = 1: ra_stb von ng_slotctl, Auftrag Form 3, Begleitung mit sr_timing, Paket Typ 12 (C3-Naht §4.1, §6.1)"""
    S = Szenario("bs_ra" if raster == 128 else "bs_ra_%d" % raster)
    G = 0x0D10
    cps = 128.0 if raster == 128 else 390.625
    d0 = [rxd(2, 0, 0x25), 0xF000, 0xF000, 0xF000]          # Parität 0: Schlitz 0 Stufe 2, Nutzer 37
    for sel, wert in ((1, 0), (2, 1), (0, 1), (10, DTH), (20, 1), (4, sum(v << (16 * k) for k, v in enumerate(d0)))):
        S.set(sel, wert)
    P = Plan(S)
    sy = lambda k: 2000 + symtakt(raster, k)                # Takt des Beginns von UL-Symbol k
    N0 = 900000
    nv = lambda k: (N0 + 68 * k) & r.M32

    def ra(kb, rt, cfo, frame, vorw, soft=None, fehl=0, angenommen=True):
        """RA-Akquisition im Fenster, dessen Symbol 48 bei kb beginnt: rach_timing rt → s = b48 + 339 + rt, n0 = s + 1;
        ra_stb 1 700 Takte nach dem Abtastwert s. angenommen = False: der Auftrag wird nicht angenommen (Sperre), es
        folgen weder Messwerte noch Softwerte. → Auftrag j oder None"""
        n0 = (nv(kb) + 339 + rt + 1) & r.M32
        t_ra = sy(kb) + int((339 + rt) * cps) + 1700
        P.um(t_ra, 12, n0, frame, rt & 0xFFFF, cfo)
        if not angenommen:
            return None
        j = len(S.jobs)
        S.jobs.append(dict(form=3, kenn=S.tag & 15))
        S.sj.append((n0, 0, S.tag & 15, 0 if vorw else cfo, 3, 0))
        if vorw:
            S.sv.append(j)
        S.tag += 1
        t = sy(kb) + int((339 + rt + 1 + 68 * 5 + 66) * cps) + 1700     # Fenster des vierten Blocksymbols + E1
        M = Mess(j)
        P.um(t, 3, j, fehl, M.dth & r.M32, M.tau & 0x1FF, M.pg, M.pu)
        S.sr.append((fehl, frame, 0, 0))
        S.sfz.append((3, rt & 0xFFFF))
        if fehl:
            S.cv[fehl - 1] += 1
            _block_soll(S, 3, None, fehl, frame, None, timing=rt)
            return j
        S.softb.append(r.schreib_von(soft))
        P.um(t + 350, 11, j, len(S.softb) - 1, 320)
        _block_soll(S, 3, [int(v) for v in soft], 0, frame, M, timing=rt)
        return j

    # Ereignis ohne Auftrag (Schlitz 1: Stufe 15) mit anderem Rahmen und sf 5: cur_frame/cur_sf ≠ Werte der Anfrage
    P.um(sy(2), 1, 0xB00 | (1 << 6), nv(2), 0x7777, 5, 0)
    # ---- A: ra_vorw = 1, rach_timing 14: Auftrag Form 3 mit Startwert 0 und sj_vorw0; Anfrage Naht §15 Nr. 3 (q = ±2)
    P.um(sy(2) + 10, 2, 22, 1)
    ra(48, 14, 0x00ABCDEF, G, 1, soft=r.sende_soft(r.block_bits(r.NAHT_RA[0][0], 2), 320, 2))
    S.marke["ra_naht"] = len(S.kpkt) - 1
    # ---- B: ra_vorw = 0, rach_timing −16: Startwert ra_cfo, kein sj_vorw0; Stille → Nullblock, crc_ok 0
    P.um(sy(70), 2, 22, 0)
    ra(80, -16, 0xFFF01234, G + 1, 0, soft=np.zeros(320, dtype=np.int64))
    S.marke["ra_null"] = len(S.kpkt) - 1
    # ---- C: ra_vorw = 1; der Auftrag Form 3 wird nicht angenommen und verfällt mit dem nächsten Datenschlitz der BS →
    #         sr_fehl 3 (Form 3, rach_timing 64), Paket Typ 12 verloren 3; der Datenschlitz danach ohne sj_vorw0
    P.um(sy(100), 2, 22, 1)
    P.um(sy(100) + 10, 2, 15, 1)
    ra(112, 64, 0x00000777, G + 2, 1, angenommen=False)     # nicht angenommen: kein SJ, keine Marke
    P.um(sy(130), 1, 0xB00, nv(130), G + 2, 2, 0)           # Datenschlitz 0 von sf 2 (Parität 0): der Auftrag verfällt
    S.sr.append((3, G + 2, 0, 0))
    S.sfz.append((3, 64))
    S.cv[2] += 1
    _block_soll(S, 3, None, 3, G + 2, None, timing=64)
    S.marke["ra_verf"] = len(S.kpkt) - 1
    P.um(sy(130) + 6, 2, 15, 0)
    S.jobs.append(dict(form=0, kenn=((0x25 & 15) << 4) | (S.tag & 15)))
    S.sj.append((nv(130), 2, ((0x25 & 15) << 4) | (S.tag & 15), 0, 0, 0))
    S.tag += 1
    # ---- D: Fensterfehler im Auftrag Form 3 → Paket Typ 12 verloren 1
    ra(148, 0, 0x00000001, G + 3, 1, fehl=1)
    # ---- E: ra_stb ohne Wirkung bei sw_en = 0, bei rx_en = 0 und am UE
    for kb, sel, aus, an in ((170, 2, 0, 1), (180, 0, 0, 1), (190, 1, 1, 0)):
        P.um(sy(kb), 2, sel, aus)
        P.um(sy(kb) + 500, 12, nv(kb) + 400, G + 4, 20, 0x5555)
        P.um(sy(kb) + 1000, 2, sel, an)
    # ---- F: Tafeleinträge Art 2 und Art 3 lösen an der BS nichts aus (sb_lesen = 1 liegt an)
    P.um(sy(200), 1, 0xB0A, nv(200), G + 5, 0, 0)
    P.um(sy(201), 1, 0xB0B, nv(201), G + 5, 0, 0)
    # ---- G: rach_timing 35 mit dem zweiten Vektor der Naht
    ra(210, 35, 0x00123456, G + 6, 1, soft=r.sende_soft(r.block_bits(r.NAHT_RA[1][0], 2), 320))
    S.c(2, 5000, 99, 0)

    mk = S.marke
    S.hand += [
        ("Naht §15 Nr. 3, 6: Paket Typ 12 W0 0xA7C00005, Nutzbytes cd bc 37 af 02, crc_ok 1, W5 = 0x000E_0000 "
         "(rach_timing 14)",
         lambda x: (mk["ra_naht"] < len(x["kpkt"]) and x["kpkt"][mk["ra_naht"]][0] == 0xA7C00005
                    and x["kpkt"][mk["ra_naht"]][6:] == [0xAF37BCCD, 0x02] and x["kpkt"][mk["ra_naht"]][5] == 0x000E0000
                    and x["kpkt"][mk["ra_naht"]][1] == ((G << 16) | 0x101), "")),
        ("Stille im RA-Fenster: Paket Typ 12 mit Nutzdaten 0, crc_ok 0; rach_timing −16 → W5 = 0xFFF0_0000",
         lambda x: (mk["ra_null"] < len(x["kpkt"]) and x["kpkt"][mk["ra_null"]][0] == 0xA7C00005
                    and x["kpkt"][mk["ra_null"]][6:] == [0, 0] and x["kpkt"][mk["ra_null"]][5] == 0xFFF00000
                    and x["kpkt"][mk["ra_null"]][1] & 0x100 == 0, "")),
        ("Auftrag Form 3 verfallen: Paket Typ 12 len 0, W5 = {rach_timing 64, verloren 3} = 0x0040_0030",
         lambda x: (mk["ra_verf"] < len(x["kpkt"]) and x["kpkt"][mk["ra_verf"]][0] == 0xA7C00000
                    and x["kpkt"][mk["ra_verf"]][5] == 0x00400030, "")),
        ("ra_stb → Auftrag Form 3 an ng_rx_slot höchstens 4 Takte (Naht §11 Y5: „wenige Takte“)",
         lambda x: _ra_takt(x)),
    ]
    return S


def _nh_takt(x):
    """Abstand SR (fehl 5) zum letzten Ereignis Systemblock (st_ent Art 2) davor"""
    sr = [t for t, v in x["sr"] if v[0] == 5]
    if len(sr) != 1:
        return False, "%d Meldungen mit sr_fehl 5" % len(sr)
    ev = [t for t, e in x["ev"] if (e >> 8) == 11 and (e & 3) == 2 and t < sr[0]]
    if not ev:
        return False, "kein Ereignis davor"
    return sr[0] - ev[-1] == 1, "%d Takt(e)" % (sr[0] - ev[-1])


def _sofort(x, isj, ent):
    """Auftrag isj höchstens 4 Takte nach dem letzten Ereignis mit st_ent = ent davor"""
    if isj >= len(x["sjt"]):
        return False, "Auftrag fehlt"
    t = x["sjt"][isj]
    ev = [te for te, e in x["ev"] if e == ent and te < t]
    if not ev:
        return False, "kein Ereignis davor"
    return t - ev[-1] <= 4, "%d Takte" % (t - ev[-1])


def _ra_takt(x):
    """jeder Auftrag Form 3 höchstens 4 Takte nach einem ra_stb"""
    tj = [t for t, v in zip(x["sjt"], x["sj"]) if v[4] == 3]
    if not tj or not x["ras"]:
        return False, "kein Auftrag Form 3"
    ab = [min(t - tr for tr, _ in x["ras"] if tr < t) for t in tj if any(tr < t for tr, _ in x["ras"])]
    return len(ab) == len(tj) and max(ab) <= 4, "%s Takte (%d Aufträge)" % (max(ab) if ab else "–", len(tj))


def szenarien_c3(raster):
    return [szenario_ue_sb(raster), szenario_bs_ra(raster)]


def vergleich_c9(merke, S, d, rc, k="C9"):
    """C3: Szenario des Teils ctl3 gegen seine Sollwerte"""
    nm = S.name
    merke(k, "%s: Lauf endet regulär (ENDE, keine Zeitgrenze), keine Protokollmeldung" % nm,
          rc == 0 and d["ENDE"] is not None and d["ENDE"].startswith("ENDE") and not d["PROT"],
          "%s%s" % (d["ENDE"], (", " + d["PROT"][0][:70]) if d["PROT"] else ""))
    ist = [x for _, x in d["SJ"]]
    merke(k, "%s: Aufträge an ng_rx_slot (n0, Stufe, Kennung, Startwert, Form, Maske)" % nm, ist == S.sj,
          "%d Aufträge, Soll %d%s" % (len(ist), len(S.sj), "" if ist == S.sj else "; erster Unterschied bei %d"
                                      % next((i for i in range(max(len(ist), len(S.sj)))
                                              if i >= len(ist) or i >= len(S.sj) or ist[i] != S.sj[i]), -1)))
    ist = [j for j, _ in d["SV"]]
    merke(k, "%s: sj_vorw0 genau an den Aufträgen Form 3 mit ra_vorw" % nm, ist == S.sv, "%s, Soll %s" % (ist, S.sv))
    ist = [x for _, x in d["SR"]]
    merke(k, "%s: Begleitung sr_mess (fehl, frame, sf, maske)" % nm, ist == S.sr, "%s, Soll %s" % (ist, S.sr))
    ist = [x for _, x in d["SF"]]
    merke(k, "%s: Begleitung sr_form und sr_timing je sr_mess der Formen 2/3" % nm, ist == S.sfz,
          "%s, Soll %s" % (ist, S.sfz))
    kp = [w for _, w in d["PKT"] if r.ist_k(w)]
    dat = [w for _, w in d["PKT"] if not r.ist_k(w)]
    merke(k, "%s: Pakete Typ 10/11/12 Wort für Wort (W0–W5, Nutzbytes, crc_ok, verloren, rach_timing)" % nm,
          kp == S.kpkt, "%d Pakete, Soll %d%s" % (len(kp), len(S.kpkt), "" if kp == S.kpkt else
                                                  "; erster Unterschied bei %d" % next(
                                                      (i for i in range(max(len(kp), len(S.kpkt)))
                                                       if i >= len(kp) or i >= len(S.kpkt) or kp[i] != S.kpkt[i]), -1)))
    merke(k, "%s: kein Daten- oder Verlustpaket von ng_rx_ctl (Formen 2/3 geben keines)" % nm, dat == S.pkt,
          "%d Pakete, Soll %d" % (len(dat), len(S.pkt)))
    ist = [x for _, x in d["FERTIG"]]
    merke(k, "%s: sw_fertig nur je Steuerbereich, mit sw_sf und Schlitzsätzen" % nm, ist == S.fertig,
          "%d, Soll %d" % (len(ist), len(S.fertig)))
    ist = [x for _, x in d["DLC"]]
    merke(k, "%s: ue_dlctrl nur je Steuerbereich" % nm, ist == S.dlc, "%d, Soll %d" % (len(ist), len(S.dlc)))
    merke(k, "%s: Zählerpulse cnt_verl je Ursache (Fenster, Rückstau, Auftrag, Dekoder)" % nm, d["CV"] == S.cv,
          "%s, Soll %s" % (d["CV"], S.cv))
    merke(k, "%s: Zählerpulse cnt_sb_ok, cnt_sb_bad, cnt_ra_ok, cnt_ra_bad" % nm, d["CB"] == S.cb,
          "%s, Soll %s" % (d["CB"], S.cb))
    t12 = [t for t, w in d["PKT"] if r.ist_k(w) and ((w[0] >> 20) & 15) == 12]
    merke(k, "%s: ev_ra je Paket Typ 12, nach dem Paket" % nm,
          len(d["RA"]) == S.ra and len(t12) == S.ra and all(a > b for a, b in zip(d["RA"], t12)),
          "%d Pulse, %d Pakete Typ 12, Soll %d" % (len(d["RA"]), len(t12), S.ra))
    x = dict(kpkt=kp, sj=[v for _, v in d["SJ"]], sjt=[t for t, _ in d["SJ"]], sr=d["SR"], ev=d["EV"], ras=d["RAS"])
    for name, fn in S.hand:
        try:
            ok, wert = fn(x)
        except (IndexError, KeyError, TypeError, ValueError) as e:
            ok, wert = False, "Auswertung: %s" % e
        merke(k, "%s: %s" % (nm, name), ok, wert)


def zeiten_c3(S, d):
    """Takte sr_mess (gültig) → letztes Wort des Pakets Typ 11/12 (Softwerte 620/350 Takte nach sr_mess, dann
    720/320 Werte, Auswertung, Paket)"""
    aus = []
    srt = [t for t, v in d["SR"] if v[0] == 0]
    for typ, text in ((11, "Systemblock"), (12, "Anfrage")):
        w = []
        for t, p in d["PKT"]:
            if r.ist_k(p) and ((p[0] >> 20) & 15) == typ and (p[0] & 0xFFF):
                vor = [ts for ts in srt if ts < t]
                if vor:
                    w.append(t - vor[-1])
        if w:
            aus.append("%s %s: sr_mess → letztes Wort des Pakets Typ %d %d … %d Takte (%d Pakete; darin %d Takte bis zum "
                       "ersten Softwert und %d Softwerte)" % (S.name, text, typ, min(w), max(w), len(w),
                                                              620 if typ == 11 else 350, 720 if typ == 11 else 320))
    return aus


MUTANTEN_C3 = [
    ("sb_ohne_lesen", "ng_rx_ctl.v", "(st_ent[1:0] == 2'd2) && sb_lesen;", "(st_ent[1:0] == 2'd2);"),
    ("sb_an_der_bs", "ng_rx_ctl.v", "wire        ev_sb  = ev_ng && sw_en && role_ue && (st_ent[1:0] == 2'd2)",
     "wire        ev_sb  = ev_ng && sw_en && (st_ent[1:0] == 2'd2)"),
    ("sb_trotz_u1", "ng_rx_ctl.v", "ev_still_r <= ev_sb && ue_u1_akt;", "ev_still_r <= 1'b0;"),
    ("sb_u1_ohne_meldung", "ng_rx_ctl.v", "srk_r      <= 1'b1;\n                    f1_form_r  <= 2'd2;",
     "srk_r      <= 1'b0;\n                    f1_form_r  <= 2'd2;"),
    ("sb_als_form_1", "ng_rx_ctl.v", "ev_form_r  <= ev_anf ? 2'd3 : (ev_sb ? 2'd2 :", "ev_form_r  <= ev_anf ? 2'd3 : (ev_sb ? 2'd1 :"),
    ("anfrage_am_ue", "ng_rx_ctl.v", "wire        ev_anf = ra_stb && rx_en && sw_en && !role_ue;",
     "wire        ev_anf = ra_stb && rx_en && sw_en;"),
    ("anfrage_ohne_sw_en", "ng_rx_ctl.v", "wire        ev_anf = ra_stb && rx_en && sw_en && !role_ue;",
     "wire        ev_anf = ra_stb && rx_en && !role_ue;"),
    ("anfrage_n0_raster", "ng_rx_ctl.v", "ev_n0_r    <= (ev_anf ? ra_n0 : cur_base) + (role_ue ? OFF_UE : OFF_BS);",
     "ev_n0_r    <= cur_base + (role_ue ? OFF_UE : OFF_BS);"),
    ("anfrage_rahmen", "ng_rx_ctl.v", "ev_frame_r <= ev_anf ? ra_frame : cur_frame;", "ev_frame_r <= cur_frame;"),
    ("anfrage_sf", "ng_rx_ctl.v", "ev_sf_r    <= ev_anf ? 3'd0 : cur_sf;", "ev_sf_r    <= cur_sf;"),
    ("vorw_immer_cfo", "ng_rx_ctl.v", "sj_dtheta  <= ev_form_r[0] ? (ra_vorw ? 32'd0 : ra_cfo) : dth_ue;",
     "sj_dtheta  <= ev_form_r[0] ? ra_cfo : dth_ue;"),
    ("vorw_nie_cfo", "ng_rx_ctl.v", "sj_dtheta  <= ev_form_r[0] ? (ra_vorw ? 32'd0 : ra_cfo) : dth_ue;",
     "sj_dtheta  <= ev_form_r[0] ? 32'd0 : dth_ue;"),
    ("vorw0_fehlt", "ng_rx_ctl.v", "sj_vorw0   <= ev_form_r[0] && ra_vorw;", "sj_vorw0   <= 1'b0;"),
    ("vorw0_bleibt", "ng_rx_ctl.v", "sj_vorw0   <= 1'b0;                                              // C3: nur der Auftrag",
     "sj_vorw0   <= sj_vorw0;                                          // C3: nur der Auftrag"),
    ("timing_null", "ng_rx_ctl.v", "assign sr_timing = ra_timing;", "assign sr_timing = 16'd0;"),
    ("sr_form_fest", "ng_rx_ctl.v", "assign sr_form  = f1_form_r;", "assign sr_form  = 2'd1;"),
    ("verfall_als_form_1", "ng_rx_ctl.v", "f1_form_r  <= ev_form_r;                                 // C3",
     "f1_form_r  <= 2'd1;                                      // C3"),
    ("verfall_block_als_daten", "ng_rx_ctl.v", "(js == J_JOB) && (ev_form_r == 2'd0) && !ev_nref_r;",
     "(js == J_JOB) && !ev_form_r[0] && !ev_nref_r;"),                                   # C4: Anker mit !ev_nref_r
    ("daten_warten_auf_sb", "ng_rx_ctl.v", "if (ev_sw) begin                                                 // C1: D0 hält bis sw_fertig",
     "if (ev_sw || ev_sb) begin                                        // C1: D0 hält bis sw_fertig"),
    ("begleitung_nur_form_1", "ng_rx_ctl.v", "if (sj_fire && ((sj_form != 2'd0) || sj_nref)) begin",
     "if (sj_fire && ((sj_form == 2'd1) || sj_nref)) begin"),                            # C4: Anker mit sj_nref
    ("n0_ue_minus_67", "ng_rx_ctl.v", "localparam [31:0] OFF_UE  = N0_KORR_UE;", "localparam [31:0] OFF_UE  = N0_KORR_UE - 67;"),
    ("sb_maske_der_klasse", "ng_rx_ctl.v", "f1_maske_r <= (ev_form_r[1] || ev_nref_r) ? 3'd0 : ev_maske_r;",
     "f1_maske_r <= ev_nref_r ? 3'd0 : ev_maske_r;"),                                    # C4: Anker mit ev_nref_r
]


def mutanten_c3(merke, B, LOG, inc):
    """C10: Mutanten auf den C3-Wegen von ng_rx_ctl; erkannt, wenn ein Prüfpunkt von C9 (Raster 128) scheitert"""
    dateien = ("ng_rx_ctl.v", "ng_rxq_pack.v", "ng_sw_rx.v")
    for name, datei, alt, neu in MUTANTEN_C3:
        txt = open(os.path.join(r.RTL, datei), encoding="utf-8").read()
        if txt.count(alt) != 1:
            merke("C10", "Mutante %s: Anker eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        md = os.path.join(B, "mutctl3", name)
        os.makedirs(md, exist_ok=True)
        for dn in dateien:
            q = open(os.path.join(r.RTL, dn), encoding="utf-8").read()
            open(os.path.join(md, dn), "w", encoding="utf-8").write(q.replace(alt, neu) if dn == datei else q)
        exe, rc, _ = bau(os.path.join(md, "obj"), os.path.join(md, "bau.log"), False, inc, q=md,
                         sw=os.path.join(md, "ng_sw_rx.v"))
        if exe is None:
            merke("C10", "Mutante %s erkannt (Bau scheitert)" % name, True, "rc=%d" % rc)
            continue
        fehl = []
        lok = lambda k, n, ok, w="": fehl.append(n) if not ok else None
        namen = []
        for S in szenarien_c3(128):
            rc_, _, d = fahre(exe, S, os.path.join(md, S.name), extra=("+maxtakte=%d" % MAXTAKTE_C3,))
            vergleich_c9(lok, S, d, rc_)
            namen.append(S.name)
        merke("C10", "Mutante %s (%s) erkannt" % (name, datei), len(fehl) > 0,
              "%d Prüfpunkte scheitern%s" % (len(fehl), (", z. B. " + fehl[0][:60]) if fehl else ""))
        subprocess.run(["rm", "-rf", os.path.join(md, "obj")])
        for sd in namen:                                  # Eingaben neu erzeugbar
            for fn in ("cmd.hex", "soft.hex", "dec.hex", "softb.hex"):
                try:
                    os.remove(os.path.join(md, sd, fn))
                except OSError:
                    pass


def lauf_c3(merke, lauf_, B, LOG):
    """Teil ctl3 (C9–C11) → dict(laeufe, zeit)"""
    erg = dict(laeufe={}, zeit=[])
    inc = os.path.join(B, "inc")
    exe, rc, sek = bau(os.path.join(B, "obj_ctl3"), os.path.join(LOG, "bau_ctl3.log"), False, inc)
    merke("C9", "Bau tb_rx_ctl mit ng_rx_ctl/ng_rxq_pack/ng_sw_rx/ng_tbv (Quellen C3)", exe is not None,
          "rc=%d, %.0f s" % (rc, sek))
    if exe:
        for raster, k in ((128, "C9"), (390, "C11")):
            for S in szenarien_c3(raster):
                rc_, sek_, d = fahre(exe, S, os.path.join(B, "ctl_" + S.name), extra=("+maxtakte=%d" % MAXTAKTE_C3,))
                erg["laeufe"]["ctl_" + S.name] = "%s, %d Aufträge, %d Pakete, %.1f s" % (d["ENDE"], len(d["SJ"]),
                                                                                     len(d["PKT"]), sek_)
                vergleich_c9(merke, S, d, rc_, k=k)
                erg["zeit"] += zeiten_c3(S, d)
        if not OHNE_MUT:
            mutanten_c3(merke, B, LOG, inc)
    subprocess.run(["rm", "-rf", os.path.join(B, "obj_ctl3")])
    return erg


# ---------------------------------------------------------------------------------------------------- C4 (Teil ctl4)
def szenario_bs_sond(raster=128):
    """BS, sw_en = 1: Ereignis Sondierung (Typ 14, lat_sond<p>), Auftrag „nur Referenz“, Begleitung, Paket Typ 9
    (c4_naht.md §2.2, §4.3, §4.4, §7 Nr. 1, §12 Nr. 5)"""
    S = Szenario("bs_sond" if raster == 128 else "bs_sond_%d" % raster)
    F = 0x0E40
    cps = 128 if raster == 128 else 390.625
    d0 = [rxd(2, 0, 0x25), 0xF000, 0xF000, 0xF000]          # Parität 0: Datenschlitz 0 Stufe 2, Nutzer 37
    for sel, wert in ((1, 0), (2, 1), (0, 1), (10, DTH), (4, sum(v << (16 * k) for k, v in enumerate(d0))),
                      (23, 0x40 | 5), (24, 0x40 | 37)):
        S.set(sel, wert)
    N0 = 1200000
    t_fertig = int(1800 * cps / 128)                        # Fenster → Messwerte (§8 Z5: rund 1 800 Takte im Raster 128)
    soll_t9 = {}

    def sond(sf, frame, n0, nutzer, fehl=0, dt=50, mess=True):
        S.ev(0xE00, n0, frame, sf, dt=dt)                   # Typ 14 (UL 32), BS: cur_base = cur_n
        j = len(S.jobs)
        S.jobs.append(dict(form=0, nref=1, nutzer=nutzer))
        kenn = ((nutzer & 15) << 4) | (S.tag & 15)
        S.sj.append((n0, 0, kenn, 0, 0, 0))
        S.sn.append((j, nutzer))
        S.tag += 1
        if not mess:
            return j
        M = Mess(j)
        S.mess(j, fehl, M.dth, M.tau, M.pg, M.pu, dt=t_fertig)
        S.sr.append((fehl, frame, sf, 0))
        S.snr.append((fehl, nutzer, frame, sf))
        if fehl:
            S.cv[fehl - 1] += 1
        f = dict(art=1, fehl=fehl, nref=1, nutzer=nutzer, frame=frame, sf=sf, dth=M.dth, tau=M.tau, e=M.e, pg=M.pg,
                 pu=M.pu, maske=0, ek=0, assoc=1, bc=0)
        S.kpkt.append(r.erwartung(f)["pkt"])
        return j

    # A: Parität 0, Nutzer 5, gültig → Paket Typ 9 W5 0x0005_0000 (Naht §12 Nr. 5)
    sond(0, F, N0, 5, dt=100)
    S.marke["t9_gut"] = len(S.kpkt) - 1
    S.c(2, 4000, 99, 0)
    # B: Parität 1, Nutzer 37 (sj_kenn[7:4] = 5, sj_idx = 37), Fensterfehler → verloren 1, W2–W4 = 0
    sond(1, F + 1, N0 + 68 * 64, 37, fehl=1)
    S.marke["t9_fenster"] = len(S.kpkt) - 1
    S.c(2, 4000, 99, 0)
    # C: Parität 0 ohne gültigen Eintrag → nichts (auch kein Zählerpuls)
    S.set(23, 0x05)
    S.ev(0xE00, N0 + 68 * 128, F + 2, 2, dt=50)
    S.c(2, 3000, 99, 0)
    S.set(23, 0x40 | 5)
    # D: Auftrag nicht angenommen (Sperre), verfällt mit dem nächsten Ereignis (Datenschlitz 0 der Parität 0) → sr_fehl 3,
    #    Paket Typ 9 verloren 3 (W5 0x0005_0030), kein Verlustpaket; danach der Datenschlitz als gewöhnlicher Auftrag
    S.set(15, 1)
    S.ev(0xE00, N0 + 68 * 192, F + 3, 4, dt=50)
    S.ev(0xB00, N0 + 68 * 196, F + 3, 4, dt=3000)
    S.sr.append((3, F + 3, 4, 0))
    S.snr.append((3, 5, F + 3, 4))
    S.cv[2] += 1
    S.kpkt.append(r.erwartung(dict(art=1, fehl=3, nref=1, nutzer=5, frame=F + 3, sf=4, dth=0, tau=0, e=0, pg=0, pu=0,
                                   maske=0, ek=0, assoc=1, bc=0))["pkt"])
    S.marke["t9_verf"] = len(S.kpkt) - 1
    S.set(15, 0, dt=6)
    S.jobs.append(dict(form=0))
    S.sj.append(((N0 + 68 * 196) & r.M32, 2, ((0x25 & 15) << 4) | (S.tag & 15), 0, 0, 0))
    S.tag += 1
    S.c(2, 3000, 99, 0)
    # E: Typ 14 am UE und bei rx_en = 0: nichts
    for sel, aus, an in ((1, 1, 0), (0, 0, 1)):
        S.set(sel, aus)
        S.ev(0xE00, N0 + 68 * 256, F + 4, 0, dt=50)
        S.set(sel, an, dt=500)
    # F: wie A mit Parität 1, Nutzer 37, gültig (nach den Ereignissen ohne Wirkung)
    sond(1, F + 5, N0 + 68 * 320, 37, dt=500)
    S.c(2, 5000, 99, 0)

    mk = S.marke
    S.hand += [
        ("Naht §12 Nr. 5: Paket Typ 9 W0 0xA7900000, W5 = 0x0005_0000 (Nutzer 5, gültig), crc_ok 1, durchlaeufe 0",
         lambda x: (x["kpkt"][mk["t9_gut"]][0] == 0xA7900000 and x["kpkt"][mk["t9_gut"]][5] == 0x00050000
                    and (x["kpkt"][mk["t9_gut"]][1] >> 8) & 1 == 1 and x["kpkt"][mk["t9_gut"]][1] & 0x3F == 0,
                    "W5 %08X" % x["kpkt"][mk["t9_gut"]][5])),
        ("Paket Typ 9 Fenster verloren: W5 = 0x0025_0010, W2–W4 = 0, crc_ok 0",
         lambda x: (x["kpkt"][mk["t9_fenster"]][5] == 0x00250010 and x["kpkt"][mk["t9_fenster"]][2:5] == [0, 0, 0]
                    and (x["kpkt"][mk["t9_fenster"]][1] >> 8) & 1 == 0, "W5 %08X" % x["kpkt"][mk["t9_fenster"]][5])),
        ("Auftrag „nur Referenz“ verfallen: Paket Typ 9 len 0, W5 = 0x0005_0030",
         lambda x: (x["kpkt"][mk["t9_verf"]][5] == 0x00050030, "W5 %08X" % x["kpkt"][mk["t9_verf"]][5])),
    ]
    return S


def szenario_ue_ks():
    """UE, sw_en = 1: Klasse KS (ue_sond_akt) – Ereignis Steuerbereich ohne Auftrag, sr_fehl 5 einen Takt danach,
    Paket Typ 10 len 0 mit verloren 5 (c4_naht.md §2.2, §4.3); Typ 14 am UE ohne Wirkung; danach K0 wie bisher"""
    S = Szenario("ue_ks")
    F = 0x0A11
    for sel, wert in ((1, 1), (2, 1), (0, 1), (10, DTH), (3, 0), (6, EK | (1 << 16) | (1 << 17)), (23, 0x40 | 5)):
        S.set(sel, wert)
    n = 20000
    S.set(25, 1)
    S.ev(0xE00, n, F, 2, dt=50)                             # Typ 14 am UE: nichts (auch mit gültigem lat_sond)
    S.ev(0xB01, n + 67, F, 3, dt=500)                       # Steuerbereich in Klasse KS
    S.sr.append((5, F, 3, 0))
    s_ = r.erwartung(dict(art=1, soft=None, maske=0, ek=EK, assoc=1, bc=1, fehl=5, frame=F, sf=3, dth=0, tau=0, e=0,
                          pg=0, pu=0))
    S.kpkt.append(s_["pkt"])
    S.dlc.append(s_["dlc"])
    S.fertig.append((3, saetze(None, 0)[1]))
    S.marke["ks_t10"] = len(S.kpkt) - 1
    S.c(2, 6000, 99, 0)
    # KS hat Vorrang vor den Klassen KU/KT: auch mit ue_u2_akt = 1 kein Auftrag
    S.set(3, 1)
    S.ev(0xB01, n + 67 + 68 * 64, F + 1, 5, dt=50)
    S.sr.append((5, F + 1, 5, 0))
    s_ = r.erwartung(dict(art=1, soft=None, maske=0, ek=EK, assoc=1, bc=1, fehl=5, frame=F + 1, sf=5, dth=0, tau=0, e=0,
                          pg=0, pu=0))
    S.kpkt.append(s_["pkt"])
    S.dlc.append(s_["dlc"])
    S.fertig.append((5, saetze(None, 0)[1]))
    S.c(2, 6000, 99, 0)
    # ue_sond_akt = 0: Klasse KU wie bisher – Auftrag Form 1 mit Maske 011
    S.set(25, 0)
    S.ev(0xB01, n + 67 + 68 * 128, F + 2, 6, dt=50)
    S.jobs.append(dict(form=1, stufe=0, maske=3, sf=6))
    S.sj.append(((n + 68 * 128) & r.M32, 0, S.tag & 15, DTH, 1, 3))
    S.tag += 1
    S.c(2, 3000, 99, 0)
    mk = S.marke
    S.hand += [
        ("Klasse KS: Paket Typ 10 len 0, W5 = {ek, 9'd0, 3'd5, 1'b0, 3'd0} = 0x2A5C_0050",
         lambda x: (x["kpkt"][mk["ks_t10"]][5] == ((EK << 16) | 0x50) and x["kpkt"][mk["ks_t10"]][0] & 0xFFF == 0,
                    "W5 %08X" % x["kpkt"][mk["ks_t10"]][5])),
        ("Klasse KS: sr_mess (sr_fehl 5) einen Takt nach dem Ereignis Steuerbereich",
         lambda x: _ks_takt(x)),
    ]
    return S


def _ks_takt(x):
    sr = [t for t, v in x["sr"] if v[0] == 5]
    ev = [t for t, e in x["ev"] if (e >> 8) == 11 and (e & 3) == 1]
    ab = [s_ - max(t for t in ev if t < s_) for s_ in sr if any(t < s_ for t in ev)]
    return len(sr) == 2 and ab == [1, 1], "%s Takt(e)" % ab


def vergleich_c12(merke, S, d, rc, k="C12"):
    """C4: Szenario des Teils ctl4 – wie vergleich_c9 und dazu SN, SNR, SO"""
    vergleich_c9(merke, S, d, rc, k=k)
    nm = S.name
    ist = [(j, i) for j, _, i in d["SN"]]
    merke(k, "%s: sj_nref genau an den Aufträgen der Sondierung, sj_idx = Nutzer (6 bit)" % nm, ist == S.sn,
          "%s, Soll %s" % (ist, S.sn))
    ist = [x for _, x in d["SNR"]]
    merke(k, "%s: Begleitung sr_nref mit sr_nutzer, sr_fehl, Rahmen, sf" % nm, ist == S.snr, "%s, Soll %s" % (ist, S.snr))
    t9 = [t for t, w in d["PKT"] if (w[0] >> 24) == 0xA7 and ((w[0] >> 20) & 15) == 9]
    merke(k, "%s: ev_sond je Paket Typ 9, einen Takt nach dem letzten Wort" % nm,
          len(d["SO"]) == len(S.snr) and len(t9) == len(S.snr) and all(a > b for a, b in zip(d["SO"], t9)),
          "%d Pulse, %d Pakete Typ 9, Soll %d" % (len(d["SO"]), len(t9), len(S.snr)))
    if S.sn:
        ab = [t - max(te for te, e in d["EV"] if te < t and (e >> 8) == 14) for _, t, _ in d["SN"]
              if any(te < t and (e >> 8) == 14 for te, e in d["EV"])]
        merke(k, "%s: Typ 14 → Auftrag „nur Referenz“ an ng_rx_slot höchstens 4 Takte" % nm,
              len(ab) >= 1 and max(ab) <= 4, "%s Takte" % ab)


def lauf_c4(merke, lauf_, B, LOG):
    """Teil ctl4 (C12): Sondierung (BS) und Klasse KS (UE) am kleinen Treiber"""
    erg = dict(laeufe={}, zeit=[])
    inc = os.path.join(B, "inc")
    exe, rc, sek = bau(os.path.join(B, "obj_ctl4"), os.path.join(LOG, "bau_ctl4.log"), False, inc)
    merke("C12", "Bau tb_rx_ctl mit ng_rx_ctl/ng_rxq_pack/ng_sw_rx/ng_tbv (Quellen C4)", exe is not None,
          "rc=%d, %.0f s" % (rc, sek))
    if exe:
        for S in (szenario_bs_sond(128), szenario_bs_sond(390), szenario_ue_ks()):
            rc_, sek_, d = fahre(exe, S, os.path.join(B, "ctl_" + S.name), extra=("+maxtakte=%d" % MAXTAKTE_C3,))
            erg["laeufe"]["ctl_" + S.name] = "%s, %d Aufträge, %d Pakete, %.1f s" % (d["ENDE"], len(d["SJ"]),
                                                                                 len(d["PKT"]), sek_)
            vergleich_c12(merke, S, d, rc_)
            sn = [t for t, _ in d["SNR"]]
            t9 = [t for t, w in d["PKT"] if (w[0] >> 24) == 0xA7 and ((w[0] >> 20) & 15) == 9]
            if sn and t9:
                erg["zeit"].append("%s: sr_mess (nref) → letztes Wort des Pakets Typ 9 %d … %d Takte (%d Pakete)"
                                   % (S.name, min(b - a for a, b in zip(sn, t9)), max(b - a for a, b in zip(sn, t9)),
                                      len(t9)))
    subprocess.run(["rm", "-rf", os.path.join(B, "obj_ctl4")])
    return erg


def trocken_c3(melde):
    """Python-Seite des Teils ctl3: Szenarien bauen sich in beiden Rastern mit denselben Sollwerten, die Zahlen der Naht
    stehen in den Sollpaketen, die Handprüfungen bestehen an den Sollwerten, die Mutanten-Anker sind eindeutig"""
    ok = True
    for a, b in zip(szenarien_c3(128), szenarien_c3(390)):
        gleich = (a.sj == b.sj and a.kpkt == b.kpkt and a.sr == b.sr and a.sfz == b.sfz and a.cv == b.cv and a.cb == b.cb
                  and a.ra == b.ra and a.sv == b.sv and a.fertig == b.fertig and a.dlc == b.dlc and not a.pkt)
        ok &= gleich
        melde(gleich, "Szenario %s: Raster 128 und 390/391 mit denselben Sollwerten (%d Aufträge, %d Pakete Typ 10/11/12, "
              "cnt_verl %s, Blockzähler %s, ev_ra %d)" % (a.name, len(a.sj), len(a.kpkt), a.cv, a.cb, a.ra))
        x = dict(kpkt=a.kpkt, sj=a.sj, sjt=[], sr=[], ev=[], ras=[])
        for name, fn in a.hand:
            if "Takt" in name:
                continue                                  # braucht Takte aus der Simulation
            gut, wert = fn(x)
            ok &= bool(gut)
            melde(gut, "%s: %s" % (a.name, name))
    fehl = [nm for nm, datei, alt, neu in MUTANTEN_C3
            if open(os.path.join(r.RTL, datei), encoding="utf-8").read().count(alt) != 1 or alt == neu]
    ok &= not fehl
    melde(not fehl, "Mutanten-Anker C10 je genau einmal in ng_rx_ctl.v (%d Mutanten)%s"
          % (len(MUTANTEN_C3), (": " + ", ".join(fehl)) if fehl else ""))
    return ok


# ---------------------------------------------------------------------------------------------------- Trockenlauf (C2)
def trocken():
    """Python-Seite des Teils ctl ohne Verilator (run_sw_rx.py --trocken): alle Szenarien bauen sich, ihre Befehlsströme
    lassen sich schreiben; Vektoren und Zahlen der C2-Naht §11 Nr. 1–3, 7 stimmen mit den Sollwerten der Szenarien"""
    ok = True

    def melde(gut, text):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", text))
    for v, n_soll, b_soll in NAHT_V:
        melde(v == n_soll and block_von(v, EK2) == b_soll, "Naht §11 Nr. 1: n = 0x%05X, block = 0x%09X (Soll 0x%09X)"
              % (v, block_von(v, EK2), b_soll))
    melde(rxd(9, 2, 3, 0, 5) == 0x9943, "Naht §11 Nr. 3: RX_DESC (Stufe 9, rv 2, neu 0, Platz 5, Nutzer 3) = 0x9943")
    alle = [szenario_ue(), szenario_bs(), szenario_alt(), szenario_alt_art1()] + szenarien_c2() + szenarien_c3(128) + \
        szenarien_c3(390)
    for S in alle:
        d = S.schreib()
        melde(len(S.cmd) < MAXC_TB and len(S.soft) <= 16 and len(S.dec) <= 64 and all(len(b) <= 511 for b in S.dec)
              and len(S.softb) <= MAXSB_TB and "softb.hex" in d,
              "Szenario %s: %d Befehle, %d Softwertsätze, %d Dekodieraufträge, %d Pakete, %d Typ 10, %d HQ, %d Hand"
              % (S.name, len(S.cmd), len(S.soft), len(S.dec), len(S.pkt), len(S.typ10), len(S.hq), len(S.hand)))
        assert "cmd.hex" in d
    U = szenarien_c2()[0]
    mk = U.marke
    melde(U.pkt[mk["V1_D1"][0]][5] == 0x12347180 and U.pkt[mk["V2_D1"][0]][5] == 0x12346580
          and U.hq[mk["hq_v2"]] == 0x1C1C08 and U.dj[mk["V2_D1"][1]] == (9, 0, 0, 3, 20),
          "Naht §11 Nr. 2: Soll W5 0x1234_7180 / 0x1234_6580, NG_HARQ 0x1C1C08 aus dem Merker-Modell")
    Bh = szenarien_c2()[1]
    melde(Bh.pkt[Bh.marke["d9943"][0]][5] == 0x00030680, "Naht §11 Nr. 3: Soll W5 0x0003_0680 aus dem Modell")
    K = szenarien_c2()[2]
    melde(K.typ10[K.marke["ktu_t10"]][5] == ((EK << 16) | 0x50) and K.sj[K.marke["kt_sj"]][4:] == (1, 4),
          "Naht §11 Nr. 7: KT job_maske 100, KTU W5 = 0x2A5C_0050 im Modell")
    # Selbstprobe der Handprüfungen: mit den Sollwerten als „Mitschrift“ müssen alle bestehen
    for S in szenarien_c2():
        x = dict(dat=S.pkt, t10=S.typ10, dj=S.dj, sj=S.sj, hq=S.hq, sr=[(i, v) for i, v in enumerate(S.sr)], ev=[])
        for name, fn in S.hand:
            if "einen Takt nach" in name:
                continue                                  # braucht Takte aus der Simulation
            gut, wert = fn(x)
            melde(gut, "%s: %s (%s)" % (S.name, name, wert))
    # C2.14: Gegenmodell rahmen_fest_rx und Merker-Modell dieses Skripts liefern dieselben Sollwerte
    for S in szenarien_c2():
        g = S.gm
        gut = g is not None and g["dj"] == S.dj and g["w5"] == [p[5] for p in S.pkt] and g["kb"] == S.kb and \
            (not g["ue_harq"] or g["hq"] == hq_folge(S.hq)) and (not g["fertig"] or g["fertig"] == S.fertig) and \
            all(S.typ10[i] == v for i, v in g["t10"].items())
        melde(gut, "%s: Gegenmodell rahmen_fest_rx = Merker-Modell (DJ %d, W5 %d, cnt_komb %d, NG_HARQ %d, Sätze %d, "
              "KTU %d)" % (S.name, len(g["dj"]) if g else -1, len(g["w5"]) if g else -1, g["kb"] if g else -1,
                           len(g["hq"]) if g else -1, len(g["fertig"]) if g else -1, len(g["t10"]) if g else -1))
    ok &= trocken_c3(melde)                                 # C3: Szenarien, Sollwerte und Mutanten-Anker des Teils ctl3
    # C3: Mutanten-Anker der Teile C4 und C6 stehen je genau einmal in ihrer Datei
    fehl = [nm for nm, datei, alt, neu in MUTANTEN + MUTANTEN_C2
            if open(os.path.join(r.RTL, datei), encoding="utf-8").read().count(alt) != 1]
    melde(not fehl, "Mutanten-Anker C4/C6 je genau einmal in ihrer Datei (%d + %d)%s"
          % (len(MUTANTEN), len(MUTANTEN_C2), (": " + ", ".join(fehl)) if fehl else ""))
    print("CTL TROCKEN %s" % ("PASS" if ok else "FAIL"))
    return ok


MAXC_TB = 1024                                            # tb_rx_ctl.v MAXC (Befehle je Lauf)
