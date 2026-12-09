#!/usr/bin/env python3
"""ap31_model.py - Golden-Model der PS/PL-Naht und Stimulus-Erzeugung fuer tb/ap31 (AP-31)

NG-Stand (HNAP-NG Stufe A): liest ng/rtl/ng_regs.yaml; USERTAB-Felder, TX_DESC-Byte {valid, stufe, rv, 0}, NG_CFG und
die 15 Paketgrößen kommen aus der YAML-Datei. Aufruf mit "--features N": Kurzprogramm für den Prüfling mit Parameter
FEATURES = N (run_ap31.sh, Kriterium Z3).
Stand C1 (ng/fpga/c1_naht.md §2, §9; ARCH §8.2 [C1]): VERSION 0x0003_0000, NG_CFG mit sw_en/harq_en/ton_en (Maske 0x37F),
NG_UE_ID (Ausgang ng_ue_id), RX_DESCp_LO/_HI (Reset 0xF000F000) und SW_TABp mit den Latches lat_rxd<p>/lat_sw<p> (mit
lat_stb, lat_mask[4], lat_par; ohne pending: lat_sw = 0, lat_rxd = Stufe 15 in allen Schlitzen; SW_TABp.valid wird beim
Latch und bei verworfenem COMMIT[p] gelöscht), NG_KTX (lesen = Eingang ktx_dtheta; schreiben = Puls ng_ktx_wr mit Wert,
nicht geschriebene Bytes aus ktx_dtheta, ohne Byte kein Puls), NG_KTX_ST (lesen [3:0] = ktx_n; [8] mit WSTRB[1] = Puls
ng_ktx_clr, liest 0), Zähler 0x180 … 0x194 an cnt_ng[5:0] (0x198, 0x19C lesen 0).
Stand C2 (ng/fpga/c2_naht.md §1 Nr. 6, §6; ARCH §8.2 [C2]): VERSION 0x0004_0000, FEATURES Bit 8 ton_harq (Z3 dazu mit
0x1BF und 0x1A3), Zähler CNT_TON 0x198 / CNT_HARQ_KOMB 0x19C an cnt_ng[7:6] (cnt_ng 8 bit), UE_TON (Schreibmaske aus den
Feldern 0x3F33, Ausgang ue_ton = {srton, qart, sr_t1, sr}, lesen [29:16] = Eingang ue_ton_st; der Puls ue_sr_done löscht
sr, ein Schreibzugriff im selben Takt gewinnt für die Bytes, die er schreibt), NG_TON (Reset 0x003C2480, Ausgang ng_ton),
NG_HARQ (lesen [23:0] = Eingang ng_harq_st; [31] mit WSTRB[3] = Puls ng_harq_clr, liest 0). Lage der Nur-lesen-Felder in
UE_TON und NG_HARQ aus der YAML-Datei, Reihenfolge der Eingangsbits aus der Naht (§3.1, §5.3).
Stand C3 (ng/fpga/c3_naht.md §1 Nr. 8, §7, §9, §15 Nr. 5, 7; Arbeitspaket C3.5): VERSION 0x0005_0000, FEATURES Bit 10 c3
(Z3 dazu mit 0x5BF, 0x5A3, 0x400, 0x59B), SYNC_CFO_ROH 0x148 (lesen = Eingang sync_cfo_roh), NG_SYNC 0x154 (Reset
0x0001_0410, gespeichert halt/fenster/ra_vorw, Ausgang ng_sync = {ra_vorw, fenster, halt}, [31] neu mit WSTRB[3] = Puls
ng_sync_neu, liest 0), SYNC_ST 0x158 (lesen = Eingang sync_st in der Lage des Registers), Zähler CNT_SYNC_FREI …
CNT_SYNC_S1FEHL 0x15C … 0x16C an cnt_sy[4:0], SW_TABp + sb_valid [12] (rwlc, gelöscht wie valid<k>) und sb_l [31:24],
lat_sw<p> = {sb_l, sb_valid, ring_l, Einträge} (28 bit), NG_UE_ID + sb_lesen [18] (Ausgang ng_ue_id 19 bit).

Liest ng/rtl/ng_regs.yaml (Registertabelle ARCH §8) und Referenzvektoren, schreibt
    <out>/prog.hex      Programm fuer tb_ap31.v (96-bit-Worte, Aufbau siehe tb_ap31.v)
    <out>/pkt.hex       Kopffelder und Bytes der RXQ-Pakete
    <out>/exp.hex       Soll-Werte aller gelesenen/beobachteten Worte (hnap_tb_cmp)
    <out>/sections.txt  je Pruefabschnitt: Kriterium, Name, erster Index, Anzahl Soll-Worte
    <out>/rxq_dump.txt  die RXQ-Soll-Worte des Rundlaufs (fuer den C-Header-Test)

Das Modell kennt das RTL nicht: Register, Masken, Reset-Werte und Zugriffsarten kommen
aus der YAML-Datei, das Verhalten aus ARCH §2.3, §8.2-§8.4 und docs/abweichungen/ap31.md.
Aufruf: ap31_model.py <ng_regs.yaml> <ref/vectors> <out-verzeichnis> [--features N]
"""
import os
import random
import sys

import yaml

M32 = 0xFFFFFFFF

# Eingangs-, Puls- und Ausgangsindizes der Testbench (tb_ap31.v)
IN = dict(status=0, sync_state=1, s1_tries=2, tb_tx=3, tb_rx=4, t_abs=5, ue_syncinfo=6, ue_dlctrl=7,
          raw0=8, raw1=9, ring_wptr=10, fec=11, sync_cfo=12, sync_e=13, sync_t=14, lat_loop=15,
          lclk_hz=16, strobe=17, ctx_valid=18, vit_qlevel=19, lat=20, ut_user=21, bfm_delay=22,
          ktx_dtheta=23, ktx_n=24,                                                  # C1
          ue_ton_st=25, ng_harq_st=26,                                              # C2
          sync_st=27, sync_cfo_roh=28,                                              # C3
          ng_ta_ist=29, ng_pegel_ist=30, c4_st=31)                                  # C4: c4_st = {ktx_idx_akt[5:0], ktx_m[3:0], 2'b0, ue_sond_st, stell_wirksam}
PU = dict(sf_tick=0, lat_stb=1, dlctrl=2, ra_done=3, rach=4, sync_gain=5, sync_loss=6, smp_tick=7,
          trig=8, err2=9, err3=10, err4=11, err5=12, err6=13, err7=14, cnt0=15, cntn0=25,     # C1: cntn0 … +7 = cnt_ng (C2: 8 bit)
          sr_done=33,                                                                       # C2: ue_sr_done
          cnt_sy0=34,                                                                       # C3: cnt_sy0 … +4 = cnt_sy
          sond_done=39, stell_done=40, cnt_c40=41)                                          # C4: ue_sond_done, stell_done, cnt_c4[1:0]
N_CNTN = 8                                  # C2: Leitungen von cnt_ng (C1: 6)
N_CNTS = 5                                  # C3: Leitungen von cnt_sy (Zähler 0x15C … 0x16C)
N_PULS = 43                                 # C4: Breite der Pulsmaske (C2: 34; C3: 39)
OUT_RW = ['CTRL', 'ROLE', 'COMPAT', 'RXSEL', 'LOOP_DELAY', 'LOOP_CFO', 'LOOP_GAIN', 'RATE_SHIFT',
          'RX_OFFSET_SMP', 'UL_OFFSET_SMP', 'TIMING_ADVANCE', 'SCHED', 'PTT', 'SYNC_THR', None,
          'UE_RA', None, 'RING_CTRL', None, 'TRACE_SEL', 'TB_SET_EPOCH_LO']
# C3 Stufe 3 (C3.19, c3_naht.md §9): UE_ID (14), BS_SYNCINFO (16), FEC_JOB (18) entfallen - die Testbench legt diese
# Ausgänge auf 0 (None); 0x084 heißt UE_RA. Ebenso 0: 22 ctx_cmd, 23 fec_start, 24 … 27 lat_assign, 30 lat_ulctrl,
# 33/34 USERTAB-Abfrage. Die Fenster USERTAB, CTX, FEC_IN, FEC_OUT stehen nicht mehr in der YAML: der Registerblock gibt
# ihre Zugriffe auf den Fensterbus (wie jede Lücke).
N_OUT = 65                                  # C4: 54 ng_ktx_cfg, 55/56 ng_mittel, 57/58 lat_sond, 59 ng_ta_soll, 60 ng_pegel_soll,
                                            #     61 ng_stell_ab, 62 gezählte Pulse {ng_stell_wr, ta_alt_wr}, 63 ng_ktx_idx,
                                            #     64 gezählte Pulse {ng_ktx_hg_neu, ng_ktx_alle}
                                            # NG: 39 = ng_cfg; C1: 40 ng_ue_id, 41/42 lat_sw, 43 … 46 lat_rxd, 47/48 ng_ktx;
                                            # C2: 49 ue_ton, 50 ng_ton, 51 gezählte Pulse ng_harq_clr
                                            # C3: 52 ng_sync, 53 gezählte Pulse ng_sync_neu
# C2: Bitlage der Eingänge in den Nur-lesen-Feldern (c2_naht.md §3.1 ue_ton_st, §5.3 ng_harq_st): Feld -> (lsb im Eingang,
# Breite); die Lage im Register kommt aus der YAML-Datei
ST_UE_TON = dict(t2_q=(0, 8), t2_sr=(8, 1), t1_q=(9, 4), t1_sr=(13, 1))
ST_NG_HARQ = dict(ndi=(0, 8), bekannt=(8, 8), gilt=(16, 8))
# C3 Stufe 3: entfallene Register (0x084 heißt jetzt UE_RA; UE_RACH bleibt als zweiter Name derselben Adresse) und Fenster
ENTFALLEN_REG = dict(UE_ID=0x080, UE_RACH=0x084, BS_SYNCINFO=0x088, UE_SYNCINFO=0x08C, ASSIGN0_LO=0x090, ASSIGN0_HI=0x094,
                     ASSIGN1_LO=0x098, ASSIGN1_HI=0x09C, UE_ULCTRL=0x0A8, UE_DLCTRL_RAW0=0x0B8, UE_DLCTRL_RAW1=0x0BC,
                     CTX_CMD=0x0C0, FEC_JOB=0x0D8, CNT_CRC_OK_CTRL=0x108, CNT_CRC_BAD_CTRL=0x10C, CNT_VIT_QMAX=0x13C)
ENTFALLEN_WIN = dict(USERTAB=0x03000, CTX=0x04000, FEC_IN=0x08000, FEC_OUT=0x09000)
RXD_KEIN = 0xF000F000F000F000               # C1: lat_rxd<p> ohne COMMIT und nach Reset (Stufe 15 = kein Empfang)
M_TB = 0xFFF73F7F
TBS_ALT = [62, 93, 125, 187, 188, 282, 251]  # MCS 0..6 der HNAP-Vektoren (0xA5-Pakete tragen weiter mcs[2:0])


def read_vec(path):
    """Vektordatei D09 §8.2 -> Liste (kopf-dict, [werte])"""
    recs = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith('#'):
                hdr = {}
                for tok in line[1:].split():
                    if '=' in tok:
                        k, v = tok.split('=', 1)
                        hdr[k] = v
                recs.append((hdr, []))
            else:
                recs[-1][1].append(line)
    for hdr, vals in recs:
        assert int(hdr['len']) == len(vals), (path, hdr)
    return recs


class Model:
    def __init__(self, y, features=None):
        self.y = y
        self.features = features                    # Parameter FEATURES des Prüflings (None: YAML-Reset)
        # C3 Stufe 3: ohne Abschnitt usertab (USERTAB entfällt)
        self.regs = {r['name']: r for r in y['registers']}
        self.by_off = {r['offset']: r for r in y['registers']}
        self.win = {w['name']: w for w in y['windows']}
        self.val = {}
        self.wmask = {}
        self.rmask = {}
        for r in y['registers']:
            wm = 0
            rm = 0
            for f in r['fields']:
                acc = f.get('access', r['access'])
                m = ((1 << f['width']) - 1) << f['lsb']
                assert rm & m == 0, (r['name'], f['name'])
                rm |= m
                if acc in ('rw', 'rwhc', 'rwlc'):
                    wm |= m
            self.wmask[r['name']] = wm
            self.rmask[r['name']] = rm
            if wm:
                self.val[r['name']] = r['reset'] & wm
        self.in_lo = [0] * 32
        self.in_hi = [0] * 32
        self.irq = 0
        self.err = 0
        self.pending = [0, 0]
        self.open = [0, 0]
        self.late = 0
        self.cnt_late8 = 0
        self.lat_assign = [0, 0]
        self.lat_desc = [0, 0]
        self.lat_ulctrl = 0
        self.snap = 0
        self.t_hi = 0
        self.epoch_hi = 0
        self.n_epoch = 0
        self.ctx_cmd = 0
        self.n_ctx = 0
        self.n_fec = 0
        self.cnt = [0] * 16
        self.cntn = [0] * 8                         # C1: Zähler 0x180 … 0x19C (6 belegt)
        self.lat_sw = [0, 0]                        # C1
        self.lat_rxd = [RXD_KEIN, RXD_KEIN]         # C1
        self.ktx_wdata = 0                          # C1
        self.n_ktx_wr = 0                           # C1
        self.n_ktx_clr = 0                          # C1
        self.n_harq_clr = 0                         # C2
        self.cnts = [0] * N_CNTS                    # C3: Zähler 0x15C … 0x16C
        self.n_sync_neu = 0                         # C3
        self.cntc = [0, 0]                          # C4: Zähler 0x0F0, 0x0F4
        self.lat_sond = [0, 0]                      # C4
        self.n_stell_wr = 0                         # C4
        self.n_ta_alt_wr = 0                        # C4
        self.n_hg_neu = 0                           # C4
        self.n_alle = 0                             # C4
        self.txmem = bytearray(4096)
        self.ut = [0] * 16
        self.xmem = [0] * 256
        self.n_xb_rd = 0
        self.n_xb_wr = 0
        self.xb_last = 0
        self.xb_delay = 0
        self.rxq = []
        self.rxq_depth = y['rxq']['depth_words']
        self.rxq_rsv = y['rxq']['reserve_words']
        self.episode = False
        self.n_drop = 0

    # ---------------------------------------------------------------- Hilfen
    def fld(self, reg, name):
        for f in self.regs[reg]['fields']:
            if f['name'] == name:
                return f['lsb'], f['width']
        raise KeyError((reg, name))

    def get(self, reg, name):
        lsb, w = self.fld(reg, name)
        return (self.val[reg] >> lsb) & ((1 << w) - 1)

    def bit(self, reg, name):
        return 1 << self.fld(reg, name)[0]

    def sync(self):
        if self.rxq:
            self.irq |= self.bit('IRQ_STATUS', 'rxq_ne')

    def ev_err(self, name):
        self.err |= self.bit('ERR_STATUS', name)
        self.irq |= self.bit('IRQ_STATUS', 'err')

    def ev_late(self):
        self.ev_err('late_commit')
        self.irq |= self.bit('IRQ_STATUS', 'late')

    def window(self, addr):
        for w in self.y['windows']:
            if w['offset'] <= addr < w['offset'] + w['size']:
                return w
        return None

    @staticmethod
    def merge(old, new, strb):
        r = 0
        for b in range(4):
            src = new if (strb >> b) & 1 else old
            r |= src & (0xFF << (8 * b))
        return r

    @staticmethod
    def zeroed(new, strb):
        return Model.merge(0, new, strb)

    def desc_name(self, p):
        return 'TX_DESC%d' % p

    def clear_desc_valid(self, p, slots):
        for s in slots:
            self.val[self.desc_name(p)] &= ~self.bit(self.desc_name(p), 'valid%d' % s) & M32

    def clear_sw_valid(self, p):
        """C1: SW_TABp.valid0 … valid2 löschen (Latch-Punkt, verworfenes COMMIT); C3: ebenso sb_valid"""
        n = 'SW_TAB%d' % p
        for k in range(3):
            self.val[n] &= ~self.bit(n, 'valid%d' % k) & M32
        self.val[n] &= ~self.bit(n, 'sb_valid') & M32
        self.val['RX_SOND'] &= ~self.bit('RX_SOND', 'valid%d' % p) & M32       # C4: RX_SOND.valid<p> ebenso

    def lat_sw_wert(self, p):
        """C3: lat_sw<p>[27:0] = {sb_l[7:0], sb_valid, ring_l[6:0], Einträge[11:0]} aus SW_TABp (c3_naht.md §7)"""
        n = 'SW_TAB%d' % p
        g = lambda f: self.get(n, f)
        return (g('sb_l') << 20) | (g('sb_valid') << 19) | (g('ring_l') << 12) | (self.val[n] & 0xFFF)

    def st_feld(self, reg, idx, lage):
        """C2: Nur-lesen-Felder eines Registers aus einem Eingang (lage: Feld -> (lsb im Eingang, Breite))"""
        e = self.in_lo[IN[idx]]
        v = 0
        for name, (lsb_e, w) in lage.items():
            lsb_r, w_r = self.fld(reg, name)
            assert w_r == w, (reg, name)
            v |= ((e >> lsb_e) & ((1 << w) - 1)) << lsb_r
        return v

    # ---------------------------------------------------------------- Lesen
    def read(self, addr):
        """liefert (wert, slverr)"""
        self.sync()
        w = self.window(addr)
        if w is None or w['impl'] == 'xbus':
            if self.xb_delay == M32:
                return 0, True
            self.n_xb_rd += 1
            self.xb_last = addr >> 2
            return self.xmem[(addr >> 2) & 0xFF], False
        off = addr - w['offset']
        if w['name'] == 'TXMEM':
            o = off & ~3
            return int.from_bytes(self.txmem[o:o + 4], 'little'), False
        if w['name'] == 'USERTAB':
            i = off >> 2
            if i >= 16:
                return 0, False
            return self.ut[i] | (((self.in_lo[IN['ctx_valid']] >> i) & 1) << self.ut_ctx_lsb), False
        r = self.by_off.get(off & ~3)
        if r is None:
            return 0, False
        return self.read_reg(r['name']), False

    def read_reg(self, n):
        i = self.in_lo
        if n == 'ID':
            return self.regs[n]['reset']
        if n == 'FEATURES' and self.features is not None:
            return self.features
        if n in ('VERSION', 'FEATURES'):
            return self.regs[n]['reset']
        if n == 'STATUS':
            v = (i[IN['status']] & 0x1F) | ((0 if self.rxq else 1) << 5)
            return v | ((i[IN['sync_state']] & 0xFF) << 8) | ((i[IN['s1_tries']] & 0xFF) << 16)
        if n == 'IRQ_STATUS':
            return self.irq
        if n == 'ERR_STATUS':
            return self.err
        if n == 'SCHED_SNAP':
            return self.snap
        if n == 'TB_TX':
            return i[IN['tb_tx']] & self.rmask[n]
        if n == 'TB_RX':
            return i[IN['tb_rx']] & self.rmask[n]
        if n == 'T_ABS_LO':
            self.t_hi = self.in_hi[IN['t_abs']] & 0xFFFF
            return i[IN['t_abs']]
        if n == 'T_ABS_HI':
            return self.t_hi
        if n == 'UE_SYNCINFO':
            return i[IN['ue_syncinfo']] & self.rmask[n]
        if n == 'COMMIT_STATUS':
            return (self.pending[0] | (self.pending[1] << 1) | (self.late << 2) | (self.open[0] << 4)
                    | (self.open[1] << 5) | (self.cnt_late8 << 8))
        if n == 'UE_DLCTRL':
            return i[IN['ue_dlctrl']] & self.rmask[n]
        if n == 'UE_DLCTRL_RAW0':
            return i[IN['raw0']]
        if n == 'UE_DLCTRL_RAW1':
            return i[IN['raw1']] & 0xFFFF
        if n == 'RXQ_LEVEL':
            return len(self.rxq)
        if n == 'RXQ_DATA':
            if self.rxq:
                return self.rxq.pop(0)
            return 0
        if n == 'RING_WPTR':
            return i[IN['ring_wptr']] & self.rmask[n]
        if n == 'FEC_JOB':
            f = i[IN['fec']]
            return self.val[n] | ((f & 1) << 30) | (((f >> 1) & 1) << 31)
        if n == 'SYNC_CFO':
            return i[IN['sync_cfo']]
        if n == 'SYNC_RSSI_E':
            e = ((self.in_hi[IN['sync_e']] & 0x3F) << 32) | i[IN['sync_e']]      # u38
            return (e >> 6) & M32                                                 # E[37:6]
        if n == 'SYNC_T':
            return i[IN['sync_t']]
        if n == 'LAT_LOOP':
            return i[IN['lat_loop']]
        if n == 'STAT_LCLK_HZ':
            return i[IN['lclk_hz']]
        if n == 'STAT_STROBE':
            return i[IN['strobe']] & self.rmask[n]
        if n in ('CNT_SOND', 'CNT_KTX_NEU'):                                # C4: Zähler an cnt_c4
            return self.cntc[(self.regs[n]['offset'] - 0x0F0) >> 2]
        c4 = i[IN['c4_st']]
        if n == 'NG_TA':                                                    # C4: [31:16] = Eingang ng_ta_ist
            return self.val[n] | ((i[IN['ng_ta_ist']] & 0xFFFF) << 16)
        if n == 'NG_PEGEL':                                                 # C4: [22:16] = Eingang ng_pegel_ist
            return self.val[n] | ((i[IN['ng_pegel_ist']] & 0x7F) << 16)
        if n == 'NG_STELL_AB':                                              # C4: [30] = Eingang stell_wirksam
            return self.val[n] | ((c4 & 1) << 30)
        if n.startswith('CNT_') and 0x15C <= self.regs[n]['offset'] <= 0x16C:   # C3: Zähler an cnt_sy
            return self.cnts[(self.regs[n]['offset'] - 0x15C) >> 2]
        if n.startswith('CNT_') and self.regs[n]['offset'] >= 0x180:       # C1: Zähler an cnt_ng
            return self.cntn[(self.regs[n]['offset'] - 0x180) >> 2]
        if n.startswith('CNT_'):
            return self.cnt[(self.regs[n]['offset'] - 0x100) >> 2]
        if n == 'NG_KTX':                                                   # C1: der Speicher liegt in der Empfangskette
            return i[IN['ktx_dtheta']]
        if n == 'NG_KTX_ST':                                                # C1: n = Eingang, clr liest 0
            return ((i[IN['ktx_n']] & 0xF) | (((c4 >> 4) & 0xF) << 4) | self.val[n]    # C4: + m, idx, idx_akt
                    | (((c4 >> 8) & 0x3F) << 22))
        if n == 'UE_TON':                                                   # C2: [29:16] = Eingang ue_ton_st
            return self.val[n] | self.st_feld(n, 'ue_ton_st', ST_UE_TON) | (((c4 >> 1) & 1) << 30)   # C4: + sond_st
        if n == 'NG_HARQ':                                                  # C2: Eingang ng_harq_st, clr liest 0
            return self.st_feld(n, 'ng_harq_st', ST_NG_HARQ)
        if n == 'SYNC_CFO_ROH':                                             # C3: Eingang sync_cfo_roh
            return i[IN['sync_cfo_roh']]
        if n == 'SYNC_ST':                                                  # C3: Eingang sync_st, Lage wie im Register
            return i[IN['sync_st']] & self.rmask[n]
        if self.regs[n]['access'] == 'wo':
            return 0
        return self.val[n]

    # ---------------------------------------------------------------- Schreiben
    def write(self, addr, data, strb=0xF, lat_hit=None):
        """lat_hit: Paritaet eines Latch-Punkts im selben Takt (oder None); liefert slverr"""
        self.sync()
        w = self.window(addr)
        if w is None or w['impl'] == 'xbus':
            if self.xb_delay == M32:
                return True
            self.n_xb_wr += 1
            self.xb_last = (addr >> 2) | (1 << 16)
            k = (addr >> 2) & 0xFF
            self.xmem[k] = self.merge(self.xmem[k], data, strb)
            return False
        off = addr - w['offset']
        if w['name'] == 'TXMEM':
            o = off & ~3
            for b in range(4):
                if (strb >> b) & 1:
                    self.txmem[o + b] = (data >> (8 * b)) & 0xFF
            return False
        if w['name'] == 'USERTAB':
            i = off >> 2
            if i < 16 and strb & 1:
                self.ut[i] = data & self.ut_wmask
            return False
        r = self.by_off.get(off & ~3)
        if r is None:
            return False
        n = r['name']
        dz = self.zeroed(data, strb)
        if n == 'IRQ_STATUS':
            self.irq &= ~dz & M32
        elif n == 'ERR_STATUS':
            self.err &= ~dz & M32
        elif n == 'TB_SET_EPOCH_HI':
            if strb & 1:
                self.epoch_hi = dz & 0xFFFF
                self.n_epoch += 1
        elif n == 'CTX_CMD':
            if strb & 1:
                self.ctx_cmd = data & 0x3F
                self.n_ctx += 1
        elif n == 'COMMIT':
            if strb & 1:
                bad = False
                for p in (0, 1):
                    if (data >> p) & 1:
                        if self.open[p] and lat_hit != p:
                            self.pending[p] = 1
                        else:
                            bad = True
                            self.cnt[11] = (self.cnt[11] + 1) & M32
                            self.clear_desc_valid(p, range(4))
                            self.clear_sw_valid(p)                          # C1; C3 Stufe 3: ohne UE_ULCTRL
                if bad:
                    self.late = 1
                    self.ev_late()
        elif n == 'ROLE':
            if not self.get('CTRL', 'tb_run'):
                self.val[n] = self.merge(self.val[n], data, strb) & self.wmask[n]
        elif n == 'NG_KTX':                                                 # C1: Puls mit Wert, kein Speicher hier
            if strb:
                self.ktx_wdata = self.merge(self.in_lo[IN['ktx_dtheta']], data, strb)
                self.n_ktx_wr += 1
        elif n == 'NG_KTX_ST':                                              # C1: clr braucht WSTRB[1]
            if (strb & 2) and (data >> 8) & 1:
                self.n_ktx_clr += 1
            if (strb & 2) and (data >> 9) & 1:                              # C4: hg_neu, alle ebenso
                self.n_hg_neu += 1
            if (strb & 2) and (data >> 10) & 1:
                self.n_alle += 1
            self.val[n] = self.merge(self.val[n], data, strb) & self.wmask[n]   # C4: idx
        elif n == 'TIMING_ADVANCE':                                         # C4: NG_TA.soll = {ta, 3'd0}, scharf löschen
            self.val[n] = self.merge(self.val[n], data, strb) & self.wmask[n]
            if strb:
                self.val['NG_TA'] = (self.get(n, 'ta') << 3) & self.wmask['NG_TA']
                self.val['NG_STELL_AB'] &= ~self.bit('NG_STELL_AB', 'scharf') & M32
                self.n_ta_alt_wr += 1
        elif n == 'NG_STELL_AB':                                            # C4: Puls ng_stell_wr bei WSTRB != 0
            self.val[n] = self.merge(self.val[n], data, strb) & self.wmask[n]
            if strb:
                self.n_stell_wr += 1
        elif n == 'NG_HARQ':                                                # C2: clr braucht das Byte seines Bits
            lsb = self.fld(n, 'clr')[0]
            if (strb >> (lsb // 8)) & 1 and (data >> lsb) & 1:
                self.n_harq_clr += 1
        elif n == 'NG_SYNC':                                                # C3: speichern; neu braucht das Byte seines Bits
            self.val[n] = self.merge(self.val[n], data, strb) & self.wmask[n]
            lsb = self.fld(n, 'neu')[0]
            if (strb >> (lsb // 8)) & 1 and (data >> lsb) & 1:
                self.n_sync_neu += 1
        elif n in self.val:
            self.val[n] = self.merge(self.val[n], data, strb) & self.wmask[n]
            if n == 'FEC_JOB' and (strb & 4) and (data >> 16) & 1:
                self.n_fec += 1
        self.sync()
        return False

    # ---------------------------------------------------------------- Eingaenge, Pulse
    def set_in(self, idx, lo, hi=0):
        old = self.in_lo[idx]
        self.in_lo[idx] = lo & M32
        self.in_hi[idx] = hi & M32
        # C3 Stufe 3: fec (IRQ FEC_DONE) und vit_qlevel (CNT_VIT_QMAX) haben keine Wirkung mehr

    def latch(self):
        c = self.in_lo[IN['lat']]
        mask, p, ucslot, last, need = c & 0x3F, (c >> 6) & 1, (c >> 7) & 1, (c >> 8) & 1, (c >> 9) & 1
        took = self.pending[p]
        dn = self.desc_name(p)
        for s in range(4):
            if (mask >> s) & 1:
                byte = (self.val[dn] >> (8 * s)) & 0xFF if took else 0
                self.lat_desc[p] = (self.lat_desc[p] & ~(0xFF << (8 * s)) & M32) | (byte << (8 * s))
                self.clear_desc_valid(p, [s])
        if mask & 0x10:
            # C1: SW_TABp, RX_DESCp mit ASSIGNp gelatcht; C3: lat_sw mit sb_l und sb_valid (28 bit); Stufe 3: ohne ASSIGNp
            self.lat_sw[p] = self.lat_sw_wert(p) if took else 0
            self.lat_rxd[p] = ((self.val['RX_DESC%d_HI' % p] << 32) | self.val['RX_DESC%d_LO' % p]) if took else RXD_KEIN
            sd = (self.val['RX_SOND'] >> (8 * p)) & 0xFF                   # C4: lat_sond<p> = {valid, nutzer}
            self.lat_sond[p] = (((sd >> 7) << 6) | (sd & 0x3F)) if took else 0
            self.clear_sw_valid(p)
        # C3 Stufe 3: lat_mask[5] (UE_ULCTRL -> lat_ulctrl) entfällt
        if took:
            self.late = 0
        elif need:
            self.late = 1
            self.cnt_late8 = min(255, self.cnt_late8 + 1)
            self.cnt[10] = (self.cnt[10] + 1) & M32
            self.ev_late()
        if last:
            self.pending[p] = 0
            self.open[p] = 0

    def pulse(self, mask):
        self.sync()
        b = lambda k: (mask >> k) & 1
        role_tx = self.get('ROLE', 'role_tx')
        if b(PU['lat_stb']):
            self.latch()
        if b(PU['sf_tick']):
            self.snap = self.in_lo[IN['tb_tx']] & M_TB
            self.irq |= self.bit('IRQ_STATUS', 'sf_tick')
            if role_tx == 0:
                p = 1 - ((self.in_lo[IN['tb_tx']] >> 16) & 1)     # Ziel: naechster Subframe
                self.open[p] = 1
                self.pending[p] = 0
        if b(PU['dlctrl']):
            self.irq |= self.bit('IRQ_STATUS', 'dlctrl')
            if role_tx == 1:
                p = (self.in_lo[IN['ue_dlctrl']] >> 24) & 1
                self.open[p] = 1
                self.pending[p] = 0
        if b(PU['ra_done']):
            self.val['UE_RA'] &= ~self.bit('UE_RA', 'send') & M32                # C3 Stufe 3: UE_RA
        if b(PU['sr_done']):                                                # C2: SR aufgenommen
            self.val['UE_TON'] &= ~self.bit('UE_TON', 'sr') & M32
        for k, name in ((PU['rach'], 'rach'), (PU['sync_gain'], 'sync_gain'), (PU['sync_loss'], 'sync_loss'),
                        (PU['smp_tick'], 'smp_tick'), (PU['trig'], 'trig')):
            if b(k):
                self.irq |= self.bit('IRQ_STATUS', name)
        errn = ['afifo_rx_ovf', 'afifo_tx_unf', 'tx_sat', 'ring_ovr', 'lclk_stopped', 'budget']
        for j in range(6):
            if b(PU['err2'] + j):
                self.ev_err(errn[j])
                if j < 2:
                    self.cnt[13] = (self.cnt[13] + 1) & M32
                if j == 2:
                    self.cnt[14] = (self.cnt[14] + 1) & M32
        for j in range(10):
            if j in (2, 3):                                                 # C3 Stufe 3: CTRL-Zähler entfallen
                continue
            if b(PU['cnt0'] + j):
                self.cnt[j] = (self.cnt[j] + 1) & M32
        for j in range(N_CNTN):                                             # C1: cnt_ng (C2: 8 Leitungen)
            if b(PU['cntn0'] + j):
                self.cntn[j] = (self.cntn[j] + 1) & M32
        for j in range(N_CNTS):                                             # C3: cnt_sy (5 Leitungen)
            if b(PU['cnt_sy0'] + j):
                self.cnts[j] = (self.cnts[j] + 1) & M32
        if b(PU['sond_done']):                                              # C4: Sondiersymbol übernommen
            self.val['UE_TON'] &= ~self.bit('UE_TON', 'sond') & M32
        if b(PU['stell_done']):                                             # C4: Stellauftrag übernommen
            self.val['NG_STELL_AB'] &= ~self.bit('NG_STELL_AB', 'scharf') & M32
        for j in range(2):                                                  # C4: cnt_c4
            if b(PU['cnt_c40'] + j):
                self.cntc[j] = (self.cntc[j] + 1) & M32
        self.sync()

    def race(self, addr, data, pidx, k, strb=0xF):
        """Schreibzugriff (WSTRB strb) und Puls; k < 0: Puls zuerst, k > 0: Schreiben zuerst, k = 0: selber Takt"""
        m = 1 << pidx
        if strb != 0xF:                                                     # C2: nur für UE_TON gegen ue_sr_done
            r = self.by_off.get(addr)
            assert r and r['name'] in ('UE_TON', 'NG_STELL_AB'), 'race mit WSTRB != 0xF nur für UE_TON (C4: NG_STELL_AB)'
        if k < 0:
            self.pulse(m)
            self.write(addr, data, strb)
        elif k > 0:
            self.write(addr, data, strb)
            self.pulse(m)
        else:
            r = self.by_off.get(addr)
            n = r['name'] if r else ''
            if n in ('IRQ_STATUS', 'ERR_STATUS'):
                self.write(addr, data)          # Hardware-Setzen hat Vorrang
                self.pulse(m)
            elif n == 'COMMIT' and pidx == PU['lat_stb']:
                p = (self.in_lo[IN['lat']] >> 6) & 1
                self.write(addr, data, lat_hit=p)   # COMMIT im Takt des Latch-Punkts ist zu spaet
                self.pulse(m)
            elif n in ('TX_DESC0', 'TX_DESC1') and pidx == PU['lat_stb']:
                self.pulse(m)                   # gelatcht wird der alte Schattenwert ...
                self.write(addr, data)
                c = self.in_lo[IN['lat']]       # ... und die PL loescht valid trotz Schreiben
                if ((c >> 6) & 1) == int(n[-1]):
                    self.clear_desc_valid(int(n[-1]), [s for s in range(4) if (c >> s) & 1])
            elif n in ('SW_TAB0', 'SW_TAB1') and pidx == PU['lat_stb']:
                self.pulse(m)                   # C1: wie TX_DESC: gelatcht wird der alte Schattenwert ...
                self.write(addr, data)
                c = self.in_lo[IN['lat']]       # ... und die PL löscht valid trotz Schreiben
                if ((c >> 6) & 1) == int(n[-1]) and (c & 0x10):
                    self.clear_sw_valid(int(n[-1]))
            elif n == 'UE_RA' and pidx == PU['ra_done']:                     # C3 Stufe 3: war UE_RACH
                self.pulse(m)                   # Software-Schreiben hat Vorrang
                self.write(addr, data)
            elif (n == 'UE_TON' and pidx == PU['sond_done']) or (n == 'NG_STELL_AB' and pidx == PU['stell_done']):
                self.pulse(m)                   # C4: wie sr_done
                self.write(addr, data, strb)
            elif n == 'UE_TON' and pidx == PU['sr_done']:
                self.pulse(m)                   # C2: erst die Löschung, dann das Schreiben - es gewinnt nur für
                self.write(addr, data, strb)    # die Bytes, die es schreibt (ohne WSTRB[0] bleibt sr gelöscht)
            else:
                raise ValueError('race k=0 nicht definiert fuer %s' % n)

    # ---------------------------------------------------------------- Ausgaenge
    def out(self, idx):
        if idx < 20:
            n = OUT_RW[idx]
            return self.val[n] if n is not None else 0                      # C3 Stufe 3: None = entfallen
        if idx == 39:
            return self.val['NG_CFG']
        if idx == 20:
            return self.val['TB_SET_EPOCH_LO']
        if idx == 21:
            return ((self.n_epoch & 0xFFFF) << 16) | self.epoch_hi
        if idx in (22, 23, 24, 25, 26, 27):                                 # C3 Stufe 3: ctx_cmd, fec_start, lat_assign entfallen
            return 0
        if idx in (28, 29):
            return self.lat_desc[idx - 28]
        if idx == 30:                                                       # C3 Stufe 3: lat_ulctrl entfällt
            return 0
        if idx == 31:
            return self.pending[0] | (self.pending[1] << 1) | (self.open[0] << 2) | (self.open[1] << 3)
        if idx == 32:
            self.sync()
            return 1 if (self.irq & self.val['IRQ_ENABLE']) else 0
        if idx in (33, 34):                                                 # C3 Stufe 3: USERTAB entfällt
            return 0
        if idx == 35:
            return ((self.n_xb_wr & 0xFFFF) << 16) | (self.n_xb_rd & 0xFFFF)
        if idx == 36:
            return self.n_drop
        if idx == 37:
            return self.xb_last
        if idx == 38:
            return len(self.rxq)
        if idx == 40:                                                       # C1
            return self.val['NG_UE_ID']
        if idx in (41, 42):
            return self.lat_sw[idx - 41]
        if idx in (43, 45):
            return self.lat_rxd[(idx - 43) // 2] & M32
        if idx in (44, 46):
            return self.lat_rxd[(idx - 44) // 2] >> 32
        if idx == 47:
            return self.ktx_wdata
        if idx == 48:
            return ((self.n_ktx_wr & 0xFFFF) << 16) | (self.n_ktx_clr & 0xFFFF)
        if idx == 49:                                                       # C2: ue_ton = {srton, qart, sr_t1, sr}
            g = lambda f: self.get('UE_TON', f)
            return (g('sond') << 10) | (g('srton') << 4) | (g('qart') << 2) | (g('sr_t1') << 1) | g('sr')   # C4: + sond
        if idx == 50:                                                       # C2: ng_ton = {xm, xn, c16}
            return (self.get('NG_TON', 'xm') << 16) | (self.get('NG_TON', 'xn') << 8) | self.get('NG_TON', 'c16')
        if idx == 51:
            return self.n_harq_clr & 0xFFFF
        if idx == 52:                                                       # C3: ng_sync = {ra_vorw, fenster, halt}
            g = lambda f: self.get('NG_SYNC', f)
            return (g('ra_vorw') << 11) | (g('fenster') << 5) | g('halt')
        if idx == 53:
            return self.n_sync_neu & 0xFFFF
        if idx == 54:                                                       # C4
            return self.val['NG_KTX_CFG'] & 0xFFF
        if idx in (55, 56):
            return self.val['NG_MITTEL_%s' % ('LO' if idx == 55 else 'HI')]
        if idx in (57, 58):
            return self.lat_sond[idx - 57]
        if idx == 59:
            return self.get('NG_TA', 'soll')
        if idx == 60:
            return self.get('NG_PEGEL', 'soll')
        if idx == 61:                                                       # ng_stell_ab = {scharf, frame, sf}
            g = lambda f: self.get('NG_STELL_AB', f)
            return (g('scharf') << 19) | (g('frame') << 3) | g('sf')
        if idx == 62:
            return ((self.n_stell_wr & 0xFFFF) << 16) | (self.n_ta_alt_wr & 0xFFFF)
        if idx == 63:
            return self.get('NG_KTX_ST', 'idx')
        if idx == 64:
            return ((self.n_hg_neu & 0xFFFF) << 16) | (self.n_alle & 0xFFFF)
        raise ValueError(idx)

    def txb(self, par, slot, idx):
        return self.txmem[par * self.y['txmem']['parity_stride'] + slot * self.y['txmem']['slot_stride'] + idx]

    # ---------------------------------------------------------------- RXQ (ARCH §8.3)
    def pkt_words(self, h, payload):
        q = self.y['rxq']

        def pack(layout, vals):
            wv = 0
            for f in layout:
                v = vals[f['name']]
                assert 0 <= v < (1 << f['width']), (f['name'], v)
                wv |= v << f['lsb']
            return wv
        n = len(payload)
        w0 = pack(q['w0'], dict(magic=q['magic'], type=h['type'], userid=h['userid'], mcs=h['mcs'],
                                crc_ok=h['crc_ok'], len=n))
        w1 = pack(q['w1'], dict(frame=h['frame'], sf=h['sf'], slot=h['slot'], kind=h['kind'],
                                parity=h['parity'], flags=h['flags']))
        w2 = h['cfo'] & M32
        w3 = pack(q['w3'], dict(timing=h['timing'] & 0xFFFF, rssi_e_hi=(h['e38'] >> 22) & 0xFFFF))
        words = [w0, w1, w2, w3]
        for i in range(0, n, 4):
            chunk = payload[i:i + 4]
            words.append(sum(b << (8 * j) for j, b in enumerate(chunk)))
        return words

    def rxq_push(self, words):
        """True = angenommen"""
        free = self.rxq_depth - len(self.rxq)
        if len(words) <= free - self.rxq_rsv:
            self.rxq.extend(words)
            self.episode = False
            ok = True
        else:
            self.n_drop += 1
            self.cnt[12] = (self.cnt[12] + 1) & M32
            self.ev_err('rxq_ovf')
            if not self.episode:
                self.episode = True
                self.rxq.extend([0xA5F00000, 0, words[0], self.n_drop])
            ok = False
        self.sync()
        return ok


class Prog:
    def __init__(self, m):
        self.m = m
        self.ops = []
        self.exp = []
        self.pkt = []
        self.sections = []

    def section(self, crit, name):
        if self.sections:
            self.sections[-1][3] = len(self.exp) - self.sections[-1][2]
        self.sections.append([crit, name, len(self.exp), 0])

    def op(self, code, a=0, d=0, x=0):
        assert 0 <= a < (1 << 24) and 0 <= d <= M32 and 0 <= x <= M32
        self.ops.append((code << 88) | (a << 64) | (d << 32) | x)

    def wr(self, addr, data, strb=0xF, mode=0, gap=0):
        err = self.m.write(addr, data & M32, strb)
        self.op(0x01, addr, data & M32, strb | (mode << 4) | (gap << 8) | (int(err) << 16))

    def rd(self, addr):
        v, err = self.m.read(addr)
        self.op(0x02, addr, 0, int(err) << 16)
        self.exp.append(v)
        return v

    def set(self, idx, lo, hi=0):
        self.m.set_in(idx, lo, hi)
        self.op(0x03, idx, lo & M32, hi & M32)

    def pulse(self, mask):
        assert 0 <= mask < (1 << N_PULS)
        self.m.pulse(mask)
        self.op(0x04, 0, mask & M32, mask >> 32)                            # C2: Leitungen 33, 32 in x[1:0]; C3: 38 … 32 in x[6:0]; C4: 42 … 32 in x[10:0]

    def wait(self, n):
        self.op(0x05, 0, n)

    def log(self, idx):
        self.op(0x06, idx)
        self.exp.append(self.m.out(idx))

    def race(self, addr, data, pidx, k, strb=0xF):
        assert 0 <= pidx < N_PULS and 0 < strb <= 0xF
        self.m.race(addr, data & M32, pidx, k, strb)
        self.op(0x07, addr, data & M32, pidx | ((k & 0xFF) << 8) | (strb << 20))     # C2: WSTRB in x[23:20]

    def cal(self, addr, data, pidx):
        self.m.write(addr, data)
        self.m.pulse(1 << pidx)
        self.op(0x08, addr, data, pidx)

    def txb(self, par, slot, idx):
        self.op(0x09, (par << 11) | (slot << 9) | idx)
        self.exp.append(self.m.txb(par, slot, idx))

    def _pkt(self, h, payload):
        p = len(self.pkt)
        reg = (h['e38'] >> 6) & M32        # Registerwert SYNC_RSSI_E; die TB gibt [31:16] an den Packer
        self.pkt += [h['type'], h['userid'], h['mcs'], h['crc_ok'], len(payload), h['frame'], h['sf'],
                     h['slot'], h['kind'], h['parity'], h['flags'], h['cfo'] & M32, h['timing'] & 0xFFFF, reg]
        self.pkt += list(payload)
        return p, self.m.pkt_words(h, payload)

    def send(self, h, payload):
        p, words = self._pkt(h, payload)
        self.op(0x0A, p)
        return self.m.rxq_push(words), words

    def send_rd(self, h, payload, nrd, addr):
        """Paket senden und gleichzeitig nrd Worte lesen (die schon in der RXQ stehen)"""
        assert len(self.m.rxq) >= nrd
        p, words = self._pkt(h, payload)
        self.op(0x0E, p, nrd, addr)
        for _ in range(nrd):
            self.exp.append(self.m.read(addr)[0])
        return self.m.rxq_push(words), words

    def xbcfg(self, delay):
        self.m.xb_delay = delay
        self.op(0x0B, 0, delay)

    def rdwr(self, waddr, data, raddr, strb=0xF, mode=0, gap=0):
        v, _ = self.m.read(raddr)
        self.m.write(waddr, data & M32, strb)
        self.op(0x0D, waddr, data & M32, strb | (mode << 4) | (gap << 8) | (raddr << 14))
        self.exp.append(v)

    def end(self):
        self.op(0xFF)
        self.sections[-1][3] = len(self.exp) - self.sections[-1][2]


def build(y, vecdir, features=None):
    rnd = random.Random(0x4150_3331)
    m = Model(y, features)
    P = Prog(m)
    R = {r['name']: r['offset'] for r in y['registers']}
    W = {w['name']: w['offset'] for w in y['windows']}
    # C3 Stufe 3 (c3_naht.md §9): die entfallenen Register und Fenster bleiben im Prüfprogramm unter ihren festen Adressen -
    # das Modell kennt sie nicht mehr (Lesen 0, Schreiben ohne Wirkung; Fenster wie jede Lücke auf dem Fensterbus)
    for n_, o_ in ENTFALLEN_REG.items():
        R.setdefault(n_, o_)
    for n_, o_ in ENTFALLEN_WIN.items():
        W.setdefault(n_, o_)
    reg_end = max(r['offset'] for r in y['registers']) + 4      # C1: 0x1F0; C2: 0x1F8 (NG_HARQ 0x1F4 ist das letzte Register)
    assert reg_end == 0x1F8 and R['NG_CFG'] == 0x150 and R['NG_KTX_ST'] == 0x1EC and R['NG_HARQ'] == 0x1F4
    reg_offsets = list(range(0, reg_end, 4))

    def read_all(holes=False):
        for off in reg_offsets:
            P.rd(off)
        if holes:
            for off in (reg_end, reg_end + 4, 0x1FC, 0x200, 0x7FC, 0xFFC):
                P.rd(off)

    def log_all():
        for i in range(N_OUT):
            P.log(i)

    # ====================================================================== K1 Reset-Werte
    P.section('K1', 'reset_register')
    read_all(holes=True)
    for i in range(16):
        P.rd(W['USERTAB'] + 4 * i)
    P.section('K1', 'reset_ausgaenge')
    log_all()
    # Abgleich Modell-Reset gegen YAML-Reset (YAML ist die Quelle der Soll-Werte)
    for r in y['registers']:
        assert P.exp[r['offset'] >> 2] == (features if (features is not None and r['name'] == 'FEATURES') else r['reset']), r['name']
    # NG: Festwerte der neuen Karte (Auftrag: jedes Feld geprüft) - die YAML-Datei muss sie so führen
    assert m.regs['VERSION']['reset'] == 0x00060000 and m.regs['NG_CFG']['reset'] == 0     # C1: war 0x00020000; C2: war 0x00030000; C3: war 0x00040000; C4: war 0x00050000
    assert 'UE_ID' not in m.regs and m.wmask['UE_RA'] == 0x1007F       # C3 Stufe 3: UE_ID entfällt, UE_RA [16], [6:0]
    assert m.wmask['TX_DESC0'] == 0xFEFEFEFE and m.wmask['TX_DESC1'] == 0xFEFEFEFE
    for s in range(4):
        assert m.fld('TX_DESC0', 'valid%d' % s) == (8 * s + 7, 1) and m.fld('TX_DESC0', 'stufe%d' % s) == (8 * s + 3, 4)
        assert m.fld('TX_DESC1', 'rv%d' % s) == (8 * s + 1, 2)
    assert m.wmask['NG_CFG'] == 0x37F and m.fld('NG_CFG', 'bc_stufe') == (0, 4)             # C1: war 0x30F
    assert m.fld('NG_CFG', 'win_en') == (8, 1) and m.fld('NG_CFG', 'txlp_en') == (9, 1)
    assert m.fld('FEATURES', 'ng') == (5, 1) and m.fld('FEATURES', 'trace') == (6, 1)
    # C1: Festwerte der neuen Register (c1_naht.md §2, §7.3, §7.4)
    assert m.fld('NG_CFG', 'sw_en') == (4, 1) and m.fld('NG_CFG', 'harq_en') == (5, 1) and m.fld('NG_CFG', 'ton_en') == (6, 1)
    assert m.fld('FEATURES', 'sw') == (7, 1)
    assert m.wmask['NG_UE_ID'] == 0x1F7FFFF and m.fld('NG_UE_ID', 'associated') == (16, 1) and m.fld('NG_UE_ID', 'bc') == (17, 1)   # C3: war 0x3FFFF
    for pp in (0, 1):
        assert m.wmask['SW_TAB%d' % pp] == 0xFF7F1FFF and m.fld('SW_TAB%d' % pp, 'ring_l') == (16, 7)     # C3: war 0x007F0FFF
        for kk in range(3):
            assert m.fld('SW_TAB%d' % pp, 'kand%d' % kk) == (4 * kk, 3) and m.fld('SW_TAB%d' % pp, 'valid%d' % kk) == (4 * kk + 3, 1)
        for hl, s0 in (('LO', 0), ('HI', 2)):
            n_ = 'RX_DESC%d_%s' % (pp, hl)
            assert m.wmask[n_] == M32 and m.regs[n_]['reset'] == 0xF000F000 and R[n_] == 0x1A0 + 8 * pp + 2 * s0
            for j in (0, 1):
                assert m.fld(n_, 'nutzer%d' % (s0 + j)) == (16 * j, 6) and m.fld(n_, 'platz%d' % (s0 + j)) == (16 * j + 6, 3)
                assert m.fld(n_, 'neu%d' % (s0 + j)) == (16 * j + 9, 1) and m.fld(n_, 'rv%d' % (s0 + j)) == (16 * j + 10, 2)
                assert m.fld(n_, 'stufe%d' % (s0 + j)) == (16 * j + 12, 4)
    assert m.wmask['NG_KTX'] == M32 and m.wmask['NG_KTX_ST'] == 0x3F0000 and m.fld('NG_KTX_ST', 'n') == (0, 4)
    assert m.fld('NG_KTX_ST', 'clr') == (8, 1)
    assert [R[n_] for n_ in ('CNT_SW_TREFFER', 'CNT_SW_LEER', 'CNT_VERLOREN_FENSTER', 'CNT_VERLOREN_STAU',
                             'CNT_VERLOREN_AUFTRAG', 'CNT_VERLOREN_DEKODER')] == list(range(0x180, 0x198, 4))
    assert 'usertab' not in y and 'USERTAB' not in m.win               # C3 Stufe 3: USERTAB entfällt
    # C2: Festwerte der neuen Register (c2_naht.md §6)
    assert m.fld('FEATURES', 'ton_harq') == (8, 1)
    assert [R[n_] for n_ in ('CNT_TON', 'CNT_HARQ_KOMB')] == [0x198, 0x19C]
    assert R['UE_TON'] == 0x1E0 and m.wmask['UE_TON'] == 0x3F37 and m.regs['UE_TON']['reset'] == 0
    assert [m.fld('UE_TON', f_) for f_ in ('sr', 'sr_t1', 'qart', 'srton')] == [(0, 1), (1, 1), (4, 2), (8, 6)]
    assert [m.fld('UE_TON', f_) for f_ in ('t2_q', 't2_sr', 't1_q', 't1_sr')] == [(16, 8), (24, 1), (25, 4), (29, 1)]
    assert R['NG_TON'] == 0x1F0 and m.wmask['NG_TON'] == 0xFFFFFF and m.regs['NG_TON']['reset'] == 0x003C2480
    assert [m.fld('NG_TON', f_) for f_ in ('c16', 'xn', 'xm')] == [(0, 8), (8, 8), (16, 8)]
    assert m.wmask['NG_HARQ'] == 0 and m.fld('NG_HARQ', 'clr') == (31, 1)
    assert [m.fld('NG_HARQ', f_) for f_ in ('ndi', 'bekannt', 'gilt')] == [(0, 8), (8, 8), (16, 8)]
    # C3: Festwerte der neuen Register (c3_naht.md §9, §15 Nr. 5) - die YAML-Datei muss sie so führen
    assert m.fld('FEATURES', 'c3') == (10, 1)
    assert R['SYNC_CFO_ROH'] == 0x148 and m.regs['SYNC_CFO_ROH']['access'] == 'ro' and m.rmask['SYNC_CFO_ROH'] == M32
    assert R['NG_SYNC'] == 0x154 and m.regs['NG_SYNC']['reset'] == 0x00010410 and m.wmask['NG_SYNC'] == 0x00013F1F
    assert [m.fld('NG_SYNC', f_) for f_ in ('halt', 'fenster', 'ra_vorw', 'neu')] == [(0, 5), (8, 6), (16, 1), (31, 1)]
    assert [f_.get('access') for f_ in m.regs['NG_SYNC']['fields']] == [None, None, None, 'wp']
    assert R['SYNC_ST'] == 0x158 and m.regs['SYNC_ST']['access'] == 'ro' and m.rmask['SYNC_ST'] == 0x07FFFFFF
    assert [m.fld('SYNC_ST', f_) for f_ in ('frei', 'zustand', 'dt', 'dt_abgel', 'letzte')] == \
        [(0, 5), (5, 3), (8, 8), (16, 8), (24, 3)]
    assert [R[n_] for n_ in ('CNT_SYNC_FREI', 'CNT_SYNC_ABGEL', 'CNT_SYNC_VERLUST', 'CNT_SYNC_DET',
                             'CNT_SYNC_S1FEHL')] == list(range(0x15C, 0x170, 4))
    for pp in (0, 1):
        assert m.fld('SW_TAB%d' % pp, 'sb_valid') == (12, 1) and m.fld('SW_TAB%d' % pp, 'sb_l') == (24, 8)
    assert m.fld('NG_UE_ID', 'sb_lesen') == (18, 1)
    # C4: Festwerte der neuen Register und Felder (c4_naht.md §6, §7 Nr. 4) - die YAML-Datei muss sie so führen
    assert m.fld('FEATURES', 'stell') == (9, 1) and 0x178 not in m.by_off
    assert [R[n_] for n_ in ('CNT_SOND', 'CNT_KTX_NEU', 'NG_KTX_CFG', 'NG_TA', 'NG_PEGEL', 'NG_STELL_AB', 'NG_MITTEL_LO',
                             'NG_MITTEL_HI', 'RX_SOND')] == [0x0F0, 0x0F4, 0x14C, 0x170, 0x174, 0x17C, 0x1B8, 0x1BC, 0x1C0]
    assert m.regs['NG_KTX_CFG']['reset'] == 0x20 and m.wmask['NG_KTX_CFG'] == 0xF37
    assert m.wmask['NG_TA'] == 0xFFFF and m.fld('NG_TA', 'ist') == (16, 16)
    assert m.wmask['NG_PEGEL'] == 0x7F and m.fld('NG_PEGEL', 'ist') == (16, 7)
    assert m.wmask['NG_STELL_AB'] == 0x8007FFFF and m.fld('NG_STELL_AB', 'frame') == (3, 16) and m.fld('NG_STELL_AB', 'wirksam') == (30, 1)
    assert m.wmask['RX_SOND'] == 0xBFBF and m.fld('RX_SOND', 'valid1') == (15, 1)
    assert m.fld('UE_TON', 'sond') == (2, 1) and m.fld('UE_TON', 'sond_st') == (30, 1)
    assert m.fld('NG_UE_ID', 'gruppe') == (20, 4) and m.fld('NG_UE_ID', 'g_gilt') == (24, 1)
    assert [m.fld('NG_KTX_ST', f_) for f_ in ('m', 'hg_neu', 'alle', 'idx', 'idx_akt')] == [(4, 4), (9, 1), (10, 1), (16, 6), (22, 6)]
    if features is not None:
        # Kurzprogramm (Z3): FEATURES liest den Parameter; Schreibversuche auf die RO-Kennregister ändern nichts
        P.section('Z3', 'features_parameter')
        for n in ('ID', 'VERSION', 'FEATURES'):
            for pat in (M32, 0, 0xA5A5A5A5):
                P.wr(R[n], pat)
                P.rd(R[n])
        read_all(holes=True)
        P.end()
        return P, [], dict(n_rt=0, n_dump=0, ovf_acc=0, ovf_drop=0, ovf_marks=0, n_regs=len(y['registers']), n_e=0)

    # ====================================================================== K2 Zugriffsarten
    P.section('K2', 'ro_eingaenge')
    for rep in range(3):
        for name, idx in IN.items():
            if name in ('lat', 'bfm_delay'):
                continue
            if rep == 0:
                P.set(idx, M32, M32)
            elif rep == 1:
                P.set(idx, rnd.getrandbits(32), rnd.getrandbits(32))
            else:
                P.set(idx, 0, 0)
        read_all()
        for i in range(16):
            P.rd(W['USERTAB'] + 4 * i)
    P.wr(R['IRQ_STATUS'], M32)          # fec_done-Flanke aus dem Eingangsmuster

    P.section('K2', 'schreiben_lesen_je_register')
    for r in y['registers']:
        off = r['offset']
        for pat in (M32, 0, 0xA5A5A5A5, 0x5A5A5A5A):
            P.wr(off, pat)
            P.rd(off)
            if pat in (M32, 0):
                read_all()              # Nebenwirkungen auf andere Register
        P.wr(off, 0)
        for b in range(4):
            P.wr(off, M32, strb=1 << b)
            P.rd(off)
        P.wr(off, 0, strb=0)
        P.rd(off)
    read_all(holes=True)
    for off in (reg_end, 0x1FC, 0xFFC):   # nicht belegte Adressen: Schreiben wirkungslos
        P.wr(off, M32)
    read_all(holes=True)

    P.section('K2', 'role_sperre')
    P.wr(R['CTRL'], 0)
    P.wr(R['ROLE'], 3)
    P.rd(R['ROLE'])
    P.wr(R['CTRL'], m.bit('CTRL', 'tb_run'))
    P.wr(R['ROLE'], 0)
    P.rd(R['ROLE'])
    P.wr(R['ROLE'], 1)
    P.rd(R['ROLE'])
    P.log(1)
    P.wr(R['CTRL'], 0)
    P.wr(R['ROLE'], 0)
    P.rd(R['ROLE'])

    P.section('K2', 'ausgaenge')
    for rep in range(3):
        for n in OUT_RW + ['NG_CFG', 'UE_TON', 'NG_TON', 'NG_SYNC',     # NG: ng_cfg (39); C2: ue_ton (49), ng_ton (50); C3: ng_sync (52)
                           'NG_KTX_CFG', 'NG_MITTEL_LO', 'NG_MITTEL_HI', 'NG_TA', 'NG_PEGEL', 'NG_STELL_AB', 'NG_KTX_ST']:   # C4
            if n == 'ROLE' or n is None:                                # C3 Stufe 3: None = entfallen
                continue
            P.wr(R[n], rnd.getrandbits(32))
        P.wr(R['CTRL'], m.val['CTRL'] & ~m.bit('CTRL', 'tb_run'))
        P.wr(R['ROLE'], rnd.getrandbits(2))
        log_all()
        read_all()

    # NG: jedes Feld der neuen Register einzeln an den Ausgängen (ue_id[11:8], ng_cfg) und im Rücklesen
    P.section('K2', 'ng_felder_einzeln')
    for v in (0x00F, 0x100, 0x200, 0x302, 0x30F, 0xFFFFFCF0, 0x010, 0x020, 0x040, 0x312, 0x37F, 0xFFFFFC80, 0):    # C1: + Bit 4 … 6
        P.wr(R['NG_CFG'], v)
        P.rd(R['NG_CFG'])
        P.log(39)
    for v in (0x100, 0x200, 0x400, 0x800, 0xF00, 0xE12, 0xFFFFF0E0, 0):
        P.wr(R['UE_ID'], v)
        P.rd(R['UE_ID'])
        P.log(14)
    for p in (0, 1):
        for s in range(4):
            for byte in (0x80, 0x78, 0x06, 0x01, 0xFF):         # valid, stufe, rv, Bit 0 (liest 0), alles
                P.wr(R['TX_DESC%d' % p], byte << (8 * s))
                P.rd(R['TX_DESC%d' % p])
        P.wr(R['TX_DESC%d' % p], 0)

    # C1: neue Register einzeln (c1_naht.md §2): Schreib-/Lesemasken, Ausgang ng_ue_id, NG_KTX-Schreiben und -Löschen als
    # Pulse, Zählerpulse cnt_ng
    P.section('K2', 'c1_register')
    for v in (0xFFFF, 0x10000, 0x20000, 0x3FFFF, 0xFFFC0000, 0x1234, 0):
        P.wr(R['NG_UE_ID'], v)
        P.rd(R['NG_UE_ID'])
        P.log(40)
    P.wr(R['NG_UE_ID'], M32, strb=0x4)
    P.rd(R['NG_UE_ID'])
    P.log(40)
    P.wr(R['NG_UE_ID'], 0)
    for p in (0, 1):
        for hl in ('LO', 'HI'):
            a = R['RX_DESC%d_%s' % (p, hl)]
            for v in (0xF000F000, 0x003F0000, 0x000001C0, 0x02000000, 0x00000C00, 0x0000F000, rnd.getrandbits(32), 0):
                P.wr(a, v)
                P.rd(a)
        for v in (0x7, 0x8, 0x70, 0x80, 0x700, 0x800, 0x00480000, 0x007F0000, 0xFF80F000, 0x00480BA9, 0):
            P.wr(R['SW_TAB%d' % p], v)
            P.rd(R['SW_TAB%d' % p])
    for rep, strb in enumerate((0xF, 0x1, 0x6, 0x8, 0xF)):          # NG_KTX: lesen = Eingang, schreiben = Puls mit Wert
        P.set(IN['ktx_dtheta'], rnd.getrandbits(32))
        P.set(IN['ktx_n'], rnd.getrandbits(32))
        P.rd(R['NG_KTX'])
        P.rd(R['NG_KTX_ST'])
        P.wr(R['NG_KTX'], rnd.getrandbits(32), strb=strb)
        P.log(47)
        P.log(48)
        P.rd(R['NG_KTX'])
    P.wr(R['NG_KTX'], 0x55AA55AA, strb=0)                           # ohne Byte: kein Puls, Wert bleibt
    P.log(47)
    P.log(48)
    for v, strb in ((0x100, 0xF), (0x100, 0x2), (0x100, 0xD), (0xFFFFFEFF, 0xF), (0x1FF, 0x3), (0, 0xF), (0x100, 0xF)):
        P.wr(R['NG_KTX_ST'], v, strb=strb)                          # clr nur mit Bit 8 und WSTRB[1]
        P.log(48)
        P.rd(R['NG_KTX_ST'])
    P.log(47)
    P.set(IN['ktx_n'], 0)
    P.set(IN['ktx_dtheta'], 0)
    for j in range(N_CNTN):                                         # Zähler 0x180 … 0x19C: je Leitung, gemischt, alle
        P.pulse(1 << (PU['cntn0'] + j))                             # (C2: 8 Leitungen, 0x198/0x19C an cnt_ng[6]/[7])
        for off in range(0x180, 0x1A0, 4):
            P.rd(off)
    for rep in range(5):
        P.pulse(rnd.getrandbits(N_CNTN) << PU['cntn0'])
    P.pulse(0xFF << PU['cntn0'])
    P.pulse((0xFF << PU['cntn0']) | (0x3FF << PU['cnt0']))          # beide Zählergruppen im selben Takt
    for off in range(0x180, 0x1A0, 4):
        P.rd(off)
    for off in (0x180, 0x194, 0x198, 0x19C):                        # RO: Schreiben wirkungslos
        P.wr(off, M32)
        P.rd(off)

    # C2: neue Register einzeln (c2_naht.md §6): UE_TON (Schreibmaske, Ausgang ue_ton, Nur-lesen-Felder aus ue_ton_st,
    # Löschung von sr durch ue_sr_done), NG_TON (Reset, Maske, Ausgang ng_ton), NG_HARQ (Eingang ng_harq_st, clr als Puls
    # nur mit WSTRB[3]), Rechenbeispiele der Naht §11 Nr. 2, 4, 5, 8
    P.section('K2', 'c2_register')
    for v in (0x1, 0x2, 0x10, 0x20, 0x30, 0x100, 0x2000, 0x3F00, 0xFFFFC0CC, 0x0000_1603, 0x0000_1613, 0x0000_2B22, M32, 0):
        P.wr(R['UE_TON'], v)
        P.rd(R['UE_TON'])
        P.log(49)
    for strb in (0x1, 0x2, 0x4, 0x8, 0x3, 0xC):                     # Teilschreiben: nur die Bytes mit WSTRB
        P.wr(R['UE_TON'], M32, strb=strb)
        P.rd(R['UE_TON'])
        P.log(49)
        P.wr(R['UE_TON'], 0)
    for v in (0x3FFF, 0x0151, 0x00FF, 0x0100, 0x1E00, 0x2000, rnd.getrandbits(32), M32, 0):    # 0x151: Naht §11 Nr. 4
        P.set(IN['ue_ton_st'], v)
        P.wr(R['UE_TON'], 0x1603)
        P.rd(R['UE_TON'])
        P.log(49)
    P.set(IN['ue_ton_st'], 0)
    for v in (0x1603, 0x1613, 0x1601, 0x0001):                      # ue_sr_done löscht nur sr, auch zweimal
        P.wr(R['UE_TON'], v)
        P.log(49)
        P.pulse(1 << PU['sr_done'])
        P.rd(R['UE_TON'])
        P.log(49)
        P.pulse(1 << PU['sr_done'])
        P.rd(R['UE_TON'])
    P.pulse((1 << PU['sr_done']) | (1 << PU['ra_done']) | (0xFF << PU['cntn0']))   # Leitung 33 zusammen mit anderen
    P.rd(R['UE_TON'])
    P.wr(R['UE_TON'], 0)
    for v in (0x80, 0x2400, 0x3C0000, 0xFF000000, M32, 0x00FFFFFF, 0x003C2480, rnd.getrandbits(32), 0, 0x003C2480):
        P.wr(R['NG_TON'], v)
        P.rd(R['NG_TON'])
        P.log(50)
    for strb in (0x1, 0x2, 0x4, 0x8):
        P.wr(R['NG_TON'], 0, strb=strb)
        P.rd(R['NG_TON'])
        P.log(50)
        P.wr(R['NG_TON'], 0x003C2480)
    for v in (0xFFFFFF, 0x1C1C08, 0xFF0000, 0x00FF00, 0x0000FF, rnd.getrandbits(32), M32, 0):    # 0x1C1C08: Naht §11 Nr. 2
        P.set(IN['ng_harq_st'], v)
        P.rd(R['NG_HARQ'])
    P.set(IN['ng_harq_st'], 0x1C1C08)
    for v, strb in ((0x80000000, 0xF), (0x80000000, 0x8), (0x80000000, 0x7), (0x7FFFFFFF, 0xF), (M32, 0xF),
                    (0x40000000, 0x8), (0x80000000, 0x0), (M32, 0xC), (0x80000000, 0xF)):
        P.wr(R['NG_HARQ'], v, strb=strb)                            # clr nur mit Bit 31 und WSTRB[3]
        P.log(51)
        P.rd(R['NG_HARQ'])
    P.set(IN['ng_harq_st'], 0)
    P.rd(R['NG_HARQ'])
    P.wr(R['NG_CFG'], 0x372)                                        # Naht §11 Nr. 8: hnap_ng mit HARQ und Tönen
    P.rd(R['NG_CFG'])
    P.log(39)
    P.wr(R['NG_CFG'], 0)
    for j in (6, 7):                                                # die zwei neuen Zähler einzeln
        for rep in range(3):
            P.pulse(1 << (PU['cntn0'] + j))
        P.rd(0x198)
        P.rd(0x19C)

    # C3: neue Register einzeln (c3_naht.md §9): NG_SYNC (Reset, Speichermaske, Ausgang ng_sync, neu als Puls nur mit
    # WSTRB[3]), SYNC_ST und SYNC_CFO_ROH (Eingänge; SYNC_CFO liest weiter seinen eigenen Eingang), fünf Zähler an cnt_sy,
    # SW_TABp.sb_valid/sb_l, NG_UE_ID.sb_lesen, Register 0x084 der Anfrage; Rechenbeispiele der Naht §15 Nr. 5 und 7
    P.section('K2', 'c3_register')
    P.rd(R['NG_SYNC'])                                              # Reset 0x0001_0410: halt 16, fenster 4, ra_vorw 1
    P.log(52)
    P.log(53)
    for v, strb in ((0x1F, 0xF), (0x3F00, 0xF), (0x10000, 0xF), (0x00000400, 0xF), (0x00013F00, 0x2), (M32, 0x1),
                    (0x80000000, 0x8), (0x80000000, 0x7), (0x7FFFFFFF, 0xF), (M32, 0xF), (0x40000000, 0x8),
                    (0x80000000, 0x0), (M32, 0xC), (0x80010410, 0xF), (0x00010410, 0xF)):
        P.wr(R['NG_SYNC'], v, strb=strb)                            # gespeichert 0x0001_3F1F; neu nur mit Bit 31 und WSTRB[3]
        P.rd(R['NG_SYNC'])
        P.log(52)
        P.log(53)
    assert m.out(52) == (1 << 11) | (4 << 5) | 16 and m.read_reg('NG_SYNC') == 0x00010410
    # SYNC_ST: Naht §15 Nr. 7 (angenommen dt +1 im Zustand 2; verworfen dt_abgel 39, frei 1; BS rach_timing 161 auf
    # +127 gesättigt im Zustand 4), dt −3, alle Bits
    for v in (0x01000140, 0x02270141, 0x007F0080, 0x0400FD60, 0x07FFFFFF, M32, rnd.getrandbits(32), 0):
        P.set(IN['sync_st'], v)
        P.rd(R['SYNC_ST'])
    P.wr(R['SYNC_ST'], M32)                                         # RO: Schreiben wirkungslos
    P.rd(R['SYNC_ST'])
    for v in (0x80000000, 0x7FFFFFFF, 0xFFFFFF00, 0x0000ABCD, rnd.getrandbits(32), 0):
        P.set(IN['sync_cfo_roh'], v)
        P.rd(R['SYNC_CFO_ROH'])
        P.rd(R['SYNC_CFO'])                                         # bleibt beim Eingang sync_cfo (hier 0)
    P.wr(R['SYNC_CFO_ROH'], M32)
    P.rd(R['SYNC_CFO_ROH'])
    for j in range(N_CNTS):                                         # Zähler 0x15C … 0x16C: je Leitung, gemischt, alle
        P.pulse(1 << (PU['cnt_sy0'] + j))
        for off in range(0x15C, 0x170, 4):
            P.rd(off)
    for rep in range(5):
        P.pulse(rnd.getrandbits(N_CNTS) << PU['cnt_sy0'])
    P.pulse(0x1F << PU['cnt_sy0'])
    P.pulse((0x1F << PU['cnt_sy0']) | (0xFF << PU['cntn0']) | (0x3FF << PU['cnt0']))   # drei Zählergruppen im selben Takt
    for off in range(0x15C, 0x170, 4):
        P.rd(off)
    for off in range(0x15C, 0x180, 4):                              # RO, dahinter frei bis 0x17C (liest 0)
        P.wr(off, M32)
        P.rd(off)
    for p in (0, 1):                                                # SW_TABp: Naht §15 Nr. 5 mit und ohne Systemblock
        for v in (0x1000, 0xFF000000, 0x01000000, 0x80000000, 0xC06C100C, 0x006C000C, M32, 0x0000E000, 0x00800000, 0):
            P.wr(R['SW_TAB%d' % p], v)
            P.rd(R['SW_TAB%d' % p])
        for strb in (0x2, 0x8):
            P.wr(R['SW_TAB%d' % p], M32, strb=strb)
            P.rd(R['SW_TAB%d' % p])
        P.wr(R['SW_TAB%d' % p], 0)
    for v in (0x40000, 0x00051234, 0x7FFFF, 0xFFF80000, M32, 0):   # NG_UE_ID: 0x0005_1234 = ek 0x1234, associated, sb_lesen
        P.wr(R['NG_UE_ID'], v)
        P.rd(R['NG_UE_ID'])
        P.log(40)
    P.wr(R['NG_UE_ID'], M32, strb=0x4)
    P.rd(R['NG_UE_ID'])
    P.log(40)
    P.wr(R['NG_UE_ID'], 0)
    P.wr(R['UE_RACH'], 0x00010066)                                  # Anfrage: send, Ringlänge 102 in den Bits 6 … 0
    P.rd(R['UE_RACH'])
    P.log(15)
    P.pulse(1 << PU['ra_done'])
    P.rd(R['UE_RACH'])
    P.log(15)
    P.wr(R['UE_RACH'], 0)

    # C4: neue Register einzeln (c4_naht.md §6, §7 Nr. 4): Masken, Ausgänge, Nur-lesen-Felder aus den Eingängen, Pulse
    # (ng_stell_wr, ta_alt_wr, ng_ktx_hg_neu, ng_ktx_alle), Löschung von scharf (stell_done, TIMING_ADVANCE) und sond
    # (ue_sond_done), Zähler an cnt_c4; NG_FREQ 0x178 liest 0
    P.section('K2', 'c4_register')
    for v in (0x1, 0x2, 0x4, 0x30, 0xF00, 0xF37, M32, 0xFFFFF0C8, 0x00000125, 0x20):
        P.wr(R['NG_KTX_CFG'], v)
        P.rd(R['NG_KTX_CFG'])
        P.log(54)
    for strb in (0x1, 0x2, 0x4, 0x8):
        P.wr(R['NG_KTX_CFG'], 0, strb=strb)
        P.rd(R['NG_KTX_CFG'])
        P.wr(R['NG_KTX_CFG'], 0x20)
    for n_, o_ in (('NG_MITTEL_LO', 55), ('NG_MITTEL_HI', 56)):
        for v in (1, 0x80000000, rnd.getrandbits(32), M32, 0):
            P.wr(R[n_], v)
            P.rd(R[n_])
            P.log(55)
            P.log(56)
    for v in (0x0001, 0x8000, 0xFFFF, M32, 0x12345678, 0):          # NG_TA.soll, ist aus dem Eingang
        P.wr(R['NG_TA'], v)
        P.rd(R['NG_TA'])
        P.log(59)
    for v in (0xFFFF, 0x8001, rnd.getrandbits(32), 0):
        P.set(IN['ng_ta_ist'], v)
        P.rd(R['NG_TA'])
    for v in (0x7F, 0x40, M32, 0x00FF00FF, 0):                      # NG_PEGEL.soll, ist aus dem Eingang
        P.wr(R['NG_PEGEL'], v)
        P.rd(R['NG_PEGEL'])
        P.log(60)
    for v in (0x7F, 0x41, M32, 0):
        P.set(IN['ng_pegel_ist'], v)
        P.rd(R['NG_PEGEL'])
    for v, strb in ((0x7, 0xF), (0x0007FFF8, 0xF), (0x80000000, 0xF), (0x40000000, 0xF), (M32, 0xF), (0, 0xF),
                    (0x80012345, 0xF), (0, 0x8), (M32, 0x4), (0x12345678, 0x0), (0x80000005, 0x9)):
        P.wr(R['NG_STELL_AB'], v, strb=strb)                        # Puls ng_stell_wr nur mit WSTRB != 0
        P.rd(R['NG_STELL_AB'])
        P.log(61)
        P.log(62)
    for v in (1, 0, 3, 0x1F):                                       # [30] wirksam aus dem Eingang, [31:1] von c4_st wirkt hier nicht
        P.set(IN['c4_st'], v)
        P.rd(R['NG_STELL_AB'])
    P.set(IN['c4_st'], 0)
    P.wr(R['NG_STELL_AB'], 0x80001234)                              # stell_done löscht scharf, auch zweimal
    P.pulse(1 << PU['stell_done'])
    P.rd(R['NG_STELL_AB'])
    P.log(61)
    P.pulse(1 << PU['stell_done'])
    P.rd(R['NG_STELL_AB'])
    for v, strb in ((0x1FFF, 0xF), (0x0001, 0x1), (0x1F00, 0x2), (M32, 0xC), (0x0ABC, 0x0), (0x07D0, 0xF), (0, 0xF)):
        P.wr(R['NG_STELL_AB'], 0x80001234)                          # TIMING_ADVANCE: NG_TA.soll = {ta, 3'd0}, scharf aus
        P.wr(R['NG_TA'], 0x5555)
        P.wr(R['TIMING_ADVANCE'], v, strb=strb)
        P.rd(R['TIMING_ADVANCE'])
        P.rd(R['NG_TA'])
        P.rd(R['NG_STELL_AB'])
        P.log(10)
        P.log(59)
        P.log(61)
        P.log(62)
    assert m.read_reg('NG_TA') == 0 and m.get('NG_STELL_AB', 'scharf') == 0
    for v in (0x4, 0x1607, M32, 0):                                 # UE_TON.sond, ue_ton[10], sond_done, sond_st
        P.wr(R['UE_TON'], v)
        P.rd(R['UE_TON'])
        P.log(49)
    for v in (0x1607, 0x0004):
        P.wr(R['UE_TON'], v)
        P.pulse(1 << PU['sond_done'])
        P.rd(R['UE_TON'])
        P.log(49)
        P.pulse((1 << PU['sond_done']) | (1 << PU['sr_done']))
        P.rd(R['UE_TON'])
        P.log(49)
    for v in (2, 0, M32):
        P.set(IN['c4_st'], v)
        P.rd(R['UE_TON'])
    P.set(IN['c4_st'], 0)
    P.wr(R['UE_TON'], 0)
    for v in (0x00F00000, 0x01000000, 0x00D51234, 0x01F7FFFF, M32, 0):     # NG_UE_ID: gruppe 13, g_gilt; [19] bleibt 0
        P.wr(R['NG_UE_ID'], v)
        P.rd(R['NG_UE_ID'])
        P.log(40)
    P.wr(R['NG_UE_ID'], M32, strb=0x8)
    P.rd(R['NG_UE_ID'])
    P.log(40)
    P.wr(R['NG_UE_ID'], 0)
    for v, strb in ((0x003F0000, 0xF), (0x00150000, 0xF), (M32, 0x4), (0x200, 0xF), (0x400, 0xF), (0x700, 0xF),
                    (0x600, 0x1), (0x600, 0xD), (0x700, 0x2), (M32, 0xF), (0, 0xF)):
        P.wr(R['NG_KTX_ST'], v, strb=strb)                          # idx gespeichert; clr/hg_neu/alle nur mit WSTRB[1]
        P.rd(R['NG_KTX_ST'])
        P.log(48)
        P.log(63)
        P.log(64)
    for v in (0xF0, 0x3F00, 0x2A50, M32, rnd.getrandbits(32), 0):  # m und idx_akt aus dem Eingang
        P.set(IN['c4_st'], v)
        P.set(IN['ktx_n'], v)
        P.rd(R['NG_KTX_ST'])
    P.set(IN['c4_st'], 0)
    P.set(IN['ktx_n'], 0)
    for j in range(2):                                              # Zähler 0x0F0, 0x0F4
        for rep in range(3):
            P.pulse(1 << (PU['cnt_c40'] + j))
        P.rd(0x0F0)
        P.rd(0x0F4)
    P.pulse((3 << PU['cnt_c40']) | (0x1F << PU['cnt_sy0']) | (0xFF << PU['cntn0']) | (0x3FF << PU['cnt0']))
    for off in (0x0F0, 0x0F4, 0x0F8, 0x0FC, 0x178):                # RO bzw. frei/reserviert: Schreiben wirkungslos
        P.wr(off, M32)
        P.rd(off)
    read_all()

    P.section('K2', 'wo_pulse_und_latches')
    for rep in range(4):
        lo, hi = rnd.getrandbits(32), rnd.getrandbits(32)
        P.wr(R['TB_SET_EPOCH_LO'], lo)
        P.log(21)
        P.wr(R['TB_SET_EPOCH_HI'], hi)
        P.log(20)
        P.log(21)
        P.rd(R['TB_SET_EPOCH_HI'])
    P.wr(R['TB_SET_EPOCH_HI'], 0x1234, strb=0xE)     # ohne Byte 0: keine Ausloesung
    P.log(21)
    for rep in range(8):
        P.wr(R['CTX_CMD'], rnd.getrandbits(32))
        P.log(22)
    P.wr(R['CTX_CMD'], 0x3F, strb=0x2)
    P.log(22)
    for v, strb in ((0x00010025, 0xF), (0x0000003F, 0xF), (0x00010000, 0x4), (0x00010000, 0xB), (0x00010012, 0xF)):
        P.wr(R['FEC_JOB'], v, strb=strb)
        P.log(23)
        P.log(18)
        P.rd(R['FEC_JOB'])
    for f in (0, 1, 3, 2, 0, 1, 1, 0):               # done/crc_ok; steigende Flanke -> IRQ
        P.set(IN['fec'], f)
        P.rd(R['FEC_JOB'])
        P.rd(R['IRQ_STATUS'])
        P.wr(R['IRQ_STATUS'], M32)
    # T_ABS: Lesen von LO latcht HI
    P.set(IN['t_abs'], 0x11223344, 0xAAAA)
    P.rd(R['T_ABS_HI'])
    P.rd(R['T_ABS_LO'])
    P.set(IN['t_abs'], 0x55667788, 0xBBBB)
    P.rd(R['T_ABS_HI'])
    P.rd(R['T_ABS_HI'])
    P.rd(R['T_ABS_LO'])
    P.rd(R['T_ABS_HI'])
    # send_ra: steht bis ue_ra_done
    P.wr(R['UE_RACH'], 0x00010703)
    P.log(15)
    P.pulse(1 << PU['ra_done'])
    P.log(15)
    P.rd(R['UE_RACH'])
    # Zaehler
    for rep in range(5):
        P.pulse(rnd.getrandbits(10) << PU['cnt0'])
    P.pulse(0x3FF << PU['cnt0'])
    for v in (5, 200, 17, 255, 3):
        P.set(IN['vit_qlevel'], v)
    read_all()

    # ====================================================================== K3 W1C
    P.section('K3', 'w1c_grundverhalten')
    irq_srcs = [('sf_tick', PU['sf_tick']), ('dlctrl', PU['dlctrl']), ('rach', PU['rach']),
                ('sync_gain', PU['sync_gain']), ('sync_loss', PU['sync_loss']),
                ('smp_tick', PU['smp_tick']), ('trig', PU['trig'])]
    err_srcs = [('afifo_rx_ovf', PU['err2']), ('afifo_tx_unf', PU['err3']), ('tx_sat', PU['err4']),
                ('ring_ovr', PU['err5']), ('lclk_stopped', PU['err6']), ('budget', PU['err7'])]
    P.wr(R['CTRL'], 0)
    P.wr(R['ROLE'], 0)
    P.wr(R['IRQ_STATUS'], M32)
    P.wr(R['ERR_STATUS'], M32)
    P.wr(R['IRQ_ENABLE'], 0)
    for name, pidx in irq_srcs:
        P.pulse(1 << pidx)
        P.rd(R['IRQ_STATUS'])
        P.log(32)
        P.wr(R['IRQ_ENABLE'], m.bit('IRQ_STATUS', name))
        P.wait(2)
        P.log(32)
        P.wr(R['IRQ_STATUS'], 0)                                # 0 schreiben loescht nicht
        P.rd(R['IRQ_STATUS'])
        P.wr(R['IRQ_STATUS'], M32 & ~m.bit('IRQ_STATUS', name))  # andere Bits loeschen nicht
        P.rd(R['IRQ_STATUS'])
        P.wr(R['IRQ_STATUS'], M32, strb=0)                      # ohne WSTRB loescht nicht
        P.rd(R['IRQ_STATUS'])
        P.wr(R['IRQ_STATUS'], m.bit('IRQ_STATUS', name))
        P.rd(R['IRQ_STATUS'])
        P.wait(2)
        P.log(32)
        P.wr(R['IRQ_ENABLE'], 0)
    P.pulse(sum(1 << p for _, p in irq_srcs))
    P.rd(R['IRQ_STATUS'])
    for name, pidx in irq_srcs:                                 # einzeln loeschen
        P.wr(R['IRQ_STATUS'], m.bit('IRQ_STATUS', name))
        P.rd(R['IRQ_STATUS'])
    for name, pidx in err_srcs:
        P.pulse(1 << pidx)
        P.rd(R['ERR_STATUS'])
        P.rd(R['IRQ_STATUS'])
        P.wr(R['ERR_STATUS'], 0)
        P.rd(R['ERR_STATUS'])
        P.wr(R['ERR_STATUS'], M32 & ~m.bit('ERR_STATUS', name))
        P.rd(R['ERR_STATUS'])
        P.wr(R['ERR_STATUS'], m.bit('ERR_STATUS', name))
        P.rd(R['ERR_STATUS'])
        P.rd(R['IRQ_STATUS'])                                   # IRQ err bleibt bis zum eigenen Loeschen
        P.wr(R['IRQ_STATUS'], m.bit('IRQ_STATUS', 'err'))
        P.rd(R['IRQ_STATUS'])
    P.pulse(sum(1 << p for _, p in err_srcs))
    P.rd(R['ERR_STATUS'])
    for name, pidx in err_srcs:
        P.wr(R['ERR_STATUS'], m.bit('ERR_STATUS', name))
        P.rd(R['ERR_STATUS'])
    read_all()

    P.section('K3', 'w1c_gleichzeitig_hardware_set')
    P.wr(R['IRQ_STATUS'], M32)
    P.wr(R['ERR_STATUS'], M32)
    P.wr(R['IRQ_ENABLE'], m.bit('IRQ_STATUS', 'trig'))
    P.pulse(1 << PU['trig'])
    P.wait(2)
    P.cal(R['IRQ_STATUS'], m.bit('IRQ_STATUS', 'trig'), PU['trig'])
    P.rd(R['IRQ_STATUS'])
    P.wr(R['IRQ_ENABLE'], 0x7FF)
    for bd in (0, 2):
        P.set(IN['bfm_delay'], bd | (bd << 8))
        for name, pidx in irq_srcs:
            bitv = m.bit('IRQ_STATUS', name)
            for k in range(-4, 5):
                P.wr(R['IRQ_STATUS'], M32)
                P.pulse(1 << pidx)                              # Bit steht (unbehandeltes Ereignis)
                P.race(R['IRQ_STATUS'], bitv, pidx, k)          # Loeschen und neues Ereignis
                P.rd(R['IRQ_STATUS'])
                P.log(32)
            # alle Bits loeschen, waehrend genau diese Quelle feuert
            P.pulse(sum(1 << p for _, p in irq_srcs))
            P.race(R['IRQ_STATUS'], M32, pidx, 0)
            P.rd(R['IRQ_STATUS'])
        for name, pidx in err_srcs:
            bitv = m.bit('ERR_STATUS', name)
            for k in range(-4, 5):
                P.wr(R['ERR_STATUS'], M32)
                P.wr(R['IRQ_STATUS'], M32)
                P.pulse(1 << pidx)
                P.race(R['ERR_STATUS'], bitv, pidx, k)
                P.rd(R['ERR_STATUS'])
                P.rd(R['IRQ_STATUS'])
            P.pulse(sum(1 << p for _, p in err_srcs))
            P.race(R['ERR_STATUS'], M32, pidx, 0)
            P.rd(R['ERR_STATUS'])
    P.set(IN['bfm_delay'], 0)
    P.wr(R['IRQ_STATUS'], M32)
    P.wr(R['ERR_STATUS'], M32)
    P.wr(R['IRQ_ENABLE'], 0)

    # ====================================================================== K4 AXI-Reihenfolge
    P.section('K4', 'aw_w_reihenfolge')
    for bd in (0, 1, 3):
        P.set(IN['bfm_delay'], bd | (bd << 8))
        for mode in (0, 1, 2):
            for gap in range(0, 7):
                if mode == 0 and gap > 0:
                    continue
                v = rnd.getrandbits(32)
                P.wr(R['SCRATCH'], v, mode=mode, gap=gap)
                P.rd(R['SCRATCH'])
                a = W['TXMEM'] + 4 * rnd.randrange(1024)
                P.wr(a, rnd.getrandbits(32), mode=mode, gap=gap)
                P.rd(a)
                a = W['USERTAB'] + 4 * rnd.randrange(16)
                P.wr(a, rnd.getrandbits(5), mode=mode, gap=gap)
                P.rd(a)
                a = W['SYMTAB'] + 4 * rnd.randrange(256)
                P.wr(a, rnd.getrandbits(32), mode=mode, gap=gap)
                P.rd(a)
                P.wr(R['LOOP_CFO'], rnd.getrandbits(32), strb=rnd.randrange(16), mode=mode, gap=gap)
                P.rd(R['LOOP_CFO'])
        # Schreiben und Lesen gleichzeitig (verschiedene Register), Rücken an Rücken
        for rep in range(12):
            P.rdwr(R['SCRATCH'], rnd.getrandbits(32), R['SYNC_THR'], mode=rep % 3, gap=rep % 4)
            P.rdwr(R['LOOP_CFO'], rnd.getrandbits(32), R['SCRATCH'], mode=rep % 3, gap=(rep + 1) % 4)
            P.rd(R['LOOP_CFO'])
    P.set(IN['bfm_delay'], 0)

    # ====================================================================== K6 TXMEM-Bytelage
    P.section('K6', 'txmem_bloecke_port_b')
    tbs = y['txmem']['tbs_bytes']
    assert tbs == [26, 43, 65, 86, 97, 130, 173, 195, 216, 260, 292, 325, 346, 390, 433], tbs   # NG: Stufe 0 ... 14
    # NG: je Stufe ein Transportblock der Paketgröße der Stufe (Zufallsbytes; die C-Vektoren des Bestands haben die
    # HNAP-Längen), dazu wie bisher die 8 Blöcke aus den Vektoren (MCS 0 ... 6 und ein MCS-5-Block aus dl_mix)
    blocks = [bytes(rnd.getrandbits(8) for _ in range(n)) for n in tbs]
    for mcs in range(7):
        recs = read_vec(os.path.join(vecdir, 'dl_mcs%d' % mcs, 's1_fecin_bytes.txt'))
        rec = [r for r in recs if r[0].get('kind') == 'dlslot' and int(r[0]['mcs']) == mcs][0]
        data = bytes(int(v, 16) for v in rec[1])
        assert len(data) == TBS_ALT[mcs], (mcs, len(data))
        blocks.append(data)
    recs = read_vec(os.path.join(vecdir, 'dl_mix', 's1_fecin_bytes.txt'))
    blocks.append(bytes(int(v, 16) for v in [r for r in recs if r[0].get('mcs') == '5'][0][1]))
    assert max(len(b) for b in blocks) == 433 <= y['txmem']['slot_stride']
    for runde in range(0, len(blocks), 8):                      # je Runde 8 Blöcke in die 8 Bereiche (Parität x Slot)
        back = [rnd.getrandbits(32) for _ in range(1024)]
        for i in range(1024):                                   # Hintergrund
            P.wr(W['TXMEM'] + 4 * i, back[i])
        place = []
        for bi, data in enumerate(blocks[runde:runde + 8]):
            par, slot = bi & 1, (bi >> 1) & 3
            place.append((par, slot, data))
            base = W['TXMEM'] + par * y['txmem']['parity_stride'] + slot * y['txmem']['slot_stride']
            for wi in range(0, len(data), 4):                   # Byte i -> Bits [8*(i%4)+7 : 8*(i%4)] von Wort i/4
                chunk = data[wi:wi + 4]
                word = sum(b << (8 * j) for j, b in enumerate(chunk))
                if len(chunk) < 4:
                    word |= rnd.getrandbits(32) & ~((1 << (8 * len(chunk))) - 1) & M32   # darf nicht ankommen
                P.wr(base + wi, word, strb=(1 << len(chunk)) - 1, mode=(wi >> 2) % 3, gap=(wi >> 4) % 3)
        for par, slot, data in place:                           # Sendekette liest Byte fuer Byte
            for idx in range(512):
                P.txb(par, slot, idx)
            for idx in range(len(data)):
                assert m.txb(par, slot, idx) == data[idx]
    P.section('K6', 'txmem_axi_ruecklesen_wstrb')
    for i in range(1024):
        P.rd(W['TXMEM'] + 4 * i)
    for rep in range(64):                                       # einzelne Bytes
        par, slot, idx = rnd.randrange(2), rnd.randrange(4), rnd.randrange(512)
        a = W['TXMEM'] + par * 0x800 + slot * 0x200 + (idx & ~3)
        P.wr(a, rnd.getrandbits(32), strb=1 << (idx & 3))
        for j in range(4):
            P.txb(par, slot, (idx & ~3) + j)
        P.rd(a)

    # ====================================================================== USERTAB
    P.section('Z1', 'usertab')
    for rep in range(3):
        P.set(IN['ctx_valid'], rnd.getrandbits(16))
        for i in range(16):
            P.wr(W['USERTAB'] + 4 * i, rnd.getrandbits(32), strb=0xF if rep < 2 else rnd.randrange(16))
        for i in range(16):
            P.rd(W['USERTAB'] + 4 * i)
            P.set(IN['ut_user'], i)
            P.log(33)
        P.log(34)
    P.wr(W['USERTAB'] + 0x40, M32)                              # ausserhalb der 16 Eintraege
    P.rd(W['USERTAB'] + 0x40)
    P.wr(W['USERTAB'] + 0xFFC, M32)
    P.rd(W['USERTAB'] + 0xFFC)
    for i in range(16):
        P.rd(W['USERTAB'] + 4 * i)

    # ====================================================================== Fensterbus
    P.section('Z2', 'fensterbus')
    P.log(35)
    for delay in (0, 1, 7, 100):
        P.xbcfg(delay)
        for w in y['windows']:
            for off in (0, 4, w['size'] - 4, 4 * rnd.randrange(w['size'] // 4)):
                a = w['offset'] + off
                P.wr(a, rnd.getrandbits(32), strb=rnd.choice((0xF, 0xF, 0x3, 0xC)))
                if w['impl'] == 'xbus':
                    P.log(37)
                P.rd(a)
                if w['impl'] == 'xbus':
                    P.log(37)
                P.log(35)
        for a in (0x06000, 0x07FFC, 0x0A000, 0x0FFFC):          # Luecken im Adressraum -> Fensterbus
            P.wr(a, rnd.getrandbits(32))
            P.rd(a)
            P.log(37)
    P.xbcfg(M32)                                                # keine Antwort -> SLVERR, Daten 0
    P.wr(W['RXRING'] + 8, 0x12345678)
    P.rd(W['RXRING'] + 8)
    P.rd(R['ID'])
    P.wr(R['SCRATCH'], 0xCAFE0001)
    P.rd(R['SCRATCH'])
    P.xbcfg(0)
    P.rd(W['RXRING'] + 8)
    P.log(35)

    # ====================================================================== K8 SCHED_SNAP
    def tb(frame, sf, sym, smp, junk=0):
        return ((frame & 0xFFF) << 20) | ((sf & 7) << 16) | ((sym & 0x3F) << 8) | (smp & 0x7F) | (junk & ~M_TB)

    def tick(frame, sf, sym=40, smp=0):
        P.set(IN['tb_tx'], tb(frame, sf, sym, smp))
        P.pulse(1 << PU['sf_tick'])

    P.section('K8', 'sched_snap')
    P.wr(R['CTRL'], 0)
    P.wr(R['ROLE'], 0)
    P.rd(R['SCHED_SNAP'])
    for rep in range(12):
        frame, sf = rnd.getrandbits(12), rnd.randrange(8)
        P.set(IN['tb_tx'], tb(frame, sf, 40, rnd.randrange(68), junk=M32))
        P.rd(R['SCHED_SNAP'])                                   # noch der alte Stand
        P.pulse(1 << PU['sf_tick'])
        P.rd(R['SCHED_SNAP'])
        for j in range(6):                                      # Zaehler laeuft weiter (auch ueber die Subframe-Grenze)
            P.set(IN['tb_tx'], tb(frame + (1 if sf + j // 3 > 7 else 0), sf + j // 3, 41 + 9 * j, rnd.randrange(68),
                                  junk=rnd.getrandbits(32)))
            P.rd(R['TB_TX'])
            P.rd(R['SCHED_SNAP'])
            if j == 2:
                P.wr(R['SCHED_SNAP'], M32)                      # RO
                P.wait(rnd.randrange(300))
    P.wr(R['IRQ_STATUS'], M32)

    # ====================================================================== K7 COMMIT-Latch, late_commit
    LAT_OUT = (24, 25, 26, 27, 28, 29, 30, 31, 41, 42, 43, 44, 45, 46, 57, 58)     # C1: + lat_sw0/1, lat_rxd0/1; C4: + lat_sond0/1

    def lat(par, mask, need=1, last=1, ucslot=0):
        P.set(IN['lat'], mask | (par << 6) | (ucslot << 7) | (last << 8) | (need << 9))
        P.pulse(1 << PU['lat_stb'])

    def state():
        for i in LAT_OUT:
            P.log(i)
        for n in ('TX_DESC0', 'TX_DESC1', 'UE_ULCTRL', 'COMMIT_STATUS', 'ERR_STATUS', 'IRQ_STATUS',
                  'CNT_LATE', 'CNT_COMMIT_DROP', 'ASSIGN0_LO', 'ASSIGN0_HI', 'ASSIGN1_LO', 'ASSIGN1_HI',
                  'SW_TAB0', 'SW_TAB1', 'RX_DESC0_LO', 'RX_DESC0_HI', 'RX_DESC1_LO', 'RX_DESC1_HI', 'RX_SOND'):    # C1; C4: + RX_SOND
            P.rd(R[n])

    def fill(p, valid_mask=0xF):
        P.wr(R['ASSIGN%d_LO' % p], rnd.getrandbits(32))
        P.wr(R['ASSIGN%d_HI' % p], rnd.getrandbits(8))
        d = 0
        for s in range(4):          # NG: Byte {valid, stufe[3:0], rv[1:0], x}; Bit 0 wird nicht gespeichert (liest 0)
            d |= ((((valid_mask >> s) & 1) << 7) | (rnd.randrange(16) << 3) | (rnd.randrange(4) << 1) |
                  rnd.getrandbits(1)) << (8 * s)
        P.wr(R['TX_DESC%d' % p], d)
        # C1: Steuerworte (alle drei Einträge gültig, kand und Ringlänge beliebig) und Empfangsdeskriptoren der Parität
        # C3: dazu immer sb_valid (Bit 12) und eine beliebige Länge sb_l
        P.wr(R['SW_TAB%d' % p], rnd.getrandbits(32) | 0x1888)
        P.wr(R['RX_DESC%d_LO' % p], rnd.getrandbits(32))
        P.wr(R['RX_DESC%d_HI' % p], rnd.getrandbits(32))
        P.wr(R['RX_SOND'], m.val['RX_SOND'] & ~(0xFF << (8 * p)) | ((rnd.getrandbits(8) | 0x80) << (8 * p)))   # C4: valid<p>

    def clr():
        P.wr(R['ERR_STATUS'], M32)
        P.wr(R['IRQ_STATUS'], M32)

    P.section('K7', 'commit_bs')
    P.wr(R['IRQ_ENABLE'], m.bit('IRQ_STATUS', 'late'))
    clr()
    state()
    frame = 100
    for sfn in range(1, 9):                                     # normale Folge: tick in N-1, COMMIT, Latch fuer N
        p = sfn % 2
        tick(frame, sfn - 1)
        P.rd(R['COMMIT_STATUS'])
        fill(p)
        P.wr(R['COMMIT'], 1 << p)
        P.rd(R['COMMIT_STATUS'])
        P.log(31)
        lat(p, 0x1F)
        state()
        P.log(32)
    # zweiter Latch-Punkt ohne neues COMMIT: nichts wird zweimal gesendet
    tick(frame, 0)
    lat(1, 0x1F)
    state()
    P.log(32)
    clr()
    # fehlendes COMMIT: Deskriptor geschrieben, aber nicht committet
    tick(frame, 1)
    fill(0)
    lat(0, 0x1F)
    state()
    P.log(32)
    clr()

    P.section('K7', 'commit_nach_latch_punkt_verworfen')
    for rep in range(4):
        p = rep % 2
        tick(frame, 1 - p)                                      # Fenster p oeffnen
        fill(p)
        P.wr(R['COMMIT'], 1 << p)
        lat(p, 0x1F)                                            # gelatcht: gueltige Werte
        state()
        fill(p)                                                 # verspaeteter Scheduler: neue Werte ...
        P.wr(R['COMMIT'], 1 << p)                               # ... COMMIT nach dem Latch-Punkt
        state()                                                 # gelatchte Ausgaben unveraendert, late_commit
        P.log(32)
        tick(frame, 1 - p)                                      # naechstes Fenster derselben Paritaet
        lat(p, 0x1F)                                            # das verworfene COMMIT wirkt nicht nach
        state()
        clr()
    # COMMIT fuer beide Paritaeten, nur eine offen
    tick(frame, 0)
    fill(0)
    fill(1)
    P.wr(R['COMMIT'], 3)
    state()
    lat(1, 0x1F)
    state()
    lat(0, 0x1F)
    state()
    clr()
    # COMMIT ohne Byte 0 im WSTRB: keine Wirkung
    tick(frame, 0)
    fill(1)
    P.wr(R['COMMIT'], 3, strb=0xE)
    state()
    lat(1, 0x1F)
    state()
    clr()

    P.section('K7', 'commit_und_latch_gleichzeitig')
    for k in (-3, -2, -1, 0, 1, 2, 3):
        for p in (0, 1):
            tick(frame, 1 - p)
            fill(p)
            P.wr(R['COMMIT'], 1 << p)
            lat(p, 0x1F)                                        # Ausgangslage: gueltig gelatcht
            tick(frame, 1 - p)
            fill(p)
            P.set(IN['lat'], 0x1F | (p << 6) | (1 << 8) | (1 << 9))
            P.race(R['COMMIT'], 1 << p, PU['lat_stb'], k)
            state()
            clr()
    for k in (-2, -1, 0, 1, 2):                                 # Deskriptor-Schreiben gegen Latch-Punkt
        p = 1
        tick(frame, 1 - p)
        fill(p)
        P.wr(R['COMMIT'], 1 << p)
        P.set(IN['lat'], 0x1F | (p << 6) | (1 << 8) | (1 << 9))
        P.race(R['TX_DESC1'], 0xFFFFFFFF, PU['lat_stb'], k)     # NG: alle Bits; gespeichert wird 0xFEFEFEFE
        state()
        clr()
    for k in (-2, -1, 0, 1, 2):                                 # C1: SW_TAB-Schreiben gegen Latch-Punkt
        p = 0
        tick(frame, 1 - p)
        fill(p)
        P.wr(R['COMMIT'], 1 << p)
        P.set(IN['lat'], 0x1F | (p << 6) | (1 << 8) | (1 << 9))
        P.race(R['SW_TAB0'], 0xFFFFFFFF, PU['lat_stb'], k)      # gespeichert wird 0x007F0FFF, valid ggf. gelöscht
        state()
        clr()
    for k in (-2, -1, 0, 1, 2):                                 # send_ra gegen ue_ra_done
        P.wr(R['UE_RACH'], 0x00010000)
        P.race(R['UE_RACH'], 0x00010005, PU['ra_done'], k)
        P.log(15)
        P.pulse(1 << PU['ra_done'])
        P.log(15)

    # C3: Systemblock im Latch (c3_naht.md §7, §15 Nr. 5): SW_TABp = 0xC06C100C (AL3-Wort in Eintrag 0, ring_l 108,
    # sb_valid, sb_l 192) gibt lat_sw<p> = 0x0C0EC00C und löscht valid0 und sb_valid (SW_TABp danach 0xC06C0004); ohne
    # Systemblock 0x006C000C; ohne COMMIT lat_sw<p> = 0 und sb_valid trotzdem gelöscht; verworfenes COMMIT löscht sb_valid
    P.section('K7', 'c3_systemblock_latch')
    for p in (0, 1):
        tick(frame, 1 - p)
        P.wr(R['SW_TAB%d' % p], 0xC06C100C)
        P.wr(R['COMMIT'], 1 << p)
        lat(p, 0x10)
        assert m.lat_sw[p] == 0x0C0EC00C and m.val['SW_TAB%d' % p] == 0xC06C0004
        state()
        tick(frame, 1 - p)
        P.wr(R['SW_TAB%d' % p], 0x006C000C)
        P.wr(R['COMMIT'], 1 << p)
        lat(p, 0x10)
        assert m.lat_sw[p] == 0x0006C00C
        state()
        tick(frame, 1 - p)
        P.wr(R['SW_TAB%d' % p], 0xC06C100C)
        lat(p, 0x10)                                            # ohne COMMIT
        assert m.lat_sw[p] == 0 and m.val['SW_TAB%d' % p] == 0xC06C0004
        state()
        clr()
        P.wr(R['SW_TAB%d' % p], 0xC06C100C)
        P.wr(R['COMMIT'], 1 << p)                               # Fenster zu: verworfen, sb_valid gelöscht
        assert m.val['SW_TAB%d' % p] == 0xC06C0004
        state()
        clr()

    # C4: RX_SOND im Latch (c4_naht.md §6, §7 Nr. 4): mit COMMIT lat_sond<p> = {valid, nutzer} und valid gelöscht, die
    # andere Parität unberührt; ohne COMMIT lat_sond<p> = 0 und valid trotzdem gelöscht; verworfenes COMMIT löscht valid
    P.section('K7', 'c4_rx_sond_latch')
    for p in (0, 1):
        tick(frame, 1 - p)
        P.wr(R['RX_SOND'], 0xAAAA if p else 0x95A5)
        P.wr(R['COMMIT'], 1 << p)
        lat(p, 0x10)
        state()
        tick(frame, 1 - p)
        P.wr(R['RX_SOND'], 0xBFBF)
        P.wr(R['COMMIT'], 1 << p)
        lat(p, 0x0F)                                            # ohne lat_mask[4]: RX_SOND bleibt
        state()
        lat(p, 0x10)                                            # ohne COMMIT (pending schon gelöscht)
        state()
        clr()
        P.wr(R['RX_SOND'], 0xBFBF)
        P.wr(R['COMMIT'], 1 << p)                               # Fenster zu: verworfen, valid<p> gelöscht
        state()
        clr()
    P.wr(R['RX_SOND'], 0)

    # C4: NG_STELL_AB gegen stell_done und UE_TON gegen ue_sond_done (wie sr_done)
    P.section('K2', 'c4_rwhc_gegen_pulse')
    for strb in (0xF, 0x8, 0x7, 0x4):
        for k in (-2, -1, 0, 1, 2):
            for alt, neu in ((0x80001234, 0x80005678), (0x80001234, 0x00005678), (0, 0x80000001)):
                P.wr(R['NG_STELL_AB'], alt)
                P.race(R['NG_STELL_AB'], neu, PU['stell_done'], k, strb)
                P.rd(R['NG_STELL_AB'])
                P.log(61)
    for strb in (0xF, 0x1, 0x2):
        for k in (-2, -1, 0, 1, 2):
            for alt, neu in ((0x00001607, 0x00002B26), (0x00001607, 0x00002B22), (0, 0x00000004)):
                P.wr(R['UE_TON'], alt)
                P.race(R['UE_TON'], neu, PU['sond_done'], k, strb)
                P.rd(R['UE_TON'])
                P.log(49)
    P.wr(R['UE_TON'], 0)
    P.wr(R['NG_STELL_AB'], 0)

    # C2: UE_TON-Schreiben gegen ue_sr_done (Leitung 33), Puls −2 … +2 Takte um den Takt, in dem das Schreiben wirkt;
    # im selben Takt gewinnt das Schreiben nur für die Bytes mit WSTRB (Byte 0 trägt sr)
    P.section('K2', 'c2_ue_ton_gegen_sr_done')
    for strb in (0xF, 0x1, 0x2, 0x3, 0xE):
        for k in (-2, -1, 0, 1, 2):
            for alt, neu in ((0x00001603, 0x00002B22), (0x00001603, 0x00002B23), (0x00000000, 0x00001601)):
                P.wr(R['UE_TON'], alt)
                P.race(R['UE_TON'], neu, PU['sr_done'], k, strb)
                P.rd(R['UE_TON'])
                P.log(49)
    P.wr(R['UE_TON'], 0)

    P.section('K7', 'commit_ue')
    P.wr(R['ROLE'], 1)
    clr()
    tick(frame, 3)                                              # UE: sf_tick oeffnet kein Fenster
    fill(0)
    P.wr(R['COMMIT'], 1)
    state()
    clr()
    for sfn in range(0, 6):
        p = sfn % 2
        P.set(IN['ue_dlctrl'], (sfn << 24) | 0x10000 | rnd.getrandbits(14))
        P.pulse(1 << PU['dlctrl'])
        P.rd(R['COMMIT_STATUS'])
        fill(p, valid_mask=rnd.choice((0xF, 0x5, 0xA, 0x3)))
        ucs = rnd.randrange(2)
        P.wr(R['UE_ULCTRL'], rnd.getrandbits(24) | (1 << 24) | (ucs << 25) | (p << 26))
        late_case = sfn in (2, 3)
        if not late_case:
            P.wr(R['COMMIT'], 1 << p)
        for s in range(4):                                      # Latch je Slot
            lat(p, 1 << s, need=1 if s != 1 else 0, last=0)
            state()
            if late_case and s == 0:
                P.wr(R['COMMIT'], 1 << p)                       # COMMIT nach Slot 0: nur Slot 0 bleibt leer
                state()
            if s == 1:
                lat(p, 0x20, need=1, last=0, ucslot=1 - ucs)    # falscher ULCTRL-Slot: nichts
                state()
                lat(p, 0x20, need=1, last=0, ucslot=ucs)
                state()
                lat(p, 0x20, need=0, last=0, ucslot=ucs)        # kein zweites Mal
                state()
        lat(p, 0, need=0, last=1)                               # Ende des Subframes
        state()
        clr()
    P.wr(R['ROLE'], 0)
    P.wr(R['IRQ_ENABLE'], 0)

    # ====================================================================== K9 SYNC_RSSI_E
    P.section('K9', 'sync_rssi_e')
    evals = [1 << 37, (1 << 38) - 1, (1 << 37) - 1, (1 << 37) + 63, 63, 64, 65, 0, 1 << 32, (1 << 32) - 1,
             1 << 31, 0x2AAAAAAAAA, 0x1555555555]
    evals += [rnd.getrandbits(38) for _ in range(50)]
    for e in evals:
        P.set(IN['sync_e'], e & M32, e >> 32)
        v = P.rd(R['SYNC_RSSI_E'])
        assert v == e >> 6
    assert m.read_reg('SYNC_RSSI_E') == evals[-1] >> 6

    # ====================================================================== K5 RXQ
    P.section('K5', 'rxq_rundlauf_dl_mix')
    q = y['rxq']
    T = q['types']
    P.wr(R['IRQ_ENABLE'], m.bit('IRQ_STATUS', 'rxq_ne'))
    clr()
    P.rd(R['STATUS'])
    P.rd(R['RXQ_LEVEL'])
    P.rd(R['RXQ_DATA'])                                         # leer: 0, nichts entnommen
    P.rd(R['RXQ_LEVEL'])
    P.log(32)
    recs = read_vec(os.path.join(vecdir, 'dl_mix', 'r4_dec_bytes.txt'))
    dump = []

    def hdr_for(i, hdr, n):
        if n == 3:
            typ = T['SYNCINFO']
        elif n == 6:
            typ = T['DLCTRL']
        else:
            typ = T['DL_UNICAST'] if i % 5 else T['DL_BROADCAST']
        sf = int(hdr['fed_sf']) & 7
        sym = int(hdr['fed_sym'])
        e38 = (1 << 37) if i % 7 == 0 else ((1 << 38) - 1 if i % 7 == 1 else rnd.getrandbits(38))
        return dict(type=typ, userid=2 if n > 6 else 0, mcs=TBS_ALT.index(n) if n in TBS_ALT else 0,
                    crc_ok=1 if i % 9 else 0, frame=(i * 2731) & 0xFFFF, sf=sf,
                    slot=((sym - 17) // 15) & 3 if n > 6 else 0, kind=q['kinds']['BYTES'], parity=sf & 1,
                    flags=rnd.getrandbits(7), cfo=rnd.getrandbits(32), timing=rnd.getrandbits(16), e38=e38)

    def drain(n=None):
        lvl = P.rd(R['RXQ_LEVEL'])
        cnt = lvl if n is None else n
        out = []
        for _ in range(cnt):
            out.append(P.rd(R['RXQ_DATA']))
        return out

    batch = 0
    for i, (hdr, vals) in enumerate(recs):
        payload = bytes(int(v, 16) for v in vals)
        ok, words = P.send(hdr_for(i, hdr, len(payload)), payload)
        assert ok
        batch += 1
        if batch == 9 or i == len(recs) - 1:
            P.rd(R['STATUS'])
            P.rd(R['IRQ_STATUS'])
            P.log(32)
            P.wr(R['IRQ_STATUS'], m.bit('IRQ_STATUS', 'rxq_ne'))     # Pegelquelle: bleibt, solange nicht leer
            P.rd(R['IRQ_STATUS'])
            dump += drain()
            P.rd(R['RXQ_LEVEL'])
            P.rd(R['STATUS'])
            P.rd(R['IRQ_STATUS'])
            P.wr(R['IRQ_STATUS'], m.bit('IRQ_STATUS', 'rxq_ne'))
            P.rd(R['IRQ_STATUS'])
            P.wait(2)
            P.log(32)
            batch = 0
    n_rt = len(recs)

    P.section('K5', 'rxq_laengen_und_arten')
    soft = read_vec(os.path.join(vecdir, 'dl_mix', 'r3_fecin_soft.txt'))
    srec = [r for r in soft if len(r[1]) == 4032][0]
    spay = bytes(int(v) for v in srec[1])
    P.send(dict(type=T['TRACE'], userid=2, mcs=6, crc_ok=0, frame=0xFFFF, sf=7, slot=3, kind=q['kinds']['SOFTBITS'],
                parity=1, flags=0x7F, cfo=M32, timing=0xFFFF, e38=(1 << 38) - 1), spay)
    dump += drain()
    for n in (0, 1, 2, 3, 4, 5, 7, 8, 9, 4095):
        payload = bytes(rnd.getrandbits(8) for _ in range(n))
        P.send(dict(type=rnd.choice(list(T.values())[:8]), userid=rnd.getrandbits(4), mcs=rnd.randrange(7),
                    crc_ok=rnd.getrandbits(1), frame=rnd.getrandbits(16), sf=rnd.randrange(8), slot=rnd.randrange(4),
                    kind=rnd.randrange(5), parity=rnd.getrandbits(1), flags=rnd.getrandbits(7),
                    cfo=rnd.getrandbits(32), timing=rnd.getrandbits(16), e38=rnd.getrandbits(38)), payload)
    dump += drain()

    def rnd_pkt(nwords):
        """Paket mit nwords Worten (Kopf + Nutzdaten)"""
        n = min(4095, 4 * (nwords - 4) - rnd.randrange(4)) if nwords > 4 else 0
        return (dict(type=T['UL_DATA'], userid=rnd.getrandbits(4), mcs=rnd.randrange(7), crc_ok=1,
                     frame=rnd.getrandbits(16), sf=rnd.randrange(8), slot=rnd.randrange(4), kind=0,
                     parity=rnd.getrandbits(1), flags=0, cfo=rnd.getrandbits(32), timing=rnd.getrandbits(16),
                     e38=rnd.getrandbits(38)), bytes(rnd.getrandbits(8) for _ in range(n)))

    P.section('K5', 'rxq_lesen_waehrend_schreiben')
    for rep in range(6):
        h, pl = rnd_pkt(40 + rep)
        P.send(h, pl)
        h, pl = rnd_pkt(30 + 7 * rep)
        P.send_rd(h, pl, 40 + rep, R['RXQ_DATA'])               # liest das vorige Paket, waehrend das naechste entsteht
        drain()

    P.section('K5', 'rxq_ueberlaufmarke')
    clr()
    stat = dict(acc=0, drop=0, marks=0)

    def push(nwords):
        h, pl = rnd_pkt(nwords)
        before = len(m.rxq)
        ok, words = P.send(h, pl)
        assert len(words) == nwords
        stat['acc' if ok else 'drop'] += 1
        if not ok and len(m.rxq) == before + 4:
            stat['marks'] += 1
        return ok

    def chk():
        P.rd(R['RXQ_LEVEL'])
        P.log(38)
        P.log(36)
        P.rd(R['ERR_STATUS'])
        P.rd(R['IRQ_STATUS'])
        P.rd(R['CNT_RXQ_OVF'])

    for rep in range(3):
        assert push(1028) and push(1028) and push(1028)         # 3084 Worte, 1012 frei
        chk()
        assert not push(1028)                                   # passt nicht: verworfen + Marke (1008 frei)
        chk()
        assert not push(1005)                                   # 1005 > 1008 - 4: verworfen, keine zweite Marke
        chk()
        assert push(1004)                                       # passt genau (Reserve bleibt): Episode endet, 4 frei
        chk()
        assert not push(4)                                      # selbst das kleinste Paket: verworfen + Marke, 0 frei
        assert not push(4)
        assert not push(300)
        chk()
        assert len(m.rxq) == 4096
        clr()
        P.rd(R['ERR_STATUS'])
        drain(1500)                                             # teilweise lesen: 1500 frei
        assert push(1028)                                       # Episode endet, 472 frei
        assert not push(469 + rep)                              # Abbruch kurz vor dem Ende (468 passen), neue Marke
        assert not push(465)                                    # 464 passen noch
        assert push(464 - rep)
        chk()
        drain()
        chk()
        clr()
    # Abbruch genau am letzten Wort, das naechste Paket folgt unmittelbar (wr_ready-Pause der Marke)
    for rep in range(4):
        assert push(1000 + rep) and push(1028) and push(1028) and push(100)
        free = 4096 - len(m.rxq)
        assert not push(free - 3)                               # erst das letzte Wort passt nicht mehr
        assert push(5 + rep)
        assert not push(free)                                   # zweite Episode: zweite Marke
        assert push(4)
        chk()
        drain()
        chk()
        clr()
    P.rd(R['STATUS'])
    P.wr(R['IRQ_ENABLE'], 0)

    # ====================================================================== Abschluss
    P.section('K2', 'abschluss_alle_register')
    read_all(holes=True)
    log_all()
    P.end()
    info = dict(n_rt=n_rt, n_dump=len(dump), ovf_acc=stat['acc'], ovf_drop=stat['drop'], ovf_marks=stat['marks'],
                n_regs=len(y['registers']), n_e=len(evals))
    return P, dump, info


def main():
    yml, vecdir, out = sys.argv[1:4]
    features = int(sys.argv[5], 0) if (len(sys.argv) > 5 and sys.argv[4] == '--features') else None
    with open(yml) as f:
        y = yaml.safe_load(f)
    P, dump, info = build(y, vecdir, features)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'prog.hex'), 'w') as f:
        for o in P.ops:
            f.write('%024x\n' % o)
    with open(os.path.join(out, 'pkt.hex'), 'w') as f:
        for v in P.pkt:
            f.write('%08x\n' % v)
    with open(os.path.join(out, 'exp.hex'), 'w') as f:
        for v in P.exp:
            f.write('%08x\n' % (v & M32))
    with open(os.path.join(out, 'sections.txt'), 'w') as f:
        for crit, name, start, cnt in P.sections:
            f.write('%s %s %d %d\n' % (crit, name, start, cnt))
    with open(os.path.join(out, 'rxq_dump.txt'), 'w') as f:
        for v in dump:
            f.write('%08x\n' % v)
    with open(os.path.join(out, 'model_info.txt'), 'w') as f:
        f.write('n_ops=%d\nn_exp=%d\nn_pkt_words=%d\n' % (len(P.ops), len(P.exp), len(P.pkt)))
        for k, v in info.items():
            f.write('%s=%d\n' % (k, v))


if __name__ == '__main__':
    main()
