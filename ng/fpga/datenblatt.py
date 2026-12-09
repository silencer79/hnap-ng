#!/usr/bin/env python3
"""datenblatt.py [ZIEL.pdf] - erzeugt das Datenblatt von HNAP-NG (Vorgabe: HNAP-NG_Datenblatt.pdf neben diesem Skript).

Quellen der Zahlen: ng/fpga/schlussbericht.md (Messwerte, Regelungen, Spitzenbegrenzung, Bitstrom C4q),
ng/sim/stufen.py (Stufen, Nutzlast je Schlitz), ng/sim/ergebnis/stufenleiter.txt (Es/N0 bei 1 % Blockfehler),
ng/sim/ergebnis/bandbreite.txt (Bandbreite des Sendesignals),
ng/mac/protokoll_entwurf.md und ng/mac/src/ngm_typen.h (Zeitraster, HARQ).
"""
import os
import sys

from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, HRFlowable, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

HERE = os.path.dirname(os.path.abspath(__file__))
STAND = "Stand C4q · 2026-12-03"
SCHRIFT = "/usr/share/fonts/truetype/liberation/LiberationSans-%s.ttf"
pdfmetrics.registerFont(TTFont("S", SCHRIFT % "Regular"))
pdfmetrics.registerFont(TTFont("SB", SCHRIFT % "Bold"))
pdfmetrics.registerFont(TTFont("SI", SCHRIFT % "Italic"))
pdfmetrics.registerFontFamily("S", normal="S", bold="SB", italic="SI", boldItalic="SB")

AKZ = colors.HexColor("#1B4F72")
AKZ_HELL = colors.HexColor("#EAF1F7")
TXT = colors.HexColor("#1A1F24")
GRAU = colors.HexColor("#5B6670")
LINIE = colors.HexColor("#CBD3DB")
ZEBRA = colors.HexColor("#F4F6F8")
WEISS = colors.white

W, H = A4
RAND = 15 * mm
BREITE = W - 2 * RAND
KOPF = 30 * mm


def t(s):
    """~ steht für ein geschütztes Leerzeichen (Zahl und Einheit bleiben zusammen)"""
    return s.replace("~", " ")


def stil(name, **kw):
    g = dict(fontName="S", fontSize=8.2, leading=10.4, textColor=TXT)
    g.update(kw)
    return ParagraphStyle(name, **g)


ST = stil("text")
ST_KLEIN = stil("klein", fontSize=7.2, leading=9, textColor=GRAU)
ST_FETT = stil("fett", fontName="SB")
ST_KOPF = stil("kopf", fontName="SB", textColor=WEISS)
ST_KOPF_R = stil("kopf_r", fontName="SB", textColor=WEISS, alignment=TA_RIGHT)
ST_R = stil("rechts", alignment=TA_RIGHT)
ST_EINL = stil("einl", fontSize=9.2, leading=12.4)
ST_H = stil("h", fontName="SB", fontSize=10.5, leading=13, textColor=AKZ, spaceBefore=0, spaceAfter=1)
ST_PUNKT = stil("punkt", leftIndent=10, bulletIndent=1, spaceAfter=1.6)
ST_ZAHL = stil("zahl", fontName="SB", fontSize=17, leading=20, textColor=AKZ, alignment=TA_CENTER)
ST_ZAHL_U = stil("zahl_u", fontSize=7.4, leading=9.2, textColor=GRAU, alignment=TA_CENTER)


def P(s, st=ST):
    return Paragraph(t(s), st)


def titel(s, breite=None):
    return [P(s, ST_H), HRFlowable(width="100%", thickness=0.8, color=AKZ, spaceBefore=1, spaceAfter=3)]


def kv(zeilen, w1, w2):
    """Tabelle Eigenschaft | Wert"""
    daten = [[P(a, ST_FETT), P(b)] for a, b in zeilen]
    tab = Table(daten, colWidths=[w1, w2])
    s = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
         ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.4),
         ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINIE)]
    for i in range(0, len(daten), 2):
        s.append(("BACKGROUND", (0, i), (-1, i), ZEBRA))
    tab.setStyle(TableStyle(s))
    return tab


def raster(kopf, zeilen, breiten, rechts=()):
    """Tabelle mit Kopfzeile; Spalten in rechts stehen rechtsbündig"""
    daten = [[P(k, ST_KOPF_R if i in rechts else ST_KOPF) for i, k in enumerate(kopf)]]
    for z in zeilen:
        daten.append([P(c, ST_R if i in rechts else ST) for i, c in enumerate(z)])
    tab = Table(daten, colWidths=breiten, repeatRows=1)
    s = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BACKGROUND", (0, 0), (-1, 0), AKZ),
         ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
         ("TOPPADDING", (0, 0), (-1, -1), 1.7), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.1),
         ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINIE)]
    for i in range(2, len(daten), 2):
        s.append(("BACKGROUND", (0, i), (-1, i), ZEBRA))
    tab.setStyle(TableStyle(s))
    return tab


def nebeneinander(links, rechts, wl, wr, luecke=4 * mm):
    tab = Table([[links, "", rechts]], colWidths=[wl, luecke, wr])
    tab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                             ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return tab


def kacheln(werte):
    luecke = 3 * mm
    wk = (BREITE - 3 * luecke) / 4
    zeile, breiten = [], []
    for i, (zahl, unter) in enumerate(werte):
        if i:
            zeile.append("")
            breiten.append(luecke)
        zeile.append([P(zahl, ST_ZAHL), P(unter, ST_ZAHL_U)])
        breiten.append(wk)
    tab = Table([zeile], colWidths=breiten)
    s = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 5),
         ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 3),
         ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
    for i in range(0, 7, 2):
        s.append(("BACKGROUND", (i, 0), (i, 0), AKZ_HELL))
    tab.setStyle(TableStyle(s))
    return tab


def punkte(liste):
    return [Paragraph(t(x), ST_PUNKT, bulletText="•") for x in liste]


# ---------------------------------------------------------------------------------------------------------------------
def signalweg(w):
    """Sender oben von links nach rechts, Empfänger unten von rechts nach links; MAC links, Funkbaustein rechts"""
    h = 102
    d = Drawing(w, h)
    we, luecke, innen = 56, 11, 7                  # Breite der Endkästen, Abstand, Innenrand des PL-Felds
    x_pl, w_pl = we + luecke, w - 2 * (we + luecke)
    d.add(Rect(x_pl, 0, w_pl, h - 11, rx=4, ry=4, fillColor=AKZ_HELL, strokeColor=None))
    d.add(String(x_pl + 5, h - 8.5, "FPGA (PL), Systemtakt 100 MHz", fontName="SB", fontSize=6.6, fillColor=AKZ))
    d.add(String(0, h - 8.5, "ARM (PS)", fontName="SB", fontSize=6.6, fillColor=AKZ))
    d.add(String(w, h - 8.5, "Funkbaustein", fontName="SB", fontSize=6.6, fillColor=AKZ, textAnchor="end"))

    def kasten(x, y, b, hh, zeilen, voll=False):
        d.add(Rect(x, y, b, hh, rx=2.5, ry=2.5, fillColor=AKZ if voll else WEISS, strokeColor=AKZ, strokeWidth=0.8))
        n = len(zeilen)
        for i, z in enumerate(zeilen):
            yy = y + hh / 2 + (n - 1) * 3.7 - i * 7.4 - 2.3
            d.add(String(x + b / 2, yy, z, fontName="SB" if voll else "S", fontSize=6.4,
                         fillColor=WEISS if voll else TXT, textAnchor="middle"))

    def pfeil(x0, x1, y):
        r = 1 if x1 > x0 else -1
        d.add(Line(x0, y, x1 - r * 3, y, strokeColor=GRAU, strokeWidth=0.9))
        d.add(Polygon([x1, y, x1 - r * 4.2, y + 2.3, x1 - r * 4.2, y - 2.3], fillColor=GRAU, strokeColor=None))

    hk, y_tx, y_rx = 31, 51, 9
    kasten(0, y_rx, we, y_tx + hk - y_rx, ["MAC", "Linux", "tap0, Web"], voll=True)
    kasten(w - we, y_rx, we, y_tx + hk - y_rx, ["AD9361", "2,048 MS/s"], voll=True)
    tx = [["LDPC-", "Kodierer"], ["QAM-", "Zuordnung"], ["IFFT 64", "+ Präfix"], ["Sende-", "tiefpass"],
          ["Ratenwandler", "×8"], ["Spitzen-", "begrenzung"]]
    rx = [["LDPC-", "Dekodierer"], ["Demapper", "(Softwerte)"], ["Kanalschätzung,", "Entzerrer"], ["FFT 64"],
          ["Synchronisation,", "Frequenz"], ["Ratenwandler", "÷8"]]
    n = len(tx)
    lk = 7
    bk = (w_pl - 2 * innen - (n - 1) * lk) / n
    for i in range(n):
        x = x_pl + innen + i * (bk + lk)
        kasten(x, y_tx, bk, hk, tx[i])
        kasten(x, y_rx, bk, hk, rx[i])
        if i:
            pfeil(x - lk, x, y_tx + hk / 2)
            pfeil(x, x - lk, y_rx + hk / 2)
    x_erst, x_letzt = x_pl + innen, x_pl + innen + (n - 1) * (bk + lk) + bk
    pfeil(we, x_erst, y_tx + hk / 2)
    pfeil(x_letzt, w - we, y_tx + hk / 2)
    pfeil(w - we, x_letzt, y_rx + hk / 2)
    pfeil(x_erst, we, y_rx + hk / 2)
    d.add(String(x_pl + w_pl - 5, h - 8.5, "oben Sender, unten Empfänger", fontName="S", fontSize=6.4, fillColor=GRAU,
                 textAnchor="end"))
    return d


def durchsatz_bild(w, h):
    """DL-Durchsatz über dem SNR am Endgerät (Schlussbericht, Tabelle „Verhalten bei sinkendem DL-Pegel“)"""
    d = Drawing(w, h)
    l, r, b, o = 30, 12, 26, 13
    pw, ph = w - l - r, h - b - o
    x0, x1, y1 = -5.0, 40.0, 700.0
    X = lambda v: l + (v - x0) / (x1 - x0) * pw
    Y = lambda v: b + v / y1 * ph
    d.add(String(0, h - 7, "kbit/s", fontName="S", fontSize=6.8, fillColor=GRAU))
    d.add(Rect(X(x0), Y(0), X(0) - X(x0), ph, fillColor=ZEBRA, strokeColor=None))
    d.add(String((X(x0) + X(0)) / 2, Y(350) - 2, "Abriss", fontName="SI", fontSize=6.6, fillColor=GRAU,
                 textAnchor="middle"))
    for yv in range(0, 701, 200):
        d.add(Line(X(x0), Y(yv), X(x1), Y(yv), strokeColor=LINIE, strokeWidth=0.35))
        d.add(String(l - 4, Y(yv) - 2.3, str(yv), fontName="S", fontSize=6.6, fillColor=GRAU, textAnchor="end"))
    for xv in range(0, 41, 10):
        d.add(Line(X(xv), Y(0), X(xv), Y(0) - 3, strokeColor=GRAU, strokeWidth=0.5))
        d.add(String(X(xv), Y(0) - 10.5, str(xv), fontName="S", fontSize=6.6, fillColor=GRAU, textAnchor="middle"))
    d.add(Line(X(x0), Y(0), X(x1), Y(0), strokeColor=GRAU, strokeWidth=0.7))
    d.add(String(X(x1), 2, "SNR am Endgerät in dB", fontName="S", fontSize=6.8, fillColor=GRAU, textAnchor="end"))
    pkt = [(0.7, 28), (2.3, 44), (12, 230), (22, 480), (31, 665), (38, 665)]
    linie = []
    for xv, yv in pkt:
        linie += [X(xv), Y(yv)]
    d.add(PolyLine(linie, strokeColor=AKZ, strokeWidth=2, strokeLineJoin=1, strokeLineCap=1))
    for xv, yv in pkt:
        d.add(Circle(X(xv), Y(yv), 3.3, fillColor=AKZ, strokeColor=WEISS, strokeWidth=1.2))
    for xv, yv, txt, dx, dy, anker in [(2.3, 44, "44", 7, -6, "start"), (12, 230, "230", 7, -5, "start"),
                                       (22, 480, "480", 7, -5, "start"), (38, 665, "665", 0, 7, "middle")]:
        d.add(String(X(xv) + dx, Y(yv) + dy, txt, fontName="SB", fontSize=7, fillColor=TXT, textAnchor=anker))
    return d


# ---------------------------------------------------------------------------------------------------------------------
def erste_seite(c, doc):
    c.saveState()
    c.setFillColor(AKZ)
    c.rect(0, H - KOPF, W, KOPF, stroke=0, fill=1)
    c.setFillColor(WEISS)
    c.setFont("SB", 27)
    c.drawString(RAND, H - 15.5 * mm, "HNAP-NG")
    c.setFont("S", 10.2)
    c.drawString(RAND, H - 23 * mm, "OFDM-Datenfunk im 200-kHz-Kanal – Basisstation und Endgerät auf LibreSDR")
    c.setFont("SB", 11)
    c.drawRightString(W - RAND, H - 13 * mm, "DATENBLATT")
    c.setFont("S", 8.6)
    c.drawRightString(W - RAND, H - 18.5 * mm, STAND)
    c.restoreState()
    fuss(c, doc)


def folgeseite(c, doc):
    c.saveState()
    c.setFillColor(AKZ)
    c.setFont("SB", 9)
    c.drawString(RAND, H - 11 * mm, "HNAP-NG")
    c.setFillColor(GRAU)
    c.setFont("S", 8)
    c.drawRightString(W - RAND, H - 11 * mm, "Datenblatt · " + STAND)
    c.setStrokeColor(AKZ)
    c.setLineWidth(0.8)
    c.line(RAND, H - 12.8 * mm, W - RAND, H - 12.8 * mm)
    c.restoreState()
    fuss(c, doc)


def fuss(c, doc):
    c.saveState()
    c.setStrokeColor(LINIE)
    c.setLineWidth(0.5)
    c.line(RAND, 11.5 * mm, W - RAND, 11.5 * mm)
    c.setFillColor(GRAU)
    c.setFont("S", 7.2)
    c.drawString(RAND, 8 * mm, "Messwerte gelten für den beschriebenen Aufbau mit zwei Boards. "
                 "Simulation und Auslegung sind als solche bezeichnet.")
    c.drawRightString(W - RAND, 8 * mm, "Seite %d" % doc.page)
    c.restoreState()


def inhalt():
    g = []
    A = g.append
    # ------------------------------------------------------------------------------------------------- Seite 1
    A(P("HNAP-NG ist eine schmalbandige OFDM-Funkstrecke für IP-Verkehr zwischen einer Basisstation (BS) und "
        "Endgeräten (UE). Die gesamte Signalverarbeitung läuft im FPGA eines Zynq-7020, die Zugriffssteuerung (MAC) "
        "unter Linux auf dem ARM-Kern. In einem Kanal von 200~kHz überträgt die Strecke bis rund 700~kbit/s je Richtung und passt "
        "Modulation und Kodierrate laufend an den Kanal an.", ST_EINL))
    A(Spacer(1, 8))
    A(kacheln([("725~kbit/s", "Durchsatz UL, gemessen<br/>(10~min Last)"),
               ("685~kbit/s", "Durchsatz DL, gemessen<br/>(Dauerlast)"),
               ("200~kHz", "Kanalbreite<br/>(99~% der Leistung in 179~kHz)"),
               ("37~ms", "mittlere Laufzeit<br/>(Ping hin und zurück)")]))
    A(Spacer(1, 12))
    g.extend(titel("Merkmale"))
    wl = (BREITE - 4 * mm) / 2
    A(nebeneinander(
        punkte(["15 Ratenstufen von QPSK~1/5 bis 256QAM~5/6, von der BS je Zuteilung gewählt",
                "LDPC-Kodierung und Wiederholung mit Zusatzredundanz (HARQ)",
                "Frequenzduplex mit getrennten Frequenzen für DL und UL",
                "Selbsttätige Regelung von Empfangsverstärkung, Sendeleistung, Zeitvorhalt, Frequenz und Abtasttakt"]),
        punkte(["Anmeldung des Endgeräts in 0,4 bis 3,1~s, Wiederanmeldung nach einem Ausfall in rund 1~s",
                "Netzschnittstelle <font name='SB'>tap0</font> über Funk, Routing und Adressumsetzung ins LAN",
                "Weboberfläche auf beiden Boards für Anzeige, Einstellungen und Umschalten der Betriebsart",
                "Schaltbare Spitzenbegrenzung im Sender"]),
        wl, wl))
    A(Spacer(1, 12))

    w_l, w_r = 97 * mm, BREITE - 101 * mm
    funk = kv([
        ("Verfahren", "OFDM, FFT~64, zyklisches Präfix 4 Abtastwerte"),
        ("Abtastrate", "256~kS/s im Basisband, 2,048~MS/s am Funkbaustein"),
        ("Träger", "44 belegte Träger im Abstand 4~kHz (Raster 176~kHz)"),
        ("Bandbreite", "99~% der Leistung in 179~kHz; 199~kHz breit bei −26~dB, 210~kHz bei −40~dB "
                       "(Simulation, ohne Endstufe)"),
        ("Symbol", "68 Abtastwerte = 265,6~µs"),
        ("Datenschlitz", "14 Symbole = 3,72~ms: 1 Referenzsymbol und 13 Datensymbole mit je 4 Piloten, "
                         "520 Datenzellen, ein Block je Schlitz"),
        ("Rahmen", "Teilrahmen 64 Symbole = 17~ms mit 4 Datenschlitzen je Richtung; "
                   "Rahmen 8 Teilrahmen = 136~ms"),
        ("Duplex", "Frequenzduplex, Zeitraster für Halbduplex-Endgeräte"),
        ("Frequenzen", "eingestellt DL 439,7~MHz, UL 430,3~MHz; über die Weboberfläche wählbar"),
        ("Modulation", "QPSK, 16QAM, 64QAM, 256QAM"),
        ("Kodierung", "LDPC, Kodierraten 1/5 bis 5/6"),
        ("Wiederholung", "HARQ mit Zusatzredundanz, 8 Prozesse je Richtung, höchstens 4 Sendungen je Block"),
        ("Zuteilung", "Steuerworte der BS in jedem Teilrahmen, Ratenstufe je Zuteilung; "
                      "Erstfehlerziel einstellbar (Betrieb: 20~%)"),
        ("Zellradius", "32~km nach Auslegung des Umschaltfensters (rechnerisch, nicht gemessen)"),
    ], 22 * mm, w_l - 22 * mm)
    stufen = [("0", "QPSK", "1/5", "26", "42", "−2,4"), ("1", "QPSK", "1/3", "43", "69", "−0,2"),
              ("2", "QPSK", "1/2", "65", "104", "1,8"), ("3", "QPSK", "2/3", "86", "138", "3,7"),
              ("4", "QPSK", "3/4", "97", "155", "4,7"), ("5", "16QAM", "1/2", "130", "208", "6,7"),
              ("6", "16QAM", "2/3", "173", "277", "9,2"), ("7", "16QAM", "3/4", "195", "312", "10,6"),
              ("8", "16QAM", "5/6", "216", "346", "11,9"), ("9", "64QAM", "2/3", "260", "416", "14,1"),
              ("10", "64QAM", "3/4", "292", "467", "15,6"), ("11", "64QAM", "5/6", "325", "520", "17,2"),
              ("12", "256QAM", "2/3", "346", "554", "18,7"), ("13", "256QAM", "3/4", "390", "624", "20,6"),
              ("14", "256QAM", "5/6", "433", "693", "22,5")]
    b = [8 * mm, 18 * mm, 9.5 * mm, 10.5 * mm, 12 * mm]
    b.append(w_r - sum(b))
    rate = raster(["Nr.", "Modulation", "Rate", "Byte", "kbit/s", "Es/N0 in dB"], stufen, b, rechts=(0, 3, 4, 5))
    A(nebeneinander(
        titel("Funkschnittstelle") + [funk],
        titel("Ratenstufen") + [rate, Spacer(1, 3),
                                P("Byte: Nutzlast eines Blocks samt Prüfsumme. kbit/s: rechnerisch bei 200 Schlitzen "
                                  "je Sekunde, der gemessenen Schlitzrate des DL unter Dauerlast. Es/N0: Bedarf für "
                                  "1~% Blockfehler aus der Simulation (weißes Rauschen).", ST_KLEIN)],
        w_l, w_r))
    A(Spacer(1, 13))
    g.extend(titel("Signalweg"))
    A(signalweg(BREITE))

    # ------------------------------------------------------------------------------------------------- Seite 2
    A(NextPageTemplate("folge"))
    A(PageBreak())
    g.extend(titel("Messwerte am Gerät"))
    A(P("Zwei Boards im selben Raum, BS mit Endstufe, Sendepegel von BS und UE −25~dB (Messung vom 2026-12-02), "
        "soweit nicht anders angegeben.", ST_KLEIN))
    A(Spacer(1, 2))
    wk = 62 * mm
    A(kv([
        ("Anmeldung nach dem Start des UE", "12 von 12 mit der ersten Anfrage, angemeldet nach 0,4 bis 3,1~s"),
        ("Durchsatz, 10~min Last je Richtung", "UL 725~kbit/s, DL 662~kbit/s bei 800~kbit/s Angebot"),
        ("Durchsatz DL unter Dauerlast", "685~kbit/s auf Stufe 14 ohne falsche Blöcke (BS −15~dB, 2026-12-03)"),
        ("Falsche Blöcke in 10~min", "UL 97 von 66~170 (0,15~%), DL 2 von 58~345; kein Block verloren"),
        ("Laufzeit (Ping, 50 Pakete)", "22 / 37 / 55~ms (kleinste / mittlere / größte)"),
        ("Zeitlage des UL an der BS", "592 von 592 Sekunden im Soll (−4 ± 2 Achtel Abtastwert)"),
        ("Wiederanmeldung nach 10~s ohne DL", "6 von 6 innerhalb rund 1~s, bei −25~dB und bei −83~dB BS-Pegel"),
    ], wk, BREITE - wk))
    A(Spacer(1, 6))

    w_b = 92 * mm
    w_t = BREITE - w_b - 4 * mm
    pegel = raster(["BS-Sendepegel", "SNR am UE", "DL-Durchsatz"],
                   [("−25 bis −55~dB", "38 bis 31~dB", "665~kbit/s"), ("−65~dB", "22~dB", "480~kbit/s"),
                    ("−75~dB", "12~dB", "230~kbit/s"), ("−85~dB", "2,3~dB", "44~kbit/s"),
                    ("−87~dB", "0,7~dB", "28~kbit/s"), ("−89~dB", "−1~dB", "Abriss")],
                   [w_t * 0.38, w_t * 0.30, w_t * 0.32], rechts=(1, 2))
    A(nebeneinander(
        titel("DL-Durchsatz über dem SNR am Endgerät") + [durchsatz_bild(w_b, 116)],
        titel("DL bei sinkendem BS-Pegel") + [
            pegel, Spacer(1, 3),
            P("Abgesenkt wurde im laufenden Verkehr nur der Sendepegel der BS; die Tabelle zeigt den DL. Der UL in der "
              "Gegenrichtung lief bis −75~dB BS-Pegel unverändert mit 724~kbit/s. Unter 0~dB SNR am UE geht die "
              "Anmeldung etwa einmal je Minute verloren und steht nach rund 1~s wieder.",
              ST_KLEIN)],
        w_b, w_t))
    A(Spacer(1, 6))

    g.extend(titel("Sender"))
    w_s = 82 * mm
    w_k = BREITE - w_s - 4 * mm
    pa = raster(["Sendepegel", "mittlere Leistung", "Abstand zur Schulter"],
                [("−25~dB", "rund 0,8~W (29~dBm)", "42~dB oder mehr"), ("−20~dB", "rund 2,5~W (34~dBm)", "35 bis 38~dB"),
                 ("−15~dB", "rund 6,5~W (38~dBm)", "29 bis 31~dB")],
                [19.5 * mm, 30.5 * mm, 32 * mm], rechts=(1, 2))
    A(nebeneinander(
        [pa, Spacer(1, 3),
         P("Gemessen hinter einer externen 60-W-Endstufe am Funkmessplatz bei voll belegtem DL (2026-12-03); der "
           "Wert für −25~dB ist hochgerechnet. Die Zahlen gelten für diese Endstufe.", ST_KLEIN)],
        [kv([
            ("Spitze zu Mittel", "8,3~dB in 0,1~% der Abtastwerte überschritten, 9,5~dB in 0,01~%, "
                                 "höchstens 11,1~dB (Simulation, voll belegt)"),
            ("Spitzen-<br/>begrenzung", "Schwelle 4 bis 12~dB über dem Mittel. Bei 7,5~dB: höchste Spitze 7,6~dB, "
                                        "Störung im Kanal −33~dB, Laufzeit +20~µs. Vorgabe: aus – an der gemessenen "
                                        "Endstufe bringt sie den Schultern 1 bis 2~dB und kostet bei −15~dB ein "
                                        "Viertel des DL-Durchsatzes."),
        ], 21 * mm, w_k - 21 * mm)],
        w_s, w_k))
    A(Spacer(1, 6))

    g.extend(titel("Regelungen"))
    A(kv([
        ("Empfangsverstärkung des UE", "regelt auf −18~dB am Synchronsymbol: 11 bis 14~dB im selben Raum, 71~dB am Rand"),
        ("Sendeleistung des UE", "von der BS auf 26~dB UL-SNR geregelt, Soll einstellbar"),
        ("Zeitvorhalt", "in Achteln eines Abtastwerts (0,49~µs)"),
        ("Frequenz und Abtasttakt des UE", "der LO folgt der BS (gemessen +616~Hz), der Abtasttakt folgt mit (+1,4~ppm)"),
        ("Empfangsverstärkung der BS", "bis zur Obergrenze (34~dB, einstellbar); nimmt bei starken Signalen in 1~s zurück"),
    ], wk, BREITE - wk))
    A(Spacer(1, 6))

    w_h = (BREITE - 4 * mm) / 2
    hw = kv([
        ("Plattform", "LibreSDR: Zynq-7020 (XC7Z020) mit Funkbaustein AD9361 im Modus 2R2T"),
        ("Aufteilung", "Signalverarbeitung im FPGA bei 100~MHz, MAC und Bedienung unter Linux (ARM)"),
        ("Belegung", "31~714 LUT (59,6~%), 28~285 Flipflops (26,6~%), 54~DSP (24,5~%), "
                     "Blockspeicher 55,4~%"),
        ("Zeitreserve", "+0,164~ns bei 100~MHz"),
        ("Bitstrom", "hnap_ng_c4q.bit.bin, Programm hnap_ng_mac"),
    ], 20 * mm, w_h - 20 * mm)
    bed = kv([
        ("Netz", "<font name='SB'>tap0</font> über Funk (BS 10.123.0.1, UE 10.123.0.2). Die BS setzt Funkverkehr ins "
                 "LAN um, das UE bietet ein Gerätenetz an eth0. Kein DHCP am UE."),
        ("Web", "Port 8080: Werte jede Sekunde, Verlauf über 10~min, Werte der Gegenstelle über Funk"),
        ("Einstellen", "Sendepegel, Verstärkung, Soll des UL-SNR, Erstfehlerziel, Frequenzen, Spitzenbegrenzung, Routing"),
        ("Betriebsart", "Umschalten zwischen HNAP (rund 15~s) und TETRA (Neustart, rund 1~min)"),
    ], 20 * mm, w_h - 20 * mm)
    A(nebeneinander(titel("Hardware und FPGA") + [hw], titel("Schnittstellen und Bedienung") + [bed], w_h, w_h))
    A(Spacer(1, 6))

    g.extend(titel("Bekannte Grenzen"))
    A(nebeneinander(
        punkte(["Der Betrieb mit mehreren Endgeräten ist nur simuliert; gemessen wurde mit einer BS und einem UE.",
                "Bei einem SNR um 22~dB wählt die BS eine zu hohe Stufe: der DL liegt dort bei 480 statt 665~kbit/s.",
                "Im UL bleiben je nach Lauf 0,03 bis 0,6~% falsche Blöcke; die Wiederholung fängt sie ab."]),
        punkte(["Unter 0~dB SNR reißt die Anmeldung zeitweise ab.",
                "Das Hauptprogramm und die Ansteuerung des Funkbausteins sind am Gerät geprüft, nicht im Prüfstand.",
                "Die Weboberfläche verlangt in der Vorgabe keine Anmeldung."]),
        w_h, w_h))
    return g


def main():
    ziel = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "HNAP-NG_Datenblatt.pdf")
    doc = BaseDocTemplate(ziel, pagesize=A4, leftMargin=RAND, rightMargin=RAND, title="HNAP-NG – Datenblatt",
                          subject="OFDM-Datenfunk auf LibreSDR, " + STAND, author="HNAP-NG")
    oben1 = KOPF + 6 * mm
    f1 = Frame(RAND, 14 * mm, BREITE, H - oben1 - 14 * mm, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    f2 = Frame(RAND, 14 * mm, BREITE, H - 17 * mm - 14 * mm, leftPadding=0, rightPadding=0, topPadding=0,
               bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id="erste", frames=[f1], onPage=erste_seite),
                          PageTemplate(id="folge", frames=[f2], onPage=folgeseite)])
    doc.build(inhalt())
    print(ziel)


if __name__ == "__main__":
    main()
