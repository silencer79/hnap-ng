#!/usr/bin/env python3
"""ap10_prep.py - Sollwert-AUSWAHL fuer die AP-10-Testbenches.

Dieses Skript rechnet nichts nach (kein CRC, kein XOR). Es waehlt nur Bytes aus den
C-Vektoren (Format D09 §8.2) aus und schreibt sie als $readmemh-Dateien:

  crcexp <vektor.txt> <praefix> [--s0 <s0_prescramble_bytes.txt>]
      Je Datensatz die vom C-Code abgelegten CRC-Bytes:
        kind dlslot/ulslot          -> <praefix>.c16.hex  (vorletztes Byte << 8 | letztes Byte,
                                       Big-Endian, mac/mac_channels.c:116-119)
        kind ulctrl/rach            -> <praefix>.c8.hex   (letztes Byte)
        kind dlctrl/syncinfo        -> <praefix>.c8.hex   (letztes Byte). Steht der Datensatz
                                       in s1 (stage=fec_in, also NACH dem Scrambler), wird das
                                       letzte Byte des zugehoerigen Datensatzes aus --s0
                                       genommen (gleiche Reihenfolge; kind, sf und len muessen
                                       uebereinstimmen), denn die Testbench descrambelt vorher.
      <praefix>.meta: N8=, N16=, NREC=, NWORDS=
  filter <vektor.txt> <praefix> <kind>[,<kind>...]
      Bytes aller Datensaetze der genannten kind, in Dateireihenfolge -> <praefix>.hex;
      <praefix>.meta: NWORDS=, NREC=
  corrupt <ein.hex> <aus.hex> <wortindex> <xor-hex>
      Negativprobe: ein Datenwort einer $readmemh-Datei per XOR veraendern.

Exit-Code 0 bei Erfolg, 2 bei Format-/Zuordnungsfehler.
"""
import sys


def die(msg):
    sys.stderr.write("ap10_prep.py: %s\n" % msg)
    sys.exit(2)


def records(path):
    """[(dict der Kopfzeile, [bytes])] - jede Kopfzeile mit len=N, danach genau N Zeilen."""
    out = []
    cur = None
    with open(path) as f:
        for ln, raw in enumerate(f, 1):
            line = raw.strip()
            if line.startswith("#"):
                if cur is not None and len(cur[1]) != int(cur[0]["len"]):
                    die("%s:%d: Datensatz davor hat %d statt %s Zeilen" % (path, ln, len(cur[1]), cur[0]["len"]))
                kv = dict(t.split("=", 1) for t in line[1:].split() if "=" in t)
                if "len" not in kv:
                    die("%s:%d: Kopfzeile ohne len=" % (path, ln))
                cur = (kv, [])
                out.append(cur)
                continue
            if line == "":
                continue
            if cur is None:
                die("%s:%d: Daten vor der ersten Kopfzeile" % (path, ln))
            if len(line) != 2:
                die("%s:%d: kein zweistelliges Hex-Byte" % (path, ln))
            cur[1].append(int(line, 16))
    if cur is not None and len(cur[1]) != int(cur[0]["len"]):
        die("%s: letzter Datensatz hat %d statt %s Zeilen" % (path, len(cur[1]), cur[0]["len"]))
    return out


def write_meta(path, **kv):
    with open(path, "w") as f:
        for k in sorted(kv):
            f.write("%s=%d\n" % (k, kv[k]))


def cmd_crcexp(argv):
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--s0"):
        die("crcexp <vektor.txt> <praefix> [--s0 <s0.txt>]")
    recs = records(argv[0])
    s0 = [r for r in records(argv[3])] if len(argv) == 4 else None
    c8, c16 = [], []
    k0 = 0
    for kv, b in recs:
        kind = kv.get("kind", "")
        if kind in ("dlslot", "ulslot"):
            if len(b) < 3:
                die("Datenslot mit weniger als 3 Bytes")
            c16.append((b[-2] << 8) | b[-1])
        elif kind in ("ulctrl", "rach"):
            if len(b) < 2:
                die("Steuerblock mit weniger als 2 Bytes")
            c8.append(b[-1])
        elif kind in ("dlctrl", "syncinfo"):
            if kv.get("stage") == "prescramble":
                c8.append(b[-1])
            elif kv.get("stage") == "fec_in":
                if s0 is None:
                    die("gescrambelter Datensatz (kind=%s), aber --s0 fehlt" % kind)
                if k0 >= len(s0):
                    die("--s0 hat zu wenige Datensaetze")
                kv0, b0 = s0[k0]
                k0 += 1
                if (kv0.get("kind"), kv0.get("sf"), kv0.get("len")) != (kind, kv.get("sf"), kv.get("len")):
                    die("s0-Datensatz %d passt nicht: %r gegen %r" % (k0 - 1, kv0, kv))
                c8.append(b0[-1])
            else:
                die("unbekannte stage %r" % kv.get("stage"))
        else:
            die("unbekannte kind %r" % kind)
    if s0 is not None and k0 != len(s0):
        die("--s0: %d Datensaetze, %d zugeordnet" % (len(s0), k0))
    with open(argv[1] + ".c8.hex", "w") as f:
        f.write("// CRC8-Bytes aus %s (Auswahl, nicht berechnet)\n" % argv[0])
        for v in c8:
            f.write("%02x\n" % v)
    with open(argv[1] + ".c16.hex", "w") as f:
        f.write("// CRC16 (Big-Endian aus den letzten 2 Bytes) aus %s (Auswahl, nicht berechnet)\n" % argv[0])
        for v in c16:
            f.write("%04x\n" % v)
    write_meta(argv[1] + ".meta", N8=len(c8), N16=len(c16), NREC=len(recs),
               NWORDS=sum(len(b) for _, b in recs))


def cmd_filter(argv):
    if len(argv) != 3:
        die("filter <vektor.txt> <praefix> <kinds>")
    kinds = argv[2].split(",")
    sel = [(kv, b) for kv, b in records(argv[0]) if kv.get("kind") in kinds]
    with open(argv[1] + ".hex", "w") as f:
        f.write("// Bytes der Datensaetze kind=%s aus %s (Auswahl)\n" % (argv[2], argv[0]))
        for _, b in sel:
            for v in b:
                f.write("%02x\n" % v)
    write_meta(argv[1] + ".meta", NREC=len(sel), NWORDS=sum(len(b) for _, b in sel))


def cmd_corrupt(argv):
    if len(argv) != 4:
        die("corrupt <ein.hex> <aus.hex> <wortindex> <xor-hex>")
    idx, x = int(argv[2]), int(argv[3], 16)
    n = 0
    hit = False
    out = []
    with open(argv[0]) as f:
        for line in f:
            s = line.strip()
            if s == "" or s.startswith("//"):
                out.append(line)
                continue
            if n == idx:
                out.append("%0*x\n" % (len(s), int(s, 16) ^ x))
                hit = True
            else:
                out.append(line)
            n += 1
    if not hit:
        die("Wortindex %d nicht vorhanden (%d Worte)" % (idx, n))
    with open(argv[1], "w") as f:
        f.writelines(out)


def main():
    if len(sys.argv) < 2:
        die("Unterkommando fehlt (crcexp | filter | corrupt)")
    cmd = sys.argv[1]
    if cmd == "crcexp":
        cmd_crcexp(sys.argv[2:])
    elif cmd == "filter":
        cmd_filter(sys.argv[2:])
    elif cmd == "corrupt":
        cmd_corrupt(sys.argv[2:])
    else:
        die("unbekanntes Unterkommando %r" % cmd)


if __name__ == "__main__":
    main()
