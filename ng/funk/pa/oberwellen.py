#!/usr/bin/env python3
"""oberwellen.py [BILD.png] - mit dem RTL-SDR nachsehen, ob die BS auf den Vielfachen ihrer Sendefrequenz abstrahlt.

Die BS muss dabei senden (am besten Volllast im DL). Ablauf:
  1. Bezug: Leistung des Nutzsignals bei 439,7 MHz (Stick-Verstärkung 15,7 dB).
  2. Je Vielfachem n (2, 3, 4) und je Stick-Verstärkung zwei Aufnahmen, einmal 450 kHz unter und einmal 450 kHz über
     n * 439,7 MHz abgestimmt. Ein echtes Signal wandert im Basisband von +450 nach -450 kHz, der Frequenzgang und
     das Rauschen des Sticks bleiben stehen: aus dem Verhältnis der beiden Spektren fällt beides heraus.
Ausgabe je Vielfachem: Signal über dem Rauschen des Sticks als Median (schmal = 176 kHz wie die Grundwelle, breit =
n * 176 kHz, außen = Kontrolle daneben) und die Nachweisgrenze gegen die Grundwelle (dBc), bezogen auf den Eingang
des Sticks. Die Streuung der Mediane liegt auf Frequenzen ohne Signal bei rund 0,05 bis 0,1 (Gegenprobe 2026-12-04),
deshalb gilt erst ein Buckel ab 0,1 über "außen" als gesehen. Der Empfangsweg (Antenne des Sticks, Abstrahlung der BS) ist bei den Vielfachen nicht bekannt - die dBc
gelten nur unter der Annahme, dass er dort so gut ist wie bei 439,7 MHz.
Zwei Verstärkungen: ein Signal, das erst im Stick entsteht (Verzerrung der starken Grundwelle), ändert seinen auf
den Eingang bezogenen Pegel mit der Verstärkung; ein echtes bleibt gleich.
"""
import os
import subprocess
import sys
import tempfile
import numpy as np

FS, F0, DELTA, B0 = 2.048e6, 439.7e6, 450e3, 176e3
N = 2048


def aufnahme(ordner, f, g, n=4096000):
    p = os.path.join(ordner, "a.bin")
    r = subprocess.run(["rtl_sdr", "-d", "1", "-f", str(int(f)), "-s", str(int(FS)), "-g", str(g), "-n", str(n), p],
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60, text=True)
    # "PLL not locked" meldet der Stick bei jedem Start einmal; es zählt nur nach dem Abstimmen
    if not os.path.exists(p) or os.path.getsize(p) < 2 * n * 0.9 or "PLL not locked" in r.stderr.split("Tuned to")[-1]:
        return None, 0.0
    d = np.fromfile(p, dtype=np.uint8)[2 * 1024000:]
    os.remove(p)
    voll = float(((d == 0) | (d == 255)).mean())
    y = (d[0::2].astype(np.float32) - 127.5) + 1j * (d[1::2].astype(np.float32) - 127.5)
    return y - y.mean(), voll


def dichte(y):
    """Leistung je 1-kHz-Stufe in LSB^2 (Summe = mittlere Leistung), Frequenzachse in Hz"""
    w = np.hanning(N).astype(np.float32)
    S = np.zeros(N)
    k = 0
    for s in range(0, len(y) - N, N // 2):
        S += np.abs(np.fft.fft(y[s:s + N] * w)) ** 2
        k += 1
    return np.fft.fftshift(S) / (k * N * (w ** 2).sum()), np.fft.fftshift(np.fft.fftfreq(N, 1 / FS))


def main():
    bild = sys.argv[1] if len(sys.argv) > 1 else None
    kurven = []
    with tempfile.TemporaryDirectory(dir=os.environ.get("PA_TMP")) as t:
        y, voll = aufnahme(t, F0 - DELTA, 15.7)
        P, f = dichte(y)
        p_f = P[np.abs(f - DELTA) <= 100e3].sum()
        bezug = 10 * np.log10(p_f) - 15.7
        print("Grundwelle 439,7 MHz: %.1f LSB Effektivwert im Kanal bei 15,7 dB, am Anschlag %.4f %%"
              % (np.sqrt(p_f), 100 * voll))
        for n in (2, 3, 4):
            for g in (49.6, 40.2):
                ya, va = aufnahme(t, n * F0 - DELTA, g)
                yb, vb = aufnahme(t, n * F0 + DELTA, g)
                if ya is None or yb is None:
                    print("%d. Vielfaches %.1f MHz, Stick %.1f dB: keine Aufnahme (Stick stimmt dort nicht ab)"
                          % (n, n * F0 / 1e6, g))
                    continue
                A, _ = dichte(ya)
                Bm, _ = dichte(yb)
                u = np.arange(-600, 601) * 1e3                       # Abstand vom Vielfachen, 1-kHz-Stufen
                ip = lambda S, x: np.interp(x, f, S)
                rp = ip(A, DELTA + u) / ip(Bm, DELTA + u)
                rm = ip(A, -DELTA + u) / ip(Bm, -DELTA + u)
                ok = (np.abs(DELTA + u) < 900e3) & (np.abs(-DELTA + u) < 900e3) & \
                     (np.abs(DELTA + u) > 15e3) & (np.abs(-DELTA + u) > 15e3)
                h = np.where(ok, np.sqrt(np.maximum(rp / rm, 1e-9)) - 1, np.nan)   # Signal / Rauschen je Stufe
                rausch = 0.5 * (ip(Bm, DELTA + u) + ip(A, -DELTA + u))             # Rauschen des Sticks je Stufe
                kurven.append((n, g, u, h))

                # Mediane statt Mittelwerte: schmale fremde Linien im Band sollen den Buckel nicht vortäuschen
                breite = min(0.5 * n * B0, 380e3)
                innen = np.nanmedian(h[ok & (np.abs(u) <= 0.5 * B0)])
                breit = np.nanmedian(h[ok & (np.abs(u) <= breite)])
                aussen = np.nanmedian(h[ok & (np.abs(u) >= breite + 30e3)])
                n_khz = np.nanmedian(rausch[ok])
                dbc = lambda sn, bw: 10 * np.log10(max(sn, 1e-9) * n_khz * bw / 1e3) - g - bezug
                linien = int(((h > 0.5) & ok & (np.abs(u) <= breite)).sum())
                print("%d. Vielfaches %.1f MHz, Stick %.1f dB (am Anschlag %.3f %%, Rauschen %.2f LSB): Signal/Rauschen "
                      "schmal %+.3f, breit %+.3f, aussen %+.3f; schmale Linien im Band auf %d kHz | "
                      "Nachweisgrenze (S/N 0,1 in 176 kHz) %.1f dBc%s"
                      % (n, n * F0 / 1e6, g, 100 * max(va, vb), np.sqrt(Bm.sum()), innen, breit, aussen, linien,
                         dbc(0.1, B0), "" if max(innen, breit) - aussen < 0.1 else
                         " | BUCKEL: schmal %.1f dBc, breit %.1f dBc" % (dbc(innen - aussen, B0),
                                                                        dbc(breit - aussen, 2 * breite))))
    if bild and kurven:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, len(kurven), figsize=(4.2 * len(kurven), 3.2), squeeze=False)
        for a, (n, g, u, h) in zip(ax[0], kurven):
            gl = np.convolve(np.nan_to_num(h), np.ones(21) / 21, mode="same")
            a.plot(u / 1e3, gl, color="#257de0", linewidth=1.2)
            a.axhline(0, color="#c2c2c2", linewidth=0.8)
            a.axvspan(-0.5 * n * B0 / 1e3, 0.5 * n * B0 / 1e3, color="#f1f1f1")
            a.set_title("%d x 439,7 MHz, Stick %.1f dB" % (n, g), fontsize=9)
            a.set_xlabel("Abstand vom Vielfachen (kHz)", fontsize=8)
            a.set_ylabel("Signal / Rauschen des Sticks", fontsize=8)
        fig.tight_layout()
        fig.savefig(bild, dpi=110)


if __name__ == "__main__":
    main()
