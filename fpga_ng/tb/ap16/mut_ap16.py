#!/usr/bin/env python3
"""mut_ap16.py - Mutationstest fuer hnap_timebase.v und hnap_ptt.v (tb/ap16).

Aufruf: mut_ap16.py <fpga-wurzel> <build-verzeichnis> <bericht>

Jede Mutation aendert genau eine Textstelle des RTL. Der Mutant wird mit Verilator
uebersetzt und faehrt die Szenarien (Strobe-Modus 0) bis zum ersten Lauf mit Exit-Code != 0.
Bericht: je Zeile "<name> <1 = erkannt | 0> <erkennendes szenario | ->"; "orig 1 -" heisst,
das unveraenderte RTL besteht dieselbe Laufliste im selben Verfahren.
Exit-Code 0 nur, wenn orig besteht und jede Mutation erkannt wird.
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

TB = 'hnap_timebase.v'
PT = 'hnap_ptt.v'
MUT = [
    ('sym_len_67', TB, "localparam [6:0]  SYM_LEN  = 7'd68;", "localparam [6:0]  SYM_LEN  = 7'd67;"),
    ('ul_shift_33', TB, "localparam [12:0] UL_SHIFT = 13'd34;", "localparam [12:0] UL_SHIFT = 13'd33;"),
    ('madd_carry_gt', TB, "c    = (rs >= {1'b0, SYM_LEN});", "c    = (rs > {1'b0, SYM_LEN});"),
    ('minc_last_66', TB, "if (a[6:0] == SMP_LAST)", "if (a[6:0] == 7'd66)"),
    ('mnear_le', TB, "(d == 25'd1       && b[6:0] < a[6:0])", "(d == 25'd1       && b[6:0] <= a[6:0])"),
    ('mnear_back_off', TB, "(d == 25'h1ffffff && b[6:0] > a[6:0]);", "(d == 25'h1ffffff && b[6:0] >= a[6:0]);"),
    ('epoch_sym_61', TB, "wire [8:0]  ep_q    = 9'd62 +", "wire [8:0]  ep_q    = 9'd61 +"),
    ('epoch_no_borrow', TB, "- ep_m_r[15:7] - {8'd0, ep_bor};", "- ep_m_r[15:7];"),
    ('epoch_frame_dn_off', TB, "wire        ep_dn   = !ep_dq[9] && (ep_dq[8:0] > 9'd256);", "wire        ep_dn   = 1'b0;"),
    ('epoch_frame_up_off', TB, "wire        ep_up   =  ep_dq[9] && (ep_dq[8:0] < 9'd256);", "wire        ep_up   = 1'b0;"),
    ('epoch_range_off', TB, "wire        ep_ok   = (ep_diff[47:16] == {32{ep_diff[16]}});", "wire        ep_ok   = 1'b1 || (ep_diff[47:16] == {32{ep_diff[16]}});"),
    ('epoch_in_bs_role', TB, "if (role_rx && ep_ok) begin", "if (ep_ok) begin"),
    ('rx_off_sign', TB, "wire [17:0] v_rx   = 18'd0 - {{2{rx_offset_smp[15]}}, rx_offset_smp};", "wire [17:0] v_rx   = 18'd0 + {{2{rx_offset_smp[15]}}, rx_offset_smp};"),
    ('rx_off_unsigned', TB, "wire [17:0] v_rx   = 18'd0 - {{2{rx_offset_smp[15]}}, rx_offset_smp};", "wire [17:0] v_rx   = 18'd0 - {2'b00, rx_offset_smp};"),
    ('ta_sign', TB, "{{2{ul_offset_smp[15]}}, ul_offset_smp} + {5'd0, timing_advance};", "{{2{ul_offset_smp[15]}}, ul_offset_smp} - {5'd0, timing_advance};"),
    ('ul_off_unsigned', TB, "{{2{ul_offset_smp[15]}}, ul_offset_smp} + {5'd0, timing_advance};", "{2'b00, ul_offset_smp} + {5'd0, timing_advance};"),
    ('ta_8bit', TB, "{{2{ul_offset_smp[15]}}, ul_offset_smp} + {5'd0, timing_advance};", "{{2{ul_offset_smp[15]}}, ul_offset_smp} + {10'd0, timing_advance[7:0]};"),
    ('tx_bs_offset', TB, "tgt_r      <= role_tx ? ul_tgt : 32'd0;", "tgt_r      <= ul_tgt;"),
    ('tx_ue_no_epoch', TB, "wire [31:0] ul_base = role_rx ? e_r : 32'd0;", "wire [31:0] ul_base = 32'd0;"),
    ('take_without_idle', TB, "wire        tx_take = pend_r && tx_idle && (tx_old[6:0] == 7'd0);", "wire        tx_take = pend_r && (tx_old[6:0] == 7'd0);"),
    ('take_any_sample', TB, "wire        tx_take = pend_r && tx_idle && (tx_old[6:0] == 7'd0);", "wire        tx_take = pend_r && tx_idle;"),
    ('take_never', TB, "wire        tx_take = pend_r && tx_idle && (tx_old[6:0] == 7'd0);", "wire        tx_take = 1'b0;"),
    ('quiet_ignored', TB, "wire        tx_full = tx_quiet || mnear(act_r, tgt_r);", "wire        tx_full = mnear(act_r, tgt_r);"),
    ('always_full_step', TB, "wire        tx_full = tx_quiet || mnear(act_r, tgt_r);", "wire        tx_full = 1'b1;"),
    ('step_dir_swapped', TB, "(tx_dsq[24] ? act_dn : act_up)", "(tx_dsq[24] ? act_up : act_dn)"),
    ('step_66', TB, "wire [31:0] act_up  = madd(act_r, {25'd0, SMP_LAST});", "wire [31:0] act_up  = madd(act_r, {25'd0, 7'd66});"),
    ('pt_event_backward', TB, "(pt_d != 9'd0 && !pt_d[8]);", "(pt_d != 9'd0);"),
    ('rx_event_smp0', TB, "wire        rx_fire = (re_init | rx_big) ? (s3_rx_r[6:0] == 7'd0) : (rx_d != 9'd0 && !rx_d[8]);", "wire        rx_fire = (s3_rx_r[6:0] == 7'd0);"),
    ('lt_big_no_reinit', TB, "wire        lt_fire = (re_init | lt_big) ?", "wire        lt_fire = (re_init) ?"),
    ('pt_ignores_tx_big', TB, "wire        pt_big  = !re_init && (tx_big || s3_ptchg_r);", "wire        pt_big  = !re_init && (s3_ptchg_r);"),
    ('lt_ignores_lead_change', TB, "wire        lt_big  = !re_init && (tx_big || s3_ltchg_r);", "wire        lt_big  = !re_init && (tx_big);"),
    ('sf_tick_fixed', TB, "sf_tick     <= tx_fire && (s3_tx_r[12:7] == sched_sym);", "sf_tick     <= tx_fire && (s3_tx_r[12:7] == 6'd40);"),
    ('resync_49', TB, "(s3_rx_r[15:7] == 9'd48);", "(s3_rx_r[15:7] == 9'd49);"),
    ('resync_any_role', TB, "resync_arm  <= role_rx && rx_fire &&", "resync_arm  <= rx_fire &&"),
    ('ra_window_gt', TB, "(rx_sym >= 6'd48);", "(rx_sym > 6'd48);"),
    ('ra_window_ue', TB, "assign ra_window = tb_valid && !role_rx &&", "assign ra_window = tb_valid &&"),
    ('sym_end_66', TB, "rx_sym_end  <= (s3_rx_r[6:0] == SMP_LAST);", "rx_sym_end  <= (s3_rx_r[6:0] == 7'd66);"),
    ('tick_n_plus_1', TB, "(tick_cur >= smp_tick_n - 13'd1);", "(tick_cur >= smp_tick_n);"),
    ('no_restart', TB, "if (!started_r || tb_lost) begin", "if (!started_r) begin"),
    ('lost_never', TB, "if (wd_r == LOST_M1)", "if (1'b0 && wd_r == LOST_M1)"),
    ('pt_one_symbol_less', TB, "rel_pt_r   <= {sext13(q_p1),  rem_r};", "rel_pt_r   <= {sext13(q_s),  rem_r};"),
    ('lt_ignores_latch_lead', TB, "rel_lt_r   <= {sext13(q_pll), rem_r};", "rel_lt_r   <= {sext13(q_p1), rem_r};"),
    ('lead_no_plus_1', TB, "role_tx ? ({6'd0, ptt_lead} + 18'd1) : 18'd0;", "role_tx ? ({6'd0, ptt_lead}) : 18'd0;"),
    ('lead_in_bs_role', TB, "role_tx ? ({6'd0, ptt_lead} + 18'd1) : 18'd0;", "({6'd0, ptt_lead} + 18'd1);"),
    ('rx_bs_from_m', TB, "wire [31:0] rxb_sum = madd(s2_tx_r, rel_rx_r);", "wire [31:0] rxb_sum = madd(s2_rxe_r, rel_rx_r);"),
    ('tb_tx_frame', TB, "assign tb_tx = {tx_frame[11:0],", "assign tb_tx = {rx_frame[11:0],"),
    ('ptt_no_merge', PT, "(cur | (prv & nxt));", "(cur);"),
    ('ptt_merge_always', PT, "(cur | (prv & nxt));", "(cur | prv);"),
    ('ptt_compat_no_gap', PT, "wire m_down = !cur && ((nxt && compat_gap && ev_ulc_r && prv) || (!nxt && prv));", "wire m_down = !cur && (!nxt && prv);"),
    ('ptt_compat_up_always', PT, "wire m_up   = !cur &&  nxt && !(compat_gap && ev_ulc_r && prv);", "wire m_up   = !cur &&  nxt;"),
    ('ptt_compat_s_rn', PT, "wire s_dec  = compat_gap ? (r_r & r_n) :", "wire s_dec  = compat_gap ? (r_n) :"),
    ('ptt_hold_lead_only', PT, "cnt_r <= hold_len;", "cnt_r <= {1'b0, lead};"),
    ('ptt_no_hold', PT, "ptt_auto <= s_n | (cnt_r != 13'd0);", "ptt_auto <= s_n;"),
    ('ptt_idle_no_guard', PT, "(cnt_r == 13'd0) && (gcnt_r == 14'd0) &&", "(cnt_r == 13'd0) &&"),
    ('ptt_idle_no_pending', PT, "(gcnt_r == 14'd0) &&\n                       !(ev_r && ev_on_r);", "(gcnt_r == 14'd0);"),
    ('ptt_idle_len_no_sym', PT, "wire [13:0] idle_len = {1'b0, hold_len} + SYM_LEN;", "wire [13:0] idle_len = {1'b0, hold_len};"),
    ('ptt_idle_ignores_x', PT, "assign tx_idle   = !a_r && !b_r &&", "assign tx_idle   = !b_r &&"),
    ('ptt_src_ignored', PT, "assign ptt_state = src ? force_on : (ptt_auto | force_on);", "assign ptt_state = (ptt_auto | force_on);"),
    ('ptt_force_ignored', PT, "assign ptt_state = src ? force_on : (ptt_auto | force_on);", "assign ptt_state = src ? force_on : (ptt_auto);"),
    ('ptt_pol_ignored', PT, "ptt_o <= ptt_state ^ pol;", "ptt_o <= ptt_state;"),
]

# Bewusst nicht in der Liste, weil dem Original gleichwertig (kein Lauf kann sie unterscheiden):
#   - tx_fire ohne "!tx_d[8]": die Sendezeitbasis springt nur an ihrer Symbolgrenze, ihr Symbolindex
#     laeuft dabei nie rueckwaerts (bei pt ist die Bedingung wirksam und wird erkannt).
#   - m_down ohne "ev_ulc_r": m_up hat Vorrang und schliesst genau den ULCTRL-Fall aus.
#   - ev_r immer mit tb_stb loeschen: unterscheidet sich nur, wenn la_stb auf tb_stb faellt; der
#     Vertrag verlangt die Antwort vor dem naechsten tb_stb.
RUNS = ['bsoff', 'x10', 'x01', 'lost', 'lostue', 'ivue', 'ueta', 'pttc', 'pttd', 'pttcx', 'pttdx', 'pttd0', 'rachc',
        'uemix', 'uemixc', 'bs3f9']
VFLAGS = ['--binary', '--build-jobs', '2', '--timing', '-Wall', '-Wno-BLKSEQ', '-Wno-STMTDLY', '-Wno-INFINITELOOP', '-Wno-UNUSEDPARAM',
          '-Wno-PINCONNECTEMPTY', '-Wno-DECLFILENAME', '-Wno-UNUSEDSIGNAL', '-Wno-WIDTHTRUNC', '-Wno-WIDTHEXPAND',
          '-Wno-CMPCONST', '-Wno-UNSIGNED', '--top-module', 'tb_ap16', '-O1']


def one(root, bdir, name, fname, old, new):
    here = os.path.join(root, 'tb', 'ap16')
    d = os.path.join(bdir, 'mut', name)
    os.makedirs(d, exist_ok=True)
    srcs = []
    for f in (TB, PT):
        txt = open(os.path.join(root, 'rtl', f)).read()
        if f == fname:
            if txt.count(old) != 1:
                return name, -1, 'textstelle_%d_mal' % txt.count(old)
            txt = txt.replace(old, new)
        with open(os.path.join(d, f), 'w') as o:
            o.write(txt)
        srcs.append(os.path.join(d, f))
    srcs += [os.path.join(here, 'tb_ap16.v'), os.path.join(here, 'ap16_cmp.v'),
             os.path.join(root, 'rtl', 'hnap_symtab.v'), os.path.join(root, 'tb', 'common', 'hnap_tb_strobe.v')]
    r = subprocess.run(['verilator'] + VFLAGS + ['--Mdir', os.path.join(d, 'obj'), '-o', 'sim'] + srcs,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        open(os.path.join(d, 'build.log'), 'wb').write(r.stdout)
        return name, -1, 'uebersetzung'
    env = dict(os.environ, BIN=os.path.join(d, 'obj', 'sim'))
    for s in RUNS:
        r = subprocess.run([os.path.join(here, 'sim.sh'), 'v', s, '0', 'mut.%s.%s' % (name, s)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        for ext in ('out', 'sa.rpt', 'sb.rpt', 'sc.rpt', 'sd.rpt', 'pa.rpt', 'tb.rpt'):
            try:
                os.remove(os.path.join(bdir, 'mut.%s.%s.%s' % (name, s, ext)))
            except OSError:
                pass
        if r.returncode != 0:
            return name, 1, s
    return name, 0, '-'


def main():
    root, bdir, rpt = (os.path.abspath(x) for x in sys.argv[1:4])
    jobs = [('orig', TB, '', '')] + MUT
    assert len(set(j[0] for j in jobs)) == len(jobs)
    with ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) // 2)) as ex:
        res = list(ex.map(lambda j: one(root, bdir, *j) if j[0] != 'orig' else orig(root, bdir), jobs))
    bad = 0
    with open(rpt, 'w') as f:
        for name, k, by in res:
            if name == 'orig':
                f.write('orig %d %s\n' % (1 if k == 0 else 0, by))
                bad += (k != 0)
            else:
                f.write('%s %d %s\n' % (name, 1 if k == 1 else 0, by))
                bad += (k != 1)
        f.write('# mutationen=%d nicht_erkannt=%d\n' % (len(MUT), bad))
    return 1 if bad else 0


def orig(root, bdir):
    # unveraendertes RTL: Textstelle "" kommt nicht genau einmal vor -> eigener Weg
    here = os.path.join(root, 'tb', 'ap16')
    d = os.path.join(bdir, 'mut', 'orig')
    os.makedirs(d, exist_ok=True)
    srcs = [os.path.join(root, 'rtl', TB), os.path.join(root, 'rtl', PT), os.path.join(here, 'tb_ap16.v'),
            os.path.join(here, 'ap16_cmp.v'), os.path.join(root, 'rtl', 'hnap_symtab.v'),
            os.path.join(root, 'tb', 'common', 'hnap_tb_strobe.v')]
    r = subprocess.run(['verilator'] + VFLAGS + ['--Mdir', os.path.join(d, 'obj'), '-o', 'sim'] + srcs,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        return 'orig', -1, 'uebersetzung'
    env = dict(os.environ, BIN=os.path.join(d, 'obj', 'sim'))
    for s in RUNS:
        r = subprocess.run([os.path.join(here, 'sim.sh'), 'v', s, '0', 'mut.orig.%s' % s],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        if r.returncode != 0:
            return 'orig', 1, s
    return 'orig', 0, '-'


if __name__ == '__main__':
    sys.exit(main())
