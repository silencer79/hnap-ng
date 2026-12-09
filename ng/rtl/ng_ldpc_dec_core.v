// ng_ldpc_dec_core.v - Kern des LDPC-Decoders (5G NR, BG1/BG2) für HNAP-NG: geschichtetes normiertes Min-Sum
//
// Funktion: Bit für Bit gleich dem Festkommamodell ng/sim/ldpc_fest.py, Kopf (5)-(8), mit dem festgelegten Satz
// ldpc_fest.FEST: L und Q 9 bit (-255 ... +255, sättigend), Betrag der Prüfknoten-Nachricht 6 bit (0 ... 63),
// Normierung floor(3x/4), Schichten streng nacheinander in aufsteigender Zeile, Kanten aufsteigend nach
// Basisspalte, t* = erstes Minimum, Q = 0 zählt positiv, L = 0 ergibt Bit 0, Schreibsperre der Füllbits, Abbruch im
// Lauf (Durchlauf ohne Vorzeichenwechsel und mit gerader Parität aller Prüfknoten). Gleich sind: Softwertspeicher
// nach jedem Durchlauf, Nutzbytes, Zahl der Durchläufe, Merker (Prüfstand ng/tb/ldpc_dec_core). Die Regeln
// "t* = erstes Minimum" und "Q = 0 zählt positiv" ändern nur das gestauchte Wort, nie R oder L (bei gleichem
// Minimum ist rho2 = rho1; bei Q = 0 ist rho1 = 0, und sigma_t und pi kippen gemeinsam).
// Nicht im Kern: Ratenrückgewinnung, Wiederholungspuffer, Zeilenauswahl (Kopf (2)-(4)); das Modul darüber lädt den
// Softwertspeicher über die Ladeschnittstelle und gibt die Zeilenmaske mit dem Auftrag.
//
// Schnittstellen (Übernahme bei valid & ready an der Taktflanke; synchroner Reset rst):
//   Auftrag  job_valid/job_ready, job_stufe[3:0] (Platz der Stufentabelle in ng_ldpc_rom), job_maske[45:0] (Bit r =
//            Zeile r des Basisgraphen wird benutzt, ldpc_fest Kopf (4)), job_maxit[4:0] (höchstens so viele
//            Durchläufe, 1 ... 31; 0 wirkt wie 1). job_ready = 1 nur im Ruhezustand (busy = 0).
//            Zeilen über rl (Stufentabelle Wort 21: letzte Zeile, deren Paritätsspalte im Ringpuffer liegt) werden
//            nicht gerechnet, auch wenn ihr Maskenbit gesetzt ist (das Modell erzeugt solche Masken nie; so reichen
//            die Speicher für jede Maske). Die Maske muss mindestens eine Zeile <= rl enthalten.
//            Ein Stufenplatz mit Zc = 0 (Platz 15) ist unbelegt: job_err ist einen Takt 1, der Kern kehrt ohne Laden
//            und ohne Ausgabe in den Ruhezustand zurück.
//   Laden    ld_valid/ld_ready, ld_addr[13:0] = Kodebit-Index n = c*Zc + i (Spalte c, Position i), ld_data[8:0] = L
//            (Zweierkomplement, -255 ... +255; -256 ist nicht erlaubt), ld_last mit dem letzten Wert. 1 Wert je
//            Takt, Reihenfolge beliebig. ld_ready kommt 93 Takte nach der Annahme des Auftrags (Stufentabelle lesen,
//            Spaltentabelle aufbauen). Zu laden ist der ganze Startinhalt nach ldpc_fest Kopf (5) für die Spalten
//            0 ... Kbf + r_max (r_max = höchste Zeile der Maske): punktierte Spalten 0, Füllbits k <= n < K mit
//            +255, Ringpositionen ab Ncb mit 0, sonst der Pufferinhalt. Nicht geladene Positionen behalten den
//            Inhalt des vorigen Blocks. Mit ld_last beginnt das Dekodieren.
//   Ausgabe  out_valid/out_ready/out_data[7:0]/out_last: k/8 Nutzbytes aufsteigend, Bit 7 von Byte j = Nutzbit 8j
//            (Hartentscheidung [L < 0] nach dem letzten Durchlauf). out_valid und out_data bleiben bis zur
//            Übernahme stehen. out_its[4:0] = Zahl der Durchläufe, out_merker = 1, wenn der letzte Durchlauf ruhig
//            war (Syndrom aller benutzten Zeilen erfüllt); beide gelten ab dem ersten out_valid und bleiben bis zum
//            Ende des letzten Durchlaufs des nächsten Blocks stehen.
//   ROM      Port b von ng_ldpc_rom (rom_t* Tabellen-ROM, rom_k* Kanten-ROM): rom_xen im Takt T -> rom_xdata ab
//            T + 2 gültig (Latenz 2 fest eingerechnet). Der Kern liest nur in den 24 Takten nach der Annahme des
//            Auftrags (Stufenplatz: Zc, k, K, Zeigerbasis, rl) und beim Dekodieren (von ld_last bis zum Ende des
//            letzten Durchlaufs: je Schicht den Zeiger, je Kante das Kantenwort). Im Ruhezustand, während
//            ld_ready = 1 und während der Ausgabe sind rom_ten = rom_ken = 0; das Modul darüber kann Port b dann
//            über einen Umschalter selbst benutzen (Stufenplatz für die Ratenrückgewinnung).
//   busy     1 von der Annahme des Auftrags bis zur Übernahme des letzten Bytes.
//   rst      jederzeit erlaubt: der Kern geht in den Ruhezustand, der laufende Block ist verloren (neu aufgeben).
//   it_puls  einen Takt 1 nach jedem Durchlauf, wenn alle Schreibzugriffe des Durchlaufs im Speicher stehen und
//            noch nichts Neues begonnen hat (Prüfhilfe: der Prüfstand vergleicht dann den Softwertspeicher).
//
// Aufbau (ng/fpga/ldpc_architektur.md §2: kantenseriell, P Prüfknoten derselben Schicht gleichzeitig):
//   P = 4 Spuren (ng_ldpc_dec_spur), bei Zc nicht durch 4 teilbar P = 2 (Zc = 26; Spuren 2 und 3 ruhen). Zc muss
//   gerade sein. Zq = Zc/P Gruppen je Schicht, Gruppe g = Prüfknoten P*g ... P*g + P - 1, Spur l = Prüfknoten P*g + l.
//   Softwertspeicher: 4 Bänke zu 4096 x 9 (ng_ldpc_dec_ram, je 1 RAMB36). Kodebit n liegt in Bank n mod P an
//   Adresse n div P (weil P | Zc: Bank = Position i mod P, Adresse = c*Zq + i div P). Kante (Spalte c, Verschiebung
//   s) der Gruppe g: mit sq = s div P, sr = s mod P liest Bank b die Adresse c*Zq + (g + sq + [b < sr]) mod Zq, und
//   Spur l bekommt die Bank (l + sr) mod P (Rotator); zurück genauso. Spaltenanfänge c*Zq in einer kleinen Tabelle
//   (verteilter Speicher, je Auftrag in 68 Takten aufgebaut, kein Multiplizierer).
//   Nachrichtenspeicher: 2048 x 144 (8 RAMB36), je Gruppe ein Wort mit den 4 gestauchten Worten der Spuren
//   (rho1, rho2, t*, Vorzeichen; ng_ldpc_dec_spur.v). Adresse = laufende Nummer der Gruppe im Durchlauf (jeder
//   Durchlauf rechnet dieselben Schichten in derselben Reihenfolge). Im ersten Durchlauf gilt R = 0, der Speicher
//   wird nicht gelöscht.
//   Fließband je Kante (Takt H0 = Ausgabe der Kantenadresse an das Kanten-ROM, 1 Kante je Takt und Spur):
//     H2 Kantenwort da: Spaltenanfang, (g + sq) mod Zq und (g + sq + 1) mod Zq   H3 Adressen A, B
//     H4 Bankadresse (Bank b < sr nimmt B), Füllbit-Vergleich, Nachrichtenwort der Gruppe anfordern
//     H6 Bankdaten, Rotator; R_alt auswählen   H7 Q = L - R_alt   H8 |Q|   H9 Minimumsuche
//     Wort des Prüfknotens fertig d + 10 Takte nach H0 seiner ersten Kante
//     W0 = H0 + d + 10: R_neu auswählen   W1: L_neu = Q + R_neu (Q aus der Verzögerung)
//     W2: Abbruchprüfung, Rotator zurück   W3: Schreiben in die Bank
//   Lese- und Schreibphase aufeinanderfolgender Gruppen einer Schicht überlappen (innerhalb einer Schicht berührt
//   jede Variable nur einen Prüfknoten). An der Schichtgrenze wartet die Steuerung, bis die letzte Kante der Schicht
//   W2 durchlaufen hat; die erste Kante der nächsten Schicht wird 2 Takte danach ausgegeben, ihre Bankadresse liegt
//   5 Takte nach dem letzten Schreiben an. Damit liest und schreibt nie dieselbe Adresse im selben Takt, und der
//   Abgriff der Verzögerungen (abhängig vom Grad d) wechselt nur bei leerem Fließband.
//   Füllbits: n = P*A + b ist Füllbit genau dann, wenn k/P <= A < K/P (k und K sind Vielfache von P) - die Bank
//   wird dort nicht beschrieben (Schreibsperre, L bleibt +255).
//   Ausgabe: je Lesezugriff P Hartentscheidungen (alle Bänke, gleiche Adresse), 8/P Zugriffe je Byte.
//
// Zeitverhalten (Takte von der Annahme des Auftrags bis zur Übernahme des letzten Bytes, beide mitgezählt, Laden
// und Ausgabe ohne Lücken; im Prüfstand für jeden Block taktgenau bestätigt):
//   T = 93 + N + I*(6 + Summe über die Schichten (d_r*(Zq + 1) + 13)) + (k/8)*(24/P + 1)
//   N = geladene Werte, I = Durchläufe, d_r = Grad der Zeile r, Summe über die benutzten Zeilen. Voraussetzung: auf
//   eine benutzte Zeile vom Grad d folgen höchstens d + 8 unbenutzte vor der nächsten benutzten (sonst je weitere
//   1 Takt mehr). Je Schicht: d_r*Zq Takte Kanten, d_r + 13 Takte Auslaufen (ldpc_architektur.md §2.5 nahm d + 8 an).
//   Größter Wert der Stufentabelle (20 Durchläufe, alle Zeilen nach 4 Sendungen): Stufe 14, 225 204 Takte = 56,5 %
//   von 398 438 (15 Symbole); nur rv0: höchstens 100 431 Takte (Stufe 13). Je Stufe gemessen in
//   ng/tb/ldpc_dec_core/ergebnis.txt. Aufträge laufen streng nacheinander; der nächste wird im Takt nach dem
//   letzten Byte angenommen.
//
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context, 10 ns, nach Verdrahtung; ergebnis.txt, Abschnitt
// Synthese): 1122 LUT (davon 109 Schieberegister, 32 verteilter Speicher), 1202 FF, 12 RAMB36 (4 Softwertspeicher,
// 8 Nachrichtenspeicher, alle mit Ausgangsregister), 0 DSP, 0 Latches; WNS +3,27 ns.
//
// Grenzen: Zc gerade; (Kbf + rl + 1)*Zc/P <= 4096 (Bankadresse), (rl + 1)*Zc/P <= 2048 (Nachrichtenspeicher),
// Zeilengrad 3 ... 19, n < 16384. Für alle 15 Stufen der Tabelle erfüllt (Prüfstand, Prüfpunkt K2).
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_dec_core (
    input  wire        clk,
    input  wire        rst,
    // Auftrag
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [3:0]  job_stufe,
    input  wire [45:0] job_maske,
    input  wire [4:0]  job_maxit,
    output reg         job_err,
    // Laden des Softwertspeichers
    input  wire        ld_valid,
    output wire        ld_ready,
    input  wire [13:0] ld_addr,
    input  wire [8:0]  ld_data,
    input  wire        ld_last,
    // Nutzbytes
    output wire        out_valid,
    output wire [7:0]  out_data,
    output wire        out_last,
    input  wire        out_ready,
    output wire [4:0]  out_its,
    output wire        out_merker,
    output wire        busy,
    output reg         it_puls,
    // ROM, Port b von ng_ldpc_rom
    output wire        rom_ten,
    output wire [9:0]  rom_taddr,
    input  wire [17:0] rom_tdata,
    output wire        rom_ken,
    output wire [11:0] rom_kaddr,
    input  wire [17:0] rom_kdata
);
    localparam [3:0] S_IDLE = 4'd0,         // wartet auf einen Auftrag
                     S_TAB  = 4'd1,         // Stufenplatz lesen
                     S_COL  = 4'd2,         // Spaltentabelle c*Zq aufbauen
                     S_LOAD = 4'd3,         // Softwertspeicher laden
                     S_IT0  = 4'd4,         // Durchlauf beginnen
                     S_ROW  = 4'd5,         // nächste Zeile der Maske suchen
                     S_PTR  = 4'd6,         // Zeiger der Zeile lesen (Grad, Kantenadresse)
                     S_WAIT = 4'd7,         // auf das Auslaufen der vorigen Schicht warten
                     S_RUN  = 4'd8,         // Kanten der Schicht ausgeben
                     S_ITE  = 4'd9,         // Durchlaufende: auslaufen lassen, Abbruch prüfen
                     S_ORD  = 4'd10,        // Ausgabe: Lesezugriff
                     S_OW1  = 4'd11,
                     S_OW2  = 4'd12,        // Hartentscheidungen übernehmen
                     S_OVAL = 4'd13;        // Byte anbieten

    reg [3:0]  state;

    // ------------------------------------------------------------ Auftrag und Stufenplatz
    reg [45:0] maske;
    reg [4:0]  maxit;
    reg [8:0]  zc;
    reg [13:0] kbit;                        // k
    reg [13:0] kgross;                      // K = Kbf*Zc
    reg [9:0]  zbasis;                      // Zeigerbasis im Tabellen-ROM
    reg [5:0]  rl;                          // letzte rechenbare Zeile
    reg        p4;                          // P = 4 (sonst 2)
    reg [6:0]  zq;                          // Zq = Zc/P
    reg [6:0]  zqm1;
    reg [12:0] kq;                          // k/P
    reg [12:0] kkq;                         // K/P
    reg [10:0] nbm1;                        // k/8 - 1

    wire        p4_n  = (zc[1:0] == 2'b00);
    wire [6:0]  zq_n  = p4_n ? zc[8:2] : zc[7:1];
    wire [1:0]  pm    = p4 ? 2'b11 : 2'b01; // Maske für Bank- und Spurnummern
    wire [3:0]  akt   = {p4, p4, 1'b1, 1'b1};   // benutzte Spuren und Bänke

    // ------------------------------------------------------------ Steuerung
    reg [4:0]  tcnt;
    reg        ten_r;
    reg [9:0]  taddr_r;
    reg [6:0]  ccnt;
    reg [11:0] cacc;
    reg [4:0]  it;
    reg        it1;
    reg [45:0] mrest;                       // Maske, Bit 0 = Zeile row
    reg [5:0]  row;
    reg [1:0]  pcnt;
    reg [4:0]  d;                           // Grad der Schicht
    reg [4:0]  dm1;
    reg [11:0] kbase;                       // Kanten-ROM-Adresse der ersten Kante der Schicht
    reg [11:0] kptr;
    reg [4:0]  t;                           // Kante
    reg [6:0]  g;                           // Gruppe
    reg [4:0]  tap_c;                       // Abgriff der gemeinsamen Verzögerung = d + 4
    reg [4:0]  tap_q;                       // Abgriff der Q-Verzögerung = d + 1
    reg        frei;                        // Fließband leer (letzte Kante der vorigen Schicht hat W2 durchlaufen)
    reg        ruhig;                       // bisher kein Vorzeichenwechsel, keine ungerade Parität im Durchlauf
    reg [10:0] r_rd;                        // Nachrichtenspeicher: Leseadresse (laufende Gruppe)
    reg [10:0] r_wr;                        // Nachrichtenspeicher: Schreibadresse
    reg [4:0]  its_r;
    reg        merker_r;
    reg [10:0] bi;                          // Ausgabe: Byte
    reg [11:0] oa;                          // Ausgabe: Bankadresse
    reg [2:0]  oj;                          // Ausgabe: Lesezugriffe des Bytes
    reg [7:0]  obyte;

    wire       laden     = (state == S_LOAD);
    wire       ld_fire   = laden && ld_valid;
    wire       lay_start = (state == S_WAIT) && frei;
    wire       lese_aus  = (state == S_ORD);
    wire [2:0] opb       = p4 ? 3'd2 : 3'd4;        // Lesezugriffe je Byte

    // Ereignisse aus dem Datenpfad (weiter unten)
    wire       r_re;                        // Nachrichtenwort der nächsten Gruppe lesen
    wire       r_we;                        // Nachrichtenwort schreiben
    wire       w2_ende;                     // letzte Kante der Schicht in W2
    wire       unruhig;                     // Stufe W2 einer benutzten Spur meldet unruhig
    wire [35:0] bank_q;                     // Lesedaten der 4 Bänke

    // Bänke 0 ... sr-1 (Bit b = 1: Bank b nimmt die Adresse B)
    function [3:0] unter;
        input [1:0] sr;
        begin
            case (sr)
                2'd0:    unter = 4'b0000;
                2'd1:    unter = 4'b0001;
                2'd2:    unter = 4'b0011;
                default: unter = 4'b0111;
            endcase
        end
    endfunction

    assign job_ready  = (state == S_IDLE);
    assign ld_ready   = laden;
    assign busy       = (state != S_IDLE);
    assign out_valid  = (state == S_OVAL);
    assign out_data   = obyte;
    assign out_last   = (bi == nbm1);
    assign out_its    = its_r;
    assign out_merker = merker_r;
    assign rom_ten    = ten_r;
    assign rom_taddr  = taddr_r;
    assign rom_ken    = (state == S_RUN);
    assign rom_kaddr  = kptr;

    always @(posedge clk) begin
        job_err <= 1'b0;
        it_puls <= 1'b0;
        if (w2_ende)
            frei <= 1'b1;
        if (unruhig)
            ruhig <= 1'b0;
        if (r_re)
            r_rd <= r_rd + 11'd1;
        if (r_we)
            r_wr <= r_wr + 11'd1;
        case (state)
            S_IDLE: begin
                if (job_valid) begin
                    maske   <= job_maske;
                    maxit   <= job_maxit;
                    taddr_r <= {2'b00, job_stufe, 4'b0000} + {3'b000, job_stufe, 3'b000};    // 24*Stufe
                    ten_r   <= 1'b1;
                    tcnt    <= 5'd0;
                    state   <= S_TAB;
                end
            end
            S_TAB: begin                    // Wort i des Stufenplatzes liegt bei tcnt = i + 2 an
                taddr_r <= taddr_r + 10'd1;
                tcnt    <= tcnt + 5'd1;
                case (tcnt)
                    5'd3:  zc     <= rom_tdata[8:0];
                    5'd5:  kbit   <= rom_tdata[13:0];
                    5'd9:  kgross <= rom_tdata[13:0];
                    5'd22: zbasis <= rom_tdata[9:0];
                    5'd23: rl     <= rom_tdata[5:0];
                    default: ;
                endcase
                if (tcnt == 5'd23) begin
                    ten_r <= 1'b0;
                    p4    <= p4_n;
                    zq    <= zq_n;
                    zqm1  <= zq_n - 7'd1;
                    kq    <= p4_n ? {1'b0, kbit[13:2]} : kbit[13:1];
                    kkq   <= p4_n ? {1'b0, kgross[13:2]} : kgross[13:1];
                    nbm1  <= kbit[13:3] - 11'd1;
                    ccnt  <= 7'd0;
                    cacc  <= 12'd0;
                    if (zc == 9'd0) begin
                        job_err <= 1'b1;
                        state   <= S_IDLE;
                    end else begin
                        state <= S_COL;
                    end
                end
            end
            S_COL: begin                    // coltab[c] = c*Zq (Schreiben weiter unten)
                ccnt <= ccnt + 7'd1;
                cacc <= cacc + {5'd0, zq};
                if (ccnt == 7'd67)
                    state <= S_LOAD;
            end
            S_LOAD: begin
                it  <= 5'd1;
                it1 <= 1'b1;
                if (ld_valid && ld_last)
                    state <= S_IT0;
            end
            S_IT0: begin
                row   <= 6'd0;
                mrest <= maske;
                frei  <= 1'b1;
                ruhig <= 1'b1;
                r_rd  <= 11'd0;
                r_wr  <= 11'd0;
                state <= S_ROW;
            end
            S_ROW: begin
                if (mrest == 46'd0 || row > rl) begin
                    state <= S_ITE;
                end else begin
                    mrest <= {1'b0, mrest[45:1]};
                    row   <= row + 6'd1;
                    if (mrest[0]) begin
                        taddr_r <= zbasis + {4'd0, row};
                        ten_r   <= 1'b1;
                        pcnt    <= 2'd0;
                        state   <= S_PTR;
                    end
                end
            end
            S_PTR: begin                    // Zeiger liegt bei pcnt = 2 an
                ten_r <= 1'b0;
                pcnt  <= pcnt + 2'd1;
                if (pcnt == 2'd2) begin
                    d     <= rom_tdata[16:12];
                    dm1   <= rom_tdata[16:12] - 5'd1;
                    kbase <= rom_tdata[11:0];
                    state <= S_WAIT;
                end
            end
            S_WAIT: begin
                if (frei) begin             // lay_start
                    frei  <= 1'b0;
                    tap_c <= d + 5'd4;
                    tap_q <= d + 5'd1;
                    kptr  <= kbase;
                    t     <= 5'd0;
                    g     <= 7'd0;
                    state <= S_RUN;
                end
            end
            S_RUN: begin                    // H0: je Takt eine Kante, Gruppe für Gruppe
                if (t == dm1) begin
                    t    <= 5'd0;
                    kptr <= kbase;
                    g    <= g + 7'd1;
                    if (g == zqm1)
                        state <= S_ROW;
                end else begin
                    t    <= t + 5'd1;
                    kptr <= kptr + 12'd1;
                end
            end
            S_ITE: begin
                if (frei) begin
                    it_puls <= 1'b1;
                    if (ruhig || it >= maxit) begin
                        its_r    <= it;
                        merker_r <= ruhig;
                        bi       <= 11'd0;
                        oa       <= 12'd0;
                        oj       <= 3'd0;
                        state    <= S_ORD;
                    end else begin
                        it    <= it + 5'd1;
                        it1   <= 1'b0;
                        state <= S_IT0;
                    end
                end
            end
            S_ORD: begin
                oa    <= oa + 12'd1;
                oj    <= oj + 3'd1;
                state <= S_OW1;
            end
            S_OW1: begin
                state <= S_OW2;
            end
            S_OW2: begin                    // Bankdaten liegen an: Bit n = P*A + b, kleinstes n zuerst (Bit 7)
                if (p4)
                    obyte <= {obyte[3:0], bank_q[8], bank_q[17], bank_q[26], bank_q[35]};
                else
                    obyte <= {obyte[5:0], bank_q[8], bank_q[17]};
                state <= (oj == opb) ? S_OVAL : S_ORD;
            end
            S_OVAL: begin
                if (out_ready) begin
                    bi <= bi + 11'd1;
                    oj <= 3'd0;
                    state <= (bi == nbm1) ? S_IDLE : S_ORD;
                end
            end
            default: state <= S_IDLE;
        endcase
        if (rst) begin
            state   <= S_IDLE;
            ten_r   <= 1'b0;
            job_err <= 1'b0;
            it_puls <= 1'b0;
            frei    <= 1'b1;
        end
    end

    // ------------------------------------------------------------ Spaltentabelle c*Zq (verteilter Speicher)
    (* ram_style = "distributed" *)
    reg [11:0] coltab [0:127];
    always @(posedge clk) begin
        if (state == S_COL)
            coltab[ccnt] <= cacc;
    end

    // ------------------------------------------------------------ Kopf des Fließbands: H0 ... H6
    // Kennung k = {letzte Kante der Schicht, letzte Kante der Gruppe, erste Kante der Gruppe, Kantennummer[4:0]}
    wire       h0_v = (state == S_RUN);
    wire [7:0] h0_k = {(t == dm1) && (g == zqm1), (t == dm1), (t == 5'd0), t};
    reg        h1_v, h2_v, h3_v, h4_v, h5_v, h6_v;
    reg [7:0]  h1_k, h2_k, h3_k, h4_k;
    reg [6:0]  h5_k, h6_k;                  // ohne den Schichtende-Merker
    reg [6:0]  h1_g, h2_g;
    reg [11:0] h3_col;
    reg [6:0]  h3_a0, h3_a1;
    reg [1:0]  h3_sr, h4_sr, h5_sr, h6_sr;
    reg [11:0] h4_aa, h4_ab;                // Adresse A = c*Zq + (g + sq) mod Zq, B = c*Zq + (g + sq + 1) mod Zq

    // H2: Kantenwort des Kanten-ROM
    wire [6:0] c2  = rom_kdata[15:9];
    wire [8:0] s2  = rom_kdata[8:0];
    wire [6:0] sq2 = p4 ? s2[8:2] : s2[7:1];
    wire [1:0] sr2 = p4 ? s2[1:0] : {1'b0, s2[0]};
    wire [7:0] ax  = {1'b0, h2_g} + {1'b0, sq2};            // g + sq < 2*Zq
    wire [7:0] ay  = ax + 8'd1;
    wire [8:0] axm = {1'b0, ax} - {2'b00, zq};              // Bit 8 = 1: ax < Zq
    wire [8:0] aym = {1'b0, ay} - {2'b00, zq};
    wire [6:0] a0  = axm[8] ? ax[6:0] : axm[6:0];
    wire [6:0] a1  = aym[8] ? ay[6:0] : aym[6:0];

    always @(posedge clk) begin
        h1_v <= h0_v;  h1_k <= h0_k;  h1_g <= g;
        h2_v <= h1_v;  h2_k <= h1_k;  h2_g <= h1_g;
        h3_v <= h2_v;  h3_k <= h2_k;
        h3_col <= coltab[c2];
        h3_a0  <= a0;
        h3_a1  <= a1;
        h3_sr  <= sr2;
        h4_v <= h3_v;  h4_k <= h3_k;
        h4_aa <= h3_col + {5'd0, h3_a0};
        h4_ab <= h3_col + {5'd0, h3_a1};
        h4_sr <= h3_sr;
        h5_v <= h4_v;  h5_k <= h4_k[6:0];  h5_sr <= h4_sr;
        h6_v <= h5_v;  h6_k <= h5_k;       h6_sr <= h5_sr;
        if (rst) begin
            h1_v <= 1'b0; h2_v <= 1'b0; h3_v <= 1'b0; h4_v <= 1'b0; h5_v <= 1'b0; h6_v <= 1'b0;
        end
    end

    // H4: Füllbit-Vergleich je Adresse
    wire h4_fa = ({1'b0, h4_aa} >= kq) && ({1'b0, h4_aa} < kkq);
    wire h4_fb = ({1'b0, h4_ab} >= kq) && ({1'b0, h4_ab} < kkq);
    wire [3:0] h4_nb = unter(h4_sr);

    // ------------------------------------------------------------ Verzögerung H4 -> W0 (d + 6 Takte)
    wire [7:0]  w0_k;
    wire [1:0]  w0_sr;
    wire        w0_fa, w0_fb;
    wire [11:0] w0_aa, w0_ab;
    ng_ldpc_dec_vz #(.W(36)) u_vz (
        .clk(clk), .sel(tap_c),
        .din({h4_k, h4_sr, h4_fa, h4_fb, h4_aa, h4_ab}),
        .dout({w0_k, w0_sr, w0_fa, w0_fb, w0_aa, w0_ab})
    );
    // Gültig-Kette getrennt und löschbar: beim Wechsel des Abgriffs dürfen keine alten Einsen dahinter stehen
    reg [31:0] vsr;
    reg        w0_v;
    always @(posedge clk) begin
        vsr  <= {vsr[30:0], h4_v};
        w0_v <= vsr[tap_c];
        if (rst || lay_start)
            vsr <= 32'd0;
        if (rst)
            w0_v <= 1'b0;
    end

    // W1, W2: Schreibadressen laufen neben den Spuren mit
    reg         w1_v, w1_llast, w2_v, w2_llast;
    reg [1:0]   w1_sr, w2_sr;
    reg         w1_fa, w1_fb, w2_fa, w2_fb;
    reg [11:0]  w1_aa, w1_ab, w2_aa, w2_ab;
    always @(posedge clk) begin
        w1_v     <= w0_v && !rst;
        w1_llast <= w0_k[7];
        w1_sr    <= w0_sr;
        w1_fa    <= w0_fa;
        w1_fb    <= w0_fb;
        w1_aa    <= w0_aa;
        w1_ab    <= w0_ab;
        w2_v     <= w1_v && !rst;
        w2_llast <= w1_llast;
        w2_sr    <= w1_sr;
        w2_fa    <= w1_fa;
        w2_fb    <= w1_fb;
        w2_aa    <= w1_aa;
        w2_ab    <= w1_ab;
    end
    assign w2_ende = w2_v && w2_llast;
    wire [3:0] w2_nb = unter(w2_sr);

    // ------------------------------------------------------------ Nachrichtenspeicher 2048 x 144
    wire [143:0] r_q;                       // Wort der Gruppe in der Lesephase (ab H6 der ersten Kante)
    wire [143:0] r_d;                       // fertige Worte der 4 Spuren
    assign r_re = h4_v && h4_k[5];
    assign r_we = w0_v && w0_k[5];
    ng_ldpc_dec_ram #(.AW(11), .DW(144)) u_rram (
        .clk(clk), .we(r_we), .waddr(r_wr), .wdata(r_d), .re(r_re), .raddr(r_rd), .rdata(r_q)
    );

    // ------------------------------------------------------------ Bänke, Rotator, Spuren
    wire [35:0] w2_l;                       // L_neu der 4 Spuren
    wire [3:0]  w2_u;
    wire [11:0] ld_adr  = p4 ? ld_addr[13:2] : ld_addr[12:1];
    wire [1:0]  ld_bank = p4 ? ld_addr[1:0] : {1'b0, ld_addr[0]};
    assign unruhig = |(w2_u & akt);

    genvar x;
    generate
        for (x = 0; x < 4; x = x + 1) begin : g_sp
            wire [1:0]  nr     = x;
            // Lesen: Bank x
            wire [11:0] rd_a   = h4_v ? (h4_nb[x] ? h4_ab : h4_aa) : oa;
            // Rotator: Spur x bekommt Bank (x + sr) mod P
            wire [1:0]  von_b  = (nr + h6_sr) & pm;
            reg  [8:0]  l7;
            always @(posedge clk)
                l7 <= bank_q[9*von_b +: 9];
            // Spur x
            ng_ldpc_dec_spur u_spur (
                .clk(clk), .rst(rst), .it1(it1), .tap_q(tap_q),
                .v_v(h6_v), .v_first(h6_k[5]), .v_last(h6_k[6]), .v_t(h6_k[4:0]), .r_alt(r_q[36*x +: 36]),
                .s0_l(l7),
                .w0_v(w0_v), .w0_first(w0_k[5]), .w0_last(w0_k[6]), .w0_t(w0_k[4:0]),
                .r_neu(r_d[36*x +: 36]), .w2_l(w2_l[9*x +: 9]), .w2_unruhig(w2_u[x])
            );
            // Schreiben: Bank x bekommt Spur (x - sr) mod P; beim Laden den Wert der Ladeschnittstelle
            wire        wr_b   = w2_nb[x];
            wire [1:0]  von_s  = (nr - w2_sr) & pm;
            reg         wr_we;
            reg  [11:0] wr_a;
            reg  [8:0]  wr_d;
            always @(posedge clk) begin
                if (laden) begin
                    wr_we <= ld_fire && (ld_bank == nr);
                    wr_a  <= ld_adr;
                    wr_d  <= ld_data;
                end else begin
                    wr_we <= w2_v && akt[x] && !(wr_b ? w2_fb : w2_fa);
                    wr_a  <= wr_b ? w2_ab : w2_aa;
                    wr_d  <= w2_l[9*von_s +: 9];
                end
                if (rst)
                    wr_we <= 1'b0;
            end
            ng_ldpc_dec_ram #(.AW(12), .DW(9)) u_app (
                .clk(clk), .we(wr_we), .waddr(wr_a), .wdata(wr_d),
                .re(h4_v || lese_aus), .raddr(rd_a), .rdata(bank_q[9*x +: 9])
            );
        end
    endgenerate

    // nicht benutzte Bits: ROM-Worte, k und K (Vielfache von P), Überträge
    wire unused_bits = &{1'b0, rom_kdata[17:16], rom_tdata[17], kbit[0], kgross[0], axm[7], aym[7]};
endmodule

`default_nettype wire
