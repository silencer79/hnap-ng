/* main.c - Software-Prüfstand der neuen MAC von HNAP-NG (ng/tb/mac_sim, Plan ng/fpga/einbau_plan_c.md §4 "Prüfung ohne
 * Gerät" (1), §5.1 C1.14, §5.2 C2.7/C2.13): BS-MAC und 1 … 36 UE-MAC aus ng/mac/src in einem Prozess gegen
 * phy_ersatz.c, mit dem unabhängigen Halbduplex-Prüfer hd_pruefer.c und dem TAP-Ersatz tap_ersatz.c.
 *
 * Aufruf: mac_sim [dci_vektoren.txt [Szenario | -k]]   letzte Zeile "NG_TB_RESULT mac_sim PASS|FAIL checks=N failed=M",
 *         Exit 0 nur bei PASS
 *
 * Teile:
 *   1 Steuerwort: Ringtafel, 250 Prüfvektoren aus ng/sim/steuer.py (dci_vektoren.py; alle Kennungsarten), die zwei
 *     Naht-Vektoren aus c1_naht.md §7.2 fest im Quelltext, Packen/Entpacken über alle 2^20 Nutzworte, Kandidatenwahl
 *     und Schwellen der neuen Lage, Bitlagen SW_TAB, Ringadresse, RX_DESC, Treffer (§7.6), W5 (§7.5)
 *   2 MAC-PDU: CRC16 der alten MAC, Segmentierung und Zusammenbau in vier Stufen, mit Blockverlust
 *   3 Steuerelemente: Hin und zurück
 *   4 Prüfer: der Halbduplex-Prüfer gegen absichtlich falsche Pläne (je Regel einer) und zwei Grenzfälle
 *   5 Szenarien (Tafel SZ): je Szenario Halbduplex und Planregeln, Prüfsummen und Ringe, Rahmenbuch (jeder Rahmen genau
 *     einmal und in Reihenfolge oder als verworfen gezählt; Auslauf, bis nichts mehr unterwegs ist), Anmeldung (keine
 *     doppelte EK: keine UL-Kollision), HARQ-Buchführung, kein Wort, das das UE wegen eigener Sendung nicht lesen kann,
 *     dazu je Szenario eigene Größen (Schlitze je Unterrahmen, Klassen, alle Stufen und Fehlerrate am Ziel, Zeitlage,
 *     An-/Abmeldung, Neustart von UE und BS)
 *   6 Durchsatz je Stufe und Richtung mit fester Stufe (ngm_bs_cfg.stufe_fest) gegen die Rechnung Nutzlast × Schlitze/s
 *   7 Kennzahlen: Laufzeit des Planers, Klassenanteile, verfehlte Steuerworte
 * Grenzen der Leistungsprüfungen stehen mit Rechenweg an der Tafel SZ bzw. in teil_durchsatz.
 * Die Teile 1 – 7 laufen mit harq_en = ton_en = 0 (Stand C1, unveränderte Prüfpunkte). C2 (C2-Naht ng/fpga/c2_naht.md):
 *   9 Einzelprüfungen C2: Tafeln (ngm_tafeln.c), Steuerwort-Vektoren V1 – V4 und die W5-/RX_DESC-Beispiele der C2-Naht
 *     §11, HARQ-Prozesse (Lauf H1, NDI H2, Abbruch H5), Umordnung (H11) mit verspäteten, doppelten und fehlenden
 *     Blöcken, Schlange der Steuerelemente "bis quittiert", Tonregel des UE-PL (Beispiele §11 Nr. 4 – 6), Modellkurven
 *  10 Halbduplex-Prüfer mit T1/T2 gegen absichtlich falsche Pläne (Klasse KT, Regeln a, g, Art F)
 *  11 Szenarien mit Wiederholung und Tönen (Tafel SZ2): die Grundprüfungen der Szenarien von Teil 5, dazu
 *     HARQ-Buchführung (jeder Block zugestellt, abgebrochen oder als falsche Quittung gezählt), Pufferplätze, kein
 *     Dekodierauftrag über Fremdem oder Rauschen, Doppel nach verpasster Quittung verworfen, nie Klasse KTU, und je
 *     Szenario: Erstfehlerrate 10 % ± 2 %, Volllast DL in KT, beide Richtungen mit T1, Laufzeit mit Anforderungston
 *  12 Kennzahlen C2, Rechenzeit des Planers mit Wiederholung (1 und 36 UE)
 *  13 Durchsatzpreis der äußeren Schleife (C2.13; Messreihe, entfällt mit dem zweiten Argument -k)
 * Die Grenzen der C2-Szenarien waren geschätzt (C2.7 durfte nicht übersetzen); Rechenweg an der Tafel SZ2. Seit C2.13
 * (erster Übersetzer- und Prüflauf) sind sie nach der Messung gesetzt, Begründung über der Tafel SZ2.
 * C2.13 – ENTSCHEIDUNGEN dieses Pakets im Prüfstand:
 *   - zweites Argument: Name eines Szenarios → nur dieses läuft (Fehlersuche, Schlusszeile NG_TB_TEILLAUF); "-k" → alles
 *     außer Teil 13 (so ruft mutanten.py die Mutanten).
 *   - Auslauf: läuft weiter (höchstens 50 Unterrahmen), solange ein Rahmen, dessen Blöcke alle da sind, noch nicht am TAP
 *     ist – er kann hinter einer Lücke in der Ablage der Umordnung liegen (H11).
 *   - Störungen der Andockschicht und des PL im PHY-Ersatz (Pläne und UE-Sendungen ohne COMMIT, verlorene UL-Schlitze;
 *     Szenario c2_stoerung) und Prüfung von H5 an Plan und Pufferplatz in jedem Szenario mit Wiederholung.
 *   - neue Szenarien c2_klein, c2_voll36, c2_tief14, c2_stoerung, c2_tief_ul, c2_tief_dl; c2_36 mit Untergrenzen für die
 *     Schlitze je Unterrahmen.
 * C2 Teil 2 (Abgleich mit den Messungen C2.1 = ng/sim/ergebnis/harq_fest.txt und C2.2 = ng/sim/ergebnis/ton_c2.txt,
 * ebenfalls ohne Übersetzen geschrieben): Teil 9 prüft die gemessenen Tafeln, die Vergabereihenfolge der SR-Töne, die
 * RV-Folge nach pos und die Kurven des PHY-Ersatzes; Teil 11 prüft in jedem Szenario "kein gemischtes Wort über Stufe
 * 2" und "Neuanfang mit rv 0" und hat das Szenario c2_pegel für die Pegelprobe der Quittungstöne (H17); c2_falsch läuft
 * mit schwachem UL, damit Fehlalarme die Pegelprobe bestehen.
 * C3 (Arbeitspaket C3.11; C3-Naht ng/fpga/c3_naht.md §12, §13, §15 und die Befunde der Luftprobe 3, ng/funk/
 * c2_2026-11-29/ergebnis.txt; ohne Übersetzen geschrieben – alle Grenzen der neuen Szenarien sind SCHÄTZUNGEN, Rechenweg
 * über der Tafel SZ3):
 *  15 Einzelprüfungen C3: Kode T3 (Vektoren der C3-Naht §15 Nr. 1 – 4 fest im Quelltext, dazu c3_vektoren.txt aus
 *     ng/sim/steuer.py: Steuerwort, Systemblock, Anfrage), Block aus lauter Nullen ungültig, SW_TAB mit sb_valid/sb_l,
 *     Zeitvorhalt ngm_ta9 (§15 Nr. 6), Schwellen "T3 fest" (N14), Kurven und Strecke des PHY-Ersatzes, BS und UE einzeln
 *     an ngm_bs_anfrage/ngm_ue_systemblock (N1 – N3, N6 – N10)
 *  16 Szenarien mit neuer Anmeldung (Tafel SZ3; Systemblock, RA-Anfrage, Kode T3) und mit den Schaltern aus der
 *     Luftprobe 3: die Grundprüfungen von Teil 5 und Teil 11, dazu je Szenario Systemblock am Plan, Regeln des
 *     RA-Bursts, Anfragen-Buchführung, Frist N10 ("kein Nutzer länger als 32 Unterrahmen nach seiner Antwort ohne
 *     richtiges UL-Paket"), Zeitlage gleich nach der Anmeldung in −8 … −1 Achteln; Anmeldung mit 1, 2, 14, 36 UE und
 *     Kollisionen, verlorene Antwort (N9), Sperre (N3), verlorene Systemblöcke, Fehlakquisition; freie Abfrage
 *     (Befund 4), UL-Schlitz ohne Signal (Befund 6), gemischtes Wort über Stufe 2 und die Strecke mit periodischer
 *     Verstärkung (Befund 3)
 *  17 Messlauf "Durchsatz DL gegen Schrittweite, Ziel der Erstfehlerrate und Glättung" auf der Strecke mit periodischer
 *     Verstärkung (Befund 3): nur Tabellen, KEIN Prüfpunkt; entfällt wie Teil 13 mit dem zweiten Argument -k
 * ENTSCHEIDUNGEN C3.11 im Prüfstand: c3_vektoren.txt liegt neben dci_vektoren.txt (der Pfad wird aus dem ersten
 * Argument gebildet); Teil 9 prüft die SR-Tafel ohne die Töne 12, 15, 22, 39 (Befund 1); die Teile 1 – 13 laufen mit den
 * Vorgaben der Konfiguration (alte Anmeldung, Kode T2) – an ihnen zeigt sich, dass der Stand C2 unverändert bleibt;
 * zweites Argument "stufenwahl" → nur der Messlauf Teil 17, ein Szenarioname aus SZ3 → nur dieses (wie bei C2.13).
 * C3.13 (2026-11-29, erster Übersetzer- und Prüflauf der Teile 15 – 17; was sich gegenüber C3.11 geändert hat):
 *   Übersetzen: ein Fehler (pe_welt hatte das Feld ul_leer doppelt – der Schalter heißt jetzt ul_leer_max); der erste
 *     Lauf bestand mit 1057 Prüfpunkten. Die Teile 1 – 14 sind Zeile für Zeile der Stand C2 bis auf die SR-Tafel
 *     (Gegenprobe mit der Tafel des Stands C2: nur Titel, Tafelzeile, Laufzeiten und ein sizeof weichen ab).
 *   Schwellen und Kurven: AL_SCHWELLE_T3 und die Kurven des PHY-Ersatzes sind die Messungen C3.3 und C3.2 (Kopf von
 *     phy_ersatz.c); die Prüfpunkte kandidat-c3 und modell-c3 sind nachgezogen. Der Prüfpunkt tafeln nimmt die Länge der
 *     SR-Tafel aus NGM_SR_FREI_ZAHL.
 *   Gegenprobe mit anderer Saat (Umgebung MAC_SIM_SAAT = n im Teillauf; "alle5", "alle11", "alle16" fahren eine ganze
 *     Tafel): je 100 Saaten. Gefunden und behoben – ngm_plan.c: zwei Worte an die Rundsendung in einem Unterrahmen
 *     (neues Szenario c3_rund, Mutant c3_rund_doppelt); Prüfstand: das Rahmenbuch rechnete nach einem UE-Neustart
 *     fremde Blöcke zu einem Rahmen (tap_ersatz.c), der PHY-Ersatz zählte eine Wiederholung an ein eben neu gestartetes
 *     UE als NDI-Fehler; geschätzte Grenzen: c3_antwort jetzt 14 UE mit gestreutem Start (N9 griff mit 8 UE zugleich
 *     in 10 von 100 Saaten nie). Neue Szenarien am Ende der Tafel SZ3: c3_tief14 (macht den Mutanten
 *     c3_erstabfrage_aus erkennbar), c3_rund, c3_schwach (Anmeldung bei −0,5 … +2 dB mit den gemessenen Kurven).
 *     Stand nach den Korrekturen, je 100 Saaten (0 … 99): Tafel SZ 100 von 100, Tafel SZ3 mit allen 22 Szenarien 95
 *     von 100 (die übrigen 5: c3_schwach ohne einen nicht gefangenen Burst), Tafel SZ2 84 von 100.
 *     NICHT behoben, weil Szenarien des Stands C2 mit der alten Anmeldung (Tafel SZ2): c2_tief14 verliert in 7 Saaten
 *     einen oder zwei Nutzer an die Inaktivität (erzwungene Stufe 14, Bericht C2.13 "offen"); c2_voll36 hat in 2 Saaten
 *     zwei UE mit derselben EK (16-bit-Kennung je Burst – die neue Anmeldung hat 24 bit je Serie); c2_tief_dl gibt in
 *     3 Saaten drei statt höchstens zwei Stellbefehle; c2_stoerung meldet in 3 Saaten einen Plan ohne COMMIT am Ende
 *     des Laufs nicht mehr; c2_bs_neustart verliert in einer Saat einen Rahmen, dessen Blöcke noch die alte BS-Instanz
 *     bekam (auch mit dem Rahmenbuch von vor C3.13).
 *   Teil 17: Mittel über vier Saaten, Gegenprobe ohne Schwund und im UL, Auswertung gegen die beste feste Stufe und
 *     gegen die Vorgabe (Kopf über teil_stufenwahl).
 * C3-Nachtrag (C3.14n, 2026-11-29; C3-Naht ng/fpga/c3_naht.md "Entschieden am 2026-11-29 08:20"; GESCHRIEBEN, NICHT
 * ÜBERSETZT UND NICHT GELAUFEN – Schreibspur):
 *   A1: die 15 Szenarien mit neuer Anmeldung fahren mit ra_thr = 1 (BS fest SYNC_THR 0x28F64000); welche Läufe sich
 *     dadurch ändern können und welche Grenze voraussichtlich reißt (c3_schwach, min_nicht_gefangen), steht über der
 *     Tafel SZ3.
 *   A2: Tontafel – Teil 9 prüft im Prüfpunkt tafeln beide Tafeln (zweite Zeile "tafeln": Tafel 4 nach C3.25); im Teil 11/16
 *     zählt "SR-Töne aus der Tafel" nach der Tafel des Szenarios (szenario.tontafel → ngm_bs_cfg.tontafel); neues
 *     Szenario c3_tafel4 am Ende der Tafel SZ3 (24 UE, Tafel 4, Prüfpunkt Tontafel: 22 Nutzer mit SR-Ton aus
 *     NGM_SR_FREI_K4); neuer Mutant c3_tafel_wahl (mutanten.py). Erwartet: 1182 + 3 Prüfpunkte (tafeln Tafel 4,
 *     Tontafel in c3_tafel4, Mutant) zuzüglich der Grundprüfungen des neuen Szenarios.
 */
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "hd_pruefer.h"
#include "ngm_bs.h"
#include "ngm_dci.h"
#include "ngm_harq.h"
#include "ngm_pdu.h"
#include "ngm_phy.h"
#include "ngm_regel.h"
#include "ngm_se.h"
#include "ngm_tafeln.h"
#include "ngm_ue.h"
#include "phy_ersatz.h"
#include "tap_ersatz.h"

#define AUSLAUF_MIN 24u
#define AUSLAUF_MAX 4000u
#define PI 3.14159265358979323846
#define SF_S 0.017                       /* Unterrahmen 64 · 68 / 256 000 s */

static unsigned g_pruef, g_fehl;

static void pruefe(int gut, const char *gruppe, const char *fmt, ...)
{
    va_list ap;
    g_pruef++;
    if (!gut) g_fehl++;
    printf("  %-4s %-16s ", gut ? "gut" : "FEHL", gruppe);
    va_start(ap, fmt);
    vprintf(fmt, ap);
    va_end(ap);
    printf("\n");
}

/* ================================================================================================ 1 Steuerwort */
static int hex_bytes(const char *h, uint8_t *b, unsigned n)
{
    if (strlen(h) != 2u * n) return -1;
    for (unsigned i = 0; i < n; i++) {
        unsigned v;
        char z[3] = { h[2u * i], h[2u * i + 1u], 0 };
        if (sscanf(z, "%2x", &v) != 1) return -1;
        b[i] = (uint8_t)v;
    }
    return 0;
}

static const char *ART_NAME[4] = { "EK", "Rundsendung 0xFFFF", "Anmeldeantwort 0xFFFE", "Gruppe 0xFFF0+g" };

static void teil_steuerwort(const char *pfad)
{
    static pe_welt dek;
    printf("1 Steuerwort Format Z, Kode T2 umlaufend, Ring (ngm_dci.c gegen ng/sim/steuer.py und c1_naht.md §7)\n");
    pruefe(ngm_dci_selbsttest() == 0, "dci", "Ringtafel = Teilblock-Verschachteler TS 36.212 (steuer.py rm_index)");
    pruefe(pe_init(&dek, 1u) == 0, "dci", "Ring der 36 Nutzbit hat Rang 36 (Dekoder des PHY-Ersatzes)");
    {
        /* sw_perm aus c1_naht.md §7.2 (Kodebit c = 36·Strom + k → Ringplatz), Strom 1 = Strom 0 + 36 */
        static const uint8_t PERM0[36] = { 25, 7, 34, 16, 18, 0, 27, 9, 22, 4, 31, 13, 20, 2, 29, 11, 24, 6,
                                           33, 15, 19, 1, 28, 10, 23, 5, 32, 14, 21, 3, 30, 12, 26, 8, 35, 17 };
        const uint8_t *rw = ngm_dci_ring_index();
        unsigned fehl = 0;
        for (unsigned c = 0; c < 72u; c++) {
            unsigned platz = (c < 36u) ? PERM0[c] : PERM0[c - 36u] + 36u;
            if (rw[platz] != c) fehl++;
        }
        pruefe(fehl == 0u, "naht", "sw_perm (c1_naht.md §7.2, Kodebit → Ringplatz) ist die Umkehrung der Ringtafel von "
               "ngm_dci.c (%u Abweichungen)", fehl);
    }

    /* die zwei Prüfvektoren aus c1_naht.md §7.2, fest im Quelltext */
    {
        static const uint8_t R1[9] = { 0xa9, 0x52, 0xde, 0xf8, 0x37, 0x1b, 0xee, 0xcc, 0x1c };
        static const uint8_t R2[9] = { 0xad, 0x09, 0xf4, 0x75, 0x0c, 0x00, 0x29, 0xb7, 0x6c };
        uint8_t r1[NGM_RING_BYTES], r2[NGM_RING_BYTES];
        uint64_t b1 = ngm_dci_block(0x8A153u, 0x1234u), b2 = ngm_dci_block(0x48C24u, 0xFFFEu);
        unsigned l1 = ngm_dci_ring(b1, r1), l2 = ngm_dci_ring(b2, r2);
        pruefe(ngm_dci_crc16(0x8A153u) == 0xED78u && b1 == 0x8A153FF4CULL && b2 == 0x48C24192DULL && l1 == 72u &&
               l2 == 72u && !memcmp(r1, R1, 9) && !memcmp(r2, R2, 9), "naht",
               "c1_naht.md §7.2: CRC16(0x8A153) = 0xED78, Blöcke 0x8A153FF4C / 0x48C24192D, Ringe a952def8… / ad09f475…");
    }

    FILE *f = fopen(pfad, "r");
    if (!f) {
        pruefe(0, "dci", "Prüfvektoren %s nicht lesbar", pfad);
        return;
    }
    char z[512];
    unsigned n_art[4] = { 0 }, ok_art[4] = { 0 }, n = 0, schlecht = 0;
    char erster[160] = "";
    while (fgets(z, sizeof z, f)) {
        if (z[0] == '#' || z[0] == '\n') continue;
        unsigned art, ken, fe[7];
        unsigned long nutz;
        unsigned long long blk;
        char rh[64], eh[3][128];
        if (sscanf(z, "%u %x %lx %llx %63s %127s %127s %127s %u %u %u %u %u %u %u", &art, &ken, &nutz, &blk, rh, eh[0],
                   eh[1], eh[2], &fe[0], &fe[1], &fe[2], &fe[3], &fe[4], &fe[5], &fe[6]) != 15 || art > 3u) {
            schlecht++;
            continue;
        }
        n++;
        n_art[art]++;
        int ok = 1;
        uint64_t b = ngm_dci_block((uint32_t)nutz, (uint16_t)ken);
        ok &= (b == (uint64_t)blk);
        ok &= (ngm_dci_kennung(b) == (uint16_t)ken) && (ngm_dci_nutz(b) == (uint32_t)nutz);
        ngm_sw d;
        ngm_dci_unpack((uint32_t)nutz, &d);
        ok &= d.r == fe[0] && d.maske == fe[1] && d.stufe == fe[2] && d.harq == fe[3] && d.ndi == fe[4] && d.rv == fe[5] &&
              d.f == fe[6];
        ok &= (ngm_dci_pack(&d) == (uint32_t)nutz);
        uint8_t ring[NGM_RING_BYTES], soll[NGM_RING_LEN], e[30];
        ok &= (ngm_dci_ring(b, ring) == NGM_RING_BITS);
        ok &= (hex_bytes(rh, soll, NGM_RING_LEN) == 0) && memcmp(ring, soll, NGM_RING_LEN) == 0;
        for (unsigned j = NGM_RING_LEN; j < NGM_RING_BYTES; j++) ok &= (ring[j] == 0u);
        for (unsigned a = 0; a < 3u; a++) {
            unsigned E = 80u * (a + 1u);
            if (hex_bytes(eh[a], e, E / 8u) != 0) {
                ok = 0;
                continue;
            }
            for (unsigned j = 0; j < E; j++)
                if (((e[j >> 3] >> (j & 7u)) & 1u) != ngm_dci_ringbit(ring, j)) ok = 0;
        }
        ok &= (pe_dekodieren(&dek, ring) == b);
        if (ok) ok_art[art]++;
        else if (!erster[0]) snprintf(erster, sizeof erster, " – erste Abweichung: Kennung %04x Nutzbit %05lx", ken, nutz);
    }
    fclose(f);
    for (unsigned a = 0; a < 4u; a++)
        pruefe(n_art[a] > 0u && ok_art[a] == n_art[a], "dci",
               "Kennungsart %-21s: %3u von %3u Worten – Block, Kennung, Felder (§7.1), Ring 16 Byte (9–15 = 0), e_j AL1–AL3 "
               "= steuer.py, Ring zurück = Block%s", ART_NAME[a], ok_art[a], n_art[a], erster);
    pruefe(n >= 210u && schlecht == 0u, "dci", "%u Prüfvektoren gelesen (verlangt: 10 feste + mindestens 200 zufällige), "
           "%u unlesbare Zeilen", n, schlecht);

    /* Packen/Entpacken: alle 2^20 Nutzworte und Feldbreiten */
    {
        unsigned fehl = 0;
        for (uint32_t nz = 0; nz < (1u << 20); nz++) {
            ngm_sw d;
            ngm_dci_unpack(nz, &d);
            if (ngm_dci_pack(&d) != nz || d.r > 1u || d.maske > 15u || d.stufe > 15u || d.harq > 7u || d.ndi > 15u ||
                d.rv > 3u || d.f > 3u)
                fehl++;
        }
        ngm_sw a = { 1, 0x9, 14, 6, 0x5, 2, 3 }, b;
        ngm_dci_unpack(ngm_dci_pack(&a), &b);
        pruefe(fehl == 0u && !memcmp(&a, &b, sizeof a) && ngm_dci_pack(&a) == 0xCF65Bu, "dci",
               "Packen ∘ Entpacken = Identität für alle 2^20 Nutzworte (%u Fehler); {R1, Maske 9, Stufe 14, HARQ 6, NDI 5, "
               "RV 2, F 3} = 0x%05x (Soll 0xCF65B nach §7.1)", fehl, (unsigned)ngm_dci_pack(&a));
    }

    int k1 = ngm_kand_waehlen(7u, NGM_K0, 1u), k2 = ngm_kand_waehlen(7u, NGM_KU, 1u), k3 = ngm_kand_waehlen(3u, NGM_K0, 2u);
    int k4 = ngm_kand_waehlen(7u, NGM_KU, 3u), k5 = ngm_kand_waehlen(4u, NGM_KU, 1u), k6 = ngm_kand_waehlen(7u, NGM_K0, 3u);
    int k7 = ngm_kand_waehlen(6u, NGM_K0, 2u), k8 = ngm_kand_waehlen(4u, NGM_KT, 1u);
    pruefe(k1 == 2 && k2 == 1 && k3 == 3 && k4 == -1 && k5 == -1 && k6 == 4 && k7 == -1 && k8 == 2, "kandidat",
           "K0/AL1 → SE2, KU/AL1 → SE1, AL2 → SE0+1, KU/AL3 → keiner, KU nur SE2 frei → keiner, AL3 → alle, KT → SE2 "
           "(%d %d %d %d %d %d %d %d)", k1, k2, k3, k4, k5, k6, k7, k8);
    pruefe(ngm_al_bedarf(4.0, NGM_K0) == 1u && ngm_al_bedarf(3.45, NGM_K0) == 2u && ngm_al_bedarf(3.45, NGM_KU) == 1u &&
           ngm_al_bedarf(0.75, NGM_K0) == 2u && ngm_al_bedarf(0.75, NGM_KU) == 3u && ngm_al_bedarf(-0.75, NGM_K0) == 3u &&
           ngm_al_bedarf(NAN, NGM_K0) == 3u && ngm_al_schwelle(NGM_KT, 1u) == 3.4 && ngm_al_schwelle(NGM_KU, 3u) > 1e8 &&
           ngm_al_schwelle(NGM_KT, 2u) > 1e8 && NGM_SCHWELLE_KU_DB == ngm_al_schwelle(NGM_KU, 2u), "kandidat",
           "Bündelung je Klasse aus SNR mit den Schwellen der neuen Lage (steuer_c.txt): K0 +3,5/+0,7/−0,8, KU +3,3/+0,8, "
           "KT +3,4 dB; Regel (d) ab +0,8 dB");
    pruefe(ngm_klasse_lesbar(NGM_K0) == 0x1Fu && ngm_klasse_lesbar(NGM_KU) == 0x0Bu && ngm_klasse_lesbar(NGM_KT) == 0x04u &&
           ngm_klasse_lesbar(NGM_KTU) == 0u && ngm_klasse_lesbar(NGM_KS) == 0u, "kandidat",
           "lesbare Kandidaten je Klasse nach Plan §1.2 (neue Lage)");
    ngm_plan p;
    memset(&p, 0, sizeof p);
    p.sw[0].gueltig = 1;
    p.sw[0].kand = 2;
    p.sw[2].gueltig = 1;
    p.sw[2].kand = 3;
    p.ul[1].gueltig = 1;
    p.ul[1].stufe = 9;
    p.ul[1].rv = 2;
    p.ul[1].neu = 1;
    p.ul[1].platz = 5;
    p.ul[1].nutzer = 33;
    p.ul[3].gueltig = 1;
    p.ul[3].stufe = 14;
    p.ul[3].nutzer = 63;
    pruefe(ngm_sw_tab_wort(&p) == 0x00480B0Au && ngm_sw_ring_adresse(1u, 2u) == 0xFE0u &&
           ngm_sw_ring_adresse(0u, 0u) == 0x7C0u && ngm_rx_desc_lo(&p) == (0xF000u | (0x9B61u << 16)) &&
           ngm_rx_desc_hi(&p) == (0xF000u | (0xE03Fu << 16)), "naht",
           "SW_TAB, Ringadresse, RX_DESC nach §7.3/§7.4 (SW_TAB 0x%08x, RX_DESC_LO 0x%08x, _HI 0x%08x)",
           ngm_sw_tab_wort(&p), ngm_rx_desc_lo(&p), ngm_rx_desc_hi(&p));
    {
        static const uint8_t SOLL[8] = { 0x4C, 0xFF, 0x53, 0xA1, 0x08, 0x04, 0x02, 0x00 };
        ngm_treffer t = { 4, 2, 0x8A153FF4CULL }, u;
        uint8_t b[8];
        ngm_treffer_in_bytes(&t, b);
        ngm_treffer_aus_bytes(b, &u);
        ngm_w5 w5, w5b;
        ngm_w5_zerlegen(0xBEEFBB35u, &w5);
        ngm_w5_zerlegen(0xBEEFBB3Du, &w5b);
        pruefe(!memcmp(b, SOLL, 8) && u.block == t.block && u.kand == 4u && u.art == 2u && w5.kennung == 0xBEEFu &&
               w5.prozess == 5u && w5.neu == 1u && w5.sendungen == 2u && w5.platz == 6u && w5.verloren == 3u &&
               w5.maske == 5u && !memcmp(&w5, &w5b, sizeof w5), "naht",
               "Treffer (§7.6): Byte 0–4 = block[7:0] … [35:32], 5 = kand, 6 = Kennungsart, 7 = 0; W5 (§7.5) "
               "{kennung, prozess, neu, sendungen, platz, verloren, 0, maske}");
    }
}

/* ================================================================================================ 2 MAC-PDU */
typedef struct {
    uint32_t naechste;
    unsigned falsch, se;
    int32_t  erst[256], letzt[256];
    uint8_t  an[256];
    int64_t  zuletzt;
    int      ordnung;
} pdu_ctx;

static unsigned pdu_laenge(uint32_t i, int mindestens4)
{
    static const unsigned L[20] = { 1, 2, 3, 20, 21, 22, 23, 60, 427, 428, 429, 430, 431, 1000, 1023, 1024, 1514, 300, 7,
                                    64 };
    unsigned n = L[i % 20u];
    return (mindestens4 && n < 4u) ? n + 4u : n;
}

static void pdu_fuellen(uint32_t i, uint8_t *d, unsigned n)
{
    for (unsigned j = 0; j < n; j++) d[j] = (uint8_t)(i * 13u + j);
    if (n >= 4u) {
        d[0] = (uint8_t)(i >> 24);
        d[1] = (uint8_t)(i >> 16);
        d[2] = (uint8_t)(i >> 8);
        d[3] = (uint8_t)i;
    }
}

static int pdu_gleich(uint32_t i, const uint8_t *d, unsigned n, int mindestens4)
{
    static uint8_t soll[NGM_RAHMEN_MAX];
    if (n != pdu_laenge(i, mindestens4)) return 0;
    pdu_fuellen(i, soll, n);
    return memcmp(soll, d, n) == 0;
}

static void pdu_folge(void *arg, const uint8_t *d, unsigned n)
{
    pdu_ctx *c = arg;
    if (!pdu_gleich(c->naechste, d, n, 0)) c->falsch++;
    c->naechste++;
}

static void pdu_index(void *arg, const uint8_t *d, unsigned n)
{
    pdu_ctx *c = arg;
    uint32_t i = (n >= 4u) ? ((uint32_t)d[0] << 24) | ((uint32_t)d[1] << 16) | ((uint32_t)d[2] << 8) | d[3] : 0xFFFFFFFFu;
    if (i >= 256u || !pdu_gleich(i, d, n, 1)) {
        c->falsch++;
        return;
    }
    if ((int64_t)i <= c->zuletzt) c->ordnung = 0;
    c->zuletzt = (int64_t)i;
    c->an[i]++;
}

static void pdu_se(void *arg, unsigned art, const uint8_t *d, unsigned n)
{
    pdu_ctx *c = arg;
    if ((art == NGM_SE_PUFFER && n == 1u && d[0] == 0x55u) || (art == NGM_SE_ANMELD && n == 8u && d[7] == 0xA5u)) c->se++;
    else c->falsch++;
}

static void pdu_spur(void *arg, uint32_t blk, uint32_t tag, int ende)
{
    pdu_ctx *c = arg;
    (void)ende;
    if (tag >= 256u || blk == NGM_BLK_VERWORFEN) return;
    if (c->erst[tag] < 0) c->erst[tag] = (int32_t)blk;
    c->letzt[tag] = (int32_t)blk;
}

static void teil_pdu(void)
{
    static ngm_sender s;
    static ngm_empfaenger e;
    static uint8_t blk[NGM_BLOCK_MAX], buf[NGM_RAHMEN_MAX];
    static pdu_ctx c;
    static const uint8_t pruef[9] = { '1', '2', '3', '4', '5', '6', '7', '8', '9' };
    const uint8_t null = 0;
    printf("2 MAC-PDU (ngm_pdu.c)\n");
    pruefe(ngm_crc16_liquid(pruef, 9) == 0xB4D3u && ngm_crc16_liquid(&null, 1) == 0x4040u, "pdu",
           "CRC16 der alten MAC: \"123456789\" → 0xB4D3, 00 → 0x4040 (fpga/model/hnap_fxp/crc.py)");
    static const unsigned STUFEN[4] = { 0, 1, 7, 14 };
    for (unsigned a = 0; a < 4u; a++) {
        unsigned st = STUFEN[a], tbs = ngm_tbs_bytes(st);
        uint32_t ein = 0, ziel = 60;
        unsigned bloecke = 0, se_soll = 0;
        int crc = 1, zerl = 1;
        ngm_sender_init(&s);
        ngm_empf_init(&e);
        memset(&c, 0, sizeof c);
        while (c.naechste < ziel && bloecke < 20000u) {
            while (ein < ziel && ngm_sender_frei(&s) > 0u) {
                unsigned n = pdu_laenge(ein, 0);
                pdu_fuellen(ein, buf, n);
                ngm_sender_ein(&s, buf, n, ein);
                ein++;
            }
            ngm_bau b;
            ngm_bau_start(&b, blk, tbs);
            if (bloecke % 3u == 0u) {
                uint8_t x = 0x55;
                if (ngm_bau_se(&b, NGM_SE_PUFFER, &x, 1) >= 0) se_soll++;
            }
            if (bloecke % 7u == 0u) {
                uint8_t x[8] = { 1, 2, 3, 4, 5, 6, 7, 0xA5 };
                if (ngm_bau_se(&b, NGM_SE_ANMELD, x, 8) >= 0) se_soll++;
            }
            ngm_bau_daten(&b, &s, bloecke, NULL, NULL);
            ngm_bau_ende(&b);
            if (!ngm_block_crc_pruefen(blk, tbs)) crc = 0;
            if (ngm_block_zerlegen(blk, tbs, &e, pdu_se, pdu_folge, &c) < 0) zerl = 0;
            bloecke++;
        }
        pruefe(c.naechste == ziel && c.falsch == 0u && crc && zerl && c.se == se_soll && e.rahmen_verworfen == 0u &&
               e.seg_verloren == 0u, "pdu", "Stufe %2u (%3u Byte): %u Rahmen 1 … 1514 Byte in %u Blöcken, alle in "
               "Reihenfolge und unverändert, %u Steuerelemente", st, tbs, (unsigned)c.naechste, bloecke, c.se);
    }
    /* Blockverlust: jeder vierte Block fehlt */
    {
        unsigned st = 2, tbs = ngm_tbs_bytes(st), bloecke = 0, erwartet = 0, an = 0, falsch_an = 0;
        uint32_t ein = 0, ziel = 200;
        ngm_sender_init(&s);
        ngm_empf_init(&e);
        memset(&c, 0, sizeof c);
        c.zuletzt = -1;
        c.ordnung = 1;
        for (unsigned i = 0; i < 256u; i++) c.erst[i] = c.letzt[i] = -1;
        while ((ein < ziel || s.zahl) && bloecke < 20000u) {
            while (ein < ziel && ngm_sender_frei(&s) > 0u) {
                unsigned n = pdu_laenge(ein, 1);
                pdu_fuellen(ein, buf, n);
                ngm_sender_ein(&s, buf, n, ein);
                ein++;
            }
            ngm_bau b;
            ngm_bau_start(&b, blk, tbs);
            ngm_bau_daten(&b, &s, bloecke, pdu_spur, &c);
            ngm_bau_ende(&b);
            if (bloecke % 4u != 3u) ngm_block_zerlegen(blk, tbs, &e, pdu_se, pdu_index, &c);
            bloecke++;
        }
        for (uint32_t i = 0; i < ziel; i++) {
            int verl = 0;
            for (int32_t b = c.erst[i]; b >= 0 && b <= c.letzt[i]; b++) verl |= (b % 4 == 3);
            if (!verl) erwartet++;
            if (c.an[i] == 1u && !verl) an++;
            if (c.an[i] && verl) falsch_an++;
        }
        pruefe(an == erwartet && falsch_an == 0u && c.falsch == 0u && c.ordnung && e.rahmen_verworfen > 0u, "pdu",
               "jeder 4. Block verloren: %u von %u Rahmen ohne verlorenes Segment angekommen, keiner mit Lücke, "
               "Empfänger zählt %llu verworfen, %llu Segmente fehlen", an, erwartet,
               (unsigned long long)e.rahmen_verworfen, (unsigned long long)e.seg_verloren);
    }
}

/* ================================================================================================ 3 Steuerelemente */
static void teil_se(void)
{
    printf("3 Steuerelemente (ngm_se.c)\n");
    static const int TA[3] = { -8, 127, -128 }, PE[3] = { -3, 31, -32 }, FR[3] = { 100, 511, -512 };
    int ok = 1;
    for (unsigned i = 0; i < 3u; i++) {
        ngm_se_nachf a, b;
        uint8_t d[3];
        a.ta8 = TA[i];
        a.pegel = PE[i];
        a.freq = FR[i];
        ngm_se_nachf_packen(&a, d);
        ngm_se_nachf_lesen(d, &b);
        ok &= (a.ta8 == b.ta8 && a.pegel == b.pegel && a.freq == b.freq);
    }
    pruefe(ok, "se", "Nachführung: TA s8, Leistung s6, Frequenz s10 hin und zurück, auch an den Grenzen");
    ngm_se_anmeld a, b;
    uint8_t d8[8];
    memset(&a, 0, sizeof a);
    memset(&b, 0, sizeof b);
    a.kennung = 0x00ABCDu;
    a.ek = 0x1234u;
    a.ta8 = 280u;
    a.pegel = 85u;                                          /* C4m: 7 bit (bis C4l 17: 5 bit) */
    a.sr_ton = 43u;
    a.quittungsart = 2u;
    ngm_se_anmeld_packen(&a, d8);
    ngm_se_anmeld_lesen(d8, &b);
    pruefe(memcmp(&a, &b, sizeof a) == 0 && ngm_se_laenge(NGM_SE_ANMELD) == 8, "se",
           "Anmeldeantwort 8 Byte: Kennung 24, EK 16, TA 9, Leistung 5, SR-Ton 6 (bis 43), Quittungsart 2");
    ngm_se_konfig k, l;
    uint8_t d4[4];
    memset(&k, 0, sizeof k);
    memset(&l, 0, sizeof l);
    k.quittungsart = 1u;
    k.sr_periode = 1u;
    k.sr_ton = 21u;
    k.sond_periode = 64u;
    k.sond_versatz = 200u;
    k.gruppe = 9u;
    k.gruppe_platz = 3u;
    ngm_se_konfig_packen(&k, d4);
    ngm_se_konfig_lesen(d4, &l);
    pruefe(memcmp(&k, &l, sizeof k) == 0, "se", "Konfiguration 4 Byte hin und zurück");
    int mono = 1;
    for (unsigned c = 1; c < 256u; c++)
        mono &= ngm_se_puffer_bytes(c) > ngm_se_puffer_bytes(c - 1u) && ngm_se_puffer_kode(ngm_se_puffer_bytes(c)) == c;
    pruefe(mono && ngm_se_puffer_kode(0u) == 0u && ngm_se_puffer_kode(1u) == 1u && ngm_se_puffer_kode(49152u) < 255u, "se",
           "Pufferstand: Kodes streng steigend, Kode(Obergrenze(c)) = c, 49 152 Byte darstellbar (G(255) = %u)",
           (unsigned)ngm_se_puffer_bytes(255u));
    uint8_t q = ngm_se_kanal_kode(12.3, 2u);
    pruefe(fabs(ngm_se_kanal_snr(q) - 12.25) < 1e-9 && ngm_se_kanal_streuung(q) == 2u &&
           ngm_se_kanal_snr(ngm_se_kanal_kode(-20.0, 0u)) == -8.0 && ngm_se_kanal_snr(ngm_se_kanal_kode(40.0, 0u)) == 39.25 &&
           fabs(ngm_se_kanal_snr(ngm_se_kanal_kode(24.6, 0u)) - 24.25) < 1e-9,
           "se", "Kanalgüte: 0,75-dB-Schritte, −8 … +39,25 dB begrenzt, Streuung 2 bit");
}

/* ================================================================================================ 4 Prüfer */
#define EK_A 0x0011u
#define EK_B 0x0022u

static void hp_leer(ngm_plan *p, uint32_t K)
{
    memset(p, 0, sizeof *p);
    p->sfz = K;
    p->k_sf = (uint8_t)(K % 8u);
    for (unsigned k = 0; k < NGM_SCHLITZE; k++) {
        p->dl[k].stufe = p->ul[k].stufe = NGM_STUFE_KEINE;
        p->dl[k].nutzer = p->ul[k].nutzer = NGM_NUTZER_KEIN;
    }
}

static void hp_wort(ngm_plan *p, unsigned s, unsigned kand, uint16_t ken, unsigned r, unsigned maske, unsigned stufe)
{
    ngm_sw d;
    memset(&d, 0, sizeof d);
    d.r = (uint8_t)r;
    d.maske = (uint8_t)maske;
    d.stufe = (uint8_t)stufe;
    p->sw[s].gueltig = 1;
    p->sw[s].kand = (uint8_t)kand;
    p->sw[s].kennung = ken;
    p->sw[s].nutz = ngm_dci_pack(&d);
}

static void hp_dl(ngm_plan *p, unsigned k, uint16_t ken, unsigned stufe)
{
    p->dl[k].gueltig = 1;
    p->dl[k].kennung = ken;
    p->dl[k].stufe = (uint8_t)stufe;
}

static void hp_ul(ngm_plan *p, unsigned k, uint16_t ken, unsigned nutzer, unsigned stufe)
{
    p->ul[k].gueltig = 1;
    p->ul[k].kennung = ken;
    p->ul[k].nutzer = (uint8_t)nutzer;
    p->ul[k].stufe = (uint8_t)stufe;
}

/* ein Fall: erwartet = Regel, die anschlagen muss (−1: keine) */
static void hp_fall(const char *text, const ngm_plan *p, const ngm_plan *vor, int vorlauf, int erwartet, int ptt_noetig)
{
    static const char *RN[HD_REGELN] = { "Worte", "Kennung", "Doppel", "Zuordnung", "SF0", "Anmeldung", "Halbduplex",
                                         "Klasse KT", "Regel a", "Regel g", "Art F" };
    hd_nutzer n[NGM_NUTZER_MAX];
    hd_stat st;
    memset(n, 0, sizeof n);
    memset(&st, 0, sizeof st);
    n[3].bekannt = 1;
    n[3].ek = EK_A;
    n[3].vorlauf = vorlauf;
    n[7].bekannt = 1;
    n[7].ek = EK_B;
    n[7].vorlauf = 49;
    hd_pruefen(&st, p, vor, n);
    int gut = (erwartet < 0) ? hd_verstoesse(&st) == 0u : st.v[erwartet] > 0u;
    if (ptt_noetig) gut &= st.ptt_ueberdeckt > 0u;
    pruefe(gut, "pruefer", "%s → %s (Verstöße %llu%s%s)", text, erwartet < 0 ? "kein Verstoß" : RN[erwartet],
           (unsigned long long)hd_verstoesse(&st), st.erster[0] ? ": " : "", st.erster);
}

static void teil_pruefer(void)
{
    ngm_plan p, v;
    printf("4 Halbduplex-Prüfer gegen absichtlich falsche Pläne (Nutzer 3 = EK 0x0011, Nutzer 7 = EK 0x0022, Vorlauf 49)\n");
    /* gültig: A bekommt D0, D1 (Wort AL1 in SE2), B bekommt U0 … U3 (Wort AL1 in SE1); im Vorplan hatte B U0 */
    hp_leer(&v, 16);
    hp_wort(&v, 0, 1, EK_B, 1, 1, 3);
    hp_ul(&v, 0, EK_B, 7, 3);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 2, EK_A, 0, 3, 5);
    hp_dl(&p, 0, EK_A, 5);
    hp_dl(&p, 1, EK_A, 5);
    hp_wort(&p, 1, 1, EK_B, 1, 15, 3);
    for (unsigned k = 0; k < 4u; k++) hp_ul(&p, k, EK_B, 7, 3);
    hp_fall("gültiger Plan (D0/D1 an A, U0–U3 an B)", &p, &v, 49, -1, 0);
    /* D0 nach eigener U2 */
    hp_leer(&v, 16);
    hp_wort(&v, 0, 1, EK_A, 1, 4, 3);
    hp_ul(&v, 2, EK_A, 3, 3);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, EK_A, 0, 1, 5);
    hp_dl(&p, 0, EK_A, 5);
    hp_fall("D0 an A, A sendet U2 von K − 1", &p, &v, 49, HD_HALBDUPLEX, 0);
    /* Wort in SE2 nach eigener U2 (Klasse KU) */
    hp_leer(&p, 17);
    hp_wort(&p, 0, 2, EK_A, 1, 1, 3);
    hp_ul(&p, 0, EK_A, 3, 3);
    hp_fall("Wort AL1 in SE2 an A in Klasse KU", &p, &v, 49, HD_HALBDUPLEX, 0);
    /* D1 nach eigener U3 */
    hp_leer(&v, 16);
    hp_wort(&v, 0, 1, EK_A, 1, 8, 3);
    hp_ul(&v, 3, EK_A, 3, 3);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, EK_A, 0, 2, 5);
    hp_dl(&p, 1, EK_A, 5);
    hp_fall("D1 an A, A sendet U3 von K − 1", &p, &v, 49, HD_HALBDUPLEX, 0);
    /* D2 und U0 im selben Unterrahmen */
    hp_leer(&p, 17);
    hp_wort(&p, 0, 0, EK_A, 0, 4, 5);
    hp_dl(&p, 2, EK_A, 5);
    hp_wort(&p, 1, 1, EK_A, 1, 1, 3);
    hp_ul(&p, 0, EK_A, 3, 3);
    hp_fall("D2 und U0 an A", &p, NULL, 49, HD_HALBDUPLEX, 0);
    /* D3 und U1 */
    hp_leer(&p, 17);
    hp_wort(&p, 0, 0, EK_A, 0, 8, 5);
    hp_dl(&p, 3, EK_A, 5);
    hp_wort(&p, 1, 1, EK_A, 1, 2, 3);
    hp_ul(&p, 1, EK_A, 3, 3);
    hp_fall("D3 und U1 an A", &p, NULL, 49, HD_HALBDUPLEX, 0);
    /* Unterrahmen 0 */
    hp_leer(&p, 24);
    hp_wort(&p, 0, 1, EK_B, 1, 2, 3);
    hp_ul(&p, 1, EK_B, 7, 3);
    hp_fall("Unterrahmen 0 mit U1 an B", &p, NULL, 49, HD_SF0, 0);
    hp_fall("Unterrahmen 0 mit U1 an B: Sync-Info DL 59–62 in der eigenen Sendung", &p, NULL, 49, HD_HALBDUPLEX, 0);
    hp_leer(&p, 24);
    hp_wort(&p, 0, 1, EK_A, 0, 8, 3);
    hp_dl(&p, 3, EK_A, 3);
    hp_fall("Unterrahmen 0 mit D3", &p, NULL, 49, HD_SF0, 0);
    /* Regel (f): zwei DL-Worte an dieselbe EK */
    hp_leer(&p, 17);
    hp_wort(&p, 0, 0, EK_A, 0, 1, 5);
    hp_wort(&p, 1, 1, EK_A, 0, 2, 6);
    hp_dl(&p, 0, EK_A, 5);
    hp_dl(&p, 1, EK_A, 6);
    hp_fall("zwei DL-Worte an A (Regel f)", &p, NULL, 49, HD_DOPPEL, 0);
    /* Zuordnung */
    hp_leer(&p, 17);
    hp_dl(&p, 0, EK_A, 5);
    hp_fall("D0 ohne Wort", &p, NULL, 49, HD_ZUORDNUNG, 0);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 2, EK_A, 0, 1, 6);
    hp_dl(&p, 0, EK_A, 5);
    hp_fall("Wort Stufe 6, Schlitz Stufe 5", &p, NULL, 49, HD_ZUORDNUNG, 0);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 2, EK_A, 1, 4, 3);
    hp_ul(&p, 2, EK_B, 7, 3);
    hp_wort(&p, 1, 1, EK_B, 1, 4, 3);
    hp_fall("UL-Wort an A nennt U2, der Plan gibt U2 an B", &p, NULL, 49, HD_ZUORDNUNG, 0);
    /* SE doppelt */
    hp_leer(&p, 17);
    hp_wort(&p, 0, 4, EK_A, 0, 1, 5);
    hp_wort(&p, 1, 2, EK_B, 1, 1, 3);
    hp_dl(&p, 0, EK_A, 5);
    hp_ul(&p, 0, EK_B, 7, 3);
    hp_fall("AL3 und AL1 in SE2 zugleich", &p, NULL, 49, HD_WORTE, 0);
    /* Anmeldeantwort nicht AL3 */
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, NGM_EK_ANMELD, 0, 4, 0);
    hp_dl(&p, 2, NGM_EK_ANMELD, 0);
    hp_fall("Anmeldeantwort mit AL1", &p, NULL, 49, HD_ANMELD, 0);
    /* unbekannte Kennung */
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, 0x0999u, 0, 4, 0);
    hp_dl(&p, 2, 0x0999u, 0);
    hp_fall("Wort an unbekannte EK 0x0999", &p, NULL, 49, HD_KENNUNG, 0);
    /* Rundsendung in D0, A sendete U2 */
    hp_leer(&v, 16);
    hp_wort(&v, 0, 1, EK_A, 1, 4, 3);
    hp_ul(&v, 2, EK_A, 3, 3);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 0, NGM_EK_RUND, 0, 1, 2);
    hp_dl(&p, 0, NGM_EK_RUND, 2);
    hp_fall("Rundsendung in D0, A sendet U2 von K − 1", &p, &v, 49, HD_HALBDUPLEX, 0);
    /* Grenzfall Vorlauf: D1 (letztes Fenster endet bei 68·32 + 66 = 2242) und U0 (beginnt bei 68·34 − V) */
    hp_leer(&p, 17);
    hp_wort(&p, 0, 2, EK_A, 0, 2, 5);
    hp_dl(&p, 1, EK_A, 5);
    hp_wort(&p, 1, 1, EK_A, 1, 1, 3);
    hp_ul(&p, 0, EK_A, 3, 3);
    hp_fall("D1 und U0 an A mit Vorlauf 70 (Grenze, Kopf ngm_plan.c)", &p, NULL, 70, -1, 1);
    hp_fall("D1 und U0 an A mit Vorlauf 71", &p, NULL, 71, HD_HALBDUPLEX, 0);
    hp_fall("D1 und U0 an A mit Vorlauf 35: nur PTT-Vorlauf über DL 32 (erlaubt, gezählt)", &p, NULL, 35, -1, 1);
}

/* ================================================================================================ 5 Szenarien */
typedef struct {
    const char *name;
    int      n_ue, dauer;
    double   dl_last, ul_last;          /* Byte je Unterrahmen und UE; < 0 Volllast; 0 keine */
    unsigned rmin, rmax;                /* Rahmengröße */
    double   snr_lo, snr_hi;            /* UE i: lo + (hi − lo)·i/(n − 1); bei Profil 1 Versatz zur Rampe */
    int      profil;                    /* 0 konstant, 1 Rampe, 2 Hüllkurve */
    double   huelle_hz;
    unsigned n_punkte;
    uint32_t p_sfz[PE_PUNKTE];
    double   p_db[PE_PUNKTE];
    int      start_streu;
    double   laufzeit, drift;
    int      rund_periode;
    int      ereignis;                  /* 0 keins, 1 An-/Abmeldung, 2 Neustart UE 1, 3 Neustart der BS */
    double   min_dl, min_ul;            /* gut empfangene Schlitze je Unterrahmen, Summe über alle UE (0 = keine Grenze) */
    int      min_ku, nur_k0, alle_stufen, jeder_rahmen, min_ta, ziel_fehler, wort_ziel;
    unsigned stufe_fest;                /* ngm_bs_cfg.stufe_fest */
    uint32_t mess_ab;                   /* Messfenster der Bytes am TAP: mess_ab … dauer */
    /* ab C2 (alles 0 = Stand C1): */
    int      harq, ton;                 /* harq_en, ton_en an BS, allen UE und im PHY-Ersatz */
    unsigned qart_fest;                 /* ngm_bs_cfg.quittungsart_fest: 0 = Regel (h), q + 1 = Art q */
    int      sr_aus;                    /* ngm_bs_cfg.sr_aus */
    double   ul_versatz;                /* UL-SNR gegen DL-SNR in dB */
    double   ton_fa;                    /* > 0: Fehlalarmrate je leerem Ton statt NGM_TON_PFA */
    double   ton_spaet;                 /* Anteil der T1-Pakete, die den Tick verfehlen */
    int      sr_mess, sr_abstand;       /* einzelne UL-Rahmen aus der Ruhe, mittlerer Abstand in Unterrahmen */
    int      erst_dl, erst_ul;          /* Erstfehlerrate 10 % ± 2 % prüfen */
    double   min_kt;                    /* Anteil der Unterrahmen in Klasse KT im Messfenster mindestens */
    int      kein_kt;                   /* nie Klasse KT */
    int      min_doppel, min_falschq, min_wechsel, min_sr, min_wdh, min_spaet;   /* der Fall muss im Lauf vorkommen */
    int      zwang;                     /* erzwungene Stufe über der tragenden: Erstsendungen fallen, Wiederholungen tragen */
    double   max_verlust;               /* Rahmen mit verlorenem Block höchstens dieser Anteil der gesendeten (0 = keine Grenze) */
    int      pegel;                     /* C2 Teil 2, Pegelprobe H17: trotz vieler Fehlalarme (ton_fa) höchstens 2 falsche
                                         * Quittungen, mindestens 5 verworfene Quittungstöne */
    /* ab C2.13: */
    unsigned stufe_fest_dl, stufe_fest_ul;   /* ngm_bs_cfg.stufe_fest_dl/_ul (s + 1; gehen stufe_fest vor) */
    double   plan_weg, sendung_weg, ul_verloren;   /* Störungen des PHY-Ersatzes ab mess_ab (pe_welt.p_plan_weg …) */
    int      stoerung;                  /* jede der drei Störungen und ein Neuanfang nach einer Sendung mit Signal kommen vor */
    int      tief_ul, tief_dl;          /* erzwungene Stufe weit über der Strecke: Abbruch nach vier Sendungen mit Nachweis
                                         * (UL) bzw. nach der Frist (DL), alle vier RV-Indizes (UL) */
    int      dringend;                  /* der Vorrang "Dringendes" des Planers muss vorkommen; kein Nutzer fällt heraus */
    /* ab C3.11 (alles 0 = Stand C2): */
    int      ra_neu, kode_t3;           /* neue Anmeldung (Systemblock, Anfrage), Kode T3 – an BS, UE und im PHY-Ersatz */
    int      ohne_sb;                   /* ngm_ue_cfg.ohne_sb */
    int      ra_thr;                    /* C3.13: pe_welt.ra_thr (Akquisition des RA-Bursts: 0 Bestand, 1 SYNC_THR 16,0/12,8) */
    unsigned b_kode;                    /* ngm_bs_cfg.b_kode (Rückzugsfaktor B = 2^b_kode im Systemblock) */
    uint32_t anlauf;                    /* ngm_bs_cfg.anlauf_sf beim ersten Start (0 = keine Anlaufsperre, wie bisher) */
    double   sb_verlust;                /* Anteil der Systemblöcke, die ein UE zusätzlich verliert */
    uint32_t sb_weg_ab, sb_weg_bis;     /* Unterrahmen, in denen kein Systemblock ankommt */
    double   antwort_weg;               /* Anteil der Blöcke mit Anmeldeantworten, die verloren gehen */
    double   ra_falsch, ra_geist;       /* Fehlakquisition je leerem RA-Fenster ohne / mit bestandener CRC8 */
    uint32_t ra_sperre_bis;             /* so lange meldet der PHY-Ersatz ra_sperre (N3 a) */
    int      min_kollision, min_doppelt, min_geist, min_sb_falsch, min_gesperrt;   /* der Fall muss im Lauf vorkommen */
    int      frist_null;                /* kein Nutzer darf an der Frist N10 scheitern, keine Anmeldung zu viel */
    int      min_erst;                  /* C3.13: so viele dringende erste Abfragen (ngm_bs_stat.abfragen_erst) mindestens */
    int      min_nicht_gefangen;        /* C3.13: so viele RA-Bursts, die die Sync nicht fängt (pe_welt.ra_nicht_gefangen) */
    int      max_frist;                 /* C3.13: > 0: höchstens so viele Nutzer an der Frist N10 entfernt und höchstens so
                                         * viele Anmeldungen mehr als UE (statt frist_null, wo einzelne Fälle zum Szenario
                                         * gehören) */
    double   schwund_sf, schwund_hub;   /* Profil 3: Periode in Unterrahmen, Hub (1 = Strecke steuer.SCHWUND) */
    unsigned wdh_gemischt, abfrage_frei, ul_leer_max;   /* ngm_bs_cfg (Luftprobe 3, Befunde 3, 4, 6) */
    unsigned kg_glatt, schleife_teiler, erstfehler_ziel;   /* ngm_bs_cfg (Versuchsfelder der Luftprobe 3) */
    int      ein_sym;                   /* sr_mess: ein Rahmen, der bis zu diesem Symbol eintrifft, wird noch in seinem
                                         * Unterrahmen eingespeist (0 = 46 wie bisher: rechtzeitig für T1; 5 = rechtzeitig
                                         * für den Steuerbereich, an dem das UE seine UL-Blöcke baut) */
    int      frei_mess;                 /* freie Abfrage: Laufzeit eines UL-Rahmens aus der Ruhe 15 … 24 ms */
    int      frei_grenze;               /* freie Abfrage: keine, solange mehr Nutzer angemeldet sind als abfrage_frei */
    uint32_t wort_weg_p, wort_weg_d;    /* Totfenster der Steuerworte (pe_welt) */
    int      leer, leer_grenze;         /* Befund 6: kein Abbruch durch Schlitze ohne Signal / Abbruch an der eigenen Grenze */
    int      gemischt;                  /* Befund 3: gemischte Worte über Stufe NGM_GEMISCHT_MAX_STUFE müssen vorkommen */
    /* ab C3-Nachtrag (C3.14n; alles 0 = wie bisher): */
    unsigned tontafel;                  /* ngm_bs_cfg.tontafel (0 Tafel 3, 4 Tafel 4; C3-Naht A2); ≠ 0: Prüfpunkt Tontafel */
    int      min_mit_ton;               /* Tontafel: so viele Nutzer mit SR-Ton am Laufende mindestens */
    /* C4.12 (Teil 18; alles 0 = Stand C3): */
    int      fein;                      /* ngm_bs_cfg.fein und ngm_ue_cfg.fein, pe_welt.fein */
    int      ul_snr_soll;               /* ngm_bs_cfg.ul_snr_soll in dB (0 = keine Leistungsregelung) */
    uint32_t sprung_sfz;                /* Sprung der Epoche aller UE ab diesem Unterrahmen (0 = keiner) … */
    int      sprung8;                   /* … um so viele Achtel */
    double   laufzeit_bis;              /* > 0: Laufzeit der UE linear von laufzeit (UE 0) bis laufzeit_bis (letztes UE) */
    int      c4;                        /* Prüfpunkt: 1 Zeitlage im Betrieb, 2 Zeitlage nach der Anmeldung, 3 UL-SNR;
                                         * C4b: 4 Sondierung, 5 Format G */
    /* C4b (Teil 18; alles 0 = Stand C4a): */
    unsigned sond_periode;              /* ngm_bs_cfg.sond_periode */
    int      gruppen;                   /* ngm_bs_cfg.gruppen */
    int      gw_fremd;                  /* pe_welt.gw_fremd: Worte fremder Gruppen als Treffer der Art 3 liefern */
    /* C4c (Teil 18c; alles 0 = Stand C4b): */
    double   raster;                    /* pe_ue.raster: Rastermodell, Drift des Bruchteils je Unterrahmen (0 = aus) */
    int      ta_dl;                     /* ngm_ue_cfg.ta_dl */
    unsigned ausflug;                   /* C4e (Teil 18d): pe_ue.ausflug */
    int      raster_rausch, raster_pl;  /* C4f (Teil 18e): pe_ue.raster_rausch, pe_ue.raster_pl */
    double   abl_hz;                    /* C4g (Teil 18f): pe_ue.abl_hz (UE i bekommt abwechselnd +/− diesen Wert) */
    int      abl_rausch;                /* pe_ue.abl_rausch */
    /* C4m (Teil 18g; alles 0 = Stand C4l): */
    int      ra_leise;                  /* ngm_ue_cfg.ra_leise und pe_welt.ra_leise */
    double   ra_ueber;                  /* pe_welt.ra_ueber_db */
} szenario;

/* Grenzen der Schlitze je Unterrahmen (Rechnung, keine Messung): ein UE, eine Richtung voll – DL: 31 Schlitze je Rahmen
 * (D3 fehlt in Unterrahmen 0) = 3,875; die Abfrage jeden 2. Unterrahmen (ngm_plan.c) kostet je einen DL-Schlitz
 * (U0 ↔ D2) → 3,375; Grenze 3,2. UL: 30 je Rahmen (U1, U3 fehlen in Unterrahmen 0) = 3,75; Grenze 3,5.
 * Beide Richtungen, ein UE (Regel c: D0, D1, U0, U1; in Unterrahmen 0 ohne U1) → DL 2,0, UL 1,875; Grenzen 1,8/1,7.
 * Zwei UE beide voll: drei Worte; mindestens DL 2,0 + UL 1,875 an zwei UE möglich → Grenzen 2,5/2,0 (Summe). */
static const szenario SZ[] = {
    { .name = "einzel_dl", .n_ue = 1, .dauer = 600, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 30, .snr_hi = 30,
      .laufzeit = 14.4, .min_dl = 3.2, .nur_k0 = 1, .mess_ab = 100 },
    { .name = "einzel_ul", .n_ue = 1, .dauer = 600, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 30, .snr_hi = 30,
      .laufzeit = 14.4, .min_ul = 3.5, .min_ku = 1, .mess_ab = 100 },
    { .name = "einzel_beide", .n_ue = 1, .dauer = 600, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 30, .snr_hi = 30, .laufzeit = 14.4, .min_dl = 1.8, .min_ul = 1.7, .nur_k0 = 1, .mess_ab = 100 },
    { .name = "zwei_beide", .n_ue = 2, .dauer = 800, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 18, .snr_hi = 22, .laufzeit = 14.4, .min_dl = 2.5, .min_ul = 2.0, .jeder_rahmen = 1, .mess_ab = 100 },
    { .name = "vierzehn", .n_ue = 14, .dauer = 1200, .dl_last = 150, .ul_last = 80, .rmin = 60, .rmax = 1514,
      .snr_lo = 5, .snr_hi = 30, .laufzeit = 14.4, .rund_periode = 40, .jeder_rahmen = 1, .mess_ab = 300 },
    { .name = "sechsunddreissig", .n_ue = 36, .dauer = 2400, .dl_last = 40, .ul_last = 20, .rmin = 60, .rmax = 600,
      .snr_lo = 8, .snr_hi = 25, .start_streu = 300, .laufzeit = 14.4, .rund_periode = 100, .jeder_rahmen = 1,
      .mess_ab = 600 },
    { .name = "voll36", .n_ue = 36, .dauer = 1600, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 3,
      .snr_hi = 30, .start_streu = 300, .laufzeit = 14.4, .rund_periode = 50, .jeder_rahmen = 1, .mess_ab = 1200 },
    { .name = "rampe", .n_ue = 1, .dauer = 3000, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514, .profil = 1,
      .n_punkte = 3, .p_sfz = { 0, 1500, 3000 }, .p_db = { 3, 30, 0 }, .laufzeit = 14.4, .alle_stufen = 1,
      .ziel_fehler = 1, .mess_ab = 100 },
    { .name = "schwelle", .n_ue = 2, .dauer = 1500, .dl_last = 30, .ul_last = 20, .rmin = 60, .rmax = 400,
      .snr_lo = 0, .snr_hi = -0.5, .profil = 1, .n_punkte = 3, .p_sfz = { 0, 200, 400 }, .p_db = { 6, 6, 0 },
      .laufzeit = 14.4, .jeder_rahmen = 1, .wort_ziel = 1, .mess_ab = 400 },
    { .name = "strecke90", .n_ue = 1, .dauer = 1200, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 25, .snr_hi = 25, .profil = 2, .huelle_hz = 90, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 100 },
    { .name = "anab", .n_ue = 6, .dauer = 1600, .dl_last = 100, .ul_last = 50, .rmin = 60, .rmax = 1514, .snr_lo = 15,
      .snr_hi = 25, .laufzeit = 14.4, .ereignis = 1, .mess_ab = 100 },
    { .name = "neustart", .n_ue = 3, .dauer = 1500, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514,
      .snr_lo = 15, .snr_hi = 25, .laufzeit = 14.4, .ereignis = 2, .jeder_rahmen = 1, .mess_ab = 100 },
    { .name = "bs_neustart", .n_ue = 4, .dauer = 1500, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514,
      .snr_lo = 12, .snr_hi = 25, .laufzeit = 14.4, .ereignis = 3, .jeder_rahmen = 1, .mess_ab = 100 },
    { .name = "zeitlage", .n_ue = 2, .dauer = 1200, .dl_last = 60, .ul_last = 40, .rmin = 60, .rmax = 800, .snr_lo = 20,
      .snr_hi = 22, .laufzeit = 14.4, .drift = 0.0025, .jeder_rahmen = 1, .min_ta = 3, .mess_ab = 100 },
};

typedef struct {
    const szenario *sz;
    pe_welt        *w;
    te_welt        *te;
    hd_stat         hd;
    int             start[PE_UE_MAX];
    uint32_t        gruss[PE_UE_MAX];
    uint16_t        gruss_ek[PE_UE_MAX];
    uint8_t         buf[NGM_RAHMEN_MAX];
    unsigned        worte_max;
    int             nutzer_990;
    uint32_t        wieder, bs_wieder;
    uint64_t        bytes_dl0, bytes_ul0, bytes_dl1, bytes_ul1, slot_dl0, slot_ul0, slot_dl1, slot_ul1;
    uint64_t        ku_ab, ku_bis;      /* KU-Unterrahmen bis zum Beginn bzw. Ende des Messfensters */
    uint64_t        ek_doppelt;         /* Unterrahmen, in denen zwei angemeldete UE dieselbe EK halten */
    int             erst_an[PE_UE_MAX]; /* Unterrahmen der ersten Anmeldung je UE (0 = noch nie) */
    int             aus_idx;            /* bs_neustart: das UE, das während des Neustarts aus ist */
    /* ab C2: */
    uint64_t        kt_ab, kt_bis;      /* KT-Unterrahmen bis zum Beginn bzw. Ende des Messfensters */
    uint32_t        sr_naechst[PE_UE_MAX];   /* Szenario mit sr_mess: nächster Rahmen je UE */
    uint64_t        sr_t[PE_UE_MAX];    /* Ankunftszeit eines Rahmens, der erst im nächsten Unterrahmen vorliegt */
    uint8_t         sr_spaet[PE_UE_MAX];
    /* ab C3.11: */
    uint64_t        frist_verletzung;   /* Nutzer-Unterrahmen: Antwort länger als NGM_ANMELD_FRIST_SF + 2 her, nie gehört (N10) */
    uint64_t        frei_vor, frei_zuviel;   /* freie Abfragen bis zum vorigen Unterrahmen; davon bei zu vielen Nutzern */
    unsigned        nutzer_vor;
} lauf;

typedef struct {                        /* Ergebnis eines Laufs für Teil 6/7 */
    double   dl_bps, ul_bps, dl_slots, ul_slots;
    uint64_t sf_k0, sf_ku, worte_ok, worte_verf, ul_ohne_signal;
    double   plan_mittel_us, plan_max_us;
    uint64_t plan_n;
    /* ab C2: */
    uint64_t sf_kt, dl_erst_n, dl_erst_f, ul_erst_n, ul_erst_f, dl_wdh, ul_wdh, dl_abgebrochen, ul_abgebrochen;
    uint64_t falschq, doppel, verpasst, toene, sr_erkannt, wechsel, rahmen_verloren, rahmen_gesendet;
    double   verz_ms;
} kennung_lauf;

/* C2: Szenarien mit Wiederholung und Tönen. Alle Grenzen sind SCHÄTZUNGEN (nicht gelaufen), Rechenweg:
 *   Schlitze je Unterrahmen DL in Klasse KT, ein UE voll: höchstens 4 · 8/9 (8 Prozesse, Umlauf 2 – 3 Unterrahmen,
 *     PE:135) · 31/32 = 3,44; davon rund 10 % Erstfehler, jede Abfrage (alle 16 Unterrahmen) nimmt dem KT-Nutzer das
 *     eine Wort eines Unterrahmens, und ein Wort nur aus Wiederholungen lässt die übrigen Schlitze leer → Grenze 2,0.
 *   UL voll, ein UE: 8 Pufferplätze tragen 4 Schlitze je Unterrahmen bei Umlauf 2 → 3,75 · 0,9 = 3,4; Grenze 2,5.
 *   beide Richtungen mit T1 (Art F fest): D0, D1 und U0, U1 wie in C1 (2,0 / 1,875) · 0,9; Grenzen 1,4 / 1,3.
 *   Art B fest, DL voll: D0 … D2 in jedem Unterrahmen (D3 bekommt Art B nicht) = 3 · 0,9 = 2,7; Grenze 1,8.
 *   Klasse KT bei Volllast DL: jeder Unterrahmen nach einem DL-Wort, außer nach Abfragen und während des Wechsels der
 *     Quittungsart am Anfang → Grenze 60 % der Unterrahmen im Messfenster.
 *   Laufzeit mit SR (PE:191): Ankunft bis Symbol 45 → T1 desselben Unterrahmens → U0 des nächsten endet bei Symbol
 *     64 + 48: 112 − s Symbole; danach 176 − s; Mittel über s = 0 … 63: 98,5 Symbole = 26,2 ms. Grenzen 20 … 30 ms.
 *   Rahmenverlust: nur durch Abbruch (H5) und falsche Quittung (10⁻³ je Ton · 10 % Fehlblöcke) → Grenze 1 … 5 %.
 * C2 Teil 2 (Abgleich mit den Messungen C2.1/C2.2; weiterhin nichts gelaufen):
 *   Über Stufe 2 gibt es kein gemischtes Wort mehr (H4): ein Unterrahmen mit fälliger Wiederholung trägt für diesen Nutzer
 *     nur die Wiederholungen. Schätzung für c2_dl_kt (Stufe um 10, ein Wort je Unterrahmen in KT): in rund 30 % der
 *     Unterrahmen nach einem vollen Wort ist eine Wiederholung fällig (1 − 0,9^3,4) → Anteil voller Worte f = 1/(1 + 0,3)
 *     = 0,77 → 0,77 · 3,4 · 0,9 + 0,23 · 1,1 ≈ 2,6 gute Schlitze je Unterrahmen; die Grenze 2,0 bleibt.
 *     c2_ul ebenso (3,75 Schlitze je Wort): 1 − 0,9^3,75 = 33 % → f = 0,75 → 0,75 · 3,75 · 0,9 + 0,25 · 1,1 ≈ 2,8; liegen
 *     zwei fällige Prozesse nicht nebeneinander, wartet der zweite einen weiteren Unterrahmen (rund 2,5 % der
 *     Unterrahmen) → rund 2,7. Die Grenze von C2.7 (2,5 gegen damals geschätzte 3,4) ist deshalb auf 2,2 gesenkt.
 *   Pegelprobe (H17): ein Fehlalarm trägt im Modell das Pegelbyte 20·lg(8 − ln u) ≥ 18 (phy_ersatz.c). Die BS verlangt
 *     2·(SNR_UL + 10·lg(44/n_max) − 12). c2_falsch braucht falsche Quittungen und läuft deshalb mit UL 6 dB unter DL
 *     (SNR_UL 6 / 10 dB: Grenze höchstens 2·(10 + 13,4 − 12) = 22,8 bei n_max = 2, mit n_max = 5 nur 14,9 – ein Teil
 *     der Fehlalarme besteht; an UE 0 mit 6 dB alle). c2_pegel ist derselbe Lauf mit SNR_UL 20 / 24 dB: Grenze
 *     mindestens 2·(20 + 9,4 − 12) = 34,9, das erreicht ein Fehlalarm mit e^−47 – praktisch nie; erwartet sind 0 falsche
 *     Quittungen (Grenze 2: vor dem ersten richtigen UL-Paket eines Nutzers gibt es noch keine Probe) und rund 25
 *     verworfene Töne (0,05 · rund 500 falsche Blöcke), Grenze 5. */
/* C2.13 (erster Lauf, 2026-11-28; Werte aus ng/tb/mac_sim/ergebnis.txt): die geschätzten Grenzen hielten alle. Nach der
 * Messung gesetzt (rund 10 % unter dem Messwert), je mit dem Grund, warum der Messwert stimmt:
 *   c2_dl_kt    3,00 Schlitze je Unterrahmen (Grenze 2,7): ein Wort je Unterrahmen (Klasse KT). 8 Prozesse, die Quittung
 *               von D0 – D2 kommt zum Tick K + 2, die von D3 zum Tick K + 3 → Worte mit 4, 4, 3 Schlitzen = 3,67; davon
 *               8,5 % der Unterrahmen für Worte nur aus Wiederholungen (119 Worte ganz ohne Ton, über Stufe 2 kein
 *               gemischtes Wort) und 7 % für UL-Worte (114 Abfragen in 1550 Unterrahmen) → 3,67 · 0,915 · 0,93 · 31/32 ≈ 3,0.
 *               Klasse KT in 96,5 % der Unterrahmen (Grenze 85 %).
 *   c2_ul       3,38 (Grenze 3,0): 30 UL-Schlitze je Rahmen = 3,75; 10 % Erstfehler, jede Wiederholung kostet einen
 *               Schlitz → 3,75 / 1,1 = 3,41.
 *   c2_beide_t1 DL 1,85 / UL 1,75 (Grenzen 1,65 / 1,55): D0, D1 und U0, U1 wie in C1 (2,0 / 1,875), je durch 1,1 für die
 *               Wiederholungen = 1,82 / 1,70.
 *   c2_art_b    2,59 (Grenze 2,3): D0 – D2 in jedem Unterrahmen (kein D3 für Art B) = 3 · 31/32 … abzüglich der
 *               gebündelten Wiederholungen (ein falscher Block wiederholt die ganze Gruppe: 303 Wiederholungen auf 3098
 *               Blöcke) und der UL-Worte → 2,6. Klasse KT 92,5 % (Grenze 80 %).
 *   c2_36       DL 3,5 … 3,6 / UL 2,2 … 2,3 (Grenzen 3,0 / 1,8; das C1-Szenario sechsunddreissig hat 4,08 / 2,82). Vor der
 *               Korrektur des Planers (Kopf ngm_plan.c, C2.13) waren es 1,94 / 2,40.
 *   Rahmenverlust: mit Wiederholung in allen Läufen ohne erzwungene Fehler 0 oder 1 Rahmen (c2_voll36: 1 von 5290);
 *               Grenzen 0,5 % statt 1 … 5 % (es bleiben falsche Quittungen, rund 10⁻⁴ je Block, und Abbrüche).
 *   c2_sr       27,5 ms im Mittel (Modell 26,2 ms; Grenze 20 … 30 ms bleibt).
 * Neu in C2.13: c2_klein, c2_voll36, c2_tief14, c2_stoerung, c2_tief_ul, c2_tief_dl (Begründung je am Eintrag). */
static const szenario SZ2[] = {
    { .name = "c2_dl_kt", .n_ue = 1, .dauer = 1500, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 18, .snr_hi = 18,
      .laufzeit = 14.4, .min_dl = 2.7, .mess_ab = 200, .harq = 1, .ton = 1, .erst_dl = 1, .min_kt = 0.85, .min_wdh = 1,
      .min_wechsel = 1, .max_verlust = 0.005 },
    { .name = "c2_ul", .n_ue = 1, .dauer = 1500, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 18, .snr_hi = 18,
      .laufzeit = 14.4, .min_ul = 3.0, .mess_ab = 200, .harq = 1, .ton = 1, .erst_ul = 1, .min_wdh = 1,
      .max_verlust = 0.005 },
    { .name = "c2_beide_t1", .n_ue = 1, .dauer = 1200, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 22, .snr_hi = 22, .laufzeit = 14.4, .min_dl = 1.65, .min_ul = 1.55, .mess_ab = 200, .harq = 1,
      .ton = 1, .qart_fest = NGM_QART_F + 1u, .erst_ul = 1, .kein_kt = 1, .max_verlust = 0.005 },
    { .name = "c2_zwei", .n_ue = 2, .dauer = 1200, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 14,
      .snr_hi = 22, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 200, .harq = 1, .ton = 1, .max_verlust = 0.005 },
    { .name = "c2_vierzehn", .n_ue = 14, .dauer = 1500, .dl_last = 150, .ul_last = 80, .rmin = 60, .rmax = 1514,
      .snr_lo = 5, .snr_hi = 30, .laufzeit = 14.4, .rund_periode = 40, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1,
      .ton = 1, .max_verlust = 0.005 },
    { .name = "c2_36", .n_ue = 36, .dauer = 2400, .dl_last = 40, .ul_last = 20, .rmin = 60, .rmax = 600, .snr_lo = 8,
      .snr_hi = 25, .start_streu = 300, .laufzeit = 14.4, .rund_periode = 100, .jeder_rahmen = 1, .mess_ab = 600,
      .harq = 1, .ton = 1, .max_verlust = 0.005, .min_dl = 3.0, .min_ul = 1.8 },
    { .name = "c2_strecke90", .n_ue = 1, .dauer = 1500, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 25, .snr_hi = 25, .profil = 2, .huelle_hz = 90, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 200,
      .harq = 1, .ton = 1, .min_wdh = 1, .max_verlust = 0.01 },
    { .name = "c2_schwelle", .n_ue = 2, .dauer = 1500, .dl_last = 30, .ul_last = 20, .rmin = 60, .rmax = 400,
      .snr_lo = 0, .snr_hi = -0.5, .profil = 1, .n_punkte = 3, .p_sfz = { 0, 200, 400 }, .p_db = { 6, 6, 0 },
      .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 400, .harq = 1, .ton = 1 },
    { .name = "c2_sr", .n_ue = 1, .dauer = 3000, .rmin = 100, .rmax = 300, .snr_lo = 30, .snr_hi = 30, .laufzeit = 14.4,
      .mess_ab = 200, .harq = 1, .ton = 1, .sr_mess = 1, .sr_abstand = 40, .min_sr = 30, .max_verlust = 0.01 },
    { .name = "c2_verpasst", .n_ue = 1, .dauer = 1500, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 20, .laufzeit = 14.4, .mess_ab = 200, .harq = 1, .ton = 1, .qart_fest = NGM_QART_E + 1u,
      .ul_versatz = -19.0, .min_doppel = 1 },
    { .name = "c2_falsch", .n_ue = 2, .dauer = 1500, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 12, .snr_hi = 16,
      .laufzeit = 14.4, .mess_ab = 200, .harq = 1, .ton = 1, .qart_fest = NGM_QART_E + 1u, .ul_versatz = -6.0,
      .ton_fa = 0.05, .min_falschq = 1 },
    { .name = "c2_pegel", .n_ue = 2, .dauer = 1500, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 20, .snr_hi = 24,
      .laufzeit = 14.4, .mess_ab = 200, .harq = 1, .ton = 1, .qart_fest = NGM_QART_E + 1u, .ton_fa = 0.05,
      .pegel = 1 },
    { .name = "c2_art_b", .n_ue = 1, .dauer = 1200, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 20, .snr_hi = 20,
      .laufzeit = 14.4, .min_dl = 2.3, .mess_ab = 200, .harq = 1, .ton = 1, .qart_fest = NGM_QART_B + 1u, .min_kt = 0.8,
      .max_verlust = 0.005 },
    { .name = "c2_spaet", .n_ue = 1, .dauer = 1200, .dl_last = -1, .ul_last = 50, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 20, .laufzeit = 14.4, .mess_ab = 200, .harq = 1, .ton = 1, .qart_fest = NGM_QART_F + 1u,
      .ton_spaet = 0.3, .kein_kt = 1, .min_spaet = 1, .max_verlust = 0.005 },
    { .name = "c2_zwang", .n_ue = 1, .dauer = 1200, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 12, .snr_hi = 12,
      .laufzeit = 14.4, .stufe_fest = 10, .mess_ab = 200, .harq = 1, .ton = 1, .zwang = 1, .min_wdh = 1,
      .max_verlust = 0.01 },
    { .name = "c2_anab", .n_ue = 6, .dauer = 1600, .dl_last = 100, .ul_last = 50, .rmin = 60, .rmax = 1514, .snr_lo = 15,
      .snr_hi = 25, .laufzeit = 14.4, .ereignis = 1, .mess_ab = 100, .harq = 1, .ton = 1 },
    { .name = "c2_neustart", .n_ue = 3, .dauer = 1500, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514,
      .snr_lo = 15, .snr_hi = 25, .laufzeit = 14.4, .ereignis = 2, .jeder_rahmen = 1, .mess_ab = 100, .harq = 1,
      .ton = 1 },
    { .name = "c2_bs_neustart", .n_ue = 4, .dauer = 1500, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514,
      .snr_lo = 12, .snr_hi = 25, .laufzeit = 14.4, .ereignis = 3, .jeder_rahmen = 1, .mess_ab = 100, .harq = 1,
      .ton = 1 },
    { .name = "c2_nur_harq", .n_ue = 2, .dauer = 1200, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 14, .snr_hi = 22, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 200, .harq = 1, .kein_kt = 1,
      .erst_ul = 1 },
    { .name = "c2_nur_ton", .n_ue = 2, .dauer = 1500, .dl_last = 60, .ul_last = 60, .rmin = 60, .rmax = 800,
      .snr_lo = 18, .snr_hi = 24, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 200, .ton = 1, .kein_kt = 1,
      .min_sr = 5 },
    /* C2.13: SNR-Rampe 3 → 30 → 0 dB mit Wiederholung in beiden Richtungen, UL 4 dB unter DL: alle Stufen, und die
     * Quittungsart wechselt mit der Strecke (F → B → E und zurück, H10) */
    { .name = "c2_rampe", .n_ue = 1, .dauer = 3000, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514, .profil = 1,
      .n_punkte = 3, .p_sfz = { 0, 1500, 3000 }, .p_db = { 3, 30, 0 }, .laufzeit = 14.4, .alle_stufen = 1, .mess_ab = 100,
      .harq = 1, .ton = 1, .ul_versatz = -4.0, .min_wechsel = 4, .max_verlust = 0.01 },
    /* C2.13: kleine Rahmen bei hoher Stufe – je Block bis zu sieben Segmente, die Ablage der Umordnung (H11) füllt sich
     * während einer einzigen Wiederholung */
    { .name = "c2_klein", .n_ue = 1, .dauer = 1200, .dl_last = -1, .rmin = 60, .rmax = 60, .snr_lo = 25,
      .snr_hi = 25, .profil = 2, .huelle_hz = 90, .laufzeit = 14.4, .mess_ab = 200, .harq = 1, .ton = 1, .min_wdh = 1,
      .max_verlust = 0.01 },
    /* C2.13: 36 UE in beiden Richtungen voll, 3 … 30 dB (wie voll36 in C1): in fast jedem Unterrahmen ist eine
     * Wiederholung fällig – neue Nutzer ohne Kanalgüte (AL3) kommen nur über die dringende Abfrage an ihr erstes Wort */
    { .name = "c2_voll36", .n_ue = 36, .dauer = 1600, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 3, .snr_hi = 30, .start_streu = 300, .laufzeit = 14.4, .rund_periode = 50, .jeder_rahmen = 1,
      .mess_ab = 1200, .harq = 1, .ton = 1, .max_verlust = 0.005 },
    /* C2.13: 14 UE, UL voll mit erzwungener Stufe 14 bei 8 dB (wie c2_tief_ul): jeder UL-Block braucht vier Sendungen,
     * in jedem Unterrahmen sind Wiederholungen fällig und gehen vor (H15). Anmeldeantwort und erste Abfrage eines neuen
     * Nutzers (AL3: alle drei SE) kommen dann nur über den Vorrang "Dringendes" (Kopf ngm_plan.c) durch. */
    { .name = "c2_tief14", .n_ue = 14, .dauer = 1500, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 8,
      .snr_hi = 8, .start_streu = 300, .laufzeit = 14.4, .mess_ab = 600, .harq = 1, .ton = 1,
      .qart_fest = NGM_QART_E + 1u, .stufe_fest_ul = 15, .dringend = 1 },
    /* C2.13: Störungen der Andockschicht und des PL (Kopf von phy_ersatz.c) – Pläne und UE-Sendungen ohne COMMIT,
     * verlorene UL-Schlitze. Mit Wiederholung darf dabei kein Rahmen verloren gehen (Grenze 0,2 % für falsche Quittungen). */
    { .name = "c2_stoerung", .n_ue = 2, .dauer = 1500, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 16, .snr_hi = 20, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 200, .harq = 1, .ton = 1,
      .plan_weg = 0.02, .sendung_weg = 0.03, .ul_verloren = 0.02, .stoerung = 1, .max_verlust = 0.002 },
    /* C2.13: Stufe 14 erzwungen bei 8 dB. UL (Kurven C2.1, Klasse 0: S10 nach vier Sendungen 7,96 dB, S1 8,31 dB): jeder
     * Block braucht vier Sendungen, Rest nach der vierten 10^(−1 − 0,04/0,35) = 7,7 % → Abbruch H5 nach vier Sendungen mit
     * Nachweis. DL (kein Ton, also nie ein Nachweis: nur rv 0, Klasse 1, S10 nach vier 17,58 dB): kein Block kommt je
     * an → Abbruch H5 nach der Frist von 12 Unterrahmen; nach 16 Gruppen ohne Ton sendet die BS nur noch das Element
     * Konfiguration (Auffrischen, Kopf ngm_bs.c), Daten fließen erst wieder, wenn die erzwungene Stufe bei Unterrahmen
     * "dauer" endet – der Auslauf zeigt, dass sich der DL erholt und die Schlange leert. */
    { .name = "c2_tief_ul", .n_ue = 1, .dauer = 1200, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 8, .snr_hi = 8,
      .laufzeit = 14.4, .mess_ab = 200, .harq = 1, .ton = 1, .qart_fest = NGM_QART_E + 1u, .stufe_fest_ul = 15,
      .tief_ul = 1 },
    { .name = "c2_tief_dl", .n_ue = 1, .dauer = 800, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 8, .snr_hi = 8,
      .laufzeit = 14.4, .mess_ab = 200, .harq = 1, .ton = 1, .qart_fest = NGM_QART_E + 1u, .stufe_fest_dl = 15,
      .tief_dl = 1 },
};

/* C3.11: Szenarien mit neuer Anmeldung (ra_neu: Systemblock, RA-Anfrage, Zeitvorhalt in Achteln) und Kode T3, danach die
 * Szenarien zu den Befunden der Luftprobe 3 (alte Anmeldung und Kode T2, damit sie nur den einen Schalter prüfen). Alle
 * mit Wiederholung und Tönen. NICHTS davon ist gelaufen (Schreibspur) – Grenzen und Mindestzahlen sind SCHÄTZUNGEN:
 *   Anmeldung: der erste Systemblock steht im Plan K = 8, der erste Burst kommt bei K = 9. Starten mehrere UE zugleich,
 *     überlagern sich ihre Bursts; der PHY-Ersatz lässt die Anfrage des stärksten mit dem Störabstand S / (N + Summe der
 *     anderen) dekodieren (c3_zwei: 22 gegen 18 dB → +3,9 dB, trägt; c3_vierzehn: 30 dB gegen 13 schwächere im Abstand
 *     von 1,9 dB → −2,5 dB, trägt meist) – so meldet sich je Fenster meist einer an, die anderen weichen mit B = 2 zurück
 *     (W = 2, 4, 8, 16, 32 Rahmen). 14 UE brauchen damit rund 14 … 40 Rahmen = 110 … 320 Unterrahmen, 36 UE mit über
 *     300 Unterrahmen gestreutem Start rund 400 … 700; die Läufe sind mit 1500 … 2400 Unterrahmen reichlich lang.
 *   frist_null (kein Nutzer scheitert an der Frist N10, keine Anmeldung zu viel) gilt in den Läufen ohne verlorene
 *     Antworten und ohne Fehlakquisition: die Antwort kommt im Plan nach der Anfrage (Stufe 0, AL3), die erste Abfrage
 *     spätestens 4 Unterrahmen danach (Kopf ngm_plan.c) – das erste richtige UL-Paket also nach rund 5 … 8 Unterrahmen.
 *   c3_antwort (die Hälfte der Antwortblöcke verloren): das UE wiederholt den Burst nach 2 + r Rahmen (r < 4 beim
 *     zweiten); trifft er binnen 33 Unterrahmen ein (r ≤ 2: drei von vier Fällen), greift N9; min_doppelt = 1.
 *     C3.13: 14 UE mit über 300 Unterrahmen gestreutem Start statt 8 UE zugleich. Mit 8 UE zugleich hatte ein UE beim
 *     Verlust seiner Antwort meist schon mehrere Kollisionen hinter sich (W = 2·2^v Rahmen), der nächste Burst kam nach
 *     der Frist N10, und N9 griff in 10 von 100 Saaten gar nicht (MAC_SIM_SAAT 0 … 99; im Lauf von C3.11 2-mal bei 5
 *     verlorenen Antworten). So gemessen: in 100 von 100 Saaten mindestens 2 wiederholte Kennungen (2 … 15).
 *   c3_sperre: ra_sperre der Andockschicht bis 120, Anlaufsperre der BS 240 Unterrahmen → Systemblöcke bis K = 240 mit
 *     ra_offen = 0, der erste Burst bei K = 249.
 *   c3_sb_verlust: 70 % der Systemblöcke verloren – je UE in 1500 Unterrahmen rund 130 falsche Pakete (min 20).
 *   c3_geist: je leerem RA-Fenster 15 % Fehlakquisitionen mit bestandener CRC8 (rund 235 leere Fenster → 35), davon mit
 *     Zeitvorhalt im Bereich 0 … 280 Achtel rund 43 % (rach_timing 0 … 34 von −16 … +64) → rund 15 Nutzer, die es nicht
 *     gibt; jeder muss nach 34 Unterrahmen entfernt sein (min_geist 3).
 *   c3_bs_neustart: wie bs_neustart; dazu kommt von K = 380 bis 700 kein Systemblock an. Die UE verlieren ihre Anmeldung
 *     um K = 600 und dürfen mit dem letzten Systemblock (K = 376, über 16 Rahmen alt) keinen Burst senden – der erste
 *     kommt bei K = 705, alle vier zugleich.
 *   c3_abfrage (Befund 4): ein UE, einzelne UL-Rahmen aus der Ruhe wie c2_sr, freie Abfrage bis 2 Nutzer. Ein Rahmen, der
 *     bis Symbol 4 eintrifft, geht mit dem Steuerbereich desselben Unterrahmens in U0 (Ende Symbol 48), sonst im nächsten:
 *     Mittel über s = 0 … 63 von 48 − s bzw. 112 − s = 75,5 Symbole = 20,1 ms (c2_sr über den Ton: 27,5 ms gemessen).
 *     Grenze 15 … 24 ms. c3_abfrage14: mit 14 Nutzern keine freie Abfrage mehr.
 *   c3_ul_leer (Befund 6): Totfenster der Steuerworte, 20 von je 64 Unterrahmen. Die bis zu 8 offenen UL-Blöcke bekommen
 *     darin alle zwei Unterrahmen ein Wort, das das UE nicht hört: 10 Sendungen ohne Signal je Block. Wie C2 bräche die
 *     Frist H5 sie nach der siebten ab (rund 8 Blöcke je Fenster, 31 Fenster); mit ul_leer_max = 16 keinen (Grenze 2),
 *     mit ul_leer_max = 4 (c3_ul_leer4) jeden an der eigenen Grenze (min 10). UL-Stufe fest 10 (bei 20 dB fehlerfrei):
 *     nach dem Abbruch eines nie gehörten Blocks trägt der nächste Block des Prozesses wieder das NDI, das das UE kennt
 *     – es sendet dann seinen alten Block noch einmal, bei anderer Stufe gar nicht (Zähler ul_stufe_abweichung, der in
 *     Teil 11 0 sein muss); mit fester Stufe bleibt es beim harmlosen Doppel.
 *   c3_gemischt (Befund 3): wie c2_dl_kt mit gemischtem Wort bis Stufe 14 – DL nicht schlechter als dort (Grenze 2,7).
 *   c3_schwund: wie c2_strecke90, aber Profil 3 mit derselben Periode (0,654 Unterrahmen) und Hub 1.
 * C3-Nachtrag (C3.14n, 2026-11-29; C3-Naht "Entschieden am 2026-11-29 08:20"; GESCHRIEBEN, NICHT GELAUFEN):
 *   A1 – alle 15 Szenarien mit neuer Anmeldung fahren mit ra_thr = 1 (BS fest SYNC_THR 0x28F64000 = 16,0/12,8, Zeile 1 der
 *     Tafel RA_VERPASST in phy_ersatz.c). Die beiden Zeilen der Tafel sind ab +4 dB gleich (0,002, ab +6 dB 0); weil der
 *     PHY-Ersatz je Burst denselben Zufallszug mit der Fangrate vergleicht, ändert sich ein Lauf nur, wo der stärkste
 *     Burst eines Fensters unter +4 dB liegt: c3_schwach (alle 6 UE bei −0,5 … +2 dB) und c3_voll36 (UE 0 bei 3,0 dB, UE 1
 *     bei 3,77 dB: Fangrate 0,975/0,993 → 0,9965/0,998). Alle anderen bleiben Zeile für Zeile gleich (Rechnung aus der
 *     Tafel, nicht gelaufen). Erwartete Verschiebung in c3_schwach (Rechnung, linear in der Tafel wie pe_ra_verpasst_satz):
 *     nicht gefangen bei −0,5/0/0,5/1/1,5/2 dB mit dem Bestand 60,6/49,2/38,1/27,0/15,9/4,8 %, mit 16,0/12,8
 *     20,8/10,0/7,6/5,3/2,9/0,5 % – ohne jeden nicht gefangenen Burst (erster Burst je UE) bisher 7 %, jetzt rund 60 % der
 *     Saaten. Die Grenze min_nicht_gefangen = 1 ist deshalb voraussichtlich nicht mehr zu halten (C3.13 maß mit dem
 *     Bestand im Mittel 4,2 nicht gefangene Bursts; mit 16,0/12,8 erwartet rund 0,55 + Kollisionen) – stehen gelassen, damit
 *     der nächste Lauf es zeigt; Vorschlag dann: min_nicht_gefangen = 0 oder ein eigenes Szenario unter 0 dB. Die
 *     Anmeldezeiten in c3_schwach (bisher 119 / 243 Unterrahmen) werden kürzer.
 *   A2 – c3_tafel4: 24 UE wie c3_36 (Last, Streuung, Kanal 10 … 25 dB), aber Tontafel 4 (ngm_bs_cfg.tontafel = 4): am Ende
 *     haben genau min(24, 22) = 22 Nutzer einen SR-Ton, alle aus NGM_SR_FREI_K4, jeder einmal, darunter die Töne 28/29 auf
 *     k = ∓4 (der 21. und 22. Nutzer mit Ton). Gilt mit frist_null (jedes UE meldet sich genau einmal an): dann vergibt die
 *     BS 24-mal den ersten freien Ton und behält ihn. Mit der Tafel 3 (Mutant c3_tafel_wahl) bekämen nur 18 Nutzer einen
 *     Ton, davon 8 auf in Tafel 4 gesperrten Trägern (42, 43, 41, 38, 40, 37, 35, 36). */
static const szenario SZ3[] = {
    { .name = "c3_eins", .n_ue = 1, .dauer = 800, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 20, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 100, .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1,
      .b_kode = 1, .ra_thr = 1, .frist_null = 1 },
    { .name = "c3_zwei", .n_ue = 2, .dauer = 1000, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514, .snr_lo = 18,
      .snr_hi = 22, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1,
      .b_kode = 1, .ra_thr = 1, .min_kollision = 1, .frist_null = 1 },
    { .name = "c3_vierzehn", .n_ue = 14, .dauer = 1500, .dl_last = 150, .ul_last = 80, .rmin = 60, .rmax = 1514,
      .snr_lo = 5, .snr_hi = 30, .laufzeit = 14.4, .rund_periode = 40, .jeder_rahmen = 1, .mess_ab = 600, .harq = 1,
      .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .min_kollision = 3, .frist_null = 1 },
    { .name = "c3_36", .n_ue = 36, .dauer = 2400, .dl_last = 40, .ul_last = 20, .rmin = 60, .rmax = 600, .snr_lo = 8,
      .snr_hi = 25, .start_streu = 300, .laufzeit = 14.4, .rund_periode = 100, .jeder_rahmen = 1, .mess_ab = 1000,
      .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .min_kollision = 1, .frist_null = 1 },
    { .name = "c3_voll36", .n_ue = 36, .dauer = 2000, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 3, .snr_hi = 30, .start_streu = 300, .laufzeit = 14.4, .rund_periode = 50, .jeder_rahmen = 1,
      .mess_ab = 1500, .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1 },
    { .name = "c3_antwort", .n_ue = 14, .dauer = 2000, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514,
      .snr_lo = 15, .snr_hi = 25, .start_streu = 300, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 800, .harq = 1,
      .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .antwort_weg = 0.5, .min_doppelt = 1 },
    { .name = "c3_sperre", .n_ue = 3, .dauer = 1000, .dl_last = 60, .ul_last = 40, .rmin = 60, .rmax = 1514, .snr_lo = 15,
      .snr_hi = 25, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 500, .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1,
      .b_kode = 1, .ra_thr = 1, .anlauf = 240, .ra_sperre_bis = 120, .min_gesperrt = 1, .frist_null = 1 },
    { .name = "c3_sb_verlust", .n_ue = 4, .dauer = 1500, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514,
      .snr_lo = 15, .snr_hi = 25, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 600, .harq = 1, .ton = 1, .ra_neu = 1,
      .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .sb_verlust = 0.7, .min_sb_falsch = 20 },
    { .name = "c3_geist", .n_ue = 3, .dauer = 2000, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514, .snr_lo = 15,
      .snr_hi = 25, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 200, .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1,
      .b_kode = 1, .ra_thr = 1, .ra_falsch = 0.3, .ra_geist = 0.15, .min_geist = 3 },
    { .name = "c3_anab", .n_ue = 6, .dauer = 1600, .dl_last = 100, .ul_last = 50, .rmin = 60, .rmax = 1514, .snr_lo = 15,
      .snr_hi = 25, .laufzeit = 14.4, .ereignis = 1, .mess_ab = 100, .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1,
      .b_kode = 1, .ra_thr = 1 },
    { .name = "c3_neustart", .n_ue = 3, .dauer = 1500, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514,
      .snr_lo = 15, .snr_hi = 25, .laufzeit = 14.4, .ereignis = 2, .jeder_rahmen = 1, .mess_ab = 100, .harq = 1,
      .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1 },
    { .name = "c3_bs_neustart", .n_ue = 4, .dauer = 1700, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514,
      .snr_lo = 12, .snr_hi = 25, .laufzeit = 14.4, .ereignis = 3, .jeder_rahmen = 1, .mess_ab = 100, .harq = 1,
      .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .sb_weg_ab = 380, .sb_weg_bis = 700,
      .min_gesperrt = 1 },
    /* ---- Befunde der Luftprobe 3 (alte Anmeldung, Kode T2) */
    { .name = "c3_abfrage", .n_ue = 1, .dauer = 3000, .rmin = 100, .rmax = 300, .snr_lo = 30, .snr_hi = 30,
      .laufzeit = 14.4, .mess_ab = 200, .harq = 1, .ton = 1, .sr_mess = 1, .sr_abstand = 40, .max_verlust = 0.01,
      .abfrage_frei = 2, .ein_sym = 5, .frei_mess = 1 },
    { .name = "c3_abfrage14", .n_ue = 14, .dauer = 1500, .dl_last = 150, .ul_last = 80, .rmin = 60, .rmax = 1514,
      .snr_lo = 5, .snr_hi = 30, .laufzeit = 14.4, .rund_periode = 40, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1,
      .ton = 1, .abfrage_frei = 2, .frei_grenze = 1 },
    { .name = "c3_ul_leer", .n_ue = 1, .dauer = 2400, .ul_last = 120, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 20, .laufzeit = 14.4, .mess_ab = 400, .harq = 1, .ton = 1, .stufe_fest_ul = 11, .ul_leer_max = 16,
      .wort_weg_p = 64, .wort_weg_d = 20, .leer = 1 },
    { .name = "c3_ul_leer4", .n_ue = 1, .dauer = 2400, .ul_last = 120, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 20, .laufzeit = 14.4, .mess_ab = 400, .harq = 1, .ton = 1, .stufe_fest_ul = 11, .ul_leer_max = 4,
      .wort_weg_p = 64, .wort_weg_d = 20, .leer_grenze = 1 },
    { .name = "c3_gemischt", .n_ue = 1, .dauer = 1500, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 18,
      .snr_hi = 18, .laufzeit = 14.4, .min_dl = 2.7, .mess_ab = 200, .harq = 1, .ton = 1, .min_wdh = 1,
      .max_verlust = 0.01, .wdh_gemischt = 15, .gemischt = 1 },
    { .name = "c3_gemischt7", .n_ue = 1, .dauer = 1500, .dl_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 18,
      .snr_hi = 18, .laufzeit = 14.4, .mess_ab = 200, .harq = 1, .ton = 1, .min_wdh = 1, .max_verlust = 0.01,
      .wdh_gemischt = 8 },
    { .name = "c3_schwund", .n_ue = 1, .dauer = 1500, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 25, .snr_hi = 25, .profil = 3, .schwund_sf = 0.654, .schwund_hub = 1.0, .laufzeit = 14.4,
      .jeder_rahmen = 1, .mess_ab = 200, .harq = 1, .ton = 1, .min_wdh = 1, .max_verlust = 0.02 },
    /* C3.13 (am Ende der Tafel, damit die Saat der 19 Szenarien von C3.11 bleibt): c2_tief14 mit neuer Anmeldung und
     * Kode T3 – 14 UE, UL voll mit erzwungener Stufe 14 bei 8 dB, jeder UL-Block braucht vier Sendungen, in jedem
     * Unterrahmen gehen Wiederholungen vor (H15). Ein neuer Nutzer (ohne Kanalgüte: AL3, alle drei SE) kommt dann nur
     * über die dringende erste Abfrage (Kopf ngm_plan.c, "Erste Abfrage") binnen 32 Unterrahmen an sein erstes UL-Wort;
     * ohne sie wartet er bis zu ABFRAGE_DRINGEND = 64 und fällt an der Frist N10 heraus. Das Szenario macht den Mutanten
     * c3_erstabfrage_aus erkennbar, den die 19 Szenarien von C3.11 nicht fingen (dort blieb auch ohne die Regel jeder
     * Nutzer unter 32 Unterrahmen). Grenze max_frist = 4 statt frist_null: mit der erzwungenen Stufe bleiben nach vier
     * Sendungen 7,7 % der UL-Blöcke falsch (Kopf über c2_tief_ul) – trifft das den ersten Block eines neuen Nutzers, hält
     * er die Frist nicht. Gemessen mit 100 Saaten (MAC_SIM_SAAT 0 … 99, 2026-11-29): 73-mal kein Fall, höchstens 3
     * Fristfälle und 17 Anmeldungen für 14 UE; mit dem Mutanten 40 Fristfälle und 54 Anmeldungen (Saat 0). */
    { .name = "c3_tief14", .n_ue = 14, .dauer = 1500, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 8,
      .snr_hi = 8, .start_streu = 300, .laufzeit = 14.4, .mess_ab = 600, .harq = 1, .ton = 1,
      .qart_fest = NGM_QART_E + 1u, .stufe_fest_ul = 15, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1,
      .max_frist = 4, .min_erst = 1 },
    /* C3.13: Rundsendung unter Last mit Quittungsart F – 6 UE, DL und UL voll, 20 … 30 dB (jedes Wort AL1, kein Nutzer in
     * Klasse KT), alle zwei Unterrahmen ein Rahmen an alle. Art F nimmt im DL nur D0/D1; bei drei Worten bleibt oft eine
     * Zuteilung ohne Schlitz, wird zurückgenommen, und auswahl läuft ein zweites Mal über die Reihum-Einträge – dabei
     * bekam die Rundsendung ein zweites Wort (Kopf ngm_plan.c, Abschnitt C3.13; gefunden in c3_voll36 mit MAC_SIM_SAAT =
     * 14). Der Prüfpunkt ist "Planregeln" (HD_DOPPEL); der Mutant c3_rund_doppelt fällt hier mit jeder von 20 Saaten. */
    { .name = "c3_rund", .n_ue = 6, .dauer = 800, .dl_last = -1, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 30, .laufzeit = 14.4, .rund_periode = 2, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1, .ton = 1,
      .qart_fest = NGM_QART_F + 1u, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1 },
    /* C3.13: Anmeldung an der Grenze der Reichweite – 6 UE bei −0,5 … +2,0 dB, wenig Verkehr. Hier wirken die in C3.2
     * und C3.3 gemessenen Kurven: die Sync der BS fängt den RA-Burst mit den Schwellen des Bestands bei 0 dB nur in 51 %
     * der Fenster (Kopf phy_ersatz.c), Systemblock (1 % bei −2,40 dB), Anfrage (−3,01 dB) und die Antwort mit AL3
     * (−1,59 dB) tragen weiter. Verlangt ist wie überall: jedes UE angemeldet, keine EK doppelt, kein Nutzer über der
     * Frist N10, Zeitlage −8 … −1; dazu muss ein nicht gefangener Burst vorkommen (gemessen mit Saat 0: 4). Mit 100
     * Saaten (MAC_SIM_SAAT 0 … 99): 0 … 14 nicht gefangene Bursts, im Mittel 4,2 – ohne einen einzigen blieben 5 der
     * 100 Läufe (Rechnung 7 %: Produkt der Fangraten 0,39 … 0,95); sonst kein Fehlschlag, einmal ein Nutzer an der
     * Frist N10 entfernt. Tiefer geht das Szenario nicht: bei −1,0 … +1,5 dB scheitert in 2 von 100 Saaten "keine
     * Wiederholung mit fremder Stufe" – die bekannte Grenze des einen NDI-Bits nach einem Abbruch, dessen Worte das UE
     * nie gehört hat (Kopf über c3_ul_leer) –, bei −1,5 … +1,0 dB meldet sich in einer von 100 ein UE erst nach 4083
     * Unterrahmen an. */
    { .name = "c3_schwach", .n_ue = 6, .dauer = 2400, .dl_last = 20, .ul_last = 10, .rmin = 60, .rmax = 400,
      .snr_lo = -0.5, .snr_hi = 2.0, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 1200, .harq = 1, .ton = 1,
      .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .min_nicht_gefangen = 0 },  /* C3.16: mit ra_thr = 1 gemessen 0 */
    /* C3-Nachtrag (Kopf über der Tafel, A2): Tontafel 4 mit mehr als 20 Nutzern mit SR-Ton – am Ende der Tafel, damit die
     * Saat der übrigen Szenarien bleibt. Grenzen wie c3_36 (dort mit 36 UE bestanden), ohne min_kollision. */
    { .name = "c3_tafel4", .n_ue = 24, .dauer = 2400, .dl_last = 40, .ul_last = 20, .rmin = 60, .rmax = 600, .snr_lo = 10,
      .snr_hi = 25, .start_streu = 300, .laufzeit = 14.4, .rund_periode = 100, .jeder_rahmen = 1, .mess_ab = 1000,
      .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .tontafel = 4,
      .min_mit_ton = 22 },
};

/* C4.12 (Teil 18): Nachführung mit cfg.fein (C4-Naht §2.5, §2.6, §10 RZ, RP; Plan einbau_plan_c.md Zeile C4.12). Neue
 * Anmeldung und Kode T3 wie in SZ3.
 *   c4_fein: Drift 1,64 ppm – die Epoche springt dabei rund alle 17,5 Rahmen = 140 Unterrahmen um einen Abtastwert
 *     (C4-Naht O8), also 1/140 Abtastwert je Unterrahmen – und in Unterrahmen 1200 ein Sprung um einen Abtastwert (8/8).
 *     UL voll (FESTLEGUNG: ohne Sondierung, RS, misst die BS die Zeitlage nur an UL-Paketen). Verlangt: die wahre
 *     Zeitlage round(8·Verspätung) − ta8 liegt in mindestens 95 % der angemeldeten UL-Unterrahmen im Soll ± 2/8.
 *   c4_weit: 12 UE mit Laufzeiten 0 … 276 Achtel (34,5 Abtastwerte): die Zeitlage gleich nach der Anmeldung liegt im
 *     Soll ± 1/8 (die Anmeldeantwort stellt NG_TA = TA9 ganz, Naht §2.5).
 *   c4_pegel: 14 UE über 30 dB Strecke (8 … 38 dB), Soll 26 dB: am Laufende jedes UE mit UL-SNR im Soll ± 1,5 dB oder mit
 *     der Dämpfung am Anschlag.
 * C4b (Teil 18b; C4-Naht §2.2 – §2.4, §10 RS, RG): UE ohne Verkehr (nur der Grußrahmen alle 50 Unterrahmen), Sondierung mit
 *   P = 8, Drift wie c4_fein, Strecke über dem Soll 26 dB.
 *   c4_sond: 2 UE. Verlangt: mindestens 95 % der erwarteten Sondierungen gehört, keine Sondierung ohne Planeintrag, vom
 *     falschen Sender oder doppelt, kein Wort in Klasse KS (Prüfer und Ersatz), keine Anmeldung zu viel, wahre Zeitlage in
 *     95 % der angemeldeten UL-Unterrahmen im Soll ± 4/8 (FESTLEGUNG: mit Messungen nur alle P = 8 Unterrahmen, Filter 1/4
 *     und NGM_REGEL_MIN_N = 4 hinkt das Mittel der Drift um rund 1,4/8 nach – ± 2/8 wie in c4_fein mit vollem UL ist
 *     damit nicht zu halten; der Anteil in ± 2/8 wird mit ausgegeben), UL-SNR am Ende im Soll ± 1,5 dB.
 *   c4_gruppe: 5 UE (Nutzer 0 … 3 in Gruppe 0, Nutzer 4 in Gruppe 1), Format G an, Strecke steigt ab Unterrahmen 600 um
 *     6 dB, und der Ersatz liefert jedem UE auch die Worte der fremden Gruppe. Verlangt: Worte Format G mit Zeitlage- und
 *     Leistungsschritten, jeder gelieferte Treffer der eigenen Gruppe angenommen und jeder der fremden verworfen (Zähler
 *     der MAC gleich denen des Ersatzes), Zeitlage und UL-SNR wie c4_sond.
 * C4c (Teil 18c; Kopf ngm_ue.c "ta_dl", Rastermodell Kopf phy_ersatz.c): Raster des UE mit Bruchteil-Drift 1/157 Abtastwert je
 *   Unterrahmen (Luftprobe 2026-11-29: Sägezahn −4 … +4 Achtel, Periode ≈ 157 Unterrahmen, Ausreißer −14), keine stetige
 *   Drift der Laufzeit.
 *   c4_raster_aus: ta_dl = 0, UL voll – nur Vergleich (Anteil und Stellbefehle werden ausgegeben, nicht gefordert).
 *   c4_raster: ta_dl = 1, UL voll. Verlangt: wahre Zeitlage in mindestens 95 % der angemeldeten UL-Unterrahmen im Soll
 *     ± 2/8 und (wenn c4_raster_aus im selben Lauf vorher lief) höchstens halb so viele Stellbefehle der BS in 1/8.
 *   c4_raster_sond: ta_dl = 1, ohne Verkehr mit Sondierung P = 8 (wie c4_sond). Verlangt: 95 % im Soll ± 2/8.
 * C4e (Teil 18d; Kopf ngm_regel.c RZ, Kopf phy_ersatz.c "Ausflug"): wie c4_fein ohne den Sprung, aber das UL jedes UE liegt
 *   im Mittel alle 120 Unterrahmen für zwei Unterrahmen um ±8/8 oder ±14/8 daneben (Fehlgriff der Synchronisation des UE).
 *   c4_ausflug: Verlangt: außerhalb der Ausflüge kein UL-Unterrahmen weiter als 6/8 vom Soll (die BS stellt aus den
 *     Messungen der zwei abliegenden Unterrahmen keinen Schritt) und wahre Zeitlage in 95 % aller angemeldeten
 *     UL-Unterrahmen (Ausflüge mitgezählt) im Soll ± 2/8.
 * C4f (Teil 18e; Kopf ngm_ue.c bei NGM_DL_PL_PASST_Q): wie c4_raster (ta_dl = 1, UL voll), aber die SREF-Zeitlage rauscht um
 *   bis ± 9/8 (Summe dreier Werte in ± 3/8, Streuung 3,5/8; schwacher Pegel, Luftprobe 8).
 *   c4_schwach_aus: ohne Meldung des PL – nur Vergleich (der Schätzer hält Rauschen für Sprünge).
 *   c4_schwach: mit Meldung des Rasterschritts im selben Paket. c4_schwach_spaet: Meldung ein Paket später. Verlangt je:
 *     wahre Zeitlage in 95 % der angemeldeten UL-Unterrahmen im Soll ± 2/8, Schritte gemeldet und alle übernommen.
 * C4m (Teil 18g; Kopf ngm_ue.c "ra_leise"): Anmeldung mit leisem Beginn. Der Ersatz zieht die Dämpfung des UE vom SNR der
 *   Anfrage ab und liefert eine Anfrage mit SNR über ra_ueber (48 dB) gar nicht (Empfänger übersteuert).
 *   c4_ra_nah: 3 UE mit Strecke 62 … 78 dB – mit voller Leistung käme keine Anfrage an. Verlangt: alle angemeldet, jede
 *     Anmeldung aus einer leisen Anfrage, Leistung jeder Anfrage 0 oder 36 dB und mindestens einen Rahmen vorher gestellt,
 *     UL-SNR am Laufende im Soll.
 *   c4_ra_fern: Strecke 14 … 30 dB – die leise Anfrage liegt unter dem Rauschen. Verlangt: alle angemeldet (über die volle
 *     Leistung), keine Übersteuerung, UL-SNR im Soll oder volle Leistung.
 *   Gegenprobe ohne leisen Beginn: Mutant c4m_nie_leise (kein UE meldet sich in c4_ra_nah an).
 * C4g (Teil 18f; Kopf ngm_regel.c bei ngm_freq_messung): wie c4_fein ohne Sprung, dazu eine UL-Ablage je UE, die die BS je
 *   Paket mit Rauschen misst (Summe dreier Werte in ± 25 Hz, Streuung 25 Hz; am Gerät ± 60 Hz Spanne je Sekunde).
 *   c4_freq: Ablage ± 45 Hz. Verlangt: jedes UE bekommt einen Frequenzschritt, ab mess_ab wahre Ablage in 95 % der
 *     UL-Pakete im Betrag höchstens 30 Hz, höchstens 3 Frequenzschritte je UE.
 *   c4_freq_ruhe: Ablage ± 15 Hz (im Soll). Verlangt: höchstens ein Frequenzschritt je UE (die Regel bis C4f pendelte
 *     hier: das Rauschen hob ihr Mittel über 30 Hz) und 95 % im Betrag höchstens 30 Hz. */
static const szenario SZ4[] = {
    { .name = "c4_fein", .n_ue = 2, .dauer = 2400, .dl_last = 100, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 22, .laufzeit = 14.4, .drift = 1.0 / 140.0, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1, .ton = 1,
      .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .sprung_sfz = 1200,
      .sprung8 = 8, .c4 = 1 },
    { .name = "c4_weit", .n_ue = 12, .dauer = 1500, .dl_last = 60, .ul_last = 40, .rmin = 60, .rmax = 1514, .snr_lo = 18,
      .snr_hi = 25, .start_streu = 300, .laufzeit = 0.0, .laufzeit_bis = 34.5, .jeder_rahmen = 1, .mess_ab = 600,
      .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .c4 = 2 },
    { .name = "c4_pegel", .n_ue = 14, .dauer = 2000, .dl_last = 100, .ul_last = 60, .rmin = 60, .rmax = 1514, .snr_lo = 8,
      .snr_hi = 38, .start_streu = 300, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 800, .harq = 1, .ton = 1,
      .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ul_snr_soll = 26, .c4 = 3 },
    /* C4b (Kopf Teil 18b): */
    { .name = "c4_sond", .n_ue = 2, .dauer = 2400, .rmin = 60, .rmax = 1514, .snr_lo = 30, .snr_hi = 32, .start_streu = 100,
      .laufzeit = 14.4, .drift = 1.0 / 140.0, .mess_ab = 400, .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1,
      .ra_thr = 1, .frist_null = 1, .fein = 1, .ul_snr_soll = 26, .sond_periode = 8, .c4 = 4 },
    { .name = "c4_gruppe", .n_ue = 5, .dauer = 2400, .rmin = 60, .rmax = 1514, .snr_lo = 30, .snr_hi = 30, .profil = 1,
      .n_punkte = 2, .p_sfz = { 600, 2000 }, .p_db = { 0.0, 6.0 }, .start_streu = 100, .laufzeit = 14.4,
      .drift = 1.0 / 140.0, .mess_ab = 400, .harq = 1, .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1,
      .frist_null = 1, .fein = 1, .ul_snr_soll = 26, .sond_periode = 8, .gruppen = 1, .gw_fremd = 1, .c4 = 5 },
    /* C4c (Kopf Teil 18c): erst der Vergleich ohne Ausgleich, damit c4_raster seine Stellbefehle daran messen kann */
    { .name = "c4_raster_aus", .n_ue = 2, .dauer = 2400, .dl_last = 100, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 20, .snr_hi = 22, .laufzeit = 14.4, .raster = 1.0 / 157.0, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1,
      .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ta_dl = 0, .c4 = 7 },
    { .name = "c4_raster", .n_ue = 2, .dauer = 2400, .dl_last = 100, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 22, .laufzeit = 14.4, .raster = 1.0 / 157.0, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1, .ton = 1,
      .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ta_dl = 1, .c4 = 6 },
    { .name = "c4_raster_sond", .n_ue = 2, .dauer = 2400, .rmin = 60, .rmax = 1514, .snr_lo = 30, .snr_hi = 32,
      .start_streu = 100, .laufzeit = 14.4, .raster = 1.0 / 157.0, .mess_ab = 400, .harq = 1, .ton = 1, .ra_neu = 1,
      .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ul_snr_soll = 26, .sond_periode = 8,
      .ta_dl = 1, .c4 = 6 },
    /* C4f (Kopf Teil 18e): */
    { .name = "c4_schwach_aus", .n_ue = 2, .dauer = 2400, .dl_last = 100, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 20, .snr_hi = 22, .laufzeit = 14.4, .raster = 1.0 / 157.0, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1,
      .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ta_dl = 1,
      .raster_rausch = 3, .c4 = 9 },
    { .name = "c4_schwach", .n_ue = 2, .dauer = 2400, .dl_last = 100, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 20, .snr_hi = 22, .laufzeit = 14.4, .raster = 1.0 / 157.0, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1,
      .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ta_dl = 1,
      .raster_rausch = 3, .raster_pl = 1, .c4 = 10 },
    { .name = "c4_schwach_spaet", .n_ue = 2, .dauer = 2400, .dl_last = 100, .ul_last = -1, .rmin = 60, .rmax = 1514,
      .snr_lo = 20, .snr_hi = 22, .laufzeit = 14.4, .raster = 1.0 / 157.0, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1,
      .ton = 1, .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ta_dl = 1,
      .raster_rausch = 3, .raster_pl = 2, .c4 = 10 },
    /* C4e (Kopf Teil 18d): */
    { .name = "c4_ausflug", .n_ue = 2, .dauer = 2400, .dl_last = 100, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 22, .laufzeit = 14.4, .drift = 1.0 / 140.0, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1, .ton = 1,
      .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ausflug = 60, .c4 = 8 },
    /* C4g (Kopf Teil 18f): */
    { .name = "c4_freq", .n_ue = 2, .dauer = 2400, .dl_last = 100, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 22, .laufzeit = 14.4, .drift = 1.0 / 140.0, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1, .ton = 1,
      .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .abl_hz = 45.0, .abl_rausch = 25,
      .c4 = 11 },
    { .name = "c4_freq_ruhe", .n_ue = 2, .dauer = 2400, .dl_last = 100, .ul_last = -1, .rmin = 60, .rmax = 1514, .snr_lo = 20,
      .snr_hi = 22, .laufzeit = 14.4, .drift = 1.0 / 140.0, .jeder_rahmen = 1, .mess_ab = 300, .harq = 1, .ton = 1,
      .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .abl_hz = 15.0, .abl_rausch = 25,
      .c4 = 12 },
    /* C4m (Kopf Teil 18g): */
    { .name = "c4_ra_nah", .n_ue = 3, .dauer = 1200, .dl_last = 60, .ul_last = 40, .rmin = 60, .rmax = 1514, .snr_lo = 62,
      .snr_hi = 78, .start_streu = 200, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 600, .harq = 1, .ton = 1,
      .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ul_snr_soll = 26, .ra_leise = 1,
      .ra_ueber = 48.0, .c4 = 13 },
    { .name = "c4_ra_fern", .n_ue = 3, .dauer = 1200, .dl_last = 60, .ul_last = 40, .rmin = 60, .rmax = 1514, .snr_lo = 14,
      .snr_hi = 30, .start_streu = 200, .laufzeit = 14.4, .jeder_rahmen = 1, .mess_ab = 600, .harq = 1, .ton = 1,
      .ra_neu = 1, .kode_t3 = 1, .b_kode = 1, .ra_thr = 1, .frist_null = 1, .fein = 1, .ul_snr_soll = 26, .ra_leise = 1,
      .ra_ueber = 48.0, .c4 = 14 },
};
static kennung_lauf g_k4[sizeof SZ4 / sizeof SZ4[0]];

static pe_welt g_w;
static lauf g_l;
static kennung_lauf g_k[sizeof SZ / sizeof SZ[0]];
static kennung_lauf g_k2[sizeof SZ2 / sizeof SZ2[0]];
static kennung_lauf g_k3[sizeof SZ3 / sizeof SZ3[0]];

static unsigned groesse(lauf *L)
{
    unsigned a = L->sz->rmin, b = L->sz->rmax;
    unsigned g = a + (unsigned)(pe_zufall(L->w) * (double)(b - a + 1u));
    return g > b ? b : g;
}

static unsigned platz(lauf *L, int i, int dl)
{
    if (dl) {
        uint8_t mac[6];
        te_mac_ue(i, mac);
        return ngm_bs_platz(L->w->bs, mac);
    }
    return ngm_ue_platz(L->w->ue[i].mac);
}

static void senden(lauf *L, int f, unsigned n)
{
    int nue = L->w->n_ue;
    uint32_t tag = te_rahmen_bauen(L->te, f, n, L->buf);
    int ok = (f < nue || f == 2 * nue) ? ngm_bs_tap_ein(L->w->bs, L->buf, n, tag)
                                       : ngm_ue_tap_ein(L->w->ue[f - nue].mac, L->buf, n, tag);
    if (!ok) te_rahmen_abgewiesen(L->te, tag);
}

static void last(lauf *L, int f, double rate, int i, int dl)
{
    te_fluss *fl = &L->te->f[f];
    if (rate == 0.0) return;
    if (rate < 0.0) {
        for (int z = 0; z < 64 && platz(L, i, dl) > 0u; z++) senden(L, f, groesse(L));
        return;
    }
    fl->guthaben += rate;
    if (fl->guthaben > 6000.0) fl->guthaben = 6000.0;
    for (int z = 0; z < 64 && fl->guthaben > 0.0 && platz(L, i, dl) > 0u; z++) {
        unsigned g = groesse(L);
        fl->guthaben -= (double)g;
        senden(L, f, g);
    }
}

static int angemeldet(const pe_welt *w, int i)
{
    ngm_ue_regs rg;
    ngm_ue_register(w->ue[i].mac, &rg);
    return w->ue[i].an && rg.angemeldet;
}

static void zaehler(lauf *L, uint64_t *bdl, uint64_t *bul, uint64_t *sdl, uint64_t *sul)
{
    int n = L->w->n_ue;
    *bdl = *bul = *sdl = *sul = 0;
    for (int i = 0; i < n; i++) {
        *bdl += L->te->f[i].bytes_an;
        *bul += L->te->f[n + i].bytes_an;
        *sdl += L->w->ue[i].dl_gut;
        *sul += L->w->ue[i].ul_gut;
    }
}

static void ereignisse(lauf *L, uint32_t K)
{
    pe_welt *w = L->w;
    if (L->sz->ereignis == 1) {                             /* An- und Abmeldung */
        if (K == 500u)
            for (int i = 0; i < 3; i++) ngm_ue_abmelden(w->ue[i].mac);
        if (K == 560u)
            for (int i = 0; i < 3; i++) pe_ue_aus(w, i);
        if (K == 600u)
            for (int i = 3; i < 5; i++) pe_ue_aus(w, i);
        if (K == 990u) {
            ngm_bs_stat s;
            ngm_bs_statistik(w->bs, &s);
            L->nutzer_990 = (int)s.nutzer;
        }
        if (K == 1000u)
            for (int i = 0; i < 5; i++) {
                w->ue[i].an = 1;
                L->gruss_ek[i] = 0;
            }
    } else if (L->sz->ereignis == 2) {                      /* Neustart von UE 1 */
        if (K == 500u) {
            pe_ue_neustart(w, 1);
            L->gruss_ek[1] = 0;
        }
        if (K > 500u && !L->wieder && angemeldet(w, 1)) L->wieder = K;
    } else if (L->sz->ereignis == 3) {                      /* Neustart der BS; ein UE ist dabei gerade aus */
        if (K == 450u) {                                    /* das UE mit der größten EK: die neue BS vergibt ab 0x0001 */
            int ek_max = -1;
            for (int i = 0; i < w->n_ue; i++) {
                ngm_ue_regs rg;
                ngm_ue_register(w->ue[i].mac, &rg);
                if (rg.angemeldet && (int)rg.ek > ek_max) {
                    ek_max = (int)rg.ek;
                    L->aus_idx = i;
                }
            }
            pe_ue_aus(w, L->aus_idx);
        }
        if (K == 505u) {
            w->ue[L->aus_idx].an = 1;
            L->gruss_ek[L->aus_idx] = 0;
        }
        if (K > 505u && !L->wieder && angemeldet(w, L->aus_idx)) L->wieder = K;
        if (K == 500u) {
            if (pe_bs_neustart(w) != 0) {
                fprintf(stderr, "mac_sim: BS-Neustart ohne Speicher\n");
                exit(2);
            }
            for (int i = 0; i < w->n_ue; i++) L->gruss_ek[i] = 0;
        }
        if (K > 500u && !L->bs_wieder) {
            int alle = 1;
            ngm_bs_stat s;
            ngm_bs_statistik(w->bs, &s);
            for (int i = 0; i < w->n_ue; i++) alle &= angemeldet(w, i);
            if (alle && s.nutzer == (unsigned)w->n_ue) L->bs_wieder = K;
        }
    }
}

/* C2, Szenario mit sr_mess: ein UL-Rahmen je UE alle sr_abstand … sr_abstand + 15 Unterrahmen, Ankunft am UE bei einem
 * zufälligen Symbol s des Unterrahmens K. Bis Symbol 45 liegt er für das T1 dieses Unterrahmens vor (PE:164) und wird
 * jetzt eingespeist; später erst im nächsten Unterrahmen. Gemessen wird ab der Ankunft K·64 + s (te_messen). */
static void sr_verkehr(lauf *L, uint32_t K, int i)
{
    pe_welt *w = L->w;
    int n = w->n_ue;
    if (L->sr_spaet[i]) {
        L->sr_spaet[i] = 0;
        if (ngm_ue_platz(w->ue[i].mac) > 0u) {
            te_messen(L->te, L->sr_t[i]);
            senden(L, n + i, groesse(L));
        }
    }
    if (K < L->sz->mess_ab || K < L->sr_naechst[i]) return;
    unsigned s = (unsigned)(pe_zufall(w) * 64.0);
    if (s > 63u) s = 63u;
    uint64_t t = (uint64_t)K * 64u + s;
    if (s < (L->sz->ein_sym > 0 ? (unsigned)L->sz->ein_sym : 46u)) {   /* C3.11: Grenze je Szenario (ein_sym) */
        if (ngm_ue_platz(w->ue[i].mac) > 0u) {
            te_messen(L->te, t);
            senden(L, n + i, groesse(L));
        }
    } else {
        L->sr_spaet[i] = 1;
        L->sr_t[i] = t;
    }
    L->sr_naechst[i] = K + (uint32_t)L->sz->sr_abstand + (uint32_t)(pe_zufall(w) * 16.0);
}

/* C3.11, je Unterrahmen: N10 – kein Nutzer bleibt länger als NGM_ANMELD_FRIST_SF (+ 2 für die Laufzeit der Pakete, Kopf
 * ngm_bs.c) nach seiner Anmeldeantwort ohne richtiges UL-Paket an der BS; freie Abfrage – keine, solange mehr Nutzer
 * angemeldet sind als cfg.abfrage_frei (gezählt wird ein Zuwachs nur, wenn die Nutzerzahl davor und danach darüber lag) */
static void c3_je_unterrahmen(lauf *L, uint32_t K)
{
    pe_welt *w = L->w;
    if (L->sz->ra_neu)
        for (unsigned idx = 0; idx < NGM_NUTZER_MAX; idx++) {
            unsigned geh = 0, da = 0;
            uint32_t a_sfz = 0;
            if (ngm_bs_nutzer_c3(w->bs, idx, &geh, NULL, &da, &a_sfz) != 0) continue;
            if (!geh && da && (int32_t)(K - a_sfz) > (int32_t)NGM_ANMELD_FRIST_SF + 2) L->frist_verletzung++;
        }
    if (L->sz->abfrage_frei) {
        ngm_bs_stat s;
        ngm_bs_statistik(w->bs, &s);
        if (s.abfragen_frei > L->frei_vor && s.nutzer > L->sz->abfrage_frei && L->nutzer_vor > L->sz->abfrage_frei)
            L->frei_zuviel += s.abfragen_frei - L->frei_vor;
        L->frei_vor = s.abfragen_frei;
        L->nutzer_vor = s.nutzer;
    }
}

static void verkehr(void *arg, uint32_t K)
{
    lauf *L = arg;
    const szenario *sz = L->sz;
    pe_welt *w = L->w;
    int n = w->n_ue;
    for (int i = 0; i < n; i++)
        if ((int)K == L->start[i]) w->ue[i].an = 1;
    ereignisse(L, K);
    if (sz->ra_neu || sz->abfrage_frei) c3_je_unterrahmen(L, K);
    {
        uint16_t ek[PE_UE_MAX];
        int m = 0, doppelt = 0;
        for (int i = 0; i < n; i++) {
            ngm_ue_regs rg;
            ngm_ue_register(w->ue[i].mac, &rg);
            if (!w->ue[i].an || !rg.angemeldet) continue;
            if (!L->erst_an[i]) L->erst_an[i] = (int)K;
            for (int j = 0; j < m; j++) doppelt |= (ek[j] == rg.ek);
            ek[m++] = rg.ek;
        }
        if (doppelt) L->ek_doppelt++;
    }
    if (K == sz->mess_ab) {
        zaehler(L, &L->bytes_dl0, &L->bytes_ul0, &L->slot_dl0, &L->slot_ul0);
        for (int i = 0; i < n; i++) L->ku_ab += w->ue[i].sf_ku;
        for (int i = 0; i < n; i++) L->kt_ab += w->ue[i].sf_kt;
    }
    if (K == (uint32_t)sz->dauer) {
        if (sz->tief_dl) ngm_bs_stufe_fest(w->bs, 0, 0);    /* C2.13: die erzwungene DL-Stufe endet, der DL erholt sich */
        zaehler(L, &L->bytes_dl1, &L->bytes_ul1, &L->slot_dl1, &L->slot_ul1);
        for (int i = 0; i < n; i++) L->ku_bis += w->ue[i].sf_ku;
        for (int i = 0; i < n; i++) L->kt_bis += w->ue[i].sf_kt;
    }
    if (K >= (uint32_t)sz->dauer) return;
    for (int i = 0; i < n; i++) {
        pe_ue *u = &w->ue[i];
        ngm_ue_regs rg;
        uint8_t mac[6];
        if (!u->an) continue;
        ngm_ue_register(u->mac, &rg);
        if (!rg.angemeldet) continue;
        /* Grußrahmen nach jeder Anmeldung und alle 50 Unterrahmen: lehrt die BS die Adresse (wie ARP) */
        if ((L->gruss_ek[i] != rg.ek || (!sz->sr_mess && K - L->gruss[i] >= 50u)) && ngm_ue_platz(u->mac) > 0u) {
            senden(L, n + i, 60);
            L->gruss[i] = K;
            L->gruss_ek[i] = rg.ek;
        }
        if (sz->sr_mess) sr_verkehr(L, K, i);               /* C2: einzelne UL-Rahmen aus der Ruhe */
        last(L, n + i, sz->ul_last, i, 0);
        te_mac_ue(i, mac);
        if (ngm_bs_ziel_nutzer(w->bs, mac) < 0) continue;  /* DL erst, wenn die BS das Ziel kennt */
        last(L, i, sz->dl_last, i, 1);
    }
    if (sz->rund_periode > 0 && K % (uint32_t)sz->rund_periode == 0u) {
        uint8_t ff[6];
        memset(ff, 0xFF, sizeof ff);
        if (ngm_bs_platz(w->bs, ff) > 0u) senden(L, 2 * n, 100);
    }
}

static void bei_plan(void *arg, const ngm_plan *p, const ngm_plan *vor)
{
    lauf *L = arg;
    pe_welt *w = L->w;
    hd_nutzer n[NGM_NUTZER_MAX];
    memset(n, 0, sizeof n);
    for (unsigned idx = 0; idx < NGM_NUTZER_MAX; idx++) {
        int ek = ngm_bs_nutzer_ek(w->bs, idx);
        if (ek < 0) continue;
        n[idx].ek = (uint16_t)ek;
        for (int i = 0; i < w->n_ue; i++) {
            ngm_ue_regs rg;
            if (!w->ue[i].an) continue;
            ngm_ue_register(w->ue[i].mac, &rg);
            if (rg.angemeldet && rg.ek == (uint16_t)ek) {
                n[idx].bekannt = 1;
                n[idx].vorlauf = NGM_UL_OFFSET_SMP + rg.ta;
                n[idx].ton = w->ton ? 1 : 0;                /* C2: Töne nach der Art, die das UE gerade hat */
                n[idx].qart = (int)rg.quittungsart;
            }
        }
    }
    hd_pruefen_c2(&L->hd, p, vor, pe_plan_von(w, p->sfz - 2u), n);
    unsigned zw = 0;
    for (unsigned s = 0; s < NGM_SW_MAX; s++) zw += p->sw[s].gueltig ? 1u : 0u;
    if (zw > L->worte_max) L->worte_max = zw;
}

static int aufbauen(lauf *L, pe_welt *w, te_welt *te, const szenario *sz, uint64_t saat, uint32_t sfz_max)
{
    int n = sz->n_ue;
    memset(L, 0, sizeof *L);
    memset(w, 0, sizeof *w);
    if (n < 1 || n > PE_UE_MAX || te_init(te, n, sfz_max) != 0 || pe_init(w, saat) != 0) return -1;
    w->n_ue = n;
    w->te = te;
    w->mess_db = 0.5;
    w->verkehr = verkehr;
    w->bei_plan = bei_plan;
    w->arg = L;
    L->sz = sz;
    L->w = w;
    L->te = te;
    ngm_bs_cfg_vorgabe(&w->bs_cfg);
    w->bs_cfg.anlauf_sf = sz->anlauf;                       /* Kaltstart: kein UE hält eine EK (Kopf ngm_bs.c); C3: je Szenario */
    w->bs_cfg.stufe_fest = (uint8_t)sz->stufe_fest;
    w->bs_cfg.stufe_fest_dl = (uint8_t)sz->stufe_fest_dl;
    w->bs_cfg.stufe_fest_ul = (uint8_t)sz->stufe_fest_ul;
    w->bs_cfg.harq_en = (uint8_t)(sz->harq ? 1 : 0);        /* C2: Schalter an BS, UE und im PHY-Ersatz gleich */
    w->bs_cfg.ton_en = (uint8_t)(sz->ton ? 1 : 0);
    w->bs_cfg.quittungsart_fest = (uint8_t)sz->qart_fest;
    w->bs_cfg.sr_aus = (uint8_t)(sz->sr_aus ? 1 : 0);
    w->harq = sz->harq ? 1 : 0;
    w->ton = sz->ton ? 1 : 0;
    w->p_ton_spaet = sz->ton_spaet;
    if (sz->ton_fa > 0.0) w->p_ton_fa = sz->ton_fa;
    w->p_plan_weg = sz->plan_weg;                           /* C2.13: Störungen ab dem Messfenster */
    w->p_sendung_weg = sz->sendung_weg;
    w->p_ul_verloren = sz->ul_verloren;
    w->stoer_ab = sz->mess_ab;
    /* C3.11 (alles 0 = Stand C2): neue Anmeldung, Kode T3 und die Schalter aus der Luftprobe 3 – an BS, UE und Ersatz */
    w->bs_cfg.ra_neu = 1u;                                  /* C4.11: alter RA-Burst entfallen (C3.20) – immer neue Anmeldung */
    w->bs_cfg.kode_t3 = (uint8_t)(sz->kode_t3 ? 1 : 0);
    w->bs_cfg.zelle = 0x5Au;
    w->bs_cfg.bs_tx = 10u;
    w->bs_cfg.ra_ziel = 22u;
    w->bs_cfg.b_kode = (uint8_t)sz->b_kode;
    w->bs_cfg.wdh_gemischt = (uint8_t)sz->wdh_gemischt;
    w->bs_cfg.abfrage_frei = (uint8_t)sz->abfrage_frei;
    w->bs_cfg.ul_leer_max = (uint8_t)sz->ul_leer_max;
    w->bs_cfg.kg_glatt = (uint8_t)sz->kg_glatt;
    w->bs_cfg.schleife_teiler = (uint8_t)sz->schleife_teiler;
    w->bs_cfg.erstfehler_ziel = (uint8_t)sz->erstfehler_ziel;
    w->bs_cfg.tontafel = (uint8_t)sz->tontafel;             /* C3-Nachtrag (A2): 0 Tafel 3 wie bisher, 4 Tafel 4 */
    w->ra_neu = 1;                                          /* sz->ra_neu wählt nur noch die Prüfpunkte C3 */
    w->kode_t3 = sz->kode_t3 ? 1 : 0;
    w->ohne_sb = sz->ohne_sb ? 1 : 0;
    w->ra_thr = sz->ra_thr ? 1 : 0;
    w->p_sb_verlust = sz->sb_verlust;
    w->sb_weg_ab = sz->sb_weg_ab;
    w->sb_weg_bis = sz->sb_weg_bis;
    w->p_antwort_weg = sz->antwort_weg;
    w->p_ra_falsch = sz->ra_falsch;
    w->p_ra_geist = sz->ra_geist;
    w->ra_stoer_bis = (sz->dauer > 100) ? (uint32_t)sz->dauer - 100u : 0u;   /* danach verschwinden die letzten Geister */
    w->ra_sperre_bis = sz->ra_sperre_bis;
    w->ul_leer_max = (int)sz->ul_leer_max;
    if (sz->wdh_gemischt && sz->wdh_gemischt - 1u > w->gemischt_max) w->gemischt_max = sz->wdh_gemischt - 1u;
    w->bs_anlauf = w->bs_cfg.anlauf_sf;
    w->wort_weg_p = sz->wort_weg_p;
    w->wort_weg_d = sz->wort_weg_d;
    w->bs_cfg.fein = (uint8_t)(sz->fein ? 1 : 0);           /* C4.12 */
    w->bs_cfg.ul_snr_soll = (uint8_t)sz->ul_snr_soll;
    w->fein = sz->fein ? 1 : 0;
    w->ra_leise = (sz->ra_leise || sz->ra_ueber > 0.0) ? 1 : 0;   /* C4m: mit Übersteuerung zählt die Dämpfung immer */
    w->ra_ueber_db = sz->ra_ueber;
    w->c4_ab = (uint32_t)sz->mess_ab;
    w->bs_cfg.sond_periode = (uint8_t)sz->sond_periode;     /* C4b */
    w->bs_cfg.gruppen = (uint8_t)(sz->gruppen ? 1 : 0);
    w->gw_fremd = sz->gw_fremd ? 1 : 0;
    w->bs_cfg.tap_aus = te_netz_aus;
    w->bs_cfg.tap_arg = te;
    w->bs_cfg.spur = te_spur;
    w->bs_cfg.spur_arg = te;
    w->bs = ngm_bs_neu(&w->bs_cfg);
    int aufbau = w->bs != NULL;
    for (int i = 0; i < n; i++) {
        pe_ue *u = &w->ue[i];
        ngm_ue_cfg uc;
        u->tap.w = te;
        u->tap.ue = i;
        ngm_ue_cfg_vorgabe(&uc);
        uc.tap_aus = te_ue_aus;
        uc.tap_arg = &u->tap;
        uc.spur = te_spur;
        uc.spur_arg = te;
        uc.zufall = (uint32_t)(saat * 2654435761u) ^ (7919u * (uint32_t)(i + 1));
        if (!uc.zufall) uc.zufall = 1u;
        uc.harq_en = (uint8_t)(sz->harq ? 1 : 0);
        uc.ton_en = (uint8_t)(sz->ton ? 1 : 0);
        uc.ra_neu = 1u;                                     /* C3.11; C4.11: immer neue Anmeldung */
        uc.ohne_sb = (uint8_t)(sz->ohne_sb ? 1 : 0);
        uc.fein = (uint8_t)(sz->fein ? 1 : 0);              /* C4.12 */
        uc.ta_dl = (int8_t)sz->ta_dl;                       /* C4c */
        uc.ra_leise = (uint8_t)(sz->ra_leise ? 1 : 0);      /* C4m */
        u->mac = ngm_ue_neu(&uc);
        aufbau &= u->mac != NULL;
        double a = (n > 1) ? (double)i / (double)(n - 1) : 0.0;
        u->snr_db = sz->snr_lo + a * (sz->snr_hi - sz->snr_lo);
        u->ul_versatz_db = sz->ul_versatz;
        u->profil = sz->profil;
        u->n_punkte = sz->n_punkte;
        for (unsigned k = 0; k < PE_PUNKTE; k++) {
            u->p_sfz[k] = sz->p_sfz[k];
            u->p_db[k] = sz->p_db[k];
        }
        u->huelle_hz = sz->huelle_hz;
        u->schwund_sf = sz->schwund_sf;                     /* C3.11: Profil 3 */
        u->schwund_hub = sz->schwund_hub;
        u->huelle_phase = 2.0 * PI * (double)i / (double)n;
        u->laufzeit = sz->laufzeit + 0.1 * (double)(i % 8);
        u->drift = sz->drift;
        if (sz->laufzeit_bis > 0.0) u->laufzeit = sz->laufzeit + a * (sz->laufzeit_bis - sz->laufzeit);   /* C4.12 */
        u->sprung_sfz = sz->sprung_sfz;
        u->sprung8 = sz->sprung8;
        u->raster = sz->raster;                             /* C4c */
        u->ausflug = sz->ausflug;                           /* C4e */
        u->raster_rausch = sz->raster_rausch;               /* C4f */
        u->abl_hz = (i & 1) ? -sz->abl_hz : sz->abl_hz;     /* C4g */
        u->abl_rausch = sz->abl_rausch;
        u->raster_pl = (uint8_t)sz->raster_pl;
        L->start[i] = (sz->start_streu > 0) ? (int)(pe_zufall(w) * (double)sz->start_streu) : 0;
    }
    return aufbau ? 0 : -1;
}

static void abbauen(pe_welt *w, te_welt *te)
{
    for (int i = 0; i < w->n_ue; i++) ngm_ue_frei(w->ue[i].mac);
    ngm_bs_frei(w->bs);
    te_frei(te);
}

/* C2: Prüfpunkte eines Szenarios mit Wiederholung und/oder Tönen (Kopf Teil 11; Plan §5.2 C2.13) */
static void c2_pruefen(lauf *L, const szenario *sz, pe_welt *w, te_welt *te, const te_ergebnis *e, const ngm_bs_stat *bs,
                       kennung_lauf *kl)
{
    const char *nm = sz->name;
    int n = sz->n_ue;
    uint64_t u_doppelt = 0, u_ohne_wort = 0, u_w5 = 0, u_nie = 0, u_sr = 0, u_wdh = 0, u_stufe = 0, u_konfig = 0;
    uint64_t kt = 0, ktu = 0, clr = 0, sr_ges = 0, te_dl = 0, te_ul = 0, u_umo = 0, u_abl = 0;
    unsigned art_ungleich = 0, ton_falsch = 0;
    for (int i = 0; i < n; i++) {
        ngm_ue_stat us;
        ngm_ue_regs rg;
        ngm_ue_statistik(w->ue[i].mac, &us);
        memset(&rg, 0, sizeof rg);
        ngm_ue_register(w->ue[i].mac, &rg);
        u_doppelt += us.dl_doppelt;
        u_ohne_wort += us.dl_ohne_wort;
        u_w5 += us.dl_w5_abweichung;
        u_nie += us.dl_nie_richtig;
        u_sr += us.sr_gesetzt;
        u_wdh += us.ul_wdh;
        u_stufe += us.ul_stufe_abweichung;
        u_konfig += us.konfig;
        u_umo += us.dl_umordnen_frist;
        u_abl += us.seg_dl_abgelegt;
        kt += w->ue[i].sf_kt;
        ktu += w->ue[i].sf_ktu;
        clr += w->ue[i].harq_clr;
        sr_ges += w->ue[i].sr_gesendet;
        if (!w->ue[i].an || !rg.angemeldet) continue;
        for (unsigned idx = 0; idx < NGM_NUTZER_MAX; idx++) {   /* derselbe Nutzer an der BS: Art und SR-Ton gleich? */
            unsigned art = 0, ton = 0, wechsel = 0;
            if (ngm_bs_nutzer_ek(w->bs, idx) != (int)rg.ek) continue;
            if (ngm_bs_nutzer_c2(w->bs, idx, NULL, &art, &ton, &wechsel) != 0) continue;
            if (sz->ton && !wechsel && (art != rg.quittungsart || ton != rg.sr_ton)) art_ungleich++;
            if (ton && !ngm_tafel_sr_frei_t(sz->tontafel, ton)) ton_falsch++;   /* C3-Nachtrag: Tafel des Szenarios */
            for (unsigned j = 0; j < idx; j++) {
                unsigned tj = 0;
                if (ton && ngm_bs_nutzer_c2(w->bs, j, NULL, NULL, &tj, NULL) == 0 && tj == ton) ton_falsch++;
            }
        }
    }
    for (unsigned c = 0; c < TE_ENDE_FAELLE; c++) {
        te_dl += te->ende[0][c];
        te_ul += te->ende[1][c];
    }
    uint64_t falschq = te->ende[0][TE_ZU_OFFEN];
    double rd = w->dl_erst_n ? (double)w->dl_erst_f / (double)w->dl_erst_n : 0.0;
    double ru = w->ul_erst_n ? (double)w->ul_erst_f / (double)w->ul_erst_n : 0.0;
    double verz_ms = te->verz_n ? (double)te->verz_summe / (double)te->verz_n * 68.0 / 256.0 : 0.0;   /* Symbol 68/256 ms */
    kl->sf_kt = kt;
    kl->dl_erst_n = w->dl_erst_n;
    kl->dl_erst_f = w->dl_erst_f;
    kl->ul_erst_n = w->ul_erst_n;
    kl->ul_erst_f = w->ul_erst_f;
    kl->dl_wdh = bs->dl_wdh;
    kl->ul_wdh = bs->ul_wdh;
    kl->dl_abgebrochen = bs->dl_abgebrochen;
    kl->ul_abgebrochen = bs->ul_abgebrochen;
    kl->falschq = falschq;
    kl->doppel = w->dl_doppel;
    kl->verpasst = w->toene_verfehlt;
    kl->toene = w->toene_gesendet;
    kl->sr_erkannt = bs->sr_erkannt;
    kl->wechsel = bs->qart_wechsel_fertig;
    kl->rahmen_verloren = e->verloren;
    kl->rahmen_gesendet = e->gesendet;
    kl->verz_ms = verz_ms;
    printf("    C2 DL: gehaltene Blöcke neu %llu, Wiederholungen %llu, quittiert %llu, abgebrochen %llu, offen %u; ohne "
           "Nachweis %llu, Worte verfehlt (kein Ton) %llu; Erstsendungen am UE %llu, falsch %llu (%.1f %%), "
           "Wiederholungen %llu, falsch %llu; Δ-Wertungen richtig/falsch %llu/%llu\n",
           (unsigned long long)bs->dl_neu, (unsigned long long)bs->dl_wdh, (unsigned long long)bs->dl_quittiert,
           (unsigned long long)bs->dl_abgebrochen, bs->dl_offen, (unsigned long long)bs->dl_ohne_nachweis,
           (unsigned long long)bs->dl_worte_verfehlt, (unsigned long long)w->dl_erst_n, (unsigned long long)w->dl_erst_f,
           100.0 * rd, (unsigned long long)w->dl_wdh_n, (unsigned long long)w->dl_wdh_f,
           (unsigned long long)bs->dl_erst_ok, (unsigned long long)bs->dl_erst_falsch);
    printf("    C2 UL: Blöcke neu %llu, Wiederholungen %llu (Neuanfang %llu), zugestellt %llu, abgebrochen %llu, offen %u, "
           "ohne Paket %llu; Erstsendungen an der BS %llu, falsch %llu (%.1f %%), Wiederholungen %llu, falsch %llu; UE "
           "wiederholt %llu; Worte je RV-Index %llu/%llu/%llu/%llu, nur aus Wiederholungen %llu; dringende Abfragen "
           "%llu, Pläne ohne COMMIT %llu\n",
           (unsigned long long)bs->ul_neu, (unsigned long long)bs->ul_wdh, (unsigned long long)bs->ul_neuanfang,
           (unsigned long long)bs->ul_zugestellt, (unsigned long long)bs->ul_abgebrochen, bs->ul_offen,
           (unsigned long long)bs->ul_kein_paket, (unsigned long long)w->ul_erst_n, (unsigned long long)w->ul_erst_f,
           100.0 * ru, (unsigned long long)w->ul_wdh_n, (unsigned long long)w->ul_wdh_f, (unsigned long long)u_wdh,
           (unsigned long long)bs->rv_idx[0], (unsigned long long)bs->rv_idx[1], (unsigned long long)bs->rv_idx[2],
           (unsigned long long)bs->rv_idx[3], (unsigned long long)bs->worte_wdh,
           (unsigned long long)bs->abfragen_dringend, (unsigned long long)bs->plaene_verworfen);
    printf("    C2 Töne: Pakete %llu (ohne Rauschbezug %llu, nach dem Tick %llu), gesendet %llu, verfehlt %llu (%.2f %%), "
           "Fehlalarme %llu (auf Quittungstönen %llu); SR am UE angefordert %llu, gesendet %llu, an der BS erkannt %llu, "
           "zugeteilt %llu; Quittungsart E/B/F/aus %u/%u/%u/%u, Wechsel begonnen %llu, fertig %llu, am UE übernommen %llu; "
           "Worte an KT %llu; NG_HARQ.clr %llu\n",
           (unsigned long long)w->ton_pakete, (unsigned long long)w->ton_ohne_bezug, (unsigned long long)w->ton_spaet,
           (unsigned long long)w->toene_gesendet, (unsigned long long)w->toene_verfehlt,
           w->toene_gesendet ? 100.0 * (double)w->toene_verfehlt / (double)w->toene_gesendet : 0.0,
           (unsigned long long)w->ton_fa, (unsigned long long)w->fa_quittung, (unsigned long long)u_sr,
           (unsigned long long)sr_ges, (unsigned long long)bs->sr_erkannt, (unsigned long long)bs->sr_zuteilungen,
           bs->nutzer_art[0], bs->nutzer_art[1], bs->nutzer_art[2], bs->nutzer_art[3],
           (unsigned long long)bs->qart_wechsel, (unsigned long long)bs->qart_wechsel_fertig, (unsigned long long)u_konfig,
           (unsigned long long)bs->worte_kt, (unsigned long long)clr);
    printf("    C2 Rahmenbuch: Blockenden DL %llu (zugestellt/falsch quittiert/abgebrochen trotz Ankunft/abgebrochen und "
           "verloren/sonst %llu/%llu/%llu/%llu/%llu), UL %llu (… %llu/%llu/%llu/%llu/%llu); am UE Doppel verworfen %llu, "
           "Block nie richtig bei NDI-Wechsel %llu; Umordnung DL abgelegt %llu, Frist %llu; UL abgelegt %llu, Doppel %llu, "
           "Frist %llu\n",
           (unsigned long long)te_dl, (unsigned long long)te->ende[0][TE_ZU_GUT], (unsigned long long)te->ende[0][TE_ZU_OFFEN],
           (unsigned long long)te->ende[0][TE_AB_GUT], (unsigned long long)te->ende[0][TE_AB_OFFEN],
           (unsigned long long)te->ende[0][TE_ENDE_SONST], (unsigned long long)te_ul,
           (unsigned long long)te->ende[1][TE_ZU_GUT], (unsigned long long)te->ende[1][TE_ZU_OFFEN],
           (unsigned long long)te->ende[1][TE_AB_GUT], (unsigned long long)te->ende[1][TE_AB_OFFEN],
           (unsigned long long)te->ende[1][TE_ENDE_SONST], (unsigned long long)u_doppelt, (unsigned long long)u_nie,
           (unsigned long long)u_abl, (unsigned long long)u_umo, (unsigned long long)bs->seg_ul_abgelegt,
           (unsigned long long)bs->seg_ul_doppelt, (unsigned long long)bs->ul_umordnen_frist);

    {
        int buch = bs->dl_neu == bs->dl_quittiert + bs->dl_abgebrochen + bs->dl_offen &&
                   bs->ul_neu == bs->ul_zugestellt + bs->ul_abgebrochen + bs->ul_offen && te->ende_doppelt == 0u;
        if (sz->ereignis != 3) buch = buch && te_dl == bs->dl_quittiert + bs->dl_abgebrochen;   /* BS neu: Zähler bei 0 */
        pruefe(buch, nm, "HARQ-Buchführung: DL neu %llu = quittiert %llu + abgebrochen %llu + offen %u; UL neu %llu = "
               "zugestellt %llu + abgebrochen %llu + offen %u; jedes Blockende genau einmal in der Spur (DL %llu, zweimal "
               "%llu)", (unsigned long long)bs->dl_neu, (unsigned long long)bs->dl_quittiert,
               (unsigned long long)bs->dl_abgebrochen, bs->dl_offen, (unsigned long long)bs->ul_neu,
               (unsigned long long)bs->ul_zugestellt, (unsigned long long)bs->ul_abgebrochen, bs->ul_offen,
               (unsigned long long)te_dl, (unsigned long long)te->ende_doppelt);
    }
    /* DL: hat das UE alle Worte eines Blocks verfehlt und endet der Block an der BS trotzdem (falsche Quittung oder
     * Abbruch nach der Frist), trägt der übernächste Block wieder das NDI, das das PL kennt – es kombiniert ihn mit dem
     * alten Puffer. Das ist die Grenze des einen NDI-Bits, kein Fehler der MAC; deshalb die Schranke. */
    uint64_t muell_max = falschq + bs->dl_abgebrochen;
    if (!(sz->harq && sz->ton) || sz->qart_fest == NGM_QART_AUS + 1u)   /* die BS hält DL-Blöcke nicht: jedes verfehlte */
        for (int i = 0; i < n; i++) muell_max += w->ue[i].worte_verfehlt;   /* Wort kann den nächsten Block treffen */
    pruefe(w->komb_muell_ul == 0u && w->komb_muell_dl <= muell_max && w->rv_fehler == 0u &&
           w->ndi_fehler == 0u && u_ohne_wort == 0u && u_w5 == 0u && u_stufe == 0u, nm,
           "MAC und PL einig: kein Dekodierauftrag über Rauschen oder einem anderen Block (UL %llu; DL %llu, höchstens "
           "%llu: einer je falscher Quittung (%llu), abgebrochenem Block (%llu) und – ohne gehaltene DL-Blöcke – "
           "verfehltem Wort), RV der Sendung = RV des Worts (%llu Abweichungen), keine Wiederholung mit umgeschaltetem "
           "NDI (%llu), kein DL-Paket ohne gemerktes Wort (%llu), W5.prozess = Prozess des Worts (%llu), keine "
           "Wiederholung mit fremder Stufe (%llu)",
           (unsigned long long)w->komb_muell_ul, (unsigned long long)w->komb_muell_dl, (unsigned long long)muell_max,
           (unsigned long long)falschq, (unsigned long long)bs->dl_abgebrochen, (unsigned long long)w->rv_fehler,
           (unsigned long long)w->ndi_fehler, (unsigned long long)u_ohne_wort, (unsigned long long)u_w5,
           (unsigned long long)u_stufe);
    pruefe(falschq <= 3u * w->fa_quittung && falschq >= (uint64_t)sz->min_falschq, nm,
           "falsche Quittungen: %llu Blöcke als zugestellt gebucht, die nie ankamen (als verloren gezählt) – höchstens "
           "drei je Fehlalarm auf einem Quittungston (%llu Fehlalarme; ein gebündelter Ton quittiert bis zu drei Blöcke)%s",
           (unsigned long long)falschq, (unsigned long long)w->fa_quittung,
           sz->min_falschq ? "; das Szenario muss welche enthalten" : "");
    /* C2 Teil 2: Regeln aus den Messungen C2.1/C2.2 (C2-Naht H4, H12, H17) */
    pruefe(w->gemischt_fehler == 0u && w->neu_rv_fehler == 0u, nm,
           "Regeln aus der Messung C2.1: kein Wort mit Wiederholung und neuem Block über Stufe %u (%llu Verstöße), jeder "
           "UL-Schlitz mit RX_DESC.neu = 1 trägt rv 0 (%llu Verstöße; Neuanfänge %llu); Quittungstöne unter der Pegelprobe "
           "verworfen: %llu", w->gemischt_max, (unsigned long long)w->gemischt_fehler,   /* C3.13: die Grenze des Laufs */
           (unsigned long long)w->neu_rv_fehler, (unsigned long long)bs->ul_neuanfang,
           (unsigned long long)bs->ton_pegel_verworfen);
    if (sz->harq)                                           /* C2.13: H5 an Plan und Pufferplatz (Kopf von phy_ersatz.c) */
        pruefe(w->frist_fehler == 0u && w->send_max_fehler == 0u, nm,
               "Abbruch (H5): keine Wiederholung später als %u Unterrahmen nach der Erstsendung (%llu Verstöße), im UL nie "
               "mehr als %u Sendungen mit Signal in einen Pufferplatz (%llu Verstöße); abgebrochen DL %llu, UL %llu",
               (unsigned)NGM_HARQ_FRIST_SF, (unsigned long long)w->frist_fehler, (unsigned)NGM_HARQ_SEND_MAX,
               (unsigned long long)w->send_max_fehler, (unsigned long long)bs->dl_abgebrochen,
               (unsigned long long)bs->ul_abgebrochen);
    if (sz->stoerung)
        pruefe(w->plaene_weg >= 5u && bs->plaene_verworfen == w->plaene_weg && w->sendungen_weg >= 5u &&
               w->ul_verloren >= 5u && bs->ul_verloren == w->ul_verloren && w->neu_nach_signal >= 3u, nm,
               "Störungen: %llu Pläne ohne COMMIT (an der MAC verworfen %llu), %llu UE-Sendungen ohne COMMIT, %llu "
               "verlorene UL-Schlitze (an der MAC %llu) – je mindestens 5; Neuanfang eines Pufferplatzes nach einer "
               "Sendung mit Signal %llu-mal (mindestens 3)", (unsigned long long)w->plaene_weg,
               (unsigned long long)bs->plaene_verworfen, (unsigned long long)w->sendungen_weg,
               (unsigned long long)w->ul_verloren, (unsigned long long)bs->ul_verloren,
               (unsigned long long)w->neu_nach_signal);
    if (sz->tief_ul) {
        double anteil = bs->ul_neu ? (double)bs->ul_abgebrochen / (double)bs->ul_neu : 0.0;
        pruefe(bs->rv_idx[1] > 0u && bs->rv_idx[2] > 0u && bs->rv_idx[3] > 0u && w->ul_erst_n >= 100u &&
               w->ul_erst_f == w->ul_erst_n && anteil >= 0.03 && anteil <= 0.15 &&
               te->ende[1][TE_AB_OFFEN] > 0u && te->ende[1][TE_AB_OFFEN] <= bs->ul_abgebrochen && e->verloren > 0u &&
               e->angekommen > 0u, nm,
               "UL-Stufe %u erzwungen bei %.0f dB: alle %llu Erstsendungen falsch, Worte je RV-Index %llu/%llu/%llu/%llu "
               "(alle vier benutzt), nach vier Sendungen mit Nachweis abgebrochen %llu von %llu Blöcken (%.1f %%; Modell "
               "7,7 %%, Grenzen 3 … 15 %%), davon beim Sender ohne Ankunft beendet %llu; Rahmen angekommen %llu, mit "
               "verlorenem Block %llu", sz->stufe_fest_ul - 1u, sz->snr_lo, (unsigned long long)w->ul_erst_n,
               (unsigned long long)bs->rv_idx[0], (unsigned long long)bs->rv_idx[1], (unsigned long long)bs->rv_idx[2],
               (unsigned long long)bs->rv_idx[3], (unsigned long long)bs->ul_abgebrochen, (unsigned long long)bs->ul_neu,
               100.0 * anteil, (unsigned long long)te->ende[1][TE_AB_OFFEN], (unsigned long long)e->angekommen,
               (unsigned long long)e->verloren);
    }
    if (sz->tief_dl)
        pruefe(L->bytes_dl1 == 0u && bs->dl_abgebrochen >= 20u && te->ende[0][TE_AB_OFFEN] == bs->dl_abgebrochen &&
               te_angekommen(te, 0) > 0u && bs->anmeldungen == 1u && bs->inaktiv_entfernt == 0u && u_nie > 0u &&
               bs->ul_abgebrochen == 0u && bs->ta_befehle <= 2u, nm,
               "DL-Stufe %u erzwungen bei %.0f dB bis Unterrahmen %d: bis dahin kommt kein DL-Byte an (%llu), %llu Blöcke "
               "nach der Frist abgebrochen (in der Spur als verloren: %llu; das UE zählt %llu Blöcke, die nie richtig "
               "waren), das UE bleibt angemeldet (Anmeldungen %llu); die Stellbefehle der Zeitlage stauen sich nicht "
               "(%llu Befehle, höchstens 2; kein UL-Block abgebrochen: %llu); danach erholt sich der DL: %llu Rahmen "
               "kommen an", sz->stufe_fest_dl - 1u, sz->snr_lo, sz->dauer, (unsigned long long)L->bytes_dl1,
               (unsigned long long)bs->dl_abgebrochen, (unsigned long long)te->ende[0][TE_AB_OFFEN],
               (unsigned long long)u_nie, (unsigned long long)bs->anmeldungen, (unsigned long long)bs->ta_befehle,
               (unsigned long long)bs->ul_abgebrochen, (unsigned long long)te_angekommen(te, 0));
    if (sz->dringend)
        /* C4.11: mit der neuen Anmeldung (immer an, C3.20) kommt der Vorrang als dringende erste Abfrage */
        pruefe(bs->abfragen_dringend + bs->abfragen_erst > 0u && bs->anmeldungen == (uint64_t)n &&
               bs->inaktiv_entfernt == 0u, nm,
               "Dauerlast aus Wiederholungen: %llu dringende Abfragen, %llu dringende erste (der Vorrang kommt vor); %llu "
               "Anmeldungen für %d UE "
               "(keine Antwort zu spät, keine Anmeldung verloren), %llu Nutzer als inaktiv entfernt (Soll 0: kein Nutzer "
               "verhungert)", (unsigned long long)bs->abfragen_dringend, (unsigned long long)bs->abfragen_erst,
               (unsigned long long)bs->anmeldungen, n, (unsigned long long)bs->inaktiv_entfernt);
    if (sz->pegel)
        pruefe(falschq <= 2u && bs->ton_pegel_verworfen >= 5u && w->fa_quittung >= 50u, nm,
               "Pegelprobe (H17): %llu Fehlalarme auf Quittungstönen, %llu erkannte Quittungstöne unter der Probe verworfen "
               "(mindestens 5), %llu falsche Quittungen (höchstens 2)", (unsigned long long)w->fa_quittung,
               (unsigned long long)bs->ton_pegel_verworfen, (unsigned long long)falschq);
    pruefe(u_doppelt == w->dl_doppel && w->dl_doppel >= (uint64_t)sz->min_doppel, nm,
           "verpasste Quittungen: %llu richtige Lieferungen schon gelieferter Blöcke, die UE-MAC hat %llu als Doppel "
           "verworfen%s", (unsigned long long)w->dl_doppel, (unsigned long long)u_doppelt,
           sz->min_doppel ? "; das Szenario muss welche enthalten" : "");
    pruefe(ktu == 0u && (!sz->kein_kt || kt == 0u) && art_ungleich == 0u && ton_falsch == 0u, nm,
           "Klassen und Töne: nie KTU (%llu Unterrahmen), KT %llu%s; BS und UE haben am Ende dieselbe Quittungsart und "
           "denselben SR-Ton (%u Abweichungen), SR-Töne aus der Tafel und je Nutzer verschieden (%u Fehler)",
           (unsigned long long)ktu, (unsigned long long)kt, sz->kein_kt ? " (Soll 0)" : "", art_ungleich, ton_falsch);
    if (sz->ton && sz->ereignis != 3)
        pruefe(w->ton_pakete > 0u && bs->ton_pakete == w->ton_pakete && bs->sr_erkannt >= (uint64_t)sz->min_sr &&
               bs->sr_zuteilungen + bs->abmeldungen + bs->inaktiv_entfernt + bs->anmeld_frist + 1u >= bs->sr_erkannt, nm,
               "Tonpakete: %llu geliefert, %llu an der MAC; Anforderungen erkannt %llu (Soll mindestens %d), zugeteilt %llu "
               "(offen bleiben darf eine, dazu je entferntem Nutzer eine)",
               (unsigned long long)w->ton_pakete, (unsigned long long)bs->ton_pakete, (unsigned long long)bs->sr_erkannt,
               sz->min_sr, (unsigned long long)bs->sr_zuteilungen);
    if (sz->erst_dl)
        pruefe(w->dl_erst_n >= 500u && rd >= 0.08 && rd <= 0.12, nm,
               "äußere Schleife DL: Erstfehlerrate %.1f %% (%llu von %llu Erstsendungen am UE; Soll 10 %% ± 2 %%)",
               100.0 * rd, (unsigned long long)w->dl_erst_f, (unsigned long long)w->dl_erst_n);
    if (sz->erst_ul)
        pruefe(w->ul_erst_n >= 500u && ru >= 0.08 && ru <= 0.12, nm,
               "äußere Schleife UL: Erstfehlerrate %.1f %% (%llu von %llu Erstsendungen an der BS; Soll 10 %% ± 2 %%)",
               100.0 * ru, (unsigned long long)w->ul_erst_f, (unsigned long long)w->ul_erst_n);
    if (sz->min_kt > 0.0) {
        double anteil = (double)(L->kt_bis - L->kt_ab) / (double)((uint32_t)sz->dauer - sz->mess_ab);
        pruefe(anteil >= sz->min_kt && bs->worte_kt > 0u, nm,
               "Volllast DL in Klasse KT: %.1f %% der Unterrahmen %u … %d (Grenze %.0f %%), %llu Worte an KT, alle in SE2",
               100.0 * anteil, (unsigned)sz->mess_ab, sz->dauer, 100.0 * sz->min_kt, (unsigned long long)bs->worte_kt);
    }
    if (sz->sr_mess && !sz->frei_mess)                      /* mit freier Abfrage eigene Grenzen (c3_pruefen) */
        pruefe(te->verz_n >= 30u && verz_ms >= 20.0 && verz_ms <= 30.0, nm,
               "Anforderung per Ton: von der Ankunft eines UL-Rahmens am UE bis zum Ende seines Schlitzes im Mittel %.1f "
               "ms, höchstens %.1f ms (%llu Rahmen; Soll ≤ 30 ms, Modell PE:191 26,0 ms)", verz_ms,
               (double)te->verz_max * 68.0 / 256.0, (unsigned long long)te->verz_n);
    if (sz->max_verlust > 0.0)
        pruefe((double)e->verloren <= sz->max_verlust * (double)e->gesendet, nm,
               "Rahmen mit verlorenem Block nach der Wiederholung: %llu von %llu (%.2f %%, Grenze %.0f %%)",
               (unsigned long long)e->verloren, (unsigned long long)e->gesendet,
               e->gesendet ? 100.0 * (double)e->verloren / (double)e->gesendet : 0.0, 100.0 * sz->max_verlust);
    if (sz->zwang)
        pruefe(w->dl_erst_n > 0u && w->dl_erst_f * 10u >= w->dl_erst_n * 8u && w->dl_wdh_n > 0u &&
               w->dl_wdh_f * 2u <= w->dl_wdh_n && e->angekommen > 0u, nm,
               "erzwungene Stufe %u bei %.0f dB: Erstsendungen fallen (%llu von %llu), die Wiederholung trägt (%llu von "
               "%llu falsch), %llu Rahmen kommen an", sz->stufe_fest - 1u, sz->snr_lo, (unsigned long long)w->dl_erst_f,
               (unsigned long long)w->dl_erst_n, (unsigned long long)w->dl_wdh_f, (unsigned long long)w->dl_wdh_n,
               (unsigned long long)e->angekommen);
    if (sz->min_wdh || sz->min_wechsel || sz->min_spaet)
        pruefe(bs->dl_wdh + bs->ul_wdh >= (uint64_t)sz->min_wdh && bs->qart_wechsel_fertig >= (uint64_t)sz->min_wechsel &&
               bs->ton_spaet >= (uint64_t)sz->min_spaet, nm,
               "das Szenario enthält, was es prüfen soll: Wiederholungen %llu (mindestens %d), abgeschlossene Wechsel der "
               "Quittungsart %llu (%d), Quittungen einen Tick später %llu (%d)",
               (unsigned long long)(bs->dl_wdh + bs->ul_wdh), sz->min_wdh, (unsigned long long)bs->qart_wechsel_fertig,
               sz->min_wechsel, (unsigned long long)bs->ton_spaet, sz->min_spaet);
}

/* C3.11: Prüfpunkte eines Szenarios mit neuer Anmeldung und/oder mit einem Schalter aus der Luftprobe 3 (Kopf Teil 16;
 * Plan §5.3 Zeile C3.13) */
static void c3_pruefen(lauf *L, const szenario *sz, pe_welt *w, te_welt *te, const ngm_bs_stat *bs)
{
    const char *nm = sz->name;
    int n = sz->n_ue, erst_min = 0x7FFFFFFF;
    uint64_t u_sb = 0, u_sbf = 0, u_sbv = 0, u_ser = 0, u_gesp = 0, u_zell = 0, u_ra = 0;
    for (int i = 0; i < n; i++) {
        ngm_ue_stat us;
        ngm_ue_statistik(w->ue[i].mac, &us);
        u_sb += us.sb_gelesen;
        u_sbf += us.sb_falsch;
        u_sbv += us.sb_verloren;
        u_ser += us.ra_serien;
        u_gesp += us.ra_gesperrt;
        u_zell += us.zellwechsel;
        u_ra += us.ra_gesendet;
        if (L->erst_an[i] > 0 && L->erst_an[i] < erst_min) erst_min = L->erst_an[i];
    }
    if (sz->ra_neu) {
        printf("    C3 Anmeldung: Systemblöcke im Plan %llu (BS zählt %llu, mit ra_offen = 0 %llu), an den UE gelesen %llu, "
               "falsch %llu; RA-Fenster %llu, Bursts %llu in %llu Serien (gesperrt ohne Systemblock %llu-mal), "
               "Kollisionen %llu, Pakete Typ 12 %llu (Anfrage dekodiert %llu, Fehlakquisition %llu, mit CRC8 %llu); BS: "
               "Anfragen %llu, crc_ok = 0 %llu, Anlaufsperre %llu, Zeitvorhalt außerhalb %llu, kein Platz %llu, wiederholte "
               "Kennung %llu, neue Nutzer %llu, an der Frist entfernt %llu, erste Abfragen dringend %llu; Antwortblöcke "
               "verloren %llu\n",
               (unsigned long long)w->sb_plaene, (unsigned long long)bs->sb_gesendet, (unsigned long long)bs->sb_zu,
               (unsigned long long)u_sb, (unsigned long long)u_sbf, (unsigned long long)w->ra_fenster,
               (unsigned long long)w->ra_gesendet, (unsigned long long)u_ser, (unsigned long long)u_gesp,
               (unsigned long long)w->ra_kollision, (unsigned long long)w->ra_pakete, (unsigned long long)w->ra_erkannt,
               (unsigned long long)w->ra_falsch, (unsigned long long)w->ra_geister, (unsigned long long)bs->ra_ein,
               (unsigned long long)bs->ra_crc, (unsigned long long)bs->ra_anlauf, (unsigned long long)bs->ra_verworfen,
               (unsigned long long)bs->ra_kein_platz, (unsigned long long)bs->ra_doppelt,
               (unsigned long long)bs->anmeldungen, (unsigned long long)bs->anmeld_frist,
               (unsigned long long)bs->abfragen_erst, (unsigned long long)w->antwort_weg);
        pruefe(w->sb_feld_fehler == 0u && w->sb_plaene > 0u && (sz->ereignis == 3 || bs->sb_gesendet == w->sb_plaene) &&
               u_sb == w->sb_gelesen && u_sbf == w->sb_falsch && u_sb > 0u && u_sbf >= (uint64_t)sz->min_sb_falsch &&
               u_sbv == 0u && u_zell == 0u, nm,
               "Systemblock (N1, N2): in jedem Plan mit K mod 8 = 0 und nur dort, Felder und Ring nach der Naht (%llu "
               "Abweichungen in %llu Plänen); an den UE übernommen %llu = geliefert %llu, als falsch gezählt %llu = %llu "
               "(Soll mindestens %d), Zellwechsel %llu", (unsigned long long)w->sb_feld_fehler,
               (unsigned long long)w->sb_plaene, (unsigned long long)u_sb, (unsigned long long)w->sb_gelesen,
               (unsigned long long)u_sbf, (unsigned long long)w->sb_falsch, sz->min_sb_falsch, (unsigned long long)u_zell);
        pruefe(w->ra_ring_fehler == 0u && w->ra_ohne_sb == 0u && w->ra_in_sperre == 0u && w->ra_serie_fehler == 0u &&
               w->ra_gesendet > 0u && u_ra == w->ra_gesendet && w->wort_ring_fehler == 0u &&
               u_gesp >= (uint64_t)sz->min_gesperrt, nm,
               "RA-Burst (N3, N5 – N7): %llu Bursts – Ring, CRC8, Kennung, anlass, TIMING_ADVANCE 0 (%llu Fehler), nie ohne "
               "gültigen Systemblock mit ra_offen = 1 (%llu), nie in der Sperre der Andockschicht (%llu), eine Kennung je "
               "Serie und Abstand ≥ %u Rahmen (%llu Fehler); ohne Systemblock gesperrt %llu-mal (Soll mindestens %d); "
               "Worte mit dem Kode des Laufs (%llu Abweichungen)", (unsigned long long)w->ra_gesendet,
               (unsigned long long)w->ra_ring_fehler, (unsigned long long)w->ra_ohne_sb,
               (unsigned long long)w->ra_in_sperre, (unsigned)NGM_RA_ANTWORT_RAHMEN,
               (unsigned long long)w->ra_serie_fehler, (unsigned long long)u_gesp, sz->min_gesperrt,
               (unsigned long long)w->wort_ring_fehler);
        pruefe((sz->ereignis == 3 ||
                (bs->ra_ein == w->ra_pakete &&
                 bs->anmeldungen == (uint64_t)bs->nutzer + bs->anmeld_frist + bs->inaktiv_entfernt + bs->abmeldungen)) &&
               bs->ra_fremd == 0u && w->ra_kollision >= (uint64_t)sz->min_kollision &&
               bs->ra_doppelt >= (uint64_t)sz->min_doppelt && bs->ra_crc >= w->ra_falsch &&
               w->ra_nicht_gefangen >= (uint64_t)sz->min_nicht_gefangen, nm,
               "Anfragen (N8, N9, N12): %llu Pakete Typ 12 an der MAC (geliefert %llu); neue Nutzer %llu = noch da %u + an "
               "der Frist entfernt %llu + inaktiv %llu + abgemeldet %llu; Fenster mit mehreren Bursts %llu (Soll mindestens "
               "%d), wiederholte Kennung %llu (Soll mindestens %d), Bursts von der Sync nicht gefangen %llu (Soll mindestens "
               "%d)", (unsigned long long)bs->ra_ein,
               (unsigned long long)w->ra_pakete, (unsigned long long)bs->anmeldungen, bs->nutzer,
               (unsigned long long)bs->anmeld_frist, (unsigned long long)bs->inaktiv_entfernt,
               (unsigned long long)bs->abmeldungen, (unsigned long long)w->ra_kollision, sz->min_kollision,
               (unsigned long long)bs->ra_doppelt, sz->min_doppelt, (unsigned long long)w->ra_nicht_gefangen,
               sz->min_nicht_gefangen);
        char grenze[120];
        grenze[0] = 0;
        if (sz->max_frist > 0)
            snprintf(grenze, sizeof grenze, "; in diesem Lauf höchstens %d Fristfälle und %d Anmeldungen (%llu) für %d UE",
                     sz->max_frist, n + sz->max_frist, (unsigned long long)bs->anmeldungen, n);
        pruefe(L->frist_verletzung == 0u && bs->anmeld_frist >= (uint64_t)sz->min_geist &&
               w->ra_geister >= (uint64_t)sz->min_geist && bs->abfragen_erst >= (uint64_t)sz->min_erst &&
               (!sz->frist_null || (bs->anmeld_frist == 0u && bs->anmeldungen == (uint64_t)n)) &&
               (sz->max_frist <= 0 || (bs->anmeld_frist <= (uint64_t)sz->max_frist &&
                                       bs->anmeldungen <= (uint64_t)(n + sz->max_frist))), nm,
               "Frist (N10): kein Nutzer länger als %u Unterrahmen nach seiner Anmeldeantwort ohne richtiges UL-Paket (%llu "
               "Nutzer-Unterrahmen darüber); an der Frist entfernt %llu (Fehlakquisitionen mit CRC8 %llu, Soll mindestens "
               "%d); erste Abfragen dringend %llu (Soll mindestens %d)%s%s", (unsigned)NGM_ANMELD_FRIST_SF,
               (unsigned long long)L->frist_verletzung, (unsigned long long)bs->anmeld_frist,
               (unsigned long long)w->ra_geister, sz->min_geist, (unsigned long long)bs->abfragen_erst, sz->min_erst,
               sz->frist_null ? "; in diesem Lauf darf keiner scheitern und jedes UE meldet sich genau einmal an" : "",
               grenze);
        pruefe(w->zl_n >= (uint64_t)n && w->zl_aussen == 0u, nm,
               "Zeitlage gleich nach der Anmeldung (C3-Naht §2.5): %llu Anmeldungen, %d … %d Achtel (Soll −8 … −1), "
               "außerhalb %llu; Verteilung −8 … −1: %llu/%llu/%llu/%llu/%llu/%llu/%llu/%llu", (unsigned long long)w->zl_n,
               w->zl_min, w->zl_max, (unsigned long long)w->zl_aussen, (unsigned long long)w->zl_hist[0],
               (unsigned long long)w->zl_hist[1], (unsigned long long)w->zl_hist[2], (unsigned long long)w->zl_hist[3],
               (unsigned long long)w->zl_hist[4], (unsigned long long)w->zl_hist[5], (unsigned long long)w->zl_hist[6],
               (unsigned long long)w->zl_hist[7]);
        if (sz->anlauf)
            pruefe(erst_min > (int)sz->anlauf && bs->ra_anlauf == 0u && bs->sb_zu + 1u >= (uint64_t)(sz->anlauf / 8u), nm,
                   "Sperre (N3): Anlaufsperre der BS %u Unterrahmen, ra_sperre der Andockschicht bis %u – erste Anmeldung "
                   "in Unterrahmen %d, %llu Systemblöcke mit ra_offen = 0, keine Anfrage in der Sperre (%llu)",
                   (unsigned)sz->anlauf, (unsigned)sz->ra_sperre_bis, erst_min, (unsigned long long)bs->sb_zu,
                   (unsigned long long)bs->ra_anlauf);
        if (sz->ereignis == 3)
            pruefe(bs->ra_anlauf == 0u && u_gesp > 0u, nm,
                   "BS neu gestartet: in ihrer Anlaufsperre kommt keine Anfrage an (%llu) – die UE warten auf einen "
                   "Systemblock mit ra_offen = 1 (gesperrt %llu-mal)", (unsigned long long)bs->ra_anlauf,
                   (unsigned long long)u_gesp);
    }
    if (sz->abfrage_frei) {
        double verz_ms = te->verz_n ? (double)te->verz_summe / (double)te->verz_n * 68.0 / 256.0 : 0.0;
        pruefe(L->frei_zuviel == 0u && (sz->frei_grenze || bs->abfragen_frei > 0u), nm,
               "freie Abfrage (Luftprobe 3, Befund 4) bis %u Nutzer: %llu vergeben, davon %llu mit mehr Nutzern (Soll 0)",
               sz->abfrage_frei, (unsigned long long)bs->abfragen_frei, (unsigned long long)L->frei_zuviel);
        if (sz->frei_mess)
            pruefe(te->verz_n >= 30u && verz_ms >= 15.0 && verz_ms <= 24.0, nm,
                   "freie Abfrage: von der Ankunft eines UL-Rahmens am UE bis zum Ende seines Schlitzes im Mittel %.1f ms, "
                   "höchstens %.1f ms (%llu Rahmen; Rechnung 20,1 ms, Grenze 15 … 24 ms; über den Ton allein 27,5 ms)",
                   verz_ms, (double)te->verz_max * 68.0 / 256.0, (unsigned long long)te->verz_n);
    }
    if (sz->leer)
        pruefe(bs->ul_ohne_signal >= 100u && bs->ul_leer_frist >= 100u && bs->ul_abgebrochen <= 2u &&
               bs->ul_leer_abbruch == 0u, nm,
               "UL-Schlitze ohne Signal (Luftprobe 3, Befund 6) mit ul_leer_max = %u: %llu Schlitze ohne Signal, %llu-mal "
               "die Frist H5 verlängert, abgebrochen %llu UL-Blöcke (Grenze 2), davon an der eigenen Grenze %llu",
               sz->ul_leer_max, (unsigned long long)bs->ul_ohne_signal, (unsigned long long)bs->ul_leer_frist,
               (unsigned long long)bs->ul_abgebrochen, (unsigned long long)bs->ul_leer_abbruch);
    if (sz->leer_grenze)
        pruefe(bs->ul_leer_abbruch >= 10u && bs->ul_abgebrochen >= bs->ul_leer_abbruch, nm,
               "UL-Schlitze ohne Signal mit der engen Grenze ul_leer_max = %u: %llu Blöcke nach %u Sendungen ohne Signal "
               "abgebrochen (Soll mindestens 10), abgebrochen insgesamt %llu", sz->ul_leer_max,
               (unsigned long long)bs->ul_leer_abbruch, sz->ul_leer_max + 1u, (unsigned long long)bs->ul_abgebrochen);
    if (sz->gemischt)
        pruefe(bs->worte_gemischt_hoch > 0u && w->gemischt_fehler == 0u, nm,
               "gemischtes Wort über Stufe %u (Luftprobe 3, Befund 3) bis Stufe %u: %llu Worte mit Wiederholung und neuem "
               "Block, Worte nur aus Wiederholungen %llu von %llu DL- und UL-Worten", (unsigned)NGM_GEMISCHT_MAX_STUFE,
               sz->wdh_gemischt - 1u, (unsigned long long)bs->worte_gemischt_hoch, (unsigned long long)bs->worte_wdh,
               (unsigned long long)(bs->worte_dl + bs->worte_ul));
    if (sz->tontafel) {                                     /* C3-Nachtrag (A2; Kopf über der Tafel SZ3) */
        unsigned zahl = 0, mit_ton = 0, aus_folge = 0, doppelt = 0, k4 = 0;
        uint64_t vergeben = 0;
        (void)ngm_tafel_sr_folge(sz->tontafel, &zahl);
        for (unsigned idx = 0; idx < NGM_NUTZER_MAX; idx++) {
            unsigned ton = 0;
            if (ngm_bs_nutzer_c2(w->bs, idx, NULL, NULL, &ton, NULL) != 0 || ton == 0u) continue;
            const int k = ngm_tafel_ton_traeger_t(sz->tontafel, ton);
            mit_ton++;
            if (!ngm_tafel_sr_frei_t(sz->tontafel, ton)) aus_folge++;
            if (ton < 64u && ((vergeben >> ton) & 1u)) doppelt++;
            if (ton < 64u) vergeben |= (uint64_t)1 << ton;
            if (k == 4 || k == -4) k4++;
        }
        const unsigned soll = bs->nutzer < zahl ? bs->nutzer : zahl;
        pruefe(mit_ton == soll && mit_ton >= (unsigned)sz->min_mit_ton && aus_folge == 0u && doppelt == 0u &&
               (mit_ton < zahl || k4 == 2u), nm,
               "Tontafel %u (C3-Naht A2): %u von %u Nutzern mit SR-Ton (Soll min(Nutzer, %u) = %u, mindestens %d), Töne "
               "außerhalb der Vergabefolge der Tafel %u, doppelt %u; auf k = ±4 (Töne 28, 29 am Ende der Folge) %u",
               sz->tontafel, mit_ton, bs->nutzer, zahl, soll, sz->min_mit_ton, aus_folge, doppelt, k4);
    }
}

/* Lauf: dauer Unterrahmen mit Verkehr, dann Auslauf ohne neuen Verkehr, bis kein Rahmen mehr unterwegs ist */
static uint32_t fahren(pe_welt *w, te_welt *te, uint32_t dauer)
{
    uint32_t K = 0, nachlauf = 0;
    for (; K < dauer + AUSLAUF_MIN; K++) pe_unterrahmen(w, K);
    for (; K < dauer + AUSLAUF_MAX; K++) {
        if ((K - dauer) % 25u == 0u) {
            te_ergebnis e;
            te_auswerten(te, &e);
            /* C2.13: ein Rahmen, dessen Blöcke alle da sind, kann noch hinter einer Lücke in der Ablage der Umordnung
             * liegen (H11: bis 14 Unterrahmen) – dann noch höchstens 50 Unterrahmen weiter. Gefunden mit dem Mutanten
             * c2_pegelprobe_aus: eine falsche Quittung kurz vor dem Ende ließ zwei Rahmen als "fehlt" zurück. */
            if (e.unterwegs == 0u && (e.fehlt == 0u || nachlauf >= 50u)) break;
            if (e.unterwegs == 0u) nachlauf += 25u;
        }
        pe_unterrahmen(w, K);
    }
    return K - dauer;
}

static void hp_fall_c2(const char *text, const ngm_plan *p, const ngm_plan *vor, const ngm_plan *vor2, unsigned qart_a,
                       int erwartet);                       /* Teil 10, unten */

/* C4b: Prüfpunkte der Sondierung und des Formats G (Kopf Teil 18) */
static void c4b_pruefen(const szenario *sz, pe_welt *w, const ngm_bs_stat *bs)
{
    const char *nm = sz->name;
    int n = w->n_ue;
    uint64_t sf = 0, gut = 0, gut4 = 0, ks = 0, s_ue = 0, s_pl = 0, gw_e = 0, gw_f = 0, m_tr = 0, m_fr = 0, ohne_sb = 0;
    double ab_max = 0.0;
    int im_soll = 0;
    for (int i = 0; i < n; i++) {
        const pe_ue *u = &w->ue[i];
        ngm_ue_stat us;
        ngm_ue_statistik(u->mac, &us);
        sf += u->zl_sf;
        gut += u->zl_gut;
        gut4 += u->zl_gut4;
        ks += u->worte_ks;
        s_pl += u->sond_gesendet;
        s_ue += us.sond_gesendet;
        gw_e += u->gw_eigen;
        gw_f += u->gw_fremd;
        m_tr += us.gw_treffer;
        m_fr += us.gw_fremd;
        ohne_sb += us.sond_ohne_sb;
        double snr = pe_snr(u, (uint32_t)sz->dauer - 1u, 32, 1) - 0.25 * (double)u->pegel4_ist;
        double ab = snr - (double)sz->ul_snr_soll;
        if (fabs(ab) <= 1.5) im_soll++;
        if (fabs(ab) > ab_max) ab_max = fabs(ab);
    }
    double anteil = sf ? (double)gut / (double)sf : 0.0, anteil4 = sf ? (double)gut4 / (double)sf : 0.0;
    double gehoert = bs->sond_erwartet ? (double)bs->sond_gehoert / (double)bs->sond_erwartet : 0.0;
    printf("    C4b: Sondierungen erwartet %llu, Pakete Typ 9 %llu (ohne Sender %llu), gehört %llu, stumm %llu, unerwartet %llu; "
           "UE: gesetzt %llu (MAC) / gesendet %llu (PL), ohne Systemblock %llu; Konfigurations-Elemente %llu; Format G: Worte "
           "%llu, Zeitlageschritte %llu, Leistungsschritte %llu, Treffer eigen %llu/%llu, fremd %llu/%llu (MAC/Ersatz); "
           "Stellbefehle in 1/8 %llu, Feld F %llu, Elemente %llu\n",
           (unsigned long long)bs->sond_erwartet, (unsigned long long)w->sond_pakete, (unsigned long long)w->sond_leer,
           (unsigned long long)bs->sond_gehoert, (unsigned long long)bs->sond_stumm, (unsigned long long)bs->sond_unerwartet,
           (unsigned long long)s_ue, (unsigned long long)s_pl, (unsigned long long)ohne_sb, (unsigned long long)bs->konfig_c4,
           (unsigned long long)bs->gw_gesendet, (unsigned long long)bs->gw_ta, (unsigned long long)bs->gw_tpc,
           (unsigned long long)m_tr, (unsigned long long)gw_e, (unsigned long long)m_fr, (unsigned long long)gw_f,
           (unsigned long long)bs->ta_befehle8, (unsigned long long)bs->tpc_schritte, (unsigned long long)bs->pegel_elemente);
    pruefe(bs->sond_erwartet >= 100u && gehoert >= 0.95 && w->sond_ohne_plan == 0u && w->sond_fremd == 0u &&
           w->sond_kollision == 0u && s_ue == s_pl, nm,
           "Sondierung (P = %u): %llu erwartet, %.1f %% gehört (Grenze 95 %%), ohne Planeintrag %llu, fremder Sender %llu, "
           "doppelt %llu; gesetzt %llu = gesendet %llu", sz->sond_periode, (unsigned long long)bs->sond_erwartet,
           100.0 * gehoert, (unsigned long long)w->sond_ohne_plan, (unsigned long long)w->sond_fremd,
           (unsigned long long)w->sond_kollision, (unsigned long long)s_ue, (unsigned long long)s_pl);
    pruefe(ks == 0u && bs->anmeldungen == (uint64_t)n && bs->inaktiv_entfernt == 0u, nm,
           "Klasse KS: %llu Worte an ein UE nach seiner Sondierung; UE ohne Verkehr bleiben angemeldet (%llu Anmeldungen für "
           "%d UE, inaktiv entfernt %llu)", (unsigned long long)ks, (unsigned long long)bs->anmeldungen, n,
           (unsigned long long)bs->inaktiv_entfernt);
    pruefe(sf > 0u && anteil4 >= 0.95 && im_soll == n, nm,
           "geführt (Drift %.5f Abtastwerte je Unterrahmen): wahre Zeitlage in %.1f %% von %llu UL-Unterrahmen im Soll ± 4/8 "
           "(Grenze 95 %%; ± 2/8: %.1f %%), UL-SNR am Laufende bei %d von %d UE im Soll %d ± 1,5 dB (größte Abweichung "
           "%.2f dB)", sz->drift, 100.0 * anteil4, (unsigned long long)sf, 100.0 * anteil, im_soll, n, sz->ul_snr_soll, ab_max);
    if (sz->c4 == 5)
        pruefe(bs->gw_gesendet > 0u && bs->gw_ta > 0u && bs->gw_tpc > 0u && m_tr == gw_e && m_tr > 0u && m_fr == gw_f &&
               gw_f > 0u, nm,
               "Format G: %llu Worte, %llu Zeitlage- und %llu Leistungsschritte; Treffer der eigenen Gruppe %llu von %llu "
               "angenommen, der fremden %llu von %llu verworfen", (unsigned long long)bs->gw_gesendet,
               (unsigned long long)bs->gw_ta, (unsigned long long)bs->gw_tpc, (unsigned long long)m_tr,
               (unsigned long long)gw_e, (unsigned long long)m_fr, (unsigned long long)gw_f);
}

/* C4b: Einzelprüfungen Format G, Sondierplan, Konfigurations-Element, Prüfer (Kopf Teil 18) */
static void teil_c4b_einzeln(void)
{
    printf("18b C4b einzeln: Format G, Sondierplan, Konfigurations-Element mit g_gilt, Prüfer (Klasse KS, Format G)\n");
    ngm_gw g, h;
    for (unsigned i = 0; i < NGM_GRUPPE_PLAETZE; i++) {
        g.tpc[i] = 1u;
        g.ta[i] = 0;
    }
    uint32_t nichts = ngm_gw_pack(&g);
    g.tpc[0] = 3u; g.ta[0] = -4;
    g.tpc[1] = 0u; g.ta[1] = 3;
    g.tpc[2] = 2u; g.ta[2] = -1;
    g.tpc[3] = 1u; g.ta[3] = 9;                              /* wird auf +3 begrenzt */
    ngm_gw_unpack(ngm_gw_pack(&g), &h);
    int rund = 1;
    for (unsigned i = 0; i < 3u; i++) rund &= h.tpc[i] == g.tpc[i] && h.ta[i] == g.ta[i];
    pruefe(nichts == NGM_GW_NICHTS && rund && h.ta[3] == 3 && ((ngm_gw_pack(&g) >> 15) & 31u) == 0x1Cu, "c4b",
           "Format G: ohne Befehl 0x%05x (Naht 0x42108), Plätze hin und zurück, ta begrenzt, Platz 0 in n[19:15] = {11, 100}",
           (unsigned)nichts);
    pruefe(ngm_gruppe_kennung(0) == 0xFFF0u && ngm_gruppe_kennung(13) == 0xFFFDu && ngm_gruppe_kennung(14) == 0u, "c4b",
           "Gruppenkennung 0xFFF0 + g, g = 0 … 13; 14 hat keine");
    unsigned n64 = 0;
    for (unsigned k = 0; k < NGM_K_BS_UMLAUF; k++) n64 += (unsigned)ngm_sond_faellig(k, 64u, 5u);
    pruefe(n64 == 32u && ngm_sond_faellig(13u, 8u, 5u) && !ngm_sond_faellig(13u, 8u, 4u) && !ngm_sond_faellig(0u, 3u, 0u) &&
           !ngm_sond_faellig(0u, 0u, 0u) && !ngm_sond_faellig(64u, 128u, 64u) && !ngm_sond_faellig(9u, 8u, 9u) &&
           ngm_sond_faellig(7u, 1u, 0u), "c4b",
           "Sondierplan: P = 64, V = 5 trifft %u von 2048 K_BS (32); P keine Zweierpotenz 1 … 64 oder V >= P: nie", n64);
    ngm_se_konfig k, l;
    uint8_t d4[4];
    memset(&k, 0, sizeof k);
    memset(&l, 0, sizeof l);
    k.quittungsart = 2u; k.sr_ton = 8u; k.sond_periode = 64u; k.sond_versatz = 63u; k.gruppe = 13u; k.gruppe_platz = 3u;
    k.g_gilt = 1u;
    ngm_se_konfig_packen(&k, d4);
    ngm_se_konfig_lesen(d4, &l);
    pruefe(memcmp(&k, &l, sizeof k) == 0 && (d4[3] & 3u) == 1u, "c4b", "Konfiguration mit g_gilt in Bit [0] hin und zurück");
    /* Prüfer: A (Nutzer 3) sondiert in UL K − 1 – ein Wort an A in K ist Klasse KS; Format G für Gruppe 0 mit Befehl auf
     * Platz 3 braucht A wie ein eigenes Wort */
    ngm_plan p, v, v2;
    hp_leer(&v2, 15);
    hp_leer(&v, 16);
    v.sond_gueltig = 1;
    v.sond_nutzer = 3;
    hp_leer(&p, 17);
    hp_wort(&p, 0, 0, EK_A, 0, 1, 5);
    hp_dl(&p, 0, EK_A, 5);
    hp_fall_c2("A sondiert in UL K − 1: DL-Wort an A in SE0", &p, &v, &v2, NGM_QART_E, HD_KLASSE);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, EK_B, 0, 2, 5);
    hp_dl(&p, 1, EK_B, 5);
    hp_fall_c2("A sondiert in UL K − 1: Wort nur an B", &p, &v, &v2, NGM_QART_E, -1);
    {
        ngm_gw gg;
        for (unsigned i = 0; i < NGM_GRUPPE_PLAETZE; i++) { gg.tpc[i] = 1u; gg.ta[i] = 0; }
        gg.tpc[3] = 2u;
        hp_leer(&p, 17);
        p.sw[0].gueltig = 1;
        p.sw[0].kand = NGM_KAND_SE1;
        p.sw[0].kennung = ngm_gruppe_kennung(0);
        p.sw[0].nutz = ngm_gw_pack(&gg);
        hp_fall_c2("Format G an Gruppe 0 (Befehl für A) nach Sondierung von A", &p, &v, &v2, NGM_QART_E, HD_KLASSE);
        hp_leer(&v, 16);
        hp_fall_c2("Format G an Gruppe 0 ohne Sondierung: keine Schlitze, Kennung bekannt", &p, &v, &v2, NGM_QART_E, -1);
    }
}

/* C4c (Kopf Teil 18c): Stellbefehle der BS in c4_raster_aus, -1 = in diesem Lauf noch nicht gelaufen */
static long long g_raster_aus_befehle = -1;

/* C4.12: Prüfpunkte der Nachführung (Kopf Teil 18; Plan einbau_plan_c.md Zeile C4.12) */
static void c4_pruefen(const szenario *sz, pe_welt *w, const ngm_bs_stat *bs)
{
    const char *nm = sz->name;
    int n = w->n_ue;
    if (sz->c4 == 13 || sz->c4 == 14) {                     /* C4m (Kopf Teil 18g) */
        int an = 0, im_soll = 0, am_rand = 0;
        uint64_t leise_mac = 0;
        double ab_max = 0.0;
        for (int i = 0; i < n; i++) {
            const pe_ue *u = &w->ue[i];
            ngm_ue_stat us;
            ngm_ue_statistik(u->mac, &us);
            leise_mac += us.ra_leise;
            if (!angemeldet(w, i)) continue;
            an++;
            double ab = pe_snr(u, (uint32_t)sz->dauer - 1u, 32, 1) - 0.25 * (double)u->pegel4_ist - (double)sz->ul_snr_soll;
            if (fabs(ab) <= 1.5) im_soll++;
            else if (u->pegel4_ist == 0 && ab < 0.0) am_rand++;
            else if (fabs(ab) > ab_max) ab_max = fabs(ab);
        }
        printf("    C4m %s: Anfragen leise %llu (MAC %llu), voll %llu, übersteuert %llu, nicht gefangen %llu; Anmeldungen %llu, "
               "davon aus leiser Anfrage %llu; Fehler der Leistung %llu\n", nm, (unsigned long long)w->ra_leise_bursts,
               (unsigned long long)leise_mac, (unsigned long long)w->ra_laut_bursts, (unsigned long long)w->ra_uebersteuert,
               (unsigned long long)w->ra_nicht_gefangen, (unsigned long long)bs->anmeldungen, (unsigned long long)bs->ra_leise,
               (unsigned long long)w->ra_pegel_fehler);
        pruefe(an == n && w->ra_pegel_fehler == 0u && w->ra_leise_bursts == leise_mac && w->ra_leise_bursts >= (uint64_t)n, nm,
               "leiser Beginn (Strecke %.0f … %.0f dB, Empfänger übersteuert über %.0f dB): %d von %d UE angemeldet; jede "
               "Anfrage mit 0 oder %u dB Dämpfung, mindestens einen Rahmen vorher gestellt (%llu Fehler); leise %llu = "
               "Zähler der MAC %llu", sz->snr_lo, sz->snr_hi, sz->ra_ueber, an, n, NGM_RA_LEISE_DB,
               (unsigned long long)w->ra_pegel_fehler, (unsigned long long)w->ra_leise_bursts, (unsigned long long)leise_mac);
        if (sz->c4 == 13)
            pruefe(bs->ra_leise == bs->anmeldungen && bs->anmeldungen >= (uint64_t)n, nm,
                   "nahe UE: jede der %llu Anmeldungen kommt aus einer leisen Anfrage (%llu); mit voller Leistung "
                   "übersteuert %llu", (unsigned long long)bs->anmeldungen, (unsigned long long)bs->ra_leise,
                   (unsigned long long)w->ra_uebersteuert);
        else
            pruefe(bs->anmeldungen >= (uint64_t)n && bs->ra_leise < bs->anmeldungen && w->ra_laut_bursts >= 1u &&
                   w->ra_uebersteuert == 0u, nm,
                   "ferne UE: %llu Anmeldungen, davon %llu aus leiser Anfrage (die schwachen brauchen die volle Leistung); "
                   "volle Anfragen %llu, übersteuert %llu", (unsigned long long)bs->anmeldungen,
                   (unsigned long long)bs->ra_leise, (unsigned long long)w->ra_laut_bursts,
                   (unsigned long long)w->ra_uebersteuert);
        pruefe(im_soll + am_rand == n && im_soll > 0, nm,
               "UL-SNR am Laufende: %d von %d UE im Soll %d ± 1,5 dB, %d mit voller Leistung darunter; größte Abweichung der "
               "übrigen %.2f dB", im_soll, n, sz->ul_snr_soll, am_rand, ab_max);
        return;
    }
    if (sz->c4 == 11 || sz->c4 == 12) {                     /* C4g (Kopf Teil 18f) */
        uint64_t sf = 0, gut = 0;
        for (int i = 0; i < n; i++) {
            sf += w->ue[i].abl_sf;
            gut += w->ue[i].abl_gut;
        }
        double anteil = sf ? (double)gut / (double)sf : 0.0;
        uint64_t lo = sz->c4 == 11 ? (uint64_t)n : 0u, hi = sz->c4 == 11 ? 3u * (uint64_t)n : (uint64_t)n;
        pruefe(sf > 0u && anteil >= 0.95 && bs->freq_befehle >= lo && bs->freq_befehle <= hi, nm,
               "UL-Ablage ± %.0f Hz, je Paket mit 25 Hz Streuung gemessen: %llu Frequenzschritte der BS für %d UE (Soll %llu … "
               "%llu); wahre Ablage ab mess_ab in %.1f %% von %llu UL-Paketen im Betrag höchstens 30 Hz (Grenze 95 %%)",
               sz->abl_hz, (unsigned long long)bs->freq_befehle, n, (unsigned long long)lo, (unsigned long long)hi,
               100.0 * anteil, (unsigned long long)sf);
        printf("    C4g %s: Summe der Frequenzschritte am UE %d / %d Hz (Ablage %+.0f / %+.0f Hz)\n", nm, w->ue[0].lo_kum,
               n > 1 ? w->ue[1].lo_kum : 0, w->ue[0].abl_hz, n > 1 ? w->ue[1].abl_hz : 0.0);
        return;
    }
    if (sz->c4 == 9 || sz->c4 == 10) {                      /* C4f (Kopf Teil 18e) */
        uint64_t sf = 0, gut = 0, spr = 0, aus = 0, pl = 0, blind = 0, vor = 0;
        for (int i = 0; i < n; i++) {
            ngm_ue_stat us;
            ngm_ue_statistik(w->ue[i].mac, &us);
            sf += w->ue[i].zl_sf;
            gut += w->ue[i].zl_gut;
            spr += us.ta_dl_spruenge;
            aus += us.ta_dl_ausreisser;
            pl += us.ta_dl_pl;
            blind += us.ta_dl_blind;
            vor += us.ta_dl_pl_vor;
        }
        double anteil = sf ? (double)gut / (double)sf : 0.0;
        if (sz->c4 == 9) {
            printf("    C4f %s: SREF-Zeitlage mit Rauschen 3 × ± %d/8, ohne Meldung des PL; wahre Zeitlage in %.1f %% von %llu "
                   "UL-Unterrahmen im Soll ± 2/8; Sprünge %llu, verworfen %llu; Stellbefehle der BS in 1/8 %llu\n", nm,
                   sz->raster_rausch, 100.0 * anteil, (unsigned long long)sf, (unsigned long long)spr,
                   (unsigned long long)aus, (unsigned long long)bs->ta_befehle8);
            return;
        }
        pruefe(sf > 0u && anteil >= 0.95 && pl > 0u && spr == pl, nm,
               "SREF-Zeitlage mit Rauschen 3 × ± %d/8, Rasterschritt aus dem PL (%s): wahre Zeitlage in %.1f %% von %llu angemeldeten "
               "UL-Unterrahmen im Soll ± 2/8 (Grenze 95 %%); gemeldet %llu, übernommen %llu (in der SREF nicht %llu, davor %llu), verworfen %llu; "
               "Stellbefehle der BS in 1/8 %llu", sz->raster_rausch, sz->raster_pl == 2 ? "ein Paket später" : "im selben Paket",
               100.0 * anteil, (unsigned long long)sf, (unsigned long long)pl, (unsigned long long)spr,
               (unsigned long long)blind, (unsigned long long)vor, (unsigned long long)aus, (unsigned long long)bs->ta_befehle8);
        return;
    }
    if (sz->c4 == 6 || sz->c4 == 7) {                       /* C4c (Kopf Teil 18c) */
        uint64_t sf = 0, gut = 0, spr = 0, aus = 0, ein = 0;
        for (int i = 0; i < n; i++) {
            ngm_ue_stat us;
            ngm_ue_statistik(w->ue[i].mac, &us);
            sf += w->ue[i].zl_sf;
            gut += w->ue[i].zl_gut;
            spr += us.ta_dl_spruenge;
            aus += us.ta_dl_ausreisser;
            ein += w->ue[i].raster_ausreisser;
        }
        double anteil = sf ? (double)gut / (double)sf : 0.0;
        printf("    C4c %s: ta_dl %d, Raster 1/%.0f je Unterrahmen; wahre Zeitlage in %.1f %% von %llu UL-Unterrahmen im Soll "
               "± 2/8; Stellbefehle der BS in 1/8 %llu; Sprünge %llu, verworfen %llu (Ausreißer geliefert %llu)\n", nm, sz->ta_dl,
               1.0 / sz->raster, 100.0 * anteil, (unsigned long long)sf, (unsigned long long)bs->ta_befehle8,
               (unsigned long long)spr, (unsigned long long)aus, (unsigned long long)ein);
        if (sz->c4 == 7) {
            g_raster_aus_befehle = (long long)bs->ta_befehle8;
            return;
        }
        int weniger = g_raster_aus_befehle < 0 || sz->ul_last >= 0 ||
                      2ULL * bs->ta_befehle8 <= (unsigned long long)g_raster_aus_befehle;
        char vgl[96] = "";
        if (sz->ul_last < 0 && g_raster_aus_befehle >= 0)
            snprintf(vgl, sizeof vgl, "; Stellbefehle %llu, ohne Ausgleich %lld (Grenze die Hälfte)",
                     (unsigned long long)bs->ta_befehle8, g_raster_aus_befehle);
        pruefe(sf > 0u && anteil >= 0.95 && weniger && spr > 0u, nm,
               "Raster des UE (Bruchteil-Drift 1/%.0f, Sprung je Rahmen, Ausreißer −14) mit ta_dl %d: wahre Zeitlage in %.1f %% "
               "von %llu angemeldeten UL-Unterrahmen im Soll ± 2/8 (Grenze 95 %%); Sprünge erkannt %llu%s", 1.0 / sz->raster,
               sz->ta_dl, 100.0 * anteil, (unsigned long long)sf, (unsigned long long)spr, vgl);
        return;
    }
    if (sz->c4 == 8) {                                      /* C4e (Kopf Teil 18d) */
        uint64_t sf = 0, gut = 0, weit = 0;
        for (int i = 0; i < n; i++) {
            sf += w->ue[i].zl_sf;
            gut += w->ue[i].zl_gut;
            weit += w->ue[i].zl_weit;
        }
        double anteil = sf ? (double)gut / (double)sf : 0.0;
        pruefe(sf > 0u && weit == 0u && anteil >= 0.95, nm,
               "Ausflüge des UL-Rasters (±8/8 oder ±14/8 für zwei Unterrahmen, im Mittel alle %u): außerhalb davon %llu "
               "UL-Unterrahmen weiter als 6/8 vom Soll (Grenze 0), wahre Zeitlage in %.1f %% von %llu im Soll ± 2/8 (Grenze 95 %%); %llu "
               "Stellbefehle in 1/8", 2u * sz->ausflug, (unsigned long long)weit, 100.0 * anteil, (unsigned long long)sf,
               (unsigned long long)bs->ta_befehle8);
    }
    if (sz->c4 == 1) {
        uint64_t sf = 0, gut = 0;
        for (int i = 0; i < n; i++) {
            sf += w->ue[i].zl_sf;
            gut += w->ue[i].zl_gut;
        }
        double anteil = sf ? (double)gut / (double)sf : 0.0;
        pruefe(sf > 0u && anteil >= 0.95, nm,
               "Zeitlage im Betrieb (Drift %.5f Abtastwerte je Unterrahmen, Sprung der Epoche um %d/8 in Unterrahmen %u): "
               "in %.1f %% von %llu angemeldeten UL-Unterrahmen im Soll ± 2/8 (Grenze 95 %%); %llu Stellbefehle in 1/8",
               sz->drift, sz->sprung8, (unsigned)sz->sprung_sfz, 100.0 * anteil, (unsigned long long)sf,
               (unsigned long long)bs->ta_befehle8);
    } else if (sz->c4 == 2) {
        pruefe(w->zl_n >= (uint64_t)n && w->zl_min >= NGM_TAU_SOLL - 1 && w->zl_max <= NGM_TAU_SOLL + 1, nm,
               "Laufzeiten %.1f … %.1f Abtastwerte (%.0f … %.0f Achtel): Zeitlage gleich nach %llu Anmeldungen %d … %d "
               "Achtel (Grenze Soll ± 1/8 = %d … %d)", sz->laufzeit, sz->laufzeit_bis, 8.0 * sz->laufzeit,
               8.0 * sz->laufzeit_bis, (unsigned long long)w->zl_n, w->zl_min, w->zl_max, NGM_TAU_SOLL - 1,
               NGM_TAU_SOLL + 1);
    } else if (sz->c4 == 3) {
        int gut = 0, anschlag = 0, an = 0;
        double ab_max = 0.0;
        for (int i = 0; i < n; i++) {
            const pe_ue *u = &w->ue[i];
            double snr = pe_snr(u, (uint32_t)sz->dauer - 1u, 32, 1) - 0.25 * (double)u->pegel4_ist;
            double ab = snr - (double)sz->ul_snr_soll;
            int am_rand = (u->pegel4_ist == 0 && ab < 0.0) || u->pegel4_ist >= NGM_PEGEL_MAX;
            if (fabs(ab) <= 1.5) gut++;
            else if (am_rand) anschlag++;
            else if (fabs(ab) > ab_max) ab_max = fabs(ab);
            if (u->pegel4_ist > 0) an++;
        }
        pruefe(gut + anschlag == n && gut > 0, nm,
               "UL-SNR am Laufende (Strecke %.0f … %.0f dB, Soll %d dB): %d UE im Soll ± 1,5 dB, %d mit Dämpfung am "
               "Anschlag, %d gedämpft; größte Abweichung der übrigen %.2f dB; %llu Schritte über Feld F, %llu Elemente",
               sz->snr_lo, sz->snr_hi, sz->ul_snr_soll, gut, anschlag, an, ab_max,
               (unsigned long long)bs->tpc_schritte, (unsigned long long)bs->pegel_elemente);
    } else if (sz->c4 == 4 || sz->c4 == 5) {
        c4b_pruefen(sz, w, bs);
    }
}

static void szenario_lauf(const char *teil, const szenario *sz, uint64_t saat, kennung_lauf *kl)
{
    static te_welt te;
    pe_welt *w = &g_w;
    lauf *L = &g_l;
    const char *nm = sz->name;
    int n = sz->n_ue;
    printf("%s Szenario %s: %d UE, %d Unterrahmen\n", teil, nm, n, sz->dauer);
    if (aufbauen(L, w, &te, sz, saat, (uint32_t)sz->dauer + AUSLAUF_MAX) != 0) {
        pruefe(0, nm, "Aufbau des Prüfstands");
        te_frei(&te);
        return;
    }
    uint32_t aus = fahren(w, &te, (uint32_t)sz->dauer);

    te_ergebnis e;
    ngm_bs_stat bs;
    te_auswerten(&te, &e);
    ngm_bs_statistik(w->bs, &bs);
    unsigned angem = 0;
    uint64_t dl_gut = 0, ul_gut = 0, w_ok = 0, w_verf = 0, w_unl = 0, hd_verl = 0, tau_n = 0, tau_f = 0;
    uint64_t k0 = 0, ku = 0, wk0 = 0, wku = 0, kt = 0, ktu = 0;
    int jeder = 1;
    for (int i = 0; i < n; i++) {
        const pe_ue *u = &w->ue[i];
        angem += angemeldet(w, i) ? 1u : 0u;
        dl_gut += u->dl_gut;
        ul_gut += u->ul_gut;
        w_ok += u->worte_ok;
        w_verf += u->worte_verfehlt;
        w_unl += u->worte_unlesbar;
        hd_verl += u->dl_hd_verloren;
        tau_n += u->tau_n;
        tau_f += u->tau_fenster;
        k0 += u->sf_k0;
        ku += u->sf_ku;
        wk0 += u->worte_k0;
        wku += u->worte_ku;
        kt += u->sf_kt;
        ktu += u->sf_ktu;
        if (te_angekommen(&te, i) == 0u || te_angekommen(&te, n + i) == 0u) jeder = 0;
    }
    double T = (double)sz->dauer, Tm = (double)((uint32_t)sz->dauer - sz->mess_ab) * SF_S;
    kl->dl_bps = (double)(L->bytes_dl1 - L->bytes_dl0) / Tm;
    kl->ul_bps = (double)(L->bytes_ul1 - L->bytes_ul0) / Tm;
    kl->dl_slots = (double)(L->slot_dl1 - L->slot_dl0) / Tm;
    kl->ul_slots = (double)(L->slot_ul1 - L->slot_ul0) / Tm;
    kl->sf_k0 = k0;
    kl->sf_ku = ku;
    kl->worte_ok = w_ok;
    kl->worte_verf = w_verf;
    kl->ul_ohne_signal = bs.ul_ohne_signal;
    kl->plan_n = w->plan_n;
    kl->plan_mittel_us = w->plan_n ? w->plan_ns_summe / (double)w->plan_n / 1000.0 : 0.0;
    kl->plan_max_us = w->plan_ns_max / 1000.0;
    printf("    Rahmen: gesendet %llu, abgewiesen %llu, angekommen %llu, mit verlorenem Block %llu, aus der Schlange "
           "verworfen %llu, unterwegs %llu, über Rundsendung %llu; Rundsendung %llu gesendet, %llu Ankünfte; Auslauf %u "
           "Unterrahmen\n",
           (unsigned long long)e.gesendet, (unsigned long long)e.abgewiesen, (unsigned long long)e.angekommen,
           (unsigned long long)e.verloren, (unsigned long long)e.verworfen_schlange, (unsigned long long)e.unterwegs,
           (unsigned long long)e.ueber_rund, (unsigned long long)e.rund_gesendet, (unsigned long long)e.rund_angekommen,
           (unsigned)aus);
    printf("    gut empfangene Schlitze je Unterrahmen: DL %.2f, UL %.2f; am TAP ab Unterrahmen %u: DL %.0f B/s, UL %.0f "
           "B/s; Worte AL1/AL2/AL3 %llu/%llu/%llu\n",
           (double)dl_gut / T, (double)ul_gut / T, (unsigned)sz->mess_ab, kl->dl_bps, kl->ul_bps,
           (unsigned long long)L->hd.al[1], (unsigned long long)L->hd.al[2], (unsigned long long)L->hd.al[3]);
    printf("    Klassen (angemeldete UE-Unterrahmen): K0 %llu (%.1f %%), KU %llu (%.1f %%), KT %llu, KTU %llu; eigene Worte "
           "an K0 %llu, an KU %llu; am UE gelesen %llu, verfehlt %llu (%.2f %%), unlesbar %llu; DL durch eigene Sendung "
           "verloren %llu\n",
           (unsigned long long)k0, k0 + ku ? 100.0 * (double)k0 / (double)(k0 + ku) : 0.0, (unsigned long long)ku,
           k0 + ku ? 100.0 * (double)ku / (double)(k0 + ku) : 0.0, (unsigned long long)kt, (unsigned long long)ktu,
           (unsigned long long)wk0, (unsigned long long)wku,
           (unsigned long long)w_ok, (unsigned long long)w_verf,
           w_ok + w_verf ? 100.0 * (double)w_verf / (double)(w_ok + w_verf) : 0.0, (unsigned long long)w_unl,
           (unsigned long long)hd_verl);
    {
        int spaet = 0, summe = 0, m = 0;
        for (int i = 0; i < n; i++)
            if (L->erst_an[i] > 0) {
                int d = L->erst_an[i] - L->start[i];
                summe += d;
                m++;
                if (d > spaet) spaet = d;
            }
        printf("    erste Anmeldung nach dem Einschalten: im Mittel %.0f, höchstens %d Unterrahmen (%d UE)\n",
               m ? (double)summe / (double)m : 0.0, spaet, m);
    }
    printf("    BS: Anmeldungen %llu, RA gesendet %llu / erkannt %llu / Kollisionen %llu / in der Anlaufsperre %llu, "
           "Abmeldungen %llu, inaktiv entfernt %llu, TA-Befehle %llu, UL ohne Signal %llu, Abfragen %llu, Zuteilungen "
           "ohne Schlitz %llu; PTT überdeckt %llu Empfangsfenster; Planer %.1f µs im Mittel, höchstens %.1f µs\n",
           (unsigned long long)bs.anmeldungen, (unsigned long long)w->ra_gesendet, (unsigned long long)w->ra_erkannt,
           (unsigned long long)w->ra_kollision, (unsigned long long)bs.ra_anlauf, (unsigned long long)bs.abmeldungen,
           (unsigned long long)bs.inaktiv_entfernt, (unsigned long long)bs.ta_befehle,
           (unsigned long long)bs.ul_ohne_signal, (unsigned long long)bs.abfragen,
           (unsigned long long)bs.zuteilung_ohne_schlitz, (unsigned long long)L->hd.ptt_ueberdeckt, kl->plan_mittel_us,
           kl->plan_max_us);

    pruefe(hd_verstoesse(&L->hd) == 0u && L->worte_max <= NGM_SW_MAX, nm,
           "Planregeln und Halbduplex: %llu Pläne, %llu Worte (höchstens %u je Unterrahmen), %llu Nutzerprüfungen, "
           "Verstöße %llu (Halbduplex %llu) %s", (unsigned long long)L->hd.plaene, (unsigned long long)L->hd.worte,
           L->worte_max, (unsigned long long)L->hd.nutzer_geprueft, (unsigned long long)hd_verstoesse(&L->hd),
           (unsigned long long)L->hd.v[HD_HALBDUPLEX], L->hd.erster);
    pruefe(w->crc_falsch_gebaut == 0u && w->dekodier_fehler == 0u && w->ul_ohne_plan == 0u && w->ul_kollision == 0u &&
           w_unl == 0u, nm, "Blöcke mit richtiger CRC (%llu DL, %llu UL erwartet; falsch gebaut %llu), Ringe = Nutzbit "
           "(Fehler %llu), UL-Sendung ohne Plan %llu, UL-Kollision %llu, Worte in nicht lesbaren SE %llu",
           (unsigned long long)w->dl_bloecke, (unsigned long long)w->ul_erwartet,
           (unsigned long long)w->crc_falsch_gebaut, (unsigned long long)w->dekodier_fehler,
           (unsigned long long)w->ul_ohne_plan, (unsigned long long)w->ul_kollision, (unsigned long long)w_unl);
    pruefe(L->ek_doppelt == 0u, nm, "Anmeldung: nie zwei angemeldete UE mit derselben EK (%llu Unterrahmen)",
           (unsigned long long)L->ek_doppelt);
    pruefe(e.fehlt == 0u && e.trotz_verlust == 0u && e.unterwegs == 0u && e.angekommen > 0u, nm,
           "Rahmenbuch: jeder ganz und fehlerfrei übertragene Rahmen da (fehlt %llu), keiner trotz Verlust (%llu), nach "
           "dem Auslauf keiner mehr unterwegs (%llu) %s", (unsigned long long)e.fehlt, (unsigned long long)e.trotz_verlust,
           (unsigned long long)e.unterwegs, e.info);
    pruefe(e.doppelt == 0u && e.reihenfolge == 0u && e.inhalt == 0u && e.fremd == 0u && e.unvollstaendig_empfangen == 0u &&
           e.rund_fehler == 0u, nm, "kein Rahmen doppelt, vertauscht, verändert, fremd oder vor dem Senden da %s",
           te.erster_fehler);
    pruefe(angem == (unsigned)n && bs.nutzer == (unsigned)n, nm, "am Ende %u von %d UE angemeldet, BS kennt %u Nutzer",
           angem, n, bs.nutzer);
    if (!sz->harq)
        pruefe(bs.harq_plaetze_max <= NGM_HARQ_PLAETZE && bs.harq_voll == 0u &&
               bs.harq_vergeben == bs.harq_frei + bs.harq_verfallen + bs.harq_plaetze, nm,
               "HARQ-Pufferplätze: vergeben %llu = frei %llu + verfallen %llu + belegt %u, höchstens %u gleichzeitig",
               (unsigned long long)bs.harq_vergeben, (unsigned long long)bs.harq_frei,
               (unsigned long long)bs.harq_verfallen, bs.harq_plaetze, bs.harq_plaetze_max);
    else                                                    /* C2 (H12): ein Platz je offenem UL-Block, keiner verfällt */
        pruefe(bs.harq_plaetze_max <= NGM_HARQ_PLAETZE && bs.harq_verfallen == 0u &&
               bs.harq_vergeben == bs.harq_frei + bs.harq_plaetze && bs.harq_plaetze == bs.ul_offen, nm,
               "HARQ-Pufferplätze: vergeben %llu = frei %llu + belegt %u (= offene UL-Blöcke %u), verfallen %llu, höchstens "
               "%u gleichzeitig, ohne Platz nicht geplant %llu-mal", (unsigned long long)bs.harq_vergeben,
               (unsigned long long)bs.harq_frei, bs.harq_plaetze, bs.ul_offen, (unsigned long long)bs.harq_verfallen,
               bs.harq_plaetze_max, (unsigned long long)bs.harq_voll);
    if (sz->min_dl > 0.0)
        pruefe((double)dl_gut / T >= sz->min_dl, nm, "DL %.2f gute Schlitze je Unterrahmen (Grenze %.1f)",
               (double)dl_gut / T, sz->min_dl);
    if (sz->min_ul > 0.0)
        pruefe((double)ul_gut / T >= sz->min_ul, nm, "UL %.2f gute Schlitze je Unterrahmen (Grenze %.1f)",
               (double)ul_gut / T, sz->min_ul);
    if (sz->min_ku)
        pruefe(L->hd.klasse_ku > 0u && bs.worte_ku > 0u && ku > 0u, nm,
               "Volllast UL: Klasse KU kommt vor (%llu Worte an UE nach U2, %.1f %% der Unterrahmen in KU)",
               (unsigned long long)L->hd.klasse_ku, k0 + ku ? 100.0 * (double)ku / (double)(k0 + ku) : 0.0);
    if (sz->nur_k0)   /* im Messfenster: vorher läuft nur UL, bis die BS die Adresse kennt; im Auslauf fehlt der DL */
        pruefe(L->ku_bis == L->ku_ab, nm, "nur Klasse K0 in Unterrahmen %u … %d (%llu Unterrahmen in KU, davor %llu, "
               "im Auslauf %llu): %s", (unsigned)sz->mess_ab, sz->dauer, (unsigned long long)(L->ku_bis - L->ku_ab),
               (unsigned long long)L->ku_ab, (unsigned long long)(ku - L->ku_bis),
               sz->dl_last != 0.0 && sz->ul_last != 0.0 ? "Regel (c) – D0, D1, U0, U1 im Dauerbetrieb beider Richtungen"
                                                       : "reiner DL-Betrieb");
    if (!strcmp(nm, "einzel_dl")) {
        uint64_t alle = 0;
        for (unsigned s = 0; s < NGM_STUFEN; s++) alle += bs.dl_bloecke[s];
        pruefe(bs.dl_bloecke[14] * 2u > alle, nm, "Stufe 14 bei 30 dB in %llu von %llu DL-Blöcken",
               (unsigned long long)bs.dl_bloecke[14], (unsigned long long)alle);
    }
    if (sz->alle_stufen) {
        unsigned dl_s = 0, ul_s = 0;
        for (unsigned s = 0; s < NGM_STUFEN; s++) {
            dl_s += w->dl_n[s] ? 1u : 0u;
            ul_s += w->ul_n[s] ? 1u : 0u;
        }
        pruefe(dl_s == NGM_STUFEN && ul_s == NGM_STUFEN, nm, "SNR-Rampe: %u von 15 Stufen im DL, %u im UL benutzt",
               dl_s, ul_s);
    }
    if (sz->ziel_fehler) {
        uint64_t dn = 0, df = 0, un = 0, uf = 0;
        printf("    Fehlerrate je Stufe (Blöcke beim Ziel-Empfänger, falsch/gesendet) DL | UL:\n     ");
        for (unsigned s = 0; s < NGM_STUFEN; s++) {
            dn += w->dl_n[s];
            df += w->dl_f[s];
            un += w->ul_n[s];
            uf += w->ul_f[s];
            printf(" %u:%llu/%llu|%llu/%llu", s, (unsigned long long)w->dl_f[s], (unsigned long long)w->dl_n[s],
                   (unsigned long long)w->ul_f[s], (unsigned long long)w->ul_n[s]);
        }
        printf("\n");
        double rd = dn ? (double)df / (double)dn : 1.0, ru = un ? (double)uf / (double)un : 1.0;
        uint64_t ad = 0, au = 0, nd = 0, nu = 0;
        for (unsigned j = 0; j < 5u; j++) {
            nd += w->stufe_abw[0][j];
            nu += w->stufe_abw[1][j];
        }
        ad = w->stufe_abw[0][1] + w->stufe_abw[0][2] + w->stufe_abw[0][3];
        au = w->stufe_abw[1][1] + w->stufe_abw[1][2] + w->stufe_abw[1][3];
        printf("    Stufe gegen die wahre Strecke (≤−2/−1/0/+1/≥+2): DL %llu/%llu/%llu/%llu/%llu, UL %llu/%llu/%llu/%llu/%llu\n",
               (unsigned long long)w->stufe_abw[0][0], (unsigned long long)w->stufe_abw[0][1],
               (unsigned long long)w->stufe_abw[0][2], (unsigned long long)w->stufe_abw[0][3],
               (unsigned long long)w->stufe_abw[0][4], (unsigned long long)w->stufe_abw[1][0],
               (unsigned long long)w->stufe_abw[1][1], (unsigned long long)w->stufe_abw[1][2],
               (unsigned long long)w->stufe_abw[1][3], (unsigned long long)w->stufe_abw[1][4]);
        /* Ziel: UL-Schleife +0,01/−0,99 hält 1 % (PE:149); DL mit Δ −1 dB gegen S10 (Plan §4) liegt je Stufe bei 0,4 …
         * 3 % (LT: 1 dB über S10 = Stufe 0 0,8 %, Stufe 14 < 10⁻⁴) – Grenzen: UL 0,3 … 3 %, DL höchstens 3 % */
        pruefe(ru >= 0.003 && ru <= 0.03 && rd <= 0.03, nm,
               "Fehlerrate am Ziel: UL %.2f %% (%llu/%llu, Schleife auf 1 %%), DL %.2f %% (%llu/%llu, Δ −1 dB)", 100.0 * ru,
               (unsigned long long)uf, (unsigned long long)un, 100.0 * rd, (unsigned long long)df, (unsigned long long)dn);
        pruefe(nd && nu && (double)ad >= 0.9 * (double)nd && (double)au >= 0.9 * (double)nu, nm,
               "Stufenwahl folgt der Strecke: %.1f %% der DL- und %.1f %% der UL-Blöcke höchstens eine Stufe neben der "
               "Stufe der wahren Strecke (Grenze 90 %%)", nd ? 100.0 * (double)ad / (double)nd : 0.0,
               nu ? 100.0 * (double)au / (double)nu : 0.0);
    }
    if (sz->wort_ziel) {
        double r = w_ok + w_verf ? (double)w_verf / (double)(w_ok + w_verf) : 1.0;
        pruefe(r <= 0.03 && w_verf > 0u, nm, "Steuerworte nahe ihrer Schwelle (SNR 0 … −0,5 dB): verfehlt %.2f %% (%llu "
               "von %llu; Schleife Δ_SW auf 1 %%, Grenze 3 %%), an der BS als UL ohne Signal erkannt %llu", 100.0 * r,
               (unsigned long long)w_verf, (unsigned long long)(w_ok + w_verf), (unsigned long long)bs.ul_ohne_signal);
    }
    if (sz->jeder_rahmen) {
        char ohne[160] = "";
        int l = 0;
        for (int i = 0; i < n && l >= 0 && l < (int)sizeof ohne - 24; i++)
            if (te_angekommen(&te, i) == 0u || te_angekommen(&te, n + i) == 0u)
                l += snprintf(ohne + l, sizeof ohne - (size_t)l, " UE %d (DL %llu, UL %llu, an ab %d, angemeldet ab %d)",
                              i, (unsigned long long)te_angekommen(&te, i), (unsigned long long)te_angekommen(&te, n + i),
                              L->start[i], L->erst_an[i]);
        pruefe(jeder, nm, "jedes UE hat Rahmen in beiden Richtungen bekommen%s", ohne);
    }
    if (sz->min_ta)
        pruefe((int)bs.ta_befehle >= sz->min_ta && tau_n > 0u && (double)tau_f >= 0.95 * (double)tau_n, nm,
               "Zeitlage folgt der Laufzeit (+%.1f Abtastwerte): %llu Stellbefehle, tau in −16 … +8 bei %llu von %llu "
               "UL-Paketen", sz->drift * T, (unsigned long long)bs.ta_befehle, (unsigned long long)tau_f,
               (unsigned long long)tau_n);
    if (sz->ereignis == 1)
        pruefe(L->nutzer_990 == n - 5 && bs.abmeldungen >= 3u && bs.inaktiv_entfernt >= 2u, nm,
               "3 UE abgemeldet, 2 UE ausgeschaltet: BS kennt danach %d Nutzer (Soll %d), Abmeldungen %llu, inaktiv "
               "entfernt %llu; alle wieder eingeschaltet und angemeldet", L->nutzer_990, n - 5,
               (unsigned long long)bs.abmeldungen, (unsigned long long)bs.inaktiv_entfernt);
    if (sz->ereignis == 2)
        pruefe(L->wieder > 500u && L->wieder - 500u <= 200u && bs.inaktiv_entfernt >= 1u, nm,
               "UE 1 nach dem Neustart in Unterrahmen %u wieder angemeldet (%u später), alter Nutzer entfernt (%llu)",
               (unsigned)L->wieder, (unsigned)(L->wieder > 500u ? L->wieder - 500u : 0u),
               (unsigned long long)bs.inaktiv_entfernt);
    if (sz->ereignis == 3)
        /* C3 (ra_neu): in der Anlaufsperre kommt keine Anfrage an (der Systemblock meldet ra_offen = 0, N3) – das prüft
         * c3_pruefen; nach der Sperre melden sich alle zugleich an und weichen zurück, deshalb die längere Frist */
        pruefe(L->bs_wieder > 500u + NGM_BS_ANLAUF_SF && L->bs_wieder - 500u <= (w->ra_neu ? 800u : 500u) &&
               w->bs_neustarts == 1u && L->wieder > 500u + NGM_BS_ANLAUF_SF && (w->ra_neu || bs.ra_anlauf > 0u), nm,
               "BS in Unterrahmen 500 neu gestartet (UE %d mit der größten EK aus von 450 bis 505): alle %d UE ab "
               "Unterrahmen %u wieder angemeldet (%u später), UE %d erst ab %u (Anlaufsperre %u, die anderen verlieren ihre "
               "EK nach %u), RA in der Sperre abgewiesen %llu", L->aus_idx, n, (unsigned)L->bs_wieder,
               (unsigned)(L->bs_wieder > 500u ? L->bs_wieder - 500u : 0u), L->aus_idx, (unsigned)L->wieder,
               NGM_BS_ANLAUF_SF, NGM_UE_VERLOREN_SF, (unsigned long long)bs.ra_anlauf);
    if (sz->harq || sz->ton) c2_pruefen(L, sz, w, &te, &e, &bs, kl);
    if (sz->ra_neu || sz->abfrage_frei || sz->leer || sz->leer_grenze || sz->gemischt) c3_pruefen(L, sz, w, &te, &bs);
    if (sz->c4) c4_pruefen(sz, w, &bs);
    abbauen(w, &te);
}

/* ================================================================================================ 6 Durchsatz */
/* Rechnung: Schlitze je Sekunde DL 31 je Rahmen (D3 fehlt in Unterrahmen 0) / (8 · 17 ms) = 227,9; UL 30 je Rahmen (U1,
 * U3 fehlen in Unterrahmen 0) = 220,6. Durchsatz der Rechnung = Nutzlast (TBS − 2 Byte CRC) × Schlitze/s. Das Modell
 * misst die Ethernet-Bytes, die am TAP ankommen (ab Unterrahmen 100 bis 400), mit fester Stufe bei 30 dB (keine
 * Blockfehler) und einem UE in einer Richtung voll. Erwartete Abzüge: Segmentkopf 3 Byte je Segment, Pufferstand und
 * Kanalgüte im UL (2 + 2 Byte je Unterrahmen), Abfrage jeden 2. Unterrahmen im DL (U0 ↔ D2: −0,5 Schlitze je
 * Unterrahmen = −12,9 %). Grenze: Modell zwischen 60 % und 100 % der Rechnung. */
static void teil_durchsatz(void)
{
    static te_welt te;
    static const double SL[2] = { 31.0 / 8.0 / SF_S, 30.0 / 8.0 / SF_S };
    printf("6 Durchsatz je Stufe und Richtung (ein UE, 30 dB, Stufe fest, Rahmen 60 … 1514 Byte, Messung 300 Unterrahmen "
           "= 5,1 s)\n");
    printf("    Stufe  TBS | DL Rechnung   Modell  Anteil  Schlitze/s | UL Rechnung   Modell  Anteil  Schlitze/s   (B/s)\n");
    int alle = 1;
    double amin = 1e9, amax = 0.0;
    for (unsigned s = 0; s < NGM_STUFEN; s++) {
        double mod[2] = { 0, 0 }, schl[2] = { 0, 0 }, rech[2] = { 1, 1 };
        for (int r = 0; r < 2; r++) {
            szenario sz;
            memset(&sz, 0, sizeof sz);
            sz.name = r ? "durchsatz_ul" : "durchsatz_dl";
            sz.n_ue = 1;
            sz.dauer = 400;
            sz.dl_last = r ? 0 : -1;
            sz.ul_last = r ? -1 : 0;
            sz.rmin = 60;
            sz.rmax = 1514;
            sz.snr_lo = sz.snr_hi = 30;
            sz.laufzeit = 14.4;
            sz.stufe_fest = s + 1u;
            sz.mess_ab = 100;
            lauf *L = &g_l;
            pe_welt *w = &g_w;
            if (aufbauen(L, w, &te, &sz, 0xD0D0ULL + 31ULL * s + (uint64_t)r, 400u + AUSLAUF_MAX) != 0) {
                alle = 0;
                te_frei(&te);
                continue;
            }
            fahren(w, &te, 400u);
            double Tm = 300.0 * SF_S;
            mod[r] = (double)(r ? L->bytes_ul1 - L->bytes_ul0 : L->bytes_dl1 - L->bytes_dl0) / Tm;
            schl[r] = (double)(r ? L->slot_ul1 - L->slot_ul0 : L->slot_dl1 - L->slot_dl0) / Tm;
            rech[r] = (double)ngm_nutzlast(s) * SL[r];
            double a = mod[r] / rech[r];
            if (a < amin) amin = a;
            if (a > amax) amax = a;
            if (!(a >= 0.6 && a <= 1.0) || hd_verstoesse(&L->hd)) alle = 0;
            abbauen(w, &te);
        }
        printf("    %5u %4u | %8.0f %8.0f %6.1f %% %8.1f   | %8.0f %8.0f %6.1f %% %8.1f\n", s, ngm_tbs_bytes(s), rech[0],
               mod[0], 100.0 * mod[0] / rech[0], schl[0], rech[1], mod[1], 100.0 * mod[1] / rech[1], schl[1]);
    }
    pruefe(alle, "durchsatz", "15 Stufen × 2 Richtungen: Modell %.1f … %.1f %% der Rechnung Nutzlast × Schlitze/s "
           "(Grenze 60 … 100 %%), ohne Verstoß gegen die Planregeln", 100.0 * amin, 100.0 * amax);
}

/* ================================================================================================ 7 Kennzahlen */
static void teil_kennzahlen(void)
{
    printf("7 Kennzahlen\n");
    /* Frist am Gerät 2,92 ms (Plan §1.3 Nr. 6). Faktor ARM/PC als Schätzung: Cortex-A9 des Z-7020 mit 667 MHz (Annahme,
     * übliche Taktung) gegen diesen Rechner (QEMU-Kern auf 3,7 GHz, /proc/cpuinfo): Takt 5,5 × Leistung je Takt 3 … 5
     * = 15 … 30; gerechnet wird mit 30. */
    double faktor = 30.0, frist_us = 2920.0;
    for (unsigned s = 0; s < sizeof SZ / sizeof SZ[0]; s++) {
        if (SZ[s].n_ue != 36) continue;
        const kennung_lauf *k = &g_k[s];
        printf("    Planer (ngm_bs_tick samt Blockbau) bei 36 UE, Szenario %s: %llu Aufrufe, Mittel %.1f µs, größter "
               "%.1f µs auf diesem Rechner; mit Faktor %.0f (Schätzung ARM) %.2f / %.2f ms gegen die Frist 2,92 ms\n",
               SZ[s].name, (unsigned long long)k->plan_n, k->plan_mittel_us, k->plan_max_us, faktor,
               k->plan_mittel_us * faktor / 1000.0, k->plan_max_us * faktor / 1000.0);
        pruefe(k->plan_n > 0u && k->plan_mittel_us * faktor < frist_us, "kennzahlen",
               "Planer bei 36 UE (%s) im Mittel %.1f µs × %.0f = %.2f ms < 2,92 ms (größter Wert %.1f µs × %.0f = %.2f "
               "ms; auf dem PC gemessen, Ausreißer des Gastsystems möglich)", SZ[s].name, k->plan_mittel_us, faktor,
               k->plan_mittel_us * faktor / 1000.0, k->plan_max_us, faktor, k->plan_max_us * faktor / 1000.0);
    }
    printf("    Szenario            K0 %%   KU %%  Worte gelesen  verfehlt (%%)   UL ohne Signal   DL B/s   UL B/s\n");
    for (unsigned s = 0; s < sizeof SZ / sizeof SZ[0]; s++) {
        const kennung_lauf *x = &g_k[s];
        uint64_t sum = x->sf_k0 + x->sf_ku, wv = x->worte_ok + x->worte_verf;
        printf("    %-17s %6.1f %6.1f %14llu %9llu (%5.2f) %14llu %8.0f %8.0f\n", SZ[s].name,
               sum ? 100.0 * (double)x->sf_k0 / (double)sum : 0.0, sum ? 100.0 * (double)x->sf_ku / (double)sum : 0.0,
               (unsigned long long)x->worte_ok, (unsigned long long)x->worte_verf,
               wv ? 100.0 * (double)x->worte_verf / (double)wv : 0.0, (unsigned long long)x->ul_ohne_signal, x->dl_bps,
               x->ul_bps);
    }
}

/* ================================================================================================ 9 C2 einzeln */
#define UMO_BLOECKE 240u
static uint8_t umo_blk[UMO_BLOECKE][NGM_BLOCK_MAX];

/* ziel Rahmen (Längen und Inhalt wie in Teil 2, mindestens 4 Byte) in Blöcke der Stufe st bauen; liefert die Zahl der
 * Blöcke. Die Spur merkt je Rahmen den ersten und letzten Block (pdu_spur). */
static unsigned umo_bauen(ngm_sender *sn, pdu_ctx *c, unsigned st, uint32_t ziel)
{
    static uint8_t buf[NGM_RAHMEN_MAX];
    unsigned tbs = ngm_tbs_bytes(st), nb = 0;
    uint32_t ein = 0;
    ngm_sender_init(sn);
    memset(c, 0, sizeof *c);
    c->zuletzt = -1;
    c->ordnung = 1;
    for (unsigned i = 0; i < 256u; i++) c->erst[i] = c->letzt[i] = -1;
    while ((ein < ziel || sn->zahl) && nb < UMO_BLOECKE) {
        while (ein < ziel && ngm_sender_frei(sn) > 0u) {
            unsigned n = pdu_laenge(ein, 1);
            pdu_fuellen(ein, buf, n);
            ngm_sender_ein(sn, buf, n, ein);
            ein++;
        }
        ngm_bau b;
        ngm_bau_start(&b, umo_blk[nb], tbs);
        ngm_bau_daten(&b, sn, nb, pdu_spur, c);
        ngm_bau_ende(&b);
        nb++;
    }
    return nb;
}

static void umo_gib(ngm_empfaenger *e, pdu_ctx *c, unsigned blk, unsigned st, uint32_t sfz)
{
    ngm_empf_ankunft(e, sfz);
    if (ngm_block_zerlegen(umo_blk[blk], ngm_tbs_bytes(st), e, pdu_se, pdu_index, c) < 0) c->falsch++;
}

/* Rahmen 0 … ziel − 1: wie viele kamen genau einmal an (ok), wie viele gar nicht (fehlt), wie viele mehrfach (doppelt);
 * nur_ohne ≥ 0: nur Rahmen zählen, die den Block nur_ohne nicht berühren */
static void umo_zaehlen(const pdu_ctx *c, uint32_t ziel, int nur_ohne, unsigned *ok, unsigned *fehlt, unsigned *doppelt)
{
    *ok = *fehlt = *doppelt = 0;
    for (uint32_t i = 0; i < ziel && i < 256u; i++) {
        if (nur_ohne >= 0 && c->erst[i] <= nur_ohne && c->letzt[i] >= nur_ohne) continue;
        if (c->an[i] == 1u) (*ok)++;
        else if (c->an[i] == 0u) (*fehlt)++;
        else (*doppelt)++;
    }
}

static void teil_c2_einzeln(void)
{
    printf("9 C2 einzeln: Tafeln, Vektoren der C2-Naht §11, HARQ-Prozesse, Umordnung, Schlange, Tonregel, Modellkurven\n");

    /* --- Tafeln */
    {
        /* C2 Teil 2: Vergabereihenfolge der SR-Töne nach C2.2 (C2-Naht H17), Werte der Messung C2.1 */
        /* C3.11 (Luftprobe 3, Befund 1): ohne die Töne neben der Bandmitte – 22 (k +1), 39 (k +2), 12 (k +3), 15 (k −3) */
        /* C3.13: die Länge der Tafel steht nirgends als Zahl – sie kommt aus NGM_SR_FREI_ZAHL (die Tafel wird mit der
         * neuen Tonbelegung ersetzt, C3.25). Geprüft sind ihre Regeln, hier noch einmal unabhängig von
         * ngm_tafeln_selbsttest gerechnet: jeder Eintrag ein anderer Ton aus 8 … 43, keiner auf k = ±1 … ±3 (Befund 1)
         * und keiner auf einem Nachbarträger eines Quittungstons 0 … 7 (C2-Naht §2.1). Die Folge der ersten Einträge
         * (H17) gilt für die heutige Tafel und zieht mit ihr um. */
        static const uint8_t FOLGE[9] = { 8, 42, 9, 43, 27, 41, 38, 40, 37 };
        unsigned frei = 0, n_folge = NGM_SR_FREI_ZAHL < 9u ? NGM_SR_FREI_ZAHL : 9u, regel = 0, mitte = 0, nachbar = 0;
        int folge = 1;
        char liste[160];
        size_t lp = 0;
        liste[0] = 0;
        for (unsigned t = 0; t < NGM_TON_ZAHL; t++) {
            int k = ngm_tafel_ton_traeger(t), nb = 0;
            for (unsigned q = 0; q < 8u; q++) {
                int d = k - ngm_tafel_ton_traeger(q);
                if (d == 1 || d == -1) nb = 1;
            }
            if (t >= 8u && k >= -3 && k <= 3) mitte++;      /* SR-Plätze neben der Bandmitte */
            if (t >= 8u && nb) nachbar++;                   /* SR-Plätze neben einem Quittungston */
            if (!ngm_tafel_sr_frei(t)) continue;
            frei++;
            if (t < 8u || (k >= -3 && k <= 3) || nb) regel++;
            if (lp + 4u < sizeof liste) lp += (size_t)snprintf(liste + lp, sizeof liste - lp, "%s%u", frei > 1u ? ", " : "", t);
        }
        for (unsigned i = 0; i < n_folge; i++)
            if (NGM_SR_FREI[i] != FOLGE[i]) folge = 0;
        pruefe(ngm_tafeln_selbsttest() == 0 && frei == NGM_SR_FREI_ZAHL && frei >= 1u && regel == 0u &&
               ngm_tafel_ton_traeger(39u) == 2 && ngm_tafel_ton_traeger(12u) == 3 &&
               ngm_tafel_ton_traeger(15u) == -3 && ngm_tafel_ton_traeger(32u) == -2 &&
               NGM_RV_WERT[0] == 0u && NGM_RV_WERT[1] == 2u && NGM_RV_WERT[2] == 3u &&
               NGM_RV_WERT[3] == 1u && ngm_tafel_s10(14u, 1u) == pe_lt10(14u) && ngm_tafel_s10(0u, 5u) > 1e8 && folge &&
               ngm_tafel_ton_traeger(0u) == -22 && ngm_tafel_ton_traeger(5u) == -1 && ngm_tafel_ton_traeger(8u) == -6 &&
               ngm_tafel_ton_traeger(22u) == 1 && ngm_tafel_ton_traeger(27u) == 22 && ngm_tafel_ton_traeger(44u) == 0 &&
               ngm_tafel_s10(0u, 2u) == -4.31 && ngm_tafel_s10(14u, 4u) == 7.96 && NGM_TON_PFA == 4.76e-4 &&
               NGM_PEGEL_RAND_DB == 12.0,
               "tafeln", "ngm_tafeln.c in sich stimmig, Werte der Messungen C2.1/C2.2; NGM_SR_FREI_ZAHL = %u vergebbare "
               "SR-Töne (%s), die ersten %u in der Folge von H17 (%d); von den 36 SR-Plätzen 8 … 43 liegen %u auf "
               "Nachbarträgern der Quittungstöne und %u auf k = ±1 … ±3 neben der Bandmitte (Luftprobe 3, Befund 1) – "
               "keiner davon in der Tafel (%u Verstöße); RV = (0, 2, 3, 1)[Index]; gemischtes Wort bis Stufe %u", frei,
               liste, n_folge, folge, nachbar, mitte, regel, (unsigned)NGM_GEMISCHT_MAX_STUFE);
    }
    /* C3-Nachtrag (C3-Naht A2): dieselbe unabhängige Rechnung für die Tontafel 4 (Bericht C3.25): vergebbar 8 … 29 in dieser
     * Folge (die Töne 28/29 auf k = ∓4 zuletzt), gesperrt 30 … 37 (Nachbarträger der Quittungstöne) und 38 … 43
     * (k = ±1 … ±3), Ton → Träger eine Umordnung der 44 Träger; jeder andere Wert der Tafel wählt die Tafel 3. */
    {
        unsigned zahl = 0, frei = 0, regel = 0, mitte = 0, nachbar = 0, folge = 1, traeger = 0;
        const uint8_t *f4 = ngm_tafel_sr_folge(NGM_TONTAFEL_4, &zahl);
        uint64_t belegt = 0;
        char liste[160];
        size_t lp = 0;
        liste[0] = 0;
        for (unsigned t = 0; t < NGM_TON_ZAHL; t++) {
            int k = ngm_tafel_ton_traeger_t(NGM_TONTAFEL_4, t), nb = 0;
            if (k != 0 && k >= -22 && k <= 22) belegt |= (uint64_t)1 << (unsigned)(k < 0 ? k + 22 : k + 21);
            for (unsigned q = 0; q < 8u; q++) {
                int d = k - ngm_tafel_ton_traeger_t(NGM_TONTAFEL_4, q);
                if (d == 1 || d == -1) nb = 1;
            }
            if (t >= 8u && k >= -3 && k <= 3) mitte++;
            if (t >= 8u && nb) nachbar++;
            if (!ngm_tafel_sr_frei_t(NGM_TONTAFEL_4, t)) continue;
            frei++;
            if (t < 8u || (k >= -3 && k <= 3) || nb) regel++;
            if (lp + 4u < sizeof liste) lp += (size_t)snprintf(liste + lp, sizeof liste - lp, "%s%u", frei > 1u ? ", " : "", t);
        }
        for (unsigned i = 0; i < zahl; i++)
            if ((unsigned)f4[i] != 8u + i) folge = 0;
        traeger = (belegt == (((uint64_t)1 << NGM_TON_ZAHL) - 1u)) ? 1u : 0u;
        pruefe(ngm_tafeln_selbsttest() == 0 && frei == zahl && zahl == 22u && NGM_SR_FREI_ZAHL_K4 == 22u && regel == 0u &&
               folge && traeger && nachbar == 8u && mitte == 6u &&
               ngm_tafel_ton_traeger_t(NGM_TONTAFEL_4, 0u) == -15 && ngm_tafel_ton_traeger_t(NGM_TONTAFEL_4, 2u) == 8 &&
               ngm_tafel_ton_traeger_t(NGM_TONTAFEL_4, 8u) == -12 && ngm_tafel_ton_traeger_t(NGM_TONTAFEL_4, 28u) == -4 &&
               ngm_tafel_ton_traeger_t(NGM_TONTAFEL_4, 29u) == 4 && ngm_tafel_ton_traeger_t(NGM_TONTAFEL_4, 43u) == 1 &&
               ngm_tafel_ton_traeger_t(NGM_TONTAFEL_4, 44u) == 0 && ngm_tafel_ton_traeger_t(NGM_TONTAFEL_3, 22u) == 1 &&
               ngm_tafel_ton_traeger_t(7u, 22u) == 1 && ngm_tafel_sr_frei_t(NGM_TONTAFEL_3, 42u) &&
               !ngm_tafel_sr_frei_t(NGM_TONTAFEL_4, 42u) && ngm_tafel_sr_frei_t(NGM_TONTAFEL_4, 29u),
               "tafeln", "Tontafel 4 (C3-Naht A2, Bericht C3.25): %u vergebbare SR-Töne (%s) in der Folge 8, 9, 10, … (%u); "
               "von den 36 SR-Plätzen 8 … 43 liegen %u auf Nachbarträgern der Quittungstöne (Soll 8) und %u auf k = ±1 … ±3 "
               "(Soll 6) – keiner davon in der Folge (%u Verstöße); Ton → Träger eine Umordnung der 44 Träger (%u), Töne "
               "28/29 auf k = ∓4; Tafel 3 und jeder andere Wert der Tafel über dieselben Funktionen wie bisher", frei, liste,
               folge, nachbar, mitte, regel, traeger);
    }

    /* --- Steuerworte V1 … V4 der C2-Naht §11 Nr. 1 (Kennung 0x1234), nachgerechnet mit dem Nachbau von ngm_dci.c */
    {
        static const struct {
            uint32_t nutz;
            uint64_t blk;
            uint8_t  ring[9];
            uint8_t  f[7];                                  /* r, maske, stufe, harq, ndi, rv, f */
        } V[4] = {
            { 0x3CA70u, 0x3CA70CC6CULL, { 0x85, 0x4a, 0x38, 0x55, 0xa5, 0x90, 0x7f, 0xc7, 0x3e }, { 0, 7, 9, 2, 7, 0, 0 } },
            { 0x3CA20u, 0x3CA209699ULL, { 0xe0, 0xca, 0x15, 0x12, 0xfd, 0x84, 0x43, 0xef, 0xcd }, { 0, 7, 9, 2, 2, 0, 0 } },
            { 0x14B24u, 0x14B2490D4ULL, { 0xd4, 0x3f, 0x58, 0xed, 0xac, 0xee, 0xc9, 0x2a, 0xa3 }, { 0, 2, 9, 3, 2, 1, 0 } },
            { 0x92509u, 0x92509E49FULL, { 0x57, 0x79, 0xaa, 0x0c, 0xe2, 0xf3, 0x11, 0x97, 0xef }, { 1, 2, 4, 5, 0, 2, 1 } },
        };
        unsigned gut = 0;
        for (unsigned i = 0; i < 4u; i++) {
            uint8_t ring[NGM_RING_BYTES];
            ngm_sw d;
            uint64_t b = ngm_dci_block(V[i].nutz, 0x1234u);
            ngm_dci_ring(b, ring);
            ngm_dci_unpack(V[i].nutz, &d);
            if (b == V[i].blk && !memcmp(ring, V[i].ring, 9) && d.r == V[i].f[0] && d.maske == V[i].f[1] &&
                d.stufe == V[i].f[2] && d.harq == V[i].f[3] && d.ndi == V[i].f[4] && d.rv == V[i].f[5] && d.f == V[i].f[6] &&
                ngm_dci_pack(&d) == V[i].nutz)
                gut++;
        }
        ngm_w5 a, b, c;
        ngm_ul_eintrag e;
        memset(&e, 0, sizeof e);
        e.gueltig = 1;
        e.stufe = 9;
        e.rv = 2;
        e.neu = 0;
        e.platz = 5;
        e.nutzer = 3;
        ngm_w5_zerlegen(0x12347180u, &a);
        ngm_w5_zerlegen(0x12346580u, &b);
        ngm_w5_zerlegen(0x00030680u, &c);
        pruefe(gut == 4u && NGM_RV_WERT[1] == 2u && NGM_RV_WERT[2] == 3u, "naht-c2",
               "C2-Naht §11 Nr. 1: %u von 4 Steuerworten (Erstsendung, gemischtes Wort, eigenes Wort mit Index 1 = rv 2, "
               "UL-Wiederholung mit Index 2 = rv 3): Block, Ring, Felder", gut);
        pruefe(a.kennung == 0x1234u && a.prozess == 3u && a.neu == 1u && a.sendungen == 0u && a.platz == 3u &&
               b.prozess == 3u && b.neu == 0u && b.sendungen == 1u && b.platz == 3u && c.kennung == 3u && c.neu == 0u &&
               c.sendungen == 1u && c.platz == 5u && ngm_rx_desc_eintrag(&e) == 0x9943u, "naht-c2",
               "C2-Naht §11 Nr. 2, 3: W5 0x1234_7180 / 0x1234_6580 / 0x0003_0680 und RX_DESC 0x9943 (Stufe 9, rv 2, neu 0, "
               "Platz 5, Nutzer 3)");
    }

    /* --- HARQ-Prozesse (H1, H2, H4, H5) */
    {
        static ngm_harq_satz h;
        ngm_harq_init(&h);
        int s1 = ngm_harq_lauf(&h, 4u, -1, 5u, 0, 1);       /* frisch: 0 … 3 */
        for (unsigned i = 0; i < 4u; i++) ngm_harq_start(&h, (unsigned)s1 + i, 100u, 5u, NULL, 0u, 800u + i);
        int s2 = ngm_harq_lauf(&h, 4u, -1, 5u, 0, 1);       /* nur noch 4 … 7 */
        int s3 = ngm_harq_lauf(&h, 3u, -1, 5u, 0, 1);       /* 4 … 6: der Prozess 7 bleibt frei */
        unsigned ndi_alle = h.p[0].ndi + h.p[1].ndi + h.p[2].ndi + h.p[3].ndi;
        pruefe(s1 == 0 && s2 == 4 && s3 == 4 && ndi_alle == 4u && ngm_harq_offen(&h) == 4u &&
               ngm_harq_lauf_max(&h, 4u, -1, 5u, 0, 1) == 4u && ngm_harq_lauf(&h, 5u, -1, 5u, 0, 1) == -1, "harq",
               "Lauf der Prozesse (H1): frisch 0 … 3, danach 4 … 7, drei Schlitze 4 … 6 ohne den Prozess 7; neue Blöcke "
               "schalten das NDI um (H2); fünf freie Prozesse in Folge gibt es nicht (%d %d %d)", s1, s2, s3);
        ngm_harq_erfolg(&h, 0u);
        ngm_harq_erfolg(&h, 2u);
        int ab1 = ngm_harq_fehlschlag(&h, 1u, 1, 1);        /* Prozess 1 falsch mit Nachweis: fällig, n_s = 1 */
        int f1 = ngm_harq_faellig(&h);
        unsigned rv1 = ngm_harq_rv_idx(&h.p[1]);
        int g1 = ngm_harq_lauf(&h, 3u, 1, 5u, 1, 1);        /* gemischt: 0 frei, 1 fällig, 2 frei */
        int g2 = ngm_harq_lauf(&h, 2u, 1, 5u, 0, 1);        /* eigenes Wort: nur Wiederholungen → kein Lauf der Länge 2 */
        int g3 = ngm_harq_lauf(&h, 1u, 1, 5u, 0, 1);
        int g4 = ngm_harq_lauf(&h, 1u, 1, 6u, 1, 1);        /* andere Stufe: nicht im Wort */
        int g5 = ngm_harq_lauf(&h, 3u, -1, 5u, 0, 1);       /* ohne Pflicht nie über einen fälligen Prozess: 4 … 6 */
        pruefe(ab1 == 0 && f1 == 1 && h.p[1].zustand == NGM_HZ_FAELLIG && h.p[1].n_s == 1u && h.p[1].pos == 1u &&
               rv1 == NGM_RV_FOLGE[1] && g1 == 0 && g2 == -1 && g3 == 1 && g4 == -1 && g5 == 4, "harq",
               "Wiederholung im Wort (H1, H4): fälliger Prozess 1 der Stufe 5 – gemischtes Wort 0 … 2, eigenes Wort nur der "
               "Prozess 1, andere Stufe gar nicht; RV-Index nach einer Sendung mit Nachweis = %u (%d %d %d %d %d)", rv1, g1,
               g2, g3, g4, g5);
        /* RV-Folge nach pos (H4 nach der Messung C2.1): der Planer legt den RV-Index des Worts in rv_idx ab */
        unsigned ndi_vor = h.p[1].ndi;
        ngm_harq_nochmal(&h, 1u, 102u);                     /* eigenes Wort: Index NGM_RV_FOLGE[1] */
        h.p[1].rv_idx = (uint8_t)rv1;
        int gleich = h.p[1].ndi == ndi_vor && h.p[1].versuche == 2u && h.p[1].zustand == NGM_HZ_WARTET;
        int a0 = ngm_harq_fehlschlag(&h, 1u, 0, 1);         /* ohne Nachweis: n_s und pos bleiben, dieselbe RV */
        unsigned rv2 = ngm_harq_rv_idx(&h.p[1]);
        ngm_harq_nochmal(&h, 1u, 104u);                     /* gemischtes Wort: Index 0 */
        h.p[1].rv_idx = 0;
        int a1 = ngm_harq_fehlschlag(&h, 1u, 1, 1);         /* mit Nachweis: n_s zählt, pos bleibt (rv 0 bei pos 1) */
        unsigned rvm = ngm_harq_rv_idx(&h.p[1]), ns_m = h.p[1].n_s;
        ngm_harq_nochmal(&h, 1u, 106u);                     /* eigenes Wort: wieder Index NGM_RV_FOLGE[1] */
        h.p[1].rv_idx = (uint8_t)rvm;
        int a2 = ngm_harq_fehlschlag(&h, 1u, 1, 1);         /* mit Nachweis: pos 2 */
        unsigned rv3 = ngm_harq_rv_idx(&h.p[1]);
        ngm_harq_nochmal(&h, 1u, 108u);
        h.p[1].rv_idx = (uint8_t)rv3;
        int a3 = ngm_harq_fehlschlag(&h, 1u, 1, 1);         /* vierte Sendung mit Nachweis ohne Erfolg: Abbruch (H5) */
        int frei = h.p[1].zustand == NGM_HZ_FREI;
        ngm_harq_start(&h, 1u, 120u, 5u, NULL, 0u, 999u);
        pruefe(gleich && a0 == 0 && rv2 == NGM_RV_FOLGE[1] && a1 == 0 && rvm == NGM_RV_FOLGE[1] && ns_m == 2u && a2 == 0 &&
               rv3 == NGM_RV_FOLGE[2] && a3 == 1 && frei && h.abgebrochen == 1u && h.p[1].ndi != ndi_vor &&
               h.p[1].n_s == 0u && h.p[1].pos == 0u && h.p[1].rv_idx == 0u &&
               !ngm_harq_frist(&h.p[1], 120u + NGM_HARQ_FRIST_SF) && ngm_harq_frist(&h.p[1], 121u + NGM_HARQ_FRIST_SF), "harq",
               "Wiederholung lässt das NDI stehen; RV-Index nach pos (H4, Messung C2.1): ohne Nachweis und nach rv 0 im "
               "gemischten Wort bleibt er (%u, %u bei n_s = %u), nach dem eigenen Wort mit Nachweis folgt der nächste (%u); "
               "Abbruch nach %u Sendungen mit Nachweis (H5), der nächste Block schaltet das NDI um und beginnt bei Index 0; "
               "Frist %u Unterrahmen nach der Erstsendung", rv2, rvm, ns_m, rv3, (unsigned)NGM_HARQ_SEND_MAX,
               (unsigned)NGM_HARQ_FRIST_SF);
    }

    /* --- Umordnung (H11) */
    {
        static ngm_sender sn;
        static ngm_empfaenger e;
        static pdu_ctx c;
        const unsigned st = 7u;
        const uint32_t ziel = 60u;
        unsigned ok, fehlt, doppelt;
        /* (a) jeder fünfte Block kommt drei Blöcke später (Wiederholung) */
        unsigned nb = umo_bauen(&sn, &c, st, ziel);
        ngm_empf_init(&e);
        ngm_empf_umordnen(&e, 1);
        for (unsigned t = 0; t < nb + 3u; t++) {
            if (t < nb && t % 5u != 2u) umo_gib(&e, &c, t, st, t);
            if (t >= 3u && t - 3u < nb && (t - 3u) % 5u == 2u) umo_gib(&e, &c, t - 3u, st, t);
        }
        umo_zaehlen(&c, ziel, -1, &ok, &fehlt, &doppelt);
        pruefe(nb > 20u && nb < UMO_BLOECKE && ok == ziel && c.falsch == 0u && c.ordnung && e.rahmen_verworfen == 0u &&
               e.seg_abgelegt > 0u && e.abl_n == 0u && e.seg_doppelt == 0u, "umordnen",
               "jeder 5. von %u Blöcken kommt drei Blöcke später: %u von %u Rahmen genau einmal und in Reihenfolge, keiner "
               "verworfen (%llu Segmente abgelegt)", nb, ok, (unsigned)ziel, (unsigned long long)e.seg_abgelegt);
        /* (b) jeder Block kommt zwei Blöcke später noch einmal (verpasste Quittung) */
        nb = umo_bauen(&sn, &c, st, ziel);
        ngm_empf_init(&e);
        ngm_empf_umordnen(&e, 1);
        for (unsigned t = 0; t < nb + 2u; t++) {
            if (t < nb) umo_gib(&e, &c, t, st, t);
            if (t >= 2u) umo_gib(&e, &c, t - 2u, st, t);
        }
        umo_zaehlen(&c, ziel, -1, &ok, &fehlt, &doppelt);
        pruefe(ok == ziel && doppelt == 0u && c.falsch == 0u && c.ordnung && e.seg_doppelt > 0u, "umordnen",
               "jeder Block doppelt: %u von %u Rahmen genau einmal, %llu Segmente als Doppel verworfen", ok,
               (unsigned)ziel, (unsigned long long)e.seg_doppelt);
        /* (c) Block 7 kommt nie: die Blöcke 8 … 20 warten bis zur Frist, dann geht es mit ihnen weiter */
        nb = umo_bauen(&sn, &c, st, ziel);
        ngm_empf_init(&e);
        ngm_empf_umordnen(&e, 1);
        for (unsigned t = 0; t <= 20u && t < nb; t++)
            if (t != 7u) umo_gib(&e, &c, t, st, t);
        unsigned spaet_vor = 0, spaet_nach = 0, beruehrt = 0;
        for (uint32_t i = 0; i < ziel; i++)
            if (c.erst[i] > 7 && c.letzt[i] <= 20) spaet_vor += c.an[i];
        ngm_empf_zeit(&e, 8u + NGM_UMORDNEN_SF, pdu_index, &c);          /* genau die Frist: noch nichts */
        unsigned frist0 = (unsigned)e.frist_abgelaufen;
        ngm_empf_zeit(&e, 9u + NGM_UMORDNEN_SF, pdu_index, &c);          /* älter als die Frist: freigeben */
        unsigned soll_nach = 0;
        for (uint32_t i = 0; i < ziel; i++) {
            if (c.erst[i] > 7 && c.letzt[i] <= 20) {
                spaet_nach += c.an[i];
                soll_nach++;
            }
            if (c.erst[i] >= 0 && c.erst[i] <= 7 && c.letzt[i] >= 7) beruehrt += c.an[i];
        }
        pruefe(nb > 21u && spaet_vor == 0u && frist0 == 0u && e.frist_abgelaufen >= 1u && soll_nach > 0u &&
               spaet_nach == soll_nach && beruehrt == 0u && c.ordnung && c.falsch == 0u && e.rahmen_verworfen > 0u, "umordnen",
               "Block 7 fehlt: bis zur Frist von %u Unterrahmen kommt nichts dahinter an (%u), danach alle %u Rahmen der "
               "Blöcke 8 … 20 in Reihenfolge; kein Rahmen mit einem Segment aus Block 7 (%u), Empfänger zählt %llu "
               "verworfen", (unsigned)NGM_UMORDNEN_SF, spaet_vor, soll_nach, beruehrt,
               (unsigned long long)e.rahmen_verworfen);
        /* (d) Block 7 fehlt und alles Weitere kommt sofort: die Ablage läuft voll und gibt das Älteste frei */
        nb = umo_bauen(&sn, &c, st, ziel);
        ngm_empf_init(&e);
        ngm_empf_umordnen(&e, 1);
        for (unsigned t = 0; t < nb; t++)
            if (t != 7u) umo_gib(&e, &c, t, st, 0u);
        ngm_empf_leeren(&e, pdu_index, &c);
        umo_zaehlen(&c, ziel, 7, &ok, &fehlt, &doppelt);
        pruefe(e.ablage_voll >= 1u && fehlt == 0u && doppelt == 0u && c.ordnung && c.falsch == 0u && e.abl_n == 0u, "umordnen",
               "Ablage voll (%u Plätze, %llu-mal): das Älteste wird freigegeben; alle %u Rahmen ohne Segment aus Block 7 "
               "kommen genau einmal und in Reihenfolge", (unsigned)NGM_ABLAGE, (unsigned long long)e.ablage_voll, ok);
        /* (e) ohne ngm_empf_umordnen bleibt es bei C1: eine Lücke verwirft den Rahmen sofort */
        nb = umo_bauen(&sn, &c, st, ziel);
        ngm_empf_init(&e);
        for (unsigned t = 0; t <= 20u && t < nb; t++)
            if (t != 7u) umo_gib(&e, &c, t, st, t);
        unsigned sofort = 0;
        for (uint32_t i = 0; i < ziel; i++)
            if (c.erst[i] > 7 && c.letzt[i] <= 20) sofort += c.an[i];
        pruefe(sofort == soll_nach && e.seg_abgelegt == 0u && e.abl_n == 0u, "umordnen",
               "ohne Umordnung (C1): die %u Rahmen hinter der Lücke kommen sofort (%u), nichts wird abgelegt", soll_nach,
               sofort);
    }

    /* --- Schlange der Steuerelemente "bis quittiert" (PE:176) */
    {
        static ngm_se_schlange q;
        static uint8_t blk[NGM_BLOCK_MAX];
        static const uint8_t d3[3] = { 1, 2, 3 }, d4[4] = { 9, 8, 7, 6 };
        ngm_bau b;
        ngm_se_schlange_init(&q);
        int e1 = ngm_se_ein(&q, NGM_SE_NACHF, d3, 3, 1), e2 = ngm_se_ein(&q, NGM_SE_KONFIG, d4, 4, 1);
        ngm_bau_start(&b, blk, ngm_tbs_bytes(0u));
        unsigned n1 = ngm_se_einbauen(&q, &b);
        unsigned arten = ngm_se_gelegt(&q, 5u);
        ngm_se_runde_ende(&q);
        unsigned w1 = ngm_se_wartend(&q), b1 = ngm_se_bytes(&q), z1 = q.zahl;
        ngm_bau_start(&b, blk, ngm_tbs_bytes(0u));
        unsigned n2 = ngm_se_einbauen(&q, &b);              /* unterwegs: wird keinem zweiten Block angeboten */
        ngm_se_zurueck(&q, 5u);                             /* Block abgebrochen */
        unsigned w2 = ngm_se_wartend(&q);
        ngm_bau_start(&b, blk, ngm_tbs_bytes(0u));
        unsigned n3 = ngm_se_einbauen(&q, &b);
        ngm_se_gelegt(&q, 2u);
        ngm_se_runde_ende(&q);
        ngm_se_quittiert(&q, 5u);                           /* falscher Prozess: nichts geschieht */
        unsigned z2 = q.zahl;
        ngm_se_quittiert(&q, 2u);
        pruefe(e1 && e2 && n1 == 2u && arten == ((1u << NGM_SE_NACHF) | (1u << NGM_SE_KONFIG)) && w1 == 0u && b1 == 0u &&
               z1 == 2u && n2 == 0u && w2 == 2u && n3 == 2u && z2 == 2u && q.zahl == 0u, "se-c2",
               "Steuerelemente bleiben, bis ihr Block quittiert ist: gelegt 2, unterwegs nicht noch einmal (%u), nach dem "
               "Abbruch wieder wartend (%u) und neu gelegt (%u), nach der Quittung entfernt", n2, w2, n3);
    }

    /* --- Tonregel des UE-PL (C2-Naht §2.3, Beispiele §11 Nr. 4 – 6) im Modell des PHY-Ersatzes */
    {
        static pe_ue u;
        memset(&u, 0, sizeof u);
        u.reg_qart = NGM_QART_E;                            /* Nr. 4: Art E, SR-Ton 22, sr = 1 */
        u.reg_srton = 22;
        u.reg_srt1 = 1;
        u.reg_sr = 1;
        u.z[0] = u.z[1] = u.z[2] = 1;
        u.z3 = 1;
        u.ok[0] = u.ok[2] = 1;
        u.ok3 = 1;
        uint64_t m4 = pe_ue_ton(&u, 1, 1);
        int nr4 = m4 == ((1ULL << 0) | (1ULL << 4) | (1ULL << 6) | (1ULL << 22)) && !u.reg_sr && u.t2_akt && !u.z[0] && !u.z3;
        u.reg_qart = NGM_QART_B;                            /* Nr. 5: Art B */
        u.reg_sr = 1;
        u.z[0] = u.z[1] = u.z[2] = 1;
        u.ok[0] = u.ok[1] = u.ok[2] = 1;
        uint64_t m5a = pe_ue_ton(&u, 1, 1);                 /* alle richtig, mit SR: Ton 1 */
        int sr5a = u.reg_sr;
        u.reg_sr = 1;
        u.z[0] = u.z[1] = u.z[2] = 1;
        u.ok[0] = u.ok[2] = 1;
        uint64_t m5b = pe_ue_ton(&u, 1, 1);                 /* D1 falsch, mit SR: nur der SR-Ton */
        u.z[0] = u.z[1] = u.z[2] = 1;
        u.ok[0] = u.ok[2] = 1;
        uint64_t m5c = pe_ue_ton(&u, 1, 1);                 /* D1 falsch, ohne SR: kein Ton, aber PTT → KT */
        int kt5c = u.t2_akt;
        int nr5 = m5a == (1ULL << 1) && !sr5a && m5b == (1ULL << 22) && m5c == 0u && kt5c;
        u.reg_qart = NGM_QART_F;                            /* Nr. 6: Art F in T1 */
        u.z[1] = 1;
        u.ok[1] = 1;
        uint64_t m6a = pe_ue_ton(&u, 0, 1);                 /* nur D1 zugeteilt und richtig: Ton 2 */
        u.z[1] = 1;
        u.ok[1] = 1;
        u.e23 = 1;
        uint64_t m6b = pe_ue_ton(&u, 0, 1);                 /* in D2/D3 etwas zugeteilt: T1 bleibt leer */
        u.z[0] = 1;
        u.ok[0] = 1;
        uint64_t m6c = pe_ue_ton(&u, 1, 1);                 /* Art F sendet in T2 nie und wird nie KT */
        int nr6 = m6a == (1ULL << 2) && m6b == 0u && m6c == 0u && !u.t2_akt && !u.e23;
        u.reg_qart = NGM_QART_E;                            /* E in T1: nur die Anforderung, und nur mit sr_t1 */
        u.reg_sr = 1;
        u.z[0] = 1;
        u.ok[0] = 1;
        uint64_t m7a = pe_ue_ton(&u, 0, 1);
        int z7 = u.z[0];
        u.reg_sr = 1;
        u.reg_srt1 = 0;
        uint64_t m7b = pe_ue_ton(&u, 0, 1);
        u.reg_qart = NGM_QART_AUS;                          /* aus: keine Quittung, in T2 nichts */
        u.reg_srt1 = 1;
        uint64_t m7c = pe_ue_ton(&u, 1, 1);
        uint64_t m7d = pe_ue_ton(&u, 1, 0);
        int nr7 = m7a == (1ULL << 22) && z7 && m7b == 0u && m7c == 0u && m7d == 0u && !u.t2_akt;
        pruefe(nr4, "tonregel", "C2-Naht §11 Nr. 4 (Art E, SR-Ton 22): Töne 0, 4, 6, 22 in T2 (Maske 0x%llx), sr gelöscht, "
               "PTT angefordert", (unsigned long long)m4);
        pruefe(nr5, "tonregel", "C2-Naht §11 Nr. 5 (Art B): alle richtig mit SR → Ton 1; D1 falsch mit SR → nur Ton 22; ohne "
               "SR kein Ton, das UE ist trotzdem KT (0x%llx 0x%llx 0x%llx)", (unsigned long long)m5a,
               (unsigned long long)m5b, (unsigned long long)m5c);
        pruefe(nr6, "tonregel", "C2-Naht §11 Nr. 6 (Art F): D1 richtig → Ton 2 in T1; mit Zuteilung in D2/D3 bleibt T1 leer; "
               "in T2 nie (0x%llx 0x%llx 0x%llx)", (unsigned long long)m6a, (unsigned long long)m6b,
               (unsigned long long)m6c);
        pruefe(nr7, "tonregel", "Art E in T1: nur der SR-Ton und nur mit sr_t1, die Quittung bleibt für T2 stehen; Art "
               "\"aus\" und ein UE ohne Sendefreigabe senden nichts (0x%llx 0x%llx)", (unsigned long long)m7a,
               (unsigned long long)m7b);
    }

    /* --- Modellkurven: Kombination und Töne treffen die Tafeln der Messungen C2.1/C2.2 (C2 Teil 2) */
    {
        static const unsigned ST[3] = { 2, 10, 14 };
        double abw = 0.0;
        int ohne_rv0 = 1, gleich = 1;
        for (unsigned a = 0; a < 3u; a++)
            for (unsigned n = 1; n <= NGM_HARQ_SEND_MAX; n++) {
                unsigned s = ST[a];
                double p_ir = pe_komb_rest(0u, n, s, ngm_tafel_s10(s, n));        /* Folge rv 0, 2, 3, 1 */
                double p_wd = pe_komb_rest(1u, n, s, ngm_tafel_s10_wdh(s, n));    /* nur rv 0 */
                double p_1 = pe_komb_rest(0u, n, s, pe_hq1(0u, n, s));            /* 1 % */
                if (fabs(p_ir - 0.1) > abw) abw = fabs(p_ir - 0.1);
                if (fabs(p_wd - 0.1) > abw) abw = fabs(p_wd - 0.1);
                if (fabs(p_1 - 0.01) > abw) abw = fabs(p_1 - 0.01);
            }
        for (unsigned s = 0; s < NGM_STUFEN; s++) {
            if (s >= 2u && pe_komb_rest(3u, 1u, s, 40.0) < 1.0) ohne_rv0 = 0;       /* rv 2 allein: nie dekodierbar */
            if (pe_hq10(0u, 1u, s) != pe_lt10(s) || pe_hq1(0u, 1u, s) != pe_lt1(s)) gleich = 0;
            for (unsigned n = 1; n <= NGM_HARQ_SEND_MAX; n++)
                if (pe_hq10(0u, n, s) != ngm_tafel_s10(s, n) || pe_hq10(1u, n, s) != ngm_tafel_s10_wdh(s, n)) gleich = 0;
        }
        unsigned k0 = pe_komb_klasse(0x5u, 1u, 0), k1 = pe_komb_klasse(0x1u, 3u, 0), k2 = pe_komb_klasse(0xDu, 2u, 0);
        unsigned k3 = pe_komb_klasse(0xCu, 0u, 0), k4 = pe_komb_klasse(0x1u, 1u, 1);
        double r6 = pe_komb_rest(4u, 1u, 6u, 40.0), r5 = pe_komb_rest(4u, 1u, 5u, 40.0);
        double t1 = pe_ton_verfehlt(1u, NGM_TON_S1_DB[0]), t5 = pe_ton_verfehlt(5u, NGM_TON_S10_DB[4]);
        double ts = pe_ton_verfehlt_strecke(1u, 2.15), th = pe_ton_verfehlt(1u, 20.0);
        pruefe(abw < 1e-6 && ohne_rv0 && gleich && k0 == 0u && k1 == 1u && k2 == 2u && k3 == 3u && k4 == 4u && r6 == 1.0 &&
               r5 < 1e-6 && fabs(t1 - 0.01) < 0.001 && fabs(t5 - 0.1) < 0.005 && fabs(ts - 0.01) < 0.002 && th == 0.0 &&
               pe_ton_rate(0u) == NGM_TON_PFA && fabs(pe_ton_rate(1u) / NGM_TON_PFA - 1.0) < 0.02 &&
               fabs(pe_ton_rate(2u) / (2.0 * NGM_TON_PFA) - 1.0) < 0.02, "modell",
               "PHY-Ersatz mit den Kurven der Messungen C2.1/C2.2: 10 %% und 1 %% Restfehler nach n = 1 … 4 Sendungen genau "
               "an den Schwellen (Stufen 2, 10, 14; größte Abweichung %.1e); Klasse 0 und 1 = NGM_S10_N und NGM_S10_WDH_N, "
               "n = 1 = LT; rv 2 allein ab Stufe 2 nie dekodierbar, Rauschen im Puffer ab Stufe 6 nie; Klassenwahl 0 … 4; "
               "Verfehlrate eines Tons 1 %% bei %.2f dB (Rauschkanal) und 2,15 dB (Strecke: %.4f), fünf Töne 10 %% bei "
               "%.2f dB; falsche Quittung je Ressource = Fehlalarm eines Tons (E) bzw. zweier Töne (B/F) auf 2 %%", abw,
               NGM_TON_S1_DB[0], ts, NGM_TON_S10_DB[4]);
    }
}

/* ================================================================================================ 10 Prüfer C2 */
/* wie hp_fall, mit Tönen: Nutzer 3 (EK A) hat die Quittungsart qart_a, Nutzer 7 (EK B) die Art E; vor2 = Plan K − 2 */
static void hp_fall_c2(const char *text, const ngm_plan *p, const ngm_plan *vor, const ngm_plan *vor2, unsigned qart_a,
                       int erwartet)
{
    static const char *RN[HD_REGELN] = { "Worte", "Kennung", "Doppel", "Zuordnung", "SF0", "Anmeldung", "Halbduplex",
                                         "Klasse KT", "Regel a", "Regel g", "Art F" };
    hd_nutzer n[NGM_NUTZER_MAX];
    hd_stat st;
    memset(n, 0, sizeof n);
    memset(&st, 0, sizeof st);
    n[3].bekannt = 1;
    n[3].ek = EK_A;
    n[3].vorlauf = 49;
    n[3].ton = 1;
    n[3].qart = (int)qart_a;
    n[7].bekannt = 1;
    n[7].ek = EK_B;
    n[7].vorlauf = 49;
    n[7].ton = 1;
    n[7].qart = (int)NGM_QART_E;
    hd_pruefen_c2(&st, p, vor, vor2, n);
    int gut = (erwartet < 0) ? hd_verstoesse(&st) == 0u : st.v[erwartet] > 0u;
    pruefe(gut, "pruefer-c2", "%s → %s (Verstöße %llu%s%s)", text, erwartet < 0 ? "kein Verstoß" : RN[erwartet],
           (unsigned long long)hd_verstoesse(&st), st.erster[0] ? ": " : "", st.erster);
}

static void teil_pruefer_c2(void)
{
    ngm_plan p, v, v2;
    printf("10 Halbduplex-Prüfer mit T1/T2 gegen absichtlich falsche Pläne (Nutzer 3 = EK 0x0011 mit wechselnder "
           "Quittungsart, Nutzer 7 = EK 0x0022 Art E, Vorlauf 49)\n");
    /* A (Art E) hatte D0 in K − 1: sendet in T2 von UL K − 1 = DL K/0 und liest in K nur SE2 */
    hp_leer(&v2, 15);
    hp_leer(&v, 16);
    hp_wort(&v, 0, 2, EK_A, 0, 1, 5);
    hp_dl(&v, 0, EK_A, 5);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 2, EK_A, 0, 3, 5);
    hp_dl(&p, 0, EK_A, 5);
    hp_dl(&p, 1, EK_A, 5);
    hp_fall_c2("A (Art E) nach D0 in K − 1: Wort in SE2", &p, &v, &v2, NGM_QART_E, -1);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, EK_A, 0, 3, 5);
    hp_dl(&p, 0, EK_A, 5);
    hp_dl(&p, 1, EK_A, 5);
    hp_fall_c2("A (Art E) nach D0 in K − 1: Wort in SE1", &p, &v, &v2, NGM_QART_E, HD_KLASSE);
    hp_fall_c2("dasselbe mit Art B", &p, &v, &v2, NGM_QART_B, HD_KLASSE);
    hp_fall_c2("dasselbe mit Art F (sendet in T2 nie)", &p, &v, &v2, NGM_QART_F, -1);
    hp_fall_c2("dasselbe mit Art \"aus\"", &p, &v, &v2, NGM_QART_AUS, -1);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 0, EK_A, 0, 3, 5);
    hp_dl(&p, 0, EK_A, 5);
    hp_dl(&p, 1, EK_A, 5);
    hp_fall_c2("A (Art E) nach D0 in K − 1: Wort in SE0 liegt in der Tonsendung", &p, &v, &v2, NGM_QART_E, HD_HALBDUPLEX);
    /* D3 von K − 2 wird in T2 von UL K − 1 quittiert */
    hp_leer(&v2, 15);
    hp_wort(&v2, 0, 2, EK_A, 0, 8, 5);
    hp_dl(&v2, 3, EK_A, 5);
    hp_leer(&v, 16);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, EK_A, 1, 1, 3);
    hp_ul(&p, 0, EK_A, 3, 3);
    hp_fall_c2("A (Art E) nach D3 in K − 2: UL-Wort in SE1", &p, &v, &v2, NGM_QART_E, HD_KLASSE);
    hp_fall_c2("dasselbe ohne den Plan K − 2 (D3 unbekannt)", &p, &v, NULL, NGM_QART_E, -1);
    /* Rundsendung, die ein Nutzer in KT nicht lesen kann */
    hp_leer(&v2, 15);
    hp_leer(&v, 16);
    hp_wort(&v, 0, 2, EK_A, 0, 2, 5);
    hp_dl(&v, 1, EK_A, 5);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, NGM_EK_RUND, 0, 4, 2);
    hp_dl(&p, 2, NGM_EK_RUND, 2);
    hp_fall_c2("Rundsendung in SE1, A ist in KT", &p, &v, &v2, NGM_QART_E, HD_KLASSE);
    /* Regel (a) */
    hp_leer(&v, 16);
    hp_wort(&v, 0, 2, EK_A, 0, 8, 5);
    hp_dl(&v, 3, EK_A, 5);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, EK_A, 1, 4, 3);
    hp_ul(&p, 2, EK_A, 3, 3);
    hp_fall_c2("A (Art E) nach D3 in K − 1 bekommt U2 (wäre in K + 1 KTU)", &p, &v, &v2, NGM_QART_E, HD_REGEL_A);
    hp_fall_c2("dasselbe mit Art F", &p, &v, &v2, NGM_QART_F, -1);
    hp_leer(&v, 16);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, EK_A, 0, 4, 5);
    hp_dl(&p, 2, EK_A, 5);
    hp_wort(&p, 1, 0, EK_A, 1, 4, 3);
    hp_ul(&p, 2, EK_A, 3, 3);
    hp_fall_c2("A (Art B) bekommt D2 und U2 im selben Unterrahmen", &p, &v, &v2, NGM_QART_B, HD_REGEL_A);
    /* Regel (g) */
    hp_leer(&v, 16);
    hp_wort(&v, 0, 2, EK_A, 0, 8, 5);
    hp_dl(&v, 3, EK_A, 5);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 2, EK_A, 0, 2, 5);
    hp_dl(&p, 1, EK_A, 5);
    hp_fall_c2("A (Art B) nach D3 in K − 1 bekommt D1", &p, &v, &v2, NGM_QART_B, HD_REGEL_G);
    hp_fall_c2("dasselbe mit Art E (einzeln quittiert: erlaubt)", &p, &v, &v2, NGM_QART_E, -1);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 2, EK_A, 0, 8, 5);
    hp_dl(&p, 3, EK_A, 5);
    hp_fall_c2("A (Art B) nach D3 in K − 1 bekommt wieder nur D3", &p, &v, &v2, NGM_QART_B, -1);
    /* Art F */
    hp_leer(&v, 16);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, EK_A, 0, 4, 5);
    hp_dl(&p, 2, EK_A, 5);
    hp_fall_c2("A (Art F) bekommt D2", &p, &v, &v2, NGM_QART_F, HD_ART_F);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 1, EK_A, 0, 1, 5);
    hp_dl(&p, 0, EK_A, 5);
    hp_wort(&p, 1, 0, NGM_EK_RUND, 0, 8, 2);
    hp_dl(&p, 3, NGM_EK_RUND, 2);
    hp_fall_c2("A (Art F) bekommt D0, die Rundsendung steht in D3 (T1 bliebe leer)", &p, &v, &v2, NGM_QART_F, HD_ART_F);
    /* beide Richtungen mit T1: D0, D1 und U0, U1, Quittung in T1 zwischen U0 und U1 – das UE bleibt K0 */
    hp_leer(&v, 16);
    hp_wort(&v, 0, 2, EK_A, 0, 3, 5);
    hp_dl(&v, 0, EK_A, 5);
    hp_dl(&v, 1, EK_A, 5);
    hp_wort(&v, 1, 1, EK_A, 1, 3, 3);
    hp_ul(&v, 0, EK_A, 3, 3);
    hp_ul(&v, 1, EK_A, 3, 3);
    hp_leer(&p, 17);
    hp_wort(&p, 0, 0, EK_A, 0, 3, 5);
    hp_dl(&p, 0, EK_A, 5);
    hp_dl(&p, 1, EK_A, 5);
    hp_wort(&p, 1, 1, EK_A, 1, 3, 3);
    hp_ul(&p, 0, EK_A, 3, 3);
    hp_ul(&p, 1, EK_A, 3, 3);
    hp_fall_c2("A (Art F): D0, D1 und U0, U1 in jedem Unterrahmen, Worte in SE0 und SE1", &p, &v, &v2, NGM_QART_F, -1);
    hp_fall_c2("dasselbe mit Art E: nach D0/D1 in K − 1 ist A in KT", &p, &v, &v2, NGM_QART_E, HD_KLASSE);
}

/* ================================================================================================ 12 Kennzahlen C2 */
static void teil_c2_kennzahlen(void)
{
    printf("12 Kennzahlen C2 (je Szenario der Tafel SZ2)\n");
    printf("    Szenario          KT-Unterrahmen  Erstfehler DL %%   UL %%   Wdh DL/UL    Abbruch DL/UL  falsche Q.  Doppel"
           "  Töne/verfehlt  SR erkannt  Wechsel  Rahmen verloren/gesendet  DL B/s   UL B/s  SR-Laufzeit ms\n");
    for (unsigned s = 0; s < sizeof SZ2 / sizeof SZ2[0]; s++) {
        const kennung_lauf *x = &g_k2[s];
        printf("    %-15s %14llu %14.1f %6.1f %7llu/%-6llu %7llu/%-6llu %8llu %7llu %8llu/%-6llu %8llu %7llu %12llu/%-10llu "
               "%8.0f %8.0f %8.1f\n", SZ2[s].name, (unsigned long long)x->sf_kt,
               x->dl_erst_n ? 100.0 * (double)x->dl_erst_f / (double)x->dl_erst_n : 0.0,
               x->ul_erst_n ? 100.0 * (double)x->ul_erst_f / (double)x->ul_erst_n : 0.0, (unsigned long long)x->dl_wdh,
               (unsigned long long)x->ul_wdh, (unsigned long long)x->dl_abgebrochen, (unsigned long long)x->ul_abgebrochen,
               (unsigned long long)x->falschq, (unsigned long long)x->doppel, (unsigned long long)x->toene,
               (unsigned long long)x->verpasst, (unsigned long long)x->sr_erkannt, (unsigned long long)x->wechsel,
               (unsigned long long)x->rahmen_verloren, (unsigned long long)x->rahmen_gesendet, x->dl_bps, x->ul_bps,
               x->verz_ms);
    }
    /* C2.13: Rechenzeit des Planers mit Wiederholung. Am Gerät gemessen (ng/funk/c1_2026-11-28/ergebnis.txt:88; ein UE,
     * ohne Wiederholung, iperf3; vom Interrupt bis COMMIT, also samt den Registerzugriffen der Andockschicht): 93 µs im
     * Mittel, 323 µs höchstens, Budget 2,92 ms. Der Prüfstand misst nur ngm_bs_tick samt Blockbau und Spur. Verhältnis
     * Gerät/Prüfstand für ein UE ohne Wiederholung: 93 µs / Mittel von einzel_dl – obere Grenze für den Faktor ARM/PC,
     * weil die Registerzugriffe im Prüfstand fehlen. Geprüft wird wie in Teil 7 mit dem Faktor 30 (Schätzung C1.14). */
    printf("    Speicher der MAC (sizeof): BS %.2f MB (64 Nutzer zu je %.1f kB), UE %.1f kB\n",
           (double)sizeof(ngm_bs) / 1048576.0, (double)sizeof(ngm_nutzer) / 1024.0, (double)sizeof(ngm_ue) / 1024.0);
    {
        double c1_us = 0.0, faktor = 30.0, frist_us = 2920.0;
        for (unsigned s = 0; s < sizeof SZ / sizeof SZ[0]; s++)
            if (!strcmp(SZ[s].name, "einzel_dl")) c1_us = g_k[s].plan_mittel_us;
        double verh = c1_us > 0.0 ? 93.0 / c1_us : 0.0;
        printf("    Planer (ngm_bs_tick samt Blockbau) mit Wiederholung und Tönen auf diesem Rechner; zum Vergleich einzel_dl "
               "(ein UE, C1) %.1f µs im Mittel, am Gerät dieselbe Lage 93 µs vom Interrupt bis COMMIT → Verhältnis %.1f\n",
               c1_us, verh);
        printf("    Szenario          UE   Aufrufe   Mittel µs  größter µs | × %.1f (Gerät/Prüfstand): Mittel µs  größter µs | "
               "× 30 (Schätzung C1.14): Mittel ms  größter ms\n", verh);
        for (unsigned s = 0; s < sizeof SZ2 / sizeof SZ2[0]; s++) {
            const kennung_lauf *k = &g_k2[s];
            if (!SZ2[s].harq || (SZ2[s].n_ue != 1 && SZ2[s].n_ue != 36) || !k->plan_n) continue;
            if (SZ2[s].n_ue == 1 && strcmp(SZ2[s].name, "c2_dl_kt") && strcmp(SZ2[s].name, "c2_ul") &&
                strcmp(SZ2[s].name, "c2_beide_t1") && strcmp(SZ2[s].name, "c2_strecke90"))
                continue;
            printf("    %-15s %4d %9llu %10.1f %11.1f | %31.0f %11.0f | %32.2f %11.2f\n", SZ2[s].name, SZ2[s].n_ue,
                   (unsigned long long)k->plan_n, k->plan_mittel_us, k->plan_max_us, k->plan_mittel_us * verh,
                   k->plan_max_us * verh, k->plan_mittel_us * faktor / 1000.0, k->plan_max_us * faktor / 1000.0);
            if (SZ2[s].n_ue == 36)
                pruefe(k->plan_mittel_us * faktor < frist_us, "kennzahlen-c2",
                       "Planer bei 36 UE mit Wiederholung (%s) im Mittel %.1f µs × %.0f = %.2f ms < 2,92 ms (größter Wert "
                       "%.1f µs × %.0f = %.2f ms; auf dem PC gemessen, Ausreißer des Gastsystems möglich)", SZ2[s].name,
                       k->plan_mittel_us, faktor, k->plan_mittel_us * faktor / 1000.0, k->plan_max_us, faktor,
                       k->plan_max_us * faktor / 1000.0);
        }
    }
}

/* ================================================================================================ 13 Preis der Schleife */
/* C2.13 (Plan §5.2: "Durchsatzpreis der äußeren Schleife"): ein UE, eine Richtung voll. Gemessen wird der Durchsatz am
 * TAP (Unterrahmen 200 … 1000 = 13,6 s) für
 *   C1        ohne Wiederholung (DL: gemeldete Kanalgüte mit Δ −1 dB; UL: Schleife auf 1 %)
 *   Schleife  mit Wiederholung und Tönen, Stufe aus der äußeren Schleife auf 10 % Erstfehler (H14)
 *   fest      mit Wiederholung und Tönen, Stufe fest; alle Stufen von drei unter bis drei über der Stufe, die die Schleife
 *             am häufigsten wählt – die beste davon ist der Bezug.
 * Preis der Schleife = 1 − Schleife / beste feste Stufe: was das Pendeln der Schleife (+0,1/−0,9 dB bei zwei bis drei
 * Unterrahmen Verzug) gegen die im Nachhinein beste feste Wahl kostet. Auf der Strecke mit Schwund gibt es keine feste
 * Stufe, die immer passt – dort kann die Schleife auch gewinnen (negativer Preis). */
typedef struct {
    double   bps, erst;                 /* Durchsatz am TAP, Erstfehlerrate beim Empfänger */
    unsigned stufe;                     /* am häufigsten benutzte Stufe */
    uint64_t verloren, gesendet;
} preis_lauf;

static int preis_fahren(int ul, int harq, double snr, int profil, unsigned fest, uint64_t saat, preis_lauf *x)
{
    static te_welt te;
    szenario sz;
    lauf *L = &g_l;
    pe_welt *w = &g_w;
    te_ergebnis e;
    memset(&sz, 0, sizeof sz);
    memset(x, 0, sizeof *x);
    sz.name = "preis";
    sz.n_ue = 1;
    sz.dauer = 1000;
    sz.dl_last = ul ? 0 : -1;
    sz.ul_last = ul ? -1 : 0;
    sz.rmin = 60;
    sz.rmax = 1514;
    sz.snr_lo = sz.snr_hi = snr;
    sz.profil = profil;
    sz.huelle_hz = 90;
    sz.laufzeit = 14.4;
    sz.mess_ab = 200;
    sz.harq = sz.ton = harq;
    if (ul) sz.stufe_fest_ul = fest;
    else sz.stufe_fest_dl = fest;
    if (aufbauen(L, w, &te, &sz, saat, 1000u + AUSLAUF_MAX) != 0) {
        te_frei(&te);
        return -1;
    }
    fahren(w, &te, 1000u);
    te_auswerten(&te, &e);
    x->bps = (double)(ul ? L->bytes_ul1 - L->bytes_ul0 : L->bytes_dl1 - L->bytes_dl0) / (800.0 * SF_S);
    uint64_t en = 0, ef = 0, best = 0;
    for (unsigned s = 0; s < NGM_STUFEN; s++) {
        uint64_t n = ul ? w->ul_n[s] : w->dl_n[s];
        en += n;
        ef += ul ? w->ul_f[s] : w->dl_f[s];
        if (n > best) {
            best = n;
            x->stufe = s;
        }
    }
    if (harq) {
        en = ul ? w->ul_erst_n : w->dl_erst_n;
        ef = ul ? w->ul_erst_f : w->dl_erst_f;
    }
    x->erst = en ? (double)ef / (double)en : 0.0;
    x->verloren = e.verloren;
    x->gesendet = e.gesendet;
    int ok = hd_verstoesse(&L->hd) == 0u && e.fehlt == 0u && e.trotz_verlust == 0u && e.doppelt == 0u && e.reihenfolge == 0u;
    abbauen(w, &te);
    return ok ? 0 : -2;
}

/* beide Richtungen voll, ein UE: Durchsatz je Richtung mit der Quittungsart qart_fest (0 = Regel h) bzw. ohne
 * Wiederholung (harq = 0) */
static int beide_fahren(int harq, unsigned qart_fest, double snr, uint64_t saat, double *dl, double *ul, uint64_t *kt)
{
    static te_welt te;
    szenario sz;
    lauf *L = &g_l;
    pe_welt *w = &g_w;
    te_ergebnis e;
    memset(&sz, 0, sizeof sz);
    sz.name = "beide";
    sz.n_ue = 1;
    sz.dauer = 1000;
    sz.dl_last = sz.ul_last = -1;
    sz.rmin = 60;
    sz.rmax = 1514;
    sz.snr_lo = sz.snr_hi = snr;
    sz.laufzeit = 14.4;
    sz.mess_ab = 200;
    sz.harq = sz.ton = harq;
    sz.qart_fest = qart_fest;
    if (aufbauen(L, w, &te, &sz, saat, 1000u + AUSLAUF_MAX) != 0) {
        te_frei(&te);
        return -1;
    }
    fahren(w, &te, 1000u);
    te_auswerten(&te, &e);
    *dl = (double)(L->bytes_dl1 - L->bytes_dl0) / (800.0 * SF_S);
    *ul = (double)(L->bytes_ul1 - L->bytes_ul0) / (800.0 * SF_S);
    *kt = L->kt_bis - L->kt_ab;
    int ok = hd_verstoesse(&L->hd) == 0u && e.fehlt == 0u && e.trotz_verlust == 0u && e.doppelt == 0u && e.reihenfolge == 0u;
    abbauen(w, &te);
    return ok ? 0 : -2;
}

static void teil_preis(void)
{
    static const struct {
        double snr;
        int    profil;
    } P[] = { { 4, 0 }, { 8, 0 }, { 12, 0 }, { 16, 0 }, { 20, 0 }, { 24, 0 }, { 15, 2 }, { 25, 2 } };
    int alle = 1;
    double preis_max = -1e9, preis_sum = 0.0, c1_sum = 0.0;
    unsigned n = 0;
    printf("13 Durchsatzpreis der äußeren Schleife (ein UE, eine Richtung voll, Rahmen 60 … 1514 Byte, Messung 800 Unterrahmen "
           "= 13,6 s, B/s am TAP)\n");
    printf("    Strecke          Richtung |  C1 ohne Wdh.: B/s  Fehler %%  verl. Rahmen | Schleife 10 %%: B/s  Erstfehler %%  Stufe  "
           "verl. Rahmen | beste feste Stufe mit Wdh.: Stufe   B/s  Erstfehler %% | Preis der Schleife | Schleife gegen C1\n");
    for (unsigned i = 0; i < sizeof P / sizeof P[0]; i++)
        for (int ul = 0; ul < 2; ul++) {
            preis_lauf c1, sl, f, fb;
            uint64_t saat = 0x9E15ULL + 131ULL * i + (uint64_t)ul;
            memset(&fb, 0, sizeof fb);
            if (preis_fahren(ul, 0, P[i].snr, P[i].profil, 0, saat, &c1) != 0) alle = 0;
            if (preis_fahren(ul, 1, P[i].snr, P[i].profil, 0, saat, &sl) != 0) alle = 0;
            unsigned lo = sl.stufe > 3u ? sl.stufe - 3u : 0u, hi = sl.stufe + 3u < NGM_STUFEN ? sl.stufe + 3u : NGM_STUFEN - 1u;
            for (unsigned s = lo; s <= hi; s++) {
                if (preis_fahren(ul, 1, P[i].snr, P[i].profil, s + 1u, saat, &f) != 0) alle = 0;
                if (f.bps > fb.bps) {
                    fb = f;
                    fb.stufe = s;
                }
            }
            double preis = fb.bps > 0.0 ? 1.0 - sl.bps / fb.bps : 0.0, gegen = c1.bps > 0.0 ? sl.bps / c1.bps - 1.0 : 0.0;
            if (preis > preis_max) preis_max = preis;
            preis_sum += preis;
            c1_sum += gegen;
            n++;
            printf("    %s %2.0f dB %s | %18.0f %9.2f %6llu/%-6llu | %18.0f %13.1f %6u %6llu/%-6llu | %32u %7.0f %13.1f | %16.1f %% | "
                   "%+15.1f %%\n", P[i].profil ? "Strecke 90 Hz" : "konstant     ", P[i].snr, ul ? "UL" : "DL", c1.bps,
                   100.0 * c1.erst, (unsigned long long)c1.verloren, (unsigned long long)c1.gesendet, sl.bps, 100.0 * sl.erst,
                   sl.stufe, (unsigned long long)sl.verloren, (unsigned long long)sl.gesendet, fb.stufe, fb.bps,
                   100.0 * fb.erst, 100.0 * preis, 100.0 * gegen);
        }
    /* Quittungsart und Verkehr in beiden Richtungen: mit Art E oder B ist das UE nach jedem DL-Wort in Klasse KT und
     * liest im folgenden Unterrahmen nur ein Wort (SE2) – DL und UL teilen es sich. Art F (D0, D1 und U0, U1 in jedem
     * Unterrahmen, Quittung in T1) trägt dann mehr, obwohl sie nur zwei DL-Schlitze nutzt. Regel (h) wählt die Art nach
     * dem SNR, nicht nach dem Verkehr. */
    printf("    Verkehr in beiden Richtungen voll, ein UE, 22 dB konstant: Quittungsart → B/s DL + UL (Unterrahmen in KT von "
           "800)\n");
    {
        static const struct {
            int         harq;
            unsigned    qart;
            const char *name;
        } B[] = { { 0, 0, "C1 ohne Wiederholung" }, { 1, 0, "Regel (h)" }, { 1, NGM_QART_E + 1u, "fest E" },
                  { 1, NGM_QART_B + 1u, "fest B" }, { 1, NGM_QART_F + 1u, "fest F" } };
        for (unsigned i = 0; i < sizeof B / sizeof B[0]; i++) {
            double dl = 0.0, ul = 0.0;
            uint64_t kt = 0;
            if (beide_fahren(B[i].harq, B[i].qart, 22.0, 0xBE1DEULL + i, &dl, &ul, &kt) != 0) alle = 0;
            printf("      %-22s %8.0f + %8.0f = %8.0f B/s (%llu)\n", B[i].name, dl, ul, dl + ul, (unsigned long long)kt);
        }
    }
    pruefe(alle && n > 0u && preis_max <= 0.35, "preis",
           "%u Lagen: Preis der äußeren Schleife gegen die beste feste Stufe im Mittel %.1f %%, höchstens %.1f %% (Grenze "
           "35 %%); Durchsatz mit Wiederholung und Schleife gegen C1 im Mittel %+.1f %%; alle Läufe ohne Verstoß gegen die "
           "Planregeln, kein Rahmen fehlt, doppelt oder außer der Reihe", n, n ? 100.0 * preis_sum / (double)n : 0.0,
           100.0 * preis_max, n ? 100.0 * c1_sum / (double)n : 0.0);
}

/* ================================================================================================ 15 C3 einzeln */
static void teil_c3_einzeln(const char *pfad_dci)
{
    static pe_welt dek;
    printf("15 C3 einzeln: Kode T3 (C3-Naht §15), Systemblock, Anfrage, SW_TAB, Zeitvorhalt, Schwellen T3 fest, "
           "Modellkurven, BS und UE an der neuen Anmeldung\n");
    int dek_ok = (pe_init(&dek, 1u) == 0 && dek.ra_inv_da) ? 1 : 0;

    /* --- Steuerwort mit T3: die drei Vektoren der C3-Naht §15 Nr. 1; die ersten 72 Ringbit sind der Ring T2 */
    {
        static const struct {
            uint32_t nutz;
            uint16_t ek;
            uint64_t blk;
            uint8_t  ring[NGM_RING_LEN_T3];
        } W[3] = {
            { 0x8A153u, 0x1234u, 0x8A153FF4CULL,
              { 0xa9, 0x52, 0xde, 0xf8, 0x37, 0x1b, 0xee, 0xcc, 0x1c, 0x61, 0x7a, 0x89, 0x69, 0x03 } },
            { 0x48C24u, 0xFFFEu, 0x48C24192DULL,
              { 0xad, 0x09, 0xf4, 0x75, 0x0c, 0x00, 0x29, 0xb7, 0x6c, 0xc7, 0xa3, 0x1d, 0x8b, 0x09 } },
            { 0x3CA70u, 0x1234u, 0x3CA70CC6CULL,
              { 0x85, 0x4a, 0x38, 0x55, 0xa5, 0x90, 0x7f, 0xc7, 0x3e, 0xb7, 0x1d, 0x65, 0xc9, 0x0b } },
        };
        unsigned gut = 0;
        for (unsigned i = 0; i < 3u; i++) {
            uint8_t r3[NGM_RING_BYTES], r2[NGM_RING_BYTES];
            uint64_t b = ngm_dci_block(W[i].nutz, W[i].ek);
            if (b == W[i].blk && ngm_dci_ring_t3(b, r3) == NGM_RING_BITS_T3 && ngm_dci_ring(b, r2) == NGM_RING_BITS &&
                !memcmp(r3, W[i].ring, NGM_RING_LEN_T3) && r3[14] == 0u && r3[15] == 0u && !memcmp(r3, r2, NGM_RING_LEN) &&
                r2[9] == 0u && pe_dekodieren(&dek, r3) == b)
                gut++;
        }
        pruefe(ngm_dci_selbsttest_c3() == 0 && gut == 3u && NGM_RING_BITS == 72u && NGM_RING_BITS_T3 == 108u, "t3",
               "C3-Naht §15 Nr. 1, 4: %u von 3 Steuerworten mit Kode T3 – Block, Ring 108 bit in 14 Byte (14, 15 = 0), die "
               "ersten 72 bit = Ring T2; Tafeln perm_36/64/34 mit den Prüfsummen 15759/6621/16758; ngm_dci_ring bleibt T2 "
               "mit 72 bit", gut);
    }

    /* --- Systemblock: die zwei Vektoren der C3-Naht §15 Nr. 2, Paket Typ 11, Block aus lauter Nullen */
    {
        static const uint8_t R1[NGM_SB_RING_BYTES] = { 0xdc, 0x42, 0x5b, 0x5e, 0x69, 0x56, 0x59, 0xc4, 0x84, 0xc7, 0x8c, 0x19,
                                                       0x3d, 0x1a, 0x12, 0xcd, 0x97, 0x48, 0xc1, 0x9d, 0xef, 0xdb, 0xc6, 0x82 };
        static const uint8_t R2[NGM_SB_RING_BYTES] = { 0x81, 0x44, 0x51, 0xdb, 0xde, 0x5a, 0x91, 0x99, 0x4c, 0x9e, 0xdf, 0x0f,
                                                       0x99, 0x41, 0x41, 0x43, 0x08, 0x84, 0xd6, 0xc7, 0x1c, 0xd9, 0x44, 0xd3 };
        static const uint8_t PK[8] = { 0xb3, 0xd9, 0x00, 0x20, 0x64, 0x29, 0x01, 0x5a };
        ngm_sb a = { 0x5A, 1, 10, 22, 1, 0, 0, 1 }, b = { 0xFF, 0xA5, 63, 0, 3, 7, 1, 0 }, c;
        uint8_t r1[NGM_SB_RING_BYTES], r2[NGM_SB_RING_BYTES];
        uint64_t n1 = ngm_sb_pack(&a), n2 = ngm_sb_pack(&b), b1 = ngm_sb_block(n1), b2 = ngm_sb_block(n2);
        unsigned l1 = ngm_sb_ring(b1, r1), l2 = ngm_sb_ring(b2, r2);
        int pk = 1;
        for (unsigned i = 0; i < 8u; i++) pk &= ((uint8_t)(b1 >> (8u * i)) == PK[i]) ? 1 : 0;
        memset(&c, 0, sizeof c);
        ngm_sb_unpack(n2, &c);
        pruefe(n1 == 0x5A0129642000ULL && b1 == 0x5A0129642000D9B3ULL && n2 == 0xFFA5FC0FC000ULL &&
               b2 == 0xFFA5FC0FC000B796ULL && l1 == NGM_SB_RING_BITS && l2 == NGM_SB_RING_BITS &&
               !memcmp(r1, R1, NGM_SB_RING_BYTES) && !memcmp(r2, R2, NGM_SB_RING_BYTES) && pk && !memcmp(&b, &c, sizeof b) &&
               ngm_sb_nutz(b1) == n1 && ngm_sb_pruefen(b1) && ngm_sb_pruefen(b2) && !ngm_sb_pruefen(b1 ^ 0x10000ULL) &&
               !ngm_sb_pruefen(b1 ^ 1ULL) && !ngm_sb_pruefen(0u), "sb",
               "C3-Naht §15 Nr. 2: Systemblock rahmen 0x5A/Zelle 1/… → 0x5A0129642000D9B3, zweiter 0xFFA5FC0FC000B796; Ringe "
               "192 bit; Nutzbytes des Pakets Typ 11 b3 d9 00 20 64 29 01 5a; Felder hin und zurück; ein gekipptes Bit und der "
               "Block aus lauter Nullen sind ungültig (%d %d)", ngm_sb_pruefen(b1), ngm_sb_pruefen(0u));
    }

    /* --- Anfrage: die zwei Vektoren der C3-Naht §15 Nr. 3, Paket Typ 12, Umkehrung des Rings im PHY-Ersatz */
    {
        static const uint8_t R1[13] = { 0x3e, 0x6d, 0xae, 0x72, 0xe6, 0x34, 0xd1, 0x72, 0x1e, 0x0c, 0x39, 0xed, 0x3b };
        static const uint8_t R2[13] = { 0x21, 0x88, 0x12, 0x03, 0x80, 0x22, 0x0c, 0x0c, 0x8d, 0x02, 0x18, 0x21, 0x05 };
        static const uint8_t PK[5] = { 0xcd, 0xbc, 0x37, 0xaf, 0x02 };
        uint8_t r1[NGM_RING_BYTES], r2[NGM_RING_BYTES];
        uint32_t n1 = ngm_ra_pack(0xABCDEFu, 0u), n2 = ngm_ra_pack(0x000001u, 1u), k = 0;
        uint64_t b1 = ngm_ra_block(n1), b2 = ngm_ra_block(n2);
        unsigned l1 = ngm_ra_ring(b1, r1), l2 = ngm_ra_ring(b2, r2), anl = 9;
        int pk = 1;
        for (unsigned i = 0; i < 5u; i++) pk &= ((uint8_t)(b1 >> (8u * i)) == PK[i]) ? 1 : 0;
        ngm_ra_unpack(ngm_ra_nutz(b2), &k, &anl);
        pruefe(n1 == 0x2AF37BCu && b1 == 0x2AF37BCCDULL && n2 == 0x5u && b2 == 0x55AULL && l1 == NGM_RA_RING_BITS &&
               l2 == NGM_RA_RING_BITS && !memcmp(r1, R1, 13) && !memcmp(r2, R2, 13) && r1[13] == 0u && r1[14] == 0u &&
               r1[15] == 0u && pk && k == 1u && anl == 1u && ngm_ra_pruefen(b1) && ngm_ra_pruefen(b2) &&
               !ngm_ra_pruefen(b1 ^ 0x100ULL) && !ngm_ra_pruefen(0u) && dek_ok && pe_ra_dekodieren(&dek, r1) == b1 &&
               pe_ra_dekodieren(&dek, r2) == b2, "ra",
               "C3-Naht §15 Nr. 3: Anfrage Kennung 0xABCDEF/Anlass 0 → 0x2AF37BCCD, Kennung 1/Anlass 1 → 0x55A; Ringe 102 bit "
               "in 13 Byte; Nutzbytes des Pakets Typ 12 cd bc 37 af 02; Block aus lauter Nullen ungültig; der PHY-Ersatz "
               "rechnet den Ring zurück (Rang 34: %d)", dek_ok);
    }

    /* --- Prüfvektoren aus ng/sim/steuer.py (dci_vektoren.py → c3_vektoren.txt neben dci_vektoren.txt) */
    {
        char pfad[600], z[256];
        const char *schraeg = strrchr(pfad_dci, '/');
        size_t dir = schraeg ? (size_t)(schraeg - pfad_dci) + 1u : 0u;
        unsigned nw = 0, ns = 0, nr = 0, gw = 0, gs = 0, gr = 0, schlecht = 0;
        if (dir > sizeof pfad - 32u) dir = 0u;
        memcpy(pfad, pfad_dci, dir);
        strcpy(pfad + dir, "c3_vektoren.txt");
        FILE *f = fopen(pfad, "r");
        if (!f) {
            pruefe(0, "t3", "Prüfvektoren %s nicht lesbar", pfad);
        } else {
            while (fgets(z, sizeof z, f)) {
                char art = 0, f1[80] = "", f2[80] = "", f3[80] = "", f4[80] = "";
                if (z[0] == '#' || z[0] == '\n') continue;
                int m = sscanf(z, " %c %79s %79s %79s %79s", &art, f1, f2, f3, f4);
                if (art == 'W' && m == 5) {
                    uint8_t soll[NGM_RING_LEN_T3], ring[NGM_RING_BYTES];
                    uint64_t blk = strtoull(f3, NULL, 16);
                    uint64_t b = ngm_dci_block((uint32_t)strtoul(f2, NULL, 16), (uint16_t)strtoul(f1, NULL, 16));
                    nw++;
                    if (b == blk && hex_bytes(f4, soll, NGM_RING_LEN_T3) == 0 && ngm_dci_ring_t3(b, ring) == NGM_RING_BITS_T3 &&
                        !memcmp(ring, soll, NGM_RING_LEN_T3))
                        gw++;
                } else if (art == 'S' && m == 4) {
                    uint8_t soll[NGM_SB_RING_BYTES], ring[NGM_SB_RING_BYTES];
                    uint64_t blk = strtoull(f2, NULL, 16), b = ngm_sb_block(strtoull(f1, NULL, 16));
                    ns++;
                    if (b == blk && hex_bytes(f3, soll, NGM_SB_RING_BYTES) == 0 && ngm_sb_ring(b, ring) == NGM_SB_RING_BITS &&
                        !memcmp(ring, soll, NGM_SB_RING_BYTES) && ngm_sb_pruefen(b))
                        gs++;
                } else if (art == 'R' && m == 4) {
                    uint8_t soll[13], ring[NGM_RING_BYTES];
                    uint64_t blk = strtoull(f2, NULL, 16), b = ngm_ra_block((uint32_t)strtoul(f1, NULL, 16));
                    nr++;
                    if (b == blk && hex_bytes(f3, soll, 13u) == 0 && ngm_ra_ring(b, ring) == NGM_RA_RING_BITS &&
                        !memcmp(ring, soll, 13) && ngm_ra_pruefen(b) && pe_ra_dekodieren(&dek, ring) == b)
                        gr++;
                } else {
                    schlecht++;
                }
            }
            fclose(f);
            pruefe(nw >= 60u && ns >= 60u && nr >= 60u && gw == nw && gs == ns && gr == nr && schlecht == 0u, "t3",
                   "c3_vektoren.txt (steuer.py, Kode T3): Steuerworte %u von %u, Systemblöcke %u von %u, Anfragen %u von %u "
                   "– Block und Ring gleich; %u unlesbare Zeilen", gw, nw, gs, ns, gr, nr, schlecht);
        }
    }

    /* --- SW_TAB mit Systemblock (C3-Naht §15 Nr. 5), Zeitvorhalt (§15 Nr. 6), Schwellen "T3 fest" (N14) */
    {
        static ngm_plan p;
        int lage = 1;
        memset(&p, 0, sizeof p);
        p.sw[0].gueltig = 1;
        p.sw[0].kand = 4;
        p.ring_l = (uint8_t)NGM_RING_BITS_T3;
        uint32_t ohne = ngm_sw_tab_wort(&p);
        p.sb.gueltig = 1;
        uint32_t mit = ngm_sw_tab_wort(&p);
        for (int l8 = 0; l8 <= 8 * NGM_TA_MAX - 4; l8++) {  /* jede Verspätung, deren Zeitvorhalt in 0 … 280 liegt */
            int ta9 = ngm_ta9(l8 / 8, l8 % 8), lage8 = l8 - 8 * ngm_regel_ta_abtastwerte(ta9);
            if (ta9 != l8 + 4 || lage8 < -8 || lage8 > -1) lage = 0;
        }
        pruefe(mit == 0xC06C100Cu && ohne == 0x006C000Cu && ngm_ta9(14, 3) == 119 && ngm_ta9(15, -5) == 119 &&
               ngm_regel_ta_abtastwerte(119) == 15 && ngm_ta9(0, -4) == 0 && ngm_ta9(35, 0) == -1 && ngm_ta9(35, -4) == 280 &&
               ngm_ta9(-1, 3) == -1 && ngm_ta9(0, -5) == -1 && lage, "naht-c3",
               "C3-Naht §15 Nr. 5, 6: SW_TAB mit AL3-Wort und Systemblock 0x%08x (Soll 0xC06C100C), ohne 0x%08x (0x006C000C); "
               "Zeitvorhalt: rach_timing 14 mit τ8 +3 und 15 mit −5 → 119 → TIMING_ADVANCE 15; 0 mit −4 → 0; 35 mit 0 → "
               "abgewiesen; für jede Verspätung 0 … 276 Achtel liegt die Zeitlage danach in −8 … −1 (%d)",
               (unsigned)mit, (unsigned)ohne, lage);
        /* C3.13: die in C3.3 direkt gemessenen Schwellen (steuer_c3.txt Teil 3; davor die Ableitung von C3.1 mit
         * K0 3,1/0,0/−1,6 und KU 3,0/0,1) – 3,15 dB an K0 und 2,95 dB an KU liegen zwischen altem und neuem Wert */
        pruefe(ngm_al_schwelle_kode(NGM_KODE_T3, NGM_K0, 1u) == 3.2 && ngm_al_schwelle_kode(NGM_KODE_T3, NGM_K0, 2u) == 0.0 &&
               ngm_al_schwelle_kode(NGM_KODE_T3, NGM_K0, 3u) == -1.5 && ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KU, 1u) == 2.9 &&
               ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KU, 2u) == 0.1 && ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KT, 1u) == 3.1 &&
               ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KT, 2u) > 1e8 && ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KU, 3u) > 1e8 &&
               ngm_al_schwelle_kode(NGM_KODE_T2, NGM_K0, 1u) == 3.5 &&
               ngm_al_schwelle_kode(NGM_KODE_T2, NGM_KU, 2u) == NGM_SCHWELLE_KU_DB &&
               ngm_al_bedarf_kode(NGM_KODE_T3, 3.05, NGM_K0) == 2u && ngm_al_bedarf_kode(NGM_KODE_T3, 3.05, NGM_KU) == 1u &&
               ngm_al_bedarf_kode(NGM_KODE_T3, 3.15, NGM_K0) == 2u && ngm_al_bedarf_kode(NGM_KODE_T3, 3.25, NGM_K0) == 1u &&
               ngm_al_bedarf_kode(NGM_KODE_T3, 2.95, NGM_KU) == 1u && ngm_al_bedarf_kode(NGM_KODE_T3, 2.85, NGM_KU) == 2u &&
               ngm_al_bedarf_kode(NGM_KODE_T3, 0.05, NGM_KU) == 3u && ngm_al_bedarf_kode(NGM_KODE_T3, 0.0, NGM_K0) == 2u &&
               ngm_al_bedarf_kode(NGM_KODE_T3, -1.0, NGM_K0) == 3u && ngm_al_bedarf_kode(NGM_KODE_T2, 3.45, NGM_K0) == 2u &&
               ngm_al_bedarf_kode(NGM_KODE_T3, NAN, NGM_K0) == 3u, "kandidat-c3",
               "Bündelung mit den Schwellen T3 fest (N14, gemessen in C3.3, steuer_c3.txt Teil 3): K0 %+.1f/%.1f/%.1f, KU "
               "%+.1f/%+.1f, KT %+.1f dB (Soll +3,2/0,0/−1,5, +2,9/+0,1, +3,1); die Tafel T2 gilt unverändert für kode_t3 = 0 "
               "(K0 AL1 %.1f, KU AL2 %.1f)",
               ngm_al_schwelle_kode(NGM_KODE_T3, NGM_K0, 1u), ngm_al_schwelle_kode(NGM_KODE_T3, NGM_K0, 2u),
               ngm_al_schwelle_kode(NGM_KODE_T3, NGM_K0, 3u), ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KU, 1u),
               ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KU, 2u), ngm_al_schwelle_kode(NGM_KODE_T3, NGM_KT, 1u),
               ngm_al_schwelle_kode(NGM_KODE_T2, NGM_K0, 1u), ngm_al_schwelle_kode(NGM_KODE_T2, NGM_KU, 2u));
    }

    /* --- PHY-Ersatz: Kurven T3 und die Strecke mit periodischer Verstärkung (Profil 3) */
    {
        static pe_ue a, b;
        double abw = 0.0, summe = 0.0, lo = 1e9, hi = -1e9;
        memset(&a, 0, sizeof a);
        memset(&b, 0, sizeof b);
        a.snr_db = b.snr_db = 10.0;
        a.huelle_phase = b.huelle_phase = 0.7;
        a.profil = 2;
        a.huelle_hz = 90.0;
        b.profil = 3;
        b.schwund_sf = 1.0 / (90.0 * 0.017);                /* dieselbe Periode wie Profil 2 mit 90 Hz */
        b.schwund_hub = 1.0;
        for (uint32_t K = 0; K < 200u; K++)
            for (int sy = 0; sy < 64; sy += 7) {
                double d = fabs(pe_snr(&a, K, sy, 0) - pe_snr(&b, K, sy, 0));
                if (d > abw) abw = d;
            }
        b.schwund_sf = 50.0;                                /* 20 volle Perioden */
        for (uint32_t K = 0; K < 1000u; K++) {
            double g = pe_snr(&b, K, 0, 0) - 10.0;
            summe += pow(10.0, g / 10.0);
            if (g < lo) lo = g;
            if (g > hi) hi = g;
        }
        b.schwund_hub = 0.0;
        double flach = pe_snr(&b, 17u, 5, 0);
        /* C3.13: die Kurven sind die Messungen C3.3 (steuer_c3.txt) und C3.2 (sync.txt, sync_thr.txt Teil R). Geprüft
         * sind die 1-%-Punkte und je Kurve ein gemessener Punkt daneben (Rohdaten steuer_c3.txt: Systemblock (ii-n) bei
         * −3,0 dB 3548 von 102000, Anfrage (ii) bei −4,0 dB 13911 von 200000, Wort AL1 SE0 K0 (ii-n) bei +2,5 dB 2856
         * von 120000) auf 10 % seines Werts; die Akquisition des Bursts an den Messpunkten 0 und +2 dB und dazwischen */
        double sb30 = pe_sb_fehler(-3.0), ra40 = pe_ra_fehler(-4.0), w25 = pe_wort_fehler_t3(NGM_KAND_SE0, 0u, 2.5);
        pruefe(abw < 1e-6 && fabs(summe / 1000.0 - 1.0) < 0.02 && lo < -9.0 && lo > -10.0 && hi > 2.0 && hi < 2.4 &&
               fabs(flach - 10.0) < 1e-9 && fabs(pe_wort_fehler_t3(NGM_KAND_SE2, 0u, 3.11) - 0.01) < 1e-9 &&
               fabs(pe_wort_fehler_t3(NGM_KAND_SE012, 0u, -1.59) - 0.01) < 1e-9 &&
               fabs(pe_wort_fehler_t3(NGM_KAND_SE01, 1u, 0.08) - 0.01) < 1e-9 &&
               fabs(pe_wort_fehler_t3(NGM_KAND_SE2, 2u, 3.04) - 0.01) < 1e-9 &&
               pe_wort_fehler_t3(NGM_KAND_SE2, 1u, 20.0) == 1.0 && pe_wort_fehler_t3(NGM_KAND_SE0, 2u, 20.0) == 1.0 &&
               fabs(pe_sb_fehler(-2.40) - 0.01) < 1e-9 && fabs(pe_ra_fehler(-3.01) - 0.01) < 1e-9 &&
               fabs(sb30 / (3548.0 / 102000.0) - 1.0) < 0.1 && fabs(ra40 / (13911.0 / 200000.0) - 1.0) < 0.1 &&
               fabs(w25 / (2856.0 / 120000.0) - 1.0) < 0.1 &&
               fabs(pe_ra_verpasst(0.0) - 0.492) < 1e-9 && fabs(pe_ra_verpasst(2.0) - 0.048) < 1e-9 &&
               fabs(pe_ra_verpasst(1.0) - 0.270) < 1e-9 && pe_ra_verpasst(-6.5) == 1.0 && pe_ra_verpasst(6.0) == 0.0 &&
               pe_ra_verpasst(30.0) == 0.0 && fabs(pe_ra_verpasst_satz(1u, 0.0) - 0.100) < 1e-9 &&
               fabs(pe_ra_verpasst_satz(1u, -2.0) - 0.531) < 1e-9 && pe_ra_verpasst_satz(1u, 0.0) < pe_ra_verpasst(0.0) &&
               pe_wort_fehler_t3(NGM_KAND_SE012, 0u, -1.59) < pe_wort_fehler(NGM_KAND_SE012, 0, -1.59), "modell-c3",
               "PHY-Ersatz: Profil 3 mit Periode 1/(90·0,017) und Hub 1 = Profil 2 mit 90 Hz (größte Abweichung %.1e dB), "
               "mittlere Verstärkung %.3f, Hub %.1f … %+.1f dB (Rechnung −9,4 … +2,2), Hub 0 konstant; Kurven T3 aus C3.3: "
               "Wort K0/SE2 1 %% bei +3,11 dB, AL3 bei −1,59 dB und besser als T2, KU/AL2 bei +0,08 dB, KU liest SE2 nicht, "
               "KT nur SE2 (+3,04 dB); Systemblock 1 %% bei −2,40 dB (bei −3,0 dB %.2f %%, gemessen 3,48 %%), Anfrage 1 %% "
               "bei −3,01 dB (bei −4,0 dB %.2f %%, gemessen 6,96 %%), Wort K0/SE0 bei +2,5 dB %.2f %% (gemessen 2,38 %%); "
               "RA-Burst verpasst aus C3.2: Bestand bei 0 / +1 / +2 dB %.1f / %.1f / %.1f %%, mit 16,0/12,8 bei 0 dB %.1f %%",
               abw, summe / 1000.0, lo, hi, 100.0 * sb30, 100.0 * ra40, 100.0 * w25, 100.0 * pe_ra_verpasst(0.0),
               100.0 * pe_ra_verpasst(1.0), 100.0 * pe_ra_verpasst(2.0), 100.0 * pe_ra_verpasst_satz(1u, 0.0));
    }

    /* --- BS einzeln (N1, N8 – N10): Systemblock im Plan, Anfrage, wiederholte Kennung, Antwort, Frist */
    {
        static ngm_plan pl;
        ngm_bs_cfg c;
        ngm_bs_stat st;
        ngm_sb sb;
        ngm_ra_paket a;
        int ta8 = -1;
        unsigned geh = 9, da = 9, vor = 0;
        uint32_t ken = 0, asfz = 0;
        ngm_bs_cfg_vorgabe(&c);
        int vorgabe = (c.zelle == 1u && c.ra_neu == 0u && c.kode_t3 == 0u && c.wdh_gemischt == 0u && c.abfrage_frei == 0u &&
                       c.ul_leer_max == 0u) ? 1 : 0;
        c.anlauf_sf = 0;
        c.ra_neu = 1;
        c.kode_t3 = 1;
        c.zelle = 0;
        ngm_bs *b0 = ngm_bs_neu(&c);                        /* Zellkennung 0: NULL */
        int null0 = (b0 == NULL) ? 1 : 0;
        if (b0) ngm_bs_frei(b0);
        c.zelle = 7;
        c.bs_tx = 10;
        c.ra_ziel = 22;
        c.b_kode = 1;
        ngm_bs *bs = ngm_bs_neu(&c);
        if (!bs) {
            pruefe(0, "bs-c3", "ngm_bs_neu mit ra_neu = 1");
        } else {
            for (uint32_t K = 1; K <= 8u; K++) ngm_bs_tick(bs, K, &pl);
            memset(&sb, 0, sizeof sb);
            ngm_sb_unpack(pl.sb.nutz, &sb);
            int n1 = (pl.sb.gueltig && pl.k_sf == 0u && sb.rahmen == 1u && sb.zelle == 7u && sb.bs_tx == 10u &&
                      sb.ra_ziel == 22u && sb.b_kode == 1u && sb.ra_offen == 1u && pl.ring_l == NGM_RING_BITS_T3 &&
                      ngm_sw_tab_wort(&pl) == 0xC06C1000u) ? 1 : 0;
            ngm_bs_tick(bs, 9u, &pl);                       /* im Unterrahmen 9 liegt das RA-Fenster des Rahmens 1 */
            if (pl.sb.gueltig || ngm_sw_tab_wort(&pl) != 0x006C0000u) n1 = 0;
            memset(&a, 0, sizeof a);
            a.sfz = 8;
            a.crc_ok = 1;
            a.block = ngm_ra_block(ngm_ra_pack(0xABCDEFu, 0u));
            a.rach_timing = 14;
            a.tau8 = 3;
            ngm_bs_anfrage(bs, &a);                         /* N8: neuer Nutzer mit Zeitvorhalt 119 Achtel */
            ngm_bs_nutzer_info(bs, 0u, NULL, NULL, &ta8);
            ngm_bs_nutzer_c3(bs, 0u, &geh, &ken, &da, &asfz);
            ngm_bs_statistik(bs, &st);
            int n8 = (st.anmeldungen == 1u && st.nutzer == 1u && ta8 == 119 && ken == 0xABCDEFu && geh == 0u && da == 0u) ? 1 : 0;
            a.rach_timing = 15;
            a.tau8 = -5;
            ngm_bs_anfrage(bs, &a);                         /* N9: dieselbe Kennung noch einmal */
            a.crc_ok = 0;
            ngm_bs_anfrage(bs, &a);                         /* N8: crc_ok = 0 */
            a.crc_ok = 1;
            a.block = ngm_ra_block(ngm_ra_pack(0x123456u, 0u));
            a.rach_timing = 35;
            a.tau8 = 0;
            ngm_bs_anfrage(bs, &a);                         /* Zeitvorhalt 284 > 280 */
            a.block = ngm_ra_block(ngm_ra_pack(0u, 0u));
            a.rach_timing = 10;
            ngm_bs_anfrage(bs, &a);                         /* Kennung 0 */
            /* C3.20: ngm_bs_ra (alter RA-Burst, wurde hier nur gezählt: ra_fremd 1, ra_ein 6) entfällt */
            ngm_bs_statistik(bs, &st);
            int n9 = (st.anmeldungen == 1u && st.nutzer == 1u && st.ra_doppelt == 1u && st.ra_crc == 1u &&
                      st.ra_verworfen == 2u && st.ra_fremd == 0u && st.ra_ein == 5u) ? 1 : 0;
            ngm_bs_tick(bs, 10u, &pl);                      /* die Antwort steht im nächsten Plan: Wort an 0xFFFE mit AL3 */
            ngm_bs_nutzer_c3(bs, 0u, NULL, NULL, &da, &asfz);
            int n10a = (da == 1u && asfz == 10u && pl.sw[0].gueltig && pl.sw[0].kennung == NGM_EK_ANMELD &&
                        pl.sw[0].kand == NGM_KAND_SE012 && !pl.sb.gueltig) ? 1 : 0;
            for (uint32_t K = 11u; K <= 10u + NGM_ANMELD_FRIST_SF + 2u; K++) {
                ngm_bs_statistik(bs, &st);
                vor = st.nutzer;                            /* Nutzer vor dem letzten dieser Ticks */
                ngm_bs_tick(bs, K, &pl);
            }
            ngm_bs_statistik(bs, &st);
            int n10 = (vor == 1u && st.nutzer == 0u && st.anmeld_frist == 1u && st.inaktiv_entfernt == 0u) ? 1 : 0;
            pruefe(vorgabe && null0 && n1 && n8 && n9 && n10a && n10, "bs-c3",
                   "BS mit neuer Anmeldung: Vorgabe der Konfiguration wie C2 (%d), Zellkennung 0 abgewiesen (%d); Systemblock "
                   "im Plan K = 8 mit Rahmen 1, Zelle 7, ra_offen 1 und SW_TAB 0xC06C1000, im Plan K = 9 keiner (%d); Anfrage "
                   "→ Nutzer mit Zeitvorhalt 119/8 (%d); dieselbe Kennung → derselbe Nutzer, crc_ok = 0, Zeitvorhalt 284 und "
                   "Kennung 0 abgewiesen, alter Burst nur gezählt (%d); Antwort im Plan K = 10 an 0xFFFE mit AL3 (%d); ohne "
                   "UL-Paket beim Tick für K = %u entfernt, nicht früher (%d)", vorgabe, null0, n1, n8, n9, n10a,
                   10u + NGM_ANMELD_FRIST_SF + 2u, n10);
            ngm_bs_frei(bs);
        }
    }

    /* --- UE einzeln (N2, N3, N5 – N7, N11): Systemblock, Sperre, Burst, Serie, Antwort */
    {
        static ngm_ue_sendung aus;
        static uint8_t blk[NGM_BLOCK_MAX];
        ngm_ue_cfg uc;
        ngm_sw_paket sp;
        ngm_sb_paket sbp;
        ngm_rx_paket p;
        ngm_ue_stat us;
        ngm_ue_regs rg;
        ngm_sb s;
        ngm_se_anmeld an;
        ngm_bau bau;
        uint8_t d8[8];
        uint32_t ken_a = 0;
        unsigned anl = 9;
        ngm_ue_cfg_vorgabe(&uc);
        int vorgabe = (uc.ra_neu == 0u && uc.ohne_sb == 0u) ? 1 : 0;
        uc.ra_neu = 1;
        ngm_ue *ue = ngm_ue_neu(&uc);
        if (!ue) {
            pruefe(0, "ue-c3", "ngm_ue_neu mit ra_neu = 1");
        } else {
            memset(&sp, 0, sizeof sp);
            sp.snr_db = 20.0;
            memset(&s, 0, sizeof s);
            s.rahmen = 2;
            s.zelle = 7;
            s.b_kode = 0;                                   /* B = 1: nach dem ersten Burst ist r = 0 */
            s.ra_offen = 1;
            memset(&sbp, 0, sizeof sbp);
            sbp.block = ngm_sb_block(ngm_sb_pack(&s));
            sp.sfz = 1;
            ngm_ue_steuer(ue, &sp, &aus);                   /* kein Systemblock: gesperrt (N3 b) */
            int u1 = aus.ra_senden ? 0 : 1;
            sbp.sfz = 8;
            sbp.crc_ok = 0;
            ngm_ue_systemblock(ue, &sbp);                   /* crc_ok = 0: nicht übernommen */
            sp.sfz = 9;
            ngm_ue_steuer(ue, &sp, &aus);
            int u2 = aus.ra_senden ? 0 : 1;
            sbp.sfz = 16;
            sbp.crc_ok = 1;
            ngm_ue_systemblock(ue, &sbp);
            sp.sfz = 17;
            ngm_ue_steuer(ue, &sp, &aus);                   /* erster Burst der Serie */
            uint64_t blk_a = pe_ra_dekodieren(&dek, aus.ra_ring);
            ngm_ra_unpack(ngm_ra_nutz(blk_a), &ken_a, &anl);
            memset(&rg, 0, sizeof rg);
            ngm_ue_register(ue, &rg);
            int u3 = (aus.ra_senden && ngm_ra_pruefen(blk_a) && ken_a != 0u && anl == 0u && rg.sb_lesen == 1u && rg.ta == 0 &&
                      !rg.angemeldet) ? 1 : 0;
            sp.sfz = 25;
            ngm_ue_steuer(ue, &sp, &aus);                   /* Antwortfrist 2 Rahmen: kein Burst */
            int u4 = aus.ra_senden ? 0 : 1;
            sbp.sfz = 32;
            ngm_ue_systemblock(ue, &sbp);
            sp.sfz = 33;
            ngm_ue_steuer(ue, &sp, &aus);                   /* zweiter Burst: dieselbe Kennung (N6) */
            int u5 = (aus.ra_senden && pe_ra_dekodieren(&dek, aus.ra_ring) == blk_a) ? 1 : 0;
            s.ra_offen = 0;
            sbp.sfz = 96;
            sbp.block = ngm_sb_block(ngm_sb_pack(&s));
            ngm_ue_systemblock(ue, &sbp);
            sp.sfz = 97;
            ngm_ue_steuer(ue, &sp, &aus);                   /* ra_offen = 0: gesperrt */
            int u6 = aus.ra_senden ? 0 : 1;
            s.ra_offen = 1;
            sbp.sfz = 104;
            sbp.block = ngm_sb_block(ngm_sb_pack(&s));
            ngm_ue_systemblock(ue, &sbp);
            sp.sfz = 104u + 8u * NGM_SB_GILT_RAHMEN + 1u;
            ngm_ue_steuer(ue, &sp, &aus);                   /* der Systemblock ist einen Rahmen zu alt: gesperrt (N2) */
            int u7 = aus.ra_senden ? 0 : 1;
            sbp.sfz = 104u + 8u * NGM_SB_GILT_RAHMEN + 8u;
            ngm_ue_systemblock(ue, &sbp);
            sp.sfz = sbp.sfz + 1u;
            ngm_ue_steuer(ue, &sp, &aus);                   /* dritter Burst, weiter dieselbe Kennung */
            int u8 = (aus.ra_senden && pe_ra_dekodieren(&dek, aus.ra_ring) == blk_a) ? 1 : 0;
            /* N11: Anmeldeantwort mit fremder Kennung wird nicht angenommen, die mit der eigenen schon */
            memset(&an, 0, sizeof an);
            an.kennung = ken_a ^ 1u;
            an.ek = 0x0123u;
            an.ta8 = 119u;
            an.sr_ton = 8u;
            an.quittungsart = NGM_QART_F;
            memset(&p, 0, sizeof p);
            p.sfz = sp.sfz;
            p.typ = 1;
            p.crc_ok = 1;
            p.kennung = NGM_EK_ANMELD;
            p.len = (uint16_t)ngm_tbs_bytes(0u);
            p.daten = blk;
            p.snr_db = 20.0;
            ngm_bau_start(&bau, blk, ngm_tbs_bytes(0u));
            ngm_se_anmeld_packen(&an, d8);
            ngm_bau_se(&bau, NGM_SE_ANMELD, d8, 8);
            ngm_bau_ende(&bau);
            ngm_ue_paket(ue, &p);
            ngm_ue_register(ue, &rg);
            int u9 = rg.angemeldet ? 0 : 1;
            an.kennung = ken_a;
            ngm_bau_start(&bau, blk, ngm_tbs_bytes(0u));
            ngm_se_anmeld_packen(&an, d8);
            ngm_bau_se(&bau, NGM_SE_ANMELD, d8, 8);
            ngm_bau_ende(&bau);
            ngm_ue_paket(ue, &p);
            ngm_ue_register(ue, &rg);
            ngm_ue_statistik(ue, &us);
            int u10 = (rg.angemeldet && rg.ek == 0x0123u && rg.ta == 15 && us.sb_gelesen == 5u && us.sb_falsch == 1u &&
                       us.ra_gesendet == 3u && us.ra_serien == 1u && us.ra_gesperrt == 4u && us.anmeldungen == 1u) ? 1 : 0;
            pruefe(vorgabe && u1 && u2 && u3 && u4 && u5 && u6 && u7 && u8 && u9 && u10, "ue-c3",
                   "UE mit neuer Anmeldung: Vorgabe wie C2 (%d); ohne Systemblock und nach crc_ok = 0 kein Burst (%d %d); "
                   "erster Burst mit Anfrage, Kennung ≠ 0, Anlass 0, sb_lesen 1, TIMING_ADVANCE 0 (%d); in der Antwortfrist "
                   "keiner (%d), danach dieselbe Kennung (%d); ra_offen = 0 sperrt (%d), ein Systemblock, der %u Rahmen alt "
                   "ist, auch (%d); dritter Burst der Serie (%d); Antwort mit fremder Kennung abgelehnt (%d), mit der eigenen "
                   "angenommen: EK 0x0123, Zeitvorhalt 119/8 → TIMING_ADVANCE 15, Zähler stimmen (%d)", vorgabe, u1, u2, u3,
                   u4, u5, u6, (unsigned)NGM_SB_GILT_RAHMEN, u7, u8, u9, u10);
            ngm_ue_frei(ue);
        }
    }
}

/* ================================================================================================ 17 Messlauf Stufenwahl */
/* C3.11 (Luftprobe 3, Befund 3; ng/funk/c2_2026-11-29/ergebnis.txt:50, 90-96): am Gerät bei 12,9 dB gab der Planer 182
 * … 189 kbit/s, die feste Stufe 7 230 … 240 kbit/s (+25 %), die Glättung der Meldung allein 186 … 191 kbit/s, dazu der
 * Schritt 1/8 201 kbit/s bei 10 % und 203 kbit/s bei 20 % Erstfehler. Die Strecke schwankte zwischen den Läufen (SREF-
 * Sekundenmittel 9,0 … 15,8 dB) – "ein sauberer Vergleich braucht ein Streckenmodell im MAC-Prüfstand". Hier also
 * dieselbe Lage im Modell: ein UE, DL voll, Strecke mit periodischer Verstärkung (Profil 3) um 12,9 dB, Wiederholung und
 * Töne, alte Anmeldung und Kode T2 (der Messlauf hängt nicht an der neuen Anmeldung). Periode und Hub der Strecke am
 * Gerät sind NICHT gemessen – deshalb vier Strecken: die Periode der Vorlage steuer.SCHWUND bei 90 Hz (0,654
 * Unterrahmen), 3,3 und 20 Unterrahmen mit Hub 1 und 3,3 Unterrahmen mit Hub 1,3 (Wahl von C3.11, keine Messung).
 * Gemessen wird je Einstellung der Durchsatz am TAP über 2000 Unterrahmen = 34 s. Einstellungen: Schritt der äußeren
 * Schleife 1 dB / 2^N (ngm_bs_cfg.schleife_teiler), Ziel der Erstfehlerrate (erstfehler_ziel; 0 = 10 %), Glättung der
 * gemeldeten Kanalgüte 1 / 2^N (kg_glatt; 0 = aus), gemischtes Wort bis Stufe 14 (wdh_gemischt = 15) oder wie C2; dazu
 * als Bezug jede feste Stufe 2 … 12.
 * KEIN Prüfpunkt: die Tabellen sind die Grundlage, auf der C3.13 die Vorgaben empfiehlt. Ein "!" am Zeilenende heißt, ein
 * Lauf hatte einen Verstoß gegen die Planregeln oder einen fehlenden, doppelten oder vertauschten Rahmen.
 * C3.13 (Auswertung): (1) jede Zeile ist das Mittel über SW_SAATEN Läufe mit verschiedener Saat (dieselben Saaten für alle
 * Einstellungen einer Strecke; verlorene und gesendete Rahmen sind Summen) – einzelne Läufe streuen um rund ± 1 … 2 kbit/s,
 * auf der Strecke 4 bis ± 10; (2) dazu als Gegenprobe eine fünfte Strecke ohne Schwund (Hub 0, Rauschkanal), damit eine
 * Einstellung, die im Schwund gewinnt, im ruhigen Kanal nicht unbemerkt verliert; (3) je Zeile der Durchsatz gegen die
 * beste feste Stufe der Strecke und gegen die Vorgabe (Schritt 1/1, Ziel 10 %, Glättung aus, gemischt wie C2); (4) am
 * Schluss die Einstellungen nach dem Mittel über die vier Schwundstrecken geordnet und die Wirkung jedes Schalters. */
#define SW_SAATEN   4u
#define SW_STRECKEN 5u
#define SW_EINST    48u
#define SW_FEST_AB  2u
#define SW_FEST_N   11u
typedef struct {
    double   kbit, erst;
    unsigned st_lo, st_hi, st_oft, n;
    uint64_t stufen[NGM_STUFEN], erst_f, erst_n;
    uint64_t wdh, worte, worte_wdh, gemischt, verloren, gesendet;
    int      ok;
} sw_lauf;

/* ein Lauf (ul = 0: DL voll, 1: UL voll); das Ergebnis wird auf *x addiert (x->n zählt die Läufe, sw_mitteln schließt ab) */
static int stufenwahl_fahren(int ul, double snr, double periode, double hub, unsigned teiler, unsigned ziel, unsigned glatt,
                             unsigned gemischt, unsigned fest, uint64_t saat, sw_lauf *x)
{
    static te_welt te;
    szenario sz;
    lauf *L = &g_l;
    pe_welt *w = &g_w;
    te_ergebnis e;
    ngm_bs_stat bs;
    memset(&sz, 0, sizeof sz);
    sz.name = "stufenwahl";
    sz.n_ue = 1;
    sz.dauer = 2400;
    if (ul) sz.ul_last = -1;
    else sz.dl_last = -1;
    sz.rmin = 60;
    sz.rmax = 1514;
    sz.snr_lo = sz.snr_hi = snr;
    sz.profil = 3;
    sz.schwund_sf = periode;
    sz.schwund_hub = hub;
    sz.laufzeit = 14.4;
    sz.mess_ab = 400;
    sz.harq = sz.ton = 1;
    sz.schleife_teiler = teiler;
    sz.erstfehler_ziel = ziel;
    sz.kg_glatt = glatt;
    sz.wdh_gemischt = gemischt;
    if (ul) sz.stufe_fest_ul = fest;
    else sz.stufe_fest_dl = fest;
    if (aufbauen(L, w, &te, &sz, saat, 2400u + AUSLAUF_MAX) != 0) {
        te_frei(&te);
        x->ok = 0;
        return -1;
    }
    fahren(w, &te, 2400u);
    te_auswerten(&te, &e);
    ngm_bs_statistik(w->bs, &bs);
    x->kbit += (double)(ul ? L->bytes_ul1 - L->bytes_ul0 : L->bytes_dl1 - L->bytes_dl0) * 8.0 / (2000.0 * SF_S) / 1000.0;
    x->erst_f += ul ? w->ul_erst_f : w->dl_erst_f;
    x->erst_n += ul ? w->ul_erst_n : w->dl_erst_n;
    for (unsigned s = 0; s < NGM_STUFEN; s++) x->stufen[s] += ul ? w->ul_n[s] : w->dl_n[s];
    x->wdh += ul ? bs.ul_wdh : bs.dl_wdh;
    x->worte += ul ? bs.worte_ul : bs.worte_dl;
    x->worte_wdh += bs.worte_wdh;
    x->gemischt += bs.worte_gemischt_hoch;
    x->verloren += e.verloren;
    x->gesendet += e.gesendet;
    if (!(hd_verstoesse(&L->hd) == 0u && e.fehlt == 0u && e.trotz_verlust == 0u && e.doppelt == 0u && e.reihenfolge == 0u))
        x->ok = 0;
    x->n++;
    abbauen(w, &te);
    return 0;
}

static void sw_mitteln(sw_lauf *x)
{
    uint64_t meist = 0;
    if (x->n) x->kbit /= (double)x->n;
    x->erst = x->erst_n ? (double)x->erst_f / (double)x->erst_n : 0.0;
    x->st_lo = NGM_STUFEN;
    x->st_hi = x->st_oft = 0;
    for (unsigned s = 0; s < NGM_STUFEN; s++) {
        if (!x->stufen[s]) continue;
        if (x->st_lo == NGM_STUFEN) x->st_lo = s;
        x->st_hi = s;
        if (x->stufen[s] > meist) {
            meist = x->stufen[s];
            x->st_oft = s;
        }
    }
    if (x->st_lo == NGM_STUFEN) x->st_lo = 0;
}

static void stufenwahl_zeile(const char *kopf, const sw_lauf *x, double beste, double vorgabe)
{
    double n = x->n ? (double)x->n : 1.0;
    printf("    %s | %7.1f %8.1f %5u–%-2u (%2u) %8.0f %10.1f %10.0f %8llu/%-6llu  %6.1f %+8.1f%s\n", kopf, x->kbit,
           100.0 * x->erst, x->st_lo, x->st_hi, x->st_oft, (double)x->wdh / n,
           x->worte ? 100.0 * (double)x->worte_wdh / (double)x->worte : 0.0, (double)x->gemischt / n,
           (unsigned long long)x->verloren, (unsigned long long)x->gesendet, beste > 0.0 ? 100.0 * x->kbit / beste : 0.0,
           vorgabe > 0.0 ? 100.0 * (x->kbit / vorgabe - 1.0) : 0.0, x->ok ? "" : " !");
}

static uint64_t g_saat_versatz;                             /* C3.13: nur im Teillauf ≠ 0 (main, MAC_SIM_SAAT) */

static void teil_stufenwahl(void)
{
    static const struct {
        double periode, hub;
    } S[SW_STRECKEN] = { { 0.654, 1.0 }, { 3.3, 1.0 }, { 20.0, 1.0 }, { 3.3, 1.3 }, { 1.0, 0.0 } };
    static const unsigned TEILER[4] = { 0, 2, 3, 4 }, ZIEL[3] = { 0, 20, 30 }, GLATT[2] = { 0, 3 }, GEM[2] = { 0, 15 };
    static sw_lauf R[SW_STRECKEN][SW_EINST], F[SW_STRECKEN][SW_FEST_N];
    static char name[SW_EINST][48];
    double best[SW_STRECKEN];
    unsigned best_s[SW_STRECKEN];
    const double snr = 12.9;
    printf("17 Messlauf Stufenwahl DL (Luftprobe 3, Befund 3; kein Prüfpunkt): ein UE, DL voll, %.1f dB im Mittel, Strecke mit "
           "periodischer Verstärkung, Messung 2000 Unterrahmen = 34 s, je Zeile das Mittel aus %u Läufen mit verschiedener "
           "Saat; am Gerät (ergebnis.txt:50, 90-96): Planer 182 … 189 kbit/s, feste Stufe 7 230 … 240 kbit/s, Glättung "
           "allein 186 … 191 kbit/s, dazu Schritt 1/8 201 kbit/s\n", snr, SW_SAATEN);
    memset(R, 0, sizeof R);
    memset(F, 0, sizeof F);
    for (unsigned i = 0; i < SW_STRECKEN; i++) {
        for (unsigned e = 0; e < SW_EINST; e++) {
            unsigned a = e / 12u, b = (e / 4u) % 3u, c = (e / 2u) % 2u, d = e % 2u;
            R[i][e].ok = 1;
            for (unsigned z = 0; z < SW_SAATEN; z++)
                (void)stufenwahl_fahren(0, snr, S[i].periode, S[i].hub, TEILER[a], ZIEL[b], GLATT[c], GEM[d], 0u,
                                        0x57E0ULL + 101ULL * i + 7919ULL * z + g_saat_versatz, &R[i][e]);
            sw_mitteln(&R[i][e]);
            snprintf(name[e], sizeof name[e], "   1/%-3u %7u %9s %9s", 1u << TEILER[a], ZIEL[b] ? ZIEL[b] : 10u,
                     GLATT[c] ? "1/8" : "aus", GEM[d] ? "bis 14" : "wie C2");
        }
        best[i] = 0.0;
        best_s[i] = 0;
        for (unsigned f = 0; f < SW_FEST_N; f++) {
            F[i][f].ok = 1;
            for (unsigned z = 0; z < SW_SAATEN; z++)
                (void)stufenwahl_fahren(0, snr, S[i].periode, S[i].hub, 0u, 0u, 0u, 0u, SW_FEST_AB + f + 1u,
                                        0x57E0ULL + 101ULL * i + 7919ULL * z + g_saat_versatz, &F[i][f]);
            sw_mitteln(&F[i][f]);
            if (F[i][f].kbit > best[i]) {
                best[i] = F[i][f].kbit;
                best_s[i] = SW_FEST_AB + f;
            }
        }
        if (S[i].hub > 0.0)
            printf("    Strecke %u: Periode %.3f Unterrahmen (%.1f Hz), Hub %.1f (Hub 1: −9,5 … +2,2 dB; 1,3: −14,4 … +2,4 dB)\n",
                   i + 1u, S[i].periode, 1.0 / (S[i].periode * SF_S), S[i].hub);
        else
            printf("    Strecke %u: ohne Schwund (Hub 0, Rauschkanal bei %.1f dB) – Gegenprobe, nicht im Mittel der Auswertung\n",
                   i + 1u, snr);
        printf("    Schritt dB  Ziel %%  Glättung  gemischt |  kbit/s  Erstf. %%  Stufen (häufigste)  DL-Wdh  nur-Wdh-Worte %%  "
               "gem. Worte  Rahmen verloren/gesendet  %% der besten festen  gegen Vorgabe %%\n");
        for (unsigned e = 0; e < SW_EINST; e++) stufenwahl_zeile(name[e], &R[i][e], best[i], R[i][0].kbit);
        for (unsigned f = 0; f < SW_FEST_N; f++) {
            char kopf[96];
            snprintf(kopf, sizeof kopf, "   feste Stufe %2u %19s", SW_FEST_AB + f, "");
            stufenwahl_zeile(kopf, &F[i][f], best[i], R[i][0].kbit);
        }
        printf("    beste feste Stufe der Strecke %u: Stufe %u mit %.1f kbit/s, Erstfehler %.1f %%, Rahmen verloren %llu von "
               "%llu\n", i + 1u, best_s[i], best[i], 100.0 * F[i][best_s[i] - SW_FEST_AB].erst,
               (unsigned long long)F[i][best_s[i] - SW_FEST_AB].verloren,
               (unsigned long long)F[i][best_s[i] - SW_FEST_AB].gesendet);
    }
    /* Auswertung (C3.13): Mittel und kleinster Wert des Durchsatzes gegen die beste feste Stufe über die vier
     * Schwundstrecken, Gewinn gegen die Vorgabe, Restfehler (verlorene Rahmen aller fünf Strecken), dazu der Rauschkanal */
    {
        double mittel[SW_EINST], kleinst[SW_EINST], gewinn[SW_EINST];
        unsigned folge[SW_EINST];
        for (unsigned e = 0; e < SW_EINST; e++) {
            mittel[e] = gewinn[e] = 0.0;
            kleinst[e] = 1e9;
            folge[e] = e;
            for (unsigned i = 0; i < 4u; i++) {
                double r = best[i] > 0.0 ? R[i][e].kbit / best[i] : 0.0;
                mittel[e] += r / 4.0;
                if (r < kleinst[e]) kleinst[e] = r;
                gewinn[e] += (R[i][0].kbit > 0.0 ? R[i][e].kbit / R[i][0].kbit - 1.0 : 0.0) / 4.0;
            }
        }
        for (unsigned a = 0; a + 1u < SW_EINST; a++)        /* nach dem Mittel absteigend */
            for (unsigned b = a + 1u; b < SW_EINST; b++)
                if (mittel[folge[b]] > mittel[folge[a]]) {
                    unsigned t = folge[a];
                    folge[a] = folge[b];
                    folge[b] = t;
                }
        printf("    Auswertung: Durchsatz in %% der besten festen Stufe je Strecke (S1 … S4 mit Schwund, S5 Rauschkanal), "
               "geordnet nach dem Mittel über S1 … S4; \"*\" = Vorgabe des Stands C2\n");
        printf("    Schritt dB  Ziel %%  Glättung  gemischt |     S1     S2     S3     S4 | Mittel kleinst | gegen Vorgabe %% |     "
               "S5 | Rahmen verloren/gesendet (S1 … S5)\n");
        for (unsigned k = 0; k < SW_EINST; k++) {
            unsigned e = folge[k];
            uint64_t v = 0, g = 0;
            int ok = 1;
            for (unsigned i = 0; i < SW_STRECKEN; i++) {
                v += R[i][e].verloren;
                g += R[i][e].gesendet;
                ok &= R[i][e].ok;
            }
            printf("    %s |", name[e]);
            for (unsigned i = 0; i < 4u; i++) printf(" %6.1f", best[i] > 0.0 ? 100.0 * R[i][e].kbit / best[i] : 0.0);
            printf(" | %6.1f %7.1f | %+15.1f | %6.1f | %llu/%llu = %.3f %%%s%s\n", 100.0 * mittel[e], 100.0 * kleinst[e],
                   100.0 * gewinn[e], best[4] > 0.0 ? 100.0 * R[4][e].kbit / best[4] : 0.0, (unsigned long long)v,
                   (unsigned long long)g, g ? 100.0 * (double)v / (double)g : 0.0, e == 0u ? " *" : "", ok ? "" : " !");
        }
        printf("    Wirkung je Schalter (Mittel über die Einstellungen mit diesem Wert, %% der besten festen Stufe):\n");
        for (unsigned art = 0; art < 4u; art++) {
            static const char *ART[4] = { "Schritt 1/", "Ziel %", "Glättung", "gemischt" };
            unsigned werte = art == 0u ? 4u : (art == 1u ? 3u : 2u);
            for (unsigned wv = 0; wv < werte; wv++) {
                double s[SW_STRECKEN] = { 0 }, m = 0.0;
                unsigned n = 0;
                char was[24];
                for (unsigned e = 0; e < SW_EINST; e++) {
                    unsigned a = e / 12u, b = (e / 4u) % 3u, c = (e / 2u) % 2u, d = e % 2u;
                    if ((art == 0u ? a : (art == 1u ? b : (art == 2u ? c : d))) != wv) continue;
                    for (unsigned i = 0; i < SW_STRECKEN; i++) s[i] += best[i] > 0.0 ? R[i][e].kbit / best[i] : 0.0;
                    n++;
                }
                for (unsigned i = 0; i < 4u; i++) m += n ? s[i] / (double)n / 4.0 : 0.0;
                if (art == 0u) snprintf(was, sizeof was, "%u", 1u << TEILER[wv]);
                else if (art == 1u) snprintf(was, sizeof was, "%u", ZIEL[wv] ? ZIEL[wv] : 10u);
                else if (art == 2u) snprintf(was, sizeof was, "%s", GLATT[wv] ? "1/8" : "aus");
                else snprintf(was, sizeof was, "%s", GEM[wv] ? "bis 14" : "wie C2");
                printf("      %-10s %-7s: S1 %5.1f  S2 %5.1f  S3 %5.1f  S4 %5.1f | Mittel S1 … S4 %5.1f | S5 %5.1f\n", ART[art], was,
                       n ? 100.0 * s[0] / (double)n : 0.0, n ? 100.0 * s[1] / (double)n : 0.0,
                       n ? 100.0 * s[2] / (double)n : 0.0, n ? 100.0 * s[3] / (double)n : 0.0, 100.0 * m,
                       n ? 100.0 * s[4] / (double)n : 0.0);
            }
        }
    }
    /* Gegenprobe im UL (C3.13): schleife_teiler und erstfehler_ziel gelten für beide Richtungen (H14), wdh_gemischt
     * ebenso – eine Vorgabe darf den UL nicht verschlechtern (am Gerät wählte der Planer dort richtig, LP3 Befund 3).
     * Dieselben fünf Strecken, UL voll, sechs Einstellungen und die festen Stufen. */
    {
        static const struct {
            unsigned teiler, ziel, glatt, gem;
        } E[6] = { { 0, 0, 0, 0 }, { 4, 0, 0, 0 }, { 4, 0, 0, 15 }, { 3, 20, 0, 15 }, { 4, 20, 0, 15 }, { 4, 30, 0, 15 } };
        static sw_lauf U[SW_STRECKEN][6], G[SW_STRECKEN][SW_FEST_N];
        double b_ul[SW_STRECKEN];
        unsigned b_st[SW_STRECKEN];
        memset(U, 0, sizeof U);
        memset(G, 0, sizeof G);
        for (unsigned i = 0; i < SW_STRECKEN; i++) {
            for (unsigned e = 0; e < 6u; e++) {
                U[i][e].ok = 1;
                for (unsigned z = 0; z < SW_SAATEN; z++)
                    (void)stufenwahl_fahren(1, snr, S[i].periode, S[i].hub, E[e].teiler, E[e].ziel, E[e].glatt, E[e].gem, 0u,
                                            0x0171ULL + 101ULL * i + 7919ULL * z + g_saat_versatz, &U[i][e]);
                sw_mitteln(&U[i][e]);
            }
            b_ul[i] = 0.0;
            b_st[i] = 0;
            for (unsigned f = 0; f < SW_FEST_N; f++) {
                G[i][f].ok = 1;
                for (unsigned z = 0; z < SW_SAATEN; z++)
                    (void)stufenwahl_fahren(1, snr, S[i].periode, S[i].hub, 0u, 0u, 0u, 0u, SW_FEST_AB + f + 1u,
                                            0x0171ULL + 101ULL * i + 7919ULL * z + g_saat_versatz, &G[i][f]);
                sw_mitteln(&G[i][f]);
                if (G[i][f].kbit > b_ul[i]) {
                    b_ul[i] = G[i][f].kbit;
                    b_st[i] = SW_FEST_AB + f;
                }
            }
        }
        printf("    Gegenprobe UL (UL voll, dieselben Strecken und %.1f dB): kbit/s und %% der besten festen Stufe; beste feste "
               "Stufe S1 … S5: %u/%u/%u/%u/%u mit %.1f / %.1f / %.1f / %.1f / %.1f kbit/s\n", snr, b_st[0], b_st[1], b_st[2],
               b_st[3], b_st[4], b_ul[0], b_ul[1], b_ul[2], b_ul[3], b_ul[4]);
        printf("    Schritt dB  Ziel %%  Glättung  gemischt |   S1 kbit/s (%%)   S2 kbit/s (%%)   S3 kbit/s (%%)   S4 kbit/s (%%)   "
               "S5 kbit/s (%%) | Mittel S1 … S4 %% | Erstfehler S1 … S5 %% | Rahmen verloren/gesendet\n");
        for (unsigned e = 0; e < 6u; e++) {
            double m = 0.0;
            uint64_t v = 0, g = 0;
            int ok = 1;
            printf("       1/%-3u %7u %9s %9s |", 1u << E[e].teiler, E[e].ziel ? E[e].ziel : 10u, E[e].glatt ? "1/8" : "aus",
                   E[e].gem ? "bis 14" : "wie C2");
            for (unsigned i = 0; i < SW_STRECKEN; i++) {
                double r = b_ul[i] > 0.0 ? U[i][e].kbit / b_ul[i] : 0.0;
                printf(" %6.1f (%5.1f)", U[i][e].kbit, 100.0 * r);
                if (i < 4u) m += r / 4.0;
                v += U[i][e].verloren;
                g += U[i][e].gesendet;
                ok &= U[i][e].ok;
            }
            printf(" | %15.1f | %4.1f/%4.1f/%4.1f/%4.1f/%4.1f | %llu/%llu%s%s\n", 100.0 * m, 100.0 * U[0][e].erst,
                   100.0 * U[1][e].erst, 100.0 * U[2][e].erst, 100.0 * U[3][e].erst, 100.0 * U[4][e].erst,
                   (unsigned long long)v, (unsigned long long)g, e == 0u ? " *" : "", ok ? "" : " !");
        }
    }
}

int main(int argc, char **argv)
{
    const char *vek = (argc > 1) ? argv[1] : "dci_vektoren.txt";
    printf("ng/tb/mac_sim – Software-Prüfstand der MAC von HNAP-NG (C1, C2 und C3)\n");
    int kurz = (argc > 2 && !strcmp(argv[2], "-k")) ? 1 : 0;   /* ohne die Messreihe Teil 13 (Mutantenläufe, mutanten.py) */
    if (argc > 2 && !kurz) {                                /* Fehlersuche (C2.13): nur das genannte Szenario, kein Ergebnis */
        /* C3.13: Umgebung MAC_SIM_SAAT = n (nur im Teillauf) verschiebt die Saat des Szenarios bzw. des Messlaufs um
         * n · 7919 – für Gegenproben mit anderen Zufallsfolgen ("alle5", "alle11", "alle16" fahren dazu jede Tafel
         * ganz); ohne die Variable und im vollen Lauf gilt immer die Saat von ergebnis.txt */
        const char *sv = getenv("MAC_SIM_SAAT");
        g_saat_versatz = sv ? 7919ULL * strtoull(sv, NULL, 0) : 0ULL;
        int alle5 = !strcmp(argv[2], "alle5"), alle11 = !strcmp(argv[2], "alle11"), alle16 = !strcmp(argv[2], "alle16");
        for (unsigned s = 0; s < sizeof SZ / sizeof SZ[0]; s++)
            if (alle5 || strcmp(SZ[s].name, argv[2]) == 0)
                szenario_lauf("5", &SZ[s], 0x5EED0000ULL + 977ULL * s + g_saat_versatz, &g_k[s]);
        for (unsigned s = 0; s < sizeof SZ2 / sizeof SZ2[0]; s++)
            if (alle11 || strcmp(SZ2[s].name, argv[2]) == 0)
                szenario_lauf("11", &SZ2[s], 0xC2C20000ULL + 1009ULL * s + g_saat_versatz, &g_k2[s]);
        for (unsigned s = 0; s < sizeof SZ3 / sizeof SZ3[0]; s++)
            if (alle16 || strcmp(SZ3[s].name, argv[2]) == 0)
                szenario_lauf("16", &SZ3[s], 0xC3C30000ULL + 1013ULL * s + g_saat_versatz, &g_k3[s]);
        for (unsigned s = 0; s < sizeof SZ4 / sizeof SZ4[0]; s++)   /* C4.12 */
            if (!strcmp(argv[2], "alle18") || strcmp(SZ4[s].name, argv[2]) == 0)
                szenario_lauf("18", &SZ4[s], 0xC4C40000ULL + 1019ULL * s + g_saat_versatz, &g_k4[s]);
        if (strcmp(argv[2], "stufenwahl") == 0) teil_stufenwahl();   /* C3.11: nur der Messlauf Teil 17 (kein Prüfpunkt) */
        printf("NG_TB_TEILLAUF mac_sim %s checks=%u failed=%u\n", argv[2], g_pruef, g_fehl);
        return g_fehl ? 1 : 0;
    }
    teil_steuerwort(vek);
    teil_pdu();
    teil_se();
    teil_pruefer();
    for (unsigned s = 0; s < sizeof SZ / sizeof SZ[0]; s++) szenario_lauf("5", &SZ[s], 0x5EED0000ULL + 977ULL * s, &g_k[s]);
    teil_durchsatz();
    teil_kennzahlen();
    teil_c2_einzeln();
    teil_pruefer_c2();
    for (unsigned s = 0; s < sizeof SZ2 / sizeof SZ2[0]; s++)
        szenario_lauf("11", &SZ2[s], 0xC2C20000ULL + 1009ULL * s, &g_k2[s]);
    teil_c2_kennzahlen();
    if (!kurz) teil_preis();
    teil_c3_einzeln(vek);                                   /* C3.11: Teile 15 – 17 */
    for (unsigned s = 0; s < sizeof SZ3 / sizeof SZ3[0]; s++)
        szenario_lauf("16", &SZ3[s], 0xC3C30000ULL + 1013ULL * s, &g_k3[s]);
    if (!kurz) teil_stufenwahl();
    teil_c4b_einzeln();                                     /* C4b: Teil 18b */
    for (unsigned s = 0; s < sizeof SZ4 / sizeof SZ4[0]; s++)   /* C4.12: Teil 18 (nach Teil 17, die Saaten bleiben) */
        szenario_lauf("18", &SZ4[s], 0xC4C40000ULL + 1019ULL * s, &g_k4[s]);
    printf("NG_TB_RESULT mac_sim %s checks=%u failed=%u\n", g_fehl ? "FAIL" : "PASS", g_pruef, g_fehl);
    return g_fehl ? 1 : 0;
}
