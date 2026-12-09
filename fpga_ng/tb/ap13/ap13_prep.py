#!/usr/bin/env python3
"""ap13_prep.py - Stimulus- und Sollwertdateien fuer tb/ap13 (AP-13).

Reine Formatumsetzung der C-Vektoren; es wird kein Verhalten von hnap_symtab/hnap_cellmap
nachgerechnet (Ausnahme: Unterkommando "truth", die ausdruecklich als Zusatz gefuehrte
Soll-Tabelle aus cfg.txt und der Regel von phy_mod, und "rw", der Speichertest).

  occ <vektorverzeichnis> <praefix>
      <praefix>.occ.hex  je (sf, sym, Bin) ein 2-bit-Wort {s6 != 0, s5 != 0}, Reihenfolge
                         der Datensaetze von s5_map_freq.txt / s6_ifft_in.txt
      <praefix>.act.hex  je Subframe 8 Worte (16 bit) = Zellenzahl (len der s4-Kopfzeile):
                         [0..3] dlslot/ulslot 0..3, [4] dlctrl bzw. ulctrl 0, [5] ulctrl 1,
                         [6] syncinfo, [7] rach; 0 = Kanal in diesem Subframe nicht belegt
      <praefix>.meta     NSF=, NWORDS=, NNZ5=, NNZ6=
  grid <fpga-wurzel> <ausgabeverzeichnis>
      cell.hex   Zellenfolge je Tabelle/Slot aus docs/data/01_phy_common/cell_order_*.txt
      cnt.hex    Platzzahl je Tabelle/Slot (Zeilenzahl der cell_order-Dateien; 0 fuer den
                 in Subframe 0 fehlenden Slot 3, D09 §10 Nr. 5/12)
      bord.hex   tables/data_bin_order.txt, 64 Worte {gelistet, Pilot-Symbol, Nicht-Pilot-Symbol}
      pord.hex   tables/pilot_bin_order.txt, 8 Worte
      pre.hex    belegte Bins von S0 (S0A), S0 (S0B), S1 aus tables/S0_freq.txt, S1_freq.txt
  truth <fpga-wurzel> <ausgabeverzeichnis>
      truth.hex  vollstaendige Soll-Tabelle von hnap_cellmap (Zusatz, nicht Ebene A)
  rw <fpga-wurzel> <ausgabeverzeichnis>
      Dateien des Schreib-/Ruecklesetests
"""
import random
import sys

KINDS_SLOT = ("dlslot", "ulslot")


def records(path):
    """Liste (kopf-dict, [zeilen als wortlisten]) einer Vektordatei nach D09 §8.2."""
    out = []
    cur = None
    with open(path) as f:
        for line in f:
            if line.startswith("#"):
                hdr = {}
                for tok in line[1:].split():
                    if "=" in tok:
                        k, v = tok.split("=", 1)
                        hdr[k] = v
                cur = (hdr, [])
                out.append(cur)
            elif line.strip():
                if cur is None:
                    raise SystemExit("%s: Daten vor der ersten Kopfzeile" % path)
                cur[1].append(line.split())
    return out


def write_hex(path, words, digits, head=None):
    with open(path, "w") as f:
        if head:
            f.write("// %s\n" % head)
        for w in words:
            f.write("%0*x\n" % (digits, w))


def nonzero(tok):
    return any(float(x) != 0.0 for x in tok)


def cmd_occ(vdir, prefix):
    s4 = records(vdir + "/s4_modsym.txt")
    s5 = records(vdir + "/s5_map_freq.txt")
    s6 = records(vdir + "/s6_ifft_in.txt")
    if len(s5) != len(s6) or len(s5) % 64 != 0:
        raise SystemExit("occ: s5/s6 haben %d/%d Datensaetze" % (len(s5), len(s6)))
    nsf = len(s5) // 64
    words = []
    nnz5 = nnz6 = 0
    for n, ((h5, d5), (h6, d6)) in enumerate(zip(s5, s6)):
        for h in (h5, h6):
            if int(h["sf"]) != n // 64 or int(h["sym"]) != n % 64 or int(h["len"]) != 64:
                raise SystemExit("occ: Datensatz %d nicht in der Folge (sf, sym)" % n)
        if len(d5) != 64 or len(d6) != 64:
            raise SystemExit("occ: Datensatz %d hat nicht 64 Zeilen" % n)
        for k in range(64):
            b5 = 1 if nonzero(d5[k]) else 0
            b6 = 1 if nonzero(d6[k]) else 0
            nnz5 += b5
            nnz6 += b6
            words.append(b6 << 1 | b5)
    act = [0] * (8 * nsf)
    nskip = 0
    for h, d in s4:
        sf = int(h["sf"])
        kind = h["kind"]
        n = int(h["len"])
        if n != len(d) or n == 0:
            raise SystemExit("occ: s4-Datensatz unbrauchbar: %r" % h)
        if sf >= nsf:
            # Kanal fuer einen Subframe hinter dem Ende von s5/s6 (ul_mix: das UE bildet
            # den naechsten Subframe schon ab): kein Sollwert vorhanden, nicht verwendet
            nskip += 1
            continue
        if kind in KINDS_SLOT:
            pos = int(h["slot"])
        elif kind == "dlctrl":
            pos = 4
        elif kind == "ulctrl":
            pos = 4 + int(h["slot"])
        elif kind == "syncinfo":
            pos = 6
        elif kind == "rach":
            pos = 7
        else:
            raise SystemExit("occ: unbekanntes kind %s" % kind)
        if act[8 * sf + pos]:
            raise SystemExit("occ: Kanal doppelt: %r" % h)
        act[8 * sf + pos] = n
    write_hex(prefix + ".occ.hex", words, 1)
    write_hex(prefix + ".act.hex", act, 4)
    with open(prefix + ".meta", "w") as f:
        f.write("NSF=%d\nNWORDS=%d\nNNZ5=%d\nNNZ6=%d\nNCHAN=%d\nNSKIP=%d\n"
                % (nsf, len(words), nnz5, nnz6, sum(1 for x in act if x), nskip))


def cell_order(path):
    rows = []
    with open(path) as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            idx, sym, sc, pil = (int(x) for x in line.split())
            if idx != len(rows):
                raise SystemExit("%s: cell_idx nicht fortlaufend" % path)
            rows.append((sym, sc, pil))
    return rows


def cmd_grid(root, out):
    dl = cell_order(root + "/docs/data/01_phy_common/cell_order_dl_slot0.txt")
    ul = cell_order(root + "/docs/data/01_phy_common/cell_order_ul_slot0.txt")
    cell = []
    cnt = []
    # T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0. Slot-Versatz laut Kopf der cell_order-Dateien:
    # DL +15*slot; UL +15*slot, ab Slot 2 zusaetzlich +4. In Subframe 0 fehlt Slot 3
    # (DL: Sync-Block, D09 §10 Nr. 5; UL: RA-Block, D09 §10 Nr. 12).
    for t in range(4):
        base = dl if t < 2 else ul
        for slot in range(4):
            if (t & 1) and slot == 3:
                cnt.append(t << 12 | slot << 10 | 0)
                continue
            off = 15 * slot + (4 if (t >= 2 and slot >= 2) else 0)
            lo = min(r[0] for r in base)
            hi = max(r[0] for r in base)
            for sym, sc, pil in base:
                first = 1 if sym == lo else 0
                last = 1 if sym == hi else 0
                cell.append(t << 17 | slot << 15 | (sym + off) << 9 | sc << 3 | pil << 2 | first << 1 | last)
            cnt.append(t << 12 | slot << 10 | len(base))
    write_hex(out + "/cell.hex", cell, 5)
    write_hex(out + "/cnt.hex", cnt, 4)

    listed = {}
    with open(root + "/ref/vectors/tables/data_bin_order.txt") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            k, a, b = (int(x) for x in line.split())
            listed[k] = (a, b)
    write_hex(out + "/bord.hex",
              [(4 | listed[k][0] << 1 | listed[k][1]) if k in listed else 0 for k in range(64)], 1)

    pord = [int(l) for l in open(root + "/ref/vectors/tables/pilot_bin_order.txt")
            if not l.startswith("#") and l.strip()]
    write_hex(out + "/pord.hex", pord, 2)

    def occ(name):
        recs = records(root + "/ref/vectors/tables/%s.txt" % name)
        if len(recs) != 1 or len(recs[0][1]) != 64:
            raise SystemExit("grid: %s unerwartet" % name)
        return [1 if nonzero(t) else 0 for t in recs[0][1]]
    s0 = occ("S0_freq")
    s1 = occ("S1_freq")
    write_hex(out + "/pre.hex", s0 + s0 + s1, 1)
    with open(out + "/grid.meta", "w") as f:
        f.write("NCELL=%d\nNDL=%d\nNUL=%d\nNS0=%d\nNS1=%d\n" % (len(cell), len(dl), len(ul), sum(s0), sum(s1)))


def cmd_truth(root, out):
    """Soll-Tabelle {cls, sc_type, pilot_idx, ndata} fuer alle type x pilot x Restbits x Bin.

    Quellen: subcarrier_alloc aus ref/vectors/tables/cfg.txt (0 NULL, 1 PILOT, 2 DATA),
    tables/pilot_bin_order.txt, tables/S0_freq.txt, S1_freq.txt und die Bedingung aus
    H/phy/phy_common.c:156-157. Typen nach docs/abweichungen/ap01.md §3.
    """
    alloc = None
    for line in open(root + "/ref/vectors/tables/cfg.txt"):
        w = line.split()
        if w and w[0] == "subcarrier_alloc":
            alloc = [int(x) for x in w[1:]]
    if alloc is None or len(alloc) != 64:
        raise SystemExit("truth: subcarrier_alloc fehlt")
    pord = [int(l) for l in open(root + "/ref/vectors/tables/pilot_bin_order.txt")
            if not l.startswith("#") and l.strip()]
    s0 = [1 if nonzero(t) else 0 for t in records(root + "/ref/vectors/tables/S0_freq.txt")[0][1]]
    s1 = [1 if nonzero(t) else 0 for t in records(root + "/ref/vectors/tables/S1_freq.txt")[0][1]]
    chan = (2, 3, 7, 8, 9)
    words = []
    for typ in range(16):
        for pil in range(2):
            for rest in range(2):          # uebrige Bits alle 0 / alle 1: ohne Einfluss
                for k in range(64):
                    a = alloc[k]
                    c = 0
                    if typ in chan:
                        if a == 2 or (pil == 0 and a != 0):
                            c = 2
                        elif a == 1:
                            c = 1
                    elif typ == 1:
                        c = 1 if (a == 1 and pil) else 0
                    elif typ in (4, 5):
                        c = 3 if s0[k] else 0
                    elif typ == 6:
                        c = 3 if s1[k] else 0
                    pidx = pord.index(k) if a == 1 else 0
                    nd = 0
                    if typ in chan:
                        nd = sum(1 for x in alloc if x == 2 or (pil == 0 and x != 0))
                    words.append(c << 11 | a << 9 | pidx << 6 | nd)
    write_hex(out + "/truth.hex", words, 4)


def symtab(root):
    return [int(l, 16) for l in open(root + "/rtl/rom/symtab_v1.hex") if not l.startswith("//") and l.strip()]


def lookups(tab):
    """Folge der TB: role 0/1, sf 0..7, sym 0..63; Wort {tx_ent, rx_ent, tx-Felder, rx-Felder}.

    Tabellenwahl nach ARCH §9 ("Symboltabelle TX / RX": BS DL / UL, UE UL / DL).
    """
    out = []
    for role in range(2):
        for sf in range(8):
            for sym in range(64):
                sf0 = 64 if sf == 0 else 0
                dl = tab[sf0 + sym]
                ul = tab[128 + sf0 + sym]
                tx, rx = (dl, ul) if role == 0 else (ul, dl)
                out.append(tx << 36 | rx << 24 | (tx & 0xffc) << 12 | (rx & 0xffc))
    return out


def cmd_rw(root, out):
    tab = symtab(root)
    if len(tab) != 256:
        raise SystemExit("rw: symtab_v1.hex hat %d Worte" % len(tab))
    rnd = random.Random(0x13AB)
    pat = [rnd.getrandbits(32) for _ in range(256)]
    # garantiert: jedes der 12 Bits kommt an jeder Stelle als 0 und 1 vor (Adresse und Inverses)
    for i in range(0, 256, 2):
        pat[i + 1] = (pat[i + 1] & ~0xfff) | (~pat[i] & 0xfff)
    q = [rnd.getrandbits(32) for _ in range(256)]
    tab_p = [w & 0xfff for w in pat]
    tab_q = []
    for i in range(256):
        strb = i % 16
        w = tab_p[i]
        if strb & 1:
            w = (w & 0xf00) | (q[i] & 0x0ff)
        if strb & 2:
            w = (w & 0x0ff) | (q[i] & 0xf00)
        tab_q.append(w)
    oor = [256, 257, 511, 512, 767, 1023]
    write_hex(out + "/pat.hex", pat, 8)
    write_hex(out + "/q.hex", q, 8)
    write_hex(out + "/oor.hex", oor, 3)
    # Lesestrom: Vorgabe, Bereich ausserhalb (vor und nach dem Beschreiben = 0), Vorgabe erneut
    # (Schreiben ausserhalb darf nichts veraendern), Muster P, Muster Q, Q nach rst
    rd = tab + [0] * len(oor) + [0] * len(oor) + tab + tab_p + tab_q + tab_q
    write_hex(out + "/rd.hex", rd, 8)
    lk = lookups(tab) + lookups(tab_p) + lookups(tab_q) + lookups(tab_q)
    write_hex(out + "/lk.hex", lk, 12)
    # AXI-Lauf: Vorgabe, Muster P, ein Wort ausserhalb
    write_hex(out + "/axi.hex", tab + tab_p + [0], 8)
    with open(out + "/rw.meta", "w") as f:
        f.write("NRD=%d\nNLK=%d\nNOOR=%d\n" % (len(rd), len(lk), len(oor)))


def main():
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "occ":
        cmd_occ(a[1], a[2])
    elif len(a) == 3 and a[0] == "grid":
        cmd_grid(a[1], a[2])
    elif len(a) == 3 and a[0] == "truth":
        cmd_truth(a[1], a[2])
    elif len(a) == 3 and a[0] == "rw":
        cmd_rw(a[1], a[2])
    else:
        sys.stderr.write(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
