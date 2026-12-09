// ng_tx_coder.v - Sende-Coder von HNAP-NG: Kanalbytes -> Codebits im Bitspeicher tx_bit_ram
//                 (Kopie von fpga/rtl/hnap_tx_coder.v, AP-20, ARCH §6.4; Aenderungen mit "// NG:" markiert)
//
// NG: Datenslots (kind 0/3) laufen ueber den LDPC-Kodierer ng_ldpc_enc (Instanz in diesem Modul, wie hnap_conv_enc;
// NG: sein ROM-Port a geht nach aussen an ng_ldpc_rom, wie bisher ilv_* an hnap_ilv_rom). Die Steuerkanaele
// NG: (kind 1/2/4/5) laufen unveraendert ueber den Faltungskode. Einbau nach ng/fpga/einbau_plan.md §1.3.
//
// Ein Auftrag (VR) codiert einen Kanal vollstaendig:
//   Steuerkanal: Bytequelle -> [CRC8] -> [Scrambler] -> Faltungscodierer K = 7 (hnap_conv_enc, r = 1/2)
//                -> Codebit i nach tx_bit_ram[Steuerbereich + i] (kein Interleaver, D09 §8.3).
//   NG: Datenslot: k/8 Bytes aus TXMEM -> ng_ldpc_enc (Stufe, rv) -> E = 520 * Qm Sendebits in Sendereihenfolge f
//   NG:          (der Kodierer hat Ratenanpassung und Bitverschachtelung schon gemacht) -> Sendebit n nach
//   NG:          tx_bit_ram[Bank * 4160 + n]. Interleaver-ROM (ilv_*) und Punktierung entfallen.
//
// job_kind (Zahlenwerte wie tools/vec2hex.py "kind"):
//   0, 3  NG: Datenslot (DL bzw. UL), job_stufe 0...14, job_rv 0...3: Bytes aus TXMEM (Paritaet job_par, Slot
//         job_slot), Laenge k/8 = 26/43/65/86/97/130/173/195/216/260/292/325/346/390/433 Bytes inkl. CRC16 (die
//         CRC16 haengt die MAC an; ng_regs.yaml txmem.tbs_bytes). Die Laenge steht nur in der Stufentabelle von
//         ng_ldpc_rom: dieses Modul bietet die Bytes 0, 1, 2, ... an, der Kodierer nimmt genau k/8.
//   1     DLCTRL: 5 Bytes aus src_assign[39:0], Byte n = Bits [8n+7:8n] = slot[2n] | slot[2n+1] << 4
//         mit den Nibbles dl0...3, ul0...3, ulctrl0...1 (Nibble k in [4k+3:4k]; D09 §10 Nr. 6,
//         H/phy/phy_bs.c:264-297, H/phy/phy_common.h:42-48: Bitfeld h4 = untere Haelfte), dazu CRC8
//         ueber die 5 Bytes, Scrambler ueber alle 6 (H/phy/phy_bs.c:230-243). src_assign = {ASSIGNp_HI[7:0],
//         ASSIGNp_LO[31:0]} = lat_assign<p> von ng_axil_regs (ARCH §8.2, §8.4).
//   2     Sync-Info: {rxgain, txgain} = src_syncinfo[7:0], [15:8] (Register BS_SYNCINFO), CRC8,
//         Scrambler ueber alle 3 (H/phy/phy_bs.c:123-141, mac_channels.c:108-125).
//   4     ULCTRL: 3 Bytes src_ulctrl[23:0] (Byte n = Bits [8n+7:8n], Register UE_ULCTRL bzw.
//         lat_ulctrl; die CRC8 rechnet die MAC, H/mac/mac_ue.c:266-268), kein Scrambler
//         (H/phy/phy_ue.c:601-645). job_slot[0] = ULCTRL-Nummer.
//   5     Association Request: {rachuserid, rach_try_cnt} = src_rach[7:0], [15:8] (Register
//         UE_RACH), CRC8, kein Scrambler (H/phy/phy_ue.c:450-497).
//   6     C1: Steuerworte (ng/fpga/einbau_plan_c.md §2.1 Nr. 2, ng/fpga/c1_naht.md §3). Kein Kodierer im PL: Kode,
//         Ratenanpassung, CRC und Kennung rechnet die Software und legt jeden Ring fertig ins TXMEM. src_sw[18:0] =
//         lat_sw<p> = {L[6:0], valid2, kand2[2:0], valid1, kand1[2:0], valid0, kand0[2:0]}. Ring_k[i] = Bit i mod 8
//         von TXMEM-Byte 448 + 16·k + i div 8 (Parität job_par, Schlitz 3; Fensteroffset p·0x800 + 0x7C0 + 0x10·k).
//         Für k = 0, 1, 2 mit valid, kand <= 4 und L != 0 (sonst übergangen): kand -> (erstes SE s0, Zahl n) =
//         0 (0, 1), 1 (1, 1), 2 (2, 1), 3 (0, 2), 4 (0, 3); Bitspeicher[9728 + 80·s0 + j] = Ring_k[j mod L],
//         j = 0 ... 80·n - 1. Die Einträge laufen in der Folge k = 0, 1, 2: überdecken zwei dasselbe SE, gilt der
//         größere k. done_len = Zahl der geschriebenen Bits. Ohne auswertbaren Eintrag: done (err = 0, done_len = 0)
//         im Takt nach der Annahme, nichts gelesen oder geschrieben.
//   7     C3: Block (ng/fpga/c3_naht.md §1 Nr. 5, §7): Systemblock (job_slot = 2, BS) oder Anfrage (job_slot = 3, UE),
//         Ring fertig von der Software wie bei kind 6. Ring[i] = Bit i mod 8 von TXMEM-Byte 448 + i div 8 der
//         Parität 0 (job_par wird nicht ausgewertet) und des Schlitzes job_slot; Bitspeicher[10240 + j] = Ring[j mod L],
//         j = 0 ... E - 1 mit L = src_sw[27:20], E = 720 (Schlitz 2) bzw. L = src_rach[6:0], E = 320 (Schlitz 3).
//         done_len = E. L = 0: done (err = 0, done_len = 0) im Takt nach der Annahme, nichts gelesen oder geschrieben
//         (Festlegung der Naht). Schlitz 0 oder 1: unzulässig wie unten (done mit err = 1).
//   NG: Datenslot mit Stufe 15 (unbelegt): unzulaessig -> done mit err = 1, done_len = 0, nichts gelesen
//         oder geschrieben.                                                       C1: war "6, 7 und ..."; C3: ohne 7
// Die src_*-Eingaenge werden mit dem Auftrag uebernommen (job_valid & job_ready) und duerfen
// sich danach aendern. TXMEM (Paritaet/Slot des Auftrags) muss bis done stabil bleiben.
//
// Bitspeicher tx_bit_ram (16384 x 1, in diesem Modul, weiter 1 RAMB18):
//   NG: Datenslot: Adresse bank * 4160 + n, bank = job_slot[0], n = 0 ... E - 1   (0...4159, 4160...8319 < 8448);
//   NG:            Schreibzaehler startet an der Bankbasis (kein Addierer im Schreibweg)
//   Steuerkanal:   Adresse {1'b1, 2'b00, kind[2:0], u, i[6:0]}, u = job_slot[0] bei ULCTRL, sonst 0
//                  (DLCTRL 8448, Sync-Info 8704, ULCTRL 0/1 9216/9344, RACH 9472)
//   C1: Steuerworte: Adresse 9728 + 80·SE + j, SE = 0 ... 2, j = 0 ... 79 (9728 ... 9967; 9728 = {1'b1, 2'b00, 3'd6,
//   C1:              8'd0}, die RACH-Adressen enden bei 9599). Geschrieben werden sie über denselben einen Schreibport.
//   C3: Block (kind 7): Adresse 10240 + j, j = 0 ... 719 (10240 ... 10959; 10240 = {1'b1, 2'b01, 11'd0}, hinter den
//   C3:              Steuerworten). Systemblock und Anfrage teilen den Bereich, weil ein Gerät nur eine Rolle hat.
//   Leseport br_* (fuer hnap_mapper, nur noch Steuerkanaele): br_bit einen Takt nach br_en (haelt sonst).
//   NG: Leseport ns_* (fuer ng_mapper, Datenslots): Bitstrom mit Valid/Ready wie ng_ldpc_enc.out_*. ns_start (mit
//   NG:   ns_first, ns_bank, ns_stufe) oeffnet den Leser fuer ein Datensymbol - ns_first setzt den Lesezeiger an die
//   NG:   Bankbasis und den Bitzaehler auf 0 -, ns_end (ng_mapper.sym_done) schliesst ihn; der Zeiger bleibt fuer das
//   NG:   naechste Datensymbol stehen. ns_valid kommt 2 Takte nach ns_start (so frueh wie die erste Anfrage des
//   NG:   Mappers), danach ein Bit je Takt ohne Luecke; ns_last am Bit E - 1 (E aus ns_stufe). Beide Leser teilen
//   NG:   sich den einen Leseport des Speichers: ns_* hat ihn, solange der Leser offen ist. hnap_mapper und ng_mapper
//   NG:   laufen nie gleichzeitig (ng_tx_ctl gibt den naechsten Symbol-Auftrag mit Zellen erst bei m_busy = 0).
//   C1: ns_sw = 1 mit ns_start: Symbol eines Steuerelements (SE ns_se). Der Leser beginnt bei 9728 + 80·ns_se mit
//   C1:   Bitzähler 0 (wie ns_first, dessen Bank dann nicht gilt), ns_last bleibt 0: ng_mapper erwartet bit_last nur
//   C1:   an Zelle 519 und meldet sonst err_last (ng_mapper.v:122, 164). Ein SE liest 80 Bits (40 Zellen QPSK). Der
//   C1:   Zeiger eines Datenschlitzes wird dabei überschrieben; SE und Datensymbole eines Schlitzes wechseln sich nie
//   C1:   ab (symtab_ng2: SE nur in DL 0, 1, 3, der nächste Datenschlitz beginnt mit ns_first).
//   C3: ns_blk = 1 mit ns_start: Blocksymbol von Systemblock oder Anfrage. Mit ns_first (erstes Blocksymbol, dessen
//   C3:   Bank dann nicht gilt) beginnt der Leser bei 10240 mit Bitzähler 0, danach läuft der Zeiger von Symbol zu
//   C3:   Symbol weiter wie im Datenschlitz (80 Bit je Blocksymbol); ns_last bleibt 0 (höchstens 720 Bit < 8191).
//   Ein Datenslot-Auftrag ueberschreibt die Bank seines Slots: Slot s und s + 1 liegen in
//   verschiedenen Baenken, der Coder darf Slot s + 1 codieren, waehrend der Mapper Slot s liest;
//   Slot s + 2 erst, wenn das letzte Symbol von Slot s abgebildet ist (Pflicht von ng_tx_ctl).
//   Gleichzeitiges Lesen und Schreiben derselben Adresse liefert den alten oder neuen Wert
//   (nicht festgelegt; kommt bei Einhaltung der Regel nicht vor).
//
// Ports nach aussen, weil die Bausteine geteilt bzw. woanders instanziiert sind:
//   txm_*  TXMEM-Leseport von ng_axil_regs (hnap_txmem Port b, Latenz 1; txm_byte steht bis zum naechsten txm_en)
//   NG: lrom_*  ng_ldpc_rom Port a (Latenz 2; Port b gehoert spaeter dem Decoder)
// Beobachtungsports mon_* (nur Pruefung/Trace, keine Funktion): Bytes vor dem Scrambler (s0),
// Bytes am Codierer-Eingang (s1), Schreibzugriffe auf den Bitspeicher mit Codebit-Index (s2/s3).
// NG: beim Datenslot sind s0 und s1 gleich (die an ng_ldpc_enc uebergebenen Bytes), der Index in s2/s3 ist n.
//
// Zeit (Auftrag angenommen bis done): Steuerkanal je Byte 3 Takte + 8 Trellis-Schritte (2 Takte bei r = 1/2)
// + Tail/Auffuellung; gemessen in tb/ap20 (RESULT.md K8).
// NG: Datenslot (gerechnet, nicht gemessen), Takt der Annahme bis Takt mit done: T + k/8 + 1 mit T = Takte von
// NG: ng_ldpc_enc (Kopf dort: <= 11 413 bei Stufe 14); k/8 - 1 Wartetakte, weil TXMEM bei W = 8 ein Byte je 2 Takte
// NG: statt je Takt liefert (bei W = 2/4 keine), 2 Takte fuer Auftragsuebergabe und letztes Schreiben.
// NG: Stufe 14: 11 413 + 433 + 1 = 11 847, Stufe 13: 11 282 + 390 + 1 = 11 673 Takte. Der Bitspeicher ist mit done
// NG: vollstaendig; der Kodierer ist dann wieder frei (er haelt keine Bits ueber den Auftrag hinaus).
// C1: Steuerworte (kind 6; gerechnet aus dem Ablauf unten, nicht gemessen): je Ringbyte ein Anforderungstakt (txm_en),
// C1: dann ein Bit je Takt; nach dem Umlauf (j mod L = 0) und an jeder Bytegrenze wird neu angefordert. Takt der
// C1: Annahme bis Takt mit done = 1 + Σ_k (80·n_k + R_k), R_k = Zahl der j < 80·n_k mit (j mod L) mod 8 = 0. L = 72:
// C1: R_k = 10·n_k, also 1 + 90·Σ n_k: ein AL1 91, ein AL3 271, drei AL3 811 Takte; höchstens 1 441 (L = 1, drei AL3).
// C1: Das letzte Bit wird im Takt vor done geschrieben (wie beim Datenslot).
// C3: Block (kind 7; gerechnet nach demselben Ablauf, eigener Zustand bk_*): Takt der Annahme bis done = 1 + E + R,
// C3: R = Zahl der j < E mit (j mod L) mod 8 = 0: Systemblock (E 720, L 192) 811, Anfrage (E 320, L 102) 362 Takte
// C3: (c3_naht.md §7, Y7); höchstens 1 + 720 + 720 = 1 441 (L = 1). Das TXMEM wird dabei über par_r, slot_r und idx_r
// C3: adressiert (par_r = 0, slot_r = job_slot, idx_r = 448 + i div 8), die der Hauptablauf im Ruhezustand nicht liest.
// C3: STUFE 3 „Abbau“ (C3.19, c3_naht.md §8.3): Die Steuerkanäle kind 1, 2, 4, 5 (DLCTRL, Sync-Info, ULCTRL,
// C3: Association Request) sind entfernt, mit ihnen hnap_conv_enc, hnap_crc_liquid, hnap_scrambler, die Zustände
// C3: S_FETCH … S_FLUSH, die Eingänge src_assign, src_syncinfo, src_ulctrl und der Leseport br_en/br_addr (für den
// C3: entfernten hnap_mapper). Ein Auftrag kind 1, 2, 4 oder 5 ist jetzt unzulässig (done mit err = 1, wie Stufe 15).
// C3: src_rach heißt src_ra_l und trägt nur noch die Ringlänge der Anfrage (UE_RA[6:0]). mon_pre_*/mon_enc_* zeigen
// C3: nur noch die Bytes des Datenschlitzes. Was oben über die Steuerkanäle steht, gilt nur noch für die Geschichte.
`timescale 1ns/1ps
`default_nettype none

module ng_tx_coder (                   // NG: Modulname
    input  wire        clk,
    input  wire        rst,            // synchron, aktiv 1
    // ---- Auftrag (VR) ---------------------------------------------------------
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [2:0]  job_kind,
    input  wire [3:0]  job_stufe,      // NG: Stufe 0...14 des Datenslots (war job_mcs[2:0])
    input  wire [1:0]  job_rv,         // NG: Redundanzversion des Datenslots (Stufe A: 0)
    input  wire        job_par,
    input  wire [1:0]  job_slot,
    // ---- Registerquellen der Steuerkanaele -----------------------------------
    input  wire [6:0]  src_ra_l,       // C3 Stufe 3: UE_RA[6:0] (war src_rach[15:0]); src_assign, src_syncinfo, src_ulctrl entfallen
    input  wire [27:0] src_sw,         // C1: lat_sw<p> des Auftrags kind 6 (Steuerworte), Felder siehe Kopf;
                                       // C3: [27:20] sb_l (Ringlänge des Systemblocks, kind 7 Schlitz 2), [19] sb_valid
    // ---- TXMEM-Leseport -------------------------------------------------------
    output wire        txm_en,
    output wire        txm_par,
    output wire [1:0]  txm_slot,
    output wire [8:0]  txm_idx,
    input  wire        txm_valid,
    input  wire [7:0]  txm_byte,
    // ---- NG: ng_ldpc_rom Port a (ersetzt den Port ilv_* an hnap_ilv_rom) -------
    output wire        lrom_ten,
    output wire [9:0]  lrom_taddr,
    input  wire [17:0] lrom_tdata,
    output wire        lrom_ken,
    output wire [11:0] lrom_kaddr,
    input  wire [17:0] lrom_kdata,
    // ---- Bitspeicher, Leseport ------------------------------------------------
    // ---- NG: Bitspeicher, Bitstrom der Datenslots fuer ng_mapper ---------------
    input  wire        ns_start,       // ein Takt: Mapper-Auftrag eines NG-Datensymbols
    input  wire        ns_first,       // mit ns_start: erstes Datensymbol des Schlitzes
    input  wire        ns_bank,        // mit ns_start und ns_first: Bank = Slot[0]
    input  wire [3:0]  ns_stufe,       // mit ns_start und ns_first: Stufe (bestimmt E fuer ns_last)
    input  wire        ns_sw,          // C1: mit ns_start: Symbol eines Steuerelements (Leser ab 9728 + 80·ns_se)
    input  wire [1:0]  ns_se,          // C1: mit ns_start und ns_sw: Steuerelement 0 ... 2 (= slot-Feld)
    input  wire        ns_blk,         // C3: mit ns_start: Blocksymbol (Systemblock/Anfrage; mit ns_first ab 10240)
    input  wire        ns_end,         // ein Takt: ng_mapper.sym_done
    output wire        ns_valid,
    input  wire        ns_ready,
    output wire        ns_bit,
    output wire        ns_last,
    // ---- Status ------------------------------------------------------------------
    output wire        busy,
    output reg         done,           // ein Takt; der Bitspeicher ist dann vollstaendig
    output reg         err,            // zusammen mit done: Auftrag unzulaessig
    output reg  [12:0] done_len,       // Zahl der Codebits des Auftrags
    // ---- Beobachtung -----------------------------------------------------------
    output wire        mon_pre_valid,
    output wire [7:0]  mon_pre_byte,
    output wire        mon_enc_valid,
    output wire [7:0]  mon_enc_byte,
    output wire        mon_bw_en,
    output wire [13:0] mon_bw_addr,
    output wire        mon_bw_bit,
    output wire [12:0] mon_bw_idx
);
    localparam [2:0] K_DLSLOT = 3'd0, K_ULSLOT = 3'd3;      // C3 Stufe 3: K_DLCTRL 1, K_SYNCINFO 2, K_ULCTRL 4, K_RACH 5 entfallen
    localparam [2:0] K_STEUER = 3'd6;  // C1: Steuerworte
    localparam [2:0] K_BLOCK  = 3'd7;  // C3: Block (Systemblock, Anfrage)

    localparam [2:0] S_IDLE  = 3'd0,   // wartet auf einen Auftrag (C3 Stufe 3: S_FETCH … S_FLUSH entfallen)
                     S_LJOB  = 3'd6,   // NG: Datenslot: Auftrag an ng_ldpc_enc
                     S_LRUN  = 3'd7;   // NG: Datenslot: Bytes hinein, Sendebits in den Bitspeicher

    localparam [13:0] BANK1 = 14'd4160;                // NG: Basis der Datenbank 1 (Bank 0 ab 0)
    localparam [13:0] SW_BASIS = 14'd9728;             // C1: Bitspeicher der Steuerelemente, SE s ab 9728 + 80·s
    localparam [1:0]  SW_AUS = 2'd0,                   // C1: Ablauf kind 6: kein Auftrag
                      SW_REQ = 2'd1,                   // C1: Ringbyte anfordern (txm_en)
                      SW_BIT = 2'd2;                   // C1: ein Ringbit je Takt in den Bitspeicher
    localparam [13:0] BLK_BASIS = 14'd10240;           // C3: Bitspeicher der Blockarten (kind 7)

    // NG: die Laengentafel tbs() der Vorlage entfaellt (Laenge k/8 steht in der Stufentabelle von ng_ldpc_rom)

    reg [2:0]  state_r;
    reg [3:0]  stufe_r;     // NG: war mcs_r[2:0]
    reg [1:0]  rv_r;        // NG
    reg        par_r;
    reg [1:0]  slot_r;
    reg [8:0]  idx_r;       // laufender Byteindex (C3 Stufe 3: ohne data_r, crc_r, scr_r, hdr_r, nlast_r, sh_r, bit_r)

    // C1: Auftrag kind 6 (Steuerworte), eigener Ablauf neben state_r (state_r bleibt dabei S_IDLE)
    reg        sw_act_r;    // Auftrag läuft
    reg [1:0]  sw_st_r;     // SW_AUS, SW_REQ, SW_BIT
    reg        sw_par_r;    // Parität des TXMEM
    reg [1:0]  sw_ok_r;     // Eintrag 2, 1 wird ausgewertet ([1] = k 2, [0] = k 1; k 0 braucht nur die Annahme)
    reg [5:0]  sw_kand_r;   // {kand2, kand1}
    reg [6:0]  sw_l_r;      // Ringlänge L (1 ... 127)
    reg [1:0]  sw_k_r;      // laufender Eintrag k
    reg [6:0]  sw_i_r;      // Ringbit i = j mod L
    reg [7:0]  sw_j_r;      // Sendebit j des Eintrags
    reg [7:0]  sw_jl_r;     // 80·n - 1 des Eintrags (79, 159, 239)
    reg [13:0] sw_wa_r;     // Schreibadresse 9728 + 80·s0 + j
    reg        sw_bv_r;     // das angeforderte Ringbyte steht an txm_byte (txm_valid war da)
    reg [9:0]  sw_n_r;      // geschriebene Bits des Auftrags (höchstens 3 · 240 = 720)

    // C3: Auftrag kind 7 (Block), eigener Ablauf neben state_r (state_r bleibt dabei S_IDLE); Zustände wie kind 6
    reg        bk_act_r;    // Auftrag läuft
    reg [1:0]  bk_st_r;     // SW_AUS, SW_REQ, SW_BIT
    reg [7:0]  bk_l_r;      // Ringlänge L (1 ... 255)
    reg [7:0]  bk_i_r;      // Ringbit i = j mod L
    reg [9:0]  bk_j_r;      // Sendebit j
    reg [9:0]  bk_jl_r;     // E - 1 (719 bzw. 319)
    reg [13:0] bk_wa_r;     // Schreibadresse 10240 + j
    reg        bk_bv_r;     // das angeforderte Ringbyte steht an txm_byte (txm_valid war da)

    // C1: erste Schreibadresse und 80·n - 1 je Kandidat (c1_naht.md §3)
    function [13:0] sw_wa0;
        input [2:0] kand;
        begin
            case (kand)
                3'd1:    sw_wa0 = SW_BASIS + 14'd80;       // SE1
                3'd2:    sw_wa0 = SW_BASIS + 14'd160;      // SE2
                default: sw_wa0 = SW_BASIS;                // SE0, SE0 + SE1, SE0 + SE1 + SE2
            endcase
        end
    endfunction

    function [7:0] sw_jl;
        input [2:0] kand;
        begin
            case (kand)
                3'd3:    sw_jl = 8'd159;                   // AL2
                3'd4:    sw_jl = 8'd239;                   // AL3
                default: sw_jl = 8'd79;                    // AL1
            endcase
        end
    endfunction

    wire st_idle  = (state_r == S_IDLE);
    wire st_ljob  = (state_r == S_LJOB);        // NG
    wire st_lrun  = (state_r == S_LRUN);        // NG

    assign job_ready = st_idle & ~sw_act_r & ~bk_act_r;     // C1: + Steuerwort-Auftrag (war st_idle); C3: + Block
    assign busy      = ~st_idle | sw_act_r | bk_act_r;      // C1; C3: + Block

    wire job_take = job_valid & job_ready;
    wire job_data = (job_kind == K_DLSLOT) || (job_kind == K_ULSLOT);
    wire job_bad  = !job_data || (job_stufe == 4'd15);   // NG: Stufe 15 (war mcs == 7); C3 Stufe 3: kind 1, 2, 4, 5 unzulässig
    wire job_sw   = (job_kind == K_STEUER);         // C1: eigener Ablauf, job_bad gilt dafür nicht
    wire job_bk   = (job_kind == K_BLOCK);          // C3: eigener Ablauf, job_bad gilt dafür nicht

    // ---- C3: Block (kind 7) -----------------------------------------------------------------------------------
    // Ringlänge nach Schlitz: 3 Anfrage (UE_RA[6:0]), sonst Systemblock (SW_TAB0.sb_l); 0 = Auftrag ohne Bits
    wire [7:0]  bk_l_c   = job_slot[0] ? {1'b0, src_ra_l} : src_sw[27:20];         // C3 Stufe 3: src_ra_l
    wire        bk_rq    = bk_act_r && (bk_st_r == SW_REQ);
    wire        bk_we    = bk_act_r && (bk_st_r == SW_BIT) && (txm_valid || bk_bv_r);
    wire        bk_bit   = txm_byte[bk_i_r[2:0]];
    wire [7:0]  bk_i_n   = (bk_i_r == (bk_l_r - 8'd1)) ? 8'd0 : (bk_i_r + 8'd1);
    wire        bk_jende = (bk_j_r == bk_jl_r);

    // ---- C1: Steuerworte - Auswahl der Einträge -------------------------------------------------------------
    // auswertbar: valid, kand <= 4, L != 0 (c1_naht.md §3); Start mit dem ersten auswertbaren Eintrag
    wire [2:0]  sw_ok_c  = {src_sw[11] && (src_sw[10:8] <= 3'd4), src_sw[7] && (src_sw[6:4] <= 3'd4),
                            src_sw[3] && (src_sw[2:0] <= 3'd4)} & {3{src_sw[18:12] != 7'd0}};
    wire [1:0]  sw_k0    = sw_ok_c[0] ? 2'd0 : (sw_ok_c[1] ? 2'd1 : 2'd2);
    wire [2:0]  sw_kand0 = sw_ok_c[0] ? src_sw[2:0] : (sw_ok_c[1] ? src_sw[6:4] : src_sw[10:8]);
    // nächster auswertbarer Eintrag nach sw_k_r
    wire        sw_rest1 = sw_ok_r[0] && (sw_k_r == 2'd0);
    wire        sw_rest2 = sw_ok_r[1] && (sw_k_r != 2'd2);
    wire [1:0]  sw_kn    = sw_rest1 ? 2'd1 : 2'd2;
    wire [2:0]  sw_kandn = sw_rest1 ? sw_kand_r[2:0] : sw_kand_r[5:3];
    // Ablauf: Anforderung, Schreibtakt (Byte liegt an), Ringbit, nächstes Ringbit i
    wire        sw_rq    = sw_act_r && (sw_st_r == SW_REQ);
    wire        sw_we    = sw_act_r && (sw_st_r == SW_BIT) && (txm_valid || sw_bv_r);
    wire        sw_bit   = txm_byte[sw_i_r[2:0]];
    wire [6:0]  sw_i_n   = (sw_i_r == (sw_l_r - 7'd1)) ? 7'd0 : (sw_i_r + 7'd1);
    wire        sw_jende = (sw_j_r == sw_jl_r);

    // NG: TXMEM-Zugriff des Datenslots: in S_LRUN je Byte ein Lesetakt (lf_req_r = 0), siehe LDPC-Teil unten
    reg         lf_req_r;                           // NG: Byte idx_r ist angefordert
    reg         lf_val_r;                           // NG: Byte idx_r steht an txm_byte (txm_valid war da)
    // C1: beim Steuerwort-Auftrag Ringbyte i div 8 von Eintrag k: Schlitz 3, Byte 448 + 16·k + i div 8
    // C3: beim Block-Auftrag über par_r = 0, slot_r = Schlitz, idx_r = 448 + i div 8 (gesetzt im Ablauf bk_*)
    assign txm_en   = (st_lrun & ~lf_req_r) | sw_rq | bk_rq;            // NG: war st_fetch & data_r; C1: + sw_rq; C3

    assign txm_par  = sw_act_r ? sw_par_r : par_r;                      // C1: Weiche
    assign txm_slot = sw_act_r ? 2'd3 : slot_r;                         // C1
    assign txm_idx  = sw_act_r ? {3'b111, sw_k_r, sw_i_r[6:3]} : idx_r; // C1

    // C3 Stufe 3: Bytequelle, CRC8 (hnap_crc_liquid), Scrambler (hnap_scrambler) und Faltungscodierer (hnap_conv_enc)
    // C3: der Steuerkanäle entfallen

    // ---- NG: LDPC-Kodierer der Datenslots ------------------------------------------
    // NG: S_LJOB: Auftrag (stufe_r, rv_r) an ng_ldpc_enc. Der Kodierer ist dann frei: sein letztes Sendebit wird
    // NG:   vor dem done des vorigen Datenslots uebernommen, und dieses Modul nimmt Auftraege nur im Ruhezustand.
    // NG: S_LRUN: Bytes idx_r = 0, 1, 2, ... des Transportblocks: txm_en (ein Takt) -> im Folgetakt txm_valid, das Byte
    // NG:   steht an txm_byte, bis das naechste angefordert wird (hnap_txmem Port b). in_valid ab txm_valid bis zur
    // NG:   Uebernahme; danach das naechste Byte (2 Takte je Byte). Der Kodierer nimmt genau k/8 Bytes; das danach
    // NG:   schon angeforderte Byte k/8 (<= 433 < 512) bleibt liegen und wird mit dem Auftragsende verworfen.
    // NG:   Die E Sendebits werden ohne Gegendruck uebernommen (out_ready = 1) und einen Takt spaeter geschrieben.
    wire        le_job_ready;
    wire        le_job_err;
    wire        le_in_ready;
    wire        le_in_valid = st_lrun & lf_req_r & (txm_valid | lf_val_r);
    wire        le_in_take  = le_in_valid & le_in_ready;
    wire        le_out_valid;
    wire        le_out_bit;
    wire        le_out_last;
    wire        le_busy_nc;
    wire        le_out_take = le_out_valid & st_lrun;
    reg  [12:0] ln_r;                               // Index des naechsten Sendebits = Zahl der uebernommenen
    reg         l_end_r;                            // letztes Sendebit im Vortakt uebernommen, wird jetzt geschrieben

    ng_ldpc_enc u_ldpc (
        .clk       (clk),
        .rst       (rst),
        .job_valid (st_ljob),
        .job_ready (le_job_ready),
        .job_stufe (stufe_r),
        .job_rv    (rv_r),
        .job_err   (le_job_err),
        .in_valid  (le_in_valid),
        .in_ready  (le_in_ready),
        .in_data   (txm_byte),
        .out_valid (le_out_valid),
        .out_bit   (le_out_bit),
        .out_last  (le_out_last),
        .out_ready (st_lrun),
        .busy      (le_busy_nc),
        .rom_ten   (lrom_ten),
        .rom_taddr (lrom_taddr),
        .rom_tdata (lrom_tdata),
        .rom_ken   (lrom_ken),
        .rom_kaddr (lrom_kaddr),
        .rom_kdata (lrom_kdata)
    );

    assign mon_pre_valid = le_in_take;                              // NG; C3 Stufe 3: nur noch Datenslot
    assign mon_pre_byte  = txm_byte;                                // NG; C3 Stufe 3
    assign mon_enc_valid = le_in_take;                              // NG; C3 Stufe 3
    assign mon_enc_byte  = txm_byte;                                // NG; C3 Stufe 3

    // ---- Ablauf -------------------------------------------------------------------
    always @(posedge clk) begin
        if (rst) begin
            state_r  <= S_IDLE;
            stufe_r  <= 4'd0;           // NG
            rv_r     <= 2'd0;           // NG
            par_r    <= 1'b0;
            slot_r   <= 2'd0;
            idx_r    <= 9'd0;
            lf_req_r <= 1'b0;           // NG
            lf_val_r <= 1'b0;           // NG
            ln_r     <= 13'd0;          // NG
            l_end_r  <= 1'b0;           // NG
            sw_act_r  <= 1'b0;          // C1
            sw_st_r   <= SW_AUS;
            sw_par_r  <= 1'b0;
            sw_ok_r   <= 2'd0;
            sw_kand_r <= 6'd0;
            sw_l_r    <= 7'd0;
            sw_k_r    <= 2'd0;
            sw_i_r    <= 7'd0;
            sw_j_r    <= 8'd0;
            sw_jl_r   <= 8'd0;
            sw_wa_r   <= 14'd0;
            sw_bv_r   <= 1'b0;
            sw_n_r    <= 10'd0;
            bk_act_r  <= 1'b0;          // C3
            bk_st_r   <= SW_AUS;
            bk_l_r    <= 8'd0;
            bk_i_r    <= 8'd0;
            bk_j_r    <= 10'd0;
            bk_jl_r   <= 10'd0;
            bk_wa_r   <= 14'd0;
            bk_bv_r   <= 1'b0;
            done     <= 1'b0;
            err      <= 1'b0;
            done_len <= 13'd0;
        end else begin
            done <= 1'b0;
            err  <= 1'b0;

            if (job_take && !job_sw && !job_bk) begin   // C1: kind 6 hat einen eigenen Ablauf (unten); C3: kind 7 auch
                if (job_bad) begin
                    done     <= 1'b1;
                    err      <= 1'b1;
                    done_len <= 13'd0;
                end else begin
                    state_r <= S_LJOB;                          // NG: Datenslot ueber ng_ldpc_enc; C3 Stufe 3: nur noch dieser
                    stufe_r <= job_stufe;                       // NG: war mcs_r <= job_mcs
                    rv_r    <= job_rv;                          // NG
                    par_r   <= job_par;
                    slot_r  <= job_slot;
                    idx_r   <= 9'd0;
                end
            end

            // ---- NG: Datenslot ueber ng_ldpc_enc
            if (job_take) begin
                lf_req_r <= 1'b0;
                lf_val_r <= 1'b0;
                ln_r     <= 13'd0;
            end
            if (st_ljob & le_job_ready)             // Auftrag vom Kodierer angenommen
                state_r <= S_LRUN;
            if (st_lrun) begin
                if (!lf_req_r)
                    lf_req_r <= 1'b1;               // txm_en liegt in diesem Takt an
                else if (txm_valid)
                    lf_val_r <= 1'b1;
                if (le_in_take) begin               // Byte uebernommen: das naechste anfordern
                    lf_req_r <= 1'b0;
                    lf_val_r <= 1'b0;
                    idx_r    <= idx_r + 9'd1;
                end
            end
            if (le_out_take)
                ln_r <= ln_r + 13'd1;
            // das letzte Sendebit wird im Takt nach seiner Uebernahme geschrieben (w_valid_r): dort done setzen,
            // mit done ist der Bitspeicher vollstaendig (wie beim Faltungskode)
            l_end_r <= le_out_take & le_out_last;
            if (l_end_r) begin
                done     <= 1'b1;
                done_len <= ln_r;
                state_r  <= S_IDLE;
            end
            // unbelegter Stufenplatz (Zc = 0 im ROM; mit job_bad nicht erreichbar): Auftrag ohne Bits beenden
            if (st_lrun & le_job_err) begin
                done     <= 1'b1;
                err      <= 1'b1;
                done_len <= 13'd0;
                state_r  <= S_IDLE;
            end

            // ---- C1: Steuerworte (kind 6): Ringe aus dem TXMEM in den Bitspeicher ab 9728 + 80·s0
            // SW_REQ: txm_en für Byte i div 8 des Eintrags k; SW_BIT: ab txm_valid je Takt ein Bit Ring[i] an sw_wa_r
            // (Schreibport unten), j und i weiter; an der Bytegrenze und nach dem Umlauf (i_n mod 8 = 0) neu anfordern.
            if (job_take && job_sw) begin
                sw_par_r  <= job_par;
                sw_ok_r   <= sw_ok_c[2:1];
                sw_kand_r <= {src_sw[10:8], src_sw[6:4]};
                sw_l_r    <= src_sw[18:12];
                sw_n_r    <= 10'd0;
                if (sw_ok_c == 3'b000) begin                // kein auswertbarer Eintrag: fertig, nichts geschrieben
                    done     <= 1'b1;
                    done_len <= 13'd0;
                end else begin
                    sw_act_r <= 1'b1;
                    sw_st_r  <= SW_REQ;
                    sw_k_r   <= sw_k0;
                    sw_i_r   <= 7'd0;
                    sw_j_r   <= 8'd0;
                    sw_jl_r  <= sw_jl(sw_kand0);
                    sw_wa_r  <= sw_wa0(sw_kand0);
                end
            end
            if (sw_rq) begin                                // txm_en liegt in diesem Takt an
                sw_bv_r <= 1'b0;
                sw_st_r <= SW_BIT;
            end
            if (sw_act_r && (sw_st_r == SW_BIT) && txm_valid)
                sw_bv_r <= 1'b1;
            if (sw_we) begin                                // Bit Ring[sw_i_r] wird in diesem Takt geschrieben
                sw_wa_r <= sw_wa_r + 14'd1;
                sw_n_r  <= sw_n_r + 10'd1;
                sw_i_r  <= sw_i_n;
                sw_j_r  <= sw_j_r + 8'd1;
                if (sw_jende) begin                         // Eintrag fertig
                    if (sw_rest1 || sw_rest2) begin         // nächster auswertbarer Eintrag
                        sw_st_r <= SW_REQ;
                        sw_k_r  <= sw_kn;
                        sw_i_r  <= 7'd0;
                        sw_j_r  <= 8'd0;
                        sw_jl_r <= sw_jl(sw_kandn);
                        sw_wa_r <= sw_wa0(sw_kandn);
                    end else begin                          // letzter Eintrag: done im Takt nach dem letzten Schreiben
                        sw_act_r <= 1'b0;
                        sw_st_r  <= SW_AUS;
                        done     <= 1'b1;
                        done_len <= {3'd0, sw_n_r} + 13'd1;
                    end
                end else if (sw_i_n[2:0] == 3'd0) begin     // Bytegrenze oder Umlauf: nächstes Ringbyte anfordern
                    sw_st_r <= SW_REQ;
                end
            end

            // ---- C3: Block (kind 7): Ring aus dem TXMEM (Parität 0, Schlitz job_slot, ab Byte 448) in den Bitspeicher
            // ab 10240; Ablauf wie kind 6 mit einem Eintrag. Das TXMEM adressieren par_r, slot_r, idx_r (Kopf).
            if (job_take && job_bk) begin
                if (!job_slot[1]) begin                     // Schlitz 0/1: unzulässig
                    done     <= 1'b1;
                    err      <= 1'b1;
                    done_len <= 13'd0;
                end else if (bk_l_c == 8'd0) begin          // L = 0: fertig, nichts gelesen oder geschrieben
                    done     <= 1'b1;
                    done_len <= 13'd0;
                end else begin
                    bk_act_r <= 1'b1;
                    bk_st_r  <= SW_REQ;
                    bk_l_r   <= bk_l_c;
                    bk_i_r   <= 8'd0;
                    bk_j_r   <= 10'd0;
                    bk_jl_r  <= job_slot[0] ? 10'd319 : 10'd719;
                    bk_wa_r  <= BLK_BASIS;
                    par_r    <= 1'b0;
                    slot_r   <= job_slot;
                    idx_r    <= 9'd448;
                end
            end
            if (bk_rq) begin                                // txm_en liegt in diesem Takt an
                bk_bv_r <= 1'b0;
                bk_st_r <= SW_BIT;
            end
            if (bk_act_r && (bk_st_r == SW_BIT) && txm_valid)
                bk_bv_r <= 1'b1;
            if (bk_we) begin                                // Bit Ring[bk_i_r] wird in diesem Takt geschrieben
                bk_wa_r <= bk_wa_r + 14'd1;
                bk_i_r  <= bk_i_n;
                bk_j_r  <= bk_j_r + 10'd1;
                idx_r   <= {4'b1110, bk_i_n[7:3]};          // TXMEM-Byte 448 + i div 8 des nächsten Ringbits
                if (bk_jende) begin                         // fertig: done im Takt nach dem letzten Schreiben
                    bk_act_r <= 1'b0;
                    bk_st_r  <= SW_AUS;
                    done     <= 1'b1;
                    done_len <= {3'd0, bk_jl_r} + 13'd1;
                end else if (bk_i_n[2:0] == 3'd0) begin     // Bytegrenze oder Umlauf: nächstes Ringbyte anfordern
                    bk_st_r <= SW_REQ;
                end
            end
        end
    end

    // ---- Schreibpfad: Codebit i -> einen Takt spaeter Schreiben ------------------------
    // NG: der Interleaver-Zugriff (ilv_*) entfaellt; Datenslot: Sendebit n von ng_ldpc_enc an die Adresse lw_addr_r
    reg        w_valid_r;
    reg        w_bit_r;
    reg [13:0] lw_addr_r;                           // NG: Schreibadresse des Datenslots, startet an der Bankbasis
    wire       w_in_valid = le_out_take;                                // NG; C3 Stufe 3: ohne Faltungscodierer

    always @(posedge clk) begin
        if (rst) begin
            w_valid_r <= 1'b0;
            w_bit_r   <= 1'b0;
            lw_addr_r <= 14'd0;                     // NG
        end else begin
            w_valid_r <= w_in_valid;                // NG: war enc_out_valid
            if (w_in_valid)                         // NG: war enc_out_valid
                w_bit_r <= le_out_bit;              // NG; C3 Stufe 3: ohne enc_out_bit
            if (job_take)                           // NG
                lw_addr_r <= job_slot[0] ? BANK1 : 14'd0;
            else if (w_valid_r)                     // C3 Stufe 3: war w_valid_r & data_r
                lw_addr_r <= lw_addr_r + 14'd1;
        end
    end

    wire [13:0] bw_addr = lw_addr_r;                                    // NG: war {1'b0, slot_r[0], ilv_tab}; C3 Stufe 3: nur Datenslot

    // C1: ein Schreibport für beide Wege (Speicher bleibt ein RAMB18); der Steuerwort-Auftrag läuft nie zugleich mit
    // C1: einem anderen Auftrag (ein Auftrag nach dem anderen, job_ready nur ohne beide)
    // C3: dazu der Block-Auftrag (kind 7), ebenfalls nie zugleich mit einem anderen Auftrag
    wire        mw_en   = w_valid_r | sw_we | bk_we;                                    // C3: + bk_we
    wire [13:0] mw_addr = sw_we ? sw_wa_r : (bk_we ? bk_wa_r : bw_addr);                // C3: + bk_wa_r
    wire        mw_bit  = sw_we ? sw_bit : (bk_we ? bk_bit : w_bit_r);                  // C3: + bk_bit

    reg bit_mem [0:16383];

    always @(posedge clk) begin
        if (mw_en)                                  // C1: war w_valid_r
            bit_mem[mw_addr] <= mw_bit;             // C1: war bit_mem[bw_addr] <= w_bit_r
    end

    // ---- NG: Bitstrom-Leser der Datenslots (ns_*) -------------------------------------
    // NG: rd_bit (C3 Stufe 3: war br_bit) haelt bei nr_val_r = 1 das Bit an der Adresse nr_addr_r. Gelesen wird beim Oeffnen (Takt nach
    // NG: ns_start) und mit jeder Uebernahme das naechste Bit (Adresse + 1 im selben Takt): 1 Bit je Takt.
    // E - 1 = 520 * Qm - 1, Qm = 2/4/6/8 fuer Stufe 0-4/5-8/9-11/12-14 (ng/sim/stufen.py, wie ng_mapper)
    function [12:0] e_m1;
        input [3:0] stufe;
        begin
            if (stufe <= 4'd4)
                e_m1 = 13'd1039;
            else if (stufe <= 4'd8)
                e_m1 = 13'd2079;
            else if (stufe <= 4'd11)
                e_m1 = 13'd3119;
            else
                e_m1 = 13'd4159;
        end
    endfunction

    // C1: erstes Bit des Steuerelements se im Bitspeicher (9728 + 80·se; se = 3 gibt es nicht und liest ab 9968)
    function [13:0] sw_se0;
        input [1:0] se;
        begin
            case (se)
                2'd0:    sw_se0 = SW_BASIS;
                2'd1:    sw_se0 = SW_BASIS + 14'd80;
                2'd2:    sw_se0 = SW_BASIS + 14'd160;
                default: sw_se0 = SW_BASIS + 14'd240;
            endcase
        end
    endfunction

    reg         rd_bit;                             // C3 Stufe 3: Ausgang des Leseports (war Port br_bit)
    reg         nr_act_r;                           // Leser offen (ns_start ... ns_end)
    reg         nr_val_r;                           // br_bit gilt fuer nr_addr_r
    reg  [13:0] nr_addr_r;                          // Adresse des anliegenden bzw. naechsten Bits
    reg  [12:0] nr_cnt_r;                           // Bits des Schlitzes bisher
    reg  [12:0] nr_last_r;                          // E - 1

    wire        nr_fire = nr_act_r & nr_val_r & ns_ready;
    wire        nr_rd   = nr_act_r & (~nr_val_r | nr_fire);
    wire [13:0] nr_addr = nr_fire ? (nr_addr_r + 14'd1) : nr_addr_r;

    assign ns_valid = nr_act_r & nr_val_r;
    assign ns_bit   = rd_bit;                       // C3 Stufe 3: war br_bit
    assign ns_last  = (nr_cnt_r == nr_last_r);

    always @(posedge clk) begin
        if (rst) begin
            nr_act_r  <= 1'b0;
            nr_val_r  <= 1'b0;
            nr_addr_r <= 14'd0;
            nr_cnt_r  <= 13'd0;
            nr_last_r <= 13'd0;
        end else begin
            if (nr_rd)
                nr_val_r <= 1'b1;
            if (nr_fire) begin
                nr_addr_r <= nr_addr_r + 14'd1;
                nr_cnt_r  <= nr_cnt_r + 13'd1;
            end
            if (ns_start) begin
                nr_act_r <= 1'b1;
                nr_val_r <= 1'b0;
                if (ns_first) begin
                    nr_addr_r <= ns_bank ? BANK1 : 14'd0;
                    nr_cnt_r  <= 13'd0;
                    nr_last_r <= e_m1(ns_stufe);
                end
                if (ns_sw) begin                    // C1: Steuerelement: eigene Basis, ns_last bleibt 0 (80 < 8191)
                    nr_addr_r <= sw_se0(ns_se);
                    nr_cnt_r  <= 13'd0;
                    nr_last_r <= 13'h1FFF;
                end
                if (ns_blk && ns_first) begin       // C3: erstes Blocksymbol: Basis 10240, ns_last bleibt 0 (720 < 8191)
                    nr_addr_r <= BLK_BASIS;
                    nr_cnt_r  <= 13'd0;
                    nr_last_r <= 13'd8191;
                end
            end
            if (ns_end) begin
                nr_act_r <= 1'b0;
                nr_val_r <= 1'b0;
            end
        end
    end

    // NG: ein Leseport fuer beide Leser (war: br_en/br_addr direkt); C3 Stufe 3: nur noch ns_* (br_* entfällt)
    always @(posedge clk) begin
        if (nr_rd)                                  // NG: war br_en; C3 Stufe 3: war rd_en
            rd_bit <= bit_mem[nr_addr];             // NG: war br_addr; C3 Stufe 3: war rd_addr
    end

    assign mon_bw_en   = mw_en;                                 // C1: war w_valid_r (gleich ohne Steuerwort-Auftrag)
    assign mon_bw_addr = mw_addr;                               // C1: war bw_addr
    assign mon_bw_bit  = mw_bit;                                // C1: war w_bit_r
    assign mon_bw_idx  = sw_we ? {5'd0, sw_j_r} :               // C1: Steuerworte: j im Eintrag
                         (bk_we ? {3'd0, bk_j_r} : ln_r);       // C3: Block: j; Stufe 3: Datenslot n (war w_idx_r)

    // NG: + le_busy_nc; C3: + src_sw[19] (sb_valid wertet ng_tx_ctl aus)
    // C3 Stufe 3: ohne crc16_nc, enc_*_nc, w_idx_r; job_kind trägt nur noch über job_data, job_sw, job_bk Information
    wire unused_ok = &{1'b0, slot_r[1], le_busy_nc, src_sw[19]};
endmodule

`default_nettype wire
