sf_s = 1000 / 17.0
fa = 7 * 2 ** -16
print("DCI-Fehlalarm: 7 Kandidaten x 2^-16 = %.3g je Teilrahmen und UE; %.3g/s je UE -> alle %.0f s; 14 UE -> alle %.1f s" % (fa, fa * sf_s, 1 / (fa * sf_s), 1 / (14 * fa * sf_s)))
p = 0.1
for k in (1, 2, 3, 4):
    print("Buendelung k=%d TB, p=%.2f: Wiederholungen je Bericht gebuendelt %.3f, einzeln %.3f" % (k, p, k * (1 - (1 - p) ** k), k * p))
print("HARQ-Prozesse DL fuer 4 Schlitze dauernd: 3*2 + 1*3 = %d; UL 4*2 = %d" % (3 * 2 + 3, 8))
print("Falsche SR: 14 UE x 1e-3 x %.1f Teilrahmen/s x 2 Tonsymbole = %.2f /s" % (sf_s, 14 * 1e-3 * sf_s * 2))
print("Gleichgewicht aeusere Schleife: 0,1/(0,1+0,9) = %.2f" % (0.1 / (0.1 + 0.9)))
print("Ziel-Abstand UE-Planung: DCI dekodiert ab DL 5, U0-Vorlauf (PTT DL 33): %d Symbole = %.2f ms" % (33 - 5, (33 - 5) * 68 / 256))
print("BS-Planung: Lauf ab DL 50, Uebergabe an PL bis DL 63: %d Symbole = %.2f ms" % (63 - 50, 13 * 68 / 256))
