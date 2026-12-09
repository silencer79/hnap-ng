"""nachfuehrung.py - Schlitz-Empfaenger mit Vorwissen aus frueheren Schlitzen (Versuch in Gleitkomma, Grundlage fuer die
Kontextfilter in ng/fpga/schlitz_architektur.md Abschnitt 5). Baut auf schlitz.Schlitz auf; schlitz.Schlitz.empfange
bleibt der Vergleichsfall ohne Vorwissen.

Vorwissen je Verbindung (Kontext):
  df   Frequenzablage in Hz. Erster Schlitz: Haelftenschaetzung aus dem Referenzsymbol. Danach nur noch nachgefuehrt
       mit der Steigung a der Phasengeraden (rad je Symbol, eindeutig bis +-1882 Hz): df += g * a / (2 pi Tsym),
       g = max(1/(n+1), g_min) -> erst Mittelwert, dann Filter erster Ordnung.
  hg   Kanal auf den geraden Traegern, gemittelt. Vor dem Mitteln wird der alte Wert auf die gemeinsame Phase des
       neuen Referenzsymbols gedreht (die Phase zwischen zwei Schlitzen ist frei). Gleiches Gewicht g.
  n0   Rauschleistung je Zelle, gemittelt.
  v    Rauschanteil in hg gegenueber einer einzelnen Schaetzung (1 = eine Sendung); die Wiener-Matrix wird nach dem
       Signal-Rausch-Abstand der gemittelten Schaetzung gewaehlt (snr - 10 lg v).
  c    Grobaufsicht: Haelftenkorrelation des schon mit df gemischten Referenzsymbols, ueber die Schlitze gemittelt
       (eindeutig bis +-4000 Hz). Zeigt sie mehr als GROB_HZ Restablage, ist die Feinregelung auf einer Mehrdeutigkeit
       der Steigung (Abstand 1/Tsym = 3765 Hz) gelandet: Vorwissen verwerfen, der naechste Schlitz faengt neu an.
       Ohne diese Aufsicht bleiben bei Es/N0 um -2 dB 0,4 ... 0,9 % der Verbindungen dauerhaft falsch.
Phase im Schlitz: gerade = True wie schlitz.py (Steigung und Achsenabschnitt aus den Piloten dieses Schlitzes);
gerade = False nur der Achsenabschnitt (die Steigung steckt dann allein in df).
"""
import numpy as np

from schlitz import CP, FS, NFFT, NSYM, RAND, SYM

TSYM = SYM / FS
GROB_HZ = 1882.0                                       # halber Abstand der Mehrdeutigkeit der Steigung


class Kontext:
    def __init__(self, B, n_gerade):
        self.n = np.zeros(B, dtype=np.int64)           # Schlitze seit dem (Neu-)Anfang
        self.df = np.zeros(B)
        self.hg = np.zeros((B, n_gerade), dtype=np.complex128)
        self.n0 = np.zeros(B)
        self.v = np.ones(B)
        self.c = np.zeros(B, dtype=np.complex128)
        self.neu = 0                                   # Zahl der Neuanfaenge durch die Grobaufsicht


def empfange(sl, r, k, kanal_mitteln=True, gerade=True, g_min=0.25):
    """r (B, NSYM*SYM + 2*RAND) wie Schlitz.empfange; k Kontext (wird fortgeschrieben).
    Rueckgabe: entzerrte Datenzellen, Rauschleistung je Zelle nach der Entzerrung, gemessene Restablage in Hz."""
    B = r.shape[0]
    GERADE, UNGERADE, REF = sl.gerade, sl.ungerade, sl.ref
    start = RAND - sl.rueck
    anf = k.n == 0
    s0 = r[:, start + CP : start + CP + NFFT]
    c = np.sum(s0[:, 32:] * np.conj(s0[:, :32]), axis=1)
    k.df = np.where(anf, np.angle(c) / (2 * np.pi * 32) * FS, k.df)
    n = np.arange(r.shape[1])
    r = r * np.exp(-2j * np.pi * (k.df / FS)[:, None] * n[None, :])
    # Grobaufsicht am gemischten Signal (im Anfangsschlitz ist die Phase von c nach dem Mischen null: zaehlt nicht)
    c = c * np.exp(-2j * np.pi * 32 * k.df / FS)
    gc = np.maximum(1.0 / np.maximum(k.n, 1), g_min)
    k.c = np.where(anf, 0.0, (1 - gc) * k.c + gc * c)
    verloren = np.abs(np.angle(k.c)) / (2 * np.pi * 32) * FS > GROB_HZ
    sym = r[:, start : start + NSYM * SYM].reshape(B, NSYM, SYM)[:, :, CP:]
    Y = np.fft.fft(sym, axis=2) / sl.skal
    Hg = Y[:, 0, GERADE % NFFT] / REF
    n0 = np.mean(np.abs(Y[:, 0, UNGERADE % NFFT]) ** 2, axis=1)
    g = np.maximum(1.0 / (k.n + 1), g_min)
    if kanal_mitteln:
        dreh = np.sum(Hg * np.conj(k.hg), axis=1)
        dreh = dreh / np.maximum(np.abs(dreh), 1e-30)
        k.hg = np.where(anf[:, None], Hg, (1 - g[:, None]) * k.hg * dreh[:, None] + g[:, None] * Hg)
        k.n0 = np.where(anf, n0, (1 - g) * k.n0 + g * n0)
        k.v = np.where(anf, 1.0, (1 - g) ** 2 * k.v + g ** 2)
    else:
        k.hg, k.n0, k.v = Hg, n0, np.ones(B)
    hg, n0 = k.hg, k.n0
    snr = 10 * np.log10(np.maximum(np.mean(np.abs(hg) ** 2, axis=1) - k.v * n0 / 2.0, 1e-9) / n0) - 10 * np.log10(k.v)
    wahl = np.argmin(np.abs(snr[:, None] - np.array(sl.WIENER_DB)[None, :]), axis=1)
    H = np.empty((B, len(sl.traeger)), dtype=np.complex128)
    for w in range(len(sl.W)):
        sel = wahl == w
        if sel.any():
            H[sel] = hg[sel] @ sl.W[w].T
    z = np.sum(Y[:, 1:, sl.pilot % NFFT] * np.conj(H[:, None, sl.pi] * sl.pwert[None]), axis=2)
    a = np.angle(np.sum(z[:, 1:] * np.conj(z[:, :-1]), axis=1))
    m = np.arange(NSYM - 1)[None, :]
    b = np.angle(np.sum(z * np.exp(-1j * a[:, None] * m), axis=1))
    rest = np.angle(z * np.exp(-1j * (b[:, None] + a[:, None] * m)))
    w = np.abs(z)
    sw, swm, swmm = w.sum(1), (w * m).sum(1), (w * m * m).sum(1)
    swr, swmr = (w * rest).sum(1), (w * m * rest).sum(1)
    det = sw * swmm - swm ** 2
    a = a + (sw * swmr - swm * swr) / det
    b = b + (swmm * swr - swm * swmr) / det
    rest_hz = a / (2 * np.pi * TSYM)
    if gerade:
        phase = b[:, None] + a[:, None] * m
    else:
        phase = np.angle(np.sum(z, axis=1))[:, None] + 0.0 * m
    k.df = k.df + g * rest_hz
    k.n = np.where(verloren, 0, k.n + 1)
    k.neu += int(verloren.sum())
    Hs = H[:, None, sl.di] * np.exp(1j * phase)[:, :, None]
    gg = np.abs(Hs) ** 2
    ent = (Y[:, 1:, sl.daten % NFFT] * np.conj(Hs) / gg).reshape(B, -1)
    n0z = (n0[:, None, None] / gg).reshape(B, -1)
    return ent, n0z, rest_hz
