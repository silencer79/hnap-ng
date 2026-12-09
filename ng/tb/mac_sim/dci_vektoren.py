#!/usr/bin/env python3
"""dci_vektoren.py – Prüfvektoren für ng/mac/src/ngm_dci.c aus dem verbindlichen Modell ng/sim/steuer.py (nur gelesen).

Je Zeile ein Steuerwort Format Z (Plan §2.3: 20 Nutzbit + CRC16 ⊕ Kennung, Kode T2 umlaufend, Ring 72 bit):
  <art> <kennung hex4> <nutz hex5> <block hex9> <ring hex18> <e80 hex20> <e160 hex40> <e240 hex60> <r> <maske> <stufe>
  <harq> <ndi> <rv> <f>
  art     Kennungsart des Empfängers: 0 EK (0x0001 … 0xFFEF), 1 Rundsendung 0xFFFF, 2 Anmeldeantwort 0xFFFE,
          3 Gruppe 0xFFF0 + g (Format G, PE:77; erst C4, hier nur als Kennung)
  nutz    20 Nutzbit als Zahl, Nutzbit 0 (zuerst gesendet, = R) ist das höchstwertige Bit (steuer.bits_von/zahl_von)
  block   36 bit = steuer.steuerwort(nutz, kennung) als Zahl, Bit 0 des Blocks höchstwertig
  ring    steuer.anpassen(steuer.kodiere(block, "T2"), 72) – Ringbit j = Bit (j mod 8) von Byte (j div 8) (c1_naht.md
          §7.2), Byte 0 zuerst als zwei Hexziffern
  eE      steuer.anpassen(…, E) für E = 80 / 160 / 240 (AL1 / AL2 / AL3) in derselben Bytepackung; geprüft wird
          e_j = Ring[j mod 72] (Plan §2.1 Nr. 2) und damit steuer.sende_bits bis auf die QPSK-Abbildung
  r … f   Felder des Formats Z, hier unabhängig von ngm_dci.c aus den Bitlagen von ng/fpga/c1_naht.md §7.1 gelesen:
          [19] R, [18:15] Maske, [14:11] Stufe, [10:8] HARQ, [7:4] NDI, [3:2] RV-Index, [1:0] F (je dezimal)
Zusammensetzung: 10 feste Worte (Ränder, die zwei Prüfvektoren aus c1_naht.md §7.2) und 240 zufällige: 180 an eine
zufällige EK, je 20 an 0xFFFF, 0xFFFE und eine Gruppe – 250 Worte.
Aufruf: python3 dci_vektoren.py [AUSGABE [AUSGABE_C3]]   (Vorgabe: dci_vektoren.txt und c3_vektoren.txt neben diesem
Skript); Laufzeit unter 2 s.

C3 (Arbeitspaket C3.11, C3-Naht ng/fpga/c3_naht.md §1 Nr. 5, §2.2 – §2.4, §15): zweite Datei c3_vektoren.txt für den Kode T3
(steuer.kodiere "T3", steuer.anpassen auf die Ringlänge 3·K), je Zeile ein Block; Ring in derselben Bytepackung wie oben:
  W <kennung hex4> <nutz hex5> <block hex9> <ring hex28>   Steuerwort, Ring 108 bit (14 Byte; die ersten 9 = Ring T2)
  S <nutz hex12> <block hex16> <ring hex48>                Systemblock: 48 Nutzbit + CRC16, Ring 192 bit (24 Byte)
  R <nutz hex7> <block hex9> <ring hex26>                  Anfrage: 26 Nutzbit + CRC8, Ring 102 bit (13 Byte)
Zusammensetzung: die Vektoren der Naht §15 Nr. 1 – 3 (3 Worte, 2 Systemblöcke, 2 Anfragen) und je 60 zufällige – 187
Zeilen. Die erste Datei bleibt dabei Zeichen für Zeichen, wie sie war (eigener Zufallsgenerator für C3).
"""
import os
import sys

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "..", "sim"))
import numpy as np            # noqa: E402

import steuer                 # noqa: E402


def packe(bits):
    """Bits (n,) → Bytefolge, Bit j in Byte j div 8 an Stelle j mod 8, als Hexzeichenkette"""
    n = len(bits)
    b = bytearray((n + 7) // 8)
    for j, x in enumerate(bits):
        if x:
            b[j // 8] |= 1 << (j % 8)
    return b.hex()


def art_von(ek):
    if ek == 0xFFFF:
        return 1
    if ek == 0xFFFE:
        return 2
    if 0xFFF0 <= ek <= 0xFFFD:
        return 3
    return 0


def felder(n):
    """Format Z nach c1_naht.md §7.1 (eigene Lesart, nicht aus ngm_dci.c)"""
    return ((n >> 19) & 1, (n >> 15) & 0xF, (n >> 11) & 0xF, (n >> 8) & 7, (n >> 4) & 0xF, (n >> 2) & 3, n & 3)


def main():
    aus = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HIER, "dci_vektoren.txt")
    rng = np.random.default_rng(20261128)
    faelle = [(0x00000, 0x0001), (0xFFFFF, 0xFFFF), (0x00000, 0xFFFE), (0x80000, 0x0000), (0x00001, 0x1234),
              (0xFFFFF, 0x0000), (0x5A5A5, 0xA5A5), (0x7F00F, 0xFFEF),
              (0x8A153, 0x1234), (0x48C24, 0xFFFE)]       # die beiden Prüfvektoren aus ng/fpga/c1_naht.md §7.2
    for _ in range(180):
        faelle.append((int(rng.integers(0, 1 << 20)), int(rng.integers(1, 0xFFF0))))
    for ek in (0xFFFF, 0xFFFE):
        for _ in range(20):
            faelle.append((int(rng.integers(0, 1 << 20)), ek))
    for _ in range(20):
        faelle.append((int(rng.integers(0, 1 << 20)), 0xFFF0 + int(rng.integers(0, 14))))
    zeilen = ["# ng/tb/mac_sim/dci_vektoren.txt – erzeugt von dci_vektoren.py aus ng/sim/steuer.py (steuerwort, kodiere T2,"
              " anpassen); Felder siehe Kopf des Skripts",
              "# art kennung nutz block ring e80 e160 e240 r maske stufe harq ndi rv f"]
    for nutz, ek in faelle:
        nb = steuer.bits_von([nutz], 20)
        blk = steuer.steuerwort(nb, np.array([ek]))                 # (1, 36)
        strom = steuer.kodiere(blk, "T2")                           # (1, 2, 36)
        ring = steuer.anpassen(strom, 72)[0]
        e = [steuer.anpassen(strom, E)[0] for E in (80, 160, 240)]
        for E, ee in zip((80, 160, 240), e):                        # Selbstprüfung: e_j = Ring[j mod 72]
            assert (ee == ring[np.arange(E) % 72]).all()
        assert int(steuer.kennung_aus(blk)[0]) == ek
        blockzahl = int(steuer.zahl_von(blk)[0])
        assert blockzahl >> 16 == nutz
        zeilen.append("%d %04x %05x %09x %s %s %s %s %s" % (art_von(ek), ek, nutz, blockzahl, packe(ring), packe(e[0]),
                                                           packe(e[1]), packe(e[2]),
                                                           " ".join(str(x) for x in felder(nutz))))
    with open(aus, "w") as f:
        f.write("\n".join(zeilen) + "\n")
    print("%d Worte nach %s" % (len(faelle), aus))
    c3(sys.argv[2] if len(sys.argv) > 2 else os.path.join(HIER, "c3_vektoren.txt"))


def c3(aus):
    """c3_vektoren.txt: Steuerworte, Systemblöcke und Anfragen mit dem Kode T3 (Kopf)"""
    rng = np.random.default_rng(20261129)
    worte = [(0x8A153, 0x1234), (0x48C24, 0xFFFE), (0x3CA70, 0x1234)]                   # C3-Naht §15 Nr. 1
    sbs = [0x5A0129642000, 0xFFA5FC0FC000]                                              # §15 Nr. 2
    ras = [(0xABCDEF << 2) | 0, (0x000001 << 2) | 1]                                    # §15 Nr. 3
    for _ in range(60):
        worte.append((int(rng.integers(0, 1 << 20)), int(rng.integers(0, 1 << 16))))
        sbs.append(int(rng.integers(0, 1 << 48)))
        ras.append(int(rng.integers(1, 1 << 26)))
    zeilen = ["# ng/tb/mac_sim/c3_vektoren.txt – erzeugt von dci_vektoren.py aus ng/sim/steuer.py (steuerwort, systemblock,"
              " ra_anfrage, kodiere T3, anpassen); Felder siehe Kopf des Skripts",
              "# W kennung nutz block ring108 | S nutz block ring192 | R nutz block ring102"]
    for nutz, ek in worte:
        blk = steuer.steuerwort(steuer.bits_von([nutz], 20), np.array([ek]))
        strom = steuer.kodiere(blk, "T3")
        ring = steuer.anpassen(strom, 108)[0]
        assert (ring[:72] == steuer.anpassen(steuer.kodiere(blk, "T2"), 72)[0]).all()   # Ring T3 beginnt mit Ring T2
        zeilen.append("W %04x %05x %09x %s" % (ek, nutz, int(steuer.zahl_von(blk)[0]), packe(ring)))
    for nutz in sbs:
        blk = steuer.systemblock(steuer.bits_von([nutz], 48))
        assert bool(steuer.crc_gut(blk, "SB")[0])
        zahl = (int(steuer.zahl_von(blk[:, :32])[0]) << 32) | int(steuer.zahl_von(blk[:, 32:])[0])
        zeilen.append("S %012x %016x %s" % (nutz, zahl, packe(steuer.anpassen(steuer.kodiere(blk, "T3"), 192)[0])))
    for nutz in ras:
        blk = steuer.ra_anfrage(steuer.bits_von([nutz], 26))
        assert bool(steuer.crc_gut(blk, "RA")[0])
        zeilen.append("R %07x %09x %s" % (nutz, int(steuer.zahl_von(blk)[0]),
                                           packe(steuer.anpassen(steuer.kodiere(blk, "T3"), 102)[0])))
    with open(aus, "w") as f:
        f.write("\n".join(zeilen) + "\n")
    print("%d Blöcke nach %s" % (len(worte) + len(sbs) + len(ras), aus))


if __name__ == "__main__":
    main()
