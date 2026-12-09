"""schlitz.py - in sich abgeschlossener Datenschlitz im Zeitraster von HNAP (256 kS/s, FFT 64, CP 4, 14 Symbole).

Aufbau (Entwurf 1):
  Traeger   -N ... -1 und +1 ... +N (Bandmitte frei); N = 20 im ersten Entwurf, N = 22 nach der Spektrumsrechnung
            (ergebnis/spektrum_form.txt: 44 Traeger mit Fenster und Tiefpass halten die Maske mit mehr Reserve als heute)
  Symbol 0  Referenzsymbol: nur die geraden Traeger, feste QPSK-Folge, Amplitude sqrt(2) -> im Zeitbereich zwei
            gleiche Haelften (Frequenzablage), Kanal und Zeitlage aus den geraden Traegern, Rauschen aus den ungeraden
  Symbol 1 ... 13  Daten; je Symbol NP Pilottraeger (feste Lage) fuer die gemeinsame Phase ueber den Schlitz
Empfaenger: FFT-Fenster um RUECK Abtastwerte in die Schutzzeit vorgezogen; Frequenzablage aus den Haelften des
Referenzsymbols, Korrektur im Zeitbereich; Kanal: Rampe entfernen, glaetten, auf alle Traeger interpolieren;
Phasengerade ueber die 13 Datensymbole aus den Piloten; Zellen entzerrt, Rauschleistung je Zelle mit 1/|H|^2.
"""
import numpy as np

NFFT, CP, NSYM = 64, 4, 14
SYM = NFFT + CP
FS = 256000.0
RAND = 8                                               # Abtastwerte vor und nach dem Schlitz im Empfangspuffer


def traeger(n_seite):
    """Traeger -n_seite ... -1, +1 ... +n_seite; dazu die geraden und die ungeraden"""
    t = np.array([k for k in range(-n_seite, n_seite + 1) if k != 0])
    return t, t[t % 2 == 0], t[t % 2 != 0]


def _skal(n_seite):
    return np.sqrt(NFFT) / np.sqrt(2.0 * n_seite / NFFT)   # mittlere Abtastleistung 1 bei Traegern mit Leistung 1


PILOTLAGE = {(20, 4): [-16, -6, 6, 16], (20, 2): [-11, 11], (22, 4): [-17, -6, 6, 17], (22, 2): [-12, 12],
             (23, 4): [-18, -6, 6, 18]}


def _prbs(n, start):
    """feste Bitfolge (LFSR x^9 + x^5 + 1)"""
    r = start & 0x1FF or 1
    aus = np.empty(n, dtype=np.int64)
    for i in range(n):
        b = ((r >> 8) ^ (r >> 4)) & 1
        r = ((r << 1) | b) & 0x1FF
        aus[i] = b
    return aus


def referenz(n_gerade):
    b = _prbs(2 * n_gerade, 0x155)
    return (1 - 2 * b[0::2]) + 1j * (1 - 2 * b[1::2])   # je gerader Traeger, |REF|^2 = 2


class Schlitz:
    WIENER_DB = (0.0, 8.0, 16.0, 24.0)                                 # Auslegungspunkte des Kanalfilters

    def __init__(self, n_pilot=4, rueck=2, glatt=0, tmax=6.0, n_seite=20):
        """glatt = 0: Kanalfilter nach Wiener fuer ein gleichverteiltes Verzoegerungsprofil 0 ... tmax Abtastwerte gegen
        den Fensteranfang (deckt Fensterlage +-2 und Wege bis 2 Abtastwerte); vier feste 40x20-Matrizen fuer 0, 8, 16
        und 24 dB, gewaehlt nach dem gemessenen Signal-Rausch-Abstand. Kein Entscheiden ueber einzelne Wege: bei 160 kHz
        Bandbreite sind Wege im Abstand eines Abtastwerts nicht trennbar.
        glatt > 0: einfacher Schaetzer (Rampe entfernen, ueber glatt gerade Traeger mitteln, linear interpolieren)."""
        self.n_pilot, self.rueck, self.glatt, self.n_seite = n_pilot, rueck, glatt, n_seite
        TRAEGER, GERADE, UNGERADE = traeger(n_seite)
        self.traeger, self.gerade, self.ungerade = TRAEGER, GERADE, UNGERADE
        self.ref = referenz(len(GERADE))
        self.skal = _skal(n_seite)

        def r(dk):
            x = dk * tmax / NFFT
            return np.exp(-1j * np.pi * x) * np.sinc(x)

        rpp = r(GERADE[:, None] - GERADE[None, :])
        rhp = r(TRAEGER[:, None] - GERADE[None, :])
        self.W = [rhp @ np.linalg.inv(rpp + (10 ** (-d / 10) / 2.0) * np.eye(len(GERADE))) for d in self.WIENER_DB]
        lage = PILOTLAGE[(n_seite, n_pilot)]
        self.pilot = np.array(lage, dtype=np.int64)
        self.daten = np.array([k for k in TRAEGER if k not in lage])
        self.zellen = (NSYM - 1) * len(self.daten)
        pb = _prbs((NSYM - 1) * n_pilot, 0x0B7).reshape(NSYM - 1, n_pilot)
        self.pwert = (1.0 - 2.0 * pb).astype(np.complex128)            # (13, NP) BPSK
        lage_in = {int(k): i for i, k in enumerate(TRAEGER)}
        self.pi = np.array([lage_in[int(k)] for k in self.pilot], dtype=np.int64)
        self.di = np.array([lage_in[int(k)] for k in self.daten], dtype=np.int64)

    # ---------------------------------------------------------------- Sender
    def sende(self, zellen):
        """zellen (B, self.zellen) komplex mit mittlerer Leistung 1 -> Zeitsignal (B, NSYM*SYM), mittlere Leistung 1"""
        B = zellen.shape[0]
        X = np.zeros((B, NSYM, NFFT), dtype=np.complex128)
        X[:, 0, self.gerade % NFFT] = self.ref
        X[:, 1:, self.daten % NFFT] = zellen.reshape(B, NSYM - 1, len(self.daten))
        X[:, 1:, self.pilot % NFFT] = self.pwert[None]
        x = np.fft.ifft(X, axis=2) * self.skal
        x = np.concatenate([x[:, :, -CP:], x], axis=2)
        return x.reshape(B, -1)

    # ---------------------------------------------------------------- Empfaenger
    def empfange(self, r, h_ideal=None, cfo_ideal=None, phase_schaetzen=False, phase_glatt=None):
        """r (B, NSYM*SYM + 2*RAND): der Schlitz wird ab Index RAND erwartet.
        h_ideal (B, 40): Kanal samt Phasenrampe des Fensters vorgegeben (Vergleichsfall); cfo_ideal in Hz ebenso.
        phase_schaetzen: die Phasengerade aus den Piloten auch dann anwenden, wenn Kanal und Ablage vorgegeben sind
        (Zerlegung des Schaetzverlusts, schlitz_zerlegung.py).
        phase_glatt: None = Phasengerade ueber den Schlitz. Zahl n >= 0: zusaetzlich die Abweichung jedes Symbols von
        der Geraden aus seinen Piloten, gemittelt ueber die Symbole m-n ... m+n (n = 0: jedes Symbol fuer sich) -
        gegen langsame Phasenschwankungen der Oszillatoren (Funkversuch 2026-11-27, ergebnis/funkversuch.txt).
        phase_glatt = -1: statt der Phasengeraden eine komplexe Gerade g(m) = g0 + g1 (m - 6) durch die Pilotsummen
        der 13 Symbole (kleinste Quadrate) - gleicht auch eine Betragsaenderung im Schlitz aus (Schwund).
        Rueckgabe: entzerrte Datenzellen (B, zellen), Rauschleistung je Zelle nach der Entzerrung (B, zellen) bezogen
        auf die geschaetzte Rauschleistung, Zeitlage in Abtastwerten (positiv = spaeter als erwartet), Ablage in Hz,
        geschaetzte Rauschleistung je Zelle."""
        B = r.shape[0]
        TRAEGER, GERADE, UNGERADE, REF = self.traeger, self.gerade, self.ungerade, self.ref
        start = RAND - self.rueck
        s0 = r[:, start + CP : start + CP + NFFT]
        if cfo_ideal is None:
            c = np.sum(s0[:, 32:] * np.conj(s0[:, :32]), axis=1)
            eps = np.angle(c) / (2 * np.pi * 32)                         # Zyklen je Abtastwert
        else:
            eps = np.full(B, cfo_ideal / FS)
        n = np.arange(r.shape[1])
        r = r * np.exp(-2j * np.pi * eps[:, None] * n[None, :])
        sym = r[:, start : start + NSYM * SYM].reshape(B, NSYM, SYM)[:, :, CP:]
        Y = np.fft.fft(sym, axis=2) / self.skal
        Hg = Y[:, 0, GERADE % NFFT] / REF                                # (B, 20)
        n0 = np.mean(np.abs(Y[:, 0, UNGERADE % NFFT]) ** 2, axis=1)      # Rauschen je Zelle
        nach = np.nonzero(np.diff(GERADE) == 2)[0]
        steig = np.angle(np.sum(Hg[:, nach + 1] * np.conj(Hg[:, nach]), axis=1)) / 2.0   # rad je Traeger
        tau = -steig * NFFT / (2 * np.pi) - self.rueck
        if h_ideal is not None:
            H = h_ideal
        elif self.glatt == 0:
            snr = 10 * np.log10(np.maximum(np.mean(np.abs(Hg) ** 2, axis=1) - n0 / 2.0, 1e-9) / n0)
            wahl = np.argmin(np.abs(snr[:, None] - np.array(self.WIENER_DB)[None, :]), axis=1)
            H = np.empty((B, len(TRAEGER)), dtype=np.complex128)
            for w in range(len(self.W)):
                sel = wahl == w
                if sel.any():
                    H[sel] = Hg[sel] @ self.W[w].T
        else:
            Hd = Hg * np.exp(-1j * steig[:, None] * GERADE[None, :])
            if self.glatt > 1:
                Hd = self._glaette(Hd)
            Hre = np.empty((B, len(TRAEGER)), dtype=np.complex128)
            for i, k in enumerate(TRAEGER):
                Hre[:, i] = _interp(GERADE, Hd, k)
            H = Hre * np.exp(1j * steig[:, None] * TRAEGER[None, :])
        # gemeinsame Phase als Gerade ueber die Datensymbole (ohne Entfaltung: erst Steigung, dann Achsenabschnitt)
        z = np.sum(Y[:, 1:, self.pilot % NFFT] * np.conj(H[:, None, self.pi] * self.pwert[None]), axis=2)   # (B, 13)
        a = np.angle(np.sum(z[:, 1:] * np.conj(z[:, :-1]), axis=1))
        m = np.arange(NSYM - 1)[None, :]
        b = np.angle(np.sum(z * np.exp(-1j * a[:, None] * m), axis=1))
        rest = np.angle(z * np.exp(-1j * (b[:, None] + a[:, None] * m)))  # klein, kein Umlauf
        w = np.abs(z)
        sw, swm, swmm = w.sum(1), (w * m).sum(1), (w * m * m).sum(1)
        swr, swmr = (w * rest).sum(1), (w * m * rest).sum(1)
        det = sw * swmm - swm ** 2
        a = a + (sw * swmr - swm * swr) / det
        b = b + (swmm * swr - swm * swmr) / det
        phase = b[:, None] + a[:, None] * m
        if phase_glatt is not None and phase_glatt >= 0:
            zr = z * np.exp(-1j * phase)                                  # Rest gegen die Gerade, je Symbol
            n = int(phase_glatt)
            cs = np.concatenate([np.zeros((B, 1), dtype=zr.dtype), np.cumsum(zr, axis=1)], axis=1)
            lo = np.maximum(np.arange(NSYM - 1) - n, 0)
            hi = np.minimum(np.arange(NSYM - 1) + n + 1, NSYM - 1)
            phase = phase + np.angle(cs[:, hi] - cs[:, lo])
        if h_ideal is not None and cfo_ideal is not None and not phase_schaetzen:
            phase = np.zeros_like(phase)                                  # Vergleichsfall: alles bekannt
        gm = np.exp(1j * phase)
        if phase_glatt is not None and phase_glatt < 0:
            # gemeinsame komplexe Verstaerkung je Symbol nach Abzug der Phasengeraden, darin eine Gerade
            gz = z * np.exp(-1j * phase) / np.sum(np.abs(H[:, self.pi]) ** 2, axis=1)[:, None]
            mm = np.arange(NSYM - 1) - (NSYM - 2) / 2.0
            g0 = gz.mean(axis=1)
            g1 = (gz * mm[None, :]).sum(axis=1) / np.sum(mm ** 2)
            gm = gm * (g0[:, None] + g1[:, None] * mm[None, :])
        Hs = H[:, None, self.di] * gm[:, :, None]                         # (B, 13, ND)
        g = np.abs(Hs) ** 2
        ent = (Y[:, 1:, self.daten % NFFT] * np.conj(Hs) / g).reshape(B, -1)
        n0z = (n0[:, None, None] / g).reshape(B, -1)
        return ent, n0z, tau, eps * FS, n0

    def _glaette(self, Hd):
        h = self.glatt // 2
        n = Hd.shape[1]
        cs = np.concatenate([np.zeros((Hd.shape[0], 1), dtype=Hd.dtype), np.cumsum(Hd, axis=1)], axis=1)
        aus = np.empty_like(Hd)
        for i in range(n):
            a, b = max(0, i - h), min(n, i + h + 1)
            aus[:, i] = (cs[:, b] - cs[:, a]) / (b - a)
        return aus


def _interp(xs, ys, x):
    """lineare Inter-/Extrapolation komplexer Stuetzwerte ys (B, n) an der Stelle x"""
    j = int(np.searchsorted(xs, x))
    if j < len(xs) and xs[j] == x:
        return ys[:, j]
    j0 = min(max(j - 1, 0), len(xs) - 2)
    t = (x - xs[j0]) / (xs[j0 + 1] - xs[j0])
    return ys[:, j0] * (1 - t) + ys[:, j0 + 1] * t


def kanal(x, rng, esn0_db, versatz=0, cfo_hz=0.0, wege=None, rueck=2, n_seite=20):
    """x (B, NSYM*SYM) Sendesignal -> (Empfangspuffer (B, n + 2*RAND), idealer Kanal je Traeger (B, 40) samt der
    Phasenrampe aus Fensterlage, Versatz und Wegverzoegerung).
    versatz: ganze Abtastwerte, um die der Schlitz spaeter (positiv) oder frueher eintrifft als erwartet.
    wege: Liste (Verzoegerung in ganzen Abtastwerten, Leistung); je Block Zufallsphasen, Summenleistung 1.
    Vor dem Schlitz ist Ruhe (Schutzsymbol), danach folgt ein fremdes Signal gleicher Leistung.
    Es/N0 gilt je Datenzelle (Zellenleistung 1)."""
    B, n = x.shape
    TRAEGER = traeger(n_seite)[0]
    danach = (rng.standard_normal((B, SYM)) + 1j * rng.standard_normal((B, SYM))) / np.sqrt(2)
    lang = np.concatenate([np.zeros((B, SYM), dtype=np.complex128), x, danach], axis=1)
    wege = wege or [(0, 1.0)]
    ges = sum(p for _, p in wege)
    y = np.zeros((B, lang.shape[1] + 16), dtype=np.complex128)
    Hk = np.zeros((B, len(TRAEGER)), dtype=np.complex128)
    for d, p in wege:
        if len(wege) > 1:
            a = np.sqrt(p / ges) * np.exp(2j * np.pi * rng.random(B))
        else:
            a = np.ones(B, dtype=np.complex128)
        y[:, d : d + lang.shape[1]] += a[:, None] * lang
        Hk += a[:, None] * np.exp(-2j * np.pi * TRAEGER[None, :] * (d + rueck + versatz) / NFFT)
    anf = SYM - RAND - versatz                                           # Schlitzanfang liegt in y bei SYM
    aus = y[:, anf : anf + n + 2 * RAND].copy()
    t = np.arange(aus.shape[1])
    aus *= np.exp(2j * np.pi * np.reshape(np.asarray(cfo_hz, dtype=np.float64), (-1, 1)) / FS * t[None, :])   # Zahl oder (B,)
    sig2 = 10 ** (-esn0_db / 10) * (NFFT / (2.0 * n_seite))                         # Rauschen je Abtastwert
    aus += np.sqrt(sig2 / 2) * (rng.standard_normal(aus.shape) + 1j * rng.standard_normal(aus.shape))
    return aus, Hk
