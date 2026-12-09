import json, sys, numpy as np
import funkversuch as fv
from schlitz import NFFT, CP, SYM, RAND
auf = fv.lade(sys.argv[1]); auf = auf - auf.mean(axis=1, keepdims=True)
print("Aufn  Guete  Schlitzleistung dB(LSB^2)  Luecke dB  Abstand dB | je Schlitz: Leistung ungerade Traeger im Referenzsymbol gegen gerade (dB) | Luecken einzeln (dB rel. Schlitz)")
n = 0
for i, x in enumerate(auf):
    p, g = fv.zykluslage(x)
    if g < 4: continue
    ps, pg, od, gl = [], [], [], []
    for j in range(8):
        a = (p + int(fv.OFFS[j])) % fv.ZYK
        if a + fv.LEN + 40 > fv.ZYK or a < 8: continue
        s = x[a : a + fv.LEN]; luecke = x[a + fv.LEN + 22 : a + fv.LEN + 40]
        ps.append(np.mean(abs(s)**2)); pg.append(np.mean(abs(luecke)**2)); gl.append(10*np.log10(pg[-1]/ps[-1]))
        Y = np.fft.fft(s[CP - 2 : CP - 2 + NFFT])
        od.append(10*np.log10(np.mean(abs(Y[fv.SL.ungerade % NFFT])**2) / np.mean(abs(Y[fv.SL.gerade % NFFT])**2)))
    if not ps: continue
    n += 1
    if n <= 36:
        print("%4d  %4.1f   %6.1f   %6.1f   %6.1f | %s | %s" % (i, g, 10*np.log10(np.mean(ps)), 10*np.log10(np.mean(pg)), 10*np.log10(np.mean(ps)/np.mean(pg)), " ".join("%5.1f" % v for v in od), " ".join("%5.1f" % v for v in gl)))
