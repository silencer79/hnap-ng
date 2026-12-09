#!/usr/bin/env python3
"""ap12_prep.py - Stimulus-Aufbereitung fuer AP-12. Rechnet nichts: waehlt Datensaetze aus und kopiert Zeilen.

  ap12_prep.py tab <tables_dir> <aus_auf.txt> <aus_ab.txt>
      Haengt tables/intlv_perm_mcs0..6.txt hintereinander (Kopfzeile "# mcs=M len=L", L = Zeilenzahl).
      <aus_auf>: MCS 0..6, Zeilen in Dateireihenfolge.  <aus_ab>: MCS 6..0, Zeilen rueckwaerts
      (Sollwerte fuer den zweiten Leseport, der die Tabelle rueckwaerts liest).

  ap12_prep.py rx <llr.txt> <fecin_soft.txt> <aus_fecin_daten.txt> <aus_mcs.hex> [<s3_intlv_bits.txt>]
      <llr.txt> (r2_llr / b2_bs_llr) enthaelt nur Datenslots, <fecin_soft.txt> (r3 / b3) zusaetzlich
      DLCTRL/Sync-Info/ULCTRL/RACH. Kopiert aus <fecin_soft.txt> genau die Datensaetze, deren Kopfzeile
      (alle Schluessel ausser stage, dec_len, len) zu einem llr-Datensatz gehoert - in llr-Reihenfolge,
      jeder genau einmal, Laenge gleich. Uebrig bleiben duerfen nur Datensaetze der Laenge 64 oder 112.
      <aus_mcs.hex>: je llr-Datensatz die MCS, bestimmt aus der Blocklaenge (D09 §8.7:
      1008/1000/2016/2008/3024/3016/4032 = MCS 0..6). Mit <s3_intlv_bits.txt> wird jede MCS zusaetzlich
      gegen die Kopfzeile des gesendeten Slots geprueft (sf = fed_sf, slot = (fed_sym - 17) / 15).
Exit-Code 0 nur, wenn alles zusammenpasst.
"""
import os
import sys

LEN2MCS = {1008: 0, 1000: 1, 2016: 2, 2008: 3, 3024: 4, 3016: 5, 4032: 6}   # D09 §8.7


def records(path):
    """Liste (kopfzeile, schluessel-dict, datenzeilen)."""
    recs = []
    for line in open(path):
        line = line.rstrip("\n")
        if line.startswith("#"):
            kv = {}
            for tok in line[1:].split():
                if "=" in tok:
                    a, b = tok.split("=", 1)
                    kv[a] = b
            recs.append((line, kv, []))
        elif line.strip():
            if not recs:
                raise SystemExit("%s: Daten vor der ersten Kopfzeile" % path)
            recs[-1][2].append(line)
    for hdr, kv, dat in recs:
        if "len" in kv and int(kv["len"]) != len(dat):
            raise SystemExit("%s: %s hat %d Zeilen" % (path, hdr, len(dat)))
    return recs


def ident(kv):
    return tuple(sorted((a, b) for a, b in kv.items() if a not in ("stage", "dec_len", "len")))


def do_tab(tdir, out_up, out_dn):
    up, dn = [], []
    for m in range(7):
        recs = records(os.path.join(tdir, "intlv_perm_mcs%d.txt" % m))
        if len(recs) != 1:
            raise SystemExit("intlv_perm_mcs%d.txt: %d Datensaetze" % (m, len(recs)))
        dat = recs[0][2]
        up.append((m, dat))
        dn.insert(0, (m, dat[::-1]))
    for path, lst in ((out_up, up), (out_dn, dn)):
        with open(path, "w") as f:
            for m, dat in lst:
                f.write("# mcs=%d len=%d\n" % (m, len(dat)))
                f.write("\n".join(dat) + "\n")
    return 0


def do_rx(llr, fecin, out_fecin, out_mcs, s3=None):
    r2 = records(llr)
    r3 = records(fecin)
    if not r2:
        raise SystemExit("%s: keine Datensaetze" % llr)
    by_id = {}
    for rec in r3:
        i = ident(rec[1])
        if i in by_id:
            raise SystemExit("%s: Kopfzeile doppelt: %s" % (fecin, rec[0]))
        by_id[i] = rec
    tx = {}
    if s3:
        for hdr, kv, dat in records(s3):
            tx[(int(kv["sf"]), int(kv["slot"]))] = int(kv["mcs"])
    used = set()
    mcs = []
    with open(out_fecin, "w") as f:
        for hdr, kv, dat in r2:
            i = ident(kv)
            if i not in by_id or i in used:
                raise SystemExit("%s: kein (eindeutiger) Partner fuer %s" % (fecin, hdr))
            used.add(i)
            ph, pkv, pdat = by_id[i]
            if len(pdat) != len(dat):
                raise SystemExit("Laenge verschieden: %s / %s" % (hdr, ph))
            if len(dat) not in LEN2MCS:
                raise SystemExit("%s: Laenge %d gehoert zu keiner MCS" % (hdr, len(dat)))
            m = LEN2MCS[len(dat)]
            if s3:
                sym = int(kv["fed_sym"])
                key = (int(kv["fed_sf"]), (sym - 17) // 15)
                if (sym - 17) % 15 != 0 or key not in tx or tx[key] != m:
                    raise SystemExit("%s: MCS %d passt nicht zum gesendeten Slot %s" % (hdr, m, key))
            mcs.append(m)
            f.write(ph + "\n" + "\n".join(pdat) + "\n")
    for i, (ph, pkv, pdat) in by_id.items():
        if i not in used and len(pdat) not in (64, 112):
            raise SystemExit("%s: Datenslot ohne llr-Partner: %s" % (fecin, ph))
    with open(out_mcs, "w") as f:
        f.write("// MCS je Datensatz von %s (ap12_prep.py)\n" % os.path.basename(llr))
        for m in mcs:
            f.write("%x\n" % m)
    return 0


def main(a):
    if len(a) == 5 and a[1] == "tab":
        return do_tab(a[2], a[3], a[4])
    if len(a) in (6, 7) and a[1] == "rx":
        return do_rx(*a[2:])
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
