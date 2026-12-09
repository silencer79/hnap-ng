# roh6.py AUFNAHME.txt.gz : Lage der zweiten Signalkopie. Je Symbol w = Summe der quadrierten, mit dem Kanal der ersten
# Referenz entzerrten Pilotwerte (das Vorzeichen der Piloten fällt heraus). Für Hauptsignal bei f und Kopie bei f + d mit
# Amplitude r hat w Linien bei 2f (1), 2f + d (2r) und 2f + 2d (r²). Ausgabe: die drei stärksten Linien je Datei.
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../.."))
import gzip, sys, numpy as np
sys.path.insert(0, HNAP_ROOT + '/ng/sim')
import schlitz_fest as sfm
FS, N, CP, SYM = 256000.0, 64, 4, 68
bl, cur = [], []
for l in gzip.open(sys.argv[1], 'rt'):
    if l.startswith('#'):
        if cur: bl.append(np.array(cur)); cur = []
        continue
    a, b = l.split()[:2]; cur.append(int(a) + 1j * int(b))
if cur: bl.append(np.array(cur))
REF = sfm.REF_A + 1j * sfm.REF_B; TR = np.array(sfm.TRAEGER); G = sfm.GERADE_I; PI = sfm.PILOT_I; kg = TR[G]
S = 0; n = 0
for x in bl:
    best = None
    for off in range(SYM):
        y = x[off:off + (len(x) - off) // SYM * SYM].reshape(-1, SYM)
        c = abs(np.sum(y[:, :CP] * np.conj(y[:, N:N + CP])))
        if best is None or c > best[1]: best = (off, c, y)
    y = best[2]
    Y = np.fft.fft(y[:, CP - sfm.RUECK:CP - sfm.RUECK + N], axis=1)[:, sfm.BIN]
    en = np.sum(np.abs(Y) ** 2, axis=1)
    H = Y[:, G] * np.conj(REF)[None, :]
    d = np.abs(np.sum(H[:, sfm.PAAR] * np.conj(H[:, sfm.PAAR + 1]), axis=1)) / np.maximum(en, 1.0) * (len(G) / len(sfm.PAAR))
    ms = [m for m in range(Y.shape[0]) if d[m] > 0.6 and en[m] > 0.3 * en.max()]
    if not ms: continue
    h = H[ms[0]]
    def an(k):
        i = np.where(kg == k)[0]
        return h[i[0]] if len(i) else 0.5 * (h[np.where(kg == k - 1)[0][0]] + h[np.where(kg == k + 1)[0][0]])
    hp = np.array([an(TR[p]) for p in PI])
    A = np.abs(Y[:, PI])
    gut = (A.min(axis=1) > 0.3 * np.median(A.mean(axis=1))) & (A.max(axis=1) < 1.5 * np.median(A.max(axis=1)))
    w = np.sum((Y[:, PI] * np.conj(hp)[None, :]) ** 2, axis=1)
    w = np.where(gut, w, 0)
    if gut.sum() < 60: continue
    w = w / np.sqrt(np.mean(np.abs(w[gut]) ** 2))
    S = S + np.abs(np.fft.fftshift(np.fft.fft(w * np.hanning(len(w)), 8192))) ** 2; n += 1
f = np.fft.fftshift(np.fft.fftfreq(8192, SYM / FS))
S = S / n
aus = []; T = S.copy()
for _ in range(4):
    k = int(np.argmax(T)); aus.append((f[k], T[k])); T[max(0, k - 60):k + 60] = 0
p0 = aus[0][1]
print('%s (%d Aufnahmen): Linien von w ' % (sys.argv[1], n) + ', '.join('%+.0f Hz (%.2f)' % (a, np.sqrt(b / p0)) for a, b in aus) +
      ' -> Hauptsignal bei %+.0f Hz, Kopie um %+.0f Hz daneben, also bei %+.0f Hz; Amplitude der Kopie %.2f' % (
          aus[0][0] / 2, aus[1][0] - aus[0][0], aus[0][0] / 2 + aus[1][0] - aus[0][0], np.sqrt(aus[1][1] / p0) / 2))
