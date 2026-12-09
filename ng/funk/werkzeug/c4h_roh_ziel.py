# roh2.py AUFNAHME.txt.gz : je Steuerbereich (SREF in DL 2, Referenz von D0 in DL 4) die wahre Ablage aus der Phasendrehung
# zwischen den beiden Referenzsymbolen (136 Abtastwerte Abstand) und das Ziel des Modellschätzers (empfange_steuer) dazu.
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
REF = sfm.REF_A + 1j * sfm.REF_B
def hz(w): return float(w) * FS / 4294967296.0
def wort(f): return int(round(f * 4294967296.0 / FS))
rows = []
for nb, x in enumerate(bl):
    best = None
    for off in range(SYM):
        y = x[off:off + (len(x) - off) // SYM * SYM].reshape(-1, SYM)
        c = abs(np.sum(y[:, :CP] * np.conj(y[:, N:N + CP])))
        if best is None or c > best[1]: best = (off, c, y)
    off, _, y = best
    M = y.shape[0]
    Y = np.fft.fft(y[:, CP - sfm.RUECK:CP - sfm.RUECK + N], axis=1)[:, sfm.BIN]
    en = np.sum(np.abs(Y) ** 2, axis=1)
    H = Y[:, sfm.GERADE_I] * np.conj(REF)[None, :]
    d = np.abs(np.sum(H[:, sfm.PAAR] * np.conj(H[:, sfm.PAAR + 1]), axis=1)) / np.maximum(en, 1.0) * (len(sfm.GERADE_I) / len(sfm.PAAR))
    for m in range(2, M - 3):
        if d[m] > 0.6 and d[m + 2] > 0.6 and en[m] > 0.3 * en.max():
            f_ref = np.angle(np.sum(H[m + 2] * np.conj(H[m]))) * FS / (2 * np.pi * 2 * SYM)
            # Pilotphasen der SE gegen die SREF (Gleitkomma): Kanal aus der SREF auf gerade Träger; Piloten 5, 16, 27, 38 (ungerade k) -> Nachbarn mitteln
            sr = np.real(x).astype(np.int64)[None, :]; si = np.imag(x).astype(np.int64)[None, :]
            n0 = off + SYM * m
            if n0 - 2 * SYM < 0 or n0 + 2 * SYM + 8 > len(x): continue
            z = []
            for maske in (7, 3, 4):
                k = sfm.Kontext(1); k.n[:] = 15; k.dtheta[:] = wort(f_ref)
                Z = sfm.empfange_steuer(sr, si, n0, k, maske)
                z.append(f_ref + hz((int(Z['a'][0]) * sfm.KF68) >> 10))
            rows.append((nb, m, en[m - 2] / en[m], en[m - 1] / en[m], en[m + 1] / en[m], f_ref, z[0], z[1], z[2]))
import os
if os.environ.get('FOLGE'):
    kt = []
    for h in open(os.environ['FOLGE']).read().split():
        v = int(h, 16); v -= (1 << 32) if v & 0x80000000 else 0
        kt.append(v * FS / 4294967296.0)
    print('Aufnahme: wahr / Ziel K0 / Kontext am Gerät / SE2-Energie')
    print(' '.join('%d:%+.0f/%+.0f/%+.0f/%.2f' % (r[0], r[5], r[6], kt[r[0]] if r[0] < len(kt) else 0, r[4]) for r in rows))
for r in rows[:0]:
    print('Aufn. %2d Sym %3d: Energie SE0/SE1/SE2 %.2f %.2f %.2f | wahr (zwei Referenzen) %+6.0f Hz | Ziel K0 %+6.0f  KU %+6.0f  KT %+6.0f' % r)
a = np.array([r[5:] for r in rows])
print('%d Steuerbereiche: wahr Mittel %+.1f Hz (Streuung %.1f) | Ziel K0 %+.1f (%.1f)  KU %+.1f (%.1f)  KT %+.1f (%.1f) | Maßstab K0 %.2f KU %.2f KT %.2f' % (
    len(a), a[:, 0].mean(), a[:, 0].std(), a[:, 1].mean(), a[:, 1].std(), a[:, 2].mean(), a[:, 2].std(), a[:, 3].mean(), a[:, 3].std(),
    a[:, 1].mean() / a[:, 0].mean(), a[:, 2].mean() / a[:, 0].mean(), a[:, 3].mean() / a[:, 0].mean()))
occ = np.array([[r[2] > 0.3, r[3] > 0.3, r[4] > 0.3] for r in rows])
for name, sel in (('nur SE2 belegt', (~occ[:, 0]) & (~occ[:, 1]) & occ[:, 2]), ('nur SE0 belegt', occ[:, 0] & (~occ[:, 1]) & (~occ[:, 2])), ('nur SE1 belegt', (~occ[:, 0]) & occ[:, 1] & (~occ[:, 2])), ('keins belegt', ~occ.any(axis=1)), ('mehrere', occ.sum(axis=1) > 1)):
    if sel.sum(): print('  %-15s n %3d: wahr %+7.1f | Ziel K0 %+7.1f KU %+7.1f KT %+7.1f' % (name, sel.sum(), a[sel, 0].mean(), a[sel, 1].mean(), a[sel, 2].mean(), a[sel, 3].mean()))
