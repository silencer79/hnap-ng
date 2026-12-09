#!/usr/bin/env python3
"""traeger.py [STICK-VERSTAERKUNG] - Trägerrest (Durchschlag des Sende-LO) der BS mit dem RTL-SDR messen.

Nimmt 3 s bei 439,6 MHz auf (100 kHz neben der Sendefrequenz, damit der Gleichanteil des Sticks nicht stört) und
vergleicht die Linie in der Kanalmitte mit der Leistung des Signals in den am stärksten belegten 10 ms.
Ausgabe: Träger in dB gegen das voll belegte Signal (dBc) und in LSB.
"""
import os
import subprocess
import sys
import tempfile
import numpy as np

FS, F_BS, F_STICK = 2.048e6, 439.7e6, 439.6e6


def main():
    g = sys.argv[1] if len(sys.argv) > 1 else "15.7"
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "a.bin")
        subprocess.run(["rtl_sdr", "-d", "1", "-f", str(int(F_STICK)), "-s", str(int(FS)), "-g", g, "-n", str(int(4 * FS)), p],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
        d = np.fromfile(p, dtype=np.uint8)
    y = ((d[0::2].astype(np.float32) - 127.5) + 1j * (d[1::2].astype(np.float32) - 127.5))[int(FS):]
    n = np.arange(len(y))
    z = y * np.exp(-2j * np.pi * (F_BS - F_STICK) * n / FS)          # BS-Mitte nach 0
    N = 1 << 16
    w = np.hanning(N)
    f = np.fft.fftshift(np.fft.fftfreq(N, 1 / FS))
    kan = (np.abs(f) > 10e3) & (np.abs(f) < 85e3)
    mit = np.abs(f) < 3e3
    P, voll = np.zeros(N), 0.0
    for s in range(0, len(z) - N, N // 2):
        S = np.fft.fftshift(np.abs(np.fft.fft(z[s:s + N] * w)) ** 2)
        P += S
        voll = max(voll, S[kan].sum())
    k = P[mit].argmax()
    stuecke = len(range(0, len(z) - N, N // 2))
    traeger = P[mit][max(k - 3, 0):k + 4].sum() / stuecke
    skala = (w ** 2).sum() * N                                       # Leistung einer Linie -> LSB^2 je Wert
    print("Träger bei %+.0f Hz: %.1f dBc gegen das voll belegte Signal, %.2f LSB (Signal voll belegt %.1f LSB, im Mittel "
          "%.1f LSB), Stick %s dB" % (f[mit][k], 10 * np.log10(traeger / (voll * 176.0 / 150.0)),
                                     np.sqrt(traeger / skala * N), np.sqrt(voll * 176.0 / 150.0 / skala * N),
                                     np.sqrt(P[kan].sum() / stuecke * 176.0 / 150.0 / skala * N), g))


if __name__ == "__main__":
    main()
