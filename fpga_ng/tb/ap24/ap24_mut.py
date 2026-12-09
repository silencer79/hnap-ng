#!/usr/bin/env python3
"""
ap24_mut.py - Mutationstest für rtl/hnap_sync.v (tb/ap24, Kriterium K10).

Jede Mutation ist eine einzelne, plausible Fehlerstelle (Textersatz, der genau einmal passen muss). Äquivalente
Mutationen (ohne beobachtbare Wirkung) sind nicht aufgenommen, z. B. "Frequenzwort beim Reset nach dem 16. Versuch
nicht löschen": im SEEK-Zustand wird nicht gemischt, und S0b überschreibt das Wort vor jeder Verwendung. Für jede wird
eine Kopie von hnap_sync.v gebaut (Verilator, dieselbe Testbench) und gegen einen Kurzsatz von Erwartungsdateien
gefahren (Takt 128 fest). Erkannt = mindestens ein Satz weicht ab oder die Testbench endet mit Exit-Code != 0.
Das unveränderte RTL muss alle Kurzsätze bestehen.

  ap24_mut.py <fpga> <build-verz> <vec-verz> <satz>[:pi] ... [-j N]
Ausgabe: <build-verz>/mut_result.txt (Zeile je Mutation: name ERKANNT|UNERKANNT|BAUFEHLER sätze), Exit-Code 0 nur,
wenn das unveränderte RTL besteht und jede Mutation erkannt wird.
"""
import os
import sys
import shutil
import subprocess
import concurrent.futures as cf

MUTS = [
    ('tau_pi_regel_fehlt', "wire        tau_pi   = (c_ph_r == -18'sd131072) && !cor_in_y[23];",
     "wire        tau_pi   = 1'b0 && !cor_in_y[23];"),
    ('tau_pi_vorzeichen', "(c_ph_r == -18'sd131072) && !cor_in_y[23];", "(c_ph_r == -18'sd131072) && cor_in_y[23];"),
    ('tau_abschneiden', "wire [18:0] tau_sum  = {1'b0, cph_abs} + 19'd4096;", "wire [18:0] tau_sum  = {1'b0, cph_abs} + 19'd0;"),
    ('s1_phasengrenze', "wire        ph_ok    = (cph_abs <= 18'd13107);", "wire        ph_ok    = (cph_abs <= 18'd3000);"),
    ('seek_raster_63', "n_r  <= n_r + 32'd64;", "n_r  <= n_r + 32'd63;"),
    ('reset_danach_64', "                            n_r <= n_r + 32'd32;\n",
     "                            n_r <= n_r + ((try_nx == 5'd16) ? 32'd64 : 32'd32);\n"),
    ('versuche_15', "if (try_nx == 5'd16) begin", "if (try_nx == 5'd15) begin"),
    ('s0b_abstand_33', "n_r     <= n_r + 32'd32;", "n_r     <= n_r + 32'd33;"),
    ('filter_koeffizient', "mb_r <= 25'sd13107;", "mb_r <= 25'sd13108;"),
    ('cfo_quadrierstufen_5', "if (sqc_r == 3'd5) begin", "if (sqc_r == 3'd4) begin"),
    ('cfo_feinphase_rundung', "wire signed [31:0] cfo_t   = ph0_s6 - phk_e + 32'sd131072;",
     "wire signed [31:0] cfo_t   = ph0_s6 - phk_e + 32'sd0;"),
    ('cfo_gewicht_index', "wire [17:0] w_cur   = w_rom[ti_idx_r[4:0]];", "wire [17:0] w_cur   = w_rom[ti_idx_r[4:0] + 5'd1];"),
    ('rohfenster_n_minus_3', "assign ld_job_end      = job_raw_r ? (n_r - 32'd4) : n_r;",
     "assign ld_job_end      = job_raw_r ? (n_r - 32'd3) : n_r;"),
    ('mix_from_n', "mixf_r       <= n_r + 32'd1;", "mixf_r       <= n_r;"),
    ('mantisse_metrik_24', "wire [6:0]  n_tgt   = nw24_r ? 7'd23 : 7'd22;", "wire [6:0]  n_tgt   = nw24_r ? 7'd23 : 7'd23;"),
    ('mantisse_cfo_23', "wire [6:0]  n_tgt   = nw24_r ? 7'd23 : 7'd22;", "wire [6:0]  n_tgt   = nw24_r ? 7'd22 : 7'd22;"),
    ('ausrichtung_vertauscht', "if (!dx_w[7]) begin                 // xb >= xa: P_a schieben",
     "if (dx_w[7]) begin                 // xb >= xa: P_a schieben"),
    ('metrik_vorzeichen_im', "mt_r <= {1'b1, D_AI, ~m_neg};", "mt_r <= {1'b1, D_AI, m_neg};"),
    ('schwelle_k_15', "wire signed [7:0] k_w     = 8'sd14 +", "wire signed [7:0] k_w     = 8'sd15 +"),
    ('s1_mit_fensterenergie', "wire [37:0] thr_e   = is_s1 ? e0_r : w_e_r;", "wire [37:0] thr_e   = w_e_r;"),
    ('schwellen_vertauscht', "wire [20:0] thr_sel = is_s1 ? thr_sync : thr_det;",
     "wire [20:0] thr_sel = is_s1 ? thr_det : thr_sync;"),
    ('grenze_eins_frueher', "end else if (lim_r && lim_diff[31]) begin",
     "end else if (lim_r && (lim_diff[31] || lim_diff == 32'd0)) begin"),
    ('grenze_ignoriert', "end else if (lim_r && lim_diff[31]) begin", "end else if (1'b0 && lim_r && lim_diff[31]) begin"),
    ('abbruch_ignoriert', """                if (abort) begin
                    ms_r <= M_IDLE;
                end else begin
                    ev_valid     <= 1'b1;""", """                if (1'b0 && abort) begin
                    ms_r <= M_IDLE;
                end else begin
                    ev_valid     <= 1'b1;"""),
    ('ring_null_waechter_fehlt', "end else if (!wr_diff[31] && (rb_t_wr != 32'd0)) begin",
     "end else if (!wr_diff[31]) begin"),
    ('cfo_ausgang_ungefiltert', "cfo        <= filt_r ? cfo_f_r : dth_r;", "cfo        <= dth_r;"),
    ('rssi_aus_s1_fenster', "rssi_e     <= e0_r;", "rssi_e     <= w_e_r;"),
    ('leseport_ohne_umschaltung', "wire [5:0] xb_addr = (ms_r == M_IDLE) ? x_rd_addr : xb_ra_r;",
     "wire [5:0] xb_addr = xb_ra_r;"),
]


def run(cmd, log, cwd=None):
    with open(log, 'w') as f:
        return subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=cwd)


def build(fpga, src, outdir):
    R = os.path.join(fpga, 'rtl')
    rom = os.path.join(R, 'rom')
    os.makedirs(outdir, exist_ok=True)
    cmd = ['verilator', '--binary', '--timing', '-O3', '-Wno-fatal', '-Wno-lint', '-Wno-style', '--top-module', 'tb_ap24',
           '-Mdir', outdir, '-o', 'tb_ap24',
           '-GS0_FILE="%s"' % os.path.join(rom, 's0_sign.hex'), '-GS1_FILE="%s"' % os.path.join(rom, 's1_sign.hex'),
           '-GW_FILE="%s"' % os.path.join(rom, 's0_weight.hex'), '-GSIN_FILE="%s"' % os.path.join(rom, 'sin1024.hex'),
           '-GTW_FILE="%s"' % os.path.join(rom, 'twiddle64.hex'),
           os.path.join(fpga, 'tb', 'ap24', 'tb_ap24.v'), src] + \
        [os.path.join(R, f) for f in ('hnap_rx_ringbuf.v', 'hnap_rx_load.v', 'hnap_nco.v', 'hnap_fft64.v', 'hnap_cordic.v')] + \
        [os.path.join(fpga, 'tb', 'common', 'hnap_tb_strobe.v')]
    return run(cmd, os.path.join(outdir, 'build.log'))


def regress(binary, vec, sets, outdir):
    """-> Liste der Sätze mit Abweichung (bzw. Exit-Code != 0)."""
    bad = []
    for s in sets:
        name, pi = (s.split(':') + [''])[:2]
        out = os.path.join(outdir, name + '.out')
        st = os.path.join(outdir, name + '.stat')
        rc = run([binary, '+stim=' + os.path.join(vec, name + '.stim'), '+out=' + out, '+stat=' + st,
                  '+hnap_strobe_mode=0', '+pi=%d' % (1 if pi == 'pi' else 0)], os.path.join(outdir, name + '.log'))
        same = os.path.exists(out) and open(out, 'rb').read() == open(os.path.join(vec, name + '.exp'), 'rb').read()
        if rc != 0 or not same:
            bad.append(name + ('(rc=%d)' % rc if rc != 0 else ''))
    return bad


def one(fpga, bdir, vec, sets, name, old, new):
    d = os.path.join(bdir, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    src = open(os.path.join(fpga, 'rtl', 'hnap_sync.v')).read()
    if name != 'original':
        if src.count(old) != 1:
            return name, 'BAUFEHLER', 'Ersatztext passt %d-mal' % src.count(old)
        src = src.replace(old, new)
    p = os.path.join(d, 'hnap_sync.v')
    open(p, 'w').write(src)
    if build(fpga, p, os.path.join(d, 'vl')) != 0:
        return name, 'BAUFEHLER', 'Verilator'
    bad = regress(os.path.join(d, 'vl', 'tb_ap24'), vec, sets, d)
    shutil.rmtree(os.path.join(d, 'vl'), ignore_errors=True)
    if name == 'original':
        return name, 'BESTANDEN' if not bad else 'FEHLER', ','.join(bad) or '-'
    return name, 'ERKANNT' if bad else 'UNERKANNT', ','.join(bad) or '-'


def main(argv):
    a = argv[1:]
    jobs = 8
    if '-j' in a:
        k = a.index('-j')
        jobs = int(a[k + 1])
        del a[k:k + 2]
    fpga, bdir, vec, sets = a[0], a[1], a[2], a[3:]
    os.makedirs(bdir, exist_ok=True)
    todo = [('original', '', '')] + MUTS
    res = {}
    with cf.ThreadPoolExecutor(max_workers=jobs) as ex:
        futs = [ex.submit(one, fpga, bdir, vec, sets, n, o, w) for n, o, w in todo]
        for f in futs:
            n, r, info = f.result()
            res[n] = (r, info)
    with open(os.path.join(bdir, 'mut_result.txt'), 'w') as f:
        for n, _, _ in todo:
            f.write('%s %s %s\n' % (n, res[n][0], res[n][1]))
    ok = res['original'][0] == 'BESTANDEN' and all(res[n][0] == 'ERKANNT' for n, _, _ in MUTS)
    det = sum(res[n][0] == 'ERKANNT' for n, _, _ in MUTS)
    print('MUT_TOTAL=%d\nMUT_DETECTED=%d\nMUT_ORIGINAL=%s' % (len(MUTS), det, res['original'][0]))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
