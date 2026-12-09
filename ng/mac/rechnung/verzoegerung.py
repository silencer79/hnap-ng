"""UL-Verzoegerung vorher/nachher, deterministisch ueber Ankunftszeit (Raster 0,5 Symbol) und Endgeraete.
Zeitachse: DL-Symbol an der BS, t = 64*n + s. Ende = letztes Symbol des UL-Schlitzes an der BS empfangen."""
import numpy as np
TS = 68 / 256000.0 * 1e3
ENDE = [48, 63, 64 + 18, 64 + 33]
def slots(m): return [0, 1, 2] if m % 8 == 0 else [0, 1, 2, 3]
def zuteile(anf):
    frei, aus = {}, {}
    for m0, ue in sorted(anf):
        m = m0
        while True:
            b = frei.setdefault(m, 0); s = slots(m)
            if b < len(s): aus[ue] = 64 * m + ENDE[s[b]]; frei[m] += 1; break
            m += 1
    return aus
def naechst(t, frist, periode=64, versatz=0):
    """kleinstes m mit 64*m*... : Gelegenheit in Teilrahmen m (m = versatz mod periode/64), Frist 64m+frist >= t"""
    p = periode // 64
    m = int(np.ceil((t - frist - 64 * versatz) / (64.0 * p))) * p + versatz
    while 64 * m + frist < t: m += p
    return m
def heute(t, ues):    # ULCTRL in Teilrahmen (u//2+1) mod 8, Frist DL-Symbol 2, Zuteilung in n+2 (05_mac 2.6, 3.5)
    return zuteile([(naechst(t, 2, 512, (u // 2 + 1) % 8) + 2, u) for u in ues])
def sr30(t, ues):     # SR in UL 30 von UL m (= DL 64(m+1)+0), Frist 64m+62, Planung in DL m+1 Sym 48 -> UL m+2
    m = naechst(t, 62); return zuteile([(m + 2, u) for u in ues])
def sr14(t, ues):     # SR in UL 14 von UL m (= DL 64m+48), Frist 64m+46, Planung DL m Sym 50 -> DCI in DL m+1 -> UL m+1
    m = naechst(t, 46); return zuteile([(m + 1, u) for u in ues])
def sr30schnell(t, ues):  # Vorrangzuteilung im PL: erster SR bekommt U0 von UL m+1
    m = naechst(t, 62); aus = zuteile([(m + 2, u) for u in ues[1:]]); aus[ues[0]] = 64 * (m + 1) + 48; return aus
def fest(t, ues):     # feste Zuteilung U0, Periode P = N Teilrahmen (1 Schlitz je Teilrahmen reserviert), Frist 64m+7
    P = len(ues); return {u: 64 * naechst(t, 7, 64 * P, i % P) + 48 for i, u in enumerate(ues)}
def kombi(t, ues):
    a, b = fest(t, ues), sr14(t, ues); return {u: min(a[u], b[u]) for u in ues}
T = np.arange(0, 64 * 64, 0.5) + 0.25
def werte(fn, N, stoss):
    ues = list(range(2, 2 + N)); w = []
    for t in T:
        if stoss:
            r = fn(t, ues); w += [r[u] - t for u in ues]
        else:
            for u in ues:
                if fn in (fest, kombi):
                    r = fn(t, ues); w.append(r[u] - t)            # Einzelpaket: Reservierung der anderen bleibt
                else:
                    w.append(fn(t, [u])[u] - t)
    w = np.array(w) * TS
    return w.mean(), w.max(), w.min()
for name, fn in [("heute (ULCTRL 1x je Rahmen)", heute), ("SR in UL 30 (Normalweg)", sr30),
                 ("SR in UL 14 (frueh)", sr14), ("SR UL 30 + Vorrang im PL", sr30schnell),
                 ("fest zugesagt, P = N", fest), ("SR UL 14 + fest", kombi)]:
    z = []
    for N in (1, 4, 14):
        e, s = werte(fn, N, False), werte(fn, N, True)
        z.append("N=%2d Einzel %5.1f/%5.1f  Stoss %5.1f/%5.1f" % (N, e[0], e[1], s[0], s[1]))
    print("%-28s | " % name + " | ".join(z))
print("Minimum Einzel heute %.1f ms, SR14 %.1f ms, SR30 %.1f ms" % (werte(heute, 1, False)[2], werte(sr14, 1, False)[2], werte(sr30, 1, False)[2]))
print("Streuung Einzel heute %.1f ms, SR14 %.1f ms" % (np.std([heute(t, [2])[2] - t for t in T]) * TS, np.std([sr14(t, [2])[2] - t for t in T]) * TS))
print("-- Korrektur Einzelpaket fuer SR UL 14 + fest (SR nur des einen Endgeraets, Reservierungen aller N):")
for N in (1, 4, 14):
    ues = list(range(2, 2 + N)); w = []
    for t in T:
        f = fest(t, ues)
        for u in ues:
            w.append(min(f[u], sr14(t, [u])[u]) - t)
    w = np.array(w) * TS
    print("  N=%2d Einzel %5.1f/%5.1f" % (N, w.mean(), w.max()))
