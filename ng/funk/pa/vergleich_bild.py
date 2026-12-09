#!/usr/bin/env python3
"""vergleich_bild.py - Übersichtsbild: was bringt welche Einstellung am Sender der BS (Sendepegel, Vorverzerrung,
Spitzenbegrenzung), mit Pro und Contra.

Liest die Messdateien in ergebnis/ (pa_kennlinie.py) und schreibt ergebnis/einstellungen_vergleich.png und .pdf.
Die Fehlerraten unter Last stehen nicht in den Messdateien, sie sind aus dem Schlussbericht übernommen (LAST).
"""
import os
import re
import textwrap
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                     # noqa: E402
from matplotlib.patches import Rectangle            # noqa: E402

ERG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ergebnis")
T1, T2, GITTER, ACHSE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
C_OHNE, C_TAB, C_T75, C_T70, C_B75 = "#6b6b6b", "#257de0", "#f47230", "#00b894", "#f2a600"
C_M20, C_M25 = "#969696", "#b4b4b4"
BAND = ["im Kanal", "Schulter nah\n100–180 kHz", "Schulter fern\n180–270 kHz"]

# DL unter Volllast, Stufe 14, BS -15 dB: (Name, Farbe, falsche Blöcke %, Zusatz) - Schlussbericht C4q/C4r
LAST = [("ohne alles", C_OHNE, 0.0, "volle Rate (685 kbit/s)"),
        ("nur Begrenzung 7,5 dB", C_B75, 14.6, "Durchsatz −25 %"),
        ("Tabelle", C_TAB, 0.0, "volle Rate"),
        ("Tabelle + Begrenzung 7,5 dB", C_T75, 0.5, "Durchsatz −2 %"),
        ("Tabelle + Begrenzung 7,0 dB", C_T70, 2.1, "Durchsatz −7 %")]

TABELLE = [
    (C_M20, "Sendepegel zurücknehmen\n(−20 statt −15 dB)",
     "Verzerrung überall 8 bis 9 dB kleiner (im Kanal 37 dB, Schultern 41 und 49 dB) – ganz ohne Zusatz und bei "
     "voller Datenrate.",
     "5 dB weniger Sendeleistung: rund 2 W statt 6 bis 7 W."),
    (C_OHNE, "−15 dB ohne alles",
     "Volle Leistung, volle Datenrate (0,0 % falsche Blöcke).",
     "Schlechteste Schultern (33 und 40 dB). Verzerrung im Kanal 29 dB: wenig Reserve für die höchste Ratenstufe."),
    (C_B75, "Nur Begrenzung 7,5 dB",
     "Die Spitzen des Sendesignals liegen rund 3,5 dB tiefer.",
     "Schultern nur 1 bis 2 dB besser (am Analysator). 14,6 % falsche Blöcke, Durchsatz −25 % (517 statt "
     "685 kbit/s). Lohnt an dieser Endstufe nicht."),
    (C_TAB, "Nur Tabelle\n(Vorverzerrung)",
     "Alles wird besser: im Kanal +7,7 dB, Schultern +6,4 und +3,8 dB. 0,0 % falsche Blöcke, volle Datenrate. "
     "Im FPGA fast umsonst (41 LUT).",
     "Schultern bleiben bei 39 und 44 dB, weil die Endstufe Spitzen über +7,2 dB nicht liefern kann. Braucht eine "
     "gemessene Kennlinie; ob sie über Temperatur und Zeit hält, ist nicht geprüft."),
    (C_T75, "Tabelle +\nBegrenzung 7,5 dB",
     "Beste Schultern: nah 46,6 dB (+14 dB), fern 59 dB (+19 dB, an der Messgrenze).",
     "Im Kanal nur 31,2 dB, 5 dB schlechter als mit Tabelle allein: 0,5 % falsche Blöcke, Durchsatz −2 %."),
    (C_T70, "Tabelle +\nBegrenzung 7,0 dB",
     "Nahe Schulter 47,2 dB – nur 0,6 dB mehr als mit 7,5 dB.",
     "Im Kanal 28,9 dB (wie ohne alles), ferne Schulter 55 dB (schlechter als mit 7,5 dB). 2,1 % falsche Blöcke, "
     "Durchsatz −7 %. Gegenüber 7,5 dB kein Gewinn."),
    (None, "Tabelle bei 1 dB weniger\nLeistung (nur gerechnet)",
     "Rechnung am Modell: im Kanal 42 dB, Schultern 44,5 dB – ohne Begrenzung, also ohne Blockfehler.",
     "1 dB weniger Sendeleistung. Am Gerät nicht gemessen."),
]
FAZIT = ("Empfehlung: Tabelle immer einschalten – sie kostet keine Datenrate. Begrenzung 7,5 dB dazu, wenn die "
         "Nachbarkanäle zählen (kostet 2 % Durchsatz). 7,0 dB und Begrenzung allein bringen an dieser Endstufe nichts.")
FUSS = ("Messung: BS mit großer Endstufe, RTL-SDR als Messempfänger, Testsignal aus voll belegten 256QAM-Schlitzen. "
        "Werte = Dichte der Verzerrung gegen das Dach des Sendesignals; Messgrenze rund 48 / 54 / 59 dB. Leistung bei "
        "−20 und −25 dB aus den 6 bis 7 W bei −15 dB gerechnet. Falsche Blöcke: DL unter Volllast, Ratenstufe 14; "
        "„ohne alles“ und „nur Begrenzung“ am 3.12., die übrigen am 4.12. gemessen, Durchsatz jeweils gegen die "
        "Messung ohne Begrenzung vom selben Tag (685 und 657 kbit/s).")


def de(v, n=1):
    return ("%.*f" % (n, v)).replace(".", ",").replace("-", "−")


def lies(name):
    t = open(os.path.join(ERG, name + ".txt")).read()

    def zeile(kopf):
        m = re.search(r"^\s*%s\s+(-?\d+\.\d)\s+(-?\d+\.\d)\s+(-?\d+\.\d)" % re.escape(kopf), t, re.M)
        return [-float(v) for v in m.groups()]

    kl = np.array([[float(v) for v in m.groups()] for m in
                   re.finditer(r"^\s+(-?\d+\.\d)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(\d+)\s*$", t, re.M)])
    return {"fehler": zeile("Rest nach linearem Filter"), "grenze": zeile("Rest nach Tabelle"), "kl": kl}


def kopf(ax, titel, unter):
    ax.annotate(titel, xy=(0, 1), xycoords="axes fraction", xytext=(0, 40), textcoords="offset points",
                fontsize=12.5, fontweight="bold", color=T1, va="bottom")
    ax.annotate(unter, xy=(0, 1), xycoords="axes fraction", xytext=(0, 9), textcoords="offset points",
                fontsize=9.3, color=T2, va="bottom", linespacing=1.25)


def gruppen(ax, reihen, breite=0.84, bezug=None, fs=9.0):
    """reihen: Liste (Werte je Band, Farbe, Schraffur oder None, Texte je Band oder None)"""
    n = len(reihen)
    b = breite / n
    for j, (werte, farbe, schraffur, texte) in enumerate(reihen):
        x = np.arange(len(werte)) - breite / 2 + (j + 0.5) * b
        if schraffur:
            ax.bar(x, werte, b * 0.86, color="#f3f3f3", edgecolor=farbe, hatch=schraffur, linewidth=0.8, zorder=3)
        else:
            ax.bar(x, werte, b, color=farbe, edgecolor="white", linewidth=2, zorder=3)
        for i, (xx, w) in enumerate(zip(x, werte)):
            s = texte[i] if texte else de(w)
            ax.text(xx, w + 1.0, s, ha="center", va="bottom", fontsize=fs, fontweight="bold", color=T1, zorder=4,
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.8))
            if bezug is not None and j > 0:
                ax.text(xx, w + 4.9, "%s" % de(w - bezug[i]) if w - bezug[i] < 0 else "+" + de(w - bezug[i]),
                        ha="center", va="bottom", fontsize=fs - 1.2, color=T2, zorder=4,
                        bbox=dict(facecolor="white", edgecolor="none", pad=0.8))
    ax.set_xticks(np.arange(len(BAND)))
    ax.set_xticklabels(BAND, fontsize=9.5, color=T1)
    ax.tick_params(axis="x", length=0)
    ax.set_ylabel("Abstand der Verzerrung zum Dach (dB)", fontsize=9.3)
    ax.yaxis.grid(True, color=GITTER, linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    ax.set_xlim(-0.56, len(BAND) - 0.44)


def main():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": ACHSE, "axes.linewidth": 0.8,
                         "xtick.color": T2, "ytick.color": T2, "axes.labelcolor": T2, "text.color": T1,
                         "axes.spines.top": False, "axes.spines.right": False, "hatch.linewidth": 0.7,
                         "xtick.labelsize": 9, "ytick.labelsize": 9})
    m25, m20, ohne = lies("bs_m25_a"), lies("bs_m20_a"), lies("kal_20261204_0212")
    tab, t75, t70 = lies("vv_m15_ein_1"), lies("vv_m15_ein_sp75"), lies("vv_m15_ein_sp70")

    # Zeilen der Tabelle umbrechen, daraus die Höhe des Bildes
    W_NAME, W_TEXT, ZEILE = 27, 60, 0.205
    zeilen = []
    for farbe, name, pro, contra in TABELLE:
        a = name.split("\n")
        b, c = textwrap.wrap(pro, W_TEXT), textwrap.wrap(contra, W_TEXT)
        zeilen.append((farbe, a, b, c, max(len(a), len(b), len(c)) + 0.9))
    fazit = textwrap.wrap(FAZIT, 122)
    fuss = textwrap.wrap(FUSS, 170)
    n_tab = 1.6 + sum(z[4] for z in zeilen) + 0.8 + len(fazit) * 1.15 + 0.9 + len(fuss) * 0.95
    h_tab = n_tab * ZEILE
    H = [0.95, 0.95, 4.0, 1.55, 4.0, 0.6, h_tab]
    fig = plt.figure(figsize=(13.4, sum(H) + 0.7))
    gs = fig.add_gridspec(len(H), 24, height_ratios=H, left=0.065, right=0.975, top=0.992, bottom=0.012,
                          hspace=0, wspace=0)

    at = fig.add_subplot(gs[0, :])
    at.axis("off")
    at.text(0, 0.66, "HNAP-NG, Sender der Basisstation: was bringt welche Einstellung?", fontsize=17,
            fontweight="bold", va="center", transform=at.transAxes)
    at.text(0, 0.26, "Abstand der Verzerrung zum Dach des Sendesignals in dB – größer ist besser. Messungen vom "
            "3. und 4.12.2026, BS mit großer Endstufe.", fontsize=10.5, color=T2, va="center", transform=at.transAxes)
    at.plot([0, 1], [0.0, 0.0], color=ACHSE, linewidth=0.9, transform=at.transAxes, clip_on=False)

    # 1 Kennlinie
    g1 = gs[2, 0:13].subgridspec(2, 1, height_ratios=[3.3, 1], hspace=0.07)
    a1, a1b = fig.add_subplot(g1[0]), fig.add_subplot(g1[1])
    kopf(a1, "1  Die Ursache: die Endstufe staucht nach oben hin",
         "Verstärkung der Endstufe über dem Momentanpegel bei −15 dB Sendepegel. Schon im häufigen mittleren\n"
         "Bereich fehlen Zehntel dB – deshalb hilft die Tabelle so viel und die Begrenzung allein so wenig.")
    ko, kt = ohne["kl"], tab["kl"]
    a1.axvspan(7.2, 10.2, color="#f1f1f1", zorder=0)
    a1.axhline(0, color=ACHSE, linewidth=0.8, zorder=1)
    a1.plot(ko[:, 0], ko[:, 1], color=C_OHNE, linewidth=2, marker="o", markersize=4, label="ohne Tabelle", zorder=3)
    a1.plot(kt[:, 0], kt[:, 1], color=C_TAB, linewidth=2, marker="o", markersize=4, label="mit Tabelle", zorder=3)
    x1 = float(np.interp(1.0, -ko[:, 1], ko[:, 0]))
    a1.plot([x1], [-1.0], marker="o", markersize=8, markerfacecolor="white", markeredgecolor=C_OHNE,
            markeredgewidth=2, zorder=4)
    a1.annotate("ohne Tabelle: 1 dB fehlt bei +%s dB" % de(x1), xy=(x1, -1.0), xytext=(-3.6, -1.45), fontsize=9.3,
                color=T1, arrowprops=dict(arrowstyle="-", color=T2, linewidth=0.8, shrinkB=6), va="center")
    a1.annotate("mit Tabelle: gerade bis +5,5 dB", xy=(4.5, -0.03), xytext=(-3.6, 0.36), fontsize=9.3, color=T1,
                arrowprops=dict(arrowstyle="-", color=T2, linewidth=0.8, shrinkB=4), va="center")
    a1.annotate("über +7,2 dB fehlt der Endstufe die Leistung:\nnicht ausgleichbar – genau diese Spitzen\n"
                "kappt die Begrenzung (7,0 oder 7,5 dB)", xy=(7.3, -2.45), xytext=(-12.4, -2.45), fontsize=9.3,
                color=T1, arrowprops=dict(arrowstyle="-", color=T2, linewidth=0.8), va="center", linespacing=1.3)
    a1.set_xlim(-13.2, 10.2)
    a1.set_ylim(-3.1, 0.6)
    a1.set_ylabel("Verstärkung (dB)", fontsize=9.3)
    a1.yaxis.grid(True, color=GITTER, linewidth=0.8, zorder=0)
    a1.tick_params(axis="x", labelbottom=False, length=0)
    a1.legend(loc="lower left", bbox_to_anchor=(0.0, 0.33), frameon=False, fontsize=9.3, handlelength=1.6)
    anteil = 100 * ko[:, 3] / ko[:, 3].sum()
    a1b.bar(ko[:, 0], anteil, 0.86, color="#c9c9c9", zorder=3)
    a1b.axvspan(7.2, 10.2, color="#f1f1f1", zorder=0)
    a1b.set_xlim(-13.2, 10.2)
    a1b.set_ylim(0, 11)
    a1b.set_yticks([0, 5, 10])
    a1b.set_ylabel("Anteil (%)", fontsize=9.3)
    a1b.set_xlabel("Momentanpegel gegen das Mittel des Sendesignals (dB)", fontsize=9.3)
    a1b.text(-12.9, 9.6, "so häufig kommt der Pegel im Signal vor", fontsize=8.8, color=T2, va="top")
    a1b.text(8.7, 9.6, "rund %s %%\nder Werte" % de(100 * ko[ko[:, 0] > 7.2, 3].sum() / ko[:, 3].sum()), fontsize=8.3, color=T2, va="top", ha="center", linespacing=1.2)

    # 2 Sendepegel
    a2 = fig.add_subplot(gs[2, 15:24])
    kopf(a2, "2  Sendepegel zurücknehmen",
         "Ohne Tabelle und ohne Begrenzung. 5 dB weniger Pegel bringen\n8 bis 9 dB – kosten aber zwei Drittel der "
         "Leistung.")
    gruppen(a2, [(m25["fehler"], C_M25, "////", ["> %d" % int(v) for v in m25["fehler"]]),
                 (m20["fehler"], C_M20, None, None), (ohne["fehler"], C_OHNE, None, None)])
    a2.set_ylim(0, 72)
    h = [Rectangle((0, 0), 1, 1, facecolor="#f3f3f3", edgecolor=C_M25, hatch="////", linewidth=0.8),
         Rectangle((0, 0), 1, 1, facecolor=C_M20), Rectangle((0, 0), 1, 1, facecolor=C_OHNE)]
    a2.legend(h, ["−25 dB, rund 0,7 W (Verzerrung nicht mehr messbar)", "−20 dB, rund 2 W", "−15 dB, rund 6 bis 7 W"],
              loc="upper left", frameon=False, fontsize=8.8, handlelength=1.3, handleheight=1.0, borderaxespad=0.1,
              labelspacing=0.3)

    # 3 Einstellungen
    a3 = fig.add_subplot(gs[4, 0:14])
    kopf(a3, "3  Einstellungen bei −15 dB Sendepegel",
         "Fette Zahl: Abstand in dB. Kleine Zahl: Gewinn gegen „ohne alles“. Die Tabelle hebt alles an; mit der "
         "Begrenzung\ndazu werden die Schultern am besten, die Verzerrung im Kanal aber wieder größer.")
    gruppen(a3, [(ohne["fehler"], C_OHNE, None, None), (tab["fehler"], C_TAB, None, None),
                 (t75["fehler"], C_T75, None, None), (t70["fehler"], C_T70, None, None)], bezug=ohne["fehler"])
    a3.set_ylim(0, 80)
    a3.set_yticks(range(0, 61, 10))
    for i, g in enumerate(ohne["grenze"]):
        a3.plot([i - 0.46, i + 0.46], [g, g], color=T1, linewidth=1.0, linestyle=(0, (4, 3)), zorder=3.5)
    a3.text(0.47, ohne["grenze"][0], " Messgrenze", fontsize=8.3, color=T2, va="center", ha="left")
    h = [Rectangle((0, 0), 1, 1, facecolor=c) for c in (C_OHNE, C_TAB, C_T75, C_T70)]
    a3.legend(h, ["ohne alles", "Tabelle", "Tabelle + Begrenzung 7,5 dB", "Tabelle + Begrenzung 7,0 dB"], ncol=4,
              loc="upper left", frameon=False, fontsize=8.8, handlelength=1.3, handleheight=1.0, borderaxespad=0.1,
              columnspacing=1.3)

    # 4 Preis
    a4 = fig.add_subplot(gs[4, 18:24])
    kopf(a4, "4  Der Preis: falsche Blöcke",
         "DL unter Volllast in der höchsten Ratenstufe.\nKleiner ist besser.")
    for i, (name, farbe, wert, zusatz) in enumerate(LAST):
        a4.barh(i, wert, 0.46, color=farbe, zorder=3)
        if wert == 0:
            a4.plot([0], [i], marker="s", markersize=7, color=farbe, zorder=4, clip_on=False)
        a4.annotate(de(wert) + " %", xy=(wert, i), xytext=(9, 6), textcoords="offset points", fontsize=9.5,
                    fontweight="bold", color=T1, va="center")
        a4.annotate(zusatz, xy=(wert, i), xytext=(9, -7), textcoords="offset points", fontsize=8.5, color=T2,
                    va="center")
    a4.set_yticks(range(len(LAST)))
    a4.set_yticklabels([z[0].replace(" + ", " +\n") for z in LAST], fontsize=9.2, color=T1, linespacing=1.15)
    a4.tick_params(axis="y", length=0, pad=8)
    a4.invert_yaxis()
    a4.set_xlim(0, 24)
    a4.set_xticks([0, 5, 10, 15])
    a4.set_xlabel("falsche Blöcke im DL (%)", fontsize=9.3)
    a4.xaxis.grid(True, color=GITTER, linewidth=0.8, zorder=0)
    a4.set_axisbelow(True)

    # 5 Pro und Contra
    a5 = fig.add_subplot(gs[6, :])
    a5.axis("off")
    a5.set_xlim(0, 1)
    a5.set_ylim(n_tab, 0)
    X_N, X_P, X_C = 0.022, 0.235, 0.62
    a5.text(0, 0.55, "5  Pro und Contra", fontsize=12.5, fontweight="bold", va="center")
    a5.text(X_P, 0.55, "Pro", fontsize=10.5, fontweight="bold", va="center", color=T1)
    a5.text(X_C, 0.55, "Contra", fontsize=10.5, fontweight="bold", va="center", color=T1)
    y = 1.6
    a5.plot([0, 1], [y - 0.35, y - 0.35], color=ACHSE, linewidth=0.9)
    for farbe, a, b, c, hoehe in zeilen:
        if farbe:
            a5.add_patch(Rectangle((0.0, y + 0.12), 0.011, 0.72, facecolor=farbe, edgecolor="none"))
        else:
            a5.add_patch(Rectangle((0.0, y + 0.12), 0.011, 0.72, facecolor="#f3f3f3", edgecolor=C_TAB, hatch="////",
                                   linewidth=0.8))
        for spalte, x, fett in ((a, X_N, True), (b, X_P, False), (c, X_C, False)):
            for k, s in enumerate(spalte):
                a5.text(x, y + 0.5 + k, s, fontsize=9.6, fontweight="bold" if fett else "normal", va="center", color=T1)
        y += hoehe
        a5.plot([0, 1], [y - 0.35, y - 0.35], color=GITTER, linewidth=0.9)
    y += 0.45
    for k, s in enumerate(fazit):
        a5.text(0, y + 0.5 + k * 1.15, s, fontsize=10.3, fontweight="bold", va="center", color=T1)
    y += len(fazit) * 1.15 + 0.9
    for k, s in enumerate(fuss):
        a5.text(0, y + 0.4 + k * 0.95, s, fontsize=8.1, va="center", color=T2)

    for end in ("png", "pdf"):
        fig.savefig(os.path.join(ERG, "einstellungen_vergleich." + end), dpi=140, facecolor="white")
    print("geschrieben: %s/einstellungen_vergleich.png und .pdf" % ERG)
    print("ohne %s | Tabelle %s | 7,5 %s | 7,0 %s | -20 %s | -25 %s | Grenze %s | 1 dB bei %+.2f"
          % (ohne["fehler"], tab["fehler"], t75["fehler"], t70["fehler"], m20["fehler"], m25["fehler"],
             ohne["grenze"], x1))


if __name__ == "__main__":
    main()
