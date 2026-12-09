// ng_ldpc_rom.v - Basisgraph-ROM, Zeiger- und Stufentabelle des LDPC-Wegs von HNAP-NG (5G-NR-LDPC, BG1/BG2)
//
// Zwei Festwertspeicher mit je zwei unabhaengigen Leseports: Port a fuer den Kodierer (ng_ldpc_enc), Port b fuer den
// Decoder (wie hnap_ilv_rom: ein ROM, beide Richtungen). Inhalt erzeugt ng/rtl/gen/ldpc_rom.py aus denselben Tabellen
// wie die Simulation (ng/sim/ldpc_fest.py: kantenliste, Kode, stufe_info; NCB_MAX = 8192); Dateien
// ng/rtl/rom/ldpc_kanten.hex und ng/rtl/rom/ldpc_tabelle.hex (eine Hexzahl je Zeile, 5 Stellen, Zeile = Adresse).
//
// Kanten-ROM (KROM), 4096 x 18 bit, Adresse 12 bit:
//   Wort = [17] 0 | [16] L = letzte Kante der Zeile | [15:9] Basisspalte c | [8:0] Verschiebung s mod Zc
//   ([15:0] = Kantenwort von ng/sim/ldpc_vektoren.py tab/kanten.hex). Die 14 Paare (BG, Zc) der Stufentabelle
//   aufsteigend (BG1 Zc 36, 72, 80, 112, 120, 144, 160 ab 0, 316, 632, 948, 1264, 1580, 1896; BG2 Zc 26, 44, 72, 104,
//   144, 208, 288 ab 2212, 2409, 2606, 2803, 3000, 3197, 3394), je Paar ALLE M Zeilen (BG1 46, BG2 42, auch die
//   Erweiterungszeilen fuer Zusatzredundanz), je Zeile die Kanten aufsteigend nach Spalte (= Kantenreihenfolge des
//   Decoders, ldpc_fest Kopf (6)); 3591 Kanten belegt, Rest 0. Pruefgleichung j (0 ... Zc-1) der Zeile r verknuepft
//   je Kante das Kodebit c*Zc + (j + s) mod Zc.
//
// Tabellen-ROM (TROM), 1024 x 18 bit, Adresse 10 bit:
//      0 ... 383  Stufentabelle, 16 Plaetze zu 24 Worten, Stufe n ab 24*n (Platz 15 leer: alle 0, Zc = 0)
//    384 ... 1013 Zeigertabelle, je Paar (Reihenfolge wie im KROM) M + 1 Worte: Wort r = [17:12] Grad d_r,
//                 [11:0] KROM-Adresse der ersten Kante der Zeile r; Wort M = [11:0] Ende des Paares, [17:12] 0
//   1014 ... 1023 0
//   Stufenplatz, Wort i:  0 BG (1/2)   1 Zc   2 Qm   3 k (Nutzbits samt Pruefsumme)   4 k/8   5 E (Sendebits)
//     6 C' = (E/Qm) mod R   7 K = Kbf*Zc   8 nF = K - k (Fuellbits)   9 Fa = k - 2*Zc (erste Fuellposition im Ring)
//    10 Ncb = min(Nmutter, 8192)   11 R = Ncb - nF (Ring ohne Fuellbits)   12...15 k0(rv 0...3)
//    16...19 g0(rv 0...3) = Index der ersten Nicht-Fuellposition ab k0 im Ring ohne Fuellbits
//    20 Zeigerbasis (TROM-Adresse des Zeigers fuer Zeile 0 des Paares)   21 rl = letzte Zeile, die der Kodierer
//    rechnet = max(3, floor((Ncb + 2*Zc - 1)/Zc) - Kbf)   22 a' = Kernverschiebung, p0 = rot(l0^l1^l2^l3, a')
//    23 Stufennummer (Kontrollwort)
//   Ringindex G = 0 ... R-1 -> Ringposition d = G (G < Fa) bzw. G + nF, Kodebit d + 2*Zc; Strombit e[n] der Sendung
//   rv bei G = (g0(rv) + n) mod R. Ausfuehrlich: Kopf von ng/rtl/gen/ldpc_rom.py.
//
// Nutzung durch den Decoder (Port b): je Auftrag den Stufenplatz lesen (Ncb, Fa, nF, R, g0 fuer die
// Ratenrueckgewinnung in Stromreihenfolge, Zeigerbasis); je Schicht r der Zeilenmaske den Zeiger
// TROM[Zeigerbasis + r] lesen (Startadresse und Grad d_r; Zeilen ausserhalb der Maske werden so uebersprungen) und
// die d_r Kanten ab dieser Adresse aus dem KROM (Spalte, Verschiebung; L markiert das Zeilenende, auch ohne Grad
// nutzbar). Port b ist vom Kodierer voellig unabhaengig (echter Zweiport-Lesebetrieb), beide duerfen in jedem Takt
// lesen.
//
// Ports (je Speicher x = k, t und Port p = a, b):
//   p_xen    Lesefreigabe. p_xen = 1 im Takt T: p_xdata zeigt ab Takt T + 2 das Wort an p_xaddr (Latenz 2:
//            Blockspeicher mit Ausgangsregister) und haelt es, bis eine neue Leseanforderung durchlaeuft.
//   p_xaddr  Adresse, p_xdata 18 bit. Kein Reset (Ausgangsregister des Blockspeichers); bis zum ersten Lesen unbestimmt.
//
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, nach Verdrahtung, ng/tb/ldpc_enc/ergebnis.txt): KROM 2 RAMB36,
// TROM 1 RAMB18, beide mit Ausgangsregister (DOA_REG = DOB_REG = 1), 11 LUT, 0 FF.
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_rom #(
    parameter KANTEN_DATEI  = "ldpc_kanten.hex",     // $readmemh, 4096 Worte zu 18 bit
    parameter TABELLE_DATEI = "ldpc_tabelle.hex"     // $readmemh, 1024 Worte zu 18 bit
) (
    input  wire        clk,
    // Port a (Kodierer)
    input  wire        a_ken,
    input  wire [11:0] a_kaddr,
    output reg  [17:0] a_kdata,
    input  wire        a_ten,
    input  wire [9:0]  a_taddr,
    output reg  [17:0] a_tdata,
    // Port b (Decoder)
    input  wire        b_ken,
    input  wire [11:0] b_kaddr,
    output reg  [17:0] b_kdata,
    input  wire        b_ten,
    input  wire [9:0]  b_taddr,
    output reg  [17:0] b_tdata
);
    (* rom_style = "block" *)
    reg [17:0] kmem [0:4095];
    (* rom_style = "block" *)
    reg [17:0] tmem [0:1023];

    initial begin
        $readmemh(KANTEN_DATEI, kmem);
        $readmemh(TABELLE_DATEI, tmem);
    end

    reg [17:0] a_k1;
    reg [17:0] b_k1;
    reg [17:0] a_t1;
    reg [17:0] b_t1;

    // Kanten-ROM: Lesen mit Ausgangsregister, Port a
    always @(posedge clk) begin
        if (a_ken)
            a_k1 <= kmem[a_kaddr];
        a_kdata <= a_k1;
    end

    // Kanten-ROM, Port b
    always @(posedge clk) begin
        if (b_ken)
            b_k1 <= kmem[b_kaddr];
        b_kdata <= b_k1;
    end

    // Tabellen-ROM, Port a
    always @(posedge clk) begin
        if (a_ten)
            a_t1 <= tmem[a_taddr];
        a_tdata <= a_t1;
    end

    // Tabellen-ROM, Port b
    always @(posedge clk) begin
        if (b_ten)
            b_t1 <= tmem[b_taddr];
        b_tdata <= b_t1;
    end
endmodule

`default_nettype wire
