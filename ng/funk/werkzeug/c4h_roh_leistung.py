# roh7.py AUFNAHME.txt.gz NAME : mittlere Leistung, Leistung der stärksten Symbole und ob Referenzsymbole des DL erkennbar sind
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
REF = sfm.REF_A + 1j * sfm.REF_B; G = sfm.GERADE_I
pm, pk, nr, dm = [], [], 0, []
for x in bl:
    best = None
    for off in range(SYM):
        y = x[off:off + (len(x) - off) // SYM * SYM].reshape(-1, SYM)
        c = abs(np.sum(y[:, :CP] * np.conj(y[:, N:N + CP])))
        if best is None or c > best[1]: best = (off, c, y)
    y = best[2]
    Y = np.fft.fft(y[:, CP - sfm.RUECK:CP - sfm.RUECK + N], axis=1)[:, sfm.BIN]
    en = np.sum(np.abs(Y) ** 2, axis=1) / N
    H = Y[:, G] * np.conj(REF)[None, :]
    d = np.abs(np.sum(H[:, sfm.PAAR] * np.conj(H[:, sfm.PAAR + 1]), axis=1)) / np.maximum(np.sum(np.abs(Y) ** 2, axis=1), 1.0) * (len(G) / len(sfm.PAAR))
    pm.append(np.mean(np.abs(x) ** 2)); pk.append(np.sort(en)[-6:].mean()); nr += int(np.sum((d > 0.6) & (en > 0.3 * en.max()))); dm.append(d.max())
print('%-22s mittlere Leistung %8.0f (%.1f dB), stärkste Symbole %9.0f (%.1f dB); Referenzsymbole erkannt %d in %d Aufnahmen (bestes Maß %.2f)' % (
    sys.argv[2], np.mean(pm), 10 * np.log10(np.mean(pm)), np.mean(pk), 10 * np.log10(np.mean(pk)), nr, len(bl), max(dm)))
