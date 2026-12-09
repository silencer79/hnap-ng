// ng_ldpc_dec.v - vollständiger LDPC-Decoder (5G NR, BG1/BG2) von HNAP-NG mit Ratenrückgewinnung und
// Wiederholungspuffer (Zusatzredundanz, Redundanzversionen 0-3)
//
// Funktion: Bit für Bit gleich dem Festkommamodell ng/sim/ldpc_fest.py mit dem festgelegten Satz ldpc_fest.FEST
// (W_K = 6, W_L = 9, W_R = 6, Normierung floor(3x/4), NCB_MAX = 8192): je Sendung Pufferinhalt (Kopf (3)),
// Zeilenmaske (4), Startinhalt und Inhalt des Softwertspeichers nach jedem Durchlauf (5)-(6), Nutzbits (7), Zahl der
// Durchläufe und Merker (8). Prüfstand ng/tb/ldpc_dec (Vektoren aus ng/sim/ldpc_vektoren.py).
//
// Aufbau:
//   ng_ldpc_dec_in    Eingangsstufe: Auftrag, Stufenplatz, Zustand der Pufferplätze, Ratenrückgewinnung in
//                     Stromreihenfolge mit Addition im Wiederholungspuffer, Zeilenmaske, Laden des Kerns
//   ng_ldpc_dec_harq  Wiederholungspuffer H x 8192 x 9 bit (Blockspeicher)
//   ng_ldpc_dec_core  Decoderkern (geschichtetes normiertes Min-Sum, P = 4 Spuren; mit ng_ldpc_dec_spur,
//                     ng_ldpc_dec_vz, ng_ldpc_dec_ram)
//   Das ROM ng_ldpc_rom liegt außerhalb (gemeinsam mit dem Kodierer ng_ldpc_enc an Port a); dieser Decoder benutzt
//   Port b. Eingangsstufe und Kern lesen nie gleichzeitig (die Eingangsstufe nur in den 22 Takten nach der Annahme
//   eines Auftrags, wenn der Kern ruht); das Tabellen-ROM wird hier umgeschaltet, das Kanten-ROM gehört dem Kern.
//
// Schnittstellen (Übernahme bei valid & ready an der Taktflanke; synchroner Reset rst):
//   Auftrag   job_valid/job_ready, job_stufe[3:0] (Platz der Stufentabelle), job_rv[1:0] (Redundanzversion),
//             job_neu (1 = neue Daten: der Pufferplatz beginnt leer), job_platz[2:0] (Pufferplatz 0 ... H-1),
//             job_maxit[4:0] (höchstens so viele Durchläufe, 1 ... 31; 0 wirkt wie 1). job_ready = 1 nur im
//             Ruhezustand (busy = 0); Aufträge laufen streng nacheinander. Eine Sendung mit job_neu = 0 auf einem
//             Platz, der seit dem Reset unbenutzt ist oder zuletzt eine andere Stufe hatte, wirkt wie job_neu = 1.
//             job_err einen Takt 1, wenn der Stufenplatz leer ist (Zc = 0, Platz 15) oder job_platz >= H: keine
//             Anforderung, keine Ausgabe, Zustand des Pufferplatzes unverändert.
//   Softwerte sb_re/sb_idx[12:0] -> sb_valid/sb_data[5:0]: Strombit i = sb_idx des ratenangepassten Stroms e
//             (vor dem Bitverschachteler; TS 38.212 §5.4.2.1), aufsteigend 0 ... E-1. Antwort W_K = 6 bit
//             Zweierkomplement (positiv = Bit 0) in derselben Reihenfolge nach beliebiger Latenz >= 1 Takt, je
//             Anforderung genau eine; höchstens SB_OFFEN offen (wie hnap_viterbi27.v; der Integrator liest dafür den
//             Softpuffer an der Stelle, an die der Demapper das Strombit i geschrieben hat - der Bitverschachteler
//             f[i + j*Qm] = e[i*E/Qm + j] wird stromauf über die Schreibadresse aufgelöst, ldpc_fest Kopf (1)).
//   Ausgabe   out_valid/out_ready/out_data[7:0]/out_last: k/8 Nutzbytes aufsteigend, Bit 7 von Byte j = Nutzbit 8j;
//             out_its[4:0] = Durchläufe, out_merker = 1: Abbruch im Lauf (Syndrom aller benutzten Zeilen erfüllt);
//             beide gelten ab dem ersten out_valid. Merker 1 heißt nicht "richtig dekodiert": auch ein falsches
//             Kodewort erfüllt das Syndrom (Gegenprüfung: an Stufe 0 nahe der Schwelle 5 solche Blöcke in 240 000,
//             ng/tb/gp_ldpc/log/gp_schwelle.txt:8). Gültig ist der Block erst nach der Prüfsumme (außerhalb); den
//             Platz gibt der nächste Auftrag mit job_neu = 1 frei.
//   ROM       rom_t* / rom_k*: Port b von ng_ldpc_rom (Latenz 2).
//   busy      1 von der Annahme des Auftrags bis zur Übernahme des letzten Bytes.
//   it_puls   Prüfhilfe des Kerns (1 Takt nach jedem Durchlauf), darf offen bleiben.
//   rst       jederzeit: Decoder in den Ruhezustand, laufender Block verloren, ALLE Pufferplätze leer.
//
// Zeitverhalten (Takte von der Annahme bis zur Übernahme des letzten Bytes, beide mitgezählt; Softwert-Latenz L fest,
// Ausgabe ohne Lücken; im Prüfstand je Auftrag taktgenau bestätigt mit L = 1, 7, 8 und 12):
//   T = 30 + c0 + L + E + B + T_Kern
//   c0 = Spalte des ersten Strombits = (d0 + 2*Zc) div Zc, d0 = Ringposition von g0(rv) (rv0: c0 = 2);
//   B  = Takte, um die die Grenze der offenen Anforderungen bremst. Ein Platz der Grenze ist von der Anforderung
//        bis einen Takt nach ihrer Antwort belegt, also L + 1 Takte: bis L = SB_OFFEN - 1 bremst nichts (B = 0); ab
//        L >= SB_OFFEN kommen SB_OFFEN Anforderungen je L + 1 Takte (Durchsatz SB_OFFEN/(L + 1)) und
//        B = ((E - 1) div SB_OFFEN)*(L + 1 - SB_OFFEN); bei L = SB_OFFEN = 8 also +129 ... +519 Takte (E = 1040 ...
//        4160).
//   T_Kern = 93 + N + I*(6 + Summe über die benutzten Zeilen (d_r*(Zc/P + 1) + 13)) + (k/8)*(24/P + 1) nach
//   ng_ldpc_dec_core.v (N = (Kbf + r_max + 1)*Zc geladene Werte, I Durchläufe, d_r Grad der Zeile r).
//   Gemessen (Prüfstand, Lauf "voll", L = 1): ungünstigster Fall mit 20 Durchläufen ist Stufe 14 nach allen vier
//   Redundanzversionen mit rv3 als letzter Sendung (c0 = 45): 229 440 Takte = 57,6 % von 398 438 (15 OFDM-Symbole);
//   endet die Folge mit rv1 (rv 0, 2, 3, 1; c0 = 15), sind es 229 410. Erste Sendung (rv0), 20 Durchläufe:
//   höchstens 104 624 Takte (Stufe 13) = 26,3 %. job_maxit erlaubt bis 31 Durchläufe; damit braucht Stufe 14 (alle
//   Zeilen, rv3 zuletzt) 346 832 Takte = 87,0 %. Dazu kommen B und Gegendruck am Ausgang. Tabelle je Stufe in
//   ng/tb/ldpc_dec/ergebnis.txt.
//
// Speicher: Wiederholungspuffer H*8192 Positionen x 9 bit (H = 8: 589 824 bit, 16 RAMB36), Kern 4 x 4096 x 9
// (Softwertspeicher, 4 RAMB36) und 2048 x 144 (Prüfknoten-Nachrichten, 8 RAMB36), Zustand der Plätze 8 x 54 bit und
// Ladepuffer 4 x 24 bit (verteilter Speicher).
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context, 10 ns, nach Verdrahtung; ergebnis.txt, Abschnitt
// Synthese): ng_ldpc_dec 2056 LUT, 1848 FF, 28 RAMB36, 0 DSP, 0 Latches (davon Eingangsstufe 852 LUT / 640 FF,
// Puffer 79 LUT / 8 FF / 16 RAMB36, Kern 1117 LUT / 1200 FF / 12 RAMB36); WNS +1,788 ns.
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_dec #(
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
    output wire        job_err,
    // Softwerte
    output wire        sb_re,
    output wire [12:0] sb_idx,
    input  wire        sb_valid,
    input  wire [5:0]  sb_data,
    // Nutzbytes
    output wire        out_valid,
    output wire [7:0]  out_data,
    output wire        out_last,
    input  wire        out_ready,
    output wire [4:0]  out_its,
    output wire        out_merker,
    output wire        busy,
    output wire        it_puls,
    // ROM, Port b von ng_ldpc_rom
    output wire        rom_ten,
    output wire [9:0]  rom_taddr,
    input  wire [17:0] rom_tdata,
    output wire        rom_ken,
    output wire [11:0] rom_kaddr,
    input  wire [17:0] rom_kdata
);
    // Eingangsstufe <-> Kern
    wire        c_job_valid, c_job_ready, c_job_err;
    wire [3:0]  c_job_stufe;
    wire [45:0] c_job_maske;
    wire [4:0]  c_job_maxit;
    wire        c_ld_valid, c_ld_ready, c_ld_last;
    wire [13:0] c_ld_addr;
    wire [8:0]  c_ld_data;
    wire        c_out_valid, c_out_last, c_busy;
    wire        i_busy;
    // Tabellen-ROM
    wire        i_ten, c_ten;
    wire [9:0]  i_taddr, c_taddr;
    // Wiederholungspuffer
    wire        hb_we, hb_re;
    wire [15:0] hb_waddr, hb_raddr;
    wire [8:0]  hb_wdata, hb_rdata;

    wire        c_fertig = c_out_valid && out_ready && c_out_last;

    ng_ldpc_dec_in #(.H(H), .SB_OFFEN(SB_OFFEN)) u_in (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_rv(job_rv), .job_neu(job_neu),
        .job_platz(job_platz), .job_maxit(job_maxit), .job_err(job_err),
        .sb_re(sb_re), .sb_idx(sb_idx), .sb_valid(sb_valid), .sb_data(sb_data),
        .rom_ten(i_ten), .rom_taddr(i_taddr), .rom_tdata(rom_tdata),
        .hb_we(hb_we), .hb_waddr(hb_waddr), .hb_wdata(hb_wdata), .hb_re(hb_re), .hb_raddr(hb_raddr),
        .hb_rdata(hb_rdata),
        .c_job_valid(c_job_valid), .c_job_ready(c_job_ready), .c_job_stufe(c_job_stufe), .c_job_maske(c_job_maske),
        .c_job_maxit(c_job_maxit),
        .c_ld_valid(c_ld_valid), .c_ld_ready(c_ld_ready), .c_ld_addr(c_ld_addr), .c_ld_data(c_ld_data),
        .c_ld_last(c_ld_last), .c_fertig(c_fertig), .busy(i_busy)
    );

    ng_ldpc_dec_harq #(.H(H)) u_harq (
        .clk(clk), .we(hb_we), .waddr(hb_waddr), .wdata(hb_wdata), .re(hb_re), .raddr(hb_raddr), .rdata(hb_rdata)
    );

    ng_ldpc_dec_core u_core (
        .clk(clk), .rst(rst),
        .job_valid(c_job_valid), .job_ready(c_job_ready), .job_stufe(c_job_stufe), .job_maske(c_job_maske),
        .job_maxit(c_job_maxit), .job_err(c_job_err),
        .ld_valid(c_ld_valid), .ld_ready(c_ld_ready), .ld_addr(c_ld_addr), .ld_data(c_ld_data), .ld_last(c_ld_last),
        .out_valid(c_out_valid), .out_data(out_data), .out_last(c_out_last), .out_ready(out_ready),
        .out_its(out_its), .out_merker(out_merker), .busy(c_busy), .it_puls(it_puls),
        .rom_ten(c_ten), .rom_taddr(c_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );

    assign out_valid = c_out_valid;
    assign out_last  = c_out_last;
    assign busy      = i_busy || c_busy;
    assign rom_ten   = i_ten || c_ten;
    assign rom_taddr = i_ten ? i_taddr : c_taddr;

    // job_err des Kerns kommt nicht vor: die Eingangsstufe gibt einen leeren Stufenplatz nicht weiter
    wire unused_bits = &{1'b0, c_job_err};
endmodule

`default_nettype wire
