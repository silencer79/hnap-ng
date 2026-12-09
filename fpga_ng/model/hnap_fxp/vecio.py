"""
vecio.py - Ein-/Ausgabe der Vektordateien im Format D09 §8.2 (AP-M1).

Format: Datensatz = Kopfzeile '# key=value ... len=N' + genau N Datenzeilen, je Zeile ein Wert
oder ein Tupel (durch Leerzeichen getrennt). Dieselben Dateien liest tools/vec2hex.py (AP-00);
alles, was das Model als Erwartungsdatei (Ebene B) schreibt, hat deshalb dieses Format.
"""
import os

HEXB = lambda l: int(l, 16)
DEC = lambda l: int(l)
INTS = lambda l: tuple(int(x) for x in l.split())
FLTS = lambda l: tuple(float(x) for x in l.split())
TOKS = lambda l: tuple(l.split())          # unveränderte Textspalten (für exakten Textvergleich)


def read_records(fn, conv=DEC):
    """Liest eine Vektordatei -> Liste von (kopf: dict[str, str], daten: list).
    Prüft 'len=N' gegen die Zahl der Datenzeilen."""
    recs = []
    with open(fn) as f:
        for ln, l in enumerate(f, 1):
            l = l.strip()
            if not l:
                continue
            if l.startswith('#'):
                h = {}
                for tok in l[1:].split():
                    if '=' in tok:
                        k, v = tok.split('=', 1)
                        h[k] = v
                recs.append((h, []))
            else:
                if not recs:
                    raise ValueError('%s:%d: Daten vor der ersten Kopfzeile' % (fn, ln))
                recs[-1][1].append(conv(l))
    for h, d in recs:
        if 'len' in h and int(h['len']) != len(d):
            raise ValueError('%s: Datensatz %r hat %d Zeilen statt len=%s' % (fn, h, len(d), h['len']))
    return recs


def fmt_row(v):
    if isinstance(v, (tuple, list)):
        return ' '.join(str(x) for x in v)
    return str(v)


def write_records(fn, recs, fmt=fmt_row):
    """Schreibt Datensätze [(kopf: dict oder Liste von (k, v), daten)] ; 'len' wird neu gesetzt."""
    d = os.path.dirname(fn)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(fn, 'w') as f:
        for h, data in recs:
            items = list(h.items()) if isinstance(h, dict) else list(h)
            items = [(k, v) for k, v in items if k != 'len']
            f.write('# ' + ' '.join('%s=%s' % kv for kv in items) + ' len=%d\n' % len(data))
            for v in data:
                f.write(fmt(v) + '\n')


def hexbyte(v):
    return '%02x' % v


def load_cfg(fn):
    """cfg.txt -> dict; 'mcs' -> {idx: dict(bps, fec, tbs, enc, nsym)}; Listen als int-Listen."""
    cfg = {'mcs': {}}
    for l in open(fn):
        if l.startswith('#') or not l.strip():
            continue
        t = l.split()
        if t[0] == 'mcs' and len(t) > 3:
            cfg['mcs'][int(t[1])] = dict(bps=int(t[2]), fec=t[3], tbs=int(t[4]), enc=int(t[5]), nsym=int(t[-1]))
        elif len(t) > 2:
            cfg[t[0]] = [int(x) for x in t[1:]]
        else:
            cfg[t[0]] = t[1]
    return cfg


def load_dl_assign(fn):
    """dl_assign.txt -> {sf: dict(dd[4], ud[4], uc[2], mcs[4])} (mcs -1 = Slot leer)."""
    out = {}
    for l in open(fn):
        if l.startswith('#') or not l.strip():
            continue
        t = [int(x) for x in l.split()]
        out[t[0]] = dict(dd=t[1:5], ud=t[5:9], uc=t[9:11], mcs=t[11:15])
    return out


def load_ul_symbol_alloc(fn):
    """ul_symbol_alloc.txt -> {(sf, sym): (alloc, written)}; alloc -1 im RA-Satz."""
    out = {}
    for l in open(fn):
        if l.startswith('#') or not l.strip():
            continue
        sf, sym, alloc, written = (int(x) for x in l.split())
        out[(sf, sym)] = (alloc, written)
    return out
