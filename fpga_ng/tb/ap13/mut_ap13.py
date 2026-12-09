#!/usr/bin/env python3
"""mut_ap13.py - Mutationstest fuer tb/ap13 (Kriterium M).

Jede Mutation aendert genau eine Stelle von rtl/hnap_cellmap.v bzw. rtl/hnap_symtab.v (in
einer Kopie unter <build>/mut/<id>/, die Originale bleiben unberuehrt). Die Testbenches
werden mit der Kopie neu uebersetzt und mit denselben Soll-Dateien gefahren wie in
run_ap13.sh. Eine Mutation gilt als erkannt, wenn mindestens ein Lauf mit Exit-Code != 0
endet. Der unveraenderte Entwurf ("orig") muss alle Laeufe bestehen.

Aufruf: mut_ap13.py <fpga-wurzel> <build> <bericht>
Bericht: je Zeile "<id> <erkannt 0|1> <ebene_a 0|1> <erkennende Laeufe>"; ebene_a = 1, wenn
ein Lauf ausser "truth" (Zusatz-Soll-Tabelle) die Mutation erkennt.
Exit-Code 0 nur, wenn orig alles besteht und jede Mutation erkannt wird.
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

CM = "hnap_cellmap.v"
ST = "hnap_symtab.v"

# (id, datei, [(alt, neu), ...])
MUTS = [
    ("c01_null_ab_21", CM, [("(bin >= 6'd20)", "(bin >= 6'd21)")]),
    ("c02_null_bis_42", CM, [("(bin <= 6'd43)", "(bin <= 6'd42)")]),
    ("c03_pilot_46_nach_47", CM, [("6'd46:   pidx = 3'd0;", "6'd47:   pidx = 3'd0;")]),
    ("c04_pilot_17_nach_18", CM, [("6'd17:   pidx = 3'd7;", "6'd18:   pidx = 3'd7;")]),
    ("c05_pidx_46_51_getauscht", CM, [("6'd46:   pidx = 3'd0;", "6'd46:   pidx = 3'd1;"),
                                      ("6'd51:   pidx = 3'd1;", "6'd51:   pidx = 3'd0;")]),
    ("c06_pidx_2_vor_46", CM, [("6'd46:   pidx = 3'd0;", "6'd46:   pidx = 3'd4;"),
                               ("6'd2:    pidx = 3'd4;", "6'd2:    pidx = 3'd0;")]),
    ("c07_pilotregel_invertiert", CM, [("cls_c = epilot ? C_PILOT : C_DATA;", "cls_c = epilot ? C_DATA : C_PILOT;")]),
    ("c08_nur_pilot_ohne_pilotbit", CM, [("if (sc_type == SC_PILOT && epilot)", "if (sc_type == SC_PILOT)")]),
    ("c09_dlctrl_kein_kanal", CM, [("(etype == T_DLCTRL) || ", "")]),
    ("c10_syncinfo_kein_kanal", CM, [("(etype == T_SYNCINFO) ||", "")]),
    ("c11_ulctrl_kein_kanal", CM, [("(etype == T_ULCTRL) || ", "")]),
    ("c12_ra_req_kein_kanal", CM, [(" || (etype == T_RA_REQ)", "")]),
    ("c13_s0b_keine_praeambel", CM, [("(etype == T_S0A) || (etype == T_S0B)", "(etype == T_S0A)")]),
    ("c14_s1_mit_s0_belegung", CM, [("if (s1_word[1])", "if (s0_word[1])")]),
    ("c15_ndata_vertauscht", CM, [("(epilot ? 6'd32 : 6'd40)", "(epilot ? 6'd40 : 6'd32)")]),
    ("c16_leer_als_kanal", CM, [("wire is_chan = (etype == T_DATA)", "wire is_chan = (etype == 4'd0) || (etype == T_DATA)")]),
    ("c17_ptt_mark_als_nur_pilot", CM, [("else if (etype == T_NUR_PILOT) begin",
                                         "else if (etype == T_NUR_PILOT || etype == 4'd10) begin")]),
    ("c18_nur_pilot_mit_daten", CM, [("            if (sc_type == SC_PILOT && epilot)\n                cls_c = C_PILOT;",
                                      "            if (sc_type == SC_PILOT && epilot)\n                cls_c = C_PILOT;\n"
                                      "            else if (sc_type == SC_DATA)\n                cls_c = C_DATA;")]),
    ("c19_pilotbit_falsche_stelle", CM, [("wire       epilot = ent[5];", "wire       epilot = ent[4];")]),
    ("s01_tx_rolle_invertiert", ST, [("{role_ue,  (tx_sf == 3'd0), tx_sym}", "{~role_ue, (tx_sf == 3'd0), tx_sym}")]),
    ("s02_rx_rolle_invertiert", ST, [("{~role_ue, (rx_sf == 3'd0), rx_sym}", "{role_ue, (rx_sf == 3'd0), rx_sym}")]),
    ("s03_tx_sf0_nur_2bit", ST, [("(tx_sf == 3'd0)", "(tx_sf[1:0] == 2'd0)")]),
    ("s04_rx_sf0_bei_sf1", ST, [("(rx_sf == 3'd0)", "(rx_sf == 3'd1)")]),
    ("s05_rx_liest_tx_adresse", ST, [("rx_ent <= mem[rx_addr];", "rx_ent <= mem[tx_addr];")]),
    ("s06_wstrb1_ignoriert", ST, [("xb_wstrb[1] ? xb_wdata[11:8] : h_old_r[11:8]", "xb_wstrb[0] ? xb_wdata[11:8] : h_old_r[11:8]")]),
    ("s07_wstrb0_ignoriert", ST, [("xb_wstrb[0] ? xb_wdata[7:0]  : h_old_r[7:0]", "xb_wdata[7:0]")]),
    ("s08_bereich_512", ST, [("(xb_addr[9:8] == 2'b00)", "(xb_addr[9] == 1'b0)")]),
    ("s09_obere_bits_gespiegelt", ST, [("{20'd0, h_old_r}", "{xb_wdata[31:12], h_old_r}")]),
    ("s10_tx_pilot_feld", ST, [("assign tx_pilot    = tx_ent[5];", "assign tx_pilot    = tx_ent[4];")]),
    ("s11_rx_last_feld", ST, [("assign rx_last     = rx_ent[2];", "assign rx_last     = rx_ent[3];")]),
    ("s12_tx_valid_bei_rx_req", ST, [("tx_valid <= tx_req;", "tx_valid <= tx_req | rx_req;")]),
    ("s13_rx_ent_ohne_req", ST, [("        if (rx_req)\n            rx_ent <= mem[rx_addr];", "        rx_ent <= mem[rx_addr];")]),
    ("s14_schreiben_ohne_we", ST, [("h_busy_r && xb_sel && xb_we && h_inrange", "h_busy_r && xb_sel && h_inrange")]),
    ("s15_reset_loescht_ent_nicht", ST, [("            tx_ent <= 12'd0;\n", "")]),
    ("s16_lesen_ausserhalb_alias", ST, [("(!xb_we && h_inrange) ? {20'd0, h_old_r}", "(!xb_we) ? {20'd0, h_old_r}")]),
]


def main():
    if len(sys.argv) != 4:
        sys.stderr.write(__doc__)
        return 2
    fpga, build, report = sys.argv[1:]
    rtl = fpga + "/rtl"
    tb = fpga + "/tb/ap13"
    com = fpga + "/tb/common"
    rom = rtl + "/rom"
    axr = [rtl + "/hnap_axil_regs.v", rtl + "/hnap_irq.v", rtl + "/hnap_txmem.v", rtl + "/hnap_usertab.v"]
    src = {CM: open(rtl + "/" + CM).read(), ST: open(rtl + "/" + ST).read()}

    def one(mut):
        mid, fname, repl = mut
        d = "%s/mut/%s" % (build, mid)
        os.makedirs(d, exist_ok=True)
        files = {}
        for name in (CM, ST):
            text = src[name]
            if name == fname:
                for old, new in repl:
                    if text.count(old) != 1:
                        return mid, None, "Ersetzungsstelle nicht eindeutig: %r" % old
                    text = text.replace(old, new)
                if text == src[name]:
                    return mid, None, "Mutation aendert nichts"
            files[name] = "%s/%s" % (d, name)
            with open(files[name], "w") as f:
                f.write(text)
        log = open(d + "/log.txt", "w")

        def sh(args):
            return subprocess.call(args, cwd=rom, stdout=log, stderr=subprocess.STDOUT)

        cmp_v = com + "/hnap_tb_cmp.v"
        builds = [
            ("occ", [tb + "/tb_ap13.v", files[ST], files[CM], com + "/hnap_tb_strobe.v", cmp_v]),
            ("grid", [tb + "/tb_ap13_grid.v", files[ST], files[CM], cmp_v]),
            ("rw", [tb + "/tb_ap13_rw.v", files[ST], cmp_v]),
            ("axi", [tb + "/tb_ap13_axi.v", files[ST]] + axr + [com + "/axil_bfm.v", cmp_v]),
        ]
        for name, srcs in builds:
            if sh(["iverilog", "-g2001", "-o", "%s/%s.vvp" % (d, name)] + srcs) != 0:
                return mid, None, "Uebersetzung %s fehlgeschlagen" % name
        runs = []
        b = build
        for s, nsf, ul, stale in (("dl_mix", 16, 0, 0), ("ul_mix", 16, 1, 1), ("ul_rach", 1, 1, 0)):
            for port in (0, 1):
                runs.append(("occ_%s_p%d" % (s, port),
                             ["vvp", "-n", d + "/occ.vvp", "+act=%s/%s.act.hex" % (b, s), "+nsf=%d" % nsf,
                              "+ul=%d" % ul, "+port=%d" % port, "+stale=%d" % stale,
                              "+occ_exp=%s/%s.occ.hex" % (b, s)]))
        grid = ["vvp", "-n", d + "/grid.vvp", "+cell_exp=%s/cell.hex" % b, "+cnt_exp=%s/cnt.hex" % b,
                "+bord_exp=%s/bord.hex" % b, "+pord_exp=%s/pord.hex" % b, "+pre_exp=%s/pre.hex" % b]
        # Ebene A allein: die Soll-Tabelle wird ausgeblendet (Maske 0, Wortzahl bleibt geprueft)
        runs.append(("grid", grid + ["+truth_exp=%s/truth.hex" % b, "+truth_mask=0"]))
        runs.append(("truth", grid + ["+truth_exp=%s/truth.hex" % b]))
        runs.append(("rw", ["vvp", "-n", d + "/rw.vvp", "+pat=%s/pat.hex" % b, "+q=%s/q.hex" % b,
                            "+oor=%s/oor.hex" % b, "+rd_exp=%s/rd.hex" % b, "+lk_exp=%s/lk.hex" % b]))
        runs.append(("axi", ["vvp", "-n", d + "/axi.vvp", "+pat=%s/pat.hex" % b, "+axi_exp=%s/axi.hex" % b]))
        killers = [name for name, args in runs if sh(args) != 0]
        log.close()
        return mid, killers, ""

    with ThreadPoolExecutor(max_workers=max(1, min(8, (os.cpu_count() or 2)))) as ex:
        res = list(ex.map(one, [("orig", None, [])] + MUTS))

    bad = 0
    n_a = 0
    with open(report, "w") as f:
        for mid, killers, err in res:
            if killers is None:
                f.write("%s FEHLER %s\n" % (mid, err))
                bad += 1
            elif mid == "orig":
                f.write("orig %d - %s\n" % (0 if killers else 1, ",".join(killers) or "alle_bestanden"))
                bad += 1 if killers else 0
            else:
                a = 1 if any(k != "truth" for k in killers) else 0
                n_a += a
                f.write("%s %d %d %s\n" % (mid, 1 if killers else 0, a, ",".join(killers) or "-"))
                bad += 0 if killers else 1
        f.write("# mutationen=%d nicht_erkannt_oder_fehler=%d erkannt_durch_ebene_a=%d nur_soll_tabelle=%d\n"
                % (len(MUTS), bad, n_a, len(MUTS) - n_a))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
