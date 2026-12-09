// ng_txlp.v - Sendetiefpass G33 des HNAP-NG-Senders (33 Abgriffe bei 256 kS/s, ein DSP48 fuer I und Q)
//
// Bitgenau nach ng/sim/schlitz_fest.py, Schritt S5 (Sender.tiefpass):
//   y[n] = sat16(rshr(sum_{k=0...32} G33[k] * v[n - k], 17)),  rshr(a, 17) = (a + 2^16) >> 17 (arithmetisch)
//   G33 s18 mit 17 Bruchbits, symmetrisch (G33[k] = G33[32 - k]); schlitz_g33.hex haelt k = 0...16 (LUT-ROM).
//   v[n] = Eingangswert n seit rst; Werte vor rst zaehlen als 0 (Zaehler der gueltigen Werte wie hnap_rate_tx, der
//   Verzoegerungsspeicher wird nicht geloescht). Der Nachlauf (32 Werte nach dem letzten Abtastwert eines Schlitzes)
//   entsteht von selbst, weil der Sender in jeder Periode Werte liefert (sonst 0).
//
// Zeitverhalten (Vorausrechnung nach ng/fpga/einbau_plan.md §1.8): mit in_stb von Wert n gibt das Modul y[n - 1]
//   aus (out_stb einen Takt nach in_stb, Werte stehen bis zum naechsten out_stb) und rechnet danach y[n]:
//   66 Produkte (erst I, dann Q, je k = 0...32) im Takt, dann 2 Produkte der Sendeverstaerkung (C4.9, unten);
//   y[n] steht 72 Takte nach dem Takt mit in_stb bereit (C3: 70; busy = 1 bis dahin; gemessen in ng/tb/tx_slot).
//   Abstand zweier in_stb >= 72 Takte, sonst err_ovr (der Wert wird
//   trotzdem uebernommen, das laufende Ergebnis ist dann falsch); CPS_MIN = 128 haelt das ein.
//   Laufzeit: Eingang v[n] wirkt mit der Gruppenlaufzeit 16 Abtastwerte, durch die Vorausrechnung kommt ein Wert
//   dazu: Ausgangswert m (gezaehlt ab dem ersten out_stb nach rst) = y[m - 1].
//   in_tag wird wie der Abtastwert verzoegert (out_tag mit y[n] = mit dem out_stb von n + 1): ein Merker am ersten
//   Abtastwert eines Schlitzes zeigt so am Ausgang den Wert nach[0] von schlitz_fest (Wert n gehoert zum Eingang
//   n - 16).
//   en = 0 (Schalter NG_CFG.txlp_en): out = in mit demselben out_stb (ein Takt nach in_stb, ohne Verzoegerung um
//   einen Abtastwert), out_sat = in_sat; die Rechnung laeuft weiter, der Speicher bleibt aktuell.
//
// C4.9 Sendeverstaerkung (c4_naht.md §5.2): out = sat16(rshr(y * G[p], 15)) je Komponente, y = Ausgang des Tiefpasses,
//   G[p] = Wort p von PEGEL_FILE (schlitz_pegel.hex, u16 vorzeichenlos, G[0] = 0x8000 = 1), p = pegel, mit in_stb
//   uebernommen; bitgenau nach ng/rtl/gen/pegel_rom.py (verstaerke). p = 0 gibt y unveraendert (Stand C3). Produkt 66
//   (I) nimmt den gespeicherten Tiefpasswert, Produkt 67 (Q) nimmt den Tiefpasswert Q unmittelbar aus dem P-Register
//   (Umgehung vor dem M-Register, sonst stuende er einen Takt zu spaet bereit). en = 0: keine Verstaerkung.
// Rechenwerk: ein Multiplizierer 16 x 18 mit A-, B-, M- und P-Register (DSP48E1, Akkumulator im P-Register, die
//   Rundungskonstante 2^16 wird beim ersten Produkt geladen). Verzoegerungsspeicher 64 x 32 bit (LUT-RAM,
//   Ringpuffer, Leseadresse aus einem abwaertszaehlenden Register), Koeffizienten 17 x 18 bit (LUT-ROM).
//   Wertebereich: |sum| <= sum|G33| * 2^15 = 264 975 * 2^15 < 2^34 (Summe der Betraege aus schlitz_g33.hex, gezaehlt
//   in ng/tb/tx_slot K2), P hat 48 bit.
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context in ng_tx_slot, nach Verdrahtung bei 10 ns): 147 LUT
//   (44 als LUT-RAM), 116 FF, 1 DSP48E1 mit AREG = BREG = MREG = PREG = 1, kein Blockspeicher; schlechtester Weg
//   +4,582 ns (P-Register -> y_q_r; ng/tb/tx_slot/ergebnis.txt).
`timescale 1ns/1ps
`default_nettype none

module ng_txlp #(
    parameter G33_FILE   = "schlitz_g33.hex",
    parameter PEGEL_FILE = "schlitz_pegel.hex"     // C4.9: Tafel der Sendeverstaerkung, 128 x u16
) (
    input  wire               clk,
    input  wire               rst,       // synchron, aktiv 1
    input  wire               en,        // 1 = Tiefpass, 0 = durchreichen
    input  wire               in_stb,
    input  wire signed [15:0] in_i,
    input  wire signed [15:0] in_q,
    input  wire               in_sat,
    input  wire               in_tag,
    input  wire        [6:0]  pegel,     // C4.9: Daempfung in 0,25 dB, mit in_stb uebernommen
    output reg                out_stb,
    output reg  signed [15:0] out_i,
    output reg  signed [15:0] out_q,
    output reg                out_sat,
    output reg                out_tag,
    output wire               busy,
    output reg                err_ovr
);
    localparam [5:0] NHIST = 6'd33;
    localparam [6:0] N_PROD = 7'd66;     // Produkte des Tiefpasses
    localparam [6:0] N_ALL  = 7'd68;     // C4.9: dazu 2 Produkte der Verstaerkung

    // ------------------------------------------------------------ Speicher
    (* rom_style = "distributed" *)
    reg signed [17:0] g_rom [0:31];
    (* ram_style = "distributed" *)
    reg [31:0]        ram [0:63];
    integer           gi;
    initial begin
        for (gi = 0; gi < 32; gi = gi + 1)
            g_rom[gi] = 18'sd0;
        $readmemh(G33_FILE, g_rom, 0, 16);
    end
    (* rom_style = "distributed" *)
    reg [15:0]        p_rom [0:127];     // C4.9: G[p], vorzeichenlos
    initial $readmemh(PEGEL_FILE, p_rom, 0, 127);

    // ------------------------------------------------------------ Register
    reg  [5:0]        wptr_r;
    reg  [5:0]        nval_r;        // gueltige Werte seit rst, saettigt bei 33
    reg  [5:0]        nv_lat_r;
    reg               busy_r;
    reg               tag_r;         // Merker des Werts, der gerade gerechnet wird
    reg  [6:0]        pegel_r;       // C4.9: Daempfung des Werts, der gerade gerechnet wird
    reg signed [15:0] f_i_r;         // C4.9: Tiefpasswert I vor der Verstaerkung
    // Stufe A: Adressen
    reg               a_v_r;
    reg  [6:0]        a_n_r;         // Produkt 0...65
    reg  [5:0]        a_k_r;         // Abgriff k = 0...32
    reg               a_c_r;         // 0 = I, 1 = Q
    reg  [5:0]        a_rd_r;        // Leseadresse = Adresse von v[n] - k
    // Stufe B: A- und B-Register
    reg               b_v_r;
    reg               b_first_r;
    reg               b_last_r;
    reg               b_c_r;
    reg               b_g_r;         // C4.9: Produkt der Verstaerkung
    reg               b_byp_r;       // C4.9: Datenwert aus dem P-Register (Produkt 67)
    reg signed [15:0] b_dat_r;
    reg signed [17:0] b_coef_r;
    // Stufe C: M-Register
    reg               c_v_r;
    reg               c_first_r;
    reg               c_last_r;
    reg               c_c_r;
    reg               c_g_r;
    reg signed [33:0] c_m_r;
    // Stufe D: P-Register
    reg               d_last_r;
    reg               d_c_r;
    reg               d_g_r;
    reg signed [47:0] d_p_r;
    // Ergebnis
    reg signed [15:0] y_i_r;
    reg signed [15:0] y_q_r;
    reg               y_sat_i_r;
    reg               y_sat_q_r;
    reg               y_tag_r;

    assign busy = busy_r;

    wire        acc_in = in_stb;
    wire [5:0]  nval_n = (nval_r == NHIST) ? NHIST : (nval_r + 6'd1);
    wire [4:0]  a_kk   = (a_k_r <= 6'd16) ? a_k_r[4:0] : (5'd0 - a_k_r[4:0]);   // min(k, 32 - k)
    wire [31:0] a_word = ram[a_rd_r];
    wire        a_mask = (a_k_r >= nv_lat_r);
    wire        a_gain = (a_n_r >= N_PROD);                          // C4.9: Produkte 66 (I) und 67 (Q)

    // Ergebnis: rshr ist in P schon enthalten (Rundungskonstante), also y = sat16(P >>> 17)
    wire signed [30:0] d_sh  = d_p_r[47:17];
    wire               d_ovf = (d_sh > 31'sd32767) || (d_sh < -31'sd32768);
    wire signed [15:0] d_y   = (d_sh > 31'sd32767) ? 16'sh7fff : ((d_sh < -31'sd32768) ? -16'sh8000 : d_sh[15:0]);
    // C4.9: Verstaerkung, y = sat16(P >>> 15) (Rundungskonstante 2^14 in P)
    wire signed [32:0] g_sh  = d_p_r[47:15];
    wire               g_ovf = (g_sh > 33'sd32767) || (g_sh < -33'sd32768);
    wire signed [15:0] g_y   = (g_sh > 33'sd32767) ? 16'sh7fff : ((g_sh < -33'sd32768) ? -16'sh8000 : g_sh[15:0]);
    wire signed [15:0] c_a   = b_byp_r ? d_y : b_dat_r;            // C4.9: Umgehung fuer Produkt 67

    // ------------------------------------------------------------ Speicherzugriff
    always @(posedge clk) begin
        if (acc_in)
            ram[wptr_r] <= {in_i, in_q};
    end

    // ------------------------------------------------------------ Rechenwerk (Stufen B, C, D ohne Ruecksetzen: DSP)
    always @(posedge clk) begin
        b_dat_r  <= a_gain ? f_i_r : (a_mask ? 16'sd0 : (a_c_r ? $signed(a_word[15:0]) : $signed(a_word[31:16])));
        b_coef_r <= a_gain ? $signed({2'b00, p_rom[pegel_r]}) : g_rom[a_kk];
        c_m_r    <= c_a * b_coef_r;
        if (c_v_r)
            d_p_r <= (c_first_r ? (c_g_r ? 48'sd16384 : 48'sd65536) : d_p_r) + {{14{c_m_r[33]}}, c_m_r};
    end

    // ------------------------------------------------------------ Ablauf
    always @(posedge clk) begin
        if (rst) begin
            wptr_r    <= 6'd0;
            nval_r    <= 6'd0;
            nv_lat_r  <= 6'd0;
            busy_r    <= 1'b0;
            tag_r     <= 1'b0;
            pegel_r   <= 7'd0;
            f_i_r     <= 16'sd0;
            a_v_r     <= 1'b0;
            a_n_r     <= 7'd0;
            a_k_r     <= 6'd0;
            a_c_r     <= 1'b0;
            a_rd_r    <= 6'd0;
            b_v_r     <= 1'b0;
            b_first_r <= 1'b0;
            b_last_r  <= 1'b0;
            b_c_r     <= 1'b0;
            b_g_r     <= 1'b0;
            b_byp_r   <= 1'b0;
            c_v_r     <= 1'b0;
            c_first_r <= 1'b0;
            c_last_r  <= 1'b0;
            c_c_r     <= 1'b0;
            c_g_r     <= 1'b0;
            d_last_r  <= 1'b0;
            d_c_r     <= 1'b0;
            d_g_r     <= 1'b0;
            y_i_r     <= 16'sd0;
            y_q_r     <= 16'sd0;
            y_sat_i_r <= 1'b0;
            y_sat_q_r <= 1'b0;
            y_tag_r   <= 1'b0;
            out_stb   <= 1'b0;
            out_i     <= 16'sd0;
            out_q     <= 16'sd0;
            out_sat   <= 1'b0;
            out_tag   <= 1'b0;
            err_ovr   <= 1'b0;
        end else begin
            out_stb <= 1'b0;
            err_ovr <= acc_in & busy_r;

            // Eingang: y[n - 1] ausgeben, y[n] beginnen
            if (acc_in) begin
                out_stb  <= 1'b1;
                if (en) begin
                    out_i   <= y_i_r;
                    out_q   <= y_q_r;
                    out_sat <= y_sat_i_r | y_sat_q_r;
                    out_tag <= y_tag_r;
                end else begin
                    out_i   <= in_i;
                    out_q   <= in_q;
                    out_sat <= in_sat;
                    out_tag <= in_tag;
                end
                wptr_r   <= wptr_r + 6'd1;
                nval_r   <= nval_n;
                nv_lat_r <= nval_n;
                busy_r   <= 1'b1;
                tag_r    <= in_tag;
                pegel_r  <= pegel;
                a_v_r    <= 1'b1;
                a_n_r    <= 7'd0;
                a_k_r    <= 6'd0;
                a_c_r    <= 1'b0;
                a_rd_r   <= wptr_r;
            end else if (a_v_r) begin
                // Stufe A: naechstes Produkt
                a_n_r <= a_n_r + 7'd1;
                if (a_n_r == N_ALL - 7'd1)
                    a_v_r <= 1'b0;
                if (a_k_r == 6'd32) begin
                    a_k_r  <= 6'd0;
                    a_c_r  <= 1'b1;
                    a_rd_r <= a_rd_r + 6'd32;            // zurueck zur Adresse von v[n]
                end else begin
                    a_k_r  <= a_k_r + 6'd1;
                    a_rd_r <= a_rd_r - 6'd1;
                end
            end

            // Stufen A -> B -> C -> D (Merker)
            b_v_r     <= a_v_r & ~acc_in;
            b_first_r <= (a_k_r == 6'd0) | a_gain;
            b_last_r  <= (a_k_r == 6'd32) | a_gain;
            b_c_r     <= a_gain ? a_n_r[0] : a_c_r;
            b_g_r     <= a_gain;
            b_byp_r   <= a_v_r & ~acc_in & (a_n_r == N_ALL - 7'd1);
            c_v_r     <= b_v_r;
            c_first_r <= b_first_r;
            c_last_r  <= b_last_r & b_v_r;
            c_c_r     <= b_c_r;
            c_g_r     <= b_g_r;
            d_last_r  <= c_last_r & c_v_r;
            d_c_r     <= c_c_r;
            d_g_r     <= c_g_r;

            // Ergebnis einer Komponente: Tiefpass (d_g_r = 0), dann Verstaerkung (d_g_r = 1, C4.9)
            if (d_last_r) begin
                if (!d_g_r) begin
                    if (!d_c_r) begin
                        f_i_r     <= d_y;
                        y_sat_i_r <= d_ovf;
                    end else begin
                        y_sat_q_r <= d_ovf;
                    end
                end else if (!d_c_r) begin
                    y_i_r     <= g_y;
                    y_sat_i_r <= y_sat_i_r | g_ovf;
                end else begin
                    y_q_r     <= g_y;
                    y_sat_q_r <= y_sat_q_r | g_ovf;
                    y_tag_r   <= tag_r;
                    busy_r    <= 1'b0;
                end
            end
        end
    end

    wire unused_ok = &{1'b0, d_p_r[14:0]};
endmodule

`default_nettype wire
