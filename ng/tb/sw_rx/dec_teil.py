"""dec_teil.py – Teil dec des Prüfstands ng/tb/sw_rx (Arbeitspaket C2.14, Einzelprüfung PL): ng/rtl/ng_rx_ctl.v mit dem
ECHTEN Decoder ng/rtl/ng_ldpc_dec.v (H = LDPC_H = 8 Pufferplätze, SB_OFFEN 8, mit ng_ldpc_rom Port b wie u_ngd in
ng_rx_chain.v), ng_rxq_pack und – am UE – ng_sw_rx mit dem echten T3-Dekoder ng_tbv (C3: war hnap_rx_backend mit
hnap_viterbi27; die Steuerworte sind T3-Worte, run_sw_rx.KODE) am kleinen Treiber tb_rx_ctl.v (`define ECHT_DEC). Die Leseseite des Softwertpuffers bildet der Treiber nach (Antwort 3 Takte nach sb_re aus
+sbk=, je Dekodierauftrag die E Softwerte der Sendung im Strom e).

Aufruf über run_sw_rx.py --dec (make dec; in der Slice, ein Verilator-Bau mit -j 4, dann zwei Simulationen nacheinander).
Prüfpunkte C8 (alle Sollwerte aus dem verbindlichen Modell ng/sim/rahmen_fest_rx.py, Kombination und Dekodierung je
Pufferplatz = ldpc_fest.Zustand über rahmen_fest_rx._Harq.dekodiere):
  C8  Bau tb_rx_ctl mit ECHT_DEC; Blöcke aus ldpc_fest gesucht (Rauschkanal ldpc_vektoren._kanal, RV-Folge 0, 2, 3), die
      erst nach 1, 2 bzw. 3 Sendungen richtig dekodieren.
      Szenario dec_bs (BS, harq_en = 1; rv, neu, Platz aus RX_DESC): Blöcke auf den Plätzen 6, 1, 3 verschränkt über
      zwei und drei Sendungen, ein neuer Block auf einem schon benutzten Platz, eine Sendung mit neu = 0 auf einem
      unbenutzten Platz (der Decoder beginnt leer, W5.neu bleibt 0) und eine nach einem Stufenwechsel des Platzes.
      Szenario dec_ue (UE, harq_en = 1, Kennung 0x1234; Sätze über ng_sw_rx, neu aus den NDI-Merkern, Platz = Prozess):
      Prozesse 2 und 3 über zwei bzw. drei Sendungen (Worte mit RV-Index 0, 1, 2), dann ein neuer Block auf Prozess 2
      (NDI umgeschaltet, Stufe 2) über zwei Sendungen und ein neuer Block auf Prozess 6.
      Je Szenario: Aufträge an ng_rx_slot, Dekodieraufträge (Stufe, rv, neu, Platz), jedes Datenpaket Wort für Wort
      (W0–W5, Nutzbytes, W1.crc_ok = Prüfsumme der Nutzbytes, W1.merker, W1.durchlaeufe = ldpc_fest), cnt_verl,
      cnt_komb, am UE NG_HARQ je Änderung, Pakete Typ 10, Sätze, ue_dlctrl, sr_*; dazu je Block die Folge der
      Prüfsummen (erst nach 2 bzw. 3 Sendungen richtig) in RTL und Modell.
      Mutanten (MUT_NAMEN, aus den Listen C4/C6 des Teils ctl: rv, neu, Platz an der BS, neu ohne g und Platz im Satz am
      UE): jede muss einen Prüfpunkt C8 scheitern lassen (je ein Bau und beide Szenarien).
Entscheidungen (Prüfstand): Platz der Blöcke und Folge frei gewählt; die Messwerte W2–W4 sind wie im Teil ctl fest aus
der Auftragsnummer abgeleitet (Mess); der Decoder läuft mit MAXIT = 20 (ng_rx_ctl-Parameter wie in ng_rx_chain.v).
Laufzeit (gemessen 2026-11-28, make dec in der Slice): 54 s Wanduhr für alles – Suche der Blöcke rund 9 s, Bau 5 s
(-j 4), je Simulation rund 1 s (0,85 bis 0,97 Mio. Takte), dazu 5 Mutanten mit je einem Bau.
"""
import os
import subprocess

import numpy as np

import run_sw_rx as r
import ctl_teil as c

import ldpc_fest as lf                 # noqa: E402  (ng/sim, über run_sw_rx im Pfad)
import ldpc_vektoren as lv             # noqa: E402
import schlitz_fest as sfm             # noqa: E402

rfx = r.rfr                            # ng/sim/rahmen_fest_rx.py
FOLGE = (0, 2, 3, 1)                   # rv je RV-Index (ng_sw_rx.v f_rv, C2-Naht §0 Nr. 3)
MAXTAKTE = 40000000
NUTZER = 0x25                          # BS: Nutzer 37 → W5.kennung 37, W0.userid 5


# ---------------------------------------------------------------------------------------------------- Blöcke
def block_bytes(stufe, rng):
    """Nutzbytes eines Blocks: k/8 − 2 Zufallsbytes und CRC16 (wie ng_rxq_pack prüft)"""
    ln = rfx.LEN[stufe]
    b = [int(v) for v in rng.integers(0, 256, ln - 2)]
    cr = r.fx_crc.crc16(b)
    return b + [cr >> 8, cr & 255]


def suche(stufe, n, start):
    """Block der Stufe, dessen Sendungen rv 0, 2, 3 (Rauschkanal ldpc_vektoren._kanal, ldpc_fest.FEST) im Modell erst nach
    genau n Sendungen richtig dekodiert werden → dict(es, bytes, q = {rv: Softwerte (E,)}, versuche)"""
    kd = sfm.kode(stufe)
    es = lv.LEITER_1PROZENT[stufe] - 4.0
    folge = FOLGE[:3]
    for versuch in range(80):
        rng = np.random.default_rng([start, stufe, n, versuch])
        B = 32
        byt = [block_bytes(stufe, rng) for _ in range(B)]
        bits = lf.bytes_zu_bits(np.array(byt, dtype=np.uint8), kd.k)
        cw = kd.kodiere(bits)
        qs = [lv._kanal(kd, cw, rv, es, rng) for rv in FOLGE]
        puf = kd.neuer_puffer(B, lf.FEST)
        erst = np.zeros(B, dtype=int)
        for m, rv in enumerate(folge):
            kd.addiere(puf, qs[m], rv, lf.FEST)
            dec, _, _, _ = kd.dekodiere(kd.start(puf, lf.FEST), kd.maske(folge[:m + 1]), lf.FEST)
            ok = (dec == bits).all(axis=1)                  # Nutzbytes richtig (dann stimmt die Prüfsumme), Merker egal
            erst[(erst == 0) & ok] = m + 1
        hit = np.nonzero(erst == n)[0]
        if hit.size:
            b = int(hit[0])
            return dict(es=es, bytes=byt[b], q={rv: qs[i][b].astype(np.int64) for i, rv in enumerate(FOLGE)},
                        versuche=versuch + 1, stufe=stufe, n=n)
        mittel = np.where(erst == 0, 4, erst).mean()
        es += 0.25 if mittel > n else -0.25
    raise RuntimeError("Stufe %d: kein Block mit Erfolg nach %d Sendungen" % (stufe, n))


def bloecke():
    """Die Blöcke beider Szenarien (deterministisch)"""
    return {"s2n1": suche(2, 1, 2611), "s2n2": suche(2, 2, 2611), "s2n3": suche(2, 3, 2611),
            "s9n2": suche(9, 2, 2611), "s9n3": suche(9, 3, 2611)}


# ---------------------------------------------------------------------------------------------------- Szenario BS
def szenario_dec_bs(bl):
    """BS, harq_en = 1: rv, neu, Platz aus RX_DESC; Dekodierung im Modell über rahmen_fest_rx._Harq"""
    S = c.Szenario("dec_bs")
    S.info = []
    S.set(1, 0)
    S.set(2, 1)
    S.set(0, 1)
    S.set(17, 1)
    B = c.BsBau(S, 1)
    H = rfx._Harq()
    # (Name, Block, RV-Index, neu, Platz)
    folge = [("X", "s2n2", 0, 1, 6), ("Y", "s2n3", 0, 1, 1), ("P", "s9n2", 0, 1, 3),
             ("X", "s2n2", 1, 0, 6), ("Y", "s2n3", 1, 0, 1), ("P", "s9n2", 1, 0, 3),
             ("Y", "s2n3", 2, 0, 1),
             ("Q", "s2n1", 0, 1, 6),                       # neuer Block auf dem Platz von X
             ("Z", "s9n3", 1, 0, 4),                       # neu = 0 auf unbenutztem Platz: Decoder beginnt leer
             ("Z", "s9n3", 2, 0, 4),
             ("W", "s2n2", 1, 0, 3)]                       # neu = 0 nach Stufenwechsel (Platz 3 trug Stufe 9)
    for i, (name, kb, rvi, neu, platz) in enumerate(folge):
        blk = bl[kb]
        stufe, rv = blk["stufe"], FOLGE[rvi]
        slot, sf, frame = i % 4, (i // 4) % 8, 0x5100 + i
        e = c.rxd(stufe, rv, NUTZER, neu, platz)
        liste = [0xF000] * 4
        liste[slot] = e
        B.rxd(sf & 1, liste)
        j = B.ev(slot, sf, 6000 + 1000 * i, frame, dt=300)
        J = S.jobs[j]
        M = c.Mess(j)
        S.mess(j, 0, M.dth, M.tau, M.pg, M.pu, dt=50)
        S.c(5, 30, j)
        q = blk["q"][rv]
        snd = H.annahme(platz, neu)
        S.kb += int(neu == 0)
        d, its, merker, frisch = H.dekodiere(platz, stufe, q, rv, neu)
        S.dj.append((stufe, rv, neu, platz, 20))
        S.sbk.append(q)
        w5 = rfx.w5_wort(NUTZER, 0, neu, snd, platz, 0)
        S.pkt.append(rfx.a7_paket(4, NUTZER & 15, stufe, frame, sf, slot, rv, w5, crc_ok=rfx.crc_ok16(d), merker=merker,
                                  its=its, dtheta=M.dth, tau8=M.tau, e_hi=M.e, pg=M.pg, pu=M.pu, nutz=d))
        S.info.append(dict(block=name, stufe=stufe, platz=platz, rv=rv, neu=neu, snd=snd, its=its, merker=merker,
                           crc=int(rfx.crc_ok16(d)), frisch=int(frisch), richtig=int(d == blk["bytes"])))
        assert J["rv"] == rv and J["stufe"] == stufe
    S.c(2, 400000, 99, 0)                                  # letzter Auftrag dekodiert und gepackt
    return S


# ---------------------------------------------------------------------------------------------------- Szenario UE
class UeDec(c.UeBau):
    """UE mit harq_en = 1 am echten Decoder: Sätze und Merker nach rahmen_fest_rx (steuer_saetze, _Harq)"""
    def __init__(self, S, ek, F):
        super().__init__(S, ek, F, 1)

    def hq(self):
        v = self.H.st()
        if v != self.S.hq_letzt:
            self.S.hq.append(v)
            self.S.hq_letzt = v

    def clr(self):
        self.S.c(10, 20)
        self.H.clr()
        self.hq()

    def steuer(self, j, worte, sf, maske, k_slot=0):
        satz = super().steuer(j, worte, sf, maske, k_slot)
        w = c.satz_wort(self.rsatz[sf], 1)
        assert w == self.S.fertig[-1][1], "Sätze: rahmen_fest_rx.steuer_saetze ≠ ctl_teil.saetze"
        self.S.fertig[-1] = (sf, w)
        return satz

    def bank_dec(self, j, bl, name):
        S = self.S
        J = S.jobs[j]
        x = J["rsatz"]
        M = c.Mess(j)
        typ = 0 if x["art"] == 1 else 1
        p = x["platz"]
        neu = self.H.neu_ue(x["art"], p)
        S.mess(j, 0, M.dth, M.tau, M.pg, M.pu, dt=40)
        S.c(5, 30, j)
        snd = self.H.annahme(p, neu, x["art"])
        self.hq()
        S.kb += int(neu == 0)
        q = bl["q"][x["rv"]]
        d, its, merker, frisch = self.H.dekodiere(p, x["stufe"], q, x["rv"], neu)
        S.dj.append((x["stufe"], x["rv"], neu, p, 20))
        S.sbk.append(q)
        w5 = rfx.w5_wort(x["kennung"], x["prozess"], neu, snd, p, 0)
        S.pkt.append(rfx.a7_paket(typ, 0, x["stufe"], self.F, J["sf"], J["slot"], x["rv"], w5, crc_ok=rfx.crc_ok16(d),
                                  merker=merker, its=its, dtheta=M.dth, tau8=M.tau, e_hi=M.e, pg=M.pg, pu=M.pu, nutz=d))
        S.info.append(dict(block=name, stufe=x["stufe"], platz=p, rv=x["rv"], neu=neu, snd=snd, its=its, merker=merker,
                           crc=int(rfx.crc_ok16(d)), frisch=int(frisch), richtig=int(d == bl["bytes"])))


def szenario_dec_ue(bl):
    S = c.Szenario("dec_ue")
    S.info = []
    S.set(1, 1)
    S.set(2, 1)
    S.set(0, 1)
    S.set(10, c.DTH)
    S.set(3, 0)
    S.set(17, 1)
    S.set(6, c.EK2 | (1 << 16) | (1 << 17))
    U = UeDec(S, c.EK2, 0x0456)
    U.clr()                                                 # nach der Anmeldung: NG_HARQ.clr (C2-Naht §9)
    E2 = c.EK2

    def unterrahmen(sf, n, worte, plan):
        """plan: [(Schlitz, Name, Block)]; der erste Eintrag hält bis sw_fertig"""
        j = U.form1(sf, n, 7, dt=500)
        satz = U.steuer(j, worte, sf, 7)
        for i, (k, name, kb) in enumerate(plan):
            jd = U.daten(k, sf, n + 136 + 15 * 68 * k, satz[k], dt=300 if i == 0 else 200)
            if i == 0:
                S.c(2, 9000, 99, 0)
            U.bank_dec(jd, bl[kb], name)
        S.c(2, 3000, 99, 0)

    # a: Prozesse 2 (A) und 3 (B) neu, Stufe 9, RV-Index 0
    unterrahmen(3, 10000, [(c.nz(0, 0b0011, 9, 2, 0b0011, 0, 0), E2), None, None], [(0, "A", "s9n2"), (1, "B", "s9n3")])
    # b: beide wiederholt (NDI gleich), RV-Index 1 → rv 2: A trägt nach zwei Sendungen, B noch nicht
    unterrahmen(5, 40000, [(c.nz(0, 0b0011, 9, 2, 0b0011, 1, 0), E2), None, None], [(0, "A", "s9n2"), (1, "B", "s9n3")])
    # c: Prozess 2 neuer Block C (NDI umgeschaltet, Stufe 2, rv 0) in SE0; B dritte Sendung (RV-Index 2 → rv 3) in SE1
    unterrahmen(7, 70000, [(c.nz(0, 0b0001, 2, 2, 0b0000, 0, 0), E2), (c.nz(0, 0b0010, 9, 3, 0b0010, 2, 0), E2), None],
                [(0, "C", "s2n2"), (1, "B", "s9n3")])
    # d: C wiederholt (NDI gleich, rv 2); Prozess 6 neuer Block Q (D2, Stufe 2) in SE1
    unterrahmen(0, 100000, [(c.nz(0, 0b0001, 2, 2, 0b0000, 1, 0), E2), (c.nz(0, 0b0100, 2, 6, 0b0100, 0, 0), E2), None],
                [(0, "C", "s2n2"), (2, "Q", "s2n1")])
    S.c(2, 400000, 99, 0)
    return S


# ---------------------------------------------------------------------------------------------------- Lauf
def vergleich(merke, S, d, rc):
    """Prüfpunkte C8 eines Szenarios"""
    nm = S.name
    c.vergleich_c1(merke, S, d, rc, k="C8")
    hq = [v for _, v in d["HQ"]]
    if S.name == "dec_ue":
        merke("C8", "%s: NG_HARQ (gilt, bekannt, ndi) je Änderung = rahmen_fest_rx._Harq" % nm, hq == S.hq,
              "%d Änderungen, Modell %d" % (len(hq), len(S.hq)))
    merke("C8", "%s: Pulse cnt_komb = Dekodieraufträge mit neu 0 (Modell)" % nm, len(d["KB"]) == S.kb,
          "%d, Modell %d" % (len(d["KB"]), S.kb))
    dat = [w for _, w in d["PKT"] if not ((w[0] >> 24) == 0xA7 and ((w[0] >> 20) & 15) == 10)]
    # je Block: Folge der Prüfsummen (W1.crc_ok) und Durchläufe über seine Sendungen, RTL gegen Modell
    bloecke_ = []
    for x in S.info:
        if x["block"] not in bloecke_:
            bloecke_.append(x["block"])
    for b in bloecke_:
        idx = [i for i, x in enumerate(S.info) if x["block"] == b]
        soll = [(S.info[i]["crc"], S.info[i]["its"], S.info[i]["merker"]) for i in idx]
        ist = [((dat[i][1] >> 8) & 1, dat[i][1] & 63, (dat[i][1] >> 6) & 1) if i < len(dat) else None for i in idx]
        x0 = S.info[idx[0]]
        richtig = [S.info[i]["richtig"] for i in idx]
        merke("C8", "%s: Block %s (Stufe %d, Platz %s, rv %s): Prüfsumme, Durchläufe, Merker je Sendung = ldpc_fest"
              % (nm, b, x0["stufe"], "/".join(str(S.info[i]["platz"]) for i in idx),
                 ",".join(str(S.info[i]["rv"]) for i in idx)),
              ist == soll, "RTL %s, Modell %s; Nutzbytes richtig nach Sendung %s" % (
                  ist, soll, (richtig.index(1) + 1) if 1 in richtig else "nie"))
    return dat


def zeilen_info(S, d):
    """Tabellenzeilen je Dekodierauftrag (für ergebnis.txt)"""
    aus = []
    tj = [t for t, _ in d["DJ"]]
    for i, x in enumerate(S.info):
        dauer = (d["DE"][i] - tj[i] + 1) if i < len(d["DE"]) and i < len(tj) else None
        aus.append("%s %-2s Stufe %2d Platz %d rv %d neu %d sendungen %d frisch %d | Modell: crc %d its %2d merker %d "
                   "richtig %d | Decoder: %s Takte (Annahme → letztes Byte)"
                   % (S.name, x["block"], x["stufe"], x["platz"], x["rv"], x["neu"], x["snd"], x["frisch"], x["crc"],
                      x["its"], x["merker"], x["richtig"], dauer))
    return aus


def lauf(merke, lauf_, B, LOG):
    """Teil dec → dict(laeufe, zeit, info)"""
    import time
    erg = dict(laeufe={}, zeit=[], info=[])
    inc = os.path.join(B, "inc")                            # C3: leer – der Bau mit den Quellen von C3 hat keine Weiche
    t0 = time.time()
    try:
        bl = bloecke()
        ok_b = True
        txt = ", ".join("%s: Es/N0 %.2f dB (%d Versuche)" % (k, v["es"], v["versuche"]) for k, v in sorted(bl.items()))
    except RuntimeError as e:
        ok_b, txt = False, str(e)
    merke("C8", "Blöcke aus ldpc_fest gesucht (richtig erst nach 1/2/3 Sendungen rv 0, 2, 3)", ok_b,
          "%s; %.0f s" % (txt, time.time() - t0))
    if not ok_b:
        return erg
    mdir = os.path.join(B, "obj_ctl_dec")
    exe, rc, sek = c.bau(mdir, os.path.join(LOG, "bau_ctl_dec.log"), False, inc, dec=True)
    merke("C8", "Bau tb_rx_ctl mit dem echten ng_ldpc_dec (H = %d) und ng_ldpc_rom (`define ECHT_DEC)" % c.LDPC_H,
          exe is not None, "rc=%d, %.0f s" % (rc, sek))
    if exe:
        for S in (szenario_dec_bs(bl), szenario_dec_ue(bl)):
            od = os.path.join(B, "ctl_" + S.name)
            rc_, sek_, d = c.fahre(exe, S, od, extra=("+sbk={ORDNER}/sbk.hex", "+maxtakte=%d" % MAXTAKTE))
            erg["laeufe"]["ctl_" + S.name] = "%s, %d Aufträge, %d Dekodieraufträge, %d Pakete, %.1f s" % (
                d["ENDE"], len(d["SJ"]), len(d["DJ"]), len(d["PKT"]), sek_)
            vergleich(merke, S, d, rc_)
            erg["info"] += zeilen_info(S, d)
            try:
                os.remove(os.path.join(od, "sbk.hex"))      # Eingabe neu erzeugbar (rund 100 kB je Auftrag)
            except OSError:
                pass
    subprocess.run(["rm", "-rf", mdir])
    if exe:
        mutanten(merke, B, LOG, inc, bl)
    return erg


# ---------------------------------------------------------------------------------------------------- Mutanten (C8)
# Mutanten aus den Listen des Teils ctl (C4/C6), deren Wirkung am echten Decoder sichtbar wird (falsche rv, kein
# Kombinieren, falscher Pufferplatz): jede muss einen Prüfpunkt von C8 scheitern lassen
MUT_NAMEN = ("bs_rv_null", "bs_neu_fest", "bs_platz_null", "neu_ohne_gilt", "satz_platz_null")


def mutanten(merke, B, LOG, inc, bl):
    alle = {m[0]: m for m in c.MUTANTEN + c.MUTANTEN_C2}
    dateien = ("ng_rx_ctl.v", "ng_rxq_pack.v", "ng_sw_rx.v")
    for name in MUT_NAMEN:
        _, datei, alt, neu = alle[name]
        txt = open(os.path.join(r.RTL, datei)).read()
        if txt.count(alt) != 1:
            merke("C8", "Mutante %s: Anker eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        md = os.path.join(B, "mutdec", name)
        os.makedirs(md, exist_ok=True)
        for dn in dateien:
            q = open(os.path.join(r.RTL, dn)).read()
            open(os.path.join(md, dn), "w").write(q.replace(alt, neu) if dn == datei else q)
        exe, rc, _ = c.bau(os.path.join(md, "obj"), os.path.join(md, "bau.log"), False, inc, q=md,
                           sw=os.path.join(md, "ng_sw_rx.v"), dec=True)
        if exe is None:
            merke("C8", "Mutante %s erkannt (Bau scheitert)" % name, True, "rc=%d" % rc)
            continue
        fehl = []
        lok = lambda k, n, ok, w="": fehl.append(n) if not ok else None
        for S in (szenario_dec_bs(bl), szenario_dec_ue(bl)):
            od = os.path.join(md, S.name)
            rc_, _, d = c.fahre(exe, S, od, extra=("+sbk={ORDNER}/sbk.hex", "+maxtakte=%d" % MAXTAKTE))
            vergleich(lok, S, d, rc_)
            for fn in ("cmd.hex", "soft.hex", "dec.hex", "sbk.hex"):       # Eingaben neu erzeugbar
                try:
                    os.remove(os.path.join(od, fn))
                except OSError:
                    pass
        merke("C8", "Mutante %s (%s) am echten Decoder erkannt" % (name, datei), len(fehl) > 0,
              "%d Prüfpunkte scheitern%s" % (len(fehl), (", z. B. " + fehl[0][:70]) if fehl else ""))
        subprocess.run(["rm", "-rf", os.path.join(md, "obj")])


def trocken():
    """Python-Seite ohne Verilator: Blöcke, Szenarien und Sollwerte bauen; je Block erst richtig nach 1/2/3 Sendungen"""
    ok = True

    def melde(gut, text):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", text))
    bl = bloecke()
    for k, v in sorted(bl.items()):
        melde(True, "Block %s: Stufe %d, Es/N0 %.2f dB, %d Versuche" % (k, v["stufe"], v["es"], v["versuche"]))
    for S in (szenario_dec_bs(bl), szenario_dec_ue(bl)):
        dd = S.schreib()
        melde(len(S.cmd) < c.MAXC_TB and len(S.sbk) <= 64 and "sbk.hex" in dd,
              "Szenario %s: %d Befehle, %d Dekodieraufträge, %d Pakete" % (S.name, len(S.cmd), len(S.sbk), len(S.pkt)))
        folge = {}
        for x in S.info:
            folge.setdefault(x["block"], []).append(x["crc"])
        for b, f in folge.items():
            print("       %s Block %s: Prüfsummen je Sendung %s" % (S.name, b, f))
        if S.name == "dec_bs":
            melde(folge["X"] == [0, 1] and folge["Y"] == [0, 0, 1] and folge["P"] == [0, 1] and folge["Q"] == [1],
                  "dec_bs: X nach 2, Y nach 3, P nach 2 Sendungen richtig, Q sofort")
        else:
            melde(folge["A"] == [0, 1] and folge["B"] == [0, 0, 1] and folge["C"] == [0, 1] and folge["Q"] == [1],
                  "dec_ue: A nach 2, B nach 3, C nach 2 Sendungen richtig, Q sofort")
    print("DEC TROCKEN %s" % ("PASS" if ok else "FAIL"))
    return ok
