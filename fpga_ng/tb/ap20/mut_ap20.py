#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mut_ap20.py - Mutationstest fuer hnap_tx_coder.v / hnap_mapper.v (tb/ap20).

    mut_ap20.py <fpga> <build> <bericht>

Jede Mutation ersetzt genau eine Textstelle im RTL (die Stelle muss genau einmal vorkommen),
uebersetzt beide Testbenches damit und faehrt
  - tb_ap20 mit dl_mix, ul_mix, ul_rach, synth_dl0, synth_ul0 (Ablauf .seq, dichteste Folge) und
    synth_dl0, synth_ul0 (Ablauf .ovl),
  - tb_ap20_misc (gerichtete Pruefungen, Goldens).
"Erkannt" = mindestens ein Lauf endet mit Exit-Code != 0 oder mindestens ein Dateivergleich
(ap20_cmp.py gegen die Solldateien aus <build>/sets) schlaegt fehl. Alle Laeufe werden gefahren
(kein Abbruch beim ersten Fund), damit sichtbar ist, ob ein Fehler auch in den Vektorlaeufen
auffaellt oder nur in den gerichteten Pruefungen. Das unveraenderte RTL muss alle Laeufe bestehen.
Bericht: je Zeile "<name> <erkannt 0|1> <fundstellen> <davon_laeufe> <erste fundstellen>", Kopfzeile
"# mutanten=<n> erkannt=<k> ungueltig=<u> erkannt_durch_vektorlaeufe=<v>". Exit-Code 0, wenn das
Skript durchlief.
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

RUNS = [('dl_mix', 'seq'), ('ul_mix', 'seq'), ('ul_rach', 'seq'), ('synth_dl0', 'seq'), ('synth_ul0', 'seq'),
        ('synth_dl0', 'ovl'), ('synth_ul0', 'ovl')]
STAGES = ['s0', 's1', 's2', 's3', 'len', 's4', 'cnt', 's5', 'cell', 'seq']

C = 'hnap_tx_coder.v'
M = 'hnap_mapper.v'
MUTS = [
    ('c01_dlctrl_nibbles_vertauscht', C, "hdr_r <= src_assign; ",
     "hdr_r <= {src_assign[35:32], src_assign[39:36], src_assign[31:0]}; "),
    ('c02_syncinfo_ohne_scrambler', C, "hdr_r <= {24'd0, src_syncinfo}; crc_r <= 1'b1; scr_r <= 1'b1;",
     "hdr_r <= {24'd0, src_syncinfo}; crc_r <= 1'b1; scr_r <= 1'b0;"),
    ('c03_rach_mit_scrambler', C, "hdr_r <= {24'd0, src_rach};     crc_r <= 1'b1; scr_r <= 1'b0;",
     "hdr_r <= {24'd0, src_rach};     crc_r <= 1'b1; scr_r <= 1'b1;"),
    ('c04_ulctrl_crc_von_der_pl', C, "hdr_r <= {16'd0, src_ulctrl};   crc_r <= 1'b0;",
     "hdr_r <= {16'd0, src_ulctrl};   crc_r <= 1'b1;"),
    ('c05_dlctrl_ohne_crc_byte', C, "crc_r <= 1'b1; scr_r <= 1'b1; nlast_r <= 9'd5;",
     "crc_r <= 1'b1; scr_r <= 1'b1; nlast_r <= 9'd4;"),
    ('c06_punktierung_invertiert', C, ".punct     (data_r & mcs_r[0]),", ".punct     (data_r & ~mcs_r[0]),"),
    ('c07_lsb_zuerst', C, "sh_r  <= {sh_r[6:0], 1'b0};", "sh_r  <= {sh_r[0], sh_r[7:1]};"),
    ('c08_scrambler_ohne_init', C, ".init      (byte_take & first),\n        .en ", ".init      (1'b0),\n        .en "),
    ('c09_crc_ohne_init', C, ".init       (byte_take & first),", ".init       (1'b0),"),
    ('c10_ohne_interleaver', C, "{1'b0, slot_r[0], ilv_tab}", "{1'b0, slot_r[0], w_idx_r[11:0]}"),
    ('c11_ulctrl_slot_adresse', C, "wire        ctl_u   = (kind_r == K_ULCTRL) & slot_r[0];",
     "wire        ctl_u   = 1'b0;"),
    ('c12_tbs_mcs5', C, "3'd5:    tbs = 9'd282;", "3'd5:    tbs = 9'd281;"),
    ('c13_crc_ueber_ein_byte_mehr', C, ".byte_valid (byte_take & crc_r & ~crc_byte),",
     ".byte_valid (byte_take & crc_r & ~first),"),
    ('c14_txmem_paritaet', C, "assign txm_par  = par_r;", "assign txm_par  = ~par_r;"),
    ('c15_txmem_slot', C, "assign txm_slot = slot_r;", "assign txm_slot = {slot_r[0], slot_r[1]};"),
    ('c16_eine_datenbank', C, "{1'b0, slot_r[0], ilv_tab}", "{1'b0, 1'b0, ilv_tab}"),
    ('c17_mcs7_angenommen', C, "wire job_bad  = (job_kind > K_RACH) || (job_data && (job_mcs == 3'd7));",
     "wire job_bad  = (job_kind > K_RACH);"),
    ('c18_syncinfo_bereich_wie_dlctrl', C, ": {1'b1, 2'b00, kind_r, ctl_u, w_idx_r[6:0]};",
     ": {1'b1, 2'b00, (kind_r == K_SYNCINFO) ? K_DLCTRL : kind_r, ctl_u, w_idx_r[6:0]};"),
    ('c19_bytes_txmem_ein_byte_frueher', C, "assign txm_idx  = idx_r;", "assign txm_idx  = idx_r + 9'd1;"),
    ('m01_ohne_auffuellung', M, "sidx_r <= {sidx_r[6:0], br_bit & ~rd_z_r};", "sidx_r <= {sidx_r[6:0], br_bit};"),
    ('m02_auffuellung_ein_bit_spaeter', M, "rd_z_r     <= (bpos_r >= nbit_c);", "rd_z_r     <= (bpos_r > nbit_c);"),
    ('m03_lsb_zuerst', M, "sidx_r <= {sidx_r[6:0], br_bit & ~rd_z_r};",
     "sidx_r <= {br_bit & ~rd_z_r, sidx_r[7:1]};"),
    ('m04_mcs5_504_zellen', M, "ncell_c = 10'd503;", "ncell_c = 10'd504;"),
    ('m05_mcs1_504_zellen', M, "ncell_c = 10'd500;", "ncell_c = 10'd504;"),
    ('m06_dlctrl_64_zellen', M, "ncell_c = 10'd56;", "ncell_c = 10'd64;"),
    ('m07_ulctrl_slot_adresse', M, "wire        ctl_u = (kind_r == K_ULCTRL) & sl_r;", "wire        ctl_u = 1'b0;"),
    ('m08_i_gleich_q', M, "cell_i     <= w_rom[39:20];", "cell_i     <= w_rom[19:0];"),
    ('m09_eine_zelle_zu_viel', M, "(cnt_r < ncell_c);", "(cnt_r <= ncell_c);"),
    ('m10_kein_ruecksetzen', M, "if (sym_first) begin", "if (1'b0) begin"),
    ('m11_pilot_plaetze_belegt', M, "(cm_cls == C_DATA)", "(cm_cls != 2'd0)"),
    ('m12_sym_en_ignoriert', M, "wire take_cell = st_scan & en_r &", "wire take_cell = st_scan &"),
    ('m13_bin_start_1', M, "                bin_r     <= 6'd0;\n                sym_ncell",
     "                bin_r     <= 6'd1;\n                sym_ncell"),
    ('m14_qam16_rom_adresse', M, "rom_qam16[sidx_r[3:0]];", "rom_qam16[{sidx_r[1:0], sidx_r[3:2]}];"),
    ('m15_eine_datenbank', M, "{1'b0, sl_r, bpos_r[11:0]}", "{1'b0, 1'b0, bpos_r[11:0]}"),
    ('m16_kein_sym_ovr', M, "sym_ovr    <= sym_start & ~st_idle;", "sym_ovr    <= 1'b0;"),
    ('m17_ovr_auftrag_angenommen', M, "if (st_idle & sym_start) begin", "if (sym_start) begin"),
    ('m18_qam64_statt_qam256', M, "(mod_c == 2'd2) ? w_qam64 : w_qam256;", "(mod_c == 2'd2) ? w_qam64 : w_qam64;"),
    ('m19_dlctrl_wie_syncinfo_bereich', M, ": {1'b1, 2'b00, kind_r, ctl_u, bpos_r[6:0]};",
     ": {1'b1, 2'b00, (kind_r == K_DLCTRL) ? 3'd2 : kind_r, ctl_u, bpos_r[6:0]};"),
]

RTL_OTHERS = ['hnap_conv_enc.v', 'hnap_crc_liquid.v', 'hnap_scrambler.v', 'hnap_ilv_rom.v', 'hnap_cellmap.v',
              'hnap_symtab.v', 'hnap_txmem.v', 'hnap_usertab.v', 'hnap_irq.v', 'hnap_axil_regs.v']


def sh(cmd, **kw):
    return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw).returncode


def run_variant(fpga, build, name, repl):
    rtl = os.path.join(fpga, 'rtl')
    tbd = os.path.join(fpga, 'tb', 'ap20')
    com = os.path.join(fpga, 'tb', 'common')
    sets = os.path.join(build, 'sets')
    d = os.path.join(build, 'mut', name)
    os.makedirs(d, exist_ok=True)
    srcs = []
    for f in (C, M):
        s = open(os.path.join(rtl, f)).read()
        if repl is not None and repl[0] == f:
            if s.count(repl[1]) != 1:
                return name, -1, ['stelle_%d_mal' % s.count(repl[1])]
            s = s.replace(repl[1], repl[2])
        p = os.path.join(d, f)
        open(p, 'w').write(s)
        srcs.append(p)
    others = [os.path.join(rtl, f) for f in RTL_OTHERS]
    par = ['-P', 'tb_ap20.ROM_DIR="%s/rom/"' % rtl, '-P', 'tb_ap20.CROM_DIR="%s/rom/"' % rtl]
    vvp = os.path.join(d, 'tb.vvp')
    if sh(['iverilog', '-g2001', '-o', vvp] + par + [os.path.join(tbd, 'tb_ap20.v'),
          os.path.join(com, 'hnap_tb_strobe.v'), os.path.join(com, 'axil_bfm.v')] + srcs + others) != 0:
        return name, 1, ['uebersetzung']
    mvvp = os.path.join(d, 'misc.vvp')
    mpar = ['-P', 'tb_ap20_misc.ROM_DIR="%s/rom/"' % rtl, '-P', 'tb_ap20_misc.CROM_DIR="%s/rom/"' % rtl]
    if sh(['iverilog', '-g2001', '-o', mvvp] + mpar + [os.path.join(tbd, 'tb_ap20_misc.v')] + srcs + others) != 0:
        return name, 1, ['uebersetzung_misc']
    hits = []
    try:
        if sh(['vvp', '-n', mvvp, '+out=%s' % os.path.join(d, 'misc.rpt')], timeout=60) != 0:
            hits.append('misc:exit')
    except subprocess.TimeoutExpired:
        hits.append('misc:zeitueberschreitung')
    for s, mode in RUNS:
        out = os.path.join(d, '%s.%s' % (s, mode))
        try:
            rc = sh(['vvp', '-n', vvp, '+ops=%s.%s.ops' % (os.path.join(sets, s), mode), '+out=%s' % out,
                     '+pace=0', '+ovl=%d' % (mode == 'ovl')], timeout=300)
        except subprocess.TimeoutExpired:
            hits.append('%s.%s:zeitueberschreitung' % (s, mode))
            continue
        if rc != 0:
            hits.append('%s.%s:exit' % (s, mode))
        for st in STAGES:
            if mode == 'ovl' and st == 's3':
                continue
            exp = '%s.%s.exp' % (os.path.join(sets, s), st)
            empty = os.path.getsize(exp) == 0
            rpt = out + '.' + st + ('.empty.rpt' if empty else '.rpt')
            cmd = [sys.executable, os.path.join(tbd, 'ap20_cmp.py'), '%s.%s.out' % (out, st), exp, rpt]
            if st == 's5':
                cmd.append(os.path.join(sets, s) + '.s5.mask')
            if sh(cmd) != 0:
                hits.append('%s.%s:%s' % (s, mode, st))
    return name, (1 if hits else 0), hits


def main(a):
    fpga, build, rpt = a[1], a[2], a[3]
    jobs = [('orig', None)] + [(m[0], (m[1], m[2], m[3])) for m in MUTS]
    with ThreadPoolExecutor(max_workers=min(16, os.cpu_count() or 4)) as ex:
        res = list(ex.map(lambda j: run_variant(fpga, build, j[0], j[1]), jobs))
    muts = [r for r in res if r[0] != 'orig']
    runs = lambda h: [x for x in h if not x.startswith('misc:')] if isinstance(h, list) else []
    with open(rpt, 'w') as f:
        f.write('# mutanten=%d erkannt=%d ungueltig=%d erkannt_durch_vektorlaeufe=%d\n'
                % (len(muts), sum(1 for r in muts if r[1] == 1), sum(1 for r in muts if r[1] < 0),
                   sum(1 for r in muts if runs(r[2]))))
        f.write('# Spalten: name erkannt fundstellen(gesamt) davon_laeufe erste_fundstellen\n')
        for name, k, where in res:
            lst = where if isinstance(where, list) else [where]
            if name == 'orig':
                f.write('orig %d %d %d %s\n' % (1 if k == 0 else 0, len(lst), len(runs(lst)), ';'.join(lst) or '-'))
            else:
                f.write('%s %d %d %d %s\n' % (name, k, len(lst), len(runs(lst)), ';'.join(lst[:6]) or '-'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
