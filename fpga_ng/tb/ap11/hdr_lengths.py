#!/usr/bin/env python3
"""hdr_lengths.py - Laengentabelle (kind mcs len_ein len_aus) direkt aus den Kopfzeilen von
s1_fecin_bits.txt / s2_fecout_bits.txt, ohne vec2hex.py und ohne Simulation (AP-11, K2).

  hdr_lengths.py <vektorwurzel> <satz>...   -> sortierte, eindeutige Zeilen auf stdout
kind wie in vec2hex.py: dlslot 0, dlctrl 1, syncinfo 2, ulslot 3, ulctrl 4, rach 5.
Exit-Code 1, wenn sich die Datensaetze beider Dateien nicht paarweise entsprechen.
"""
import sys

KIND = {"dlslot": 0, "dlctrl": 1, "syncinfo": 2, "ulslot": 3, "ulctrl": 4, "rach": 5}


def heads(path):
    out = []
    for line in open(path):
        if line.startswith("#"):
            out.append(dict(t.split("=", 1) for t in line[1:].split()))
    return out


def main(a):
    rows = set()
    for s in a[2:]:
        hi = heads("%s/%s/s1_fecin_bits.txt" % (a[1], s))
        ho = heads("%s/%s/s2_fecout_bits.txt" % (a[1], s))
        if len(hi) != len(ho):
            return 1
        for x, y in zip(hi, ho):
            for k in ("sf", "kind", "slot", "mcs", "user", "sym"):
                if x.get(k) != y.get(k):
                    return 1
            rows.add("%d %s %s %s" % (KIND[x["kind"]], x.get("mcs", "-"), x["len"], y["len"]))
    sys.stdout.write("".join(r + "\n" for r in sorted(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
