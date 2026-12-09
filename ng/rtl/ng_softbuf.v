// ng_softbuf.v - Softwertpuffer des HNAP-NG-Empfängers: zwei Bänke im Wechsel zwischen Demapper (ng_demap_ml) und
// LDPC-Decoder (ng_ldpc_dec)
//
// Pufferadresse (festgelegt in ng/sim/schlitz_fest.py, PUFFER_ADRESSE): der Softwert von Bit i der Zelle j liegt an
//   {i[2:0], j[9:0]} = i·1024 + j. Eine Bank hat damit 8 192 Plätze × 6 bit; zwei Bänke = 16 384 × 6 bit (drei
//   RAMB36 als 16K × 2). Eine lineare Adresse i·520 + j braucht ebenso 16 384 Plätze (2 × 4 160 > 8 192) und dazu
//   einen Addierer; die Form {i, j} spart also nichts an Blockspeicher, aber das Rechenwerk (Bericht schlitz_fest).
//
// Schreibseite (Demapper, Ausgänge von ng_demap_ml):
//   w_ready = 1: die Schreibbank ist leer und darf beschrieben werden. w_en/w_addr[12:0]/w_data[5:0] schreibt einen
//   Softwert (Adresse {i, j}, Wert 6 bit Zweierkomplement, positiv = Bit 0). w_commit (Puls) meldet den Block als
//   vollständig; w_stufe[3:0] und w_kenn[KW-1:0] (Kennung des Blocks) werden mit ihm abgelegt und wandern zur
//   Leseseite. Danach wechselt die Schreibbank. Schreiben oder w_commit bei w_ready = 0 ist ein Fehler (err_w, der
//   Wert wird verworfen).
// Leseseite (Decoder):
//   r_valid = 1: eine volle Bank liegt an, mit r_stufe und r_kenn ihres Blocks (älteste zuerst). Der Decoder fordert
//   mit sb_re/sb_idx[12:0] Strombits an, sb_idx = i·520 + j aufsteigend ab 0 (ng_ldpc_dec.v, Kopf „Softwerte"), je
//   Takt höchstens eine Anforderung, Pausen beliebig. Antwort sb_valid/sb_data[5:0] genau 3 Takte nach sb_re, in
//   derselben Reihenfolge (ng_ldpc_dec mit SB_OFFEN = 8 läuft bis Latenz 7 ohne Bremse). r_frei (Puls) gibt die Bank
//   zurück (danach wechselt die Lesebank).
//   Ohne Rechenwerk: die Leseseite führt i und j als Zähler mit. sb_idx = 0 setzt (i, j) = (0, 0), jede weitere
//   Anforderung zählt j um 1 weiter, nach j = 519 kommt (i + 1, 0). Ein paralleler Zähler prüft, dass sb_idx um 1
//   steigt (sonst err_r); err_r auch bei sb_re oder r_frei ohne volle Bank.
//   Die Adresse des Blockspeichers ist ein Register (Takt 1), der Speicher hat ein Ausgangsregister (Takte 2, 3).
// rst leert beide Bänke (ohne Speicherinhalt zu löschen) und setzt die Fehlermerker zurück.
// Geprüft in ng/tb/eq_demap mit dem Anforderungsmuster von ng_ldpc_dec (Nachbild mit Pausen und mit dem echten
//   Decoder). Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context, nach Verdrahtung bei 10 ns): 46 LUT, 76 FF,
//   3 RAMB36 (DOB_REG = 1), WNS +4,167 ns.
`timescale 1ns/1ps
`default_nettype none

module ng_softbuf #(
    parameter KW = 8                        // Breite der Blockkennung
) (
    input  wire           clk,
    input  wire           rst,              // synchron, aktiv 1
    // Schreibseite
    output wire           w_ready,
    input  wire           w_en,
    input  wire [12:0]    w_addr,
    input  wire [5:0]     w_data,
    input  wire           w_commit,
    input  wire [3:0]     w_stufe,
    input  wire [KW-1:0]  w_kenn,
    // Leseseite
    output wire           r_valid,
    output wire [3:0]     r_stufe,
    output wire [KW-1:0]  r_kenn,
    input  wire           sb_re,
    input  wire [12:0]    sb_idx,
    output reg            sb_valid,
    output reg  [5:0]     sb_data,
    input  wire           r_frei,
    // Fehler (bleiben bis rst)
    output reg            err_w,
    output reg            err_r
);
    // ================================================================ Zustand der Bänke
    reg            wb;                      // Schreibbank
    reg            rb;                      // Lesebank
    reg  [1:0]     voll;
    reg  [3:0]     st0, st1;
    reg  [KW-1:0]  kn0, kn1;

    assign w_ready = !voll[wb];
    assign r_valid = voll[rb];
    assign r_stufe = rb ? st1 : st0;
    assign r_kenn  = rb ? kn1 : kn0;

    // ================================================================ Speicher 16 384 × 6 bit
    (* ram_style = "block" *)
    reg  [5:0]     mem [0:16383];
    reg  [13:0]    ra;                      // Leseadresse {rb, i, j} (Register am Blockspeicher)
    reg            rv1, rv2;
    reg  [5:0]     rq1;

    always @(posedge clk) begin
        if (w_en && !voll[wb])
            mem[{wb, w_addr}] <= w_data;
        rq1     <= mem[ra];
        sb_data <= rq1;
    end

    // ================================================================ Leseseite: Zähler (i, j) und Prüfzähler
    reg  [2:0]     ci;
    reg  [9:0]     cj;
    reg  [12:0]    cl;                      // erwartetes nächstes sb_idx
    wire           neu  = (sb_idx == 13'd0);
    wire [2:0]     ai   = neu ? 3'd0  : ci;
    wire [9:0]     aj   = neu ? 10'd0 : cj;
    wire           jend = (aj == 10'd519);

    always @(posedge clk) begin
        if (rst) begin
            wb       <= 1'b0;
            rb       <= 1'b0;
            voll     <= 2'b00;
            ci       <= 3'd0;
            cj       <= 10'd0;
            cl       <= 13'd0;
            rv1      <= 1'b0;
            rv2      <= 1'b0;
            sb_valid <= 1'b0;
            err_w    <= 1'b0;
            err_r    <= 1'b0;
            ra       <= 14'd0;
        end else begin
            // Schreibseite
            if ((w_en || w_commit) && voll[wb])
                err_w <= 1'b1;
            if (w_commit && !voll[wb]) begin
                if (wb) begin
                    st1 <= w_stufe;
                    kn1 <= w_kenn;
                end else begin
                    st0 <= w_stufe;
                    kn0 <= w_kenn;
                end
                wb <= ~wb;
            end
            // Leseseite
            if (sb_re) begin
                ra <= {rb, ai, aj};
                ci <= jend ? (ai + 3'd1) : ai;
                cj <= jend ? 10'd0 : (aj + 10'd1);
                cl <= sb_idx + 13'd1;
                if (!voll[rb] || (!neu && (sb_idx != cl)))
                    err_r <= 1'b1;
            end
            if (r_frei) begin
                if (!voll[rb])
                    err_r <= 1'b1;
                else
                    rb <= ~rb;
            end
            rv1      <= sb_re;
            rv2      <= rv1;
            sb_valid <= rv2;
            // Belegung: Commit füllt die Schreibbank, Freigabe leert die Lesebank (auch im selben Takt)
            voll[0] <= (voll[0] || (w_commit && !voll[wb] && !wb)) && !(r_frei && voll[rb] && !rb);
            voll[1] <= (voll[1] || (w_commit && !voll[wb] &&  wb)) && !(r_frei && voll[rb] &&  rb);
        end
    end
endmodule

`default_nettype wire
