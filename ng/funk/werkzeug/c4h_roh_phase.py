# roh3.py AUFNAHME.txt.gz NR... : Phasengang über die DL-Symbole ab dem Steuerbereich einer Aufnahme (Gleitkomma):
# Phase der vier Pilotträger jedes Symbols gegen den Kanal aus der SREF (modulo 180°, Vorzeichen der Piloten egal), dazu
# die Energie je Symbol. Eine feste Ablage f gibt eine Gerade mit 360°·f·68/256000 je Symbol (-200 Hz: -19° je Symbol).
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
TR = np.array(sfm.TRAEGER); G = sfm.GERADE_I; PI = sfm.PILOT_I
for nb in [int(a) for a in sys.argv[2:]]:
    x = bl[nb]; best = None
    for off in range(SYM):
        y = x[off:off + (len(x) - off) // SYM * SYM].reshape(-1, SYM)
        c = abs(np.sum(y[:, :CP] * np.conj(y[:, N:N + CP])))
        if best is None or c > best[1]: best = (off, c, y)
    off, _, y = best
    Y = np.fft.fft(y[:, CP - sfm.RUECK:CP - sfm.RUECK + N], axis=1)[:, sfm.BIN]
    en = np.sum(np.abs(Y) ** 2, axis=1)
    H = Y[:, G] * np.conj(REF)[None, :]
    d = np.abs(np.sum(H[:, sfm.PAAR] * np.conj(H[:, sfm.PAAR + 1]), axis=1)) / np.maximum(en, 1.0) * (len(G) / len(sfm.PAAR))
    ms = [m for m in range(2, Y.shape[0] - 18) if d[m] > 0.6 and d[m + 2] > 0.6 and en[m] > 0.3 * en.max()]
    if not ms: print('Aufnahme %d: kein Steuerbereich gefunden' % nb); continue
    m = ms[0]
    # Kanal an den Pilotträgern (ungerade k): Mittel der beiden geraden Nachbarn
    kg = TR[G]
    def kanal(sym):
        h = H[sym]
        def an(k):
            i = np.where(kg == k)[0]
            return h[i[0]] if len(i) else 0.5 * (h[np.where(kg == k - 1)[0][0]] + h[np.where(kg == k + 1)[0][0]])
        return np.array([an(TR[p]) for p in PI])
    hp = kanal(m)
    aus = []
    for j in range(m - 2, m + 18):
        w = Y[j, PI] * np.conj(hp)
        ph = 0.5 * np.degrees(np.angle(np.sum(w ** 2)))
        # Gesamtphase aller Träger gegen den Kanal der SREF, nur wenn das Symbol selbst eine Referenz ist
        ref = ' R%+.0f' % np.degrees(np.angle(np.sum(H[j] * np.conj(H[m])))) if d[j] > 0.6 else ''
        aus.append('%d:%.2f/%+.0f%s' % (j - m, en[j] / en[m], ph, ref))
    print('Aufnahme %d, SREF bei Symbol %d; Symbol relativ zur SREF: Energie/Pilotphase(mod 180°) [R = Phase als Referenzsymbol]:' % (nb, m))
    print('  ' + '  '.join(aus))
