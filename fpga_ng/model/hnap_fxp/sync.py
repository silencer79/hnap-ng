"""
sync.py - Festkomma-Golden-Model von `hnap_sync` (AP-M3, normativ für AP-24).

Zustandsautomat SEEKPLCP -> S0a -> S0b -> S1 -> RXSYMBOLS nach L/src/multichannel/src/ofdmframesync.c:580-874
(D04 §4.3-§4.6), als retrospektive Verarbeitung aus dem Roh-Ringpuffer (ARCH §5.4). Jede Auswertung ist durch
den Abtastindex n bestimmt, nach dessen Einschieben die Referenz rechnet; step(n) wird genau einmal je Abtastwert
aufgerufen, nachdem er in den Ringpuffer geschrieben wurde.

Festlegungen (docs/abweichungen/apm3.md):

  Fenster      load_window() aus rx_frontend: 64 Abtastwerte mit Endindex n, blocknormiert um e Bit (max |Komponente|
               << e < 2^14), danach FFT s24. Wahrer Wert X_roh = X / 2^e. Die Energie E wird aus den unverschobenen
               Rohwerten gebildet (u38).
  S0-Metrik    P = sum_{i gerade} (S0[i+2] X[i+2]) * conj(S0[i] X[i]), exakt (s53 je Komponente), danach auf eine
               Mantisse s23 abgeschnitten (>> sh, arithmetisch); Wert = Mantisse * 2^(sh - 2e).
  Detektion    |P| > 22,4 * E  <=>  mag_m * 2^(16 + sh - 2e - exp - 2) > THR_DET * E, mit (mag_m, exp) aus dem
               CORDIC-Vektormodus der Mantisse und THR_DET = round(22,4 * 2^16) = 1 468 006. Der Vergleich ist
               ganzzahlig exakt. E = 0 (digitale Stille) -> keine Detektion. dt = round(tau_hat) beeinflusst den
               Ablauf nicht (der Timer ist nach der Detektion immer >= 64, S0a folgt beim nächsten Abtastwert) und
               wird nicht gebildet.
  S0a/S0b      P_a, P_b wie oben. tau' aus arg(P_a + P_b): beide Mantissen auf den größeren Exponenten gebracht
               (>> Differenz), Summe s24 -> CORDIC -> Phase s18; round(tau') = sgn * ((|phase| + 4096) >> 13)
               (halbe Werte von Null weg, wie roundf). Timer bis zum ersten S1-Versuch: 68 - round(tau').
               Die CORDIC-Phase s18 bildet +pi auf -2^17 ab; die Referenz (atan2) liefert bei Imaginärteil >= 0
               +pi: phase = -2^17 und Im >= 0 -> round(tau') = +16.
  CFO          t0 = sum_{i<32} w[i] * conj(rc[i]) * rc[i+32] über die Rohwerte n-67 ... n-4 (n = S0b-Index),
               w = s0_weight.hex (u18.14), exakt; Mantisse z0 (s24) -> CORDIC -> Grobphase ph0 (s18).
               Feinphase: z_j = Mantisse_s24(z_{j-1}^2), j = 1..6 (Winkel * 64); phk = CORDIC-Phase von z_6;
               m = ((ph0 << 6) - phk + 2^17) >> 18; A = phk + (m << 18) (Einheit 2 pi / 2^24);
               Frequenzwort dtheta = A << 3 (2^32 = 2 pi; nu_hat = arg / 32). Ohne die Feinphase (dtheta =
               ph0 << 9) weicht nu_hat bis 6e-7 rad/Abtastwert ab; das kippt einzelne Indizes der 1024er-
               Sinustabelle im S1-Fenster und verfehlt die R-Schwelle 1e-3 (gemessen 1,24e-3).
               NCO-Phase 0 für den Abtastwert n + 1; Abtastwerte <= n bleiben ungemischt (in der Referenz mit
               Frequenz 0 und Phase 0 gemischt).
  S1           Q = sum_i (S1[i+1] X[i+1]) * conj(S1[i] X[i]) über das gemischte Fenster; Akquisition, wenn
               |Q| > 19,2 * E0 (E0 = Energie des letzten SEEK-Fensters; THR_SYNC = round(19,2 * 2^16) = 1 258 291)
               und |phase| <= 13107 (|arg Q| < 0,1 pi; 0,1 pi = 13107,2 Einheiten).
               Höchstens 16 Versuche im 32er-Raster; nach dem 16. Fehlversuch Reset, der Timer steht trotzdem auf 32:
               die nächste SEEK-Auswertung folgt 32 Abtastwerte später, danach im 64er-Raster (ofdmframesync.c:865-873).

Ereignisse (für den Vergleich mit q0_sync_events.txt): dict(abs=n, ev='seek'|'detect'|'s0a'|'s0b'|'s1', ...).
"""
import os

try:
    from . import fixed, cordic, nco
except ImportError:
    import fixed, cordic, nco

NFFT = 64
M2 = 32
SYMLEN = 68
THR_DET = 1468006            # round(0,35 * 64 * 2^16)
THR_SYNC = 1258291           # round(0,30 * 64 * 2^16)
THR_FRAC = 16
S1_PHASE_MAX = 13107         # floor(0,1 * 2^17)
MANT_W = 23
MAX_TRIES = 16
CFO_SQ = 6                   # Quadrierstufen der CFO-Feinphase (Winkelauflösung 2 pi / 2^24)

SEEK, S0A, S0B, S1, RX = range(5)
_ROM_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'rtl', 'rom')


def read_rom(name):
    """Liest rtl/rom/<name> ($readmemh-Format) -> Liste vorzeichenloser Worte."""
    out = []
    for l in open(os.path.join(_ROM_DIR, name)):
        l = l.split('//')[0].strip()
        if l:
            out.append(int(l, 16))
    return out


def _sign_rom(name):
    return [0 if not (w & 2) else (-1 if w & 1 else 1) for w in read_rom(name)]


S0_SIGN = _sign_rom('s0_sign.hex')
S1_SIGN = _sign_rom('s1_sign.hex')
S0_WEIGHT = read_rom('s0_weight.hex')
assert len(S0_SIGN) == 64 and len(S1_SIGN) == 64 and len(S0_WEIGHT) == 32


def mant(re, im, w=MANT_W):
    """Gemeinsames Abschneiden auf eine Mantisse mit w Bit (arithmetische Schiebung). -> (re, im, sh)."""
    bl = max(abs(re), abs(im)).bit_length()
    sh = max(0, bl - (w - 1))
    return re >> sh, im >> sh, sh


def corr_metric(xr, xi, sign, step):
    """sum_i (s[i+step] X[i+step]) * conj(s[i] X[i]) für i = 0, step, ... (Index modulo 64); exakt."""
    pr = 0
    pi = 0
    for i in range(0, NFFT, step):
        k = (i + step) & 63
        sg = sign[i] * sign[k]
        if sg == 0:
            continue
        a, b, c, d = xr[k], xi[k], xr[i], xi[i]
        tr = a * c + b * d
        ti = b * c - a * d
        if sg > 0:
            pr += tr; pi += ti
        else:
            pr -= tr; pi -= ti
    return pr, pi


def mag_exceeds(mr, mi, x2, thr, energy):
    """|m * 2^x2| * 2^16 > thr * energy, exakt; m = Mantisse (s24), Betrag über den CORDIC. -> (bool, phase)."""
    phase, _, mag_m, ex, zero = cordic.vector(mr, mi)
    if zero:
        return False, 0
    k = THR_FRAC + x2 - ex - cordic.GB
    rhs = thr * energy
    if k >= 0:
        return (mag_m << k) > rhs, phase
    return mag_m > (rhs << (-k)), phase


def cfo_estimate(rc):
    """rc: 64 Rohwerte (i, q) s16, älteste zuerst (Fenster n-67 ... n-4). -> (dtheta s32, Grobphase s18).
    Feinphase durch CFO_SQ-maliges komplexes Quadrieren der Mantisse (Winkel * 2^CFO_SQ, je Stufe wieder auf
    s24 abgeschnitten) und einen zweiten CORDIC-Lauf; die Grobphase löst die Mehrdeutigkeit auf."""
    tr = 0
    ti = 0
    for i in range(M2):
        ar, ai = rc[i]
        br, bi = rc[i + M2]
        w = S0_WEIGHT[i]
        tr += w * (ar * br + ai * bi)
        ti += w * (ar * bi - ai * br)
    zr, zi, _ = mant(tr, ti, 24)
    ph0 = cordic.vector(zr, zi)[0]
    for _ in range(CFO_SQ):
        zr, zi, _ = mant(zr * zr - zi * zi, 2 * zr * zi, 24)
    phk = cordic.vector(zr, zi)[0]
    m = ((ph0 << CFO_SQ) - phk + (1 << 17)) >> 18
    return (phk + (m << 18)) << (9 - CFO_SQ), ph0


def constrain_ref(d):
    """Vergleichsmodus `nco_constrain` (nur Model, Vorgabe aus): bildet die Float-Quantisierung von
    nco_crcf_constrain (L/src/nco/src/nco.c:343-356, D04 §4.12) für negative Frequenzworte nach - Raster 256 LSB,
    Rundung zum nächsten Rasterpunkt (bei Gleichstand zum geraden), Totzone -128 < d < 0 -> 0.
    Nicht negative Werte bleiben unverändert."""
    if d >= 0:
        return d
    q, r = divmod(-d, 256)
    if r > 128 or (r == 128 and (q & 1)):
        q += 1
    return -(q << 8)


def round_tau(phase):
    """round(phase * 32 / 2^18), halbe Werte von Null weg."""
    d = (abs(phase) + 4096) >> 13
    return -d if phase < 0 else d


class Sync:
    """Suchkontext. `load(end, mix)` liefert (xr, xi, e, E) (rx_frontend.load_window, an den Ringpuffer gebunden),
    `raw(end, n)` die Rohwerte eines Fensters."""

    def __init__(self, load, raw, thr_det=THR_DET, thr_sync=THR_SYNC, cfo_raster=False):
        self.load = load
        self.raw = raw
        self.cfo_raster = cfo_raster
        self.thr_det = thr_det
        self.thr_sync = thr_sync
        self.e0 = 0
        self.reset()

    def reset(self):
        """ofdmframesync_reset: NCO, Timer, Versuchszähler; E0 (g0) bleibt stehen."""
        self.state = SEEK
        self.timer = 0
        self.tries = 0
        self.dtheta = 0
        self.mix_from = None          # Index des ersten gemischten Abtastwerts (NCO-Phase dort 0)
        self.pa = None
        self.t_det = None
        self.acq = None

    def mix(self):
        """Mischvorgabe für load_window: (n_ref, theta_ref, dtheta, mix_from) oder None (roh)."""
        if self.mix_from is None:
            return None
        return (self.mix_from, 0, self.dtheta, self.mix_from)

    def theta_at(self, n):
        """NCO-Phase, mit der der Abtastwert n gemischt wird (n >= mix_from)."""
        return nco.phase_at(0, self.dtheta, n - self.mix_from)

    def step(self, n):
        """Nach dem Schreiben des Abtastwerts n. -> Ereignis-dict oder None."""
        st = self.state
        if st == SEEK:
            self.timer += 1
            if self.timer < NFFT:
                return None
            self.timer = 0
            xr, xi, e, en = self.load(n, None)
            self.e0 = en
            pr, pi = corr_metric(xr, xi, S0_SIGN, 2)
            mr, mi, sh = mant(pr, pi)
            det, phase = (False, 0) if en == 0 else mag_exceeds(mr, mi, sh - 2 * e, self.thr_det, en)
            ev = dict(abs=n, ev='detect' if det else 'seek', E=en, P=(mr, mi, sh - 2 * e), phase=phase, e=e)
            if det:
                self.state = S0A
                self.t_det = n
            return ev
        if st == S0A:                                   # Timer >= 64 nach der Detektion: sofort
            xr, xi, e, _ = self.load(n, None)
            pr, pi = corr_metric(xr, xi, S0_SIGN, 2)
            mr, mi, sh = mant(pr, pi)
            self.pa = (mr, mi, sh - 2 * e)
            self.timer = 0
            self.state = S0B
            return dict(abs=n, ev='s0a', P=self.pa, e=e)
        if st == S0B:
            self.timer += 1
            if self.timer < M2:
                return None
            xr, xi, e, _ = self.load(n, None)
            pr, pi = corr_metric(xr, xi, S0_SIGN, 2)
            br, bi, sh = mant(pr, pi)
            xb = sh - 2 * e
            ar, ai, xa = self.pa
            x = max(xa, xb)
            sr = (ar >> (x - xa)) + (br >> (x - xb))
            si = (ai >> (x - xa)) + (bi >> (x - xb))
            ph_tau = cordic.vector(sr, si)[0]
            dtau = round_tau(ph_tau)
            if ph_tau == -(1 << 17) and si >= 0:          # +pi (atan2 der Referenz), nicht -pi
                dtau = M2 // 2
            self.timer = SYMLEN - dtau
            self.dtheta, ph_cfo = cfo_estimate(self.raw(n - 4, NFFT))
            if self.cfo_raster:
                self.dtheta = constrain_ref(self.dtheta)
            self.mix_from = n + 1
            self.tries = 0
            self.state = S1
            return dict(abs=n, ev='s0b', P=(br, bi, xb), phase_tau=ph_tau, dtau=dtau, timer=self.timer,
                        phase_cfo=ph_cfo, dtheta=self.dtheta, e=e)
        if st == S1:
            self.timer -= 1
            if self.timer > 0:
                return None
            self.tries += 1
            xr, xi, e, _ = self.load(n, self.mix())
            qr, qi = corr_metric(xr, xi, S1_SIGN, 1)
            mr, mi, sh = mant(qr, qi)
            big, phase = mag_exceeds(mr, mi, sh - 2 * e, self.thr_sync, self.e0)
            acq = big and abs(phase) <= S1_PHASE_MAX
            ev = dict(abs=n, ev='s1', acq=int(acq), Q=(mr, mi, sh - 2 * e), phase=phase, e=e, reset=0)
            ev['try'] = self.tries
            if acq:
                self.state = RX
                self.acq = dict(n=n, xr=xr, xi=xi, e=e, dtheta=self.dtheta, theta_next=self.theta_at(n + 1))
                return ev
            if self.tries == MAX_TRIES:
                self.reset()
                ev['reset'] = 1
            self.timer = M2
            return ev
        return None
