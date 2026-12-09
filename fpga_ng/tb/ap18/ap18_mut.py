#!/usr/bin/env python3
"""ap18_mut.py - AP-18 Negativproben: erzeugt eine gezielt verfaelschte Kopie von rtl/hnap_demap_soft.v.

    ap18_mut.py list                    Namen und Stimulus-Satz je Mutation ("<name> <satz> <art>")
    ap18_mut.py <name> <quelle> <ziel>  schreibt die Mutation; Exit 1, wenn das Muster nicht genau einmal vorkommt
Art "data": muss im Datenvergleich (tb_ap18) auffallen; Art "const": muss in tb_ap18_const auffallen.
"""
import sys

MUT = [
    # name, satz, art, alt, neu
    ('qpsk_order', 'edge', 'data', "qn     = sq_step ? q_r : i_r;", "qn     = sq_step ? i_r : q_r;"),
    ('qpsk_div5', 'rand_qpsk', 'data', "* 25'd1639;", "* 25'd1638;"),
    ('qpsk_bias', 'edge', 'data', "u_r <= 22'sd162560 - n29;", "u_r <= 22'sd162559 - n29;"),
    ('dmin_start4', 'rand_qam16', 'data', "DMIN_START = 46'd8 << 40;", "DMIN_START = 46'd4 << 40;"),
    ('hard_as_min', 'rand_qam256', 'data', "if (hard_d || (d_r < dmin1_r[j]))", "if (d_r < dmin1_r[j])"),
    ('bias128', 'edge', 'data', "2'd1:    bias = 60'd127 << 48;", "2'd1:    bias = 60'd128 << 48;"),
    ('th_ge', 'rand_qam64', 'data', "if (n > f_th(mod, k[3:0]))", "if (n >= f_th(mod, k[3:0]))"),
    ('lce126', 'edge', 'data', "(last_r && lce_r) ? 8'd127 : o_val;", "(last_r && lce_r) ? 8'd126 : o_val;"),
    ('lce_off', 'edge', 'data', "(last_r && lce_r) ? 8'd127 : o_val;", "o_val;"),
    ('last_gt', 'edge', 'data', "(prod_nx >= {1'b0, nsoft_r});", "(prod_nx > {1'b0, nsoft_r});"),
    ('clamp36', 'edge', 'data', "DCLAMP = 47'sd1 << 40;", "DCLAMP = 47'sd1 << 36;"),
    ('drop_le', 'edge', 'data', "if (wa_r < nsoft_r) begin", "if (wa_r <= nsoft_r) begin"),
    ('kg99', 'edge', 'data', "{{4{d3[43]}}, d3} + {d3, 4'd0};", "{{4{d3[43]}}, d3} + {d3[42:0], 5'd0};"),
    ('nb_n3', 'rand_qam256', 'data', "default: nb_sel = nb256_r[7:0];", "default: nb_sel = nb256_r[15:8];"),
    ('bit_order', 'edge', 'data', "if (sc_r[7-j]) begin", "if (sc_r[j]) begin"),
    ('gray_off', 'rand_qam16', 'data', "f_axis = b ^ {1'b0, b[3:1]};", "f_axis = b;"),
    ('trunc_shift', 'rand_qam64', 'data', "2'd2:    vsh = {2'd0, v[59:46]};", "2'd2:    vsh = {3'd0, v[59:47]};"),
    ('th_lsb', 'rand_qam256', 'data', "6'h3a: f_th = 16'sh0eb9;", "6'h3a: f_th = 16'sh0eba;"),
    ('lvl_lsb', 'dem_qam64', 'data', "6'h22: f_lvl = 22'sh3d87f9;", "6'h22: f_lvl = 22'sh3d87f8;"),
    ('c_th', '-', 'const', "6'h12: f_th = 16'sh143d;", "6'h12: f_th = 16'sh143c;"),
    ('c_lvl', '-', 'const', "6'h3f: f_lvl = 22'sh0622bf;", "6'h3f: f_lvl = 22'sh0622be;"),
    ('c_lsq', '-', 'const', "6'h10: f_lsq = 41'h0e666746d61;", "6'h10: f_lsq = 41'h0e666746d60;"),
]

if __name__ == '__main__':
    a = sys.argv
    if len(a) == 2 and a[1] == 'list':
        for m in MUT:
            print(m[0], m[1], m[2])
    elif len(a) == 4:
        m = [x for x in MUT if x[0] == a[1]]
        if len(m) != 1:
            sys.exit('ap18_mut: unbekannte Mutation ' + a[1])
        s = open(a[2]).read()
        if s.count(m[0][3]) != 1:
            sys.exit('ap18_mut: Muster von %s kommt %d-mal vor' % (a[1], s.count(m[0][3])))
        open(a[3], 'w').write(s.replace(m[0][3], m[0][4]))
    else:
        sys.stderr.write(__doc__)
        sys.exit(2)
