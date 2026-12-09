#!/usr/bin/env python3
"""m2_system.py – Auswertung der Systemprobe M2 (ng/tb/m2, Läufe sys_*, strecke_*, takorr*): Ergänzung zu run_m2._werte.

Die Läufe selbst prüft run_m2._werte wie alle anderen (jedes RXQ-Paket beider Seiten Wort für Wort = rahmen_fest_rx,
Sendestrom der BS = rahmen_fest, Bytes Ende zu Ende). Hier kommt dazu:

  Rahmen am TAP-Ersatz   Zeilen TAPTX/TAPRX der Mitschrift (m2_glue.c, m2_tap.c): jeder an die MAC übergebene Rahmen muss
                         unverändert und in der Reihenfolge ankommen. Fehlen darf ein Rahmen nur, wenn er am Laufende
                         noch unterwegs ist oder wenn in seine Übertragung ein Schlitz fällt, den der Empfänger wegen des
                         Stufenwechsels der MAC mit einer anderen Stufe dekodiert hat als der Sender gesendet hat.
  Pakete mit falscher    je Paket 0xA6 mit crc_ok = 0: Stufe des Senders (TX_DESC des zugehörigen COMMIT) gegen Stufe
  Prüfsumme              des Empfängers – 'stufe' (ungleich: Stufenwechsel der MAC, das UE schaltet beim Empfang der
                         Nachricht, die BS mit der Quittung), 'leer' (zugewiesen, aber nicht gesendet), 'echt' (gleiche
                         Stufe, gesendet: ein wirklicher Empfangsfehler)
  Strecke                Kanal wie auf der gemessenen Strecke (ng/funk/m1_2026-11-27): Anteil richtig empfangener
                         Schlitze je Richtung, daneben der Offline-Dekoder ng/sim/m1_auswertung.py auf denselben
                         Abtastwerten (ue_rx.bin, bs_rx.bin) und die Zahlen der Funkmessung
"""
import numpy as np

SYM = 68
SF_SMP = 4352
VERZ = 3
QREF_DL = {0: 4, 1: 19, 2: 34, 3: 49}
# Form der periodischen Verstärkung, aus den Aufnahmen s2_a und s10_a (je 40 Aufnahmen, Reihe mit Rest 1,9 % bzw. 3,3 %):
# g = 1 + 0,76 e^{j phi} + 0,21 e^{j(2,44 − phi)} + 0,056 e^{j(−1,73 − 2 phi)}; 5-%-/95-%-Wert der Hüllkurve 0,28
SCHWUND = (0.76, 0.21, 2.44, 0.056, -1.73)
# Offline-Dekoder der Funkmessung (ng/funk/m1_2026-11-27/ergebnis.txt:15-21): (Stufe, Hz) -> (richtig, Schlitze)
FUNK = {(2, 90): (259, 259), (7, 90): (191, 259), (10, 90): (158, 254), (10, 30): (522, 522), (14, 30): (199, 257),
        (0, 30): (261, 261)}


def _snr_db(w4):
    pg, pu = (w4 >> 16) & 0xFFFF, w4 & 0xFFFF
    if pu == 0:
        return None
    return 10.0 * np.log10(max((pg - pu) / (2.0 * pu), 1e-3))


def _s16(v):
    return v - 65536 if v & 0x8000 else v


def _s32(v):
    return v - (1 << 32) if v & (1 << 31) else v


def paketliste(c):
    """je Instanz die gelesenen Pakete 0xA6 (nur die mit dem Modell gepaarten): Liste dict(takt, n0, slot, typ, stufe,
    crc, its, snr, hz, tau8, K, tx_stufe, klasse). tx_stufe = Stufe, mit der die Gegenseite den Schlitz gesendet hat
    (None: nicht gesendet); klasse nur bei crc = 0."""
    info, rb, cps = c["info"], c["regs_bs"], c["cps"]
    cpsf = 390.5 if cps == 390 else float(cps)
    D = 17 + VERZ
    ws0 = [z for z in c["M"].get("W", []) if z[1] == "0" and int(z[8]) > 0]
    c0 = float(np.median([z[0] - cpsf * int(z[8]) for z in ws0])) if ws0 else 0.0
    aus = {}
    for inst in (1, 0):
        k = c["kenn"][(inst, 0xA6)]
        lst = []
        for i, j in k["paare"]:
            p = k["soll"][j]
            w = p["worte"]
            e = dict(takt=k["ist"][i][0], n0=p["n0"], slot=p["slot"], typ=(w[0] >> 20) & 15, stufe=(w[0] >> 12) & 15,
                     crc=(w[1] >> 8) & 1, its=w[1] & 31, snr=_snr_db(w[4]), hz=_s32(w[2]) * 256000.0 / 4294967296.0,
                     tau8=_s16(w[3] >> 16))
            if inst == 1:
                K = int(round((p["n0"] - D - SYM * QREF_DL[p["slot"]]) / float(SF_SMP)))
                d = info["desc"].get(K, {}).get(p["slot"])
                e["K"] = K
                e["tx_stufe"] = d[1] if (d and d[0] and d[1] < 15) else None
            else:
                K = (p["n0"] - rb["rx0"]) // SF_SMP
                t_b = c0 + cpsf * p["n0"]
                kand = [u for u in info["ul"] if u["slot"] == p["slot"] and u["par"] == K % 2 and 0 < t_b - u["takt"] < 90 * SYM * cpsf]
                e["K"] = K
                e["tx_stufe"] = kand[-1]["stufe"] if kand else None
            if not e["crc"]:
                e["klasse"] = "leer" if e["tx_stufe"] is None else ("stufe" if e["tx_stufe"] != e["stufe"] else "echt")
            lst.append(e)
        aus[inst] = lst
    return aus


def tap_konto(M, pk, t_ende):
    """Rahmen am TAP-Ersatz je Richtung (0 DL: BS -> UE, 1 UL): dict(tx, rx, falsch, ordnung, fremd, unterwegs, wechsel,
    offen, laengen). wechsel = fehlende Rahmen, in deren Übertragungszeit ein Paket der Klasse 'stufe' liegt; offen =
    fehlende Rahmen ohne Erklärung (Liste der Nummern)."""
    aus = {}
    for r, snd, emp in ((0, "0", "1"), (1, "1", "0")):
        tx = [(z[0], int(z[2]), int(z[3])) for z in M.get("TAPTX", []) if z[1] == snd]
        rx_alle = [z for z in M.get("TAPRX", []) if z[1] == emp]
        rx = [(z[0], int(z[2]), int(z[3]), z[4] == "1") for z in rx_alle if z[2] != "-"]
        t_tx = {s: (t, ln) for t, s, ln in tx}
        falsch = sum(1 for x in rx if not x[3] or x[1] not in t_tx or t_tx[x[1]][1] != x[2] or x[0] <= t_tx[x[1]][0])
        ordnung = all(a[1] < b[1] for a, b in zip(rx[:-1], rx[1:]))
        da = {x[1]: x[0] for x in rx}
        letzter = max(da) if da else -1
        fehl = [s for _, s, _ in tx if s not in da]
        unterwegs = [s for s in fehl if s > letzter]
        mitte = [s for s in fehl if s < letzter]
        stoer = sorted(e["takt"] for e in pk[1 if r == 0 else 0] if not e["crc"] and e.get("klasse") == "stufe")
        angekommen = sorted(da)
        wechsel, offen = [], []
        gruppe = []
        for s in mitte + [None]:
            if gruppe and (s is None or s != gruppe[-1] + 1):
                t0 = t_tx[gruppe[0]][0]
                nach = [x for x in angekommen if x > gruppe[-1]]
                t1 = da[nach[0]] if nach else t_ende
                (wechsel if any(t0 < t <= t1 for t in stoer) else offen).extend(gruppe)
                gruppe = []
            if s is not None:
                gruppe.append(s)
        ln = [x[2] for x in rx]
        aus[r] = dict(tx=len(tx), rx=len(rx), falsch=falsch, ordnung=ordnung, fremd=len(rx_alle) - len(rx),
                      unterwegs=len(unterwegs), wechsel=len(wechsel), offen=offen, laengen=(min(ln), max(ln)) if ln else None,
                      bytes=sum(ln), lang=sum(1 for x in ln if x >= 1400), t_unterwegs=[t_tx[s][0] for s in unterwegs])
    return aus


def klassen(pk):
    aus = {}
    for inst, wer in ((1, "UE"), (0, "BS")):
        z = {"stufe": 0, "leer": 0, "echt": 0}
        for e in pk[inst]:
            if not e["crc"]:
                z[e["klasse"]] += 1
        aus[wer] = z
    return aus


def _je_stufe(lst, typ):
    d = {}
    for e in lst:
        if e["typ"] == typ:
            x = d.setdefault(e["stufe"], [0, 0])
            x[0] += 1
            x[1] += e["crc"]
    return d


def _plan_takt(M, wer, akt, a0=None):
    return [z[0] for z in M.get("PLAN", []) if z[2] == wer and z[3] == akt and (a0 is None or z[4] == a0)]


def werte(L, merke, Z, c):
    """Prüfpunkte der Systemprobe; c = Zwischenergebnisse von run_m2._werte"""
    fall = L.get("fall", "")
    if fall not in ("s", "sd", "k", "sk", "t", "tk"):
        return
    M, S = c["M"], c["S"]
    pk = paketliste(c)
    kl = klassen(pk)
    Z["klassen"] = kl
    t_ende = Z.get("takte", 1 << 62)
    assoc = [z for z in M.get("UEASSOC", []) if z[2] == "1"]
    hand = M.get("HANDASSOC", [])
    reg = c["reg"]
    Z["cnt"] = dict(ue=(reg.get((1, 0x100)), reg.get((1, 0x104))), bs=(reg.get((0, 0x100)), reg.get((0, 0x104))))
    Z["swvorgabe"] = " ".join(M.get("SWVORGABE", [[0, "-"]])[0][1:])
    Z["statusng"] = [" ".join(z[1:]) for z in M.get("STATUSNG", [])]
    Z["ngzeile"] = [" ".join(z[1:]) for z in M.get("NGZEILE", [])]
    dl = _je_stufe(pk[1], 0)
    ul = _je_stufe(pk[0], 4)
    bc = _je_stufe(pk[1], 1)
    Z["dl_stufen"] = {str(k): v for k, v in sorted(dl.items())}
    Z["ul_stufen"] = {str(k): v for k, v in sorted(ul.items())}
    # ---------------------------------------------------------------- Anmeldung ohne Handeingriff
    if fall in ("s", "sd", "sk"):
        ra = [z for z in M.get("PKT", []) if z[1] == "0" and z[2] == "0" and z[3] == "6" and z[5] == "1"]
        bc_vor = [e for e in pk[1] if e["typ"] == 1 and e["crc"] and assoc and e["takt"] <= assoc[0][0]]
        ta = int(assoc[0][4]) if assoc else -1
        Z["anmeldung"] = dict(k=assoc[0][1] if assoc else None, nutzer=assoc[0][3] if assoc else None, ta=ta, ra=len(ra),
                              bc_vor=len(bc_vor))
        merke("K5", "(1) echter Ablauf: das UE synchronisiert, sendet RA, die BS antwortet in einem Broadcast-Schlitz "
              "(bc_stufe), das UE dekodiert die Antwort im FPGA und ist angemeldet – ohne Handeingriff", not hand and
              len(assoc) >= 1 and len(ra) >= 1 and len(bc_vor) >= 1 and c["ueu"].get("assoc") == "1" and
              (fall == "sk" or (len(assoc) == 1 and ta == 2 * VERZ)),
              "RA-Pakete an der BS %d, Broadcast-Pakete (Typ 1, Prüfsumme richtig) bis zur Anmeldung %d, angemeldet in "
              "Unterrahmen %s als Nutzer %s, Zeitvorhalt %d (doppelte Streckenlaufzeit %d), Anmeldungen %d" % (
                  len(ra), len(bc_vor), assoc[0][1] if assoc else "-", assoc[0][3] if assoc else "-", ta, 2 * VERZ, len(assoc)))
    # ---------------------------------------------------------------- Rahmen am TAP-Ersatz, Klassen der Fehlpakete
    tap = tap_konto(M, pk, t_ende)
    Z["tap"] = {("dl" if r == 0 else "ul"): {k: v for k, v in t.items() if k != "t_unterwegs"} for r, t in tap.items()}
    if fall in ("s", "sd"):
        for r, name, inst in ((0, "DL (BS -> UE)", 1), (1, "UL (UE -> BS)", 0)):
            t = tap[r]
            spaet = max(t["t_unterwegs"], default=0)
            # am Laufende unterwegs dürfen nur Rahmen der letzten 8 Unterrahmen sein (Dauerlauf: keiner, der Verkehr
            # endet vorher)
            ok = t["tx"] >= L.get("tap_min", 20) and t["falsch"] == 0 and t["ordnung"] and not t["offen"] and (
                t["unterwegs"] == 0 if fall == "sd" else all(x > t_ende - 8 * SF_SMP * c["cps"] for x in t["t_unterwegs"]))
            if fall == "sd":
                ok = ok and t["lang"] >= 8 and t["rx"] >= 50
            merke("K5", "(1) %s: jeder an die MAC übergebene Rahmen kommt am TAP-Ersatz der Gegenseite unverändert und in "
                  "der Reihenfolge an%s" % (name, " – nach dem Stufenwechsel am Anfang jeder, auch die Rahmen von MTU-Größe (1514 Byte); am "
                                           "Laufende ist keiner mehr unterwegs" if fall == "sd"
                                           else "; es fehlen nur Rahmen, in deren Übertragung der Stufenwechsel der MAC fiel, "
                                           "und die am Laufende noch unterwegs sind"), ok,
                  "übergeben %d, abgeliefert %d (alle Byte für Byte gleich: %s, Reihenfolge: %s), Längen %s Byte, davon ≥ 1400 "
                  "Byte %d, Summe %d Byte; verloren im Stufenwechsel %d, am Laufende unterwegs %d, ohne Erklärung %d %s" % (
                      t["tx"], t["rx"], "ja" if t["falsch"] == 0 else "NEIN (%d)" % t["falsch"], "ja" if t["ordnung"] else
                      "NEIN", t["laengen"], t["lang"], t["bytes"], t["wechsel"], t["unterwegs"], len(t["offen"]), t["offen"][:6]))
        for inst, wer in ((1, "UE"), (0, "BS")):
            ng = pk[inst]
            n_ok = sum(e["crc"] for e in ng)
            merke("K5", "(1) %s: CNT_CRC_OK_DATA zählt; ein Paket mit falscher Prüfsumme gibt es nur, wo Sender und "
                  "Empfänger während des Stufenwechsels der MAC verschiedene Stufen hatten – kein wirklicher "
                  "Empfangsfehler (ohne Störung)" % wer, n_ok >= 20 and kl[wer]["echt"] == 0 and kl[wer]["leer"] == 0 and
                  (Z["cnt"]["ue" if inst else "bs"][0] or 0) >= n_ok - 1,
                  "CNT_CRC_OK_DATA %s, CNT_CRC_BAD_DATA %s; Pakete richtig %d, falsch %d: davon Stufe ungleich %d, nicht "
                  "gesendet %d, bei gleicher Stufe %d" % (Z["cnt"]["ue" if inst else "bs"][0], Z["cnt"]["ue" if inst else "bs"][1],
                                                          n_ok, len(ng) - n_ok, kl[wer]["stufe"], kl[wer]["leer"], kl[wer]["echt"]))
    if fall == "s":
        soll = L["stufen"]
        merke("K5", "(1) DL: Nutzdaten in jeder der Stufen %s (Stufenwechsel durch die Anfrage des UE wie hnap_pl -m, "
              "MAC-Nachricht, Quittung): je Stufe mindestens 3 Pakete mit richtiger Prüfsumme" % (list(soll),),
              all(dl.get(s, [0, 0])[1] >= 3 for s in soll), "je Stufe gelesen/richtig: %s" % " ".join(
                  "%d:%d/%d" % (s, dl.get(s, [0, 0])[0], dl.get(s, [0, 0])[1]) for s in soll))
        merke("K5", "(1) UL: ebenso an der BS (Anfrage wie hnap_pl -u)", all(ul.get(s, [0, 0])[1] >= 3 for s in soll),
              "je Stufe gelesen/richtig: %s" % " ".join("%d:%d/%d" % (s, ul.get(s, [0, 0])[0], ul.get(s, [0, 0])[1]) for s in soll))
        # Rahmen je Stufe: ein abgelieferter Rahmen zählt für die Stufe des letzten richtigen Pakets davor am Empfänger
        je = {0: {}, 1: {}}
        for r, emp, typ in ((0, 1, 0), (1, 0, 4)):
            gut = sorted((e["takt"], e["stufe"]) for e in pk[emp] if e["crc"] and e["typ"] == typ)
            for z in M.get("TAPRX", []):
                if z[1] != str(emp) or z[2] == "-" or z[4] != "1":
                    continue
                vor = [g for g in gut if g[0] <= z[0]]
                if vor:
                    je[r][vor[-1][1]] = je[r].get(vor[-1][1], 0) + 1
        Z["rahmen_je_stufe"] = {"dl": {str(k): v for k, v in sorted(je[0].items())}, "ul": {str(k): v for k, v in sorted(je[1].items())}}
        merke("K5", "(1) in jeder dieser Stufen kommen in beiden Richtungen Rahmen unverändert am TAP-Ersatz an (mindestens 2 "
              "je Stufe und Richtung)", all(je[0].get(s, 0) >= 2 and je[1].get(s, 0) >= 2 for s in soll),
              "Rahmen je Stufe DL %s, UL %s" % (" ".join("%d:%d" % (s, je[0].get(s, 0)) for s in soll),
                                               " ".join("%d:%d" % (s, je[1].get(s, 0)) for s in soll)))
    if fall == "sd":
        st = L["stufe"]
        # Dauer: Unterrahmen vom ersten bis zum letzten richtigen Paket der Stufe, je Richtung
        def spanne(lst, typ):
            n0 = [e["n0"] for e in lst if e["typ"] == typ and e["stufe"] == st and e["crc"]]
            return (max(n0) - min(n0)) / float(SF_SMP) if n0 else 0.0
        sp = (spanne(pk[1], 0), spanne(pk[0], 4))
        Z["dauer"] = dict(stufe=st, sf_dl=sp[0], sf_ul=sp[1], dl=dl.get(st, [0, 0]), ul=ul.get(st, [0, 0]))
        # nach dem Einschwingen (Stufe st auf beiden Seiten) kein einziges Paket mit falscher Prüfsumme mehr
        erst = {inst: min([e["takt"] for e in pk[inst] if e["stufe"] == st and e["crc"] and e["typ"] in (0, 4)], default=0) for inst in (0, 1)}
        spaet_bad = {inst: sum(1 for e in pk[inst] if not e["crc"] and e["takt"] > erst[inst] + 8 * SF_SMP * c["cps"]) for inst in (0, 1)}
        merke("K5", "(1) Dauerlauf: mindestens 20 Rahmen (160 Unterrahmen) Nutzdaten in Stufe %d in beiden Richtungen; "
              "nach dem Stufenwechsel kein Paket mit falscher Prüfsumme (CNT_CRC_BAD_DATA steht)" % st,
              sp[0] >= 160 and sp[1] >= 160 and spaet_bad[0] == 0 and spaet_bad[1] == 0,
              "Stufe %d: DL %d/%d Pakete richtig über %.1f Unterrahmen, UL %d/%d über %.1f; Pakete mit falscher Prüfsumme "
              "später als 8 Unterrahmen nach dem ersten richtigen Paket der Stufe: UE %d, BS %d" % (
                  st, dl.get(st, [0, 0])[1], dl.get(st, [0, 0])[0], sp[0], ul.get(st, [0, 0])[1], ul.get(st, [0, 0])[0], sp[1],
                  spaet_bad[1], spaet_bad[0]))
    # ---------------------------------------------------------------- Ausgaben der Software (Statistik, Status)
    if fall in ("s", "sd"):
        plsum = {int(z[1]): {f.split("=")[0]: f.split("=")[1] for f in z[2:] if "=" in f} for z in M.get("PLNGSUM", [])}
        ok = True
        text = []
        for inst, wer in ((1, "UE"), (0, "BS")):
            ng = [e for e in pk[inst]]
            alle = c["kenn"][(inst, 0xA6)]["ist"]
            ps = plsum.get(inst, {})
            # Vergleich mit den gelesenen Paketen (nicht nur den gepaarten): Zahl der SNR-Werte = Zahl der Pakete
            snr = [e["snr"] for e in ng if e["snr"] is not None]
            hz = [e["hz"] for e in ng]
            # SNR-Werte gibt es nur für Pakete mit PU > 0 (ohne Rauschen kann die Mantisse der ungeraden Träger 0 sein)
            gl = (abs(int(ps.get("snr_n", -1)) - len(snr)) <= 1 and abs(len(alle) - len(ng)) <= 1 and len(ng) > 0 and
                  abs(float(ps.get("snr_sum", 0)) / max(1, int(ps.get("snr_n", 1))) - float(np.mean(snr))) < 0.2 and
                  abs(float(ps.get("cfo_sum", 0)) / max(1, len(alle)) - float(np.mean(hz))) < 2.0 and
                  int(ps.get("tau_min", 99)) == min(e["tau8"] for e in ng) and int(ps.get("tau_max", 99)) == max(e["tau8"] for e in ng))
            ok = ok and gl
            text.append("%s: SNR Mittel %.1f dB (Software %.1f), Ablage Mittel %+.1f Hz (Software %+.1f), tau8 %d … %d" % (
                wer, float(np.mean(snr)) if snr else 0, float(ps.get("snr_sum", 0)) / max(1, int(ps.get("snr_n", 1))),
                float(np.mean(hz)) if hz else 0, float(ps.get("cfo_sum", 0)) / max(1, len(alle)),
                int(ps.get("tau_min", 0)), int(ps.get("tau_max", 0))))
        st_ok = len(Z["statusng"]) == 4 and all("NG-" in x for x in Z["statusng"]) and len(Z["ngzeile"]) == 2
        merke("K5", "(2) Software: Statistik der Pakete 0xA6 (pl_stats_ng: Störabstand aus W4, Ablage aus W2, Zeitlage aus "
              "W3) = Werte aus den Paketworten; Zwischenzeile von hnap_pl und hnapctl status (hnap_status_ng) liefern "
              "ihre Zeilen", ok and st_ok, "; ".join(text) + " | " + " | ".join(Z["ngzeile"][:1] + Z["statusng"][:2]))
        vg = Z["swvorgabe"]
        merke("K5", "(2) Software-Vorgaben ohne Schalter (pl_cfg_default): PTT lead 68 / tail 34, RX_OFFSET_SMP = "
              "UL_OFFSET_SMP = 35 (Gerät); der Prüfstand im Kernbetrieb setzt 17 und beide Werte an beiden Rollen",
              "ptt=00022044" in vg and "rx_off=35" in vg and "ul_off=35" in vg and reg.get((1, 0x078)) == 0x22044 and
              reg.get((0, 0x078)) == 0x22044, "%s; PTT-Register UE %05x BS %05x" % (vg, reg.get((1, 0x078), 0), reg.get((0, 0x078), 0)))
    # ---------------------------------------------------------------- Zeitvorhalt mit --ta-korr und NG_N0_KORR_BS
    if fall == "t":
        tau_b = [e["tau8"] for e in pk[0] if e["typ"] == 4]
        n_ok = sum(e["crc"] for e in pk[0] if e["typ"] == 4)
        ulc = Z.get("ulctrl_ra", (0, 0))
        soll = L["tau_soll"] if L.get("tau_soll") is not None else -8 * L["n0k_bs"]
        Z["takorr"] = dict(tau=(min(tau_b), max(tau_b)) if tau_b else None, ok=n_ok, n=len(tau_b), ulctrl=ulc[0])
        je = {}
        for e in pk[0]:
            if e["typ"] == 4:
                x = je.setdefault(e["stufe"], [0, 0])
                x[0] += 1
                x[1] += e["crc"]
        Z["takorr"]["je_stufe"] = {str(k): v for k, v in sorted(je.items())}
        g14 = je.get(14, [0, 0])
        g10 = je.get(10, [0, 0])
        gut = L.get("gut14", True)
        Z["takorr"]["gut14"] = gut
        merke("K5", "Zeitlage des UL: Fenster der BS um %+d Abtastwerte verschoben (NG_N0_KORR_BS = %d; wie ein UE, das "
              "%d Abtastwert(e) %s sendet): Zeitlage im Paket (W3) = %+d/8; Pakete der Stufen 2 und 10 richtig, Stufe 14 %s; "
              "ULCTRL unberührt" % (L["n0k_bs"], L["n0k_bs"], abs(L["n0k_bs"]), "früher" if L["n0k_bs"] > 0 else "später", soll,
                                    "richtig" if gut else "FALSCH (Befund: das Fenster reicht in den Übergang W1 am "
                                    "Symbolanfang – die Reserve für ein zu spätes Signal ist 1 Abtastwert)"),
              len(tau_b) >= 16 and min(tau_b) == soll and max(tau_b) == soll and ulc[0] >= 2 and g10[0] >= 6 and g10[0] == g10[1]
              and g14[0] >= 6 and (g14[1] == g14[0] if gut else g14[1] == 0),
              "UL-Pakete %d, richtig %d, tau8 %s … %s, je Stufe gelesen/richtig %s, ULCTRL %d" % (
                  len(tau_b), n_ok, min(tau_b) if tau_b else "-", max(tau_b) if tau_b else "-",
                  " ".join("%d:%d/%d" % (k, v[0], v[1]) for k, v in sorted(je.items())), ulc[0]))
    if fall == "tk":
        ulc_bad = [z for z in M.get("PKT", []) if z[1] == "0" and z[2] == "0" and z[3] == "5" and z[5] == "0"]
        ulc_ok = [z for z in M.get("PKT", []) if z[1] == "0" and z[2] == "0" and z[3] == "5" and z[5] == "1"]
        Z["takorr"] = dict(ulctrl_falsch=len(ulc_bad), ulctrl_richtig=len(ulc_ok), ul=len(pk[0]))
        merke("K5", "Befund --ta-korr -2 im Prüfstand (Strecke ohne Laufzeitfehler): sendet das UE nach der Anmeldung 2 "
              "Abtastwerte später als beim RA-Burst, dekodiert der alte ULCTRL-Empfang der BS nicht mehr (Prüfsumme "
              "falsch) – ohne ULCTRL keine UL-Zuteilung, kein NG-Schlitz im UL; der DL läuft weiter",
              len(ulc_bad) >= 2 and len(ulc_ok) == 0 and len(pk[0]) == 0 and sum(e["crc"] for e in pk[1]) >= 40,
              "ULCTRL an der BS richtig %d, falsch %d; UL-Pakete 0xA6 %d; DL-Pakete am UE richtig %d" % (
                  len(ulc_ok), len(ulc_bad), len(pk[0]), sum(e["crc"] for e in pk[1])))
    # ---------------------------------------------------------------- Kanal wie auf der Strecke
    if fall in ("k", "sk"):
        strecke(L, merke, Z, c, pk, tap)


def strecke(L, merke, Z, c, pk, tap):
    import m1_auswertung as ma
    M, cps, info, rb = c["M"], c["cps"], c["info"], c["regs_bs"]
    st, hz = L["stufe"], L["hz"]
    cpsf = float(cps)
    # Messfenster: ab dem Einschalten des Schwunds (bzw. beim echten Ablauf ab der Anmeldung), auf der Zeitachse t_abs
    ws0 = [z for z in M.get("W", []) if z[1] == "0" and int(z[8]) > 0]
    c0 = float(np.median([z[0] - cpsf * int(z[8]) for z in ws0])) if ws0 else 0.0
    t_schw = [z[0] for z in M.get("SCHWUND", [])]
    t_von = max(t_schw) if t_schw else 0
    if L.get("fall") == "sk":
        ass = [z[0] for z in M.get("UEASSOC", []) if z[2] == "1"]
        t_von = ass[0] if ass else (1 << 62)
    n_von = int((t_von - c0) / cpsf) + 2 * SYM
    D = 17 + VERZ
    erg = {}
    for inst, wer, typ, strom in ((1, "dl", 0, (c["ui"], c["uq"])), (0, "ul", 4, (c["bi"], c["bq"]))):
        n_bis = len(strom[0]) - 2 * SF_SMP                      # die letzten Schlitze sind am Laufende noch nicht gelesen
        emp = [e for e in pk[inst] if e["typ"] == typ and e["stufe"] == st and n_von <= e["n0"] < n_bis]
        # gesendete Schlitze der Stufe im Fenster (auf der Zeitachse des Empfängers)
        if inst == 1:
            ges = []
            for K, dsc in info["desc"].items():
                for s, v in dsc.items():
                    n0 = (K * 64 + QREF_DL[s]) * SYM + D
                    zu = rb["zuw"].get(K, [0] * 10)[s]
                    if v[0] and v[1] == st and zu not in (0, 1) and n_von <= n0 < n_bis:
                        ges.append(n0)
        else:
            ges = []
            for u in info["ul"]:
                n_b = (u["takt"] - c0) / cpsf                    # Scheduler-Lauf des UE; der Schlitz liegt 20 … 90 Symbole danach
                if u["stufe"] == st and n_von <= n_b + 20 * SYM and n_b + 90 * SYM < n_bis:
                    ges.append(n_b)
        n_ok = sum(e["crc"] for e in emp)
        # Offline-Dekoder des Funkversuchs M1 auf denselben Abtastwerten (ohne Vorwissen, Lage aus der eigenen Suche)
        i, q = strom
        zeilen, summe = ma.werte([(wer, np.asarray(i[n_von:n_bis]), np.asarray(q[n_von:n_bis]))], st, mit_muster=False,
                                 aus=lambda *_a: None)
        off = {z["lage"] + n_von: z for z in zeilen}
        beide = nur_rtl = nur_off = keiner = ohne = 0
        for e in emp:
            z = next((off[e["n0"] + d] for d in (0, -1, 1, -2, 2) if e["n0"] + d in off), None)
            if z is None:
                ohne += 1
                continue
            if e["crc"] and z["crc"]:
                beide += 1
            elif e["crc"]:
                nur_rtl += 1
            elif z["crc"]:
                nur_off += 1
            else:
                keiner += 1
        snr = [e["snr"] for e in emp if e["snr"] is not None]
        erg[wer] = dict(gesendet=len(ges), empfangen=len(emp), richtig=n_ok, off_gefunden=len(emp) - ohne,
                        off_richtig=beide + nur_off, beide=beide, nur_rtl=nur_rtl, nur_off=nur_off, keiner=keiner,
                        its=float(np.mean([e["its"] for e in emp])) if emp else 0.0,
                        snr=float(np.mean(snr)) if snr else 0.0, snr_bereich=(float(min(snr)), float(max(snr))) if snr else None,
                        hz=(float(min(e["hz"] for e in emp)), float(max(e["hz"] for e in emp))) if emp else None,
                        tau=(min(e["tau8"] for e in emp), max(e["tau8"] for e in emp)) if emp else None,
                        lage=sorted(set(int(e["n0"] - ((e["K"] * 64 + QREF_DL[e["slot"]]) * SYM + D)) for e in emp)) if inst == 1 else None)
    # alte Steuerkanäle im Fenster
    dlc = [z for z in M.get("PKT", []) if z[1] == "1" and z[2] == "0" and z[3] == "3" and z[0] >= t_von]
    sy = [z for z in M.get("PKT", []) if z[1] == "1" and z[2] == "0" and z[3] == "2" and z[0] >= t_von]
    erg["dlctrl"] = (sum(1 for z in dlc if z[5] == "1"), len(dlc))
    erg["syncinfo"] = (sum(1 for z in sy if z[5] == "1"), len(sy))
    erg["sync"] = (int(c["S"][1]["sync_gain"]), int(c["S"][1]["sync_loss"]))
    erg["funk"] = FUNK.get((st, hz))
    erg["tap"] = {("dl" if r == 0 else "ul"): (t["tx"], t["rx"], t["falsch"]) for r, t in tap.items()}
    Z["strecke"] = dict(stufe=st, hz=hz, **erg)
    for wer, name in (("dl", "DL am UE"), ("ul", "UL an der BS")):
        e = erg[wer]
        # "deutlich schlechter": mehr als 5 Prozentpunkte unter dem Offline-Dekoder auf denselben Schlitzen
        grenze = e["off_richtig"] - max(3, int(round(0.05 * e["off_gefunden"])))
        rtl_gem = e["beide"] + e["nur_rtl"]
        merke("K5", "(3) Strecke %d Hz, Stufe %d, %s: RTL-Empfänger nicht deutlich schlechter als der Offline-Dekoder "
              "(ng/sim/m1_auswertung.py) auf denselben Abtastwerten" % (hz, st, name),
              e["empfangen"] >= L.get("min_schlitze", 30) and rtl_gem >= grenze,
              "gesendet %d, als Paket 0xA6 empfangen %d, richtig %d (%.1f %%); der Offline-Dekoder findet %d dieser Schlitze "
              "und dekodiert %d richtig (beide %d, nur RTL %d, nur offline %d, keiner %d); SNR aus W4 im Mittel %.1f dB, "
              "Durchläufe %.1f, Ablage %s Hz, tau8 %s%s" % (
                  e["gesendet"], e["empfangen"], e["richtig"], 100.0 * e["richtig"] / max(1, e["empfangen"]), e["off_gefunden"],
                  e["off_richtig"], e["beide"], e["nur_rtl"], e["nur_off"], e["keiner"], e["snr"], e["its"],
                  "%.0f … %.0f" % e["hz"] if e["hz"] else "-", e["tau"],
                  ("; Funkmessung offline %d von %d" % erg["funk"]) if (erg["funk"] and wer == "dl") else ""))
    if L.get("fall") == "sk":
        t = tap
        rf = [z for z in M.get("RUECKFALL", []) if z[1] == "1"]
        n_rf = int(rf[0][2]) if rf else -1
        Z["strecke"]["rueckfall"] = n_rf
        # Rahmen: verlangt wird, dass Verkehr durchkommt; ein verändert abgelieferter Rahmen wird gezählt und genannt
        # (die MAC setzt nach vier in Folge verlorenen Rahmen Teilstücke verschiedener Rahmen zusammen, Folgenummer 2 bit)
        # am Laufende (letzte 16 Unterrahmen) läuft die Stufe in beiden Richtungen: nichts hängt
        n_spaet = len(c["ui"]) - 16 * SF_SMP
        sp_dl = [e for e in pk[1] if e["typ"] == 0 and e["stufe"] == st and e["n0"] >= n_spaet]
        sp_ul = [e for e in pk[0] if e["typ"] == 4 and e["stufe"] == st and e["n0"] >= n_spaet]
        # Verlauf je Rahmen (8 Unterrahmen): Pakete der Stufe richtig/gelesen
        verl = {}
        for inst, typ, wer in ((1, 0, "DL"), (0, 4, "UL")):
            for e in pk[inst]:
                if e["typ"] == typ:
                    x = verl.setdefault((e["n0"] // (8 * SF_SMP), wer, e["stufe"]), [0, 0])
                    x[0] += e["crc"]
                    x[1] += 1
        Z["strecke"]["verlauf"] = " ".join("R%d %s St%d %d/%d;" % (k[0], k[1], k[2], v[0], v[1]) for k, v in sorted(verl.items()))
        merke("K5", "(3) echter Ablauf auf dem Streckenkanal (%d Hz, Schwund und Rauschen von Anfang an): Anmeldung über "
              "die MAC, Stufenanfrage auf Stufe %d für beide Richtungen (wie hnap_pl -m/-u, wiederholt); geht die Quittung "
              "des DL-Wechsels verloren, löst die Rückfallregel der Software die Blockade – am Laufende laufen beide "
              "Richtungen in Stufe %d, Rahmen kommen am TAP-Ersatz an" % (hz, st, st),
              sum(e["crc"] for e in sp_dl) >= 6 and sum(e["crc"] for e in sp_ul) >= 4 and t[0]["rx"] >= 10 and t[1]["rx"] >= 5,
              "letzte 16 Unterrahmen: DL Stufe %d %d/%d richtig, UL %d/%d; Rahmen DL übergeben/abgeliefert %d/%d, UL %d/%d, "
              "davon verändert abgeliefert %d/%d; DLCTRL richtig %d von %d, Sync-Gewinn/-Verlust %s; Rückfallregel der "
              "DL-Stufe %d-mal ausgelöst; Verlauf je Rahmen (richtig/gelesen): %s"
              % (st, sum(e["crc"] for e in sp_dl), len(sp_dl), sum(e["crc"] for e in sp_ul), len(sp_ul), t[0]["tx"], t[0]["rx"],
                 t[1]["tx"], t[1]["rx"], t[0]["falsch"], t[1]["falsch"], erg["dlctrl"][0], erg["dlctrl"][1], erg["sync"], n_rf,
                 Z["strecke"]["verlauf"]))


def system_text(KZ, sysnamen):
    """Textzeilen der Systemprobe für ergebnis.txt"""
    T = ["Systemprobe M2 – echter Ablauf (Anmeldung über die MAC, Rahmen am TAP-Ersatz, Stufenwechsel durch die Anfrage des UE):",
         "  Lauf        angemeldet  Zeitvorhalt  Pakete 0xA6 je Stufe gelesen/richtig (DL am UE | UL an der BS)"]
    for n in sysnamen:
        Z = KZ.get(n, {})
        a = Z.get("anmeldung")
        if not a:
            continue
        T.append("  %-11s K = %-6s  %-11s  DL %s | UL %s" % (
            n, a.get("k"), a.get("ta"), " ".join("%s:%d/%d" % (k, v[0], v[1]) for k, v in Z.get("dl_stufen", {}).items()),
            " ".join("%s:%d/%d" % (k, v[0], v[1]) for k, v in Z.get("ul_stufen", {}).items())))
    T += ["  Rahmen am TAP-Ersatz: übergeben / unverändert abgeliefert / im Stufenwechsel verloren / am Laufende unterwegs / "
          "verändert / ohne Erklärung; Längen; Pakete mit falscher Prüfsumme nach Ursache (Stufe ungleich / nicht gesendet / "
          "gleiche Stufe)"]
    for n in sysnamen:
        Z = KZ.get(n, {})
        t = Z.get("tap")
        if not t or (t["dl"]["tx"] == 0 and t["ul"]["tx"] == 0):
            continue
        for r in ("dl", "ul"):
            x = t[r]
            kl = Z.get("klassen", {}).get("UE" if r == "dl" else "BS", {})
            T.append("  %-11s %s  %4d / %4d / %3d / %3d / %d / %d; %s Byte, ≥ 1400 Byte: %d; falsch %s / %s / %s%s" % (
                n, r.upper(), x["tx"], x["rx"] - x["falsch"], x["wechsel"], x["unterwegs"], x["falsch"], len(x["offen"]),
                x["laengen"], x["lang"], kl.get("stufe"), kl.get("leer"), kl.get("echt"),
                ("; Rahmen je Stufe %s" % Z["rahmen_je_stufe"][r]) if Z.get("rahmen_je_stufe") else ""))
    d = KZ.get("sys_dauer", {}).get("dauer")
    if d:
        T.append("  Dauerlauf sys_dauer, Stufe %d: DL %d von %d Paketen richtig über %.1f Unterrahmen, UL %d von %d über %.1f "
                 "Unterrahmen (20 Rahmen = 160)" % (d["stufe"], d["dl"][1], d["dl"][0], d["sf_dl"], d["ul"][1], d["ul"][0], d["sf_ul"]))
    T += ["", "Zeitlage des UL an der BS (Fenster um NG_N0_KORR_BS verschoben; tau8 in 1/8 Abtastwert, positiv = Signal zu spät):"]
    for n in ("zeit_p2", "zeit_m1", "zeit_m2", "takorr"):
        z = KZ.get(n, {}).get("takorr")
        if z:
            T.append("  %-9s %s" % (n, z))
    Z = KZ.get("sys_dauer", {})
    if Z.get("ngzeile"):
        T += ["", "Ausgaben der Software im Lauf sys_dauer (so am Gerät: Zwischenzeile von hnap_pl, hnapctl status):"]
        T += ["  " + x for x in Z.get("ngzeile", []) + Z.get("statusng", [])]
        T.append("  Vorgaben pl_cfg_default: %s; CNT_CRC_OK_DATA/CNT_CRC_BAD_DATA UE %s, BS %s" % (
            Z.get("swvorgabe"), Z.get("cnt", {}).get("ue"), Z.get("cnt", {}).get("bs")))
    return T


def tabelle(KZ, namen):
    """Textzeilen der Streckentabelle für ergebnis.txt"""
    T = ["Kanal wie auf der gemessenen Strecke (ng/funk/m1_2026-11-27): Es/N0 26 dB bezogen auf die mittlere Leistung (SNR aus W4 "
         "im Mittel ≈ 25 dB), Pegel −19,6 dB (Effektivwert 859),",
         "Ablage ±22 Hz, g(t) = 1 + 0,76·e^{jφ} + 0,21·e^{j(2,44−φ)} + 0,056·e^{j(−1,73−2φ)}, φ = 2π·f·t (Form aus den Aufnahmen "
         "s2_a und s10_a; 5-%-/95-%-Wert der Hüllkurve 0,28).",
         "Je Richtung: als Paket 0xA6 empfangen / richtig (Anteil) | Offline-Dekoder auf denselben Schlitzen richtig | SNR W4 "
         "Mittel | Durchläufe; rechts die Funkmessung (offline).",
         "  Lauf          f/Hz Stufe   DL empf.  richtig   Anteil  offline   SNR    Its    UL empf.  richtig   Anteil  offline   SNR    Its   "
         "DLCTRL     Funkmessung offline"]
    for n in namen:
        s = KZ.get(n, {}).get("strecke")
        if not s:
            continue
        d, u = s["dl"], s["ul"]
        T.append("  %-13s %3d  %3d     %6d  %7d  %6.1f %%  %6d  %5.1f  %5.1f    %6d  %7d  %6.1f %%  %6d  %5.1f  %5.1f   %4d/%-4d  %s" % (
            n, s["hz"], s["stufe"], d["empfangen"], d["richtig"], 100.0 * d["richtig"] / max(1, d["empfangen"]), d["off_richtig"],
            d["snr"], d["its"], u["empfangen"], u["richtig"], 100.0 * u["richtig"] / max(1, u["empfangen"]), u["off_richtig"],
            u["snr"], u["its"], s["dlctrl"][0], s["dlctrl"][1],
            ("%d von %d (%.1f %%)" % (s["funk"][0], s["funk"][1], 100.0 * s["funk"][0] / s["funk"][1])) if s.get("funk") else "-"))
    return T
