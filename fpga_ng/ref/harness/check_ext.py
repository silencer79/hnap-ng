#!/usr/bin/env python3
"""check_ext.py - Vergleichshilfen für gen_vectors_ext.sh (AP-H1). Exit 0 = Prüfung bestanden.

  data     A B          Datenzeilen gleich (Kopfzeilen '#' werden ignoriert)
  softtail A B          Softbit-Datensätze (r2/b2) gleich bis auf die von phy_demod_soft nicht geschriebenen
                        letzten Positionen je Datenslot (D09 §7.3); Kopfzeilen ignoriert
  softcnt  A B          Softbit-Datensätze nach dem Deinterleaver (r3/b3): je Datenslot höchstens so viele
                        Abweichungen wie ungeschriebene Positionen; 64er-Datensätze (ULCTRL) nur an Position
                        62/63, übrige Steuerkanäle exakt; Kopfzeilen ignoriert
  tail127  A            alle ungeschriebenen Positionen (r2/b2) sind 127
  kv       FILE KEY OP VALUE   Zeile "KEY wert" in FILE; OP: eq ne ge le
  grepc    FILE REGEX OP N     Anzahl Zeilen mit REGEX
  synccons Q0           q0_sync_events.txt: nachgerechnete Werte (dt, dtau, nu_hat, g_hat) passen zu timer,
                        NCO-Frequenzwort und Akquisitionsentscheidung der Bibliothek
"""
import re
import sys

BPS = {1008: 2, 1000: 2, 2016: 4, 2008: 4, 3024: 6, 3016: 6, 4032: 8}


def tail_len(n):
    """Anzahl der von phy_demod_soft (phy_common.c:184) nicht geschriebenen Softbits eines Datenslots."""
    if n not in BPS:
        return 0
    bps = BPS[n]
    written = -(-(n - bps) // bps) * bps
    return n - written


def recs(fn):
    out = []
    with open(fn) as f:
        for line in f:
            if line.startswith('#'):
                out.append([])
            elif out:
                out[-1].append(line.strip())
            else:
                raise SystemExit("%s: Daten vor der ersten Kopfzeile" % fn)
    return out


def cmp_op(a, op, b):
    return {'eq': a == b, 'ne': a != b, 'ge': a >= b, 'le': a <= b}[op]


def main():
    cmd = sys.argv[1]
    if cmd == 'data':
        a = [l for l in open(sys.argv[2]) if not l.startswith('#')]
        b = [l for l in open(sys.argv[3]) if not l.startswith('#')]
        if a != b:
            raise SystemExit("data: %s und %s unterscheiden sich (%d/%d Zeilen)" % (sys.argv[2], sys.argv[3], len(a), len(b)))
        print("data ok: %d Zeilen" % len(a))
    elif cmd in ('softtail', 'softcnt'):
        a, b = recs(sys.argv[2]), recs(sys.argv[3])
        if len(a) != len(b):
            raise SystemExit("%s: Datensatzzahl %d != %d" % (cmd, len(a), len(b)))
        ndiff = 0
        for i, (x, y) in enumerate(zip(a, b)):
            if len(x) != len(y):
                raise SystemExit("%s: Datensatz %d: Laenge %d != %d" % (cmd, i, len(x), len(y)))
            t = tail_len(len(x))
            d = [j for j in range(len(x)) if x[j] != y[j]]
            ndiff += len(d)
            if cmd == 'softtail' and any(j < len(x) - t for j in d):
                raise SystemExit("softtail: Datensatz %d: Abweichung ausserhalb der letzten %d Positionen" % (i, t))
            if cmd == 'softcnt' and len(x) == 64:
                # ULCTRL der BS (phy_bs.c:386-387): phy_demod_soft laesst auch hier die letzten 2 Softbits
                # ungeschrieben; kein Interleaver, der Decoder benutzt nur die ersten 60
                if any(j < 62 for j in d):
                    raise SystemExit("softcnt: Datensatz %d (Steuerkanal): Abweichung vor Position 62" % i)
            elif cmd == 'softcnt' and len(d) > t:
                raise SystemExit("softcnt: Datensatz %d: %d Abweichungen > %d" % (i, len(d), t))
        print("%s ok: %d Datensaetze, %d Abweichungen an ungeschriebenen Positionen" % (cmd, len(a), ndiff))
    elif cmd == 'tail127':
        a = recs(sys.argv[2])
        bad = 0
        for x in a:
            t = tail_len(len(x))
            if t == 0:
                raise SystemExit("tail127: unerwartete Datensatzlaenge %d" % len(x))
            if any(v != '127' for v in x[len(x) - t:]):
                bad += 1
        if bad:
            raise SystemExit("tail127: %d von %d Datensaetzen mit ungeschriebenen Positionen != 127" % (bad, len(a)))
        print("tail127 ok: %d Datensaetze" % len(a))
    elif cmd == 'kv':
        fn, key, op, val = sys.argv[2:6]
        for line in open(fn):
            p = line.split()
            if len(p) >= 2 and p[0] == key:
                if not cmp_op(float(p[1]), op, float(val)):
                    raise SystemExit("kv: %s: %s = %s, verlangt %s %s" % (fn, key, p[1], op, val))
                print("kv ok: %s = %s (%s %s)" % (key, p[1], op, val))
                return
        raise SystemExit("kv: %s: Schluessel %s fehlt" % (fn, key))
    elif cmd == 'grepc':
        fn, rx, op, val = sys.argv[2:6]
        n = sum(1 for line in open(fn) if re.search(rx, line))
        if not cmp_op(n, op, int(val)):
            raise SystemExit("grepc: %s: %d Zeilen mit /%s/, verlangt %s %s" % (fn, n, rx, op, val))
        print("grepc ok: %d Zeilen mit /%s/ (%s %s)" % (n, rx, op, val))
    elif cmd == 'synccons':
        # Konsistenz der im Harness nachgerechneten Werte mit den Entscheidungen der Bibliothek:
        #   detect: timer == (64 + dt) % 32 + 64          (ofdmframesync.c:635-638)
        #   s0b:    timer == 68 - dtau                    (ofdmframesync.c:713,743)
        #           dtheta == nco_constrain(nu_hat)       (nco.c:343-356, float-Arithmetik)
        #   s1:     acq == (|g_hat| > 0.30 und |arg g_hat| < 0.1*pi)   (ofdmframesync.c:822)
        import numpy as np
        f32 = np.float32

        def constrain(theta):
            p = f32(np.float64(f32(theta)) * 0.159154943091895)
            fpart = f32(p - f32(int(p)))
            if fpart < 0:
                fpart = f32(fpart + f32(1.0))
            return int(f32(fpart * f32(4294967295.0))) & 0xffffffff

        n = {'detect': 0, 's0b': 0, 's1': 0}
        bad = []
        for line in open(sys.argv[2]):
            if line.startswith('#'):
                continue
            kv = dict(x.split('=', 1) for x in line.split() if '=' in x)
            ev = kv.get('ev')
            if ev == 'detect':
                n[ev] += 1
                if int(kv['timer']) != (64 + int(kv['dt'])) % 32 + 64 or not float(kv['s_abs']) > 0.35:
                    bad.append(line)
            elif ev == 's0b':
                n[ev] += 1
                if int(kv['timer']) != 68 - int(kv['dtau']):
                    bad.append(line)
                elif abs(((constrain(float(kv['nu_hat'])) - int(kv['dtheta'], 16) + 2**31) % 2**32) - 2**31) > 0:
                    bad.append(line)
            elif ev == 's1':
                n[ev] += 1
                # numerisch knappe Faelle (innerhalb 1e-5 der Schwelle) werden nicht gewertet
                ga, gp = float(kv['g_abs']), abs(float(kv['g_arg']))
                if abs(ga - 0.30) > 1e-5 and abs(gp - 0.1 * np.pi) > 1e-5:
                    if int(kv['acq']) != int(ga > 0.30 and gp < 0.1 * np.pi):
                        bad.append(line)
        if bad:
            raise SystemExit("synccons: %d inkonsistente Ereignisse, erstes: %s" % (len(bad), bad[0].strip()[:200]))
        if min(n.values()) == 0:
            raise SystemExit("synccons: Ereignisse fehlen %s" % n)
        print("synccons ok: %d detect, %d s0b, %d s1 konsistent" % (n['detect'], n['s0b'], n['s1']))
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
