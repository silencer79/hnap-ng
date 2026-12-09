/* ngm_plan.c - Planer der BS je SF_TICK, Meilensteine C1, C2 und C3 (Plan ng/fpga/einbau_plan_c.md §1.2, §4 ngm_plan.c;
 *              C2-Naht ng/fpga/c2_naht.md §2.5, §10; C3-Naht ng/fpga/c3_naht.md §13 N10, N14)
 *
 * Aufruf bei SF_TICK (DL Symbol 50 von Unterrahmen K − 1) für den Ziel-Unterrahmen K: DL-Schlitze D0 … D3 von DL K,
 * UL-Schlitze U0 … U3 von UL K (U0 beginnt bei DL K/34), höchstens 3 Steuerworte in SE0 (DL 0), SE1 (DL 1), SE2 (DL 3).
 *
 * Klassen (Plan §1.2) aus dem Vorgänger-Unterrahmen: wer U2 von UL K − 1 sendet (DL K/4 … 17, Vorlauf in DL 3), ist in K
 * KU: hört SE0, SE1 und die SREF (DL 2), nicht SE2. Sonst K0. KT, KTU entstehen mit den Tönen (C2, unten), KS mit der
 * Sondierung (C4); die Tafel ngm_klasse_lesbar kennt sie. In C1 (harq_en = ton_en = 0) gelten (c), (d), (f):
 *   (c) beide Richtungen im selben Unterrahmen nur für K0/KU; wer DL bekommt, bekommt nicht U2/U3 (bleibt K0: D0, D1 und
 *       U0, U1 im Dauerbetrieb beider Richtungen)
 *   (d) U2 nur, wenn das UE in KU noch erreichbar ist: DL-SNR + Δ_SW ≥ Schwelle KU/AL2 (+0,8 dB, gemessen in der
 *       neuen Lage, ng/sim/ergebnis/steuer_c.txt FOLGERUNGEN 2; Plan §1.2 nannte +0,4 dB aus der Entwurfslage)
 *   (f) ein Wort je Nutzer und Richtung (eine Stufe, fortlaufende Prozesse)
 * Halbduplex der Datenschlitze (Paare, die ein UE nicht beide haben darf): D0 von K ↔ U2 von K − 1, D1 von K ↔ U3 von
 * K − 1, D2 ↔ U0 und D3 ↔ U1 desselben K. In den Zeiten des PL (UL-Symbol u gleichzeitig mit DL-Symbol u + 34, Fenster
 * eines DL-Symbols s = 68s + 2 … 68s + 65 am Kerneingang des UE, ng/sim/schlitz_fest.py:34, 172) beginnt die Sendung
 * von U0 bei 68·34 − V (V = Vorlauf = UL_OFFSET_SMP + TA); das letzte Fenster von D1 (DL 32) endet bei 68·32 + 66 = 2242.
 * Kein Überlapp, solange V ≤ 2312 − 2242 = 70 Abtastwerte (dasselbe für D0/U3, D2/U1 und die SREF vor U2) – deshalb
 * TA ≤ 35 bei UL_OFFSET_SMP 35 (ngm_typen.h). Der PTT-Vorlauf (68 Abtastwerte) überdeckt dabei Empfangsfenster; auf dem
 * LibreSDR sperrt PTT den Empfang nicht (Plan §1.2, Annahme zur Sendeseite).
 * Unterrahmen 0: D3 fehlt (Sync), U3 fehlt (RA-Fenster), U1 nicht vergeben, weil es in DL 49 … 62 sendet und das UE
 * dort S0a/S0b/S1 und Sync-Info hören muss (wie H/mac/mac_bs.c:489-491). Anmeldeantwort nie in D0/D1 von Unterrahmen 1:
 * dort sendet das noch nicht angemeldete UE seinen RA-Burst (UL-SF0 49 … 57 = DL SF1/19 … 27 bei UL u ↔ DL u + 34; das
 * Signal trifft D1, der PTT-Vorlauf das Ende von D0 – beide bleiben wie in der alten MAC frei).
 *
 * Reihenfolge der Zuteilungen (Plan §4; C2-Naht H15; seit C2.13 mit Wiederholung oder Tönen davor "Dringendes" und die
 * Wiederholungen in der Folge des Alters, SR-Zuteilungen nur aus der Ruhe – Abschnitt C2.13 am Ende dieses Kopfs):
 * Wiederholungen (C2) – Anmeldeantworten (EK 0xFFFE, AL3, Stufe 0) –
 * Steuerelemente (DL) – SR-Zuteilungen (C2) – überfällige Abfragen (seit ABFRAGE_UEBERFAELLIG = 50 Unterrahmen keine
 * UL-Zuteilung, die am längsten wartende zuerst; hält die Frist von 100 Unterrahmen ohne eigenes Wort am UE und 200
 * ohne UL-Paket an der BS auch bei voller Zelle) – dann reihum über die Einträge (Nutzer u, DL), (u, UL) und die
 * Rundsendung (EK 0xFFFF; Stufe und Bündelung für den schwächsten Nutzer, Kandidat für alle lesbar, ein Schlitz, den
 * jeder Nutzer hört). Ein DL-Eintrag ist dran, wenn die Schlange des Nutzers etwas hält; ein UL-Eintrag, wenn der
 * gemeldete Pufferstand > 0 ist oder die Abfrage fällig ist (Periode max(1, N/2) Unterrahmen, Plan §7 Nr. 10;
 * Abweichung: wartet DL-Verkehr auf den Nutzer, mindestens 2 Unterrahmen). Der Zeiger rückt hinter den letzten
 * bedienten Eintrag – außer ein Eintrag scheiterte nur daran, dass frühere Zuteilungen dieses Unterrahmens seine SE oder
 * Schlitze schon hatten: dann bleibt der Zeiger auf ihm, und er kommt im nächsten Unterrahmen zuerst dran.
 * ABWEICHUNG (C1.14, mac_sim, Szenario voll36: 36 UE in beiden Richtungen voll): ohne diese Regel verhungerte jeder
 * Nutzer, der AL3 braucht – auch jeder neu angemeldete, weil die BS ohne Kanalgüte AL3 annimmt (ngm_dci.c) –, sobald ein
 * anderer vor ihm im Unterrahmen ein SE bekam; nach 100 Unterrahmen meldete sich das UE neu an (62 Anmeldungen für 36 UE,
 * 5 UE ohne einen einzigen Rahmen).
 * ABWEICHUNG (C1.14, gefunden in mac_sim, Szenario schwelle): der Entwurf (C1.5) gab fälligen Abfragen und dann Daten
 * je Nutzer erst DL, dann UL Vorrang. Nahe der Schwelle der Steuerworte braucht jedes Wort AL3 und belegt alle drei SE –
 * dann gibt es ein Wort je Unterrahmen, und bei zwei UE mit UL-Verkehr (Abfrage je UE alle 2 Unterrahmen) nahmen die
 * Abfragen jedes Wort: der DL bekam ab Unterrahmen 400 kein Byte mehr (0 B/s, 64 Rahmen blieben stecken). Reihum über
 * (Nutzer, Richtung) teilt knappe Worte gerecht.
 * Jede Zuteilung braucht ein Steuerwort; die Bündelung ist die kleinste AL mit Schwelle ≤ DL-SNR + Δ_SW für die Klasse
 * des Nutzers (ngm_dci.c, Schleife auf 1 % verfehlte Worte in ngm_bs.c); ohne gemeldetes SNR AL3. Passt das Wort nicht
 * mehr in die freien SE oder ist für die Klasse nicht lesbar, wartet die Zuteilung auf einen späteren Unterrahmen.
 * Stufe (Plan §4; H14): höchste s mit S10(s) ≤ SNR + Δ (LT Spalte 10 %, Tafel NGM_S10_N[0] in ngm_tafeln.c). DL: gemeldete
 * Kanalgüte; solange es keine Quittung gibt (harq_en oder ton_en aus, Quittungsart "aus"), Δ fest −1 dB minus
 * cfg.rand_dl_zehntel wie in C1, sonst Δ_DL aus der äußeren Schleife über die Quittungstöne (ngm_bs.c). UL: an der BS
 * gemessenes SNR, Δ_UL aus der Schleife (ngm_bs.c). Ohne Messung Stufe 0. Messbetrieb: cfg.stufe_fest = s + 1 setzt jede
 * Nutzer-Zuteilung auf Stufe s; je Richtung gehen cfg.stufe_fest_dl/_ul vor (C1.15, zur Laufzeit über ngm_bs_stufe_fest).
 * Die Stufe einer Wiederholung ist immer die des Blocks.
 * Schlitze verteilen (Festlegung): Durchlauf in der Folge D0, D1, U0, U1, D2, D3, U2, U3; je Schlitz die Zuteilung
 * dieser Richtung mit Restbedarf und den wenigsten Schlitzen, die den Schlitz nach den Regeln nutzen darf. Bedarf = so
 * viele Schlitze, wie die Schlange (DL) bzw. der Pufferstand (UL, 6 Byte je Block für Steuerelemente abgezogen) füllen,
 * 1 … 4. Bekommt eine Zuteilung keinen Schlitz (z. B. DL eines Nutzers, der D0/D1 nach eigener U2/U3 nicht hören darf und
 * dessen D2/D3 an seine eigene U0/U1 stoßen), wird sie zurückgenommen, ihr SE freigegeben und neu gewählt (bis zu drei
 * Runden; Festlegung C1.14 – im Entwurf verfiel sie samt Wort: in mac_sim zwei_beide 406 von 875 Plänen).
 *
 * C2 (wirkt nur mit cfg.ton_en bzw. cfg.harq_en; sonst läuft Zeile für Zeile der Weg von C1):
 *   Klasse KT (C2-Naht §2.5): ein Nutzer, dessen alte oder neue Quittungsart E oder B ist und der in D0 … D2 von DL K − 1
 *     oder in D3 von DL K − 2 einen Schlitz mit seiner EK hatte, sendet in T2 von UL K − 1 (= DL K/0) und liest in K nur
 *     SE2: ein Wort mit AL1, nur ab DL-SNR + Δ_SW ≥ +3,4 dB. KT und KU zugleich = KTU: kein Wort.
 *   (a) kein U2 für einen Nutzer der Art E/B, der in DL K einen Schlitz D0 … D2 hat (schon Regel c) oder in DL K − 1 den
 *       Schlitz D3 hatte (sonst wäre er in K + 1 KTU).
 *   (e) Art F bekommt nur D0, D1; die Rundsendung steht nicht in D2/D3, wenn ein Nutzer der Art F in diesem Unterrahmen
 *       DL bekommt (das UE-PL sendet in T1 nichts, sobald ihm in DL K irgendetwas in D2/D3 zugeteilt ist, C2-Naht §2.3 –
 *       seine Quittung entfiele). FESTLEGUNG über die Naht hinaus.
 *   (g) ein Nutzer der Art B, der in DL K − 1 den Schlitz D3 hatte, bekommt in DL K keinen der Schlitze D0 … D2; Art B/F
 *       höchstens ein DL-Wort je Unterrahmen (gilt hier für jeden Nutzer, unten). FESTLEGUNG: Art B bekommt D3 gar
 *       nicht. Mit D3 in jedem Unterrahmen bliebe nach der Regel dauernd nur D3 übrig (ein Schlitz statt drei); die
 *       Sperre selbst greift so nur noch beim Wechsel von E nach B.
 *   (h) während eines Wechsels der Quittungsart (ngm_bs.c) bekommt der Nutzer keinen neuen DL-Block außer dem einen
 *       Block mit dem Element Konfiguration: ein Schlitz D0 oder D1 (so kann ihn auch Art F quittieren), eigenes Wort,
 *       keine Daten, erst wenn kein DL-Block des Nutzers mehr offen ist. FESTLEGUNG: D0/D1 und "erst wenn nichts offen
 *       ist" stehen nicht in der Naht – sonst würde D3 des Vorgängers schon nach der neuen Art quittiert.
 *   Wiederholungen (H1, H4, H12): je Nutzer und Richtung weiterhin EIN Wort je Unterrahmen (FESTLEGUNG; H3 ließe am UE
 *     mehrere zu). Hat der Nutzer eine fällige Wiederholung, trägt sein Wort die Stufe dieses Blocks und den Lauf von
 *     Prozessen, der die meisten fälligen Wiederholungen dieser Stufe enthält (ngm_harq_lauf). Nach der Messung C2.1
 *     (H4, ng/sim/ergebnis/harq_fest.txt §4/§5; C2 Teil 2): nur bis Stufe NGM_GEMISCHT_MAX_STUFE = 2 füllen neue Blöcke
 *     das Wort auf (gemischtes Wort, RV-Index 0 – die Wiederholung läuft dann mit rv 0); darüber trägt das Wort nur
 *     Wiederholungen, und passt keins, wartet die Wiederholung (Frist H5). Bis C2.7 war jedes Wort gemischt
 *     (NGM_WDH_GEMISCHT). FESTLEGUNG: aufgefüllt wird außerdem nur, wenn die Stufe des wiederholten Blocks nicht über
 *     der Stufe liegt, die die äußere Schleife jetzt wählen würde – die neuen Blöcke tragen ja seine Stufe, und war sie
 *     zu hoch, fielen sie alle wieder. Ein Wort nur aus Wiederholungen trägt den RV-Index NGM_RV_FOLGE[pos] seines
 *     ersten Blocks (pos = Zahl der RV, die der Empfänger nachweislich hat, ngm_harq.c). FESTLEGUNG über den Wortlaut
 *     von H4 hinaus: enthält ein solches Wort einen Block mit pos = 0 (Erstsendung ohne Nachweis; Neuanfang des
 *     Pufferplatzes, RX_DESC.neu = 1), trägt es den Index 0 – sonst bekäme dieser Block rv 2 oder rv 3 in einen leeren
 *     Puffer, und das wird ab Stufe 2 nie dekodiert (H12, harq_fest.txt §3 d). Die übrigen Blöcke des Worts laufen
 *     dann mit rv 0 mit (ihr pos bleibt stehen). Fällige Wiederholungen anderer Stufen warten auf den
 *     nächsten Unterrahmen. Ohne freien Prozess (alle 8 offen) oder – im UL – ohne freien Pufferplatz gibt es keinen neuen
 *     Block (Zähler harq_voll); ein UL-Block behält seinen Platz bis zum richtigen Paket oder Abbruch, RX_DESC.neu = 1
 *     bei der Erstsendung und nach einer Sendung ohne Signal oder ohne Paket.
 *   Worte an 0xFFFF/0xFFFE tragen mit harq_en den Prozess 7, NDI 0, RV-Index 0 (H1); ohne harq_en wie C1 den Prozess 0.
 *   SR (H13): ein erkannter Anforderungston gibt dem Nutzer im nächsten Plan eine UL-Zuteilung (ein Schlitz, Vorrang
 *     nach den Steuerelementen). Abfrage reihum für Nutzer mit SR-Ton nur noch alle min(max(16, N), 32) Unterrahmen.
 *   SE2 schonen (FESTLEGUNG): gibt es in K einen Nutzer in KT, nehmen Worte mit AL1 an andere Nutzer zuerst SE1/SE0.
 *
 * C2.13 (gefunden in ng/tb/mac_sim, Szenario c2_36 – 36 UE, 22 davon mit SR-Ton; gilt nur mit harq_en oder ton_en, der
 * Weg von C1 ist unverändert). ABWEICHUNGEN von der Reihenfolge H15, je mit dem Befund:
 *   SR-Zuteilung nur aus der Ruhe: eine Anforderung bekommt den Vorrang vor dem Reihum-Teil nur, solange die BS vom
 *     Nutzer keinen Pufferstand > 0 kennt. Kennt sie ihn, ist sein UL-Eintrag ohnehin im Reihum-Teil dran, und der Ton
 *     sagt ihr nichts Neues (H13: "mit laufender Zuteilung meldet das UE den Bedarf im Pufferstand"); sr_offen bleibt
 *     stehen, bis der Nutzer sein nächstes UL-Wort bekommt. Befund: das UE fordert nach zwei Unterrahmen ohne UL-Wort
 *     neu an, auch wenn die BS seinen Bedarf kennt. Mit Vorrang für jede Anforderung gingen in c2_36 fast alle drei
 *     Worte je Unterrahmen an Ein-Schlitz-Zuteilungen aus Anforderungen: der DL fiel von 46,9 auf 11,0 kB/s, und der
 *     Reihum-Teil (alle Daten, die Abfrage der 14 Nutzer ohne SR-Ton) kam kaum noch dran.
 *   Dringendes vor den Wiederholungen: (1) die Abfrage eines Nutzers, der seit ABFRAGE_DRINGEND = 64 Unterrahmen keine
 *     UL-Zuteilung hatte und so lange schon angemeldet ist (die älteste zuerst); (2) eine Anmeldeantwort, die seit
 *     ANMELD_DRINGEND = 4 Unterrahmen wartet. Beide brauchen oft AL3, also alle drei SE – jede Wiederholung, jedes
 *     Steuerelement und jede SR-Zuteilung davor sperrt sie aus. Befund in c2_36: die Nutzer ohne SR-Ton (ohne
 *     Kanalgüte, AL3) bekamen 100 Unterrahmen lang kein Wort, das UE gab die Anmeldung auf und meldete sich neu an
 *     (108 Anmeldungen für 36 UE, 72 Nutzer als inaktiv entfernt, 3 UE ohne einen DL-Rahmen). Das UE gibt nach
 *     NGM_UE_VERLOREN_SF = 100 auf: 64 lässt 36 Unterrahmen für verfehlte Worte (die Abfrage wird als Wiederholung bis
 *     zur Frist H5 neu versucht); die Antwortfrist des UE sind 16 Unterrahmen (ngm_ue.c). Eine Wiederholung wartet
 *     dadurch höchstens einen Unterrahmen länger. Zähler ngm_bs_stat.abfragen_dringend.
 *   Wiederholungen DL und UL eines Nutzers abwechselnd zuerst (gerade K: DL, ungerade K: UL): ein Nutzer in Klasse KT
 *     liest nur ein Wort je Unterrahmen; mit "immer DL zuerst" kämen seine UL-Wiederholungen nie dran, solange im DL
 *     in jedem Unterrahmen eine fällig ist (FESTLEGUNG, H15 nennt keine Folge zwischen den Richtungen).
 *   Wiederholungen in der Folge des Alters: der Nutzer mit dem ältesten fälligen Block (Erstsendung am längsten her,
 *     gleich in welcher Richtung) zuerst – nicht mehr in der Folge ab dem Reihum-Zeiger. Befund (Szenario c2_tief14,
 *     14 UE mit UL-Blöcken, die vier Sendungen brauchen): der Zeiger rückt nur mit Zuteilungen aus dem Reihum-Teil,
 *     und den gab es nicht mehr – immer dieselben drei Nutzer bekamen ihre Worte, die Blöcke der übrigen liefen in die
 *     Frist H5; ein Nutzer blieb 200 Unterrahmen ohne ein richtiges UL-Paket und wurde als inaktiv entfernt, obwohl er
 *     in jedem zugeteilten Schlitz sendete.
 *
 * C3 (Arbeitspaket C3.11; jede Regel wirkt nur mit ihrem Feld der Konfiguration, Vorgabe 0 = der Weg von C2):
 *   Kode der Steuerworte (cfg.kode_t3, C3-Naht N14): der Ring kommt aus ngm_dci_ring_t3 (108 bit) statt ngm_dci_ring,
 *     ngm_plan.ring_l nennt die Länge; Bündelung und Regel (d) nehmen die Schwellen "T3 fest" (ngm_al_bedarf_kode,
 *     ngm_al_schwelle_kode: K0 +3,2/0,0/−1,5, KU +2,9/+0,1, KT +3,1 dB – C3.3; U2 damit ab +0,1 dB).
 *   Systemblock (cfg.ra_neu, N1): ngm_bs.c trägt ihn nach dem Planen in plan.sb ein; der Planer hält DL-SF0/49 … 58 wie
 *     bisher frei (D3 fehlt in Unterrahmen 0), und U1 von UL-SF0 bleibt unvergeben – so sendet kein UE, während der
 *     Systemblock läuft (C3-Naht §0 Nr. 13).
 *   Erste Abfrage (cfg.ra_neu, N10; FESTLEGUNG): die BS entfernt einen Nutzer, der NGM_ANMELD_FRIST_SF = 32 Unterrahmen
 *     nach seiner Anmeldeantwort kein richtiges UL-Paket geliefert hat. Unter Last wartete ein neuer Nutzer (ohne
 *     Kanalgüte: AL3, alle drei SE) bisher bis zu ABFRAGE_DRINGEND = 64 Unterrahmen auf sein erstes Wort – er fiele
 *     vorher heraus. Deshalb gilt ein Nutzer mit gesendeter Antwort und ohne richtiges UL-Paket schon nach
 *     ERSTABFRAGE_DRINGEND = 4 Unterrahmen ohne UL-Zuteilung als dringend (gerechnet ab der Antwort; nach einer
 *     vergeblichen Abfrage wieder nach 4); Zähler abfragen_erst. "Dringendes" gilt mit ra_neu auch ohne harq_en/ton_en.
 *     ngm_bs_antwort_gesendet meldet ngm_bs.c den Plan, der die Antwort trägt.
 *   Gemischtes Wort über Stufe 2 (cfg.wdh_gemischt = s + 1; Luftprobe 3, Befund 3: 17 % der DL-Worte waren "nur
 *     Wiederholung" und trugen weniger Blöcke). GEPRÜFT (gelesen: C2-Naht H1, H4, §5.2; Bericht C2.1): das PL braucht
 *     dafür keine Änderung – ein Wort trägt EINEN RV-Index für alle seine Schlitze, und ein neuer Block braucht rv 0
 *     (H4); die Wiederholung im selben Wort läuft dann mit rv 0 (reine Wiederholung statt Zusatzredundanz). Genau das
 *     tat der Kern bis C2.7 bei jeder Stufe (NGM_WDH_GEMISCHT); C2.1 hat es auf Stufe ≤ 2 begrenzt, weil rv 0 statt
 *     rv 2 bei der zweiten Sendung im Rauschkanal 1,93 … 6,05 dB kostet (Stufen 5 … 14). Ein zweites Wort für denselben
 *     Nutzer wäre der andere Weg, geht aber nicht: ein Nutzer der Art E/B ist nach jedem DL-Wort in Klasse KT und liest
 *     nur SE2 (ein Wort je Unterrahmen), Art B/F dürfen nach H9 nur ein DL-Wort bekommen. REGEL mit wdh_gemischt: bis
 *     Stufe s darf auch über Stufe 2 aufgefüllt werden, dort aber nur, solange der fällige Block höchstens eine Sendung
 *     mit Nachweis hinter sich hat (n_s ≤ 1) – das ergibt die in C2.1 gemessene Folge "gemischt, dann eigene Worte"
 *     rv 0, 0, 2, 3 (Tafel HQ10 Klasse 2 im PHY-Ersatz: nach drei Sendungen 0,4 … 1,1 dB schlechter als rv 0, 2, 3).
 *     Die erste Wiederholung kostet so keinen Platz im Wort; fällt sie wieder, bekommt der Block sein eigenes Wort. Die
 *     übrigen Bedingungen bleiben (Stufe des Blocks nicht über der jetzt gewählten; im UL freie Pufferplätze). Ob es
 *     auf einer Strecke mit Schwund mehr trägt, misst der Messlauf in ng/tb/mac_sim (Teil 17); Zähler
 *     worte_gemischt_hoch.
 *   Freie Abfrage (cfg.abfrage_frei = N; Luftprobe 3, Befund 4: mit einem Nutzer ist die Dauerabfrage des Stands C1
 *     schneller als der Anforderungston, Ping 30 gegen 47 ms). REGEL: solange höchstens N Nutzer angemeldet sind, geht
 *     in jedem Unterrahmen als LETZTE Zuteilung – nur wenn danach noch ein Wort frei ist und U0 oder U1 nicht von den
 *     bisherigen UL-Zuteilungen gebraucht werden – eine Abfrage reihum (eigener Zeiger) an einen Nutzer, der in diesem
 *     Unterrahmen weder DL noch UL bekommt und keine fällige UL-Wiederholung hat. Sie bekommt einen Schlitz und nur U0
 *     oder U1. Begründung der Grenzen: (1) Halbduplex – U0 sperrt dem Nutzer D2, U1 sperrt D3 desselben Unterrahmens;
 *     wer DL bekommt, wird deshalb nicht frei abgefragt (unter DL-Volllast kostete die Dauerabfrage in C1 einen halben
 *     DL-Schlitz je Unterrahmen). U2/U3 machten das UE zur Klasse KU bzw. sperrten D0/D1 des Folge-Unterrahmens – nie
 *     für eine Abfrage ohne Bedarf. (2) Kosten für das UE: es sendet einen Schlitz (14 von 64 Symbolen) statt zu
 *     empfangen; bei N Nutzern trifft es jeden nur in jedem N-ten Unterrahmen (N = 1: 22 % Sendezeit, N = 2: 11 %).
 *     (3) Nutzen: die mittlere Wartezeit auf die freie Abfrage ist N/2 Unterrahmen, der Weg über den Ton kostet einen
 *     Unterrahmen – über N = 2 hinaus gewinnt der Ton, deshalb die Empfehlung N = 2 (höchstens 4). Der Anforderungston
 *     bleibt für alle und in jedem Fall; eine freie Abfrage zählt wie jede UL-Zuteilung (letzte_ul, sr_offen). Zähler
 *     abfragen_frei.
 *
 * C3.13 (gefunden in ng/tb/mac_sim mit anderer Saat, Szenario c3_voll36, Unterrahmen 3699: "zwei Worte an 0xffff"; der
 * Fehler steht so seit C1.14 im Planer und gilt unabhängig von den Schaltern):
 *   Höchstens ein Wort an die Rundsendung und eines an die Anmeldeantwort je Unterrahmen. Wird eine Zuteilung ohne
 *     Schlitz zurückgenommen, läuft auswahl ein zweites Mal über alle Reihum-Einträge; für Nutzer sperren hat_dl/hat_ul
 *     die zweite Zuteilung, für die Rundsendung sperrte nichts – blieb ein Wort frei und brauchte die Rundsendung nur
 *     AL1, bekam sie ein zweites Wort – gegen die Regel (f) "je Kennung und Richtung ein Wort", die der Prüfer
 *     hd_pruefer.c als HD_DOPPEL meldet. versuchen legt deshalb keine zweite Zuteilung der Art Z_RUND oder Z_ANMELD an.
 *
 * C4b, Sondierung und Gruppenbefehl (C4-Naht §2.2, §2.3, §10 RS3, RG2 – RG5; nur mit ngm_bs_cfg.sond_periode bzw. gruppen):
 *   Klasse KS (RS3, Plan §1.2 Regel b): wer laut Plan K − 1 in UL K − 1 sondiert (UL 32 liegt auf der SREF von DL K), ist in
 *     K Klasse KS und bekommt kein Wort (ngm_klasse_lesbar(KS) = 0). FESTLEGUNG: die Rundsendung ist in K dann für keinen
 *     Kandidaten lesbar (Klasse KS bzw. KTU) und wartet einen Unterrahmen – sie soll jeder hören (hd_pruefer.c).
 *   Format G (RG2, RG5): nach Wiederholungen, Anmeldeantwort und Steuerelementen, vor SR, Abfragen und Reihum-Teil, höchstens
 *     ein Wort je Unterrahmen; Gruppen reihum (bs->rr_gruppe). Mitglied mit Befehl ist ein Nutzer u = 4g + i, der seinen Plan
 *     kennt, seit dem letzten Gruppenbefehl eine Sondierung geliefert hat (gw_frisch, RG3), in K Klasse K0 ist, in diesem
 *     Plan bisher weder DL noch UL hat, keine fällige Wiederholung und keinen Verkehr hat (ngm_bs_ruhend) und für den RZ2
 *     (Schritt −4 … +3, ngm_regel_befehl8_g) oder RP2 (ngm_pegel_tpc) einen Schritt verlangt – geprüft an einer Kopie,
 *     angewendet erst, wenn der Kandidat steht. Bündelung: die höchste, die ein Mitglied mit Befehl in Klasse K0 braucht.
 *     Ohne freie SE bleibt gw_frisch stehen (nächster Plan). Der Zeitlageschritt wirkt ab UL K + 2 (ngm_regel_wirksam), der
 *     Leistungsschritt wie Feld F (ngm_pegel_tpc, hg_neu zum Stellzeitpunkt). FESTLEGUNG: bekommt ein Mitglied danach im
 *     selben Plan doch ein UL-Wort (Abfrage), rechnet sein Feld F mit dem schon verschobenen Mittel – beide Schritte gelten
 *     am UE ab UL K + 2 und summieren sich dort wie an der BS.
 */
#include "ngm_plan.h"
#include "ngm_dci.h"
#include "ngm_harq.h"
#include "ngm_pdu.h"
#include "ngm_regel.h"
#include "ngm_se.h"
#include "ngm_tafeln.h"

#include <string.h>

#define DELTA_DL_C1      (-1.0)
#define KG_ALTER         32      /* Unterrahmen: ältere Kanalgüte → F-Bit "Kanalgüte melden" im DL-Wort (Festlegung) */
#define ANMELD_JE_BLOCK  2u      /* 2 × (1 + 8) Byte in 24 Byte Nutzlast der Stufe 0 */
#define KEIN             0xFFu
#define RR_RUND          (2u * NGM_NUTZER_MAX)          /* Eintrag der Rundsendung im Reihum-Zeiger */
#define RR_EINTRAEGE     (2u * NGM_NUTZER_MAX + 1u)     /* (Nutzer, Richtung) = 2·u + r, dazu die Rundsendung */
#define NEU_RUNDEN       3u
#define ABFRAGE_UEBERFAELLIG 50u                        /* Unterrahmen ohne UL-Zuteilung: Abfrage vor dem Reihum-Teil
                                                         * (halbe Frist NGM_UE_VERLOREN_SF des UE, Kopf) */
#define ABFRAGE_DRINGEND 64u                            /* C2: so lange ohne UL-Zuteilung – die Abfrage geht allem vor
                                                         * (Kopf, "Dringendes"; 36 Unterrahmen vor der Frist des UE) */
#define ANMELD_DRINGEND  4u                             /* C2: so lange wartet eine Anmeldeantwort höchstens hinter
                                                         * Wiederholungen (Antwortfrist des UE: 16 Unterrahmen) */
#define ERSTABFRAGE_DRINGEND 4u                         /* C3 (N10): so lange wartet die Abfrage eines Nutzers, dessen
                                                         * Anmeldeantwort gesendet ist und der noch nie gehört wurde */

enum { Z_ANMELD = 0, Z_RUND = 1, Z_NUTZER = 2 };

typedef struct {
    uint8_t  art, richtung, nutzer, kand, klasse, stufe, bedarf, zahl, maske;
    uint8_t  reihum, rr_e;                 /* aus dem Reihum-Teil gewählt, Eintrag des Zeigers */
    uint16_t kennung;
    /* ab C2: */
    int8_t   pflicht;                      /* fälliger Prozess, den das Wort tragen muss, oder −1 */
    uint8_t  halten;                       /* die BS hält die Blöcke dieses Worts bis zur Quittung (Prozesse nach H1) */
    uint8_t  gemischt;                     /* neue Blöcke dürfen im Wort der Wiederholung stehen */
    uint8_t  wechsel;                      /* Block mit dem Element Konfiguration: ein Schlitz D0/D1, keine Daten (H10) */
    uint8_t  plaetze;                      /* für dieses Wort vorgemerkte Pufferplätze (UL) */
    uint8_t  neue;                         /* neue Blöcke des Worts (beim Ausfüllen) */
    /* ab C3.11: */
    uint8_t  frei;                         /* freie Abfrage (cfg.abfrage_frei): nur U0 oder U1 */
} zuteilung;

typedef struct {
    ngm_bs   *bs;
    uint32_t  K;
    int       sf0, sf1;
    uint8_t   klasse[NGM_NUTZER_MAX], sperre_d0[NGM_NUTZER_MAX], sperre_d1[NGM_NUTZER_MAX];
    uint8_t   hat_dl[NGM_NUTZER_MAX], hat_ul[NGM_NUTZER_MAX];
    uint8_t   aus[NGM_NUTZER_MAX][2], aus_anmeld, aus_rund;   /* in diesem Lauf ohne Schlitz zurückgenommen */
    uint8_t   ueberf[NGM_NUTZER_MAX];                          /* überfällige Abfrage in diesem Lauf schon versucht */
    uint8_t   dringend[NGM_NUTZER_MAX];                        /* C2: dringende Abfrage in diesem Lauf schon versucht */
    int       blockiert;                                       /* Reihum-Eintrag, der an knappen SE scheiterte, oder −1 */
    uint8_t   dl_frei[NGM_SCHLITZE], ul_frei[NGM_SCHLITZE], dl_bel[NGM_SCHLITZE], ul_bel[NGM_SCHLITZE];
    unsigned  se_frei, n_dl, n_ul;
    unsigned  rund_klasse, rund_al, rund_stufe, nutzerzahl;
    zuteilung z[NGM_SW_MAX];
    unsigned  nz;
    /* ab C2 (Kopf): */
    int       ton, harq;                                       /* cfg.ton_en, cfg.harq_en */
    uint8_t   art_eb[NGM_NUTZER_MAX], art_b[NGM_NUTZER_MAX], art_f[NGM_NUTZER_MAX];   /* alte oder neue Art ist E/B, B, F */
    uint8_t   sperre_u2[NGM_NUTZER_MAX];                       /* Regel (a) */
    uint8_t   sperre_d02[NGM_NUTZER_MAX];                      /* Regel (g) */
    uint8_t   dl_zu[NGM_NUTZER_MAX];                           /* Wechsel der Quittungsart: keine neuen DL-Blöcke */
    int8_t    pfl[NGM_NUTZER_MAX][2];                          /* fälliger Prozess je Richtung oder −1 */
    unsigned  plaetze_frei;                                    /* noch nicht vorgemerkte Pufferplätze */
    unsigned  kt_zahl;                                         /* Nutzer in Klasse KT oder KTU in diesem Unterrahmen */
    int       frei_da;                                         /* C3.11: die freie Abfrage dieses Plans ist vergeben */
    /* ab C4b (Kopf): */
    int       ks_da;                                           /* ein Nutzer ist in K Klasse KS */
    int       gw_versucht, gw_kand;                            /* Format G: schon geprüft; Kandidat des Worts oder −1 */
    uint16_t  gw_kennung;
    uint32_t  gw_nutz;
} planer;

unsigned ngm_plan_stufe(double snr_db, double delta_db)
{
    unsigned s = 0;
    for (unsigned i = 0; i < NGM_STUFEN; i++)
        if (NGM_S10_N[0][i] <= snr_db + delta_db) s = i;
    return s;
}

double ngm_plan_s10(unsigned stufe)
{
    return (stufe < NGM_STUFEN) ? NGM_S10_N[0][stufe] : 1e9;
}

unsigned ngm_plan_abfrage_periode(unsigned nutzerzahl)
{
    unsigned p = nutzerzahl / 2u;
    return p ? p : 1u;
}

unsigned ngm_plan_abfrage_periode_c2(unsigned nutzerzahl)
{
    unsigned p = nutzerzahl < 16u ? 16u : nutzerzahl;
    return p > 32u ? 32u : p;
}

/* Messbetrieb: cfg.stufe_fest_dl/_ul gehen cfg.stufe_fest vor (C1.15, hnap_ng --stufe-dl/--stufe-ul/--wechsel) */
static unsigned stufe_dl(const ngm_bs *bs, const ngm_nutzer *n)
{
    unsigned f = bs->cfg.stufe_fest_dl ? bs->cfg.stufe_fest_dl : bs->cfg.stufe_fest;
    if (f && f <= NGM_STUFEN) return f - 1u;                                                       /* Messbetrieb */
    if (ngm_bs_dl_haelt(bs, n)) return n->snr_dl_ok ? ngm_plan_stufe(n->snr_dl, n->d_dl) : 0u;     /* äußere Schleife (H14) */
    return n->snr_dl_ok ? ngm_plan_stufe(n->snr_dl, DELTA_DL_C1 - 0.1 * (double)bs->cfg.rand_dl_zehntel) : 0u;
}

static unsigned stufe_ul(const ngm_bs *bs, const ngm_nutzer *n)
{
    unsigned f = bs->cfg.stufe_fest_ul ? bs->cfg.stufe_fest_ul : bs->cfg.stufe_fest;
    if (f && f <= NGM_STUFEN) return f - 1u;
    return n->snr_ul_ok ? ngm_plan_stufe(n->snr_ul, n->d_ul) : 0u;
}

/* C3 (N14): Bündelung und Regel (d) nach dem Kode der Steuerworte (cfg.kode_t3); mit T2 genau wie bisher */
static unsigned al_noetig(const ngm_bs *bs, const ngm_nutzer *n, unsigned klasse)
{
    if (!n->snr_dl_ok) return 3u;
    if (bs->cfg.kode_t3) return ngm_al_bedarf_kode(NGM_KODE_T3, n->snr_dl + n->d_sw, klasse);
    return ngm_al_bedarf(n->snr_dl + n->d_sw, klasse);
}

static int ku_erreichbar(const ngm_bs *bs, const ngm_nutzer *n)
{
    double schwelle = bs->cfg.kode_t3 ? ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KU, 2u) : NGM_SCHWELLE_KU_DB;
    return n->snr_dl_ok && n->snr_dl + n->d_sw >= schwelle;
}

static unsigned schlitze_fuer(uint32_t bytes, unsigned nutzlast)
{
    if (nutzlast == 0u) return 1u;
    uint32_t s = (bytes + nutzlast - 1u) / nutzlast;
    if (s < 1u) return 1u;
    return (s > NGM_SCHLITZE) ? NGM_SCHLITZE : (unsigned)s;
}

/* C2: Kandidat wählen; gibt es in diesem Unterrahmen Nutzer in KT (sie lesen nur SE2), nehmen Worte mit AL1 an die
 * anderen zuerst SE1/SE0 (Kopf). Ohne KT genau ngm_kand_waehlen. */
static int kand_waehlen(const planer *pz, unsigned se_frei, unsigned klasse, unsigned al)
{
    if (pz->kt_zahl && klasse != NGM_KT && klasse != NGM_KTU && al <= 1u) {
        int k = ngm_kand_waehlen(se_frei & 3u, klasse, 1u);
        if (k >= 0 && ngm_kand_al((unsigned)k) == 1u) return k;
    }
    return ngm_kand_waehlen(se_frei, klasse, al);
}

/* C2: Lauf der Prozesse für ein Wort (H1). Kürzt *laenge, bis es einen Lauf gibt und – im UL – seine neuen Blöcke in
 * frei Pufferplätze passen (H12). Liefert den ersten Prozess oder −1 (*laenge dann 0); *neue = neue Blöcke des Laufs. */
static int lauf_waehlen(const ngm_harq_satz *h, unsigned *laenge, int pflicht, unsigned stufe, int gemischt, int dl,
                        unsigned frei, unsigned *neue)
{
    while (*laenge) {
        int s = ngm_harq_lauf(h, *laenge, pflicht, stufe, gemischt, dl);
        if (s >= 0) {
            unsigned n = 0;
            for (unsigned i = 0; i < *laenge; i++)
                if (h->p[((unsigned)s + i) % NGM_HARQ_N].zustand == NGM_HZ_FREI) n++;
            if (dl || n <= frei) {
                *neue = n;
                return s;
            }
        }
        (*laenge)--;
    }
    *neue = 0;
    return -1;
}

/* Gibt es für diese Zuteilung überhaupt noch einen Schlitz? (grob: nutzbare Schlitze, und nicht mehr Zuteilungen
 * dieser Richtung als freie Schlitze). 1 ja; 0 nein, auch nicht als erste Zuteilung; −1 nein, weil frühere Zuteilungen
 * dieses Unterrahmens die Schlitze schon haben. eng = 1: nur D0/D1 (C2, Block mit dem Element Konfiguration) */
static int schlitz_moeglich(const planer *pz, unsigned art, unsigned richtung, unsigned idx, int eng)
{
    unsigned frei = 0, nutzbar = 0;
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
        if (richtung == NGM_DL) {
            if (!pz->dl_frei[k]) continue;
            frei++;
            if (art == Z_NUTZER && ((k == 0u && pz->sperre_d0[idx]) || (k == 1u && pz->sperre_d1[idx]))) continue;
            if (art == Z_NUTZER && pz->ton &&
                (((eng || pz->art_f[idx]) && k >= 2u) || (pz->sperre_d02[idx] && k <= 2u) || (pz->art_b[idx] && k == 3u)))
                continue;
            if (art == Z_ANMELD && pz->sf1 && k < 2u) continue;
        } else {
            if (!pz->ul_frei[k]) continue;
            frei++;
            if (art == Z_NUTZER && k == 2u && (!ku_erreichbar(pz->bs, &pz->bs->n[idx]) || pz->sperre_u2[idx])) continue;
        }
        nutzbar++;
    }
    unsigned schon = (richtung == NGM_DL) ? pz->n_dl : pz->n_ul;
    if (!nutzbar) return 0;
    return schon < frei ? 1 : -1;
}

/* Zuteilung anlegen: 1 angelegt; 0 nicht möglich; −1 nicht möglich, weil frühere Zuteilungen dieses Unterrahmens die
 * SE oder die Schlitze schon haben (als erste Zuteilung ginge sie) – der Reihum-Zeiger bleibt dann dort stehen */
static int versuchen(planer *pz, unsigned art, unsigned richtung, unsigned idx)
{
    ngm_bs *bs = pz->bs;
    unsigned klasse = NGM_K0, al = 3u, stufe = 0u, bedarf = 1u, res = 0u;
    int pflicht = -1, halten = 0, gemischt = 0, wechsel = 0;
    uint16_t kennung = NGM_EK_ANMELD;
    if (pz->nz >= NGM_SW_MAX) return 0;
    if (art == Z_ANMELD ? pz->aus_anmeld : (art == Z_RUND ? pz->aus_rund : pz->aus[idx][richtung])) return 0;
    if (art != Z_NUTZER)                                    /* C3.13 (Kopf): je Unterrahmen höchstens ein Wort an 0xFFFF */
        for (unsigned g = 0; g < pz->nz; g++)               /* und eines an 0xFFFE – auch im zweiten Lauf von auswahl */
            if (pz->z[g].art == art) return 0;
    if (art == Z_NUTZER) {
        const ngm_nutzer *n = &bs->n[idx];
        if (richtung == NGM_DL ? pz->hat_dl[idx] : pz->hat_ul[idx]) return 0;
        klasse = pz->klasse[idx];
        al = al_noetig(bs, n, klasse);
        kennung = n->ek;
        if (richtung == NGM_DL) {
            stufe = stufe_dl(bs, n);
            bedarf = schlitze_fuer(ngm_sender_bedarf(&n->dl) + ngm_se_bytes(&n->se), ngm_nutzlast(stufe));
        } else {
            stufe = stufe_ul(bs, n);
            bedarf = schlitze_fuer(n->puffer, ngm_nutzlast(stufe) - 6u);
        }
        if (pz->harq && (richtung == NGM_UL || ngm_bs_dl_haelt(bs, n))) {   /* C2: gehaltene Blöcke (Kopf) */
            const ngm_harq_satz *h = (richtung == NGM_DL) ? &n->harq_dl : &n->harq_ul;
            int dl = (richtung == NGM_DL) ? 1 : 0;
            unsigned wunsch = bedarf, neue = 0, stufe_jetzt = stufe;
            halten = 1;
            pflicht = pz->pfl[idx][richtung];
            if (pflicht >= 0) stufe = h->p[pflicht].stufe;  /* die Stufe einer Wiederholung ist die des Blocks */
            if (dl && pz->dl_zu[idx]) {                     /* Regel (h): Wechsel der Quittungsart läuft */
                if (pflicht >= 0) {
                    wechsel = (n->qart_wechsel == 2u && (unsigned)pflicht == (unsigned)n->qart_prozess) ? 1 : 0;
                    wunsch = wechsel ? 1u : ngm_harq_faellige(h, stufe);
                } else if (n->qart_wechsel == 1u && ngm_harq_offen(h) == 0u && ngm_se_wartend(&n->se) > 0u) {
                    wechsel = 1;
                    wunsch = 1u;
                } else {
                    return 0;
                }
            } else if (pflicht >= 0) {
                uint32_t bytes = dl ? ngm_sender_bedarf(&n->dl) + ngm_se_bytes(&n->se) : n->puffer;
                unsigned kap = dl ? ngm_nutzlast(stufe) : ngm_nutzlast(stufe) - 6u;
                /* neue Blöcke nur dazu, wenn die Wiederholung im gemischten Wort (rv 0) bis zu dieser Stufe trägt (H4,
                 * Messung C2.1) und die Stufe des Blocks nicht über der liegt, die die Schleife jetzt wählte */
                unsigned neu_b = (stufe <= NGM_GEMISCHT_MAX_STUFE && bytes > 0u && stufe <= stufe_jetzt)
                                     ? schlitze_fuer(bytes, kap) : 0u;
                /* C3.11 (cfg.wdh_gemischt = s + 1, Kopf): bis Stufe s auch über Stufe 2, dort aber nur die erste
                 * Wiederholung des Blocks (höchstens eine Sendung mit Nachweis) – danach das eigene Wort mit rv 2, 3 */
                if (!neu_b && bs->cfg.wdh_gemischt && stufe < (unsigned)bs->cfg.wdh_gemischt && h->p[pflicht].n_s <= 1u &&
                    bytes > 0u && stufe <= stufe_jetzt)
                    neu_b = schlitze_fuer(bytes, kap);
                gemischt = neu_b ? 1 : 0;
                wunsch = ngm_harq_faellige(h, stufe) + neu_b;
            }
            if (wunsch > NGM_SCHLITZE) wunsch = NGM_SCHLITZE;
            if (lauf_waehlen(h, &wunsch, pflicht, stufe, gemischt, dl, pz->plaetze_frei, &neue) < 0) {
                if (!dl) bs->plaetze.voll++;                /* H12: kein freier Pufferplatz bzw. kein freier Prozess */
                return 0;
            }
            bedarf = wunsch;
            res = dl ? 0u : neue;
        }
    } else if (art == Z_RUND) {
        klasse = pz->rund_klasse;
        al = pz->rund_al;
        stufe = pz->rund_stufe;
        kennung = NGM_EK_RUND;
    } else {                                                /* Anmeldeantwort: AL3, Stufe 0 (Plan §4 ngm_bs.c) */
        bedarf = (bs->anmeld_n + ANMELD_JE_BLOCK - 1u) / ANMELD_JE_BLOCK;
        if (bedarf > 2u) bedarf = 2u;
        if (bedarf < 1u) bedarf = 1u;
    }
    int moeglich = schlitz_moeglich(pz, art, richtung, idx, wechsel);
    if (moeglich <= 0) return moeglich;
    int kand = kand_waehlen(pz, pz->se_frei, klasse, al);
    if (kand < 0) return ngm_kand_waehlen(7u, klasse, al) >= 0 ? -1 : 0;   /* −1: nur die SE sind schon vergeben */
    pz->se_frei &= ~ngm_kand_se_maske((unsigned)kand);
    zuteilung *z = &pz->z[pz->nz++];
    memset(z, 0, sizeof *z);
    z->art = (uint8_t)art;
    z->richtung = (uint8_t)richtung;
    z->nutzer = (art == Z_NUTZER) ? (uint8_t)idx : (uint8_t)KEIN;
    z->kand = (uint8_t)kand;
    z->klasse = (uint8_t)klasse;
    z->stufe = (uint8_t)stufe;
    z->bedarf = (uint8_t)bedarf;
    z->kennung = kennung;
    z->pflicht = (int8_t)pflicht;
    z->halten = (uint8_t)halten;
    z->gemischt = (uint8_t)gemischt;
    z->wechsel = (uint8_t)wechsel;
    z->plaetze = (uint8_t)res;
    pz->plaetze_frei -= res;
    if (richtung == NGM_DL) pz->n_dl++;
    else pz->n_ul++;
    if (art == Z_NUTZER) {
        if (richtung == NGM_DL) pz->hat_dl[idx] = 1;
        else pz->hat_ul[idx] = 1;
    }
    return 1;
}

static void gruppe_versuchen(planer *pz);                 /* C4b, unten (Kopf) */

static int abfrage_faellig(const planer *pz, const ngm_nutzer *n)
{
    int32_t alter = (int32_t)(pz->K - n->letzte_ul);
    int32_t noetig = (pz->ton && n->sr_ton) ? (int32_t)ngm_plan_abfrage_periode_c2(pz->nutzerzahl)   /* H13 */
                                             : (int32_t)ngm_plan_abfrage_periode(pz->nutzerzahl);
    if (ngm_sender_bedarf(&n->dl) > 0u && noetig < 2) noetig = 2;   /* DL-Verkehr: nicht jeden Unterrahmen (Kopf) */
    return alter >= noetig;
}

/* Schritte 1 – 6 (Kopf): füllt pz->z bis 3 Worte; ruft sich nach dem Zurücknehmen erneut auf (schon Gewähltes bleibt) */
static void auswahl(planer *pz)
{
    ngm_bs *bs = pz->bs;
    if (pz->harq || pz->ton || bs->cfg.ra_neu) {            /* 0 Dringendes (C2.13, Kopf): geht auch den Wiederholungen vor */
        if (bs->anmeld_n && (int32_t)(pz->K - bs->anmeld[0].sfz) >= (int32_t)ANMELD_DRINGEND)
            versuchen(pz, Z_ANMELD, NGM_DL, 0);
        while (pz->nz < NGM_SW_MAX) {                       /* die am längsten wartende Abfrage zuerst */
            int beste = -1, beste_erst = 0;
            int32_t alter_max = (int32_t)ABFRAGE_DRINGEND - 1;
            for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
                const ngm_nutzer *n = &bs->n[u];
                int32_t alter = (int32_t)(pz->K - n->letzte_ul), dabei = (int32_t)(pz->K - n->angemeldet_sfz);
                int erst = 0;
                if (dabei < alter) alter = dabei;           /* ein neuer Nutzer wartet erst seit seiner Anmeldung */
                /* C3 (N10, Kopf "Erste Abfrage"): Antwort gesendet, noch nie gehört – nach ERSTABFRAGE_DRINGEND
                 * Unterrahmen ohne UL-Zuteilung so dringend wie ein anderer nach ABFRAGE_DRINGEND */
                if (bs->cfg.ra_neu && n->belegt && !n->gehoert && n->antwort_da) {
                    int32_t seit = (int32_t)(pz->K - n->antwort_sfz);
                    if (seit < alter) alter = seit;
                    if (alter >= (int32_t)ERSTABFRAGE_DRINGEND) {
                        alter += (int32_t)(ABFRAGE_DRINGEND - ERSTABFRAGE_DRINGEND);
                        erst = 1;
                    }
                }
                if (!n->belegt || pz->hat_ul[u] || pz->aus[u][NGM_UL] || pz->dringend[u] || alter <= alter_max) continue;
                beste = (int)u;
                beste_erst = erst;
                alter_max = alter;
            }
            if (beste < 0) break;
            pz->dringend[beste] = 1;
            if (versuchen(pz, Z_NUTZER, NGM_UL, (unsigned)beste) > 0) {
                if (beste_erst) bs->st.abfragen_erst++;
                else bs->st.abfragen_dringend++;
            }
        }
    }
    uint8_t wdh_versucht[NGM_NUTZER_MAX] = { 0 };           /* je Aufruf neu: nach dem Zurücknehmen wird neu versucht */
    if (pz->harq)                                           /* 1 Wiederholungen zuerst (H12, H15) */
        while (pz->nz < NGM_SW_MAX) {                       /* der Nutzer mit dem ältesten fälligen Block zuerst (Kopf) */
            unsigned erst = (pz->K & 1u) ? NGM_UL : NGM_DL;  /* je Nutzer abwechselnd DL/UL zuerst (Kopf, C2.13) */
            int beste = -1;
            int32_t alter_b = 0;
            for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
                const ngm_nutzer *n = &bs->n[u];
                if (!n->belegt || wdh_versucht[u]) continue;
                for (unsigned r = 0; r < 2u; r++) {
                    if (pz->pfl[u][r] < 0) continue;
                    const ngm_harq *q = (r == NGM_DL) ? &n->harq_dl.p[pz->pfl[u][r]] : &n->harq_ul.p[pz->pfl[u][r]];
                    int32_t alter = (int32_t)(pz->K - q->sfz_erst);
                    if (beste < 0 || alter > alter_b) {
                        beste = (int)u;
                        alter_b = alter;
                    }
                }
            }
            if (beste < 0) break;
            wdh_versucht[beste] = 1;
            if (pz->pfl[beste][erst] >= 0) versuchen(pz, Z_NUTZER, erst, (unsigned)beste);
            if (pz->pfl[beste][erst ^ 1u] >= 0) versuchen(pz, Z_NUTZER, erst ^ 1u, (unsigned)beste);
        }
    if (bs->anmeld_n) versuchen(pz, Z_ANMELD, NGM_DL, 0);
    for (unsigned i = 0; i < NGM_NUTZER_MAX && pz->nz < NGM_SW_MAX; i++) {
        unsigned u = (bs->rr / 2u + i) % NGM_NUTZER_MAX;
        if (bs->n[u].belegt && ngm_se_wartend(&bs->n[u].se)) versuchen(pz, Z_NUTZER, NGM_DL, u);
    }
    gruppe_versuchen(pz);                                   /* C4b (RG5): Format G nach den Steuerelementen (Kopf) */
    if (pz->ton)                                            /* SR-Zuteilungen (H13): nur aus der Ruhe (Kopf, C2.13) */
        for (unsigned i = 0; i < NGM_NUTZER_MAX && pz->nz < NGM_SW_MAX; i++) {
            unsigned u = (bs->rr / 2u + i) % NGM_NUTZER_MAX;
            if (bs->n[u].belegt && bs->n[u].sr_offen && bs->n[u].puffer == 0u) versuchen(pz, Z_NUTZER, NGM_UL, u);
        }
    /* überfällige Abfragen (Kopf): die am längsten wartende zuerst */
    while (pz->nz < NGM_SW_MAX) {
        int beste = -1;
        int32_t alter_max = (int32_t)ABFRAGE_UEBERFAELLIG - 1;
        for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
            const ngm_nutzer *n = &bs->n[u];
            int32_t alter = (int32_t)(pz->K - n->letzte_ul);
            if (!n->belegt || pz->hat_ul[u] || pz->aus[u][NGM_UL] || pz->ueberf[u] || alter <= alter_max) continue;
            beste = (int)u;
            alter_max = alter;
        }
        if (beste < 0) break;
        pz->ueberf[beste] = 1;
        versuchen(pz, Z_NUTZER, NGM_UL, (unsigned)beste);
    }
    for (unsigned i = 0; i < RR_EINTRAEGE && pz->nz < NGM_SW_MAX; i++) {
        unsigned e = (bs->rr + i) % RR_EINTRAEGE;
        int r_v = 0;
        if (e == RR_RUND) {
            if (pz->nutzerzahl && bs->rund.zahl) r_v = versuchen(pz, Z_RUND, NGM_DL, 0);
        } else {
            unsigned u = e / 2u, r = e % 2u;
            const ngm_nutzer *n = &bs->n[u];
            if (!n->belegt) continue;
            if (r == NGM_DL) {
                if (ngm_sender_bedarf(&n->dl) > 0u) r_v = versuchen(pz, Z_NUTZER, NGM_DL, u);
            } else if (n->puffer > 0u || abfrage_faellig(pz, n)) {
                r_v = versuchen(pz, Z_NUTZER, NGM_UL, u);
            }
        }
        if (r_v > 0) {
            pz->z[pz->nz - 1u].reihum = 1;
            pz->z[pz->nz - 1u].rr_e = (uint8_t)e;
        } else if (r_v < 0 && pz->blockiert < 0) {
            pz->blockiert = (int)e;                         /* erster Eintrag, der nur an knappen SE/Schlitzen scheiterte */
        }
    }
    /* C3.11 (cfg.abfrage_frei, Kopf "Freie Abfrage"): bei wenigen Nutzern als letzte Zuteilung eine Abfrage reihum an
     * einen Nutzer ohne Zuteilung in diesem Unterrahmen – nur wenn ein Wort und U0 oder U1 sonst frei blieben */
    if (bs->cfg.abfrage_frei && pz->nutzerzahl && pz->nutzerzahl <= (unsigned)bs->cfg.abfrage_frei && !pz->frei_da &&
        pz->nz < NGM_SW_MAX && pz->n_ul < (unsigned)pz->ul_frei[0] + (unsigned)pz->ul_frei[1])
        for (unsigned i = 0; i < NGM_NUTZER_MAX; i++) {
            unsigned u = (bs->rr_frei + i) % NGM_NUTZER_MAX;
            if (!bs->n[u].belegt || pz->hat_ul[u] || pz->hat_dl[u] || pz->aus[u][NGM_UL] || pz->pfl[u][NGM_UL] >= 0)
                continue;
            if (versuchen(pz, Z_NUTZER, NGM_UL, u) > 0) {
                pz->z[pz->nz - 1u].frei = 1;
                pz->frei_da = 1;
                bs->rr_frei = (u + 1u) % NGM_NUTZER_MAX;
                break;
            }
        }
}

/* C4b (RG2; Kopf): Mitglied der Gruppe, das jetzt einen Befehl über Format G bekommen darf */
static int gw_mitglied(const planer *pz, unsigned u)
{
    const ngm_nutzer *n = &pz->bs->n[u];
    return n->belegt && n->gw_frisch && ngm_bs_konfig_da(n) && pz->klasse[u] == NGM_K0 && !pz->hat_dl[u] && !pz->hat_ul[u] &&
           pz->pfl[u][NGM_DL] < 0 && pz->pfl[u][NGM_UL] < 0 && ngm_bs_ruhend(n);
}

/* C4b (RG2 – RG5; Kopf): höchstens ein Wort Format G je Plan */
static void gruppe_versuchen(planer *pz)
{
    ngm_bs *bs = pz->bs;
    if (pz->gw_versucht || !ngm_bs_gruppen(bs)) return;
    pz->gw_versucht = 1;
    for (unsigned j = 0; j < NGM_GRUPPEN; j++) {
        const unsigned g = (bs->rr_gruppe + j) % NGM_GRUPPEN;
        unsigned al = 1u, befehle = 0, mit = 0, bewertet = 0;
        for (unsigned i = 0; i < NGM_GRUPPE_PLAETZE; i++) {
            const unsigned u = NGM_GRUPPE_PLAETZE * g + i;
            if (!gw_mitglied(pz, u)) continue;
            const ngm_nutzer *n = &bs->n[u];
            ngm_zeitlage z = n->zl;                         /* Vorschau an Kopien (Kopf) */
            ngm_pegel p = n->pg;
            bewertet |= 1u << i;
            if (!ngm_regel_befehl8_g(&z, pz->K) && ngm_pegel_tpc(&p, pz->K) == 1u) continue;
            mit |= 1u << i;
            befehle++;
            unsigned a = al_noetig(bs, n, NGM_K0);
            if (a > al) al = a;
        }
        if (!befehle) {                                     /* ausgewertet, kein Schritt nötig (RG2) */
            for (unsigned i = 0; i < NGM_GRUPPE_PLAETZE; i++)
                if ((bewertet >> i) & 1u) bs->n[NGM_GRUPPE_PLAETZE * g + i].gw_frisch = 0;
            continue;
        }
        int kand = kand_waehlen(pz, pz->se_frei, NGM_K0, al);
        if (kand < 0) return;                               /* keine SE frei: die Messung bleibt frisch */
        pz->se_frei &= ~ngm_kand_se_maske((unsigned)kand);
        ngm_gw gw;
        for (unsigned i = 0; i < NGM_GRUPPE_PLAETZE; i++) {
            ngm_nutzer *n = &bs->n[NGM_GRUPPE_PLAETZE * g + i];
            gw.tpc[i] = 1u;
            gw.ta[i] = 0;
            if ((bewertet >> i) & 1u) n->gw_frisch = 0;     /* RG3: ein Befehl je Messung */
            if (!((mit >> i) & 1u)) continue;
            int ta = ngm_regel_befehl8_g(&n->zl, pz->K);
            if (ta) {
                ngm_regel_wirksam(&n->zl, pz->K + NGM_STELL_VORLAUF_SF);   /* RZ3: Messungen bis UL K + 2 verwerfen */
                bs->st.ta_befehle8++;
                bs->st.gw_ta++;
            }
            unsigned tpc = ngm_pegel_tpc(&n->pg, pz->K);    /* verschiebt das Mittel, Sperre bis UL K + 2 (RP2) */
            if (tpc != 1u) {
                bs->st.tpc_schritte++;
                bs->st.gw_tpc++;
                n->hg_offen = 1;                            /* RM4: hg_neu zum Stellzeitpunkt */
                n->hg_ab = pz->K + NGM_STELL_VORLAUF_SF;
            }
            gw.tpc[i] = (uint8_t)tpc;
            gw.ta[i] = (int8_t)ta;
        }
        pz->gw_kand = kand;
        pz->gw_kennung = ngm_gruppe_kennung(g);
        pz->gw_nutz = ngm_gw_pack(&gw);
        bs->rr_gruppe = (g + 1u) % NGM_GRUPPEN;
        return;
    }
}

static int nutzer_von(const planer *pz, uint8_t bel)
{
    if (bel == KEIN) return -1;
    return (pz->z[bel].art == Z_NUTZER) ? (int)pz->z[bel].nutzer : -1;
}

static int erlaubt(const planer *pz, const zuteilung *z, unsigned r, unsigned k)
{
    if (z->art == Z_ANMELD) return !(pz->sf1 && k < 2u);
    if (z->art == Z_RUND) {                                 /* ein Schlitz, den jeder angemeldete Nutzer hört */
        if (k == 0u || k == 1u) {
            for (unsigned u = 0; u < NGM_NUTZER_MAX; u++)
                if (pz->bs->n[u].belegt && (k == 0u ? pz->sperre_d0[u] : pz->sperre_d1[u])) return 0;
            return 1;
        }
        if (pz->ton)                                        /* Regel (e): die T1-Quittung eines Nutzers der Art F entfiele */
            for (unsigned u = 0; u < NGM_NUTZER_MAX; u++)
                if (pz->bs->n[u].belegt && pz->art_f[u] && pz->hat_dl[u]) return 0;
        return nutzer_von(pz, pz->ul_bel[k - 2u]) < 0;      /* D2 ↔ U0, D3 ↔ U1 */
    }
    int u = (int)z->nutzer;
    if (r == NGM_DL) {
        if (pz->ton && (z->wechsel || pz->art_f[u]) && k >= 2u) return 0;   /* Art F, Wechselblock: nur D0, D1 */
        if (pz->ton && pz->sperre_d02[u] && k <= 2u) return 0;              /* Regel (g) */
        if (pz->ton && pz->art_b[u] && k == 3u) return 0;                   /* Art B: D3 gar nicht (Kopf, Regel g) */
        if (k == 0u) return !pz->sperre_d0[u];
        if (k == 1u) return !pz->sperre_d1[u];
        return nutzer_von(pz, pz->ul_bel[k - 2u]) != u;
    }
    if (k < 2u) return nutzer_von(pz, pz->dl_bel[k + 2u]) != u;
    if (z->frei) return 0;                                  /* C3.11: eine freie Abfrage nie in U2/U3 (Kopf) */
    if (pz->hat_dl[u]) return 0;                            /* Regel (c) */
    if (k == 2u && pz->sperre_u2[u]) return 0;              /* Regel (a) */
    if (k == 2u) return ku_erreichbar(pz->bs, &pz->bs->n[u]);   /* Regel (d) */
    return 1;
}

static void verteilen(planer *pz)
{
    static const uint8_t FR[8] = { NGM_DL, NGM_DL, NGM_UL, NGM_UL, NGM_DL, NGM_DL, NGM_UL, NGM_UL };
    static const uint8_t FK[8] = { 0, 1, 0, 1, 2, 3, 2, 3 };
    for (unsigned f = 0; f < 8u; f++) {
        unsigned r = FR[f], k = FK[f];
        if (r == NGM_DL ? !pz->dl_frei[k] : !pz->ul_frei[k]) continue;
        int beste = -1;
        for (unsigned g = 0; g < pz->nz; g++) {
            const zuteilung *z = &pz->z[g];
            if (z->richtung != r || z->zahl >= z->bedarf || !erlaubt(pz, z, r, k)) continue;
            if (beste < 0 || z->zahl < pz->z[beste].zahl) beste = (int)g;
        }
        if (beste < 0) continue;
        zuteilung *z = &pz->z[beste];
        z->zahl++;
        z->maske = (uint8_t)(z->maske | (1u << k));
        if (r == NGM_DL) pz->dl_bel[k] = (uint8_t)beste;
        else pz->ul_bel[k] = (uint8_t)beste;
    }
}

static void dl_eintrag(ngm_bs *bs, ngm_plan *pl, unsigned k, const zuteilung *z, ngm_bau *bau)
{
    ngm_dl_eintrag *e = &pl->dl[k];
    e->gueltig = 1;
    e->stufe = z->stufe;
    e->rv = 0;
    e->nutzer = z->nutzer;
    e->kennung = z->kennung;
    e->len = (uint16_t)ngm_tbs_bytes(z->stufe);
    e->blk_id = NGM_BLK_ID(pl->sfz, NGM_DL, k);
    e->prozess = 0;
    e->wdh = 0;
    e->harq = 0;
    ngm_bau_start(bau, e->daten, e->len);
    if (z->stufe < NGM_STUFEN) bs->st.dl_bloecke[z->stufe]++;
    bs->st.schlitze_dl++;
}

/* C2: ein Wort an einen Nutzer, dessen Blöcke die BS hält (H1 – H4, H12). Wählt den Lauf der Prozesse für die Schlitze
 * der Maske, trägt Wiederholungen und neue Blöcke in den Plan ein und füllt Maske, Prozess, NDI und RV-Index des Worts.
 * Schlitze, für die es keinen Prozess (oder im UL keinen Pufferplatz) gibt, fallen von oben aus der Maske.
 * Liefert 0, wenn kein Schlitz blieb. */
static int wort_c2(planer *pz, ngm_plan *pl, zuteilung *z, ngm_sw *d)
{
    ngm_bs *bs = pz->bs;
    ngm_nutzer *n = &bs->n[z->nutzer];
    int dl = (z->richtung == NGM_DL) ? 1 : 0;
    ngm_harq_satz *h = dl ? &n->harq_dl : &n->harq_ul;
    unsigned laenge = z->zahl, neue = 0, i = 0, n_neu = 0, maske = 0, c = 0;
    int pflicht = z->pflicht;
    int start = lauf_waehlen(h, &laenge, pflicht, z->stufe, z->gemischt, dl, NGM_HARQ_PLAETZE - bs->plaetze.zahl, &neue);
    if (start < 0) {
        z->zahl = 0;
        z->maske = 0;
        return 0;
    }
    for (unsigned k = 0; k < NGM_SCHLITZE; k++)
        if ((z->maske >> k) & 1u) {
            if (c < laenge) maske |= 1u << k;
            c++;
        }
    z->maske = (uint8_t)maske;
    z->zahl = (uint8_t)laenge;
    unsigned rv_idx = 0u;                                   /* H4: ein Wort mit einem neuen Block trägt Index 0 */
    if (!neue) {                                            /* Wort nur aus Wiederholungen: NGM_RV_FOLGE[pos] (Kopf) */
        rv_idx = ngm_harq_rv_idx(&h->p[start]);
        for (unsigned j = 0; j < laenge; j++)               /* ein Block mit leerem Puffer (pos = 0) braucht rv 0 */
            if (h->p[((unsigned)start + j) % NGM_HARQ_N].pos == 0u) rv_idx = NGM_RV_FOLGE[0];
    }
    d->maske = (uint8_t)maske;
    d->harq = (uint8_t)start;
    d->rv = (uint8_t)rv_idx;
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
        if (!((maske >> k) & 1u)) continue;
        unsigned p = ((unsigned)start + i) % NGM_HARQ_N;
        ngm_harq *q = &h->p[p];
        int wdh = (q->zustand == NGM_HZ_FAELLIG) ? 1 : 0;
        i++;
        if (dl) {
            ngm_dl_eintrag *e = &pl->dl[k];
            if (wdh) {                                      /* derselbe Block, dieselben geweißten Bytes (ngm_pdu.c) */
                e->gueltig = 1;
                e->stufe = q->stufe;
                e->nutzer = z->nutzer;
                e->kennung = z->kennung;
                e->len = q->len;
                e->blk_id = q->blk_id;
                memcpy(e->daten, q->block, q->len);
                ngm_harq_nochmal(h, p, pz->K);
                if (q->stufe < NGM_STUFEN) bs->st.dl_bloecke[q->stufe]++;
                bs->st.schlitze_dl++;
                bs->st.dl_wdh++;
                n->dl_wdh++;
            } else {
                ngm_bau bau;
                dl_eintrag(bs, pl, k, z, &bau);
                ngm_se_einbauen(&n->se, &bau);
                if (!z->wechsel) ngm_bau_daten(&bau, &n->dl, e->blk_id, bs->cfg.spur, bs->cfg.spur_arg);
                ngm_bau_ende(&bau);
                ngm_harq_start(h, p, pz->K, z->stufe, e->daten, e->len, e->blk_id);
                unsigned arten = ngm_se_gelegt(&n->se, p);  /* Elemente bleiben, bis dieser Block quittiert ist */
                if (((arten >> NGM_SE_KONFIG) & 1u) && n->qart_wechsel == 1u) {
                    n->qart_wechsel = 2;                    /* Regel (h): das Element Konfiguration ist unterwegs */
                    n->qart_prozess = (uint8_t)p;
                }
                bs->st.dl_neu++;
                n_neu++;
            }
            e->rv = NGM_RV_WERT[rv_idx & 3u];
            q->rv_idx = (uint8_t)rv_idx;                    /* für pos nach der Quittung (ngm_harq_fehlschlag, H4) */
            e->prozess = (uint8_t)p;
            e->wdh = (uint8_t)wdh;
            e->harq = 1;
            /* wo und nach welcher Art die Quittung kommt (C2-Naht §2.2, H6, H10) */
            q->schlitz = (uint8_t)k;
            q->qart = n->quittungsart;
            q->beide = (n->qart_wechsel == 2u && p == (unsigned)n->qart_prozess) ? 1u : 0u;
            q->qart2 = q->beide ? n->qart_neu : n->quittungsart;
            if (q->qart == NGM_QART_F) {
                q->q_symbol = NGM_TON_T1;
                q->q_sfz = pz->K;
            } else {
                q->q_symbol = NGM_TON_T2;
                q->q_sfz = (k == 3u) ? pz->K + 1u : pz->K;  /* D3 steht im T2 des folgenden UL-Unterrahmens */
            }
            n->dl_bloecke++;
        } else {
            ngm_ul_eintrag *e = &pl->ul[k];
            if (wdh) {
                ngm_harq_nochmal(h, p, pz->K);
                e->neu = q->platz_neu ? 1u : 0u;            /* H12: Neuanfang nach einer Sendung ohne Signal */
                if (q->platz_neu) bs->st.ul_neuanfang++;
                q->platz_neu = 0;
                bs->st.ul_wdh++;
                n->ul_wdh++;
            } else {
                int platz = ngm_harq_platz_vergeben(&bs->plaetze, pz->K);
                ngm_harq_start(h, p, pz->K, z->stufe, NULL, 0, NGM_BLK_ID(pz->K, NGM_UL, k));
                q->platz = (uint8_t)(platz < 0 ? 0 : platz);
                q->platz_da = (platz >= 0) ? 1u : 0u;
                e->neu = 1;
                bs->st.ul_neu++;
                n_neu++;
            }
            q->schlitz = (uint8_t)k;
            q->rv_idx = (uint8_t)rv_idx;                    /* für pos nach dem Paket (ngm_harq_fehlschlag, H4) */
            e->gueltig = 1;
            e->stufe = q->stufe;
            e->rv = NGM_RV_WERT[rv_idx & 3u];
            e->platz = q->platz;
            e->nutzer = z->nutzer;
            e->kennung = z->kennung;
            e->prozess = (uint8_t)p;
            e->wdh = (uint8_t)wdh;
            bs->st.schlitze_ul++;
        }
        if (q->ndi) d->ndi = (uint8_t)(d->ndi | (1u << k));
    }
    z->neue = (uint8_t)n_neu;
    bs->st.rv_idx[rv_idx & 3u]++;
    if (!neue) bs->st.worte_wdh++;
    if (neue && neue < laenge && z->stufe > NGM_GEMISCHT_MAX_STUFE) bs->st.worte_gemischt_hoch++;   /* C3.11 */
    return 1;
}

static void ausfuellen(planer *pz, ngm_plan *pl)
{
    ngm_bs *bs = pz->bs;
    unsigned w = 0;
    for (unsigned g = 0; g < pz->nz; g++) {
        zuteilung *z = &pz->z[g];
        if (!z->zahl) {
            bs->st.zuteilung_ohne_schlitz++;
            continue;
        }
        ngm_sw d;
        memset(&d, 0, sizeof d);
        d.r = (z->richtung == NGM_UL) ? 1u : 0u;
        d.maske = z->maske;
        d.stufe = z->stufe;
        z->neue = z->zahl;
        if (z->art == Z_NUTZER && z->halten) {              /* C2: Blöcke, die die BS bis zur Quittung hält */
            if (!wort_c2(pz, pl, z, &d)) {
                bs->st.zuteilung_ohne_schlitz++;
                continue;
            }
        } else {
            int erster = 1;
            for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
                if (!((z->maske >> k) & 1u)) continue;
                int p = -1;
                if (z->richtung == NGM_DL) {
                    ngm_bau bau;
                    dl_eintrag(bs, pl, k, z, &bau);
                    if (z->art == Z_NUTZER) {
                        ngm_nutzer *n = &bs->n[z->nutzer];
                        ngm_se_einbauen(&n->se, &bau);
                        ngm_bau_daten(&bau, &n->dl, pl->dl[k].blk_id, bs->cfg.spur, bs->cfg.spur_arg);
                        ngm_bau_ende(&bau);
                        p = ngm_harq_neu(&n->harq_dl, pz->K, z->stufe, pl->dl[k].daten, pl->dl[k].len);
                        if (p >= 0) {
                            if (ngm_harq_ndi(&n->harq_dl, (unsigned)p)) d.ndi = (uint8_t)(d.ndi | (1u << k));
                            ngm_harq_fertig(&n->harq_dl, (unsigned)p);  /* C1: jede Sendung neu */
                            pl->dl[k].prozess = (uint8_t)p;
                        }
                        n->dl_bloecke++;
                    } else if (z->art == Z_RUND) {
                        ngm_bau_daten(&bau, &bs->rund, pl->dl[k].blk_id, bs->cfg.spur, bs->cfg.spur_arg);
                        ngm_bau_ende(&bau);
                    } else {
                        for (unsigned a = 0; a < ANMELD_JE_BLOCK && bs->anmeld_n; a++) {
                            uint8_t b[8];
                            ngm_se_anmeld_packen(&bs->anmeld[0].a, b);
                            if (ngm_bau_se(&bau, NGM_SE_ANMELD, b, 8) < 0) break;
                            if (bs->cfg.ra_neu) ngm_bs_antwort_gesendet(bs, bs->anmeld[0].a.ek, pz->K);   /* C3 (N10) */
                            bs->anmeld_n--;
                            if (bs->anmeld_n) memmove(&bs->anmeld[0], &bs->anmeld[1], bs->anmeld_n * sizeof bs->anmeld[0]);
                        }
                        ngm_bau_ende(&bau);
                    }
                    if (z->art != Z_NUTZER && pz->harq) pl->dl[k].prozess = NGM_PROZESS_RUND;
                } else {
                    ngm_nutzer *n = &bs->n[z->nutzer];
                    ngm_ul_eintrag *e = &pl->ul[k];
                    int platz = ngm_harq_platz_vergeben(&bs->plaetze, pz->K);
                    p = ngm_harq_neu(&n->harq_ul, pz->K, z->stufe, NULL, 0);
                    if (p >= 0) {
                        if (ngm_harq_ndi(&n->harq_ul, (unsigned)p)) d.ndi = (uint8_t)(d.ndi | (1u << k));
                        ngm_harq_fertig(&n->harq_ul, (unsigned)p);
                    }
                    e->gueltig = 1;
                    e->stufe = z->stufe;
                    e->rv = 0;
                    e->neu = 1;
                    e->platz = (uint8_t)(platz < 0 ? 0 : platz);
                    e->nutzer = z->nutzer;
                    e->kennung = z->kennung;
                    e->prozess = (uint8_t)(p < 0 ? 0 : p);
                    e->wdh = 0;
                    bs->st.schlitze_ul++;
                }
                if (erster && p >= 0) d.harq = (uint8_t)p;
                erster = 0;
            }
            if (z->art != Z_NUTZER && pz->harq) d.harq = NGM_PROZESS_RUND;   /* H1: Worte an 0xFFFF/0xFFFE */
        }
        if (z->art == Z_NUTZER) {
            ngm_nutzer *n = &bs->n[z->nutzer];
            if (z->richtung == NGM_DL) {
                d.f = ((int32_t)(pz->K - n->kg_sfz) >= KG_ALTER || !n->snr_dl_ok) ? 1u : 0u;
                bs->st.worte_dl++;
            } else {
                uint32_t kap = (uint32_t)z->neue * (ngm_nutzlast(z->stufe) - 3u);
                if (n->puffer == 0u) bs->st.abfragen++;
                if (z->frei) bs->st.abfragen_frei++;        /* C3.11 (cfg.abfrage_frei) */
                n->puffer = (n->puffer > kap) ? n->puffer - kap : 0u;
                n->letzte_ul = pz->K;
                if (n->sr_offen) {                          /* H13: die Anforderung ist bedient */
                    n->sr_offen = 0;
                    bs->st.sr_zuteilungen++;
                }
                d.f = 1u;                                   /* TPC 0 dB (C1 … C3) */
                if (bs->cfg.fein) {                         /* C4 (RP2): Leistungsschritt in jedem UL-Wort */
                    d.f = (uint8_t)ngm_pegel_tpc(&n->pg, pz->K);
                    if (d.f != 1u) {
                        bs->st.tpc_schritte++;
                        n->hg_offen = 1;                    /* RM4: hg_neu zum Stellzeitpunkt UL K + 2 */
                        n->hg_ab = pz->K + NGM_STELL_VORLAUF_SF;
                    }
                }
                bs->st.worte_ul++;
            }
            if (z->klasse == NGM_KU) bs->st.worte_ku++;
            if (z->klasse == NGM_KT) bs->st.worte_kt++;
        } else if (z->art == Z_RUND) {
            bs->st.worte_rund++;
        } else {
            bs->st.worte_anmeld++;
        }
        uint32_t nutz = ngm_dci_pack(&d);
        ngm_sw_eintrag *s = &pl->sw[w++];
        s->gueltig = 1;
        s->kand = z->kand;
        s->kennung = z->kennung;
        s->nutz = nutz;
        if (bs->cfg.kode_t3) (void)ngm_dci_ring_t3(ngm_dci_block(nutz, z->kennung), s->ring);   /* C3 (N14): 108 bit */
        else ngm_dci_ring(ngm_dci_block(nutz, z->kennung), s->ring);
        bs->st.worte_al[ngm_kand_al(z->kand)]++;
    }
    if (pz->gw_kand >= 0 && w < NGM_SW_MAX) {               /* C4b (RG5): das Wort Format G (Kopf) */
        ngm_sw_eintrag *s = &pl->sw[w++];
        s->gueltig = 1;
        s->kand = (uint8_t)pz->gw_kand;
        s->kennung = pz->gw_kennung;
        s->nutz = pz->gw_nutz;
        if (bs->cfg.kode_t3) (void)ngm_dci_ring_t3(ngm_dci_block(pz->gw_nutz, pz->gw_kennung), s->ring);
        else ngm_dci_ring(ngm_dci_block(pz->gw_nutz, pz->gw_kennung), s->ring);
        bs->st.worte_al[ngm_kand_al((unsigned)pz->gw_kand)]++;
        bs->st.gw_gesendet++;
    }
}

/* C2: Klassen, Sperren und fällige Wiederholungen je Nutzer (Kopf). vor = Plan K − 1, vor2 = Plan K − 2 (oder NULL) */
static void c2_vorbereiten(planer *pz, const ngm_plan *vor, const ngm_plan *vor2)
{
    ngm_bs *bs = pz->bs;
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
        const ngm_nutzer *n = &bs->n[u];
        if (!n->belegt) continue;
        if (pz->harq) {
            pz->pfl[u][NGM_UL] = (int8_t)ngm_harq_faellig(&n->harq_ul);
            if (ngm_bs_dl_haelt(bs, n)) pz->pfl[u][NGM_DL] = (int8_t)ngm_harq_faellig(&n->harq_dl);
        }
        if (!pz->ton) continue;
        unsigned a1 = n->quittungsart, a2 = n->qart_wechsel ? n->qart_neu : n->quittungsart;
        int d02 = 0, d3v = 0, d3vv = 0;
        pz->art_eb[u] = (a1 == NGM_QART_E || a1 == NGM_QART_B || a2 == NGM_QART_E || a2 == NGM_QART_B) ? 1u : 0u;
        pz->art_b[u] = (a1 == NGM_QART_B || a2 == NGM_QART_B) ? 1u : 0u;
        pz->art_f[u] = (a1 == NGM_QART_F || a2 == NGM_QART_F) ? 1u : 0u;
        pz->dl_zu[u] = n->qart_wechsel ? 1u : 0u;
        if (vor) {
            for (unsigned k = 0; k < 3u; k++)
                if (vor->dl[k].gueltig && vor->dl[k].nutzer == u && vor->dl[k].kennung == n->ek) d02 = 1;
            d3v = vor->dl[3].gueltig && vor->dl[3].nutzer == u && vor->dl[3].kennung == n->ek;
        }
        if (vor2) d3vv = vor2->dl[3].gueltig && vor2->dl[3].nutzer == u && vor2->dl[3].kennung == n->ek;
        if (pz->art_eb[u] && (d02 || d3vv)) {               /* sendet in T2 von UL K − 1: liest in K nur SE2 */
            pz->klasse[u] = (pz->klasse[u] == NGM_KU) ? NGM_KTU : NGM_KT;
            pz->kt_zahl++;
        }
        if (pz->art_eb[u] && d3v) pz->sperre_u2[u] = 1;     /* Regel (a): sonst KTU in K + 1 */
        if (pz->art_b[u] && d3v) pz->sperre_d02[u] = 1;     /* Regel (g): Bündel nie über zwei Worte */
    }
}

/* C2: Klasse, in der die Rundsendung für jeden angemeldeten Nutzer lesbar ist (KTU = für keinen Kandidaten) */
static unsigned rund_klasse_c2(const planer *pz)
{
    int kt = 0, ku = 0, ktu = 0;
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
        if (!pz->bs->n[u].belegt) continue;
        if (pz->klasse[u] == NGM_KT) kt = 1;
        else if (pz->klasse[u] == NGM_KU) ku = 1;
        else if (pz->klasse[u] != NGM_K0) ktu = 1;
    }
    if (ktu || (kt && ku)) return NGM_KTU;
    if (kt) return NGM_KT;
    return ku ? NGM_KU : NGM_K0;
}

void ngm_plan_lauf(ngm_bs *bs, uint32_t sfz_ziel, ngm_plan *pl)
{
    planer pz;
    memset(&pz, 0, sizeof pz);
    pz.bs = bs;
    pz.K = sfz_ziel;
    pz.blockiert = -1;
    pz.gw_kand = -1;                                        /* C4b: kein Wort Format G */
    memset(pl, 0, sizeof *pl);
    pl->sfz = sfz_ziel;
    pl->k_sf = (uint8_t)(sfz_ziel % NGM_SF_JE_RAHMEN);
    pl->ring_l = (uint8_t)(bs->cfg.kode_t3 ? NGM_RING_BITS_T3 : NGM_RING_BITS);   /* C3: Ringlänge der Worte (SW_TAB) */
    pz.sf0 = (pl->k_sf == 0u);
    pz.sf1 = (pl->k_sf == 1u);
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
        pl->dl[k].stufe = pl->ul[k].stufe = NGM_STUFE_KEINE;
        pl->dl[k].nutzer = pl->ul[k].nutzer = NGM_NUTZER_KEIN;
        pz.dl_frei[k] = pz.ul_frei[k] = 1;
        pz.dl_bel[k] = pz.ul_bel[k] = KEIN;
    }
    if (pz.sf0) {
        pz.dl_frei[3] = 0;
        pz.ul_frei[1] = 0;
        pz.ul_frei[3] = 0;
    }
    pz.se_frei = 7u;
    pz.ton = bs->cfg.ton_en ? 1 : 0;
    pz.harq = bs->cfg.harq_en ? 1 : 0;
    pz.plaetze_frei = (bs->plaetze.zahl < NGM_HARQ_PLAETZE) ? NGM_HARQ_PLAETZE - bs->plaetze.zahl : 0u;
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) pz.pfl[u][NGM_DL] = pz.pfl[u][NGM_UL] = -1;

    /* Klassen und gesperrte DL-Schlitze aus UL K − 1 */
    const ngm_plan *vor = ngm_bs_plan_von(bs, sfz_ziel - 1u);
    if (vor)
        for (unsigned k = 2; k < NGM_SCHLITZE; k++) {
            const ngm_ul_eintrag *e = &vor->ul[k];
            if (!e->gueltig || e->nutzer >= NGM_NUTZER_MAX) continue;
            if (!bs->n[e->nutzer].belegt || bs->n[e->nutzer].ek != e->kennung) continue;
            if (k == 2u) {
                pz.klasse[e->nutzer] = NGM_KU;
                pz.sperre_d0[e->nutzer] = 1;
            } else {
                pz.sperre_d1[e->nutzer] = 1;
            }
        }
    if (pz.ton || pz.harq) c2_vorbereiten(&pz, vor, ngm_bs_plan_von(bs, sfz_ziel - 2u));
    /* C4b (RS3; Kopf): wer in UL K − 1 sondiert, hört die SREF von DL K nicht – Klasse KS, kein Wort */
    if (vor && vor->sond_gueltig && vor->sond_nutzer < NGM_NUTZER_MAX && bs->n[vor->sond_nutzer].belegt) {
        const unsigned u = vor->sond_nutzer;
        if ((pz.klasse[u] == NGM_KT || pz.klasse[u] == NGM_KTU) && pz.kt_zahl) pz.kt_zahl--;
        pz.klasse[u] = NGM_KS;
        pz.ks_da = 1;
    }

    /* Rundsendung: Bündelung und Stufe für den schwächsten angemeldeten Nutzer */
    pz.rund_klasse = NGM_K0;
    pz.rund_al = 1u;
    pz.rund_stufe = NGM_STUFEN - 1u;
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
        const ngm_nutzer *n = &bs->n[u];
        if (!n->belegt) continue;
        pz.nutzerzahl++;
        if (pz.klasse[u] == NGM_KU) pz.rund_klasse = NGM_KU;
        unsigned a = al_noetig(bs, n, pz.klasse[u]), s = stufe_dl(bs, n);
        if (a > pz.rund_al) pz.rund_al = a;
        if (s < pz.rund_stufe) pz.rund_stufe = s;
    }
    if (pz.ton) pz.rund_klasse = rund_klasse_c2(&pz);
    if (pz.ks_da) pz.rund_klasse = NGM_KS;                  /* C4b: die Rundsendung wartet (Kopf) */
    if (!pz.nutzerzahl) {
        pz.rund_al = 3u;
        pz.rund_stufe = 0u;
    }

    /* 1 – 6 Auswahl (Wiederholungen zuerst), Verteilung, Zuteilungen ohne Schlitz neu wählen */
    auswahl(&pz);
    verteilen(&pz);
    for (unsigned runde = 0; runde < NEU_RUNDEN; runde++) {
        unsigned leer = 0, j = 0;
        for (unsigned g = 0; g < pz.nz; g++) leer += pz.z[g].zahl ? 0u : 1u;
        if (!leer) break;
        pz.se_frei = 7u;
        for (unsigned g = 0; g < pz.nz; g++) {
            zuteilung z = pz.z[g];
            if (!z.zahl) {                                  /* zurücknehmen, in diesem Lauf nicht wieder wählen */
                bs->st.zuteilung_ohne_schlitz++;
                if (z.art == Z_ANMELD) pz.aus_anmeld = 1;
                else if (z.art == Z_RUND) pz.aus_rund = 1;
                else {
                    pz.aus[z.nutzer][z.richtung] = 1;
                    if (z.richtung == NGM_DL) pz.hat_dl[z.nutzer] = 0;
                    else pz.hat_ul[z.nutzer] = 0;
                }
                if (z.richtung == NGM_DL) pz.n_dl--;
                else pz.n_ul--;
                pz.plaetze_frei += z.plaetze;               /* C2: vorgemerkte Pufferplätze wieder frei */
                continue;
            }
            pz.se_frei &= ~ngm_kand_se_maske(z.kand);
            z.zahl = 0;
            z.maske = 0;
            pz.z[j++] = z;
        }
        pz.nz = j;
        if (pz.gw_kand >= 0) pz.se_frei &= ~ngm_kand_se_maske((unsigned)pz.gw_kand);   /* C4b: Format G behält seine SE */
        for (unsigned k = 0; k < NGM_SCHLITZE; k++) pz.dl_bel[k] = pz.ul_bel[k] = KEIN;
        auswahl(&pz);
        verteilen(&pz);
    }
    /* Reihum-Zeiger: auf den ersten Eintrag, der nur an knappen SE/Schlitzen scheiterte (er kommt im nächsten Unterrahmen
     * zuerst dran – sonst verhungerte ein Nutzer mit AL3, z. B. jeder neue Nutzer ohne Kanalgüte, sobald andere vor
     * ihm ein SE belegen), sonst hinter den letzten bedienten Eintrag (in Zeigerfolge) */
    {
        int weitester = -1, blockiert = pz.blockiert;
        unsigned e_w = 0;
        for (unsigned g = 0; g < pz.nz; g++) {
            const zuteilung *z = &pz.z[g];
            if (!z->reihum || !z->zahl) continue;
            if ((int)z->rr_e == blockiert) blockiert = -1;
            int d = (int)((z->rr_e + RR_EINTRAEGE - bs->rr % RR_EINTRAEGE) % RR_EINTRAEGE);
            if (d > weitester) {
                weitester = d;
                e_w = z->rr_e;
            }
        }
        if (blockiert >= 0) bs->rr = (unsigned)blockiert;
        else if (weitester >= 0) bs->rr = (e_w + 1u) % RR_EINTRAEGE;
    }
    ausfuellen(&pz, pl);
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++)
        if (bs->n[u].belegt) ngm_se_runde_ende(&bs->n[u].se);
}
