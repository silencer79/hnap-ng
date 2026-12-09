// axil_bfm.v - AXI4-Lite-Master fuer Testbenches (AP-31)
//
// Aufruf ueber Hierarchie, z. B. "u_bfm.write(addr, data, 4'hF, 2'd0, 0, resp);".
// Konvention: der Aufrufer steht 1 ns nach einer steigenden Taktflanke (so wie nach
// "@(posedge clk); #1;"), die Tasks kehren ebenso zurueck. Signale wechseln 1 ns nach
// der Flanke, abgetastet wird an der Flanke.
//
//   write(addr, data, strb, mode, gap, resp)
//       mode 0: AWVALID und WVALID im selben Takt
//       mode 1: AW zuerst, W gap Takte spaeter
//       mode 2: W zuerst, AW gap Takte spaeter
//       BREADY wird b_delay Takte nach dem spaeteren der beiden Handshakes gesetzt.
//   read(addr, data, resp)
//       RREADY wird r_delay Takte nach dem AR-Handshake gesetzt.
// write und read duerfen gleichzeitig laufen (fork), zwei write bzw. zwei read nicht.
// Kommt ein Handshake nicht innerhalb TIMEOUT Takten: $fatal. Nur Simulation.
`timescale 1ns/1ps
`default_nettype none

module axil_bfm #(
    parameter AW      = 18,
    parameter TIMEOUT = 5000
) (
    input  wire          clk,
    output reg  [AW-1:0] awaddr,
    output reg           awvalid,
    input  wire          awready,
    output reg  [31:0]   wdata,
    output reg  [3:0]    wstrb,
    output reg           wvalid,
    input  wire          wready,
    input  wire [1:0]    bresp,
    input  wire          bvalid,
    output reg           bready,
    output reg  [AW-1:0] araddr,
    output reg           arvalid,
    input  wire          arready,
    input  wire [31:0]   rdata,
    input  wire [1:0]    rresp,
    input  wire          rvalid,
    output reg           rready
);
    integer b_delay;
    integer r_delay;
    integer n_write;
    integer n_read;

    initial begin
        awaddr  = {AW{1'b0}};
        awvalid = 1'b0;
        wdata   = 32'd0;
        wstrb   = 4'd0;
        wvalid  = 1'b0;
        bready  = 1'b0;
        araddr  = {AW{1'b0}};
        arvalid = 1'b0;
        rready  = 1'b0;
        b_delay = 0;
        r_delay = 0;
        n_write = 0;
        n_read  = 0;
    end

    task tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    task write;
        input  [AW-1:0] addr;
        input  [31:0]   data;
        input  [3:0]    strb;
        input  [1:0]    mode;
        input  integer  gap;
        output [1:0]    resp;
        integer         ta;
        integer         tw;
        integer         tb;
        reg             got_aw;
        reg             got_w;
        reg             got_b;
        begin
            fork
                begin
                    if (mode == 2'd2)
                        repeat (gap) tick;
                    awaddr  = addr;
                    awvalid = 1'b1;
                    got_aw  = 1'b0;
                    ta      = 0;
                    while (!got_aw) begin
                        @(posedge clk);
                        if (awready)
                            got_aw = 1'b1;
                        #1;
                        ta = ta + 1;
                        if (ta > TIMEOUT)
                            $fatal(1, "axil_bfm: AW-Handshake bleibt aus (addr=%h)", addr);
                    end
                    awvalid = 1'b0;
                end
                begin
                    if (mode == 2'd1)
                        repeat (gap) tick;
                    wdata  = data;
                    wstrb  = strb;
                    wvalid = 1'b1;
                    got_w  = 1'b0;
                    tw     = 0;
                    while (!got_w) begin
                        @(posedge clk);
                        if (wready)
                            got_w = 1'b1;
                        #1;
                        tw = tw + 1;
                        if (tw > TIMEOUT)
                            $fatal(1, "axil_bfm: W-Handshake bleibt aus (addr=%h)", addr);
                    end
                    wvalid = 1'b0;
                end
            join
            repeat (b_delay) tick;
            bready = 1'b1;
            got_b  = 1'b0;
            tb     = 0;
            while (!got_b) begin
                @(posedge clk);
                if (bvalid) begin
                    got_b = 1'b1;
                    resp  = bresp;
                end
                #1;
                tb = tb + 1;
                if (tb > TIMEOUT)
                    $fatal(1, "axil_bfm: B-Antwort bleibt aus (addr=%h)", addr);
            end
            bready  = 1'b0;
            n_write = n_write + 1;
        end
    endtask

    task read;
        input  [AW-1:0] addr;
        output [31:0]   data;
        output [1:0]    resp;
        integer         tr;
        reg             got_ar;
        reg             got_r;
        begin
            araddr  = addr;
            arvalid = 1'b1;
            got_ar  = 1'b0;
            tr      = 0;
            while (!got_ar) begin
                @(posedge clk);
                if (arready)
                    got_ar = 1'b1;
                #1;
                tr = tr + 1;
                if (tr > TIMEOUT)
                    $fatal(1, "axil_bfm: AR-Handshake bleibt aus (addr=%h)", addr);
            end
            arvalid = 1'b0;
            repeat (r_delay) tick;
            rready = 1'b1;
            got_r  = 1'b0;
            tr     = 0;
            while (!got_r) begin
                @(posedge clk);
                if (rvalid) begin
                    got_r = 1'b1;
                    data  = rdata;
                    resp  = rresp;
                end
                #1;
                tr = tr + 1;
                if (tr > TIMEOUT)
                    $fatal(1, "axil_bfm: R-Antwort bleibt aus (addr=%h)", addr);
            end
            rready = 1'b0;
            n_read = n_read + 1;
        end
    endtask
endmodule

`default_nettype wire
