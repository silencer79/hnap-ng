import json, sys, numpy as np
import funkversuch as fv, stufen
from schlitz import NFFT
meta = json.load(open(sys.argv[1])); auf = fv.lade(sys.argv[2]); pl = fv.plan(meta)
auf = auf - auf.mean(axis=1, keepdims=True)
print("Aufnahmen", len(auf), "Effektivwert Median %.0f, Spitze max %.0f" % (np.median(np.sqrt(np.mean(abs(auf)**2,axis=1))), max(abs(auf.real).max(), abs(auf.imag).max())))
ev_tr = {}; ev_sym = {}; hbet = []; zeilen = []
for i, x in enumerate(auf):
    p, g = fv.zykluslage(x)
    r, ganz, _ = fv.schneide(x, p, 0)
    if not ganz or g < 1.5: continue
    bits, _, _, _, mw = fv.empfange(0, r[None])
    m = fv.marke_lies(bits[0])
    if m is None: continue
    lfd = m[2]
    for j in range(1, 8):
        r, ganz, davor = fv.schneide(x, p, j)
        l = lfd - 1 if davor else lfd
        if not ganz or l < 0: continue
        t, s = pl[l]; nr = fv.TYPEN[t][j-1]
        bits, its, mk, ent, mw = fv.empfange(nr, r[None])
        soll = fv.nutz(t, j); tx = fv.zellen(nr, soll[None])[0]
        e = (ent[0] - tx).reshape(13, -1)
        evm = 10*np.log10(np.mean(abs(e)**2))
        a = (p + int(fv.OFFS[j])) % fv.ZYK
        zeilen.append((i, lfd, l, j, nr, a, int((bits[0] != soll).sum()), evm, mw["snr"][0], np.sqrt(np.mean(abs(r)**2))))
        if evm < -12:
            ev_tr.setdefault(0, []).append(np.mean(abs(e)**2, axis=0)); ev_sym.setdefault(0, []).append(np.mean(abs(e)**2, axis=1))
z = np.array(zeilen)
print("Schlitze %d, davon EVM > -12 dB: %d" % (len(z), (z[:,7] > -12).sum()))
print("zerstoerte Schlitze (Aufnahme, lfd Marke, lfd Schlitz, Schlitz, Stufe, Lage, Bitfehler, EVM, SNR, Effektivwert):")
for v in z[z[:,7] > -12][:40]: print("  %3d %3d %3d  j%d  St%2d  Lage %4d  Fehler %4d  EVM %6.1f  SNR %5.1f  Eff %6.0f" % tuple(v))
print("gute Schlitze: Effektivwert Median %.0f; EVM Median %.1f dB; SNR Median %.1f dB" % (np.median(z[z[:,7] <= -12][:,9]), np.median(z[z[:,7] <= -12][:,7]), np.median(z[z[:,7] <= -12][:,8])))
tr = 10*np.log10(np.mean(ev_tr[0], axis=0)); sy = 10*np.log10(np.mean(ev_sym[0], axis=0))
print("EVM je Datentraeger (dB), Traeger aufsteigend:"); print(" ", dict(zip(fv.SL.daten.tolist(), np.round(tr,1).tolist())))
print("EVM je Datensymbol 1..13 (dB):", np.round(sy,1))
