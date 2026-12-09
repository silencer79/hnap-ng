"""
sync_float.py - Gleitkomma-Nachbildung der Entscheidungen von ofdmframesync (SEEKPLCP ... S1) für den Nachweis
der Pegelunabhängigkeit (AP-M3, PLAN "Wortbreite der Sync-Metriken").

Kein Teil des Golden-Models. Rechnet wie L/src/multichannel/src/ofdmframesync.c:411-461, 580-874 in double
(Schwellen als float32-Konstanten 0.35f / 0.30f / 0.1f*pi), NCO wie L/src/nco/src/nco.c (32-bit-Phase,
1024er-Sinustabelle, nco_constrain mit float32). Eingang: dieselben ganzzahligen Abtastwerte s16.15 wie das
Festkomma-Model. Die Nachbildung wird in run.py bei Nennpegel gegen den Zwischenwert-Dump der C-Referenz
(q0_sync_events.txt) geprüft und dient danach als "float" bei den anderen Pegeln.
"""
import math
import numpy as np

THR_DET = float(np.float32(0.35))
THR_SYNC = float(np.float32(0.30))
PH_MAX = float(np.float32(0.1) * np.float32(math.pi))
SINTAB = np.sin(2.0 * np.pi * np.arange(1024) / 1024.0).astype(np.float32).astype(np.float64)


def constrain(theta):
    """nco_constrain (nco.c:343-356)."""
    p = np.float32(theta) * np.float32(0.159154943091895)
    fpart = np.float32(p - np.float32(int(p)))
    if fpart < 0:
        fpart = np.float32(fpart + np.float32(1.0))
    v = float(fpart) * 4294967296.0
    return 0 if v >= 4294967296.0 else int(v)


def run(samples, s0_sign, s1_sign, s0_time):
    """samples: [(i, q)] s16.15. -> (Ereignisse [(abs, ev, try, acq)], off)."""
    s0 = np.array(s0_sign, dtype=np.float64)
    s1 = np.array(s1_sign, dtype=np.float64)
    w = np.abs(np.asarray(s0_time)) ** 2
    x = np.array([complex(a, b) for a, b in samples]) / 32768.0
    buf = np.zeros(68, dtype=np.complex128)
    ev = []
    state = 0
    timer = 0
    tries = 0
    theta = 0
    dtheta = 0
    g0 = 0.0
    sh0 = 0j
    idx = np.arange(64)

    def s0_metric(win):
        G = np.fft.fft(win) * s0 * (math.sqrt(20.0) / 64.0)
        return np.sum(G[(idx[::2] + 2) % 64] * np.conj(G[idx[::2]])) / 20.0

    for n in range(len(x)):
        v = x[n]
        if state != 0:
            if state == 4:
                return ev, n
            i = ((theta + (1 << 21)) & 0xFFFFFFFF) >> 22
            v = v * complex(SINTAB[(i + 256) & 1023], -SINTAB[i])
            theta = (theta + dtheta) & 0xFFFFFFFF
        buf = np.roll(buf, -1)
        buf[67] = v
        if state == 0:
            timer += 1
            if timer < 64:
                continue
            timer = 0
            win = buf[4:]
            en = float(np.sum(win.real ** 2 + win.imag ** 2))
            det = False
            if en > 0.0:
                g0 = 64.0 / en
                det = abs(s0_metric(win) * g0) > THR_DET
            else:
                g0 = float('inf')
            ev.append((n, 'detect' if det else 'seek', '', ''))
            if det:
                state = 1
                timer = 64
        elif state == 1:
            timer = 0
            sh0 = s0_metric(buf[4:]) * g0
            state = 2
            ev.append((n, 's0a', '', ''))
        elif state == 2:
            timer += 1
            if timer < 32:
                continue
            sh1 = s0_metric(buf[4:]) * g0
            tau = math.atan2((sh0 + sh1).imag, (sh0 + sh1).real) * 32.0 / (2.0 * math.pi)
            r = math.floor(abs(tau) + 0.5)
            timer = 68 - int(math.copysign(r, tau))
            t0 = np.sum(np.conj(buf[0:32]) * buf[32:64] * w[0:32])
            dtheta = constrain(math.atan2(t0.imag, t0.real) / 32.0)
            state = 3
            ev.append((n, 's0b', '', ''))
        elif state == 3:
            timer -= 1
            if timer > 0:
                continue
            tries += 1
            G = np.fft.fft(buf[4:]) * s1 * (math.sqrt(40.0) / 64.0)
            gh = np.sum(G[(idx + 1) % 64] * np.conj(G)) / 40.0 * g0
            acq = abs(gh) > THR_SYNC and abs(math.atan2(gh.imag, gh.real)) < PH_MAX
            ev.append((n, 's1', tries, int(acq)))
            if acq:
                state = 4
                continue
            if tries == 16:
                state = 0
                tries = 0
                theta = 0
                dtheta = 0
            timer = 32
    return ev, (len(x) if state == 4 else -1)


def s0_time_from_sign(s0_sign):
    """Zeitfolge von S0 (Skalierung für arg() unerheblich)."""
    return np.fft.ifft(np.array(s0_sign, dtype=np.float64))
