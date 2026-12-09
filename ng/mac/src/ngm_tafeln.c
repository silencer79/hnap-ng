/* ngm_tafeln.c - Tafeln und Schwellen der Wiederholung und der Töne (C2.7; C2-Naht ng/fpga/c2_naht.md §10 H4, H10, H12,
 *                H14, H17)
 *
 * EINE Stelle für alles, was die Messungen C2.1 (ng/sim/ldpc_fest_messung.py Teil H → ng/sim/ergebnis/harq_fest.txt) und
 * C2.2 (ng/sim/ton_messung.py → ng/sim/ergebnis/ton_c2.txt) liefern. Stand C2 Teil 2 (2026-11-28): die Vorgaben von C2.7
 * sind durch die Messwerte ersetzt, wörtlich aus den Berichten ng/stand/c2_teil1_berichte/c2.1-rv-messung.md und
 * c2.2-ton-messung.md. Je Tafel gekennzeichnet: (N) = Vorgabe der Naht, (M) = gemessen (Fundstelle), (S) = Schätzung
 * mit Rechenweg. Wer ersetzt, ändert nur Zahlen in dieser Datei; MAC (ngm_plan.c, ngm_bs.c, ngm_ue.c) und das Modell des
 * Prüfstands (ng/tb/mac_sim/phy_ersatz.c) lesen nur die Namen. Die Verlustkurven je RV-Folge (HQ10/HQ1) und die
 * Verfehlraten der Töne je Es/N0 braucht nur das Modell – sie stehen in ng/tb/mac_sim/phy_ersatz.c.
 *
 * NGM_RV_WERT       (N) PE:75, C2-Naht §0 Nr. 3: RV = (0, 2, 3, 1)[RV-Index], wie ng_sw_rx.v.
 * NGM_RV_FOLGE      (M) C2.1, harq_fest.txt §4.2: (0, 1, 2, 3) = rv 0, 2, 3, 1, indiziert mit pos (nicht n_s): pos = 0
 *                   bei der Erstsendung und bei jedem Neuanfang des Pufferplatzes (UL: RX_DESC.neu = 1); nach einer
 *                   Sendung mit Nachweis, deren Index NGM_RV_FOLGE[pos] war: pos = min(pos + 1, 3); sonst (ohne
 *                   Nachweis; rv 0 im gemischten Wort bei pos >= 1) bleibt pos. n_s zählt für den Abbruch (H5) wie
 *                   bisher. Ein Wort mit neuem Block trägt Index 0 (H4). Grund der Zählung nach pos: (0, 0, 3, 1) ist
 *                   nach 3 Sendungen 0,45/1,74/3,16 dB schlechter als (0, 0, 2, 3) (Stufen 2/10/14, harq_fest.txt §3 b).
 *                   Bestätigt gegen reine Wiederholung und gegen das gemischte Wort, nicht optimiert (andere Reihenfolgen
 *                   als 0, 2, 3, 1 sind nicht gemessen).
 * NGM_GEMISCHT_MAX_STUFE (ngm_tafeln.h)  (M) C2.1, harq_fest.txt §4/§5: Wiederholung im gemischten Wort (rv 0) nur bis
 *                   Stufe 2. Ersetzt den Schalter NGM_WDH_GEMISCHT = 1 von C2.7 (dort als Entscheidung bis zur Messung:
 *                   "gemischt", damit Nutzer mit einem Wort je Unterrahmen keine leeren Schlitze haben). Die Messung
 *                   geht vor: über Stufe 2 kostet rv 0 statt rv 2 bei der zweiten Sendung 1,93 … 6,05 dB. Die Stufen 3
 *                   und 4 sind ungemessen und vorsichtig ausgeschlossen (ihr Nachbar Stufe 5 verliert 1,93 dB).
 * NGM_NEUANFANG_RV0 (M) C2.1, harq_fest.txt §3 d, §4.4: 1 – nach einem Neuanfang des Pufferplatzes (RX_DESC.neu = 1 nach
 *                   einer Sendung ohne Signal, H12) ist der Puffer leer; rv 2 allein wird ab Stufe 2 nie dekodiert (bei
 *                   +40 dB 400 von 400 Blöcken falsch). Seit C2 Teil 2 steht das so in der Naht (H12, H16); der Wert 0
 *                   bleibt nur als Gegenprobe im Prüfstand.
 * NGM_S10_N         (M) C2.1 wörtlich (harq_fest.txt §5, Festkomma ldpc_fest.FEST, 520 Zellen, reiner Rauschkanal):
 *                   Es/N0 in dB für 10 % Restfehler nach n = 1 … 4 Sendungen mit NGM_RV_FOLGE, Bezug LT:4-18 (Zeile
 *                   n = 1 = LT, 10 %); n >= 2: LT10 + gemessener Gewinn im Rauschkanal. Interpoliert (Bit je Zelle):
 *                   Stufen 1, 3, 4, 6, 7, 8, 11, 13 (S). Die Werte für n >= 2 gelten ohne Schwund und unter der Annahme,
 *                   dass der Schätzverlust von LT konstant bleibt – an den Stufen 0 … 4 sind sie deshalb zu günstig
 *                   (Bericht C2.1, Offen). Die MAC wählt die Stufe nur nach Zeile 1 (H14); die Zeilen 2 … 4 braucht das
 *                   Modell des Prüfstands und ngm_tafel_s10 für Auswertungen.
 * NGM_S10_WDH_N     (M) C2.1: dieselbe Messung mit reiner Wiederholung von rv 0 (Tafel HQ10, Klasse 1 "nur rv 0" des
 *                   Berichts, Zeilen n = 1 … 4). Bei Stufe 0 und n = 4 liegt sie 0,11 dB UNTER der Folge rv 0, 2, 3, 1
 *                   (−7,20 gegen −7,09 dB): bei Rate 1/5 bringt die Zusatzredundanz nichts mehr, der Unterschied liegt in
 *                   der Zählunsicherheit (±0,07 dB je Wert).
 * NGM_S1_ERST       (M) LT:4-18, Spalte 1 %.
 * NGM_DELTA_*       (N) H14, PE:149.
 * NGM_SR_FREI       (M) C2.2, ton_c2.txt Teil V2: die SR-Töne, die nicht auf Nachbarträgern der Quittungstöne liegen
 *                   (C2-Naht §2.1), in der Reihenfolge der Vergabe (H17): zuerst 8, 42, 9, 43, 27 (Träger k −6, −4, +8,
 *                   +10, +22: mindestens 3 FFT-Plätze von jedem Quittungsträger, untereinander nicht benachbart), dann
 *                   41, 38, 40, 37 (k −17, −12, +15, +20: 2 Plätze von einem Quittungsträger, zu keinem vergebenen
 *                   benachbart), danach der Rest. Die BS vergibt den ersten freien (ngm_bs.c sr_ton_vergeben).
 *                   C3.11, Luftprobe 3 Befund 1 (ng/funk/c2_2026-11-29/ergebnis.txt:76-83): der Empfänger der BS hat
 *                   einen Rauschbuckel um die Bandmitte – falsche Töne in 3,4 … 5,1 % der Tonsymbole auf k = ±1, 0,6 …
 *                   1,7 % auf k = ±2, 0,1 … 0,4 % auf k = ±3 gegen rund 3·10⁻⁴ je Platz sonst. Bis die neue Tontafel
 *                   kommt (eigenes Paket), vergibt die BS die SR-Töne auf diesen Plätzen nicht mehr: gestrichen sind 22
 *                   (k +1), 39 (k +2), 12 (k +3) und 15 (k −3); Ton 32 (k −2) war schon als Nachbar gesperrt, der
 *                   Quittungston 5 (k −1) bleibt (die Pegelprobe H17 fängt ihn). Es bleiben 18 der 22 Töne; ab dem
 *                   19. Nutzer bekommt ein Nutzer keinen SR-Ton und wird nur abgefragt. In der alten Folge stand 39 an
 *                   dritter Stelle – "mindestens 3 Plätze" gilt jetzt für die ersten fünf, "nicht benachbart" für die
 *                   ersten neun (ngm_tafeln_selbsttest). EINE STELLE zum Ersetzen: die Liste unten; ihre Länge
 *                   NGM_SR_FREI_ZAHL folgt aus ihr (ngm_typen.h kennt keine Zahl der Plätze mehr), und die Trägerlage
 *                   je Ton rechnet ngm_tafel_ton_traeger.
 *                   Seit dem C3-Nachtrag (unten) die Folge der Tafel 3 (NGM_TONTAFEL_3); sie gilt weiter für den Stand C2
 *                   und die Stufe 1 von C3 (symtab_ng3, schlitz_ton.hex).
 * NGM_SR_FREI_K4, NGM_TON_TRAEGER_K4   (M) C3-Nachtrag C3.14n (2026-11-29): Tafel 4 der Töne für symtab_ng4 und
 *                   schlitz_ton4.hex (ab Stufe 2), beide wörtlich aus dem Bericht ng/stand/c3_teil2_berichte/
 *                   c3.25-toene-schreiben.md "FÜR DIE MAC" (Ton t auf Träger NGM_TON_TRAEGER_K4[t], gleich TON_K4 in
 *                   ng/sim/ton_fest.py:365-372). Entscheidung A2 der C3-Naht ("Entschieden am 2026-11-29 08:20"): 22 SR-Töne
 *                   8 … 29, die Töne 28/29 auf k = ∓4 (Fehlalarm im Modell mit dem Rauschbuckel 1,20e-3 … 1,25e-3, C3.25
 *                   ton_c3_probe.txt Teil U) am Ende der Folge – sie gehen erst an den 21. und 22. Nutzer mit Ton. Gesperrt
 *                   sind 30 … 37 (Nachbarträger der Quittungstöne) und 38 … 43 (k = ±1 … ±3). Gewählt wird die Tafel über
 *                   ngm_bs_cfg.tontafel (ngm_tafel_sr_folge, ngm_tafel_ton_traeger_t); ngm_tafeln_selbsttest prüft beide
 *                   Tafeln mit denselben Regeln (H17, Befund 1), die Tafel 4 dazu: jeder Träger genau einmal, kein
 *                   Quittungston auf k = ±1 … ±3, SR-Töne auf k = ±4 nur an den letzten beiden Stellen.
 * NGM_QART_*      (N) H10: F unter +3,4 dB (Schwelle KT/AL1, ngm_dci.c), B unter +3,5 dB (PE:100; C2.2 misst für fünf
 *                   Töne im Rauschkanal 1 % bei +3,43 dB), 1 dB Hysterese. NICHT nachgezogen, weil kein Bericht es
 *                   verlangt: auf der Strecke vom 2026-11-28 (Pegel ±8 dB) liegt die 1-%-Schwelle für fünf Töne im
 *                   Mittel bei +9,05 dB (ton_c2.txt Teil S).
 * NGM_TON_S1_DB     (M) C2.2, ton_c2.txt Teil B, NG_TON 128/36/60: −3,46 / −0,56 / +1,28 / +2,43 / +3,43 dB für 1 … 5 Töne
 *                   eines Senders (Rauschkanal ±100 Hz, Versatz −2 … +2).
 * NGM_TON_S10_DB    (M)/(S) aus den Verfehlraten von ton_c2.txt Teil T (Tafel TON_VERP_RAUSCH in phy_ersatz.c)
 *                   log-linear zwischen den Nachbarpunkten: −5,13 / −2,11 / −0,41 / +0,83 / +1,79 dB (python3,
 *                   2026-11-28, Skript flüchtig im Scratchpad).
 * NGM_TON_PFA       (M) C2.2, ton_c2.txt Teil A: 4,76·10⁻⁴ je leerem Ton, nur Rauschen (8 Referenzen +10 dB ±30 Hz).
 * NGM_PEGEL_RAND_DB (M) C2.2, ton_c2.txt Teil M: 12 dB. Ein erkannter Quittungston gilt nur mit Pegelbyte >=
 *                   2·(SNR_UL + 10·lg(44/n_max) − 12) (H17, ngm_bs.c ton_q); mit 10 dB stiege die 1-%-Schwelle auf der
 *                   Strecke um 0,15 … 0,42 dB, mit 8 dB um bis zu 17 dB.
 */
#include "ngm_tafeln.h"

const uint8_t NGM_RV_WERT[4] = { 0, 2, 3, 1 };
const uint8_t NGM_RV_FOLGE[NGM_HARQ_SEND_MAX] = { 0u, 1u, 2u, 3u };
const uint8_t NGM_NEUANFANG_RV0 = 1;

const double NGM_S10_N[NGM_HARQ_SEND_MAX][NGM_STUFEN] = {
    { -1.22, 0.50, 2.27, 3.97, 5.07, 7.07, 9.59, 10.99, 12.23, 14.49, 16.10, 17.74, 19.11, 21.11, 23.04 },   /* n = 1 */
    { -4.31, -2.90, -1.53, -0.01, 1.00, 2.72, 4.52, 5.55, 6.44, 7.97, 9.07, 10.69, 12.06, 13.09, 14.07 },   /* n = 2 */
    { -6.10, -4.70, -3.34, -1.79, -0.77, 1.00, 2.65, 3.61, 4.43, 5.80, 6.70, 8.51, 9.99, 10.80, 11.57 },   /* n = 3 */
    { -7.09, -5.85, -4.70, -3.20, -2.20, -0.51, 0.93, 1.78, 2.49, 3.65, 4.62, 5.15, 5.81, 6.91, 7.96 }   /* n = 4 */
};

const double NGM_S10_WDH_N[NGM_HARQ_SEND_MAX][NGM_STUFEN] = {
    { -1.22, 0.50, 2.27, 3.97, 5.07, 7.07, 9.59, 10.99, 12.23, 14.49, 16.10, 17.74, 19.11, 21.11, 23.04 },
    { -4.21, -2.50, -0.74, 1.10, 2.27, 4.50, 7.00, 8.39, 9.62, 11.86, 13.29, 15.12, 16.61, 18.39, 20.11 },
    { -5.98, -4.26, -2.48, -0.51, 0.73, 3.15, 5.65, 7.04, 8.27, 10.51, 11.80, 13.76, 15.33, 16.98, 18.58 },
    { -7.20, -5.50, -3.75, -1.66, -0.35, 2.28, 4.76, 6.15, 7.37, 9.59, 10.82, 12.85, 14.47, 16.06, 17.58 }
};

const double NGM_S1_ERST[NGM_STUFEN] = { -0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13,
                                         19.53, 21.50, 23.43 };

const double NGM_DELTA_OK_DB = 0.1;
const double NGM_DELTA_FALSCH_DB = 0.9;
const double NGM_DELTA_OK_C1_DB = 0.01;
const double NGM_DELTA_FALSCH_C1_DB = 0.99;

/* vergebbare SR-Töne in der Reihenfolge der Vergabe (Kopf): ohne 12, 15, 22, 39 (Luftprobe 3, Befund 1) */
const uint8_t NGM_SR_FREI[] = { 8, 42, 9, 43, 27, 41, 38, 40, 37, 14, 11, 35, 25, 36, 26, 16, 13, 10 };
const unsigned NGM_SR_FREI_ZAHL = (unsigned)(sizeof NGM_SR_FREI / sizeof NGM_SR_FREI[0]);

/* C3-Nachtrag (Kopf): Tafel 4 – vergebbare SR-Töne in der Reihenfolge der Vergabe und Ton → Träger k (Bericht C3.25, wörtlich) */
const uint8_t NGM_SR_FREI_K4[] = { 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29 };
const unsigned NGM_SR_FREI_ZAHL_K4 = (unsigned)(sizeof NGM_SR_FREI_K4 / sizeof NGM_SR_FREI_K4[0]);
const int8_t NGM_TON_TRAEGER_K4[NGM_TON_ZAHL] = { -15, -16, 8, 7, -8, -7, 15, 16, -12, 12, -19, 19, -21, 21, -10, 10, -5, 5,
                                                  -11, 11, -20, 20, -22, 22, -13, 13, -18, 18, -4, 4, -17, 17, -14, 14, -9, 9,
                                                  -6, 6, -3, 3, -2, 2, -1, 1 };

const double NGM_QART_F_DB = 3.4;
const double NGM_QART_B_DB = 3.5;
const double NGM_QART_HYST_DB = 1.0;

const double NGM_TON_S1_DB[5] = { -3.46, -0.56, 1.28, 2.43, 3.43 };
const double NGM_TON_S10_DB[5] = { -5.13, -2.11, -0.41, 0.83, 1.79 };
const double NGM_TON_PFA = 4.76e-4;
const double NGM_PEGEL_RAND_DB = 12.0;

double ngm_tafel_s10(unsigned stufe, unsigned n)
{
    return (stufe < NGM_STUFEN && n >= 1u && n <= NGM_HARQ_SEND_MAX) ? NGM_S10_N[n - 1u][stufe] : 1e9;
}

double ngm_tafel_s10_wdh(unsigned stufe, unsigned n)
{
    return (stufe < NGM_STUFEN && n >= 1u && n <= NGM_HARQ_SEND_MAX) ? NGM_S10_WDH_N[n - 1u][stufe] : 1e9;
}

int ngm_tafel_sr_frei(unsigned ton)
{
    for (unsigned i = 0; i < NGM_SR_FREI_ZAHL; i++)
        if (NGM_SR_FREI[i] == ton) return 1;
    return 0;
}

/* C2-Naht §2.1: Ton t liegt auf Trägerindex i = (13·t) mod 44; Träger k = i − 22 für i < 22, sonst i − 21 */
int ngm_tafel_ton_traeger(unsigned ton)
{
    if (ton >= NGM_TON_ZAHL) return 0;
    int i = (int)((13u * ton) % NGM_TON_ZAHL);
    return i < 22 ? i - 22 : i - 21;
}

/* C3-Nachtrag (Kopf): Vergabefolge und Trägerlage je Tontafel; jeder Wert außer NGM_TONTAFEL_4 gilt als Tafel 3 */
const uint8_t *ngm_tafel_sr_folge(unsigned tontafel, unsigned *zahl)
{
    if (tontafel == NGM_TONTAFEL_4) {
        if (zahl) *zahl = NGM_SR_FREI_ZAHL_K4;
        return NGM_SR_FREI_K4;
    }
    if (zahl) *zahl = NGM_SR_FREI_ZAHL;
    return NGM_SR_FREI;
}

int ngm_tafel_sr_frei_t(unsigned tontafel, unsigned ton)
{
    unsigned n = 0;
    const uint8_t *f = ngm_tafel_sr_folge(tontafel, &n);
    for (unsigned i = 0; i < n; i++)
        if (f[i] == ton) return 1;
    return 0;
}

int ngm_tafel_ton_traeger_t(unsigned tontafel, unsigned ton)
{
    if (tontafel != NGM_TONTAFEL_4) return ngm_tafel_ton_traeger(ton);
    return (ton < NGM_TON_ZAHL) ? (int)NGM_TON_TRAEGER_K4[ton] : 0;
}

/* kleinster Abstand des Tons zu einem Quittungsträger (Töne 0 … 7) in FFT-Plätzen; über den Gleichanteil hinweg zählt
 * der Abstand der Trägernummern (k = −1 und k = +1: 2 Plätze). C3-Nachtrag: in der Tontafel tontafel */
static int abstand_quittung(unsigned tontafel, unsigned ton)
{
    int k = ngm_tafel_ton_traeger_t(tontafel, ton), kleinst = 1000;
    for (unsigned q = 0; q < 8u; q++) {
        int d = k - ngm_tafel_ton_traeger_t(tontafel, q);
        if (d < 0) d = -d;
        if (d < kleinst) kleinst = d;
    }
    return kleinst;
}

/* Regeln einer Vergabefolge der SR-Töne (C2-Naht H17, Luftprobe 3 Befund 1; C3.25 für die Tafel 4); Zahl der Verstöße */
static unsigned folge_pruefen(unsigned tontafel)
{
    unsigned fehler = 0, n = 0;
    const uint8_t *f = ngm_tafel_sr_folge(tontafel, &n);
    if (n < 1u || n > NGM_SR_TON_MAX - NGM_SR_TON_MIN + 1u) fehler++;
    for (unsigned i = 0; i < n; i++) {
        int k = ngm_tafel_ton_traeger_t(tontafel, f[i]);
        if (f[i] < NGM_SR_TON_MIN || f[i] > NGM_SR_TON_MAX) fehler++;
        if (abstand_quittung(tontafel, f[i]) < 2) fehler++;                    /* nie auf einem Nachbarträger (§2.1) */
        if (k >= -3 && k <= 3) fehler++;                                       /* Luftprobe 3, Befund 1: nie auf k = ±1 … ±3 */
        if (i < 5u && abstand_quittung(tontafel, f[i]) < 3) fehler++;          /* H17: die ersten fünf ≥ 3 Plätze */
        if (tontafel == NGM_TONTAFEL_4 && (k == 4 || k == -4) && i + 2u < n) fehler++;   /* C3.25: k = ±4 zuletzt (Buckel) */
        for (unsigned j = 0; j < i; j++) {
            int d = k - ngm_tafel_ton_traeger_t(tontafel, f[j]);
            if (f[i] == f[j]) fehler++;                                        /* jeder Ton einmal */
            if (i < 9u && (d == 1 || d == -1)) fehler++;                       /* H17: die ersten neun nicht benachbart */
        }
    }
    return fehler;
}

int ngm_tafeln_selbsttest(void)
{
    unsigned fehler = 0;
    for (unsigned s = 0; s < NGM_STUFEN; s++) {
        if (NGM_S10_N[0][s] != NGM_S10_WDH_N[0][s] || NGM_S1_ERST[s] <= NGM_S10_N[0][s]) fehler++;
        if (s && NGM_S10_N[0][s] <= NGM_S10_N[0][s - 1u]) fehler++;
        for (unsigned n = 1; n < NGM_HARQ_SEND_MAX; n++) {
            /* jede weitere Sendung senkt die Schwelle; Zusatzredundanz ist nicht schlechter als reine Wiederholung –
             * bis auf die Zählunsicherheit der Messung (Stufe 0, n = 4: 0,11 dB, Kopf), Grenze 0,25 dB */
            if (NGM_S10_N[n][s] >= NGM_S10_N[n - 1u][s] || NGM_S10_WDH_N[n][s] >= NGM_S10_WDH_N[n - 1u][s]) fehler++;
            if (NGM_S10_N[n][s] > NGM_S10_WDH_N[n][s] + 0.25) fehler++;
        }
    }
    for (unsigned i = 0; i < NGM_HARQ_SEND_MAX; i++)
        if (NGM_RV_FOLGE[i] > 3u) fehler++;
    if (NGM_RV_FOLGE[0] != 0u || NGM_RV_WERT[0] != 0u) fehler++;                 /* neue Blöcke immer RV 0 (PE:75) */
    fehler += folge_pruefen(NGM_TONTAFEL_3) + folge_pruefen(NGM_TONTAFEL_4);    /* C3-Nachtrag: beide Tontafeln */
    {   /* Tafel 4 (C3.25): jeder Träger k = ±1 … ±22 genau einmal, kein Quittungston (0 … 7) auf k = ±1 … ±3 */
        uint64_t belegt = 0;
        for (unsigned t = 0; t < NGM_TON_ZAHL; t++) {
            const int k = NGM_TON_TRAEGER_K4[t];
            if (k == 0 || k < -22 || k > 22) { fehler++; continue; }
            const unsigned i = (unsigned)(k < 0 ? k + 22 : k + 21);            /* Trägerindex 0 … 43 (C2-Naht §2.1) */
            if ((belegt >> i) & 1u) fehler++;
            belegt |= (uint64_t)1 << i;
            if (t < 8u && k >= -3 && k <= 3) fehler++;
        }
        if (belegt != (((uint64_t)1 << NGM_TON_ZAHL) - 1u)) fehler++;
    }
    for (unsigned i = 0; i < 5u; i++) {
        if (NGM_TON_S10_DB[i] >= NGM_TON_S1_DB[i]) fehler++;
        if (i && NGM_TON_S1_DB[i] <= NGM_TON_S1_DB[i - 1u]) fehler++;
    }
    if (!(NGM_TON_PFA > 0.0 && NGM_TON_PFA < 0.1) || NGM_QART_HYST_DB < 0.0) fehler++;
    if (!(NGM_PEGEL_RAND_DB > 0.0 && NGM_PEGEL_RAND_DB < 30.0)) fehler++;
    if (!(NGM_DELTA_OK_DB > 0.0 && NGM_DELTA_FALSCH_DB > 0.0)) fehler++;
    return fehler ? 1 : 0;
}
