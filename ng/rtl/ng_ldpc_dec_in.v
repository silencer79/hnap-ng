// ng_ldpc_dec_in.v - Eingangsstufe des LDPC-Decoders von HNAP-NG: Ratenrückgewinnung, Wiederholungspuffer
// (Zusatzredundanz, rv 0-3), Zeilenauswahl und Laden des Decoderkerns
//
// Funktion: Bit für Bit ng/sim/ldpc_fest.py, Kopf (2)-(5), mit dem festgelegten Satz ldpc_fest.FEST (W_K = 6,
// W_L = 9, NCB_MAX = 8192). Je Auftrag (eine Sendung eines Blocks):
//   1. Stufenplatz aus dem Tabellen-ROM lesen (Zc, k, E, K, nF, Fa, Ncb, R, g0(rv 0-3); ng_ldpc_rom.v).
//   2. Zustand des Pufferplatzes holen: Menge der empfangenen Redundanzversionen und Zeilenmaske. "Neue Daten",
//      ein seit dem Reset unbenutzter Platz oder ein Platz, der zuletzt mit einer anderen Stufe belegt war, gilt als
//      leer: Menge = {}, Maske = Zeilen 0-3. Der Speicher des Platzes wird dafür NICHT gelöscht.
//   3. Strom e der Sendung: Softwerte q[i], i = 0 ... E-1, über die Anforderungsschnittstelle holen. Strombit i liegt
//      im Ring ohne Füllbits bei G = (g0(rv) + i) mod R, Ringposition d = G (G < Fa) bzw. G + nF (ldpc_rom.py,
//      "Rechenvorschrift Ringindex"; gleich ldpc_fest Kopf (2) samt Umlauf). Je Strombit:
//         alt = P[d], wenn d schon gilt, sonst 0;   P[d] = sat_9(alt + q[i])          (sat_9: -255 ... +255)
//      Eine Position d gilt, wenn eine früher empfangene Sendung rv' sie abgedeckt hat - jede Sendung deckt einen
//      zusammenhängenden Bereich des Rings ab: (G - g0(rv')) mod R < E -, oder wenn sie in dieser Sendung schon
//      einmal vorkam (Umlauf, i >= R). Damit wirkt nach "neue Daten" kein alter Inhalt, ohne dass gelöscht wird.
//      Die Spalte c = (d + 2*Zc) div Zc jeder Position wird mitgezählt; Spalte c >= Kbf setzt Maskenbit c - Kbf
//      (Kopf (4): Zeilen 0-3 immer, Zeile r >= 4, wenn Spalte Kbf + r empfangen ist).
//   4. Neuen Zustand zurückschreiben (Menge + rv, Maske) und den Auftrag an den Kern geben (Stufe, Maske, max_it).
//   5. Softwertspeicher des Kerns laden, Kodebits n = 0 ... N-1 aufsteigend, N = (Kbf + r_max + 1)*Zc
//      (r_max = höchste Zeile der Maske), Kopf (5):
//         Spalte 0, 1 (n < 2*Zc)  -> 0              Füllbit (k <= n < K) -> +255
//         d = n - 2*Zc >= Ncb     -> 0              sonst P[d], wenn d gilt (Menge jetzt mit rv), sonst 0
//   6. Warten, bis der Kern das letzte Nutzbyte ausgegeben hat (Durchläufe und Merker gibt der Kern mit aus).
//
// Schnittstellen (Übernahme bei valid & ready an der Taktflanke; synchroner Reset rst):
//   Auftrag   job_valid/job_ready, job_stufe[3:0], job_rv[1:0], job_neu, job_platz[2:0] (0 ... H-1),
//             job_maxit[4:0]; job_ready = 1 nur im Ruhezustand. job_err ist 23 Takte nach dem Annahmetakt einen Takt
//             lang 1, wenn der Stufenplatz leer ist (Zc = 0) oder job_platz >= H: dann keine Anforderung, kein
//             Laden, keine Ausgabe, Zustand des Platzes unverändert; im selben Takt ist job_ready schon wieder 1.
//   Softwerte sb_re/sb_idx[12:0] fordert Strombit i = sb_idx an (aufsteigend 0 ... E-1, je Anforderung genau ein
//             Takt sb_re = 1). Die Antwort kommt mit sb_valid/sb_data[5:0] (W_K = 6 bit Zweierkomplement, positiv =
//             Bit 0) in derselben Reihenfolge nach beliebiger Latenz >= 1 Takt, je Anforderung genau eine (wie
//             hnap_viterbi27.v und hnap_softbuf.v). Höchstens SB_OFFEN Anforderungen sind offen. -32 wird als -31
//             genommen (das Modell liefert nur -31 ... +31). Antworten außerhalb der Phase 3 werden nicht beachtet;
//             nach rst dürfen keine Antworten auf frühere Anforderungen mehr kommen (Quelle mit zurücksetzen).
//   ROM       rom_ten/rom_taddr/rom_tdata: Tabellen-ROM von ng_ldpc_rom (Port b), Latenz 2. Gelesen wird nur in den
//             22 Takten nach der Annahme, wenn der Kern ruht (ng_ldpc_dec.v legt beide Leser auf Port b).
//   Puffer    hb_*: ng_ldpc_dec_harq (Adresse {Platz, d}, Lesen mit Latenz 2).
//   Kern      c_job_*, c_ld_* wie ng_ldpc_dec_core.v; c_fertig = letztes Nutzbyte übernommen.
//
// Ablauf und Takte (ohne Lücken; Takt 0 = Annahme): 22 Takte Stufenplatz, 1 Takt Zustand, c0 + 1 Takte Spalte der
// ersten Ringposition (c0 = Spalte von g0(rv), Subtraktion von Zc), dann Phase 3: Anforderungen ab Takt 25 + c0, je
// Takt eine; die Antwort geht einen Takt nach dem Eintreffen in die Addition (Lesen, 2 Takte Speicher, Schreiben).
// Der Kern bekommt seinen Auftrag 5 Takte nach der letzten Antwort; das Laden läuft vorab in einen Puffer mit 4
// Plätzen, sodass der Kern ab seinem ld_ready (93 Takte nach seiner Annahme) in jedem Takt einen Wert bekommt.
// Grenze der offenen Anforderungen: offen zählt eine Anforderung vom Takt nach sb_re bis zum Takt ihrer Antwort
// (acc) mit; sb_re geht nur bei offen != SB_OFFEN. Eine Anforderung belegt ihren Platz also L + 1 Takte. Bis
// L = SB_OFFEN - 1 läuft Phase 3 mit einer Anforderung je Takt; ab L >= SB_OFFEN mit SB_OFFEN je L + 1 Takte.
// Mit fester Latenz L: Takte von der Annahme bis zum letzten Nutzbyte (beide mitgezählt)
//     T = 30 + c0 + L + E + B + T_Kern,   B = 0 für L < SB_OFFEN, sonst ((E - 1) div SB_OFFEN)*(L + 1 - SB_OFFEN),
// T_Kern nach dem Kopf von ng_ldpc_dec_core.v (93 + N + ...); im Prüfstand ng/tb/ldpc_dec für jeden Auftrag mit
// L = 1, 7, 8 und 12 taktgenau bestätigt. Die Konstanten R - 1, Fa - 1, Fa + nF und Zc - 1 werden im Zustand E_VOR
// vorab gerechnet, damit das Weiterzählen der Position kurz bleibt.
//
// Speicher: Zustand der Plätze 8 x 54 bit (verteilter Speicher: Stufe 4, Menge 4, Maske 46) und 8 Merker "belegt"
// (Register, rst löscht alle: nach dem Reset sind alle Plätze leer). Ladepuffer 4 x 24 bit.
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_dec_in #(
    parameter H        = 8,                 // Pufferplätze (1 ... 8)
    parameter SB_OFFEN = 8                  // höchstens so viele offene Softwert-Anforderungen (1 ... 15)
) (
    input  wire        clk,
    input  wire        rst,
    // Auftrag
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [3:0]  job_stufe,
    input  wire [1:0]  job_rv,
    input  wire        job_neu,
    input  wire [2:0]  job_platz,
    input  wire [4:0]  job_maxit,
    output reg         job_err,
    // Softwerte im Strom e
    output wire        sb_re,
    output wire [12:0] sb_idx,
    input  wire        sb_valid,
    input  wire [5:0]  sb_data,
    // Tabellen-ROM (Port b)
    output wire        rom_ten,
    output wire [9:0]  rom_taddr,
    input  wire [17:0] rom_tdata,
    // Wiederholungspuffer
    output wire        hb_we,
    output wire [15:0] hb_waddr,
    output wire [8:0]  hb_wdata,
    output wire        hb_re,
    output wire [15:0] hb_raddr,
    input  wire [8:0]  hb_rdata,
    // Decoderkern
    output wire        c_job_valid,
    input  wire        c_job_ready,
    output wire [3:0]  c_job_stufe,
    output wire [45:0] c_job_maske,
    output wire [4:0]  c_job_maxit,
    output wire        c_ld_valid,
    input  wire        c_ld_ready,
    output wire [13:0] c_ld_addr,
    output wire [8:0]  c_ld_data,
    output wire        c_ld_last,
    input  wire        c_fertig,
    output wire        busy
);
    localparam [2:0] E_IDLE = 3'd0,         // wartet auf einen Auftrag
                     E_TAB  = 3'd1,         // Stufenplatz lesen
                     E_VOR  = 3'd2,         // Zustand des Platzes, Anfangswerte der Zähler
                     E_DIV  = 3'd3,         // Spalte der ersten Ringposition
                     E_A    = 3'd4,         // Softwerte anfordern und im Puffer addieren
                     E_CJOB = 3'd5,         // Auftrag an den Kern, Zustand des Platzes zurückschreiben
                     E_B    = 3'd6,         // Softwertspeicher des Kerns laden
                     E_WAIT = 3'd7;         // Kern dekodiert und gibt aus
    localparam integer OFFEN_I = SB_OFFEN;
    localparam integer H_I     = H;

    reg [2:0]  st;

    // ------------------------------------------------------------ Auftrag und Stufenplatz
    reg [3:0]  stufe;
    reg [1:0]  rv;
    reg        neu;
    reg [2:0]  platz;
    reg [4:0]  maxit;
    reg        ten_r;
    reg [9:0]  taddr_r;
    reg [4:0]  tcnt;
    reg        bg1;                         // BG1 (sonst BG2)
    reg [8:0]  zc;
    reg [13:0] kbit;                        // k
    reg [13:0] kgross;                      // K = Kbf*Zc
    reg [12:0] elen;                        // E
    reg [12:0] nf;                          // Füllbits
    reg [12:0] fa;                          // erste Füllposition im Ring
    reg [13:0] ncb;
    reg [13:0] rlen;                        // R = Ncb - nF
    reg [12:0] g0_0, g0_1, g0_2, g0_3;      // Ringindex des ersten Strombits je rv
    reg [12:0] rm1;                         // R - 1 (13 bit; R = 8192 -> 8191)
    reg [12:0] fam1;                        // Fa - 1
    reg        fa0;                         // Fa = 0
    reg [12:0] fanf;                        // Fa + nF: Ringposition nach den Füllbits
    reg [8:0]  zcm1;                        // Zc - 1

    // ------------------------------------------------------------ Zustand der Plätze
    (* ram_style = "distributed" *)
    reg [53:0] zst [0:7];                   // {Stufe, Menge der empfangenen rv, Zeilenmaske}
    reg [53:0] zq;
    reg        bel;
    reg [7:0]  belegt;

    // ------------------------------------------------------------ gemeinsam für Phase A (Addition) und B (Laden)
    reg [3:0]  rset;                        // A: früher empfangene rv; B: alle empfangenen rv
    reg [45:0] maske;
    reg [5:0]  rmax;                        // höchste Zeile der Maske
    reg [6:0]  col;                         // Spalte der laufenden Position
    reg [8:0]  pos;                         // Stelle in der Spalte
    reg [12:0] off0, off1, off2, off3;      // (G - g0(rv')) mod R je rv'

    // Phase A
    reg [13:0] xr;
    reg [12:0] da;                          // Ringposition d
    reg [12:0] ga;                          // Ringindex G
    reg [12:0] ri;                          // nächste Anforderung
    reg [12:0] nrx;                         // angenommene Antworten
    reg [12:0] na;                          // verarbeitete Strombits
    reg [4:0]  offen;
    reg        s_v;
    reg [5:0]  s_q;
    reg        a1_v, a2_v, a3_v;
    reg [5:0]  a1_q, a2_q;
    reg [12:0] a1_d, a2_d, a3_d;
    reg        a1_g, a2_g;
    reg [8:0]  a3_s;

    // Phase B
    reg [13:0] nb;                          // Kodebit n
    reg [13:0] db;                          // d = n - 2*Zc (zählt ab Spalte 2)
    reg [6:0]  lastcol;                     // Kbf + r_max
    reg        b_done;
    reg [2:0]  cred;                        // ausgegebene, noch nicht vom Kern übernommene Werte
    reg        b1_v, b2_v;
    reg [1:0]  b1_k, b2_k;                  // 0: Wert 0, 1: Füllbit +255, 2: Pufferinhalt
    reg [13:0] b1_n, b2_n;
    reg        b1_l, b2_l;
    (* ram_style = "distributed" *)
    reg [23:0] ff [0:3];                    // Ladepuffer {last, n, Wert}
    reg [1:0]  ff_wp, ff_rp;
    reg [2:0]  ff_n;

    // ------------------------------------------------------------ Hilfsfunktionen
    // (a - b) mod R für a, b < R <= 8192 (13 bit modulo 8192 gerechnet; das Ergebnis ist < R)
    function [12:0] abst;
        input [12:0] a;
        input [12:0] b;
        input [12:0] r13;
        begin
            abst = (a >= b) ? (a - b) : (a - b + r13);
        end
    endfunction

    // (x + 1) mod R für x < R
    function [12:0] plus1;
        input [12:0] x;
        input [12:0] r_m1;
        begin
            plus1 = (x == r_m1) ? 13'd0 : (x + 13'd1);
        end
    endfunction

    // Begrenzung auf -255 ... +255 (x im Bereich -286 ... +286, 10 bit Zweierkomplement)
    function [8:0] sat9;
        input [9:0] x;
        begin
            if (!x[9])
                sat9 = x[8] ? 9'h0FF : x[8:0];
            else
                sat9 = (x[9:8] != 2'b11 || x[7:0] == 8'd0) ? 9'h101 : x[8:0];
        end
    endfunction

    // höchstes gesetztes Bit
    function [5:0] hoechste;
        input [45:0] m;
        integer i;
        begin
            hoechste = 6'd0;
            for (i = 0; i < 46; i = i + 1)
                if (m[i])
                    hoechste = i[5:0];
        end
    endfunction

    // ------------------------------------------------------------ kombinatorisch
    wire [6:0]  kbf    = bg1 ? 7'd22 : 7'd10;
    wire [12:0] g0_rv  = (rv == 2'd0) ? g0_0 : (rv == 2'd1) ? g0_1 : (rv == 2'd2) ? g0_2 : g0_3;
    wire [12:0] d0_rv  = (g0_rv < fa) ? g0_rv : (g0_rv + nf);
    wire [3:0]  rv_bit = 4'b0001 << rv;
    wire [3:0]  cov    = {(off3 < elen), (off2 < elen), (off1 < elen), (off0 < elen)};
    wire        gilt   = |(rset & cov);     // Position von einer Sendung in rset abgedeckt
    wire        frisch = neu || !bel || (zq[53:50] != stufe);

    // Phase A
    wire        acc    = sb_valid && (st == E_A) && (nrx != elen);
    wire        a0_g   = gilt || ({1'b0, na} >= rlen);
    wire        ga_um  = (ga == rm1);                               // nächster Ringindex ist 0 (Umlauf)
    wire        ga_fa  = ga_um ? fa0 : (ga == fam1);                // nächster Ringindex ist Fa
    wire [9:0]  a2_alt = a2_g ? {hb_rdata[8], hb_rdata} : 10'd0;
    wire [9:0]  a2_sum = a2_alt + {{4{a2_q[5]}}, a2_q};
    wire [6:0]  a_zeile = col - kbf;

    // Phase B
    wire        b_iss  = (st == E_B) && !b_done && (cred != 3'd4);
    wire        b_p    = (col < 7'd2);                              // punktierte Spalten 0, 1
    wire        b_f    = (nb >= kbit) && (nb < kgross);             // Füllbit
    wire        b_r    = !b_p && !b_f && (db < ncb);                // Ringposition
    wire        b_g    = b_r && gilt;
    wire        b_l    = (col == lastcol) && (pos == zcm1);
    wire [1:0]  b_kind = b_g ? 2'd2 : (b_f ? 2'd1 : 2'd0);
    wire [8:0]  b2_wert = (b2_k == 2'd2) ? hb_rdata : ((b2_k == 2'd1) ? 9'h0FF : 9'h000);
    wire        ff_pop = c_ld_valid && c_ld_ready;

    assign job_ready   = (st == E_IDLE);
    assign busy        = (st != E_IDLE);
    assign rom_ten     = ten_r;
    assign rom_taddr   = taddr_r;
    assign sb_re       = (st == E_A) && (ri != elen) && (offen != OFFEN_I[4:0]);
    assign sb_idx      = ri;
    assign hb_re       = s_v || (b_iss && b_g);
    assign hb_raddr    = {platz, s_v ? da : db[12:0]};
    assign hb_we       = a3_v;
    assign hb_waddr    = {platz, a3_d};
    assign hb_wdata    = a3_s;
    assign c_job_valid = (st == E_CJOB);
    assign c_job_stufe = stufe;
    assign c_job_maske = maske;
    assign c_job_maxit = maxit;
    assign c_ld_valid  = (ff_n != 3'd0);
    assign {c_ld_last, c_ld_addr, c_ld_data} = ff[ff_rp];

    // ------------------------------------------------------------ Steuerung
    always @(posedge clk) begin
        job_err <= 1'b0;
        rmax    <= hoechste(maske);         // läuft mit; im Zustand E_CJOB steht die Maske seit 4 Takten
        case (st)
            E_IDLE: begin
                if (job_valid) begin
                    stufe   <= job_stufe;
                    rv      <= job_rv;
                    neu     <= job_neu;
                    platz   <= job_platz;
                    maxit   <= job_maxit;
                    zq      <= zst[job_platz];
                    bel     <= belegt[job_platz];
                    taddr_r <= {2'b00, job_stufe, 4'b0000} + {3'b000, job_stufe, 3'b000};    // 24*Stufe
                    ten_r   <= 1'b1;
                    tcnt    <= 5'd0;
                    st      <= E_TAB;
                end
            end
            E_TAB: begin                    // Wort i des Stufenplatzes liegt bei tcnt = i + 2 an
                taddr_r <= taddr_r + 10'd1;
                tcnt    <= tcnt + 5'd1;
                case (tcnt)
                    5'd2:  bg1    <= (rom_tdata[1:0] == 2'd1);
                    5'd3:  zc     <= rom_tdata[8:0];
                    5'd5:  kbit   <= rom_tdata[13:0];
                    5'd7:  elen   <= rom_tdata[12:0];
                    5'd9:  kgross <= rom_tdata[13:0];
                    5'd10: nf     <= rom_tdata[12:0];
                    5'd11: fa     <= rom_tdata[12:0];
                    5'd12: ncb    <= rom_tdata[13:0];
                    5'd13: rlen   <= rom_tdata[13:0];
                    5'd18: g0_0   <= rom_tdata[12:0];
                    5'd19: g0_1   <= rom_tdata[12:0];
                    5'd20: g0_2   <= rom_tdata[12:0];
                    5'd21: g0_3   <= rom_tdata[12:0];
                    default: ;
                endcase
                if (tcnt == 5'd19)
                    ten_r <= 1'b0;          // Wort 19 war die letzte Adresse
                if (tcnt == 5'd21) begin
                    if (zc == 9'd0 || {1'b0, platz} >= H_I[3:0]) begin
                        job_err <= 1'b1;
                        st      <= E_IDLE;
                    end else begin
                        st <= E_VOR;
                    end
                end
            end
            E_VOR: begin
                if (frisch) begin
                    rset  <= 4'd0;
                    maske <= 46'hF;
                end else begin
                    rset  <= zq[49:46];
                    maske <= zq[45:0];
                end
                ga   <= g0_rv;
                da   <= d0_rv;
                xr   <= {1'b0, d0_rv} + {4'd0, zc, 1'b0};
                col  <= 7'd0;
                off0 <= abst(g0_rv, g0_0, rlen[12:0]);
                off1 <= abst(g0_rv, g0_1, rlen[12:0]);
                off2 <= abst(g0_rv, g0_2, rlen[12:0]);
                off3 <= abst(g0_rv, g0_3, rlen[12:0]);
                rm1  <= rlen[12:0] - 13'd1;
                fam1 <= fa - 13'd1;
                fa0  <= (fa == 13'd0);
                fanf <= fa + nf;
                zcm1 <= zc - 9'd1;
                st   <= E_DIV;
            end
            E_DIV: begin                    // Spalte von d0 + 2*Zc: so oft Zc abziehen, wie es geht
                if (xr >= {5'd0, zc}) begin
                    xr  <= xr - {5'd0, zc};
                    col <= col + 7'd1;
                end else begin
                    pos   <= xr[8:0];
                    ri    <= 13'd0;
                    nrx   <= 13'd0;
                    na    <= 13'd0;
                    offen <= 5'd0;
                    st    <= E_A;
                end
            end
            E_A: begin
                if (sb_re)
                    ri <= ri + 13'd1;
                if (acc)
                    nrx <= nrx + 13'd1;
                offen <= offen + {4'd0, sb_re} - {4'd0, acc};
                if (s_v) begin              // Position des Strombits na weiterzählen
                    na <= na + 13'd1;
                    ga <= ga_um ? 13'd0 : (ga + 13'd1);
                    if (ga_fa) begin                // Sprung über die Füllbits: Kodebit K, Spalte Kbf
                        da  <= fanf;
                        col <= kbf;
                        pos <= 9'd0;
                    end else if (ga_um) begin       // Umlauf: d = 0, Spalte 2
                        da  <= 13'd0;
                        col <= 7'd2;
                        pos <= 9'd0;
                    end else begin
                        da <= da + 13'd1;
                        if (pos == zcm1) begin
                            col <= col + 7'd1;
                            pos <= 9'd0;
                        end else begin
                            pos <= pos + 9'd1;
                        end
                    end
                    off0 <= plus1(off0, rm1);
                    off1 <= plus1(off1, rm1);
                    off2 <= plus1(off2, rm1);
                    off3 <= plus1(off3, rm1);
                    if (col >= kbf)
                        maske <= maske | (46'd1 << a_zeile[5:0]);
                end
                if (na == elen && nrx == elen && !s_v && !a1_v && !a2_v && !a3_v)
                    st <= E_CJOB;
            end
            E_CJOB: begin
                if (c_job_ready) begin
                    belegt[platz] <= 1'b1;
                    rset    <= rset | rv_bit;
                    lastcol <= kbf + {1'b0, rmax};
                    nb      <= 14'd0;
                    db      <= 14'd0;
                    col     <= 7'd0;
                    pos     <= 9'd0;
                    off0    <= abst(13'd0, g0_0, rlen[12:0]);
                    off1    <= abst(13'd0, g0_1, rlen[12:0]);
                    off2    <= abst(13'd0, g0_2, rlen[12:0]);
                    off3    <= abst(13'd0, g0_3, rlen[12:0]);
                    b_done  <= 1'b0;
                    st      <= E_B;
                end
            end
            E_B: begin
                if (b_iss) begin
                    nb <= nb + 14'd1;
                    if (!b_p)
                        db <= db + 14'd1;
                    if (pos == zcm1) begin
                        col <= col + 7'd1;
                        pos <= 9'd0;
                    end else begin
                        pos <= pos + 9'd1;
                    end
                    if (b_r) begin
                        off0 <= plus1(off0, rm1);
                        off1 <= plus1(off1, rm1);
                        off2 <= plus1(off2, rm1);
                        off3 <= plus1(off3, rm1);
                    end
                    if (b_l)
                        b_done <= 1'b1;
                end
                if (ff_pop && c_ld_last)
                    st <= E_WAIT;
            end
            default: begin                  // E_WAIT
                if (c_fertig)
                    st <= E_IDLE;
            end
        endcase
        if (rst) begin
            st      <= E_IDLE;
            ten_r   <= 1'b0;
            job_err <= 1'b0;
            belegt  <= 8'd0;
        end
    end

    // Zustand des Platzes zurückschreiben (verteilter Speicher)
    always @(posedge clk) begin
        if (st == E_CJOB && c_job_ready)
            zst[platz] <= {stufe, rset | rv_bit, maske};
    end

    // ------------------------------------------------------------ Phase A: Eingangsregister, Lesen, Addieren, Schreiben
    always @(posedge clk) begin
        s_v  <= acc;
        s_q  <= (sb_data == 6'b100000) ? 6'b100001 : sb_data;
        a1_v <= s_v;
        a1_q <= s_q;
        a1_d <= da;
        a1_g <= a0_g;
        a2_v <= a1_v;
        a2_q <= a1_q;
        a2_d <= a1_d;
        a2_g <= a1_g;
        a3_v <= a2_v;                       // Pufferwort liegt an (2 Takte nach dem Lesen)
        a3_d <= a2_d;
        a3_s <= sat9(a2_sum);
        if (rst) begin
            s_v  <= 1'b0;
            a1_v <= 1'b0;
            a2_v <= 1'b0;
            a3_v <= 1'b0;
        end
    end

    // ------------------------------------------------------------ Phase B: Lesen, Auswahl, Ladepuffer
    always @(posedge clk) begin
        b1_v <= b_iss;
        b1_k <= b_kind;
        b1_n <= nb;
        b1_l <= b_l;
        b2_v <= b1_v;
        b2_k <= b1_k;
        b2_n <= b1_n;
        b2_l <= b1_l;
        if (rst) begin
            b1_v <= 1'b0;
            b2_v <= 1'b0;
        end
    end

    always @(posedge clk) begin
        if (b2_v)
            ff[ff_wp] <= {b2_l, b2_n, b2_wert};
    end

    always @(posedge clk) begin
        if (b2_v)
            ff_wp <= ff_wp + 2'd1;
        if (ff_pop)
            ff_rp <= ff_rp + 2'd1;
        ff_n <= ff_n + {2'd0, b2_v} - {2'd0, ff_pop};
        cred <= cred + {2'd0, b_iss} - {2'd0, ff_pop};
        if (rst || st == E_CJOB) begin
            ff_wp <= 2'd0;
            ff_rp <= 2'd0;
            ff_n  <= 3'd0;
            cred  <= 3'd0;
        end
    end

    // nicht benutzte Bits: ROM-Wort oben, Übertrag der Zeilennummer
    wire unused_bits = &{1'b0, rom_tdata[17:14], a_zeile[6]};
endmodule

`default_nettype wire
