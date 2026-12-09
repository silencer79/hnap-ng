#!/usr/bin/env python3
"""ton_fest.py – bitgenaues Festkommamodell der Tonsymbole T1/T2 von HNAP-NG (Stufe C, Meilenstein C2): Sender (Typ 13
in ng_cellmap/ng_ofdm_tx) und Tonerkenner der Basisstation (neues Modul ng_ton_det), dazu eine Gleitkomma-Bezugsrechnung
und Prüfvektoren für den späteren RTL-Prüfstand.
C3.25 (nach der Luftprobe 3, einbau_plan_c.md §5.3): dazu die Tontafel 4 (Abschnitt „Tafel 4“) und der Ring nach Regel 2
(Abschnitt „Ring, Regel 2“, E-T11 … E-T13) – beide über Schalter, Vorgabe ist überall der Stand C2: ohne die Angaben
tafel = 4 und regel = 2 rechnet jede Funktion Byte für Byte wie bisher (Selbsttest 32 Prüfungen und der Vektorsatz
ng/tb/ton/vek unverändert; Nachweis im Bericht C3.25).

Verbindliche Rechenvorschrift für ng/rtl/ng_ton_det.v und für die Senderseite von Typ 13 (Einbauplan C =
ng/fpga/einbau_plan_c.md §1.1, §2.1 Nr. 4, 6, 11, §3 NG_TON/UE_TON/Paket Typ 8): jede hier benannte Größe muss im RTL
Bit für Bit gleich herauskommen. Gleitkomma-Vorbild und erste Messung: ng/sim/steuer.py Abschnitt „Tonsymbol“ (toene,
ton_schwelle) mit ergebnis/steuer.txt:20-22 und 189-209 (Teil T). Messprogramm dazu: ng/sim/ton_messung.py →
ng/sim/ergebnis/ton_c2.txt. Grundrechnung, FFT, Lader, CORDIC und Sender des Bestands kommen unverändert aus
ng/sim/schlitz_fest.py (dort Kopf „Bezeichnungen“, E0, R1–R5, S3–S5).

Aufrufe:
  python3 ton_fest.py --selbsttest                 Prüfungen 1–11 (unter 10 s, fester Startwert); letzte Zeile
                                                   „TON_FEST PASS <n> Prüfungen“ bzw. „TON_FEST FAIL <n> Prüfungen (<k>
                                                   fehlgeschlagen)“; Protokoll: ergebnis/ton_fest_selbsttest.log
  python3 ton_fest.py --tabelle                    Tafeln und Konstanten im Klartext
  python3 ton_fest.py --vektoren ORDNER [--start S] [--zahl N]
                                                   Prüfvektoren für tb_ton (Format unten); N zusätzliche Zufallsfälle
  C3.25 (Tontafel 4 und Ring nach Regel 2; die drei Aufrufe oben bleiben, wie sie sind):
  python3 ton_fest.py --selbsttest-c3              Prüfungen 12–17 (unter 30 s); letzte Zeile „TON_FEST_C3 PASS <n>
                                                   Prüfungen“; Protokoll: ergebnis/ton_fest_selbsttest_c3.log
  python3 ton_fest.py --tabelle --c3               Tafel 4, Konstanten der Regel 2, C-Initialisierer für die MAC
  python3 ton_fest.py --vektoren ORDNER --c3 [--start S] [--zahl N]
                                                   Prüfvektoren mit Tafel 4 und Regel 2 für die Schritte K8/K9 von
                                                   ng/tb/ton (Satz ng/tb/ton/vek4: --zahl 8)

================================================================================================== Bezeichnungen
  Wie schlitz_fest.py: rshr(v, n) = (v + 2^(n−1)) >> n (n ≥ 1; arithmetisch, Rundung halb aufwärts), sat_W, usat_W,
  bl(v) = Bitlänge (bl(0) = 0). Träger k = −22 … −1, +1 … +22, Index i = 0 … 43 aufsteigend, FFT-Platz BIN_i = k mod 64.
  Ton t = 0 … 43 (Nummer im Protokoll), Träger i = TON_TRAEGER[t]. Es/N0 je Datenzelle wie leiter.txt/steuer.txt.

================================================================================================== Tafeln
  TON_TRAEGER[t] = (13·t) mod 44 (Plan §1.1, steuer.TON_TRAEGER; Tafel schlitz_ton.hex), umgekehrt TRAEGER_TON[i] =
      (17·i) mod 44. Quittungstöne 0 … 7 liegen auf den Trägern 0, 13, 26, 39, 8, 21, 34, 3 (Ton 2q = ACK, 2q + 1 =
      ACK + SR der Quittungsressource q = 0 … 3; PE:92).
  Nachbarn: NB_U[i], NB_O[i] = Index des Trägers k − 1 bzw. k + 1, −1 wenn es keinen gibt. ENTSCHEIDUNG: Nachbar heißt
      ein FFT-Platz Abstand. Die äußeren Träger (k = ±22) haben nur einen Nachbarn, k = −1 und k = +1 ebenfalls (zwischen
      ihnen liegt der leere Gleichanteil, Abstand 2 Plätze). So zählt auch der Plan die 14 gesperrten SR-Töne (§1.1:
      17–21, 23, 24, 28–34 – Ton 22 auf k = +1 ist kein Nachbar von Ton 5 auf k = −1). Frei bleiben 22 SR-Töne:
      SR_FREI = 8–16, 22, 25–27, 35–43.
  TON_AMP[n] = round(EINHEIT·√(22/n)), n = 1 … 8, EINHEIT = 316 312 (= schlitz_fest.einheit(), Zellwert 1,0): je
      Komponente unter 45°, also Betrag EINHEIT·√(44/n) – die ganze Symbolleistung (44 Zellen) auf n Töne (Plan §2.1 Nr. 4).
      TON_AMP = 1 483 635 (n = 1, wie Plan), 1 049 088, 856 577, 741 817, 663 502, 605 691, 560 761, 524 544; TON_AMP[0] = 0.
  LOG2T[f] = round(256·log2(1 + f/256)), f = 0 … 255 (u8, 0 … 255, nicht fallend).
  Konstanten: SH_T = 5, W_T = 18, M_RAUSCH = 176 (8 × 22 Rauschzellen), KN = round(256·(log2 176 + 6)) = 3446,
      NU_MIN = −512, KDB = 10885 (= round(2^8·256·0,05·log2 10): 0,5 dB in 1/256 log2, mit 2^8 skaliert), KP = 1541
      (= round(2^16·20·log10 2/256): 1/256 log2 → 0,5 dB, mit 2^16 skaliert). Vorgaben der Register (NG_TON):
      C16 = 128 (c = 8,0), XN = 36 (−18 dB), XM = 60 (−30 dB), Registerwert 0x003C_2480 – ENTSCHEIDUNG C2.2
      (ng/sim/ergebnis/ton_c2.txt Teil H): mit der Plan-Vorgabe 113/42/60 (Plan §3, C2-Naht §6: 0x003C_2A71) steigt
      der Fehlalarm des leeren Tons zwischen zwei Sendern mit ±100 Hz bis 7,7e-3 bei +6 dB (Ziel Plan §5.2: ≤ 3e-3 bis
      +20 dB; ergebnis/ton_c2_plan.txt Teil L); 128/36/60 hält 2,05e-3 und halbiert P_FA im Rauschen (4,8e-4 statt 1,1e-3).
      Nur diese drei Werte (und die daraus folgende Schwelle c in den Selbsttests 7 und 8) hat C2.2 geändert.

================================================================================================== Tafel 4 (C3.25, nach der Luftprobe 3)
  Gilt mit der Symboltafel symtab_ng4 (ab Stufe 2 von C3); für den Stand C2 und die Stufe 1 mit symtab_ng3 bleibt die
  Tafel 3 oben. SCHALTER an jeder Stelle des Modells: Schlüsselwort tafel = 3 | 4 (ton_zellen, sende_ton, welle_ton,
  erkenne, empfange_ton; Vorgabe 3 = Stand C2, Byte für Byte); tontafel(nr) liefert die Tafel als Objekt (Tontafel:
  ton_traeger, traeger_ton, ton_k, ton_bin, sr_gesperrt, sr_frei, sr_folge). Im RTL wählt TON_FILE die Tafel
  (schlitz_ton.hex | schlitz_ton4.hex, beide aus ng/rtl/gen/ton_rom.py).
  Grund: LP3 = ng/funk/c2_2026-11-29/ergebnis.txt Befund 1, Rauschbuckel um die Bandmitte im Empfänger der BS. Aus der
  Mitschrift spur_ohne_ue_bs.txt (3589 Tonsymbole ohne Sender, Rauschbezug fest RB 34852) gezählt: Meldungen je Platz
  und Tonsymbol auf k = ±1: 4,51e-2, ±2: 1,18e-2, ±3: 1,95e-3, ±4: 1,1e-3, ±5: 7,0e-4, ±6: 5,6e-4 (8, 5, 4 Meldungen),
  auf den 32 Plätzen |k| ≥ 7 zusammen 13 = 1,13e-4 je Platz. Bei fester Schwelle T meldet ein Platz mit der Rauschleistung
  m·N mit p = exp(−T/(m·N)), also m_k = ln p0 / ln p_k: BUCKEL_LP3 = 2,93 / 2,05 / 1,46 / 1,34 / 1,25 / 1,21 für |k| =
  1 … 6 (+4,7 / +3,1 / +1,6 / +1,3 / +1,0 / +0,8 dB; Rechnung: ton_messung.py --buckel).
  TON_K4[t] = Träger k des Tons t (TON_TRAEGER4 = Trägerindex, TRAEGER_TON4 umgekehrt):
      Quittung  0: −15   1: −16 | 2: +8    3: +7  | 4: −8    5: −7  | 6: +15   7: +16      (Ressource q = Töne 2q, 2q + 1)
      frei      8: −12   9: +12  10: −19  11: +19  12: −21  13: +21                        Gruppe A
               14: −10  15: +10  16: −5   17: +5                                           Gruppe B
               18: −11  19: +11  20: −20  21: +20  22: −22  23: +22                        Gruppe C
               24: −13  25: +13  26: −18  27: +18                                          Gruppe D
               28: −4   29: +4                                                             Gruppe E
      gesperrt 30: −17  31: +17  32: −14  33: +14  34: −9   35: +9   36: −6   37: +6       Nachbarträger der Quittungstöne
               38: −3   39: +3   40: −2   41: +2   42: −1   43: +1                         Bandmitte (MITTE4)
  ENTSCHEIDUNGEN (Selbsttest Prüfung 12; Zahlen aus ng/sim/ergebnis/ton_c3_probe.txt, Kurzprobe mit Faktor 0,05):
  (T4-1) Kein Quittungston und kein vergebbarer Anforderungston auf k = ±1 … ±3 (Auftrag). Die sechs Töne dort
         bekommen die Nummern 38 … 43 und sind gesperrt. Die Sperrregel der Nachbarn gilt wie bisher (ein FFT-Platz
         neben einem Quittungsträger): Töne 30 … 37. Vergebbar bleiben 22 (Soll mindestens 20): SR_FREI4 = 8 … 29.
  (T4-2) Die zwei Töne EINER Quittungsressource (2q „richtig“, 2q + 1 „richtig und SR“) liegen nebeneinander. Mit
         Abstand zwischen ALLEN acht Quittungsträgern geht es nicht: bei mindestens 3 Plätzen Abstand hat jeder eigene
         Nachbarn – zwei, nur auf k = ±22 und ±4 einen –, das sind mindestens 4·1 + 4·2 = 12 gesperrte und höchstens 18
         freie Töne. Die beiden Töne einer Ressource sendet immer nur das eine UE, dem der DL-Schlitz gehört, und nie
         beide zugleich; leckt 2q in 2q + 1, meldet die BS höchstens ein falsches „und SR“ desselben Nutzers (Probe: Ton
         2 mit 10 / 20 / 30 dB, ±100 Hz, Versatz −2 … +1 → Ton 3 erkannt 1,2e-3 / < 2e-4 / < 2e-4), nie eine falsche
         Quittung eines anderen. Verschiedene Ressourcen liegen mindestens 7 Plätze auseinander.
  (T4-3) Die vier Ressourcen liegen im Wechsel unter und über der Bandmitte (q = 0: k −15/−16, 1: +8/+7, 2: −8/−7, 3:
         +15/+16; Schwund: die zwei Ressourcen von T1 sind 23 Plätze = 92 kHz auseinander), alle auf |k| = 7 … 16:
         innen außerhalb des Buckels (|k| ≥ 7 liegt am Grundpegel), außen weg vom Bandrand – dort trifft der Auslauf
         des Sendetiefpasses eines UL-Datensenders neben T1 (Befund C2.14; Probe mit einem Datensender von 34 dB: Meldungen
         auf k = −22 in 6,9 %, −21 in 2,6 %, −16 in 0,34 %, −15 in 0,12 % der Symbole; falsche Quittung in T1 mit Tafel 3
         7,5e-2 (Art B/F) und 7,0e-2 (Art E), mit Tafel 4 6,8e-3 und 2,6e-3). Im Paar liegt der häufigere Ton 2q auf
         der Seite weg vom Rand (außen) bzw. weg vom Buckel (innen).
  (T4-4) Die Tonnummern 8 … 29 sind die Reihenfolge der Vergabe (NGM_SR_FREI = 8, 9, …, 29; Regel wie C2-Naht §10
         H17): A mindestens 3 Plätze von jedem Quittungsträger und untereinander nicht benachbart; B 2 Plätze von einem
         Quittungsträger, zu keinem früheren benachbart (die ersten zehn sind untereinander nicht benachbart); C
         mindestens 3 Plätze, aber neben einem früheren; D 2 Plätze und neben einem früheren; E die Plätze k = ∓4 am
         Rand des Buckels zuletzt (LP3: 1,1e-3 je Platz aus 8 Meldungen; Probe mit dem Buckel im Modell: 1,2e-3 – knapp
         über dem Ziel 1e-3; die ersten 20 liegen auf |k| ≥ 5, Probe: 7,5e-4 im Mittel der Plätze k = ±5). Die Bandrandplätze
         ±19 … ±22 tragen keine Quittung mehr; als SR-Töne stehen sie nach ±12 (ein falscher SR-Ton kostet eine
         UL-Zuteilung).
  (T4-5) Die Amplituden TON_AMP, die Rechnung des Erkenners und das Paket Typ 8 ändern sich nicht: der Erkenner rechnet
         je Träger, die Tafel ordnet nur Maskenbit und Pegelbyte (E-T10: erkannt[TON_TRAEGER4[t]]).
  Nicht behoben (nur gemeldet): der Buckel hebt den Rauschbezug selbst, weil PU die ungeraden Träger k = ±1, ±3, ±5
  enthält (Probe: Schwelle +0,7 dB gegen weißes Rauschen) – das kostet alle Töne 0,7 dB, hält aber den Fehlalarm der
  Plätze |k| ≥ 7 bei 1e-4. Abhilfe wäre PU ohne diese Träger in ng_ref_est (nicht Teil von C3.25).

================================================================================================== Sender (UE, Typ 13)
  S-T1 Maske 44 bit, Bit t = Ton t senden (Erzeugung aus crc_ok und UE_TON: Quittungsregel unten). n = Zahl der
       gesetzten Bits, 0 … 8; die Quittungsregel erzeugt höchstens 5 (4 Quittungen + SR). n > 8 ist ein Fehler.
  S-T2 Zellen (Raster des Symbols, 64 Plätze): X[BIN[TON_TRAEGER[t]]] = (TON_AMP[n], TON_AMP[n]) für jedes gesetzte Bit
       t, alle anderen Plätze (auch die Pilotplätze) 0. Format s22 mit 8 Bruchbits in I16-Einheiten (die Datenzellen
       sind s20, ng_cellmap muss für Typ 13 auf s22 erweitert werden; auf nur einer Achse wären es 2 098 176 > 2^21).
       n = 0: das Symbol bleibt leer.
  S-T3 IFFT, Fenster W1 und Tiefpass G33 unverändert wie der Datenschlitz (schlitz_fest S3–S5: hnap_fft64 DW 27,
       INVERSE, TWF 18; Abtastwert 0 der Periode = Mittel mit Wert 0 der Vorperiode; trunc0 auf I16; G33 mit rshr 17).
       Jeder Ton hat im Zeitbereich den Betrag 8196/√n, das Symbol den Effektivwert 8196 wie ein Datensymbol; ein
       einzelner Ton hat konstante Hüllkurve. Spitzenbetrag bei n gleichphasigen Tönen 8196·√n (n = 5: 18 327, n = 8:
       23 182), je Komponente ≤ 8196·√(n/2) (n = 5: 12 959; mit G33 gemessen 13 318, Selbsttest Prüfung 3) < 2^15:
       keine Sättigung; IFFT-Ausgang ≤ n·TON_AMP[n]·√2 = EINHEIT·√(44·n) < 2^23 (s27).
  Quittungsregel (Vorschlag nach PE:92, 100-102 und Plan §3 UE_TON; maßgeblich ist die Naht C2): Ressource q = 0 … 3
       (T2: D0 … D2 von DL m und D3 von DL m − 1; T1: nur q = 0, 1 für D0, D1 von DL m); zugeteilt[q], ok[q] = crc_ok.
       E einzeln:  Ton 2q für jedes zugeteilte q mit ok; SR → eigener SR-Ton.
       B gebündelt und F früh (wie B, aber in T1): genau ein Ton – alle zugeteilten ok → 2q* bzw. mit SR 2q* + 1,
                   q* = kleinstes zugeteiltes q; sonst SR → eigener SR-Ton, ohne SR nichts. (quittungsmaske())

================================================================================================== Empfänger (BS, ng_ton_det)
  E-T1 Fenster (Ton-Auftrag an ng_rx_slot, Plan §2.1 Nr. 6): hnap_rx_load mit job_end = b + 65 (b = erster Wert der
       Schutzzeit des Tonsymbols, Fenster b + 2 … b + 65 wie ein Datensymbol), job_norm = 1, job_mix_en = 0 (ohne
       Mischung: y = x << e), job_fft = 1 → X[0 … 63] (s24) aus hnap_fft64 (DW 24, TWF 16), Blockexponent e_t = res_exp
       = max(0, 14 − bl(ODER über |i|, |q| der 64 Rohwerte)) (u4).
  E-T2 Y_i = sat18(rshr(X[BIN_i], SH_T)), SH_T = 5, i = 0 … 43. Die Sättigung greift nie: |Re X|, |Im X| ≤ 64·√2·2^15
       = 2^21,5 → nach rshr 5 höchstens 92 682 < 2^17. (Mit SH_Y = 2 wie im Referenzsymbol sättigte ein einzelner Ton:
       seine ganze Energie liegt auf einem Platz.)
  E-T3 E_i = Yr_i² + Yi_i² (u36, exakt; zwei Produkte 18 × 18 je Träger).
  E-T4 Rauschwort je UL-Referenz. Quelle: mess_pu (u40, Σ|Y0|² über die 22 ungeraden Träger des Referenzsymbols, Y0 =
       sat18(rshr(X0, 2))) und mess_eref (u4) von ng_rx_slot bei mess_valid eines UL-Schlitzes der BS (Kontext n = 0
       je Schlitz bis C4, Plan §2.1 Nr. 10; bitgleich bezug_ref()). Umrechnung:
           x = max(0, bl(PU) − 16),  m = PU >> x (u16, abschneidend),  F = x − 2·e_ref (s7, −28 … +24).
       Ring der letzten 8 Rauschworte (Platz 0 = neuestes, Plan: „letzte 8 UL-Referenzen“, M = 176 Zellen).
       ENTSCHEIDUNG (Annahme gegen den Ring): eine Referenz zählt nur, wenn der Ring leer ist oder
           λ(PG) − 512·e_ref ≥ λ(NS) + 256·F_max − 512    (NS, F_max des Rings VOR dem Einfügen, λ aus E-T6),
       also PG·2^(−2·e_ref) ≥ ¼·Σ_k PU_k·2^(−2·e_k): die Leistung der 22 REF-Träger mindestens das Doppelte des
       Rauschens von 22 Zellen nach dem Ring. PG = mess_pg (u40, Σ_gerade |Y0|², Signal + Rauschen auf den REF-Trägern),
       e_ref wie oben. Abgelehnte Referenzen ändern den Ring nicht.
       Grund (Befund, Selbsttest Prüfung 7, ergebnis/ton_fest_selbsttest.log): die BS schätzt bis C4 die Ablage jeder
       Referenz aus deren eigener Hälftenkorrelation (Kontext n = 0) und dreht das Fenster so, dass diese reell wird.
       Bei einer Referenz OHNE Signal (UE hat die Zuteilung nicht gesendet) schiebt das Rauschleistung von den ungeraden
       auf die geraden Träger: der Bezug wird um κ = 0,84 (−0,74 dB) zu klein, P_FA steigt von 1,0e-3 auf 2,9e-3 (Plan
       wörtlich, ohne Regel). Mit Signal bleibt κ ≈ 0,98 (−0,07 dB). Mit der Regel kommen Rauschreferenzen nach einem
       gefüllten Ring zu 0,24 % durch, κ bleibt 0,99. Eine Regel PG ≥ c·PU auf die eigene Referenz wäre einfacher, wählt
       aber Referenzen mit kleinem PU aus und verzerrt selbst (Vergleich ton_messung.py Teil A).
       ENTSCHEIDUNG: die erste angenommene Referenz nach dem Rücksetzen füllt alle 8 Plätze (sonst gäbe es nach dem
       Start keine Schwelle; mit einer Referenz ist P_FA mit c = 7,06 dann 2,2e-3 statt 9,8e-4, bis 8 Referenzen da
       sind). gültig = seit dem Rücksetzen wurde mindestens eine Referenz angenommen. Die Referenzen werden beim
       Ton-Auftrag als Schnappschuss genommen; ob die Referenz eines gerade laufenden UL-Schlitzes schon zählt, ist
       gleichgültig.
  E-T5 Rauschsumme (je Tonsymbol): F_max = max_k F_k,  NS = Σ_{k=0…7} (m_k >> (F_max − F_k))  (Schiebung ≥ 16 gibt 0;
       u19, abschneidend).
  E-T6 Logarithmus λ(v) für ganze v ≥ 0 (bis 2^41): λ(0) = 0; sonst n = bl(v), q = rshr(v, n − 9) für n ≥ 9 bzw.
       v << (9 − n) (q ∈ [256, 512]); q = 512 → n := n + 1, q := 256; λ = 256·(n − 1) + LOG2T[q − 256] (u14).
       λ ≈ 256·log2 v mit |Fehler| ≤ 1,22 (Mantisse auf 9 bit gerundet ≤ 0,72, Tafel ≤ 0,5) = 0,014 dB; nicht fallend.
  E-T7 Rauschpegel je Träger im Maß von E: ν_roh = λ(NS) + 256·(F_max + 2·e_t) − KN,  ν = max(ν_roh, NU_MIN) (s16).
       Herleitung: Ton |X_abs|² = E·2^(2·SH_T − 2·e_t) (X_abs = FFT der ungeschobenen s16-Werte); Referenz
       Σ|X_abs|² = PU·2^(4 − 2·e_ref) ≈ m·2^(F + 4); Rauschleistung je Platz N_abs = Σ_k m_k·2^(F_k + 4)/176
       ≈ NS·2^(F_max + 4)/176; im Maß von E: N_E = NS·2^(F_max + 2·e_t − 6)/176 → 256·log2 N_E = ν_roh.
       NU_MIN (N_E ≥ 1/4): unterhalb liegt das Rauschen unter der Rundung von Y (1/6 im Maß von E); dann gilt die Rundung
       als Rauschen, sonst würden Träger mit E = 1 als Ton erkannt. (S) Tritt erst oberhalb ≈ 75 dB je Datenzelle auf:
       nach der Normierung liegt ein einzelner Ton bei |x| ≈ 2^13,5, N_E < 1/4 heißt σ² < 4, also Ton/Rauschen je Platz
       > 64·2^27/4 = 93 dB, abzüglich 16,4 dB Tongewinn.
  E-T8 Abstand Δ_i = λ(E_i) − ν (s16; Einheit 1/256 log2 = 0,011 76 dB) – Pegel des Trägers über dem Rauschen je Platz.
  E-T9 Entscheidung je Träger i (Register NG_TON: C16 = [7:0] in 1/16, XN = [15:8], XM = [23:16] je in 0,5 dB):
         ΛC = λ(C16) − 1024 (c = C16/16; C16 = 113 → ΛC = 722 → c = 7,063),  ΛN = (XN·KDB + 128) >> 8,
         ΛM = (XM·KDB + 128) >> 8 (XN = 42 → 1786, XM = 60 → 2551; XN, XM = 255 → 10 842 = 127,5 dB: Kriterium aus).
         A_i  (absolut)    Δ_i > ΛC                                   E_i > c·N̂0      (Plan: c = 7,05 bei M = 176)
         N_i  (Nachbarn)   SN_i = 0 oder λ(E_i) + ΛN ≥ λ(SN_i),       SN_i = E_{NB_U[i]} + E_{NB_O[i]} (fehlend 0; u37)
         M_i  (stärkster)  λ(E_i) + ΛM ≥ λmax,  λmax = max_i λ(E_i) = λ(max_i E_i)
         erkannt_i = gültig ∧ A_i ∧ N_i ∧ M_i.
       Hinweis: mit C16 < 64 (c < 4) erfüllte ein Träger mit E = 0 bei ν = NU_MIN das Kriterium A; C16 ≥ 64 verwenden.
  E-T10 Ausgabe (Paket Typ 8, Nutzdaten 52 Byte, Plan §3; Reihenfolge nach Ton t, ENTSCHEIDUNG – das RTL liest seine
       Ergebnisse je Träger über die Tafel TON_TRAEGER aus):
         Byte 0 … 5    Maske: Bit (t mod 8) von Byte (t div 8) = erkannt[TON_TRAEGER[t]]; Bits 44 … 47 = 0
         Byte 6 … 49   Pegel je Ton t: P_t = clip((Δ_i·KP + 2^15) >> 16, 0, 255), i = TON_TRAEGER[t] (0,5 dB über dem
                       Rauschen je Platz; >> arithmetisch)
         Byte 50, 51   Rauschbezug RB (u16, niederwertiges Byte zuerst): RB = gültig ? clip(ν0 + 1024 + 32 768, 1, 65 535)
                       : 0 mit ν0 = λ(NS) + 256·F_max − KN (= ν_roh bei e_t = 0). Bedeutung: RB = 256·log2(σ²) + 32 768,
                       σ² = geschätzte komplexe Rauschleistung je Eingangsabtastwert in s16-Einheiten² (N_abs = 64·σ²).
         gültig = 0: Maske, Pegel und RB sind 0.
  Wertebereiche: X s24; Y s18; E u36; SN u37; PU u40; m u16; F s7; NS u19; λ u14; ν, Δ s16; Δ·KP s27; ΛN, ΛM ≤ 10 842.
  Aufwand je Tonsymbol (Zählung): 88 Produkte 18 × 18 (E), 44 Produkte Δ·KP, 90 Logarithmen (44 E, 44 SN, NS, C16; ein
       Priorität-Encoder, ein Normierschieber 37 → 9 bit, Rundung, LOG2T als 256 × 8-ROM), 8 Ausrichtungsschiebungen
       16 bit; je Referenz ein bl, eine Schiebung 40 → 16 bit und für die Annahme λ(PG), λ(NS) (Ring vor dem Einfügen)
       und ein Vergleich. Zwischenspeicher: Ring 8 × (16 + 7) bit, E (44 × 36) und λ(E) (44 × 14) für den zweiten
       Durchgang (λmax ist erst nach allen 44 Trägern bekannt).

================================================================================================== Ring, Regel 2 (C3.25: E-T11 … E-T13)
  Ersetzt die Annahme E-T4 ab Stufe 2 von C3. SCHALTER: Rauschbezug(B, regel = 1 | 2), bezug_gleitend(…, regel = 1 | 2),
  im RTL Parameter RING_REGEL von ng_ton_det; Vorgabe 1 = E-T4 = Stand C2, Byte für Byte (RING_REGEL_VORGABE).
  Befund (LP3 Befund 2, ergebnis.txt:84-89 und Messpunkt a): (1) Fällt der Pegel in einem Schritt (−10 → −46 dB), bleibt
  der Bezug stehen (RB 35550 statt 34850) und von vier Tönen bei 4,6 dB werden 113 von 1549 erkannt. Ursache: E-T4 misst
  die neue Referenz am alten Ring (PG ≥ 2 × Ringrauschen) – nach dem Sprung ist PG = (2·s + 1)·N = 6,8·N (s = 4,6 dB),
  der alte Ring steht bei 6,3·N, verlangt also 12,6·N: jede neue Referenz wird abgelehnt, für immer. (2) Der alte Wert
  ist bei starkem Sender um rund 8 dB überhöht (Rauschbezug 32,8 dB bei UL-SNR 33,0 dB gegen 24,6 … 25,0 dB bei
  schwachem Sender): auf den ungeraden Trägern der Referenz steht dann das Eigenrauschen des Senders, nicht das Rauschen
  des Empfängers. Aus κ = 6,3 und dem wahren Es/N0 = 33,0 + 8,0 = 41 dB folgt ein Eigenrauschen von (κ − 1)/10^4,1 =
  4,2e-4 je Datenzelle = EVM_LP3_DB = −33,8 dB (kanal: Schlüssel evm_db). Dasselbe trifft ein schwaches UE neben einem
  starken: Regel 1 nimmt die starken Referenzen immer an.
  E-T11 Klasse jeder Referenz, nur aus ihr selbst: d = λ(PG) − λ(PU) (beide mit demselben e_ref, also ohne Exponent).
         ohne Signal  d < D_OS = 512     (PG < 4·PU)
         stark        d ≥ D_STARK = 2304 (PG ≥ 512·PU = 27,1 dB, Es/N0 der Referenz ab rund 24 dB)
         normal       sonst.
       Grund der Grenzen (Selbsttest Prüfung 13, je 6000 Referenzen, ergebnis/ton_fest_selbsttest_c3.log): ohne Signal
       ist d im Mittel 116 und in keiner der 6000 ≥ 512; Referenzen mit 4,6 dB sind zu 99,05 % normal; mit dem
       Eigenrauschen von LP3 ist PU bei 24 dB (Grenze „stark“, 31 % stark) um κ = 1,10 (+0,43 dB) überhöht, bei 41 dB
       um 7,0 (+8,5 dB; LP3: rund 8 dB).
  E-T12 Aufnahme. Zustand: Ring (wie E-T4/E-T5), dazu je Platz der Merker os („ohne Signal“), art (0 = Ring aus
       normalen Referenzen und solchen ohne Signal, 1 = Ring aus starken), zs (abgelehnte starke in Folge), n (Zahl der
       verschiedenen Referenzen seit dem Neubeginn, 1 … 8).
         Ring leer:              jede Referenz wird aufgenommen und füllt alle 8 Plätze (Neubeginn); art ← (stark).
         art = 0, nicht stark:   rückt ein (Platz 0), n ← min(n + 1, 8).
         art = 0, stark:         abgelehnt, zs ← zs + 1; die N_STARK-te (128.) in Folge wird aufgenommen und füllt alle
                                 8 Plätze (Neubeginn, art ← 1) – erzwungene Aufnahme.
         art = 1, stark:         rückt ein.
         art = 1, nicht stark:   füllt alle 8 Plätze (Neubeginn, art ← 0).
       Jede Aufnahme setzt zs ← 0, ein Neubeginn n ← 1. Abgelehnt wird damit nur eine starke Referenz bei normalem Ring,
       und nie auf Dauer. Ein Pegelsprung nach unten beginnt mit der ERSTEN schwachen Referenz neu; ein starker Sender
       kommt in den Ring der schwachen nicht hinein, solange zwischen zwei nicht starken Referenzen weniger als 128
       starke liegen (die BS fragt jeden Nutzer mindestens alle 32 Unterrahmen ab, C2-Naht §10 H13: höchstens 96 UL-
       Schlitze dazwischen; auch ein Schlitz ohne Signal zählt als nicht stark).
  E-T13 Zuschlag zu λ(NS): LNS = λ(NS) + KOS·n_os + KM_RING[n], n_os = Plätze mit os. ν und RB rechnen mit LNS statt
       λ(NS) (E-T7, E-T10); im RTL trägt lns_r den Zuschlag.
       KOS = 8: Referenzen ohne Signal werden nicht mehr abgelehnt, sondern berichtigt – ihr PU ist um κ = 0,843
       (−0,74 dB, E-T4 „Grund“) zu klein; 8 Plätze × 8 = 64 = 256·log2(1,19) hebt das auf (Rechnung 63,0).
       KM_RING[n] = 60, 45, 32, 21, 13, 7, 3, 0 für n = 1 … 8: nach einem Neubeginn steht dieselbe Referenz auf 9 − n
       Plätzen, der Ring mittelt nur über M_eff = 22·64/((9 − n)² + n − 1) Rauschzellen; der Zuschlag hält P_FA der
       Gamma-Rechnung auf dem Wert des vollen Rings (km_soll(n), aufgerundet). Ohne ihn wäre P_FA nach dem Neubeginn
       1,3e-3 (Regel 1 nach dem Start: 1,27e-3; Regel 2 auf denselben Symbolen: 5,0e-4).
  Gemessen in der Kurzprobe (ng/sim/ergebnis/ton_c3_probe.txt, Faktor 0,05; Selbsttest Prüfungen 13–16):
       P_FA je Ton mit Regel 2: REF +10 dB 4,6e-4 (Regel 1: 4,6e-4), nur Rauschen 3,3e-4, REF −6 … +6 dB 1,5e-4 …
       4,9e-4, eine Referenz nach dem Neubeginn 5,0e-4 (ohne Signal 3,6e-4); Schwelle gegen den idealen Ring −0,11 dB
       (REF +10 dB), +0,01 dB (nur Rauschen), höchstens +0,56 dB (REF −3 dB: schwache Signale gelten als „ohne Signal“
       und werden zur sicheren Seite berichtigt).
       Pegelsprung 41 → 4,6 dB: vier Töne verpasst mit Regel 1 98,7 % (Schwelle +8,3 dB), mit Regel 2 nach EINER
       schwachen Referenz 0 von 4000 (Schwelle +0,50 dB = KM_RING[1] abzüglich der Mittelung).
       Schwach (3 … 11 dB) neben stark (33 … 41 dB), 50 … 87,5 % starke Referenzen: mit Regel 1 liegt die Schwelle +1,5 …
       +7,8 dB über dem idealen Ring (vier Töne bei 3 dB: 3,5 … 9,3 % verpasst), Regel 2 hebt sie um höchstens +0,12 dB
       (0,33 … 0,39 % verpasst; nur der schwache Sender: 0,35 %).
  Grenzen: (a) Ein Nutzer, dessen Referenz seltener als jede 128. kommt, während ein starker alle anderen Schlitze füllt,
       sieht bis zu seiner nächsten Referenz den Ring des starken (dann Neubeginn). (b) Die Grenze „stark“ ist für das
       Eigenrauschen von LP3 (−33,8 dB) gewählt; ein Sender mit schlechterem Eigenrauschen hebt den Ring schon darunter.
       (c) Hebt sich das Rauschen des Empfängers, während nur starke Sender da sind, folgt der Ring erst nach 128
       Referenzen. (d) Ringe aus starken Referenzen liegen wie im Stand C2 um das Eigenrauschen zu hoch – für den
       starken Sender selbst ohne Folgen (Kriterium M schützt seine Tonsymbole).
  Aufwand im RTL: ein Register für λ(PU), eine Differenz und zwei Vergleiche, drei Zähler, ein Bit je Ringplatz, eine
       Tafel mit 8 Einträgen und zwei Addierer – rund 70 LUT, davon entfällt die Annahme E-T4 (rund 40).

================================================================================================== Gleitkomma-Bezug
  gleit_*(): dieselben Abtastwerte (s16 als Gleitkomma), X = FFT ohne Normierung, E_i = |X[BIN_i]|²; Referenz: Ablage aus
  der Hälftenkorrelation des Fensters (wie R2/R3), herausgedreht, N = Σ_k Σ_ungerade |X|²/176; Entscheidung mit
  c = C16/16, ρN = 10^(−XN/20), ρM = 10^(−XM/20): A: E > c·N, N: SN = 0 oder E ≥ ρN·SN, M: E ≥ ρM·max E.
  Abweichungen Festkomma − Gleitkomma kommen nur aus der FFT-Rundung, rshr 5, dem Logarithmus (±1,22/256), der
  Rauschwort-Mantisse und KN; gemessen in ton_messung.py Teil G.

================================================================================================== Schnittstellen (Funktionen)
  ton_zellen(maske)                 (B, 44) bool je Ton → Raster (Xr, Xi) (B, 64) s22.8
  sende_ton(maske, vor, nach)       → dict: zellen, ifft (B, 3, 64), w1 (B, 205) s16, g33 (B, 237) s16; das Tonsymbol
                                    beginnt bei Index 68 (w1) bzw. 84 (g33, Laufzeit 16)
  quittungsmaske(art, zugeteilt, ok, sr, sr_ton, t1=False)   Quittungsregel → Maske (44,) bool
  lade_ton(sr, si, ende)            E-T1 Lader ohne Mischung → (yr, yi (B, 64) s16, e_t (B,))
  traeger_energie(Xr, Xi)           E-T2/E-T3 → (Yr, Yi, E) (B, 44)
  bezug_ref(sr, si, n0, mit_pg)     PU, e_ref (und PG) einer UL-Referenz bitgleich ng_ref_est (Kontext n = 0)
  rauschwort(PU, e_ref)             E-T4 → (m, F);  annahme(PG, e_ref, NS, F_max, gültig) Annahmeregel;
  ring_folge(PU, e_ref, PG)         Ring einer Verbindung über eine Referenzfolge (sequentiell, für die Messung)
  Rauschbezug(B)                    Ring (B Verbindungen): neu(PU, e_ref, PG) → angenommen (B,), summe() → (NS, F_max,
                                    gültig)
  lam(v)                            E-T6
  erkenne(E, e_t, NS, F_max, gueltig, c16, xn, xm)   E-T7 … E-T10 → dict (Felder siehe ERKENNE_FELDER)
  empfange_ton(sr, si, ende, bezug, c16, xn, xm)     E-T1 … E-T10 zusammen
  gleit_energie, gleit_bezug, gleit_erkenne          Gleitkomma-Bezug
  welle_ton(maske, vor, nach), welle_ref(rng, K), welle_daten(rng, K), agc(pegel, es_db, rms), kanal(teile, es_db, rng,
  B, g), bezug_gleitend(rng, B, es_db, g, ref, pg_regel, wr, gleit, vorlauf)
                                    Sendewellen (÷ 8196, mit G33), Mehrsender-Kanal (Pegel, Ablage, Versatz, Schwund,
                                    Rauschen, Verstärkung, s16) und gleitender Rauschbezug – gemeinsam mit ton_messung.py
  pruefvektoren(start, zahl)        Liste von Fällen (dict) mit allen Ein- und Ausgängen; schreibe_vektoren(ordner, fälle)
  C3.25:
  tontafel(nr), TAFEL3, TAFEL4      Tontafel-Objekte; TON_K4, TON_TRAEGER4, TRAEGER_TON4, SR_FREI4 (Vergabefolge),
                                    SR_GESPERRT4; Schlüsselwort tafel = 3 | 4 an ton_zellen, sende_ton, welle_ton,
                                    erkenne, empfange_ton
  Rauschbezug(B, regel=2)           Ring nach E-T11 … E-T13: neu(PU, e_ref, PG) → aufgenommen, summe() wie bisher,
                                    korrektur() → Zuschlag E-T13, Felder os, art, zs, n, kl (Klasse der letzten)
  klasse(PU, PG), ring_folge2(PU, e_ref, PG, start, n_stark), km_soll(n)
  rausch_buckel(rng, B, es_db, g)   farbiges Empfängerrauschen (BUCKEL_LP3) zum Addieren auf den Strom von kanal()
  pruefvektoren_c3(start, zahl), selbsttest_c3(), tabelle_c3()

================================================================================================== Prüfvektoren (Dateiformat)
  ORDNER/faelle.txt: je Fall eine Zeile „ton_NNN <Kurzname> gültig=… n_ref=… e_t=… erkannt=<Töne>“.
  ORDNER/ton_NNN/: Textdateien, je Zeile ein Wert hexadezimal im Zweierkomplement mit der angegebenen Breite:
    info.txt (Klartext key = wert: c16, xn, xm, gueltig, e_t, F_max, NS, nu_roh, nu, lam_max, RB, n_ref, ende)
    strom_i.hex, strom_q.hex  (s16, 16 bit) Abtaststrom; Fenster = Werte ende − 63 … ende (ende in info.txt)
    roh_i.hex, roh_q.hex      (s16) die 64 Fensterwerte;  fft_re.hex, fft_im.hex (s24, 24 bit) X[0 … 63]
    bezug.hex                 je Referenz in Eingangsfolge eine Zeile „PU(40 bit) e_ref(4 bit) PG(40 bit) zählt(1 bit)“
    ring.hex                  8 Zeilen „m(16) F(7)“ nach der letzten Referenz, Platz 0 zuerst
    y_re.hex, y_im.hex (s18), e.hex (u36), lam_e.hex (u14), sn.hex (u37), lam_sn.hex (u14), delta.hex (s16) – je Träger i
    anm.hex                   je Träger i eine Zeile „A N M erkannt“ (je 1 bit)
    paket.hex                 52 Byte (je Zeile ein Byte)
    Sender (nur Fälle mit Sendermaske): tx_maske.hex (44 Zeilen, Bit je Ton), tx_zelle_re/im.hex (s22, 64 Plätze),
    tx_ifft_re/im.hex (s27, 3 × 64), tx_w1_i/q.hex (s16, 205), tx_g33_i/q.hex (s16, 237)
  Fälle von --vektoren … --c3 (Tafel 4, Regel 2) haben dasselbe Format mit drei Zusätzen: bezug.hex trägt als fünfte
    Spalte die Klasse der Referenz (0 normal, 1 ohne Signal, 2 stark), ring.hex als dritte Spalte den Merker os, und
    info.txt zusätzlich tafel, regel, lns (λ(NS) mit Zuschlag), lkorr (Zuschlag), art, zs, n_os; n_ref ist dort n
    (verschiedene Referenzen seit dem Neubeginn). Maske und Pegel in paket.hex sind nach Tafel 4 geordnet.
"""
import math
import os
import sys

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import numpy as np                                # noqa: E402

import schlitz_fest as sf                         # noqa: E402

# ---------------------------------------------------------------------------------------------------- Raster, Tafeln
NFFT, CP, SYM, RUECK, FS = sf.NFFT, sf.CP, sf.SYM, sf.RUECK, sf.FS
NT = sf.NT                                        # 44
TRAEGER = np.array(sf.TRAEGER)                    # k je Index i
BIN = sf.BIN
TON_TRAEGER = np.array([(13 * t) % NT for t in range(NT)], dtype=np.int64)    # Ton t → Träger i (schlitz_ton.hex)
TRAEGER_TON = np.empty(NT, dtype=np.int64)
TRAEGER_TON[TON_TRAEGER] = np.arange(NT)                                      # Träger i → Ton t = (17·i) mod 44
QUITT_TOENE = tuple(range(8))                     # Ton 2q = ACK, 2q + 1 = ACK + SR, q = 0 … 3
NB_U = np.array([int(np.nonzero(TRAEGER == k - 1)[0][0]) if (k - 1) in TRAEGER else -1 for k in TRAEGER], dtype=np.int64)
NB_O = np.array([int(np.nonzero(TRAEGER == k + 1)[0][0]) if (k + 1) in TRAEGER else -1 for k in TRAEGER], dtype=np.int64)
_Q_TR = set(int(TON_TRAEGER[t]) for t in QUITT_TOENE)
SR_GESPERRT = tuple(t for t in range(8, NT) if any(int(TON_TRAEGER[t]) in (int(NB_U[q]), int(NB_O[q])) for q in _Q_TR))
SR_FREI = tuple(t for t in range(8, NT) if t not in SR_GESPERRT)

EINHEIT = sf.einheit()                            # 316 312: Zellwert 1,0 (s.8 in I16-Einheiten)
N_TON_MAX = 8
TON_AMP = np.array([0] + [int(round(EINHEIT * math.sqrt(22.0 / n))) for n in range(1, N_TON_MAX + 1)], dtype=np.int64)
W_TZELLE = 22                                     # Zellformat der Töne: s22 mit 8 Bruchbits
LOG2T = np.array([int(round(256.0 * math.log2(1.0 + f / 256.0))) for f in range(256)], dtype=np.int64)

SH_T, W_T = 5, 18                                 # E-T2
W_E = 36
M_RAUSCH = 176                                    # 8 Referenzen × 22 ungerade Träger
N_REF = 8
KN = int(round(256.0 * (math.log2(M_RAUSCH) + 6.0)))                          # 3446
NU_MIN = -512
KDB = int(round(256.0 * 256.0 * 0.05 * math.log2(10.0)))                      # 10885
KP = int(round(65536.0 * 20.0 * math.log10(2.0) / 256.0))                     # 1541
C16_VORGABE, XN_VORGABE, XM_VORGABE = 128, 36, 60            # NG_TON-Vorgabe nach C2.2 (Kopf „Konstanten“)
assert KN == 3446 and KDB == 10885 and KP == 1541 and TON_AMP[1] == 1483635 and len(SR_FREI) == 22

ERKENNE_FELDER = ("lam_e", "sn", "lam_sn", "nu_roh", "nu", "delta", "lam_max", "LC", "LN", "LM", "A", "N", "M", "erkannt",
                  "maske", "pegel", "RB", "paket", "lns")

# ---------------------------------------------------------------------------------------------------- Tafel 4 (C3.25)
TON_K4 = (-15, -16, 8, 7, -8, -7, 15, 16,                 # Quittungstöne 0 … 7: Ressource q auf den Tönen 2q, 2q + 1
          -12, 12, -19, 19, -21, 21,                      # 8 … 13   frei, Gruppe A
          -10, 10, -5, 5,                                 # 14 … 17  frei, Gruppe B
          -11, 11, -20, 20, -22, 22,                      # 18 … 23  frei, Gruppe C
          -13, 13, -18, 18,                               # 24 … 27  frei, Gruppe D
          -4, 4,                                          # 28, 29   frei, Gruppe E (am Rand des Buckels, zuletzt)
          -17, 17, -14, 14, -9, 9, -6, 6,                 # 30 … 37  gesperrt: Nachbarträger der Quittungstöne
          -3, 3, -2, 2, -1, 1)                            # 38 … 43  gesperrt: Rauschbuckel um die Bandmitte
MITTE4 = (1, 2, 3)                                # |k| ohne Quittungs- und ohne vergebbaren Anforderungston (LP3 Befund 1)
SR_FOLGE3 = (8, 42, 39, 9, 43, 27, 41, 38, 40, 37, 14, 11, 35, 25, 15, 22, 12, 36, 26, 16, 13, 10)   # C2-Naht §10 H17


class Tontafel:
    """Zuordnung Ton ↔ Träger einer Tontafel (3 = Stand C2, 4 = C3.25) mit den gesperrten und den vergebbaren SR-Tönen.
    Felder: nr; ton_traeger (44,) Ton t → Trägerindex i; traeger_ton (44,) i → t; ton_k (44,) Ton t → Träger k; ton_bin
    (44,) Ton t → FFT-Platz; sr_nachbar (SR-Töne auf Nachbarträgern der Quittungstöne), sr_mitte (SR-Töne auf den
    Trägern |k| in mitte), sr_gesperrt = beide zusammen (aufsteigend), sr_frei (aufsteigend), sr_folge (die freien in
    der Reihenfolge der Vergabe = NGM_SR_FREI der MAC)"""

    def __init__(self, nr, ton_traeger, mitte=(), folge=None):
        self.nr = int(nr)
        self.ton_traeger = np.array(ton_traeger, dtype=np.int64)
        assert sorted(self.ton_traeger.tolist()) == list(range(NT)), "Tontafel %d ist keine Umordnung der 44 Träger" % nr
        self.traeger_ton = np.empty(NT, dtype=np.int64)
        self.traeger_ton[self.ton_traeger] = np.arange(NT)
        self.ton_k = TRAEGER[self.ton_traeger]
        self.ton_bin = BIN[self.ton_traeger]
        q_tr = set(int(self.ton_traeger[t]) for t in QUITT_TOENE)
        self.sr_nachbar = tuple(t for t in range(8, NT)
                                if any(int(self.ton_traeger[t]) in (int(NB_U[q]), int(NB_O[q])) for q in q_tr))
        self.sr_mitte = tuple(t for t in range(8, NT) if abs(int(self.ton_k[t])) in mitte)
        self.sr_gesperrt = tuple(sorted(set(self.sr_nachbar) | set(self.sr_mitte)))
        self.sr_frei = tuple(t for t in range(8, NT) if t not in self.sr_gesperrt)
        self.sr_folge = tuple(self.sr_frei if folge is None else folge)
        assert sorted(self.sr_folge) == list(self.sr_frei), "Vergabefolge der Tafel %d passt nicht zu den freien Tönen" % nr

    def abstand_quittung(self, t):
        """kleinster Abstand des Tons t zu einem Quittungsträger in FFT-Plätzen (über die Mitte: k = −1 ↔ +1 sind 2)"""
        return int(min(abs(int(self.ton_k[t]) - int(self.ton_k[q])) for q in QUITT_TOENE))


TON_TRAEGER4 = np.array([int(np.nonzero(TRAEGER == k)[0][0]) for k in TON_K4], dtype=np.int64)    # schlitz_ton4.hex
TAFEL3 = Tontafel(3, TON_TRAEGER, folge=SR_FOLGE3)
TAFEL4 = Tontafel(4, TON_TRAEGER4, mitte=MITTE4)
TRAEGER_TON4 = TAFEL4.traeger_ton
SR_GESPERRT4, SR_FREI4 = TAFEL4.sr_gesperrt, TAFEL4.sr_folge
_TAFELN = {3: TAFEL3, 4: TAFEL4}
assert TAFEL3.sr_gesperrt == SR_GESPERRT and TAFEL3.sr_frei == SR_FREI and (TAFEL3.traeger_ton == TRAEGER_TON).all()
assert SR_FREI4 == tuple(range(8, 30)) and SR_GESPERRT4 == tuple(range(30, NT)) and TAFEL4.sr_nachbar == tuple(range(30, 38))


def tontafel(tafel=3):
    """Schalter „Tafel 3 | 4“: 3 (Vorgabe, Stand C2 und Stufe 1 mit symtab_ng3), 4 (mit symtab_ng4) oder ein Objekt
    Tontafel → Tontafel"""
    if isinstance(tafel, Tontafel):
        return tafel
    assert int(tafel) in _TAFELN, "Tontafel %r gibt es nicht (3 oder 4)" % (tafel,)
    return _TAFELN[int(tafel)]


# ---------------------------------------------------------------------------------------------------- Grundrechnung
def lam(v):
    """E-T6: λ(v) ≈ 256·log2(v) für ganze v ≥ 0 (Feld), λ(0) = 0"""
    v = np.asarray(v, dtype=np.int64)
    assert v.size == 0 or (v.min() >= 0 and v.max() < (1 << 41))
    n = sf.bl(v)
    sh = n - 9
    q = np.where(sh >= 0, sf.rshr(v, np.maximum(sh, 0)), v << np.maximum(-sh, 0))
    ueb = q >= 512
    n = n + ueb
    q = np.where(ueb, 256, q)
    return np.where(v == 0, 0, 256 * (n - 1) + LOG2T[np.clip(q - 256, 0, 255)])


def schwelle_rel(x):
    """E-T9: Registerwert in 0,5 dB → Λ in 1/256 log2"""
    return (np.asarray(x, dtype=np.int64) * KDB + 128) >> 8


def schwelle_abs(c16):
    """E-T9: ΛC aus C16 (c = C16/16)"""
    return lam(np.asarray(c16, dtype=np.int64)) - 1024


# ---------------------------------------------------------------------------------------------------- Sender (UE)
def ton_zellen(maske, tafel=3):
    """S-T1/S-T2: maske (B, 44) bool je Ton t → Raster (Xr, Xi) (B, 64) s22.8; tafel = 3 | 4 (Tontafel, Vorgabe 3)"""
    maske = np.atleast_2d(np.asarray(maske, dtype=bool))
    B = maske.shape[0]
    n = maske.sum(1)
    assert n.max() <= N_TON_MAX, "mehr als %d Töne in einer Maske" % N_TON_MAX
    a = TON_AMP[n]
    Xr = np.zeros((B, NFFT), dtype=np.int64)
    Xr[:, tontafel(tafel).ton_bin] = np.where(maske, a[:, None], 0)
    assert np.abs(Xr).max() < (1 << (W_TZELLE - 1))
    return Xr, Xr.copy()


def datensymbol_zellen(rng, B, m=0):
    """Raster (B, 64) eines QPSK-Datensymbols (Pilotzeile m) wie schlitz_fest S1/S2 – Nachbarsymbol für T1"""
    tab = sf.mapper_tabelle(2)
    Xr = np.zeros((B, NFFT), dtype=np.int64)
    Xi = np.zeros((B, NFFT), dtype=np.int64)
    Xr[:, BIN[sf.DATEN_I]] = tab[rng.integers(0, 2, (B, sf.ND))]
    Xi[:, BIN[sf.DATEN_I]] = tab[rng.integers(0, 2, (B, sf.ND))]
    Xr[:, BIN[sf.PILOT_I]] = sf.PIL[m % sf.PIL.shape[0]][None, :] * EINHEIT
    return Xr, Xi


def referenz_zellen(B=1):
    """Raster (B, 64) des NG-Referenzsymbols (22 gerade Träger, schlitz_fest S2 Symbol 0)"""
    Xr = np.zeros((B, NFFT), dtype=np.int64)
    Xi = np.zeros((B, NFFT), dtype=np.int64)
    Xr[:, BIN[sf.GERADE_I]] = sf.REF_A * EINHEIT
    Xi[:, BIN[sf.GERADE_I]] = sf.REF_B * EINHEIT
    return Xr, Xi


def sende_symbole(perioden, tiefpass=True):
    """perioden: Liste von P Rastern (Xr, Xi) je (B, 64) oder None (leer) → dict(ifft (B, P, 64) ×2, w1 (B, 68P + 1) ×2,
    g33 (B, 68P + 33) ×2) mit schlitz_fest S3–S5"""
    B = max([p[0].shape[0] for p in perioden if p is not None] + [1])
    Xr = np.zeros((B, len(perioden), NFFT), dtype=np.int64)
    Xi = np.zeros((B, len(perioden), NFFT), dtype=np.int64)
    for j, p in enumerate(perioden):
        if p is not None:
            Xr[:, j], Xi[:, j] = p
    xr, xi = sf.Sender.ifft(Xr, Xi)
    vr, vi = sf.Sender.fenster(xr, xi)
    aus = dict(X_r=Xr, X_i=Xi, ifft_r=xr, ifft_i=xi, w1_i=vr, w1_q=vi)
    if tiefpass:
        aus["g33_i"], aus["g33_q"] = sf.Sender.tiefpass(vr, vi)
    return aus


TON_BEGINN_W1, TON_BEGINN_G33 = SYM, SYM + 16    # Beginn des Tonsymbols (Periode 1) im Strom von sende_ton


def sende_ton(maske, vor=None, nach=None, tiefpass=True, tafel=3):
    """Ein Tonsymbol im Sendeformat: Perioden [vor | Ton | nach] (vor/nach: Raster (Xr, Xi) oder None = leer, wie die
    leeren Symbole UL 29/31 neben T2) → dict von sende_symbole; Tonsymbol beginnt bei TON_BEGINN_W1 / TON_BEGINN_G33;
    tafel = 3 | 4 (Tontafel, Vorgabe 3)"""
    return sende_symbole([vor, ton_zellen(maske, tafel), nach], tiefpass)


def quittungsmaske(art, zugeteilt, ok, sr=False, sr_ton=None, t1=False):
    """Quittungsregel (Kopf; Vorschlag nach PE:92, 100-102): art "E" | "B" | "F"; zugeteilt, ok je Ressource q (Liste);
    t1 = True: nur q = 0, 1 (T1). → Maske (44,) bool"""
    m = np.zeros(NT, dtype=bool)
    qs = [q for q in range(2 if t1 else 4) if q < len(zugeteilt) and zugeteilt[q]]
    if art == "E":
        for q in qs:
            if ok[q]:
                m[2 * q] = True
        if sr:
            m[sr_ton] = True
        return m
    assert art in ("B", "F")
    if qs and all(ok[q] for q in qs):
        m[2 * qs[0] + (1 if sr else 0)] = True
    elif sr:
        m[sr_ton] = True
    return m


# ---------------------------------------------------------------------------------------------------- Empfänger (BS)
def lade_ton(sr, si, ende):
    """E-T1: hnap_rx_load mit job_norm = 1, job_mix_en = 0: Fenster ende − 63 … ende → (yr, yi (B, 64), e_t (B,))"""
    t = int(ende) - (NFFT - 1) + np.arange(NFFT)
    assert t.min() >= 0 and t.max() < sr.shape[1], "Fenster liegt nicht im Abtaststrom"
    ri = np.asarray(sr, dtype=np.int64)[:, t]
    rq = np.asarray(si, dtype=np.int64)[:, t]
    e = np.maximum(0, sf.E_MAX - sf.bl(np.bitwise_or.reduce(np.abs(ri) | np.abs(rq), axis=1)))
    return ri << e[:, None], rq << e[:, None], e


def traeger_energie(Xr, Xi):
    """E-T2/E-T3: FFT-Ausgang (B, 64) s24 → Y (B, 44) s18 und E (B, 44) u36"""
    Yr = sf.sat(sf.rshr(Xr[:, BIN], SH_T), W_T)
    Yi = sf.sat(sf.rshr(Xi[:, BIN], SH_T), W_T)
    return Yr, Yi, Yr * Yr + Yi * Yi


def bezug_ref(sr, si, n0, mit_pg=False):
    """PU (u40) und e_ref einer UL-Referenz bitgleich zu ng_ref_est R1–R5 mit Kontext n = 0 (schlitz_fest.empfange:
    Rohfenster mit Δθ = 0, Hälftenkorrelation, Δθ = p_c << 9, Fenster gemischt, FFT, Y0 = sat18(rshr(X0, 2)));
    mit_pg = True: zusätzlich PG = Σ_gerade |Y0|² (mess_pg) als dritter Wert"""
    sr = np.asarray(sr, dtype=np.int64)
    si = np.asarray(si, dtype=np.int64)
    B = sr.shape[0]
    rr, ri, _ = sf.lade(sr, si, n0, [0], np.zeros(B, dtype=np.int64))
    rr, ri = rr[:, 0], ri[:, 0]
    cr, ci = sf.cmulk(rr[:, 32:], ri[:, 32:], rr[:, :32], ri[:, :32])
    p_c, _ = sf.v_vek(*sf.mant24(cr.sum(1), ci.sum(1)))
    dtheta = sf.wrap(p_c << 9, 32)
    yi, yq, e = sf.lade(sr, si, n0, [0], dtheta)
    Xr, Xi = sf.v_fft64(yi[:, 0], yq[:, 0])
    Y0r = sf.sat(sf.rshr(Xr[:, BIN], sf.FEST.sh_y), sf.FEST.w_y)
    Y0i = sf.sat(sf.rshr(Xi[:, BIN], sf.FEST.sh_y), sf.FEST.w_y)
    U, G = sf.UNGERADE_I, sf.GERADE_I
    PU = (Y0r[:, U] ** 2 + Y0i[:, U] ** 2).sum(1)
    if mit_pg:
        return PU, e[:, 0], (Y0r[:, G] ** 2 + Y0i[:, G] ** 2).sum(1)
    return PU, e[:, 0]


def rauschwort(PU, e_ref):
    """E-T4: (PU u40, e_ref) → (m u16, F s7)"""
    PU = np.asarray(PU, dtype=np.int64)
    assert PU.min() >= 0 and PU.max() < (1 << 40)
    x = np.maximum(0, sf.bl(PU) - 16)
    return PU >> x, x - 2 * np.asarray(e_ref, dtype=np.int64)


def annahme(PG, e_ref, NS, Fmax, gueltig):
    """E-T4 Annahme einer Referenz gegen den Ring vor dem Einfügen: Ring leer oder
    λ(PG) − 512·e_ref ≥ λ(NS) + 256·F_max − 512   (PG ≥ 2 × Rauschen von 22 Zellen nach dem Ring)"""
    e_ref = np.asarray(e_ref, dtype=np.int64)
    return ~np.asarray(gueltig, dtype=bool) | (lam(PG) - 512 * e_ref >= lam(NS) + 256 * np.asarray(Fmax) - 512)


LOG2T_L = [int(v) for v in LOG2T]


def lam1(v):
    """λ(v) für eine Python-Zahl (wie lam, schnell für Schleifen)"""
    v = int(v)
    if v <= 0:
        return 0
    n = v.bit_length()
    sh = n - 9
    q = ((v + (1 << (sh - 1))) >> sh) if sh > 0 else (v << -sh)
    if q >= 512:
        n, q = n + 1, 256
    return 256 * (n - 1) + LOG2T_L[q - 256]



# ---------------------------------------------------------------------------------------------------- Ring, Regel 2
RING_REGEL_VORGABE = 1                            # 1 = E-T4 (Stand C2), 2 = E-T11 … E-T13 (C3.25, ab Stufe 2 von C3)
D_OS = 512                                        # E-T11: λ(PG) − λ(PU) < 512 (PG < 4·PU): Referenz ohne Signal
D_STARK = 2304                                    # E-T11: λ(PG) − λ(PU) ≥ 2304 (PG ≥ 512·PU, 27,1 dB): starke Referenz
N_STARK = 128                                     # E-T12: so viele starke Referenzen in Folge erzwingen den Neubeginn
KOS = 8                                           # E-T13: Zuschlag je Ringplatz ohne Signal (8 Plätze: 64 = +0,75 dB)
KM_RING = (0, 60, 45, 32, 21, 13, 7, 3, 0)        # E-T13: Zuschlag bei n = 0 … 8 verschiedenen Referenzen im Ring
KL_NORMAL, KL_OHNE, KL_STARK = 0, 1, 2
KM_RING_A = np.array(KM_RING, dtype=np.int64)


def klasse(PU, PG):
    """E-T11: Klasse einer Referenz aus d = λ(PG) − λ(PU): 1 ohne Signal (d < D_OS), 2 stark (d ≥ D_STARK), sonst 0"""
    d = lam(PG) - lam(PU)
    return np.where(d < D_OS, KL_OHNE, np.where(d >= D_STARK, KL_STARK, KL_NORMAL))


def km_soll(n):
    """Rechenweg zu KM_RING[n] (E-T13): Ring nach einem Neubeginn mit n verschiedenen Referenzen = 9 − n Plätze der
    ersten und je einer der n − 1 folgenden; M_eff = 22·64/((9 − n)² + n − 1) Rauschzellen; Zuschlag so, dass P_FA der
    Gamma-Rechnung gleich dem des vollen Rings bleibt: c_n = M_eff·((1 + c/176)^(176/M_eff) − 1), KM = 256·log2(c_n/c)"""
    c = C16_VORGABE / 16.0
    meff = 22.0 * 64.0 / ((9 - n) ** 2 + n - 1)
    cn = meff * ((1.0 + c / M_RAUSCH) ** (M_RAUSCH / meff) - 1.0)
    return 256.0 * math.log2(cn / c)


def ring_folge2(PU, e_ref, PG, start=None, n_stark=N_STARK):
    """E-T11/E-T12 für EINE Verbindung über eine Folge von R Referenzen (sequentiell, Python-Zahlen) → dict: m, F, os,
    H (R, 8) (Ring nach jeder Referenz, Platz 0 = neuestes; H = Index der Referenz je Platz), n, an, kl, art, zs, neub
    (R,) (n = verschiedene Referenzen seit dem Neubeginn, an = aufgenommen, kl = Klasse, art = 1 Ring aus starken
    Referenzen, zs = Zähler abgelehnter starker Referenzen, neub = Neubeginn mit dieser Referenz).
    start = dict(m, F, os, H, n, art, zs) als Anfangszustand (Vorgabe: leer)"""
    R = len(PU)
    aus = dict(m=np.zeros((R, N_REF), dtype=np.int64), F=np.zeros((R, N_REF), dtype=np.int64),
               os=np.zeros((R, N_REF), dtype=bool), H=np.zeros((R, N_REF), dtype=np.int64),
               n=np.zeros(R, dtype=np.int64), an=np.zeros(R, dtype=bool), kl=np.zeros(R, dtype=np.int64),
               art=np.zeros(R, dtype=np.int64), zs=np.zeros(R, dtype=np.int64), neub=np.zeros(R, dtype=bool))
    if start is None:
        m, F, o, h, n, art, zs = [0] * N_REF, [0] * N_REF, [False] * N_REF, [0] * N_REF, 0, 0, 0
    else:
        m, F, o, h = ([int(v) for v in start["m"]], [int(v) for v in start["F"]], [bool(v) for v in start["os"]],
                      [int(v) for v in start["H"]])
        n, art, zs = int(start["n"]), int(start["art"]), int(start["zs"])
    for r in range(R):
        pu, ee, pg = int(PU[r]), int(e_ref[r]), int(PG[r])
        d = lam1(pg) - lam1(pu)
        kl = KL_OHNE if d < D_OS else (KL_STARK if d >= D_STARK else KL_NORMAL)
        stark = kl == KL_STARK
        erzw = stark and n > 0 and art == 0 and zs + 1 >= n_stark
        an = n == 0 or not stark or art == 1 or erzw
        neub = n == 0 or (not stark and art == 1) or erzw
        if an:
            x = max(0, pu.bit_length() - 16)
            mm, ff, oo = pu >> x, x - 2 * ee, kl == KL_OHNE
            if neub:
                m, F, o, h = [mm] * N_REF, [ff] * N_REF, [oo] * N_REF, [r] * N_REF
                n, art = 1, int(stark)
            else:
                m, F, o, h = [mm] + m[:-1], [ff] + F[:-1], [oo] + o[:-1], [r] + h[:-1]
                n = min(n + 1, N_REF)
            zs = 0
        else:
            zs = min(zs + 1, 255)
        for k_, v in (("m", m), ("F", F), ("os", o), ("H", h), ("n", n), ("an", an), ("kl", kl), ("art", art), ("zs", zs),
                      ("neub", neub and an)):
            aus[k_][r] = v
    return aus


def ring_folge(PU, e_ref, PG, regel=True, start=None):
    """E-T4/E-T5 für EINE Verbindung über eine Folge von R Referenzen (sequentiell, Python-Zahlen): Zustand des Rings
    nach jeder Referenz → (m (R, 8), F (R, 8), n (R,), angenommen (R,), Herkunft (R, 8) = Index der Referenz je Platz).
    start = (m, F, n, Herkunft) als Anfangszustand (Vorgabe: leer)"""
    R = len(PU)
    M = np.zeros((R, N_REF), dtype=np.int64)
    FF = np.zeros((R, N_REF), dtype=np.int64)
    H = np.zeros((R, N_REF), dtype=np.int64)
    N = np.zeros(R, dtype=np.int64)
    AN = np.zeros(R, dtype=bool)
    if start is None:
        m, F, n, h = [0] * N_REF, [0] * N_REF, 0, [0] * N_REF
    else:
        m, F, n, h = [int(v) for v in start[0]], [int(v) for v in start[1]], int(start[2]), [int(v) for v in start[3]]
    for r in range(R):
        pu, ee, pg = int(PU[r]), int(e_ref[r]), int(PG[r])
        ok = True
        if regel == "pu2":                                # verworfene Regel PG ≥ 2·PU (nur Vergleich, ton_messung Teil A)
            ok = pg >= 2 * pu
        elif regel and n > 0:
            fm = max(F)
            ns = sum(mk >> min(fm - fk, 31) for mk, fk in zip(m, F))
            ok = lam1(pg) - 512 * ee >= lam1(ns) + 256 * fm - 512
        if ok:
            x = max(0, pu.bit_length() - 16)
            mm, ff = pu >> x, x - 2 * ee
            if n == 0:
                m, F, h = [mm] * N_REF, [ff] * N_REF, [r] * N_REF
            else:
                m, F, h = [mm] + m[:-1], [ff] + F[:-1], [r] + h[:-1]
            n = min(n + 1, N_REF)
        M[r], FF[r], H[r], N[r], AN[r] = m, F, h, n, ok
    return M, FF, N, AN, H


class Rauschbezug:
    """E-T4/E-T5: Ring der letzten 8 Rauschworte, B Verbindungen nebeneinander (Platz 0 = neuestes).
    regel = 1 (Vorgabe, Stand C2): Annahme nach E-T4. regel = 2 (C3.25): Klassen und Aufnahme nach E-T11/E-T12, Zuschlag
    nach E-T13 (korrektur()); dann zusätzlich os (B, 8) Platz ohne Signal, art (B,) 1 = Ring aus starken Referenzen,
    zs (B,) abgelehnte starke Referenzen in Folge; n zählt die verschiedenen Referenzen seit dem Neubeginn."""

    def __init__(self, B, regel=RING_REGEL_VORGABE, n_stark=N_STARK):
        assert regel in (1, 2)
        self.m = np.zeros((B, N_REF), dtype=np.int64)
        self.F = np.zeros((B, N_REF), dtype=np.int64)
        self.n = np.zeros(B, dtype=np.int64)          # Zahl der Referenzen seit dem Rücksetzen, sättigt bei 8
        self.regel = regel
        self.n_stark = int(n_stark)
        self.os = np.zeros((B, N_REF), dtype=bool)
        self.art = np.zeros(B, dtype=np.int64)
        self.zs = np.zeros(B, dtype=np.int64)
        self.kl = np.zeros(B, dtype=np.int64)         # Klasse der zuletzt angebotenen Referenz (nur Regel 2)

    def _neu2(self, PU, e_ref, PG):
        """Regel 2 (E-T11, E-T12): eine Referenz je Verbindung → aufgenommen (B,)"""
        assert PG is not None, "Regel 2 braucht PG"
        m, F = rauschwort(PU, e_ref)
        kl = klasse(PU, PG)
        stark = kl == KL_STARK
        leer = self.n == 0
        erzw = stark & ~leer & (self.art == 0) & (self.zs + 1 >= self.n_stark)
        an = leer | ~stark | (self.art == 1) | erzw
        neub = leer | (~stark & (self.art == 1)) | erzw
        o = kl == KL_OHNE
        f8, a8 = (an & neub)[:, None], (an & ~neub)[:, None]

        def schieb(alt, neu_):
            neu_ = np.broadcast_to(neu_[:, None], alt.shape)
            return np.where(f8, neu_, np.where(a8, np.concatenate([neu_[:, :1], alt[:, :-1]], axis=1), alt))
        self.m, self.F, self.os = schieb(self.m, m), schieb(self.F, F), schieb(self.os, o)
        self.art = np.where(an & neub, stark.astype(np.int64), self.art)
        self.n = np.where(an, np.where(neub, 1, np.minimum(self.n + 1, N_REF)), self.n)
        self.zs = np.where(an, 0, np.minimum(self.zs + 1, 255))
        self.kl = kl
        return an

    def korrektur(self):
        """E-T13: Zuschlag zu λ(NS) je Verbindung (B,): Regel 1 immer 0; Regel 2 KOS·(Plätze ohne Signal) + KM_RING[n]"""
        if self.regel != 2:
            return np.zeros(self.n.shape, dtype=np.int64)
        return KOS * self.os.sum(1).astype(np.int64) + KM_RING_A[self.n]

    def neu(self, PU, e_ref, PG=None):
        """eine Referenz je Verbindung; PG gegeben: Annahme nach E-T4 gegen den Ring, sonst jede (ohne Regel);
        mit regel = 2 Aufnahme nach E-T11/E-T12 (PG ist dann Pflicht)"""
        if self.regel == 2:
            return self._neu2(np.asarray(PU, dtype=np.int64), e_ref, np.asarray(PG, dtype=np.int64))
        m, F = rauschwort(PU, e_ref)
        if PG is None:
            an = np.ones(m.shape, dtype=bool)
        else:
            NS, Fmax, gl = self.summe()
            an = annahme(PG, e_ref, NS, Fmax, gl)
        erst = (self.n == 0)[:, None]
        nm = np.where(erst, m[:, None], np.concatenate([m[:, None], self.m[:, :-1]], axis=1))
        nF = np.where(erst, F[:, None], np.concatenate([F[:, None], self.F[:, :-1]], axis=1))
        self.m = np.where(an[:, None], nm, self.m)
        self.F = np.where(an[:, None], nF, self.F)
        self.n = np.where(an, np.minimum(self.n + 1, N_REF), self.n)
        return an

    def summe(self):
        Fmax = self.F.max(1)
        d = np.minimum(Fmax[:, None] - self.F, 31)
        NS = (self.m >> d).sum(1)
        return NS, Fmax, self.n > 0

    @staticmethod
    def aus_ring(m, F, n, os=None, regel=1):
        """Bezug aus einem fertigen Ring (B, 8) (z. B. gleitende Ringe der Messung); mit regel = 2 dazu os (B, 8)"""
        b = Rauschbezug(m.shape[0], regel)
        b.m, b.F, b.n = np.asarray(m, dtype=np.int64), np.asarray(F, dtype=np.int64), np.asarray(n, dtype=np.int64)
        if os is not None:
            b.os = np.asarray(os, dtype=bool)
        return b


def erkenne(E, e_t, NS, Fmax, gueltig, c16=C16_VORGABE, xn=XN_VORGABE, xm=XM_VORGABE, tafel=3, lkorr=0):
    """E-T7 … E-T10. E (B, 44) u36 je Träger, e_t (B,), NS, Fmax, gueltig (B,) aus Rauschbezug.summe();
    Register als Zahlen (oder (B,)). → dict mit ERKENNE_FELDER; Felder je Träger (B, 44) außer maske/pegel (je Ton).
    tafel = 3 | 4 (Tontafel für Maske und Pegel, Vorgabe 3); lkorr = Zuschlag zu λ(NS) nach E-T13 (Zahl oder (B,),
    Rauschbezug.korrektur(); Vorgabe 0 = Regel 1); Feld lns = λ(NS) + lkorr (Register lns_r des RTL)"""
    E = np.asarray(E, dtype=np.int64)
    B = E.shape[0]
    assert E.min() >= 0 and E.max() < (1 << W_E)
    e_t = np.asarray(e_t, dtype=np.int64)
    gueltig = np.broadcast_to(np.asarray(gueltig, dtype=bool), (B,))
    lns = lam(NS) + np.broadcast_to(np.asarray(lkorr, dtype=np.int64), (B,))
    nu_roh = lns + 256 * (Fmax + 2 * e_t) - KN
    nu = np.maximum(nu_roh, NU_MIN)
    lam_e = lam(E)
    delta = lam_e - nu[:, None]
    z = np.zeros((B, 1), dtype=np.int64)
    Ez = np.concatenate([E, z], axis=1)                                     # Platz 44 = fehlender Nachbar (0)
    sn = Ez[:, NB_U] + Ez[:, NB_O]
    lam_sn = lam(sn)
    lam_max = lam_e.max(1)
    LC = np.broadcast_to(schwelle_abs(c16), (B,))
    LN = np.broadcast_to(schwelle_rel(xn), (B,))
    LM = np.broadcast_to(schwelle_rel(xm), (B,))
    A = delta > LC[:, None]
    N = (sn == 0) | (lam_e + LN[:, None] >= lam_sn)
    M = lam_e + LM[:, None] >= lam_max[:, None]
    erk = gueltig[:, None] & A & N & M
    tt = tontafel(tafel).ton_traeger
    maske = erk[:, tt]
    pegel = np.where(gueltig[:, None], np.clip((delta[:, tt] * KP + (1 << 15)) >> 16, 0, 255), 0)
    nu0 = lns + 256 * Fmax - KN
    RB = np.where(gueltig, np.clip(nu0 + 1024 + 32768, 1, 65535), 0)
    paket = np.zeros((B, 52), dtype=np.int64)
    for t in range(NT):
        paket[:, t >> 3] |= maske[:, t].astype(np.int64) << (t & 7)
    paket[:, 6:50] = pegel
    paket[:, 50] = RB & 0xFF
    paket[:, 51] = RB >> 8
    return dict(lam_e=lam_e, sn=sn, lam_sn=lam_sn, nu_roh=nu_roh, nu=nu, delta=delta, lam_max=lam_max, LC=LC, LN=LN,
                LM=LM, A=A, N=N, M=M, erkannt=erk, maske=maske, pegel=pegel, RB=RB, paket=paket, lns=lns)


def empfange_ton(sr, si, ende, bezug, c16=C16_VORGABE, xn=XN_VORGABE, xm=XM_VORGABE, tafel=3):
    """E-T1 … E-T10: Abtaststrom (B, L) s16, ende = letzter Fensterwert (b + 65), bezug = Rauschbezug → dict (alle
    Zwischenwerte: roh_i/q, e_t, X_r/X_i, Y_r/Y_i, E, NS, Fmax, gueltig und ERKENNE_FELDER). tafel = 3 | 4 (Tontafel,
    Vorgabe 3); die Regel des Rings (1 | 2) trägt der Rauschbezug selbst (Zuschlag E-T13 über bezug.korrektur())"""
    yr, yi, e_t = lade_ton(sr, si, ende)
    Xr, Xi = sf.v_fft64(yr, yi)
    Yr, Yi, E = traeger_energie(Xr, Xi)
    NS, Fmax, gueltig = bezug.summe()
    Z = erkenne(E, e_t, NS, Fmax, gueltig, c16, xn, xm, tafel, bezug.korrektur())
    Z.update(roh_i=yr >> e_t[:, None], roh_q=yi >> e_t[:, None], e_t=e_t, X_r=Xr, X_i=Xi, Y_r=Yr, Y_i=Yi, E=E, NS=NS,
             Fmax=Fmax, gueltig=gueltig)
    return Z


# ---------------------------------------------------------------------------------------------------- Gleitkomma-Bezug
def gleit_energie(z, ende):
    """z (B, L) komplex (s16-Einheiten) → E (B, 44) = |FFT|² ohne Normierung"""
    X = np.fft.fft(z[:, int(ende) - NFFT + 1:int(ende) + 1], axis=1)
    return np.abs(X[:, BIN]) ** 2


def gleit_bezug(z, n0):
    """Σ_ungerade |X|² einer Referenz (Ablage aus der Hälftenkorrelation herausgedreht), z (B, L) komplex"""
    w = z[:, n0 + CP - RUECK:n0 + CP - RUECK + NFFT]
    c = np.sum(w[:, 32:] * np.conj(w[:, :32]), axis=1)
    eps = np.angle(c) / (2 * np.pi * 32)
    w = w * np.exp(-2j * np.pi * eps[:, None] * np.arange(NFFT)[None, :])
    X = np.fft.fft(w, axis=1)
    return (np.abs(X[:, BIN[sf.UNGERADE_I]]) ** 2).sum(1)


def gleit_erkenne(E, nsum, c16=C16_VORGABE, xn=XN_VORGABE, xm=XM_VORGABE):
    """E (B, 44), nsum (B,) = Summe über 8 Referenzen von gleit_bezug → dict(A, N, M, erkannt, delta_db)"""
    n0 = np.asarray(nsum, dtype=np.float64) / M_RAUSCH
    c = np.asarray(c16, dtype=np.float64) / 16.0
    Ez = np.concatenate([E, np.zeros((E.shape[0], 1))], axis=1)
    sn = Ez[:, NB_U] + Ez[:, NB_O]
    A = E > np.reshape(c * n0, (-1, 1))
    N = (sn == 0) | (E >= 10 ** (-np.asarray(xn, dtype=np.float64) / 20.0) * sn)
    M = E >= 10 ** (-np.asarray(xm, dtype=np.float64) / 20.0) * E.max(1, keepdims=True)
    with np.errstate(divide="ignore"):
        ddb = 10 * np.log10(np.maximum(E, 1e-300) / np.maximum(n0, 1e-300)[:, None])
    return dict(A=A, N=N, M=M, erkannt=A & N & M, delta_db=ddb, n0=n0)


# ---------------------------------------------------------------------------------------------------- Kanal
RAND = 16                                         # leere Abtastwerte vor und hinter den Sendewellen (Versatz bis ±8)
L_WELLE = 3 * SYM + 1 + 32                        # 237: Perioden [vor | Symbol | nach] nach G33
L_STROM = L_WELLE + 2 * RAND                      # 269
B_SYM = RAND + TON_BEGINN_G33                     # 100: erster Wert der Schutzzeit des Ton- bzw. REF-Symbols im Strom
ENDE = B_SYM + CP - RUECK + NFFT - 1              # 165: letzter Fensterwert des Tonsymbols (job_end)
SCHWUND = (0.76, 0.21, 2.44, 0.056, -1.73)        # Strecke vom 2026-11-27 wie steuer.SCHWUND (m2_system.py:25-27)


def welle_ton(maske, vor=None, nach=None, tafel=3):
    """Sendewelle eines Tonsymbols (B, 237) komplex, geteilt durch AUSSTEUERUNG (Effektivwert 1), mit G33;
    tafel = 3 | 4 (Tontafel, Vorgabe 3)"""
    m = np.asarray(maske, dtype=bool)
    w = sende_ton(m[None] if m.ndim == 1 else m, vor, nach, tafel=tafel)
    return (w["g33_i"] + 1j * w["g33_q"]) / float(sf.AUSSTEUERUNG)


def welle_ref(rng, K):
    """K Sendewellen (K, 237): leer | REF | QPSK-Datensymbol (zufällig) – Referenzsymbol eines UL-Schlitzes"""
    w = sende_symbole([None, referenz_zellen(K), datensymbol_zellen(rng, K, 0)])
    return (w["g33_i"] + 1j * w["g33_q"]) / float(sf.AUSSTEUERUNG)


def welle_daten(rng, K):
    """K Sendewellen (K, 237): letztes Datensymbol von U0 (UL 13) | leer (T1) | REF von U1 (UL 15) – ein fremder
    UL-Sender neben T1 (Plan §1.1), der im Tonsymbol selbst nichts sendet"""
    w = sende_symbole([datensymbol_zellen(rng, K, 12), None, referenz_zellen(K)])
    return (w["g33_i"] + 1j * w["g33_q"]) / float(sf.AUSSTEUERUNG)


def agc(pegel_db, es_db, rms=4096.0):
    """Verstärkung der BS (fest je Versuch): Nennleistung aller Sender (je Pegel, Leistung 1 bei 0 dB) + Rauschen →
    Effektivwert rms in s16-Einheiten. pegel_db: Liste von Zahlen oder (B,)-Feldern → Zahl bzw. (B,)"""
    sig2 = 10 ** (-es_db / 10.0) * NFFT / float(NT)
    p = sig2
    for q in pegel_db:
        p = p + 10 ** (np.asarray(q, dtype=np.float64) / 10.0)
    return rms / np.sqrt(p)


def kanal(teile, es_db, rng, B, g):
    """Mehrsender-Kanal. teile: Liste dict(w (K, 237) komplex, idx (B,) Variante (Vorgabe 0), an (B,) bool (Vorgabe
    alle), pegel_db, cfo_hz, versatz (ganze Abtastwerte, positiv = später), schwund_hz – je Zahl oder (B,)). Jeder Teil:
    verschobene Welle × 10^(pegel/20) × e^{j(2π·cfo·t/FS + φ)} (φ zufällig) × Schwund (SCHWUND mit Zufallsphase, wie
    steuer.kanal). Rauschen: Es/N0 je Datenzelle es_db zum Pegel 0 dB. g: Verstärkung (Zahl oder (B,)).
    C3.25, nur wenn der Schlüssel im Teil steht (sonst unveränderte Zufallsfolge): evm_db = Eigenrauschen des Senders,
    weißes Rauschen mit der Leistung des Teils + evm_db je Datenzelle, nur dort, wo der Sender sendet (LP3: EVM_LP3_DB).
    Schlüssel buckel im ersten Argument gibt es nicht – farbiges Empfängerrauschen fügt rausch_buckel() hinzu.
    → (sr, si) s16 (B, L_STROM) = clip(round(g·z)), z komplex (B, L_STROM)"""
    t = np.arange(L_STROM)
    sig2 = 10 ** (-es_db / 10.0) * NFFT / float(NT)
    z = math.sqrt(sig2 / 2) * (rng.standard_normal((B, L_STROM)) + 1j * rng.standard_normal((B, L_STROM)))
    for tl in teile:
        w = np.atleast_2d(tl["w"])
        idx = np.broadcast_to(np.asarray(tl.get("idx", 0), dtype=np.int64), (B,))
        x = np.zeros((B, L_STROM), dtype=np.complex128)
        x[:, RAND:RAND + w.shape[1]] = w[idx]
        v = np.broadcast_to(np.asarray(tl.get("versatz", 0), dtype=np.int64), (B,))
        for vv in np.unique(v):
            if vv:
                sel = v == vv
                x[sel] = np.roll(x[sel], int(vv), axis=1)
        a = 10 ** (np.asarray(tl.get("pegel_db", 0.0), dtype=np.float64) / 20.0)
        an = tl.get("an")
        if an is not None:
            a = a * np.asarray(an, dtype=np.float64)
        cfo = np.reshape(np.asarray(tl.get("cfo_hz", 0.0), dtype=np.float64), (-1, 1))
        x *= np.reshape(a, (-1, 1)) * np.exp(2j * np.pi * (cfo / FS * t[None, :] + rng.random((B, 1))))
        if tl.get("evm_db") is not None:
            se = np.reshape(a, (-1, 1)) * math.sqrt(10 ** (float(tl["evm_db"]) / 10.0) * NFFT / float(NT) / 2)
            x += np.where(x != 0, se * (rng.standard_normal((B, L_STROM)) + 1j * rng.standard_normal((B, L_STROM))), 0)
        fd = np.reshape(np.asarray(tl.get("schwund_hz", 0.0), dtype=np.float64), (-1, 1))
        if np.any(fd != 0):
            a1, am1, pm1, am2, pm2 = SCHWUND
            p = 2 * np.pi * fd / FS * t[None, :] + 2 * np.pi * rng.random((B, 1))
            gs = (1 + a1 * np.exp(1j * p) + am1 * np.exp(1j * (pm1 - p)) + am2 * np.exp(1j * (pm2 - 2 * p)))
            gs /= math.sqrt(1 + a1 * a1 + am1 * am1 + am2 * am2)
            x *= np.where(fd != 0, gs, 1.0)
        z += x
    gz = z * np.reshape(np.asarray(g, dtype=np.float64), (-1, 1))
    return (np.clip(np.round(gz.real), -32768, 32767).astype(np.int64),
            np.clip(np.round(gz.imag), -32768, 32767).astype(np.int64), z)


EVM_LP3_DB = -33.8                                # Eigenrauschen des starken Senders in LP3 (Kopf E-T11, Rechenweg)
BUCKEL_LP3 = {1: 2.93, 2: 2.05, 3: 1.46, 4: 1.34, 5: 1.25, 6: 1.21}    # Rauschfaktor m je |k| (Kopf „Tafel 4“)


def rausch_buckel(rng, B, es_db, g, buckel=BUCKEL_LP3):
    """Zusatzrauschen des Empfängers um die Bandmitte (LP3 Befund 1) als s16-Feld (B, L_STROM) ×2 zum Addieren auf
    (sr, si) von kanal(): farbiges Rauschen, dessen Leistung auf dem FFT-Platz k (m_|k| − 1)-mal die des weißen
    Rauschens ist (Es/N0 es_db, Verstärkung g) – weißes Rauschen der Länge L_STROM, im Frequenzbereich je Stützstelle
    mit √(m − 1) des nächsten FFT-Platzes gewichtet (|k| nicht in buckel: 0). → (dr, di) gerundet"""
    sig2 = 10 ** (-es_db / 10.0) * NFFT / float(NT)
    w = math.sqrt(sig2 / 2) * (rng.standard_normal((B, L_STROM)) + 1j * rng.standard_normal((B, L_STROM)))
    kf = np.fft.fftfreq(L_STROM) * NFFT                                # Frequenz je Stützstelle in FFT-Plätzen
    kn = np.rint(kf).astype(np.int64)
    gew = np.array([math.sqrt(max(buckel.get(abs(int(k)), 1.0) - 1.0, 0.0)) for k in kn])
    z = np.fft.ifft(np.fft.fft(w, axis=1) * gew[None, :], axis=1) * np.reshape(np.asarray(g, dtype=np.float64), (-1, 1))
    return np.round(z.real).astype(np.int64), np.round(z.imag).astype(np.int64)


def bezug_gleitend(rng, B, es_db, g, ref=None, pg_regel=True, wr=None, gleit=True, vorlauf=None, regel=1):
    """Rauschbezug für B aufeinanderfolgende Tonsymbole aus B + 7 Referenzen: Symbol j sieht wie im Betrieb den Ring
    nach Referenz j + 7 (E-T4: Annahme gegen den Ring, erste angenommene füllt alle Plätze). ref = None: Referenzfenster
    nur Rauschen (UE hat nicht gesendet); sonst dict(pegel_db, cfo_hz (Betrag, Vorzeichen zufällig), versatz,
    schwund_hz). g Zahl (gleiche Verstärkung wie das Tonsymbol). pg_regel: True = Annahme gegen den Ring (E-T4),
    False = jede Referenz zählt (Plan wörtlich), "pu2" = verworfene Regel PG ≥ 2·PU (nur zum Vergleich).
    vorlauf = dict wie ref: der Ring ist vorher mit 8 Referenzen dieses Senders gefüllt.
    regel = 2 (C3.25): Ring nach E-T11 … E-T13 statt E-T4 (pg_regel ist dann ohne Wirkung); ref/vorlauf dürfen evm_db
    tragen (Eigenrauschen des Senders, kanal()).
    → (Rauschbezug, nsum gleit (B,) oder None, Anteil angenommener Referenzen)"""
    def refs(spez, R):
        teile = []
        if spez is not None:
            w = welle_ref(rng, 16) if wr is None else wr
            teile = [dict(w=w, idx=rng.integers(0, w.shape[0], R), pegel_db=spez.get("pegel_db", 0.0),
                          cfo_hz=spez.get("cfo_hz", 0.0) * rng.choice([-1.0, 1.0], R), versatz=spez.get("versatz", 0),
                          schwund_hz=spez.get("schwund_hz", 0.0))]
            if spez.get("evm_db") is not None:
                teile[0]["evm_db"] = spez["evm_db"]
        rr, ri, _ = kanal(teile, es_db, rng, R, g)
        PU, e, PG = bezug_ref(rr, ri, B_SYM, mit_pg=True)
        return PU, e, PG, (gleit_bezug(rr + 1j * ri, B_SYM) if gleit else np.zeros(R))

    R = B + N_REF - 1
    PU, e, PG, nf = refs(ref, R)
    start = None
    if regel == 2:
        if vorlauf is not None:
            vPU, ve, vPG, vnf = refs(vorlauf, N_REF)
            v2 = ring_folge2(vPU, ve, vPG)
            start = dict(m=v2["m"][-1], F=v2["F"][-1], os=v2["os"][-1], H=v2["H"][-1] - N_REF, n=v2["n"][-1],
                         art=v2["art"][-1], zs=v2["zs"][-1])
            nf = np.concatenate([vnf, nf])
        r2 = ring_folge2(PU, e, PG, start)
        sl = slice(N_REF - 1, R)
        bez = Rauschbezug.aus_ring(r2["m"][sl], r2["F"][sl], r2["n"][sl], r2["os"][sl], regel=2)
        nsum = nf[r2["H"][sl] + (N_REF if vorlauf is not None else 0)].sum(1) if gleit else None
        return bez, nsum, float(r2["an"].mean())
    if vorlauf is not None:
        vPU, ve, vPG, vnf = refs(vorlauf, N_REF)
        vM, vF, vN, _, vH = ring_folge(vPU, ve, vPG, pg_regel)
        start = (vM[-1], vF[-1], vN[-1], vH[-1] - N_REF)                     # Herkunft < 0: Vorlauf
        nf = np.concatenate([vnf, nf])
    M, FF, N, AN, H = ring_folge(PU, e, PG, pg_regel, start)
    sl = slice(N_REF - 1, R)
    bez = Rauschbezug.aus_ring(M[sl], FF[sl], N[sl])
    nsum = nf[H[sl] + (N_REF if vorlauf is not None else 0)].sum(1) if gleit else None
    return bez, nsum, float(AN.mean())


# ---------------------------------------------------------------------------------------------------- Prüfvektoren
def pruefvektoren(start=1, zahl=0):
    """Fälle für den RTL-Prüfstand (feste Startwerte): Liste von dict mit Eingängen (strom, ende, Referenzfolge,
    Register, Sendermaske) und allen erwarteten Werten von Sender und Erkenner"""
    faelle = []
    rng = np.random.default_rng(20261128 + start)
    wr = welle_ref(rng, 8)

    def fall(name, sender, es_db, refs=8, ref_es=10.0, ref_cfo=30.0, c16=C16_VORGABE, xn=XN_VORGABE, xm=XM_VORGABE,
             strom=None, ref_feld=None, tx=None, ref_g=4096.0):
        if strom is None:
            teile = [dict(w=welle_ton(s["maske"]), pegel_db=s.get("pegel_db", 0.0), cfo_hz=s.get("cfo_hz", 0.0),
                          versatz=s.get("versatz", 0)) for s in sender]
            g = float(agc([s.get("pegel_db", 0.0) for s in sender], es_db))
            sr_, si_, _ = kanal(teile, es_db, rng, 1, g)
        else:
            (sr_, si_), g = strom, ref_g
        folge = []
        if ref_feld is not None:
            folge = list(ref_feld)
        else:
            for _ in range(refs):
                rt = [dict(w=wr, idx=rng.integers(0, 8, 1), pegel_db=ref_es - es_db,
                           cfo_hz=ref_cfo * (1.0 if rng.random() < 0.5 else -1.0))]
                rr, ri, _ = kanal(rt, es_db, rng, 1, g)
                PU, e, PG = bezug_ref(rr, ri, B_SYM, mit_pg=True)
                folge.append((int(PU[0]), int(e[0]), int(PG[0])))
        bez = Rauschbezug(1)
        zaehlt = [bool(bez.neu(np.array([a]), np.array([b]), np.array([c]))[0]) for a, b, c in folge]
        Z = empfange_ton(sr_, si_, ENDE, bez, c16, xn, xm)
        d = dict(name=name, strom_i=sr_[0], strom_q=si_[0], ende=ENDE, bezug=folge, zaehlt=zaehlt,
                 ring_m=bez.m[0].copy(), ring_F=bez.F[0].copy(), n_ref=int(bez.n[0]), c16=c16, xn=xn, xm=xm)
        for k, v in Z.items():
            d[k] = v[0] if np.ndim(v) >= 1 else v
        if tx is not None:
            w = sende_ton(np.asarray(tx)[None])
            d["tx"] = dict(maske=np.asarray(tx, dtype=bool), **{k: v[0] for k, v in w.items()})
        faelle.append(d)

    m1 = np.zeros(NT, dtype=bool)
    m1[0] = True
    m5 = quittungsmaske("E", [1, 1, 1, 1], [1, 1, 1, 1], sr=True, sr_ton=10)
    fall("rauschen", [], 0.0)
    fall("ein_ton_20dB", [dict(maske=m1, pegel_db=0.0)], 20.0, tx=m1)
    fall("fuenf_toene_5dB_100Hz", [dict(maske=m5, cfo_hz=100.0, versatz=1)], 5.0, tx=m5)
    ms = np.zeros(NT, dtype=bool)
    ms[SR_FREI[0]] = True
    mq = quittungsmaske("B", [1, 0, 0, 0], [1, 0, 0, 0])
    fall("zwei_sender_30dB_100Hz", [dict(maske=ms, pegel_db=30.0, cfo_hz=100.0), dict(maske=mq, pegel_db=0.0, cfo_hz=-100.0)],
         3.0, tx=ms)
    mr = np.zeros(NT, dtype=bool)
    mr[TRAEGER_TON[[0, 43, 21, 22]]] = True
    fall("raender_und_mitte", [dict(maske=mr, pegel_db=0.0)], 15.0, tx=mr)
    fall("leck_nachbar_300Hz", [dict(maske=ms, pegel_db=0.0, cfo_hz=300.0)], 40.0, tx=ms)
    w = sende_ton(m1[None])                       # Vollausschlag: ein Ton mit |x| = 4·8196 (e_t = 0, einzelne Werte begrenzt)
    x = np.concatenate([np.zeros(RAND, dtype=np.int64), w["g33_i"][0], np.zeros(RAND, dtype=np.int64)])
    y = np.concatenate([np.zeros(RAND, dtype=np.int64), w["g33_q"][0], np.zeros(RAND, dtype=np.int64)])
    fall("vollausschlag", [], 10.0, strom=(np.clip(x * 4, -32768, 32767)[None], np.clip(y * 4, -32768, 32767)[None]),
         tx=m1)
    z = np.zeros((1, L_STROM), dtype=np.int64)
    fall("nullfenster", [], 10.0, strom=(z, z))
    fall("kein_bezug", [dict(maske=m1)], 10.0, refs=0)
    fall("register_c255_aus", [dict(maske=m5)], 0.0, c16=255, xn=255, xm=255)
    fall("register_null", [dict(maske=m5)], 10.0, c16=64, xn=0, xm=0)
    fall("bezugsfolge_spreizung", [dict(maske=m1)], 6.0,
         ref_feld=[(123456789, 3, 10 ** 9), (1 << 39, 0, 2 ** 40 - 1), (5, 14, 11), (65535, 0, 2 ** 40 - 1),
                   (65536, 13, 131071), (987654321, 0, 2 ** 40 - 1), (3, 0, 2 ** 40 - 1), (77, 9, 1000),
                   (1, 0, 2 ** 40 - 1), (2 ** 40 - 1, 0, 2 ** 40 - 1), (424242, 0, 2 ** 40 - 1)])
    for j in range(zahl):
        ns = int(rng.integers(1, 5))
        snd = []
        for _ in range(ns):
            mk = np.zeros(NT, dtype=bool)
            mk[rng.choice(NT, int(rng.integers(1, 6)), replace=False)] = True
            snd.append(dict(maske=mk, pegel_db=float(rng.uniform(0, 30)), cfo_hz=float(rng.uniform(-150, 150)),
                            versatz=int(rng.integers(-2, 3))))
        fall("zufall_%d" % j, snd, float(rng.uniform(-6, 15)), refs=int(rng.integers(1, 12)),
             c16=int(rng.choice([96, 113, 128])), xn=int(rng.choice([30, 42, 255])), xm=int(rng.choice([50, 60, 255])),
             tx=snd[0]["maske"])
    return faelle


def pruefvektoren_c3(start=1, zahl=0):
    """Fälle für die neuen Schritte von ng/tb/ton (C3.25; fester Startwert): Tontafel 4 und Ring nach Regel 2 (E-T11 …
    E-T13) – Tafel 4 allein, erste Referenz je Klasse, gemischte Ringe, Pegelsprung (8 starke Referenzen, dann schwache),
    schwacher neben starkem Sender, erzwungener Neubeginn nach N_STARK starken Referenzen, Klassengrenzen, Wertebereiche,
    dazu zahl Zufallsfälle. Felder wie pruefvektoren(), zusätzlich tafel, regel, klassen (je Referenz), ring_os, art, zs,
    n_os, lkorr. Starke Sender tragen das Eigenrauschen EVM_LP3_DB (kanal: evm_db)."""
    faelle = []
    rng = np.random.default_rng(20261129 + start)
    wr = welle_ref(rng, 8)
    T4 = TAFEL4

    def ref(es_db, g, snr=None, evm=None, cfo=30.0):
        """(PU, e_ref, PG) einer Referenz: snr = Es/N0 der Referenz (None: nur Rauschen), evm = Eigenrauschen"""
        rt = []
        if snr is not None:
            rt = [dict(w=wr, idx=rng.integers(0, 8, 1), pegel_db=snr - es_db, cfo_hz=cfo * (1.0 if rng.random() < 0.5 else -1.0))]
            if evm is not None:
                rt[0]["evm_db"] = evm
        rr, ri, _ = kanal(rt, es_db, rng, 1, g)
        PU, e, PG = bezug_ref(rr, ri, B_SYM, mit_pg=True)
        return int(PU[0]), int(e[0]), int(PG[0])

    def fall(name, sender, es_db, refs, c16=C16_VORGABE, xn=XN_VORGABE, xm=XM_VORGABE, tx=None, reserve=0.0, n_stark=N_STARK):
        """sender: [dict(maske, pegel_db, cfo_hz, versatz)]; refs: Liste von (PU, e, PG) oder von Aufrufen f(g), die eine
        Referenz bei der Verstärkung g des Falls liefern; reserve: größter Pegel der Referenzen über 0 dB (Verstärkung)"""
        teile = [dict(w=welle_ton(s["maske"], tafel=4), pegel_db=s.get("pegel_db", 0.0), cfo_hz=s.get("cfo_hz", 0.0),
                      versatz=s.get("versatz", 0)) for s in sender]
        g = float(agc([s.get("pegel_db", 0.0) for s in sender] + [reserve], es_db))
        sr_, si_, _ = kanal(teile, es_db, rng, 1, g)
        folge = [r(g) if callable(r) else r for r in refs]
        bez = Rauschbezug(1, regel=2, n_stark=n_stark)
        zaehlt, klassen = [], []
        for a, b, c in folge:
            zaehlt.append(bool(bez.neu(np.array([a]), np.array([b]), np.array([c]))[0]))
            klassen.append(int(bez.kl[0]))
        Z = empfange_ton(sr_, si_, ENDE, bez, c16, xn, xm, tafel=4)
        d = dict(name=name, strom_i=sr_[0], strom_q=si_[0], ende=ENDE, bezug=folge, zaehlt=zaehlt, klassen=klassen,
                 ring_m=bez.m[0].copy(), ring_F=bez.F[0].copy(), ring_os=bez.os[0].copy(), n_ref=int(bez.n[0]),
                 art=int(bez.art[0]), zs=int(bez.zs[0]), n_os=int(bez.os[0].sum()), lkorr=int(bez.korrektur()[0]),
                 c16=c16, xn=xn, xm=xm, tafel=4, regel=2)
        for k, v in Z.items():
            d[k] = v[0] if np.ndim(v) >= 1 else v
        if tx is not None:
            w = sende_ton(np.asarray(tx)[None], tafel=4)
            d["tx"] = dict(maske=np.asarray(tx, dtype=bool), **{k: v[0] for k, v in w.items()})
        faelle.append(d)

    def maske(*toene):
        m = np.zeros(NT, dtype=bool)
        m[list(toene)] = True
        return m

    def n10(es):                                   # normale Referenz +10 dB
        return lambda g: ref(es, g, 10.0)

    def ohne(es):                                  # Referenz ohne Signal
        return lambda g: ref(es, g)

    def stark(es, snr=41.0):                       # starke Referenz mit Eigenrauschen (LP3)
        return lambda g: ref(es, g, snr, EVM_LP3_DB)

    def schwach(es, snr=5.0):
        return lambda g: ref(es, g, snr, EVM_LP3_DB)

    # ---- Tafel 4 (Ring aus 8 normalen Referenzen)
    m5 = quittungsmaske("E", [1, 1, 1, 1], [1, 1, 1, 1], sr=True, sr_ton=SR_FREI4[0])
    fall("t4_rauschen", [], 0.0, [n10(0.0)] * 8)
    fall("t4_ein_ton_20dB", [dict(maske=maske(0))], 20.0, [n10(20.0)] * 8, tx=maske(0))
    fall("t4_fuenf_toene_5dB_100Hz", [dict(maske=m5, cfo_hz=100.0, versatz=1)], 5.0, [n10(5.0)] * 8, tx=m5)
    fall("t4_quittungspaar_30dB_100Hz", [dict(maske=maske(2), pegel_db=30.0, cfo_hz=100.0)], 0.0, [n10(0.0)] * 8,
         tx=maske(2), reserve=30.0)
    mr = maske(*[int(T4.traeger_ton[i]) for i in (0, 43, 21, 22)])
    fall("t4_raender_und_mitte", [dict(maske=mr)], 15.0, [n10(15.0)] * 8, tx=mr)
    fall("t4_zwei_sender_sr_und_b", [dict(maske=maske(SR_FREI4[0]), pegel_db=20.0, cfo_hz=100.0),
                                     dict(maske=quittungsmaske("B", [1, 0, 0, 0], [1, 0, 0, 0]), cfo_hz=-100.0)],
         3.0, [n10(3.0)] * 8, tx=maske(SR_FREI4[0]), reserve=20.0)
    mf = quittungsmaske("F", [0, 1], [0, 1], sr=True, t1=True)
    fall("t4_art_f_ton_3", [dict(maske=mf)], 6.0, [n10(6.0)] * 8, tx=mf)
    # ---- Ring Regel 2: erste Referenz je Klasse, wenige und gemischte Referenzen
    fall("r2_kein_bezug", [dict(maske=maske(0))], 10.0, [])
    fall("r2_erste_ohne_signal", [dict(maske=maske(4))], 6.0, [ohne(6.0)])
    fall("r2_erste_normal", [dict(maske=maske(4))], 6.0, [n10(6.0)])
    fall("r2_erste_stark", [dict(maske=maske(4), pegel_db=35.0)], 6.0, [stark(6.0)], reserve=35.0)
    fall("r2_drei_referenzen", [dict(maske=maske(1, 6))], 8.0, [n10(8.0), ohne(8.0), n10(8.0)])
    fall("r2_gemischt_ohne_und_normal", [dict(maske=maske(5, 9))], 4.0,
         [ohne(4.0), n10(4.0), ohne(4.0), ohne(4.0), n10(4.0), ohne(4.0)])
    fall("r2_acht_ohne_signal", [dict(maske=maske(7))], 2.0, [ohne(2.0)] * 9)
    fall("r2_sieben_referenzen", [dict(maske=maske(3))], 7.0, [n10(7.0)] * 7)
    fall("r2_viele_referenzen", [dict(maske=maske(6, 8))], 7.0, [n10(7.0)] * 15 + [ohne(7.0)] * 2 + [n10(7.0)] * 3)
    # ---- Pegelsprung (LP3 Befund 2): 8 starke Referenzen, dann schwache; vier Töne bei 4,6 dB wie in LP3 (a)
    m4 = quittungsmaske("E", [1, 1, 1, 1], [1, 1, 1, 1])
    fall("r2_pegelsprung_1", [dict(maske=m4)], 4.6, [stark(4.6)] * 8 + [schwach(4.6, 4.6)], tx=m4, reserve=36.4)
    fall("r2_pegelsprung_3", [dict(maske=m4)], 4.6, [stark(4.6)] * 8 + [schwach(4.6, 4.6)] * 3, reserve=36.4)
    fall("r2_pegelsprung_8", [dict(maske=m4)], 4.6, [stark(4.6)] * 8 + [schwach(4.6, 4.6)] * 8, reserve=36.4)
    fall("r2_sprung_auf_ohne_signal", [dict(maske=m4)], 4.6, [stark(4.6)] * 8 + [ohne(4.6)], reserve=36.4)
    # ---- schwacher neben starkem Sender (30 dB): die starken Referenzen bleiben draußen
    wechsel = []
    for _ in range(8):
        wechsel += [stark(5.0, 35.0), schwach(5.0)]
    fall("r2_schwach_neben_stark", [dict(maske=m4)], 5.0, wechsel, reserve=30.0)
    fall("r2_stark_zuerst_dann_schwach", [dict(maske=maske(0, 22))], 5.0,
         [stark(5.0, 35.0)] * 3 + [schwach(5.0)] + [stark(5.0, 35.0)] * 5 + [schwach(5.0)], reserve=30.0)
    # ---- erzwungener Neubeginn nach N_STARK starken Referenzen in Folge
    fall("r2_stark_abgelehnt_%d" % (N_STARK - 1), [dict(maske=maske(2))], 5.0,
         [schwach(5.0)] * 2 + [stark(5.0, 35.0)] * (N_STARK - 1), reserve=30.0)
    fall("r2_stark_erzwungen_%d" % N_STARK, [dict(maske=maske(2), pegel_db=30.0)], 5.0,
         [schwach(5.0)] * 2 + [stark(5.0, 35.0)] * N_STARK, reserve=30.0)
    fall("r2_stark_erzwungen_%d" % (N_STARK + 3), [dict(maske=maske(2), pegel_db=30.0)], 5.0,
         [schwach(5.0)] * 2 + [stark(5.0, 35.0)] * (N_STARK + 3), reserve=30.0)
    fall("r2_zaehler_beginnt_neu", [dict(maske=maske(3))], 5.0,
         [schwach(5.0)] + [stark(5.0, 35.0)] * (N_STARK - 1) + [ohne(5.0)] + [stark(5.0, 35.0)] * (N_STARK - 1), reserve=30.0)
    # ---- Klassengrenzen (gesetzte Werte): d = λ(PG) − λ(PU) = 2560 stark | 2303 normal (Neubeginn) | 2304 stark
    # (abgelehnt) | 512 normal | 511 ohne Signal | PG < PU ohne | PU = 0 mit großem PG stark (abgelehnt) | PG = 0 ohne
    fall("r2_klassengrenzen", [dict(maske=maske(6))], 6.0,
         [(1 << 20, 0, 1 << 30), (1 << 20, 0, (1 << 29) - (1 << 20)), (1 << 20, 0, 1 << 29), (1 << 20, 0, 1 << 22),
          (1 << 20, 0, (1 << 22) - (1 << 13)), (777, 3, 5), (0, 0, 12345), (5, 14, 0)])
    fall("r2_spreizung", [dict(maske=maske(0))], 6.0,
         [(123456789, 3, 10 ** 9), (1 << 39, 0, 2 ** 40 - 1), (5, 14, 11), (65535, 0, 2 ** 40 - 1), (65536, 13, 131071),
          (987654321, 0, 2 ** 40 - 1), (3, 0, 2 ** 40 - 1), (77, 9, 1000), (1, 0, 2 ** 40 - 1),
          (2 ** 40 - 1, 0, 2 ** 40 - 1), (424242, 0, 2 ** 40 - 1)])
    for j in range(zahl):
        ns = int(rng.integers(1, 4))
        snd = []
        for _ in range(ns):
            mk = np.zeros(NT, dtype=bool)
            mk[rng.choice(NT, int(rng.integers(1, 6)), replace=False)] = True
            snd.append(dict(maske=mk, pegel_db=float(rng.uniform(0, 30)), cfo_hz=float(rng.uniform(-150, 150)),
                            versatz=int(rng.integers(-2, 3))))
        es = float(rng.uniform(-6, 15))
        rf = [(ohne(es), n10(es), stark(es, es + 30.0), schwach(es, es + 2.0))[int(k)]
              for k in rng.choice(4, int(rng.integers(1, 40)), p=(0.3, 0.3, 0.25, 0.15))]
        fall("zufall_c3_%d" % j, snd, es, rf, c16=int(rng.choice([96, 113, 128])), xn=int(rng.choice([30, 36, 255])),
             xm=int(rng.choice([50, 60, 255])), tx=snd[0]["maske"], reserve=30.0, n_stark=N_STARK)
    return faelle


def _hx(v, w):
    return "%0*x" % ((w + 3) // 4, int(v) & ((1 << w) - 1))


def schreibe_vektoren(ordner, faelle):
    os.makedirs(ordner, exist_ok=True)
    zeilen = []
    for j, d in enumerate(faelle):
        name = "ton_%03d" % j
        p = os.path.join(ordner, name)
        os.makedirs(p, exist_ok=True)

        def sch(datei, werte, w):
            with open(os.path.join(p, datei), "w") as f:
                f.write("".join(_hx(v, w) + "\n" for v in np.ravel(werte)))
        sch("strom_i.hex", d["strom_i"], 16)
        sch("strom_q.hex", d["strom_q"], 16)
        sch("roh_i.hex", d["roh_i"], 16)
        sch("roh_q.hex", d["roh_q"], 16)
        sch("fft_re.hex", d["X_r"], 24)
        sch("fft_im.hex", d["X_i"], 24)
        c3 = "regel" in d                             # Fall von pruefvektoren_c3 (Tafel 4, Ring Regel 2)
        with open(os.path.join(p, "bezug.hex"), "w") as f:
            if c3:
                f.write("".join("%s %s %s %d %d\n" % (_hx(a, 40), _hx(b, 4), _hx(c, 40), int(z), int(kl))
                                for (a, b, c), z, kl in zip(d["bezug"], d["zaehlt"], d["klassen"])))
            else:
                f.write("".join("%s %s %s %d\n" % (_hx(a, 40), _hx(b, 4), _hx(c, 40), int(z)) for (a, b, c), z in
                                zip(d["bezug"], d["zaehlt"])))
        with open(os.path.join(p, "ring.hex"), "w") as f:
            if c3:
                f.write("".join("%s %s %d\n" % (_hx(a, 16), _hx(b, 7), int(o)) for a, b, o in
                                zip(d["ring_m"], d["ring_F"], d["ring_os"])))
            else:
                f.write("".join("%s %s\n" % (_hx(a, 16), _hx(b, 7)) for a, b in zip(d["ring_m"], d["ring_F"])))
        sch("y_re.hex", d["Y_r"], 18)
        sch("y_im.hex", d["Y_i"], 18)
        sch("e.hex", d["E"], 36)
        sch("lam_e.hex", d["lam_e"], 14)
        sch("sn.hex", d["sn"], 37)
        sch("lam_sn.hex", d["lam_sn"], 14)
        sch("delta.hex", d["delta"], 16)
        with open(os.path.join(p, "anm.hex"), "w") as f:
            f.write("".join("%d %d %d %d\n" % (a, n, m, e) for a, n, m, e in zip(d["A"], d["N"], d["M"], d["erkannt"])))
        sch("paket.hex", d["paket"], 8)
        if "tx" in d:
            tx = d["tx"]
            sch("tx_maske.hex", tx["maske"].astype(np.int64), 1)
            sch("tx_zelle_re.hex", tx["X_r"][1], 22)
            sch("tx_zelle_im.hex", tx["X_i"][1], 22)
            sch("tx_ifft_re.hex", tx["ifft_r"], 27)
            sch("tx_ifft_im.hex", tx["ifft_i"], 27)
            sch("tx_w1_i.hex", tx["w1_i"], 16)
            sch("tx_w1_q.hex", tx["w1_q"], 16)
            sch("tx_g33_i.hex", tx["g33_i"], 16)
            sch("tx_g33_q.hex", tx["g33_q"], 16)
        info = dict(name=d["name"], c16=d["c16"], xn=d["xn"], xm=d["xm"], gueltig=int(d["gueltig"]), n_ref=d["n_ref"],
                    e_t=int(d["e_t"]), F_max=int(d["Fmax"]), NS=int(d["NS"]), nu_roh=int(d["nu_roh"]), nu=int(d["nu"]),
                    lam_max=int(d["lam_max"]), LC=int(d["LC"]), LN=int(d["LN"]), LM=int(d["LM"]), RB=int(d["RB"]),
                    ende=int(d["ende"]), L=len(d["strom_i"]))
        if c3:
            info.update(tafel=d["tafel"], regel=d["regel"], lns=int(d["lns"]), lkorr=d["lkorr"], art=d["art"],
                        zs=d["zs"], n_os=d["n_os"])
        with open(os.path.join(p, "info.txt"), "w") as f:
            f.write("".join("%s = %s\n" % kv for kv in info.items()))
        zeilen.append("%s %s gültig=%d n_ref=%d e_t=%d erkannt=%s\n" % (
            name, d["name"], int(d["gueltig"]), d["n_ref"], int(d["e_t"]),
            ",".join(str(t) for t in np.nonzero(d["maske"])[0]) or "-"))
    with open(os.path.join(ordner, "faelle.txt"), "w") as f:
        f.write("".join(zeilen))
    return len(faelle)


# ---------------------------------------------------------------------------------------------------- Selbsttest
def selbsttest():
    import time
    t_start = time.time()
    ok = [0, 0]

    def melde(name, gut, text=""):
        ok[0] += 1
        ok[1] += 0 if gut else 1
        print("  %-4s %s %s" % ("gut" if gut else "FEHL", name, text))

    rng = np.random.default_rng(20261128)
    import steuer as st

    print("1  Tafeln: Tonzuordnung, Nachbarn, gesperrte und freie SR-Töne, Amplituden, LOG2T")
    melde("TON_TRAEGER = steuer.TON_TRAEGER, Quittungstöne auf 0, 13, 26, 39, 8, 21, 34, 3, TRAEGER_TON = 17·i mod 44",
          (TON_TRAEGER == st.TON_TRAEGER).all() and list(TON_TRAEGER[:8]) == [0, 13, 26, 39, 8, 21, 34, 3]
          and all(TRAEGER_TON[i] == (17 * i) % NT for i in range(NT)) and (TON_TRAEGER[TRAEGER_TON] == np.arange(NT)).all())
    melde("Nachbarn nur im Abstand eines FFT-Platzes (k = ±1 ohne Nachbar über die Mitte, k = ±22 außen)",
          NB_U[0] == -1 and NB_O[43] == -1 and NB_O[21] == -1 and NB_U[22] == -1 and NB_O[20] == 21 and NB_U[23] == 22
          and all(TRAEGER[NB_O[i]] - TRAEGER[i] == 1 for i in range(NT) if NB_O[i] >= 0))
    melde("gesperrt %s = Plan §1.1 (17–21, 23, 24, 28–34), 22 freie SR-Töne" % (SR_GESPERRT,),
          SR_GESPERRT == (17, 18, 19, 20, 21, 23, 24, 28, 29, 30, 31, 32, 33, 34) and len(SR_FREI) == 22)
    melde("TON_AMP %s: n = 1 wie Plan 1 483 635, alle < 2^21, Betrag² · n = konstant (±2e-6)" % (TON_AMP[1:6].tolist(),),
          TON_AMP[1] == 1483635 and TON_AMP.max() < (1 << 21)
          and np.abs(2.0 * TON_AMP[1:] ** 2.0 * np.arange(1, 9) / (44.0 * EINHEIT ** 2) - 1).max() < 2e-6)
    melde("LOG2T: 0 … 255, nicht fallend, LOG2T[128] = 150", LOG2T[0] == 0 and LOG2T[255] == 255
          and (np.diff(LOG2T) >= 0).all() and LOG2T[128] == 150)

    print("2  Logarithmus λ: Fehler gegen 256·log2 v, Monotonie, Ränder")
    v = np.concatenate([np.arange(0, 5000), rng.integers(1, 1 << 40, 200000), (1 << np.arange(41)),
                        (1 << np.arange(1, 41)) - 1, (1 << np.arange(10, 41)) + (1 << np.arange(0, 31))])
    lv = lam(v)
    with np.errstate(divide="ignore"):
        fe = np.where(v > 0, lv - 256 * np.log2(np.maximum(v, 1)), 0)
    vs = np.sort(v)
    melde("|λ − 256·log2 v| ≤ 1,22 (max %.3f), λ(0) = λ(1) = 0, λ(2^k) = 256k" % np.abs(fe).max(),
          np.abs(fe).max() <= 1.22 and lam(0) == 0 and lam(1) == 0 and (lam(1 << np.arange(41)) == 256 * np.arange(41)).all())
    melde("λ nicht fallend über %d sortierte Werte, λ < 2^14" % vs.size,
          (np.diff(lam(vs)) >= 0).all() and lam(vs).max() < (1 << 14))
    melde("ΛC(113) = 722 (c = %.4f), ΛN(42) = 1786, ΛM(60) = 2551, Λ(255) = 10 842" % 2 ** (int(schwelle_abs(113)) / 256.0),
          schwelle_abs(113) == 722 and schwelle_rel(42) == 1786 and schwelle_rel(60) == 2551 and schwelle_rel(255) == 10842)

    print("3  Sender: Zellen, Leistung, Hüllkurve, Spektrum des gesendeten Symbols")
    gut, txt = True, []
    for n in range(1, 6):
        mk = np.zeros((1, NT), dtype=bool)
        mk[0, rng.choice(NT, n, replace=False)] = True
        w = sende_ton(mk)
        seg = (w["w1_i"][0, SYM + 1:2 * SYM] + 1j * w["w1_q"][0, SYM + 1:2 * SYM]).astype(np.complex128)
        per = seg[CP - 1:CP - 1 + NFFT]                                 # x[0 … 63] der Periode (ohne Schutzzeit)
        rms = math.sqrt(np.mean(np.abs(per) ** 2))
        X = np.fft.fft(per)
        an = np.abs(X[BIN[TON_TRAEGER[mk[0]]]])
        aus = np.delete(np.abs(X), BIN[TON_TRAEGER[mk[0]]])
        spitze = max(np.abs(w["w1_i"]).max(), np.abs(w["w1_q"]).max(), np.abs(w["g33_i"]).max(), np.abs(w["g33_q"]).max())
        gut &= abs(rms / sf.AUSSTEUERUNG - 1) < 2e-3 and np.abs(an / (64 * sf.AUSSTEUERUNG / math.sqrt(n)) - 1).max() < 2e-3
        gut &= 20 * np.log10(aus.max() / an.min()) < -60 and spitze < 32767 and np.abs(w["ifft_r"]).max() < (1 << 26)
        txt.append("n=%d rms %.1f Spitze %d" % (n, rms, spitze))
    melde("je Maske 1 … 5 Töne: Effektivwert 8196 (±0,2 %), Tonbetrag 64·8196/√n, übrige Plätze < −60 dB, keine "
          "Sättigung", gut, "(" + "; ".join(txt) + ")")
    mk = np.zeros((1, NT), dtype=bool)
    mk[0, 5] = True
    w = sende_ton(mk)
    z = w["w1_i"][0, SYM + 1:2 * SYM] + 1j * w["w1_q"][0, SYM + 1:2 * SYM]
    melde("ein Ton: konstante Hüllkurve (|x| = 8196 ± 2) in der Periode ohne W1-Wert",
          np.abs(np.abs(z) - 8196).max() <= 2.0, "(max. Abweichung %.2f)" % np.abs(np.abs(z) - 8196).max())
    m = quittungsmaske("B", [1, 1, 0, 1], [1, 1, 0, 1], sr=True, sr_ton=12)
    m2 = quittungsmaske("B", [1, 1, 0, 1], [1, 0, 0, 1], sr=True, sr_ton=12)
    m3 = quittungsmaske("E", [1, 1, 1, 1], [1, 0, 1, 1], sr=True, sr_ton=12)
    m4 = quittungsmaske("F", [0, 1, 1, 1], [1, 1, 0, 0], t1=True)
    melde("Quittungsregel: B alle ok + SR → Ton 1; B nicht alle ok + SR → SR-Ton; E → 0, 4, 6 + SR; F (T1) → Ton 2",
          list(np.nonzero(m)[0]) == [1] and list(np.nonzero(m2)[0]) == [12] and list(np.nonzero(m3)[0]) == [0, 4, 6, 12]
          and list(np.nonzero(m4)[0]) == [2])

    print("4  Rauschwort von der Referenz bitgleich zu schlitz_fest.empfange (R1–R5, Kontext n = 0)")
    B = 24
    snd = sf.Sender()
    bits = rng.integers(0, 2, (B, 2 * sf.ZELLEN))
    tx = snd.sende(2, bits)
    sl = np.concatenate([np.zeros((B, 20)), tx["nach_i"] + 1j * tx["nach_q"], np.zeros((B, 20))], axis=1)
    t = np.arange(sl.shape[1])
    cfo = rng.uniform(-300, 300, B)
    sl = sl * np.exp(2j * np.pi * cfo[:, None] / FS * t[None, :]) * np.exp(2j * np.pi * rng.random((B, 1)))
    sl = sl + 2000 * (rng.standard_normal(sl.shape) + 1j * rng.standard_normal(sl.shape)) * np.repeat(
        10 ** (-rng.uniform(0, 3, (B, 1))), sl.shape[1], 1)
    pg = 10 ** rng.uniform(-2.5, 0.4, (B, 1))
    s_r = np.clip(np.round(sl.real * pg), -32768, 32767).astype(np.int64)
    s_i = np.clip(np.round(sl.imag * pg), -32768, 32767).astype(np.int64)
    n0 = 20 + 16
    Z = sf.empfange(s_r, s_i, n0, 2, sf.Kontext(B), bis="R8", mitteln=0)
    PU, e, PG = bezug_ref(s_r, s_i, n0, mit_pg=True)
    melde("PU, PG und e_ref gleich für %d Schlitze (e_ref %d … %d, Ablage ±300 Hz)" % (B, e.min(), e.max()),
          (PU == Z["PU"]).all() and (PG == Z["PG"]).all() and (e == Z["e"][:, 0]).all())

    print("5  Ring der Rauschworte, Annahmeregel PG ≥ 2·PU und Rauschsumme")
    bz = Rauschbezug(3)
    NS0, F0, g0 = bz.summe()
    bz.neu(np.array([123456789, 0, 70000]), np.array([3, 0, 14]))
    erst_voll = (bz.m == bz.m[:, :1]).all() and (bz.F == bz.F[:, :1]).all() and (bz.n == 1).all()
    folge = [(1 << 39, 0), (5, 14), (65535, 14), (65536, 13), (2 ** 40 - 1, 14), (3, 1), (77, 9), (424242, 5), (99, 2)]
    for a_, b_ in folge:
        bz.neu(np.array([a_] * 3), np.array([b_] * 3))
    mm, FF = rauschwort(np.array([a_ for a_, _ in folge[::-1][:8]]), np.array([b_ for _, b_ in folge[::-1][:8]]))
    NS, Fm, gl = bz.summe()
    ref = sum(int(a_) >> min(int(Fm[0]) - int(f_), 31) for a_, f_ in zip(mm, FF))
    melde("leer: gültig 0; erste Referenz füllt alle 8 Plätze; danach Platz 0 = neueste, NS = Σ m >> (F_max − F)",
          not g0.any() and erst_voll and (bz.m[0] == mm).all() and (bz.F[0] == FF).all() and NS[0] == ref and gl.all()
          and (bz.n == 8).all(), "(F %s, NS %d)" % (FF.tolist(), NS[0]))
    melde("Wertebereiche: m < 2^16, F in −28 … +24, NS < 2^19",
          bz.m.max() < (1 << 16) and rauschwort(np.array([1]), np.array([14]))[1][0] == -28
          and rauschwort(np.array([2 ** 40 - 1]), np.array([0]))[1][0] == 24 and NS.max() < (1 << 19))
    b2 = Rauschbezug(2)
    an1 = b2.neu(np.array([1000, 1000]), np.array([2, 2]), np.array([0, 0]))
    m_alt = b2.m.copy()
    an2 = b2.neu(np.array([7000, 5]), np.array([2, 2]), np.array([2100, 1900]))
    melde("Annahme gegen den Ring (PG ≥ 2 × Rauschen von 22 Zellen): leerer Ring nimmt jede an; PG 2100 an, 1900 nicht "
          "(Grenze 2000); abgelehnte ändert den Ring nicht", list(an1) == [True, True] and list(an2) == [True, False]
          and (b2.m[1] == m_alt[1]).all() and list(b2.n) == [2, 1] and b2.m[0, 0] == 7000 and b2.m[0, 1] == 1000)
    M_, F_, N_, A_, H_ = ring_folge([1000, 7000, 5, 300], [2, 2, 2, 2], [0, 2100, 1900, 2 ** 39])
    melde("ring_folge (sequentiell) = Rauschbezug.neu: angenommen %s" % A_.tolist(),
          A_.tolist() == [True, True, False, True] and (M_[1] == b2.m[0]).all() and (F_[1] == b2.F[0]).all()
          and H_[3].tolist() == [3, 1, 0, 0, 0, 0, 0, 0] and N_.tolist() == [1, 2, 2, 3])

    print("6  Kette gegen den Gleitkomma-Bezug (gleiche Abtastwerte); Referenzen REF +10 dB, ±30 Hz")
    B = 400
    es = 0.0
    g = float(agc([0.0, 10.0], es))
    m0 = np.zeros(NT, dtype=bool)
    m0[0] = True
    s_r, s_i, _ = kanal([dict(w=welle_ton(m0))], es, rng, B, g)
    bz, nsum, quote = bezug_gleitend(rng, B, es, g, dict(pegel_db=10.0, cfo_hz=30.0))
    Z = empfange_ton(s_r, s_i, ENDE, bz)
    Ef = gleit_energie(s_r + 1j * s_i, ENDE)
    G = gleit_erkenne(Ef, nsum)
    nu_f = np.log2(nsum / M_RAUSCH * 2.0 ** (-2 * SH_T + 2 * Z["e_t"]))
    melde("Rauschpegel ν/256 gegen log2 der Gleitkomma-Rauschleistung im Maß von E: Abweichung max. %.4f (Soll ≤ 0,02)"
          % np.abs(Z["nu"] / 256.0 - nu_f).max(), np.abs(Z["nu"] / 256.0 - nu_f).max() <= 0.02)
    dd = Z["delta"] / 256.0 * 10 * math.log10(2) - G["delta_db"]
    sel = G["delta_db"] > -10
    melde("Pegel Δ gegen Gleitkomma (Träger mit E > −10 dB über N): max. %.4f dB, mittel %+.5f dB (Soll ≤ 0,05 / 0,01)"
          % (np.abs(dd[sel]).max(), dd[sel].mean()), np.abs(dd[sel]).max() <= 0.05 and abs(dd[sel].mean()) <= 0.01)
    wd = int((Z["erkannt"] != G["erkannt"]).sum())
    melde("Entscheidungen Festkomma = Gleitkomma bis auf Grenzfälle: %d von %d verschieden" % (wd, Z["erkannt"].size),
          wd <= 5)
    rb_f = np.log2(nsum / M_RAUSCH / NFFT)
    melde("RB = 256·log2(σ²) + 32768 gegen σ² = N/64 der Gleitkomma-Referenzen: max. Abweichung %.4f (Soll ≤ 0,02); "
          "Annahme %.3f" % (np.abs((Z["RB"] - 32768) / 256.0 - rb_f).max(), quote),
          np.abs((Z["RB"] - 32768) / 256.0 - rb_f).max() <= 0.02 and quote == 1.0)

    print("7  Fehlalarm im Rauschen (Festkomma) gegen die Gamma-Rechnung mit gemessener Verzerrung κ des Bezugs")
    B = 2500
    es = 0.0
    g = float(agc([10.0], es))                                        # Reserve für Referenzen bis +10 dB (keine Begrenzung)
    s2 = 10 ** (-es / 10.0) * NFFT / float(NT) * g * g
    th0 = (1 + C16_VORGABE / 16.0 / M_RAUSCH) ** (-M_RAUSCH)
    for name, rf, regel, vl in (("REF +10 dB, ±30 Hz", dict(pegel_db=10.0, cfo_hz=30.0), True, None),
                                ("REF −3 dB, ±30 Hz", dict(pegel_db=-3.0, cfo_hz=30.0), True, None),
                                ("nur Rauschen, ohne Annahmeregel (Plan wörtlich)", None, False, None),
                                ("nur Rauschen nach 8 REF +10 dB, mit Regel", None, True, dict(pegel_db=10.0, cfo_hz=30.0))):
        s_r, s_i, _ = kanal([], es, rng, B, g)
        bz, nsum, quote = bezug_gleitend(rng, B, es, g, rf, pg_regel=regel, vorlauf=vl)
        Z = empfange_ton(s_r, s_i, ENDE, bz)
        kap = float(np.mean(nsum / M_RAUSCH) / (NFFT * s2))
        th = (1 + C16_VORGABE / 16.0 * kap / M_RAUSCH) ** (-M_RAUSCH)
        pfa = Z["erkannt"][Z["gueltig"]].mean()
        melde("%s: κ = %.4f (%+.2f dB), P_FA je Ton %.2e bei %d Entscheidungen, Gamma mit c·κ %.2e (± 35 %%), ohne κ "
              "%.2e; angenommen %.4f" % (name, kap, 10 * math.log10(kap), pfa, Z["erkannt"][Z["gueltig"]].size, th, th0,
                                         quote), abs(pfa / th - 1) < 0.35 and (vl is None or quote < 0.01))

    print("8  Verpasster Ton gegen die χ²-Rechnung (ein Ton ohne Ablage und Versatz, ohne G33 wie steuer.py Prüfung 9)")
    B = 3000
    es = -6.0
    mk = np.zeros((1, NT), dtype=bool)
    mk[0, 2] = True                                                   # Träger 26 (k = +5)
    w = sende_ton(mk, tiefpass=False)
    wt = np.zeros((1, L_WELLE), dtype=np.complex128)
    wt[0, 16:16 + 205] = (w["w1_i"][0] + 1j * w["w1_q"][0]) / float(sf.AUSSTEUERUNG)    # Tonsymbol bei 16 + 68 = 84
    g = float(agc([20.0 - es], es))
    s_r, s_i, _ = kanal([dict(w=wt)], es, rng, B, g)
    bz, nsum, _ = bezug_gleitend(rng, B, es, g, dict(pegel_db=20.0 - es, cfo_hz=0.0))     # REF mit Es/N0 +20 dB
    Z = empfange_ton(s_r, s_i, ENDE, bz)
    kap = float(np.mean(nsum / M_RAUSCH) / (NFFT * 10 ** (-es / 10.0) * NFFT / float(NT) * g * g))
    i0 = TON_TRAEGER[2]
    from scipy.stats import ncx2
    lam_nc = 2.0 * NT * 10 ** (es / 10.0)
    gg = np.random.default_rng(1).gamma(M_RAUSCH, 1.0 / M_RAUSCH, 100000)
    theo = float(np.mean(ncx2.cdf(2 * C16_VORGABE / 16.0 * kap * gg, 2, lam_nc)))
    mc = 1 - Z["erkannt"][:, i0].mean()
    sd = math.sqrt(theo * (1 - theo) / B)
    melde("verfehlt %.4f bei %+.0f dB, Rechnung mit κ = %.4f: %.4f (± 4σ = %.4f)" % (mc, es, kap, theo, 4 * sd),
          abs(mc - theo) < 4 * sd + 1e-3)

    print("9  Relative Schwellen: Nachbar und stärkster Ton (Lecken bei Ablage)")
    B = 400
    es = 0.0
    msr = np.zeros(NT, dtype=bool)
    msr[SR_FREI[5]] = True                                            # Ton 13 auf Träger 37, Nachbarn 36 und 38
    iS = TON_TRAEGER[SR_FREI[5]]
    m2 = np.zeros(NT, dtype=bool)
    m2[0] = True
    g = float(agc([35.0], es))
    bz, _, _ = bezug_gleitend(rng, B, es, g, dict(pegel_db=10.0, cfo_hz=30.0), gleit=False)
    s_r, s_i, _ = kanal([dict(w=welle_ton(msr), pegel_db=35.0, cfo_hz=100.0)], es, rng, B, g)
    Z0 = empfange_ton(s_r, s_i, ENDE, bz, xn=255, xm=255)
    Z1 = empfange_ton(s_r, s_i, ENDE, bz)
    nb = [NB_U[iS], NB_O[iS]]
    melde("Ton +35 dB, 100 Hz: ohne relative Schwellen Nachbarn %.2f erkannt, mit Vorgabe (−%g/−%g dB) %.4f; Ton selbst %.3f"
          % (Z0["erkannt"][:, nb].mean(), XN_VORGABE / 2.0, XM_VORGABE / 2.0, Z1["erkannt"][:, nb].mean(),
             Z1["erkannt"][:, iS].mean()),
          Z0["erkannt"][:, nb].mean() > 0.9 and Z1["erkannt"][:, nb].mean() == 0 and Z1["erkannt"][:, iS].all())
    gut, txt = True, []
    for unter, soll in ((25.0, 1), (35.0, 0)):
        s_r, s_i, _ = kanal([dict(w=welle_ton(msr), pegel_db=35.0, cfo_hz=100.0),
                             dict(w=welle_ton(m2), pegel_db=35.0 - unter)], es, rng, B, g)
        r = empfange_ton(s_r, s_i, ENDE, bz)["erkannt"][:, TON_TRAEGER[0]].mean()
        r3 = empfange_ton(s_r, s_i, ENDE, bz, xm=255)["erkannt"][:, TON_TRAEGER[0]].mean()
        gut &= ((r > 0.99) if soll else (r == 0)) and r3 > 0.99
        txt.append("%g dB darunter: %.3f / ohne XM %.3f" % (unter, r, r3))
    melde("zweiter Ton 25 dB unter dem stärksten erkannt, 35 dB darunter nicht (−30 dB); mit XM = 255 beide", gut,
          "(" + "; ".join(txt) + ")")

    print("10 Ausgabe: Paket Typ 8 (Maske, Pegel, Rauschbezug), ohne Bezug alles 0, Prüfvektoren")
    fl = pruefvektoren(1, 2)
    d = fl[2]
    mb = [sum(int(d["maske"][8 * b_ + j]) << j for j in range(8) if 8 * b_ + j < NT) for b_ in range(6)]
    pg = [int(np.clip((int(d["delta"][TON_TRAEGER[t_]]) * KP + 32768) >> 16, 0, 255)) for t_ in range(NT)]
    melde("Paket = Maske (Ton t → Byte t/8, Bit t%%8) | 44 Pegel je Ton | RB LE; Fall „%s“ erkannt %s" % (
          d["name"], np.nonzero(d["maske"])[0].tolist()), list(d["paket"][:6]) == mb and list(d["paket"][6:50]) == pg
          and d["paket"][50] + 256 * d["paket"][51] == d["RB"] and {0, 2, 4, 6, 10} <= set(np.nonzero(d["maske"])[0]))
    kb = [f_ for f_ in fl if f_["name"] == "kein_bezug"][0]
    nf = [f_ for f_ in fl if f_["name"] == "nullfenster"][0]
    va = [f_ for f_ in fl if f_["name"] == "vollausschlag"][0]
    sp = [f_ for f_ in fl if f_["name"] == "bezugsfolge_spreizung"][0]
    melde("kein Bezug → Paket 0; Nullfenster → e_t = 14, nichts erkannt; Vollausschlag → e_t = 0, Ton 0 erkannt, Y < 2^17",
          not kb["paket"].any() and nf["e_t"] == 14 and not nf["erkannt"].any() and va["e_t"] == 0
          and bool(va["maske"][0]) and max(np.abs(va["Y_r"]).max(), np.abs(va["Y_i"]).max()) < (1 << 17),
          "(Vollausschlag erkannt %s, max |Y| %d)" % (np.nonzero(va["maske"])[0].tolist(),
                                                     max(np.abs(va["Y_r"]).max(), np.abs(va["Y_i"]).max())))
    melde("Referenzfolge mit Ablehnungen: angenommen %s, n_ref %d" % ("".join(str(int(z_)) for z_ in sp["zaehlt"]),
          sp["n_ref"]), sp["zaehlt"] == [True, True, False, True, False, True, True, False, True, True, True]
          and sp["n_ref"] == 8 and sp["zaehlt"] == ring_folge(*zip(*sp["bezug"]))[3].tolist()
          and sorted(set((int(sp["Fmax"]) - sp["ring_F"]).tolist())) == [0, 10, 19, 21, 24],
          "(Schiebungen F_max − F %s)" % (int(sp["Fmax"]) - sp["ring_F"]).tolist())
    fl2 = pruefvektoren(1, 2)
    melde("Prüfvektoren deterministisch (zweimal erzeugt, %d Fälle gleich)" % len(fl),
          all((a_["paket"] == b_["paket"]).all() and (a_["strom_i"] == b_["strom_i"]).all() for a_, b_ in zip(fl, fl2)))

    print("11 Laufzeit")
    dt = time.time() - t_start
    melde("Selbsttest in %.1f s (Soll < 10 s)" % dt, dt < 10.0)
    n, f = ok
    print("TON_FEST %s %d Prüfungen%s" % ("PASS" if f == 0 else "FAIL", n, "" if f == 0 else " (%d fehlgeschlagen)" % f))
    return f == 0


def selbsttest_c3():
    """Prüfungen 12–17 (C3.25): Tontafel 4, Ring nach Regel 2, Fehlalarm, Pegelsprung, schwach neben stark, Vektoren.
    Der Selbsttest des Stands C2 (selbsttest(), Prüfungen 1–11) bleibt unverändert."""
    import time
    t_start = time.time()
    ok = [0, 0]

    def melde(name, gut, text=""):
        ok[0] += 1
        ok[1] += 0 if gut else 1
        print("  %-4s %s %s" % ("gut" if gut else "FEHL", name, text))

    rng = np.random.default_rng(20261129)
    T4 = TAFEL4
    k4 = [int(v) for v in T4.ton_k]

    print("12 Tontafel 4: Zuordnung, Quittungsträger, Sperrregel, Vergabefolge; Tafel 3 unverändert")
    import steuer as st
    melde("Tafel 3 (Vorgabe) = alte Konstanten: tontafel() = TAFEL3, TON_TRAEGER = 13·t mod 44, 22 freie, Folge H17",
          tontafel() is TAFEL3 and tontafel(3) is TAFEL3 and (TAFEL3.ton_traeger == TON_TRAEGER).all()
          and TAFEL3.sr_frei == SR_FREI and TAFEL3.sr_gesperrt == SR_GESPERRT and not TAFEL3.sr_mitte
          and list(TON_TRAEGER) == [(13 * t) % NT for t in range(NT)] and len(TAFEL3.sr_folge) == 22)
    melde("Tafel 4 = steuer.TON_TRAEGER4; Umordnung der 44 Träger; TRAEGER_TON4 kehrt sie um",
          hasattr(st, "TON_TRAEGER4") and (np.asarray(st.TON_TRAEGER4) == TON_TRAEGER4).all()
          and sorted(k4) == sorted(int(k) for k in TRAEGER) and (TON_TRAEGER4[TRAEGER_TON4] == np.arange(NT)).all())
    qk = k4[:8]
    paare = [(qk[2 * q], qk[2 * q + 1]) for q in range(4)]
    fremd = min(abs(a - b) for q in range(4) for r in range(q + 1, 4) for a in paare[q] for b in paare[r])
    melde("Quittungsträger k = %s: keiner auf |k| ≤ 6 oder |k| ≥ 17; Töne 2q, 2q + 1 nebeneinander; verschiedene "
          "Ressourcen ≥ 7 Plätze auseinander (kleinster Abstand %d); Ressourcen im Wechsel unter und über der Mitte"
          % (qk, fremd), all(7 <= abs(k) <= 16 for k in qk) and all(abs(a - b) == 1 for a, b in paare) and fremd >= 7
          and [a < 0 for a, _ in paare] == [True, False, True, False])
    melde("Ton 2q („richtig“) liegt im Paar auf der Seite weg von Bandrand (außen) bzw. Buckel (innen)",
          [abs(a) < abs(b) for a, b in paare] == [True, False, False, True])
    melde("gesperrt: Nachbarträger der Quittungstöne = Töne 30 … 37 (k = %s), Mitte |k| ≤ 3 = Töne 38 … 43; vergebbar %d "
          "(Soll ≥ 20), keiner auf |k| ≤ 3" % ([k4[t] for t in T4.sr_nachbar], len(T4.sr_frei)),
          T4.sr_nachbar == tuple(range(30, 38)) and T4.sr_mitte == tuple(range(38, 44)) and len(T4.sr_frei) == 22
          and sorted(abs(k4[t]) for t in T4.sr_mitte) == [1, 1, 2, 2, 3, 3] and all(abs(k4[t]) >= 4 for t in T4.sr_frei)
          and sorted(k4[t] for t in T4.sr_nachbar) == sorted(k + s for a, b in paare for k, s in
                                                             ((min(a, b), -1), (max(a, b), 1))))
    ab = [T4.abstand_quittung(t) for t in T4.sr_folge]
    nb = lambda i, j: abs(k4[T4.sr_folge[i]] - k4[T4.sr_folge[j]]) == 1      # noqa: E731
    melde("Vergabefolge = Töne 8 … 29 aufsteigend: die ersten 6 ≥ 3 Plätze von jedem Quittungsträger, die ersten 10 "
          "untereinander nicht benachbart, alle ≥ 2 Plätze (Abstände %s); die ersten 20 auf |k| ≥ 5, die letzten zwei "
          "auf k = −4, +4" % ab, T4.sr_folge == tuple(range(8, 30)) and min(ab[:6]) >= 3 and min(ab) >= 2
          and not any(nb(i, j) for i in range(10) for j in range(i)) and all(abs(k4[t]) >= 5 for t in T4.sr_folge[:20])
          and [k4[t] for t in T4.sr_folge[20:]] == [-4, 4])
    melde("Mindestabstand 3 zwischen allen 8 Quittungsträgern ließe höchstens 18 freie Töne: jeder hätte eigene "
          "Nachbarn, zwei außer auf k = ±22 und ±4 (ein Nachbar) → 4·1 + 4·2 = 12 gesperrte von 30",
          30 - (4 * 1 + 4 * 2) == 18 and len(T4.sr_frei) > 18)
    gut = True
    for _ in range(50):
        mk = np.zeros((1, NT), dtype=bool)
        mk[0, rng.choice(NT, int(rng.integers(1, 6)), replace=False)] = True
        x3, _ = ton_zellen(mk)
        x3b, _ = ton_zellen(mk, tafel=3)
        x4, _ = ton_zellen(mk, tafel=4)
        gut &= (x3 == x3b).all() and sorted(np.nonzero(x4[0])[0]) == sorted(int(T4.ton_bin[t]) for t in np.nonzero(mk[0])[0])
        gut &= set(x4[0][x4[0] != 0]) == {int(TON_AMP[mk.sum()])}
    melde("ton_zellen: ohne Angabe = Tafel 3; Tafel 4 setzt TON_AMP[n] auf die FFT-Plätze BIN[TON_TRAEGER4[t]] (50 Masken)",
          gut)
    B = 200
    es = 6.0
    g = float(agc([0.0, 10.0], es))
    m5 = quittungsmaske("E", [1, 1, 1, 1], [1, 1, 1, 1], sr=True, sr_ton=SR_FREI4[0])
    bz, _, _ = bezug_gleitend(rng, B, es, g, dict(pegel_db=10.0, cfo_hz=30.0), gleit=False)
    s_r, s_i, _ = kanal([dict(w=welle_ton(m5, tafel=4), cfo_hz=30.0)], es, rng, B, g)
    Z4 = empfange_ton(s_r, s_i, ENDE, bz, tafel=4)
    Z3 = empfange_ton(s_r, s_i, ENDE, bz)
    melde("Kette mit Tafel 4: fünf Töne (0, 2, 4, 6, 8) bei +6 dB erkannt zu %.3f; je Träger rechnet Tafel 3 dasselbe "
          "(erkannt, Δ), nur Maske und Pegel sind anders geordnet" % Z4["maske"][:, m5].mean(),
          Z4["maske"][:, m5].mean() > 0.99 and (Z4["erkannt"] == Z3["erkannt"]).all() and (Z4["delta"] == Z3["delta"]).all()
          and (Z4["maske"] == Z4["erkannt"][:, TON_TRAEGER4]).all() and (Z3["maske"] == Z3["erkannt"][:, TON_TRAEGER]).all()
          and (Z4["pegel"][:, 0] == Z3["pegel"][:, TRAEGER_TON[TON_TRAEGER4[0]]]).all())

    print("13 Ring nach Regel 2 (E-T11 … E-T13): Klassen, Aufnahme, Neubeginn, Zuschlag; Regel 1 unverändert")
    kg = klasse(np.array([1 << 20] * 5 + [0, 5]), np.array([(1 << 22) - (1 << 13), 1 << 22, (1 << 29) - (1 << 20), 1 << 29,
                                                         5, 12345, 0]))
    melde("Klassen an den Grenzen: d = 511 ohne Signal, 512 und 2303 normal, 2304 stark; PG < PU ohne; PU = 0 stark; "
          "PG = 0 ohne", kg.tolist() == [KL_OHNE, KL_NORMAL, KL_NORMAL, KL_STARK, KL_OHNE, KL_STARK, KL_OHNE])
    Bk = 6000
    gk = float(agc([45.0], 0.0))
    wrk = welle_ref(rng, 16)

    def refs_k(snr, evm=None):
        t_ = [] if snr is None else [dict(w=wrk, idx=rng.integers(0, 16, Bk), pegel_db=snr, evm_db=evm,
                                          cfo_hz=30.0 * rng.choice([-1.0, 1.0], Bk))]
        rr_, ri_, _ = kanal(t_, 0.0, rng, Bk, gk)
        PU_, e_, PG_ = bezug_ref(rr_, ri_, B_SYM, mit_pg=True)
        kap_ = float(np.mean(PU_ * 2.0 ** (4 - 2 * e_)) / (22 * NFFT * NFFT / float(NT) * gk * gk))
        return lam(PG_) - lam(PU_), kap_, klasse(PU_, PG_)
    d0, k0, c0 = refs_k(None)
    d5, k5, c5 = refs_k(4.6, EVM_LP3_DB)
    d24, k24, c24 = refs_k(24.0, EVM_LP3_DB)
    d41, k41, c41 = refs_k(41.0, EVM_LP3_DB)
    melde("Klassen gemessener Referenzen (je %d): ohne Signal d im Mittel %.0f, d ≥ 512 in %.1e, PU/Soll κ = %.3f; "
          "4,6 dB: normal %.4f, κ = %.3f; 24 dB mit Eigenrauschen %.1f dB: stark %.2f, κ = %.3f (%+.2f dB); 41 dB: stark "
          "%.3f, κ = %.2f (%+.1f dB, LP3: rund 8 dB)" % (Bk, d0.mean(), (d0 >= D_OS).mean(), k0, (c5 == KL_NORMAL).mean(), k5,
                                                        EVM_LP3_DB, (c24 == KL_STARK).mean(), k24, 10 * math.log10(k24),
                                                        (c41 == KL_STARK).mean(), k41, 10 * math.log10(k41)),
          90 <= d0.mean() <= 140 and (d0 >= D_OS).mean() <= 2e-3 and 0.82 <= k0 <= 0.87 and (c5 == KL_NORMAL).mean() > 0.99
          and 1.04 <= k24 <= 1.16 and 0.2 <= (c24 == KL_STARK).mean() <= 0.8 and (c41 == KL_STARK).all() and 5.5 <= k41 <= 8.0)
    soll_km = [km_soll(n) for n in range(1, 9)]
    melde("KM_RING %s gegen die Gamma-Rechnung %s (0 ≤ Unterschied < 1); KOS·8 = %d gegen 256·log2(1/0,8431) = %.1f"
          % (list(KM_RING[1:]), ["%.1f" % v for v in soll_km], KOS * 8, 256 * math.log2(1 / 0.8431)),
          all(0 <= KM_RING[n] - soll_km[n - 1] < 1 for n in range(1, 9)) and KM_RING[0] == 0
          and abs(KOS * 8 - 256 * math.log2(1 / 0.8431)) < 2)
    N_, S_, O_ = (1 << 20, 0, 1 << 24), (1 << 20, 0, 1 << 30), (1 << 20, 0, 1 << 21)      # normal, stark, ohne Signal
    f1 = [S_, S_, N_, S_, O_, N_] + [S_] * (N_STARK - 1) + [N_] + [S_] * N_STARK + [S_, O_]
    r = ring_folge2(*zip(*f1))
    i_e = 6 + N_STARK - 1 + 1 + N_STARK - 1                                   # die erzwungene starke Referenz
    melde("Folge von Hand: stark füllt den leeren Ring (art 1), normal → Neubeginn (art 0), stark abgelehnt, %d starke "
          "in Folge abgelehnt (Zähler %d), normal setzt den Zähler zurück, die %d. starke erzwingt den Neubeginn (art 1), "
          "ohne Signal → Neubeginn mit Merker" % (N_STARK - 1, N_STARK - 1, N_STARK),
          r["an"][:6].tolist() == [True, True, True, False, True, True] and r["neub"][:6].tolist() ==
          [True, False, True, False, False, False] and r["art"][:6].tolist() == [1, 1, 0, 0, 0, 0]
          and r["n"][:6].tolist() == [1, 2, 1, 1, 2, 3] and not r["an"][6:6 + N_STARK - 1].any()
          and r["zs"][6 + N_STARK - 2] == N_STARK - 1 and r["an"][6 + N_STARK - 1] and r["zs"][6 + N_STARK - 1] == 0
          and not r["an"][6 + N_STARK:i_e].any() and r["an"][i_e] and r["neub"][i_e] and r["art"][i_e] == 1
          and r["n"][i_e] == 1 and r["an"][i_e + 1] and r["n"][i_e + 1] == 2 and r["neub"][-1] and r["art"][-1] == 0
          and r["os"][-1].all() and r["os"][4].tolist() == [True] + [False] * 7)
    Bv, R = 6, 400
    PU = rng.integers(1, 1 << 30, (R, Bv))
    PG = (PU * 2.0 ** rng.choice([0.5, 1.5, 4.0, 8.9, 9.1, 12.0], (R, Bv), p=[0.2, 0.1, 0.2, 0.05, 0.05, 0.4])).astype(np.int64)
    PG = np.minimum(PG, (1 << 40) - 1)
    EE = rng.integers(0, 15, (R, Bv))
    bv = Rauschbezug(Bv, regel=2, n_stark=3)
    gut, nb_, nz_ = True, 0, 0
    folgen = [ring_folge2(PU[:, b], EE[:, b], PG[:, b], n_stark=3) for b in range(Bv)]
    for j in range(R):
        an = bv.neu(PU[j], EE[j], PG[j])
        NS, Fm, gl = bv.summe()
        for b in range(Bv):
            f = folgen[b]
            gut &= bool(an[b]) == bool(f["an"][j]) and (bv.m[b] == f["m"][j]).all() and (bv.F[b] == f["F"][j]).all()
            gut &= (bv.os[b] == f["os"][j]).all() and bv.n[b] == f["n"][j] and bv.art[b] == f["art"][j] and bv.zs[b] == f["zs"][j]
            gut &= bv.korrektur()[b] == KOS * int(f["os"][j].sum()) + KM_RING[int(f["n"][j])]
            nb_ += int(f["neub"][j])
            nz_ += int(not f["an"][j])
    melde("Rauschbezug(regel = 2).neu (Felder) = ring_folge2 (sequentiell) über %d × %d Zufallsreferenzen: Ring, Merker, "
          "n, art, Zähler, Zuschlag (%d Neubeginne, %d abgelehnt)" % (Bv, R, nb_, nz_), gut and nb_ > 20 and nz_ > 100)
    b1, b1e = Rauschbezug(3), Rauschbezug(3, regel=1)
    for a_, e_, p_ in ((1000, 2, 0), (7000, 2, 2100), (5, 2, 1900), (300, 2, 1 << 39)):
        x1 = b1.neu(np.array([a_] * 3), np.array([e_] * 3), np.array([p_] * 3))
        x2 = b1e.neu(np.array([a_] * 3), np.array([e_] * 3), np.array([p_] * 3))
        gut = (x1 == x2).all() and (b1.m == b1e.m).all()
    melde("Regel 1 ist die Vorgabe und unverändert: Rauschbezug(B) = Rauschbezug(B, regel = 1), Zuschlag 0, Annahme wie "
          "Prüfung 5", RING_REGEL_VORGABE == 1 and b1.regel == 1 and gut and not b1.korrektur().any()
          and list(b1.n) == [3, 3, 3] and b1.m[0, :3].tolist() == [300, 7000, 1000])

    print("14 Fehlalarm im Rauschen mit Regel 2 (Soll je Ton ≤ 1e-3) und Lage der Schwelle gegen den idealen Ring")
    B = 3000
    es = 0.0
    g = float(agc([45.0], es))
    s2 = 10 ** (-es / 10.0) * NFFT / float(NT) * g * g
    ideal = 256.0 * math.log2(N_REF * 22 * NFFT * s2 / 16.0)                  # λ(NS) + 256·F_max eines idealen Rings
    wr = welle_ref(rng, 16)

    def lage(bz_):
        NS_, Fm_, _ = bz_.summe()
        return float(np.mean(lam(NS_) + bz_.korrektur() + 256 * Fm_) - ideal) / 256.0 * 10 * math.log10(2.0)

    def pfa(bz_):
        s_r_, s_i_, _ = kanal([], es, rng, B, g)
        Z_ = empfange_ton(s_r_, s_i_, ENDE, bz_, tafel=4)
        return float(Z_["erkannt"][Z_["gueltig"]].mean())
    stark_ = dict(pegel_db=41.0, cfo_hz=30.0, evm_db=EVM_LP3_DB)
    for name, rf, regel, pmin, pmax, lmin, lmax in (
            ("REF +10 dB", dict(pegel_db=10.0, cfo_hz=30.0), 2, 1.5e-4, 1e-3, -0.4, 0.3),
            ("nur Rauschen", None, 2, 1.5e-4, 1e-3, -0.3, 0.4),
            ("REF −3 dB", dict(pegel_db=-3.0, cfo_hz=30.0), 2, 0.0, 1e-3, 0.0, 1.0),
            ("REF +3 dB", dict(pegel_db=3.0, cfo_hz=30.0), 2, 1e-4, 1e-3, -0.4, 0.6),
            ("nur Rauschen, Regel 1 ohne Annahme (Plan wörtlich, zum Vergleich)", None, 1, 1e-3, 3e-3, -1.1, -0.4)):
        bz, _, quote = bezug_gleitend(rng, B, es, g, rf, pg_regel=(False if regel == 1 else True), wr=wr, gleit=False,
                                      regel=regel)
        p, lg = pfa(bz), lage(bz)
        melde("%s: P_FA je Ton %.2e (Soll %.1e … %.1e), Schwelle %+.2f dB gegen den idealen Ring (Soll %+.1f … %+.1f); "
              "aufgenommen %.3f" % (name, p, pmin, pmax, lg, lmin, lmax, quote), pmin <= p <= pmax and lmin <= lg <= lmax)
    for name, snr in (("EINE Referenz +10 dB nach dem Neubeginn", 10.0), ("EINE Referenz ohne Signal nach dem Neubeginn", None)):
        teile = [] if snr is None else [dict(w=wr, idx=rng.integers(0, 16, B), pegel_db=snr, cfo_hz=30.0)]
        rr, ri, _ = kanal(teile, es, rng, B, g)
        PU1, e1, PG1 = bezug_ref(rr, ri, B_SYM, mit_pg=True)
        bz = Rauschbezug(B, regel=2)
        bz.neu(PU1, e1, PG1)
        bz1 = Rauschbezug(B)
        bz1.neu(PU1, e1, PG1)
        s_r, s_i, _ = kanal([], es, rng, B, g)
        p2 = float(empfange_ton(s_r, s_i, ENDE, bz, tafel=4)["erkannt"].mean())
        p1 = float(empfange_ton(s_r, s_i, ENDE, bz1)["erkannt"].mean())
        melde("%s: P_FA %.2e mit dem Zuschlag KM_RING[1]%s (Soll ≤ 1e-3), Regel 1 auf denselben Symbolen %.2e"
              % (name, p2, "" if snr is not None else " + 8·KOS", p1), p2 <= 1e-3 and p1 > p2)

    print("15 Pegelsprung −36 dB (LP3 Befund 2): Ring aus 8 starken Referenzen (41 dB, Eigenrauschen %.1f dB), dann "
          "Referenzen mit 4,6 dB; vier Töne bei 4,6 dB" % EVM_LP3_DB)
    B = 600
    es = 4.6
    g = float(agc([36.4], es))
    s2 = 10 ** (-es / 10.0) * NFFT / float(NT) * g * g
    ideal = 256.0 * math.log2(N_REF * 22 * NFFT * s2 / 16.0)
    m4 = quittungsmaske("E", [1, 1, 1, 1], [1, 1, 1, 1])

    def folge_ref(n, snr, evm):
        t_ = [dict(w=wr, idx=rng.integers(0, 16, n), pegel_db=snr - es, cfo_hz=30.0 * rng.choice([-1.0, 1.0], n), evm_db=evm)]
        rr_, ri_, _ = kanal(t_, es, rng, n, g)
        return bezug_ref(rr_, ri_, B_SYM, mit_pg=True)
    ringe = {1: Rauschbezug(B), 2: Rauschbezug(B, regel=2)}
    for _ in range(8):
        PUs, es_, PGs = folge_ref(B, 41.0, EVM_LP3_DB)
        for bz in ringe.values():
            bz.neu(PUs, es_, PGs)
    hoch = {k_: lage(bz) for k_, bz in ringe.items()}
    txt, gut = [], True
    for schritt in (1, 3, 8):
        while ringe[2].n.min() < schritt or (schritt == 1 and ringe[2].art.max() == 1):
            PUw, ew, PGw = folge_ref(B, 4.6, EVM_LP3_DB)
            an1 = ringe[1].neu(PUw, ew, PGw)
            ringe[2].neu(PUw, ew, PGw)
        s_r, s_i, _ = kanal([dict(w=welle_ton(m4, tafel=4), cfo_hz=30.0)], es, rng, B, g)
        t1 = float(empfange_ton(s_r, s_i, ENDE, ringe[1], tafel=4)["maske"][:, m4].mean())
        t2 = float(empfange_ton(s_r, s_i, ENDE, ringe[2], tafel=4)["maske"][:, m4].mean())
        txt.append("nach %d: Regel 1 Schwelle %+.2f dB, Töne erkannt %.3f (angenommen %.3f) | Regel 2 %+.2f dB, %.3f"
                   % (schritt, lage(ringe[1]), t1, float(an1.mean()), lage(ringe[2]), t2))
        gut &= lage(ringe[1]) > 6.0 and t1 < 0.3 and abs(lage(ringe[2]) - KM_RING[schritt] / 256.0 * 3.0103) < 0.45 and t2 > 0.9
    melde("vor dem Sprung liegt die Schwelle %+.2f dB (Regel 1) / %+.2f dB (Regel 2) über dem idealen Ring (LP3: rund "
          "8 dB); nach 1, 3, 8 schwachen Referenzen bleibt Regel 1 hängen, Regel 2 beginnt mit der ersten neu"
          % (hoch[1], hoch[2]), gut and hoch[1] > 6.0 and hoch[2] > 6.0, "\n         " + "\n         ".join(txt))

    print("16 Schwacher neben starkem Sender (30 dB): Referenzen 35 dB (Eigenrauschen) und 5 dB gemischt")
    B = 2000
    es = 5.0
    g = float(agc([30.0], es))
    s2 = 10 ** (-es / 10.0) * NFFT / float(NT) * g * g
    ideal = 256.0 * math.log2(N_REF * 22 * NFFT * s2 / 16.0)
    txt, gut = [], True
    for anteil in (0.5, 0.875):
        R = B + N_REF - 1
        st_ = rng.random(R) < anteil
        PUs, es_, PGs = folge_ref(R, 35.0, EVM_LP3_DB)
        PUw, ew, PGw = folge_ref(R, 5.0, EVM_LP3_DB)
        PU_, e_, PG_ = np.where(st_, PUs, PUw), np.where(st_, es_, ew), np.where(st_, PGs, PGw)
        M_, F_, N_r, _, _ = ring_folge(PU_, e_, PG_)
        r2 = ring_folge2(PU_, e_, PG_)
        sl = slice(N_REF - 1, R)
        l1 = lage(Rauschbezug.aus_ring(M_[sl], F_[sl], N_r[sl]))
        l2 = lage(Rauschbezug.aus_ring(r2["m"][sl], r2["F"][sl], r2["n"][sl], r2["os"][sl], regel=2))
        txt.append("%.1f %% starke Referenzen: Schwelle Regel 1 %+.2f dB, Regel 2 %+.2f dB (Soll ≤ +1 dB); aufgenommen "
                   "Regel 2 %.3f" % (100 * anteil, l1, l2, float(r2["an"].mean())))
        gut &= l1 > 1.5 and -0.4 <= l2 <= 1.0
    melde("die starken Referenzen bleiben aus dem Ring der schwachen", gut, "\n         " + "\n         ".join(txt))

    print("17 Prüfvektoren C3 und Laufzeit")
    fl = pruefvektoren_c3(1, 2)
    nm = {f_["name"]: f_ for f_ in fl}
    e0, e1, e3 = (nm["r2_stark_abgelehnt_%d" % (N_STARK - 1)], nm["r2_stark_erzwungen_%d" % N_STARK],
                  nm["r2_stark_erzwungen_%d" % (N_STARK + 3)])
    kg_ = nm["r2_klassengrenzen"]
    melde("Fälle: Klassengrenzen angenommen %s, Klassen %s; %d starke abgelehnt (Ring normal, n %d), die %d. erzwingt "
          "(art 1, n 1), danach n 4" % ("".join(str(int(z_)) for z_ in kg_["zaehlt"]), kg_["klassen"], N_STARK - 1,
                                       e0["n_ref"], N_STARK),
          kg_["zaehlt"] == [True, True, False, True, True, True, False, True] and kg_["klassen"] == [2, 0, 2, 0, 1, 1, 2, 1]
          and kg_["n_ref"] == 5 and kg_["art"] == 0 and sum(e0["zaehlt"]) == 2 and e0["art"] == 0 and e0["zs"] == N_STARK - 1
          and sum(e1["zaehlt"]) == 3 and e1["art"] == 1 and e1["n_ref"] == 1 and e3["n_ref"] == 4 and e3["art"] == 1)
    ps, sn_ = nm["r2_pegelsprung_1"], nm["r2_schwach_neben_stark"]
    melde("Pegelsprung: nach 8 starken und einer schwachen Referenz n = 1, vier Töne 0, 2, 4, 6 erkannt %s; schwach "
          "neben stark: angenommen %s; erste Referenz ohne Signal: Zuschlag %d = 8·KOS + KM_RING[1]"
          % (np.nonzero(ps["maske"])[0].tolist(), "".join(str(int(z_)) for z_ in sn_["zaehlt"]),
             nm["r2_erste_ohne_signal"]["lkorr"]),
          ps["n_ref"] == 1 and ps["art"] == 0 and {0, 2, 4, 6} <= set(np.nonzero(ps["maske"])[0].tolist())
          and sn_["zaehlt"] == [True, True] + [False, True] * 7 and sn_["art"] == 0
          and nm["r2_erste_ohne_signal"]["lkorr"] == 8 * KOS + KM_RING[1] and nm["r2_erste_normal"]["lkorr"] == KM_RING[1]
          and nm["r2_erste_stark"]["art"] == 1 and not nm["r2_kein_bezug"]["paket"].any()
          and nm["r2_acht_ohne_signal"]["lkorr"] == 8 * KOS)
    t4r = nm["t4_raender_und_mitte"]
    melde("Tafel 4: Träger k = −22, +22, −1, +1 sind die Töne %s, im Fall „raender_und_mitte“ erkannt %s; alle Fälle "
          "tragen tafel 4, regel 2, lns = λ(NS) + Zuschlag" % (sorted(int(TRAEGER_TON4[i]) for i in (0, 43, 21, 22)),
                                                             np.nonzero(t4r["maske"])[0].tolist()),
          sorted(int(TRAEGER_TON4[i]) for i in (0, 43, 21, 22)) == [22, 23, 42, 43]
          and set(np.nonzero(t4r["maske"])[0].tolist()) == {22, 23, 42, 43}
          and all(f_["tafel"] == 4 and f_["regel"] == 2 and int(f_["lns"]) == lam1(int(f_["NS"])) + f_["lkorr"] for f_ in fl))
    fl2 = pruefvektoren_c3(1, 2)
    melde("Prüfvektoren C3 deterministisch (zweimal erzeugt, %d Fälle gleich)" % len(fl),
          all((a_["paket"] == b_["paket"]).all() and (a_["strom_i"] == b_["strom_i"]).all() and a_["bezug"] == b_["bezug"]
              for a_, b_ in zip(fl, fl2)))
    dt = time.time() - t_start
    melde("Selbsttest C3 in %.1f s (Soll < 30 s)" % dt, dt < 30.0)
    n, f = ok
    print("TON_FEST_C3 %s %d Prüfungen%s" % ("PASS" if f == 0 else "FAIL", n, "" if f == 0 else " (%d fehlgeschlagen)" % f))
    return f == 0


def tabelle_c3():
    """Tafel 4 und Regel 2 im Klartext, dazu die Tafeln für die MAC als C-Initialisierer"""
    T4 = TAFEL4
    print("Tafel 4: Ton t → Trägerindex i → Träger k → FFT-Platz b")
    for t in range(NT):
        art = ("Quittung q%d %s" % (t // 2, "richtig" if t % 2 == 0 else "richtig + SR") if t < 8 else
               ("gesperrt (Nachbar)" if t in T4.sr_nachbar else ("gesperrt (Mitte)" if t in T4.sr_mitte else
                                                                  "frei, Vergabe Nr. %d" % (T4.sr_folge.index(t) + 1))))
        print("  %2d → %2d → %+3d → %2d   %s" % (t, int(T4.ton_traeger[t]), int(T4.ton_k[t]), int(T4.ton_bin[t]), art))
    print("gesperrte SR-Töne %s; vergebbar (%d) in der Reihenfolge der Vergabe %s" % (T4.sr_gesperrt, len(T4.sr_folge),
                                                                                      T4.sr_folge))
    print("const uint8_t NGM_SR_FREI[] = { %s };" % ", ".join(str(t) for t in T4.sr_folge))
    print("static const int8_t NGM_TON_TRAEGER_K4[44] = { %s };" % ", ".join(str(int(k)) for k in T4.ton_k))
    print("Ring Regel 2: D_OS %d, D_STARK %d, N_STARK %d, KOS %d, KM_RING %s; EVM_LP3_DB %.1f; BUCKEL_LP3 %s" % (
        D_OS, D_STARK, N_STARK, KOS, list(KM_RING), EVM_LP3_DB, BUCKEL_LP3))


def tabelle():
    print("Ton → Träger i: %s" % TON_TRAEGER.tolist())
    print("Träger i → Ton: %s" % TRAEGER_TON.tolist())
    print("Quittungstöne 0–7 auf Trägern %s (k = %s)" % (TON_TRAEGER[:8].tolist(), TRAEGER[TON_TRAEGER[:8]].tolist()))
    print("gesperrte SR-Töne %s; freie SR-Töne (%d) %s; freie SR-Träger %s" % (
        SR_GESPERRT, len(SR_FREI), SR_FREI, sorted(TON_TRAEGER[list(SR_FREI)].tolist())))
    print("NB_U %s" % NB_U.tolist())
    print("NB_O %s" % NB_O.tolist())
    print("TON_AMP[0 … 8] %s (s22.8, Zellwert 1,0 = %d)" % (TON_AMP.tolist(), EINHEIT))
    print("LOG2T %s" % LOG2T.tolist())
    print("SH_T %d, W_T %d, M %d, KN %d, NU_MIN %d, KDB %d, KP %d; Vorgaben C16 %d (ΛC %d), XN %d (ΛN %d), XM %d (ΛM %d)" % (
        SH_T, W_T, M_RAUSCH, KN, NU_MIN, KDB, KP, C16_VORGABE, schwelle_abs(C16_VORGABE), XN_VORGABE,
        schwelle_rel(XN_VORGABE), XM_VORGABE, schwelle_rel(XM_VORGABE)))
    print("P_FA (Gamma, M = 176) für c = C16/16: %s" % ", ".join(
        "%d: %.2e" % (c, (1 + c / 16.0 / M_RAUSCH) ** (-M_RAUSCH)) for c in (96, 104, 113, 120, 128, 144)))


if __name__ == "__main__":
    if "--selbsttest" in sys.argv:
        sys.exit(0 if selbsttest() else 1)
    elif "--selbsttest-c3" in sys.argv:
        sys.exit(0 if selbsttest_c3() else 1)
    elif "--tabelle" in sys.argv:
        if "--c3" in sys.argv:
            tabelle_c3()
        else:
            tabelle()
    elif "--vektoren" in sys.argv:
        a = sys.argv[sys.argv.index("--vektoren") + 1]
        st_ = int(sys.argv[sys.argv.index("--start") + 1]) if "--start" in sys.argv else 1
        za = int(sys.argv[sys.argv.index("--zahl") + 1]) if "--zahl" in sys.argv else 8
        if "--c3" in sys.argv:
            print("%d Fälle (Tafel 4, Ring Regel 2) nach %s" % (schreibe_vektoren(a, pruefvektoren_c3(st_, za)), a))
        else:
            print("%d Fälle nach %s" % (schreibe_vektoren(a, pruefvektoren(st_, za)), a))
    else:
        print(__doc__)
