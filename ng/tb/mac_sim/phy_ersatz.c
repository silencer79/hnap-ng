/* phy_ersatz.c - PHY-Ersatz des Prüfstands ng/tb/mac_sim (Plan ng/fpga/einbau_plan_c.md §4 "Prüfung ohne Gerät" (1);
 *                C2: §5.2 C2.7/C2.13, C2-Naht ng/fpga/c2_naht.md §2, §3.2, §5.3)
 *
 * Zeitachse je Unterrahmen K in DL-Symbolen an der BS (Laufzeiten wie im PL, Plan §1.3; ein Paket ist 5 Symbole nach
 * dem Ende seines Schlitzes da – Stufe 13 mit 20 Durchläufen braucht im Betrieb 111 984 Takte ≈ 4,2 Symbole, EM2:70):
 *   K/0      Verkehr (TAP-Ersatz) für K; C2: Tonsymbol T2 von UL K − 1 (Punkt B am UE, Paket Typ 8 an der BS)
 *   K/3      Paket D3 von DL K − 1 am UE, Paket U1 von UL K − 1 an der BS
 *   K/5      Steuerbereich von K am UE ausgewertet: Treffer → ngm_ue_steuer → Sendung für UL K (U0 ab DL K/34)
 *   K/20     RA-Burst (nur K mod 8 = 1: UL-SF0 49 … 57 = DL SF1/19 … 27, UL u ↔ DL u + 34) → ngm_bs_ra; das Paket
 *            käme im Gerät erst nach DL SF1/27 – vor dem Tick bei K/50 liegt es in beiden Fällen
 *   K/22     D0 von DL K am UE, U2 von UL K − 1 an der BS
 *   K/37     D1 von DL K am UE, U3 von UL K − 1 an der BS
 *   K/48     C2: Tonsymbol T1 von UL K (Paket Typ 8 vor dem Tick; mit p_ton_spaet erst danach, C2-Naht §8 Z6)
 *   K/50     SF_TICK: ngm_bs_tick → Plan für K + 1 (der Prüfer bekommt Plan K + 1 und Plan K)
 *   K/52     D2 von DL K am UE, U0 von UL K an der BS (also nach dem Tick: geht in Plan K + 2 ein, PE:130)
 * Steuerworte: das UE liest einen Kandidaten nur, wenn es in dessen SE nicht sendet (U2 von UL K − 1 belegt DL 3 = SE2;
 * Klasse aus der tatsächlichen Sendung, wie das PL, Plan §2.1 Nr. 8). Der Ring wird ohne Rauschen über die Umkehrung
 * des linearen Kodes (Rang 36, Gauß-Jordan über GF(2), aus ngm_dci_ring gebaut) zurückgerechnet; CRC ⊕ Kennung rechnet
 * der Ersatz selbst. Ob das Wort ankommt, entscheidet die Fehlerkurve der Bündelung.
 * Fehlerkurven:
 *   Datenblock je Stufe: log10(Fehlerrate) linear in Es/N0 durch die Punkte 10 % und 1 % aus LT:4-18
 *   Steuerwort (C1.14: gemessene Kurven der neuen Lage statt der Schwellen der Entwurfslage): ng/sim/ergebnis/
 *     steuer_c.tsv, Teil bler, Bedingung iin (Ablage über Unterrahmen nachgeführt), Dekoder fest (T2 wie
 *     hnap_viterbi27), Korrektur "-" (Vorgabe), je Kandidat und Klasse K0/KU alle Punkte mit mindestens 20 Fehlern;
 *     dazwischen linear in log10, außerhalb mit der Steigung des Randabschnitts fortgesetzt, höchstens 1. Die Böden
 *     unter 10⁻³ (Punkte mit weniger als 20 Fehlern, z. B. AL3 +1,5 dB: 1/4000) bildet das Modell nicht ab.
 *   alter RA-Burst: Schätzung 1 % bei +2,7 dB (PE:27), Abstand 10 %/1 % 1,29 dB (Annahme)
 * SNR je UE und Symbol: konstant, Rampe über Stützpunkte oder Grundwert plus Hüllkurve der Strecke |g(t)|² mit
 *   g = (1 + 0,76 e^{jp} + 0,21 e^{j(2,44 − p)} + 0,056 e^{j(−1,73 − 2p)}) / √(1 + 0,76² + 0,21² + 0,056²), p = 2πft + p0
 *   (ng/sim/steuer.py:148-150 nach ng/tb/m2/m2_system.py, EM2:83); gemeldete Messwerte mit Streuung mess_db.
 * Zeitlage: tau8 = round(8·(Laufzeit − TA)) + {−1, 0, 1}; ein Block geht verloren außerhalb −20 … +12 (EM2:84: −16 und +8
 *   tragen, +16 nicht mehr bei Stufe 14; Annahme für den Rand). rach_timing = round(Laufzeit + 0,3·N(0, 1)).
 * Halbduplex physikalisch auf Schlitzebene: D0 von K verloren, wenn das UE U2 von UL K − 1 sendet (D1/U3 von K − 1,
 *   D2/U0 von K, D3/U1 von K); D0/D1 von Unterrahmen 1 verloren, wenn das UE dort den RA-Burst sendet.
 * UL: mehrere Sender im selben Schlitz → beide verloren; Sender ohne Plan → verloren; geplanter Schlitz ohne Sender →
 *   Paket mit falscher Prüfsumme und SNR −30 dB (Rauschen allein, fpga_ng/sw/pl_common.c:263-269).
 * Jeder Block wird mit eigener CRC (liquid) nachgeprüft; das Rahmenbuch (tap_ersatz.c) erfährt je Block "gut" oder
 * "verloren" – gut heißt: beim richtigen Empfänger mit richtiger Prüfsumme und von dessen MAC angenommen.
 * Laufzeit des Planers: CLOCK_MONOTONIC um ngm_bs_tick (enthält Rahmenbuch-Spur und Blockbau, wie im Gerät ohne Spur).
 *
 * C2 (pe_welt.harq, pe_welt.ton; beide 0 = alles oben wie C1):
 *   Kombination je Platz (harq). UE: das PL führt je DL-Prozess die Merker bekannt, NDI, gilt (C2-Naht §5.3): Wechsel =
 *     unbekannt oder NDI anders → Puffer neu; Rundsendung/Anmeldeantwort (Satz-art 2) immer neu, ihr Platz (Prozess 7)
 *     gilt danach nicht mehr. harq_ruecksetzen (Flanke, wie die Andockschicht) macht alle Prozesse unbekannt. BS: Platz,
 *     neu, rv aus dem Planeintrag (RX_DESC). Je Platz ein Softpuffer pe_puffer: Summe der linearen SNR der Sendungen mit
 *     Signal, Menge der RV, Zahl der Sendungen mit rv 0.
 *     Fehlerrate nach dem Kombinieren – seit C2 Teil 2 aus den Kurven der Messung C2.1 (ng/sim/ergebnis/harq_fest.txt,
 *     Tafeln HQ10/HQ1 unten, wörtlich aus dem Bericht ng/stand/c2_teil1_berichte/c2.1-rv-messung.md; ersetzt die
 *     Schätzformel von C2.7): Restfehler R_n nach n empfangenen Sendungen = log10 linear durch (S10, S1) der Klasse der
 *     RV-Folge (pe_komb_rest) beim SNR = 10·lg(Mittel der linearen SNR der n Sendungen). Klasse aus dem Puffer
 *     (pe_komb_klasse): Rauschen im Puffer → 4; kein rv 0 → 3; nur rv 0 → 1; rv 0 mindestens zweimal und andere → 2;
 *     sonst 0. Die Sendung fällt mit P(falsch nach n | falsch nach n − 1) = R_n / R_(n − 1) (komb_pf; R_0 = 1). Nach
 *     Bericht C2.1 ist die Regel für ungleiche SNR eine ungeprüfte Schätzung. FESTLEGUNGEN, wo der Bericht nichts sagt:
 *     n = Zahl der Sendungen mit Signal, höchstens 4 (Klassen 3 und 4: höchstens 3, dort ist n = 4 nicht gemessen);
 *     Folgen außerhalb der fünf Klassen (z. B. rv 0, 2, 2 nach einer Wiederholung ohne Nachweis) rechnen wie die Klasse
 *     mit derselben Zahl von Sendungen; ein Block, der aus dem Puffer schon einmal richtig kam (Doppel nach verpasster
 *     Quittung), fällt mit R_n statt mit dem bedingten Wert.
 *     Gezählt als Fehler des Prüflings: Dekodierauftrag ohne Neuanfang über einem anderen Block (komb_muell_dl/_ul) und
 *     an der BS über einer Sendung ohne Signal (Rauschen im Puffer, H12; gerechnet wird dann mit der Klasse 4, über
 *     einem anderen Block fällt die Sendung immer); RV der Sendung ≠ RV des Worts (rv_fehler);
 *     Wiederholung desselben Blocks mit umgeschaltetem NDI (ndi_fehler). C2 Teil 2 (Regeln aus C2.1): ein Wort mit
 *     Wiederholung und neuem Block über Stufe NGM_GEMISCHT_MAX_STUFE (gemischt_fehler, am Plan geprüft) und ein
 *     UL-Schlitz mit RX_DESC.neu = 1 und rv ≠ 0 (neu_rv_fehler).
 *     Rahmenbuch: ein Block, den die BS hält (ngm_dl_eintrag.harq) bzw. jeder UL-Block mit harq, bleibt nach einer
 *     falschen Sendung offen; sein Ende meldet die MAC über die Spur (tap_ersatz.c).
 *   Töne (ton). UE-PL nach C2-Naht §2.3/§3.2 (pe_ue_ton): Merker z, ok, z3, e23 aus den gelesenen Worten (Ereignis A)
 *     und den richtigen Paketen; Art E/B/F/aus, SR und SR-Ton aus dem Register UE_TON, das der Ersatz wie die
 *     Andockschicht nur bei Änderung des Werts aus ngm_ue_register schreibt (das PL löscht sr nach dem Senden selbst).
 *     T1 von UL K nach dem Paket von D1, T2 von UL K nach dem Paket von D2 und vor dem von D3 (D3 rückt in das T2 des
 *     folgenden Unterrahmens). PTT für T2 angefordert → Klasse KT im Steuerbereich von K + 1: gelesen wird nur SE2
 *     (mit U2 zusammen KTU: nichts); für KT gilt die Wortkurve K0/SE2.
 *     BS (ng_ton_det als Raten, keine Signalverarbeitung): je gesendetem Ton Verfehlrate für die Zahl der Töne dieses
 *     Senders beim UL-SNR des Symbols – seit C2 Teil 2 aus der Tafel TON_VERP_RAUSCH der Messung C2.2 (ng/sim/ergebnis/
 *     ton_c2.txt Teil T, NG_TON 128/36/60; Zwischenwerte log-linear; der Ersatz bildet den Schwund selbst als SNR-Verlauf
 *     nach, deshalb die Rauschkanal-Tafel mit dem augenblicklichen SNR und nicht TON_VERP_STRECKE); je leerem Ton
 *     Fehlalarm p_ton_fa (Vorgabe NGM_TON_PFA = 4,76·10⁻⁴). Pegelbyte eines erkannten Tons = 2·(SNR + 10·lg(44/Zahl der
 *     Töne des Senders)); Pegelbyte eines Fehlalarms (S): die Energie einer leeren Zelle über der Schwelle c = 8,0 ist
 *     gedächtnislos verteilt, E/N0 = c + Exp(1) → 20·lg(c − ln u), mindestens 18 – daran greift die Pegelprobe der BS
 *     (H17). Ohne Rauschbezug (noch kein UL-Schlitz mit Signal) meldet das Paket rausch = 0
 *     und keine Töne. Nicht modelliert: Lecken fremder Töne bei Frequenzablage, Pegelunterschiede mehrerer Sender,
 *     Tiefpass-Auslauf neben T1 (ton_fest.py, Messung C2.2: dort trägt T1 neben dem eigenen starken Datensender nur mit
 *     der Pegelprobe) – das sind Eigenschaften des PL, nicht der MAC.
 *   Zeiten für Laufzeitmessungen: jetzt_sym = Ende des gelieferten Schlitzes in DL-Symbolen (U0 … U3 von UL K: K·64 +
 *     48, 63, 82, 97; D0 … D3: K·64 + 18, 33, 48, 63); der TAP-Ersatz liest sie beim Empfang eines Rahmens.
 *   C2.13 – Störungen der Andockschicht und des PL (alle Vorgabe 0; ab Unterrahmen stoer_ab; ENTSCHEIDUNG: so werden
 *     ngm_bs_plan_verworfen, ngm_ue_sendung_verworfen und W5.verloren im Prüfstand überhaupt erst gerufen):
 *     p_plan_weg     der Plan K + 1 bekommt kein COMMIT: kein Wort, kein DL-Schlitz, kein UL-Empfang in K + 1. Je zur
 *                    Hälfte wie die Andockschicht (fpga_ng/sw/phy_ng_bs.c): Zeitschutz – ngm_bs_plan_verworfen gleich
 *                    nach dem Tick – oder vom PL verworfen (CNT_COMMIT_DROP) – ngm_bs_plan_verworfen erst vor dem
 *                    nächsten Tick. Rahmen in nicht gehaltenen DL-Blöcken dieses Plans gelten als verloren.
 *     p_sendung_weg  ein UE bekommt für seine UL-Blöcke von K kein COMMIT: ngm_ue_sendung_verworfen, es sendet nichts;
 *                    die BS sieht Schlitze ohne Signal (H12: Neuanfang des Platzes).
 *     p_ul_verloren  das PL der BS verliert einen UL-Schlitz: Paket mit verloren = 3, len 0; der Pufferplatz gilt danach
 *                    als unbestimmt (im Modell: Rauschen) – die MAC muss ihn neu beginnen.
 *     Geprüft wird H5 an Plan und Pufferplatz: keine Wiederholung später als NGM_HARQ_FRIST_SF nach der Erstsendung
 *     (frist_fehler; DL aus der Blockkennung, UL aus dem letzten Planeintrag des Prozesses mit wdh = 0), im UL nie mehr
 *     als NGM_HARQ_SEND_MAX Sendungen mit Signal in denselben Pufferplatz ohne Neuanfang (send_max_fehler).
 *
 * C4 (Arbeitspaket C4.11; C4-Naht ng/fpga/c4_naht.md §2.6, §10; alles hängt an pe_welt.fein, ohne fein Zeile für Zeile
 *   wie C3): wahre Verspätung pe_lz8 = 8·(Laufzeit + Drift·K) + Sprung der Epoche (pe_ue.sprung8 ab sprung_sfz); das PL
 *   stellt NG_TA/NG_PEGEL zum Stellzeitpunkt (c4_stellen: übernommen aus ngm_ue_regs, wirksam ab UL stell_sfz); τ8 der
 *   UL-Pakete = round(pe_lz8) − ta8 + {−1, 0, 1}; UL-SNR = Strecke − d4/4. Gezählt wird je angemeldetem UL-Unterrahmen
 *   die wahre Zeitlage round(pe_lz8) − ta8 im Soll ± 2/8 (zl_sf, zl_gut).
 * C4c Rastermodell (pe_ue.raster ≠ 0, Szenarioschalter; mit 0 Zeile für Zeile wie C4b, ohne zusätzlichen Zufallszug): der
 *   Bruchteil f des UE-Rasters wandert um raster je Unterrahmen und wird nur an Rahmengrenzen (K mod 8 = 0) um einen ganzen
 *   Abtastwert zurückgesetzt, wenn |f| > 1/2 (pe_raster_f, geschlossen: f(K) = r·K − round(r·8⌊K/8⌋)). pe_lz8 enthält 8·f
 *   (UL, Sondierung, RA, Zählung zl_*); das UE bekommt je Unterrahmen tau8 der SREF = round(−8·f) + {−1, 0, +1}, mit
 *   Wahrscheinlichkeit 1/500 stattdessen den Ausreißer −14 (Luftprobe 2026-11-29: etwa einer je 10 s). Ohne SREF (Klasse KS)
 *   snr_db = NAN wie bisher.
 * C4b (Sondierung und Format G; C4-Naht §2.2, §2.3, §7; wirkt nur, wenn die MAC sond bzw. Gruppenworte erzeugt):
 *   UE-PL: ngm_ue_regs.sond = 1 im Lauf von UL K (mit ton) → Sondiersymbol UL K/32 mit dem Zeitvorhalt und der Dämpfung von
 *     UL K. Im Steuerbereich von K + 1 liest dieses UE kein Wort (Klasse KS: UL 32 liegt auf der SREF DL K + 1/2) – ein Wort
 *     an das UE oder die Rundsendung dort zählt als worte_ks und unlesbar (Fehler des Planers).
 *   BS-PL (sond_liefern bei DL K + 1/3, vor dem Tick): RX_SOND des Plans K (sond_gueltig) → Paket Typ 9 mit nutzer laut Plan;
 *     τ8 = round(pe_lz8) − ta8 + {−1, 0, 1}, SNR = Strecke bei DL K + 1/2 − d4/4; ohne Sender SNR −30 dB (stumm). Gezählt als
 *     Fehler: Sender ≠ Nutzer laut Plan (sond_fremd), mehrere Sender (sond_kollision), Sondierung ohne Planeintrag
 *     (sond_ohne_plan, kein Paket – wie das PL).
 *   Format G: ein Wort mit Kennung 0xFFF0 + g trifft ein UE mit NG_UE_ID.g_gilt und Gruppe g (Kennungsart 3); es gibt keinen
 *     Schlitzsatz. Lesbarkeit nach der Klasse wie jedes Wort; unlesbar zählt nur, wenn der Platz des UE einen Befehl trägt.
 *     Mit pe_welt.gw_fremd liefert der Ersatz einem angemeldeten UE auch die Worte fremder Gruppen als Treffer der Art 3 –
 *     die MAC muss sie an der Kennung verwerfen.
 * C3 (Arbeitspaket C3.11; C3-Naht ng/fpga/c3_naht.md §2.2 – §2.5, §10, §13; alles hängt an pe_welt.ra_neu bzw. kode_t3,
 * Vorgabe 0 = die alte Anmeldung "K/20" und die Kurven T2 von oben, ohne einen zusätzlichen Zufallszug):
 *   Zeitachse dazu:
 *     K/5      K mod 8 = 1: vor ngm_ue_steuer das Paket Typ 11 mit dem Systemblock von DL-SF0 des Unterrahmens K − 1
 *              (ngm_ue_systemblock) – der Lauf, der auch über den RA-Burst entscheidet (N4; C3-Naht §11 Y4, §12)
 *     K/20     K mod 8 = 1: RA-Fenster (UL-SF0 50 … 57 = DL SF1/20 … 27) → Paket Typ 12 → ngm_bs_anfrage, sfz = K − 1
 *              (Rahmen des RA-Fensters · 8, W1: sf = 0)
 *   Systemblock mit Verlust: ein UE mit sb_lesen bekommt je Rahmen ein Paket Typ 11. crc_ok = 1 mit dem Block aus
 *     plan.sb.nutz und eigener CRC16, wenn der Plan K − 1 einen Systemblock trägt und er nicht verloren geht: Fehlerkurve
 *     T3_SB beim DL-SNR von DL-SF0/54, dazu p_sb_verlust und das Fenster sb_weg_ab … sb_weg_bis; sonst crc_ok = 0 mit
 *     Block 0 (so kommt auch die Stille aus dem PL, C3-Naht §0 Nr. 20). Der Ersatz merkt je UE, wann es zuletzt einen
 *     Systemblock richtig bekam und mit welchem ra_offen – daran prüft er N3 b unabhängig von der MAC (ra_ohne_sb).
 *     Am Plan geprüft (sb_feld_fehler): Systemblock genau in Plänen mit k_sf = 0, rahmen = (K >> 3) & 0xFF, Zelle und
 *     Geräteeinstellungen aus der Konfiguration, ra_offen = 0 genau in der Anlaufsperre (Nutzerplätze sind im Prüfstand
 *     immer frei), Ring = ngm_sb_ring des Blocks mit eigener CRC16.
 *   RA-Fenster mit Kollision und Fehlakquisition (ra_c3):
 *     je Burst geprüft (Fehler des Prüflings): der Ring ist der Kode T3 der Anfrage (zurückgerechnet über die Umkehrung
 *       des linearen Kodes, Rang 34, und neu kodiert), CRC8 (eigene Rechnung), Kennung ≠ 0, anlass = 1 genau nach einer
 *       früheren Anmeldung, TIMING_ADVANCE = 0 (ra_ring_fehler; N5, N6); gültiger Systemblock mit ra_offen = 1, höchstens
 *       NGM_SB_GILT_RAHMEN alt (ra_ohne_sb; N3 b); nicht, während ra_sperre gemeldet wird (ra_in_sperre; N3 a); dieselbe
 *       Kennung für alle Bursts einer Serie, höchstens NGM_RA_SERIE_MAX, Abstand mindestens NGM_RA_ANTWORT_RAHMEN
 *       (ra_serie_fehler; N6, N7).
 *     ein Burst: die Sync fängt ihn mit 1 − pe_ra_verpasst_satz(ra_thr, SNR). Seit C3.13 die Messung C3.2, Teil R (je
 *       2000 RA-Fenster mit Burst, Rauschkanal, Ablage 0; Tafel RA_VERPASST): Anteil OHNE Auftrag Form 3 bei −2 / 0 /
 *       +2 / +4 dB mit SYNC_THR des Bestands 22,4/19,2 (Rücksetzwert des PL; pe_welt.ra_thr = 0, Vorgabe) 94,6 / 49,2 /
 *       4,8 / 0,2 % (ng/sim/ergebnis/sync.txt:936-942), mit 16,0/12,8 = 0x28F64000 (von C3.2 für die BS empfohlen,
 *       Entscheidung offen; ra_thr = 1) 53,1 / 10,0 / 0,5 / 0,2 % (sync_thr.txt:801-807); zwischen den Messpunkten
 *       linear. Davor stand eine Schätzung aus zwei Proben (10 % bei +1,05 dB, 1 % bei +4,2 dB). Danach
 *       dekodiert die Anfrage mit der Fehlerkurve T3_RA; Paket Typ 12 mit crc_ok und Block, sonst crc_ok = 0.
 *     mehrere Bursts (N12, Annahme): die Sync fängt den stärksten; seine Anfrage dekodiert mit dem Störabstand
 *       S_stark / (N + Summe der anderen). Sind die Pegel ähnlich, scheitert die CRC8 und alle weichen zurück.
 *     kein Burst: mit p_ra_falsch je Fenster eine Fehlakquisition mit crc_ok = 0, mit p_ra_geist eine, deren Block die
 *       CRC8 besteht (zufällige Kennung ≠ 0; gemessen in C3.1: 4,07·10⁻³ je dekodiertem Rauschblock, tbv_c3.txt Teil E) –
 *       die BS legt dann einen Nutzer an, den es nicht gibt (N10 entfernt ihn). Nur vor ra_stoer_bis.
 *   Zeitvorhalt in Achteln (C3-Naht §2.5): L8 = round(8 · Laufzeit) ist die wahre Verspätung des Bursts (TIMING_ADVANCE
 *     0). Der Akzeptanzindex der Sync springt um ±1 Abtastwert (seit C3.13 mit den Anteilen der Messung C3.2 bei +2 dB,
 *     Bestand: 1,9 % früher und 2,3 % später von 95,2 % gefangenen Fenstern, sync.txt:940 – fest für jedes SNR; gemessen
 *     sind bei 0 dB je 3,4 von 50,8 %, ab +6 dB höchstens 0,1 %): rach_timing = ⌊(L8 + 4) / 8⌋ + Sprung, τ8 = L8 −
 *     8 · rach_timing – die Summe
 *     8 · rach_timing + τ8 bleibt L8, wie am Gerät (ein Raster, C3-Naht §2.5). Gleich nach der Anmeldung misst der
 *     Ersatz die wahre Zeitlage round(8 · Laufzeit) − 8 · TIMING_ADVANCE; Soll −8 … −1 Achtel (zl_aussen).
 *   T3-Kurven (kode_t3): Fehlerrate eines Worts log-linear durch den 10-%- und den 1-%-Punkt "T3 fest" je Klasse und
 *     Kandidat (Tafeln T3_W10/T3_W1). Seit C3.13 die Messung C3.3 ganz in Festkomma (ng/sim/ergebnis/steuer_c3.txt
 *     Teil 3, Spalte (ii-n)): 1-%-Punkte K0 SE0/SE1/SE2/AL2/AL3 +2,96 / +2,75 / +3,11 / −0,07 / −1,59, KU +2,89 / +2,83
 *     / – / +0,08, KT SE2 +3,04 dB. Der 10-%-Punkt liegt um den in C3.1 gemessenen Abstand der Zeile darunter
 *     (tbv_c3.txt:65-73, (ii): 1,23 … 1,40 dB; S, weil C3.3 bei AL1 nur 2,5 … 3,5 dB gemessen hat) – die Kurve trifft
 *     damit die Messpunkte von C3.3 bei 2,5 dB auf 1 … 9 % ihres Werts (z. B. K0 SE0 2,35 gegen 2,38 %, AL2 bei −1,5
 *     dB 13,6 gegen 13,0 %). Systemblock: 1 % bei −2,40 dB mit nachgeführter Ablage (ii-n) (steuer_c3.txt:18; mit
 *     bekannter Ablage wären es −3,33 dB), 10 % bei −3,52 dB (S: Gerade durch die Messpunkte −3,0 dB 3,48 % und −2,5 dB
 *     1,26 %, steuer_c3.txt Rohdaten "blk SB iin"). Anfrage: 1 % bei −3,01 dB mit der Annahme "Ablage 0"
 *     (steuer_c3.txt:24; bei ±30 Hz −2,94, bei ±100 Hz −2,28 dB), 10 % bei −4,20 dB (S: Gerade durch −4,0 dB 6,96 % und
 *     −3,5 dB 2,84 %, "blk RA ii"). Vorher standen hier die Vorgaben der Naht (Systemblock −3,28 dB) und die Ableitung
 *     von C3.1. Mit kode_t3 prüft der Ersatz an jedem Wort plan.ring_l = 108 und Ring = ngm_dci_ring_t3 des
 *     zurückgerechneten Blocks (wort_ring_fehler); zurückgerechnet wird weiter aus den ersten 72 Ringbit (= Ring T2).
 *   Strecke mit periodischer Verstärkung (Profil 3; Luftprobe 3, Befund 3): wie Profil 2, aber Periode in Unterrahmen
 *     (schwund_sf, auch gebrochen) und Hub h einstellbar: g = (1 + h·(0,76 e^{jp} + 0,21 e^{j(2,44 − p)} + 0,056
 *     e^{j(−1,73 − 2p)})) / √(1 + h²·(0,76² + 0,21² + 0,056²)), p = 2π·t/schwund_sf + p0. h = 1 ist die Strecke
 *     steuer.SCHWUND (|g|² zwischen −9,5 und +2,2 dB, 26 % der Zeit unter −3 dB; L: python3, 2026-11-29), h = 0 konstant;
 *     das Mittel der linearen Verstärkung ist immer 1. Profil 2 mit 90 Hz entspricht schwund_sf = 1/(90 · 0,017) = 0,654
 *     und h = 1. Kanalgüte und Quittung laufen dabei mit der Verzögerung des echten Ablaufs, weil der Ersatz die MAC
 *     selbst fährt: das UE misst die SREF je Unterrahmen (K/2), meldet im nächsten eigenen UL-Block, die BS plant damit
 *     frühestens K + 2; die Quittung zu DL K wertet sie beim Tick K + 1 (Art F) bzw. K + 2.
 *   Luftprobe 3, Befund 6 (ul_leer): ein UL-Paket ohne Signal (falsche Prüfsumme, SNR unter −6 dB) merkt der Ersatz je
 *     Prozess; die Frist H5 prüft er dann mit der Gutschrift "Unterrahmen von einer Sendung ohne Signal bis zur nächsten
 *     Sendung desselben Prozesses" – die MAC rechnet mit weniger (bis zum nächsten möglichen Plan), ist also strenger.
 *     Totfenster (wort_weg_p, wort_weg_d; ab stoer_ab): in den Unterrahmen mit K mod wort_weg_p < wort_weg_d hört kein
 *     UE ein Steuerwort – ein tiefer Schwundeinbruch von wort_weg_d Unterrahmen Dauer, ohne Zufall. So entstehen
 *     sicher UL-Schlitze ohne Signal in Folge (am Gerät: 432 von 981 UL-Worten verfehlt).
 *   Befund 3 (gemischt_max): die Prüfung "kein gemischtes Wort über Stufe …" nimmt die Grenze des Laufs.
 */
#define _POSIX_C_SOURCE 199309L
#include "phy_ersatz.h"
#include "ngm_dci.h"
#include "ngm_pdu.h"
#include "ngm_tafeln.h"

#include <math.h>
#include <string.h>
#include <time.h>

#define PI 3.14159265358979323846

static const double LT10[NGM_STUFEN] = { -1.22, 0.50, 2.27, 3.97, 5.07, 7.07, 9.59, 10.99, 12.23, 14.49, 16.10, 17.74,
                                         19.11, 21.11, 23.04 };
static const double LT1[NGM_STUFEN] = { -0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13,
                                        19.53, 21.50, 23.43 };
#define RA1P   2.7
#define RA10P  (2.7 - 1.29)

/* ---- C2 Teil 2: Tafeln der Messungen, WÖRTLICH aus den Berichten ng/stand/c2_teil1_berichte/c2.1-rv-messung.md
 * (HQ10, HQ1: ng/sim/ergebnis/harq_fest.txt) und c2.2-ton-messung.md (TON_*: ng/sim/ergebnis/ton_c2.txt Teil T, A).
 * Die Zeilen n = 1 … 4 der Klasse 0 von HQ10 sind NGM_S10_N, die der Klasse 1 NGM_S10_WDH_N (ngm_tafeln.c; Prüfpunkt
 * "modell" in main.c). ---- */
/* phy_ersatz.c: Restfehler nach n empfangenen Sendungen, log10 linear durch (S10, S1) wie p_fehler(), Bezug LT wie
 * LT10/LT1 (n = 1 der Klasse 0 = LT10/LT1). Index [Klasse][n − 1][Stufe]; Klassen:
 *   0 = IR: rv 0, 2, 3, 1
 *   1 = nur rv 0 (jede Wiederholung gemischt)
 *   2 = gemischt, dann eigene Worte: rv 0, 0, 2, 3
 *   3 = erste Sendung verfehlt, Empfänger hat rv 2, 3, 1 (n ≤ 3)
 *   4 = Rauschen im Puffer, dann rv 0, 2, 3 (n ≤ 3; n = 2, 3 aus der Grobsuche)
 * 99/100 = nie (bis +40 dB kein Block richtig) oder für diese Klasse nicht definiert (n = 4 bei 3, 4). Interpoliert
 * (Bit je Zelle, ein „nie“-Nachbar ergibt „nie“): Stufen 1, 3, 4, 6, 7, 8, 11, 13. Wahl der Klasse aus dem Pufferplatz: kein rv 0
 * im Puffer → 3; vorher eine Sendung ohne Signal mit neu = 0 → 4; nur rv 0 → 1; zweite Sendung rv 0, danach andere → 2;
 * sonst 0. Schwankendes SNR (Schätzung, nicht gemessen): SNR = 10·log10(Mittel der linearen SNR der n Sendungen),
 * P(falsch nach n | falsch nach n − 1) = R_n / R_(n − 1) mit diesen Kurven. */
#define HQ_KLASSEN 5
static const double HQ10[HQ_KLASSEN][4][NGM_STUFEN] = {
    {   /* 0: IR: rv 0, 2, 3, 1 */
        { -1.22, 0.50, 2.27, 3.97, 5.07, 7.07, 9.59, 10.99, 12.23, 14.49, 16.10, 17.74, 19.11, 21.11, 23.04 },
        { -4.31, -2.90, -1.53, -0.01, 1.00, 2.72, 4.52, 5.55, 6.44, 7.97, 9.07, 10.69, 12.06, 13.09, 14.07 },
        { -6.10, -4.70, -3.34, -1.79, -0.77, 1.00, 2.65, 3.61, 4.43, 5.80, 6.70, 8.51, 9.99, 10.80, 11.57 },
        { -7.09, -5.85, -4.70, -3.20, -2.20, -0.51, 0.93, 1.78, 2.49, 3.65, 4.62, 5.15, 5.81, 6.91, 7.96 }
    },
    {   /* 1: nur rv 0 (jede Wiederholung gemischt) */
        { -1.22, 0.50, 2.27, 3.97, 5.07, 7.07, 9.59, 10.99, 12.23, 14.49, 16.10, 17.74, 19.11, 21.11, 23.04 },
        { -4.21, -2.50, -0.74, 1.10, 2.27, 4.50, 7.00, 8.39, 9.62, 11.86, 13.29, 15.12, 16.61, 18.39, 20.11 },
        { -5.98, -4.26, -2.48, -0.51, 0.73, 3.15, 5.65, 7.04, 8.27, 10.51, 11.80, 13.76, 15.33, 16.98, 18.58 },
        { -7.20, -5.50, -3.75, -1.66, -0.35, 2.28, 4.76, 6.15, 7.37, 9.59, 10.82, 12.85, 14.47, 16.06, 17.58 }
    },
    {   /* 2: gemischt, dann eigene Worte: rv 0, 0, 2, 3 */
        { -1.22, 0.50, 2.27, 3.97, 5.07, 7.07, 9.59, 10.99, 12.23, 14.49, 16.10, 17.74, 19.11, 21.11, 23.04 },
        { -4.21, -2.50, -0.74, 1.10, 2.27, 4.50, 7.00, 8.39, 9.62, 11.86, 13.29, 15.12, 16.61, 18.39, 20.11 },
        { -6.08, -4.63, -3.21, -1.54, -0.46, 1.48, 3.26, 4.28, 5.16, 6.66, 7.83, 9.29, 10.54, 11.62, 12.65 },
        { -7.36, -5.92, -4.51, -2.85, -1.77, 0.16, 1.78, 2.72, 3.52, 4.87, 5.78, 7.33, 8.64, 9.53, 10.38 }
    },
    {   /* 3: erste Sendung verfehlt, Empfänger hat rv 2, 3, 1 (n ≤ 3) */
        { -1.35, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0 },
        { -4.35, -2.92, -1.52, 0.04, 1.06, 2.83, 5.07, 6.33, 7.43, 9.41, 10.66, 13.29, 15.29, 16.23, 17.12 },
        { -5.75, -4.44, -3.20, -1.37, -0.20, 2.01, 3.65, 4.61, 5.42, 6.78, 7.68, 7.56, 7.81, 9.38, 10.88 },
        { 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0 }
    },
    {   /* 4: Rauschen im Puffer, dann rv 0, 2, 3 (n ≤ 3; n = 2, 3 aus der Grobsuche) */
        { 1.88, 3.72, 5.65, 8.70, 10.51, 14.63, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0 },
        { -2.61, -1.17, 0.23, 1.62, 2.55, 4.06, 7.65, 9.60, 11.37, 14.73, 16.01, 19.51, 22.07, 23.12, 24.12 },
        { -4.83, -3.40, -2.01, -0.58, 0.38, 1.96, 3.77, 4.80, 5.69, 7.23, 8.58, 13.39, 16.77, 17.80, 18.77 },
        { 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0 }
    }
};
static const double HQ1[HQ_KLASSEN][4][NGM_STUFEN] = {
    {   /* 0: IR: rv 0, 2, 3, 1 */
        { -0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13, 19.53, 21.50, 23.43 },
        { -3.40, -2.24, -1.08, 0.42, 1.32, 2.99, 4.79, 5.73, 6.68, 8.19, 9.41, 11.04, 12.43, 13.47, 14.49 },
        { -5.16, -4.01, -2.88, -1.33, -0.41, 1.33, 2.97, 3.82, 4.70, 6.04, 7.01, 8.83, 10.34, 11.15, 11.96 },
        { -6.21, -5.23, -4.31, -2.78, -1.87, -0.17, 1.24, 1.98, 2.75, 3.87, 4.95, 5.44, 6.10, 7.21, 8.31 }
    },
    {   /* 1: nur rv 0 (jede Wiederholung gemischt) */
        { -0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13, 19.53, 21.50, 23.43 },
        { -3.31, -1.83, -0.27, 1.60, 2.69, 4.92, 7.40, 8.68, 9.97, 12.17, 13.69, 15.53, 17.05, 18.81, 20.54 },
        { -5.18, -3.67, -2.07, -0.06, 1.10, 3.55, 6.05, 7.35, 8.65, 10.88, 12.13, 14.08, 15.67, 17.35, 18.98 },
        { -6.32, -4.86, -3.31, -1.19, 0.04, 2.68, 5.15, 6.44, 7.73, 9.93, 11.21, 13.20, 14.83, 16.41, 17.96 }
    },
    {   /* 2: gemischt, dann eigene Worte: rv 0, 0, 2, 3 */
        { -0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13, 19.53, 21.50, 23.43 },
        { -3.31, -1.83, -0.27, 1.60, 2.69, 4.92, 7.40, 8.68, 9.97, 12.17, 13.69, 15.53, 17.05, 18.81, 20.54 },
        { -5.21, -4.01, -2.81, -1.11, -0.11, 1.86, 3.61, 4.52, 5.45, 6.91, 8.19, 9.61, 10.86, 11.96, 13.04 },
        { -6.29, -5.15, -4.03, -2.36, -1.37, 0.55, 2.13, 2.95, 3.80, 5.09, 6.16, 7.65, 8.95, 9.87, 10.78 }
    },
    {   /* 3: erste Sendung verfehlt, Empfänger hat rv 2, 3, 1 (n ≤ 3) */
        { -0.46, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0 },
        { -3.37, -2.22, -1.08, 0.47, 1.40, 3.15, 5.39, 6.55, 7.72, 9.68, 11.10, 13.71, 15.71, 16.65, 17.56 },
        { -4.78, -3.74, -2.74, -0.88, 0.21, 2.43, 4.04, 4.88, 5.75, 7.06, 8.16, 7.91, 8.10, 9.74, 11.33 },
        { 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0 }
    },
    {   /* 4: Rauschen im Puffer, dann rv 0, 2, 3 (n ≤ 3; n = 2, 3 aus der Grobsuche) */
        { 2.78, 4.43, 6.20, 9.24, 10.94, 15.01, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0 },
        { -1.36, -0.30, 0.73, 2.14, 3.00, 4.52, 8.14, 10.01, 11.86, 15.24, 16.61, 20.30, 23.00, 23.86, 24.70 },
        { -3.76, -2.56, -1.36, 0.07, 0.93, 2.49, 4.40, 5.39, 6.41, 8.03, 9.46, 14.10, 17.39, 18.49, 19.57 },
        { 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0 }
    }
};
/* Verfehlrate je Ton, Index [n − 1][Es/N0-Schritt], n = Zahl der Töne im Symbol (C2.2, NG_TON 128/36/60).
 * TON_VERP_RAUSCH gilt mit dem augenblicklichen SNR (so rechnet dieser Ersatz), TON_VERP_STRECKE mit dem mittleren
 * SNR der Strecke; 0.0 = kein Treffer in 20 000·n Tönen; Zwischenwerte log-linear (ton_tafel). */
static const double TON_VERP_RAUSCH[5][19] = {   /* Es/N0 -10 … +8 dB, 1 dB; ±100 Hz, Versatz −2…+2; darüber 0 */
    { 8.07e-01, 7.00e-01, 5.51e-01, 3.87e-01, 2.08e-01, 8.96e-02, 2.57e-02, 4.40e-03, 3.00e-04, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 },   /* n = 1 */
    { 9.57e-01, 9.24e-01, 8.79e-01, 8.03e-01, 6.96e-01, 5.50e-01, 3.81e-01, 2.16e-01, 9.09e-02, 2.58e-02, 3.02e-03, 2.50e-04, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 },   /* n = 2 */
    { 9.79e-01, 9.67e-01, 9.47e-01, 9.15e-01, 8.61e-01, 7.85e-01, 6.66e-01, 5.17e-01, 3.34e-01, 1.77e-01, 6.75e-02, 1.74e-02, 2.42e-03, 6.67e-05, 0.0, 0.0, 0.0, 0.0, 0.0 },   /* n = 3 */
    { 9.88e-01, 9.81e-01, 9.72e-01, 9.53e-01, 9.24e-01, 8.80e-01, 8.02e-01, 6.96e-01, 5.50e-01, 3.78e-01, 2.07e-01, 8.65e-02, 2.38e-02, 3.20e-03, 2.00e-04, 1.25e-05, 0.0, 0.0, 0.0 },   /* n = 4 */
    { 9.92e-01, 9.87e-01, 9.82e-01, 9.69e-01, 9.54e-01, 9.23e-01, 8.78e-01, 8.01e-01, 6.95e-01, 5.43e-01, 3.69e-01, 2.03e-01, 8.28e-02, 2.25e-02, 3.48e-03, 1.90e-04, 1.00e-05, 0.0, 0.0 }    /* n = 5 */
};
static const double TON_VERP_STRECKE[5][22] = {   /* mittleres Es/N0 -6 … +36 dB, 2 dB; ±100 Hz gleichverteilt, −9…+2/8, ±8 dB */
    { 3.64e-01, 2.51e-01, 1.49e-01, 5.76e-02, 1.26e-02, 5.00e-04, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 },   /* n = 1 */
    { 5.57e-01, 4.32e-01, 3.16e-01, 1.95e-01, 9.61e-02, 3.14e-02, 3.90e-03, 1.50e-04, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 },   /* n = 2 */
    { 6.62e-01, 5.40e-01, 4.20e-01, 2.93e-01, 1.81e-01, 8.45e-02, 2.60e-02, 2.60e-03, 8.33e-05, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 },   /* n = 3 */
    { 7.42e-01, 6.19e-01, 4.94e-01, 3.72e-01, 2.57e-01, 1.43e-01, 5.91e-02, 1.25e-02, 7.00e-04, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 },   /* n = 4 */
    { 8.02e-01, 6.76e-01, 5.56e-01, 4.30e-01, 3.10e-01, 1.97e-01, 9.60e-02, 3.05e-02, 3.68e-03, 1.20e-04, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 }    /* n = 5 */
};
#define TON_FA_TON   4.76e-04   /* je leerem Ton, nur Rauschen (A, REF +10 dB ±30 Hz) */
#define TON_FQ_E     4.81e-04   /* falsche Quittung je leerer Ressource, Art E (Ton 2q) */
#define TON_FQ_BF    9.60e-04   /* falsche Quittung je leerer Ressource, Art B/F (Ton 2q oder 2q + 1) */
#define TON_C_SCHWELLE 8.0      /* Schwelle c der Tonerkennung: NG_TON.c16 = 128 (C2.2, C2-Naht §6) */

/* Kurven der Steuerworte (Kopf): {Es/N0 dB, Fehlerrate} aus steuer_c.tsv (iin, fest, "-", ≥ 20 Fehler) */
typedef struct {
    unsigned n;
    double   x[7], p[7];
} kurve;
static const kurve KW[2][NGM_KAND_ZAHL] = {
    {   /* K0 */
        { 5, { 2.0, 2.5, 3.0, 3.5, 4.0 }, { 0.089, 0.039, 0.019, 0.00792308, 0.00233333 } },               /* SE0 */
        { 4, { 2.0, 2.5, 3.0, 3.5 }, { 0.074, 0.03175, 0.012875, 0.00395833 } },                             /* SE1 */
        { 5, { 2.0, 2.5, 3.0, 3.5, 4.0 }, { 0.1, 0.0505, 0.025, 0.00815385, 0.00420833 } },                  /* SE2 */
        { 7, { -1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5 },
             { 0.264, 0.163, 0.0775, 0.0315, 0.0142857, 0.00485714, 0.00229167 } },                           /* AL2 */
        { 3, { -1.5, -1.0, -0.5 }, { 0.036, 0.01325, 0.005 } },                                              /* AL3 */
    },
    {   /* KU (SE2 und AL3 nicht lesbar) */
        { 4, { 2.0, 2.5, 3.0, 3.5 }, { 0.0855, 0.0363333, 0.0157143, 0.0063125 } },
        { 4, { 2.0, 2.5, 3.0, 3.5 }, { 0.077, 0.0353333, 0.0147143, 0.00480952 } },
        { 0, { 0 }, { 0 } },
        { 7, { -1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5 },
             { 0.278, 0.181, 0.0865, 0.038, 0.019, 0.00536842, 0.0025 } },
        { 0, { 0 }, { 0 } },
    },
};

/* ---- C3.11/C3.13: Kurven des Kodes T3 (Kopf, Abschnitt C3). 10-%- und 1-%-Punkt in dB je [Klasse K0, KU, KT][Kandidat
 * SE0, SE1, SE2, SE0+1, SE0+1+2]; 99/100 = für die Klasse nicht lesbar. 1-%-Punkte: T3 fest (ii-n), gemessen in C3.3
 * (ng/sim/ergebnis/steuer_c3.txt Teil 3); 10-%-Punkte: darunter um den Abstand der Zeile in C3.1 (tbv_c3.txt:65-73). */
static const double T3_W10[3][NGM_KAND_ZAHL] = {
    { 1.72, 1.52, 1.71, -1.33, -2.87 },                     /* K0: 2,96 − 1,24 / 2,75 − 1,23 / 3,11 − 1,40 / −0,07 − 1,26 / −1,59 − 1,28 */
    { 1.61, 1.53, 99.0, -1.22, 99.0 },                      /* KU: 2,89 − 1,28 / 2,83 − 1,30 / – / 0,08 − 1,30 / – */
    { 99.0, 99.0, 1.65, 99.0, 99.0 },                       /* KT: 3,04 − 1,39 (nur SE2) */
};
static const double T3_W1[3][NGM_KAND_ZAHL] = {
    { 2.96, 2.75, 3.11, -0.07, -1.59 },                     /* K0 (steuer_c3.txt Teil 3, Zeilen AL1 SE0/SE1/SE2, AL2, AL3 K0) */
    { 2.89, 2.83, 100.0, 0.08, 100.0 },                     /* KU (AL1 SE0 KU, AL1 SE1 KU, AL2 KU) */
    { 100.0, 100.0, 3.04, 100.0, 100.0 },                   /* KT (AL1 SE2 KT) */
};
#define T3_SB1    (-2.40)                                   /* Systemblock: 1 % mit nachgeführter Ablage (ii-n), steuer_c3.txt:18 */
#define T3_SB10   (-3.52)                                   /* 10 %: Gerade durch −3,0 dB 3,48 % und −2,5 dB 1,26 % (S, Kopf) */
#define T3_RA1    (-3.01)                                   /* Anfrage: 1 % mit der Annahme "Ablage 0", steuer_c3.txt:24 */
#define T3_RA10   (-4.20)                                   /* 10 %: Gerade durch −4,0 dB 6,96 % und −3,5 dB 2,84 % (S, Kopf) */
/* RA-Burst von der Sync nicht gefangen (kein Auftrag Form 3), gemessen in C3.2 Teil R: Anteil bei Es/N0 = −6, −4, … +6 dB.
 * Zeile 0: SYNC_THR des Bestands 22,4/19,2 (sync.txt:936-942), Zeile 1: 16,0/12,8 = 0x28F64000 (sync_thr.txt:801-807).
 * Unter −6 dB 1, über +6 dB 0, dazwischen linear. */
#define RA_AKQ_DB0   (-6.0)
#define RA_AKQ_ZAHL  7u
static const double RA_VERPASST[2][RA_AKQ_ZAHL] = {
    { 1.000, 0.999, 0.946, 0.492, 0.048, 0.002, 0.000 },
    { 0.995, 0.916, 0.531, 0.100, 0.005, 0.002, 0.000 },
};
#define RA_SPRUNG_FRUEH 0.020                               /* Akzeptanzindex einen Abtastwert früher / später: 1,9 und 2,3 von */
#define RA_SPRUNG_SPAET 0.024                               /* 95,2 % der Fenster bei +2 dB (C3.2 Teil R, sync.txt:940; Kopf) */

static const int UL_MITTE[4] = { 7, 22, 41, 56 };
static const int DL_MITTE[4] = { 11, 26, 41, 56 };
static const unsigned UL_ENDE[4] = { 48, 63, 82, 97 };      /* Ende von U0 … U3 von UL K in DL-Symbolen ab K/0 */
static const unsigned DL_ENDE[4] = { 18, 33, 48, 63 };

/* ------------------------------------------------------------------------------------------------ Hilfen */
static uint64_t zz(pe_welt *w)
{
    uint64_t x = w->zufall;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    w->zufall = x;
    return x * 2685821657736338717ULL;
}

double pe_zufall(pe_welt *w)
{
    return (double)(zz(w) >> 11) * (1.0 / 9007199254740992.0);
}

double pe_gauss(pe_welt *w)
{
    double u1 = pe_zufall(w), u2 = pe_zufall(w);
    if (u1 < 1e-300) u1 = 1e-300;
    return sqrt(-2.0 * log(u1)) * cos(2.0 * PI * u2);
}

double pe_lt10(unsigned s)
{
    return s < NGM_STUFEN ? LT10[s] : 1e9;
}

double pe_lt1(unsigned s)
{
    return s < NGM_STUFEN ? LT1[s] : 1e9;
}

static double p_fehler(double snr, double s10, double s1)
{
    double x = -1.0 - (snr - s10) / (s1 - s10);
    if (x >= 0.0) return 1.0;
    if (x < -15.0) return 0.0;
    return pow(10.0, x);
}

double pe_wort_fehler(unsigned kand, int ku, double snr)
{
    if (kand >= NGM_KAND_ZAHL) return 1.0;
    const kurve *c = &KW[ku ? 1 : 0][kand];
    if (c->n < 2u) return 1.0;
    unsigned i = 0;
    while (i + 2u < c->n && snr > c->x[i + 1u]) i++;          /* Abschnitt i … i + 1 (Randabschnitte verlängert) */
    double l0 = log10(c->p[i]), l1 = log10(c->p[i + 1u]);
    double l = l0 + (snr - c->x[i]) * (l1 - l0) / (c->x[i + 1u] - c->x[i]);
    if (l >= 0.0) return 1.0;
    if (l < -15.0) return 0.0;
    return pow(10.0, l);
}

/* C3.11: Fehlerrate eines Steuerworts mit Kode T3 (Kopf); klasse 0 K0, 1 KU, 2 KT */
double pe_wort_fehler_t3(unsigned kand, unsigned klasse, double snr)
{
    if (kand >= NGM_KAND_ZAHL || klasse > 2u || T3_W10[klasse][kand] >= 90.0) return 1.0;
    return p_fehler(snr, T3_W10[klasse][kand], T3_W1[klasse][kand]);
}

double pe_sb_fehler(double snr)
{
    return p_fehler(snr, T3_SB10, T3_SB1);
}

double pe_ra_fehler(double snr)
{
    return p_fehler(snr, T3_RA10, T3_RA1);
}

/* C3.13: Tafel der Messung C3.2 (Kopf); satz 0 = SYNC_THR des Bestands, 1 = 16,0/12,8 */
double pe_ra_verpasst_satz(unsigned satz, double snr)
{
    const double *t = RA_VERPASST[satz ? 1 : 0];
    double x = (snr - RA_AKQ_DB0) / 2.0;
    if (!(x > 0.0)) return (x == 0.0) ? t[0] : 1.0;         /* unter dem ersten Messpunkt (und NAN): nie gefangen */
    if (x >= (double)(RA_AKQ_ZAHL - 1u)) return 0.0;
    unsigned i = (unsigned)x;
    return t[i] + (x - (double)i) * (t[i + 1u] - t[i]);
}

double pe_ra_verpasst(double snr)
{
    return pe_ra_verpasst_satz(0u, snr);
}

/* C2 Teil 2: Kurven der Messung C2.1 (Kopf). Es/N0 für 10 % bzw. 1 % Restfehler nach n = 1 … 4 Sendungen der Klasse */
double pe_hq10(unsigned klasse, unsigned n, unsigned stufe)
{
    if (klasse >= (unsigned)HQ_KLASSEN || n < 1u || n > 4u || stufe >= NGM_STUFEN) return 1e9;
    return HQ10[klasse][n - 1u][stufe];
}

double pe_hq1(unsigned klasse, unsigned n, unsigned stufe)
{
    if (klasse >= (unsigned)HQ_KLASSEN || n < 1u || n > 4u || stufe >= NGM_STUFEN) return 1e9;
    return HQ1[klasse][n - 1u][stufe];
}

/* Klasse der RV-Folge im Puffer (Kopf): rv_maske = Menge der empfangenen RV, n_rv0 = Sendungen mit rv 0 */
unsigned pe_komb_klasse(unsigned rv_maske, unsigned n_rv0, int rausch)
{
    if (rausch) return 4u;                                  /* Rauschen im Puffer, dann rv 0, 2, 3 */
    if (!(rv_maske & 1u)) return 3u;                        /* kein rv 0: der Empfänger hat rv 2, 3, 1 */
    if ((rv_maske & 0xFu) == 1u) return 1u;                 /* nur rv 0 */
    return n_rv0 >= 2u ? 2u : 0u;                           /* rv 0, 0, 2, 3 bzw. rv 0, 2, 3, 1 */
}

/* Restfehler nach n empfangenen Sendungen der Klasse beim mittleren SNR snr_db (Kopf); 1 = nie dekodierbar */
double pe_komb_rest(unsigned klasse, unsigned n, unsigned stufe, double snr_db)
{
    if (klasse >= (unsigned)HQ_KLASSEN || stufe >= NGM_STUFEN || n < 1u) return 1.0;
    if (n > NGM_HARQ_SEND_MAX) n = NGM_HARQ_SEND_MAX;
    if (klasse >= 3u && n > 3u) n = 3u;                     /* Klassen 3 und 4 sind nur bis n = 3 gemessen */
    double s10 = HQ10[klasse][n - 1u][stufe], s1 = HQ1[klasse][n - 1u][stufe];
    if (s10 >= 90.0 || s1 >= 90.0 || s1 <= s10) return 1.0; /* 99/100 = nie */
    return p_fehler(snr_db, s10, s1);
}

/* Fehlerwahrscheinlichkeit der Sendung, die eben in den Puffer b kam: bedingt darauf, dass der Block bisher falsch war
 * (Kopf); führt b->r_vor nach */
static double komb_pf(pe_puffer *b, unsigned stufe)
{
    if (b->n_sig == 0u || b->lin <= 0.0) return 1.0;
    unsigned kl = pe_komb_klasse(b->rv_maske, b->n_rv0, b->rausch);
    double r = pe_komb_rest(kl, b->n_sig, stufe, 10.0 * log10(b->lin / (double)b->n_sig));
    double pf = (!b->gut && b->r_vor > 1e-12) ? r / b->r_vor : r;
    if (pf > 1.0) pf = 1.0;
    if (r < b->r_vor) b->r_vor = r;
    return pf;
}

/* Wert einer Tafel der Tonmessung an der Stelle snr: n Punkte ab x0 im Abstand dx, log-linear dazwischen. Unter dem
 * ersten Punkt gilt dessen Wert, über dem letzten 0; hinter dem letzten Punkt mit Treffern läuft die Gerade des letzten
 * Abschnitts weiter bis zum ersten Punkt ohne Treffer. */
static double ton_tafel(const double *p, unsigned n, double x0, double dx, double snr)
{
    double pos = (snr - x0) / dx;
    if (pos <= 0.0) return p[0];
    if (pos >= (double)(n - 1u)) return p[n - 1u];
    unsigned i = (unsigned)pos;
    double a = p[i], b = p[i + 1u];
    if (a <= 0.0) return 0.0;
    if (b <= 0.0) {
        if (i == 0u || p[i - 1u] <= a) return 0.0;
        b = a * a / p[i - 1u];
    }
    return pow(10.0, log10(a) + (pos - (double)i) * (log10(b) - log10(a)));
}

/* C2: Verfehlrate eines Tons bei toene Tönen desselben Senders (Kopf): Rauschkanal, augenblickliches SNR */
double pe_ton_verfehlt(unsigned toene, double snr_db)
{
    if (toene < 1u) return 1.0;
    if (toene > 5u) toene = 5u;
    return ton_tafel(TON_VERP_RAUSCH[toene - 1u], 19u, -10.0, 1.0, snr_db);
}

/* … auf der Strecke vom 2026-11-28 beim mittleren SNR (für Auswertungen; der Ersatz rechnet mit dem augenblicklichen) */
double pe_ton_verfehlt_strecke(unsigned toene, double snr_db)
{
    if (toene < 1u) return 1.0;
    if (toene > 5u) toene = 5u;
    return ton_tafel(TON_VERP_STRECKE[toene - 1u], 22u, -6.0, 2.0, snr_db);
}

/* Raten der Messung C2.2 (ton_c2.txt Teil A): 0 Fehlalarm je leerem Ton, 1 falsche Quittung je leerer Ressource Art E,
 * 2 Art B/F */
double pe_ton_rate(unsigned art)
{
    return art == 0u ? TON_FA_TON : (art == 1u ? TON_FQ_E : TON_FQ_BF);
}

static unsigned paritaet64(uint64_t x)
{
    x ^= x >> 32;
    x ^= x >> 16;
    x ^= x >> 8;
    x ^= x >> 4;
    x ^= x >> 2;
    x ^= x >> 1;
    return (unsigned)(x & 1u);
}

/* eigene CRC16 der alten MAC (liquid, fpga/model/hnap_fxp/crc.py), unabhängig von ngm_pdu.c */
static int block_crc_gut(const uint8_t *b, unsigned len)
{
    uint32_t key = 0xFFFFFFFFu;
    if (len < 2u) return 0;
    for (unsigned i = 0; i + 2u < len; i++) {
        key ^= b[i];
        for (unsigned j = 0; j < 8u; j++) key = (key & 1u) ? (key >> 1) ^ 0xA001u : key >> 1;
    }
    uint32_t c = ~key & 0xFFFFu;
    return b[len - 2u] == (uint8_t)(c >> 8) && b[len - 1u] == (uint8_t)c;
}

/* eigene CRC16 0x1021 der Steuerworte über 20 Nutzbit (SP:169-177) */
static uint16_t crc_wort(uint32_t nutz)
{
    unsigned reg = 0;
    for (int t = 19; t >= 0; t--) {
        unsigned bit = (nutz >> t) & 1u;
        unsigned oben = (reg >> 15) & 1u;
        reg = (reg << 1) & 0xFFFFu;
        if (oben ^ bit) reg ^= 0x1021u;
    }
    return (uint16_t)reg;
}

/* C3.11: eigene Prüfbits über n Nutzbit (höchstwertiges zuerst), Polynom poly der Breite b, Register 0 (SP:211-219) –
 * unabhängig von ngm_dci.c: CRC16 0x1021 des Systemblocks, CRC8 0x9B der Anfrage */
static unsigned crc_eigen(uint64_t nutz, int n, unsigned poly, unsigned b)
{
    unsigned reg = 0, oben = 1u << (b - 1u), alle = (oben << 1) - 1u;
    for (int t = n - 1; t >= 0; t--) {
        unsigned bit = (unsigned)((nutz >> t) & 1u), aus = (reg & oben) ? 1u : 0u;
        reg = (reg << 1) & alle;
        if (aus ^ bit) reg ^= poly;
    }
    return reg;
}

const ngm_plan *pe_plan_von(const pe_welt *w, uint32_t sfz)
{
    unsigned h = sfz & 3u;
    return (w->plan_ok[h] && w->plan[h].sfz == sfz) ? &w->plan[h] : NULL;
}

static int gesendet(const pe_ue *u, uint32_t sfz, unsigned k)
{
    unsigned h = sfz & 3u;
    return u->tx_ok[h] && u->tx_sfz[h] == sfz && u->tx[h].ul[k].gueltig;
}

static int ra_burst(const pe_ue *u, uint32_t sfz)
{
    unsigned h = sfz & 3u;
    return (sfz % NGM_SF_JE_RAHMEN) == 1u && u->tx_ok[h] && u->tx_sfz[h] == sfz && u->tx[h].ra_senden;
}

static void abweichung(pe_welt *w, int ul, unsigned stufe, double snr)
{
    unsigned ideal = 0;
    for (unsigned s = 0; s < NGM_STUFEN; s++)
        if (ul ? LT1[s] <= snr : LT10[s] <= snr - 1.0) ideal = s;
    int d = (int)stufe - (int)ideal;
    if (d < -2) d = -2;
    if (d > 2) d = 2;
    w->stufe_abw[ul ? 1 : 0][d + 2]++;
}

static void puffer_neu(pe_puffer *b)
{
    b->lin = 0.0;
    b->rv_maske = 0;
    b->n = 0;
    b->n_sig = 0;
    b->rausch = 0;
    b->muell = 0;
    b->blk = 0;
    b->n_rv0 = 0;
    b->gut = 0;
    b->r_vor = 1.0;
}

/* ------------------------------------------------------------------------------------------------ Strecke */
double pe_snr(const pe_ue *u, uint32_t sfz, int symbol, int ul)
{
    double t = (double)sfz + (double)symbol / 64.0;          /* Unterrahmen */
    double s = u->snr_db;
    if (u->profil == 1 && u->n_punkte) {
        double r = u->p_db[u->n_punkte - 1u];
        if (t < (double)u->p_sfz[0]) r = u->p_db[0];
        for (unsigned i = 0; i + 1u < u->n_punkte; i++)
            if (t >= (double)u->p_sfz[i] && t < (double)u->p_sfz[i + 1u]) {
                double a = (t - (double)u->p_sfz[i]) / (double)(u->p_sfz[i + 1u] - u->p_sfz[i]);
                r = u->p_db[i] + a * (u->p_db[i + 1u] - u->p_db[i]);
                break;
            }
        s += r;
    } else if (u->profil == 2) {
        double p = 2.0 * PI * u->huelle_hz * t * 0.017 + u->huelle_phase;
        double re = 1.0 + 0.76 * cos(p) + 0.21 * cos(2.44 - p) + 0.056 * cos(-1.73 - 2.0 * p);
        double im = 0.76 * sin(p) + 0.21 * sin(2.44 - p) + 0.056 * sin(-1.73 - 2.0 * p);
        double g2 = (re * re + im * im) / (1.0 + 0.76 * 0.76 + 0.21 * 0.21 + 0.056 * 0.056);
        if (g2 < 1e-6) g2 = 1e-6;
        s += 10.0 * log10(g2);
    } else if (u->profil == 3 && u->schwund_sf > 0.0) {     /* C3.11: Periode und Hub einstellbar (Kopf) */
        double p = 2.0 * PI * t / u->schwund_sf + u->huelle_phase, hub = u->schwund_hub;
        double re = 1.0 + hub * (0.76 * cos(p) + 0.21 * cos(2.44 - p) + 0.056 * cos(-1.73 - 2.0 * p));
        double im = hub * (0.76 * sin(p) + 0.21 * sin(2.44 - p) + 0.056 * sin(-1.73 - 2.0 * p));
        double g2 = (re * re + im * im) / (1.0 + hub * hub * (0.76 * 0.76 + 0.21 * 0.21 + 0.056 * 0.056));
        if (g2 < 1e-6) g2 = 1e-6;
        s += 10.0 * log10(g2);
    }
    if (ul) s += u->ul_versatz_db;
    return s;
}

/* ------------------------------------------------------------------------------------------------ Dekoder */
static int ra_umkehr_bauen(pe_welt *w);                     /* C3.11, unten */

int pe_init(pe_welt *w, uint64_t zufall)
{
    uint64_t zeile[NGM_RING_BITS], k_lo[NGM_RING_BITS];
    uint8_t k_hi[NGM_RING_BITS];
    w->zufall = zufall ? zufall : 0x9E3779B97F4A7C15ULL;
    memset(w->plan_ok, 0, sizeof w->plan_ok);
    w->dl_bloecke = w->ul_erwartet = w->ul_kollision = w->ul_ohne_plan = w->ul_leer = 0;
    w->crc_falsch_gebaut = w->dekodier_fehler = w->ra_gesendet = w->ra_erkannt = w->ra_kollision = w->bs_neustarts = 0;
    memset(w->dl_n, 0, sizeof w->dl_n);
    memset(w->dl_f, 0, sizeof w->dl_f);
    memset(w->ul_n, 0, sizeof w->ul_n);
    memset(w->ul_f, 0, sizeof w->ul_f);
    memset(w->stufe_abw, 0, sizeof w->stufe_abw);
    w->plan_n = 0;
    w->plan_ns_summe = w->plan_ns_max = 0.0;
    /* C2 */
    w->p_ton_fa = NGM_TON_PFA;
    w->p_ton_spaet = 0.0;
    w->ton_bezug = 0;
    w->spaet_da = 0;
    for (unsigned i = 0; i < NGM_HARQ_PLAETZE; i++) puffer_neu(&w->bs_komb[i]);
    w->ton_pakete = w->ton_ohne_bezug = w->ton_spaet = 0;
    w->toene_gesendet = w->toene_verfehlt = w->ton_fa = w->fa_quittung = w->sr_toene = 0;
    w->komb_muell_dl = w->komb_muell_ul = w->rv_fehler = w->ndi_fehler = 0;
    w->dl_erst_n = w->dl_erst_f = w->ul_erst_n = w->ul_erst_f = 0;
    w->dl_wdh_n = w->dl_wdh_f = w->ul_wdh_n = w->ul_wdh_f = 0;
    w->dl_doppel = 0;
    w->gemischt_fehler = w->neu_rv_fehler = 0;
    w->jetzt_sym = 0;
    w->p_plan_weg = w->p_sendung_weg = w->p_ul_verloren = 0.0;
    w->stoer_ab = 0;
    w->drop_da = 0;
    w->drop_sfz = 0;
    w->plaene_weg = w->sendungen_weg = w->ul_verloren = 0;
    memset(w->erst_sfz, 0, sizeof w->erst_sfz);
    w->frist_fehler = w->send_max_fehler = 0;
    w->neu_nach_signal = 0;
    /* C3.11 (die Schalter und Zähler stehen nach dem memset des Aufrufers auf 0) */
    w->gemischt_max = NGM_GEMISCHT_MAX_STUFE;
    w->bs_start_da = 0;
    w->ra_inv_da = (ra_umkehr_bauen(w) == 0) ? 1 : 0;
    for (unsigned j = 0; j < NGM_RING_BITS; j++) {
        zeile[j] = 0;
        k_lo[j] = (j < 64u) ? (1ULL << j) : 0u;
        k_hi[j] = (j >= 64u) ? (uint8_t)(1u << (j - 64u)) : 0u;
    }
    for (unsigned t = 0; t < 36u; t++) {                    /* Spalte t = Nutzbit t (Bit 35 − t des Blocks) */
        uint8_t ring[NGM_RING_BYTES];
        ngm_dci_ring(1ULL << (35u - t), ring);
        for (unsigned j = 0; j < NGM_RING_BITS; j++)
            if (ngm_dci_ringbit(ring, j)) zeile[j] |= 1ULL << t;
    }
    for (unsigned c = 0; c < 36u; c++) {                    /* Gauß-Jordan über GF(2) */
        unsigned p = c;
        while (p < NGM_RING_BITS && !((zeile[p] >> c) & 1u)) p++;
        if (p == NGM_RING_BITS) return -1;
        uint64_t tz = zeile[p], tl = k_lo[p];
        uint8_t th = k_hi[p];
        zeile[p] = zeile[c];
        k_lo[p] = k_lo[c];
        k_hi[p] = k_hi[c];
        zeile[c] = tz;
        k_lo[c] = tl;
        k_hi[c] = th;
        for (unsigned j = 0; j < NGM_RING_BITS; j++)
            if (j != c && ((zeile[j] >> c) & 1u)) {
                zeile[j] ^= zeile[c];
                k_lo[j] ^= k_lo[c];
                k_hi[j] = (uint8_t)(k_hi[j] ^ k_hi[c]);
            }
    }
    for (unsigned c = 0; c < 36u; c++) {
        if (zeile[c] != (1ULL << c)) return -1;
        w->inv_lo[c] = k_lo[c];
        w->inv_hi[c] = k_hi[c];
    }
    return 0;
}

/* C3.11: Umkehrung des Rings der Anfrage (34 Blockbit → 102 Ringbit, Kode T3), gebaut aus ngm_ra_ring wie oben die
 * des Steuerworts; −1, wenn der Kode nicht den Rang 34 hat */
static int ra_umkehr_bauen(pe_welt *w)
{
    uint64_t zeile[NGM_RA_RING_BITS], k_lo[NGM_RA_RING_BITS], k_hi[NGM_RA_RING_BITS];
    for (unsigned j = 0; j < NGM_RA_RING_BITS; j++) {
        zeile[j] = 0;
        k_lo[j] = (j < 64u) ? (1ULL << j) : 0u;
        k_hi[j] = (j >= 64u) ? (1ULL << (j - 64u)) : 0u;
    }
    for (unsigned t = 0; t < 34u; t++) {                    /* Spalte t = Blockbit 33 − t */
        uint8_t ring[NGM_RING_BYTES];
        (void)ngm_ra_ring(1ULL << (33u - t), ring);
        for (unsigned j = 0; j < NGM_RA_RING_BITS; j++)
            if (ngm_t3_ringbit(ring, NGM_RA_RING_BITS, j)) zeile[j] |= 1ULL << t;
    }
    for (unsigned c = 0; c < 34u; c++) {                    /* Gauß-Jordan über GF(2) */
        unsigned p = c;
        while (p < NGM_RA_RING_BITS && !((zeile[p] >> c) & 1u)) p++;
        if (p == NGM_RA_RING_BITS) return -1;
        uint64_t tz = zeile[p], tl = k_lo[p], th = k_hi[p];
        zeile[p] = zeile[c];
        k_lo[p] = k_lo[c];
        k_hi[p] = k_hi[c];
        zeile[c] = tz;
        k_lo[c] = tl;
        k_hi[c] = th;
        for (unsigned j = 0; j < NGM_RA_RING_BITS; j++)
            if (j != c && ((zeile[j] >> c) & 1u)) {
                zeile[j] ^= zeile[c];
                k_lo[j] ^= k_lo[c];
                k_hi[j] ^= k_hi[c];
            }
    }
    for (unsigned c = 0; c < 34u; c++) {
        if (zeile[c] != (1ULL << c)) return -1;
        w->ra_inv_lo[c] = k_lo[c];
        w->ra_inv_hi[c] = k_hi[c];
    }
    return 0;
}

uint64_t pe_ra_dekodieren(const pe_welt *w, const uint8_t ring[NGM_RING_BYTES])
{
    uint64_t lo = 0, hi = 0, blk = 0;
    for (unsigned i = 0; i < 8u; i++) lo |= (uint64_t)ring[i] << (8u * i);
    for (unsigned i = 8; i < 13u; i++) hi |= (uint64_t)ring[i] << (8u * (i - 8u));
    for (unsigned c = 0; c < 34u; c++) {
        unsigned b = paritaet64(lo & w->ra_inv_lo[c]) ^ paritaet64(hi & w->ra_inv_hi[c]);
        blk |= (uint64_t)b << (33u - c);
    }
    return blk;
}

uint64_t pe_dekodieren(const pe_welt *w, const uint8_t ring[NGM_RING_BYTES])
{
    uint64_t lo = 0, blk = 0;
    for (unsigned i = 0; i < 8u; i++) lo |= (uint64_t)ring[i] << (8u * i);
    for (unsigned c = 0; c < 36u; c++) {
        unsigned b = paritaet64(lo & w->inv_lo[c]) ^ paritaet64((uint64_t)(ring[8] & w->inv_hi[c]));
        blk |= (uint64_t)b << (35u - c);
    }
    return blk;
}

/* ------------------------------------------------------------------------------------------------ C2: PL des UE */
/* PL-Zustand eines UE wie nach dem Einschalten (ng_rst): Merker, Puffer und Register 0 */
static void pl_ruecksetzen(pe_ue *u)
{
    memset(u->pl_b, 0, sizeof u->pl_b);
    memset(u->pl_n, 0, sizeof u->pl_n);
    memset(u->pl_g, 0, sizeof u->pl_g);
    for (unsigned p = 0; p < NGM_HARQ_N; p++) puffer_neu(&u->komb[p]);
    memset(u->z, 0, sizeof u->z);
    memset(u->ok, 0, sizeof u->ok);
    u->z3n = u->z3 = u->ok3 = u->e23 = 0;
    u->sfm = u->sf3 = 0;
    u->t2_akt = 0;
    u->reg_sr = u->reg_srt1 = u->reg_qart = u->reg_srton = 0;
    u->ue_ton_da = 0;
    u->ue_ton_wert = 0;
    u->rs_alt = 0;
}

/* was die Andockschicht nach jedem Einstieg der UE-MAC tut (C2-Naht §9): UE_TON nur bei Änderung des Werts schreiben,
 * NG_HARQ.clr bei der Flanke von harq_ruecksetzen */
/* C4 (Kopf): wahre Verspätung des UE in 1/8 ohne Zeitvorhalt – Laufzeit, Drift und Sprung der Epoche. Ohne Sprung genau
 * der Ausdruck des Stands C3 (8·(Laufzeit + Drift·K)). */
/* C4c (Kopf): Bruchteil des UE-Rasters in Unterrahmen K, Abtastwerte; > 0 = Raster des UE später */
static double pe_raster_f(const pe_ue *u, uint32_t K)
{
    return u->raster * (double)K - floor(u->raster * (double)(K & ~7u) + 0.5);
}

/* C4e "Ausflug" (pe_ue.ausflug ≠ 0, Szenario c4_ausflug): in den Zweierblöcken ⌊K/2⌋, die die Streufunktion trifft (nie
 * zwei hintereinander), liegt das UL des UE um ±8/8 oder ±14/8 daneben – der Fehlgriff der Synchronisation, den das UE
 * nach zwei Unterrahmen selbst ausgleicht (Luftprobe 7; 14 statt 16, damit die Pakete im Fenster des Ersatzes −20 … +12
 * bleiben). Ohne Zufallszug, damit alle anderen Szenarien Zeile für Zeile bleiben. */
static unsigned pe_ausflug_treffer(const pe_ue *u, uint32_t block)
{
    uint32_t h = block * 2654435761u;
    h ^= h >> 15;
    return ((h >> 8) % u->ausflug) ? 0u : 1u + (h & 3u);
}

static int pe_ausflug8(const pe_ue *u, uint32_t K)
{
    if (!u->ausflug) return 0;
    const unsigned t = pe_ausflug_treffer(u, K >> 1);
    if (!t || pe_ausflug_treffer(u, (K >> 1) - 1u)) return 0;
    const int betrag = ((t - 1u) & 2u) ? 8 : 14;
    return ((t - 1u) & 1u) ? betrag : -betrag;
}

static double pe_lz8(const pe_ue *u, uint32_t K)
{
    double l = 8.0 * (u->laufzeit + u->drift * (double)K);
    if (u->sprung_sfz && (int32_t)(K - u->sprung_sfz) >= 0) l += (double)u->sprung8;
    if (u->raster != 0.0) l += 8.0 * pe_raster_f(u, K);      /* C4c: das UL hängt am Raster des UE */
    l += (double)pe_ausflug8(u, K);                          /* C4e */
    return l;
}

/* C4 (Naht §2.6): NG_TA, NG_PEGEL, NG_STELL_AB aus den Registern des UE übernehmen; anwenden = 1 im Lauf von UL K: ein
 * fälliger Stellzeitpunkt (stell_sfz ≤ K) gilt für diesen Unterrahmen */
static void c4_stellen(pe_ue *u, const ngm_ue_regs *r, uint32_t K, int anwenden)
{
    if (r->stell) {
        u->stell_da = 1;
        u->stell_sfz = r->stell_sfz;
        u->ta8_neu = r->ta8;
        u->pegel4_neu = r->pegel;
    }
    if (anwenden && u->stell_da && (int32_t)(K - u->stell_sfz) >= 0) {
        u->ta8_ist = u->ta8_neu;
        if (u->pegel4_ist != u->pegel4_neu) u->pegel4_sfz = K;   /* C4m */
        u->pegel4_ist = u->pegel4_neu;
        u->stell_da = 0;
    }
}

static void andocken(pe_welt *w, pe_ue *u)
{
    ngm_ue_regs rg;
    if (!w->harq && !w->ton) return;
    memset(&rg, 0, sizeof rg);
    ngm_ue_register(u->mac, &rg);
    if (w->ton) {
        uint32_t wert = (rg.sr ? 1u : 0u) | (rg.sr_t1 ? 2u : 0u) | ((uint32_t)(rg.quittungsart & 3u) << 4) |
                        ((uint32_t)(rg.sr_ton & 63u) << 8);                       /* pl_ue_ton_wert, C2-Naht §6 */
        if (!u->ue_ton_da || wert != u->ue_ton_wert) {
            u->ue_ton_da = 1;
            u->ue_ton_wert = wert;
            if (rg.sr && !u->reg_sr) u->sr_geschrieben++;
            u->reg_sr = rg.sr ? 1u : 0u;
            u->reg_srt1 = rg.sr_t1 ? 1u : 0u;
            u->reg_qart = (uint8_t)(rg.quittungsart & 3u);
            u->reg_srton = (uint8_t)(rg.sr_ton & 63u);
        }
    }
    if (w->harq) {
        if (rg.harq_ruecksetzen && !u->rs_alt) {            /* NG_HARQ.clr: alle Prozesse unbekannt */
            memset(u->pl_b, 0, sizeof u->pl_b);
            memset(u->pl_g, 0, sizeof u->pl_g);
            u->harq_clr++;
        }
        u->rs_alt = rg.harq_ruecksetzen ? 1u : 0u;
    }
}

/* Tonregel des UE-PL am Punkt B eines Tonsymbols (C2-Naht §2.3 Tabelle, §3.2 Merker). senden = UE-Rolle sendet
 * (angemeldet, eingeschaltet). Liefert die Töne des Symbols als Maske (Bit t = Ton t). */
uint64_t pe_ue_ton(pe_ue *u, int t2, int senden)
{
    uint64_t m = 0;
    unsigned qart = u->reg_qart, srton = u->reg_srton;
    int srg = (srton >= NGM_SR_TON_MIN && srton <= NGM_SR_TON_MAX) ? 1 : 0;
    int sr = (u->reg_sr && srg) ? 1 : 0;
    if (!t2) {                                              /* T1: Art F quittiert D0/D1, sonst nur SR mit sr_t1 */
        if (qart == NGM_QART_F) {
            int s0 = u->z[0], s1 = u->z[1];
            if (!u->e23 && senden) {
                if (s0 || s1) {
                    int alle = (!s0 || u->ok[0]) && (!s1 || u->ok[1]);
                    unsigned qs = s0 ? 0u : 1u;
                    if (alle) m |= 1ULL << (2u * qs + (sr ? 1u : 0u));
                    else if (sr) m |= 1ULL << srton;
                } else if (sr) {
                    m |= 1ULL << srton;
                }
                if (sr) u->reg_sr = 0;                      /* ue_sr_done */
            }
            u->z[0] = u->z[1] = 0;                          /* nach Punkt B von T1 bei Art F */
        } else if (!u->e23 && senden && sr && u->reg_srt1) {
            m |= 1ULL << srton;
            u->reg_sr = 0;
        }
        return m;
    }
    u->t2_akt = 0;
    if (qart == NGM_QART_E || qart == NGM_QART_B) {         /* T2: D0 … D2 dieses und D3 des vorigen Unterrahmens */
        int s[4] = { u->z[0], u->z[1], u->z[2], u->z3 }, o[4] = { u->ok[0], u->ok[1], u->ok[2], u->ok3 };
        if ((s[0] || s[1] || s[2] || s[3]) && senden) {
            u->t2_akt = 1;                                  /* PTT angefordert, gleich ob ein Ton entsteht: Klasse KT */
            if (qart == NGM_QART_E) {
                for (unsigned q = 0; q < 4u; q++)
                    if (s[q] && o[q]) m |= 1ULL << (2u * q);
                if (sr) m |= 1ULL << srton;
            } else {
                int alle = 1;
                unsigned qs = 4u;
                for (unsigned q = 0; q < 4u; q++) {
                    if (!s[q]) continue;
                    if (qs == 4u) qs = q;
                    if (!o[q]) alle = 0;
                }
                if (alle) m |= 1ULL << (2u * qs + (sr ? 1u : 0u));
                else if (sr) m |= 1ULL << srton;
            }
            if (sr) u->reg_sr = 0;
        }
    }
    u->z[0] = u->z[1] = u->z[2] = 0;                        /* nach Punkt B von T2 (immer) */
    u->ok[0] = u->ok[1] = u->ok[2] = 0;
    u->e23 = 0;
    u->z3 = u->z3n;
    u->sf3 = u->sfm;
    u->ok3 = 0;
    u->z3n = 0;
    return m;
}

/* Tonsymbol (K, T1/T2): alle UE senden nach ihrer Regel, die BS erkennt mit Verfehl- und Fehlalarmrate → Paket Typ 8 */
static void ton_liefern(pe_welt *w, uint32_t K, int t2)
{
    ngm_ton_paket pk;
    uint64_t belegt = 0, erkannt = 0;
    memset(&pk, 0, sizeof pk);
    pk.sfz = K;
    pk.symbol = t2 ? NGM_TON_T2 : NGM_TON_T1;
    for (int i = 0; i < w->n_ue; i++) {
        pe_ue *u = &w->ue[i];
        ngm_ue_regs rg;
        if (!u->an) continue;
        memset(&rg, 0, sizeof rg);
        ngm_ue_register(u->mac, &rg);
        uint64_t m = pe_ue_ton(u, t2, rg.angemeldet ? 1 : 0);
        unsigned zahl = 0;
        if (!m) continue;
        for (unsigned t = 0; t < NGM_TON_ZAHL; t++) zahl += (unsigned)((m >> t) & 1u);
        /* T2 von UL K liegt bei DL K + 1/0, T1 bei DL K/48 */
        double snr = t2 ? pe_snr(u, K + 1u, 0, 1) : pe_snr(u, K, 48, 1);
        double pv = pe_ton_verfehlt(zahl, snr);
        for (unsigned t = 0; t < NGM_TON_ZAHL; t++) {
            if (!((m >> t) & 1u)) continue;
            w->toene_gesendet++;
            u->toene++;
            if (t >= NGM_SR_TON_MIN || (t & 1u)) {
                w->sr_toene++;
                u->sr_gesendet++;
            }
            if (pe_zufall(w) < pv) {
                w->toene_verfehlt++;
                continue;
            }
            erkannt |= 1ULL << t;
            double pg = 2.0 * (snr + 10.0 * log10((double)NGM_TON_ZAHL / (double)zahl));   /* 0,5 dB über dem Rauschen */
            pk.pegel[t] = (uint8_t)(pg < 0.0 ? 0.0 : (pg > 255.0 ? 255.0 : pg));
        }
        belegt |= m;
    }
    for (unsigned t = 0; t < NGM_TON_ZAHL; t++) {           /* Fehlalarm je leerem Ton */
        if ((belegt >> t) & 1u) continue;
        if (pe_zufall(w) >= w->p_ton_fa) continue;
        if (!w->ton_bezug) continue;
        erkannt |= 1ULL << t;
        {   /* Pegel eines Fehlalarms (S, Kopf): E/N0 = c + Exp(1) über der Schwelle c = 8,0 → 0,5-dB-Schritte, ≥ 18 */
            double x = pe_zufall(w);
            double pg = 20.0 * log10(TON_C_SCHWELLE - log(x < 1e-300 ? 1e-300 : x));
            pk.pegel[t] = (uint8_t)(pg > 255.0 ? 255.0 : pg + 0.5);
        }
        w->ton_fa++;
        if (t < 8u) w->fa_quittung++;
    }
    w->ton_pakete++;
    if (w->ton_bezug) {
        pk.maske = erkannt;
        pk.rausch = 30000;
    } else {                                                /* ohne Rauschbezug erkennt ng_ton_det nichts (TF E-T10) */
        memset(pk.pegel, 0, sizeof pk.pegel);
        w->ton_ohne_bezug++;
    }
    if (!t2 && w->p_ton_spaet > 0.0 && pe_zufall(w) < w->p_ton_spaet) {
        w->spaet = pk;                                      /* das T1-Paket verfehlt den Tick */
        w->spaet_da = 1;
        w->ton_spaet++;
        return;
    }
    ngm_bs_ton(w->bs, &pk);
}

/* ------------------------------------------------------------------------------------------------ Steuerbereich */
/* C3 (Kopf): Paket Typ 11 mit dem Systemblock von DL-SF0 des Unterrahmens K0 an das UE u, vor ngm_ue_steuer von K0 + 1 */
static void sb_liefern(pe_welt *w, pe_ue *u, uint32_t K0)
{
    const ngm_plan *p0 = pe_plan_von(w, K0);
    ngm_ue_regs rg;
    ngm_sb_paket pk;
    memset(&rg, 0, sizeof rg);
    ngm_ue_register(u->mac, &rg);
    if (!rg.sb_lesen) return;                               /* NG_UE_ID.sb_lesen = 0: kein Auftrag Form 2, kein Paket */
    double snr = pe_snr(u, K0, 54, 0);
    int gut = (p0 && p0->sb.gueltig) ? 1 : 0;
    if (gut && pe_zufall(w) < pe_sb_fehler(snr)) gut = 0;
    if (gut && w->p_sb_verlust > 0.0 && pe_zufall(w) < w->p_sb_verlust) gut = 0;
    if (gut && K0 >= w->sb_weg_ab && K0 < w->sb_weg_bis) gut = 0;
    memset(&pk, 0, sizeof pk);
    pk.sfz = K0;
    pk.verloren = 0;
    pk.snr_db = snr + w->mess_db * pe_gauss(w);
    pk.tau8 = 0;
    pk.cfo_hz = 0.0;
    if (gut) {
        uint64_t n = p0->sb.nutz & 0xFFFFFFFFFFFFULL;
        pk.crc_ok = 1;
        pk.block = (n << 16) | (uint64_t)crc_eigen(n, 48, 0x1021u, 16u);
        u->sb_gut = 1;
        u->sb_offen = (uint8_t)((n >> 13) & 1u);
        u->sb_gut_sfz = K0;
        w->sb_gelesen++;
    } else {
        pk.crc_ok = 0;                                      /* nichts gesendet oder falsch dekodiert: ungültig, Block 0 */
        pk.block = 0;
        w->sb_falsch++;
    }
    ngm_ue_systemblock(u->mac, &pk);
}

static void steuer(pe_welt *w, uint32_t K)
{
    const ngm_plan *pl = pe_plan_von(w, K);
    for (int i = 0; i < w->n_ue; i++) {
        pe_ue *u = &w->ue[i];
        if (!u->an) continue;
        ngm_sw_paket sp;
        ngm_ue_regs rg;
        uint8_t ul_rv[NGM_SCHLITZE], ul_da[NGM_SCHLITZE];
        memset(&sp, 0, sizeof sp);
        memset(&rg, 0, sizeof rg);
        memset(ul_rv, 0, sizeof ul_rv);
        memset(ul_da, 0, sizeof ul_da);
        sp.sfz = K;
        sp.snr_db = pe_snr(u, K, 2, 0) + w->mess_db * pe_gauss(w);
        sp.tau8 = 0;
        sp.cfo_hz = 0.0;
        for (unsigned k = 0; k < NGM_SCHLITZE; k++) u->dl_erw[k].gueltig = 0;
        u->dl_erw_sfz = K;
        if (w->ra_neu) {                                    /* C3 (Kopf): Systemblock von DL-SF0, Sperre der Andockschicht */
            if ((K % NGM_SF_JE_RAHMEN) == 1u) sb_liefern(w, u, K - 1u);
            sp.ra_sperre = (K < w->ra_sperre_bis) ? 1u : 0u;
        }
        ngm_ue_register(u->mac, &rg);
        u->lo_kum += rg.lo_schritt_hz;                       /* C4g: die Schritte des vorigen Laufs (c4_lauf setzt sie je Lauf
                                                              * zurück); RF3: sofort am Sende-LO */
        const int ks = u->sond_da && u->sond_sfz == K - 1u;  /* C4b: Sondierung in UL K − 1 – Klasse KS (Kopf) */
        if (ks) sp.snr_db = NAN;
        if (u->raster != 0.0 && !ks) {                       /* C4c (Kopf): DL-Zeitlage der SREF am Raster des UE */
            sp.tau8 = (int)lround(-8.0 * pe_raster_f(u, K)) + (int)(zz(w) % 3u) - 1;
            if (pe_zufall(w) < 1.0 / 500.0) {
                sp.tau8 = -14;
                u->raster_ausreisser++;
            }
            if (u->raster_rausch)                            /* C4f: schwacher Pegel – Summe dreier gleichverteilter Werte */
                for (int q = 0; q < 3; q++)                  /* (glockenförmig; gleichverteilt hätte der Schätzer keine Mitte) */
                    sp.tau8 += (int)(zz(w) % (2u * (unsigned)u->raster_rausch + 1u)) - u->raster_rausch;
        }
        if (u->raster != 0.0 && u->raster_pl) {              /* C4f: das PL meldet den Schritt des Rasters */
            const long nr = (long)floor(u->raster * (double)(K & ~7u) + 0.5);
            const int8_t dt = u->raster_n_da ? (int8_t)(u->raster_n - nr) : 0;   /* Raster später = tau kleiner = dt > 0 … */
            u->raster_n = nr;                                /* … hier: f fällt um 1, tau steigt um 8/8, also dt = −1 */
            u->raster_n_da = 1;
            sp.raster_gilt = 1;
            sp.raster_dt = u->raster_pl == 2 ? u->raster_dt_alt : dt;
            u->raster_dt_alt = dt;
        }
        int u2 = gesendet(u, K - 1u, 2);                     /* SE2 (DL 3) liegt im Vorlauf von U2: Klasse KU */
        int kt = (w->ton && u->t2_akt) ? 1 : 0;              /* C2: Ton in T2 von UL K − 1 (DL K/0): Klasse KT, nur SE2 */
        u->t2_akt = 0;
        if (rg.angemeldet) {
            if (kt && u2) u->sf_ktu++;
            else if (kt) u->sf_kt++;
            else if (u2) u->sf_ku++;
            else u->sf_k0++;
        }
        if (pl)
            for (unsigned s = 0; s < NGM_SW_MAX; s++) {
                const ngm_sw_eintrag *e = &pl->sw[s];
                if (!e->gueltig) continue;
                uint64_t blk = pe_dekodieren(w, e->ring);
                uint32_t nutz = (uint32_t)(blk >> 16) & 0xFFFFFu;
                uint16_t ken = (uint16_t)(crc_wort(nutz) ^ (uint16_t)(blk & 0xFFFFu));
                if (ken != e->kennung || nutz != e->nutz) w->dekodier_fehler++;
                if (w->kode_t3) {                           /* C3: Ringlänge 108 und Ring = Kode T3 des Blocks (Kopf) */
                    uint8_t r3[NGM_RING_BYTES];
                    if (pl->ring_l != NGM_RING_BITS_T3 || ngm_dci_ring_t3(blk, r3) != NGM_RING_BITS_T3 ||
                        memcmp(r3, e->ring, NGM_RING_BYTES) != 0)
                        w->wort_ring_fehler++;
                } else if (w->ra_neu && pl->ring_l != NGM_RING_BITS) {
                    w->wort_ring_fehler++;
                }
                uint8_t art;
                int g_eigen = 0, g_befehl = 0;
                if (rg.angemeldet && ken == rg.ek) art = NGM_KA_EK;
                else if (rg.angemeldet && rg.rund_lesen && ken == NGM_EK_RUND) art = NGM_KA_RUND;
                else if (!rg.angemeldet && ken == NGM_EK_ANMELD) art = NGM_KA_ANMELD;
                else if (rg.angemeldet && ken >= NGM_EK_GRUPPE0 && ken < NGM_EK_GRUPPE0 + NGM_GRUPPEN &&
                         ((rg.g_gilt && ken == NGM_EK_GRUPPE0 + rg.gruppe) || w->gw_fremd)) {   /* C4b: Format G (Kopf) */
                    art = NGM_KA_GRUPPE;
                    g_eigen = rg.g_gilt && ken == NGM_EK_GRUPPE0 + rg.gruppe;
                    for (unsigned x = 0; g_eigen && x < NGM_NUTZER_MAX; x++)   /* Platz = Nutzerindex der BS mod 4 */
                        if (ngm_bs_nutzer_ek(w->bs, x) == (int)rg.ek) {
                            ngm_gw gw;
                            ngm_gw_unpack(nutz, &gw);
                            g_befehl = gw.tpc[x % NGM_GRUPPE_PLAETZE] != 1u || gw.ta[x % NGM_GRUPPE_PLAETZE] != 0;
                        }
                }
                else continue;
                if (ks && art != NGM_KA_GRUPPE) {           /* C4b: Klasse KS – kein Wort lesbar (Kopf) */
                    u->worte_ks++;
                    u->worte_unlesbar++;
                    continue;
                }
                if (art == NGM_KA_GRUPPE &&
                    (ks || (u2 && (e->kand == NGM_KAND_SE2 || e->kand == NGM_KAND_SE012)) || (kt && e->kand != NGM_KAND_SE2))) {
                    if (g_befehl) u->worte_unlesbar++;      /* C4b: Befehl an ein UE, das das Wort nicht liest (Kopf) */
                    if (g_befehl && ks) u->worte_ks++;
                    continue;
                }
                if ((u2 && (e->kand == NGM_KAND_SE2 || e->kand == NGM_KAND_SE012)) || (kt && e->kand != NGM_KAND_SE2)) {
                    u->worte_unlesbar++;
                    continue;
                }
                if (art == NGM_KA_EK) {
                    if (kt) u->worte_kt++;
                    else if (u2) u->worte_ku++;
                    else u->worte_k0++;
                }
                if (w->wort_weg_p && K >= w->stoer_ab && (K % w->wort_weg_p) < w->wort_weg_d) {
                    u->worte_verfehlt++;                    /* C3.11: Totfenster – das UE hört in diesem Unterrahmen kein Wort */
                    continue;
                }
                /* C3: mit kode_t3 die Kurven "T3 fest" je Klasse (Kopf), sonst wie bisher die Kurven T2 */
                double pw = w->kode_t3 ? pe_wort_fehler_t3(e->kand, u2 ? 1u : (kt ? 2u : 0u), pe_snr(u, K, 1, 0))
                                       : pe_wort_fehler(e->kand, u2, pe_snr(u, K, 1, 0));
                if (pe_zufall(w) < pw) {
                    u->worte_verfehlt++;
                    continue;
                }
                u->worte_ok++;
                if (sp.n < NGM_TREFFER_MAX) {
                    sp.t[sp.n].kand = e->kand;
                    sp.t[sp.n].art = art;
                    sp.t[sp.n].block = blk;
                    sp.n++;
                    if (art == NGM_KA_GRUPPE) {             /* C4b: Format G gibt keinen Schlitzsatz (Kopf) */
                        if (g_eigen) u->gw_eigen++;
                        else u->gw_fremd++;
                    }
                }
                if (art == NGM_KA_GRUPPE) continue;
                unsigned m = (nutz >> 15) & 15u, st = (nutz >> 11) & 15u, hq = (nutz >> 8) & 7u, nd = (nutz >> 4) & 15u;
                unsigned rv = NGM_RV_WERT[(nutz >> 2) & 3u], lauf = 0;
                for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
                    if (!((m >> k) & 1u)) continue;
                    if (((nutz >> 19) & 1u) == 0u) {
                        u->dl_erw[k].gueltig = 1;
                        u->dl_erw[k].stufe = (uint8_t)st;
                        u->dl_erw[k].kennung = ken;
                        u->dl_erw[k].art = (art == NGM_KA_EK) ? 1u : 2u;
                        u->dl_erw[k].prozess = (uint8_t)((hq + lauf) % NGM_HARQ_N);
                        u->dl_erw[k].ndi = (uint8_t)((nd >> k) & 1u);
                        u->dl_erw[k].rv = (uint8_t)rv;
                    } else if (art == NGM_KA_EK && !ul_da[k]) {
                        ul_da[k] = 1;
                        ul_rv[k] = (uint8_t)rv;
                    }
                    lauf++;
                }
            }
        if (w->ton) {                                       /* Ereignis A (C2-Naht §3.2) */
            for (unsigned k = 0; k < 3u; k++) {
                u->z[k] = (u->dl_erw[k].gueltig && u->dl_erw[k].art == 1u) ? 1u : 0u;
                u->ok[k] = 0;
            }
            u->z3n = (u->dl_erw[3].gueltig && u->dl_erw[3].art == 1u) ? 1u : 0u;
            u->sfm = K;
            u->e23 = (u->dl_erw[2].gueltig || u->dl_erw[3].gueltig) ? 1u : 0u;
        }
        unsigned h = K & 3u;
        ngm_ue_steuer(u->mac, &sp, &u->tx[h]);
        andocken(w, u);
        u->tx_sfz[h] = K;
        u->tx_ok[h] = 1;
        ngm_ue_register(u->mac, &rg);
        u->tx_ta[h] = rg.ta;
        if (w->fein) {                                      /* C4: Stellwerte für UL K, Zeitlage zählen (Kopf) */
            c4_stellen(u, &rg, K, 1);
            u->tx_ta8[h] = u->ta8_ist;
            u->tx_pegel4[h] = u->pegel4_ist;
            if (rg.angemeldet && (int32_t)(K - w->c4_ab) >= 0) {
                long z = lround(pe_lz8(u, K)) - (long)u->ta8_ist;
                u->zl_sf++;
                if (z - (long)NGM_TAU_SOLL <= 2L && z - (long)NGM_TAU_SOLL >= -2L) u->zl_gut++;
                if (z - (long)NGM_TAU_SOLL <= 4L && z - (long)NGM_TAU_SOLL >= -4L) u->zl_gut4++;   /* C4b */
                if (!pe_ausflug8(u, K) && (z - (long)NGM_TAU_SOLL > 6L || z - (long)NGM_TAU_SOLL < -6L))
                    u->zl_weit++;                            /* C4e */
            }
        }
        u->tx_ek[h] = rg.angemeldet ? rg.ek : 0u;
        if (w->ton && rg.sond && rg.angemeldet && rg.sond_sfz == K) {   /* C4b: UE_TON.sond → Sondiersymbol UL K/32 (Kopf) */
            u->sond_da = 1;
            u->sond_sfz = K;
            u->sond_ta8 = w->fein ? u->ta8_ist : 8 * rg.ta;
            u->sond_pegel4 = w->fein ? u->pegel4_ist : 0;
            u->sond_gesendet++;
        }
        if (w->harq)                                        /* TX_DESC.rv = RV des Worts (H3) */
            for (unsigned k = 0; k < NGM_SCHLITZE; k++)
                if (u->tx[h].ul[k].gueltig && ul_da[k] && u->tx[h].ul[k].rv != ul_rv[k]) w->rv_fehler++;
        if (w->p_sendung_weg > 0.0 && K >= w->stoer_ab) {   /* C2.13: kein COMMIT für die UL-Blöcke von K (Kopf) */
            int hat = 0;
            for (unsigned k = 0; k < NGM_SCHLITZE; k++) hat |= u->tx[h].ul[k].gueltig;
            if (hat && pe_zufall(w) < w->p_sendung_weg) {
                ngm_ue_sendung_verworfen(u->mac, K);
                for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
                    if (!u->tx[h].ul[k].gueltig) continue;
                    if (!w->harq) te_blk(w->te, u->tx[h].ul[k].blk_id, TE_BLK_VERLOREN);   /* sonst hält das UE den Block */
                    u->tx[h].ul[k].gueltig = 0;
                }
                w->sendungen_weg++;
            }
        }
    }
}

/* C3 (Kopf): RA-Fenster der neuen Anmeldung im Unterrahmen K (K mod 8 = 1) – Bursts prüfen, Kollision, Fehlakquisition,
 * Zeitvorhalt in Achteln; Paket Typ 12 an ngm_bs_anfrage */
static void ra_c3(pe_welt *w, uint32_t K)
{
    int s[PE_UE_MAX], n = 0, best = 0;
    double summe = 0.0, lin_b = 0.0;
    uint64_t blk_b = 0;
    unsigned h = K & 3u;
    ngm_ra_paket pk;
    if ((K % NGM_SF_JE_RAHMEN) != 1u) return;
    w->ra_fenster++;
    for (int i = 0; i < w->n_ue; i++)
        if (w->ue[i].an && ra_burst(&w->ue[i], K)) s[n++] = i;
    w->ra_gesendet += (uint64_t)n;
    memset(&pk, 0, sizeof pk);
    pk.sfz = K - 1u;                                        /* Rahmen des RA-Fensters · 8 (UL-SF0; W1: sf = 0) */
    pk.snr_db = -30.0;
    if (n == 0) {                                           /* leeres Fenster: Fehlakquisition der RA-Suche */
        double pf = w->p_ra_falsch + w->p_ra_geist;
        if (pf <= 0.0 || K >= w->ra_stoer_bis) return;
        double z = pe_zufall(w);
        if (z >= pf) return;
        pk.rach_timing = (int)(pe_zufall(w) * 81.0) - 16;   /* im zulässigen Bereich −16 … +64 (C3-Naht §3.4) */
        pk.tau8 = (int)(pe_zufall(w) * 16.0) - 8;
        if (z < w->p_ra_geist) {                            /* der Block besteht die CRC8: Kennung, die es nicht gibt */
            uint32_t k = (uint32_t)(zz(w) >> 20) & NGM_KENNUNG24_MAX;
            pk.crc_ok = 1;
            pk.block = ngm_ra_block(ngm_ra_pack(k ? k : 1u, 0u));
            w->ra_geister++;
        } else {
            pk.crc_ok = 0;
            pk.block = zz(w) & 0x3FFFFFFFFULL;
            w->ra_falsch++;
        }
        w->ra_pakete++;
        ngm_bs_anfrage(w->bs, &pk);
        return;
    }
    for (int j = 0; j < n; j++) {
        pe_ue *u = &w->ue[s[j]];
        uint8_t ring[NGM_RING_BYTES];
        uint64_t blk = pe_ra_dekodieren(w, u->tx[h].ra_ring);
        uint32_t nutz = (uint32_t)((blk >> 8) & 0x3FFFFFFu), ken = nutz >> 2;
        int serie_neu = (!u->ra_bursts || u->an_seit) ? 1 : 0;
        /* C4m (pe_welt.ra_leise): die Anfrage kommt um die Dämpfung des UE schwächer an; anlass[1] = 1 genau dann, wenn
         * sie NGM_RA_LEISE_DB beträgt; andere Werte als 0 und NGM_RA_LEISE_DB und eine Änderung im Rahmen davor sind Fehler */
        const int c4m = w->ra_leise && w->fein;
        const unsigned leise = (c4m && u->pegel4_ist == 4 * (int)NGM_RA_LEISE_DB) ? 1u : 0u;
        double lin = pow(10.0, (pe_snr(u, K, 23, 1) - (c4m ? 0.25 * (double)u->pegel4_ist : 0.0)) / 10.0);
        if (c4m) {
            if (leise) w->ra_leise_bursts++;
            else w->ra_laut_bursts++;
            if ((!leise && u->pegel4_ist != 0) || (int32_t)(K - u->pegel4_sfz) < (int32_t)NGM_SF_JE_RAHMEN)
                w->ra_pegel_fehler++;
        }
        /* N5, N6: Ring = Kode T3 der Anfrage, CRC8, Kennung ≠ 0, anlass, TIMING_ADVANCE = 0 */
        if (!w->ra_inv_da || ngm_ra_ring(blk, ring) != NGM_RA_RING_BITS ||
            memcmp(ring, u->tx[h].ra_ring, NGM_RING_BYTES) != 0 ||
            crc_eigen(nutz, 26, 0x9Bu, 8u) != (unsigned)(blk & 0xFFu) || ken == 0u ||
            (nutz & 3u) != ((u->war_an ? 1u : 0u) | (leise << 1)) || u->tx_ta[h] != 0)
            w->ra_ring_fehler++;
        /* N3 b: gültiger Systemblock mit ra_offen = 1; N3 a: nicht, während die Andockschicht sperrt */
        if (!w->ohne_sb && !(u->sb_gut && u->sb_offen &&
                             (int32_t)(K - u->sb_gut_sfz) <= (int32_t)(NGM_SB_GILT_RAHMEN * NGM_SF_JE_RAHMEN)))
            w->ra_ohne_sb++;
        if (K < w->ra_sperre_bis) w->ra_in_sperre++;
        /* N7: Abstand mindestens die Antwortfrist; N6: eine Kennung je Serie, höchstens NGM_RA_SERIE_MAX Bursts */
        if (u->ra_da && (int32_t)(K - u->ra_sfz) < (int32_t)(NGM_RA_ANTWORT_RAHMEN * NGM_SF_JE_RAHMEN)) w->ra_serie_fehler++;
        if (!serie_neu && ken == u->ra_kennung) {
            if (u->ra_bursts >= NGM_RA_SERIE_MAX) w->ra_serie_fehler++;       /* neunter Burst mit derselben Kennung */
            else u->ra_bursts++;
        } else {
            if (!serie_neu && u->ra_bursts < NGM_RA_SERIE_MAX) w->ra_serie_fehler++;   /* Wechsel mitten in der Serie */
            u->ra_bursts = 1;
            u->ra_kennung = ken;
        }
        u->an_seit = 0;
        u->ra_da = 1;
        u->ra_sfz = K;
        summe += lin;
        if (j == 0 || lin > lin_b) {
            best = j;
            lin_b = lin;
            blk_b = blk;
        }
    }
    if (n > 1) w->ra_kollision++;
    {
        const pe_ue *u = &w->ue[s[best]];
        double snr = 10.0 * log10(lin_b), sinr = 10.0 * log10(lin_b / (1.0 + summe - lin_b));
        if (w->ra_ueber_db > 0.0 && snr > w->ra_ueber_db) {  /* C4m: Empfänger übersteuert – kein Paket */
            w->ra_uebersteuert++;
            return;
        }
        if (pe_zufall(w) < pe_ra_verpasst_satz(w->ra_thr ? 1u : 0u, snr)) {   /* die Sync fängt ihn nicht: kein Paket */
            w->ra_nicht_gefangen++;
            return;
        }
        int ok = (pe_zufall(w) >= pe_ra_fehler(sinr)) ? 1 : 0;
        long l8 = lround(pe_lz8(u, K));                     /* wahre Verspätung in 1/8 (TIMING_ADVANCE 0) */
        double zj = pe_zufall(w);
        int sprung = (zj < RA_SPRUNG_FRUEH) ? -1 : ((zj < RA_SPRUNG_FRUEH + RA_SPRUNG_SPAET) ? 1 : 0);
        int rt = (int)((l8 + 4) / 8) + sprung;              /* Akzeptanzindex der Sync: nächster Abtastwert ± Sprung */
        pk.rach_timing = rt;
        pk.tau8 = (int)l8 - 8 * rt;                         /* 8·rach_timing + τ8 bleibt die wahre Verspätung (Kopf) */
        pk.snr_db = sinr + w->mess_db * pe_gauss(w);
        pk.crc_ok = ok ? 1u : 0u;
        pk.block = ok ? blk_b : (zz(w) & 0x3FFFFFFFFULL);
        if (ok) w->ra_erkannt++;
        w->ra_pakete++;
        ngm_bs_anfrage(w->bs, &pk);
    }
}

static void ra(pe_welt *w, uint32_t K)
{
    int s[PE_UE_MAX], n = 0;
    if (w->ra_neu) {                                        /* C3: neue Anmeldung (Kopf) */
        ra_c3(w, K);
        return;
    }
    if ((K % NGM_SF_JE_RAHMEN) != 1u) return;
    for (int i = 0; i < w->n_ue; i++)
        if (w->ue[i].an && ra_burst(&w->ue[i], K)) s[n++] = i;
    w->ra_gesendet += (uint64_t)n;
    if (n == 0) return;
    if (n > 1) {                                            /* Bursts überlagern sich: keiner erkannt (Annahme) */
        w->ra_kollision++;
        return;
    }
    pe_ue *u = &w->ue[s[0]];
    if (pe_zufall(w) < p_fehler(pe_snr(u, K, 23, 1), RA10P, RA1P)) return;
    (void)pe_gauss(w);                                      /* C3.20: Zufallsfolge wie vorher (Zeitlage des Bursts) */
    w->ra_erkannt++;
    /* C3.20: der alte RA-Einstieg ngm_bs_ra ist entfallen (ng/mac/src); der erkannte Burst erreicht die MAC nicht mehr –
     * Läufe mit ra_neu = 0 melden kein UE mehr an */
}

/* ------------------------------------------------------------------------------------------------ Datenschlitze */
static int dl_blockiert(const pe_ue *u, uint32_t K, unsigned k)
{
    switch (k) {
    case 0:  return gesendet(u, K - 1u, 2) || ra_burst(u, K);
    case 1:  return gesendet(u, K - 1u, 3) || ra_burst(u, K);
    case 2:  return gesendet(u, K, 0);
    default: return gesendet(u, K, 1);
    }
}

static void dl_liefern(pe_welt *w, uint32_t K, unsigned k)
{
    const ngm_plan *pl = pe_plan_von(w, K);
    if (!pl || !pl->dl[k].gueltig) return;
    const ngm_dl_eintrag *e = &pl->dl[k];
    int unicast = e->kennung != NGM_EK_RUND && e->kennung != NGM_EK_ANMELD;
    int gut = 0;
    w->dl_bloecke++;
    w->jetzt_sym = (uint64_t)K * 64u + DL_ENDE[k];
    if (w->te) w->te->jetzt_sym = w->jetzt_sym;
    if (e->stufe >= NGM_STUFEN || e->len != ngm_tbs_bytes(e->stufe) || !block_crc_gut(e->daten, e->len))
        w->crc_falsch_gebaut++;
    if (e->harq && e->wdh && (int32_t)(K - (e->blk_id >> 3)) > (int32_t)NGM_HARQ_FRIST_SF) w->frist_fehler++;   /* H5 */
    int antwort_weg = 0;                                    /* C3: der Block mit Anmeldeantworten geht verloren (N9) */
    if (e->kennung == NGM_EK_ANMELD && w->p_antwort_weg > 0.0 && pe_zufall(w) < w->p_antwort_weg) {
        antwort_weg = 1;
        w->antwort_weg++;
    }
    for (int i = 0; i < w->n_ue; i++) {
        pe_ue *u = &w->ue[i];
        if (!u->an || u->dl_erw_sfz != K || !u->dl_erw[k].gueltig || u->dl_erw[k].kennung != e->kennung) continue;
        ngm_ue_regs rg;
        memset(&rg, 0, sizeof rg);
        ngm_ue_register(u->mac, &rg);
        int verl = 0, gezaehlt = 0;
        unsigned pr = u->dl_erw[k].prozess % NGM_HARQ_N, sendungen = 0, neu = 1;
        if (dl_blockiert(u, K, k)) {
            verl = 1;
            u->dl_hd_verloren++;
        }
        if (u->dl_erw[k].stufe != e->stufe || e->stufe >= NGM_STUFEN) verl = 1;
        if (antwort_weg) verl = 1;
        double snr = pe_snr(u, K, DL_MITTE[k], 0);
        double pf = (e->stufe < NGM_STUFEN) ? p_fehler(snr, LT10[e->stufe], LT1[e->stufe]) : 1.0;
        int nimmt = rg.angemeldet && rg.ek == e->kennung;
        pe_puffer *kb = NULL;                               /* C2: der Softpuffer dieses Schlitzes, sonst NULL */
        if (w->harq && e->stufe < NGM_STUFEN) {             /* C2: Merker und Softpuffer des Platzes (Kopf) */
            pe_puffer *b = &u->komb[pr];
            kb = b;
            if (u->dl_erw[k].art == 1u) {
                int wechsel = !u->pl_b[pr] || u->pl_n[pr] != u->dl_erw[k].ndi;
                if (wechsel) {
                    /* C3.13: nur, solange das UE die Kennung des Blocks noch hält. Befund (c3_neustart mit
                     * MAC_SIM_SAAT = 5): UE 1 wird beim Unterrahmen 500 neu gestartet (NG_HARQ.clr), danach kommt noch
                     * D3 von Unterrahmen 499 mit einer Wiederholung an seine alte EK 0x0002 – das zählte hier als
                     * "Wiederholung mit umgeschaltetem NDI", obwohl MAC und PL einig sind (das UE ist abgemeldet). */
                    if (e->wdh && e->harq && b->blk == e->blk_id && b->n && nimmt) w->ndi_fehler++;
                    u->pl_n[pr] = u->dl_erw[k].ndi;
                    u->pl_b[pr] = 1;
                    u->pl_g[pr] = 0;
                }
                neu = u->pl_g[pr] ? 0u : 1u;
                u->pl_g[pr] = 1;
            } else {
                neu = 1;
                u->pl_g[pr] = 0;
            }
            if (neu) {
                puffer_neu(b);
                b->blk = e->blk_id;
            } else if (b->blk != e->blk_id && !b->muell) {
                b->muell = 1;                               /* ein anderer Block im Puffer: MAC und PL sind auseinander */
                w->komb_muell_dl++;
            }
            sendungen = b->n < 3u ? b->n : 3u;
            if (b->n < 255u) b->n++;
            if (u->dl_erw[k].rv != e->rv) w->rv_fehler++;
            if (!verl) {
                b->lin += pow(10.0, snr / 10.0);
                b->rv_maske = (uint8_t)(b->rv_maske | (1u << (e->rv & 3u)));
                if ((e->rv & 3u) == 0u && b->n_rv0 < 255u) b->n_rv0++;
                if (b->n_sig < 255u) b->n_sig++;
                pf = b->muell ? 1.0 : komb_pf(b, e->stufe); /* Kurven der Messung C2.1 (Kopf) */
            }
        }
        if (!verl && unicast && nimmt) {
            gezaehlt = 1;
            w->dl_n[e->stufe]++;
            abweichung(w, 0, e->stufe, snr);
            if (e->wdh) w->dl_wdh_n++;
            else w->dl_erst_n++;
        }
        if (!verl && pe_zufall(w) < pf) {
            verl = 1;
            if (gezaehlt) {
                w->dl_f[e->stufe]++;
                if (e->wdh) w->dl_wdh_f++;
                else w->dl_erst_f++;
            }
        }
        if (!verl && kb) kb->gut = 1;                       /* richtig dekodiert: ein Doppel fällt nicht mehr bedingt */
        ngm_rx_paket p;
        memset(&p, 0, sizeof p);
        p.sfz = K;
        p.typ = unicast ? 0u : 1u;
        p.schlitz = (uint8_t)k;
        p.stufe = e->stufe;
        p.crc_ok = verl ? 0u : 1u;
        p.verloren = 0;
        p.kennung = e->kennung;
        p.len = e->len;
        p.daten = e->daten;
        p.snr_db = snr + w->mess_db * pe_gauss(w);
        p.tau8 = 0;
        p.cfo_hz = 0.0;
        if (w->harq) {                                      /* W1.rv, W5 (C2-Naht §7.5) */
            p.rv = u->dl_erw[k].rv;
            p.prozess = (uint8_t)pr;
            p.neu = (uint8_t)neu;
            p.sendungen = (uint8_t)sendungen;
            p.platz = (uint8_t)pr;
        }
        u->dl_bloecke++;
        if (!verl) u->dl_gut++;
        if (!verl && unicast && nimmt && te_blk_status(w->te, e->blk_id) == TE_BLK_GUT) {
            w->dl_doppel++;                                 /* die BS hat die Quittung verpasst und wiederholt */
            u->dl_doppel++;
        }
        ngm_ue_paket(u->mac, &p);
        andocken(w, u);
        if (w->fein) {                                      /* C4: Anmeldung oder Abmeldung stellt sofort (RZ4) */
            ngm_ue_regs r3;
            memset(&r3, 0, sizeof r3);
            ngm_ue_register(u->mac, &r3);
            c4_stellen(u, &r3, K, 0);
        }
        if (w->ra_neu && !rg.angemeldet) {                  /* C3: eben angemeldet? Zeitlage gleich danach (Kopf) */
            ngm_ue_regs r2;
            memset(&r2, 0, sizeof r2);
            ngm_ue_register(u->mac, &r2);
            if (r2.angemeldet) {
                long z = w->fein ? lround(pe_lz8(u, K)) - (long)r2.ta8    /* C4: NG_TA ganz in 1/8 */
                                 : lround(8.0 * (u->laufzeit + u->drift * (double)K)) - 8L * (long)r2.ta;
                if (w->zl_n == 0u || z < (long)w->zl_min) w->zl_min = (int)z;
                if (w->zl_n == 0u || z > (long)w->zl_max) w->zl_max = (int)z;
                w->zl_n++;
                if (z < -8 || z > -1) w->zl_aussen++;
                else w->zl_hist[z + 8]++;
                u->war_an = 1;
                u->an_seit = 1;
            }
        }
        if (w->ton && !verl && u->dl_erw[k].art == 1u) {    /* q_ok_stb (C2-Naht §3.2) */
            if (k < 3u) {
                if (u->z[k] && u->sfm == K) u->ok[k] = 1;
            } else if (u->z3 && u->sf3 == K) {
                u->ok3 = 1;
            }
        }
        if (unicast && nimmt && !verl) gut = 1;
    }
    if (!unicast) te_blk(w->te, e->blk_id, TE_BLK_RUND);
    else if (gut) te_blk(w->te, e->blk_id, TE_BLK_GUT);
    else if (!e->harq) te_blk(w->te, e->blk_id, TE_BLK_VERLOREN);   /* ein gehaltener Block bleibt offen (Kopf) */
}

static void ul_liefern(pe_welt *w, uint32_t K, unsigned k)
{
    static const uint8_t leer[NGM_BLOCK_MAX];
    const ngm_plan *pl = pe_plan_von(w, K);
    const ngm_ul_eintrag *e = (pl && pl->ul[k].gueltig) ? &pl->ul[k] : NULL;
    unsigned h = K & 3u;
    int s[PE_UE_MAX], ns = 0;
    w->jetzt_sym = (uint64_t)K * 64u + UL_ENDE[k];
    if (w->te) w->te->jetzt_sym = w->jetzt_sym;
    for (int i = 0; i < w->n_ue; i++)
        if (w->ue[i].an && gesendet(&w->ue[i], K, k)) s[ns++] = i;
    for (int j = 0; j < ns; j++) {
        const ngm_ul_block *b = &w->ue[s[j]].tx[h].ul[k];
        if (b->stufe >= NGM_STUFEN || b->len != ngm_tbs_bytes(b->stufe) || !block_crc_gut(b->daten, b->len))
            w->crc_falsch_gebaut++;
    }
    if (!e) {
        if (!w->harq)                                       /* mit Wiederholung hält das UE den Block weiter */
            for (int j = 0; j < ns; j++) te_blk(w->te, w->ue[s[j]].tx[h].ul[k].blk_id, TE_BLK_VERLOREN);
        if (ns) w->ul_ohne_plan++;
        return;
    }
    w->ul_erwartet++;
    ngm_rx_paket p;
    pe_puffer *kb = &w->bs_komb[e->platz % NGM_HARQ_PLAETZE];
    unsigned sendungen = 0;
    memset(&p, 0, sizeof p);
    p.sfz = K;
    p.typ = 4;
    p.schlitz = (uint8_t)k;
    p.stufe = e->stufe;
    p.kennung = e->nutzer;
    p.len = (uint16_t)ngm_tbs_bytes(e->stufe);
    p.verloren = 0;
    p.cfo_hz = 0.0;
    if (w->harq) {                                          /* C2: Pufferplatz nach RX_DESC (neu, platz, rv) */
        if (e->neu && e->rv != 0u) w->neu_rv_fehler++;      /* H12 (C2.1): ein Neuanfang trägt rv 0 */
        if (e->neu && e->wdh && kb->n_sig) w->neu_nach_signal++;   /* der Block hatte schon eine RV im Platz */
        if (e->neu) puffer_neu(kb);
        sendungen = kb->n < 3u ? kb->n : 3u;
        if (kb->n < 255u) kb->n++;
        p.rv = e->rv;
        p.neu = e->neu;
        p.platz = e->platz;
        p.sendungen = (uint8_t)sendungen;
    }
    if (ns == 0) {
        p.crc_ok = 0;
        p.snr_db = -30.0;
        p.daten = leer;
        p.tau8 = 0;
        w->ul_leer++;
        if (w->harq) kb->rausch = 1;                        /* der Platz trägt jetzt Rauschen (H12) */
    } else if (ns > 1) {
        p.crc_ok = 0;
        p.snr_db = pe_snr(&w->ue[s[0]], K, UL_MITTE[k], 1);
        p.daten = w->ue[s[0]].tx[h].ul[k].daten;
        p.tau8 = 0;
        w->ul_kollision++;
        if (w->harq) kb->rausch = 1;
        else
            for (int j = 0; j < ns; j++) te_blk(w->te, w->ue[s[j]].tx[h].ul[k].blk_id, TE_BLK_VERLOREN);
    } else if (w->p_ul_verloren > 0.0 && K >= w->stoer_ab && pe_zufall(w) < w->p_ul_verloren) {
        /* C2.13: das PL der BS hat den Schlitz verloren (Kopf) – Paket ohne Inhalt, der Platz ist unbestimmt */
        p.verloren = 3;
        p.len = 0;
        p.crc_ok = 0;
        p.snr_db = -30.0;
        p.daten = leer;
        p.tau8 = 0;
        w->ul_verloren++;
        w->ton_bezug = 1;
        if (w->harq) kb->rausch = 1;
        else te_blk(w->te, w->ue[s[0]].tx[h].ul[k].blk_id, TE_BLK_VERLOREN);
    } else {
        pe_ue *u = &w->ue[s[0]];
        const ngm_ul_block *b = &u->tx[h].ul[k];
        double snr = pe_snr(u, K, UL_MITTE[k], 1);
        double lz = u->laufzeit + u->drift * (double)K;
        int tau = w->fein ? (int)(lround(pe_lz8(u, K)) - (long)u->tx_ta8[h]) + (int)(zz(w) % 3u) - 1   /* C4 */
                          : (int)lround(8.0 * (lz - (double)u->tx_ta[h])) + (int)(zz(w) % 3u) - 1;
        if (w->fein) snr -= 0.25 * (double)u->tx_pegel4[h];   /* C4: UL-SNR = Strecke − Sendedämpfung */
        int richtig = u->tx_ek[h] == e->kennung;
        int bs_nimmt = ngm_bs_nutzer_ek(w->bs, e->nutzer) == (int)e->kennung;
        int verl = !richtig || b->stufe != e->stufe || b->len != p.len || tau > 12 || tau < -20;
        double pf = (e->stufe < NGM_STUFEN) ? p_fehler(snr, LT10[e->stufe], LT1[e->stufe]) : 1.0;
        w->ton_bezug = 1;                                   /* eine UL-Referenz mit Signal: der Rauschring füllt sich */
        if (w->harq && e->stufe < NGM_STUFEN) {
            int fremd = (kb->blk && kb->blk != b->blk_id) ? 1 : 0;
            if ((kb->rausch || fremd) && !kb->muell) {
                kb->muell = 1;                              /* über Rauschen oder einem anderen Block kombiniert */
                w->komb_muell_ul++;
            }
            if (!kb->blk) kb->blk = b->blk_id;
            if (b->rv != e->rv) w->rv_fehler++;
            if (!verl) {
                kb->lin += pow(10.0, snr / 10.0);
                kb->rv_maske = (uint8_t)(kb->rv_maske | (1u << (b->rv & 3u)));
                if ((b->rv & 3u) == 0u && kb->n_rv0 < 255u) kb->n_rv0++;
                if (kb->n_sig < 255u) kb->n_sig++;
                if (kb->n_sig > NGM_HARQ_SEND_MAX) w->send_max_fehler++;   /* H5: nach vier mit Nachweis ist Schluss */
                /* Kurven der Messung C2.1 (Kopf); über Rauschen im Puffer die Klasse 4, über einem anderen Block nie */
                pf = fremd ? 1.0 : komb_pf(kb, e->stufe);
            }
        }
        if (!verl) {
            w->ul_n[e->stufe]++;
            abweichung(w, 1, e->stufe, snr);
            if (e->wdh) w->ul_wdh_n++;
            else w->ul_erst_n++;
            if (pe_zufall(w) < pf) {
                verl = 1;
                w->ul_f[e->stufe]++;
                if (e->wdh) w->ul_wdh_f++;
                else w->ul_erst_f++;
            } else if (w->harq && e->stufe < NGM_STUFEN) {
                kb->gut = 1;
            }
        }
        p.crc_ok = verl ? 0u : 1u;
        p.snr_db = snr + w->mess_db * pe_gauss(w);
        p.tau8 = tau;
        if (u->abl_hz != 0.0) {                              /* C4g: UL-Ablage, wie die BS sie je Paket misst */
            const double wahr = u->abl_hz + (double)u->lo_kum;
            double r = 0.0;
            for (int q = 0; q < 3 && u->abl_rausch; q++) r += (double)((int)(zz(w) % (2u * (unsigned)u->abl_rausch + 1u)) - u->abl_rausch);
            p.cfo_hz = wahr + r;
            if ((int32_t)(K - w->c4_ab) >= 0) {
                u->abl_sf++;
                if (wahr <= 30.0 && wahr >= -30.0) u->abl_gut++;
            }
        }
        p.daten = b->daten;
        u->ul_bloecke++;
        if (!verl) u->ul_gut++;
        u->tau_n++;
        if (tau >= -16 && tau <= 8) u->tau_fenster++;
        if (!verl && bs_nimmt) te_blk(w->te, b->blk_id, TE_BLK_GUT);
        else if (!w->harq) te_blk(w->te, b->blk_id, TE_BLK_VERLOREN);   /* mit Wiederholung bleibt der Block offen */
    }
    if (!p.verloren && !p.crc_ok && p.snr_db < -6.0) {      /* C3.11: "ohne Signal" wie in der MAC (NGM_SIGNAL_MIN_DB) */
        w->ul_ohne_signal++;
        if (w->ul_leer_max && e->nutzer < NGM_NUTZER_MAX) w->leer_war[e->nutzer][e->prozess % NGM_HARQ_N] = 1;
    }
    ngm_bs_paket(w->bs, &p);
}

/* C4b (Kopf): Sondierung von UL K an der BS – Paket Typ 9, wenn der Plan K einen RX_SOND-Eintrag trägt */
static void sond_liefern(pe_welt *w, uint32_t K)
{
    const ngm_plan *pl = pe_plan_von(w, K);
    int s[PE_UE_MAX], ns = 0;
    for (int i = 0; i < w->n_ue; i++)
        if (w->ue[i].an && w->ue[i].sond_da && w->ue[i].sond_sfz == K) s[ns++] = i;
    if (!pl || !pl->sond_gueltig) {
        if (ns) w->sond_ohne_plan++;                        /* kein Auftrag, kein Paket (Naht §2.2) */
        return;
    }
    ngm_sond_paket p;
    memset(&p, 0, sizeof p);
    p.sfz = K;
    p.nutzer = pl->sond_nutzer;
    p.verloren = 0;
    w->sond_pakete++;
    if (ns == 0) {
        p.snr_db = -30.0;                                   /* Rauschen allein */
        p.tau8 = 0;
        w->sond_leer++;
    } else {
        pe_ue *u = &w->ue[s[0]];
        if (ns > 1) w->sond_kollision++;
        if (ngm_bs_nutzer_ek(w->bs, pl->sond_nutzer) != (int)u->tx_ek[K & 3u]) w->sond_fremd++;
        p.snr_db = pe_snr(u, K + 1u, 2, 1) - 0.25 * (double)u->sond_pegel4 + w->mess_db * pe_gauss(w);
        p.tau8 = (int)(lround(pe_lz8(u, K)) - (long)u->sond_ta8) + (int)(zz(w) % 3u) - 1;
    }                                                       /* kein Beitrag zum Rauschbezug der Töne (Naht §2.2 (F)) */
    p.cfo_hz = 0.0;
    ngm_bs_sondierung(w->bs, &p);
}

static double jetzt_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec * 1e9 + (double)t.tv_nsec;
}

/* C2 Teil 2 (H4, Messung C2.1): kein Wort mit Wiederholung und neuem Block über Stufe NGM_GEMISCHT_MAX_STUFE. Je Nutzer,
 * Richtung und Unterrahmen gibt es ein Wort (Kopf von ngm_plan.c) – zwei Schlitze desselben Nutzers gehören zum selben. */
static void plan_pruefen_c2(pe_welt *w, const ngm_plan *pl)
{
    for (unsigned a = 0; a < NGM_SCHLITZE; a++)
        for (unsigned b = a + 1u; b < NGM_SCHLITZE; b++) {
            const ngm_dl_eintrag *d0 = &pl->dl[a], *d1 = &pl->dl[b];
            const ngm_ul_eintrag *u0 = &pl->ul[a], *u1 = &pl->ul[b];
            if (d0->gueltig && d1->gueltig && d0->harq && d1->harq && d0->nutzer != NGM_NUTZER_KEIN &&
                d0->nutzer == d1->nutzer && d0->wdh != d1->wdh && d0->stufe > w->gemischt_max)
                w->gemischt_fehler++;
            if (u0->gueltig && u1->gueltig && u0->nutzer == u1->nutzer && u0->wdh != u1->wdh &&
                u0->stufe > w->gemischt_max)
                w->gemischt_fehler++;
        }
}

/* C3 (Kopf, N1): der Plan trägt genau in Unterrahmen 0 einen Systemblock mit den Feldern der Konfiguration */
static void sb_pruefen(pe_welt *w, const ngm_plan *pl)
{
    uint8_t ring[NGM_SB_RING_BYTES];
    uint64_t n = pl->sb.nutz, soll;
    unsigned offen;
    if (!w->ra_neu || pl->k_sf != 0u) {
        if (pl->sb.gueltig) w->sb_feld_fehler++;
        return;
    }
    offen = ((int32_t)(pl->sfz - w->bs_start) >= (int32_t)w->bs_anlauf) ? 1u : 0u;   /* Nutzerplätze sind immer frei */
    soll = ((uint64_t)((pl->sfz >> 3) & 0xFFu) << 40) | ((uint64_t)w->bs_cfg.zelle << 32) |
           ((uint64_t)(w->bs_cfg.bs_tx & 63u) << 26) | ((uint64_t)(w->bs_cfg.ra_ziel & 63u) << 20) |
           ((uint64_t)(w->bs_cfg.b_kode & 3u) << 18) | ((uint64_t)offen << 13);
    w->sb_plaene++;
    if (!pl->sb.gueltig || n != soll ||
        ngm_sb_ring((n << 16) | (uint64_t)crc_eigen(n, 48, 0x1021u, 16u), ring) != NGM_SB_RING_BITS ||
        memcmp(ring, pl->sb.ring, NGM_SB_RING_BYTES) != 0)
        w->sb_feld_fehler++;
}

static void tick(pe_welt *w, uint32_t K)
{
    uint32_t z = K + 1u;
    unsigned h = z & 3u;
    if (w->drop_da) {                                       /* C2.13: das PL hat das COMMIT des vorigen Plans verworfen – */
        ngm_bs_plan_verworfen(w->bs, w->drop_sfz);          /* die Andockschicht merkt es erst jetzt (CNT_COMMIT_DROP) */
        w->drop_da = 0;
    }
    double t0 = jetzt_ns();
    ngm_bs_tick(w->bs, z, &w->plan[h]);
    double dt = jetzt_ns() - t0;
    w->plan_n++;
    w->plan_ns_summe += dt;
    if (dt > w->plan_ns_max) w->plan_ns_max = dt;
    w->plan_ok[h] = 1;
    if (!w->bs_start_da) {                                  /* C3: erster Tick dieser BS (Anlaufsperre im Systemblock) */
        w->bs_start = z;
        w->bs_start_da = 1;
    }
    sb_pruefen(w, &w->plan[h]);
    for (unsigned k = 0; k < NGM_SW_MAX; k++)               /* C4b: Worte Format G */
        if (w->plan[h].sw[k].gueltig && w->plan[h].sw[k].kennung >= NGM_EK_GRUPPE0 &&
            w->plan[h].sw[k].kennung < NGM_EK_GRUPPE0 + NGM_GRUPPEN)
            w->gw_worte++;
    if (w->harq)                                            /* H5: Frist ab der Erstsendung des Blocks (Kopf, C2.13) – am */
        for (unsigned k = 0; k < NGM_SCHLITZE; k++) {       /* Plan, auch wenn er danach kein COMMIT bekommt */
            const ngm_ul_eintrag *e = &w->plan[h].ul[k];
            if (!e->gueltig || e->nutzer >= NGM_NUTZER_MAX) continue;
            unsigned pr = e->prozess % NGM_HARQ_N;
            uint32_t *erst = &w->erst_sfz[e->nutzer][pr], gut = 0;
            if (w->ul_leer_max) {                           /* C3.11: Sendungen ohne Signal verlängern die Frist (Kopf) */
                if (!e->wdh) w->leer_erst[e->nutzer][pr] = 0;
                else if (w->leer_war[e->nutzer][pr]) w->leer_erst[e->nutzer][pr] += z - w->leer_sfz[e->nutzer][pr];
                w->leer_war[e->nutzer][pr] = 0;
                w->leer_sfz[e->nutzer][pr] = z;
                gut = w->leer_erst[e->nutzer][pr];
            }
            if (!e->wdh) *erst = z;
            else if ((int32_t)(z - *erst - gut) > (int32_t)NGM_HARQ_FRIST_SF) w->frist_fehler++;
        }
    if (w->p_plan_weg > 0.0 && z >= w->stoer_ab && pe_zufall(w) < w->p_plan_weg) {   /* C2.13: kein COMMIT (Kopf) */
        const ngm_plan *pl = &w->plan[h];
        for (unsigned k = 0; k < NGM_SCHLITZE; k++) {       /* Rahmen in nicht gehaltenen DL-Blöcken sind verloren */
            const ngm_dl_eintrag *e = &pl->dl[k];
            if (!e->gueltig || e->harq) continue;
            te_blk(w->te, e->blk_id, (e->kennung == NGM_EK_RUND || e->kennung == NGM_EK_ANMELD) ? TE_BLK_RUND
                                                                                              : TE_BLK_VERLOREN);
        }
        if (pe_zufall(w) < 0.5) {                           /* Zeitschutz: die MAC erfährt es sofort */
            ngm_bs_plan_verworfen(w->bs, z);
        } else {                                            /* vom PL verworfen: sie erfährt es vor dem nächsten Tick */
            w->drop_da = 1;
            w->drop_sfz = z;
        }
        w->plan_ok[h] = 0;
        w->plaene_weg++;
        return;
    }
    if (w->harq) plan_pruefen_c2(w, &w->plan[h]);
    if (w->bei_plan) w->bei_plan(w->arg, &w->plan[h], pe_plan_von(w, K));
}

void pe_unterrahmen(pe_welt *w, uint32_t K)
{
    if (w->verkehr) w->verkehr(w->arg, K);
    if (w->ton && K > 0u) ton_liefern(w, K - 1u, 1);        /* T2 von UL K − 1 liegt bei DL K/0 */
    if (K > 0u) {
        dl_liefern(w, K - 1u, 3);
        ul_liefern(w, K - 1u, 1);
        sond_liefern(w, K - 1u);                            /* C4b: UL K − 1 / 32 ↔ DL K/2, Paket vor dem Tick */
    }
    steuer(w, K);
    ra(w, K);
    dl_liefern(w, K, 0);
    if (K > 0u) ul_liefern(w, K - 1u, 2);
    dl_liefern(w, K, 1);
    if (K > 0u) ul_liefern(w, K - 1u, 3);
    if (w->ton) ton_liefern(w, K, 0);                       /* T1 von UL K bei DL K/48 */
    tick(w, K);
    if (w->spaet_da) {                                      /* ein T1-Paket, das den Tick verfehlt hat */
        ngm_bs_ton(w->bs, &w->spaet);
        w->spaet_da = 0;
    }
    dl_liefern(w, K, 2);
    ul_liefern(w, K, 0);
}

/* ------------------------------------------------------------------------------------------------ Ereignisse */
/* C3: die MAC des UE beginnt neu – kein Systemblock, keine Serie, nie angemeldet (anlass 0) */
static void c3_ruecksetzen(pe_ue *u)
{
    u->sb_gut = u->sb_offen = 0;
    u->sb_gut_sfz = 0;
    u->ra_kennung = 0;
    u->ra_bursts = 0;
    u->ra_da = 0;
    u->ra_sfz = 0;
    u->war_an = 0;
    u->an_seit = 0;
}

void pe_ue_aus(pe_welt *w, int i)
{
    pe_ue *u = &w->ue[i];
    for (unsigned h = 0; h < 4u; h++) {                     /* nur noch nicht ausgelieferte Blöcke sind verloren */
        if (!u->tx_ok[h]) continue;
        for (unsigned k = 0; k < NGM_SCHLITZE; k++)
            if (u->tx[h].ul[k].gueltig) te_blk_nie_gesendet(w->te, u->tx[h].ul[k].blk_id);
        u->tx_ok[h] = 0;
    }
    u->an = 0;
    u->sond_da = 0;                                         /* C4b */
    ngm_ue_ruecksetzen(u->mac);
    pl_ruecksetzen(u);                                      /* ausgeschaltet: auch das PL beginnt neu */
    c3_ruecksetzen(u);
}

void pe_ue_neustart(pe_welt *w, int i)
{
    ngm_ue_ruecksetzen(w->ue[i].mac);
    andocken(w, &w->ue[i]);                                 /* die Software schreibt ihre Register neu */
    c3_ruecksetzen(&w->ue[i]);
}

int pe_bs_neustart(pe_welt *w)
{
    ngm_bs_cfg c = w->bs_cfg;
    ngm_bs_frei(w->bs);                                     /* wartende DL-Rahmen: Spur "verworfen" */
    c.anlauf_sf = NGM_BS_ANLAUF_SF;                         /* wie im Gerät nach einem Neustart */
    w->bs = ngm_bs_neu(&c);
    w->bs_neustarts++;
    w->spaet_da = 0;
    w->drop_da = 0;
    w->bs_start_da = 0;                                     /* C3: die Anlaufsperre zählt ab dem nächsten Tick neu */
    w->bs_anlauf = NGM_BS_ANLAUF_SF;
    return w->bs ? 0 : -1;
}
