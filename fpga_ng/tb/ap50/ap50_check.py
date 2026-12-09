#!/usr/bin/env python3
"""ap50_check.py - Auswertung einer AP-50-Kosimulation (Mitschrift <run>.log von ap50_main.cpp/cosim_glue.c)

Aufruf: ap50_check.py <run.log> <szenario> [--expect <datei>] [--json <aus.json>]
  <datei>: Sollwerte "key wert" (summary.txt der loop-Saetze bzw. Ausgabe von refloop); nur fuer scen=loop.

Jede Pruefung ist ein Eintrag {name, ok, wert}. Sollwerte kommen nie aus dem Lauf selbst: MAC-Statistik aus der
unveraenderten C-Referenz (summary.txt / refloop), Registerwerte aus den Szenario-Parametern (CFG-Zeile) und den
Festlegungen von ARCH §8.2.
"""
import json
import re
import sys
from collections import defaultdict

TXMEM_LO, TXMEM_HI = 0x2000, 0x3000
A_UE_ID, A_TA, A_UE_RACH, A_COMMIT, A_ULCTRL = 0x080, 0x070, 0x084, 0x0AC, 0x0A8
A_DESC0, A_DESC1, A_AS0L, A_AS0H, A_AS1L, A_AS1H = 0x0A0, 0x0A4, 0x090, 0x094, 0x098, 0x09C
A_USERTAB = 0x3000
STAT_KEYS = ['packets_offered_per_direction', 'ue_associated', 'ue_userid', 'ue_timing_advance', 'ue_chan_rx_succ',
             'ue_chan_rx_fail', 'ue_bytes_rx', 'ue_bytes_tx', 'bs_user2_chan_rx_succ', 'bs_user2_chan_rx_fail',
             'bs_user2_bytes_rx', 'bs_user2_bytes_tx', 'bs_user2_timingadvance']


class Run:
    def __init__(self, fn):
        self.cfg = {}
        self.w, self.lat, self.radone, self.ctxcmd, self.ctxv, self.rd = [], [], [], [], [], []
        self.statev = {'bs': [], 'ue': []}
        self.pkt, self.uesched, self.bssched, self.ueassoc, self.bsusers = [], [], [], [], []
        self.traffic, self.reg, self.usertab, self.plstat, self.final = [], defaultdict(dict), defaultdict(dict), {}, {}
        self.tool, self.errin, self.rxqovf, self.sum, self.misc = [], [], 0, {}, defaultdict(list)
        self.dlcstb = defaultdict(int)
        self.end = None
        self.swstart = {}
        for line in open(fn, errors='replace'):
            p = line.split()
            if len(p) < 2:
                continue
            c, t = int(p[0]) if p[0].isdigit() else -1, p[1]
            a = p[2:]
            if t == 'CFG':
                for kv in a:
                    k, v = kv.split('=', 1)
                    self.cfg[k] = v
            elif t == 'W':
                self.w.append((c, int(a[0]), int(a[1], 16), int(a[2], 16), int(a[3]), int(a[4]), int(a[5]), int(a[6])))
            elif t == 'R':
                self.rd.append((c, int(a[0]), int(a[1], 16), int(a[2], 16)))
            elif t == 'LAT':
                self.lat.append((c, int(a[0]), int(a[1]), int(a[2], 16), int(a[3]), int(a[4]), int(a[5]), int(a[6]),
                                 int(a[7]), int(a[8]), int(a[9])))
            elif t == 'RADONE':
                self.radone.append((c, int(a[0]), int(a[1]), int(a[2]), int(a[3])))
            elif t == 'CTXCMD':
                self.ctxcmd.append((c, int(a[0]), int(a[1], 16)))
            elif t == 'CTXV':
                self.ctxv.append((c, int(a[0]), int(a[1], 16)))
            elif t == 'STATEV':
                self.statev[a[0]].append((c, int(a[1]), [int(x) for x in a[2:]]))
            elif t == 'PKT':
                self.pkt.append((c, int(a[0]), int(a[1]), int(a[2]), int(a[3]), int(a[4]), int(a[5]), int(a[6]),
                                 int(a[7]), int(a[8]), int(a[9]), a[10]))
            elif t == 'UESCHED':
                d = {'c': c, 'g': int(a[0]), 'sf': int(a[1]), 'k': int(a[2]), 'dlc': int(a[3], 16), 'asg_ok': int(a[4])}
                for kv in a[5:]:
                    k, v = kv.split('=')
                    d[k] = int(v, 16) if k == 'reg_id' else int(v)
                self.uesched.append(d)
            elif t == 'BSSCHED':
                self.bssched.append((c, int(a[0]), int(a[1])))
            elif t == 'UEASSOC':
                self.ueassoc.append((c, int(a[0]), int(a[1]), int(a[2]), int(a[3])))
            elif t == 'BSUSERS':
                self.bsusers.append((c, int(a[0]), int(a[1]), a[2:]))
            elif t == 'TRAFFIC':
                self.traffic.append((c, int(a[0]), int(a[1])))
            elif t == 'REG':
                self.reg[int(a[0])][int(a[1], 16)] = int(a[2], 16)
            elif t == 'USERTAB':
                self.usertab[int(a[0])][int(a[1])] = int(a[2], 16)
            elif t == 'PLSTAT':
                d = {'role': a[1]}
                for kv in a[2:]:
                    k, v = kv.split('=')
                    d[k] = int(v, 16) if k == 'err_or' else int(v)
                self.plstat[int(a[0])] = d
            elif t == 'FINAL':
                d = {}
                for kv in a[1:]:
                    k, v = kv.split('=')
                    d[k] = int(v)
                self.final[a[0]] = d
            elif t == 'TOOL':
                self.tool.append((c, a))
            elif t == 'ERRIN':
                self.errin.append((c, int(a[0]), int(a[1], 16)))
            elif t == 'RXQOVF':
                self.rxqovf += 1
            elif t == 'DLCSTB':
                self.dlcstb[int(a[0])] += 1
            elif t == 'SUM':
                d = {}
                for kv in a[1:]:
                    k, v = kv.split('=')
                    d[k] = int(v)
                self.sum[int(a[0])] = d
            elif t == 'END':
                self.end = dict(kv.split('=', 1) for kv in a)
            elif t == 'SWSTART':
                self.swstart[int(a[0])] = (a[1], int(a[2]))
            else:
                self.misc[t].append((c, a))
        self.mode = self.cfg.get('mode', '?')
        # PL-Instanzen und Rollen
        if self.mode == 'pp':
            self.pl = {0: 'bs', 1: 'ue'}
        elif self.mode == 'pr':
            self.pl = {0: 'bs'}
        else:
            self.pl = {0: 'ue'}
        self.bs_inst = [k for k, r in self.pl.items() if r == 'bs']
        self.ue_inst = [k for k, r in self.pl.items() if r == 'ue']


def chk(res, name, ok, val):
    res.append({'name': name, 'ok': bool(ok), 'wert': val})


def write_parity(addr, data):
    """Paritaet eines Schreibzugriffs auf Sendedaten der PL (None = keine Sendedaten)."""
    if TXMEM_LO <= addr < TXMEM_HI:
        return [((addr - TXMEM_LO) >> 11) & 1]
    if addr in (A_DESC0, A_AS0L, A_AS0H):
        return [0]
    if addr in (A_DESC1, A_AS1L, A_AS1H):
        return [1]
    if addr == A_COMMIT:
        return [p for p in (0, 1) if data & (1 << p)]
    if addr == A_ULCTRL and (data >> 24) & 1:
        return [(data >> 26) & 1]
    return None


# ------------------------------------------------------------------------------------------------ gemeinsame Pruefungen
def common_checks(r, res, late_expected=False):
    chk(res, 'lauf_beendet', r.end is not None and r.end.get('stop') == 'ende', r.end)
    chk(res, 'software_gestartet', all(r.swstart.get(k, ('', -1))[1] == 0 for k in r.pl), r.swstart)
    slv = {k: r.sum.get(k, {}).get('slverr', -1) for k in r.pl}
    chk(res, 'axi_ohne_slverr', all(v == 0 for v in slv.values()), slv)
    budget = [(c, k, e) for c, k, e in r.errin if e & 0x27]      # err_in[2] afifo_rx_ovf, [3] afifo_tx, [4] tx_sat, [7] budget
    chk(res, 'kein_budget_oder_fifo_fehler', not budget and r.rxqovf == 0, {'errin': budget[:5], 'rxqovf': r.rxqovf})
    # nie in die laufende Paritaet geschrieben (Sendedaten: TXMEM, TX_DESC, ASSIGN, UE_ULCTRL, COMMIT)
    viol = []
    nw = 0
    t_run = {}                                   # Start der Sendung: CTRL mit tb_run (Bit 1) und tx_enable (Bit 2)
    for c, k, a, d, *_ in r.w:
        if a == 0x010 and (d & 6) == 6 and k not in t_run:
            t_run[k] = c
    for c, k, a, d, f, sf, sym, smp in r.w:
        if k not in t_run or c < t_run[k]:
            continue
        ps = write_parity(a, d)
        if ps is None:
            continue
        nw += 1
        if (sf & 1) in ps:
            viol.append((c, k, '%05x' % a, '%08x' % d, f, sf, sym, smp))
    chk(res, 'kein_schreiben_in_laufende_paritaet', not viol, {'schreibzugriffe': nw, 'verletzungen': viol[:5]})
    # Zeile 7 ARCH §9: UE-Scheduler nach dem DLCTRL, einmal je Subframe, Zuweisungen vorher gesetzt
    if r.ue_inst:
        k = r.ue_inst[0]
        n_ok = sum(1 for s in r.uesched if s['asg_ok'] == 1)
        skip = r.plstat.get(k, {}).get('skip', 0)
        sfs = [s['sf'] for s in r.uesched]
        gaps = [i for i in range(1, len(sfs)) if sfs[i] != (sfs[i - 1] + 1) % 8]
        # waehrend einer kuenstlichen Verzoegerung fallen DLCTRL-Interrupts zusammen (ein IRQ_STATUS-Bit)
        chk(res, 'z7_ue_scheduler_je_dlctrl', len(r.uesched) > 0 and n_ok == len(r.uesched) and
            (late_expected or (len(r.uesched) + skip == r.dlcstb.get(k, -1) and not gaps)),
            {'dlctrl_irq': r.dlcstb.get(k), 'scheduler_laeufe': len(r.uesched), 'zuweisung_vor_lauf_ok': n_ok,
             'spaet_ausgelassen': skip, 'luecken': len(gaps)})


def duty_checks(r, res):
    """Pflichten der Software (PLAN AP-50 [Stufe 1], ARCH §8.2-§8.4)"""
    out = {}
    ok = True
    for k in r.pl:
        wk = [(c, a, d) for c, kk, a, d, *_ in r.w if kk == k]
        t_run = next((c for c, a, d in wk if a == 0x010 and (d & 0xE) == 0xE), None)
        rs = [d for c, a, d in wk if a == 0x030 and (t_run is None or c < t_run)]
        pt = [d for c, a, d in wk if a == 0x078 and (t_run is None or c < t_run)]
        sch = [d for c, a, d in wk if a == 0x074 and (t_run is None or c < t_run)]
        st_w = [c for c, a, d in wk if 0x1000 <= a < 0x2000]
        st_late = [c for c in st_w if t_run is not None and c >= t_run]
        later_chg = [(c, a) for c, a, d in wk if a in (0x074, 0x078) and t_run is not None and c >= t_run]
        o = {'t_run': t_run, 'RATE_SHIFT': ['%x' % x for x in rs], 'PTT': pt, 'SCHED': ['%x' % x for x in sch],
             'symtab_writes': len(st_w), 'symtab_nach_tb_run': len(st_late), 'ptt_sched_nach_tb_run': len(later_chg)}
        okk = (t_run is not None and rs and rs[-1] == 0x0E0D and pt and (pt[-1] & 0xFFF) == 68 and sch and
               ((sch[-1] >> 8) & 15) >= 2 and len(st_w) == 256 and not st_late and not later_chg)
        if r.pl[k] == 'bs':      # vor jedem COMMIT SCHED_SNAP erneut gelesen (zwei Lesezugriffe seit dem vorigen)
            commits = [c for c, a, d in wk if a == A_COMMIT and t_run is not None and c >= t_run]
            reads = [c for c, kk, a, d in r.rd if kk == k]
            bad = 0
            prev = 0
            for c in commits:
                n = sum(1 for x in reads if prev < x < c)
                if n < 2:
                    bad += 1
                prev = c
            o['commits'] = len(commits)
            o['commits_ohne_neues_sched_snap'] = bad
            okk = okk and bad == 0 and len(commits) > 0
        out[k] = o
        ok = ok and bool(okk)
    chk(res, 'pflichten_software', ok, out)


def cnt_late_checks(r, res):
    v = {k: (r.reg[k].get(0x128, -1), r.reg[k].get(0x12C, -1), (r.reg[k].get(0x0B0, 0) >> 8) & 255) for k in r.pl}
    chk(res, 'cnt_late_0', all(a == 0 and b == 0 and c == 0 for a, b, c in v.values()),
        {k: {'CNT_LATE': a, 'CNT_COMMIT_DROP': b, 'COMMIT_STATUS.CNT_LATE': c} for k, (a, b, c) in v.items()})


def crc_checks(r, res, ref_side_ok=True):
    fails = {}
    if 'bs_user2' in r.final:
        fails['bs_mac_fail'] = r.final['bs_user2']['fail']
    if 'ue' in r.final:
        fails['ue_mac_fail'] = r.final['ue']['fail']
    for k in r.pl:
        fails['pl%d_crc_bad' % k] = sum(r.reg[k].get(a, -1) for a in (0x104, 0x10C, 0x114, 0x11C))
    bad_pkts = [p for p in r.pkt if p[5] == 0]
    fails['pakete_crc_schlecht'] = len(bad_pkts)
    chk(res, 'ohne_crc_fehler', all(v == 0 for v in fails.values()), fails)


def snapshot(r, side, T):
    """letzter Stand mit Bezugszeit <= T; Reihenfolge an der Grenze pruefen"""
    ev = r.statev[side]
    last = None
    order_ok = True
    for i, (c, reft, vals) in enumerate(ev):
        if reft <= T:
            if any(e[1] > T for e in ev[:i]):
                order_ok = False
            last = vals
    return last, order_ok


def loop_checks(r, res, expect):
    nsf = int(r.cfg['nsf'])
    T = nsf * 64 - 1
    bs, ok_b = snapshot(r, 'bs', T)
    ue, ok_u = snapshot(r, 'ue', T)
    got = {}
    got['packets_offered_per_direction'] = sum(1 for c, g, n in r.traffic if g <= T)
    if ue:
        got.update({'ue_chan_rx_succ': ue[0], 'ue_chan_rx_fail': ue[1], 'ue_bytes_rx': ue[2], 'ue_bytes_tx': ue[3],
                    'ue_timing_advance': ue[4], 'ue_associated': ue[5], 'ue_userid': ue[6]})
    if bs and bs[5]:
        got.update({'bs_user2_chan_rx_succ': bs[0], 'bs_user2_chan_rx_fail': bs[1], 'bs_user2_bytes_rx': bs[2],
                    'bs_user2_bytes_tx': bs[3], 'bs_user2_timingadvance': bs[4]})
    diff = {k: (got.get(k), expect.get(k)) for k in STAT_KEYS if got.get(k) != expect.get(k)}
    chk(res, 'mac_statistik_gleich_bezug', ok_b and ok_u and not diff,
        {'gemessen': got, 'abweichungen': diff, 'reihenfolge_ok': ok_b and ok_u})
    chk(res, 'assoziiert', got.get('ue_associated') == 1 and got.get('ue_userid') == 2, got.get('ue_userid'))
    return got


# ------------------------------------------------------------------------------------------------ Szenarien
def sc_ulmcs(r, res):
    new = int(r.cfg['par2'])
    s = r.misc.get('ULMCS_SET', [])
    if not s:
        chk(res, 'z1_ulmcs', False, 'ULMCS_SET fehlt')
        return
    c0 = s[0][0]
    bsk = r.bs_inst[0]
    ut = [(c, d) for c, k, a, d, *_ in r.w if k == bsk and a == A_USERTAB + 8 and c >= c0]
    ut_new = [(c, d) for c, d in ut if (d & 1) and ((d >> 1) & 7) == new]
    ul = [p for p in r.pkt if p[1] == bsk and p[2] == 4 and p[0] > c0]
    first = ul[0] if ul else None
    old_after = [p for p in ul if p[4] != new]
    ok = (bool(ut_new) and first is not None and first[4] == new and first[5] == 1 and ut_new[0][0] < first[0]
          and not old_after and all(p[5] == 1 for p in ul)
          and r.final.get('bs_user2', {}).get('ul_mcs') == new and r.final.get('ue', {}).get('ul_mcs') == new)
    chk(res, 'z1_ulmcs_usertab_vor_slot_und_dekodiert', ok,
        {'set_takt': c0, 'usertab_neu_takt': ut_new[0][0] if ut_new else None,
         'erster_ul_slot': first and {'takt': first[0], 'mcs': first[4], 'crc_ok': first[5]},
         'ul_slots_danach': len(ul), 'davon_alte_mcs': len(old_after), 'crc_fehler': sum(1 for p in ul if p[5] == 0),
         'mac_ul_mcs_bs': r.final.get('bs_user2', {}).get('ul_mcs'), 'mac_ul_mcs_ue': r.final.get('ue', {}).get('ul_mcs')})


def sc_remove(r, res, patched):
    bsk, uek = 0, 1
    drop = [u for u in r.bsusers if u[2] == 0 and u[1] > 0]
    if not drop:
        chk(res, 'z2_nutzer_entfernt', False, 'kein Entfernen beobachtet')
        return
    cd = drop[0][0]
    del_cmd = [c for c, k, cmd in r.ctxcmd if k == bsk and cmd == 0x22]
    ctxv_off = [c for c, k, m in r.ctxv if k == bsk and not (m & 4)]
    ut0 = [c for c, k, a, d, *_ in r.w if k == bsk and a == A_USERTAB + 8 and d == 0]
    fin_ut = r.usertab[bsk].get(2, -1)
    st = r.plstat.get(bsk, {})
    shim_ok = (st.get('shim_calls', -1) == 0) if patched else (st.get('shim_calls', -1) == 1)
    ok = (bool(del_cmd) and bool(ctxv_off) and bool(ut0) and (fin_ut & 0x1F) == 0 and st.get('del') == 1 and shim_ok
          and abs(del_cmd[0] - cd) < 100000 and max(ctxv_off) > del_cmd[0] - 1)
    chk(res, 'z2_kontext_und_usertab_geloescht', ok,
        {'entfernt_g': drop[0][1], 'ctx_cmd_loeschen': del_cmd[:2], 'ctx_valid_aus': ctxv_off[:2],
         'usertab0_geschrieben': ut0[:2], 'usertab_ende': '%08x' % fin_ut, 'plstat_del': st.get('del'),
         'shim_aufrufe': st.get('shim_calls'), 'variante': 'patch' if patched else 'ohne_patch'})
    # UE: Verbindungsende -> associated 0, TIMING_ADVANCE 0, danach RA erneut
    ta = int(round(2 * float(r.cfg.get('delay', 0))))
    sess = [a for a in r.ueassoc if a[2] == 0 and a[0] > cd - 3000000]
    ta_w = [(c, d) for c, k, a, d, *_ in r.w if k == uek and a == A_TA]
    id_w = [(c, d) for c, k, a, d, *_ in r.w if k == uek and a == A_UE_ID]
    ra_w = [(c, d) for c, k, a, d, *_ in r.w if k == uek and a == A_UE_RACH and (d >> 16) & 1]
    if sess:
        cs = sess[0][0] - 5000          # Spiegelung im selben Durchlauf, unmittelbar vor der Zeile UEASSOC
        ta_before = [d for c, d in ta_w if c < cs]
        ok2 = (bool(ta_before) and ta_before[-1] == ta and any(c >= cs and d == 0 for c, d in ta_w)
               and any(c >= cs and not (d >> 4) & 1 for c, d in id_w) and any(c > cs for c, d in ra_w))
    else:
        ok2 = False
    chk(res, 'z5_ta_bei_verbindungsende_0', ok2,
        {'verbindungsende_takt': sess[0][0] if sess else None, 'ta_soll_vorher': ta,
         'ta_schreibzugriffe': [(c, d) for c, d in ta_w][:6], 'ue_id_danach': [('%x' % d) for c, d in id_w if sess and c >= sess[0][0] - 5000][:3],
         'ra_danach': len([1 for c, d in ra_w if sess and c > sess[0][0]])})


def sc_assoc(r, res):
    uek = 1
    ta = int(round(2 * float(r.cfg.get('delay', 0))))
    a = [x for x in r.ueassoc if x[2] == 1]
    if not a:
        chk(res, 'z3_register_vor_erstem_ul_latch', False, 'keine Assoziation')
        return
    ca = a[0][0]
    id_w = [(c, d) for c, k, ad, d, *_ in r.w if k == uek and ad == A_UE_ID and (d >> 4) & 1 and (d & 15) == 2]
    ta_w = [(c, d) for c, k, ad, d, *_ in r.w if k == uek and ad == A_TA and d == ta]
    lat1 = [l for l in r.lat if l[1] == uek and l[4] == 1]
    first_lat = lat1[0][0] if lat1 else None
    ok = (bool(id_w) and bool(ta_w) and first_lat is not None and id_w[0][0] < first_lat and ta_w[0][0] < first_lat
          and a[0][3] == 2 and a[0][4] == ta and r.reg[uek].get(A_TA, -1) == ta
          and (r.reg[uek].get(A_UE_ID, 0) & 0x1F) == 0x12)
    chk(res, 'z3_register_vor_erstem_ul_latch', ok,
        {'assoziiert_takt': ca, 'mac': {'userid': a[0][3], 'ta': a[0][4]}, 'ta_soll': ta,
         'ue_id_takt': id_w[0] if id_w else None, 'ta_takt': ta_w[0] if ta_w else None, 'erster_ul_latch_takt': first_lat,
         'reg_ende': {'UE_ID': '%x' % r.reg[uek].get(A_UE_ID, -1), 'TA': r.reg[uek].get(A_TA, -1)}})
    bsu = r.final.get('bs_user2', {})
    chk(res, 'z5_ta_ungleich_0_wirkt', bsu.get('ta') == ta and bsu.get('fail') == 0 and bsu.get('succ', 0) > 10,
        {'bs_ta': bsu.get('ta'), 'bs_succ': bsu.get('succ'), 'bs_fail': bsu.get('fail')})


def sc_raretry(r, res):
    uek, bsk = 1, 0
    ra_w = [(c, d, f) for c, k, a, d, f, sf, sym, smp in r.w if k == uek and a == A_UE_RACH and (d >> 16) & 1]
    tries = [(d >> 8) & 255 for c, d, f in ra_w]
    ruid = set(d & 255 for c, d, f in ra_w)
    frames = [f for c, d, f in ra_w]
    done = [x for x in r.radone if x[1] == uek]
    assoc = [x for x in r.ueassoc if x[2] == 1]
    ca = assoc[0][0] if assoc else None
    req = [p for p in r.pkt if p[1] == bsk and p[2] == 6]
    acc_try = int(req[0][11][2:4], 16) if req else None
    ra_after = [x for x in done if ca is not None and x[0] > ca + 600000]
    ok = (len(tries) >= 3 and tries == list(range(len(tries))) and len(ruid) == 1 and
          all(frames[i + 1] == frames[i] + 1 for i in range(len(frames) - 1)) and len(done) == len(ra_w) and
          ca is not None and acc_try == len(tries) - 1 and not ra_after)
    chk(res, 'z4_ra_je_frame_bis_assoziiert', ok,
        {'versuche': tries, 'rachuserid': sorted(ruid), 'frames': frames, 'bursts_gesendet': len(done),
         'angenommener_versuch': acc_try, 'assoziiert': ca is not None, 'bursts_nach_assoziation': len(ra_after)})


def sc_late(r, res, kind):
    st = r.misc.get({'late_a': 'STALL_A', 'late_b': 'STALL_B', 'late_ue': 'STALL_UE'}[kind], [])
    k = 1 if kind == 'late_ue' else 0
    if not st:
        chk(res, 'z8_verzoegerung_ausgefuehrt', False, 'kein STALL')
        return
    cs = st[0][0]
    ends = r.misc.get({'late_a': 'STALL_A_END', 'late_b': 'STALL_B_END', 'late_ue': 'STALL_UE_END'}[kind], [])
    ce = ends[0][0] if ends else None
    missed = [l for l in r.lat if l[1] == k and l[4] == 1 and (l[6] >> l[2]) & 1 == 0 and cs <= l[0] <= (ce or cs) + 20000]
    cnt_late = r.reg[k].get(0x128, -1)
    stt = r.plstat.get(k, {})
    late_flag = bool(stt.get('err_or', 0) & 1) or stt.get('irq_late', 0) > 0
    drop = r.reg[k].get(0x12C, -1)
    chk(res, 'z8_kein_verspaetetes_commit', drop == 0, {'CNT_COMMIT_DROP': drop})
    chk(res, 'z8_late_commit', len(missed) >= 1 and cnt_late >= 1 and late_flag,
        {'verpasste_latchpunkte_waehrend': len(missed), 'CNT_LATE': cnt_late, 'err_status_or': stt.get('err_or'),
         'irq_late': stt.get('irq_late'), 'sw_ausgelassen': stt.get('skip'), 'sw_abgebrochen': stt.get('abort'),
         'stall_takte': (ce - cs) if ce else None})


def sc_tools(r, res):
    t = {a[0]: a for c, a in r.tool}
    ck = t.get('check_clk')
    iq = t.get('iqcap')
    fe = t.get('fec')
    ok_ck = ck is not None and ck[2] == '0'
    d = dict(kv.split('=') for kv in iq[2:] if '=' in kv) if iq else {}
    ok_iq = bool(d) and d.get('n') == '2048' and d.get('checked') == '2048' and d.get('mismatch') == '0' and int(d.get('sum_abs', 0)) > 0
    f = dict(kv.split('=') for kv in fe[2:] if '=' in kv) if fe else {}
    ok_fe = f.get('crc_ok') == '1' and f.get('equal') == '1'
    chk(res, 'werkzeug_check_clk', ok_ck, ' '.join(ck[2:]) if ck else None)
    chk(res, 'werkzeug_iqcap_gleich_tb', ok_iq, d)
    chk(res, 'werkzeug_fec_job_gleich_r4', ok_fe, f)


def main():
    a = sys.argv[1:]
    fn, scen = a[0], a[1]
    expect, out = None, None
    if '--expect' in a:
        expect = {}
        for line in open(a[a.index('--expect') + 1]):
            p = line.split()
            if len(p) == 2 and not line.startswith('#'):
                expect[p[0]] = int(p[1])
    if '--json' in a:
        out = a[a.index('--json') + 1]
    r = Run(fn)
    res = []
    late = scen.startswith('late')
    common_checks(r, res, late_expected=late)
    duty_checks(r, res)
    got = None
    if scen == 'loop':
        cnt_late_checks(r, res)
        crc_checks(r, res)
        got = loop_checks(r, res, expect or {})
    elif scen == 'ulmcs':
        cnt_late_checks(r, res)
        crc_checks(r, res)
        sc_ulmcs(r, res)
    elif scen in ('remove', 'remove_static', 'remove_patched'):
        sc_remove(r, res, scen == 'remove_patched')
    elif scen == 'assoc':
        cnt_late_checks(r, res)
        crc_checks(r, res)
        sc_assoc(r, res)
    elif scen == 'raretry':
        cnt_late_checks(r, res)
        crc_checks(r, res)
        sc_raretry(r, res)
    elif late:
        sc_late(r, res, scen)
    elif scen == 'tools':
        cnt_late_checks(r, res)
        sc_tools(r, res)
    ok = all(x['ok'] for x in res)
    rep = {'log': fn, 'scen': scen, 'ok': ok, 'checks': res, 'stat': got, 'cfg': r.cfg}
    if out:
        json.dump(rep, open(out, 'w'), indent=1, default=str)
    for x in res:
        print('%s %-44s %s' % ('PASS' if x['ok'] else 'FAIL', x['name'], json.dumps(x['wert'], default=str)[:300]))
    print('RESULT', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
