"""schlitz_wiener.py - deterministische Kennzahlen zum Kanalfilter des HNAP-NG-Schlitzes (keine Simulation).

Grundlage: ng/sim/schlitz.py (Schlitz(n_seite=22, n_pilot=4), vier Wiener-Matrizen W fuer 0/8/16/24 dB).
Rechnet nach:
  1. Zerlegung W = D_t * V * D_g^H mit reeller Matrix V und Phasenrampen D = diag(exp(-j*alpha*k)),
     alpha = pi*tmax/64 (tmax = 6) -> Rampe = 64. Einheitswurzeln (3k mod 64).
  2. Punktsymmetrie V[43-i, 21-j] = V[i, j] -> nur 22 x 22 Werte je Matrix zu speichern.
  3. Speicherbedarf und Multiplikationen mit und ohne Symmetrien; Quantisierung von V auf s18 / s12.
  4. Mittlerer quadratischer Fehler (MSE) der Kanalschaetzung, analytisch (Rauschen in Hg = n0/2, |REF|^2 = 2),
     fuer den Kanal der Leitermessung (ein Weg, Fensterrampe 2 Abtastwerte, ng/sim/leiter_messung.py:45 mit
     schlitz.kanal: Verzoegerung rueck + versatz = 2) und gemittelt ueber das Auslegungsprofil (gleichverteilt 0..6).
     Daraus der Naeherungsverlust 10 lg(1 + MSE * Es/N0) (Schaetzfehler wirkt wie zusaetzliches Rauschen) und
     die Wirkung einer Mittelung von Hg ueber K Schlitze bei ruhendem Kanal (Rauschvarianz / K).
Ausgabe: schlitz_wiener.txt daneben.
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../.."))
import sys
import numpy as np

sys.path.insert(0, HNAP_ROOT + "/ng/sim")
import schlitz  # noqa: E402

NFFT, TMAX = 64, 6.0
sl = schlitz.Schlitz(n_pilot=4, n_seite=22)
T, G = sl.traeger.astype(float), sl.gerade.astype(float)
NT, NG = len(T), len(G)
ALPHA = np.pi * TMAX / NFFT
Dt = np.exp(-1j * ALPHA * T)
Dg = np.exp(-1j * ALPHA * G)
aus = []
p = aus.append

p("Schlitz: %d Traeger, %d gerade (Referenz), %d ungerade (Rauschen), Piloten %s, Datentraeger %d"
  % (NT, NG, len(sl.ungerade), list(sl.pilot), len(sl.daten)))
p("alpha = pi*tmax/64 = 2*pi*%.1f/64 rad je Traeger -> Rampe exp(-j*2*pi*(3k mod 64)/64)" % (TMAX / 2))

# ---------------------------------------------------------------- 1./2. Zerlegung und Symmetrie
V = []
p("\n1/2  Zerlegung W = D_t V D_g^H, Punktsymmetrie")
p("  dB  max|Im V|   max|V|    max|V - V_gespiegelt|  max Zeilensumme |V|  Zeilensumme V (min..max)")
for d, W in zip(sl.WIENER_DB, sl.W):
    v = (np.conj(Dt)[:, None] * W) * Dg[None, :]
    vr = v.real
    sym = np.max(np.abs(vr - vr[::-1, ::-1]))
    p("  %2d  %.2e   %7.4f   %.2e              %7.4f              %7.4f .. %7.4f"
      % (d, np.max(np.abs(v.imag)), np.max(np.abs(vr)), sym, np.max(np.abs(vr).sum(1)), vr.sum(1).min(), vr.sum(1).max()))
    V.append(vr)

# ---------------------------------------------------------------- 3. Speicher, Multiplikationen, Quantisierung
p("\n3  Speicher und Multiplikationen je Schlitz (4 Matrizen)")
roh = 4 * NT * NG * 36
reell = 4 * NT * NG * 18
halb = 4 * (NT // 2) * NG * 18
p("  komplex 2 x s18 voll:       4 x %d x %d x 36 bit = %6d bit = %.2f RAMB36 (36 864 bit)" % (NT, NG, roh, roh / 36864))
p("  reell s18 (D_t V D_g^H):    4 x %d x %d x 18 bit = %6d bit = %.2f RAMB36" % (NT, NG, reell, reell / 36864))
p("  reell + Punktsymmetrie:     4 x %d x %d x 18 bit = %6d bit = %.2f RAMB36 (%d Worte, passt in 2K x 18)"
  % (NT // 2, NG, halb, halb / 36864, 4 * (NT // 2) * NG))
p("  reelle Produkte je Schlitz: voll komplex %d (je Eintrag 4), V reell %d (je Eintrag 2) + Rampen %d (66 Drehungen x 4)"
  % (4 * NT * NG, 2 * NT * NG, 4 * (NT + NG)))
for bits in (18, 12):
    err = []
    for vr in V:
        f = bits - 1 - int(np.ceil(np.log2(np.max(np.abs(vr)) + 1e-12)))
        q = np.round(vr * 2.0 ** f) / 2.0 ** f
        # relativer Fehler des Ausgangs bei weissem Eingang: ||Vq - V||_F / ||V||_F
        err.append((f, np.linalg.norm(q - vr) / np.linalg.norm(vr)))
    p("  Quantisierung s%d: Nachkommabits je Matrix %s, rel. Fehler ||Vq-V||/||V|| %s (dB: %s)"
      % (bits, [e[0] for e in err], ["%.1e" % e[1] for e in err], ["%.0f" % (20 * np.log10(e[1])) for e in err]))


# ---------------------------------------------------------------- 4. MSE der Kanalschaetzung
def r(dk):
    x = dk * TMAX / NFFT
    return np.exp(-1j * np.pi * x) * np.sinc(x)


Rhh = r(T[:, None] - T[None, :])
Rhp = r(T[:, None] - G[None, :])
Rpp = r(G[:, None] - G[None, :])
DATEN = np.array([i for i, k in enumerate(sl.traeger) if k in set(sl.daten.tolist())])


def wahl(snr_db):
    return int(np.argmin(np.abs(np.array(sl.WIENER_DB) - snr_db)))


def w_exakt(rho):
    return Rhp @ np.linalg.inv(Rpp + (1.0 / (2.0 * rho)) * np.eye(NG))


def mse_weg(W, rho, verz):
    """ein Weg mit Verzoegerung verz (Abtastwerte), |h| = 1; Rauschen in Hg: n0/2 = 1/(2 rho)"""
    h = np.exp(-2j * np.pi * T * verz / NFFT)
    hp = np.exp(-2j * np.pi * G * verz / NFFT)
    e = W @ hp - h
    m = np.abs(e) ** 2 + (1.0 / (2.0 * rho)) * np.sum(np.abs(W) ** 2, axis=1)
    return float(np.mean(m[DATEN]))


def mse_profil(W, rho):
    """Erwartung ueber das Auslegungsprofil (gleichverteilt 0..tmax)"""
    C = Rhh - W @ Rhp.conj().T - Rhp @ W.conj().T + W @ (Rpp + (1.0 / (2.0 * rho)) * np.eye(NG)) @ W.conj().T
    return float(np.mean(np.real(np.diag(C))[DATEN]))


def verlust(m, rho):
    return 10 * np.log10(1.0 + m * rho)


PUNKTE = [("QPSK 1/5", -0.31, None), ("QPSK 1/2", 2.78, 1.07), ("64QAM 3/4", 16.48, 0.86), ("256QAM 3/4", 21.50, 0.94)]
p("\n4  MSE der Kanalschaetzung (Datentraeger gemittelt), Naeherungsverlust 10 lg(1 + MSE * Es/N0)")
p("   Arbeitspunkte = Es/N0 bei 1 % Blockfehlern mit Schaetzung (ng/sim/ergebnis/leiter.txt:4,6,13,16); gemessener")
p("   Gesamtverlust gegen ideale Kanalkenntnis aus leiter.txt:6,13,16 (QPSK 1/5: dort nicht gemessen)")
p("   Stufe        Es/N0   Matrix  MSE/n0 Weg(2)  Verl. Weg(2)  Verl. Profil  | gemessen gesamt")
for name, snr, gem in PUNKTE:
    rho = 10 ** (snr / 10)
    w = wahl(snr)
    W = sl.W[w]
    mw, mp = mse_weg(W, rho, 2.0), mse_profil(W, rho)
    p("   %-11s %6.2f   %2d dB    %.3f          %.2f dB       %.2f dB      | %s"
      % (name, snr, sl.WIENER_DB[w], mw * rho, verlust(mw, rho), verlust(mp, rho), "%.2f dB" % gem if gem else "-"))

p("\n   Lage des Weges (Leiterkanal, Matrix nach Es/N0): Naeherungsverlust in dB fuer Verzoegerung 0 / 1 / 2 / 4 / 6 / 7"
  " (nur Schaetzfehler; ISI fehlt im Modell - ISI-frei sind 0 ... 4 bei Vorzug 2 und Schutzzeit 4)")
for name, snr, _ in PUNKTE:
    rho = 10 ** (snr / 10)
    W = sl.W[wahl(snr)]
    p("   %-11s " % name + "  ".join("%.2f" % verlust(mse_weg(W, rho, dv), rho) for dv in (0, 1, 2, 4, 6, 7)))

p("\n   Mittelung von Hg ueber K Schlitze (ruhender Kanal, Phase je Schlitz ausgerichtet): Rauschen in Hg / K,")
p("   Matrix nach Es/N0 + 10 lg K aus den vier Auslegungen | exakte Wiener-Loesung fuer Es/N0*K (Grenze)")
p("   K = 1 / 2 / 4 / 7 (7 = Gleichgewicht eines Filters mit alpha = 1/4: Varianz alpha/(2-alpha))")
for name, snr, _ in PUNKTE:
    rho = 10 ** (snr / 10)
    a, b = [], []
    for K in (1, 2, 4, 7):
        W = sl.W[wahl(snr + 10 * np.log10(K))]
        a.append(verlust(mse_weg(W, rho * K, 2.0), rho))        # Fehler mit Rauschen 1/(2 rho K), Daten mit 1/rho
        b.append(verlust(mse_weg(w_exakt(rho * K), rho * K, 2.0), rho))
    p("   %-11s Weg(2): " % name + " / ".join("%.2f" % x for x in a) + " dB  | exakt " + " / ".join("%.2f" % x for x in b) + " dB")

# Rauschschaetzung
p("\n   Rauschschaetzung aus %d ungeraden Traegern: n0_dach/n0 ~ chi2(2*%d)/(2*%d) -> rel. Streuung 1/sqrt(%d) = %.3f"
  " (%.2f dB, Naeherung 4.34*0.213); ueber K Schlitze gemittelt 1/sqrt(%d K)"
  % (len(sl.ungerade), len(sl.ungerade), len(sl.ungerade), len(sl.ungerade), 1 / np.sqrt(len(sl.ungerade)),
     10 / np.log(10) / np.sqrt(len(sl.ungerade)), len(sl.ungerade)))

txt = "\n".join(aus) + "\n"
print(txt, end="")
with open(__file__.replace(".py", ".txt"), "w") as f:
    f.write(txt)
