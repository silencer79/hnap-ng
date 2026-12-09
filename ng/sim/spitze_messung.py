#!/usr/bin/env python3
"""spitze_messung.py - Spitzenbegrenzung im Sender, Rechnung an der NG-Wellenform (Auftrag Kevin 2026-12-03)

Sendesignal aus dem bitgenauen Modell (schlitz_fest.Sender: Zellen, IFFT, Fenster W1), dann Tiefpass G33 und der
Ratenwandler x8 (fir129) wie im Geraet. Gemessen wird am Ausgang bei 2,048 MS/s, also das, was der Sendeverstaerker
sieht:
  - Spitze zu Mittel (Leistung, die mit Wahrscheinlichkeit 1e-3 / 1e-4 ueberschritten wird, und groesster Wert),
  - Stoerung im Kanal (Fehler auf den 44 Traegern der Datensymbole gegen das unbegrenzte Signal),
  - Schultern (Leistungsdichte neben dem Kanal gegen die Dichte im Kanal).
Bauformen:
  A  Betrag begrenzen vor dem Tiefpass G33 bei 256 kS/s (der Tiefpass filtert den Fehler mit)
  C  Spitzen bei 2,048 MS/s mit einem bandbegrenzten Impuls abziehen (Festkommamodell spitze_fest.py = ng_spitze.v)
Aufruf: python3 spitze_messung.py [SCHLITZE] [QM]
"""
import os
import sys
import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import schlitz_fest as sf                                                    # noqa: E402

FIR = os.path.join(HIER, "..", "..", "fpga_ng", "rtl", "rom", "fir129.hex")
FS8 = 2048000.0


def fir129():
    w = []
    for z in open(FIR):
        z = z.split("//")[0].strip()
        if z:
            v = int(z, 16)
            w.append(v - 65536 if v >= 32768 else v)
    assert len(w) == 129
    return np.array(w, dtype=np.float64) / 16384.0


def tiefpass(v):
    """G33 wie Sender.tiefpass, ohne Saettigung, komplex (B, N) -> (B, N + 32)"""
    h = sf.g33().astype(np.float64) / (1 << sf.F_G33)
    aus = np.zeros((v.shape[0], v.shape[1] + len(h) - 1), dtype=np.complex128)
    for k, c in enumerate(h):
        aus[:, k:k + v.shape[1]] += c * v
    return aus


def hoch8(v, c):
    z = np.zeros((v.shape[0], v.shape[1] * 8), dtype=np.complex128)
    z[:, ::8] = v
    return np.stack([np.convolve(r, c) for r in z])


def begrenze(v, a):
    m = np.abs(v)
    g = np.where(m > a, a / np.maximum(m, 1e-9), 1.0)
    return np.round((v * g).real) + 1j * np.round((v * g).imag)


def kern(bw=176e3, halb=64, beta=7.0):
    n = np.arange(-halb, halb + 1)
    k = np.sinc(bw * n / FS8) * np.kaiser(2 * halb + 1, beta)
    return k / k[halb]


def abziehen(y, a, k, durchgaenge=2):
    y = y.copy()
    halb = len(k) // 2
    for _ in range(durchgaenge):
        m = np.abs(y)
        d = np.zeros_like(y)
        gipfel = (m > a) & (m >= np.roll(m, 1, axis=1)) & (m > np.roll(m, -1, axis=1))
        d[gipfel] = y[gipfel] * (1.0 - a / m[gipfel])
        for b in range(y.shape[0]):
            y[b] -= np.convolve(d[b], k)[halb:halb + y.shape[1]]
    return y


def traeger(nach, versatz):
    """Datensymbole 1...13 eines Stroms bei 256 kS/s (Beginn des Schlitzes bei versatz) -> (B, 13, 44)"""
    B = nach.shape[0]
    idx = versatz + (np.arange(1, sf.NSYM)[:, None] * sf.SYM + sf.CP + np.arange(sf.NFFT)[None])
    X = np.fft.fft(nach[:, idx], axis=-1)
    return X[:, :, np.array(sf.BIN)[np.arange(sf.NT)]] if hasattr(sf, "BIN") and len(sf.BIN) == sf.NT \
        else X[:, :, [k % sf.NFFT for k in sf.TRAEGER]]


def dichte(y, nfft=4096):
    w = np.hanning(nfft)
    P = np.zeros(nfft)
    n = 0
    for r in y:
        for s in range(0, len(r) - nfft, nfft // 2):
            P += np.abs(np.fft.fft(r[s:s + nfft] * w)) ** 2
            n += 1
    return np.fft.fftshift(P / n), np.fft.fftshift(np.fft.fftfreq(nfft, 1 / FS8))


def band(P, f, lo, hi):
    m = (np.abs(f) >= lo) & (np.abs(f) < hi)
    return 10 * np.log10(P[m].mean())


def messe(name, y8, ref_tr, kanal_tr, basis=None):
    akt = y8[:, 8 * 16 + 64 + 8 * 68:8 * 16 + 64 + 8 * 68 * 13]              # ohne Ein- und Ausschwingen
    p = np.abs(akt) ** 2
    mittel = p.mean()
    s = np.sort(p.ravel())
    q = lambda w: 10 * np.log10(s[int(len(s) * (1 - w))] / mittel)
    P, f = dichte(akt)
    k = band(P, f, 10e3, 80e3)
    evm = 10 * np.log10((np.abs(kanal_tr - ref_tr) ** 2).sum() / (np.abs(ref_tr) ** 2).sum()) if kanal_tr is not None \
        else float("-inf")
    z = dict(name=name, mittel=10 * np.log10(mittel), p3=q(1e-3), p4=q(1e-4), pmax=10 * np.log10(s[-1] / mittel),
             evm=evm, s100=band(P, f, 96e3, 110e3) - k, s120=band(P, f, 110e3, 130e3) - k,
             s150=band(P, f, 135e3, 170e3) - k, s250=band(P, f, 200e3, 300e3) - k, s500=band(P, f, 400e3, 600e3) - k)
    d = z["mittel"] - basis["mittel"] if basis else 0.0
    print("%-22s Mittel %+5.2f dB | Spitze/Mittel 1e-3 %5.2f  1e-4 %5.2f  max %5.2f dB | Stoerung %6.1f dB | "
          "Schulter 100k %6.1f  120k %6.1f  150k %6.1f  250k %6.1f  500k %6.1f dB"
          % (name, d, z["p3"], z["p4"], z["pmax"], z["evm"], z["s100"], z["s120"], z["s150"], z["s250"], z["s500"]))
    return z


def main():
    import spitze_fest as sp
    B = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    qm = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    rng = np.random.default_rng(20261203)
    S = sf.Sender()
    a = S.sende(qm, rng.integers(0, 2, (B, sf.ZELLEN * qm)), tiefpass=False)
    vor = a["vor_i"].astype(np.float64) + 1j * a["vor_q"].astype(np.float64)
    c = fir129()
    eff = np.sqrt((np.abs(vor[:, 68:68 * 13]) ** 2).mean())
    nach0 = tiefpass(vor)
    ref = traeger(nach0, 16)
    y0 = np.round(hoch8(nach0, c).real) + 1j * np.round(hoch8(nach0, c).imag)
    eff8 = np.sqrt((np.abs(y0[:, 8 * 100:8 * 800]) ** 2).mean())
    print("Schlitze %d, Qm %d, Effektivwert vor dem Tiefpass %.0f, am Ausgang des Ratenwandlers %.0f (Bezug %d), "
          "groesster Betrag %.0f" % (B, qm, eff, eff8, sp.BEZUG, np.abs(y0).max()))
    basis = messe("ohne Begrenzung", y0, ref, ref)
    print("--- Bauform A: Betrag begrenzen vor dem Tiefpass G33 (256 kS/s)")
    for db in (7.0, 6.0, 5.0):
        na = tiefpass(begrenze(vor, eff * 10 ** (db / 20)))
        messe("A %.1f dB" % db, hoch8(na, c), ref, traeger(na, 16), basis)
    print("--- Bauform C, Festkommamodell spitze_fest (Impulse abziehen bei 2,048 MS/s, 81 Abgriffe, %d Erzeuger)"
          % sp.N_ERZ)
    k = sp.kern()
    for db in (9.0, 8.5, 8.0, 7.5, 7.0, 6.5, 6.0, 5.5, 5.0):
        tab = sp.tafel_db(db)
        y = np.zeros_like(y0)
        ng = nv = 0
        for b in range(B):
            oi, oq, g, v = sp.begrenze(y0[b].real.astype(np.int64), y0[b].imag.astype(np.int64), tab, k)
            y[b, :-sp.VERZ] = oi[sp.VERZ:] + 1j * oq[sp.VERZ:]
            ng += g
            nv += v
        messe("C %.1f dB" % db, y, ref, traeger(y[:, 64::8], 16), basis)
        print("%22s Gipfel je 1000 Werte %.2f, verworfen %d von %d" % ("", 1000.0 * ng / y0.size, nv, ng))


if __name__ == "__main__":
    main()
