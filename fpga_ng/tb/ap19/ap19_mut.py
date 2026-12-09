#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap19_mut.py - Mutationstest des RTL von AP-19: jede Mutation muss von der Testbench erkannt werden.

  ap19_mut.py <fpga-wurzel> <build-verzeichnis> <vec-verzeichnis> <messdatei> [jobs]

Je Mutation wird genau eine Textstelle in einer Kopie der RTL-Datei ersetzt (die Originale unter rtl/
bleiben unberuehrt), beide Testbenches werden neu uebersetzt und mit dem NCO-Satz sowie den Kurzsaetzen
sbasic (angehalten), srt (Echtzeit) und sext (Ergaenzungen) gefahren. Erkannt = mindestens ein Lauf
endet mit Exit-Code != 0. Die unveraenderte Kopie (Mutation "keine") muss alle Laeufe bestehen.
Messdatei: N_MUT, N_KILLED, N_SURVIVED, BASE_OK, SURVIVORS und je Mutation "MUT_<name>=<erkannt von>".
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

# (name, datei, alt, neu, vorkommen-index)
MUTS = [
    ('keine', None, None, None, 0),
    ('nco_idx_ohne_rundung', 'hnap_nco.v', "th_w[31:22] + {9'd0, th_w[21]}", "th_w[31:22]", 0),
    ('nco_cos_versatz_255', 'hnap_nco.v', "ia_w + 10'd256", "ia_w + 10'd255", 0),
    ('nco_abschneiden_statt_runden', 'hnap_nco.v', "$signed({18'd0, v[0]})", "19'sd0", 0),
    ('nco_saettigung_unten', 'hnap_nco.v', "rnd_sat = 16'sh8000;", "rnd_sat = 16'sh8001;", 0),
    ('nco_saettigung_oben', 'hnap_nco.v', "rnd_sat = 16'sh7fff;", "rnd_sat = 16'sh7ffe;", 0),
    ('nco_akku_plus_1', 'hnap_nco.v', "ph_r  <= th_w + dtheta;", "ph_r  <= th_w + dtheta + 32'd1;", 0),
    ('nco_vorzeichen_i', 'hnap_nco.v', "sub_w = (st_r == S_M2) ? up_r :", "sub_w = (st_r == S_M2) ? ~up_r :", 0),
    ('nco_vorzeichen_q', 'hnap_nco.v', "((st_r == S_M4) ? ~up_r : 1'b0)", "((st_r == S_M4) ? up_r : 1'b0)", 0),
    ('nco_summe_nicht_geladen', 'hnap_nco.v', "z_w   = ld_w ? 33'sd0 : acc_r;", "z_w   = acc_r;", 0),
    ('nco_bypass_wirkungslos', 'hnap_nco.v', "byp_r ? xi_r : rnd_sat(si_r)", "rnd_sat(si_r)", 0),
    ('nco_set_ohne_valid', 'hnap_nco.v', "end else if (in_set) begin", "end else if (1'b0) begin", 0),
    ('rb_t_wr_ohne_plus_1', 'hnap_rx_ringbuf.v', "t_wr <= t_abs + {{(TW-1){1'b0}}, 1'b1};", "t_wr <= t_abs;", 0),
    ('rb_tiefe_128', 'hnap_rx_ringbuf.v', "mem[t_abs[7:0]] <=", "mem[{1'b0, t_abs[6:0]}] <=", 0),
    ('ld_fenster_62', 'hnap_rx_load.v', "job_end - {{(TW-6){1'b0}}, 6'd63}", "job_end - {{(TW-6){1'b0}}, 6'd62}", 0),
    ('ld_gueltig_rand_alt', 'hnap_rx_load.v', "(age_w[TW-1:8] == {(TW-8){1'b0}});", "(age_w[TW-1:8] == {(TW-8){1'b0}}) && (age_w[7:0] != 8'hff);", 0),
    ('ld_gueltig_immer', 'hnap_rx_load.v', "if (!age_ok_w)", "if (1'b0)", 0),
    ('ld_betrag_ohne_plus_1', 'hnap_rx_load.v', "rb_i[15] ? (~rb_i + 16'd1) : rb_i", "rb_i[15] ? ~rb_i : rb_i", 0),
    ('ld_exponent_stufe', 'hnap_rx_load.v', "16'b0001????????????: blk_exp = 4'd1;", "16'b0001????????????: blk_exp = 4'd0;", 0),
    ('ld_exponent_ende', 'hnap_rx_load.v', "default:              blk_exp = 4'd14;", "default:              blk_exp = 4'd13;", 0),
    ('ld_dn_bit31', 'hnap_rx_load.v', "mul_b_r  <= dn_w[31:0];", "mul_b_r  <= {1'b0, dn_w[30:0]};", 0),
    ('ld_mul_a_schieben', 'hnap_rx_load.v', "mul_a_r <= {mul_a_r[30:0], 1'b0};", "mul_a_r <= {mul_a_r[31], mul_a_r[29:0], 1'b0};", 0),
    ('ld_mix_from_vorzeichen', 'hnap_rx_load.v', "(!from_r || !dfrom_r[TW-1])", "(!from_r || dfrom_r[TW-1])", 0),
    ('ld_mix_from_steht', 'hnap_rx_load.v', "dfrom_r <= dfrom_r + {{(TW-1){1'b0}}, 1'b1};", "dfrom_r <= dfrom_r;", 0),
    ('ld_energie_ohne_q', 'hnap_rx_load.v', "eacc_r <= eacc_r + {6'd0, pe_r[31:0]};", "eacc_r <= eacc_r;", 1),
    ('ld_energie_37_bit', 'hnap_rx_load.v', "res_energy     <= eacc_r;", "res_energy     <= {1'b0, eacc_r[36:0]};", 0),
    ('ld_energie_nach_schiebung', 'hnap_rx_load.v', "exi_r   <= raw_i_w;", "exi_r   <= nco_xi_w;", 0),
    ('ld_ohne_schiebung', 'hnap_rx_load.v', "nco_xq_w = raw_q_w <<< e_r;", "nco_xq_w = raw_q_w;", 0),
    ('ld_fft_start_frueh', 'hnap_rx_load.v', "out_fft_valid && (ocnt_r == 6'd63)", "out_fft_valid && (ocnt_r == 6'd62)", 0),
    ('ld_phase_nicht_gesetzt', 'hnap_rx_load.v', "(feed_w && (fcnt_r == 7'd0))", "(1'b0)", 0),
    ('ld_theta_next_start', 'hnap_rx_load.v', "res_theta_next <= nco_th_w;", "res_theta_next <= th_acc_r;", 0),
    ('ld_wartet_nicht_auf_fft', 'hnap_rx_load.v', "if (!fft_r || !fft_busy) begin", "if (1'b1) begin", 0),
    ('ld_kopie_versetzt', 'hnap_rx_load.v', "lbuf[ccnt_r[5:0] - 6'd1] <=", "lbuf[ccnt_r[5:0]] <=", 0),
    ('ld_roh_als_fft', 'hnap_rx_load.v', "assign out_raw_valid = out_v_w & ~fft_r;", "assign out_raw_valid = 1'b0;", 0),
    ('ld_vorzeichen_erweiterung', 'hnap_rx_load.v', "{{(DW-16){nco_yq_w[15]}}, nco_yq_w}", "{{(DW-16){1'b0}}, nco_yq_w}", 0),
]


def kv(fn, key):
    for l in open(fn):
        if l.startswith(key + '='):
            return l.strip().split('=', 1)[1]
    raise KeyError(key)


def sh(cmd, log):
    with open(log, 'w') as f:
        return subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT)


def one(args):
    fpga, B, V, m = args
    name, fn, old, new, occ = m
    d = os.path.join(B, name)
    os.makedirs(d, exist_ok=True)
    rtl = {}
    for f in ('hnap_nco.v', 'hnap_rx_ringbuf.v', 'hnap_rx_load.v'):
        src = open(os.path.join(fpga, 'rtl', f)).read()
        if f == fn:
            parts = src.split(old)
            if len(parts) < occ + 2:
                return name, 'FEHLER:Textstelle_fehlt'
            src = old.join(parts[:occ + 1]) + new + old.join(parts[occ + 1:])
        rtl[f] = os.path.join(d, f)
        with open(rtl[f], 'w') as o:
            o.write(src)
    rom = '"%s"' % os.path.join(fpga, 'rtl', 'rom', 'sin1024.hex')
    tw = '"%s"' % os.path.join(fpga, 'rtl', 'rom', 'twiddle64.hex')
    cmpv = os.path.join(fpga, 'tb', 'common', 'hnap_tb_cmp.v')
    stb = os.path.join(fpga, 'tb', 'common', 'hnap_tb_strobe.v')
    here = os.path.join(fpga, 'tb', 'ap19')
    killed = []
    # NCO
    n = kv(os.path.join(V, 'nco.meta'), 'N')
    vvp = os.path.join(d, 'nco.vvp')
    rc = sh(['iverilog', '-g2001', '-o', vvp, '-Ptb_ap19_nco.N=' + n, '-Ptb_ap19_nco.ROM_FILE=' + rom,
             os.path.join(here, 'tb_ap19_nco.v'), rtl['hnap_nco.v'], cmpv], os.path.join(d, 'nco.ivl.log'))
    if rc != 0:
        return name, 'FEHLER:iverilog_nco'
    rc = sh(['vvp', '-n', vvp, '+stim_hex=' + os.path.join(V, 'nco.stim.hex'), '+cmp_exp=' + os.path.join(V, 'nco.exp.hex'),
             '+out_hex=' + os.path.join(d, 'nco.out.hex'), '+tb_rpt=' + os.path.join(d, 'nco.rpt'), '+hs_mode=1'],
            os.path.join(d, 'nco.log'))
    if rc != 0:
        killed.append('nco')
    for s, gate in (('sbasic', 1), ('srt', 0), ('sext', 1)):
        M = os.path.join(V, s + '.meta')
        vvp = os.path.join(d, s + '.vvp')
        rc = sh(['iverilog', '-g2001', '-o', vvp, '-Ptb_ap19_load.NSMP=' + kv(M, 'NSMP'), '-Ptb_ap19_load.NJOB=' + kv(M, 'N_JOB'),
                 '-Ptb_ap19_load.NLD=' + kv(M, 'N_LD'), '-Ptb_ap19_load.NFO=' + str(max(1, int(kv(M, 'N_FO')))),
                 '-Ptb_ap19_load.ROM_FILE=' + rom, '-Ptb_ap19_load.TW_FILE=' + tw,
                 os.path.join(here, 'tb_ap19_load.v'), rtl['hnap_rx_load.v'], rtl['hnap_rx_ringbuf.v'], rtl['hnap_nco.v'],
                 os.path.join(fpga, 'rtl', 'hnap_fft64.v'), cmpv, stb], os.path.join(d, s + '.ivl.log'))
        if rc != 0:
            return name, 'FEHLER:iverilog_' + s
        p = os.path.join(V, s)
        rc = sh(['vvp', '-n', vvp, '+smp_hex=' + p + '.smp.hex', '+job_hex=' + p + '.job.hex', '+ld_exp=' + p + '.ld.exp.hex',
                 '+fo_exp=' + p + '.fo.exp.hex', '+rs_exp=' + p + '.rs.exp.hex', '+out_pre=' + os.path.join(d, s),
                 '+tb_rpt=' + os.path.join(d, s + '.rpt'), '+t0=' + kv(M, 'T0_HEX'), '+gate=%d' % gate,
                 '+hnap_strobe_mode=0'], os.path.join(d, s + '.log'))
        if rc != 0:
            killed.append(s)
    return name, ','.join(killed) if killed else '-'


def main(argv):
    if len(argv) < 5:
        sys.stderr.write(__doc__)
        return 2
    fpga, B, V, meas = argv[1:5]
    jobs = int(argv[5]) if len(argv) > 5 else 8
    os.makedirs(B, exist_ok=True)
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        res = list(ex.map(one, [(fpga, B, V, m) for m in MUTS]))
    base_ok = 0
    killed = 0
    surv = []
    err = []
    lines = []
    for name, r in res:
        lines.append('MUT_%s=%s' % (name, r))
        if name == 'keine':
            base_ok = int(r == '-')
        elif r.startswith('FEHLER'):
            err.append(name)
        elif r == '-':
            surv.append(name)
        else:
            killed += 1
    with open(meas, 'w') as f:
        f.write('N_MUT=%d\nN_KILLED=%d\nN_SURVIVED=%d\nN_ERROR=%d\nBASE_OK=%d\nSURVIVORS=%s\nERRORS=%s\n'
                % (len(MUTS) - 1, killed, len(surv), len(err), base_ok, ','.join(surv) or '-', ','.join(err) or '-'))
        f.write('\n'.join(lines) + '\n')
    return 0 if base_ok and not surv and not err else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
