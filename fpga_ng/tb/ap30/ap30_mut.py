#!/usr/bin/env python3
"""ap30_mut.py - Negativproben fuer AP-30: schreibt eine gezielt verfaelschte Kopie.

  ap30_mut.py list                       Namen aller Mutanten, je Zeile "<name> <ziel>"
  ap30_mut.py <name> <quelldatei> <zieldatei>

ziel = afifo | rx | tx | rom (welche Quelldatei gemeint ist und welche Testbench die
Mutation erkennen muss). Exit-Code 3, wenn die zu ersetzende Stelle nicht genau einmal
vorkommt (die Probe waere dann wirkungslos).
"""
import sys

RND_OLD = "            if (a[33])\n                rnd_bias = rnd_bias + $signed(m);\n"
SAT_OLD = "shift_sat = {1'b1, 16'h7fff};"
SAT_NEW = "shift_sat = {1'b0, 16'h7fff};"

MUT = {
    # hnap_afifo
    'fifo_full_ohne_invertierung': ('afifo',
        "{~rd_gray_w2_r[AW:AW-1], rd_gray_w2_r[AW-2:0]}", "rd_gray_w2_r"),
    'fifo_empty_aus_altem_zeiger': ('afifo',
        "empty_r      <= (rd_gray_n == wr_gray_r2_r);", "empty_r      <= (rd_gray_r == wr_gray_r2_r);"),
    'fifo_schreiben_trotz_full': ('afifo',
        "if (wr_acc)\n            mem[", "if (wr_en)\n            mem["),
    'fifo_level_ohne_gray2bin': ('afifo',
        "assign wr_level = wr_bin_r - gray2bin(rd_gray_w2_r);", "assign wr_level = wr_bin_r - rd_gray_w2_r;"),
    'fifo_rd_data_haelt_nicht': ('afifo',
        "else if (rd_acc)\n            rd_data <=", "else\n            rd_data <="),
    'fifo_binaerzeiger': ('afifo',
        "wire [AW:0] wr_gray_n = wr_bin_n ^ {1'b0, wr_bin_n[AW:1]};", "wire [AW:0] wr_gray_n = wr_bin_n;"),
    'fifo_full_haengt': ('afifo',
        "full_r       <= (wr_gray_n == full_cmp);", "full_r       <= full_r | (wr_gray_n == full_cmp);"),
    # hnap_rate_rx
    'rx_rundung_abwaerts': ('rx', RND_OLD, ""),
    'rx_sat_flag': ('rx', SAT_OLD, SAT_NEW),
    'rx_vorgeschichte_nicht_geloescht': ('rx',
        "b_mask_r  <= (a_j_r >= nv_lat_r);", "b_mask_r  <= 1'b0;"),
    # c[128] = 0: erst das Weglassen von c[127] aendert das Ergebnis
    'rx_127_abgriffe': ('rx',
        "wire              a_last  = (a_j_r == NTAP - 8'd1);", "wire              a_last  = (a_j_r == NTAP - 8'd3);"),
    'rx_shift_nicht_gelatcht': ('rx',
        "wire [16:0] out_i = shift_sat(rnd_i_r, sh_lat_r);", "wire [16:0] out_i = shift_sat(rnd_i_r, shift);"),
    # hnap_rate_tx
    'tx_rundung_abwaerts': ('tx', RND_OLD, ""),
    'tx_sat_flag': ('tx', SAT_OLD, SAT_NEW),
    'tx_vorgeschichte_nicht_geloescht': ('tx',
        "b_mask_r  <= (a_k_r >= nv_lat_r);", "b_mask_r  <= 1'b0;"),
    'tx_phase_15_abgriffe': ('tx',
        "(a_k_r == 5'd16) : (a_k_r == 5'd15);", "(a_k_r == 5'd16) : (a_k_r == 5'd14);"),
    'tx_phasenfolge': ('tx',
        "a_c_r <= {5'd0, a_p_r} + 8'd1;", "a_c_r <= {5'd0, a_p_r} + 8'd2;"),
}

# Koeffizienten-ROM: Index -> neuer Wert (hex)
ROM = {
    'rom_c0_plus1': (0, 1),
    'rom_c1_plus1': (1, 1),
    'rom_c37_plus1': (37, 1),
    'rom_c64_minus1': (64, -1),
    'rom_c127_plus1': (127, 1),
    'rom_c128_plus1': (128, 1),
}


def main():
    if sys.argv[1] == 'list':
        for k in MUT:
            print(k, MUT[k][0])
        for k in ROM:
            print(k, 'rom')
        return 0
    name, src, dst = sys.argv[1:4]
    text = open(src).read()
    if name in MUT:
        _, old, new = MUT[name]
        if text.count(old) != 1:
            sys.stderr.write('ap30_mut: Stelle fuer %s kommt %d-mal vor\n' % (name, text.count(old)))
            return 3
        text = text.replace(old, new)
    elif name in ROM:
        idx, delta = ROM[name]
        lines = text.split('\n')
        n = -1
        done = False
        for i, line in enumerate(lines):
            if line.strip() and not line.startswith('//'):
                n += 1
                if n == idx:
                    lines[i] = '%04x' % ((int(line, 16) + delta) & 0xffff)
                    done = True
        if not done:
            return 3
        text = '\n'.join(lines)
    else:
        sys.stderr.write('ap30_mut: unbekannt: %s\n' % name)
        return 3
    open(dst, 'w').write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
