#!/usr/bin/env python3
"""ap41_check.py - Abnahmepruefung AP-41 (Board-Build) aus den Berichten eines Vivado-Laufs.

Aufruf:
    ap41_check.py --out <build/out> --ow-before <datei> --ow-after <datei> [--hnap-dbg 1] [--json <datei>]

Sollwerte kommen aus den Quellen, nicht aus dem Pruefling:
  - PLAN AP-41 (Timing ohne negativen Slack, report_cdc ohne kritische Meldung, report_utilization hierarchisch,
    > 60 % LUT = Befund, openwifi unveraendert),
  - OWHW/boards/libresdr/src/system.bd (PS7- und axi_ad9361-Parameter; dokumentierte Abweichungen nur die vier aus
    D07 §9.2 / ARCH §6.2), D07 §9.2 (USE_SSI_CLK, IODELAY_CTRL, DELAY_REFCLK_FREQUENCY),
  - ARCH §6.2/§8.1 (Adressen 0x43C0_0000/256 KiB und 0x7902_0000/64 KiB), D07 §3.3/§9.2 (Takt-/Resetnetze),
  - rtl/hnap_top.v (ROM-Dateinamen der Parameter, Registerbreiten der CDC-Stellen), rtl/hnap_afifo.v.
Jede Pruefung liefert (id, kriterium, ok, gemessen). Exit-Code 0 nur, wenn alle harten Pruefungen bestehen.

NG (HNAP-NG Stufe A, Stand M1; ng/fpga/einbau_m1.md §7 Nr. 11): board/hnap_top_bd.v instanziiert ng_top. ROM-Namen
und CDC-Breiten kommen deshalb aus <hnap>/ng/rtl/ng_top.v (TOP_V) statt aus rtl/hnap_top.v; dort stehen auch die
sieben neuen ROM-Parameter (symtab_ng1, schlitz_map/ref/pilot/g33, ldpc_kanten/tabelle). Neu: d_latches
(impl_utilization.rpt "Register as Latch" = 0).
NG (Stand M2): ng_top hat 33 ROM-Parameter (dazu die sieben Tafeln des Schlitzempfaengers); rx_clk 6,250 ns; neu
d_ng_netz (DSP-Register, Blockspeicher, Latches, Speicher als Flipflops im NG-Teil, reports/ng_netz_synth.txt und
ng_netz_impl.txt aus build_hw.tcl).
C1 (Stufe C, Board-Bau C1.12, 2026-11-28): ng_top hat 35 ROM-Parameter (dazu FORM_FILE, SWPERM_FILE); im NG-Teil neu
u_rx/u_ngw (ng_sw_rx: 2 RAMB18 für smem und u8mem, kein DSP, Speicher nicht als Flipflops); der Bitspeicher von
ng_tx_coder (u_tx/u_coder/bit_mem) muss ein Blockspeicher bleiben; neue Prüfung d_version (VERSION der Modulreferenz
= 0x0003_0000, FEATURES von ng_core mit Bit 7 = Steuerworte).
C2 (Stufe C, Board-Bau C2.17, 2026-11-29; ng/fpga/c2_naht.md §12, Plan §5.2 Zeile C2.17): Die Sollwerte hängen am
gebauten Stand – Stand C2 heißt: neben TOP_V liegt ng_ton_det.v (lebender Baum ng/rtl oder die Kopie build/ng_quellen
eines C2-Baus); ohne die Datei (eingefrorene Stände ng/stand/c1a_rtl, c1b_rtl) gelten weiter die Werte von C1. Für C2:
VERSION 0x0004_0000 und FEATURES Bit 7 und Bit 8 (ton_harq; ng/rtl/ng_core.v:51, 200); Decoder mit H = 8, also
u_rx/u_ngd/u_harq 16 RAMB36 (ng_ldpc_dec_harq.v: 2·H Bänke); die Tonerkennung u_rx/u_ngt ohne Blockspeicher, mit genau
einem DSP und ohne Speicher als Flipflops (Speicher ybuf, emem, lmem, pmem, ring als verteilter Speicher,
ng_ton_det.v:323-334); neue Prüfung d_summen (impl_utilization.rpt: 81 RAMB36 + 25 RAMB18, 53 DSP, Naht §12).
ENTSCHEIDUNG (C2.17): Soll des DSP von u_ngt ist das, was der erste Bau gemessen hat, A 0 B 1 M 1 P 1 – der Modulkopf
nennt A-, B-, M- und P-Register, Vivado nimmt das Operandenregister da_r aber nicht in den DSP (Synthese-Bericht:
„db_r_reg, dm_r_reg, dp_r_reg is absorbed into DSP dp_r_reg“, da_r nicht; die Bits 24 … 17 von da_r sind in allen
Operandenfällen gleich, ng_ton_det.v:401-439). da_r bleibt ein Register im Fabric, der Weg ist damit genauso
registriert; die Bitstrom-DRC meldet dafür einmal DPIP-1 mehr als im Messbau C1b. Die Zeit hält (Bau C2.17).
"""
import argparse
import json
import os
import re
import sys

FPGA = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
# C2.4: Verzeichnis der NG-Module über die Umgebungsvariable NG_RTL (Vorgabe <hnap>/ng/rtl, wie run_ap41.py)
TOP_V = os.path.join(os.path.abspath(os.environ.get('NG_RTL') or os.path.join(FPGA, '..', 'ng', 'rtl')), 'ng_top.v')
OWHW_BD = '/home/kevin/claude-ralph/hnap/refs/openwifi-hw/boards/libresdr/src/system.bd'

# Abweichungen PS7 gegenueber system.bd (D07 §9.2, ARCH §6.2)
PS7_DEV = {
    'PCW_IRQ_F2P_MODE': 'DIRECT',
    'PCW_USE_M_AXI_GP1': '0',
    'PCW_USE_S_AXI_ACP': '0',
    'PCW_USE_S_AXI_HP3': '0',
}
# axi_ad9361 zusaetzlich zu system.bd:1463-1518 (D07 §9.2)
AD9361_EXTRA = {'USE_SSI_CLK': '1', 'IODELAY_CTRL': '1', 'DELAY_REFCLK_FREQUENCY': '200'}
ADDR = {'hnap': ('0x43C00000', '0x00040000'), 'ad9361': ('0x79020000', '0x00010000')}
LUT_LIMIT_PCT = 70.0                                         # bis C4q 60 %; 2026-12-04 von Kevin auf 70 % gelockert
RX_CLK_SOLL_NS = 6.250      # NG: libresdr_hnap.xdc (Bestand 4,000 ns; M1-Bau 16,276 ns; ab Stand M2 6,250 ns)

# NG (Stand M2): Netzlistenbefund aus build_hw.tcl ng_netz_bericht (reports/ng_netz_synth.txt, ng_netz_impl.txt).
# DSP48 im NG-Teil (Pfad relativ zu .../u_top/u_core/) mit Pipelineregistern (A, B, M, P) wie in den Einzelsynthesen:
# ng/tb/schlitz_synth/ergebnis.txt:76-104 (u_rx/u_ngs = ng_rx_slot, darin Bestand u_cor/u_fft/u_ld; u_tx/u_lp = ng_txlp).
# Der Decoder (u_ngd), ng_rxq_pack (u_ngp) und ng_rx_ctl (u_ngc) haben keinen DSP (ng/tb/ldpc_synth/ergebnis.txt:39).
NG_DSP_SOLL = {
    'u_rx/u_ngs/u_dm/pg_reg': (2, 2, 1, 1), 'u_rx/u_ngs/u_dm/pq_reg': (1, 2, 1, 1),
    'u_rx/u_ngs/u_dm/pt1_reg': (2, 1, 1, 1), 'u_rx/u_ngs/u_dm/pt2_reg': (2, 1, 1, 1),
    'u_rx/u_ngs/u_dm/px_reg': (1, 1, 1, 1), 'u_rx/u_ngs/u_dm/py_reg': (1, 1, 1, 1),
    'u_rx/u_ngs/u_eq/p0_reg': (1, 2, 1, 1), 'u_rx/u_ngs/u_eq/p1_reg': (1, 2, 1, 1),
    'u_rx/u_ngs/u_ref/p0_reg': (1, 1, 1, 1), 'u_rx/u_ngs/u_ref/p1_reg': (1, 1, 1, 1),
    'u_rx/u_ngs/u_wien/p0_reg': (1, 1, 1, 1), 'u_rx/u_ngs/u_wien/p1_reg': (1, 1, 1, 1),
    'u_rx/u_ngs/u_cor/acc_r_reg': (0, 0, 0, 1), 'u_rx/u_ngs/u_fft/m1_reg': (0, 2, 0, 1),
    'u_rx/u_ngs/u_fft/psum': (0, 2, 1, 0), 'u_rx/u_ngs/u_ld/pe_r_reg': (0, 0, 0, 1),
    'u_rx/u_ngs/u_ld/u_nco/acc_r_reg': (0, 0, 1, 1),
    'u_tx/u_lp/d_p_r_reg': (1, 1, 1, 1),
}
NG_DSP_TEIL = ('u_rx/u_ngs/', 'u_rx/u_ngd/', 'u_rx/u_ngp/', 'u_rx/u_ngc/', 'u_tx/u_lp/',
               'u_rx/u_ngw/')                                     # C1: ng_sw_rx ohne DSP (ng_sw_rx.v Kopf, Fläche)
# Blockspeicher je Instanz (RAMB36, RAMB18): schlitz_synth/ergebnis.txt:105-112; Decoder ldpc_synth/ergebnis.txt:44-46
# mit H = 1 (ng_ldpc_dec_harq.v:11, 16: 2*H Baenke zu 4096 x 9, je ein RAMB36 -> 2 statt 16)
NG_RAMB_SOLL = {
    'u_rx/u_ngs/u_wien': (1, 0), 'u_rx/u_ngs/u_eq': (1, 0), 'u_rx/u_ngs/u_sb': (3, 0), 'u_rx/u_ngs/u_fft': (1, 0),
    'u_rx/u_ngs/u_rb': (0, 1), 'u_rx/u_ngs/u_ld': (0, 1), 'u_rx/u_ngs/u_ref': (0, 0), 'u_rx/u_ngs/u_dm': (0, 0),
    'u_rx/u_ngd/u_in': (0, 0), 'u_rx/u_ngd/u_harq': (2, 0), 'u_rx/u_ngd/u_core': (12, 0),
    # C1: ng_sw_rx, Softwertspeicher smem 1024 x 6 (ng_sw_rx.v:276) und u8mem 72 x 8 (ng_sw_rx.v:278; im Modulkopf als
    # verteilter Speicher geschätzt, Vivado legt ihn ohne Attribut in ein RAMB18 - Bau C1.12, Synthese-Mitschrift
    # "u8mem_reg | 72 x 8(READ_FIRST)" in der Tabelle der Blockspeicher)
    'u_rx/u_ngw': (0, 2),
}
# C1: Bitspeicher von ng_tx_coder (ng_tx_coder.v:626, 16384 x 1) bleibt ein Blockspeicher (Bau M2: ein RAMB18E1)
NG_BITMEM = 'u_tx/u_coder/bit_mem_reg'
VERSION_SOLL = '0x00030000'                 # C1: ng/rtl/ng_core.v:88, fpga_ng/board/hnap_top_bd.v
FEATURES_C1_BIT = 7                         # C1: FEATURES Bit 7 = Steuerworte (ng/rtl/ng_core.v:183)
# C2 (C2.17): Sollwerte des Stands C2 (stand_c2(): ng_ton_det.v neben TOP_V). VERSION ng/rtl/ng_core.v:104,
# fpga_ng/board/hnap_top_bd.v:36; FEATURES Bit 8 = ton_harq (ng_core.v:51, 200); u_harq mit H = 8 (ng_core.v:126,
# ng_top.v:67) = 16 RAMB36; Summen nach Naht §12 (79,5 Kacheln des Messbaus C1b + 14 RAMB36, 52 + 1 DSP).
VERSION_SOLL_C2 = '0x00040000'
FEATURES_C2_BIT = 8
NG_DSP_SOLL_C2 = {'u_rx/u_ngt/dp_r_reg': (0, 1, 1, 1)}          # ENTSCHEIDUNG C2.17, siehe Kopf
NG_RAMB_SOLL_C2 = {'u_rx/u_ngd/u_harq': (16, 0), 'u_rx/u_ngt': (0, 0)}
NG_TEIL_C2 = ('u_rx/u_ngt/',)                                   # Tonerkennung: DSP- und Flipflop-Prüfung
SUMMEN_SOLL_C2 = {'RAMB36/FIFO': 81, 'RAMB18': 25, 'DSPs': 53}
# C3 (Bau 2026-11-29 nach dem Abbau des alten Empfangs): u8mem (72 x 8) liegt jetzt im verteilten Speicher, die
# Blockspeicher und DSP des alten Empfangs sind weg
NG_RAMB_SOLL_C3 = {'u_rx/u_ngw': (0, 1)}
SUMMEN_SOLL_C3 = {'RAMB36/FIFO': 65, 'RAMB18': 18, 'DSPs': 48}


def stand_c2():
    """C2.17: True, wenn der geprüfte Stand der NG-Module (Verzeichnis von TOP_V) die Tonerkennung ng_ton_det.v hat."""
    return os.path.exists(os.path.join(os.path.dirname(TOP_V), 'ng_ton_det.v'))


# C3 (Stufe 3, C3.19; c3_naht.md §9): VERSION 0x0005_0000, FEATURES genau 0x59B mit bzw. 0x583 ohne HNAP_DBG (Bit 10 c3,
# Bit 5 ng und Bit 2 FEC-Job 0); stand_c3(): ng_tbv.v neben TOP_V
VERSION_SOLL_C3 = '0x00050000'
FEATURES_C3_BIT = 10
FEATURES_SOLL_C3 = {True: 0x59B, False: 0x583}                  # HNAP_DBG != 0 / = 0


def stand_c3():
    """C3.19: True, wenn der geprüfte Stand der NG-Module den T3-Dekoder ng_tbv.v hat (Stufe 3 und später)."""
    return os.path.exists(os.path.join(os.path.dirname(TOP_V), 'ng_tbv.v'))


# C4 (Zusammenbau C4.14; c4_naht.md §3.5, §6): VERSION 0x0006_0000, FEATURES genau 0x79B mit bzw. 0x783 ohne HNAP_DBG
# (+ Bit 9 stell); Kontextspeicher u_rx/u_ctx (ng_ctx_ram, 2048 x 36) = 2 RAMB36; stand_c4(): ng_stell.v neben TOP_V
VERSION_SOLL_C4 = '0x00060000'
FEATURES_C4_BIT = 9
FEATURES_SOLL_C4 = {True: 0x79B, False: 0x783}                  # HNAP_DBG != 0 / = 0
NG_RAMB_SOLL_C4 = {'u_rx/u_ctx': (2, 0)}
# ENTSCHEIDUNG C4 (Bau 2026-11-29 22:56): Im Sendetiefpass waehlt b_coef_r seit C4.9 zwischen Filter- und Pegeltafel; das
# Register liegt deshalb vor dem DSP in der Logik statt im B-Register (Funktion gleich). Zeitvorgabe eingehalten
# (WNS +0,202 ns, kein Pfad von u_lp unter den schlechtesten Setup-Pfaden).
NG_DSP_SOLL_C4 = {'u_tx/u_lp/d_p_r_reg': (1, 0, 1, 1)}
# Summen der Blockspeicher und DSP nach dem Routen für C4: nach dem ersten Bau C4 eintragen (Form wie SUMMEN_SOLL_C3).
# Bis dahin meldet d_summen beim Stand C4 FAIL mit den gemessenen Werten.
SUMMEN_SOLL_C4 = {'RAMB36/FIFO': 67, 'RAMB18': 18, 'DSPs': 48}   # Bau 2026-11-29 22:56: C3 + 2 RAMB36 (u_ctx)


def stand_c4():
    """C4.14: True, wenn der geprüfte Stand der NG-Module das Stellwerk ng_stell.v hat (Stand C4 und später)."""
    return os.path.exists(os.path.join(os.path.dirname(TOP_V), 'ng_stell.v'))


# C4q (Spitzenbegrenzung im Sender, 2026-12-03): VERSION bleibt 0x0006_0000, FEATURES genau 0xF9B mit bzw. 0xF83 ohne
# HNAP_DBG (+ Bit 11 spitze); ng_top/u_spitze (ng_spitze.v) bringt 3 Blockspeicher (Tafel, Kern, Verzögerung) und
# 6 Multiplizierer. stand_c4q(): ng_spitze.v neben TOP_V.
FEATURES_SOLL_C4Q = {True: 0xF9B, False: 0xF83}                 # HNAP_DBG != 0 / = 0
# Summen nach dem Routen: nach dem ersten Bau C4q eintragen; bis dahin meldet d_summen FAIL mit den gemessenen Werten.
SUMMEN_SOLL_C4Q = {'RAMB36/FIFO': 67, 'RAMB18': 21, 'DSPs': 54}   # Bau 2026-12-03: C4 + 3 RAMB18 und 6 DSP (u_spitze)


def stand_c4q():
    """C4q: True, wenn der geprüfte Stand der NG-Module die Spitzenbegrenzung ng_spitze.v hat."""
    return os.path.exists(os.path.join(os.path.dirname(TOP_V), 'ng_spitze.v'))


# C4r (Vorverzerrung im Sender, 2026-12-04; ng/fpga/c4r_naht.md §3, §4): VERSION bleibt 0x0006_0000, FEATURES genau 0x1F9B
# mit bzw. 0x1F83 ohne HNAP_DBG (+ Bit 12 vorverz); ng_top/u_vorverz (ng_vorverz.v) bringt 1 Blockspeicher (Tafel
# 512 x 32 = 1 RAMB18) und 5 DSP48 (ng/tb/vorverz/synth.txt, out of context). stand_c4r(): ng_vorverz.v neben TOP_V.
FEATURES_SOLL_C4R = {True: 0x1F9B, False: 0x1F83}               # HNAP_DBG != 0 / = 0
# Summen nach dem Routen: C4q + 1 RAMB18 und 5 DSP (u_vorverz); nach dem ersten Bau C4r bestätigen (d_summen meldet sonst
# FAIL mit den gemessenen Werten).
SUMMEN_SOLL_C4R = {'RAMB36/FIFO': 67, 'RAMB18': 22, 'DSPs': 59}


def stand_c4r():
    """C4r: True, wenn der geprüfte Stand der NG-Module die Vorverzerrung ng_vorverz.v hat."""
    return os.path.exists(os.path.join(os.path.dirname(TOP_V), 'ng_vorverz.v'))


def version_soll():
    """C2.17: (VERSION, FEATURES-Bits) des geprüften Stands – C2: 0x0004_0000 mit Bit 7 und 8, sonst C1; C3.19: C3
    0x0005_0000 mit Bit 7, 8 und 10; C4.14: C4 0x0006_0000 mit Bit 7, 8, 9 und 10."""
    if stand_c4():
        return (VERSION_SOLL_C4, (FEATURES_C1_BIT, FEATURES_C2_BIT, FEATURES_C4_BIT, FEATURES_C3_BIT))
    if stand_c3():
        return (VERSION_SOLL_C3, (FEATURES_C1_BIT, FEATURES_C2_BIT, FEATURES_C3_BIT))
    return (VERSION_SOLL_C2, (FEATURES_C1_BIT, FEATURES_C2_BIT)) if stand_c2() else (VERSION_SOLL, (FEATURES_C1_BIT,))


def ng_soll():
    """C2.17: (DSP-Soll, Blockspeicher-Soll, DSP-Teil, Flipflop-Teil) des geprüften Stands."""
    dsp, ramb, dteil, fteil = dict(NG_DSP_SOLL), dict(NG_RAMB_SOLL), NG_DSP_TEIL, NG_FF_TEIL
    if stand_c2():
        dsp.update(NG_DSP_SOLL_C2)
        ramb.update(NG_RAMB_SOLL_C2)
        dteil, fteil = dteil + NG_TEIL_C2, fteil + NG_TEIL_C2
    if stand_c3():
        ramb.update(NG_RAMB_SOLL_C3)
    if stand_c4():
        ramb.update(NG_RAMB_SOLL_C4)
        dsp.update(NG_DSP_SOLL_C4)
    return dsp, ramb, dteil, fteil
# Flipflops mit Speichernamen zaehlen nur in den NG-Modulen; Bestandsteile darin (ng_rx_slot: u_rb, u_ld, u_fft,
# u_cor, u_div; ng_ofdm_tx: u_fft) und die Freigabe-Flipflops von opt_design (cooolgate) sind ausgenommen
NG_FF_TEIL = ('u_rx/u_ngs/', 'u_rx/u_ngd/', 'u_rx/u_ngp/', 'u_rx/u_ngc/', 'u_tx/u_ngmap/', 'u_tx/u_ngofdm/',
              'u_tx/u_lp/', 'u_tx/u_coder/', 'u_tx/u_ctl/', 'u_ldpc_rom/', 'u_rx/u_ngw/')     # C1: + u_ngw
NG_FF_BESTAND = ('u_rx/u_ngs/u_rb/', 'u_rx/u_ngs/u_ld/', 'u_rx/u_ngs/u_fft/', 'u_rx/u_ngs/u_cor/',
                 'u_rx/u_ngs/u_div/', 'u_tx/u_ngofdm/u_fft/')
# C2.4, Rückweg (a) (ng/fpga/einbau_plan_c.md §5.2, §7 Nr. 3a): die fünf Rechenwerke des alten Zweigs in ng_rx_chain
# (Ringpuffer, Lader samt NCO, FFT, CORDIC, Teiler) entfallen, der alte Empfang rechnet auf denen von u_ngs. Hat der
# gebaute Stand den Rückweg (rueckweg_a: ng_rx_chain.v neben TOP_V instanziiert keins der fünf Module mehr unmittelbar),
# darf die Netzliste unter diesen Instanzen keine DSP-, Blockspeicher- oder Speicher-Flipflop-Zelle mehr nennen. Im
# Bau C1a lagen dort 5 DSP (u_cor 1, u_fft 2, u_ld 2), 1 RAMB36 (u_fft) und 2 RAMB18 (u_rb, u_ld)
# (ng/stand/c1a_bau/reports/ng_netz_impl.txt). Ohne Rückweg prüft diese Stelle nichts.
RUECKWEG_A_INST = ('u_rx/u_rb/', 'u_rx/u_ld/', 'u_rx/u_fft/', 'u_rx/u_cor/', 'u_rx/u_div/')
RUECKWEG_A_MODULE = ('hnap_rx_ringbuf', 'hnap_rx_load', 'hnap_fft64', 'hnap_cordic', 'hnap_divu')


def rueckweg_a():
    """True, wenn ng_rx_chain.v neben TOP_V den Rückweg (a) hat (keine eigene Instanz der fünf Rechenwerke)."""
    p = os.path.join(os.path.dirname(TOP_V), 'ng_rx_chain.v')
    if not os.path.exists(p):
        return False
    t = re.sub(r'//[^\n]*', '', rd(p))
    return not any(re.search(r'^\s*%s\b[^;]*?\bu_\w+\s*\(' % m, t, re.M | re.S) for m in RUECKWEG_A_MODULE)


def rueckweg_a_befund(d):
    """Zellen der mit Rückweg (a) entfallenen Instanzen in einem Netzlistenbefund (leer = in Ordnung)."""
    z = [c for c in list(d['dsp']) + [c for c, t in d['ramb']] + d['ffmem'] if c.startswith(RUECKWEG_A_INST)]
    return ['Rückweg (a): %d Zellen entfallener Instanzen (%s)' % (len(z), ', '.join(z[:4]))] if z else []


def ng_netz_lesen(path):
    """reports/ng_netz_*.txt: Zeilen 'DSP <zelle> A a B b M m P p', 'RAMB <zelle> <typ> DOA_REG x DOB_REG y',
    'LATCH n', 'FFMEM <zelle>'. Zellnamen relativ zu .../u_top/u_core/ (andere bleiben voll)."""
    d = {'dsp': {}, 'ramb': [], 'latch': None, 'ffmem': []}

    def rel(c):
        return c.split('/u_top/u_core/', 1)[1] if '/u_top/u_core/' in c else c
    for l in rd(path).splitlines():
        w = l.split()
        if len(w) == 10 and w[0] == 'DSP':
            d['dsp'][rel(w[1])] = tuple(int(w[i]) for i in (3, 5, 7, 9))
        elif len(w) == 7 and w[0] == 'RAMB':
            d['ramb'].append((rel(w[1]), w[2]))
        elif len(w) == 2 and w[0] == 'LATCH':
            d['latch'] = int(w[1])
        elif len(w) == 2 and w[0] == 'FFMEM':
            d['ffmem'].append(rel(w[1]))
    return d


def ng_netz_befund(d):
    """Liste der Abweichungen eines Netzlistenbefunds von den Sollwerten (leer = in Ordnung)."""
    bad = []
    dsp_soll, ramb_soll, dsp_teil, ff_teil = ng_soll()                     # C2.17: Sollwerte je Stand
    if d['latch'] is None or d['latch'] != 0:
        bad.append('Latches %s' % d['latch'])
    ist = {k: v for k, v in d['dsp'].items() if k.startswith(dsp_teil)}
    for k in sorted(set(ist) | set(dsp_soll)):
        if ist.get(k) != dsp_soll.get(k):
            bad.append('DSP %s ist %s soll %s' % (k, ist.get(k), dsp_soll.get(k)))
    for inst, (n36, n18) in sorted(ramb_soll.items()):
        g36 = sum(1 for c, t in d['ramb'] if c.startswith(inst + '/') and t.startswith('RAMB36'))
        g18 = sum(1 for c, t in d['ramb'] if c.startswith(inst + '/') and t.startswith('RAMB18'))
        if (g36, g18) != (n36, n18):
            bad.append('%s %d RAMB36 + %d RAMB18 soll %d + %d' % (inst, g36, g18, n36, n18))
    if not any(c.startswith(NG_BITMEM) for c, t in d['ramb']):                 # C1
        bad.append('%s nicht als Blockspeicher' % NG_BITMEM)
    ff = [c for c in d['ffmem'] if c.startswith(ff_teil) and not c.startswith(NG_FF_BESTAND)
          and 'cooolgate' not in c]
    if ff:
        bad.append('%d Flipflops mit Speichernamen (%s)' % (len(ff), ', '.join(ff[:4])))
    return bad


def rd(path):
    with open(path, errors='replace') as f:
        return f.read()


class Res:
    def __init__(self):
        self.items = []

    def add(self, grp, cid, crit, ok, meas, hard=True):
        self.items.append({'grp': grp, 'id': cid, 'kriterium': crit, 'ok': bool(ok), 'gemessen': meas,
                           'hart': hard})

    def failed(self):
        return [i for i in self.items if i['hart'] and not i['ok']]


# --------------------------------------------------------------------------------------------- Parser
def parse_summary(path):
    d = {}
    for line in rd(path).splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            d[k.strip()] = v.strip()
    return d


def parse_timing_summary(path):
    """Tabelle 'Design Timing Summary' aus report_timing_summary."""
    txt = rd(path)
    m = re.search(r'\|\s*Design Timing Summary\s*\n\|\s*-+\s*\n(.*?)\n\n\n', txt, re.S)
    if not m:
        return None
    lines = [l for l in m.group(1).splitlines() if l.strip()]
    hdr = None
    for i, l in enumerate(lines):
        if 'WNS(ns)' in l:
            hdr = i
            break
    if hdr is None or hdr + 2 >= len(lines):
        return None
    vals = lines[hdr + 2].split()
    keys = ['WNS', 'TNS', 'TNS_fail', 'TNS_total', 'WHS', 'THS', 'THS_fail', 'THS_total',
            'WPWS', 'TPWS', 'TPWS_fail', 'TPWS_total']
    if len(vals) < 12:
        return None
    out = {}
    for k, v in zip(keys, vals[:12]):
        try:
            out[k] = float(v) if '.' in v else int(v)
        except ValueError:
            out[k] = v
    out['met'] = 'All user specified timing constraints are met.' in txt
    return out


def parse_clock_summary(path):
    """Tabelle 'Clock Summary' (Name, Waveform, Period)."""
    txt = rd(path)
    m = re.search(r'\|\s*Clock Summary\s*\n\|\s*-+\s*\n(.*?)\n\n\n', txt, re.S)
    clocks = {}
    if not m:
        return clocks
    for l in m.group(1).splitlines():
        mm = re.match(r'^(\S+)\s+\{[^}]*\}\s+([0-9.]+)\s+([0-9.]+)', l)
        if mm:
            clocks[mm.group(1)] = float(mm.group(2))
    return clocks


def parse_cdc(path):
    """Zusammenfassungstabelle von report_cdc: Severity, Quelle, Ziel, Typ, Ausnahme, Endpunkte, Safe, Unsafe,
    Unknown, No ASYNC_REG."""
    rows = []
    for l in rd(path).splitlines():
        if not re.match(r'^(Critical|Warning|Info)\s', l):
            continue
        w = l.split()
        nums = w[-5:]
        if not all(re.match(r'^\d+$', x) for x in nums):
            continue
        rows.append({'severity': w[0], 'src': w[1], 'dst': w[2], 'text': ' '.join(w[3:-5]),
                     'endpoints': int(nums[0]), 'safe': int(nums[1]), 'unsafe': int(nums[2]),
                     'unknown': int(nums[3]), 'no_async': int(nums[4])})
    return rows


def parse_cdc_details(path):
    """report_cdc -details: Regeltabelle (ID, Schwere, Anzahl) und je Endpunkt (Quelltakt, Zieltakt, ID, Schwere,
    Ausnahme, Quelle, Ziel)."""
    rules = {}
    rows = []
    src = dst = None
    for l in rd(path).splitlines():
        m = re.match(r'^(CDC-\d+)\s+(Critical|Warning|Info)\s+(\d+)\s+(\S.*)$', l)
        if m:
            rules[(m.group(2), m.group(1))] = int(m.group(3))
            continue
        m = re.match(r'^Source Clock:\s*(\S+)', l)
        if m:
            src = m.group(1)
            continue
        m = re.match(r'^Destination Clock:\s*(\S+)', l)
        if m:
            dst = m.group(1)
            continue
        m = re.match(r'^\s*(\d+)\s+(CDC-\d+)\s+(Critical|Warning|Info)\s+(.+?)\s{2,}(\d+)\s{2,}(.+?)\s{2,}(\S+)\s+(\S+)\s*$',
                     l)
        if m:
            rows.append({'src_clk': src, 'dst_clk': dst, 'id': m.group(2), 'sev': m.group(3), 'exc': m.group(6),
                         'from': m.group(7), 'to': m.group(8)})
    return rules, rows


def parse_util_flat(path):
    """Zeilen '| Slice LUTs | used | fixed | prohibited | available | util% |' u. a."""
    out = {}
    for l in rd(path).splitlines():
        m = re.match(r'^\|\s*(Slice LUTs\*?|LUT as Logic|LUT as Memory|Slice Registers|Block RAM Tile|'
                     r'RAMB36/FIFO\*?|RAMB18|DSPs|Bonded IOB|BUFGCTRL|Register as Latch)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|'
                     r'\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([<0-9.]+)\s*\|', l)
        if m:
            name = m.group(1).rstrip('*')
            if name in out:
                continue
            out[name] = {'used': float(m.group(2)), 'avail': float(m.group(5)),
                         'pct': float(m.group(6).lstrip('<'))}
    return out


def parse_util_hier(path):
    """Hierarchische Tabelle: Instanz (mit Einrueckung), Modul, Total LUTs, Logic LUTs, LUTRAMs, SRLs, FFs,
    RAMB36, RAMB18, DSP Blocks."""
    rows = []
    hdr = None
    for l in rd(path).splitlines():
        if l.startswith('|') and 'Instance' in l and 'Module' in l:
            hdr = [c.strip() for c in l.strip('|').split('|')]
            continue
        if hdr and l.startswith('|') and not l.startswith('+'):
            cells = l.strip('\n').strip('|').split('|')
            if len(cells) != len(hdr):
                continue
            inst = cells[0].rstrip()
            depth = (len(inst) - len(inst.lstrip(' '))) // 2
            row = {'inst': inst.strip(), 'depth': depth, 'module': cells[1].strip()}
            ok = True
            for h, c in zip(hdr[2:], cells[2:]):
                try:
                    row[h] = int(c.strip())
                except ValueError:
                    ok = False
            if ok:
                rows.append(row)
    return hdr, rows


def snapshot(path):
    ent = {}
    for l in rd(path).splitlines():
        p = l.split('\t')
        if len(p) == 4:
            ent[p[0]] = (p[1], p[2], p[3])
    return ent


def owhw_params(comp):
    d = json.load(open(OWHW_BD))
    par = d['design']['components'][comp]['parameters']
    out = {}
    for k, v in par.items():
        val = v.get('value')
        if isinstance(val, list):
            val = ' '.join(val)
        out[k] = val
    return out


def kv_file(path):
    out = {}
    for l in rd(path).splitlines():
        if '=' in l:
            k, v = l.split('=', 1)
            out[k] = v
    return out


def hnap_top_rom_files():
    """ROM-Dateinamen aus der Parameterliste von ng/rtl/ng_top.v (Vorgaben; NG: vorher rtl/hnap_top.v)."""
    txt = rd(TOP_V)                                                         # NG
    head = txt.split(') (', 1)[0]
    return sorted(set(re.findall(r'parameter\s+\w+_FILE\s*=\s*"([^"]+)"', head)))


# Erwartete Treffer je CDC-Ausnahme: Registerbreiten aus ng/rtl/ng_top.v (NG; Plattformrand unveraendert aus
# rtl/hnap_top.v) und rtl/hnap_afifo.v (AW = 4 RX, 5 TX)
def expected_hits():
    txt = rd(TOP_V)                                                         # NG

    def width(name):
        m = re.search(r'reg\s*\[(\d+):0\]\s*[^;]*\b' + re.escape(name) + r'\b', txt)
        return int(m.group(1)) + 1 if m else 1
    m_rx = re.search(r'hnap_afifo\s*#\(\.W\((\d+)\),\s*\.AW\((\d+)\)\)\s*u_afifo_rx', txt)
    m_tx = re.search(r'hnap_afifo\s*#\(\.W\((\d+)\),\s*\.AW\((\d+)\)\)\s*u_afifo_tx', txt)
    wrx, awrx = int(m_rx.group(1)), int(m_rx.group(2))
    awtx = int(m_tx.group(2))
    e = {
        'u_afifo_rx/wr_gray_r_reg*': (awrx + 1, 0), 'u_afifo_rx/wr_gray_r1_r_reg*': (awrx + 1, awrx + 1),
        'u_afifo_rx/rd_gray_r_reg*': (awrx + 1, 0), 'u_afifo_rx/rd_gray_w1_r_reg*': (awrx + 1, awrx + 1),
        'u_afifo_rx/rd_data_reg*': (wrx, 0),
        'u_afifo_tx/wr_gray_r_reg*': (awtx + 1, 0), 'u_afifo_tx/wr_gray_r1_r_reg*': (awtx + 1, awtx + 1),
        'u_afifo_tx/rd_gray_r_reg*': (awtx + 1, 0), 'u_afifo_tx/rd_gray_w1_r_reg*': (awtx + 1, awtx + 1),
        'l_gray_r_reg*': (width('l_gray_r'), 0), 'c_gray_s1_r_reg*': (width('c_gray_s1_r'), width('c_gray_s1_r')),
        'l_snap_r_reg*': (width('l_snap_r'), 0), 'stat_strobe_r_reg*': (width('stat_strobe_r'), 0),
        'fr_s_r_reg': (1, 0), 'l_rst_sr_reg*': (width('l_rst_sr'), width('l_rst_sr')),
        'l_ack_sr_reg*': (width('l_ack_sr'), width('l_ack_sr')),
        'l_tog_ovf_r_reg': (1, 0), 'c_tog_ovf_sr_reg*': (width('c_tog_ovf_sr'), width('c_tog_ovf_sr')),
        'l_tog_unf_r_reg': (1, 0), 'c_tog_unf_sr_reg*': (width('c_tog_unf_sr'), width('c_tog_unf_sr')),
        'l_snap_tog_r_reg': (1, 0), 'c_snap_sr_reg*': (width('c_snap_sr'), width('c_snap_sr')),
    }
    return e


# --------------------------------------------------------------------------------------------- Pruefungen
def check(out, ow_before, ow_after, hnap_dbg, log, extra=None):
    r = Res()
    rep = os.path.join(out, 'reports')
    data = {}

    # ---- K1 Timing und Bitstrom
    summ = parse_summary(os.path.join(rep, 'summary.txt')) if os.path.exists(os.path.join(rep, 'summary.txt')) else {}
    data['summary'] = summ
    ts = None
    if os.path.exists(os.path.join(rep, 'impl_timing.rpt')):
        ts = parse_timing_summary(os.path.join(rep, 'impl_timing.rpt'))
    data['timing'] = ts
    if ts is None:
        r.add('K1', 'k1_timing_bericht', 'Timing-Bericht nach dem Routen lesbar', False, 'impl_timing.rpt fehlt/unlesbar')
    else:
        r.add('K1', 'k1_setup', 'kein negativer Setup-Slack (WNS >= 0, 0 verletzte Endpunkte)',
              ts['WNS'] >= 0 and ts['TNS_fail'] == 0,
              'WNS %.3f ns, TNS %.3f ns, verletzt %d von %d' % (ts['WNS'], ts['TNS'], ts['TNS_fail'], ts['TNS_total']))
        r.add('K1', 'k1_hold', 'kein negativer Hold-Slack (WHS >= 0, 0 verletzte Endpunkte)',
              ts['WHS'] >= 0 and ts['THS_fail'] == 0,
              'WHS %.3f ns, THS %.3f ns, verletzt %d von %d' % (ts['WHS'], ts['THS'], ts['THS_fail'], ts['THS_total']))
        r.add('K1', 'k1_pulsbreite', 'Pulsbreiten eingehalten (WPWS >= 0)', ts['WPWS'] >= 0 and ts['TPWS_fail'] == 0,
              'WPWS %.3f ns, verletzt %d' % (ts['WPWS'], ts['TPWS_fail']))
        r.add('K1', 'k1_alle_vorgaben', '"All user specified timing constraints are met."', ts['met'],
              'im Bericht' if ts['met'] else 'fehlt im Bericht')
    clocks = parse_clock_summary(os.path.join(rep, 'impl_timing.rpt')) if ts else {}
    data['clocks'] = clocks
    per = clocks.get('rx_clk')
    # NG (2026-11-27): rx_clk mit 16,276 ns (61,44 MHz) statt 4 ns, Begruendung in board/constraints/libresdr_hnap.xdc.
    # Soll aus der XDC-Zeile gelesen und gegen RX_CLK_SOLL_NS gestellt: der Bericht muss genau diese Periode zeigen.
    xdc = rd(os.path.join(FPGA, 'board', 'constraints', 'libresdr_hnap.xdc'))
    mx = re.search(r'^create_clock\s+-name\s+rx_clk\s+-period\s+([0-9.]+)\s+\[get_ports rx_clk_in_p\]', xdc, re.M)
    xper = float(mx.group(1)) if mx else None
    r.add('K1', 'k1_rx_clk_periode', 'create_clock rx_clk_in_p mit %.3f ns (NG; XDC-Zeile = Bericht, Betrieb 8,192 MHz)'
          % RX_CLK_SOLL_NS,
          per is not None and xper is not None and abs(per - RX_CLK_SOLL_NS) < 1e-6 and abs(xper - RX_CLK_SOLL_NS) < 1e-6,
          'XDC %s ns; Takte: ' % xper + ', '.join('%s %.3f ns' % (k, v) for k, v in sorted(clocks.items())))
    bit = os.path.join(out, 'hnap_libresdr.bit')
    files = {}
    for f in ('hnap_libresdr.bit', 'hnap_libresdr.bit.bin', 'hnap_libresdr.xsa'):
        p = os.path.join(out, f)
        files[f] = os.path.getsize(p) if os.path.exists(p) else 0
    r.add('K1', 'k1_bitstrom', 'Bitstrom, .bit.bin (bootgen) und .xsa geschrieben', all(v > 0 for v in files.values()),
          ', '.join('%s %d B' % (k, v) for k, v in files.items()))
    r.add('K1', 'k1_ergebnis', 'Bauskript endet mit result=bit_ok', summ.get('result') == 'bit_ok',
          'result=%s' % summ.get('result'))
    r.add('K1', 'k1_part', 'Part als Variable, Vorgabe xc7z020clg400-1', summ.get('part') == 'xc7z020clg400-1'
          and re.search(r'^set PART\s+xc7z020clg400-1\s*$',
                        rd(os.path.join(FPGA, 'board', 'scripts', 'build_hw.tcl')), re.M) is not None,
          'part=%s' % summ.get('part'))

    # ---- K2 CDC
    cdc_path = os.path.join(rep, 'cdc.rpt')
    if not os.path.exists(cdc_path):
        r.add('K2', 'k2_cdc_bericht', 'report_cdc geschrieben', False, 'cdc.rpt fehlt')
    else:
        rows = parse_cdc(cdc_path)
        data['cdc'] = rows
        crit = [x for x in rows if x['severity'] == 'Critical']
        r.add('K2', 'k2_cdc_bericht', 'report_cdc geschrieben und Zusammenfassung lesbar', len(rows) > 0,
              '%d Zeilen' % len(rows))
        r.add('K2', 'k2_cdc_kritisch', 'report_cdc ohne kritische Meldung (keine Zeile mit Severity Critical)',
              len(rows) > 0 and not crit,
              'Critical-Zeilen %d; ' % len(crit) + '; '.join(
                  '%s %s->%s %s: %d Endpunkte (safe %d, unsafe %d, unknown %d, no ASYNC_REG %d)' % (
                      x['severity'], x['src'], x['dst'], x['text'], x['endpoints'], x['safe'], x['unsafe'],
                      x['unknown'], x['no_async']) for x in rows))
        uns = sum(x['unsafe'] + x['unknown'] for x in rows)
        r.add('K2', 'k2_cdc_unsicher', 'keine unsicheren/unbekannten CDC-Endpunkte', len(rows) > 0 and uns == 0,
              'unsafe+unknown %d' % uns)
        det_path = os.path.join(rep, 'cdc_details.rpt')
        rules, drows = parse_cdc_details(det_path) if os.path.exists(det_path) else ({}, [])
        data['cdc_rules'] = {'%s %s' % k: v for k, v in sorted(rules.items())}
        critr = {k: v for k, v in rules.items() if k[0] == 'Critical'}
        r.add('K2', 'k2_cdc_regeln', 'report_cdc -details ohne Regel der Schwere Critical',
              os.path.exists(det_path) and len(rules) > 0 and not critr,
              ', '.join('%s %s x%d' % (k[1], k[0], v) for k, v in sorted(rules.items(), key=lambda x: int(x[0][1][4:])))
              or 'keine Regeltabelle')
        nrule = sum(rules.values())
        noexc = [x for x in drows if x['exc'] == 'None']
        ours = [x for x in drows if '/u_top/' in x['to']]
        data['cdc_rows_u_top'] = ours
        data['cdc_rows_n'] = len(drows)
        r.add('K2', 'k2_cdc_jeder_uebergang_benannt',
              'jeder CDC-Endpunkt traegt eine Ausnahme (kein "None"; ARCH §4.4: kein Uebergang, der synchron geprueft '
              'wird, kein set_clock_groups)', len(drows) > 0 and len(drows) == nrule and not noexc,
              '%d Endpunkte (Regeltabelle %d), davon hnap_top %d; ohne Ausnahme %d%s; Ausnahmen: %s' % (
                  len(drows), nrule, len(ours), len(noexc),
                  (' (' + ', '.join(x['from'] + '->' + x['to'] for x in noexc[:4]) + ')') if noexc else '',
                  ', '.join('%s %d' % (e, sum(1 for x in drows if x['exc'] == e))
                            for e in sorted(set(x['exc'] for x in drows)))))
    hits_path = os.path.join(rep, 'cdc_constraint_hits.txt')
    if os.path.exists(hits_path):
        hits = {}
        for l in rd(hits_path).splitlines():
            w = l.split()
            if len(w) >= 2:
                hits[w[0]] = (int(w[1]), int(w[2].split('=')[1]) if len(w) > 2 and w[2].startswith('async_reg=') else None,
                              ' '.join(w[2:]))
        exp = expected_hits()
        bad = []
        for k, (n, na) in exp.items():
            h = hits.get(k)
            if na:          # Ziel (erste Synchronisierstufe): genau die Registerbreite, alle mit ASYNC_REG
                if h is None or h[0] != n or h[1] != na:
                    bad.append('%s: erwartet %d/%d, gemessen %s' % (k, n, na, h[:2] if h else None))
            else:           # Quelle bzw. ungesynchronisiertes Ziel: Breite, Gray-MSB darf im Binaerregister liegen
                alt = {'u_afifo_rx/wr_gray_r_reg*': 'u_afifo_rx/wr_bin_r_reg*',
                       'u_afifo_rx/rd_gray_r_reg*': 'u_afifo_rx/rd_bin_r_reg*',
                       'u_afifo_tx/wr_gray_r_reg*': 'u_afifo_tx/wr_bin_r_reg*',
                       'u_afifo_tx/rd_gray_r_reg*': 'u_afifo_tx/rd_bin_r_reg*',
                       'l_gray_r_reg*': 'l_cnt_r_reg*'}.get(k)
                got = h[0] if h else 0
                if alt is None and got != n:
                    bad.append('%s: erwartet %d, gemessen %d' % (k, n, got))
                if alt is not None and not (n - 1 <= got <= n and hits.get(alt, (0,))[0] >= 1):
                    bad.append('%s: erwartet %d (oder %d + MSB in %s), gemessen %d' % (k, n, n - 1, alt, got))
        txm = hits.get('u_afifo_tx/RAMB', (0, None, ''))
        if txm[0] != 1 or 'RAMB18' not in txm[2]:
            bad.append('u_afifo_tx/RAMB: %s' % (txm,))
        rxm = hits.get('u_afifo_rx/DMEM', (0, None, ''))
        if rxm[0] < 1:
            bad.append('u_afifo_rx/DMEM: %s' % (rxm,))
        if hits.get('u_afifo_rx/mem_reg*', (0,))[0] < 1:
            bad.append('u_afifo_rx/mem_reg*: keine Zelle')
        r.add('K2', 'k2_ausnahmen_treffer',
              'jede benannte CDC-Ausnahme trifft genau die Register aus rtl/hnap_top.v/hnap_afifo.v '
              '(Breite, ASYNC_REG), TX-FIFO im RAMB18, RX-FIFO im verteilten RAM', not bad,
              '; '.join(bad) if bad else '%d Muster wie erwartet (z. B. l_gray_r %s, c_gray_s1_r %s, TX %s, RX %s)' % (
                  len(exp), hits.get('l_gray_r_reg*', ('?',))[0], hits.get('c_gray_s1_r_reg*', ('?', '?'))[:2],
                  txm[2], rxm[2]))
    else:
        r.add('K2', 'k2_ausnahmen_treffer', 'Trefferliste der CDC-Ausnahmen geschrieben', False, 'fehlt')
    ign = os.path.join(rep, 'exceptions_ignored.rpt')
    if os.path.exists(ign):
        t = rd(ign)
        ours = [l for l in t.splitlines() if 'u_top' in l]
        r.add('K2', 'k2_ausnahmen_wirksam', 'keine eigene Ausnahme von Vivado ignoriert (report_exceptions -ignored)',
              not ours, '%d Zeilen mit u_top' % len(ours))
    # Meldungen "keine Objekte" fuer Randbedingungen
    if log is not None:
        noobj = [l for l in re.findall(r'^(?:CRITICAL WARNING|WARNING): \[(?:Vivado 12-1008|Common 17-55|'
                                       r'Vivado 12-4739|Vivado 12-180|Vivado 12-1387|Constraints 18-402)\].*$',
                                       log, re.M) if 'libresdr_hnap.xdc' in l]
        r.add('K2', 'k2_randbedingungen_treffen', 'keine Zeile von libresdr_hnap.xdc ohne Objekt bzw. mit ungueltigem '
              'Start-/Endpunkt ([Vivado 12-1008/12-180/12-1387/12-4739], [Common 17-55], [Constraints 18-402])',
              not noobj, '%d Meldungen%s' % (len(noobj), (': ' + noobj[0][:160]) if noobj else ''))

    # ---- K3 Ressourcen
    uf = os.path.join(rep, 'impl_utilization.rpt')
    uh = os.path.join(rep, 'impl_utilization_hier.rpt')
    if os.path.exists(uf) and os.path.exists(uh):
        flat = parse_util_flat(uf)
        hdr, hier = parse_util_hier(uh)
        data['util_flat'] = flat
        data['util_hier_hdr'] = hdr
        data['util_hier'] = hier
        lut = flat.get('Slice LUTs', {})
        r.add('K3', 'k3_util_hier', 'report_utilization -hierarchical gelesen (Tabelle im Protokoll)', len(hier) > 10,
              '%d Zeilen' % len(hier))
        pct = lut.get('pct')
        lat = flat.get('Register as Latch')                                 # NG: Latches
        r.add('K3', 'd_latches', 'keine Latches (impl_utilization.rpt "Register as Latch" = 0)',
              lat is not None and lat['used'] == 0, 'Register as Latch %s' % (int(lat['used']) if lat else 'fehlt'))
        r.add('K3', 'k3_lut_anteil', 'LUT-Anteil bestimmt und gegen %.0f %%%% (LUT_LIMIT_PCT) gestellt; darueber waere Befund' % LUT_LIMIT_PCT,
              pct is not None, 'Slice LUTs %s von %s = %s %%%s' % (
                  int(lut.get('used', 0)), int(lut.get('avail', 0)), pct,
                  ' -> BEFUND (> %.0f %%)' % LUT_LIMIT_PCT if pct is not None and pct > LUT_LIMIT_PCT
                  else ' (unter %.0f %%)' % LUT_LIMIT_PCT))
        data['lut_befund'] = pct is not None and pct > LUT_LIMIT_PCT
    else:
        r.add('K3', 'k3_util_hier', 'Auslastungsberichte vorhanden', False, 'fehlen')

    # ---- K4 openwifi unveraendert
    if ow_before and ow_after and os.path.exists(ow_before) and os.path.exists(ow_after):
        a, b = snapshot(ow_before), snapshot(ow_after)
        diff = sorted(set(k for k in set(a) | set(b) if a.get(k) != b.get(k)))
        r.add('K4', 'k4_openwifi_unveraendert',
              'nichts unter /home/kevin/openwifi geschrieben (Pfad, mtime, ctime, Groesse vor/nach gleich)',
              len(a) > 0 and not diff, '%d Eintraege vorher, %d nachher, %d verschieden%s' % (
                  len(a), len(b), len(diff), (': ' + ', '.join(diff[:5])) if diff else ''))
    else:
        r.add('K4', 'k4_openwifi_unveraendert', 'Zeitstempelprobe vor/nach vorhanden', False, 'Probe fehlt')

    # ---- D Bauinhalt gegen die Quellen
    ps7p = os.path.join(rep, 'ps7_config.txt')
    if os.path.exists(ps7p):
        ist = kv_file(ps7p)
        ref = owhw_params('sys_ps7')
        bad = []
        for k, v in ref.items():
            soll = PS7_DEV.get(k, v)
            if ist.get(k) != soll:
                bad.append('%s ist %r soll %r' % (k, ist.get(k), soll))
        r.add('D', 'd_ps7', 'sys_ps7: alle %d Parameter aus system.bd:407-1331 (inkl. PCW_ACT_*) gleich, ausser den '
              'vier Abweichungen IRQ_F2P_MODE=DIRECT, M_AXI_GP1/S_AXI_ACP/S_AXI_HP3=0' % len(ref), not bad,
              '; '.join(bad[:8]) if bad else '%d gleich, 4 Abweichungen wie festgelegt (APU %s MHz, FCLK0 %s, FCLK1 %s, '
              'DDR %s MHz)' % (len(ref) - 4, ist.get('PCW_ACT_APU_PERIPHERAL_FREQMHZ'),
                               ist.get('PCW_ACT_FPGA0_PERIPHERAL_FREQMHZ'), ist.get('PCW_ACT_FPGA1_PERIPHERAL_FREQMHZ'),
                               ist.get('PCW_UIPARAM_ACT_DDR_FREQ_MHZ')))
    adp = os.path.join(rep, 'ad9361_config.txt')
    if os.path.exists(adp):
        ist = kv_file(adp)
        ref = owhw_params('axi_ad9361')
        ref.update(AD9361_EXTRA)
        bad = ['%s ist %r soll %r' % (k, ist.get(k), v) for k, v in ref.items() if ist.get(k) != v]
        r.add('D', 'd_ad9361', 'axi_ad9361_0: Parameter aus system.bd:1463-1518 plus USE_SSI_CLK/IODELAY_CTRL/'
              'DELAY_REFCLK_FREQUENCY (D07 §9.2)', not bad, '; '.join(bad) if bad else '%d gleich' % len(ref))
    amp = os.path.join(rep, 'addr_map.txt')
    if os.path.exists(amp):
        segs = {}
        for l in rd(amp).splitlines():
            w = l.split()
            if len(w) == 3:
                segs[w[0]] = (w[1], w[2])
        hn = [v for k, v in segs.items() if 'hnap_top_0' in k]
        ad = [v for k, v in segs.items() if 'axi_ad9361_0' in k]
        ok = hn == [ADDR['hnap']] and ad == [ADDR['ad9361']] and len(segs) == 2
        r.add('D', 'd_adressen', 'hnap_top 0x43C0_0000/256 KiB, axi_ad9361 0x7902_0000/64 KiB (ARCH §6.2, D07 §9.2)',
              ok, '; '.join('%s %s %s' % (k, v[0], v[1]) for k, v in sorted(segs.items())))
    hcp = os.path.join(rep, 'hnap_config.txt')
    if os.path.exists(hcp):
        ist = kv_file(hcp)
        r.add('D', 'd_hnap_dbg', 'Modulreferenz hnap_top_0 mit HNAP_DBG = %s' % hnap_dbg,
              ist.get('HNAP_DBG') == str(hnap_dbg), 'HNAP_DBG=%s VERSION=%s' % (ist.get('HNAP_DBG'), ist.get('VERSION')))
    # C1: VERSION der Modulreferenz (gebaut) und FEATURES aus ng_core.v neben TOP_V (mit --ng-stand der gebaute Stand)
    # C2.17: Sollwerte je Stand (version_soll): C2 VERSION 0x0004_0000, FEATURES Bit 7 und 8
    if os.path.exists(hcp):
        ist = kv_file(hcp)
        feat = None
        v_soll, f_bits = version_soll()
        core = os.path.join(os.path.dirname(TOP_V), 'ng_core.v')
        if os.path.exists(core):
            m = re.search(r"localparam\s*\[31:0\]\s*FEATURES\s*=\s*\(HNAP_DBG\s*!=\s*0\)\s*\?\s*32'h([0-9A-Fa-f_]+)"
                          r"\s*:\s*32'h([0-9A-Fa-f_]+)", rd(core))
            if m:
                feat = int(m.group(1 if str(hnap_dbg) != '0' else 2).replace('_', ''), 16)
        r.add('D', 'd_version', '%s: Modulreferenz hnap_top_0 mit VERSION = %s, FEATURES von ng_core mit Bit %s '
              '(7 Steuerworte, 8 Töne und HARQ, 9 stell, 10 c3; C3: genau 0x59B / 0x583; C4: genau 0x79B / 0x783; C4q: genau 0xF9B / 0xF83;'
              ' C4r: genau 0x1F9B / 0x1F83)'
              % ('C4' if stand_c4() else 'C3' if stand_c3() else ('C2' if stand_c2() else 'C1'), v_soll, ' und '.join(str(b) for b in f_bits)),
              ist.get('VERSION', '').lower() == v_soll.lower() and feat is not None
              and all((feat >> b) & 1 == 1 for b in f_bits)
              and (stand_c4() or not stand_c3() or feat == FEATURES_SOLL_C3[str(hnap_dbg) != '0'])
              and (not stand_c4() or feat == (FEATURES_SOLL_C4R if stand_c4r() else FEATURES_SOLL_C4Q if stand_c4q()
                                              else FEATURES_SOLL_C4)[str(hnap_dbg) != '0']),
              'VERSION=%s FEATURES=%s (HNAP_DBG %s, %s)' % (ist.get('VERSION'), '0x%02X' % feat if feat is not None
                                                           else 'nicht gefunden', hnap_dbg, core))
    # C2.17: Summen der Blockspeicher und DSP nach dem Routen (Naht §12: 81 RAMB36 + 25 RAMB18, 53 DSP)
    if stand_c2() and os.path.exists(os.path.join(rep, 'impl_utilization.rpt')):
        fl = parse_util_flat(os.path.join(rep, 'impl_utilization.rpt'))
        s_soll = (SUMMEN_SOLL_C4R if stand_c4r() else SUMMEN_SOLL_C4Q if stand_c4q() else SUMMEN_SOLL_C4) if stand_c4() \
            else SUMMEN_SOLL_C3 if stand_c3() else SUMMEN_SOLL_C2
        s_keys = s_soll if s_soll is not None else SUMMEN_SOLL_C3          # C4: Soll fehlt noch, Werte trotzdem messen
        ist_s = {k: int(fl[k]['used']) if k in fl else None for k in s_keys}
        r.add('D', 'd_summen', '%s: nach dem Routen %s' % (
              ('C4r' if stand_c4r() else 'C4q' if stand_c4q() else 'C4') if stand_c4() else 'C3' if stand_c3() else 'C2 (C2-Naht §12)',
              ', '.join('%s %d' % (k, v) for k, v in s_soll.items()) if s_soll is not None
              else 'Soll fehlt (SUMMEN_SOLL_C4 bzw. SUMMEN_SOLL_C4Q nach dem ersten Bau eintragen)'),
              s_soll is not None and ist_s == s_soll,
              ', '.join('%s %s' % (k, v) for k, v in ist_s.items()))
    nets_p = os.path.join(rep, 'bd_nets.txt')
    inets_p = os.path.join(rep, 'bd_intf_nets.txt')
    if os.path.exists(nets_p):
        nets = [set(l.split(': ', 1)[1].split()) for l in rd(nets_p).splitlines() if ': ' in l]

        def joined(*pins):
            return any(set(pins) <= n for n in nets)
        want = [
            ('FCLK0 an hnap clk, IP s_axi_aclk, Interconnect, GP0', ('/sys_ps7/FCLK_CLK0', '/hnap_top_0/clk',
             '/axi_ad9361_0/s_axi_aclk', '/axi_ic_ctrl/ACLK', '/sys_ps7/M_AXI_GP0_ACLK')),
            ('l_clk an IP clk und hnap l_clk (D07 §3.3)', ('/axi_ad9361_0/l_clk', '/axi_ad9361_0/clk',
                                                         '/hnap_top_0/l_clk')),
            ('FCLK1 an delay_clk', ('/sys_ps7/FCLK_CLK1', '/axi_ad9361_0/delay_clk')),
            ('irq_o an IRQ_F2P', ('/hnap_top_0/irq_o', '/sys_ps7/IRQ_F2P')),
            ('peripheral_aresetn an hnap rst_n', ('/sys_rstgen/peripheral_aresetn', '/hnap_top_0/rst_n')),
            ('adc_valid_i0', ('/axi_ad9361_0/adc_valid_i0', '/hnap_top_0/adc_valid_i0')),
            ('adc_data_i0', ('/axi_ad9361_0/adc_data_i0', '/hnap_top_0/adc_data_i0')),
            ('adc_data_q0', ('/axi_ad9361_0/adc_data_q0', '/hnap_top_0/adc_data_q0')),
            ('dac_valid_i0', ('/axi_ad9361_0/dac_valid_i0', '/hnap_top_0/dac_valid_i0')),
            ('dac_data_i0', ('/hnap_top_0/dac_data_i0', '/axi_ad9361_0/dac_data_i0')),
            ('dac_data_q0', ('/hnap_top_0/dac_data_q0', '/axi_ad9361_0/dac_data_q0')),
            ('up_enable/up_txnrx als Stifte', ('/axi_ad9361_0/up_enable', 'port:up_enable')),
            ('ptt_o als Stift', ('/hnap_top_0/ptt_o', 'port:ptt_o')),
        ]
        bad = [w[0] for w in want if not joined(*w[1])]
        if os.path.exists(inets_p):
            inets = [set(l.split(': ', 1)[1].split()) for l in rd(inets_p).splitlines() if ': ' in l]
            for name, pins in [('GP0 -> S00_AXI', ('/sys_ps7/M_AXI_GP0', '/axi_ic_ctrl/S00_AXI')),
                               ('M00_AXI -> hnap s_axi', ('/axi_ic_ctrl/M00_AXI', '/hnap_top_0/s_axi')),
                               ('M01_AXI -> axi_ad9361 s_axi', ('/axi_ic_ctrl/M01_AXI', '/axi_ad9361_0/s_axi'))]:
                if not any(set(pins) <= n for n in inets):
                    bad.append(name)
        else:
            bad.append('bd_intf_nets.txt fehlt')
        r.add('D', 'd_netze', 'Takt-, Reset-, Interrupt-, Daten- und AXI-Netze des Block-Designs wie ARCH §6.2/D07 §9.3',
              not bad, ', '.join(bad) if bad else '%d Netze und 3 AXI-Verbindungen wie verlangt' % len(want))
    # ROM-Dateien
    if log is not None:
        read_ok = set(re.findall(r"\[Synth 8-3876\] \$readmem data file '([^']+)' is read successfully", log))
        fail = re.findall(r'\[Synth 8-4445\].*', log)
        soll = hnap_top_rom_files()
        missing = [f for f in soll if f not in read_ok]
        r.add('D', 'd_rom_dateien', 'alle ROM-Dateien der Parameter von ng_top gelesen ([Synth 8-3876]), kein '
              '[Synth 8-4445]', not missing and not fail and len(soll) > 0,
              '%d Soll-Dateien, gelesen %d, fehlend %s, 8-4445: %d' % (len(soll), len(read_ok), missing, len(fail)))
        # NG: keine Tafel mit lauter Nullen - jede gelesene Datei (Pfad aus reports/rom_files.txt) enthaelt mindestens
        # einen Wert ungleich 0; dazu jede gelesene Datei auch als Memory File eingetragen
        rf = os.path.join(rep, 'rom_files.txt')
        pfade = {os.path.basename(p): p for p in rd(rf).split()} if os.path.exists(rf) else {}
        null, fremd, worte = [], [], {}
        for f in sorted(read_ok):
            p = pfade.get(f)
            if p is None or not os.path.exists(p):
                fremd.append(f)
                continue
            w = re.findall(r'\b[0-9A-Fa-f]+\b', re.sub(r'//[^\n]*', '', rd(p)))
            worte[f] = len(w)
            if not any(int(x, 16) for x in w):
                null.append(f)
        r.add('D', 'd_rom_nicht_null', 'jede gelesene ROM-Datei als Memory File eingetragen und nicht nur aus Nullen',
              bool(read_ok) and not null and not fremd,
              '%d Dateien, %d Worte; nur Nullen: %s; ohne Eintrag: %s' % (len(worte), sum(worte.values()), null or '-',
                                                                         fremd or '-'))
        bb = summ.get('blackboxes')
        r.add('D', 'd_blackbox', 'keine Black Box in der Netzliste', bb == '0', 'blackboxes=%s' % bb)
    # NG (Stand M2): Netzlistenbefund des NG-Teils nach der Synthese und nach dem Routen (build_hw.tcl ng_netz_bericht)
    teile, ok_nn = [], True
    for st in ('synth', 'impl'):
        p = os.path.join(rep, 'ng_netz_%s.txt' % st)
        if not os.path.exists(p):
            ok_nn = False
            teile.append('%s: ng_netz_%s.txt fehlt' % (st, st))
            continue
        dd = ng_netz_lesen(p)
        bad = ng_netz_befund(dd)
        if rueckweg_a():                                                    # C2.4
            bad += rueckweg_a_befund(dd)
        data['ng_netz_' + st] = {'dsp': dd['dsp'], 'latch': dd['latch'], 'ffmem': dd['ffmem'][:50],
                                 'ramb': len(dd['ramb']), 'befund': bad}
        ok_nn = ok_nn and not bad
        teile.append('%s: %s' % (st, '; '.join(bad[:6]) if bad else
                                 '%d DSP gesamt, davon %d im NG-Teil wie Soll; %d Blockspeicher; Latches %d; '
                                 'Speicher als Flipflops im NG-Teil 0%s' % (
                                     len(dd['dsp']), sum(1 for k in dd['dsp'] if k.startswith(ng_soll()[2])),
                                     len(dd['ramb']), dd['latch'],
                                     '; Rückweg (a): keine Zelle unter u_rx/u_rb, u_ld, u_fft, u_cor, u_div'
                                     if rueckweg_a() else '')))
    r.add('D', 'd_ng_netz', 'NG-Teil nach Synthese und nach dem Routen: 0 Latches, kein Speicher als Flipflops, '
          'DSP-Register (A/B/M/P) und Blockspeicher je Instanz wie in ng/tb/schlitz_synth und ng/tb/ldpc_synth '
          '(%s)' % ('C2: Decoder mit H = 8, Tonerkennung u_ngt mit einem DSP ohne Blockspeicher' if stand_c2()
                    else 'Decoder mit H = 1'), ok_nn, ' | '.join(teile))
    # Portliste Stellvertreter <-> erzeugte Huelle
    gen = os.path.join(out, 'vivado', 'hnap_libresdr.gen', 'sources_1', 'bd', 'hnap_system', 'hdl',
                       'hnap_system_wrapper.v')
    stub = os.path.join(FPGA, 'tb', 'ap41', 'stub', 'hnap_system_wrapper.v')
    if os.path.exists(gen):
        def ports(path):
            t = rd(path)
            t = re.sub(r'//.*', '', t)
            hdr = t.split(');', 1)[0]
            ps = {}
            for m in re.finditer(r'\b(input|output|inout)\s+(?:wire\s+)?(\[[^\]]+\])?\s*(\w+)', t):
                ps[m.group(3)] = (m.group(1), (m.group(2) or '').replace(' ', ''))
            return ps
        pg, ps_ = ports(gen), ports(stub)
        diff = sorted(set(k for k in set(pg) | set(ps_) if pg.get(k) != ps_.get(k)))
        r.add('D', 'd_huelle_ports', 'Portliste des Stellvertreters (tb/ap41/stub) = erzeugte hnap_system_wrapper.v',
              not diff and len(pg) > 0, '%d Ports, Unterschiede %s' % (len(pg), diff))
    if extra:
        for it in extra:
            r.add(*it)
    return r, data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--log', default=None)
    ap.add_argument('--ow-before', default=None)
    ap.add_argument('--ow-after', default=None)
    ap.add_argument('--hnap-dbg', default='1')
    ap.add_argument('--json', default=None)
    a = ap.parse_args()
    log = rd(a.log) if a.log and os.path.exists(a.log) else None
    r, data = check(a.out, a.ow_before, a.ow_after, a.hnap_dbg, log)
    for i in r.items:
        print('%s %s %s %s' % (i['grp'], 'PASS' if i['ok'] else ('FAIL' if i['hart'] else 'INFO'), i['id'],
                               i['gemessen']))
    if a.json:
        with open(a.json, 'w') as f:
            json.dump({'items': r.items, 'data': data}, f, indent=1, default=str)
    nf = len(r.failed())
    print('AP41_CHECK %s failed=%d of %d' % ('PASS' if nf == 0 else 'FAIL', nf, len(r.items)))
    return 0 if nf == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
