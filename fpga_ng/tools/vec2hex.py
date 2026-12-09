#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""vec2hex.py - Vektordateien der C-Referenz (Format D09 §8.2) <-> $readmemh.

Vorwaerts (Standard):
    vec2hex.py [-f FMT] [-k KEYS] <vektor.txt> <ausgabe-praefix>
erzeugt
    <praefix>.hex   Datenworte aller Datensaetze hintereinander, ein Wort je
                    Zeile, $readmemh-lesbar. Mehrere Spalten einer Zeile werden
                    zu einem Wort verkettet, Spalte 0 steht in den oberen Bits.
    <praefix>.idx   Index, $readmemh-lesbar, 32-bit-Worte, je Datensatz NF Worte:
                    [0] Offset des ersten Wortes in .hex, [1] Laenge in Worten,
                    [2..] die mit -k gewaehlten Kopfzeilen-Schluessel.
    <praefix>.hdr   die Kopfzeilen woertlich, eine je Datensatz (fuer --reverse).
    <praefix>.meta  KEY=VALUE (make-/shell-lesbar): NREC, NWORDS, WIDTH, DIGITS,
                    NF, FIELDS, FMT, MAXLEN, SRC.

Rueckwaerts:
    vec2hex.py --reverse [--hex H] [--idx I] <praefix> <ausgabe.txt>
baut aus .hex/.idx/.hdr/.meta wieder die Textdatei. --hex/--idx erlauben, die von
einer Testbench geschriebenen Dateien einzusetzen; Laengen aus .idx werden gegen
'len=N' der Kopfzeilen geprueft.

Spaltenformate (-f, kommagetrennt, eine Angabe je Spalte):
    hN   hexadezimal, N bit          (Bytes: h8)
    uN   dezimal vorzeichenlos, N bit
    sN   dezimal vorzeichenbehaftet, N bit, Zweierkomplement
    f32  Gleitkomma '%.9e' als IEEE-754-single-Bitmuster (verlustfrei, D09 §8.2)
    auto (Standard): '*_bytes.txt' und 'scramble_mask.txt' -> h8; Spalten mit
         '.'/'e'/'inf'/'nan' -> f32; sonst dezimal mit kleinster durch 4 teilbarer
         Breite ueber die ganze Datei (s, falls ein negativer Wert vorkommt).

Kopfzeilen: '# key=value ... len=N' gefolgt von genau N Datenzeilen (sonst Fehler).
Eine Kopfzeile ohne 'len=' (tables/*.txt, dl_assign.txt) leitet einen Datensatz ein,
der bis zur naechsten Kopfzeile bzw. zum Dateiende reicht.

Index-Schluessel (-k, Standard sf,sym,kind,slot,mcs,user,type,pn_reset): ganzzahlige
Werte als 32-bit-Zweierkomplement; fehlender Schluessel = 0x80000000;
kind: dlslot=0 dlctrl=1 syncinfo=2 ulslot=3 ulctrl=4 rach=5;
type: pilot=0 nopilot=1 S0a=2 S0b=3 S1=4 zero=5 unwritten=6.

Exit-Code: 0 ok, 2 Format-/Eingabefehler. Nur Standardbibliothek; deterministisch
(gleiche Eingabe -> bytegleiche Ausgabe, keine Zeitstempel).
"""
import argparse
import os
import re
import struct
import sys

MISSING = 0x80000000
ENUMS = {
    "kind": {"dlslot": 0, "dlctrl": 1, "syncinfo": 2, "ulslot": 3, "ulctrl": 4, "rach": 5},
    "type": {"pilot": 0, "nopilot": 1, "S0a": 2, "S0b": 3, "S1": 4, "zero": 5, "unwritten": 6},
}
DEFAULT_KEYS = "sf,sym,kind,slot,mcs,user,type,pn_reset"
HEX_NAMES = re.compile(r"(_bytes\.txt|^scramble_mask\.txt)$")
RE_LEN = re.compile(r"(?:^|\s)len=(\d+)\s*$")
RE_KV = re.compile(r"^([A-Za-z_][A-Za-z_0-9]*)=(\S+)$")
RE_INT = re.compile(r"^-?\d+$")
RE_HEX = re.compile(r"^[0-9a-fA-F]+$")
RE_FMT = re.compile(r"^(?:([hus])(\d+)|(f32))$")


class VecError(Exception):
    pass


def parse_records(path):
    """-> Liste (kopfzeile, explizite_laenge|None, [zeilen als token-listen])."""
    recs = []
    cur = None
    with open(path, "r", newline="") as fh:
        for lno, raw in enumerate(fh, 1):
            if not raw.endswith("\n"):
                raise VecError("%s:%d: letzte Zeile ohne Zeilenende" % (path, lno))
            line = raw[:-1]
            if line.startswith("#"):
                if cur is not None and cur[1] is not None and len(cur[2]) != cur[1]:
                    raise VecError("%s:%d: Datensatz '%s' hat %d Datenzeilen statt len=%d"
                                   % (path, lno, cur[0], len(cur[2]), cur[1]))
                m = RE_LEN.search(line)
                cur = (line, int(m.group(1)) if m else None, [])
                recs.append(cur)
                continue
            if cur is None:
                raise VecError("%s:%d: Datenzeile vor der ersten Kopfzeile "
                               "(keine Vektordatei nach D09 §8.2)" % (path, lno))
            toks = line.split(" ")
            if line == "" or "" in toks:
                raise VecError("%s:%d: leere Zeile oder mehrfaches Leerzeichen" % (path, lno))
            if cur[1] is not None and len(cur[2]) >= cur[1]:
                raise VecError("%s:%d: mehr Datenzeilen als len=%d in '%s'"
                               % (path, lno, cur[1], cur[0]))
            cur[2].append(toks)
    if cur is not None and cur[1] is not None and len(cur[2]) != cur[1]:
        raise VecError("%s: letzter Datensatz '%s' hat %d Datenzeilen statt len=%d"
                       % (path, cur[0], len(cur[2]), cur[1]))
    return recs


def parse_fmt(spec):
    cols = []
    for item in spec.split(","):
        m = RE_FMT.match(item)
        if not m:
            raise VecError("unbekanntes Spaltenformat '%s'" % item)
        if m.group(3):
            cols.append(("f", 32))
        else:
            w = int(m.group(2))
            if w < 1 or w > 64:
                raise VecError("Breite ausserhalb 1..64 in '%s'" % item)
            cols.append((m.group(1), w))
    return cols


def fmt_str(cols):
    return ",".join("f32" if k == "f" else "%s%d" % (k, w) for k, w in cols)


def is_float_tok(t):
    tl = t.lower()
    return ("." in tl) or ("e" in tl) or ("inf" in tl) or ("nan" in tl)


def auto_fmt(path, recs):
    rows = [r for rec in recs for r in rec[2]]
    if not rows:
        return [("h", 8)] if HEX_NAMES.search(os.path.basename(path)) else [("u", 4)]
    ncol = len(rows[0])
    if HEX_NAMES.search(os.path.basename(path)):
        return [("h", 8)] * ncol
    cols = []
    for c in range(ncol):
        vals = [r[c] for r in rows if len(r) > c]
        if any(is_float_tok(t) for t in vals):
            cols.append(("f", 32))
            continue
        ints = []
        for t in vals:
            if not RE_INT.match(t):
                raise VecError("%s: Wert '%s' in Spalte %d ist weder dezimal noch Gleitkomma"
                               % (path, t, c))
            ints.append(int(t))
        lo, hi = min(ints), max(ints)
        if lo < 0:
            w = 4
            while not (-(1 << (w - 1)) <= lo and hi < (1 << (w - 1))):
                w += 4
            cols.append(("s", w))
        else:
            w = 4
            while hi >= (1 << w):
                w += 4
            cols.append(("u", w))
    return cols


def enc_tok(tok, kind, w, where):
    if kind == "h":
        if not RE_HEX.match(tok):
            raise VecError("%s: '%s' ist nicht hexadezimal" % (where, tok))
        v = int(tok, 16)
        if v >> w:
            raise VecError("%s: '%s' passt nicht in %d bit" % (where, tok, w))
        return v
    if kind == "f":
        try:
            x = float(tok)
        except ValueError:
            raise VecError("%s: '%s' ist keine Gleitkommazahl" % (where, tok))
        return struct.unpack("<I", struct.pack("<f", x))[0]
    if not RE_INT.match(tok):
        raise VecError("%s: '%s' ist nicht dezimal" % (where, tok))
    v = int(tok)
    if kind == "u":
        if v < 0 or v >> w:
            raise VecError("%s: %d passt nicht in u%d" % (where, v, w))
        return v
    if not (-(1 << (w - 1)) <= v < (1 << (w - 1))):
        raise VecError("%s: %d passt nicht in s%d" % (where, v, w))
    return v & ((1 << w) - 1)


def dec_field(v, kind, w):
    if kind == "h":
        return "%0*x" % ((w + 3) // 4, v)
    if kind == "u":
        return "%d" % v
    if kind == "s":
        return "%d" % (v - (1 << w) if v >> (w - 1) else v)
    return "%.9e" % struct.unpack("<f", struct.pack("<I", v))[0]


def header_keys(line):
    d = {}
    for tok in line[1:].split():
        m = RE_KV.match(tok)
        if m and m.group(1) not in d:
            d[m.group(1)] = m.group(2)
    return d


def key_word(key, kv, where):
    if key not in kv:
        return MISSING
    val = kv[key]
    if RE_INT.match(val):
        v = int(val)
        if not (-(1 << 31) <= v < (1 << 31)) or (v & 0xFFFFFFFF) == MISSING:
            raise VecError("%s: %s=%s nicht als 32-bit-Indexwort darstellbar" % (where, key, val))
        return v & 0xFFFFFFFF
    if key in ENUMS and val in ENUMS[key]:
        return ENUMS[key][val]
    raise VecError("%s: %s=%s ist nicht ganzzahlig und hat keine Aufzaehlung" % (where, key, val))


def write_file(path, text):
    with open(path, "w", newline="") as fh:
        fh.write(text)


def forward(args):
    recs = parse_records(args.src)
    cols = auto_fmt(args.src, recs) if args.fmt == "auto" else parse_fmt(args.fmt)
    width = sum(w for _, w in cols)
    digits = (width + 3) // 4
    keys = [k for k in args.keys.split(",") if k]
    fields = ["offset", "len"] + keys
    hexl, idxl, hdrl = [], [], []
    off = 0
    maxlen = 0
    for ri, (hdr, _explen, rows) in enumerate(recs):
        where = "%s: Datensatz %d" % (args.src, ri)
        kv = header_keys(hdr)
        hexl.append("// rec %d off %d len %d: %s" % (ri, off, len(rows), hdr))
        for li, toks in enumerate(rows):
            if len(toks) != len(cols):
                raise VecError("%s Zeile %d: %d Spalten statt %d (Format %s)"
                               % (where, li, len(toks), len(cols), fmt_str(cols)))
            word = 0
            for tok, (kind, w) in zip(toks, cols):
                word = (word << w) | enc_tok(tok, kind, w, "%s Zeile %d" % (where, li))
            hexl.append("%0*x" % (digits, word))
        idxl.append("// rec %d: %s" % (ri, hdr))
        idxl.append("%08x" % off)
        idxl.append("%08x" % len(rows))
        for k in keys:
            idxl.append("%08x" % key_word(k, kv, where))
        hdrl.append(hdr)
        off += len(rows)
        maxlen = max(maxlen, len(rows))
    pre = args.dst
    os.makedirs(os.path.dirname(os.path.abspath(pre)), exist_ok=True)
    write_file(pre + ".hex", "".join(l + "\n" for l in hexl))
    write_file(pre + ".idx", "".join(l + "\n" for l in idxl))
    write_file(pre + ".hdr", "".join(l + "\n" for l in hdrl))
    meta = [("NREC", len(recs)), ("NWORDS", off), ("WIDTH", width), ("DIGITS", digits),
            ("NF", len(fields)), ("FIELDS", ",".join(fields)), ("FMT", fmt_str(cols)),
            ("MAXLEN", maxlen), ("SRC", os.path.basename(args.src))]
    write_file(pre + ".meta", "".join("%s=%s\n" % kvp for kvp in meta))
    return 0


def read_memh(path, what):
    """Liest eine einfache $readmemh-Datei (ein Wort je Zeile, //-Kommentare)."""
    words = []
    with open(path, "r", newline="") as fh:
        for lno, raw in enumerate(fh, 1):
            line = raw.split("//", 1)[0].strip()
            if not line:
                continue
            for tok in line.split():
                if not RE_HEX.match(tok):
                    raise VecError("%s:%d: '%s' ist kein Hexwort (%s)" % (path, lno, tok, what))
                words.append(tok)
    return words


def reverse(args):
    pre = args.src
    meta = {}
    with open(pre + ".meta", "r") as fh:
        for line in fh:
            k, _, v = line.rstrip("\n").partition("=")
            meta[k] = v
    cols = parse_fmt(meta["FMT"])
    width = sum(w for _, w in cols)
    nf = int(meta["NF"])
    if width != int(meta["WIDTH"]):
        raise VecError("%s.meta: WIDTH passt nicht zu FMT" % pre)
    with open(pre + ".hdr", "r", newline="") as fh:
        hdrs = [l[:-1] for l in fh]
    data = [int(t, 16) for t in read_memh(args.hex or pre + ".hex", "Daten")]
    idx = [int(t, 16) for t in read_memh(args.idx or pre + ".idx", "Index")]
    if len(idx) != nf * len(hdrs):
        raise VecError("Index hat %d Worte, erwartet %d Datensaetze x %d Felder"
                       % (len(idx), len(hdrs), nf))
    out = []
    pos = 0
    for ri, hdr in enumerate(hdrs):
        off, n = idx[ri * nf], idx[ri * nf + 1]
        if off != pos:
            raise VecError("Datensatz %d: Offset %d im Index, erwartet %d" % (ri, off, pos))
        m = RE_LEN.search(hdr)
        if m and int(m.group(1)) != n:
            raise VecError("Datensatz %d: Index-Laenge %d, Kopfzeile sagt len=%s"
                           % (ri, n, m.group(1)))
        if pos + n > len(data):
            raise VecError("Datensatz %d: Daten enden bei Wort %d, gebraucht %d"
                           % (ri, len(data), pos + n))
        out.append(hdr)
        for word in data[pos:pos + n]:
            if word >> width:
                raise VecError("Datensatz %d: Wort %x breiter als %d bit" % (ri, word, width))
            toks = []
            sh = width
            for kind, w in cols:
                sh -= w
                toks.append(dec_field((word >> sh) & ((1 << w) - 1), kind, w))
            out.append(" ".join(toks))
        pos += n
    if pos != len(data):
        raise VecError("%d Datenworte uebrig (Index deckt %d von %d)" % (len(data) - pos, pos, len(data)))
    write_file(args.dst, "".join(l + "\n" for l in out))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="HNAP-Vektoren (D09 §8.2) <-> $readmemh")
    ap.add_argument("--reverse", action="store_true", help="aus .hex/.idx/.hdr/.meta die Textdatei bauen")
    ap.add_argument("-f", "--fmt", default="auto", help="Spaltenformate, z. B. h8 | s16,s16,s12,s12 | f32,f32")
    ap.add_argument("-k", "--keys", default=DEFAULT_KEYS, help="Kopfzeilen-Schluessel im Index")
    ap.add_argument("--hex", help="(--reverse) Datendatei statt <praefix>.hex")
    ap.add_argument("--idx", help="(--reverse) Indexdatei statt <praefix>.idx")
    ap.add_argument("src", help="Vektordatei bzw. Praefix bei --reverse")
    ap.add_argument("dst", help="Ausgabe-Praefix bzw. Textdatei bei --reverse")
    args = ap.parse_args(argv)
    try:
        return reverse(args) if args.reverse else forward(args)
    except (VecError, OSError, KeyError, ValueError) as exc:
        sys.stderr.write("vec2hex.py: FEHLER: %s\n" % exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
