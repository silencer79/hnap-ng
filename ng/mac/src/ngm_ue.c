/* ngm_ue.c - MAC des Endgeräts, Meilensteine C1, C2 und C3 (Plan ng/fpga/einbau_plan_c.md §4 ngm_ue.c; PE §3 e, f;
 *            C2-Naht ng/fpga/c2_naht.md §9, §10 H2, H3, H7, H8, H11, H13; C3-Naht ng/fpga/c3_naht.md §12, §13)
 *
 * Je Unterrahmen (Interrupt "Steuerbereich", Paket Typ 10): Treffer mit eigener EK auswerten. UL-Wort (R = 1): Blöcke
 * für die Schlitze der Maske in der Stufe des Worts bauen (erster Block: Pufferstand nach dieser Zuteilung, wenn fällig
 * Kanalgüte; dann Steuerelemente der Schlange, dann Daten); DL-Wort: nur Merker (das PL dekodiert die Schlitze selbst),
 * F-Bit 0 fordert die Kanalgüte an. Prozessnummern und NDI kommen aus dem Wort (C1: nur abgelegt, Plan §5 C1).
 * Kanalgüte (PE:147-148): SNR der SREF jedes Unterrahmens, Mittel mit Gewicht 1/4; gemeldet bei Änderung ≥ 1 dB, bei
 * DL-Verkehr sonst alle 16 Unterrahmen, auf Anforderung und als erstes nach der Anmeldung.
 * Anmeldung (Plan §4, PE:173-174): nicht angemeldet → beim Steuerbereich von Unterrahmen 1 RA-Burst (UE_RACH). Die
 * Anmeldekennung sind 16 Zufallsbit, für jeden Burst neu gezogen; gesendet als UE_RACH.rachuserid = Kennung[15:8] und
 * UE_RACH.rach_try_cnt = Kennung[7:0] (das PL überträgt beide Bytes nur, fpga_ng/rtl/hnap_tx_coder.v:23).
 * ABWEICHUNG vom Plan §4 ngm_bs.c ("rachuserid zufällig je Anmeldeserie + Versuchszähler"): mit nur 8 Zufallsbit und
 * einem Versuchszähler, der bei allen UE gleich anfängt, nahmen in mac_sim (Szenario vierzehn, C1.14) zwei UE dieselbe
 * Anmeldeantwort an und hielten dieselbe EK (Unterrahmen 188, UE 8 und 10, EK 0x0004: Kollisionen in jedem ihrer
 * UL-Schlitze). PE:173 sieht ohnehin eine zufällige Kennung vor (24 bit ab C3). Angenommen wird eine Anmeldeantwort
 * (EK 0xFFFE) genau mit der Kennung des zuletzt gesendeten Bursts. Ohne Antwort nächster Burst frühestens nach 2 Rahmen
 * (Antwortfrist) plus Zurückweichen um r Rahmen, r zufällig 0 … W − 1, W = B·2^min(v, 4), v = Zahl der Bursts dieser
 * Serie vor diesem (Festlegung der Zählung; B = 2 bis zum Systemblock in C3).
 * Nach der Anmeldung: Zusammenbau neu, angefangener UL-Rahmen verworfen (die BS hat einen neuen Empfänger).
 * Anmeldung verloren (Festlegung, ersetzt PL_ANMELDUNG_VERLOREN der alten Andockschicht): NGM_UE_VERLOREN_SF = 100
 * Unterrahmen ohne Steuerwort mit eigener EK. Die BS fragt jeden Nutzer spätestens alle max(1, N/2) ≤ 32 Unterrahmen ab
 * (ngm_plan.c); 100 sind gut drei verpasste Abfragen und liegen unter der Inaktivität der BS (200), so dass das UE sich
 * meist neu anmeldet, bevor die BS es entfernt. Abmeldung durch die BS (Steuerelement) beendet die Anmeldung ebenso.
 * Frist und RA-Sperre aus der Andockschicht (C1.15): cfg.verloren_sf ≠ 0 ersetzt NGM_UE_VERLOREN_SF (Prüfstand
 * ng/tb/c1); sp->ra_sperre = 1 unterdrückt den RA-Burst dieses Unterrahmens (LO nicht eingeschwungen oder Empfangskontext
 * steht nicht, Befund ng/funk/c0_2026-11-28) – das Zurückweichen zählt dann nicht weiter.
 * Abmeldung durch das UE (ngm_ue_abmelden): Steuerelement dreimal im UL, danach abgemeldet ohne neuen RA.
 * Zeitvorhalt: aus der Anmeldeantwort (9 bit in 1/8), dann relativ aus Nachführungs-Elementen; TIMING_ADVANCE in C1 in
 * ganzen Abtastwerten (ngm_regel_ta_abtastwerte).
 *
 * C2 (cfg.harq_en, cfg.ton_en; beide 0 = alles oben wie C1):
 *   UL mit Wiederholung (harq_en, H3): je Schlitz eines UL-Worts Prozess p = (HARQ + i) mod 8 und NDI d. Prozess unbekannt
 *     oder d ≠ gemerktes NDI → neuer Block wie oben, fertig (geweißt, mit CRC16) im Prozess abgelegt – der alte gilt als
 *     zugestellt (Spur NGM_TAG_BLK_ABGEBROCHEN = "wird nicht mehr gesendet"; ob er ankam, weiß nur die BS). Sonst der
 *     abgelegte Block noch einmal, Byte für Byte; weicht die Stufe des Worts von der des Blocks ab, wird der Schlitz nicht
 *     gesendet (Zähler). TX_DESC.rv = (0, 2, 3, 1)[RV-Index] für alle Schlitze des Worts. Mehrere UL-Worte eines
 *     Unterrahmens werden alle ausgeführt, soweit sich ihre Masken nicht überdecken (das erste gilt). Der Pufferstand
 *     steht im ersten neuen Block des Unterrahmens und zählt nach allen neuen Blöcken dieses Unterrahmens.
 *   DL-Doppel (harq_en, H7): die MAC merkt je DL-Wort Prozess und NDI jedes Schlitzes (vier Unterrahmen lang, weil das
 *     Paket von D3 nach dem Steuerbereich des Folge-Unterrahmens kommen kann) und je Prozess das NDI des zuletzt richtig
 *     gelieferten Blocks. Ein richtiger Block mit demselben NDI wird nicht noch einmal zerlegt (Zähler dl_doppelt).
 *     FESTLEGUNG über H7 hinaus: sieht das UE in einem Wort ein umgeschaltetes NDI, vergisst es "schon geliefert" für
 *     diesen Prozess. Sonst gälte nach einem Abbruch an der BS (Block B nie richtig) der übernächste Block C – er trägt
 *     wieder das NDI des gelieferten Blocks A – als Doppel und ginge verloren. Ohne
 *     gemerktes Wort wird geliefert (Zähler dl_ohne_wort; die Folgenummern schützen die Rahmen, H11). W5.prozess dient nur
 *     der Gegenprobe. H8: schaltet das NDI eines Prozesses um, dessen Block nie richtig war, zählt dl_nie_richtig
 *     (falsche Quittung oder Abbruch an der BS – das UE kann beides nicht unterscheiden).
 *   Umordnung im DL (H11): eingeschaltet bei der Anmeldung, wenn harq_en und ton_en gesetzt sind und die Anmeldeantwort
 *     nicht die Quittungsart "aus" nennt (nur dann wiederholt die BS im DL); ngm_empf_zeit je Unterrahmen mit K − 1.
 *     Nach der Anmeldung beginnt die UL-Folgenummer bei 0 (Kopf ngm_pdu.c).
 *   Töne (ton_en): Quittungsart und SR-Ton aus der Anmeldeantwort, später aus dem Element Konfiguration (sofort
 *     übernommen, H10). ngm_ue_register meldet sie für UE_TON; nicht angemeldet: Art "aus", kein SR.
 *   Anforderung (H13): sr = 1, wenn die UL-Schlange (oder die Schlange der Steuerelemente) nicht leer ist und weder in
 *     diesem noch im vorigen Unterrahmen ein UL-Wort kam; nach NGM_SR_WARTEN_SF Unterrahmen ohne UL-Wort einen
 *     Unterrahmen 0, dann wieder 1 (so entsteht für die Andockschicht eine neue Flanke, ngm_phy.h). FESTLEGUNG: sr_t1 =
 *     1, sobald das UE einen SR-Ton hat – das PL sendet den SR dann in T1, wenn es dort keine Quittung gibt und in D2/D3
 *     nichts zugeteilt ist (C2-Naht §2.3); die BS wertet jeden T1.
 *   NG_HARQ.clr (H2): harq_ruecksetzen steht nach jeder Anmeldung und nach ngm_ue_ruecksetzen (ngm_phy.h).
 *
 * C3 (cfg.ra_neu = 1; mit 0 läuft die Anmeldung von oben unverändert, auch die Folge der Zufallszüge). Regeln N2 – N7,
 * N11, N13 der C3-Naht §13; hier steht, was das UE daraus macht und was ich festgelegt habe, wo die Naht offen ist:
 *   N2 Systemblock (ngm_ue_systemblock, je Paket Typ 11 vor ngm_ue_steuer): übernommen wird ein Block mit crc_ok = 1 und
 *     verloren = 0 – B = 2^b_kode, ra_offen, bs_tx, ra_ziel, zelle, Rahmenversatz = (rahmen − Rahmen des UE) mod 256 mit
 *     Rahmen des UE = sfz des Pakets / 8. FESTLEGUNGEN: die MAC prüft den Block zusätzlich selbst (ngm_sb_pruefen:
 *     Prüfsumme und block ≠ 0) und verwirft die Zellkennung 0; beides zählt wie crc_ok = 0. Er gilt NGM_SB_GILT_RAHMEN
 *     = 16 Rahmen: im Rahmen, in dem er gelesen wurde, und in den 15 folgenden. Nennt er bei einem angemeldeten UE eine
 *     andere Zelle als die, bei der es sich angemeldet hat, gilt die Anmeldung als verloren (Zähler zellwechsel); war
 *     die Zelle bei der Anmeldung nicht bekannt (cfg.ohne_sb), wird sie mit dem ersten Systemblock gemerkt.
 *   N3 Sperre: (a) bleibt in der Andockschicht (sp->ra_sperre); (b) ohne gültigen Systemblock mit ra_offen = 1 gibt es
 *     keinen Burst (Zähler ra_gesperrt), und das Zurückweichen zählt wie bei (a) nicht weiter – außer mit cfg.ohne_sb
 *     (Prüfstand: B = NGM_RA_B = 2, keine Prüfung).
 *   N4, N5: beim Steuerbereich von DL-SF1 (sfz mod 8 = 1); aus.ra_senden mit aus.ra_ring =
 *     ngm_ra_ring(ngm_ra_block(ngm_ra_pack(Kennung, anlass))). TIMING_ADVANCE ist dabei 0, weil ngm_ue_register für ein
 *     nicht angemeldetes UE ta = 0 meldet.
 *   N6 Kennung und Serie: 24 Zufallsbit (eine gezogene 0 wird 1), gezogen beim ersten Burst einer Serie; die Serie endet
 *     mit der Anmeldung, mit dem Verlust der Anmeldung oder nach NGM_RA_SERIE_MAX = 8 Bursts (dann neue Kennung, v
 *     wieder 0). anlass = 1, wenn das UE seit dem Programmstart (ngm_ue_neu, ngm_ue_ruecksetzen) schon angemeldet war.
 *   N7 Warten und Zurückweichen: wie oben, mit B aus dem Systemblock: nächster Burst frühestens nach
 *     NGM_RA_ANTWORT_RAHMEN + r Rahmen, r gleichverteilt 0 … W − 1, W = B·2^min(v, 4), v = Bursts dieser Serie davor.
 *   N11 Antwort: angenommen wird das Element Anmeldeantwort (EK 0xFFFE) nur mit der Kennung der laufenden Serie
 *     (ra_letzte, jetzt 24 bit). Dann wie bisher EK, Zeitvorhalt aus ta8 (TIMING_ADVANCE = (ta8 + 4) >> 3,
 *     ngm_regel_ta_abtastwerte), SR-Ton, Quittungsart, HARQ-Kenntnis zurück, Kanalgüte als Erstes.
 *   ngm_ue_register meldet sb_lesen = 1 (NG_UE_ID[18]).
 *
 * C4b, Sondierung und Gruppenbefehl (C4-Naht §2.2 – §2.4, §10 RS2, RG4; das UE folgt allein dem Konfigurations-Element, das
 * ohne die Schalter der BS P = 0 und g_gilt = 0 trägt – dann geschieht hier nichts):
 *   Element: übernommen wie bisher, sofort, mit allen Feldern (auch ohne ton_en). FESTLEGUNG: Anmeldung und Ende der
 *     Anmeldung löschen Periode, Versatz, Gruppe, Platz und g_gilt (eine neue EK hat einen neuen Nutzerindex).
 *   RS2: im Lauf von DL m: angemeldet, P gültig (1, 2, 4 … 64), V < P und K_BS(m) mod P = V → ngm_ue_regs.sond = 1
 *     (sond_sfz = m). K_BS = ngm_sw_paket.k_bs, wenn sfz_gilt; sonst (m + 8·Rahmenversatz) mod 2048 aus dem letzten
 *     Systemblock (C3-Naht N2), nur solange er gilt (NGM_SB_GILT_RAHMEN) – ohne ihn keine Sondierung (Zähler sond_ohne_sb).
 *     FESTLEGUNG: im Lauf nach der eigenen Sondierung (DL m + 1, Klasse KS) misst das UE die SREF nicht für die Kanalgüte.
 *   RG4: Treffer mit Kennungsart 3 und der Kennung 0xFFF0 + eigene Gruppe (g_gilt) → tpc/ta des eigenen Platzes wie Feld F
 *     bzw. Zeitlageschritt, Stellzeitpunkt UL n + 2 (c4_vormerken; wirkt mit fein). Andere Treffer der Art 3 zählen als
 *     gw_fremd und wirken nicht. Ein Wort Format G ändert weder HARQ-Kenntnis noch Zuteilung noch letztes_wort.
 *
 * C4c "ta_dl" (cfg.ta_dl = s ∈ {0, +1, −1}, wirkt nur mit cfg.fein; s = 0: nichts von hier, Bit für Bit wie C4b).
 *   Befund (Luftprobe 2026-11-29): das Abtastraster des UE wandert gegen die BS (rund 1,5 ppm) und wird vom PL nur in ganzen
 *     Abtastwerten nachgezogen (je Rahmen neu verankert). tau8 der SREF läuft deshalb als Sägezahn über rund −4 … +4 Achtel
 *     (Periode ≈ 157 Unterrahmen, Rauschen ± 1, seltene Einzelausreißer wie −14). Die UL-Sendezeit hängt am selben Raster:
 *     die BS sah denselben Sägezahn im UL und regelte ihm mit Stellbefehlen hinterher.
 *   Abhilfe: NG_TA = ta8 − s·a, a = round(schätz − schätz_ref), begrenzt auf 0 … 8·NGM_TA_MAX; ta8 führt die BS wie bisher.
 *   Vorzeichen (s = +1): tau8 > 0 heißt "Signal zu spät gegen das Raster des UE". Steigt tau_dl, liegt das Raster des UE
 *     früher gegen das DL-Signal; die UL-Sendezeit hängt an diesem Raster, das UL geht also um dieselbe Zeit früher hinaus
 *     und kommt an der BS früher an (UL-tau der BS sinkt). Ausgleich: weniger Vorhalt, NG_TA kleiner – ta8 − (schätz − ref).
 *     Im Prüfstand mac_sim (Rastermodell, Kopf phy_ersatz.c): DL-tau8 = −8·f, wahre UL-Verspätung + 8·f, also
 *     UL = Laufzeit + 8·f − (ta8 + 8·(f − f_ref)) = Laufzeit − ta8 + 8·f_ref: der Sägezahn fällt heraus.
 *     s = −1 kehrt das um (nur Prüfschalter am Gerät).
 *   Schätzer (dl_schaetzen, je ngm_ue_steuer mit SREF; snr_db = NAN = keine SREF, und im Lauf nach der eigenen Sondierung
 *     (Klasse KS) – dann bleibt der Wert stehen). Abweichung d = tau8 − schätz:
 *     |d| ≤ 3/8: Rampe und Rauschen, schätz += d/4 (Filter 1/4; hinkt der Rampe um rund 0,15/8 nach).
 *     |d ∓ 8| ≤ 2/8: Rastersprung um ± 8/8 (Neuverankern). Übernommen mit DIESER SREF (schätz ± 8, Rest gefiltert), wenn er
 *       in der Richtung des letzten Sprungs liegt (bei gleichmäßiger Drift springt das Raster immer gleich) und der letzte
 *       Sprung mindestens NGM_DL_SPRUNG_ABSTAND Unterrahmen zurückliegt; sonst (erster Sprung, Gegenrichtung, zu kurz nach
 *       dem letzten) erst, wenn die nächste SREF ihn bestätigt (spätestens mit der zweiten SREF nach dem Sprung).
 *       Bestätigt sie ihn nicht, war der erste Wert ein Ausreißer (Zähler ta_dl_ausreisser).
 *     sonst: Einzelausreißer, verworfen (ta_dl_ausreisser). NGM_DL_NEU_N (2) verworfene Werte in Folge, die zueinander passen
 *       (± 3/8), verankern den Schätzer neu (Sprung des Rasters um mehr als einen Abtastwert, neue Synchronisation des PL).
 *     Die erste SREF setzt den Schätzwert.
 *   schätz_ref = Schätzwert im Lauf, in dem der RA-Burst ausgelöst wurde, auf dessen Kennung die Anmeldeantwort kam (die BS
 *     hat dessen Zeitlage vermessen und daraus ta8 der Anmeldung gebildet; bei der Anmeldeserie C3 der letzte Burst der
 *     Serie). Mit jeder Anmeldung neu; a gilt schon mit dem Stellzeitpunkt der Anmeldung (was sich zwischen Burst und
 *     Antwort bewegt hat, auch ein Rastersprung, geht gleich mit). Abmeldung/Verlust setzt a = 0.
 *   Stellen: a ändert sich nur, wenn schätz − ref um mehr als 10/16 Achtel neben a liegt (Schwelle gegen Flattern um eine
 *     Rundungsgrenze); dann a = round(schätz − ref) und Stellzeitpunkt = UL dieses Laufs (stell = 1, stell_sfz = sfz, wie die
 *     fälligen Befehle in c4_lauf), d. h. ein Rastersprung wirkt im Lauf der SREF, die ihn zeigt. Die Stellbefehle der BS
 *     bleiben in offen[] und werden unverändert in ihrem Lauf (DL n + 2, RZ4) in ta8 übernommen; es gibt nur das eine
 *     Register NG_TA mit einem Stellzeitpunkt. Sondierung, Töne und Daten senden mit diesem NG_TA (nichts Eigenes).
 *   Zähler: ta_dl_spruenge, ta_dl_ausreisser, ta_dl_ausgleich8 = −s·a (was zu ta8 addiert wird).
 */
#include "ngm_ue.h"
#include "ngm_dci.h"
#include "ngm_harq.h"
#include "ngm_pdu.h"
#include "ngm_regel.h"
#include "ngm_se.h"
#include "ngm_tafeln.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#define NGM_DL_RAUSCH_Q        (3 * 16)  /* ta_dl (Kopf): |d| bis 3/8 = Rampe und Rauschen (Werte in 1/16 Achtel) */
#define NGM_DL_SPRUNG_Q        (2 * 16)  /* |d ∓ 8/8| bis 2/8 = Rastersprung */
#define NGM_DL_SPRUNG_ABSTAND  16u       /* Unterrahmen: so kurz nach einem Sprung keiner ohne Bestätigung */
#define NGM_DL_NEU_N           2u        /* verworfene, zueinander passende Werte in Folge bis zum neuen Verankern.
                                          * Gerät 2026-11-30 (Luftprobe 7): das UL hängt auch bei Sprüngen um 2 – 3
                                          * Abtastwerte am Raster (hängendes Raster: mit Ausgleich 0 falsche UL-Schlitze);
                                          * mit 24 ging das UL nach jeder Rückkehr des Rasters drei Rahmen lang falsch
                                          * hinaus (je rund 100 falsche UL-Schlitze). 2 = wie ein Sprung um 8/8 gegen die
                                          * gewohnte Richtung: die zweite SREF bestätigt. */
#define NGM_DL_HYST_Q          10        /* a ändert sich erst ab 10/16 Achtel Abstand */
/* C4f, Raster aus dem PL (ngm_sw_paket.raster_gilt; Luftprobe 8: bei SREF 5 dB hielt der Schätzer Rauschen für
 * Rastersprünge – 100 statt 18 in 43 s). Die Andockschicht meldet je Paket, um wie viele Abtastwerte dt die
 * Synchronisation das Raster verschoben hat; die SREF liegt danach um −8·dt Achtel anders. Der gemeldete Schritt wird
 * sofort übernommen (das PL hat ihn getan; warten auf eine SREF, die ihn zeigt, dauerte bei Rauschen bis zu vier
 * Unterrahmen – länger, als die BS einen Sprung zurückhält, NGM_REGEL_GROB_SF). Ein Sprung der SREF ohne Meldung ist
 * Rauschen: alles außerhalb ± NGM_DL_RAUSCH_Q wird verworfen; erst NGM_DL_NEU_PL_N solche Werte in Folge, die zueinander
 * passen, verankern neu (Notanker, etwa nach einem Verlust der Synchronisation). Zähler ta_dl_blind / ta_dl_pl_vor:
 * die SREF desselben Pakets zeigte den Schritt nicht / die des Pakets davor hatte ihn schon gezeigt (Lage der Meldung
 * zur SREF, nur Messwert). */
#define NGM_DL_PL_PASST_Q      (3 * 16)
#define NGM_DL_NEU_PL_N        8u

static void sperren(ngm_ue *ue)
{
    if (ue->cfg.sperren) ue->cfg.sperren(ue->cfg.sperre_arg);
}

static void freigeben(ngm_ue *ue)
{
    if (ue->cfg.freigeben) ue->cfg.freigeben(ue->cfg.sperre_arg);
}

static uint32_t zufall(ngm_ue *ue)
{
    uint32_t x = ue->zufall;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    ue->zufall = x;
    return x;
}

/* C2: die in den UL-Prozessen gehaltenen Blöcke werden nicht mehr gesendet (Spur), die Prozesse sind wieder unbekannt */
static void ul_bloecke_ende(ngm_ue *ue)
{
    for (unsigned p = 0; p < NGM_HARQ_N; p++) {
        ngm_harq *q = &ue->harq_ul.p[p];
        if (q->zustand == NGM_HZ_WARTET && ue->cfg.spur)
            ue->cfg.spur(ue->cfg.spur_arg, q->blk_id, NGM_TAG_BLK_ABGEBROCHEN, 0);
        q->zustand = NGM_HZ_FREI;
        q->bekannt = 0;
    }
}

/* C2: Kenntnis der HARQ-Prozesse beider Richtungen und der Töne zurücksetzen (H2: nach jeder Anmeldung) */
static void c2_init(ngm_ue *ue)
{
    ue->quittungsart = NGM_QART_AUS;
    ue->sr_ton = 0;
    ue->sr_pegel = 0;
    ue->sr_seit = 0;
    ue->ul_wort_da = 0;
    ue->ul_wort_sfz = 0;
    ue->harq_rs = ue->cfg.harq_en ? 2u : 0u;                /* NG_HARQ.clr über die Andockschicht (ngm_phy.h) */
    memset(ue->dl_wort, 0, sizeof ue->dl_wort);
    memset(ue->gel_ok, 0, sizeof ue->gel_ok);
    memset(ue->gel_ndi, 0, sizeof ue->gel_ndi);
    memset(ue->w_bek, 0, sizeof ue->w_bek);
    memset(ue->w_ndi, 0, sizeof ue->w_ndi);
    memset(ue->w_ok, 0, sizeof ue->w_ok);
}

static void zustand_init(ngm_ue *ue)
{
    ue->angemeldet = 0;
    ue->ek = 0;
    ue->ta8 = 0;
    ue->pegel4 = 0;                                         /* C4 */
    ue->stell = 0;
    ue->stell_sfz = 0;
    memset(ue->offen, 0, sizeof ue->offen);
    ue->lo_schritt = 0;
    ue->mitteln = 0;
    ue->sfz_jetzt = 0;
    ue->ra_versuch = 0;
    ue->ra_letzte = 0;
    ue->ra_offen = 0;
    ue->ra_wartet = 0;
    ue->ra_naechste = 0;
    ue->ra_leise_naechste = 1;                              /* C4m */
    ue->ra_pegel_da = 0;
    ue->ra_frei_ab = 0;
    ue->letztes_wort = 0;
    ue->abmelden = 0;
    ngm_sender_init(&ue->ul);
    ngm_empf_init(&ue->dl);
    ngm_empf_init(&ue->rund);
    ngm_harq_init(&ue->harq_ul);
    ngm_se_schlange_init(&ue->se);
    ue->snr_mittel = 0.0;
    ue->snr_ok = 0;
    memset(ue->snr_verlauf, 0, sizeof ue->snr_verlauf);
    ue->snr_n = 0;
    ue->kg_gemeldet = 0.0;
    ue->kg_ok = 0;
    ue->kg_angefordert = 0;
    ue->kg_sfz = 0;
    ue->dl_verkehr_sfz = 0;
    memset(&ue->konfig, 0, sizeof ue->konfig);
    ue->konfig_ok = 0;
    ue->zerleg_kennung = 0;
    ue->zerleg_sfz = 0;
    c2_init(ue);
    ue->sb_da = 0;                                          /* C3 (Kopf): kein Systemblock gelesen, keine Serie */
    memset(&ue->sb, 0, sizeof ue->sb);
    ue->sb_sfz = 0;
    ue->rahmen_versatz = 0;
    ue->zelle_an = 0;
    ue->ra_serie = 0;
    ue->war_angemeldet = 0;
    ue->sond = 0;                                           /* C4b */
    ue->sond_da = 0;
    ue->sond_sfz = 0;
    ue->dl_da = 0;                                          /* C4c ta_dl (Kopf) */
    ue->dl_q = 0;
    ue->dl_burst_da = 0;
    ue->dl_burst_q = 0;
    ue->dl_ref_da = 0;
    ue->dl_ref_q = 0;
    ue->dl_a8 = 0;
    ue->dl_sprung_r = 0;
    ue->dl_sprung_sfz = 0;
    ue->dl_kand = 0;
    ue->dl_weg_n = 0;
    ue->dl_weg_q = 0;
    ue->dl_weg_sfz = 0;                                     /* C4f */
    ue->st.ta_dl_ausgleich8 = 0;
}

void ngm_ue_cfg_vorgabe(ngm_ue_cfg *c)
{
    memset(c, 0, sizeof *c);
    c->zufall = 0x13572468u;
}

ngm_ue *ngm_ue_neu(const ngm_ue_cfg *c)
{
    ngm_ue *ue = calloc(1, sizeof *ue);
    if (!ue) return NULL;
    if (c) ue->cfg = *c;
    else ngm_ue_cfg_vorgabe(&ue->cfg);
    ue->zufall = ue->cfg.zufall ? ue->cfg.zufall : 1u;
    zustand_init(ue);
    return ue;
}

void ngm_ue_frei(ngm_ue *ue)
{
    if (!ue) return;
    if (ue->cfg.harq_en) ul_bloecke_ende(ue);
    ngm_sender_leeren(&ue->ul, ue->cfg.spur, ue->cfg.spur_arg);   /* wartende Rahmen: Spur "verworfen" */
    free(ue);
}

void ngm_ue_ruecksetzen(ngm_ue *ue)
{
    sperren(ue);
    if (ue->cfg.harq_en) ul_bloecke_ende(ue);
    ngm_sender_leeren(&ue->ul, ue->cfg.spur, ue->cfg.spur_arg);
    zustand_init(ue);
    freigeben(ue);
}

/* ------------------------------------------------------------------------------------------------ Anmeldung */
/* C4c ta_dl (Kopf): Teilen durch 4 bzw. 16 mit Rundung, symmetrisch um 0 */
static int teil_r(int x, int n)
{
    return x >= 0 ? (x + n / 2) / n : -((-x + n / 2) / n);
}

static unsigned streuung(const ngm_ue *ue);                 /* unten (Kanalgüte) */

/* C4 (Naht §2.6, RZ4): Stellbefehl aus DL n vormerken (ta8 in 1/8, positiv = früher; d4 in 0,25 dB, positiv = leiser) */
static void c4_vormerken(ngm_ue *ue, uint32_t n, int ta8, int d4)
{
    unsigned h = n & 3u;
    if (!ue->offen[h].da) {
        ue->offen[h].da = 1;
        ue->offen[h].sfz = n;
        ue->offen[h].ta8 = 0;
        ue->offen[h].pegel4 = 0;
    }                                                       /* ein liegengebliebener älterer Platz behält sein sfz */
    ue->offen[h].ta8 += ta8;
    ue->offen[h].pegel4 += d4;
}

/* C4: am Anfang jedes Laufs (DL K) – fällige Befehle (aus DL ≤ K − 2) summieren und stellen, ab UL K */
static void c4_lauf(ngm_ue *ue, uint32_t sfz)
{
    ue->stell = 0;
    ue->lo_schritt = 0;
    ue->sfz_jetzt = sfz;
    if (!ue->cfg.fein) return;
    for (unsigned h = 0; h < 4u; h++) {
        if (!ue->offen[h].da || (int32_t)(sfz - ue->offen[h].sfz) < (int32_t)NGM_STELL_VORLAUF_SF) continue;
        ue->offen[h].da = 0;
        if (!ue->angemeldet) continue;
        ue->ta8 += ue->offen[h].ta8;
        if (ue->ta8 < 0) ue->ta8 = 0;
        if (ue->ta8 > NGM_TA_MAX * 8) ue->ta8 = NGM_TA_MAX * 8;
        ue->pegel4 += ue->offen[h].pegel4;
        if (ue->pegel4 < 0) ue->pegel4 = 0;
        if (ue->pegel4 > NGM_PEGEL_MAX) ue->pegel4 = NGM_PEGEL_MAX;
        ue->stell = 1;
        ue->stell_sfz = sfz;
    }
    if (ue->stell) ue->st.stell_geschrieben++;
    if (ue->cfg.mitteln_aus_db > ue->cfg.mitteln_ein_db && ue->snr_ok) {   /* RM1 mit Hysterese (DL-SNR des UE) */
        unsigned sp = streuung(ue);
        /* Luftprobe 5 (c), 2026-11-29: ohne die Streuungsbedingung - bei 1,2 dB SREF halbiert die Mittelung die falschen
         * Schlitze der Stufe 0 auch auf der schwankenden Strecke; mit der Bedingung schaltete sie dort nie ein. */
        (void)sp;
        if (!ue->mitteln && ue->snr_mittel < (double)ue->cfg.mitteln_ein_db) ue->mitteln = 1;
        else if (ue->mitteln && ue->snr_mittel > (double)ue->cfg.mitteln_aus_db) ue->mitteln = 0;
    }
}

/* C4b (Kopf): Plan und Gruppe gelten nur für die Anmeldung, mit der sie kamen */
static void konfig_c4_weg(ngm_ue *ue)
{
    ue->konfig.sond_periode = ue->konfig.sond_versatz = 0;
    ue->konfig.gruppe = ue->konfig.gruppe_platz = ue->konfig.g_gilt = 0;
}

static void abmelden_intern(ngm_ue *ue)
{
    konfig_c4_weg(ue);
    ue->angemeldet = 0;
    ue->ek = 0;
    ue->ta8 = 0;
    if (ue->cfg.fein) {                                     /* C4: Zeitvorhalt und Dämpfung sofort auf 0 (RA ohne Vorhalt) */
        ue->pegel4 = 0;
        memset(ue->offen, 0, sizeof ue->offen);
        ue->stell = 1;
        ue->stell_sfz = ue->sfz_jetzt;
        ue->st.stell_geschrieben++;
        ue->dl_ref_da = 0;                                  /* C4c ta_dl (Kopf): ohne Anmeldung kein Ausgleich */
        ue->dl_a8 = 0;
        ue->st.ta_dl_ausgleich8 = 0;
    }
    ue->ra_versuch = 0;
    ue->ra_offen = 0;
    ue->ra_wartet = 0;
    ue->ra_serie = 0;                                       /* C3 (N6, N13): die nächste Anmeldung ist eine neue Serie */
    ue->ra_leise_naechste = 1;                              /* C4m: die neue Anmeldung beginnt wieder leise; gestellt wird */
    ue->ra_pegel_da = 0;                                    /* beim nächsten ra_pruefen (ra_pegel_stellen) */
    ue->zelle_an = 0;
    ue->sr_pegel = 0;                                       /* C2: keine Anforderung ohne Anmeldung; die gehaltenen
                                                             * UL-Blöcke enden erst mit der nächsten Anmeldung (die eben
                                                             * gesendeten sind noch unterwegs) */
}

static void anmelden(ngm_ue *ue, const ngm_se_anmeld *a)
{
    konfig_c4_weg(ue);                                      /* C4b (Kopf) */
    ue->angemeldet = 1;
    ue->ek = a->ek;
    ue->ta8 = (int)a->ta8;
    if (ue->cfg.fein) {                                     /* C4 (Naht §2.5, RZ4, RP5): ganz stellen, ab dem nächsten UL */
        if (ue->ta8 > NGM_TA_MAX * 8) ue->ta8 = NGM_TA_MAX * 8;
        ue->pegel4 = 4 * (int)a->pegel;
        if (ue->pegel4 > NGM_PEGEL_MAX) ue->pegel4 = NGM_PEGEL_MAX;
        memset(ue->offen, 0, sizeof ue->offen);
        ue->stell = 1;
        ue->stell_sfz = ue->zerleg_sfz;                     /* C4.16: war + 1 – das erste UL nach der Anmeldung (UL n, z. B.
                                                             * der Grußrahmen) ging dann noch mit Zeitvorhalt 0 hinaus (an
                                                             * der BS tau +48/8, falsch) und füllte den Rauschring der
                                                             * Tonerkennung mit einer schlechten Referenz: RB +17 dB, H17
                                                             * verwarf danach jede Quittung. Wie TIMING_ADVANCE bis C3: gilt
                                                             * schon für UL n (ein später Stellzeitpunkt ist sofort fällig) */
        ue->st.stell_geschrieben++;
        ue->dl_ref_da = ue->dl_burst_da;                    /* C4c ta_dl (Kopf): schätz_ref = Wert beim Anmeldeburst */
        ue->dl_ref_q = ue->dl_burst_q;
        ue->dl_a8 = 0;
        if (ue->cfg.ta_dl && ue->dl_ref_da && ue->dl_da)    /* was sich seit dem Burst bewegt hat, gleich mit stellen */
            ue->dl_a8 = teil_r(ue->dl_q - ue->dl_ref_q, 16);
        ue->st.ta_dl_ausgleich8 = -(int32_t)ue->cfg.ta_dl * ue->dl_a8;
    }
    ue->letztes_wort = ue->zerleg_sfz;
    ue->ra_offen = 0;
    ue->ra_wartet = 0;
    ue->ra_versuch = 0;
    ue->ra_serie = 0;                                       /* C3 (N6): die Serie endet mit der Anmeldung */
    ue->war_angemeldet = 1;
    ue->zelle_an = (ue->cfg.ra_neu && ue->sb_da) ? ue->sb.zelle : 0u;
    ngm_empf_init(&ue->dl);
    ngm_empf_init(&ue->rund);
    ngm_sender_kopf_verwerfen(&ue->ul, ue->cfg.spur, ue->cfg.spur_arg);
    ue->kg_ok = 0;
    ue->st.anmeldungen++;
    if (ue->cfg.harq_en || ue->cfg.ton_en) {                /* C2 (Kopf): alles Gemerkte der vorigen Anmeldung weg */
        if (ue->cfg.harq_en) {
            ul_bloecke_ende(ue);
            ngm_harq_init(&ue->harq_ul);
            ngm_sender_sn_null(&ue->ul);                    /* die BS erwartet im UL die Folgenummer 0 (H11) */
        }
        c2_init(ue);
        if (ue->cfg.ton_en) {
            ue->quittungsart = (uint8_t)(a->quittungsart & 3u);
            ue->sr_ton = (uint8_t)a->sr_ton;
        }
        if (ue->cfg.harq_en && ue->cfg.ton_en && ue->quittungsart != NGM_QART_AUS) ngm_empf_umordnen(&ue->dl, 1);
    }
}

/* C3 (N2): gilt der zuletzt übernommene Systemblock im Unterrahmen sfz noch? NGM_SB_GILT_RAHMEN Rahmen ab dem, in dem
 * er gelesen wurde */
static int sb_gilt(const ngm_ue *ue, uint32_t sfz)
{
    int32_t alter = (int32_t)(sfz - ue->sb_sfz);
    return ue->sb_da && alter >= 0 && alter <= (int32_t)(NGM_SB_GILT_RAHMEN * NGM_SF_JE_RAHMEN);
}

/* C4m "ra_leise" (cfg.ra_leise mit cfg.fein und cfg.ra_neu; Luftprobe 16: ein nahes UE mit Sendeverstärker übersteuert mit
 * der vollen Leistung den Empfänger der BS und brauchte mehrere Anläufe):
 *   Die Anfragen gehen abwechselnd leise (Dämpfung NGM_RA_LEISE_DB, anlass[1] = 1) und mit voller Leistung hinaus, jede
 *   Anmeldung beginnt leise. Ein nahes UE kommt so mit der ersten Anfrage durch, ein fernes mit der zweiten; scheitert
 *   eine Anfrage aus anderem Grund, kommt die passende Leistung bei der übernächsten wieder.
 *   Die BS kennt die Dämpfung der Anfrage aus anlass[1] und trägt die ABSOLUTE Anfangsdämpfung in die Antwort ein
 *   (ngm_anfang_daempfung: Dämpfung der Anfrage + SNR − Soll, 0 … 59 dB; Feld Leistung jetzt 7 bit). Das UE stellt sie
 *   wie bisher ganz (anmelden), gleich mit welcher Leistung es inzwischen wartet.
 *   Zeitablauf: gestellt wird im Lauf von DL-SF1 (ra_pruefen), frühestens im Rahmen nach einer Anfrage (deren Burst in
 *   UL-SF0 ist dann vorbei); die nächste Anfrage folgt frühestens NGM_RA_LEISE_RUHE_RAHMEN Rahmen später, weil die grobe
 *   Stufe der Andockschicht (RP5) erst im nächsten Lauf des Rahmenreglers folgt. Eine Anfrage kostet damit mindestens 3
 *   statt 2 Rahmen. */
static int ra_leise_an(const ngm_ue *ue)
{
    return ue->cfg.fein && ue->cfg.ra_neu && ue->cfg.ra_leise;
}

static void ra_pegel_stellen(ngm_ue *ue, uint32_t sfz)
{
    const int soll4 = ue->ra_leise_naechste ? 4 * (int)NGM_RA_LEISE_DB : 0;
    if (ue->ra_pegel_da && ue->pegel4 == soll4) return;
    ue->pegel4 = soll4;
    memset(ue->offen, 0, sizeof ue->offen);
    if (!ue->stell) ue->st.stell_geschrieben++;
    ue->stell = 1;
    ue->stell_sfz = sfz;
    ue->ra_pegel_da = 1;
    ue->ra_frei_ab = sfz + NGM_SF_JE_RAHMEN * NGM_RA_LEISE_RUHE_RAHMEN;
}

/* C3 (N3 b, N5 – N7; Kopf): RA-Burst der neuen Anmeldung mit der Anfrage */
static void ra_burst_c3(ngm_ue *ue, uint32_t sfz, ngm_ue_sendung *aus)
{
    unsigned b = NGM_RA_B;
    if (!ue->cfg.ohne_sb) {
        if (!sb_gilt(ue, sfz) || !ue->sb.ra_offen) {        /* N3 b: kein gültiger Systemblock mit ra_offen = 1 */
            ue->st.ra_gesperrt++;
            return;                                         /* das Zurückweichen zählt nicht weiter (N7) */
        }
        b = 1u << (ue->sb.b_kode & 3u);                     /* N2: Rückzugsfaktor B = 1, 2, 4, 8 */
    }
    if (ue->ra_serie == 0u || ue->ra_serie >= NGM_RA_SERIE_MAX) {   /* N6: neue Serie – neue Kennung, v wieder 0 */
        uint32_t k = (zufall(ue) >> 8) & NGM_KENNUNG24_MAX;
        ue->ra_letzte = k ? k : 1u;                         /* nie 0 (C3-Naht §0 Nr. 20) */
        ue->ra_serie = 0;
        ue->ra_versuch = 0;
        ue->st.ra_serien++;
    }
    aus->ra_senden = 1;
    ue->dl_burst_da = ue->dl_da;                            /* C4c ta_dl (Kopf): DL-Zeitlage beim Burst */
    ue->dl_burst_q = ue->dl_q;
    const unsigned leise = (ra_leise_an(ue) && ue->pegel4 == 4 * (int)NGM_RA_LEISE_DB) ? 1u : 0u;   /* C4m: wie gestellt */
    (void)ngm_ra_ring(ngm_ra_block(ngm_ra_pack(ue->ra_letzte, (ue->war_angemeldet ? 1u : 0u) | (leise << 1))),
                      aus->ra_ring);                        /* N5; C4m: anlass[1] = leise */
    if (ra_leise_an(ue)) {
        ue->ra_leise_naechste = leise ? 0u : 1u;            /* abwechselnd; gestellt im nächsten Rahmen (ra_pruefen) */
        if (leise) ue->st.ra_leise++;
    }
    ue->ra_offen = 1;
    unsigned v = (ue->ra_versuch < 4u) ? ue->ra_versuch : 4u;
    unsigned w = b << v;                                    /* N7: W = B·2^min(v, 4) */
    unsigned r = zufall(ue) % w;
    ue->ra_naechste = sfz + NGM_SF_JE_RAHMEN * (NGM_RA_ANTWORT_RAHMEN + r);
    ue->ra_wartet = 1;
    ue->ra_versuch = (uint8_t)(ue->ra_versuch + 1u);
    ue->ra_serie = (uint8_t)(ue->ra_serie + 1u);
    ue->st.ra_gesendet++;
}

static void ra_pruefen(ngm_ue *ue, uint32_t sfz, ngm_ue_sendung *aus)
{
    if (ue->abmelden || sfz % NGM_SF_JE_RAHMEN != 1u) return;
    if (ra_leise_an(ue)) {                                  /* C4m: Leistung der nächsten Anfrage, dann Ruhe (Kopf) */
        ra_pegel_stellen(ue, sfz);
        if ((int32_t)(sfz - ue->ra_frei_ab) < 0) return;
    }
    if (ue->ra_wartet && (int32_t)(sfz - ue->ra_naechste) < 0) return;
    if (ue->cfg.ra_neu) {                                   /* C3: neue Anmeldung (Kopf) */
        ra_burst_c3(ue, sfz, aus);
        return;
    }
    ue->ra_letzte = (uint16_t)(zufall(ue) >> 16);          /* 16 Zufallsbit je Burst (Kopf) */
    aus->ra_senden = 1;                                     /* C3.20: ohne ra_kennung/ra_versuch (alter Burst entfällt) */
    ue->dl_burst_da = ue->dl_da;                            /* C4c ta_dl (Kopf) */
    ue->dl_burst_q = ue->dl_q;
    ue->ra_offen = 1;
    unsigned v = (ue->ra_versuch < 4u) ? ue->ra_versuch : 4u;
    unsigned w = NGM_RA_B << v;
    unsigned r = zufall(ue) % w;
    ue->ra_naechste = sfz + NGM_SF_JE_RAHMEN * (NGM_RA_ANTWORT_RAHMEN + r);
    ue->ra_wartet = 1;
    ue->ra_versuch = (uint8_t)(ue->ra_versuch + 1u);
    ue->st.ra_gesendet++;
}

/* ------------------------------------------------------------------------------------------------ Kanalgüte */
static void kanal_messen(ngm_ue *ue, double snr)
{
    if (isnan(snr)) return;
    ue->snr_verlauf[ue->snr_n % 8u] = snr;
    ue->snr_n++;
    ue->snr_mittel = ue->snr_ok ? ue->snr_mittel + (snr - ue->snr_mittel) * 0.25 : snr;
    ue->snr_ok = 1;
}

static unsigned streuung(const ngm_ue *ue)
{
    unsigned n = ue->snr_n < 8u ? ue->snr_n : 8u;
    if (n < 2u) return 0u;
    double lo = ue->snr_verlauf[0], hi = ue->snr_verlauf[0];
    for (unsigned i = 1; i < n; i++) {
        if (ue->snr_verlauf[i] < lo) lo = ue->snr_verlauf[i];
        if (ue->snr_verlauf[i] > hi) hi = ue->snr_verlauf[i];
    }
    double s = hi - lo;
    return s < 1.0 ? 0u : (s < 2.0 ? 1u : (s < 4.0 ? 2u : 3u));
}

static int kg_faellig(const ngm_ue *ue, uint32_t sfz)
{
    if (!ue->snr_ok) return 0;
    if (!ue->kg_ok || ue->kg_angefordert) return 1;
    if (fabs(ue->snr_mittel - ue->kg_gemeldet) >= 1.0) return 1;
    return (int32_t)(sfz - ue->kg_sfz) >= 16 && (int32_t)(sfz - ue->dl_verkehr_sfz) < 16;
}

/* ------------------------------------------------------------------------------------------------ UL */
static void ul_bauen(ngm_ue *ue, uint32_t sfz, const ngm_sw *d, ngm_ue_sendung *aus)
{
    if (d->stufe >= NGM_STUFEN || !(d->maske & 15u)) {
        ue->st.stufe_ungueltig++;
        return;
    }
    unsigned tbs = ngm_tbs_bytes(d->stufe);
    ngm_bau bau[NGM_SCHLITZE];
    memset(bau, 0, sizeof bau);
    int puffer_lage = -1;
    unsigned puffer_k = 0, i = 0;
    int erster = 1;
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
        if (!((d->maske >> k) & 1u)) continue;
        ngm_ul_block *b = &aus->ul[k];
        b->gueltig = 1;
        b->stufe = d->stufe;
        b->rv = 0;
        b->len = (uint16_t)tbs;
        b->blk_id = NGM_BLK_ID(sfz, NGM_UL, k);
        ngm_bau_start(&bau[k], b->daten, tbs);
        if (erster) {
            uint8_t z = 0;
            puffer_lage = ngm_bau_se(&bau[k], NGM_SE_PUFFER, &z, 1);
            puffer_k = k;
            if (kg_faellig(ue, sfz)) {
                uint8_t c = ngm_se_kanal_kode(ue->snr_mittel, streuung(ue));
                if (ngm_bau_se(&bau[k], NGM_SE_KANAL, &c, 1) >= 0) {
                    ue->kg_gemeldet = ue->snr_mittel;
                    ue->kg_ok = 1;
                    ue->kg_sfz = sfz;
                    ue->kg_angefordert = 0;
                    ue->st.kg_meldungen++;
                }
            }
            erster = 0;
        }
        ngm_se_einbauen(&ue->se, &bau[k]);
        ngm_bau_daten(&bau[k], &ue->ul, b->blk_id, ue->cfg.spur, ue->cfg.spur_arg);
    }
    ngm_se_runde_ende(&ue->se);
    if (puffer_lage >= 0) aus->ul[puffer_k].daten[puffer_lage] = ngm_se_puffer_kode(ngm_sender_bedarf(&ue->ul));
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
        if (!aus->ul[k].gueltig) continue;
        ngm_bau_ende(&bau[k]);
        unsigned p = (d->harq + i) % NGM_HARQ_N;
        ngm_harq_belegen(&ue->harq_ul, p, (d->ndi >> k) & 1u, sfz, d->stufe, aus->ul[k].daten, tbs);
        ngm_harq_fertig(&ue->harq_ul, p);                  /* C1: keine Wiederholung */
        i++;
        ue->st.ul_bloecke++;
        ue->st.ul_bloecke_stufe[d->stufe]++;
    }
}

/* C2 (H3): die UL-Worte eines Unterrahmens mit Wiederholung */
typedef struct {
    ngm_bau  bau[NGM_SCHLITZE];
    uint8_t  neu[NGM_SCHLITZE];           /* der Schlitz trägt einen neu gebauten, noch nicht abgeschlossenen Block */
    uint8_t  prozess[NGM_SCHLITZE];
    int      puffer_lage;                 /* Lage des Pufferstands im Block des Schlitzes puffer_k oder −1 */
    unsigned puffer_k;
    unsigned maske;                       /* von den Worten dieses Unterrahmens schon belegte Schlitze */
} ul_lauf;

static void ul_wort_c2(ngm_ue *ue, uint32_t sfz, const ngm_sw *d, ngm_ue_sendung *aus, ul_lauf *L)
{
    if (d->stufe >= NGM_STUFEN || !(d->maske & 15u)) {
        ue->st.stufe_ungueltig++;
        return;
    }
    if (d->maske & L->maske) {                              /* H3: überdeckte Maske – das erste Wort gilt */
        ue->st.ul_worte_ueberdeckt++;
        return;
    }
    L->maske |= d->maske;
    unsigned tbs = ngm_tbs_bytes(d->stufe), i = 0;
    uint8_t rv = NGM_RV_WERT[d->rv & 3u];                   /* die RV steht im Wort (C2-Naht §0 Nr. 3) */
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
        if (!((d->maske >> k) & 1u)) continue;
        unsigned p = ((unsigned)d->harq + i) % NGM_HARQ_N, ndi = ((unsigned)d->ndi >> k) & 1u;
        ngm_harq *q = &ue->harq_ul.p[p];
        ngm_ul_block *b = &aus->ul[k];
        i++;
        if (q->bekannt && q->ndi == ndi) {                  /* gemerktes NDI: den abgelegten Block noch einmal senden */
            if (q->stufe != d->stufe || q->zustand != NGM_HZ_WARTET) {
                ue->st.ul_stufe_abweichung++;               /* die Stufe einer Wiederholung ist die des Blocks */
                continue;
            }
            b->gueltig = 1;
            b->stufe = q->stufe;
            b->rv = rv;
            b->len = q->len;
            b->blk_id = q->blk_id;
            memcpy(b->daten, q->block, q->len);
            if (q->versuche < 255u) q->versuche++;
            q->sfz = sfz;
            ue->harq_ul.wiederholt++;
            ue->st.ul_wdh++;
            ue->st.ul_bloecke++;
            ue->st.ul_bloecke_stufe[d->stufe]++;
            continue;
        }
        /* neuer Block; der alte dieses Prozesses gilt als zugestellt und wird nicht mehr gesendet */
        if (q->zustand == NGM_HZ_WARTET && ue->cfg.spur)
            ue->cfg.spur(ue->cfg.spur_arg, q->blk_id, NGM_TAG_BLK_ABGEBROCHEN, 0);
        q->zustand = NGM_HZ_FREI;
        q->bekannt = 1;
        q->ndi = (uint8_t)ndi;
        b->gueltig = 1;
        b->stufe = d->stufe;
        b->rv = rv;
        b->len = (uint16_t)tbs;
        b->blk_id = NGM_BLK_ID(sfz, NGM_UL, k);
        ngm_bau_start(&L->bau[k], b->daten, tbs);
        L->neu[k] = 1;
        L->prozess[k] = (uint8_t)p;
        if (L->puffer_lage < 0) {                           /* erster neuer Block des Unterrahmens */
            uint8_t z = 0;
            L->puffer_lage = ngm_bau_se(&L->bau[k], NGM_SE_PUFFER, &z, 1);
            L->puffer_k = k;
            if (kg_faellig(ue, sfz)) {
                uint8_t c = ngm_se_kanal_kode(ue->snr_mittel, streuung(ue));
                if (ngm_bau_se(&L->bau[k], NGM_SE_KANAL, &c, 1) >= 0) {
                    ue->kg_gemeldet = ue->snr_mittel;
                    ue->kg_ok = 1;
                    ue->kg_sfz = sfz;
                    ue->kg_angefordert = 0;
                    ue->st.kg_meldungen++;
                }
            }
        }
        ngm_se_einbauen(&ue->se, &L->bau[k]);
        ngm_bau_daten(&L->bau[k], &ue->ul, b->blk_id, ue->cfg.spur, ue->cfg.spur_arg);
    }
}

/* C2: nach allen UL-Worten des Unterrahmens: Pufferstand eintragen, neue Blöcke abschließen und im Prozess ablegen */
static void ul_abschluss(ngm_ue *ue, uint32_t sfz, ngm_ue_sendung *aus, ul_lauf *L)
{
    ngm_se_runde_ende(&ue->se);
    if (L->puffer_lage >= 0)
        aus->ul[L->puffer_k].daten[L->puffer_lage] = ngm_se_puffer_kode(ngm_sender_bedarf(&ue->ul));
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
        if (!L->neu[k]) continue;
        ngm_harq *q = &ue->harq_ul.p[L->prozess[k] % NGM_HARQ_N];
        const ngm_ul_block *b = &aus->ul[k];
        ngm_bau_ende(&L->bau[k]);                           /* Füllung, Weißung, CRC16: gehören zum Block (ngm_pdu.c) */
        q->stufe = b->stufe;
        q->len = b->len;
        q->sfz = sfz;
        q->sfz_erst = sfz;
        q->versuche = 1;
        q->blk_id = b->blk_id;
        memcpy(q->block, b->daten, b->len);
        q->zustand = NGM_HZ_WARTET;                         /* hier: der Prozess hält einen Block */
        ue->harq_ul.neu++;
        ue->st.ul_neu++;
        ue->st.ul_bloecke++;
        if (b->stufe < NGM_STUFEN) ue->st.ul_bloecke_stufe[b->stufe]++;
    }
}

/* C2 (H7, H8): Prozess und NDI je Schlitz eines DL-Worts merken */
static void dl_wort_merken(ngm_ue *ue, uint32_t sfz, const ngm_sw *d)
{
    unsigned h = sfz & 3u, i = 0;
    if (!ue->dl_wort[h].da || ue->dl_wort[h].sfz != sfz) {
        memset(&ue->dl_wort[h], 0, sizeof ue->dl_wort[h]);
        ue->dl_wort[h].sfz = sfz;
        ue->dl_wort[h].da = 1;
    }
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
        if (!((d->maske >> k) & 1u)) continue;
        unsigned p = ((unsigned)d->harq + i) % NGM_HARQ_N, ndi = ((unsigned)d->ndi >> k) & 1u;
        i++;
        if (ue->dl_wort[h].gueltig[k]) continue;            /* zwei Worte für denselben Schlitz: das erste gilt */
        ue->dl_wort[h].gueltig[k] = 1;
        ue->dl_wort[h].prozess[k] = (uint8_t)p;
        ue->dl_wort[h].ndi[k] = (uint8_t)ndi;
        if (ue->w_bek[p] && ue->w_ndi[p] == ndi) continue;  /* derselbe Block noch einmal */
        if (ue->w_bek[p] && !ue->w_ok[p]) ue->st.dl_nie_richtig++;   /* H8 */
        ue->w_bek[p] = 1;                                   /* umgeschaltetes NDI: ein neuer Block in diesem Prozess */
        ue->w_ndi[p] = (uint8_t)ndi;
        ue->w_ok[p] = 0;
        ue->gel_ok[p] = 0;                                  /* "schon geliefert" gilt nur für den Block davor (Kopf) */
    }
}

/* C2 (H13): Pegel der Anforderung nach den Worten dieses Unterrahmens */
static void sr_lauf(ngm_ue *ue, uint32_t sfz, int ul_wort)
{
    if (ul_wort) {
        ue->ul_wort_sfz = sfz;
        ue->ul_wort_da = 1;
    }
    int ton = ue->angemeldet && ue->sr_ton >= NGM_SR_TON_MIN && ue->sr_ton <= NGM_SR_TON_MAX;
    int bedarf = ton && (ngm_sender_bedarf(&ue->ul) > 0u || ue->se.zahl > 0u);
    int hatte = ue->ul_wort_da && (int32_t)(sfz - ue->ul_wort_sfz) <= 1;
    if (!bedarf || hatte) {
        ue->sr_pegel = 0;
        return;
    }
    if (!ue->sr_pegel) {
        ue->sr_pegel = 1;                                   /* Anforderung: UE_TON.sr über die Andockschicht */
        ue->sr_seit = sfz;
        ue->st.sr_gesetzt++;
        return;
    }
    if ((int32_t)(sfz - ue->sr_seit) >= (int32_t)NGM_SR_WARTEN_SF) ue->sr_pegel = 0;   /* 0, im nächsten wieder 1 */
}

static void ue_rahmen(void *arg, const uint8_t *d, unsigned n);    /* unten (DL) */

/* C4b (RS2; Kopf): Sondierung in UL sfz? */
static void sond_lauf(ngm_ue *ue, const ngm_sw_paket *sp)
{
    const unsigned p = ue->konfig.sond_periode, v = ue->konfig.sond_versatz;
    uint32_t k;
    if (!ue->angemeldet || !ngm_sond_faellig(v, p, v)) return;   /* P ungültig oder V >= P: keine Sondierung */
    if (sp->sfz_gilt) {
        k = sp->k_bs;
    } else if (ue->cfg.ra_neu && sb_gilt(ue, sp->sfz)) {
        k = sp->sfz + NGM_SF_JE_RAHMEN * (uint32_t)ue->rahmen_versatz;
    } else {
        ue->st.sond_ohne_sb++;
        return;
    }
    if (!ngm_sond_faellig(k % NGM_K_BS_UMLAUF, p, v)) return;
    ue->sond = 1;
    ue->sond_da = 1;
    ue->sond_sfz = sp->sfz;
    ue->st.sond_gesendet++;
}

/* C4b (RG4; Kopf): Treffer Format G */
static void gruppe_treffer(ngm_ue *ue, uint32_t sfz, const ngm_treffer *t)
{
    const unsigned g = ue->konfig.gruppe, i = ue->konfig.gruppe_platz & 3u;
    if (!ue->angemeldet || !ue->konfig.g_gilt || g >= NGM_GRUPPEN || ngm_dci_kennung(t->block) != ngm_gruppe_kennung(g)) {
        ue->st.gw_fremd++;
        return;
    }
    ngm_gw gw;
    ngm_gw_unpack(ngm_dci_nutz(t->block), &gw);
    ue->st.gw_treffer++;
    if (ue->cfg.fein && (gw.tpc[i] != 1u || gw.ta[i] != 0)) c4_vormerken(ue, sfz, gw.ta[i], -4 * ngm_tpc_db(gw.tpc[i]));
}

/* C4c ta_dl (Kopf): Schätzer der DL-Zeitlage aus tau8 der SREF dieses Laufs */
static void dl_schaetzen(ngm_ue *ue, uint32_t sfz, int tau8)
{
    const int x = 16 * tau8;
    if (!ue->dl_da) {
        ue->dl_q = x;
        ue->dl_da = 1;
        return;
    }
    const int d = x - ue->dl_q, r = d > 0 ? 1 : -1;
    if (abs(d) <= NGM_DL_RAUSCH_Q) {                        /* Rampe und Rauschen */
        if (ue->dl_kand) ue->st.ta_dl_ausreisser++;         /* der Kandidat davor war ein Ausreißer */
        ue->dl_kand = 0;
        ue->dl_weg_n = 0;
        ue->dl_q += teil_r(d, 4);
        return;
    }
    if (abs(d - r * 128) <= NGM_DL_SPRUNG_Q) {              /* Rastersprung um r · 8/8? */
        const int gewohnt = r == ue->dl_sprung_r && (uint32_t)(sfz - ue->dl_sprung_sfz) >= NGM_DL_SPRUNG_ABSTAND;
        if (gewohnt || ue->dl_kand == r) {
            ue->dl_q += r * 128 + teil_r(d - r * 128, 4);
            ue->dl_sprung_r = (int8_t)r;
            ue->dl_sprung_sfz = sfz;
            ue->dl_kand = 0;
            ue->dl_weg_n = 0;
            ue->st.ta_dl_spruenge++;
            return;
        }
        if (ue->dl_kand) ue->st.ta_dl_ausreisser++;         /* Kandidat der Gegenrichtung: der vorige war falsch */
        ue->dl_kand = (int8_t)r;                            /* warten auf die nächste SREF */
        ue->dl_weg_n = 0;
        return;
    }
    if (ue->dl_kand) ue->st.ta_dl_ausreisser++;
    ue->dl_kand = 0;
    ue->st.ta_dl_ausreisser++;                              /* Einzelausreißer: verworfen */
    if (ue->dl_weg_n && abs(x - ue->dl_weg_q) <= NGM_DL_RAUSCH_Q) ue->dl_weg_n++;
    else ue->dl_weg_n = 1;
    ue->dl_weg_q = x;
    if (ue->dl_weg_n >= NGM_DL_NEU_N) {                     /* kein Ausreißer, eine echte Verschiebung: neu verankern */
        ue->dl_q = x;
        ue->dl_weg_n = 0;
    }
}

/* C4f (Kopf bei NGM_DL_PL_PASST_Q): Schätzer mit den Rasterschritten aus dem PL; mit = 1: tau8 ist eine gültige SREF,
 * dt = gemeldeter Schritt des Rasters seit dem vorigen Paket in Abtastwerten */
static void dl_schaetzen_pl(ngm_ue *ue, uint32_t sfz, int tau8, int mit, int dt)
{
    const int x = 16 * tau8;
    if (!ue->dl_da) {
        if (!mit) return;
        ue->dl_q = x;                                       /* erster Wert: gilt schon für das Raster nach dem Schritt */
        ue->dl_da = 1;
        ue->dl_weg_n = 0;
        return;
    }
    if (dt) {
        const int s = -128 * dt;                            /* Raster um dt früher: die SREF liegt 8/8 je Abtastwert später */
        ue->st.ta_dl_pl++;
        ue->st.ta_dl_spruenge++;
        if (mit && abs(x - ue->dl_q - s) > NGM_DL_PL_PASST_Q) {
            ue->st.ta_dl_blind++;
            if (ue->dl_weg_n && ue->dl_weg_sfz == sfz - 1u && abs(ue->dl_weg_q - ue->dl_q - s) <= NGM_DL_PL_PASST_Q)
                ue->st.ta_dl_pl_vor++;
        }
        ue->dl_q += s;
        ue->dl_weg_n = 0;
    }
    if (!mit) return;
    const int d = x - ue->dl_q;
    if (abs(d) <= NGM_DL_RAUSCH_Q) {                        /* Rampe und Rauschen */
        ue->dl_weg_n = 0;
        ue->dl_q += teil_r(d, 4);
        return;
    }
    ue->st.ta_dl_ausreisser++;                              /* ohne Meldung des PL ist ein Sprung der SREF Rauschen */
    if (ue->dl_weg_n && abs(x - ue->dl_weg_q) <= NGM_DL_RAUSCH_Q) ue->dl_weg_n++;
    else ue->dl_weg_n = 1;
    ue->dl_weg_q = x;
    ue->dl_weg_sfz = sfz;
    if (ue->dl_weg_n >= NGM_DL_NEU_PL_N) {                  /* Notanker */
        ue->dl_q = x;
        ue->dl_weg_n = 0;
    }
}

/* C4c ta_dl (Kopf): Schätzer nachführen, Ausgleich a neu bestimmen, bei Änderung stellen ab UL sfz */
static void dl_lauf(ngm_ue *ue, const ngm_sw_paket *sp, int ks)
{
    if (!ue->cfg.fein || !ue->cfg.ta_dl) return;
    if (sp->raster_gilt) {                                  /* C4f: Rasterschritte kommen aus dem PL */
        dl_schaetzen_pl(ue, sp->sfz, sp->tau8, !ks && !isnan(sp->snr_db), (int)sp->raster_dt);
    } else if (!ks && !isnan(sp->snr_db)) dl_schaetzen(ue, sp->sfz, sp->tau8);
    if (!ue->angemeldet || !ue->dl_da) return;
    if (!ue->dl_ref_da) {                                   /* Anmeldung ohne Schätzwert beim Burst: ab jetzt */
        ue->dl_ref_q = ue->dl_q;
        ue->dl_ref_da = 1;
    }
    const int v = ue->dl_q - ue->dl_ref_q;
    if (abs(v - 16 * ue->dl_a8) <= NGM_DL_HYST_Q) return;
    const int a = teil_r(v, 16);
    if (a == ue->dl_a8) return;
    ue->dl_a8 = a;
    ue->st.ta_dl_ausgleich8 = -(int32_t)ue->cfg.ta_dl * a;
    if (!ue->stell) {                                       /* sonst stellt c4_lauf schon in diesem Lauf (stell_sfz = sfz) */
        ue->stell = 1;
        ue->stell_sfz = sp->sfz;
        ue->st.stell_geschrieben++;
    }
}

void ngm_ue_steuer(ngm_ue *ue, const ngm_sw_paket *sp, ngm_ue_sendung *aus)
{
    sperren(ue);
    uint32_t sfz = sp->sfz;
    aus->sfz = sfz;
    aus->ra_senden = 0;                                     /* C3.20: ohne ra_kennung/ra_versuch */
    memset(aus->ra_ring, 0, sizeof aus->ra_ring);           /* C3: gilt nur mit ra_senden (ra_burst_c3) */
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) aus->ul[k].gueltig = 0;
    ue->st.steuer++;
    c4_lauf(ue, sfz);                                       /* C4: Stellzeitpunkt (vor dem Lesen der neuen Worte) */
    dl_lauf(ue, sp, ue->sond_da && sfz - ue->sond_sfz == 1u);   /* C4c ta_dl (Kopf); ohne cfg.ta_dl nichts */
    ue->sond = 0;                                           /* C4b: neu je Lauf */
    if (!(ue->sond_da && sfz - ue->sond_sfz == 1u))         /* C4b: nach der eigenen Sondierung keine SREF (Kopf) */
        kanal_messen(ue, sp->snr_db);
    if (ue->harq_rs) ue->harq_rs--;
    if (ue->dl.umordnen && ue->dl.abl_n) {                  /* C2: Frist der Umordnung (H11, Kopf ngm_pdu.c) */
        uint64_t vor_v = ue->dl.rahmen_verworfen, vor_s = ue->dl.seg_verloren, vor_f = ue->dl.frist_abgelaufen;
        ue->zerleg_kennung = ue->ek;
        ngm_empf_zeit(&ue->dl, sfz - 1u, ue_rahmen, ue);
        ue->st.rahmen_dl_verworfen += ue->dl.rahmen_verworfen - vor_v;
        ue->st.seg_dl_verloren += ue->dl.seg_verloren - vor_s;
        ue->st.dl_umordnen_frist += ue->dl.frist_abgelaufen - vor_f;
    }
    int ul_gebaut = 0, ul_wort = 0;
    ul_lauf L;
    memset(&L, 0, sizeof L);
    L.puffer_lage = -1;
    for (unsigned i = 0; i < sp->n && i < NGM_TREFFER_MAX; i++) {
        const ngm_treffer *t = &sp->t[i];
        if (t->art == NGM_KA_RUND) {
            ue->st.treffer_rund++;
            continue;
        }
        if (t->art == NGM_KA_ANMELD) {
            ue->st.treffer_anmeld++;
            continue;
        }
        if (t->art == NGM_KA_GRUPPE) {                      /* C4b (RG4) */
            gruppe_treffer(ue, sfz, t);
            continue;
        }
        if (t->art != NGM_KA_EK || !ue->angemeldet || ngm_dci_kennung(t->block) != ue->ek) continue;
        ue->st.treffer_ek++;
        ngm_sw d;
        ngm_dci_unpack(ngm_dci_nutz(t->block), &d);
        ue->letztes_wort = sfz;
        if (d.r) {
            ue->st.worte_ul++;
            ul_wort = 1;
            if (ue->cfg.fein && d.f != 1u) c4_vormerken(ue, sfz, 0, -4 * ngm_tpc_db(d.f));   /* C4 (RP2, RP4) */
            if (ue->cfg.harq_en) {
                ul_wort_c2(ue, sfz, &d, aus, &L);
            } else if (!ul_gebaut) {
                ul_bauen(ue, sfz, &d, aus);
                ul_gebaut = 1;
            }
        } else {
            ue->st.worte_dl++;
            ue->dl_verkehr_sfz = sfz;
            if (d.f & 1u) ue->kg_angefordert = 1;
            if (ue->cfg.harq_en) dl_wort_merken(ue, sfz, &d);
        }
    }
    if (ue->cfg.harq_en) ul_abschluss(ue, sfz, aus, &L);
    {
        uint32_t frist = ue->cfg.verloren_sf ? ue->cfg.verloren_sf : NGM_UE_VERLOREN_SF;   /* C1.15: cfg (Prüfstand) */
        if (ue->angemeldet && (int32_t)(sfz - ue->letztes_wort) > (int32_t)frist) {
            ue->st.anmeldung_verloren++;
            abmelden_intern(ue);
        }
    }
    if (ue->abmelden && ue->angemeldet && !ngm_se_wartet(&ue->se, NGM_SE_ABMELD)) {
        abmelden_intern(ue);                                /* Abmeldung dreimal gesendet */
        ue->st.abmeldungen++;
    }
    if (ue->cfg.ton_en) sr_lauf(ue, sfz, ul_wort);
    if (!ue->angemeldet && !sp->ra_sperre) ra_pruefen(ue, sfz, aus);   /* ra_sperre: Andockschicht, ngm_phy.h */
    sond_lauf(ue, sp);                                      /* C4b (RS2) */
    freigeben(ue);
}

/* C3 (C3-Naht §13 N2; Kopf): Paket 0xA7 Typ 11, vor ngm_ue_steuer desselben Laufs */
void ngm_ue_systemblock(ngm_ue *ue, const ngm_sb_paket *s)
{
    ngm_sb neu;
    sperren(ue);
    if (!ue->cfg.ra_neu) {                                  /* alte Anmeldung: der Systemblock wird nicht gelesen */
        freigeben(ue);
        return;
    }
    if (s->verloren) {                                      /* auch "nicht hörbar" (verloren = 5) */
        ue->st.sb_verloren++;
        freigeben(ue);
        return;
    }
    memset(&neu, 0, sizeof neu);
    if (s->crc_ok && ngm_sb_pruefen(s->block)) ngm_sb_unpack(ngm_sb_nutz(s->block), &neu);
    if (neu.zelle == 0u) {                                  /* crc_ok = 0, Block aus lauter Nullen oder Zelle 0 (Kopf) */
        ue->st.sb_falsch++;
        freigeben(ue);
        return;
    }
    ue->sb = neu;
    ue->sb_da = 1;
    ue->sb_sfz = s->sfz;
    ue->rahmen_versatz = (uint8_t)((unsigned)neu.rahmen - (unsigned)((s->sfz >> 3) & 0xFFu));
    ue->st.sb_gelesen++;
    if (ue->angemeldet && ue->zelle_an && neu.zelle != ue->zelle_an) {   /* N2 (F): eine andere BS */
        ue->st.zellwechsel++;
        ue->st.anmeldung_verloren++;
        abmelden_intern(ue);
    } else if (ue->angemeldet && !ue->zelle_an) {
        ue->zelle_an = neu.zelle;                           /* bei der Anmeldung nicht bekannt (cfg.ohne_sb) */
    }
    freigeben(ue);
}

void ngm_ue_sendung_verworfen(ngm_ue *ue, uint32_t sfz)
{
    (void)sfz;
    sperren(ue);
    ue->st.sendungen_verworfen++;                           /* die Blöcke sind verloren; die BS sieht leere Schlitze */
    freigeben(ue);
}

/* ------------------------------------------------------------------------------------------------ DL */
static void ue_se(void *arg, unsigned art, const uint8_t *d, unsigned n)
{
    ngm_ue *ue = arg;
    int eigen = ue->angemeldet && ue->zerleg_kennung == ue->ek;
    (void)n;
    switch (art) {
    case NGM_SE_ANMELD:
        if (ue->zerleg_kennung == NGM_EK_ANMELD && !ue->angemeldet && ue->ra_offen && !ue->abmelden) {
            ngm_se_anmeld a;
            ngm_se_anmeld_lesen(d, &a);
            if (a.kennung == ue->ra_letzte && a.ek >= NGM_EK_MIN && a.ek <= NGM_EK_MAX) anmelden(ue, &a);
        }
        break;
    case NGM_SE_NACHF:
        if (eigen) {
            ngm_se_nachf x;
            ngm_se_nachf_lesen(d, &x);
            if (ue->cfg.fein) {                             /* C4: gilt ab UL n + 2 (Naht §2.6); Frequenz sofort (RF3) */
                c4_vormerken(ue, ue->zerleg_sfz, x.ta8, -2 * x.pegel);
                ue->lo_schritt += x.freq;
                ue->st.nachfuehrungen++;
                break;
            }
            ue->ta8 += x.ta8;
            if (ue->ta8 < 0) ue->ta8 = 0;
            if (ue->ta8 > NGM_TA_MAX * 8) ue->ta8 = NGM_TA_MAX * 8;
            ue->st.nachfuehrungen++;
        }
        break;
    case NGM_SE_KONFIG:
        if (eigen) {
            ngm_se_konfig_lesen(d, &ue->konfig);
            ue->konfig_ok = 1;
            if (ue->cfg.ton_en) {                           /* C2 (H10): neue Quittungsart sofort, UE_TON über ngm_ue_register */
                ue->quittungsart = (uint8_t)(ue->konfig.quittungsart & 3u);
                ue->sr_ton = (uint8_t)ue->konfig.sr_ton;
                ue->st.konfig++;
            }
        }
        break;
    case NGM_SE_ABMELD:
        if (eigen) {
            abmelden_intern(ue);
            ue->st.abmeldungen++;
        }
        break;
    default:
        ue->st.se_fehler++;
        break;
    }
}

static void ue_rahmen(void *arg, const uint8_t *d, unsigned n)
{
    ngm_ue *ue = arg;
    if (ue->zerleg_kennung == NGM_EK_RUND) ue->st.rahmen_rund_ok++;
    else ue->st.rahmen_dl_ok++;
    if (ue->cfg.tap_aus) ue->cfg.tap_aus(ue->cfg.tap_arg, d, n);
}

void ngm_ue_paket(ngm_ue *ue, const ngm_rx_paket *p)
{
    sperren(ue);
    if (p->verloren || p->len == 0u) {
        ue->st.dl_verloren++;
        freigeben(ue);
        return;
    }
    if (!p->crc_ok || p->len < 3u || p->len > NGM_BLOCK_MAX) {
        ue->st.dl_falsch++;
        freigeben(ue);
        return;
    }
    ngm_empfaenger *e = NULL;
    if (p->kennung == NGM_EK_ANMELD) {
        e = NULL;                                           /* nur Steuerelemente */
    } else if (p->kennung == NGM_EK_RUND) {
        if (!ue->angemeldet) {
            freigeben(ue);
            return;
        }
        e = &ue->rund;
    } else if (ue->angemeldet && p->kennung == ue->ek) {
        e = &ue->dl;
        ue->dl_verkehr_sfz = p->sfz;
    } else {
        ue->st.dl_fremd++;
        freigeben(ue);
        return;
    }
    if (e == &ue->dl && ue->cfg.harq_en) {                  /* C2 (H7): Doppel eines schon gelieferten Blocks? */
        unsigned h = p->sfz & 3u;
        if (p->schlitz < NGM_SCHLITZE && ue->dl_wort[h].da && ue->dl_wort[h].sfz == p->sfz &&
            ue->dl_wort[h].gueltig[p->schlitz]) {
            unsigned pr = ue->dl_wort[h].prozess[p->schlitz], ndi = ue->dl_wort[h].ndi[p->schlitz];
            if (p->prozess != pr) ue->st.dl_w5_abweichung++;
            if (ue->w_bek[pr] && ue->w_ndi[pr] == ndi) ue->w_ok[pr] = 1;
            /* Ein Doppel gibt es nur, wenn die BS DL-Blöcke hält (Töne an, Quittungsart nicht "aus"). Sonst sendet sie
             * jeden Block einmal, und nach einem verfehlten Wort trüge der nächste Block des Prozesses wieder das NDI
             * des gelieferten – er darf dann nicht als Doppel verworfen werden. */
            if (!ue->cfg.ton_en || ue->quittungsart == NGM_QART_AUS) ue->gel_ok[pr] = 0;
            if (ue->gel_ok[pr] && ue->gel_ndi[pr] == ndi) { /* dasselbe NDI wie der gelieferte Block: nicht noch einmal */
                ue->st.dl_doppelt++;
                freigeben(ue);
                return;
            }
            ue->gel_ok[pr] = 1;
            ue->gel_ndi[pr] = (uint8_t)ndi;
        } else {
            ue->st.dl_ohne_wort++;
        }
    }
    ue->st.dl_ok++;
    ue->zerleg_kennung = p->kennung;
    ue->zerleg_sfz = p->sfz;
    uint64_t vor_v = e ? e->rahmen_verworfen : 0u, vor_s = e ? e->seg_verloren : 0u;
    uint64_t vor_d = e ? e->seg_doppelt : 0u, vor_a = e ? e->seg_abgelegt : 0u;
    if (e) ngm_empf_ankunft(e, p->sfz);
    if (ngm_block_zerlegen(p->daten, p->len, e, ue_se, ue_rahmen, ue) < 0) ue->st.se_fehler++;
    if (e == &ue->dl) {
        ue->st.rahmen_dl_verworfen += ue->dl.rahmen_verworfen - vor_v;
        ue->st.seg_dl_verloren += ue->dl.seg_verloren - vor_s;
        ue->st.seg_dl_doppelt += ue->dl.seg_doppelt - vor_d;
        ue->st.seg_dl_abgelegt += ue->dl.seg_abgelegt - vor_a;
    }
    freigeben(ue);
}

void ngm_ue_register(const ngm_ue *ue, ngm_ue_regs *r)
{
    r->ek = ue->angemeldet ? ue->ek : 0u;
    r->angemeldet = ue->angemeldet ? 1u : 0u;
    r->rund_lesen = ue->angemeldet ? 1u : 0u;
    r->ta = ue->angemeldet ? ngm_regel_ta_abtastwerte(ue->ta8) : 0;
    /* ab C2 (ngm_phy.h): ohne ton_en bzw. harq_en alles 0 */
    r->sr = 0;
    r->sr_t1 = 0;
    r->quittungsart = 0;
    r->sr_ton = 0;
    r->harq_ruecksetzen = 0;
    r->sb_lesen = ue->cfg.ra_neu ? 1u : 0u;                 /* C3: NG_UE_ID[18] */
    if (ue->cfg.ton_en) {
        int ton = ue->angemeldet && ue->sr_ton >= NGM_SR_TON_MIN && ue->sr_ton <= NGM_SR_TON_MAX;
        r->quittungsart = ue->angemeldet ? ue->quittungsart : (uint8_t)NGM_QART_AUS;
        r->sr_ton = ton ? ue->sr_ton : 0u;
        r->sr_t1 = ton ? 1u : 0u;
        r->sr = (ton && ue->sr_pegel) ? 1u : 0u;
    }
    if (ue->cfg.harq_en) r->harq_ruecksetzen = ue->harq_rs ? 1u : 0u;
    /* ab C4 (ngm_phy.h): ohne cfg.fein alles 0 */
    r->ta8 = 0;
    r->pegel = 0;
    r->stell = 0;
    r->stell_sfz = 0;
    r->mitteln = 0;
    r->hg_neu = 0;
    r->lo_schritt_hz = 0;
    if (ue->cfg.fein) {
        r->ta8 = (uint16_t)ue->ta8;
        if (ue->cfg.ta_dl && ue->angemeldet) {              /* C4c ta_dl (Kopf): NG_TA = ta8 − s·a, begrenzt */
            int t = ue->ta8 - (int)ue->cfg.ta_dl * ue->dl_a8;
            if (t < 0) t = 0;
            if (t > NGM_TA_MAX * 8) t = NGM_TA_MAX * 8;
            r->ta8 = (uint16_t)t;
        }
        r->pegel = (uint8_t)ue->pegel4;
        r->stell = ue->stell;
        r->stell_sfz = ue->stell_sfz;
        r->mitteln = ue->mitteln;
        r->lo_schritt_hz = (int16_t)ue->lo_schritt;
    }
    /* ab C4b (ngm_phy.h): ohne Konfigurations-Element mit Plan bzw. Gruppe alles 0 */
    r->sond = ue->sond;
    r->sond_sfz = ue->sond ? ue->sond_sfz : 0u;
    r->g_gilt = (ue->angemeldet && ue->konfig.g_gilt && ue->konfig.gruppe < NGM_GRUPPEN) ? 1u : 0u;
    r->gruppe = r->g_gilt ? (uint8_t)ue->konfig.gruppe : 0u;
}

/* ------------------------------------------------------------------------------------------------ TAP */
int ngm_ue_tap_ein(ngm_ue *ue, const uint8_t *d, unsigned n, uint32_t tag)
{
    sperren(ue);
    int ok = ngm_sender_ein(&ue->ul, d, n, tag);
    ue->st.rahmen_ul_ein++;
    if (!ok) ue->st.rahmen_ul_abgewiesen++;
    freigeben(ue);
    return ok;
}

unsigned ngm_ue_platz(ngm_ue *ue)
{
    sperren(ue);
    unsigned f = ngm_sender_frei(&ue->ul);
    freigeben(ue);
    return f;
}

void ngm_ue_abmelden(ngm_ue *ue)
{
    sperren(ue);
    if (ue->angemeldet && !ue->abmelden) ngm_se_ein(&ue->se, NGM_SE_ABMELD, NULL, 0, 3);
    ue->abmelden = 1;
    freigeben(ue);
}

void ngm_ue_statistik(const ngm_ue *ue, ngm_ue_stat *s)
{
    *s = ue->st;
}
