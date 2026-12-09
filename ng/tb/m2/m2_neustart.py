#!/usr/bin/env python3
"""m2_neustart.py – Läufe des Prüfstands M2 zu den Befunden des Funkversuchs M2 (ng/funk/m2_2026-11-28/ergebnis.txt)

  neu_ue, neu_bs        (Befund 1) Software einer Seite mitten im Betrieb beenden und neu starten, der Kern läuft weiter
                        (Aktion neustart, m2_glue.c): danach wieder Synchronisation, Anmeldung und Datenverkehr in beiden
                        Richtungen. Startfolge mit Teil-Reset (fpga_ng/sw/pl_common.c, cfg.rst_beim_start = 1).
  neu_ue_alt, neu_bs_alt dasselbe mit der Startfolge bis M2 (rst_alt = 1, ohne Teil-Reset): der Befund muss sich zeigen
                        (UE: kein Sync, keine Anmeldung; BS: kein NG-Paket im UL).
  rf_a … rf_d           (Befund 2) Stufenanfrage wie hnap_pl -m/-u vor der Anmeldung, Rückfallregel der DL-Stufe:
                        a ohne Schonfrist, b mit Schonfrist; c/d dasselbe mit verlorener Quittung (Aktion ackverlust).
Auswertung nur aus der Mitschrift (keine Modelle: die Modelle kennen keinen Neustart der Software); Pakete 0xA6 und 0xA5,
Rahmen am TAP-Ersatz, Zeilen der Software (SWSTART/SWSTOP, UEASSOC, UEDL, RUECKFALL, PLERR, TAUWARN).
Sättigung des Senders (Befund 5): saettigung() rechnet den Sendestrom der BS mit ng/sim/rahmen_fest.py und den
Ratenwandler x8 bitgenau (fpga_ng/tb/ap30/ap30_fir.py) nach – Spitzenwerte, begrenzte Werte je Sekunde, Fehler der
Begrenzung gegen den unbegrenzten Strom.
"""
import json
import os
import sys

sys.dont_write_bytecode = True
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
WURZEL = os.path.abspath(os.path.join(NG, ".."))
SF_SMP = 4352
SF_S = SF_SMP / 256000.0                           # 17 ms je Unterrahmen
IDX_VON_STUFE = [1, 2, 0] + list(range(3, 15))     # fpga_ng/sw/pl_tbs.c
OHNE = ["0 0 B verkehr 0 60", "0 0 U verkehr 0 60"]


# ---------------------------------------------------------------------------------------------------- Ablaufpläne
def plan_neu_ue():
    """UE-Software bei (26, 30) beenden, 20 ms Pause, neu starten. Rahmen am TAP-Ersatz in beiden Richtungen ab K = 14.
    Ohne Teil-Reset wartet der Empfang des UE auf das Fensterende mit der alten Abtastnummer (≈ 26,5 Unterrahmen):
    bis zum Laufende bei K = 50 kommt er nicht frei."""
    return OHNE + ["14 12 B tap 1 18 120", "14 12 U tap 1 18 120", "26 30 U neustart 20000"]


def plan_neu_bs():
    """BS-Software bei (56, 10) beenden (Empfangszeit (55, 40): mitten im UL-Schlitz 2, den die MAC bei reichlich
    UL-Verkehr außer in Unterrahmen 0 und 2 zuweist), 20 ms Pause, neu starten. Das UE findet die neu gestartete BS (neue
    Rahmenlage), erkennt nach 24 DLCTRL ohne Zuweisung die verlorene Anmeldung (fpga_ng/sw/phy_pl_ue.c) und meldet sich
    mit RA neu an. Ohne Teil-Reset wartet ng_rx_slot der BS auf das Fenster des angefangenen Schlitzes (≈ 55,6
    Unterrahmen alte Abtastnummer): bis zum Laufende bei K = 110 kommt kein NG-Paket im UL.
    Last im UL: je Unterrahmen 3 nummerierte Rahmen zu 300 … 400 Byte (mehr als Stufe 2 mit 4 × 60 Byte trägt), damit
    die MAC jeden UL-Schlitz zuweist; nach der neuen Anmeldung kommen die Rahmen aus der Warteschlange des UE an."""
    return ["10 20 B verkehr 1 60", "14 12 B tap 1 18 120", "14 12 U tap 3 300 400", "56 10 B neustart 20000"]


def plan_rf(stufe, ackverlust=0):
    """Stufenanfrage vor der Anmeldung wie hnap_pl beim Start (die Wiederholung alle 16 Rahmen liegt hinter dem
    Laufende). Bis K = 48 kein Verkehr - wie am Gerät direkt nach der Anmeldung: das UE hat keine UL-Datenschlitze, jede
    Quittung muss durch den ULCTRL-Schlitz (einer je Rahmen). Ab K = 48 alle 2 Unterrahmen ein Rahmen je Richtung, um
    den Endzustand zu sehen.
    ohne Verlust: DL und UL angefragt (hnap_pl -m ST -u ST; die BS wiederholt ul_mcs_info je Unterrahmen bis zur
    Quittung, das UE quittiert jede Wiederholung - die DL-Quittung wartet dahinter).
    ackverlust > 0: nur DL angefragt (hnap_pl -m ST), beim Wechsel der DL-Stufe des UE den UL so viele Unterrahmen stumm
    schalten - die eine Quittung (erster ULCTRL nach dem Wechsel) geht verloren: der echte Fall der Rückfallregel."""
    i = IDX_VON_STUFE[stufe]
    p = OHNE + (["0 1 U reqmcs dl %d" % i, "0 2 U ackverlust %d" % ackverlust] if ackverlust else
                ["0 1 U reqmcs ul %d" % i, "0 1 U reqmcs dl %d" % i])
    return p + ["48 12 B tap 1 18 60 2", "48 12 U tap 1 18 60 2"]


RF_STUFE = 7
RF_SCHONFRIST = 8                                   # Unterrahmen (DLCTRL) – Kandidat, geprüft in rf_b/rf_d
# UL stumm ab dem DL-Wechsel des UE: 12 Unterrahmen reichten nicht - das UE hatte drei dl_mcs_info in einem DL-Paket
# gelesen und schickte drei Quittungen in drei Rahmen (Lauf rf_c im ersten Entwurf, die zweite kam an); 26 Unterrahmen
# decken drei ULCTRL-Schlitze
RF_ACKVERLUST = 26

LAEUFE = [
    dict(name="neu_ue", scen="ul", max_sf=50, hand=0, plan=plan_neu_ue(), fall="n", seite=1, alt=False),
    dict(name="neu_ue_alt", scen="ul", max_sf=50, hand=0, plan=plan_neu_ue(), fall="n", seite=1, alt=True, rst_alt=1),
    dict(name="neu_bs", scen="ul", max_sf=110, hand=0, plan=plan_neu_bs(), fall="n", seite=0, alt=False),
    dict(name="neu_bs_alt", scen="ul", max_sf=110, hand=0, plan=plan_neu_bs(), fall="n", seite=0, alt=True, rst_alt=1),
    dict(name="rf_a", scen="ul", max_sf=70, hand=0, plan=plan_rf(RF_STUFE), fall="r", stufe=RF_STUFE, schonfrist=0,
         verlust=False),
    dict(name="rf_b", scen="ul", max_sf=70, hand=0, plan=plan_rf(RF_STUFE), fall="r", stufe=RF_STUFE,
         schonfrist=RF_SCHONFRIST, verlust=False),
    dict(name="rf_c", scen="ul", max_sf=70, hand=0, plan=plan_rf(RF_STUFE, RF_ACKVERLUST), fall="r", stufe=RF_STUFE,
         schonfrist=0, verlust=True),
    dict(name="rf_d", scen="ul", max_sf=70, hand=0, plan=plan_rf(RF_STUFE, RF_ACKVERLUST), fall="r", stufe=RF_STUFE,
         schonfrist=RF_SCHONFRIST, verlust=True),
]


# ---------------------------------------------------------------------------------------------------- Mitschrift
def kv(felder):
    d = {}
    for t in felder:
        if "=" in t:
            k, v = t.split("=", 1)
            d[k] = v
    return d


def pakete(M, inst):
    """PKT-Zeilen der Instanz -> Liste dict(takt, ng, typ, uid, crc, stufe)"""
    aus = []
    for z in M.get("PKT", []):
        if z[1] != str(inst):
            continue
        w0 = int(z[10], 16)
        aus.append(dict(takt=z[0], ng=int(z[2]), typ=int(z[3]), uid=int(z[4]), crc=int(z[5]),
                        stufe=((w0 >> 12) & 15) if int(z[2]) else None))
    return aus


def tap_rx(M, inst, von):
    """abgelieferte Rahmen am TAP-Ersatz der Instanz ab Takt von: (nummerierte richtig, nummerierte falsch, Rahmen der
    Aktion verkehr ohne Nummer - Inhalt nicht prüfbar)"""
    ok = bad = fremd = 0
    for z in M.get("TAPRX", []):
        if z[1] == str(inst) and z[0] >= von:
            if z[2] == "-":
                fremd += 1
            elif z[4] == "1":
                ok += 1
            else:
                bad += 1
    return ok, bad, fremd


def _erstes(lst, bed, default=None):
    for x in lst:
        if bed(x):
            return x
    return default


# ---------------------------------------------------------------------------------------------------- Auswertung
def werte(L, M, S, merke, Z):
    if L["fall"] == "n":
        werte_neustart(L, M, S, merke, Z)
    elif L["fall"] == "r":
        werte_rf(L, M, S, merke, Z)


def _grund(L, M, S, merke, Z):
    """gemeinsame Prüfpunkte K2: Lauf, Software, Fehlermerker"""
    ende = M.get("END", [[0, "stop=?"]])[0]
    stop = kv(ende[1:]).get("stop", "?")
    Z["takte"] = int(kv(ende[1:]).get("cycles", "0"))
    offen = M.get("PLANOFFEN", []) + M.get("PLANERR", [])
    sw = [(int(z[1]), int(z[3])) for z in M.get("SWSTART", [])]
    merke("K2", "Lauf beendet (stop = ende), Ablaufplan vollständig ausgeführt, jeder Start der Software ohne Fehler",
          stop == "ende" and not offen and sw and all(rc == 0 for _, rc in sw),
          "stop=%s, Takte=%d, Starts %s, offen %d" % (stop, Z["takte"], sw, len(offen)))
    ok = len(S) == 2 and all(int(S[k]["rxq_ovf"]) == 0 and int(S[k]["slverr"]) == 0 for k in S)
    merke("K2", "kein RXQ-Überlauf, kein AXI-Fehler (beide Kerne)", ok,
          "rxq_ovf %s, slverr %s" % ([S[k]["rxq_ovf"] for k in S], [S[k]["slverr"] for k in S]))
    Z["budget"] = {k: (int(S[k]["err7"]), int(S[k]["ng_err_slot"]), int(S[k]["ng_fehl"])) for k in S}
    Z["plerr"] = {int(z[1]): [int(x) for x in z[2:10]] for z in M.get("PLERR", [])}
    return sw


def werte_neustart(L, M, S, merke, Z):
    seite, alt = L["seite"], L["alt"]
    wer = "UE" if seite else "BS"
    sw = _grund(L, M, S, merke, Z)
    stop = [z for z in M.get("SWSTOP", []) if z[1] == str(seite)]
    starts = [s for s in sw if s[0] == seite]
    merke("K2", "%s: Software einmal beendet und neu gestartet (Aktion neustart), die andere Seite läuft durch" % wer,
          len(stop) == 1 and len(starts) == 2 and len([s for s in sw if s[0] != seite]) == 1,
          "SWSTOP %d, Starts dieser Seite %d" % (len(stop), len(starts)))
    if not stop:
        return
    t_r = stop[0][0]
    sv = kv(stop[0][2:])
    pk_ue, pk_bs = pakete(M, 1), pakete(M, 0)
    sg = [z for z in M.get("SYNCGAIN", []) if z[1] == "1" and z[0] > t_r]
    assoc = [z for z in M.get("UEASSOC", []) if z[0] > t_r and z[2] == "1"]
    t_a = assoc[0][0] if assoc else None
    uid = int(assoc[0][3]) if assoc else None
    dl = [p for p in pk_ue if p["ng"] and p["typ"] == 0 and t_a is not None and p["takt"] > t_a]
    ul = [p for p in pk_bs if p["ng"] and p["typ"] == 4 and p["takt"] > t_r + 2 * SF_SMP * 128]
    ra = [p for p in pk_bs if not p["ng"] and p["typ"] == 6 and p["crc"] and p["takt"] > t_r]
    ulc = [p for p in pk_bs if not p["ng"] and p["typ"] == 5 and p["takt"] > t_r]
    tdl = tap_rx(M, 1, t_r)
    tul = tap_rx(M, 0, t_r)
    cs_end = {int(z[1]): int(z[3], 16) for z in M.get("REG", []) if int(z[2], 16) == 0x120}
    # UL-Schlitze, die das UE nach dem Neustart gesendet hat (UESCHEDEND: gültige Bytes des Deskriptors eines Laufs mit COMMIT)
    ul_ges = sum(sum(1 for s in range(4) if (int(z[3], 16) >> (8 * s + 7)) & 1)
                 for z in M.get("UESCHEDEND", []) if z[0] > t_r and z[2] == "1")
    av = Z["plerr"].get(1)
    anm_v = int(kv(M.get("PLERR", [[0, "1"]])[-1][10:]).get("anmeldung_verloren", "0")) if M.get("PLERR") else 0
    for z in M.get("PLERR", []):
        if z[1] == "1":
            anm_v = int(kv(z[10:]).get("anmeldung_verloren", "0"))
    Z["neu"] = dict(seite=wer, alt=alt, k_stop=sv.get("bs_k"), sync_nach=len(sg), assoc=(assoc[0][1] if assoc else None),
                    uid=uid, dl=(len(dl), sum(p["crc"] for p in dl)), ul=(len(ul), sum(p["crc"] for p in ul)),
                    ra=len(ra), ulctrl=(len(ulc), sum(p["crc"] for p in ulc)), tap_dl=tdl, tap_ul=tul,
                    cnt_sync=(int(sv.get("cnt_sync", -1)), cs_end.get(1)), ul_gesendet=ul_ges, anm_verloren=anm_v)
    txt = ("nach dem Neustart: Sync-Gewinn UE %d, Anmeldung in Unterrahmen %s (Zählung der BS) als Nutzer %s, DL 0xA6 am UE %d "
           "(richtig %d), UL 0xA6 an der BS %d (richtig %d), RA %d, ULCTRL %d/%d, TAP DL %d/%d/%d UL %d/%d/%d "
           "(richtig/falsch/ohne Nummer), CNT_SYNC UE beim Ende %s/am Laufende %s, UL-Schlitze gesendet %d, Anmeldung verloren "
           "erkannt %d, budget BS/UE %d/%d" % (
               len(sg), Z["neu"]["assoc"], uid, len(dl), sum(p["crc"] for p in dl), len(ul), sum(p["crc"] for p in ul),
               len(ra), len(ulc), sum(p["crc"] for p in ulc), tdl[0], tdl[1], tdl[2], tul[0], tul[1], tul[2],
               sv.get("cnt_sync"), cs_end.get(1), ul_ges, anm_v, Z["budget"].get(0, (-1,))[0], Z["budget"].get(1, (-1,))[0]))
    if not alt:
        if seite == 1:
            ok = (len(sg) >= 1 and assoc and sum(p["crc"] for p in dl) >= 5 and
                  sum(1 for p in ul if p["crc"] and p["uid"] == uid) >= 5 and tdl[0] >= 3 and tul[0] >= 3 and
                  tdl[1] == 0 and tul[1] == 0 and Z["budget"].get(1, (1,))[0] == 0)
            merke("K5", "(Befund 1) Neustart der UE-Software ohne Hochlauf: das UE synchronisiert wieder, meldet sich neu an "
                  "(neue Nutzernummer, die BS kennt die alte noch) und Daten laufen in beiden Richtungen (Pakete 0xA6 mit "
                  "richtiger Prüfsumme, Rahmen am TAP-Ersatz unverändert)", ok, txt)
        else:
            # UL: nach der neuen Anmeldung meldet das UE seinen Bedarf nur im ULCTRL (einer je Rahmen), die MAC teilt danach
            # zu - in den rund 19 Unterrahmen bis zum Laufende kommen nur wenige ganze Rahmen von 300 … 400 Byte an
            ok = (len(ra) >= 1 and anm_v >= 1 and assoc and sum(p["crc"] for p in ul) >= 5 and
                  sum(p["crc"] for p in dl) >= 5 and tdl[0] >= 3 and tul[0] >= 1 and tdl[1] == 0 and tul[1] == 0
                  and Z["budget"].get(0, (1,))[0] == 0)
            merke("K5", "(Befund 1) Neustart der BS-Software ohne Hochlauf: das UE erkennt die verlorene Anmeldung (24 DLCTRL "
                  "ohne Zuweisung), meldet sich mit RA neu an, NG-Pakete und Rahmen laufen in beiden Richtungen, kein "
                  "budget-Puls an der BS", ok, txt)
    else:
        if seite == 1:
            dl_alle = [p for p in pk_ue if p["ng"] and p["takt"] > t_r + 2 * SF_SMP * 128]
            ok = (len(sg) == 0 and not assoc and not dl_alle and cs_end.get(1) == int(sv.get("cnt_sync", -2)))
            merke("K5", "(Befund 1 nachgestellt, Startfolge bis M2 ohne Teil-Reset) nach dem Neustart der UE-Software steht der "
                  "Empfang des UE: kein Sync-Gewinn, CNT_SYNC zählt nicht weiter, keine Anmeldung, kein Paket 0xA6", ok, txt)
        else:
            ok = assoc and ul_ges >= 5 and len(ul) == 0 and Z["budget"].get(0, (0,))[0] >= 1
            merke("K5", "(Befund 1 nachgestellt, Startfolge bis M2 ohne Teil-Reset) nach dem Neustart der BS-Software meldet sich "
                  "das UE neu an und sendet UL-Schlitze, die BS liefert aber kein Paket 0xA6 mehr (ng_rx_slot wartet auf "
                  "das Fenster mit der alten Abtastnummer) und meldet jeden zugewiesenen UL-Schlitz mit ERR_STATUS.budget", ok, txt)


def werte_rf(L, M, S, merke, Z):
    _grund(L, M, S, merke, Z)
    st = L["stufe"]
    i = IDX_VON_STUFE[st]
    pk_ue = pakete(M, 1)
    uedl = [(z[0], int(z[1]), int(z[2]), int(z[3])) for z in M.get("UEDL", [])]     # (Takt, K, alt, neu)
    sw = _erstes(uedl, lambda x: x[3] == i and x[2] >= 0)
    rf = [z for z in M.get("RUECKFALL", []) if z[1] == "1"]
    n_rf = int(rf[0][2]) if rf else -1
    assoc = [z for z in M.get("UEASSOC", []) if z[2] == "1"]
    ack = M.get("ACKVERLUST", [])
    # BS: Stufe der gesendeten DL-Schlitze aus TX_DESC (W 0x0A0/0x0A4: je Slot {valid, stufe[3:0], rv, 0})
    bs_neu = None
    for z in M.get("W", []):
        if z[1] == "0" and int(z[2], 16) in (0x0A0, 0x0A4):
            v = int(z[3], 16)
            for s in range(4):
                b = (v >> (8 * s)) & 255
                if b & 0x80 and ((b >> 3) & 15) == st:
                    bs_neu = z[0]
                    break
            if bs_neu is not None:
                break
    dl = [p for p in pk_ue if p["ng"] and p["typ"] == 0]
    t_sw = sw[0] if sw else None
    nach = [p for p in dl if t_sw is not None and p["takt"] > t_sw]
    falsch = sum(1 for p in nach if not p["crc"])
    erst_ok = _erstes(nach, lambda p: p["crc"])
    erst_ok_st = _erstes(nach, lambda p: p["crc"] and p["stufe"] == st)
    # Endzustand: die letzten drei DL-Pakete (Verkehr ab K = 48 alle 2 Unterrahmen) richtig, und die Stufe von BS und UE
    letzte = dl[-3:]
    ende_ok = len(letzte) == 3 and all(p["crc"] for p in letzte)
    ende_st = letzte[-1]["stufe"] if letzte else None
    fin = {z[1]: kv(z[2:]) for z in M.get("FINAL", [])}
    bs_dl = fin.get("bs_user2", {}).get("dl_mcs")
    ue_dl = fin.get("ue", {}).get("dl_mcs")
    cyc_sf = SF_SMP * 128.0

    def sf(t):
        return None if (t is None or t_sw is None) else round((t - t_sw) / cyc_sf, 1)
    Z["rf"] = dict(schonfrist=L["schonfrist"], verlust=L["verlust"], n_rf=n_rf, k_assoc=assoc[0][1] if assoc else None,
                   k_wechsel=sw[1] if sw else None, falsch=falsch, bs_sf=sf(bs_neu), erst_ok_sf=sf(erst_ok["takt"] if erst_ok else None),
                   erst_ok_stufe_sf=sf(erst_ok_st["takt"] if erst_ok_st else None), ende_ok=ende_ok, ende_stufe=ende_st,
                   ack=[(z[1], z[3]) for z in ack], uedl=[(x[1], x[2], x[3]) for x in uedl], bs_dl=bs_dl, ue_dl=ue_dl)
    # Quittungen im ULCTRL des UE (UESCHEDEND, Byte 0 = erste Nachricht: 0x88 Quittung dl_mcs_info, 0x8c ul_mcs_info)
    uc = [int(z[4], 16) & 0xFF for z in M.get("UESCHEDEND", []) if (int(z[4], 16) >> 24) & 1]
    Z["rf"]["ulctrl"] = dict(q_dl=sum(1 for b in uc if b == 0x88), q_ul=sum(1 for b in uc if b == 0x8C), n=len(uc))
    txt = ("Anmeldung K=%s, DL-Wechsel des UE auf Stufe %d bei K=%s; BS sendet die Stufe ab %s Unterrahmen danach; danach %d "
           "DL-Pakete mit falscher Prüfsumme; Rückfallregel %d-mal; erstes richtiges DL-Paket %s, erstes richtiges der Stufe %d %s "
           "Unterrahmen nach dem Wechsel; Laufende: DL-Index BS %s / UE %s, Pakete nach dem letzten Wechsel richtig %s (Stufe %s); "
           "Wechsel des UE (K, alt, neu) %s; UL stumm %s; ULCTRL des UE %d, davon Quittung dl_mcs_info %d, ul_mcs_info %d" % (
               Z["rf"]["k_assoc"], st, Z["rf"]["k_wechsel"], Z["rf"]["bs_sf"], falsch, n_rf, Z["rf"]["erst_ok_sf"], st,
               Z["rf"]["erst_ok_stufe_sf"], bs_dl, ue_dl, ende_ok, ende_st, Z["rf"]["uedl"], Z["rf"]["ack"],
               Z["rf"]["ulctrl"]["n"], Z["rf"]["ulctrl"]["q_dl"], Z["rf"]["ulctrl"]["q_ul"]))
    # Prüfpunkte = beobachtetes Verhalten, auf dem die Entscheidung über die Schonfrist beruht (ng/fpga/einbau_m2.md §10)
    if not L["verlust"] and L["schonfrist"] == 0:
        ok = n_rf >= 1 and bs_neu is None and Z["rf"]["ulctrl"]["q_ul"] >= 3
        text = ("(Befund 2 nachgestellt) rf_a: Start mit -m/-u, ohne Verkehr: die DL-Quittung wartet im ULCTRL (eine "
                "Nachricht je Rahmen) hinter den Quittungen der je Unterrahmen wiederholten ul_mcs_info, die BS schaltet den "
                "DL nicht um, die Rückfallregel löst aus")
    elif not L["verlust"]:
        ok = n_rf >= 1 and bs_neu is None
        text = ("(Befund 2) rf_b: mit Schonfrist %d Unterrahmen löst die Regel ebenso aus – die Schonfrist behebt den "
                "Befund nicht (die BS schaltet in diesem Ablauf überhaupt nicht rechtzeitig um)" % L["schonfrist"])
    elif L["schonfrist"] == 0:
        ok = bool(ack) and n_rf >= 1 and bs_dl == str(i) and ue_dl == str(i) and ende_ok
        text = ("(Befund 2, echter Fall) rf_c: alle Quittungen verloren, ohne Schonfrist: die Regel stellt zurück, solange "
                "die BS dl_mcs_info noch wiederholt; das UE liest sie erneut, quittiert, beide enden in Stufe %d" % st)
    else:
        ok = bool(ack) and n_rf >= 1 and bs_dl == "0" and ue_dl == "0" and ende_ok
        text = ("(Befund 2, echter Fall) rf_d: mit Schonfrist %d stellt die Regel erst zurück, als die BS nicht mehr "
                "wiederholt: beide enden in der alten Stufe 2, der Wechsel muss neu angefragt werden (hnap_pl: nach 16 "
                "Rahmen) – die Schonfrist verschlechtert den echten Fall" % L["schonfrist"])
    merke("K5", text, ok, txt)


# ---------------------------------------------------------------------------------------------------- Ergebnistext
def text(KZ):
    T = ["Neustart der Software ohne Hochlauf (Befund 1 des Funkversuchs M2; Läufe neu_*, Kern läuft weiter, 20 ms Pause):",
         "  Lauf        Seite Startfolge          Sync UE  Anmeldung (K, Nutzer)  DL 0xA6 UE  UL 0xA6 BS  RA  TAP DL/UL richtig  "
         "Anm. verloren"]
    for n in ("neu_ue_alt", "neu_ue", "neu_bs_alt", "neu_bs"):
        e = KZ.get(n, {}).get("neu")
        if not e:
            T.append("  %-11s -" % n)
            continue
        T.append("  %-11s %-5s %-19s %7d  %-21s  %4d/%-4d   %4d/%-4d   %2d  %4d / %-4d        %d" % (
            n, e["seite"], "bis M2 (ohne Reset)" if e["alt"] else "mit Teil-Reset", e["sync_nach"],
            "%s, %s" % (e["assoc"], e["uid"]) if e["assoc"] is not None else "keine", e["dl"][1], e["dl"][0], e["ul"][1],
            e["ul"][0], e["ra"], e["tap_dl"][0], e["tap_ul"][0], e["anm_verloren"]))
    T += ["  (Spalten nach dem Neustart; DL/UL richtig/gelesen. Ohne Teil-Reset wartet die Empfangskette auf ein Fensterende mit "
          "der alten Abtastnummer.)", "",
          "Rückfallregel der DL-Stufe und Schonfrist (Befund 2; Stufe %d für DL und UL vor der Anmeldung angefragt, wenig Verkehr):"
          % RF_STUFE,
          "  Lauf  Schonfrist  Quittung  Wechsel K  BS sendet Stufe ab  DL falsch  Rückfall  Laufende DL-Index BS/UE  "
          "ULCTRL: Quitt. DL/UL von"]
    for n in ("rf_a", "rf_b", "rf_c", "rf_d"):
        e = KZ.get(n, {}).get("rf")
        if not e:
            T.append("  %-5s -" % n)
            continue
        u = e.get("ulctrl", {})
        T.append("  %-5s %10d  %-8s  %9s  %18s  %9d  %8d  %10s/%-3s %-9s  %d/%d von %d" % (
            n, e["schonfrist"], "verloren" if e["verlust"] else "da", e["k_wechsel"],
            "-" if e["bs_sf"] is None else "%+.1f UR" % e["bs_sf"], e["falsch"], e["n_rf"], e.get("bs_dl"), e.get("ue_dl"),
            "richtig" if e["ende_ok"] else "falsch", u.get("q_dl", 0), u.get("q_ul", 0), u.get("n", 0)))
    T.append("  (UR = Unterrahmen nach dem DL-Wechsel des UE; DL-Index 0 = Stufe 2, %d = Stufe %d; Quittung dl_mcs_info 0x88, "
             "ul_mcs_info 0x8c im ersten Byte des ULCTRL)" % (IDX_VON_STUFE[RF_STUFE], RF_STUFE))
    s = KZ.get("_saett")
    if s:
        T += [""] + saett_text(s)
    return T


# ---------------------------------------------------------------------------------------------------- Sättigung (Befund 5)
def _rate_tx(xi, xq, coef, shift=14):
    """hnap_rate_tx bitgenau (fpga_ng/rtl/hnap_rate_tx.v Kopf; Sollwertquelle fpga_ng/tb/ap30/ap30_fir.py): Faltung der
    mit 7 Nullen aufgefüllten Folge mit den 129 Koeffizienten, v / 2^shift zur Null gerundet, auf s16 begrenzt.
    -> (yi, yq, sat je Ausgangswert, qi, qq gerundet, aber nicht begrenzt)"""
    out = []
    for x in (xi, xq):
        u = np.zeros(8 * len(x), dtype=np.int64)
        u[::8] = x
        v = np.convolve(u, np.asarray(coef, dtype=np.int64))[:len(u)]
        q = np.where(v < 0, -((-v) >> shift), v >> shift)
        c = np.clip(q, -32768, 32767)
        out.append((c, q != c, q))
    return out[0][0], out[1][0], out[0][1] | out[1][1], out[0][2], out[1][2]


def _selbsttest_rate(coef):
    """_rate_tx gegen ap30_fir.tx_interp (Python-Ganzzahlen, unabhängig formuliert) auf 300 Werten mit Begrenzung"""
    import ap30_fir
    rng = np.random.default_rng(7)
    x = rng.integers(-32768, 32768, 300)
    y = rng.integers(-32768, 32768, 300)
    yi, yq, ys, _, _ = _rate_tx(x, y, coef)
    soll = ap30_fir.tx_interp(coef, [(int(a), int(b)) for a, b in zip(x, y)], [14] * 300)
    return all((int(a), int(b), int(s)) == (t[0], t[1], t[2]) for a, b, s, t in zip(yi, yq, ys, soll)), int(ys.sum())


def saett_lauf(arg):
    """ein Block von Unterrahmen des Sendestroms der BS, DL-Schlitze mit Wahrscheinlichkeit 'last' in Stufe st belegt
    (Zufallsdaten wie iperf3). Zweimal gerechnet: wie der Kern (Begrenzungen auf s16) und mit schlitz_fest.sat als
    Identität (keine Begrenzung im Kern) - die Differenz hinter dem Ratenwandler ist der Fehler aller Begrenzungen."""
    st, n_sf, seed, last = arg[:4]
    art = arg[4] if len(arg) > 4 else "zufall"
    sys.path.insert(0, os.path.join(NG, "sim"))
    sys.path.insert(0, os.path.join(WURZEL, "fpga_ng", "tb", "ap30"))
    import rahmen_fest as rf
    import ap30_fir
    coef = ap30_fir.default_coef()
    rng = np.random.default_rng(seed)
    teil = {}
    for K in range(1, n_sf + 1):
        ns = 3 if K % 8 == 0 else 4
        belegt = [s for s in range(ns) if rng.random() < last]
        teil[K] = dict(commit=True, assign=[2 if s in belegt else 0 for s in range(4)] + [0] * 4 + [2, 0],
                       desc={s: (1, st, 0) for s in belegt},
                       nutz={s: bytes(rf.zufall(st, rng) if art == "zufall" else rf.muster(st, (K * 4 + s) & 0xFFFFFFFF))
                             for s in belegt})
    sz = dict(rolle="bs", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, syncinfo=0x8080, teil=teil)
    r = rf.rahmen(sz, 0, n_sf + 1)
    sat_alt = rf.sf.sat
    rf.sf.sat = lambda x, w: x                       # Kern ohne Begrenzung (nur für den Vergleich)
    try:
        r0 = rf.rahmen(sz, 0, n_sf + 1)
    finally:
        rf.sf.sat = sat_alt
    a = SF_SMP                                       # Unterrahmen 0 sendet nichts (k_start = 1)
    ci, cq, csat = r["aus_i"][a:], r["aus_q"][a:], r["aus_sat"][a:]
    yi, yq, ysat, _, _ = _rate_tx(ci, cq, coef)
    _, _, _, vi, vq = _rate_tx(r0["aus_i"][a:], r0["aus_q"][a:], coef)
    # Fehler aller Begrenzungen (Kern und Ratenwandler) hinter dem Ratenwandler; Rundung ist in beiden gleich
    e2 = ((yi - vi) ** 2 + (yq - vq) ** 2).astype(float)
    s2 = (vi.astype(float) ** 2 + vq.astype(float) ** 2)
    per = 8 * 68
    n_p = len(s2) // per
    e_p = e2[:n_p * per].reshape(n_p, per).sum(1)
    s_p = s2[:n_p * per].reshape(n_p, per).sum(1)
    # Typ der Symbolperiode (Kernstrom: Periode p = Unterrahmen-Symbol), um die Begrenzungen zuzuordnen
    typ = np.array([pp["typ"] for pp in r["perioden"][64:]], dtype=np.int64)[:n_p]
    sat_p = ysat[:n_p * per].reshape(n_p, per).any(1)
    csat_p = csat[:n_p * 68].reshape(n_p, 68).any(1) if len(csat) >= n_p * 68 else np.zeros(n_p, bool)
    rms_ng = float(np.sqrt(np.mean((ci.astype(float) ** 2 + cq.astype(float) ** 2)[np.repeat(np.isin(typ, (12,)), 68)[:len(ci)]])))
    return dict(st=st, n_sf=n_sf, last=last, art=art, n_kern=int(len(ci)), sat_kern=int(csat.sum()),
                sat_vor=int(r["vor_sat"][a:].sum()), n_dac=int(len(yi)),
                sat_dac=int(ysat.sum()), spitze_kern=int(max(np.abs(r0["aus_i"][a:]).max(), np.abs(r0["aus_q"][a:]).max())),
                spitze_dac=float(max(np.abs(vi).max(), np.abs(vq).max())),
                q_kern=[int(np.quantile(np.maximum(np.abs(ci), np.abs(cq)), q)) for q in (0.99, 0.999, 0.9999)],
                e_sum=float(e2.sum()), s_sum=float(s2.sum()), e_max_per=float((e_p / np.maximum(s_p, 1)).max()),
                sat_typ={str(int(t)): int(sat_p[typ == t].sum()) for t in np.unique(typ)},
                csat_typ={str(int(t)): int(csat_p[typ == t].sum()) for t in np.unique(typ)},
                n_typ={str(int(t)): int((typ == t).sum()) for t in np.unique(typ)}, rms_ng=rms_ng,
                n_slots=int(sum(len(t["desc"]) for t in teil.values())))


def saettigung(erg_dir, n_blk=24, n_sf=100, jobs=4):
    """Befund 5: Sendestrom der BS unter Volllast (alle DL-Schlitze belegt) in Stufe 14 und Stufe 2, dazu die Last des
    Dauerlaufs s14_dauer (rund 41 % der Schlitze: 5 785 Pakete in 60 s am UE, ng/funk/m2_2026-11-28/s14_dauer.txt)."""
    import multiprocessing
    sys.path.insert(0, os.path.join(WURZEL, "fpga_ng", "tb", "ap30"))
    import ap30_fir
    st_ok, st_n = _selbsttest_rate(ap30_fir.default_coef())
    args = []
    # Zufallsdaten (iperf3 füllt UDP-Nutzdaten mit Zufall, die MAC füllt Reste mit rand()) und strukturierte Daten
    # (Prüfmuster der Software: Zähler + aufsteigende Bytes, wie ping-Nutzdaten): der NG-Sendeweg verwürfelt nicht
    for st, last, art in ((14, 1.0, "zufall"), (14, 0.41, "zufall"), (2, 1.0, "zufall"), (14, 1.0, "muster")):
        for b in range(n_blk if (st == 14 and last == 1.0 and art == "zufall") else n_blk // 2):
            args.append((st, n_sf, 1000 * st + b + (500 if last < 1 else 0) + (700 if art != "zufall" else 0), last, art))
    with multiprocessing.Pool(jobs) as pool:
        res = pool.map(saett_lauf, args, chunksize=1)
    gruppen = {}
    for r in res:
        g = gruppen.setdefault("%d_%g_%s" % (r["st"], r["last"], r["art"]), dict(st=r["st"], last=r["last"], art=r["art"], n_sf=0, n_kern=0, sat_kern=0,
                                                                    n_dac=0, sat_dac=0, spitze_kern=0, spitze_dac=0.0,
                                                                    e_sum=0.0, s_sum=0.0, e_max_per=0.0, sat_typ={},
                                                                    csat_typ={}, n_typ={}, n_slots=0, q_kern=[], rms_ng=[]))
        g.setdefault("sat_vor", 0)
        for k in ("n_sf", "n_kern", "sat_kern", "sat_vor", "n_dac", "sat_dac", "e_sum", "s_sum", "n_slots"):
            g[k] += r[k]
        g["spitze_kern"] = max(g["spitze_kern"], r["spitze_kern"])
        g["spitze_dac"] = max(g["spitze_dac"], r["spitze_dac"])
        g["e_max_per"] = max(g["e_max_per"], r["e_max_per"])
        g["q_kern"].append(r["q_kern"])
        g["rms_ng"].append(r["rms_ng"])
        for d in ("sat_typ", "csat_typ", "n_typ"):
            for t, v in r[d].items():
                g[d][t] = g[d].get(t, 0) + v
    for g in gruppen.values():
        g["q_kern"] = [int(np.median([q[j] for q in g["q_kern"]])) for j in range(3)]
        g["rms_ng"] = float(np.mean(g["rms_ng"]))
        sek = g["n_sf"] * SF_S
        g["sek"] = sek
        g["sat_kern_s"] = g["sat_kern"] / sek
        g["sat_dac_s"] = g["sat_dac"] / sek
        g["evm_db"] = 10 * np.log10(g["e_sum"] / g["s_sum"]) if g["e_sum"] > 0 else None
        g["evm_max_per_db"] = 10 * np.log10(g["e_max_per"]) if g["e_max_per"] > 0 else None
        # nötige Rücknahme, damit kein Wert des Ratenwandlers begrenzt (größter unbegrenzter Wert gegen 32767)
        g["ruecknahme_db"] = max(0.0, 20 * np.log10(g["spitze_dac"] / 32767.0))
    out = dict(gruppen=gruppen, selbsttest=(bool(st_ok), st_n))
    with open(os.path.join(erg_dir, "_saett.json"), "w") as f:
        json.dump(out, f, default=float)
    return out


TYPNAME = {0: "LEER", 1: "NUR_PILOT", 2: "DATA", 3: "DLCTRL", 4: "S0A", 5: "S0B", 6: "S1", 7: "SYNCINFO", 8: "ULCTRL",
           9: "RA_REQ", 10: "PTT", 11: "NG_REF", 12: "NG_DATA"}


def saett_text(s):
    T = ["Sendersättigung (Befund 5): Sendestrom der BS mit ng/sim/rahmen_fest.py (bitgleich zum Kern, K4), Ratenwandler x8 "
         "bitgenau nach fpga_ng/tb/ap30/ap30_fir.py (shift 14); Nutzdaten zufällig bzw. Prüfmuster (strukturiert):",
         "  Stufe  Last  Daten   Unterrahmen  Kern 256 kS/s: begrenzt (je s)  Spitze  99,9-%-Wert  Ratenwandler 2,048 MS/s: begrenzt (je s)  "
         "unbegrenzte Spitze  Fehler/Signal gesamt, schlechtestes Symbol  Rücknahme für 0",
         "  (Kern = Ausgang des Sendetiefpasses G33, zählt in CNT_TX_SAT je Abtastwert 256 kS/s, ng_tx_top.v:335; Ratenwandler zählt "
         "je Ausgangswert 2,048 MS/s, ng_top.v:346; Zähler ng_axil_regs.v:625; Spitze = größter Betrag von I bzw. Q ohne Begrenzung)"]
    for k, g in sorted(s["gruppen"].items(), key=lambda kv_: (kv_[1].get("art", ""), -kv_[1]["st"], -kv_[1]["last"]), reverse=False):
        T.append("  %5d  %4.0f%%  %-6s %11d  %10d (%6.2f)             %6d  %11d  %10d (%6.2f)                     %8.0f  %s / %s"
                 "        %.2f dB" % (
                     g["st"], 100 * g["last"], g.get("art", "zufall"), g["n_sf"], g["sat_kern"], g["sat_kern_s"], g["spitze_kern"], g["q_kern"][1],
                     g["sat_dac"], g["sat_dac_s"], g["spitze_dac"],
                     "-" if g["evm_db"] is None else "%.1f dB" % g["evm_db"],
                     "-" if g["evm_max_per_db"] is None else "%.1f dB" % g["evm_max_per_db"], g["ruecknahme_db"]))
        T.append("         vor G33 begrenzt (zählt CNT_TX_SAT nicht, ng_txlp.v:176): %d; begrenzte Symbolperioden je Typ "
                 "(Ratenwandler): %s; Kern: %s; NG-Datensymbol Effektivwert %.0f" % (g.get("sat_vor", 0),
            ", ".join("%s %d/%d" % (TYPNAME.get(int(t), t), v, g["n_typ"].get(t, 0)) for t, v in sorted(g["sat_typ"].items()) if v)
            or "keine",
            ", ".join("%s %d" % (TYPNAME.get(int(t), t), v) for t, v in sorted(g["csat_typ"].items()) if v) or "keine",
            g["rms_ng"]))
    return T
