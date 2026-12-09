// ng_ofdm_tx.v - OFDM-Sender des HNAP-NG-Datenschlitzes: Zellen -> IFFT-Eingang (Referenz, Piloten, Nullplaetze)
//                -> IFFT (hnap_fft64) -> s16 mit Schutzzeit und Fenster W1, Ausgabe je tb_stb
//
// Vorbild fpga/rtl/hnap_ofdm_tx.v (Symbol-Auftrag je Periode, Zellenfenster, zwei Ausgabebaenke, Ausgabe 3 Takte nach
// tb_stb); geaendert sind Raster, Referenz- und Pilotwerte und die Ausgabe (Fenster W1). Praeambeln, die Pilot-PN
// (hnap_mseq) und compat_tx_wrap gibt es hier nicht: gebaut ist nur der Datenschlitz (Festlegung (3)).
//
// Bitgenau nach ng/sim/schlitz_fest.py, Schritte S2 bis S4 (Sender.raster, ifft, fenster):
//   * IFFT-Eingang X[k], k = 0...63 (FFT-Folge), je Komponente s20.8 in I16-Einheiten, E = EINHEIT = 316 312:
//       Typ 11 NG_REF:  gerader Traeger j (ng_cellmap, PILOT mit pilot_idx = j): (+-E, +-E) nach schlitz_ref.hex[j]
//                       (Bit 0 = 1: Realteil -E, Bit 1 = 1: Imaginaerteil -E); alle anderen Plaetze 0.
//       Typ 12 NG_DATA: Pilot p (Traeger -17, -6, +6, +17): (+-E, 0) nach schlitz_pilot.hex[m] Bit p (1 = negativ),
//                       m = Zahl der seit dem letzten NG_REF angenommenen NG_DATA-Auftraege (0...12, haelt bei 12);
//                       die 40 DATA-Plaetze: die Zelle vom Mapper; alle uebrigen Plaetze 0.
//       C1: Art-Bits job_ent[1:0] != 0 (Steuerbereich, ng/fpga/c1_naht.md §1 Nr. 2, §3; ng_tx_ctl gibt Art != 0 nur
//       C1: als Art 1 an Typ 11/12 weiter): Typ 12 = Steuerelement SE: Pilotzeile = slot-Feld job_ent[7:6] (SE 0, 1, 2
//       C1: -> schlitz_pilot.hex Zeile 0, 1, 2) statt m, der Zähler m bleibt unberührt; Zellen wie NG_DATA (ng_cellmap
//       C1: wertet die Art nicht aus). Typ 11 = SREF: wie NG_REF (Referenz, m = 0, tx_first an n = 0).
//       C3: Art 2 (Systemblock) und Art 3 (Anfrage) wie Art 0 (ng/fpga/c3_naht.md §7): Typ 11 = Referenz (m = 0,
//       C3: tx_first), Typ 12 = Blocksymbol mit Pilotzeile m und den Zellen von ng_mapper. Nur Art 1 nimmt die
//       C3: Pilotzeile aus dem slot-Feld (vorher: jede Art != 0; ng_tx_ctl gab bis C2 nur Art 1 weiter, also gleich).
//       C2: Typ 13 NG_TON (Tonsymbol T1/T2 des UE, ng/fpga/c2_naht.md §2.1, §2.4, §3.3; ng/sim/ton_fest.py S-T1 … S-T3):
//       C2: n = Zahl der gesetzten Bits von job_ton plus job_sr. Bei job_send = 0, n = 0 oder n > 8 Nullsymbol wie
//       C2: jeder andere Typ. Sonst Platz b (Tafelwort w = schlitz_ton.hex[b]) gesetzt, wenn w[7] und (w[5:0] < 8 und
//       C2: job_ton[w[5:0]] oder job_sr und w[5:0] = job_srton): X[b] = (A_n, A_n) mit A_n = Tafelwort 64 + n (s22 mit
//       C2: 8 Bruchbits, A_1 = 1 483 635 > 2^20, deshalb ist der Eingang der IFFT hier 22 bit breit; alle anderen
//       C2: Werte werden vorzeichenrichtig erweitert, also unverändert), alle übrigen Plätze 0 (keine Piloten). Kein
//       C2: Zellenfenster; Referenz, Pilotzähler m und tx_first bleiben unberührt; Takte wie NG_REF (554). ng_cellmap
//       C2: bleibt unverändert (Naht §0 Nr. 2): sie liefert für Typ 13 überall NULL, die Vorbelegung schreibt die Töne
//       C2: selbst. FESTLEGUNG: das Tafelwort des nächsten Vorbelegungsplatzes wird einen Takt vorher gelesen und der
//       C2: Treffer registriert (th_r), damit Tafel und Vergleich nicht im Weg Zustand -> f_re_r liegen.
//       Jeder der 64 Plaetze wird je IFFT-Symbol genau einmal geschrieben (hnap_fft64 hat keinen Loescheingang).
//   * IFFT: hnap_fft64 #(DW = 27, INVERSE = 1, TWF = 18) unveraendert aus fpga/rtl, x[n] = sum X[k] e^{+j2pi kn/64}.
//   * Ausgang je Abtastwert n = 0...67 der Symbolperiode (x = x[(n + 60) mod 64], Schutzzeit = letzte 4 Werte):
//       n = 1...67:  I16 = sat16(trunc0(x[(n + 60) mod 64], 8))
//       n = 0:       win_en = 1 (Fenster W1): I16 = sat16(trunc0(x_p[60] + x_{p-1}[0], 9))  (halbe Summe mit dem
//                    Auslauf des vorigen Symbols; ein vorher nicht gesendetes Symbol zaehlt als 0)
//                    win_en = 0: wie n = 1...67 (nur Schutzzeit, Vorgabe des Bestands)
//       Nullsymbol (kein Symbol, job_send = 0 oder anderer Typ): alle Werte 0 bis auf n = 0, das bei win_en = 1 den
//       Auslauf sat16(trunc0(x_{p-1}[0], 9)) des vorigen Symbols traegt. Ohne neues sym_start nach n = 67 folgt
//       einmal der Auslauf (tx_n = 68), danach Nullwerte.
//     trunc0 = Abschneiden zur Null (wie hnap_ofdm_tx), Saettigung auf s16; tx_sat = 1, wenn I oder Q begrenzt wurde.
//     Ein Schlitz allein ergibt so 14 * 68 + 1 = 953 Werte (schlitz_fest.Sender.fenster); zwei Schlitze unmittelbar
//     nacheinander verschmelzen am Uebergang (Wert 0 des zweiten Referenzsymbols enthaelt den Auslauf des ersten).
//
// Symbol-Auftrag (wie hnap_ofdm_tx, Typ "VR"): job_valid/job_ready, job_ent[11:0] (Eintrag nach hnap_symtab,
//   Typ in [11:8]), job_send, job_cells; C2: job_ton[7:0], job_sr, job_srton[5:0] (nur Typ 13, gelten mit job_valid).
//   job_ready = 1 nur im Ruhezustand ohne wartendes fertiges Symbol (haengt nur
//   von Registern ab). Zeitvertrag: der Auftrag fuer Symbol p + 1 wird in der Periode p angenommen und muss vor dem
//   sym_start von p + 1 fertig sein; ein bei sym_start noch laufender Auftrag wird verworfen (err_underrun),
//   gesendet wird dann ein Nullsymbol.
// Zellen (Typ "V", von ng_mapper): cell_valid, cell_bin[5:0], cell_i/q[19:0] s20.8, cell_end (= sym_done) wie
//   hnap_ofdm_tx: angenommen nur auf einem DATA-Platz eines NG_DATA-Symbols, der noch keine Zelle hat, im Fenster
//   vom Takt nach der Annahme eines Auftrags mit job_cells = 1 bis einschliesslich cell_end; sonst err_cell.
//   Nach cell_end schreibt das Modul in Platzfolge (i + 32) mod 64 alle Plaetze ohne Zelle (Referenz, Piloten, 0).
// Ausgabe: tb_stb mit sym_start (gilt im Takt von tb_stb) beginnt eine Symbolperiode; tx_stb genau 3 Takte nach
//   jedem tb_stb, tx_i/tx_q/tx_sat/tx_n/tx_first stehen bis zum naechsten tx_stb. tx_first = 1 beim Abtastwert n = 0
//   eines NG_REF-Symbols (erster Wert eines Schlitzes). play_ng = 1, solange ein NG-Symbol ausgegeben wird.
//
// Takte je Auftrag (Annahme -> job_done): Zellenfenster + 1 + 64 (Vorbelegen) + 1 + 486 (IFFT bis done) + 1; ohne
//   Zellen (NG_REF) 554; NG_DATA mit ng_mapper ohne Wartetakte am Biteingang 554 + 5 + 40 * (Qm + 2) = 719 / 799 /
//   879 / 959 Takte fuer Qm 2 / 4 / 6 / 8 (gemessen in ng/tb/tx_slot, ergebnis.txt). Budget: ein Symbol = 68 Abtastwerte
//   >= 8 704 Takte (CPS_MIN = 128): hoechstens 11,0 % ohne, 12,5 % mit zufaelligen Luecken am Biteingang.
// Ausgabestufen: tb_stb (Takt T) -> n, Bank, tail; T + 1: Puffer lesen (Adresse direkt aus Registern), Fenstersumme;
//   T + 2: Rundung, Saettigung, Auswahl; T + 3: tx_stb.
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context in ng_tx_slot, nach Verdrahtung bei 10 ns;
//   ng/tb/tx_slot/ergebnis.txt, Abschnitt Synthese): ohne hnap_fft64 509 LUT (80 als LUT-RAM), 356 FF, 1 RAMB18
//   (Ausgabepuffer 2 x 64 x 33), 0 DSP; hnap_fft64 373 LUT, 355 FF, 1 RAMB36, 4 DSP. Schlechtester eigener Weg
//   +2,184 ns (Vorbelegen: Zustand -> f_im_r, 7 Logikstufen); der Weg im unveraenderten hnap_fft64 +1,532 ns.
//   C2 (Schätzung, Rechenweg: Bauteile gezählt, nicht synthetisiert): Tontafel 64 x 7 bit als LUT-ROM 7, Amplituden
//   10 x 22 bit 22, Zahl der Töne 6, Treffer (8:1-Auswahl, 6-bit-Vergleich) 6, zweiter Eingang der Vorbelegung und
//   zwei Bit mehr je Komponente 46 -> rund 90 LUT; Register 8 + 1 + 6 + 22 + 1 + 1 + 4 = 43 FF.
// C2: Tafel TON_FILE = schlitz_ton.hex (ng/fpga/c2_naht.md §2.1; Generator ng/rtl/gen/ton_rom.py aus ton_fest.py):
//   80 Worte x 24 bit; Wort b = 0 … 63 (FFT-Platz): [7] Träger gültig, [5:0] Tonnummer t; Wort 64 + n (n = 0 … 8):
//   TON_AMP[n] in [21:0]; Rest 0. Fehlt die Datei, bleibt die Tafel 0 (dann sendet ein Tonsymbol nur Nullen).
// C4.9: Typ 14 NG_SOND (Sondiersymbol des UE, ng/fpga/c4_naht.md §2.2, §5.1, §17 B23): mit job_send das Referenzsymbol
//   des Typs 11 (ng_cellmap bekommt den Eintrag mit Typ 11, gleiche Zellen und Werte aus schlitz_ref.hex, gleiche
//   Formung), aber ohne tx_first und ohne den Zähler m der Datensymbole zu verändern; ohne job_send ein Nullsymbol.
//   Takte wie NG_REF (554). Ohne Typ 14 bitgleich zum Stand C4a.
`timescale 1ns/1ps
`default_nettype none

module ng_ofdm_tx #(
    parameter               TW_FILE    = "twiddle64_tx_s20p18.hex",  // Drehfaktoren s20.18 (fpga/rtl/rom)
    parameter               REF_FILE   = "schlitz_ref.hex",
    parameter               PILOT_FILE = "schlitz_pilot.hex",
    parameter               TON_FILE   = "schlitz_ton.hex",           // C2: Tontafel (Kopf)
    parameter signed [19:0] EINHEIT    = 20'sd316312                  // schlitz_konst.hex EINHEIT
) (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1
    // Zeitbasis, Schalter
    input  wire               tb_stb,
    input  wire               sym_start,        // gilt mit tb_stb
    input  wire               win_en,           // 1 = Fenster W1
    // Symbol-Auftrag
    input  wire               job_valid,
    output wire               job_ready,
    input  wire [11:0]        job_ent,
    input  wire               job_send,
    input  wire               job_cells,
    input  wire [7:0]         job_ton,          // C2: Typ 13: Quittungstöne 0 … 7 (Bit t)
    input  wire               job_sr,           // C2: Typ 13: SR-Ton job_srton senden
    input  wire [5:0]         job_srton,        // C2: Typ 13: Nummer des SR-Tons
    // Zellen
    input  wire               cell_valid,
    input  wire [5:0]         cell_bin,
    input  wire signed [19:0] cell_i,
    input  wire signed [19:0] cell_q,
    input  wire               cell_end,
    // Abtastwerte
    output reg                tx_stb,
    output reg  signed [15:0] tx_i,
    output reg  signed [15:0] tx_q,
    output reg                tx_sat,
    output reg  [6:0]         tx_n,             // Abtastwert im Symbol (0...67), 68 = nach dem Symbol
    output reg                tx_first,         // n = 0 eines NG_REF-Symbols
    // Status
    output wire               busy,
    output wire               sym_rdy,
    output wire               play_ng,
    output reg                job_done,
    output reg                err_underrun,
    output reg                err_cell,
    output reg                err_fft_ovf
);
    localparam [3:0] T_NG_REF = 4'd11, T_NG_DATA = 4'd12;
    localparam [3:0] T_TON = 4'd13;                                   // C2: Tonsymbol
    localparam [3:0] T_SOND = 4'd14;                                  // C4.9: Sondiersymbol (Referenz ohne tx_first, m)
    localparam [1:0] C_PILOT = 2'd1, C_DATA = 2'd2;
    localparam       K_ZERO = 1'b0, K_IFFT = 1'b1;
    localparam [2:0] S_IDLE = 3'd0, S_CELL = 3'd1, S_FILL = 3'd2, S_START = 3'd3, S_RUN = 3'd4, S_FIN = 3'd5;
    localparam       DW = 27;
    localparam [6:0] N_AUS = 7'd68;

    // ------------------------------------------------------------ Tafeln (LUT)
    (* rom_style = "distributed" *)
    reg  [1:0]   ref_rom [0:31];
    (* rom_style = "distributed" *)
    reg  [3:0]   pil_rom [0:15];
    (* rom_style = "distributed" *)
    reg  [23:0]  ton_rom [0:127];                                     // C2: schlitz_ton.hex (Kopf), 7-bit-Index
    integer      ti;
    initial begin
        for (ti = 0; ti < 32; ti = ti + 1)
            ref_rom[ti] = 2'd0;
        for (ti = 0; ti < 16; ti = ti + 1)
            pil_rom[ti] = 4'd0;
        for (ti = 0; ti < 128; ti = ti + 1)                           // C2: Worte 80 … 127 bleiben 0
            ton_rom[ti] = 24'd0;
        $readmemh(REF_FILE, ref_rom, 0, 21);
        $readmemh(PILOT_FILE, pil_rom, 0, 12);
        $readmemh(TON_FILE, ton_rom, 0, 79);                          // C2
    end

    // ------------------------------------------------------------ Register
    reg  [2:0]   st_r;
    reg  [11:0]  ent_r;
    reg          kind_r;
    reg          ref_r;            // Auftrag ist NG_REF
    reg          snd_r;            // C4.9: Auftrag ist ein gesendetes Sondiersymbol (Referenz wie NG_REF)
    reg  [3:0]   jm_r;             // Datensymbol m des Auftrags (Pilotzeile)
    reg  [3:0]   mcnt_r;           // naechstes m
    reg          late_r;
    reg          open_r;
    reg          wr_bank_r;
    reg  [5:0]   fi_r;
    reg  [63:0]  mask_r;
    reg          ton_r;            // C2: Auftrag ist ein gesendetes Tonsymbol (1 <= n <= 8)
    reg  [7:0]   tmask_r;          // C2: job_ton des Auftrags
    reg          tsr_r;            // C2: job_sr
    reg  [5:0]   tsrt_r;           // C2: job_srton
    reg  signed [21:0] amp_r;      // C2: A_n (s22 mit 8 Bruchbits)
    reg          th_r;             // C2: Platz fill_k des laufenden Vorbelegungstakts trägt einen Ton

    reg          pend_valid_r;
    reg          pend_kind_r;
    reg          pend_ref_r;
    reg          pend_bank_r;

    reg          play_kind_r;
    reg          play_ref_r;
    reg          play_bank_r;
    reg  [6:0]   n_r;
    reg          pb1_r;
    reg          pb2_r;

    // ------------------------------------------------------------ Auftragsannahme
    assign job_ready = (st_r == S_IDLE) && !pend_valid_r;
    assign busy      = (st_r != S_IDLE);
    assign sym_rdy   = pend_valid_r;
    assign play_ng   = (play_kind_r == K_IFFT) && (n_r != N_AUS);

    wire         job_fire = job_valid && job_ready;
    wire [3:0]   jtype    = job_ent[11:8];
    wire         j_ng     = (jtype == T_NG_REF) || (jtype == T_NG_DATA);
    // C2: Tonsymbol: n = Zahl der Töne (0 … 9); gesendet nur mit job_send und 1 <= n <= 8, sonst Nullsymbol
    wire [3:0]   j_n      = {3'd0, job_ton[0]} + {3'd0, job_ton[1]} + {3'd0, job_ton[2]} + {3'd0, job_ton[3]} +
                            {3'd0, job_ton[4]} + {3'd0, job_ton[5]} + {3'd0, job_ton[6]} + {3'd0, job_ton[7]} +
                            {3'd0, job_sr};
    wire         j_ton    = (jtype == T_TON) && job_send && (j_n != 4'd0) && (j_n <= 4'd8);
    wire         j_sond   = (jtype == T_SOND) && job_send;                                // C4.9: Sondiersymbol
    wire         j_kind   = ((job_send && j_ng) || j_ton || j_sond) ? K_IFFT : K_ZERO;    // C2: + j_ton; C4.9: + j_sond
    wire [23:0]  amp_w    = ton_rom[{3'b100, j_n}];                // C2: Tafelwort 64 + n = TON_AMP[n]
    wire         j_art    = (job_ent[1:0] == 2'd1);                // C1: Eintrag des Steuerbereichs (SE bzw. SREF)
                                                                   // C3: nur Art 1; Art 2/3 (Blockarten) wie Art 0

    // ------------------------------------------------------------ Zellenraster
    wire         in_cell  = (st_r == S_CELL);
    wire         in_fill  = (st_r == S_FILL);
    wire [5:0]   fill_k   = {~fi_r[5], fi_r[4:0]};               // (i + 32) mod 64
    wire [5:0]   cm_bin   = in_fill ? fill_k : cell_bin;
    wire [1:0]   cm_cls;
    wire [1:0]   cm_sc;
    wire [4:0]   cm_pidx;
    wire [5:0]   cm_ndata;
    wire         cm_ng;

    // C4.9: das Sondiersymbol nimmt das Raster der Referenz (Typ 11)
    wire [11:0]  cm_ent   = snd_r ? {T_NG_REF, ent_r[7:0]} : ent_r;

    ng_cellmap u_cellmap (
        .ent(cm_ent), .bin(cm_bin), .cls(cm_cls), .sc_type(cm_sc), .pilot_idx(cm_pidx), .ndata(cm_ndata), .is_ng(cm_ng)
    );

    wire         win      = in_cell && open_r;
    wire         cell_ok  = cell_valid && win && (kind_r == K_IFFT) && (cm_cls == C_DATA) && !mask_r[cell_bin];
    wire         fill_pil = in_fill && (cm_cls == C_PILOT);
    wire         fill_zer = in_fill && (cm_cls != C_PILOT) && !mask_r[fill_k];

    wire [1:0]   ref_w    = ref_rom[cm_pidx];
    wire [3:0]   pil_w    = pil_rom[jm_r];
    wire         pil_neg  = pil_w[cm_pidx[1:0]];
    wire         ref_x    = ref_r || snd_r;                        // C4.9: Referenzwerte auch im Sondiersymbol
    wire signed [19:0] fill_re = ref_x ? (ref_w[0] ? -EINHEIT : EINHEIT) : (pil_neg ? -EINHEIT : EINHEIT);
    wire signed [19:0] fill_im = ref_x ? (ref_w[1] ? -EINHEIT : EINHEIT) : 20'sd0;

    // C2: Tonplatz einen Vorbelegungstakt voraus nachschlagen (Kopf): tk_nx = fill_k des nächsten Takts in S_FILL
    // C2: (im einzigen S_CELL-Takt eines Tonauftrags fill_k von fi_r = 0, also Platz 32)
    wire [5:0]   fi_n1    = fi_r + 6'd1;
    wire [5:0]   tk_nx    = in_fill ? {~fi_n1[5], fi_n1[4:0]} : 6'd32;
    wire [23:0]  tw_nx    = ton_rom[{1'b0, tk_nx}];
    wire         th_nx    = tw_nx[7] && (((tw_nx[5:3] == 3'd0) && tmask_r[tw_nx[2:0]]) ||
                                         (tsr_r && (tw_nx[5:0] == tsrt_r)));
    wire         t_set    = ton_r && th_r;                         // C2: dieser Platz bekommt (A_n, A_n)

    // ------------------------------------------------------------ IFFT
    reg                  f_v_r;
    reg  [5:0]           f_idx_r;
    reg  signed [21:0]   f_re_r;        // C2: 22 bit (Ton s22; Zellen, Referenz, Piloten s20 vorzeichenrichtig)
    reg  signed [21:0]   f_im_r;
    reg                  f_start_r;
    wire                 f_busy;
    wire                 f_ov;
    wire [5:0]           f_oidx;
    wire signed [DW-1:0] f_ore;
    wire signed [DW-1:0] f_oim;
    wire                 f_done;
    wire                 f_ovf;

    hnap_fft64 #(.DW(DW), .INVERSE(1), .TWF(18), .TW_FILE(TW_FILE)) u_fft (
        .clk(clk), .rst(rst),
        .in_valid(f_v_r), .in_idx(f_idx_r),
        .in_re({{(DW-22){f_re_r[21]}}, f_re_r}), .in_im({{(DW-22){f_im_r[21]}}, f_im_r}),     // C2: 22 bit
        .start(f_start_r), .busy(f_busy),
        .out_valid(f_ov), .out_idx(f_oidx), .out_re(f_ore), .out_im(f_oim),
        .done(f_done), .ovf(f_ovf)
    );

    // ------------------------------------------------------------ Ausgangswandlung s27.8 -> s16 (n = 1...67)
    // trunc0(v / 256) = (v + (v < 0 ? 255 : 0)) >>> 8 (Stufe 1, registriert), dann Saettigung (Stufe 2)
    wire signed [DW-1:0] c_re_b = f_ore + {{(DW-8){1'b0}}, {8{f_ore[DW-1]}}};
    wire signed [DW-1:0] c_im_b = f_oim + {{(DW-8){1'b0}}, {8{f_oim[DW-1]}}};
    reg                  p_v_r;
    reg  [5:0]           p_idx_r;
    reg  signed [DW-9:0] p_re_r;        // s19 = trunc0(x / 256)
    reg  signed [DW-9:0] p_im_r;
    wire                 ov_re = (p_re_r[DW-9:15] != {(DW-23){p_re_r[DW-9]}});
    wire                 ov_im = (p_im_r[DW-9:15] != {(DW-23){p_im_r[DW-9]}});
    wire [15:0]          s_re  = ov_re ? {p_re_r[DW-9], {15{~p_re_r[DW-9]}}} : p_re_r[15:0];
    wire [15:0]          s_im  = ov_im ? {p_im_r[DW-9], {15{~p_im_r[DW-9]}}} : p_im_r[15:0];

    // Symbolpuffer: 2 Baenke x 64 x {sat, I16, Q16}
    reg  [32:0] obuf [0:127];
    reg  [32:0] ob_q;
    reg  [5:0]  rd_r;               // (n + 60) mod 64, mit n_r gefuehrt: Blockspeicher-Adresse direkt aus Registern

    // Rohwerte x[0] und x[60] je Bank fuer das Fenster W1 (s27.8, ungerundet)
    reg  signed [DW-1:0] r0_re  [0:1];
    reg  signed [DW-1:0] r0_im  [0:1];
    reg  signed [DW-1:0] r60_re [0:1];
    reg  signed [DW-1:0] r60_im [0:1];

    always @(posedge clk) begin
        if (p_v_r)
            obuf[{wr_bank_r, p_idx_r}] <= {ov_re | ov_im, s_re, s_im};
        if (pb1_r)
            ob_q <= obuf[{play_bank_r, rd_r}];
        if (f_ov && f_oidx == 6'd0) begin
            r0_re[wr_bank_r] <= f_ore;
            r0_im[wr_bank_r] <= f_oim;
        end
        if (f_ov && f_oidx == 6'd60) begin
            r60_re[wr_bank_r] <= f_ore;
            r60_im[wr_bank_r] <= f_oim;
        end
    end

    // ------------------------------------------------------------ Fenster W1 (Abtastwert n = 0 und Auslauf n = 68)
    // tail = x_{p-1}[0] des zuletzt vollstaendig ausgegebenen Symbols (0 nach einem Nullsymbol), cur = x_p[60].
    // w = trunc0(cur + tail, 9) = (s + (s < 0 ? 511 : 0)) >>> 9 mit s = cur + tail (s28), Ergebnis s19.
    // Zwei Stufen: Summe s im Takt nach tb_stb (pb1), Rundung und Saettigung im Ausgabetakt (pb2).
    reg  signed [DW-1:0] tail_re_r;
    reg  signed [DW-1:0] tail_im_r;
    reg                  wfirst_r;          // dieser Abtastwert ist n = 0 bzw. der Auslauf n = 68
    reg  signed [DW:0]   ws_re_r;           // s = cur + tail
    reg  signed [DW:0]   ws_im_r;
    wire                 cur_on = (play_kind_r == K_IFFT) && (n_r != N_AUS);
    wire signed [DW:0]   ws_re  = {cur_on ? r60_re[play_bank_r][DW-1] : 1'b0, cur_on ? r60_re[play_bank_r] : {DW{1'b0}}}
                                  + {tail_re_r[DW-1], tail_re_r};
    wire signed [DW:0]   ws_im  = {cur_on ? r60_im[play_bank_r][DW-1] : 1'b0, cur_on ? r60_im[play_bank_r] : {DW{1'b0}}}
                                  + {tail_im_r[DW-1], tail_im_r};
    wire signed [DW:0]   wb_re  = ws_re_r + {{(DW-8){1'b0}}, {9{ws_re_r[DW]}}};
    wire signed [DW:0]   wb_im  = ws_im_r + {{(DW-8){1'b0}}, {9{ws_im_r[DW]}}};
    wire signed [DW-9:0] w_re   = wb_re[DW:9];
    wire signed [DW-9:0] w_im   = wb_im[DW:9];
    wire                 wov_re = (w_re[DW-9:15] != {(DW-23){w_re[DW-9]}});
    wire                 wov_im = (w_im[DW-9:15] != {(DW-23){w_im[DW-9]}});
    wire [15:0]          ws16_re = wov_re ? {w_re[DW-9], {15{~w_re[DW-9]}}} : w_re[15:0];
    wire [15:0]          ws16_im = wov_im ? {w_im[DW-9], {15{~w_im[DW-9]}}} : w_im[15:0];
    wire                 tail_on = (play_kind_r == K_IFFT) && (n_r != N_AUS);

    // ------------------------------------------------------------ Ablauf
    wire sym_go = tb_stb && sym_start;

    always @(posedge clk) begin
        if (rst) begin
            st_r         <= S_IDLE;
            ent_r        <= 12'd0;
            kind_r       <= K_ZERO;
            ref_r        <= 1'b0;
            snd_r        <= 1'b0;              // C4.9
            jm_r         <= 4'd0;
            mcnt_r       <= 4'd0;
            late_r       <= 1'b0;
            open_r       <= 1'b0;
            wr_bank_r    <= 1'b0;
            fi_r         <= 6'd0;
            mask_r       <= 64'd0;
            ton_r        <= 1'b0;              // C2
            tmask_r      <= 8'd0;
            tsr_r        <= 1'b0;
            tsrt_r       <= 6'd0;
            amp_r        <= 22'sd0;
            th_r         <= 1'b0;
            pend_valid_r <= 1'b0;
            pend_kind_r  <= K_ZERO;
            pend_ref_r   <= 1'b0;
            pend_bank_r  <= 1'b0;
            play_kind_r  <= K_ZERO;
            play_ref_r   <= 1'b0;
            play_bank_r  <= 1'b0;
            n_r          <= N_AUS;
            rd_r         <= 6'd0;
            pb1_r        <= 1'b0;
            pb2_r        <= 1'b0;
            tail_re_r    <= {DW{1'b0}};
            tail_im_r    <= {DW{1'b0}};
            wfirst_r     <= 1'b0;
            ws_re_r      <= {(DW+1){1'b0}};
            ws_im_r      <= {(DW+1){1'b0}};
            tx_stb       <= 1'b0;
            tx_i         <= 16'sd0;
            tx_q         <= 16'sd0;
            tx_sat       <= 1'b0;
            tx_n         <= N_AUS;
            tx_first     <= 1'b0;
            f_v_r        <= 1'b0;
            f_idx_r      <= 6'd0;
            f_re_r       <= 22'sd0;            // C2: Breite
            f_im_r       <= 22'sd0;
            f_start_r    <= 1'b0;
            p_v_r        <= 1'b0;
            p_idx_r      <= 6'd0;
            p_re_r       <= {(DW-8){1'b0}};
            p_im_r       <= {(DW-8){1'b0}};
            job_done     <= 1'b0;
            err_underrun <= 1'b0;
            err_cell     <= 1'b0;
            err_fft_ovf  <= 1'b0;
        end else begin
            // ---------------- Pulse
            f_v_r        <= 1'b0;
            f_start_r    <= 1'b0;
            job_done     <= 1'b0;
            err_underrun <= 1'b0;
            err_cell     <= (cell_valid && !cell_ok) || (cell_end && !win);
            err_fft_ovf  <= 1'b0;
            th_r         <= th_nx;             // C2: Treffer des nächsten Vorbelegungsplatzes

            // ---------------- Auftrag
            case (st_r)
            S_IDLE: begin
                if (job_fire) begin
                    ent_r     <= job_ent;
                    kind_r    <= j_kind;
                    ref_r     <= (jtype == T_NG_REF);
                    snd_r     <= j_sond;                                // C4.9: m, tx_first bleiben unberührt
                    ton_r     <= j_ton;                                 // C2: Tonsymbol (Kopf)
                    tmask_r   <= job_ton;
                    tsr_r     <= job_sr;
                    tsrt_r    <= job_srton;
                    amp_r     <= amp_w[21:0];
                    late_r    <= 1'b0;
                    open_r    <= job_cells;
                    wr_bank_r <= ~play_bank_r;
                    mask_r    <= 64'd0;
                    fi_r      <= 6'd0;
                    st_r      <= S_CELL;
                    if (jtype == T_NG_REF) begin
                        jm_r   <= 4'd0;
                        mcnt_r <= 4'd0;
                    end else if (jtype == T_NG_DATA && j_art) begin     // C1: SE: Pilotzeile = slot-Feld, m bleibt
                        jm_r   <= {2'b00, job_ent[7:6]};
                    end else if (jtype == T_NG_DATA) begin
                        jm_r   <= mcnt_r;
                        mcnt_r <= (mcnt_r == 4'd12) ? 4'd12 : (mcnt_r + 4'd1);
                    end
                end
            end
            S_CELL: begin
                if (cell_ok) begin
                    f_v_r            <= 1'b1;
                    f_idx_r          <= cell_bin;
                    f_re_r           <= {{2{cell_i[19]}}, cell_i};                  // C2: auf 22 bit erweitert
                    f_im_r           <= {{2{cell_q[19]}}, cell_q};
                    mask_r[cell_bin] <= 1'b1;
                end
                if (!open_r || cell_end) begin
                    open_r <= 1'b0;
                    st_r   <= (kind_r == K_IFFT) ? S_FILL : S_FIN;
                end
            end
            S_FILL: begin
                // Platzfolge (i + 32) mod 64: Referenz bzw. Piloten aus den Tafeln, Plaetze ohne Zelle mit 0
                // C2: Typ 13 (ng_cellmap: alles NULL): Tonplätze (A_n, A_n), alle anderen 0
                if (fill_pil) begin
                    f_v_r   <= 1'b1;
                    f_idx_r <= fill_k;
                    f_re_r  <= {{2{fill_re[19]}}, fill_re};                  // C2: auf 22 bit erweitert
                    f_im_r  <= {{2{fill_im[19]}}, fill_im};
                end else if (fill_zer) begin
                    f_v_r   <= 1'b1;
                    f_idx_r <= fill_k;
                    f_re_r  <= t_set ? amp_r : 22'sd0;                       // C2: Ton oder 0
                    f_im_r  <= t_set ? amp_r : 22'sd0;
                end
                fi_r <= fi_r + 6'd1;
                if (fi_r == 6'd63)
                    st_r <= S_START;
            end
            S_START: begin
                f_start_r <= 1'b1;
                st_r      <= S_RUN;
            end
            S_RUN: begin
                if (f_done) begin
                    err_fft_ovf <= f_ovf;
                    st_r        <= S_FIN;
                end
            end
            S_FIN: begin
                // der letzte Ausgabewert der IFFT wird in diesem Takt in den Puffer geschrieben
                job_done <= 1'b1;
                if (!late_r && !sym_go) begin
                    pend_valid_r <= 1'b1;
                    pend_kind_r  <= kind_r;
                    pend_ref_r   <= ref_r && (kind_r == K_IFFT);
                    pend_bank_r  <= wr_bank_r;
                end
                st_r <= S_IDLE;
            end
            default: st_r <= S_IDLE;
            endcase

            // ---------------- Ausgangswandlung (Stufe 1; Stufe 2 schreibt den Puffer)
            p_v_r   <= f_ov;
            p_idx_r <= f_oidx;
            p_re_r  <= c_re_b[DW-1:8];
            p_im_r  <= c_im_b[DW-1:8];

            // ---------------- Ausgabe je tb_stb
            pb1_r  <= tb_stb;
            pb2_r  <= pb1_r;
            tx_stb <= pb2_r;
            if (tb_stb) begin
                if (sym_start) begin
                    n_r       <= 7'd0;
                    rd_r      <= 6'd60;
                    wfirst_r  <= 1'b1;
                    tail_re_r <= tail_on ? r0_re[play_bank_r] : {DW{1'b0}};
                    tail_im_r <= tail_on ? r0_im[play_bank_r] : {DW{1'b0}};
                    if (pend_valid_r) begin
                        play_kind_r  <= pend_kind_r;
                        play_ref_r   <= pend_ref_r;
                        play_bank_r  <= pend_bank_r;
                        pend_valid_r <= 1'b0;
                    end else begin
                        play_kind_r <= K_ZERO;
                        play_ref_r  <= 1'b0;
                        if (st_r != S_IDLE) begin
                            late_r       <= 1'b1;
                            err_underrun <= 1'b1;
                        end
                    end
                end else if (n_r != N_AUS) begin
                    n_r      <= n_r + 7'd1;
                    rd_r     <= rd_r + 6'd1;
                    wfirst_r <= (n_r == 7'd67);
                    if (n_r == 7'd67) begin
                        tail_re_r <= tail_on ? r0_re[play_bank_r] : {DW{1'b0}};
                        tail_im_r <= tail_on ? r0_im[play_bank_r] : {DW{1'b0}};
                    end
                end else begin
                    wfirst_r <= 1'b0;
                end
            end
            if (pb1_r) begin
                ws_re_r <= ws_re;
                ws_im_r <= ws_im;
            end
            if (pb2_r) begin
                tx_n     <= n_r;
                tx_first <= play_ref_r && (n_r == 7'd0);
                if (wfirst_r && win_en) begin
                    tx_i   <= ws16_re;
                    tx_q   <= ws16_im;
                    tx_sat <= wov_re | wov_im;
                end else if (n_r == N_AUS || play_kind_r == K_ZERO) begin
                    tx_i   <= 16'sd0;
                    tx_q   <= 16'sd0;
                    tx_sat <= 1'b0;
                end else begin
                    tx_i   <= ob_q[31:16];
                    tx_q   <= ob_q[15:0];
                    tx_sat <= ob_q[32];
                end
            end
        end
    end

    // C2: + nicht benutzte Bits der Tontafel (Platzwort [23:8], [6]; Amplitudenwort [23:22])
    wire unused_ok = &{1'b0, cm_sc, cm_ndata, cm_ng, f_busy, c_re_b[7:0], c_im_b[7:0], wb_re[8:0], wb_im[8:0],
                       ent_r[7:0], pil_w, tw_nx[23:8], tw_nx[6], amp_w[23:22]};
endmodule

`default_nettype wire
