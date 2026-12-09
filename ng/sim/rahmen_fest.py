#!/usr/bin/env python3
"""rahmen_fest.py – bitgenaues Sollmodell des HNAP-NG-Sendewegs für ganze Unterrahmen (Stand M1, ng/fpga/einbau_m1.md).

Bildet den Abtaststrom von ng/rtl/ng_tx_top.v (mit ng_tx_ctl, ng_tx_coder) Wert für Wert nach – vor und hinter dem
Sendetiefpass G33, dazu PTT (UE), tx_first, Sättigungsmerker, die Coder-Aufträge und die erwarteten Fehlerpulse.
Gerechnet wird nur mit ganzen Zahlen. Bausteine (alle nur gelesen):
  alte Symbole   fpga/model/hnap_fxp/tx.py (OfdmTx samt Pilot-PN, Präambeln, Kanalkodierung der Steuerkanäle;
                 so wie fpga_ng/tb/ap22/ap22_prep.py es für den Bestand benutzt)
  NG-Schlitze    ng/sim/ldpc_fest.py (Kode.kodiere, sende_f: Nutzbytes -> E Sendebits in Reihenfolge f) und
                 ng/sim/schlitz_fest.py (Sender: Zellen S1, Raster S2, IFFT S3, Fenster W1 S4, G33 S5)
  Symboltafel    fpga_ng/tools/gen_symtab_ng.py (symtab_ng1; der Prüfstand vergleicht sie mit ng/rtl/rom/symtab_ng1.hex)

Zusammenführung (einbau_m1.md §3, §5; entschieden nach dem Maßstab "NG-Schlitz sieht für schlitz_fest aus wie ein
einzelner Schlitz, alte Symbole sind in ihrem FFT-Fenster bitgleich zum Bestand"):
  Je Symbolperiode p liefern zwei Sender je einen Wert pro Abtastwert n = 0 … 67:
    alt  a_p[n]: tx.OfdmTx.symbol des Symboltyps (Präambel, Pilotsymbol mit Zellen, Nullsymbol); für NG-Typen,
         Leer-, PTT- und nicht gesendete Symbole 0. Sättigungsmerker = Wert passte nicht in s16 (trunc0 auf s19).
    NG   g_p[n] (Fenster W1, win_en = 1): n = 0: sat16(trunc0(x_p[60] + x_{p−1}[0], 9)), n = 1 … 67:
         sat16(trunc0(x_p[(n + 60) mod 64], 8)); x_p = IFFT des NG-Symbols bzw. 0 (kein NG-Symbol gesendet).
         Das ist schlitz_fest.Sender.fenster über die aneinandergereihten Perioden: der Auslauf x_{p−1}[0]/2 des
         letzten NG-Symbols liegt auf Abtastwert 0 der Folgeperiode, ein NG_REF nach einem alten Symbol beginnt mit
         dem halben ersten Wert. win_en = 0: n = 0 wie n = 1 … 67 (nur Schutzzeit).
    Summe v[n] = sat16(a + g) je Komponente (nur am Abtastwert 0 nach einem NG-Symbol sind beide ≠ 0);
         Merker = Merker(a) | Merker(g) | Überlauf der Summe.
  G33 (lp_en = 1): y[n] = sat16(rshr(Σ_k G33[k]·v[n − k], 17)) mit v[< Anfang] = 0; Ausgang beim tb_stb n ist
         y[n − 1] (Vorausrechnung, ng_txlp.v), Merker = Überlauf von y. lp_en = 0: Ausgang = v[n].
  tx_first: Merker an Abtastwert 0 eines gesendeten NG_REF, hinter G33 um einen Abtastwert verzögert.
Ablauf (ng_tx_ctl.v Kopf; ARCH §5.2.1, §8.4) – je Unterrahmen K (Parität K mod 2, Tafel nach Rolle und K mod 8):
  BS: alle Symbole werden gesendet, wenn der Latch-Punkt (lt von Symbol 0) mit tx_enable lag; DLCTRL aus ASSIGN,
      Sync-Info (Unterrahmen 0) aus BS_SYNCINFO; Schlitz s mit Zellen nur bei gültigem Deskriptor (valid, Stufe ≠ 15)
      und rechtzeitig fertigem Kodierer; leere Schlitze tragen NG_REF und NG-Piloten. Ohne COMMIT: Deskriptoren und
      Zuweisungen 0.
  UE: gesendet wird ein Kanal nur, wenn zugewiesen (DLCTRL des Unterrahmens, crc_ok), Deskriptor gültig (bzw.
      UE_ULCTRL passend), COMMIT und Freigabe (go); RA-Burst (S0A, S0B, S1, RA_REQ) bei send_ra.
  Frist: ein Kanal ist rechtzeitig kodiert, wenn der Coder vor der Auswertung des ersten Zellen-Symbols fertig ist:
      NG-Schlitz LATCH_LEAD·68 + V Abtastwerte ab dem lt-Ereignis des NG_REF, alte Kanäle LATCH_LEAD·68 + V − 68
      (V = PTT.lead + 1 am UE, 0 an der BS). Codiererzeit je Stufe = Takte von ng_ldpc_enc (gemessen,
      ng/tb/ldpc_enc/ergebnis.txt:12-26) + 2, bei W = 8 dazu k/8 − 1 Wartetakte (ng_tx_coder.v:65-68; in ng/tb/tx_top
      für alle 15 Stufen bestätigt). Liegt die Rechnung näher als 300 Takte an der Frist, bricht das Modell ab.
  Pilot-PN alt: Neustart am Symbol mit Tafelbit pn_reset und am ersten gesendeten Symbol nach einer Sendepause
      (BS: Unterrahmen nicht gesendet; UE: tx_enable/go = 0); NG-Symbole verbrauchen keine PN-Bits.
  NG-Pilotzeile m: Zahl der seit dem letzten angenommenen NG_REF angenommenen NG_DATA-Aufträge (hält bei 12).
  Fehlerwege: Flush (tx_flush) bei (K, f) in Abtastwert 34: Symbole ab f + 2 von K nicht gesendet, Aufträge verworfen,
      ab dem nächsten Latch-Punkt normal. Zurückgezogener Symbol-Auftrag (K, q): Periode q ist in beiden Sendern leer,
      nichts angenommen (PN, Pilotzeile, Mapper bleiben stehen; die Folgesymbole des Schlitzes rücken um eines nach);
      der Auftrag des letzten Schlitzsymbols gibt dabei seine Bank frei (ng_tx_ctl, NG-Korrektur).

Schnittstellen:
  szenario (dict; Beispiele: ng/tb/tx_top/run_tx_top.py szenarien(), selbsttest() unten):
      rolle 'bs'|'ue', win_en, lp_en, latch_lead, cps (kleinster Takt je Abtastwert, für die Frist), ptt_lead,
      ptt_tail, syncinfo (BS), k_start (erster Unterrahmen mit tx_enable bzw. Freigabe), teil = {K: Inhalt},
      flush = [(K, f)] (nur BS, f <= 60), rueckzug = [(K, q)] (nicht NG_REF, nicht erstes Datensymbol),
      ra = {K: (ruid, rtry)} (UE), aus = Menge von K ohne tx_enable am Latch-Punkt (BS)
      Inhalt BS: commit, assign (10 Nibbles), desc {slot: (valid, stufe, rv)}, nutz {slot: bytes}
      Inhalt UE: commit, ul (Bits Slot 0-3), uc (Bits ULCTRL 0-1), crc (1 = DLCTRL gültig), desc, nutz,
                 ulctrl (valid, slot, parität, 3 Bytes) oder None
  rahmen(szenario, k_von, k_bis) -> dict
      vor_i/vor_q/vor_sat/tag     (N,) Summe vor G33 je Abtastwert (N = 4352·(k_bis − k_von), Index 0 = (k_von, 0, 0));
                                  vor k_von wird nichts gesendet (G33-Gedächtnis 0)
      alt_i/alt_q, ng_i/ng_q       Anteile der beiden Sender vor der Summe
      aus_i/aus_q/aus_sat/aus_first  Ausgang beim tx_stb desselben Abtastwerts (hinter ng_txlp)
      ptt                          PTT-Zustand je Abtastwert (UE; BS 0)
      perioden                     je Symbol dict(k, q, typ, send, zellen, rueck, zeile, alt_typ)
      auftraege                    Coder-Aufträge in Reihenfolge [(K, q, (kind, stufe, rv, par, slot))], q = Symbol
                                   des lt-Ereignisses (NG_REF, DLCTRL 0, SYNCINFO 62, ULCTRL, S0A 50)
      fehler                       erwartete Pulse je err_vec-Bit {bit: Zahl} bis zum Ende von k_bis − 1 (samt der
                                   Auswertung von Symbol 0 des Unterrahmens k_bis)
      schlitze                     je NG-Schlitz dict(k, slot, stufe, rv, zellen, rechtzeitig, bits)
  kodiere(stufe, rv, nutzbytes) -> Sendebits f (E,);  kodier_takte(stufe) -> Takte des Coder-Auftrags
  muster(stufe, z), zufall(stufe, rng) -> Nutzbytes (Prüfmuster der Software bzw. Zufall)
  SYMTAB, tafel(rolle, k[, sw_en]), SF_SMP = 4352, _pos(k, q, n) = Sendeposition (k·64 + q)·68 + n
  python3 rahmen_fest.py --selbsttest   Prüfungen des Modells selbst (Einzelschlitz = schlitz_fest, alte Symbole =
                                        tx.py, G33 = Sender.tiefpass, Steuerbereich = Einzelsymbole aus den Ringen);
                                        letzte Zeile RAHMEN_FEST PASS|FAIL

================================================================================================== Stand C1 (sw_en = 1)
Arbeitspaket C1.3 (ng/fpga/einbau_plan_c.md §1.1, §2.1 Nr. 2–4, §3; Naht ng/fpga/c1_naht.md §1, §3, §7). Mit
szenario["sw_en"] = 1 gilt die Tafel symtab_ng2 (fpga_ng/tools/gen_symtab_ng2.py): DL/DL-SF0 0 SE0, 1 SE1, 2 SREF,
3 SE2 (Art 1); DLCTRL und die alten Piloten von DL 0, 1, 3 entfallen, alles andere wie sw_en = 0. Ohne sw_en (oder 0)
rechnet das Modell Wert für Wert wie vor C1.3 (geprüft gegen die Kopie des alten Modells auf allen Szenarien von
ng/tb/tx_top, ergebnis/rahmen_fest_rx.txt Abschnitt C1.3).
  Eingang BS je Unterrahmen K (teil[K], nur mit commit, sonst wie ein leerer Latch): sw = bis zu drei Einträge k = 0 … 2
      (SW_TAB<p>, Eintrag k): None = ungültig, sonst (kand, ring) oder dict(kand=…, ring=…) mit den Ringbytes (TXMEM
      Schlitz 3 ab Byte 448 + 16·k; Ringbit j = Bit j mod 8 von Byte j div 8), oder dict(kand=…, n=…, kennung=…) bzw.
      dict(kand=…, block=…), dann rechnet das Modell den Ring selbst (ring_bytes, = steuer.py T2 + Anpassung 72);
      ring_l = Ringlänge L (Vorgabe 72). assign (ASSIGN) bleibt ohne Wirkung, weil die Tafel kein DLCTRL mehr hat.
  Coder-Auftrag kind 6 (K_STEUER) am lt-Punkt von DL 0 (Eintrag mit first), wenn gesendet wird (en) und mindestens ein
      Eintrag gültig ist; Logzeile in auftraege wie die anderen (6, 0, 0, Parität, 0). Für jeden gültigen Eintrag mit
      kand 0 … 4 und 1 ≤ L ≤ 128 in der Folge k = 0, 1, 2 (kand 5–7, L = 0, L > 128: übergangen, Naht §3):
      (s0, n) = (0, 1), (1, 1), (2, 1), (0, 2), (0, 3) für kand 0 … 4; Bitspeicher[9728 + 80·s0 + j] = Ring[j mod L],
      j = 0 … 80n − 1 – ein späterer Eintrag überschreibt (Naht §3: der mit dem größeren k gilt).
      Frist wie ein alter Steuerkanal: fertig vor der Auswertung von DL 0, also (LATCH_LEAD·68 − 68)·cps Takte nach
      dem lt-Ereignis; Coderzeit T_SW = 1 000 Takte als obere Schätzung (S: 3 Einträge × (16 Byte × 2 Takte + 240 Bit
      zu je einem Takt) = 816, dazu Ablauf) – bei LATCH_LEAD 2 und cps ≥ 128 liegt die Frist bei ≥ 8 704 Takten.
  Senden (BS): alle vier Art-1-Symbole mit en wie jedes Symbol des Unterrahmens. SREF = NG-Referenzsymbol (wie NG_REF,
      auch tx_first an Abtastwert 0 und Pilotzähler m = 0). SE s (Typ 12, slot = s): Piloten PIL[s] (Pilotzeile aus
      dem slot-Feld, der Zähler m bleibt unberührt) IMMER, auch ohne Steuerwort (steuer.PILOTEN_IMMER_C, Naht §3);
      Zellen nur, wenn ein ausgewerteter Eintrag das SE überdeckt und der Coder rechtzeitig fertig war:
      Zelle c = 0 … 39 auf dem Datenträger c (aufsteigend) = MAP[2][Bit 2c] + j·MAP[2][Bit 2c + 1] aus den 80 Bit des
      SE (Bit 0 = positive Achse, wie der Datenschlitz QPSK, schlitz_fest S1). Sonst Fehlerpuls err_vec[2] je SE-Symbol,
      das Zellen tragen sollte (wie ein verspätetes Datensymbol).
  Ausgabe zusätzlich: steuer = je Unterrahmen mit Coder-Auftrag dict(k, eintraege [(k, kand, ausgewertet)], se {s:
      80 Sendebits}, rechtzeitig); perioden[…]["art"] (0/1), ["se"] (SE-Nummer oder None).
  ring_bytes(n=…, kennung=…) bzw. ring_bytes(block=…) -> 16 Byte (Bytes 9–15 = 0); steuerblock(n, kennung) -> block[35:0]
  UE-Sender: unverändert (die UL-Tafeln von symtab_ng2 sind die von symtab_ng1; die Zuteilung kommt bei sw_en = 1 aus
      ng_sw_rx in derselben Form ue_dlctrl, also wie bisher über teil[K]["ul"]).

================================================================================================== Stand C2 (ton_en = 1)
Arbeitspaket C2.6 (ng/fpga/einbau_plan_c.md §5.2; C2-Naht ng/fpga/c2_naht.md §1 Nr. 2, §2, §3, §11). Tonsymbole T1/T2
des Endgeräts: Typ 13 NG_TON in der Tafel symtab_ng3 (UL und UL-SF0: Symbol 14 = 0xD0C = T1, Symbol 30 = 0xD4C = T2;
alles andere wie symtab_ng2). Die Tafel rechnet das Modell selbst aus symtab_ng2 (SYMTAB3; der Generator
fpga_ng/tools/gen_symtab_ng3.py gehört dem Paket C2.5 – liegt ng/rtl/rom/symtab_ng3.hex vor, vergleicht der Selbsttest).
Rechenvorschrift der Töne ist ng/sim/ton_fest.py (quittungsmaske, ton_zellen; erst beim ersten Tonsymbol geladen).
Ohne ton_en (oder 0) und ohne tafel = "ng3" rechnet das Modell Wert für Wert wie im Stand C1 (kein Zweig dieses
Abschnitts wird betreten; geprüft gegen die Kopie des Modells C1 auf den Szenarien des Selbsttests und von ng/tb/tx_top).
(F) kennzeichnet unten eine Festlegung dieses Modells, wo die C2-Naht eine Einzelheit offen lässt (gemeldet in der
Übergabe C2.6); weicht das RTL dort ab, ist die Stelle zuerst mit der Naht zu klären.
  Schalter des Szenarios: sw_en = 1 und ton_en = 1 → Tafel symtab_ng3, am UE sind die Typ-13-Einträge Tonsymbole.
      tafel = "ng3" mit ton_en = 0 (und sw_en = 1): Tafel symtab_ng3, Typ 13 wie LEER (C2-Naht §1 Nr. 2). An der BS
      ist Typ 13 immer LEER (die DL-Tafeln von symtab_ng3 sind die von symtab_ng2). Mit sw_en = 0 bleibt symtab_ng1.
  Zeitachse der Ereignisse: Sendeposition des UE p = _pos(K, q, n) (absolut, nicht ab k_von). Ein Ereignis an der
      (ganzzahligen) Position p liegt nach dem tb_stb des Sendeabtastwerts p; es wirkt an einem Punkt X genau dann,
      wenn p < X. Punkt P des Tonsymbols (K, q) = _pos(K, q) − 68 − V (pt-Ereignis, V = ptt_lead + 1), Punkt B =
      _pos(K, q − 1) (tx_sym_start des Vorsymbols); q = 14 (T1) bzw. 30 (T2).
  Eingang UE (C2-Naht §3.1, §3.2):
      ue_ton (Szenario) = Wert des Registers UE_TON ([0] sr, [1] sr_t1, [5:4] qart 0 E / 1 B / 2 F / 3 aus, [13:8]
          srton; ue_ton_wert()) von Anfang an, oder Liste der Schreibzugriffe [(p, wert) | (K, q, wert)] – (K, q, wert)
          steht für „vor dem Punkt P des Symbols (K, q)“. teil[K]["ue_ton"] = wert: Schreibzugriff vor dem Punkt P von
          UL K/0 (also nach dem Punkt B von T2 des Vorgängers). Das PL löscht sr am Punkt B, wenn die Anforderung in
          ein Tonsymbol aufgenommen ist (ue_sr_done); ein späterer Schreibzugriff mit sr = 1 setzt sie neu.
      teil[K]["dl"] = Art je DL-Schlitz D0 … D3 von DL K (ue_dlctrl[7:0]: Liste von vier Werten 0 nichts, 1 mit der EK,
          2 Rundsendung/Anmeldeantwort, oder die 8 bit als Zahl) → Ereignis A (ue_dlctrl_stb, sf = K mod 8) an der
          Position _pos(K − 1, 36) (nach dem Punkt B von T2 in UL K − 1, vor allen Tonpunkten von UL K). Fehlt "dl",
          gibt es kein Ereignis A (gleichwertig zu „nichts zugeteilt“, weil der Punkt B von T2 die Merker löscht).
      teil[K]["q_ok"] = {q: wann} bzw. Liste von q: das Paket von D_q aus DL K hatte crc_ok (q_ok_stb mit q_ok_slot = q,
          q_ok_sf = K mod 8). wann = True: Regelfall (D0 bei _pos(K − 1, 50), D1 bei _pos(K, 2) – beide vor dem Punkt B
          von T1 –, D2 bei _pos(K, 17) vor dem Punkt B von T2, D3 bei _pos(K, 32) nach dem Punkt B von T2 von UL K);
          "t1" / "t2" / "t2n" = _pos(K, 2) / _pos(K, 17) / _pos(K, 32); eine Zahl = Position p; (k, q) oder (k, q, n) =
          _pos(…). Ohne Eintrag (oder None/False): kein q_ok_stb.
  Merker und Regel (wörtlich C2-Naht §3.2 und Tabelle §2.3; Maske = ton_fest.quittungsmaske):
      Ereignis A: z[0 … 2] ← (Art = 1), ok[0 … 2] ← 0, z3n ← (Art von D3 = 1), sfm ← sf, e23 ← (Art von D2 oder D3 ≠ 0).
      q_ok_stb: Schlitz q ≤ 2: ok[q] ← 1, wenn z[q] und q_ok_sf = sfm; Schlitz 3: ok3 ← 1, wenn z3 und q_ok_sf = sf3.
      Punkt P: UE_TON abtasten; srg = srton in 8 … 43; S, „SR nimmt teil“ und la_on (PTT) nach der Tabelle:
          T1, F:          S = {q ∈ {0, 1}: z[q]}; SR: sr ∧ srg; la_on = ¬e23 ∧ (S ≠ ∅ ∨ SR)
          T1, E/B/aus:    S = ∅; SR: sr ∧ srg ∧ sr_t1; la_on = ¬e23 ∧ SR        (e23 sperrt T1 ganz: dann S = ∅, SR = 0)
          T2, E/B:        S = {q ≤ 2: z[q]} ∪ {3: z3}; la_on = (S ≠ ∅); SR: S ≠ ∅ ∧ sr ∧ srg
          T2, F/aus:      nichts, la_on = 0
          Ohne Freigabe (K < k_start: tx_enable/ue_go fehlt) ist la_on = 0 und nichts nimmt teil (F).
          T2 mit la_on = 1 setzt ue_t2_akt (Klasse KT) bis zum Latch-Punkt mit lat_last (lt-Ereignis von Symbol 63:
          _pos(K, 63) − LATCH_LEAD·68 − V).
      Punkt B: Maske = quittungsmaske(Art, S, ok, SR nimmt teil, srton, t1) – für E/B in T1 und für „aus“ mit leerem
          S; job_ton = Töne 0 … 7, job_sr = eigener SR-Ton (Ton srton), n = Zahl der Töne; gesendet (oj_send) wird bei
          n ≥ 1. ue_sr_done genau dann, wenn SR teilnimmt (dann trägt immer ein Ton die Anforderung: srton oder
          2q* + 1). Danach: T1 bei qart = F: z[1:0] ← 0 (F, wörtlich: auch wenn e23 das Symbol gesperrt hat); T2
          (immer): z[2:0] ← 0, ok[2:0] ← 0, e23 ← 0, z3 ← z3n, sf3 ← sfm, ok3 ← 0, z3n ← 0.
          ue_ton_st: t1_q = job_ton[3:0], t1_sr = job_sr von T1; t2_q = job_ton, t2_sr = job_sr von T2 (F: t*_sr ist
          der eigene SR-Ton, nicht die Anforderung im Ton 2q* + 1).
  Senden (C2-Naht §2.4, §3.3; ton_fest S-T2, S-T3): das Tonsymbol ist ein Symbol des NG-Senders – Zellen
      ton_fest.ton_zellen(Maske) (je gesetztem Ton (A_n, A_n) auf dem FFT-Platz des Tons, sonst 0, keine Piloten),
      IFFT, Fenster W1 und G33 wie jedes NG-Symbol (der Auslauf liegt auf Abtastwert 0 der Folgeperiode). Kein
      Coder-, Mapper- oder Latch-Auftrag, kein tx_first; der Pilotzähler m bleibt stehen. Ein gesendetes Tonsymbol
      zählt für den Neustart der alten Pilot-PN wie jedes gesendete Symbol (erster gesendeter Auftrag nach einer Pause).
      PTT: maßgeblich ist la_on (Punkt P), nicht ob am Ende ein Ton entsteht.
  Ausgabe zusätzlich: toene = Liste je Tonsymbol des Bereichs dict(k, q, symbol 0 T1 / 1 T2, p_pos, b_pos, frei,
      ue_ton (ue_ton[9:0] = {srton, qart, sr_t1, sr} am Punkt P), qart, srton, e23, S [4], ok [4] (am Punkt B), sr_teil,
      la_on, maske (Bit t = Ton t), maske_feld ((44,) bool), toene [t …], job_ton, job_sr, job_srton, n, send,
      sr_done, ton_st (ue_ton_st[13:0] nach dem Punkt B), ue_ton_lesen (UE_TON, wie es die Software danach liest),
      unsicher (ein Ereignis liegt höchstens einen Abtastwert neben P oder B)); t2_akt = [(setzen, löschen)]
      Positionen des Pegels ue_t2_akt (setzen = Punkt P von T2, löschen = lt-Ereignis von Symbol 63);
      cnt_ton_tx = Summe der gesendeten Töne; perioden[…]["ton"] (der Eintrag aus toene) und ["la_on"] nur an
      Tonsymbolen.
  Nicht nachgebildet: tx_flush und zurückgezogene Aufträge an einem Tonsymbol (Abbruch mit Meldung).
  ue_ton_wert(sr, sr_t1, qart, srton) -> Registerwert;  ton_symbol(maske) -> IFFT-Ausgang;  SYMTAB3;  tafel(rolle, k,
  sw_en, ng3);  ton_ablauf(szenario, k_von, k_bis) -> Tonsymbole und ue_t2_akt ohne den Abtaststrom
  python3 rahmen_fest.py --mutanten [VON [BIS]]   Empfindlichkeit des Selbsttests C2 (Liste MUTANTEN am Dateiende);
                                                   letzte Zeile RAHMEN_FEST_MUTANTEN PASS|FAIL

================================================================================================== Stand C3 (Systemblock, Anfrage, T3, Tafel 4)
Arbeitspaket C3.4 (ng/fpga/einbau_plan_c.md §5.3; C3-Naht ng/fpga/c3_naht.md §1 Nr. 3–5, §2, §7, §15; Bericht
ng/stand/c3_teil1_berichte/c3.10-sender.md, „was C3.4 für den Vergleich wissen muss“). C3 = True kennzeichnet das
Modell mit diesem Teil. Ohne die Schalter dieses Abschnitts (c3, stufe_c3, tafel = "ng4", tontafel) wird kein Zweig
dieses Abschnitts betreten: das Modell rechnet Wert für Wert wie im Stand C2 (Selbsttest: die 28 Zeilen des Stands C2
bytegleich; alt gegen neu auf den Szenarien von ng/tb/tx_top, Bericht C3.4).
(F) kennzeichnet eine Festlegung, wo Naht und Bericht C3.10 eine Einzelheit offen lassen.
  Schalter des Szenarios:
      c3 = 1 (gleichwertig stufe_c3 ≥ 1)   Sender im RTL-Stand C3 (ng_tx_ctl, ng_tx_coder von C3.10). Mit den Tafeln
          symtab_ng1 … ng3 ist das die STUFE 1 „T3“ (c3_naht.md §8.1: T3-Worte, Tafel symtab_ng3, alte Anmeldung): der
          Sendestrom bleibt Wert für Wert der des Stands C2; anders ist nur der alte RA-Auftrag kind 5 – er steht am
          lt-Punkt des Eintrags RA_REQ (q 53) statt an S0A (q 50), seine Frist ist die eines alten Steuerkanals
          (LATCH_LEAD·68 + V − 68 Abtastwerte; Bericht C3.10 „Abweichung“). Die Steuerworte sind Ringe wie bisher
          (teil[K]["sw"] mit den Ringbytes und teil[K]["ring_l"] = 108; rechnet das Modell den Ring selbst – Eintrag
          mit n/kennung oder block –, nimmt es bei ring_l = 108 den Kode T3, sonst T2).
      tafel = "ng4"   Tafel symtab_ng4 (SYMTAB4 = fpga_ng/tools/gen_symtab_ng4.py; 25 Worte gegen symtab_ng3, Naht §2.1)
          = STUFE 2/3; schließt c3 ein. Mit sw_en = 0 sind alle Einträge mit Art ≠ 0 LEER (so maskiert ng_tx_ctl;
          Gegenprobe des Prüfstands tx_top), sonst gelten Art 1 (Steuerbereich), Art 2 (BS) und Art 3 (UE).
          symtab_ng4 hat kein altes Pilotsymbol, kein Sync-Info, kein ULCTRL und kein RA_REQ: die Aufträge kind 2 und 5
          entfallen (rahmen() stellt kind 2 nur, wenn die Tafel ein Sync-Info-Symbol hat).
      tontafel = 3 | 4   Tontafel der Tonsymbole (ton_fest.ton_zellen(…, tafel)); Vorgabe 4 mit tafel = "ng4", sonst 3
          (C3.25: Tafel 4 gilt mit symtab_ng4). Regel, Merker, Maske, PTT und SR-Bereich 8 … 43 bleiben wie im Stand C2.
  Systemblock (BS; Naht §2.2, §7): DL-SF0, Referenz q 49 (Typ 11, first, Art 2), Blocksymbole n = 0 … 8 in q 50 … 58
      (Typ 12, Art 2, last an 58). Eingang teil[K]["sb"] (nur K mod 8 = 0, nur mit commit; sonst ohne Wirkung) =
      dict(valid = 1, l = 192, ring = [Ringbytes des TXMEM, Parität K mod 2, Schlitz 2 ab Byte 448]) – valid = SW_TAB[12],
      l = SW_TAB[31:24]; statt ring auch block = 64-bit-Block oder nutz = 48 Nutzbit (dann rechnet das Modell den
      Ring T3 mit tbv_fest und l = 192).
      aktiv = en ∧ COMMIT ∧ valid: Referenz und neun Blocksymbole werden gesendet (Referenz wie NG_REF mit tx_first und
      m ← 0, Blocksymbol n mit der Pilotzeile m = n aus dem Zähler); nicht aktiv: die zehn Symbole werden nicht
      gesendet (oj_send 0), der Unterrahmen sonst normal. Auftrag kind 7 (K_BLOCK), Logzeile (7, 0, 0, 0, 2), am
      lt-Punkt der Referenz (q 49), wenn aktiv und l ≠ 0; Zellen tragen die Blocksymbole nur dann und nur, wenn der
      Coder rechtzeitig fertig ist: Sendebit j = Ring[j mod l], j < 720, Ringbit i = Bit i mod 8 von Byte i div 8;
      Zelle c des Blocksymbols n = Sendebit 80n + 2c (I), 80n + 2c + 1 (Q), QPSK wie se_zellen. Takte des Auftrags
      blk_takte(l, E) = 1 + E + R (R = Zahl der j < E mit (j mod l) mod 8 = 0; 811 bei l = 192), Frist wie ein alter
      Steuerkanal ab dem lt-Punkt der Referenz: (LATCH_LEAD·68 + V − 68)·cps. (F) Verspäteter Auftrag: Blocksymbole
      nur mit Piloten und je Blocksymbol ein Puls err_vec[2], wie beim Datenschlitz (vom Prüfstand tx_top nicht
      erreichbar und dort nicht geprüft). cnt_sb_tx = Zahl der Systemblöcke mit Zellen.
  Anfrage (UE; Naht §2.3, §7): UL-SF0, Burst = S0A, S0B, S1 (q 50 … 52, alter Sender wie bisher), Referenz q 53 (Typ 11,
      first, Art 3), Blocksymbole n = 0 … 3 in q 54 … 57 (Typ 12, Art 3, last an 57); q 58 PTT_MARK wird nicht gesendet.
      Eingang ra3 (Szenario) = {K: dict(l = 102, ring = [Ringbytes des TXMEM, Parität 0, Schlitz 3 ab Byte 448])} –
      l = Register 0x084 [6:0] (0x0001_0000 | l); statt ring auch block = 34-bit-Block, nutz = 26 Nutzbit oder
      kennung = …, anlass = … (dann Ring T3, l = 102). Der Burst wird gesendet, wenn K ≥ k_start und ra3[K] da ist
      (Entscheidung an S0A wie bisher); Auftrag kind 7, Logzeile (7, 0, 0, 0, 3), am lt-Punkt der Referenz (q 53)
      IMMER bei entschiedenem Burst, Zellen nur bei l ≠ 0 (l = 0: Takte 1, Referenz und Piloten). PTT lückenlos über
      q 50 … 57. Mit tafel = "ng4" wirkt der alte Eingang ra nicht (er gehört zum Eintrag RA_REQ, den es nicht mehr
      gibt); ein Eintrag ra[K] ohne ra3[K] bricht mit Meldung ab.
  ue_u1_akt (Naht §4.1): Pegel „das UE sendet U1“, je gesendetem UL-Schlitz 1 von seinem lt-Punkt (_pos(K, 15) −
      LATCH_LEAD·68 − V) bis zur Auswertung seines letzten Symbols (_pos(K, 27)).
  Ausgabe zusätzlich (nur mit c3, stufe_c3 oder tafel = "ng4"): u1_akt = [(setzen, löschen)] (UE); bloecke = je
      Unterrahmen 0 des Bereichs, dessen Tafel Blockeinträge hat, dict(k, art "SB" | "RA", aktiv, L, auftrag, zellen
      (Auftrag mit L ≠ 0), rechtzeitig, takte, ring, bits (E Sendebits oder None), p0 (Index der Referenz in perioden))
      – sonst die leere Liste; cnt_sb_tx (Systemblöcke mit Zellen); tontafel (mit Tonsymbolen);
      perioden[…]["blk"] = "SB" | "RA" an Referenz und Blocksymbolen. Die Felder decken sich mit modell_c3 von
      ng/tb/tx_top/run_tx_top.py (Sollmodell von C3.10), damit die Bauspur beide Wert für Wert vergleichen kann.
  Nicht nachgebildet (Abbruch mit Meldung): tx_flush im Unterrahmen 0 eines aktiven Blocks, zurückgezogener Auftrag an
      Referenz oder Blocksymbol.
  Hilfen: SYMTAB4, tafel(rolle, k, sw_en, ng3, ng4), K_BLOCK, BLK, blk_takte(L, E), blk_bits(ring, L, E),
      ring_bytes(…, kode = "T3"), sb_nutz(rahmen, zelle, bs_tx, ra_ziel, b_kode, si_stand, sr_periode, ra_offen),
      ra_nutz(kennung, anlass), block_ring("SB" | "RA", nutz = … | block = …) → (block, Ringbytes).
  python3 rahmen_fest.py --selbsttest --nur-c2       nur die 28 Prüfungen des Stands C2 (Ausgabe bytegleich zum Stand C2)
  python3 rahmen_fest.py --mutanten-c3 [VON [BIS]]   Empfindlichkeit des Selbsttests C3 (Liste MUTANTEN_C3);
                                                      letzte Zeile RAHMEN_FEST_MUTANTEN_C3 PASS|FAIL
"""
import os
import sys

sys.dont_write_bytecode = True                    # fpga/ und fpga_ng/ nur lesen: keine .pyc anlegen
import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
NG = os.path.normpath(os.path.join(HIER, ".."))
WURZEL = os.path.normpath(os.path.join(NG, ".."))
for _p in (HIER, os.path.join(WURZEL, "fpga", "model"), os.path.join(WURZEL, "fpga_ng", "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ldpc_fest as lf                            # noqa: E402
import schlitz_fest as sf                         # noqa: E402
import stufen                                     # noqa: E402
from hnap_fxp import fixed as fx                  # noqa: E402
from hnap_fxp import tx                           # noqa: E402
import gen_symtab_ng                              # noqa: E402
import gen_symtab_ng2                             # noqa: E402
import gen_symtab_ng4                             # noqa: E402  (Stand C3; lädt gen_symtab_ng3)

# ---------------------------------------------------------------------------------------------------- Konstanten
SYM = 68
SF_SYM = 64
SF_SMP = SYM * SF_SYM                             # 4352 Abtastwerte je Unterrahmen
T_LEER, T_NUR_PILOT, T_DATA, T_DLCTRL, T_S0A, T_S0B, T_S1, T_SYNCINFO, T_ULCTRL, T_RA_REQ, T_PTT = range(11)
T_NG_REF, T_NG_DATA = 11, 12
K_DLSLOT, K_DLCTRL, K_SYNCINFO, K_ULSLOT, K_ULCTRL, K_RACH = 0, 1, 2, 3, 4, 5
K_STEUER = 6                                      # Coder-Auftrag "Steuerworte" (c1_naht.md §3)
SYMTAB = gen_symtab_ng.gen_symtab_ng1()           # 256 Worte, Adresse T·64 + sym (T 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0)
SYMTAB2 = gen_symtab_ng2.gen_symtab_ng2()         # Stand C1 (sw_en = 1): DL/DL-SF0 0 … 3 = SE0, SE1, SREF, SE2 (Art 1)
ART_STEUER = 1                                    # Art-Bits [1:0] des Tafelworts: 1 = Steuerbereich
KAND_SE = ((0, 1), (1, 1), (2, 1), (0, 2), (0, 3))   # kand → (erstes SE, Zahl der SE); c1_naht.md §3, §7.3
SW_BASIS = 9728                                   # Bitspeicher der SE: 9728 + 80·SE (ng_tx_coder, c1_naht.md §3)
SW_RING = 72                                      # Ringlänge T2
T_SW = 1000                                       # Takte des Coder-Auftrags kind 6, obere Schätzung (Kopf, Stand C1)
T_NG_TON = 13                                     # Stand C2: Tonsymbol (c2_naht.md §1 Nr. 2)
QART_E, QART_B, QART_F, QART_AUS = 0, 1, 2, 3     # UE_TON.qart: einzeln (T2), gebündelt (T2), früh (T1), keine Quittung
Q_TON = (14, 30)                                  # UL-Symbol von T1, T2 (slot-Feld des Tafelworts = 0, 1)


def _symtab_ng3():
    """symtab_ng3 aus symtab_ng2 (c2_naht.md §1 Nr. 2): UL und UL-SF0 (T = 2, 3), Symbol 14 → 0xD0C (T1), 30 → 0xD4C (T2)"""
    t = list(SYMTAB2)
    for T in (2, 3):
        assert t[T * 64 + 14] == 0x000 and t[T * 64 + 30] == 0x83C, "symtab_ng2 hat an UL 14/30 nicht die Worte der Naht"
        t[T * 64 + 14] = 0xD0C
        t[T * 64 + 30] = 0xD4C
    return t


SYMTAB3 = _symtab_ng3()                           # Stand C2 (ton_en = 1): wie symtab_ng2, dazu T1 und T2 (Typ 13)

# ---- Stand C3 (Kopf, Abschnitt „Stand C3“)
C3 = True                                         # Modell mit C3-Teil (ng/tb/c3/run_c3.py fragt danach)
K_BLOCK = 7                                       # Coder-Auftrag „Block“: Systemblock und Anfrage (c3_naht.md §7)
ART_SYSTEM, ART_ZUGRIFF = 2, 3                    # Art-Bits: 2 Systemblock (DL-SF0, BS), 3 Zugriff (UL-SF0, UE)
BLK_BASIS = 10240                                 # Bitspeicher der Blockarten (ng_tx_coder, c3_naht.md §7)
SW_RING_T3 = 108                                  # Ringlänge der Steuerworte im Kode T3
# Referenz q0, n Blocksymbole, E Sendebit, TXMEM-Schlitz, Art, Blockbit K, Ringlänge im Kode T3, Art in tbv_fest
BLK = {"SB": dict(q0=49, n=9, e=720, slot=2, art=ART_SYSTEM, k=64, l=192, nutz=48),
       "RA": dict(q0=53, n=4, e=320, slot=3, art=ART_ZUGRIFF, k=34, l=102, nutz=26)}
SYMTAB4 = gen_symtab_ng4.gen_symtab_ng4()         # Stand C3 (tafel = "ng4"): symtab_ng3 mit den 25 Worten der Naht §2.1
SYMTAB4_SW0 = [0 if (w & 3) else w for w in SYMTAB4]         # dieselbe Tafel bei sw_en = 0: jeder Eintrag mit Art ≠ 0 LEER
assert [a for a in range(256) if SYMTAB4[a] != SYMTAB3[a]] == sorted(T * 64 + q for T, q in gen_symtab_ng4.aenderungen())

# Takte von ng_ldpc_enc je Stufe (Annahme bis letztes Bit), gemessen: ng/tb/ldpc_enc/ergebnis.txt:12-26
T_ENC = [4628, 4174, 3720, 3720, 5508, 5668, 6803, 6548, 6937, 8537, 9533, 9922, 9866, 11282, 11413]
W_ENC = [2, 4, 8, 8, 4, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8]         # Bits je Takt des Kodierers (dieselbe Tabelle, Spalte W)
RAND_FRIST = 300                                  # Abstand zur Frist, unter dem das Modell nicht entscheidet
T_STEUER = 600                                    # Obergrenze Coder Steuerkanal (6 Bytes, ng_tx_coder.v:63-64) + Anlauf


def feld(w):
    return dict(typ=(w >> 8) & 15, slot=(w >> 6) & 3, pilot=(w >> 5) & 1, pn=(w >> 4) & 1, first=(w >> 3) & 1,
                last=(w >> 2) & 1, art=w & 3)


def tafel(rolle, k, sw_en=0, ng3=0, ng4=0):
    """Tafel der Rolle im Unterrahmen k: symtab_ng1, mit sw_en symtab_ng2, mit sw_en und ng3 symtab_ng3 (Stand C2);
    mit ng4 symtab_ng4 (Stand C3; bei sw_en = 0 mit LEER an allen Einträgen mit Art ≠ 0)"""
    t = (0 if rolle == "bs" else 2) + (1 if k % 8 == 0 else 0)
    if ng4:
        tab = SYMTAB4 if sw_en else SYMTAB4_SW0
    else:
        tab = (SYMTAB3 if ng3 else SYMTAB2) if sw_en else SYMTAB
    return [feld(tab[t * 64 + q]) for q in range(64)]


def _ng3(sz):
    """Szenario läuft mit der Tafel symtab_ng3 (Kopf, Stand C2): sw_en und (ton_en oder tafel = "ng3")"""
    return bool(int(sz.get("sw_en", 0)) and (int(sz.get("ton_en", 0)) or sz.get("tafel") == "ng3"))


def _ng4(sz):
    """Szenario läuft mit der Tafel symtab_ng4 (Kopf, Stand C3): nur ausdrücklich mit tafel = "ng4" """
    return sz.get("tafel") == "ng4"


def _c3(sz):
    """Sender im RTL-Stand C3 (Kopf, Stand C3): c3, stufe_c3 ≥ 1 oder die Tafel symtab_ng4"""
    return bool(sz.get("c3") or int(sz.get("stufe_c3") or 0) >= 1 or _ng4(sz))


def _tontafel(sz):
    """Tontafel der Tonsymbole: sz["tontafel"], sonst 4 mit symtab_ng4 und 3 mit den älteren Tafeln (C3.25)"""
    t = int(sz.get("tontafel") or (4 if _ng4(sz) else 3))
    assert t in (3, 4), "tontafel %r gibt es nicht (3 oder 4)" % (t,)
    return t


def _ton_aktiv(sz):
    """Typ-13-Einträge sind Tonsymbole: nur am UE mit sw_en = ton_en = 1 (c2_naht.md §1 Nr. 1, §3.1)"""
    return bool(sz["rolle"] == "ue" and int(sz.get("sw_en", 0)) and int(sz.get("ton_en", 0)))


# ---------------------------------------------------------------------------------------------------- Tonsymbole (C2)
_TF = []


def _tf():
    """ng/sim/ton_fest.py, erst beim ersten Tonsymbol geladen (ohne ton_en hängt dieses Modell nicht an der Datei)"""
    if not _TF:
        import ton_fest
        _TF.append(ton_fest)
    return _TF[0]


def ue_ton_wert(sr=0, sr_t1=0, qart=0, srton=0):
    """Wert des Registers UE_TON (0x1E0, c2_naht.md §6): [0] sr, [1] sr_t1, [5:4] qart, [13:8] srton"""
    return (int(sr) & 1) | ((int(sr_t1) & 1) << 1) | ((int(qart) & 3) << 4) | ((int(srton) & 63) << 8)


def ton_symbol(maske, tontafel=3):
    """IFFT-Ausgang x[0 … 63] (s27.8) eines Tonsymbols: maske (44,) bool je Ton (ton_fest S-T2), IFFT S3;
    tontafel = 3 (Stand C2) | 4 (Stand C3 mit symtab_ng4, C3.25)"""
    if tontafel == 3:
        xr, xi = _tf().ton_zellen(np.asarray(maske, dtype=bool)[None])
    else:
        xr, xi = _tf().ton_zellen(np.asarray(maske, dtype=bool)[None], tafel=tontafel)
    r, i = sf.Sender.ifft(xr, xi)
    return r[0], i[0]


def _ton_pos(K, x):
    """Zeitangabe eines Ereignisses → Sendeposition (Kopf, Stand C2): Zahl, (k, q), (k, q, n) oder "t1" | "t2" | "t2n" """
    if isinstance(x, str):
        return {"t1": _pos(K, 2), "t2": _pos(K, 17), "t2n": _pos(K, 32)}[x]
    if isinstance(x, (tuple, list)):
        return _pos(*[int(v) for v in x])
    return int(x)


def ton_ablauf(sz, k_von, k_bis):
    """Tonsymbole des UE nach c2_naht.md §2.3, §3.2 (Kopf, Stand C2): Merker, Punkt P (PTT, „SR nimmt teil“), Punkt B
    (Maske aus den eigenen Prüfsummen). → ({(k, q): dict}, [(setzen, löschen)] von ue_t2_akt) für k_von ≤ k < k_bis.
    Gerechnet wird ab dem frühesten Unterrahmen des Szenarios, damit das Ergebnis nicht von k_von abhängt."""
    tf = _tf()
    ll = sz.get("latch_lead", 2)
    v = sz.get("ptt_lead", 68) + 1
    teil = sz.get("teil", {})
    k0 = min([k_von] + [int(k) for k in teil]) - 1
    PUNKT, EREIGNIS = 0, 1                                   # bei gleicher Position kommt der Punkt zuerst (p < X)
    ev = []
    reg = dict(sr=0, sr_t1=0, qart=0, srton=0)

    def setze(w):
        w = int(w)
        reg.update(sr=w & 1, sr_t1=(w >> 1) & 1, qart=(w >> 4) & 3, srton=(w >> 8) & 63)

    w0 = sz.get("ue_ton", 0)
    if isinstance(w0, (list, tuple)):
        for x in w0:
            p = int(x[0]) if len(x) == 2 else _pos(int(x[0]), int(x[1])) - SYM - v - 2
            ev.append((p, EREIGNIS, len(ev), "w", int(x[-1])))
    else:
        setze(w0)
    for K in range(k0, k_bis + 1):
        tr = teil.get(K)
        if tr is not None and tr.get("ue_ton") is not None:
            ev.append((_pos(K, 0) - SYM - v - 2, EREIGNIS, len(ev), "w", int(tr["ue_ton"])))
        if tr is not None and tr.get("dl") is not None:
            dl = tr["dl"]
            art = [(int(dl) >> (2 * s)) & 3 for s in range(4)] if isinstance(dl, int) else [int(a) & 3 for a in dl]
            assert len(art) == 4, "teil[%d][\"dl\"]: vier Arten D0 … D3 erwartet" % K
            if not tr.get("crc", 1) and any(art):
                raise ValueError("teil[%d]: crc = 0 mit dl ≠ 0 ist bei sw_en = 1 kein Fall des PL (ue_dlctrl[16] = 1)" % K)
            ev.append((_pos(K - 1, 36), EREIGNIS, len(ev), "a", (K % 8, art)))
        qo = (tr or {}).get("q_ok") or {}
        if not isinstance(qo, dict):
            qo = {int(s): True for s in qo}
        for s, wann in sorted(qo.items()):
            if wann is None or wann is False:
                continue
            if wann is True:
                p = (_pos(K - 1, 50), _pos(K, 2), _pos(K, 17), _pos(K, 32))[int(s)]
            else:
                p = _ton_pos(K, wann)
            ev.append((p, EREIGNIS, len(ev), "q", (K % 8, int(s))))
        if K < k_bis:
            tab = tafel("ue", K, 1, 1)
            for q, e in enumerate(tab):
                if e["typ"] == T_NG_TON and e["slot"] <= 1:
                    assert q >= 1
                    ev.append((_pos(K, q) - SYM - v, PUNKT, len(ev), "P", (K, q, e["slot"])))
                    ev.append((_pos(K, q - 1), PUNKT, len(ev), "B", (K, q, e["slot"])))
    ev.sort(key=lambda x: x[:3])
    pos_ev = [x[0] for x in ev if x[1] == EREIGNIS]
    z, ok = [0, 0, 0], [0, 0, 0]
    m = dict(z3=0, z3n=0, ok3=0, sfm=0, sf3=0, e23=0)
    st = dict(t1_q=0, t1_sr=0, t2_q=0, t2_sr=0)
    lauf = {}                                                # am Punkt P festgehalten, bis zum Punkt B
    toene, t2 = {}, []
    for p, _, _, art, d in ev:
        if art == "w":
            setze(d)
        elif art == "a":
            sfn, a = d
            z[:] = [int(a[s] == 1) for s in range(3)]
            ok[:] = [0, 0, 0]
            m.update(z3n=int(a[3] == 1), sfm=sfn, e23=int(a[2] != 0 or a[3] != 0))
        elif art == "q":
            sfn, s = d
            if s <= 2:
                if z[s] and sfn == m["sfm"]:
                    ok[s] = 1
            elif m["z3"] and sfn == m["sf3"]:
                m["ok3"] = 1
        elif art == "P":
            K, q, ts = d
            frei = K >= sz["k_start"]
            qart, srton, sr = reg["qart"], reg["srton"], reg["sr"]
            srg = 8 <= srton <= 43
            S = [0, 0, 0, 0]
            if ts == 0:
                if qart == QART_F:
                    S = [z[0], z[1], 0, 0]
                    teilnahme = bool(sr and srg)
                else:
                    teilnahme = bool(sr and srg and reg["sr_t1"])
                if m["e23"]:                                 # Regel (e): wer D2 oder D3 empfängt, sendet in T1 nichts
                    S, teilnahme = [0, 0, 0, 0], False
                la_on = bool(any(S) or teilnahme)
            else:
                teilnahme = False
                if qart in (QART_E, QART_B):
                    S = [z[0], z[1], z[2], m["z3"]]
                    teilnahme = bool(any(S) and sr and srg)
                la_on = bool(any(S))
            if not frei:                                     # ohne tx_enable/ue_go: keine PTT, nichts nimmt teil
                S, teilnahme, la_on = [0, 0, 0, 0], False, False
            lauf[(K, q)] = dict(k=K, q=q, symbol=ts, p_pos=p, b_pos=_pos(K, q - 1), frei=frei,
                                ue_ton=(srton << 4) | (qart << 2) | (reg["sr_t1"] << 1) | sr, qart=qart, srton=srton,
                                e23=m["e23"], S=list(S), sr_teil=teilnahme, la_on=la_on)
            if ts == 1 and la_on:
                t2.append((K, p, _pos(K, 63) - ll * SYM - v))
        else:                                                # Punkt B
            K, q, ts = d
            t = lauf.pop((K, q))
            okb = [ok[0], ok[1], ok[2], m["ok3"]]
            mk = np.zeros(tf.NT, dtype=bool)
            if t["la_on"]:
                gebuendelt = (ts == 1 and t["qart"] == QART_B) or (ts == 0 and t["qart"] == QART_F)
                mk = tf.quittungsmaske("B" if (gebuendelt and ts == 1) else ("F" if gebuendelt else "E"), t["S"], okb,
                                       sr=t["sr_teil"], sr_ton=t["srton"], t1=(ts == 0))
            job_ton = sum(int(mk[j]) << j for j in range(8))
            job_sr = int(mk[8:].any())
            n = int(mk.sum())
            assert n <= 5 and (not job_sr or (mk[8:].sum() == 1 and mk[t["srton"]])), (K, q, n)
            if t["sr_teil"]:
                assert job_sr or (job_ton & 0xAA), (K, q)    # die Anforderung steckt im SR-Ton oder im Ton 2q* + 1
                reg["sr"] = 0                                # ue_sr_done
            if ts == 0:
                st.update(t1_q=job_ton & 15, t1_sr=job_sr)
                if t["qart"] == QART_F:
                    z[0] = z[1] = 0
            else:
                st.update(t2_q=job_ton, t2_sr=job_sr)
                z[:] = [0, 0, 0]
                ok[:] = [0, 0, 0]
                m.update(e23=0, z3=m["z3n"], sf3=m["sfm"], ok3=0, z3n=0)
            ton_st = (st["t1_sr"] << 13) | (st["t1_q"] << 9) | (st["t2_sr"] << 8) | st["t2_q"]
            lesen = ue_ton_wert(reg["sr"], reg["sr_t1"], reg["qart"], reg["srton"]) | (st["t2_q"] << 16) | \
                (st["t2_sr"] << 24) | (st["t1_q"] << 25) | (st["t1_sr"] << 29)
            t.update(ok=okb, maske=sum(int(mk[j]) << j for j in range(tf.NT)), toene=[int(j) for j in np.nonzero(mk)[0]],
                     maske_feld=mk, job_ton=job_ton, job_sr=job_sr, job_srton=t["srton"], n=n, send=n > 0,
                     sr_done=bool(t["sr_teil"]), ton_st=ton_st, ue_ton_lesen=lesen,
                     unsicher=any(abs(x - t["p_pos"]) <= 1 or abs(x - t["b_pos"]) <= 1 for x in pos_ev))
            if k_von <= K < k_bis:
                toene[(K, q)] = t
    return toene, [(a, b) for K, a, b in t2 if k_von <= K < k_bis]


# ---------------------------------------------------------------------------------------------------- Steuerworte (C1)
def crc16_nutz(n):
    """CRC16 0x1021, Register 0, die 20 Nutzbit n[19:0] MSB zuerst (c1_naht.md §7.1, steuer.crc)"""
    reg = 0
    for t in range(19, -1, -1):
        fb = ((reg >> 15) ^ (n >> t)) & 1
        reg = ((reg << 1) & 0xFFFF) ^ (0x1021 if fb else 0)
    return reg


def steuerblock(n, kennung):
    """block[35:0] = {n[19:0], CRC16(n) ⊕ Kennung} (Format Z, c1_naht.md §7.1)"""
    n = int(n) & 0xFFFFF
    return (n << 16) | (crc16_nutz(n) ^ (int(kennung) & 0xFFFF))


def ring_bytes(block=None, n=None, kennung=None, kode="T2"):
    """fertig kodierter Ring eines Steuerworts wie die Software ihn ins TXMEM schreibt: T2 umlaufend + Ratenanpassung
    auf 72 (steuer.kodiere, steuer.anpassen), Ringbit j = Bit j mod 8 von Byte j div 8; 16 Byte, Bytes 9 … 15 = 0.
    kode = "T3" (Stand C3): Ring 108 bit nach tbv_fest (die ersten 72 bit sind der Ring T2), Bytes 14, 15 = 0"""
    import steuer as st
    if block is None:
        block = steuerblock(n, kennung)
    if kode == "T3":
        return block_ring("SW", block=block)[1]
    assert kode == "T2", kode
    e = st.anpassen(st.kodiere(st.bits_von([int(block)], 36), "T2"), SW_RING)[0]
    return [sum(int(e[8 * y + b]) << b for b in range(8)) for y in range(SW_RING // 8)] + [0] * (16 - SW_RING // 8)


def _sw_eintrag(ein, kode="T2"):
    """Eintrag von teil[K]["sw"] → (kand, 16 Ringbytes); kode: Kode, mit dem das Modell den Ring selbst rechnet (Einträge
    mit n/kennung oder block; Stand C3: "T3" bei ring_l = 108 oder mit dem Schlüssel kode des Eintrags)"""
    if isinstance(ein, dict):
        kand = int(ein["kand"])
        kode = ein.get("kode", kode)
        if "ring" in ein:
            ring = list(ein["ring"])
        elif "block" in ein:
            ring = ring_bytes(block=ein["block"], kode=kode)
        else:
            ring = ring_bytes(n=ein["n"], kennung=ein["kennung"], kode=kode)
    else:
        kand, ring = int(ein[0]), list(ein[1])
    ring = [int(b) & 255 for b in ring[:16]] + [0] * max(0, 16 - len(ring))
    return kand, ring


# ---------------------------------------------------------------------------------------------------- Blöcke (C3)
_TV = []
BLK_PLATZ = {"SW": 16, "SB": 24, "RA": 16}       # Bytes des Rings im TXMEM (c3_naht.md §2.2–§2.4, §12)


def _tv():
    """ng/sim/tbv_fest.py (Rechenvorschrift des Kodes T3), erst beim ersten Gebrauch geladen"""
    if not _TV:
        import tbv_fest
        _TV.append(tbv_fest)
    return _TV[0]


def sb_nutz(rahmen, zelle, bs_tx, ra_ziel, b_kode, si_stand=0, sr_periode=0, ra_offen=1):
    """48 Nutzbit des Systemblocks (c3_naht.md §2.2): [47:40] rahmen, [39:32] zelle (1 … 255), [31:26] bs_tx, [25:20]
    ra_ziel, [19:18] b_kode, [17:15] si_stand, [14] sr_periode, [13] ra_offen, [12:0] 0"""
    return (((int(rahmen) & 0xFF) << 40) | ((int(zelle) & 0xFF) << 32) | ((int(bs_tx) & 63) << 26) |
            ((int(ra_ziel) & 63) << 20) | ((int(b_kode) & 3) << 18) | ((int(si_stand) & 7) << 15) |
            ((int(sr_periode) & 1) << 14) | ((int(ra_offen) & 1) << 13))


def ra_nutz(kennung, anlass=0):
    """26 Nutzbit der Anfrage (c3_naht.md §2.3): [25:2] Anmeldekennung (1 … 2^24 − 1), [1:0] anlass"""
    return ((int(kennung) & 0xFFFFFF) << 2) | (int(anlass) & 3)


def block_ring(art, nutz=None, block=None, kennung=None):
    """Kode T3 (c3_naht.md §1 Nr. 5, §2.2–§2.4; Rechenvorschrift tbv_fest): art "SW" (Steuerwort: nutz 20 bit und
    kennung), "SB" (Systemblock: nutz 48 bit, CRC16), "RA" (Anfrage: nutz 26 bit, CRC8) – oder der fertige block.
    → (block als Zahl, Ringbytes wie im TXMEM: Ringbit j = Bit j mod 8 von Byte j div 8; 16 / 24 / 16 Byte, hinter
    den L = 108 / 192 / 102 Ringbit 0)"""
    tv = _tv()
    K = tv.ARTEN[art]
    if block is None:
        kn = tv.NUTZ[art]
        nb = np.array([[(int(nutz) >> (kn - 1 - t)) & 1 for t in range(kn)]], dtype=np.int64)
        bits = tv.block_bits(nb, art, [int(kennung)] if art == "SW" else None)
    else:
        bits = np.array([[(int(block) >> (K - 1 - t)) & 1 for t in range(K)]], dtype=np.int64)
    rb = [int(b) for b in tv.ring_bytes(tv.kodiere_ring(np.asarray(bits), art))[0]]
    return tv.zahl(bits[0]), rb + [0] * (BLK_PLATZ[art] - len(rb))


def blk_bits(ring, L, E):
    """Coder kind 7: Sendebits e_j = Ring[j mod L], j < E (Ringbit i = Bit i mod 8 von Byte i div 8)"""
    rb = np.array([(int(ring[i // 8]) >> (i % 8)) & 1 for i in range(L)], dtype=np.int64)
    return rb[np.arange(E) % L]


def blk_takte(L, E):
    """Takte des Coder-Auftrags kind 7 von der Annahme bis done (Kopf von ng_tx_coder.v, Bericht C3.10): 1 + E + R,
    R = Zahl der j < E mit (j mod L) mod 8 = 0 (je Ringbyte ein Lesetakt); L = 0: 1 Takt, keine Bits"""
    if L == 0:
        return 1
    return 1 + E + sum(1 for j in range(E) if (j % L) % 8 == 0)


def _blk_eingang(art, ein):
    """Eintrag teil[K]["sb"] bzw. ra3[K] → (L, Ringbytes): ring = fertige Ringbytes des TXMEM mit l (Vorgabe 192 bzw.
    102), sonst block, nutz oder – Anfrage – kennung und anlass (Ring T3 aus tbv_fest)"""
    b = BLK[art]
    L = int(ein.get("l", b["l"])) & (0xFF if art == "SB" else 0x7F)
    if "ring" in ein:
        ring = [int(x) & 255 for x in ein["ring"]]
    elif "block" in ein:
        ring = block_ring(art, block=ein["block"])[1]
    elif "nutz" in ein:
        ring = block_ring(art, nutz=ein["nutz"])[1]
    else:
        assert art == "RA" and "kennung" in ein, "Blockeintrag %s braucht ring, block oder nutz (Anfrage auch kennung)" % art
        ring = block_ring(art, nutz=ra_nutz(ein["kennung"], ein.get("anlass", 0)))[1]
    assert 8 * len(ring) >= L, "Blockeintrag %s: %d Ringbytes reichen nicht für L = %d" % (art, len(ring), L)
    return L, ring


def steuer_bits(eintraege, ring_l=SW_RING):
    """Coder kind 6: [(k, kand, 16 Ringbytes)] in Folge k → (je SE die 80 Sendebits {s: (80,)}, [(k, kand, ausgewertet)])"""
    se, liste = {}, []
    for k, kand, ring in eintraege:
        ok = 0 <= kand < len(KAND_SE) and 1 <= ring_l <= 128
        liste.append((k, kand, ok))
        if not ok:
            continue
        rb = [(ring[j // 8] >> (j % 8)) & 1 for j in range(ring_l)]
        s0, n = KAND_SE[kand]
        for j in range(80 * n):
            se.setdefault(s0 + j // 80, np.zeros(80, dtype=np.int64))[j % 80] = rb[j % ring_l]
    return se, liste


def se_zellen(bits80):
    """80 Sendebits eines SE → 40 Zellen (I, Q) s20.8 (QPSK wie schlitz_fest S1: Bit 2c → I, Bit 2c + 1 → Q)"""
    b = np.asarray(bits80, dtype=np.int64)
    return _SENDER.map[2][b[0::2]], _SENDER.map[2][b[1::2]]


def kodier_takte(stufe):
    """Takte des Coder-Auftrags eines Datenschlitzes von der Annahme bis done (ng_tx_coder.v:65-68): T + 2 und bei
    W = 8 dazu k/8 − 1 Wartetakte (TXMEM liefert ein Byte je 2 Takte)"""
    _, k, _ = stufen.groessen(stufe)
    return T_ENC[stufe] + 2 + ((k // 8 - 1) if W_ENC[stufe] == 8 else 0)


_KODE = {}


def kode(stufe):
    if stufe not in _KODE:
        _KODE[stufe] = lf.Kode(stufe)
    return _KODE[stufe]


def kodiere(stufe, rv, nutz):
    """k/8 Nutzbytes -> E Sendebits in Sendereihenfolge f (ldpc_fest.Kode.kodiere + sende_f)"""
    kd = kode(stufe)
    assert len(nutz) == kd.k // 8, (stufe, len(nutz))
    bits = lf.bytes_zu_bits(np.array(list(nutz), dtype=np.uint8)[None], kd.k)
    return kd.sende_f(kd.kodiere(bits), rv)[0].astype(np.int64)


_SENDER = sf.Sender()


def ng_zellen(stufe, bits_f):
    """E Sendebits -> 520 Zellen (I, Q) s20.8 (schlitz_fest S1)"""
    qm = stufen.STUFEN[stufe][1]
    zi, zq = _SENDER.zellen(qm, np.asarray(bits_f, dtype=np.int64)[None])
    return zi[0], zq[0]


def ng_symbol(ref, zeile=0, zi=None, zq=None):
    """IFFT-Ausgang x[0 … 63] (s27.8) eines NG-Symbols: REF oder Datensymbol mit Pilotzeile 'zeile' und 40 Zellen
    (None = keine Zelle, die Datenplätze sind 0) – Raster wie schlitz_fest.Sender.raster (S2), IFFT S3"""
    xr = np.zeros((1, sf.NFFT), dtype=np.int64)
    xi = np.zeros((1, sf.NFFT), dtype=np.int64)
    e = _SENDER.einheit
    if ref:
        xr[0, sf.BIN[sf.GERADE_I]] = sf.REF_A * e
        xi[0, sf.BIN[sf.GERADE_I]] = sf.REF_B * e
    else:
        xr[0, sf.BIN[sf.PILOT_I]] = sf.PIL[zeile] * e
        if zi is not None:
            xr[0, sf.BIN[sf.DATEN_I]] = zi
            xi[0, sf.BIN[sf.DATEN_I]] = zq
    r, i = sf.Sender.ifft(xr, xi)
    return r[0], i[0]


# ---------------------------------------------------------------------------------------------------- alte Kanäle
def alt_zellen_dlctrl(assign):
    pre = tx.dlctrl_bytes(assign[0:4], assign[4:8], assign[8:10])
    st = tx.encode_channel("dlctrl", tx.scramble(pre), pre=pre)
    g = {}
    tx.place(g, tx.slot_symbols("dlctrl", 0), tx.PILOT_DL, st["s4"], st["bps"])
    return g                                       # {(sym, k): (bps, idx)}


def alt_zellen_syncinfo(reg):
    pre = tx.syncinfo_bytes(reg & 0xFF, (reg >> 8) & 0xFF)
    st = tx.encode_channel("syncinfo", tx.scramble(pre), pre=pre)
    g = {}
    tx.place(g, [62], tx.PILOT_DL, st["s4"], st["bps"], force_pilot=True)
    return g


def alt_zellen_ulctrl(u, data):
    st = tx.encode_channel("ulctrl", list(data))
    g = {}
    tx.place(g, tx.slot_symbols("ulctrl", u), tx.PILOT_UL, st["s4"], st["bps"])
    return g


def alt_zellen_rach(ruid, rtry):
    st = tx.encode_channel("rach", tx.assoc_req_bytes(ruid, rtry))
    g = {}
    tx.place(g, [53], tx.PILOT_UL, st["s4"], st["bps"], force_pilot=True)
    return g


def _passt(v):
    return fx.fits(fx.trunc0(v, 8), 16)


# ---------------------------------------------------------------------------------------------------- Entscheidungen
def _pos(k, q, n=0):
    return (k * SF_SYM + q) * SYM + n


def _frist_ok(name, takte, frist_takte):
    if frist_takte - takte >= RAND_FRIST:
        return True
    if takte - frist_takte >= RAND_FRIST:
        return False
    raise ValueError("Frist nicht entscheidbar: %s braucht %d Takte, Frist %d" % (name, takte, frist_takte))


def _blk_plan(art, k, aktiv, auftrag, L, ring, frist):
    """Systemblock (BS) bzw. Anfrage (UE) des Unterrahmens k (Kopf, Stand C3): aktiv = Referenz und Blocksymbole werden
    gesendet, auftrag = Coder-Auftrag kind 7 wird gestellt, L = Ringlänge, frist in Takten ab dem lt-Punkt der
    Referenz. → dict für rahmen(): push, coded (rechtzeitig), zellen (Auftrag mit L ≠ 0), bits (E Sendebits), zi/zq"""
    b = BLK[art]
    takte = blk_takte(L, b["e"]) if auftrag else 0
    coded = _frist_ok("Auftrag kind 7 %s K %d" % (art, k), takte, frist) if auftrag else False
    zellen = bool(auftrag and L != 0)
    p = dict(art=art, k=k, q0=b["q0"], n=b["n"], aktiv=bool(aktiv), push=bool(auftrag), L=L, ring=list(ring), takte=takte,
             coded=coded, zellen=zellen, bits=blk_bits(ring, L, b["e"]) if zellen else None,
             job=(K_BLOCK, 0, 0, 0, b["slot"]))
    if zellen:
        p["zi"], p["zq"] = se_zellen(p["bits"])              # Zelle c des Blocksymbols n = Sendebit 80n + 2c (I), + 1 (Q)
    return p


def entscheide(sz, k):
    """Kanäle des Unterrahmens k: dict mit en/go, Schlitzen, Steuerkanälen und der Flush-Grenze"""
    bs = sz["rolle"] == "bs"
    ll = sz.get("latch_lead", 2)
    cps = sz.get("cps", 128)
    v = 0 if bs else sz.get("ptt_lead", 68) + 1
    tr = sz.get("teil", {}).get(k)
    commit = bool(tr and tr.get("commit", True))
    sw_en = int(sz.get("sw_en", 0))
    tab = tafel(sz["rolle"], k, sw_en, _ng3(sz), _ng4(sz))
    for kk, f in sz.get("flush", []):
        assert sz["rolle"] == "bs" and f <= 60, "nur BS-Flush vor dem Latch-Punkt des Folge-Unterrahmens modelliert"
    fl = [f for (kk, f) in sz.get("flush", []) if kk == k]
    f_ab = (min(fl) + 2) if fl else 64                       # Symbole ab f_ab nicht gesendet
    flush_t = [_pos(kk, f, 34) for (kk, f) in sz.get("flush", [])]
    latch_t = _pos(k, 0) - ll * SYM - v                      # lt-Ereignis von Symbol 0 (BS: Latch-Punkt)

    def vor_flush(q_lt):
        """lt-Ereignis von Symbol q liegt nicht hinter einem Flush nach dem Latch-Punkt von k (Auftrag kommt in die FIFO)"""
        t = _pos(k, q_lt) - ll * SYM - v
        return not any(latch_t <= ft < t for ft in flush_t)

    alt_frist = (ll * SYM + v - SYM) * cps
    ng_frist = (ll * SYM + v) * cps
    d = dict(k=k, tab=tab, f_ab=f_ab, slots={}, alt={})
    if bs:
        en = k >= sz["k_start"] and k not in sz.get("aus", ())
        d["en"] = en
        assign = list(tr["assign"]) if (commit and tr and "assign" in tr) else [0] * 10
        desc = dict(tr.get("desc", {})) if (commit and tr) else {}
        if any(e["typ"] == T_DLCTRL for e in tab):          # symtab_ng2 (sw_en = 1) hat kein DLCTRL mehr
            d["alt"]["dlctrl"] = dict(push=en, coded=_frist_ok("DLCTRL", T_STEUER, alt_frist) if en else False,
                                      zellen=alt_zellen_dlctrl(assign), job=(K_DLCTRL, 0, 0, k % 2, 0), q0=0)
        q_first = [q for q, e in enumerate(tab) if e["art"] == ART_STEUER and e["first"]]
        if q_first:
            # Steuerbereich (Stand C1): Einträge des gelatchten SW_TAB (ohne commit: keiner gültig)
            sw = list(tr.get("sw") or []) if (commit and tr) else []
            ring_l = int(tr.get("ring_l", SW_RING)) if tr else SW_RING
            ein = [(kk,) + _sw_eintrag(x, "T3" if ring_l == SW_RING_T3 else "T2") for kk, x in enumerate(sw[:3])
                   if x is not None]
            push = en and len(ein) > 0
            se, liste = steuer_bits(ein, ring_l)
            d["steuer"] = dict(push=push, coded=_frist_ok("Steuerworte", T_SW, alt_frist) if push else False,
                               job=(K_STEUER, 0, 0, k % 2, 0), q0=q_first[0], se=se if push else {},
                               eintraege=liste if push else [])
        if k % 8 == 0 and any(e["typ"] == T_SYNCINFO for e in tab):      # symtab_ng4 (Stand C3) hat kein Sync-Info mehr
            p = en and vor_flush(62)
            d["alt"]["syncinfo"] = dict(push=p, coded=_frist_ok("SYNCINFO", T_STEUER, alt_frist) if p else False,
                                        zellen=alt_zellen_syncinfo(sz.get("syncinfo", 0x8080)),
                                        job=(K_SYNCINFO, 0, 0, k % 2, 0), q0=62)
        if any(e["art"] == ART_SYSTEM and e["typ"] == T_NG_REF for e in tab):
            # Systemblock (Stand C3): Eintrag sb des gelatchten SW_TAB (ohne commit: sb_valid = 0); aktiv = en ∧ valid
            sb = tr.get("sb") if (commit and tr) else None
            aktiv = bool(en and sb is not None and int(sb.get("valid", 1)) & 1)
            L, ring = _blk_eingang("SB", sb) if sb is not None else (0, [])
            assert not (aktiv and fl), "tx_flush im Unterrahmen eines aktiven Systemblocks wird nicht modelliert"
            d["blk"] = _blk_plan("SB", k, aktiv, aktiv and L != 0, L, ring, alt_frist)
        for q, e in enumerate(tab):
            if e["typ"] == T_NG_REF and e["art"] == 0:
                s = e["slot"]
                val, st, rv = desc.get(s, (0, 0, 0))
                dok = bool(val) and st != 15
                push = en and dok and vor_flush(q)
                d["slots"][s] = dict(q=q, send=en, dok=dok, push=push, stufe=st, rv=rv,
                                     nutz=tr["nutz"].get(s) if push else None)
    else:
        go = k >= sz["k_start"]
        d["en"] = go
        ul = tr.get("ul", 0) if (tr and tr.get("crc", 1)) else 0
        uc = tr.get("uc", 0) if (tr and tr.get("crc", 1)) else 0
        desc = dict(tr.get("desc", {})) if (commit and tr) else {}
        ulc = tr.get("ulctrl") if (commit and tr) else None
        for q, e in enumerate(tab):
            if e["typ"] == T_NG_REF and e["art"] == 0:
                s = e["slot"]
                val, st, rv = desc.get(s, (0, 0, 0))
                dok = bool(val) and st != 15
                snd = go and bool((ul >> s) & 1) and dok
                d["slots"][s] = dict(q=q, send=snd, dok=dok, push=snd, stufe=st, rv=rv,
                                     nutz=tr["nutz"].get(s) if snd else None)
            if e["typ"] == T_ULCTRL and e["first"]:
                u = e["slot"] & 1
                snd = go and bool((uc >> u) & 1) and ulc is not None and ulc[0] and ulc[1] == u and ulc[2] == k % 2
                d["alt"]["ulctrl%d" % u] = dict(push=snd, coded=_frist_ok("ULCTRL", T_STEUER, alt_frist) if snd else False,
                                               zellen=alt_zellen_ulctrl(u, ulc[3]) if snd else {},
                                               job=(K_ULCTRL, 0, 0, k % 2, u), q0=q)
        ra = sz.get("ra", {}).get(k)
        if k % 8 == 0 and any(e["art"] == ART_ZUGRIFF and e["typ"] == T_NG_REF for e in tab):
            # Anfrage (Stand C3, symtab_ng4 mit sw_en): Burst S0A, S0B, S1, Referenz und vier Blocksymbole; Auftrag kind 7
            # am lt-Punkt der Referenz immer bei entschiedenem Burst (Zellen nur bei L ≠ 0); kein Auftrag kind 5
            r3 = sz.get("ra3", {}).get(k)
            if ra is not None and r3 is None:
                raise ValueError("K %d: mit tafel = \"ng4\" braucht der RA-Burst den Eintrag ra3[K] (Ring der Anfrage); "
                                 "ra[K] gehört zum Eintrag RA_REQ der älteren Tafeln" % k)
            snd = go and r3 is not None
            L, ring = _blk_eingang("RA", r3) if r3 is not None else (0, [])
            d["burst"] = snd
            d["blk"] = _blk_plan("RA", k, snd, snd, L, ring, alt_frist)
        elif k % 8 == 0 and _c3(sz):
            # RTL-Stand C3 mit einer Tafel ohne Art 3 (Stufe 1 mit symtab_ng1 … ng3; symtab_ng4 bei sw_en = 0): der Burst
            # wird an S0A entschieden wie bisher; der alte Auftrag kind 5 steht am lt-Punkt des Eintrags RA_REQ (q 53) mit
            # der Frist eines alten Steuerkanals – ohne den Eintrag (symtab_ng4) gibt es keinen Auftrag (Bericht C3.10)
            snd = go and (ra is not None or sz.get("ra3", {}).get(k) is not None)
            d["burst"] = snd
            q_rr = [q for q, e in enumerate(tab) if e["typ"] == T_RA_REQ]
            if q_rr:
                snd = go and ra is not None
                d["burst"] = snd
                d["alt"]["rach"] = dict(push=snd, coded=_frist_ok("RACH", T_STEUER, alt_frist) if snd else False,
                                        zellen=alt_zellen_rach(*ra) if snd else {}, job=(K_RACH, 0, 0, k % 2, 0),
                                        q0=q_rr[0])
        elif k % 8 == 0:
            snd = go and ra is not None
            d["burst"] = snd
            d["alt"]["rach"] = dict(push=snd, coded=_frist_ok("RACH", T_STEUER, alt_frist + 3 * SYM * cps) if snd else False,
                                    zellen=alt_zellen_rach(*ra) if snd else {}, job=(K_RACH, 0, 0, k % 2, 0), q0=50)
    for s, sl in d["slots"].items():
        sl["rechtzeitig"] = False
        if sl["push"]:
            sl["rechtzeitig"] = _frist_ok("Schlitz %d Stufe %d" % (s, sl["stufe"]), kodier_takte(sl["stufe"]), ng_frist)
            qm = stufen.STUFEN[sl["stufe"]][1]
            sl["bits"] = kodiere(sl["stufe"], sl["rv"], sl["nutz"])
            sl["zi"], sl["zq"] = ng_zellen(sl["stufe"], sl["bits"])
            sl["qm"] = qm
    return d


# ---------------------------------------------------------------------------------------------------- Rahmen
def rahmen(sz, k_von, k_bis):
    bs = sz["rolle"] == "bs"
    win = int(sz.get("win_en", 1))
    lp = int(sz.get("lp_en", 1))
    rueck = set(sz.get("rueckzug", []))
    otx = tx.OfdmTx()
    pn_fresh = True
    mcnt = 0
    ng_first = False
    map_n = 0                                   # Zellen-Aufträge des laufenden Schlitzes (Mapper/Leser)
    map_slot = None
    perioden = []
    auftraege = []
    fehler = {b: 0 for b in range(10)}
    schlitze = []
    steuer = []                                 # Stand C1: je Unterrahmen mit Coder-Auftrag kind 6
    ton_an = _ton_aktiv(sz)                     # Stand C2: Typ 13 ist am UE ein Tonsymbol
    ton_tab, t2_akt = ton_ablauf(sz, k_von, k_bis) if ton_an else ({}, [])
    ton_tafel = _tontafel(sz) if ton_an else 3  # Stand C3: Tontafel 4 mit symtab_ng4 (C3.25)
    bloecke = []                                # Stand C3: je Unterrahmen 0 Systemblock (BS) bzw. Anfrage (UE)
    ref_x = ng_symbol(True)
    alt_i, alt_q, alt_s = [], [], []
    ngx = []                                    # je Periode IFFT-Ausgang (r, i) oder None
    for k in range(k_von, k_bis):
        d = entscheide(sz, k)
        tab = d["tab"]
        # Coder-Aufträge in Reihenfolge der lt-Ereignisse (= Symbolfolge im Unterrahmen)
        jobs = []
        for name, a in d["alt"].items():
            if a["push"]:
                jobs.append((a["q0"], a["job"]))
        for s, sl in d["slots"].items():
            if sl["push"]:
                jobs.append((sl["q"], (K_DLSLOT if bs else K_ULSLOT, sl["stufe"], sl["rv"], k % 2, s)))
                schlitze.append(dict(k=k, slot=s, stufe=sl["stufe"], rv=sl["rv"], rechtzeitig=sl["rechtzeitig"],
                                     bits=sl["bits"]))
        stb = d.get("steuer")
        if stb is not None and stb["push"]:
            jobs.append((stb["q0"], stb["job"]))
            steuer.append(dict(k=k, eintraege=stb["eintraege"], se=stb["se"], rechtzeitig=stb["coded"]))
        blk = d.get("blk")                          # Stand C3: Systemblock (BS) bzw. Anfrage (UE) dieses Unterrahmens
        if blk is not None:
            if blk["push"]:
                jobs.append((blk["q0"], blk["job"]))
            bloecke.append(dict(k=k, art=blk["art"], aktiv=blk["aktiv"], L=blk["L"], auftrag=blk["push"],
                                zellen=blk["zellen"], rechtzeitig=blk["coded"], takte=blk["takte"], ring=blk["ring"],
                                bits=blk["bits"], p0=(k - k_von) * 64 + blk["q0"]))
        auftraege += [(k, q, j) for q, j in sorted(jobs)]
        for q in range(64):
            e = tab[q]
            typ = e["typ"]
            art1 = e["art"] == ART_STEUER and typ in (T_NG_REF, T_NG_DATA)      # SREF oder SE (Stand C1)
            artb = e["art"] in (ART_SYSTEM, ART_ZUGRIFF) and typ in (T_NG_REF, T_NG_DATA)   # Referenz, Blocksymbol (C3)
            send = False
            zellen = False
            cells = {}
            alt_typ = "zero"
            se_bits = None
            if bs:
                send = d["en"] and q < d["f_ab"]
                dis = not send
            else:
                dis = not d["en"]
            sl = d["slots"].get(e["slot"]) if (typ in (T_NG_REF, T_NG_DATA) and not art1 and not artb) else None
            qz, nz = (blk, blk["n"] if blk is not None else 0) if artb else (sl, 13)    # Quelle und Zahl der Zellsymbole
            ton = ton_tab.get((k, q)) if (ton_an and typ == T_NG_TON) else None      # Stand C2: Tonsymbol T1/T2

            def kanal(a):
                """Zellen eines alten Kanals im Symbol q (gesendet, Auftrag in der FIFO, rechtzeitig kodiert)"""
                if send and a["push"]:
                    if a["coded"]:
                        return {kk: v for (s_, kk), v in a["zellen"].items() if s_ == q}
                    fehler[2] += 1
                return {}

            if art1:
                # Steuerbereich: SREF und die Piloten der SE immer (mit en), Zellen nur für überdeckte SE
                assert bs, "Art-1-Einträge gibt es nur in den DL-Tafeln"
                if typ == T_NG_DATA and stb is not None and stb["push"]:
                    se_bits = stb["se"].get(e["slot"])
                    if send and se_bits is not None:
                        zellen = stb["coded"]
                        if not stb["coded"]:
                            fehler[2] += 1
            elif artb:
                # Systemblock bzw. Anfrage (Stand C3): Referenz und Blocksymbole nur, wenn der Block aktiv ist (BS: en ∧
                # COMMIT ∧ sb_valid; UE: Burst entschieden); Zellen nur mit Auftrag, L ≠ 0 und rechtzeitigem Coder
                send = bool(blk is not None and blk["aktiv"] and (send or not bs))
                if typ == T_NG_DATA and send and blk["zellen"]:
                    zellen = blk["coded"]
                    if not blk["coded"]:
                        fehler[2] += 1
            elif typ in (T_NG_REF, T_NG_DATA):
                if not bs:
                    send = sl is not None and sl["send"]
                if typ == T_NG_DATA and send and sl["push"]:
                    zellen = sl["rechtzeitig"]
                    if not sl["rechtzeitig"]:
                        fehler[2] += 1
            elif ton is not None:
                # Tonsymbol (Stand C2): gesendet wird bei mindestens einem Ton (oj_send); die PTT folgt la_on
                send = ton["send"]
            elif typ == T_DLCTRL:
                alt_typ = "pilot"
                cells = kanal(d["alt"]["dlctrl"])
            elif typ == T_SYNCINFO:
                alt_typ = "pilot"
                cells = kanal(d["alt"]["syncinfo"])
            elif typ == T_ULCTRL:
                a = d["alt"]["ulctrl%d" % (e["slot"] & 1)]
                alt_typ = "pilot"
                send = a["push"]
                cells = kanal(a)
            elif typ in (T_S0A, T_S0B, T_S1, T_RA_REQ):
                alt_typ = {T_S0A: "S0a", T_S0B: "S0b", T_S1: "S1", T_RA_REQ: "pilot"}[typ]
                if not bs:
                    a = d["alt"].get("rach")
                    send = bool(d.get("burst"))       # Burst an S0A entschieden (Stand C2: genau bei a["push"])
                    if typ == T_RA_REQ:
                        cells = kanal(a)
            elif typ == T_NUR_PILOT:
                alt_typ = "pilot"
                if not bs:
                    send = False
            else:                                   # LEER, PTT_MARK, frei
                alt_typ = "zero"
                if not bs:
                    send = False
            if alt_typ == "pilot":
                assert e["pilot"] == 1, (k, q)
            mj_first = (typ == T_NG_DATA) and ng_first and not art1
            per = dict(k=k, q=q, typ=typ, send=send, zellen=zellen, rueck=(k, q) in rueck, zeile=None, alt_typ=alt_typ,
                       art=e["art"], se=e["slot"] if (art1 and typ == T_NG_DATA) else None)
            if ton is not None:
                per.update(ton=ton, la_on=ton["la_on"])
            if artb:
                per["blk"] = "SB" if e["art"] == ART_SYSTEM else "RA"
            x = None
            ai = [0] * SYM
            aq = [0] * SYM
            asat = [0] * SYM
            if (k, q) in rueck:
                assert ton is None, "zurückgezogener Auftrag eines Tonsymbols wird nicht modelliert"
                assert not artb, "zurückgezogener Auftrag an Referenz oder Blocksymbol (Systemblock, Anfrage) wird nicht modelliert"
                assert not art1, "zurückgezogener Auftrag im Steuerbereich wird nicht modelliert"
                assert not (typ == T_NG_DATA and mj_first), "zurückgezogenes erstes Datensymbol wird nicht modelliert"
                assert typ != T_NG_REF, "zurückgezogenes NG_REF wird nicht modelliert"
                fehler[1] += 1
                if not send and dis:
                    pn_fresh = True
                if typ == T_NG_DATA and send and e["last"] and zellen:
                    map_slot = None
            else:
                if send:
                    if e["pn"] or pn_fresh:
                        otx.pn.reset()
                    pn_fresh = False
                    if typ in (T_NG_REF, T_NG_DATA):
                        if typ == T_NG_REF:
                            mcnt = 0
                            x = ref_x
                        elif art1:
                            # SE: Pilotzeile = slot-Feld, Zähler m unberührt (c1_naht.md §3)
                            per["zeile"] = e["slot"]
                            if zellen:
                                zi, zq = se_zellen(se_bits)
                                x = ng_symbol(False, e["slot"], zi, zq)
                            else:
                                x = ng_symbol(False, e["slot"])
                        else:
                            zeile = mcnt
                            mcnt = min(mcnt + 1, 12)
                            per["zeile"] = zeile
                            if zellen:
                                if mj_first:
                                    map_n = 0
                                    map_slot = qz
                                assert map_slot is qz, (k, q)
                                if map_n < nz:
                                    z = slice(40 * map_n, 40 * map_n + 40)
                                    x = ng_symbol(False, zeile, qz["zi"][z], qz["zq"][z])
                                else:
                                    x = ng_symbol(False, zeile)
                                map_n += 1
                            else:
                                x = ng_symbol(False, zeile)
                    elif ton is not None:
                        # Tonsymbol: Zellen aus ton_fest (S-T2), IFFT wie jedes NG-Symbol; m und tx_first unberührt
                        x = ton_symbol(ton["maske_feld"], ton_tafel)
                    else:
                        r = otx.symbol({"pilot": "pilot", "zero": "zero", "S0a": "S0a", "S0b": "S0b", "S1": "S1"}[alt_typ],
                                       False, cells)
                        if r["raw"] is not None:
                            ai = [a for a, _ in r["i16"]]
                            aq = [b for _, b in r["i16"]]
                            asat = [0 if (_passt(a) and _passt(b)) else 1 for a, b in r["raw"]]
                        elif alt_typ != "zero":
                            ai = [a for a, _ in r["i16"]]
                            aq = [b for _, b in r["i16"]]
                else:
                    if dis:
                        pn_fresh = True
                    if typ == T_NG_REF:
                        mcnt = 0
                    elif typ == T_NG_DATA and not art1:
                        mcnt = min(mcnt + 1, 12)
            ng_first = (typ == T_NG_REF)
            perioden.append(per)
            alt_i.append(ai)
            alt_q.append(aq)
            alt_s.append(asat)
            ngx.append(x)
    # Coder-Aufträge des Folge-Unterrahmens k_bis, deren lt-Ereignis noch vor dem Ende liegt (z. B. DLCTRL)
    d = entscheide(sz, k_bis)
    v = 0 if bs else sz.get("ptt_lead", 68) + 1
    nach = [(a["q0"], a["job"]) for a in d["alt"].values() if a["push"]]
    nach += [(sl["q"], (K_DLSLOT if bs else K_ULSLOT, sl["stufe"], sl["rv"], k_bis % 2, s))
             for s, sl in d["slots"].items() if sl["push"]]
    stb = d.get("steuer")
    if stb is not None and stb["push"]:
        nach.append((stb["q0"], stb["job"]))
    auftraege += [(k_bis, q, j) for q, j in sorted(nach) if _pos(k_bis, q) - sz.get("latch_lead", 2) * SYM - v < _pos(k_bis, 0)]
    # Symbol 0 von k_bis wird noch in der letzten Periode ausgewertet: DLCTRL (BS) nicht rechtzeitig -> ein err_vec[2];
    # ebenso SE0 (Stand C1), wenn ein Eintrag es überdeckt und der Coder nicht rechtzeitig fertig ist
    if bs and d["en"] and "dlctrl" in d["alt"] and d["alt"]["dlctrl"]["push"] and not d["alt"]["dlctrl"]["coded"]:
        fehler[2] += 1
    if bs and d["en"] and stb is not None and stb["push"] and not stb["coded"] and 0 in stb["se"]:
        fehler[2] += 1
    # ---- NG-Sender: Fenster W1 und Wandlung (schlitz_fest S4), je Periode 68 Werte
    P = len(ngx)
    xr = np.zeros((P, 64), dtype=np.int64)
    xi = np.zeros((P, 64), dtype=np.int64)
    da = np.zeros(P, dtype=bool)
    for p, x in enumerate(ngx):
        if x is not None:
            xr[p], xi[p] = x
            da[p] = True
    idx = (np.arange(SYM) + 60) % 64
    gi = sf.fx_trunc0(xr[:, idx], 8)
    gq = sf.fx_trunc0(xi[:, idx], 8)
    if win:
        vor_r = np.concatenate([[0], xr[:-1, 0]])
        vor_i = np.concatenate([[0], xi[:-1, 0]])
        gi[:, 0] = sf.fx_trunc0(xr[:, 60] + vor_r, 9)
        gq[:, 0] = sf.fx_trunc0(xi[:, 60] + vor_i, 9)
    gsat = ((gi != sf.sat(gi, 16)) | (gq != sf.sat(gq, 16))).astype(np.int64)
    gi, gq = sf.sat(gi, 16), sf.sat(gq, 16)
    # nicht gespielte NG-Perioden: alles 0 außer dem Auslauf am Abtastwert 0 (schon in gi[:, 0], weil x_p = 0)
    tag = np.zeros((P, SYM), dtype=np.int64)
    for p, per in enumerate(perioden):
        if per["typ"] == T_NG_REF and da[p]:
            tag[p, 0] = 1
    ai = np.array(alt_i, dtype=np.int64)
    aq = np.array(alt_q, dtype=np.int64)
    asat = np.array(alt_s, dtype=np.int64)
    si = ai + gi
    sq = aq + gq
    ov = (si != sf.sat(si, 16)) | (sq != sf.sat(sq, 16))
    vi = sf.sat(si, 16).reshape(-1)
    vq = sf.sat(sq, 16).reshape(-1)
    vs = (asat | gsat | ov.astype(np.int64)).reshape(-1)
    tag = tag.reshape(-1)
    # ---- G33 (ng_txlp): y[n], Ausgang beim tb_stb n = y[n - 1]
    if lp:
        h = sf.g33()
        N = len(vi)
        ys = []
        ysat = None
        for v in (vi, vq):
            acc = np.zeros(N, dtype=np.int64)
            for kk in range(sf.N_G33):
                acc[kk:] += h[kk] * v[:N - kk]
            y = sf.rshr(acc, sf.F_G33)
            s_ = (y != sf.sat(y, 16))
            ysat = s_ if ysat is None else (ysat | s_)
            ys.append(sf.sat(y, 16))
        oi = np.concatenate([[0], ys[0][:-1]])
        oq = np.concatenate([[0], ys[1][:-1]])
        osat = np.concatenate([[0], ysat[:-1].astype(np.int64)])
        ofirst = np.concatenate([[0], tag[:-1]])
    else:
        oi, oq, osat, ofirst = vi.copy(), vq.copy(), vs.copy(), tag.copy()
    # ---- PTT (UE, hnap_ptt mit COMPAT.ptt_gap = 0): S(P) = an(P) | (an(P-1) & an(P+1)); an = gesendetes Sendesymbol
    ptt = np.zeros(len(vi), dtype=np.int64)
    if not bs:
        # la_on entsteht an der PTT-Vorschau (vor dem Symbol-Auftrag): ein später zurückgezogener Auftrag zählt mit
        # Stand C2: an einem Tonsymbol gilt la_on vom Punkt P (c2_naht.md §2.3, Spalte PTT), auch ohne Ton
        an = np.array([(1 if p["la_on"] else 0) if p.get("ton") is not None else
                       (1 if (p["send"] and ((p["typ"] != 0 and p["typ"] <= 9) or p["typ"] in (11, 12))) else 0)
                       for p in perioden], dtype=np.int64)
        an_v = np.concatenate([[0], an[:-1]])
        an_n = np.concatenate([an[1:], [0]])
        S = an | (an_v & an_n)
        lead, tail = sz.get("ptt_lead", 68), sz.get("ptt_tail", 0)
        for p in np.nonzero(S)[0]:
            a = max(0, p * SYM - lead)
            b = min(len(ptt), p * SYM + SYM - 1 + tail + 1)
            ptt[a:b] = 1
    aus = dict(vor_i=vi, vor_q=vq, vor_sat=vs, tag=tag, aus_i=oi, aus_q=oq, aus_sat=osat, aus_first=ofirst, ptt=ptt,
               perioden=perioden, auftraege=auftraege, fehler=fehler, schlitze=schlitze, steuer=steuer,
               alt_i=ai.reshape(-1), alt_q=aq.reshape(-1), ng_i=gi.reshape(-1), ng_q=gq.reshape(-1))
    if ton_an:                                  # Stand C2 (Kopf): Tonsymbole, Pegel ue_t2_akt, Zähler
        tl = [ton_tab[x] for x in sorted(ton_tab)]
        aus.update(toene=tl, t2_akt=t2_akt, cnt_ton_tx=sum(t["n"] for t in tl))
    if _c3(sz):                                 # Stand C3 (Kopf): Blöcke, cnt_sb_tx, Pegel ue_u1_akt
        if not bs:
            # ue_u1_akt: vom lt-Punkt der Referenz von U1 bis zur Auswertung seines letzten Symbols (c3_naht.md §4.1)
            ll, v_ue = sz.get("latch_lead", 2), sz.get("ptt_lead", 68) + 1
            q1 = [q for q, e in enumerate(tafel("ue", 1, 1, 1)) if e["typ"] == T_NG_REF and e["art"] == 0 and e["slot"] == 1][0]
            aus["u1_akt"] = [(_pos(s["k"], q1) - ll * SYM - v_ue, _pos(s["k"], q1 + 12)) for s in schlitze if s["slot"] == 1]
        aus["bloecke"] = bloecke
        aus["cnt_sb_tx"] = sum(1 for b in bloecke if b["art"] == "SB" and b["aktiv"] and b["zellen"] and b["rechtzeitig"])
        if ton_an:
            aus["tontafel"] = ton_tafel
    return aus


# ---------------------------------------------------------------------------------------------------- Beispiele
def muster(stufe, z):
    """Nutzbytes wie die Software im Prüfmusterbetrieb (fpga_ng/sw/pl_common.c:256-267): Zähler, Folge, CRC16"""
    n = stufen.groessen(stufe)[1] // 8
    d = [(z >> 24) & 255, (z >> 16) & 255, (z >> 8) & 255, z & 255] + [(z + i) & 255 for i in range(4, n - 2)]
    c = tx.crc_liquid(d, 16)
    return d + [c >> 8, c & 255]


def zufall(stufe, rng):
    n = stufen.groessen(stufe)[1] // 8
    return [int(v) for v in rng.integers(0, 256, n)]


# ---------------------------------------------------------------------------------------------------- Selbstprüfung
def selbsttest():
    fehler = []

    def melde(ok, text):
        print("%-4s %s" % ("OK" if ok else "FAIL", text), flush=True)
        if not ok:
            fehler.append(text)

    rng = np.random.default_rng(7)
    # 1. Einzelschlitz im Rahmen = schlitz_fest (vor G33), alte Symbole = tx.py
    for stufe in (0, 7, 14):
        nutz = zufall(stufe, rng)
        sz = dict(rolle="bs", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, syncinfo=0x8080,
                  teil={1: dict(commit=True, assign=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10], desc={1: (1, stufe, 0)},
                                nutz={1: nutz})})
        r = rahmen(sz, 0, 3)
        qm = stufen.STUFEN[stufe][1]
        bits = kodiere(stufe, 0, nutz)
        soll = _SENDER.sende(qm, bits[None], tiefpass=False)
        b = _pos(1, 19) - _pos(0, 0)                 # Slot 1: NG_REF bei Symbol 19
        gleich = (np.array_equal(r["vor_i"][b:b + 952], soll["vor_i"][0, :952]) and
                  np.array_equal(r["vor_q"][b:b + 952], soll["vor_q"][0, :952]))
        melde(gleich, "Stufe %2d: Schlitz im Rahmen = schlitz_fest.Sender.fenster (952 Werte, vor G33)" % stufe)
        # Auslauf auf Abtastwert 0 des Folgesymbols (NUR_PILOT 33): alt + trunc0(x13[0], 9)
        a = r["alt_i"][b + 952] + soll["vor_i"][0, 952]
        melde(r["vor_i"][b + 952] == max(-32768, min(32767, a)) and r["ng_i"][b + 952] == soll["vor_i"][0, 952],
              "Stufe %2d: Auslauf %d liegt auf Abtastwert 0 des NUR_PILOT (alt %d)" % (stufe, soll["vor_i"][0, 952],
                                                                                     r["alt_i"][b + 952]))
        # REF beginnt mit dem halben ersten Wert
        h = sf.fx_trunc0(ng_symbol(True)[0][60], 9)
        melde(r["vor_i"][b] == h and r["alt_i"][b - 1] != 0, "Stufe %2d: NG_REF nach altem Symbol mit halbem erstem Wert" % stufe)
    # 2. alte Symbole bitgleich zu tx.py: ohne NG-Inhalt, win_en = lp_en = 0, Strom = tx.OfdmTx über alle Symbole
    sz = dict(rolle="bs", win_en=0, lp_en=0, latch_lead=2, cps=128, k_start=0, syncinfo=0x1234,
              teil={0: dict(commit=True, assign=[3] * 10, desc={}, nutz={}), 1: dict(commit=True, assign=[5] * 10, desc={}, nutz={})})
    r = rahmen(sz, 0, 2)
    otx = tx.OfdmTx()
    ref = []
    alt = []
    for k in range(2):
        g = alt_zellen_dlctrl([3] * 10 if k == 0 else [5] * 10)
        gs = alt_zellen_syncinfo(0x1234)
        for q, e in enumerate(tafel("bs", k)):
            if e["typ"] in (T_DLCTRL, T_NUR_PILOT, T_SYNCINFO):
                c = {kk: v for (s_, kk), v in list(g.items()) + list(gs.items()) if s_ == q and e["typ"] != T_NUR_PILOT}
                m = otx.symbol("pilot", bool(e["pn"]) or (k == 0 and q == 0), c)
            elif e["typ"] in (T_S0A, T_S0B, T_S1):
                m = otx.symbol({T_S0A: "S0a", T_S0B: "S0b", T_S1: "S1"}[e["typ"]], bool(e["pn"]), {})
            else:
                m = otx.symbol("zero", False, {})
            ref += m["i16"]
            alt += [e["typ"] not in (T_NG_REF, T_NG_DATA)] * SYM
    alt = np.array(alt)
    ri = np.array([a for a, _ in ref])
    rq = np.array([b for _, b in ref])
    gleich = np.array_equal(r["aus_i"][alt], ri[alt]) and np.array_equal(r["aus_q"][alt], rq[alt])
    melde(gleich, "win_en = lp_en = 0: alle %d Werte alter Symbole = tx.OfdmTx (2 Unterrahmen)" % int(alt.sum()))
    # 3. G33 im Rahmen = schlitz_fest.Sender.tiefpass über denselben Strom
    sz = dict(rolle="bs", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=0, syncinfo=0x8080,
              teil={0: dict(commit=True, assign=[0] * 10, desc={0: (1, 14, 0), 2: (1, 3, 1)},
                            nutz={0: zufall(14, rng), 2: zufall(3, rng)})})
    r = rahmen(sz, 0, 1)
    ti, tq = sf.Sender.tiefpass(r["vor_i"][None], r["vor_q"][None])
    gleich = np.array_equal(r["aus_i"][1:], ti[0, :len(r["aus_i"]) - 1]) and np.array_equal(r["aus_q"][1:], tq[0, :len(r["aus_q"]) - 1])
    melde(gleich, "G33 im Rahmen = schlitz_fest.Sender.tiefpass, Ausgang um einen Abtastwert verzögert")
    # 4. Symboltafel gleich der RTL-Datei
    pfad = os.path.join(NG, "rtl", "rom", "symtab_ng1.hex")
    w = [int(l, 16) for l in open(pfad) if l.strip() and not l.startswith("//")]
    melde(w == SYMTAB, "symtab_ng1 (gen_symtab_ng) = ng/rtl/rom/symtab_ng1.hex")
    selbsttest_c1(melde, rng)
    selbsttest_c2(melde, rng)
    if "--nur-c2" not in sys.argv:                 # --nur-c2: genau die 28 Prüfungen des Stands C2
        selbsttest_c3(melde, np.random.default_rng(31))
    print("RAHMEN_FEST %s fehler=%d" % ("PASS" if not fehler else "FAIL", len(fehler)))
    return 0 if not fehler else 1


def selbsttest_c1(melde, rng):
    """Stand C1 (sw_en = 1): Tafel, Ringe, Steuerbereich Symbol für Symbol gegen eine unabhängige Rechnung"""
    import steuer as st
    # 5. Tafel symtab_ng2
    pfad = os.path.join(NG, "rtl", "rom", "symtab_ng2.hex")
    w = [int(z.split("//")[0], 16) for z in open(pfad) if z.split("//")[0].strip()]
    abw = [a for a in range(256) if SYMTAB2[a] != SYMTAB[a]]
    melde(w == SYMTAB2 and abw == [0, 1, 2, 3, 64, 65, 66, 67] and [SYMTAB2[a] for a in (0, 1, 2, 3)] == [0xC09, 0xC41,
                                                                                                         0xB01, 0xC85],
          "symtab_ng2 (gen_symtab_ng2) = ng/rtl/rom/symtab_ng2.hex; gegen symtab_ng1 nur DL/DL-SF0 0–3 = C09 C41 B01 C85")
    # 6. Ringe: Prüfvektoren der Naht (c1_naht.md §7.2) und Ring[sw_perm[c]] = Kodebit c
    ok = (rf_hex(ring_bytes(n=0x8A153, kennung=0x1234)[:9]) == "a9 52 de f8 37 1b ee cc 1c" and
          steuerblock(0x8A153, 0x1234) == 0x8A153FF4C and steuerblock(0x48C24, 0xFFFE) == 0x48C24192D and
          rf_hex(ring_bytes(n=0x48C24, kennung=0xFFFE)[:9]) == "ad 09 f4 75 0c 00 29 b7 6c" and
          ring_bytes(n=0x48C24, kennung=0xFFFE)[9:] == [0] * 7)
    for _ in range(20):
        n, k = int(rng.integers(0, 1 << 20)), int(rng.integers(0, 1 << 16))
        b = st.steuerwort(st.bits_von([n], 20), np.array([k]))
        ok &= int(st.zahl_von(b)[0]) == steuerblock(n, k)
        ok &= ring_bytes(n=n, kennung=k) == ring_bytes(block=steuerblock(n, k))
    melde(ok, "Ringe: Prüfvektoren der Naht §7.2, block = steuer.steuerwort (20 Zufallsworte), Bytes 9–15 = 0")
    # 7. Steuerbereich im Strom: Coder-Auftrag, SREF, SE mit/ohne Zellen, Überdeckung, Bits = Ring[j mod 72]
    eks = [0x2A5C, 0xFFFF, 0x713E]
    ns = [int(v) for v in rng.integers(0, 1 << 20, 6)]
    teil = {1: dict(commit=True, assign=[1] * 10, desc={0: (1, 0, 0)}, nutz={0: zufall(0, rng)},
                    sw=[dict(kand=3, n=ns[0], kennung=eks[0]), dict(kand=2, n=ns[1], kennung=eks[1]), None]),
            2: dict(commit=True, desc={}, nutz={}, sw=[None, dict(kand=1, n=ns[2], kennung=eks[2]), None]),
            3: dict(commit=True, desc={}, nutz={}, sw=[dict(kand=4, n=ns[3], kennung=eks[0]), (7, [0] * 16),
                                                       dict(kand=1, ring=ring_bytes(n=ns[4], kennung=eks[1]))]),
            4: dict(commit=False, desc={}, nutz={}, sw=[dict(kand=0, n=ns[5], kennung=eks[0]), None, None]),
            5: dict(commit=True, desc={}, nutz={}, sw=[None, None, None])}
    sz = dict(rolle="bs", sw_en=1, win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, syncinfo=0x8080, teil=teil)
    r = rahmen(sz, 0, 6)
    soll_job = {(1, 0, (K_STEUER, 0, 0, 1, 0)), (2, 0, (K_STEUER, 0, 0, 0, 0)), (3, 0, (K_STEUER, 0, 0, 1, 0))}
    jobs6 = {a for a in r["auftraege"] if a[2][0] == K_STEUER}
    melde(jobs6 == soll_job and not any(a[2][0] == K_DLCTRL for a in r["auftraege"]) and r["auftraege"][:2] == [
        (1, 0, (K_STEUER, 0, 0, 1, 0)), (1, 4, (K_DLSLOT, 0, 0, 1, 0))] and all(not v for v in r["fehler"].values()),
          "Coder-Auftrag kind 6 je Unterrahmen mit gültigem Eintrag am lt-Punkt von DL 0 (vor dem Schlitz), kein DLCTRL, "
          "ohne commit (K 4) und ohne Eintrag (K 5) keiner, keine Fehlerpulse")

    def soll_se(s, bits80):
        """IFFT-Ausgang eines SE unabhängig gerechnet: Piloten PIL[s], Zellen QPSK aus den Bits (Bit 0 = +)"""
        xr = np.zeros(sf.NFFT, dtype=np.int64)
        xi = np.zeros(sf.NFFT, dtype=np.int64)
        e = _SENDER.einheit
        xr[sf.BIN[sf.PILOT_I]] = sf.PIL[s] * e
        if bits80 is not None:
            a = _SENDER.map[2]
            xr[sf.BIN[sf.DATEN_I]] = a[np.asarray(bits80[0::2], dtype=np.int64)]
            xi[sf.BIN[sf.DATEN_I]] = a[np.asarray(bits80[1::2], dtype=np.int64)]
        x = sf.Sender.ifft(xr[None], xi[None])
        idx = (np.arange(1, SYM) + 60) % 64
        return sf.sat(sf.fx_trunc0(x[0][0][idx], 8), 16), sf.sat(sf.fx_trunc0(x[1][0][idx], 8), 16)

    def bits(n, k, E):
        return st.anpassen(st.kodiere(st.bits_von([steuerblock(n, k)], 36), "T2"), E)[0].astype(np.int64)
    erw = {1: {0: bits(ns[0], eks[0], 160)[:80], 1: bits(ns[0], eks[0], 160)[80:], 2: bits(ns[1], eks[1], 80)},
           2: {0: None, 1: bits(ns[2], eks[2], 80), 2: None},
           3: {0: bits(ns[3], eks[0], 240)[:80], 1: bits(ns[4], eks[1], 80), 2: bits(ns[3], eks[0], 240)[160:]},
           4: {0: None, 1: None, 2: None}, 5: {0: None, 1: None, 2: None}}
    ok, n_se = True, 0
    for K, se in erw.items():
        for q, s in ((0, 0), (1, 1), (3, 2)):
            p = _pos(K, q)
            si, sq = soll_se(s, se[s])
            ok &= np.array_equal(r["ng_i"][p + 1:p + SYM], si) and np.array_equal(r["ng_q"][p + 1:p + SYM], sq)
            per = r["perioden"][(K - 0) * 64 + q]
            ok &= per["art"] == 1 and per["se"] == s and per["zeile"] == s and per["send"] and per["zellen"] == (se[s] is not None)
            ok &= per["alt_typ"] == "zero" and not r["alt_i"][p:p + SYM].any()
            n_se += 1
        p2, p4 = _pos(K, 2), _pos(K, 4)          # SREF = NG_REF des Schlitzes 0 (Werte 1 … 67), tx_first bei 0
        ok &= np.array_equal(r["ng_i"][p2 + 1:p2 + SYM], r["ng_i"][p4 + 1:p4 + SYM]) and r["tag"][p2] == 1
    ok &= [x["k"] for x in r["steuer"]] == [1, 2, 3] and r["steuer"][2]["eintraege"] == [(0, 4, True), (1, 7, False),
                                                                                          (2, 1, True)]
    melde(ok, "Steuerbereich Symbol für Symbol (%d SE, Werte 1 … 67 = unabhängige Rechnung): Piloten PIL[slot] immer, "
          "Zellen = QPSK aus Ring[j mod 72] (AL1/AL2/AL3), Überdeckung: größeres k gilt, kand 7 übergangen; SREF = NG-"
          "Referenz mit tx_first" % n_se)
    # alte Pilotsymbole 18/33/48 bleiben, DL 0/1/3 tragen keine alten Piloten mehr
    alt_ok = all(r["perioden"][64 * K + q]["alt_typ"] == "pilot" for K in range(1, 6) for q in (18, 33, 48))
    alt_ok &= all(r["perioden"][64 * K + q]["alt_typ"] == "zero" for K in range(1, 6) for q in (0, 1, 2, 3))
    melde(alt_ok, "symtab_ng2 im Sender: DL 18/33/48 alte Pilotsymbole, DL 0–3 ohne alten Anteil")
    # 8. sw_en = 0: Einträge "sw" ohne Wirkung (Strom und Aufträge wie ohne sie)
    t0 = {K: {k: v for k, v in tr.items() if k != "sw"} for K, tr in teil.items()}
    a = rahmen(dict(sz, sw_en=0), 0, 4)
    b = rahmen(dict(sz, sw_en=0, teil=t0), 0, 4)
    melde(np.array_equal(a["aus_i"], b["aus_i"]) and np.array_equal(a["aus_q"], b["aus_q"]) and
          a["auftraege"] == b["auftraege"] and not a["steuer"] and any(x[2][0] == K_DLCTRL for x in a["auftraege"]),
          "sw_en = 0: Tafel symtab_ng1, Einträge sw ohne Wirkung, DLCTRL wie bisher")
    # 9. Frist: LATCH_LEAD 1 -> Coder nie rechtzeitig, SE ohne Zellen, ein Fehlerpuls je überdecktem SE-Symbol
    r1 = rahmen(dict(sz, latch_lead=1), 0, 4)
    se_l = [p for p in r1["perioden"] if p["se"] is not None and p["k"] in (1, 2, 3)]
    melde(not any(p["zellen"] for p in se_l) and r1["fehler"][2] == 7 and not r1["steuer"][0]["rechtzeitig"],
          "LATCH_LEAD 1: Steuerworte nicht rechtzeitig, SE nur mit Piloten, err_vec[2] = %d (7 SE-Symbole mit "
          "Eintrag; der Datenschlitz bleibt rechtzeitig)" % r1["fehler"][2])


def selbsttest_c2(melde, rng):
    """Stand C2 (ton_en = 1): Tafel symtab_ng3, Regel der Töne Zeile für Zeile (c2_naht.md §2.3, §3.2, Rechenbeispiele
    §11 Nr. 4–6), Tonsymbol im Strom gegen ton_fest und gegen eine unabhängige FFT, PTT und ue_t2_akt"""
    tf = _tf()
    # 10. Tafel symtab_ng3
    abw = [a for a in range(256) if SYMTAB3[a] != SYMTAB2[a]]
    f1, f2 = feld(SYMTAB3[2 * 64 + 14]), feld(SYMTAB3[3 * 64 + 30])
    ok = abw == [142, 158, 206, 222] and [SYMTAB3[a] for a in abw] == [0xD0C, 0xD4C, 0xD0C, 0xD4C]
    ok &= [f1[x] for x in ("typ", "slot", "pilot", "pn", "first", "last", "art")] == [13, 0, 0, 0, 1, 1, 0]
    ok &= [f2[x] for x in ("typ", "slot", "pilot", "pn", "first", "last", "art")] == [13, 1, 0, 0, 1, 1, 0]
    ok &= SYMTAB3[2 * 64 + 32] == 0x87C and tafel("bs", 9, 1, 1) == tafel("bs", 9, 1) and tafel("ue", 9, 0, 1) == tafel("ue", 9)
    pfad = os.path.join(NG, "rtl", "rom", "symtab_ng3.hex")
    if os.path.exists(pfad):
        w = [int(z.split("//")[0], 16) for z in open(pfad) if z.split("//")[0].strip()]
        ok &= w == SYMTAB3
        txt = "= ng/rtl/rom/symtab_ng3.hex"
    else:
        txt = "(ng/rtl/rom/symtab_ng3.hex aus Paket C2.5 liegt nicht vor, kein Dateivergleich)"
    melde(ok, "symtab_ng3 %s; gegen symtab_ng2 nur UL/UL-SF0 14 = D0C (T1) und 30 = D4C (T2), UL 32 bleibt 87C, "
          "DL-Tafeln gleich" % txt)

    def ue(teil, ue_ton=0, k_bis=None, **kw):
        sz = dict(rolle="ue", sw_en=1, ton_en=1, win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=2, ptt_lead=68,
                  ptt_tail=34, teil=teil, ue_ton=ue_ton)
        sz.update(kw)
        return rahmen(sz, 2, k_bis or (max(teil) + 2)), sz

    def ton(r, K, q):
        return [t for t in r["toene"] if (t["k"], t["q"]) == (K, q)][0]

    def kurz(r, K, q):
        t = ton(r, K, q)
        return (int(t["la_on"]), t["toene"], int(t["sr_done"]))

    def bins(r, K, q):
        """FFT-Plätze mit Energie im Fenster des Symbols (unabhängige Rechnung auf dem Strom vor G33) → {Platz: Betrag}"""
        p = _pos(K, q) - _pos(2, 0)
        X = np.fft.fft(r["vor_i"][p + 4:p + 68] + 1j * r["vor_q"][p + 4:p + 68])
        return {int(b): float(abs(X[b])) for b in np.nonzero(np.abs(X) > 2000.0)[0]}

    T1, T2 = Q_TON
    # 11. Rechenbeispiel §11 Nr. 4: Art E, SR-Ton 22, sr = 1 (UE_TON = 0x1603)
    r, _ = ue({3: dict(dl=[0, 0, 0, 1], q_ok=[3]), 4: dict(dl=[1, 1, 1, 0], q_ok=[0, 2], ue_ton=0x1603)})
    t = ton(r, 4, T2)
    b = bins(r, 4, T2)
    ok = ue_ton_wert(1, 1, QART_E, 22) == 0x1603 and t["S"] == [1, 1, 1, 1] and t["ok"] == [1, 0, 1, 1]
    ok &= (t["job_ton"], t["job_sr"], t["job_srton"], t["n"], t["toene"]) == (0x51, 1, 22, 4, [0, 4, 6, 22])
    ok &= sorted(b) == [1, 13, 42, 50] and all(abs(v / (64 * 8196 / 2.0) - 1) < 1e-3 for v in b.values())
    ok &= int(tf.TON_AMP[4]) == 741817 and t["sr_done"] and (t["ue_ton_lesen"] >> 16) & 0xFF == 0x51
    ok &= (t["ue_ton_lesen"] >> 24) & 1 == 1 and t["ue_ton_lesen"] & 0x3F33 == 0x1602 and t["ton_st"] == 0x151
    ok &= kurz(r, 4, T1) == (0, [], 0) and ton(r, 4, T1)["e23"] == 1 and kurz(r, 3, T2) == (0, [], 0)
    ok &= r["cnt_ton_tx"] == 4 and kurz(r, 5, T2) == (0, [], 0) and ton(r, 5, T2)["ue_ton_lesen"] == 0x1602
    melde(ok, "Töne Art E (Naht §11 Nr. 4): D0–D2 von DL K und D3 von DL K−1 zugeteilt, richtig D0, D2, D3, SR → T2 mit "
          "Ton 0, 4, 6, 22 (job_ton 0x51, job_sr, n = 4) auf den FFT-Plätzen %s mit Betrag 64·8196/√4, ue_sr_done, "
          "UE_TON liest [23:16] = 0x51, [24] = 1, [0] = 0; T1 desselben Unterrahmens gesperrt (D2 zugeteilt)" % sorted(b))
    # 12. Rechenbeispiel §11 Nr. 5: Art B (UE_TON = 0x1613)
    r, _ = ue({4: dict(dl=[1, 1, 1, 0], q_ok=[0, 1, 2], ue_ton=0x1613), 5: dict(dl=[1, 1, 1, 0], q_ok=[0, 2], ue_ton=0x1613),
               6: dict(dl=[1, 1, 1, 0], q_ok=[0, 2], ue_ton=0x1612)})
    b4, b5, b6 = bins(r, 4, T2), bins(r, 5, T2), bins(r, 6, T2)
    ok = kurz(r, 4, T2) == (1, [1], 1) and ton(r, 4, T2)["job_ton"] == 0x02 and ton(r, 4, T2)["job_sr"] == 0
    ok &= list(b4) == [55] and abs(b4[55] / (64 * 8196.0) - 1) < 1e-3 and int(tf.TON_AMP[1]) == 1483635
    ok &= kurz(r, 5, T2) == (1, [22], 1) and ton(r, 5, T2)["job_ton"] == 0 and ton(r, 5, T2)["job_sr"] == 1 and list(b5) == [1]
    ok &= kurz(r, 6, T2) == (1, [], 0) and not b6 and not ton(r, 6, T2)["send"]
    p6 = _pos(6, T2) - _pos(2, 0)
    ok &= bool(r["ptt"][p6 - 68:p6 + 68 + 34].all()) and not r["ptt"][p6 - 69] and not r["ptt"][p6 + 68 + 34]
    ok &= not r["vor_i"][p6:p6 + 68].any() and not r["vor_q"][p6:p6 + 68].any()
    ll_v = 2 * SYM + 69
    ok &= r["t2_akt"] == [(_pos(K, T2) - SYM - 69, _pos(K, 63) - ll_v) for K in (4, 5, 6)]
    ok &= all(kurz(r, K, T1) == (0, [], 0) for K in (4, 5, 6))
    melde(ok, "Töne Art B (Naht §11 Nr. 5): alle richtig mit SR → ein Ton 1 (FFT-Platz 55, A_1 = 1 483 635, job_ton 0x02, "
          "job_sr 0, ue_sr_done); D1 falsch mit SR → nur Ton 22; D1 falsch ohne SR → kein Ton, PTT trotzdem (Vorlauf 68, "
          "Nachlauf 34) und ue_t2_akt (Klasse KT) von Punkt P bis zum Latch-Punkt von Symbol 63")
    # 13. Rechenbeispiel §11 Nr. 6 und die Zeile T1/F: nur D0, D1; D2 oder D3 (auch Rundsendung) sperrt T1; T2 nie
    f0, f1 = ue_ton_wert(0, 0, QART_F, 22), ue_ton_wert(1, 0, QART_F, 22)
    r, _ = ue({4: dict(dl=[0, 1, 0, 0], q_ok=[1]), 5: dict(dl=[0, 1, 1, 0], q_ok=[1, 2]), 6: dict(dl=[1, 1, 0, 2], q_ok=[0, 1]),
               7: dict(dl=[1, 1, 0, 0], q_ok=[0, 1], ue_ton=f1), 8: dict(dl=[1, 1, 0, 0], q_ok=[0], ue_ton=f1),
               9: dict(dl=[1, 1, 0, 0], q_ok=[0]), 10: dict(dl=[0, 0, 0, 0], ue_ton=f1),
               11: dict(dl=[1, 0, 0, 0], q_ok={0: "t2"})}, ue_ton=f0)
    ok = kurz(r, 4, T1) == (1, [2], 0) and list(bins(r, 4, T1)) == [5]
    ok &= kurz(r, 5, T1) == (0, [], 0) and kurz(r, 6, T1) == (0, [], 0)
    ok &= kurz(r, 7, T1) == (1, [1], 1) and kurz(r, 8, T1) == (1, [22], 1) and kurz(r, 9, T1) == (1, [], 0)
    ok &= kurz(r, 10, T1) == (1, [22], 1) and kurz(r, 11, T1) == (1, [], 0)
    ok &= all(kurz(r, K, T2) == (0, [], 0) for K in range(4, 12)) and not r["t2_akt"]
    melde(ok, "Töne Art F (Naht §11 Nr. 6): nur D1 zugeteilt und richtig → T1 mit Ton 2 (FFT-Platz 5); D2 zugeteilt oder "
          "D3 als Rundsendung → T1 leer; alle richtig mit SR → Ton 2q* + 1; teils richtig mit SR → nur SR-Ton; ohne SR → "
          "kein Ton, aber PTT; ohne Zuteilung mit SR → SR-Ton; Prüfsumme nach Punkt B zählt nicht; in T2 nie (kein KT)")
    # 14. übrige Zeilen: SR in T1 bei E/B/aus nur mit sr_t1, srton nur 8 … 43, „aus“ quittiert nie, SR bleibt stehen
    e_t1, e_o = ue_ton_wert(1, 1, QART_E, 9), ue_ton_wert(1, 0, QART_E, 9)
    r, _ = ue({4: dict(ue_ton=e_t1), 5: dict(ue_ton=e_o), 6: dict(dl=[1, 0, 0, 0], q_ok=[0]),
               7: dict(dl=[1, 0, 0, 0], q_ok=[0]),
               8: dict(dl=[1, 1, 0, 0], q_ok=[0, 1], ue_ton=ue_ton_wert(1, 1, QART_AUS, 43)),
               9: dict(dl=[1, 0, 0, 0], q_ok=[0], ue_ton=ue_ton_wert(1, 1, QART_E, 7)),
               10: dict(dl=[1, 0, 0, 0], q_ok=[0], ue_ton=ue_ton_wert(1, 1, QART_B, 44)),
               11: dict(dl=[0, 1, 0, 0], q_ok=[1], ue_ton=ue_ton_wert(1, 1, QART_B, 8))})
    ok = kurz(r, 4, T1) == (1, [9], 1) and kurz(r, 4, T2) == (0, [], 0)            # E, sr_t1: SR-Ton in T1
    ok &= kurz(r, 5, T1) == (0, [], 0) and kurz(r, 5, T2) == (0, [], 0)            # ohne sr_t1, ohne Quittung: SR wartet
    ok &= kurz(r, 6, T1) == (0, [], 0) and kurz(r, 6, T2) == (1, [0, 9], 1)        # … bis zur Quittungsgelegenheit in T2
    ok &= kurz(r, 7, T2) == (1, [0], 0)                                            # das PL hat sr gelöscht
    ok &= kurz(r, 8, T1) == (1, [43], 1) and kurz(r, 8, T2) == (0, [], 0)          # aus: SR in T1, nie eine Quittung
    ok &= kurz(r, 9, T1) == (0, [], 0) and kurz(r, 9, T2) == (1, [0], 0)           # srton 7: keine Anforderung
    ok &= kurz(r, 10, T1) == (0, [], 0) and kurz(r, 10, T2) == (1, [0], 0)         # srton 44: ebenso (B, alle richtig)
    ok &= kurz(r, 11, T1) == (1, [8], 1) and kurz(r, 11, T2) == (1, [2], 0)        # B: SR in T1, Bündel q* = 1 in T2
    ok &= ton(r, 9, T2)["ue_ton"] & 1 == 1 and ton(r, 5, T2)["ue_ton_lesen"] & 1 == 1
    melde(ok, "Töne, übrige Zeilen der Regel: SR in T1 bei E/B/aus nur mit sr_t1, sonst erst mit einer Quittungs"
          "gelegenheit in T2 (UE_TON.sr bleibt bis dahin stehen, danach vom PL gelöscht); „aus“ quittiert nie; srton "
          "außerhalb 8 … 43 sendet keine Anforderung; B mit q* = 1 → Ton 2")
    # 15. Merker: D3 rückt in den Folge-Unterrahmen, Prüfsumme vor/nach Punkt B, F → E, ohne Freigabe
    r, _ = ue({3: dict(dl=[0, 0, 0, 1], q_ok=[3]), 4: dict(dl=[0, 0, 0, 1], q_ok={3: "t2"}), 5: dict(),
               6: dict(dl=[1, 0, 1, 0], q_ok={0: (6, T2 - 1, 0), 2: _pos(6, T2 - 1) - 1}),
               7: dict(dl=[1, 1, 1, 0], q_ok=[0, 1, 2]),
               8: dict(dl=[0, 0, 0, 1]), 9: dict(dl=[0, 0, 0, 1], q_ok={3: "t2"}),
               10: dict(dl=[1, 0, 0, 0], q_ok={0: (10, 40)}), 11: dict(dl=[1, 0, 0, 0])},
              ue_ton=[(2, 0, ue_ton_wert(0, 0, QART_E, 0)), (7, 0, ue_ton_wert(0, 0, QART_F, 0)),
                      (7, T2, ue_ton_wert(0, 0, QART_E, 0))])
    # q_ok_sf: die Prüfsumme von D3 aus DL 9 vor dem Punkt B von UL 9 gilt nicht für D3 aus DL 8 (z3 steht, sf3 = 0);
    # die späte Prüfsumme von D0 aus DL 10 (nach dem Ereignis A von DL 11) gilt nicht für D0 aus DL 11
    ok9 = kurz(r, 9, T2) == (1, [], 0) and ton(r, 9, T2)["S"] == [0, 0, 0, 1] and kurz(r, 10, T2) == (1, [], 0)
    ok9 &= ton(r, 10, T2)["S"] == [1, 0, 0, 1] and kurz(r, 11, T2) == (1, [], 0) and ton(r, 11, T2)["S"] == [1, 0, 0, 0]
    ok = kurz(r, 3, T2) == (0, [], 0) and kurz(r, 4, T2) == (1, [6], 0)           # D3 von DL 3 im T2 von UL 4
    ok &= kurz(r, 5, T2) == (1, [], 0) and ton(r, 5, T2)["S"] == [0, 0, 0, 1]      # D3 von DL 4: Prüfsumme kam zu früh
    ok &= kurz(r, 6, T2) == (1, [4], 0) and ton(r, 6, T2)["ok"] == [0, 0, 1, 0]    # an B: zählt nicht; davor: zählt
    ok &= kurz(r, 7, T1) == (0, [], 0) and kurz(r, 7, T2) == (1, [4], 0) and ton(r, 7, T2)["S"] == [0, 0, 1, 0]
    ok &= ton(r, 6, T2)["unsicher"] and not ton(r, 4, T2)["unsicher"] and ok9
    r2, _ = ue({4: dict(dl=[1, 1, 1, 0], q_ok=[0, 1, 2], ue_ton=0x1601)}, k_start=5)
    ok &= kurz(r2, 4, T1) == (0, [], 0) and kurz(r2, 4, T2) == (0, [], 0) and not r2["ptt"].any() and not r2["t2_akt"]
    ok &= not r2["vor_i"].any() and ton(r2, 5, T2)["ue_ton"] & 1 == 1
    melde(ok, "Töne, Merker: D3 von DL K steht im T2 von UL K + 1 (seine Prüfsumme zählt erst nach dem Punkt B von UL K); "
          "eine Prüfsumme am Punkt B zählt nicht mehr, einen Abtastwert davor zählt sie (unsicher gemeldet); q_ok_sf muss "
          "zum Merker passen; nach T1 mit Art F sind D0/D1 gemeldet (ein Wechsel auf E vor T2 meldet nur D2); ohne "
          "Freigabe kein Ton, keine PTT")
    # 16. Tonsymbol im Strom: T2 allein = ton_fest.sende_ton (W1 und G33); T1 zwischen U0 und U1 lückenlos
    n0, n1 = zufall(0, rng), zufall(9, rng)
    teil = {4: dict(commit=True, ul=0b0011, desc={0: (1, 0, 0), 1: (1, 9, 0)}, nutz={0: n0, 1: n1}, dl=[1, 0, 1, 1],
                    q_ok=[0, 2]),
            5: dict(commit=True, ul=0, desc={}, nutz={}, ue_ton=ue_ton_wert(1, 1, QART_E, 25))}
    r, sz = ue(teil, ue_ton=ue_ton_wert(0, 1, QART_E, 25), k_bis=7)
    t = ton(r, 4, T2)
    w = tf.sende_ton(t["maske_feld"][None])
    p = _pos(4, T2) - _pos(2, 0)
    ok = t["toene"] == [0, 4] and np.array_equal(r["vor_i"][p:p + 69], w["w1_i"][0, 68:137]) and \
        np.array_equal(r["vor_q"][p:p + 69], w["w1_q"][0, 68:137])
    ok &= np.array_equal(r["aus_i"][p + 1:p + 121], w["g33_i"][0, 68:188]) and \
        np.array_equal(r["aus_q"][p + 1:p + 121], w["g33_q"][0, 68:188])
    ok &= not r["tag"][p] and r["perioden"][(4 - 2) * 64 + T2]["zeile"] is None and not r["alt_i"][p:p + 68].any()
    # T1 von UL 5 (SR-Ton 25 allein, konstante Hüllkurve) zwischen U0 und U1 von UL 4? – nein: T1 von UL 5 steht frei;
    # T1 von UL 4 liegt zwischen den gesendeten Schlitzen U0 und U1 und trägt nichts (e23): PTT überbrückt wie in C1
    p14 = _pos(4, T1) - _pos(2, 0)
    ok &= kurz(r, 4, T1) == (0, [], 0) and bool(r["ptt"][p14 - 68:p14 + 136].all())
    t5 = ton(r, 5, T1)
    p5 = _pos(5, T1) - _pos(2, 0)
    hb = np.hypot(r["vor_i"][p5 + 1:p5 + 68].astype(np.float64), r["vor_q"][p5 + 1:p5 + 68].astype(np.float64))
    ok &= t5["toene"] == [25] and t5["sr_done"] and float(np.abs(hb - 8196.0).max()) < 2.0
    melde(ok, "Tonsymbol im Strom: T2 allein = ton_fest.sende_ton (69 Werte vor G33 samt Auslauf, 120 Werte hinter G33), "
          "kein tx_first, kein alter Anteil; ein einzelner Ton hat konstante Hüllkurve 8196 (Abweichung %.2f); leeres T1 "
          "zwischen gesendetem U0 und U1: PTT durchgehend" % float(np.abs(hb - 8196.0).max()))
    # 17. T1 lückenlos zwischen U0 und U1 (Art F): Abtastwert 0 des Tonsymbols trägt den Auslauf von U0, der erste Wert
    #     des NG_REF von U1 den Auslauf des Tonsymbols; U1 selbst unverändert (Pilotzähler m unberührt)
    teil = {4: dict(commit=True, ul=0b0011, desc={0: (1, 0, 0), 1: (1, 9, 0)}, nutz={0: n0, 1: n1}, dl=[1, 1, 0, 0],
                    q_ok=[0, 1])}
    r, sz = ue(teil, ue_ton=ue_ton_wert(0, 0, QART_F, 0), k_bis=6)
    ro = rahmen(dict(sz, ton_en=0, tafel="ng3"), 2, 6)
    t = ton(r, 4, T1)
    xt = ton_symbol(t["maske_feld"])
    s0 = [s for s in r["schlitze"] if (s["k"], s["slot"]) == (4, 0)][0]
    zi, zq = ng_zellen(0, s0["bits"])
    xv = ng_symbol(False, 12, zi[480:520], zq[480:520])          # letztes Datensymbol von U0 (UL 13)
    xn = ng_symbol(True)
    p = _pos(4, T1) - _pos(2, 0)
    idx = (np.arange(1, SYM) + 60) % 64
    ok = t["toene"] == [0] and not t["e23"]
    ok &= np.array_equal(r["vor_i"][p + 1:p + SYM], sf.sat(sf.fx_trunc0(xt[0][idx], 8), 16))
    ok &= np.array_equal(r["vor_q"][p + 1:p + SYM], sf.sat(sf.fx_trunc0(xt[1][idx], 8), 16))
    ok &= r["vor_i"][p] == sf.sat(sf.fx_trunc0(xt[0][60] + xv[0][0], 9), 16) and \
        r["vor_q"][p] == sf.sat(sf.fx_trunc0(xt[1][60] + xv[1][0], 9), 16)
    ok &= r["vor_i"][p + SYM] == sf.sat(sf.fx_trunc0(xn[0][60] + xt[0][0], 9), 16) and \
        r["vor_q"][p + SYM] == sf.sat(sf.fx_trunc0(xn[1][60] + xt[1][0], 9), 16)
    aussen = np.ones(len(r["vor_i"]), dtype=bool)
    aussen[p:p + SYM + 1] = False
    ok &= np.array_equal(r["vor_i"][aussen], ro["vor_i"][aussen]) and np.array_equal(r["vor_q"][aussen], ro["vor_q"][aussen])
    ok &= np.array_equal(r["ptt"], ro["ptt"]) and r["auftraege"] == ro["auftraege"] and r["fehler"] == ro["fehler"]
    ok &= "toene" not in ro and not ro["vor_i"][p + 1:p + SYM].any() and r["tag"][p + SYM] == 1 and not r["tag"][p]
    ok &= [x["zeile"] for x in r["perioden"]] == [x["zeile"] for x in ro["perioden"]]
    melde(ok, "T1 zwischen U0 und U1 (Art F, Ton 0): Werte 1 … 67 = IFFT des Tons, Abtastwert 0 mit dem Auslauf von U0, "
          "erster Wert des NG_REF von U1 mit dem Auslauf des Tons; sonst jeder Wert, PTT, Aufträge und Pilotzeilen wie "
          "mit ton_en = 0 und Tafel symtab_ng3 (dort Typ 13 = LEER)")
    # 18. ton_en = 0: Tafel symtab_ng2 wie Stand C1; BS mit ton_en = 1 sendet wie ohne
    r3 = rahmen(dict(sz, ton_en=0), 2, 6)
    ok = np.array_equal(r3["aus_i"], ro["aus_i"]) and np.array_equal(r3["aus_q"], ro["aus_q"]) and "toene" not in r3
    bs = dict(rolle="bs", sw_en=1, win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, syncinfo=0x8080,
              teil={1: dict(commit=True, desc={0: (1, 0, 0)}, nutz={0: n0}, sw=[dict(kand=4, n=0x3CA70, kennung=0x1234)])})
    a, b = rahmen(bs, 0, 3), rahmen(dict(bs, ton_en=1), 0, 3)
    ok &= np.array_equal(a["aus_i"], b["aus_i"]) and np.array_equal(a["aus_q"], b["aus_q"]) and "toene" not in b
    ok &= steuerblock(0x3CA70, 0x1234) == 0x3CA70CC6C and rf_hex(ring_bytes(n=0x3CA70, kennung=0x1234)[:9]) == \
        "85 4a 38 55 a5 90 7f c7 3e"
    ok &= steuerblock(0x3CA20, 0x1234) == 0x3CA209699 and steuerblock(0x14B24, 0x1234) == 0x14B2490D4 and \
        steuerblock(0x92509, 0x1234) == 0x92509E49F
    ok &= rf_hex(ring_bytes(n=0x92509, kennung=0x1234)[:9]) == "57 79 aa 0c e2 f3 11 97 ef"
    melde(ok, "ton_en = 0 am UE (Tafel symtab_ng2) = Tafel symtab_ng3 ohne Töne; BS mit ton_en = 1 sendet wie ohne "
          "(Typ 13 nur in den UL-Tafeln); Steuerworte V1–V4 der C2-Naht §11 Nr. 1 (block, Ringe V1 und V4)")


def selbsttest_c3(melde, rng):
    """Stand C3: Tafel symtab_ng4, Prüfvektoren der C3-Naht §15, Systemblock (BS) und Anfrage (UE) im Strom gegen eine
    unabhängige Rechnung (tbv_fest, schlitz_fest.Sender), Aufträge kind 7, Festlegungen (nicht aktiv, L = 0, COMMIT,
    Frist), Stufe 1 (T3 mit symtab_ng3 und altem RA-Burst), Tonsymbole mit Tafel 4"""
    tv = _tv()
    tf = _tf()

    def hx(s):
        return [int(x, 16) for x in s.split()]

    def bits_tv(art, nutz, E, kennung=None):
        """Sendebits unabhängig vom Modell: tbv_fest (Blockbits, Kodierer, Ratenanpassung, Wiederholung)"""
        kn = tv.NUTZ[art]
        nb = np.array([[(int(nutz) >> (kn - 1 - j)) & 1 for j in range(kn)]], dtype=np.int64)
        return tv.sendebits(tv.kodiere_ring(tv.block_bits(nb, art, None if kennung is None else [kennung]), art), E)[0].astype(np.int64)

    def bits_roh(ring, L, E):
        return np.array([(ring[(j % L) // 8] >> ((j % L) % 8)) & 1 for j in range(E)], dtype=np.int64)

    def soll_block(art, bits):
        """NG-Spur von Referenz und Blocksymbolen unabhängig vom Modell: Raster wie Referenz und die ersten N Datensymbole
        eines Schlitzes (S2: Pilotzeile n, Zelle c = Bits 80n + 2c, 80n + 2c + 1), IFFT und Fenster W1 von
        schlitz_fest.Sender (S3, S4) → 68·(N + 1) + 1 Werte je Komponente (der letzte ist der Auslauf); bits None: nur Piloten"""
        N = BLK[art]["n"]
        Xr = np.zeros((1, N + 1, sf.NFFT), dtype=np.int64)
        Xi = np.zeros((1, N + 1, sf.NFFT), dtype=np.int64)
        e = _SENDER.einheit
        Xr[:, 0, sf.BIN[sf.GERADE_I]] = sf.REF_A * e
        Xi[:, 0, sf.BIN[sf.GERADE_I]] = sf.REF_B * e
        Xr[:, 1:, sf.BIN[sf.PILOT_I]] = (sf.PIL[:N] * e)[None]
        if bits is not None:
            b = np.asarray(bits, dtype=np.int64).reshape(N, 40, 2)
            Xr[:, 1:, sf.BIN[sf.DATEN_I]] = _SENDER.map[2][b[:, :, 0]][None]
            Xi[:, 1:, sf.BIN[sf.DATEN_I]] = _SENDER.map[2][b[:, :, 1]][None]
        xr, xi = sf.Sender.ifft(Xr, Xi)
        vr, vi = sf.Sender.fenster(xr, xi)
        return vr[0], vi[0]

    def spur(r_, p, n, vr, vi):
        return np.array_equal(r_["ng_i"][p:p + n], vr[:n]) and np.array_equal(r_["ng_q"][p:p + n], vi[:n])

    # 29. Tafel symtab_ng4: die 25 Worte der Naht §2.1 (hier ausgeschrieben, unabhängig vom Generator)
    naht = {18: 0, 33: 0, 48: 0, 82: 0, 97: 0, 112: 0, 113: 0xB0A, 122: 0xC06, 126: 0, 160: 0, 224: 0, 245: 0xB0B,
            246: 0xC03, 247: 0xC03, 248: 0xC03, 249: 0xC07, 250: 0xA04}
    naht.update({a: 0xC02 for a in range(114, 122)})
    abw = {a: SYMTAB4[a] for a in range(256) if SYMTAB4[a] != SYMTAB3[a]}
    ok = abw == naht and len(abw) == 25
    pfad = os.path.join(NG, "rtl", "rom", "symtab_ng4.hex")
    if os.path.exists(pfad):
        w = [int(z.split("//")[0], 16) for z in open(pfad) if z.split("//")[0].strip()]
        ok &= w == SYMTAB4
        txt = "= ng/rtl/rom/symtab_ng4.hex"
    else:
        txt = "(ng/rtl/rom/symtab_ng4.hex liegt nicht vor, kein Dateivergleich)"
    tb, tu, tb0 = tafel("bs", 8, 1, 0, 1), tafel("ue", 8, 1, 0, 1), tafel("bs", 8, 0, 0, 1)
    fe = ("typ", "art", "first", "last", "slot")
    ok &= [[tb[q][x] for x in fe] for q in (49, 50, 57, 58)] == [[11, 2, 1, 0, 0], [12, 2, 0, 0, 0], [12, 2, 0, 0, 0], [12, 2, 0, 1, 0]]
    ok &= [[tu[q][x] for x in fe] for q in (53, 54, 57, 58)] == [[11, 3, 1, 0, 0], [12, 3, 0, 0, 0], [12, 3, 0, 1, 0],
                                                                [T_PTT, 0, 0, 1, 0]]
    ok &= all(e["art"] == 0 for e in tb0) and all(tb0[q]["typ"] == T_LEER for q in list(range(4)) + list(range(49, 59)))
    ok &= tafel("bs", 9, 1, 0, 1)[49] == tafel("bs", 9, 1, 1)[49] and tafel("bs", 8, 1, 1) == tafel("bs", 8, 1, 1, 0)
    ok &= not any(e["typ"] in (T_NUR_PILOT, T_DLCTRL, T_SYNCINFO, T_ULCTRL, T_RA_REQ)
                  for k_ in (8, 9) for r_ in ("bs", "ue") for e in tafel(r_, k_, 1, 0, 1))
    melde(ok, "symtab_ng4 %s; gegen symtab_ng3 genau die 25 Worte der C3-Naht §2.1 (DL/DL-SF0 18, 33, 48 und DL-SF0 62 "
          "LEER, DL-SF0 49 B0A, 50–57 C02, 58 C06, UL/UL-SF0 32 LEER, UL-SF0 53 B0B, 54–56 C03, 57 C07, 58 A04); kein "
          "altes Pilotsymbol, DLCTRL, Sync-Info, ULCTRL, RA_REQ mehr; bei sw_en = 0 alle Einträge mit Art ≠ 0 LEER" % txt)
    # 30. Prüfvektoren der C3-Naht §15 Nr. 1–3 (Blöcke und Ringe T3), Takte des Auftrags kind 7 (§7, Y7)
    v_sw = [(0x8A153, 0x1234, 0x8A153FF4C, "a9 52 de f8 37 1b ee cc 1c 61 7a 89 69 03"),
            (0x48C24, 0xFFFE, 0x48C24192D, "ad 09 f4 75 0c 00 29 b7 6c c7 a3 1d 8b 09"),
            (0x3CA70, 0x1234, 0x3CA70CC6C, "85 4a 38 55 a5 90 7f c7 3e b7 1d 65 c9 0b")]
    v_sb = [((0x5A, 1, 10, 22, 1, 0, 0, 1), 0x5A0129642000, 0x5A0129642000D9B3,
             "dc 42 5b 5e 69 56 59 c4 84 c7 8c 19 3d 1a 12 cd 97 48 c1 9d ef db c6 82"),
            ((0xFF, 0xA5, 63, 0, 3, 7, 1, 0), 0xFFA5FC0FC000, 0xFFA5FC0FC000B796,
             "81 44 51 db de 5a 91 99 4c 9e df 0f 99 41 41 43 08 84 d6 c7 1c d9 44 d3")]
    v_ra = [(0xABCDEF, 0, 0x2AF37BC, 0x2AF37BCCD, "3e 6d ae 72 e6 34 d1 72 1e 0c 39 ed 3b"),
            (0x000001, 1, 0x0000005, 0x00000055A, "21 88 12 03 80 22 0c 0c 8d 02 18 21 05")]
    ok = True
    for n, kn, blk, ring in v_sw:
        ok &= block_ring("SW", nutz=n, kennung=kn) == (blk, hx(ring) + [0, 0]) and steuerblock(n, kn) == blk
        ok &= ring_bytes(n=n, kennung=kn, kode="T3") == hx(ring) + [0, 0] == ring_bytes(block=blk, kode="T3")
        ok &= ring_bytes(block=blk, kode="T3")[:9] == ring_bytes(block=blk)[:9]
    for f, n, blk, ring in v_sb:
        ok &= sb_nutz(*f) == n and block_ring("SB", nutz=n) == (blk, hx(ring)) and block_ring("SB", block=blk)[1] == hx(ring)
    for kn, anl, n, blk, ring in v_ra:
        ok &= ra_nutz(kn, anl) == n and block_ring("RA", nutz=n) == (blk, hx(ring) + [0, 0, 0])
    tk = (blk_takte(192, 720), blk_takte(102, 320), blk_takte(1, 720), blk_takte(0, 720), blk_takte(108, 240))
    ok &= tk == (811, 362, 1441, 1, 272)
    melde(ok, "Prüfvektoren der C3-Naht §15: drei Steuerworte (Ring T3 14 Byte, die ersten 9 = Ring T2), zwei Systemblöcke "
          "(Nutzbit, CRC16, Ring 24 Byte), zwei Anfragen (Nutzbit, CRC8, Ring 13 Byte); Takte kind 7 = 1 + E + R: %s" % (tk,))
    # 31. Systemblock der BS im Strom
    n1, n2 = sb_nutz(0x5A, 1, 10, 22, 1, 0, 0, 1), sb_nutz(0xFF, 0xA5, 63, 0, 3, 7, 1, 0)
    roh = [int(x) for x in rng.integers(0, 256, 24)]
    d0, d2 = zufall(0, rng), zufall(14, rng)
    teil = {8: dict(commit=True, desc={0: (1, 0, 0), 2: (1, 14, 0)}, nutz={0: d0, 2: d2}, ring_l=SW_RING_T3,
                    sw=[dict(kand=4, n=0x3CA70, kennung=0x1234)], sb=dict(valid=1, nutz=n1)),
            9: dict(commit=True, desc={}, nutz={}, sb=dict(valid=1, nutz=n2)),
            16: dict(commit=True, desc={}, nutz={}, sb=dict(valid=1, l=191, ring=roh)),
            24: dict(commit=True, desc={}, nutz={}, sb=dict(valid=1, l=0, ring=roh)),
            32: dict(commit=True, desc={}, nutz={}, sb=dict(valid=0, block=0xFFA5FC0FC000B796)),
            40: dict(commit=False, desc={}, nutz={}, sb=dict(valid=1, nutz=n2))}
    sz = dict(rolle="bs", sw_en=1, tafel="ng4", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, teil=teil)
    r = rahmen(sz, 0, 41)
    j7 = [a for a in r["auftraege"] if a[2][0] == K_BLOCK]
    ok = j7 == [(8, 49, (K_BLOCK, 0, 0, 0, 2)), (16, 49, (K_BLOCK, 0, 0, 0, 2))]
    ok &= not any(a[2][0] in (K_SYNCINFO, K_DLCTRL) for a in r["auftraege"]) and all(not v for v in r["fehler"].values())
    ok &= [(b["k"], b["art"], b["aktiv"], b["L"], b["auftrag"], b["zellen"], b["takte"]) for b in r["bloecke"]] == [
        (0, "SB", False, 0, False, False, 0), (8, "SB", True, 192, True, True, 811),
        (16, "SB", True, 191, True, True, blk_takte(191, 720)), (24, "SB", True, 0, False, False, 0),
        (32, "SB", False, 192, False, False, 0), (40, "SB", False, 0, False, False, 0)] and r["cnt_sb_tx"] == 2
    b8, b16 = bits_tv("SB", n1, 720), bits_roh(roh, 191, 720)
    vr, vi = soll_block("SB", b8)
    ok &= spur(r, _pos(8, 49), 681, vr, vi) and np.array_equal(r["bloecke"][1]["bits"], b8)
    ok &= spur(r, _pos(16, 49), 681, *soll_block("SB", b16)) and spur(r, _pos(24, 49), 681, *soll_block("SB", None))
    for K in (32, 40):                             # ab Abtastwert 1 von DL-SF0/48 (Abtastwert 0 trägt den Auslauf von D2)
        p = _pos(K, 48) + 1
        ok &= not r["vor_i"][p:p + 11 * SYM - 1].any() and not r["vor_q"][p:p + 11 * SYM - 1].any()
        ok &= not any(x["send"] for x in r["perioden"][K * 64 + 49:K * 64 + 59]) and not r["tag"][_pos(K, 49)]
    per = r["perioden"][8 * 64 + 49:8 * 64 + 59]
    ok &= [x.get("blk") for x in per] == ["SB"] * 10 and [x["zeile"] for x in per] == [None] + list(range(9))
    ok &= [x["zellen"] for x in per] == [False] + [True] * 9 and all(x["send"] and x["art"] == 2 for x in per)
    ok &= r["tag"][_pos(8, 49)] == 1 and "blk" not in r["perioden"][9 * 64 + 49] and r["perioden"][9 * 64 + 49]["art"] == 0
    p59 = _pos(8, 59)                              # der Auslauf von Blocksymbol 8 liegt auf Abtastwert 0 von S0A
    ok &= r["ng_i"][p59] == vr[680] and r["vor_i"][p59] == max(-32768, min(32767, int(r["alt_i"][p59]) + int(vr[680])))
    alt_da = np.nonzero((r["alt_i"] != 0) | (r["alt_q"] != 0))[0]
    ok &= set((int(x) // SF_SMP % 8, int(x) % SF_SMP // SYM) for x in alt_da) == {(0, 59), (0, 60), (0, 61)}
    bw = bits_tv("SW", 0x3CA70, 240, 0x1234)
    st8 = [x for x in r["steuer"] if x["k"] == 8][0]
    ok &= all(np.array_equal(st8["se"][s_], bw[80 * s_:80 * s_ + 80]) for s_ in range(3)) and st8["rechtzeitig"]
    melde(ok, "Systemblock (BS, symtab_ng4): Auftrag kind 7 (7, 0, 0, 0, 2) am lt-Punkt von DL-SF0/49 nur bei aktivem Block "
          "mit L ≠ 0, kein Sync-Info-Auftrag; Referenz (tx_first) und 9 Blocksymbole = unabhängige Rechnung über 681 Werte "
          "(tbv_fest und schlitz_fest.Sender: Pilotzeile n, Zellen aus Ring[j mod L], L = 192 und 191), Auslauf auf S0A; "
          "L = 0: Referenz und Piloten; sb_valid = 0 und ohne COMMIT: die zehn Symbole nicht gesendet; sb außerhalb SF0 "
          "ohne Wirkung; alter Sender nur noch in DL-SF0 59–61; Steuerwort mit ring_l 108 = Ring T3; cnt_sb_tx %d" %
          r["cnt_sb_tx"])
    # 32. Systemblock: verspäteter Auftrag (F), sw_en = 0 mit symtab_ng4 (Gegenprobe des Prüfstands tx_top)
    r1 = rahmen(dict(sz, latch_lead=1, teil={8: dict(commit=True, desc={}, nutz={}, sb=dict(valid=1, nutz=n1))}), 7, 9)
    ok = r1["fehler"][2] == 9 and r1["cnt_sb_tx"] == 0 and r1["bloecke"][0]["rechtzeitig"] is False
    ok &= spur(r1, _pos(8, 49) - _pos(7, 0), 681, *soll_block("SB", None))
    ok &= [a for a in r1["auftraege"] if a[2][0] == K_BLOCK] == [(8, 49, (K_BLOCK, 0, 0, 0, 2))]
    r0 = rahmen(dict(sz, sw_en=0), 0, 17)
    ok &= r0["bloecke"] == [] and r0["cnt_sb_tx"] == 0
    ok &= not any(a[2][0] in (K_BLOCK, K_STEUER, K_SYNCINFO, K_DLCTRL) for a in r0["auftraege"])
    for K in (8, 16):
        for q0_, nq in ((0, 4), (48, 11)):
            p = _pos(K, q0_) + 1
            ok &= not r0["vor_i"][p:p + nq * SYM - 1].any() and not r0["vor_q"][p:p + nq * SYM - 1].any()
    melde(ok, "Systemblock: LATCH_LEAD 1 → Auftrag kind 7 zu spät (811 Takte gegen Frist 0): Referenz und Piloten, "
          "err_vec[2] = %d (je Blocksymbol einer), cnt_sb_tx 0; sw_en = 0 mit symtab_ng4: Art 1 und Art 2 LEER (kein "
          "Auftrag kind 6/7, DL 0–3 und DL-SF0 48–58 ohne Sendung)" % r1["fehler"][2])
    # 33. Anfrage des UE im Strom
    k1, k5, k9 = zufall(0, rng), zufall(5, rng), zufall(9, rng)
    rr = [int(x) for x in rng.integers(0, 256, 16)]
    ra3 = {8: dict(kennung=0xABCDEF, anlass=0), 16: dict(l=0, ring=rr), 24: dict(l=127, ring=rr)}
    teil = {8: dict(commit=True, ul=0b0110, desc={1: (1, 0, 0), 2: (1, 5, 0)}, nutz={1: k1, 2: k5}),
            9: dict(commit=True, ul=0b0010, desc={1: (1, 9, 0)}, nutz={1: k9})}
    szu = dict(rolle="ue", sw_en=1, tafel="ng4", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=7, ptt_lead=68,
               ptt_tail=34, teil=teil, ra3=ra3)
    r = rahmen(szu, 6, 26)
    o = _pos(6, 0)
    ok = [a for a in r["auftraege"] if a[2][0] in (K_BLOCK, K_RACH, K_ULCTRL)] == [
        (K, 53, (K_BLOCK, 0, 0, 0, 3)) for K in (8, 16, 24)]
    ok &= [(b["k"], b["art"], b["aktiv"], b["L"], b["auftrag"], b["zellen"], b["takte"]) for b in r["bloecke"]] == [
        (8, "RA", True, 102, True, True, 362), (16, "RA", True, 0, True, False, 1),
        (24, "RA", True, 127, True, True, blk_takte(127, 320))] and r["cnt_sb_tx"] == 0
    vr, vi = soll_block("RA", bits_tv("RA", ra_nutz(0xABCDEF, 0), 320))
    ok &= spur(r, _pos(8, 53) - o, 341, vr, vi) and spur(r, _pos(16, 53) - o, 341, *soll_block("RA", None))
    ok &= spur(r, _pos(24, 53) - o, 341, *soll_block("RA", bits_roh(rr, 127, 320))) and all(not v for v in r["fehler"].values())
    rb = rahmen(dict(szu, tafel="ng3", ra3={}, ra={8: (0, 0)}), 6, 10)       # alter Burst: dieselben Präambeln
    pa = _pos(8, 50) - o
    ok &= np.array_equal(r["alt_i"][pa:pa + 3 * SYM], rb["alt_i"][pa:pa + 3 * SYM]) and bool(r["alt_i"][pa:pa + 3 * SYM].any())
    ok &= np.array_equal(r["vor_q"][pa:pa + 3 * SYM], rb["vor_q"][pa:pa + 3 * SYM])
    ok &= not r["alt_i"][pa + 3 * SYM:pa + 14 * SYM].any() and not r["alt_q"][pa + 3 * SYM:pa + 14 * SYM].any()
    per = r["perioden"][2 * 64 + 49:2 * 64 + 59]
    ok &= [x["send"] for x in per] == [False] + [True] * 8 + [False] and per[9]["typ"] == T_PTT
    ok &= [x.get("blk") for x in per[4:9]] == ["RA"] * 5 and [x["zeile"] for x in per[4:9]] == [None, 0, 1, 2, 3]
    ok &= r["tag"][_pos(8, 53) - o] == 1 and not r["tag"][pa:pa + 3 * SYM].any()
    pp = _pos(16, 50) - o                          # K 16: nur der Burst – PTT lückenlos über q 50 … 57
    ok &= bool(r["ptt"][pp - 68:pp + 8 * SYM + 34].all()) and not r["ptt"][pp - 69] and not r["ptt"][pp + 8 * SYM + 34]
    ok &= r["u1_akt"] == [(_pos(8, 15) - 205, _pos(8, 27)), (_pos(9, 15) - 205, _pos(9, 27))]
    r2 = rahmen(dict(szu, k_start=9), 6, 10)
    ok &= not r2["vor_i"][_pos(8, 0) - o:_pos(9, 0) - o].any() and not r2["auftraege"][:1] == [(8, 53, (K_BLOCK, 0, 0, 0, 3))]
    ok &= [(b["k"], b["aktiv"], b["auftrag"]) for b in r2["bloecke"]] == [(8, False, False)]
    try:
        rahmen(dict(szu, ra={8: (1, 2)}, ra3={}), 6, 9)
        ok = False
    except ValueError:
        pass
    melde(ok, "Anfrage (UE, symtab_ng4): Burst S0A, S0B, S1 (alter Sender, wie der alte Burst) + Referenz UL-SF0/53 "
          "(tx_first) + 4 Blocksymbole = unabhängige Rechnung über 341 Werte (L = 102 und 127); Auftrag kind 7 "
          "(7, 0, 0, 0, 3) am lt-Punkt von 53 bei jedem Burst, auch mit L = 0 (dann Referenz und Piloten, Takte 1); kein "
          "Auftrag kind 5; PTT lückenlos über 50–57, PTT_MARK 58 nicht gesendet; ue_u1_akt je gesendetem U1 von lt "
          "(205 Abtastwerte vor UL 15) bis UL 27; vor k_start kein Burst; ra ohne ra3 → Abbruch")
    # 34. Stufe 1: RTL-Stand C3 mit symtab_ng3 – Strom wie Stand C2, kind 5 am lt-Punkt von RA_REQ; Steuerworte T3
    t_ue = {8: dict(commit=True, ul=0b0001, desc={0: (1, 0, 0)}, nutz={0: k1}, dl=[1, 0, 0, 0], q_ok=[0]),
            9: dict(commit=True, ul=0b0010, desc={1: (1, 9, 0)}, nutz={1: k9})}
    s2 = dict(rolle="ue", sw_en=1, ton_en=1, win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=7, ptt_lead=68,
              ptt_tail=34, teil=t_ue, ra={8: (0x21, 3)}, ue_ton=ue_ton_wert(1, 1, QART_E, 22))
    a, b, c = rahmen(s2, 6, 11), rahmen(dict(s2, c3=1), 6, 11), rahmen(dict(s2, stufe_c3=1, tafel="ng3"), 6, 11)
    fl_ = ("aus_i", "aus_q", "aus_sat", "aus_first", "vor_i", "vor_q", "ptt", "tag")
    ok = all(np.array_equal(a[f], b[f]) and np.array_equal(a[f], c[f]) for f in fl_) and bool(a["aus_i"].any())
    ja, jb = a["auftraege"], b["auftraege"]
    ok &= (8, 50, (K_RACH, 0, 0, 0, 0)) in ja and (8, 53, (K_RACH, 0, 0, 0, 0)) in jb and [x[2] for x in ja] == [x[2] for x in jb]
    ok &= [x for x in ja if x[2][0] != K_RACH] == [x for x in jb if x[2][0] != K_RACH] and jb == c["auftraege"]
    ok &= a["fehler"] == b["fehler"] and "u1_akt" not in a and "bloecke" not in a and b["bloecke"] == [] and b["tontafel"] == 3
    ok &= b["u1_akt"] == [(_pos(9, 15) - 205, _pos(9, 27))] and [x["toene"] for x in a["toene"]] == [x["toene"] for x in b["toene"]]
    ok &= any(x["toene"] for x in a["toene"])
    tb_ = {1: dict(commit=True, desc={0: (1, 0, 0)}, nutz={0: d0}, ring_l=SW_RING_T3,
                   sw=[dict(kand=3, n=0x8A153, kennung=0x1234), dict(kand=2, n=0x48C24, kennung=0xFFFE)])}
    tb2 = {1: dict(tb_[1], sw=[(3, hx(v_sw[0][3]) + [0, 0]), (2, hx(v_sw[1][3]) + [0, 0])])}
    sb_ = dict(rolle="bs", sw_en=1, tafel="ng3", c3=1, win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=1, syncinfo=0x8080,
               teil=tb_)
    x, y = rahmen(sb_, 0, 3), rahmen(dict(sb_, teil=tb2, c3=0), 0, 3)
    ok &= all(np.array_equal(x[f], y[f]) for f in fl_) and x["auftraege"] == y["auftraege"] and "bloecke" not in y
    se = x["steuer"][0]["se"]
    w0, w1 = bits_tv("SW", 0x8A153, 160, 0x1234), bits_tv("SW", 0x48C24, 80, 0xFFFE)
    ok &= np.array_equal(se[0], w0[:80]) and np.array_equal(se[1], w0[80:]) and np.array_equal(se[2], w1)
    ok &= (8, 62, (K_SYNCINFO, 0, 0, 0, 0)) in rahmen(dict(sb_, teil={}), 7, 9)["auftraege"]
    ok &= not np.array_equal(w0[72:80], w0[:8])              # Ringbit 72 … 79 sind der dritte Strom, kein Umlauf nach 72
    melde(ok, "Stufe 1 (c3 = 1 bzw. stufe_c3 = 1 mit symtab_ng3): Sendestrom, PTT und Fehlerpulse des UE mit altem RA-Burst "
          "und Tönen Wert für Wert wie Stand C2; der Auftrag kind 5 steht am lt-Punkt von RA_REQ (q 53 statt 50), "
          "Auftragsfolge gleich; BS: Steuerworte mit ring_l = 108 sind Ringe T3 (SE-Bits = tbv_fest, selbst gerechnet = "
          "fertige Ringbytes der Naht §15), Sync-Info bleibt")
    # 35. Tonsymbole mit Tafel 4 (C3.25): mit symtab_ng4 liegen die Töne auf den Trägern der Tafel 4
    tt = {3: dict(dl=[0, 0, 0, 1], q_ok=[3]), 4: dict(dl=[1, 1, 1, 0], q_ok=[0, 2], ue_ton=0x1603)}
    su = dict(rolle="ue", sw_en=1, ton_en=1, tafel="ng4", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=2, ptt_lead=68,
              ptt_tail=34, teil=tt, ue_ton=0)
    r4, r3, r43 = rahmen(su, 2, 6), rahmen(dict(su, tafel="ng3"), 2, 6), rahmen(dict(su, tontafel=3), 2, 6)

    def bins(r_, K, q):
        p = _pos(K, q) - _pos(2, 0)
        X = np.fft.fft(r_["vor_i"][p + 4:p + 68] + 1j * r_["vor_q"][p + 4:p + 68])
        return sorted(int(b_) for b_ in np.nonzero(np.abs(X) > 2000.0)[0])

    t4 = [t for t in r4["toene"] if (t["k"], t["q"]) == (4, Q_TON[1])][0]
    ok = t4["toene"] == [0, 4, 6, 22] and bins(r4, 4, Q_TON[1]) == sorted(int(tf.TAFEL4.ton_bin[t_]) for t_ in t4["toene"])
    ok &= bins(r4, 4, Q_TON[1]) == [15, 42, 49, 56] and bins(r3, 4, Q_TON[1]) == [1, 13, 42, 50] == bins(r43, 4, Q_TON[1])
    ok &= [int(tf.TAFEL4.ton_k[t_]) for t_ in (0, 4, 6, 22)] == [-15, -8, 15, -22] and r4["tontafel"] == 4 and r43["tontafel"] == 3
    kurz = [[(t["k"], t["q"], t["toene"], t["job_ton"], t["job_sr"], t["la_on"], t["sr_done"]) for t in x_["toene"]]
            for x_ in (r4, r3, r43)]
    ok &= kurz[0] == kurz[1] == kurz[2] and np.array_equal(r3["ptt"], r4["ptt"]) and r3["auftraege"] == r4["auftraege"]
    w = tf.sende_ton(t4["maske_feld"][None], tafel=4)
    p = _pos(4, Q_TON[1]) - _pos(2, 0)
    ok &= np.array_equal(r4["vor_i"][p:p + 69], w["w1_i"][0, 68:137]) and np.array_equal(r4["vor_q"][p:p + 69], w["w1_q"][0, 68:137])
    ok &= np.array_equal(r3["aus_i"], r43["aus_i"]) and np.array_equal(r3["aus_q"], r43["aus_q"])
    melde(ok, "Tonsymbole mit Tafel 4: mit symtab_ng4 liegen die Töne 0, 4, 6, 22 auf k = −15, −8, +15, −22 (FFT-Plätze %s "
          "= ton_fest.TAFEL4, Strom = ton_fest.sende_ton(…, tafel = 4)); Tonregel, Masken und PTT wie mit symtab_ng3 "
          "(dort und mit tontafel = 3 die Plätze %s der Tafel 3)" % (bins(r4, 4, Q_TON[1]), bins(r3, 4, Q_TON[1])))


def rf_hex(b):
    return " ".join("%02x" % v for v in b)


# ---------------------------------------------------------------------------------------------------- Mutanten (C2)
# Empfindlichkeit des Selbsttests C2 (Arbeitspaket C2.6; Muster: MUTANTEN in ng/tb/tx_top/run_tx_top.py): je Eintrag
# (Name, Fundstelle, Ersatz) – die Fundstelle muss im Quelltext außerhalb dieses Blocks genau einmal stehen.
# MUTANTEN-ANFANG
MUTANTEN = [
    ("e23 sperrt T1 nicht", '                if m["e23"]:                                 # Regel (e)',
     '                if False:                                    # Regel (e)'),
    ("T1 mit Art F lässt z[1:0] stehen", '                if t["qart"] == QART_F:\n                    z[0] = z[1] = 0',
     '                if False:\n                    z[0] = z[1] = 0'),
    ("ok3 nach T2 nicht gelöscht", 'm.update(e23=0, z3=m["z3n"], sf3=m["sfm"], ok3=0, z3n=0)',
     'm.update(e23=0, z3=m["z3n"], sf3=m["sfm"], z3n=0)'),
    ("sr nicht gelöscht (ue_sr_done)", '                reg["sr"] = 0                                # ue_sr_done', '                pass'),
    ("srton ohne Bereichsprüfung", "            srg = 8 <= srton <= 43", "            srg = True"),
    ("SR in T1 ohne sr_t1", 'teilnahme = bool(sr and srg and reg["sr_t1"])', "teilnahme = bool(sr and srg)"),
    ("T2 ohne PTT-Anforderung", "                la_on = bool(any(S))\n", "                la_on = bool(any(S)) and False\n"),
    ("PTT folgt oj_send statt la_on", '(1 if p["la_on"] else 0) if p.get("ton") is not None else',
     '(1 if p["send"] else 0) if p.get("ton") is not None else'),
    ("Ereignis am Punkt zählt noch", "    PUNKT, EREIGNIS = 0, 1 ", "    PUNKT, EREIGNIS = 1, 0 "),
    ("ue_t2_akt endet ein Symbol früher", 't2.append((K, p, _pos(K, 63) - ll * SYM - v))',
     't2.append((K, p, _pos(K, 62) - ll * SYM - v))'),
    ("ok[q] ohne Vergleich von q_ok_sf", '                if z[s] and sfn == m["sfm"]:', "                if z[s]:"),
    ("ok3 ohne Vergleich von q_ok_sf", '            elif m["z3"] and sfn == m["sf3"]:', '            elif m["z3"]:'),
    ("ohne Freigabe senden", "            if not frei:  ", "            if False:  "),
    ("Tafel: T2 als slot 0", "        t[T * 64 + 30] = 0xD4C", "        t[T * 64 + 30] = 0xD0C"),
    ("Art aus quittiert", "                if qart in (QART_E, QART_B):", "                if qart in (QART_E, QART_B, QART_AUS):"),
    ("Tonamplitude halbiert", "    r, i = sf.Sender.ifft(xr, xi)\n    return r[0], i[0]\n\n\ndef _ton_pos",
     "    r, i = sf.Sender.ifft(xr >> 1, xi >> 1)\n    return r[0], i[0]\n\n\ndef _ton_pos"),
]
# Empfindlichkeit des Selbsttests C3 (Arbeitspaket C3.4): python3 rahmen_fest.py --mutanten-c3 [VON [BIS]]
MUTANTEN_C3 = [
    ("Systemblock ohne sb_valid aktiv", 'aktiv = bool(en and sb is not None and int(sb.get("valid", 1)) & 1)',
     'aktiv = bool(en and sb is not None)'),
    ("Systemblock: Auftrag kind 7 auch bei L = 0", 'd["blk"] = _blk_plan("SB", k, aktiv, aktiv and L != 0, L, ring, alt_frist)',
     'd["blk"] = _blk_plan("SB", k, aktiv, aktiv, L, ring, alt_frist)'),
    ("Anfrage: Auftrag kind 7 nur bei L ≠ 0", 'd["blk"] = _blk_plan("RA", k, snd, snd, L, ring, alt_frist)',
     'd["blk"] = _blk_plan("RA", k, snd, snd and L != 0, L, ring, alt_frist)'),
    ("Sendebit ohne Umlauf des Rings", "    return rb[np.arange(E) % L]\n", "    return rb[np.minimum(np.arange(E), L - 1)]\n"),
    ("Ringbit höchstwertiges zuerst", "rb = np.array([(int(ring[i // 8]) >> (i % 8)) & 1 for i in range(L)], dtype=np.int64)",
     "rb = np.array([(int(ring[i // 8]) >> (7 - i % 8)) & 1 for i in range(L)], dtype=np.int64)"),
    ("Blocksymbole ohne Zellen", '                if typ == T_NG_DATA and send and blk["zellen"]:',
     '                if False and typ == T_NG_DATA and send and blk["zellen"]:'),
    ("Zellen der Blocksymbole Q vor I", '        p["zi"], p["zq"] = se_zellen(p["bits"])', '        p["zq"], p["zi"] = se_zellen(p["bits"])'),
    ("nicht aktiver Block sendet Referenz und Piloten", 'send = bool(blk is not None and blk["aktiv"] and (send or not bs))',
     'send = bool(blk is not None and (send or not bs))'),
    ("Sync-Info-Auftrag bleibt mit symtab_ng4", '        if k % 8 == 0 and any(e["typ"] == T_SYNCINFO for e in tab):',
     '        if k % 8 == 0:'),
    ("kind 5 im Stand C3 weiter an S0A", "                                        q0=q_rr[0])", "                                        q0=50)"),
    ("Tontafel 3 auch mit symtab_ng4", 't = int(sz.get("tontafel") or (4 if _ng4(sz) else 3))', 't = int(sz.get("tontafel") or 3)'),
    ("ue_u1_akt endet ein Symbol später", '_pos(s["k"], q1 + 12)) for s in schlitze', '_pos(s["k"], q1 + 13)) for s in schlitze'),
    ("Takte kind 7 ohne Lesetakte", "    return 1 + E + sum(1 for j in range(E) if (j % L) % 8 == 0)\n", "    return 1 + E\n"),
    ("symtab_ng4 bei sw_en = 0 nicht maskiert", "        tab = SYMTAB4 if sw_en else SYMTAB4_SW0\n", "        tab = SYMTAB4\n"),
    ("selbst gerechnete Steuerworte bleiben T2", '_sw_eintrag(x, "T3" if ring_l == SW_RING_T3 else "T2")', '_sw_eintrag(x, "T2")'),
    ("Systemblock ohne COMMIT", '            sb = tr.get("sb") if (commit and tr) else None\n', '            sb = tr.get("sb") if tr else None\n'),
    ("Anfrage vor der Freigabe", "            snd = go and r3 is not None\n", "            snd = r3 is not None\n"),
    ("cnt_sb_tx zählt jeden aktiven Block", 'if b["art"] == "SB" and b["aktiv"] and b["zellen"] and b["rechtzeitig"])',
     'if b["art"] == "SB" and b["aktiv"])'),
]
# MUTANTEN-ENDE


def mutanten(von=0, bis=None, liste=None, test="selbsttest_c2", marke="RAHMEN_FEST_MUTANTEN"):
    """python3 rahmen_fest.py --mutanten [VON [BIS]]: fährt selbsttest_c2 auf der unveränderten Fassung (muss bestehen)
    und je Mutant auf dem Quelltext mit ersetzter Fundstelle (muss fehlschlagen oder abbrechen). Rund 1 s je Mutant.
    Letzte Zeile RAHMEN_FEST_MUTANTEN PASS|FAIL; Rückgabe 0/1.
    --mutanten-c3 [VON [BIS]]: dasselbe mit der Liste MUTANTEN_C3 und selbsttest_c3 (RAHMEN_FEST_MUTANTEN_C3)."""
    liste = MUTANTEN if liste is None else liste
    import contextlib
    import io
    text = open(os.path.abspath(__file__)).read()
    a, b = text.index("# MUTANTEN-" + "ANFANG"), text.index("# MUTANTEN-" + "ENDE")
    rest = text[:a] + text[b:]

    def lauf(quelle):
        erg, puf = [], io.StringIO()
        try:
            m = {"__name__": "rahmen_fest_mutant", "__file__": os.path.abspath(__file__)}
            with contextlib.redirect_stdout(puf):
                exec(compile(quelle, "rahmen_fest (Mutant)", "exec"), m)
                m[test](lambda ok, t: erg.append((bool(ok), t)), np.random.default_rng(7 if test == "selbsttest_c2" else 31))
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
    return 0 if gut else 1


if __name__ == "__main__":
    if "--selbsttest" in sys.argv:
        sys.exit(selbsttest())
    if "--mutanten" in sys.argv:
        sys.exit(mutanten(*[int(x) for x in sys.argv[sys.argv.index("--mutanten") + 1:][:2]]))
    if "--mutanten-c3" in sys.argv:
        _a = [int(x) for x in sys.argv[sys.argv.index("--mutanten-c3") + 1:][:2]]
        sys.exit(mutanten(_a[0] if _a else 0, _a[1] if len(_a) > 1 else None, MUTANTEN_C3, "selbsttest_c3",
                          "RAHMEN_FEST_MUTANTEN_C3"))
    print(__doc__)
