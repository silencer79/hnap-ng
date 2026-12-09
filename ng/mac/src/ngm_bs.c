/* ngm_bs.c - MAC der Basisstation, Meilensteine C1, C2 und C3 (Plan ng/fpga/einbau_plan_c.md §4 ngm_bs.c; PE §3 f;
 *            C2-Naht ng/fpga/c2_naht.md §9, §10; C3-Naht ng/fpga/c3_naht.md §12, §13)
 *
 * Anmeldung in C1/C2 über den alten RA-Burst (Plan §4): Anmeldekennung = {rachuserid, rach_try_cnt} aus Paket Typ 6
 * (beim UE seit C1.14 16 Zufallsbit je Burst, Kopf ngm_ue.c),
 * rach_timing wird der Zeitvorhalt (9 bit in 1/8, PE:117). Neuer Nutzer: freier Index 0 … 63, EK fortlaufend aus
 * 0x0001 … 0xFFEF (Festlegung: fortlaufend statt zufällig, damit eine eben frei gewordene EK lange nicht wiederkommt),
 * Anmeldeantwort (Steuerelement 8 Byte) in die Schlange; der Planer sendet sie mit EK 0xFFFE und AL3 in einem DL-Schlitz
 * der Stufe 0 (zwei Antworten je Block). Festlegung: keine Doppel-Anmeldung wie H/mac/mac_bs.c:115-122 – die 16-bit-
 * Kennung {rachuserid, rach_try_cnt} trennt zwei UE nicht sicher (16 bit Zufall), ein Zusammenlegen gäbe zwei Geräten dieselbe
 * EK. Jedes erkannte RA bekommt einen neuen Nutzer; einer, dessen Antwort verloren ging, wird nie gehört und verfällt
 * nach NGM_INAKTIV_SF. rach_timing außerhalb 0 … NGM_TA_MAX wird verworfen (ngm_typen.h).
 * Anlaufsperre (Festlegung, gefunden in mac_sim, Szenario bs_neustart): nach dem ersten Tick nimmt die BS cfg.anlauf_sf
 * (Vorgabe NGM_BS_ANLAUF_SF = 120) Unterrahmen lang keine Anmeldung an. Sonst vergibt eine neu gestartete BS die EK
 * ab 0x0001 neu, während Endgeräte der vorigen Instanz ihre alte EK noch NGM_UE_VERLOREN_SF = 100 Unterrahmen halten –
 * zwei Geräte mit derselben EK. Die neue BS sendet in der Sperre kein Wort an eine EK, die alten UE verlieren sie also.
 * Inaktivität: kein UL-Paket mit richtiger Prüfsumme seit NGM_INAKTIV_SF Unterrahmen → Nutzer entfernt (Schlange
 * verworfen); cfg.inaktiv_sf ≠ 0 verkürzt die Frist (C1.15, nur für den Prüfstand ng/tb/c1). Meldet sich ein UE nach
 * einem Neustart seiner Software neu an, bekommt es einen neuen Nutzer; der alte Eintrag fällt nach dieser Frist. Die Abfrage reihum (ngm_plan.c) gibt jedem Nutzer spätestens alle max(1, N/2) Unterrahmen einen UL-Schlitz.
 * Abmeldung des UE (Steuerelement im UL) → Nutzer beim nächsten Tick entfernt.
 * UL-Paket (0xA7 Typ 4): Zuordnung über den eigenen Plan des Unterrahmens (Schlitz → Nutzer); W5.kennung ist nur
 * Gegenprobe. Schleifen (PE:149, Plan §4 ngm_plan.c): richtige Prüfsumme Δ_UL +0,01 und Δ_SW +0,01; falsche Prüfsumme
 * mit Signal Δ_UL −0,99 (und Δ_SW +0,01: das UE hat sein Wort gelesen); ohne Signal (SNR aus W4 unter −6 dB,
 * Festlegung; Rauschen allein liefert dort −30 dB, fpga_ng/sw/pl_common.c:263-269) Δ_SW −0,99 = Steuerwort verfehlt.
 * Δ begrenzt auf −10 … +3 dB, Start −1 dB (PE:149). UL-SNR: Mittel mit Gewicht 1/4 über die Pakete.
 * Steuerelemente im UL: Pufferstand, Kanalgüte (setzt das DL-SNR; beim ersten Mal wird die Konfiguration dreimal
 * gesendet), Abmeldung. Der Pufferstand gilt nach dem Bau der Blöcke von UL sfz; was die BS danach schon zugeteilt hat
 * (Pläne > sfz, mit derselben Rechnung wie ngm_plan.c: Nutzlast − 3 je Schlitz), zieht sie ab (Festlegung, C1.14: sonst
 * teilte sie dieselben Bytes zweimal zu und das UE füllte die zweiten Schlitze leer). Rahmen: an den TAP; die Quelladresse ordnet die Ethernet-Adresse dem Nutzer zu (wie
 * H/mac/mac_bs.c:285-301, hier mit Umzug zu einem neuen Nutzer, wenn das UE sich neu angemeldet hat).
 * TAP-Rahmen zum Netz: Ziel bekannt → Schlange des Nutzers, sonst Rundsendung (wie H/mac/mac_bs.c:668-677).
 *
 * C2 (cfg.harq_en, cfg.ton_en; beide 0 = alles oben, Zeile für Zeile wie C1). Regeln H1 … H17 der C2-Naht §10; hier
 * steht, was die BS daraus macht und was ich festgelegt habe, wo die Naht offen ist:
 *   C2 Teil 2 (Abgleich mit den Messungen C2.1/C2.2, 2026-11-28):
 *     Pegelprobe (H17, ng/sim/ergebnis/ton_c2.txt Teil M): ein erkannter Quittungston (Töne 0 … 7) des Nutzers u gilt
 *     nur mit Pegelbyte ≥ 2·(SNR_UL(u) + 10·lg(44/n_max) − NGM_PEGEL_RAND_DB); SNR_UL = n->snr_ul (Mittel über die
 *     richtigen UL-Pakete), n_max = 1 bei Art B/F, bei Art E Zahl der Quittungsressourcen des Nutzers in diesem
 *     Tonsymbol + 1 (ton_q; die Ressourcen zählt dl_quittungen). Ein verworfener Ton zählt wie "kein Ton" – auch nicht
 *     als Nachweis; die Probe schlägt nur zur sicheren Seite fehl (Wiederholung statt Verlust). FESTLEGUNGEN, wo H17
 *     nichts sagt: ohne UL-Messwert (snr_ul_ok = 0, vor dem ersten richtigen UL-Paket) gilt jeder erkannte Ton; der
 *     Block mit dem Element Konfiguration (Quittung nach beiden Arten) wird mit n_max = 2 geprüft (die schwächere der
 *     beiden Proben); die Probe gilt auch für den Ton 2q* + 1 als Anforderung, nicht für den eigenen SR-Ton.
 *     Vergabe der SR-Töne (H17): in der Reihenfolge der Tafel NGM_SR_FREI (ngm_tafeln.c), nicht mehr aufsteigend; seit
 *     dem C3-Nachtrag die Folge der Tontafel cfg.tontafel (Kopf, Abschnitt C3-Nachtrag).
 *     RV-Folge (H4, H12): nach einem Neuanfang des Pufferplatzes ist pos = 0 (das Wort trägt RV-Index 0); n_s zählt für
 *     den Abbruch weiter (bis C2.7 wurde stattdessen n_s auf 0 gesetzt – der Abbruchzähler lief damit neu an).
 *   Schalter: harq_en allein = Wiederholung nur im UL; ton_en allein = nur Anforderungstöne. FESTLEGUNG: ohne harq_en
 *     bekommt jeder Nutzer die Quittungsart "aus" (kein Quittungston, nie Klasse KT, SR nur in T1) – ohne Wiederholung
 *     nützt die Quittung nichts, und so kennt die BS die Klasse weiter sicher.
 *   Anmeldung: SR-Ton = erster freier aus NGM_SR_FREI (ngm_tafeln.c; 0, wenn alle vergeben sind – seit C3.11 sind es
 *     18 statt 22, Luftprobe 3 Befund 1 – oder cfg.sr_aus; mit cfg.tontafel = 4 aus NGM_SR_FREI_K4, 22 Töne),
 *     Quittungsart am Anfang F (FESTLEGUNG: ohne gemeldete Kanalgüte braucht der Nutzer AL3, das liest er nur in
 *     Klasse K0 – F sendet in T2 nie), mit cfg.quittungsart_fest die feste Art. Beide stehen in der Anmeldeantwort.
 *   Quittungsart (H10, Regel h): je Tick; F, wenn DL-SNR + Δ_SW unter NGM_QART_F_DB; sonst B, wenn das UL-SNR unter
 *     NGM_QART_B_DB; sonst E; je Schwelle NGM_QART_HYST_DB Hysterese; frühestens NGM_QART_SPERRE_SF = 32 Unterrahmen
 *     nach dem vorigen Wechsel (FESTLEGUNG gegen Flattern; der erste Wechsel nach der Anmeldung sofort). Wechsel:
 *     Zustand 1 Element Konfiguration in der Schlange (der Planer gibt dem Nutzer keinen neuen DL-Block mehr und
 *     sendet das Element, sobald kein DL-Block mehr offen ist, in einem Ein-Schlitz-Wort in D0/D1) → 2 gesendet (die
 *     Quittung dieses Blocks wird nach beiden Arten gewertet: Ton 2q oder 2q + 1 in T1 oder T2 seines Unterrahmens) →
 *     3 quittiert → ab Ziel-Unterrahmen (Unterrahmen des Blocks + 2) gilt die neue Art. Bricht der Block ab, geht das
 *     Element zurück in die Schlange (Zustand 1). Solange der Wechsel läuft, rechnet der Planer mit beiden Arten.
 *     FESTLEGUNG über die Naht hinaus (Auffrischen): bleiben NGM_QART_STUMM = 16 DL-Gruppen eines Nutzers in Folge
 *     ganz ohne Ton, sendet die BS das Element Konfiguration mit der geltenden Art noch einmal (derselbe Ablauf, Ziel =
 *     geltende Art). Grund: wird der Block mit dem Element durch einen Fehlalarm fälschlich quittiert (H8), quittiert
 *     das UE dauerhaft nach der alten Art, die BS sucht nach der neuen – ohne Auffrischen käme im DL nichts mehr an.
 *   Tonpakete (ngm_bs_ton): die letzten vier UL-Unterrahmen werden gehalten. Ein Paket mit rausch = 0 oder verloren ≠ 0
 *     zählt für die Quittung als "ohne Nachweis" und für die Anforderung nicht.
 *   DL-Quittung (H6) je Tick vor dem Planen: T2 von UL J für D0 … D2 von DL J beim Tick J + 2, für D3 von DL J − 1
 *     ebenso; T1 von UL J (Art F) beim Tick J + 1. Fehlt das Paket, bleibt der Block einen Tick länger offen. Gewertet
 *     wird je Gruppe = Blöcke eines Nutzers aus derselben Sendung mit demselben Tonsymbol (FESTLEGUNG: D3 bildet damit
 *     eine eigene Gruppe; hatte die Gruppe D0 … D2 desselben Worts einen Ton, gilt das als Nachweis auch für D3):
 *       Art E: Block richtig ⇔ Ton 2q; ohne jeden Ton in der Gruppe gibt es keinen Nachweis (H4: dieselbe RV noch einmal).
 *       Art B/F: alle richtig ⇔ Ton 2q* oder 2q* + 1 (q* = kleinster Schlitz der Gruppe); kein Ton = kein Nachweis, die
 *              ganze Gruppe wird wiederholt (das UE verwirft die Doppel, H7), Δ_DL einmal je Gruppe.
 *     Äußere Schleife (H14): je Block höchstens eine Wertung (die erste): richtig +NGM_DELTA_OK_DB, falsch
 *     −NGM_DELTA_FALSCH_DB. Für Nutzer ohne gehaltene Blöcke bleibt der Weg von C1.
 *     ABWEICHUNG von H14 ("ein Wort mit zwei oder mehr Schlitzen ganz ohne Ton zählt als verfehltes Wort: Δ_SW −0,99,
 *     Δ_DL unverändert"; mit Ton Δ_SW +0,01): hier zählt auch dann jeder Block als falsch (Δ_DL), und die DL-Töne
 *     wirken gar nicht auf Δ_SW (Zähler dl_worte_verfehlt bleibt als Beobachtung). Grund (durchgerechnet, nicht
 *     gemessen): die Fehlerkurven sind steil (10 % → 1 % in rund 0,4 dB, LT). Hebt die Schleife die Stufe eine zu hoch,
 *     fallen alle Blöcke des Worts zusammen – es bleibt ganz ohne Ton, obwohl das UE das Wort gelesen hat. Nach der
 *     Regel der Naht sänke dann Δ_SW statt Δ_DL, die Stufe bliebe zu hoch, und jede spätere richtige Wiederholung höbe
 *     Δ_DL sogar noch an: die Schleife käme nie zurück. Ein wirklich verfehltes Wort (Ziel 1 %) kostet so einmal
 *     n · 0,9 dB in Δ_DL; Δ_SW regelt wie in C1 allein über den UL (Signal oder kein Signal ist dort eindeutig).
 *     FESTLEGUNG: drei quittierte Blöcke in Folge gelten wie ein UL-Paket als Lebenszeichen (zuletzt_gehoert) – ein
 *     Nutzer in Klasse KT mit dauernden Wiederholungen bekäme sonst kein UL-Wort und fiele nach NGM_INAKTIV_SF heraus.
 *   UL (H3, H12, H14): jedes Paket gehört zum Prozess seines Planeintrags. Richtig → zugestellt, Platz frei. Falsch mit
 *     Signal → Sendung mit Nachweis. Ohne Signal, verloren (W5) oder kein Paket bis zum Tick K + 2 → ohne Nachweis und
 *     Neuanfang des Platzes (RX_DESC.neu = 1 bei der nächsten Sendung); mit NGM_NEUANFANG_RV0 ist pos dann wieder 0, das
 *     Wort trägt RV-Index 0 (H12, H16; Begründung in ngm_tafeln.c). Äußere Schleife wie im DL, nur aus der Prüfsumme; ohne Signal
 *     Δ_SW −0,99 wie C1. Der Pufferstand aus einem Block, der erst als Wiederholung ankommt, gilt für den Unterrahmen
 *     der ersten Sendung mit Signal (da hatte das UE ihn gebaut); abgezogen werden nur Schlitze mit neuen Blöcken.
 *   Abbruch (H5): vier Sendungen mit Nachweis oder mehr als NGM_HARQ_FRIST_SF Unterrahmen seit der Erstsendung (geprüft
 *     je Tick für fällige Blöcke). DL: Steuerelemente des Blocks zurück in die Schlange, Spur NGM_TAG_BLK_ABGEBROCHEN.
 *   Anforderung (H13): SR-Ton eines Nutzers in jedem gültigen T1-Paket, im T2-Paket nur, wenn dort ein Block des Nutzers
 *     auf seine Quittung wartet (bei B/F auch Ton 2q* + 1) → sr_offen, der Planer teilt im nächsten Plan zu.
 *   Plan ohne COMMIT (ngm_bs_plan_verworfen): die Blöcke dieses Plans gelten als nicht gesendet (fällig, ohne Nachweis).
 *   Umordnung im UL (H11): ngm_empf_zeit je Tick mit jetzt = K − 1 (Kopf ngm_pdu.c).
 *   Zeitlage (C2.13, FESTLEGUNG, gefunden in ng/tb/mac_sim, Szenario c2_tief_dl): mit harq_en gibt die BS keinen neuen
 *     Stellbefehl, solange das Element Nachführung des vorigen noch in der Schlange des Nutzers steht (wartend oder in
 *     einem gehaltenen Block), und verwirft so lange ihre Messungen (ngm_regel_warten: sie gelten dem alten
 *     Zeitvorhalt). Der Befehl ist relativ (±8/8) und bleibt seit C2 in der Schlange, bis sein Block quittiert ist. Kommt im DL länger nichts an, sah die Regelung weiter dieselbe Ablage und legte nach jeder Sperre
 *     einen weiteren Befehl dazu (im Szenario 8 Stück in 800 Unterrahmen); nach der Erholung des DL kamen alle an, der
 *     Zeitvorhalt sprang um mehrere Abtastwerte aus dem Fenster, und fünf UL-Blöcke fielen bis zum Abbruch.
 *
 * C3 (Arbeitspaket C3.11; C3-Naht §13 N1, N8 – N10, N14). Alles hängt an cfg.ra_neu bzw. cfg.kode_t3 (Vorgabe 0 = die
 * Anmeldung über ngm_bs_ra und der Kode T2 von oben, Zeile für Zeile wie C2):
 *   N1 Systemblock: in jedem Plan mit K mod 8 = 0 steht plan.sb – rahmen = (K >> 3) & 0xFF, zelle/bs_tx/ra_ziel/b_kode
 *     aus cfg, ra_offen = 0 in der Anlaufsperre und wenn kein Nutzerplatz frei ist, sonst 1. FESTLEGUNG: die Anlaufsperre
 *     gilt für den Systemblock des Rahmens K und für die Anfrage desselben Rahmens gleich (in_anlauf mit K bzw. mit
 *     ngm_ra_paket.sfz = Rahmen des RA-Fensters · 8) – was der Systemblock zusagt, nimmt ngm_bs_anfrage an.
 *   N8 Anfrage (ngm_bs_anfrage, Paket Typ 12): angenommen nur mit crc_ok = 1 und verloren = 0, außerhalb der
 *     Anlaufsperre, mit Zeitvorhalt ta8 = ngm_ta9(rach_timing, tau8) in 0 … 8·NGM_TA_MAX (ngm_regel.c). FESTLEGUNG: die
 *     Kennung 0 wird wie ein Zeitvorhalt außerhalb des Bereichs abgewiesen (die Naht vergibt sie nie, §0 Nr. 20). Neuer
 *     Nutzer wie oben (freier Index, EK fortlaufend, SR-Ton, Quittungsart), Zeitlageregelung ab ta8.
 *   N9 wiederholte Kennung: trägt die Anfrage die 24-bit-Kennung eines Nutzers, der noch kein richtiges UL-Paket
 *     geliefert hat, bleibt es derselbe Nutzer mit derselben EK; die Antwort geht mit dem neuen ta8 noch einmal in die
 *     Schlange (Zähler ra_doppelt). FESTLEGUNGEN: steht seine Antwort noch ungesendet in der Schlange, wird nur ihr ta8
 *     ersetzt; die Frist N10 beginnt mit der neuen Antwort neu; die Anfrage gilt als Lebenszeichen (zuletzt_gehoert).
 *     Das ersetzt für ra_neu "jedes erkannte RA bekommt einen neuen Nutzer" von oben.
 *   N10 Frist: ngm_plan.c meldet über ngm_bs_antwort_gesendet den Ziel-Unterrahmen K_a des Plans, der die Antwort trug.
 *     Hat der Nutzer bis zum Tick für K_a + NGM_ANMELD_FRIST_SF + 2 kein richtiges UL-Paket geliefert, wird er entfernt
 *     (Zähler anmeld_frist). Die + 2: beim Tick für Z sind die Pakete der UL-Unterrahmen bis Z − 2 da (Kopf ngm_plan.c)
 *     – geprüft sind damit genau die 32 Unterrahmen K_a + 1 … K_a + 32. Damit ein echter Nutzer die Frist hält, gibt der
 *     Planer ihm die erste Abfrage dringend (Kopf ngm_plan.c, "Erste Abfrage").
 *   N14: die Quittungsart F gilt unter der Schwelle KT/AL1 des gewählten Kodes (T3: +3,1 dB aus AL_SCHWELLE_T3 statt
 *     NGM_QART_F_DB = +3,4 dB) – FESTLEGUNG, die Naht nennt nur die Schwellen der Kandidatenwahl.
 *
 * C3.11, Befunde der Luftprobe 3 (ng/funk/c2_2026-11-29/ergebnis.txt):
 *   Befund 6 – UL-Schlitz ohne Signal (cfg.ul_leer_max = N > 0; 0 = wie C2). Gemessen: an der Wortschwelle (SREF 2,6 dB)
 *     verfehlte das UE 432 von 981 UL-Zuteilungsworten, 57 von 1 420 UL-Blöcken wurden abgebrochen. Was dahinter steht
 *     (gelesen, Mitschrift h_t46_bs.txt Zeile 1: "UL-Blöcke neu +2 Wdh +12 … abgebrochen +2", "ohne Signal +13"): eine
 *     Sendung ohne Signal zählte schon in C2 weder n_s noch pos weiter (H4, H16) – abgebrochen hat die Frist H5 von 12
 *     Unterrahmen seit der Erstsendung, in die bei Wiederholung alle zwei Unterrahmen sieben solche Versuche passen.
 *     "Ohne Signal" erkennt die MAC selbst: falsche Prüfsumme und SNR der Referenz aus W4 unter NGM_SIGNAL_MIN_DB (die
 *     Andockschicht reicht dafür ngm_rx_paket.snr_db durch und gibt nur den Zähler ul_ohne_signal aus) – ein neues Feld
 *     im Paket braucht es nicht. REGEL mit ul_leer_max: (1) wie bisher kein n_s, kein pos, Neuanfang des Platzes (H12:
 *     das PL hat Rauschen in den Puffer kombiniert, das bleibt zwingend); (2) die Zeit von dieser Sendung bis zum
 *     nächsten möglichen Plan zählt nicht auf die Frist H5 (ngm_harq.leer_sf, abgezogen in fristen) – die Frist läuft
 *     nur noch über Unterrahmen, in denen die BS auf ein Paket mit Signal wartet oder der Planer den Block liegen lässt;
 *     (3) je Block höchstens N Sendungen ohne Signal (ngm_harq.n_leer), danach Abbruch (Zähler ul_leer_abbruch) – die
 *     eigene, großzügige Grenze; Empfehlung 16 (32 Unterrahmen bei Wiederholung alle zwei; das UE gibt seine Anmeldung
 *     erst nach 100 Unterrahmen ohne eigenes Wort auf); (4) FESTLEGUNG zur Umordnung H11: solange ein UL-Block mit
 *     n_leer > 0 offen ist, dessen Erstsendung nicht nach der Ankunft des ältesten abgelegten Segments liegt, gibt die
 *     BS die Lücke davor nicht verloren (ul_luecke_offen) – sonst käme ein Block, den das UE gebaut, die BS aber erst
 *     nach der Frist der Umordnung gehört hat (UE-Sendung ohne COMMIT, Schwund im UL), als Doppel an und ginge
 *     verloren. Die Ablage von 64 Segmenten bleibt die Grenze (voll → das Älteste wird freigegeben).
 *     Nicht geändert: "kein Paket bis zum Tick" und W5.verloren (Verluste des PL, nicht "ohne Signal").
 *   Befunde 3 und 4 (cfg.wdh_gemischt, cfg.abfrage_frei): Regeln im Kopf von ngm_plan.c.
 *
 * C3-Nachtrag (C3.14n, 2026-11-29; C3-Naht "Entschieden am 2026-11-29 08:20", A2/W2): cfg.tontafel (0 = Tafel 3, Vorgabe;
 * 4 = Tafel 4 ab Stufe 2) wählt die Vergabefolge der SR-Töne in sr_ton_vergeben (ngm_tafel_sr_folge: NGM_SR_FREI mit 18
 * bzw. NGM_SR_FREI_K4 mit 22 Tönen). Mit tontafel = 0 ist die Vergabe Zeile für Zeile die bisherige. Sonst hängt hier nichts
 * an der Trägerlage: die Pegelprobe H17 (ton_q) liest das Pegelbyte je Tonnummer und rechnet mit NGM_TON_ZAHL = 44 Tönen,
 * die Quittungstöne sind in beiden Tafeln die Töne 0 … 7 (Ressource q auf 2q, 2q + 1).
 *
 * C4b, Sondierung und Gruppenbefehl (C4-Naht §2.2 – §2.4, §10 RS1 – RS5, RG1 – RG5; Arbeitspaket C4b/B3). Alles hängt an
 * cfg.sond_periode (gültig nur 1, 2, 4 … 64, sonst aus) bzw. cfg.gruppen (wirkt nur mit cfg.fein); beide 0 = alles oben
 * Zeile für Zeile:
 *   RS1/RG1/B19 Konfigurations-Element: jeder Nutzer bekommt nach seinem ersten richtigen UL-Paket ein Element mit der
 *     geltenden Quittungsart und dem geltenden SR-Ton, Periode P und Versatz V = u (nur u < P), Gruppe u div 4, Platz u mod 4
 *     und g_gilt (nur u < 56 und Format G an); JEDES Element trägt diese Felder (auch der Wechsel H10 und das Element des
 *     Stands C1 ohne Töne). FESTLEGUNGEN: das eigene Element wird nur eingereiht, solange kein Wechsel der Quittungsart läuft
 *     (das Element des Wechsels trägt die Felder ohnehin); es läuft ohne die Sperre H10 (die Art ist nicht zweideutig), mit
 *     gehaltenen Blöcken bis zur Quittung, sonst dreimal gesendet wie in C1. "Plan bekannt" (ngm_bs_konfig_da) = eingereiht
 *     und nicht mehr in der Schlange (quittiert bzw. dreimal gesendet).
 *   RS3 Plan: im Plan für K erwartet die BS die Sondierung des Nutzers u = K mod P (K_BS = K mod 2048, P teilt 2048), wenn er
 *     belegt ist und seinen Plan kennt (plan.sond_*; Zähler sond_erwartet). Klasse KS in K + 1: ngm_plan.c.
 *   RS4 Auswertung (ngm_bs_sondierung): passender Planeintrag, verloren = 0 und SNR ≥ NGM_SIGNAL_MIN_DB = "gehört":
 *     zuletzt_gehoert, Zeitlage (RZ1, Filter wie die UL-Pakete), mit fein UL-SNR (RP1), Merker gw_frisch (RG3); sonst
 *     "stumm". Die Ablage der Sondierung geht nicht in RF1; snr_ul (Stufenwahl, Quittungsart) bleibt den Datenpaketen.
 *   RG Format G (ngm_plan.c, Kopf dort "C4b"): für "ruhende" Mitglieder (ngm_bs_ruhend) stellt c4_nutzer weder Zeitlage noch
 *     Leistung über das Nachführungs-Element (RZ2: ohne DL-Block und UL-Wort Format G), nur die Frequenz (RF2) bleibt dort.
 *     Ein Leistungsschritt im Wort G setzt wie Feld F hg_neu zum Stellzeitpunkt (RM4).
 */
#include "ngm_bs.h"
#include "ngm_dci.h"
#include "ngm_harq.h"
#include "ngm_pdu.h"
#include "ngm_plan.h"
#include "ngm_regel.h"
#include "ngm_se.h"
#include "ngm_tafeln.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#define NGM_SIGNAL_MIN_DB  (-6.0)
#define NGM_DELTA_MIN      (-10.0)
#define NGM_DELTA_MAX      3.0
#define NGM_DELTA_START    (-1.0)
#define NGM_KG_SATT_DB     40.0   /* gemeldete Kanalgüte am oberen Rand (Kode 63 = 39,25 dB und mehr): so rechnet die BS */
#define NGM_QART_SPERRE_SF 32     /* Unterrahmen zwischen zwei Wechseln der Quittungsart (Kopf) */
#define NGM_LEBEN_FOLGE    3u     /* so viele quittierte DL-Blöcke in Folge gelten als Lebenszeichen (Kopf) */
#define NGM_QART_STUMM     16u    /* so viele DL-Gruppen in Folge ganz ohne Ton: Quittungsart auffrischen (Kopf) */

static void sperren(ngm_bs *bs)
{
    if (bs->cfg.sperren) bs->cfg.sperren(bs->cfg.sperre_arg);
}

static void freigeben(ngm_bs *bs)
{
    if (bs->cfg.freigeben) bs->cfg.freigeben(bs->cfg.sperre_arg);
}

/* C4 (RD1): obere Grenze aus cfg.delta_max, 0 = NGM_DELTA_MAX wie bisher */
static double begrenzen_d(const ngm_bs *bs, double d)
{
    const double hi = bs->cfg.delta_max ? (double)bs->cfg.delta_max : NGM_DELTA_MAX;
    return d < NGM_DELTA_MIN ? NGM_DELTA_MIN : (d > hi ? hi : d);
}
#define begrenzen(d) begrenzen_d(bs, (d))

/* Schritte der äußeren Schleife für DL und UL (H14). Ohne cfg.schleife_teiler und cfg.erstfehler_ziel genau die Tafelwerte
 * NGM_DELTA_OK_DB / NGM_DELTA_FALSCH_DB; sonst S · Ziel bzw. S · (1 − Ziel) mit S = 1 dB / 2^Teiler (ngm_phy.h, Luftprobe 3) */
static double schritt_ok(const ngm_bs *bs)
{
    if (!bs->cfg.schleife_teiler && !bs->cfg.erstfehler_ziel) return NGM_DELTA_OK_DB;
    const double z = bs->cfg.erstfehler_ziel ? 0.01 * (double)bs->cfg.erstfehler_ziel : 0.10;
    return z / (double)(1u << (bs->cfg.schleife_teiler > 6u ? 6u : bs->cfg.schleife_teiler));
}

static double schritt_falsch(const ngm_bs *bs)
{
    if (!bs->cfg.schleife_teiler && !bs->cfg.erstfehler_ziel) return NGM_DELTA_FALSCH_DB;
    const double z = bs->cfg.erstfehler_ziel ? 0.01 * (double)bs->cfg.erstfehler_ziel : 0.10;
    return (1.0 - z) / (double)(1u << (bs->cfg.schleife_teiler > 6u ? 6u : bs->cfg.schleife_teiler));
}

void ngm_bs_cfg_vorgabe(ngm_bs_cfg *c)
{
    memset(c, 0, sizeof *c);
    c->anlauf_sf = NGM_BS_ANLAUF_SF;
    c->zelle = 1;                                           /* C3: Zellkennung im Systemblock, nie 0 (C3-Naht §12) */
}

ngm_bs *ngm_bs_neu(const ngm_bs_cfg *c)
{
    ngm_bs *bs = calloc(1, sizeof *bs);
    if (!bs) return NULL;
    if (c) bs->cfg = *c;
    else ngm_bs_cfg_vorgabe(&bs->cfg);
    if (bs->cfg.ra_neu && bs->cfg.zelle == 0u) {            /* C3-Naht §12: die Zellkennung 0 gibt es nicht */
        free(bs);
        return NULL;
    }
    ngm_sender_init(&bs->rund);
    ngm_harq_plaetze_init(&bs->plaetze);
    bs->ek_naechste = NGM_EK_MIN;
    return bs;
}

int ngm_bs_dl_haelt(const ngm_bs *bs, const ngm_nutzer *n)
{
    return bs->cfg.harq_en && bs->cfg.ton_en && n->quittungsart != NGM_QART_AUS;
}

/* ------------------------------------------------------------------------------------------------ C4b (Kopf) */
unsigned ngm_bs_sond_periode(const ngm_bs *bs)
{
    unsigned p = bs->cfg.sond_periode;
    return ngm_sond_faellig(0u, p, 0u) ? p : 0u;            /* 1, 2, 4 … 64; sonst aus (Naht §2.4) */
}

int ngm_bs_gruppen(const ngm_bs *bs)
{
    return bs->cfg.gruppen && bs->cfg.fein;
}

int ngm_bs_konfig_da(const ngm_nutzer *n)
{
    return n->konfig_c4 && !ngm_se_wartet(&n->se, NGM_SE_KONFIG);
}

int ngm_bs_ruhend(const ngm_nutzer *n)
{
    return ngm_sender_bedarf(&n->dl) == 0u && n->se.zahl == 0u && n->puffer == 0u && ngm_harq_offen(&n->harq_dl) == 0u &&
           ngm_harq_offen(&n->harq_ul) == 0u;
}

/* Felder des Konfigurations-Elements für den Nutzer idx (RS1, RG1, B19); markiert das Element als "mit Plan" */
static void konfig_c4(ngm_bs *bs, unsigned idx, ngm_se_konfig *k)
{
    const unsigned p = ngm_bs_sond_periode(bs);
    if (!p && !ngm_bs_gruppen(bs)) return;
    if (p && idx < p) {
        k->sond_periode = p;
        k->sond_versatz = idx % p;
    }
    if (ngm_bs_gruppen(bs) && idx < NGM_GRUPPEN * NGM_GRUPPE_PLAETZE) {
        k->gruppe = idx / NGM_GRUPPE_PLAETZE;
        k->gruppe_platz = idx % NGM_GRUPPE_PLAETZE;
        k->g_gilt = 1;
    }
    bs->n[idx].konfig_c4 = 1;
}

/* B19: eigenes Element nach dem ersten richtigen UL-Paket (Kopf) */
static void konfig_c4_senden(ngm_bs *bs, unsigned idx)
{
    ngm_nutzer *n = &bs->n[idx];
    if ((!ngm_bs_sond_periode(bs) && !ngm_bs_gruppen(bs)) || !n->gehoert || n->konfig_c4 || n->qart_wechsel ||
        n->se.zahl >= NGM_SE_SCHLANGE)
        return;
    ngm_se_konfig k;
    uint8_t b[4];
    memset(&k, 0, sizeof k);
    k.quittungsart = n->quittungsart;
    k.sr_ton = n->sr_ton;
    konfig_c4(bs, idx, &k);
    ngm_se_konfig_packen(&k, b);
    if (ngm_se_ein(&n->se, NGM_SE_KONFIG, b, 4, ngm_bs_dl_haelt(bs, n) ? 1u : 3u)) bs->st.konfig_c4++;
    else n->konfig_c4 = 0;
}

/* C2: Ende eines gehaltenen DL-Blocks an die Spur (Prüfstand; im Gerät ist spur = NULL) */
static void spur_ende(ngm_bs *bs, uint32_t blk_id, int zugestellt)
{
    if (bs->cfg.spur)
        bs->cfg.spur(bs->cfg.spur_arg, blk_id, zugestellt ? NGM_TAG_BLK_ZUGESTELLT : NGM_TAG_BLK_ABGEBROCHEN, 0);
}

/* C2: alle gehaltenen Blöcke eines Nutzers aufgeben, Pufferplätze frei (Nutzer entfernt, BS endet). In C1 ist kein
 * Prozess offen und kein Platz an einen Prozess gebunden – dann geschieht nichts. */
static void nutzer_bloecke_ende(ngm_bs *bs, ngm_nutzer *n)
{
    for (unsigned p = 0; p < NGM_HARQ_N; p++) {
        ngm_harq *q = &n->harq_dl.p[p];
        if (q->zustand != NGM_HZ_FREI) {
            spur_ende(bs, q->blk_id, 0);
            q->zustand = NGM_HZ_FREI;
            bs->st.dl_abgebrochen++;
        }
        q = &n->harq_ul.p[p];
        if (q->platz_da) {
            ngm_harq_platz_frei(&bs->plaetze, q->platz);
            q->platz_da = 0;
        }
        if (q->zustand != NGM_HZ_FREI) {
            q->zustand = NGM_HZ_FREI;
            bs->st.ul_abgebrochen++;
        }
    }
}

void ngm_bs_frei(ngm_bs *bs)
{
    if (!bs) return;
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++)           /* wartende Rahmen gehen verloren (Spur: verworfen) */
        if (bs->n[i].belegt) {
            nutzer_bloecke_ende(bs, &bs->n[i]);
            ngm_sender_leeren(&bs->n[i].dl, bs->cfg.spur, bs->cfg.spur_arg);
        }
    ngm_sender_leeren(&bs->rund, bs->cfg.spur, bs->cfg.spur_arg);
    free(bs);
}

const ngm_plan *ngm_bs_plan_von(const ngm_bs *bs, uint32_t sfz)
{
    unsigned i = sfz & 3u;
    return (bs->hist_ok[i] && bs->hist[i].sfz == sfz) ? &bs->hist[i] : NULL;
}

/* ------------------------------------------------------------------------------------------------ Nutzer */
/* C2: Quittungsart eines neuen Nutzers (Kopf) */
static unsigned art_anfang(const ngm_bs *bs)
{
    if (!bs->cfg.ton_en) return 0u;                         /* C1: Feld ohne Bedeutung, 0 wie bisher */
    if (!bs->cfg.harq_en) return NGM_QART_AUS;
    if (bs->cfg.quittungsart_fest) return (bs->cfg.quittungsart_fest - 1u) & 3u;
    return NGM_QART_F;
}

/* C2: erster SR-Ton der Tafel, den kein anderer Nutzer hat; 0 = keiner. C3-Nachtrag: die Vergabefolge der Tontafel
 * cfg.tontafel (Tafel 3 = NGM_SR_FREI wie bisher, Tafel 4 = NGM_SR_FREI_K4; Kopf, ngm_tafeln.h) */
static unsigned sr_ton_vergeben(const ngm_bs *bs, unsigned idx)
{
    unsigned zahl = 0;
    if (!bs->cfg.ton_en || bs->cfg.sr_aus) return 0u;
    const uint8_t *folge = ngm_tafel_sr_folge(bs->cfg.tontafel, &zahl);   /* C3-Naht A2: Tafel 3 oder 4 */
    for (unsigned i = 0; i < zahl; i++) {
        int frei = 1;
        for (unsigned u = 0; u < NGM_NUTZER_MAX; u++)
            if (u != idx && bs->n[u].belegt && bs->n[u].sr_ton == folge[i]) {
                frei = 0;
                break;
            }
        if (frei) return folge[i];
    }
    return 0u;
}

/* kennung = Anmeldekennung (alte Anmeldung 16 bit, neue 24 bit); ta8 = Zeitvorhalt des UE in 1/8 Abtastwert */
static void nutzer_init(ngm_bs *bs, unsigned idx, uint16_t ek, uint32_t kennung, uint32_t sfz, int ta8)
{
    ngm_nutzer *n = &bs->n[idx];
    n->belegt = 1;
    n->gehoert = 0;
    n->abmelden = 0;
    n->konfig = 0;
    n->sr_ton = (uint8_t)sr_ton_vergeben(bs, idx);          /* C1 (ton_en = 0): 0 */
    n->quittungsart = (uint8_t)art_anfang(bs);              /* C1: 0 */
    n->ek = ek;
    n->anmeldekennung = (uint16_t)kennung;
    n->kennung24 = kennung & NGM_KENNUNG24_MAX;             /* C3 (N9) */
    n->antwort_sfz = sfz;                                   /* C3 (N10) */
    n->antwort_da = 0;
    n->angemeldet_sfz = sfz;
    n->zuletzt_gehoert = sfz;
    n->letzte_ul = sfz - 0x10000u;                          /* Abfrage sofort fällig */
    n->kg_sfz = sfz;
    n->snr_dl = n->snr_ul = 0.0;
    n->snr_dl_ok = n->snr_ul_ok = 0;
    n->d_dl = n->d_ul = n->d_sw = NGM_DELTA_START;
    n->puffer = 0;
    ngm_sender_init(&n->dl);
    ngm_empf_init(&n->ul);
    if (bs->cfg.harq_en) ngm_empf_umordnen(&n->ul, 1);      /* C2: Umordnung im UL (H11) */
    ngm_harq_init(&n->harq_dl);
    ngm_harq_init(&n->harq_ul);
    ngm_se_schlange_init(&n->se);
    ngm_regel_init(&n->zl, ta8);
    n->eth_n = 0;
    n->ul_ok = n->ul_falsch = n->ul_leer = n->dl_bloecke = n->worte_verfehlt = 0;
    n->qart_neu = n->quittungsart;
    n->qart_wechsel = 0;
    n->qart_prozess = 0;
    n->sr_offen = 0;
    n->q_folge = 0;
    n->q_stumm = 0;
    n->qart_ab_sfz = sfz;
    n->qart_sfz = sfz - (uint32_t)NGM_QART_SPERRE_SF;       /* der erste Wechsel darf sofort kommen */
    n->dl_quittiert = n->dl_wdh = n->dl_abgebrochen = n->ul_wdh = n->ul_abgebrochen = n->sr_erkannt = 0;
    n->qart_wechsel_n = 0;
    /* C4 (cfg.fein): Leistung, Frequenz, Kontext (RM2: Kontext des Index löschen) */
    ngm_pegel_init(&n->pg, (double)bs->cfg.ul_snr_soll, 0);
    memset(&n->fq, 0, sizeof n->fq);
    n->nachf_wartet = 0;
    n->mitteln = 0;
    n->kg_streu = 3;
    n->hg_offen = 0;
    n->hg_ab = sfz;
    n->ul_schlitz_da = 0;
    n->ul_schlitz_sfz = sfz;
    if (bs->cfg.fein) bs->ktx_clr_offen |= 1ULL << idx;
    n->konfig_c4 = 0;                                       /* C4b: Plan und Gruppe kommen mit dem nächsten Element */
    n->gw_frisch = 0;
}

static void nutzer_entfernen(ngm_bs *bs, unsigned idx)
{
    ngm_nutzer *n = &bs->n[idx];
    nutzer_bloecke_ende(bs, n);
    ngm_sender_leeren(&n->dl, bs->cfg.spur, bs->cfg.spur_arg);
    n->belegt = 0;
    n->eth_n = 0;
    if (bs->cfg.fein) bs->ktx_clr_offen |= 1ULL << idx;     /* C4 (RM2) */
}

static uint16_t ek_vergeben(ngm_bs *bs)
{
    for (unsigned v = 0; v <= (unsigned)(NGM_EK_MAX - NGM_EK_MIN); v++) {
        uint16_t ek = bs->ek_naechste;
        bs->ek_naechste = (ek >= NGM_EK_MAX) ? (uint16_t)NGM_EK_MIN : (uint16_t)(ek + 1u);
        int frei = 1;
        for (unsigned i = 0; i < NGM_NUTZER_MAX; i++)
            if (bs->n[i].belegt && bs->n[i].ek == ek) {
                frei = 0;
                break;
            }
        if (frei) return ek;
    }
    return 0;
}

static void eth_lernen(ngm_bs *bs, unsigned idx, const uint8_t *src)
{
    ngm_nutzer *n = &bs->n[idx];
    if (src[0] & 1u) return;                                /* Gruppenadresse */
    for (unsigned k = 0; k < n->eth_n; k++)
        if (memcmp(n->eth[k], src, 6) == 0) return;
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++) {         /* Umzug: bei anderen Nutzern austragen */
        ngm_nutzer *m = &bs->n[i];
        if (i == idx || !m->belegt) continue;
        for (unsigned k = 0; k < m->eth_n;) {
            if (memcmp(m->eth[k], src, 6) == 0) {
                for (unsigned j = k + 1u; j < m->eth_n; j++) memcpy(m->eth[j - 1u], m->eth[j], 6);
                m->eth_n--;
            } else {
                k++;
            }
        }
    }
    if (n->eth_n >= NGM_ETH_JE_NUTZER) {                    /* ältesten Eintrag ersetzen */
        for (unsigned j = 1; j < NGM_ETH_JE_NUTZER; j++) memcpy(n->eth[j - 1u], n->eth[j], 6);
        n->eth_n = NGM_ETH_JE_NUTZER - 1u;
    }
    memcpy(n->eth[n->eth_n++], src, 6);
}

static ngm_sender *ziel_sender(ngm_bs *bs, const uint8_t *ziel)
{
    if (!(ziel[0] & 1u))
        for (unsigned i = 0; i < NGM_NUTZER_MAX; i++) {
            ngm_nutzer *n = &bs->n[i];
            if (!n->belegt) continue;
            for (unsigned k = 0; k < n->eth_n; k++)
                if (memcmp(n->eth[k], ziel, 6) == 0) return &n->dl;
        }
    return &bs->rund;
}

/* ------------------------------------------------------------------------------------------------ Anmeldung */
/* C3: gilt für den Unterrahmen sfz die Anlaufsperre (Kopf)? Vor dem ersten Tick und cfg.anlauf_sf Unterrahmen danach. */
static int in_anlauf(const ngm_bs *bs, uint32_t sfz)
{
    return !bs->gestartet || (int32_t)(sfz - bs->start_sfz) < (int32_t)bs->cfg.anlauf_sf;
}

/* C3.20 (Stufe 3 des Abbaus, c3_naht.md §12): ngm_bs_ra (alter RA-Burst, Paket 0xA5 Typ 6) entfällt – den Burst gibt
 * das PL nicht mehr. Die Anmeldung läuft nur noch über ngm_bs_anfrage (cfg.ra_neu = 1). */

/* C3: Anmeldeantwort für den Nutzer idx in die Schlange (oder die noch wartende ersetzen); 0 = Schlange voll */
static int antwort_einreihen(ngm_bs *bs, unsigned idx, uint32_t kennung, int ta8, uint32_t sfz)
{
    const ngm_nutzer *n = &bs->n[idx];
    ngm_anmeld_eintrag *a = NULL;
    for (unsigned i = 0; i < bs->anmeld_n; i++)
        if (bs->anmeld[i].a.ek == n->ek && bs->anmeld[i].a.kennung == kennung) a = &bs->anmeld[i];
    if (!a) {
        if (bs->anmeld_n >= NGM_ANMELD_SCHLANGE) return 0;
        a = &bs->anmeld[bs->anmeld_n++];
        memset(a, 0, sizeof *a);
        a->sfz = sfz;                                       /* eine wartende Antwort behält ihr Alter (Dringlichkeit) */
    }
    a->a.kennung = kennung;
    a->a.ek = n->ek;
    a->a.ta8 = (unsigned)ta8;
    a->a.pegel = bs->cfg.fein ? (unsigned)(n->pg.daempfung4 / 4) : 0u;   /* C4 (Naht §2.5, RP5): Anfangsdämpfung in dB */
    a->a.sr_ton = n->sr_ton;
    a->a.quittungsart = n->quittungsart;
    return 1;
}

/* C3 (C3-Naht §13 N8, N9; Kopf): Anfrage der neuen Anmeldung, je Paket 0xA7 Typ 12 */
void ngm_bs_anfrage(ngm_bs *bs, const ngm_ra_paket *a)
{
    uint32_t kennung = 0;
    int idx = -1;
    sperren(bs);
    bs->st.ra_ein++;
    if (!bs->cfg.ra_neu) {                                  /* alte Anmeldung gewählt: nur zählen */
        bs->st.ra_fremd++;
        freigeben(bs);
        return;
    }
    if (!a->crc_ok || a->verloren) {                        /* N8; der Block aus lauter Nullen kommt schon so vom PL */
        bs->st.ra_crc++;
        freigeben(bs);
        return;
    }
    if (in_anlauf(bs, a->sfz)) {
        bs->st.ra_anlauf++;
        freigeben(bs);
        return;
    }
    int ta8 = ngm_ta9(a->rach_timing, a->tau8);
    unsigned anlass = 0;
    ngm_ra_unpack(ngm_ra_nutz(a->block), &kennung, &anlass);
    const unsigned anfrage_db = (anlass & 2u) ? NGM_RA_LEISE_DB : 0u;   /* C4m: leise Anfrage (Kopf ngm_ue.c "ra_leise") */
    if (ta8 < 0 || kennung == 0u) {                         /* Zeitvorhalt außerhalb 0 … 8·NGM_TA_MAX; Kennung 0 (Kopf) */
        bs->st.ra_verworfen++;
        freigeben(bs);
        return;
    }
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++) {         /* N9: wiederholte Kennung eines noch nie gehörten Nutzers */
        ngm_nutzer *n = &bs->n[i];
        if (!n->belegt || n->gehoert || n->kennung24 != kennung) continue;
        if (bs->cfg.fein && bs->cfg.ul_snr_soll)            /* C4 (RP5): vor dem Einreihen, die Antwort trägt sie */
            ngm_pegel_init(&n->pg, (double)bs->cfg.ul_snr_soll,
                           4 * (int)ngm_anfang_daempfung(a->snr_db, (double)bs->cfg.ul_snr_soll, anfrage_db));
        if (!antwort_einreihen(bs, i, kennung, ta8, a->sfz)) {
            bs->st.ra_kein_platz++;
            freigeben(bs);
            return;
        }
        ngm_regel_init(&n->zl, ta8);                        /* die Antwort trägt den neuen Zeitvorhalt */
        n->antwort_da = 0;                                  /* die Frist N10 beginnt mit der neuen Antwort */
        if ((int32_t)(a->sfz - n->zuletzt_gehoert) > 0) n->zuletzt_gehoert = a->sfz;
        bs->st.ra_doppelt++;
        freigeben(bs);
        return;
    }
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++)
        if (!bs->n[i].belegt) {
            idx = (int)i;
            break;
        }
    if (idx < 0 || bs->anmeld_n >= NGM_ANMELD_SCHLANGE) {
        bs->st.ra_kein_platz++;
        freigeben(bs);
        return;
    }
    uint16_t ek = ek_vergeben(bs);
    if (!ek) {
        bs->st.ra_kein_platz++;
        freigeben(bs);
        return;
    }
    nutzer_init(bs, (unsigned)idx, ek, kennung, a->sfz, ta8);
    if (bs->cfg.fein && bs->cfg.ul_snr_soll)                /* C4 (RP5): Anfangsdämpfung aus dem SNR der Anfrage */
        ngm_pegel_init(&bs->n[idx].pg, (double)bs->cfg.ul_snr_soll,
                       4 * (int)ngm_anfang_daempfung(a->snr_db, (double)bs->cfg.ul_snr_soll, anfrage_db));
    bs->st.anmeldungen++;
    if (anfrage_db) bs->st.ra_leise++;                      /* C4m */
    (void)antwort_einreihen(bs, (unsigned)idx, kennung, ta8, a->sfz);   /* Platz ist da (oben geprüft) */
    freigeben(bs);
}

/* C3 (N10), für ngm_plan.c: die Anmeldeantwort an die EK ek steht im Plan für den Ziel-Unterrahmen K */
void ngm_bs_antwort_gesendet(ngm_bs *bs, uint16_t ek, uint32_t K)
{
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++)
        if (bs->n[i].belegt && bs->n[i].ek == ek) {
            bs->n[i].antwort_sfz = K;
            bs->n[i].antwort_da = 1;
        }
}

/* C3 (N1; Kopf): Systemblock des Rahmens, der mit dem Ziel-Unterrahmen K beginnt, in den Plan */
static void systemblock(ngm_bs *bs, uint32_t K, ngm_plan *plan)
{
    ngm_sb s;
    int frei = 0;
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++)
        if (!bs->n[i].belegt) frei = 1;
    memset(&s, 0, sizeof s);
    s.rahmen = (uint8_t)((K >> 3) & 0xFFu);
    s.zelle = bs->cfg.zelle;
    s.bs_tx = (uint8_t)(bs->cfg.bs_tx & 63u);
    s.ra_ziel = (uint8_t)(bs->cfg.ra_ziel & 63u);
    s.b_kode = (uint8_t)(bs->cfg.b_kode & 3u);
    s.ra_offen = (frei && !in_anlauf(bs, K)) ? 1u : 0u;
    plan->sb.nutz = ngm_sb_pack(&s);
    (void)ngm_sb_ring(ngm_sb_block(plan->sb.nutz), plan->sb.ring);
    plan->sb.gueltig = 1;
    bs->st.sb_gesendet++;
    if (!s.ra_offen) bs->st.sb_zu++;
}

/* ------------------------------------------------------------------------------------------------ UL-Pakete */
typedef struct {
    ngm_bs     *bs;
    unsigned    idx;
    uint32_t    sfz;                                        /* UL-Unterrahmen des Blocks */
} zerleg_ctx;

static void bs_se(void *arg, unsigned art, const uint8_t *d, unsigned n)
{
    zerleg_ctx *z = arg;
    ngm_bs *bs = z->bs;
    ngm_nutzer *nu = &bs->n[z->idx];
    (void)n;
    switch (art) {
    case NGM_SE_PUFFER: {
        uint32_t b = ngm_se_puffer_bytes(d[0]);
        for (unsigned h = 0; h < 4u; h++) {                 /* nach sfz schon zugeteilt: abziehen (Kopf) */
            const ngm_plan *q = &bs->hist[h];
            if (!bs->hist_ok[h] || (int32_t)(q->sfz - z->sfz) <= 0) continue;
            for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
                const ngm_ul_eintrag *e = &q->ul[k];
                if (!e->gueltig || e->wdh || e->nutzer != z->idx || e->kennung != nu->ek) continue;
                uint32_t kap = ngm_nutzlast(e->stufe) - 3u;
                b = (b > kap) ? b - kap : 0u;
            }
        }
        nu->puffer = b;
        break;
    }
    case NGM_SE_KANAL:
        /* Kode 63 = "+39,25 dB oder mehr" (ngm_se.c): die BS rechnet dann mit NGM_KG_SATT_DB */
    {
        const double kg = (((unsigned)d[0] >> 2) == 63u) ? NGM_KG_SATT_DB : ngm_se_kanal_snr(d[0]);
        /* cfg.kg_glatt (ngm_phy.h; Luftprobe 3, Befund 3): die Stufenwahl folgt dem geglätteten Wert, die Einbrüche
         * dazwischen fängt die Wiederholung; die erste Meldung gilt ganz */
        if (bs->cfg.kg_glatt && bs->cfg.kg_glatt <= 5u && nu->snr_dl_ok)
            nu->snr_dl += (kg - nu->snr_dl) / (double)(1u << bs->cfg.kg_glatt);
        else
            nu->snr_dl = kg;
        nu->snr_dl_ok = 1;
        nu->kg_streu = (uint8_t)ngm_se_kanal_streuung(d[0]);   /* C4 (RM1) */
    }
        nu->kg_sfz = bs->sfz;
        if (!nu->konfig && !bs->cfg.ton_en) {               /* C1: Konfiguration einmal je Anmeldung, dreimal gesendet;
                                                             * mit Tönen trägt sie nur noch den Wechsel der Quittungsart */
            ngm_se_konfig k;
            uint8_t b[4];
            memset(&k, 0, sizeof k);
            k.quittungsart = nu->quittungsart;
            k.sr_ton = nu->sr_ton;
            konfig_c4(bs, z->idx, &k);                      /* C4b (B19): jedes Element trägt Plan und Gruppe */
            ngm_se_konfig_packen(&k, b);
            if (ngm_se_ein(&nu->se, NGM_SE_KONFIG, b, 4, 3)) nu->konfig = 1;
        }
        break;
    case NGM_SE_ABMELD:
        nu->abmelden = 1;
        break;
    default:
        bs->st.se_fehler++;
        break;
    }
}

static void bs_rahmen(void *arg, const uint8_t *d, unsigned n)
{
    zerleg_ctx *z = arg;
    ngm_bs *bs = z->bs;
    if (n >= 12u) eth_lernen(bs, z->idx, d + 6);
    bs->st.rahmen_ul_ok++;
    if (bs->cfg.tap_aus) bs->cfg.tap_aus(bs->cfg.tap_arg, d, n);
}

/* ------------------------------------------------------------------------------------------------ C2: UL */
typedef struct {
    uint64_t v, s, d, a, f;
} empf_stand;

static void empf_merken(const ngm_empfaenger *e, empf_stand *x)
{
    x->v = e->rahmen_verworfen;
    x->s = e->seg_verloren;
    x->d = e->seg_doppelt;
    x->a = e->seg_abgelegt;
    x->f = e->frist_abgelaufen;
}

static void empf_buchen(ngm_bs *bs, const ngm_empfaenger *e, const empf_stand *x)
{
    bs->st.rahmen_ul_verworfen += e->rahmen_verworfen - x->v;
    bs->st.seg_ul_verloren += e->seg_verloren - x->s;
    bs->st.seg_ul_doppelt += e->seg_doppelt - x->d;
    bs->st.seg_ul_abgelegt += e->seg_abgelegt - x->a;
    bs->st.ul_umordnen_frist += e->frist_abgelaufen - x->f;
}

static void ul_platz_frei(ngm_bs *bs, ngm_harq *q)
{
    if (!q->platz_da) return;
    ngm_harq_platz_frei(&bs->plaetze, q->platz);
    q->platz_da = 0;
}

/* H12: der Platz trägt nur Rauschen (oder nichts) – die nächste Sendung beginnt ihn neu */
static void ul_neuanfang(ngm_harq *q)
{
    q->platz_neu = 1;
    if (NGM_NEUANFANG_RV0) q->pos = 0;                      /* H12 (C2.1): das Wort mit RX_DESC.neu = 1 trägt RV-Index 0 */
}

static void ul_fehlschlag(ngm_bs *bs, ngm_nutzer *n, unsigned p, int nachweis)
{
    ngm_harq *q = &n->harq_ul.p[p % NGM_HARQ_N];
    if (!ngm_harq_fehlschlag(&n->harq_ul, p, nachweis, 1)) return;
    ul_platz_frei(bs, q);                                   /* H5: abgebrochen */
    n->ul_abgebrochen++;
    bs->st.ul_abgebrochen++;
}

/* C3.11 (Luftprobe 3, Befund 6; nur mit cfg.ul_leer_max, Kopf): die Sendung des Prozesses p im UL-Unterrahmen sfz kam
 * ohne Signal. Sie zählt in der eigenen Grenze n_leer und verlängert die Frist H5 um die Zeit bis zum nächsten möglichen
 * Plan (Ziel bs->sfz + 1); n_s und pos bleiben wie bei jeder Sendung ohne Nachweis stehen. */
static void ul_leer(ngm_bs *bs, ngm_nutzer *n, unsigned p, uint32_t sfz)
{
    ngm_harq *q = &n->harq_ul.p[p % NGM_HARQ_N];
    int32_t zeit = (int32_t)(bs->sfz + 1u - sfz);
    if (q->n_leer < 255u) q->n_leer++;
    if (q->n_leer > bs->cfg.ul_leer_max) {                  /* die eigene, großzügige Grenze: jetzt aufgeben */
        ngm_harq_abbrechen(&n->harq_ul, p);
        ul_platz_frei(bs, q);
        n->ul_abgebrochen++;
        bs->st.ul_abgebrochen++;
        bs->st.ul_leer_abbruch++;
        return;
    }
    if (zeit > 0 && (uint32_t)q->leer_sf + (uint32_t)zeit <= 0xFFFFu) q->leer_sf = (uint16_t)(q->leer_sf + (uint16_t)zeit);
    bs->st.ul_leer_frist++;
    ul_fehlschlag(bs, n, p, 0);                             /* fällig, ohne Nachweis (H4) */
}

/* C3.11 (cfg.ul_leer_max, Kopf): kann die Lücke vor dem ältesten abgelegten UL-Segment des Nutzers noch gefüllt werden?
 * Ja, solange ein UL-Block mit Sendungen ohne Signal offen ist, dessen Erstsendung nicht nach der Ankunft dieses
 * Segments liegt (nur ein solcher Block kann nach der Frist H11 noch kommen). */
static int ul_luecke_offen(const ngm_nutzer *n)
{
    uint32_t aelt = 0;
    int da = 0;
    for (unsigned i = 0; i < NGM_ABLAGE; i++) {
        const ngm_ablage_seg *a = &n->ul.abl[i];
        if (!a->belegt) continue;
        if (!da || (int32_t)(a->sfz - aelt) < 0) aelt = a->sfz;
        da = 1;
    }
    if (!da) return 0;
    for (unsigned p = 0; p < NGM_HARQ_N; p++) {
        const ngm_harq *q = &n->harq_ul.p[p];
        if (q->zustand != NGM_HZ_FREI && q->n_leer && (int32_t)(q->sfz_erst - aelt) <= 0) return 1;
    }
    return 0;
}

/* UL-Paket mit Wiederholung: e = Planeintrag des Schlitzes (Kopf) */
static void ul_paket_c2(ngm_bs *bs, const ngm_rx_paket *p, const ngm_ul_eintrag *e)
{
    unsigned idx = e->nutzer, proz = e->prozess % NGM_HARQ_N;
    if (p->kennung != idx) bs->st.ul_fremd++;
    if (idx >= NGM_NUTZER_MAX || !bs->n[idx].belegt || bs->n[idx].ek != e->kennung) return;   /* Nutzer inzwischen weg */
    ngm_nutzer *n = &bs->n[idx];
    ngm_harq *q = &n->harq_ul.p[proz];
    if (q->zustand != NGM_HZ_WARTET || q->sfz != p->sfz || q->schlitz != p->schlitz) {
        bs->st.ul_unerwartet++;                             /* kein Block dieses Prozesses wartet auf dieses Paket */
        return;
    }
    if (p->verloren || p->len == 0u) {
        bs->st.ul_verloren++;
        ul_neuanfang(q);
        ul_fehlschlag(bs, n, proz, 0);
        return;
    }
    int signal = !isnan(p->snr_db) && p->snr_db >= NGM_SIGNAL_MIN_DB;
    if (!p->crc_ok || p->len != ngm_tbs_bytes(e->stufe)) {
        if (!signal) {                                      /* das UE hat sein Wort verfehlt (H16) */
            n->d_sw = begrenzen(n->d_sw - 0.99);
            n->ul_leer++;
            n->worte_verfehlt++;
            bs->st.ul_ohne_signal++;
            ul_neuanfang(q);
            if (bs->cfg.ul_leer_max) ul_leer(bs, n, proz, p->sfz);   /* C3.11: eigene Grenze, Frist verlängert (Kopf) */
            else ul_fehlschlag(bs, n, proz, 0);
        } else {
            n->d_sw = begrenzen(n->d_sw + 0.01);
            if (!q->signal) {
                q->signal = 1;
                q->sfz_signal = p->sfz;
            }
            if (!q->gezaehlt) {                             /* H14: nur die erste Wertung des Blocks zählt */
                q->gezaehlt = 1;
                n->d_ul = begrenzen(n->d_ul - schritt_falsch(bs));
                bs->st.ul_erst_falsch++;
            }
            n->ul_falsch++;
            if (e->stufe < NGM_STUFEN) bs->st.ul_falsch[e->stufe]++;
            ul_fehlschlag(bs, n, proz, 1);
        }
        return;
    }
    n->d_sw = begrenzen(n->d_sw + 0.01);
    if (!q->gezaehlt) {
        q->gezaehlt = 1;
        n->d_ul = begrenzen(n->d_ul + schritt_ok(bs));
        bs->st.ul_erst_ok++;
    }
    if (!q->signal) {
        q->signal = 1;
        q->sfz_signal = p->sfz;
    }
    n->gehoert = 1;
    if ((int32_t)(p->sfz - n->zuletzt_gehoert) > 0) n->zuletzt_gehoert = p->sfz;
    n->ul_ok++;
    if (e->stufe < NGM_STUFEN) bs->st.ul_ok[e->stufe]++;
    if (!isnan(p->snr_db)) {
        n->snr_ul = n->snr_ul_ok ? n->snr_ul + (p->snr_db - n->snr_ul) * 0.25 : p->snr_db;
        n->snr_ul_ok = 1;
    }
    (bs->cfg.fein ? ngm_regel_messung8 : ngm_regel_messung)(&n->zl, p->sfz, p->tau8);   /* C4e (Kopf ngm_regel.c) */
    zerleg_ctx z = { bs, idx, q->sfz_signal };              /* der Pufferstand gilt für den Bau des Blocks (Kopf) */
    ul_platz_frei(bs, q);
    ngm_harq_erfolg(&n->harq_ul, proz);
    bs->st.ul_zugestellt++;
    empf_stand vor;
    empf_merken(&n->ul, &vor);
    ngm_empf_ankunft(&n->ul, p->sfz);
    if (ngm_block_zerlegen(p->daten, p->len, &n->ul, bs_se, bs_rahmen, &z) < 0) bs->st.se_fehler++;
    empf_buchen(bs, &n->ul, &vor);
}

/* C4 (C4-Naht §10 RP1, RF1): UL-SNR je Paket mit Signal (auch mit falscher Prüfsumme), UL-Ablage nur mit richtiger */
static void c4_messen(ngm_bs *bs, const ngm_rx_paket *p, const ngm_ul_eintrag *e)
{
    unsigned idx = e->nutzer;
    if (idx >= NGM_NUTZER_MAX || !bs->n[idx].belegt || bs->n[idx].ek != e->kennung) return;
    if (p->verloren || p->len == 0u || isnan(p->snr_db) || p->snr_db < NGM_SIGNAL_MIN_DB) return;
    ngm_nutzer *n = &bs->n[idx];
    ngm_pegel_messung(&n->pg, p->sfz, p->snr_db);
    if (p->crc_ok) ngm_freq_messung(&n->fq, p->sfz, p->cfo_hz);
}

void ngm_bs_paket(ngm_bs *bs, const ngm_rx_paket *p)
{
    sperren(bs);
    const ngm_plan *pl = ngm_bs_plan_von(bs, p->sfz);
    if (!pl || p->schlitz >= NGM_SCHLITZE || !pl->ul[p->schlitz].gueltig) {
        bs->st.ul_unerwartet++;
        freigeben(bs);
        return;
    }
    const ngm_ul_eintrag *e = &pl->ul[p->schlitz];
    if (bs->cfg.fein) c4_messen(bs, p, e);                  /* C4: RP1, RF1 (vor der Auswertung des Blocks) */
    if (bs->cfg.harq_en) {                                  /* C2: Prozess, Pufferplatz, äußere Schleife (Kopf) */
        ul_paket_c2(bs, p, e);
        freigeben(bs);
        return;
    }
    ngm_harq_platz_frei(&bs->plaetze, e->platz);
    unsigned idx = e->nutzer;
    if (p->kennung != idx) bs->st.ul_fremd++;
    if (idx >= NGM_NUTZER_MAX || !bs->n[idx].belegt || bs->n[idx].ek != e->kennung) {   /* Nutzer inzwischen weg */
        freigeben(bs);
        return;
    }
    ngm_nutzer *n = &bs->n[idx];
    if (p->verloren || p->len == 0u) {
        bs->st.ul_verloren++;
        freigeben(bs);
        return;
    }
    int signal = !isnan(p->snr_db) && p->snr_db >= NGM_SIGNAL_MIN_DB;
    if (!p->crc_ok || p->len != ngm_tbs_bytes(e->stufe)) {
        if (!signal) {
            n->d_sw = begrenzen(n->d_sw - 0.99);
            n->ul_leer++;
            n->worte_verfehlt++;
            bs->st.ul_ohne_signal++;
        } else {
            n->d_ul = begrenzen(n->d_ul - 0.99);
            n->d_sw = begrenzen(n->d_sw + 0.01);
            n->ul_falsch++;
            if (e->stufe < NGM_STUFEN) bs->st.ul_falsch[e->stufe]++;
        }
        freigeben(bs);
        return;
    }
    n->d_ul = begrenzen(n->d_ul + 0.01);
    n->d_sw = begrenzen(n->d_sw + 0.01);
    n->gehoert = 1;
    if ((int32_t)(p->sfz - n->zuletzt_gehoert) > 0) n->zuletzt_gehoert = p->sfz;
    n->ul_ok++;
    if (e->stufe < NGM_STUFEN) bs->st.ul_ok[e->stufe]++;
    if (!isnan(p->snr_db)) {
        n->snr_ul = n->snr_ul_ok ? n->snr_ul + (p->snr_db - n->snr_ul) * 0.25 : p->snr_db;
        n->snr_ul_ok = 1;
    }
    (bs->cfg.fein ? ngm_regel_messung8 : ngm_regel_messung)(&n->zl, p->sfz, p->tau8);   /* C4e (Kopf ngm_regel.c) */
    zerleg_ctx z = { bs, idx, p->sfz };
    uint64_t vor_v = n->ul.rahmen_verworfen, vor_s = n->ul.seg_verloren;
    if (ngm_block_zerlegen(p->daten, p->len, &n->ul, bs_se, bs_rahmen, &z) < 0) bs->st.se_fehler++;
    bs->st.rahmen_ul_verworfen += n->ul.rahmen_verworfen - vor_v;
    bs->st.seg_ul_verloren += n->ul.seg_verloren - vor_s;
    freigeben(bs);
}

/* ------------------------------------------------------------------------------------------------ C2: Töne */
static const ngm_ton_paket *ton_von(const ngm_bs *bs, uint32_t sfz, unsigned symbol)
{
    unsigned i = ((sfz & 3u) << 1) | (symbol & 1u);
    const ngm_ton_paket *t = &bs->ton[i];
    return (bs->ton_da[i] && t->sfz == sfz && t->symbol == symbol) ? t : NULL;
}

static int ton_gilt(const ngm_ton_paket *t)
{
    return t && !t->verloren && t->rausch != 0u;            /* H6: sonst gilt das Paket als fehlend */
}

/* H17 Pegelprobe: gilt der Quittungston ton (0 … 7) des Nutzers n im Tonpaket t? 1 = erkannt und stark genug, 0 = nicht
 * erkannt oder verworfen. n_max = größte Zahl der Töne, die der Nutzer in diesem Symbol senden kann (Kopf). Ein Ton in
 * der Maske, der die Probe nicht besteht, wird in *verworfen gezählt (NULL = nicht zählen). */
static int ton_q(const ngm_nutzer *n, const ngm_ton_paket *t, unsigned ton, unsigned n_max, uint64_t *verworfen)
{
    if (ton >= NGM_TON_ZAHL || !((t->maske >> ton) & 1u)) return 0;
    if (!n->snr_ul_ok || n_max == 0u) return 1;
    if ((double)t->pegel[ton] >=
        2.0 * (n->snr_ul + 10.0 * log10((double)NGM_TON_ZAHL / (double)n_max) - NGM_PEGEL_RAND_DB))
        return 1;
    if (verworfen) (*verworfen)++;
    return 0;
}

/* Wartet der Block q auf die Quittung im Tonsymbol (sfz, symbol)? Der Block mit dem Element Konfiguration (beide)
 * wird in T1 und in T2 seines Unterrahmens gesucht (H10; der Planer legt ihn nur in D0/D1). */
static int wartet_auf(const ngm_harq *q, uint32_t sfz, unsigned symbol)
{
    if (q->zustand != NGM_HZ_WARTET) return 0;
    if (q->beide) return q->sfz == sfz && (symbol == NGM_TON_T2 || q->schlitz < 2u);
    return q->q_sfz == sfz && q->q_symbol == symbol;
}

void ngm_bs_ton(ngm_bs *bs, const ngm_ton_paket *t)
{
    sperren(bs);
    bs->st.ton_pakete++;
    if (!bs->cfg.ton_en || t->symbol > NGM_TON_T2) {
        freigeben(bs);
        return;
    }
    unsigned i = ((t->sfz & 3u) << 1) | t->symbol;
    bs->ton[i] = *t;
    bs->ton_da[i] = 1;
    if (!ton_gilt(t)) {
        bs->st.ton_ungueltig++;
        freigeben(bs);
        return;
    }
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {         /* Anforderung (H13) */
        ngm_nutzer *n = &bs->n[u];
        unsigned qs = NGM_SCHLITZE;
        int gel = 0, bf = 0, sr = 0, wb = 0;
        if (!n->belegt || n->sr_ton < NGM_SR_TON_MIN || n->sr_ton > NGM_SR_TON_MAX) continue;
        for (unsigned p = 0; p < NGM_HARQ_N; p++) {         /* Quittungsgelegenheit des Nutzers in diesem Symbol */
            const ngm_harq *q = &n->harq_dl.p[p];
            if (!wartet_auf(q, t->sfz, t->symbol)) continue;
            gel = 1;
            if (q->schlitz < qs) qs = q->schlitz;
            if (q->beide || q->qart != NGM_QART_E) bf = 1;
            if (q->beide) wb = 1;
        }
        if (t->symbol == NGM_TON_T1 || gel) sr = (int)((t->maske >> n->sr_ton) & 1u);
        /* "richtig und SR": Ton 2q* + 1 ist ein Quittungston – mit Pegelprobe (H17; Wechselblock n_max = 2, Kopf) */
        if (gel && bf && qs < NGM_SCHLITZE) sr |= ton_q(n, t, 2u * qs + 1u, wb ? 2u : 1u, NULL);
        if (sr && !n->sr_offen) {
            n->sr_offen = 1;
            n->sr_erkannt++;
            bs->st.sr_erkannt++;
        }
    }
    freigeben(bs);
}

/* Ende eines gehaltenen DL-Blocks: Steuerelemente, Spur, Wechsel der Quittungsart */
static void dl_ende(ngm_bs *bs, ngm_nutzer *n, unsigned p, int zugestellt)
{
    const ngm_harq *q = &n->harq_dl.p[p % NGM_HARQ_N];
    int wb = (n->qart_wechsel == 2u && p == (unsigned)n->qart_prozess) ? 1 : 0;
    spur_ende(bs, q->blk_id, zugestellt);
    if (zugestellt) {
        ngm_se_quittiert(&n->se, p);
        n->dl_quittiert++;
        bs->st.dl_quittiert++;
        if (wb) {                                           /* das UE hat die neue Art (H10) */
            n->qart_wechsel = 3;
            n->qart_ab_sfz = q->sfz + 2u;
        }
        if (n->q_folge < 255u) n->q_folge++;
        if (n->q_folge >= NGM_LEBEN_FOLGE && (int32_t)(bs->sfz - n->zuletzt_gehoert) > 0)
            n->zuletzt_gehoert = bs->sfz;                   /* Lebenszeichen (Kopf) */
    } else {
        ngm_se_zurueck(&n->se, p);                          /* H5: Elemente gehen zurück in die Schlange */
        n->dl_abgebrochen++;
        bs->st.dl_abgebrochen++;
        if (wb) n->qart_wechsel = 1;
    }
}

static void dl_schleife(ngm_bs *bs, ngm_nutzer *n, int richtig)
{
    if (richtig) {
        n->d_dl = begrenzen(n->d_dl + schritt_ok(bs));
        bs->st.dl_erst_ok++;
    } else {
        n->d_dl = begrenzen(n->d_dl - schritt_falsch(bs));
        bs->st.dl_erst_falsch++;
    }
}

/* der Block mit dem Element Konfiguration: Quittung nach beiden Arten (H10) */
static void dl_wechselblock(ngm_bs *bs, ngm_nutzer *n, unsigned p, uint32_t K)
{
    ngm_harq *q = &n->harq_dl.p[p];
    uint32_t j = q->sfz;
    unsigned b = 2u * (unsigned)q->schlitz;
    const ngm_ton_paket *t1 = (q->schlitz < 2u) ? ton_von(bs, j, NGM_TON_T1) : NULL;
    const ngm_ton_paket *t2 = ton_von(bs, j, NGM_TON_T2);
    uint64_t *vw = &bs->st.ton_pegel_verworfen;
    /* Ton 2q oder 2q + 1 in T1 oder T2, je mit Pegelprobe (H17; n_max = 2: Art E mit einer Ressource und SR, Kopf) */
    int ok = (ton_gilt(t1) && (ton_q(n, t1, b, 2u, vw) || ton_q(n, t1, b + 1u, 2u, vw))) ||
             (ton_gilt(t2) && (ton_q(n, t2, b, 2u, vw) || ton_q(n, t2, b + 1u, 2u, vw)));
    if (ok) {
        ngm_harq_erfolg(&n->harq_dl, p);
        dl_ende(bs, n, p, 1);
        return;
    }
    if ((int32_t)(K - (j + 2u)) < 0) return;                /* T2 von UL j kommt erst zum Tick j + 2 */
    if (!t2 && K == j + 2u) {                               /* H6: einen Tick länger offen */
        bs->st.ton_spaet++;
        return;
    }
    bs->st.dl_ohne_nachweis++;
    n->q_folge = 0;
    if (ngm_harq_fehlschlag(&n->harq_dl, p, 0, 1)) dl_ende(bs, n, p, 0);
}

/* eine Gruppe wartender DL-Blöcke eines Nutzers (dieselbe Sendung, dasselbe Tonsymbol) werten (Kopf); nres = Zahl der
 * Quittungsressourcen des Nutzers in diesem Tonsymbol (alle Gruppen zusammen, für die Pegelprobe H17) */
static void dl_gruppe(ngm_bs *bs, ngm_nutzer *n, uint32_t K, uint32_t tick, const unsigned *m, unsigned nm, unsigned qmin,
                      unsigned nres)
{
    const ngm_harq *q0 = &n->harq_dl.p[m[0]];
    const ngm_ton_paket *t = ton_von(bs, q0->q_sfz, q0->q_symbol);
    unsigned art = q0->qart, toene = 0, ungezaehlt = 0;
    unsigned n_max = (art == NGM_QART_E) ? nres + 1u : 1u;  /* H17: E sendet je Ressource einen Ton und den SR-Ton */
    uint32_t sfz_sendung = q0->sfz;
    int t2 = (q0->q_symbol == NGM_TON_T2) ? 1 : 0;
    uint8_t ok[NGM_HARQ_N] = { 0 };
    uint64_t *vw = &bs->st.ton_pegel_verworfen;
    if (!t && K == tick) {                                  /* H6: Paket fehlt beim Tick – einen Tick länger offen */
        bs->st.ton_spaet++;
        return;
    }
    int gilt = ton_gilt(t);
    int bf_ok = 0;                                          /* B/F: Ton 2q* oder 2q* + 1, einmal für die Gruppe */
    if (gilt && art != NGM_QART_E)
        bf_ok = (ton_q(n, t, 2u * qmin, n_max, vw) || ton_q(n, t, 2u * qmin + 1u, n_max, vw)) ? 1 : 0;
    for (unsigned i = 0; i < nm; i++) {
        const ngm_harq *x = &n->harq_dl.p[m[i]];
        if (!gilt) ok[i] = 0;
        else if (art == NGM_QART_E) ok[i] = (uint8_t)ton_q(n, t, 2u * (unsigned)x->schlitz, n_max, vw);   /* Ton 2q */
        else ok[i] = (uint8_t)bf_ok;                                                                    /* 2q*, 2q* + 1 */
        toene += ok[i];
        if (!x->gezaehlt) ungezaehlt++;
    }
    if (gilt) {                                             /* Schleifen (H14) */
        if (toene) n->q_stumm = 0;
        else if (n->q_stumm < 255u) n->q_stumm++;
        if (art == NGM_QART_E && toene == 0u && nm >= 2u) bs->st.dl_worte_verfehlt++;   /* Wort ganz ohne Ton (Kopf) */
        if (art == NGM_QART_E) {                            /* E: je Block */
            for (unsigned i = 0; i < nm; i++) {
                ngm_harq *x = &n->harq_dl.p[m[i]];
                if (x->gezaehlt) continue;
                x->gezaehlt = 1;
                dl_schleife(bs, n, ok[i]);
            }
        } else if (ungezaehlt) {                            /* B/F: einmal je Gruppe */
            for (unsigned i = 0; i < nm; i++) n->harq_dl.p[m[i]].gezaehlt = 1;
            dl_schleife(bs, n, toene > 0u);
        }
    }
    for (unsigned i = 0; i < nm; i++) {
        unsigned p = m[i];
        if (ok[i]) {
            ngm_harq_erfolg(&n->harq_dl, p);
            dl_ende(bs, n, p, 1);
        } else {
            int nachweis = (toene > 0u || n->harq_dl.p[p].vorab) ? 1 : 0;   /* H4: ein Ton zu einem Schlitz des Worts */
            if (!nachweis) bs->st.dl_ohne_nachweis++;
            n->q_folge = 0;
            if (ngm_harq_fehlschlag(&n->harq_dl, p, nachweis, 1)) dl_ende(bs, n, p, 0);
        }
    }
    if (toene && t2)                                        /* Nachweis auch für D3 desselben Worts (Kopf) */
        for (unsigned p = 0; p < NGM_HARQ_N; p++) {
            ngm_harq *x = &n->harq_dl.p[p];
            if (x->zustand == NGM_HZ_WARTET && x->sfz == sfz_sendung && x->schlitz == 3u) x->vorab = 1;
        }
}

static void dl_quittungen(ngm_bs *bs, uint32_t K)
{
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
        ngm_nutzer *n = &bs->n[u];
        unsigned fertig = 0;                                /* in diesem Tick schon behandelte Prozesse */
        if (!n->belegt) continue;
        for (unsigned p = 0; p < NGM_HARQ_N; p++) {
            const ngm_harq *q = &n->harq_dl.p[p];
            unsigned m[NGM_HARQ_N] = { 0 }, nm = 0, qmin = NGM_SCHLITZE, nres = 0;
            if (q->zustand != NGM_HZ_WARTET || ((fertig >> p) & 1u)) continue;
            if (q->beide) {
                dl_wechselblock(bs, n, p, K);
                continue;
            }
            uint32_t tick = q->q_sfz + (q->q_symbol == NGM_TON_T2 ? 2u : 1u);
            if ((int32_t)(K - tick) < 0) continue;          /* das Tonsymbol ist noch nicht ausgewertet */
            /* H17: Quittungsressourcen des Nutzers in diesem Tonsymbol – die noch wartenden und die in diesem Tick schon
             * gewerteten Blöcke (D3 des Vorgängers und D0 … D2 stehen im selben T2 und kommen im selben Tick dran) */
            for (unsigned r = 0; r < NGM_HARQ_N; r++) {
                const ngm_harq *x = &n->harq_dl.p[r];
                if ((x->zustand == NGM_HZ_WARTET || ((fertig >> r) & 1u)) && !x->beide && x->q_sfz == q->q_sfz &&
                    x->q_symbol == q->q_symbol)
                    nres++;
            }
            for (unsigned r = p; r < NGM_HARQ_N; r++) {
                const ngm_harq *x = &n->harq_dl.p[r];
                if (x->zustand != NGM_HZ_WARTET || x->beide || x->sfz != q->sfz || x->q_sfz != q->q_sfz ||
                    x->q_symbol != q->q_symbol)
                    continue;
                m[nm++] = r;
                fertig |= 1u << r;
                if (x->schlitz < qmin) qmin = x->schlitz;
            }
            dl_gruppe(bs, n, K, tick, m, nm, qmin, nres);
        }
    }
}

/* UL: geplanter Schlitz, dessen Paket bis zum Tick K + 2 nicht kam (auch: Plan ohne Empfang) */
static void ul_ohne_paket(ngm_bs *bs, uint32_t K)
{
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
        ngm_nutzer *n = &bs->n[u];
        if (!n->belegt) continue;
        for (unsigned p = 0; p < NGM_HARQ_N; p++) {
            ngm_harq *q = &n->harq_ul.p[p];
            if (q->zustand != NGM_HZ_WARTET || (int32_t)(K - q->sfz) < 2) continue;
            bs->st.ul_kein_paket++;
            ul_neuanfang(q);
            ul_fehlschlag(bs, n, p, 0);
        }
    }
}

/* H5: fällige Blöcke, deren Erstsendung mehr als NGM_HARQ_FRIST_SF zurückliegt, abbrechen */
static void fristen(ngm_bs *bs, uint32_t K)
{
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
        ngm_nutzer *n = &bs->n[u];
        if (!n->belegt) continue;
        for (unsigned p = 0; p < NGM_HARQ_N; p++) {
            ngm_harq *q = &n->harq_dl.p[p];
            if (q->zustand == NGM_HZ_FAELLIG && ngm_harq_frist(q, K)) {
                ngm_harq_abbrechen(&n->harq_dl, p);
                dl_ende(bs, n, p, 0);
            }
            q = &n->harq_ul.p[p];
            /* C3.11 (cfg.ul_leer_max): Sendungen ohne Signal haben die Frist um leer_sf verlängert (sonst 0, wie C2) */
            if (q->zustand == NGM_HZ_FAELLIG && ngm_harq_frist(q, K - (uint32_t)q->leer_sf)) {
                ngm_harq_abbrechen(&n->harq_ul, p);
                ul_platz_frei(bs, q);
                n->ul_abgebrochen++;
                bs->st.ul_abgebrochen++;
            }
        }
    }
}

/* H11: Frist der Umordnung im UL */
static void ul_umordnen_zeit(ngm_bs *bs, uint32_t K)
{
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
        ngm_nutzer *n = &bs->n[u];
        if (!n->belegt || !n->ul.umordnen || !n->ul.abl_n) continue;
        if (bs->cfg.ul_leer_max && ul_luecke_offen(n)) continue;   /* C3.11: der Block der Lücke ist noch offen (Kopf) */
        zerleg_ctx z = { bs, u, K };
        empf_stand vor;
        empf_merken(&n->ul, &vor);
        ngm_empf_zeit(&n->ul, K - 1u, bs_rahmen, &z);
        empf_buchen(bs, &n->ul, &vor);
    }
}

/* Regel (h): Quittungsart, die zum Nutzer passt. C3 (N14, Kopf): mit dem Kode T3 liegt die Schwelle "KT nicht
 * erreichbar" bei der Schwelle KT/AL1 der Tafel T3 */
static unsigned qart_ziel(const ngm_bs *bs, const ngm_nutzer *n)
{
    unsigned jetzt = n->quittungsart;
    double f_db = bs->cfg.kode_t3 ? ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KT, 1u) : NGM_QART_F_DB;
    if (!n->snr_dl_ok) return NGM_QART_F;
    if (n->snr_dl + n->d_sw < f_db + (jetzt == NGM_QART_F ? NGM_QART_HYST_DB : 0.0)) return NGM_QART_F;
    if (!n->snr_ul_ok) return NGM_QART_B;
    if (n->snr_ul < NGM_QART_B_DB + (jetzt == NGM_QART_B ? NGM_QART_HYST_DB : 0.0)) return NGM_QART_B;
    return NGM_QART_E;
}

/* Wechsel der Quittungsart je Tick (Kopf) */
static void qart_lauf(ngm_bs *bs, uint32_t K)
{
    if (!bs->cfg.ton_en) return;
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
        ngm_nutzer *n = &bs->n[u];
        if (!n->belegt) continue;
        if (n->qart_wechsel == 3u && (int32_t)(K - n->qart_ab_sfz) >= 0) {
            if (n->qart_neu != n->quittungsart) bs->st.qart_wechsel_fertig++;
            n->quittungsart = n->qart_neu;                  /* ab diesem Plan gilt die neue Art */
            n->qart_wechsel = 0;
            n->qart_sfz = K;
            n->q_stumm = 0;
        }
        if (n->qart_wechsel || n->quittungsart == NGM_QART_AUS) continue;
        unsigned ziel = n->quittungsart;
        int auffrischen = n->q_stumm >= NGM_QART_STUMM;     /* das UE quittiert offenbar nach einer anderen Art (Kopf) */
        if (!bs->cfg.quittungsart_fest && (int32_t)(K - n->qart_sfz) >= NGM_QART_SPERRE_SF) ziel = qart_ziel(bs, n);
        if (ziel == n->quittungsart && !auffrischen) continue;
        ngm_se_konfig k;
        uint8_t b[4];
        memset(&k, 0, sizeof k);
        k.quittungsart = ziel;
        k.sr_ton = n->sr_ton;
        konfig_c4(bs, u, &k);                               /* C4b (B19): jedes Element trägt Plan und Gruppe */
        ngm_se_konfig_packen(&k, b);
        if (!ngm_se_ein(&n->se, NGM_SE_KONFIG, b, 4, 1)) continue;   /* Schlange voll: nächster Tick */
        n->qart_neu = (uint8_t)ziel;
        n->qart_wechsel = 1;
        n->q_stumm = 0;
        if (ziel == n->quittungsart) {
            bs->st.qart_auffrischung++;
        } else {
            n->qart_wechsel_n++;
            bs->st.qart_wechsel++;
        }
    }
}

/* ------------------------------------------------------------------------------------------------ Tick */
/* C4 (C4-Naht §10 RZ2 – RZ5, RP3, RF2, RM1): Nachführungs-Element je Nutzer und Schalter der Mittelung. Wartet ein
 * Element noch auf die Quittung, gelten die Messungen dem alten Stand: Zeitlage verwerfen (ngm_regel_warten wie C2.13),
 * Leistung und Frequenz sperren; nach der Quittung wirkt der Befehl spätestens ab UL sfz_ziel + 2 (ngm_regel_wirksam). */
static void c4_nutzer(ngm_bs *bs, ngm_nutzer *n, uint32_t sfz_ziel)
{
    const uint32_t ab = sfz_ziel + NGM_STELL_VORLAUF_SF;
    if (bs->cfg.mitteln_aus_db > bs->cfg.mitteln_ein_db && n->snr_ul_ok) {   /* RM1 mit Hysterese */
        /* Luftprobe 5 (c): ohne die Streuungsbedingung, wie am UE (ngm_ue.c) */
        if (!n->mitteln && n->snr_ul < (double)bs->cfg.mitteln_ein_db) n->mitteln = 1;
        else if (n->mitteln && n->snr_ul > (double)bs->cfg.mitteln_aus_db) n->mitteln = 0;
    }
    if (bs->cfg.harq_en && ngm_se_wartet(&n->se, NGM_SE_NACHF)) {
        ngm_regel_warten(&n->zl);
        n->pg.sperre_bis = ab + 1u;
        n->fq.sperre_bis = ab + 1u;
        n->nachf_wartet = 1;
        return;
    }
    if (n->nachf_wartet) {
        n->nachf_wartet = 0;
        ngm_regel_wirksam(&n->zl, ab);
    }
    if (n->se.zahl >= NGM_SE_SCHLANGE) return;
    ngm_se_nachf x;
    uint8_t d[3];
    const unsigned idx = (unsigned)(n - bs->n);
    /* C4b (RZ2, RP3; Kopf): ein ruhendes Mitglied einer Gruppe bekommt Zeitlage und Leistung über Format G */
    const int ueber_g = ngm_bs_gruppen(bs) && idx < NGM_GRUPPEN * NGM_GRUPPE_PLAETZE && ngm_bs_konfig_da(n) &&
                        ngm_bs_ruhend(n);
    x.ta8 = ueber_g ? 0 : ngm_regel_befehl8(&n->zl, sfz_ziel);
    x.pegel = ueber_g ? 0 : ngm_pegel_element(&n->pg, sfz_ziel);
    x.freq = ngm_freq_befehl(&n->fq, sfz_ziel);
    if (!x.ta8 && !x.pegel && !x.freq) return;
    ngm_se_nachf_packen(&x, d);
    ngm_se_ein(&n->se, NGM_SE_NACHF, d, 3, 1);
    if (x.ta8) bs->st.ta_befehle8++;
    if (x.pegel) {
        bs->st.pegel_elemente++;
        n->hg_offen = 1;                                    /* RM4: zum Stellzeitpunkt */
        n->hg_ab = ab;
    }
    if (x.freq) bs->st.freq_befehle++;
}

/* C4 (RM1 – RM4): Felder des Plans für den Kontext; ohne cfg.fein alle 0 */
static void c4_plan(ngm_bs *bs, uint32_t sfz_ziel, ngm_plan *plan)
{
    plan->mitteln = plan->hg_neu = plan->ktx_clr = 0;
    if (!bs->cfg.fein) return;
    plan->ktx_clr = bs->ktx_clr_offen;
    bs->ktx_clr_offen = 0;
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {           /* RM3: UL-Zuteilung nach einer Pause */
        const ngm_ul_eintrag *e = &plan->ul[k];
        if (!e->gueltig || e->nutzer >= NGM_NUTZER_MAX || !bs->n[e->nutzer].belegt) continue;
        ngm_nutzer *n = &bs->n[e->nutzer];
        if (n->ul_schlitz_da && (int32_t)(sfz_ziel - n->ul_schlitz_sfz) > (int32_t)NGM_HG_ALT_SF)
            plan->hg_neu |= 1ULL << e->nutzer;
        n->ul_schlitz_da = 1;
        n->ul_schlitz_sfz = sfz_ziel;
    }
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++) {
        ngm_nutzer *n = &bs->n[i];
        if (!n->belegt) continue;
        if (n->mitteln) plan->mitteln |= 1ULL << i;
        if (n->hg_offen && (int32_t)(sfz_ziel - n->hg_ab) >= 0) {   /* RM4 */
            n->hg_offen = 0;
            plan->hg_neu |= 1ULL << i;
        }
    }
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++)
        if ((plan->hg_neu >> i) & 1u) bs->st.hg_neu_befehle++;
}

/* C4b (RS3; Kopf): erwartete Sondierung in UL K – Nutzer u = K mod P, wenn er belegt ist und seinen Plan kennt */
static void sond_plan(ngm_bs *bs, uint32_t K, ngm_plan *plan)
{
    const unsigned p = ngm_bs_sond_periode(bs);
    plan->sond_gueltig = 0;
    plan->sond_nutzer = 0;
    if (!p) return;
    const unsigned u = (K % NGM_K_BS_UMLAUF) % p;
    if (u >= NGM_NUTZER_MAX || !bs->n[u].belegt || !ngm_bs_konfig_da(&bs->n[u])) return;
    plan->sond_gueltig = 1;
    plan->sond_nutzer = (uint8_t)u;
    bs->st.sond_erwartet++;
}

/* C4b (RS4; Kopf): Paket Typ 9 */
void ngm_bs_sondierung(ngm_bs *bs, const ngm_sond_paket *s)
{
    sperren(bs);
    const ngm_plan *pl = ngm_bs_plan_von(bs, s->sfz);
    const unsigned u = s->nutzer;
    if (!pl || !pl->sond_gueltig || pl->sond_nutzer != u || u >= NGM_NUTZER_MAX || !bs->n[u].belegt ||
        (int32_t)(s->sfz - bs->n[u].angemeldet_sfz) <= 0) {
        bs->st.sond_unerwartet++;
        freigeben(bs);
        return;
    }
    ngm_nutzer *n = &bs->n[u];
    if (s->verloren || isnan(s->snr_db) || s->snr_db < NGM_SIGNAL_MIN_DB) {
        bs->st.sond_stumm++;
        freigeben(bs);
        return;
    }
    bs->st.sond_gehoert++;
    if ((int32_t)(s->sfz - n->zuletzt_gehoert) > 0) n->zuletzt_gehoert = s->sfz;   /* Lebenszeichen */
    (bs->cfg.fein ? ngm_regel_messung8 : ngm_regel_messung)(&n->zl, s->sfz, s->tau8);   /* RZ1; C4e */
    if (bs->cfg.fein) ngm_pegel_messung(&n->pg, s->sfz, s->snr_db);   /* RP1 */
    n->gw_frisch = 1;                                       /* RG3: eine eigene Messung */
    freigeben(bs);
}

void ngm_bs_tick(ngm_bs *bs, uint32_t sfz_ziel, ngm_plan *plan)
{
    sperren(bs);
    bs->st.ticks++;
    bs->sfz = sfz_ziel;
    if (!bs->gestartet) {
        bs->gestartet = 1;
        bs->start_sfz = sfz_ziel;
    }
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++) {
        ngm_nutzer *n = &bs->n[i];
        if (!n->belegt) continue;
        if (n->abmelden) {
            nutzer_entfernen(bs, i);
            bs->st.abmeldungen++;
            continue;
        }
        if (bs->cfg.inaktiv_sf && (int32_t)(sfz_ziel - n->zuletzt_gehoert) > (int32_t)bs->cfg.inaktiv_sf) {
            nutzer_entfernen(bs, i);                        /* kürzere Frist aus cfg (C1.15, Prüfstand ng/tb/c1) */
            bs->st.inaktiv_entfernt++;
            continue;
        }
        if ((int32_t)(sfz_ziel - n->zuletzt_gehoert) > (int32_t)NGM_INAKTIV_SF) {
            nutzer_entfernen(bs, i);
            bs->st.inaktiv_entfernt++;
            continue;
        }
        /* C3 (N10, Kopf): NGM_ANMELD_FRIST_SF Unterrahmen nach der Anmeldeantwort noch kein richtiges UL-Paket */
        if (bs->cfg.ra_neu && !n->gehoert && n->antwort_da &&
            (int32_t)(sfz_ziel - n->antwort_sfz) > (int32_t)NGM_ANMELD_FRIST_SF + 1) {
            nutzer_entfernen(bs, i);
            bs->st.anmeld_frist++;
            continue;
        }
        konfig_c4_senden(bs, i);                            /* C4b (B19): Plan und Gruppe nach dem ersten UL (Kopf) */
        if (bs->cfg.fein) {                                 /* C4: RZ, RP3, RF2, RM1 (Kopf ngm_regel.c) */
            c4_nutzer(bs, n, sfz_ziel);
            continue;
        }
        /* C2.13: kein neuer Stellbefehl, solange der vorige noch in der Schlange steht (Kopf, "Zeitlage") */
        if (bs->cfg.harq_en && ngm_se_wartet(&n->se, NGM_SE_NACHF)) {
            ngm_regel_warten(&n->zl);                       /* die Messungen gelten noch dem alten Zeitvorhalt */
        } else if (n->se.zahl < NGM_SE_SCHLANGE) {
            int schritt = ngm_regel_befehl(&n->zl, sfz_ziel);
            if (schritt) {
                ngm_se_nachf x;
                uint8_t d[3];
                x.ta8 = schritt;
                x.pegel = 0;
                x.freq = 0;
                ngm_se_nachf_packen(&x, d);
                ngm_se_ein(&n->se, NGM_SE_NACHF, d, 3, 1);   /* relativ: einmal senden (Kopf ngm_regel.c) */
                bs->st.ta_befehle++;
            }
        }
    }
    if (bs->cfg.harq_en) {                                  /* C2 (Kopf): Quittungen, Fristen, Umordnung vor dem Plan */
        if (bs->cfg.ton_en) dl_quittungen(bs, sfz_ziel);
        ul_ohne_paket(bs, sfz_ziel);
        fristen(bs, sfz_ziel);
        ul_umordnen_zeit(bs, sfz_ziel);
        qart_lauf(bs, sfz_ziel);
    } else {
        ngm_harq_plaetze_verfallen(&bs->plaetze, sfz_ziel);
    }
    ngm_plan_lauf(bs, sfz_ziel, plan);
    if (bs->cfg.ra_neu && plan->k_sf == 0u) systemblock(bs, sfz_ziel, plan);   /* C3 (N1) */
    c4_plan(bs, sfz_ziel, plan);                            /* C4 (RM1 – RM4) */
    sond_plan(bs, sfz_ziel, plan);                          /* C4b (RS3) */
    unsigned h = sfz_ziel & 3u;
    bs->hist[h] = *plan;
    bs->hist_ok[h] = 1;
    freigeben(bs);
}

void ngm_bs_plan_verworfen(ngm_bs *bs, uint32_t sfz_ziel)
{
    sperren(bs);
    unsigned h = sfz_ziel & 3u;
    if (bs->hist_ok[h] && bs->hist[h].sfz == sfz_ziel) {
        for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
            const ngm_ul_eintrag *e = &bs->hist[h].ul[k];
            const ngm_dl_eintrag *d = &bs->hist[h].dl[k];
            if (!bs->cfg.harq_en) {
                if (e->gueltig) ngm_harq_platz_frei(&bs->plaetze, e->platz);
                continue;
            }
            /* C2: die Blöcke dieses Plans gelten als nicht gesendet (Kopf) */
            if (e->gueltig && e->nutzer < NGM_NUTZER_MAX && bs->n[e->nutzer].belegt && bs->n[e->nutzer].ek == e->kennung) {
                ngm_nutzer *n = &bs->n[e->nutzer];
                ngm_harq *x = &n->harq_ul.p[e->prozess % NGM_HARQ_N];
                if (x->zustand == NGM_HZ_WARTET && x->sfz == sfz_ziel) {
                    /* ein RX_DESC-Eintrag mit neu = 1, der nie ins PL kam: der Neuanfang des Platzes steht noch aus
                     * (sonst kombinierte die nächste Sendung mit dem, was vorher auf dem Platz lag; pos ist dabei 0) */
                    if (e->neu) x->platz_neu = 1u;
                    ul_fehlschlag(bs, n, e->prozess % NGM_HARQ_N, 0);
                }
            }
            if (d->gueltig && d->harq && d->nutzer < NGM_NUTZER_MAX && bs->n[d->nutzer].belegt &&
                bs->n[d->nutzer].ek == d->kennung) {
                ngm_nutzer *n = &bs->n[d->nutzer];
                unsigned p = d->prozess % NGM_HARQ_N;
                const ngm_harq *q = &n->harq_dl.p[p];
                if (q->zustand == NGM_HZ_WARTET && q->sfz == sfz_ziel && ngm_harq_fehlschlag(&n->harq_dl, p, 0, 1))
                    dl_ende(bs, n, p, 0);
            }
        }
        bs->hist_ok[h] = 0;
        bs->st.plaene_verworfen++;
    }
    freigeben(bs);
}

/* ------------------------------------------------------------------------------------------------ TAP */
int ngm_bs_tap_ein(ngm_bs *bs, const uint8_t *d, unsigned n, uint32_t tag)
{
    if (n < 14u) return 0;
    sperren(bs);
    ngm_sender *s = ziel_sender(bs, d);
    int ok = ngm_sender_ein(s, d, n, tag);
    if (s == &bs->rund) bs->st.rahmen_rund_ein++;
    else bs->st.rahmen_dl_ein++;
    if (!ok) bs->st.rahmen_dl_abgewiesen++;
    freigeben(bs);
    return ok;
}

unsigned ngm_bs_platz(ngm_bs *bs, const uint8_t ziel[6])
{
    sperren(bs);
    unsigned f = ngm_sender_frei(ziel_sender(bs, ziel));
    freigeben(bs);
    return f;
}

/* ------------------------------------------------------------------------------------------------ Diagnose */
int ngm_bs_ziel_nutzer(ngm_bs *bs, const uint8_t ziel[6])
{
    int r = -1;
    sperren(bs);
    ngm_sender *s = ziel_sender(bs, ziel);
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++)
        if (bs->n[i].belegt && s == &bs->n[i].dl) r = (int)i;
    freigeben(bs);
    return r;
}

int ngm_bs_nutzer_ek(const ngm_bs *bs, unsigned idx)
{
    return (idx < NGM_NUTZER_MAX && bs->n[idx].belegt) ? (int)bs->n[idx].ek : -1;
}

void ngm_bs_stufe_fest(ngm_bs *bs, unsigned dl, unsigned ul)
{
    sperren(bs);
    bs->cfg.stufe_fest_dl = (uint8_t)(dl <= NGM_STUFEN ? dl : 0u);
    bs->cfg.stufe_fest_ul = (uint8_t)(ul <= NGM_STUFEN ? ul : 0u);
    freigeben(bs);
}

int ngm_bs_nutzer_info(const ngm_bs *bs, unsigned idx, double *d_sw, double *d_ul, int *ta8)
{
    if (idx >= NGM_NUTZER_MAX || !bs->n[idx].belegt) return -1;
    if (d_sw) *d_sw = bs->n[idx].d_sw;
    if (d_ul) *d_ul = bs->n[idx].d_ul;
    if (ta8) *ta8 = bs->n[idx].zl.ta8;
    return 0;
}

int ngm_bs_nutzer_c2(const ngm_bs *bs, unsigned idx, double *d_dl, unsigned *quittungsart, unsigned *sr_ton,
                     unsigned *wechsel)
{
    if (idx >= NGM_NUTZER_MAX || !bs->n[idx].belegt) return -1;
    if (d_dl) *d_dl = bs->n[idx].d_dl;
    if (quittungsart) *quittungsart = bs->n[idx].quittungsart;
    if (sr_ton) *sr_ton = bs->n[idx].sr_ton;
    if (wechsel) *wechsel = bs->n[idx].qart_wechsel ? 1u : 0u;
    return 0;
}

int ngm_bs_nutzer_c3(const ngm_bs *bs, unsigned idx, unsigned *gehoert, uint32_t *kennung24, unsigned *antwort_da,
                     uint32_t *antwort_sfz)
{
    if (idx >= NGM_NUTZER_MAX || !bs->n[idx].belegt) return -1;
    if (gehoert) *gehoert = bs->n[idx].gehoert ? 1u : 0u;
    if (kennung24) *kennung24 = bs->n[idx].kennung24;
    if (antwort_da) *antwort_da = bs->n[idx].antwort_da ? 1u : 0u;
    if (antwort_sfz) *antwort_sfz = bs->n[idx].antwort_sfz;
    return 0;
}

void ngm_bs_statistik(const ngm_bs *bs, ngm_bs_stat *s)
{
    *s = bs->st;
    s->nutzer = 0;
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++) s->nutzer += bs->n[i].belegt ? 1u : 0u;
    s->harq_plaetze = bs->plaetze.zahl;
    s->harq_plaetze_max = bs->plaetze.max;
    s->harq_vergeben = bs->plaetze.vergeben;
    s->harq_frei = bs->plaetze.frei;
    s->harq_verfallen = bs->plaetze.verfallen;
    s->harq_voll = bs->plaetze.voll;
    for (unsigned a = 0; a < 4u; a++) s->nutzer_art[a] = 0;
    s->dl_offen = s->ul_offen = 0;
    for (unsigned i = 0; i < NGM_NUTZER_MAX; i++) {
        const ngm_nutzer *n = &bs->n[i];
        if (!n->belegt) continue;
        s->nutzer_art[n->quittungsart & 3u]++;
        s->dl_offen += ngm_harq_offen(&n->harq_dl);
        s->ul_offen += ngm_harq_offen(&n->harq_ul);
    }
}
