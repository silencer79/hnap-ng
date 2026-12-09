#!/usr/bin/env python3
"""hnap_web.py - Weboberfläche für HNAP-NG auf dem Board (BS oder UE). Nur Python-Standardbibliothek.

Zeigt die Werte des laufenden Programms hnap_ng_mac (SNR, Pegel, Verstärkung, Ablage, Zeitlage, Blöcke, Datenrate),
hält die Einstellungen in /etc/hnap_ng/hnap.conf und schaltet zwischen TETRA und HNAP um (hnap_modus.sh).

Quellen der Werte (das Programm selbst bleibt unverändert, Stand C4p):
  - die Sekundenzeilen "[BS] NG ...", "[BS] C4 ...", "[UE] NG ...", "[UE] C3 ...", "[UE] C4 ...", "[UE] Takt: ...", "[BS|UE] Spitze: ...",
    "[BS|UE] Vorverz: ..." und die Startzeile "[NG BS|UE] Vorverzerrung ein|aus: ..." aus dem Journal der Einheit
    hnap-ng-pl (journalctl -f),
  - die Bytezähler von tap0 (Nutzdatenrate),
  - der Funkbaustein über sysfs (Verstärkung, Sendedämpfung, Breitbandpegel, LO).
Gegenstelle: Jedes Board fragt den Webdienst des anderen über die Funkstrecke ab (tap0, /api/kurz, rund 450 Byte je
Abfrage, eine gehaltene Verbindung) und reicht die Werte an seine eigene Seite weiter. Der Browser spricht nur mit dem
Board, an dem er hängt; die LAN-Adressen spielen dafür keine Rolle. Den Abstand stellt GEGEN_ABFRAGE_S (0 = aus);
antwortet die Gegenstelle langsam (Rand der Reichweite), verlängert er sich von selbst bis auf das Achtfache. Mit jeder
Antwort lernt das Board die LAN-Adresse der Gegenstelle (/etc/hnap_ng/gegenstelle.gelernt) - gebraucht nur für den
Verweis auf deren Seite und um dort HNAP einzuschalten, solange die Funkstrecke noch nicht steht.
Datei /etc/hnap_ng/web.conf (nur von Hand zu ändern): ROLLE=bs|ue, PORT, TX_GRENZE_DB (höchster erlaubter Sendepegel),
GEGENSTELLE (LAN-Adresse des anderen Boards als Anfangswert, darf leer sein), GEGENSTELLE_FUNK (Vorgabe 10.123.0.2 an
der BS, 10.123.0.1 am UE), PASSWORT (leer = Schreibzugriffe ohne Anmeldung).
Vorverzerrung (Stand C4r): die Kalibrierdaten /etc/hnap_ng/kennlinie.txt kommen über POST /api/kennlinie (Seite oder
pa_kalibrieren.sh); daraus rechnet vorverz_tab.py (liegt neben dieser Datei) /etc/hnap_ng/vorverz.tab für den
eingestellten Sendepegel - nach jedem Laden einer Kennlinie und bei jedem Speichern der Einstellungen.
"""
import base64
import collections
import http.client
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time

try:                                                  # C4r: Rechnung der Vorverzerrung; fehlt sie, läuft die Seite ohne
    import vorverz_tab
except ImportError:
    vorverz_tab = None

WEB_KONF = os.environ.get("HNAP_WEB_KONF", "/etc/hnap_ng/web.conf")
EINST = os.environ.get("HNAP_EINST", "/etc/hnap_ng/hnap.conf")
HIER = os.path.dirname(os.path.abspath(__file__))
MODUS_SH = os.path.join(HIER, "hnap_modus.sh")
LAUF = "/run/hnap_ng"
EINHEIT = "hnap-ng-pl"
Z = r"([-+]?\d+(?:\.\d+)?)"

# Einstellungen: Schlüssel -> (Rolle, Art, kleinster, größter, Vorgabe BS, Vorgabe UE, Beschriftung, Hinweis)
SCHEMA = collections.OrderedDict([
    ("TX_DB",        ("beide", "zahl", -89, -10, -25, -25, "Sendepegel TX1 (dB)", "Dämpfungswert des Funkbausteins; die Obergrenze steht fest in web.conf")),
    ("RX_START_DB",  ("beide", "zahl", 0, 73, 22, 40, "Empfangsverstärkung beim Start (dB)", "danach regelt das Programm")),
    ("UL_SNR_SOLL",  ("bs", "zahl", 0, 40, 26, 26, "Soll des UL-SNR (dB)", "die BS regelt die Sendeleistung der UE darauf; 0 = keine Regelung")),
    ("ERSTFEHLER",   ("bs", "zahl", 5, 40, 20, 20, "Ziel der Erstfehlerrate (%)", "äußere Schleife der Stufenwahl")),
    ("RX_GAIN_MAX",  ("bs", "zahl", 0, 73, 34, 34, "Obergrenze der Empfangsverstärkung (dB)", "ab 34 dB volle Empfindlichkeit")),
    ("RX_BREIT",     ("bs", "schalter", 0, 1, 1, 1, "Breitbandpegel werten", "Schutz gegen Fremdsignale neben dem Kanal")),
    ("TAKT",         ("ue", "schalter", 0, 1, 1, 1, "Abtasttakt nachführen", "das UE folgt dem Takt der BS")),
    ("RA_LEISE",     ("ue", "schalter", 0, 1, 0, 0, "Leiser Anmeldebeginn", "erste Anfrage 36 dB leiser")),
    ("SPITZE_DB10",  ("beide", "zahl", 0, 120, 0, 0, "Spitzenbegrenzung im Sender (Zehntel dB über dem Mittel)", "0 = aus; 75 = 7,5 dB; erlaubt 40 bis 120; gilt ab dem nächsten Start des Programms, braucht den Bitstrom C4q")),
    ("VORVERZ",      ("beide", "schalter", 0, 1, 0, 0, "Vorverzerrung im Sender", "gleicht die Krümmung der Endstufe aus; braucht eine Kennlinie; gilt ab dem nächsten Start des Programms, braucht den Bitstrom C4r")),
    ("NAT",          ("bs", "schalter", 0, 1, 1, 1, "Routing: Verkehr vom Funk ins LAN weiterleiten", "Adressumsetzung an der BS; ohne sie erreichen Geräte hinter dem UE das LAN nicht")),
    ("FUNK_STANDARD", ("ue", "schalter", 0, 1, 1, 1, "Routing: Standardroute über Funk", "alles außerhalb des eigenen LAN geht über die BS")),
    ("GERAETE_NETZ", ("ue", "zahl", 0, 254, 20, 20, "Routing: Netz für Geräte am UE, 192.168.N.0/24", "0 = aus; das UE ist dort 192.168.N.1 und Gateway der Geräte; braucht die Standardroute über Funk")),
    ("GEGEN_ABFRAGE_S", ("beide", "zahl", 0, 60, 2, 2, "Abfrage der Gegenstelle über Funk (s)", "0 = aus; wirkt sofort, ohne Neustart des Programms")),
    ("DL_LO_HZ",     ("beide", "zahl", 70000000, 6000000000, 439700000, 439700000, "DL-Frequenz (Hz)", "muss auf beiden Boards gleich sein; gilt ab dem nächsten Hochlauf")),
    ("UL_LO_HZ",     ("beide", "zahl", 70000000, 6000000000, 432100000, 432100000, "UL-Frequenz (Hz)", "muss auf beiden Boards gleich sein; gilt ab dem nächsten Hochlauf")),
])
FEST = collections.OrderedDict([("VCXO", (141, "")), ("HOCHLAUF_TX_DB", (-30, -30)), ("BITSTROM", ("hnap_ng_c4r.bit.bin", "hnap_ng_c4r.bit.bin"))])


def lies_konf(pfad):
    d = collections.OrderedDict()
    try:
        with open(pfad, encoding="utf-8") as f:
            for z in f:
                z = z.strip()
                if not z or z.startswith("#") or "=" not in z:
                    continue
                k, v = z.split("=", 1)
                d[k.strip()] = v.strip().strip('"')
    except OSError:
        pass
    return d


WEB = lies_konf(WEB_KONF)
ROLLE = WEB.get("ROLLE", "ue").lower()
PORT = int(WEB.get("PORT", "8080"))
TX_GRENZE = int(WEB.get("TX_GRENZE_DB", "-25"))
GEGEN = WEB.get("GEGENSTELLE", "")
GEGEN_FUNK = WEB.get("GEGENSTELLE_FUNK", "") or ("10.123.0.2" if ROLLE == "bs" else "10.123.0.1")
GELERNT = os.path.join(os.path.dirname(EINST), "gegenstelle.gelernt")
KENNLINIE = os.path.join(os.path.dirname(EINST), "kennlinie.txt")      # C4r: Kalibrierdaten der Endstufe
VORVERZ_TAB = os.path.join(os.path.dirname(EINST), "vorverz.tab")      # C4r: liest hnap_ng_mac mit --vorverz
PASSWORT = WEB.get("PASSWORT", "")


def einstellungen():
    """Werte aus hnap.conf, ergänzt um die Vorgaben der Rolle."""
    d = lies_konf(EINST)
    aus = collections.OrderedDict()
    for k, (rolle, art, lo, hi, vb, vu, _b, _h) in SCHEMA.items():
        v = d.get(k)
        try:
            v = int(v)
        except (TypeError, ValueError):
            v = vb if ROLLE == "bs" else vu
        aus[k] = v
    for k, (vb, vu) in FEST.items():
        aus[k] = d.get(k, vb if ROLLE == "bs" else vu)
    return aus


def pruefe(werte):
    """Geprüfte Einstellungen oder Fehlertext. Nur Schlüssel der eigenen Rolle sind änderbar."""
    alt = einstellungen()
    neu = collections.OrderedDict(alt)
    for k, v in werte.items():
        if k not in SCHEMA:
            return None, "unbekannte Einstellung %s" % k
        rolle, art, lo, hi = SCHEMA[k][:4]
        if rolle not in ("beide", ROLLE):
            continue
        try:
            v = int(v)
        except (TypeError, ValueError):
            return None, "%s: Zahl erwartet" % SCHEMA[k][6]
        if k == "TX_DB":
            hi = TX_GRENZE
        if v < lo or v > hi:
            return None, "%s: erlaubt sind %d bis %d" % (SCHEMA[k][6], lo, hi)
        if k == "SPITZE_DB10" and 0 < v < 40:
            return None, "%s: erlaubt sind 0 (aus) oder 40 bis 120" % SCHEMA[k][6]
        neu[k] = v
    return neu, ""


def schreibe_einstellungen(d):
    os.makedirs(os.path.dirname(EINST), exist_ok=True)
    tmp = EINST + ".neu"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("# Einstellungen für HNAP-NG (%s), geschrieben von hnap_web.py. Form SCHLUESSEL=WERT.\n" % ROLLE)
        for k, v in d.items():
            f.write("%s=%s\n" % (k, v))
    os.replace(tmp, EINST)


# --------------------------------------------------------------------------- Zeilen des Programms lesen
def paare(text, n):
    """'14:218/3/0 13:5/0/0' -> Summen je Spalte und die Stufe mit den meisten Blöcken"""
    summen = [0] * n
    beste, meiste = None, -1
    muster = r"(\d+):" + "/".join([r"(\d+)"] * n)
    for m in re.finditer(muster, text or ""):
        zahlen = [int(x) for x in m.groups()[1:]]
        for i, x in enumerate(zahlen):
            summen[i] += x
        if sum(zahlen) > meiste:
            meiste, beste = sum(zahlen), int(m.group(1))
    return summen, beste


def mess(text, name):
    """'<name> 26.0 dB (23.2 … 28.8), Ablage -1 Hz (-45 … +48), tau -3.8/8 (-4 … -3)' -> dict oder {}"""
    m = re.search(name + " " + Z + r" dB \(" + Z + " … " + Z + r"\), Ablage " + Z + r" Hz \(" + Z + " … " + Z + r"\), tau " + Z +
                  r"/8 \(" + Z + " … " + Z + r"\)", text)
    if not m:
        return {}
    g = [float(x) for x in m.groups()]
    return dict(snr=g[0], snr_min=g[1], snr_max=g[2], ablage=g[3], ablage_min=g[4], ablage_max=g[5], tau=g[6], tau_min=g[7],
                tau_max=g[8])


class Stand:
    """Zuletzt gelesene Werte und der Verlauf; alle Zugriffe unter der Sperre."""

    def __init__(self):
        self.sperre = threading.Lock()
        self.w = {}                                   # aktuelle Werte aus dem Journal
        self.spitze_zeit = 0.0                        # letzte Zeile "[BS|UE] Spitze: ..."
        self.vv_zeit = 0.0                            # C4r: letzte Zeile "[BS|UE] Vorverz: ..."
        self.vv_start = None                          # C4r: Startzeile "[NG BS|UE] Vorverzerrung ein|aus: ..." dieses Laufs
        self.zeit_ng = 0.0                            # Uhrzeit der letzten NG-Zeile
        self.funk = {}
        self.rate = dict(dl=None, ul=None)
        self.verlauf = collections.deque(maxlen=900)
        self.ereignisse = collections.deque(maxlen=120)
        self.modus = "?"
        self.hochlauf_da = False
        self.fehler60 = collections.deque(maxlen=60)  # (gut, falsch) UL und DL der letzten 60 s
        self.gegen = None                             # letzte Antwort der Gegenstelle (/api/kurz)
        self.gegen_zeit = 0.0
        self.gegen_abstand = 0.0                      # wirksamer Abstand der Abfragen in s (0 = aus)
        self.gegen_dauer = None
        self.lan = None                               # eigene LAN-Adresse (Quelle der Standardroute)
        self.routing = {}                             # eingerichtetes Routing (mess_faden)

    def zeile(self, z):
        jetzt = time.time()
        if z.startswith("[NG"):
            # C4r: "[NG BS] Vorverzerrung ein: tx_db -15.0, Ziel -0.54 dB, Tabelle vom 2026-12-04T01:10" bzw.
            # "[NG BS] Vorverzerrung aus: <Grund>" (einmal beim Start des Programms)
            v = re.match(r"\[NG (?:BS|UE)\] Vorverzerrung (ein|aus): (.*)", z)
            with self.sperre:
                self.ereignisse.append((jetzt, z[:300]))
                if v:
                    t = re.search(r"Ziel " + Z + r" dB, Tabelle vom (\S+)", v.group(2))
                    self.vv_start = dict(t=jetzt, ein=v.group(1) == "ein", text=v.group(2)[:200],
                                         ziel=float(t.group(1)) if t else None, datum=t.group(2) if t else None)
            return
        m = re.match(r"\[(BS|UE)\] (NG|C3|C4|Takt|Spitze|Vorverz)(?: (\d+) s)?:", z)
        if not m:
            return
        seite, art = m.group(1), m.group(2)
        n = {}
        if art == "NG" and seite == "UE":
            n["laufzeit"] = int(m.group(3))
            a = re.search(r"s: (nicht angemeldet|angemeldet)(?: EK ([0-9a-fA-F]+))?", z)
            n["angemeldet"] = bool(a and a.group(1) == "angemeldet")
            n["ek"] = a.group(2) if a and a.group(2) else None
            n.update(mess(z, "SREF SNR") or dict(snr=None, snr_min=None, snr_max=None, ablage=None, tau=None))
            d = re.search(r"DL gut/falsch/verloren je Stufe ([^;]*);", z)
            (g, f, v), st = paare(d.group(1) if d else "", 3)
            n.update(dl_gut=g, dl_falsch=f, dl_verloren=v, dl_stufe=st)
            u = re.search(r"UL gesendet je Stufe ([^,;]*)", z)
            (s,), st = paare(u.group(1) if u else "", 1)
            n.update(ul_gesendet=s, ul_stufe=st)
            x = re.search(r"CNT_LATE \+(\d+)", z)
            n["spaet"] = int(x.group(1)) if x else 0
        elif art == "NG":
            n["laufzeit"] = int(m.group(3))
            a = re.search(r"s: Nutzer (\d+)(?: \[(.*?)\])?;", z)
            n["nutzer_n"] = int(a.group(1)) if a else 0
            n["nutzer"] = [dict(ek=e, d_ul=float(du), ta8=int(ta)) for e, du, ta in
                           re.findall(r"EK ([0-9a-fA-F]+) ΔSW [-+\d.]+ ΔUL ([-+\d.]+) TA (\d+)/8", a.group(2) or "")] if a else []
            n["angemeldet"] = n["nutzer_n"] > 0
            n.update(mess(z, "UL SNR") or dict(snr=None, snr_min=None, snr_max=None, ablage=None, tau=None))
            d = re.search(r"UL gut/falsch/verloren je Stufe ([^(;]*)", z)
            (g, f, v), st = paare(d.group(1) if d else "", 3)
            n.update(ul_gut=g, ul_falsch=f, ul_verloren=v, ul_stufe=st)
            d = re.search(r"DL-Blöcke je Stufe ([^;]*);", z)
            (s,), st = paare(d.group(1) if d else "", 1)
            e = re.search(r"DL-Erstsendung richtig/falsch \+(\d+)/\+(\d+)", z)
            n.update(dl_gesendet=s, dl_stufe=st, dl_erst_gut=int(e.group(1)) if e else 0, dl_erst_falsch=int(e.group(2)) if e else 0)
        elif art == "C3" and seite == "UE":
            a = re.search(r"\(zustand (\d+), frei (\d+)", z)
            if a:
                n["sync_zustand"], n["sync_frei"] = int(a.group(1)), int(a.group(2))
            a = re.search(r"bs_tx (\d+) dB", z)
            if a:
                n["bs_tx"] = -int(a.group(1))
        elif art == "C4" and seite == "UE":
            a = re.search(r"NG_TA soll (\d+) ist (\d+) \(1/8\), NG_PEGEL soll (\d+) ist (\d+)[^;]*?grob (\d+) dB", z)
            if a:
                n["ta8"] = int(a.group(2))
                n["daempfung_db"] = int(a.group(4)) * 0.25 + int(a.group(5))
            a = re.search(r"RX-Gain (-?\d+) dB", z)
            if a:
                n["rxgain_prog"] = int(a.group(1))
        elif art == "C4":
            a = re.search(r"RX-Gain (-?\d+) dB \(geregelt (-?\d+) … (-?\d+); Schritte ab (\d+) auf (\d+)[^)]*\), Paketpegel max (unter )?(-?[\d.]+) dB", z)
            if a:
                n["rxgain_prog"] = int(a.group(1))
                n["rxgain_max"] = int(a.group(3))
                n["agc_ab"], n["agc_auf"] = int(a.group(4)), int(a.group(5))
                n["paketpegel"] = None if a.group(6) else float(a.group(7))
        elif art == "Takt":
            a = re.search(r"Verstellung ([-+]\d+) Schritte \(([-+][\d.]+) ppm\), Zeitlage ([-+][\d.]+)/8, Rastersprünge \+(\d+) "
                          r"\(gesamt (\d+)\), Aufträge (\d+), Annahmefenster ([^;]*)", z)
            if a:
                n["takt_ppm"] = float(a.group(2))
                n["takt_spruenge"] = int(a.group(5))
                n["takt_fenster_eng"] = a.group(7).strip() == "0"
                n["takt_fang"] = "noch kein Fang" not in z
        elif art == "Spitze":                         # C4q: "[BS] Spitze: Schwelle 7.5 dB, Gipfel +123 (gesamt 456), verworfen 0"
            a = re.search(r"Schwelle ([\d.]+) dB, Gipfel \+(\d+) \(gesamt (\d+)\), verworfen (\d+)", z)
            if a:
                n["spitze_db"] = float(a.group(1))
                n["spitze_gipfel"] = int(a.group(2))
                n["spitze_verworfen"] = int(a.group(4))
                self.spitze_zeit = jetzt
        elif art == "Vorverz":                        # C4r: "[BS] Vorverz: ein, Anschlag 0" (Anschlag seit der letzten Zeile)
            a = re.search(r"Vorverz: ein, Anschlag ([01])", z)
            if a:
                n["vv_an"] = True
                n["vv_anschlag"] = int(a.group(1))
                self.vv_zeit = jetzt
        with self.sperre:
            if art == "NG" and jetzt - self.spitze_zeit > 25:    # kommt alle 10 s; bleibt die Zeile aus, ist die Begrenzung aus
                for k in ("spitze_db", "spitze_gipfel", "spitze_verworfen"):
                    self.w.pop(k, None)
            if art == "NG" and jetzt - self.vv_zeit > 25:        # ebenso die Vorverzerrung
                for k in ("vv_an", "vv_anschlag"):
                    self.w.pop(k, None)
            if art == "NG" and self.vv_start and self.vv_start["t"] < jetzt - n["laufzeit"] - 20:
                self.vv_start = None                  # Startzeile eines früheren Laufs des Programms
            self.w.update(n)
            if art == "NG":
                self.zeit_ng = jetzt
                if seite == "UE":
                    self.fehler60.append((n["ul_gesendet"], 0, n["dl_gut"], n["dl_falsch"]))
                else:
                    self.fehler60.append((n["ul_gut"], n["ul_falsch"], n["dl_erst_gut"], n["dl_erst_falsch"]))
                rate = dict(self.rate)                  # Senderichtung: was bei der Gegenstelle angekommen ist
                sr = "dl" if ROLLE == "bs" else "ul"
                if self.gegen_frisch(jetzt) and (self.gegen.get("rate") or {}).get(sr) is not None:
                    rate[sr] = self.gegen["rate"][sr]
                self.verlauf.append(dict(t=round(jetzt, 1), snr=n.get("snr"), snr_min=n.get("snr_min"), snr_max=n.get("snr_max"),
                                         dl=rate["dl"], ul=rate["ul"], gain=self.funk.get("rxgain")))

    def gegen_frisch(self, jetzt):
        """unter der Sperre aufzurufen: gibt es eine Antwort der Gegenstelle, die jung genug ist?"""
        return bool(self.gegen) and self.gegen_abstand > 0 and jetzt - self.gegen_zeit <= 2.5 * self.gegen_abstand + 3.0

    def kurz(self):
        """Antwort für die Gegenstelle: nur was ihre Seite zeigt"""
        with self.sperre:
            frisch = time.time() - self.zeit_ng < 3.5
            w = {k: self.w[k] for k in ("angemeldet", "ek", "nutzer_n", "nutzer", "snr", "snr_min", "snr_max", "sync_zustand",
                                        "paketpegel", "rxgain_max", "agc_ab", "agc_auf", "daempfung_db") if k in self.w}
            f = {k: self.funk.get(k) for k in ("rxgain", "tx_db", "pegel_dbfs", "rssi_anzeige")}
            return dict(rolle=ROLLE, modus=self.modus, frisch=frisch, werte=w if frisch else {}, funk=f, rate=dict(self.rate),
                        tx_grenze=TX_GRENZE, lan=self.lan)

    def bild(self):
        with self.sperre:
            w = dict(self.w)
            if self.vv_start:
                w["vv_start"] = {k: v for k, v in self.vv_start.items() if k != "t"}
            frisch = time.time() - self.zeit_ng < 3.5
            ug = sum(x[0] for x in self.fehler60); uf = sum(x[1] for x in self.fehler60)
            dg = sum(x[2] for x in self.fehler60); df = sum(x[3] for x in self.fehler60)
            w["ul_fehler60"] = round(100.0 * uf / (ug + uf), 2) if ug + uf else None
            w["dl_fehler60"] = round(100.0 * df / (dg + df), 2) if dg + df else None
            jetzt = time.time()
            g = dict(an=self.gegen_abstand > 0, weg="funk", adresse=GEGEN_FUNK, erreichbar=self.gegen_frisch(jetzt),
                     alter=round(jetzt - self.gegen_zeit, 1) if self.gegen_zeit else None, abstand=round(self.gegen_abstand, 1),
                     dauer=self.gegen_dauer, daten=self.gegen if self.gegen_frisch(jetzt) else None, lan=gegen_lan())
            return dict(werte=w if frisch else {}, frisch=frisch, funk=dict(self.funk), rate=dict(self.rate), modus=self.modus,
                        hochlauf_da=self.hochlauf_da, gegen=g, lan=self.lan, routing=dict(self.routing))


S = Stand()


def journal_faden():
    while True:
        try:
            p = subprocess.Popen(["journalctl", "-u", EINHEIT, "-f", "-n", "40", "-o", "cat"], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True, errors="replace", bufsize=1)
            for z in p.stdout:
                try:
                    S.zeile(z.rstrip("\n"))
                except Exception as e:                 # eine unerwartete Zeile darf den Leser nicht beenden
                    sys.stderr.write("Zeile nicht gelesen: %s\n" % e)
        except OSError:
            pass
        time.sleep(2)


def lies_datei(pfad):
    try:
        with open(pfad) as f:
            return f.read().strip()
    except OSError:
        return None


def finde_funk():
    basis = "/sys/bus/iio/devices"
    try:
        for d in sorted(os.listdir(basis)):
            if lies_datei(os.path.join(basis, d, "name")) == "ad9361-phy":
                return os.path.join(basis, d)
    except OSError:
        pass
    return None


def zahl(text):
    try:
        return float(text.split()[0])
    except (AttributeError, ValueError, IndexError):
        return None


def mess_faden():
    funk = finde_funk()
    alt = None
    n = 0
    while True:
        t0 = time.time()
        try:
            r = subprocess.run(["systemctl", "is-active", EINHEIT, "tetra-bsd"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               text=True, timeout=5).stdout.split()
            modus = "hnap" if r[:1] == ["active"] else "tetra" if r[1:2] == ["active"] else "aus"
        except (OSError, subprocess.SubprocessError):
            modus = "?"
        rx = lies_datei("/sys/class/net/tap0/statistics/rx_bytes")
        tx = lies_datei("/sys/class/net/tap0/statistics/tx_bytes")
        rate = dict(dl=None, ul=None)
        if rx is not None and tx is not None:
            neu = (t0, int(rx), int(tx))
            if alt and neu[0] > alt[0]:
                von_funk = 8.0 * (neu[1] - alt[1]) / (neu[0] - alt[0]) / 1000.0     # tap0 rx: vom Funk zum Netz
                zum_funk = 8.0 * (neu[2] - alt[2]) / (neu[0] - alt[0]) / 1000.0     # tap0 tx: vom Netz zum Funk
                rate = dict(dl=round(zum_funk, 1), ul=round(von_funk, 1)) if ROLLE == "bs" else dict(dl=round(von_funk, 1), ul=round(zum_funk, 1))
            alt = neu
        else:
            alt = None
        f = {}
        if funk is None:
            funk = finde_funk()
        if funk and modus == "hnap":
            f["rxgain"] = zahl(lies_datei(funk + "/in_voltage0_hardwaregain"))
            f["tx_db"] = zahl(lies_datei(funk + "/out_voltage0_hardwaregain"))
            rs = zahl(lies_datei(funk + "/in_voltage0_rssi"))
            f["rssi_anzeige"] = rs
            f["pegel_dbfs"] = round(f["rxgain"] - rs, 1) if rs is not None and f["rxgain"] is not None else None
            if n % 5 == 0 or "rx_lo" not in S.funk:
                f["rx_lo"] = zahl(lies_datei(funk + "/out_altvoltage0_RX_LO_frequency"))
                f["tx_lo"] = zahl(lies_datei(funk + "/out_altvoltage1_TX_LO_frequency"))
            else:
                f["rx_lo"], f["tx_lo"] = S.funk.get("rx_lo"), S.funk.get("tx_lo")
        if n % 5 == 0:
            try:
                def lauf(*b):
                    return subprocess.run(b, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=5)
                x = lauf("ip", "-4", "route", "show", "default").stdout
                a = re.search(r"dev eth0\b.*?\bsrc (\d+\.\d+\.\d+\.\d+)", x)
                g = re.search(r"inet (\d+\.\d+\.\d+\.\d+/\d+)", lauf("ip", "-4", "-o", "addr", "show", "dev", "eth0", "label", "eth0:hnap").stdout)
                ro = dict(nat=lauf("nft", "list", "table", "ip", "hnap").returncode == 0, standard=bool(re.search(r"dev tap0\b", x)),
                          geraete=g.group(1) if g else None)
                with S.sperre:
                    S.lan = a.group(1) if a else S.lan
                    S.routing = ro
            except (OSError, subprocess.SubprocessError):
                pass
        with S.sperre:
            S.modus = modus
            S.rate = rate
            S.funk = f
            S.hochlauf_da = os.path.exists(LAUF + "/hochlauf_ok")
            if modus != "hnap":
                S.w = {}
        n += 1
        time.sleep(max(0.05, 1.0 - (time.time() - t0)))


# --------------------------------------------------------------------------- Gegenstelle über die Funkstrecke
_gelernt = [None, False]


def gegen_lan():
    """LAN-Adresse der Gegenstelle: zuletzt über Funk gelernt, sonst der Anfangswert aus web.conf"""
    if not _gelernt[1]:
        _gelernt[0] = (lies_datei(GELERNT) or "").strip() or None
        _gelernt[1] = True
    return _gelernt[0] or GEGEN or None


def lerne(adresse):
    if not adresse or not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", adresse) or adresse == gegen_lan():
        return
    try:
        with open(GELERNT + ".neu", "w") as f:
            f.write(adresse + "\n")
        os.replace(GELERNT + ".neu", GELERNT)
        _gelernt[0] = adresse
    except OSError:
        pass


def gegen_faden():
    verb = None
    faktor = 1
    while True:
        soll = int(einstellungen().get("GEGEN_ABFRAGE_S", 2))
        with S.sperre:
            modus = S.modus
            S.gegen_abstand = float(soll * faktor) if soll > 0 and modus == "hnap" else 0.0
        if soll <= 0 or modus != "hnap":
            if verb:
                verb.close()
                verb = None
            faktor = 1
            time.sleep(1.0)
            continue
        t0 = time.time()
        try:
            if verb is None:
                verb = http.client.HTTPConnection(GEGEN_FUNK, PORT, timeout=3.0)
            verb.request("GET", "/api/kurz")
            d = json.loads(verb.getresponse().read())
            dauer = time.time() - t0
            with S.sperre:
                S.gegen, S.gegen_zeit, S.gegen_dauer = d, time.time(), round(dauer, 2)
            lerne(d.get("lan"))
            faktor = min(faktor * 2, 8) if dauer > 0.7 else 1 if dauer < 0.3 else faktor   # am Rand seltener fragen
        except (OSError, ValueError, http.client.HTTPException):
            if verb:
                verb.close()
            verb = None
            faktor = min(faktor * 2, 8)
        time.sleep(max(0.3, soll * faktor - (time.time() - t0)))


def gegen_modus(ziel, kennung):
    """Umschalten an die Gegenstelle weiterreichen: über Funk, solange die Strecke steht, sonst über die LAN-Adresse.
    Rückgabe: leer = angenommen, sonst der Grund."""
    with S.sperre:
        funk = S.modus == "hnap" and S.gegen_frisch(time.time())
    wege = ([GEGEN_FUNK] if funk and ziel != "hnap" else []) + ([gegen_lan()] if gegen_lan() else [])
    if not wege:
        return "keine Adresse der Gegenstelle bekannt - dort über ihre eigene Seite schalten"
    grund = ""
    for adresse in wege:
        try:
            v = http.client.HTTPConnection(adresse, PORT, timeout=5.0)
            kopf = {"Content-Type": "application/json"}
            if kennung:
                kopf["Authorization"] = kennung
            v.request("POST", "/api/modus", json.dumps(dict(ziel=ziel)), kopf)
            a = v.getresponse()
            d = json.loads(a.read() or b"{}")
            v.close()
            if a.status == 200:
                return ""
            grund = d.get("fehler") or ("Antwort %d" % a.status)
        except (OSError, ValueError, http.client.HTTPException) as e:
            grund = "%s nicht erreichbar (%s)" % (adresse, e.__class__.__name__)
    return grund


# --------------------------------------------------------------------------- Umschalten
def aktion_stand():
    try:
        r = subprocess.run(["systemctl", "is-active", "hnap-modus"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                           timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        r = "?"
    log = lies_datei(LAUF + "/modus.log") or ""
    return dict(laeuft=r in ("active", "activating"), ziel=lies_datei(LAUF + "/modus.ziel"), log=log.splitlines()[-12:])


def aktion(ziel):
    if ziel not in ("hnap", "tetra", "stopp", "neu"):
        return "unbekanntes Ziel"
    if aktion_stand()["laeuft"]:
        return "es läuft schon ein Umschalten"
    subprocess.run(["systemctl", "reset-failed", "hnap-modus"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r = subprocess.run(["systemd-run", "--quiet", "--collect", "--unit=hnap-modus", MODUS_SH, ziel], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
    return "" if r.returncode == 0 else "Start gescheitert: " + r.stdout.strip()[:200]


def tetra_tx():
    m = re.search(r"^TX_ATT_OP_DB\s*=\s*(-?\d+)", lies_datei("/etc/tetra/cell.conf") or "", re.M)
    return int(m.group(1)) if m else None


# --------------------------------------------------------------------------- Vorverzerrung (C4r)
_vv_sperre = threading.Lock()
_vv_merk = {}                                         # letzte Rechnung: (Text der Kennlinie, TX_DB) -> Ergebnis


def entferne(pfad):
    try:
        os.remove(pfad)
    except FileNotFoundError:
        pass


def kennlinie_stand(neu_schreiben=False):
    """Kennlinie und Tabelle für den eingestellten Sendepegel (Antwort von GET /api/kennlinie). neu_schreiben:
    vorverz.tab danach schreiben, ohne gültige Tabelle entfernen. Gerechnet wird nur, wenn sich Kennlinie oder
    Sendepegel geändert haben (auf dem Board rund eine Sekunde)."""
    tx = einstellungen()["TX_DB"]
    leer = dict(gueltig=False, grund="", tx_db=float(tx), ziel_db=None, bis_db=None, anschlag_db=None)
    with _vv_sperre:
        try:
            with open(KENNLINIE, encoding="utf-8", errors="replace") as f:
                text = f.read().strip()
        except OSError:
            text = None
        aus = dict(vorhanden=text is not None, datum=None, quelle=None, punkte=[], tabelle=leer)
        if vorverz_tab is None:
            leer["grund"] = "vorverz_tab.py fehlt neben hnap_web.py"
        elif text is None:
            leer["grund"] = "keine Kennlinie geladen"
        else:
            if _vv_merk.get("schluessel") != (text, tx):
                try:
                    k = vorverz_tab.lies_kennlinie(text)
                    _vv_merk.update(schluessel=(text, tx), kennlinie=k, erg=vorverz_tab.rechne(k["punkte"], tx), fehler="")
                except ValueError as e:
                    _vv_merk.update(schluessel=(text, tx), kennlinie=None, erg=None, fehler="Kennlinie fehlerhaft: %s" % e)
            k, erg = _vv_merk["kennlinie"], _vv_merk["erg"]
            if k is None:
                leer["grund"] = _vv_merk["fehler"]
            else:
                aus.update(datum=k["datum"], quelle=k["quelle"], punkte=[list(p) for p in k["punkte"]])
                aus["tabelle"] = dict(gueltig=erg["gueltig"], grund=erg["grund"], tx_db=erg["tx_db"],
                                      ziel_db=round(erg["ziel_db"], 2), bis_db=round(erg["bis_db"], 2),
                                      anschlag_db=round(erg["anschlag_db"], 2))
        if neu_schreiben and vorverz_tab is not None:
            try:
                if aus["tabelle"]["gueltig"]:
                    vorverz_tab.schreibe(VORVERZ_TAB, _vv_merk["erg"], _vv_merk["kennlinie"]["datum"])
                else:
                    entferne(VORVERZ_TAB)
            except OSError as e:
                aus["tabelle"].update(gueltig=False, grund="%s nicht geschrieben: %s" % (VORVERZ_TAB, e.strerror))
    return aus


# --------------------------------------------------------------------------- HTTP
class Anfrage(http.server.BaseHTTPRequestHandler):
    server_version = "hnap_web/2"
    protocol_version = "HTTP/1.1"                     # gehaltene Verbindung für die Abfrage der Gegenstelle

    def log_message(self, *a):
        pass

    def antwort(self, kode, koerper, art="application/json; charset=utf-8"):
        if not isinstance(koerper, bytes):
            koerper = json.dumps(koerper, ensure_ascii=False).encode("utf-8")
        self.send_response(kode)
        self.send_header("Content-Type", art)
        self.send_header("Content-Length", str(len(koerper)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(koerper)

    def do_GET(self):
        pfad = self.path.split("?")[0]
        if pfad in ("/", "/index.html"):
            try:
                with open(os.path.join(HIER, "index.html"), "rb") as f:
                    return self.antwort(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                return self.antwort(500, dict(fehler="index.html fehlt"))
        if pfad == "/api/kurz":
            return self.antwort(200, S.kurz())
        if pfad == "/api/status":
            b = S.bild()
            b.update(rolle=ROLLE, zeit=round(time.time(), 1), port=PORT, tx_grenze=TX_GRENZE,
                     einstellungen=einstellungen(), aktion=aktion_stand(), tetra_tx=tetra_tx(), schutz=bool(PASSWORT),
                     rechner=os.uname().nodename,
                     schema=[dict(name=k, rolle=v[0], art=v[1], min=v[2], max=TX_GRENZE if k == "TX_DB" else v[3], titel=v[6],
                                  hinweis=v[7]) for k, v in SCHEMA.items() if v[0] in ("beide", ROLLE)])
            return self.antwort(200, b)
        if pfad == "/api/verlauf":
            with S.sperre:
                v = list(S.verlauf)
            return self.antwort(200, dict(punkte=v))
        if pfad == "/api/ereignisse":
            with S.sperre:
                e = [dict(t=round(t, 1), text=z) for t, z in list(S.ereignisse)[-40:]]
            return self.antwort(200, dict(ereignisse=e))
        if pfad == "/api/kennlinie":
            return self.antwort(200, kennlinie_stand())
        return self.antwort(404, dict(fehler="unbekannt"))

    def darf(self):
        if not PASSWORT:
            return True
        k = self.headers.get("Authorization", "")
        try:
            return k.startswith("Basic ") and base64.b64decode(k[6:]).decode("utf-8").split(":", 1)[1] == PASSWORT
        except (ValueError, IndexError):
            return False

    def do_POST(self):
        if not self.darf():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="HNAP-NG"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        try:
            daten = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0")) or 0) or b"{}")
        except ValueError:
            return self.antwort(400, dict(fehler="kein JSON"))
        if self.path == "/api/einstellungen":
            neu, fehler = pruefe(daten.get("werte", {}))
            if neu is None:
                return self.antwort(400, dict(fehler=fehler))
            schreibe_einstellungen(neu)
            kennlinie_stand(neu_schreiben=True)       # C4r: der Sendepegel kann sich geändert haben
            if daten.get("uebernehmen") and S.bild()["modus"] == "hnap":
                fehler = aktion("neu")
                if fehler:
                    return self.antwort(409, dict(fehler=fehler))
            return self.antwort(200, dict(ok=True, einstellungen=neu))
        if self.path == "/api/modus":
            ziel = str(daten.get("ziel", ""))
            drueben = None
            if daten.get("auch_gegen") and ziel in ("hnap", "tetra", "stopp", "neu"):   # erst die Gegenstelle: danach kann die Strecke weg sein
                drueben = gegen_modus(ziel, self.headers.get("Authorization"))
            fehler = aktion(ziel)
            if fehler:
                return self.antwort(409, dict(fehler=fehler, gegenstelle=drueben))
            return self.antwort(200, dict(ok=True, gegenstelle=drueben))
        if self.path == "/api/kennlinie":                # C4r: {"text": "<Kennlinie>"} laden oder {"loeschen": true}
            if vorverz_tab is None:
                return self.antwort(500, dict(ok=False, fehler="vorverz_tab.py fehlt neben hnap_web.py", tabelle=None))
            if daten.get("loeschen"):
                with _vv_sperre:
                    entferne(KENNLINIE)
                    entferne(VORVERZ_TAB)
                return self.antwort(200, dict(ok=True, fehler="", tabelle=kennlinie_stand()["tabelle"]))
            text = daten.get("text")
            if not isinstance(text, str):
                return self.antwort(400, dict(ok=False, fehler="Feld text fehlt", tabelle=None))
            try:
                vorverz_tab.lies_kennlinie(text)
            except ValueError as e:
                return self.antwort(400, dict(ok=False, fehler="Kennlinie: %s" % e, tabelle=None))
            with _vv_sperre:
                os.makedirs(os.path.dirname(KENNLINIE), exist_ok=True)
                with open(KENNLINIE + ".neu", "w", encoding="utf-8") as f:
                    f.write(text.strip() + "\n")
                os.replace(KENNLINIE + ".neu", KENNLINIE)
            return self.antwort(200, dict(ok=True, fehler="", tabelle=kennlinie_stand(neu_schreiben=True)["tabelle"]))
        return self.antwort(404, dict(fehler="unbekannt"))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Content-Length", "0")
        self.end_headers()


def main():
    os.makedirs(LAUF, exist_ok=True)
    if not os.path.exists(EINST):
        schreibe_einstellungen(einstellungen())
    threading.Thread(target=journal_faden, daemon=True).start()
    threading.Thread(target=mess_faden, daemon=True).start()
    threading.Thread(target=gegen_faden, daemon=True).start()
    http.server.ThreadingHTTPServer.daemon_threads = True
    http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Anfrage).serve_forever()


if __name__ == "__main__":
    main()
