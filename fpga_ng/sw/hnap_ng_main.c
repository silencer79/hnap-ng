/* hnap_ng_main.c - Programm hnap_ng: HNAP-NG Stufe C, Meilenstein C1 (Arbeitspaket C1.10), zweites Programm neben hnap_pl
 *
 *   hnap_ng -r bs|ue [-d /dev/uioN|mem] [-g rxgain] [-t txgain] [-l log] [--sched-sym N] [--latch-lead N] [--rx-offset N]
 *           [--ul-offset N] [--agc] [--lo-correct] [--dl-lo HZ] [--ul-lo HZ] [--no-rf-enable] [--no-tap] [--ta-korr N]
 *   Musterbetrieb ohne MAC (Plan ng/fpga/einbau_plan_c.md §4, §5 Luftprobe 1):
 *           --muster dl|ul|beide [--stufe S] [--al A] [--kand K] [--ek EK] [--dl-maske M] [--ul-maske M]
 *           UE dazu [--ta N]; BS dazu [--schritt N [--stufen S1,S2,...]]; beide [--zeile S]
 *
 * Stellt die PL mit NG_CFG.sw_en = 1 ein (pl_ng_cfg_c1 = 0x312, SCHED.SCHED_SYM = 50; Start nur mit FEATURES[7] und
 * VERSION >= 3.0, pl_init_common) und läuft dann in der Ereignisschleife (SCHED_FIFO 50) mit der Andockschicht
 * phy_ng_bs.c bzw. phy_ng_ue.c. Vorgaben wie hnap_pl: PTT lead 68 / tail 34, RX_OFFSET_SMP = UL_OFFSET_SMP = 35
 * (ng/fpga/einbau_m2.md §8); Funkfaden, AGC, LO-Nachstimmung und Taktwächter unverändert aus pl_radio.c.
 *
 * Musterbetrieb (--muster): die BS setzt je Unterrahmen feste Steuerworte für die Kennung EK (--ek, Vorgabe 0x1234) und
 * füllt die Datenschlitze mit Zählmustern wie --ng-muster von hnap_pl (pl_ng_muster: Zahl z in Byte 0–3, CRC16 wie die
 * MAC); das UE (dieselben --muster/--ek, dazu --ta) folgt den Steuerworten, prüft die DL-Muster und füllt die erteilten
 * UL-Schlitze mit Muster; die BS prüft die UL-Muster. Worte je Unterrahmen (pl_c1_worte, pl_common.c):
 *   dl     ein DL-Wort mit allen DL-Schlitzen (in SF0 ohne D3)
 *   ul     ein UL-Wort mit allen vier UL-Schlitzen (Klasse KU; in SF0 ohne U3) - liegt es in SE2 (--kand 2, --al 3), ohne U2
 *   beide  AL1: DL-Wort und UL-Wort (zwei SE); AL2/AL3: abwechselnd DL (gerader Unterrahmen) und UL (ungerader), AL3 ohne U2
 *   --al 1|2|3 Bündelung (Kandidat SE0, SE0+SE1, alle drei); --al 0: Kandidat je Unterrahmen nach einer Tafel (alle drei
 *   Bündelungen in jedem Rahmen, für Messpunkt b); --kand 0…4 fester Kandidat (0 SE0, 1 SE1, 2 SE2, 3 SE0+1, 4 alle).
 *   Am UE ohne --al/--kand: es folgt dem Kandidaten, den die BS im Wort mitschickt (NDI = 8 | kand), passend zu --schritt.
 *   --schritt N (BS): alle N Sekunden die nächste Einstellung aus (Stufe aus --stufen) × (AL 1, 2, 3); mit --al 0 oder
 *   --kand nur die Stufen (Dämpfungsreihe, Messpunkt b). Jede Weiterschaltung schreibt eine Zeile "[BS] C1 Schritt ...".
 * Alle 10 s eine Zeile je Seite ("[BS] C1 ..." bzw. "[UE] C1 ...", Inhalt im Kopf von phy_ng_bs.c/phy_ng_ue.c und unten bei
 * den Messpunkten), beim Ende die Abschlussstatistik. --zeile S (C1.11, 1 … 600 s, Vorgabe 10) stellt den Abstand der Zeile
 * ein – für die Dämpfungsreihe --zeile 1 (je Sekunde 58,8 Unterrahmen; alle Zahlen der Zeile sind Zuwachs seit der vorigen). Messpunkte der Luftprobe 1 (Plan §5, C1):
 *   (a) BS "Worte AL1 +n AL2 +n AL3 +n" gegen UE "Treffer +n (CNT_SW_TREFFER +n ...)" und "Quote ALx t/s"
 *   (b) je Dämpfungsschritt: UE "SREF SNR ..." (W4 des Pakets Typ 10), "Quote AL1/AL2/AL3", "DL Stufe:richtig/falsch/verloren"
 *   (c) --muster ul: BS "UL Stufe:richtig/falsch/verloren", UE "UL-Schlitze +n"
 *   (d) BS "UL ... Ablage x Hz (min … max)" aus W2 der UL-Pakete (Soll ±30 Hz mit --lo-correct am UE)
 *   (e) mit hnap_pl (sw_en = 0) wie Funkversuch M2
 * MAC (ohne --muster): nur, wenn mit NG_MAC=1 übersetzt (Makefile; HNAP_NG_MAC = 1, Quellen ng/mac/src); sonst Kode 2.
 *   Neue MAC (Arbeitspaket C1.15) auf tap0 (wie hnap_pl; --no-tap ohne TAP). Die Stufe steht in jedem Steuerwort; der
 *   Planer der BS wählt sie je Zuteilung und Richtung. Für die Messungen der Luftprobe 2 (Plan §5, C1, Messpunkte f–k):
 *     BS --stufe S                 beide Richtungen fest in Stufe S
 *     BS --stufe-dl S, --stufe-ul S   je Richtung fest (die andere bleibt beim Planer bzw. bei --stufe)
 *     BS --wechsel N [--stufen S1,S2,...]   alle N Sekunden die nächste Stufe der Liste in beiden Richtungen (Messpunkt h;
 *                                  Vorgabe der Liste 2,5,7,10,12,14 wie die Läufe von Funkversuch M2)
 *     UE --ra-rest HZ              Rest der Ablage aus NG_KTX, unter dem sich das UE anmeldet (Vorgabe 100 Hz, nur mit
 *                                  --lo-correct wirksam; Befund ng/funk/c0_2026-11-28)
 *     UE --ra-sofort               Anmeldung ohne diese Sperre (Rückfall, wenn der Empfangskontext am Gerät nicht anläuft)
 *   Luftprobe 2 (Aufbau wie ng/funk/m2_2026-11-28, Bau: make -C fpga_ng/sw arm-static-c1 -> hnap_ng_mac, oder
 *   arm-static-ng NG_MAC=1 -> hnap_ng):
 *     BS  hnap_ng -r bs -d mem --no-rf-enable -g 22 -t -10                 (f, g, i–k; Stufe vom Planer)
 *         hnap_ng -r bs -d mem --no-rf-enable -g 22 -t -10 --wechsel 2     (h)
 *         hnap_ng -r bs -d mem --no-rf-enable -g 22 -t -10 --stufe-dl 14 --stufe-ul 12   (g mit fester Stufe)
 *     UE  hnap_ng -r ue -d mem --no-rf-enable -g 40 -t -10 --lo-correct [--ta-korr K]
 *   Jede Sekunde eine Zeile "[BS] NG …" bzw. "[UE] NG …" (Inhalt im Kopf von pl_ngbs_mac_zeile, phy_ng_bs.c, und
 *   pl_ngue_mac_zeile, phy_ng_ue.c); dazu einzelne Zeilen "[NG BS] …"/"[NG UE] …" bei RA, Anmeldung, Sperre, verworfenem
 *   COMMIT und Stufenwechsel. Die Zeile "[BS|UE] C1 MAC …" alle 10 s bleibt (Zähler der PL über 10 s).
 *   Laufzeitmessung (C1.16, Plan §1.3 Nr. 6 und §7 Nr. 9): am Ende der Sekundenzeile der BS "Plan µs mittel/max a/b
 *   (n COMMIT, spätestens in Symbol s)" = Rechenzeit vom Interrupt SF_TICK bis zum COMMIT (CLOCK_MONOTONIC; Budget
 *   2,92 ms = 11 Symbole von SCHED_SYM 50 bis zur Grenze Symbol 61), am UE "Antwort µs mittel/max a/b (n COMMIT,
 *   spätestens in Symbol s)" vom Interrupt Steuerbereich bis zum COMMIT (Grenze Symbol 59 des UL-Vorgänger-Unterrahmens);
 *   dieselbe Angabe steht im Musterbetrieb am Ende der Zeile "[BS|UE] C1 …" und über den ganzen Lauf im Abschluss.
 *   Luftformat der Blöcke (C1.16): die MAC weißt die Nutzlast jedes Blocks (ng/mac/src/ngm_pdu.c, Kopf) - BS und UE
 *   brauchen hnap_ng_mac aus demselben Bau; mit einem Stand davor gibt es keine Verständigung.
 * Rahmenregler des UE (einmal je Rahmen, beim Interrupt "Steuerbereich" von Unterrahmen 0, wie hnap_pl_main.c:259-275):
 * AGC aus SYNC_RSSI_E, LO-Nachstimmung (--lo-correct) mit der Ablage aus dem Empfangskontext NG_KTX statt SYNC_CFO
 * (pl_ngue_ablage_hz; SYNC_CFO nur, solange der Kontext n = 0 hat). Ist ein LO-Schritt ausgeführt (Abschlussnummer des
 * Funkfadens), nimmt pl_ngue_lo_schritt den Schritt aus dem Kontext zurück (Plan §3 NG_KTX); Zeile "[NG UE] LO ...".
 *
 * Meilenstein C2 (Arbeitspaket C2.12; Naht ng/fpga/c2_naht.md §9; Plan §5.2 C2.12, C2.18 Luftprobe 3):
 *   Start: nach dem Öffnen des Geräts liest das Programm VERSION und FEATURES. Nur mit FEATURES[8] und VERSION >= 4.0
 *   (pl_c2_bitstrom) schaltet es Wiederholung (NG_CFG.harq_en) und Töne (NG_CFG.ton_en, Tafel symtab_ng3, NG_TON) ein;
 *   an einem Bitstrom C1 (VERSION 3.0) läuft es wie im Stand C1 weiter (harq_en = ton_en = 0, symtab_ng2, keines der neuen
 *   Register wird angefasst) und sagt das in einer Zeile "[NG] Bitstrom … kein Stand C2 …".
 *   Musterbetrieb mit Tönen (harq_en bleibt 0, das NDI-Feld trägt den Kandidaten):
 *     --ton E|B|F       an BS und UE gleich: Quittungsart einzeln (T2), gebündelt (T2), früh (T1). Das UE quittiert die
 *                       DL-Schlitze nach seinen Prüfsummen im PL; die BS vergleicht je Tonpaket die erkannten Töne mit dem,
 *                       was nach ihren Zuteilungen zu erwarten ist. Worte: bei E/B in SE2 (das UE ist Klasse KT), "beide"
 *                       abwechselnd DL/UL ohne U2; bei F nur D0/D1; "dl": je Rahmen ein Bezugsschlitz U0 im Unterrahmen 4
 *                       (ohne UL-Referenz hat die Tonerkennung keinen Rauschbezug) – phy_pl.h, Abschnitt "Meilenstein C2"
 *     --srton T         SR-Ton 8 … 43 (Vorgabe 22), an BS und UE gleich
 *     --sr N            UE: alle N Unterrahmen eine Anforderung (UE_TON.sr; das PL sendet sie im nächsten Tonsymbol)
 *     Zeile "[BS] C1 …" mit dem Abschnitt "; C2 Töne Art a SR-Ton t: T1 Pakete +n (verloren, ohne Rauschbezug, ohne Plan) Soll
 *     +s erkannt +e verpasst +v falsch +q/+r SR +n Pegel mittel/min/max …, falsche …; T2 …; SR-Pegel …; Rauschbezug RB …;
 *     CNT_TON +n (Tonpakete: +n Töne)", Zeile "[UE] C1 …" mit "; C2 Töne Art a SR-Ton t: Klasse KT +n KTU +n; DL nach
 *     Prüfsumme richtig/falsch +a/+b; Töne gesendet T2 +…(Ton 0 … 7) SR-Ton +n, T1 +…(Ton 0 … 3) SR-Ton +n (n Lesungen);
 *     Tonregel gleich/abweichend/offen +a/+b/+c; SR gesetzt +n (beim Lesen noch offen +n); CNT_TON +n".
 *     Messpunkt (a) der Luftprobe 3 allein an der BS: "verpasst" gegen "Soll" (solange der DL trägt, sendet das UE jeden
 *     erwarteten Ton – Gegenprobe "Töne gesendet" und "Tonregel" am UE), "falsch" = Töne ohne Anlass; (b) "Pegel".
 *   MAC (ohne --muster): harq_en = ton_en = 1 an einem Bitstrom C2 (NG_CFG 0x372), an BS und UE gleich einzustellen:
 *     --kein-harq       ohne Wiederholung (Messpunkt "HARQ aus"; DL wie C1 mit --rand-dl, Töne nur als Anforderung)
 *     --keine-toene     ohne Töne (Wiederholung dann nur im UL, UL-Zugriff nur über die Abfrage)
 *     BS --quittung E|B|F|aus   jeder Nutzer fest in dieser Quittungsart (sonst wählt Regel (h) der Naht)
 *     BS --kein-sr      keine SR-Töne vergeben (jeder Nutzer wird nur abgefragt)
 *     BS --zwang N [--zwang-nach S]   Messpunkt "erzwungene Stufe über der tragenden": abwechselnd S Sekunden (Vorgabe 10)
 *                       Planer und S Sekunden feste Stufe = häufigste Stufe der Planer-Phase + N je Richtung (höchstens 14);
 *                       jede Umschaltung schreibt eine Zeile "[NG BS] Zwang …". Schließt --stufe*, --wechsel aus.
 *     BS --ng-ton C16,XN,XM   Schwellen der Tonerkennung (NG_TON; Vorgabe 128,36,60), auch im Musterbetrieb
 *     --ton-spur        je Tonpaket (BS) bzw. je Unterrahmen (UE) eine Zeile "[BS|UE] TON …" (phy_ng_bs.c, phy_ng_ue.c);
 *                       auch im Musterbetrieb – rund 118 bzw. 59 Zeilen je Sekunde, nur in eine Datei umleiten
 *     Sekundenzeilen "[BS] NG …"/"[UE] NG …" mit dem Abschnitt "; C2 harq_en h ton_en t: …" (Inhalt im Kopf von
 *     pl_ngbs_mac_zeile und pl_ngue_mac_zeile): Erstfehlerrate, Sendungen je Block 1/2/3/4, abgebrochene Blöcke
 *     (Restfehler), Quittungen (erkannt, widersprüchlich), Anforderungstöne, Zähler CNT_TON und CNT_HARQ_KOMB.
 *
 * Versuchsoptionen der BS aus der Luftprobe 3 (ng/funk/c2_2026-11-29, Befund 3; seit der Luftprobe im Programm, Hilfetext
 * mit C3.14; alle Vorgabe 0 = wie bisher; ngm_phy.h ngm_bs_cfg):
 *     --kg-glatt N      0 … 5: gemeldete DL-Kanalgüte geglättet, snr_dl += (Meldung − snr_dl) / 2^N (kg_glatt)
 *     --schleife N      0 … 6: Schritte der äußeren Schleife DL und UL durch 2^N (schleife_teiler)
 *     --erstfehler P    5 … 40: Ziel der äußeren Schleife in Prozent Erstfehler (erstfehler_ziel; 0 = 10 %)
 *
 * Meilenstein C3 (Arbeitspaket C3.14; Naht ng/fpga/c3_naht.md §12; Plan §5.3 Zeile C3.14):
 *   Start: nach dem Öffnen des Geräts liest das Programm VERSION und FEATURES. Nur mit VERSION >= 5.0 und FEATURES[10]
 *   (pl_c3_bitstrom) läuft es weiter, sonst Exit 1 ohne einen Schreibzugriff, mit dem Hinweis auf Bitstrom und Programme des
 *   Stands C2 (ng/stand/c2_bau, ng/stand/c2_sw) – einen Betrieb "wie C2" gibt es in diesem Programm nicht mehr. Dann stellt es
 *   ein (pl_cfg.c3 = 1; pl_init_common, alles vor CTRL): NG_CFG wie C2 (MAC 0x372, Musterbetrieb 0x312 bzw. 0x352 mit --ton),
 *   Tafel symtab_ng4, NG_SYNC = {ra_vorw, fenster, halt} (--sync-halt, --sync-fenster, --ra-vorw),
 *   NG_UE_ID mit sb_lesen. Steuerworte immer im Kode T3 (Ring 108 bit, SW_TAB.ring_l 108). Zeile "[NG] Bitstrom … Stand C3 …".
 *   Steht FEATURES[5] noch (Bitstrom der Stufe 1 oder 2 des Abbaus), sagt die Zeile das. C3.20: die Option --ra-alt (Stufe 1:
 *   Tafel symtab_ng3, alter RA-Burst über UE_RACH, ngm_bs_ra) ist entfallen; das Programm läuft an Stufe 2 und Stufe 3.
 *     --sync-halt N     0 … 31: NG_SYNC.halt, Rahmen Freilauf (Vorgabe 16); --sync-fenster N 0 … 63: NG_SYNC.fenster in
 *                       Abtastwerten (Vorgabe 4); BS --ra-vorw 0|1: Anfrage mit Vorwissen "Ablage 0" (Vorgabe 1)
 *     UE --neusuche N   Neusuche erzwingen nach N Steuerbereichen in Folge ohne Signal (Vorgabe 24 = 0,41 s; 0 = nie)
 *     BS --zelle N      Zellkennung 1 … 255 im Systemblock (Vorgabe 1); UE --zelle N im Musterbetrieb: erwartete Zelle
 *     BS --b-kode N     Rückzugsfaktor B = 2^N im Systemblock, 0 … 3 (Vorgabe 1 = B 2 wie bisher fest)
 *     Systemblock: bs_tx = TX1-Dämpfung der BS aus -t (bs_tx = −t, 0 … 63; ohne -t 0), ra_ziel = RX-Gain der BS aus -g (0 … 63;
 *                       ohne -g 0); das UE stellt damit die Sendepegelregel ein (statt der Sync-Info)
 *     MAC, BS (Luftprobe 3, Befunde 3, 4, 6; ngm_phy.h; alle Vorgabe 0 = wie C2):
 *       --gemischt N    wdh_gemischt: N = s + 1 = Wiederholung und neuer Block im selben Wort auch über Stufe 2 bis Stufe s
 *                       (nur die erste Wiederholung eines Blocks), 0 … 15
 *       --abfrage-frei N   solange höchstens N Nutzer angemeldet sind, je Unterrahmen eine freie Abfrage reihum (0 … 64)
 *       --ul-leer N     eine UL-Sendung ohne Signal zählt nicht auf die Frist H5; abgebrochen erst nach N solchen (0 … 255;
 *                       Empfehlung 16)
 *   Musterbetrieb mit C3: die BS sendet in jedem Rahmen einen Systemblock (rahmen = laufende Rahmennummer, ra_offen 0), das UE
 *   liest ihn (sb_lesen) und zählt gültig/falsch (Messpunkt "Fehlerrate des Systemblocks"); keine Anmeldung, --ta N bleibt.
 *     UE --anfrage N    alle N Rahmen eine Anfrage (RA-Burst mit Ring T3, Kennung 0x5A0000 | EK, anlass 0) im UL-SF0 mit dem
 *                       TIMING_ADVANCE des Musters (--ta; für rach_timing ohne Vorhalt --ta 0); die BS zählt jedes Paket Typ 12
 *                       (gültig, falsch, verloren, Kennung fremd, rach_timing, Messwerte der Referenz) – Messpunkt der Anfrage
 *   Vorgabe des SR-Tons jetzt 8 (Träger k = −6) statt 22 (k = +1 im Rauschbuckel der BS, Luftprobe 3 Befund 1).
 *   Rahmenregler des UE: AGC nur in Rahmen mit neuer Akquisition (CNT_SYNC gestiegen; im Freilauf ist SYNC_RSSI_E alt), LO wie
 *   bisher; die Sendepegelregel nimmt bs_tx/ra_ziel des letzten gültigen Systemblocks.
 *   Zeilen (zusätzlich, die Zeilen von C1 und C2 bleiben Wort für Wort): mit MAC jede Sekunde nach "[BS|UE] NG …" die Zeilen
 *   "[BS|UE] C3 …", "[BS|UE] C3 MAC …" und an der BS "[BS] C3 STUFEN …"; im Musterbetrieb mit der Zeile "[BS|UE] C1 …" die
 *   Zeile "[BS|UE] C3 …". Formate wörtlich im Kopf von phy_ng_bs.c und phy_ng_ue.c.
 *
 * C3-Nachtrag (C3.14n, 2026-11-29; Naht ng/fpga/c3_naht.md, Absatz "Entschieden am 2026-11-29 08:20"):
 *   A1 SYNC_THR "S3" (pl_sync_thr_einstellen, phy_pl.h): BS schreibt beim Start 0x28F64000 (16,0/12,8); UE beim Start
 *     0x5C297D71 (22,4/19,2), nach der ersten angenommenen Akquisition 0x28F64000, nach jedem Verlust und vor jeder
 *     erzwungenen Neusuche wieder 0x5C297D71 – die Umschaltung macht die Andockschicht (phy_ng_ue.c, Kopf "C3-Nachtrag").
 *     (C3.20: die Ausnahme für --ra-alt entfällt mit der Option.)
 *     --sync-thr 0xHHHHLLLL   BS und UE: fester Wert (beide 16-bit-Hälften ≠ 0: [31:16] Synchronisation, [15:0]
 *                       Erkennung, je 64 · Schwelle²), Umschaltung aus – für Messreihen.
 *   A2 Tontafel: Tafel 4 (symtab_ng4 und schlitz_ton4.hex; C3.20: ohne --ra-alt und Tafel 3) – an die MAC der BS als
 *     ngm_bs_cfg.tontafel = 4 bzw. 0 (nach ihr vergibt die BS die SR-Töne: 22 bzw. 18) und an die Zeilen "TON …" von
 *     --ton-spur (Ton → Träger k). Der Vorgabe-SR-Ton des Musterbetriebs bleibt 8 (Tafel 3: k = −6, Tafel 4: k = −12).
 *   Vorgaben des Stands C3 an der BS mit MAC (C3-Naht, Absatz oben; Messlauf C3.13, Bericht c3.13-mac-sim.md; im MAC-Kern
 *     bleiben die Vorgaben 0): --schleife 3, --erstfehler 20, --kg-glatt 0, --gemischt 15, --abfrage-frei 2, --ul-leer 16.
 *     Jede Option überschreibt ihren Wert, auch mit 0 (= Verhalten C2; --erstfehler 0 = Ziel 10 %). Hilfetext und
 *     Startzeile "[NG] neue MAC (BS), Stand C3: …" nennen die wirksamen Werte und ob sie Vorgabe oder Option sind.
 *
 * Exit-Code: 0 Ende (SIGINT/SIGTERM), 1 PL-Gerät bzw. Start (auch: Bitstrom nicht Stand C3), 2 Aufruf,
 * 3 Taktwächter (STAT_LCLK_HZ außerhalb).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <getopt.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <net/if.h>
#include <net/if_arp.h>
#include <sys/ioctl.h>
#include <sys/socket.h>

#include "phy_pl.h"
#include "pl_radio.h"

#ifndef HNAP_NG_MAC
#define HNAP_NG_MAC 0
#endif
#if HNAP_NG_MAC
#include "ngm_phy.h"
#include "ngm_tafeln.h"
#include "ngm_tap.h"

_Static_assert(PL_TONTAFEL_3 == NGM_TONTAFEL_3 && PL_TONTAFEL_4 == NGM_TONTAFEL_4,
               "Tontafel: phy_pl.h und ng/mac/src/ngm_tafeln.h (C3-Nachtrag)");

/* MAC-Weg der Andockschicht (phy_ng_bs.c, phy_ng_ue.c; phy_pl.h bleibt unverändert, deshalb hier wiederholt) */
void pl_ngbs_mac_zeile(pl_ngbs *b, char *buf, size_t len);
void pl_ngue_mac_zeile(pl_ngue *u, char *buf, size_t len);
void pl_ngue_mac_lo(pl_ngue *u, int aktiv, int offen);
void pl_ngue_mac_einstellen(unsigned bereit_sf, double rest_hz, int sperre_aus);
#endif

/* C2: Zeilen "TON …" der Andockschicht (--ton-spur) */
static void ton_spur_bs(void *arg, const char *z) { (void)arg; printf("[BS] %s\n", z); }
static void ton_spur_ue(void *arg, const char *z) { (void)arg; printf("[UE] %s\n", z); }

/* Meilenstein C4 (Arbeitspaket C4.13; Naht ng/fpga/c4_naht.md §9; phy_pl.h Abschnitt "Meilenstein C4"): nach der Prüfung auf
 * den Stand C3 setzt hnap_ng cfg.c4 = pl_c4_bitstrom (VERSION >= 6.0 und FEATURES[9]). Ohne C4 läuft alles wie im Stand C3, die
 * Optionen --fein, --ul-snr-soll, --mitteln, --tau-sprung, --ktx-bs, --pu-mitte, --ta8, --pegel werden dann mit einer Meldung
 * auf 0 gesetzt. Mit C4: NG_KTX_CFG = pl_ng_ktx_cfg_wert(--mitteln 1, --ktx-bs, --pu-mitte, 2, --tau-sprung) beim Start;
 * ngm_bs_cfg.fein/ul_snr_soll/ktx_bs bzw. ngm_ue_cfg.fein. Rahmenregler des UE: AGC-Schritt → pl_ngue_hg_neu; RP5 →
 * pl_ngue_rp5 (nur mit -t: TX1 = -t − grobe Stufe, nie über -t); lo_schritt_hz der MAC als Zuschlag zum UL-LO der nächsten
 * Nachstimmung (fc.ul_lo). Zeilen "[BS|UE] C4 …" nach den Zeilen "C3 …".
 * C4b (Sondierung, Format G; phy_pl.h "Meilenstein C4", C4b): --sond P (Periode in Unterrahmen 1, 2, 4 … 64, 0 = aus, Vorgabe 0;
 * an BS und UE gleich: Tafel symtab_ng5; BS: ngm_bs_cfg.sond_periode, RX_SOND je Plan) und --gruppe 0|1 (BS: ngm_bs_cfg.gruppen,
 * Format G statt Einzelelement für ruhende Nutzer; wirkt nur mit --fein; das UE folgt dem Konfigurations-Element) – nur ohne
 * --muster und nur am Bitstrom C4; die Sondierung sendet das PL nur mit Tönen (ton_en).
 * C4c: --ta-dl N (N = 0, 1, -1; Vorgabe 0 = aus; nur -r ue, nur mit --fein, sonst Abbruch) → ngm_ue_cfg.ta_dl: die UE-MAC gleicht
 * die Bewegung ihrer eigenen DL-Zeitlage seit der Anmeldung im Zeitvorhalt aus (Kopf ngm_ue.c "ta_dl"; -1 nur Prüfschalter).
 * C4m: --ra-leise N (N = 0, 1; Vorgabe 0 = aus, bis es am Gerät gemessen ist; nur -r ue, nur mit --fein, sonst Abbruch) →
 * ngm_ue_cfg.ra_leise: die Anfragen der Anmeldung gehen abwechselnd 36 dB gedämpft und mit voller Leistung hinaus, die erste
 * leise – ein nahes UE übersteuert die BS dann nicht (Kopf ngm_ue.c "ra_leise"). Die BS braucht keinen Schalter: sie liest
 * die Dämpfung aus der Anfrage und trägt die absolute Anfangsdämpfung in die Antwort ein (beide Seiten ab Stand C4m).
 * C4d: --sync-eng N (N = 0, 1; Vorgabe 0 = aus; nur -r ue, wirkt nur mit MAC und Stand C4) → pl_cfg.sync_eng: NG_SYNC.fenster 1
 * statt --sync-fenster; die Andockschicht öffnet das Fenster auf 4, wenn zwei Akquisitionen in Folge dieselbe Lage außerhalb
 * melden, bis zur nächsten angenommenen (ue_sync_wache in phy_ng_ue.c; Befund und Regel dort).
 * C4e: am UE mit --fein (neue MAC, Bitstrom C4) sind --ta-dl 1 und --sync-eng 1 die Vorgabe; --ta-dl 0 und --sync-eng 0
 * schalten sie ab, ein ausdrückliches --sync-fenster N gilt statt der Vorgabe --sync-eng 1. */
#define NG_ZEILE_US   10000000ull        /* Vorgabe: alle 10 s eine Zeile (--zeile S) */
#define NG_MAC_ZEILE_US 1000000ull       /* MAC: jede Sekunde eine Zeile */
#define NG_SCHRITT_MAX 64
#define NG_WECHSEL_MAX 16
/* C3-Nachtrag (Kopf): Vorgaben des Stands C3 an der BS mit MAC (ngm_bs_cfg; im MAC-Kern bleiben die Vorgaben 0) */
#define NG_UE_AGC_SOLL_DB  (-18.0)           /* C4l: Sollpegel der Empfangsregelung des UE */
/* C4o: Taktnachführung des UE (--takt 0|1, Vorgabe 1; Kopf in pl_radio.h). Einmal je Rahmen am Rahmenregler:
 *   Fang: sobald die LO-Nachstimmung NG_TAKT_BEREIT Rahmen lang ruht, Verstellung = (LO-Korrektur + geglätteter Rest
 *     der Ablage) / DL-Frequenz – LO und Abtasttakt haben dieselbe Referenz, die Ablage des LO ist die des Takts.
 *   Halten: alle NG_TAKT_FENSTER Rahmen das Mittel der DL-Zeitlage (SREF, 1/8 Abtastwert, > 0 = der DL kommt spät = der
 *     eigene Takt ist zu schnell) auf 0 regeln: Verstellung = I − KP·τ, I −= KI·τ. Ein Schritt (0,018 ppm) bewegt die
 *     Zeitlage um 0,0375 Achtel je Sekunde; mit KP 1,5 und KI 0,05 ist der Kreis gedämpft (Zeitkonstante rund 20 s).
 *   Ein Rastersprung des PL (CNT_SYNC + 1 mit SYNC_ST.dt ≠ 0; dt < 0 = eigener Takt zu langsam) zieht I um
 *     NG_TAKT_ZUG Schritte nach und verwirft das laufende Fenster (das Mittel über einen Sprung sagt nichts).
 *   Enges Fenster: Steht die Zeitlage NG_TAKT_ENG_N Fenster in Folge innerhalb ± NG_TAKT_ENG_TAU, braucht das Raster
 *     keinen Schritt mehr. Dann wird der Grundwert des Annahmefensters der Synchronisation 0 (pl_cfg.ng_sync; die Wache
 *     ue_sync_wache öffnet es wie bisher nach zwei gleichen verworfenen Lagen in Folge). Grund (Gerät 2026-12-02): genau
 *     alle 256 Rahmen (34,8 s) meldet die Synchronisation einen Rahmen lang die Lage +1 und im nächsten −1; mit Fenster 1
 *     sprang das Raster dabei hin und zurück. Nach einem Rastersprung trotzdem, bei Zeitlage außerhalb ± 3,5 Achtel und
 *     ohne Synchronisation gilt wieder der alte Grundwert. Nur mit --sync-eng 1 (Vorgabe mit --fein).
 * Mit stehender Zeitlage gibt es keinen Rastersprung mehr. Beim Programmende steht wieder der Grundwert im Register. */
#define NG_TAKT_ENG_N   4u
#define NG_TAKT_ENG_TAU 2.0
#define NG_TAKT_FENSTER 8u
#define NG_TAKT_BEREIT  8u
#define NG_TAKT_KP      1.5
#define NG_TAKT_KI      0.05
#define NG_TAKT_ZUG     2.0
#define NG_BREIT_US     100000ull     /* C4p: Abstand der Lesungen des Breitbandpegels an der BS */
/* C4n: Suche der Empfangsverstärkung ohne Synchronisation (Regel an der Hauptschleife) */
#define NG_UE_SUCHE_S1     2u                /* so viele an S1 gescheiterte Erkennungen ohne Akquisition ... */
#define NG_UE_SUCHE_FENSTER_S 2.5            /* ... in diesem Fenster: ein Schritt nach unten */
#define NG_UE_SUCHE_DB     14                /* Schrittweite (40 -> 26 -> 12 -> Anschlag) */
#define NG_UE_SUCHE_ZURUECK_S 5.0            /* so lange ohne solchen Befund: zurück auf den Startwert */
#define NG_C3_SCHLEIFE     3                 /* schleife_teiler: Schritte der äußeren Schleife durch 2^3 = 8 */
#define NG_C3_ERSTFEHLER   20                /* erstfehler_ziel: 20 % Erstfehler */
#define NG_C3_KG_GLATT     0                 /* kg_glatt: aus */
#define NG_C3_GEMISCHT     15                /* wdh_gemischt: gemischtes Wort bis Stufe 14 (N = s + 1) */
#define NG_C3_ABFRAGE_FREI 2                 /* abfrage_frei: freie Abfrage bis 2 Nutzer */
#define NG_C3_UL_LEER      16                /* ul_leer_max: Abbruch nach 16 UL-Sendungen ohne Signal */

static volatile int g_stop = 0;
static void on_sig(int s) { (void)s; g_stop = 1; }

static const struct option OPTS[] = {
    {"role", required_argument, NULL, 'r'}, {"dev", required_argument, NULL, 'd'},
    {"rxgain", required_argument, NULL, 'g'}, {"txgain", required_argument, NULL, 't'},
    {"ul-mcs", required_argument, NULL, 'u'}, {"dl-mcs", required_argument, NULL, 'm'},
    {"log", required_argument, NULL, 'l'}, {"sched-sym", required_argument, NULL, 1},
    {"latch-lead", required_argument, NULL, 2}, {"rx-offset", required_argument, NULL, 3},
    {"ul-offset", required_argument, NULL, 4}, {"agc", no_argument, NULL, 5}, {"lo-correct", no_argument, NULL, 6},
    {"dl-lo", required_argument, NULL, 7}, {"ul-lo", required_argument, NULL, 8},
    {"no-rf-enable", no_argument, NULL, 9}, {"no-tap", no_argument, NULL, 10}, {"help", no_argument, NULL, 'h'},
    {"ta-korr", required_argument, NULL, 12},
    {"rx-agc", required_argument, NULL, 92}, {"rx-gain-min", required_argument, NULL, 93},     /* C4i */
    {"rx-gain-max", required_argument, NULL, 94},
    {"muster", required_argument, NULL, 20}, {"stufe", required_argument, NULL, 21}, {"al", required_argument, NULL, 22},
    {"kand", required_argument, NULL, 23}, {"ek", required_argument, NULL, 24}, {"ta", required_argument, NULL, 25},
    {"schritt", required_argument, NULL, 26}, {"stufen", required_argument, NULL, 27},
    {"dl-maske", required_argument, NULL, 28}, {"ul-maske", required_argument, NULL, 29},
    {"stufe-dl", required_argument, NULL, 30}, {"stufe-ul", required_argument, NULL, 31},
    {"wechsel", required_argument, NULL, 32}, {"ra-rest", required_argument, NULL, 33}, {"ra-sofort", no_argument, NULL, 34},
    {"zeile", required_argument, NULL, 35}, {"rand-dl", required_argument, NULL, 36},
    /* C2 */
    {"ton", required_argument, NULL, 37}, {"srton", required_argument, NULL, 38}, {"sr", required_argument, NULL, 39},
    {"ton-spur", no_argument, NULL, 40}, {"kein-harq", no_argument, NULL, 41}, {"keine-toene", no_argument, NULL, 42},
    {"quittung", required_argument, NULL, 43}, {"kein-sr", no_argument, NULL, 44}, {"zwang", required_argument, NULL, 45},
    {"zwang-nach", required_argument, NULL, 46}, {"ng-ton", required_argument, NULL, 47},
    {"kg-glatt", required_argument, NULL, 48}, {"schleife", required_argument, NULL, 49},
    {"erstfehler", required_argument, NULL, 50},
    /* C3 */
    {"zelle", required_argument, NULL, 62}, {"b-kode", required_argument, NULL, 63},
    {"gemischt", required_argument, NULL, 64}, {"abfrage-frei", required_argument, NULL, 65},
    {"ul-leer", required_argument, NULL, 66}, {"sync-halt", required_argument, NULL, 67},
    {"sync-fenster", required_argument, NULL, 68}, {"ra-vorw", required_argument, NULL, 69},
    {"neusuche", required_argument, NULL, 70}, {"anfrage", required_argument, NULL, 71},
    {"sync-thr", required_argument, NULL, 72},                  /* C3-Nachtrag */
    /* C4 */
    {"fein", no_argument, NULL, 80}, {"ul-snr-soll", required_argument, NULL, 81}, {"mitteln", required_argument, NULL, 82},
    {"tau-sprung", required_argument, NULL, 83}, {"ktx-bs", required_argument, NULL, 84},
    {"pu-mitte", required_argument, NULL, 85}, {"ta8", required_argument, NULL, 86}, {"pegel", required_argument, NULL, 87},
    {"sond", required_argument, NULL, 88}, {"gruppe", required_argument, NULL, 89},   /* C4b */
    {"ta-dl", required_argument, NULL, 90},                     /* C4c */
    {"ra-leise", required_argument, NULL, 95},                  /* C4m */
    {"takt", required_argument, NULL, 96},                      /* C4o */
    {"rx-breit", required_argument, NULL, 97},                  /* C4p */
    {"spitze", required_argument, NULL, 98},                    /* C4q */
    {"vorverz", required_argument, NULL, 99},                   /* C4r */
    {"sync-eng", required_argument, NULL, 91},                  /* C4d */
    {NULL, 0, NULL, 0}};

/* Luftprobe 2 (ng/funk/c1_2026-11-28, Befund 4): tap0 bekam bei jedem Programmstart eine neue zufällige Hardware-Adresse;
 * nach dem Neustart nur einer Seite hatte die Gegenseite noch die alte im ARP-Speicher. Die Adresse ist jetzt fest je
 * Gerät und Rolle: 02:48:4e:<0 BS | 1 UE>:<die zwei letzten Bytes der Adresse von eth0>. */
#if HNAP_NG_MAC
static void tap_adresse_fest(const char *name, int bs)
{
    unsigned e[6] = { 0, 0, 0, 0, 0, 0 };
    FILE *f = fopen("/sys/class/net/eth0/address", "r");
    if (f) {
        if (fscanf(f, "%x:%x:%x:%x:%x:%x", &e[0], &e[1], &e[2], &e[3], &e[4], &e[5]) != 6) e[4] = e[5] = 0;
        fclose(f);
    }
    struct ifreq ifr;
    memset(&ifr, 0, sizeof ifr);
    strncpy(ifr.ifr_name, name, IFNAMSIZ - 1);
    ifr.ifr_hwaddr.sa_family = ARPHRD_ETHER;
    unsigned char *a = (unsigned char *)ifr.ifr_hwaddr.sa_data;
    a[0] = 0x02; a[1] = 0x48; a[2] = 0x4e; a[3] = bs ? 0x00 : 0x01; a[4] = (unsigned char)e[4]; a[5] = (unsigned char)e[5];
    int sk = socket(AF_INET, SOCK_DGRAM, 0);
    if (sk < 0 || ioctl(sk, SIOCSIFHWADDR, &ifr) < 0)
        fprintf(stderr, "[NG] feste Adresse für %s nicht gesetzt (%s) - weiter mit der zufälligen\n", name, strerror(errno));
    else
        printf("[NG] %s: Hardware-Adresse fest %02x:%02x:%02x:%02x:%02x:%02x\n", name, a[0], a[1], a[2], a[3], a[4], a[5]);
    if (sk >= 0) close(sk);
}
#endif

static void usage(void)
{
    printf("hnap_ng -r bs|ue [-d /dev/uioN|mem] [-g rxgain] [-t txgain] [-l loglevel] [--sched-sym N] [--latch-lead N]\n"
           "        [--rx-offset N] [--ul-offset N] [--agc] [--lo-correct] [--dl-lo HZ] [--ul-lo HZ] [--no-rf-enable]\n"
           "        [--no-tap] [--ta-korr N]\n"
           "        [--rx-agc 0|1] (Empfangsverstärkung regeln; Vorgabe 1 mit --fein und MAC, -g ist dann der Startwert;\n"
           "            am UE die Regel von --agc)   BS: [--rx-gain-min DB] [--rx-gain-max DB] (Bereich, Vorgabe 0 … 34)\n"
           "        --muster dl|ul|beide [--stufe S] [--al 0|1|2|3] [--kand 0..4] [--ek EK] [--dl-maske M] [--ul-maske M]\n"
           "        UE: [--ta N]   BS: [--schritt SEKUNDEN [--stufen S1,S2,...]]   beide: [--zeile SEKUNDEN]\n"
           "        MAC (ohne --muster): BS [--stufe S] [--stufe-dl S] [--stufe-ul S] [--wechsel SEKUNDEN [--stufen S1,S2,...]]\n"
           "                             UE [--ra-rest HZ] [--ra-sofort]   BS [--rand-dl DB] (Abstand der DL-Stufenwahl,\n"
           "                             Vorgabe 3.0 dB zusätzlich; wirkt mit C2 nur noch für Nutzer ohne Quittung)\n"
           "        C2 (Bitstrom mit FEATURES[8] und VERSION >= 4.0, sonst Betrieb wie C1):\n"
           "          Muster: [--ton E|B|F] [--srton 8..43] UE: [--sr N]   Töne: Quittungsart, SR-Ton (Vorgabe %u), alle N\n"
           "                  Unterrahmen eine Anforderung; BS und UE gleich einstellen\n"
           "          MAC:    [--kein-harq] [--keine-toene] (BS und UE gleich)   BS: [--quittung E|B|F|aus] [--kein-sr]\n"
           "                  [--zwang N [--zwang-nach S]] (abwechselnd S s Planer und S s tragende Stufe + N)\n"
           "          beide:  BS [--ng-ton C16,XN,XM] (Vorgabe %u,%u,%u)   [--ton-spur] (je Tonpaket/Unterrahmen eine Zeile)\n"
           "        BS mit MAC, äußere Schleife (Luftprobe 3; Vorgaben des Stands C3 – jede Option überschreibt, 0 = wie C2):\n"
           "          [--kg-glatt 0..5] (Glättung der DL-Kanalgüte 1/2^N je Meldung, Vorgabe %d) [--schleife 0..6] (Schritte\n"
           "          der äußeren Schleife durch 2^N, Vorgabe %d) [--erstfehler 0|5..40] (Ziel in %% Erstfehler, 0 = 10 %%,\n"
           "          Vorgabe %d)\n"
           "        C3 (Bitstrom mit VERSION >= 5.0 und FEATURES[10] nötig, sonst Abbruch ohne Schreibzugriff):\n"
           "          [--sync-halt 0..31] (Freilauf, Vorgabe %u Rahmen) [--sync-fenster 0..63] (Vorgabe %u Abtastwerte)\n"
           "          [--sync-thr 0xHHHHLLLL] (SYNC_THR fest an BS bzw. UE, ohne Umschaltung; sonst BS 0x%08x, UE 0x%08x in\n"
           "              freier Suche und 0x%08x nach der ersten Akquisition)\n"
           "          BS: [--ra-vorw 0|1] (Anfrage mit Vorwissen Ablage 0, Vorgabe 1) [--zelle 1..255] (Vorgabe %u)\n"
           "              [--b-kode 0..3] (B = 2^N im Systemblock, Vorgabe %u); bs_tx = -t, ra_ziel = -g (0..63)\n"
           "          BS mit MAC (Luftprobe 3; Vorgaben des Stands C3, 0 = wie C2): [--gemischt 0..15] (N = s + 1: gemischtes\n"
           "              Wort bis Stufe s, Vorgabe %d) [--abfrage-frei 0..64] (freie Abfrage bis N Nutzer, Vorgabe %d)\n"
           "              [--ul-leer 0..255] (UL-Sendungen ohne Signal bis zum Abbruch, Vorgabe %d)\n"
           "              Tontafel der MAC: 4 (symtab_ng4)\n"
           "          UE: [--neusuche N] (Neusuche nach N Steuerbereichen ohne Signal, Vorgabe %u, 0 = nie)\n"
           "              Musterbetrieb: [--zelle 1..255] (erwartete Zelle des Systemblocks) [--anfrage N] (alle N Rahmen\n"
           "              eine Anfrage mit der Kennung 0x5A0000 | EK; mit --ta 0 ohne Vorhalt); SR-Ton-Vorgabe mit C3 %u\n"
           "        C4 (Bitstrom mit VERSION >= 6.0 und FEATURES[9], sonst Betrieb wie C3 und diese Optionen wirken nicht;\n"
           "            ohne Option überall aus = Stand C3):\n"
           "          MAC, BS und UE: [--fein] (Zeitlage in 1/8, Leistung, Frequenz, Kontext; an BS und UE gleich einstellen)\n"
           "          MAC, BS: [--ul-snr-soll 0..255] (Soll des UL-SNR in dB, Vorgabe 0 = keine Leistungsregelung, am Gerät 26)\n"
           "          BS: [--ktx-bs 0|1] [--pu-mitte 0|1] (NG_KTX_CFG.ktx_bs, .pu_mitte; Vorgabe 0)\n"
           "          UE: [--mitteln 0|1] (NG_KTX_CFG.mitteln fest aus/ein; Vorgabe: Musterbetrieb aus, MAC nach RM1)\n"
           "              [--tau-sprung 0..15] (Wächter NG_KTX_CFG.tau_sprung in Achteln, Vorgabe 0 = aus)\n"
           "              Musterbetrieb: [--ta8 0..65535] (Zeitvorhalt in 1/8 über NG_TA/NG_STELL_AB statt --ta)\n"
           "              [--pegel 0..127] (NG_PEGEL: Dämpfung in 0,25 dB, Vorgabe 0)\n"
           "          MAC, BS und UE: [--sond 0|1|2|4|..|64] (Sondierperiode in Unterrahmen, Vorgabe 0 = aus; Tafel symtab_ng5,\n"
           "              an BS und UE gleich)   BS: [--gruppe 0|1] (Format G für ruhende Nutzer, mit --fein; Vorgabe 0)\n"
           "          MAC, UE: [--ta-dl 0|1|-1] (DL-Zeitlage im Zeitvorhalt ausgleichen, nur mit --fein; Vorgabe 0 = aus)\n"
           "          MAC, UE: [--ra-leise 0|1] (Anmeldung beginnt 36 dB leiser, nur mit --fein; Vorgabe 0 = aus)\n"
           "          UE: [--takt 0|1] (Abtasttakt der BS nachführen, Vorgabe 1; braucht --lo-correct)\n"
           "          BS: [--rx-breit 0|1] (Empfangsregelung wertet auch den Breitbandpegel des Funkbausteins, Vorgabe 1)\n"
           "          [--spitze DB] (Spitzenbegrenzung im Sender: Schwelle in dB über dem Effektivwert, 4.0 ... 12.0; 0 = aus,\n"
           "          Vorgabe; braucht den Bitstrom des Stands C4q)\n"
           "          [--vorverz DATEI] (Vorverzerrung im Sender: Tabelle der Weboberfläche, /etc/hnap_ng/vorverz.tab; wirkt\n"
           "          nur, wenn ihr tx_db auf 0,05 dB zu -t passt; ohne Option aus; braucht den Bitstrom des Stands C4r)\n"
           "HNAP-NG Stufe C (C1): NG_CFG 0x%03x (sw_en), SCHED_SYM %u; seit C3 nur Bitstrom des Stands C3 (oben).\n"
           "  Musterbetrieb: feste Steuerworte für die Kennung EK (Vorgabe 0x%04x) und Zählmuster in den Datenschlitzen;\n"
           "  --stufe 0 ... %u (Vorgabe 2), --al 1|2|3 Bündelung (Vorgabe 1; UE ohne --al: folgt dem Wort), --al 0 Kandidat je\n"
           "  Unterrahmen nach Tafel, --kand fester Kandidat (0 SE0, 1 SE1, 2 SE2, 3 SE0+1, 4 alle), --ta N TIMING_ADVANCE des\n"
           "  UE (Funkversuch M2: 14), --schritt N: alle N s nächste Stufe/Bündelung (Dämpfungsreihe).\n"
           "  Ohne --muster nur mit der neuen MAC (Bau mit NG_MAC=1; dieser Bau: %s).\n"
           "  Vorgaben: PTT lead %u tail %u, --rx-offset %d (BS), --ul-offset %d (UE); alle 10 s eine Zeile \"[BS|UE] C1 ...\"\n"
           "  (--zeile S: alle S Sekunden, 1 ... 600; die Zahlen der Zeile sind Zuwachs seit der vorigen)\n"
           "Exit: 0 Ende, 1 PL-Gerät/Start, 2 Aufruf, 3 Taktwächter (STAT_LCLK_HZ außerhalb %u +- %u)\n",
           PL_C3_SRTON, PL_NG_TON_C16, PL_NG_TON_XN, PL_NG_TON_XM, NG_C3_KG_GLATT, NG_C3_SCHLEIFE, NG_C3_ERSTFEHLER,
           PL_SYNC_HALT, PL_SYNC_FENSTER, PL_SYNC_THR_SYNCHRON, PL_SYNC_THR_FREI, PL_SYNC_THR_SYNCHRON,
           PL_ZELLE_VORGABE, PL_B_KODE_VORGABE, NG_C3_GEMISCHT, NG_C3_ABFRAGE_FREI, NG_C3_UL_LEER, PL_C3_NEUSUCHE_SF,
           PL_C3_SRTON, (unsigned)pl_ng_cfg_c1(), PL_C1_SCHED_SYM, PL_C1_EK,
           PL_NG_STUFEN - 1u, HNAP_NG_MAC ? "mit MAC" : "ohne MAC",
           PL_PTT_LEAD, PL_PTT_TAIL, PL_OFFSET_GERAET, PL_OFFSET_GERAET, PL_LCLK_HZ_SOLL, PL_LCLK_HZ_TOL);
}

/* C4q: Spitzenbegrenzung im Sender (ng/rtl/ng_spitze.v hinter dem Ratenwandler, Fenster SPITZE; Modell und Zahlen:
 * ng/sim/spitze_fest.py, ng/sim/ergebnis/spitze.txt). Jede Spitze des Betrags über der Schwelle zieht das PL mit einem
 * bandbegrenzten Impuls auf die Schwelle herunter; der Fehler bleibt im Kanal. Die Schwelle steht als Tafel im PL: Wort i
 * gilt für Betragsquadrate i * 2^22 ... (i + 1) * 2^22 - 1 und trägt 1 - Schwelle/Betrag mit 16 Bruchbits (0 = unter der
 * Schwelle), gerechnet wie spitze_fest.tafel(). db10 = Schwelle in 0,1 dB über dem Effektivwert des voll belegten
 * Sendesignals am Ausgang des Ratenwandlers (PL_SPITZE_BEZUG, ohne Sendedämpfung NG_PEGEL); die Schwelle ist ein fester
 * Betrag - senkt das UE seinen Pegel digital, greift sie entsprechend seltener. 0 = aus (das PL reicht durch).
 * Rückgabe 1 = ein, 0 = aus, -1 = der Bitstrom hat die Begrenzung nicht (FEATURES[11] = 0; dann kein Schreibzugriff).
 * Mit "ein" kommt das Sendesignal 41 Abtastwerte bei 2,048 MS/s = 20 us später (5,1 Abtastwerte bei 256 kS/s); die
 * Regelung des Zeitvorhalts gleicht das aus, PTT tail (Vorgabe 34 Abtastwerte) deckt es. */
#define PL_SPITZE_BEZUG 8196.0
#define PL_SPITZE_STEUER (HNAP_WIN_SPITZE_OFFSET + 0x800u)
static int spitze_laden(pl_dev *dev, long db10)
{
    if (!(pl_rd(dev, HNAP_REG_FEATURES) & HNAP_FEATURES_SPITZE_MASK))
        return -1;
    pl_wr(dev, PL_SPITZE_STEUER, 0);                            /* aus, solange die Tafel geladen wird */
    if (db10 <= 0)
        return 0;
    const double a = PL_SPITZE_BEZUG * pow(10.0, (double)db10 / 200.0);
    for (unsigned i = 0; i < 512u; i++) {
        const double b = sqrt(((double)i + 0.5) * 4194304.0);
        double t = (b > a) ? floor((1.0 - a / b) * 65536.0 + 0.5) : 0.0;
        if (t > 65535.0) t = 65535.0;
        pl_wr(dev, HNAP_WIN_SPITZE_OFFSET + 4u * i, (uint32_t)t);
    }
    pl_wr(dev, PL_SPITZE_STEUER, 1);
    return 1;
}

/* C4r: Vorverzerrung im Sender (ng/rtl/ng_vorverz.v hinter ng_spitze, Fenster VORVERZ; Naht ng/fpga/c4r_naht.md §2, §5;
 * Modell ng/sim/vorverz_fest.py). Das PL multipliziert jeden Wert mit dem Tabellenwort gr + j·gi seines Betragsquadrats
 * (Wort k gilt für k * 2^21 ... (k + 1) * 2^21 - 1, darüber Wort 511; 16384 = 1,0) und gleicht so die Krümmung der
 * Endstufe aus. Die Tabelle rechnet die Weboberfläche aus der Kennlinie für einen Sendepegel (ng/web/vorverz_tab.py) und
 * legt sie als Text ab: Kopfzeile "# vorverz 1 tx_db=... ziel_db=... datum=..." (weitere Felder zählen nicht), dann genau
 * 512 Zeilen "gr gi" (dezimal, je -32768 ... 32767), Zeile k = Wort k. Sie gilt nur für ihren Sendepegel: weicht tx_db um
 * mehr als 0,05 dB von -t ab oder fehlt -t, bleibt die Vorverzerrung aus; ebenso ohne FEATURES[12] und bei fehlerhafter
 * Datei. text bekommt "ein: ..." bzw. "aus: <Grund>" für die Startzeile (die Weboberfläche liest sie mit). Rückgabe 1 = ein,
 * 0 = aus. Hat der Bitstrom die Vorverzerrung, steht sie zuerst auf aus (auch nach einem früheren Lauf mit Tabelle); ohne
 * Datei (datei NULL) bleibt es dabei, text leer. Steuerwort: [0] en, [1] sat (der Ausgang lief an den Anschlag, merkt
 * sich); jedes Schreiben löscht sat. Mit "ein" kommt das Sendesignal einige Takte (LAT, höchstens 10) später. */
#define PL_VORVERZ_STEUER (HNAP_WIN_VORVERZ_OFFSET + 0x800u)
#define PL_VORVERZ_WORTE  512u
static double vorverz_zahl(const char *s)                       /* Zahl des Kopfs, NAN wenn keine */
{
    char *e;
    errno = 0;
    const double x = strtod(s, &e);
    return (e == s || *e || errno || !isfinite(x)) ? NAN : x;
}

static int vorverz_laden(pl_dev *dev, const char *datei, int txgain, char *text, size_t len)
{
    const int da = (pl_rd(dev, HNAP_REG_FEATURES) & HNAP_FEATURES_VORVERZ_MASK) != 0;
    if (da) pl_wr(dev, PL_VORVERZ_STEUER, 0);                   /* aus, solange die Tabelle geladen wird */
    text[0] = 0;
    if (!datei)
        return 0;
    FILE *f = fopen(datei, "r");
    if (!f) {
        snprintf(text, len, "aus: Datei %s nicht zu öffnen (%s)", datei, strerror(errno));
        return 0;
    }
    uint32_t tab[PL_VORVERZ_WORTE];
    char z[256], datum[40] = "";
    double tx_db = NAN, ziel_db = NAN;
    unsigned zeile = 0, n = 0;
    int aus = 0;
    while (!aus && fgets(z, sizeof z, f)) {
        zeile++;
        if (!strchr(z, '\n') && !feof(f)) {
            snprintf(text, len, "aus: %s Zeile %u zu lang", datei, zeile);
            aus = 1;
        } else if (zeile == 1) {                                /* Kopf */
            char *sp = NULL, *w;
            const char *w1 = strtok_r(z, " \t\r\n", &sp);
            const char *w2 = w1 ? strtok_r(NULL, " \t\r\n", &sp) : NULL;
            const char *w3 = w2 ? strtok_r(NULL, " \t\r\n", &sp) : NULL;
            if (w1 && w2 && w3 && !strcmp(w1, "#") && !strcmp(w2, "vorverz") && !strcmp(w3, "1")) {
                while ((w = strtok_r(NULL, " \t\r\n", &sp)) != NULL) {
                    if (!strncmp(w, "tx_db=", 6)) tx_db = vorverz_zahl(w + 6);
                    else if (!strncmp(w, "ziel_db=", 8)) ziel_db = vorverz_zahl(w + 8);
                    else if (!strncmp(w, "datum=", 6)) snprintf(datum, sizeof datum, "%s", w + 6);
                }
            }
            if (isnan(tx_db) || isnan(ziel_db) || !datum[0]) {
                snprintf(text, len, "aus: Kopf von %s ungültig (erwartet # vorverz 1 tx_db=... ziel_db=... datum=...)", datei);
                aus = 1;
            }
        } else if (strspn(z, " \t\r\n") < strlen(z)) {          /* Wertezeile "gr gi"; Leerzeilen zählen nicht */
            char *e1, *e2;
            errno = 0;
            const long gr = strtol(z, &e1, 10);
            const long gi = strtol(e1, &e2, 10);
            if (e1 == z || e2 == e1 || errno || strspn(e2, " \t\r\n") < strlen(e2) || gr < -32768 || gr > 32767 ||
                gi < -32768 || gi > 32767) {
                snprintf(text, len, "aus: %s Zeile %u: zwei ganze Zahlen gr gi erwartet, je -32768 ... 32767", datei, zeile);
                aus = 1;
            } else if (n >= PL_VORVERZ_WORTE) {
                snprintf(text, len, "aus: %s hat mehr als %u Wertezeilen", datei, PL_VORVERZ_WORTE);
                aus = 1;
            } else {
                tab[n++] = ((uint32_t)gr << 16) | ((uint32_t)gi & 0xFFFFu);
            }
        }
    }
    if (!aus && ferror(f)) {
        snprintf(text, len, "aus: Lesefehler in %s", datei);
        aus = 1;
    }
    fclose(f);
    if (aus)
        return 0;
    if (zeile == 0) {
        snprintf(text, len, "aus: %s ist leer", datei);
        return 0;
    }
    if (n != PL_VORVERZ_WORTE) {
        snprintf(text, len, "aus: %s hat %u Wertezeilen statt %u", datei, n, PL_VORVERZ_WORTE);
        return 0;
    }
    if (!da) {
        snprintf(text, len, "aus: der Bitstrom hat keine Vorverzerrung (FEATURES[12] = 0)");
        return 0;
    }
    if (txgain == -100) {
        snprintf(text, len, "aus: kein Sendepegel eingestellt (-t fehlt), die Tabelle gilt für tx_db %.1f", tx_db);
        return 0;
    }
    if (fabs(tx_db - (double)txgain) > 0.05) {
        snprintf(text, len, "aus: die Tabelle gilt für tx_db %.1f, eingestellt ist -t %d (Abweichung über 0,05 dB)", tx_db,
                 txgain);
        return 0;
    }
    for (unsigned k = 0; k < PL_VORVERZ_WORTE; k++)
        pl_wr(dev, HNAP_WIN_VORVERZ_OFFSET + 4u * k, tab[k]);
    pl_wr(dev, PL_VORVERZ_STEUER, 1);                           /* ein; löscht sat */
    snprintf(text, len, "ein: tx_db %.1f, Ziel %.2f dB, Tabelle vom %s", tx_db, ziel_db, datum);
    return 1;
}

/* ganze Zahl (dezimal oder 0x...) in [lo, hi], sonst -1 und Meldung */
static int zahl_arg(const char *opt, const char *s, long lo, long hi, long *v)
{
    char *e;
    errno = 0;
    long x = strtol(s, &e, 0);
    if (!*s || *e || errno || x < lo || x > hi) {
        fprintf(stderr, "%s %s: Zahl %ld ... %ld erwartet\n", opt, s, lo, hi);
        return -1;
    }
    *v = x;
    return 0;
}

static void radio_stats(pl_radio_worker *w)
{
    static const char *const NAME[PL_RW_KINDS] = { "rxgain", "txgain", "lo" };
    for (int k = 0; k < PL_RW_KINDS; k++) {
        pl_radio_job_stat s;
        pl_radio_worker_get(w, k, &s);
        printf("[RADIO] Funkfaden %-6s: %u Aufträge angenommen, %u ausgeführt, %u mit Fehler, letzte %.3f ms, "
               "größte %.3f ms\n", NAME[k], s.req_seq, s.n, s.err, s.last_ns / 1e6, s.max_ns / 1e6);
    }
}

int main(int argc, char **argv)
{
    const char *role = NULL, *devname = NULL, *stufen_arg = NULL;
    int rxgain = -100, txgain = -100, agc = 0, lo_corr = 0, use_tap = 1, al_gesetzt = 0;
    long rx_agc = -1, rx_gmin = PL_BSAGC_GMIN, rx_gmax = PL_BSAGC_GMAX;   /* C4i: -1 = Vorgabe (BS mit --fein: an) */
    int stufe_gesetzt = 0, stufe_dl = -1, stufe_ul = -1, ra_sofort = 0;   /* MAC (C1.15) */
    long schritt_s = 0, wechsel_s = 0, zeile_s = (long)(NG_ZEILE_US / 1000000ull);   /* --zeile: Abstand der C1-Zeile in s */
    double ra_rest = 0.0;                                       /* 0 = Vorgabe 100 Hz (phy_ng_ue.c) */
    /* BS mit MAC: äußere Schleife und Glättung der gemeldeten DL-Kanalgüte (ngm_phy.h); C3-Nachtrag: Vorgaben des Stands C3
     * (Kopf), jede Option überschreibt, 0 = wie bisher */
    int schleife_n = NG_C3_SCHLEIFE, erstfehler = NG_C3_ERSTFEHLER;
    int kg_glatt = NG_C3_KG_GLATT;
    int c3_vorgabe_ueber = 0;                                   /* C3-Nachtrag: Bit je überschriebener Vorgabe (Startzeile) */
    double rand_dl = 3.0;                                       /* zusätzlicher Abstand der DL-Stufenwahl (dB), BS mit MAC */
    /* C2 (Kopf): Töne im Musterbetrieb, Schalter der MAC */
    int ton_spur = 0, kein_harq = 0, keine_toene = 0, quittung = -1, kein_sr = 0, srton_gesetzt = 0, sr_gesetzt = 0;
    long zwang_n = -1, zwang_s = 10;
    uint32_t ng_ton = 0;                                        /* 0 = Vorgabe 128/36/60 */
    /* C3 (Kopf): Stufe 1, Systemblock, NG_SYNC, Neusuche, Schalter der MAC aus der Luftprobe 3 */
    int zelle_gesetzt = 0, b_kode_gesetzt = 0;           /* C3.20: ohne ra_alt */
    long zelle = PL_ZELLE_VORGABE, b_kode = PL_B_KODE_VORGABE, gemischt = NG_C3_GEMISCHT, abfrage_frei = NG_C3_ABFRAGE_FREI,
         ul_leer = NG_C3_UL_LEER;                               /* C3-Nachtrag: Vorgaben des Stands C3 (Kopf) */
    uint32_t sync_thr_fest = 0;                                 /* C3-Nachtrag: --sync-thr (0 = Vorgabe S3, Kopf) */
    long sync_halt = PL_SYNC_HALT, sync_fenster = PL_SYNC_FENSTER, ra_vorw = 1, neusuche = PL_C3_NEUSUCHE_SF;
    int c3_mac_gesetzt = 0, ra_vorw_gesetzt = 0, neusuche_gesetzt = 0;
    /* C4 (Kopf "Meilenstein C4"): -1 bzw. 0 = nicht gesetzt (Stand C3) */
    int fein = 0, c4_gesetzt = 0;
    long ul_snr_soll = 0, mitteln = -1, tau_sprung = 0, ktx_bs = 0, pu_mitte = 0;
    long sond = 0, gruppe = 0;                                  /* C4b (Kopf): --sond P, --gruppe 0|1 */
    long ta_dl = 0;                                             /* C4c (Kopf): --ta-dl 0|1|-1 */
    long ra_leise = 0;                                          /* C4m (Kopf): --ra-leise 0|1 */
    long takt_an = 1;                                           /* C4o (Kopf bei NG_TAKT_FENSTER): --takt 0|1 */
    long rx_breit = 1;                                          /* C4p (pl_bsagc.h "Fremdsignale"): --rx-breit 0|1 */
    long spitze_db10 = 0;                                       /* C4q (Kopf bei spitze_laden): --spitze DB, in 0,1 dB */
    const char *vorverz_datei = NULL;                           /* C4r (Kopf bei vorverz_laden): --vorverz DATEI */
    long sync_eng = 0;                                          /* C4d (Kopf): --sync-eng 0|1 */
    int ta_dl_gesetzt = 0, sync_eng_gesetzt = 0, sync_fenster_gesetzt = 0;   /* C4e (Kopf): Vorgabe mit --fein am UE */
    /* C4h: UL 432,1 MHz (Ablage -7,6 MHz) statt 434,9 MHz wie hnap_pl – der Duplexfilter der BS lässt im Empfangszweig
     * 428,1 … 433,8 MHz durch (Kevin, 2026-12-01). Die LOs setzt hnap_up.sh: dort --ul-lo gleich angeben (c4b_hoch.sh). */
    long long dl_lo = 439700000LL, ul_lo = 432100000LL;
    pl_cfg cfg;
    pl_c1_muster mu;
    pl_cfg_default(&cfg);
    cfg.sched_sym = PL_C1_SCHED_SYM;
    cfg.ng_cfg = pl_ng_cfg_c1();
    pl_c1_muster_vorgabe(&mu);
    int c;
    long v;
    while ((c = getopt_long(argc, argv, "r:d:g:t:u:m:l:h", OPTS, NULL)) != -1) {
        switch (c) {
        case 'r': role = optarg; break;
        case 'd': devname = optarg; break;
        case 'g': rxgain = atoi(optarg); break;
        case 't': txgain = atoi(optarg); break;
        case 'u':
        case 'm':
            printf("[NG] -%c wirkt in hnap_ng nicht: die Stufe steht in jedem Steuerwort (Muster: --stufe)\n", c);
            break;
        case 'l':
#if HNAP_NG_MAC
            global_log_level = atoi(optarg);                /* nur die mitgebundene HNAP-Protokollausgabe (tap_dev.c) */
#endif
            break;
        case 1: cfg.sched_sym = (unsigned)atoi(optarg); break;
        case 2: cfg.latch_lead = (unsigned)atoi(optarg); break;
        case 3: cfg.rx_offset_smp = atoi(optarg); break;
        case 4: cfg.ul_offset_smp = atoi(optarg); break;
        case 5: agc = 1; break;
        case 6: lo_corr = 1; break;
        case 7: dl_lo = atoll(optarg); break;
        case 8: ul_lo = atoll(optarg); break;
        case 9: cfg.set_rf_enable = 0; break;
        case 10: use_tap = 0; break;
        case 12: cfg.ta_korr = atoi(optarg); break;
        case 20:
            if (!strcmp(optarg, "dl")) mu.art = PL_C1_DL;
            else if (!strcmp(optarg, "ul")) mu.art = PL_C1_UL;
            else if (!strcmp(optarg, "beide")) mu.art = PL_C1_BEIDE;
            else { fprintf(stderr, "--muster %s: dl, ul oder beide erwartet\n", optarg); return 2; }
            break;
        case 21:
            if (zahl_arg("--stufe", optarg, 0, (long)PL_NG_STUFEN - 1, &v)) return 2;
            mu.stufe = (unsigned)v;
            stufe_gesetzt = 1;
            break;
        case 22: if (zahl_arg("--al", optarg, 0, 3, &v)) return 2; mu.al = (int)v; al_gesetzt = 1; break;
        case 23: if (zahl_arg("--kand", optarg, 0, (long)PL_SW_KANDIDATEN - 1, &v)) return 2; mu.kand = (int)v; break;
        case 24: if (zahl_arg("--ek", optarg, 0x0001, 0xFFEF, &v)) return 2; mu.ek = (unsigned)v; break;
        case 25: if (zahl_arg("--ta", optarg, 0, 0x1FFF, &v)) return 2; mu.ta = (int)v; break;
        case 26: if (zahl_arg("--schritt", optarg, 1, 86400, &v)) return 2; schritt_s = v; break;
        case 27: stufen_arg = optarg; break;
        case 28: if (zahl_arg("--dl-maske", optarg, 1, 15, &v)) return 2; mu.dl_maske = (unsigned)v; break;
        case 29: if (zahl_arg("--ul-maske", optarg, 1, 15, &v)) return 2; mu.ul_maske = (unsigned)v; break;
        case 30: if (zahl_arg("--stufe-dl", optarg, 0, (long)PL_NG_STUFEN - 1, &v)) return 2; stufe_dl = (int)v; break;
        case 31: if (zahl_arg("--stufe-ul", optarg, 0, (long)PL_NG_STUFEN - 1, &v)) return 2; stufe_ul = (int)v; break;
        case 32: if (zahl_arg("--wechsel", optarg, 1, 86400, &v)) return 2; wechsel_s = v; break;
        case 33:
            if (zahl_arg("--ra-rest", optarg, 1, 10000, &v)) return 2;
            ra_rest = (double)v;
            break;
        case 34: ra_sofort = 1; break;
        case 35: if (zahl_arg("--zeile", optarg, 1, 600, &v)) return 2; zeile_s = v; break;
        case 36: {
            char *e = NULL;
            rand_dl = strtod(optarg, &e);
            if (e == optarg || *e != 0 || rand_dl < 0.0 || rand_dl > 25.0) {
                fprintf(stderr, "--rand-dl %s: 0 ... 25 dB\n", optarg);
                return 2;
            }
            break;
        }
        case 37:
            if (!strcmp(optarg, "E") || !strcmp(optarg, "e")) mu.ton = PL_C2_TON_E;
            else if (!strcmp(optarg, "B") || !strcmp(optarg, "b")) mu.ton = PL_C2_TON_B;
            else if (!strcmp(optarg, "F") || !strcmp(optarg, "f")) mu.ton = PL_C2_TON_F;
            else { fprintf(stderr, "--ton %s: E, B oder F erwartet\n", optarg); return 2; }
            break;
        case 38: if (zahl_arg("--srton", optarg, 8, 43, &v)) return 2; mu.srton = (unsigned)v; srton_gesetzt = 1; break;
        case 39: if (zahl_arg("--sr", optarg, 1, 100000, &v)) return 2; mu.sr_n = (unsigned)v; sr_gesetzt = 1; break;
        case 40: ton_spur = 1; break;
        case 41: kein_harq = 1; break;
        case 42: keine_toene = 1; break;
        case 43:
            if (!strcmp(optarg, "E") || !strcmp(optarg, "e")) quittung = (int)PL_QART_E;
            else if (!strcmp(optarg, "B") || !strcmp(optarg, "b")) quittung = (int)PL_QART_B;
            else if (!strcmp(optarg, "F") || !strcmp(optarg, "f")) quittung = (int)PL_QART_F;
            else if (!strcmp(optarg, "aus")) quittung = (int)PL_QART_AUS;
            else { fprintf(stderr, "--quittung %s: E, B, F oder aus erwartet\n", optarg); return 2; }
            break;
        case 44: kein_sr = 1; break;
        case 48: if (zahl_arg("--kg-glatt", optarg, 0, 5, &v)) return 2; kg_glatt = (int)v; c3_vorgabe_ueber |= 1; break;
        case 49: if (zahl_arg("--schleife", optarg, 0, 6, &v)) return 2; schleife_n = (int)v; c3_vorgabe_ueber |= 2; break;
        case 50:                                                /* C3-Nachtrag: 0 = Ziel 10 % wie C2 (Kopf) */
            if (zahl_arg("--erstfehler", optarg, 0, 40, &v)) return 2;
            if (v > 0 && v < 5) { fprintf(stderr, "--erstfehler %s: 0 (Ziel 10 %%) oder 5 ... 40 erwartet\n", optarg); return 2; }
            erstfehler = (int)v;
            c3_vorgabe_ueber |= 4;
            break;
        /* C3 (Kopf) */
        case 62: if (zahl_arg("--zelle", optarg, 1, 255, &v)) return 2; zelle = v; zelle_gesetzt = 1; break;
        case 63: if (zahl_arg("--b-kode", optarg, 0, 3, &v)) return 2; b_kode = v; b_kode_gesetzt = 1; break;
        case 64:
            if (zahl_arg("--gemischt", optarg, 0, 15, &v)) return 2;
            gemischt = v; c3_mac_gesetzt = 1; c3_vorgabe_ueber |= 8;
            break;
        case 65:
            if (zahl_arg("--abfrage-frei", optarg, 0, 64, &v)) return 2;
            abfrage_frei = v; c3_mac_gesetzt = 1; c3_vorgabe_ueber |= 16;
            break;
        case 66:
            if (zahl_arg("--ul-leer", optarg, 0, 255, &v)) return 2;
            ul_leer = v; c3_mac_gesetzt = 1; c3_vorgabe_ueber |= 32;
            break;
        case 67: if (zahl_arg("--sync-halt", optarg, 0, 31, &v)) return 2; sync_halt = v; break;
        case 68: if (zahl_arg("--sync-fenster", optarg, 0, 63, &v)) return 2; sync_fenster = v; sync_fenster_gesetzt = 1; break;
        case 69: if (zahl_arg("--ra-vorw", optarg, 0, 1, &v)) return 2; ra_vorw = v; ra_vorw_gesetzt = 1; break;
        case 70: if (zahl_arg("--neusuche", optarg, 0, 100000, &v)) return 2; neusuche = v; neusuche_gesetzt = 1; break;
        case 71: if (zahl_arg("--anfrage", optarg, 0, 255, &v)) return 2; mu.anfrage_n = (unsigned)v; break;
        case 72: {                                              /* C3-Nachtrag: SYNC_THR fest (Kopf) */
            char *e = NULL;
            errno = 0;
            const unsigned long x = strtoul(optarg, &e, 0);
            if (!*optarg || *optarg == '-' || !e || *e || errno || x > 0xFFFFFFFFul || (x & 0xFFFFul) == 0ul ||
                (x >> 16) == 0ul) {
                fprintf(stderr, "--sync-thr %s: 32-bit-Wert 0xHHHHLLLL mit beiden Hälften ungleich 0 erwartet ([31:16] "
                                "Synchronisation, [15:0] Erkennung, je 64 · Schwelle²; z. B. 0x28F64000 = 16,0/12,8)\n", optarg);
                return 2;
            }
            sync_thr_fest = (uint32_t)x;
            break;
        }
        /* C4 (Kopf "Meilenstein C4") */
        case 80: fein = 1; c4_gesetzt = 1; break;
        case 81: if (zahl_arg("--ul-snr-soll", optarg, 0, 255, &v)) return 2; ul_snr_soll = v; c4_gesetzt = 1; break;
        case 82: if (zahl_arg("--mitteln", optarg, 0, 1, &v)) return 2; mitteln = v; c4_gesetzt = 1; break;
        case 83: if (zahl_arg("--tau-sprung", optarg, 0, 15, &v)) return 2; tau_sprung = v; c4_gesetzt = 1; break;
        case 84: if (zahl_arg("--ktx-bs", optarg, 0, 1, &v)) return 2; ktx_bs = v; c4_gesetzt = 1; break;
        case 85: if (zahl_arg("--pu-mitte", optarg, 0, 1, &v)) return 2; pu_mitte = v; c4_gesetzt = 1; break;
        case 86: if (zahl_arg("--ta8", optarg, 0, 0xFFFF, &v)) return 2; mu.ta8 = (unsigned)v; mu.ta8_ein = 1; c4_gesetzt = 1; break;
        case 87: if (zahl_arg("--pegel", optarg, 0, 127, &v)) return 2; mu.pegel = (unsigned)v; c4_gesetzt = 1; break;
        case 88:                                                /* C4b: 0 oder Zweierpotenz 1 … 64 (c4_naht.md §2.4) */
            if (zahl_arg("--sond", optarg, 0, 64, &v)) return 2;
            if (v & (v - 1)) { fprintf(stderr, "--sond %ld: 0 oder 1, 2, 4, 8, 16, 32, 64 erwartet\n", v); return 2; }
            sond = v;
            c4_gesetzt = 1;
            break;
        case 89: if (zahl_arg("--gruppe", optarg, 0, 1, &v)) return 2; gruppe = v; c4_gesetzt = 1; break;
        case 90: if (zahl_arg("--ta-dl", optarg, -1, 1, &v)) return 2; ta_dl = v; ta_dl_gesetzt = 1; c4_gesetzt = 1; break;   /* C4c */
        case 91: if (zahl_arg("--sync-eng", optarg, 0, 1, &v)) return 2; sync_eng = v; sync_eng_gesetzt = 1; break;   /* C4d */
        case 95: if (zahl_arg("--ra-leise", optarg, 0, 1, &v)) return 2; ra_leise = v; c4_gesetzt = 1; break;        /* C4m */
        case 96: if (zahl_arg("--takt", optarg, 0, 1, &v)) return 2; takt_an = v; break;                            /* C4o */
        case 97: if (zahl_arg("--rx-breit", optarg, 0, 1, &v)) return 2; rx_breit = v; break;                       /* C4p */
        case 98: {                                                                                                  /* C4q */
            char *e;
            errno = 0;
            const double x = strtod(optarg, &e);
            if (!*optarg || *e || errno || !(x == 0.0 || (x >= 4.0 && x <= 12.0))) {
                fprintf(stderr, "--spitze %s: 0 (aus) oder 4.0 ... 12.0 dB erwartet\n", optarg);
                return 2;
            }
            spitze_db10 = lround(x * 10.0);
            break;
        }
        case 99: vorverz_datei = optarg; break;                                                                     /* C4r */
        case 92: if (zahl_arg("--rx-agc", optarg, 0, 1, &v)) return 2; rx_agc = v; break;                        /* C4i */
        case 93: if (zahl_arg("--rx-gain-min", optarg, -1, 73, &v)) return 2; rx_gmin = v; break;
        case 94: if (zahl_arg("--rx-gain-max", optarg, -1, 73, &v)) return 2; rx_gmax = v; break;
        case 45: if (zahl_arg("--zwang", optarg, 0, 14, &v)) return 2; zwang_n = v; break;
        case 46: if (zahl_arg("--zwang-nach", optarg, 2, 3600, &v)) return 2; zwang_s = v; break;
        case 47: {
            unsigned a = 0, b2 = 0, c3 = 0;
            char rest = 0;
            if (sscanf(optarg, "%u,%u,%u%c", &a, &b2, &c3, &rest) != 3 || a < 64u || a > 255u || b2 > 255u || c3 > 255u) {
                fprintf(stderr, "--ng-ton %s: C16,XN,XM erwartet (C16 64 ... 255 in 1/16, XN und XM 0 ... 255 in 0,5 dB, 255 = "
                                "Kriterium aus)\n", optarg);
                return 2;
            }
            ng_ton = HNAP_FLD_PREP(HNAP_NG_TON_C16, a) | HNAP_FLD_PREP(HNAP_NG_TON_XN, b2) | HNAP_FLD_PREP(HNAP_NG_TON_XM, c3);
            break;
        }
        default: usage(); return c == 'h' ? 0 : 2;
        }
    }
    if (!role || (strcmp(role, "bs") && strcmp(role, "ue"))) { usage(); return 2; }
    const int is_bs = !strcmp(role, "bs");
    /* C4i (pl_bsagc.h): die BS regelt ihre Empfangsverstärkung – Vorgabe mit --fein und MAC; -g ist dann der Startwert */
    /* C4l: dasselbe am UE mit der Regel des Rahmenreglers (pl_agc, bisher nur mit --agc): Vorgabe an mit --fein und MAC,
     * --rx-agc 0 = fest; --agc allein schaltet wie bisher ein. Luftprobe 18: mit festen 40 dB verschenkt das UE bei
     * schwachem DL 3 – 4 dB, mit festen 73 dB übersteuert der Wandler bei gutem DL. Die Vorgabe gilt nur mit Funkteil
     * (agc_vorgabe, unten), die Prüfstände laufen wie bisher ohne. */
    const int rx_agc_gesetzt = rx_agc >= 0;
    int agc_vorgabe = 0;
    if (rx_agc < 0) rx_agc = (fein && mu.art == PL_C1_AUS) ? 1 : 0;
    if (!is_bs) {
        if (rx_agc_gesetzt) agc = (int)rx_agc;
        else if (rx_agc && !agc) { agc = 1; agc_vorgabe = 1; }
        rx_agc = 0;                                             /* ab hier meint rx_agc nur noch die Regel der BS */
    }
    if (rx_agc && rx_gmax < rx_gmin) { fprintf(stderr, "--rx-gain-max %ld unter --rx-gain-min %ld\n", rx_gmax, rx_gmin); return 2; }
    if (rx_agc && rxgain == -100) rxgain = (int)rx_gmax;
    if (rx_agc) rxgain = rxgain < rx_gmin ? (int)rx_gmin : rxgain > rx_gmax ? (int)rx_gmax : rxgain;
    if (!is_bs && fein && mu.art == PL_C1_AUS) {                /* C4e (Kopf): Vorgabe am UE mit --fein */
        if (!ta_dl_gesetzt) ta_dl = 1;
        if (!sync_eng_gesetzt && !sync_fenster_gesetzt) sync_eng = 1;
    }
    if (ra_leise && (is_bs || !fein)) {                         /* C4m (Kopf): nur UE, nur mit --fein */
        fprintf(stderr, "--ra-leise %ld: nur am UE (-r ue) und nur mit --fein\n", ra_leise);
        return 2;
    }
    if (ta_dl && (is_bs || !fein)) {                            /* C4c (Kopf): nur UE, nur mit --fein */
        fprintf(stderr, "--ta-dl %ld: nur am UE (-r ue) und nur mit --fein\n", ta_dl);
        return 2;
    }
    if (sync_eng && is_bs) {                                    /* C4d (Kopf): nur UE */
        fprintf(stderr, "--sync-eng: nur am UE (-r ue)\n");
        return 2;
    }
    if (sync_eng) sync_fenster = 1;                             /* C4d: enges Fenster, die Andockschicht öffnet es bei Bedarf */
    const int muster = mu.art != PL_C1_AUS;
    if (!muster && !HNAP_NG_MAC) {
        fprintf(stderr, "hnap_ng ist ohne MAC-Kern übersetzt (NG_MAC=0): nur Musterbetrieb mit --muster dl|ul|beide\n");
        return 2;
    }
    if (!is_bs && !al_gesetzt && mu.kand < 0) mu.al = -1;   /* UE ohne --al/--kand: folgt dem Kandidaten im Wort */
    if (!is_bs && (schritt_s || stufen_arg)) { fprintf(stderr, "--schritt/--stufen gibt es nur für -r bs\n"); return 2; }
    if (is_bs && mu.ta) printf("[NG] --ta wirkt nur am UE\n");
    /* MAC (C1.15): feste Stufe je Richtung, Wechsel (Messpunkt h), Sperre der Anmeldung */
    if (muster && (stufe_dl >= 0 || stufe_ul >= 0 || wechsel_s || ra_sofort || ra_rest > 0.0)) {
        fprintf(stderr, "--stufe-dl/--stufe-ul/--wechsel/--ra-rest/--ra-sofort gibt es nur ohne --muster (neue MAC)\n");
        return 2;
    }
    if (!muster && wechsel_s && (stufe_gesetzt || stufe_dl >= 0 || stufe_ul >= 0)) {
        fprintf(stderr, "--wechsel schließt --stufe, --stufe-dl und --stufe-ul aus\n");
        return 2;
    }
    if (!muster && stufen_arg && !wechsel_s) {
        fprintf(stderr, "--stufen braucht --wechsel (neue MAC) bzw. --schritt (Musterbetrieb)\n");
        return 2;
    }
    if (!muster && !is_bs && (stufe_gesetzt || stufe_dl >= 0 || stufe_ul >= 0 || wechsel_s))
        printf("[NG] --stufe/--stufe-dl/--stufe-ul/--wechsel wirken nur an der BS (die Stufe steht im Steuerwort)\n");
    if (!muster && is_bs && (ra_sofort || ra_rest > 0.0)) printf("[NG] --ra-rest/--ra-sofort wirken nur am UE\n");
    /* C2: Schalter prüfen (Kopf) */
    if (!muster && (mu.ton || srton_gesetzt || sr_gesetzt)) {
        fprintf(stderr, "--ton/--srton/--sr gibt es nur mit --muster (mit der neuen MAC vergibt die BS Quittungsart und SR-Ton)\n");
        return 2;
    }
    if (muster && (kein_harq || keine_toene || quittung >= 0 || kein_sr || zwang_n >= 0)) {
        fprintf(stderr, "--kein-harq/--keine-toene/--quittung/--kein-sr/--zwang gibt es nur ohne --muster (neue MAC)\n");
        return 2;
    }
    if (muster && !mu.ton && (srton_gesetzt || sr_gesetzt)) { fprintf(stderr, "--srton/--sr brauchen --ton E|B|F\n"); return 2; }
    if (muster && mu.ton && !srton_gesetzt) mu.srton = PL_C3_SRTON;   /* C3: Ton 8 statt 22 (Luftprobe 3 Befund 1, phy_pl.h) */
    /* C3: Schalter prüfen (Kopf) */
    if (muster && c3_mac_gesetzt) {
        fprintf(stderr, "--gemischt/--abfrage-frei/--ul-leer gibt es nur ohne --muster (neue MAC der BS)\n");
        return 2;
    }
    if (!is_bs && (c3_mac_gesetzt || b_kode_gesetzt || ra_vorw_gesetzt))
        printf("[NG] --gemischt/--abfrage-frei/--ul-leer/--b-kode/--ra-vorw wirken nur an der BS\n");
    if (!is_bs && !muster && zelle_gesetzt) printf("[NG] --zelle wirkt am UE nur im Musterbetrieb (erwartete Zelle)\n");
    if (is_bs && neusuche_gesetzt) printf("[NG] --neusuche wirkt nur am UE\n");
    if (!muster && mu.anfrage_n) { fprintf(stderr, "--anfrage gibt es nur mit --muster (mit MAC meldet sich das UE an)\n"); return 2; }
    if (is_bs && mu.anfrage_n) { printf("[NG] --anfrage wirkt nur am UE\n"); mu.anfrage_n = 0; }
    if (muster && is_bs && sr_gesetzt) { printf("[NG] --sr wirkt nur am UE\n"); mu.sr_n = 0; }
    if (!muster && !is_bs && (quittung >= 0 || kein_sr || zwang_n >= 0 || ng_ton))
        printf("[NG] --quittung/--kein-sr/--zwang/--ng-ton wirken nur an der BS\n");
    if (!muster && zwang_n >= 0 && (stufe_gesetzt || stufe_dl >= 0 || stufe_ul >= 0 || wechsel_s)) {
        fprintf(stderr, "--zwang schließt --stufe, --stufe-dl, --stufe-ul und --wechsel aus\n");
        return 2;
    }
    /* C4: Schalter prüfen (Kopf "Meilenstein C4") */
    if (muster && (fein || ul_snr_soll)) { fprintf(stderr, "--fein/--ul-snr-soll gibt es nur ohne --muster (neue MAC)\n"); return 2; }
    if (muster && (sond || gruppe)) { fprintf(stderr, "--sond/--gruppe gibt es nur ohne --muster (neue MAC)\n"); return 2; }
    if (!is_bs && gruppe) {
        printf("[NG] --gruppe wirkt nur an der BS (das UE folgt dem Konfigurations-Element)\n");
        gruppe = 0;
    }
    if (is_bs && gruppe && !fein) printf("[NG] --gruppe 1 wirkt nur mit --fein (Format G trägt Schritte der Regeln RZ/RP)\n");
    if (!muster && (mu.ta8_ein || mu.pegel)) {
        fprintf(stderr, "--ta8/--pegel gibt es nur mit --muster (mit MAC stellt die MAC Zeitvorhalt und Pegel)\n");
        return 2;
    }
    if (mu.ta8_ein && mu.ta) { fprintf(stderr, "--ta8 schließt --ta aus\n"); return 2; }
    if (is_bs && (mu.ta8_ein || mu.pegel || mitteln >= 0 || tau_sprung)) {
        printf("[NG] --ta8/--pegel/--mitteln/--tau-sprung wirken nur am UE\n");
        mu.ta8_ein = mu.ta8 = mu.pegel = 0;
        mitteln = -1;
        tau_sprung = 0;
    }
    if (!is_bs && (ul_snr_soll || ktx_bs || pu_mitte)) {
        printf("[NG] --ul-snr-soll/--ktx-bs/--pu-mitte wirken nur an der BS\n");
        ul_snr_soll = ktx_bs = pu_mitte = 0;
    }
    unsigned wechsel[NG_WECHSEL_MAX], fest_dl = 0, fest_ul = 0;   /* fest_*: 0 = Planer, s + 1 = Stufe s (ngm_bs_cfg) */
    int n_wechsel = 0, i_wechsel = 0;
    if (!muster && is_bs && wechsel_s) {
        if (stufen_arg) {
            char tmp[128];
            snprintf(tmp, sizeof tmp, "%s", stufen_arg);
            for (char *t = strtok(tmp, ","); t && n_wechsel < NG_WECHSEL_MAX; t = strtok(NULL, ",")) {
                if (zahl_arg("--stufen", t, 0, (long)PL_NG_STUFEN - 1, &v)) return 2;
                wechsel[n_wechsel++] = (unsigned)v;
            }
        } else {
            static const unsigned M2_STUFEN[6] = { 2, 5, 7, 10, 12, 14 };   /* Läufe s2_a … s14_a, M2E:17-22 */
            for (int i = 0; i < 6; i++) wechsel[n_wechsel++] = M2_STUFEN[i];
        }
        if (n_wechsel < 2) {
            fprintf(stderr, "--wechsel braucht mindestens zwei Stufen (--stufen)\n");
            return 2;
        }
        fest_dl = fest_ul = wechsel[0] + 1u;
    } else if (!muster && is_bs) {
        if (stufe_gesetzt) fest_dl = fest_ul = mu.stufe + 1u;
        if (stufe_dl >= 0) fest_dl = (unsigned)stufe_dl + 1u;
        if (stufe_ul >= 0) fest_ul = (unsigned)stufe_ul + 1u;
    }
    /* Weiterschaltung (BS): Stufen × Bündelungen */
    pl_c1_muster schritt[NG_SCHRITT_MAX];
    int n_schritt = 0;
    if (schritt_s) {
        unsigned st_l[16];
        int n_st = 0;
        if (stufen_arg) {
            char tmp[128];
            snprintf(tmp, sizeof tmp, "%s", stufen_arg);
            for (char *t = strtok(tmp, ","); t && n_st < 16; t = strtok(NULL, ",")) {
                if (zahl_arg("--stufen", t, 0, (long)PL_NG_STUFEN - 1, &v)) return 2;
                st_l[n_st++] = (unsigned)v;
            }
        } else {
            st_l[n_st++] = mu.stufe;
        }
        const int al_fest = (mu.al == 0 || mu.kand >= 0);
        for (int i = 0; i < n_st; i++)
            for (int a = 1; a <= (al_fest ? 1 : 3) && n_schritt < NG_SCHRITT_MAX; a++) {
                schritt[n_schritt] = mu;
                schritt[n_schritt].stufe = st_l[i];
                if (!al_fest) schritt[n_schritt].al = a;
                n_schritt++;
            }
        if (!muster || n_schritt < 2) {
            fprintf(stderr, "--schritt braucht --muster und mindestens zwei Einstellungen (--stufen oder Bündelungen)\n");
            return 2;
        }
        mu = schritt[0];
    }
    printf("[NG] hnap_ng (C3, %s): %s, NG_CFG 0x%03x (ohne harq_en/ton_en, die folgen nach dem Lesen von VERSION), "
           "SCHED_SYM %u, PTT 0x%05x (lead %u, tail %u), RX_OFFSET_SMP %d (BS), "
           "UL_OFFSET_SMP %d (UE)\n", HNAP_NG_MAC ? "mit MAC" : "ohne MAC", is_bs ? "Basisstation" : "Endgerät",
           (unsigned)cfg.ng_cfg, cfg.sched_sym, (unsigned)cfg.ptt, (unsigned)HNAP_FLD_GET(cfg.ptt, HNAP_PTT_LEAD),
           (unsigned)HNAP_FLD_GET(cfg.ptt, HNAP_PTT_TAIL), cfg.rx_offset_smp, cfg.ul_offset_smp);
    if (muster)
        printf("[NG] Musterbetrieb %s: Stufe %u (%u Byte je Schlitz inkl. CRC16), AL %d (0 Tafel, -1 folgt dem Wort), Kandidat %d, "
               "EK 0x%04x, Schlitze DL 0x%x UL 0x%x\n", mu.art == PL_C1_DL ? "dl" : mu.art == PL_C1_UL ? "ul" : "beide",
               mu.stufe, pl_ng_tbs_bytes(mu.stufe), mu.al, mu.kand, mu.ek, mu.dl_maske, mu.ul_maske);
    if (muster && !is_bs) printf("[NG] UE: TIMING_ADVANCE %d Abtastwerte\n", mu.ta);
    if (n_schritt) printf("[NG] Weiterschaltung alle %ld s über %d Einstellungen\n", schritt_s, n_schritt);
    if (!muster && is_bs) {
        char sdl[24], sul[24];
        if (fest_dl) snprintf(sdl, sizeof sdl, "fest %u", fest_dl - 1u);
        else snprintf(sdl, sizeof sdl, "vom Planer");
        if (fest_ul) snprintf(sul, sizeof sul, "fest %u", fest_ul - 1u);
        else snprintf(sul, sizeof sul, "vom Planer");
        printf("[NG] neue MAC (BS): Stufe DL %s, UL %s; jede Sekunde eine Zeile \"[BS] NG ...\"\n", sdl, sul);
        if (n_wechsel) printf("[NG] Stufenwechsel alle %ld s über %d Stufen in beiden Richtungen (Messpunkt h)\n", wechsel_s,
                              n_wechsel);
    }
    if (!muster && !is_bs)
        printf("[NG] neue MAC (UE): Anmeldung erst bei Synchronisation und stehendem Empfangskontext (NG_KTX)%s; jede "
               "Sekunde eine Zeile \"[UE] NG ...\"\n", ra_sofort ? " - Sperre abgeschaltet (--ra-sofort)" :
               lo_corr ? " und Ablage unter dem Rest (--ra-rest, Vorgabe 100 Hz)" : ", ohne --lo-correct ohne Grenze der Ablage");

    pl_dev *dev = pl_open(devname);
    if (!dev) { fprintf(stderr, "PL-Gerät %s nicht zu öffnen: %s\n", devname ? devname : "(uio hnap)", strerror(errno)); return 1; }
    signal(SIGINT, on_sig);
    signal(SIGTERM, on_sig);

    /* C3 (Kopf): Stand des Bitstroms lesen - vor dem ersten Schreibzugriff und vor dem Anlegen der MAC. Nur mit VERSION >= 5.0
     * und FEATURES[10] weiter (pl_c3_bitstrom); sonst Abbruch ohne Schreibzugriff (Rückfall: Bitstrom und Programme C2). */
    uint32_t feat = 0, ver = 0;
    if (!pl_c3_bitstrom(dev, &feat, &ver)) {
        fprintf(stderr, "[NG] Bitstrom VERSION 0x%08x, FEATURES 0x%08x (Bit 10 c3 = %u): kein Stand C3 - dieses Programm braucht "
                        "VERSION >= 0x00050000 und FEATURES[10]. Abbruch ohne Schreibzugriff. Für den Bitstrom C2 Bitstrom und "
                        "Programme aus ng/stand/c2_bau bzw. ng/stand/c2_sw an BS und UE gemeinsam laden.\n", (unsigned)ver,
                (unsigned)feat, (unsigned)HNAP_FLD_GET(feat, HNAP_FEATURES_C3));
        pl_close(dev);
        return 1;
    }
    const int f5 = (feat & HNAP_FEATURES_NG_MASK) != 0;     /* Stufe 1 oder 2 des Abbaus (c3_naht.md §0 Nr. 5) */
    int harq = muster ? 0 : !kein_harq, ton = muster ? (mu.ton != 0) : !keine_toene;
    printf("[NG] Bitstrom VERSION 0x%08x, FEATURES 0x%08x: Stand C3%s - Steuerworte Kode T3 (Ring %u bit), Tafel %s, %s, "
           "Wiederholung (harq_en) %s, Töne (ton_en) %s, NG_TON 0x%06x\n", (unsigned)ver, (unsigned)feat,
           f5 ? " (FEATURES[5] gesetzt: Stufe 1 oder 2 des Abbaus; läuft nur mit Stufe 2)" : "",
           PL_RING_L_T3, "symtab_ng4", "Systemblock und Anfrage",
           harq ? "ein" : "aus", ton ? "ein" : "aus", (unsigned)(ng_ton ? ng_ton : HNAP_NG_TON_RESET));
    cfg.ng_cfg = pl_ng_cfg_c2(harq, ton);
    cfg.ng_ton = ng_ton;
    cfg.c3 = 1;                                                 /* pl_init_common: Start nach c3_naht.md §12 (phy_pl.h) */
    cfg.ng_sync = pl_ng_sync_wert((unsigned)sync_halt, (unsigned)sync_fenster, (int)ra_vorw);
    cfg.neusuche_sf = !is_bs ? (unsigned)neusuche : 0u;        /* C3.20: ohne ra_alt */
    pl_sync_thr_einstellen(&cfg, is_bs, sync_thr_fest);        /* C3-Nachtrag (Kopf, A1): nach c3 */
    /* C4 (Kopf "Meilenstein C4"): VERSION >= 6.0 und FEATURES[9] - sonst Betrieb wie C3, kein Zugriff auf die neuen Register */
    uint32_t feat4 = 0, ver4 = 0;
    cfg.c4 = pl_c4_bitstrom(dev, &feat4, &ver4);
    if (!cfg.c4) {
        printf("[NG] Bitstrom ohne Stand C4 (VERSION 0x%08x, FEATURES[9] = %u): Betrieb wie C3%s\n", (unsigned)ver4,
               (unsigned)HNAP_FLD_GET(feat4, HNAP_FEATURES_STELL),
               c4_gesetzt ? " - --fein/--ul-snr-soll/--mitteln/--tau-sprung/--ktx-bs/--pu-mitte/--ta8/--pegel wirken nicht" : "");
        fein = 0;
        ul_snr_soll = ktx_bs = pu_mitte = tau_sprung = 0;
        mitteln = -1;
        mu.ta8_ein = mu.ta8 = mu.pegel = 0;
        if (sond || gruppe) printf("[NG] --sond/--gruppe wirken nicht (Bitstrom ohne Stand C4)\n");
        sond = gruppe = 0;                                      /* C4b */
        if (ta_dl && ta_dl_gesetzt) printf("[NG] --ta-dl wirkt nicht (Bitstrom ohne Stand C4)\n");
        ta_dl = 0;                                              /* C4c */
        if (ra_leise) printf("[NG] --ra-leise wirkt nicht (Bitstrom ohne Stand C4)\n");
        ra_leise = 0;                                           /* C4m */
        if (sync_eng) {                                         /* C4e: ohne Stand C4 keine Wache, also das weite Fenster */
            if (sync_eng_gesetzt) printf("[NG] --sync-eng wirkt nicht (Bitstrom ohne Stand C4)\n");
            sync_eng = 0;
            sync_fenster = PL_SYNC_FENSTER;
            cfg.ng_sync = pl_ng_sync_wert((unsigned)sync_halt, (unsigned)sync_fenster, (int)ra_vorw);
        }
    } else {
        cfg.ng_ktx_cfg = pl_ng_ktx_cfg_wert(mitteln == 1, (int)ktx_bs, (int)pu_mitte, PL_C4_SH_MAX, (unsigned)tau_sprung);
        cfg.fein = (!is_bs && fein) ? 1 : 0;
        cfg.mitteln_opt = mitteln < 0 ? 0 : (int)mitteln + 1;
        printf("[NG] Stand C4 (VERSION 0x%08x): NG_KTX_CFG 0x%03x (mitteln %s, ktx_bs %ld, pu_mitte %ld, sh_max %u, tau_sprung %ld), "
               "fein %d, ul_snr_soll %ld dB%s%s\n", (unsigned)ver4, (unsigned)cfg.ng_ktx_cfg,
               mitteln < 0 ? (muster ? "aus" : "MAC") : mitteln ? "fest ein" : "fest aus", ktx_bs, pu_mitte, PL_C4_SH_MAX,
               tau_sprung, fein, ul_snr_soll, mu.ta8_ein ? "; Musterbetrieb: Zeitvorhalt über NG_TA (--ta8)" : "",
               mu.pegel ? "; Musterbetrieb: NG_PEGEL nach --pegel" : "");
        cfg.sond_periode = (unsigned)sond;                      /* C4b (Kopf): Tafel symtab_ng5, RX_SOND */
        cfg.gruppen = is_bs ? (int)gruppe : 0;
        cfg.ta_dl = is_bs ? 0 : (int)ta_dl;                     /* C4c (Kopf) */
        cfg.sync_eng = (int)sync_eng;                           /* C4d (Kopf) */
        if (sync_eng)
            printf("[NG] C4d: sync_eng - Annahmefenster der Synchronisation 1, öffnet sich auf %u nach zwei gleichen "
                   "verworfenen Lagen in Folge\n", (unsigned)PL_SYNC_FENSTER);
        if (ta_dl)
            printf("[NG] C4c: ta_dl %ld - NG_TA = ta8 - %ld * (DL-Zeitlage - DL-Zeitlage beim Anmeldeburst)\n", ta_dl, ta_dl);
        if (sond || gruppe)
            printf("[NG] C4b: Sondierperiode %ld Unterrahmen (0 = aus; Tafel %s, an BS und UE gleich einstellen), Format G %s%s\n",
                   sond, sond ? "symtab_ng5" : "symtab_ng4", gruppe ? "ein" : "aus",
                   (sond && !ton) ? " - ohne Töne (ton_en) sendet das PL keine Sondierung" : "");
    }
    const unsigned tontafel = pl_tontafel(&cfg);                /* C3-Nachtrag (Kopf, A2): 4 (C3.20: immer mit c3) */
    printf("[NG] SYNC_THR 0x%08x (%s)%s; Tontafel %u (%s)\n", (unsigned)cfg.sync_thr,
           pl_sync_thr_name(cfg.sync_thr, cfg.sync_thr_s3),
           sync_thr_fest ? ", fest nach --sync-thr" :
           cfg.sync_thr_s3 ? ", Umschaltung S3: nach der ersten Akquisition 0x28f64000, nach jedem Verlust wieder 0x5c297d71" :
           ", BS fest (C3-Naht A1)",
           tontafel == PL_TONTAFEL_4 ? 4u : 3u,
           tontafel == PL_TONTAFEL_4 ? "symtab_ng4, SR-Töne 8 … 29" : "symtab_ng3, SR-Töne der Tafel 3");
    /* Systemblock (BS; Musterbetrieb: die Andockschicht, MAC: ngm_bs_cfg): bs_tx = TX1-Dämpfung, ra_ziel = RX-Gain (Kopf) */
    const unsigned sb_bs_tx = (txgain > -100) ? (unsigned)(txgain >= 0 ? 0 : (-txgain > 63 ? 63 : -txgain)) : 0u;
    const unsigned sb_ra_ziel = (rxgain != -100) ? (unsigned)(rxgain < 0 ? 0 : (rxgain > 63 ? 63 : rxgain)) : 0u;
    mu.sb = 1;                                                  /* C3.20: ohne ra_alt */
    mu.zelle = (unsigned)zelle;
    mu.bs_tx = sb_bs_tx;
    mu.ra_ziel = sb_ra_ziel;
    mu.b_kode = (unsigned)b_kode;
    printf("[NG] NG_CFG 0x%03x, NG_SYNC 0x%08x (halt %ld Rahmen, fenster %ld Abtastwerte, ra_vorw %ld)%s\n", (unsigned)cfg.ng_cfg,
           (unsigned)cfg.ng_sync, sync_halt, sync_fenster, ra_vorw,
           (!is_bs && cfg.neusuche_sf) ? "; Neusuche erzwingen nach --neusuche Steuerbereichen ohne Signal" : "");
    if (is_bs)
        printf("[NG] Systemblock: Zelle %ld, bs_tx %u dB (aus -t), ra_ziel %u dB (aus -g), B = %d%s\n", zelle, sb_bs_tx, sb_ra_ziel,
               1 << (int)b_kode, muster ? ", ra_offen 0 (Musterbetrieb ohne Anmeldung)" : ", ra_offen von der MAC");
    if (muster && mu.ton)
        printf("[NG] Musterbetrieb mit Tönen: Quittungsart %s, SR-Ton %u (Träger k %+d in Tafel %u)%s; Worte nach phy_pl.h (E/B: "
               "SE2, beide abwechselnd DL/UL ohne U2; F: nur D0/D1; dl: Bezugsschlitz U0 im Unterrahmen %u)\n",
               pl_qart_name((unsigned)(mu.ton - 1)), mu.srton, pl_ton_traeger(tontafel, mu.srton),
               tontafel == PL_TONTAFEL_4 ? 4u : 3u, (!is_bs && mu.sr_n) ? ", Anforderung alle --sr Unterrahmen" : "",
               PL_C2_BEZUG_SF);

    pl_radio radio;
    int have_radio = (pl_radio_open(&radio, NULL) == 0);
    if (have_radio) pl_radio_set_manual(&radio);                  /* gain_control_mode einmal (docs/11 R5) */
    if (have_radio && rxgain != -100) pl_radio_set_rxgain(&radio, rxgain);
    if (have_radio && txgain != -100) pl_radio_set_txgain(&radio, txgain);

    void *mac = NULL;
#if HNAP_NG_MAC
    ngm_tap *tap = NULL;
    if (!muster) {
        if (is_bs) {
            ngm_bs_cfg mc;
            ngm_bs_cfg_vorgabe(&mc);
            if (use_tap) { tap = ngm_tap_oeffnen("tap0"); tap_adresse_fest("tap0", 1); ngm_tap_cfg_bs(tap, &mc); }
            mc.stufe_fest_dl = (uint8_t)fest_dl;              /* 0 = Planer (C1.15, --stufe/--stufe-dl/--wechsel) */
            mc.stufe_fest_ul = (uint8_t)fest_ul;
            mc.rand_dl_zehntel = (uint8_t)(rand_dl * 10.0 + 0.5);   /* Luftprobe 2, Befund 3 (ngm_phy.h) */
            printf("[NG] neue MAC (BS): Abstand der DL-Stufenwahl %.1f dB zusätzlich (--rand-dl; mit Wiederholung und Tönen nur "
                   "noch für Nutzer ohne Quittung)\n", rand_dl);
            mc.kg_glatt = (uint8_t)kg_glatt;                  /* Luftprobe 3, Befund 3 (ngm_phy.h); C3-Nachtrag: Vorgabe C3 */
            mc.schleife_teiler = (uint8_t)schleife_n;
            mc.erstfehler_ziel = (uint8_t)erstfehler;
            if (schleife_n || erstfehler)
                printf("[NG] neue MAC (BS): äußere Schleife mit Schritt 1/%d dB, Ziel %d %% Erstfehler (--schleife %d --erstfehler %d)\n",
                       1 << schleife_n, erstfehler ? erstfehler : 10, schleife_n, erstfehler);
            if (kg_glatt) printf("[NG] neue MAC (BS): gemeldete DL-Kanalgüte geglättet mit 1/%d je Meldung (--kg-glatt %d)\n", 1 << kg_glatt, kg_glatt);
            printf("[NG] neue MAC (BS), Stand C3: schleife_teiler %d (%s), erstfehler_ziel %d (%s), kg_glatt %d (%s), wdh_gemischt %ld "
                   "(%s), abfrage_frei %ld (%s), ul_leer_max %ld (%s); Vorgaben des Stands C3 %d/%d/%d/%d/%d/%d, 0 = wie C2\n",
                   schleife_n, (c3_vorgabe_ueber & 2) ? "--schleife" : "Vorgabe", erstfehler,
                   (c3_vorgabe_ueber & 4) ? "--erstfehler" : "Vorgabe", kg_glatt, (c3_vorgabe_ueber & 1) ? "--kg-glatt" : "Vorgabe",
                   gemischt, (c3_vorgabe_ueber & 8) ? "--gemischt" : "Vorgabe", abfrage_frei,
                   (c3_vorgabe_ueber & 16) ? "--abfrage-frei" : "Vorgabe", ul_leer, (c3_vorgabe_ueber & 32) ? "--ul-leer" : "Vorgabe",
                   NG_C3_SCHLEIFE, NG_C3_ERSTFEHLER, NG_C3_KG_GLATT, NG_C3_GEMISCHT, NG_C3_ABFRAGE_FREI, NG_C3_UL_LEER);
            mc.harq_en = (uint8_t)harq;                       /* C2: wie NG_CFG und wie am UE (ngm_phy.h) */
            mc.ton_en = (uint8_t)ton;
            mc.quittungsart_fest = (uint8_t)((ton && quittung >= 0) ? quittung + 1 : 0);
            mc.sr_aus = (uint8_t)(kein_sr ? 1 : 0);
            printf("[NG] neue MAC (BS), C2: Wiederholung %s, Töne %s, Quittungsart %s, SR-Töne %s%s\n", harq ? "ein" : "aus",
                   ton ? "ein" : "aus", !ton ? "-" : quittung >= 0 ? pl_qart_name((unsigned)quittung) : "nach Regel (h)",
                   (ton && !kein_sr) ? "vergeben" : "aus", (harq && !ton) ? " (ohne Töne: Wiederholung nur im UL)" : "");
            /* C3 (Kopf; ngm_phy.h, Bericht C3.11 ABWEICHUNG 2): neue Anmeldung, Kode T3 immer (C3.20: ohne --ra-alt) */
            mc.ra_neu = 1;
            mc.kode_t3 = 1;
            mc.zelle = (uint8_t)zelle;
            mc.bs_tx = (uint8_t)sb_bs_tx;
            mc.ra_ziel = (uint8_t)sb_ra_ziel;
            mc.b_kode = (uint8_t)b_kode;
            mc.wdh_gemischt = (uint8_t)gemischt;              /* Luftprobe 3, Befund 3 */
            mc.abfrage_frei = (uint8_t)abfrage_frei;          /* Befund 4 */
            mc.ul_leer_max = (uint8_t)ul_leer;                /* Befund 6 */
            mc.tontafel = (uint8_t)tontafel;                  /* C3-Nachtrag (A2): 4 (ngm_phy.h) */
            mc.fein = (uint8_t)fein;                          /* C4 (ngm_phy.h; ohne Bitstrom C4 alles 0) */
            mc.ul_snr_soll = (uint8_t)ul_snr_soll;
            mc.ktx_bs = (uint8_t)ktx_bs;
            mc.sond_periode = (uint8_t)sond;                  /* C4b (ngm_phy.h; ohne Bitstrom C4 0) */
            mc.gruppen = (uint8_t)(gruppe ? 1 : 0);
            if (ktx_bs) { mc.mitteln_ein_db = 0; mc.mitteln_aus_db = 2; }   /* RM1, Luftprobe 5 (d): UL Gewinn unter 0 dB, */
                                                              /* Verlust ab rund 5 dB SNR; ohne ktx_bs bleibt RM1 aus */
            printf("[NG] neue MAC (BS), C3: Anmeldung %s, Kode T3, Zelle %ld, B = %d; gemischt %ld, abfrage_frei %ld, ul_leer %ld "
                   "(0 = wie C2); Tontafel %u (SR-Töne %s)\n", "neu (Systemblock, Anfrage)", zelle, 1 << (int)b_kode, gemischt, abfrage_frei, ul_leer,
                   tontafel == PL_TONTAFEL_4 ? 4u : 3u, tontafel == PL_TONTAFEL_4 ? "NGM_SR_FREI_K4, 22" : "NGM_SR_FREI, 18");
            mac = ngm_bs_neu(&mc);
        } else {
            ngm_ue_cfg mc;
            ngm_ue_cfg_vorgabe(&mc);
            mc.zufall = ((uint32_t)time(NULL) ^ ((uint32_t)getpid() << 16)) | 1u;   /* Neustart in derselben Sekunde */
            mc.harq_en = (uint8_t)harq;                       /* C2: wie NG_CFG und wie an der BS (ngm_phy.h) */
            mc.ton_en = (uint8_t)ton;
            mc.ra_neu = 1;                                    /* C3: wie an der BS (ngm_phy.h; C3.20: ohne --ra-alt) */
            mc.fein = (uint8_t)fein;                          /* C4 (ngm_phy.h; ohne Bitstrom C4 0) */
            mc.ta_dl = (int8_t)ta_dl;                         /* C4c (ngm_phy.h; Kopf ngm_ue.c "ta_dl") */
            mc.ra_leise = (uint8_t)ra_leise;                  /* C4m (ngm_phy.h; Kopf ngm_ue.c "ra_leise") */
            if (ra_leise)
                printf("[NG] C4m: Anmeldung mit leisem Beginn - Anfragen abwechselnd %u dB gedämpft und voll, die erste leise\n",
                       (unsigned)NGM_RA_LEISE_DB);
            if (fein && mitteln < 0) { mc.mitteln_ein_db = 2; mc.mitteln_aus_db = 4; }   /* RM1 wie an der BS (Luftprobe 5 (c)) */
            printf("[NG] neue MAC (UE), C2: Wiederholung %s, Töne %s; C3: Anmeldung %s (an der BS gleich einstellen)\n",
                   harq ? "ein" : "aus", ton ? "ein" : "aus", "neu (Systemblock, Anfrage)");
            if (use_tap) { tap = ngm_tap_oeffnen("tap0"); tap_adresse_fest("tap0", 0); ngm_tap_cfg_ue(tap, &mc); }
            mac = ngm_ue_neu(&mc);
            pl_ngue_mac_einstellen(0u, ra_rest, ra_sofort);   /* Sperre der Anmeldung (phy_ng_ue.c, Kopf) */
        }
        if (!mac) { fprintf(stderr, "[NG] MAC nicht anzulegen\n"); return 1; }
    }
#else
    (void)use_tap;
#endif
    pl_ngbs *bs = NULL;
    pl_ngue *ue = NULL;
    if (is_bs) {
        cfg.rxgain = (int8_t)rxgain;
        cfg.txgain = (int8_t)txgain;
        bs = pl_ngbs_neu(dev, &cfg, &mu, mac);
        if (!bs || pl_ngbs_start(bs) < 0) return 1;
        if (rx_agc && have_radio) {                              /* C4i: ohne Funkteil (Prüfstand) bleibt die Regel aus */
            pl_ngbs_agc(bs, 1, rxgain, (int)rx_gmin, (int)rx_gmax);
            printf("[NG BS] RX-Gain geregelt: Start %d dB, Bereich %ld … %ld dB (--rx-agc 0 = fest)\n", rxgain, rx_gmin, rx_gmax);
        }
    } else {
        ue = pl_ngue_neu(dev, &cfg, &mu, mac);
        if (!ue || pl_ngue_start(ue) < 0) return 1;
    }
    /* C4q: Spitzenbegrenzung (Kopf bei spitze_laden); alle 10 s eine Zeile "[BS|UE] Spitze: ..." */
    const int spitze_stand = spitze_laden(dev, spitze_db10);
    uint64_t sp_gipfel = 0, sp_gipfel_vor = 0, t_sp = 0;
    uint32_t sp_zaehler_vor = 0, sp_verw = 0;
    if (spitze_stand > 0)
        printf("[NG %s] Spitzenbegrenzung ein: Schwelle %.1f dB über dem Effektivwert (Betrag %.0f von 32767)\n",
               is_bs ? "BS" : "UE", (double)spitze_db10 / 10.0, PL_SPITZE_BEZUG * pow(10.0, (double)spitze_db10 / 200.0));
    else if (spitze_stand < 0 && spitze_db10)
        printf("[NG %s] --spitze ohne Wirkung: der Bitstrom hat keine Spitzenbegrenzung (FEATURES[11] = 0)\n",
               is_bs ? "BS" : "UE");
    /* C4r: Vorverzerrung (Kopf bei vorverz_laden); Startzeile "[NG BS|UE] Vorverzerrung ein: ..." bzw. "... aus: <Grund>",
     * mit "ein" alle 10 s eine Zeile "[BS|UE] Vorverz: ..." */
    char vv_text[512];
    const int vorverz_stand = vorverz_laden(dev, vorverz_datei, txgain, vv_text, sizeof vv_text);
    if (vorverz_datei)
        printf("[NG %s] Vorverzerrung %s\n", is_bs ? "BS" : "UE", vv_text);
    if (ton_spur) {                                           /* C2: Zeilen "TON …" je Tonpaket bzw. Unterrahmen */
        if (bs) bs->haken_spur = ton_spur_bs;
        else ue->haken_spur = ton_spur_ue;
        if (!ton) printf("[NG] --ton-spur: ohne Töne (ton_en = 0) entsteht keine Zeile\n");
    }
#if HNAP_NG_MAC
    if (tap) {
        int r = bs ? ngm_tap_start_bs(tap, (ngm_bs *)mac) : ngm_tap_start_ue(tap, (ngm_ue *)mac);
        if (r != 0) fprintf(stderr, "[NG] TAP-Faden nicht zu starten - ohne TAP weiter\n");
    }
#endif

    /* Funkfaden (SCHED_OTHER) für alle sysfs-Schreibvorgänge ab hier; AGC/LO-Rechnung; Taktwächter */
    pl_radio_worker w;
    pl_frame_ctl fc;
    pl_clk_guard cg;
    if (have_radio && pl_radio_worker_start(&w, &radio) < 0) {
        fprintf(stderr, "[RADIO] Funkfaden nicht zu starten (%s): ohne AGC, LO-Nachstimmung und TX1-Dämpfung im Wächter "
                        "weiter\n", strerror(errno));
        have_radio = 0;
    }
    if (agc_vorgabe && !have_radio) agc = 0;                     /* C4l: ohne Funkteil bleibt die Vorgabe aus */
    pl_frame_ctl_init(&fc, agc, lo_corr, rxgain, dl_lo, ul_lo);
    if (ue && agc && fein) {
        /* C4l: Soll -18 statt -15 dB (Pegel des Synchronsymbols unter Vollaussteuerung; es liegt rund 6 dB über dem
         * mittleren Pegel). Gemessen: bei -13 dB bleiben den Spitzen nur 6 dB bis zum Anschlag. */
        fc.agc.desired = fc.agc.rssi = fc.agc.last_rssi = NG_UE_AGC_SOLL_DB;
        fc.agc.soll_regel = 1;                                  /* Regel auf den Sollpegel (pl_ueagc.h) */
        printf("[NG UE] RX-Gain geregelt: Start %d dB, Soll %.0f dB am Synchronsymbol (--rx-agc 0 = fest)\n", fc.agc.rxgain,
               NG_UE_AGC_SOLL_DB);
    }
    if (txgain > -100) { fc.tx_max = txgain; fc.tx_fest = 1; }    /* AP-60 wie hnap_pl: TX1 nie über -t */
    /* Luftprobe 2 (ng/funk/c1_2026-11-28, Befund 1): Der Rahmenregler zählt die LO-Korrektur ab 0 und schreibt beim ersten
     * Nachstimmen Nennwert + Rest. Steht der LO von einem früheren Lauf schon nachgestimmt (Neustart ohne hnap_up.sh), setzte
     * das die Korrektur zurück: 3 s mit rund 720 Hz Ablage und 4 statt 26 dB. Deshalb übernimmt das UE die vorhandene
     * Verstimmung als Anfangswert, wenn RX- und TX-LO gleich weit (bis auf die Rasterung des Treibers) neben dem Nennwert
     * stehen und der Betrag plausibel ist. */
    long long ul_zuschlag = 0;                    /* C4: Summe der lo_schritt_hz der MAC (nur UL-LO) */
    if (ue && have_radio && lo_corr) {
        long long rx = 0, tx = 0;
        if (pl_radio_get_ll(&radio, "out_altvoltage0_RX_LO_frequency", &rx) == 0 &&
            pl_radio_get_ll(&radio, "out_altvoltage1_TX_LO_frequency", &tx) == 0) {
            long long d_rx = rx - dl_lo, d_tx = tx - ul_lo;
            /* C4f: seit C4c (RF3) traegt der TX-LO zusaetzlich die Frequenzschritte der BS; "gleich weit" galt danach nur
             * noch zufaellig, und die erste Runde setzte den LO auf den Nennwert zurueck (3 s mit 720 Hz Ablage, am
             * 2026-11-30 dreimal gesehen). Der Unterschied gilt jetzt als mitgebrachter Zuschlag des UL-LO. */
            if (llabs(d_rx) > 8 && llabs(d_rx) <= 20000 && llabs(d_rx - d_tx) <= 600) {
                fc.lo_d = d_rx;
                ul_zuschlag = d_tx - d_rx;
                fc.ul_lo = ul_lo + ul_zuschlag;
                printf("[NG UE] LO steht schon %+lld Hz neben dem Nennwert (RX %lld, TX %lld): als Anfangswert der "
                       "Nachstimmung übernommen\n", d_rx, rx, tx);
            } else if (llabs(d_rx) > 8 || llabs(d_tx) > 8) {
                printf("[NG UE] LO neben dem Nennwert, aber nicht übernommen (RX %+lld Hz, TX %+lld Hz): die erste "
                       "Nachstimmung setzt auf Nennwert + Rest\n", d_rx, d_tx);
            }
        }
    }
    pl_clk_guard_init(&cg, pl_time_us(dev));

    struct sched_param sp = { .sched_priority = 50 };
    if (sched_setscheduler(0, SCHED_FIFO, &sp) < 0) perror("sched_setscheduler (ohne Echtzeit weiter)");

    int rc = 0, lo_offen = 0;
    uint32_t takt_dlc = 0;                                      /* C4o */
    uint64_t breit_t = 0, breit_ab = 0;                         /* C4p: letzte Leseanforderung (µs), Stand von agc.breit_ab */
    int breit_tief = 0;                                         /* C4p: 1 = Gain steht wegen eines Fremdsignals unter gmax */
    uint32_t cnt_sync_alt = pl_rd(dev, HNAP_REG_CNT_SYNC);      /* C3: AGC nur mit neuer Akquisition (Kopf) */
    unsigned long long agc_ausgesetzt = 0;
    /* C4n: Suche der Empfangsverstärkung ohne Synchronisation (Regel an der Hauptschleife) */
    const int such_start = fc.agc.rxgain;
    int such_da = 0;
    uint32_t such_cs = 0, such_s1 = 0;
    struct timespec such_t0 = {0, 0}, such_ruhe = {0, 0};
    unsigned long long such_schritte = 0;
    /* C4o: Taktnachführung (Kopf bei NG_TAKT_FENSTER) */
    pl_takt takt;
    memset(&takt, 0, sizeof takt);
    int takt_fang = 0;
    double takt_i = 0.0, takt_tau = 0.0, takt_abl = 0.0;
    unsigned takt_rahmen = 0, takt_spr_fenster = 0, takt_bereit = 0;
    uint64_t takt_sn = 0;
    int64_t takt_ss = 0;
    uint32_t takt_cs = 0;
    int takt_cs_da = 0, takt_gemeldet = 0;
    int takt_eng = 0;                                           /* 1 = Grundwert des Annahmefensters steht auf 0 */
    unsigned takt_gut = 0;                                      /* Fenster in Folge mit Zeitlage innerhalb ± NG_TAKT_ENG_TAU */
    uint32_t takt_sync_alt = 0;
    unsigned long long takt_eng_n = 0;
    unsigned long long takt_auftraege = 0, takt_spruenge = 0, takt_spruenge_vor = 0;
    if (ue && have_radio && takt_an && lo_corr) {
        if (pl_takt_open(&takt, &radio) == 0)
            printf("[NG UE] Abtasttakt: Teiler %u + %u/%u, ein Schritt %.4f ppm; Nachführung an (--takt 1)\n", takt.n_int,
                   takt.frac0, (unsigned)PL_TAKT_MOD, takt.ppm_je_schritt);
        else
            printf("[NG UE] Abtasttakt: kein Zugriff auf %s - ohne Nachführung\n", takt.reg);
    }
    long long lo_ktx = fc.lo_d;                   /* im Kontext schon berücksichtigte LO-Korrektur (Hz); beim Start die
                                                   * übernommene Verstimmung (der Kontext beginnt mit diesem LO) */
    double lo_w_min = 0.0, lo_w_max = 0.0;        /* Wächter der Nachstimmung: Spanne der Werte einer Mittelung */
    unsigned lo_verworfen = 0;
    uint64_t last_dlc = 0, t_zeile = pl_time_us(dev), t_lo_req = 0, t_schritt = t_zeile;
    uint64_t t_mac = t_zeile, t_wechsel = t_zeile, t_zwang = t_zeile;
    int i_schritt = 0, zwang_an = 0;
    (void)t_mac;
    (void)t_wechsel;
    (void)i_wechsel;
    (void)t_zwang;
    (void)zwang_an;
    (void)zwang_s;
    while (!g_stop) {
#if HNAP_NG_MAC
        /* UE: Lage der LO-Nachstimmung für die Sperre der Anmeldung (phy_ng_ue.c, Kopf) */
        if (ue && mac) pl_ngue_mac_lo(ue, have_radio && lo_corr, lo_offen);
#endif
        int r = pl_wait_irq(dev, 100);
        if (r < 0) { perror("pl_wait_irq"); break; }
        if (r > 0) {
            uint32_t st = pl_rd(dev, HNAP_REG_IRQ_STATUS);
            if (bs) {
                pl_ngbs_irq(bs, st);
                int g_neu;                                       /* C4i */
                /* C4p (pl_bsagc.h "Fremdsignale"): alle NG_BREIT_US den Breitbandpegel lesen lassen und werten */
                if (rx_breit && bs->agc.an) {
                    double rdb;
                    if (pl_radio_rssi_holen(&w, &rdb)) pl_bsagc_breit(&bs->agc, rdb);
                    const uint64_t tb = pl_time_us(dev);
                    if (tb - breit_t >= NG_BREIT_US) { breit_t = tb; pl_radio_req_rssi(&w); }
                }
                const uint64_t ab_vor = breit_ab;
                breit_ab = bs->agc.breit_ab;
                if (pl_ngbs_agc_holen(bs, &g_neu)) {
                    pl_radio_req_rxgain(&w, g_neu);
                    if (breit_ab != ab_vor || breit_tief) {     /* Schritte wegen eines Fremdsignals stehen im Journal */
                        if (breit_ab != ab_vor) breit_tief = 1;
                        else if (g_neu >= bs->agc.gmax) breit_tief = 0;
                        if (breit_ab != ab_vor || !breit_tief)
                            printf("[NG BS] RX-Gain -> %d dB (%s; Schritte nur aus dem Breitbandpegel bisher %llu)\n", g_neu,
                                   breit_ab != ab_vor ? "Breitbandpegel des Funkbausteins über -12 dB: Fremdsignal"
                                                      : "Fremdsignal weg, wieder an der Obergrenze",
                                   (unsigned long long)breit_ab);
                    }
                }
            } else pl_ngue_irq(ue, st);
        }
        /* C4n: Suche der Empfangsverstärkung ohne Synchronisation. Der Rahmenregler unten stellt den Gain nur in Rahmen
         * mit Akquisition (SYNC_RSSI_E ist ohne sie 0). Übersteuert der Wandler beim Startwert, scheitert jede Erkennung
         * an S1 und nichts stellt mehr (Luftprobe 2026-12-02, PA an der BS: Start 40 dB, Pegel am Soll erst bei 11 dB –
         * 26 von 32 Starts ohne Synchronisation; Start 14 oder 26 dB: 12 von 12 in 1,1 s). Gemessen bei 40 dB: 1 – 3
         * an S1 gescheiterte Erkennungen je Sekunde mit dem starken DL, eine in 10 s ohne BS. Regel: ohne Akquisition
         * NG_UE_SUCHE_S1 solche Erkennungen in NG_UE_SUCHE_FENSTER_S -> NG_UE_SUCHE_DB herunter (am Anschlag zurück
         * auf den Startwert); NG_UE_SUCHE_ZURUECK_S ohne Befund -> Startwert (schwacher DL braucht den hohen Gain). */
        if (ue && have_radio && fc.agc_on && fc.agc.soll_regel) {
            if (ue->synced) such_da = 0;
            else {
                struct timespec tn;
                clock_gettime(CLOCK_MONOTONIC, &tn);
                const uint32_t cs = pl_rd(dev, HNAP_REG_CNT_SYNC), s1 = pl_rd(dev, HNAP_REG_CNT_SYNC_S1FEHL);
                const double dt = (double)(tn.tv_sec - such_t0.tv_sec) + 1e-9 * (double)(tn.tv_nsec - such_t0.tv_nsec);
                const double dr = (double)(tn.tv_sec - such_ruhe.tv_sec) + 1e-9 * (double)(tn.tv_nsec - such_ruhe.tv_nsec);
                int neu = fc.agc.rxgain;
                if (!such_da || cs != such_cs) { such_da = 1; such_cs = cs; such_s1 = s1; such_t0 = such_ruhe = tn; }
                else if (s1 - such_s1 >= NG_UE_SUCHE_S1) {
                    neu = (fc.agc.rxgain <= PL_RXGAIN_MIN) ? such_start : fc.agc.rxgain - NG_UE_SUCHE_DB;
                    if (neu < PL_RXGAIN_MIN) neu = PL_RXGAIN_MIN;
                    printf("[NG UE] RX-Gain %d -> %d dB (Suche ohne Synchronisation: %u Erkennungen an S1 gescheitert in "
                           "%.1f s)\n", fc.agc.rxgain, neu, (unsigned)(s1 - such_s1), dt);
                    such_s1 = s1;
                    such_t0 = such_ruhe = tn;
                } else if (dt >= NG_UE_SUCHE_FENSTER_S) {
                    such_s1 = s1;
                    such_t0 = tn;
                    if (dr >= NG_UE_SUCHE_ZURUECK_S && fc.agc.rxgain != such_start) {
                        neu = such_start;
                        printf("[NG UE] RX-Gain %d -> %d dB (Suche ohne Synchronisation: %.0f s ohne Befund, zurück auf den "
                               "Startwert)\n", fc.agc.rxgain, neu, dr);
                        such_ruhe = tn;
                    }
                }
                if (neu != fc.agc.rxgain) {
                    fc.agc.rxgain = neu;
                    fc.agc.ue.da = 0;                        /* der erste Pegel nach der Akquisition zählt voll */
                    fc.agc_ruhe = 0;
                    pl_radio_req_rxgain(&w, neu);
                    pl_ngue_rxgain(ue, neu, fc.agc_on);
                    such_schritte++;
                }
            }
        }
        /* UE: Rahmenregler einmal je Rahmen (Unterrahmen 0) nach dem Interrupt "Steuerbereich" */
        if (ue && ue->st.irq_dlctrl != last_dlc) {
            last_dlc = ue->st.irq_dlctrl;
            if (ue->letzt_sf == 0 && ue->synced && have_radio) {
                double rs = pl_rssi_db(pl_rd(dev, HNAP_REG_SYNC_RSSI_E));
                int aus_ktx = 0;
                double cfo = lo_corr ? pl_ngue_ablage_hz(ue, &aus_ktx) : 0.0;
                takt_abl += 0.25 * (cfo - takt_abl);          /* C4o: geglätteter Rest der Ablage für den Fang */
                /* Wächter (Luftprobe 2, Befund 2): Am 2026-11-28 14:35 stimmte das UE bei -3 dB und springender
                 * Synchronisation um +3615 Hz nach und hörte danach nichts mehr. Nachgestimmt wird deshalb nur aus
                 * Werten, die der Empfang trägt: (1) der Kontext steht (NG_KTX_ST.n = 15), sonst beginnt die Mittelung
                 * neu; (2) die 16 Werte einer Mittelung liegen höchstens 200 Hz auseinander; (3) das Mittel liegt im
                 * eindeutigen Bereich des Schätzers (Betrag höchstens 1800 Hz; ein Symbol Abstand = 3765 Hz Periode).
                 * Sonst wird die Mittelung verworfen und neu begonnen. */
                int lo_an = fc.lo_on;
                if (lo_corr && fc.lo_on) {
                    int32_t dth_w = 0;
                    unsigned n_w = pl_ktx_lesen(dev, &dth_w);
                    if (n_w < 15u) {
                        fc.cfo_acc = 0.0;
                        fc.cfo_n = 0;
                        fc.lo_on = 0;
                    } else {
                        if (fc.cfo_n == 0) lo_w_min = lo_w_max = cfo;
                        if (cfo < lo_w_min) lo_w_min = cfo;
                        if (cfo > lo_w_max) lo_w_max = cfo;
                        if (fc.cfo_n == 15) {
                            double m = (fc.cfo_acc + cfo) / 16.0;
                            if (lo_w_max - lo_w_min > 200.0 || fabs(m) > 1800.0) {
                                lo_verworfen++;
                                if (lo_verworfen <= 5u || (lo_verworfen % 50u) == 0u)
                                    printf("[NG UE] LO-Nachstimmung verworfen (%u-mal): Mittel %+.0f Hz, Spanne %.0f Hz "
                                           "(%+.0f ... %+.0f) - kein Schritt\n", lo_verworfen, m, lo_w_max - lo_w_min,
                                           lo_w_min, lo_w_max);
                                fc.cfo_acc = 0.0;
                                fc.cfo_n = 0;
                                fc.lo_on = 0;
                            }
                        }
                    }
                }
                /* C3 (Kopf; c3_naht.md §12 "Rahmenregler"): AGC nur in Rahmen mit neuer Akquisition - im Freilauf ist
                 * SYNC_RSSI_E alt. Die Sendepegelregel nimmt bs_txgain/bs_rxgain aus dem letzten gültigen Systemblock
                 * (phy_ng_ue.c ue_systemblock). */
                const uint32_t cs = pl_rd(dev, HNAP_REG_CNT_SYNC);
                const int agc_an = fc.agc_on;
                if (cs == cnt_sync_alt) { fc.agc_on = 0; agc_ausgesetzt++; }
                cnt_sync_alt = cs;
                const int rx_vor = fc.agc.rxgain;
                int k = pl_radio_frame_ctl(&fc, &w, rs, cfo, ue->bs_txgain, ue->bs_rxgain);
                fc.lo_on = lo_an;
                fc.agc_on = agc_an;
                if (fc.agc.rxgain != rx_vor)                 /* C4l: jeder Schritt der Empfangsregelung steht im Journal */
                    printf("[NG UE] RX-Gain %d -> %d dB (Pegel %.1f dB, Soll %.0f dB)\n", rx_vor, fc.agc.rxgain, fc.agc.rssi,
                           fc.agc.desired);
                pl_ngue_rxgain(ue, fc.agc.rxgain, fc.agc_on);
                if (pl_ngue_c4(ue)) {                         /* C4 (Kopf "Meilenstein C4"): AGC-Schritt -> hg_neu; RP5 */
                    if (fc.agc.rxgain != rx_vor) pl_ngue_hg_neu(ue);
                    const int g_alt = ue->grob_db;
                    const int g = pl_ngue_rp5(ue, fc.tx_fest, fc.tx_max - PL_TXGAIN_MIN);
                    if (g != g_alt || (g && (k & 1))) pl_radio_req_txgain(&w, fc.tx_max - g);   /* nie über -t */
                }
                if (k & 2) {
                    t_lo_req = pl_time_us(dev);
                    lo_offen = 1;
                    printf("[NG UE] LO-Nachstimmung Runde %d: Rest %.0f Hz (aus %s), gesamt %lld Hz beauftragt, RX-Gain %d, "
                           "CNT_LATE %u\n", fc.lo_runden, fc.lo_rest, aus_ktx ? "NG_KTX" : "SYNC_CFO", fc.lo_d, fc.agc.rxgain,
                           pl_rd(dev, HNAP_REG_CNT_LATE));
                    fflush(stdout);
                }
            }
        }
        /* C4o: Taktnachführung (Kopf bei NG_TAKT_FENSTER), einmal je Rahmen wie der Rahmenregler */
        if (ue && takt.da && ue->st.irq_dlctrl != takt_dlc) {
            takt_dlc = ue->st.irq_dlctrl;
            if (ue->letzt_sf == 0) {
                const uint32_t cs = pl_rd(dev, HNAP_REG_CNT_SYNC);
                int dt = 0;
                if (takt_cs_da && cs - takt_cs == 1u && ue->synced) {
                    dt = (int8_t)HNAP_FLD_GET(pl_rd(dev, HNAP_REG_SYNC_ST), HNAP_SYNC_ST_DT);
                    if (dt < -4 || dt > 4) dt = 0;              /* erste Akquisition nach der freien Suche */
                }
                takt_cs = cs;
                takt_cs_da = 1;
                int soll = takt.ist, neu = 0;
                if (!ue->synced || !fc.lo_done || fc.lo_warte > 0 || lo_offen) {
                    takt_rahmen = 0;                            /* kein Fenster über eine Lücke */
                    takt_bereit = 0;
                } else if (!takt_fang) {
                    if (++takt_bereit >= NG_TAKT_BEREIT) {
                        takt_i = ((double)fc.lo_d + takt_abl) / (double)fc.dl_lo * 1e6 / takt.ppm_je_schritt;
                        takt_fang = 1;
                        takt_rahmen = 0;
                        soll = (int)lrint(takt_i);
                        neu = 1;
                        printf("[NG UE] Abtasttakt: Fang mit %+d Schritten (%+.3f ppm) aus LO-Korrektur %lld Hz und Rest "
                               "%+.0f Hz\n", soll, soll * takt.ppm_je_schritt, fc.lo_d, takt_abl);
                    }
                } else {
                    if (dt) {
                        takt_i -= NG_TAKT_ZUG * (double)dt;
                        takt_spr_fenster++;
                        takt_spruenge++;
                        takt_gut = 0;
                        if (takt_spruenge <= 20u || (takt_spruenge % 50u) == 0u)
                            printf("[NG UE] Abtasttakt: Rastersprung %+d (%llu. seit dem Fang), Verstellung %+d Schritte, "
                                   "Zeitlage zuletzt %+.1f/8\n", dt, takt_spruenge, takt.ist, takt_tau);
                    }
                    if (takt_rahmen == 0) { takt_sn = ue->c1.sref.n; takt_ss = ue->c1.sref.tau_sum; takt_spr_fenster = dt ? 1u : 0u; }
                    if (++takt_rahmen > NG_TAKT_FENSTER) {
                        const uint64_t n = ue->c1.sref.n - takt_sn;
                        if (!takt_spr_fenster && n >= 2u * NG_TAKT_FENSTER) {
                            takt_tau = (double)(ue->c1.sref.tau_sum - takt_ss) / (double)n;
                            takt_i -= NG_TAKT_KI * takt_tau;
                            soll = (int)lrint(takt_i - NG_TAKT_KP * takt_tau);
                            if (fabs(takt_tau) <= NG_TAKT_ENG_TAU) { if (takt_gut < 1000u) takt_gut++; }
                            else takt_gut = 0;
                        } else {
                            soll = (int)lrint(takt_i);
                        }
                        neu = 1;
                        takt_rahmen = 0;
                    }
                }
                /* enges Fenster (Kopf): Grundwert 0, solange die Zeitlage steht */
                if (ue->cfg.sync_eng) {
                    const int soll_eng = ue->synced && takt_fang && takt_gut >= NG_TAKT_ENG_N && fabs(takt_tau) <= 3.5 && !dt;
                    if (soll_eng != takt_eng) {
                        if (soll_eng) {
                            takt_sync_alt = ue->cfg.ng_sync;
                            ue->cfg.ng_sync = takt_sync_alt & ~HNAP_NG_SYNC_FENSTER_MASK;
                            takt_eng_n++;
                        } else {
                            ue->cfg.ng_sync = takt_sync_alt;
                            takt_gut = 0;
                        }
                        if (!ue->syw.offen) pl_write_ng_sync(dev, ue->cfg.ng_sync);
                        takt_eng = soll_eng;
                        if (takt_eng_n <= 10u || (takt_eng_n % 50u) == 0u)
                            printf("[NG UE] Abtasttakt: Annahmefenster der Synchronisation %s (Zeitlage %+.1f/8, %llu-mal eng)\n",
                                   soll_eng ? "0 - die Zeitlage steht" : "wieder wie beim Start", takt_tau, takt_eng_n);
                    }
                }
                if (neu) {
                    if (takt_i > PL_TAKT_MAX) takt_i = PL_TAKT_MAX;
                    if (takt_i < -PL_TAKT_MAX) takt_i = -PL_TAKT_MAX;
                    if (soll > PL_TAKT_MAX) soll = PL_TAKT_MAX;
                    if (soll < -PL_TAKT_MAX) soll = -PL_TAKT_MAX;
                    if (soll != takt_gemeldet) {
                        pl_radio_req_takt(&w, &takt, soll);
                        takt_gemeldet = soll;
                        takt_auftraege++;
                    }
                }
            }
        }
        /* C4: lo_schritt_hz der MAC als Zuschlag zur nächsten Nachstimmung des UL-LO (c4_naht.md §9 "UE je Lauf", RF3) */
        if (ue && pl_ngue_c4(ue)) {
            const int z = pl_ngue_lo_zuschlag(ue);
            if (z) {
                ul_zuschlag += z;
                fc.ul_lo = ul_lo + ul_zuschlag;
                /* C4c (Gerät 2026-11-30): den Schritt sofort auf den TX-LO geben. Vorher wartete er auf die nächste
                 * Nachstimmung des Rahmenreglers, die nach dem Start nicht mehr kommt: die BS sah keine Wirkung, schickte
                 * weiter Schritte, und die Summe (gemessen bis +4 kHz) ging mit der nächsten Runde auf einmal hinaus. */
                if (have_radio && lo_corr) {
                    pl_radio_req_lo_tx(&w, fc.ul_lo + fc.lo_d);
                    printf("[NG UE] UL-LO Zuschlag %+d Hz, gesamt %+lld Hz -> TX-LO %lld Hz\n", z, ul_zuschlag, fc.ul_lo + fc.lo_d);
                    fflush(stdout);
                }
            }
        }
        /* UE: LO-Schritt ausgeführt -> Schritt aus dem Empfangskontext nehmen (Plan §3 NG_KTX) */
        if (ue && have_radio && lo_offen) {
            pl_radio_job_stat js;
            pl_radio_worker_get(&w, PL_RW_LO, &js);
            if (js.done_seq != 0 && js.done_seq == js.req_seq) {
                long long schritt_hz = fc.lo_d - lo_ktx;
                int ok = pl_ngue_lo_schritt(ue, (double)schritt_hz);
                lo_ktx = fc.lo_d;
                lo_offen = 0;
                printf("[NG UE] LO nachgestimmt um %lld Hz (Schritt %+lld Hz) nach %u ms; NG_KTX %s, CNT_LATE %u\n", fc.lo_d,
                       schritt_hz, (unsigned)((pl_time_us(dev) - t_lo_req) / 1000u),
                       ok ? "um den Schritt zurückgenommen" : "lief nicht (n = 0)", pl_rd(dev, HNAP_REG_CNT_LATE));
                fflush(stdout);
            }
        }
        /* Taktwächter (C6) wie hnap_pl */
        if (pl_clk_guard_due(&cg, pl_time_us(dev))) {
            uint32_t hz = pl_rd(dev, HNAP_REG_STAT_LCLK_HZ);
            if (!pl_clk_guard_ok(hz)) {
                pl_wr(dev, HNAP_REG_CTRL, pl_rd(dev, HNAP_REG_CTRL) & ~HNAP_CTRL_RF_ENABLE_MASK);
                printf("[WAECHTER] STAT_LCLK_HZ %u außerhalb %u +- %u: rf_enable gelöscht\n", hz, PL_LCLK_HZ_SOLL, PL_LCLK_HZ_TOL);
                if (have_radio) pl_radio_req_txgain(&w, PL_TXGAIN_MIN);
                rc = 3;
                break;
            }
        }
        /* BS: Weiterschaltung (Dämpfungsreihe) */
        if (bs && n_schritt && pl_time_us(dev) - t_schritt >= (uint64_t)schritt_s * 1000000ull) {
            t_schritt = pl_time_us(dev);
            i_schritt = (i_schritt + 1) % n_schritt;
            pl_ngbs_muster_setzen(bs, &schritt[i_schritt]);
            printf("[BS] C1 Schritt %d/%d: Stufe %u, AL %d, Kandidat %d ab dem nächsten SF_TICK\n", i_schritt + 1, n_schritt,
                   schritt[i_schritt].stufe, schritt[i_schritt].al, schritt[i_schritt].kand);
            fflush(stdout);
        }
#if HNAP_NG_MAC
        /* BS, MAC: Stufenwechsel in beiden Richtungen (Messpunkt h); wirkt ab dem nächsten Tick */
        if (bs && mac && n_wechsel && pl_time_us(dev) - t_wechsel >= (uint64_t)wechsel_s * 1000000ull) {
            t_wechsel = pl_time_us(dev);
            i_wechsel = (i_wechsel + 1) % n_wechsel;
            ngm_bs_stufe_fest((ngm_bs *)mac, wechsel[i_wechsel] + 1u, wechsel[i_wechsel] + 1u);
            printf("[NG BS] Stufe %u in beiden Richtungen ab dem nächsten Tick (Wechsel %d/%d); CNT_LATE %u\n",
                   wechsel[i_wechsel], i_wechsel + 1, n_wechsel, pl_rd(dev, HNAP_REG_CNT_LATE));
            fflush(stdout);
        }
        /* BS, MAC, C2: erzwungene Stufe über der tragenden (--zwang N), abwechselnd Planer und Zwang (Kopf) */
        if (bs && mac && zwang_n >= 0 && pl_time_us(dev) - t_zwang >= (uint64_t)zwang_s * 1000000ull) {
            int fd = -1, fu = -1, td = -1, tu = -1;
            t_zwang = pl_time_us(dev);
            zwang_an = !zwang_an;
            (void)pl_ngbs_mac_zwang(bs, zwang_an ? (int)zwang_n : -1, &fd, &fu, &td, &tu);
            if (zwang_an)
                printf("[NG BS] Zwang ein: tragende Stufe DL %d UL %d (häufigste der letzten %ld s; -1 = keine Blöcke), fest DL "
                       "%d UL %d (tragende + %ld, höchstens 14; -1 = Planer) für %ld s\n", td, tu, zwang_s, fd, fu, zwang_n,
                       zwang_s);
            else
                printf("[NG BS] Zwang aus: Stufe wieder vom Planer für %ld s (häufigste Stufe der Zwangsphase DL %d UL %d)\n",
                       zwang_s, td, tu);
            fflush(stdout);
        }
        /* MAC: jede Sekunde eine Zeile (Messpunkte f–k) */
        if (mac && pl_time_us(dev) - t_mac >= NG_MAC_ZEILE_US) {
            char z[4096];                                     /* C2: die Zeile trägt zusätzlich den Abschnitt "; C2 …" */
            t_mac = pl_time_us(dev);
            if (bs) pl_ngbs_mac_zeile(bs, z, sizeof z);
            else pl_ngue_mac_zeile(ue, z, sizeof z);
            printf("%s\n", z);
            if (bs) pl_ngbs_c3_zeilen(bs, z, sizeof z);       /* C3: eigene Zeilen "[BS|UE] C3 …" (Kopf) */
            else pl_ngue_c3_zeilen(ue, z, sizeof z);
            if (z[0]) printf("%s\n", z);
            if (bs) pl_ngbs_c4_zeilen(bs, z, sizeof z);       /* C4: Zeilen "[BS|UE] C4 …" (nur mit c4) */
            else pl_ngue_c4_zeilen(ue, z, sizeof z);
            if (z[0]) printf("%s\n", z);
            fflush(stdout);
        }
#endif
        /* C4q: Zähler der Spitzenbegrenzung jede Sekunde lesen (16 bit im PL, zählt um) */
        if (spitze_stand > 0 && pl_time_us(dev) - t_sp >= 1000000ull) {
            const uint32_t st = pl_rd(dev, PL_SPITZE_STEUER);
            t_sp = pl_time_us(dev);
            sp_gipfel += (((st >> 8) & 0xFFFFu) - sp_zaehler_vor) & 0xFFFFu;
            sp_zaehler_vor = (st >> 8) & 0xFFFFu;
            sp_verw = st >> 24;
        }
        /* alle 10 s eine Zeile */
        if (pl_time_us(dev) - t_zeile >= (uint64_t)zeile_s * 1000000ull) {
            char z[4096];                                     /* C2: Abschnitt "; C2 Töne …" im Musterbetrieb */
            t_zeile = pl_time_us(dev);
            if (bs) pl_ngbs_zeile(bs, z, sizeof z);
            else pl_ngue_zeile(ue, z, sizeof z);
            printf("%s; CNT_TX_SAT %u CNT_AFIFO_ERR %u\n", z, pl_rd(dev, HNAP_REG_CNT_TX_SAT), pl_rd(dev, HNAP_REG_CNT_AFIFO_ERR));
            if (muster) {                                     /* C3: im Musterbetrieb mit dieser Zeile (mit MAC je Sekunde) */
                if (bs) pl_ngbs_c3_zeilen(bs, z, sizeof z);
                else pl_ngue_c3_zeilen(ue, z, sizeof z);
                if (z[0]) printf("%s\n", z);
                if (bs) pl_ngbs_c4_zeilen(bs, z, sizeof z);   /* C4 (nur mit c4) */
                else pl_ngue_c4_zeilen(ue, z, sizeof z);
                if (z[0]) printf("%s\n", z);
            }
            if (ue && have_radio)                             /* C3: Rahmenregler (Kopf), beide Betriebsarten */
                printf("[UE] C3 Rahmenregler: AGC in %llu Rahmen ohne neue Akquisition ausgesetzt (seit dem Start)\n",
                       agc_ausgesetzt);
            if (ue && takt.da) {                              /* C4o */
                printf("[UE] Takt: Verstellung %+d Schritte (%+.3f ppm), Zeitlage %+.1f/8, Rastersprünge +%llu (gesamt "
                       "%llu), Aufträge %llu, Annahmefenster %s%s\n", takt.ist, takt.ist * takt.ppm_je_schritt, takt_tau,
                       takt_spruenge - takt_spruenge_vor, takt_spruenge, takt_auftraege, takt_eng ? "0" : "wie beim Start",
                       takt_fang ? "" : "; noch kein Fang");
                takt_spruenge_vor = takt_spruenge;
            }
            if (spitze_stand > 0) {                           /* C4q */
                printf("[%s] Spitze: Schwelle %.1f dB, Gipfel +%llu (gesamt %llu), verworfen %u\n", bs ? "BS" : "UE",
                       (double)spitze_db10 / 10.0, (unsigned long long)(sp_gipfel - sp_gipfel_vor),
                       (unsigned long long)sp_gipfel, (unsigned)sp_verw);
                sp_gipfel_vor = sp_gipfel;
            }
            if (vorverz_stand > 0) {                          /* C4r: Anschlag = sat seit der letzten Zeile */
                const uint32_t st = pl_rd(dev, PL_VORVERZ_STEUER);
                pl_wr(dev, PL_VORVERZ_STEUER, 1);             /* en bleibt, sat gelöscht */
                printf("[%s] Vorverz: ein, Anschlag %u\n", bs ? "BS" : "UE", (unsigned)((st >> 1) & 1u));
            }
            fflush(stdout);
        }
    }
    if (have_radio) {
        pl_radio_worker_stop(&w);
        radio_stats(&w);
        if (takt.da) {                                        /* C4o: Grundwert zurück, Zähler des Funkfadens */
            const int e = takt.ist;
            const int rc_t = pl_takt_set(&takt, 0);
            printf("[NG UE] Abtasttakt: zuletzt %+d Schritte (%+.3f ppm), %u Schreibvorgänge (%u Fehler), %llu Rastersprünge "
                   "seit dem Fang; Grundwert %s\n", e, e * takt.ppm_je_schritt, w.takt_n, w.takt_err, takt_spruenge,
                   rc_t ? "NICHT zurückgeschrieben" : "zurückgeschrieben");
        }
    }
    /* Abschlussstatistik (auch nach Strg-C) */
    if (bs) {
        pl_ngbs_abschluss(bs, stdout);
        pl_stats_print(&bs->st, "BS");
    }
    if (ue) {
        pl_ngue_abschluss(ue, stdout);
        pl_stats_print(&ue->st, "UE");
    }
#if HNAP_NG_MAC
    if (mac && bs) {
        ngm_bs_stat s;
        ngm_bs_statistik((ngm_bs *)mac, &s);
        printf("[NG BS] MAC: Ticks %llu, verworfene Pläne %llu, Worte AL1/AL2/AL3 %llu/%llu/%llu, Nutzer %u, Anmeldungen %llu, "
               "UL-Rahmen %llu (verworfen %llu)\n", (unsigned long long)s.ticks, (unsigned long long)s.plaene_verworfen,
               (unsigned long long)s.worte_al[1], (unsigned long long)s.worte_al[2], (unsigned long long)s.worte_al[3], s.nutzer,
               (unsigned long long)s.anmeldungen, (unsigned long long)s.rahmen_ul_ok, (unsigned long long)s.rahmen_ul_verworfen);
        printf("[NG BS] MAC: RA %llu (Anlaufsperre %llu, verworfen %llu, kein Platz %llu), TA-Befehle %llu, UL ohne Signal %llu, "
               "unerwartet %llu, entfernt inaktiv/abgemeldet %llu/%llu, DL-Rahmen ein %llu (abgewiesen %llu, rund %llu)\n",
               (unsigned long long)s.ra_ein, (unsigned long long)s.ra_anlauf, (unsigned long long)s.ra_verworfen,
               (unsigned long long)s.ra_kein_platz, (unsigned long long)s.ta_befehle, (unsigned long long)s.ul_ohne_signal,
               (unsigned long long)s.ul_unerwartet, (unsigned long long)s.inaktiv_entfernt, (unsigned long long)s.abmeldungen,
               (unsigned long long)s.rahmen_dl_ein, (unsigned long long)s.rahmen_dl_abgewiesen,
               (unsigned long long)s.rahmen_rund_ein);
        printf("[NG BS] MAC C3: Systemblöcke %llu (zu %llu), Anfragen %llu (CRC/verloren %llu, Anlaufsperre %llu, abgewiesen %llu, "
               "kein Platz %llu, Kennung wiederholt %llu, fremd %llu), Frist N10 %llu, Abfragen erste/frei %llu/%llu, UL ohne "
               "Signal Frist/Abbruch %llu/%llu, Worte gemischt über Stufe 2 %llu\n", (unsigned long long)s.sb_gesendet,
               (unsigned long long)s.sb_zu, (unsigned long long)s.ra_ein, (unsigned long long)s.ra_crc,
               (unsigned long long)s.ra_anlauf, (unsigned long long)s.ra_verworfen, (unsigned long long)s.ra_kein_platz,
               (unsigned long long)s.ra_doppelt, (unsigned long long)s.ra_fremd, (unsigned long long)s.anmeld_frist,
               (unsigned long long)s.abfragen_erst, (unsigned long long)s.abfragen_frei, (unsigned long long)s.ul_leer_frist,
               (unsigned long long)s.ul_leer_abbruch, (unsigned long long)s.worte_gemischt_hoch);
    }
    if (mac && ue) {
        ngm_ue_stat s;
        ngm_ue_statistik((const ngm_ue *)mac, &s);
        printf("[NG UE] MAC: Steuerbereiche %llu, Treffer EK/rund/anmeld %llu/%llu/%llu, DL richtig/falsch/verloren %llu/%llu/%llu, "
               "RA %llu, Anmeldungen %llu, DL-Rahmen %llu (verworfen %llu)\n", (unsigned long long)s.steuer,
               (unsigned long long)s.treffer_ek, (unsigned long long)s.treffer_rund, (unsigned long long)s.treffer_anmeld,
               (unsigned long long)s.dl_ok, (unsigned long long)s.dl_falsch, (unsigned long long)s.dl_verloren,
               (unsigned long long)s.ra_gesendet, (unsigned long long)s.anmeldungen, (unsigned long long)s.rahmen_dl_ok,
               (unsigned long long)s.rahmen_dl_verworfen);
        printf("[NG UE] MAC: Anmeldung verloren %llu, UL-Blöcke %llu (Sendungen verworfen %llu), UL-Rahmen ein %llu (abgewiesen "
               "%llu), Rundsendung %llu\n", (unsigned long long)s.anmeldung_verloren, (unsigned long long)s.ul_bloecke,
               (unsigned long long)s.sendungen_verworfen, (unsigned long long)s.rahmen_ul_ein,
               (unsigned long long)s.rahmen_ul_abgewiesen, (unsigned long long)s.rahmen_rund_ok);
        printf("[NG UE] MAC C3: Systemblöcke gelesen %llu falsch %llu verloren %llu, Anmeldeserien %llu, RA-Gelegenheiten gesperrt "
               "%llu, Zellwechsel %llu\n", (unsigned long long)s.sb_gelesen, (unsigned long long)s.sb_falsch,
               (unsigned long long)s.sb_verloren, (unsigned long long)s.ra_serien, (unsigned long long)s.ra_gesperrt,
               (unsigned long long)s.zellwechsel);
    }
#endif
    printf("CNT_LATE %u COMMIT_DROP %u\n", pl_rd(dev, HNAP_REG_CNT_LATE), pl_rd(dev, HNAP_REG_CNT_COMMIT_DROP));
    pl_wr(dev, HNAP_REG_CTRL, pl_rd(dev, HNAP_REG_CTRL) & HNAP_CTRL_RF_ENABLE_MASK);   /* Sender aus */
    pl_close(dev);
    return rc;
}
