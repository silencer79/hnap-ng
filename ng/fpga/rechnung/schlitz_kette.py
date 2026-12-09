"""schlitz_kette.py - deterministische Kennzahlen fuer den Schlitz-Architekturentwurf (keine Simulation).

  A  Max-Log-Softwerte ohne Division: LLR = s * (alpha * x + beta * G) mit x = Re/Im(Y conj(H) e^{-j phi}),
     G = A * |H|^2 (A = halber Stufenabstand der Achse), s = 1/(A n0)... gegen qam.QAM.demoduliere(y/H, n0/|H|^2)
     mit festen Pruefzellen (Startwert 1, 4000 Zellen je Modulation - ein Vergleich, keine Fehlerratenmessung);
     Tabellengroesse (Harter Index b, Bit k) -> (alpha, beta), groesste Betraege.
  B  Sender: Zellwerte im Format s20.8 (I16-Einheiten wie fpga tx.FMT_M1) mit g_data = 1/sqrt(44).
  C  Sendetiefpass G33 (Kaiser 40 dB, 33 Abgriffe bei 256 kS/s, Durchlassrand Randtraeger + 2 kHz) fuer 44 Traeger:
     Koeffizienten aus ng/sim/spektrum_form.kaiser_tp, Quantisierung s18, Daempfung, Ueberhoehung, Aufwand.
  D  Skalierungen ohne Teiler: Frequenzwort aus der Haelftenkorrelation, Zeitlage in 1/8, Feinablage aus der Steigung.
  E  Speicher (Zellpuffer, Softpuffer, Kanal) und Taktbudget je Symbol und Schlitz (Latenzen aus fpga/docs/ARCHITEKTUR.md).
Ausgabe: schlitz_kette.txt daneben.
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../.."))
import sys
import numpy as np

sys.path.insert(0, HNAP_ROOT + "/ng/sim")
import qam  # noqa: E402
import spektrum_form  # noqa: E402
import stufen  # noqa: E402

aus = []
p = aus.append

# ------------------------------------------------------------------ A  Max-Log ohne Division
p("A  Max-Log-Softwerte ohne Division (je Achse, Gray-PAM nach qam.py)")
rng = np.random.default_rng(1)
for qm in (2, 4, 6, 8):
    Q = qam.QAM(qm)
    m = Q.m
    L = 1 << m
    lv = Q.pegel                                   # Pegel je Bitmuster
    A = np.min(np.abs(lv))                         # halber Abstand = kleinster Betrag
    c = np.round(lv / A).astype(int)               # ungerade ganze Zahlen
    order = np.argsort(c)                          # Muster nach Pegel
    cs = c[order]
    # Tabelle: harter Index b (0..L-1 nach Pegel aufsteigend), Bit k -> naechster Pegel mit anderem Bitwert
    tab_a, tab_b = np.zeros((L, m), dtype=int), np.zeros((L, m), dtype=int)
    for b in range(L):
        mh = order[b]
        for k in range(m):
            bh = Q.bit[k][mh]
            kand = [j for j in range(L) if Q.bit[k][order[j]] != bh]
            j = min(kand, key=lambda j: abs(cs[j] - cs[b]))
            cn = cs[j]
            # LLR*n0/A^... : (d1 - d0)/n0 mit d = (u - A c)^2, u = x/g; mal g:
            # g[(u - A c_n)^2 - (u - A c_h)^2] = -2 x A (c_n - c_h) + A^2 g (c_n^2 - c_h^2)
            sgn = 1 if bh == 0 else -1             # LLR > 0 = Bit 0: d1 - d0; ist der harte Punkt Bit 0, so ist n Bit 1
            tab_a[b, k] = sgn * (-2 * (cn - cs[b]))
            tab_b[b, k] = sgn * (cn * cn - cs[b] * cs[b])
    # Pruefung gegen qam.demoduliere
    n = 4000
    h = (rng.standard_normal(n) + 1j * rng.standard_normal(n)) / np.sqrt(2)
    bits = rng.integers(0, 2, n * qm)
    s = Q.moduliere(bits[None, :])[0]
    n0 = 0.3
    y = h * s + np.sqrt(n0 / 2) * (rng.standard_normal(n) + 1j * rng.standard_normal(n))
    g = np.abs(h) ** 2
    ref = Q.demoduliere((y / h)[None, :], (n0 / g)[None, :])[0].astype(np.float64)
    z = y * np.conj(h)
    Gs = A * g
    llr = np.empty(n * qm)
    for ax, x in ((0, z.real), (1, z.imag)):
        # harter Index ohne Division: Zahl der Schwellen 2A g * (t), t = -(L/2-1) ... (L/2-1), mit x > Schwelle
        thr = np.arange(-(L // 2 - 1), L // 2) * 2.0
        b = np.sum(x[:, None] > thr[None, :] * Gs[:, None], axis=1)
        for k in range(m):
            v = (tab_a[b, k] * x + tab_b[b, k] * Gs) * A / n0
            llr[ax + 2 * k :: qm] = v
    err = np.max(np.abs(llr - ref)) / np.max(np.abs(ref))
    p("  Qm %d: L = %2d Pegel je Achse, A = %.5f, Tabelle %2d x %d Eintraege, max|alpha| = %3d (%d bit), max|beta| = %3d (%d bit),"
      " rel. Abweichung zu qam.py %.1e"
      % (qm, L, A, L, m, np.max(np.abs(tab_a)), int(np.ceil(np.log2(np.max(np.abs(tab_a)) + 1))) + 1,
         np.max(np.abs(tab_b)), int(np.ceil(np.log2(np.max(np.abs(tab_b)) + 1))) + 1, err))
p("  Schwellen des harten Index: x > (2t) * G, t = -(L/2-1) ... L/2-1 (ganzzahlige Vielfache von 2G, nur Schieben/Addieren)")
p("  Schreibadresse nach dem Bitverschachteler (nrldpc.py:113-116): Bit i der Zelle j -> e = i * 520 + j")
for nr in (0, 4, 8, 14):
    qm_, k_, e_ = stufen.groessen(nr)
    p("    Stufe %2d: Qm %d, E = %d = %d x 520, k = %d" % (nr, qm_, e_, qm_, k_))

# ------------------------------------------------------------------ B  Sender
p("\nB  Sender, Zellwerte s20.8 in I16-Einheiten (Vorbild fpga ARCHITEKTUR.md:754 mit g_data = 1/sqrt(40))")
for nt in (40, 44):
    gd = 1 / np.sqrt(nt)
    p("  %d Traeger: g_data = 1/sqrt(%d) -> Einheitszelle %d (s20.8), Pilot/Referenzachse +-%d" % (nt, nt, round(gd * 8196 * 256), round(gd * 8196 * 256)))
gd = 1 / np.sqrt(44)
q8 = qam.QAM(8)
p("  256QAM groesste Achse %.4f -> %d < 2^19 = %d" % (np.max(q8.pegel), round(np.max(q8.pegel) * gd * 8196 * 256), 1 << 19))
p("  Referenzsymbol: 22 gerade Traeger, je Komponente +-1 (|REF|^2 = 2), Zeitbereich-Leistung wie ein Datensymbol (22*2 = 44)")

# ------------------------------------------------------------------ C  Tiefpass G33
p("\nC  Sendetiefpass G33 fuer N = 22 (spektrum_form.kaiser_tp, Regel 'rand', Randtraeger 88 kHz)")
h, fc, fp, t = spektrum_form.kaiser_tp(33, 256e3, "rand", 22 * 4.0)
import scipy.signal as ss  # noqa: E402
for bits in (18, 16, 12):
    f = bits - 1 - int(np.ceil(np.log2(np.max(np.abs(h)))))
    hq = np.round(h * 2.0 ** f) / 2.0 ** f
    _, H = ss.freqz(hq, worN=[0.0, 88e3, 100e3, 120e3], fs=256e3)
    _, H0 = ss.freqz(h, worN=[100e3, 120e3], fs=256e3)
    p("  s%d (F = %d): |H| bei 0 / 88 / 100 / 120 kHz = %.3f / %.2f / %.1f / %.1f dB (ungerundet 100 kHz %.1f, 120 kHz %.1f dB)"
      % (bits, f, 20 * np.log10(abs(H[0])), 20 * np.log10(abs(H[1])), 20 * np.log10(abs(H[2])), 20 * np.log10(abs(H[3])),
         20 * np.log10(abs(H0[0])), 20 * np.log10(abs(H0[1]))))
p("  fp = %.1f kHz, fc = %.1f kHz, Uebergang %.1f kHz; max|h| = %.4f, Summe |h| = %.4f (Ueberhoehung im ungluecklichsten Fall %.2f dB)"
  % (fp / 1e3, fc / 1e3, t / 1e3, np.max(np.abs(h)), np.sum(np.abs(h)), 20 * np.log10(np.sum(np.abs(h)))))
p("  symmetrisch: %d verschiedene Koeffizienten; Gruppenlaufzeit 16 Abtastwerte = 62,5 us" % (len(h) // 2 + 1))
p("  Produkte: ungefaltet 33 je Komponente und Abtastwert = %.2f M/s je Komponente, %.2f M/s zusammen;"
  " gefaltet (Voraddierer) 17 = %.2f M/s zusammen" % (33 * 256e3 / 1e6, 2 * 33 * 256e3 / 1e6, 2 * 17 * 256e3 / 1e6))
p("  ein DSP48 bei 100 MHz: 66 Produkte je Abtastwert (ungefaltet, I und Q nacheinander) gegen 390 Takte je Abtastwert"
  " bzw. 128 (CPS_MIN)")
p("  Fenster W = 1 (spektrum_form.fenster(1) = %.3f): Abtastwert 0 des Symbols m = 0.5 x_m[60] + 0.5 x_{m-1}[0]"
  % spektrum_form.fenster(1)[0])

# ------------------------------------------------------------------ D  Skalierungen
p("\nD  Skalierungen ohne Teiler (CORDIC-Phase s18, 2^18 = 2 pi; NCO-Frequenzwort u32, 2^32 = 2 pi je Abtastwert)")
p("  Ablage: eps = arg(c)/(2 pi 32) Zyklen je Abtastwert -> dtheta = p18 * 2^32 / (2^18 * 32) = p18 << 9;"
  " eindeutig bis +-%.0f Hz" % (256e3 / 64))
p("  Zeitlage: tau = -(arg/2) * 64/(2 pi) - 2 = -p18 / 2^13 - 2 Abtastwerte = -(p18 >> 10) - 16 in 1/8; Bereich %.0f ... %.0f"
  % (-(2 ** 17) / 2 ** 13 - 2, (2 ** 17) / 2 ** 13 - 2))
fd = 256e3 / 68
p("  Feinablage aus der Steigung a der Phasengerade (rad je Symbol, 68 Abtastwerte): df = a/(2 pi) * %.2f Hz;"
  " eindeutig bis +-%.0f Hz; dtheta = a18 * 2^14 / 68 (Konstante 2^14/68 = %.3f)" % (fd, fd / 2, 2 ** 14 / 68))
p("  Matrixwahl ohne Logarithmus: (P - n0/2) gegen n0 * 10^(4/10, 12/10, 20/10) = n0 * %.3f / %.3f / %.1f"
  % (10 ** 0.4, 10 ** 1.2, 10 ** 2.0))
de = 2 * np.pi * 300 * 68 / 256e3
p("  Restablage 300 Hz dreht je Symbol um %.3f rad; ICI-Leistung (pi d)^2/3 bei d = 300/4000: %.1f dB"
  % (de, 10 * np.log10((np.pi * 300 / 4000) ** 2 / 3)))
# Streuung der Ablageschaetzung aus ng/sim/ergebnis/schlitz.txt:14-22 (Teil D, gemessen mit 40 Traegern), linear in dB
# zwischen den Messpunkten interpoliert; Arbeitspunkte = Es/N0 bei 1 % aus ng/sim/ergebnis/leiter.txt:4,6,13,16
D_SNR = [-4.0, -2.0, 0.0, 2.0, 6.0, 10.0, 15.0, 20.0, 25.0]
D_HZ = [989.6, 609.4, 390.4, 281.4, 157.8, 95.5, 50.5, 28.2, 16.1]
for name, snr in (("QPSK 1/5", -0.31), ("QPSK 1/2", 2.78), ("64QAM 3/4", 16.48), ("256QAM 3/4", 21.50)):
    df = float(np.interp(snr, D_SNR, D_HZ))
    ici = (np.pi * df / 4000) ** 2 / 3
    p("  ICI-Naeherungsverlust %-10s Es/N0 %6.2f dB, Ablagestreuung %5.1f Hz (interpoliert): %.2f dB"
      % (name, snr, df, 10 * np.log10(1 + 10 ** (snr / 10) * ici)))

# ------------------------------------------------------------------ E  Speicher und Takte
p("\nE  Speicher")
p("  Zellpuffer: 13 x 40 = %d Zellen z = Y conj(H), 2 x s18 = 36 bit -> 1K x 36 = 1 RAMB36 (Platz fuer SE0-SE3: 4 x 40 = 160)"
  % (13 * 40))
for w in (6, 5, 8):
    lin = 2 * 4160 * w
    blk = 2 * 8192 * w
    p("  Softpuffer %d bit, 2 Baenke: linear 2 x 4160 = %d bit (%.2f RAMB36, Tiefe 8320 > 8192); Adresse {i, j} 2 x 8192 = %d bit (%.2f RAMB36)"
      % (w, lin, lin / 36864, blk, blk / 36864))
p("  heute: 2 x 4096 x 8 = 65536 bit = 2 RAMB36 (fpga/rtl/hnap_softbuf.v:4,23)")
p("  Kanal je Kontext: 44 x 36 bit (H) + 22 x 36 bit (gemitteltes Hg) = 66 Worte; Kontext-RAM heute 16 x 64 x 36 bit")

p("\nE  Taktbudget (100 MHz, 26 562 Takte je Symbol; CPS_MIN 8 704); Latenzen ARCHITEKTUR.md:688,806,808-809,1198")
LAD, LADFFT, VEC, ROT, DIV17 = 454, 937, 25, 27, 42
ref = [("Rohfenster laden (job_fft = 0)", LAD), ("Haelftenkorrelation 32 kompl. Produkte (im Strom)", 10),
       ("CORDIC Vektor -> dtheta", VEC), ("Fenster mischen + FFT", LADFFT),
       ("Hg, n0, P im FFT-Ausgabestrom (64 Werte)", 64), ("Steigungskorrelation 20 kompl. Produkte (1 DSP, 4 Takte)", 80),
       ("CORDIC Vektor -> Zeitlage", VEC), ("Matrixwahl", 10), ("Hg drehen 22 x 4 Produkte (2 DSP)", 44),
       ("V x Hg: 44 x 22 x 2 Produkte (2 DSP)", 968 + 10), ("H drehen 44 x 4 (2 DSP)", 88), ("|H|^2 je Traeger", 44)]
dat = [("Fenster mischen + FFT", LADFFT), ("z = Y conj(H), 44 x 4 Produkte (2 DSP)", 88), ("Pilotsummen z[m]", 8)]
end = [("a: CORDIC Vektor", VEC), ("b: 13 Drehungen + Vektor", 13 * ROT + VEC), ("Rest: 13 Drehungen + 13 Vektor", 13 * (ROT + VEC)),
       ("gewichtete Summen", 40), ("2 Divisionen (hnap_divu FRAC 17)", 2 * DIV17), ("13 Dreher c_m (CORDIC)", 13 * ROT)]
for titel, liste in (("Referenzsymbol", ref), ("Datensymbol", dat), ("Schlitzende Phasengerade", end)):
    s = sum(v for _, v in liste)
    p("  %s: %d Takte = %.1f %% eines Symbols (%.0f %% bei CPS_MIN)" % (titel, s, 100 * s / 26562.5, 100 * s / 8704))
    for n_, v in liste:
        p("      %-55s %5d" % (n_, v))
for qm in (2, 4, 6, 8):
    t = 520 * (qm + 3)
    p("  Demapper-Durchlauf Qm %d: 520 x (Qm + 3) = %d Takte (Drehen 2, Skalieren 1, je Softwert 1)" % (qm, t))
s_end = sum(v for _, v in end)
p("  Softpuffer voll nach Ende Symbol 13: FFT %d + Rest Datensymbol 96 + Phasengerade %d + Demapper %d = %d Takte = %.2f Symbole"
  % (LADFFT, s_end, 520 * 11, LADFFT + 96 + s_end + 520 * 11, (LADFFT + 96 + s_end + 520 * 11) / 26562.5))

txt = "\n".join(aus) + "\n"
print(txt, end="")
with open(__file__.replace(".py", ".txt"), "w") as f:
    f.write(txt)
