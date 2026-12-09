#!/usr/bin/env python3
"""rahmen_fest_rx.py – bitgenaues Sollmodell des Empfangs im Kern mit NG-Empfang (Stand M2, ng/fpga/einbau_m2.md):
sagt aus dem Abtaststrom am Kerneingang die Folge der RXQ-Pakete voraus, Wort für Wort vergleichbar mit dem Mitschnitt
eines Prüfstands (Zeilen PKT von ng/tb/m1, Kopfworte w[0 … 4] und Nutzbytes).

Bausteine (alle nur gelesen):
  NG-Datenschlitze   ng/sim/schlitz_fest.py (empfange: E0, R1–R8, K, D1, E1–E3) mit genau dem Vorwissen, das
                     ng_rx_ctl/ng_rx_chain anlegen, ng/sim/ldpc_fest.py (FEST, eine Sendung rv 0, höchstens 20
                     Durchläufe), CRC16 der MAC (fpga/model/hnap_fxp/crc.py, liquid), Paket 0xA6 wie ng_rxq_pack.v
  alter Empfang UE   ng/tb/m1/ue_modell.py (fpga/model/hnap_fxp mit symtab_ng1, compat = 0): Sync, DLCTRL, Sync-Info;
                     Pakete 0xA5 wie fpga/tb/ap27/ap27_gen.py (Kopf aus Kanal, Kontext und Akquisition)
  alter Empfang BS   fpga/model/hnap_fxp/rx_top.BsRx (RA-Teil unverändert, compat = 0 mit der k·68-Korrektur wie
                     fpga/tb/ap28/ap28_gen.py) mit der Ablaufsteuerung für symtab_ng1 (nur ULCTRL-Symbole Typ 8 laufen
                     durch Lader und Entzerrer, wie hnap_slotctl_bs mit der geladenen Tafel); Pakete 0xA5 wie ap28_gen

================================================================================================== Festlegungen
Schlitzwahl (ng_rx_ctl.v Kopf, einbau_m2.md §2.1–§2.3) – je Tafeleintrag Typ 11 (NG_REF) eines Symbols, das die alte
Ablaufsteuerung nachschlägt:
  UE  Zuweisung asg = 2-bit-Code des Slots aus dem letzten DLCTRL (hnap_descr_crc f_dl mit userid_eff: Nibble 1 ->
      Broadcast 2 mit Vorrang, Nibble = userid_eff -> 1, bei CRC-Fehler alle Nibbles 0); userid_eff = UE_ID[3:0], wenn
      UE_ID.associated, sonst 1 (ng_core.v ue_userid_eff), ausgewertet zur Zeit des DLCTRL-Ergebnisses.
      asg 1: Pakettyp 0, userid = userid_eff, Stufe UE_ID[11:8]; asg 2: Typ 1, userid 1, Stufe NG_CFG[3:0];
      Stufe 15 oder asg 0: kein Schlitz.  n0 = n − 67 + N0_KORR_UE (n = Fensterende des alten Laders für das
      NG_REF-Symbol). Startwert des Frequenzworts = Δθ des alten Kontexts 0 nach dem vorher verarbeiteten Symbol
      (SYNC_CFO; NG-Symbole sind Nicht-Piloten und ändern ihn nicht). Rahmen = Zähler der Unterrahmenwechsel 7 -> 0
      seit dem Start (hnap_slotctl frame_r), Unterrahmen/Slot aus der Ablaufsteuerung bzw. Tafel.
  BS  Nutzer = UL-Nibble des Slots aus der Zuweisung des Unterrahmens K (ASSIGN der Parität K mod 2, mit COMMIT
      gelatcht für TX-Unterrahmen K; ohne COMMIT 0); empfangen, wenn Nutzer ≠ 0, ctx_valid[Nutzer], USERTAB.valid und
      ul_stufe ≠ 15 (USERTAB am Schlitzbeginn gelesen, Abweichung 3 von einbau_m2.md). Typ 4, userid = Nutzer.
      n0 = b + N0_KORR_BS mit b = Beginn des BS-RX-Symbols = rx0 + 68·(64·K + q); rx0 = t_abs, an dem die RX-Zähler
      der BS (Rahmen 0, Unterrahmen 0, Symbol 0, Abtastwert 0) stehen. Startwert des Frequenzworts 0. Kein Schlitz im
      RA-Fenster (UL-SF0 hat dort ohnehin keinen).
  Beide: Anfangsschlitz ohne Mittelung (ktx_n = 0, job_mitteln = 0), sh_max 2, gerade 1, komplex 1 (ng_rx_chain.v,
      Abschnitt NG). Jeder angenommene Schlitz liefert genau ein Paket, auch bei CRC-Fehler. Überlast (beide Bänke voll
      -> mess_fehl[1], kein Paket) kommt mit maxit 20 bei >= 128 Takten je Abtastwert nicht vor (einbau_m2.md §2.4:
      Belegung <= 105 724 Takte, Abstand zweier Übernahmen >= 126 740) und wird nicht nachgebildet; ebenso wenig
      mess_fehl[0] (Fenster beim Laden nicht mehr im Ringpuffer) – beides setzt einen zu späten Auftrag voraus.
Paket 0xA6 (ng_rxq_pack.v Kopf):
  W0 {0xA6, type[23:20], userid[19:16], stufe[15:12], len[11:0]}   len = k/8 der Stufe (26 … 433)
  W1 {frame[31:16], sf[15:13], slot[12:11], rv[10:9] = 0, crc_ok[8], parity[7] = sf[0], syn_ok[6], 0[5], its[4:0]}
  W2 Frequenzwort des Schlitzes (Δθ aus dem Referenzsymbol, schlitz_fest "dtheta", u32)
  W3 {tau8 vorzeichenrichtig auf 16 bit, E[37:22]}   E = Σ(I² + Q²) der 64 Rohwerte des zuletzt geladenen Fensters
     (Datensymbol 13: t = n0 + 68·13 + 2 … + 65)
  W4 {PG >> sh, PU >> sh} je 16 bit, sh = max(0, bl(PG ODER PU) − 16)
  W5 … ceil(len/4) Worte, Byte i in [8·(i mod 4) + 7 : 8·(i mod 4)], unbenutzte Bytes 0
  crc_ok = CRC16 (liquid) der ersten len − 2 Bytes = {Byte len − 2, Byte len − 1}
Paket 0xA5 (alt): W0 {0xA5, type, userid, mcs = 0, crc_ok, len}, W1 {frame, sf, slot, kind 0, parity, flags 0},
  W2 Δθ des Kontexts nach dem letzten Kanalsymbol, W3 UE: {rx_offset, E0[37:22] der Akquisition}, BS-RA:
  {rach_timing, E0[37:22]}, ULCTRL: 0; Nutzbytes = Klartext samt CRC8.

================================================================================================== Schnittstellen
  Zeitachse: t_abs = Index im Empfangsstrom des Kerns (je tb_stb ein Wert, Index 0 = t_abs 0, wie <lauf>.ue_rx.bin und
  .bs_rx.bin von ng/tb/m1: {u32 t_abs, s16 I, s16 Q}). Registerwerte sind Verläufe über t_abs.
  ue_empfang(i, q, regs, cps=128)  -> dict    Endgerät
      regs: ue_id = Verlauf oder int (UE_ID: [3:0] userid, [4] associated, [11:8] stufe_dl; Vorgabe 0x200),
            ng_cfg = Verlauf oder int (NG_CFG, [3:0] bc_stufe; Vorgabe 0x302), n0_korr = N0_KORR_UE (Vorgabe 0),
            zwang = None | Stufe: jeden NG_REF als Broadcast-Schlitz dieser Stufe empfangen (nur Beleg, nicht RTL)
  bs_empfang(i, q, regs, cps=128)  -> dict    Basisstation
      regs: rx0 = t_abs, an dem die RX-Zähler der BS auf (Rahmen 0, Unterrahmen 0, Symbol 0, Abtastwert 0) stehen
            = t_abs der TX-Position 0 + 34·68 + RX_OFFSET_SMP (fpga_ng/docs/ARCHITEKTUR.md:482; ng/tb/m1: 2312 + 17);
            BS-Symbol (K, q) beginnt bei b = rx0 + 68·(64·K + q), Rahmen K div 8, Unterrahmen K mod 8;
            zuw = {K: [10 Nibbles dl0-3, ul0-3, uc0-1]} = mit COMMIT für TX-Unterrahmen K gelatchte Zuweisung (fehlt K
            oder kein COMMIT: 0); usertab = {Nutzer: Verlauf oder int} (Wort: [0] valid, [4:1] ul_stufe);
            ctx_cmd = [(t, Wort CTX_CMD)] ([3:0] userid, [5:4] 1 binden, 2 löschen, 3 Suchkontext verwerfen; binden
            wirkt nur nach Freigabe durch ein gemeldetes RA-Symbol mit rach_timing >= 0); n0_korr = N0_KORR_BS
  cps: Takte je Abtastwert, nur für die geschätzte Paketzeit.
  Ergebnis beider: pakete = Liste dict(magic 0xA5|0xA6, worte [W0 …], zeit, quelle, …) nach zeit sortiert (zeit =
      geschätzte Abtastnummer, zu der das Paket in die RXQ kommt); ng = nur 0xA6 in Schlitzreihenfolge (= Reihenfolge,
      in der ng_rxq_pack sie liefert, exakt); alt = nur 0xA5 in Kanalreihenfolge (exakt); schlitze = je nachgeschlagenem
      NG_REF dict(frame, sf, slot, n0, dth0, empfang, unsicher [, typ, userid, stufe, vollst, bytes, its, merker,
      crc_ok, tau8, dtheta, pg, pu, e_hi]; BS zusätzlich K, user, plan_abw). Die Mischung beider Erzeuger in der RXQ
      (Arbiter alt > NG > TRACE, paketweise) hängt vom Takt ab und ist nur geschätzt: je Magic vergleichen.
      unsicher = ein Registerwert ändert sich so dicht an der Entscheidung, dass eine Verschiebung des
      Entscheidungszeitpunkts das Ergebnis ändern würde (Schlitzauftrag: ±2 Abtastwerte um den gemessenen Zeitpunkt,
      UE n0 + 3 090 Takte, BS b; DLCTRL-Auswertung am UE: ±1 Symbol); vollst = False: Schlitz endet hinter dem Strom.
  zeile(p) -> Text "W0 W1 W2 W3 W4 Bytes" wie PKT der Mitschrift von ng/tb/m1 (bei 0xA5 W4 = 00000000)
  Verlauf(anfang, [(t, wert), …])   Registerwert über t_abs; Wert zur Zeit t = letzter Eintrag mit t_i <= t
  ng_schlitze(i, q, [dict(n0, stufe, dth0)]) -> ergänzt bytes, its, merker, crc_ok, tau8, dtheta, pg, pu, e_hi
  ng_paket(…), a5_paket(…)          Wortbau der Pakete
  Läufe von ng/tb/m1: lies_log(pfad), m1_register(M, cps) -> (regs_ue, regs_bs, info) aus den Schreibzugriffen W der
      Mitschrift (Takt -> t_abs über die Sendezähler der BS), m1_pkt(M, inst) -> PKT-Zeilen als Text wie zeile()
  python3 rahmen_fest_rx.py --selbsttest      Prüfungen ohne Prüfstandsdateien; letzte Zeile RAHMEN_FEST_RX PASS|FAIL
  python3 rahmen_fest_rx.py --beleg [DIR [LÄUFE]]  Belege an den Läufen von ng/tb/m1 (Ströme <DIR>/<name>.*.bin, .log;
                                               Vorgabe ng/tb/m1/build/lauf_rx); ohne LÄUFE schreibt es
                                               ng/sim/ergebnis/rahmen_fest_rx.txt
  python3 rahmen_fest_rx.py --beleg-m2 [DIR [LÄUFE]]  Belege an den vorhandenen Strömen von ng/tb/m2 (sw_en = 0): jedes
                                               Paket 0xA5/0xA6 beider Seiten gegen die RTL-Mitschrift PKT (nur lesen,
                                               schreibt nichts); Vorgabe ng/tb/m2/build/lauf, alle Läufe mit Strömen
  python3 rahmen_fest_rx.py --selbsttest --nur-m2   nur die 12 Prüfungen des Stands M2

================================================================================================== Stand C1 (sw_en = 1)
Arbeitspaket C1.3 (ng/fpga/einbau_plan_c.md §2.1 Nr. 5–10, §3; Naht ng/fpga/c1_naht.md §4–§7). Ob ein Lauf mit
NG_CFG.sw_en = 1 läuft, sagt regs["sw_en"] (sonst Bit 4 des letzten NG_CFG-Werts); bei 0 rechnen ue_empfang und
bs_empfang Wort für Wort wie der Stand M2 (die Funktionen sind unverändert; Belege: --beleg-m2, ergebnis/rahmen_fest_rx.txt
Abschnitt C1.3). C1 = True kennzeichnet das Modell mit diesem Teil (ng/tb/c1/run_c1.py fragt danach).
Endgerät ue_empfang(i, q, regs, cps) mit sw_en = 1 (= ue_empfang_c1):
  regs: ng_ue_id = Verlauf/int (NG_UE_ID: [15:0] ek, [16] associated, [17] bc; Vorgabe 0); ng_ktx = [(t_abs, Δθ)] und
        ng_ktx_st = [(t_abs, Wort)] (Schreibzugriffe NG_KTX / NG_KTX_ST, [8] = clr); u2_akt = Verlauf/int des Pegels
        ue_u2_akt (c1_naht.md §3; 1 → Klasse KU, maske 011, sonst K0, maske 111), maske = {(Rahmen, sf): maske}
        (überschreibt die Klasse, z. B. KT = 4 – das PL kann KT in C1 nicht, Naht §4); n0_korr; verlust =
        {(Rahmen, sf, Schlitz | "sw"): Ursache 1 … 4} (eingespeiste Verluste: Fenster, Stau, Auftrag verfallen, Dekoder);
        ng_cfg, ta und alles andere ohne Wirkung.
  Ablauf: alter Empfang mit symtab_ng2 (UeAltC1: DL 0, 1, 3 ohne Piloten, kein DLCTRL, Sync-Info wie bisher → 0xA5).
  Je nachgeschlagenem Typ-11-Eintrag in Symbolfolge, nacheinander mit EINEM Kontextregister (Naht §6.1):
    Art 1 (SREF, DL 2): Auftrag Form 1 (schlitz_fest.empfange_steuer, n0 = Fensterende − 67 + n0_korr, maske der
      Klasse) → Softwerte → ng_sw_rx (steuer_fest.empfang mit ek/associated/bc zum Ende des Auftrags) → Paket Typ 10
      und Schlitzsätze (steuer_saetze) dieses Unterrahmens.
    Art 0 (NG_REF D0 … D3): Satz des Schlitzes aus dem Steuerbereich DESSELBEN Unterrahmens (Vergleich nur über sf wie
      sw_sf im PL); kein Satz → kein Auftrag; sonst Auftrag Form 0 mit Stufe/rv aus dem Wort (D0 wartet auf das Ende
      des Steuerbereichs), LDPC mit rv (erste Sendung, job_neu = 1), Paket 0xA7 Typ 0 (Kennungsart 0) bzw. 1.
    Kontext ein: n ≥ 1 → (n, Δθ, cf) des Registers; n = 0 → Startwert SYNC_CFO (Δθ des alten Kontexts nach dem
      Vorsymbol), cf = 0; e, hg, nn = 0, mitteln = 0, sh_max = 2. Kontext aus (kout) schreibt das Register, außer die
      Software hat seit der Annahme des Auftrags NG_KTX/NG_KTX_ST geschrieben; ev_sync_gain (erste Akquisition oder
      eine nach mehr als SYNC_LUECKE Abtastwerten ohne Symbol, also nach Verlust) setzt n = 0. Gestörter Auftrag
      (Fenster, Stau): kout n = 0 mit Δθ des Auftrags (Kopf ng_rx_slot.v).
    Zeitpunkte (geschätzt, nur für Reihenfolge und „unsicher“): Annahme = Fensterende − 67 + 3 090 Takte (wie M2), D0
      nicht vor sw_fertig; kout und sw_fertig aus den Takten T_REF, T_SE, T_E1, T_DEMAP, T_KAND (Konstanten unten).
      D0 verliert sein Referenzfenster (Ursache 1), wenn es später als n0 + 66 + 190 angenommen würde (im Raster 128
      liegt es rund 77 Abtastwerte nach n0, also weit davor).
  Ergebnis: dict wie ue_empfang (pakete, alt, schlitze, akq, sym, rahmen; ng = [] – es gibt keine 0xA6), dazu
    c        alle Pakete 0xA7 in der Folge der RXQ: Typ 10 und Datenpakete je für sich exakt geordnet (ng_sw_rx bzw. ein
             Decoder), gemischt nach geschätzter Zeit; p["reihe_unsicher"] = ein Paket des anderen Erzeugers liegt
             innerhalb von 6 400 Takten (nur bei vielen LDPC-Durchläufen von D3 vor dem Steuerbereich des Folge-
             Unterrahmens möglich) – dann je Erzeuger vergleichen:
    c_sw     Pakete Typ 10 (je ausgewertetem Steuerbereich genau eines), c_daten Datenpakete (auch verlorene, len 0)
    steuer   je Steuerbereich dict(frame, sf, n0, maske, vorw, ktx_n/ktx_dtheta (ein), ktx_aus_n/_dtheta, ek, associated,
             bc, treffer [(Kandidat, Kennungsart, block)], satz, ue_dlctrl, verloren, unsicher, soft (240), E)
    schlitze je Datenschlitz-Ereignis dict(… empfang, art, stufe, rv, prozess, kennung, ktx_n, ktx_dtheta, bytes, …)
    sync_gewinn, ktx (Register am Ende)
Basisstation bs_empfang(i, q, regs, cps) mit sw_en = 1 (= bs_empfang_c1):
  regs: rx0, n0_korr, ctx_cmd, zuw (alter RA-/ULCTRL-Weg wie bisher), rx_desc = {K: [vier 16-bit-Einträge]} (RX_DESC
        der Parität K mod 2, mit COMMIT für den TX-Unterrahmen K gelatcht; fehlt K: 0xF000 = kein Empfang), verlust.
  Schlitz s im RX-Unterrahmen K: Eintrag d = rx_desc[K][s]; Stufe d[15:12] (15: kein Auftrag), Nutzer d[5:0];
  Kontext n = 0, Startwert 0 (wie M2); Paket 0xA7 Typ 4, W0.userid = Nutzer[3:0], W5 = {Nutzer, prozess 0, neu 1,
  sendungen 0, platz 0, verloren}. Ergebnis wie bs_empfang, dazu c (Pakete 0xA7 in Schlitzfolge, exakt).
Pakete 0xA7 (ng_regs.yaml rxq_c, c1_naht.md §7.5/§7.6): a7_paket, sw_paket, w5_wort; zeile() gibt bei 0xA7 alle sechs
  Kopfworte aus.
FESTLEGUNGEN dieses Modells (Plan und Naht lassen sie offen; gemeldet in der Übergabe C1.3):
  (F1) Typ 10: 8 Byte je Treffer = steuer_fest.treffer_bytes (= Naht §7.6), Treffer in Kandidatenfolge 0 … 4, nur
       angenommene (Doppeltreffer mit gleichem block[35:0] fallen weg); W1.durchlaeufe = Zahl der für die maske
       lesbaren Kandidaten (5/3/1), bei Verlust 0; W3.rssi_e_hi = Energie E[37:22] des ZULETZT geladenen Fensters
       (das höchste gehörte SE: SE2 bei K0/KT, SE1 bei KU – wie Form 0, Kopf von ng_rx_chain.v), W2 = Δθ des
       Auftrags, W3.tau und W4 aus der SREF; W5 = {ek zum Ende des Auftrags, 0, verloren, 0, maske}.
  (F2) Schlitzsatz: ein Treffer teilt Schlitz k zu, wenn R = 0, Maskenbit k und Stufe ≠ 15; der erste solche Treffer
       in Kandidatenfolge gilt (Stufe 15 sperrt den Schlitz also nicht für ein späteres Wort).
  (F3) Datenpaket UE: W5 = {getroffene Kennung, Prozess (Wort + Maskenbits darunter, mod 8), neu 1, 0, 0, verloren,
       0, maske 0}; W1.rv = rv des Worts ((0, 2, 3, 1)[Index]), W0.userid = 0. Verlorener Schlitz: len 0,
       crc_ok = syn_ok = durchlaeufe = 0, parity = sf[0], W2 … W4 = 0.
  (F4) RX_DESC.rv an der BS: ENTSCHIEDEN am 2026-11-28 (Zusammenbau C1) nach c1_naht.md §6.2 – die BS nimmt rv aus
       RX_DESC[11:10] schon in C1 (Decoder rv, W1.rv = rv; so ist ng_rx_ctl gebaut); die Software schreibt in C1 immer
       rv = 0. Schalter RV_BS_C1 = True (False = die frühere Lesart nach Plan §3 „rv, neu, platz wirken ab C2“: Decoder
       rv 0, W1.rv = 0). Am UE wirkt rv des Worts (Plan §2.1 Nr. 9).
  (F5) Ein AL2- oder AL3-Wort trifft immer auch Kandidat 0 (SE0 allein trägt Ring[0 … 79], also eine vollständige
       AL1-Sendung); ohne Störung meldet Typ 10 es deshalb unter Kandidat 0. Die Software darf aus dem gemeldeten
       Kandidaten nicht auf die Bündelung schließen.

================================================================================================== Stand C2 (harq_en, ton_en)
Arbeitspaket C2.6 (ng/fpga/einbau_plan_c.md §5.2; C2-Naht ng/fpga/c2_naht.md §4, §5, §7, §11). C2 = True kennzeichnet
das Modell mit diesem Teil. Schalter des Laufs: regs["harq_en"], regs["ton_en"] (sonst Bit 5 bzw. 6 des letzten
NG_CFG-Werts); beide wirken nur mit sw_en = 1. Mit harq_en = ton_en = 0 rechnen ue_empfang und bs_empfang Wort für Wort
wie der Stand C1, mit sw_en = 0 wie der Stand M2 (geprüft gegen die Kopie des Modells C1: Selbsttest-Ströme und die
vorhandenen Ströme von ng/tb/m2, Bericht C2.6). Die Töne rechnet ng/sim/ton_fest.py (empfange_ton, Rauschbezug; erst
beim ersten Tonsymbol geladen), die Kombination je Pufferplatz ng/sim/ldpc_fest.py (Zustand).
(F) kennzeichnet unten eine Festlegung dieses Modells, wo die C2-Naht eine Einzelheit offen lässt (gemeldet in der
Übergabe C2.6); weicht das RTL dort ab, ist die Stelle zuerst mit der Naht zu klären.
Endgerät, zusätzliche regs:
  t2_akt     Verlauf/int des Pegels ue_t2_akt über t_abs (C2-Naht §3.1; vom Prüfstand abgegriffen wie u2_akt).
             Klasse: maske = {¬ue_u2_akt, ¬ue_t2_akt, ¬ue_t2_akt} – K0 111, KU 011, KT 100, KTU 000 (regs["maske"]
             überschreibt wie bisher, jetzt auch mit 0).
  ue_ton     Verlauf/int des Registers UE_TON ([5:4] qart). Fehlt t2_akt und gilt ton_en, leitet das Modell den Pegel
             selbst ab (kt_modell: PTT-Anforderung für T2 des Vorgänger-Unterrahmens aus den eigenen Schlitzsätzen
             – D0 … D2 mit der EK aus DL K, D3 aus DL K − 1 – und der Quittungsart an den Punkten P von T1 und T2);
             dazu tx_frei = Verlauf/int „tx_enable und Sendezeitbasis freigegeben“ (Vorgabe 1), ptt_lead (Vorgabe 68).
             Mit ue_ton steht je Steuerbereich t2_modell im Ergebnis, auch wenn t2_akt den Pegel liefert (Gegenprobe
             des Abgriffs); t2_unsicher = UE_TON oder tx_frei ändern sich dicht am Punkt P. (F) Die Punkte P liegen im
             Empfangsstrom bei n0(SREF) − 2·68 − (68 + ptt_lead + 1) − Vorlauf bzw. 16 Symbole davor; der Vorlauf des
             Senders (bis 113 Abtastwerte) geht nur in t2_unsicher ein.
  ng_harq    [(t_abs, Wort)] Schreibzugriffe NG_HARQ ([31] = clr → Puls ng_harq_clr) oder [t_abs];  ng_rst = [t_abs]
             Rücksetzen des NG-Empfangs (Vorgabe: keines) – nachgebildet ist nur die Wirkung auf die Wiederholung
             (Merker, Sendungszähler, alle Pufferplätze leer) und an der BS auf den Rauschring, nicht der übrige
             Neustart (Kontextregister, laufende Aufträge).
  Klasse KTU (maske 000): kein Form-1-Auftrag, das Kontextregister bleibt unberührt; Paket Typ 10 mit len 0,
      W1.durchlaeufe 0, W2–W4 = 0, W5 = {ek, 9'd0, verloren 5, 1'b0, maske 000} (ek zur Zeit des Ereignisses); alle
      Schlitzsätze art 0. (F) Ein eingespeister Verlust 5 (regs["verlust"]) wirkt nicht – „nicht hörbar“ folgt allein
      aus der Klasse.
  harq_en = 1 (C2-Naht §5.2, §5.3): der Schlitzsatz trägt platz = Prozess und neu = NDI-Bit des zuteilenden Treffers
      (Nutzbit n[4 + k] des Formats Z = block[20 + k]; die Naht schreibt „block[4 + k]“ und meint das Nutzwort).
      Je DL-Prozess p drei Merker b (bekannt), n (NDI), g (gilt); je Pufferplatz ein Sendungszähler s (sättigt bei 3).
      Entscheidung (J_ENT, zur Annahmezeit des Schlitzauftrags) für art 1: Wechsel = ¬b[p] ∨ n[p] ≠ NDI → n[p] ← NDI,
      b[p] ← 1, g[p] ← 0; art 2 (Rundsendung, Anmeldeantwort): Platz aus dem Satz, kein Zugriff auf b, n.
      Dekodierauftrag (in Schlitzfolge, ein Decoder): dj_neu = (art 2) ? 1 : ¬g[p]; mit der Annahme W5.sendungen =
      dj_neu ? 0 : s[Platz], danach s ← dj_neu ? 1 : min(s + 1, 3), g[p] ← 1 (art 1) bzw. 0 (art 2), bei dj_neu = 0
      ein Puls cnt_komb. Puffer je Platz = ldpc_fest.Zustand; eine Sendung mit dj_neu = 0 auf einem unbenutzten Platz
      oder nach einem Stufenwechsel beginnt im Decoder leer (ng_ldpc_dec.v:23-24), W5.neu bleibt dabei 0.
      W5 = {kennung, prozess, neu = dj_neu, sendungen, platz = dj_platz, verloren, 0, 0}, W1.rv = rv des Worts.
      Verlustpaket (len 0, Ursache 1–3): neu und sendungen, wie der Auftrag sie gehabt hätte, gelesen nach der
      Entscheidung des Schlitzes (F); die Merker g, s bleiben. Ursache 4 (Dekoder lehnt ab): der Auftrag war
      angenommen (s, cnt_komb wie oben), der Pufferplatz bleibt unverändert (ng_ldpc_dec.v:25-26); am UE wird g[p]
      danach wieder 0 (art 1) – C2-Naht §5.3, Entscheidung E3 zugunsten des RTL (ng_rx_ctl.v), nachgezogen in C2.14
      (_Harq.abgelehnt; vorher blieb g = 1). Mit LDPC_H = 8 und Stufe ≠ 15 kommt die Ablehnung nicht vor.
      NG_HARQ.clr löscht b und g, ng_rst alles. Die Ereignisse laufen in der Folge der geschätzten Zeiten
      (Entscheidung = Annahme des Schlitzauftrags, Dekodierauftrag = Softwerte fertig bzw. Decoder frei); liegt ein
      clr oder eine Entscheidung desselben Platzes dicht an einem Dekodierauftrag, ist der Schlitz „unsicher“.
  Ergebnis zusätzlich: harq = dict(ndi, bekannt, gilt, st = NG_HARQ[23:0]) am Ende, cnt_komb, q_ok = [(zeit, Rahmen,
      sf, Schlitz)] der Pakete Typ 0 mit crc_ok (Quelle von q_ok_stb für rahmen_fest); je Schlitz neu_dj, platz_dj,
      sendungen, wechsel, frisch (Decoder begann den Platz leer), harq_st (NG_HARQ nach dem Auftrag).
Basisstation, zusätzliche regs:
  ng_ton     Verlauf/int von NG_TON ([7:0] c16, [15:8] xn, [23:16] xm; Vorgabe = Rücksetzwert 0x003C2480);
  tafel      "ng3": Tafel symtab_ng3 auch ohne ton_en (Typ 13 dann wie LEER);  ng_rst = [t_abs] wie am UE;
  verlust    zusätzlich {(Rahmen, sf, "t1" | "t2"): 1} für ein Tonsymbol, dessen Fenster nicht mehr im Ringpuffer stand.
  harq_en = 1: rv, neu, platz des Dekodierauftrags = RX_DESC[11:10], [9], [8:6]; Sendungszähler und Puffer je Platz
      wie am UE, keine Merker; W5 = {Nutzer, prozess 0, neu, sendungen, platz, verloren}. Verlustpaket wie am UE.
  ton_en = 1 (C2-Naht §4, §7.7): Tafel symtab_ng3; je Tonsymbol (Typ 13, slot 0 = T1 in UL 14, 1 = T2 in UL 30) jedes
      Unterrahmens genau ein Paket Typ 8: Fenster b + 2 … b + 65 (b = rx0 + 68·(64·K + q) + n0_korr), ohne Mischung,
      ton_fest.empfange_ton mit NG_TON zur Zeit b und dem Schnappschuss des Rauschrings. Der Ring bekommt die
      Messwerte (PU, PG, e_ref) der Referenz jedes UL-Schlitzauftrags ohne Fensterfehler oder Rückstau (auch wenn der
      Decoder ihn ablehnt) nach der Annahmeregel ton_fest E-T4; Reihenfolge nach der geschätzten Zeit (Referenz:
      n0 + 66 + T_REF, Tonsymbol: Fensterende + Lader/FFT) – im Rahmen liegt keine Referenz näher als ein Symbol an
      einem Tonfenster. Leerer Ring (noch keine Referenz angenommen): Paket mit 52 Nullbytes. Das erste Tonsymbol ist
      T2 des UL-Unterrahmens −1 (Rahmen 0xFFFF, sf 7; gleichzeitig mit DL 0/0), wenn sein Fenster im Strom liegt
      (rx0 ≥ 34·68; ergänzt in C2.15 nach dem ersten Vergleich mit dem Kern – vorher begann die Folge mit T1 von UL 0).
      W0 = {0xA7, Typ 8, 0, 0, len 52}, W1 = {frame, sf, slot = Tonsymbol, 0, crc_ok = (Töne ≥ 1), sf[0], 0,
      durchlaeufe = Zahl der erkannten Töne}, W2 = 0, W3 = E[37:22] des Tonfensters, W4 = 0, W5 = {0, verloren};
      Nutzbytes nach ton_fest E-T10 (6 Byte Maske, 44 Pegel, Rauschbezug). verloren = 1: len 0 und (F) W3 = 0 wie bei
      den anderen Verlustpaketen. Der alte Empfang sieht mit symtab_ng3 in UL 30 kein ULCTRL mehr (nur noch UL 32).
  Ergebnis zusätzlich: c_ton (Pakete Typ 8 in Symbolfolge, exakt), c_daten (Datenpakete in Schlitzfolge, exakt), c =
      beide nach geschätzter Zeit gemischt (p["reihe_unsicher"] wie am UE; je Erzeuger vergleichen), toene = je
      Tonsymbol dict(K, frame, sf, symbol, b, ende, ng_ton, gueltig, n_ref, erkannt [Töne], pegel [44], RB, e_t,
      nutz [52], verloren, unsicher (NG_TON ändert sich dicht am Ereignis)), cnt_ton, cnt_komb, ring = dict(m, F, n) am
      Ende; je Schlitz ref_angenommen (Referenz ging in den Ring; fehlt bei Schlitzen ohne Messwerte).
ton_paket(frame, sf, symbol, nutz | None, e_hi, verloren) → Worte des Pakets Typ 8;  kt_modell(…) → ue_t2_akt aus den
Schlitzsätzen;  SYMTAB3, tafel_ul3;  steuer_saetze(E, sf, b, harq_en) mit den Feldern platz, neu.
  python3 rahmen_fest_rx.py --mutanten [VON [BIS]]   Empfindlichkeit des Selbsttests C2 (Liste MUTANTEN am Dateiende,
                                                      rund 4 s je Mutant); letzte Zeile RAHMEN_FEST_RX_MUTANTEN PASS|FAIL

================================================================================================== Stand C3 (T3, Systemblock, Anfrage, ng_slotctl)
Arbeitspaket C3.4 (ng/fpga/einbau_plan_c.md §5.3; C3-Naht ng/fpga/c3_naht.md §2, §3, §4, §6, §8, §10, §15, §16; Berichte
ng/stand/c3_teil1_berichte/c3.2-sync-modell.md, c3.3-formen.md, c3.7-slotctl.md). C3 = True kennzeichnet das Modell mit
diesem Teil. Ohne die Schalter dieses Abschnitts rechnen ue_empfang und bs_empfang Wort für Wort wie der Stand C2 (kein
Zweig dieses Abschnitts wird betreten; Selbsttest: die 33 Zeilen des Stands C2 bytegleich, Bericht C3.4).
(F) kennzeichnet eine Festlegung dieses Modells, wo Naht und Berichte eine Einzelheit offen lassen.
Schalter des Laufs (alle nur mit sw_en = 1 – mit tafel = "ng4" gilt sw_en immer als 1, der Kern legt ihn ab Stufe 2 fest;
_stufe_c3(regs) liefert 0, 1 oder 2 und steht ab 1 als stufe_c3 im Ergebnis; Widersprüche brechen mit Meldung ab):
  kode = "T3"     (gleichwertig c3 = 1 oder stufe_c3 = 1) STUFE 1 „T3“ (c3_naht.md §8.1) – der eigene Schalter für
                  C3.16: die Steuerworte des UE im Kode T3 (steuer_fest.empfang(…, kode = "T3"): Ringsumme über 108
                  Plätze, Softbit {z, m}, Dekoder ng_tbv nach tbv_fest); ALLES andere wie Stand C2 – Tafel symtab_ng3
                  (bzw. ng2), alter Empfang mit Sync-Info, alte Anmeldung (RA-Burst mit RA_REQ, Paket 0xA5 Typ 6), Töne
                  mit Tafel 3 und Ringregel 1. An der BS ändert Stufe 1 nichts. kode = "T2" (Vorgabe) = Stand C2.
  tafel = "ng4"   (dazu passend stufe_c3 = 2 oder 3, ra_alt = 0) STUFE 2 „Umschaltung“ und STUFE 3 „Abbau“ (c3_naht.md
                  §8.2, §8.3; für das Modell gleich): Tafel symtab_ng4, Kode T3, Symbolraster und Synchronisation von
                  ng_slotctl, Systemblock (UE), Anfrage (BS), kein alter Empfang (alt = [], keine Pakete 0xA5), Töne
                  mit Tafel 4 und Ringregel 2 (C3.25).
  tontafel = 3 | 4, ring_regel = 1 | 2   Tonerkennung der BS (ton_fest.empfange_ton(…, tafel), Rauschbezug(…, regel));
                  Vorgabe 4 und 2 mit tafel = "ng4", sonst 3 und 1.
  ra_alt, srton, c3   werden angenommen (Vorschlag ng/tb/c3/run_c3.py regs_c3); ra_alt muss zur Tafel passen.
Stufe 2, Symbolraster und Synchronisation beider Rollen (_c3_raster): ng_slotctl ist ng/sim/sync_ablauf.py (Ablauf mit
  der Empfangszeitlinie von hnap_timebase, importiert, nicht nachgebaut); hnap_sync ist das Festkommamodell
  fpga/model/hnap_fxp/sync.py am Ringpuffer von rx_frontend (nur gelesen). Jeder Auftrag sy_start des Ablaufs startet
  den Detektor: erste SEEK-Auswertung beim Index sy_start_n, Auswertungen nur bis sy_lim_n (hnap_sync.v Kopf). Die
  Akquisition s meldet das Modell dem Ablauf im Abtastwert s + V, das Ende einer begrenzten Suche V Abtastwerte nach
  ihrer letzten Auswertung (V = regs["sync_verzug"], Vorgabe ⌈1 707 Takte / cps⌉ = 14 im Raster 128, 5 im Raster
  390/391; Naht §11 Y5). Die Ereignisse sym des Ablaufs (cur_base, cur_frame, cur_sf, cur_sym) sind die Symbolereignisse
  des Empfangs: Schlitzlage n0 = cur_base + n0_korr in beiden Rollen, Rahmen und sf = cur_frame, cur_sf, Ereigniszeit =
  Symbolbeginn (statt 3 090 Takte danach). Am UE gibt es Ereignisse nur, solange es synchron ist; im Freilauf und nach
  einer verworfenen Akquisition läuft das Raster mit der alten Epoche weiter, nach einem Verlust ruht es bis zum
  nächsten Fang (dessen ev_gain löscht den Empfangskontext, wie bisher der Sync-Gewinn).
  regs dazu: ng_sync = Zahl | Verlauf | [(t_abs, Wort)] (NG_SYNC 0x154: [4:0] halt, [13:8] fenster, [16] ra_vorw; ein
      Schreibzugriff mit [31] = 1 ist der Puls ng_sync_neu; Vorgabe 0x0001_0410); sync_thr = Registerwert SYNC_THR
      (Vorgabe 0x5C297D71; Schwellen wie ng_core: ⌊√(Kode·2^26)⌋, die Rücksetzcodes geben die Konstanten des Modells);
      sync_stim = [(op, t, (Felder …))] – Stimuli im Format von sync_ablauf.lies_stimulus (akq, ende, det, s1fehl, neu,
      reg, ktx): dann läuft KEIN eigener Detektor, das Modell spielt die Mitschrift der Pulse von hnap_sync nach
      (für Läufe an der Sync-Grenze, in denen der Meldezeitpunkt den nächsten Suchstart bestimmt; nicht: abbruch).
  CFO-Filter der Neusuche (hnap_sync.v:22-23, 339-342): sy_cfo = prev + (((roh − prev)·13107 + 2^13) >> 14) mit prev =
      Δθ des Kontextregisters zur Zeit des Ereignisses (sf 0, sym 48), wenn dessen n ≠ 0, sonst sync_cfo. Das Modell
      rechnet ihn beim Durchlauf der Aufträge (das Raster hängt nicht von ihm ab); sync_cfo (Frequenzwort der letzten
      ANGENOMMENEN Akquisition) ist der Startwert jedes Auftrags mit Kontext n = 0 (dth_ue, Naht §3.1).
  Ergebnis beider Rollen zusätzlich: sync = dict(zustand, synced, synced_once, frei, dt, dt_abgel, letzte, sync_st
      (27 bit wie SYNC_ST), sync_t, sync_e, sync_cfo, sync_cfo_roh, n_akq (= CNT_SYNC), n_frei, n_abgel, n_verlust,
      n_det, n_s1fehl (= CNT_SYNC_FREI … _S1FEHL), n_ra, n_sym, verzug, eigen (eigener Detektor), offen (eine Suche lief
      am Stromende noch), akq = je Akquisition dict(t, s, roh, cfo, e0, filt, b48, zustand, angenommen, epoche, ra, wirk;
      am UE nach dem Filter prev), gewinn, verlust (Zeiten), ereignisse = alle Ereignisse des Ablaufs im Format von
      sync_ablauf (sym, start, stop, epoche, ra, akq, gewinn, verlust, zaehl; am UE trägt start der Neusuche als
      cfo_prev den Wert aus dem Kontextregister), stim = die Pulse von hnap_sync dieses Laufs im Format von sync_stim
      (akq mit dem gemeldeten Frequenzwort, ende, det, s1fehl) – als regs["sync_stim"] zurückgegeben, liefert der Lauf
      dieselben Pakete (Selbsttest)). (F) Die Zeitmarken der Ereignisse zaehl 3/4 (SEEK-Detektion, S1-Reihe ohne
      Akquisition) sind die des Suchendes, nicht die der einzelnen Auswertung; die Zählerstände stimmen.
  Grenze des eigenen Detektors: der Meldezeitpunkt V ist eine Schätzung. Er bestimmt nur, bei welchem Abtastwert eine
      freie Suche nach Verlust oder ng_sync_neu beginnt (sy_start_n = t + 63) und damit ihr 64er-Raster; alles andere
      (Epoche, Annahme, Zähler, Pakete) hängt nicht an ihm. Für Läufe mit Verlust die Mitschrift nachspielen (sync_stim).
Endgerät in Stufe 2 (ue_empfang → ue_empfang_c1 mit dem Raster von _c3_raster):
  regs zusätzlich: ng_ue_id [18] = sb_lesen; u1_akt = Verlauf/int des Pegels ue_u1_akt (vom Prüfstand abgegriffen wie
      u2_akt; Sollflanken liefert rahmen_fest.rahmen(…)["u1_akt"]); verlust zusätzlich {(Rahmen, sf, "sb"): Ursache}.
  Typ 11, Art 1 und Art 0: Steuerbereich und Datenschlitze wie Stand C2 mit dem Kode T3 (HARQ, Klassen, Kontext, Pakete
      Typ 10 und 0/1 unverändert).
  Typ 11, Art 2 (DL-SF0/49) mit sb_lesen = 1: Auftrag Form 2 (schlitz_fest.empfange(…, form = 2): Referenz bei n0, neun
      Blocksymbole; Kontext ein und aus wie jeder UE-Auftrag, Zweig „wiener“ bei n ≥ 1, sonst „dreh“) → 720 Softwerte →
      steuer_fest.empfang_block(…, 1) → Paket Typ 11 (c3_naht.md §10 Nr. 2): W0 = 0xA7B00008, W1 = {frame, sf 0, crc_ok
      = gültig (Prüfsumme stimmt ∧ block ≠ 0), durchlaeufe 1}, W2 = Δθ des Auftrags, W3 = {tau8, E[37:22]}, W4 = {PG,
      PU} der Referenz, W5 = {ek zum Ende des Auftrags, verloren}; Nutzbytes block[7:0] … block[63:56], auch bei
      falscher Prüfsumme. (F) E in W3 ist die Energie des ZULETZT geladenen Fensters (Blocksymbol 8), wie bei Typ 10
      und den Datenpaketen (ng_ld_energy, abgetastet mit mess_valid). Ohne sb_lesen ist der Eintrag wie LEER.
      Steht beim Ereignis ue_u1_akt: kein Auftrag, Kontext unberührt, Paket Typ 11 mit len 0, crc_ok 0, durchlaeufe 0,
      W2–W4 = 0, W5 = {ek zur Zeit des Ereignisses, verloren 5}. (F) Ohne regs["u1_akt"] gilt der Pegel als 0, und nur
      dann wirkt ein eingespeister Verlust 5 unter (Rahmen, 0, "sb") als „nicht hörbar“ (mit u1_akt folgt Kode 5
      allein aus dem Pegel, wie bei KTU). Eingespeiste Verluste 1–3: Paket len 0 mit der Ursache; Kontext nach
      Fenster/Stau n = 0 wie bei den Formen 0 und 1.
  Ergebnis zusätzlich: c_sb (Pakete Typ 11 in Ereignisfolge, exakt), c_ngsw (Typ 10 und Typ 11 in der Folge ihres
      gemeinsamen Erzeugers ng_sw_rx, exakt), c = c_ngsw und c_daten nach geschätzter Zeit gemischt; sb = je Ereignis
      Systemblock dict(frame, sf, n0, t_ent, verloren, ktx_n/ktx_dtheta, ktx_aus_n/_dtheta, vorw, gueltig, crc_ok,
      null, block, nutz [8], soft (720), tau8, dtheta, verloren_grob, x0_sat, unsicher); cnt_sb_ok, cnt_sb_bad (je
      AUSGEWERTETEM Systemblock, ng_sw_rx.v C3-E4); alt = [], akq = sync["akq"].
Basisstation in Stufe 2 (bs_empfang → bs_empfang_c1 mit dem Raster von _c3_raster; rx_offset des Ablaufs = rx0 − 34·68):
  Datenschlitze (Typ 11, Art 0) nach RX_DESC und Tonsymbole (Typ 13) wie Stand C2, jetzt aus den Ereignissen sym (das
      erste Tonsymbol ist wie in C2.15 T2 des UL-Unterrahmens −1, wenn sein Symbol im Strom beginnt). Typ 11 mit Art 3
      löst nichts aus. Kein alter Empfang: ctx_cmd, zuw ohne Wirkung.
  RA-Suche: Ereignis (sf 0, sym 48) → sy_start(b48 + 63, Grenze b48 + 1087); Akquisition s → rach_timing = (s − b48) −
      339; im Bereich −16 … +64 das Ereignis ra (ra_n0 = s + 1, ra_frame, ra_timing, ra_cfo), sonst CNT_SYNC_ABGEL.
  Je Ereignis ra: Auftrag Form 3 mit n0 = ra_n0 + n0_korr; ra_vorw = 1: Kontext „Vorwissen Ablage 0“
      (schlitz_fest.kontext_vorw0: n = 1, Δθ = 0 → „wiener“), ra_vorw = 0: Kontext n = 0 mit Δθ = ra_cfo („dreh“);
      schlitz_fest.empfange(…, form = 3) → 320 Softwerte → steuer_fest.empfang_block(…, 2) → Paket Typ 12
      (c3_naht.md §10 Nr. 3): W0 = 0xA7C00005, W1 = {Rahmen des RA-Fensters, sf 0, crc_ok = gültig, durchlaeufe 1},
      W2–W4 aus der Referenz ((F) E vom letzten Blocksymbol), W5 = {rach_timing (s16), verloren}; Nutzbytes
      block[7:0] … block[31:24], {0, block[33:32]}. Verlust eingespeist unter (Rahmen, 0, "ra"): len 0, W2–W4 = 0, W5
      mit rach_timing und Ursache. Die Grobaufsicht („verloren“ des Referenzteils) ändert weder Paket noch „gültig“.
  Rauschring der Töne: wie Stand C2 jede Referenz eines Auftrags ohne Fensterfehler oder Rückstau – also auch die der
      Anfrage (nr_stb = mess_valid ∧ mess_fehl = 0, ng_rx_chain.v), mit der Ringregel des Laufs.
  Ergebnis zusätzlich: c_ra (Pakete Typ 12 in Ereignisfolge, exakt), c = c_ton, c_daten und c_ra nach geschätzter Zeit
      gemischt; ra = je Ereignis ra dict(t, n0, rahmen, timing, cfo, vorw, verloren, gueltig, crc_ok, null, block,
      nutz [5], soft (320), tau8, dtheta, pg, pu, verloren_grob, unsicher); cnt_ra_ok, cnt_ra_bad (ausgewertete
      Anfragen), cnt_ra (Pakete Typ 12 = CNT_RACH); ring mit os, art, zs bei Ringregel 2; tontafel, ring_regel.
Nicht nachgebildet: ng_abbruch/tb_restart (jeder Stromabschnitt ist ein eigener Aufruf), rx_en = 0 im Lauf, das
  Zusammentreffen zweier Auftraggeber am Lader (Naht §11 Y3; nur Zeiten), ein nicht angenommener Auftrag Form 3
  (verfällt mit dem nächsten Ereignis: nur über die Verlustliste).
blk_paket(typ, frame, sf, nutz | None, gueltig, w5, …), w5_ra(rach_timing, verloren), SYMTAB4, tafel_dl_c4, tafel_ul4,
_stufe_c3(regs), _kode(regs), _c3_raster(i, q, rolle, regs, cps).
  python3 rahmen_fest_rx.py --selbsttest --nur-c2      nur die 33 Prüfungen der Stände M2 bis C2 (Ausgabe bytegleich zum
                                                       Stand C2); ohne --nur-c2 folgen die 10 Prüfungen des Stands C3
  python3 rahmen_fest_rx.py --selbsttest-c3            nur die Prüfungen des Stands C3 (RAHMEN_FEST_RX_C3 PASS|FAIL)
  python3 rahmen_fest_rx.py --mutanten-c3 [VON [BIS]]  Empfindlichkeit des Selbsttests C3 (Liste MUTANTEN_C3)
"""
import math
import os
import sys

sys.dont_write_bytecode = True                    # fpga/ und fpga_ng/ nur lesen: keine .pyc anlegen
import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
NG = os.path.normpath(os.path.join(HIER, ".."))
WURZEL = os.path.normpath(os.path.join(NG, ".."))
for _p in (HIER, os.path.join(NG, "tb", "m1"), os.path.join(WURZEL, "fpga", "model"),
           os.path.join(WURZEL, "fpga_ng", "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ldpc_fest as lf                                    # noqa: E402
import schlitz_fest as sf                                 # noqa: E402
import stufen                                             # noqa: E402
import ue_modell as um                                    # noqa: E402
from hnap_fxp import crc, rx_backend, rx_top              # noqa: E402
import gen_symtab_ng                                      # noqa: E402
import gen_symtab_ng2                                     # noqa: E402
import gen_symtab_ng4                                     # noqa: E402  (Stand C3; lädt gen_symtab_ng3)

SYM = 68
SF_SYM = 64
SF_SMP = SYM * SF_SYM                                     # 4352
M32 = (1 << 32) - 1
SYMTAB = gen_symtab_ng.gen_symtab_ng1()                   # Adresse T·64 + sym (T 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0)
T_NG_REF, T_ULCTRL = 11, 8
PT_DLU, PT_DLB, PT_UL = 0, 1, 4                           # Pakettypen (ng_regs.yaml rxq.types)
LEN = [stufen.groessen(s)[1] // 8 for s in range(15)]     # 26 … 433 (= f_len in ng_rxq_pack.v)
MAXIT = lf.FEST.max_it                                    # 20 = LDPC_MAXIT von ng_rx_chain
NSYM_SL = 14                                              # Symbole je Schlitz
BEDARF = 13 * SYM + 66                                    # 950: letzter Fensterwert des Schlitzes bei n0 + 949
# geschätzte Dauer vom letzten Fenster bis zum Paket in der RXQ (nur für die Reihenfolge der Erzeuger, nicht bitgenau):
# Softwerte im Puffer <= 7 061 (ng_rx_slot.v:91), Decoder <= 104 624 (ng_ldpc_dec.v:57), Paketbau <= 1 095 Takte
T_NG_TAKTE = 7061 + 104624 + 1095
# Entscheidungszeitpunkt des Schlitzauftrags am UE (gemessen in ng/tb/m2, Zeilen NGJ der Mitschrift, 2026-11-27): die
# alte Ablaufsteuerung schlägt das NG_REF-Symbol nach, wenn das Vorsymbol verarbeitet ist – t_abs beim Auftrag =
# n0 + 24 bei 128 Takten je Abtastwert (305 Schlitze in 3 Läufen, immer 24) und n0 + 7 bei 390,625 (24 Schlitze),
# also 3 072 … 3 125 Takte nach dem Schlitzbeginn. An der BS liegt der Auftrag im Abtastwert b (181 Schlitze), nur der
# erste Schlitz hinter dem RA-Fenster kam 7 (128 Takte) bzw. 1 Abtastwert (390/391) später.
LAT_UE_TAKTE = 3090
UNS = 2                                                   # Unsicherheit eines Registerwechsels gegen den Auftrag (Abtastwerte)
UNS_BS = (-2, 8)


def _cps(cps):
    return 390.625 if cps == 390 else float(cps)


def s32(v):
    v = int(v) & M32
    return v - (1 << 32) if v & (1 << 31) else v


class Verlauf:
    """Registerwert über der Abtastnummer t_abs: anfang, danach Änderungen [(t, wert)] (aufsteigend)."""

    def __init__(self, anfang, aenderungen=()):
        self.anfang = anfang
        self.aend = sorted(aenderungen, key=lambda x: x[0])

    def __call__(self, t):
        w = self.anfang
        for ti, v in self.aend:
            if ti <= t:
                w = v
            else:
                break
        return w

    def nah(self, t, abstand):
        """True, wenn sich der Wert innerhalb ±abstand Abtastwerten um t ändert (Entscheidung unsicher)"""
        return any(abs(ti - t) <= abstand for ti, _ in self.aend)


def _verlauf(x):
    return x if isinstance(x, Verlauf) else Verlauf(x)


# ---------------------------------------------------------------------------------------------------- Pakete
def nutzworte(b):
    w = []
    for p in range(0, len(b), 4):
        v = 0
        for j, x in enumerate(b[p:p + 4]):
            v |= (int(x) & 255) << (8 * j)
        w.append(v)
    return w


def ng_paket(typ, userid, stufe, frame, sfn, slot, crc_ok, merker, its, dtheta, tau8, e_hi, pg, pu, nutz, rv=0):
    """Worte eines Pakets 0xA6 (ng_rxq_pack.v)"""
    ln = LEN[stufe]
    assert len(nutz) == ln
    w0 = (0xA6 << 24) | ((typ & 15) << 20) | ((userid & 15) << 16) | ((stufe & 15) << 12) | ln
    w1 = ((frame & 0xFFFF) << 16) | ((sfn & 7) << 13) | ((slot & 3) << 11) | ((rv & 3) << 9) | (int(crc_ok) << 8) | \
        ((sfn & 1) << 7) | (int(merker) << 6) | (int(its) & 31)
    w2 = int(dtheta) & M32
    w3 = ((int(tau8) & 0xFFFF) << 16) | (int(e_hi) & 0xFFFF)
    sh = max(0, (int(pg) | int(pu)).bit_length() - 16)
    w4 = (((int(pg) >> sh) & 0xFFFF) << 16) | ((int(pu) >> sh) & 0xFFFF)
    return [w0, w1, w2, w3, w4] + nutzworte(nutz)


def a5_paket(typ, userid, crc_ok, frame, sfn, slot, cfo, w3, plain):
    """Worte eines Pakets 0xA5 (hnap_rxq_pack.v; ap27_gen.py/ap28_gen.py)"""
    w0 = (0xA5 << 24) | ((typ & 15) << 20) | ((userid & 15) << 16) | (int(crc_ok) << 12) | len(plain)
    w1 = ((frame & 0xFFFF) << 16) | ((sfn & 7) << 13) | ((slot & 3) << 11) | ((sfn & 1) << 7)
    return [w0, w1, int(cfo) & M32, int(w3) & M32] + nutzworte(plain)


KOPFWORTE = {0xA5: 4, 0xA6: 5, 0xA7: 6}                  # Kopflänge je Magic (pl_read_pkt, Plan §3)


def paket_bytes(p):
    """Nutzbytes eines Pakets aus seinen Worten (len aus W0)"""
    w = p["worte"]
    ln = w[0] & 0xFFF
    k = KOPFWORTE.get(w[0] >> 24, 4)
    return [(w[k + i // 4] >> (8 * (i % 4))) & 255 for i in range(ln)]


def zeile(p):
    """Text wie die Mitschrift PKT: Kopfworte (bei 0xA5 vier und eine 0; bei 0xA7 alle sechs) und Nutzbytes hex"""
    w = p["worte"]
    k = KOPFWORTE.get(w[0] >> 24, 4)
    kopf = list(w[:k]) + [0] * (5 - k)
    b = paket_bytes(p)
    return " ".join("%08x" % x for x in kopf) + " " + ("".join("%02x" % x for x in b) if b else "-")


def crc_ok16(b):
    return crc.crc16(list(b[:-2])) == ((b[-2] << 8) | b[-1])


# ---------------------------------------------------------------------------------------------------- NG-Schlitze
def ng_schlitze(i, q, auftraege):
    """Festkomma-Empfänger je Auftrag dict(n0, stufe, dth0) auf dem Strom i, q (s16 je t_abs). Schlitze gleicher Stufe
    werden zusammen gerechnet. Ergänzt je Auftrag: bytes, its, merker, crc_ok, tau8, dtheta, pg, pu, e_hi, vollst."""
    i = np.asarray(i, dtype=np.int64)
    q = np.asarray(q, dtype=np.int64)
    n = len(i)
    for a in auftraege:
        a["vollst"] = a["n0"] >= 0 and a["n0"] + BEDARF <= n
    nach_stufe = {}
    for a in auftraege:
        if a["vollst"]:
            nach_stufe.setdefault(a["stufe"], []).append(a)
    for st, liste in nach_stufe.items():
        qm = stufen.STUFEN[st][1]
        for b0 in range(0, len(liste), 64):
            teil = liste[b0:b0 + 64]
            B = len(teil)
            sr = np.array([i[a["n0"]:a["n0"] + BEDARF] for a in teil])
            si = np.array([q[a["n0"]:a["n0"] + BEDARF] for a in teil])
            k = sf.Kontext(B)
            k.dtheta = np.array([s32(a["dth0"]) for a in teil], dtype=np.int64)
            Z = sf.empfange(sr, si, 0, qm, k, mitteln=0, sh_max=2, gerade=1, komplex=1)
            bits, its, merker = sf.dekodiere(st, Z["soft"])
            by = lf.bits_zu_bytes(bits)
            t13 = 13 * SYM + sf.CP - sf.RUECK
            for j, a in enumerate(teil):
                d = [int(v) for v in by[j][:LEN[st]]]
                e = int((sr[j, t13:t13 + 64] ** 2 + si[j, t13:t13 + 64] ** 2).sum())
                a.update(bytes=d, its=int(its[j]), merker=int(merker[j]), crc_ok=crc_ok16(d), tau8=int(Z["tau8"][j]),
                         dtheta=int(Z["dtheta"][j]), pg=int(Z["PG"][j]), pu=int(Z["PU"][j]), e_hi=(e >> 22) & 0xFFFF,
                         e_ref=int(Z["e"][j, 0]))               # e_ref: Blockexponent des Referenzfensters (C2: Rauschring)
    return auftraege


def _ng_pakete(schlitze, cps):
    aus = []
    for s in schlitze:
        if not s.get("empfang") or not s.get("vollst"):
            continue
        w = ng_paket(s["typ"], s["userid"], s["stufe"], s["frame"], s["sf"], s["slot"], s["crc_ok"], s["merker"],
                     s["its"], s["dtheta"], s["tau8"], s["e_hi"], s["pg"], s["pu"], s["bytes"])
        aus.append(dict(magic=0xA6, worte=w, zeit=s["n0"] + BEDARF + -(-T_NG_TAKTE // cps), quelle="ng",
                        frame=s["frame"], sf=s["sf"], slot=s["slot"], n0=s["n0"]))
    return aus


# ---------------------------------------------------------------------------------------------------- Endgerät
class UeAlt(um.UeRxNG):
    """alter Empfang des UE (ue_modell) mit Mitschrift der Akquisitionen (E0, rx_offset) und der Kanäle samt Klartext"""

    def __init__(self):
        um.UeRxNG.__init__(self, userid=1, compat=False, extra_step=False)
        self.akq = []
        self.kanal = []

    def _acquired(self, s):
        e0 = self.fe.sync.e0
        um.UeRxNG._acquired(self, s)
        self.akq.append(dict(s=s, e0=e0, rx_offset=self.syncs[-1]["rx_offset"], nsym=len(self.sym_log)))

    def _symbol(self, n):
        nk = len(self.kan)
        um.UeRxNG._symbol(self, n)
        if len(self.kan) > nk:
            art, sfn, ok, dec, nn = self.kan[-1]
            self.kanal.append(dict(art=art, sf=sfn, crc_ok=ok, plain=crc.descramble(list(dec)), n=nn,
                                   isym=len(self.sym_log) - 1, akq=len(self.akq) - 1))


def _uid_eff(ue_id):
    return (ue_id & 15) if (ue_id >> 4) & 1 else 1             # ng_core.v ue_userid_eff


def _ue_entscheid(dl, slot, ue_id_dl, ue_id_job, ng_cfg):
    """Schlitzwahl des UE (ng_rx_ctl.v, Zweig UE). dl = (Zeit, Klartext, crc_ok) des letzten DLCTRL oder None;
    ue_id_dl = UE_ID beim DLCTRL-Ergebnis (hnap_descr_crc), ue_id_job/ng_cfg = Register beim Schlitzauftrag."""
    asg = crc.parse_dlctrl(dl[1], dl[2], _uid_eff(ue_id_dl))[0][slot] if dl is not None else 0
    st_dl, bc = (ue_id_job >> 8) & 15, ng_cfg & 15
    if asg == 1 and st_dl != 15:
        return dict(asg=asg, empfang=True, typ=PT_DLU, userid=_uid_eff(ue_id_job), stufe=st_dl)
    if asg == 2 and bc != 15:
        return dict(asg=asg, empfang=True, typ=PT_DLB, userid=1, stufe=bc)
    return dict(asg=asg, empfang=False)


def ue_empfang(i, q, regs=None, cps=128):
    regs = dict(regs or {})
    if _sw_en(regs):
        return ue_empfang_c1(i, q, regs, cps)
    ue_id = _verlauf(regs.get("ue_id", 0x200))
    ng_cfg = _verlauf(regs.get("ng_cfg", 0x302))
    korr = int(regs.get("n0_korr", 0))
    zwang = regs.get("zwang")
    u = UeAlt()
    u.feed(zip([int(v) for v in i], [int(v) for v in q]))
    syms = u.sym_log
    # Rahmenzähler je Symbol wie hnap_slotctl.frame_r
    frame, prev, fr = 0, None, []
    for s in syms:
        if prev is not None and prev == 7 and s[0] == 0:
            frame += 1
        prev = s[0]
        fr.append(frame)
    # ---- alte Pakete (Kanalreihenfolge)
    alt = []
    for c in u.kanal:
        a = u.akq[c["akq"]]
        typ = 3 if c["art"] == "dlctrl" else 2
        w3 = (a["rx_offset"] << 16) | ((a["e0"] >> 22) & 0xFFFF)
        w = a5_paket(typ, 0, c["crc_ok"], fr[c["isym"]], c["sf"], 0, syms[c["isym"]][3], w3, c["plain"])
        alt.append(dict(magic=0xA5, worte=w, zeit=c["n"] + 1, quelle="alt", art=c["art"], frame=fr[c["isym"]],
                        sf=c["sf"]))
    # ---- NG-Schlitze
    kan_by_isym = {c["isym"]: c for c in u.kanal}
    dl = None                                               # (Zeit, Klartext, crc_ok) des letzten DLCTRL
    schl = []
    for k, (sfn, sym, pil, dth, n) in enumerate(syms):
        c = kan_by_isym.get(k)
        if c is not None and c["art"] == "dlctrl":
            dl = (n + 1, c["plain"], c["crc_ok"])
        e = um.tafel_dl(sfn, sym)
        if e["typ"] != T_NG_REF:
            continue
        t_ent = n - 67 + int(LAT_UE_TAKTE // _cps(cps))     # Nachschlagen nach dem vorigen Symbol (gemessen, oben)
        s = dict(frame=fr[k], sf=sfn, slot=e["slot"], sym=sym, n=n, n0=n - 67 + korr, dth0=s32(syms[k - 1][3]),
                 empfang=False, unsicher=False)
        if zwang is not None:
            s.update(empfang=True, typ=PT_DLB, userid=1, stufe=int(zwang), asg=2)
        else:
            # Entscheidung mit den Registerwerten zur Zeit des DLCTRL-Ergebnisses bzw. des Nachschlagens; unsicher, wenn
            # UE_ID (Nutzernummer, angemeldet) eine Symboldauer vor oder nach dem DLCTRL-Ergebnis anders stand (dessen
            # Zeitpunkt ist nur auf einige Abtastwerte bekannt) oder ein Register sich innerhalb von ±UNS Abtastwerten
            # um den Auftrag ändert
            td = dl[0] if dl is not None else None
            var = []
            for d_dl, d in ((0, 0), (-SYM, 0), (SYM, 0), (0, -UNS), (0, UNS)):
                var.append(_ue_entscheid(dl, e["slot"], ue_id(td + d_dl) if td is not None else 0, ue_id(t_ent + d),
                                         ng_cfg(t_ent + d)))
            s.update(var[0])
            s["unsicher"] = any(v != var[0] for v in var[1:])
        schl.append(s)
    ng_schlitze(i, q, [s for s in schl if s["empfang"]])
    ng = _ng_pakete(schl, cps)
    pakete = sorted(alt + ng, key=lambda p: p["zeit"])
    return dict(pakete=pakete, ng=ng, alt=alt, schlitze=schl, akq=u.akq, sym=syms, rahmen=fr)


# ---------------------------------------------------------------------------------------------------- Basisstation
def tafel_ul(sfn, sym):
    w = SYMTAB[(3 if sfn == 0 else 2) * 64 + sym]
    return dict(typ=(w >> 8) & 15, slot=(w >> 6) & 3, pilot=(w >> 5) & 1, pn=(w >> 4) & 1, first=(w >> 3) & 1,
                last=(w >> 2) & 1)


class BsAlt(rx_top.BsRx):
    """alter Empfang der BS (rx_top.BsRx, compat = 0) mit symtab_ng1: RA-Fenster unverändert (samt k·68-Korrektur und
    Meldung zu früher Anfragen wie ap28_gen), Nutzerempfang nur für ULCTRL-Symbole (Typ 8) nach der Tafel; Binden über
    CTX_CMD statt automatisch."""

    def __init__(self):
        rx_top.BsRx.__init__(self, 0, 2, compat=False, extra_step=False)
        self.kanal = []                     # dict(art, ..)
        self.c0_ok = False                  # c0_bind_ok
        self.c0_ctx = None
        self.akq_e0 = None
        self.akq_frame = None
        self.k = 0                          # laufender Unterrahmen K des gefütterten Symbols
        self.tafel = None                   # C2: andere UL-Tafel (tafel_ul3 bei symtab_ng3); None = tafel_ul

    def binde(self, uid):
        if self.c0_ok and self.c0_ctx is not None:
            self.users[uid] = self.c0_ctx
            self.c0_ok = False

    def loesche(self, uid):
        self.users.pop(uid, None)

    def verwerfe(self):
        self.c0_ok = False
        self.c0_ctx = None

    def symbol_ng(self, K, sym, uc_user, samples):
        sfn = K % 8
        fe = self.fe
        base = self.n
        for j, (a, b) in enumerate(samples):
            fe.write(base + j, a, b)
        self.n = base + SYM
        if sfn == 0 and sym == 48:                            # RA-Fenster beginnt: Suchkontext neu
            fe.sync.reset()
            self.search = True
            self.rach_ctx = None
        if sfn == 0 and sym >= 48:
            if self.search and self.rach_ctx is None:
                for j in range(SYM):
                    nn = base + j
                    ev = fe.sync.step(nn)
                    if ev is None:
                        continue
                    if ev["ev"] == "s1" and ev["acq"]:
                        off = j + 1
                        self.rach_timing = off + SYM * (sym - 53)
                        self.akq_e0 = fe.sync.e0
                        self.akq_frame = K // 8
                        self.rach_ctx = fe.acquire(False)
                        self.c0_ok = False                    # neue Akquisition: Freigabe weg
                        self.rach_end = nn + SYM
                        break
            elif self.search:
                nfeed = SYM if self.rach_timing <= 0 else self.rach_timing % SYM
                if base <= self.rach_end < base + nfeed:
                    self._rach_ng(self.rach_end)
            # k·68-Korrektur (compat = 0): die PL empfängt auch das RA-Symbol mit rach_timing mod 68 = 0
            if (self.search and self.rach_ctx is not None and self.rach_timing > 0 and self.rach_timing % SYM == 0
                    and base <= self.rach_end < base + SYM):
                self._rach_ng(self.rach_end)
            return
        e = (self.tafel or tafel_ul)(sfn, sym)
        if e["typ"] != T_ULCTRL or uc_user == 0:
            return
        ctx = self.users.get(uc_user)
        if ctx is None:
            return
        if e["first"]:
            ctx.reset_soft()
        if e["pn"]:
            ctx.reset_pn()
        end = base + SYM - 1
        cells, info = fe.symbol(ctx, end, bool(e["pilot"]), n_ref=base)
        self.grid[sym] = cells
        if e["last"]:
            slot = (sym - 30) // 2
            assert slot == e["slot"], (sym, e)
            res = rx_backend.rx_channel(self.grid, "ulctrl", slot, compat=False)
            self.kanal.append(dict(art="ulctrl", K=K, slot=slot, user=uc_user, crc_ok=bool(res["crc_ok"]),
                                   plain=list(res["plain"]), cfo=ctx.dtheta, ende=end))

    def _rach_ng(self, n):
        ctx = self.rach_ctx
        cells, info = self.fe.symbol(ctx, n, True)
        self.search = False
        res = rx_backend.rx_channel([cells], "rach", compat=False)
        self.kanal.append(dict(art="rach", frame=self.akq_frame, crc_ok=bool(res["crc_ok"]), plain=list(res["plain"]),
                               cfo=ctx.dtheta, rt=self.rach_timing, e0=self.akq_e0, ende=n))
        self.c0_ok = self.rach_timing >= 0
        self.c0_ctx = ctx


def _bs_entscheid(K, qq, a, ctxv, ut, b, korr):
    """Schlitzwahl der BS für das RX-Symbol (K, qq) mit Beginn b (ng_rx_ctl.v, Zweig BS) -> dict oder None (kein NG_REF)"""
    e = tafel_ul(K % 8, qq)
    if e["typ"] != T_NG_REF or (K % 8 == 0 and qq >= 48):
        return None
    user = a[4 + e["slot"]]
    s = dict(frame=(K // 8) & 0xFFFF, sf=K % 8, slot=e["slot"], sym=qq, K=K, n0=b + korr, dth0=0, user=user,
             empfang=False, unsicher=False)
    if user != 0 and (ctxv >> user) & 1:
        v = ut.get(user, Verlauf(0))
        var = [(w & 1, (w >> 1) & 15) for w in (v(b), v(b + UNS_BS[0]), v(b + UNS_BS[1]))]
        s["unsicher"] = any(x != var[0] for x in var[1:])
        # Plan §1.4 liest die Stufe erst zum Schlitzende; ng_rx_slot braucht sie mit dem Auftrag (Kopf, job_stufe) -
        # gerechnet wird mit dem Schlitzbeginn, plan_abw zeigt, wo das Schlitzende anders entschiede
        w_e = v(b + NSYM_SL * SYM - 1)
        s["plan_abw"] = (w_e & 1, (w_e >> 1) & 15) != var[0]
        if var[0][0] and var[0][1] != 15:
            s.update(empfang=True, typ=PT_UL, userid=user, stufe=var[0][1])
    return s


def bs_empfang(i, q, regs=None, cps=128):
    regs = dict(regs or {})
    if _sw_en(regs):
        return bs_empfang_c1(i, q, regs, cps)
    rx0 = int(regs.get("rx0", 17))
    zuw = regs.get("zuw", {})
    ut = {u: _verlauf(v) for u, v in regs.get("usertab", {}).items()}
    cmds = sorted(regs.get("ctx_cmd", []), key=lambda x: x[0])
    korr = int(regs.get("n0_korr", 0))
    n = len(i)
    m = BsAlt()
    ctxv = 0
    schl = []
    ci = 0
    K = 0
    while rx0 + SF_SMP * K + SYM <= n:
        a = list(zuw.get(K, [0] * 10))
        for qq in range(SF_SYM):
            b = rx0 + SYM * (SF_SYM * K + qq)
            if b + SYM > n:
                break
            # CTX_CMD bis zum Beginn dieses Symbols ausführen
            while ci < len(cmds) and cmds[ci][0] <= b:
                w = cmds[ci][1]
                uid, cmd = w & 15, (w >> 4) & 3
                if cmd == 1:
                    if m.c0_ok and m.c0_ctx is not None:
                        ctxv |= 1 << uid
                    m.binde(uid)
                elif cmd == 2:
                    m.loesche(uid)
                    ctxv &= ~(1 << uid)
                elif cmd == 3:
                    m.verwerfe()
                ci += 1
            e = tafel_ul(K % 8, qq)
            uc = a[8 + e["slot"]] if e["typ"] == T_ULCTRL else 0
            if uc and not (ctxv >> uc) & 1:
                uc = 0
            m.symbol_ng(K, qq, uc, list(zip([int(v) for v in i[b:b + SYM]], [int(v) for v in q[b:b + SYM]])))
            s = _bs_entscheid(K, qq, a, ctxv, ut, b, korr)
            if s is not None:
                # ein CTX_CMD des Nutzers dicht am Schlitzbeginn: ctx_valid dort nur auf einige Abtastwerte bekannt
                if s["user"] and any(UNS_BS[0] - 2 <= t - b <= UNS_BS[1] + 2 and (w & 15) == s["user"] for t, w in cmds):
                    s["unsicher"] = True
                schl.append(s)
        K += 1
    # ---- alte Pakete
    alt = []
    for c in m.kanal:
        if c["art"] == "rach":
            w3 = ((c["rt"] & 0xFFFF) << 16) | ((c["e0"] >> 22) & 0xFFFF)
            w = a5_paket(6, 0, c["crc_ok"], c["frame"], 0, 0, c["cfo"], w3, c["plain"])
            alt.append(dict(magic=0xA5, worte=w, zeit=c["ende"] + rx0 + 1, quelle="alt", art="rach",
                            rach_timing=c["rt"]))
        else:
            K = c["K"]
            w = a5_paket(5, c["user"], c["crc_ok"], (K // 8) & 0xFFFF, K % 8, c["slot"], c["cfo"], 0, c["plain"])
            alt.append(dict(magic=0xA5, worte=w, zeit=c["ende"] + rx0 + 1, quelle="alt", art="ulctrl"))
    ng_schlitze(i, q, [s for s in schl if s["empfang"]])
    ng = _ng_pakete(schl, cps)
    pakete = sorted(alt + ng, key=lambda p: p["zeit"])
    return dict(pakete=pakete, ng=ng, alt=alt, schlitze=schl, ctx_valid=ctxv)


# ==================================================================================================== Stand C1 (sw_en = 1)
C1 = True                                                 # Modell mit C1-Teil (ng/tb/c1 run_c1.modell_c1 fragt danach)
SYMTAB2 = gen_symtab_ng2.gen_symtab_ng2()                 # symtab_ng2: DL/DL-SF0 0 SE0, 1 SE1, 2 SREF, 3 SE2 (Art 1)
ART_STEUER = 1
PT_SW = 10                                                # Pakettyp Steuerworte (rxq_c.types.SW)
VERL_GUELTIG, VERL_FENSTER, VERL_STAU, VERL_AUFTRAG, VERL_DEKODER = range(5)      # rxq_c.verloren
RV_FOLGE = (0, 2, 3, 1)                                   # RV-Index des Steuerworts → rv (PE:75, Naht §5.3)
RV_BS_C1 = True                                           # BS: RX_DESC.rv wirkt schon in C1 (c1_naht.md §6.2, Kopf F4; entschieden)
KEIN_EMPFANG = 0xF000                                     # RX_DESC-Eintrag ohne Empfang (Reset, ohne COMMIT)
SYNC_LUECKE = 2000                                        # Abtastwerte ohne Symbol vor einer Akquisition → ev_sync_gain
RING_FRIST = 190                                          # Auftrag spätestens so lange nach dem Referenzfenster (ng_rx_slot.v:21)
UNS_KTX = 40                                              # Unsicherheit der geschätzten Zeitpunkte (Abtastwerte), Form 0
UNS_F1 = 60                                               # ebenso Form 1
# Takte für die geschätzten Zeitpunkte (nur Reihenfolge der Erzeuger und Unsicherheit, nicht bitgenau):
T_REF = 3360                                              # Referenzteil bis zum Auftrag an ng_eq (ng_rx_slot.v:94)
T_SE = 1073                                               # ein Fenster laden, FFT, D1 (einbau_plan_c.md §1.3 Nr. 1)
T_E1 = 1066                                               # E1 (ng_eq.v:72)
T_DEMAP = 1061                                            # ng_demap_ml über 520 Zellen (c1_naht.md §1 Nr. 4)
T_KAND = 1378                                             # je Kandidat 240 Summen + Viterbi 1 138 (Plan §1.3 Nr. 1)
T_SOFT = {2: 3247, 4: 4287, 6: 5327, 8: 6367}             # Softwerte im Puffer nach dem Schlitzende (einbau_m2.md:70)
T_PACK = 1095                                             # Paketbau (einbau_m2.md:33)
# ng_ldpc_dec, erste Sendung rv0, 20 Durchläufe (ng/tb/ldpc_dec/ergebnis.txt:16-30): (P, N, Vorlauf, Takte)
LDPC_TAKTE = ((2, 1144, 1073, 58088), (4, 1232, 1073, 32699), (4, 1440, 1073, 31241), (4, 1224, 1073, 24692),
              (4, 1152, 1073, 30117), (4, 2288, 2113, 50224), (4, 2448, 2113, 46285), (4, 2304, 2113, 54955),
              (4, 2320, 2113, 48298), (4, 3536, 3153, 65662), (4, 3472, 3153, 76762), (4, 3480, 3153, 70461),
              (4, 4896, 4193, 89464), (4, 4608, 4193, 104624), (4, 4640, 4193, 92617))


def _sw_en(regs):
    """NG_CFG.sw_en des Laufs: regs["sw_en"], sonst Bit 4 des letzten NG_CFG-Werts (ändert sich nur bei tb_run = 0)"""
    if regs.get("tafel") == "ng4":                          # C3: ab Stufe 2 legt der Kern sw_en fest auf 1 (c3_naht.md §0 Nr. 5)
        return 1
    if "sw_en" in regs:
        return int(regs["sw_en"]) & 1
    v = regs.get("ng_cfg", 0)
    if isinstance(v, Verlauf):
        v = v.aend[-1][1] if v.aend else v.anfang
    return (int(v) >> 4) & 1


# ---------------------------------------------------------------------------------------------------- Stand C2
C2 = True                                                 # Modell mit C2-Teil (Kopf, Abschnitt „Stand C2“)
PT_TON = 8                                                # Pakettyp Ton (rxq_c.types.TON, c2_naht.md §7.8)
VERL_NICHT_HOERBAR = 5                                    # rxq_c.verloren: Steuerbereich nicht hörbar (Klasse KTU)
T_NG_TON = 13                                             # Symboltyp NG_TON (c2_naht.md §1 Nr. 2)
TON_BYTES = 52                                            # Nutzbytes des Pakets Typ 8 (ton_fest E-T10)
NG_TON_RESET = 0x003C2480                                 # Rücksetzwert von NG_TON: xm 60, xn 36, c16 128 (Vorgabe nach C2.2, ton_fest.C16/XN/XM_VORGABE; nachgezogen in C2.11, vorher 0x003C2A71 = 113/42/60 aus c2_naht.md §6)
T_TON_FFT = 945                                           # Takte Fenster vollständig → letzter FFT-Wert (c2_naht.md §4.4)
T_TON = 3000                                              # … → letztes Wort des Pakets Typ 8 (Vorgabe der Naht §4.4)


def _symtab_ng3():
    """symtab_ng3 aus symtab_ng2 (c2_naht.md §1 Nr. 2; wie rahmen_fest.SYMTAB3, der Selbsttest vergleicht beide)"""
    t = list(SYMTAB2)
    for T in (2, 3):
        assert t[T * 64 + 14] == 0x000 and t[T * 64 + 30] == 0x83C, "symtab_ng2 hat an UL 14/30 nicht die Worte der Naht"
        t[T * 64 + 14] = 0xD0C
        t[T * 64 + 30] = 0xD4C
    return t


SYMTAB3 = _symtab_ng3()                                   # mit ton_en: UL/UL-SF0 14 = T1, 30 = T2 (Typ 13)


def tafel_ul3(sfn, sym):
    """wie tafel_ul, aus symtab_ng3"""
    w = SYMTAB3[(3 if sfn == 0 else 2) * 64 + sym]
    return dict(typ=(w >> 8) & 15, slot=(w >> 6) & 3, pilot=(w >> 5) & 1, pn=(w >> 4) & 1, first=(w >> 3) & 1,
                last=(w >> 2) & 1)


# ---------------------------------------------------------------------------------------------------- Stand C3
C3 = True                                                 # Modell mit C3-Teil (Kopf, Abschnitt „Stand C3“)
PT_SB, PT_RA = 11, 12                                     # Pakettypen Systemblock (UE), Anfrage (BS); rxq_c.types SB, RA
ART_SYSTEM, ART_ZUGRIFF = 2, 3                            # Art-Bits der Tafel symtab_ng4 (c3_naht.md §1 Nr. 4)
FORM_SB, FORM_RA = 2, 3                                   # job_form: Systemblock (N = 9), Anfrage (N = 4)
BLK_N = {FORM_SB: 9, FORM_RA: 4}                          # Blocksymbole je Form
BEDARF_BLK = {FORM_SB: 9 * SYM + 66, FORM_RA: 4 * SYM + 66}      # 678, 338: letzter Fensterwert bei n0 + 677 bzw. n0 + 337
SB_BYTES, RA_BYTES = 8, 5                                 # Nutzbytes der Pakete Typ 11, 12 (rxq_c.sb_bytes, ra_bytes)
NG_SYNC_RESET = 0x00010410                                # NG_SYNC nach Reset: halt 16, fenster 4, ra_vorw 1 (c3_naht.md §9)
SYNC_THR_RESET = 0x5C297D71                               # SYNC_THR nach Reset: S0 32113, S1 23593 (ng_regs.yaml)
T_SYNC_MELD = 1707                                        # Takte vom Abtastwert s bis sy_acq (c3_naht.md §11 Y5, Bericht C2.3)
CFO_FILT = 13107                                          # CFO-Filter von hnap_sync: 0,8 · 2^14 (hnap_sync.v:339-342)
T_KAND_T3 = 1491                                          # je Kandidat mit ng_tbv: 1 346 + im Mittel 145 Summen (Kopf ng_sw_rx.v)
T_E1_BLK = 723                                            # E1 der Formen 2 und 3, letztes zp → done, höchstens (gemessen
#   in C3.12, ng/tb/eq_demap/ergebnis.txt „Formen 2 und 3: Zeiten“, Lauf bl_real: Form 2 „wiener“ 379 … 399, „dreh“
#   703 … 723; Form 3 „wiener“ 239 … 257, „dreh“ 387 … 401; vorher 600 nach c3_naht.md §4.3; Entscheidung W5)
T_BLK = {FORM_SB: 21 + 720 + 3061, FORM_RA: 21 + 320 + 1604}     # E1 fertig … k_req (Kopf ng_sw_rx.v, Taktrechnung;
#   done → sw_ende = 21 + 80·N in C3.12 gemessen: letzter Softwert 740 bzw. 340 Takte nach done, ng/tb/eq_demap)
SYMTAB4 = gen_symtab_ng4.gen_symtab_ng4()                 # symtab_ng4: symtab_ng3 mit den 25 Worten der C3-Naht §2.1


def _eintrag(w):
    return dict(typ=(w >> 8) & 15, slot=(w >> 6) & 3, pilot=(w >> 5) & 1, pn=(w >> 4) & 1, first=(w >> 3) & 1,
                last=(w >> 2) & 1, art=w & 3)


def tafel_dl_c4(sfn, sym):
    """wie tafel_dl_c1, aus symtab_ng4 (Stufe 2): DL-SF0/49 Referenz des Systemblocks (Typ 11, Art 2)"""
    return _eintrag(SYMTAB4[(1 if sfn == 0 else 0) * 64 + sym])


def tafel_ul4(sfn, sym):
    """wie tafel_ul3, aus symtab_ng4 (Stufe 2), mit dem Feld art: UL-SF0/53 Referenz der Anfrage (Typ 11, Art 3)"""
    return _eintrag(SYMTAB4[(3 if sfn == 0 else 2) * 64 + sym])


def _stufe_c3(regs):
    """Stufe des Abbaus (Kopf, Abschnitt „Stand C3“): 0 = Stand C2, 1 = „T3“ (Kode T3 mit symtab_ng3 und alter
    Anmeldung), 2 = „Umschaltung“/„Abbau“ (Tafel symtab_ng4). Ohne sw_en immer 0. Widersprüchliche Schalter → ValueError."""
    if not _sw_en(regs):
        return 0
    ng4 = regs.get("tafel") == "ng4"
    kode = regs.get("kode")
    st = regs.get("stufe_c3")
    st = None if st is None else int(st)
    if kode not in (None, "T2", "T3"):
        raise ValueError("kode %r gibt es nicht (T2 oder T3)" % (kode,))
    if st is not None and ((st >= 2) != ng4):
        raise ValueError("stufe_c3 = %d passt nicht zur Tafel %r (Stufe 2 und 3: tafel = \"ng4\"; Stufe 0 und 1: nicht)" % (
            st, regs.get("tafel")))
    if regs.get("ra_alt") is not None and bool(int(regs["ra_alt"])) == ng4:
        raise ValueError("ra_alt = %r passt nicht zur Tafel %r (alte Anmeldung nur ohne symtab_ng4)" % (
            regs["ra_alt"], regs.get("tafel")))
    if ng4:
        if kode == "T2":
            raise ValueError("mit tafel = \"ng4\" gibt es nur den Kode T3")
        return 2
    if kode is None:
        kode = "T3" if (regs.get("c3") or (st is not None and st >= 1)) else "T2"
    if st == 1 and kode != "T3":
        raise ValueError("stufe_c3 = 1 verlangt den Kode T3")
    return 1 if kode == "T3" else 0


def _kode(regs):
    """Kode der Steuerworte: "T3" ab Stufe 1 (Kopf, Abschnitt „Stand C3“), sonst "T2" """
    return "T3" if _stufe_c3(regs) >= 1 else "T2"


def blk_paket(typ, frame, sfn, nutz=None, gueltig=False, w5=0, dtheta=0, tau8=0, e_hi=0, pg=0, pu=0):
    """Paket 0xA7 Typ 11 „Systemblock“ (UE) bzw. Typ 12 „Anfrage“ (BS) (c3_naht.md §10 Nr. 2, 3; Kopf von ng_sw_rx.v):
    nutz = 8 bzw. 5 Byte (block[7:0] zuerst; auch bei falscher Prüfsumme), gueltig = Prüfsumme stimmt ∧ block ≠ 0 →
    crc_ok, durchlaeufe = 1, W2–W4 = Messwerte der Referenz; nutz = None: verlorener Auftrag (len 0, crc_ok = 0,
    durchlaeufe = 0, W2–W4 = 0). W5: Typ 11 w5_wort(kennung = ek, verloren = …), Typ 12 w5_ra(rach_timing, verloren)."""
    assert typ in (PT_SB, PT_RA) and (nutz is None or len(nutz) == (SB_BYTES if typ == PT_SB else RA_BYTES))
    da = nutz is not None
    w0 = (0xA7 << 24) | (typ << 20) | (len(nutz) if da else 0)
    w1 = ((frame & 0xFFFF) << 16) | ((sfn & 7) << 13) | (int(bool(gueltig) and da) << 8) | ((sfn & 1) << 7) | int(da)
    w234 = _w234(dtheta, tau8, e_hi, pg, pu) if da else [0, 0, 0]
    return [w0, w1] + w234 + [int(w5) & M32] + nutzworte([int(x) for x in nutz] if da else [])


def w5_ra(timing, verloren=0):
    """sechstes Kopfwort des Pakets Typ 12 (c3_naht.md §0 Nr. 6, §10 Nr. 3): {rach_timing[31:16] (s16), 9'd0, verloren[6:4], 4'd0}"""
    return ((int(timing) & 0xFFFF) << 16) | ((int(verloren) & 7) << 4)


def _ng_sync(regs):
    """NG_SYNC (0x154) des Laufs → (Wert vor dem ersten Abtastwert, [(t_abs, geschriebenes Wort)]). regs["ng_sync"] = Zahl,
    Verlauf oder Liste der Schreibzugriffe [(t_abs, Wort)]; Vorgabe ist der Rücksetzwert. Schreibzugriffe bis t_abs 0
    gelten vor dem ersten Abtastwert; ein Wort mit [31] = 1 ist dort ohne Wirkung (noch keine Suche), später der Puls
    ng_sync_neu."""
    v = regs.get("ng_sync", NG_SYNC_RESET)
    if isinstance(v, Verlauf):
        w0, aend = int(v.anfang), [(int(t), int(w)) for t, w in v.aend]
    elif isinstance(v, (list, tuple)):
        w0, aend = NG_SYNC_RESET, sorted(((int(t), int(w)) for t, w in v), key=lambda x: x[0])
    else:
        w0, aend = int(v), []
    spaeter = []
    for t, w in aend:
        if t <= 0:
            w0 = w
        else:
            spaeter.append((t, w))
    return w0 & 0x00013F1F, spaeter


class _Sucher:
    """hnap_sync als Festkommamodell für die Aufträge von ng_slotctl: hnap_fxp.sync.Sync am Ringpuffer von
    hnap_fxp.rx_frontend.Frontend (fpga/model, nur gelesen). i, q: Listen ganzer Zahlen s16 über t_abs; thr_reg =
    Register SYNC_THR ([15:0] S0, [31:16] S1; Schwellen ⌊√(Kode·2^26)⌋, die Rücksetzcodes geben die Konstanten des
    Modells – ng_core.v, fpga_ng/rtl/hnap_core.v:22)."""

    def __init__(self, i, q, thr_reg=SYNC_THR_RESET):
        from hnap_fxp import rx_frontend
        from hnap_fxp import sync as fsync
        cd, cs = int(thr_reg) & 0xFFFF, (int(thr_reg) >> 16) & 0xFFFF
        td = fsync.THR_DET if cd == 32113 else math.isqrt(cd << 26)
        ts = fsync.THR_SYNC if cs == 23593 else math.isqrt(cs << 26)
        self.fe = rx_frontend.Frontend(td, ts)
        self.i, self.q = i, q
        self.n_ausw = 0

    def suche(self, start_n, lim_n, t_ende):
        """Suche nach sy_start (hnap_sync.v:13-21): Zustand SEEK, erste Auswertung beim Index start_n (Fenster start_n − 63
        … start_n), danach wie sync.py; Auswertungen nur bis lim_n (None: ohne Grenze), höchstens bis zum Stromende t_ende.
        → dict(s = Akzeptanzindex | None, roh = Frequenzwort der Suche (u32, ungefiltert), e0 = Energie des letzten
        SEEK-Fensters (sy_rssi_e), det = [Index je SEEK-Detektion], s1fehl = [Index je S1-Reihe ohne Akquisition], n_letzt =
        Index der letzten Auswertung, offen = das Stromende kam vor dem Ende der Suche)"""
        fe, sy, i, q = self.fe, self.fe.sync, self.i, self.q
        sy.reset()
        sy.timer = 63                                     # der nächste step() wertet aus (erste Auswertung bei start_n)
        ende = t_ende if lim_n is None else min(int(lim_n), t_ende)
        offen = lim_n is None or int(lim_n) > t_ende
        det, s1f, n_letzt = [], [], start_n
        if start_n - 63 < 0 or start_n > ende:
            return dict(s=None, roh=0, e0=sy.e0, det=det, s1fehl=s1f, n_letzt=start_n, offen=True)
        for nn in range(start_n - 63, start_n):
            fe.write(nn, i[nn], q[nn])
        for nn in range(start_n, ende + 1):
            fe.write(nn, i[nn], q[nn])
            ev = sy.step(nn)
            if ev is None:
                continue
            self.n_ausw += 1
            n_letzt = nn
            if ev["ev"] == "detect":
                det.append(nn)
            elif ev["ev"] == "s1":
                if ev["acq"]:
                    return dict(s=nn, roh=sy.acq["dtheta"] & M32, e0=sy.e0, det=det, s1fehl=s1f, n_letzt=nn, offen=False)
                if ev["reset"]:
                    s1f.append(nn)
        return dict(s=None, roh=0, e0=sy.e0, det=det, s1fehl=s1f, n_letzt=n_letzt, offen=offen)


def _c3_raster(i, q, rolle, regs, cps=128):
    """Stufe 2 (Kopf, Abschnitt „Stand C3“): Symbolraster und Synchronisation einer Rolle – ng_slotctl nach
    ng/sim/sync_ablauf.py am Detektor _Sucher (oder an der Mitschrift regs["sync_stim"]). → dict(sym [(t, basis,
    rahmen, sf, sym)], akq [dict(t, s, roh, cfo, e0, filt, b48, zustand, angenommen, epoche, ra, fertig)], ra [dict(t,
    n0, rahmen, timing, cfo, vorw)], gewinn [t], verlust [t], ereignisse, zst (Register und Zähler am Ende), verzug,
    eigen, offen). cfo der Neusuche ist hier noch ungefiltert (fertig = False); das Filter rechnet der Aufrufer."""
    import sync_ablauf as sa
    c = _cps(cps)
    n = len(i)
    w0, schreib = _ng_sync(regs)
    rx_off = (int(regs.get("rx0", 17)) - 34 * SYM) if rolle == "bs" else 0
    m = sa.Ablauf(rolle=rolle, halt=w0 & 31, fenster=(w0 >> 8) & 63, ra_vorw=(w0 >> 16) & 1, rx_en=1, rx_offset=rx_off)
    ext = []
    for t, w in schreib:
        ext.append((t, "reg", (w & 31, (w >> 8) & 63, (w >> 16) & 1)))
        if (w >> 31) & 1:
            ext.append((t, "neu", ()))
    stim = regs.get("sync_stim")
    eigen = stim is None
    for x in (stim or []):
        op, t, a = x[0], int(x[1]), tuple(x[2]) if len(x) > 2 else ()
        if op not in ("akq", "ende", "det", "s1fehl", "neu", "reg", "ktx", "lauf"):
            raise ValueError("sync_stim: Stimulus %r wird nicht nachgebildet" % (op,))
        ext.append((t, op, a))
    ext.sort(key=lambda x: x[0])
    verzug = int(regs.get("sync_verzug", math.ceil(T_SYNC_MELD / c)))
    sucher = _Sucher([int(v) for v in i], [int(v) for v in q], regs.get("sync_thr", SYNC_THR_RESET)) if eigen else None
    syms, akqs, ras, gewinn, verluste, alle, gespielt = [], [], [], [], [], [], []
    z = dict(such=None, erg=None, offen=False)

    def zaehle(bis):
        """SEEK-Detektionen und S1-Reihen ohne Akquisition der laufenden Suche bis zur Zeit bis an den Ablauf (cnt_sy[3], [4])"""
        e_ = z["erg"]
        if e_ is None:
            return
        for name, f in (("det", m.det), ("s1fehl", m.s1fehl)):
            rest = []
            for nn in e_[name]:
                if nn + verzug <= bis:
                    f()
                    gespielt.append((name, m.t, ()))
                else:
                    rest.append(nn)
            e_[name] = rest

    def sammle():
        """Ereignisse des Ablaufs einsammeln; → True, wenn ein neuer Suchauftrag (sy_start) dabei war"""
        start = None
        for ev in m.ereignisse:
            alle.append(ev)
            a = ev[0]
            if a == "sym":
                syms.append(ev[1:])
            elif a == "start":
                start = ev
            elif a == "stop":
                start = None
                z["such"], z["erg"] = None, None
            elif a == "ra":
                ras.append(dict(t=ev[1], n0=ev[2], rahmen=ev[3], timing=ev[4], cfo=ev[5], vorw=m.ra_vorw))
            elif a == "gewinn":
                gewinn.append(ev[1])
            elif a == "verlust":
                verluste.append(ev[1])
        del m.ereignisse[:]
        if start is None:
            return False
        zaehle(start[1])                                  # die abgelöste Suche zählt bis hierher
        z["such"] = dict(t=start[1], start_n=start[2], lim_n=start[4] if start[3] else None, filt=int(start[5]),
                         b48=start[1] if start[3] else None)
        z["erg"] = None
        return True

    def akq(s, cfo, e0, wirk, filt, b48):
        rec = dict(t=m.t, s=int(s) & M32, roh=int(cfo) & M32, cfo=int(cfo) & M32, e0=int(e0), filt=int(filt), b48=b48,
                   zustand=m.z, fertig=not filt)
        m.akq(s, cfo, e0, wirk)
        rec.update(angenommen=any(x[0] == "akq" for x in m.ereignisse), epoche=any(x[0] == "epoche" for x in m.ereignisse),
                   ra=any(x[0] == "ra" for x in m.ereignisse), wirk=m.t + 1 if wirk is None else wirk)
        akqs.append(rec)
        gespielt.append(("akq", m.t, rec))

    t_ende = n - 1
    ie = 0
    while m.t < t_ende:
        if eigen and z["such"] is not None and z["erg"] is None:
            e_ = sucher.suche(z["such"]["start_n"], z["such"]["lim_n"], t_ende)
            e_["t_meld"] = (e_["s"] + verzug) if e_["s"] is not None else (None if e_["offen"] else e_["n_letzt"] + verzug)
            z["erg"] = e_
        ziel, art = t_ende, None
        if ie < len(ext) and ext[ie][0] <= ziel:
            ziel, art = max(ext[ie][0], m.t), "ext"
        e_ = z["erg"]
        if e_ is not None and e_["t_meld"] is not None and e_["t_meld"] <= ziel:
            ziel, art = max(e_["t_meld"], m.t), "erg"
        m.lauf(ziel, halt_bei=("start", "stop"))
        if sammle() or m.t < ziel:
            continue                                      # neuer Suchauftrag vor dem Ziel: erst dessen Ergebnis rechnen
        if art == "erg":
            such = z["such"]
            zaehle(1 << 62)
            z["such"], z["erg"] = None, None
            if e_["s"] is not None:
                akq(e_["s"], e_["roh"], e_["e0"], None, such["filt"], such["b48"])
            else:
                m.ende()
                gespielt.append(("ende", m.t, ()))
            sammle()
        elif art == "ext":
            _, op, a = ext[ie]
            ie += 1
            if op == "akq":
                akq(a[0], a[1], a[2], a[3] if len(a) > 3 else None, 0, None)
            elif op != "lauf":
                sa.wende_an(m, op, m.t, a)
                if op in ("ende", "det", "s1fehl"):
                    gespielt.append((op, m.t, ()))
            sammle()
    zaehle(t_ende)
    sammle()
    zst = m.zustand()
    zst.update(n_ra=m.n_ra, n_sym=m.n_sym, n_gewinn=m.n_gewinn, n_epoche=m.n_epoche)
    e_ = z["erg"]
    return dict(sym=syms, akq=akqs, ra=ras, gewinn=gewinn, verlust=verluste, ereignisse=alle, zst=zst, verzug=verzug,
                eigen=eigen, offen=bool(eigen and z["such"] is not None and
                                        (e_ is None or e_["t_meld"] is None or e_["t_meld"] > t_ende)),
                n_ausw=sucher.n_ausw if eigen else 0, gespielt=gespielt)


def _sync_ergebnis(R, cfo=None, cfo_roh=None):
    """Feld sync des Ergebnisses (Kopf, Abschnitt „Stand C3“) aus dem Raster R von _c3_raster; cfo, cfo_roh: am UE die
    gefilterten Werte aus dem Durchlauf der Aufträge (sonst die des Ablaufs)"""
    s = dict(R["zst"])
    if cfo is not None:
        s.update(sync_cfo=cfo & M32, sync_cfo_roh=cfo_roh & M32)
    # stim: die Pulse von hnap_sync dieses Laufs im Format von regs["sync_stim"] (akq mit dem Frequenzwort, wie hnap_sync es
    # meldet – am UE hinter dem CFO-Filter): derselbe Lauf lässt sich damit ohne Detektor nachspielen
    stim = [(op, t, (a["s"], a["cfo"], a["e0"], a["wirk"]) if op == "akq" else ()) for op, t, a in R["gespielt"]]
    s.update(verzug=R["verzug"], eigen=R["eigen"], offen=R["offen"], akq=R["akq"], ereignisse=R["ereignisse"],
             gewinn=R["gewinn"], verlust=R["verlust"], stim=stim)
    return s


def _schalter(regs, name, bit):
    """NG_CFG.harq_en (Bit 5) bzw. .ton_en (Bit 6) des Laufs: regs[name], sonst das Bit des letzten NG_CFG-Werts;
    ohne sw_en immer 0 (c2_naht.md §1 Nr. 1)"""
    if not _sw_en(regs):
        return 0
    if name in regs:
        return int(regs[name]) & 1
    v = regs.get("ng_cfg", 0)
    if isinstance(v, Verlauf):
        v = v.aend[-1][1] if v.aend else v.anfang
    return (int(v) >> bit) & 1


_TF = []


def _tf():
    """ng/sim/ton_fest.py, erst beim ersten Tonsymbol geladen (ohne ton_en hängt dieses Modell nicht an der Datei)"""
    if not _TF:
        import ton_fest
        _TF.append(ton_fest)
    return _TF[0]


def ton_paket(frame, sfn, symbol, nutz=None, e_hi=0, verloren=0):
    """Paket 0xA7 Typ 8 „Ton“ (c2_naht.md §7.7): nutz = 52 Byte nach ton_fest E-T10 (Maske, Pegel, Rauschbezug);
    nutz = None: Fenster verloren (len 0, W3 = 0). W1.slot = Tonsymbol (0 T1, 1 T2), W1.durchlaeufe = Zahl der
    erkannten Töne, crc_ok = mindestens einer."""
    assert (nutz is None) == (verloren != 0) and (nutz is None or len(nutz) == TON_BYTES)
    n_ton = 0 if nutz is None else sum(bin(int(x) & 255).count("1") for x in nutz[:6])
    w0 = (0xA7 << 24) | (PT_TON << 20) | (0 if nutz is None else TON_BYTES)
    w1 = ((frame & 0xFFFF) << 16) | ((sfn & 7) << 13) | ((symbol & 3) << 11) | (int(n_ton > 0) << 8) | ((sfn & 1) << 7) | \
        (n_ton & 63)
    w3 = 0 if nutz is None else (int(e_hi) & 0xFFFF)
    return [w0, w1, 0, w3, 0, w5_wort(verloren=verloren)] + nutzworte(nutz or [])


def _harq_clr(regs):
    """Zeitpunkte der Pulse ng_harq_clr: regs["ng_harq"] = [(t_abs, Wort)] (Schreibzugriffe NG_HARQ, [31] = clr) oder [t_abs]"""
    aus = []
    for x in regs.get("ng_harq", []):
        if isinstance(x, (tuple, list)):
            if (int(x[1]) >> 31) & 1:
                aus.append(float(x[0]))
        else:
            aus.append(float(x))
    return aus


def kt_modell(art_k, art3_vor, qart_t1, qart_t2, frei=1):
    """ue_t2_akt (Klasse KT) für den Steuerbereich von DL K + 1 aus den eigenen Schlitzsätzen (c2_naht.md §2.3, §2.5,
    §3.2): das UE fordert für T2 von UL K die PTT an, wenn seine Quittungsart am Punkt P von T2 E oder B ist und S ≠ ∅
    – S = mit der EK zugeteilte Schlitze D0 … D2 von DL K (art_k[q] = 1; D0, D1 nicht, wenn die Art am Punkt P von T1
    F war: dann sind sie dort gemeldet) und D3 von DL K − 1 (art3_vor = 1). frei = tx_enable und Sendezeitbasis."""
    s_ = [art_k[0] == 1 and qart_t1 != 2, art_k[1] == 1 and qart_t1 != 2, art_k[2] == 1, art3_vor == 1]
    return int(bool(frei) and qart_t2 in (0, 1) and any(s_))


class _Harq:
    """Zustand der Wiederholung im PL (c2_naht.md §5.1, §5.3): je DL-Prozess des UE die Merker b (bekannt), n (NDI),
    g (gilt) von ng_rx_ctl; je Pufferplatz der Sendungszähler s (2 bit, sättigt bei 3) und der Puffer von ng_ldpc_dec
    als (Stufe, ldpc_fest.Zustand) – ein Platz, der seit dem Rücksetzen unbenutzt ist oder zuletzt eine andere Stufe
    hatte, beginnt auch bei job_neu = 0 leer (ng_ldpc_dec.v:23-24). komb zählt die Pulse cnt_komb."""

    def __init__(self):
        self.komb = 0
        self.rst()

    def rst(self):
        """rst von ng_rx_ctl und ng_ldpc_dec (ng_rst): Merker, Zähler und alle Pufferplätze leer"""
        self.b, self.n, self.g, self.s = [0] * 8, [0] * 8, [0] * 8, [0] * 8
        self.platz = [None] * 8

    def clr(self):
        """Puls ng_harq_clr (NG_HARQ[31]): alle Prozesse unbekannt"""
        self.b, self.g = [0] * 8, [0] * 8

    def st(self):
        """ng_harq_st[23:0] = {g[7:0], b[7:0], n[7:0]} (NG_HARQ: [7:0] ndi, [15:8] bekannt, [23:16] gilt)"""
        return sum((self.g[p] << (16 + p)) | (self.b[p] << (8 + p)) | (self.n[p] << p) for p in range(8))

    def entscheid(self, p, d):
        """UE, Schlitz mit art 1 in J_ENT: Wechsel = ¬b[p] ∨ n[p] ≠ d → n[p] ← d, b[p] ← 1, g[p] ← 0"""
        w = (not self.b[p]) or self.n[p] != d
        if w:
            self.n[p], self.b[p], self.g[p] = int(d), 1, 0
        return bool(w)

    def neu_ue(self, art, p):
        """dj_neu am UE: art 2 immer neu, sonst ¬g[p]"""
        return 1 if art == 2 else int(not self.g[p])

    def sendungen(self, platz, neu):
        """W5.sendungen, wie ein Dekodierauftrag es jetzt trüge (ohne Annahme: Verlustpaket)"""
        return 0 if neu else self.s[platz]

    def annahme(self, platz, neu, art=None):
        """Dekodierauftrag angenommen (dj_valid & dj_ready) → W5.sendungen; Zähler, cnt_komb, am UE g (art 1/2)"""
        snd = 0 if neu else self.s[platz]
        self.s[platz] = 1 if neu else min(self.s[platz] + 1, 3)
        if not neu:
            self.komb += 1
        if art == 1:
            self.g[platz] = 1
        elif art == 2:
            self.g[platz] = 0
        return snd

    def abgelehnt(self, platz, art=None):
        """Dekodierauftrag nach der Annahme vom Decoder abgelehnt (dj_err, Verlust 4; C2-Naht §5.3, E3 von ng_rx_ctl.v):
        am UE (art 1) wird g des Platzes wieder 0 – der Decoder hat den Platz nicht angefasst, die nächste Sendung soll
        nicht über fremdem Inhalt kombinieren. Zähler s und cnt_komb bleiben wie bei der Annahme (C2.14)."""
        if art == 1:
            self.g[platz] = 0

    def dekodiere(self, platz, stufe, soft, rv, neu):
        """Sendung in den Puffer des Platzes und dekodieren (ldpc_fest.Zustand, FEST) → (Bytes, Durchläufe, Merker,
        frisch = der Decoder begann den Platz leer)"""
        pl = self.platz[platz]
        frisch = bool(neu) or pl is None or pl[0] != stufe
        if frisch:
            pl = (stufe, lf.Zustand(sf.kode(stufe), lf.FEST))
            self.platz[platz] = pl
        pl[1].sendung(np.asarray(soft).astype(lf.FEST.typ), rv, frisch)
        bits, its, merker, _ = pl[1].dekodiere()
        d = [int(v) for v in lf.bits_zu_bytes(bits)[0][:LEN[stufe]]]
        return d, int(its[0]), int(merker[0]), frisch


def _ue_harq(schl, regs, c):
    """UE mit harq_en = 1 (c2_naht.md §5.3, Kopf „Stand C2“): Entscheidung je angeordnetem Schlitz zur Annahmezeit seines
    Auftrags, Dekodieraufträge in Schlitzfolge mit einem Puffer je Platz, dazwischen NG_HARQ.clr und ng_rst nach der
    Zeit. Ergänzt je Schlitz neu_dj, platz_dj, sendungen, harq_st und – wenn dekodiert – bytes, its, merker, crc_ok,
    frisch. → _Harq (Endzustand)"""
    H = _Harq()
    ext = sorted([(float(t), "rst") for t in regs.get("ng_rst", [])] + [(t, "clr") for t in _harq_clr(regs)])
    ents = [s for s in schl if s["empfang"]]
    ie, ix = [0], [0]

    def dekodiert(s):
        return bool(s.get("vollst")) and s["verloren"] in (VERL_GUELTIG, VERL_DEKODER)

    def bis(t):
        """Ereignisse bis zur Zeit t in ihrer Folge: clr/rst und die Entscheidungen (J_ENT) der Schlitze"""
        while True:
            te = ents[ie[0]]["t_acc"] if ie[0] < len(ents) else None
            tx = ext[ix[0]][0] if ix[0] < len(ext) else None
            if tx is not None and tx <= t and (te is None or tx <= te):
                (H.rst if ext[ix[0]][1] == "rst" else H.clr)()
                ix[0] += 1
            elif te is not None and te <= t:
                x = ents[ie[0]]
                ie[0] += 1
                x["wechsel"] = H.entscheid(x["platz"], x["ndi"]) if x["art"] == 1 else False
                x["unsicher"] |= any(abs(e[0] - x["t_acc"]) <= UNS_KTX for e in ext)
                if not dekodiert(x):
                    # ohne Dekodierauftrag (Verlust 1–3): Kopffelder, wie der Auftrag sie gehabt hätte; g, s bleiben
                    neu = H.neu_ue(x["art"], x["platz"])
                    x.update(neu_dj=neu, platz_dj=x["platz"], sendungen=H.sendungen(x["platz"], neu), harq_st=H.st())
            else:
                return

    t_frei = -1e30
    for s in schl:
        if not (s["empfang"] and dekodiert(s)):
            continue
        t_dj = max(s["n0"] + BEDARF + T_SOFT[stufen.STUFEN[s["stufe"]][1]] / c, t_frei)
        bis(t_dj)
        p = s["platz"]
        neu = H.neu_ue(s["art"], p)
        snd = H.annahme(p, neu, s["art"])
        s.update(neu_dj=neu, platz_dj=p, sendungen=snd, t_dj=t_dj)
        s["unsicher"] |= any(abs(e[0] - t_dj) <= 2 * UNS_KTX for e in ext) or any(
            x is not s and x["platz"] == p and abs(x["t_acc"] - t_dj) <= 2 * UNS_KTX for x in ents)
        if s["verloren"] == VERL_GUELTIG:
            d, its, merker, frisch = H.dekodiere(p, s["stufe"], s["soft"], s["rv"], neu)
            s.update(bytes=d, its=its, merker=merker, crc_ok=crc_ok16(d), frisch=frisch)
            t_frei = t_dj + (_t_dekoder(s["stufe"], its) + T_PACK) / c
        else:
            H.abgelehnt(p, s["art"])                            # Verlust 4: E3 (C2-Naht §5.3), nachgezogen in C2.14
        s["harq_st"] = H.st()
    bis(1e30)
    return H


def _bs_harq(i, q, schl, regs, n):
    """BS mit harq_en = 1 (c2_naht.md §5.3): Dekodieraufträge in Schlitzfolge mit rv, neu, platz aus RX_DESC, ein Puffer
    je Platz, Sendungszähler; Kontext n = 0 je Schlitz wie im Stand C1. Ergänzt je Schlitz vollst, neu_dj, platz_dj,
    sendungen und – wenn dekodiert – die Felder von ng_schlitze samt e_ref, frisch. → _Harq (Endzustand)"""
    H = _Harq()
    rst = sorted(float(t) for t in regs.get("ng_rst", []))
    ir = 0
    t13 = 13 * SYM + sf.CP - sf.RUECK
    for s in schl:
        if not s["empfang"]:
            continue
        n0 = s["n0"]
        s["vollst"] = n0 >= 0 and n0 + BEDARF <= n
        if not s["vollst"]:
            continue
        while ir < len(rst) and rst[ir] <= n0 + BEDARF:
            H.rst()
            ir += 1
        neu, platz = s["neu"], s["platz"]
        if s["verloren"] in (VERL_GUELTIG, VERL_DEKODER):
            snd = H.annahme(platz, neu)
        else:
            snd = H.sendungen(platz, neu)                       # Verlustpaket: wie der Auftrag es gehabt hätte
        s.update(neu_dj=neu, platz_dj=platz, sendungen=snd)
        if s["verloren"] == VERL_GUELTIG:
            Z = sf.empfange(i[None, n0:n0 + BEDARF], q[None, n0:n0 + BEDARF], 0, stufen.STUFEN[s["stufe"]][1],
                            sf.Kontext(1), mitteln=0, sh_max=2, gerade=1, komplex=1)
            d, its, merker, frisch = H.dekodiere(platz, s["stufe"], Z["soft"][0], s["rv"], neu)
            s.update(bytes=d, its=its, merker=merker, crc_ok=crc_ok16(d), tau8=int(Z["tau8"][0]),
                     dtheta=int(Z["dtheta"][0]), pg=int(Z["PG"][0]), pu=int(Z["PU"][0]), e_hi=_energie(i, q, n0 + t13),
                     e_ref=int(Z["e"][0, 0]), frisch=frisch)
    return H


def _t_dekoder(stufe, its):
    """geschätzte Takte des Decoders (Kopf von ng_ldpc_dec.v: Vorlauf + 93 + N + I·X + Ausgabe, X aus 20 Durchläufen)"""
    P, N, vor, t20 = LDPC_TAKTE[stufe]
    aus = LEN[stufe] * (24 // P + 1)
    return vor + 93 + N + its * (t20 - vor - 93 - N - aus) / 20.0 + aus


def tafel_dl_c1(sfn, sym):
    w = SYMTAB2[(1 if sfn == 0 else 0) * 64 + sym]
    return dict(typ=(w >> 8) & 15, slot=(w >> 6) & 3, pilot=(w >> 5) & 1, pn=(w >> 4) & 1, first=(w >> 3) & 1,
                last=(w >> 2) & 1, art=w & 3)


class UeAltC1(UeAlt):
    """alter Empfang des UE mit der Tafel symtab_ng2 (sw_en = 1): die Ablaufsteuerung je Symbol von
    ue_modell.UeRxNG._symbol mit einer anderen Tafel (Pilotbit, DLCTRL, Sync-Info), dazu die Mitschrift von UeAlt.
    Die Art-1-Einträge haben pilot = 0 und lösen keinen Kanal aus (c1_naht.md §1 Nr. 2: wie LEER); DL 0, 1, 3 tragen für
    den alten Frequenzregler keine Piloten mehr (Plan §7 Nr. 12). Mit tafel = ue_modell.tafel_dl rechnet die Klasse
    wie UeAlt (Selbsttest)."""

    def __init__(self, tafel=None):
        UeAlt.__init__(self)
        self.tafel = tafel or tafel_dl_c1

    def _symbol(self, n):
        nk = len(self.kan)
        sym, sf_ = self.rx_sym, self.rx_sf
        e = self.tafel(sf_, sym)
        pilot = bool(e["pilot"])
        cells, info = self.fe.symbol(self.ctx, n, pilot)
        self.grid[sym] = cells
        self.sym_log.append((sf_, sym, int(pilot), self.ctx.dtheta, n))
        if e["typ"] == 3 and e["last"]:                       # DLCTRL, letztes Symbol (gibt es in symtab_ng2 nicht)
            res = rx_backend.rx_channel(self.grid, "dlctrl", compat=self.compat, userid=self.userid)
            self.kan.append(("dlctrl", sf_, bool(res["crc_ok"]), list(res["dec"]), n))
        elif e["typ"] == 7 and e["last"]:                     # SYNCINFO
            res = rx_backend.rx_channel(self.grid, "syncinfo", compat=self.compat)
            self.kan.append(("syncinfo", sf_, bool(res["crc_ok"]), list(res["dec"]), n))
        self.next_end = n + um.SYMLEN
        self.rx_sym = sym + 1
        if sf_ == 0 and self.rx_sym == 48:                    # Sync-Folge kommt: Reset, neue Suche
            self.prev_cfo = self.ctx.dtheta
            self.synced = False
            self.fe.sync.reset()
            self.fe.sync.timer = um.SYMLEN
        if self.rx_sym >= 64:
            self.rx_sym = 0
            self.rx_sf = (sf_ + 1) % 8
        if len(self.kan) > nk:
            art, sfn, ok, dec, nn = self.kan[-1]
            self.kanal.append(dict(art=art, sf=sfn, crc_ok=ok, plain=crc.descramble(list(dec)), n=nn,
                                   isym=len(self.sym_log) - 1, akq=len(self.akq) - 1))


def w5_wort(kennung=0, prozess=0, neu=0, sendungen=0, platz=0, verloren=0, maske=0):
    """sechstes Kopfwort der Pakete 0xA7 (ng_regs.yaml rxq_ng.w5, c1_naht.md §7.5)"""
    return (((int(kennung) & 0xFFFF) << 16) | ((int(prozess) & 7) << 13) | ((int(neu) & 1) << 12) |
            ((int(sendungen) & 3) << 10) | ((int(platz) & 7) << 7) | ((int(verloren) & 7) << 4) | (int(maske) & 7))


def _w234(dtheta, tau8, e_hi, pg, pu):
    sh = max(0, (int(pg) | int(pu)).bit_length() - 16)
    return [int(dtheta) & M32, ((int(tau8) & 0xFFFF) << 16) | (int(e_hi) & 0xFFFF),
            (((int(pg) >> sh) & 0xFFFF) << 16) | ((int(pu) >> sh) & 0xFFFF)]


def a7_paket(typ, userid, stufe, frame, sfn, slot, rv, w5, crc_ok=False, merker=0, its=0, dtheta=0, tau8=0, e_hi=0,
             pg=0, pu=0, nutz=None):
    """Datenpaket 0xA7 (Typ 0, 1, 4): W0–W4 Feld für Feld wie 0xA6 (ng_paket), dazu W5; nutz = None: verlorener
    Schlitz (len 0, crc_ok = syn_ok = durchlaeufe = 0, W2–W4 = 0; c1_naht.md §7.5)"""
    ln = 0 if nutz is None else LEN[stufe]
    if nutz is not None:
        assert len(nutz) == ln
    else:
        crc_ok, merker, its = False, 0, 0
    w0 = (0xA7 << 24) | ((typ & 15) << 20) | ((userid & 15) << 16) | ((stufe & 15) << 12) | ln
    w1 = ((frame & 0xFFFF) << 16) | ((sfn & 7) << 13) | ((slot & 3) << 11) | ((rv & 3) << 9) | (int(crc_ok) << 8) | \
        ((sfn & 1) << 7) | (int(merker) << 6) | (int(its) & 63)
    w234 = [0, 0, 0] if nutz is None else _w234(dtheta, tau8, e_hi, pg, pu)
    return [w0, w1] + w234 + [int(w5) & M32] + nutzworte(nutz or [])


def sw_paket(frame, sfn, ek, maske, n_kand, treffer_b, verloren=0, dtheta=0, tau8=0, e_hi=0, pg=0, pu=0):
    """Paket 0xA7 Typ 10 (c1_naht.md §7.6, ng_regs.yaml rxq_c): je Treffer 8 Byte (steuer_fest.treffer_bytes)"""
    ln = len(treffer_b)
    assert ln % 8 == 0 and ln <= 40 and (verloren == 0 or ln == 0)
    w0 = (0xA7 << 24) | (PT_SW << 20) | ln
    w1 = ((frame & 0xFFFF) << 16) | ((sfn & 7) << 13) | (int(ln > 0) << 8) | ((sfn & 1) << 7) | (int(n_kand) & 63)
    w234 = [0, 0, 0] if verloren else _w234(dtheta, tau8, e_hi, pg, pu)
    return [w0, w1] + w234 + [w5_wort(kennung=ek, verloren=verloren, maske=maske)] + nutzworte(treffer_b)


def steuer_saetze(E, sfn, b=0, harq_en=0):
    """Schlitzsätze und ue_dlctrl aus den angenommenen Treffern (c1_naht.md §5.3) → (satz[4], ue_dlctrl).
    satz[k] = None (kein Empfang) oder dict(art 1 EK | 2 Rundsendung/Anmeldeantwort, stufe, rv, prozess, kennung, kand,
    block, platz, neu). Ein Treffer teilt Schlitz k zu, wenn R = 0, Maskenbit k gesetzt und Stufe ≠ 15; der erste solche
    Treffer in Kandidatenfolge gilt (ENTSCHEIDUNG, Kopf). Felder platz, neu des Satzes: Stand C1 (harq_en = 0) platz 0,
    neu 1; mit harq_en = 1 platz = Prozess, neu = NDI-Bit des Schlitzes (Nutzbit n[4 + k] = block[20 + k];
    c2_naht.md §5.2)."""
    satz = [None] * 4
    ul = 0
    for c in range(5):
        if not E["ang"][b, c]:
            continue
        blk, kart = int(E["block"][b, c]), int(E["art"][b, c])
        r, msk = (blk >> 35) & 1, (blk >> 31) & 15
        if r:
            if kart == 0:
                ul |= msk
            continue
        stufe = (blk >> 27) & 15
        if stufe == 15:
            continue
        for k in range(4):
            if (msk >> k) & 1 and satz[k] is None:
                proz = (((blk >> 24) & 7) + bin(msk & ((1 << k) - 1)).count("1")) % 8
                satz[k] = dict(art=1 if kart == 0 else 2, stufe=stufe, rv=RV_FOLGE[(blk >> 18) & 3], prozess=proz,
                               kennung=int(E["kenn"][b, c]), kand=c, block=blk, kennungsart=kart,
                               platz=proz if harq_en else 0, neu=((blk >> (20 + k)) & 1) if harq_en else 1)
    dlc = sum((s["art"] if s else 0) << (2 * k) for k, s in enumerate(satz)) | (ul << 8) | (1 << 16) | ((sfn & 7) << 24)
    return satz, dlc


def _energie(i, q, t0):
    """E[37:22] der 64 Rohwerte ab t0 (Fenster eines Symbols: t0 = n0 + 68·d + 2)"""
    e = int((i[t0:t0 + 64] ** 2 + q[t0:t0 + 64] ** 2).sum())
    return (e >> 22) & 0xFFFF


def _dekodiere(stufe, soft, rv):
    """LDPC wie schlitz_fest.dekodiere, aber mit der Redundanzversion rv einer ersten Sendung (job_neu = 1)"""
    if rv == 0:
        return sf.dekodiere(stufe, soft)
    kd = sf.kode(stufe)
    par = lf.FEST
    puf = kd.neuer_puffer(soft.shape[0], par)
    kd.addiere(puf, soft.astype(par.typ), rv, par)
    bits, its, merker, _ = kd.dekodiere(kd.start(puf, par), kd.maske([rv]), par)
    return bits, its, merker


def _mische(listen, feld="zeit"):
    """Pakete mehrerer Erzeuger nach geschätzter Zeit mischen; die Folge jedes Erzeugers bleibt (exakt) erhalten"""
    aus, pos = [], [0] * len(listen)
    zeit = [[p[feld] for p in L] for L in listen]
    for L, z in zip(listen, zeit):                    # je Erzeuger nicht fallend (ein Decoder, ein Paketbau)
        for j in range(1, len(z)):
            z[j] = max(z[j], z[j - 1])
    while True:
        best = None
        for e, L in enumerate(listen):
            if pos[e] < len(L) and (best is None or zeit[e][pos[e]] < zeit[best][pos[best]]):
                best = e
        if best is None:
            return aus
        aus.append(listen[best][pos[best]])
        pos[best] += 1


def ue_empfang_c1(i, q, regs=None, cps=128):
    """Endgerät mit NG_CFG.sw_en = 1 (Kopf, Abschnitt „Stand C1“). → dict wie ue_empfang, dazu c, c_sw, c_daten, steuer"""
    import steuer_fest as swf
    regs = dict(regs or {})
    i = np.asarray(i, dtype=np.int64)
    q = np.asarray(q, dtype=np.int64)
    n_strom = len(i)
    ng_ue_id = _verlauf(regs.get("ng_ue_id", 0))
    u2 = _verlauf(regs.get("u2_akt", 0))
    t2 = _verlauf(regs.get("t2_akt", 0))                    # C2: Pegel ue_t2_akt (Klasse KT)
    # C2: ohne den Pegel t2_akt leitet das Modell die Klasse KT selbst ab, wenn ton_en gilt und UE_TON bekannt ist
    ue_ton = _verlauf(regs.get("ue_ton", 0))
    kt_rechnen = bool(_schalter(regs, "ton_en", 6)) and "ue_ton" in regs
    tx_frei = _verlauf(regs.get("tx_frei", 1))
    v_p = SYM + int(regs.get("ptt_lead", 68)) + 1           # Punkt P liegt 68 + V Abtastwerte vor dem Sendebeginn
    arts = {}                                               # 8·Rahmen + sf → Art je Schlitz D0 … D3 des Steuerbereichs
    harq = _schalter(regs, "harq_en", 5)                    # C2: NG_CFG.harq_en
    maske_fest = dict(regs.get("maske", {}))
    verlust = dict(regs.get("verlust", {}))
    korr = int(regs.get("n0_korr", 0))
    c = _cps(cps)
    lat = int(LAT_UE_TAKTE // c)
    stufe = _stufe_c3(regs)                                 # C3: 0 Stand C2, 1 „T3“, 2 „Umschaltung“/„Abbau“ (Kopf)
    kode = "T3" if stufe >= 1 else "T2"
    t_kand = T_KAND_T3 if stufe >= 1 else T_KAND            # geschätzte Takte je Kandidat (ng_tbv bzw. Viterbi)
    R = None
    if stufe >= 2:
        # C3, Stufe 2: Symbolraster und Synchronisation von ng_slotctl (sync_ablauf.Ablauf am Detektor); kein alter
        # Empfang, also keine Pakete 0xA5. Ereignis im Abtastwert des Symbolbeginns cur_base: n = cur_base + 67, lat = 0.
        R = _c3_raster(i, q, "ue", regs, cps)
        lat = 0
        syms = [(sfn_, sym_, 0, 0, basis_ + 67) for (_, basis_, _, sfn_, sym_) in R["sym"]]
        fr = [rahmen_ for (_, _, rahmen_, _, _) in R["sym"]]
        alt = []
        gewinn = list(R["gewinn"])                          # ev_gain löscht den Empfangskontext (c3_naht.md §3.3)
        akq_l = R["akq"]
    else:
        u = UeAltC1()
        u.feed(zip([int(v) for v in i], [int(v) for v in q]))
        syms = u.sym_log
        frame, prev, fr = 0, None, []
        for s in syms:
            if prev is not None and prev == 7 and s[0] == 0:
                frame += 1
            prev = s[0]
            fr.append(frame)
        # ---- alte Pakete (in symtab_ng2 nur noch Sync-Info)
        alt = []
        for ch in u.kanal:
            a = u.akq[ch["akq"]]
            typ = 3 if ch["art"] == "dlctrl" else 2
            w3 = (a["rx_offset"] << 16) | ((a["e0"] >> 22) & 0xFFFF)
            w = a5_paket(typ, 0, ch["crc_ok"], fr[ch["isym"]], ch["sf"], 0, syms[ch["isym"]][3], w3, ch["plain"])
            alt.append(dict(magic=0xA5, worte=w, zeit=ch["n"] + 1, quelle="alt", art=ch["art"], frame=fr[ch["isym"]],
                            sf=ch["sf"]))
        # ---- Ereignisse am Kontextregister (c1_naht.md §6.1): Sync-Gewinn, NG_KTX, NG_KTX_ST.clr
        gewinn = []
        for j, a in enumerate(u.akq):
            n_vor = syms[a["nsym"] - 1][4] if a["nsym"] > 0 else None
            if j == 0 or n_vor is None or a["s"] - n_vor > SYNC_LUECKE:
                gewinn.append(a["s"])
        akq_l = u.akq
    tdl = tafel_dl_c4 if R is not None else tafel_dl_c1     # C3, Stufe 2: Tafel symtab_ng4
    u1 = _verlauf(regs.get("u1_akt", 0))                    # C3: Pegel ue_u1_akt (das UE sendet U1; c3_naht.md §4.1)
    ext = [(int(t), 0, "g", 0) for t in gewinn]
    ext += [(int(t), 1, "w", int(v)) for t, v in regs.get("ng_ktx", [])]
    ext += [(int(t), 1, "c", int(v)) for t, v in regs.get("ng_ktx_st", []) if (int(v) >> 8) & 1]
    ext.sort()
    kx = dict(n=0, dth=0, cfr=0, cfi=0, sw=0)
    ep = [0]

    kx_hist = []                                            # C3: (Zeit, n, Δθ) nach jeder Änderung des Registers

    def anwenden(bis):
        while ep[0] < len(ext) and ext[ep[0]][0] <= bis:
            t, _, art, v = ext[ep[0]]
            if art == "g":
                kx["n"] = 0
            elif art == "w":
                kx.update(dth=s32(v), n=1, sw=1)
            else:
                kx.update(n=0, sw=1)
            ep[0] += 1
            kx_hist.append((t, kx["n"], kx["dth"]))

    def nah(t, d):
        return any(abs(e[0] - t) <= d for e in ext)

    def ktx_ein(dth0):
        k = sf.Kontext(1)
        if kx["n"] != 0:
            k.n[0], k.dtheta[0], k.cfr[0], k.cfi[0] = kx["n"], kx["dth"], kx["cfr"], kx["cfi"]
        else:
            k.dtheta[0] = dth0                              # Startwert SYNC_CFO (ng_sj_dtheta), cf = 0
        return k

    def kout(kz, fehl, kin, t=None):
        if kx["sw"]:
            return                                          # die Software hat während des Auftrags geschrieben
        if fehl in (VERL_FENSTER, VERL_STAU):
            kx.update(n=0, dth=s32(kin.dtheta[0]))          # gestörter Schlitz: kout_n = 0, Δθ des Auftrags
        else:
            kx.update(n=int(kz.n[0]), dth=s32(kz.dtheta[0]), cfr=int(kz.cfr[0]), cfi=int(kz.cfi[0]))
        if t is not None:
            kx_hist.append((t, kx["n"], kx["dth"]))

    def kx_bei(t):
        """C3: Kontextregister (n, Δθ) zur Zeit t – Stand nach allen Schreibzugriffen und kout mit Zeit ≤ t"""
        anwenden(t)
        for te, kn, kd in reversed(kx_hist):
            if te <= t:
                return kn, kd
        return 0, 0

    sc = dict(cfo=0, roh=0, j=0)

    def sync_cfo_bei(t):
        """C3, Stufe 2: sync_cfo von ng_slotctl zur Zeit t (Frequenzwort der letzten angenommenen Akquisition) = Startwert
        dth_ue eines Auftrags mit Kontext n = 0. Rechnet dabei das CFO-Filter der Neusuche nach (Kopf, „Stand C3“):
        prev = Δθ des Kontextregisters beim Ereignis (sf 0, sym 48), wenn n ≠ 0, sonst sync_cfo."""
        while sc["j"] < len(akq_l) and akq_l[sc["j"]]["t"] <= t:
            a = akq_l[sc["j"]]
            sc["j"] += 1
            if not a["fertig"]:
                kn, kd = kx_bei(a["b48"])
                pv = kd if kn else s32(sc["cfo"])
                a.update(prev=pv & M32, cfo=(pv + (((s32(a["roh"]) - pv) * CFO_FILT + (1 << 13)) >> 14)) & M32, fertig=True,
                         unsicher=nah(a["b48"], UNS))
            sc["roh"] = a["cfo"]
            if a["angenommen"]:
                sc["cfo"] = a["cfo"]
        return s32(sc["cfo"])

    schl, steuer_l, c_sw = [], [], []
    c_sb, sb_l, cnt_sb = [], [], [0, 0]                     # C3: Pakete Typ 11, Ereignisse Systemblock, Zähler gültig/ungültig
    satz_akt = None                                         # (sf, satz[4], t_sw) des zuletzt ausgewerteten Bereichs
    for k, (sfn, sym, pil, dth, n) in enumerate(syms):
        e = tdl(sfn, sym)
        if e["typ"] != T_NG_REF:
            continue
        n0 = n - 67 + korr
        t_ent = n - 67 + lat
        dth0 = s32(syms[k - 1][3]) if R is None else sync_cfo_bei(t_ent)
        if e["art"] == ART_SYSTEM:
            # ------------------------------------------------ C3: Systemblock (DL-SF0/49), Auftrag Form 2, Paket Typ 11
            v = int(ng_ue_id(t_ent))
            if not (v >> 18) & 1:
                continue                                    # ohne NG_UE_ID.sb_lesen ist der Eintrag wie LEER
            sb_ = dict(frame=fr[k], sf=sfn, sym=sym, n=n, n0=n0, dth0=dth0, t_ent=t_ent, verloren=0,
                       unsicher=ng_ue_id.nah(t_ent, UNS) or u1.nah(t_ent, UNS))
            fehl = int(verlust.get((fr[k], sfn, "sb"), 0))
            if "u1_akt" in regs:
                # „nicht hörbar“ folgt allein aus dem Pegel ue_u1_akt beim Ereignis (wie KTU aus ue_u2_akt/ue_t2_akt)
                fehl = VERL_NICHT_HOERBAR if int(u1(t_ent)) & 1 else (0 if fehl == VERL_NICHT_HOERBAR else fehl)
            nb = BEDARF_BLK[FORM_SB]
            sb_["vollst"] = n0 >= 0 and n0 + nb <= n_strom
            if fehl == VERL_NICHT_HOERBAR:
                # das UE sendet U1 von UL-SF0: kein Auftrag, Kontextregister unberührt, leeres Paket mit verloren 5
                anwenden(t_ent)
                sb_.update(verloren=fehl, ktx_n=kx["n"], ktx_dtheta=kx["dth"], ktx_aus_n=kx["n"], ktx_aus_dtheta=kx["dth"],
                           t_kout=t_ent)
                w = blk_paket(PT_SB, fr[k], sfn, None, w5=w5_wort(kennung=v & 0xFFFF, verloren=fehl))
                sb_["ek"] = v & 0xFFFF
                c_sb.append(dict(magic=0xA7, worte=w, zeit=t_ent + (2 + len(w)) * 2 / c, quelle="sw", typ=PT_SB,
                                 frame=fr[k], sf=sfn, n0=n0, verloren=fehl))
                sb_l.append(sb_)
                continue
            anwenden(t_ent)
            if fehl != VERL_AUFTRAG:
                kx["sw"] = 0
            kin = ktx_ein(dth0)
            sb_.update(ktx_n=int(kin.n[0]), ktx_dtheta=int(kin.dtheta[0]), vorw=int(kin.n[0] > 0))
            sb_["unsicher"] |= nah(t_ent, UNS_KTX)
            t_kout = n0 + nb + (T_SE + T_E1_BLK) / c
            Z = None
            if sb_["vollst"] and fehl != VERL_AUFTRAG:
                Z = sf.empfange(i[None, n0:n0 + nb], q[None, n0:n0 + nb], 0, 2, kin, mitteln=0, sh_max=2, form=FORM_SB)
            anwenden(t_kout)
            sb_["unsicher"] |= nah(t_kout, UNS_F1)
            if Z is not None:
                kout(Z["ktx"], fehl, kin, t_kout)
            sb_.update(verloren=fehl, t_kout=t_kout, ktx_aus_n=kx["n"], ktx_aus_dtheta=kx["dth"])
            if sb_["vollst"]:
                ek = int(ng_ue_id(t_kout)) & 0xFFFF
                sb_["unsicher"] |= ng_ue_id.nah(t_kout, UNS_F1)
                if fehl == 0:
                    Bk = swf.empfang_block(Z["soft"], swf.BLOCKART_FORM[FORM_SB])
                    nutz = [int(x) for x in Bk["nutzbytes"][0]]
                    gut = bool(Bk["gueltig"][0])
                    cnt_sb[0 if gut else 1] += 1
                    e_hi = _energie(i, q, n0 + SYM * BLK_N[FORM_SB] + sf.CP - sf.RUECK)
                    w = blk_paket(PT_SB, fr[k], sfn, nutz, gut, w5_wort(kennung=ek), Z["dtheta"][0], Z["tau8"][0], e_hi,
                                  Z["PG"][0], Z["PU"][0])
                    sb_.update(gueltig=gut, crc_ok=bool(Bk["crc_ok"][0]), null=bool(Bk["null"][0]), block=int(Bk["block"][0]),
                               nutz=nutz, soft=Z["soft"][0], tau8=int(Z["tau8"][0]), dtheta=int(Z["dtheta"][0]),
                               verloren_grob=int(Z["verloren"][0]), x0_sat=int(Z["x0_sat"][0]), a=int(Z["a"][0]))
                else:
                    w = blk_paket(PT_SB, fr[k], sfn, None, w5=w5_wort(kennung=ek, verloren=fehl))
                sb_["ek"] = ek
                c_sb.append(dict(magic=0xA7, worte=w, zeit=t_kout + (T_BLK[FORM_SB] if fehl == 0 else 0) / c + (2 + len(w)) * 2 / c,
                                 quelle="sw", typ=PT_SB, frame=fr[k], sf=sfn, n0=n0, verloren=fehl))
            sb_l.append(sb_)
            continue
        if e["art"] == ART_STEUER:
            # ------------------------------------------------ Steuerbereich: Auftrag Form 1, ng_sw_rx, Paket Typ 10
            st_ = dict(frame=fr[k], sf=sfn, sym=sym, n=n, n0=n0, dth0=dth0, t_ent=t_ent, unsicher=False, verloren=0)
            x_sf = 8 * fr[k] + sfn
            if kt_rechnen:
                # Punkt P von T2 des Vorgängers (UL x_sf − 1/30 = DL x_sf/0 − Vorlauf): n0 − 2·68 − (68 + V) − Vorlauf;
                # der Vorlauf (UL_OFFSET_SMP + TIMING_ADVANCE, am Gerät bis 113) geht nur in die Unsicherheit ein
                t_p2 = n0 - 2 * SYM - v_p
                t_p1 = t_p2 - 16 * SYM
                st_["t2_modell"] = kt_modell(arts.get(x_sf - 1, [0] * 4), arts.get(x_sf - 2, [0] * 4)[3],
                                             (int(ue_ton(t_p1)) >> 4) & 3, (int(ue_ton(t_p2)) >> 4) & 3,
                                             int(tx_frei(t_p2)) & 1)
                st_["t2_unsicher"] = ue_ton.nah(t_p2 - 65, 135) or ue_ton.nah(t_p1 - 65, 135) or tx_frei.nah(t_p2 - 65, 135)
            m = maske_fest.get((fr[k], sfn))
            if m is None:
                # C2 (c2_naht.md §5.3): maske = {¬ue_u2_akt, ¬ue_t2_akt, ¬ue_t2_akt}; ohne t2_akt wie C1 (011 bzw. 111)
                t2v = int(t2(t_ent)) & 1
                if kt_rechnen and "t2_akt" not in regs:
                    t2v = st_["t2_modell"]
                    st_["unsicher"] |= st_["t2_unsicher"]
                m = (0 if int(u2(t_ent)) & 1 else 4) | (0 if t2v else 3)
                st_["unsicher"] |= u2.nah(t_ent, UNS) or t2.nah(t_ent, UNS)
            assert 0 <= m <= 7, "maske hat drei Bit"
            if m == 0:
                # C2, Klasse KTU: kein Form-1-Auftrag, Kontextregister unberührt; einen Takt nach dem Ereignis sr_mess mit
                # sr_fehl = 5, ng_sw_rx liefert sofort sw_fertig (alle Sätze art 0) und das leere Paket Typ 10
                anwenden(t_ent)
                st_.update(maske=0, verloren=VERL_NICHT_HOERBAR, ktx_n=kx["n"], ktx_dtheta=kx["dth"], vorw=int(kx["n"] > 0),
                           t_kout=t_ent, t_sw=t_ent, vollst=n0 - 136 >= 0 and n0 + 134 <= n_strom, treffer=[],
                           ktx_aus_n=kx["n"], ktx_aus_dtheta=kx["dth"])
                satz_akt = None
                if st_["vollst"]:
                    v = int(ng_ue_id(t_ent))
                    st_["unsicher"] |= ng_ue_id.nah(t_ent, UNS)
                    ek, assoc, bc = v & 0xFFFF, (v >> 16) & 1, (v >> 17) & 1
                    w = sw_paket(fr[k], sfn, ek, 0, 0, [], VERL_NICHT_HOERBAR)
                    st_.update(ek=ek, associated=assoc, bc=bc, satz=[None] * 4, ue_dlctrl=(1 << 16) | ((sfn & 7) << 24))
                    c_sw.append(dict(magic=0xA7, worte=w, zeit=t_ent + (2 + len(w)) * 2 / c, quelle="sw", typ=PT_SW,
                                     frame=fr[k], sf=sfn, n0=n0))
                    satz_akt = (sfn, [None] * 4, t_ent)
                arts[x_sf] = [0] * 4
                steuer_l.append(st_)
                continue
            se = [s for s in range(3) if (m >> s) & 1]
            d_last = max(sf.F1_LAGE[s] for s in se)
            fehl = int(verlust.get((fr[k], sfn, "sw"), 0))
            if fehl == VERL_NICHT_HOERBAR:                 # C2: „nicht hörbar“ folgt nur aus der Klasse (maske 000)
                fehl = 0
            anwenden(t_ent)
            if fehl != VERL_AUFTRAG:
                kx["sw"] = 0
            kin = ktx_ein(dth0)
            st_.update(maske=m, ktx_n=int(kin.n[0]), ktx_dtheta=int(kin.dtheta[0]), vorw=int(kin.n[0] > 0))
            st_["unsicher"] |= nah(t_ent, UNS_KTX)
            t_kout = max(n0 + 66 + (T_REF + (len(se) - 1) * T_SE) / c, n0 + 68 * d_last + 66) + (T_SE + T_E1) / c
            nk = len(swf.lesbar(m)) if fehl == 0 else 0
            t_sw = t_kout + (T_DEMAP + nk * t_kand) / c
            st_.update(t_kout=t_kout, t_sw=t_sw, vollst=n0 - 136 >= 0 and n0 + 134 <= n_strom)
            Z = None
            if st_["vollst"] and fehl != VERL_AUFTRAG:
                a_, b_ = n0 - 136, n0 + 134
                Z = sf.empfange_steuer(i[None, a_:b_], q[None, a_:b_], 136, kin, m)
            anwenden(t_kout)
            st_["unsicher"] |= nah(t_kout, UNS_F1)
            if Z is not None:
                kout(Z["ktx"], fehl, kin, t_kout)
            st_.update(ktx_aus_n=kx["n"], ktx_aus_dtheta=kx["dth"])
            satz, dlc = [None] * 4, (1 << 16) | ((sfn & 7) << 24)
            if st_["vollst"]:
                v = int(ng_ue_id(t_kout))
                st_["unsicher"] |= ng_ue_id.nah(t_kout, UNS_F1)
                ek, assoc, bc = v & 0xFFFF, (v >> 16) & 1, (v >> 17) & 1
                if fehl == 0:
                    E = swf.empfang(Z["soft"], m, ek, assoc, bc) if kode == "T2" else \
                        swf.empfang(Z["soft"], m, ek, assoc, bc, kode=kode)            # C3: Kode T3 ab Stufe 1
                    tb = swf.treffer_bytes(E, 0)
                    satz, dlc = steuer_saetze(E, sfn, harq_en=harq)
                    e_hi = _energie(i, q, n0 + 68 * d_last + sf.CP - sf.RUECK)
                    w = sw_paket(fr[k], sfn, ek, m, nk, tb, 0, Z["dtheta"][0], Z["tau8"][0], e_hi, Z["PG"][0], Z["PU"][0])
                    st_.update(soft=Z["soft"][0], E=E, a=int(Z["a"][0]), dtheta=int(Z["dtheta"][0]),
                               verloren_grob=int(Z["verloren"][0]), tau8=int(Z["tau8"][0]),
                               treffer=[(cc, int(E["art"][0, cc]), int(E["block"][0, cc])) for cc in range(5)
                                        if E["ang"][0, cc]])
                else:
                    w = sw_paket(fr[k], sfn, ek, m, 0, [], fehl)
                    st_["treffer"] = []
                st_.update(ek=ek, associated=assoc, bc=bc, satz=satz, ue_dlctrl=dlc, verloren=fehl)
                c_sw.append(dict(magic=0xA7, worte=w, zeit=t_sw + (2 + len(w)) * 2 / c, quelle="sw", typ=PT_SW,
                                 frame=fr[k], sf=sfn, n0=n0))
                satz_akt = (sfn, satz, t_sw)
            else:
                satz_akt = None
            arts[x_sf] = [(x_["art"] if x_ else 0) for x_ in satz]
            steuer_l.append(st_)
            continue
        # ---------------------------------------------------- Datenschlitz nach dem Schlitzsatz des Unterrahmens
        s = dict(frame=fr[k], sf=sfn, slot=e["slot"], sym=sym, n=n, n0=n0, dth0=dth0, empfang=False, unsicher=False,
                 verloren=0, t_ent=t_ent)
        sa = satz_akt[1][e["slot"]] if (satz_akt is not None and satz_akt[0] == sfn) else None
        if sa is None:
            schl.append(s)
            continue
        s.update(empfang=True, art=sa["art"], typ=PT_DLU if sa["art"] == 1 else PT_DLB, userid=0, stufe=sa["stufe"],
                 rv=sa["rv"], prozess=sa["prozess"], kennung=sa["kennung"], kand=sa["kand"], platz=sa["platz"],
                 ndi=sa["neu"])
        t_acc = max(t_ent, satz_akt[2])                    # D0 wartet auf sw_fertig (c1_naht.md §4)
        fehl = int(verlust.get((fr[k], sfn, e["slot"]), 0))
        frist = n0 + 66 + RING_FRIST
        if fehl == 0 and t_acc > frist:
            fehl = VERL_FENSTER
        s["unsicher"] |= abs(t_acc - frist) <= 20
        anwenden(t_acc)
        if fehl != VERL_AUFTRAG:
            kx["sw"] = 0
        kin = ktx_ein(dth0)
        s.update(ktx_n=int(kin.n[0]), ktx_dtheta=int(kin.dtheta[0]), t_acc=t_acc)
        s["unsicher"] |= nah(t_acc, UNS_KTX)
        t_kout = n0 + BEDARF + (T_SE + T_E1) / c
        s["vollst"] = n0 >= 0 and n0 + BEDARF <= n_strom
        Z = None
        if s["vollst"] and fehl != VERL_AUFTRAG:
            Z = sf.empfange(i[None, n0:n0 + BEDARF], q[None, n0:n0 + BEDARF], 0, stufen.STUFEN[sa["stufe"]][1], kin,
                            mitteln=0, sh_max=2, gerade=1, komplex=1)
        anwenden(t_kout)
        s["unsicher"] |= nah(t_kout, UNS_KTX)
        if Z is not None:
            kout(Z["ktx"], fehl, kin, t_kout)
            t13 = 13 * SYM + sf.CP - sf.RUECK
            s.update(soft=Z["soft"][0], tau8=int(Z["tau8"][0]), dtheta=int(Z["dtheta"][0]), pg=int(Z["PG"][0]),
                     pu=int(Z["PU"][0]), e_hi=_energie(i, q, n0 + t13), verloren_grob=int(Z["verloren"][0]))
        s.update(verloren=fehl, t_kout=t_kout, ktx_aus_n=kx["n"], ktx_aus_dtheta=kx["dth"])
        schl.append(s)
    hq = None
    if harq:
        # ---- C2, harq_en = 1: Merker je Prozess, ein Puffer je Platz, Dekodieraufträge nacheinander (Kopf „Stand C2“)
        hq = _ue_harq(schl, regs, c)
    else:
        # ---- Decoder: je (Stufe, rv) zusammen (der Kontext hängt nicht am Decoder)
        gruppen = {}
        for s in schl:
            if s["empfang"] and s.get("vollst") and s["verloren"] == 0:
                gruppen.setdefault((s["stufe"], s["rv"]), []).append(s)
        for (st, rv), liste in gruppen.items():
            for b0 in range(0, len(liste), 64):
                teil = liste[b0:b0 + 64]
                bits, its, merker = _dekodiere(st, np.array([x["soft"] for x in teil]), rv)
                by = lf.bits_zu_bytes(bits)
                for j, x in enumerate(teil):
                    d = [int(v) for v in by[j][:LEN[st]]]
                    x.update(bytes=d, its=int(its[j]), merker=int(merker[j]), crc_ok=crc_ok16(d))
    # ---- Datenpakete 0xA7 in Schlitzfolge (auch verlorene Schlitze mit len 0)
    c_daten = []
    for s in schl:
        if not s["empfang"] or not s.get("vollst"):
            continue
        qm = stufen.STUFEN[s["stufe"]][1]
        # W5: Stand C1 neu 1, sendungen 0, platz 0; mit harq_en die Werte des Dekodierauftrags (c2_naht.md §7.5)
        w5 = w5_wort(kennung=s["kennung"], prozess=s["prozess"], neu=s.get("neu_dj", 1), sendungen=s.get("sendungen", 0),
                     platz=s.get("platz_dj", 0), verloren=s["verloren"])
        if s["verloren"] == 0:
            w = a7_paket(s["typ"], 0, s["stufe"], s["frame"], s["sf"], s["slot"], s["rv"], w5, s["crc_ok"], s["merker"],
                         s["its"], s["dtheta"], s["tau8"], s["e_hi"], s["pg"], s["pu"], s["bytes"])
            zeit = s["n0"] + BEDARF + (T_SOFT[qm] + _t_dekoder(s["stufe"], s["its"]) + T_PACK) / c
        else:
            w = a7_paket(s["typ"], 0, s["stufe"], s["frame"], s["sf"], s["slot"], s["rv"], w5)
            zeit = s["t_kout"] if s["verloren"] != VERL_AUFTRAG else s["t_ent"] + SF_SMP // 4
        c_daten.append(dict(magic=0xA7, worte=w, zeit=zeit, quelle="ng", typ=s["typ"], frame=s["frame"], sf=s["sf"],
                            slot=s["slot"], n0=s["n0"], verloren=s["verloren"]))
    # C3: Typ 10 und Typ 11 kommen vom selben Erzeuger ng_sw_rx, in der Folge ihrer Ereignisse (n0 steigt)
    c_ngsw = c_sw if not c_sb else sorted(c_sw + c_sb, key=lambda p: p["n0"])
    cc = _mische([c_ngsw, c_daten])
    # Reihenfolge zwischen den Erzeugern unsicher, wenn ein Paket des anderen innerhalb von 6 400 Takten liegt
    nah_p = 6400.0 / c
    for p in cc:
        p["reihe_unsicher"] = any(x["quelle"] != p["quelle"] and abs(x["zeit"] - p["zeit"]) <= nah_p for x in cc)
    pakete = sorted(alt + cc, key=lambda p: p["zeit"])
    aus = dict(pakete=pakete, ng=[], alt=alt, c=cc, c_sw=c_sw, c_daten=c_daten, schlitze=schl, steuer=steuer_l,
               akq=akq_l, sym=syms, rahmen=fr, sync_gewinn=gewinn, ktx=dict(kx))
    if R is not None:
        # C3, Stufe 2 (Kopf): Systemblock, Stand von ng_slotctl; sync_cfo/sync_cfo_roh mit dem CFO-Filter der Neusuche
        sync_cfo_bei(1 << 62)
        # sy_cfo_prev der Neusuchen (kombinatorisch: Δθ des Kontextregisters, wenn n ≠ 0, sonst sync_cfo; Bericht C3.7) in
        # die Ereignisse start eintragen – der Ablauf selbst kennt das Kontextregister hier nicht
        ev_l = []
        for ev in R["ereignisse"]:
            if ev[0] == "start" and ev[3] and ev[5]:
                kn, kd = kx_bei(ev[1])
                if not kn:
                    kd = 0
                    for a in akq_l:
                        if a["t"] <= ev[1] and a["angenommen"]:
                            kd = s32(a["cfo"])
                ev = ev[:6] + (kd & M32,)
            ev_l.append(ev)
        aus.update(c_sb=c_sb, c_ngsw=c_ngsw, sb=sb_l, cnt_sb_ok=cnt_sb[0], cnt_sb_bad=cnt_sb[1],
                   sync=_sync_ergebnis(dict(R, ereignisse=ev_l), sc["cfo"], sc["roh"]))
    if stufe:
        aus["stufe_c3"] = stufe
    # C2: Quelle der Pulse q_ok_stb (Datenpakete Typ 0 mit crc_ok, c2_naht.md §3.1) und Stand der Wiederholung
    aus["q_ok"] = [(p["zeit"], p["frame"], p["sf"], p["slot"]) for p in c_daten
                   if p["typ"] == PT_DLU and (p["worte"][1] >> 8) & 1]
    aus["cnt_komb"] = hq.komb if hq is not None else 0
    if hq is not None:
        st = hq.st()
        aus["harq"] = dict(ndi=st & 255, bekannt=(st >> 8) & 255, gilt=(st >> 16) & 255, st=st)
    return aus


def _bs_schlitz(K, e, qq, b, korr, rxd, verlust, harq):
    """UL-Datenschlitz der BS am Ereignis Typ 11, Art 0 des RX-Symbols (K, qq) mit Beginn b: Eintrag RX_DESC[K][slot]
    (Stufe 15: kein Empfang), Schlitzlage n0 = b + N0_KORR_BS → dict des Schlitzes"""
    d = int(rxd.get(K, [KEIN_EMPFANG] * 4)[e["slot"]]) & 0xFFFF
    s = dict(frame=(K // 8) & 0xFFFF, sf=K % 8, slot=e["slot"], sym=qq, K=K, n0=b + korr, dth0=0, rxd=d,
             empfang=False, unsicher=False, verloren=0)
    if (d >> 12) & 15 != 15:
        s.update(empfang=True, typ=PT_UL, userid=d & 15, nutzer=d & 63, stufe=(d >> 12) & 15,
                 rv=((d >> 10) & 3) if RV_BS_C1 else 0, verloren=int(verlust.get(((K // 8) & 0xFFFF, K % 8, e["slot"]), 0)))
        if harq:                                        # C2: neu, platz aus RX_DESC (c2_naht.md §5.3, §7.3)
            s.update(neu=(d >> 9) & 1, platz=(d >> 6) & 7)
    return s


def bs_empfang_c1(i, q, regs=None, cps=128):
    """Basisstation mit NG_CFG.sw_en = 1 (Kopf, Abschnitt „Stand C1“): alter Empfang (RA, ULCTRL) wie bs_empfang,
    NG-Schlitze nach RX_DESC. → dict wie bs_empfang, dazu c (Pakete 0xA7 in Schlitzfolge)"""
    regs = dict(regs or {})
    rx0 = int(regs.get("rx0", 17))
    zuw = regs.get("zuw", {})
    rxd = {int(K): list(v) for K, v in regs.get("rx_desc", {}).items()}
    cmds = sorted(regs.get("ctx_cmd", []), key=lambda x: x[0])
    korr = int(regs.get("n0_korr", 0))
    verlust = dict(regs.get("verlust", {}))
    harq = _schalter(regs, "harq_en", 5)                    # C2: NG_CFG.harq_en
    ton = _schalter(regs, "ton_en", 6)                      # C2: NG_CFG.ton_en → Tonerkennung, Tafel symtab_ng3
    ng3 = bool(ton or regs.get("tafel") == "ng3")
    tul = tafel_ul3 if ng3 else tafel_ul
    n = len(i)
    stufe = _stufe_c3(regs)                                 # C3: 0 Stand C2, 1 „T3“ (an der BS wie C2), 2 „Umschaltung“/„Abbau“
    R = _c3_raster(i, q, "bs", regs, cps) if stufe >= 2 else None       # Stufe 2: Symbolraster und RA-Suche von ng_slotctl
    ton_tafel = int(regs.get("tontafel") or (4 if R is not None else 3))            # C3.25: Tontafel 4 mit symtab_ng4
    ring_regel = int(regs.get("ring_regel") or (2 if R is not None else 1))         # C3.25: Ringregel 2 ab Stufe 2
    m = BsAlt()
    if ng3:
        m.tafel = tul                                       # der alte Empfang sieht in UL 30 kein ULCTRL mehr
    ctxv = 0
    schl = []
    ton_ev = []                                             # C2: Ereignisse Tonsymbol (Typ 13, slot 0/1)
    ci = 0
    # C2.15 (gemessen in ng/tb/c2, alle Läufe mit ton_en): der Schlitzablauf der BS beginnt mitten im UL-Unterrahmen −1
    # (UL −1/30 liegt gleichzeitig mit DL 0/0; bs_cur_frame = 0xFFFF, bs_cur_sf = 7) – das Tonsymbol T2 von UL −1 steht mit
    # rx0 = 34·68 + RX_OFFSET ganz im Strom (b = RX_OFFSET) und ergibt nach c2_naht.md §7.7 („je Tonsymbol genau eines“) das
    # erste Paket Typ 8 (leerer Ring: 52 Nullbytes). Mit ton_en beginnt die Schleife deshalb bei K = −1 und nimmt dort nur
    # die Tonsymbole, deren Symbol ganz im Strom liegt: Datenschlitze gibt es dort nicht (kein RX_DESC ohne COMMIT), der
    # alte Empfang beginnt wie bisher mit UL 0.
    K = -1 if ton else 0
    while R is None and rx0 + SF_SMP * K + SYM <= n:        # Stand C2 (und Stufe 1): Raster der BS aus rx0 gerechnet
        a = list(zuw.get(K, [0] * 10))
        for qq in range(SF_SYM):
            b = rx0 + SYM * (SF_SYM * K + qq)
            if b + SYM > n:
                break
            e = tul(K % 8, qq)
            if K < 0:
                if b < 0 or e["typ"] != T_NG_TON or e["slot"] > 1:
                    continue
            else:
                while ci < len(cmds) and cmds[ci][0] <= b:      # CTX_CMD wie bs_empfang (alter RA-Weg)
                    w = cmds[ci][1]
                    uid, cmd = w & 15, (w >> 4) & 3
                    if cmd == 1:
                        if m.c0_ok and m.c0_ctx is not None:
                            ctxv |= 1 << uid
                        m.binde(uid)
                    elif cmd == 2:
                        m.loesche(uid)
                        ctxv &= ~(1 << uid)
                    elif cmd == 3:
                        m.verwerfe()
                    ci += 1
                uc = a[8 + e["slot"]] if e["typ"] == T_ULCTRL else 0
                if uc and not (ctxv >> uc) & 1:
                    uc = 0
                m.symbol_ng(K, qq, uc, list(zip([int(v) for v in i[b:b + SYM]], [int(v) for v in q[b:b + SYM]])))
            if ton and e["typ"] == T_NG_TON and e["slot"] <= 1:
                # C2: Tonsymbol T1/T2 (c2_naht.md §4.1): Fensterende b + N0_KORR_BS + 65, Fenster ende − 63 … ende
                ende = b + korr + 65
                if 63 <= ende < n:
                    ton_ev.append(dict(K=K, frame=(K // 8) & 0xFFFF, sf=K % 8, symbol=e["slot"], sym=qq, b=b, ende=ende))
                continue
            if e["typ"] != T_NG_REF or (K % 8 == 0 and qq >= 48):
                continue
            schl.append(_bs_schlitz(K, e, qq, b, korr, rxd, verlust, harq))
        K += 1
    ra_ev = []
    if R is not None:
        # C3, Stufe 2: Symbolereignisse von ng_slotctl (cur_base = b, cur_frame, cur_sf, cur_sym) mit der Tafel symtab_ng4;
        # kein alter Empfang. Typ 13 → Tonsymbol, Typ 11 mit Art 0 → Datenschlitz, Typ 11 mit Art 3 → nichts (die Anfrage
        # folgt aus dem Ereignis ra der RA-Suche)
        for _, b, rahmen, sfn, qq in R["sym"]:
            K = 8 * (rahmen - 65536 if rahmen >= 32768 else rahmen) + sfn
            e = tafel_ul4(sfn, qq)
            if e["typ"] == T_NG_TON:
                t_fe = int(b) + korr + 65                    # Fensterende des Tonsymbols wie im Stand C2
                if ton and e["slot"] <= 1 and 63 <= t_fe < n:
                    ton_ev.append(dict(K=K, frame=rahmen & 0xFFFF, sf=sfn, symbol=e["slot"], sym=qq, b=b, ende=t_fe))
            elif e["typ"] == T_NG_REF and e["art"] == 0:
                schl.append(_bs_schlitz(K, e, qq, b, korr, rxd, verlust, harq))
        ra_ev = [dict(x) for x in R["ra"]]
    # ---- alte Pakete wie bs_empfang
    alt = []
    for ch in m.kanal:
        if ch["art"] == "rach":
            w3 = ((ch["rt"] & 0xFFFF) << 16) | ((ch["e0"] >> 22) & 0xFFFF)
            w = a5_paket(6, 0, ch["crc_ok"], ch["frame"], 0, 0, ch["cfo"], w3, ch["plain"])
            alt.append(dict(magic=0xA5, worte=w, zeit=ch["ende"] + rx0 + 1, quelle="alt", art="rach",
                            rach_timing=ch["rt"]))
        else:
            Kc = ch["K"]
            w = a5_paket(5, ch["user"], ch["crc_ok"], (Kc // 8) & 0xFFFF, Kc % 8, ch["slot"], ch["cfo"], 0, ch["plain"])
            alt.append(dict(magic=0xA5, worte=w, zeit=ch["ende"] + rx0 + 1, quelle="alt", art="ulctrl"))
    # ---- NG: Kontext immer n = 0 (BS bis C4), Startwert 0; rv aus RX_DESC (RV_BS_C1; die Software schreibt in C1 rv = 0)
    hq = None
    if harq:
        # C2, harq_en = 1: rv, neu, platz aus RX_DESC, ein Puffer je Platz, Aufträge in Schlitzfolge (Kopf „Stand C2“)
        hq = _bs_harq(np.asarray(i, dtype=np.int64), np.asarray(q, dtype=np.int64), schl, regs, n)
    else:
        gut = [s for s in schl if s["empfang"] and s["verloren"] == 0]
        gruppen = {}
        for s in gut:
            gruppen.setdefault(s["rv"], []).append(s)
        for rv, liste in gruppen.items():
            if rv == 0:
                ng_schlitze(i, q, liste)
            else:                                            # rv ≠ 0: nur mit RV_BS_C1 = True
                for x in liste:
                    ng_schlitze(i, q, [x])
                    if x["vollst"]:
                        Z = sf.empfange(np.asarray(i, dtype=np.int64)[None, x["n0"]:x["n0"] + BEDARF],
                                        np.asarray(q, dtype=np.int64)[None, x["n0"]:x["n0"] + BEDARF], 0,
                                        stufen.STUFEN[x["stufe"]][1], sf.Kontext(1), mitteln=0, sh_max=2)
                        bits, its, merker = _dekodiere(x["stufe"], Z["soft"], rv)
                        d = [int(v) for v in lf.bits_zu_bytes(bits)[0][:LEN[x["stufe"]]]]
                        x.update(bytes=d, its=int(its[0]), merker=int(merker[0]), crc_ok=crc_ok16(d))
    c = []
    cc_ = _cps(cps)
    for s in schl:
        if not s["empfang"]:
            continue
        s.setdefault("vollst", s["n0"] >= 0 and s["n0"] + BEDARF <= n)
        if not s["vollst"]:
            continue
        # W5: Stand C1 neu 1, sendungen 0, platz 0; mit harq_en die Werte des Dekodierauftrags (c2_naht.md §7.5)
        w5 = w5_wort(kennung=s["nutzer"], neu=s.get("neu_dj", 1), sendungen=s.get("sendungen", 0),
                     platz=s.get("platz_dj", 0), verloren=s["verloren"])
        if s["verloren"] == 0:
            w = a7_paket(PT_UL, s["userid"], s["stufe"], s["frame"], s["sf"], s["slot"], s["rv"], w5, s["crc_ok"],
                         s["merker"], s["its"], s["dtheta"], s["tau8"], s["e_hi"], s["pg"], s["pu"], s["bytes"])
            zeit_s = s["n0"] + BEDARF + (T_SOFT[stufen.STUFEN[s["stufe"]][1]] + _t_dekoder(s["stufe"], s["its"]) +
                                         T_PACK) / cc_
        else:
            w = a7_paket(PT_UL, s["userid"], s["stufe"], s["frame"], s["sf"], s["slot"], s["rv"], w5)
            zeit_s = s["n0"] + BEDARF
        # zeit bleibt die obere Schranke des Stands C1; zeit_s (aus den Durchläufen geschätzt) dient nur dem Mischen
        c.append(dict(magic=0xA7, worte=w, zeit=s["n0"] + BEDARF + -(-T_NG_TAKTE // cps), quelle="ng", typ=PT_UL,
                      frame=s["frame"], sf=s["sf"], slot=s["slot"], n0=s["n0"], K=s["K"], verloren=s["verloren"],
                      zeit_s=zeit_s))
    c_daten = c
    c_ra, cnt_ra = [], [0, 0]
    if ra_ev:
        # ---- C3, Stufe 2: je Ereignis ra ein Auftrag Form 3 (Referenz bei ra_n0 + N0_KORR_BS, vier Blocksymbole) und ein
        #      Paket Typ 12 (Kopf „Stand C3“; c3_naht.md §4.1, §6.1, §10 Nr. 3)
        import steuer_fest as swf
        ia_, qa_ = np.asarray(i, dtype=np.int64), np.asarray(q, dtype=np.int64)
        nb = BEDARF_BLK[FORM_RA]
        for x in ra_ev:
            n0 = int(x["n0"]) + korr
            fr_ = int(x["rahmen"]) & 0xFFFF
            fehl = int(verlust.get((fr_, 0, "ra"), 0))
            x.update(n0_job=n0, frame=fr_, verloren=fehl, vollst=n0 >= 0 and n0 + nb <= n, unsicher=False)
            if not x["vollst"]:
                continue
            t_mess = n0 + nb + (T_SE + T_E1_BLK) / cc_
            if fehl == 0:
                if x["vorw"]:
                    kin = sf.kontext_vorw0(1)               # NG_SYNC.ra_vorw = 1: Vorwissen „Ablage 0“ → „wiener“
                else:
                    kin = sf.Kontext(1)                     # ohne Vorwissen: n = 0, Δθ = ra_cfo → „dreh“
                    kin.dtheta[0] = s32(x["cfo"])
                Z = sf.empfange(ia_[None, n0:n0 + nb], qa_[None, n0:n0 + nb], 0, 2, kin, mitteln=0, sh_max=2, form=FORM_RA)
                Bk = swf.empfang_block(Z["soft"], swf.BLOCKART_FORM[FORM_RA])
                nutz = [int(y) for y in Bk["nutzbytes"][0]]
                gut = bool(Bk["gueltig"][0])
                cnt_ra[0 if gut else 1] += 1
                e_hi = _energie(ia_, qa_, n0 + SYM * BLK_N[FORM_RA] + sf.CP - sf.RUECK)
                w = blk_paket(PT_RA, fr_, 0, nutz, gut, w5_ra(x["timing"]), Z["dtheta"][0], Z["tau8"][0], e_hi, Z["PG"][0],
                              Z["PU"][0])
                x.update(gueltig=gut, crc_ok=bool(Bk["crc_ok"][0]), null=bool(Bk["null"][0]), block=int(Bk["block"][0]),
                         nutz=nutz, soft=Z["soft"][0], tau8=int(Z["tau8"][0]), dtheta=int(Z["dtheta"][0]), pg=int(Z["PG"][0]),
                         pu=int(Z["PU"][0]), e_ref=int(Z["e"][0, 0]), verloren_grob=int(Z["verloren"][0]),
                         x0_sat=int(Z["x0_sat"][0]), t_mess=t_mess)
                zeit_r = t_mess + T_BLK[FORM_RA] / cc_ + (2 + len(w)) * 2 / cc_
            else:
                w = blk_paket(PT_RA, fr_, 0, None, w5=w5_ra(x["timing"], fehl))
                zeit_r = t_mess
            c_ra.append(dict(magic=0xA7, worte=w, zeit=zeit_r, quelle="ra", typ=PT_RA, frame=fr_, sf=0, slot=0, n0=n0,
                             K=8 * (fr_ - 65536 if fr_ >= 32768 else fr_), verloren=fehl, zeit_s=zeit_r))
    c_ton, cnt_ton, ring_aus = [], 0, None
    if ton:
        # ---- C2, ton_en = 1: Rauschring aus den UL-Referenzen und je Tonsymbol ein Paket Typ 8 (c2_naht.md §4, §7.7)
        tf = _tf()
        ia, qa = np.asarray(i, dtype=np.int64), np.asarray(q, dtype=np.int64)
        ng_ton = _verlauf(regs.get("ng_ton", NG_TON_RESET))
        ring = tf.Rauschbezug(1) if ring_regel == 1 else tf.Rauschbezug(1, regel=ring_regel)
        ev = [(s["n0"] + 66 + T_REF / cc_, 1, s) for s in schl
              if s["empfang"] and s.get("vollst") and s["verloren"] in (VERL_GUELTIG, VERL_DEKODER)]
        ev += [(t["ende"] + 1 + T_TON_FFT / cc_, 2, t) for t in ton_ev]
        ev += [(x["t_mess"], 1, x) for x in ra_ev if "t_mess" in x]       # C3: auch die Referenz der Anfrage (nr_stb)
        ev += [(float(t), 0, None) for t in regs.get("ng_rst", [])]
        ev.sort(key=lambda x: x[:2])
        for _, art, x in ev:
            if art == 0:                                    # ng_rst: Ring leer
                ring = tf.Rauschbezug(1) if ring_regel == 1 else tf.Rauschbezug(1, regel=ring_regel)
            elif art == 1:                                  # nr_stb: Messwerte der Referenz, Annahme nach E-T4
                if "pu" in x and "e_ref" in x:
                    pu, er, pg = x["pu"], x["e_ref"], x["pg"]
                else:                                       # Schlitz ohne Rechnung (Dekoder lehnte ab): Referenz allein
                    PU, E_, PG = tf.bezug_ref(ia[None, x["n0"]:x["n0"] + SYM], qa[None, x["n0"]:x["n0"] + SYM], 0, mit_pg=True)
                    pu, er, pg = int(PU[0]), int(E_[0]), int(PG[0])
                x["ref_angenommen"] = bool(ring.neu(np.array([pu]), np.array([er]), np.array([pg]))[0])
            else:                                           # Tonsymbol: Schnappschuss des Rings, NG_TON zum Ereignis
                v = int(ng_ton(x["b"]))
                fehl = int(verlust.get((x["frame"], x["sf"], "t2" if x["symbol"] else "t1"), 0))
                x.update(ng_ton=v, verloren=fehl, n_ref=int(ring.n[0]), unsicher=ng_ton.nah(x["b"], UNS_BS[1] + 2))
                if fehl:
                    w = ton_paket(x["frame"], x["sf"], x["symbol"], None, verloren=fehl)
                else:
                    a_ = x["ende"] - 63
                    Z = tf.empfange_ton(ia[None, a_:a_ + 64], qa[None, a_:a_ + 64], 63, ring, v & 255, (v >> 8) & 255,
                                        (v >> 16) & 255, tafel=ton_tafel)
                    nutz = [int(y) for y in Z["paket"][0]]
                    w = ton_paket(x["frame"], x["sf"], x["symbol"], nutz, _energie(ia, qa, a_))
                    erk = [int(t_) for t_ in np.nonzero(Z["maske"][0])[0]]
                    cnt_ton += len(erk)
                    x.update(gueltig=bool(Z["gueltig"][0]), erkannt=erk, pegel=[int(y) for y in Z["pegel"][0]],
                             RB=int(Z["RB"][0]), e_t=int(Z["e_t"][0]), nutz=nutz)
                c_ton.append(dict(magic=0xA7, worte=w, zeit=x["ende"] + 1 + T_TON / cc_, quelle="ton", typ=PT_TON,
                                  frame=x["frame"], sf=x["sf"], slot=x["symbol"], n0=x["b"], K=x["K"], verloren=fehl,
                                  zeit_s=x["ende"] + 1 + T_TON / cc_))
        ring_aus = dict(m=[int(y) for y in ring.m[0]], F=[int(y) for y in ring.F[0]], n=int(ring.n[0]))
        if ring_regel == 2:                                 # C3.25: Zustand der Regel 2 (ton_fest E-T11 … E-T13)
            ring_aus.update(os=[int(y) for y in ring.os[0]], art=int(ring.art[0]), zs=int(ring.zs[0]),
                            lkorr=int(ring.korrektur()[0]))
        # zwei Erzeuger (ng_ton_det über den k-Eingang, ng_rx_ctl): je für sich exakt, gemischt nach geschätzter Zeit
        # (C3, Stufe 2: dazu ng_sw_rx mit den Paketen Typ 12)
        c = _mische([c_ton, c_daten] + ([c_ra] if c_ra else []), "zeit_s")
        nah_p = 6400.0 / cc_
        for p in c:
            p["reihe_unsicher"] = any(y["quelle"] != p["quelle"] and abs(y["zeit_s"] - p["zeit_s"]) <= nah_p for y in c)
    elif c_ra:                                              # C3, Stufe 2 ohne Töne: Datenpakete und Pakete Typ 12
        c = _mische([c_daten, c_ra], "zeit_s")
        nah_p = 6400.0 / cc_
        for p in c:
            p["reihe_unsicher"] = any(y["quelle"] != p["quelle"] and abs(y["zeit_s"] - p["zeit_s"]) <= nah_p for y in c)
    pakete = sorted(alt + c, key=lambda p: p["zeit"])
    aus = dict(pakete=pakete, ng=[], alt=alt, c=c, schlitze=schl, ctx_valid=ctxv, c_daten=c_daten, c_ton=c_ton,
               cnt_ton=cnt_ton, cnt_komb=hq.komb if hq is not None else 0)
    if ton:
        aus.update(toene=ton_ev, ring=ring_aus)
    if R is not None:
        # C3, Stufe 2 (Kopf): Anfragen und Stand von ng_slotctl
        aus.update(c_ra=c_ra, ra=ra_ev, cnt_ra_ok=cnt_ra[0], cnt_ra_bad=cnt_ra[1], cnt_ra=len(c_ra), sync=_sync_ergebnis(R),
                   tontafel=ton_tafel, ring_regel=ring_regel)
    if stufe:
        aus["stufe_c3"] = stufe
    return aus


# ---------------------------------------------------------------------------------------------------- Selbsttest
def selbsttest():
    import rahmen_fest as rf
    fehler = []
    n_ok = [0]

    def melde(ok, text):
        print("%-4s %s" % ("OK" if ok else "FAIL", text), flush=True)
        n_ok[0] += int(bool(ok))
        if not ok:
            fehler.append(text)

    # 1. Paketformat
    melde(LEN == [26, 43, 65, 86, 97, 130, 173, 195, 216, 260, 292, 325, 346, 390, 433],
          "Längen je Stufe = f_len von ng_rxq_pack.v: %s" % LEN)
    rng = np.random.default_rng(3)
    ok = True
    for st in range(15):
        d = [int(v) for v in rng.integers(0, 256, LEN[st])]
        w = ng_paket(PT_UL, 2, st, 0x1234, 5, 3, True, 1, 7, -5, -3, 0xBEEF, (1 << 39) + 5, 3, d)
        ok &= len(w) == 5 + -(-LEN[st] // 4) and paket_bytes(dict(worte=w)) == d
        ok &= (w[0] >> 24) == 0xA6 and (w[0] & 0xFFF) == LEN[st] and ((w[0] >> 12) & 15) == st
        ok &= w[1] == (0x1234 << 16) | (5 << 13) | (3 << 11) | (1 << 8) | (1 << 7) | (1 << 6) | 7
        ok &= w[2] == 0xFFFFFFFB and w[3] == 0xFFFDBEEF and w[4] == (0x8000 << 16) | 0
        ok &= (w[-1] >> (8 * (LEN[st] % 4))) == 0 if LEN[st] % 4 else True
    w = ng_paket(PT_DLB, 1, 2, 0, 0, 0, False, 0, 20, 0, 100, 0, 0xFFFF, 0x1234, [0] * 65)
    ok &= w[4] == 0xFFFF1234 and (w[3] >> 16) == 100
    melde(ok, "Paket 0xA6: Kopfworte, Vorzeichen tau, Normierung W4 (gemeinsamer Exponent), Wortbau für alle 15 Längen")

    # 2. Basisstation: NG-Schlitze in einem selbst gebauten UL-Strom (Sender schlitz_fest, Rauschen, Ablage)
    snd = sf.Sender()
    rx0 = 17
    nK = 3
    n = rx0 + nK * SF_SMP + 400
    x = np.zeros(n, dtype=np.complex128)
    soll = {}
    zuw = {}
    plan = {(0, 1): 2, (0, 3): 2, (1, 0): 2, (1, 1): 3, (1, 2): 2, (1, 3): 0, (2, 0): 2, (2, 1): 2, (2, 2): 4,
            (2, 3): 2}
    stumm = {(0, 1), (0, 3)}                                    # zugewiesen, aber nichts gesendet; (0, 3) gibt es nicht
    stufe_u = {2: 9, 3: 0, 4: 14}
    for K in range(nK):
        a = [0] * 10
        for sl in range(4):
            a[4 + sl] = plan.get((K, sl), 0)
        zuw[K] = a
        for sl in range(4):
            u = plan.get((K, sl), 0)
            if (K, sl) in stumm:
                soll[(K, sl)] = (rx0 + SYM * (SF_SYM * K + (0, 15, 34, 49)[sl]), None, stufe_u[u], u)
            if not u or (K, sl) in stumm:
                continue
            st = stufe_u[u]
            d = rf.zufall(st, rng)
            c = crc.crc16(d[:-2])
            d[-2:] = [c >> 8, c & 255]
            bits = rf.kodiere(st, 0, d)
            s = snd.sende(stufen.STUFEN[st][1], bits[None])
            y = s["nach_i"][0] + 1j * s["nach_q"][0]                 # Ausgang n gehört zum Eingang n − 16
            q0 = (0, 15, 34, 49)[sl]
            b = rx0 + SYM * (SF_SYM * K + q0)
            soll[(K, sl)] = (b, d, st, u)
            x[b - 16:b - 16 + len(y)] += y
    t = np.arange(n)
    x = x * np.exp(2j * np.pi * 150.0 / 256000.0 * t) * 0.7
    x += (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * 40.0
    xi = np.clip(np.round(x.real), -32768, 32767).astype(np.int64)
    xq = np.clip(np.round(x.imag), -32768, 32767).astype(np.int64)
    ut = {2: 1 | (9 << 1), 3: 1 | (0 << 1), 4: (14 << 1)}          # Nutzer 4: USERTAB.valid = 0
    r = bs_empfang(xi, xq, dict(rx0=rx0, zuw=zuw, usertab=ut, ctx_cmd=[(0, 0x12), (0, 0x13), (0, 0x14)]))
    melde(len(r["ng"]) == 0 and r["ctx_valid"] == 0, "BS: ohne RA kein gebundener Kontext (binden ohne Freigabe wirkt "
          "nicht), also kein Schlitz und kein Paket")
    # NG-Teil mit gesetztem ctx_valid (Nutzer 2, 3, 4), ohne RA
    r = _bs_ng_nur(xi, xq, rx0, zuw, ut, 0b11100)
    erw = sorted(k for k, v in soll.items() if v[3] in (2, 3) and k != (0, 3))
    ist = sorted((s["K"], s["slot"]) for s in r if s["empfang"])
    melde(ist == erw, "BS: Schlitzwahl (Nutzer, ctx_valid, USERTAB.valid, Slot 3 von UL-SF0 nie): %s" % ist)
    ok, n_gut, n_leer = True, 0, 0
    for s in r:
        if not s["empfang"]:
            continue
        b, d, st, u = soll[(s["K"], s["slot"])]
        ok &= s["stufe"] == st and s["userid"] == u and s["n0"] == b
        if d is None:                                           # zugewiesen, nichts gesendet: Paket mit crc_ok = 0
            ok &= not s["crc_ok"]
            n_leer += 1
            continue
        ok &= s["bytes"] == d and s["crc_ok"]
        ok &= abs(sf.ablage_hz(s["dtheta"]) - 150.0) < 30.0 and abs(s["tau8"]) <= 4
        n_gut += 1
    pk = _ng_pakete(r, 128)
    ok &= len(pk) == len(ist) and sum((p["worte"][1] >> 8) & 1 for p in pk) == n_gut
    melde(ok and n_gut > 0 and n_leer == 1, "BS: Nutzbytes, Prüfsumme, Stufe, Lage, Ablage (150 Hz), Zeitlage je "
          "Schlitz richtig (%d Schlitze, Stufen %s); zugewiesener Schlitz ohne Sendung -> Paket mit crc_ok = 0 (%d)" % (
              n_gut, sorted(set(s["stufe"] for s in r if s["empfang"])), n_leer))
    # Grenzfall: Abtastwerte alle 0 (UE sendet nicht, Kanal ohne Rauschen) - Festkommapfade mit Nullen (Blockexponent
    # 14, Phase von 0, PD = 0) laufen durch, das Ergebnis ist bestimmt
    a0 = [dict(n0=10, stufe=st, dth0=0) for st in (0, 9, 14)]
    ng_schlitze(np.zeros(2000, dtype=np.int64), np.zeros(2000, dtype=np.int64), a0)
    a1 = [dict(n0=10, stufe=st, dth0=0) for st in (0, 9, 14)]
    ng_schlitze(np.zeros(2000, dtype=np.int64), np.zeros(2000, dtype=np.int64), a1)
    melde(all(x["vollst"] and not x["crc_ok"] and x["pg"] == 0 and x["pu"] == 0 and x["e_hi"] == 0 for x in a0) and
          [x["bytes"] for x in a0] == [x["bytes"] for x in a1], "Nullstrom (Stufe 0, 9, 14): Schlitz läuft durch, "
          "crc_ok = 0, PG = PU = E = 0, Ergebnis wiederholbar (its %s)" % [x["its"] for x in a0])

    # 3. Endgerät: Sendestrom der BS aus rahmen_fest (Sync-Block, DLCTRL mit Zuweisung), Kanal mit Verzögerung 3
    teil = {}
    asg_plan = {9: {0: 1, 1: 2, 2: 0, 3: 3}, 10: {0: 3, 1: 1, 2: 1, 3: 0}, 11: {0: 2, 1: 0, 2: 1, 3: 2}}
    st_code = {1: 2, 2: 10, 3: 7}                               # Broadcast: bc_stufe 2; Nutzer 2 (fremd) 10; Nutzer 3: 7
    nutz = {}
    for K in range(1, 12):
        p = asg_plan.get(K, {})
        a = [p.get(sl, 0) for sl in range(4)] + [0] * 6
        desc, nz = {}, {}
        for sl in range(4 if K % 8 else 3):
            if p.get(sl, 0):
                st = st_code[p[sl]]
                d = rf.muster(st, 1000 * K + sl)
                desc[sl] = (1, st, 0)
                nz[sl] = d
                nutz[(K, sl)] = (d, st, p[sl])
        teil[K] = dict(commit=True, assign=a, desc=desc, nutz=nz)
    sz = dict(rolle="bs", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, syncinfo=0x8080, teil=teil)
    tx = rf.rahmen(sz, 0, 12)
    D = 3 + 17                                                  # Kanal 3 + G33 16 + Vorausrechnung 1 (aus = hinter G33)
    ui = np.concatenate([np.zeros(3, dtype=np.int64), tx["aus_i"]])
    uq = np.concatenate([np.zeros(3, dtype=np.int64), tx["aus_q"]])
    rng2 = np.random.default_rng(9)
    ui = np.clip(ui + np.round(rng2.standard_normal(len(ui)) * 30).astype(np.int64), -32768, 32767)
    uq = np.clip(uq + np.round(rng2.standard_normal(len(uq)) * 30).astype(np.int64), -32768, 32767)
    # UE_ID: Nutzer 3 angemeldet, stufe_dl 7 (Unicast in K 10 und 9 slot 3); NG_CFG bc_stufe 2
    r = ue_empfang(ui, uq, dict(ue_id=0x713, ng_cfg=0x302))
    akq_K = [(a["s"] - D) // SF_SMP for a in r["akq"]]
    melde(akq_K[:1] == [8], "UE: Akquisition im Sync-Block von Unterrahmen 8 (%s)" % akq_K)
    dlc = [p for p in r["alt"] if p["art"] == "dlctrl"]
    melde(len(dlc) == 3 and all((p["worte"][0] >> 12) & 1 for p in dlc), "UE: DLCTRL in K 9, 10, 11 mit Prüfsumme (%d)" %
          len(dlc))
    erw = {}
    for (K, sl), (d, st, code) in nutz.items():
        if code == 1:
            erw[(K, sl)] = (PT_DLB, 1, d, st)
        elif code == 3:
            erw[(K, sl)] = (PT_DLU, 3, d, 7)
    ist = {}
    ok = True
    taus = []
    for s in r["schlitze"]:
        if s["empfang"]:
            K = (s["n0"] - D) // SF_SMP
            ist[(K, s["slot"])] = (s["typ"], s["userid"], s["bytes"], s["stufe"])
            q0 = (4, 19, 34, 49)[s["slot"]]
            ok &= s["n0"] == rf._pos(K, q0) + D and s["crc_ok"] and abs(s["tau8"]) <= 2
            taus.append(s["tau8"])
    melde(ist == erw, "UE: Schlitzwahl nach DLCTRL (Broadcast -> bc_stufe, eigener Nutzer -> stufe_dl, fremd/0 -> "
          "nichts), Nutzbytes = Sendebytes: %d Schlitze" % len(ist))
    melde(ok and len(ist) == len(erw) == 6, "UE: Lage n0 = Sendeposition + Laufzeit, Prüfsumme, Zeitlage |tau| <= 2/8 "
          "(tau8 %s)" % taus)
    pk = r["ng"]
    ok = len(pk) == len(ist)
    for p in pk:
        w = p["worte"]
        ok &= (w[1] >> 16) == p["frame"] and ((w[1] >> 8) & 1) == 1 and ((w[1] >> 7) & 1) == (p["sf"] & 1)
    melde(ok, "UE: je empfangenem Schlitz genau ein Paket 0xA6 mit Rahmen, Parität, crc_ok")
    r2 = ue_empfang(ui, uq, dict(ue_id=0x713, ng_cfg=0x30F))
    melde(sum(s["empfang"] for s in r2["schlitze"]) == 2, "UE: bc_stufe = 15 -> Broadcast-Schlitze werden nicht "
          "empfangen (bleiben 2 Unicast)")
    if "--nur-m2" not in sys.argv:
        selbsttest_c1(melde, ui, uq)
        selbsttest_c2(melde)
        if "--nur-c2" not in sys.argv:                          # --nur-c2: genau die 33 Prüfungen des Stands C2
            selbsttest_c3(melde)
    print("RAHMEN_FEST_RX %s (%d Prüfungen, %d fehlgeschlagen)" % ("PASS" if not fehler else "FAIL", n_ok[0] + len(fehler),
                                                                 len(fehler)))
    return not fehler


def selbsttest_nur_c3():
    """python3 rahmen_fest_rx.py --selbsttest-c3: nur die Prüfungen des Stands C3; letzte Zeile RAHMEN_FEST_RX_C3 PASS|FAIL"""
    erg = []

    def melde(ok, text):
        print("%-4s %s" % ("OK" if ok else "FAIL", text), flush=True)
        erg.append(bool(ok))
    selbsttest_c3(melde)
    print("RAHMEN_FEST_RX_C3 %s (%d Prüfungen, %d fehlgeschlagen)" % ("PASS" if all(erg) else "FAIL", len(erg),
                                                                    len(erg) - sum(erg)))
    return all(erg)


# ---------------------------------------------------------------------------------------------------- Selbsttest C1
EK_T, FR_T = 0x2A5C, 0x713E                               # eigene und fremde Kennung der Prüffälle
D_T = 3 + 17                                              # Kanal 3 + G33 16 + Vorausrechnung 1 (wie Prüfung 3)


def _nz(r, maske, stufe, h=0, ndi=0, rvi=0, f=0):
    """20 Nutzbit Format Z (c1_naht.md §7.1)"""
    return (r << 19) | (maske << 15) | (stufe << 11) | (h << 8) | (ndi << 4) | (rvi << 2) | f


def _k_von(frame, sfn):
    """Sende-Unterrahmen K der Prüfströme (Akquisition im Sync-Block von K = 8, also Rahmen 0 = K 8 … 15)"""
    return 8 + 8 * frame + sfn


def _c1_dl(plan, k_bis, rng, sigma=30.0, ablage_hz=0.0, sigma_k=None):
    """BS-Sendestrom mit Steuerworten (rahmen_fest, sw_en = 1) und Kanal → UE-Empfangsstrom. plan {K: [(kand, n, Kennung)
    | None, …]}; die BS sendet je Schlitz, den ein DL-Wort zuteilt (erstes Wort), das Prüfmuster rf.muster(Stufe,
    1000·K + Schlitz). sigma_k {K: σ} ersetzt σ im Unterrahmen K. → (ui, uq, teil, tx)"""
    import rahmen_fest as rf
    teil = {}
    for K in range(1, k_bis):
        sw, desc, nutz = [], {}, {}
        for x in plan.get(K, []):
            if x is None:
                sw.append(None)
                continue
            kand, n, kenn = x
            sw.append(dict(kand=kand, n=n, kennung=kenn))
            st, msk, rvi = (n >> 11) & 15, (n >> 15) & 15, (n >> 2) & 3
            if (n >> 19) & 1 or st == 15:
                continue
            for s in range(4):
                if (msk >> s) & 1 and (K % 8 or s < 3) and s not in desc:
                    desc[s] = (1, st, RV_FOLGE[rvi])
                    nutz[s] = rf.muster(st, 1000 * K + s)
        teil[K] = dict(commit=True, assign=[0] * 10, desc=desc, nutz=nutz, sw=sw)
    sz = dict(rolle="bs", sw_en=1, win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, syncinfo=0x8080, teil=teil)
    tx = rf.rahmen(sz, 0, k_bis)
    x = np.concatenate([np.zeros(3), tx["aus_i"]]) + 1j * np.concatenate([np.zeros(3), tx["aus_q"]])
    t = np.arange(len(x))
    if ablage_hz:
        x = x * np.exp(2j * np.pi * ablage_hz / 256000.0 * t)
    sg = np.full(len(x), float(sigma))
    for K, s_ in (sigma_k or {}).items():
        sg[max(0, rf._pos(K, 0) + D_T):rf._pos(K + 1, 0) + D_T] = s_
    x = x + (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * sg
    ui = np.clip(np.round(x.real), -32768, 32767).astype(np.int64)
    uq = np.clip(np.round(x.imag), -32768, 32767).astype(np.int64)
    return ui, uq, teil, tx


def _soll_treffer(plan, K, maske, ek, assoc, bc):
    """Blöcke, die die UE im Unterrahmen K finden muss (lesbar für die maske, Kennung passend)"""
    import rahmen_fest as rf
    aus = set()
    for x in plan.get(K, []):
        if x is None:
            continue
        kand, n, kenn = x
        s0, nn = rf.KAND_SE[kand]
        if not all((maske >> s) & 1 for s in range(s0, s0 + nn)):
            continue
        if (kenn == ek and assoc) or (kenn == 0xFFFF and bc) or (kenn == 0xFFFE and not assoc):
            aus.add(rf.steuerblock(n, kenn))
    return aus


def selbsttest_c1(melde, ui_m2, uq_m2):
    """Stand C1 (sw_en = 1): Fälle der Aufgabe C1.3 – alle fünf Kandidaten, alle drei Klassen, 0 bis 3 Worte, Stufen 0
    und 14, DL und UL, Rauschen nahe der Schwelle, Frequenzablage mit Einschwingen des Kontexts, verlorene Schlitze"""
    import rahmen_fest as rf
    import steuer_fest as swf
    rng = np.random.default_rng(1311)
    # C1-1 Tafel
    w = [int(z.split("//")[0], 16) for z in open(os.path.join(NG, "rtl", "rom", "symtab_ng2.hex")) if z.split("//")[0].strip()]
    melde(w == SYMTAB2 and [a for a in range(256) if SYMTAB2[a] != SYMTAB[a]] == [0, 1, 2, 3, 64, 65, 66, 67] and
          [tafel_dl_c1(sfn, s)["art"] for sfn in (0, 1) for s in range(5)] == [1, 1, 1, 1, 0] * 2,
          "C1 Tafel: symtab_ng2 = ng/rtl/rom/symtab_ng2.hex, Art 1 genau in DL/DL-SF0 0–3")
    # C1-2 alter Empfang mit eigener Ablaufsteuerung: mit Tafel ng1 bitgleich zu UeAlt (Kopie von UeRxNG._symbol)
    ua, ub = UeAlt(), UeAltC1(tafel=um.tafel_dl)
    smp = list(zip([int(v) for v in ui_m2], [int(v) for v in uq_m2]))
    ua.feed(smp)
    ub.feed(smp)
    melde(ua.sym_log == ub.sym_log and ua.kanal == ub.kanal and [a["s"] for a in ua.akq] == [a["s"] for a in ub.akq]
          and len(ua.kanal) > 0, "C1 UeAltC1 mit Tafel ng1 = UeAlt (%d Symbole, %d Kanäle)" % (len(ua.sym_log), len(ua.kanal)))
    # C1-3 Paketformate (c1_naht.md §7.5, §7.6; ng_regs.yaml rxq_c)
    w5 = w5_wort(kennung=0x1234, prozess=5, neu=1, sendungen=2, platz=3, verloren=4, maske=6)
    ok = w5 == 0x1234B000 | (2 << 10) | (3 << 7) | (4 << 4) | 6
    E = dict(ang=np.array([[True, False, True, False, False]]), block=np.array([[0x8A153FF4C, 0, 0x48C24192D, 0, 0]]),
             art=np.array([[0, -1, 2, -1, -1]]))
    tb = swf.treffer_bytes(E, 0)
    p = sw_paket(0x0102, 5, 0x2A5C, 7, 5, tb, 0, -5, -3, 0xBEEF, (1 << 39) + 5, 3)
    ok &= p[:6] == [0xA7A00010, (0x0102 << 16) | (5 << 13) | (1 << 8) | (1 << 7) | 5, 0xFFFFFFFB, 0xFFFDBEEF,
                    0x8000 << 16, 0x2A5C0007]
    ok &= p[6:] == [0xA153FF4C, 0x08, 0x8C24192D, (2 << 16) | (2 << 8) | 4]          # yaml rxq_c.treffer
    ok &= paket_bytes(dict(worte=p)) == tb and zeile(dict(worte=p)).split()[5] == "2a5c0007"
    p0 = sw_paket(7, 3, 0x2A5C, 3, 0, [], VERL_FENSTER)
    ok &= p0 == [0xA7A00000, (7 << 16) | (3 << 13) | (1 << 7), 0, 0, 0, 0x2A5C0013] and zeile(dict(worte=p0)).endswith(" -")
    pv = a7_paket(PT_DLU, 0, 14, 9, 2, 3, 2, w5_wort(kennung=0x2A5C, prozess=1, neu=1, verloren=VERL_STAU))
    ok &= pv == [0xA700E000, (9 << 16) | (2 << 13) | (3 << 11) | (2 << 9), 0, 0, 0, 0x2A5C3020]
    pd = a7_paket(PT_UL, 5, 2, 9, 2, 3, 0, w5_wort(kennung=37, neu=1), True, 1, 7, -5, -3, 0xBEEF, 3, 4, list(range(65)))
    pa6 = ng_paket(PT_UL, 5, 2, 9, 2, 3, True, 1, 7, -5, -3, 0xBEEF, 3, 4, list(range(65)))
    ok &= pd[0] & 0x00FFFFFF == pa6[0] & 0x00FFFFFF and pd[1:5] == pa6[1:5] and pd[6:] == pa6[5:]
    ok &= (pd[0] >> 24) == 0xA7 and pd[5] == 0x00251000 and paket_bytes(dict(worte=pd)) == list(range(65))
    melde(ok, "C1 Pakete 0xA7: W5-Felder, Typ 10 mit zwei Treffern (Bytes block[7:0] … {kand}, {Kennungsart}, 0), Typ 10 "
          "verloren (len 0, W2–W4 = 0), Datenschlitz verloren (len 0), Datenpaket W0–W4 = 0xA6 bis aufs Magic")
    # C1-4 Schlitzsätze (Naht §5.3): erster zuteilender Treffer gilt, Stufe 15 teilt nicht zu, R = 1 → ue_dlctrl[11:8]
    blk = [rf.steuerblock(_nz(0, 0b0011, 15), EK_T), rf.steuerblock(_nz(0, 0b0110, 4, h=6, rvi=3), 0xFFFF),
           rf.steuerblock(_nz(1, 0b1010, 2), EK_T), rf.steuerblock(_nz(0, 0b1101, 9, h=2, rvi=2), EK_T),
           rf.steuerblock(_nz(1, 0b0101, 2), 0xFFFF)]
    E = dict(ang=np.array([[True] * 5]), block=np.array([blk]), art=np.array([[0, 1, 0, 0, 1]]),
             kenn=np.array([[EK_T, 0xFFFF, EK_T, EK_T, 0xFFFF]]))
    satz, dlc = steuer_saetze(E, 6)
    ok = [(x["art"], x["stufe"], x["rv"], x["prozess"], x["kand"]) if x else None for x in satz] == [
        (1, 9, 3, 2, 3), (2, 4, 1, 6, 1), (2, 4, 1, 7, 1), (1, 9, 3, 4, 3)]
    ok &= dlc == (1 | (2 << 2) | (2 << 4) | (1 << 6) | (0b1010 << 8) | (1 << 16) | (6 << 24))
    melde(ok, "C1 Schlitzsätze: erster zuteilender Treffer je Schlitz, Stufe 15 ohne Zuteilung, rv (0, 2, 3, 1)[Index], "
          "Prozess + Zahl der Maskenbits darunter, ue_dlctrl = %08x (R = 1 nur mit Kennungsart 0)" % dlc)

    # ------------------------------------------------------------------ C1-5 … C1-8 Strom A: ohne Ablage, Rauschen 30
    plan = {9: [(3, _nz(0, 3, 0), EK_T), (2, _nz(0, 4, 14), 0xFFFF), None],
            10: [(0, _nz(0, 8, 14), EK_T), (1, _nz(1, 15, 2), EK_T), (2, _nz(0, 1, 0), FR_T)],
            11: [(4, _nz(0, 5, 0, h=5, rvi=1), EK_T), None, None],
            12: [],
            13: [(0, _nz(0, 2, 0), 0xFFFE), (1, _nz(0, 1, 5), EK_T), (2, _nz(0, 4, 15), 0xFFFF)],
            14: [(0, _nz(0, 2, 14), EK_T), (2, _nz(0, 1, 0), EK_T), None],
            15: [(0, _nz(0, 1, 0), EK_T), (2, _nz(0, 4, 14), EK_T), None],
            16: [(0, _nz(0, 9, 0), EK_T), (1, _nz(0, 9, 0), EK_T), None],
            17: [(0, _nz(0, 1, 0), EK_T), (1, _nz(0, 2, 14, h=3), EK_T), (2, _nz(0, 1, 14), 0xFFFF)],
            18: [(4, _nz(0, 15, 0), 0xFFFF)]}
    ui, uq, teil, tx = _c1_dl(plan, 19, rng)
    id_n = EK_T | (1 << 16) | (1 << 17)
    id_v = Verlauf(id_n, [(rf._pos(12, 20) + D_T, EK_T | (1 << 17)), (rf._pos(13, 20) + D_T, id_n)])   # K 13: associated 0
    u2_v = Verlauf(0, [(rf._pos(14, 1) + D_T, 1), (rf._pos(14, 20) + D_T, 0)])                         # K 14: U2 → KU
    regs = dict(sw_en=1, ng_cfg=0x312, ng_ue_id=id_v, u2_akt=u2_v, maske={(0, 7): 4})                 # K 15: KT
    r = ue_empfang(ui, uq, regs)
    akq_K = [(a["s"] - D_T) // SF_SMP for a in r["akq"]]
    sb = {_k_von(s["frame"], s["sf"]): s for s in r["steuer"]}
    melde(akq_K[:1] == [8] and r["sync_gewinn"] == [r["akq"][0]["s"]] and sorted(sb) == list(range(9, 19)) and
          len(r["c_sw"]) == 10 and not r["ng"] and not [p for p in r["alt"] if p["art"] == "dlctrl"],
          "C1 UE: Akquisitionen in K %s, Sync-Gewinn nur bei der ersten (Re-Sync je Rahmen lässt den Kontext), je "
          "Unterrahmen K 9 … 18 genau ein Paket Typ 10, kein 0xA6, kein DLCTRL" % (akq_K,))
    ok, txt = True, []
    for K in range(9, 19):
        s = sb[K]
        ek, assoc, bc = s["ek"], s["associated"], s["bc"]
        soll = _soll_treffer(plan, K, s["maske"], ek, assoc, bc)
        ist = set(b for _, _, b in s["treffer"])
        ok &= ist == soll and len(ist) == len(s["treffer"])
        txt.append("%d:%d/%d" % (K, len(ist), len(soll)))
    E16 = sb[16]["E"]
    dopp = bool(E16["treffer"][0, 0] and E16["treffer"][0, 1] and not E16["ang"][0, 1])
    e9, e11 = sb[9]["E"], sb[11]["E"]
    al = bool(e9["treffer"][0, 3] and not e9["ang"][0, 3] and e11["treffer"][0, 4] and e11["treffer"][0, 3])
    kand_ist = sorted(set(c for s in r["steuer"] for c, _, _ in s["treffer"]))
    arten = sorted(set(a for s in r["steuer"] for _, a, _ in s["treffer"]))
    melde(ok and dopp and al and kand_ist == [0, 1, 2] and arten == [0, 1, 2],
          "C1 UE Treffer je Unterrahmen = gesendete lesbare Worte mit passender Kennung (%s), Kennungsarten %s, gemeldete "
          "Kandidaten %s; AL2/AL3-Worte treffen auch unter Kandidat 3/4 (Doppeltreffer, nicht gemeldet), dasselbe "
          "AL1-Wort in SE0 und SE1 einmal" % (" ".join(txt), arten, kand_ist))
    ok = [sb[K]["maske"] for K in range(9, 19)] == [7, 7, 7, 7, 7, 3, 4, 7, 7, 7]
    ok &= [sb[K]["E"]["aus"][0].sum() for K in (13, 14, 15)] == [5, 3, 1]
    ok &= [(x["worte"][1] & 63, x["worte"][5] & 7) for x in r["c_sw"]][5:7] == [(3, 3), (1, 4)]
    ok &= [len(sb[K]["treffer"]) for K in range(9, 19)] == [2, 2, 1, 0, 2, 1, 1, 1, 3, 1]
    melde(ok, "C1 UE Klassen: K0 (alle 5 Kandidaten), KU aus ue_u2_akt (Kandidaten 0, 1, 3), KT (nur 2); W1.durchlaeufe = "
          "Zahl der Kandidaten, W5.maske; 0, 1, 2, 3 Worte je Unterrahmen")
    # Datenschlitze: je zugeteilter Schlitz genau ein Paket, Bytes = Sendebytes, Typ/Stufe/rv/Prozess/Kennung aus dem Wort
    erw = {}
    for K in range(9, 19):
        s = sb[K]
        for k, x in enumerate(s["satz"]):
            if x is not None and (K % 8 or k < 3):
                erw[(K, k)] = x
    ok, n_st, typen, rvs = True, {}, set(), set()
    ist = {}
    for p in r["c_daten"]:
        K = _k_von(p["frame"], p["sf"])
        ist[(K, p["slot"])] = p
    ok &= sorted(ist) == sorted(erw)
    for (K, k), x in erw.items():
        p = ist.get((K, k))
        if p is None:
            continue
        d, st_, rv_ = teil[K]["nutz"][k], teil[K]["desc"][k][1], teil[K]["desc"][k][2]
        w_ = p["worte"]
        ok &= paket_bytes(p) == list(d) and (w_[1] >> 8) & 1 == 1 and (w_[0] >> 12) & 15 == st_ == x["stufe"]
        ok &= (w_[1] >> 9) & 3 == rv_ == x["rv"] and (w_[0] >> 20) & 15 == (0 if x["art"] == 1 else 1)
        ok &= w_[5] == w5_wort(kennung=x["kennung"], prozess=x["prozess"], neu=1) and (w_[0] >> 16) & 15 == 0
        n_st[st_] = n_st.get(st_, 0) + 1
        typen.add((w_[0] >> 20) & 15)
        rvs.add(rv_)
    melde(ok and sorted(n_st) == [0, 14] and typen == {0, 1} and rvs == {0, 2} and len(erw) == 16,
          "C1 UE Datenschlitze nach dem Steuerwort: %d Pakete 0xA7 (Stufen %s, Typen %s, rv %s), Bytes = Sendebytes, "
          "W5 = Kennung/Prozess/neu; nicht lesbare, fremde, Stufe-15- und SF0-Schlitz-3-Zuteilungen ohne Paket" % (
              len(ist), n_st, sorted(typen), sorted(rvs)))
    # Kontext: n zählt über SREF und Datenschlitze, erster Steuerbereich ohne Vorwissen
    jobs = sorted([(s["t_ent"], "sb", s) for s in r["steuer"]] + [(s["t_ent"], "ds", s) for s in r["schlitze"]
                                                                   if s["empfang"]], key=lambda x: x[0])
    nfolge = [x[2]["ktx_n"] for x in jobs]
    ok = nfolge == [min(j, 15) for j in range(len(nfolge))] and [x[2].get("vorw", 1) for x in jobs][:2] == [0, 1]
    ab = [float(sf.ablage_hz(s32(x[2]["ktx_aus_dtheta"]))) for x in jobs]
    ok &= max(abs(v) for v in ab) < 10.0
    reihe = [p["typ"] for p in r["c"]]
    ok &= reihe.index(PT_SW) == 0 and all(p["zeit"] < q_["zeit"] for p, q_ in zip(r["c_sw"], r["c_sw"][1:]))
    melde(ok, "C1 UE Kontext: n = 0, 1, 2 … über %d Aufträge (Steuerbereich und Datenschlitze gemeinsam), erster "
          "Steuerbereich „dreh“, danach „wiener“; Restablage ohne Ablage |%.1f| Hz höchstens" % (
              len(jobs), max(abs(v) for v in ab)))
    # verlorene Schlitze (eingespeist): Paket len 0 mit Ursache, Kontext nach Fenster/Stau n = 0
    rv_ = ue_empfang(ui, uq, dict(regs, verlust={(0, 1, 1): VERL_STAU, (0, 3, "sw"): VERL_FENSTER}))
    pv = {(p["frame"], p["sf"], p["slot"]): p for p in rv_["c_daten"]}
    sv = {(p["frame"], p["sf"]): p for p in rv_["c_sw"]}
    sl = {(s["frame"], s["sf"], s["slot"]): s for s in rv_["schlitze"]}
    ok = (pv[(0, 1, 1)]["worte"][0] & 0xFFF) == 0 and (pv[(0, 1, 1)]["worte"][5] >> 4) & 7 == VERL_STAU
    ok &= sv[(0, 3)]["worte"][5] == w5_wort(kennung=EK_T, verloren=VERL_FENSTER, maske=7) and \
        (sv[(0, 3)]["worte"][0] & 0xFFF) == 0
    ok &= not any(p["frame"] == 0 and p["sf"] == 3 for p in rv_["c_daten"])
    ok &= sl[(0, 1, 1)]["ktx_aus_n"] == 0 and sl[(0, 1, 1)]["ktx_aus_dtheta"] == sl[(0, 1, 1)]["ktx_dtheta"]
    ok &= sl[(0, 1, 2)]["ktx_n"] == 0 and sl[(0, 1, 2)]["ktx_dtheta"] == sl[(0, 1, 2)]["dth0"]
    ok &= len(rv_["c"]) == len(r["c"]) - 2
    melde(ok, "C1 UE verlorene Schlitze (eingespeist): Datenschlitz Stau → Paket len 0, W5.verloren 2; Steuerbereich "
          "Fenster → Typ 10 len 0, verloren 1, keine Datenschlitze im Unterrahmen; Kontext danach n = 0 mit Δθ des Auftrags")

    # ------------------------------------------------------------------ C1-9 Strom B: Ablage +150 Hz, Einschwingen
    planb = {K: [(2, _nz(0, 1, 7), EK_T), None, None] if K % 2 else [(4, _nz(0, 3, 0), EK_T)] for K in range(9, 19)}
    ui, uq, teilb, _ = _c1_dl(planb, 19, rng, sigma=30.0, ablage_hz=150.0)
    d150 = int(round(150.0 / 256000.0 * 4294967296.0))
    t_w = rf._pos(15, 25) + D_T                              # NG_KTX = 150 + 40 Hz (falsch) mitten in K 15
    t_c = rf._pos(17, 25) + D_T                              # NG_KTX_ST.clr mitten in K 17
    w_val = d150 + int(round(40.0 / 256000.0 * 4294967296.0))
    rb = ue_empfang(ui, uq, dict(sw_en=1, ng_ue_id=id_n, ng_ktx=[(t_w, w_val)], ng_ktx_st=[(t_c, 0x100)]))
    jobs = sorted([(s["t_ent"], s) for s in rb["steuer"]] + [(s["t_ent"], s) for s in rb["schlitze"] if s["empfang"]],
                  key=lambda x: x[0])
    rest = [float(sf.ablage_hz(s32(x[1]["ktx_aus_dtheta"] - d150))) for x in jobs]
    nach_w = [x[1] for x in jobs if x[0] > t_w][0]
    nach_c = [x[1] for x in jobs if x[0] > t_c][0]
    gut_w = sum(len(s["treffer"]) for s in rb["steuer"])
    crc_b = sum((p["worte"][1] >> 8) & 1 for p in rb["c_daten"])
    ok = gut_w == 10 and crc_b == len(rb["c_daten"]) == 15 and rb["steuer"][0]["vorw"] == 0
    ok &= nach_w["ktx_n"] == 1 and nach_w["ktx_dtheta"] == s32(w_val) and nach_c["ktx_n"] == 0
    vor = [v for (t, _), v in zip(jobs, rest) if t < t_w][2:]
    zw = [v for (t, _), v in zip(jobs, rest) if t_w < t < t_c]
    ok &= max(abs(v) for v in vor) < 15.0 and all(abs(v) < 15.0 for v in rest[-3:])
    ok &= 10.0 < zw[0] < 30.0 and abs(zw[-1]) < zw[0] / 2.0         # +40 Hz: erst Hälfte, dann Viertel je Auftrag
    melde(ok, "C1 UE Ablage +150 Hz: alle %d Worte, %d/%d Datenschlitze mit Prüfsumme; Restablage des Kontexts nach "
          "jedem Auftrag %s Hz (erster Steuerbereich „dreh“ aus SYNC_CFO); NG_KTX (+40 Hz falsch) setzt n = 1 und Δθ, "
          "der Fehler klingt mit 2^−sh ab; NG_KTX_ST.clr → n = 0, neu geschätzt" % (
              gut_w, crc_b, len(rb["c_daten"]), " ".join("%+.0f" % v for v in rest)))

    # ------------------------------------------------------------------ C1-10 Strom C: Rauschen nahe der Schwelle
    # Schwellen Festkomma (ii) aus ergebnis/steuer_fest.txt: AL3 −0,92 dB, AL2 +0,55 dB; hier je +0,5 dB darüber.
    # Es/N0 je Zelle aus der gemessenen Sendeleistung P der SE-Symbole: Es/N0 = 64·P / (44·2σ²) (Rechenweg im Kopf
    # ergebnis/rahmen_fest_rx.txt, Abschnitt C1.3)
    planc = {K: [(3, _nz(0, 1, 0), EK_T)] if K % 2 else [(4, _nz(0, 1, 0), EK_T)] for K in range(9, 16)}
    ui0, uq0, _, txc = _c1_dl(planc, 17, np.random.default_rng(77), sigma=0.0)
    idx = np.concatenate([np.arange(rf._pos(K, q), rf._pos(K, q) + SYM) for K in range(9, 16) for q in (0, 1)])
    P = float(np.mean(txc["aus_i"][idx].astype(np.float64) ** 2 + txc["aus_q"][idx].astype(np.float64) ** 2))
    es_db = {K: (1.05 if K % 2 else -0.42) for K in range(9, 16)}
    sig = {K: float(np.sqrt(64.0 * P / (88.0 * 10 ** (es_db[K] / 10.0)))) for K in range(9, 16)}
    n_ok_c, n_c, falsch, kand_c = 0, 0, 0, {}
    for lauf in range(3):
        ui, uq, _, _ = _c1_dl(planc, 17, np.random.default_rng(100 + lauf), sigma=30.0, sigma_k=sig)
        rc = ue_empfang(ui, uq, dict(sw_en=1, ng_ue_id=id_n))
        for s in rc["steuer"]:
            K = _k_von(s["frame"], s["sf"])
            if K not in planc:
                continue
            soll = _soll_treffer(planc, K, s["maske"], EK_T, 1, 1)
            ist = set(b for _, _, b in s["treffer"])
            n_c += len(soll)
            n_ok_c += len(ist & soll)
            falsch += len(ist - soll)
            for c_, _, _ in s["treffer"]:
                kand_c[c_] = kand_c.get(c_, 0) + 1
    melde(falsch == 0 and n_c == 21 and n_ok_c >= 18,
          "C1 UE Rauschen nahe der Schwelle (AL2 bei %+.2f dB, AL3 bei %+.2f dB je Zelle, P = %.0f, σ %.0f/%.0f, 3 × 7 "
          "Unterrahmen): %d/%d Worte gefunden, %d falsche Treffer, gemeldete Kandidaten %s" % (
              es_db[9], es_db[10], P, sig[9], sig[10], n_ok_c, n_c, falsch, dict(sorted(kand_c.items()))))

    # ------------------------------------------------------------------ C1-11 BS: UL-Schlitze nach RX_DESC
    snd = sf.Sender()
    rx0 = 17
    nK = 3
    n = rx0 + nK * SF_SMP + 400
    x = np.zeros(n, dtype=np.complex128)

    def desc(st, nutzer, rv=0):
        return (st << 12) | (rv << 10) | (1 << 9) | nutzer
    # Zusammenbau C1: mit RV_BS_C1 läuft Schlitz (1, 2) mit rv 3 (eine erste Sendung mit rv 3 ist in Stufe 9 für sich
    # dekodierbar, mit rv 2 oder 1 nicht – nachgerechnet am 2026-11-28); ohne RV_BS_C1 mit rv 2, das dann nicht wirkt
    rv_t = 3 if RV_BS_C1 else 2
    rxd = {0: [desc(0, 37), desc(14, 2), KEIN_EMPFANG, desc(3, 9)], 1: [desc(14, 2), desc(0, 37), desc(9, 63, rv=rv_t),
                                                                        desc(0, 5)]}
    stumm = {(1, 1)}                                         # zugeteilt, aber nichts gesendet
    gesendet = {}
    for K in range(nK):
        for sl in range(4):
            if K % 8 == 0 and sl == 3:
                continue
            st = (rxd.get(K, [KEIN_EMPFANG] * 4)[sl] >> 12) if K in rxd else (2 if sl == 0 else 15)
            if st == 15 or (K, sl) in stumm:
                continue
            d = rf.zufall(st, rng)
            cs = crc.crc16(d[:-2])
            d[-2:] = [cs >> 8, cs & 255]
            # Zusammenbau C1: gesendet wird mit dem rv des Deskriptors, wenn die BS es schon in C1 benutzt (RV_BS_C1)
            rv_s = ((rxd[K][sl] >> 10) & 3) if (RV_BS_C1 and K in rxd) else 0
            s = snd.sende(stufen.STUFEN[st][1], rf.kodiere(st, rv_s, d)[None])
            y = s["nach_i"][0] + 1j * s["nach_q"][0]
            b = rx0 + SYM * (SF_SYM * K + (0, 15, 34, 49)[sl])
            x[b - 16:b - 16 + len(y)] += y
            gesendet[(K, sl)] = (d, st)
    x = x * np.exp(2j * np.pi * -80.0 / 256000.0 * np.arange(n)) * 0.7
    x += (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * 40.0
    xi = np.clip(np.round(x.real), -32768, 32767).astype(np.int64)
    xq = np.clip(np.round(x.imag), -32768, 32767).astype(np.int64)
    r = bs_empfang(xi, xq, dict(sw_en=1, rx0=rx0, rx_desc=rxd, verlust={(0, 1, 3): VERL_DEKODER}))
    pk = {(p["K"], p["slot"]): p for p in r["c"]}
    ok = sorted(pk) == [(0, 0), (0, 1), (1, 0), (1, 1), (1, 2), (1, 3)] and not r["alt"] and not r["ng"]
    n_gut = 0
    for (K, sl), p in pk.items():
        w_ = p["worte"]
        dd = rxd[K][sl]
        ok &= (w_[0] >> 24) == 0xA7 and (w_[0] >> 20) & 15 == PT_UL and (w_[0] >> 16) & 15 == (dd & 15)
        ok &= w_[5] == w5_wort(kennung=dd & 63, neu=1, verloren=p["verloren"])
        ok &= (w_[1] >> 9) & 3 == (((dd >> 10) & 3) if RV_BS_C1 else 0)      # W1.rv = RX_DESC.rv (c1_naht.md §6.2)
        if (K, sl) in gesendet and p["verloren"] == 0:
            ok &= paket_bytes(p) == gesendet[(K, sl)][0] and (w_[1] >> 8) & 1 == 1
            n_gut += 1
            ok &= abs(sf.ablage_hz(s32(w_[2])) + 80.0) < 30.0
        elif p["verloren"]:
            ok &= (w_[0] & 0xFFF) == 0 and w_[2:5] == [0, 0, 0]
        else:
            ok &= (w_[1] >> 8) & 1 == 0                      # zugeteilt ohne Sendung: Paket mit crc_ok = 0
    ok &= pk[(1, 3)]["verloren"] == VERL_DEKODER and [p["slot"] for p in r["c"]] == [0, 1, 0, 1, 2, 3]
    melde(ok and n_gut == 4, "C1 BS: UL-Schlitze nach RX_DESC (Stufen 0, 9, 14; Stufe 15 und fehlender Latch ohne "
          "Empfang), Nutzer 6 bit in W5 (37, 63), W0.userid = Nutzer[3:0], rv aus RX_DESC %s (ein Schlitz mit rv %d), %d "
          "Pakete mit Sendebytes, zugeteilt ohne Sendung → crc_ok 0, Dekoder verloren → len 0" % (
              "wirkt schon in C1: Decoder und W1.rv" if RV_BS_C1 else "in C1 ohne Wirkung", rv_t, n_gut))
    # sw_en = 0 ausdrücklich = Vorgabe
    a = bs_empfang(xi, xq, dict(rx0=rx0))
    b = bs_empfang(xi, xq, dict(rx0=rx0, sw_en=0))
    melde([zeile(p) for p in a["pakete"]] == [zeile(p) for p in b["pakete"]] and not a["ng"] and "c" not in a,
          "C1 sw_en = 0 ausdrücklich: Stand M2 (keine Pakete 0xA7)")


# ---------------------------------------------------------------------------------------------------- Selbsttest C2
EK_N = 0x1234                                             # Kennung der Rechenbeispiele der C2-Naht §11
ES_HARQ = 11.5                                            # Es/N0 je Zelle der HARQ-Ströme: Stufe 9 (1 % bei 14,88 dB,
#                                                           ergebnis/leiter.txt:13) fällt mit einer Sendung, trägt mit zwei
P_SCHLITZ = 62378636.0                                    # mittlere Leistung |y|² eines Datenschlitzes hinter G33 (gemessen
#                                                           an Stufe 9, 950 Werte; Lauf probe2.py des Arbeitspakets C2.6)


def _sigma(es_db, gewinn=1.0):
    """Rauschen je Komponente für Es/N0 je Datenzelle: Es/N0 = 64·P/(44·2σ²) (wie Selbsttest C1-10)"""
    return float(np.sqrt(64.0 * P_SCHLITZ * gewinn * gewinn / (88.0 * 10 ** (es_db / 10.0))))


def _rund16(x):
    return (np.clip(np.round(x.real), -32768, 32767).astype(np.int64),
            np.clip(np.round(x.imag), -32768, 32767).astype(np.int64))


def _c2_dl(teil, k_bis, rng, sigma):
    """BS-Sendestrom (rahmen_fest, sw_en = 1) aus einem fertigen Plan teil {K: dict(sw, desc, nutz)} und Kanal wie
    _c1_dl (Verzögerung 3, Rauschen σ) → UE-Empfangsstrom (ui, uq)"""
    import rahmen_fest as rf
    voll = {K: dict(dict(commit=True, assign=[0] * 10, desc={}, nutz={}, sw=[]), **teil.get(K, {})) for K in range(1, k_bis)}
    sz = dict(rolle="bs", sw_en=1, win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, syncinfo=0x8080, teil=voll)
    tx = rf.rahmen(sz, 0, k_bis)
    x = np.concatenate([np.zeros(3), tx["aus_i"]]) + 1j * np.concatenate([np.zeros(3), tx["aus_q"]])
    x = x + (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * float(sigma)
    return _rund16(x)


def _rxd(stufe, nutzer, rv=0, neu=1, platz=0):
    """RX_DESC-Eintrag {stufe, rv, neu, platz, nutzer} (c2_naht.md §7.3)"""
    return (stufe << 12) | (rv << 10) | (neu << 9) | (platz << 6) | nutzer


def selbsttest_c2(melde):
    """Stand C2: Formate und Rechenbeispiele der C2-Naht §11, HARQ am UE (Merker, Kombination, clr, Verlust,
    Stufenwechsel) und an der BS (RX_DESC, Sendungszähler), Klassen KT/KTU, Tonpakete der BS aus einem UE-Sendestrom"""
    import rahmen_fest as rf
    tf = _tf()
    # ------------------------------------------------------------------ C2-1 Tafel, Formate, Rechenbeispiele §11
    ok = SYMTAB3 == rf.SYMTAB3 and [(tafel_ul3(s_, q_)["typ"], tafel_ul3(s_, q_)["slot"]) for s_ in (0, 1) for q_ in (14, 30, 32)] \
        == [(13, 0), (13, 1), (8, 1)] * 2 and tafel_ul(1, 30)["typ"] == T_ULCTRL
    ok &= w5_wort(kennung=EK_N, prozess=3, neu=1, platz=3) == 0x12347180                       # §11 Nr. 2, V1
    ok &= w5_wort(kennung=EK_N, prozess=3, neu=0, sendungen=1, platz=3) == 0x12346580          # §11 Nr. 2, V2
    ok &= _rxd(9, 3, rv=2, neu=0, platz=5) == 0x9943 and w5_wort(kennung=3, sendungen=1, platz=5) == 0x00030680   # Nr. 3
    nz = [0x51, 0, 0x40, 0, 0, 0] + list(range(100, 144)) + [0x34, 0x12]
    p = ton_paket(0x0102, 5, 1, nz, 0xBEEF)
    ok &= p[:6] == [0xA7800034, (0x0102 << 16) | (5 << 13) | (1 << 11) | (1 << 8) | (1 << 7) | 4, 0, 0x0000BEEF, 0, 0]
    ok &= len(p) == 19 and paket_bytes(dict(worte=p)) == nz and p[6] == 0x00400051 and p[18] == 0x12348F8E
    ok &= ton_paket(7, 2, 0, None, verloren=1) == [0xA7800000, (7 << 16) | (2 << 13), 0, 0, 0, 0x10]
    ok &= ton_paket(7, 3, 0, [0] * 52, 9)[:6] == [0xA7800034, (7 << 16) | (3 << 13) | (1 << 7), 0, 9, 0, 0]
    ok &= sw_paket(7, 3, EK_N, 0, 0, [], VERL_NICHT_HOERBAR) == [0xA7A00000, (7 << 16) | (3 << 13) | (1 << 7), 0, 0, 0, 0x12340050]
    v1, v2, v3 = 0x3CA70, 0x3CA20, 0x14B24
    ok &= [_nz(0, 7, 9, h=2, ndi=7), _nz(0, 7, 9, h=2, ndi=2), _nz(0, 2, 9, h=3, ndi=2, rvi=1)] == [v1, v2, v3]
    E = dict(ang=np.array([[True, True, False, False, False]]),
             block=np.array([[rf.steuerblock(v2, EK_N), rf.steuerblock(_nz(0, 8, 0, h=7), 0xFFFF), 0, 0, 0]]),
             art=np.array([[0, 1, -1, -1, -1]]), kenn=np.array([[EK_N, 0xFFFF, 0, 0, 0]]))
    s1, _ = steuer_saetze(E, 3, harq_en=1)
    s0, _ = steuer_saetze(E, 3)
    ok &= [(x["art"], x["prozess"], x["platz"], x["neu"], x["rv"]) for x in s1] == [(1, 2, 2, 0, 0), (1, 3, 3, 1, 0),
                                                                                  (1, 4, 4, 0, 0), (2, 7, 7, 0, 0)]
    ok &= [(x["prozess"], x["platz"], x["neu"]) for x in s0] == [(2, 0, 1), (3, 0, 1), (4, 0, 1), (7, 0, 1)]
    H = _Harq()
    w_ = [H.entscheid(pp, 1) for pp in (2, 3, 4)]                    # V1: Prozesse 2, 3, 4 unbekannt → Wechsel
    snd = [H.annahme(pp, H.neu_ue(1, pp), 1) for pp in (2, 3, 4)]
    st1 = H.st()
    w_ += [H.entscheid(pp, d_) for pp, d_ in ((2, 0), (3, 1), (4, 0))]   # V2: 2 und 4 neu, 3 Wiederholung
    neu2 = [H.neu_ue(1, pp) for pp in (2, 3, 4)]
    snd += [H.annahme(pp, nn, 1) for pp, nn in zip((2, 3, 4), neu2)]
    ok &= w_ == [True, True, True, True, False, True] and neu2 == [1, 0, 1] and snd == [0, 0, 0, 0, 1, 0]
    ok &= st1 == 0x1C1C1C and H.st() == 0x1C1C08 and H.komb == 1    # NG_HARQ: ndi 0x08, bekannt 0x1C, gilt 0x1C
    H.clr()
    ok &= H.st() == 0x000008 and H.s[3] == 2 and H.neu_ue(2, 3) == 1
    ok &= [_schalter(r_, "harq_en", 5) for r_ in (dict(sw_en=1, ng_cfg=0x372), dict(sw_en=1, ng_cfg=0x312),
                                                  dict(ng_cfg=0x362), dict(sw_en=1, harq_en=1), dict(sw_en=0, harq_en=1),
                                                  dict(sw_en=1, ng_cfg=Verlauf(0x312, [(5, 0x372)])))] == [1, 0, 0, 1, 0, 1]
    ok &= [_schalter(dict(sw_en=1, ng_cfg=v_), "ton_en", 6) for v_ in (0x372, 0x332, 0x352)] == [1, 0, 1] and C2
    ok &= NG_TON_RESET == (tf.XM_VORGABE << 16) | (tf.XN_VORGABE << 8) | tf.C16_VORGABE     # Register = Vorgaben des Tonmodells
    melde(ok, "C2 Formate: symtab_ng3 = rahmen_fest.SYMTAB3 (UL 14/30 Typ 13, UL 32 ULCTRL), W5 der Naht §11 Nr. 2/3 "
          "(0x12347180, 0x12346580, RX_DESC 0x9943 → 0x00030680), Paket Typ 8 (Kopf, 52 Byte, Maske 51 00 40 → 4 Töne; "
          "verloren → len 0), Typ 10 mit verloren 5, Schlitzsatz mit platz = Prozess und neu = NDI (block[20 + k]), "
          "Merker V1/V2 → NG_HARQ 0x1C1C08, Schalter aus NG_CFG[5]/[6] nur mit sw_en, NG_TON-Rücksetzwert = Vorgaben "
          "von ton_fest")

    # ------------------------------------------------------------------ C2-2/3 UE: Strom D mit Wiederholungen
    rng = np.random.default_rng(2611)
    A0, A1, A2 = rf.muster(9, 100), rf.muster(9, 101), rf.muster(9, 102)
    B0, B2 = rf.muster(9, 110), rf.muster(9, 112)
    R7, C5, D5, E7 = rf.muster(0, 300), rf.muster(0, 400), rf.muster(2, 500), rf.muster(0, 310)

    def wort(kand, n, kenn=EK_N):
        return dict(kand=kand, n=n, kennung=kenn)
    w5a = _nz(0, 1, 0, h=5, ndi=1)                                  # D0, Stufe 0, Prozess 5, NDI 1
    w5b = _nz(0, 1, 2, h=5, ndi=1)                                  # dasselbe mit Stufe 2
    w3n = _nz(0, 2, 9, h=3, ndi=2, rvi=0)                           # D1, Prozess 3, NDI 1, rv 0
    w7a, w7b = _nz(0, 1, 0, h=7, ndi=1), _nz(0, 2, 0, h=7, ndi=2)   # Prozess 7 mit der EK: D0 bzw. D1, Stufe 0, NDI 1
    rund = wort(1, _nz(0, 8, 0, h=7), 0xFFFF)                       # Rundsendung in D3 (Prozess 7, NDI 0), Wort in SE1
    teil = {9: dict(sw=[wort(4, v1)], desc={0: (1, 9, 0), 1: (1, 9, 0), 2: (1, 9, 0)}, nutz={0: A0, 1: A1, 2: A2}),
            10: dict(sw=[wort(4, _nz(0, 8, 0, h=7), 0xFFFF)], desc={3: (1, 0, 0)}, nutz={3: R7}),
            11: dict(sw=[wort(4, v2)], desc={0: (1, 9, 0), 1: (1, 9, 0), 2: (1, 9, 0)}, nutz={0: B0, 1: A1, 2: B2}),
            13: dict(sw=[wort(4, v3)], desc={1: (1, 9, 2)}, nutz={1: A1}),
            14: dict(sw=[wort(0, w3n), wort(1, w7a)], desc={0: (1, 0, 0), 1: (1, 9, 0)}, nutz={0: E7, 1: A1}),
            15: dict(sw=[wort(0, v3), rund], desc={1: (1, 9, 2), 3: (1, 0, 0)}, nutz={1: A1, 3: R7}),
            16: dict(sw=[wort(4, w5a)], desc={0: (1, 0, 0)}, nutz={0: C5}),
            17: dict(sw=[wort(2, w5a)], desc={0: (1, 0, 0)}, nutz={0: C5}),
            18: dict(sw=[wort(0, w5b), wort(1, w7b)], desc={0: (1, 2, 0), 1: (1, 0, 0)}, nutz={0: D5, 1: E7}),
            19: dict(sw=[wort(4, w5b)], desc={0: (1, 2, 0)}, nutz={0: D5}),
            20: dict(sw=[wort(4, w5b)], desc={0: (1, 2, 0)}, nutz={0: D5})}
    ui, uq = _c2_dl(teil, 21, rng, _sigma(ES_HARQ))

    def t_(K, q_):
        return rf._pos(K, q_) + D_T
    id_n = EK_N | (1 << 16) | (1 << 17)
    regs = dict(sw_en=1, ng_cfg=0x332, ng_ue_id=id_n,                      # NG_CFG: sw_en und harq_en
                ng_harq=[(t_(13, 60), 0x80000000), (t_(14, 61), 0x00000000)],  # clr nach DL 13; Schreiben ohne [31] wirkt nicht
                t2_akt=Verlauf(0, [(t_(16, 60), 1), (t_(17, 20), 0), (t_(18, 60), 1), (t_(19, 20), 0)]),
                u2_akt=Verlauf(0, [(t_(18, 62), 1), (t_(19, 20), 0)]),
                verlust={(1, 0, 0): VERL_STAU, (1, 2, "sw"): VERL_NICHT_HOERBAR})
    r = ue_empfang(ui, uq, regs)
    sl = {(_k_von(s["frame"], s["sf"]), s["slot"]): s for s in r["schlitze"] if s["empfang"]}
    pk = {(_k_von(p["frame"], p["sf"]), p["slot"]): p["worte"] for p in r["c_daten"]}
    sb = {_k_von(s["frame"], s["sf"]): s for s in r["steuer"]}

    def feld(K, k):
        """(W5.neu, W5.sendungen, W5.platz, W5.prozess, W5.verloren, W1.rv, crc_ok, len) des Datenpakets"""
        w = pk[(K, k)]
        return ((w[5] >> 12) & 1, (w[5] >> 10) & 3, (w[5] >> 7) & 7, (w[5] >> 13) & 7, (w[5] >> 4) & 7, (w[1] >> 9) & 3,
                (w[1] >> 8) & 1, w[0] & 0xFFF)
    ok = sorted(pk) == [(9, 0), (9, 1), (9, 2), (10, 3), (11, 0), (11, 1), (11, 2), (13, 1), (14, 0), (14, 1), (15, 1),
                        (15, 3), (16, 0), (17, 0), (18, 0), (18, 1), (20, 0)]
    # V1: drei neue Blöcke, bei 11,5 dB mit einer Sendung nicht dekodierbar; W5 von D1 = 0x1234_7180
    ok &= [feld(9, k) for k in range(3)] == [(1, 0, 2, 2, 0, 0, 0, 260), (1, 0, 3, 3, 0, 0, 0, 260), (1, 0, 4, 4, 0, 0, 0, 260)]
    ok &= pk[(9, 1)][5] == 0x12347180 and sl[(9, 2)]["harq_st"] == 0x1C1C1C and [sl[(9, k)]["its"] for k in range(3)] == [20] * 3
    # Rundsendung auf Platz 7: immer neu, kein Merker
    ok &= feld(10, 3) == (1, 0, 7, 7, 0, 0, 1, 26) and paket_bytes(dict(worte=pk[(10, 3)])) == R7 and \
        (pk[(10, 3)][0] >> 20) & 15 == PT_DLB and sl[(10, 3)]["harq_st"] == 0x1C1C1C
    # V2: Prozess 2 und 4 neu, Prozess 3 Wiederholung mit rv 0 (zweite gleiche Sendung): W5 = 0x1234_6580
    ok &= [feld(11, k)[:6] for k in range(3)] == [(1, 0, 2, 2, 0, 0), (0, 1, 3, 3, 0, 0), (1, 0, 4, 4, 0, 0)]
    ok &= pk[(11, 1)][5] == 0x12346580 and sl[(11, 2)]["harq_st"] == 0x1C1C08 and not sl[(11, 1)]["wechsel"]
    # V3: dritte Sendung von A1 als eigenes Wort mit rv 2: rv 0 + rv 0 + rv 2 trägt
    ok &= feld(13, 1) == (0, 2, 3, 3, 0, 2, 1, 260) and paket_bytes(dict(worte=pk[(13, 1)])) == A1
    # NG_HARQ.clr: Prozess 3 unbekannt → dieselbe NDI gilt als neu (rv 0 allein fällt), danach rv 0 + rv 2 trägt
    ok &= feld(14, 1) == (1, 0, 3, 3, 0, 0, 0, 260) and sl[(14, 1)]["wechsel"] and sl[(14, 1)]["harq_st"] == 0x888888
    ok &= feld(15, 1) == (0, 1, 3, 3, 0, 2, 1, 260) and paket_bytes(dict(worte=pk[(15, 1)])) == A1
    # Prozess 7 mit der EK (K 14), dann Rundsendung auf Platz 7 (K 15: g[7] ← 0), dann dieselbe NDI noch einmal (K 18):
    # der Platz trägt den Block nicht mehr → neu 1 ohne Wechsel
    ok &= feld(14, 0) == (1, 0, 7, 7, 0, 0, 1, 26) and feld(15, 3) == (1, 0, 7, 7, 0, 0, 1, 26) and \
        sl[(15, 3)]["harq_st"] == 0x088888
    ok &= feld(18, 1) == (1, 0, 7, 7, 0, 0, 1, 26) and not sl[(18, 1)]["wechsel"] and sl[(18, 1)]["harq_st"] == 0xA8A8A8
    # verlorener Schlitz (Stau eingespeist): Paket len 0 mit neu 1; g bleibt 0 → die Wiederholung beginnt von selbst neu
    ok &= feld(16, 0) == (1, 0, 5, 5, VERL_STAU, 0, 0, 0) and sl[(16, 0)]["harq_st"] == 0x08A8A8
    ok &= feld(17, 0) == (1, 0, 5, 5, 0, 0, 1, 26) and not sl[(17, 0)]["wechsel"] and sl[(17, 0)]["harq_st"] == 0x28A8A8
    # Stufenwechsel auf demselben Prozess ohne NDI-Wechsel: W5.neu 0, sendungen 1, der Decoder beginnt den Platz leer
    ok &= feld(18, 0) == (0, 1, 5, 5, 0, 0, 1, 65) and sl[(18, 0)]["frisch"] and paket_bytes(dict(worte=pk[(18, 0)])) == D5
    ok &= feld(20, 0) == (0, 2, 5, 5, 0, 0, 1, 65) and not sl[(20, 0)]["frisch"]
    ok &= r["cnt_komb"] == 5 and r["harq"] == dict(ndi=0xA8, bekannt=0xA8, gilt=0xA8, st=0xA8A8A8)
    qk = [(x[1], x[2], x[3]) for x in r["q_ok"]]
    ok &= set(qk) >= {(0, 5, 1), (0, 6, 0), (0, 7, 1), (1, 1, 0), (1, 2, 0), (1, 2, 1), (1, 4, 0)} and \
        (0, 2, 3) not in qk and (0, 7, 3) not in qk and len(qk) == sum(
        (w[1] >> 8) & 1 for w in pk.values() if (w[0] >> 20) & 15 == PT_DLU)
    n_gut = sum((w[1] >> 8) & 1 for w in pk.values())
    melde(ok, "C2 UE HARQ (Es/N0 %.1f dB, Stufe 9): V1 drei neue Blöcke fallen (W5 0x12347180, 20 Durchläufe), "
          "Rundsendung auf Platz 7 immer neu, V2 gemischtes Wort (W5 0x12346580, NG_HARQ 0x1C1C08), V3 dritte Sendung mit "
          "rv 2 trägt; NG_HARQ.clr → dieselbe NDI gilt als neu; Rundsendung auf Platz 7 nimmt dem Prozess 7 den Block; "
          "Verlust lässt g stehen → nächste Sendung von selbst neu; "
          "Stufenwechsel → Decoder beginnt leer bei W5.neu 0; %d Datenpakete, %d mit Prüfsumme, cnt_komb %d" % (
              ES_HARQ, len(pk), n_gut, r["cnt_komb"]))
    # Klassen: K 17 KT (nur SE2, Kandidat 2), K 19 KTU (kein Auftrag, verloren 5, keine Datenschlitze, Kontext unberührt)
    c17, c19 = [p["worte"] for p in r["c_sw"] if _k_von(p["frame"], p["sf"]) in (17, 19)]
    ok = [sb[K]["maske"] for K in range(9, 21)] == [7, 7, 7, 7, 7, 7, 7, 7, 4, 7, 0, 7] and len(r["c_sw"]) == 12
    ok &= c17[5] == (EK_N << 16) | 4 and c17[1] & 63 == 1 and c17[0] & 0xFFF == 8 and [x[0] for x in sb[17]["treffer"]] == [2]
    ok &= c19 == [0xA7A00000, (1 << 16) | (3 << 13) | (1 << 7), 0, 0, 0, (EK_N << 16) | 0x50] and sb[19]["treffer"] == []
    ok &= not any(K == 19 for K, _ in pk) and sb[19]["ktx_aus_n"] == sb[19]["ktx_n"] and sb[19]["satz"] == [None] * 4
    ok &= sb[18]["verloren"] == 0 and len(sb[18]["treffer"]) == 2          # eingespeister Verlust 5 wirkt nicht (K 18 ist K0)
    ok &= (sl[(18, 1)]["ktx_aus_n"], sl[(18, 1)]["ktx_aus_dtheta"]) == (sb[19]["ktx_n"], sb[19]["ktx_dtheta"]) == (
        sb[20]["ktx_n"], sb[20]["ktx_dtheta"]) and sb[20]["ktx_n"] >= 2
    melde(ok, "C2 UE Klassen: KT aus ue_t2_akt (maske 100, ein Kandidat, Wort in SE2 gefunden), KTU aus ue_t2_akt und "
          "ue_u2_akt (kein Auftrag: Typ 10 len 0, W5 = {ek, verloren 5, maske 000}, keine Datenschlitze, das Kontext"
          "register bleibt: der Steuerbereich danach beginnt mit n = %d und Δθ des letzten Schlitzes davor); ein "
          "eingespeister Verlust 5 ohne Klasse KTU wirkt nicht" % sb[20]["ktx_n"])
    # Klasse KT ohne Abgriff: aus den eigenen Schlitzsätzen und UE_TON.qart (E bis DL 16, danach F)
    E_, B_, F_, AUS_ = 0, 1, 2, 3
    ok = [kt_modell([0, 0, 0, 0], 1, E_, E_), kt_modell([1, 1, 0, 0], 0, F_, E_), kt_modell([1, 1, 1, 0], 0, F_, B_),
          kt_modell([1, 0, 0, 0], 0, E_, F_), kt_modell([1, 1, 1, 1], 1, E_, AUS_), kt_modell([0, 1, 0, 0], 0, B_, B_, 0),
          kt_modell([2, 2, 2, 0], 2, E_, E_), kt_modell([0, 0, 1, 0], 0, AUS_, B_)] == [1, 0, 1, 0, 0, 0, 0, 1]
    rk = ue_empfang(ui, uq, dict(sw_en=1, ng_cfg=0x372, ng_ue_id=id_n,
                                 ue_ton=Verlauf(rf.ue_ton_wert(0, 0, E_, 0), [(t_(16, 30), rf.ue_ton_wert(0, 0, F_, 0))])))
    sk = {_k_von(s["frame"], s["sf"]): s for s in rk["steuer"]}
    ok &= [sk[K]["maske"] for K in range(9, 21)] == [7, 4, 7, 4, 7, 4, 7, 4, 7, 7, 7, 7]
    ok &= [sk[K]["t2_modell"] for K in range(9, 21)] == [0, 1, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0]
    ok &= [len(sk[K]["treffer"]) for K in range(9, 21)] == [1, 0, 1, 0, 1, 0, 2, 0, 1, 2, 1, 1]
    ok &= not any(sk[K]["t2_unsicher"] for K in range(9, 21)) and "t2_modell" not in sb[9]
    melde(ok, "C2 UE Klasse KT ohne Abgriff (kt_modell aus Schlitzsätzen und UE_TON): nach jedem Unterrahmen mit einem "
          "Schlitz D0 … D2 für die EK ist der nächste Steuerbereich KT (dessen AL3-/SE0-/SE1-Worte bleiben ungelesen), "
          "D3 als Rundsendung zählt nicht, mit Art F nie; Einzelfälle: D3 des Vorgängers, D0/D1 nach T1 mit F gemeldet, "
          "aus, ohne Freigabe")

    # ------------------------------------------------------------------ C2-4 BS: Wiederholung nach RX_DESC
    snd_ = sf.Sender()
    rx0 = 17
    n = rx0 + 4 * SF_SMP + 400
    X9, Y2, Z0 = rf.muster(9, 700), rf.muster(2, 701), rf.muster(0, 702)
    plan = {(1, 0): (X9, 9, 0, 1, 5, 3), (1, 1): (X9, 9, 2, 0, 5, 3), (1, 2): (X9, 9, 3, 0, 5, 3), (1, 3): (X9, 9, 1, 0, 5, 3),
            (2, 0): (X9, 9, 0, 0, 5, 3), (2, 1): (Y2, 2, 0, 0, 5, 3), (2, 2): (Y2, 2, 0, 1, 5, 3), (2, 3): (Z0, 0, 0, 0, 1, 37),
            (3, 0): (Z0, 0, 0, 0, 1, 37), (3, 1): (Z0, 0, 0, 0, 1, 37), (3, 3): (Z0, 0, 0, 1, 7, 63)}
    rxd = {K: [KEIN_EMPFANG] * 4 for K in (1, 2, 3)}
    x = np.zeros(n, dtype=np.complex128)
    for (K, s_), (d_, st, rv, neu, platz, nutzer) in plan.items():
        rxd[K][s_] = _rxd(st, nutzer, rv, neu, platz)
        y = snd_.sende(stufen.STUFEN[st][1], rf.kodiere(st, rv, d_)[None])
        y = y["nach_i"][0] + 1j * y["nach_q"][0]
        b = rx0 + SYM * (SF_SYM * K + (0, 15, 34, 49)[s_])
        x[b - 16:b - 16 + len(y)] += y
    x = x * np.exp(2j * np.pi * 25.0 / 256000.0 * np.arange(n)) * 0.7
    x += (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * _sigma(ES_HARQ, 0.7)
    xi, xq = _rund16(x)
    rb = bs_empfang(xi, xq, dict(sw_en=1, harq_en=1, rx0=rx0, rx_desc=rxd, verlust={(0, 3, 0): VERL_STAU}))
    pb = {(p["K"], p["slot"]): p["worte"] for p in rb["c"]}

    def feldb(K, k):
        """(W5.neu, sendungen, platz, Nutzer, verloren, W1.rv, crc_ok) des Datenpakets der BS"""
        w = pb[(K, k)]
        return ((w[5] >> 12) & 1, (w[5] >> 10) & 3, (w[5] >> 7) & 7, w[5] >> 16, (w[5] >> 4) & 7, (w[1] >> 9) & 3, (w[1] >> 8) & 1)
    ok = [k_ for k_ in pb] == sorted(plan) and rxd[1][1] == 0x9943 and pb[(1, 1)][5] == 0x00030680 and not rb["c_ton"]
    ok &= [feldb(1, k) for k in range(4)] == [(1, 0, 5, 3, 0, 0, 0), (0, 1, 5, 3, 0, 2, 1), (0, 2, 5, 3, 0, 3, 1),
                                              (0, 3, 5, 3, 0, 1, 1)]
    ok &= [feldb(2, k) for k in range(4)] == [(0, 3, 5, 3, 0, 0, 1), (0, 3, 5, 3, 0, 0, 1), (1, 0, 5, 3, 0, 0, 1),
                                              (0, 0, 1, 37, 0, 0, 1)]
    ok &= [feldb(3, k) for k in (0, 1, 3)] == [(0, 1, 1, 37, VERL_STAU, 0, 0), (0, 1, 1, 37, 0, 0, 1), (1, 0, 7, 63, 0, 0, 1)]
    bs_s = {(s["K"], s["slot"]): s for s in rb["schlitze"] if s["empfang"]}
    ok &= bs_s[(2, 1)]["frisch"] and bs_s[(2, 3)]["frisch"] and not bs_s[(2, 0)]["frisch"] and rb["cnt_komb"] == 7
    ok &= all(paket_bytes(dict(worte=pb[k_])) == plan[k_][0] for k_ in plan if k_ not in ((1, 0), (3, 0)))
    ok &= pb[(3, 0)][0] & 0xFFF == 0 and bs_s[(1, 0)]["its"] == 20
    # derselbe Strom mit harq_en = 0: jede Sendung für sich (W5 wie C1), die Sendungen mit rv 2, 3, 1 allein fallen
    r0 = bs_empfang(xi, xq, dict(sw_en=1, ng_cfg=0x312, rx0=rx0, rx_desc=rxd, verlust={(0, 3, 0): VERL_STAU}))
    p0 = {(p["K"], p["slot"]): p["worte"] for p in r0["c"]}
    ok &= all(w[5] == w5_wort(kennung=plan[k_][5], neu=1, verloren=(w[5] >> 4) & 7) for k_, w in p0.items())
    ok &= [(p0[(1, k)][1] >> 8) & 1 for k in range(4)] == [0, 0, 0, 0] and r0["cnt_komb"] == 0 and sorted(p0) == sorted(pb)
    ok &= [(w[1] >> 9) & 3 for w in p0.values()] == [(w[1] >> 9) & 3 for w in pb.values()]
    melde(ok, "C2 BS HARQ: rv, neu, platz aus RX_DESC (0x9943 → W1.rv 2, W5 0x00030680), vier Sendungen rv 0, 2, 3, 1 auf "
          "Platz 5 (erste fällt mit 20 Durchläufen, ab der zweiten mit Prüfsumme), sendungen 0, 1, 2, 3, 3 (sättigt), "
          "Stufenwechsel und unbenutzter Platz bei neu 0 → Decoder beginnt leer, Verlustpaket ohne Zählerschritt, "
          "cnt_komb %d; mit harq_en = 0 derselbe Strom wie C1 (W5 neu 1, keine Kombination)" % rb["cnt_komb"])

    # ------------------------------------------------------------------ C2-5 BS: Tonpakete aus einem UE-Sendestrom
    E_, B_ = rf.QART_E, rf.QART_B
    u0, u1, u2 = rf.muster(0, 801), rf.muster(2, 802), rf.muster(0, 803)
    teil = {2: dict(commit=True, ul=0b0011, desc={0: (1, 0, 0), 1: (1, 2, 0)}, nutz={0: u0, 1: u1}, dl=[1, 1, 0, 0],
                    q_ok=[0, 1], ue_ton=rf.ue_ton_wert(1, 1, E_, 22)),
            3: dict(commit=True, ul=0b0001, desc={0: (1, 0, 0)}, nutz={0: u2}, dl=[1, 1, 1, 0], q_ok=[0, 1, 2],
                    ue_ton=rf.ue_ton_wert(1, 0, B_, 22)),
            4: dict(commit=True, ul=0, desc={}, nutz={}, dl=[1, 0, 0, 0], q_ok=[0], ue_ton=rf.ue_ton_wert(0, 0, E_, 22))}
    sz = dict(rolle="ue", sw_en=1, ton_en=1, win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=2, ptt_lead=68,
              ptt_tail=34, teil=teil)
    tx = rf.rahmen(sz, 0, 6)
    gesendet = {(t["k"], t["symbol"]): t["toene"] for t in tx["toene"]}
    verz, gew, es_ton = 2, 0.5, 15.0
    x = np.concatenate([np.zeros(verz), tx["aus_i"]]) + 1j * np.concatenate([np.zeros(verz), tx["aus_q"]])
    x = gew * x * np.exp(2j * np.pi * 20.0 / 256000.0 * np.arange(len(x)))
    x = x + (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * _sigma(es_ton, gew)
    xi, xq = _rund16(x)
    rx0 = 17 + verz
    rxd = {2: [_rxd(0, 3), _rxd(2, 3), KEIN_EMPFANG, KEIN_EMPFANG], 3: [_rxd(0, 3), KEIN_EMPFANG, _rxd(0, 3), KEIN_EMPFANG]}
    # eingespeist: U1 von UL 2 Fenster verloren (keine Messwerte → nicht im Ring), U0 von UL 3 vom Dekoder abgelehnt
    # (Messwerte gültig → im Ring), T2 von UL 5 Fenster verloren; NG_TON ab UL 4: c = 4 (C16 = 64), XN = XM = 255 (aus)
    v_ton = {(0, 2, 1): VERL_FENSTER, (0, 3, 0): VERL_DEKODER, (0, 5, "t2"): 1}
    ton2 = 0x00FFFF40
    regs = dict(sw_en=1, ng_cfg=0x352, rx0=rx0, rx_desc=rxd, verlust=v_ton,                # NG_CFG: sw_en und ton_en
                ng_ton=Verlauf(NG_TON_RESET, [(rx0 + SF_SMP * 4, ton2)]))
    rt = bs_empfang(xi, xq, regs)
    # unabhängig nachgerechnet: Ring aus ton_fest.bezug_ref je UL-Schlitz mit Messwerten, Tonfenster b + 2 … b + 65
    bez = tf.Rauschbezug(1)
    soll, ang, anders = {}, {}, 0
    for K in range(6):
        for q_ in (0, 14, 15, 30, 34, 49):
            b = rx0 + SYM * (SF_SYM * K + q_)
            if q_ in (14, 30):
                v_ = ton2 if K >= 4 else NG_TON_RESET
                c16, xn, xm = v_ & 255, (v_ >> 8) & 255, (v_ >> 16) & 255
                Z = tf.empfange_ton(xi[None], xq[None], b + 65, bez, c16, xn, xm)
                anders += int(not np.array_equal(Z["paket"], tf.empfange_ton(xi[None], xq[None], b + 65, bez)["paket"]))
                soll[(K, int(q_ == 30))] = ([int(v) for v in Z["paket"][0]], [int(v) for v in np.nonzero(Z["maske"][0])[0]],
                                           _energie(xi, xq, b + 2), bool(Z["gueltig"][0]))
                continue
            k_ = (0, 15, 34, 49).index(q_)
            if K in rxd and rxd[K][k_] != KEIN_EMPFANG and v_ton.get((0, K, k_), 0) in (VERL_GUELTIG, VERL_DEKODER):
                PU, er, PG = tf.bezug_ref(xi[None, b:b + SYM], xq[None, b:b + SYM], 0, mit_pg=True)
                ang[(K, k_)] = bool(bez.neu(PU, er, PG)[0])
    ok = [(p["K"], p["slot"]) for p in rt["c_ton"]] == [(K, s_) for K in range(6) for s_ in (0, 1)] and rt["cnt_komb"] == 0
    falsch = falsch4 = 0
    for p in rt["c_ton"]:
        nutz, erk, e_hi, gl = soll[(p["K"], p["slot"])]
        w = p["worte"]
        if (p["K"], p["slot"]) == (5, 1):                           # eingespeist: Fenster verloren
            ok &= w == [0xA7800000, (5 << 13) | (1 << 11) | (1 << 7), 0, 0, 0, 0x10]
            continue
        ok &= w[:6] == [0xA7800034, (p["K"] << 13) | (p["slot"] << 11) | (int(len(erk) > 0) << 8) | ((p["K"] & 1) << 7) |
                        len(erk), 0, e_hi, 0, 0] and paket_bytes(p) == nutz
        ok &= gl == (p["K"] >= 2) and (gl or nutz == [0] * 52)       # vor der ersten Referenz: 52 Nullbytes
        if p["K"] >= 2:
            ges = set(gesendet.get((p["K"], p["slot"]), []))
            ok &= ges <= set(erk)
            if p["K"] >= 4:
                falsch4 += len(set(erk) - ges)
            else:
                falsch += len(set(erk) - ges)
    tn = {(t["K"], t["symbol"]): t for t in rt["toene"]}
    ok &= gesendet[(2, 0)] == [22] and gesendet[(2, 1)] == [0, 2] and gesendet[(3, 1)] == [1] and gesendet[(4, 1)] == [0]
    ok &= tn[(2, 0)]["erkannt"] == [22] and tn[(2, 1)]["erkannt"] == [0, 2] and tn[(3, 1)]["erkannt"] == [1]
    ok &= [tn[(K, 0)]["ng_ton"] for K in (3, 4)] == [NG_TON_RESET, ton2] and anders >= 1
    # Pegel in 0,5 dB über dem Rauschen je Platz: ein Ton trägt die Leistung von 44 Zellen (+16,4 dB), zwei je die Hälfte
    pg1, pg2 = tn[(2, 0)]["pegel"][22], tn[(2, 1)]["pegel"][0]
    ok &= abs(pg1 / 2.0 - (es_ton + 16.43)) < 2.0 and abs(pg2 / 2.0 - (es_ton + 13.42)) < 2.0
    ok &= {(s["K"], s["slot"]): s.get("ref_angenommen") for s in rt["schlitze"] if s["empfang"]} == {
        (2, 0): True, (2, 1): None, (3, 0): True, (3, 2): False} and ang == {(2, 0): True, (3, 0): True, (3, 2): False}
    ok &= rt["ring"] == dict(m=[int(v) for v in bez.m[0]], F=[int(v) for v in bez.F[0]], n=2)
    ok &= rt["cnt_ton"] == sum(len(t.get("erkannt", [])) for t in rt["toene"]) and falsch <= 2
    ok &= [(p["K"], p["slot"], (p["worte"][1] >> 8) & 1, (p["worte"][5] >> 4) & 7) for p in rt["c_daten"]] == [
        (2, 0, 1, 0), (2, 1, 0, VERL_FENSTER), (3, 0, 0, VERL_DEKODER), (3, 2, 0, 0)]
    ok &= [p["quelle"] for p in rt["c"]].count("ton") == 12 and len(rt["c"]) == 16
    melde(ok, "C2 BS Töne (UE-Sendestrom aus rahmen_fest, Es/N0 %.0f dB, +20 Hz): je Tonsymbol ein Paket Typ 8 = "
          "unabhängige Rechnung mit ton_fest (Kopf, 52 Byte); vor der ersten Referenz 52 Nullbytes; gesendete Töne "
          "erkannt (T1 SR-Ton 22 mit Pegel %.1f dB, T2 Töne 0 und 2 mit %.1f dB, gebündelt Ton 1); Ring: Schlitz mit "
          "Fensterverlust zählt nicht, vom Dekoder abgelehnter zählt, Referenz ohne Sendung abgelehnt (n = 2); Tonfenster "
          "verloren → len 0; %d Fehlalarme in %d leeren Tonplätzen mit den Vorgaben, %d in %d mit NG_TON c = 4 ohne "
          "relative Schwellen (%d Pakete anders als mit den Vorgaben)" % (
              es_ton, pg1 / 2.0, pg2 / 2.0, falsch, 44 * 4 - 4, falsch4, 44 * 3 - 1, anders))
    # ton_en = 0: kein Paket Typ 8; mit Tafel symtab_ng3 allein auch nicht; Datenpakete in beiden Fällen dieselben
    ra = bs_empfang(xi, xq, dict(sw_en=1, ng_cfg=0x312, rx0=rx0, rx_desc=rxd, verlust=v_ton))
    rn = bs_empfang(xi, xq, dict(sw_en=1, ng_cfg=0x312, rx0=rx0, rx_desc=rxd, verlust=v_ton, tafel="ng3"))
    ok = not ra["c_ton"] and not rn["c_ton"] and "toene" not in ra and [p["worte"] for p in ra["c"]] == [
        p["worte"] for p in rn["c"]] == [p["worte"] for p in rt["c_daten"]] and len(ra["c"]) == 4
    melde(ok, "C2 BS ton_en = 0: keine Pakete Typ 8 (auch mit Tafel symtab_ng3), Datenpakete wie mit Tönen")

# ---------------------------------------------------------------------------------------------------- Selbsttest C3
def _c3_dl(plan, sb, k_bis, rng, tafel="ng4", sigma=30.0, ablage_hz=0.0, stoer=None):
    """BS-Sendestrom des Stands C3 (rahmen_fest mit c3 = 1: Steuerworte als Ringe T3 mit ring_l = 108; tafel "ng4" mit
    Systemblock sb = {K: 48 Nutzbit | dict(valid, …)} oder "ng3" = Stufe 1) und Kanal wie _c1_dl (Verzögerung 3, Ablage,
    Rauschen σ). plan wie _c1_dl; stoer(x) greift vor dem Kanal in den Sendestrom ein. → (ui, uq, teil, tx)"""
    import rahmen_fest as rf
    teil = {}
    for K in range(1, k_bis):
        sw, desc, nutz = [], {}, {}
        for x in plan.get(K, []):
            if x is None:
                sw.append(None)
                continue
            kand, n, kenn = x
            sw.append(dict(kand=kand, n=n, kennung=kenn))
            st, msk, rvi = (n >> 11) & 15, (n >> 15) & 15, (n >> 2) & 3
            if (n >> 19) & 1 or st == 15:
                continue
            for s in range(4):
                if (msk >> s) & 1 and (K % 8 or s < 3) and s not in desc:
                    desc[s] = (1, st, RV_FOLGE[rvi])
                    nutz[s] = rf.muster(st, 1000 * K + s)
        teil[K] = dict(commit=True, desc=desc, nutz=nutz, sw=sw, ring_l=rf.SW_RING_T3)
        if K % 8 == 0 and K in sb:
            teil[K]["sb"] = sb[K] if isinstance(sb[K], dict) else dict(valid=1, nutz=sb[K])
    sz = dict(rolle="bs", sw_en=1, tafel=tafel, c3=1, win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, syncinfo=0x8080,
              teil=teil)
    tx = rf.rahmen(sz, 0, k_bis)
    x = np.concatenate([np.zeros(3), tx["aus_i"]]) + 1j * np.concatenate([np.zeros(3), tx["aus_q"]])
    if stoer is not None:
        stoer(x)
    if ablage_hz:
        x = x * np.exp(2j * np.pi * ablage_hz / 256000.0 * np.arange(len(x)))
    x = x + (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * float(sigma)
    ui, uq = _rund16(x)
    return ui, uq, teil, tx


def _blockbytes(block, nb):
    """Nutzbytes der Pakete Typ 11/12 aus dem Block: Byte b = block[8b + 7 : 8b]"""
    return [(int(block) >> (8 * b)) & 255 for b in range(nb)]


def selbsttest_c3(melde):
    """Stand C3: Formate der Pakete Typ 11/12 und Schalter (Naht §10, §15), Stufe 1 (T3 mit symtab_ng3), Stufe 2 am UE
    (Raster aus der Epoche, Systemblock, Freilauf, verworfene Akquisition, Epochensprung, Verlust und Wiederfinden,
    CFO-Filter, Nachspiel der Mitschrift) und an der BS (Anfrage mit und ohne Vorwissen, rach_timing außerhalb, Töne mit
    Tafel 4 und Ringregel 2)"""
    import rahmen_fest as rf
    import steuer_fest as swf
    tf = _tf()
    # ------------------------------------------------------------------ C3-1 Formate, Schalter, Tafel
    blk_sb, blk_ra = 0x5A0129642000D9B3, 0x2AF37BCCD
    p = blk_paket(PT_SB, 0x0102, 0, _blockbytes(blk_sb, 8), True, w5_wort(kennung=0x1234), -5, -3, 0xBEEF, (1 << 39) + 5, 3)
    ok = p[:6] == [0xA7B00008, (0x0102 << 16) | (1 << 8) | 1, 0xFFFFFFFB, 0xFFFDBEEF, 0x8000 << 16, 0x12340000]
    ok &= paket_bytes(dict(worte=p)) == [0xB3, 0xD9, 0x00, 0x20, 0x64, 0x29, 0x01, 0x5A] and len(p) == 8
    p = blk_paket(PT_RA, 7, 0, _blockbytes(blk_ra, 5), True, w5_ra(14))
    ok &= p[:2] == [0xA7C00005, (7 << 16) | (1 << 8) | 1] and p[5] == 0x000E0000 and len(p) == 8
    ok &= paket_bytes(dict(worte=p)) == [0xCD, 0xBC, 0x37, 0xAF, 0x02] and zeile(dict(worte=p)).endswith(" cdbc37af02")
    ok &= w5_ra(-16, 2) == 0xFFF00020 and blk_paket(PT_RA, 7, 0, None, w5=w5_ra(14, 3)) == [0xA7C00000, 7 << 16, 0, 0, 0, 0x000E0030]
    ok &= blk_paket(PT_SB, 5, 0, None, w5=w5_wort(kennung=0x1234, verloren=5)) == [0xA7B00000, 5 << 16, 0, 0, 0, 0x12340050]
    ok &= blk_paket(PT_SB, 5, 0, [0] * 8, False, w5_wort(kennung=0x1234))[:2] == [0xA7B00008, (5 << 16) | 1]
    faelle = (dict(sw_en=1), dict(sw_en=1, kode="T3"), dict(sw_en=1, c3=1), dict(sw_en=1, stufe_c3=1),
              dict(sw_en=1, tafel="ng3", c3=1, kode="T3", stufe_c3=1, ra_alt=1, srton=8), dict(sw_en=1, tafel="ng4"),
              dict(sw_en=1, tafel="ng4", c3=1, kode="T3", stufe_c3=2, ra_alt=0, srton=8), dict(sw_en=1, tafel="ng4", stufe_c3=3),
              dict(sw_en=0, kode="T3"), dict(sw_en=1, c3=1, kode="T2"), dict(ng_cfg=0x372, kode="T3"), dict(tafel="ng4"))
    ok &= [_stufe_c3(x) for x in faelle] == [0, 1, 1, 1, 1, 2, 2, 2, 0, 0, 1, 2] and [_kode(x) for x in faelle[:2]] == ["T2", "T3"]
    ok &= [_sw_en(x) for x in (dict(tafel="ng4"), dict(tafel="ng4", sw_en=0), dict(tafel="ng3"), dict(ng_cfg=0x10))] == [1, 1, 0, 1]
    n_abw = 0
    for x in (dict(sw_en=1, tafel="ng4", stufe_c3=1), dict(sw_en=1, stufe_c3=2), dict(sw_en=1, tafel="ng4", ra_alt=1),
              dict(sw_en=1, tafel="ng3", ra_alt=0), dict(sw_en=1, tafel="ng4", kode="T2"), dict(sw_en=1, kode="T4"),
              dict(sw_en=1, stufe_c3=1, kode="T2")):
        try:
            _stufe_c3(x)
        except ValueError:
            n_abw += 1
    ok &= n_abw == 7 and C3 and rf.C3
    ok &= SYMTAB4 == rf.SYMTAB4 and tafel_dl_c4(0, 49) == dict(typ=11, slot=0, pilot=0, pn=0, first=1, last=0, art=2)
    ok &= tafel_ul4(0, 53) == dict(typ=11, slot=0, pilot=0, pn=0, first=1, last=0, art=3) and tafel_ul4(1, 53)["art"] == 0
    ok &= [tafel_dl_c4(1, s) for s in range(18)] == [tafel_dl_c1(1, s) for s in range(18)] and tafel_dl_c4(1, 18)["typ"] == 0
    ok &= [tafel_ul4(s_, q_)["typ"] for s_ in (0, 1) for q_ in (14, 30, 32)] == [13, 13, 0] * 2
    ok &= _ng_sync({}) == (NG_SYNC_RESET, []) and _ng_sync(dict(ng_sync=0x80000208)) == (0x208, [])
    ok &= _ng_sync(dict(ng_sync=[(0, 0x00010210), (500, 0x80010210)])) == (0x00010210, [(500, 0x80010210)])
    ok &= _ng_sync(dict(ng_sync=Verlauf(0x410, [(7, 5)]))) == (0x410, [(7, 5)])
    for ba, E_ in ((1, 720), (2, 320)):                          # Stille: Block aus lauter Nullen, Prüfsumme stimmt, ungültig
        Bn = swf.empfang_block(np.zeros((1, E_), dtype=np.int64), ba)
        ok &= bool(Bn["crc_ok"][0]) and bool(Bn["null"][0]) and not bool(Bn["gueltig"][0]) and int(Bn["block"][0]) == 0
    for art, ba, blk in (("SB", 1, blk_sb), ("RA", 2, blk_ra)):   # rauschfrei (q = ±31): der Block der Naht §15 kommt zurück
        bits = rf.blk_bits(rf.block_ring(art, block=blk)[1], rf.BLK[art]["l"], rf.BLK[art]["e"])
        Bv = swf.empfang_block((31 * (1 - 2 * bits))[None], ba)
        ok &= int(Bv["block"][0]) == blk and bool(Bv["gueltig"][0]) and \
            [int(v) for v in Bv["nutzbytes"][0]] == _blockbytes(blk, rf.BLK[art]["k"] // 8 + (1 if art == "RA" else 0))
    melde(ok, "C3 Formate: Paket Typ 11 (W0 0xA7B00008, Nutzbytes b3 d9 00 20 64 29 01 5a der Naht §15 Nr. 2) und Typ 12 "
          "(W0 0xA7C00005, cd bc 37 af 02, W5 = rach_timing << 16: 14 → 0x000E0000, −16 → 0xFFF0…), verloren → len 0 und "
          "durchlaeufe 0, Nullblock → crc_ok 0; Schalter kode/c3/stufe_c3/tafel/ra_alt → Stufe 0, 1, 2 (7 Widersprüche "
          "abgewiesen; mit tafel = ng4 gilt sw_en als 1); symtab_ng4 = rahmen_fest.SYMTAB4 (DL-SF0/49 Art 2, UL-SF0/53 "
          "Art 3); NG_SYNC aus Zahl, Verlauf, Schreibzugriffen; Stille → Block 0 mit stimmender Prüfsumme gilt nicht, "
          "rauschfrei → Block der Naht")

    # ------------------------------------------------------------------ C3-2 Stufe 1: T3 mit symtab_ng3, alter Empfang
    rng = np.random.default_rng(3312)
    id_n = EK_T | (1 << 16) | (1 << 17)
    plan1 = {9: [(4, _nz(0, 1, 0), EK_T)], 10: [(0, _nz(0, 2, 0), EK_T), (2, _nz(0, 4, 14), 0xFFFF)],
             11: [(3, _nz(1, 5, 2), EK_T), (2, _nz(0, 1, 0), FR_T)]}
    ui, uq, teil1, _ = _c3_dl(plan1, {}, 12, rng, tafel="ng3")
    r1 = ue_empfang(ui, uq, dict(sw_en=1, kode="T3", ng_ue_id=id_n))
    ra, rb = ue_empfang(ui, uq, dict(sw_en=1, c3=1, ng_ue_id=id_n)), ue_empfang(ui, uq, dict(
        sw_en=1, stufe_c3=1, tafel="ng3", ra_alt=1, srton=8, ng_ue_id=id_n))
    sb1 = {_k_von(s["frame"], s["sf"]): s for s in r1["steuer"]}
    ok = sorted(sb1) == [9, 10, 11] and r1["stufe_c3"] == 1 and "c_sb" not in r1 and "sync" not in r1
    for K, s in sb1.items():
        soll = _soll_treffer(plan1, K, s["maske"], EK_T, 1, 1)
        ok &= set(b for _, _, b in s["treffer"]) == soll and s["E"]["kode"] == "T3" and s["E"]["zm"].shape == (1, 5, 108)
        E3 = swf.empfang(s["soft"][None], s["maske"], EK_T, 1, 1, kode="T3")
        ok &= np.array_equal(E3["block"], s["E"]["block"]) and np.array_equal(E3["ang"], s["E"]["ang"])
    pk1 = {(_k_von(p["frame"], p["sf"]), p["slot"]): p for p in r1["c_daten"]}
    ok &= sorted(pk1) == [(9, 0), (10, 1), (10, 2)] and all(
        paket_bytes(p) == list(teil1[K]["nutz"][k]) and (p["worte"][1] >> 8) & 1 for (K, k), p in pk1.items())
    ok &= [p["art"] for p in r1["alt"]] == ["syncinfo"] and sb1[11]["ue_dlctrl"] & 0xF00 == 0x500
    ok &= [zeile(p) for p in r1["pakete"]] == [zeile(p) for p in ra["pakete"]] == [zeile(p) for p in rb["pakete"]]
    r0 = ue_empfang(ui, uq, dict(sw_en=1, ng_ue_id=id_n))          # derselbe Strom mit dem Kode T2 gelesen (Stand C2)
    ok &= "stufe_c3" not in r0 and all("kode" not in s["E"] for s in r0["steuer"])
    # BS: Stufe 1 ändert nichts (ein UL-Schlitz nach RX_DESC, Rauschen)
    y = sf.Sender().sende(2, rf.kodiere(0, 0, rf.muster(0, 77))[None])
    x = np.zeros(17 + SF_SMP + 400, dtype=np.complex128)
    x[17 - 16:17 - 16 + len(y["nach_i"][0])] += y["nach_i"][0] + 1j * y["nach_q"][0]
    xi, xq = _rund16(0.7 * x + (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * 40.0)
    rg = dict(sw_en=1, rx0=17, rx_desc={0: [_rxd(0, 5), KEIN_EMPFANG, KEIN_EMPFANG, KEIN_EMPFANG]})
    b0, b1 = bs_empfang(xi, xq, rg), bs_empfang(xi, xq, dict(rg, kode="T3", c3=1, stufe_c3=1, tafel="ng3", ra_alt=1, srton=8))
    ok &= [zeile(p) for p in b0["pakete"]] == [zeile(p) for p in b1["pakete"]] and len(b0["c"]) == 1 and \
        paket_bytes(b0["c"][0]) == rf.muster(0, 77) and b1["stufe_c3"] == 1 and "c_ra" not in b1 and "stufe_c3" not in b0
    melde(ok, "C3 Stufe 1 (kode = T3 bzw. c3 = 1 bzw. stufe_c3 = 1 mit symtab_ng3): das UE findet alle Worte der T3-Ringe "
          "(AL1 in SE0 und SE2, AL2, AL3; DL und UL; %d Treffer = steuer_fest.empfang(…, kode = T3)), Datenpakete = "
          "Sendebytes, alter Empfang bleibt (Sync-Info 0xA5), kein Systemblock, kein Feld sync; die drei Schalter geben "
          "dieselben Pakete; an der BS ändert Stufe 1 nichts" % sum(len(s["treffer"]) for s in sb1.values()))

    # ------------------------------------------------------------------ C3-3 … C3-6 Stufe 2 am UE: ein Strom über 58 Unterrahmen
    # K 8 erster Fang; K 16 Neusuche angenommen, Systemblock; K 24 Sync-Folge fehlt (Freilauf), sb_lesen = 0; K 32 Sync-Folge
    # 9 Abtastwerte zu spät (verworfen), Systemblock im Freilauf; K 40 Sync-Folge 2 zu spät (angenommen, Epoche + 2),
    # Systemblock unter U1; ab K 44 halt = 0; K 48 Sync-Folge fehlt (Verlust), kein Systemblock gesendet; K 56 Wiederfinden
    rng = np.random.default_rng(3311)
    plan = {9: [(4, _nz(0, 1, 0), EK_T)], 10: [(0, _nz(0, 2, 2), 0xFFFF)], 16: [(3, _nz(0, 1, 0), EK_T)],
            17: [(2, _nz(0, 2, 0), EK_T)], 25: [(4, _nz(0, 1, 0), EK_T)], 33: [(1, _nz(0, 1, 0), EK_T)],
            41: [(4, _nz(0, 1, 0), EK_T)], 42: [(0, _nz(0, 2, 0), EK_T)], 57: [(4, _nz(0, 1, 0), EK_T)]}
    sbn = {K: rf.sb_nutz(K >> 3, 1, 10, 22, 1, 0, 0, 1) for K in (8, 16, 24, 32, 40, 56)}

    def tp(K, q_):
        return rf._pos(K, q_) + D_T

    def stoer(xs):
        for K in (24, 48):
            xs[tp(K, 59):tp(K, 62)] = 0
        for K, d_ in ((32, 9), (40, 2)):
            seg = xs[tp(K, 59):tp(K, 62)].copy()
            xs[tp(K, 59):tp(K, 62) + d_] = 0
            xs[tp(K, 59) + d_:tp(K, 62) + d_] = seg

    ui, uq, teil, _ = _c3_dl(plan, sbn, 58, rng, ablage_hz=150.0, stoer=stoer)
    id4 = id_n | (1 << 18)
    regs = dict(sw_en=1, tafel="ng4", ng_ue_id=Verlauf(id4, [(tp(24, 40), id_n), (tp(24, 62), id4)]),
                u1_akt=Verlauf(0, [(tp(40, 40), 1), (tp(40, 62), 0)]), ng_sync=[(tp(44, 0), 0x00010400)])
    r = ue_empfang(ui, uq, regs)
    sy, V = r["sync"], r["sync"]["verzug"]

    def k_von(n0):
        return (n0 - D_T) // SF_SMP
    s_w = {K: tp(K, 62) - 1 for K in (8, 16, 24, 32, 40, 48, 56)}             # wahrer Akzeptanzindex je Sync-Folge
    f8 = r["rahmen"][0]                                     # Rahmennummer beim ersten Symbolereignis
    ok = [(a["s"], a["zustand"], a["angenommen"], a["filt"]) for a in sy["akq"]] == [
        (s_w[8], 1, True, 0), (s_w[16], 3, True, 1), (s_w[32] + 9, 3, False, 1), (s_w[40] + 2, 3, True, 1), (s_w[56], 1, True, 0)]
    ok &= V == 14 and [a["t"] - a["s"] for a in sy["akq"]] == [V] * 5 and sy["eigen"] and not sy["offen"]
    ok &= r["sym"][0] == (0, 63, 0, 0, s_w[8] + 69 + 67) and sy["ereignisse"][0] == ("start", 0, 63, 0, 0, 0, 0)
    ok &= not r["alt"] and not r["ng"] and r["stufe_c3"] == 2 and r["akq"] is sy["akq"]
    sb = {k_von(s["n0"]): s for s in r["steuer"]}
    ok &= sorted(sb) == list(range(9, 49)) + [57] and all(s["frame"] == f8 + (K - 8) // 8 and s["sf"] == K % 8 for K, s in sb.items())
    ok &= len(r["c_sw"]) == 41 and all((p["worte"][0] >> 20) & 15 == PT_SW for p in r["c_sw"])
    n_w = 0
    for K, s in sb.items():
        soll = _soll_treffer(plan, K, s["maske"], EK_T, 1, 1)
        ok &= set(b for _, _, b in s["treffer"]) == soll and len(s["treffer"]) == len(soll) and s["E"]["kode"] == "T3"
        n_w += len(soll)
    pk = {(k_von(p["n0"]), p["slot"]): p for p in r["c_daten"]}
    ok &= sorted(pk) == [(9, 0), (10, 1), (16, 0), (17, 1), (25, 0), (33, 0), (41, 0), (42, 1), (57, 0)] and n_w == 9
    ok &= all(paket_bytes(p) == list(teil[K]["nutz"][k]) and (p["worte"][1] >> 8) & 1 for (K, k), p in pk.items())
    melde(ok, "C3 UE Stufe 2, Raster aus der Epoche: erster Fang bei s = Ende von S1 in K 8, gemeldet %d Abtastwerte später; "
          "erstes Symbolereignis SF0/63 bei s + 69; je Unterrahmen K 9 … 48 und 57 ein Paket Typ 10 mit Rahmen und sf "
          "aus cur_frame/cur_sf; %d Worte im Kode T3 gefunden, %d Datenpakete = Sendebytes; kein altes Paket" % (
              V, n_w, len(pk)))
    # Systemblock
    sl = {k_von(s["n0"]): s for s in r["sb"]}
    psb = {k_von(p["n0"]): p["worte"] for p in r["c_sb"]}
    ok = sorted(sl) == [16, 32, 40, 48] == sorted(psb) and r["cnt_sb_ok"] == 2 and r["cnt_sb_bad"] == 1
    for K in (16, 32):
        blk = rf.block_ring("SB", nutz=sbn[K])[0]
        w = psb[K]
        ok &= w[0] == 0xA7B00008 and w[1] == ((f8 + (K - 8) // 8) << 16) | (1 << 8) | 1 and w[5] == EK_T << 16
        ok &= paket_bytes(dict(worte=w)) == _blockbytes(blk, 8) and sl[K]["block"] == blk and sl[K]["gueltig"]
        ok &= sl[K]["n0"] == tp(K, 49) and abs(sl[K]["tau8"]) <= 2 and sl[K]["vorw"] == 1
        ok &= w[2] == sl[K]["ktx_dtheta"] & M32 and abs(sf.ablage_hz(s32(w[2])) - 150.0) < 30.0 and w[3] >> 16 == sl[K]["tau8"] & 0xFFFF
        ok &= w[3] & 0xFFFF == _energie(ui, uq, tp(K, 58) + 2) and sl[K]["ktx_aus_n"] == min(sl[K]["ktx_n"] + 1, 15)
    ok &= psb[40] == [0xA7B00000, (f8 + 4) << 16, 0, 0, 0, (EK_T << 16) | 0x50] and sl[40]["verloren"] == VERL_NICHT_HOERBAR
    ok &= (sl[40]["ktx_n"], sl[40]["ktx_dtheta"]) == (sl[40]["ktx_aus_n"], sl[40]["ktx_aus_dtheta"]) == (
        sb[41]["ktx_n"], sb[41]["ktx_dtheta"])
    ok &= psb[48][0] == 0xA7B00008 and psb[48][1] == ((f8 + 5) << 16) | 1 and not sl[48]["gueltig"] and not sl[48]["null"]
    ok &= paket_bytes(dict(worte=psb[48])) == _blockbytes(sl[48]["block"], 8) and sl[48]["verloren"] == 0
    typen = [((p["worte"][0] >> 20) & 15, k_von(p["n0"])) for p in r["c_ngsw"]]
    ok &= typen[7:10] == [(PT_SW, 16), (PT_SB, 16), (PT_SW, 17)] and len(typen) == 45 and typen == sorted(typen, key=lambda x: x[1])
    ok &= [x["quelle"] for x in r["c"]].count("sw") == 45 and len(r["c"]) == 54
    melde(ok, "C3 UE Systemblock (Form 2, Blockart 1): je gelesenem Block ein Paket Typ 11 mit den Bytes des gesendeten "
          "Blocks (K 16 nach der ersten Neusuche, K 32 im Freilauf), W1 = Rahmen/sf 0/crc_ok/durchlaeufe 1, W2 = Δθ des "
          "Kontexts, W3 = τ8 und Energie von Blocksymbol 8, W5 = ek; Kontext zählt weiter; ohne sb_lesen (K 24) kein "
          "Auftrag; unter ue_u1_akt (K 40) leeres Paket mit verloren 5, Kontext unberührt; nicht gesendeter Block (K 48) "
          "→ crc_ok 0; Typ 10 und Typ 11 in Ereignisfolge (c_ngsw); gültig %d, ungültig %d" % (r["cnt_sb_ok"], r["cnt_sb_bad"]))
    # Freilauf, verworfene Akquisition, Epochensprung, Verlust, Wiederfinden
    ev = [e for e in sy["ereignisse"] if e[0] != "sym"]
    zl = [(e[1], e[2]) for e in ev if e[0] == "zaehl" and e[2] != 3]
    ok = (sy["n_akq"], sy["n_frei"], sy["n_abgel"], sy["n_verlust"], sy["n_gewinn"], sy["n_epoche"]) == (4, 3, 1, 1, 2, 4)
    ok &= (sy["zustand"], sy["synced"], sy["frei"], sy["dt"], sy["dt_abgel"], sy["letzte"]) == (2, 1, 0, 2, 9, 4)
    ok &= sy["sync_st"] == (4 << 24) | (9 << 16) | (2 << 8) | (2 << 5) and sy["sync_t"] == s_w[56]
    ok &= r["sync_gewinn"] == sy["gewinn"] == [s_w[8] + V, s_w[56] + V] and len(sy["verlust"]) == 1
    t24, t32, t48 = [e[1] for e in ev if e[0] == "zaehl" and e[2] == 0]
    ok &= zl == [(t24, 0), (t32, 1), (t32, 0), (t48, 0), (t48, 2)] and t32 == s_w[32] + 9 + V and sy["verlust"] == [t48]
    ok &= [e for e in ev if e[0] == "epoche"] == [("epoche", s_w[K] + d_ + V, s_w[K] + d_ + 1) for K, d_ in (
        (8, 0), (16, 0), (40, 2), (56, 0))]
    st48 = [e for e in ev if e[0] == "start" and e[3] == 0]
    ok &= st48 == [("start", 0, 63, 0, 0, 0, 0), ("start", t48, t48 + 63, 0, 0, 0, 0)]
    b48 = [e for e in ev if e[0] == "start" and e[3] == 1]
    ok &= [(e[1], e[2], e[4], e[5]) for e in b48] == [(tp(K, 48) + d_, tp(K, 48) + d_, tp(K, 48) + d_ + 1087, 1) for K, d_ in (
        (16, 0), (24, 0), (32, 0), (40, 0), (48, 2))]
    lage = {K: (s["n0"] - D_T) % SF_SMP for K, s in sb.items()}
    ok &= all(lage[K] == (138 if 41 <= K <= 48 else 136) for K in lage)
    ok &= all(-18 <= sb[K]["tau8"] <= -14 for K in range(41, 49)) and all(abs(sb[K]["tau8"]) <= 2 for K in list(range(9, 41)) + [57])
    ok &= len(sb[33]["treffer"]) == 1 and not any(t48 < e_[4] - 67 <= s_w[56] for e_ in r["sym"])
    ok &= sum(1 for e_ in r["sym"] if e_[4] - 67 > s_w[56]) == 2 + (len(ui) - 1 - tp(57, 0)) // SYM      # SF0/63 und K 57
    melde(ok, "C3 UE Freilauf und Annahmefenster: fehlende Sync-Folge (K 24) → Rahmen ohne Akquisition, Raster läuft weiter; "
          "Akquisition 9 Abtastwerte neben der Soll-Epoche (K 32) → verworfen (dt_abgel 9), Raster unverändert, Wort in K 33 "
          "gefunden; 2 daneben (K 40) → angenommen (dt 2): alle Aufträge danach 2 Abtastwerte später (τ8 um −16); mit "
          "halt 0 (K 48) → Verlust, keine Symbolereignisse bis zum Wiederfinden in K 56, danach SF0/63; SYNC_ST 0x%07X, "
          "CNT_SYNC %d, _FREI %d, _ABGEL %d, _VERLUST %d" % (sy["sync_st"], sy["n_akq"], sy["n_frei"], sy["n_abgel"],
                                                           sy["n_verlust"]))
    # Kontext und CFO-Filter
    a0, a1, a2, a3, a4 = sy["akq"]
    schl = {(k_von(s["n0"]), s["slot"]): s for s in r["schlitze"] if s["empfang"]}

    def filt(prev, roh):
        return (prev + (((s32(roh) - prev) * 13107 + 8192) >> 14)) & M32
    ok = sb[9]["ktx_n"] == 0 and sb[9]["vorw"] == 0 and sb[9]["ktx_dtheta"] == s32(a0["cfo"]) and a0["cfo"] == a0["roh"]
    ok &= abs(sf.ablage_hz(s32(a0["cfo"])) - 150.0) < 30.0 and sb[10]["ktx_n"] == 2 and sb[57]["ktx_n"] == 0
    ok &= sb[57]["ktx_dtheta"] == s32(a4["cfo"]) and sb[57]["vorw"] == 0 and sb[48]["ktx_n"] == 15
    ok &= a1["prev"] == schl[(16, 0)]["ktx_aus_dtheta"] & M32 and a1["cfo"] == filt(s32(a1["prev"]), a1["roh"]) != a1["roh"]
    ok &= a2["cfo"] == filt(s32(a2["prev"]), a2["roh"]) and a3["cfo"] == filt(s32(a3["prev"]), a3["roh"])
    ok &= a3["prev"] == sb[40]["ktx_aus_dtheta"] & M32 and sy["sync_cfo"] == a4["cfo"] == sy["sync_cfo_roh"]
    ok &= [e[6] for e in b48] == [a1["prev"], sb[24]["ktx_aus_dtheta"] & M32, a2["prev"], a3["prev"], sb[48]["ktx_aus_dtheta"] & M32]
    ok &= not any(a.get("unsicher") for a in sy["akq"]) and all(a["fertig"] for a in sy["akq"])
    melde(ok, "C3 UE Kontext und CFO-Filter: der erste Auftrag nach einem Fang beginnt mit n = 0 und dem Startwert sync_cfo "
          "(%+.0f Hz), auch nach dem Wiederfinden; das Frequenzwort der Neusuche ist prev + 0,8·(roh − prev) mit prev = Δθ "
          "des Kontextregisters beim Ereignis SF0/48 (= kout des letzten Auftrags davor), auch für die verworfene "
          "Akquisition; sy_cfo_prev der fünf Neusuchen = Kontext" % float(sf.ablage_hz(s32(a0["cfo"]))))
    # Nachspiel der Mitschrift (sync_stim) = eigener Detektor
    r2 = ue_empfang(ui, uq, dict(regs, sync_stim=sy["stim"]))
    s2 = r2["sync"]
    ok = [zeile(p) for p in r["c"]] == [zeile(p) for p in r2["c"]] and [zeile(p) for p in r["c_sb"]] == [zeile(p) for p in r2["c_sb"]]
    ok &= all(sy[k_] == s2[k_] for k_ in sy if k_ not in ("eigen", "akq", "stim", "offen")) and not s2["eigen"]
    ok &= [x[0] for x in sy["stim"]].count("akq") == 5 and [x[0] for x in sy["stim"]].count("ende") == 2
    r3 = ue_empfang(ui, uq, dict(regs, ng_sync=[(tp(34, 0), 0x80010410)], sync_stim=[x for x in sy["stim"] if x[1] < s_w[32]]))
    ok &= r3["sync"]["n_verlust"] == 1 and r3["sync"]["zustand"] == 1 and max(k_von(s["n0"]) for s in r3["steuer"]) == 33
    ok &= r3["sync"]["ereignisse"][-1] == ("start", tp(34, 0), tp(34, 0) + 63, 0, 0, 0, 0)
    melde(ok, "C3 UE Nachspiel: mit sync_stim = Mitschrift der Pulse von hnap_sync (%d Stimuli: 5 akq, 2 ende, %d det) dieselben "
          "%d Pakete, dieselben Ereignisse und Register wie mit dem eigenen Detektor; ng_sync_neu (NG_SYNC[31]) erzwingt "
          "die freie Neusuche wie ein Verlust" % (len(sy["stim"]), [x[0] for x in sy["stim"]].count("det"), len(r["c"])))

    # ------------------------------------------------------------------ C3-7 … C3-9 Stufe 2 an der BS
    rng = np.random.default_rng(3313)
    E_ = rf.QART_E
    k_bis = 34
    ks = (2, 3, 9, 10, 16, 17, 25, 26)                           # darunter UL-SF0 (K 16: U0 neben der RA-Suche)
    teil = {K: dict(commit=True, ul=0b0001, desc={0: (1, 0, 0)}, nutz={0: rf.muster(0, 800 + K)}, dl=[1, 1, 0, 0],
                    q_ok=[0, 1], ue_ton=rf.ue_ton_wert(1, 1, E_, 9)) for K in ks}
    sz = dict(rolle="ue", sw_en=1, ton_en=1, tafel="ng4", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=2, ptt_lead=68,
              ptt_tail=34, teil=teil)
    tx = rf.rahmen(sz, 0, k_bis)
    gesendet = {(t["k"], t["symbol"]): t["toene"] for t in tx["toene"]}
    x = (tx["aus_i"] + 1j * tx["aus_q"]).astype(np.complex128)
    bursts = ((8, 14, dict(kennung=0xABCDEF, anlass=0)), (16, 70, dict(kennung=0x123456, anlass=1)),
              (24, -10, dict(kennung=0x000001, anlass=1)))
    for K, rt, ra3 in bursts:                                   # je Burst ein eigener Sender, um rach_timing verschoben
        b_ = rf.rahmen(dict(rolle="ue", sw_en=1, tafel="ng4", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=2,
                            ptt_lead=68, ptt_tail=34, teil={}, ra3={K: ra3}), 0, k_bis)
        x += np.roll(b_["aus_i"] + 1j * b_["aus_q"], rt)
    verz, gew = 2, 0.5
    x = np.concatenate([np.zeros(verz), x])
    x = gew * x * np.exp(2j * np.pi * 20.0 / 256000.0 * np.arange(len(x)))
    xi, xq = _rund16(x + (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * 40.0)
    rx0 = 17 + verz
    rxd = {K: [_rxd(0, 3), KEIN_EMPFANG, KEIN_EMPFANG, KEIN_EMPFANG] for K in ks}
    regs = dict(sw_en=1, ng_cfg=0x352, tafel="ng4", rx0=rx0, rx_desc=rxd, ng_sync=[(rx0 + SF_SMP * 20, 0x00000410)])
    r = bs_empfang(xi, xq, regs)
    sy = r["sync"]

    def bb(K, q_):
        return rx0 + SYM * (SF_SYM * K + q_)
    ok = [(x_["timing"], x_["n0"], x_["rahmen"], x_["vorw"], x_["gueltig"]) for x_ in r["ra"]] == [
        (14, bb(8, 53) + 14, 1, 1, True), (-10, bb(24, 53) - 10, 3, 0, True)]
    ok &= [(a["s"], a["zustand"], a["angenommen"], a["ra"]) for a in sy["akq"]] == [
        (bb(8, 53) - 1 + 14, 5, True, True), (bb(16, 53) - 1 + 70, 5, True, False), (bb(24, 53) - 1 - 10, 5, True, True)]
    ok &= (sy["zustand"], sy["n_akq"], sy["n_abgel"], sy["n_ra"], sy["dt"], sy["dt_abgel"], sy["letzte"], sy["frei"]) == (
        4, 3, 1, 2, -10, 70, 4, 0) and (r["cnt_ra"], r["cnt_ra_ok"], r["cnt_ra_bad"]) == (2, 2, 0)
    ok &= [e for e in sy["ereignisse"] if e[0] == "start"] == [("start", bb(K, 48), bb(K, 48) + 63, 1, bb(K, 48) + 1087, 0, 0)
                                                              for K in (0, 8, 16, 24, 32)]
    for j, (K, rt, ra3) in enumerate((bursts[0], bursts[2])):
        blk = rf.block_ring("RA", nutz=rf.ra_nutz(ra3["kennung"], ra3["anlass"]))[0]
        xr, w = r["ra"][j], r["c_ra"][j]["worte"]
        n0 = xr["n0"]
        kin = sf.kontext_vorw0(1) if xr["vorw"] else sf.Kontext(1)
        kin.dtheta[0] = 0 if xr["vorw"] else s32(xr["cfo"])
        Z = sf.empfange(xi[None, n0:n0 + 338], xq[None, n0:n0 + 338], 0, 2, kin, mitteln=0, sh_max=2, form=3)
        ok &= w[0] == 0xA7C00005 and w[1] == ((K >> 3) << 16) | (1 << 8) | 1 and w[5] == (rt & 0xFFFF) << 16
        ok &= paket_bytes(dict(worte=w)) == _blockbytes(blk, 5) and xr["block"] == blk and int(Z["vorw"][0]) == xr["vorw"]
        ok &= w[2:5] == _w234(Z["dtheta"][0], Z["tau8"][0], _energie(xi, xq, n0 + 4 * SYM + 2), Z["PG"][0], Z["PU"][0])
        ok &= np.array_equal(Z["soft"][0], xr["soft"]) and abs(xr["tau8"]) <= 3 and isinstance(xr.get("ref_angenommen"), bool)
    ok &= r["c_ra"][0]["worte"][5] == 0x000E0000 and paket_bytes(r["c_ra"][0]) == [0xCD, 0xBC, 0x37, 0xAF, 0x02]
    ok &= r["c_ra"][1]["worte"][5] == 0xFFF60000 and abs(sf.ablage_hz(s32(r["c_ra"][1]["worte"][2])) - 20.0) < 30.0
    melde(ok, "C3 BS Anfrage (Form 3, Blockart 2): RA-Suche je Rahmen ab SF0/48 (b48 + 63 … b48 + 1087); Burst mit "
          "rach_timing 14 → Paket Typ 12 = Vektor der Naht §15 (cd bc 37 af 02, W5 0x000E0000) mit Vorwissen „Ablage 0“; "
          "rach_timing 70 → außerhalb −16 … +64: kein Auftrag, CNT_SYNC_ABGEL, dt_abgel 70; rach_timing −10 mit "
          "ra_vorw = 0 → Zweig „dreh“ um ra_cfo, W5 0xFFF60000; W1 = Rahmen des RA-Fensters, W2–W4 = Referenz (unabhängig "
          "mit schlitz_fest nachgerechnet); Fenster ohne Burst → letzte = 4")
    # Töne mit Tafel 4 und Ringregel 2, Datenschlitze
    tn = {(t["K"], t["symbol"]): t for t in r["toene"]}
    ok = r["tontafel"] == 4 and r["ring_regel"] == 2 and len(r["c_ton"]) == 2 * 34 and not r["alt"]
    ok &= gesendet[(2, 0)] == [9] and gesendet[(2, 1)] == [0, 2] and all(
        set(gesendet.get(k_, [])) <= set(t.get("erkannt", [])) for k_, t in tn.items() if k_[0] >= 2)
    ok &= all(tn[(K, 0)]["erkannt"] == [9] and tn[(K, 1)]["erkannt"] == [0, 2] for K in ks)
    falsch = sum(len(set(t["erkannt"]) - set(gesendet.get(k_, []))) for k_, t in tn.items() if k_[0] >= 2)
    bez = tf.Rauschbezug(1, regel=2)                            # Ring unabhängig: Referenzen der Schlitze und der Anfragen
    refs = sorted([(bb(K, 0), "s", K) for K in ks] + [(x_["n0"], "r", x_) for x_ in r["ra"]], key=lambda v: v[0])
    for b_, art, w in refs:
        if art == "s":
            PU, er, PG = tf.bezug_ref(xi[None, b_:b_ + SYM], xq[None, b_:b_ + SYM], 0, mit_pg=True)
        else:
            PU, er, PG = np.array([w["pu"]]), np.array([w["e_ref"]]), np.array([w["pg"]])
        an = bool(bez.neu(PU, er, PG)[0])
        ok &= art == "s" or an == w["ref_angenommen"]
    ok &= r["ring"] == dict(m=[int(v) for v in bez.m[0]], F=[int(v) for v in bez.F[0]], n=int(bez.n[0]),
                            os=[int(v) for v in bez.os[0]], art=int(bez.art[0]), zs=int(bez.zs[0]), lkorr=int(bez.korrektur()[0]))
    r3 = bs_empfang(xi, xq, dict(regs, tontafel=3, ring_regel=1))
    t3 = {(t["K"], t["symbol"]): t for t in r3["toene"]}
    t9 = int(tf.TAFEL3.traeger_ton[tf.TAFEL4.ton_traeger[9]])
    ok &= r3["tontafel"] == 3 and all(t3[(K, 0)]["erkannt"] == [t9] for K in ks) and t9 != 9 and "os" not in r3["ring"]
    pd = {(p["K"], p["slot"]): p for p in r["c_daten"]}
    ok &= sorted(pd) == [(K, 0) for K in ks] and all(paket_bytes(p) == teil[K]["nutz"][0] and (p["worte"][1] >> 8) & 1
                                                      for (K, _), p in pd.items())
    ok &= [p["worte"] for p in r3["c_daten"]] == [p["worte"] for p in r["c_daten"]] and \
        [p["worte"] for p in r3["c_ra"]] == [p["worte"] for p in r["c_ra"]]
    ok &= [x_["quelle"] for x_ in r["c"]].count("ra") == 2 and len(r["c"]) == 68 + 8 + 2
    melde(ok, "C3 BS Töne und Datenschlitze in Stufe 2: Ereignisse aus dem Raster von ng_slotctl; mit symtab_ng4 Tafel 4 und "
          "Ringregel 2 – gesendeter SR-Ton 9 (k = +12) in T1 und Töne 0, 2 in T2 erkannt (%d Fehlalarme in %d Tonsymbolen); "
          "Rauschring = unabhängige Rechnung mit den Referenzen der %d UL-Schlitze und der zwei Anfragen (art %d, n %d); "
          "mit tontafel = 3 läse derselbe Träger als Ton %d; %d Datenpakete = Sendebytes" % (
              falsch, len(tn), len(ks), r["ring"]["art"], r["ring"]["n"], t9, len(pd)))
    # Verlust eingespeist, ohne Töne, Nachspiel
    rv = bs_empfang(xi, xq, dict(regs, verlust={(1, 0, "ra"): VERL_STAU}))
    ok = rv["c_ra"][0]["worte"] == [0xA7C00000, 1 << 16, 0, 0, 0, 0x000E0020] and "ref_angenommen" not in rv["ra"][0]
    ok &= rv["c_ra"][1]["worte"] == r["c_ra"][1]["worte"] and (rv["cnt_ra"], rv["cnt_ra_ok"]) == (2, 1)
    ro = bs_empfang(xi, xq, dict(regs, ng_cfg=0x312))
    ok &= not ro["c_ton"] and "toene" not in ro and [p["worte"] for p in ro["c_ra"]] == [p["worte"] for p in r["c_ra"]]
    ok &= [p["worte"] for p in ro["c_daten"]] == [p["worte"] for p in r["c_daten"]] and len(ro["c"]) == 10
    rn = bs_empfang(xi, xq, dict(regs, sync_stim=sy["stim"]))
    ok &= all([p["worte"] for p in rn[k_]] == [p["worte"] for p in r[k_]] for k_ in ("c_ra", "c_ton", "c_daten", "c"))
    ok &= all(sy[k_] == rn["sync"][k_] for k_ in sy if k_ not in ("eigen", "akq", "stim", "offen"))
    ok &= [x_[0] for x_ in sy["stim"] if x_[0] != "det"] == ["ende", "akq", "akq", "akq", "ende"]
    melde(ok, "C3 BS: eingespeister Verlust (Rahmen, 0, „ra“) → Paket Typ 12 mit len 0 und W5 = {rach_timing, verloren}, "
          "seine Referenz geht nicht in den Ring; ohne ton_en dieselben Pakete Typ 12 und Datenpakete, kein Typ 8; "
          "Nachspiel mit sync_stim = eigener Detektor (Pakete aller drei Erzeuger, Register, Ereignisse)")


def _bs_ng_nur(i, q, rx0, zuw, ut, ctxv, korr=0):
    """nur der NG-Teil der BS mit festem ctx_valid (Selbsttest ohne RA)"""
    ut = {u: _verlauf(v) for u, v in ut.items()}
    schl = []
    n = len(i)
    K = 0
    while rx0 + SF_SMP * K + SYM <= n:
        a = list(zuw.get(K, [0] * 10))
        for qq in range(SF_SYM):
            s = _bs_entscheid(K, qq, a, ctxv, ut, rx0 + SYM * (SF_SYM * K + qq), korr)
            if s is not None:
                schl.append(s)
        K += 1
    ng_schlitze(i, q, [s for s in schl if s["empfang"]])
    return schl


# ---------------------------------------------------------------------------------------------------- Läufe von ng/tb/m1
def lies_log(pfad):
    """Mitschrift von ng/tb/m1 -> dict Art -> Liste [Takt, Felder …]"""
    M = {}
    with open(pfad, errors="replace") as f:
        for z in f:
            t = z.split()
            if len(t) >= 2 and t[0].isdigit():
                M.setdefault(t[1], []).append([int(t[0])] + t[2:])
    return M


def m1_register(M, cps=128):
    """Registerstand beider Seiten aus der Mitschrift eines Laufs von ng/tb/m1 (Schreibzugriffe W mit Takt und
    Sendezählern der Instanz). Zeitachse: t_abs = Sendeposition der BS (beide Zeitbasen zählen dieselben Strobes ab 0,
    die BS sendet ab Position 0); Takt -> t_abs über den Median von Takt − cps·Position der BS-Schreibzugriffe.
    -> (regs_ue, regs_bs, info)"""
    w0 = [z for z in M.get("W", []) if z[1] == "0"]
    pos = [(z[0], ((int(z[4]) * 8 + int(z[5])) * 64 + int(z[6])) * 68 + int(z[7])) for z in w0 if int(z[4]) < 60000]
    c0 = int(np.median([c - cps * p for c, p in pos if p > 0])) if pos else 0

    def t_von(c):
        return int((c - c0) // cps)

    def verlauf(inst, adr, anfang=0):
        a = [(t_von(z[0]), int(z[3], 16)) for z in M.get("W", []) if z[1] == inst and int(z[2], 16) == adr]
        return Verlauf(anfang, a)
    regs_ue = dict(ue_id=verlauf("1", 0x080), ng_cfg=verlauf("1", 0x150))
    # Zuweisungen je Unterrahmen K: Registerinhalt ASSIGN der Parität K mod 2 beim Ende des Scheduler-Laufs, wenn
    # der Lauf mit COMMIT endet (sonst 0, wie rahmen_fest)
    reg = {0x090: 0, 0x094: 0, 0x098: 0, 0x09C: 0, 0x0A0: 0, 0x0A4: 0}
    anf = M.get("BSSCHED", [])
    end = M.get("BSSCHEDEND", [])
    ws = sorted((z[0], int(z[2], 16), int(z[3], 16)) for z in w0 if int(z[2], 16) in reg)
    zuw, desc = {}, {}
    wi = 0
    for a, e in zip(anf, end):
        K = int(a[1])
        while wi < len(ws) and ws[wi][0] <= e[0]:
            reg[ws[wi][1]] = ws[wi][2]
            wi += 1
        commit = int(e[4]) == int(a[5]) + 1
        p = K & 1
        lo, hi, d = reg[0x090 + 8 * p], reg[0x094 + 8 * p], reg[0x0A0 + 4 * p]
        if commit:
            zuw[K] = [(lo >> (4 * j)) & 15 for j in range(8)] + [hi & 15, (hi >> 4) & 15]
            desc[K] = {s: ((d >> (8 * s + 7)) & 1, (d >> (8 * s + 3)) & 15, (d >> (8 * s + 1)) & 3) for s in range(4)}
        else:
            zuw[K] = [0] * 10
            desc[K] = {}
    ut = {}
    for z in w0:
        a = int(z[2], 16)
        if 0x3000 <= a < 0x3040:
            ut.setdefault((a - 0x3000) // 4, []).append((t_von(z[0]), int(z[3], 16)))
    cmd = [(t_von(z[0]), int(z[3], 16)) for z in w0 if int(z[2], 16) == 0x0C0]
    rx_off = [int(z[3], 16) for z in w0 if int(z[2], 16) == 0x068]
    ro = rx_off[-1] if rx_off else 0
    ro = ro - 65536 if ro & 0x8000 else ro
    # RX-Zähler der BS: rx = tx − (34·68 + RX_OFFSET_SMP) (fpga_ng/docs/ARCHITEKTUR.md:482), TX-Position 0 bei t_abs 0
    regs_bs = dict(rx0=34 * SYM + ro, zuw=zuw, usertab={u: Verlauf(0, v) for u, v in ut.items()}, ctx_cmd=cmd)
    return regs_ue, regs_bs, dict(c0=c0, desc=desc, ctxv=[(t_von(z[0]), z[1], int(z[2], 16)) for z in M.get("CTXV", [])])


def m1_pkt(M, inst):
    """PKT-Zeilen der Instanz als Text wie zeile()"""
    aus = []
    for z in M.get("PKT", []):
        if z[1] == str(inst):
            aus.append(" ".join(z[10:15]) + " " + z[15])
    return aus


def strom_rx(pfad):
    d = np.fromfile(pfad, dtype=[("t", "<u4"), ("i", "<i2"), ("q", "<i2")])
    assert len(d) == 0 or (int(d["t"][0]) == 0 and bool(np.all(np.diff(d["t"].astype(np.int64)) == 1))), pfad
    return d["i"].astype(np.int64), d["q"].astype(np.int64)


def strom_tx(pfad):
    return np.fromfile(pfad, dtype=[("a", "<i4"), ("i", "<i2"), ("q", "<i2")])


def sendebytes(ti, tq, lage, stufe):
    """Nutzbytes eines NG-Schlitzes im ungestörten Sendestrom (hinter G33), Schlitzbeginn lage (Index im Strom), und
    Gegenprobe: dieselben Bytes neu gesendet (rahmen_fest.kodiere, schlitz_fest.Sender) = Strom im Inneren des
    Schlitzes (Werte lage + 18 … lage + 932, unabhängig von den Nachbarsymbolen). -> (Bytes, Gegenprobe gleich)"""
    import rahmen_fest as rf
    a = dict(n0=lage, stufe=stufe, dth0=0)
    ng_schlitze(ti, tq, [a])
    if not a.get("vollst"):
        return None, False
    s = sf.Sender().sende(stufen.STUFEN[stufe][1], rf.kodiere(stufe, 0, a["bytes"])[None])
    m = np.arange(34, 948)
    gl = bool(np.array_equal(s["nach_i"][0][m], ti[lage - 16 + m]) and np.array_equal(s["nach_q"][0][m], tq[lage - 16 + m]))
    return a["bytes"], gl


def beleg_lauf(L, verz):
    """Belege an einem Lauf von ng/tb/m1. L = dict(name, stufe, delay, scen). -> (Prüfungen [(ok, Text)], Kennzahlen)"""
    import m1_auswertung as ma
    import rahmen_fest as rf
    P, Z = [], dict(name=L["name"])

    def melde(ok, text):
        P.append((bool(ok), "%s: %s" % (L["name"], text)))

    pre = os.path.join(verz, L["name"])
    M = lies_log(pre + ".log")
    regs_ue, regs_bs, info = m1_register(M)
    ui, uq = strom_rx(pre + ".ue_rx.bin")
    bi, bq = strom_rx(pre + ".bs_rx.bin")
    D = 17 + int(round(L.get("delay", 3.0)))
    QREF = {0: 4, 1: 19, 2: 34, 3: 49}
    # ------------------------------------------------------------------ Endgerät
    r = ue_empfang(ui, uq, regs_ue)
    ist = m1_pkt(M, 1)
    soll = [zeile(p) for p in r["alt"]]
    m = min(len(ist), len(soll))
    melde(m > 0 and ist[:m] == soll[:m] and len(soll) - len(ist) in (0, 1) and len(ist) - m == 0,
          "UE 0xA5 (DLCTRL, Sync-Info) Wort für Wort = Mitschrift PKT: %d/%d Pakete%s" % (
              sum(a == b for a, b in zip(ist, soll)), len(ist),
              "" if ist[:m] == soll[:m] else ", erste Abweichung: ist %s soll %s" % next(
                  (a, b) for a, b in zip(ist, soll) if a != b)))
    Z["ue_alt"] = (len(ist), len(soll))
    ng_ue = [s for s in r["schlitze"] if s["empfang"]]
    Z["ue_ngref"] = len(r["schlitze"])
    Z["ue_unsicher"] = sum(s["unsicher"] for s in r["schlitze"])
    if L["scen"] == "muster":
        # DLCTRL ohne Zuweisung (bs_muster: USER_UNUSED) -> kein NG-Schlitz am UE
        dl0 = all((p["worte"][4] & 0xFFFF) == 0 for p in r["alt"] if p["art"] == "dlctrl")
        melde(not ng_ue and not r["ng"] and dl0 and len(r["schlitze"]) > 100, "UE im Prüfmusterbetrieb: DLCTRL weist "
              "keinen Schlitz zu (Nibbles 0), also kein Schlitzauftrag und kein Paket 0xA6 (%d NG_REF-Symbole "
              "nachgeschlagen)" % len(r["schlitze"]))
        # Zwangsempfang: jeder NG_REF als Broadcast in der Stufe des Musters (Fall "Musterschlitze als Broadcast")
        rz = ue_empfang(ui, uq, dict(regs_ue, zwang=L["stufe"]))
        z0 = {int(a[1]): int(a[3]) for a in M.get("BSSCHED", [])}
        ok_lage = ok_bytes = n = 0
        taus, its, abl, falsch, dst = [], [], [], [], []
        for s in rz["schlitze"]:
            if not s.get("vollst"):
                continue
            n += 1
            K = (s["n0"] - D - SYM * QREF[s["slot"]]) // SF_SMP
            ok_lage += s["n0"] == rf._pos(K, QREF[s["slot"]]) + D
            soll_b = rf.muster(L["stufe"], z0[K] + s["slot"]) if K in z0 else None
            g = soll_b is not None and s["bytes"] == soll_b and s["crc_ok"]
            ok_bytes += g
            if not g:
                falsch.append((K, s["slot"], s["crc_ok"]))
            taus.append(s["tau8"])
            its.append(s["its"])
            abl.append(sf.ablage_hz(s["dtheta"]))
            dst.append(float(sf.ablage_hz(s32(s["dtheta"] - s["dth0"]))))
        melde(n > 100 and ok_lage == n, "UE Zwangsempfang Stufe %d: jeder Schlitz an der Sendeposition + %d (Kanal + "
              "G33): %d/%d" % (L["stufe"], D, ok_lage, n))
        rauschen = "snr" in L
        melde(n > 100 and (ok_bytes == n or (rauschen and ok_bytes >= n - 2)),
              "UE Zwangsempfang: Nutzbytes = Prüfmuster der Software (Zähler aus BSSCHED) mit Prüfsumme: %d/%d%s" % (
                  ok_bytes, n, (", falsch %s" % falsch[:4]) if falsch else ""))
        Z.update(ue_zwang=(ok_bytes, n), tau=(min(taus), max(taus)) if taus else None,
                 its=(float(np.mean(its)), max(its)) if its else None,
                 ablage=(float(np.min(abl)), float(np.max(abl))) if abl else None,
                 gegen_start=(min(dst), max(dst)) if dst else None)
    else:
        # Lauf ul: Sollbytes je (K, Slot) aus dem Sendestrom der BS (Gegenprobe durch erneutes Senden)
        tx = strom_tx(pre + ".bs_tx.bin")
        ti, tq = tx["i"].astype(np.int64), tx["q"].astype(np.int64)
        assert int(tx["a"][0]) == 0 and bool(np.all(np.diff(tx["a"]) == 1))
        ref, gegen = {}, [0, 0]
        for K, d in info["desc"].items():
            for sl, (v, st, rv) in d.items():
                if v and st != 15 and (K % 8 or sl < 3):
                    b, gl = sendebytes(ti, tq, rf._pos(K, QREF[sl]) + 17, st)
                    if b is not None:
                        ref[(K, sl)] = (b, st)
                        gegen[0] += 1
                        gegen[1] += gl
        melde(gegen[0] > 10 and gegen[0] == gegen[1], "Lauf ul: DL-Sendebytes aus dem Sendestrom der BS, neu gesendet "
              "gleich dem Strom (TXMEM-Inhalt belegt): %d/%d Schlitze" % (gegen[1], gegen[0]))
        ok = n_cmp = 0
        typen = {}
        fehl = []
        for s in ng_ue:
            if not s.get("vollst"):
                continue
            K = (s["n0"] - D - SYM * QREF[s["slot"]]) // SF_SMP
            n_cmp += 1
            rb = ref.get((K, s["slot"]))
            g = rb is not None and s["bytes"] == rb[0] and s["stufe"] == rb[1] and s["crc_ok"] and \
                s["n0"] == rf._pos(K, QREF[s["slot"]]) + D
            ok += g
            if not g:
                fehl.append((K, s["slot"], s["stufe"], s["crc_ok"], rb is not None))
            typen[(s["typ"], s["userid"])] = typen.get((s["typ"], s["userid"]), 0) + 1
        # jeder gesendete DL-Schlitz ab dem ersten DLCTRL des UE wird empfangen
        k_erst = (r["akq"][0]["s"] - D) // SF_SMP + 1 if r["akq"] else 10 ** 9
        k_end = (len(ui) - D - BEDARF) // SF_SMP
        erw = set(k for k in ref if k_erst <= k[0] < k_end)
        bek = set(((s["n0"] - D - SYM * QREF[s["slot"]]) // SF_SMP, s["slot"]) for s in ng_ue if s.get("vollst"))
        melde(n_cmp > 10 and ok == n_cmp and erw <= bek, "Lauf ul, UE: jeder gesendete DL-Schlitz nach der "
              "Synchronisation wird empfangen (%d von %d), an der Sendeposition + %d, mit der Stufe des Deskriptors, "
              "Nutzbytes = Sendebytes, Prüfsumme: %d/%d (Typ, userid: %s)%s" % (
                  len(erw & bek), len(erw), D, ok, n_cmp, typen, (" Abweichung %s" % fehl[:4]) if fehl else ""))
        vs = [s for s in ng_ue if s.get("vollst")]
        Z.update(ue_ng=(ok, n_cmp, len(erw)), ue_typen=typen, ue_ng_pakete=len(r["ng"]),
                 tau=(min(s["tau8"] for s in vs), max(s["tau8"] for s in vs)) if vs else None,
                 its=(float(np.mean([s["its"] for s in vs])), max(s["its"] for s in vs)) if vs else None)
    # ------------------------------------------------------------------ Basisstation
    rb_ = bs_empfang(bi, bq, regs_bs)
    ist = m1_pkt(M, 0)
    soll = [zeile(p) for p in rb_["alt"]]
    m = min(len(ist), len(soll))
    melde(m > 0 and ist[:m] == soll[:m] and len(soll) - len(ist) in (0, 1) and len(ist) == m,
          "BS 0xA5 (RA, ULCTRL) Wort für Wort = Mitschrift PKT: %d/%d Pakete (Arten %s)%s" % (
              sum(a == b for a, b in zip(ist, soll)), len(ist), sorted(set(p["art"] for p in rb_["alt"])),
              "" if ist[:m] == soll[:m] else ", erste Abweichung: ist %s soll %s" % next(
                  (a, b) for a, b in zip(ist, soll) if a != b)))
    Z["bs_alt"] = (len(ist), len(soll))
    ctxv_log = [int(v, 16) for t, inst, v in [(z[0], z[1], z[2]) for z in M.get("CTXV", [])] if inst == "0"]
    cv = ctxv_log[-1] if ctxv_log else 0
    melde((cv & ~1) == rb_["ctx_valid"], "BS: ctx_valid der Nutzer (RA, Freigabe, CTX_CMD binden) am Ende = Mitschrift "
          "CTXV ohne Bit 0 (Suchkontext): %04x, Modell %04x" % (cv & ~1, rb_["ctx_valid"]))
    ng_bs = [s for s in rb_["schlitze"] if s["empfang"]]
    Z["bs_ngref"] = len(rb_["schlitze"])
    if L["scen"] == "muster":
        melde(not ng_bs and not rb_["ng"], "BS im Prüfmusterbetrieb: keine UL-Zuweisung, kein Schlitz, kein Paket 0xA6")
    else:
        # UL-Schlitze des UE: Lage im Sendestrom des UE (Suche), Bytes daraus; an der BS um die Verzögerung später
        tx = strom_tx(pre + ".ue_tx.bin")
        ti, tq = tx["i"].astype(np.int64), tx["q"].astype(np.int64)
        orte, _ = ma.suche(ti, tq)
        st_ul = 2
        ref, gegen = {}, [0, 0]
        dl = int(round(L.get("delay", 3.0)))
        for n0, g in orte:
            b, gl = sendebytes(ti, tq, n0, st_ul)
            if b is not None and crc_ok16(b):
                ref[n0 + dl] = b
                gegen[0] += 1
                gegen[1] += gl
        melde(gegen[0] >= 10 and gegen[0] == gegen[1], "Lauf ul: UL-Sendebytes aus dem Sendestrom des UE (Suche, "
              "Prüfsumme der MAC), neu gesendet gleich dem Strom: %d/%d Schlitze" % (gegen[1], gegen[0]))
        ok = leer = 0
        fehl = []
        for s in ng_bs:
            if not s.get("vollst"):
                continue
            if s["n0"] in ref:
                g = s["bytes"] == ref[s["n0"]] and s["crc_ok"] and s["stufe"] == st_ul and s["userid"] == 2 and \
                    s["typ"] == PT_UL
                ok += g
                if not g:
                    fehl.append((s["K"], s["slot"]))
            else:
                leer += 1
                if s["crc_ok"]:
                    fehl.append(("leer mit crc_ok", s["K"], s["slot"]))
        n_sent = sum(1 for n0 in ref if n0 + BEDARF <= len(bi))
        melde(ok == n_sent and n_sent >= 10 and not fehl, "Lauf ul, BS: jeder UL-Schlitz des UE an der Lage b + 0 "
              "(Suche im Sendestrom + Verzögerung), Stufe USERTAB.ul_stufe, Nutzbytes = Sendebytes, Prüfsumme: %d/%d; "
              "zugewiesen ohne Sendung (UE ohne Daten): %d Pakete mit crc_ok = 0%s" % (
                  ok, n_sent, leer, (" Abweichung %s" % fehl[:4]) if fehl else ""))
        Z.update(bs_ng=(ok, n_sent, leer), bs_ng_pakete=len(rb_["ng"]),
                 bs_tau=(min(s["tau8"] for s in ng_bs if s.get("vollst") and s["n0"] in ref),
                         max(s["tau8"] for s in ng_bs if s.get("vollst") and s["n0"] in ref)) if ok else None)
    Z["unsicher_bs"] = sum(s["unsicher"] for s in rb_["schlitze"])
    Z["plan_abw_bs"] = sum(bool(s.get("plan_abw")) for s in rb_["schlitze"])
    return P, Z, r, rb_


LAEUFE_BELEG = [
    dict(name="ul", scen="ul", stufe=2),
    dict(name="m0", scen="muster", stufe=0),
    dict(name="m2", scen="muster", stufe=2),
    dict(name="m7", scen="muster", stufe=7),
    dict(name="m10", scen="muster", stufe=10),
    dict(name="m14", scen="muster", stufe=14),
    dict(name="rausch", scen="muster", stufe=2, delay=5.0, snr=15.0),
    dict(name="f_p100", scen="muster", stufe=7),
    dict(name="f_m100", scen="muster", stufe=7),
    dict(name="f_p400", scen="muster", stufe=7),
]


def beleg(argv):
    verz = argv[0] if argv else os.path.join(NG, "tb", "m1", "build", "lauf_rx")
    nur = argv[1].split(",") if len(argv) > 1 else None
    alle, kenn = [], []
    fehlt = False
    for L in LAEUFE_BELEG:
        if nur and L["name"] not in nur:
            continue
        if not os.path.exists(os.path.join(verz, L["name"] + ".ue_rx.bin")):
            print("fehlt: %s" % L["name"])
            alle.append((False, "%s: Ströme fehlen in %s" % (L["name"], verz)))
            fehlt = True
            continue
        P, Z, _, _ = beleg_lauf(L, verz)
        for ok, t in P:
            print("%-4s %s" % ("OK" if ok else "FAIL", t), flush=True)
        print("     Kennzahlen %s" % Z, flush=True)
        alle += P
        kenn.append(Z)
    nf = sum(not ok for ok, _ in alle)
    schluss = "RAHMEN_FEST_RX_BELEG %s checks=%d failed=%d" % ("PASS" if nf == 0 and alle else "FAIL", len(alle), nf)
    print(schluss)
    if not nur and not fehlt:                      # ohne Ströme bleibt die vorhandene Ergebnisdatei stehen
        schreibe_ergebnis(verz, alle, kenn, schluss)
    return alle, kenn


def schreibe_ergebnis(verz, alle, kenn, schluss):
    """kurze Ergebnisdatei ng/sim/ergebnis/rahmen_fest_rx.txt (Zahlen aus diesem Lauf)"""
    import datetime
    import io
    import contextlib
    puf = io.StringIO()
    with contextlib.redirect_stdout(puf):
        st_ok = selbsttest()
    st_zeile = puf.getvalue().strip().splitlines()[-1]
    Z = {z["name"]: z for z in kenn}
    L = ["rahmen_fest_rx.py – Belege an den Läufen von ng/tb/m1 (Stand M1, Bau aus ng/tb/m1/build/m1_quellen), %s" %
         datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
         "Ströme: %s/<Lauf>.{ue,bs}_{rx,tx}.bin, .log (Vtb scen= stufe= max_sf=40, ul 56; rausch snr=15 cfo_hz=300 delay=5 "
         "gain=0.5 seed=7; f_p100/f_m100/f_p400 cfo_step_hz=+100/−100/+400 cfo_step_sf=18 [cfo_step_sym=4]); die .bin "
         "werden nach dem Lauf gelöscht, neu: bash ng/tb/m1/bau.sh <obj> ng/tb/m1/build/m1_quellen, dann "
         "<obj>/Vtb romdir=<obj>/rom out=<verz>/<Lauf> scen=… (je Lauf rund 70 s, in hnap.slice)" % verz,
         "Selbsttest: %s" % st_zeile,
         "Spalten je Lauf: UE 0xA5 ist/soll (Wort für Wort gleich der Mitschrift PKT), NG am UE (RTL-gleich), BS 0xA5 "
         "ist/soll, NG an der BS; Zeitlage tau8 (1/8 Abtastwert), Durchläufe Mittel/max, Ablage Hz, Abstand Schätzung − "
         "Startwert Hz"]
    for n, z in Z.items():
        if n == "ul":
            L.append("ul      UE 0xA5 %d/%d | NG UE %d Pakete, %d/%d richtig (Bytes = TXMEM der BS, Lage, Stufe, CRC), "
                     "Typ/userid %s, tau8 %s, its %s | BS 0xA5 %d/%d (RA + ULCTRL) | NG BS %d Pakete, %d/%d richtig, "
                     "tau8 %s, zugewiesen ohne Sendung %d | unsicher UE %d BS %d, BS-Stufe am Schlitzende anders %d" % (
                         z["ue_alt"][0], z["ue_alt"][1], z["ue_ng_pakete"], z["ue_ng"][0], z["ue_ng"][1],
                         z["ue_typen"], z["tau"], z["its"], z["bs_alt"][0], z["bs_alt"][1], z["bs_ng_pakete"],
                         z["bs_ng"][0], z["bs_ng"][1], z["bs_tau"], z["bs_ng"][2], z["ue_unsicher"], z["unsicher_bs"],
                         z["plan_abw_bs"]))
        else:
            L.append("%-7s UE 0xA5 %d/%d | NG UE 0 Pakete (DLCTRL ohne Zuweisung), %d NG_REF; Zwangsempfang %d/%d richtig "
                     "(Lage, Muster, CRC), tau8 %s, its %.1f/%d, Ablage %+.0f … %+.0f Hz, gegen Startwert %+.0f … %+.0f Hz | "
                     "BS 0xA5 %d/%d (RA) | NG BS 0" % (
                         n, z["ue_alt"][0], z["ue_alt"][1], z["ue_ngref"], z["ue_zwang"][0], z["ue_zwang"][1], z["tau"],
                         z["its"][0], z["its"][1], z["ablage"][0], z["ablage"][1], z["gegen_start"][0],
                         z["gegen_start"][1], z["bs_alt"][0], z["bs_alt"][1]))
    fails = [t for ok, t in alle if not ok]
    L += ["FAIL " + t for t in fails]
    L.append(schluss + ("" if st_ok else " (Selbsttest FAIL)"))
    pfad = os.path.join(HIER, "ergebnis", "rahmen_fest_rx.txt")
    # spätere Abschnitte (ab „==== C1“, Arbeitspaket C1.3 und folgende) bleiben beim Neuschreiben der M1-Belege stehen
    nachtrag = []
    if os.path.exists(pfad):
        alt_z = open(pfad).read().splitlines()
        i0 = next((j for j, z in enumerate(alt_z) if z.startswith("==== C1")), None)
        if i0 is not None:
            nachtrag = [""] + alt_z[i0:]
    with open(pfad, "w") as f:
        f.write("\n".join(L + nachtrag) + "\n")
    print("geschrieben: %s" % pfad)


def beleg_m2(argv):
    """Belege an den vorhandenen Strömen von ng/tb/m2 (Stand M2, sw_en = 0): je Lauf beide Seiten, jedes Paket 0xA5
    und 0xA6 Wort für Wort gegen die Mitschrift PKT des RTL, mit der Registerrekonstruktion und dem reihenfolgetreuen
    Abgleich von run_m2 (nur gelesen; Pakete, deren Zeit hinter dem Laufende liegt, dürfen fehlen). Läufe mit Neustart
    der Zeitbasis oder Störung prüft nur run_m2 selbst. → Liste (ok, Text)"""
    m2 = os.path.join(NG, "tb", "m2")
    if m2 not in sys.path:
        sys.path.insert(0, m2)
    import run_m2
    verz = argv[0] if argv else os.path.join(m2, "build", "lauf")
    cps = {L["name"]: L.get("cps", 128) for L in run_m2.LAEUFE + [run_m2.MUTLAUF]}
    if len(argv) > 1:
        namen = argv[1].split(",")
    else:
        namen = sorted(f[:-len(".ue_rx.bin")] for f in os.listdir(verz) if f.endswith(".ue_rx.bin"))
    aus = []
    for name in namen:
        pre = os.path.join(verz, name)
        M = run_m2.lies_log(pre + ".log")
        seg_u = run_m2.strom_abschnitte(pre + ".ue_rx.bin")
        seg_b = run_m2.strom_abschnitte(pre + ".bs_rx.bin")
        if len(seg_u) != 1 or len(seg_b) != 1:
            aus.append((True, "m2 %s: übergangen (Neustart der Zeitbasis, %d/%d Abschnitte)" % (name, len(seg_u), len(seg_b))))
            continue
        regs_ue, regs_bs, _ = run_m2.register(M, sys.modules[__name__], 0, 1 << 62)
        c = cps.get(name, 128)
        for inst, r, n_strom, wer in ((1, ue_empfang(seg_u[0][0], seg_u[0][1], regs_ue, c), len(seg_u[0][0]), "UE"),
                                      (0, bs_empfang(seg_b[0][0], seg_b[0][1], regs_bs, c), len(seg_b[0][0]), "BS")):
            ist = run_m2.pkt_zeilen(M, inst)
            for magic, liste in ((0xA6, r["ng"]), (0xA5, r["alt"])):
                a = [z[1] for z in ist if z[1].startswith("%02x" % magic)]
                soll = [zeile(p) for p in liste]
                paare, bruch, fehl = run_m2.gleiche_folge(a, soll)
                rand = [j for j in fehl if liste[j]["zeit"] + 600 > n_strom]
                ok = bruch is None and len(fehl) == len(rand)
                aus.append((ok, "m2 %s %s 0x%02X: %d Pakete der Mitschrift, %d Wort für Wort = Modell (%d Soll, %d am "
                                "Laufende unterwegs)" % (name, wer, magic, len(a), len(paare), len(soll), len(rand))))
    for ok, t in aus:
        print("%-4s %s" % ("OK" if ok else "FAIL", t), flush=True)
    nf = sum(not ok for ok, _ in aus)
    print("RAHMEN_FEST_RX_BELEG_M2 %s checks=%d failed=%d" % ("PASS" if aus and nf == 0 else "FAIL", len(aus), nf))
    return aus


# ---------------------------------------------------------------------------------------------------- Mutanten (C2)
# Empfindlichkeit des Selbsttests C2 (Arbeitspaket C2.6; Muster: MUTANTEN in ng/tb/tx_top/run_tx_top.py): je Eintrag
# (Name, Fundstelle, Ersatz) – die Fundstelle muss im Quelltext außerhalb dieses Blocks genau einmal stehen.
# MUTANTEN-ANFANG
MUTANTEN = [
    ("NDI aus block[4 + k] (Wortlaut der Naht §5.2)", "neu=((blk >> (20 + k)) & 1) if harq_en else 1)",
     "neu=((blk >> (4 + k)) & 1) if harq_en else 1)"),
    ("Wechsel lässt g stehen", "self.n[p], self.b[p], self.g[p] = int(d), 1, 0", "self.n[p], self.b[p] = int(d), 1"),
    ("art 2 nicht immer neu", "return 1 if art == 2 else int(not self.g[p])", "return int(not self.g[p])"),
    ("Sendungszähler sättigt nicht", "self.s[platz] = 1 if neu else min(self.s[platz] + 1, 3)",
     "self.s[platz] = 1 if neu else (self.s[platz] + 1)"),
    ("art 2 lässt g stehen", "        elif art == 2:\n            self.g[platz] = 0\n", ""),
    ("Stufenwechsel im Decoder übersehen", "frisch = bool(neu) or pl is None or pl[0] != stufe", "frisch = bool(neu) or pl is None"),
    ("KTU meldet verloren 3", "w = sw_paket(fr[k], sfn, ek, 0, 0, [], VERL_NICHT_HOERBAR)",
     "w = sw_paket(fr[k], sfn, ek, 0, 0, [], VERL_AUFTRAG)"),
    ("Klassenmaske vertauscht (KT = 011)", "m = (0 if int(u2(t_ent)) & 1 else 4) | (0 if t2v else 3)",
     "m = (0 if t2v else 4) | (0 if int(u2(t_ent)) & 1 else 3)"),
    ("BS: neu aus RX_DESC[8]", "s.update(neu=(d >> 9) & 1, platz=(d >> 6) & 7)", "s.update(neu=(d >> 8) & 1, platz=(d >> 6) & 7)"),
    ("BS: platz aus RX_DESC[9:7]", "s.update(neu=(d >> 9) & 1, platz=(d >> 6) & 7)", "s.update(neu=(d >> 9) & 1, platz=(d >> 7) & 7)"),
    ("Tonfenster einen Abtastwert früher", "                ende = b + korr + 65\n", "                ende = b + korr + 64\n"),
    ("Rauschring ohne Annahmeregel", "ring.neu(np.array([pu]), np.array([er]), np.array([pg]))[0]",
     "ring.neu(np.array([pu]), np.array([er]))[0]"),
    ("Paket Typ 8 ohne slot", "((symbol & 3) << 11) | (int(n_ton > 0) << 8)", "(int(n_ton > 0) << 8)"),
    ("BS: Verlustpaket zählt den Sendungszähler", "            snd = H.sendungen(platz, neu)                       # Verlustpaket",
     "            snd = H.annahme(platz, neu)                       # Verlustpaket"),
    ("eingespeister Verlust 5 wirkt", "            if fehl == VERL_NICHT_HOERBAR:                 # C2", "            if False:                 # C2"),
    ("q_ok auch für Rundsendungen", 'if p["typ"] == PT_DLU and (p["worte"][1] >> 8) & 1]', 'if (p["worte"][1] >> 8) & 1]'),
    ("NG_HARQ.clr löscht nur b", "        self.b, self.g = [0] * 8, [0] * 8\n", "        self.b = [0] * 8\n"),
    ("cnt_komb zählt jeden Auftrag", "        if not neu:\n            self.komb += 1", "        self.komb += 1"),
    ("UE: Verlustpaket ohne eigene Kopffelder", "                if not dekodiert(x):", "                if False:"),
    ("NG_TON nicht gelesen", '                v = int(ng_ton(x["b"]))', "                v = NG_TON_RESET"),
    ("Paket Typ 8 ohne Energie in W3", 'w = ton_paket(x["frame"], x["sf"], x["symbol"], nutz, _energie(ia, qa, a_))',
     'w = ton_paket(x["frame"], x["sf"], x["symbol"], nutz, 0)'),
    ("Ring ohne die vom Dekoder abgelehnten Schlitze",
     'if s["empfang"] and s.get("vollst") and s["verloren"] in (VERL_GUELTIG, VERL_DEKODER)]\n        ev += ',
     'if s["empfang"] and s.get("vollst") and s["verloren"] == VERL_GUELTIG]\n        ev += '),
    ("kt_modell: D3 des Vorgängers vergessen", "art_k[2] == 1, art3_vor == 1]", "art_k[2] == 1, False]"),
    ("kt_modell: Art F zählt", "return int(bool(frei) and qart_t2 in (0, 1) and any(s_))",
     "return int(bool(frei) and qart_t2 in (0, 1, 2) and any(s_))"),
]
# Empfindlichkeit des Selbsttests C3 (Arbeitspaket C3.4): python3 rahmen_fest_rx.py --mutanten-c3 [VON [BIS]]
MUTANTEN_C3 = [
    ("Paket Typ 11/12 ohne crc_ok", "(int(bool(gueltig) and da) << 8)", "(0 << 8)"),
    ("Paket Typ 12 ohne rach_timing in W5", 'w = blk_paket(PT_RA, fr_, 0, nutz, gut, w5_ra(x["timing"]), ',
     'w = blk_paket(PT_RA, fr_, 0, nutz, gut, w5_ra(0), '),
    ("Stufe 1 liest die Steuerworte mit T2", '    kode = "T3" if stufe >= 1 else "T2"\n', '    kode = "T2"\n'),
    ("Systemblock ohne sb_lesen gelesen", "            if not (v >> 18) & 1:\n", "            if False:\n"),
    ("ue_u1_akt sperrt den Systemblock nicht",
     'fehl = VERL_NICHT_HOERBAR if int(u1(t_ent)) & 1 else (0 if fehl == VERL_NICHT_HOERBAR else fehl)',
     'fehl = 0 if fehl == VERL_NICHT_HOERBAR else fehl'),
    ("Systemblock schreibt den Kontext nicht fort", '                kout(Z["ktx"], fehl, kin, t_kout)\n            sb_.update(',
     '                pass\n            sb_.update('),
    ("Typ 11: Energie vom Referenzfenster", "e_hi = _energie(i, q, n0 + SYM * BLK_N[FORM_SB] + sf.CP - sf.RUECK)",
     "e_hi = _energie(i, q, n0 + sf.CP - sf.RUECK)"),
    ("Typ 12: Energie vom Referenzfenster", "e_hi = _energie(ia_, qa_, n0 + SYM * BLK_N[FORM_RA] + sf.CP - sf.RUECK)",
     "e_hi = _energie(ia_, qa_, n0 + sf.CP - sf.RUECK)"),
    ("Startwert des Kontexts nicht sync_cfo", "dth0 = s32(syms[k - 1][3]) if R is None else sync_cfo_bei(t_ent)",
     "dth0 = s32(syms[k - 1][3]) if R is None else 0"),
    ("CFO-Filter der Neusuche fehlt", 'cfo=(pv + (((s32(a["roh"]) - pv) * CFO_FILT + (1 << 13)) >> 14)) & M32, fertig=True',
     'cfo=a["roh"], fertig=True'),
    ("CFO-Filter mit sync_cfo statt Kontext", '                pv = kd if kn else s32(sc["cfo"])', '                pv = s32(sc["cfo"])'),
    ("CFO-Filter mit dem Kontext nach den späteren Aufträgen", '                kn, kd = kx_bei(a["b48"])',
     '                kn, kd = kx["n"], kx["dth"]'),
    ("Akquisition ohne Verzug gemeldet", 'verzug = int(regs.get("sync_verzug", math.ceil(T_SYNC_MELD / c)))',
     'verzug = int(regs.get("sync_verzug", 0))'),
    ("Suche ohne Grenze sy_lim_n", "        ende = t_ende if lim_n is None else min(int(lim_n), t_ende)\n", "        ende = t_ende\n"),
    ("halt aus NG_SYNC nicht übernommen", '        ext.append((t, "reg", (w & 31, (w >> 8) & 63, (w >> 16) & 1)))',
     '        ext.append((t, "reg", (16, (w >> 8) & 63, (w >> 16) & 1)))'),
    ("ng_sync_neu (NG_SYNC[31]) wirkt nicht", "        if (w >> 31) & 1:\n            ext.append(", "        if False:\n            ext.append("),
    ("Raster der BS ohne rx_offset", '    rx_off = (int(regs.get("rx0", 17)) - 34 * SYM) if rolle == "bs" else 0\n', "    rx_off = 0\n"),
    ("Anfrage immer mit Vorwissen", '                if x["vorw"]:\n', "                if True:\n"),
    ("Anfrage ohne Vorwissen ohne den Startwert ra_cfo", '                    kin.dtheta[0] = s32(x["cfo"])\n',
     "                    kin.dtheta[0] = 0\n"),
    ("Referenz der Anfrage nicht im Rauschring", '        ev += [(x["t_mess"], 1, x) for x in ra_ev if "t_mess" in x]', "        pass"),
    ("Tontafel 3 in Stufe 2", 'ton_tafel = int(regs.get("tontafel") or (4 if R is not None else 3))',
     'ton_tafel = int(regs.get("tontafel") or 3)'),
    ("Ringregel 1 in Stufe 2", 'ring_regel = int(regs.get("ring_regel") or (2 if R is not None else 1))',
     'ring_regel = int(regs.get("ring_regel") or 1)'),
    ("BS: Typ 11 mit Art 3 löst einen Datenschlitz aus", '            elif e["typ"] == T_NG_REF and e["art"] == 0:',
     '            elif e["typ"] == T_NG_REF:'),
    ("Typ 10 und Typ 11 nicht in Ereignisfolge", 'c_ngsw = c_sw if not c_sb else sorted(c_sw + c_sb, key=lambda p: p["n0"])',
     "c_ngsw = c_sw + c_sb"),
    ("Schlitzlage am UE ohne die Epoche (ein Abtastwert später)", "syms = [(sfn_, sym_, 0, 0, basis_ + 67) for",
     "syms = [(sfn_, sym_, 0, 0, basis_ + 68) for"),
    ("Verlust eingespeist: Paket Typ 12 mit Messwerten", '            if fehl == 0:\n                if x["vorw"]:',
     '            if fehl in (0, VERL_STAU):\n                if x["vorw"]:'),
]
# MUTANTEN-ENDE


def mutanten(von=0, bis=None, liste=None, test="selbsttest_c2", marke="RAHMEN_FEST_RX_MUTANTEN"):
    """python3 rahmen_fest_rx.py --mutanten [VON [BIS]]: fährt selbsttest_c2 auf der unveränderten Fassung (muss
    bestehen) und je Mutant auf dem Quelltext mit ersetzter Fundstelle (muss fehlschlagen oder abbrechen). Rund 4 s je
    Mutant, ein Prozess. Letzte Zeile RAHMEN_FEST_RX_MUTANTEN PASS|FAIL; Rückgabe True/False.
    --mutanten-c3 [VON [BIS]]: dasselbe mit der Liste MUTANTEN_C3 und selbsttest_c3 (rund 6 s je Mutant; letzte Zeile
    RAHMEN_FEST_RX_MUTANTEN_C3 PASS|FAIL)."""
    liste = MUTANTEN if liste is None else liste
    import contextlib
    import io
    text = open(os.path.abspath(__file__)).read()
    a, b = text.index("# MUTANTEN-" + "ANFANG"), text.index("# MUTANTEN-" + "ENDE")
    rest = text[:a] + text[b:]

    def lauf(quelle):
        erg, puf = [], io.StringIO()
        try:
            m = {"__name__": "rahmen_fest_rx_mutant", "__file__": os.path.abspath(__file__)}
            with contextlib.redirect_stdout(puf):
                exec(compile(quelle, "rahmen_fest_rx (Mutant)", "exec"), m)
                m[test](lambda ok, t: erg.append((bool(ok), t)))
        except Exception as e:                           # noqa: BLE001 – ein Abbruch zählt als erkannt
            return ["Ausnahme %s: %s" % (type(e).__name__, str(e)[:60])]
        return [t for ok, t in erg if not ok]

    f0 = lauf(rest)
    print("%-4s unverändert: %s %s" % ("OK" if not f0 else "FAIL", test, "besteht" if not f0 else f0[0][:90]), flush=True)
    n, n_erk = 0, 0
    for j, (name, alt, neu) in enumerate(liste):
        if j < von or (bis is not None and j >= bis):
            continue
        n += 1
        if rest.count(alt) != 1:
            print("FAIL Mutant %d %s: Fundstelle %d-mal" % (j, name, rest.count(alt)), flush=True)
            continue
        f = lauf(rest.replace(alt, neu))
        n_erk += bool(f)
        print("%-4s Mutant %d %s: %s" % ("OK" if f else "FAIL", j, name, ("erkannt – " + f[0][:70]) if f else "nicht erkannt"),
              flush=True)
    gut = not f0 and n_erk == n
    print("%s %s erkannt=%d von %d" % (marke, "PASS" if gut else "FAIL", n_erk, n))
    return gut


def main():
    a = sys.argv[1:]
    if a and a[0] == "--selbsttest":
        sys.exit(0 if selbsttest() else 1)
    if a and a[0] == "--selbsttest-c3":
        sys.exit(0 if selbsttest_nur_c3() else 1)
    if a and a[0] == "--mutanten":
        sys.exit(0 if mutanten(*[int(x) for x in a[1:3]]) else 1)
    if a and a[0] == "--mutanten-c3":
        b = [int(x) for x in a[1:3]]
        sys.exit(0 if mutanten(b[0] if b else 0, b[1] if len(b) > 1 else None, MUTANTEN_C3, "selbsttest_c3",
                               "RAHMEN_FEST_RX_MUTANTEN_C3") else 1)
    if a and a[0] == "--beleg-m2":
        aus = beleg_m2(a[1:])
        sys.exit(0 if aus and all(ok for ok, _ in aus) else 1)
    if a and a[0] == "--beleg":
        alle, _ = beleg(a[1:])
        sys.exit(0 if alle and all(ok for ok, _ in alle) else 1)
    print(__doc__)
    sys.exit(2)


if __name__ == "__main__":
    main()
