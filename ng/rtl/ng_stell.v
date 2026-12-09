// ng_stell.v - Stellwerk des UE für Zeitvorhalt und Sendeverstärkung (HNAP-NG C4.6; c4_naht.md §2.6, §5.3,
//              Gegenlesen §17 B8, B9, B10)
//
// Hält Soll- und Istwert des Zeitvorhalts (u16 in Achteln eines Abtastwerts: [15:3] ganzer Teil, [2:0] Bruchteil)
// und der Dämpfung (u7 in 0,25 dB) und übernimmt den Sollwert zum vereinbarten UL-Unterrahmen:
//   Auftrag   ng_stell_wr mit scharf = ng_stell_ab[19] = 1: Sollwerte ng_ta_soll, ng_pegel_soll und Stellzeitpunkt
//             {frame, sf} = ng_stell_ab[18:0] werden in eigene Register übernommen (Schnappschuss); stell_wirksam ← 0.
//             ng_stell_wr mit scharf = 0 nimmt einen noch nicht fälligen Auftrag zurück.
//   (1) fällig, sobald ({tx_frame, tx_sf} − {frame, sf}) mod 2^19 < 2^18, geprüft mit jedem tb_stb.
//   (2) ab fällig gibt timing_advance den ganzen Teil des Solls an hnap_timebase (vorher den des Ists); die Zeitbasis
//       übernimmt ihn selbst an der nächsten Symbolgrenze mit tx_idle.
//   (3) Ist ← Soll (ganzer Teil, Bruchteil, Dämpfung in einem Schritt) im ersten tb_stb, frühestens dem zweiten nach
//       fällig, mit tx_pend = 0 und (tx_jump oder (tx_sym_start und tx_idle)).
//   (4) dabei stell_done (ein Takt) und stell_wirksam ← 1.
//   Alter Weg TIMING_ADVANCE: ta_alt_wr setzt das Soll des Zeitvorhalts auf {ta_alt, 3'd0} und macht sofort fällig
//   (timing_advance = ta_alt ab dem nächsten Takt); ein noch nicht fälliger Auftrag entfällt, die Dämpfung bleibt
//   (Soll ← Ist). Kommt ng_stell_wr (scharf) oder ta_alt_wr, während ein fälliger Auftrag wartet, bleibt es bei
//   fällig mit den neuen Sollwerten (ta_alt_wr: nur der Zeitvorhalt); die Zählung „frühestens der zweite tb_stb"
//   beginnt dann neu, damit tx_pend den neuen ganzen Teil sicher anzeigt.
//   rst (der von ng_core, wie u_regs): Ist = Soll = 0, kein Auftrag.
//
// ENTSCHEIDUNG (C4.6): auch ein Schritt aus dem alten Weg gibt stell_done und setzt stell_wirksam (Schritt (4) gilt
//   für jeden Stellwert). Kommen ng_stell_wr und ta_alt_wr im selben Takt, gilt ta_alt_wr wie ein unmittelbar
//   folgender Schreibzugriff.
`timescale 1ns/1ps
`default_nettype none

module ng_stell (
    input  wire        clk,
    input  wire        rst,              // synchron, aktiv 1 (rst von ng_core)
    // ---- Register (NG_TA, NG_PEGEL, NG_STELL_AB, TIMING_ADVANCE) ----------------------------------------
    input  wire [15:0] ng_ta_soll,       // Zeitvorhalt in 1/8 Abtastwert
    input  wire [6:0]  ng_pegel_soll,    // Dämpfung in 0,25 dB
    input  wire [19:0] ng_stell_ab,      // {scharf, frame[15:0], sf[2:0]}
    input  wire        ng_stell_wr,      // Puls: NG_STELL_AB geschrieben
    input  wire [12:0] ta_alt,           // TIMING_ADVANCE (ganze Abtastwerte)
    input  wire        ta_alt_wr,        // Puls: TIMING_ADVANCE geschrieben
    // ---- Sendezeitlinie (hnap_timebase, hnap_ptt) -------------------------------------------------------
    input  wire        tb_stb,
    input  wire [15:0] tx_frame,
    input  wire [2:0]  tx_sf,
    input  wire        tx_sym_start,
    input  wire        tx_jump,
    input  wire        tx_pend,
    input  wire        tx_idle,
    // ---- Ausgänge ---------------------------------------------------------------------------------------
    output wire [12:0] timing_advance,   // an hnap_timebase
    output wire [2:0]  ta_frac,          // Bruchteil des Ist-Zeitvorhalts
    output wire [6:0]  pegel,            // Ist-Dämpfung an ng_tx_top
    output wire [15:0] ng_ta_ist,
    output wire [6:0]  ng_pegel_ist,
    output reg         stell_wirksam,
    output reg         stell_done
);
    reg  [15:0] soll_ta_r;
    reg  [6:0]  soll_pg_r;
    reg  [15:0] ist_ta_r;
    reg  [6:0]  ist_pg_r;
    reg  [18:0] ab_r;                    // {frame, sf} des Stellzeitpunkts
    reg         warten_r;                // scharf, noch nicht fällig
    reg         faellig_r;
    reg         stb1_r;                  // seit fällig mindestens ein tb_stb gesehen

    wire [18:0] diff    = {tx_frame, tx_sf} - ab_r;
    wire        erreicht = ~diff[18];
    wire        grenze  = ~tx_pend & (tx_jump | (tx_sym_start & tx_idle));

    wire unused_ok = &{1'b0, diff[17:0]};

    assign timing_advance = faellig_r ? soll_ta_r[15:3] : ist_ta_r[15:3];
    assign ta_frac        = ist_ta_r[2:0];
    assign pegel          = ist_pg_r;
    assign ng_ta_ist      = ist_ta_r;
    assign ng_pegel_ist   = ist_pg_r;

    always @(posedge clk) begin
        if (rst) begin
            soll_ta_r     <= 16'd0;
            soll_pg_r     <= 7'd0;
            ist_ta_r      <= 16'd0;
            ist_pg_r      <= 7'd0;
            ab_r          <= 19'd0;
            warten_r      <= 1'b0;
            faellig_r     <= 1'b0;
            stb1_r        <= 1'b0;
            stell_wirksam <= 1'b0;
            stell_done    <= 1'b0;
        end else begin
            stell_done <= 1'b0;
            if (ta_alt_wr) begin
                // alter Weg: sofort fällig, nur der Zeitvorhalt
                soll_ta_r <= {ta_alt, 3'd0};
                if (!faellig_r)
                    soll_pg_r <= ist_pg_r;
                warten_r  <= 1'b0;
                faellig_r <= 1'b1;
                stb1_r    <= 1'b0;
                if (ng_stell_wr)
                    stell_wirksam <= 1'b0;
            end else if (ng_stell_wr) begin
                stell_wirksam <= 1'b0;
                if (ng_stell_ab[19]) begin
                    soll_ta_r <= ng_ta_soll;
                    soll_pg_r <= ng_pegel_soll;
                    ab_r      <= ng_stell_ab[18:0];
                    if (faellig_r)
                        stb1_r   <= 1'b0;
                    else
                        warten_r <= 1'b1;
                end else begin
                    warten_r <= 1'b0;            // nimmt einen noch nicht fälligen Auftrag zurück
                end
            end else if (tb_stb) begin
                if (warten_r && erreicht) begin
                    warten_r  <= 1'b0;
                    faellig_r <= 1'b1;
                    stb1_r    <= 1'b0;
                end else if (faellig_r) begin
                    stb1_r <= 1'b1;
                    if (stb1_r && grenze) begin
                        ist_ta_r      <= soll_ta_r;
                        ist_pg_r      <= soll_pg_r;
                        faellig_r     <= 1'b0;
                        stell_done    <= 1'b1;
                        stell_wirksam <= 1'b1;
                    end
                end
            end
        end
    end
endmodule

`default_nettype wire
