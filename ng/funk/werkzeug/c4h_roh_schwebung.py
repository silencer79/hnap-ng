# roh5.py AUFNAHME.txt.gz : Schwebungsfrequenz der Pilotbeträge (Mittel der vier Piloten je Symbol, Referenz- und leere
# Symbole durch das Mittel ersetzt), je Aufnahme und im Mittel; dazu die Tiefe der Schwebung (min/max).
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
fr, tiefe = [], []
for x in bl:
    best = None
    for off in range(SYM):
        y = x[off:off + (len(x) - off) // SYM * SYM].reshape(-1, SYM)
        c = abs(np.sum(y[:, :CP] * np.conj(y[:, N:N + CP])))
        if best is None or c > best[1]: best = (off, c, y)
    y = best[2]
    Y = np.fft.fft(y[:, CP - sfm.RUECK:CP - sfm.RUECK + N], axis=1)[:, sfm.BIN]
    A = np.abs(Y[:, sfm.PILOT_I]); a = A.mean(axis=1)
    gut = (A.min(axis=1) > 0.3 * np.median(a)) & (A.max(axis=1) < 1.5 * np.median(A.max(axis=1)))
    if gut.sum() < 60: continue
    b = np.where(gut, a, a[gut].mean()) - a[gut].mean()
    S = np.abs(np.fft.rfft(b * np.hanning(len(b)), 4096)); f = np.fft.rfftfreq(4096, SYM / FS)
    k = np.argmax(S[20:]) + 20
    fr.append(f[k]); tiefe.append(np.percentile(a[gut], 95) / np.percentile(a[gut], 5))
fr = np.array(fr)
print('%s: %d Aufnahmen; Schwebung der Pilotbeträge Median %.0f Hz (10 %% %.0f, 90 %% %.0f); Verhältnis größter/kleinster Betrag %.2f' % (
    sys.argv[1], len(fr), np.median(fr), np.percentile(fr, 10), np.percentile(fr, 90), np.median(tiefe)))
