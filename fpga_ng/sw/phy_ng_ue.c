/* phy_ng_ue.c - UE-Andockschicht von hnap_ng (HNAP-NG Stufe C, Meilenstein C1, Arbeitspaket C1.10)
 *
 * Ohne Schattenstrukturen der alten MAC (Plan ng/fpga/einbau_plan_c.md §4). Taktgeber ist der Interrupt
 * "Steuerbereich des Unterrahmens ausgewertet" (IRQ_STATUS[2], in jedem Unterrahmen, auch ohne Treffer, Plan §3). Er kommt
 * erst, nachdem das Paket 0xA7 Typ 10 dieses Unterrahmens in der RXQ steht (c1_naht.md §5.3, Abweichung 4 der Naht): erst
 * RXQ leeren, dann UE_DLCTRL.sf lesen und das Paket Typ 10 mit diesem sf auswerten:
 *   Musterbetrieb: Treffer zählen und dem erwarteten Wort zuordnen (pl_c1_worte mit derselben Einstellung wie die BS);
 *     die Treffer mit Kennungsart 0 (EK) und R = 1 teilen UL-Schlitze von UL K zu (der erste Treffer, der einen Schlitz
 *     zuteilt, gilt – wie das PL für DL, c1_naht.md §5.3), die Schlitze bekommen das Zählmuster z = pl_c1_muster_z(1,
 *     Rahmen, sf, Schlitz, Stufe): TXMEM, TX_DESC<p>, COMMIT[p] mit p = sf[0] wie heute (phy_pl_ue.c:234-277).
 *   MAC (HNAP_NG_MAC): ngm_ue_steuer -> UL-Blöcke ins TXMEM, TX_DESC, COMMIT; RA-Burst über UE_RACH; ngm_ue_register ->
 *     NG_UE_ID, TIMING_ADVANCE (ngm_phy.h).
 * Zeitschutz wie phy_pl_ue.c:152-170: geschrieben wird nur, solange die Sendezeitbasis im UL-Unterrahmen sf − 1 vor
 * Symbol 64 − LATCH_LEAD − ceil((PTT.lead + 1)/68) − 1 steht; vor dem COMMIT noch einmal geprüft. Kein COMMIT ohne
 * UL-Schlitz (ohne COMMIT latcht die PL für die Parität nichts).
 * DL-Datenpakete 0xA7 Typ 0/1 (auch verlorene mit len 0): Musterprüfung bzw. ngm_ue_paket. Die DL-Schlitze wählt das PL
 * selbst aus den Steuerworten (Plan §2.1 Nr. 9); die Software sieht nur die fertigen Pakete.
 * Klasse des UE: wer U2 von UL K − 1 gesendet hat, hört in DL K nur SE0, SE1 (KU, Plan §1.2). Erwartete Worte in SE2
 * zählen dann als "nicht lesbar" statt als verfehlt. Die Zeile nennt als "Klasse KU +n" die Pakete Typ 10 mit W5.maske = 011
 * (so hat das PL den Steuerbereich ausgewertet; C1.11, Messpunkt c der Luftprobe 1).
 * Frequenz: pl_ngue_ablage_hz liefert dem Rahmenregler (hnap_ng_main.c) die Ablage aus dem Empfangskontext NG_KTX statt
 * SYNC_CFO (Plan §3, §6); nach einem LO-Schritt nimmt pl_ngue_lo_schritt ihn aus dem Kontext zurück.
 *
 * MAC-Weg (Arbeitspaket C1.15, nur mit HNAP_NG_MAC = 1; der Musterbetrieb bleibt davon unberührt). Festlegungen:
 *   - Unterrahmenzähler der MAC (ngm_phy.h verlangt sfz fortlaufend): die Rahmennummer des UE (W1, 16 bit) beginnt nach
 *     jeder Synchronisation neu (die UE-Zeitbasis startet bei Rahmen −1). Die MAC bekommt deshalb sfz = PL-Zähler +
 *     Versatz. Springt der PL-Zähler (Schritt ≤ 0 oder um mehr als die verstrichene Zeit + 8 Unterrahmen), läuft der
 *     MAC-Zähler um die in CLOCK_MONOTONIC verstrichene Zeit weiter (17 ms je Unterrahmen), gerundet auf den nächsten
 *     Wert mit sfz mod 8 = sf des Pakets (der RA-Burst hängt an sf = 1). So zählen die Fristen der MAC (Anmeldung
 *     verloren, Zurückweichen) auch über einen Sync-Verlust – etwa nach einem Neustart der BS – in echter Zeit weiter.
 *     DL-Pakete bekommen denselben Versatz.
 *   - Sperre der Anmeldung (Befund ng/funk/c0_2026-11-28: in den ersten Sekunden nach dem Hochlauf, Ablage 0,7 kHz und
 *     mehr, kamen die meisten Pakete falsch an und die alte MAC verhakte sich): ein RA-Burst geht erst, wenn in
 *     NG_RA_BEREIT_SF Unterrahmen in Folge (a) Synchronisation besteht, (b) das Paket Typ 10 ohne Verlust kam, (c) der
 *     Empfangskontext steht (NG_KTX_ST.n >= 1) und (d) – nur mit LO-Nachstimmung (hnap_ng --lo-correct am Funk) – kein
 *     LO-Schritt aussteht und die Ablage aus NG_KTX unter NG_RA_REST_HZ = 100 Hz liegt. Ohne LO-Nachstimmung (Prüfstand,
 *     kein Funk) gilt (d) nicht: dann kann niemand die Ablage verkleinern. Abschaltbar mit hnap_ng --ra-sofort.
 *   - Zuteilungen im UL: ist es schon vor ngm_ue_steuer zu spät für das COMMIT dieses Unterrahmens (ue_zeit_ok), gehen
 *     die Treffer mit R = 1 nicht an die MAC (sie baut keinen Block und verbraucht keinen Rahmen). Kein COMMIT nach dem
 *     Bau -> ngm_ue_sendung_verworfen. Ein COMMIT, das die PL trotzdem verwirft (CNT_COMMIT_DROP beim nächsten
 *     Steuerbereich gestiegen), wird ebenso gemeldet und gezählt.
 *   - Anmeldung und Neustart: ngm_ue_register nach jedem MAC-Aufruf -> NG_UE_ID {ek, associated, bc} und
 *     TIMING_ADVANCE (+ --ta-korr); jeder Wechsel des Anmeldezustands gibt eine Zeile "[NG UE] ...". Neustart der
 *     BS-Software: das UE bekommt kein eigenes Wort mehr und meldet sich nach der Frist der MAC (100 Unterrahmen) neu an;
 *     Neustart der UE-Software: pl_init_common setzt das PL zurück (rst_beim_start), die neue MAC meldet sich neu an.
 *   - Statistikzeile je Sekunde pl_ngue_mac_zeile (Inhalt im Kopf der Funktion).
 * Zustand des MAC-Wegs: ein UE je Prozess, deshalb in der Datei (UM) statt in pl_ngue (phy_pl.h bleibt unverändert);
 * pl_ngue_start setzt ihn zurück, die Einstellungen (UMC) bleiben.
 *
 * Laufzeitmessung (Arbeitspaket C1.16, Plan §1.3 Nr. 3: von der UL-Zuteilung bis zum Latch von U0 hat die Software im
 * Betrieb rund 6,4 ms – bisher nur gerechnet): Rechenzeit je Unterrahmen mit COMMIT vom Erkennen des Interrupts
 * "Steuerbereich" (Eintritt in pl_ngue_irq mit IRQ_STATUS.dlctrl) bis nach dem Schreiben von COMMIT, mit pl_time_us
 * (Gerät: CLOCK_MONOTONIC; Prüfstand: simulierte Zeit). Darin liegen das Leeren der RXQ, die MAC und alle
 * Schreibzugriffe. Dazu das Sendesymbol der letzten TB_TX-Lesung vor dem COMMIT (die Lesung des Zeitschutzes, kein
 * zusätzlicher Zugriff; Zählung im UL-Vorgänger-Unterrahmen, Grenze ue_last_sym = 59 bei LATCH_LEAD 2 und PTT.lead 68).
 * Anzeige "Antwort µs mittel/max a/b (n COMMIT, spätestens in Symbol s)" als Zuwachs seit der vorigen Zeile in der
 * Sekundenzeile der MAC und – ENTSCHEIDUNG C1.16 wie an der BS: auch im Musterbetrieb, dort wird nur die Uhr gelesen –
 * am Ende der Zeile "[UE] C1 …"; die Summe über den Lauf steht im Abschluss. Zustand in der Datei (UZ).
 *
 * Meilenstein C2 (Arbeitspaket C2.12; Naht ng/fpga/c2_naht.md §9, §2.3, §3; phy_pl.h Abschnitt "Meilenstein C2"). Wirkt nur,
 * wenn cfg.ng_cfg harq_en oder ton_en trägt (pl_ngue_harq, pl_ngue_ton) – sonst ist jeder Zugriff und jede Zeile wie im Stand
 * C1. Reihenfolge je Lauf nach der Naht §9: RXQ leeren (Paket Typ 10, DL-Datenpakete -> MAC), ngm_ue_steuer -> UL-Blöcke ins
 * TXMEM, TX_DESC mit rv, COMMIT; danach ue_register -> NG_UE_ID, TIMING_ADVANCE, UE_TON (nur bei Änderung), NG_HARQ.clr (bei
 * der Flanke 0 -> 1 von harq_ruecksetzen); zuletzt einmal UE_TON lesen (ue_ton_lauf).
 *   - UE_TON: mit MAC aus ngm_ue_regs {sr, sr_t1, quittungsart, sr_ton} nach jedem Einstieg in die MAC (ngm_ue_steuer und
 *     ngm_ue_paket); geschrieben nur, wenn sich der Wert gegenüber dem zuletzt geschriebenen (u->ue_ton_wr) ändert – so
 *     entsteht je Anforderung genau ein Schreibzugriff mit sr = 1, das PL löscht sein Bit nach dem Senden selbst.
 *     Musterbetrieb mit Tönen: fester Wert {sr_t1 = 1, Art, SR-Ton}; mit --sr N setzt die Andockschicht alle N Unterrahmen
 *     sr (ein Schreibzugriff, u->ue_ton_wr bleibt der Wert ohne sr). ton_en ohne m.ton: Art "aus" (keine Töne).
 *   - Klasse: Pakete Typ 10 mit W5.maske = 100 zählen als KT, mit W5.verloren = 5 als KTU (sie zählen wie jedes Paket mit
 *     Verlust auch unter "verloren"); im Musterbetrieb mit Tönen gilt ein erwartetes Wort als "nicht lesbar", wenn sein
 *     Kandidat ein SE braucht, das W5.maske nicht nennt (ohne Töne bleibt die Rechnung aus der eigenen U2-Sendung, C1).
 *   - Mitschrift der Töne (ue_ton_lauf, einmal je Steuerbereich K nach dem COMMIT): UE_TON[29:16] = Töne von T1 und T2
 *     des UL-Unterrahmens K − 1, gezählt je Tonnummer. Dazu rechnet die Andockschicht die Regel der Naht §2.3 aus dem nach,
 *     was sie selbst gesehen hat (Buch UT: je DL-Unterrahmen die Schlitze, die ein Treffer mit EK bzw. irgendein Treffer
 *     zuteilt – der erste Treffer je Schlitz gilt –, und die Schlitze mit richtiger Prüfsumme): "Tonregel gleich /
 *     abweichend / offen". Abweichend wird es auch, wenn eine Prüfsumme erst nach dem Punkt B des Tonsymbols fertig war
 *     (Naht §8 Z1, Z2) oder UE_TON zwischen Tonsymbol und Lesung geändert wurde; offen = ein Vorgänger-Unterrahmen fehlt.
 *   - DL-Pakete: W1.rv und W5.{prozess, neu, sendungen, platz} an die MAC; Zähler "Erstsendung" (W5.neu = 1) und
 *     "Sendungen je richtigem Block" (W5.sendungen + 1).
 *   - haken_spur (hnap_ng --ton-spur, Prüfstand ng/tb/c2): je Steuerbereich eine Zeile
 *     "TON UE <K> art <a> zu 0x<h> alle 0x<h> ok 0x<h> d3 <zu><ok> T1 0x<h> sr <0|1> T2 0x<hh> sr <0|1> regel <g|a|o> UE_TON
 *     0x<wert>" – zu/alle/ok = DL K − 1, d3 = Schlitz D3 von DL K − 2.
 *
 * Meilenstein C3 (Arbeitspaket C3.14; Naht ng/fpga/c3_naht.md §12 "UE je Lauf", "Neusuche erzwingen", §10 Nr. 2, §13; phy_pl.h
 * Abschnitt "Meilenstein C3"). Wirkt nur mit cfg.c3 = 1 (pl_ngue_c3) – sonst ist jeder Zugriff und jede Zeile wie im Stand C2:
 *   - Start: NG_UE_ID samt sb_lesen steht vor CTRL (cfg.ng_ue_id, pl_init_common); ue_register schreibt danach wie bisher nur
 *     bei Änderung, jetzt mit sb_lesen (MAC: ngm_ue_regs.sb_lesen; Musterbetrieb: pl_c1_muster.sb).
 *   - Pakete 0xA7 Typ 11 (Systemblock; auch crc_ok = 0, verloren ≠ 0) -> ue_systemblock: Zähler gültig/falsch/verloren/nicht
 *     hörbar, Inhalt (Zelle, Rahmenfolge über die Zeit), Messwerte der Referenz DL-SF0/49; ein gültiger Block setzt
 *     bs_txgain = −bs_tx und bs_rxgain = ra_ziel für die Sendepegelregel (Rahmenregler in hnap_ng_main.c); mit MAC
 *     ngm_ue_systemblock in der Reihenfolge der RXQ – also vor ngm_ue_steuer desselben Laufs (das Paket Typ 10 wird erst nach
 *     dem Leeren der RXQ ausgewertet). sfz = Rahmen · 8 auf dem Zähler der Andockschicht, mit MAC + Versatz UM.off wie die
 *     DL-Pakete (derselbe Zähler wie ngm_sw_paket.sfz).
 *   - RA-Burst der neuen Anmeldung (MAC, ohne ra_alt): bei aus.ra_senden und gelöschtem Bit 16 von Register 0x084 erst
 *     pl_write_ring(dev, 0, 0, aus.ra_ring), dann pl_write_ue_ra(dev, 102, 1) – der Ring steht vor dem Bit (Y8). C3.20: den
 *     alten Burst über UE_RACH (ra_alt) gibt es nicht mehr; Register 0x084 heißt UE_RA.
 *   - Neusuche erzwingen (cfg.neusuche_sf, ohne ra_alt): Kopf von ue_neusuche.
 *   - Musterbetrieb: Anfrage alle m.anfrage_n Rahmen (ue_muster_anfrage; Kennung PL_C3_RA_KENNUNG(ek), anlass 0), ausgelöst
 *     beim Steuerbereich von DL-SF1 für UL-SF0 desselben Rahmens, nicht mit ra_alt.
 *   - Zeilen pl_ngue_c3_zeilen (eigener Merkstand; hnap_ng: mit MAC jede Sekunde nach "[UE] NG …", im Musterbetrieb mit
 *     "[UE] C1 …"), WÖRTLICH:
 *     "[UE] C3 <t> s: SYNC_ST 0x<7 hex> (zustand z, frei f, dt ±d, dt_abgel ±a, letzte angenommen|verworfen|ohne|-),
 *      CNT_SYNC +n, CNT_SYNC_FREI/ABGEL/VERLUST/DET/S1FEHL +a/+b/+c/+d/+e, SYNC_CFO_ROH ±x Hz; Neusuche erzwungen +n (ohne
 *      Signal in Folge n); Systemblock Typ 11 +n (gültig +n, falsch +n, verloren +n, nicht hörbar +n, Inhalt abweichend +n),
 *      Fehlerrate x %|-, Referenz <SNR …, Ablage …, tau …>; Anfragen gesendet +n; zuletzt Zelle z Rahmen r bs_tx t dB ra_ziel g
 *      dB B b ra_offen o
 *      (bzw. "zuletzt -"); CNT_CRC_OK/BAD_SYNCINFO +a/+b"
 *       (zustand nach c3_naht.md §3.3: 0 Ruhe, 1 Suche, 2 folgt, 3 Neusuche; Fehlerrate = falsch / (gültig + falsch);
 *        CNT_CRC_OK/BAD_SYNCINFO zählen ab Stufe 2 die Systemblöcke des PL, c3_naht.md §9)
 *     nur mit MAC:
 *     "[UE] C3 MAC <t> s: Systemblöcke gelesen +n falsch +n verloren +n, Anmeldeserien +n, RA-Gelegenheiten gesperrt +n,
 *      Zellwechsel +n, RA-Bursts +n (Anfragen +n, gesamt n), Anmeldungen +n"
 *       (ngm_ue_stat: sb_gelesen, sb_falsch, sb_verloren, ra_serien, ra_gesperrt, zellwechsel, ra_gesendet, anmeldungen)
 *   - Abschluss: Zeile "[UE]   C3 …" mit den Summen (nur mit c3).
 *
 * C3-Nachtrag (C3.14n, 2026-11-29; c3_naht.md "Entschieden am 2026-11-29 08:20", A1 "SYNC_THR: S3", A2 Tontafel; phy_pl.h
 * Abschnitt "Meilenstein C3", C3-Nachtrag). Nur mit cfg.c3; mit cfg.sync_thr_s3 = 0 (BS, ra_alt, --sync-thr) schreibt die
 * Andockschicht SYNC_THR allein beim Start (pl_init_common, Wert cfg.sync_thr):
 *   - Umschaltung S3 (cfg.sync_thr_s3, ue_sync_thr): beim Start PL_SYNC_THR_FREI (0x5C297D71, cfg.sync_thr vor CTRL), nach der
 *     ersten angenommenen Akquisition PL_SYNC_THR_SYNCHRON (0x28F64000), nach jedem Verlust wieder PL_SYNC_THR_FREI;
 *     geschrieben nur bei Änderung (ein Zugriff je Wechsel).
 *     ENTSCHEIDUNG "welches Ereignis": IRQ_STATUS[4] sync_gain und [5] sync_loss, nicht eine Abfrage von SYNC_ST.zustand.
 *     Grund: an ng_slotctl ist ev_gain genau der Übergang 1 → 2 (Suche → folgt) mit der ersten angenommenen Akquisition,
 *     Neusuche-Akquisitionen (3 → 2) geben nur ev_acq (c3_naht.md §3.3); ev_loss kommt bei jedem Verlust aus 2/3 – durch
 *     Freilauf (frei > halt), durch NG_SYNC.neu und durch ng_abbruch ("wie Verlust"; nur aus Zustand 1 ohne ev_loss, E4 –
 *     dort gilt die freie Schwelle ohnehin schon); IRQ_STATUS liest hnap_ng ohnehin je Interrupt, die Bits kosten keinen
 *     Lesezugriff mehr, und die Interrupts kommen sofort, auch während der freien Suche, in der es keinen Interrupt
 *     "Steuerbereich" gibt (eine Abfrage von SYNC_ST hinge an ihm oder an der Wartezeit von 100 ms). Nur wenn beide Bits
 *     in derselben Lesung stehen, entscheidet einmal SYNC_ST.zustand (2, 3 = synchron; 0, 1 = frei). Bericht C3.2-Messung
 *     ("FÜR C3.14") nennt beide Wege als gleichwertig.
 *     ENTSCHEIDUNG "keinen Steuerbereich kosten": geschrieben wird am Ende von pl_ngue_irq, nach der Auswertung des
 *     Steuerbereichs samt COMMIT (fällt ein Interrupt "Steuerbereich" in dieselbe Lesung, geht er vor); ein Schreibzugriff
 *     auf SYNC_THR stört das PL nicht (ng_core rechnet die Schwellen in rund 21 Takten neu und behält bis dahin die alten,
 *     ng/rtl/ng_core.v:592-616). Die erste Neusuche beginnt beim Symbol 48 von SF0 des nächsten Rahmens, 8 · 64 − 14 = 498
 *     Symbole nach der ersten Akquisition in SF0/62 (c3_naht.md §3.2, §3.3; Rechnung) – die Umschaltung ist lange vorher
 *     geschrieben.
 *     Erzwungene Neusuche (ue_neusuche): SYNC_THR = PL_SYNC_THR_FREI VOR NG_SYNC.neu, damit schon die erste Auswertung der
 *     neuen freien Suche mit 22,4/19,2 läuft; das ev_loss danach findet den Wert schon gesetzt (kein zweiter Zugriff). Sie
 *     kommt nur nach Steuerbereichen ohne Signal – dann gibt es keinen UL-Auftrag, den der Zugriff verzögern könnte.
 *   - Zeile "[UE] C3 …" bekommt nach dem SYNC_ST-Teil (WÖRTLICH): "; SYNC_THR 0x%08x (%s), Umschaltungen +%llu (synchron
 *     +%llu, frei +%llu; gesamt %llu)" – der Wert gelesen aus dem Register, %s = pl_sync_thr_name ("S3 frei", "S3 synchron",
 *     "fest 16,0/12,8", "fest 22,4/19,2", "fest"); die Zahlen sind Schreibzugriffe nach dem Start. Abschluss "[UE]   C3 …"
 *     ebenso mit den Summen.
 *   - Tontafel (A2): mit c3 endet die Zeile "TON UE …" (--ton-spur) mit " tafel 3|4" (pl_tontafel; die Töne der Zeile sind
 *     Tonnummern, die Trägerlage hängt an der Tafel).
 */
#include "phy_pl.h"
#include "ngm_dci.h"

#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef HNAP_NG_MAC
#define HNAP_NG_MAC 0
#endif

_Static_assert(PL_QART_E == NGM_QART_E && PL_QART_B == NGM_QART_B && PL_QART_F == NGM_QART_F && PL_QART_AUS == NGM_QART_AUS,
               "Quittungsarten (c2_naht.md §2.2)");

int pl_ngue_harq(const pl_ngue *u) { return (u->cfg.ng_cfg & HNAP_NG_CFG_HARQ_EN_MASK) != 0; }
int pl_ngue_ton(const pl_ngue *u)  { return (u->cfg.ng_cfg & HNAP_NG_CFG_TON_EN_MASK) != 0; }
int pl_ngue_c3(const pl_ngue *u)   { return u->cfg.c3 != 0; }
int pl_ngue_c4(const pl_ngue *u)   { return u->cfg.c3 != 0 && u->cfg.c4 != 0; }

/* C3: sb_lesen im Musterbetrieb (Systemblock eingestellt; C3.20: ohne Stufe 1/ra_alt) */
static int ue_sb_lesen_muster(const pl_ngue *u) { return pl_ngue_c3(u) && u->m.sb; }

/* C3-Nachtrag (Kopf): Umschaltung S3 – SYNC_THR schreiben, nur bei Änderung; zählen und melden (haken_thr) */
static void ue_sync_thr(pl_ngue *u, uint32_t wert, const char *grund)
{
    if (!pl_ngue_c3(u) || !u->cfg.sync_thr_s3 || wert == u->sync_thr_wr) return;
    pl_wr(u->dev, HNAP_REG_SYNC_THR, wert);
    u->sync_thr_wr = wert;
    if (wert == PL_SYNC_THR_SYNCHRON) u->c3.thr_synchron++;
    else u->c3.thr_frei++;
    if (u->haken_thr) u->haken_thr(u->haken_arg, wert, grund);
}

static uint32_t sfz_naechst(uint32_t ref, unsigned rahmen, unsigned bits, unsigned sf)
{
    const uint32_t m = 1u << (bits + 3u);
    const uint32_t v = ((uint32_t)(rahmen & ((1u << bits) - 1u)) << 3) | (sf & 7u);
    const uint32_t d = (v - ref) & (m - 1u);
    return (d >= m / 2u) ? ref + d - m : ref + d;
}

/* RV-Index des Steuerworts -> rv (0, 2, 3, 1), PE:75 */
static unsigned rv_aus_index(unsigned i)
{
    static const uint8_t RV[4] = { 0, 2, 3, 1 };
    return RV[i & 3u];
}

/* ------------------------------------------------------------------ Laufzeitmessung (Kopf, C1.16) */
typedef struct {
    uint64_t n, sum_us;                       /* Zahl der COMMIT, Summe der Zeiten */
    uint64_t max_us;
    unsigned sym_max;                         /* spätestes Sendesymbol der TB_TX-Lesung vor einem COMMIT */
} ng_zeit;
static struct {
    uint64_t t_irq;                           /* pl_time_us beim Eintritt in pl_ngue_irq mit dem Interrupt Steuerbereich */
    int      t_da;
    uint32_t tb_letzt;                        /* letzte TB_TX-Lesung des Zeitschutzes */
    ng_zeit  ges, zeile, mac;                 /* seit dem Start, seit der Zeile "[UE] C1 …", seit der Sekundenzeile */
} UZ;

static void zeit_add(ng_zeit *z, uint64_t us, unsigned sym)
{
    z->n++;
    z->sum_us += us;
    if (us > z->max_us) z->max_us = us;
    if (sym > z->sym_max) z->sym_max = sym;
}

/* "Antwort µs mittel/max a/b (n COMMIT, spätestens in Symbol s)"; ohne COMMIT "Antwort µs mittel/max -/- (0 COMMIT)" */
static void zeit_text(const ng_zeit *z, char *t, size_t len)
{
    if (z->n)
        snprintf(t, len, "Antwort µs mittel/max %llu/%llu (%llu COMMIT, spätestens in Symbol %u)",
                 (unsigned long long)((z->sum_us + z->n / 2u) / z->n), (unsigned long long)z->max_us,
                 (unsigned long long)z->n, z->sym_max);
    else
        snprintf(t, len, "Antwort µs mittel/max -/- (0 COMMIT)");
}

/* ------------------------------------------------------------------ C2: Buch für die Tonregel (Kopf) */
#define UT_SF 8u
static struct {
    struct {
        uint32_t sfz;
        uint8_t  da;                          /* Eintrag gilt für den DL-Unterrahmen sfz */
        uint8_t  zu, alle, ok;                /* Schlitze: mit EK zugeteilt, irgendwie zugeteilt, Prüfsumme richtig */
    } h[UT_SF];
    int harq_alt;                             /* letzter Pegel von ngm_ue_regs.harq_ruecksetzen */
} UT;

/* Datenpaket nach W5 (phy_pl.h: Sendungen je richtigem Block, Erstsendung) */
static void c2_w5_zaehlen(pl_c2_stat *c, const pl_pkt *p)
{
    if (p->verloren || !p->len) return;
    if (p->crc_ok) {
        c->sendungen[p->neu ? 0u : (p->sendungen & 3u)]++;
        if (p->neu) c->erst_ok++;
        else c->wdh_ok++;
    } else {
        if (p->neu) c->erst_falsch++;
        else c->wdh_falsch++;
    }
}

/* Steuerbereich K: welche DL-Schlitze teilen die Treffer zu (R = 0; der erste Treffer je Schlitz gilt, c1_naht.md §5.3) */
static void ut_steuer(uint32_t K, const pl_pkt *sw)
{
    const unsigned i = K & (UT_SF - 1u);
    pl_sw_treffer t[PL_SW_TREFFER_MAX];
    const unsigned nt = (sw && !sw->verloren) ? pl_pkt_sw(sw, t, PL_SW_TREFFER_MAX) : 0u;
    UT.h[i].sfz = K;
    UT.h[i].da = 1;
    UT.h[i].zu = UT.h[i].alle = UT.h[i].ok = 0;
    for (unsigned k = 0; k < nt; k++) {
        ngm_sw w;
        if ((t[k].block >> 35) & 1u) continue;               /* R = 1: UL */
        ngm_dci_unpack(ngm_dci_nutz(t[k].block), &w);
        if (w.stufe >= 15u) continue;
        for (unsigned q = 0; q < 4u; q++) {
            if (!((w.maske >> q) & 1u) || ((UT.h[i].alle >> q) & 1u) || !pl_ng_schlitz_da(0, K % PL_SF_RAHMEN, q)) continue;
            UT.h[i].alle |= (uint8_t)(1u << q);
            if (t[k].art == 0u) UT.h[i].zu |= (uint8_t)(1u << q);
        }
    }
}

/* DL-Datenpaket mit richtiger Prüfsumme im Unterrahmen kp, Schlitz q */
static void ut_paket(uint32_t kp, unsigned q)
{
    const unsigned i = kp & (UT_SF - 1u);
    if (UT.h[i].da && UT.h[i].sfz == kp) UT.h[i].ok |= (uint8_t)(1u << (q & 3u));
}

/* 1 = die Töne tq (Bit t = Ton t) passen zur gebündelten Quittung über die Ressourcen S mit den richtigen ok */
static int ut_buendel(unsigned S, unsigned ok, unsigned tq)
{
    if (S && (ok & S) == S) {
        const unsigned qs = (unsigned)__builtin_ctz(S);
        return tq == (1u << (2u * qs)) || tq == (1u << (2u * qs + 1u));
    }
    return tq == 0u;
}

#if HNAP_NG_MAC
static void mac_rx_paket(const pl_pkt *p, uint32_t sfz, ngm_rx_paket *r)
{
    memset(r, 0, sizeof *r);
    r->sfz = sfz;
    r->typ = (uint8_t)p->type;
    r->schlitz = (uint8_t)p->slot;
    r->stufe = (uint8_t)p->stufe;
    r->crc_ok = (uint8_t)p->crc_ok;
    r->verloren = (uint8_t)p->verloren;
    r->kennung = (uint16_t)p->kennung;
    r->len = (uint16_t)p->len;
    r->daten = p->b;
    r->snr_db = pl_ng_snr_db(p->sum_yg, p->sum_yu);
    r->tau8 = p->tau;
    r->cfo_hz = pl_ng_cfo_hz(p->cfo);
    r->rv = (uint8_t)p->rv;                                  /* ab C2: W1.rv und W5 (c2_naht.md §7.5) */
    r->prozess = (uint8_t)p->prozess;
    r->neu = (uint8_t)p->neu;
    r->sendungen = (uint8_t)p->sendungen;
    r->platz = (uint8_t)p->platz;
}

#define NG_SF_US         17000u               /* Unterrahmen 64 · 68 / 256 000 s */
#define NG_RA_BEREIT_SF  16u                  /* Unterrahmen in Folge "bereit" vor dem ersten RA-Burst (Kopf) */
#define NG_RA_REST_HZ    100.0                /* Rest der Ablage für die Anmeldung (Befund C0, Kopf) */

/* Einstellungen (bleiben über pl_ngue_start; hnap_ng --ra-rest, --ra-sofort; Prüfstand) */
static struct {
    unsigned bereit_sf;
    double   rest_hz;
    int      sperre_aus;
} UMC = { NG_RA_BEREIT_SF, NG_RA_REST_HZ, 0 };

/* Zustand des MAC-Wegs (Kopf) */
typedef struct {
    /* Unterrahmenzähler der MAC */
    int           sfz_da;
    uint32_t      k_pl, k_mac;                /* letzter Steuerbereich: PL-Zähler (u->sfz-Bereich) und MAC-Zähler */
    uint32_t      off;                        /* MAC = PL + off (mod 2^32) */
    uint64_t      t_us;                       /* Zeit dieses Steuerbereichs */
    uint64_t      brueche;
    /* Sperre der Anmeldung */
    int           lo_aktiv, lo_offen;         /* aus hnap_ng_main.c (pl_ngue_mac_lo) */
    unsigned      bereit_n;
    int           bereit;
    uint64_t      t_start;
    double        ktx_hz;                     /* Ablage aus NG_KTX beim letzten Steuerbereich */
    unsigned      ktx_n;
    /* Anmeldezustand (Zeilen bei Wechsel) */
    int           angemeldet;
    unsigned      ek;
    uint64_t      ra_zeilen;
    /* COMMIT */
    uint32_t      drop_merk;
    int           drop_da, commit_da;
    uint32_t      k_commit;
    uint64_t      verworfen_drop, ul_zu_spaet, ul_ohne_commit;
    /* Zählung (Sekundenzeile) */
    uint64_t      worte_dl[4], worte_ul[4], worte_rund, worte_anmeld;   /* Treffer mit eigener EK je Bündelung */
    pl_c1_mess    dl_s, sref_s;               /* DL-Pakete mit richtiger Prüfsumme, SREF der Pakete Typ 10 */
    int           merk_da;
    pl_c1_stat    merk;
    pl_c1_zaehler z_merk;
    ngm_ue_stat   m_merk;
    uint64_t      st_ra_m, brueche_m, verworfen_drop_m, ul_zu_spaet_m, ul_ohne_commit_m;
    uint64_t      wdl_m[4], wul_m[4], wrund_m, wanmeld_m;
    uint64_t      t0_us;
} ngue_mac;
static ngue_mac UM;
static struct { int da; ngm_ue_stat m; } C3M;              /* C3: Merkstand der MAC-Zähler für "[UE] C3 MAC …" */
static struct { uint64_t spr, aus, pl, blind, vor; } TDM;                  /* C4c: Merkstand für "ta_dl …" in "[UE] C4 …" */

/* Schnittstelle zu hnap_ng_main.c und ng/tb/c1/c1_glue.c (Prototypen dort wiederholt; seit C2.12 auch in phy_pl.h) */
void pl_ngue_mac_einstellen(unsigned bereit_sf, double rest_hz, int sperre_aus);
void pl_ngue_mac_lo(pl_ngue *u, int aktiv, int offen);
void pl_ngue_mac_zeile(pl_ngue *u, char *buf, size_t len);

/* bereit_sf 0 bzw. rest_hz <= 0: Vorgabe NG_RA_BEREIT_SF bzw. NG_RA_REST_HZ */
void pl_ngue_mac_einstellen(unsigned bereit_sf, double rest_hz, int sperre_aus)
{
    UMC.bereit_sf = bereit_sf ? bereit_sf : NG_RA_BEREIT_SF;
    UMC.rest_hz = rest_hz > 0.0 ? rest_hz : NG_RA_REST_HZ;
    UMC.sperre_aus = sperre_aus ? 1 : 0;
}

void pl_ngue_mac_lo(pl_ngue *u, int aktiv, int offen)
{
    (void)u;
    UM.lo_aktiv = aktiv ? 1 : 0;
    UM.lo_offen = offen ? 1 : 0;
}

/* MAC-Zähler zum PL-Zähler k_pl eines Steuerbereichs (Kopf); führt den Versatz nach */
static uint32_t ue_mac_sfz(pl_ngue *u, uint32_t k_pl)
{
    const uint64_t t = pl_time_us(u->dev);
    if (!UM.sfz_da) {
        UM.sfz_da = 1;
        UM.off = 0;
    } else {
        const int32_t d = (int32_t)(k_pl - UM.k_pl);
        const uint64_t dt = t - UM.t_us;
        const uint32_t n = (uint32_t)((dt + NG_SF_US / 2u) / NG_SF_US);    /* verstrichene Unterrahmen */
        if (d < 1 || (uint32_t)d > n + 8u || (uint32_t)d + 8u < n) {
            /* Sprung der Rahmennummer: um die verstrichene Zeit weiter, sfz mod 8 = sf des Pakets */
            uint32_t a = (k_pl - UM.k_mac) & 7u;
            if (a == 0u) a = 8u;
            if (n > a) a += 8u * ((n - a + 4u) / 8u);
            UM.off = (UM.k_mac + a) - k_pl;
            UM.brueche++;
            if (UM.brueche <= 16u || (UM.brueche & 63u) == 0u)
                printf("[NG UE] Rahmennummer gesprungen (PL-Zähler %+d in %.1f ms): MAC-Zähler läuft um %u Unterrahmen weiter "
                       "(%llu. Sprung)\n", (int)d, (double)dt / 1000.0, (unsigned)a, (unsigned long long)UM.brueche);
        }
    }
    UM.k_pl = k_pl;
    UM.k_mac = k_pl + UM.off;
    UM.t_us = t;
    return UM.k_mac;
}

/* Sperre der Anmeldung (Kopf): 1 = RA-Burst erlaubt */
static int ue_ra_bereit(pl_ngue *u, const pl_pkt *sw)
{
    int32_t dth = 0;
    const unsigned kn = pl_ktx_lesen(u->dev, &dth);
    UM.ktx_n = kn;
    UM.ktx_hz = kn ? pl_ng_cfo_hz(dth) : 0.0;
    int jetzt = u->synced && sw != NULL && !sw->verloren && kn >= 1u;
    if (UM.lo_aktiv) jetzt = jetzt && !UM.lo_offen && fabs(UM.ktx_hz) < UMC.rest_hz;
    UM.bereit_n = jetzt ? UM.bereit_n + 1u : 0u;
    const int bereit = UMC.sperre_aus || UM.bereit_n >= UMC.bereit_sf;
    if (bereit != UM.bereit && !UM.angemeldet) {
        if (UM.ra_zeilen < 16u || (UM.ra_zeilen & 63u) == 0u) {
            if (bereit)
                printf("[NG UE] bereit zur Anmeldung nach %.1f s: NG_KTX n %u, Ablage %+.0f Hz%s\n",
                       (double)(pl_time_us(u->dev) - UM.t_start) / 1e6, kn, UM.ktx_hz,
                       UMC.sperre_aus ? " (Sperre aus, --ra-sofort)" :
                       UM.lo_aktiv ? " (LO-Nachstimmung eingeschwungen)" : " (ohne LO-Nachstimmung)");
            else
                printf("[NG UE] Anmeldung gesperrt: %s (NG_KTX n %u, Ablage %+.0f Hz)\n",
                       !u->synced ? "keine Synchronisation" : (!sw || sw->verloren) ? "Steuerbereich verloren" :
                       kn == 0u ? "Empfangskontext steht nicht" : UM.lo_offen ? "LO-Schritt steht aus" : "Ablage zu groß",
                       kn, UM.ktx_hz);
        }
        UM.ra_zeilen++;
    }
    UM.bereit = bereit;
    return bereit;
}
#endif

/* ------------------------------------------------------------------ Grundfunktionen */
pl_ngue *pl_ngue_neu(pl_dev *dev, const pl_cfg *cfg, const pl_c1_muster *m, void *mac)
{
    pl_ngue *u = calloc(1, sizeof *u);
    if (!u) return NULL;
    u->dev = dev;
    if (cfg) u->cfg = *cfg;
    else {
        pl_cfg_default(&u->cfg);
        u->cfg.sched_sym = PL_C1_SCHED_SYM;
    }
    u->cfg.ng_cfg |= HNAP_NG_CFG_SW_EN_MASK;
    if (m) u->m = *m;
    else pl_c1_muster_vorgabe(&u->m);
    /* C2: Musterbetrieb mit Tönen braucht ton_en (und bleibt bei harq_en = 0, c2_naht.md §9) */
    if (u->m.art != PL_C1_AUS && u->m.ton) u->cfg.ng_cfg |= HNAP_NG_CFG_TON_EN_MASK;
    u->kand_gesehen = -1;
    u->mac = mac;
    u->bs_rxgain = -128;
    u->bs_txgain = -128;
    return u;
}

void pl_ngue_muster_setzen(pl_ngue *u, const pl_c1_muster *m)
{
    u->m = *m;
    if (!pl_ngue_ton(u)) u->m.ton = 0;                      /* C2: ton_en lässt sich im Lauf nicht einschalten */
    u->kand_gesehen = -1;
}

/* ------------------------------------------------------------------ C4 (Kopf "Meilenstein C4") */
/* NG_PEGEL.soll zu d4 nach RP5: d4 − 4 · grob, begrenzt auf 0 … 127 */
static unsigned ue_c4_digital(const pl_ngue *u, unsigned d4)
{
    const int d = (int)d4 - 4 * u->grob_db;
    return d < 0 ? 0u : d > 127 ? 127u : (unsigned)d;
}

/* geschriebener Stellbefehl wirksam? (NG_STELL_AB.wirksam, scharf gelöscht) */
static void ue_c4_wirksam(pl_ngue *u)
{
    if (!u->stell_offen) return;
    const uint32_t v = pl_rd(u->dev, HNAP_REG_NG_STELL_AB);
    if ((v & HNAP_NG_STELL_AB_WIRKSAM_MASK) && !(v & HNAP_NG_STELL_AB_SCHARF_MASK)) {
        u->stell_offen = 0;
        u->c4.stell_wirksam++;
    }
}

#if HNAP_NG_MAC
/* NG_KTX_CFG mit dem Bit mitteln */
static void ue_c4_mitteln(pl_ngue *u, int m)
{
    m = m ? 1 : 0;
    if (m == u->mitteln_wr) return;
    const uint32_t basis = u->cfg.ng_ktx_cfg ? u->cfg.ng_ktx_cfg : pl_ng_ktx_cfg_wert(0, 0, 0, PL_C4_SH_MAX, 0u);
    pl_wr(u->dev, HNAP_REG_NG_KTX_CFG, (basis & ~HNAP_NG_KTX_CFG_MITTELN_MASK) | (m ? HNAP_NG_KTX_CFG_MITTELN_MASK : 0u));
    u->mitteln_wr = m;
    u->c4.mitteln_wr++;
}

/* je ngm_ue_register (c4_naht.md §9 "UE je Lauf"): Stellbefehl, NG_KTX_CFG.mitteln, hg_neu, lo_schritt_hz. Mit fein ruht
 * TIMING_ADVANCE (*ta bleibt beim zuletzt geschriebenen Wert). Ein Stellbefehl wird nur einmal geschrieben: ngm_ue_register
 * kommt je Lauf mehrmals und meldet stell = 1 bis zum nächsten Steuerbereich. */
/* C4d (cfg.sync_eng, --sync-eng 1): Wache über das Annahmefenster der Synchronisation.
 * Befund (Gerät 2026-11-30, Mitschnitt spur4_sync.txt, 662 Rahmen mit Fenster 4): der Erkenner meldet etwa alle 45 s einen
 * Rahmen um +2 Abtastwerte falsch und verpasst den nächsten (Raster zwei Rahmen lang 2 Abtastwerte spät, im UL Stöße
 * falscher Schlitze), etwa alle 11 s einen um +1 kurz vor dem regulären Rastersprung. Mit festem Fenster 1 fallen die +2
 * weg, aber nach "+1, dann wahr −2" hängt das Raster bis zum Verlust (16 Rahmen) fest.
 * Regel: Fenster 1 (NG_SYNC von cfg.ng_sync). Melden zwei verworfene Akquisitionen in Folge dieselbe Lage (± 1, Betrag
 * höchstens PL_SYNC_FENSTER; Rahmen ohne Akquisition dazwischen zählen nicht), stimmt das Raster nicht: Fenster auf
 * PL_SYNC_FENSTER, bis das PL eine Akquisition annimmt, dann wieder 1. Ein einzelner Fehlgriff öffnet nichts. */
static void ue_sync_wache(pl_ngue *u)
{
    if (!u->cfg.sync_eng) return;
    const uint32_t cs = pl_rd(u->dev, HNAP_REG_CNT_SYNC), ca = pl_rd(u->dev, HNAP_REG_CNT_SYNC_ABGEL);
    if (!u->syw.da) {
        u->syw.da = 1;
        u->syw.cs = cs;
        u->syw.ca = ca;
        return;
    }
    if (cs != u->syw.cs) {                                      /* angenommen: das Raster stimmt wieder */
        u->syw.cs = cs;
        u->syw.n = 0;
        if (u->syw.offen) {
            pl_write_ng_sync(u->dev, u->cfg.ng_sync);
            u->syw.offen = 0;
        }
    }
    if (ca != u->syw.ca) {                                      /* verworfen: Lage merken */
        u->syw.ca = ca;
        const int d = (int8_t)HNAP_FLD_GET(pl_rd(u->dev, HNAP_REG_SYNC_ST), HNAP_SYNC_ST_DT_ABGEL);
        const int nah = abs(d) <= (int)PL_SYNC_FENSTER;
        u->syw.n = nah ? ((u->syw.n && abs(d - u->syw.d) <= 1) ? u->syw.n + 1 : 1) : 0;
        u->syw.d = d;
        if (u->syw.n >= 2 && !u->syw.offen) {
            pl_write_ng_sync(u->dev, (u->cfg.ng_sync & ~HNAP_NG_SYNC_FENSTER_MASK) |
                                         HNAP_FLD_PREP(HNAP_NG_SYNC_FENSTER, PL_SYNC_FENSTER));
            u->syw.offen = 1;
            u->syw.geoeffnet++;
        }
    }
}

/* C4f: Schritt des Rasters seit dem vorigen Steuerpaket in Abtastwerten = Lage (SYNC_ST.dt) der seither angenommenen
 * Akquisition, für ngm_sw_paket.raster_dt (Kopf ngm_ue.c bei NGM_DL_PL_PASST_Q). Je Rahmen gibt es höchstens eine, je
 * Unterrahmen einen Aufruf; zählt CNT_SYNC um mehr als 1 weiter (Pause der Software) oder liegt dt außerhalb des
 * weitesten Fensters (erste Akquisition nach der freien Suche), ist der Schritt nicht bekannt und gilt als 0 – dann
 * greift der Notanker des Schätzers. */
static int ue_raster_dt(pl_ngue *u)
{
    const uint32_t cs = pl_rd(u->dev, HNAP_REG_CNT_SYNC);
    if (!u->rst.da) { u->rst.da = 1; u->rst.cs = cs; return 0; }
    const uint32_t n = cs - u->rst.cs;
    u->rst.cs = cs;
    if (n != 1u) return 0;
    const int d = (int8_t)HNAP_FLD_GET(pl_rd(u->dev, HNAP_REG_SYNC_ST), HNAP_SYNC_ST_DT);
    return (d >= -(int)PL_SYNC_FENSTER && d <= (int)PL_SYNC_FENSTER) ? d : 0;
}

static void ue_c4_mac(pl_ngue *u, const ngm_ue_regs *r, uint32_t *ta)
{
    ue_sync_wache(u);                                          /* C4d */
    if (u->cfg.fein) *ta = u->ta_wr;
    ue_c4_wirksam(u);
    u->pegel_mac = r->pegel;
    if (r->stell) {
        int t8 = r->angemeldet ? (int)r->ta8 + 8 * u->cfg.ta_korr : 0;
        if (t8 < 0) t8 = 0;
        if (t8 > 0xFFFF) t8 = 0xFFFF;
        const unsigned dig = ue_c4_digital(u, r->pegel);
        if (!u->stell_da || r->stell_sfz != u->stell_sfz_wr || (unsigned)t8 != u->ta8_wr || dig != u->pegel_wr) {
            const uint32_t k = r->stell_sfz - UM.off;          /* PL-Zähler (frame << 3) | sf (ue_mac_sfz) */
            pl_write_stell(u->dev, (unsigned)t8, dig, (k >> 3) & 0xFFFFu, k & 7u);
            u->stell_da = 1;
            u->stell_offen = 1;
            u->stell_sfz_wr = r->stell_sfz;
            u->ta8_wr = (unsigned)t8;
            u->pegel_wr = dig;
            u->c4.stell_wr++;
        }
    }
    ue_c4_mitteln(u, u->cfg.mitteln_opt ? u->cfg.mitteln_opt == 2 : r->mitteln);
    if (r->hg_neu) pl_ngue_hg_neu(u);
    if (r->lo_schritt_hz == 0) u->lo_lauf = 0;                 /* neuer Lauf (c4_lauf der MAC setzt den Schritt zurück) */
    else if (r->lo_schritt_hz != u->lo_lauf) {
        u->lo_zuschlag_hz += r->lo_schritt_hz - u->lo_lauf;
        u->lo_lauf = r->lo_schritt_hz;
        u->c4.lo_zuschlaege++;
    }
}
#endif

/* NG_UE_ID und TIMING_ADVANCE (nur bei Änderung schreiben); C2: danach UE_TON (nur bei Änderung) und NG_HARQ.clr (Kopf) */
static void ue_register(pl_ngue *u)
{
    uint32_t id = 0, ta = 0, ton = u->ue_ton_wr;
    int harq_rs = -1;                                        /* Pegel harq_ruecksetzen der MAC, −1 = keiner */
    int sond = 0;                                            /* C4b: UE_TON.sond in diesem Aufruf schreiben */
    if (u->m.art != PL_C1_AUS) {
        id = HNAP_FLD_PREP(HNAP_NG_UE_ID_EK, u->m.ek) | HNAP_NG_UE_ID_ASSOCIATED_MASK;
        if (ue_sb_lesen_muster(u)) id |= HNAP_NG_UE_ID_SB_LESEN_MASK;   /* C3: Systemblock lesen (Kopf) */
        int t = u->m.ta;
        if (t < 0) t = 0;
        ta = (uint32_t)t & HNAP_TIMING_ADVANCE_TA_MASK;
        if (pl_ngue_c4(u) && u->m.ta8_ein) ta = u->ta_wr;   /* C4: Zeitvorhalt über NG_TA (pl_ngue_start) */
        if (pl_ngue_ton(u))
            ton = u->m.ton ? pl_ue_ton_wert(0, 1, (unsigned)(u->m.ton - 1), u->m.srton) : pl_ue_ton_wert(0, 0, PL_QART_AUS, 0u);
    }
#if HNAP_NG_MAC
    else if (u->mac) {
        ngm_ue_regs r;
        memset(&r, 0, sizeof r);
        ngm_ue_register((const ngm_ue *)u->mac, &r);
        id = HNAP_FLD_PREP(HNAP_NG_UE_ID_EK, r.ek) | HNAP_FLD_PREP(HNAP_NG_UE_ID_ASSOCIATED, r.angemeldet ? 1u : 0u) |
             HNAP_FLD_PREP(HNAP_NG_UE_ID_BC, r.rund_lesen ? 1u : 0u);
        if (pl_ngue_c3(u) && r.sb_lesen) id |= HNAP_NG_UE_ID_SB_LESEN_MASK;   /* C3: NG_UE_ID[18] (ngm_phy.h) */
        int t = r.angemeldet ? r.ta + u->cfg.ta_korr : 0;
        if (t < 0) t = 0;
        ta = (uint32_t)t & HNAP_TIMING_ADVANCE_TA_MASK;
        if (r.angemeldet && (u->ue_rach_wr & HNAP_UE_RA_SEND_MASK)) {   /* angemeldet: offenen RA zurücknehmen (C3.20: UE_RA) */
            pl_wr(u->dev, HNAP_REG_UE_RA, 0);
            u->ue_rach_wr = 0;
        }
        if (pl_ngue_ton(u)) ton = pl_ue_ton_wert(r.sr, r.sr_t1, r.quittungsart, r.sr_ton);   /* C2 (ngm_phy.h) */
        if (pl_ngue_harq(u)) harq_rs = r.harq_ruecksetzen ? 1 : 0;
        if (pl_ngue_c4(u)) ue_c4_mac(u, &r, &ta);           /* C4 (Kopf "Meilenstein C4") */
        if (pl_ngue_c4(u) && r.g_gilt)                      /* C4b: NG_UE_ID[24], [23:20] (phy_pl.h, C4b) */
            id |= HNAP_FLD_PREP(HNAP_NG_UE_ID_GRUPPE, r.gruppe) | HNAP_NG_UE_ID_G_GILT_MASK;
        if (pl_ngue_c4(u) && pl_ngue_ton(u) && r.sond && (!u->sond_da || r.sond_sfz != u->sond_sfz_wr)) {
            sond = 1;                                       /* C4b: einmal je Sondierung (ngm_ue_regs.sond_sfz) */
            u->sond_da = 1;
            u->sond_sfz_wr = r.sond_sfz;
        }
        if ((int)r.angemeldet != UM.angemeldet || (r.angemeldet && r.ek != UM.ek)) {
            /* am Gerät sichtbar: Anmeldung mit EK und Zeitvorhalt aus der Anmeldeantwort (= rach_timing der BS) */
            ngm_ue_stat ms;
            ngm_ue_statistik((const ngm_ue *)u->mac, &ms);
            if (r.angemeldet) {
                printf("[NG UE] angemeldet: EK 0x%04x, Zeitvorhalt der BS %d Abtastwerte, ta_korr %+d -> TIMING_ADVANCE %u, "
                       "UL_OFFSET_SMP %d (%llu. Anmeldung, %llu RA-Bursts)\n", (unsigned)r.ek, r.ta, u->cfg.ta_korr,
                       (unsigned)ta, u->cfg.ul_offset_smp, (unsigned long long)ms.anmeldungen,
                       (unsigned long long)ms.ra_gesendet);
                if (u->cfg.fein)                             /* C4m: Anfangsdämpfung aus der Antwort, leise Anfragen */
                    printf("[NG UE] Anfangsdämpfung aus der Anmeldeantwort %.2f dB; Anfragen bisher %llu, davon leise %llu\n",
                           0.25 * (double)r.pegel, (unsigned long long)ms.ra_gesendet, (unsigned long long)ms.ra_leise);
            }
            else
                printf("[NG UE] Anmeldung beendet (EK 0x%04x; Anmeldung verloren %llu-mal, Abmeldungen %llu) - neue Anmeldung "
                       "über RA\n", UM.ek, (unsigned long long)ms.anmeldung_verloren, (unsigned long long)ms.abmeldungen);
            UM.angemeldet = r.angemeldet ? 1 : 0;
            UM.ek = r.ek;
            UM.ra_zeilen = 0;
        }
    }
#endif
    if (id != u->ue_id_wr) { pl_wr(u->dev, HNAP_REG_NG_UE_ID, id); u->ue_id_wr = id; }
    if (ta != u->ta_wr) { pl_wr(u->dev, HNAP_REG_TIMING_ADVANCE, ta); u->ta_wr = ta; }
    if (ton != u->ue_ton_wr) {                               /* C2: nur mit ton_en verschieden (Kopf) */
        if ((ton & HNAP_UE_TON_SR_MASK) && !(u->ue_ton_wr & HNAP_UE_TON_SR_MASK)) u->c2.sr_gesetzt++;
        pl_write_ue_ton(u->dev, ton | (sond ? HNAP_UE_TON_SOND_MASK : 0u));   /* C4b: sond geht mit */
        u->ue_ton_wr = ton;
        u->c2.ue_ton_wr_n++;
        if (sond) { u->c4.sond_wr++; sond = 0; }
    }
    if (sond) {                                              /* C4b (B20): allein sond – sr nach dem Stand des PL */
        const uint32_t v = pl_read_ue_ton(u->dev);
        pl_write_ue_ton(u->dev, (u->ue_ton_wr & ~HNAP_UE_TON_SR_MASK) | (v & HNAP_UE_TON_SR_MASK) | HNAP_UE_TON_SOND_MASK);
        u->c4.sond_wr++;
        u->c2.ue_ton_wr_n++;
    }
    if (harq_rs >= 0) {                                      /* C2: NG_HARQ.clr bei der Flanke 0 -> 1 (einmal) */
        if (harq_rs && !UT.harq_alt) {
            pl_harq_ruecksetzen(u->dev);
            u->c2.harq_clr++;
        }
        UT.harq_alt = harq_rs;
    }
}

int pl_ngue_start(pl_ngue *u)
{
    if (u->m.art == PL_C1_AUS && !u->mac) {
        fprintf(stderr, "[NG UE] weder Musterbetrieb noch MAC (hnap_ng ohne NG_MAC=1 übersetzt?)\n");
        return -1;
    }
    /* C3: NG_UE_ID mit sb_lesen schon vor CTRL (c3_naht.md §12 "Start"): derselbe Wert, den ue_register gleich danach bildet */
    if (pl_ngue_c3(u)) {
        uint32_t id0 = 0;
        if (u->m.art != PL_C1_AUS) id0 = pl_ng_ue_id_wert_c3(u->m.ek, 1, 0, ue_sb_lesen_muster(u));
#if HNAP_NG_MAC
        else if (u->mac) {
            ngm_ue_regs r0;
            memset(&r0, 0, sizeof r0);
            ngm_ue_register((const ngm_ue *)u->mac, &r0);
            id0 = pl_ng_ue_id_wert_c3(r0.ek, r0.angemeldet, r0.rund_lesen, r0.sb_lesen);
        }
#endif
        u->cfg.ng_ue_id = id0;
    }
    u->ue_id_wr = pl_ngue_c3(u) ? u->cfg.ng_ue_id : 0u;   /* pl_init_common schreibt NG_UE_ID (C3: mit sb_lesen) und TA = 0 */
    u->ta_wr = 0;
    memset(&u->c3, 0, sizeof u->c3);  /* C3: Zähler (auch beim Neustart der Software im Prüfstand) */
    memset(&u->c4, 0, sizeof u->c4);  /* C4: Zähler und Stand der Stellbefehle (pl_init_common: NG_TA = NG_PEGEL = 0) */
    u->stell_da = u->stell_offen = 0;
    u->stell_sfz_wr = 0;
    u->ta8_wr = u->pegel_wr = u->pegel_mac = 0;
    u->grob_db = 0;
    u->lo_lauf = u->lo_zuschlag_hz = 0;
    u->sond_da = 0;                                          /* C4b */
    u->sond_sfz_wr = 0;
    u->mitteln_wr = pl_ngue_c4(u) ? (int)HNAP_FLD_GET(u->cfg.ng_ktx_cfg, HNAP_NG_KTX_CFG_MITTELN) : 0;
    u->ue_rach_wr = 0;
    u->ue_ton_wr = 0;                 /* C2: pl_init_common schreibt UE_TON = 0 (nur mit harq_en/ton_en) */
    u->sync_thr_wr = 0;               /* C3-Nachtrag: pl_init_common schreibt SYNC_THR = cfg.sync_thr (nur ≠ 0) */
    memset(&UT, 0, sizeof UT);        /* C2: Buch der Tonregel, Pegel harq_ruecksetzen */
    memset(&UZ, 0, sizeof UZ);        /* Laufzeitmessung (Kopf) */
#if HNAP_NG_MAC
    memset(&UM, 0, sizeof UM);        /* auch beim Neustart der Software (Prüfstand); Einstellungen UMC bleiben */
#endif
    int r = pl_init_common(u->dev, &u->cfg, 0x3u,
                           PL_IRQ_RXQ_NE | PL_IRQ_DLCTRL | PL_IRQ_SYNC_GAIN | PL_IRQ_SYNC_LOSS | PL_IRQ_LATE | PL_IRQ_ERR);
    if (r == 0) {
        if (u->cfg.sync_thr) {                              /* C3-Nachtrag (Kopf): Wert des Starts (vor CTRL geschrieben) */
            u->sync_thr_wr = u->cfg.sync_thr;
            if (u->haken_thr) u->haken_thr(u->haken_arg, u->cfg.sync_thr, "start");
        }
        pl_c1_zaehler_lesen(u->dev, &u->z_merk);
        u->merk_da = 1;
        if (pl_ngue_harq(u) || pl_ngue_ton(u)) pl_c2_zaehler_lesen(u->dev, &u->z2_merk);   /* C2: CNT_TON, CNT_HARQ_KOMB */
        u->t0_us = pl_time_us(u->dev);                      /* C3: Zeit der Zeilen "[UE] C3 <t> s" (nur die Uhr) */
        u->c3_merk_da = 0;
        if (pl_ngue_c3(u)) {                                /* C3: Zeilen zählen ab dem Start (nur Lesezugriffe) */
            pl_sync_lesen(u->dev, &u->sy_merk);
            u->cnt_merk[0] = pl_rd(u->dev, HNAP_REG_CNT_SYNC);
            u->cnt_merk[1] = pl_rd(u->dev, HNAP_REG_CNT_CRC_OK_SYNCINFO);
            u->cnt_merk[2] = pl_rd(u->dev, HNAP_REG_CNT_CRC_BAD_SYNCINFO);
            u->cnt_merk[3] = pl_rd(u->dev, HNAP_REG_CNT_CRC_OK_RACH);
            u->cnt_merk[4] = pl_rd(u->dev, HNAP_REG_CNT_CRC_BAD_RACH);
            u->cnt_merk[5] = pl_rd(u->dev, HNAP_REG_CNT_RACH);
            memset(&u->c3_merk, 0, sizeof u->c3_merk);
            u->c3_merk_da = 1;
        }
#if HNAP_NG_MAC
        if (u->m.art == PL_C1_AUS && u->mac) {
            UM.z_merk = u->z_merk;
            UM.drop_merk = u->z_merk.commit_drop;
            UM.drop_da = 1;
            ngm_ue_statistik((const ngm_ue *)u->mac, &UM.m_merk);
            UM.t0_us = UM.t_start = pl_time_us(u->dev);
            UM.merk_da = 1;
            C3M.m = UM.m_merk;                              /* C3: "[UE] C3 MAC …" ab dem Start */
            C3M.da = 1;
        }
#endif
        ue_register(u);
        u->c4_merk_da = 0;
        if (pl_ngue_c4(u)) {                                /* C4: Musterbetrieb --ta8/--pegel, Zeilen ab dem Start */
            if (u->m.art != PL_C1_AUS && (u->m.ta8_ein || u->m.pegel)) {
                u->ta8_wr = u->m.ta8_ein ? u->m.ta8 : 8u * (unsigned)(u->m.ta < 0 ? 0 : u->m.ta);
                u->pegel_wr = u->m.pegel;
                pl_write_stell(u->dev, u->ta8_wr, u->pegel_wr, 0u, 0u);   /* schon erreicht: sofort fällig */
                u->stell_offen = 1;
            }
            u->ktx_neu_merk = pl_rd(u->dev, HNAP_REG_CNT_KTX_NEU);
            memset(&u->c4_merk, 0, sizeof u->c4_merk);
            u->c4_merk_da = 1;
            if (u->cfg.sond_periode || u->cfg.gruppen) u->sond_cnt_merk = pl_rd(u->dev, HNAP_REG_CNT_SOND);   /* C4b */
        }
    }
    return r;
}

/* ------------------------------------------------------------------ Zeitschutz (wie phy_pl_ue.c:152-170) */
static unsigned ue_last_sym(const pl_ngue *u)
{
    unsigned lead = HNAP_FLD_GET(u->cfg.ptt, HNAP_PTT_LEAD);
    return PL_SF_SYM - u->cfg.latch_lead - (lead + 1u + 67u) / 68u - 1u;
}

static int ue_zeit_ok(pl_ngue *u, unsigned sf)
{
    uint32_t now = pl_rd(u->dev, HNAP_REG_TB_TX);
    UZ.tb_letzt = now;                                       /* Laufzeitmessung: Symbol der letzten Lesung (Kopf) */
    return pl_tb_sf(now) == (sf + PL_SF_RAHMEN - 1u) % PL_SF_RAHMEN && pl_tb_sym(now) < ue_last_sym(u);
}

static int ue_run_check(pl_ngue *u)
{
    if (!u->run_active || !u->run_ok) return 0;
    if (!ue_zeit_ok(u, u->run_sf)) {
        u->run_ok = 0;
        u->st.sched_late_abort++;
        return 0;
    }
    return 1;
}

/* UL-Schlitze schreiben: daten[s] (len[s] Byte) für jedes Bit s von maske; 1 = COMMIT gegeben */
static int ue_ul_schreiben(pl_ngue *u, unsigned sf, unsigned maske, const uint8_t *const daten[4], const unsigned len[4],
                           const unsigned stufe[4], const unsigned rv[4])
{
    int commit = 0;
    if (!maske) return 0;
    if (!ue_zeit_ok(u, sf)) { u->st.sched_late_skip++; return 0; }
    u->run_active = 1;
    u->run_ok = 1;
    u->run_sf = sf;
    u->run_par = sf & 1u;
    uint32_t desc = 0;
    for (unsigned s = 0; s < 4; s++) {
        if (!((maske >> s) & 1u) || !daten[s] || len[s] == 0) continue;
        if (!ue_run_check(u)) break;
        pl_write_txmem(u->dev, u->run_par, s, daten[s], len[s]);
        desc |= pl_ng_desc_byte(stufe[s], rv[s]) << (8u * s);
    }
    if (desc && ue_run_check(u)) {
        pl_wr(u->dev, u->run_par ? HNAP_REG_TX_DESC1 : HNAP_REG_TX_DESC0, desc);
        if (ue_run_check(u)) {
            pl_wr(u->dev, HNAP_REG_COMMIT, 1u << u->run_par);
            u->st.commits++;
            commit = 1;
            if (UZ.t_da) {                                   /* Laufzeitmessung: Interrupt Steuerbereich bis COMMIT (Kopf) */
                const uint64_t us = pl_time_us(u->dev) - UZ.t_irq;
                const unsigned sym = pl_tb_sym(UZ.tb_letzt);
                zeit_add(&UZ.ges, us, sym);
                zeit_add(&UZ.zeile, us, sym);
                zeit_add(&UZ.mac, us, sym);
                UZ.t_da = 0;
            }
        }
    }
    u->run_active = 0;
    return commit;
}

/* ------------------------------------------------------------------ Empfang */
static void ue_dl_paket(pl_ngue *u, const pl_pkt *p)
{
    pl_c1_stat *c = &u->c1;
    const unsigned st = p->stufe & 15u;
    c2_w5_zaehlen(&u->c2, p);                                /* C2: Sendungen je Block, Erstsendung (nur Zähler) */
    if (pl_ngue_ton(u) && p->crc_ok && !p->verloren && p->len)   /* C2: Buch der Tonregel */
        ut_paket(u->sfz_da ? sfz_naechst(u->sfz, p->frame, 16, p->sf) : (((uint32_t)p->frame << 3) | p->sf), p->slot);
    if (p->verloren) {
        c->rx_verl[st]++;
        c->rx_verl_art[p->verloren < PL_VERL_ARTEN ? p->verloren : 0u]++;
    } else {
        pl_c1_mess_add(&c->dat, p);
        pl_c1_mess_add(&c->dat_iv, p);
        if (u->m.art != PL_C1_AUS) {
            int e = pl_c1_muster_pruefen(p, 0, NULL);
            if (p->kennung != u->m.ek) c->rx_fremd++;
            if (e == 0) c->rx_ok[st]++;
            else if (e == 1) c->rx_falsch[st]++;
            else c->rx_muster[st]++;
        } else {
            if (p->crc_ok) c->rx_ok[st]++;
            else c->rx_falsch[st]++;
        }
    }
#if HNAP_NG_MAC
    if (u->m.art == PL_C1_AUS && u->mac) {
        ngm_rx_paket r;
        const uint32_t k_pl = u->sfz_da ? sfz_naechst(u->sfz, p->frame, 16, p->sf) : (((uint32_t)p->frame << 3) | p->sf);
        if (!p->verloren && p->crc_ok && p->len) pl_c1_mess_add(&UM.dl_s, p);     /* Sekundenzeile */
        mac_rx_paket(p, k_pl + UM.off, &r);               /* derselbe Versatz wie der Steuerbereich (Kopf) */
        ngm_ue_paket((ngm_ue *)u->mac, &r);
        ue_register(u);
    }
#endif
}

/* C3: Paket 0xA7 Typ 11 "Systemblock" (Kopf der Datei; Festlegung "Inhalt abweichend" in phy_pl.h, Abschnitt C3) */
static void ue_systemblock(pl_ngue *u, const pl_pkt *p)
{
    pl_c3_stat *c = &u->c3;
    pl_sb s;
    const int da = pl_pkt_sb(p, &s);
    const uint32_t k_pl = u->sfz_da ? sfz_naechst(u->sfz, p->frame, 16, p->sf) : (((uint32_t)p->frame << 3) | p->sf);
    const uint64_t t = pl_time_us(u->dev);
    c->sb_pakete++;
    if (p->verloren == PL_VERL_NICHT_HOERBAR) {
        c->sb_nicht_hoerbar++;                           /* U1 von UL-SF0 gesendet (c3_naht.md §0 Nr. 13) */
    } else if (p->verloren || !da) {
        c->sb_verloren++;
    } else if (!s.crc_ok) {
        c->sb_falsch++;
    } else {
        ngm_sb f;
        ngm_sb_unpack(ngm_sb_nutz(s.block), &f);
        c->sb_gueltig++;
        int abw = 0;
        if (u->m.art != PL_C1_AUS) abw = (f.zelle != (uint8_t)u->m.zelle);   /* Musterbetrieb: erwartete Zelle */
        else if (c->sb_da) abw = (f.zelle != c->sb_zelle);                     /* MAC: die des vorigen gültigen Blocks */
        if (c->sb_da) {                                  /* Rahmennummer über die verstrichene Zeit (136 ms je Rahmen) */
            const uint32_t d = (uint32_t)((t - c->sb_t_us + 68000u) / 136000u);
            if ((uint8_t)(c->sb_rahmen + d) != f.rahmen) abw = 1;
        }
        if (abw) c->sb_abweichend++;
        c->sb_da = 1;
        c->sb_sfz = k_pl;
        c->sb_t_us = t;
        c->sb_zelle = f.zelle;
        c->sb_rahmen = f.rahmen;
        c->sb_bs_tx = f.bs_tx;
        c->sb_ra_ziel = f.ra_ziel;
        c->sb_b_kode = f.b_kode;
        c->sb_ra_offen = f.ra_offen;
        u->bs_txgain = -(int)f.bs_tx;                    /* Sendepegelregel aus dem Systemblock statt Sync-Info (Kopf; C3.20: immer) */
        u->bs_rxgain = (int)f.ra_ziel;
    }
    if (!p->verloren && da) {
        pl_c1_mess_add(&c->sb_mess, p);
        pl_c1_mess_add(&c->sb_mess_iv, p);
    }
#if HNAP_NG_MAC
    if (u->m.art == PL_C1_AUS && u->mac) {
        ngm_sb_paket sp;
        memset(&sp, 0, sizeof sp);
        sp.sfz = k_pl + UM.off;                          /* derselbe Zähler wie ngm_sw_paket.sfz (Kopf) */
        sp.crc_ok = (uint8_t)(da && s.crc_ok ? 1u : 0u);
        sp.verloren = (uint8_t)p->verloren;
        sp.block = s.block;
        sp.snr_db = pl_ng_snr_db(p->sum_yg, p->sum_yu);
        sp.tau8 = p->tau;
        sp.cfo_hz = pl_ng_cfo_hz(p->cfo);
        ngm_ue_systemblock((ngm_ue *)u->mac, &sp);
    }
#endif
    if (u->haken_sb) u->haken_sb(u->haken_arg, u, p, k_pl);
}

/* C3: Neusuche erzwingen (c3_naht.md §12, §11 Y11): cfg.neusuche_sf Steuerbereiche in Folge ohne Signal (Paket Typ 10 fehlt,
 * ist verloren oder SNR der SREF unter PL_C3_SIGNAL_MIN_DB) -> NG_SYNC.neu, einmal je Verlust (erst nach einem Steuerbereich
 * mit Signal wieder). Wirkt erst ab Stufe 2 (ng_slotctl); C3.20: ohne ra_alt. */
static void ue_neusuche(pl_ngue *u, const pl_pkt *sw)
{
    pl_c3_stat *c = &u->c3;
    if (!pl_ngue_c3(u) || u->cfg.neusuche_sf == 0u) return;
    const double snr = (sw && !sw->verloren) ? pl_ng_snr_db(sw->sum_yg, sw->sum_yu) : NAN;
    if (!isnan(snr) && snr >= PL_C3_SIGNAL_MIN_DB) {
        c->ohne_signal = 0;
        c->neusuche_offen = 0;
        return;
    }
    if (c->ohne_signal < 0xFFFFFFFFu) c->ohne_signal++;
    if (c->ohne_signal >= u->cfg.neusuche_sf && !c->neusuche_offen) {
        ue_sync_thr(u, PL_SYNC_THR_FREI, "neusuche");       /* C3-Nachtrag (Kopf): freie Schwelle vor NG_SYNC.neu */
        pl_sync_neu(u->dev);
        c->neusuche++;
        c->neusuche_offen = 1;
        if (c->neusuche <= 16u || (c->neusuche & 63u) == 0u)
            printf("[NG UE] Neusuche erzwungen: %u Steuerbereiche in Folge ohne Signal (NG_SYNC.neu, %llu-mal)\n", c->ohne_signal,
                   (unsigned long long)c->neusuche);
    }
}

/* C3, Musterbetrieb: Anfrage alle m.anfrage_n Rahmen (phy_pl.h pl_c1_muster.anfrage_n) – Ring vor dem Bit wie mit MAC */
static void ue_muster_anfrage(pl_ngue *u)
{
    uint8_t ring[PL_RING_BYTES];
    if (pl_rd(u->dev, HNAP_REG_UE_RA) & HNAP_UE_RA_SEND_MASK) return;   /* voriger Burst noch nicht gesendet (C3.20: UE_RA) */
    memset(ring, 0, sizeof ring);
    (void)ngm_ra_ring(ngm_ra_block(ngm_ra_pack(PL_C3_RA_KENNUNG(u->m.ek), 0u)), ring);
    pl_write_ring(u->dev, 0, 0, ring);
    pl_write_ue_ra(u->dev, PL_RA_L, 1);
    u->ue_rach_wr = HNAP_UE_RA_SEND_MASK | PL_RA_L;
    u->c3.anfragen++;
}

static void ue_steuer_aus(pl_ngue *u, uint32_t K, unsigned sf, const pl_pkt *sw, int senden);

static void ue_leeren(pl_ngue *u)
{
    static pl_pkt p;
    uint32_t lvl = pl_rd(u->dev, HNAP_REG_RXQ_LEVEL);
    while (lvl) {
        int r = pl_read_pkt(u->dev, &p, &lvl);
        if (r < 0) { fprintf(stderr, "[NG UE] RXQ: Paketanfang fehlt (W0 0x%08x)\n", p.w[0]); break; }
        if (r == 0) break;
        u->st.pkt[p.type & 15u]++;
        if (!p.crc_ok) u->st.pkt_crc_bad[p.type & 15u]++;
        u->st.pkt_bytes += p.len;
        pl_stats_ng(&u->st, &p);
        if (p.c && p.type == HNAP_RXQ_TYPE_SW) {
            /* ein noch nicht ausgewertetes Paket (Interrupt verpasst): nur zählen, Senden ist dafür zu spät */
            if (u->sw_da) ue_steuer_aus(u, u->sw_sfz, u->sw.sf, &u->sw, 0);
            u->sfz = u->sfz_da ? sfz_naechst(u->sfz, p.frame, 16, p.sf) : (((uint32_t)p.frame << 3) | p.sf);
            u->sfz_da = 1;
            u->sw = p;
            u->sw_sfz = u->sfz;
            u->sw_da = 1;
        } else if (p.c && (p.type == PL_PKT_DL_UNI || p.type == PL_PKT_DL_BRC)) {
            ue_dl_paket(u, &p);
        } else if (p.c && p.type == HNAP_RXQ_TYPE_SB) {
            ue_systemblock(u, &p);                       /* C3: vor ngm_ue_steuer desselben Laufs (Kopf) */
        } else if (!p.ng && p.type == PL_PKT_SYNCINFO) {
            if (p.crc_ok && p.len >= 2) {                /* H/phy/phy_ue.c:341-346 */
                u->bs_rxgain = (int8_t)p.b[0];
                u->bs_txgain = (int8_t)p.b[1];
            }
        } else if (!p.ng && p.type == PL_PKT_OVF) {
            u->st.ovf_marks++;
        }
        if (u->haken_rx) u->haken_rx(u->haken_arg, u, &p);
        if (!lvl) lvl = pl_rd(u->dev, HNAP_REG_RXQ_LEVEL);
    }
}

/* ------------------------------------------------------------------ Steuerbereich eines Unterrahmens */
/* Treffer zählen und (Musterbetrieb) dem erwarteten Wort zuordnen; UL-Zuteilung aus den Treffern mit EK und R = 1 */
static unsigned ue_treffer(pl_ngue *u, uint32_t K, unsigned sf, const pl_pkt *sw, unsigned st_ul[4], unsigned rv_ul[4])
{
    pl_c1_stat *c = &u->c1;
    pl_sw_treffer t[PL_SW_TREFFER_MAX];
    unsigned nt = sw ? pl_pkt_sw(sw, t, PL_SW_TREFFER_MAX) : 0u, maske = 0;
    if (sw) {
        c->sw_pakete++;
        if (sw->verloren) c->sw_verloren++;
        else {
            pl_c1_mess_add(&c->sref, sw);
            pl_c1_mess_add(&c->sref_iv, sw);
            if (sw->maske == 3u) c->sw_ku++;             /* Klasse KU: SE2 nicht gehört (Messpunkt c der Luftprobe 1) */
            if (sw->maske == 4u) u->c2.sw_kt++;          /* C2, Klasse KT: nur SE2 gehört (c2_naht.md §5.3) */
        }
        if (sw->verloren == PL_VERL_NICHT_HOERBAR) u->c2.sw_ktu++;   /* C2, Klasse KTU: kein Wort lesbar */
        if (nt) c->sw_treffer_pakete++;
    } else {
        c->sw_ohne_paket++;
    }
    for (unsigned i = 0; i < nt; i++) {
        c->treffer++;
        c->treffer_kand[t[i].kand < PL_SW_KANDIDATEN ? t[i].kand : 0u]++;
        c->treffer_art[t[i].art & 3u]++;
    }
    if (u->m.art != PL_C1_AUS) {
        /* Kandidat aus dem Wort (NDI = 8 | kand, phy_pl.h): das UE folgt einer Weiterschaltung der BS */
        for (unsigned i = 0; i < nt; i++) {
            if (t[i].art != 0) continue;
            ngm_sw w;
            ngm_dci_unpack(ngm_dci_nutz(t[i].block), &w);
            if (w.ndi & 8u) u->kand_gesehen = w.ndi & 7u;
        }
        pl_c1_muster me = u->m;
        int bekannt = 1;
        if (me.kand < 0 && me.al < 0) {
            if (u->kand_gesehen < 0) bekannt = 0;
            else me.kand = u->kand_gesehen;
        }
        pl_c1_wort ew[2];
        const unsigned ne = bekannt ? pl_c1_worte(&me, K, ew, NULL) : 0u;
        const int ku = u->u2_da && u->u2_sfz + 1u == K;    /* U2 von UL K − 1 gesendet: Klasse KU (Plan §1.2) */
        int getroffen[2] = { 0, 0 };
        for (unsigned i = 0; i < nt; i++) {
            if (t[i].art != 0) { c->unerwartet++; continue; }
            const unsigned r = (unsigned)((t[i].block >> 35) & 1u), se = pl_c1_kand_se(t[i].kand);
            int j = -1;
            for (unsigned e = 0; e < ne; e++)
                if (!getroffen[e] && ew[e].r == r && (se & ~pl_c1_kand_se(ew[e].kand)) == 0u) { j = (int)e; break; }
            if (j < 0) { c->unerwartet++; continue; }
            getroffen[j] = 1;
        }
        /* C2 mit Tönen: lesbar ist, was W5.maske des Pakets Typ 10 nennt (K0 111, KU 011, KT 100; KTU: nichts) */
        const int c2ton = pl_ngue_ton(u) && sw != NULL;
        for (unsigned e = 0; e < ne; e++) {
            if (c2ton && (sw->verloren == PL_VERL_NICHT_HOERBAR ||
                          (!sw->verloren && (pl_c1_kand_se(ew[e].kand) & ~sw->maske & 7u) != 0u))) { c->nicht_lesbar++; continue; }
            if (!c2ton && ku && (pl_c1_kand_se(ew[e].kand) & 4u)) { c->nicht_lesbar++; continue; }
            const unsigned al = pl_c1_kand_al(ew[e].kand);
            c->soll_al[al]++;
            if (getroffen[e]) c->treffer_al[al]++;
        }
        /* UL-Zuteilung: Treffer mit EK und R = 1 in Kandidatenfolge, der erste je Schlitz gilt */
        for (unsigned i = 0; i < nt; i++) {
            if (t[i].art != 0 || !((t[i].block >> 35) & 1u)) continue;
            ngm_sw w;
            ngm_dci_unpack(ngm_dci_nutz(t[i].block), &w);
            if (w.stufe >= 15u) continue;
            for (unsigned s = 0; s < 4; s++) {
                if (!((w.maske >> s) & 1u) || ((maske >> s) & 1u) || !pl_ng_schlitz_da(1, sf, s)) continue;
                maske |= 1u << s;
                st_ul[s] = w.stufe;
                rv_ul[s] = rv_aus_index(w.rv);
            }
        }
    }
    return maske;
}

/* C2: einmal je Steuerbereich K nach dem COMMIT (Kopf der Datei) – UE_TON lesen (Töne von T1 und T2 des UL-Unterrahmens
 * K − 1), zählen, die Regel der Naht §2.3 aus dem Buch UT nachrechnen; Musterbetrieb: Anforderung alle sr_n Unterrahmen */
static void ue_ton_lauf(pl_ngue *u, uint32_t K)
{
    pl_c2_stat *c = &u->c2;
    const uint32_t v = pl_read_ue_ton(u->dev);
    const unsigned t2q = HNAP_FLD_GET(v, HNAP_UE_TON_T2_Q), t2s = HNAP_FLD_GET(v, HNAP_UE_TON_T2_SR),
                   t1q = HNAP_FLD_GET(v, HNAP_UE_TON_T1_Q), t1s = HNAP_FLD_GET(v, HNAP_UE_TON_T1_SR),
                   qart = HNAP_FLD_GET(v, HNAP_UE_TON_QART);
    const unsigned i1 = (K - 1u) & (UT_SF - 1u), i2 = (K - 2u) & (UT_SF - 1u);
    const int b1 = UT.h[i1].da && UT.h[i1].sfz == K - 1u, b2 = UT.h[i2].da && UT.h[i2].sfz == K - 2u;
    char regel = 'o';
    c->ton_gelesen++;
    if (pl_ngue_c4(u) && (v & HNAP_UE_TON_SOND_ST_MASK)) u->c4.sond_st++;   /* C4b: Typ-14-Symbol gesendet */
    for (unsigned q = 0; q < 8u; q++) if ((t2q >> q) & 1u) c->t2_q[q]++;
    for (unsigned q = 0; q < 4u; q++) if ((t1q >> q) & 1u) c->t1_q[q]++;
    c->t2_sr += t2s;
    c->t1_sr += t1s;
    if (v & HNAP_UE_TON_SR_MASK) c->sr_offen++;
    if (b1 && b2) {
        const unsigned S2 = (UT.h[i1].zu & 7u) | (UT.h[i2].zu & 8u), O2 = (UT.h[i1].ok & 7u) | (UT.h[i2].ok & 8u);
        const unsigned S1 = (UT.h[i1].alle & 0xCu) ? 0u : (UT.h[i1].zu & 3u), O1 = UT.h[i1].ok & 3u;
        int g1 = (t1q == 0u), g2 = (t2q == 0u);              /* Art "aus": kein Quittungston */
        if (qart == PL_QART_E) {
            unsigned soll = 0;
            for (unsigned q = 0; q < 4u; q++)
                if ((S2 >> q) & (O2 >> q) & 1u) soll |= 1u << (2u * q);
            g2 = (t2q == soll);
        } else if (qart == PL_QART_B) {
            g2 = ut_buendel(S2, O2, t2q);
        } else if (qart == PL_QART_F) {
            g1 = ut_buendel(S1, O1, t1q);
        }
        regel = (g1 && g2) ? 'g' : 'a';
        if (regel == 'g') c->regel_gleich++;
        else c->regel_abw++;
    } else {
        c->regel_offen++;
    }
    if (u->haken_spur) {
        char z[200];
        snprintf(z, sizeof z, "TON UE %u art %s zu 0x%x alle 0x%x ok 0x%x d3 %u%u T1 0x%x sr %u T2 0x%02x sr %u regel %c UE_TON "
                 "0x%08x", (unsigned)K, pl_qart_name(qart), b1 ? UT.h[i1].zu : 0u, b1 ? UT.h[i1].alle : 0u, b1 ? UT.h[i1].ok : 0u,
                 b2 ? (UT.h[i2].zu >> 3) & 1u : 0u, b2 ? (UT.h[i2].ok >> 3) & 1u : 0u, t1q, t1s, t2q, t2s, regel, (unsigned)v);
        if (pl_ngue_c3(u)) {                                 /* C3-Nachtrag (Kopf): Tontafel der Zeile */
            const size_t l = strlen(z);
            snprintf(z + l, sizeof z - l, " tafel %u", pl_tontafel(&u->cfg) == PL_TONTAFEL_4 ? 4u : 3u);
        }
        u->haken_spur(u->haken_arg, z);
    }
    /* Musterbetrieb: UE_TON nach einem Wechsel der Einstellung (pl_ngue_muster_setzen) nachziehen; Anforderung (--sr N):
     * u->ue_ton_wr bleibt der Wert ohne sr, das PL löscht sein Bit nach dem Senden */
    if (u->m.art != PL_C1_AUS) ue_register(u);
    if (u->m.art != PL_C1_AUS && u->m.ton && u->m.sr_n && (K % u->m.sr_n) == 0u) {
        pl_write_ue_ton(u->dev, u->ue_ton_wr | HNAP_UE_TON_SR_MASK);
        c->sr_gesetzt++;
        c->ue_ton_wr_n++;
    }
}

/* Auswertung des Pakets Typ 10 (sw, NULL = keins) für den Unterrahmen K; senden = 0: nur zählen (zu spät) */
static void ue_steuer_aus(pl_ngue *u, uint32_t K, unsigned sf, const pl_pkt *sw, int senden)
{
    unsigned st_ul[4] = { 0, 0, 0, 0 }, rv_ul[4] = { 0, 0, 0, 0 }, len[4] = { 0, 0, 0, 0 };
    const uint8_t *daten[4] = { NULL, NULL, NULL, NULL };
    uint32_t z[4] = { 0, 0, 0, 0 };
    unsigned maske = ue_treffer(u, K, sf, sw, st_ul, rv_ul);
    int commit = 0;
    if (pl_ngue_ton(u)) ut_steuer(K, sw);                    /* C2: Buch der Tonregel (nur Speicher, kein Zugriff) */
    ue_neusuche(u, sw);                                      /* C3: Neusuche erzwingen (nur mit c3, Kopf) */
    if (sw == &u->sw) u->sw_da = 0;
    if (u->m.art != PL_C1_AUS) {
        if (maske && senden) {
            for (unsigned s = 0; s < 4; s++) {
                if (!((maske >> s) & 1u)) continue;
                len[s] = pl_ng_tbs_bytes(st_ul[s]);
                if (len[s] == 0 || len[s] > sizeof u->ul_buf[s]) { len[s] = 0; continue; }
                z[s] = pl_c1_muster_z(1, K >> 3, sf, s, st_ul[s]);
                pl_ng_muster(u->ul_buf[s], len[s], z[s]);
                daten[s] = u->ul_buf[s];
            }
            commit = ue_ul_schreiben(u, sf, maske, daten, len, st_ul, rv_ul);
        }
        if (maske) {
            if (commit) {
                for (unsigned s = 0; s < 4; s++)
                    if (((maske >> s) & 1u) && st_ul[s] < 15u) u->c1.ul_schlitze[st_ul[s]]++;
                if (maske & 4u) { u->u2_sfz = K; u->u2_da = 1; }
            } else {
                u->c1.ul_spaet++;
            }
        }
        /* C3: Anfrage im Musterbetrieb beim Steuerbereich von DL-SF1 für UL-SF0 desselben Rahmens (N4; phy_pl.h) */
        if (senden && pl_ngue_c3(u) && u->m.anfrage_n && sf == 1u && ((K >> 3) % u->m.anfrage_n) == 0u)
            ue_muster_anfrage(u);
    }
#if HNAP_NG_MAC
    else if (u->mac) {
        static ngm_sw_paket sp;
        static ngm_ue_sendung aus;
        pl_sw_treffer t[PL_SW_TREFFER_MAX];
        const unsigned nt = sw ? pl_pkt_sw(sw, t, PL_SW_TREFFER_MAX) : 0u;
        /* COMMIT des vorigen Unterrahmens von der PL verworfen? (Kopf) */
        {
            const uint32_t d = pl_rd(u->dev, HNAP_REG_CNT_COMMIT_DROP);
            if (UM.drop_da && d != UM.drop_merk && UM.commit_da) {
                ngm_ue_sendung_verworfen((ngm_ue *)u->mac, UM.k_commit);
                UM.verworfen_drop++;
                if (UM.verworfen_drop <= 16u || (UM.verworfen_drop & 63u) == 0u)
                    printf("[NG UE] COMMIT für UL %u von der PL verworfen (CNT_COMMIT_DROP %u -> %u, %llu-mal)\n",
                           (unsigned)UM.k_commit, (unsigned)UM.drop_merk, (unsigned)d, (unsigned long long)UM.verworfen_drop);
            }
            UM.drop_merk = d;
            UM.drop_da = 1;
            UM.commit_da = 0;
        }
        const uint32_t Km = ue_mac_sfz(u, K);                  /* fortlaufender Zähler der MAC (Kopf) */
        const int zeit = senden && ue_zeit_ok(u, sf);          /* COMMIT für UL K noch möglich? */
        const int ok = (sw != NULL) && !sw->verloren;
        unsigned weg = 0;
        memset(&sp, 0, sizeof sp);
        memset(&aus, 0, sizeof aus);
        sp.sfz = Km;
        for (unsigned i = 0; i < nt && sp.n < NGM_TREFFER_MAX; i++) {
            const unsigned r1 = (unsigned)((t[i].block >> 35) & 1u), al = pl_c1_kand_al(t[i].kand) & 3u;
            if (t[i].art == 0u) {
                if (r1) UM.worte_ul[al]++;
                else UM.worte_dl[al]++;
            } else if (t[i].art == 1u) {
                UM.worte_rund++;
            } else if (t[i].art == 2u) {
                UM.worte_anmeld++;
            } else if (t[i].art == 3u) {
                u->c4.gw_treffer++;                         /* C4b: Format G (geht unverändert an die MAC) */
            }
            if (r1 && t[i].art == 0u && !zeit) { weg++; continue; }   /* zu spät: kein UL-Block (Kopf) */
            sp.t[sp.n].kand = (uint8_t)t[i].kand;
            sp.t[sp.n].art = (uint8_t)t[i].art;
            sp.t[sp.n].block = t[i].block;
            sp.n++;
        }
        if (weg) { UM.ul_zu_spaet++; u->c1.ul_spaet++; }
        sp.snr_db = ok ? pl_ng_snr_db(sw->sum_yg, sw->sum_yu) : NAN;
        sp.tau8 = ok ? sw->tau : 0;
        sp.cfo_hz = ok ? pl_ng_cfo_hz(sw->cfo) : 0.0;
        if (ok) pl_c1_mess_add(&UM.sref_s, sw);
        sp.ra_sperre = ue_ra_bereit(u, sw) ? 0u : 1u;
        sp.raster_gilt = (u->cfg.ta_dl && pl_ngue_c4(u)) ? 1u : 0u;   /* C4f (ue_raster_dt) */
        sp.raster_dt = sp.raster_gilt ? (int8_t)ue_raster_dt(u) : 0;
        ngm_ue_steuer((ngm_ue *)u->mac, &sp, &aus);
        for (unsigned s = 0; s < 4 && s < NGM_SCHLITZE; s++) {
            if (!aus.ul[s].gueltig) continue;
            maske |= 1u << s;
            daten[s] = aus.ul[s].daten;
            len[s] = aus.ul[s].len;
            st_ul[s] = aus.ul[s].stufe;
            rv_ul[s] = aus.ul[s].rv;
            z[s] = aus.ul[s].blk_id;
        }
        if (maske) {
            commit = zeit ? ue_ul_schreiben(u, sf, maske, daten, len, st_ul, rv_ul) : 0;
            if (commit) {
                for (unsigned s = 0; s < 4; s++)
                    if (((maske >> s) & 1u) && st_ul[s] < 15u) u->c1.ul_schlitze[st_ul[s]]++;
                if (maske & 4u) { u->u2_sfz = K; u->u2_da = 1; }
                UM.commit_da = 1;
                UM.k_commit = Km;
            } else {
                u->c1.ul_spaet++;
                UM.ul_ohne_commit++;
                ngm_ue_sendung_verworfen((ngm_ue *)u->mac, aus.sfz);
            }
        }
        /* RA-Burst im UL-SF0 dieses Rahmens, ausgelöst bei sf = 1 (ngm_phy.h; wie phy_pl_ue.c:281-295) */
        if (aus.ra_senden && senden && pl_ngue_c3(u)) {   /* C3.20: ohne ra_alt */
            /* C3: Anfrage der neuen Anmeldung (c3_naht.md §2.3, §12 "UE je Lauf"): Ring vor dem Bit (Y8) */
            uint32_t r = pl_rd(u->dev, HNAP_REG_UE_RA);
            if (!(r & HNAP_UE_RA_SEND_MASK)) {
                pl_write_ring(u->dev, 0, 0, aus.ra_ring);
                pl_write_ue_ra(u->dev, PL_RA_L, 1);
                u->ue_rach_wr = HNAP_UE_RA_SEND_MASK | PL_RA_L;
                u->st.ra_sent++;
                u->c3.anfragen++;
                if (u->st.ra_sent <= 16u || (u->st.ra_sent & 63u) == 0u)
                    printf("[NG UE] RA-Burst %llu mit Anfrage (Ring %u bit, Bytes %02x%02x%02x%02x…), Unterrahmen %u (NG_KTX n %u, "
                           "Ablage %+.0f Hz; Systemblock %s)\n", (unsigned long long)u->st.ra_sent, PL_RA_L, (unsigned)aus.ra_ring[0],
                           (unsigned)aus.ra_ring[1], (unsigned)aus.ra_ring[2], (unsigned)aus.ra_ring[3], (unsigned)Km, UM.ktx_n,
                           UM.ktx_hz,
                           u->c3.sb_da ? "gelesen" : "keiner");
            }
        }                                                /* C3.20: der alte RA-Burst (UE_RACH, ra_kennung) entfällt */
        ue_register(u);
    }
#endif
    if (senden && pl_ngue_ton(u)) ue_ton_lauf(u, K);        /* C2: nach dem COMMIT und den Registern (Kopf) */
    if (u->haken_steuer) {
        unsigned st0 = 15u;                              /* Stufe des ersten zugeteilten Schlitzes (15 = keiner) */
        for (unsigned s = 0; s < 4; s++)
            if ((maske >> s) & 1u) { st0 = st_ul[s]; break; }
        u->haken_steuer(u->haken_arg, u, K, maske, st0, z, commit);
    }
}

static void ue_steuer(pl_ngue *u)
{
    const uint32_t d = pl_rd(u->dev, HNAP_REG_UE_DLCTRL);
    const unsigned sf = HNAP_FLD_GET(d, HNAP_UE_DLCTRL_SF);
    u->st.irq_dlctrl++;
    u->letzt_sf = sf;
    if (u->sw_da && u->sw.sf == sf) {
        ue_steuer_aus(u, u->sw_sfz, sf, &u->sw, 1);
        return;
    }
    /* kein Paket Typ 10 zu diesem Unterrahmen (die Naht verspricht eins vor dem Interrupt): ein liegendes fremdes
     * Paket nur zählen, den Unterrahmen fortschreiben und ohne Treffer weiter */
    if (u->sw_da) ue_steuer_aus(u, u->sw_sfz, u->sw.sf, &u->sw, 0);
    uint32_t K = sf;
    if (u->sfz_da) K = u->sfz + 1u + ((sf - (u->sfz + 1u)) & 7u);
    u->sfz = K;
    u->sfz_da = 1;
    ue_steuer_aus(u, K, sf, NULL, 1);
}

void pl_ngue_irq(pl_ngue *u, uint32_t st)
{
    if (st & PL_IRQ_DLCTRL) {                                /* Laufzeitmessung: Beginn (Kopf); nur die Uhr */
        UZ.t_irq = pl_time_us(u->dev);
        UZ.t_da = 1;
    }
    u->st.irq++;
    pl_wr(u->dev, HNAP_REG_IRQ_STATUS, st & ~PL_IRQ_RXQ_NE);
    if (st & (PL_IRQ_LATE | PL_IRQ_ERR)) {
        uint32_t e = pl_rd(u->dev, HNAP_REG_ERR_STATUS);
        pl_wr(u->dev, HNAP_REG_ERR_STATUS, e);
        pl_stats_err(&u->st, e);
        if (st & PL_IRQ_LATE) u->st.irq_late++;
        if (st & PL_IRQ_ERR) u->st.irq_err++;
    }
    if (st & PL_IRQ_SYNC_GAIN) { u->synced = 1; u->st.irq_sync_gain++; }
    if (st & PL_IRQ_SYNC_LOSS) { u->synced = 0; u->st.irq_sync_loss++; }
    if (st & PL_IRQ_RXQ_NE) { u->st.irq_rxq++; ue_leeren(u); }
    if (st & PL_IRQ_DLCTRL) {
        ue_leeren(u);                                    /* das Paket Typ 10 steht vor dem Interrupt in der RXQ */
        ue_steuer(u);
    }
    if (st & PL_IRQ_RXQ_NE) {
        ue_leeren(u);
        pl_wr(u->dev, HNAP_REG_IRQ_STATUS, PL_IRQ_RXQ_NE);
    }
    /* C3-Nachtrag (Kopf): Umschaltung S3 nach sync_gain/sync_loss, erst nach dem Steuerbereich; stehen beide Bits in
     * derselben Lesung, entscheidet SYNC_ST.zustand (2, 3 = synchron) */
    if (u->cfg.sync_thr_s3 && (st & (PL_IRQ_SYNC_GAIN | PL_IRQ_SYNC_LOSS))) {
        int synchron = (st & PL_IRQ_SYNC_GAIN) != 0;
        if ((st & PL_IRQ_SYNC_GAIN) && (st & PL_IRQ_SYNC_LOSS)) {
            const unsigned z = (unsigned)HNAP_FLD_GET(pl_rd(u->dev, HNAP_REG_SYNC_ST), HNAP_SYNC_ST_ZUSTAND);
            synchron = (z == 2u || z == 3u);
        }
        ue_sync_thr(u, synchron ? PL_SYNC_THR_SYNCHRON : PL_SYNC_THR_FREI, synchron ? "gain" : "loss");
    }
}

/* ------------------------------------------------------------------ Frequenz */
double pl_ngue_ablage_hz(pl_ngue *u, int *aus_ktx)
{
    int32_t dth = 0;
    unsigned n = pl_ktx_lesen(u->dev, &dth);
    if (aus_ktx) *aus_ktx = (n >= 1u);
    if (n >= 1u) return pl_ng_cfo_hz(dth);
    return pl_ng_cfo_hz((int32_t)pl_rd(u->dev, HNAP_REG_SYNC_CFO));
}

int pl_ngue_lo_schritt(pl_ngue *u, double hz)
{
    int32_t dth = 0;
    if (pl_ktx_lesen(u->dev, &dth) < 1u) return 0;
    int64_t neu = (int64_t)dth - (int64_t)pl_ng_dtheta_hz(hz);
    if (neu > INT32_MAX) neu = INT32_MAX;
    if (neu < INT32_MIN) neu = INT32_MIN;
    pl_ktx_schreiben(u->dev, (int32_t)neu);
    u->c1.ktx_korr++;
    return 1;
}

/* ------------------------------------------------------------------ Statistik */
static const char *art_name(int art)
{
    static const char *const N[4] = { "aus", "dl", "ul", "beide" };
    return (art >= 0 && art < 4) ? N[art] : "?";
}

static size_t anh(char *buf, size_t len, size_t w, const char *fmt, ...) __attribute__((format(printf, 4, 5)));
static size_t anh(char *buf, size_t len, size_t w, const char *fmt, ...)
{
    if (w >= len) return w;
    va_list ap;
    va_start(ap, fmt);
    int r = vsnprintf(buf + w, len - w, fmt, ap);
    va_end(ap);
    return (r < 0) ? len : w + (size_t)r;
}

static size_t quote(char *buf, size_t len, size_t w, unsigned al, uint64_t tr, uint64_t so)
{
    if (so) return anh(buf, len, w, " AL%u %llu/%llu = %.1f %%", al, (unsigned long long)tr, (unsigned long long)so,
                       100.0 * (double)tr / (double)so);
    return anh(buf, len, w, " AL%u -", al);
}

/* ------------------------------------------------------------------ C2: Texte der Zeilen */
#define D64(f) ((unsigned long long)(s->f - m->f))

/* gesendete Töne nach UE_TON[29:16], Zuwachs seit dem Merkstand:
 *   " Töne gesendet T2 +a/+b/+c/+d/+e/+f/+g/+h (Ton 0 … 7) SR-Ton +n, T1 +a/+b/+c/+d (Ton 0 … 3) SR-Ton +n (n Lesungen);
 *     Tonregel gleich/abweichend/offen +a/+b/+c; SR gesetzt +n (beim Lesen noch offen +n)"
 *   Ton 2q = Block D_q richtig, Ton 2q + 1 = richtig und Anforderung (Art B, F); Tonregel: Kopf der Datei */
static size_t c2_toene_text(char *buf, size_t len, size_t w, const pl_c2_stat *s, const pl_c2_stat *m)
{
    w = anh(buf, len, w, " Töne gesendet T2 +%llu/+%llu/+%llu/+%llu/+%llu/+%llu/+%llu/+%llu (Ton 0 … 7) SR-Ton +%llu, T1 "
            "+%llu/+%llu/+%llu/+%llu (Ton 0 … 3) SR-Ton +%llu (%llu Lesungen); Tonregel gleich/abweichend/offen "
            "+%llu/+%llu/+%llu; SR gesetzt +%llu (beim Lesen noch offen +%llu)", D64(t2_q[0]), D64(t2_q[1]), D64(t2_q[2]),
            D64(t2_q[3]), D64(t2_q[4]), D64(t2_q[5]), D64(t2_q[6]), D64(t2_q[7]), D64(t2_sr), D64(t1_q[0]), D64(t1_q[1]),
            D64(t1_q[2]), D64(t1_q[3]), D64(t1_sr), D64(ton_gelesen), D64(regel_gleich), D64(regel_abw), D64(regel_offen),
            D64(sr_gesetzt), D64(sr_offen));
    return w;
}

/* Musterbetrieb mit Tönen, Abschnitt der Zeile "[UE] C1 …" (alles Zuwachs seit der vorigen Zeile):
 *   "; C2 Töne Art a SR-Ton t: Klasse KT +n KTU +n; DL nach Prüfsumme richtig/falsch +a/+b;<gesendete Töne, Tonregel, SR>;
 *    CNT_TON +n" – CNT_TON zählt am UE jeden gesendeten Ton und muss gleich der Summe der gesendeten Töne sein */
static size_t c2_muster_text(pl_ngue *u, char *buf, size_t len, size_t w, const pl_c2_zaehler *z2)
{
    const pl_c2_stat *s = &u->c2, *m = &u->c2_merk;
    w = anh(buf, len, w, "; C2 Töne Art %s SR-Ton %u: Klasse KT +%llu KTU +%llu; DL nach Prüfsumme richtig/falsch +%llu/+%llu;",
            u->m.ton ? pl_qart_name((unsigned)(u->m.ton - 1)) : "aus", u->m.srton, D64(sw_kt), D64(sw_ktu),
            (unsigned long long)(s->erst_ok + s->wdh_ok - m->erst_ok - m->wdh_ok),
            (unsigned long long)(s->erst_falsch + s->wdh_falsch - m->erst_falsch - m->wdh_falsch));
    w = c2_toene_text(buf, len, w, s, m);
    w = anh(buf, len, w, "; CNT_TON +%u", z2->ton - u->z2_merk.ton);
    return w;
}

void pl_ngue_zeile(pl_ngue *u, char *buf, size_t len)
{
    pl_c1_zaehler z;
    char mt[200];
    int32_t dth = 0;
    const unsigned kn = pl_ktx_lesen(u->dev, &dth);
    pl_c1_zaehler_lesen(u->dev, &z);
    if (!u->merk_da) { memset(&u->merk, 0, sizeof u->merk); memset(&u->z_merk, 0, sizeof u->z_merk); u->merk_da = 1; }
    const pl_c1_stat *s = &u->c1, *m = &u->merk;
    const pl_c1_zaehler *zm = &u->z_merk;
    size_t w = 0;
    if (len) buf[0] = 0;
    if (u->m.art != PL_C1_AUS) {
        if (u->m.kand >= 0) w = anh(buf, len, w, "[UE] C1 Muster %s Kandidat %d", art_name(u->m.art), u->m.kand);
        else if (u->m.al >= 0) w = anh(buf, len, w, "[UE] C1 Muster %s AL%d%s", art_name(u->m.art), u->m.al,
                                       u->m.al == 0 ? " (Tafel)" : "");
        else w = anh(buf, len, w, "[UE] C1 Muster %s, folgt dem Wort (zuletzt Kandidat %d)", art_name(u->m.art), u->kand_gesehen);
    } else {
        w = anh(buf, len, w, "[UE] C1 MAC");
    }
    w = anh(buf, len, w, ": Typ 10 +%llu (mit Treffer +%llu, verloren +%llu, fehlend +%llu, Klasse KU +%llu), Treffer +%llu "
            "(CNT_SW_TREFFER +%u, CNT_SW_LEER +%u), je Kandidat %llu/%llu/%llu/%llu/%llu; Quote",
            (unsigned long long)(s->sw_pakete - m->sw_pakete), (unsigned long long)(s->sw_treffer_pakete - m->sw_treffer_pakete),
            (unsigned long long)(s->sw_verloren - m->sw_verloren), (unsigned long long)(s->sw_ohne_paket - m->sw_ohne_paket),
            (unsigned long long)(s->sw_ku - m->sw_ku),
            (unsigned long long)(s->treffer - m->treffer), z.treffer - zm->treffer, z.leer - zm->leer,
            (unsigned long long)(s->treffer_kand[0] - m->treffer_kand[0]),
            (unsigned long long)(s->treffer_kand[1] - m->treffer_kand[1]),
            (unsigned long long)(s->treffer_kand[2] - m->treffer_kand[2]),
            (unsigned long long)(s->treffer_kand[3] - m->treffer_kand[3]),
            (unsigned long long)(s->treffer_kand[4] - m->treffer_kand[4]));
    for (unsigned al = 1; al <= 3u; al++)
        w = quote(buf, len, w, al, s->treffer_al[al] - m->treffer_al[al], s->soll_al[al] - m->soll_al[al]);
    w = anh(buf, len, w, "; unerwartet +%llu, nicht lesbar +%llu; DL Stufe:richtig/falsch/verloren",
            (unsigned long long)(s->unerwartet - m->unerwartet), (unsigned long long)(s->nicht_lesbar - m->nicht_lesbar));
    int any = 0;
    uint64_t n_mu = 0, n_ul = 0;
    for (unsigned k = 0; k < 16; k++) {
        uint64_t ok = s->rx_ok[k] - m->rx_ok[k], fa = s->rx_falsch[k] + s->rx_muster[k] - m->rx_falsch[k] - m->rx_muster[k],
                 ve = s->rx_verl[k] - m->rx_verl[k];
        n_mu += s->rx_muster[k] - m->rx_muster[k];
        if (ok || fa || ve) {
            w = anh(buf, len, w, " %u:%llu/%llu/%llu", k, (unsigned long long)ok, (unsigned long long)fa, (unsigned long long)ve);
            any = 1;
        }
    }
    if (!any) w = anh(buf, len, w, " keine");
    for (unsigned k = 0; k < 15; k++) n_ul += s->ul_schlitze[k] - m->ul_schlitze[k];
    pl_c1_mess_text(&s->dat_iv, mt, sizeof mt);
    w = anh(buf, len, w, "; Muster falsch +%llu, fremd +%llu; DL %s", (unsigned long long)n_mu,
            (unsigned long long)(s->rx_fremd - m->rx_fremd), mt);
    pl_c1_mess_text(&s->sref_iv, mt, sizeof mt);
    w = anh(buf, len, w, "; SREF %s; NG_KTX n %u", mt, kn);
    if (kn) w = anh(buf, len, w, " %+.1f Hz", pl_ng_cfo_hz(dth));
    w = anh(buf, len, w, "; UL-Schlitze +%llu, zu spät +%llu, TA %u; PL CNT_VERLOREN F/S/A/D +%u/+%u/+%u/+%u, CNT_LATE +%u, "
            "CNT_CRC_OK/BAD_DATA +%u/+%u", (unsigned long long)n_ul, (unsigned long long)(s->ul_spaet - m->ul_spaet),
            (unsigned)u->ta_wr, z.verl[0] - zm->verl[0], z.verl[1] - zm->verl[1], z.verl[2] - zm->verl[2],
            z.verl[3] - zm->verl[3], z.late - zm->late, z.crc_ok - zm->crc_ok, z.crc_bad - zm->crc_bad);
    zeit_text(&UZ.zeile, mt, sizeof mt);            /* Laufzeit Interrupt Steuerbereich bis COMMIT seit der vorigen Zeile */
    w = anh(buf, len, w, "; %s", mt);
    if (u->m.art != PL_C1_AUS && pl_ngue_ton(u)) {  /* C2: Musterbetrieb mit Tönen (mit MAC: Sekundenzeile) */
        pl_c2_zaehler z2;
        pl_c2_zaehler_lesen(u->dev, &z2);
        w = c2_muster_text(u, buf, len, w, &z2);
        u->c2_merk = u->c2;
        u->z2_merk = z2;
    }
    (void)w;
    memset(&UZ.zeile, 0, sizeof UZ.zeile);
    u->merk = u->c1;
    u->z_merk = z;
    memset(&u->c1.dat_iv, 0, sizeof u->c1.dat_iv);
    memset(&u->c1.sref_iv, 0, sizeof u->c1.sref_iv);
}

void pl_ngue_abschluss(pl_ngue *u, FILE *o)
{
    const pl_c1_stat *s = &u->c1;
    char t[1024], mt[200];
    size_t w = 0;
    pl_c1_zaehler z;
    int32_t dth = 0;
    const unsigned kn = pl_ktx_lesen(u->dev, &dth);
    pl_c1_zaehler_lesen(u->dev, &z);
    fprintf(o, "[UE] C1 Abschluss: Pakete Typ 10 %llu (mit Treffer %llu, verloren %llu, Klasse KU %llu), Steuerbereiche ohne Paket "
            "%llu; Treffer %llu, je Kandidat SE0 %llu SE1 %llu SE2 %llu SE0+1 %llu SE0+1+2 %llu, je Kennungsart EK %llu rund %llu "
            "anmeld %llu\n",
            (unsigned long long)s->sw_pakete, (unsigned long long)s->sw_treffer_pakete, (unsigned long long)s->sw_verloren,
            (unsigned long long)s->sw_ku,
            (unsigned long long)s->sw_ohne_paket, (unsigned long long)s->treffer, (unsigned long long)s->treffer_kand[0],
            (unsigned long long)s->treffer_kand[1], (unsigned long long)s->treffer_kand[2], (unsigned long long)s->treffer_kand[3],
            (unsigned long long)s->treffer_kand[4], (unsigned long long)s->treffer_art[0], (unsigned long long)s->treffer_art[1],
            (unsigned long long)s->treffer_art[2]);
    t[0] = 0;
    for (unsigned al = 1; al <= 3u; al++) w = quote(t, sizeof t, w, al, s->treffer_al[al], s->soll_al[al]);
    fprintf(o, "[UE]   Trefferquote der erwarteten eigenen Worte:%s; unerwartet %llu, nicht lesbar (KU) %llu\n", t,
            (unsigned long long)s->unerwartet, (unsigned long long)s->nicht_lesbar);
    w = 0;
    t[0] = 0;
    for (unsigned k = 0; k < 16; k++)
        if (s->rx_ok[k] || s->rx_falsch[k] || s->rx_muster[k] || s->rx_verl[k])
            w = anh(t, sizeof t, w, " %u:%llu/%llu/%llu/%llu", k, (unsigned long long)s->rx_ok[k],
                    (unsigned long long)s->rx_falsch[k], (unsigned long long)s->rx_muster[k], (unsigned long long)s->rx_verl[k]);
    fprintf(o, "[UE]   DL je Stufe richtig/Prüfsumme falsch/Muster falsch/verloren:%s; verloren je Ursache "
            "Fenster/Stau/Auftrag/Dekoder/unbekannt %llu/%llu/%llu/%llu/%llu; fremde Kennung %llu\n", w ? t : " keine",
            (unsigned long long)s->rx_verl_art[1], (unsigned long long)s->rx_verl_art[2], (unsigned long long)s->rx_verl_art[3],
            (unsigned long long)s->rx_verl_art[4], (unsigned long long)s->rx_verl_art[0], (unsigned long long)s->rx_fremd);
    pl_c1_mess_text(&s->dat, mt, sizeof mt);
    fprintf(o, "[UE]   DL-Pakete (ohne verlorene, %llu): %s\n", (unsigned long long)s->dat.n, mt);
    pl_c1_mess_text(&s->sref, mt, sizeof mt);
    fprintf(o, "[UE]   SREF (Pakete Typ 10, %llu): %s; NG_KTX n %u%s", (unsigned long long)s->sref.n, mt, kn,
            kn ? "" : "\n");
    if (kn) fprintf(o, " Δθ %+.1f Hz; Kontext nach LO-Schritt korrigiert %llu-mal\n", pl_ng_cfo_hz(dth),
                    (unsigned long long)s->ktx_korr);
    w = 0;
    t[0] = 0;
    for (unsigned k = 0; k < 15; k++)
        if (s->ul_schlitze[k]) w = anh(t, sizeof t, w, " %u:%llu", k, (unsigned long long)s->ul_schlitze[k]);
    fprintf(o, "[UE]   UL-Schlitze gesendet je Stufe:%s; Zuteilung zu spät geschrieben %llu; TIMING_ADVANCE %u\n",
            w ? t : " keine", (unsigned long long)s->ul_spaet, (unsigned)u->ta_wr);
    fprintf(o, "[UE]   PL (seit dem Laden des Bitstroms): CNT_SW_TREFFER %u, CNT_SW_LEER %u, CNT_VERLOREN F/S/A/D %u/%u/%u/%u, "
            "CNT_LATE %u, CNT_CRC_OK/BAD_DATA %u/%u\n", z.treffer, z.leer, z.verl[0], z.verl[1], z.verl[2], z.verl[3], z.late,
            z.crc_ok, z.crc_bad);
    zeit_text(&UZ.ges, mt, sizeof mt);
    fprintf(o, "[UE]   Laufzeit vom Interrupt Steuerbereich bis zum COMMIT über den Lauf: %s; Grenze Symbol %u des "
            "UL-Vorgänger-Unterrahmens\n", mt, ue_last_sym(u));
    if (pl_ngue_ton(u) || pl_ngue_harq(u)) {        /* C2: Summen über den Lauf */
        const pl_c2_stat *c = &u->c2;
        pl_c2_stat null;
        pl_c2_zaehler z2;
        const uint32_t nh = pl_read_ng_harq(u->dev);
        memset(&null, 0, sizeof null);
        pl_c2_zaehler_lesen(u->dev, &z2);
        fprintf(o, "[UE]   C2 (harq_en %d, ton_en %d): CNT_TON %u, CNT_HARQ_KOMB %u (seit dem Laden des Bitstroms); NG_HARQ "
                "ndi/bekannt/gilt %02x/%02x/%02x, clr %llu-mal; Klasse KT %llu, KTU %llu; DL-Pakete Erstsendung richtig/falsch "
                "%llu/%llu, Wiederholung richtig/falsch %llu/%llu, Sendungen je richtigem Block 1/2/3/4 %llu/%llu/%llu/%llu\n",
                pl_ngue_harq(u), pl_ngue_ton(u), z2.ton, z2.komb, (unsigned)HNAP_FLD_GET(nh, HNAP_NG_HARQ_NDI),
                (unsigned)HNAP_FLD_GET(nh, HNAP_NG_HARQ_BEKANNT), (unsigned)HNAP_FLD_GET(nh, HNAP_NG_HARQ_GILT),
                (unsigned long long)c->harq_clr, (unsigned long long)c->sw_kt, (unsigned long long)c->sw_ktu,
                (unsigned long long)c->erst_ok, (unsigned long long)c->erst_falsch, (unsigned long long)c->wdh_ok,
                (unsigned long long)c->wdh_falsch, (unsigned long long)c->sendungen[0], (unsigned long long)c->sendungen[1],
                (unsigned long long)c->sendungen[2], (unsigned long long)c->sendungen[3]);
        if (pl_ngue_ton(u)) {
            t[0] = 0;
            (void)c2_toene_text(t, sizeof t, 0, c, &null);
            fprintf(o, "[UE]   C2 über den Lauf:%s; Schreibzugriffe auf UE_TON %llu (zuletzt 0x%05x)\n", t,
                    (unsigned long long)c->ue_ton_wr_n, (unsigned)u->ue_ton_wr);
        }
    }
    if (pl_ngue_c3(u)) {                            /* C3: Summen über den Lauf (Kopf) */
        const pl_c3_stat *c = &u->c3;
        pl_sync_st sy;
        pl_sync_lesen(u->dev, &sy);
        pl_c1_mess_text(&c->sb_mess, mt, sizeof mt);
        const uint32_t thr = pl_rd(u->dev, HNAP_REG_SYNC_THR);   /* C3-Nachtrag (Kopf) */
        fprintf(o, "[UE]   C3 (ra_alt %d): Systemblock Typ 11 %llu (gültig %llu, falsch %llu, verloren %llu, nicht hörbar %llu, Inhalt "
                "abweichend %llu), Referenz %s; Neusuche erzwungen %llu; Anfragen gesendet %llu; SYNC_CFO_ROH %+.0f Hz, "
                "CNT_SYNC_FREI/ABGEL/VERLUST/DET/S1FEHL %u/%u/%u/%u/%u (seit dem Laden des Bitstroms); SYNC_THR 0x%08x (%s), "
                "Umschaltungen synchron/frei %llu/%llu\n", 0,      /* C3.20: --ra-alt entfällt, Format bleibt */
                (unsigned long long)c->sb_pakete, (unsigned long long)c->sb_gueltig, (unsigned long long)c->sb_falsch,
                (unsigned long long)c->sb_verloren, (unsigned long long)c->sb_nicht_hoerbar, (unsigned long long)c->sb_abweichend,
                mt, (unsigned long long)c->neusuche, (unsigned long long)c->anfragen, pl_ng_cfo_hz(sy.cfo_roh),
                (unsigned)sy.n_frei, (unsigned)sy.n_abgel, (unsigned)sy.n_verlust, (unsigned)sy.n_det, (unsigned)sy.n_s1fehl,
                (unsigned)thr, pl_sync_thr_name(thr, u->cfg.sync_thr_s3), (unsigned long long)c->thr_synchron,
                (unsigned long long)c->thr_frei);
    }
}

/* ------------------------------------------------------------------ C3: Zeilen "[UE] C3 …" (Formate im Kopf der Datei) */
#if HNAP_NG_MAC
#define DMC3(f) ((unsigned long long)(ms.f - mm->f))         /* Zuwachs eines MAC-Zählers (C3; DM steht erst weiter unten) */
#endif

void pl_ngue_c3_zeilen(pl_ngue *u, char *buf, size_t len)
{
    pl_sync_st sy;
    uint32_t cn[6];
    char st[400], mt[200], fr[32];
    size_t w = 0;
    if (len) buf[0] = 0;
    if (!pl_ngue_c3(u)) return;
    pl_sync_lesen(u->dev, &sy);
    cn[0] = pl_rd(u->dev, HNAP_REG_CNT_SYNC);
    cn[1] = pl_rd(u->dev, HNAP_REG_CNT_CRC_OK_SYNCINFO);
    cn[2] = pl_rd(u->dev, HNAP_REG_CNT_CRC_BAD_SYNCINFO);
    cn[3] = pl_rd(u->dev, HNAP_REG_CNT_CRC_OK_RACH);
    cn[4] = pl_rd(u->dev, HNAP_REG_CNT_CRC_BAD_RACH);
    cn[5] = pl_rd(u->dev, HNAP_REG_CNT_RACH);
    if (!u->c3_merk_da) {                           /* erster Aufruf: Zuwachs ab hier */
        memset(&u->c3_merk, 0, sizeof u->c3_merk);
        u->sy_merk = sy;
        memcpy(u->cnt_merk, cn, sizeof u->cnt_merk);
        u->c3_merk_da = 1;
#if HNAP_NG_MAC
        C3M.da = 0;
#endif
    }
    const pl_c3_stat *s = &u->c3, *m = &u->c3_merk;
    const double t = (double)(pl_time_us(u->dev) - u->t0_us) / 1e6;
    const uint64_t g = s->sb_gueltig - m->sb_gueltig, f = s->sb_falsch - m->sb_falsch;
    pl_sync_text(&sy, &u->sy_merk, cn[0], u->cnt_merk[0], st, sizeof st);
    pl_c1_mess_text(&s->sb_mess_iv, mt, sizeof mt);
    if (g + f) snprintf(fr, sizeof fr, "%.2f %%", 100.0 * (double)f / (double)(g + f));
    else snprintf(fr, sizeof fr, "-");
    const uint32_t thr = pl_rd(u->dev, HNAP_REG_SYNC_THR);  /* C3-Nachtrag (Kopf): gesetzte Schwelle und Umschaltungen */
    w = anh(buf, len, w, "[UE] C3 %.0f s: %s; SYNC_THR 0x%08x (%s), Umschaltungen +%llu (synchron +%llu, frei +%llu; gesamt %llu); "
            "Neusuche erzwungen +%llu (ohne Signal in Folge %u); Systemblock Typ 11 +%llu (gültig "
            "+%llu, falsch +%llu, verloren +%llu, nicht hörbar +%llu, Inhalt abweichend +%llu), Fehlerrate %s, Referenz %s; Anfragen "
            "gesendet +%llu; ", t, st, (unsigned)thr, pl_sync_thr_name(thr, u->cfg.sync_thr_s3), D64(thr_synchron) + D64(thr_frei),
            D64(thr_synchron), D64(thr_frei), (unsigned long long)(s->thr_synchron + s->thr_frei), D64(neusuche), s->ohne_signal,
            D64(sb_pakete), (unsigned long long)g, (unsigned long long)f, D64(sb_verloren), D64(sb_nicht_hoerbar),
            D64(sb_abweichend), fr, mt, D64(anfragen));
    if (s->sb_da)
        w = anh(buf, len, w, "zuletzt Zelle %u Rahmen %u bs_tx %u dB ra_ziel %u dB B %u ra_offen %u", (unsigned)s->sb_zelle,
                (unsigned)s->sb_rahmen, (unsigned)s->sb_bs_tx, (unsigned)s->sb_ra_ziel, 1u << (s->sb_b_kode & 3u),
                (unsigned)s->sb_ra_offen);
    else
        w = anh(buf, len, w, "zuletzt -");
    w = anh(buf, len, w, "; CNT_CRC_OK/BAD_SYNCINFO +%u/+%u", cn[1] - u->cnt_merk[1], cn[2] - u->cnt_merk[2]);
#if HNAP_NG_MAC
    if (u->m.art == PL_C1_AUS && u->mac) {
        ngm_ue_stat ms;
        ngm_ue_statistik((const ngm_ue *)u->mac, &ms);
        if (!C3M.da) { C3M.m = ms; C3M.da = 1; }
        const ngm_ue_stat *mm = &C3M.m;
        w = anh(buf, len, w, "\n[UE] C3 MAC %.0f s: Systemblöcke gelesen +%llu falsch +%llu verloren +%llu, Anmeldeserien +%llu, "
                "RA-Gelegenheiten gesperrt +%llu, Zellwechsel +%llu, RA-Bursts +%llu (Anfragen +%llu, gesamt %llu), Anmeldungen "
                "+%llu", t, DMC3(sb_gelesen), DMC3(sb_falsch), DMC3(sb_verloren), DMC3(ra_serien), DMC3(ra_gesperrt),
                DMC3(zellwechsel), DMC3(ra_gesendet), D64(anfragen), (unsigned long long)ms.ra_gesendet, DMC3(anmeldungen));
        C3M.m = ms;
    }
#endif
    (void)w;
    u->c3_merk = u->c3;
    memset(&u->c3.sb_mess_iv, 0, sizeof u->c3.sb_mess_iv);
    u->sy_merk = sy;
    memcpy(u->cnt_merk, cn, sizeof u->cnt_merk);
}

#if HNAP_NG_MAC
/* ------------------------------------------------------------------ Sekundenzeile des MAC-Wegs (C1.15) */
static size_t liste_stufen(char *buf, size_t len, size_t w, const uint64_t *a, const uint64_t *m)
{
    int any = 0;
    for (unsigned k = 0; k < 15u; k++) {
        const uint64_t d = a[k] - m[k];
        if (!d) continue;
        w = anh(buf, len, w, " %u:%llu", k, (unsigned long long)d);
        any = 1;
    }
    if (!any) w = anh(buf, len, w, " -");
    return w;
}

/* Eine Zeile über die Zeit seit dem letzten Aufruf (hnap_ng: jede Sekunde), Messpunkte (f)–(k) der Luftprobe 2:
 *   "[UE] NG <t> s: angemeldet EK e TA t | nicht angemeldet (bereit|gesperrt)"   Anmeldung (f), Zeitvorhalt (i)
 *   "Typ 10 +n (verloren +n, fehlend +n)"   Steuerbereiche
 *   "Worte DL +n (AL1/2/3 +a/+b/+c), UL +n (…), rund +n, Anmeldeantwort +n"   getroffene eigene Worte je Richtung und
 *       Bündelung – gegen "Worte" der BS-Zeile derselben Sekunde (g)
 *   "DL gut/falsch/verloren je Stufe s:a/b/c …"   Stufe und Blöcke im DL (g, h)
 *   "UL gesendet je Stufe s:n …, zu spät +n, ohne COMMIT +n, verworfen +n"   Stufe und Blöcke im UL (g, h, k)
 *   "CNT_VERLOREN F/S/A/D +a/+b/+c/+d (Steuerbereich und DL), CNT_LATE +n, CNT_COMMIT_DROP +n"   (k)
 *   "SREF SNR …, Ablage …; NG_KTX n N ±x Hz; DL SNR …, tau …"   Messwerte, Ablage aus dem Empfangskontext
 *   "RA +n (gesamt n), Anmeldungen n, verloren n, Rahmensprünge n"   (f)
 *   "Rahmen DL→TAP +n (rund +n, verworfen +n), TAP→UL +n (abgewiesen +n)"   (f, g)
 *   "Antwort µs mittel/max a/b (n COMMIT, spätestens in Symbol s)"   Rechenzeit vom Interrupt Steuerbereich bis zum
 *       COMMIT (k; Grenze Symbol 59 des UL-Vorgänger-Unterrahmens; Kopf der Datei, C1.16)
 * C2 (nur mit harq_en oder ton_en; Messpunkte der Luftprobe 3, Plan §5.2 C2.18), angefügt als "; C2 harq_en h ton_en t: …":
 *   "Quittungsart a SR-Ton t (UE_TON 0x…)"   was die MAC zuletzt ins PL geschrieben hat
 *   "Klasse KT +n KTU +n"   Steuerbereiche, in denen das PL nur SE2 bzw. nichts gehört hat
 *   "DL-Erstsendung richtig/falsch +a/+b (Erstfehler x %), Wiederholung richtig/falsch +c/+d, Sendungen je richtigem Block
 *    1/2/3/4 +a/+b/+c/+d"   DL-Pakete nach W5.neu und W5.sendungen + 1 (Zählung des PL) – die Prüfsummen-Mitschrift des UE
 *   "DL doppelt +n, nie richtig +n, ohne Wort +n, W5 abweichend +n"   MAC: richtiger Block mit dem NDI des schon gelieferten
 *       (verpasste Quittung, H7); NDI schaltet um, der letzte Block war nie richtig (falsche Quittung oder Abbruch an der
 *       BS, H8 = Restfehler im DL); Paket ohne gemerktes Wort; Gegenprobe W5.prozess
 *   "UL-Blöcke neu +n Wdh +n, Stufe abweichend +n, Wort überdeckt +n"   H3
 *   "Töne gesendet T2 … T1 …; Tonregel gleich/abweichend/offen …; SR gesetzt +n (beim Lesen noch offen +n)"   aus
 *       UE_TON[29:16] je Unterrahmen (Kopf der Datei), "(MAC +n)" = Anforderungen der MAC
 *   "Konfiguration +n; Umordnung DL doppelt +n abgelegt +n Frist +n"
 *   "NG_HARQ ndi/bekannt/gilt xx/xx/xx, clr +n; CNT_TON +n, CNT_HARQ_KOMB +n"   Merker der DL-Prozesse im PL, Zähler der PL
 */
#define DM(f) ((unsigned long long)(ms->f - mm->f))

static size_t erstfehler(char *buf, size_t len, size_t w, uint64_t ok, uint64_t falsch)
{
    if (ok + falsch) return anh(buf, len, w, " (Erstfehler %.1f %%)", 100.0 * (double)falsch / (double)(ok + falsch));
    return anh(buf, len, w, " (Erstfehler -)");
}

static size_t c2_mac_text(pl_ngue *u, char *buf, size_t len, size_t w, const ngm_ue_stat *ms, const ngm_ue_stat *mm,
                          const pl_c2_zaehler *z2)
{
    const pl_c2_stat *s = &u->c2, *m = &u->c2_merk;
    const uint32_t nh = pl_ngue_harq(u) ? pl_read_ng_harq(u->dev) : 0u;
    w = anh(buf, len, w, "; C2 harq_en %d ton_en %d: Quittungsart %s SR-Ton %u (UE_TON 0x%05x); Klasse KT +%llu KTU +%llu; "
            "DL-Erstsendung richtig/falsch +%llu/+%llu", pl_ngue_harq(u), pl_ngue_ton(u),
            pl_qart_name((unsigned)HNAP_FLD_GET(u->ue_ton_wr, HNAP_UE_TON_QART)),
            (unsigned)HNAP_FLD_GET(u->ue_ton_wr, HNAP_UE_TON_SRTON), (unsigned)u->ue_ton_wr, D64(sw_kt), D64(sw_ktu), D64(erst_ok),
            D64(erst_falsch));
    w = erstfehler(buf, len, w, s->erst_ok - m->erst_ok, s->erst_falsch - m->erst_falsch);
    w = anh(buf, len, w, ", Wiederholung richtig/falsch +%llu/+%llu, Sendungen je richtigem Block 1/2/3/4 "
            "+%llu/+%llu/+%llu/+%llu; DL doppelt +%llu, nie richtig +%llu, ohne Wort +%llu, W5 abweichend +%llu; UL-Blöcke neu "
            "+%llu Wdh +%llu, Stufe abweichend +%llu, Wort überdeckt +%llu;", D64(wdh_ok), D64(wdh_falsch), D64(sendungen[0]),
            D64(sendungen[1]), D64(sendungen[2]), D64(sendungen[3]), DM(dl_doppelt), DM(dl_nie_richtig), DM(dl_ohne_wort),
            DM(dl_w5_abweichung), DM(ul_neu), DM(ul_wdh), DM(ul_stufe_abweichung), DM(ul_worte_ueberdeckt));
    if (pl_ngue_ton(u)) {
        w = c2_toene_text(buf, len, w, s, m);
        w = anh(buf, len, w, " (MAC +%llu);", DM(sr_gesetzt));
    }
    w = anh(buf, len, w, " Konfiguration +%llu; Umordnung DL doppelt +%llu abgelegt +%llu Frist +%llu; NG_HARQ "
            "ndi/bekannt/gilt %02x/%02x/%02x, clr +%llu; CNT_TON +%u, CNT_HARQ_KOMB +%u", DM(konfig), DM(seg_dl_doppelt),
            DM(seg_dl_abgelegt), DM(dl_umordnen_frist), (unsigned)HNAP_FLD_GET(nh, HNAP_NG_HARQ_NDI),
            (unsigned)HNAP_FLD_GET(nh, HNAP_NG_HARQ_BEKANNT), (unsigned)HNAP_FLD_GET(nh, HNAP_NG_HARQ_GILT), D64(harq_clr),
            z2->ton - u->z2_merk.ton, z2->komb - u->z2_merk.komb);
    return w;
}

void pl_ngue_mac_zeile(pl_ngue *u, char *buf, size_t len)
{
    pl_c1_zaehler z;
    ngm_ue_stat ms;
    ngm_ue_regs r;
    char mt[200];
    size_t w = 0;
    int32_t dth = 0;
    if (len) buf[0] = 0;
    if (!u->mac) return;
    const ngm_ue *mac = (const ngm_ue *)u->mac;
    const unsigned kn = pl_ktx_lesen(u->dev, &dth);
    pl_c1_zaehler_lesen(u->dev, &z);
    ngm_ue_statistik(mac, &ms);
    memset(&r, 0, sizeof r);
    ngm_ue_register(mac, &r);
    if (!UM.merk_da) {
        memset(&UM.merk, 0, sizeof UM.merk);
        UM.z_merk = z;
        UM.m_merk = ms;
        UM.t0_us = pl_time_us(u->dev);
        UM.merk_da = 1;
    }
    const pl_c1_stat *s = &u->c1, *m = &UM.merk;
    const pl_c1_zaehler *zm = &UM.z_merk;
    const ngm_ue_stat *mm = &UM.m_merk;
    w = anh(buf, len, w, "[UE] NG %.0f s: ", (double)(pl_time_us(u->dev) - UM.t0_us) / 1e6);
    if (r.angemeldet) w = anh(buf, len, w, "angemeldet EK %04x TA %u", (unsigned)r.ek, (unsigned)u->ta_wr);
    else w = anh(buf, len, w, "nicht angemeldet (%s)", UM.bereit ? "bereit" : "gesperrt");
    w = anh(buf, len, w, "; Typ 10 +%llu (verloren +%llu, fehlend +%llu)",
            (unsigned long long)(s->sw_pakete - m->sw_pakete), (unsigned long long)(s->sw_verloren - m->sw_verloren),
            (unsigned long long)(s->sw_ohne_paket - m->sw_ohne_paket));
    w = anh(buf, len, w, "; Worte DL +%llu (AL1/2/3 +%llu/+%llu/+%llu), UL +%llu (AL1/2/3 +%llu/+%llu/+%llu), rund +%llu, "
            "Anmeldeantwort +%llu",
            (unsigned long long)(UM.worte_dl[1] + UM.worte_dl[2] + UM.worte_dl[3] - UM.wdl_m[1] - UM.wdl_m[2] - UM.wdl_m[3]),
            (unsigned long long)(UM.worte_dl[1] - UM.wdl_m[1]), (unsigned long long)(UM.worte_dl[2] - UM.wdl_m[2]),
            (unsigned long long)(UM.worte_dl[3] - UM.wdl_m[3]),
            (unsigned long long)(UM.worte_ul[1] + UM.worte_ul[2] + UM.worte_ul[3] - UM.wul_m[1] - UM.wul_m[2] - UM.wul_m[3]),
            (unsigned long long)(UM.worte_ul[1] - UM.wul_m[1]), (unsigned long long)(UM.worte_ul[2] - UM.wul_m[2]),
            (unsigned long long)(UM.worte_ul[3] - UM.wul_m[3]), (unsigned long long)(UM.worte_rund - UM.wrund_m),
            (unsigned long long)(UM.worte_anmeld - UM.wanmeld_m));
    w = anh(buf, len, w, "; DL gut/falsch/verloren je Stufe");
    {
        int any = 0;
        for (unsigned k = 0; k < 16u; k++) {
            const uint64_t ok = s->rx_ok[k] - m->rx_ok[k], fa = s->rx_falsch[k] + s->rx_muster[k] - m->rx_falsch[k] -
                                m->rx_muster[k], ve = s->rx_verl[k] - m->rx_verl[k];
            if (!ok && !fa && !ve) continue;
            w = anh(buf, len, w, " %u:%llu/%llu/%llu", k, (unsigned long long)ok, (unsigned long long)fa, (unsigned long long)ve);
            any = 1;
        }
        if (!any) w = anh(buf, len, w, " -");
    }
    w = anh(buf, len, w, "; UL gesendet je Stufe");
    w = liste_stufen(buf, len, w, s->ul_schlitze, m->ul_schlitze);
    w = anh(buf, len, w, ", zu spät +%llu, ohne COMMIT +%llu, verworfen +%llu",
            (unsigned long long)(UM.ul_zu_spaet - UM.ul_zu_spaet_m), (unsigned long long)(UM.ul_ohne_commit - UM.ul_ohne_commit_m),
            (unsigned long long)(UM.verworfen_drop - UM.verworfen_drop_m));
    w = anh(buf, len, w, "; CNT_VERLOREN F/S/A/D +%u/+%u/+%u/+%u, CNT_LATE +%u, CNT_COMMIT_DROP +%u", z.verl[0] - zm->verl[0],
            z.verl[1] - zm->verl[1], z.verl[2] - zm->verl[2], z.verl[3] - zm->verl[3], z.late - zm->late,
            z.commit_drop - zm->commit_drop);
    pl_c1_mess_text(&UM.sref_s, mt, sizeof mt);
    w = anh(buf, len, w, "; SREF %s; NG_KTX n %u", mt, kn);
    if (kn) w = anh(buf, len, w, " %+.1f Hz", pl_ng_cfo_hz(dth));
    pl_c1_mess_text(&UM.dl_s, mt, sizeof mt);
    w = anh(buf, len, w, "; DL %s", mt);
    w = anh(buf, len, w, "; RA +%llu (gesamt %llu), Anmeldungen %llu, verloren %llu, Rahmensprünge %llu",
            (unsigned long long)(u->st.ra_sent - UM.st_ra_m), (unsigned long long)u->st.ra_sent,
            (unsigned long long)ms.anmeldungen, (unsigned long long)ms.anmeldung_verloren, (unsigned long long)UM.brueche);
    w = anh(buf, len, w, "; Rahmen DL→TAP +%llu (rund +%llu, verworfen +%llu), TAP→UL +%llu (abgewiesen +%llu)",
            (unsigned long long)(ms.rahmen_dl_ok - mm->rahmen_dl_ok), (unsigned long long)(ms.rahmen_rund_ok - mm->rahmen_rund_ok),
            (unsigned long long)(ms.rahmen_dl_verworfen - mm->rahmen_dl_verworfen),
            (unsigned long long)(ms.rahmen_ul_ein - mm->rahmen_ul_ein),
            (unsigned long long)(ms.rahmen_ul_abgewiesen - mm->rahmen_ul_abgewiesen));
    zeit_text(&UZ.mac, mt, sizeof mt);                      /* Laufzeit Interrupt Steuerbereich bis COMMIT (C1.16) */
    w = anh(buf, len, w, "; %s", mt);
    if (pl_ngue_harq(u) || pl_ngue_ton(u)) {                /* C2 (Kopf der Funktion) */
        pl_c2_zaehler z2;
        pl_c2_zaehler_lesen(u->dev, &z2);
        w = c2_mac_text(u, buf, len, w, &ms, mm, &z2);
        u->c2_merk = u->c2;
        u->z2_merk = z2;
    }
    (void)w;
    memset(&UZ.mac, 0, sizeof UZ.mac);
    UM.merk = u->c1;
    UM.z_merk = z;
    UM.m_merk = ms;
    UM.st_ra_m = u->st.ra_sent;
    UM.brueche_m = UM.brueche;
    UM.verworfen_drop_m = UM.verworfen_drop;
    UM.ul_zu_spaet_m = UM.ul_zu_spaet;
    UM.ul_ohne_commit_m = UM.ul_ohne_commit;
    memcpy(UM.wdl_m, UM.worte_dl, sizeof UM.wdl_m);
    memcpy(UM.wul_m, UM.worte_ul, sizeof UM.wul_m);
    UM.wrund_m = UM.worte_rund;
    UM.wanmeld_m = UM.worte_anmeld;
    memset(&UM.dl_s, 0, sizeof UM.dl_s);
    memset(&UM.sref_s, 0, sizeof UM.sref_s);
}
#endif

/* ================================================================== Meilenstein C4 (C4.13; phy_pl.h Abschnitt "Meilenstein C4")
 * Wirkt nur mit cfg.c4 = 1 (pl_ngue_c4) – sonst kein Zugriff auf die Register des Stands C4 und keine Zeile.
 *   - Start (pl_ngue_start): pl_init_common schreibt NG_KTX_ST.alle, NG_KTX_CFG und pl_write_stell(0, 0, 0, 0); im Musterbetrieb
 *     mit --ta8/--pegel danach pl_write_stell(ta8 bzw. 8 · --ta, pegel, 0, 0); mit --ta8 ruht TIMING_ADVANCE.
 *   - MAC (ue_c4_mac je ngm_ue_register): stell → pl_write_stell für UL stell_sfz (einmal je Befehl), NG_PEGEL nach RP5;
 *     mitteln bei Änderung (oder fest nach --mitteln); hg_neu; lo_schritt_hz als Zuschlag für die nächste LO-Nachstimmung
 *     des UL (hnap_ng_main.c). Mit fein schreibt die Andockschicht TIMING_ADVANCE nach dem Start nicht mehr.
 *   - Rahmenregler (hnap_ng_main.c, einmal je Rahmen): pl_ngue_rp5, bei einem AGC-Schritt pl_ngue_hg_neu.
 *   - Zeile pl_ngue_c4_zeilen (Zuwachs seit dem letzten Aufruf; NG_KTX_ST.m der Verbindung 0), WÖRTLICH:
 *     "[UE] C4 <t> s: NG_TA soll <s> ist <i> (1/8), NG_PEGEL soll <s> ist <i> (0,25 dB), grob <g> dB (Schritte +<n>); Stellbefehle geschrieben
 *      +<n> wirksam +<n> (NG_STELL_AB 0x<8 hex>); NG_KTX_ST.m <m>; CNT_KTX_NEU +<n>; NG_KTX_CFG 0x<3 hex> (mitteln <0|1>,
 *      tau_sprung <n>, sh_max <n>), mitteln geändert +<n>, hg_neu +<n>, LO-Zuschläge +<n>; fein <0|1>, mitteln <MAC|fest aus|fest ein>"
 *   C4b, nur mit --sond bzw. --gruppe angehängt: "; Sondierungen gesetzt +<n> gesendet +<n> (sond_st), CNT_SOND +<n>; Gruppenworte
 *      getroffen +<n> (NG_UE_ID.gruppe <g>, g_gilt <0|1>)" (gesetzt = Schreibzugriffe mit UE_TON.sond, gesendet = Lesungen mit
 *      UE_TON.sond_st, getroffen = Treffer der Kennungsart 3 im Paket Typ 10)
 *   C4c, mit MAC und fein immer angehängt (auch mit --ta-dl 0): "; ta_dl <N> Ausgleich <a>/8 (Sprünge +<n>, Ausreißer +<n>)"
 *      (a = NG_TA − ta8 der BS vor der Begrenzung, ngm_ue_stat.ta_dl_ausgleich8; Zähler seit der letzten Zeile; Kopf ngm_ue.c)
 */
int pl_ngue_rp5(pl_ngue *u, int erlaubt, int grob_max)
{
    if (!pl_ngue_c4(u) || u->m.art != PL_C1_AUS || !erlaubt) return u->grob_db;
    if (pl_rd(u->dev, HNAP_REG_NG_STELL_AB) & HNAP_NG_STELL_AB_SCHARF_MASK) return u->grob_db;   /* Befehl steht noch aus */
    const int dig = (int)u->pegel_mac - 4 * u->grob_db;
    if (dig >= 0 && dig <= (int)PL_C4_PEGEL_DIG_MAX) return u->grob_db;
    int g = dig > (int)PL_C4_PEGEL_DIG_MAX ? u->grob_db + (dig - (int)PL_C4_PEGEL_DIG_MAX + 3) / 4 : u->grob_db - (3 - dig) / 4;
    if (g > grob_max) g = grob_max;
    if (g < 0) g = 0;
    if (g == u->grob_db) return g;
    u->grob_db = g;
    /* Ausgleich digital, sofort fällig (Unterrahmen des letzten Steuerbereichs ist erreicht); NG_TA.soll bleibt */
    const unsigned ta8 = (unsigned)HNAP_FLD_GET(pl_rd(u->dev, HNAP_REG_NG_TA), HNAP_NG_TA_SOLL);
    const uint32_t k = u->sfz;
    u->pegel_wr = ue_c4_digital(u, u->pegel_mac);
    u->ta8_wr = ta8;
    pl_write_stell(u->dev, ta8, u->pegel_wr, (k >> 3) & 0xFFFFu, k & 7u);
    u->stell_offen = 1;
    u->c4.grob_schritte++;
    return g;
}

/* C4l: Stand der Empfangsregelung (Rahmenregler in hnap_ng_main.c), nur für die Anzeige */
void pl_ngue_rxgain(pl_ngue *u, int gain, int geregelt)
{
    if (u->rx_gain_da && gain != u->rx_gain_anz) u->rx_schritte++;
    u->rx_gain_anz = gain;
    u->rx_geregelt = geregelt;
    u->rx_gain_da = 1;
}

void pl_ngue_hg_neu(pl_ngue *u)
{
    if (!pl_ngue_c4(u)) return;
    pl_ktx_hg_neu(u->dev, 0u);                               /* UE: immer Verbindung 0 (§3.6 a) */
    u->c4.hg_neu_wr++;
}

int pl_ngue_lo_zuschlag(pl_ngue *u)
{
    const int z = u->lo_zuschlag_hz;
    u->lo_zuschlag_hz = 0;
    return z;
}

void pl_ngue_c4_zeilen(pl_ngue *u, char *buf, size_t len)
{
    if (len) buf[0] = 0;
    if (!pl_ngue_c4(u)) return;
    ue_c4_wirksam(u);
    const uint32_t ta = pl_rd(u->dev, HNAP_REG_NG_TA), pg = pl_rd(u->dev, HNAP_REG_NG_PEGEL);
    const uint32_t sa = pl_rd(u->dev, HNAP_REG_NG_STELL_AB), kst = pl_rd(u->dev, HNAP_REG_NG_KTX_ST);
    const uint32_t kc = pl_rd(u->dev, HNAP_REG_NG_KTX_CFG), kn = pl_rd(u->dev, HNAP_REG_CNT_KTX_NEU);
    if (!u->c4_merk_da) {
        memset(&u->c4_merk, 0, sizeof u->c4_merk);
        u->ktx_neu_merk = kn;
        u->c4_merk_da = 1;
    }
    const pl_c4_stat *s = &u->c4, *m = &u->c4_merk;
    const double t = (double)(pl_time_us(u->dev) - u->t0_us) / 1e6;
    snprintf(buf, len, "[UE] C4 %.0f s: NG_TA soll %u ist %u (1/8), NG_PEGEL soll %u ist %u (0,25 dB), grob %d dB (Schritte +%llu); Stellbefehle "
             "geschrieben +%llu wirksam +%llu (NG_STELL_AB 0x%08x); NG_KTX_ST.m %u; CNT_KTX_NEU +%u; NG_KTX_CFG 0x%03x (mitteln %u, "
             "tau_sprung %u, sh_max %u), mitteln geändert +%llu, hg_neu +%llu, LO-Zuschläge +%llu; fein %d, mitteln %s", t,
             (unsigned)HNAP_FLD_GET(ta, HNAP_NG_TA_SOLL), (unsigned)HNAP_FLD_GET(ta, HNAP_NG_TA_IST),
             (unsigned)HNAP_FLD_GET(pg, HNAP_NG_PEGEL_SOLL), (unsigned)HNAP_FLD_GET(pg, HNAP_NG_PEGEL_IST), u->grob_db, D64(grob_schritte),
             D64(stell_wr), D64(stell_wirksam), (unsigned)sa, (unsigned)HNAP_FLD_GET(kst, HNAP_NG_KTX_ST_M), kn - u->ktx_neu_merk,
             (unsigned)kc, (unsigned)HNAP_FLD_GET(kc, HNAP_NG_KTX_CFG_MITTELN), (unsigned)HNAP_FLD_GET(kc, HNAP_NG_KTX_CFG_TAU_SPRUNG),
             (unsigned)HNAP_FLD_GET(kc, HNAP_NG_KTX_CFG_SH_MAX), D64(mitteln_wr), D64(hg_neu_wr), D64(lo_zuschlaege),
             u->cfg.fein ? 1 : 0, u->cfg.mitteln_opt == 1 ? "fest aus" : u->cfg.mitteln_opt == 2 ? "fest ein" : "MAC");
    if (u->rx_gain_da && u->rx_geregelt) {                  /* C4l: nur mit Empfangsregelung */
        size_t l = strlen(buf);
        if (l < len) snprintf(buf + l, len - l, "; RX-Gain %d dB (geregelt, Schritte %llu)", u->rx_gain_anz,
                              (unsigned long long)u->rx_schritte);
    }
    if (u->cfg.sond_periode || u->cfg.gruppen) {            /* C4b (Kopf des Abschnitts) */
        const uint32_t cs = pl_rd(u->dev, HNAP_REG_CNT_SOND), id = pl_rd(u->dev, HNAP_REG_NG_UE_ID);
        size_t l = strlen(buf);
        if (l < len)
            snprintf(buf + l, len - l, "; Sondierungen gesetzt +%llu gesendet +%llu (sond_st), CNT_SOND +%u; Gruppenworte getroffen "
                     "+%llu (NG_UE_ID.gruppe %u, g_gilt %u)", D64(sond_wr), D64(sond_st), cs - u->sond_cnt_merk, D64(gw_treffer),
                     (unsigned)HNAP_FLD_GET(id, HNAP_NG_UE_ID_GRUPPE), (unsigned)HNAP_FLD_GET(id, HNAP_NG_UE_ID_G_GILT));
        u->sond_cnt_merk = cs;
    }
#if HNAP_NG_MAC
    if (u->cfg.fein && u->m.art == PL_C1_AUS && u->mac) {    /* C4c (Kopf des Abschnitts) */
        ngm_ue_stat ms;
        ngm_ue_statistik((const ngm_ue *)u->mac, &ms);
        size_t l = strlen(buf);
        if (l < len)
            snprintf(buf + l, len - l, "; ta_dl %d Ausgleich %d/8 (Sprünge +%llu, Ausreißer +%llu; vom PL +%llu, in der SREF nicht +%llu, davor +%llu)",
                     u->cfg.ta_dl, (int)ms.ta_dl_ausgleich8, (unsigned long long)(ms.ta_dl_spruenge - TDM.spr),
                     (unsigned long long)(ms.ta_dl_ausreisser - TDM.aus), (unsigned long long)(ms.ta_dl_pl - TDM.pl),
                     (unsigned long long)(ms.ta_dl_blind - TDM.blind), (unsigned long long)(ms.ta_dl_pl_vor - TDM.vor));
        TDM.spr = ms.ta_dl_spruenge;
        TDM.aus = ms.ta_dl_ausreisser;
        TDM.pl = ms.ta_dl_pl;
        TDM.blind = ms.ta_dl_blind;
        TDM.vor = ms.ta_dl_pl_vor;
        l = strlen(buf);
        if (u->cfg.sync_eng && l < len) {                    /* C4d (ue_sync_wache) */
            snprintf(buf + l, len - l, "; sync_eng Fenster geöffnet +%llu", (unsigned long long)(u->syw.geoeffnet - u->syw.gemerkt));
            u->syw.gemerkt = u->syw.geoeffnet;
        }
    }
#endif
    u->c4_merk = u->c4;
    u->ktx_neu_merk = kn;
}
