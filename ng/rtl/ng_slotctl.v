// ng_slotctl.v - Ablaufsteuerung des HNAP-NG-Empfangs für beide Rollen: Symbolraster aus der Empfangszeitlinie von
//                hnap_timebase, Synchronisation des Endgeräts mit Freilauf und Annahmefenster, RA-Suche der Basisstation
//                mit rach_timing (HNAP-NG Stufe C, Meilenstein C3, Arbeitspaket C3.7)
//
// Verbindlich: ng/fpga/c3_naht.md §3 (Signale, Symbolraster und Ereignisse, Zustände UE und BS), §9 (NG_SYNC, SYNC_ST,
// Zähler), §11 (Fristen Y3 … Y6) („Naht“); Rechenvorschrift ng/sim/sync_ablauf.py („Modell“, Klasse Ablauf; seine
// Auslegungen E1 … E10 der Naht sind hier übernommen und unten mit (E…) vermerkt). Prüfstand ng/tb/slotctl.
// Ersetzt mit der Stufe 2 „Umschaltung“ hnap_slotctl (UE) und hnap_slotctl_bs (BS); Instanz u_nsc in ng_rx_chain,
// Reset rst wie u_sync. Das Modul verarbeitet selbst keine Symbole: es steuert hnap_sync (Suche starten, begrenzen,
// beenden), gibt den Epochenbefehl an hnap_timebase, schlägt jedes begonnene Symbol in hnap_symtab nach (die Antwort
// st_valid/st_ent hören ng_rx_ctl und ng_ton_det, nicht dieses Modul) und meldet die RA-Akquisition an ng_rx_ctl.
//
//   hnap_timebase (tb_stb, t_abs, rx_sym_start, rx_frame/sf/sym/smp) ─► Symbolereignis: cur_base = t_abs − rx_smp,
//        cur_frame/sf/sym, st_req ─► hnap_symtab ─► st_valid/st_ent an ng_rx_ctl, ng_ton_det
//   Symbolereignis (sf 0, sym 48) ─► sy_start mit Suchfenster ─► hnap_sync ─► sy_acq (s, Frequenzwort, E) / Ende
//        UE: Lage d = (s + 1) − Soll gegen ± fenster ─► Epochenbefehl epoch_t = s + 1 oder Freilauf (frei + 1) / Verlust
//        BS: rach_timing = (s − b48) − 339 gegen −16 … +64 ─► ra_stb (n0 = s + 1, Rahmen, rach_timing, Frequenzwort)
//
// Zustände (zustand = sync_st[7:5]): 0 Ruhe, 1 Suche (UE, nicht synchron), 2 folgt (UE), 3 Neusuche (UE),
//   4 läuft (BS), 5 RA-Suche (BS). Übergänge wie Naht §3.3, §3.4 und Modell (Kopf „Zustände UE/BS“):
//   UE 0 → 1  rx_en und ein Abtastwert geschrieben (rb_t_wr ≠ 0): freie Suche, sy_start_n = t + 63, ohne Grenze und Filter
//      1 → 2  sy_acq: Epochenbefehl, sync_t/_e/_cfo ← s/E/Frequenzwort, synced, synced_once, ev_acq, ev_gain, frei ← 0;
//             das rx_sym_start des folgenden Abtastwerts wird übergangen (E10)
//      2 → 3  Symbolereignis (sf 0, sym 48) mit Beginn b: Soll ← b + 952; sy_start mit sy_start_n = b, sy_lim_n = b + 1087,
//             CFO-Filter mit dem Vorwert sy_cfo_prev; in Zustand 3 ebenso (E3: neuer Start ohne Zähler)
//      3 → 2  sy_acq mit |d| ≤ fenster: Epochenbefehl, sync_* ← …, ev_acq, frei ← 0, dt ← d, letzte ← 001
//      3      sy_acq mit |d| > fenster: dt_abgel ← sat8(d), cnt_sy[1], letzte ← 010, dann „verfehlt“
//      3      sy_active fällt ohne sy_acq: letzte ← 100, dann „verfehlt“
//      verfehlt: frei ← min(frei + 1, 31), cnt_sy[0]; frei > halt → Verlust, sonst → 2 (halt = 31: nie Verlust, E8)
//      Verlust: war synced: synced ← 0, ev_loss, cnt_sy[2] (aus Zustand 1 beides nicht, E4); Sperre des Symbolrasters
//             gelöscht (E7); freie Suche wie aus der Ruhe → 1. frei, dt, dt_abgel, letzte bleiben stehen
//      1, 2, 3  ng_sync_neu: wie Verlust.  ng_abbruch: wie Verlust, im ersten Abtastwert der neuen Zählung
//      1, 2, 3  rx_en = 0: sy_stop, wenn eine Suche läuft (Zustand 1, 3; E5), synced ← 0 ohne Ereignis → 0
//   BS 0 → 4  rx_en (ohne Bedingung an rb_t_wr)
//      4 → 5  Symbolereignis (sf 0, sym 48) mit Beginn b, Rahmen f: b48 ← b, Rahmen des Fensters ← f; sy_start mit
//             sy_start_n = b + 63, sy_lim_n = b + 1087, ohne Filter; in Zustand 5 ebenso (E3)
//      5 → 4  sy_acq: sync_* ← …, ev_acq; rt = (s − b48) − 339; −16 ≤ rt ≤ 64: ra_stb, dt ← rt, letzte ← 001 (E6);
//             sonst cnt_sy[1], dt_abgel ← sat8(rt), letzte ← 010
//      5 → 4  sy_active fällt ohne sy_acq: letzte ← 100
//      4, 5   rx_en = 0 → 0 (sy_stop in Zustand 5, E5); ng_abbruch: sy_stop in Zustand 5, Sperre gelöscht, weiter in 4
//   In jedem Zustand: sy_acq → sync_cfo_roh ← sy_cfo (sonst ist eine Akquisition in den Zuständen 0, 2, 4 ohne Wirkung,
//   E9); cnt_sy[3] = sy_ev_valid ∧ (sy_ev_kind = 1), cnt_sy[4] = sy_ev_valid ∧ sy_ev_reset (ev_reset ist in hnap_sync
//   ein Pegel, hnap_sync.v:828, 886; E2).
//
// Symbolraster (Naht §3.2): mit jedem tb_stb ∧ rx_sym_start bei rx_en und (BS oder synced) ein Symbolereignis:
//   cur_base ← t_abs[31:0] − rx_smp, cur_frame/sf/sym ← rx_frame/sf/sym, st_req (st_sf = cur_sf, st_sym = cur_sym);
//   die Register gelten im Takt von st_valid und bis zum nächsten st_req. Ein rx_sym_start mit derselben (Rahmen, sf,
//   sym) wie das zuletzt AUSGEGEBENE Ereignis wird übergangen (Sperre; gelöscht bei Verlust, in der Ruhe und beim
//   Abbruch an der BS, E7). Kein Symbolereignis im Takt von ng_abbruch (E1) und im Abtastwert nach dem ersten Fang (E10).
//
// Aufbau: ein Ablaufwerk q_r bearbeitet EINE Sache zur Zeit, jede in wenigen Takten, jeder Schritt mit höchstens einer
//   Rechnung zwischen zwei Registern (Vergleiche gegen Soll-Epoche, Fenster und Bereich laufen über die Register d_r,
//   ds_r, inf_r/inr_r; die Zählerstände der Zeitbasis gehen nur in einen Subtrahierer und einen Gleichheitsvergleich,
//   beide mit Register dahinter). Eingänge werden festgehalten und der Reihe nach abgearbeitet:
//     Tick   tb_stb ─► Stufe 0 (tks_r, tka_r) ─► Vorrechnung (base_r = t_abs − rx_smp, gl_r = „dasselbe Symbol wie das
//            letzte Ereignis“, is48_r) ─► Q_T: Symbolereignis, Abbruch, Start aus der Ruhe ─► bei (sf 0, sym 48)
//            Q_S1 … Q_S3: sy_start_n, sy_lim_n, Soll-Bezug über das gemeinsame Addierwerk, dann sy_start
//     Akquisition  sy_acq ─► aq_n_r, aq_e_r, sync_cfo_roh ─► Q_A0: d_r = s − Bezug, s + 1 ─► Q_A1: ds_r = sat8(d),
//            Übertrag der 48-bit-Erweiterung ─► Q_A2: im Fenster / im Bereich ─► Q_A3: Wirkung
//     Ende   fallende Flanke von sy_active ohne sy_acq im selben Takt (sy_acq hat Vorrang) ─► Q_X
//     ng_sync_neu ─► Q_N;  Pegel rx_en/role_ue (einen Takt verzögert) gegen den wirksamen Stand ─► Q_E
//     verfehlt Q_V0 (frei + 1), Q_V1 (gegen halt);  Verlust Q_L;  freie Suche Q_F (sy_start_n = tm_r + 63)
//   Reihenfolge = die des Modells: der Tick eines Abtastwerts kommt vor einem Stimulus desselben Takts, sonst gilt die
//   Reihenfolge des Eintreffens; Stimuli verschiedener Art, die zugleich anstehen, in der festen Folge rx_en/Rolle,
//   ng_sync_neu, Akquisition, Ende. Die Zeit t eines Stimulus ist t_abs des zuletzt bearbeiteten Ticks (tm_r).
//
// Takte (gemessen am echten hnap_timebase in ng/tb/slotctl, C3.12, ergebnis.txt Abschnitt „Zeiten“; Takt 0 = Takt des
//   Eingangspulses):
//   tb_stb in Takt 0 → st_req in Takt 4 → st_valid in Takt 5; sy_start der Neusuche bzw. RA-Suche in Takt 7; sy_start aus
//   der Ruhe in Takt 5, nach ng_abbruch in Takt 6
//   sy_acq in Takt 0 → epoch_stb, ra_stb, ev_acq, ev_gain in Takt 6; verworfen: cnt_sy[1] in Takt 6, cnt_sy[0] in
//   Takt 7, mit Verlust ev_loss und cnt_sy[2] in Takt 9, sy_start der freien Suche in Takt 10
//   sy_active fällt in Takt 0 → cnt_sy[0] in Takt 4, mit Verlust ev_loss in Takt 6, sy_start in Takt 7
//   ng_sync_neu in Takt 0 → ev_loss in Takt 4, sy_start in Takt 5; rx_en → sy_stop in Takt 3, sy_start in Takt 4
//   Steht gerade eine andere Sache an, kommt deren Dauer dazu: st_req spätestens in Takt 9 (gemessen hinter einer
//   verworfenen Akquisition ohne Verlust, die einen Takt vor tb_stb eintraf), epoch_stb/ra_stb/ev_acq spätestens 12
//   Takte nach sy_acq (gemessen 9 hinter einem Tick; 12 gerechnet hinter dem Tick von (sf 0, sym 48)). Der Zeitvertrag
//   der Zeitbasis (mindestens 128 Takte je Abtastwert, Werte stehen bis zum nächsten tb_stb) lässt dafür reichlich
//   Raum; der Epochenbefehl wirkt wie bisher ab dem nächsten oder übernächsten Abtastwert (hnap_timebase.v:57-60;
//   gemessen: ein Befehl 12 Takte nach tb_stb wirkt ab t + 1, einer 4 Takte vor dem nächsten tb_stb erst ab t + 2).
//
// ENTSCHEIDUNGEN dieses Moduls (wo Naht und Modell eine Einzelheit offen lassen; (A) = Abweichung vom Wortlaut der Naht)
//   (S1) (A) sy_start_n der freien Suche = t + 63 mit t = t_abs[31:0] des zuletzt bearbeiteten Ticks (tm_r), nicht
//        rb_t_wr − 1 + 63: rb_t_wr hinkt im Takt von tb_stb einen Takt nach und steht nach ng_abbruch noch auf dem
//        alten Wert (ng_rx_chain.v:389-395; Befund und Empfehlung C3.2). rb_t_wr dient nur noch als Bedingung
//        „ein Abtastwert ist geschrieben“ (rb_t_wr ≠ 0, über das Register da_r) für den Start des UE aus der Ruhe.
//   (S2) sy_cfo_prev ist kombinatorisch (ktx_n ≠ 0 ? ktx_dtheta : sync_cfo); hnap_sync übernimmt es mit sy_start
//        (hnap_sync.v:900-907). Bei sy_cfo_filt_en = 0 ist es ohne Bedeutung, ebenso sy_lim_n bei sy_lim_en = 0.
//   (S3) epoch_t[31:0] trägt ab der Bearbeitung jeder Akquisition s + 1 (auch an der BS und bei einer verworfenen);
//        epoch_t gilt nur im Takt von epoch_stb. epoch_t[47:32] = t_abs[47:32] des letzten Ticks, + 1 bzw. − 1, wenn
//        s + 1 jenseits eines Überlaufs der unteren 32 bit liegt (dasselbe wie t_abs + sext32((s + 1) − t_abs[31:0]),
//        hnap_slotctl.v:251-254, ohne 48-bit-Addierer).
//   (S4) ra_n0, ra_frame, ra_timing, ra_cfo sind eigene Register und stehen bis zum nächsten ra_stb (Naht §3.1).
//   (S5) Die Rolle wird beim Verlassen der Ruhe festgehalten (rl_r); ein Wechsel von role_ue bei rx_en = 1 wirkt wie
//        rx_en = 0 und danach wieder 1 (die Naht nennt für Zustand 0 „falsche Rolle“; ROLE ändert sich nur bei
//        tb_run = 0, hnap_timebase.v:17).
//   (S6) Kein Port st_valid/st_ent: das Modul wertet den Tafeleintrag nicht aus (Naht §3.1 nennt beide in der Zeile des
//        Nachschlagens zwischen u_nsc und hnap_symtab; Abnehmer sind ng_rx_ctl und ng_ton_det).
//   (S7) ng_abbruch wird mit dem Tick bearbeitet, mit dem er kommt (tb_restart fällt mit tb_stb zusammen,
//        hnap_timebase.v:556-583); ein Puls ohne tb_stb wird bis zum nächsten Tick gemerkt (abp_r).
//   (S8) dt und dt_abgel kommen aus dem auf s8 gesättigten d (ds_r); angenommene Werte liegen in ± 63 bzw. −16 … 64.
// GRENZEN (gemeldet): (1) Treffen binnen rund 10 Takten zwei Stimuli verschiedener Art UND ein tb_stb zusammen, kann
//   der Tick vor einem Stimulus bearbeitet werden, der einen Takt vor ihm eintraf (dessen t ist dann um 1 größer) – ohne
//   Folgen für den Betrieb. (2) In dem einen Abtastwert je 2^32, in dem rb_t_wr = 0 ist, wartet der Start des UE aus der
//   Ruhe auf den nächsten Tick (Naht: rb_t_wr ≠ 0; das Modell startet dort sofort). (3) rach_timing und d sind die
//   32-bit-Differenz als s32; das Modell rechnet rt = s32(s − b48) − 339 ohne zweiten Umlauf – verschieden erst ab
//   |s − b48| ≥ 2^31 − 339.
//
// Fläche (geschätzt, nicht gebaut): Subtrahierer base_r 32, gemeinsames Addierwerk (Summand aus drei Registern,
//   Konstante 11 bit) rund 45, d_r 32, Sättigung, Fenster und Bereich rund 26, 48-bit-Erweiterung 32 (Vergleich 31 bit,
//   ± 1 auf 16 bit), sy_cfo_prev 32, Gleichheit 25 bit und rb_t_wr ≠ 0 rund 16, Ablaufwerk, Zähler und Freigaben rund
//   110: zusammen rund 325 LUT (Vorgabe rund 450, Naht §14) und 707 FF (aus den Registerbreiten gezählt); kein
//   Blockspeicher, kein DSP.
// Mutanten-Anker: ng/tb/slotctl/run_slotctl.py (MUTANTEN) verlangt jede dort genannte Zeile genau einmal in dieser
//   Datei – Wortlaut der betroffenen Zeilen nur zusammen mit der Liste ändern.
`timescale 1ns/1ps
`default_nettype none

module ng_slotctl (
    input  wire         clk,
    input  wire         rst,            // synchron, aktiv 1 (wie u_sync)
    // ---- Konfiguration (Register) ---------------------------------------------------------------------
    input  wire         rx_en,          // CTRL.rx_enable (Pegel)
    input  wire         role_ue,        // ROLE[1]: 0 = BS, 1 = UE (Pegel)
    input  wire [11:0]  ng_sync,        // {ra_vorw, fenster[5:0], halt[4:0]} = NG_SYNC[16], [13:8], [4:0] (Pegel)
    input  wire         ng_sync_neu,    // Puls: NG_SYNC[31] = 1 geschrieben (freie Neusuche, nur UE)
    input  wire [3:0]   ktx_n,          // Kontextregister n: bei n ≠ 0 ist ktx_dtheta der Vorwert des CFO-Filters
    input  wire [31:0]  ktx_dtheta,     // Kontextregister Δθ
    // ---- Zeitbasis (hnap_timebase, Empfangszeitlinie beider Rollen) und Schreibstand des Ringpuffers ----
    input  wire         ng_abbruch,     // Puls (tb_restart): Abtaststrom unterbrochen, t_abs beginnt neu
    input  wire         tb_stb,
    input  wire [47:0]  t_abs,          // gültig mit tb_stb, steht bis zum nächsten
    input  wire         rx_sym_start,   // Puls mit tb_stb
    input  wire [15:0]  rx_frame,
    input  wire [2:0]   rx_sf,
    input  wire [5:0]   rx_sym,
    input  wire [6:0]   rx_smp,
    input  wire [31:0]  rb_t_wr,        // Register von ng_rx_chain: t_abs + 1 des letzten Schreibens, nach rst 0
    // ---- hnap_sync --------------------------------------------------------------------------------------
    output reg          sy_start,       // Puls
    output reg  [31:0]  sy_start_n,     // gilt mit sy_start
    output reg          sy_lim_en,
    output reg  [31:0]  sy_lim_n,
    output reg          sy_cfo_filt_en,
    output wire [31:0]  sy_cfo_prev,
    output reg          sy_stop,        // Puls
    input  wire         sy_acq,         // Puls
    input  wire [31:0]  sy_acq_n,       // Akzeptanzindex s (gilt mit sy_acq)
    input  wire [31:0]  sy_cfo,         // Frequenzwort (gilt mit sy_acq)
    input  wire [37:0]  sy_rssi_e,      // E (gilt mit sy_acq)
    input  wire         sy_active,      // Suche läuft
    input  wire         sy_ev_valid,    // Puls je Auswertung
    input  wire [2:0]   sy_ev_kind,     // 0 seek, 1 detect, 2 s0a, 3 s0b, 4 s1
    input  wire         sy_ev_reset,    // s1: 16. Fehlversuch (Pegel bis zum nächsten Ereignis)
    // ---- hnap_symtab, Port rx (Anfrage; die Antwort geht an ng_rx_ctl und ng_ton_det) -------------------
    output reg          st_req,         // Puls
    output wire [2:0]   st_sf,
    output wire [5:0]   st_sym,
    // ---- Symbolereignis (Register; gelten im Takt von st_valid und bis zum nächsten st_req) -------------
    output reg  [31:0]  cur_base,       // Abtastnummer des ersten Werts (Schutzzeit) des nachgeschlagenen Symbols
    output reg  [15:0]  cur_frame,
    output reg  [2:0]   cur_sf,
    output reg  [5:0]   cur_sym,
    // ---- Epochenbefehl an hnap_timebase -----------------------------------------------------------------
    output reg          epoch_stb,      // Puls
    output reg  [47:0]  epoch_t,        // s + 1, auf 48 bit erweitert (gilt mit epoch_stb)
    // ---- RA-Akquisition im zulässigen Bereich an ng_rx_ctl (BS) -----------------------------------------
    output reg          ra_stb,         // Puls
    output reg  [31:0]  ra_n0,          // s + 1
    output reg  [15:0]  ra_frame,       // Rahmen des RA-Fensters
    output reg  [15:0]  ra_timing,      // rach_timing (s16)
    output reg  [31:0]  ra_cfo,         // Frequenzwort der Sync
    // ---- Zustand, Register, Ereignisse ------------------------------------------------------------------
    output reg          synced,         // STATUS[1] (UE)
    output reg          synced_once,    // STATUS[2] (UE)
    output reg          ev_acq,         // Puls je angenommener Akquisition (BS: je RA-Akquisition)
    output reg          ev_gain,        // Puls: IRQ sync_gain
    output reg          ev_loss,        // Puls: IRQ sync_loss
    output reg  [31:0]  sync_cfo,       // Frequenzwort der letzten angenommenen Akquisition
    output reg  [31:0]  sync_t,         // ihr Akzeptanzindex s
    output reg  [37:0]  sync_e,         // ihr E
    output reg  [31:0]  sync_cfo_roh,   // sy_cfo der letzten Akquisition überhaupt (SYNC_CFO_ROH)
    output wire [26:0]  sync_st,        // {letzte[2:0], dt_abgel[7:0], dt[7:0], zustand[2:0], frei[4:0]} (SYNC_ST)
    output reg  [4:0]   cnt_sy          // Pulse: [0] frei, [1] verworfen, [2] Verlust, [3] SEEK-Detektion, [4] S1-Reihe
);
    // ------------------------------------------------------------------ Konstanten
    localparam [2:0]  Z_RUHE = 3'd0, Z_SUCHE = 3'd1, Z_FOLGT = 3'd2, Z_NEUS = 3'd3, Z_LAEUFT = 3'd4, Z_RASU = 3'd5;
    localparam [3:0]  Q_IDLE = 4'd0,    // Verteiler
                      Q_T    = 4'd1,    // Tick eines Abtastwerts
                      Q_S1   = 4'd2,    // Suchbeginn bei (sf 0, sym 48): sy_start_n
                      Q_S2   = 4'd3,    //   sy_lim_n
                      Q_S3   = 4'd4,    //   Bezug der Lage, sy_start
                      Q_A0   = 4'd5,    // Akquisition: d und s + 1
                      Q_A1   = 4'd6,    //   Sättigung, Übertrag der Epoche
                      Q_A2   = 4'd7,    //   im Fenster / im Bereich
                      Q_A3   = 4'd8,    //   Wirkung
                      Q_V0   = 4'd9,    // verfehlt: frei + 1
                      Q_V1   = 4'd10,   //   gegen halt
                      Q_L    = 4'd11,   // Verlust
                      Q_F    = 4'd12,   // freie Suche starten
                      Q_N    = 4'd13,   // ng_sync_neu
                      Q_E    = 4'd14,   // rx_en bzw. Rolle geändert
                      Q_X    = 4'd15;   // Suche ohne Akquisition beendet
    localparam [10:0] K_EINS = 11'd1,       // s + 1
                      K_FREI = 11'd63,      // freie Suche: erste Auswertung beim ersten Index + 63
                      K_RA   = 11'd63,      // RA-Suche: erste Auswertung bei b48 + 63
                      K_LIM  = 11'd1087,    // Grenze b48 + 16·68 − 1 (Ende von sym 63)
                      K_UE   = 11'd951,     // Bezug des UE: d = s − (b48 + 951) = (s + 1) − (b48 + 952)
                      K_BS   = 11'd339;     // Bezug der BS: rach_timing = s − (b48 + 339)

    // ------------------------------------------------------------------ Register
    reg  [3:0]  q_r;            // Ablaufwerk
    reg  [2:0]  z_r;            // zustand
    reg         en_r;           // wirksames rx_en
    reg         rl_r;           // wirksame Rolle (1 = UE), festgehalten beim Verlassen der Ruhe
    reg         rxen_r, role_r; // Pegel rx_en, role_ue einen Takt verzögert (Eintreffen wie ein Puls)
    reg         tk0_r;          // Tick, Stufe 0: tb_stb des Vortakts
    reg         tks_r;          //   sein rx_sym_start
    reg         tka_r;          //   mit ng_abbruch
    reg         tkp_r;          // Tick vorgerechnet, wartet auf Q_T
    reg         abp_r;          // ng_abbruch ohne tb_stb gemerkt
    reg  [31:0] base_r;         // t_abs − rx_smp des wartenden Ticks
    reg         gl_r;           // (Rahmen, sf, sym) des wartenden Ticks = letztes Symbolereignis
    reg         is48_r;         // wartender Tick liegt in (sf 0, sym 48)
    reg  [47:0] tm_r;           // t_abs des zuletzt bearbeiteten Ticks
    reg         cv_r;           // Sperre gilt: cur_frame/sf/sym sind das zuletzt ausgegebene Ereignis
    reg         e10_r;          // rx_sym_start des nächsten Ticks übergehen (E10)
    reg         da_r;           // rb_t_wr ≠ 0
    reg         act_r;          // sy_active des Vortakts
    reg         pa_r, pe_r, pn_r;   // wartend: Akquisition, Ende der Suche, ng_sync_neu
    reg  [31:0] aq_n_r;         // s der wartenden Akquisition
    reg  [37:0] aq_e_r;         // ihr E
    reg  [31:0] bz_r;           // Bezug der Lage: b48 + 951 (UE) bzw. b48 + 339 (BS)
    reg  [15:0] wf_r;           // Rahmen des Suchfensters
    reg  [31:0] d_r;            // s − Bezug = d (UE) bzw. rach_timing (BS), s32
    reg  [7:0]  ds_r;           // d auf s8 gesättigt
    reg         inf_r, inr_r;   // d im Fenster (UE) / rach_timing im Bereich (BS)
    reg         eup_r, edn_r;   // Epoche: obere 16 bit + 1 / − 1
    reg  [4:0]  frei_r;
    reg  [7:0]  dt_r, dta_r;    // dt, dt_abgel
    reg  [2:0]  let_r;          // letzte: 001 angenommen, 010 verworfen, 100 keine Akquisition

    // ------------------------------------------------------------------ abgeleitete Größen
    wire [4:0]  halt    = ng_sync[4:0];
    wire [5:0]  fenster = ng_sync[10:5];
    wire        ue      = rl_r;
    wire        en_chg  = (rxen_r != en_r) || (en_r && (role_r != rl_r));
    wire        suche_l = (z_r == Z_SUCHE) || (z_r == Z_NEUS) || (z_r == Z_RASU);       // hnap_sync sucht für uns
    wire        ruhe_st = ue && (z_r == Z_RUHE) && en_r && da_r;                        // UE: Start aus der Ruhe
    wire        sym_ev  = tks_r && !e10_r && en_r && (!ue || synced) && !(cv_r && gl_r);

    // gemeinsames Addierwerk: Summand aus tm_r, cur_base, aq_n_r plus Konstante je Schritt
    reg  [31:0] r_a;
    reg  [10:0] r_k;
    always @* begin
        case (q_r)
            Q_A0:    begin r_a = aq_n_r;     r_k = K_EINS;                 end
            Q_S1:    begin r_a = cur_base;   r_k = ue ? 11'd0 : K_RA;      end
            Q_S2:    begin r_a = cur_base;   r_k = K_LIM;                  end
            Q_S3:    begin r_a = cur_base;   r_k = ue ? K_UE : K_BS;       end
            default: begin r_a = tm_r[31:0]; r_k = K_FREI;                 end      // Q_F
        endcase
    end
    wire [31:0] r_sum = r_a + {21'd0, r_k};

    // Lage: Sättigung auf s8, Fenster des UE, Bereich der BS (über die Register d_r und ds_r)
    wire               d_kl   = (d_r[31:7] == 25'd0) || (d_r[31:7] == 25'h1FFFFFF);     // −128 … 127
    wire [7:0]         d_sat  = d_kl ? d_r[7:0] : (d_r[31] ? 8'h80 : 8'h7F);
    wire signed [7:0]  ds_s   = $signed(ds_r);
    wire signed [7:0]  fen_s  = $signed({2'b00, fenster});
    wire               in_fen = (ds_s <= fen_s) && (ds_s >= -fen_s);
    wire               in_ra  = (ds_s >= -8'sd16) && (ds_s <= 8'sd64);

    // Epoche: epoch_t[31:0] = s + 1 (ab Q_A1); obere 16 bit aus tm_r, ± 1 über den Vergleich der unteren 31 bit
    wire        ep_lt = (epoch_t[30:0] < tm_r[30:0]);
    wire [15:0] ep_hi = tm_r[47:32] + (eup_r ? 16'd1 : (edn_r ? 16'hFFFF : 16'd0));

    // Wirkung einer Akquisition nach Zustand
    wire        a_fang = (z_r == Z_SUCHE);                  // erster Fang
    wire        a_neus = (z_r == Z_NEUS);                   // Neusuche des UE
    wire        a_ra   = (z_r == Z_RASU);                   // RA-Suche der BS
    wire        a_an   = a_fang || (a_neus && inf_r);       // UE: Akquisition angenommen
    wire        a_gut  = a_neus ? inf_r : inr_r;            // im Fenster bzw. im Bereich

    assign st_sf       = cur_sf;
    assign st_sym      = cur_sym;
    assign sy_cfo_prev = (ktx_n != 4'd0) ? ktx_dtheta : sync_cfo;
    assign sync_st     = {let_r, dta_r, dt_r, z_r, frei_r};

    // ------------------------------------------------------------------ Tick: Stufe 0 und Vorrechnung
    always @(posedge clk) begin
        if (rst) begin
            tk0_r  <= 1'b0;
            tks_r  <= 1'b0;
            tka_r  <= 1'b0;
            abp_r  <= 1'b0;
            base_r <= 32'd0;
            gl_r   <= 1'b0;
            is48_r <= 1'b0;
        end else begin
            tk0_r <= tb_stb;
            if (tb_stb) begin
                tks_r <= rx_sym_start;
                tka_r <= ng_abbruch | abp_r;
                abp_r <= 1'b0;
            end else if (ng_abbruch) begin
                abp_r <= 1'b1;
            end
            if (tk0_r) begin                                // Werte der Zeitbasis stehen bis zum nächsten tb_stb
                base_r <= t_abs[31:0] - {25'd0, rx_smp};
                gl_r   <= ({rx_frame, rx_sf, rx_sym} == {cur_frame, cur_sf, cur_sym});
                is48_r <= (rx_sf == 3'd0) && (rx_sym == 6'd48);
            end
        end
    end

    // ------------------------------------------------------------------ Ablauf
    always @(posedge clk) begin
        if (rst) begin
            q_r            <= Q_IDLE;
            z_r            <= Z_RUHE;
            en_r           <= 1'b0;
            rl_r           <= 1'b0;
            rxen_r         <= 1'b0;
            role_r         <= 1'b0;
            tkp_r          <= 1'b0;
            tm_r           <= 48'd0;
            cv_r           <= 1'b0;
            e10_r          <= 1'b0;
            da_r           <= 1'b0;
            act_r          <= 1'b0;
            pa_r           <= 1'b0;
            pe_r           <= 1'b0;
            pn_r           <= 1'b0;
            aq_n_r         <= 32'd0;
            aq_e_r         <= 38'd0;
            bz_r           <= 32'd0;
            wf_r           <= 16'd0;
            d_r            <= 32'd0;
            ds_r           <= 8'd0;
            inf_r          <= 1'b0;
            inr_r          <= 1'b0;
            eup_r          <= 1'b0;
            edn_r          <= 1'b0;
            frei_r         <= 5'd0;
            dt_r           <= 8'd0;
            dta_r          <= 8'd0;
            let_r          <= 3'd0;
            sy_start       <= 1'b0;
            sy_start_n     <= 32'd0;
            sy_lim_en      <= 1'b0;
            sy_lim_n       <= 32'd0;
            sy_cfo_filt_en <= 1'b0;
            sy_stop        <= 1'b0;
            st_req         <= 1'b0;
            cur_base       <= 32'd0;
            cur_frame      <= 16'd0;
            cur_sf         <= 3'd0;
            cur_sym        <= 6'd0;
            epoch_stb      <= 1'b0;
            epoch_t        <= 48'd0;
            ra_stb         <= 1'b0;
            ra_n0          <= 32'd0;
            ra_frame       <= 16'd0;
            ra_timing      <= 16'd0;
            ra_cfo         <= 32'd0;
            synced         <= 1'b0;
            synced_once    <= 1'b0;
            ev_acq         <= 1'b0;
            ev_gain        <= 1'b0;
            ev_loss        <= 1'b0;
            sync_cfo       <= 32'd0;
            sync_t         <= 32'd0;
            sync_e         <= 38'd0;
            sync_cfo_roh   <= 32'd0;
            cnt_sy         <= 5'd0;
        end else begin
            // ---- Pulse
            sy_start  <= 1'b0;
            sy_stop   <= 1'b0;
            st_req    <= 1'b0;
            epoch_stb <= 1'b0;
            ra_stb    <= 1'b0;
            ev_acq    <= 1'b0;
            ev_gain   <= 1'b0;
            ev_loss   <= 1'b0;
            cnt_sy    <= {sy_ev_valid && sy_ev_reset, sy_ev_valid && (sy_ev_kind == 3'd1), 3'b000};    // (E2)
            // ---- Pegel einen Takt verzögert
            rxen_r <= rx_en;
            role_r <= role_ue;
            act_r  <= sy_active;
            da_r   <= (rb_t_wr != 32'd0);

            case (q_r)
            // ---------------------------------------------------------------- Verteiler
            Q_IDLE: begin
                if (tkp_r) begin                            // der Tick eines Abtastwerts geht vor
                    tkp_r <= 1'b0;
                    q_r   <= Q_T;
                end else if (!tk0_r) begin                  // kein Tick in der Vorrechnung: Stimuli in fester Folge
                    if (en_chg) begin
                        q_r <= Q_E;
                    end else if (pn_r) begin
                        pn_r <= 1'b0;
                        q_r  <= Q_N;
                    end else if (pa_r) begin
                        pa_r <= 1'b0;
                        q_r  <= Q_A0;
                    end else if (pe_r) begin
                        pe_r <= 1'b0;
                        q_r  <= Q_X;
                    end
                end
            end
            // ---------------------------------------------------------------- Tick eines Abtastwerts
            Q_T: begin
                tm_r  <= t_abs;
                e10_r <= 1'b0;
                q_r   <= Q_IDLE;
                if (tka_r) begin                            // (E1) Abbruch: kein Symbolereignis in diesem Takt
                    if (ue) begin
                        if (z_r != Z_RUHE)
                            q_r <= Q_L;                     // wie Verlust, Suche ab 63 der neuen Zählung
                        else if (ruhe_st)
                            q_r <= Q_F;
                    end else begin
                        if (z_r == Z_RASU)
                            sy_stop <= 1'b1;                // RA-Suche der BS beenden
                        cv_r <= 1'b0;
                        if (z_r != Z_RUHE)
                            z_r <= Z_LAEUFT;
                    end
                end else if (sym_ev) begin
                    cur_base  <= base_r;
                    cur_frame <= rx_frame;
                    cur_sf    <= rx_sf;
                    cur_sym   <= rx_sym;
                    cv_r      <= 1'b1;
                    st_req    <= 1'b1;
                    if (is48_r && (z_r[2:1] != 2'b00))      // Zustand 2, 3 (UE) bzw. 4, 5 (BS): Suchfenster beginnt
                        q_r <= Q_S1;
                end else if (ruhe_st) begin
                    q_r <= Q_F;
                end
            end
            // ---------------------------------------------------------------- Suchbeginn bei (sf 0, sym 48)
            Q_S1: begin
                sy_start_n <= r_sum;                        // UE b48, BS b48 + 63
                q_r        <= Q_S2;
            end
            Q_S2: begin
                sy_lim_n <= r_sum;                          // b48 + 1087
                q_r      <= Q_S3;
            end
            Q_S3: begin
                bz_r           <= r_sum;                    // UE b48 + 951, BS b48 + 339
                wf_r           <= cur_frame;
                sy_lim_en      <= 1'b1;
                sy_cfo_filt_en <= ue;
                sy_start       <= 1'b1;
                z_r            <= ue ? Z_NEUS : Z_RASU;
                q_r            <= Q_IDLE;
            end
            // ---------------------------------------------------------------- Akquisition
            Q_A0: begin
                d_r           <= aq_n_r - bz_r;
                epoch_t[31:0] <= r_sum;                     // s + 1
                q_r           <= Q_A1;
            end
            Q_A1: begin
                ds_r  <= d_sat;
                eup_r <= !epoch_t[31] &&  tm_r[31] &&  ep_lt;      // s + 1 liegt hinter dem Überlauf der unteren 32 bit
                edn_r <=  epoch_t[31] && !tm_r[31] && !ep_lt;      // s + 1 liegt vor dem Überlauf
                q_r   <= Q_A2;
            end
            Q_A2: begin
                inf_r <= in_fen;
                inr_r <= in_ra;
                q_r   <= Q_A3;
            end
            Q_A3: begin
                q_r <= Q_IDLE;
                if (a_an) begin                             // UE: Epochenbefehl
                    epoch_t[47:32] <= ep_hi;
                    epoch_stb      <= 1'b1;
                    synced         <= 1'b1;
                    synced_once    <= 1'b1;
                    frei_r         <= 5'd0;
                    z_r            <= Z_FOLGT;
                end
                if (a_an || a_ra) begin
                    sync_t   <= aq_n_r;
                    sync_e   <= aq_e_r;
                    sync_cfo <= sync_cfo_roh;
                    ev_acq   <= 1'b1;
                end
                if (a_fang) begin
                    ev_gain <= 1'b1;
                    e10_r   <= 1'b1;                        // (E10)
                end
                if (a_neus || a_ra) begin
                    if (a_gut) begin
                        dt_r  <= ds_r;
                        let_r <= 3'b001;
                    end else begin
                        dta_r     <= ds_r;
                        let_r     <= 3'b010;
                        cnt_sy[1] <= 1'b1;
                    end
                end
                if (a_neus && !inf_r)
                    q_r <= Q_V0;                            // verworfen: weiter wie verfehlt
                if (a_ra) begin
                    if (inr_r) begin
                        ra_stb    <= 1'b1;
                        ra_n0     <= epoch_t[31:0];
                        ra_frame  <= wf_r;
                        ra_timing <= d_r[15:0];
                        ra_cfo    <= sync_cfo_roh;
                    end
                    z_r <= Z_LAEUFT;
                end
            end
            // ---------------------------------------------------------------- verfehlt, Verlust, freie Suche
            Q_V0: begin
                frei_r    <= (frei_r == 5'd31) ? 5'd31 : (frei_r + 5'd1);
                cnt_sy[0] <= 1'b1;
                q_r       <= Q_V1;
            end
            Q_V1: begin
                if (frei_r > halt) begin
                    q_r <= Q_L;
                end else begin
                    z_r <= Z_FOLGT;
                    q_r <= Q_IDLE;
                end
            end
            Q_L: begin
                if (synced) begin                           // (E4) aus Zustand 1 weder ev_loss noch cnt_sy[2]
                    synced    <= 1'b0;
                    ev_loss   <= 1'b1;
                    cnt_sy[2] <= 1'b1;
                end
                cv_r <= 1'b0;                               // (E7)
                q_r  <= Q_F;
            end
            Q_F: begin
                sy_start_n     <= r_sum;                    // t + 63
                sy_lim_en      <= 1'b0;
                sy_cfo_filt_en <= 1'b0;
                sy_start       <= 1'b1;
                z_r            <= Z_SUCHE;
                q_r            <= Q_IDLE;
            end
            // ---------------------------------------------------------------- ng_sync_neu
            Q_N: begin
                q_r <= (ue && (z_r != Z_RUHE)) ? Q_L : Q_IDLE;
            end
            // ---------------------------------------------------------------- rx_en bzw. Rolle geändert
            Q_E: begin
                q_r <= Q_IDLE;
                if (en_chg) begin
                    if (en_r) begin                         // abgeschaltet: Ruhe
                        en_r <= 1'b0;
                        if (suche_l)
                            sy_stop <= 1'b1;                // (E5) nur wenn eine Suche läuft
                        synced <= 1'b0;
                        cv_r   <= 1'b0;
                        z_r    <= Z_RUHE;
                    end else begin                          // eingeschaltet
                        en_r <= 1'b1;
                        rl_r <= role_r;
                        if (!role_r)
                            z_r <= Z_LAEUFT;                // BS sofort
                        else if (da_r)
                            q_r <= Q_F;                     // UE, wenn ein Abtastwert geschrieben ist
                    end
                end
            end
            // ---------------------------------------------------------------- Suche ohne Akquisition beendet
            Q_X: begin
                q_r <= Q_IDLE;
                if (a_neus || a_ra)
                    let_r <= 3'b100;
                if (a_neus)
                    q_r <= Q_V0;                            // UE: weiter wie verfehlt
                if (a_ra)
                    z_r <= Z_LAEUFT;                        // BS: Fenster ohne Burst
            end
            endcase

            // ---- Eingänge festhalten (nach dem Ablauf: ein Puls geht nie verloren)
            if (tk0_r)
                tkp_r <= 1'b1;
            if (sy_acq) begin
                pa_r         <= 1'b1;
                aq_n_r       <= sy_acq_n;
                aq_e_r       <= sy_rssi_e;
                sync_cfo_roh <= sy_cfo;
            end
            if (act_r && !sy_active && !sy_acq)
                pe_r <= 1'b1;
            if (ng_sync_neu)
                pn_r <= 1'b1;
        end
    end

    wire unused_ok = &{1'b0, ng_sync[11]};          // ra_vorw geht an ng_rx_ctl (Naht §3.1)
endmodule

`default_nettype wire
