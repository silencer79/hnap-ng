"""
rx_frontend.py - Festkomma-Golden-Model des Empfangs-Frontends (AP-M3): Ringpuffer -> Fenster laden/mischen ->
FFT -> Sync / Kanalschätzung / Entzerrer. Normativ für hnap_rx_load (Ergänzungen zu AP-19), hnap_sync (AP-24),
hnap_chest (AP-25), hnap_eq_track / hnap_ctx_ram (AP-26) und deren Verdrahtung (AP-27). ARCH §5.4, §6.5.

Fenster laden (Präzisierung von ringbuf.load, docs/abweichungen/apm3.md):
    load_window(rb, end, mix) -> (xr[64], xi[64], e, E)
      w      = die 64 Rohwerte end-63 ... end (s16.15)
      E      = sum i^2 + q^2 über die Rohwerte (u38)
      e      = Blockexponent: m = ODER über |i|, |q| aller 64 Werte; e = max(0, 14 - bitlen(m))  (0..14)
               -> max |Komponente| << e < 2^14 (bei e = 0 gilt nur < 2^15 wie bisher)
      x(t)   = Rohwert << e; für t >= mix_from: nco.mix_down(x(t), theta_ref + dtheta * (t - n_ref)), sonst
               unverändert (mix = (n_ref, theta_ref, dtheta, mix_from) oder None)
      X      = fft64(x) (s24, vorwärts, unnormiert); wahrer Wert X / 2^e in der Skala s24.15 von ARCH §6.1.
    Die Normierung macht alle Entscheidungen und Schätzwerte vom Eingangspegel unabhängig (Skalierung um 2^j
    ergibt bitgleiche Mantissen); der Überlaufabstand der FFT bleibt unverändert.

Klasse Frontend: Ringpuffer + Suchkontext. Die Ablaufsteuerung (welches Symbol für wen, UE/BS) liegt in rx_top.py.
"""
try:
    from . import fixed, nco, fft64, ringbuf, sync, chest, eq_track
except ImportError:
    import fixed, nco, fft64, ringbuf, sync, chest, eq_track

NFFT = 64
CP = 4
SYMLEN = 68
E_MAX = 14


def load_window(rb, end, mix=None):
    w = rb.window(end, NFFT)
    m = 0
    en = 0
    for i, q in w:
        m |= abs(i) | abs(q)
        en += i * i + q * q
    e = max(0, E_MAX - m.bit_length())
    xr = [0] * NFFT
    xi = [0] * NFFT
    if mix is None:
        for j in range(NFFT):
            xr[j] = w[j][0] << e
            xi[j] = w[j][1] << e
    else:
        n_ref, th_ref, dth, mix_from = mix
        t = end - NFFT + 1
        for j in range(NFFT):
            a = w[j][0] << e
            b = w[j][1] << e
            if t >= mix_from:
                a, b = nco.mix_down(a, b, nco.phase_at(th_ref, dth, t - n_ref))
            xr[j] = a
            xi[j] = b
            t += 1
    fr, fi, ovf = fft64.fft64(xr, xi)
    assert not ovf
    return fr, fi, e, en


class Frontend:
    """Ringpuffer und Suchkontext eines Empfängers. Abtastwerte s16.15 (I12 << 4 bei Vektor-Einspeisung)."""

    def __init__(self, thr_det=sync.THR_DET, thr_sync=sync.THR_SYNC, cfo_raster=False):
        self.rb = ringbuf.RingBuf()
        self.cfo_raster = cfo_raster         # Vergleichsmodus nco_constrain (nur Model)
        self.sync = sync.Sync(self.load, self.raw, thr_det, thr_sync, cfo_raster)

    def write(self, n, i, q):
        self.rb.write(n, i, q)

    def load(self, end, mix=None):
        assert self.rb.valid(end, NFFT)
        return load_window(self.rb, end, mix)

    def raw(self, end, n=NFFT):
        assert self.rb.valid(end, n)
        return self.rb.window(end, n)

    def acquire(self, extra_step=True, dtheta=None):
        """Kontext aus der eben erfolgten Akquisition (self.sync.acq): Kanalschätzung, NCO-Zustand für den
        Abtastwert s + 1. extra_step = COMPAT.nco_extra_step: ein NCO-Schritt zu viel wie find_data_start
        (D04 §4.8). dtheta: abweichendes Frequenzwort ab s + 1 (CFO-Filter des UE), sonst die Grobschätzung."""
        a = self.sync.acq
        est = chest.estimate(a['xr'], a['xi'], a['e'])
        th = a['theta_next']
        if extra_step:
            th = nco.step(th, a['dtheta'])
        if dtheta is not None and self.cfo_raster:
            dtheta = sync.constrain_ref(dtheta)
        ctx = eq_track.Ctx(est, th, a['dtheta'] if dtheta is None else dtheta, a['n'] + 1)
        ctx.cfo_raster = self.cfo_raster
        ctx.est = est
        return ctx

    def symbol(self, ctx, end, pilot, n_ref=None):
        """Ein OFDM-Symbol mit Fensterende `end` für den Kontext ctx. n_ref: Index des Abtastwerts, für den
        ctx.theta gilt (BS-Nutzerkontext: Beginn des BS-Symbols; sonst fortlaufend).
        -> (Zellen[64] s16.13, Zwischenwerte)."""
        if n_ref is not None:
            ctx.n_ref = n_ref
        xr, xi, e, _ = self.load(end, (ctx.n_ref, ctx.theta, ctx.dtheta, ctx.n_ref))
        th_next = nco.phase_at(ctx.theta, ctx.dtheta, end + 1 - ctx.n_ref)
        cells, info = eq_track.process(ctx, xr, xi, e, pilot)
        ctx.theta = th_next
        ctx.n_ref = end + 1
        return cells, info
